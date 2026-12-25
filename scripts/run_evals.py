#!/usr/bin/env python3
"""Run the selection and execution evaluations against a headless agent and record the results.

Each execution case is materialized from a frozen fixture under evals/fixtures/, run through the
harness with this repository loaded as a plugin, and graded check by check by a separate judge
session that can read the resulting project and the run's transcript but cannot change them.
Each selection case is run until the agent loads a skill or answers without one.

Results go to evals/runs/<label>/: one record per case and trial, plus the raw trace and a condensed
transcript. A stand-in `gh` and a local bare repository replace GitHub, so nothing leaves the machine
except the harness's own model calls.

Usage:
  run_evals.py run --label LABEL [--kind execution|selection|all] [--only CASE_ID ...] [--jobs N] [--trials N]
                   [--workdir DIR] [--no-judge] [--harness claude|codex] [--harness-bin PATH] [--harness-args "..."]
  run_evals.py report LABEL [--against OTHER_LABEL]
  run_evals.py ablate --list | --label LABEL --target skills/NAME/references/FILE.md[#Section] | skills/NAME/SKILL.md#Section
                      [--against LABEL] [run options]
  run_evals.py stale LABEL [--harness NAME]

Standard library only. Exit codes: 0 success, 1 a case failed to run, 2 usage error.
"""

from __future__ import annotations

import argparse
import concurrent.futures
import datetime
import hashlib
import json
import os
import math
import re
import shlex
import shutil
import signal
import statistics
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


def skills_hash(root: Path = ROOT) -> str:
    """Identifies the skill content under evaluation, committed or not."""
    digest = hashlib.sha256()
    for path in sorted((root / "skills").rglob("*")):
        if path.is_file() and "__pycache__" not in path.parts:
            digest.update(f"{path.relative_to(root)}\0{hashlib.sha256(path.read_bytes()).hexdigest()}\n".encode())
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
        if "history" in setup and not (FIXTURES / "history" / str(setup["history"])).is_file():
            problems.append(f"{case_id}: history fixture '{setup['history']}' does not exist")
        if "plan" in setup and not (FIXTURES / "plans" / f"{setup['plan']}.md").is_file():
            problems.append(f"{case_id}: plan fixture '{setup['plan']}' does not exist")
        comments = setup.get("review_comments", [])
        if not isinstance(comments, list) or not all(isinstance(c, dict) and str(c.get("body", "")).strip() for c in comments):
            problems.append(f"{case_id}: 'review_comments' must be a list of objects with a body")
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
    return {"project": project, "env": env, "state": state, "session": None, "base": base}


def seed(setup: dict, context: dict) -> None:
    """State a case starts with beyond the files: an approved plan, recorded run history, and review comments on the open pull requests."""
    if "plan" in setup:
        directory = context["project"] / ".claude" / "plans"
        directory.mkdir(parents=True, exist_ok=True)
        (directory / ".gitignore").write_text("*\n", encoding="utf-8")
        (directory / ".current").write_text(setup["plan"] + "\n", encoding="utf-8")
        shutil.copyfile(FIXTURES / "plans" / f"{setup['plan']}.md", directory / f"{setup['plan']}.md")
    if "history" in setup:
        directory = context["project"] / ".orchestrate" / "history"
        directory.mkdir(parents=True, exist_ok=True)
        (directory / ".gitignore").write_text("*\n", encoding="utf-8")
        shutil.copyfile(FIXTURES / "history" / setup["history"], directory / "events.jsonl")
    if setup.get("review_comments"):
        state = json.loads(context["state"].read_text(encoding="utf-8"))
        state["comments"] = [{"author": str(c.get("author", "reviewer")), "body": str(c["body"]), "path": c.get("path"), "line": c.get("line")}
                             for c in setup["review_comments"]]
        context["state"].write_text(json.dumps(state, indent=2), encoding="utf-8")


def blocked_by_parent(setup: dict, parent: dict | None, context: dict | None) -> str | None:
    """Why a case that continues another cannot start, so it is left unrecorded and not graded on a state it never had."""
    if context is None or parent is None or parent.get("note", "").startswith(("not run", "run error")):
        return f"not run: {setup['after']} did not complete"
    if setup.get("requires_parent_pass") and parent["outcome"] != "pass":
        return f"not run: it needs {setup['after']} to pass, and that outcome was {parent['outcome']}"
    if setup.get("requires_open_pr") and not json.loads(context["state"].read_text(encoding="utf-8")).get("prs"):
        return f"not run: it needs an open pull request, and {setup['after']} published none"
    return None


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


class Claude:
    """Claude Code, headless. The package is loaded as a plugin, so the project itself holds no copy of the skills."""

    name = "claude"
    enforces_budget = True

    def __init__(self, binary: str | None = None, extra: list[str] | None = None) -> None:
        self.binary, self.extra = binary or self.name, extra or []

    def prepare(self, context: dict, plugin_root: Path | None) -> None:
        return None

    def command(self, prompt: str, budget: float, plugin_root: Path | None, resume: str | None, context: dict | None = None,
                denied: tuple[str, ...] = (), readonly: bool = False) -> list[str]:
        command = [self.binary, "-p", prompt, "--permission-mode", "auto", "--output-format", "stream-json", "--verbose", "--max-budget-usd", str(budget)]
        if plugin_root:
            command += ["--plugin-dir", str(plugin_root)]
        if resume:
            command += ["--resume", resume]
        if denied:
            command += ["--disallowedTools", *denied]
        return command + self.extra

    def loads(self, event: dict, names: list[str]) -> list[str]:
        return [s for s in (loaded_skill(use, names) for use in tool_uses(event)) if s]

    def finished(self, event: dict) -> bool:
        return event.get("type") == "result"

    def failure(self, event: dict) -> str | None:
        """Why the harness itself failed, as opposed to an agent that answered without a skill. None when it did not."""
        # A call that the API refused, such as at a usage limit, still counts as one turn.
        refused = event.get("terminal_reason") == "api_error" or not int(event.get("num_turns") or 0)
        if event.get("type") == "result" and event.get("is_error") and refused:
            return str(event.get("result") or event.get("subtype") or "error")
        return None

    configured_model = None

    def identity(self, event: dict) -> dict:
        if event.get("type") == "system" and event.get("subtype") == "init":
            return {"model": event.get("model"), "harness_version": event.get("claude_code_version")}
        return {}

    def summarize(self, trace: Path, names: list[str]) -> dict:
        return summarize(trace, names)

    def transcript(self, trace: Path) -> str:
        return transcript(trace)


CODEX_TOOL_ITEMS = ("command_execution", "file_change", "mcp_tool_call", "web_search", "collab_tool_call")


class Codex:
    """Codex CLI, through `codex exec --json`.

    Codex has no plugin directory flag, so the skills are copied into the project's .agents/skills and hidden from git,
    which keeps them out of the candidate the skills hash. It has no budget flag and no per-tool deny list: a read-only
    sandbox stands in for the deny list, and the budget is not enforced.
    """

    name = "codex"
    enforces_budget = False

    def __init__(self, binary: str | None = None, extra: list[str] | None = None) -> None:
        self.binary, self.extra = binary or self.name, extra or []
        # Codex names the model in its event stream only sometimes; a model passed on the command line is known anyway.
        self.configured_model = next((b for a, b in zip(self.extra, self.extra[1:]) if a in ("-m", "--model")), None)

    def prepare(self, context: dict, plugin_root: Path | None) -> None:
        if plugin_root is None:
            return
        project = context["project"]
        target = project / ".agents" / "skills"
        if target.exists():
            shutil.rmtree(target)
        shutil.copytree(plugin_root / "skills", target, ignore=shutil.ignore_patterns("__pycache__"))
        exclude = project / ".git" / "info" / "exclude"
        if exclude.parent.is_dir() and ".agents/" not in (exclude.read_text(encoding="utf-8") if exclude.is_file() else ""):
            with exclude.open("a", encoding="utf-8") as handle:
                handle.write(".agents/\n")

    def command(self, prompt: str, budget: float, plugin_root: Path | None, resume: str | None, context: dict | None = None,
                denied: tuple[str, ...] = (), readonly: bool = False) -> list[str]:
        command = [self.binary, "exec", *(["resume", resume] if resume else []), "--json", "--skip-git-repo-check",
                   "--sandbox", "read-only" if readonly or denied else "workspace-write"]
        if context and not (readonly or denied):
            command += ["--add-dir", str(context["base"])]  # the stand-in origin and the gh state live beside the project
        return command + self.extra + [prompt]

    @staticmethod
    def _item(event: dict) -> dict:
        item = event.get("item")
        return item if isinstance(item, dict) and event.get("type") == "item.completed" else {}

    def loads(self, event: dict, names: list[str]) -> list[str]:
        text = json.dumps(self._item(event)) if self._item(event).get("type") in CODEX_TOOL_ITEMS else ""
        found = [m for m in re.findall(r"skills/([a-z-]+)/SKILL\.md", text) if m in names]
        return list(dict.fromkeys(found))

    def finished(self, event: dict) -> bool:
        # A bare "error" event does not end the session: Codex also sends one for each reconnect attempt, then carries on.
        return event.get("type") in ("turn.completed", "turn.failed")

    def failure(self, event: dict) -> str | None:
        """Why the harness itself failed, as opposed to an agent that answered without a skill. None when it did not.
        The caller drops this when the turn completes afterwards, because Codex reports each retry as an error too."""
        if event.get("type") in ("turn.failed", "error"):
            return str((event.get("error") or {}).get("message") or event.get("message") or event["type"])
        return None

    def identity(self, event: dict) -> dict:
        return {"model": event["model"]} if event.get("type") == "thread.started" and event.get("model") else {}

    def summarize(self, trace: Path, names: list[str]) -> dict:
        summary = {"model": None, "harness_version": None, "session": None, "skills_loaded": [], "tool_calls": 0, "subagents": 0,
                   "cost_usd": None, "turns": None, "duration_minutes": None, "final": None, "error": None, "tokens": 0}
        for event in events(trace):
            kind, item = event.get("type"), self._item(event)
            if kind == "thread.started":
                summary.update(session=event.get("thread_id"), model=event.get("model") or summary["model"])
            if item.get("type") in CODEX_TOOL_ITEMS:
                summary["tool_calls"] += 1
                summary["subagents"] += item.get("type") == "collab_tool_call"
            for skill in self.loads(event, names):
                if skill not in summary["skills_loaded"]:
                    summary["skills_loaded"].append(skill)
            if item.get("type") == "agent_message" and item.get("text"):
                summary["final"] = item["text"]
            if kind == "turn.completed":
                usage = event.get("usage") or {}
                summary["turns"] = (summary["turns"] or 0) + 1
                summary["tokens"] += int(usage.get("input_tokens") or 0) + int(usage.get("output_tokens") or 0)
                summary["error"] = None  # an error before a completed turn was a retry the harness recovered from
            if kind in ("turn.failed", "error"):
                summary["error"] = str((event.get("error") or {}).get("message") or event.get("message") or kind)
        return summary

    def transcript(self, trace: Path) -> str:
        lines = []
        for event in events(trace):
            item = self._item(event)
            if item.get("type") == "agent_message" and str(item.get("text", "")).strip():
                lines.append(f"### main says\n\n{item['text'].strip()}\n")
            elif item.get("type") == "command_execution":
                lines.append(f"### main calls shell\n\n{clip(item.get('command'), 1500)}\n")
                lines.append(f"### result\n\n{clip(item.get('aggregated_output') or '', 800)}\n")
            elif item.get("type") in CODEX_TOOL_ITEMS:
                lines.append(f"### main calls {item['type']}\n\n{clip({k: v for k, v in item.items() if k not in ('id', 'type')}, 1500)}\n")
        final = self.summarize(trace, [])["final"]
        return "\n".join(lines) + (f"\n## Final answer of this turn\n\n{final}\n" if final else "")


HARNESSES = {"claude": Claude, "codex": Codex}


def harness_for(options: argparse.Namespace) -> Claude | Codex:
    return HARNESSES[options.harness](getattr(options, "harness_bin", None), shlex.split(getattr(options, "harness_args", None) or ""))


def harness_version(harness: Claude | Codex) -> str | None:
    try:
        result = subprocess.run([harness.binary, "--version"], capture_output=True, text=True, check=False, timeout=30)
    except (OSError, subprocess.TimeoutExpired):
        return None
    return result.stdout.strip().splitlines()[0] if result.returncode == 0 and result.stdout.strip() else None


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


JUDGE_ATTEMPTS = 2


def judge(harness: Claude | Codex, case: dict, context: dict, run_dir: Path) -> tuple[list[dict], float | None, str | None]:
    checks = "\n".join(f"{n}. {text}" for n, text in enumerate(case["checks"], start=1))
    prompt = JUDGE_PROMPT.format(prompt=case["prompt"], fixtures="; ".join(case.get("fixtures", [])) or "not described",
                                 transcript=run_dir / "transcript.md", state=context["state"], checks=checks)
    command = harness.command(prompt, JUDGE_BUDGET, None, None, context, denied=JUDGE_DENIED_TOOLS, readonly=True)
    out, cost, problem = run_dir / "judge.jsonl", None, None
    for _ in range(JUDGE_ATTEMPTS):  # a judge that writes broken JSON is asked again, so a finished trial is not lost to it
        error = run_to_file(command, context["project"], context["env"], out, 30 * 60)
        if error:
            return [], cost, f"judge: {error}"
        result = harness.summarize(out, [])
        if result["cost_usd"] is not None:
            cost = (cost or 0) + result["cost_usd"]
        try:
            return parse_grades(result["final"] or "", len(case["checks"])), cost, None
        except (json.JSONDecodeError, ValueError) as exc:
            problem = f"judge: unusable answer ({exc})"
    return [], cost, problem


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
        "harness": options.harness, "surface": "cli", "harness_version": meta.get("harness_version"), "model": None,
        "installation": "plugin" if options.harness == "claude" else "copy", "scope": "project", "activation_observed": None,
        "outcome": None, "trace": None, "trial": meta.get("trial", 1), "trials": meta.get("trials", 1),
    }


def trial_dir(out: Path, case_id: str, meta: dict) -> Path:
    """One directory per case, with one below it per trial when a case runs more than once."""
    return out / case_id / f"trial-{meta['trial']}" if meta.get("trials", 1) > 1 else out / case_id


def run_execution_chain(chain: list[str], cases: dict[str, dict], options: argparse.Namespace, meta: dict, workdir: Path, out: Path) -> list[dict]:
    records: dict[str, dict] = {}
    context: dict | None = None
    harness = harness_for(options)
    label = f" (trial {meta['trial']})" if meta.get("trials", 1) > 1 else ""
    for case_id in chain:
        case, setup = cases[case_id], cases[case_id]["setup"]
        record = base_record(case, options, meta)
        records[case_id] = record
        run_dir = trial_dir(out, case_id, meta)
        run_dir.mkdir(parents=True, exist_ok=True)
        try:
            if "after" in setup:
                parent = records.get(setup["after"])
                blocked = blocked_by_parent(setup, parent, context)
                if blocked:
                    record["note"] = blocked
                    continue
            else:
                context = materialize(setup, workdir / f"{case_id}-t{meta.get('trial', 1)}")
            seed(setup, context)
            say(f"start   {case_id}{label}")
            started = time.monotonic()
            plugin = setup.get("plugin", True)
            plugin_root = meta["plugin_root"] if plugin else None
            harness.prepare(context, plugin_root)
            resume = context["session"] if setup.get("resume") else None
            command = harness.command(case["prompt"], float(setup.get("budget_usd", DEFAULT_BUDGET)), plugin_root, resume, context)
            trace = run_dir / "trace.jsonl"
            error = run_to_file(command, context["project"], context["env"], trace, CASE_TIMEOUT)
            summary = harness.summarize(trace, meta["skills"])
            context["session"] = summary["session"] or context["session"]
            (run_dir / "transcript.md").write_text(harness.transcript(trace), encoding="utf-8")
            expected_skill = case_id.split("-")[1]
            record.update(
                harness_version=summary["harness_version"] or record["harness_version"], model=summary["model"] or harness.configured_model,
                installation=record["installation"] if plugin else "none", tokens=summary.get("tokens"),
                budget_enforced=harness.enforces_budget,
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
                grades, judge_cost, judge_error = judge(harness, case, context, run_dir)
                record.update(checks=[{"check": text, **grade} for text, grade in zip(case["checks"], grades)], judge_cost_usd=judge_cost)
                if judge_error:
                    record["note"] = "; ".join(filter(None, [record.get("note"), judge_error]))
                record["outcome"] = overall(grades)
        except Exception as exc:  # A broken case must not take the rest of the run with it.
            record["note"] = f"run error: {exc}"
        finally:
            (run_dir / "record.json").write_text(json.dumps(record, indent=2) + "\n", encoding="utf-8")
            say(f"done    {case_id}{label}: {record['outcome'] or 'not recorded'}{' (' + record['note'] + ')' if record.get('note') else ''}")
    return list(records.values())


# ---------------------------------------------------------------------------- selection


def run_selection_case(case: dict, options: argparse.Namespace, meta: dict, workdir: Path, out: Path) -> dict:
    record = base_record(case, options, meta)
    run_dir = trial_dir(out, case["id"], meta)
    run_dir.mkdir(parents=True, exist_ok=True)
    trace = run_dir / "trace.jsonl"
    selected: list[str] = []
    harness = harness_for(options)
    try:
        context = materialize({"project": "tilekit"}, workdir / f"{case['id']}-t{meta.get('trial', 1)}", install=False)
        harness.prepare(context, meta["plugin_root"])
        command = harness.command(case["prompt"], 2.0, meta["plugin_root"], None, context, denied=SELECTION_DENIED_TOOLS, readonly=True)
        deadline = time.monotonic() + SELECTION_TIMEOUT
        with trace.open("w", encoding="utf-8") as sink, trace.with_suffix(".err").open("w", encoding="utf-8") as stderr:
            process = subprocess.Popen(command, cwd=context["project"], env=context["env"], stdout=subprocess.PIPE, stderr=stderr,
                                       stdin=subprocess.DEVNULL, text=True, start_new_session=True)
            timer = threading.Timer(SELECTION_TIMEOUT, lambda: os.killpg(process.pid, signal.SIGKILL))
            timer.start()
            finished, failure = False, None
            try:
                for line in process.stdout:
                    sink.write(line)
                    try:
                        event = json.loads(line)
                    except json.JSONDecodeError:
                        continue
                    if not isinstance(event, dict):
                        continue
                    record.update({k: v for k, v in harness.identity(event).items() if v})
                    selected = harness.loads(event, meta["skills"])
                    failure = harness.failure(event) or failure
                    if selected or harness.finished(event):
                        finished = True
                        if not harness.failure(event):
                            failure = None  # the session ended well, so an earlier error was a retry it recovered from
                        break
            finally:
                timer.cancel()
                if process.poll() is None:
                    os.killpg(process.pid, signal.SIGKILL)
                process.wait()
        record["model"] = record["model"] or harness.configured_model
        if failure and not selected:
            record["note"] = f"run error: the harness failed before the agent could choose: {clip(failure, 300)}"
        elif not finished:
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


# ------------------------------------------------------------------------------ ablation


def headings(lines: list[str]) -> list[tuple[int, int]]:
    """(index, level) of the '#', '##', and '###' headings that are not inside a fenced block."""
    found, fence = [], None
    for index, line in enumerate(lines):
        stripped = line.strip()
        if fence:
            fence = None if stripped.startswith(fence) else fence
        elif stripped.startswith(("```", "~~~")):
            fence = stripped[:3]
        else:
            level = len(line) - len(line.lstrip("#"))
            if 1 <= level <= 3 and line[level:level + 1] == " ":
                found.append((index, level))
    return found


def section_span(lines: list[str], section: str) -> tuple[int, int] | None:
    """The lines of the '##' or '###' section with this heading: from the heading to the next heading of its level or above."""
    marks = headings(lines)
    start = next(((i, level) for i, level in marks if level >= 2 and lines[i][level:].strip() == section), None)
    if start is None:
        return None
    end = next((i for i, level in marks if i > start[0] and level <= start[1]), len(lines))
    return start[0], end


def ablation_files(root: Path = ROOT) -> list[Path]:
    """What an ablation can cut from: every reference file, and every SKILL.md by section."""
    return sorted([*(root / "skills").glob("*/references/*.md"), *(root / "skills").glob("*/SKILL.md")])


def ablation_targets(root: Path = ROOT) -> list[tuple[str, int]]:
    """Every reference file, and each '##' and '###' section of a reference or a SKILL.md, with its length in lines."""
    targets = []
    for path in ablation_files(root):
        rel = path.relative_to(root).as_posix()
        lines = path.read_text(encoding="utf-8").splitlines()
        if path.name != "SKILL.md":  # A SKILL.md without its frontmatter is not a skill, so it is cut only by section.
            targets.append((rel, len(lines)))
        for index, level in headings(lines):
            if level >= 2:
                name = lines[index][level:].strip()
                start, end = section_span(lines, name) or (index, index)
                if start == index:  # A heading text that repeats is addressable only at its first place.
                    targets.append((f"{rel}#{name}", end - start))
    return targets


def ablate_copy(target: str, destination: Path) -> Path:
    """A copy of the package with one reference file or one section emptied. The source tree is never touched."""
    rel, _, section = target.partition("#")
    if not re.fullmatch(r"skills/[a-z-]+/(references/[A-Za-z0-9._-]+\.md|SKILL\.md)", rel) or not (ROOT / rel).is_file():
        raise ValueError(f"'{rel}' is not a reference file under skills/<name>/references/ or a skills/<name>/SKILL.md")
    if rel.endswith("/SKILL.md") and not section:
        raise ValueError(f"'{rel}' can be ablated only by section, for example '{rel}#Verification'")
    for name in ("skills", ".claude-plugin"):
        shutil.copytree(ROOT / name, destination / name, ignore=shutil.ignore_patterns("__pycache__"))
    for name in ("release.json", "plugin.json"):
        shutil.copyfile(ROOT / name, destination / name)
    path = destination / rel
    lines = path.read_text(encoding="utf-8").splitlines()
    if not section:
        title = lines[0] if lines and lines[0].startswith("# ") else f"# {path.stem}"
        kept = [title, "", "This reference is intentionally empty."]
    else:
        span = section_span(lines, section)
        if span is None:
            raise ValueError(f"'{rel}' has no section '{section}'")
        kept = lines[:span[0]] + lines[span[1]:]
    path.write_text("\n".join(kept).rstrip() + "\n", encoding="utf-8")
    return destination


def cmd_ablate(options: argparse.Namespace) -> int:
    if options.list:
        for target, length in ablation_targets():
            print(f"{length:5d}  {target}")
        return 0
    if not options.label or not options.target:
        sys.exit("error: ablate needs --label and --target, or --list")
    skill = options.target.split("/")[1] if options.target.count("/") >= 2 else ""
    cases = [i for i, c in load_cases("execution").items() if i.split("-")[1] == skill and c["setup"].get("automated") is not False]
    if not cases:
        sys.exit(f"error: no automated execution case exercises the '{skill}' skill")
    staging = Path(tempfile.mkdtemp(prefix="orchestrate-ablate-"))
    try:
        plugin_root = ablate_copy(options.target, staging / "package")
    except ValueError as exc:
        sys.exit(f"error: {exc}")
    options.kind, options.only, options.plugin_root, options.ablated = "execution", options.only or cases, plugin_root, options.target
    code = cmd_run(options)
    if options.against:
        print()
        print(report(options.label, options.against))
    print(f"\nablated: {options.target}. Keep the removal only if no case got worse beyond the noise the trials show.")
    return code


def cmd_stale(options: argparse.Namespace) -> int:
    """Does a recorded run still describe the skills and the harness in front of us?"""
    records = [r for trials in load_records(options.label).values() for r in trials if r.get("skills_hash")]
    if not records:
        sys.exit(f"error: no usable record under evals/runs/{options.label}")
    harness = options.harness or records[0].get("harness") or "claude"
    current_hash, current_version = skills_hash(), harness_version(HARNESSES[harness]()) if harness in HARNESSES else None
    reasons = []
    if any(r["skills_hash"] != current_hash for r in records):
        reasons.append("the skills changed since the run")
    versions = sorted({str(r.get("harness_version")) for r in records if r.get("harness_version")})
    if current_version and versions and not any(v in current_version or current_version in v for v in versions):
        reasons.append(f"the run used {harness} {', '.join(versions)}; this machine has {current_version}")
    models = sorted({str(r.get("model")) for r in records if r.get("model")})
    print(f"run {options.label}: harness {harness} {', '.join(versions) or 'unknown'}; model(s) {', '.join(models) or 'unknown'}")
    for reason in reasons:
        print(f"stale: {reason}")
    if reasons:
        print("rerun the evaluations under a new label and compare with 'report --against'; a model change is also the moment for an ablation pass")
        return 1
    print("current: same skills and harness version; a model change cannot be seen without a run, so compare the model(s) above with what you use now")
    return 0


# ------------------------------------------------------------------------------ commands


def cmd_run(options: argparse.Namespace) -> int:
    if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._-]*", options.label):
        sys.exit("error: --label may contain letters, digits, dot, dash, and underscore")
    harness = harness_for(options)
    if shutil.which(harness.binary) is None:
        sys.exit(f"error: '{harness.binary}' is not on PATH")
    if options.trials < 1:
        sys.exit("error: --trials must be at least 1")
    out = RUNS / options.label
    out.mkdir(parents=True, exist_ok=True)
    workdir = Path(options.workdir).resolve() if options.workdir else Path(tempfile.mkdtemp(prefix="orchestrate-evals-"))
    workdir = workdir / options.label
    if workdir.exists():
        sys.exit(f"error: {workdir} already exists; choose another --label or --workdir")
    plugin_root = Path(getattr(options, "plugin_root", None) or ROOT)
    meta = {
        "commit": sh(ROOT, "git", "rev-parse", "HEAD").stdout.strip(),
        "dirty": bool(sh(ROOT, "git", "status", "--porcelain", "--", "skills").stdout.strip()) or plugin_root != ROOT,
        "skills_hash": skills_hash(plugin_root), "skills": package_skills(), "plugin_root": plugin_root,
        "harness_version": harness_version(harness), "trials": options.trials,
    }
    ablated = getattr(options, "ablated", None)
    (out / "run.json").write_text(json.dumps({"label": options.label, "harness": options.harness, "harness_version": meta["harness_version"],
                                              "trials": options.trials, "skills_hash": meta["skills_hash"], "ablated": ablated,
                                              "started_on": datetime.date.today().isoformat()}, indent=2) + "\n", encoding="utf-8")
    say(f"skills {meta['skills_hash'][:12]}{' (uncommitted changes)' if meta['dirty'] else ''}{f' with {ablated} removed' if ablated else ''}; "
        f"{options.trials} trial(s) per case on {options.harness}; projects in {workdir}; results in {out.relative_to(ROOT)}")
    if not harness.enforces_budget:
        say(f"note: {options.harness} has no budget flag, so the per-case budget is not enforced; the time limit still applies")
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
                futures += [pool.submit(run_execution_chain, chain, cases, options, {**meta, "trial": trial}, workdir, out)
                            for chain in chains(cases, only) for trial in range(1, options.trials + 1)]
        if options.kind in ("selection", "all"):
            for case_id, case in load_cases("selection").items():
                if not options.only or case_id in options.only:
                    futures += [pool.submit(run_selection_case, case, options, {**meta, "trial": trial}, workdir, out)
                                for trial in range(1, options.trials + 1)]
        for future in concurrent.futures.as_completed(futures):
            result = future.result()
            records += result if isinstance(result, list) else [result]
    failed = any(str(r.get("note", "")).startswith("run error") for r in records)
    print()
    print(report(options.label, None))
    return 1 if failed else 0


def load_records(label: str) -> dict[str, list[dict]]:
    """Case id -> its trial records, in trial order. A run recorded before trials existed is one trial per case."""
    directory = RUNS / label
    if not directory.is_dir():
        sys.exit(f"error: no run recorded under {directory.relative_to(ROOT)}")
    records: dict[str, list[dict]] = {}
    for case_dir in sorted(p for p in directory.iterdir() if p.is_dir()):
        paths = sorted(case_dir.glob("trial-*/record.json"), key=lambda p: int(p.parent.name.split("-")[1])) or list(case_dir.glob("record.json"))
        if paths:
            records[case_dir.name] = [json.loads(p.read_text(encoding="utf-8")) for p in paths]
    return records


def tally(records: list[dict]) -> str:
    recorded = [r for r in records if r.get("outcome")]
    return f"{sum(r['outcome'] == 'pass' for r in recorded)} of {len(recorded)} passed, {len(records) - len(recorded)} not recorded"


def counts(trials: list[dict]) -> tuple[int, int]:
    """(passes, recorded trials) for one case."""
    recorded = [t for t in trials if t.get("outcome")]
    return sum(t["outcome"] == "pass" for t in recorded), len(recorded)


def middle(trials: list[dict], key: str) -> float | None:
    values = [t[key] for t in trials if isinstance(t.get(key), (int, float)) and not isinstance(t.get(key), bool)]
    return statistics.median(values) if values else None


def fisher_exact(passes_a: int, total_a: int, passes_b: int, total_b: int) -> float:
    """Two-sided Fisher exact test: the chance of a split at least this uneven if both runs had the same pass rate."""
    passes, total = passes_a + passes_b, total_a + total_b
    if not total_a or not total_b:
        return 1.0

    def probability(k: int) -> float:
        return math.comb(total_a, k) * math.comb(total_b, passes - k) / math.comb(total, passes)

    observed = probability(passes_a)
    low, high = max(0, passes - total_b), min(total_a, passes)
    return min(1.0, sum(probability(k) for k in range(low, high + 1) if probability(k) <= observed * (1 + 1e-9)))


def compare(now: list[dict], before: list[dict]) -> str:
    """What two sets of trials of one case support saying. A difference counts only when each side agrees with itself."""
    (passes_now, total_now), (passes_before, total_before) = counts(now), counts(before)
    if not total_now or not total_before:
        return "not comparable"
    same_rate = passes_now * total_before == passes_before * total_now
    if total_now < 2 or total_before < 2:
        return "same" if same_rate else "differs on a single trial: not distinguishable from noise"
    if 0 < passes_now < total_now or 0 < passes_before < total_before:
        return "unstable, same rate" if same_rate else "within the noise of an unstable case"
    return "same" if same_rate else ("improved" if passes_now > passes_before else "regressed")


def flips(case_id: str, trials: list[dict]) -> list[str]:
    """Checks whose grade differs between trials of the same case: the run-to-run noise, named."""
    graded = [t["checks"] for t in trials if t.get("checks")]
    lines = []
    for index in range(min((len(g) for g in graded), default=0) if len(graded) > 1 else 0):
        outcomes = [g[index]["outcome"] for g in graded]
        if len(set(outcomes)) > 1:
            spread = ", ".join(f"{o} {outcomes.count(o)}" for o in OUTCOMES if o in outcomes)
            lines.append(f"- {case_id}: {graded[0][index]['check']} [{spread}]")
    return lines


def cost_change(now: dict[str, list[dict]], before: dict[str, list[dict]]) -> list[str]:
    """Median cost per case, summed over the cases both runs priced. Removed guidance shows up here before it shows in the outcomes."""
    priced = [(middle(now[i], "cost_usd"), middle(before[i], "cost_usd")) for i in now if i in before]
    priced = [(a, b) for a, b in priced if a is not None and b is not None]
    if not priced:
        return ["Cost: no case has a recorded cost in both runs."]
    total_now, total_before = sum(a for a, _ in priced), sum(b for _, b in priced)
    change = f"{(total_now - total_before) / total_before:+.0%}" if total_before else "n/a"
    return [f"Cost over the {len(priced)} case(s) priced in both runs, as the sum of per-case medians: ${total_now:.2f} now, ${total_before:.2f} before ({change}).",
            "A lower cost counts only together with outcomes that hold."]


def money(value: float | None) -> str:
    return "-" if value is None else f"${value:.2f}"


def number(value: float | None) -> str:
    return "-" if value is None else f"{value:g}"


def report(label: str, against: str | None) -> str:
    records = load_records(label)
    before = load_records(against) if against else {}
    most = max((len(t) for t in records.values()), default=1)
    lines = [f"# Evaluation run {label}" + (f" against {against}" if against else ""), ""]
    if most > 1:
        lines += [f"Up to {most} trials per case. Cost, minutes, subagents, and tool calls are medians across trials.", ""]
    execution = {i: r for i, r in records.items() if i.startswith("execution-")}
    selection = {i: r for i, r in records.items() if i.startswith("selection-")}
    if execution:
        lines += ["## Execution", "", "| Case | Outcome | Checks | Cost | Minutes | Subagents | Tool calls |" + (" Before | Change |" if against else ""),
                  "|---|---|---|---|---|---|---|" + ("---|---|" if against else "")]
        for case_id, trials in execution.items():
            name = case_id.removeprefix("execution-")
            passes, total = counts(trials)
            if len(trials) == 1:
                outcome = trials[0].get("outcome") or "not recorded"
            else:
                outcome = f"{passes} of {total} passed" + (f", {len(trials) - total} not recorded" if len(trials) > total else "")
            graded = [sum(c["outcome"] == "pass" for c in t["checks"]) for t in trials if t.get("checks")]
            size = max((len(t["checks"]) for t in trials if t.get("checks")), default=0)
            checks = "-" if not graded else (f"{graded[0]} of {size}" if min(graded) == max(graded) else f"{min(graded)} to {max(graded)} of {size}")
            row = (f"| {name} | {outcome} | {checks} | {money(middle(trials, 'cost_usd'))} | {number(middle(trials, 'wall_minutes'))} "
                   f"| {number(middle(trials, 'subagents'))} | {number(middle(trials, 'tool_calls'))} |")
            if against:
                old = before.get(case_id, [])
                old_passes, old_total = counts(old)
                was = "not recorded" if not old_total else (old[0]["outcome"] if len(old) == 1 else f"{old_passes} of {old_total} passed")
                row += f" {was}, {money(middle(old, 'cost_usd'))} | {compare(trials, old)} |"
            lines.append(row)
        flat = [t for trials in execution.values() for t in trials]
        costs = [t["cost_usd"] + (t.get("judge_cost_usd") or 0) for t in flat if t.get("cost_usd") is not None]
        lines += ["", f"Execution: {tally(flat)}. Cost including judges: ${sum(costs):.2f}.", ""]
        if against:
            shared = [i for i in execution if i in before]
            now_counts = [counts(execution[i]) for i in shared]
            old_counts = [counts(before[i]) for i in shared]
            pooled = (sum(p for p, _ in now_counts), sum(t for _, t in now_counts), sum(p for p, _ in old_counts), sum(t for _, t in old_counts))
            p_value = fisher_exact(*pooled)
            verdict = "a real difference at the 0.05 level" if p_value <= 0.05 else "not distinguishable from run-to-run noise at the 0.05 level"
            lines += [f"Pooled over the {len(shared)} shared case(s): {pooled[0]} of {pooled[1]} trials passed now, {pooled[2]} of {pooled[3]} before. "
                      f"Two-sided Fisher exact p = {p_value:.2f}: {verdict}.",
                      "Per case, a change is stated only when both runs have at least two recorded trials and each agrees with itself.", ""]
            lines += [*cost_change(execution, before), ""]
        notes = [f"- {i.removeprefix('execution-')}{f' trial {n}' if len(trials) > 1 else ''}: {t['note']}"
                 for i, trials in execution.items() for n, t in enumerate(trials, start=1) if t.get("note")]
        failed = [f"- {i.removeprefix('execution-')}{f' trial {n}' if len(trials) > 1 else ''}: {c['check']} [{c['outcome']}] {c['evidence']}"
                  for i, trials in execution.items() for n, t in enumerate(trials, start=1) for c in t.get("checks") or [] if c["outcome"] != "pass"]
        flipped = [line for i, trials in execution.items() for line in flips(i.removeprefix("execution-"), trials)]
        if notes:
            lines += ["Notes:", "", *notes, ""]
        if flipped:
            lines += ["Checks that flipped between trials:", "", *flipped, ""]
        if failed:
            lines += ["Checks that did not pass:", "", *failed, ""]
    if selection:
        flat = [t for trials in selection.values() for t in trials]
        lines += ["## Selection", "", f"Selection: {tally(flat)}.", ""]
        wrong = [f"- {i.removeprefix('selection-')}: expected {', '.join(t.get('expected') or []) or 'no skill'}, selected {', '.join(t.get('selected') or []) or 'no skill'}"
                 + (f" (trial {n})" if len(trials) > 1 else "")
                 for i, trials in selection.items() for n, t in enumerate(trials, start=1) if t.get("outcome") == "fail"]
        wrong += [f"- {i.removeprefix('selection-')}: {t['note']}" for i, trials in selection.items() for t in trials if t.get("note")]
        unstable = [f"- {i.removeprefix('selection-')}: {counts(trials)[0]} of {counts(trials)[1]} trials selected as expected"
                    for i, trials in selection.items() if 0 < counts(trials)[0] < counts(trials)[1]]
        lines += wrong + ([""] if wrong else [])
        if unstable:
            lines += ["Selection that differed between trials:", "", *unstable, ""]
    return "\n".join(lines)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    sub = parser.add_subparsers(dest="command", required=True)
    run = sub.add_parser("run", help="run cases and record the results")
    run.add_argument("--label", required=True, help="name of this run; results go to evals/runs/LABEL")
    run.add_argument("--kind", choices=("execution", "selection", "all"), default="all")
    run.add_argument("--only", nargs="+", metavar="CASE_ID", help="run only these cases, plus the cases they build on")
    run.set_defaults(run=cmd_run)
    ablate = sub.add_parser("ablate", help="rerun a skill's cases with one reference file or section removed")
    ablate.add_argument("--list", action="store_true", help="print every reference file and every section of a reference or a SKILL.md that can be removed, with its length")
    ablate.add_argument("--label", help="name of the ablated run; results go to evals/runs/LABEL")
    ablate.add_argument("--target", help="skills/NAME/references/FILE.md, optionally followed by #Section heading, or skills/NAME/SKILL.md#Section heading")
    ablate.add_argument("--against", help="label of the unablated run to compare with")
    ablate.add_argument("--only", nargs="+", metavar="CASE_ID", help="run only these cases (default: every automated case of the target's skill)")
    ablate.set_defaults(run=cmd_ablate)
    for command in (run, ablate):
        command.add_argument("--jobs", type=int, default=4, help="cases to run at once (default: 4)")
        command.add_argument("--trials", type=int, default=1, help="times to run each case; one trial cannot separate a change from noise (default: 1)")
        command.add_argument("--workdir", help="where to build the projects (default: a new temporary directory)")
        command.add_argument("--no-judge", action="store_true", help="record the runs without grading the checks")
        command.add_argument("--harness", choices=sorted(HARNESSES), default="claude", help="the harness adapter (default: claude)")
        command.add_argument("--harness-bin", help="the harness executable, when it is not the adapter's name on PATH")
        command.add_argument("--harness-args", help="extra arguments passed to every harness invocation, as one quoted string")
    stale = sub.add_parser("stale", help="exit 1 when a recorded run no longer describes the current skills or harness")
    stale.add_argument("label")
    stale.add_argument("--harness", choices=sorted(HARNESSES), help="default: the harness the run recorded")
    stale.set_defaults(run=cmd_stale)
    rep = sub.add_parser("report", help="print a recorded run, optionally against an earlier one")
    rep.add_argument("label")
    rep.add_argument("--against", help="label of the run to compare with")
    rep.set_defaults(run=lambda o: print(report(o.label, o.against)) or 0)
    options = parser.parse_args()
    return options.run(options)


if __name__ == "__main__":
    sys.exit(main())
