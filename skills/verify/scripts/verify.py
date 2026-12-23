#!/usr/bin/env python3
"""Deterministic half of the orchestrate verify skill.

Pins the candidate under test, runs the project's gates as subprocesses, and folds
gate results and reviewer findings into one verdict. Every verdict is appended to the
project's run history. Standard library only.

Usage:
  verify.py check [--base REF] [--full]
                        run the gates on the code as it is now, with no verdict; a run of the same code reuses what passed
  verify.py start [--base REF] [--task FILE | --task-text TEXT] [--review auto|full] [--fresh] [--oversize REASON] [--no-gates] [--second-harness CMD]
                        check the scaffold marker, pin the candidate, open a run, and start the gates in the background;
                        after a failed run of the same task, a repair round
  verify.py gates [--full] [--rerun]
                        show the gates of this run, or run them when 'start' did not; --full adds the full verify command at the end
  verify.py scratch --name NAME
                        make a disposable copy of the project for a reviewer's experiments
  verify.py journey NAME [--in COPY]
                        run one product journey through the driver, one at a time, once for each candidate
  verify.py report [--abandon]
                        validate reviewer results, write the verdict, remove the copies

Every command accepts --root (default: current directory).
Exit codes: 0 pass, 1 fail, 2 usage error, 3 incomplete or blocked.
"""

from __future__ import annotations

import argparse
import concurrent.futures
import fnmatch
import hashlib
import json
import os
import re
import shlex
import shutil
import signal
import subprocess
import sys
import tempfile
import time
from pathlib import Path
from typing import IO

VERSION = "0.6.0"

RUN_DIR = ".orchestrate/verify"
# Passed gate results, kept across runs so the same code is not checked twice. 'start' does not clear it.
GATES_DIR = ".orchestrate/gates"
HISTORY_DIR = ".orchestrate/history"
HISTORY_SCHEMA = "orchestrate-history/v1"
MARKER = ".orchestrate/scaffold.json"
SCAFFOLD_TOOL = ".orchestrate/scaffold.py"
LEDGER = "docs/decisions.md"
ARCHIVE = "docs/decisions-archive.md"
BACKLOG = "docs/backlog.md"
FEATURES = "docs/features.md"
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
# Recorded by scaffold for a project whose verify command is slow: the same checks without the journeys. Each round runs it
# with the journeys of the changed modules, and the full verify command runs once, when nothing else is left to fail.
QUICK_COMMAND = "verify_quick"
SMOKE = "smoke"
# The longest the full verify command may take before the next slice has to make it faster. A project sets its own in the marker.
VERIFY_BUDGET = 300
# Changed lines outside tests past which no verification starts. The orchestrate skill prints the same number.
HARD_LIMIT = 1200
LOCKFILES = ("package-lock.json", "pnpm-lock.yaml", "yarn.lock", "uv.lock", "Cargo.lock", "go.sum", "poetry.lock", "Gemfile.lock", "*.lock")
# A reviewer stops at this point and names what it did not reach. The tool reports a longer review; it does not stop one.
REVIEW_LIMIT_MINUTES = 20
REVIEWERS = ("spec", "decisions", "tests", "architecture")
SOURCE_ONLY_REVIEWERS = ("tests", "architecture")
COMBINED_REVIEWER = "combined"
SECURITY_REVIEWER = "security"
SCRATCH_PREFIX = "orchestrate-verify-"
# Held by the verify command and by each journey, so the product never runs twice at the same time on one machine.
PRODUCT_LOCK = "product.lock"
# Held by the background gates for as long as they run.
GATES_LOCK = "gates.lock"
JOURNEY_RE = re.compile(r"[a-z][a-z0-9-]*")
# At or below this many changed lines, with no change to the ledger, the contract, or the scaffold, one reviewer answers every question.
COMBINED_MAX_LINES = 80
# What a blocking finding may rest on. Anything else is advisory.
BLOCKING_BASES = ("criterion", "coverage", "decision", "contract", "regression", "evidence", "security")
# A basis that says the tests are thin, not that the product is wrong. Any finite suite has more such gaps, and a fresh
# reviewer finds a different one each round, so after the first review of a task a new one no longer blocks.
PROTECTION_BASES = ("coverage",)
REVIEW_STATUSES = ("passed", "failed", "blocked")
SEVERITIES = ("blocking", "advisory")
INDEPENDENCE = ("subagent", "same-context")
POLICY_KEYS = ("default_dependency_policy", "source_roots", "ignore", "modules", "rules", "exceptions", "invariants", "risk", "suppressions")
ARCHIVED_RE = re.compile(r"^Archived: " + re.escape(ARCHIVE) + r"$")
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


class product_lock:
    """One holder at a time for the things only one process can use: the product's ports, its device, its build directory.

    The lock is a file under the run directory's parent, so it survives 'start'. Without fcntl there is no lock.
    Worktrees share the lock of the main one when the project has a driver, because each worktree starts the same product.
    A driver that is proved to run several journeys at once does not need that.
    """

    def __init__(self, root: Path) -> None:
        try:
            marker = json.loads((root / MARKER).read_text(encoding="utf-8"))
            shared = bool(marker["commands"].get("driver")) and positive(marker.get("driver_parallel"), 1) == 1
        except (OSError, json.JSONDecodeError, KeyError, TypeError, AttributeError):
            shared = False
        self.path = (main_worktree(root) if shared else root) / RUN_DIR / PRODUCT_LOCK
        self.handle = None

    def __enter__(self) -> "product_lock":
        try:
            import fcntl
        except ImportError:
            return self
        self.path.parent.mkdir(parents=True, exist_ok=True)
        (self.path.parent / ".gitignore").write_text("*\n", encoding="utf-8")  # 'check' can come before the first run, and the lock is not part of the code
        self.handle = self.path.open("a")
        fcntl.flock(self.handle, fcntl.LOCK_EX)
        return self

    def __exit__(self, *_exc: object) -> None:
        if self.handle:
            self.handle.close()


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


def with_archive(decisions: dict[str, dict], archive: str | None) -> dict[str, dict]:
    """Put archived text back in its entry, so moving it is not a change and editing it is."""
    texts = parse_ledger(archive or "")
    for decision_id, entry in decisions.items():
        if any(ARCHIVED_RE.fullmatch(line) for line in entry["body"]):
            body = [line for line in entry["body"] if not ARCHIVED_RE.fullmatch(line)]
            entry["body"] = body + texts.get(decision_id, {"body": ["(the archived text is missing)"]})["body"]
    return decisions


def policy(text: str | None) -> dict | None:
    if text is None:
        return None
    try:
        data = json.loads(text)
    except json.JSONDecodeError:
        return {}
    if not isinstance(data, dict):
        return {}
    kept = {key: data.get(key) for key in POLICY_KEYS}
    if isinstance(kept["modules"], dict):  # which journeys exercise a module is a test mapping, not architecture policy
        kept["modules"] = {name: {k: v for k, v in module.items() if k != "journeys"} if isinstance(module, dict) else module
                           for name, module in kept["modules"].items()}
    return kept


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
    archive_path = root / ARCHIVE
    current = with_archive(parse_ledger(current_path.read_text(encoding="utf-8")) if current_path.is_file() else {},
                           archive_path.read_text(encoding="utf-8") if archive_path.is_file() else None)
    previous = with_archive(parse_ledger(base_ledger) if base_ledger is not None else {}, show(root, base, ARCHIVE))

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


def line_counts(root: Path, base: str, changes: dict[str, str]) -> dict[str, int]:
    """Added plus deleted lines for each file against the base, untracked files included. Binary files are left out."""
    counts: dict[str, int] = {}
    for line in git(root, "diff", "--numstat", "--no-renames", base).stdout.splitlines():
        added, deleted, rel = line.split("\t", 2)
        if added != "-":
            counts[rel] = int(added) + int(deleted)
    tracked = set(filter(None, git(root, "ls-files", "-z").stdout.split("\0")))
    for rel in changes:
        if rel not in tracked and (root / rel).is_file():
            try:
                counts[rel] = len((root / rel).read_text(encoding="utf-8").splitlines())
            except UnicodeDecodeError:
                pass
    return counts


def product_lines(contract: dict, counts: dict[str, int]) -> int:
    """The lines a reviewer has to hold: no tests, lock files, ignored paths, or backlog. The orchestrate skill's 'size' counts the same."""
    skip = [*LOCKFILES, BACKLOG, *[p for p in contract.get("ignore") or [] if isinstance(p, str)]]
    return sum(n for rel, n in counts.items() if not TEST_PATH_RE.search(rel)
               and not any(fnmatch.fnmatch(rel, p) or fnmatch.fnmatch(Path(rel).name, p) for p in skip))


def built_journeys(root: Path) -> dict[str, bool]:
    """Each journey in the feature map, and whether its feature is built."""
    path = root / FEATURES
    rows = path.read_text(encoding="utf-8").splitlines() if path.is_file() else []
    cells = [[c.strip().strip("`") for c in re.split(r"(?<!\\)\|", row.strip().strip("|"))] for row in rows if row.startswith("|")]
    return {c[1]: c[2] == "built" for c in cells if len(c) == 4 and c[2] in ("planned", "built")}


def gate_plan(root: Path, commands: dict, contract: dict, changes: dict[str, str]) -> dict:
    """Which level the rounds run at. Quick needs proof of what the change can affect; without it the full verify command runs."""
    if not str(commands.get(QUICK_COMMAND) or "").strip():
        return {"level": "full", "reason": "the marker records no quick verify command", "journeys": []}
    modules = {n: m for n, m in (contract.get("modules") or {}).items() if isinstance(m, dict)}
    driver = bool(str(commands.get("driver") or "").strip())
    journeys: set[str] = set()
    for rel in changes:
        if rel.endswith(".md"):
            continue
        owner = next((n for n, m in modules.items() if any(inside(rel, p) for p in m.get("paths") or [] if isinstance(p, str))), None)
        if owner is None:
            return {"level": "full", "reason": f"{rel} is outside every module, so any journey can be affected", "journeys": []}
        if driver and not isinstance(modules[owner].get("journeys"), list):
            return {"level": "full", "reason": f"module '{owner}' does not list the journeys that exercise it", "journeys": []}
        journeys |= {j for j in modules[owner].get("journeys") or [] if isinstance(j, str)}
    built = built_journeys(root)
    affected = sorted(j for j in journeys if built.get(j, True))
    if driver and not affected:
        affected = [SMOKE]
    return {"level": "quick", "reason": "every changed file belongs to a module that lists its journeys", "journeys": affected if driver else []}


def ledger_extract(root: Path, base: str, contract: dict, changes: dict[str, str], modules: list[str], risk: list[dict], task: str | None) -> str | None:
    """The decisions that bear on this change in full, and every other live one as a title. None without a ledger."""
    path = root / LEDGER
    if not path.is_file():
        return None
    text = path.read_text(encoding="utf-8")
    entries: dict[str, dict] = {}
    current, fence = None, None
    for line in text.splitlines():
        stripped = line.strip()
        if fence:
            fence = None if stripped.startswith(fence) else fence
        elif stripped.startswith(("```", "~~~")):
            fence = stripped[:3]
        elif line.startswith("## "):
            match = HEADING_RE.fullmatch(line.rstrip())
            current = entries.setdefault(match.group(1), {"title": match.group(2).strip(), "lines": [], "status": "?"}) if match else None
        if current is not None:
            current["lines"].append(line)
            status = re.match(r"^- Status:\s*(\S+)", line)
            if status and current["status"] == "?":
                current["status"] = status.group(1)
    previous = parse_ledger(show(root, base, LEDGER) or "")
    before = dict(re.findall(r"^## (D-\d{4,}): .*\n+- Status:\s*(\S+)", show(root, base, LEDGER) or "", re.M))
    owned = {n: m for n, m in (contract.get("modules") or {}).items() if n in modules and isinstance(m, dict)}
    cited = {str(d) for m in owned.values() for d in m.get("decisions") or []}
    touched = {r["id"] for r in risk}
    for key in ("rules", "exceptions", "invariants", "risk"):
        for item in contract.get(key) or []:
            if not isinstance(item, dict) or not item.get("decision"):
                continue
            named = {item.get("from"), item.get("to")} & set(modules) if key in ("rules", "exceptions") else True
            if named and (key != "risk" or str(item.get("id")) in touched):
                cited.add(str(item["decision"]))
    named_in = (task or "") + "\n".join(line for rel, _, line in added_lines(root, base, changes) if rel not in (LEDGER, ARCHIVE))
    cited |= set(re.findall(r"\bD-\d{4,}\b", named_in))
    places = [f"`{n}`" for n in owned] + [p.rstrip("/") for m in owned.values() for p in m.get("paths") or [] if isinstance(p, str)]
    whole, titles, closed = [], [], []
    for decision_id, entry in entries.items():
        body = "\n".join(entry["lines"]).rstrip()
        moved = decision_id not in previous or before.get(decision_id) != entry["status"]
        if moved or (entry["status"] not in ("superseded", "retired") and (decision_id in cited or any(p in body for p in places))):
            whole.append(body)
        elif entry["status"] in ("superseded", "retired"):
            closed.append(decision_id)
        else:
            titles.append(f"- {decision_id} [{entry['status']}] {entry['title']}")
    return "\n".join([
        "# Decisions for this change", "",
        f"Made by the verify tool from {LEDGER}. It has {len(whole)} entries in full and {len(titles)} as a title.", "",
        "## In full", "", "Cited for a changed module, a rule, an invariant, or a touched risk surface; named in the task or the diff; or new or moved in this change.", "",
        "\n\n".join(re.sub(r"^## ", "### ", body) for body in whole) or "None.", "",
        "## Titles of the other live decisions", "", f"Read an entry in {LEDGER} when its title can bear on this change.", "",
        *(titles or ["None."]), "", "## Closed", "", ", ".join(closed) or "None.", ""])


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
    counts = line_counts(root, base, changes)
    lines, product = sum(counts.values()), product_lines(contract, counts)
    oversize = (args.oversize or "").strip() or None
    if product > HARD_LIMIT and base != EMPTY_TREE and not oversize:
        raise Blocked(f"the change has {product} changed lines outside tests, above the hard limit of {HARD_LIMIT}; reviews of a change this size do not settle. "
                      "Split it and verify each part. A task statement cannot waive this. When the developer accepts the size, pass --oversize \"<their words>\"")
    risk = risk_surfaces(contract, changes)

    task, task_source = None, None
    if args.task:
        task_path = Path(args.task)
        if not task_path.is_absolute():
            task_path = Path.cwd() / task_path
        if not task_path.is_file():
            raise Blocked(f"task file '{args.task}' does not exist")
        task = task_path.read_text(encoding="utf-8")
        for home in (root, main_worktree(root)):  # the task statement of a slice in a worktree stays in the main one
            try:
                task_source = task_path.resolve().relative_to(home.resolve()).as_posix()
                break
            except ValueError:
                task_source = None
    elif args.task_text:
        task = args.task_text
    reversibility = REVERSIBILITY_RE.search(task or "")
    reversibility = reversibility.group(1).lower() if reversibility else None
    undo = UNDO_RE.search(task or "")
    required, review_mode = review_plan(questions, args.review, lines, changes, notes, risk, reversibility == "one-way")

    directory = run_dir(root)
    files = manifest(root)
    repair = None if args.fresh else repair_round(root, base, task_source, task, files)
    stop_gates(root)
    if directory.exists():
        remove_scratch(root)
        with product_lock(root):  # never delete a journey's output under a driver that still runs
            for entry in directory.iterdir():
                if entry.name != PRODUCT_LOCK:
                    shutil.rmtree(entry) if entry.is_dir() and not entry.is_symlink() else entry.unlink()
    (directory / "reviews").mkdir(parents=True, exist_ok=True)
    (directory / ".gitignore").write_text("*\n", encoding="utf-8")
    if task and task.strip():
        (directory / "task.md").write_text(task.rstrip() + "\n", encoding="utf-8")
    commands = {name: marker["commands"][name] for name in GATE_ORDER
                if name in GATE_COMMANDS or isinstance(marker["commands"].get(name), str) and marker["commands"][name].strip()}
    driver = marker["commands"].get("driver")
    plan = gate_plan(root, marker["commands"], contract, changes)
    if plan["level"] == "quick":
        commands[QUICK_COMMAND] = marker["commands"][QUICK_COMMAND]
    extract = ledger_extract(root, base, contract, changes, modules, risk, task)
    if extract is not None:
        (directory / "decisions.md").write_text(extract, encoding="utf-8")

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
        "gate_plan": plan,
        "verify_budget_seconds": positive(marker.get("verify_budget_seconds"), VERIFY_BUDGET),
        "driver": driver if isinstance(driver, str) and driver.strip() else None,
        "driver_parallel": positive(marker.get("driver_parallel"), 1),
        "decisions": f"{RUN_DIR}/decisions.md" if extract is not None else None,
        "review_limit_minutes": REVIEW_LIMIT_MINUTES,
        "second_harness": (args.second_harness or "").strip() or None,
        "changed_files": changes,
        "changed_source_files": sources,
        "changed_modules": modules,
        "changed_lines": lines,
        "product_lines": product,
        "oversize": oversize if product > HARD_LIMIT else None,
        "attention": notes,
        "risk": risk,
        "review_mode": review_mode,
        "review_questions": questions,
        "required_reviewers": required,
        "not_applicable_reviewers": [r for r in REVIEWERS if r not in questions],
        "repair": repair,
    }
    write_json(directory / "run.json", run)
    write_json(directory / "manifest.json", files)
    adopt_journeys(root, run, files)
    write_check_command(root)
    background = not args.no_gates and launch_gates(root)
    print(json.dumps(run, indent=2))
    names = ", ".join(required)
    print(f"note: the gates run in the background at the {plan['level']} level. Start the reviewers now, all in one batch: {names}. 'report' waits for the gates."
          if background else f"note: the gates are not running. Run 'gates' in the background and start the reviewers at the same time: {names}.", file=sys.stderr)
    if repair:
        print(f"note: round {repair['round']} for this task: a repair round. Reviewers confirm the {len(repair['findings'])} earlier blocking finding(s) "
              f"and review the {len(repair['changed_files'])} file(s) the repair changed; a new test gap elsewhere is advisory. "
              "Pass --fresh for a full review.", file=sys.stderr)
    if run["task"] is None:
        print("note: no task statement was given; the spec and tests questions cannot be answered without one, so the verdict cannot be a pass", file=sys.stderr)
    return PASS


def repair_round(root: Path, base: str, task_source: str | None, task: str | None, files: dict[str, str]) -> dict | None:
    """What the previous run of the same task blocked on, when it failed and the candidate moved since. None for a first review.

    The first review of a task is the hunt. A fresh reviewer that hunts again after each repair finds a different gap each
    time, so a later round confirms the earlier findings and reviews what the repair changed.
    """
    directory = run_dir(root)
    try:
        previous = json.loads((directory / "run.json").read_text(encoding="utf-8"))
        report = json.loads((directory / "report.json").read_text(encoding="utf-8"))
        before = json.loads((directory / "manifest.json").read_text(encoding="utf-8"))
        earlier_task = (directory / "task.md").read_text(encoding="utf-8")
    except (OSError, json.JSONDecodeError):
        return None
    if not all(isinstance(value, dict) for value in (previous, report, before)) or report.get("verdict") != "fail":
        return None
    same_task = bool(task and task.strip()) and (task.split() == earlier_task.split() or (task_source is not None and task_source == previous.get("task_source")))
    changed = sorted(rel for rel in set(before) | set(files) if before.get(rel) != files.get(rel))
    if not same_task or previous.get("base") != base or report.get("candidate") != previous.get("candidate") or not changed:
        return None
    keep = ("reviewer", "basis", "summary", "file", "line", "criterion", "decision", "evidence")
    return {
        "round": int((previous.get("repair") or {}).get("round", 1)) + 1,
        "previous_candidate": previous.get("candidate"),
        "changed_files": changed,
        "findings": [{k: f[k] for k in keep if f.get(k) is not None} for f in report.get("blocking") or [] if isinstance(f, dict)],
        "failed_gates": [g.get("name") for g in report.get("gates") or [] if isinstance(g, dict) and g.get("status") == "failed"],
    }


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
    skip = {root / RUN_DIR, root / GATES_DIR, root / ".orchestrate" / "publish"}
    try:
        shutil.copytree(root, destination, symlinks=True, dirs_exist_ok=True,
                        ignore=lambda directory, names: [n for n in names if Path(directory) / n in skip])
    except shutil.Error as exc:  # the gates build at the same time, and a build output can vanish while it is copied
        lost = [str(error[0]) for error in exc.args[0] if os.path.lexists(error[0])]
        candidate = read_json(run_dir(root) / "manifest.json", "the candidate manifest")
        lost += [rel for rel in candidate if not (destination / rel).is_file()]
        if lost:
            shutil.rmtree(destination, ignore_errors=True)
            raise Blocked(f"the copy is incomplete: {', '.join(lost[:5])}") from None
    write_json(run_dir(root) / "scratch.json", {"copies": [*scratch_copies(root), str(destination)]})
    print(destination)
    return PASS


def driver_result(stdout: str) -> dict | None:
    """The last JSON object the driver printed, tolerating build output before it."""
    decoder = json.JSONDecoder()
    found = None
    for match in re.finditer(r"^\s*\{", stdout, re.M):
        try:
            value, _ = decoder.raw_decode(stdout[match.end() - 1:])
        except json.JSONDecodeError:
            continue
        if isinstance(value, dict):
            found = value
    return found


def scratch_reviewer(copy: str) -> str:
    """The reviewer a copy was made for, from the name the tool gave its directory."""
    return Path(copy).name[len(SCRATCH_PREFIX):].rsplit("-", 1)[0]


def positive(value: object, default: int) -> int:
    return value if isinstance(value, int) and not isinstance(value, bool) and value > 0 else default


# Every process group this tool started and that still runs, so a stopped tool leaves none behind.
CHILDREN: set[int] = set()


def kill_group(pid: int) -> None:
    try:
        os.killpg(pid, signal.SIGKILL)
    except (ProcessLookupError, PermissionError):
        pass


def stop_children(*_signal: object) -> None:
    for pid in list(CHILDREN):
        kill_group(pid)
    os._exit(FAIL)


def run_command(command: str, where: Path, timeout: int, stdout: IO, stderr: IO | int) -> tuple[int | None, float]:
    """(exit code or None on a timeout, seconds). A timeout ends everything the command started.

    The output goes to files, not pipes: a build daemon that outlives the command keeps a pipe open, and reading it would never end.
    """
    started = time.monotonic()
    process = subprocess.Popen(command, shell=True, cwd=where, stdin=subprocess.DEVNULL, stdout=stdout, stderr=stderr, start_new_session=True)
    CHILDREN.add(process.pid)
    try:
        code: int | None = process.wait(timeout=timeout)
    except subprocess.TimeoutExpired:
        kill_group(process.pid)
        process.wait()
        code = None
    finally:
        CHILDREN.discard(process.pid)
    return code, round(time.monotonic() - started, 1)


def run_journey(driver: str, name: str, where: Path, out: Path, timeout: int, stamp: dict) -> dict:
    out.mkdir(parents=True, exist_ok=True)
    command = f"{driver} {name} --out {shlex.quote(str(out))}"
    with tempfile.TemporaryFile("w+", encoding="utf-8", errors="replace") as out_file, tempfile.TemporaryFile("w+", encoding="utf-8", errors="replace") as err_file:
        code, seconds = run_command(command, where, timeout, out_file, err_file)
        out_file.seek(0)
        err_file.seek(0)
        stdout, stderr = out_file.read(), err_file.read()
    output = driver_result(stdout)
    return {"journey": name, **stamp, "command": command, "exit": code, "timed_out": code is None, "seconds": seconds,
            "out": str(out), "output": output, "stdout": None if output else stdout[-4000:], "stderr": stderr[-4000:]}


def kept_journey(kept: Path, stamp: dict) -> dict | None:
    """The result this directory holds, when it is for the same code."""
    try:
        result = json.loads((kept / "result.json").read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return None
    return result if isinstance(result, dict) and all(result.get(k) == v for k, v in stamp.items()) else None


def cmd_journey(root: Path, args: argparse.Namespace) -> int:
    """Run one journey through the product driver. The candidate's own result is kept and returned to every later caller."""
    run = load_run(root)
    if not run.get("driver"):
        raise Blocked("the scaffold marker records no product driver, so there is no journey to run")
    if not JOURNEY_RE.fullmatch(args.name):
        raise Blocked("the journey name must be lowercase letters, digits, and dashes, as '<driver> --list' prints it")
    where = root
    if args.copy:
        where = Path(args.copy).resolve()
        if str(where) not in {str(Path(c).resolve()) for c in scratch_copies(root)}:
            raise Blocked("--in must name a copy that 'scratch' made in this run")
    kept, stamp = run_dir(root) / "journeys" / args.name, {"candidate": run["candidate"]}
    stop_on_signal()
    with product_lock(root):
        result = kept_journey(kept, stamp) if where == root else None
        if result:
            print(json.dumps({**result, "reused": True}, indent=2))
            return PASS if result.get("exit") == 0 else FAIL
        out = kept if where == root else Path(tempfile.mkdtemp(prefix="journey-", dir=where.parent if where.parent.is_dir() else None))
        result = run_journey(run["driver"], args.name, where, out, args.timeout, stamp if where == root else {"candidate": None})
        if where == root:
            write_json(kept / "result.json", result)
    print(json.dumps(result, indent=2))
    return PASS if result["exit"] == 0 else FAIL


def stop_on_signal() -> None:
    for name in (signal.SIGTERM, signal.SIGINT):
        signal.signal(name, stop_children)


# ---------------------------------------------------------------------------- gates


def tree_id(files: dict[str, str]) -> str:
    """What a kept gate result is valid for: the candidate without the backlog, which the orchestrate tool writes between two checks."""
    return candidate_id({rel: digest for rel, digest in files.items() if rel != BACKLOG})


def gates_dir(root: Path) -> Path:
    directory = root / GATES_DIR
    directory.mkdir(parents=True, exist_ok=True)
    (directory / ".gitignore").write_text("*\n", encoding="utf-8")
    return directory


def write_check_command(root: Path) -> None:
    """Leave a command that an implementer can run without knowing where this skill is installed."""
    path = gates_dir(main_worktree(root)) / "check.py"
    path.write_text(f'''"""Runs 'verify.py check' on the current directory. Written by the verify skill; the path is this machine's."""
import subprocess
import sys

sys.exit(subprocess.run([sys.executable, {str(Path(__file__).resolve())!r}, "check", *sys.argv[1:]]).returncode)
''', encoding="utf-8")


def passed_gates(root: Path, tree: str) -> dict[str, dict]:
    """Command -> its result, for the commands that passed on exactly this code."""
    try:
        kept = json.loads((root / GATES_DIR / "results.json").read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return {}
    passed = kept.get("passed") if isinstance(kept, dict) and kept.get("tree") == tree else None
    return passed if isinstance(passed, dict) else {}


def adopt_journeys(root: Path, run: dict, files: dict[str, str]) -> None:
    """Take over the journeys that 'check' ran on this same code, captures included."""
    tree = tree_id(files)
    for path in sorted((root / GATES_DIR / "journeys").glob("*/result.json")):
        result = kept_journey(path.parent, {"tree": tree, "exit": 0})
        if result:
            target = run_dir(root) / "journeys" / path.parent.name
            shutil.copytree(path.parent, target, dirs_exist_ok=True)
            write_json(target / "result.json", {**result, "candidate": run["candidate"], "out": str(target)})


def run_gates(root: Path, names: list[str], commands: dict[str, str], logs: Path, timeout: int, reuse: bool = True) -> list[dict]:
    """Run each command, or take its kept result when it passed on this same code. Only a pass is kept."""
    tree = tree_id(manifest(root))
    passed = passed_gates(root, tree) if reuse else {}
    results = []
    for name in names:
        command, log = commands[name], logs / f"{name}.log"
        kept = passed.get(command)
        copy = gates_dir(root) / f"{name}.log"  # 'start' clears the run's own logs, and a kept result needs one to show
        if kept:
            if copy != log and copy.is_file():
                shutil.copyfile(copy, log)
            results.append({"name": name, "command": command, "status": "passed", "detail": f"exit 0, kept from {kept['at']} on the same code",
                            "seconds": kept["seconds"], "log": log.relative_to(root).as_posix(), "reused": True})
            continue
        with log.open("w", encoding="utf-8") as handle, product_lock(root):
            code, seconds = run_command(command, root, timeout, handle, subprocess.STDOUT)
        status, detail = ("blocked", f"timed out after {timeout} seconds") if code is None else ("passed" if code == 0 else "failed", f"exit {code}")
        results.append({"name": name, "command": command, "status": status, "detail": detail, "seconds": seconds, "log": log.relative_to(root).as_posix()})
        if status == "passed":
            passed[command] = {"at": time.strftime("%Y-%m-%dT%H:%M:%S%z"), "seconds": seconds}
            if copy != log:
                shutil.copyfile(log, copy)
    if tree_id(manifest(root)) == tree:  # a command that changed the code proved nothing about it
        write_json(gates_dir(root) / "results.json", {"tree": tree, "passed": passed})
    return results


def run_affected(root: Path, driver: str, journeys: list[str], parallel: int, home: Path, stamp: dict, timeout: int) -> dict:
    """The journeys of the changed modules as one gate, several at a time when the driver isolates each run."""
    started = time.monotonic()

    def one(name: str) -> dict:
        result = kept_journey(home / name, stamp)
        if result is None:
            result = run_journey(driver, name, root, home / name, timeout, stamp)
            write_json(home / name / "result.json", result)
        return result

    with product_lock(root), concurrent.futures.ThreadPoolExecutor(max_workers=parallel) as pool:
        results = list(pool.map(one, journeys))
    failed = [r["journey"] for r in results if r["exit"] != 0 and not r["timed_out"]]
    late = [r["journey"] for r in results if r["timed_out"]]
    detail = "; ".join(filter(None, [f"failed: {', '.join(failed)}" if failed else "", f"timed out: {', '.join(late)}" if late else ""]))
    return {"name": "journeys", "command": f"{driver} <{', '.join(journeys)}>", "status": "failed" if failed else "blocked" if late else "passed",
            "detail": detail or f"passed: {', '.join(journeys)}", "seconds": round(time.monotonic() - started, 1), "log": home.relative_to(root).as_posix()}


def quick_names(commands: dict[str, str]) -> list[str]:
    return [n for n in (*GATE_ORDER[:-1], QUICK_COMMAND) if n in commands]


def print_gates(results: list[dict], budget: int) -> int:
    for gate in results:
        print(f"{gate['name']}: {gate['status']} ({gate['detail']})")
    seconds = verify_seconds(results)
    if seconds is not None and seconds > budget:
        print(f"over budget: the verify command took {seconds} s, and the budget is {budget} s. The next slice has to make it faster")
    statuses = {g["status"] for g in results}
    return FAIL if "failed" in statuses else INCOMPLETE if "blocked" in statuses else PASS


def verify_seconds(results: list[dict]) -> float | None:
    return next((g["seconds"] for g in results if g["name"] == "verify" and isinstance(g.get("seconds"), (int, float))), None)


def gates_running(root: Path) -> bool:
    try:
        import fcntl
    except ImportError:
        return False
    path = root / GATES_DIR / GATES_LOCK
    if not path.is_file():
        return False
    with path.open("a") as handle:
        try:
            fcntl.flock(handle, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError:
            return True
    return False


def launch_gates(root: Path) -> bool:
    """Start the gates in a process of their own. It inherits a held lock, so there is no moment in which it runs and looks stopped."""
    try:
        import fcntl
    except ImportError:
        return False
    with (gates_dir(root) / GATES_LOCK).open("a") as lock, (run_dir(root) / "gates.out").open("w") as out:
        fcntl.flock(lock, fcntl.LOCK_EX)
        worker = subprocess.Popen([sys.executable, str(Path(__file__).resolve()), "gates", "--worker", "--root", str(root)], cwd=root, stdin=subprocess.DEVNULL,
                                  stdout=out, stderr=out, pass_fds=(lock.fileno(),), start_new_session=True)
    write_json(run_dir(root) / "gates-worker.json", {"pid": worker.pid})
    return True


def stop_gates(root: Path) -> None:
    """End the background gates of an earlier run. The held lock proves that the recorded process is still ours."""
    if not gates_running(root):
        return
    pid = read_json(run_dir(root) / "gates-worker.json", "the record of the background gates").get("pid")
    if isinstance(pid, int):
        try:
            os.kill(pid, signal.SIGTERM)
        except ProcessLookupError:
            pass
    deadline = time.monotonic() + 30
    while gates_running(root):
        if time.monotonic() > deadline:
            raise Blocked("the gates of the previous run do not stop; end them and start again")
        time.sleep(0.1)


def missing_reviews(root: Path, run: dict) -> list[str]:
    return [name for name in run["required_reviewers"] if not (run_dir(root) / "reviews" / f"{name}.json").is_file()]


def cmd_gates(root: Path, args: argparse.Namespace) -> int:
    run = load_run(root)
    directory, commands = run_dir(root), run["commands"]
    path, budget = directory / "gates.json", run["verify_budget_seconds"]
    if args.rerun and not args.worker:
        stop_gates(root)
        path.unlink(missing_ok=True)
    elif not args.worker and gates_running(root):
        waiting = missing_reviews(root, run)
        print("the gates still run in the background. Do not wait for them: " +
              (f"start the reviewers that have no result yet: {', '.join(waiting)}" if waiting else "run 'report', which waits"), file=sys.stderr)
        return INCOMPLETE
    done = read_json(path, "gates.json") if path.is_file() else None
    stop_on_signal()

    if args.full and run["gate_plan"]["level"] == "quick":
        if done is None:
            raise Blocked("the quick gates have no result yet; run 'gates' first")
        if any(g["name"] == "verify" for g in done["gates"]):
            return print_gates(done["gates"], budget)
        if any(g["status"] != "passed" and g["status"] != "not-applicable" for g in done["gates"]):
            raise Blocked("a quick gate did not pass, so the full verify command proves nothing yet; run 'report'")
        waiting = missing_reviews(root, run)
        if waiting:
            raise Blocked(f"the full verify command runs last, when no review can fail any more; no result yet from {', '.join(waiting)}")
        done["gates"] += run_gates(root, ["verify"], commands, directory, args.timeout)
        write_json(path, done)
        return print_gates(done["gates"], budget)
    if done is not None:
        return print_gates(done["gates"], budget)

    quick = run["gate_plan"]["level"] == "quick"
    began = time.time()
    results = run_gates(root, quick_names(commands) if quick else [n for n in GATE_ORDER if n in commands], commands, directory, args.timeout, reuse=not args.rerun)
    if quick and run["gate_plan"]["journeys"]:
        results.append(run_affected(root, run["driver"], run["gate_plan"]["journeys"], run["driver_parallel"], directory / "journeys",
                                    {"candidate": run["candidate"]}, args.timeout))
    results += history_checks(root, run["base"])
    write_json(path, {"candidate": run["candidate"], "level": run["gate_plan"]["level"], "started": began, "finished": time.time(), "gates": results})
    return print_gates(results, budget)


def cmd_check(root: Path, args: argparse.Namespace) -> int:
    """The gates on the code as it is now, with no run and no verdict. A later run of the same code takes over what passed."""
    marker = read_json(root / MARKER, "the scaffold marker")
    contract = read_json(root / CONTRACT, CONTRACT)
    recorded = marker["commands"]
    commands = {n: recorded[n] for n in (*GATE_ORDER, QUICK_COMMAND) if isinstance(recorded.get(n), str) and recorded[n].strip()}
    base = resolve_base(root, args.base)
    plan = gate_plan(root, recorded, contract, changed_files(root, base))
    quick = plan["level"] == "quick" and not args.full
    home = gates_dir(root)
    stop_on_signal()
    results = run_gates(root, quick_names(commands) if quick else [n for n in GATE_ORDER if n in commands], commands, home, args.timeout)
    if quick and plan["journeys"]:
        results.append(run_affected(root, recorded["driver"], plan["journeys"], positive(marker.get("driver_parallel"), 1), home / "journeys",
                                    {"tree": tree_id(manifest(root))}, args.timeout))
    results += history_checks(root, base)
    print(f"level: {'quick' if quick else 'full'} ({'asked for with --full' if args.full else plan['reason']})")
    return print_gates(results, positive(marker.get("verify_budget_seconds"), VERIFY_BUDGET))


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
        unchecked = review.get("unchecked", [])
        if not isinstance(unchecked, list) or not all(isinstance(c, str) and c.strip() for c in unchecked):
            problems.append("unchecked must be a list of strings: what the time limit left undone")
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
                elif basis in ("criterion", "coverage") and not (isinstance(finding.get("criterion"), str) and finding["criterion"].strip()):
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


def demotion(run: dict, name: str, finding: dict) -> str | None:
    """Why a finding its reviewer called blocking does not block this run. None when it does."""
    if name in run.get("not_applicable_reviewers", []):
        return f"the tool marked the {name} question not applicable to this change, so its findings are advisory"
    repair = run.get("repair")
    if repair and finding.get("basis") in PROTECTION_BASES and not finding.get("carried") and finding.get("file") not in repair["changed_files"]:
        return (f"round {repair['round']} is a repair round: this test gap does not repeat an earlier finding, and it is not in a file the repair changed")
    return None


def cmd_report(root: Path, args: argparse.Namespace) -> int:
    run = load_run(root)
    directory = run_dir(root)
    gaps: list[str] = []

    waiting = sorted({scratch_reviewer(c) for c in scratch_copies(root) if Path(c).name.startswith(SCRATCH_PREFIX) and Path(c).is_dir()} - {p.stem for p in (directory / "reviews").glob("*.json")})
    if waiting and not args.abandon:
        raise Blocked(f"{', '.join(waiting)} took a disposable copy and wrote no result yet; a verdict now would delete the copy under a reviewer "
                      "that still works. Wait for it, or pass --abandon when that reviewer died")

    if gates_running(root):
        absent = missing_reviews(root, run)
        if absent and not args.abandon:
            raise Blocked(f"no result yet from {', '.join(absent)}; wait for the reviewers, and start each one that you did not start")
        print("waiting for the gates", file=sys.stderr, flush=True)
        while gates_running(root):
            time.sleep(0.2)
    gates_path = directory / "gates.json"
    gate_record = read_json(gates_path, "gates.json") if gates_path.is_file() else {}
    gates = gate_record.get("gates", [])
    if not gates:
        gaps.append("the gates did not run; run 'gates', then 'report'")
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
        before = read_json(directory / "manifest.json", "the candidate manifest")
        drift = sorted(p for p in set(before) | set(now) if before.get(p) != now.get(p))
        gaps.append(f"the candidate changed during verification ({', '.join(drift[:8])}{' ...' if len(drift) > 8 else ''}); the evidence is stale")

    blocking, advisory = [], []
    for name, review in reviews.items():
        for finding in review["findings"]:
            reason = demotion(run, name, finding) if finding["severity"] == "blocking" else None
            if reason:
                advisory.append({"reviewer": name, **finding, "severity": "advisory", "demoted": reason})
            else:
                (blocking if finding["severity"] == "blocking" else advisory).append({"reviewer": name, **finding})
    demoted = [f for f in advisory if f.get("demoted")]
    journeys = []
    for path in sorted((directory / "journeys").glob("*/result.json")):
        result = read_json(path, "a journey result")
        journeys.append({"journey": result.get("journey"), "status": "passed" if result.get("exit") == 0 else "failed",
                         "seconds": result.get("seconds"), "current": result.get("candidate") == run["candidate"]})
    friction = [{"reviewer": name, "text": review["friction"].strip()} for name, review in reviews.items() if str(review.get("friction", "")).strip()]
    failed_gates = [g for g in gates if g["status"] == "failed"]
    failed = bool(failed_gates or blocking)
    verdict = "fail" if failed else "incomplete" if gaps else "pass"
    if verdict == "pass" and not any(g["name"] == "verify" for g in gates):
        raise Blocked("the quick gates and every review passed; a pass also needs the full verify command. Run 'gates --full', then 'report'")
    seconds, budget = verify_seconds(gates), run["verify_budget_seconds"]
    opened = (directory / "run.json").stat().st_mtime
    minutes = {n: round((((directory / "reviews" / f"{n}.json").stat().st_mtime) - opened) / 60, 1) for n in reviews}
    timing = {"verify_seconds": seconds, "budget_seconds": budget, "over_budget": seconds is not None and seconds > budget,
              "gates_minutes": round((gate_record["finished"] - gate_record["started"]) / 60, 1) if "finished" in gate_record else None,
              "review_minutes": minutes}

    def status_of(name: str, review: dict) -> str:
        """A review fails only on a finding that still blocks."""
        return "passed" if review["status"] == "failed" and not any(f["reviewer"] == name for f in blocking) else review["status"]

    notes = [gaps_note] if gaps_note else []
    if demoted:
        notes.append(f"{len(demoted)} finding(s) were reported as blocking and count as advisory; each says why under 'demoted'")
    if timing["over_budget"]:
        notes.append(f"the verify command took {seconds} s, above its budget of {budget} s; the next slice has to make it faster before it adds features")
    notes += [f"review '{n}' took {m} minutes, above the limit of {run['review_limit_minutes']}" for n, m in minutes.items() if m > run["review_limit_minutes"]]
    notes += [f"review '{n}' did not reach: {'; '.join(r['unchecked'])}" for n, r in reviews.items() if r.get("unchecked")]
    if run.get("oversize"):
        notes.append(f"the change has {run['product_lines']} lines outside tests, above the hard limit of {HARD_LIMIT}; accepted because: {run['oversize']}")
    report = {
        "schema": REPORT_SCHEMA,
        "verdict": verdict,
        "candidate": run["candidate"],
        "base": run["base"],
        "head": run["head"],
        "gates": gates,
        "reviews": [{"reviewer": n, "status": status_of(n, r), "independence": r.get("independence"), "model": r.get("model"),
                     "summary": r["summary"], "checked": r.get("checked", [])} for n, r in reviews.items()],
        "not_applicable_reviewers": run["not_applicable_reviewers"],
        "repair": run.get("repair"),
        "journeys": journeys,
        "timing": timing,
        "blocking": blocking,
        "advisory": advisory,
        "friction": friction,
        "risk": run.get("risk", []),
        "reversibility": run.get("reversibility"),
        "undo": run.get("undo"),
        "gaps": gaps,
        "notes": notes,
    }
    write_json(directory / "report.json", report)
    remove_scratch(root)
    keep = ("reviewer", "basis", "summary", "file", "line", "criterion", "decision")
    record(root, "verify-report", verdict=verdict, candidate=run["candidate"], base=run["base"], task_source=run.get("task_source"),
           review_mode=run["review_mode"], changed_lines=run["changed_lines"], product_lines=run["product_lines"], oversize=run.get("oversize"),
           gate_level=run["gate_plan"]["level"], timing=timing, changed_modules=run["changed_modules"],
           gates=[{"name": g["name"], "status": g["status"], "seconds": g.get("seconds"), "reused": bool(g.get("reused"))} for g in gates],
           reviews=[{"reviewer": n, "status": status_of(n, r), "independence": r.get("independence"), "model": r.get("model")} for n, r in reviews.items()],
           blocking=[{k: f[k] for k in keep if f.get(k) is not None} for f in blocking],
           advisory=[{k: f[k] for k in (*keep, "demoted") if f.get(k) is not None} for f in advisory],
           round=(run.get("repair") or {}).get("round", 1), journeys=journeys,
           friction=friction, gaps=gaps, attention=run["attention"], risk=[r["id"] for r in run.get("risk", [])],
           reversibility=run.get("reversibility"))

    print(f"verdict: {verdict}")
    for gate in gates:
        print(f"  gate   {gate['name']}: {gate['status']} ({gate['detail']})")
    for name, review in reviews.items():
        print(f"  review {name}: {status_of(name, review)}")
    for name in run["not_applicable_reviewers"]:
        print(f"  review {name}: not-applicable (no source or policy change)")
    for finding in blocking:
        where = f"{finding['file']}:{finding.get('line', '?')}: " if finding.get("file") else ""
        print(f"  blocking [{finding['reviewer']}] {where}{finding['summary']}")
    for finding in demoted:
        print(f"  advisory, reported as blocking [{finding['reviewer']}] {finding['summary']}")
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
    start.add_argument("--fresh", action="store_true",
                       help="review everything again, also when the previous run of this task failed and this one would be a repair round")
    start.add_argument("--oversize", help=f"the developer's words for accepting a change of more than {HARD_LIMIT} lines outside tests")
    start.add_argument("--no-gates", action="store_true", help="do not start the gates; for a harness that ends background processes")
    start.add_argument("--second-harness", help="command of a second agent harness, recorded so one reviewer can run on a different model family")
    start.set_defaults(run=cmd_start)
    gates = sub.add_parser("gates", parents=[common], help="show the gates that 'start' runs in the background, or run them when it did not")
    gates.add_argument("--full", action="store_true", help="after quick gates and every review passed: run the full verify command, which a pass needs")
    gates.add_argument("--rerun", action="store_true", help="stop the background gates and run every command again, also one with a kept result")
    gates.add_argument("--worker", action="store_true", help=argparse.SUPPRESS)
    gates.add_argument("--timeout", type=int, default=3600, help="seconds allowed per gate command (default: 3600)")
    gates.set_defaults(run=cmd_gates)
    check = sub.add_parser("check", parents=[common], help="run the gates on the code as it is now, with no verdict; a later run of the same code reuses what passed")
    check.add_argument("--base", help="as for start")
    check.add_argument("--full", action="store_true", help="run the full verify command also when the quick level is enough")
    check.add_argument("--timeout", type=int, default=3600, help="seconds allowed per command (default: 3600)")
    check.set_defaults(run=cmd_check)
    scratch = sub.add_parser("scratch", parents=[common], help="make a disposable copy of the project for a reviewer's experiments")
    scratch.add_argument("--name", required=True, help="the reviewer the copy is for")
    scratch.set_defaults(run=cmd_scratch)
    journey = sub.add_parser("journey", parents=[common], help="run one product journey through the driver, one at a time, once for each candidate")
    journey.add_argument("name", help="the journey, as '<driver> --list' prints it")
    journey.add_argument("--in", dest="copy", help="run it in a copy that 'scratch' made, for a probe on changed code; the result is not kept")
    journey.add_argument("--timeout", type=int, default=1800, help="seconds allowed (default: 1800)")
    journey.set_defaults(run=cmd_journey)
    report = sub.add_parser("report", parents=[common], help="validate reviewer results, write the verdict, remove the copies")
    report.add_argument("--abandon", action="store_true", help="write the verdict although a reviewer that took a copy wrote no result; only when that reviewer died")
    report.set_defaults(run=cmd_report)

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
