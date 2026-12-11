#!/usr/bin/env python3
"""Deterministic state for the orchestrate skill: slices, their gates, and deferred findings.

The plan is written and approved by the scope skill, as .claude/plans/<slug>.md. This tool reads
that plan, refuses to start work the developer has not approved, guards each slice transition with
the verify and publish results, and keeps deferred findings out of the way of the current goal.
Standard library only.

Usage:
  orchestrate.py status                     where the work stands and the next action
  orchestrate.py slice S1 STATUS            move a slice: in-progress, verified, published, merged
  orchestrate.py size [--base REF]          changed lines against the slice budget
  orchestrate.py log --kind K --importance I --title T --note N [--where PATH:LINE]
                                            defer a finding without touching tracked files
  orchestrate.py backlog-sync               move deferred findings into docs/backlog.md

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
import subprocess
import sys
from pathlib import Path

VERSION = "0.1.0"

PLANS_DIR = ".claude/plans"
WORK_DIR = ".orchestrate/work"
INBOX = ".orchestrate/work/inbox.json"
SCAFFOLD_TOOL = ".orchestrate/scaffold.py"
VERIFY_REPORT = ".orchestrate/verify/report.json"
PUBLISH_RESULT = ".orchestrate/publish/result.json"
LEDGER = "docs/decisions.md"
BACKLOG = "docs/backlog.md"
CONTRACT = "architecture.json"

SLICE_BUDGET = 400
SLICE_STATUSES = ("planned", "in-progress", "verified", "published", "merged")
KINDS = ("design-flaw", "optimization", "tech-debt", "test-gap", "question", "follow-up", "learning")
IMPORTANCE = ("high", "medium", "low")
LOCKFILES = ("package-lock.json", "pnpm-lock.yaml", "yarn.lock", "uv.lock", "Cargo.lock", "go.sum", "poetry.lock", "Gemfile.lock", "*.lock")

ITEM_RE = re.compile(r"^### ([PS])(\d+): (\S.*)$")
FIELD_RE = re.compile(r"^- ([A-Za-z][A-Za-z ]*): ?(.*)$")
BACKLOG_RE = re.compile(r"^## B-(\d{4,}): ", re.M)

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


def scaffolded(root: Path) -> bool:
    tool = root / SCAFFOLD_TOOL
    return tool.is_file() and subprocess.run([sys.executable, str(tool), "status"], cwd=root, capture_output=True, check=False).returncode == 0


def plan_slug(root: Path, args: argparse.Namespace) -> str | None:
    if args.plan:
        return args.plan
    current = root / PLANS_DIR / ".current"
    return current.read_text(encoding="utf-8").strip() or None if current.is_file() else None


def state_dir(root: Path) -> Path:
    """Ignored state: the project-wide inbox and each plan's task statements."""
    base = root / WORK_DIR
    base.mkdir(parents=True, exist_ok=True)
    (base / ".gitignore").write_text("*\n", encoding="utf-8")
    return base


def load_inbox(root: Path) -> list[dict]:
    items = (read_json(root / INBOX) or {}).get("items", [])
    return items if isinstance(items, list) else []


def save_inbox(root: Path, items: list[dict]) -> None:
    state_dir(root)
    (root / INBOX).write_text(json.dumps({"items": items}, indent=2) + "\n", encoding="utf-8")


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


def plan_errors(root: Path, plan: Plan) -> list[str]:
    """What must hold before and while slices are implemented. The scope skill validates the rest."""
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
        if value.startswith("D-") and not re.search(rf"^## {re.escape(value)}: ", ledger, re.M):
            errors.append(f"{decision['id']} names {value}, which is not in {LEDGER}")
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
    errors = plan_errors(root, plan)
    if errors:
        return f"plan: {errors[0]}"
    pending = [d["id"] for d in plan.of("P") if d["fields"].get("ledger") == "yes"]
    if pending:
        return f"record {', '.join(pending)} in {LEDGER} and write each id into the plan's 'Ledger' field, on the first slice's branch"
    for item in plan.of("S"):
        status = item["fields"]["status"]
        blocked = [r for r in plan.refs(item, "depends on") if plan.items[r]["fields"]["status"] in ("planned", "in-progress")]
        if status == "planned" and not blocked:
            return f"implement: start {item['id']} ({item['title']}) with 'slice {item['id']} in-progress'"
        if status == "in-progress":
            return f"implement: finish {item['id']}, run 'backlog-sync', run the verify skill, then 'slice {item['id']} verified'"
        if status == "verified":
            return f"publish: run the publish skill for {item['id']}, then 'slice {item['id']} published'"
    tail = f"; {waiting} deferred finding(s) stay in the inbox and ship with the next slice in this project" if waiting else ""
    return f"done: every slice is published; report the pull requests and the deferred findings{tail}"


# ------------------------------------------------------------------------- commands


def load_plan(root: Path, args: argparse.Namespace, required: bool = True) -> Plan | None:
    slug = plan_slug(root, args)
    path = root / PLANS_DIR / f"{slug}.md" if slug else None
    if path is None or not path.is_file():
        if required:
            raise Blocked(f"there is no plan{f' {slug!r}' if slug else ''} under {PLANS_DIR}; the scope skill writes it")
        return None
    return Plan(path)


def cmd_status(root: Path, args: argparse.Namespace) -> int:
    plan = load_plan(root, args, required=False)
    waiting = len(load_inbox(root))
    if plan:
        print(f"plan: {plan.path.relative_to(root)} [{plan.fields.get('status', '?')}]")
        for decision in plan.of("P"):
            print(f"  {decision['id']} [{decision['fields'].get('status', '?')}] {decision['title']}")
        for item in plan.of("S"):
            extra = f" {item['fields']['pr']}" if item["fields"].get("pr") else ""
            print(f"  {item['id']} [{item['fields'].get('status', '?')}] {item['title']}{extra}")
    else:
        print("plan: none")
    print(f"deferred findings not yet in {BACKLOG}: {waiting}")
    print(f"next: {next_action(root, plan, waiting)}")
    return 0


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

    plan.set(args.slice, "Status", target)
    errors = plan_errors(root, plan)
    if errors:
        for error in errors:
            print(f"error: {plan.path.name}: {error}", file=sys.stderr)
        return 1
    plan.save()

    if target == "in-progress":
        cited = [plan.items[ref] for ref in plan.refs(item, "decisions")]
        task = [f"# {item['title']}", "", *plan.lines[item["last_field"] + 1: next_item_line(plan, item)], "", "## Decisions this slice implements", ""]
        for decision in cited:
            task += [f"### {decision['id']}: {decision['title']}", "", *plan.lines[decision["last_field"] + 1: next_item_line(plan, decision)], ""]
        path = state_dir(root) / plan.path.stem / f"{args.slice}-task.md"
        path.parent.mkdir(exist_ok=True)
        path.write_text("\n".join(task).rstrip() + "\n", encoding="utf-8")
        print(f"task statement for verification: {path.relative_to(root)}")
    print(f"{args.slice}: {current} -> {target}")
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
    total = sum(counted.values())
    for rel, n in sorted(counted.items(), key=lambda kv: -kv[1])[:10]:
        print(f"  {n:5d}  {rel}")
    print(f"{total} changed line(s) against {args.base}; budget {args.budget} (lock files, ignored paths and {BACKLOG} not counted)")
    if total > args.budget:
        print("over budget: split the slice at a seam that can be reviewed and verified on its own", file=sys.stderr)
        return 1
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
    print(f"deferred ({len(items)} waiting for backlog-sync): {args.title.strip()}")
    return 0


def cmd_backlog_sync(root: Path, args: argparse.Namespace) -> int:
    items = load_inbox(root)
    if not items:
        print("nothing to sync")
        return 0
    path = root / BACKLOG
    text = path.read_text(encoding="utf-8") if path.is_file() else BACKLOG_HEADER
    number = max((int(n) for n in BACKLOG_RE.findall(text)), default=0)
    for entry in items:
        number += 1
        text = text.rstrip("\n") + (
            f"\n\n## B-{number:04d}: {entry['title']}\n\n- Status: open\n- Date: {entry['date']}\n- Kind: {entry['kind']}\n"
            f"- Importance: {entry['importance']}\n- Found in: {entry['found_in']}\n- Where: {entry['where'] or 'n/a'}\n\n{entry['note']}\n"
        )
        print(f"B-{number:04d}: {entry['title']}")
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")
    save_inbox(root, [])
    print(f"wrote {len(items)} entr{'y' if len(items) == 1 else 'ies'} to {BACKLOG}; commit it with the current slice")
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
    slice_parser.set_defaults(run=cmd_slice)
    size = sub.add_parser("size", parents=[common], help="changed lines against the slice budget")
    size.add_argument("--base", default="HEAD", help="commit to measure from (default: HEAD)")
    size.add_argument("--budget", type=int, default=SLICE_BUDGET)
    size.set_defaults(run=cmd_size)
    log = sub.add_parser("log", parents=[common], help="defer a finding without touching tracked files")
    log.add_argument("--kind", required=True, choices=KINDS)
    log.add_argument("--importance", required=True, choices=IMPORTANCE)
    log.add_argument("--title", required=True)
    log.add_argument("--note", required=True, help="what was seen, why it matters, and why it can wait")
    log.add_argument("--where", help="path:line")
    log.add_argument("--slice", help="the slice during which it was found")
    log.set_defaults(run=cmd_log)
    sub.add_parser("backlog-sync", parents=[common], help="move deferred findings into docs/backlog.md").set_defaults(run=cmd_backlog_sync)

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
