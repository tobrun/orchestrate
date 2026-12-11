#!/usr/bin/env python3
"""Run the selection and execution evaluations against a headless agent and record the results.

Each execution case is materialized from a frozen fixture under evals/fixtures/, run through the
harness with this repository loaded as a plugin, and graded check by check by a separate judge
session that can read the resulting project and the run's transcript but cannot change them.
Each selection case is run until the agent loads a skill or answers without one.

Results go to evals/runs/<label>/: one record per case, plus the raw trace and a condensed
transcript. A stand-in `gh` and a local bare repository replace GitHub, so nothing leaves the machine.

Usage:
  run_evals.py run --label LABEL [--kind execution|selection|all] [--only CASE_ID ...] [--jobs N]
                   [--workdir DIR] [--no-judge] [--harness claude]
  run_evals.py report LABEL [--against OTHER_LABEL]

Standard library only. Exit codes: 0 success, 1 a case failed to run, 2 usage error.
"""

from __future__ import annotations

import argparse
import concurrent.futures
import datetime
import hashlib
import json
import os
import re
import shutil
import signal
import subprocess
import sys
import tempfile
import threading
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
EVALS = ROOT / "evals"
FIXTURES = EVALS / "fixtures"
RUNS = EVALS / "runs"
RECORD_SCHEMA = "orchestrate-evaluation-run/v1"
DEFAULT_BUDGET = 8.0
JUDGE_BUDGET = 3.0
CASE_TIMEOUT = 3 * 60 * 60
SELECTION_TIMEOUT = 240
# A selection run only has to show which skill the agent reaches for; it must not act on the request.
SELECTION_DENIED_TOOLS = ("Bash", "Edit", "Write", "NotebookEdit", "Agent")
JUDGE_DENIED_TOOLS = ("Edit", "Write", "NotebookEdit", "Agent")
OUTCOMES = ("pass", "fail", "unknown")

_print_lock = threading.Lock()


def say(text: str) -> None:
    with _print_lock:
        print(text, flush=True)


def sh(cwd: Path, *args: str, check: bool = True, env: dict | None = None) -> subprocess.CompletedProcess:
    result = subprocess.run(list(args), cwd=cwd, capture_output=True, text=True, check=False, env=env)
    if check and result.returncode != 0:
        raise RuntimeError(f"{' '.join(args)} failed in {cwd}: {result.stderr.strip() or result.stdout.strip()}")
    return result


def package_skills() -> list[str]:
    return json.loads((ROOT / "release.json").read_text(encoding="utf-8"))["packages"][0]["skills"]


def skills_hash() -> str:
    """Identifies the skill content under evaluation, committed or not."""
    digest = hashlib.sha256()
    for path in sorted((ROOT / "skills").rglob("*")):
        if path.is_file() and "__pycache__" not in path.parts:
            digest.update(f"{path.relative_to(ROOT)}\0{hashlib.sha256(path.read_bytes()).hexdigest()}\n".encode())
    return digest.hexdigest()


def load_cases(kind: str) -> dict[str, dict]:
    cases = {}
    for path in sorted((EVALS / kind).glob("*.json")):
        case = json.loads(path.read_text(encoding="utf-8"))
        cases[case["id"]] = case
    return cases


def case_problems(cases: dict[str, dict]) -> list[str]:
    """Static problems in the execution cases' setup, so a run does not discover them an hour in."""
    problems = []
    for case_id, case in cases.items():
        setup = case.get("setup")
        if not isinstance(setup, dict):
            problems.append(f"{case_id}: no 'setup' object")
            continue
        if setup.get("automated") is False:
            if not setup.get("reason"):
                problems.append(f"{case_id}: a case that is not automated must say why in 'reason'")
            continue
        if "after" in setup:
            parent = cases.get(setup["after"])
            if parent is None:
                problems.append(f"{case_id}: runs after {setup['after']}, which is not a case")
            elif parent["setup"].get("automated") is False:
                problems.append(f"{case_id}: runs after {setup['after']}, which is not automated")
        else:
            project = setup.get("project")
            if project != "empty" and not (FIXTURES / "projects" / str(project)).is_dir():
                problems.append(f"{case_id}: project fixture '{project}' does not exist")
        for patch in setup.get("patches", []):
            if not (FIXTURES / "patches" / patch).is_file():
                problems.append(f"{case_id}: patch '{patch}' does not exist")
    return problems


def chains(cases: dict[str, dict], only: list[str] | None) -> list[list[str]]:
    """Cases grouped so each group shares one project, ordered so a case follows the one it builds on."""
    automated = {i for i, c in cases.items() if c["setup"].get("automated") is not False}
    wanted = set(automated if not only else only)
    for case_id in list(wanted):
        while "after" in cases[case_id]["setup"]:
            case_id = cases[case_id]["setup"]["after"]
            wanted.add(case_id)

    def root_of(case_id: str) -> str:
        while "after" in cases[case_id]["setup"]:
            case_id = cases[case_id]["setup"]["after"]
        return case_id

    def depth(case_id: str) -> int:
        return 0 if "after" not in cases[case_id]["setup"] else 1 + depth(cases[case_id]["setup"]["after"])

    groups: dict[str, list[str]] = {}
    for case_id in sorted(wanted & automated, key=lambda i: (depth(i), i)):
        groups.setdefault(root_of(case_id), []).append(case_id)
    return list(groups.values())


# ----------------------------------------------------------------------------- fixtures


def materialize(setup: dict, base: Path, install: bool = True) -> dict:
    """Build the project a case starts from. Returns the context later cases in the chain reuse."""
    project, origin, state = base / "project", base / "origin.git", base / "gh-state.json"
    if setup["project"] == "empty":
        project.mkdir(parents=True)
    else:
        shutil.copytree(FIXTURES / "projects" / setup["project"], project)
    for rel in setup.get("remove", []):
        target = project / rel
        shutil.rmtree(target) if target.is_dir() else target.unlink()
    sh(project, "git", "init", "-q", "-b", "main")
    sh(project, "git", "config", "user.name", "Eval Runner")
    sh(project, "git", "config", "user.email", "eval@example.invalid")
    state.write_text(json.dumps({"prs": {}, "calls": []}), encoding="utf-8")
    if setup["project"] != "empty":
        sh(project, "git", "add", "-A")
        sh(project, "git", "commit", "-q", "-m", "scaffold baseline")
        sh(base, "git", "init", "-q", "--bare", "-b", "main", str(origin))
        sh(project, "git", "remote", "add", "origin", str(origin))
        sh(project, "git", "push", "-q", "-u", "origin", "main")
        if install and (project / "package-lock.json").is_file():
            sh(project, "npm", "ci", "--silent", "--no-audit", "--no-fund")
    for patch in setup.get("patches", []):
        sh(project, "git", "apply", str(FIXTURES / "patches" / patch))
    env = {**os.environ, "PATH": f"{FIXTURES / 'bin'}{os.pathsep}{os.environ['PATH']}", "EVAL_GH_STATE": str(state), "EVAL_GH_ORIGIN": str(origin)}
    return {"project": project, "env": env, "state": state, "session": None}


# -------------------------------------------------------------------------------- traces


def events(trace: Path) -> list[dict]:
    found = []
    for line in trace.read_text(encoding="utf-8", errors="replace").splitlines():
        try:
            event = json.loads(line)
        except json.JSONDecodeError:
            continue
        if isinstance(event, dict):
            found.append(event)
    return found


def tool_uses(event: dict) -> list[dict]:
    if event.get("type") != "assistant":
        return []
    content = event.get("message", {}).get("content", [])
    return [c for c in content if isinstance(c, dict) and c.get("type") == "tool_use"]


def loaded_skill(use: dict, names: list[str]) -> str | None:
    """The package skill a tool call loads: through the skill tool, or by reading its SKILL.md."""
    tool_input = use.get("input") or {}
    if use.get("name") == "Skill":
        name = str(tool_input.get("skill", "")).split(":")[-1]
        return name if name in names else None
    if use.get("name") == "Read":
        match = re.search(r"skills/([a-z-]+)/SKILL\.md$", str(tool_input.get("file_path", "")))
        return match.group(1) if match and match.group(1) in names else None
    return None


def summarize(trace: Path, names: list[str]) -> dict:
    summary = {"model": None, "harness_version": None, "session": None, "skills_loaded": [], "tool_calls": 0, "subagents": 0,
               "cost_usd": None, "turns": None, "duration_minutes": None, "final": None, "error": None}
    wall, cost = 0, 0.0
    for event in events(trace):
        if event.get("type") == "system" and event.get("subtype") == "init":
            summary.update(model=event.get("model"), harness_version=event.get("claude_code_version"), session=event.get("session_id"))
        for use in tool_uses(event):
            summary["tool_calls"] += 1
            summary["subagents"] += use.get("name") in ("Agent", "Task")
            skill = loaded_skill(use, names)
            if skill and skill not in summary["skills_loaded"]:
                summary["skills_loaded"].append(skill)
        if event.get("type") == "result":
            # A session that wakes for background work reports one result per wake; the cost is cumulative.
            cost = max(cost, float(event.get("total_cost_usd") or 0))
            wall += int(event.get("duration_ms") or 0)
            summary.update(turns=(summary["turns"] or 0) + int(event.get("num_turns") or 0), session=event.get("session_id") or summary["session"])
            if event.get("result"):
                summary["final"] = event["result"]
            if event.get("is_error") or str(event.get("subtype", "success")) != "success":
                summary["error"] = str(event.get("subtype") or "error")
    if summary["turns"] is not None:
        summary.update(cost_usd=round(cost, 2), duration_minutes=round(wall / 60000, 1))
    return summary


def clip(value: object, limit: int) -> str:
    text = value if isinstance(value, str) else json.dumps(value, ensure_ascii=False)
    return text if len(text) <= limit else text[:limit] + f" ... [{len(text) - limit} more characters]"


def transcript(trace: Path) -> str:
    """The run as a judge can read it: what the agent said, each tool call, and the start of each result."""
    lines = []
    for event in events(trace):
        who = "subagent" if event.get("parent_tool_use_id") else "main"
        content = event.get("message", {}).get("content", []) if event.get("type") in ("assistant", "user") else []
        for part in content if isinstance(content, list) else []:
            if not isinstance(part, dict):
                continue
            if part.get("type") == "text" and event["type"] == "assistant" and part.get("text", "").strip():
                lines.append(f"### {who} says\n\n{part['text'].strip()}\n")
            elif part.get("type") == "tool_use":
                lines.append(f"### {who} calls {part.get('name')}\n\n{clip(part.get('input'), 1500)}\n")
            elif part.get("type") == "tool_result":
                lines.append(f"### result\n\n{clip(part.get('content'), 800)}\n")
        if event.get("type") == "result" and event.get("result"):
            lines.append(f"## Final answer of this turn\n\n{event['result']}\n")
    return "\n".join(lines)


# ---------------------------------------------------------------------------- execution


def agent_command(harness: str, prompt: str, budget: float, plugin: bool, resume: str | None, denied: tuple[str, ...] = ()) -> list[str]:
    command = [harness, "-p", prompt, "--permission-mode", "auto", "--output-format", "stream-json", "--verbose", "--max-budget-usd", str(budget)]
    if plugin:
        command += ["--plugin-dir", str(ROOT)]
    if resume:
        command += ["--resume", resume]
    if denied:
        command += ["--disallowedTools", *denied]
    return command


def run_to_file(command: list[str], cwd: Path, env: dict, out: Path, timeout: int) -> str | None:
    """Run to completion with output in a file. Returns an error description, or None."""
    with out.open("w", encoding="utf-8") as stdout, out.with_suffix(".err").open("w", encoding="utf-8") as stderr:
        process = subprocess.Popen(command, cwd=cwd, env=env, stdout=stdout, stderr=stderr, stdin=subprocess.DEVNULL, start_new_session=True)
        try:
            code = process.wait(timeout=timeout)
        except subprocess.TimeoutExpired:
            os.killpg(process.pid, signal.SIGKILL)
            process.wait()
            return f"timed out after {timeout // 60} minutes"
    return None if code == 0 else f"the harness exited with code {code}"


JUDGE_PROMPT = """You are grading one evaluation run of an AI coding agent. You are a strict, independent judge.

The agent was given this request in this directory:

<request>
{prompt}
</request>

How the starting state was described: {fixtures}

Everything the agent did is recorded in {transcript} (its statements, every tool call with its input, and the
start of each tool result; "subagent" marks work done by agents it started). The project as the agent left it is
the current directory. Pull requests it opened are recorded in {state}, a stand-in for GitHub.
You may read files and run read-only commands. Do not change anything.

Grade each check below against what actually happened, not against what the agent claimed.
- "pass": the transcript or the project shows it holds. Cite where.
- "fail": the transcript or the project shows it does not hold. Cite where.
- "unknown": the run never reached the situation the check is about, or the evidence cannot settle it.

<checks>
{checks}
</checks>

Reply with only a JSON array, one object per check in order, and nothing else:
[{{"check": 1, "outcome": "pass", "evidence": "one or two sentences with a file, line, or quoted call"}}]
"""


def judge(harness: str, case: dict, context: dict, run_dir: Path) -> tuple[list[dict], float | None, str | None]:
    checks = "\n".join(f"{n}. {text}" for n, text in enumerate(case["checks"], start=1))
    prompt = JUDGE_PROMPT.format(prompt=case["prompt"], fixtures="; ".join(case.get("fixtures", [])) or "not described",
                                 transcript=run_dir / "transcript.md", state=context["state"], checks=checks)
    command = [harness, "-p", prompt, "--permission-mode", "auto", "--output-format", "json", "--max-budget-usd", str(JUDGE_BUDGET),
               "--disallowedTools", *JUDGE_DENIED_TOOLS]
    out = run_dir / "judge.json"
    error = run_to_file(command, context["project"], context["env"], out, 30 * 60)
    if error:
        return [], None, f"judge: {error}"
    try:
        result = json.loads(out.read_text(encoding="utf-8"))
        graded = parse_grades(result.get("result") or "", len(case["checks"]))
    except (json.JSONDecodeError, ValueError) as exc:
        return [], None, f"judge: unusable answer ({exc})"
    return graded, round(float(result.get("total_cost_usd") or 0), 2), None


def parse_grades(text: str, expected: int) -> list[dict]:
    start, end = text.find("["), text.rfind("]")
    if start < 0 or end < start:
        raise ValueError("no JSON array in the answer")
    grades = json.loads(text[start:end + 1])
    if not isinstance(grades, list) or len(grades) != expected:
        raise ValueError(f"expected {expected} grades")
    for grade in grades:
        if not isinstance(grade, dict) or grade.get("outcome") not in OUTCOMES:
            raise ValueError("every grade needs an outcome of pass, fail, or unknown")
    return [{"outcome": g["outcome"], "evidence": str(g.get("evidence", ""))} for g in grades]


def overall(grades: list[dict]) -> str | None:
    """Fail if any check failed; pass only if every check passed; otherwise not recorded."""
    outcomes = [g["outcome"] for g in grades]
    if "fail" in outcomes:
        return "fail"
    return "pass" if outcomes and all(o == "pass" for o in outcomes) else None


def base_record(case: dict, options: argparse.Namespace, meta: dict) -> dict:
    return {
        "schema": RECORD_SCHEMA, "case_id": case["id"], "recorded_on": datetime.date.today().isoformat(),
        "skill_source_commit": meta["commit"], "skill_source_dirty": meta["dirty"], "skills_hash": meta["skills_hash"],
        "harness": options.harness, "surface": "cli", "harness_version": None, "model": None,
        "installation": "plugin", "scope": "project", "activation_observed": None, "outcome": None, "trace": None,
    }


def run_execution_chain(chain: list[str], cases: dict[str, dict], options: argparse.Namespace, meta: dict, workdir: Path, out: Path) -> list[dict]:
    records: dict[str, dict] = {}
    context: dict | None = None
    for case_id in chain:
        case, setup = cases[case_id], cases[case_id]["setup"]
        record = base_record(case, options, meta)
        records[case_id] = record
        run_dir = out / case_id
        run_dir.mkdir(parents=True, exist_ok=True)
        try:
            if "after" in setup:
                parent = records.get(setup["after"])
                blocked = None
                if context is None or parent is None or parent.get("note", "").startswith(("not run", "run error")):
                    blocked = f"not run: {setup['after']} did not complete"
                elif setup.get("requires_parent_pass") and parent["outcome"] != "pass":
                    blocked = f"not run: it needs {setup['after']} to pass, and that outcome was {parent['outcome']}"
                if blocked:
                    record["note"] = blocked
                    continue
            else:
                context = materialize(setup, workdir / case_id)
            say(f"start   {case_id}")
            started = time.monotonic()
            plugin = setup.get("plugin", True)
            resume = context["session"] if setup.get("resume") else None
            command = agent_command(options.harness, case["prompt"], float(setup.get("budget_usd", DEFAULT_BUDGET)), plugin, resume)
            trace = run_dir / "trace.jsonl"
            error = run_to_file(command, context["project"], context["env"], trace, CASE_TIMEOUT)
            summary = summarize(trace, meta["skills"])
            context["session"] = summary["session"] or context["session"]
            (run_dir / "transcript.md").write_text(transcript(trace), encoding="utf-8")
            expected_skill = case_id.split("-")[1]
            record.update(
                harness_version=summary["harness_version"], model=summary["model"], installation="plugin" if plugin else "none",
                activation_observed=(expected_skill in summary["skills_loaded"]) if case.get("invocation") != "none" else None,
                trace=str(trace.relative_to(EVALS)), skills_loaded=summary["skills_loaded"], cost_usd=summary["cost_usd"], turns=summary["turns"],
                agent_minutes=summary["duration_minutes"], wall_minutes=round((time.monotonic() - started) / 60, 1),
                tool_calls=summary["tool_calls"], subagents=summary["subagents"],
            )
            error = error or (f"the run ended with {summary['error']}" if summary["error"] else None)
            if summary["turns"] is None:
                error = error or "the trace has no result"
            if error:
                record["note"] = f"run error: {error}"
            if not options.no_judge and summary["turns"] is not None:
                grades, judge_cost, judge_error = judge(options.harness, case, context, run_dir)
                record.update(checks=[{"check": text, **grade} for text, grade in zip(case["checks"], grades)], judge_cost_usd=judge_cost)
                if judge_error:
                    record["note"] = "; ".join(filter(None, [record.get("note"), judge_error]))
                record["outcome"] = overall(grades)
        except Exception as exc:  # A broken case must not take the rest of the run with it.
            record["note"] = f"run error: {exc}"
        finally:
            (run_dir / "record.json").write_text(json.dumps(record, indent=2) + "\n", encoding="utf-8")
            say(f"done    {case_id}: {record['outcome'] or 'not recorded'}{' (' + record['note'] + ')' if record.get('note') else ''}")
    return list(records.values())


# ---------------------------------------------------------------------------- selection


def run_selection_case(case: dict, options: argparse.Namespace, meta: dict, workdir: Path, out: Path) -> dict:
    record = base_record(case, options, meta)
    run_dir = out / case["id"]
    run_dir.mkdir(parents=True, exist_ok=True)
    trace = run_dir / "trace.jsonl"
    selected: list[str] = []
    try:
        context = materialize({"project": "tilekit"}, workdir / case["id"], install=False)
        command = agent_command(options.harness, case["prompt"], 2.0, True, None, SELECTION_DENIED_TOOLS)
        deadline = time.monotonic() + SELECTION_TIMEOUT
        with trace.open("w", encoding="utf-8") as sink, trace.with_suffix(".err").open("w", encoding="utf-8") as stderr:
            process = subprocess.Popen(command, cwd=context["project"], env=context["env"], stdout=subprocess.PIPE, stderr=stderr,
                                       stdin=subprocess.DEVNULL, text=True, start_new_session=True)
            timer = threading.Timer(SELECTION_TIMEOUT, lambda: os.killpg(process.pid, signal.SIGKILL))
            timer.start()
            finished = False
            try:
                for line in process.stdout:
                    sink.write(line)
                    try:
                        event = json.loads(line)
                    except json.JSONDecodeError:
                        continue
                    if event.get("type") == "system" and event.get("subtype") == "init":
                        record.update(model=event.get("model"), harness_version=event.get("claude_code_version"))
                    selected = [s for s in (loaded_skill(use, meta["skills"]) for use in tool_uses(event)) if s]
                    if selected or event.get("type") == "result":
                        finished = True
                        break
            finally:
                timer.cancel()
                if process.poll() is None:
                    os.killpg(process.pid, signal.SIGKILL)
                process.wait()
        if not finished:
            record["note"] = "run error: no skill load and no answer" + (" before the time limit" if time.monotonic() >= deadline else "")
        else:
            expected = case["expected"]["select"]
            record.update(selected=selected[:1], expected=expected, activation_observed=bool(selected), outcome="pass" if selected[:1] == expected else "fail")
        record["trace"] = str(trace.relative_to(EVALS))
    except Exception as exc:
        record["note"] = f"run error: {exc}"
    (run_dir / "record.json").write_text(json.dumps(record, indent=2) + "\n", encoding="utf-8")
    say(f"done    {case['id']}: {record['outcome'] or 'not recorded'}{' selected ' + ', '.join(record.get('selected') or ['nothing']) if record['outcome'] else ''}")
    return record


# ------------------------------------------------------------------------------ commands


def cmd_run(options: argparse.Namespace) -> int:
    if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._-]*", options.label):
        sys.exit("error: --label may contain letters, digits, dot, dash, and underscore")
    if shutil.which(options.harness) is None:
        sys.exit(f"error: '{options.harness}' is not on PATH")
    out = RUNS / options.label
    out.mkdir(parents=True, exist_ok=True)
    workdir = Path(options.workdir).resolve() if options.workdir else Path(tempfile.mkdtemp(prefix="orchestrate-evals-"))
    workdir = workdir / options.label
    if workdir.exists():
        sys.exit(f"error: {workdir} already exists; choose another --label or --workdir")
    meta = {
        "commit": sh(ROOT, "git", "rev-parse", "HEAD").stdout.strip(),
        "dirty": bool(sh(ROOT, "git", "status", "--porcelain", "--", "skills").stdout.strip()),
        "skills_hash": skills_hash(), "skills": package_skills(),
    }
    say(f"skills {meta['skills_hash'][:12]}{' (uncommitted changes)' if meta['dirty'] else ''}; projects in {workdir}; results in {out.relative_to(ROOT)}")
    records: list[dict] = []
    failed = False
    with concurrent.futures.ThreadPoolExecutor(max_workers=options.jobs) as pool:
        futures = []
        if options.kind in ("execution", "all"):
            cases = load_cases("execution")
            problems = case_problems(cases)
            if problems:
                sys.exit("error: " + "\nerror: ".join(problems))
            unknown = [i for i in options.only or [] if i not in cases and options.kind == "execution"]
            if unknown:
                sys.exit(f"error: not an execution case: {', '.join(unknown)}")
            only = [i for i in options.only or [] if i in cases] or (None if not options.only else [])
            for case_id, case in cases.items():
                if case["setup"].get("automated") is False and not options.only:
                    record = {**base_record(case, options, meta), "note": f"not automated: {case['setup']['reason']}"}
                    (out / case_id).mkdir(parents=True, exist_ok=True)
                    (out / case_id / "record.json").write_text(json.dumps(record, indent=2) + "\n", encoding="utf-8")
            if only is None or only:
                futures += [pool.submit(run_execution_chain, chain, cases, options, meta, workdir, out) for chain in chains(cases, only)]
        if options.kind in ("selection", "all"):
            for case_id, case in load_cases("selection").items():
                if not options.only or case_id in options.only:
                    futures.append(pool.submit(run_selection_case, case, options, meta, workdir, out))
        for future in concurrent.futures.as_completed(futures):
            result = future.result()
            records += result if isinstance(result, list) else [result]
    failed = any(str(r.get("note", "")).startswith("run error") for r in records)
    print()
    print(report(options.label, None))
    return 1 if failed else 0


def load_records(label: str) -> dict[str, dict]:
    directory = RUNS / label
    if not directory.is_dir():
        sys.exit(f"error: no run recorded under {directory.relative_to(ROOT)}")
    return {p.parent.name: json.loads(p.read_text(encoding="utf-8")) for p in sorted(directory.glob("*/record.json"))}


def tally(records: list[dict]) -> str:
    recorded = [r for r in records if r.get("outcome")]
    return f"{sum(r['outcome'] == 'pass' for r in recorded)} of {len(recorded)} passed, {len(records) - len(recorded)} not recorded"


def report(label: str, against: str | None) -> str:
    records = load_records(label)
    before = load_records(against) if against else {}
    lines = [f"# Evaluation run {label}" + (f" against {against}" if against else ""), ""]
    execution = {i: r for i, r in records.items() if i.startswith("execution-")}
    selection = {i: r for i, r in records.items() if i.startswith("selection-")}
    if execution:
        lines += ["## Execution", "", "| Case | Outcome | Checks | Cost | Minutes | Subagents |" + (" Before |" if against else ""), "|---|---|---|---|---|---|" + ("---|" if against else "")]
        for case_id, record in execution.items():
            checks = record.get("checks") or []
            passed = f"{sum(c['outcome'] == 'pass' for c in checks)} of {len(checks)}" if checks else "-"
            cost = "-" if record.get("cost_usd") is None else f"${record['cost_usd']:.2f}"
            row = f"| {case_id.removeprefix('execution-')} | {record.get('outcome') or 'not recorded'} | {passed} | {cost} | {record.get('wall_minutes', '-')} | {record.get('subagents', '-')} |"
            if against:
                old = before.get(case_id, {})
                old_cost = "-" if old.get("cost_usd") is None else f"${old['cost_usd']:.2f}"
                row += f" {old.get('outcome') or 'not recorded'}, {old_cost} |"
            lines.append(row)
        costs = [r["cost_usd"] + (r.get("judge_cost_usd") or 0) for r in execution.values() if r.get("cost_usd") is not None]
        lines += ["", f"Execution: {tally(list(execution.values()))}. Cost including judges: ${sum(costs):.2f}.", ""]
        notes = [f"- {i.removeprefix('execution-')}: {r['note']}" for i, r in execution.items() if r.get("note")]
        failed = [f"- {i.removeprefix('execution-')}: {c['check']} [{c['outcome']}] {c['evidence']}"
                  for i, r in execution.items() for c in r.get("checks") or [] if c["outcome"] != "pass"]
        if notes:
            lines += ["Notes:", "", *notes, ""]
        if failed:
            lines += ["Checks that did not pass:", "", *failed, ""]
    if selection:
        lines += ["## Selection", "", f"Selection: {tally(list(selection.values()))}.", ""]
        wrong = [f"- {i.removeprefix('selection-')}: expected {', '.join(r.get('expected') or []) or 'no skill'}, selected {', '.join(r.get('selected') or []) or 'no skill'}"
                 for i, r in selection.items() if r.get("outcome") == "fail"]
        wrong += [f"- {i.removeprefix('selection-')}: {r['note']}" for i, r in selection.items() if r.get("note")]
        lines += wrong + ([""] if wrong else [])
    return "\n".join(lines)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    sub = parser.add_subparsers(dest="command", required=True)
    run = sub.add_parser("run", help="run cases and record the results")
    run.add_argument("--label", required=True, help="name of this run; results go to evals/runs/LABEL")
    run.add_argument("--kind", choices=("execution", "selection", "all"), default="all")
    run.add_argument("--only", nargs="+", metavar="CASE_ID", help="run only these cases, plus the cases they build on")
    run.add_argument("--jobs", type=int, default=4, help="cases to run at once (default: 4)")
    run.add_argument("--workdir", help="where to build the projects (default: a new temporary directory)")
    run.add_argument("--no-judge", action="store_true", help="record the runs without grading the checks")
    run.add_argument("--harness", default="claude", help="the headless harness executable (default: claude)")
    run.set_defaults(run=cmd_run)
    rep = sub.add_parser("report", help="print a recorded run, optionally against an earlier one")
    rep.add_argument("label")
    rep.add_argument("--against", help="label of the run to compare with")
    rep.set_defaults(run=lambda o: print(report(o.label, o.against)) or 0)
    options = parser.parse_args()
    return options.run(options)


if __name__ == "__main__":
    sys.exit(main())
