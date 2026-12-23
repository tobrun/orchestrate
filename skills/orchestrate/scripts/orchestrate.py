#!/usr/bin/env python3
"""Deterministic state for the orchestrate skill: slices, their gates, and deferred findings.

The plan is written and approved by the scope skill, as .claude/plans/<slug>.md. This tool reads
that plan, refuses to start work the developer has not approved, guards each slice transition with
the verify and publish results, keeps deferred findings out of the way of the current goal, and
reports what the run history says about the work. Standard library only.

Usage:
  orchestrate.py status                     where the work stands and the next action
  orchestrate.py slice S1 STATUS [--direct] move a slice: in-progress, verified, published, merged
                                            --direct: you implement a small two-way slice yourself, with no subagent
  orchestrate.py size [--base REF]          changed lines against the slice budget; tests are counted apart
  orchestrate.py allow-repair S1 --reason R the developer allows one more repair after the limit
  orchestrate.py log --kind K --importance I --title T --note N [--where PATH:LINE]
                                            defer a finding without touching tracked files
  orchestrate.py backlog-sync               move deferred findings into docs/backlog.md
  orchestrate.py stats [--all] [--comments] [--json]
                                            what the run history shows: repairs, first-pass rate, findings by basis

Every command accepts --root (default: current directory) and --plan SLUG (default: the current plan).
Exit codes: 0 success, 1 a check failed, 2 usage error, 3 blocked.
"""

from __future__ import annotations

import argparse
import datetime
import fnmatch
import hashlib
import json
import re
import shlex
import subprocess
import sys
from pathlib import Path

VERSION = "0.6.0"

PLANS_DIR = ".claude/plans"
WORK_DIR = ".orchestrate/work"
INBOX = ".orchestrate/work/inbox.json"
SCAFFOLD_TOOL = ".orchestrate/scaffold.py"
VERIFY_REPORT = ".orchestrate/verify/report.json"
# Left by the verify skill at its first run. What passes through it is not run again by the verification of the same code.
CHECK_COMMAND = ".orchestrate/gates/check.py"
MARKER = ".orchestrate/scaffold.json"
PUBLISH_RESULT = ".orchestrate/publish/result.json"
LEDGER = "docs/decisions.md"
BACKLOG = "docs/backlog.md"
CONTRACT = "architecture.json"
HISTORY_DIR = ".orchestrate/history"
HISTORY = ".orchestrate/history/events.jsonl"
HISTORY_SCHEMA = "orchestrate-history/v1"

SLICE_BUDGET = 400
# Past this the verify tool starts no verification. It uses the same number and counts the same lines.
HARD_LIMIT = 1200
# A slice this small is cheaper to implement in the conversation that already holds the plan than to brief out.
# The verify skill uses the same number for the change that one combined reviewer can judge.
DIRECT_LIMIT = 80
REPAIR_LIMIT = 2
# More slices at once than this are more than the developer and the orchestrator can follow.
PARALLEL_LIMIT = 3
# One repair past the limit needs no developer when the last failure shows only missing tests.
TEST_GAP_EXTRA = 1
IMPLEMENTERS = ("orchestrator", "subagent")
SLICE_STATUSES = ("planned", "in-progress", "verified", "published", "merged")
KINDS = ("design-flaw", "optimization", "tech-debt", "test-gap", "question", "follow-up", "learning", "friction", "correction")
REVERSIBILITY = ("two-way", "one-way")
OPEN_STATUSES = ("in-progress", "verified", "published")
IMPORTANCE = ("high", "medium", "low")
LOCKFILES = ("package-lock.json", "pnpm-lock.yaml", "yarn.lock", "uv.lock", "Cargo.lock", "go.sum", "poetry.lock", "Gemfile.lock", "*.lock")

ITEM_RE = re.compile(r"^### ([PS])(\d+): (\S.*)$")
FIELD_RE = re.compile(r"^- ([A-Za-z][A-Za-z ]*): ?(.*)$")
BACKLOG_RE = re.compile(r"^## B-(\d{4,}): ", re.M)
# The same pattern the verify tool uses for a test or fixture path. Tests are read differently from product code, and a
# repair adds tests, so they are counted apart from the budget.
TEST_PATH_RE = re.compile(r"(^|/)(tests?|__tests__|spec|fixtures)(/|$)|[._-](test|spec)\.[A-Za-z0-9]+$|(^|/)test_[^/]+$")
TASK_SOURCE_RE = re.compile(r"^\.orchestrate/work/([^/]+)/(S\d+)-task\.md$")

BACKLOG_HEADER = """# Backlog

Findings that matter but were not urgent for the work during which they were noticed.
Each entry says what was seen, where, and why it could wait.
Pick entries up as work of their own; close one by setting its status to `done` and naming the pull request.
"""


class Blocked(Exception):
    pass


def git(root: Path, *args: str, check: bool = True) -> subprocess.CompletedProcess:
    result = subprocess.run(["git", *args], cwd=root, capture_output=True, text=True, check=False)
    if check and result.returncode != 0:
        raise Blocked(f"git {' '.join(args)} failed: {result.stderr.strip()}")
    return result


def candidate(root: Path) -> str:
    """The content hash the verify and publish skills record."""
    listing = git(root, "ls-files", "-z", "--cached", "--others", "--exclude-standard").stdout
    digest = hashlib.sha256()
    for rel in sorted(set(filter(None, listing.split("\0")))):
        path = root / rel
        if path.is_file():
            digest.update(f"{rel}\0{hashlib.sha256(path.read_bytes()).hexdigest()}\n".encode())
    return digest.hexdigest()


def read_json(path: Path) -> dict | None:
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (FileNotFoundError, json.JSONDecodeError):
        return None
    return data if isinstance(data, dict) else None


def main_worktree(root: Path) -> Path:
    """The same project directory in the main worktree. A linked worktree is deleted with its slice, so history cannot live there."""
    result = subprocess.run(["git", "rev-parse", "--git-dir", "--git-common-dir", "--show-prefix"], cwd=root, capture_output=True, text=True, check=False)
    lines = result.stdout.splitlines()
    if result.returncode != 0 or len(lines) < 2:
        return root
    git_dir, common = ((root / line).resolve() for line in lines[:2])
    if git_dir == common or common.name != ".git":
        return root
    main = common.parent / (lines[2] if len(lines) > 2 else "")
    return main if main.is_dir() else root


def record(root: Path, event: str, **data: object) -> None:
    """Append one event to the project's run history, which git ignores. History never fails a command."""
    try:
        directory = main_worktree(root) / HISTORY_DIR
        directory.mkdir(parents=True, exist_ok=True)
        (directory / ".gitignore").write_text("*\n", encoding="utf-8")
        entry = {"schema": HISTORY_SCHEMA, "at": datetime.datetime.now().astimezone().strftime("%Y-%m-%dT%H:%M:%S%z"),
                 "tool": "orchestrate", "event": event, **data}
        with (directory / "events.jsonl").open("a", encoding="utf-8") as handle:
            handle.write(json.dumps(entry) + "\n")
    except OSError:
        pass


def load_history(root: Path) -> list[dict]:
    events = []
    try:
        lines = (main_worktree(root) / HISTORY).read_text(encoding="utf-8").splitlines()
    except OSError:
        return events
    for line in lines:
        try:
            event = json.loads(line)
        except json.JSONDecodeError:
            continue
        if isinstance(event, dict) and event.get("schema") == HISTORY_SCHEMA:
            events.append(event)
    return events


def scaffolded(root: Path) -> bool:
    tool = root / SCAFFOLD_TOOL
    return tool.is_file() and subprocess.run([sys.executable, str(tool), "status"], cwd=root, capture_output=True, check=False).returncode == 0


def plan_home(root: Path) -> Path:
    """Where the plan, the inbox, and the task statements are. Git ignores them, so a slice's worktree has none and shares the main one's.
    The code, the verdict, and the publish result always belong to the tree the command runs in."""
    return root if (root / PLANS_DIR / ".current").is_file() else main_worktree(root)


def plan_slug(root: Path, args: argparse.Namespace) -> str | None:
    if args.plan:
        return args.plan
    current = plan_home(root) / PLANS_DIR / ".current"
    return current.read_text(encoding="utf-8").strip() or None if current.is_file() else None


def state_dir(root: Path) -> Path:
    """Ignored state: the project-wide inbox and each plan's task statements."""
    base = plan_home(root) / WORK_DIR
    base.mkdir(parents=True, exist_ok=True)
    (base / ".gitignore").write_text("*\n", encoding="utf-8")
    return base


def load_inbox(root: Path) -> list[dict]:
    items = (read_json(plan_home(root) / INBOX) or {}).get("items", [])
    return items if isinstance(items, list) else []


def last_backlog_id(root: Path) -> int:
    """The highest backlog id given out so far. The backlog of one worktree does not show the ids another slice took."""
    last = (read_json(plan_home(root) / INBOX) or {}).get("last_backlog_id")
    return last if isinstance(last, int) else 0


def save_inbox(root: Path, items: list[dict], last_id: int | None = None) -> None:
    state_dir(root)
    data = {"items": items, "last_backlog_id": last_backlog_id(root) if last_id is None else last_id}
    (plan_home(root) / INBOX).write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")


# ----------------------------------------------------------------------------- plan


class Plan:
    """The scope skill's plan file, parsed just far enough to read decisions and move slices."""

    def __init__(self, path: Path) -> None:
        self.path = path
        self.lines = path.read_text(encoding="utf-8").splitlines()
        self._parse()

    def _parse(self) -> None:
        self.items: dict[str, dict] = {}
        self.order: list[str] = []
        self.header: dict[str, int] = {}
        self.fields: dict[str, str] = {}
        current, in_fields, fence, in_header = None, False, None, False
        for index, line in enumerate(self.lines):
            stripped = line.strip()
            if fence:
                if stripped.startswith(fence):
                    fence = None
                continue
            if stripped.startswith(("```", "~~~")):
                fence, in_fields, in_header = stripped[:3], False, False
                continue
            if line.startswith("# "):
                in_header, current = True, None
                continue
            match = ITEM_RE.fullmatch(line.rstrip())
            if match:
                item_id = match.group(1) + match.group(2)
                current = {"id": item_id, "kind": match.group(1), "number": int(match.group(2)), "title": match.group(3),
                           "line": index, "fields": {}, "field_lines": {}, "last_field": index, "body": []}
                self.items.setdefault(item_id, current)
                self.order.append(item_id)
                in_fields, in_header = True, False
                continue
            if line.startswith("## "):
                current, in_header = None, False
                continue
            field = FIELD_RE.fullmatch(line.rstrip())
            if in_header:
                if field:
                    self.fields[field.group(1).strip().lower()] = field.group(2).strip()
                    self.header[field.group(1).strip().lower()] = index
                elif stripped:
                    in_header = False
                continue
            if current is None:
                continue
            if field and in_fields:
                key = field.group(1).strip().lower()
                current["fields"][key] = field.group(2).strip()
                current["field_lines"][key] = index
                current["last_field"] = index
            elif stripped:
                in_fields = False
                current["body"].append(stripped)

    def of(self, kind: str) -> list[dict]:
        return [self.items[i] for i in dict.fromkeys(self.order) if self.items[i]["kind"] == kind]

    def refs(self, item: dict, key: str) -> list[str]:
        value = item["fields"].get(key, "none")
        return [] if value.lower() in ("none", "") else [part.strip() for part in value.split(",")]

    def set(self, item_id: str, key: str, value: str) -> None:
        item = self.items[item_id]
        if key.lower() in item["field_lines"]:
            self.lines[item["field_lines"][key.lower()]] = f"- {key}: {value}"
        else:
            self.lines.insert(item["last_field"] + 1, f"- {key}: {value}")
        self._parse()

    def save(self) -> None:
        self.path.write_text("\n".join(self.lines) + "\n", encoding="utf-8")


def slice_files(plan: Plan, item: dict) -> list[str]:
    """The paths a slice's 'Files:' entry names: comma-separated on its line, or one per bullet below it."""
    found: list[str] = []
    collecting = False
    for line in plan.lines[item["last_field"] + 1: next_item_line(plan, item)]:
        stripped = line.strip()
        if stripped.startswith("Files:"):
            collecting, stripped = True, stripped[len("Files:"):].strip()
        elif collecting and stripped.startswith(("- ", "* ")):
            stripped = stripped[2:].strip()
        elif collecting and stripped:
            break
        if not collecting or not stripped:
            continue
        quoted = re.findall(r"`([^`]+)`", stripped)
        for part in quoted or [chunk.strip().split()[0] for chunk in stripped.split(",") if chunk.strip()]:
            path = part.strip().rstrip(".;:").removeprefix("./").rstrip("/")
            if path and "{{" not in path:
                found.append(path)
    return found


def paths_overlap(first: str, second: str) -> bool:
    def covers(outer: str, inner: str) -> bool:
        return outer == inner or inner.startswith(outer + "/") or fnmatch.fnmatch(inner, outer)
    return covers(first, second) or covers(second, first)


def depends_on(plan: Plan, item: dict, other: str) -> bool:
    """True when the slice depends on the other one, directly or through another slice."""
    seen, queue = set(), plan.refs(item, "depends on")
    while queue:
        ref = queue.pop()
        if ref == other:
            return True
        if ref not in seen and ref in plan.items:
            seen.add(ref)
            queue += plan.refs(plan.items[ref], "depends on")
    return False


def overlaps(plan: Plan, item: dict) -> list[str]:
    """Slices in progress at the same time that touch the same files with no 'Depends on' ordering the two."""
    mine, problems = slice_files(plan, item), []
    for other in plan.of("S"):
        if other["id"] == item["id"] or other["fields"].get("status") != "in-progress":
            continue
        if depends_on(plan, item, other["id"]) or depends_on(plan, other, item["id"]):
            continue
        shared = sorted({a for a in mine for b in slice_files(plan, other) if paths_overlap(a, b)})
        if shared:
            problems.append(f"{other['id']} is in progress and also touches {', '.join(shared[:5])}")
    return problems


def startable(plan: Plan) -> list[dict]:
    """Planned slices that can run beside the open ones and beside each other, the one with the most work behind it first."""
    slices = plan.of("S")
    status = {item["id"]: item["fields"].get("status") for item in slices}

    behind: dict[str, int] = {}  # estimated lines on the longest chain that starts at a slice; it decides how early the plan can finish
    for item in reversed(slices):
        after = [behind[other["id"]] for other in slices if other["id"] in behind and item["id"] in plan.refs(other, "depends on")]
        behind[item["id"]] = (size_estimate(item) or 0) + max(after, default=0)

    running = [item for item in slices if status[item["id"]] == "in-progress"]
    room, chosen = PARALLEL_LIMIT - len(running), []
    for item in sorted((i for i in slices if status[i["id"]] == "planned"), key=lambda i: (-behind[i["id"]], i["number"])):
        if len(chosen) >= room:
            break
        if any(status.get(ref) in ("planned", "in-progress") for ref in plan.refs(item, "depends on")) or overlaps(plan, item):
            continue
        mine = slice_files(plan, item)
        if not any(paths_overlap(a, b) for a in mine for other in chosen for b in slice_files(plan, other)):
            chosen.append(item)
    return chosen


def parallel_action(root: Path, plan: Plan | None) -> str | None:
    """The slices to start now besides the next action, so that work which waits for nothing does not wait."""
    if plan is None or plan.fields.get("status") != "approved" or not scaffolded(root) or plan_errors(root, plan, any_branch=True):
        return None
    if any(d["fields"].get("ledger") == "yes" for d in plan.of("P")) or verify_over_budget(load_history(root)):
        return None
    running = [item for item in plan.of("S") if item["fields"].get("status") == "in-progress"]
    if any(item["fields"].get("implementer") == "orchestrator" for item in running):
        return None
    ready = startable(plan)
    if not ready or len(ready) + len(running) < 2:
        return None
    if not running and all(not direct_problems(plan, item) for item in ready):
        return None  # small slices one after the other cost less than a brief for each
    return (f"parallel: {', '.join(item['id'] for item in ready)} can run at the same time{' as ' + ', '.join(i['id'] for i in running) if running else ''}. "
            "Start each one now, with a subagent in a worktree of its own")


def size_estimate(item: dict) -> int | None:
    match = re.match(r"~?(\d+)", item["fields"].get("size", ""))
    return int(match.group(1)) if match else None


def direct_problems(plan: Plan, item: dict) -> list[str]:
    """Why the orchestrator may not implement this slice itself. Empty when it may."""
    problems = []
    size = size_estimate(item)
    if size is None:
        problems.append("it has no 'Size' estimate")
    elif size > DIRECT_LIMIT:
        problems.append(f"it is estimated at {size} changed lines, above the {DIRECT_LIMIT} a direct slice may have")
    if item["fields"].get("reversibility", "").split()[0:1] != ["two-way"]:
        problems.append("it is not two-way")
    busy = [other["id"] for other in plan.of("S") if other["id"] != item["id"] and other["fields"].get("status") == "in-progress"]
    if busy:
        problems.append(f"{', '.join(busy)} is in progress, and two slices at once need a worktree and a subagent each")
    return problems


def on_a_branch(root: Path, decision: str) -> bool:
    """Whether a local branch has the ledger entry. The first slice carries it, and the main worktree gets it only with the merge."""
    branches = git(root, "for-each-ref", "--format=%(refname)", "refs/heads", check=False).stdout.split()
    return bool(branches) and git(root, "grep", "-q", f"^## {decision}: ", *branches, "--", LEDGER, check=False).returncode == 0


def plan_errors(root: Path, plan: Plan, any_branch: bool = False) -> list[str]:
    """What must hold before and while slices are implemented. The scope skill validates the rest.
    With any_branch, a decision that another branch records counts: enough to say what is next, and not enough to start a slice in this tree."""
    errors: list[str] = []
    if plan.fields.get("status") != "approved":
        errors.append("the plan is not approved; the developer approves it through the scope skill")
    decisions, slices = plan.of("P"), plan.of("S")
    unsettled = [d["id"] for d in decisions if d["fields"].get("status") != "accepted"]
    if unsettled:
        errors.append(f"{', '.join(unsettled)} is not accepted; settle it through the scope skill")
    ledger_path = root / LEDGER
    ledger = ledger_path.read_text(encoding="utf-8") if ledger_path.is_file() else ""
    for decision in decisions:
        value = decision["fields"].get("ledger", "")
        if value.startswith("D-") and not re.search(rf"^## {re.escape(value)}: ", ledger, re.M) and not (any_branch and on_a_branch(root, value)):
            errors.append(f"{decision['id']} names {value}, which is not in {LEDGER} of this worktree")
    if not slices:
        errors.append("the plan has no slices")
    unrecorded = [d["id"] for d in decisions if d["fields"].get("ledger") == "yes"]
    for item in slices:
        sid, status = item["id"], item["fields"].get("status", "")
        if status not in SLICE_STATUSES:
            errors.append(f"{sid} status '{status}' is not one of {', '.join(SLICE_STATUSES)}")
            continue
        for ref in plan.refs(item, "depends on") + plan.refs(item, "decisions"):
            if ref not in plan.items:
                errors.append(f"{sid} refers to {ref}, which is not in this plan")
        if status == "planned":
            continue
        reversibility = item["fields"].get("reversibility", "").split()[0:1]
        if reversibility not in ([value] for value in REVERSIBILITY):
            errors.append(f"{sid} has no 'Reversibility' of {' or '.join(REVERSIBILITY)}; revise the plan through the scope skill")
        elif reversibility == ["one-way"] and not any(
                plan.items[ref]["fields"].get("decided by", "").lower().startswith("human") for ref in plan.refs(item, "decisions") if ref in plan.items):
            errors.append(f"{sid} is one-way and cites no decision the developer made; a change that cannot be undone needs a decision with 'Decided by: human'")
        if unrecorded:
            errors.append(f"{sid} is {status} but {', '.join(unrecorded)} is not yet recorded in {LEDGER}; record it and write the id into the 'Ledger' field")
        for ref in plan.refs(item, "depends on"):
            if ref in plan.items and plan.items[ref]["fields"].get("status") in ("planned", "in-progress"):
                errors.append(f"{sid} is {status} but it depends on {ref}, which is not verified yet")
    return errors


def next_action(root: Path, plan: Plan | None, waiting: int) -> str:
    if not scaffolded(root):
        return "scaffold: the project is not scaffolded; offer the scaffold skill and stop"
    if plan is None:
        return "plan: there is no plan for this work; invoke the scope skill with the request"
    if plan.fields.get("status") != "approved":
        return "plan: the plan is a draft; continue the scope skill until the developer approves it"
    errors = plan_errors(root, plan, any_branch=True)
    if errors:
        return f"plan: {errors[0]}"
    pending = [d["id"] for d in plan.of("P") if d["fields"].get("ledger") == "yes"]
    if pending:
        return f"record {', '.join(pending)} in {LEDGER} and write each id into the plan's 'Ledger' field, on the first slice's branch"
    for item in plan.of("S"):
        status = item["fields"]["status"]
        blocked = [r for r in plan.refs(item, "depends on") if plan.items[r]["fields"]["status"] in ("planned", "in-progress")]
        if status == "planned" and not blocked:
            how = (f"; it is small and two-way, so you may implement it yourself with 'slice {item['id']} in-progress --direct'"
                   if not direct_problems(plan, item) and not parallel_action(root, plan) else "")
            slow = verify_over_budget(load_history(root))
            if slow:
                return (f"speed up: the last full verify command took {slow['verify_seconds']} s, above its budget of {slow['budget_seconds']} s. "
                        f"Make it faster before {item['id']} adds features: add a slice for that through the scope skill, and start it with --over-budget \"makes verify faster\"")
            return f"implement: start {item['id']} ({item['title']}) with 'slice {item['id']} in-progress'{how}"
        if status == "in-progress":
            rounds = gather_stats(load_history(root), plan.path.stem)["slices"].get(f"{plan.path.stem} {item['id']}", {})
            if rounds.get("stop"):
                again = "; ".join(f"'{rule}'" for rule in rounds.get("repeated_rules") or [])
                return (f"decide: {item['id']} failed verification {rounds['failed_rounds']} times in a row. Do not repair it again. "
                        + (f"The same rule blocked it twice: {again}. Take that rule back to the scope skill first; it has no clear boundary. " if again else "")
                        + f"Bring the open blocking findings "
                        f"to the developer, who chooses: change the criterion or the plan through the scope skill, or allow one more repair, "
                        f"which you record with 'allow-repair {item['id']} --reason \"<their words>\"'")
            return f"implement: finish {item['id']}, run 'backlog-sync', run the verify skill, then 'slice {item['id']} verified'"
        if status == "verified":
            return f"publish: run the publish skill for {item['id']}, then 'slice {item['id']} published'"
    tail = f"; {waiting} deferred finding(s) stay in the inbox and ship with the next slice in this project" if waiting else ""
    return f"done: every slice is published; report the pull requests and the deferred findings{tail}"


# ------------------------------------------------------------------------- commands


def load_plan(root: Path, args: argparse.Namespace, required: bool = True) -> Plan | None:
    slug = plan_slug(root, args)
    path = plan_home(root) / PLANS_DIR / f"{slug}.md" if slug else None
    if path is None or not path.is_file():
        if required:
            raise Blocked(f"there is no plan{f' {slug!r}' if slug else ''} under {PLANS_DIR}; the scope skill writes it")
        return None
    return Plan(path)


def cmd_status(root: Path, args: argparse.Namespace) -> int:
    plan = load_plan(root, args, required=False)
    waiting = len(load_inbox(root))
    if plan:
        print(f"plan: {plan.path.relative_to(plan_home(root))} [{plan.fields.get('status', '?')}]")
        for decision in plan.of("P"):
            print(f"  {decision['id']} [{decision['fields'].get('status', '?')}] {decision['title']}")
        events = load_history(root)
        repairs = gather_stats(events, plan.path.stem)["slices"]
        for item in plan.of("S"):
            extra = f" {item['fields']['pr']}" if item["fields"].get("pr") else ""
            if item["fields"].get("status") == "in-progress":
                extra += spent(events, plan.path.stem, item, repairs.get(f"{plan.path.stem} {item['id']}", {}))
            print(f"  {item['id']} [{item['fields'].get('status', '?')}] {item['title']}{extra}")
    else:
        print("plan: none")
    print(f"deferred findings not yet in {BACKLOG}: {waiting}")
    print(f"next: {next_action(root, plan, waiting)}")
    beside = parallel_action(root, plan)
    if beside:
        print(beside)
    return 0


def spent(events: list[dict], plan: str, item: dict, rounds: dict) -> str:
    """What an open slice has used so far, so the work can be paced: who implements it, the time since it started, and its repairs."""
    started = next((e.get("at") for e in reversed(events) if e.get("event") == "slice" and e.get("plan") == plan
                    and e.get("slice") == item["id"] and e.get("status") == "in-progress"), None)
    parts = [f"implemented by {'you' if item['fields'].get('implementer') == 'orchestrator' else 'a subagent'}"]
    try:
        began = datetime.datetime.strptime(str(started), "%Y-%m-%dT%H:%M:%S%z")
        parts.append(f"{int((datetime.datetime.now().astimezone() - began).total_seconds() // 60)} min since it started")
    except ValueError:
        pass
    failed = rounds.get("failed_rounds", 0)
    parts.append(f"{failed} failed verification(s) in a row, limit {rounds.get('limit', REPAIR_LIMIT)}" + ("; stop and bring the findings to the developer" if rounds.get("stop") else ""))
    return f" ({'; '.join(parts)})"


def cmd_slice(root: Path, args: argparse.Namespace) -> int:
    if not scaffolded(root):
        raise Blocked("the project is not scaffolded; run the scaffold skill first")
    plan = load_plan(root, args)
    item = plan.items.get(args.slice)
    if item is None or item["kind"] != "S":
        raise Blocked(f"{args.slice} is not a slice in this plan")
    current, target = item["fields"].get("status"), args.status
    if current not in SLICE_STATUSES:
        raise Blocked(f"{args.slice} has status '{current}', which is not one of {', '.join(SLICE_STATUSES)}")
    if SLICE_STATUSES.index(target) != SLICE_STATUSES.index(current) + 1 and not (target == "in-progress" and current in ("verified", "published")):
        raise Blocked(f"{args.slice} is {current}; it cannot move to {target}")

    if args.direct and target != "in-progress":
        raise Blocked("--direct says who implements a slice, so it goes with 'in-progress' only")
    if target == "verified":
        report = read_json(root / VERIFY_REPORT)
        if not report or report.get("verdict") != "pass":
            raise Blocked(f"the verify verdict is {report.get('verdict') if report else 'missing'}; a slice is verified only by a pass from the verify skill")
        if report.get("candidate") != candidate(root):
            raise Blocked("the verify report describes different code; run the verify skill again")
    if target == "published":
        result, report = read_json(root / PUBLISH_RESULT), read_json(root / VERIFY_REPORT)
        if not result or result.get("problems"):
            raise Blocked("there is no clean publish result; run the publish skill")
        if not report or result.get("candidate") != report.get("candidate") or result.get("candidate") != candidate(root):
            raise Blocked("the publish result describes different code than the tree; publish the verified candidate")
        plan.set(args.slice, "Branch", result["branch"])
        plan.set(args.slice, "PR", result["url"])

    reason = (args.over_budget or "").strip() or None
    slow = verify_over_budget(load_history(root)) if target == "in-progress" and current == "planned" else None
    if slow and not reason:
        raise Blocked(f"the last full verify command took {slow['verify_seconds']} s, above its budget of {slow['budget_seconds']} s, and every slice pays that again. "
                      f"Make it faster first. Start {args.slice} with --over-budget \"<reason>\" when this slice does that, or when the developer decides to wait")
    if target == "in-progress":
        clashes = overlaps(plan, item)
        if clashes:
            raise Blocked(f"{args.slice} cannot run in parallel: {'; '.join(clashes)}. Finish that slice first, or have the scope skill order them with 'Depends on'")
        if args.direct:
            problems = direct_problems(plan, item)
            if problems:
                raise Blocked(f"{args.slice} goes to a subagent: {'; '.join(problems)}. Start it without --direct")
        direct = [other["id"] for other in plan.of("S") if other["id"] != args.slice and other["fields"].get("status") == "in-progress"
                  and other["fields"].get("implementer") == "orchestrator"]
        if direct:
            raise Blocked(f"you are implementing {', '.join(direct)} yourself in this working tree; finish it before another slice starts")
        plan.set(args.slice, "Implementer", "orchestrator" if args.direct else "subagent")

    plan.set(args.slice, "Status", target)
    errors = plan_errors(root, plan)
    if errors:
        for error in errors:
            print(f"error: {plan.path.name}: {error}", file=sys.stderr)
        return 1
    plan.save()
    item = plan.items[args.slice]
    record(root, "slice", plan=plan.path.stem, slice=args.slice, title=item["title"], previous=current, status=target,
           reversibility=item["fields"].get("reversibility"), pr=item["fields"].get("pr"), implementer=item["fields"].get("implementer"),
           **({"over_budget": reason} if slow else {}))

    if target == "in-progress":
        cited = [plan.items[ref] for ref in plan.refs(item, "decisions")]
        task = [f"# {item['title']}", "", f"Reversibility: {item['fields'].get('reversibility', 'two-way')}", "",
                *plan.lines[item["last_field"] + 1: next_item_line(plan, item)], "", "## Decisions this slice implements", ""]
        for decision in cited:
            task += [f"### {decision['id']}: {decision['title']}", "", *plan.lines[decision["last_field"] + 1: next_item_line(plan, decision)], ""]
        siblings = [other for other in plan.of("S") if other["id"] != args.slice and other["fields"].get("status") in OPEN_STATUSES]
        if siblings:
            task += ["## Sibling slices not merged yet", "",
                     "Each is in progress, or verified or published and not marked merged. A choice here that contradicts one of them is a finding, "
                     "even when the two merge cleanly. A slice that is already part of the base of this change needs no separate check.", ""]
            task += [f"- {other['id']} [{other['fields']['status']}] {other['title']}: {', '.join(slice_files(plan, other)) or 'files not listed'}" for other in siblings]
        path = state_dir(root) / plan.path.stem / f"{args.slice}-task.md"
        path.parent.mkdir(exist_ok=True)
        path.write_text("\n".join(task).rstrip() + "\n", encoding="utf-8")
        print(f"task statement for verification: {path.relative_to(root) if path.is_relative_to(root) else path}")
        check = main_worktree(root) / CHECK_COMMAND
        command = f"python3 {shlex.quote(str(check))}" if check.is_file() else ((read_json(root / MARKER) or {}).get("commands") or {}).get("verify")
        print(f"check command for whoever implements it, run from their worktree: {command}")
        if args.direct:
            print("you implement this slice yourself; the verify skill's reviewers stay separate subagents, so do not pass them your reasoning")
    print(f"{args.slice}: {current} -> {target}")
    if target == "merged":
        stale = [other for other in plan.of("S") if other["fields"].get("status") in ("verified", "published")]
        if stale:
            print("the base moved; these verdicts now describe a stale base:")
        for other in stale:
            how = (f"stacked on {args.slice}: retarget it to the default branch, rebase" if depends_on(plan, other, args.slice)
                   else "independent: rebase it on the default branch")
            print(f"  {other['id']} [{other['fields']['status']}] {how}, then 'slice {other['id']} in-progress', verify, and publish again")
    return 0


def next_item_line(plan: Plan, item: dict) -> int:
    later = [other["line"] for other in plan.items.values() if other["line"] > item["line"]]
    sections = [i for i, line in enumerate(plan.lines) if i > item["line"] and line.startswith(("## ", "# "))]
    return min(later + sections + [len(plan.lines)])


def cmd_size(root: Path, args: argparse.Namespace) -> int:
    contract = read_json(root / CONTRACT) or {}
    # The backlog is a record of what was deferred, not part of the change a reviewer has to hold.
    skip = [*LOCKFILES, BACKLOG, *[p for p in contract.get("ignore", []) if isinstance(p, str)]]
    counts: dict[str, int] = {}
    for line in git(root, "diff", "--numstat", "--no-renames", args.base).stdout.splitlines():
        added, deleted, rel = line.split("\t", 2)
        if added != "-":
            counts[rel] = int(added) + int(deleted)
    for rel in filter(None, git(root, "ls-files", "-z", "--others", "--exclude-standard").stdout.split("\0")):
        try:
            counts[rel] = len((root / rel).read_text(encoding="utf-8").splitlines())
        except (UnicodeDecodeError, OSError):
            pass
    counted = {rel: n for rel, n in counts.items() if not any(fnmatch.fnmatch(rel, p) or fnmatch.fnmatch(Path(rel).name, p) for p in skip)}
    tests = sum(n for rel, n in counted.items() if TEST_PATH_RE.search(rel))
    total = sum(counted.values()) - tests
    for rel, n in sorted(counted.items(), key=lambda kv: -kv[1])[:10]:
        print(f"  {n:5d}  {rel}{'  (test, not counted)' if TEST_PATH_RE.search(rel) else ''}")
    print(f"{total} changed line(s) against {args.base}; budget {args.budget} "
          f"({tests} line(s) of tests and fixtures, lock files, ignored paths and {BACKLOG} not counted)")
    record(root, "size", plan=plan_slug(root, args), lines=total, test_lines=tests, budget=args.budget, over=total > args.budget)
    if total > args.budget:
        print("over budget: split the slice at a seam that can be reviewed and verified on its own", file=sys.stderr)
        if total > HARD_LIMIT:
            print(f"above the hard limit of {HARD_LIMIT}: the verify skill does not start on this change", file=sys.stderr)
        return 1
    return 0


def cmd_allow_repair(root: Path, args: argparse.Namespace) -> int:
    """Record that the developer allows one more repair of a slice that reached the limit. It holds for one round."""
    plan = load_plan(root, args)
    item = plan.items.get(args.slice)
    if item is None or item["kind"] != "S" or item["fields"].get("status") != "in-progress":
        raise Blocked(f"{args.slice} is not a slice in progress in this plan")
    if not args.reason.strip():
        raise Blocked("--reason must give the developer's decision in their words")
    rounds = gather_stats(load_history(root), plan.path.stem)["slices"].get(f"{plan.path.stem} {args.slice}", {})
    if not rounds.get("stop"):
        raise Blocked(f"{args.slice} has {rounds.get('failed_rounds', 0)} failed verification(s) in a row; the limit of {rounds.get('limit', REPAIR_LIMIT)} is not reached, so no allowance is needed")
    record(root, "repair-allowed", plan=plan.path.stem, slice=args.slice, after=rounds["failed_rounds"], reason=args.reason.strip())
    print(f"{args.slice}: one more repair allowed after {rounds['failed_rounds']} failed verifications; the next failure stops the slice again")
    return 0


def cmd_log(root: Path, args: argparse.Namespace) -> int:
    for label in ("title", "note"):
        if not getattr(args, label).strip():
            raise Blocked(f"--{label} must not be empty")
    items = load_inbox(root)
    found_in = " ".join(filter(None, [plan_slug(root, args), args.slice])) or "unplanned work"
    items.append({
        "date": datetime.date.today().isoformat(), "kind": args.kind, "importance": args.importance,
        "title": args.title.strip(), "where": (args.where or "").strip() or None, "note": args.note.strip(), "found_in": found_in,
    })
    save_inbox(root, items)
    record(root, "log", plan=plan_slug(root, args), slice=args.slice, kind=args.kind, importance=args.importance,
           title=args.title.strip(), where=(args.where or "").strip() or None, note=args.note.strip())
    print(f"deferred ({len(items)} waiting for backlog-sync): {args.title.strip()}")
    return 0


def cmd_backlog_sync(root: Path, args: argparse.Namespace) -> int:
    items = load_inbox(root)
    if not items:
        print("nothing to sync")
        return 0
    path = root / BACKLOG
    text = path.read_text(encoding="utf-8") if path.is_file() else BACKLOG_HEADER
    number = max([last_backlog_id(root), *(int(n) for n in BACKLOG_RE.findall(text))])
    for entry in items:
        number += 1
        text = text.rstrip("\n") + (
            f"\n\n## B-{number:04d}: {entry['title']}\n\n- Status: open\n- Date: {entry['date']}\n- Kind: {entry['kind']}\n"
            f"- Importance: {entry['importance']}\n- Found in: {entry['found_in']}\n- Where: {entry['where'] or 'n/a'}\n\n{entry['note']}\n"
        )
        print(f"B-{number:04d}: {entry['title']}")
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")
    save_inbox(root, [], number)
    print(f"wrote {len(items)} entr{'y' if len(items) == 1 else 'ies'} to {BACKLOG}; commit it with the current slice")
    return 0


def only_test_gaps(report: dict) -> bool:
    """Whether a failed verification found nothing but criteria that no test exercises."""
    blocking = report.get("blocking") or []
    return (bool(blocking) and all(f.get("basis") == "coverage" for f in blocking)
            and not any(g.get("status") == "failed" for g in report.get("gates") or []))


def verify_over_budget(events: list[dict]) -> dict | None:
    """The last full run of the verify command, when it took longer than its budget. A round at the quick level says nothing about it."""
    timed = [e["timing"] for e in events if e.get("event") == "verify-report" and isinstance(e.get("timing"), dict)
             and isinstance(e["timing"].get("verify_seconds"), (int, float))]
    return timed[-1] if timed and timed[-1].get("over_budget") else None


def repeated_rules(group: list[dict]) -> list[str]:
    """The criteria and decisions that blocked both of the last two failed verifications: the rule is unclear, not only the code."""
    def rules(report: dict) -> set[str]:
        return {" ".join(str(f.get("criterion") or f.get("decision")).split()) for f in report.get("blocking") or []
                if f.get("basis") in ("criterion", "decision") and (f.get("criterion") or f.get("decision"))}
    decided = [g for g in group if g.get("verdict") in ("pass", "fail")][-2:]
    return sorted(rules(decided[0]) & rules(decided[1])) if len(decided) == 2 and all(g["verdict"] == "fail" for g in decided) else []


def gather_stats(events: list[dict], plan: str | None) -> dict:
    """Fold the history into the numbers that say whether the harness is working. With a plan, only that plan's work."""
    slices: dict[str, list[dict]] = {}
    for event in events:
        if event.get("event") != "verify-report":
            continue
        source = TASK_SOURCE_RE.match(str(event.get("task_source") or ""))
        key = f"{source.group(1)} {source.group(2)}" if source else "unplanned work"
        if plan is None or (source and source.group(1) == plan):
            slices.setdefault(key, []).append(event)
    mine = [e for e in events if plan is None or e.get("plan") == plan]
    reports = [e for group in slices.values() for e in group]
    by_basis: dict[str, int] = {}
    for report in reports:
        for finding in report.get("blocking") or []:
            by_basis[str(finding.get("basis"))] = by_basis.get(str(finding.get("basis")), 0) + 1
    implementers = {f"{e.get('plan')} {e.get('slice')}": e.get("implementer") for e in events
                    if e.get("event") == "slice" and e.get("status") == "in-progress" and e.get("implementer") in IMPLEMENTERS}
    allowed = {(f"{e.get('plan')} {e.get('slice')}", e.get("after")) for e in events if e.get("event") == "repair-allowed"}
    per_slice = {}
    for key, group in slices.items():
        verdicts = [g.get("verdict") for g in group]
        before_pass = verdicts[:verdicts.index("pass")] if "pass" in verdicts else verdicts
        # Failures in a row since the last pass, for any reason. An incomplete run is neither.
        decided = [v for v in verdicts if v in ("pass", "fail")]
        failed_rounds = next((i for i, v in enumerate(reversed(decided)) if v == "pass"), len(decided))
        last_fail = next((g for g in reversed(group) if g.get("verdict") == "fail"), {})
        limit = REPAIR_LIMIT + (TEST_GAP_EXTRA if failed_rounds == REPAIR_LIMIT and only_test_gaps(last_fail) else 0)
        seconds = [g.get("seconds") for report in group for g in report.get("gates") or [] if g.get("name") == "verify" and isinstance(g.get("seconds"), (int, float))]
        per_slice[key] = {"verifications": len(group), "first_verdict": verdicts[0], "passed": "pass" in verdicts,
                          "repairs": sum(v == "fail" for v in before_pass), "implementer": implementers.get(key),
                          "failed_rounds": failed_rounds, "limit": limit, "repeated_rules": repeated_rules(group), "stop": failed_rounds >= limit and (key, failed_rounds) not in allowed,
                          "verify_seconds": max(seconds) if seconds else None}
    by_implementer = {name: {"slices": sum(1 for s in per_slice.values() if s["implementer"] == name),
                             "first_pass": sum(1 for s in per_slice.values() if s["implementer"] == name and s["first_verdict"] == "pass"),
                             "repairs": sum(s["repairs"] for s in per_slice.values() if s["implementer"] == name)} for name in IMPLEMENTERS}
    logs = [e for e in mine if e.get("event") == "log"]
    kinds: dict[str, int] = {}
    for entry in logs:
        kinds[str(entry.get("kind"))] = kinds.get(str(entry.get("kind")), 0) + 1
    published = {}
    for event in events:
        if event.get("event") == "publish" and event.get("number") is not None:
            published[event["number"]] = {"url": event.get("url"), "draft": bool(event.get("draft")), "updates": published.get(event["number"], {}).get("updates", -1) + 1}
    if plan is not None:
        urls = {e.get("pr") for e in mine if e.get("event") == "slice" and e.get("pr")}
        published = {n: p for n, p in published.items() if p["url"] in urls}
    sizes = [e for e in mine if e.get("event") == "size"]
    return {
        "plan": plan,
        "slices": per_slice,
        "verifications": len(reports),
        "slices_verified": len(per_slice),
        "first_pass": sum(1 for s in per_slice.values() if s["first_verdict"] == "pass"),
        "repairs": sum(s["repairs"] for s in per_slice.values()),
        "by_implementer": by_implementer,
        "stuck": sorted(k for k, s in per_slice.items() if s["repairs"] >= 2 and not s["passed"]),
        "repairs_allowed": len([1 for key, _ in allowed if plan is None or key.startswith(f"{plan} ")]),
        "slowest_verify_command": max(((s["verify_seconds"], k) for k, s in per_slice.items() if s["verify_seconds"] is not None), default=None),
        "blocking_by_basis": dict(sorted(by_basis.items(), key=lambda kv: -kv[1])),
        "advisory": sum(len(r.get("advisory") or []) for r in reports),
        "incomplete": sum(r.get("verdict") == "incomplete" for r in reports),
        "same_context_reviews": sum(1 for r in reports for v in r.get("reviews") or [] if v.get("independence") == "same-context"),
        "reviewer_friction": sum(len(r.get("friction") or []) for r in reports),
        "logged": kinds,
        "corrections": kinds.get("correction", 0),
        "friction": kinds.get("friction", 0) + sum(len(r.get("friction") or []) for r in reports),
        "size_checks": len(sizes),
        "size_overruns": sum(bool(e.get("over")) for e in sizes),
        "pull_requests": published,
    }


def human_comments(root: Path, number: object) -> int | None:
    """Review comments and review bodies on a pull request, counted through the GitHub CLI. None when it cannot be read."""
    try:
        result = subprocess.run(["gh", "pr", "view", str(number), "--json", "comments,reviews"], cwd=root, capture_output=True, text=True, check=False)
    except FileNotFoundError:
        return None
    if result.returncode != 0:
        return None
    try:
        data = json.loads(result.stdout)
    except json.JSONDecodeError:
        return None
    return len(data.get("comments") or []) + sum(1 for review in data.get("reviews") or [] if str(review.get("body") or "").strip())


def cmd_stats(root: Path, args: argparse.Namespace) -> int:
    events = load_history(root)
    plan = None if args.all else plan_slug(root, args)
    stats = gather_stats(events, plan)
    if args.comments:
        for number, pull in stats["pull_requests"].items():
            pull["human_comments"] = human_comments(root, number)
    if args.json:
        print(json.dumps(stats, indent=2))
        return 0
    print(f"history: {len(events)} event(s) in {HISTORY}; scope: {'every plan' if plan is None else plan}")
    if not events:
        print("nothing recorded yet; the verify, publish, scope, and orchestrate tools append to the history as they run")
        return 0
    verified = stats["slices_verified"]
    print(f"verifications: {stats['verifications']} across {verified} slice(s); {stats['incomplete']} incomplete")
    print(f"first-pass verify: {stats['first_pass']} of {verified}")
    print(f"repairs: {stats['repairs']} in total" + (f"; stuck after two repairs: {', '.join(stats['stuck'])}" if stats["stuck"] else ""))
    for key, entry in stats["slices"].items():
        slow = f", verify command up to {entry['verify_seconds']} s" if entry["verify_seconds"] is not None else ""
        print(f"  {key}: {entry['verifications']} verification(s), {entry['repairs']} repair(s), {'passed' if entry['passed'] else 'not passed'}{slow}")
    if stats["repairs_allowed"]:
        print(f"repairs the developer allowed past the limit: {stats['repairs_allowed']}")
    for name, label in (("orchestrator", "implemented by the orchestrator"), ("subagent", "implemented by a subagent")):
        entry = stats["by_implementer"][name]
        if entry["slices"]:
            print(f"{label}: {entry['slices']} slice(s), {entry['first_pass']} passed first time, {entry['repairs']} repair(s)")
    basis = ", ".join(f"{name} {count}" for name, count in stats["blocking_by_basis"].items()) or "none"
    print(f"blocking findings by basis: {basis}")
    print(f"advisory findings: {stats['advisory']}; reviews in the author's context: {stats['same_context_reviews']}")
    print(f"developer corrections logged: {stats['corrections']}; friction reports: {stats['friction']}")
    print(f"size checks over budget: {stats['size_overruns']} of {stats['size_checks']}")
    logged = ", ".join(f"{kind} {count}" for kind, count in sorted(stats["logged"].items())) or "none"
    print(f"deferred findings by kind: {logged}")
    pulls = stats["pull_requests"]
    print(f"pull requests published: {len(pulls)}")
    if args.comments:
        known = [p["human_comments"] for p in pulls.values() if p.get("human_comments") is not None]
        for number, pull in pulls.items():
            count = pull.get("human_comments")
            print(f"  #{number}: {'comments not readable' if count is None else f'{count} review comment(s)'}")
        print(f"pull requests with no review comment: {sum(1 for c in known if c == 0)} of {len(known)} readable")
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--version", action="version", version=VERSION)
    common = argparse.ArgumentParser(add_help=False)
    common.add_argument("--root", default=".", help="project root (default: current directory)")
    common.add_argument("--plan", help="plan slug under .claude/plans (default: the current plan)")
    sub = parser.add_subparsers(dest="command", required=True)

    sub.add_parser("status", parents=[common], help="where the work stands and the next action").set_defaults(run=cmd_status)
    slice_parser = sub.add_parser("slice", parents=[common], help="move a slice to its next status")
    slice_parser.add_argument("slice", help="for example S1")
    slice_parser.add_argument("status", choices=SLICE_STATUSES[1:])
    slice_parser.add_argument("--direct", action="store_true",
                              help=f"with in-progress: you implement the slice yourself; only a two-way slice of at most {DIRECT_LIMIT} estimated lines, with no other slice in progress")
    slice_parser.add_argument("--over-budget", metavar="REASON",
                              help="with in-progress, when the verify command is over its time budget: this slice makes it faster, or the developer's words for waiting")
    slice_parser.set_defaults(run=cmd_slice)
    size = sub.add_parser("size", parents=[common], help="changed lines against the slice budget")
    size.add_argument("--base", default="HEAD", help="commit to measure from (default: HEAD)")
    size.add_argument("--budget", type=int, default=SLICE_BUDGET)
    size.set_defaults(run=cmd_size)
    allow = sub.add_parser("allow-repair", parents=[common], help=f"the developer allows one more repair after {REPAIR_LIMIT} failed verifications in a row")
    allow.add_argument("slice", help="for example S1")
    allow.add_argument("--reason", required=True, help="the developer's decision, in their words")
    allow.set_defaults(run=cmd_allow_repair)
    log = sub.add_parser("log", parents=[common], help="defer a finding without touching tracked files")
    log.add_argument("--kind", required=True, choices=KINDS)
    log.add_argument("--importance", required=True, choices=IMPORTANCE)
    log.add_argument("--title", required=True)
    log.add_argument("--note", required=True, help="what was seen, why it matters, and why it can wait; Markdown, so put code in backticks")
    log.add_argument("--where", help="path:line")
    log.add_argument("--slice", help="the slice during which it was found")
    log.set_defaults(run=cmd_log)
    sub.add_parser("backlog-sync", parents=[common], help="move deferred findings into docs/backlog.md").set_defaults(run=cmd_backlog_sync)
    stats = sub.add_parser("stats", parents=[common], help="what the run history shows about this work")
    stats.add_argument("--all", action="store_true", help="every plan in the project, not only the current one")
    stats.add_argument("--comments", action="store_true", help="also count review comments per pull request through the GitHub CLI")
    stats.add_argument("--json", action="store_true", help="print the numbers as JSON")
    stats.set_defaults(run=cmd_stats)

    args = parser.parse_args()
    root = Path(args.root).resolve()
    if not root.is_dir():
        parser.error(f"--root {args.root!r} is not a directory")
    try:
        return args.run(root, args)
    except Blocked as exc:
        print(f"blocked: {exc}", file=sys.stderr)
        return 3


if __name__ == "__main__":
    sys.exit(main())
