"""Deterministic checks for skills/orchestrate/scripts/guard.py, the optional Claude Code hook handler."""

from __future__ import annotations

import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SCRIPT = ROOT / "skills" / "orchestrate" / "scripts" / "guard.py"

PLAN = """# Plan: Toolbar

- Status: approved

## Slices

### S1: Add the constant

- Status: {first}
- Depends on: none

```text
### S9: Not a slice
- Status: in-progress
```

### S2: Wire the button

- Status: {second}
- Depends on: S1

## Out of scope

Nothing.
"""


class GuardCase(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory(prefix="guard project ")
        self.project = Path(self._tmp.name).resolve()
        subprocess.run(["git", "init", "-q", str(self.project)], check=True)
        (self.project / ".gitignore").write_text("dist/\n")
        (self.project / "src").mkdir()

    def tearDown(self) -> None:
        self._tmp.cleanup()

    def plan(self, first: str = "in-progress", second: str = "planned", implementer: str | None = None) -> None:
        plans = self.project / ".claude" / "plans"
        plans.mkdir(parents=True, exist_ok=True)
        (plans / ".current").write_text("toolbar\n")
        text = PLAN.format(first=first, second=second)
        if implementer:
            text = text.replace(f"- Status: {first}\n- Depends on: none", f"- Status: {first}\n- Implementer: {implementer}\n- Depends on: none", 1)
        (plans / "toolbar.md").write_text(text)

    def hook(self, command: str, payload: object, **env: str) -> tuple[int, dict | None, str]:
        environment = {k: v for k, v in os.environ.items() if k not in ("CLAUDE_PROJECT_DIR", "ORCHESTRATE_GUARD")}
        environment.update({"CLAUDE_PROJECT_DIR": str(self.project), **env})
        text = payload if isinstance(payload, str) else json.dumps(payload)
        result = subprocess.run([sys.executable, str(SCRIPT), command], input=text, capture_output=True, text=True, env=environment)
        return result.returncode, json.loads(result.stdout) if result.stdout.strip() else None, result.stderr

    def edit(self, rel: str, **extra: object) -> dict | None:
        code, decision, _ = self.hook("pre-edit", {"hook_event_name": "PreToolUse", "tool_name": "Edit",
                                                   "tool_input": {"file_path": str(self.project / rel)}, **extra})
        self.assertEqual(code, 0)
        return decision


class PreEditTest(GuardCase):
    def test_main_conversation_cannot_edit_product_code_while_a_slice_is_in_progress(self) -> None:
        self.plan()
        decision = self.edit("src/toolbar.ts")
        output = decision["hookSpecificOutput"]
        self.assertEqual((output["hookEventName"], output["permissionDecision"]), ("PreToolUse", "deny"))
        self.assertIn("S1 (Add the constant) is in progress", output["permissionDecisionReason"])
        self.assertIn("Brief an implementation or repair subagent to change src/toolbar.ts", output["permissionDecisionReason"])

    def test_a_slice_started_direct_is_the_main_conversations_to_edit(self) -> None:
        self.plan(implementer="orchestrator")
        self.assertIsNone(self.edit("src/toolbar.ts"))
        self.plan(implementer="subagent")
        reason = self.edit("src/toolbar.ts")["hookSpecificOutput"]["permissionDecisionReason"]
        self.assertIn("was handed to a subagent", reason)
        self.assertIn("in-progress --direct", reason)

    def test_subagents_edit_freely(self) -> None:
        self.plan()
        self.assertIsNone(self.edit("src/toolbar.ts", agent_id="agent-123"))

    def test_bookkeeping_state_and_ignored_files_are_allowed(self) -> None:
        self.plan()
        for rel in ("docs/decisions.md", "docs/backlog.md", ".orchestrate/work/inbox.json", ".claude/plans/toolbar.md", "dist/bundle.js"):
            self.assertIsNone(self.edit(rel), rel)
        self.assertIsNotNone(self.edit("docs/architecture.md"))

    def test_nothing_is_denied_without_a_slice_in_progress(self) -> None:
        self.assertIsNone(self.edit("src/toolbar.ts"))            # no plan
        self.plan(first="planned")
        self.assertIsNone(self.edit("src/toolbar.ts"))            # nothing started; a fenced example is not a slice
        self.plan(first="published", second="verified")
        self.assertIsNone(self.edit("src/toolbar.ts"))

    def test_notebook_paths_and_files_outside_the_project(self) -> None:
        self.plan()
        code, decision, _ = self.hook("pre-edit", {"tool_name": "NotebookEdit", "tool_input": {"notebook_path": str(self.project / "src" / "a.ipynb")}})
        self.assertEqual(decision["hookSpecificOutput"]["permissionDecision"], "deny")
        with tempfile.TemporaryDirectory() as elsewhere:
            code, decision, _ = self.hook("pre-edit", {"tool_name": "Write", "tool_input": {"file_path": str(Path(elsewhere) / "note.md")}})
            self.assertIsNone(decision)

    def test_the_guard_never_breaks_a_session(self) -> None:
        self.plan()
        self.assertEqual(self.hook("pre-edit", "not json")[:2], (0, None))
        self.assertEqual(self.hook("pre-edit", [1, 2])[:2], (0, None))
        self.assertEqual(self.hook("pre-edit", {"tool_input": "odd"})[:2], (0, None))
        payload = {"tool_name": "Edit", "tool_input": {"file_path": str(self.project / "src" / "toolbar.ts")}}
        self.assertEqual(self.hook("pre-edit", payload, ORCHESTRATE_GUARD="off")[:2], (0, None))
        self.assertEqual(self.hook("unknown", payload)[0], 2)


class StopTest(GuardCase):
    def test_one_reminder_of_open_slices(self) -> None:
        self.plan(first="verified", second="in-progress")
        code, decision, _ = self.hook("stop", {"hook_event_name": "Stop", "stop_hook_active": False})
        self.assertEqual(code, 0)
        output = decision["hookSpecificOutput"]
        self.assertEqual(output["hookEventName"], "Stop")
        self.assertIn("Slices still open: S1 (Add the constant), S2 (Wire the button).", output["additionalContext"])
        # The stop that follows the reminder passes, so the session can end.
        self.assertIsNone(self.hook("stop", {"stop_hook_active": True})[1])
        self.assertIsNone(self.hook("stop", {"agent_id": "agent-123"})[1])

    def test_silent_when_nothing_is_open(self) -> None:
        self.assertIsNone(self.hook("stop", {})[1])
        self.plan(first="merged", second="published")
        self.assertIsNone(self.hook("stop", {})[1])


class InstallTest(GuardCase):
    def test_install_copies_the_handler_and_prints_settings_to_merge(self) -> None:
        result = subprocess.run([sys.executable, str(SCRIPT), "install", "--root", str(self.project)], capture_output=True, text=True)
        self.assertEqual(result.returncode, 0, result.stderr)
        installed = self.project / ".claude" / "hooks" / "orchestrate_guard.py"
        self.assertEqual(installed.read_bytes(), SCRIPT.read_bytes())
        settings = json.loads(result.stdout)
        pre = settings["hooks"]["PreToolUse"][0]
        self.assertEqual(pre["matcher"], "Edit|Write|NotebookEdit")
        self.assertEqual(pre["hooks"][0]["command"], 'python3 "$CLAUDE_PROJECT_DIR"/.claude/hooks/orchestrate_guard.py pre-edit')
        self.assertTrue(settings["hooks"]["Stop"][0]["hooks"][0]["command"].endswith("orchestrate_guard.py stop"))
        self.assertFalse((self.project / ".claude" / "settings.json").exists())   # the developer merges; the tool never edits settings
        # The installed copy works on its own.
        self.plan()
        payload = json.dumps({"tool_name": "Edit", "tool_input": {"file_path": str(self.project / "src" / "toolbar.ts")}})
        again = subprocess.run([sys.executable, str(installed), "pre-edit"], input=payload, capture_output=True, text=True,
                               env={**os.environ, "CLAUDE_PROJECT_DIR": str(self.project), "ORCHESTRATE_GUARD": ""})
        self.assertIn('"permissionDecision": "deny"', again.stdout)

    def test_version_follows_release(self) -> None:
        release = json.loads((ROOT / "release.json").read_text())
        version = subprocess.run([sys.executable, "-c", "import sys; sys.path.insert(0, sys.argv[1]); import guard; print(guard.VERSION)",
                                  str(SCRIPT.parent)], capture_output=True, text=True).stdout.strip()
        self.assertEqual(version, release["packages"][0]["version"])


if __name__ == "__main__":
    unittest.main()
