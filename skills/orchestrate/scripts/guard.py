#!/usr/bin/env python3
"""Optional Claude Code hook handler for the orchestrate skill.

While a slice that was handed to a subagent is in progress, the main conversation orchestrates and
the subagent edits. This handler turns that into a gate: it denies an edit to a project file that
comes from the main conversation, unless the slice was started with --direct, and it reminds a
stopping session of the slices it left open. Standard library only.

Usage:
  guard.py install [--root DIR]   copy this handler into .claude/hooks/ and print the settings to merge
  guard.py pre-edit               PreToolUse handler; reads the hook input as JSON on standard input
  guard.py stop                   Stop handler; reads the hook input as JSON on standard input

Set ORCHESTRATE_GUARD=off to disable both handlers.

The handler knows a subagent by the agent_id field in the hook input. After installing, confirm once that
a subagent's edit goes through; when it is denied, turn the guard off and report it. It does not see a
shell command that writes a file. Other harnesses have no equivalent; there the rule is an instruction only.
"""

from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path

VERSION = "0.8.0"

PLANS_DIR = ".claude/plans"
INSTALLED = ".claude/hooks/orchestrate_guard.py"
# Bookkeeping the orchestrator writes itself, and state the skills keep.
ALLOWED_FILES = ("docs/decisions.md", "docs/decisions-archive.md", "docs/backlog.md")
ALLOWED_DIRS = (".orchestrate", ".claude")
ITEM_RE = re.compile(r"^### (S\d+): (\S.*)$")
STATUS_RE = re.compile(r"^- Status: ?(\S+)")
IMPLEMENTER_RE = re.compile(r"^- Implementer: ?(\S+)")


def open_slices(root: Path, statuses: tuple[str, ...], implementer: str | None = None) -> list[str]:
    """Slices of the current plan in one of the given statuses, as 'S2 (title)'. With an implementer, only the slices that are not its own."""
    try:
        slug = (root / PLANS_DIR / ".current").read_text(encoding="utf-8").strip()
        lines = (root / PLANS_DIR / f"{slug}.md").read_text(encoding="utf-8").splitlines()
    except OSError:
        return []
    found, current, fence = [], None, None
    slices: dict[str, dict] = {}
    for line in lines:
        stripped = line.strip()
        if fence:
            fence = None if stripped.startswith(fence) else fence
            continue
        if stripped.startswith(("```", "~~~")):
            fence = stripped[:3]
            continue
        item = ITEM_RE.fullmatch(line.rstrip())
        if item:
            current = f"{item.group(1)} ({item.group(2)})"
        elif line.startswith(("## ", "### ")):
            current = None
        for key, pattern in (("status", STATUS_RE), ("implementer", IMPLEMENTER_RE)):
            match = pattern.match(line)
            if current and match:
                slices.setdefault(current, {})[key] = match.group(1)
    for name, fields in slices.items():
        if fields.get("status") in statuses and (implementer is None or fields.get("implementer") != implementer):
            found.append(name)
    return found


def project_root(payload: dict) -> Path:
    return Path(os.environ.get("CLAUDE_PROJECT_DIR") or payload.get("cwd") or ".").resolve()


def ignored(root: Path, rel: str) -> bool:
    result = subprocess.run(["git", "check-ignore", "-q", "--", rel], cwd=root, capture_output=True, check=False)
    return result.returncode == 0


def pre_edit(payload: dict) -> dict | None:
    """The decision for one edit: None to let the normal permission flow continue, or a deny with its reason."""
    if payload.get("agent_id"):
        return None  # a subagent is exactly who should be editing
    root = project_root(payload)
    slices = open_slices(root, ("in-progress",), implementer="orchestrator")  # a slice started with --direct is the main conversation's to edit
    if not slices:
        return None
    tool_input = payload.get("tool_input") if isinstance(payload.get("tool_input"), dict) else {}
    target = tool_input.get("file_path") or tool_input.get("notebook_path")
    if not target:
        return None
    try:
        rel = Path(target).resolve().relative_to(root).as_posix()
    except ValueError:
        return None
    if rel in ALLOWED_FILES or any(rel == d or rel.startswith(d + "/") for d in ALLOWED_DIRS) or ignored(root, rel):
        return None
    reason = (f"{slices[0]} is in progress and was handed to a subagent, so its code, tests, and documentation change only through "
              f"that subagent. Brief an implementation or repair subagent to change {rel}; do not edit it from the main conversation. "
              "A small two-way slice can instead be started with 'slice S<n> in-progress --direct', which makes it yours to edit. "
              "The ledger, the backlog, and files under .orchestrate/ and .claude/ are always yours to write.")
    return {"hookSpecificOutput": {"hookEventName": "PreToolUse", "permissionDecision": "deny", "permissionDecisionReason": reason}}


def stop(payload: dict) -> dict | None:
    """One reminder of the open slices when the main conversation stops, and nothing on the stop that follows it."""
    if payload.get("agent_id") or payload.get("stop_hook_active"):
        return None
    slices = open_slices(project_root(payload), ("in-progress", "verified"))
    if not slices:
        return None
    context = (f"Slices still open: {', '.join(slices)}. Run the orchestrate skill's 'orchestrate.py status' for the next action, "
               "and either take it or tell the developer what it is waiting on.")
    return {"hookSpecificOutput": {"hookEventName": "Stop", "additionalContext": context}}


def install(root: Path) -> int:
    source, target = Path(__file__).resolve(), root / INSTALLED
    if source != target.resolve():
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(source, target)
    command = f'python3 "$CLAUDE_PROJECT_DIR"/{INSTALLED}'
    settings = {"hooks": {
        "PreToolUse": [{"matcher": "Edit|Write|NotebookEdit", "hooks": [{"type": "command", "command": f"{command} pre-edit", "timeout": 10}]}],
        "Stop": [{"hooks": [{"type": "command", "command": f"{command} stop", "timeout": 10}]}],
    }}
    print(f"installed {INSTALLED} (version {VERSION})", file=sys.stderr)
    print("merge this into .claude/settings.json:", file=sys.stderr)
    print(json.dumps(settings, indent=2))
    return 0


def main() -> int:
    args = sys.argv[1:]
    if args[:1] == ["install"]:
        root = Path(args[args.index("--root") + 1] if "--root" in args[:-1] else ".").resolve()
        if not root.is_dir():
            print(f"error: {root} is not a directory", file=sys.stderr)
            return 2
        return install(root)
    if args not in (["pre-edit"], ["stop"]):
        print(__doc__, file=sys.stderr)
        return 2
    if os.environ.get("ORCHESTRATE_GUARD", "").lower() == "off":
        return 0
    try:
        payload = json.load(sys.stdin)
    except json.JSONDecodeError:
        return 0  # a guard that cannot read its input must not block the session
    if not isinstance(payload, dict):
        return 0
    try:
        decision = pre_edit(payload) if args == ["pre-edit"] else stop(payload)
    except OSError:
        return 0
    if decision:
        print(json.dumps(decision))
    return 0


if __name__ == "__main__":
    sys.exit(main())
