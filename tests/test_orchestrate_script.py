"""Deterministic checks for skills/orchestrate/scripts/orchestrate.py."""

from __future__ import annotations

import json
import subprocess
import sys

from test_publish_script import DESCRIPTION, PublishCase
from test_scaffold_script import ROOT

SKILL = ROOT / "skills" / "orchestrate"
SCRIPT = SKILL / "scripts" / "orchestrate.py"

sys.path.insert(0, str(SCRIPT.parent))
import orchestrate


def decision(number: int, depends: str = "none", status: str = "accepted", ledger: str = "no") -> str:
    return (f"### P{number}: Decision {number}\n\n- Status: {status}\n- Depends on: {depends}\n- Decided by: agent\n- Ledger: {ledger}\n\n"
            "**Recommendation:** Do it.\n\n<details><summary>Alternatives considered</summary>\n\n- Other: lost.\n\n</details>\n\n")


def slice_(number: int, depends: str = "none", decisions: str = "P1", status: str = "planned") -> str:
    return (f"### S{number}: Slice {number}\n\n- Status: {status}\n- Depends on: {depends}\n- Decisions: {decisions}\n- Size: ~120\n\n"
            "Acceptance:\n\n- The toolbar constant equals 1.\n\n")


def plan(decisions: str | None = None, slices: str | None = None, status: str = "approved") -> str:
    decisions = decisions if decisions is not None else decision(1)
    slices = slices if slices is not None else slice_(1) + slice_(2, "S1")
    return (f"# Plan: Toolbar\n\n- Status: {status}\n- Created: 2026-12-11\n- Approved: {'2026-12-11' if status == 'approved' else 'no'}\n\n"
            f"## Goal\n\nA toolbar.\n\n## Context\n\nRequest: a toolbar.\n\n## Decisions\n\n{decisions}## Slices\n\n{slices}## Out of scope\n\nNothing.\n")


class OrchestrateCase(PublishCase):
    slug = "toolbar-constant"

    def orch(self, *args: str) -> subprocess.CompletedProcess:
        return subprocess.run([sys.executable, str(SCRIPT), *args, "--root", str(self.project)], capture_output=True, text=True, env=self.env)

    def good(self, *args: str) -> str:
        result = self.orch(*args)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        return result.stdout

    def bad(self, needle: str, *args: str, code: int = 1) -> None:
        result = self.orch(*args)
        self.assertEqual(result.returncode, code, result.stdout + result.stderr)
        self.assertIn(needle, result.stderr)

    def write_plan(self, text: str) -> None:
        """Stands in for the scope skill, which owns this file."""
        plans = self.project / ".claude" / "plans"
        plans.mkdir(parents=True, exist_ok=True)
        (plans / ".gitignore").write_text("*\n")
        (plans / ".current").write_text(self.slug + "\n")
        self.plan_file = plans / f"{self.slug}.md"
        self.plan_file.write_text(text)

    def fields(self, item: str) -> dict[str, str]:
        return orchestrate.Plan(self.plan_file).items[item]["fields"]


class StatusTest(OrchestrateCase):
    def test_walks_from_no_plan_to_implementation(self) -> None:
        out = self.good("status")
        self.assertIn("plan: none", out)
        self.assertIn("next: plan: there is no plan for this work; invoke the scope skill", out)
        self.write_plan(plan(decision(1, status="proposed"), status="draft"))
        self.assertIn("next: plan: the plan is a draft; continue the scope skill", self.good("status"))
        self.write_plan(plan(decision(1, status="proposed")))
        self.assertIn("next: plan: P1 is not accepted", self.good("status"))
        self.write_plan(plan())
        out = self.good("status")
        self.assertIn("plan: .claude/plans/toolbar-constant.md [approved]", out)
        self.assertIn("next: implement: start S1", out)
        self.assertEqual(self.git("status", "--porcelain").strip(), "")

    def test_requires_scaffold(self) -> None:
        self.write_plan(plan())
        (self.project / ".orchestrate" / "scaffold.json").unlink()
        self.assertIn("next: scaffold: the project is not scaffolded", self.good("status"))
        self.bad("not scaffolded; run the scaffold skill first", "slice", "S1", "in-progress", code=3)

    def test_plan_is_chosen_by_pointer_or_flag(self) -> None:
        self.write_plan(plan())
        (self.project / ".claude" / "plans" / "other.md").write_text(plan(status="draft"))
        self.assertIn("other.md [draft]", self.good("status", "--plan", "other"))
        self.bad("there is no plan 'missing' under .claude/plans; the scope skill writes it", "slice", "S1", "in-progress", "--plan", "missing", code=3)

    def test_reads_a_plan_the_scope_skill_wrote(self) -> None:
        scope_tool = ROOT / "skills" / "scope" / "scripts" / "scope.py"
        run = lambda *a: subprocess.run([sys.executable, str(scope_tool), *a, "--root", str(self.project)], capture_output=True, text=True)
        self.assertEqual(run("start", "Toolbar constant").returncode, 0)
        self.plan_file = self.project / ".claude" / "plans" / "toolbar-constant.md"
        import re
        text = self.plan_file.read_text()
        for pattern, value in ((r"- Ledger: \{\{.*?\}\}", "- Ledger: no"), (r"- Size: ~\{\{.*?\}\}", "- Size: ~100"), (r"- Decisions: \{\{.*?\}\}", "- Decisions: P1"), (r"\{\{.*?\}\}", "text")):
            text = re.sub(pattern, value, text)
        self.plan_file.write_text(text)
        self.assertIn("the plan is a draft", self.good("status"))
        self.bad("the plan is not approved", "slice", "S1", "in-progress")
        approved = run("approve")
        self.assertEqual(approved.returncode, 0, approved.stderr)
        self.good("slice", "S1", "in-progress")
        # Implementation changes files; the scope skill's read-only rule ended at approval.
        self.change_source()
        checked = run("check")
        self.assertEqual(checked.returncode, 0, checked.stderr)
        self.assertIn("finish S1", self.good("status"))


class ReadinessTest(OrchestrateCase):
    def test_no_slice_starts_before_approval(self) -> None:
        self.write_plan(plan(status="draft"))
        self.bad("the plan is not approved; the developer approves it through the scope skill", "slice", "S1", "in-progress")
        self.assertEqual(self.fields("S1")["status"], "planned")
        self.write_plan(plan(decision(1) + decision(2, "P1", status="invalidated")))
        self.bad("P2 is not accepted; settle it through the scope skill", "slice", "S1", "in-progress")

    def test_slices_wait_for_the_ledger(self) -> None:
        self.write_plan(plan(decision(1, ledger="yes")))
        self.assertIn("next: record P1 in docs/decisions.md", self.good("status"))
        self.bad("P1 is not yet recorded in docs/decisions.md", "slice", "S1", "in-progress")
        self.write_plan(plan(decision(1, ledger="D-0099")))
        self.bad("P1 names D-0099, which is not in docs/decisions.md", "slice", "S1", "in-progress")
        self.write_plan(plan(decision(1, ledger="D-0004")))
        self.good("slice", "S1", "in-progress")


class SliceTest(OrchestrateCase):
    def setUp(self) -> None:
        super().setUp()
        self.write_plan(plan())

    def test_full_slice_lifecycle_is_gated_by_verify_and_publish(self) -> None:
        self.bad("S2 is in-progress but it depends on S1", "slice", "S2", "in-progress")
        self.bad("it cannot move to verified", "slice", "S1", "verified", code=3)
        out = self.good("slice", "S1", "in-progress")
        task = (self.project / ".orchestrate" / "work" / self.slug / "S1-task.md").read_text()
        self.assertIn("task statement for verification: .orchestrate/work/toolbar-constant/S1-task.md", out)
        self.assertIn("- The toolbar constant equals 1.", task)
        self.assertIn("### P1: Decision 1", task)
        self.assertIn("**Recommendation:** Do it.", task)
        self.assertNotIn("### S2", task)
        self.assertEqual(self.git("status", "--porcelain").strip(), "")

        self.bad("the verify verdict is missing", "slice", "S1", "verified", code=3)
        self.verified_change()
        self.good("slice", "S1", "verified")
        self.assertIn("run the publish skill for S1", self.good("status"))

        self.bad("no clean publish result", "slice", "S1", "published", code=3)
        self.ok("start")
        self.add_evidence()
        (self.pub_dir / "description.md").write_text(DESCRIPTION)
        self.commit()
        self.ok("open", "--title", "Add toolbar constant")
        self.good("slice", "S1", "published")
        fields = self.fields("S1")
        self.assertEqual((fields["status"], fields["branch"], fields["pr"]), ("published", "toolbar", "https://github.com/acme/tilekit/pull/42"))
        self.assertIn("start S2", self.good("status"))

        # Review feedback sends a published slice back.
        self.good("slice", "S1", "in-progress")

    def test_verified_requires_a_pass_for_the_current_code(self) -> None:
        self.good("slice", "S1", "in-progress")
        self.verified_change()
        (self.project / "src" / "ui" / "toolbar.ts").write_text("export const toolbar = 2;\n")
        self.bad("describes different code", "slice", "S1", "verified", code=3)
        (self.project / "src" / "ui" / "toolbar.ts").write_text("export const toolbar = 1;\n")
        self.review("tests", "failed", [{"severity": "blocking", "basis": "regression", "summary": "x", "evidence": "y"}])
        self.verify("report")
        self.bad("the verify verdict is fail", "slice", "S1", "verified", code=3)

    def test_unknown_slice_and_status(self) -> None:
        self.bad("S9 is not a slice in this plan", "slice", "S9", "in-progress", code=3)
        self.write_plan(plan(slices=slice_(1, status="started")))
        self.bad("S1 has status 'started'", "slice", "S1", "in-progress", code=3)


class SizeAndBacklogTest(OrchestrateCase):
    def test_size_budget(self) -> None:
        (self.project / "src" / "ui" / "big.ts").write_text("export const x = 1;\n" * 401)
        (self.project / "package-lock.json").write_text("{}\n" * 5000)
        result = self.orch("size")
        self.assertEqual(result.returncode, 1)
        self.assertIn("401 changed line(s) against HEAD; budget 400", result.stdout)
        self.assertIn("split the slice", result.stderr)
        (self.project / "src" / "ui" / "big.ts").write_text("export const x = 1;\n" * 400)
        self.good("size")

    def test_backlog_does_not_count_toward_the_budget(self) -> None:
        (self.project / "docs" / "backlog.md").write_text("entry\n" * 500)
        (self.project / "src" / "ui" / "small.ts").write_text("export const x = 1;\n" * 10)
        self.assertIn("10 changed line(s)", self.good("size"))

    def test_log_touches_nothing_tracked_and_sync_numbers_entries(self) -> None:
        before = orchestrate.candidate(self.project)
        # No plan is needed to defer a finding.
        self.good("log", "--kind", "optimization", "--importance", "low", "--title", "Cache tile counts", "--note", "Recomputed per frame.")
        self.write_plan(plan())
        self.good("log", "--kind", "design-flaw", "--importance", "high", "--title", "Retry has no upper bound",
                  "--where", "src/render/index.ts:1", "--slice", "S1", "--note", "A dead server blocks the queue. Not needed now.")
        self.assertEqual(orchestrate.candidate(self.project), before)
        self.assertEqual(self.git("status", "--porcelain").strip(), "")
        self.assertIn("deferred findings not yet in docs/backlog.md: 2", self.good("status"))

        self.good("backlog-sync")
        backlog = (self.project / "docs" / "backlog.md").read_text()
        self.assertIn("## B-0001: Cache tile counts", backlog)
        self.assertIn("- Found in: unplanned work", backlog)
        self.assertIn("## B-0002: Retry has no upper bound", backlog)
        self.assertIn("- Found in: toolbar-constant S1", backlog)
        self.assertIn("nothing to sync", self.good("backlog-sync"))
        self.good("log", "--kind", "test-gap", "--importance", "medium", "--title", "No test for dispose", "--note", "Untested.")
        self.good("backlog-sync")
        self.assertIn("## B-0003: No test for dispose", (self.project / "docs" / "backlog.md").read_text())
        # The project's own check still accepts the tree with a backlog in it.
        self.assertEqual(subprocess.run([sys.executable, ".orchestrate/scaffold.py", "check"], cwd=self.project, capture_output=True).returncode, 0)

    def test_findings_outlive_the_plan_and_ship_with_the_next_slice(self) -> None:
        self.write_plan(plan(slices=slice_(1, status="published")))
        self.good("log", "--kind", "follow-up", "--importance", "low", "--title", "Late finding", "--note", "Seen after verification.")
        out = self.good("status")
        self.assertIn("next: done: every slice is published", out)
        self.assertIn("1 deferred finding(s) stay in the inbox and ship with the next slice in this project", out)
        # A later piece of work picks it up.
        self.slug = "next-work"
        self.write_plan(plan())
        self.assertIn("deferred findings not yet in docs/backlog.md: 1", self.good("status"))
        self.good("backlog-sync")
        self.assertIn("- Found in: toolbar-constant", (self.project / "docs" / "backlog.md").read_text())

    def test_log_rejects_unknown_kind(self) -> None:
        result = self.orch("log", "--kind", "idea", "--importance", "high", "--title", "t", "--note", "n")
        self.assertEqual(result.returncode, 2)


class ShippedOrchestrateContentTest(OrchestrateCase):
    def test_tool_version_follows_release(self) -> None:
        release = json.loads((ROOT / "release.json").read_text())
        self.assertEqual(orchestrate.VERSION, release["packages"][0]["version"])

    def test_hash_matches_the_other_skills(self) -> None:
        from test_publish_script import publish
        self.change_source()
        self.assertEqual(orchestrate.candidate(self.project), publish.candidate(self.project))

    def test_planning_is_not_duplicated_here(self) -> None:
        self.assertFalse((SKILL / "assets").exists())
        text = (SKILL / "SKILL.md").read_text()
        self.assertIn("invoke the scope skill", text)
        for command in ("start", "approve", "invalidate", "check"):
            self.assertEqual(self.orch(command).returncode, 2, command)


if __name__ == "__main__":
    import unittest

    unittest.main()
