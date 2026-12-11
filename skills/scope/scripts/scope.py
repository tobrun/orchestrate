#!/usr/bin/env python3
"""Deterministic half of the orchestrate scope skill: the plan file and its rules.

A plan is one Markdown file under .claude/plans/ at the project root. This tool creates it,
validates it, propagates a changed decision to everything that rests on it, records approval,
and proves that scoping changed no project file. Standard library only.

Usage:
  scope.py start "TITLE"        create a plan from the template and make it current
  scope.py list                 every plan with its status
  scope.py status               the current plan and the next step
  scope.py check                validate the plan and confirm the project is untouched
  scope.py invalidate P3        mark every decision that rests on P3 for re-evaluation
  scope.py approve              record the developer's approval
  scope.py rebaseline           accept the project's current files as the read-only baseline

Every command accepts --root (default: current directory) and --plan SLUG (default: the current plan).
Exit codes: 0 success, 1 a check failed, 2 usage error, 3 blocked.
"""

from __future__ import annotations

import argparse
import datetime
import hashlib
import json
import re
import subprocess
import sys
from pathlib import Path

VERSION = "0.1.0"

PLANS_DIR = ".claude/plans"
LEDGER = "docs/decisions.md"
SLICE_BUDGET = 400
PLAN_STATUSES = ("draft", "approved")
DECISION_STATUSES = ("proposed", "accepted", "needs-input", "invalidated")
SLICE_STATUSES = ("planned", "in-progress", "verified", "published", "merged")
DECIDERS = ("agent", "human")
REQUIRED_SECTIONS = ("## Goal", "## Context", "## Decisions", "## Slices", "## Out of scope")

ITEM_RE = re.compile(r"^### ([PS])(\d+): (\S.*)$")
FIELD_RE = re.compile(r"^- ([A-Za-z][A-Za-z ]*): ?(.*)$")


class Blocked(Exception):
    pass


def manifest(root: Path) -> dict[str, str] | None:
    """Content hash of every tracked or untracked, non-ignored file. None outside a git repository."""
    result = subprocess.run(["git", "ls-files", "-z", "--cached", "--others", "--exclude-standard"], cwd=root, capture_output=True, text=True, check=False)
    if result.returncode != 0:
        return None
    files = {}
    for rel in sorted(set(filter(None, result.stdout.split("\0")))):
        path = root / rel
        if path.is_file():
            files[rel] = hashlib.sha256(path.read_bytes()).hexdigest()
    return files


def slugify(text: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-")[:48]


class Plan:
    """A plan file, parsed just far enough to validate it and update fields in place."""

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

    def set_header(self, key: str, value: str) -> None:
        if key.lower() not in self.header:
            raise Blocked(f"the plan header has no '{key}' field; restore the template's header")
        self.lines[self.header[key.lower()]] = f"- {key}: {value}"
        self._parse()

    def save(self) -> None:
        self.path.write_text("\n".join(self.lines) + "\n", encoding="utf-8")

    def dependents(self, decision_id: str) -> list[str]:
        affected: list[str] = []
        for decision in self.of("P"):
            if any(ref == decision_id or ref in affected for ref in self.refs(decision, "depends on")):
                affected.append(decision["id"])
        return affected


def check_plan(root: Path, plan: Plan) -> list[str]:
    errors: list[str] = []
    text = "\n".join(plan.lines)
    if "{{" in text:
        errors.append("template placeholders in {{ }} remain")
    errors += [f"section '{s}' is missing" for s in REQUIRED_SECTIONS if not re.search(rf"^{re.escape(s)}\s*$", text, re.M)]
    for key in ("status", "created", "approved"):
        if key not in plan.fields:
            errors.append(f"the header is missing '- {key.capitalize()}:'")
    if plan.fields.get("status") not in (None, *PLAN_STATUSES):
        errors.append(f"plan status must be one of {', '.join(PLAN_STATUSES)}")
    errors += [f"{i} is defined twice" for i in sorted({i for i in plan.order if plan.order.count(i) > 1})]

    ledger_path = root / LEDGER
    ledger = ledger_path.read_text(encoding="utf-8") if ledger_path.is_file() else None
    decisions, slices = plan.of("P"), plan.of("S")
    for kind, items in (("P", decisions), ("S", slices)):
        for expected, item in enumerate(items, start=1):
            if item["number"] != expected:
                errors.append(f"found {item['id']} where {kind}{expected} belongs; number top-down without gaps")
                break
    for item in decisions + slices:
        for ref in plan.refs(item, "depends on"):
            target = plan.items.get(ref)
            if target is None or target["kind"] != item["kind"]:
                errors.append(f"{item['id']} depends on {ref}, which is not a {'decision' if item['kind'] == 'P' else 'slice'} in this plan")
            elif target["number"] >= item["number"]:
                errors.append(f"{item['id']} depends on {ref}; dependencies point upward only, to earlier entries")

    for decision in decisions:
        did, fields = decision["id"], decision["fields"]
        for key in ("status", "depends on", "decided by", "ledger"):
            if not fields.get(key):
                errors.append(f"{did} is missing field '{key}'")
        status = fields.get("status", "")
        if status and status not in DECISION_STATUSES:
            errors.append(f"{did} status '{status}' is not one of {', '.join(DECISION_STATUSES)}")
        if fields.get("decided by") and fields["decided by"].split()[0].lower() not in DECIDERS:
            errors.append(f"{did} 'decided by' must start with agent or human")
        ledger_value = fields.get("ledger", "")
        if ledger_value and not re.fullmatch(r"no|yes|D-\d{4,}", ledger_value):
            errors.append(f"{did} ledger must be exactly 'no', 'yes', or the id it was recorded under, such as 'D-0012'; got '{ledger_value}'")
        elif ledger_value != "no" and ledger_value and ledger is None:
            errors.append(f"{did} is marked for the ledger, but this project has no {LEDGER}; use 'no' or run the scaffold skill")
        elif ledger_value.startswith("D-") and not re.search(rf"^## {ledger_value}: ", ledger or "", re.M):
            errors.append(f"{did} names {ledger_value}, which is not in {LEDGER}")
        body = " ".join(decision["body"])
        if status != "needs-input" and "Recommendation" not in body:
            errors.append(f"{did} has no 'Recommendation'; every decision is pre-selected with a default")
        if status != "needs-input" and "<details>" not in body:
            errors.append(f"{did} has no collapsed 'Alternatives considered'; a choice with no alternative is not a decision")
        if status == "needs-input" and "Question" not in body:
            errors.append(f"{did} needs input but states no 'Question'")
        if status != "invalidated":
            for ref in plan.refs(decision, "depends on"):
                if ref in plan.items and plan.items[ref]["fields"].get("status") == "invalidated":
                    errors.append(f"{did} rests on {ref}, which is invalidated; re-evaluate top-down, {ref} first")

    if not slices:
        errors.append("the plan has no slices")
    for item in slices:
        sid, fields = item["id"], item["fields"]
        for key in ("status", "depends on", "decisions", "size"):
            if not fields.get(key):
                errors.append(f"{sid} is missing field '{key}'")
        if fields.get("status") and fields["status"] not in SLICE_STATUSES:
            errors.append(f"{sid} status '{fields['status']}' is not one of {', '.join(SLICE_STATUSES)}")
        for ref in plan.refs(item, "decisions"):
            if ref not in plan.items or plan.items[ref]["kind"] != "P":
                errors.append(f"{sid} cites {ref}, which is not a decision in this plan")
        size = re.match(r"~?(\d+)", fields.get("size", ""))
        if fields.get("size") and not size:
            errors.append(f"{sid} size must be an estimate in changed lines, for example '~250'")
        elif size and int(size.group(1)) > SLICE_BUDGET and not fields.get("oversize reason"):
            errors.append(f"{sid} is estimated at {size.group(1)} lines; split it, or add an 'Oversize reason' field (budget {SLICE_BUDGET})")
        if "Acceptance" not in " ".join(item["body"]):
            errors.append(f"{sid} has no 'Acceptance' criteria; they become the task statement for verification")

    if plan.fields.get("status") == "approved":
        unsettled = [d["id"] for d in decisions if d["fields"].get("status") != "accepted"]
        if unsettled:
            errors.append(f"the plan is approved but {', '.join(unsettled)} is not accepted; run 'approve' again after settling them")
    return errors


def baseline_errors(root: Path, plan: Plan) -> list[str]:
    """Scoping is read-only: while the plan is a draft, no project file may differ from when it was started.

    Once approved, the plan belongs to implementation, which changes files by design.
    """
    plan_path = plan.path
    sidecar = plan_path.with_suffix(".baseline")
    now = manifest(root)
    if plan.fields.get("status") == "approved" or now is None or not sidecar.is_file():
        return []
    before = json.loads(sidecar.read_text(encoding="utf-8")).get("baseline") or {}
    changed = sorted(p for p in set(before) | set(now) if before.get(p) != now.get(p))
    if not changed:
        return []
    shown = ", ".join(changed[:8]) + (" ..." if len(changed) > 8 else "")
    return [f"project files changed while scoping ({shown}); scoping is read-only. Undo your changes, or run 'rebaseline' if the developer made them"]


# ------------------------------------------------------------------------- commands


def plan_path(root: Path, args: argparse.Namespace) -> Path:
    base = root / PLANS_DIR
    slug = args.plan
    if not slug:
        current = base / ".current"
        if not current.is_file():
            raise Blocked("no plan is open; run 'scope.py start \"TITLE\"'")
        slug = current.read_text(encoding="utf-8").strip()
    path = base / f"{slug}.md"
    if not path.is_file():
        raise Blocked(f"plan '{slug}' does not exist under {PLANS_DIR}")
    return path


def next_step(root: Path, plan: Plan) -> str:
    if any("{{" in line for line in plan.lines):
        return "explore the project, then replace every {{ }} placeholder in the plan"
    statuses = {s: [d["id"] for d in plan.of("P") if d["fields"].get("status") == s] for s in DECISION_STATUSES}
    if statuses["invalidated"]:
        return f"re-evaluate {statuses['invalidated'][0]} (invalidated by a change above it), then the ones below it"
    errors = check_plan(root, plan) + baseline_errors(root, plan)
    if errors:
        return f"fix {len(errors)} problem(s) reported by 'check'"
    if statuses["needs-input"]:
        return f"the developer must answer {', '.join(statuses['needs-input'])}"
    if plan.fields.get("status") != "approved":
        return "present the plan and wait for the developer's approval, then run 'approve'"
    return "approved: hand the plan to the orchestrate skill for implementation"


def cmd_start(root: Path, args: argparse.Namespace) -> int:
    title = args.title.strip()
    slug = slugify(title)
    if not slug:
        raise Blocked("the title must contain letters or digits")
    base = root / PLANS_DIR
    path = base / f"{slug}.md"
    if path.exists():
        raise Blocked(f"plan '{slug}' already exists; continue it with --plan {slug} or choose another title")
    base.mkdir(parents=True, exist_ok=True)
    (base / ".gitignore").write_text("*\n", encoding="utf-8")
    template = (Path(__file__).resolve().parent.parent / "assets" / "plan.md").read_text(encoding="utf-8")
    path.write_text(template.replace("{{ title }}", title).replace("{{ created }}", datetime.date.today().isoformat()), encoding="utf-8")
    path.with_suffix(".baseline").write_text(json.dumps({"baseline": manifest(root)}) + "\n", encoding="utf-8")
    (base / ".current").write_text(slug + "\n", encoding="utf-8")
    print(f"plan: {PLANS_DIR}/{slug}.md")
    print(f"next: {next_step(root, Plan(path))}")
    return 0


def cmd_list(root: Path, _args: argparse.Namespace) -> int:
    base = root / PLANS_DIR
    current = (base / ".current").read_text(encoding="utf-8").strip() if (base / ".current").is_file() else None
    plans = sorted(base.glob("*.md")) if base.is_dir() else []
    for path in plans:
        plan = Plan(path)
        slices = plan.of("S")
        done = sum(1 for s in slices if s["fields"].get("status") in ("published", "merged"))
        print(f"{'*' if path.stem == current else ' '} {path.stem}  [{plan.fields.get('status', '?')}]  {done}/{len(slices)} slice(s) published")
    if not plans:
        print("no plans")
    return 0


def cmd_status(root: Path, args: argparse.Namespace) -> int:
    path = plan_path(root, args)
    plan = Plan(path)
    print(f"plan: {path.relative_to(root)} [{plan.fields.get('status', '?')}]")
    for item in plan.of("P") + plan.of("S"):
        print(f"  {item['id']} [{item['fields'].get('status', '?')}] {item['title']}")
    print(f"next: {next_step(root, plan)}")
    return 0


def cmd_check(root: Path, args: argparse.Namespace) -> int:
    path = plan_path(root, args)
    plan = Plan(path)
    errors = [f"{path.name}: {e}" for e in check_plan(root, plan)] + baseline_errors(root, plan)
    for error in errors:
        print(f"error: {error}", file=sys.stderr)
    if errors:
        return 1
    untouched = "approved, implementation may change files" if plan.fields.get("status") == "approved" else "no project file changed"
    print(f"ok: {len(plan.of('P'))} decision(s), {len(plan.of('S'))} slice(s); {untouched}")
    return 0


def cmd_invalidate(root: Path, args: argparse.Namespace) -> int:
    plan = Plan(plan_path(root, args))
    if args.decision not in plan.items or plan.items[args.decision]["kind"] != "P":
        raise Blocked(f"{args.decision} is not a decision in this plan")
    affected = plan.dependents(args.decision)
    for decision_id in affected:
        plan.set(decision_id, "Status", "invalidated")
    was_approved = plan.fields.get("status") == "approved"
    if was_approved:
        plan.set_header("Status", "draft")
        plan.set_header("Approved", "no")
        # Implementation may have changed files since approval; the read-only rule restarts from here.
        plan.path.with_suffix(".baseline").write_text(json.dumps({"baseline": manifest(root)}) + "\n", encoding="utf-8")
    plan.save()
    print(f"{args.decision} changed. Decisions above it are untouched.")
    print("invalidated, re-evaluate in this order:" if affected else "no decision rests on it.")
    for decision_id in affected:
        print(f"  {decision_id}: {plan.items[decision_id]['title']}")
    touched = [s for s in plan.of("S") if set(plan.refs(s, "decisions")) & {args.decision, *affected}]
    if touched:
        print("slices to revisit:")
    for item in touched:
        started = "" if item["fields"].get("status") == "planned" else f" - already {item['fields'].get('status')}; its work may need to change"
        print(f"  {item['id']}: {item['title']}{started}")
    if was_approved:
        print("the plan is a draft again and needs the developer's approval")
    return 0


def cmd_approve(root: Path, args: argparse.Namespace) -> int:
    path = plan_path(root, args)
    plan = Plan(path)
    if plan.fields.get("status") == "approved" and not check_plan(root, plan):
        print(f"already approved: {path.relative_to(root)}")
        return 0
    plan.set_header("Status", "draft")  # Validate as a draft; approval is recorded only if everything holds.
    errors = [f"{path.name}: {e}" for e in check_plan(root, plan)] + baseline_errors(root, plan)
    open_items = [d["id"] for d in plan.of("P") if d["fields"].get("status") in ("needs-input", "invalidated")]
    if open_items:
        errors.append(f"{', '.join(open_items)} must be settled before the plan can be approved")
    for error in errors:
        print(f"error: {error}", file=sys.stderr)
    if errors:
        return 1
    accepted = [d["id"] for d in plan.of("P") if d["fields"]["status"] == "proposed"]
    for decision_id in accepted:
        plan.set(decision_id, "Status", "accepted")
    plan.set_header("Status", "approved")
    plan.set_header("Approved", datetime.date.today().isoformat())
    plan.save()
    print(f"approved: {path.relative_to(root)}")
    to_record = [d["id"] for d in plan.of("P") if d["fields"]["ledger"] == "yes"]
    if to_record:
        print(f"to be recorded in {LEDGER} by the orchestrate skill before the first slice starts: {', '.join(to_record)}")
    return 0


def cmd_rebaseline(root: Path, args: argparse.Namespace) -> int:
    path = plan_path(root, args)
    path.with_suffix(".baseline").write_text(json.dumps({"baseline": manifest(root)}) + "\n", encoding="utf-8")
    print("baseline reset to the project's current files")
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--version", action="version", version=VERSION)
    common = argparse.ArgumentParser(add_help=False)
    common.add_argument("--root", default=".", help="project root (default: current directory)")
    common.add_argument("--plan", help="plan slug (default: the current plan)")
    sub = parser.add_subparsers(dest="command", required=True)
    start = sub.add_parser("start", parents=[common], help="create a plan from the template and make it current")
    start.add_argument("title")
    start.set_defaults(run=cmd_start)
    for name, func, text in (("list", cmd_list, "every plan with its status"), ("status", cmd_status, "the current plan and the next step"),
                             ("check", cmd_check, "validate the plan and confirm the project is untouched"),
                             ("approve", cmd_approve, "record the developer's approval"),
                             ("rebaseline", cmd_rebaseline, "accept the project's current files as the read-only baseline")):
        sub.add_parser(name, parents=[common], help=text).set_defaults(run=func)
    invalidate = sub.add_parser("invalidate", parents=[common], help="mark every decision that rests on one for re-evaluation")
    invalidate.add_argument("decision", help="the decision that changed, for example P3")
    invalidate.set_defaults(run=cmd_invalidate)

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
