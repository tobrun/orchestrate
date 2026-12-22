#!/usr/bin/env python3
"""Deterministic half of the orchestrate publish skill.

Refuses to publish unverified code, binds evidence to the exact candidate, uploads it,
and opens or updates the pull request with a description assembled from checked parts.
Standard library only. Uses git and the GitHub CLI (gh).

Usage:
  publish.py start [--allow-incomplete]     check preconditions and open a publish run
  publish.py evidence --kind KIND --file FILE --claim TEXT --method TEXT --boundary TEXT
                      [--conditions TEXT] [--before FILE] [--preview FILE] [--journey NAME]
                                            record one piece of evidence
  publish.py open --title TITLE [--base BRANCH] [--draft] [--no-visual REASON] [--no-journey REASON] [--dry-run]
                                            push, upload evidence, open or update the pull request

Every command accepts --root (default: current directory).
Exit codes: 0 success, 2 usage error, 3 blocked.
"""

from __future__ import annotations

import argparse
import datetime
import hashlib
import json
import re
import shutil
import subprocess
import sys
from pathlib import Path

VERSION = "0.5.0"

RUN_DIR = ".orchestrate/publish"
VERIFY_REPORT = ".orchestrate/verify/report.json"
VERIFY_TASK = ".orchestrate/verify/task.md"
SCAFFOLD_TOOL = ".orchestrate/scaffold.py"
MARKER = ".orchestrate/scaffold.json"
HISTORY_DIR = ".orchestrate/history"
HISTORY_SCHEMA = "orchestrate-history/v1"
RUN_SCHEMA = "orchestrate-publish-run/v1"
RESULT_SCHEMA = "orchestrate-publish-result/v1"
REPORT_SCHEMA = "orchestrate-verify-report/v1"
EVIDENCE_BRANCH_PREFIX = "orchestrate-evidence/"

BLOCKED = 3
KINDS = {
    "screenshot": (".png", ".jpg", ".jpeg", ".gif", ".webp"),
    "video": (".mp4", ".mov", ".webm"),
    "transcript": (".txt", ".log", ".md", ".json"),
}
VISUAL_KINDS = ("screenshot", "video")
IMAGE_LIMIT = 10 * 1024 * 1024
VIDEO_LIMIT = 100 * 1024 * 1024
BODY_LIMIT = 65536
TRANSCRIPT_LINES = 60
MARKERS = ("<!-- orchestrate:evidence -->", "<!-- orchestrate:verification -->", "<!-- orchestrate:snapshot -->")
REQUIRED_HEADINGS = ("## Intent", "## What changed", "## Risk and limits")
SECRET_RE = re.compile(
    r"gh[pousr]_[A-Za-z0-9]{30,}|github_pat_[A-Za-z0-9_]{30,}|AKIA[0-9A-Z]{16}|-----BEGIN [A-Z ]*PRIVATE KEY-----"
    r"|xox[baprs]-[A-Za-z0-9-]{10,}|sk-[A-Za-z0-9_-]{30,}|eyJ[A-Za-z0-9_-]{15,}\.eyJ[A-Za-z0-9_-]{15,}\."
)


class Blocked(Exception):
    """A precondition failed. Nothing further is pushed or published."""


def run(root: Path, *args: str, check: bool = True, stdin: str | None = None) -> subprocess.CompletedProcess:
    try:
        result = subprocess.run(list(args), cwd=root, capture_output=True, text=True, input=stdin, check=False)
    except FileNotFoundError:
        raise Blocked(f"'{args[0]}' is not installed or not on PATH") from None
    if check and result.returncode != 0:
        raise Blocked(f"{' '.join(args[:4])} failed: {(result.stderr or result.stdout).strip()}")
    return result


def git(root: Path, *args: str, **kwargs) -> subprocess.CompletedProcess:
    return run(root, "git", *args, **kwargs)


def read_json(path: Path, what: str) -> dict:
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError:
        raise Blocked(f"{what} is missing") from None
    except json.JSONDecodeError as exc:
        raise Blocked(f"{what} is not valid JSON: {exc}") from None
    if not isinstance(data, dict):
        raise Blocked(f"{what} must be a JSON object")
    return data


def write_json(path: Path, data: dict) -> None:
    path.write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")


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
                 "tool": "publish", "event": event, **data}
        with (directory / "events.jsonl").open("a", encoding="utf-8") as handle:
            handle.write(json.dumps(entry) + "\n")
    except OSError:
        pass


def driver_command(root: Path) -> str | None:
    """The product driver the scaffold marker records, if the project has one."""
    try:
        commands = json.loads((root / MARKER).read_text(encoding="utf-8")).get("commands", {})
    except (OSError, json.JSONDecodeError, AttributeError):
        return None
    driver = commands.get("driver") if isinstance(commands, dict) else None
    return driver.strip() if isinstance(driver, str) and driver.strip() else None


def candidate(root: Path) -> str:
    """The same content hash the verify skill records: every tracked or untracked, non-ignored file."""
    listing = git(root, "ls-files", "-z", "--cached", "--others", "--exclude-standard").stdout
    digest = hashlib.sha256()
    for rel in sorted(set(filter(None, listing.split("\0")))):
        path = root / rel
        if path.is_file():
            digest.update(f"{rel}\0{hashlib.sha256(path.read_bytes()).hexdigest()}\n".encode())
    return digest.hexdigest()


def load_run(root: Path) -> dict:
    run_record = read_json(root / RUN_DIR / "run.json", "the publish run (run 'publish.py start' first)")
    if run_record.get("schema") != RUN_SCHEMA:
        raise Blocked("run.json has an unexpected schema; run 'publish.py start' again")
    if candidate(root) != run_record["candidate"]:
        raise Blocked("the code changed since it was verified; run the verify skill again, then 'publish.py start'")
    return run_record


def load_evidence(root: Path) -> list[dict]:
    return read_json(root / RUN_DIR / "evidence.json", "evidence.json").get("items", [])


# ---------------------------------------------------------------------------- start


def cmd_start(root: Path, args: argparse.Namespace) -> int:
    if git(root, "rev-parse", "--is-inside-work-tree", check=False).returncode != 0:
        raise Blocked("the project is not a git repository")
    tool = root / SCAFFOLD_TOOL
    if not tool.is_file() or run(root, sys.executable, str(tool), "status", check=False).returncode != 0:
        raise Blocked("the project is not scaffolded; run the scaffold skill first")

    report = read_json(root / VERIFY_REPORT, "the verify report (run the verify skill first)")
    if report.get("schema") != REPORT_SCHEMA:
        raise Blocked("the verify report has an unexpected schema; run the verify skill again")
    verdict = report.get("verdict")
    if verdict == "fail":
        raise Blocked("the verify verdict is fail; repair the change and verify again before publishing")
    if verdict == "incomplete" and not args.allow_incomplete:
        raise Blocked("the verify verdict is incomplete; close the gaps, or pass --allow-incomplete to open a draft that states them")
    if verdict not in ("pass", "incomplete"):
        raise Blocked(f"the verify report has no usable verdict ({verdict!r})")
    current = candidate(root)
    if report.get("candidate") != current:
        raise Blocked("the verify report describes different code; run the verify skill again on the current tree")

    if git(root, "remote", "get-url", "origin", check=False).returncode != 0:
        raise Blocked("the repository has no 'origin' remote")
    if run(root, "gh", "auth", "status", check=False).returncode != 0:
        raise Blocked("the GitHub CLI is not authenticated; run 'gh auth login'")
    repo = json.loads(run(root, "gh", "repo", "view", "--json", "nameWithOwner,url,defaultBranchRef").stdout)

    directory = root / RUN_DIR
    if directory.exists():
        shutil.rmtree(directory)
    (directory / "evidence").mkdir(parents=True)
    (directory / ".gitignore").write_text("*\n", encoding="utf-8")
    record = {
        "schema": RUN_SCHEMA,
        "tool_version": VERSION,
        "candidate": current,
        "verdict": verdict,
        "repository": {"name": repo["nameWithOwner"], "url": repo["url"].rstrip("/"),
                       "default_branch": (repo.get("defaultBranchRef") or {}).get("name") or "main"},
        "task": VERIFY_TASK if (root / VERIFY_TASK).is_file() else None,
        "driver": driver_command(root),
        "verify_report": VERIFY_REPORT,
        "description": f"{RUN_DIR}/description.md",
    }
    write_json(directory / "run.json", record)
    write_json(directory / "evidence.json", {"items": []})
    print(json.dumps(record, indent=2))
    return 0


# ------------------------------------------------------------------------- evidence


def slug(text: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-")[:40] or "evidence"


def stage(root: Path, source: str, kinds: tuple[str, ...], limit: int, name: str, role: str) -> str:
    path = Path(source)
    if not path.is_absolute():
        path = root / path
    if not path.is_file():
        raise Blocked(f"{role} file '{source}' does not exist")
    extensions = tuple(ext for kind in kinds for ext in KINDS[kind])
    if path.suffix.lower() not in extensions:
        raise Blocked(f"{role} file must be one of {', '.join(extensions)}; got '{path.name}'")
    size = path.stat().st_size
    if size == 0:
        raise Blocked(f"{role} file '{source}' is empty")
    if size > limit:
        raise Blocked(f"{role} file is {size // (1024 * 1024)} MB; the limit is {limit // (1024 * 1024)} MB")
    target = f"{name}{path.suffix.lower()}"
    shutil.copyfile(path, root / RUN_DIR / "evidence" / target)
    return target


def cmd_evidence(root: Path, args: argparse.Namespace) -> int:
    load_run(root)
    for label in ("claim", "method", "boundary"):
        if not getattr(args, label).strip():
            raise Blocked(f"--{label} must not be empty")
    if args.before and args.kind != "screenshot":
        raise Blocked("--before applies to screenshots only")
    if args.preview and args.kind != "video":
        raise Blocked("--preview applies to videos only")
    journey = (args.journey or "").strip() or None
    if journey and not re.fullmatch(r"[a-z0-9][a-z0-9._-]*", journey):
        raise Blocked("--journey must be the journey's name as the feature map lists it: lowercase letters, digits, dot, dash, underscore")
    items = load_evidence(root)
    number = len(items) + 1
    name = f"{number:02d}-{slug(args.claim)}"
    limit = VIDEO_LIMIT if args.kind == "video" else IMAGE_LIMIT
    item = {
        "id": number,
        "kind": args.kind,
        "file": stage(root, args.file, (args.kind,), limit, name, args.kind),
        "claim": args.claim.strip(),
        "method": args.method.strip(),
        "boundary": args.boundary.strip(),
        "conditions": (args.conditions or "").strip() or None,
        "journey": journey,
        "before": stage(root, args.before, ("screenshot",), IMAGE_LIMIT, f"{name}-before", "before") if args.before else None,
        "preview": stage(root, args.preview, ("screenshot",), IMAGE_LIMIT, f"{name}-preview", "preview") if args.preview else None,
    }
    if args.kind == "transcript":
        text = (root / RUN_DIR / "evidence" / item["file"]).read_text(encoding="utf-8", errors="replace")
        if SECRET_RE.search(text):
            (root / RUN_DIR / "evidence" / item["file"]).unlink()
            raise Blocked("the transcript contains what looks like a credential; redact it and say so in --boundary")
    items.append(item)
    write_json(root / RUN_DIR / "evidence.json", {"items": items})
    print(f"recorded evidence {number} ({args.kind}): {item['file']}")
    return 0


# --------------------------------------------------------------------------- render


def cell(text: object) -> str:
    return str(text if text is not None else "").replace("|", "\\|").replace("\n", " ").strip()


def behavior_model(root: Path) -> str | None:
    """The state chart the approved plan drew for this slice: the first mermaid block under 'Behavior:' in the task statement."""
    try:
        text = (root / VERIFY_TASK).read_text(encoding="utf-8")
    except OSError:
        return None
    match = re.search(r"^Behavior:.*?^```mermaid\s*\n(.*?)^```", text, re.M | re.S)
    return match.group(1).rstrip() if match and "stateDiagram" in match.group(1) else None


def merge_danger(report: dict) -> str | None:
    """A line for the top of the description when merging this is not an ordinary, reversible step."""
    surfaces = ", ".join(f"{r.get('capability')} ({r.get('id')})" for r in report.get("risk") or [])
    if report.get("reversibility") == "one-way":
        undo = f" {report['undo'].rstrip('.')}." if report.get("undo") else ""
        touched = f" Risk surfaces touched: {surfaces}." if surfaces else ""
        return f"> **Merge danger: this change is one-way.** It cannot be fully undone by reverting the pull request.{undo}{touched}"
    if surfaces:
        return f"> **Risk surfaces touched:** {surfaces}. Reviewed by separate reviewers including security; see Verification."
    return None


def render_evidence(root: Path, items: list[dict], url: str, no_visual: str | None, driver: str | None = None, no_journey: str | None = None) -> str:
    out = ["## Evidence", ""]
    if not any(i["kind"] in VISUAL_KINDS for i in items):
        out += [f"No screenshot or video is attached: {no_visual}", ""]
    if driver and not any(i.get("journey") for i in items):
        out += [f"No journey was run through the product driver: {no_journey}", ""]
    model = behavior_model(root)
    if model:
        out += ["### Behavior model", "", "The states and transitions the approved plan set for this change, from the user's point of view.",
                "Check the captures below against it.", "", "```mermaid", model, "```", ""]
    for item in items:
        out += [f"### {item['id']}. {item['claim']}", ""]
        link = f"{url}/{item['file']}"
        if item["kind"] == "screenshot":
            if item["before"]:
                out += ["| Before | After |", "|---|---|",
                        f"| ![before]({url}/{item['before']}?raw=true) | ![after]({link}?raw=true) |", ""]
            else:
                out += [f"![{cell(item['claim'])}]({link}?raw=true)", ""]
        elif item["kind"] == "video":
            if item["preview"]:
                out += [f"[![preview of the recording]({url}/{item['preview']}?raw=true)]({link})", ""]
            out += [f"Recording: [{item['file']}]({link})", ""]
        else:
            lines = (root / RUN_DIR / "evidence" / item["file"]).read_text(encoding="utf-8", errors="replace").rstrip().splitlines()
            shown = lines[-TRANSCRIPT_LINES:]
            note = f"last {len(shown)} of {len(lines)} lines; " if len(lines) > len(shown) else ""
            fence = "````" if any("```" in line for line in shown) else "```"
            out += ["<details><summary>Transcript</summary>", "", f"{fence}text", *shown, fence, "", "</details>", "",
                    f"Full output ({note}unedited): [{item['file']}]({link})", ""]
        if item.get("journey"):
            out += [f"- Journey: `{item['journey']}`" + (f", run through the product driver `{driver}`" if driver else "")]
        out += [f"- How it was produced: {item['method']}"]
        if item["conditions"]:
            out += [f"- Conditions: {item['conditions']}"]
        out += [f"- What it does not show: {item['boundary']}", ""]
    return "\n".join(out).rstrip()


def render_verification(report: dict) -> str:
    out = ["## Verification", "", f"Verdict: **{report['verdict']}**, produced by the verify skill for the candidate named under Snapshot.", "",
           "| Gate | Status | Detail |", "|---|---|---|"]
    out += [f"| {cell(g.get('command') or g['name'])} | {g['status']} | {cell(g.get('detail'))} |" for g in report.get("gates", [])]
    out += ["", "| Independent review | Status | Summary |", "|---|---|---|"]
    out += [f"| {cell(r['reviewer'])} | {r['status']} | {cell(r.get('summary'))} |" for r in report.get("reviews", [])]
    out += [f"| {cell(name)} | not-applicable | no source or policy change |" for name in report.get("not_applicable_reviewers", [])]
    for label, key in (("Gaps", "gaps"), ("Notes", "notes")):
        if report.get(key):
            out += ["", f"{label}:", ""] + [f"- {entry}" for entry in report[key]]
    checked = [(r["reviewer"], c) for r in report.get("reviews", []) for c in r.get("checked", [])]
    if checked:
        out += ["", "<details><summary>What the reviewers ran</summary>", ""] + [f"- {name}: {entry}" for name, entry in checked] + ["", "</details>"]
    if report.get("advisory"):
        out += ["", f"<details><summary>{len(report['advisory'])} advisory finding(s), not blocking</summary>", ""]
        for finding in report["advisory"]:
            where = f" (`{finding['file']}`)" if finding.get("file") else ""
            out += [f"- {finding['reviewer']}: {finding['summary']}{where}"]
        out += ["", "</details>"]
    return "\n".join(out)


def render_body(root: Path, run_record: dict, report: dict, items: list[dict], evidence_url: str, snapshot: dict, no_visual: str | None,
                no_journey: str | None = None) -> str:
    description = (root / RUN_DIR / "description.md").read_text(encoding="utf-8")
    snapshot_lines = ["## Snapshot", "", "| | |", "|---|---|"] + [f"| {k} | `{v}` |" for k, v in snapshot.items()]
    body = description
    evidence = render_evidence(root, items, evidence_url, no_visual, run_record.get("driver"), no_journey)
    for marker, text in zip(MARKERS, (evidence, render_verification(report), "\n".join(snapshot_lines))):
        body = body.replace(marker, text)
    danger = merge_danger(report)
    if danger:
        body = danger + "\n\n" + body
    if run_record["verdict"] == "incomplete":
        body = ("> **Verification is incomplete.** This pull request is a draft. The gaps are listed under Verification and must be closed before merge.\n\n" + body)
    if len(body) > BODY_LIMIT:
        raise Blocked(f"the description is {len(body)} characters; GitHub accepts {BODY_LIMIT}. Shorten description.md")
    return body.rstrip() + "\n"


TRAILER_RE = re.compile(r"^(?:Co-Authored-By|Generated-By|Assisted-By):.*$", re.I | re.M)
FOOTER_RE = re.compile(r"^.*\bGenerated (?:with|by) \[?[A-Z].*$", re.M)


def check_description(root: Path) -> None:
    path = root / RUN_DIR / "description.md"
    if not path.is_file():
        raise Blocked(f"{RUN_DIR}/description.md is missing; write it from the template")
    text = path.read_text(encoding="utf-8")
    problems = [f"marker '{m}' must appear exactly once" for m in MARKERS if text.count(m) != 1]
    problems += [f"section '{h}' is missing" for h in REQUIRED_HEADINGS if not re.search(rf"^{re.escape(h)}\s*$", text, re.M)]
    if "{{" in text:
        problems.append("template placeholders in {{ }} remain")
    for heading in REQUIRED_HEADINGS:
        match = re.search(rf"^{re.escape(heading)}\s*$(.*?)(?=^## |\Z)", text, re.M | re.S)
        if match and not re.sub(r"<!--.*?-->", "", match.group(1), flags=re.S).strip():
            problems.append(f"section '{heading}' is empty")
    last = next((line for line in reversed(text.splitlines()) if line.strip() and not line.strip().startswith("<!--")), "")
    if FOOTER_RE.search(last) or TRAILER_RE.search(text):
        problems.append("it ends with a tool attribution line; the description states the change, not what wrote it")
    if problems:
        raise Blocked("description.md: " + "; ".join(problems))


# ----------------------------------------------------------------------------- open


def upload_evidence(root: Path, branch: str, head: str) -> tuple[str, str]:
    """Commit the evidence files to a branch of their own, without touching the index or working tree."""
    evidence_dir = root / RUN_DIR / "evidence"
    entries = []
    for path in sorted(evidence_dir.iterdir()):
        blob = git(root, "hash-object", "-w", str(path)).stdout.strip()
        entries.append(f"100644 blob {blob}\t{path.name}")
    tree = git(root, "mktree", stdin="\n".join(entries) + "\n").stdout.strip()
    evidence_branch = EVIDENCE_BRANCH_PREFIX + branch
    parent = []
    if git(root, "fetch", "-q", "origin", f"refs/heads/{evidence_branch}", check=False).returncode == 0:
        parent = ["-p", git(root, "rev-parse", "FETCH_HEAD").stdout.strip()]
    commit = git(root, "commit-tree", tree, *parent, "-m", f"Evidence for {branch} at {head}").stdout.strip()
    git(root, "push", "-q", "origin", f"{commit}:refs/heads/{evidence_branch}")
    return evidence_branch, commit


def check_trailers(root: Path, base: str) -> None:
    """A commit adds no authorship trailer the repository does not already use."""
    upstream = f"origin/{base}"
    if git(root, "rev-parse", "--verify", "-q", upstream, check=False).returncode != 0:
        return
    used = TRAILER_RE.search(git(root, "log", "-50", "--format=%B", upstream).stdout)
    if used:
        return
    for line in git(root, "log", "--format=%h%x00%B%x01", f"{upstream}..HEAD").stdout.split("\x01"):
        commit, _, message = line.strip().partition("\0")
        found = TRAILER_RE.search(message)
        if found:
            raise Blocked(f"commit {commit} carries '{found.group(0).strip()}', an authorship trailer this repository's history does not use; "
                          "reword the commit without it (the tree, and so the verified candidate, stays the same)")


def cmd_open(root: Path, args: argparse.Namespace) -> int:
    run_record = load_run(root)
    report = read_json(root / VERIFY_REPORT, "the verify report")
    if report.get("candidate") != run_record["candidate"]:
        raise Blocked("the verify report changed since 'publish.py start'; start again")
    items = load_evidence(root)
    title = args.title.strip()
    if not title or len(title) > 100 or "\n" in title:
        raise Blocked("--title must be one line of at most 100 characters")
    if not items:
        raise Blocked("no evidence is recorded; a pull request without verifiable evidence is not published")
    visual = any(i["kind"] in VISUAL_KINDS for i in items)
    no_visual = (args.no_visual or "").strip()
    if not visual and len(no_visual) < 20:
        raise Blocked("no screenshot or video is recorded; capture one, or pass --no-visual with the reason the change cannot be shown visually")
    if visual and no_visual:
        raise Blocked("--no-visual contradicts the recorded screenshot or video")
    journeys = sorted({i["journey"] for i in items if i.get("journey")})
    no_journey = (args.no_journey or "").strip()
    if run_record.get("driver") and not journeys and len(no_journey) < 20:
        raise Blocked(f"this project has a product driver ({run_record['driver']}) and no evidence names the journey it ran; "
                      "capture through the driver and pass --journey, or pass --no-journey with the reason no journey covers this change")
    if journeys and no_journey:
        raise Blocked("--no-journey contradicts the evidence recorded with --journey")
    check_description(root)

    repo = run_record["repository"]
    base = args.base or repo["default_branch"]
    branch = git(root, "rev-parse", "--abbrev-ref", "HEAD").stdout.strip()
    if branch in ("HEAD", base, repo["default_branch"]):
        raise Blocked(f"the candidate must be committed on its own branch, not on '{branch}'")
    if git(root, "status", "--porcelain").stdout.strip():
        raise Blocked("the working tree has uncommitted changes; commit the verified candidate first")
    head = git(root, "rev-parse", "HEAD").stdout.strip()
    check_trailers(root, base)
    draft = args.draft or run_record["verdict"] == "incomplete"
    snapshot = {"Base branch": base, "Head": head, "Candidate hash": run_record["candidate"]}

    if args.dry_run:
        body = render_body(root, run_record, report, items, f"{repo['url']}/blob/EVIDENCE-COMMIT", {**snapshot, "Evidence": "not uploaded (dry run)"},
                           no_visual, no_journey)
        (root / RUN_DIR / "body.md").write_text(body, encoding="utf-8")
        print(f"dry run: wrote {RUN_DIR}/body.md; nothing was pushed")
        return 0

    git(root, "push", "-q", "-u", "origin", f"HEAD:refs/heads/{branch}")
    evidence_branch, evidence_commit = upload_evidence(root, branch, head)
    body = render_body(root, run_record, report, items, f"{repo['url']}/blob/{evidence_commit}",
                       {**snapshot, "Evidence": f"{evidence_commit} on {evidence_branch}"}, no_visual, no_journey)
    body_path = root / RUN_DIR / "body.md"
    body_path.write_text(body, encoding="utf-8")

    existing = run(root, "gh", "pr", "view", branch, "--json", "number,state", check=False)
    number = json.loads(existing.stdout).get("number") if existing.returncode == 0 and json.loads(existing.stdout).get("state") == "OPEN" else None
    if number:
        run(root, "gh", "pr", "edit", str(number), "--title", title, "--body-file", str(body_path))
        action = "updated"
    else:
        run(root, "gh", "pr", "create", "--base", base, "--head", branch, "--title", title, "--body-file", str(body_path),
            *(["--draft"] if draft else []))
        action = "opened"

    published = json.loads(run(root, "gh", "pr", "view", branch, "--json", "number,url,headRefOid,isDraft,body").stdout)
    problems = []
    if published.get("headRefOid") != head:
        problems.append(f"the pull request head is {published.get('headRefOid')}, expected {head}")
    for item in items:
        for name in filter(None, (item["file"], item["before"], item["preview"])):
            if name not in published.get("body", ""):
                problems.append(f"the published description does not reference {name}")
            if run(root, "gh", "api", f"repos/{repo['name']}/contents/{name}?ref={evidence_commit}", "--silent", check=False).returncode != 0:
                problems.append(f"evidence file {name} is not retrievable from GitHub")
    result = {
        "schema": RESULT_SCHEMA, "action": action, "url": published.get("url"), "number": published.get("number"),
        "draft": bool(published.get("isDraft")), "branch": branch, "base": base, "head": head,
        "candidate": run_record["candidate"], "verdict": run_record["verdict"],
        "evidence_branch": evidence_branch, "evidence_commit": evidence_commit,
        "evidence": [{"id": i["id"], "kind": i["kind"], "claim": i["claim"], "journey": i.get("journey")} for i in items],
        "reversibility": report.get("reversibility"), "risk": [r.get("id") for r in report.get("risk") or []], "problems": problems,
    }
    write_json(root / RUN_DIR / "result.json", result)
    record(root, "publish", **{k: result[k] for k in ("action", "url", "number", "draft", "branch", "base", "candidate", "verdict", "reversibility", "risk", "problems")},
           evidence_kinds=sorted({i["kind"] for i in items}), journeys=journeys)
    print(f"{action}: {result['url']}{' (draft)' if result['draft'] else ''}")
    if problems:
        raise Blocked("the pull request exists but did not pass its post-check: " + "; ".join(problems))
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--version", action="version", version=VERSION)
    common = argparse.ArgumentParser(add_help=False)
    common.add_argument("--root", default=".", help="project root (default: current directory)")
    sub = parser.add_subparsers(dest="command", required=True)

    start = sub.add_parser("start", parents=[common], help="check preconditions and open a publish run")
    start.add_argument("--allow-incomplete", action="store_true", help="accept an incomplete verify verdict; the pull request is forced to draft")
    start.set_defaults(run=cmd_start)

    evidence = sub.add_parser("evidence", parents=[common], help="record one piece of evidence")
    evidence.add_argument("--kind", required=True, choices=sorted(KINDS))
    evidence.add_argument("--file", required=True, help="the captured file")
    evidence.add_argument("--claim", required=True, help="the acceptance criterion or behavior this shows")
    evidence.add_argument("--method", required=True, help="the exact command or steps that produced it")
    evidence.add_argument("--boundary", required=True, help="what this evidence does not show")
    evidence.add_argument("--conditions", help="environment, fixture, viewport, and similar")
    evidence.add_argument("--before", help="screenshot of the same state on the base, for a before and after pair")
    evidence.add_argument("--preview", help="image or GIF shown inline for a video")
    evidence.add_argument("--journey", help="the named journey from the feature map that the product driver ran to produce this")
    evidence.set_defaults(run=cmd_evidence)

    open_pr = sub.add_parser("open", parents=[common], help="push, upload evidence, open or update the pull request")
    open_pr.add_argument("--title", required=True)
    open_pr.add_argument("--base", help="target branch (default: the repository's default branch)")
    open_pr.add_argument("--draft", action="store_true")
    open_pr.add_argument("--no-visual", help="why this change cannot be shown in a screenshot or video")
    open_pr.add_argument("--no-journey", help="in a project with a product driver: why no journey covers this change")
    open_pr.add_argument("--dry-run", action="store_true", help="validate and render the description without pushing")
    open_pr.set_defaults(run=cmd_open)

    args = parser.parse_args()
    root = Path(args.root).resolve()
    if not root.is_dir():
        parser.error(f"--root {args.root!r} is not a directory")
    try:
        return args.run(root, args)
    except Blocked as exc:
        print(f"blocked: {exc}", file=sys.stderr)
        return BLOCKED


if __name__ == "__main__":
    sys.exit(main())
