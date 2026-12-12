#!/usr/bin/env python3
"""Deterministic half of the orchestrate verify skill.

Pins the candidate under test, runs the project's gates as subprocesses, and folds
gate results and reviewer findings into one verdict. Every verdict is appended to the
project's run history. Standard library only.

Usage:
  verify.py start [--base REF] [--task FILE | --task-text TEXT] [--review auto|full] [--second-harness CMD]
                        check the scaffold marker, pin the candidate, open a run
  verify.py gates       run the gate commands and the history checks
  verify.py scratch --name NAME
                        make a disposable copy of the project for a reviewer's experiments
  verify.py report      validate reviewer results, write the verdict, remove the copies

Every command accepts --root (default: current directory).
Exit codes: 0 pass, 1 fail, 2 usage error, 3 incomplete or blocked.
"""

from __future__ import annotations

import argparse
import fnmatch
import hashlib
import json
import os
import re
import shutil
import signal
import subprocess
import sys
import tempfile
import time
from pathlib import Path

VERSION = "0.3.0"

RUN_DIR = ".orchestrate/verify"
HISTORY_DIR = ".orchestrate/history"
HISTORY_SCHEMA = "orchestrate-history/v1"
MARKER = ".orchestrate/scaffold.json"
SCAFFOLD_TOOL = ".orchestrate/scaffold.py"
LEDGER = "docs/decisions.md"
CONTRACT = "architecture.json"
RUN_SCHEMA = "orchestrate-verify-run/v1"
REVIEW_SCHEMA = "orchestrate-verify-review/v1"
REPORT_SCHEMA = "orchestrate-verify-report/v1"
EMPTY_TREE = "4b825dc642cb6eb9a060e54bf8d69288fbee4904"

PASS, FAIL, INCOMPLETE = 0, 1, 3
GATE_COMMANDS = ("boundaries", "boundaries_self_test", "verify")
# Recorded by scaffold only for a project whose contract declares invariants; run between the boundary gates and the verify command.
OPTIONAL_GATE_COMMANDS = ("invariants",)
GATE_ORDER = ("boundaries", "boundaries_self_test", "invariants", "verify")
REVIEWERS = ("spec", "decisions", "tests", "architecture")
SOURCE_ONLY_REVIEWERS = ("tests", "architecture")
COMBINED_REVIEWER = "combined"
SECURITY_REVIEWER = "security"
SCRATCH_PREFIX = "orchestrate-verify-"
# At or below this many changed lines, with no change to the ledger, the contract, or the scaffold, one reviewer answers every question.
COMBINED_MAX_LINES = 80
# What a blocking finding may rest on. Anything else is advisory.
BLOCKING_BASES = ("criterion", "decision", "contract", "regression", "evidence", "security")
REVIEW_STATUSES = ("passed", "failed", "blocked")
SEVERITIES = ("blocking", "advisory")
INDEPENDENCE = ("subagent", "same-context")
POLICY_KEYS = ("default_dependency_policy", "source_roots", "ignore", "modules", "rules", "exceptions", "invariants", "risk", "suppressions")
MUTABLE_FIELDS = ("status", "depends on", "enforced by")
TEST_PATH_RE = re.compile(r"(^|/)(tests?|__tests__|spec|fixtures)(/|$)|[._-](test|spec)\.[A-Za-z0-9]+$|(^|/)test_[^/]+$")
HEADING_RE = re.compile(r"^## (D-\d{4,}): (\S.*)$")
REVERSIBILITY_RE = re.compile(r"^(?:- )?Reversibility:\s*(one-way|two-way)\b", re.M | re.I)
UNDO_RE = re.compile(r"^Undo:\s*(\S.*)$", re.M)

# Ways a change can silence a check instead of satisfying it. A project adds its own under "suppressions" in architecture.json.
SUPPRESSION_PATTERNS = (
    r"eslint-disable", r"@ts-(?:ignore|expect-error|nocheck)", r"biome-ignore", r"#\s*noqa\b", r"#\s*type:\s*ignore", r"pylint:\s*disable",
    r"#\s*pragma:\s*no cover", r"//\s*nolint", r"\bNOLINT\b", r"#!?\[allow\(", r"@SuppressWarnings", r"@Suppress\(", r"swiftlint:disable",
    r"rubocop:disable", r"(?:istanbul|c8|v8) ignore",
)
SKIP_PATTERNS = (
    r"\b(?:it|test|describe)\.(?:skip|todo|fixme)\(", r"\bx(?:it|describe|test)\(", r"@pytest\.mark\.(?:skip|skipif|xfail)", r"@unittest\.skip",
    r"\bt\.Skip(?:f|Now)?\(", r"#\[ignore\b", r"@Disabled\b", r"@Ignore\b",
)
# A comment that argues a shortcut is acceptable is where an unfixed root cause usually hides.
JUSTIFICATION_RE = re.compile(
    r"(?://|#|/\*|^\s*\*|--|<!--).*\b(workaround|work around|hack|for now|temporar(?:y|ily)|safe to ignore|should be fine|good enough|not ideal|TODO|FIXME|XXX)\b", re.I)
ATTENTION_LIMIT = 20
SCAN_LIMIT_BYTES = 1024 * 1024


class Blocked(Exception):
    """A prerequisite prevented verification. Never reported as a pass."""


def git(root: Path, *args: str, check: bool = True) -> subprocess.CompletedProcess:
    result = subprocess.run(["git", *args], cwd=root, capture_output=True, text=True, check=False)
    if check and result.returncode != 0:
        raise Blocked(f"git {' '.join(args)} failed: {result.stderr.strip()}")
    return result


def read_json(path: Path, what: str) -> dict:
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError:
        raise Blocked(f"{what} is missing: {path.name}") from None
    except json.JSONDecodeError as exc:
        raise Blocked(f"{what} is not valid JSON: {exc}") from None
    if not isinstance(data, dict):
        raise Blocked(f"{what} must be a JSON object")
    return data


def write_json(path: Path, data: dict) -> None:
    path.write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")


def record(root: Path, event: str, **data: object) -> None:
    """Append one event to the project's run history, which git ignores. History never fails a command."""
    try:
        directory = root / HISTORY_DIR
        directory.mkdir(parents=True, exist_ok=True)
        (directory / ".gitignore").write_text("*\n", encoding="utf-8")
        entry = {"schema": HISTORY_SCHEMA, "at": time.strftime("%Y-%m-%dT%H:%M:%S%z"), "tool": "verify", "event": event, **data}
        with (directory / "events.jsonl").open("a", encoding="utf-8") as handle:
            handle.write(json.dumps(entry) + "\n")
    except OSError:
        pass


# ------------------------------------------------------------------------ candidate


def manifest(root: Path) -> dict[str, str]:
    """Content hash of every tracked or untracked, non-ignored file: the candidate under test."""
    listing = git(root, "ls-files", "-z", "--cached", "--others", "--exclude-standard").stdout
    files = {}
    for rel in sorted(set(filter(None, listing.split("\0")))):
        path = root / rel
        if path.is_file():
            files[rel] = hashlib.sha256(path.read_bytes()).hexdigest()
    return files


def candidate_id(files: dict[str, str]) -> str:
    digest = hashlib.sha256()
    for rel, file_hash in sorted(files.items()):
        digest.update(f"{rel}\0{file_hash}\n".encode())
    return digest.hexdigest()


def resolve_base(root: Path, requested: str | None) -> str:
    has_head = git(root, "rev-parse", "--verify", "-q", "HEAD", check=False).returncode == 0
    if requested:
        result = git(root, "rev-parse", "--verify", "-q", f"{requested}^{{commit}}", check=False)
        if result.returncode != 0:
            raise Blocked(f"base ref '{requested}' is not a commit in this repository")
        return result.stdout.strip()
    if not has_head:
        return EMPTY_TREE
    head = git(root, "rev-parse", "HEAD").stdout.strip()
    if git(root, "status", "--porcelain").stdout.strip():
        return head
    for name in ("origin/HEAD", "origin/main", "origin/master", "main", "master"):
        merge = git(root, "merge-base", "HEAD", name, check=False)
        if merge.returncode == 0 and merge.stdout.strip() != head:
            return merge.stdout.strip()
    raise Blocked("nothing to verify: the working tree is clean and HEAD is on the default branch; pass --base")


def changed_files(root: Path, base: str) -> dict[str, str]:
    """Path -> A, M, or D, comparing the working tree (including untracked files) with the base."""
    changes = {}
    parts = git(root, "diff", "--no-renames", "--name-status", "-z", base).stdout.split("\0")
    for status, rel in zip(parts[0::2], parts[1::2]):
        changes[rel] = status[:1]
    for rel in filter(None, git(root, "ls-files", "-z", "--others", "--exclude-standard").stdout.split("\0")):
        changes[rel] = "A"
    return dict(sorted(changes.items()))


def show(root: Path, base: str, rel: str) -> str | None:
    result = git(root, "show", f"{base}:{rel}", check=False)
    return result.stdout if result.returncode == 0 else None


def inside(path: str, directory: str) -> bool:
    directory = directory.strip("/")
    return path == directory or path.startswith(directory + "/")


def classify(contract: dict, changes: dict[str, str]) -> tuple[list[str], list[str]]:
    """Return (changed source files, changed modules) according to architecture.json."""
    roots = [r for r in contract.get("source_roots", []) if isinstance(r, str)]
    modules = contract.get("modules", {}) if isinstance(contract.get("modules"), dict) else {}
    sources, touched = [], set()
    for rel in changes:
        if any(inside(rel, source_root) for source_root in roots):
            sources.append(rel)
        for name, module in modules.items():
            if isinstance(module, dict) and any(inside(rel, p) for p in module.get("paths", []) if isinstance(p, str)):
                touched.add(name)
    return sources, sorted(touched)


# -------------------------------------------------------------------------- history


def parse_ledger(text: str) -> dict[str, dict]:
    """Decision id -> title and the body with the fields a cascade may edit removed."""
    decisions: dict[str, dict] = {}
    current, fence = None, None
    for line in text.splitlines():
        stripped = line.strip()
        if fence:
            if stripped.startswith(fence):
                fence = None
        elif stripped.startswith(("```", "~~~")):
            fence = stripped[:3]
        elif line.startswith("## "):
            match = HEADING_RE.fullmatch(line.rstrip())
            current = {"title": match.group(2).strip(), "body": []} if match else None
            if match:
                decisions[match.group(1)] = current
            continue
        if current is None or not stripped:
            continue
        field = re.match(r"^- ([A-Za-z ]+):", line)
        if field and field.group(1).strip().lower() in MUTABLE_FIELDS:
            continue
        current["body"].append(stripped)
    return decisions


def policy(text: str | None) -> dict | None:
    if text is None:
        return None
    try:
        data = json.loads(text)
    except json.JSONDecodeError:
        return {}
    return {key: data.get(key) for key in POLICY_KEYS} if isinstance(data, dict) else {}


def policy_changes(before: dict | None, after: dict | None) -> list[str]:
    """Human-readable differences in the architecture policy, widenings called out."""
    if before is None or after is None or before == after:
        return []
    notes = []
    old_modules = before.get("modules") or {}
    new_modules = after.get("modules") or {}
    for name in sorted(set(old_modules) | set(new_modules)):
        old, new = old_modules.get(name), new_modules.get(name)
        if old is None:
            notes.append(f"module '{name}' added")
        elif new is None:
            notes.append(f"module '{name}' removed")
        elif old != new:
            added = sorted(set(new.get("may_depend_on") or []) - set(old.get("may_depend_on") or []))
            for dep in added:
                notes.append(f"widened: {name} may now depend on {dep}")
            if not added or {k: v for k, v in old.items() if k != "may_depend_on"} != {k: v for k, v in new.items() if k != "may_depend_on"}:
                notes.append(f"module '{name}' changed")
    # Exceptions and ignore patterns loosen the policy when added; everything else loosens it when removed.
    widening = ("exceptions", "ignore")
    for key, label in (("exceptions", "exception"), ("ignore", "ignore pattern"), ("rules", "rule"), ("invariants", "invariant"),
                       ("risk", "risk surface"), ("suppressions", "suppression pattern")):
        old_items = [json.dumps(i, sort_keys=True) for i in before.get(key) or []]
        new_items = [json.dumps(i, sort_keys=True) for i in after.get(key) or []]
        added, removed = len(set(new_items) - set(old_items)), len(set(old_items) - set(new_items))
        if added:
            notes.append(f"{'widened: ' if key in widening else ''}{added} {label}(s) added")
        if removed:
            notes.append(f"{'weakened: ' if key not in widening else ''}{removed} {label}(s) removed")
    for key in ("default_dependency_policy", "source_roots"):
        if before.get(key) != after.get(key):
            notes.append(f"{key} changed")
    return notes or ["architecture policy changed"]


def history_checks(root: Path, base: str) -> list[dict]:
    """Rules that need the base revision, which the project's own check cannot see."""
    results = []
    base_ledger = show(root, base, LEDGER)
    current_path = root / LEDGER
    current = parse_ledger(current_path.read_text(encoding="utf-8")) if current_path.is_file() else {}
    previous = parse_ledger(base_ledger) if base_ledger is not None else {}

    problems = []
    for decision_id, old in previous.items():
        new = current.get(decision_id)
        if new is None:
            problems.append(f"{decision_id} was deleted")
        elif new["title"] != old["title"] or new["body"] != old["body"]:
            problems.append(f"{decision_id} was edited; append a superseding decision instead")
    results.append({
        "name": "ledger-append-only",
        "status": "not-applicable" if base_ledger is None else ("failed" if problems else "passed"),
        "detail": "; ".join(problems) or "existing decisions are unchanged apart from status, depends on, and enforced by",
    })

    base_contract = show(root, base, CONTRACT)
    contract_path = root / CONTRACT
    changes = policy_changes(policy(base_contract), policy(contract_path.read_text(encoding="utf-8")) if contract_path.is_file() else {})
    new_decisions = sorted(set(current) - set(previous))
    if base_contract is None:
        status, detail = "not-applicable", "the base has no architecture.json"
    elif not changes:
        status, detail = "passed", "architecture policy is unchanged"
    elif new_decisions:
        status, detail = "passed", f"policy changed ({'; '.join(changes)}) alongside new decision(s) {', '.join(new_decisions)}"
    else:
        status, detail = "failed", f"policy changed ({'; '.join(changes)}) with no new decision in {LEDGER}"
    results.append({"name": "contract-change-recorded", "status": status, "detail": detail})
    return results


def matches(rel: str, pattern: str) -> bool:
    """A contract path pattern: a glob in which '*' also crosses '/', or a directory that covers everything under it."""
    return fnmatch.fnmatch(rel, pattern) or inside(rel, pattern)


def risk_surfaces(contract: dict, changes: dict[str, str]) -> list[dict]:
    """The high-risk surfaces the contract declares that this change touches."""
    touched = []
    for entry in contract.get("risk") or []:
        if not isinstance(entry, dict):
            continue
        patterns = [p for p in entry.get("paths") or [] if isinstance(p, str)]
        files = [rel for rel in changes if any(matches(rel, p) for p in patterns)]
        if files:
            touched.append({"id": str(entry.get("id")), "capability": str(entry.get("capability")), "files": files})
    return touched


def added_lines(root: Path, base: str, changes: dict[str, str]) -> list[tuple[str, int, str]]:
    """(path, line number, text) for every line the change adds, untracked files included."""
    lines: list[tuple[str, int, str]] = []
    rel, number = None, 0
    for line in git(root, "-c", "core.quotePath=false", "diff", "--no-renames", "--no-color", "-U0", base).stdout.splitlines():
        if line.startswith("+++ "):
            rel = line[6:] if line.startswith("+++ b/") else None
        elif line.startswith("@@"):
            hunk = re.match(r"@@ -\S+ \+(\d+)", line)
            number = int(hunk.group(1)) if hunk else 0
        elif line.startswith("+") and rel:
            lines.append((rel, number, line[1:]))
            number += 1
    tracked = set(filter(None, git(root, "ls-files", "-z").stdout.split("\0")))
    for rel in changes:
        path = root / rel
        if rel in tracked or not path.is_file() or path.stat().st_size > SCAN_LIMIT_BYTES:
            continue
        try:
            lines += [(rel, n, text) for n, text in enumerate(path.read_text(encoding="utf-8").splitlines(), start=1)]
        except UnicodeDecodeError:
            pass
    return lines


def escape_hatches(root: Path, base: str, contract: dict, changes: dict[str, str]) -> list[str]:
    """Suppressions, skipped tests, and comments that excuse a shortcut, among the lines this change adds."""
    extra = [p for p in contract.get("suppressions") or [] if isinstance(p, str)]
    try:
        suppress = re.compile("|".join(f"(?:{p})" for p in (*SUPPRESSION_PATTERNS, *extra)))
    except re.error:
        suppress = re.compile("|".join(f"(?:{p})" for p in SUPPRESSION_PATTERNS))
    skip = re.compile("|".join(f"(?:{p})" for p in SKIP_PATTERNS))
    roots = [r for r in contract.get("source_roots", []) if isinstance(r, str)]
    notes = []
    for rel, number, text in added_lines(root, base, changes):
        if rel.endswith((".md", ".markdown")) or rel in (CONTRACT, MARKER, SCAFFOLD_TOOL):
            continue
        found = suppress.search(text)
        if found:
            notes.append(f"suppression added: {rel}:{number}: {found.group(0).strip()}")
        elif skip.search(text):
            notes.append(f"skipped test added: {rel}:{number}: {skip.search(text).group(0).strip()}")
        elif (any(inside(rel, r) for r in roots) or TEST_PATH_RE.search(rel)) and JUSTIFICATION_RE.search(text):
            notes.append(f"justification comment added: {rel}:{number}: {text.strip()[:100]}")
    if len(notes) > ATTENTION_LIMIT:
        notes = notes[:ATTENTION_LIMIT] + [f"suppression or justification notes: {len(notes) - ATTENTION_LIMIT} more not listed"]
    return notes


def attention(root: Path, base: str, changes: dict[str, str], contract: dict | None = None) -> list[str]:
    """Changes to the surfaces that produce evidence. Reviewers must look at each."""
    notes = []
    base_contract = show(root, base, CONTRACT)
    contract_path = root / CONTRACT
    if base_contract is not None and contract_path.is_file():
        notes += [f"{CONTRACT}: {n}" for n in policy_changes(policy(base_contract), policy(contract_path.read_text(encoding="utf-8")))]
    for rel, status in changes.items():
        if rel in (MARKER, SCAFFOLD_TOOL) and status != "A":
            notes.append(f"{rel} was {'deleted' if status == 'D' else 'modified'}; the marker and tool are written only by the scaffold skill")
        elif rel == "docs/verification.md" and status == "M":
            notes.append("docs/verification.md changed; confirm no technique was downgraded without a reason")
        elif status == "D" and TEST_PATH_RE.search(rel):
            notes.append(f"test or fixture deleted: {rel}")
        elif status == "M" and TEST_PATH_RE.search(rel):
            notes.append(f"test or fixture modified: {rel}")
    return notes + escape_hatches(root, base, contract or {}, changes)


def changed_lines(root: Path, base: str, changes: dict[str, str]) -> int:
    """Added plus deleted lines against the base, untracked files included. Binary files count as zero."""
    total = 0
    for line in git(root, "diff", "--numstat", "--no-renames", base).stdout.splitlines():
        added, deleted, _ = line.split("\t", 2)
        if added != "-":
            total += int(added) + int(deleted)
    tracked = set(filter(None, git(root, "ls-files", "-z").stdout.split("\0")))
    for rel in changes:
        if rel not in tracked and (root / rel).is_file():
            try:
                total += len((root / rel).read_text(encoding="utf-8").splitlines())
            except UnicodeDecodeError:
                pass
    return total


def review_plan(required: list[str], mode: str, lines: int, changes: dict[str, str], notes: list[str],
                risk: list[dict] | None = None, one_way: bool = False) -> tuple[list[str], str]:
    """Which reviewers run. A small, low-risk change gets one reviewer for all questions; the rest get one each.

    A change to a declared risk surface, or one the plan marks one-way, always gets separate reviewers plus security, whatever its size.
    """
    forced = [f"{r['id']} ({r['capability']}) is touched by {r['files'][0]}" for r in risk or []]
    if one_way:
        forced.append("the task statement marks the change one-way")
    if forced:
        return [*required, SECURITY_REVIEWER], f"separate with security: {'; '.join(forced)}"
    if mode == "full":
        return required, "separate: requested by the caller"
    risky = [n for n in notes if not n.startswith("test or fixture modified")]
    if LEDGER in changes:
        return required, f"separate: {LEDGER} changed"
    if CONTRACT in changes or risky:
        return required, f"separate: {risky[0] if risky else CONTRACT + ' changed'}"
    if lines > COMBINED_MAX_LINES:
        return required, f"separate: {lines} changed lines, above {COMBINED_MAX_LINES}"
    return [COMBINED_REVIEWER], f"combined: {lines} changed lines and no change to the ledger, the contract, a risk surface, or the evidence surfaces"


# ------------------------------------------------------------------------- commands


def run_dir(root: Path) -> Path:
    return root / RUN_DIR


def load_run(root: Path) -> dict:
    run = read_json(run_dir(root) / "run.json", "the run record (run 'verify.py start' first)")
    if run.get("schema") != RUN_SCHEMA:
        raise Blocked("run.json has an unexpected schema; run 'verify.py start' again")
    return run


def cmd_start(root: Path, args: argparse.Namespace) -> int:
    if git(root, "rev-parse", "--is-inside-work-tree", check=False).returncode != 0:
        raise Blocked("the project is not a git repository")
    tool = root / SCAFFOLD_TOOL
    status = subprocess.run([sys.executable, str(tool), "status"], cwd=root, capture_output=True, text=True, check=False) if tool.is_file() else None
    if status is None or status.returncode != 0:
        detail = (status.stdout + status.stderr).strip() if status else f"{SCAFFOLD_TOOL} is missing"
        raise Blocked(f"the project is not scaffolded; run the scaffold skill first\n{detail}")
    marker = read_json(root / MARKER, "the scaffold marker")
    contract = read_json(root / CONTRACT, CONTRACT)

    base = resolve_base(root, args.base)
    changes = changed_files(root, base)
    if not changes:
        raise Blocked("nothing to verify: no file differs from the base")
    sources, modules = classify(contract, changes)
    policy_touched = CONTRACT in changes
    questions = [r for r in REVIEWERS if r not in SOURCE_ONLY_REVIEWERS or sources or policy_touched]
    notes = attention(root, base, changes, contract)
    lines = changed_lines(root, base, changes)
    risk = risk_surfaces(contract, changes)

    task, task_source = None, None
    if args.task:
        task_path = Path(args.task)
        if not task_path.is_absolute():
            task_path = Path.cwd() / task_path
        if not task_path.is_file():
            raise Blocked(f"task file '{args.task}' does not exist")
        task = task_path.read_text(encoding="utf-8")
        try:
            task_source = task_path.resolve().relative_to(root).as_posix()
        except ValueError:
            task_source = None
    elif args.task_text:
        task = args.task_text
    reversibility = REVERSIBILITY_RE.search(task or "")
    reversibility = reversibility.group(1).lower() if reversibility else None
    undo = UNDO_RE.search(task or "")
    required, review_mode = review_plan(questions, args.review, lines, changes, notes, risk, reversibility == "one-way")

    directory = run_dir(root)
    if directory.exists():
        remove_scratch(root)
        shutil.rmtree(directory)
    (directory / "reviews").mkdir(parents=True)
    (directory / ".gitignore").write_text("*\n", encoding="utf-8")
    if task and task.strip():
        (directory / "task.md").write_text(task.rstrip() + "\n", encoding="utf-8")
    commands = {name: marker["commands"][name] for name in GATE_ORDER
                if name in GATE_COMMANDS or isinstance(marker["commands"].get(name), str) and marker["commands"][name].strip()}
    driver = marker["commands"].get("driver")

    files = manifest(root)
    run = {
        "schema": RUN_SCHEMA,
        "tool_version": VERSION,
        "started_at": time.strftime("%Y-%m-%dT%H:%M:%S%z"),
        "base": base,
        "head": git(root, "rev-parse", "-q", "--verify", "HEAD", check=False).stdout.strip() or None,
        "candidate": candidate_id(files),
        "task": f"{RUN_DIR}/task.md" if (directory / "task.md").is_file() else None,
        "task_source": task_source,
        "reversibility": reversibility,
        "undo": undo.group(1).strip() if undo else None,
        "commands": commands,
        "driver": driver if isinstance(driver, str) and driver.strip() else None,
        "second_harness": (args.second_harness or "").strip() or None,
        "changed_files": changes,
        "changed_source_files": sources,
        "changed_modules": modules,
        "changed_lines": lines,
        "attention": notes,
        "risk": risk,
        "review_mode": review_mode,
        "review_questions": questions,
        "required_reviewers": required,
        "not_applicable_reviewers": [r for r in REVIEWERS if r not in questions],
        "manifest": files,
    }
    write_json(directory / "run.json", run)
    print(json.dumps({k: v for k, v in run.items() if k != "manifest"}, indent=2))
    if run["task"] is None:
        print("note: no task statement was given; the spec and tests questions cannot be answered without one, so the verdict cannot be a pass", file=sys.stderr)
    return PASS


def scratch_copies(root: Path) -> list[str]:
    record = run_dir(root) / "scratch.json"
    try:
        copies = json.loads(record.read_text(encoding="utf-8")).get("copies", [])
    except (FileNotFoundError, json.JSONDecodeError, AttributeError):
        return []
    return [c for c in copies if isinstance(c, str)]


def remove_scratch(root: Path) -> int:
    """Delete the copies this tool made. Only paths it recorded, and only ones that carry its prefix."""
    removed = 0
    for copy in scratch_copies(root):
        path = Path(copy)
        if path.name.startswith(SCRATCH_PREFIX) and path.is_dir() and not path.is_symlink():
            shutil.rmtree(path, ignore_errors=True)
            removed += 1
    (run_dir(root) / "scratch.json").unlink(missing_ok=True)
    return removed


def cmd_scratch(root: Path, args: argparse.Namespace) -> int:
    load_run(root)
    if not re.fullmatch(r"[a-z][a-z0-9-]*", args.name):
        raise Blocked("--name must be the reviewer's name in lowercase letters, digits, and dashes")
    destination = Path(tempfile.mkdtemp(prefix=f"{SCRATCH_PREFIX}{args.name}-"))
    skip = {root / RUN_DIR, root / ".orchestrate" / "publish"}
    shutil.copytree(root, destination, symlinks=True, dirs_exist_ok=True,
                    ignore=lambda directory, names: [n for n in names if Path(directory) / n in skip])
    write_json(run_dir(root) / "scratch.json", {"copies": [*scratch_copies(root), str(destination)]})
    print(destination)
    return PASS


def cmd_gates(root: Path, args: argparse.Namespace) -> int:
    run = load_run(root)
    directory = run_dir(root)
    results = []
    for name, command in run["commands"].items():
        log = directory / f"{name}.log"
        print(f"running {name}: {command}", flush=True)
        started = time.monotonic()
        with log.open("w", encoding="utf-8") as handle:
            process = subprocess.Popen(command, shell=True, cwd=root, stdout=handle, stderr=subprocess.STDOUT,
                                       start_new_session=True)
            try:
                code = process.wait(timeout=args.timeout)
                status, detail = ("passed", "exit 0") if code == 0 else ("failed", f"exit {code}")
            except subprocess.TimeoutExpired:
                try:
                    os.killpg(process.pid, signal.SIGKILL)  # the whole tree, not only the shell
                except ProcessLookupError:
                    pass
                process.wait()
                status, detail = "blocked", f"timed out after {args.timeout} seconds"
        results.append({"name": name, "command": command, "status": status, "detail": detail,
                        "seconds": round(time.monotonic() - started, 1), "log": f"{RUN_DIR}/{name}.log"})
        print(f"  {status} ({detail})", flush=True)
    for result in history_checks(root, run["base"]):
        results.append(result)
        print(f"{result['name']}: {result['status']} ({result['detail']})", flush=True)
    write_json(directory / "gates.json", {"candidate": run["candidate"], "gates": results})
    statuses = {r["status"] for r in results}
    return FAIL if "failed" in statuses else INCOMPLETE if "blocked" in statuses else PASS


def load_review(path: Path) -> dict:
    """Validate one reviewer result. A malformed result is blocked, never a pass."""
    name = path.stem
    try:
        review = read_json(path, f"review '{name}'")
        problems = []
        if review.get("schema") != REVIEW_SCHEMA:
            problems.append(f"schema must be '{REVIEW_SCHEMA}'")
        if review.get("reviewer") != name:
            problems.append(f"reviewer must be '{name}', matching the file name")
        status = review.get("status")
        if status not in REVIEW_STATUSES:
            problems.append(f"status must be one of {', '.join(REVIEW_STATUSES)}")
        if review.get("independence") not in INDEPENDENCE:
            problems.append(f"independence must be one of {', '.join(INDEPENDENCE)}")
        if not isinstance(review.get("summary"), str) or not review["summary"].strip():
            problems.append("summary is required")
        if not isinstance(review.get("friction"), str):
            problems.append("friction is required: what slowed you down or was wrong in your instructions, or an empty string")
        if "model" in review and not isinstance(review["model"], str):
            problems.append("model must be a string naming the model that ran the review")
        checked = review.get("checked")
        if not isinstance(checked, list) or not all(isinstance(c, str) and c.strip() for c in checked):
            problems.append("checked must be a list of strings")
        elif status == "passed" and not checked:
            problems.append("a passed review must list what it checked")
        findings = review.get("findings")
        if not isinstance(findings, list):
            problems.append("findings must be a list")
            findings = []
        blocking = 0
        for index, finding in enumerate(findings):
            if not isinstance(finding, dict):
                problems.append(f"findings[{index}] must be an object")
                continue
            if finding.get("severity") not in SEVERITIES:
                problems.append(f"findings[{index}].severity must be one of {', '.join(SEVERITIES)}")
            for key in ("summary", "evidence"):
                if not isinstance(finding.get(key), str) or not finding[key].strip():
                    problems.append(f"findings[{index}].{key} is required")
            if finding.get("severity") == "blocking":
                blocking += 1
                basis = finding.get("basis")
                if basis not in BLOCKING_BASES:
                    problems.append(f"findings[{index}].basis must be one of {', '.join(BLOCKING_BASES)}; a finding with no such basis is advisory")
                elif basis == "criterion" and not (isinstance(finding.get("criterion"), str) and finding["criterion"].strip()):
                    problems.append(f"findings[{index}].criterion must quote the acceptance criterion from the task statement")
                elif basis == "decision" and not re.fullmatch(r"D-\d{4,}", str(finding.get("decision", ""))):
                    problems.append(f"findings[{index}].decision must name the accepted decision, for example D-0012")
        if status == "passed" and blocking:
            problems.append("a passed review cannot contain blocking findings")
        if status == "failed" and not blocking:
            problems.append("a failed review needs at least one blocking finding")
        if problems:
            raise Blocked("; ".join(problems))
    except Blocked as exc:
        return {"reviewer": name, "status": "blocked", "summary": f"invalid result file: {exc}", "findings": [], "checked": [], "friction": ""}
    return review


def cmd_report(root: Path, _args: argparse.Namespace) -> int:
    run = load_run(root)
    directory = run_dir(root)
    gaps: list[str] = []

    gates_path = directory / "gates.json"
    gates = read_json(gates_path, "gates.json").get("gates", []) if gates_path.is_file() else []
    if not gates:
        gaps.append("the gates did not run")
    gaps += [f"gate '{g['name']}' was blocked: {g['detail']}" for g in gates if g["status"] == "blocked"]

    reviews = {p.stem: load_review(p) for p in sorted((directory / "reviews").glob("*.json"))}
    for name in run["required_reviewers"]:
        if name not in reviews:
            gaps.append(f"required review '{name}' is missing")
    gaps += [f"review '{name}' was blocked: {r['summary']}" for name, r in reviews.items() if r["status"] == "blocked"]
    if any(r.get("independence") == "same-context" for r in reviews.values()):
        gaps_note = "some reviews ran in the author's context; independence is reduced"
    else:
        gaps_note = None

    now = manifest(root)
    if candidate_id(now) != run["candidate"]:
        before = run["manifest"]
        drift = sorted(p for p in set(before) | set(now) if before.get(p) != now.get(p))
        gaps.append(f"the candidate changed during verification ({', '.join(drift[:8])}{' ...' if len(drift) > 8 else ''}); the evidence is stale")

    blocking, advisory = [], []
    for name, review in reviews.items():
        for finding in review["findings"]:
            (blocking if finding["severity"] == "blocking" else advisory).append({"reviewer": name, **finding})
    friction = [{"reviewer": name, "text": review["friction"].strip()} for name, review in reviews.items() if str(review.get("friction", "")).strip()]
    failed_gates = [g for g in gates if g["status"] == "failed"]
    failed = bool(failed_gates or blocking or any(r["status"] == "failed" for r in reviews.values()))
    verdict = "fail" if failed else "incomplete" if gaps else "pass"

    report = {
        "schema": REPORT_SCHEMA,
        "verdict": verdict,
        "candidate": run["candidate"],
        "base": run["base"],
        "head": run["head"],
        "gates": gates,
        "reviews": [{"reviewer": n, "status": r["status"], "independence": r.get("independence"), "model": r.get("model"),
                     "summary": r["summary"], "checked": r.get("checked", [])} for n, r in reviews.items()],
        "not_applicable_reviewers": run["not_applicable_reviewers"],
        "blocking": blocking,
        "advisory": advisory,
        "friction": friction,
        "risk": run.get("risk", []),
        "reversibility": run.get("reversibility"),
        "undo": run.get("undo"),
        "gaps": gaps,
        "notes": [gaps_note] if gaps_note else [],
    }
    write_json(directory / "report.json", report)
    remove_scratch(root)
    keep = ("reviewer", "basis", "summary", "file", "line", "criterion", "decision")
    record(root, "verify-report", verdict=verdict, candidate=run["candidate"], base=run["base"], task_source=run.get("task_source"),
           review_mode=run["review_mode"], changed_lines=run["changed_lines"], changed_modules=run["changed_modules"],
           gates=[{"name": g["name"], "status": g["status"], "seconds": g.get("seconds")} for g in gates],
           reviews=[{"reviewer": n, "status": r["status"], "independence": r.get("independence"), "model": r.get("model")} for n, r in reviews.items()],
           blocking=[{k: f[k] for k in keep if f.get(k) is not None} for f in blocking],
           advisory=[{k: f[k] for k in keep if f.get(k) is not None} for f in advisory],
           friction=friction, gaps=gaps, attention=run["attention"], risk=[r["id"] for r in run.get("risk", [])],
           reversibility=run.get("reversibility"))

    print(f"verdict: {verdict}")
    for gate in gates:
        print(f"  gate   {gate['name']}: {gate['status']} ({gate['detail']})")
    for name, review in reviews.items():
        print(f"  review {name}: {review['status']}")
    for name in run["not_applicable_reviewers"]:
        print(f"  review {name}: not-applicable (no source or policy change)")
    for finding in blocking:
        where = f"{finding['file']}:{finding.get('line', '?')}: " if finding.get("file") else ""
        print(f"  blocking [{finding['reviewer']}] {where}{finding['summary']}")
    for gap in gaps:
        print(f"  gap: {gap}")
    for note in report["notes"]:
        print(f"  note: {note}")
    print(f"  {len(advisory)} advisory finding(s), {len(friction)} friction note(s); full report: {RUN_DIR}/report.json")
    return {"pass": PASS, "fail": FAIL, "incomplete": INCOMPLETE}[verdict]


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--version", action="version", version=VERSION)
    common = argparse.ArgumentParser(add_help=False)
    common.add_argument("--root", default=".", help="project root (default: current directory)")
    sub = parser.add_subparsers(dest="command", required=True)

    start = sub.add_parser("start", parents=[common], help="check the scaffold marker, pin the candidate, open a run")
    start.add_argument("--base", help="commit the change is measured against (default: HEAD when the tree is dirty, else the merge base with the default branch)")
    task = start.add_mutually_exclusive_group()
    task.add_argument("--task", help="file holding the task statement and acceptance criteria")
    task.add_argument("--task-text", help="the task statement, inline")
    start.add_argument("--review", choices=("auto", "full"), default="auto",
                       help=f"auto: one combined reviewer for a low-risk change of at most {COMBINED_MAX_LINES} lines; full: one reviewer per question")
    start.add_argument("--second-harness", help="command of a second agent harness, recorded so one reviewer can run on a different model family")
    start.set_defaults(run=cmd_start)
    gates = sub.add_parser("gates", parents=[common], help="run the gate commands and the history checks")
    gates.add_argument("--timeout", type=int, default=3600, help="seconds allowed per gate command (default: 3600)")
    gates.set_defaults(run=cmd_gates)
    scratch = sub.add_parser("scratch", parents=[common], help="make a disposable copy of the project for a reviewer's experiments")
    scratch.add_argument("--name", required=True, help="the reviewer the copy is for")
    scratch.set_defaults(run=cmd_scratch)
    sub.add_parser("report", parents=[common], help="validate reviewer results, write the verdict, remove the copies").set_defaults(run=cmd_report)

    args = parser.parse_args()
    root = Path(args.root).resolve()
    if not root.is_dir():
        parser.error(f"--root {args.root!r} is not a directory")
    try:
        return args.run(root, args)
    except Blocked as exc:
        print(f"blocked: {exc}", file=sys.stderr)
        return INCOMPLETE


if __name__ == "__main__":
    sys.exit(main())
