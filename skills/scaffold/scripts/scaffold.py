#!/usr/bin/env python3
"""Deterministic checks for a project scaffolded under the orchestrate conventions.

Standard library only, so the file can be vendored into any project and run in its CI.

Usage:
  scaffold.py install                  copy this tool to .orchestrate/scaffold.py
  scaffold.py next-id                  print the next free decision id
  scaffold.py impact D-0004            list everything that rests on a decision
  scaffold.py check [--ledger-only]    validate ledger, discovery, contract, plan, feature map, and AGENTS.md
  scaffold.py archive                  move the text of superseded and retired decisions out of the ledger
  scaffold.py mark --mode ... --verify CMD --boundaries CMD --boundaries-self-test CMD
                   (--driver CMD [--driver-parallel N] | --no-driver REASON) [--invariants CMD]
                   [--verify-quick CMD] [--verify-budget SECONDS]
                                       run the gates, then write the scaffold marker
  scaffold.py status                   exit 0 only if the project is scaffolded

Every command accepts --root (default: current directory).
Exit codes: 0 success, 1 a check failed, 2 usage error.
"""

from __future__ import annotations

import argparse
import concurrent.futures
import datetime
import fnmatch
import hashlib
import json
import re
import shlex
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path

VERSION = "0.8.0"

LEDGER = "docs/decisions.md"
ARCHIVE = "docs/decisions-archive.md"
ARCHITECTURE_DOC = "docs/architecture.md"
PLAN = "docs/verification.md"
DISCOVERY = "docs/discovery.md"
CONTRACT = "architecture.json"
FEATURES = "docs/features.md"
AGENTS = "AGENTS.md"
MARKER = ".orchestrate/scaffold.json"
TOOL = ".orchestrate/scaffold.py"

MARKER_SCHEMA = "orchestrate-scaffold/v1"
CONTRACT_SCHEMA = "orchestrate-architecture/v1"
BLOCK_BEGIN = "<!-- orchestrate:scaffold:begin -->"
BLOCK_END = "<!-- orchestrate:scaffold:end -->"
MODES = ("greenfield", "brownfield")
# The block is an entry map. Past this many nonblank lines it has started to copy what the documents it points to already say.
BLOCK_MAX_LINES = 30
JOURNEY_RE = re.compile(r"^[a-z0-9][a-z0-9._-]*$")
# A feature is planned until a slice builds it. Scaffold builds structure, not features.
FEATURE_STATUSES = ("planned", "built")
# Every driver has this journey: start the built product from a clean state, confirm it is up, stop it.
SMOKE = "smoke"
# The longest the verify command may take, in seconds. The verify skill uses the same default when the marker sets none.
VERIFY_BUDGET = 300

STATUSES = ("proposed", "accepted", "needs-review", "superseded", "retired")
DEAD = ("superseded", "retired")
DECIDERS = ("human", "agent", "inherited")
LEDGER_FIELDS = ("status", "date", "decided by", "depends on", "supersedes", "enforced by")
PLAN_STATUSES = ("adopted", "planned", "not-applicable")
DISCOVERY_STATUSES = ("decided", "deferred", "not-applicable")

# Topics the discovery interview must settle before the foundation is fixed.
TOPICS = {
    "Product": (
        "Purpose and users", "Scope and non-goals", "Success criteria", "Critical user journeys",
    ),
    "Domain": (
        "Domain model and invariants", "Data ownership and lifecycle", "Ambiguous and edge-case behavior",
    ),
    "Interfaces": (
        "External systems and integrations", "Public interface and compatibility", "Trust boundaries and untrusted input",
    ),
    "Architecture": (
        "Module responsibilities", "Communication between modules", "State and concurrency",
        "Failure modes and recovery", "Configuration and environments", "Hazardous capabilities",
    ),
    "Quality": (
        "Performance and scale", "Security and privacy", "Accessibility and localization", "Observability",
    ),
    "Delivery": (
        "Platforms and runtime", "Build and distribution", "Release and rollback", "Dependency policy",
    ),
    "People": (
        "Ownership and approval", "Agent authority limits", "Constraints and deadlines",
    ),
    "Legacy": (
        "Existing debt and violations", "Migration and compatibility with current users",
    ),
}

# Verification techniques every plan must give a disposition for.
# After Cindy Sridharan, "Testing in Production, the safe way".
CATALOG = {
    "Pre-production": (
        "Unit tests", "Functional tests", "Component tests", "Fuzz tests", "Property based tests",
        "Formal verification", "Static analysis", "Mutation tests", "Coverage tests", "Benchmark tests",
        "Contract tests", "Lint tests", "Acceptance tests", "Regression tests", "Smoke tests",
        "Usability tests", "UI/UX tests", "Penetration tests", "Threat modeling", "Performance tests",
    ),
    "Deploy": (
        "Integration tests", "Tap compare", "Load tests", "Shadowing", "Config tests", "Soak tests",
    ),
    "Release": (
        "Canarying", "Monitoring", "Traffic shaping", "Feature flagging", "Exception tracking",
    ),
    "Post-release": (
        "Teeing", "Profiling", "Logs/events", "Chaos testing", "Monitoring", "A/B tests", "Tracing",
        "Dynamic exploration", "Real user monitoring", "Auditing", "Oncall experience",
    ),
}
REQUIRED_ADOPTED = (("Pre-production", "Static analysis"),)

HEADING_RE = re.compile(r"^## (D-(\d{4,})): (\S.*)$")
FIELD_RE = re.compile(r"^- ([A-Za-z][A-Za-z ]*): ?(.*)$")
ID_RE = re.compile(r"^D-\d{4,}$")
NAME_RE = re.compile(r"^[a-z][a-z0-9_-]*$")
ARCHIVED_LINE = f"Archived: {ARCHIVE}"
ARCHIVE_HEADER = f"""# Decision archive

The text of superseded and retired decisions, moved here from {LEDGER} by `scaffold.py archive`.
Each entry keeps its heading and its fields in the ledger. Nothing here applies any more, and nothing here is edited.
"""
DATE_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")


class Report:
    def __init__(self) -> None:
        self.errors: list[str] = []
        self.warnings: list[str] = []

    def error(self, message: str) -> None:
        self.errors.append(message)

    def warn(self, message: str) -> None:
        self.warnings.append(message)

    def emit(self) -> None:
        for message in self.warnings:
            print(f"warning: {message}", file=sys.stderr)
        for message in self.errors:
            print(f"error: {message}", file=sys.stderr)


def valid_date(value: object) -> bool:
    if not isinstance(value, str) or not DATE_RE.fullmatch(value):
        return False
    try:
        datetime.date.fromisoformat(value)
    except ValueError:
        return False
    return True


def read_text(root: Path, rel: str, report: Report) -> str | None:
    path = root / rel
    if not path.is_file():
        report.error(f"{rel}: file is missing")
        return None
    return path.read_text(encoding="utf-8")


# --------------------------------------------------------------------------- ledger


def parse_ledger(text: str, report: Report) -> dict[str, dict]:
    """Parse docs/decisions.md into {id: decision}. Structural problems go to the report."""
    decisions: dict[str, dict] = {}
    current: dict | None = None
    in_fields = False
    fence: str | None = None

    for number, line in enumerate(text.splitlines(), start=1):
        stripped = line.strip()
        if fence:
            if stripped.startswith(fence):
                fence = None
            continue
        if stripped.startswith("```") or stripped.startswith("~~~"):
            fence, in_fields = stripped[:3], False
            continue
        if line.startswith("## "):
            match = HEADING_RE.fullmatch(line.rstrip())
            if not match:
                report.error(f"{LEDGER}:{number}: '## ' headings are reserved for decisions, written '## D-0001: Title'")
                current, in_fields = None, False
                continue
            decision_id = match.group(1)
            current = {"id": decision_id, "number": int(match.group(2)), "title": match.group(3), "line": number, "fields": {}}
            in_fields = True
            if decision_id in decisions:
                report.error(f"{LEDGER}:{number}: duplicate decision {decision_id}")
            else:
                decisions[decision_id] = current
            continue
        if current is None or not in_fields or not stripped:
            continue
        match = FIELD_RE.fullmatch(line.rstrip())
        if not match:
            in_fields = False
            continue
        key = match.group(1).strip().lower()
        if key in current["fields"]:
            report.error(f"{LEDGER}:{number}: {current['id']} repeats field '{match.group(1)}'")
        current["fields"][key] = match.group(2).strip()
    return decisions


def parse_refs(decision: dict, key: str, report: Report) -> list[str]:
    value = decision["fields"].get(key, "none")
    if value.lower() == "none":
        return []
    refs = [part.strip() for part in value.split(",")]
    for ref in refs:
        if not ID_RE.fullmatch(ref):
            report.error(f"{LEDGER}: {decision['id']} field '{key}' has '{ref}'; use decision ids separated by commas, or 'none'")
    return [ref for ref in refs if ID_RE.fullmatch(ref)]


def find_cycle(graph: dict[str, list[str]]) -> list[str] | None:
    state: dict[str, int] = {}
    stack: list[str] = []

    def visit(node: str) -> list[str] | None:
        state[node] = 1
        stack.append(node)
        for nxt in graph.get(node, []):
            if state.get(nxt) == 1:
                return stack[stack.index(nxt):] + [nxt]
            if nxt in graph and nxt not in state:
                found = visit(nxt)
                if found:
                    return found
        stack.pop()
        state[node] = 2
        return None

    for node in graph:
        if node not in state:
            found = visit(node)
            if found:
                return found
    return None


def load_ledger(root: Path, report: Report) -> dict[str, dict]:
    """Parse and validate the ledger. Each decision gains 'status', 'depends', 'supersedes'."""
    text = read_text(root, LEDGER, report)
    if text is None:
        return {}
    decisions = parse_ledger(text, report)
    if not decisions:
        report.error(f"{LEDGER}: no decisions recorded")
        return {}

    for expected, decision in enumerate(decisions.values(), start=1):
        if decision["number"] != expected:
            report.error(
                f"{LEDGER}:{decision['line']}: found {decision['id']} where D-{expected:04d} belongs; "
                "ids are consecutive in file order and decisions are never deleted or reordered"
            )
            break

    for decision in decisions.values():
        did, fields = decision["id"], decision["fields"]
        for key in LEDGER_FIELDS:
            if not fields.get(key):
                report.error(f"{LEDGER}: {did} is missing field '{key}'")
        for key in sorted(fields.keys() - set(LEDGER_FIELDS)):
            report.error(f"{LEDGER}: {did} has unknown field '{key}'")
        for key, value in fields.items():
            if re.search(r"<[A-Za-z][^>]*>", value):
                report.error(f"{LEDGER}: {did} field '{key}' still contains a template placeholder")
        status = fields.get("status", "")
        if status and status not in STATUSES:
            report.error(f"{LEDGER}: {did} status '{status}' is not one of {', '.join(STATUSES)}")
        if fields.get("date") and not valid_date(fields["date"]):
            report.error(f"{LEDGER}: {did} date '{fields['date']}' is not a YYYY-MM-DD date")
        decider = fields.get("decided by", "")
        if decider and decider.split()[0].lower() not in DECIDERS:
            report.error(f"{LEDGER}: {did} 'decided by' must start with one of {', '.join(DECIDERS)}")
        decision["status"] = status
        decision["depends"] = parse_refs(decision, "depends on", report)
        decision["supersedes"] = parse_refs(decision, "supersedes", report)

    for decision in decisions.values():
        did = decision["id"]
        for key in ("depends", "supersedes"):
            for ref in decision[key]:
                if ref == did:
                    report.error(f"{LEDGER}: {did} references itself")
                elif ref not in decisions:
                    report.error(f"{LEDGER}: {did} references {ref}, which does not exist")
        decision["depends"] = [r for r in decision["depends"] if r in decisions and r != did]
        decision["supersedes"] = [r for r in decision["supersedes"] if r in decisions and r != did]

    cycle = find_cycle({d["id"]: d["depends"] for d in decisions.values()})
    if cycle:
        report.error(f"{LEDGER}: 'depends on' forms a cycle: {' -> '.join(cycle)}")

    superseded_by: dict[str, list[str]] = {}
    for decision in decisions.values():
        for ref in decision["supersedes"]:
            if decisions[ref]["number"] > decision["number"]:
                report.error(f"{LEDGER}: {decision['id']} cannot supersede the later decision {ref}")
            if decision["status"] != "proposed":
                superseded_by.setdefault(ref, []).append(decision["id"])
    for decision in decisions.values():
        did, status = decision["id"], decision["status"]
        replaced = superseded_by.get(did)
        if replaced and status != "superseded":
            report.error(f"{LEDGER}: {did} is superseded by {', '.join(replaced)} but its status is '{status}'; set it to superseded")
        if status == "superseded" and not replaced:
            report.error(f"{LEDGER}: {did} is marked superseded but no decided entry lists it under 'supersedes'")
        if status == "accepted":
            for ref in decision["depends"]:
                ref_status = decisions[ref]["status"]
                if ref_status in DEAD:
                    by = superseded_by.get(ref)
                    detail = f" by {', '.join(by)}" if by else ""
                    report.error(
                        f"{LEDGER}: {did} is accepted but depends on {ref}, which is {ref_status}{detail}; "
                        f"review {did}: re-point it, supersede it, or set it to needs-review"
                    )
                elif ref_status == "proposed":
                    report.error(f"{LEDGER}: {did} is accepted but depends on {ref}, which is only proposed")
        if status == "needs-review":
            report.warn(f"{LEDGER}: {did} needs review; do not build on it until it is resolved")
    check_archive(root, decisions, report)
    return decisions


def headings(text: str) -> list[tuple[int, str]]:
    """(line index, decision id) for each decision heading outside a code fence."""
    found, fence = [], None
    for index, line in enumerate(text.splitlines()):
        stripped = line.strip()
        if fence:
            fence = None if stripped.startswith(fence) else fence
        elif stripped.startswith(("```", "~~~")):
            fence = stripped[:3]
        else:
            match = HEADING_RE.fullmatch(line.rstrip())
            if match:
                found.append((index, match.group(1)))
    return found


def entry_text(lines: list[str], start: int, end: int) -> int:
    """The index at which the text of an entry starts: after its heading and its fields."""
    index = start + 1
    while index < end and (not lines[index].strip() or FIELD_RE.fullmatch(lines[index].rstrip())):
        index += 1
    return index


def check_archive(root: Path, decisions: dict[str, dict], report: Report) -> None:
    """Every entry that points to the archive is closed, and its text is there."""
    path = root / ARCHIVE
    archived = [did for _, did in headings(path.read_text(encoding="utf-8"))] if path.is_file() else []
    for did in sorted({d for d in archived if archived.count(d) > 1}):
        report.error(f"{ARCHIVE}: {did} is there twice")
    lines = (root / LEDGER).read_text(encoding="utf-8").splitlines()
    places = headings("\n".join(lines))
    pointing = set()
    for (start, did), (end, _) in zip(places, [*places[1:], (len(lines), "")]):
        if ARCHIVED_LINE in (line.strip() for line in lines[entry_text(lines, start, end):end]):
            pointing.add(did)
            if did not in archived:
                report.error(f"{LEDGER}: {did} points to {ARCHIVE}, which does not have it")
            if decisions.get(did, {}).get("status") not in DEAD:
                report.error(f"{LEDGER}: {did} is archived but its status is '{decisions.get(did, {}).get('status')}'; only a superseded or retired decision is archived")
    for did in sorted(set(archived) - pointing):
        report.error(f"{ARCHIVE}: {did} is there, but its entry in {LEDGER} has no line '{ARCHIVED_LINE}'")


def cite(decisions: dict[str, dict], ref: object, where: str, report: Report) -> None:
    """Validate that a contract entry rests on a live decision."""
    if not isinstance(ref, str) or ref not in decisions:
        report.error(f"{where} cites decision {ref!r}, which is not in {LEDGER}")
        return
    status = decisions[ref]["status"]
    if status == "needs-review":
        report.warn(f"{where} cites {ref}, which needs review")
    elif status != "accepted":
        report.error(f"{where} cites {ref}, which is {status}; the contract must rest on accepted decisions")


# ------------------------------------------------------------------------- contract


def clean_path(value: object) -> str | None:
    if not isinstance(value, str) or not value.strip() or "\\" in value:
        return None
    parts = value.strip("/").split("/")
    if value.startswith("/") or any(part in ("", ".", "..") for part in parts):
        return None
    return "/".join(parts)


def inside(path: str, directory: str) -> bool:
    return path == directory or path.startswith(directory + "/")


def list_files(root: Path, directory: str) -> list[str]:
    """Files under a directory, honoring .gitignore when the project is a git repository."""
    try:
        result = subprocess.run(
            ["git", "ls-files", "-z", "--cached", "--others", "--exclude-standard", "--", directory],
            cwd=root, capture_output=True, text=True, check=False,
        )
    except OSError:
        result = None
    if result is not None and result.returncode == 0:
        return sorted(p for p in result.stdout.split("\0") if p and (root / p).is_file())
    found = []
    for path in (root / directory).rglob("*"):
        rel = path.relative_to(root)
        if path.is_file() and not any(part.startswith(".") for part in rel.parts):
            found.append(rel.as_posix())
    return sorted(found)


def load_contract(root: Path, decisions: dict[str, dict], report: Report) -> dict | None:
    text = read_text(root, CONTRACT, report)
    if text is None:
        return None
    try:
        contract = json.loads(text)
    except json.JSONDecodeError as exc:
        report.error(f"{CONTRACT}: invalid JSON: {exc}")
        return None
    if not isinstance(contract, dict):
        report.error(f"{CONTRACT}: top level must be an object")
        return None

    known = {"schema", "default_dependency_policy", "source_roots", "ignore", "modules", "rules", "exceptions", "invariants", "risk", "suppressions"}
    for key in sorted(contract.keys() - known):
        report.error(f"{CONTRACT}: unknown key '{key}'")
    if contract.get("schema") != CONTRACT_SCHEMA:
        report.error(f"{CONTRACT}: schema must be '{CONTRACT_SCHEMA}'")
    if contract.get("default_dependency_policy") != "deny":
        report.error(f"{CONTRACT}: default_dependency_policy must be 'deny'")

    modules = contract.get("modules")
    if not isinstance(modules, dict) or not modules:
        report.error(f"{CONTRACT}: modules must be a nonempty object")
        return None

    module_paths: dict[str, list[str]] = {}
    graph: dict[str, list[str]] = {}
    for name, module in modules.items():
        where = f"{CONTRACT}: module '{name}'"
        if not NAME_RE.fullmatch(name):
            report.error(f"{where}: name must be lowercase letters, digits, '-' or '_'")
        if not isinstance(module, dict):
            report.error(f"{where} must be an object")
            continue
        for key in sorted(module.keys() - {"purpose", "paths", "public_entry", "may_depend_on", "decisions", "planned", "journeys"}):
            report.error(f"{where}: unknown key '{key}'")
        if not isinstance(module.get("purpose"), str) or not module["purpose"].strip():
            report.error(f"{where}: purpose must state the responsibility the module owns")
        if "journeys" in module and not (isinstance(module["journeys"], list) and all(isinstance(j, str) and JOURNEY_RE.fullmatch(j) for j in module["journeys"])):
            report.error(f"{where}: journeys must be a list of journey names from {FEATURES} (empty when no journey exercises the module)")
        planned = module.get("planned", False)
        if not isinstance(planned, bool):
            report.error(f"{where}: planned must be true or false")
            planned = False

        raw_paths = module.get("paths")
        paths = []
        if not isinstance(raw_paths, list) or not raw_paths:
            report.error(f"{where}: paths must be a nonempty list")
        else:
            for raw in raw_paths:
                path = clean_path(raw)
                if path is None:
                    report.error(f"{where}: path {raw!r} must be relative to the repository root")
                elif not planned and not (root / path).is_dir():
                    report.error(f"{where}: path '{path}' is not a directory (set \"planned\": true for a module with no code yet)")
                else:
                    paths.append(path)
        module_paths[name] = paths

        entry = module.get("public_entry")
        if entry is not None:
            entry_path = clean_path(entry)
            if entry_path is None or not any(inside(entry_path, p) for p in paths):
                report.error(f"{where}: public_entry must be a path inside the module")
            elif not planned and not (root / entry_path).exists():
                report.error(f"{where}: public_entry '{entry_path}' does not exist")

        deps = module.get("may_depend_on")
        if not isinstance(deps, list):
            report.error(f"{where}: may_depend_on must be a list (empty when the module depends on nothing)")
            deps = []
        for dep in deps:
            if dep == name:
                report.error(f"{where}: may_depend_on lists the module itself")
            elif dep not in modules:
                report.error(f"{where}: may_depend_on names unknown module {dep!r}")
        graph[name] = [dep for dep in deps if dep in modules and dep != name]

        cited = module.get("decisions")
        if not isinstance(cited, list) or not cited:
            report.error(f"{where}: decisions must list the ledger entries that established it")
        else:
            for ref in cited:
                cite(decisions, ref, where, report)

    owners = [(path, name) for name, paths in module_paths.items() for path in paths]
    for index, (path, name) in enumerate(owners):
        for other_path, other in owners[index + 1:]:
            if inside(path, other_path) or inside(other_path, path):
                report.error(f"{CONTRACT}: paths '{path}' ({name}) and '{other_path}' ({other}) overlap")

    cycle = find_cycle(graph)
    if cycle:
        report.error(f"{CONTRACT}: module dependencies form a cycle: {' -> '.join(cycle)}")

    seen_rules: set[str] = set()
    rules = contract.get("rules", [])
    if not isinstance(rules, list):
        report.error(f"{CONTRACT}: rules must be a list")
        rules = []
    for index, rule in enumerate(rules):
        where = f"{CONTRACT}: rules[{index}]"
        if not isinstance(rule, dict):
            report.error(f"{where} must be an object")
            continue
        rule_id = rule.get("id")
        if not isinstance(rule_id, str) or not rule_id.strip():
            report.error(f"{where}: id is required")
        elif rule_id in seen_rules:
            report.error(f"{where}: duplicate id '{rule_id}'")
        else:
            seen_rules.add(rule_id)
        source, target = rule.get("from"), rule.get("to")
        for label, value in (("from", source), ("to", target)):
            if value not in modules:
                report.error(f"{where}: '{label}' names unknown module {value!r}")
        if source in graph and target in graph[source]:
            report.error(f"{where}: explains why {source} -> {target} is forbidden, but may_depend_on allows that edge")
        for key in ("why", "instead"):
            if not isinstance(rule.get(key), str) or not rule[key].strip():
                report.error(f"{where}: '{key}' is required so the failure teaches the permitted route")
        cite(decisions, rule.get("decision"), where, report)

    exceptions = contract.get("exceptions", [])
    if not isinstance(exceptions, list):
        report.error(f"{CONTRACT}: exceptions must be a list")
        exceptions = []
    today = datetime.date.today().isoformat()
    for index, item in enumerate(exceptions):
        where = f"{CONTRACT}: exceptions[{index}]"
        if not isinstance(item, dict):
            report.error(f"{where} must be an object")
            continue
        file_path = clean_path(item.get("file"))
        if file_path is None or not (root / file_path).is_file():
            report.error(f"{where}: file {item.get('file')!r} does not exist; remove exceptions that no longer apply")
        if item.get("to") not in modules:
            report.error(f"{where}: 'to' names unknown module {item.get('to')!r}")
        if not isinstance(item.get("owner"), str) or not item["owner"].strip():
            report.error(f"{where}: owner is required")
        if not valid_date(item.get("review_by")):
            report.error(f"{where}: review_by must be a YYYY-MM-DD date")
        elif item["review_by"] < today:
            report.warn(f"{where}: review date {item['review_by']} has passed")
        cite(decisions, item.get("decision"), where, report)

    invariants = contract.get("invariants", [])
    if not isinstance(invariants, list):
        report.error(f"{CONTRACT}: invariants must be a list")
        invariants = []
    for index, item in enumerate(invariants):
        where = f"{CONTRACT}: invariants[{index}]"
        if not isinstance(item, dict):
            report.error(f"{where} must be an object")
            continue
        for key in sorted(item.keys() - {"id", "forbids", "allowed_in", "why", "instead", "decision", "fixture"}):
            report.error(f"{where}: unknown key '{key}'")
        item_id = item.get("id")
        if not isinstance(item_id, str) or not item_id.strip():
            report.error(f"{where}: id is required")
        elif item_id in seen_rules:
            report.error(f"{where}: duplicate id '{item_id}'")
        else:
            seen_rules.add(item_id)
        for key, hint in (("forbids", "must describe the code shape that is not allowed"), ("why", "is required so the failure explains itself"),
                          ("instead", "is required so the failure names the root-cause fix")):
            if not isinstance(item.get(key), str) or not item[key].strip():
                report.error(f"{where}: '{key}' {hint}")
        allowed = item.get("allowed_in", [])
        if not isinstance(allowed, list) or not all(isinstance(p, str) and p.strip() for p in allowed):
            report.error(f"{where}: allowed_in must be a list of path patterns, empty when the shape is allowed nowhere")
        fixture = clean_path(item.get("fixture"))
        if fixture is None or not (root / fixture).exists():
            report.error(f"{where}: fixture {item.get('fixture')!r} does not exist; every invariant ships with an invalid example its check must reject")
        cite(decisions, item.get("decision"), where, report)

    risk = contract.get("risk", [])
    if not isinstance(risk, list):
        report.error(f"{CONTRACT}: risk must be a list")
        risk = []
    seen_risk: set[str] = set()
    for index, item in enumerate(risk):
        where = f"{CONTRACT}: risk[{index}]"
        if not isinstance(item, dict):
            report.error(f"{where} must be an object")
            continue
        for key in sorted(item.keys() - {"id", "capability", "paths", "why", "decision"}):
            report.error(f"{where}: unknown key '{key}'")
        item_id = item.get("id")
        if not isinstance(item_id, str) or not item_id.strip():
            report.error(f"{where}: id is required")
        elif item_id in seen_risk:
            report.error(f"{where}: duplicate id '{item_id}'")
        else:
            seen_risk.add(item_id)
        for key in ("capability", "why"):
            if not isinstance(item.get(key), str) or not item[key].strip():
                report.error(f"{where}: '{key}' is required")
        paths = item.get("paths")
        if not isinstance(paths, list) or not paths or not all(isinstance(p, str) and p.strip() and not p.startswith("/") for p in paths):
            report.error(f"{where}: paths must be a nonempty list of patterns relative to the repository root")
        cite(decisions, item.get("decision"), where, report)

    suppressions = contract.get("suppressions", [])
    if not isinstance(suppressions, list) or not all(isinstance(p, str) and p.strip() for p in suppressions):
        report.error(f"{CONTRACT}: suppressions must be a list of regular expressions")
        suppressions = []
    for pattern in suppressions:
        try:
            re.compile(pattern)
        except re.error as exc:
            report.error(f"{CONTRACT}: suppressions pattern {pattern!r} is not a valid regular expression: {exc}")

    roots = contract.get("source_roots")
    if not isinstance(roots, list) or not roots:
        report.error(f"{CONTRACT}: source_roots must be a nonempty list")
        roots = []
    ignore = contract.get("ignore", [])
    if not isinstance(ignore, list) or not all(isinstance(p, str) for p in ignore):
        report.error(f"{CONTRACT}: ignore must be a list of path patterns")
        ignore = []
    all_paths = [path for paths in module_paths.values() for path in paths]
    for raw in roots:
        source_root = clean_path(raw)
        if source_root is None or not (root / source_root).is_dir():
            report.error(f"{CONTRACT}: source root {raw!r} is not a directory in the repository")
            continue
        unclassified = [
            path for path in list_files(root, source_root)
            if not any(inside(path, m) for m in all_paths) and not any(fnmatch.fnmatch(path, p) for p in ignore)
        ]
        for path in unclassified[:20]:
            report.error(f"{CONTRACT}: '{path}' belongs to no module; assign it to a module or list it under ignore")
        if len(unclassified) > 20:
            report.error(f"{CONTRACT}: {len(unclassified) - 20} more unclassified files under '{source_root}'")
    return contract


# ----------------------------------------------------------------------------- plan


def load_table(root: Path, rel: str, catalog: dict, statuses: tuple, hint: str, report: Report) -> dict | None:
    """Read a four-column disposition table and require exactly one row per catalog entry."""
    text = read_text(root, rel, report)
    if text is None:
        return None
    expected = {(group.lower(), name.lower()): (group, name) for group, names in catalog.items() for name in names}
    seen: dict[tuple[str, str], tuple[str, str]] = {}
    other_table = in_table = False
    for number, line in enumerate(text.splitlines(), start=1):
        if not line.startswith("|"):
            other_table = in_table = False
            continue
        cells = [cell.strip() for cell in re.split(r"(?<!\\)\|", line.strip().strip("|"))]
        if not in_table:
            # A table with another shape, such as the two-column risk table, is not the disposition table.
            in_table, other_table = True, len(cells) != 4
        if other_table:
            continue
        where = f"{rel}:{number}"
        if all(re.fullmatch(r":?-+:?", cell) for cell in cells):
            continue
        if len(cells) != 4:
            report.error(f"{where}: expected 4 cells: group, item, status, evidence")
            continue
        group, name, status, evidence = cells
        if status.lower() == "status":
            continue
        key = (group.lower(), name.lower())
        if key not in expected:
            report.error(f"{where}: '{group} / {name}' is not in the catalog")
            continue
        if key in seen:
            report.error(f"{where}: '{group} / {name}' is listed twice")
            continue
        seen[key] = (status, evidence)
        if status not in statuses:
            report.error(f"{where}: status '{status}' is not one of {', '.join(statuses)}")
        if not evidence or re.search(r"<[A-Za-z][^>]*>", evidence):
            report.error(f"{where}: {hint}")
    for key, (group, name) in expected.items():
        if key not in seen:
            report.error(f"{rel}: no disposition for '{group} / {name}'")
    return seen


def load_plan(root: Path, report: Report) -> None:
    seen = load_table(
        root, PLAN, CATALOG, PLAN_STATUSES,
        "state the command or mechanism (adopted), the trigger (planned), or the reason (not-applicable)", report,
    )
    for phase, name in REQUIRED_ADOPTED:
        status = (seen or {}).get((phase.lower(), name.lower()), (None, ""))[0]
        if status is not None and status != "adopted":
            report.error(f"{PLAN}: '{phase} / {name}' must be adopted; the boundary checker is part of every scaffold")


def load_discovery(root: Path, decisions: dict[str, dict], report: Report) -> int:
    """Validate the discovery coverage table. Returns the number of deferred topics."""
    seen = load_table(
        root, DISCOVERY, TOPICS, DISCOVERY_STATUSES,
        "cite the decision ids (decided), the owner and trigger (deferred), or the reason (not-applicable)", report,
    )
    deferred = 0
    for (group, name), (status, evidence) in (seen or {}).items():
        label = next(f"{g} / {n}" for g, names in TOPICS.items() for n in names if (g.lower(), n.lower()) == (group, name))
        if status == "deferred":
            deferred += 1
        if status != "decided":
            continue
        refs = re.findall(r"D-\d{4,}", evidence)
        if not refs:
            report.error(f"{DISCOVERY}: '{label}' is decided but cites no decision id")
        for ref in refs:
            if ref not in decisions:
                report.error(f"{DISCOVERY}: '{label}' cites {ref}, which is not in {LEDGER}")
            elif decisions[ref]["status"] in DEAD:
                report.error(f"{DISCOVERY}: '{label}' cites {ref}, which is {decisions[ref]['status']}; cite the live decision")
    return deferred


def load_features(root: Path, report: Report, required: bool) -> dict[str, str]:
    """Validate the feature map and return each journey with its feature status. The map is required once the project has a product driver."""
    path = root / FEATURES
    if not path.is_file():
        if required:
            report.error(f"{FEATURES}: file is missing; a project with a product driver maps each feature to the journey that exercises it")
        return {}
    features: set[str] = set()
    journeys: dict[str, str] = {}
    for number, line in enumerate(path.read_text(encoding="utf-8").splitlines(), start=1):
        if not line.startswith("|"):
            continue
        cells = [cell.strip() for cell in re.split(r"(?<!\\)\|", line.strip().strip("|"))]
        where = f"{FEATURES}:{number}"
        if all(re.fullmatch(r":?-+:?", cell) for cell in cells) or cells[0].lower() == "feature":
            continue
        if len(cells) != 4:
            report.error(f"{where}: expected 4 cells: feature, journey, status, what the user can do")
            continue
        feature, journey, status, purpose = cells[0].strip("`"), cells[1].strip("`"), cells[2].strip("`"), cells[3]
        if not feature or feature.lower() in features:
            report.error(f"{where}: feature '{feature}' is empty or listed twice")
        features.add(feature.lower())
        if status not in FEATURE_STATUSES:
            report.error(f"{where}: status '{status}' must be one of {', '.join(FEATURE_STATUSES)}")
        if not JOURNEY_RE.fullmatch(journey):
            report.error(f"{where}: journey '{journey}' must be a name the driver accepts: lowercase letters, digits, dot, dash, underscore")
        elif journey == SMOKE:
            report.error(f"{where}: journey '{SMOKE}' is reserved for the driver's start-up check; name the journey after the feature")
        elif journey in journeys:
            report.error(f"{where}: journey '{journey}' is listed twice; one journey per feature")
        else:
            journeys[journey] = status
        if not purpose or re.search(r"<[A-Za-z][^>]*>", purpose):
            report.error(f"{where}: say what the user can do with '{feature}', from their point of view")
    if not features:
        report.error(f"{FEATURES}: no features listed")
    return journeys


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


# --------------------------------------------------------------------------- agents


def load_agents(root: Path, report: Report, verify_command: str | None = None) -> None:
    text = read_text(root, AGENTS, report)
    if text is None:
        return
    if text.count(BLOCK_BEGIN) != 1 or text.count(BLOCK_END) != 1 or text.index(BLOCK_BEGIN) > text.index(BLOCK_END):
        report.error(f"{AGENTS}: expected exactly one block between '{BLOCK_BEGIN}' and '{BLOCK_END}'")
        return
    block = text[text.index(BLOCK_BEGIN):text.index(BLOCK_END)]
    for needle in (LEDGER, DISCOVERY, CONTRACT, ARCHITECTURE_DOC, PLAN, TOOL):
        if needle not in block:
            report.error(f"{AGENTS}: the scaffold block does not mention {needle}")
    if re.search(r"<[a-z][a-z0-9 _-]*>", block):
        report.error(f"{AGENTS}: the scaffold block still contains template placeholders")
    length = sum(1 for line in block.splitlines()[1:] if line.strip())
    if length > BLOCK_MAX_LINES:
        report.error(f"{AGENTS}: the scaffold block has {length} nonblank lines; the limit is {BLOCK_MAX_LINES}. "
                     "Keep the commands, the stop conditions, and the pointers, and move the rest to the documents it points to")
    if verify_command and verify_command not in block:
        report.error(f"{AGENTS}: the scaffold block does not state the verify command '{verify_command}'")


def static_checks(root: Path, report: Report, verify_command: str | None = None, driver: bool | None = None) -> dict | None:
    decisions = load_ledger(root, report)
    contract = load_contract(root, decisions, report)
    if not (root / ARCHITECTURE_DOC).is_file():
        report.error(f"{ARCHITECTURE_DOC}: file is missing")
    load_discovery(root, decisions, report)
    load_plan(root, report)
    if driver is None:
        driver = bool(marker_commands(root).get("driver"))
    check_module_journeys(contract, load_features(root, report, required=driver), report)
    load_agents(root, report, verify_command)
    return contract


def check_module_journeys(contract: dict | None, journeys: dict[str, str], report: Report) -> None:
    """The mapping decides which journeys a round runs, so a name that does not exist or a journey nobody lists is an error."""
    modules = (contract or {}).get("modules")
    listing = {n: m["journeys"] for n, m in (modules.items() if isinstance(modules, dict) else []) if isinstance(m, dict) and isinstance(m.get("journeys"), list)}
    if not listing:
        return
    listed = {str(journey) for names in listing.values() for journey in names}
    for name, names in listing.items():
        for journey in names:
            if journey != SMOKE and journey not in journeys:
                report.error(f"{CONTRACT}: module '{name}' lists journey '{journey}', which is not in {FEATURES}")
    for journey, status in journeys.items():
        if status == "built" and journey not in listed:
            report.error(f"{CONTRACT}: no module lists the built journey '{journey}' under 'journeys', so no change would run it before the last check")


def marker_commands(root: Path) -> dict:
    try:
        commands = json.loads((root / MARKER).read_text(encoding="utf-8")).get("commands")
    except (OSError, json.JSONDecodeError, AttributeError):
        return {}
    return commands if isinstance(commands, dict) else {}


def tool_hash(root: Path) -> str | None:
    path = root / TOOL
    return hashlib.sha256(path.read_bytes()).hexdigest() if path.is_file() else None


# ------------------------------------------------------------------------- commands


def cmd_install(root: Path, _args: argparse.Namespace) -> int:
    source, target = Path(__file__).resolve(), root / TOOL
    if source != target.resolve():
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(source, target)
    print(f"installed {TOOL} (version {VERSION})")
    return 0


def cmd_next_id(root: Path, _args: argparse.Namespace) -> int:
    path = root / LEDGER
    decisions = parse_ledger(path.read_text(encoding="utf-8"), Report()) if path.is_file() else {}
    print(f"D-{max((d['number'] for d in decisions.values()), default=0) + 1:04d}")
    return 0


def cmd_impact(root: Path, args: argparse.Namespace) -> int:
    report = Report()
    text = read_text(root, LEDGER, report)
    decisions = parse_ledger(text, report) if text is not None else {}
    if args.decision not in decisions:
        report.error(f"{LEDGER}: {args.decision} does not exist")
        report.emit()
        return 1
    scratch = Report()
    dependents: dict[str, list[str]] = {}
    for decision in decisions.values():
        decision["status"] = decision["fields"].get("status", "?")
        for ref in parse_refs(decision, "depends on", scratch):
            dependents.setdefault(ref, []).append(decision["id"])

    depth = {args.decision: 0}
    queue = [args.decision]
    while queue:
        current = queue.pop(0)
        for dependent in dependents.get(current, []):
            if dependent not in depth:
                depth[dependent] = depth[current] + 1
                queue.append(dependent)

    target = decisions[args.decision]
    print(f"{target['id']} ({target['status']}): {target['title']}")
    affected = [d for d in depth if d != args.decision]
    print("decisions that rest on it:" if affected else "decisions that rest on it: none")
    for did in affected:
        decision = decisions[did]
        note = "" if decision["status"] not in DEAD else " - already closed, no review needed"
        print(f"  depth {depth[did]}: {did} ({decision['status']}): {decision['title']}{note}")

    citations = []
    contract_path = root / CONTRACT
    if contract_path.is_file():
        try:
            contract = json.loads(contract_path.read_text(encoding="utf-8"))
        except json.JSONDecodeError:
            contract = {}
        modules = contract.get("modules", {}) if isinstance(contract, dict) else {}
        for name, module in (modules.items() if isinstance(modules, dict) else []):
            for ref in module.get("decisions", []) if isinstance(module, dict) else []:
                if ref in depth:
                    citations.append(f"module '{name}' cites {ref}")
        for key in ("rules", "exceptions"):
            for index, item in enumerate(contract.get(key, []) if isinstance(contract, dict) else []):
                if isinstance(item, dict) and item.get("decision") in depth:
                    label = item.get("id") or item.get("file") or index
                    citations.append(f"{key} entry '{label}' cites {item['decision']}")
    print(f"{CONTRACT} entries that rest on them:" if citations else f"{CONTRACT} entries that rest on them: none")
    for line in citations:
        print(f"  {line}")
    return 0


def cmd_archive(root: Path, _args: argparse.Namespace) -> int:
    """Move the text of closed decisions to the archive. Headings and fields stay, so ids, references, and the cascade still work."""
    report = Report()
    decisions = load_ledger(root, report)
    if report.errors:
        report.emit()
        print("not archived: fix the errors above", file=sys.stderr)
        return 1
    path, archive = root / LEDGER, root / ARCHIVE
    lines = path.read_text(encoding="utf-8").splitlines()
    places = headings("\n".join(lines))
    kept, moved, position = [], [], 0
    for (start, did), (end, _) in zip(places, [*places[1:], (len(lines), "")]):
        first = entry_text(lines, start, end)
        text = "\n".join(lines[first:end]).strip("\n")
        if decisions[did]["status"] not in DEAD or not text.strip() or text.strip() == ARCHIVED_LINE:
            continue
        kept += [*lines[position:first], ARCHIVED_LINE, ""]
        moved.append((did, f"## {did}: {decisions[did]['title']}\n\n{text}\n"))
        position = end
    if not moved:
        print("nothing to archive")
        return 0
    before = archive.read_text(encoding="utf-8") if archive.is_file() else ARCHIVE_HEADER
    archive.write_text("\n".join([before.rstrip("\n") + "\n", *(text for _, text in moved)]), encoding="utf-8")
    path.write_text("\n".join([*kept, *lines[position:]]).rstrip("\n") + "\n", encoding="utf-8")
    print(f"archived {len(moved)} decision(s) in {ARCHIVE}: {', '.join(did for did, _ in moved)}")
    return 0


def cmd_check(root: Path, args: argparse.Namespace) -> int:
    report = Report()
    if args.ledger_only:
        load_ledger(root, report)
    else:
        static_checks(root, report)
    report.emit()
    if report.errors:
        return 1
    print("ok: ledger valid" if args.ledger_only else "ok: ledger, discovery, contract, verification plan, feature map, and AGENTS.md valid")
    return 0


def cmd_mark(root: Path, args: argparse.Namespace) -> int:
    commands = {
        "boundaries": args.boundaries,
        "boundaries_self_test": args.boundaries_self_test,
        **({"invariants": args.invariants} if args.invariants is not None else {}),
        "verify": args.verify,
        **({"verify_quick": args.verify_quick} if args.verify_quick is not None else {}),
    }
    driver = (args.driver or "").strip()
    no_driver = (args.no_driver or "").strip()
    cmd_install(root, args)
    report = Report()
    for name, command in commands.items():
        if not command.strip():
            report.error(f"the {name} command is empty")
    if args.driver is not None and not driver:
        report.error("the driver command is empty")
    if args.no_driver is not None and len(no_driver) < 20:
        report.error("--no-driver needs the reason this product cannot be driven end to end, in a sentence")
    if args.verify_budget is not None and args.verify_budget < 1:
        report.error("--verify-budget must be a positive number of seconds")
    if args.driver_parallel is not None and (args.driver_parallel < 1 or not driver):
        report.error("--driver-parallel must be a positive number, and it needs --driver")
    contract = static_checks(root, report, args.verify, driver=bool(driver))
    if args.verify_quick is not None and driver and contract:
        silent = [n for n, m in contract["modules"].items() if isinstance(m, dict) and not isinstance(m.get("journeys"), list)]
        if silent:
            report.error(f"{CONTRACT}: --verify-quick needs the list 'journeys' in every module, so a round knows what to run; missing in {', '.join(silent)}")
    if contract and contract.get("invariants") and args.invariants is None:
        report.error(f"{CONTRACT} declares invariants; pass --invariants with the command that checks them and proves it rejects each fixture")
    needs_review = [w for w in report.warnings if "needs review" in w]
    if needs_review:
        report.error("decisions that need review must be resolved before the project is marked scaffolded")
    if args.mode == "greenfield" and contract and contract.get("exceptions"):
        report.error(f"{CONTRACT}: a greenfield project starts with no boundary exceptions")
    if args.mode == "greenfield":
        for journey, status in load_features(root, Report(), required=False).items():
            if status == "built":
                report.error(f"{FEATURES}: the feature with journey '{journey}' is built; a greenfield scaffold builds no features, "
                             "so mark it planned and build it later through a plan")
    report.emit()
    if report.errors:
        print("not marked: fix the errors above", file=sys.stderr)
        return 1

    marker = root / MARKER
    if marker.exists():
        marker.unlink()  # A failed re-run must not leave a stale claim of completion.
    for name, command in commands.items():
        print(f"running {name}: {command}", flush=True)
        started = time.monotonic()
        if subprocess.run(command, shell=True, cwd=root, check=False).returncode != 0:
            print(f"error: the {name} command failed; not marked", file=sys.stderr)
            return 1
        seconds, budget = time.monotonic() - started, args.verify_budget or VERIFY_BUDGET
        if name == "verify" and seconds > budget:
            print(f"warning: the verify command took {seconds:.0f} s, above its budget of {budget} s; make it faster before the first slice", file=sys.stderr)
    if driver:
        print(f"running driver: {driver} --list", flush=True)
        listing = subprocess.run(f"{driver} --list", shell=True, cwd=root, capture_output=True, text=True, check=False)
        known = {line.strip() for line in listing.stdout.splitlines() if line.strip()}
        journeys = load_features(root, Report(), required=True)
        expected = [SMOKE, *(j for j, status in journeys.items() if status == "built")]
        missing = [j for j in expected if j not in known]
        early = sorted(j for j, status in journeys.items() if status == "planned" and j in known)
        if listing.returncode != 0 or missing or early:
            detail = (f"exit {listing.returncode}" if listing.returncode != 0
                      else f"it does not list {', '.join(missing)}" if missing
                      else f"it lists {', '.join(early)}, which {FEATURES} marks planned")
            print(f"error: '{driver} --list' must print '{SMOKE}' and every built journey in {FEATURES}, one per line, "
                  f"and no planned journey ({detail}); not marked", file=sys.stderr)
            return 1
        parallel = args.driver_parallel or 1

        def smoke_run(number: int) -> tuple[subprocess.CompletedProcess, dict | None]:
            with tempfile.TemporaryDirectory(prefix=f"orchestrate-smoke-{number}-") as out:
                run = subprocess.run(f"{driver} {SMOKE} --out {shlex.quote(out)}", shell=True, cwd=root, capture_output=True, text=True, check=False)
            return run, driver_result(run.stdout)

        print(f"running driver: {driver} {SMOKE} --out <temporary directory>{f', {parallel} at the same time' if parallel > 1 else ''}", flush=True)
        with concurrent.futures.ThreadPoolExecutor(max_workers=parallel) as pool:
            runs = list(pool.map(smoke_run, range(parallel)))
        for smoke, result in runs:
            if smoke.returncode != 0 or not result or result.get("journey") != SMOKE or result.get("status") != "passed":
                sys.stdout.write(smoke.stdout)
                sys.stderr.write(smoke.stderr)
                print(f"error: '{driver} {SMOKE}' must start the product, exit 0, and print a JSON object with "
                      f"\"journey\": \"{SMOKE}\" and \"status\": \"passed\""
                      + (f", also with {parallel} runs at the same time" if parallel > 1 else "") + "; not marked", file=sys.stderr)
                return 1
        commands["driver"] = driver

    data = {
        "schema": MARKER_SCHEMA,
        "skill_version": VERSION,
        "mode": args.mode,
        "completed_on": datetime.date.today().isoformat(),
        "paths": {
            "ledger": LEDGER,
            "discovery": DISCOVERY,
            "architecture": CONTRACT,
            "architecture_doc": ARCHITECTURE_DOC,
            "verification_plan": PLAN,
            "agents": AGENTS,
            "tool": TOOL,
            **({"features": FEATURES} if (root / FEATURES).is_file() else {}),
        },
        "commands": commands,
        **({} if driver else {"no_driver_reason": no_driver}),
        "verify_budget_seconds": args.verify_budget or VERIFY_BUDGET,
        **({"driver_parallel": args.driver_parallel} if args.driver_parallel else {}),
        "tool_sha256": tool_hash(root),
    }
    marker.write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")
    print(f"marked: wrote {MARKER}")
    return 0


def cmd_status(root: Path, _args: argparse.Namespace) -> int:
    report = Report()
    marker = root / MARKER
    data: dict = {}
    if not marker.is_file():
        report.error(f"{MARKER}: file is missing; the scaffold skill has not completed in this project")
    else:
        try:
            data = json.loads(marker.read_text(encoding="utf-8"))
        except json.JSONDecodeError as exc:
            report.error(f"{MARKER}: invalid JSON: {exc}")
        if not isinstance(data, dict):
            data = {}
        if data and data.get("schema") != MARKER_SCHEMA:
            report.error(f"{MARKER}: schema must be '{MARKER_SCHEMA}'")
        if data and data.get("mode") not in MODES:
            report.error(f"{MARKER}: mode must be one of {', '.join(MODES)}")
        commands = data.get("commands") if isinstance(data.get("commands"), dict) else {}
        for name in ("verify", "boundaries", "boundaries_self_test"):
            if data and (not isinstance(commands.get(name), str) or not commands[name].strip()):
                report.error(f"{MARKER}: commands.{name} is missing")
        for name in ("invariants", "driver", "verify_quick"):
            if name in commands and (not isinstance(commands[name], str) or not commands[name].strip()):
                report.error(f"{MARKER}: commands.{name} is empty")
        for name in ("verify_budget_seconds", "driver_parallel"):
            if name in data and (type(data[name]) is not int or data[name] < 1):
                report.error(f"{MARKER}: {name} must be a positive number")
        recorded = data.get("tool_sha256")
        if recorded and recorded != tool_hash(root):
            report.error(f"{TOOL}: differs from the copy the marker was written with; restore it, or rerun the scaffold skill's install and mark steps")
        verify = commands.get("verify") if isinstance(commands.get("verify"), str) else None
        static_checks(root, report, verify, driver=bool(commands.get("driver")))
    report.emit()
    if report.errors:
        print("scaffolded: no")
        return 1
    print(f"scaffolded: yes ({data['mode']}, skill {data.get('skill_version')}, completed {data.get('completed_on')})")
    print(f"verify: {data['commands']['verify']}")
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--version", action="version", version=VERSION)
    common = argparse.ArgumentParser(add_help=False)
    common.add_argument("--root", default=".", help="project root (default: current directory)")
    sub = parser.add_subparsers(dest="command", required=True)

    sub.add_parser("install", parents=[common], help=f"copy this tool to {TOOL}").set_defaults(run=cmd_install)
    sub.add_parser("next-id", parents=[common], help="print the next free decision id").set_defaults(run=cmd_next_id)
    impact = sub.add_parser("impact", parents=[common], help="list everything that rests on a decision")
    impact.add_argument("decision", help="decision id, for example D-0004")
    impact.set_defaults(run=cmd_impact)
    sub.add_parser("archive", parents=[common], help="move the text of superseded and retired decisions to the archive").set_defaults(run=cmd_archive)
    check = sub.add_parser("check", parents=[common], help="validate ledger, discovery, contract, plan, feature map, and AGENTS.md")
    check.add_argument("--ledger-only", action="store_true", help="validate only the decision ledger")
    check.set_defaults(run=cmd_check)
    mark = sub.add_parser("mark", parents=[common], help="run the gates, then write the scaffold marker")
    mark.add_argument("--mode", required=True, choices=MODES)
    mark.add_argument("--verify", required=True, help="the single command that runs every blocking check")
    mark.add_argument("--boundaries", required=True, help="the boundary checker command")
    mark.add_argument("--boundaries-self-test", required=True, help="command proving the checker rejects a planted violation")
    mark.add_argument("--invariants", help="command that checks the contract's invariants and proves each fixture is rejected")
    product = mark.add_mutually_exclusive_group(required=True)
    product.add_argument("--driver", help="command that runs a named journey against the built product; '<command> --list' prints the journeys, and '<command> smoke' must pass")
    product.add_argument("--no-driver", help="why this product cannot be driven end to end")
    mark.add_argument("--driver-parallel", type=int, metavar="N", help="how many journeys may run at the same time; proved with N smoke runs at once")
    mark.add_argument("--verify-quick", help="every check of the verify command except the journeys, for the rounds before the last check")
    mark.add_argument("--verify-budget", type=int, metavar="SECONDS", help=f"the longest the verify command may take (default: {VERIFY_BUDGET})")
    mark.set_defaults(run=cmd_mark)
    sub.add_parser("status", parents=[common], help="exit 0 only if the project is scaffolded").set_defaults(run=cmd_status)

    args = parser.parse_args()
    root = Path(args.root).resolve()
    if not root.is_dir():
        parser.error(f"--root {args.root!r} is not a directory")
    return args.run(root, args)


if __name__ == "__main__":
    sys.exit(main())
