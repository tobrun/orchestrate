#!/usr/bin/env python3
"""Deterministic half of the orchestrate scope skill: the plan file and its rules.

A plan is one Markdown file under .claude/plans/ at the project root. This tool creates it,
validates it, propagates a changed decision to everything that rests on it, records approval,
and proves that scoping changed no project file. Standard library only.

Usage:
  scope.py start "TITLE"        create a plan from the template and make it current
  scope.py list                 every plan with its status
  scope.py status               the current plan and the next step
  scope.py challenge            extract the slices for an independent challenge of the acceptance criteria
  scope.py check                validate the plan and the challenge, and confirm the project is untouched
  scope.py invalidate P3        mark every decision that rests on P3 for re-evaluation
  scope.py approve              record the developer's approval; --answer Q1: the approval of the orchestrate skill's decider
  scope.py rebaseline           accept the project's current files as the read-only baseline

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

VERSION = "0.8.0"

PLANS_DIR = ".claude/plans"
LEDGER = "docs/decisions.md"
CONTRACT = "architecture.json"
FEATURES = "docs/features.md"
HISTORY_DIR = ".orchestrate/history"
DECIDER_DIR = ".orchestrate/work"
HISTORY_SCHEMA = "orchestrate-history/v1"
CHALLENGE_SCHEMA = "orchestrate-scope-challenge/v1"
CHALLENGE_PROBLEMS = ("not-observable", "no-concrete-value", "passes-when-broken", "other")
INDEPENDENCE = ("subagent", "same-context")
REVERSIBILITY = ("two-way", "one-way")
# Fields the orchestrate skill moves after approval; they are not part of what was challenged.
MOVING_FIELDS = ("status", "branch", "pr", "implementer")
# The size to aim for. Above it 'check' prints a note; nothing refuses a larger slice.
SLICE_BUDGET = 400
# A plan this small is one the developer reads whole when approving it, so a separate challenge of its criteria adds
# a subagent and no second reader. The orchestrate and verify skills use the same number for a small change.
SMALL_PLAN_LIMIT = 80
# Above this many acceptance criteria a slice is either too large or its criteria describe the implementation.
# Every criterion is something verification can block on, so the tool says so; it does not refuse.
CRITERIA_NOTE_ABOVE = 7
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
                 "tool": "scope", "event": event, **data}
        with (directory / "events.jsonl").open("a", encoding="utf-8") as handle:
            handle.write(json.dumps(entry) + "\n")
    except OSError:
        pass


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

    def end(self, item: dict) -> int:
        """The line after an item's last line: the next item or section, or the end of the file."""
        later = [other["line"] for other in self.items.values() if other["line"] > item["line"]]
        sections = [i for i, line in enumerate(self.lines) if i > item["line"] and line.startswith(("## ", "# "))]
        return min(later + sections + [len(self.lines)])

    def raw(self, item: dict) -> list[str]:
        """An item's lines below its fields, fenced blocks included."""
        return self.lines[item["last_field"] + 1: self.end(item)]

    def files(self, item: dict) -> list[str]:
        """The paths a slice's 'Files:' entry names: comma-separated on its line, or one per bullet below it."""
        found: list[str] = []
        collecting = False
        for line in self.raw(item):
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

    def criteria(self, item: dict) -> list[str]:
        """A slice's acceptance criteria: the bullets under 'Acceptance:', each with its continuation lines."""
        found: list[str] = []
        collecting = False
        for line in self.raw(item):
            stripped = line.strip()
            if stripped.startswith("Acceptance:"):
                collecting = True
            elif collecting and stripped.startswith(("- ", "* ")):
                found.append(stripped[2:].strip())
            elif collecting and stripped and line[:1].isspace() and found:
                found[-1] += " " + stripped
            elif collecting and stripped:
                break
        return found

    def criteria_hashes(self) -> list[str]:
        """One hash for each criterion in the plan, whichever slice holds it, with spacing ignored."""
        return sorted({hashlib.sha256(" ".join(text.split()).encode()).hexdigest() for item in self.of("S") for text in self.criteria(item)})

    def slices_text(self) -> str:
        """The Slices section as it was challenged: everything but the fields implementation moves."""
        start = next((i for i, line in enumerate(self.lines) if line.rstrip() == "## Slices"), None)
        if start is None:
            return ""
        end = next((i for i in range(start + 1, len(self.lines)) if self.lines[i].startswith(("## ", "# "))), len(self.lines))
        kept = []
        for line in self.lines[start:end]:
            field = FIELD_RE.fullmatch(line.rstrip())
            if not (field and field.group(1).strip().lower() in MOVING_FIELDS):
                kept.append(line.rstrip())
        return "\n".join(kept).strip() + "\n"

    def slices_hash(self) -> str:
        return hashlib.sha256(self.slices_text().encode()).hexdigest()

    def dependents(self, decision_id: str) -> list[str]:
        affected: list[str] = []
        for decision in self.of("P"):
            if any(ref == decision_id or ref in affected for ref in self.refs(decision, "depends on")):
                affected.append(decision["id"])
        return affected


def module_of(contract: dict, path: str) -> str | None:
    modules = contract.get("modules") if isinstance(contract.get("modules"), dict) else {}
    for name, module in modules.items():
        for owned in module.get("paths", []) if isinstance(module, dict) else []:
            if isinstance(owned, str) and (path == owned or path.startswith(owned.strip("/") + "/") or fnmatch.fnmatch(path, owned)):
                return name
    return None


def feature_names(root: Path) -> set[str] | None:
    """Feature names from the project's feature map, lowercased. None when the project has no map."""
    path = root / FEATURES
    if not path.is_file():
        return None
    names = set()
    for line in path.read_text(encoding="utf-8").splitlines():
        cells = [cell.strip() for cell in line.strip().strip("|").split("|")] if line.startswith("|") else []
        if len(cells) >= 2 and cells[0].lower() != "feature" and not re.fullmatch(r":?-+:?", cells[0]):
            names.add(cells[0].strip("`").lower())
    return names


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
    try:
        contract = json.loads((root / CONTRACT).read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        contract = {}
    contract = contract if isinstance(contract, dict) else {}
    features = feature_names(root)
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
        if "Acceptance" not in " ".join(item["body"]):
            errors.append(f"{sid} has no 'Acceptance' criteria; they become the task statement for verification")
        raw = plan.raw(item)
        files = plan.files(item)
        if not files:
            errors.append(f"{sid} names no 'Files:'; list the paths it creates or changes, so parallel slices can be checked for overlap")
        reversibility = fields.get("reversibility", "")
        if reversibility not in REVERSIBILITY:
            errors.append(f"{sid} needs a 'Reversibility' field of {' or '.join(REVERSIBILITY)}: can the change be undone after it merges and runs?")
        elif not any(line.strip().startswith("Undo:") and line.strip()[5:].strip() for line in raw):
            errors.append(f"{sid} has no 'Undo:' line; state how the change is rolled back, or for a one-way slice what cannot be undone")
        if reversibility == "one-way" and not any(
                plan.items[ref]["fields"].get("decided by", "").lower().startswith("human") for ref in plan.refs(item, "decisions") if ref in plan.items):
            errors.append(f"{sid} is one-way and cites no decision the developer made; mark that decision needs-input, and cite it once it is 'Decided by: human'")
        touched = sorted({m for m in (module_of(contract, f) for f in files) if m})
        if len(touched) > 1 and not any(line.strip().startswith("Interface:") for line in raw):
            errors.append(f"{sid} crosses modules ({', '.join(touched)}) and states no 'Interface:'; write the message, type, or signature the modules will share")
        if features is not None:
            cited = fields.get("features", "")
            if not cited:
                errors.append(f"{sid} needs a 'Features' field naming the features from {FEATURES} it changes, or 'none'")
            for name in [] if cited.lower() in ("", "none") else [part.strip().strip("`") for part in cited.split(",")]:
                if name.lower() not in features:
                    errors.append(f"{sid} cites feature '{name}', which is not in {FEATURES}; add it to the map in this slice and list the file, or use its listed name")
        behavior = next((i for i, line in enumerate(raw) if line.strip().startswith("Behavior:")), None)
        if behavior is not None:
            following = [line.strip() for line in raw[behavior + 1:] if line.strip()]
            block = "\n".join(raw[behavior:])
            if not following or not following[0].startswith("```mermaid") or "stateDiagram" not in block:
                errors.append(f"{sid} has 'Behavior:' without a ```mermaid stateDiagram block below it; draw the states and transitions a user can observe")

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


def challenge_path(plan: Plan) -> Path:
    return plan.path.with_suffix(".challenge.json")


def challenged_path(plan: Plan) -> Path:
    """What each 'challenge' extract held: its hash, and the hash of each criterion in it."""
    return plan.path.with_suffix(".challenged.json")


def challenged_extracts(plan: Plan) -> dict:
    try:
        data = json.loads(challenged_path(plan).read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return {}
    extracts = data.get("extracts") if isinstance(data, dict) else None
    return extracts if isinstance(extracts, dict) else {}


def challenge_required(plan: Plan) -> bool:
    """False only for the smallest plan: one two-way slice of at most SMALL_PLAN_LIMIT estimated lines, with no decision to make."""
    slices = plan.of("S")
    if len(slices) != 1 or plan.of("P"):
        return True
    fields = slices[0]["fields"]
    size = re.match(r"~?(\d+)", fields.get("size", ""))
    return not (size and int(size.group(1)) <= SMALL_PLAN_LIMIT and fields.get("reversibility", "").split()[0:1] == ["two-way"])


def challenge_errors(plan: Plan) -> list[str]:
    """The acceptance criteria were challenged by a reader who saw only the slices, and every finding was answered."""
    path = challenge_path(plan)
    if not challenge_required(plan) and not path.is_file():
        return []
    try:
        result = json.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError:
        return ["the acceptance criteria have not been challenged; run 'challenge' and give the printed file to a fresh subagent"]
    except json.JSONDecodeError as exc:
        return [f"{path.name} is not valid JSON: {exc}"]
    if not isinstance(result, dict) or result.get("schema") != CHALLENGE_SCHEMA:
        return [f"{path.name} must be an object with schema '{CHALLENGE_SCHEMA}'"]
    carried = result.get("slices_hash") != plan.slices_hash()
    if carried:
        # A split moves criteria between slices and changes sizes and files. Criteria that were challenged in this wording stay challenged.
        seen = challenged_extracts(plan).get(str(result.get("slices_hash")))
        new = [h for h in plan.criteria_hashes() if h not in seen] if isinstance(seen, list) and plan.criteria_hashes() else None
        if new is None or new:
            count = "" if new is None else f" ({len(new)} criterion or criteria are new or reworded)"
            return [f"the slices changed since their criteria were challenged{count}; run 'challenge' again on the current text"]
    errors = []
    if result.get("independence") not in INDEPENDENCE:
        errors.append(f"{path.name}: independence must be one of {', '.join(INDEPENDENCE)}")
    findings = result.get("findings")
    if not isinstance(findings, list):
        return errors + [f"{path.name}: findings must be a list, empty when every criterion holds up"]
    for index, finding in enumerate(findings):
        where = f"{path.name}: findings[{index}]"
        if not isinstance(finding, dict):
            errors.append(f"{where} must be an object")
            continue
        if finding.get("slice") not in plan.items and not carried:
            errors.append(f"{where}.slice must name a slice in this plan")
        if finding.get("problem") not in CHALLENGE_PROBLEMS:
            errors.append(f"{where}.problem must be one of {', '.join(CHALLENGE_PROBLEMS)}")
        for key in ("criterion", "note"):
            if not isinstance(finding.get(key), str) or not finding[key].strip():
                errors.append(f"{where}.{key} is required")
        if not isinstance(finding.get("response"), str) or not finding["response"].strip():
            errors.append(f"{where} on {finding.get('slice')} is unanswered: rewrite the criterion and challenge again, or add a 'response' saying why it stands")
    return errors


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
    if challenge_errors(plan):
        return "run 'challenge', have a fresh subagent challenge the acceptance criteria, and settle what it reports"
    if statuses["needs-input"]:
        return f"the developer must answer {', '.join(statuses['needs-input'])}"
    if plan.fields.get("status") != "approved":
        return ("present the plan and wait for the developer's approval, then run 'approve'"
                + ("" if decider_off(root) else "; when the orchestrate skill invoked you, go back to it instead, and its decider answers first"))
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


def cmd_challenge(root: Path, args: argparse.Namespace) -> int:
    path = plan_path(root, args)
    plan = Plan(path)
    if not plan.of("S"):
        raise Blocked("the plan has no slices to challenge")
    extract = path.with_suffix(".slices.md")
    extract.write_text(plan.slices_text(), encoding="utf-8")
    challenged_path(plan).write_text(json.dumps({"extracts": {**challenged_extracts(plan), plan.slices_hash(): plan.criteria_hashes()}}, indent=2) + "\n", encoding="utf-8")
    print(f"slices: {extract.relative_to(root)}")
    print(f"slices_hash: {plan.slices_hash()}")
    print(f"result: {challenge_path(plan).relative_to(root)}")
    if not challenge_required(plan):
        print(f"note: this plan is one two-way slice of at most {SMALL_PLAN_LIMIT} lines with no decisions, so 'approve' does not require a challenge; "
              "a result you do write is still checked")
    return 0


def chain_note(plan: Plan) -> str | None:
    """Says when a plan is one long chain, because no slice of such a plan can run beside another."""
    slices = plan.of("S")
    if len(slices) < 3:
        return None

    def size(item: dict) -> int:
        match = re.match(r"~?(\d+)", item["fields"].get("size", ""))
        return int(match.group(1)) if match else 0

    longest: dict[str, tuple[int, list[str]]] = {}
    for item in slices:  # dependencies point upward, so each one is known here
        lines, chain = max((longest[ref] for ref in plan.refs(item, "depends on") if ref in longest), default=(0, []))
        longest[item["id"]] = (lines + size(item), [*chain, item["id"]])
    lines, chain = max(longest.values())
    total = sum(size(item) for item in slices)
    if not total or lines * 3 <= total * 2:
        return None

    def apart(first: str, second: str) -> bool:
        return not any(a == b or a.startswith(b + "/") or b.startswith(a + "/") for a in plan.files(plan.items[first]) for b in plan.files(plan.items[second]))

    loose = [f"{after} on {before}" for before, after in zip(chain, chain[1:]) if apart(before, after)]
    return (f"note: {' > '.join(chain)} is one chain with {round(100 * lines / total)}% of the estimated lines, so most of this plan cannot run in parallel. "
            "Keep a 'Depends on' only where the later slice cannot be built and tested without the earlier one."
            + (f" These share no files, so look at them first: {', '.join(loose)}." if loose else ""))


def cmd_check(root: Path, args: argparse.Namespace) -> int:
    path = plan_path(root, args)
    plan = Plan(path)
    errors = [f"{path.name}: {e}" for e in check_plan(root, plan)] + baseline_errors(root, plan)
    errors = errors or challenge_errors(plan)
    for error in errors:
        print(f"error: {error}", file=sys.stderr)
    if errors:
        return 1
    for item in plan.of("S"):
        count = len(plan.criteria(item))
        if count > CRITERIA_NOTE_ABOVE:
            print(f"note: {item['id']} has {count} acceptance criteria. Verification can block on each one. Keep the observations of the product a user or "
                  "caller can make, and move what only describes the tests or the implementation out of 'Acceptance'.", file=sys.stderr)
        size = re.match(r"~?(\d+)", item["fields"].get("size", ""))
        if size and int(size.group(1)) > SLICE_BUDGET:
            print(f"note: {item['id']} is estimated at {size.group(1)} lines, above the {SLICE_BUDGET} to aim for. Split it only at a natural seam; "
                  "otherwise keep it, and do not ask the developer about its size")
    chain = chain_note(plan)
    if chain and plan.fields.get("status") != "approved":
        print(chain, file=sys.stderr)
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
    record(root, "plan-invalidated", plan=plan.path.stem, decision=args.decision, invalidated=affected,
           slices=[s["id"] for s in touched], was_approved=was_approved)
    return 0


def decider_off(root: Path) -> bool:
    """The orchestrate skill's decider is on unless the developer turned it off. A state that cannot be read counts as off."""
    for path in {base / DECIDER_DIR / "decider.json" for base in (root, main_worktree(root))}:
        if path.is_file():
            try:
                state = json.loads(path.read_text(encoding="utf-8"))
            except (OSError, json.JSONDecodeError):
                return True
            if not isinstance(state, dict) or state.get("off"):
                return True
    return False


def decider_errors(root: Path, plan: Plan, question_id: str) -> list[str]:
    """Why an answer of the orchestrate skill's decider does not approve this plan. It approves only the text it read."""
    work = next((base / DECIDER_DIR for base in (root, main_worktree(root)) if (base / DECIDER_DIR / "questions" / f"{question_id}.json").is_file()), root / DECIDER_DIR)
    if decider_off(root):
        return ["the decider is off; the developer approves the plan"]
    try:
        question = json.loads((work / "questions" / f"{question_id}.json").read_text(encoding="utf-8")) if re.fullmatch(r"Q\d+", question_id) else {}
    except (OSError, json.JSONDecodeError):
        question = {}
    result = question.get("result") or {}
    if (question.get("kind"), question.get("plan"), result.get("verdict"), result.get("choice")) != ("plan", plan.path.stem, "decide", "A"):
        return [f"{question_id} is not an approval of this plan by the decider"]
    if question.get("plan_hash") != hashlib.sha256(plan.path.read_bytes()).hexdigest():
        return [f"the plan changed after the decider approved it in {question_id}; ask again"]
    one_way = [s["id"] for s in plan.of("S") if not s["fields"].get("reversibility", "").startswith("two-way")]
    return [f"{', '.join(one_way)} cannot be undone, so the developer approves this plan"] if one_way else []


def cmd_approve(root: Path, args: argparse.Namespace) -> int:
    path = plan_path(root, args)
    plan = Plan(path)
    if plan.fields.get("status") == "approved" and not check_plan(root, plan) and not challenge_errors(plan):
        print(f"already approved: {path.relative_to(root)}")
        return 0
    refused = decider_errors(root, plan, args.answer) if args.answer else []
    plan.set_header("Status", "draft")  # Validate as a draft; approval is recorded only if everything holds.
    errors = refused + [f"{path.name}: {e}" for e in check_plan(root, plan)] + baseline_errors(root, plan)
    open_items = [d["id"] for d in plan.of("P") if d["fields"].get("status") in ("needs-input", "invalidated")]
    if open_items:
        errors.append(f"{', '.join(open_items)} must be settled before the plan can be approved")
    errors = errors or challenge_errors(plan)
    for error in errors:
        print(f"error: {error}", file=sys.stderr)
    if errors:
        return 1
    accepted = [d["id"] for d in plan.of("P") if d["fields"]["status"] == "proposed"]
    for decision_id in accepted:
        plan.set(decision_id, "Status", "accepted")
    plan.set_header("Status", "approved")
    plan.set_header("Approved", datetime.date.today().isoformat() + (f" by the decider ({args.answer})" if args.answer else ""))
    plan.save()
    print(f"approved: {path.relative_to(root)}")
    try:
        challenge = json.loads(challenge_path(plan).read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        challenge = {}
    record(root, "plan-approved", plan=path.stem, by="decider" if args.answer else "developer", decisions=len(plan.of("P")), slices=len(plan.of("S")),
           human_decisions=[d["id"] for d in plan.of("P") if d["fields"].get("decided by", "").lower().startswith("human")],
           one_way=[s["id"] for s in plan.of("S") if s["fields"].get("reversibility") == "one-way"],
           challenge_findings=len(challenge.get("findings") or []),
           challenge_independence=challenge.get("independence") or (None if challenge_required(plan) else "not-required"))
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
                             ("challenge", cmd_challenge, "extract the slices for an independent challenge of the acceptance criteria"),
                             ("check", cmd_check, "validate the plan and the challenge, and confirm the project is untouched"),
                             ("rebaseline", cmd_rebaseline, "accept the project's current files as the read-only baseline")):
        sub.add_parser(name, parents=[common], help=text).set_defaults(run=func)
    approve = sub.add_parser("approve", parents=[common], help="record the developer's approval")
    approve.add_argument("--answer", metavar="Q1", help="the question in which the orchestrate skill's decider approved this plan")
    approve.set_defaults(run=cmd_approve)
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
