"""Deterministic checks for skills/scope/scripts/scope.py."""

from __future__ import annotations

import json
import re
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from test_scaffold_script import ROOT
from test_verify_script import VerifyCase

SKILL = ROOT / "skills" / "scope"
SCRIPT = SKILL / "scripts" / "scope.py"

sys.path.insert(0, str(SCRIPT.parent))
import scope


def decision(number: int, depends: str = "none", status: str = "proposed", ledger: str = "no", body: str | None = None) -> str:
    body = body if body is not None else "**Recommendation:** Do it.\n\n<details><summary>Alternatives considered</summary>\n\n- Other: lost.\n\n</details>"
    return f"### P{number}: Decision {number}\n\n- Status: {status}\n- Depends on: {depends}\n- Decided by: agent\n- Ledger: {ledger}\n\n{body}\n\n"


def slice_(number: int, depends: str = "none", decisions: str = "P1", size: str = "~120", status: str = "planned", body: str = "Acceptance:\n\n- The toolbar constant equals 1.",
           reversibility: str | None = "two-way", files: str | None = None, undo: str | None = "Revert the pull request.", extra: str = "") -> str:
    files = f"src/ui/slice{number}.ts" if files is None else files
    fields = f"- Status: {status}\n- Depends on: {depends}\n- Decisions: {decisions}\n- Size: {size}\n"
    fields += f"- Reversibility: {reversibility}\n" if reversibility else ""
    tail = (f"Files: {files}\n\n" if files else "") + (f"Undo: {undo}\n\n" if undo else "") + extra
    return f"### S{number}: Slice {number}\n\n{fields}\n{body}\n\n{tail}"


def plan(decisions: str | None = None, slices: str | None = None, status: str = "draft") -> str:
    decisions = decisions if decisions is not None else decision(1) + decision(2, "P1") + decision(3, "P2") + decision(4, "P1")
    if slices is None:
        slices = slice_(1, decisions="P1, P4") + slice_(2, "S1", "P3") if "### P4" in decisions else slice_(1)
    return (f"# Plan: Toolbar\n\n- Status: {status}\n- Created: 2026-12-11\n- Approved: no\n\n## Goal\n\nA toolbar.\n\n## Context\n\nRequest: a toolbar.\n\n"
            f"## Decisions\n\n{decisions}## Slices\n\n{slices}## Out of scope\n\nNothing.\n")


def write_challenge(plan_file: Path, findings: list | None = None, **extra) -> Path:
    """Stands in for the fresh subagent that challenges the acceptance criteria."""
    result = {"schema": scope.CHALLENGE_SCHEMA, "slices_hash": scope.Plan(plan_file).slices_hash(), "independence": "subagent",
              "findings": findings or [], **extra}
    path = plan_file.with_suffix(".challenge.json")
    path.write_text(json.dumps(result))
    return path


class ScopeCase(VerifyCase):
    slug = "toolbar-constant"

    def write(self, text: str) -> None:
        """Write the plan and record a clean challenge of its slices."""
        self.plan_file.write_text(text)
        write_challenge(self.plan_file)

    def scope(self, *args: str) -> subprocess.CompletedProcess:
        return subprocess.run([sys.executable, str(SCRIPT), *args, "--root", str(self.project)], capture_output=True, text=True)

    def write_text(self, text: str) -> Path:
        path = self.project / "draft-plan.md"
        path.write_text(text)
        return path

    def good(self, *args: str) -> str:
        result = self.scope(*args)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        return result.stdout

    def bad(self, needle: str, *args: str, code: int = 1) -> None:
        result = self.scope(*args)
        self.assertEqual(result.returncode, code, result.stdout + result.stderr)
        self.assertIn(needle, result.stderr)

    def open_plan(self, text: str | None = None) -> Path:
        self.good("start", "Toolbar constant")
        self.plan_file = self.project / ".claude" / "plans" / f"{self.slug}.md"
        if text is not None:
            self.write(text)
        return self.plan_file

    def statuses(self) -> dict[str, str]:
        return {i: item["fields"]["status"] for i, item in scope.Plan(self.plan_file).items.items()}


class StartTest(ScopeCase):
    def test_plan_lives_under_dot_claude_and_is_invisible_to_git(self) -> None:
        out = self.good("start", "Toolbar constant")
        self.assertIn("plan: .claude/plans/toolbar-constant.md", out)
        text = (self.project / ".claude" / "plans" / "toolbar-constant.md").read_text()
        self.assertIn("# Plan: Toolbar constant", text)
        self.assertRegex(text, r"- Created: \d{4}-\d{2}-\d{2}")
        self.assertEqual(self.git("status", "--porcelain").strip(), "")
        self.assertIn("replace every {{ }} placeholder", out)
        self.bad("already exists", "start", "Toolbar constant", code=3)

    def test_list_and_status_walk_the_steps(self) -> None:
        self.assertIn("no plans", self.good("list"))
        self.bad("no plan is open", "status", code=3)
        self.open_plan(plan(decision(1, status="needs-input", body="**Question:** Which?")))
        self.assertIn("the developer must answer P1", self.good("status"))
        self.plan_file.write_text(plan())
        self.assertIn("run 'challenge'", self.good("status"))
        self.write(plan())
        self.assertIn("wait for the developer's approval", self.good("status"))
        self.good("approve")
        self.assertIn("hand the plan to the orchestrate skill", self.good("status"))
        self.assertIn("* toolbar-constant  [approved]  0/2 slice(s) published", self.good("list"))

    def test_works_without_scaffold_but_not_with_ledger_decisions(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            subprocess.run(["git", "init", "-q", tmp], check=True)
            run = lambda *a: subprocess.run([sys.executable, str(SCRIPT), *a, "--root", tmp], capture_output=True, text=True)
            self.assertEqual(run("start", "Small fix").returncode, 0)
            path = Path(tmp) / ".claude" / "plans" / "small-fix.md"
            path.write_text(plan(decisions="", slices=slice_(1, decisions="none")))
            write_challenge(path)
            self.assertEqual(run("approve").returncode, 0, run("check").stderr)
            path.write_text(plan(decision(1, ledger="yes")))
            self.assertIn("this project has no docs/decisions.md", run("check").stderr)


class CheckTest(ScopeCase):
    def check(self, text: str, needle: str) -> None:
        self.plan_file.write_text(text)
        self.bad(needle, "check")

    def test_rules(self) -> None:
        self.open_plan(plan())
        self.assertIn("ok: 4 decision(s), 2 slice(s); no project file changed", self.good("check"))
        self.check((SKILL / "assets" / "plan.md").read_text(), "template placeholders")
        self.check(plan().replace("## Context", "## Background"), "section '## Context' is missing")
        self.check(plan().replace("- Approved: no\n", ""), "the header is missing '- Approved:'")
        self.check(plan(decision(1) + decision(3, "P1")), "found P3 where P2 belongs")
        self.check(plan(decision(1, "P2") + decision(2)), "dependencies point upward only")
        self.check(plan(decision(1, body="Maybe A or B.")), "P1 has no 'Recommendation'")
        self.check(plan(decision(1, body="**Recommendation:** Do it.")), "no collapsed 'Alternatives considered'")
        self.check(plan(decision(1, status="needs-input", body="Hmm.")), "needs input but states no 'Question'")
        self.check(plan(decision(1, ledger="yes (D-0004)")), "such as 'D-0012'; got 'yes (D-0004)'")
        self.check(plan(decision(1, ledger="D-0099")), "D-0099, which is not in docs/decisions.md")
        self.check(plan(decision(1, status="invalidated") + decision(2, "P1")), "P2 rests on P1, which is invalidated")
        self.check(plan(slices=""), "the plan has no slices")
        self.check(plan(slices=slice_(1, size="~900")), "estimated at 900 lines; split it")
        self.check(plan(slices=slice_(1, body="It works.")), "S1 has no 'Acceptance' criteria")
        self.check(plan(slices=slice_(1, decisions="P9")), "S1 cites P9")
        self.check(plan(status="approved"), "the plan is approved but P1, P2, P3, P4 is not accepted")

    def test_zero_decisions_and_justified_oversize_are_valid(self) -> None:
        self.open_plan(plan(decisions="", slices=slice_(1, decisions="none")))
        self.assertIn("ok: 0 decision(s), 1 slice(s)", self.good("check"))
        self.write(plan(slices=slice_(1, size="~900").replace("- Size: ~900", "- Size: ~900\n- Oversize reason: schema and migration cannot ship apart")))
        self.good("check")

    def test_filled_template_is_valid(self) -> None:
        self.open_plan()
        text = self.plan_file.read_text()
        text = re.sub(r"- Ledger: \{\{.*?\}\}", "- Ledger: no", text)
        text = re.sub(r"- Size: ~\{\{.*?\}\}", "- Size: ~100", text)
        text = re.sub(r"- Decisions: \{\{.*?\}\}", "- Decisions: P1", text)
        text = re.sub(r"- Reversibility: \{\{.*?\}\}", "- Reversibility: two-way", text)
        self.write(re.sub(r"\{\{.*?\}\}", "text", text))
        self.good("check")


class SliceRulesTest(ScopeCase):
    def check(self, text: str, needle: str) -> None:
        self.plan_file.write_text(text)
        self.bad(needle, "check")

    def test_every_slice_names_files_reversibility_and_undo(self) -> None:
        self.open_plan(plan())
        self.check(plan(slices=slice_(1, files="")), "S1 names no 'Files:'")
        self.check(plan(slices=slice_(1, reversibility=None)), "S1 needs a 'Reversibility' field of two-way or one-way")
        self.check(plan(slices=slice_(1, reversibility="mostly")), "S1 needs a 'Reversibility' field")
        self.check(plan(slices=slice_(1, undo=None)), "S1 has no 'Undo:' line")
        parsed = scope.Plan(self.plan_file)
        self.assertEqual(parsed.files(parsed.items["S1"]), ["src/ui/slice1.ts"])
        self.plan_file.write_text(plan(slices=slice_(1, files="\n\n- `src/ui/a.ts` (new)\n- ./src/ui/b.ts\n\nNotes: none.")))
        parsed = scope.Plan(self.plan_file)
        self.assertEqual(parsed.files(parsed.items["S1"]), ["src/ui/a.ts", "src/ui/b.ts"])

    def test_one_way_slice_needs_a_decision_the_developer_made(self) -> None:
        self.open_plan(plan())
        one_way = slice_(1, reversibility="one-way", undo="The dropped column cannot be restored.")
        self.check(plan(decision(1), one_way), "S1 is one-way and cites no decision the developer made")
        self.write(plan(decision(1).replace("- Decided by: agent", "- Decided by: human (tester)"), one_way))
        self.good("check")

    def test_a_slice_across_modules_states_the_interface_first(self) -> None:
        self.open_plan(plan())
        crossing = slice_(1, files="src/ui/toolbar.ts, src/bus/topics.ts")
        self.check(plan(decision(1), crossing), "S1 crosses modules (bus, ui) and states no 'Interface:'")
        self.write(plan(decision(1), slice_(1, files="src/ui/toolbar.ts, src/bus/topics.ts", extra="Interface: `ZoomRequested { level: number }` on the bus.\n\n")))
        self.good("check")
        self.write(plan(decision(1), slice_(1, files="src/ui/toolbar.ts, src/ui/index.ts, docs/architecture.md")))
        self.good("check")

    def test_slices_cite_features_once_the_project_has_a_feature_map(self) -> None:
        self.open_plan(plan(decision(1)))
        self.good("check")
        (self.project / "docs" / "features.md").write_text(
            "# Features\n\n| Feature | Journey | What the user can do |\n|---|---|---|\n| Zoom to a level | zoom-to-level | Jump to a zoom level. |\n")
        self.good("rebaseline")
        self.bad("S1 needs a 'Features' field", "check")
        with_features = lambda value: plan(decision(1), slice_(1).replace("- Size: ~120\n", f"- Size: ~120\n- Features: {value}\n"))
        self.check(with_features("Tilt the map"), "S1 cites feature 'Tilt the map', which is not in docs/features.md")
        self.write(with_features("zoom to a level"))
        self.good("check")
        self.write(with_features("none"))
        self.good("check")

    def test_a_behavior_model_is_a_state_diagram(self) -> None:
        self.open_plan(plan())
        self.check(plan(decision(1), slice_(1, extra="Behavior:\n\nIt opens, then closes.\n\n")), "S1 has 'Behavior:' without a ```mermaid stateDiagram block")
        diagram = "Behavior:\n\n```mermaid\nstateDiagram-v2\n  [*] --> Closed\n  Closed --> Open: click\n```\n\n"
        self.write(plan(decision(1), slice_(1, extra=diagram)))
        self.good("check")


class ChainNoteTest(ScopeCase):
    def note(self, *slices: str) -> str:
        self.good("start", "Toolbar constant")
        self.plan_file = self.project / ".claude" / "plans" / f"{self.slug}.md"
        self.write(plan(decision(1), "".join(slices)))
        result = self.scope("check")
        self.assertEqual(result.returncode, 0, result.stderr)
        return result.stderr

    def test_one_long_chain_gets_a_note_with_the_links_that_share_no_files(self) -> None:
        note = self.note(slice_(1), slice_(2, "S1", files="src/ui"), slice_(3, "S2", files="docs/guide.md"))
        self.assertIn("S1 > S2 > S3 is one chain with 100% of the estimated lines", note)
        self.assertIn("look at them first: S3 on S2.", note)

    def test_a_plan_that_can_run_in_parallel_gets_none(self) -> None:
        self.assertNotIn("one chain", self.note(slice_(1), slice_(2, "S1"), slice_(3, "S1"), slice_(4, "S1")))

    def test_two_slices_get_none(self) -> None:
        self.assertNotIn("one chain", self.note(slice_(1), slice_(2, "S1")))


class ChallengeTest(ScopeCase):
    def test_approval_waits_for_a_challenge_of_the_current_slices(self) -> None:
        self.good("start", "Toolbar constant")
        self.plan_file = self.project / ".claude" / "plans" / f"{self.slug}.md"
        self.plan_file.write_text(plan())
        self.bad("the acceptance criteria have not been challenged", "check")
        self.bad("the acceptance criteria have not been challenged", "approve")
        out = self.good("challenge")
        extract = self.plan_file.with_suffix(".slices.md")
        self.assertIn("slices: .claude/plans/toolbar-constant.slices.md", out)
        self.assertIn(f"slices_hash: {scope.Plan(self.plan_file).slices_hash()}", out)
        self.assertIn("result: .claude/plans/toolbar-constant.challenge.json", out)
        text = extract.read_text()
        self.assertIn("- The toolbar constant equals 1.", text)
        self.assertNotIn("Recommendation", text)   # the challenger sees the slices, not the reasoning behind them
        self.assertNotIn("- Status:", text)
        self.assertEqual(self.git("status", "--porcelain").strip(), "")
        write_challenge(self.plan_file)
        self.good("check")
        self.plan_file.write_text(plan().replace("equals 1.", "equals 2."))
        self.bad("the slices changed since their criteria were challenged", "approve")

    def test_criteria_that_move_unchanged_stay_challenged(self) -> None:
        self.good("start", "Toolbar constant")
        self.plan_file = self.project / ".claude" / "plans" / f"{self.slug}.md"
        self.plan_file.write_text(plan())
        self.good("challenge")
        write_challenge(self.plan_file)
        self.good("check")
        # A new estimate and a new title change the extract, and no criterion.
        moved = plan().replace("### S1: Slice 1", "### S1: The first half").replace("- Size: ~120", "- Size: ~90", 1)
        self.assertNotEqual(moved, plan())
        self.plan_file.write_text(moved)
        self.good("check")
        self.good("approve")
        # A reworded criterion is a new criterion.
        self.plan_file.write_text(moved.replace("equals 1.", "equals 2."))
        self.bad("1 criterion or criteria are new or reworded", "check")

    def test_check_says_when_a_slice_has_many_criteria(self) -> None:
        many = plan().replace("- The toolbar constant equals 1.", "\n".join(f"- The toolbar constant {n} equals {n}." for n in range(9)), 1)
        self.open_plan(many)
        result = self.scope("check")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("note: S1 has 9 acceptance criteria", result.stderr)

    def test_the_smallest_plan_needs_no_challenge(self) -> None:
        small = plan("", slice_(1, decisions="none", size="~12"))
        self.good("start", "Toolbar constant")
        self.plan_file = self.project / ".claude" / "plans" / f"{self.slug}.md"
        self.plan_file.write_text(small)
        self.assertIn("ok: 0 decision(s), 1 slice(s)", self.good("check"))
        self.assertNotIn("challenge", self.good("status"))
        self.assertIn("'approve' does not require a challenge", self.good("challenge"))
        finding = {"slice": "S1", "criterion": "The toolbar constant equals 1.", "problem": scope.CHALLENGE_PROBLEMS[0], "note": "Passes with a hard-coded export."}
        write_challenge(self.plan_file, [finding])
        self.bad("findings[0] on S1 is unanswered", "approve")    # a challenge that was run still counts
        self.plan_file.with_suffix(".challenge.json").unlink()
        self.good("approve")
        approved = [json.loads(line) for line in (self.project / ".orchestrate/history/events.jsonl").read_text().splitlines()][-1]
        self.assertEqual((approved["event"], approved["challenge_independence"]), ("plan-approved", "not-required"))

    def test_size_decisions_reversibility_and_a_second_slice_each_bring_the_challenge_back(self) -> None:
        human = decision(1).replace("Decided by: agent", "Decided by: human")
        for text in (plan("", slice_(1, decisions="none", size="~81")),
                     plan(decision(1), slice_(1, size="~12")),
                     plan(human, slice_(1, size="~12", reversibility="one-way", undo="The dropped column cannot be restored; it is unused.")),
                     plan("", slice_(1, decisions="none", size="~12") + slice_(2, "S1", "none", size="~12"))):
            self.assertTrue(scope.challenge_required(scope.Plan(self.write_text(text))), text)

    def test_implementation_progress_does_not_reopen_the_challenge(self) -> None:
        self.open_plan(plan())
        before = scope.Plan(self.plan_file).slices_hash()
        self.good("approve")
        text = self.plan_file.read_text().replace("- Status: planned", "- Status: published\n- Branch: toolbar\n- PR: https://example.invalid/pull/1", 1)
        self.plan_file.write_text(text)
        self.assertEqual(scope.Plan(self.plan_file).slices_hash(), before)
        self.good("check")

    def test_every_finding_is_answered_before_approval(self) -> None:
        self.open_plan(plan())
        finding = {"slice": "S1", "criterion": "The toolbar constant equals 1.", "problem": scope.CHALLENGE_PROBLEMS[0], "note": "Passes with a hard-coded export."}
        write_challenge(self.plan_file, [finding])
        self.bad("findings[0] on S1 is unanswered", "approve")
        write_challenge(self.plan_file, [{**finding, "response": "Stands: the constant is the whole feature in this slice."}])
        self.good("approve")

    def test_malformed_results_never_count(self) -> None:
        self.open_plan(plan())
        path = self.plan_file.with_suffix(".challenge.json")
        path.write_text("{")
        self.bad("is not valid JSON", "check")
        path.write_text(json.dumps({"schema": "other/v1"}))
        self.bad(f"must be an object with schema '{scope.CHALLENGE_SCHEMA}'", "check")
        write_challenge(self.plan_file, independence="me")
        self.bad("independence must be one of", "check")
        write_challenge(self.plan_file, [{"slice": "S9", "criterion": "", "problem": "vague", "note": "n", "response": "r"}])
        result = self.scope("check")
        for needle in ("findings[0].slice must name a slice in this plan", "findings[0].problem must be one of", "findings[0].criterion is required"):
            self.assertIn(needle, result.stderr)
        data = json.loads(path.read_text())
        data["findings"] = None
        path.write_text(json.dumps(data))
        self.bad("findings must be a list", "check")

    def test_approval_and_changes_are_recorded_in_the_history(self) -> None:
        self.open_plan(plan())
        self.good("approve")
        self.good("invalidate", "P2")
        history = self.project / ".orchestrate" / "history" / "events.jsonl"
        events = [json.loads(line) for line in history.read_text().splitlines()]
        self.assertEqual([e["event"] for e in events], ["plan-approved", "plan-invalidated"])
        self.assertEqual({e["tool"] for e in events}, {"scope"})
        self.assertEqual(events[0]["plan"], self.slug)


class ReadOnlyTest(ScopeCase):
    def test_changing_a_project_file_blocks_approval(self) -> None:
        self.open_plan(plan())
        (self.project / "src" / "ui" / "toolbar.ts").write_text("export const toolbar = 1;\n")
        self.bad("project files changed while scoping (src/ui/toolbar.ts); scoping is read-only", "check")
        self.bad("scoping is read-only", "approve")
        self.assertEqual(scope.Plan(self.plan_file).fields["status"], "draft")
        # The developer made the change: accept the new baseline.
        self.good("rebaseline")
        self.good("approve")

    def test_modifying_and_deleting_tracked_files_is_detected(self) -> None:
        self.open_plan(plan())
        (self.project / "docs" / "architecture.md").write_text("# Changed\n")
        (self.project / "src" / "bus" / "index.ts").unlink()
        result = self.scope("check")
        self.assertIn("docs/architecture.md", result.stderr)
        self.assertIn("src/bus/index.ts", result.stderr)


class CascadeAndApprovalTest(ScopeCase):
    def test_approve_accepts_defaults_and_stamps_the_plan(self) -> None:
        self.open_plan(plan(decision(1, ledger="yes") + decision(2, "P1")))
        out = self.good("approve")
        self.assertIn("to be recorded in docs/decisions.md by the orchestrate skill before the first slice starts: P1", out)
        fields = scope.Plan(self.plan_file).fields
        self.assertEqual(fields["status"], "approved")
        self.assertRegex(fields["approved"], r"\d{4}-\d{2}-\d{2}")
        self.assertEqual({v for k, v in self.statuses().items() if k.startswith("P")}, {"accepted"})
        self.good("check")

    def test_sidecar_is_not_a_file_a_linter_would_pick_up(self) -> None:
        self.open_plan(plan())
        names = sorted(p.name for p in self.plan_file.parent.iterdir())
        self.assertEqual(names, [".current", ".gitignore", "toolbar-constant.baseline", "toolbar-constant.challenge.json", "toolbar-constant.md"])

    def test_read_only_rule_ends_at_approval(self) -> None:
        self.open_plan(plan())
        self.good("approve")
        (self.project / "src" / "ui" / "toolbar.ts").write_text("export const toolbar = 1;\n")  # a slice was built
        self.assertIn("approved, implementation may change files", self.good("check"))
        self.assertIn("approved: hand the plan to the orchestrate skill", self.good("status"))
        self.assertIn("already approved", self.good("approve"))

    def test_approve_refuses_open_questions(self) -> None:
        self.open_plan(plan(decision(1, status="needs-input", body="**Question:** Which?")))
        self.bad("P1 must be settled", "approve")

    def test_change_invalidates_only_what_rests_on_it_and_reopens_the_plan(self) -> None:
        self.open_plan(plan())
        self.good("approve")
        out = self.good("invalidate", "P2")
        statuses = self.statuses()
        self.assertEqual([statuses[p] for p in ("P1", "P2", "P3", "P4")], ["accepted", "accepted", "invalidated", "accepted"])
        self.assertIn("Decisions above it are untouched", out)
        self.assertIn("S2: Slice 2", out)
        self.assertNotIn("S1: Slice 1", out)
        self.assertIn("the plan is a draft again", out)
        self.assertEqual(scope.Plan(self.plan_file).fields["status"], "draft")
        self.assertIn("re-evaluate P3", self.good("status"))
        self.bad("P3 must be settled", "approve")

    def test_revising_an_approved_plan_after_implementation_started(self) -> None:
        self.open_plan(plan())
        self.good("approve")
        (self.project / "src" / "ui" / "toolbar.ts").write_text("export const toolbar = 1;\n")  # a slice was built
        self.good("invalidate", "P2")
        text = self.plan_file.read_text()
        head, tail = text.split("### P3:", 1)
        self.plan_file.write_text(head + "### P3:" + tail.replace("- Status: invalidated", "- Status: proposed", 1))
        self.good("check")
        self.good("approve")

    def test_reevaluation_is_top_down(self) -> None:
        self.open_plan(plan(decision(1) + decision(2, "P1") + decision(3, "P2") + decision(4, "P3")))
        self.good("invalidate", "P1")
        self.assertEqual([self.statuses()[p] for p in ("P1", "P2", "P3", "P4")], ["proposed", "invalidated", "invalidated", "invalidated"])
        text = self.plan_file.read_text()
        head, tail = text.split("### P3:", 1)
        self.plan_file.write_text(head + "### P3:" + tail.replace("- Status: invalidated", "- Status: proposed", 1))
        self.bad("P3 rests on P2, which is invalidated; re-evaluate top-down, P2 first", "check")

    def test_invalidate_warns_about_started_slices(self) -> None:
        self.open_plan(plan(decision(1), slice_(1, status="in-progress")))
        self.assertIn("S1: Slice 1 - already in-progress", self.good("invalidate", "P1"))


class HashTest(ScopeCase):
    def test_manifest_matches_the_verify_skill(self) -> None:
        from test_verify_script import verify
        self.change_source()
        self.assertEqual(scope.manifest(self.project), verify.manifest(self.project))


class ShippedScopeContentTest(unittest.TestCase):
    def test_tool_version_follows_release(self) -> None:
        release = json.loads((ROOT / "release.json").read_text())
        self.assertEqual(scope.VERSION, release["packages"][0]["version"])

    def test_template_has_every_required_section_and_header_field(self) -> None:
        template = (SKILL / "assets" / "plan.md").read_text()
        for section in scope.REQUIRED_SECTIONS:
            self.assertIn(f"\n{section}\n", template)
        for field in ("- Status: draft", "- Created: {{ created }}", "- Approved: no"):
            self.assertIn(field, template)


if __name__ == "__main__":
    unittest.main()
