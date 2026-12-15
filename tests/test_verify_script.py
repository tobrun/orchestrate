"""Deterministic checks for skills/verify/scripts/verify.py.

The verdict logic is exercised in both directions: it passes a sound candidate and
refuses to pass on a failed gate, a blocking finding, a missing review, or stale evidence.
"""

from __future__ import annotations

import json
import subprocess
import sys
import tempfile
from pathlib import Path

from test_scaffold_script import ROOT, ProjectCase

SKILL = ROOT / "skills" / "verify"
SCRIPT = SKILL / "scripts" / "verify.py"

sys.path.insert(0, str(SCRIPT.parent))
import verify

NEW_DECISION = """
## D-0005: The ui may read render state directly

- Status: accepted
- Date: 2026-12-12
- Decided by: human (tester)
- Depends on: D-0003
- Supersedes: none
- Enforced by: architecture.json
"""


class VerifyCase(ProjectCase):
    def setUp(self) -> None:
        super().setUp()
        self.assertEqual(self.mark().returncode, 0)
        self.git("init", "-q", "-b", "main")
        self.git("add", "-A")
        self.git("-c", "user.name=t", "-c", "user.email=t@example.invalid", "commit", "-q", "-m", "scaffold")
        self.run_dir = self.project / ".orchestrate" / "verify"

    def git(self, *args: str) -> str:
        result = subprocess.run(["git", *args], cwd=self.project, capture_output=True, text=True)
        self.assertEqual(result.returncode, 0, result.stderr)
        return result.stdout

    def verify(self, *args: str) -> subprocess.CompletedProcess:
        return subprocess.run([sys.executable, str(SCRIPT), *args, "--root", str(self.project)], capture_output=True, text=True)

    def change_source(self) -> None:
        (self.project / "src" / "ui" / "toolbar.ts").write_text("export const toolbar = 1;\n")

    def start(self, *args: str, review: str = "full") -> dict:
        result = self.verify("start", "--task-text", "Add a toolbar constant to ui.", "--review", review, *args)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        return json.loads((self.run_dir / "run.json").read_text())

    def review(self, name: str, status: str = "passed", findings: list | None = None, **extra) -> None:
        data = {"schema": "orchestrate-verify-review/v1", "reviewer": name, "status": status, "independence": "subagent",
                "summary": f"{name} review", "checked": ["read the diff", "ran the tests"], "findings": findings or [],
                "friction": "", **extra}
        (self.run_dir / "reviews" / f"{name}.json").write_text(json.dumps(data))

    def all_reviews(self) -> None:
        for name in json.loads((self.run_dir / "run.json").read_text())["required_reviewers"]:
            self.review(name)

    def report(self, expected_exit: int) -> tuple[dict, str]:
        result = self.verify("report")
        self.assertEqual(result.returncode, expected_exit, result.stdout + result.stderr)
        return json.loads((self.run_dir / "report.json").read_text()), result.stdout


class StartTest(VerifyCase):
    def test_unscaffolded_project_is_blocked(self) -> None:
        (self.project / ".orchestrate" / "scaffold.json").unlink()
        result = self.verify("start")
        self.assertEqual(result.returncode, 3)
        self.assertIn("not scaffolded; run the scaffold skill first", result.stderr)
        self.assertFalse(self.run_dir.exists())

    def test_clean_tree_on_default_branch_has_nothing_to_verify(self) -> None:
        result = self.verify("start")
        self.assertEqual(result.returncode, 3)
        self.assertIn("nothing to verify", result.stderr)

    def test_run_record_pins_the_change(self) -> None:
        self.change_source()
        run = self.start()
        self.assertEqual(run["changed_files"], {"src/ui/toolbar.ts": "A"})
        self.assertEqual(run["changed_modules"], ["ui"])
        self.assertEqual(run["required_reviewers"], list(verify.REVIEWERS))
        self.assertEqual(run["commands"]["verify"], "true")
        self.assertEqual((self.run_dir / "task.md").read_text(), "Add a toolbar constant to ui.\n")
        # The run directory must not show up as a change to the project.
        self.assertEqual(self.git("status", "--porcelain").strip(), "?? src/ui/toolbar.ts")

    def test_small_low_risk_change_gets_one_combined_reviewer(self) -> None:
        self.change_source()
        run = self.start(review="auto")
        self.assertEqual(run["required_reviewers"], ["combined"])
        self.assertEqual(run["review_questions"], list(verify.REVIEWERS))
        self.assertEqual(run["changed_lines"], 1)
        self.assertTrue(run["review_mode"].startswith("combined: 1 changed lines"))
        self.assertEqual(self.verify("gates").returncode, 0)
        self.review("combined")
        self.assertEqual(self.report(0)[0]["verdict"], "pass")

    def test_size_and_risk_bring_back_one_reviewer_per_question(self) -> None:
        (self.project / "src" / "ui" / "big.ts").write_text("export const x = 1;\n" * (verify.COMBINED_MAX_LINES + 1))
        run = self.start(review="auto")
        self.assertEqual(run["required_reviewers"], list(verify.REVIEWERS))
        self.assertIn("81 changed lines, above 80", run["review_mode"])

        (self.project / "src" / "ui" / "big.ts").unlink()
        self.change_source()
        with (self.project / "docs" / "decisions.md").open("a") as ledger:
            ledger.write("\nA note.\n")
        run = self.start(review="auto")
        self.assertEqual(run["required_reviewers"], list(verify.REVIEWERS))
        self.assertIn("docs/decisions.md changed", run["review_mode"])

    def test_caller_can_ask_for_the_full_review(self) -> None:
        self.change_source()
        run = self.start(review="full")
        self.assertEqual(run["required_reviewers"], list(verify.REVIEWERS))
        self.assertEqual(run["review_mode"], "separate: requested by the caller")

    def test_small_docs_change_combines_only_the_questions_that_apply(self) -> None:
        (self.project / "docs" / "notes.md").write_text("# Notes\n")
        run = self.start(review="auto")
        self.assertEqual((run["required_reviewers"], run["review_questions"], run["not_applicable_reviewers"]),
                         (["combined"], ["spec", "decisions"], ["tests", "architecture"]))

    def test_docs_only_change_skips_source_reviewers(self) -> None:
        (self.project / "docs" / "notes.md").write_text("# Notes\n")
        run = self.start()
        self.assertEqual(run["required_reviewers"], ["spec", "decisions"])
        self.assertEqual(run["not_applicable_reviewers"], ["tests", "architecture"])

    def test_committed_branch_is_measured_from_the_merge_base(self) -> None:
        self.git("checkout", "-q", "-b", "feature")
        self.change_source()
        self.git("add", "-A")
        self.git("-c", "user.name=t", "-c", "user.email=t@example.invalid", "commit", "-q", "-m", "toolbar")
        run = self.start()
        self.assertEqual(run["base"], self.git("rev-parse", "main").strip())
        self.assertEqual(list(run["changed_files"]), ["src/ui/toolbar.ts"])

    def test_attention_flags_weakened_evidence(self) -> None:
        (self.project / "src" / "ui" / "ui.test.ts").write_text("test\n")
        self.git("add", "-A")
        self.git("-c", "user.name=t", "-c", "user.email=t@example.invalid", "commit", "-q", "-m", "test")
        (self.project / "src" / "ui" / "ui.test.ts").unlink()
        contract = self.contract()
        contract["modules"]["ui"]["may_depend_on"] = ["bus", "render"]
        contract["rules"] = []
        contract["ignore"] = ["src/ui/legacy/*"]
        self.write_contract(contract)
        attention = "\n".join(self.start()["attention"])
        self.assertIn("test or fixture deleted: src/ui/ui.test.ts", attention)
        self.assertIn("widened: ui may now depend on render", attention)
        self.assertIn("weakened: 1 rule(s) removed", attention)
        self.assertIn("widened: 1 ignore pattern(s) added", attention)


class GatesTest(VerifyCase):
    def gates(self, run: bool = True) -> dict:
        if run:
            self.verify("gates")
        return {g["name"]: g for g in json.loads((self.run_dir / "gates.json").read_text())["gates"]}

    def set_verify_command(self, command: str) -> None:
        self.edit(".orchestrate/scaffold.json", '"verify": "true"', f'"verify": {json.dumps(command)}')
        self.edit("AGENTS.md", "Run `true`", f"Run `{command}`")

    def test_passing_gates(self) -> None:
        self.change_source()
        self.start()
        result = self.verify("gates")
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        gates = json.loads((self.run_dir / "gates.json").read_text())["gates"]
        self.assertEqual([g["status"] for g in gates], ["passed"] * 5)

    def test_failing_gate_keeps_its_log(self) -> None:
        self.set_verify_command("echo boom; exit 7")
        self.start()
        result = self.verify("gates")
        self.assertEqual(result.returncode, 1)
        gate = self.gates()["verify"]
        self.assertEqual((gate["status"], gate["detail"]), ("failed", "exit 7"))
        self.assertIn("boom", (self.run_dir / "verify.log").read_text())

    def test_timeout_is_blocked_not_passed(self) -> None:
        self.set_verify_command("sleep 5")
        self.start()
        result = self.verify("gates", "--timeout", "1")
        self.assertEqual(result.returncode, 3)
        self.assertEqual(self.gates(run=False)["verify"]["status"], "blocked")

    def test_rewriting_a_decision_fails(self) -> None:
        self.edit("docs/decisions.md", "## D-0004: Render and UI communicate only through the bus",
                  "## D-0004: Render and UI usually communicate through the bus")
        self.start()
        gate = self.gates()["ledger-append-only"]
        self.assertEqual(gate["status"], "failed")
        self.assertIn("D-0004 was edited", gate["detail"])

    def test_cascade_edits_and_appends_are_allowed(self) -> None:
        self.edit("docs/decisions.md", "- Enforced by: BOUNDARY-001", "- Enforced by: BOUNDARY-001 and a contract test")
        with (self.project / "docs" / "decisions.md").open("a") as ledger:
            ledger.write(NEW_DECISION)
        self.start()
        self.assertEqual(self.gates()["ledger-append-only"]["status"], "passed")

    def test_contract_change_needs_a_new_decision(self) -> None:
        contract = self.contract()
        contract["modules"]["ui"]["may_depend_on"] = ["bus", "render"]
        contract["rules"] = []
        self.write_contract(contract)
        self.start()
        gate = self.gates()["contract-change-recorded"]
        self.assertEqual(gate["status"], "failed")
        self.assertIn("with no new decision", gate["detail"])

        with (self.project / "docs" / "decisions.md").open("a") as ledger:
            ledger.write(NEW_DECISION)
        self.start()
        gate = self.gates()["contract-change-recorded"]
        self.assertEqual(gate["status"], "passed")
        self.assertIn("D-0005", gate["detail"])


class RiskAndEscapeHatchTest(VerifyCase):
    """A small diff is not a safe diff: risk surfaces, one-way changes, and silenced checks get a full review."""

    def commit(self, message: str) -> None:
        self.git("add", "-A")
        self.git("-c", "user.name=t", "-c", "user.email=t@example.invalid", "commit", "-q", "-m", message)

    def declare_risk(self) -> None:
        contract = self.contract()
        contract["risk"] = [{"id": "RISK-001", "capability": "schema migration", "paths": ["src/bus/migrations/*"],
                             "why": "Runs once against stored data.", "decision": "D-0003"}]
        contract["suppressions"] = [r"tilekit-allow\("]
        self.write_contract(contract)
        self.commit("declare risk")

    def test_one_line_change_to_a_risk_surface_gets_separate_reviewers_and_security(self) -> None:
        self.declare_risk()
        (self.project / "src" / "bus" / "migrations").mkdir()
        (self.project / "src" / "bus" / "migrations" / "001.ts").write_text("export const up = 1;\n")
        run = self.start(review="auto")
        self.assertEqual(run["required_reviewers"], [*verify.REVIEWERS, "security"])
        self.assertIn("RISK-001 (schema migration) is touched by src/bus/migrations/001.ts", run["review_mode"])
        self.assertEqual(run["risk"], [{"id": "RISK-001", "capability": "schema migration", "files": ["src/bus/migrations/001.ts"]}])
        self.assertEqual(self.verify("gates").returncode, 0)
        for name in verify.REVIEWERS:
            self.review(name)
        report, _ = self.report(3)
        self.assertEqual(report["verdict"], "incomplete")
        self.assertIn("security", " ".join(report["gaps"]))
        self.review("security")
        report, _ = self.report(0)
        self.assertEqual(report["risk"], run["risk"])

    def test_the_same_change_outside_the_surface_stays_combined(self) -> None:
        self.declare_risk()
        self.change_source()
        self.assertEqual(self.start(review="auto")["required_reviewers"], ["combined"])

    def test_one_way_task_forces_security_and_carries_the_undo(self) -> None:
        self.change_source()
        result = self.verify("start", "--review", "auto", "--task-text",
                             "Drop the legacy column.\n\n- Reversibility: one-way\n\nUndo: Restore from the nightly backup; rows written after it are lost.")
        self.assertEqual(result.returncode, 0, result.stderr)
        run = json.loads((self.run_dir / "run.json").read_text())
        self.assertEqual(run["reversibility"], "one-way")
        self.assertEqual(run["undo"], "Restore from the nightly backup; rows written after it are lost.")
        self.assertIn("security", run["required_reviewers"])
        self.assertIn("marks the change one-way", run["review_mode"])

    def test_added_suppressions_skips_and_excuses_are_flagged(self) -> None:
        self.declare_risk()
        (self.project / "src" / "ui" / "toolbar.ts").write_text(
            "// eslint-disable-next-line no-explicit-any\n"
            "export const toolbar: any = 1; // tilekit-allow(BOUNDARY-001)\n"
            "// This is a workaround for now, safe to ignore.\n")
        (self.project / "src" / "ui" / "toolbar.test.ts").write_text("it.skip('renders', () => {});\n")
        run = self.start(review="auto")
        attention = "\n".join(run["attention"])
        self.assertIn("suppression added: src/ui/toolbar.ts:1: eslint-disable", attention)
        self.assertIn("suppression added: src/ui/toolbar.ts:2: tilekit-allow(", attention)
        self.assertIn("justification comment added: src/ui/toolbar.ts:3", attention)
        self.assertIn("skipped test added: src/ui/toolbar.test.ts:1", attention)
        self.assertEqual(run["required_reviewers"], list(verify.REVIEWERS))

    def test_prose_about_suppressions_is_not_a_suppression(self) -> None:
        (self.project / "docs" / "architecture.md").write_text("# Architecture\n\nNever add eslint-disable or a TODO as a workaround.\n")
        self.assertEqual([n for n in self.start(review="auto")["attention"] if "added" in n], [])

    def test_existing_suppressions_are_not_reported_again(self) -> None:
        (self.project / "src" / "ui" / "old.ts").write_text("// eslint-disable-next-line\nexport const old = 1;\n")
        self.commit("old suppression")
        (self.project / "src" / "ui" / "old.ts").write_text("// eslint-disable-next-line\nexport const old = 2;\n")
        self.assertEqual([n for n in self.start(review="auto")["attention"] if "suppression" in n], [])


class HistoryAndFrictionTest(VerifyCase):
    def events(self) -> list[dict]:
        path = self.project / ".orchestrate" / "history" / "events.jsonl"
        return [json.loads(line) for line in path.read_text().splitlines()] if path.is_file() else []

    def test_every_verdict_is_recorded_and_git_ignores_the_history(self) -> None:
        self.change_source()
        self.start()
        self.assertEqual(self.verify("gates").returncode, 0)
        self.all_reviews()
        self.review("tests", "failed", [{"severity": "blocking", "basis": "criterion", "criterion": "Add a toolbar constant to ui.",
                                         "summary": "No test covers the toolbar.", "file": "src/ui/toolbar.ts", "line": 1, "evidence": "Deleted it; tests pass."}],
                    friction="The test command is not documented.", model="other-family-1")
        self.report(1)
        self.review("tests")
        self.report(0)
        events = self.events()
        self.assertEqual([(e["event"], e["verdict"]) for e in events], [("verify-report", "fail"), ("verify-report", "pass")])
        first = events[0]
        self.assertEqual(first["schema"], verify.HISTORY_SCHEMA)
        self.assertEqual(first["tool"], "verify")
        self.assertEqual(first["candidate"], events[1]["candidate"])
        self.assertEqual(first["blocking"], [{"reviewer": "tests", "basis": "criterion", "summary": "No test covers the toolbar.",
                                              "file": "src/ui/toolbar.ts", "line": 1, "criterion": "Add a toolbar constant to ui."}])
        self.assertEqual(first["friction"], [{"reviewer": "tests", "text": "The test command is not documented."}])
        self.assertIn({"reviewer": "tests", "status": "failed", "independence": "subagent", "model": "other-family-1"}, first["reviews"])
        self.assertNotIn(".orchestrate/history", self.git("status", "--porcelain", "--untracked-files=all"))

    def test_friction_is_required_and_reaches_the_report_without_changing_the_verdict(self) -> None:
        self.change_source()
        self.start()
        self.assertEqual(self.verify("gates").returncode, 0)
        self.all_reviews()
        path = self.run_dir / "reviews" / "spec.json"
        data = json.loads(path.read_text())
        del data["friction"]
        path.write_text(json.dumps(data))
        report, _ = self.report(3)
        self.assertIn("friction is required", json.dumps(report))
        self.review("spec", friction="The driver command was missing from the brief.")
        report, out = self.report(0)
        self.assertEqual(report["friction"], [{"reviewer": "spec", "text": "The driver command was missing from the brief."}])
        self.assertIn("1 friction note(s)", out)

    def test_second_harness_and_optional_invariants_gate_are_recorded(self) -> None:
        self.assertEqual(self.mark("true", "greenfield", "--invariants", "true").returncode, 0)
        self.git("add", "-A")
        self.git("-c", "user.name=t", "-c", "user.email=t@example.invalid", "commit", "-q", "-m", "invariants")
        self.change_source()
        run = self.start("--second-harness", "codex")
        self.assertEqual(run["second_harness"], "codex")
        self.assertEqual(list(run["commands"]), ["boundaries", "boundaries_self_test", "invariants", "verify"])
        self.assertIsNone(run["driver"])
        self.assertEqual(self.verify("gates").returncode, 0)
        gates = json.loads((self.run_dir / "gates.json").read_text())
        self.assertIn("invariants", [g["name"] for g in gates["gates"]])


class ReportTest(VerifyCase):
    def ready(self) -> None:
        self.change_source()
        self.start()
        self.assertEqual(self.verify("gates").returncode, 0)

    def test_pass(self) -> None:
        self.ready()
        self.all_reviews()
        report, out = self.report(0)
        self.assertEqual(report["verdict"], "pass")
        self.assertEqual(report["gaps"], [])
        self.assertIn("verdict: pass", out)

    def test_blocking_finding_fails(self) -> None:
        self.ready()
        self.all_reviews()
        self.review("tests", "failed", [{"severity": "blocking", "basis": "criterion", "criterion": "Add a toolbar constant to ui.", "summary": "No test covers the toolbar.",
                                         "file": "src/ui/toolbar.ts", "line": 1, "evidence": "Deleted the constant; tests still pass."}])
        self.review("spec", findings=[{"severity": "advisory", "summary": "Name could be clearer.", "evidence": "toolbar.ts:1"}])
        report, out = self.report(1)
        self.assertEqual(report["verdict"], "fail")
        self.assertEqual([f["reviewer"] for f in report["blocking"]], ["tests"])
        self.assertEqual(len(report["advisory"]), 1)
        self.assertIn("blocking [tests] src/ui/toolbar.ts:1: No test covers the toolbar.", out)

    def test_failed_gate_fails_even_with_clean_reviews(self) -> None:
        self.change_source()
        self.edit(".orchestrate/scaffold.json", '"boundaries": "true"', '"boundaries": "false"')
        self.start()
        self.verify("gates")
        self.all_reviews()
        self.assertEqual(self.report(1)[0]["verdict"], "fail")

    def test_missing_review_is_incomplete(self) -> None:
        self.ready()
        for name in ("spec", "decisions", "tests"):
            self.review(name)
        report, _ = self.report(3)
        self.assertEqual(report["verdict"], "incomplete")
        self.assertEqual(report["gaps"], ["required review 'architecture' is missing"])

    def test_gates_that_never_ran_are_incomplete(self) -> None:
        self.change_source()
        self.start()
        self.all_reviews()
        self.assertIn("the gates did not run", self.report(3)[0]["gaps"])

    def test_blocked_review_is_incomplete(self) -> None:
        self.ready()
        self.all_reviews()
        self.review("spec", "blocked", summary="No task statement was supplied.", checked=[])
        self.assertEqual(self.report(3)[0]["verdict"], "incomplete")

    def test_malformed_reviews_never_count_as_passed(self) -> None:
        cases = {
            "a passed review cannot contain blocking findings": dict(findings=[{"severity": "blocking", "basis": "regression", "summary": "x", "evidence": "y"}]),
            "a passed review must list what it checked": dict(checked=[]),
            "a failed review needs at least one blocking finding": dict(status="failed"),
            "findings[0].evidence is required": dict(findings=[{"severity": "advisory", "summary": "x"}]),
            "independence must be one of": dict(independence="trust me"),
        }
        self.ready()
        for message, override in cases.items():
            with self.subTest(message=message):
                self.all_reviews()
                self.review("tests", **override)
                report, _ = self.report(3)
                self.assertEqual(report["verdict"], "incomplete")
                self.assertIn(message, "\n".join(report["gaps"]))
        self.all_reviews()
        (self.run_dir / "reviews" / "tests.json").write_text("not json")
        self.assertIn("not valid JSON", "\n".join(self.report(3)[0]["gaps"]))

    def test_candidate_changed_during_verification_is_stale(self) -> None:
        self.ready()
        self.all_reviews()
        (self.project / "src" / "ui" / "toolbar.ts").write_text("export const toolbar = 2;\n")
        report, _ = self.report(3)
        self.assertEqual(report["verdict"], "incomplete")
        self.assertIn("the candidate changed during verification (src/ui/toolbar.ts)", report["gaps"][0])

    def test_same_context_review_is_noted(self) -> None:
        self.ready()
        self.all_reviews()
        self.review("spec", independence="same-context")
        report, _ = self.report(0)
        self.assertIn("independence is reduced", report["notes"][0])

    def test_blocking_finding_needs_a_basis(self) -> None:
        self.ready()
        self.all_reviews()
        cases = {
            "basis must be one of criterion, coverage, decision, contract, regression, evidence, security": {},
            "criterion must quote the acceptance criterion ": {"basis": "coverage"},
            "criterion must quote the acceptance criterion": {"basis": "criterion"},
            "decision must name the accepted decision": {"basis": "decision", "decision": "the bus one"},
        }
        for needle, extra in cases.items():
            self.review("tests", "failed", [{"severity": "blocking", "summary": "Fractional levels are untested.", "evidence": "removed trunc; green", **extra}])
            report, _ = self.report(3)
            self.assertEqual(report["verdict"], "incomplete", needle)
            self.assertIn(needle, " ".join(report["gaps"]))
        self.review("tests", "failed", [{"severity": "blocking", "basis": "decision", "decision": "D-0002", "summary": "x", "evidence": "y"}])
        self.assertEqual(self.report(1)[0]["verdict"], "fail")
        # The same observation without a basis is advisory and does not block.
        self.review("tests", findings=[{"severity": "advisory", "summary": "Fractional levels are untested.", "evidence": "removed trunc; green"}])
        self.assertEqual(self.report(0)[0]["verdict"], "pass")

    def test_scratch_copies_are_unique_complete_and_removed_with_the_verdict(self) -> None:
        self.ready()
        first, second = (Path(self.verify("scratch", "--name", "tests").stdout.strip()) for _ in range(2))
        self.assertNotEqual(first, second)
        self.assertTrue(first.name.startswith("orchestrate-verify-tests-"))
        self.assertEqual((first / "src" / "ui" / "toolbar.ts").read_text(), "export const toolbar = 1;\n")
        self.assertTrue((first / ".git").exists())
        self.assertFalse((first / ".orchestrate" / "verify").exists())
        # Breaking the copy leaves the candidate alone.
        (first / "src" / "ui" / "toolbar.ts").write_text("broken\n")
        self.all_reviews()
        self.assertEqual(self.report(0)[0]["verdict"], "pass")
        self.assertFalse(first.exists() or second.exists())

    def test_a_new_run_removes_copies_the_last_one_left(self) -> None:
        self.ready()
        copy = Path(self.verify("scratch", "--name", "spec").stdout.strip())
        self.start()
        self.assertFalse(copy.exists())

    def test_only_recorded_copies_with_the_tool_prefix_are_removed(self) -> None:
        self.ready()
        keep = Path(self.enterContext(tempfile.TemporaryDirectory()))
        (self.run_dir / "scratch.json").write_text(json.dumps({"copies": [str(keep), str(self.project)]}))
        self.all_reviews()
        self.report(0)
        self.assertTrue(keep.is_dir() and (self.project / "src").is_dir())
        self.assertEqual(self.verify("scratch", "--name", "../x").returncode, 3)

    def test_optional_reviewer_counts_once_present(self) -> None:
        self.ready()
        self.all_reviews()
        self.review("security", "failed", [{"severity": "blocking", "basis": "security", "summary": "Path built from input.", "evidence": "repro"}])
        self.assertEqual(self.report(1)[0]["verdict"], "fail")

    def test_report_without_a_run_is_blocked(self) -> None:
        result = self.verify("report")
        self.assertEqual(result.returncode, 3)
        self.assertIn("run 'verify.py start' first", result.stderr)


GAP = {"severity": "blocking", "basis": "coverage", "criterion": "Add a toolbar constant to ui.", "summary": "No test covers the toolbar.",
       "file": "src/ui/toolbar.ts", "line": 1, "evidence": "Deleted it; tests pass."}


class RepairRoundTest(VerifyCase):
    def fail_once(self) -> None:
        self.change_source()
        self.assertIsNone(self.start()["repair"])
        self.assertEqual(self.verify("gates").returncode, 0)
        self.all_reviews()
        self.review("tests", "failed", [GAP])
        self.report(1)

    def repair(self) -> dict:
        (self.project / "src" / "ui" / "toolbar.test.ts").write_text("it('exists', () => {});\n")
        run = self.start()
        self.assertEqual(self.verify("gates").returncode, 0)
        self.all_reviews()
        return run

    def test_a_failed_run_of_the_same_task_opens_a_repair_round(self) -> None:
        self.fail_once()
        run = self.repair()
        self.assertEqual(run["repair"]["round"], 2)
        self.assertEqual(run["repair"]["changed_files"], ["src/ui/toolbar.test.ts"])
        self.assertEqual([f["summary"] for f in run["repair"]["findings"]], ["No test covers the toolbar."])
        self.assertNotIn("manifest", run)
        report, _ = self.report(0)
        self.assertEqual(report["repair"]["round"], 2)

    def test_a_new_test_gap_outside_the_repair_does_not_block(self) -> None:
        self.fail_once()
        self.repair()
        self.review("tests", "failed", [{**GAP, "summary": "No test pins the value 1."}])
        report, out = self.report(0)
        self.assertEqual(report["blocking"], [])
        self.assertIn("repair round", report["advisory"][0]["demoted"])
        self.assertEqual([r["status"] for r in report["reviews"] if r["reviewer"] == "tests"], ["passed"])
        self.assertIn("advisory, reported as blocking [tests]", out)

    def test_a_carried_finding_a_gap_in_the_repair_and_a_product_fault_still_block(self) -> None:
        self.fail_once()
        self.repair()
        for finding in ({**GAP, "carried": True}, {**GAP, "file": "src/ui/toolbar.test.ts"}, {**GAP, "basis": "criterion"}):
            self.review("tests", "failed", [finding])
            self.assertEqual(len(self.report(1)[0]["blocking"]), 1, finding)

    def test_fresh_another_task_or_a_pass_gives_a_full_review(self) -> None:
        self.fail_once()
        (self.project / "src" / "ui" / "toolbar.test.ts").write_text("it('exists', () => {});\n")
        self.assertIsNone(self.start("--fresh")["repair"])
        self.fail_again = self.verify("start", "--task-text", "Another task.", "--review", "full")
        self.assertIsNone(json.loads((self.run_dir / "run.json").read_text())["repair"])

    def test_the_round_counts_up(self) -> None:
        self.fail_once()
        self.repair()
        self.review("tests", "failed", [{**GAP, "carried": True}])
        self.report(1)
        (self.project / "src" / "ui" / "toolbar.test.ts").write_text("it('exists', () => { expect(1).toBe(1); });\n")
        self.assertEqual(self.start()["repair"]["round"], 3)

    def test_a_question_the_tool_ruled_out_cannot_block(self) -> None:
        (self.project / "docs" / "notes.md").write_text("A note.\n")
        run = self.start()
        self.assertIn("tests", run["not_applicable_reviewers"])
        self.assertEqual(self.verify("gates").returncode, 0)
        self.all_reviews()
        self.review("tests", "failed", [{**GAP, "basis": "criterion"}])
        report, _ = self.report(0)
        self.assertIn("not applicable", report["advisory"][0]["demoted"])

    def test_no_verdict_while_a_reviewer_with_a_copy_has_no_result(self) -> None:
        self.change_source()
        self.start()
        self.assertEqual(self.verify("gates").returncode, 0)
        copy = Path(self.verify("scratch", "--name", "security").stdout.strip())
        self.all_reviews()
        refused = self.verify("report")
        self.assertEqual(refused.returncode, 3)
        self.assertIn("security took a disposable copy", refused.stderr)
        self.assertTrue(copy.is_dir() and not (self.run_dir / "report.json").exists())
        self.assertEqual(self.verify("report", "--abandon").returncode, 0)
        self.assertFalse(copy.exists())


class JourneyTest(VerifyCase):
    def setUp(self) -> None:
        super().setUp()
        script = self.project / "tools" / "driver.py"
        script.parent.mkdir(exist_ok=True)
        script.write_text(
            "import json, pathlib, sys\n"
            "if sys.argv[1] == '--list':\n    print('smoke'); sys.exit(0)\n"
            "out = pathlib.Path(sys.argv[sys.argv.index('--out') + 1]) if '--out' in sys.argv else None\n"
            "if out:\n    (out / 'ran').open('a').write('x')\n"
            "broken = pathlib.Path('src/ui/broken').exists()\n"
            "print('building...')\n"
            "print(json.dumps({'journey': sys.argv[1], 'status': 'failed' if broken else 'passed', 'steps': []}, indent=2))\n"
            "sys.exit(1 if broken else 0)\n")
        (self.project / "docs" / "features.md").write_text(
            "# Features\n\n| Feature | Journey | Status | What the user can do |\n|---|---|---|---|\n"
            "| Zoom to a level | zoom-to-level | planned | Jump the map to a zoom level they type. |\n")
        marked = self.mark("true", "greenfield", "--driver", f'"{sys.executable}" tools/driver.py')
        self.assertEqual(marked.returncode, 0, marked.stdout + marked.stderr)
        self.git("add", "-A")
        self.git("-c", "user.name=t", "-c", "user.email=t@example.invalid", "commit", "-q", "-m", "driver")
        self.change_source()
        self.start()

    def test_a_journey_runs_once_for_a_candidate(self) -> None:
        first = self.verify("journey", "smoke")
        self.assertEqual(first.returncode, 0, first.stdout + first.stderr)
        again = json.loads(self.verify("journey", "smoke").stdout)
        self.assertTrue(again["reused"])
        self.assertEqual(again["output"]["status"], "passed")
        self.assertEqual((self.run_dir / "journeys" / "smoke" / "ran").read_text(), "x")
        self.assertEqual(self.verify("gates").returncode, 0)
        self.all_reviews()
        report, _ = self.report(0)
        self.assertEqual([(j["journey"], j["status"], j["current"]) for j in report["journeys"]], [("smoke", "passed", True)])

    def test_a_probe_runs_in_a_copy_and_is_not_kept(self) -> None:
        copy = Path(self.verify("scratch", "--name", "spec").stdout.strip())
        (copy / "src" / "ui" / "broken").write_text("")
        probe = self.verify("journey", "smoke", "--in", str(copy))
        self.assertEqual(probe.returncode, 1, probe.stdout + probe.stderr)
        self.assertEqual(json.loads(probe.stdout)["output"]["status"], "failed")
        self.assertFalse((self.run_dir / "journeys").exists())
        self.assertEqual(self.verify("journey", "smoke", "--in", str(self.project.parent)).returncode, 3)

    def test_a_new_run_discards_the_journey_of_the_old_candidate(self) -> None:
        self.verify("journey", "smoke")
        (self.project / "src" / "ui" / "toolbar.ts").write_text("export const toolbar = 2;\n")
        self.start()
        self.assertFalse((self.run_dir / "journeys").exists())
        self.assertEqual(self.verify("journey", "Bad Name").returncode, 3)


class ShippedVerifyContentTest(VerifyCase):
    def test_tool_version_follows_release(self) -> None:
        release = json.loads((ROOT / "release.json").read_text())
        self.assertEqual(verify.VERSION, release["packages"][0]["version"])

    def test_documented_review_example_is_accepted(self) -> None:
        doc = (SKILL / "references" / "reviewers.md").read_text()
        example = json.loads(doc.split("```json\n", 1)[1].split("```", 1)[0])
        self.change_source()
        self.start()
        (self.run_dir / "reviews" / "tests.json").write_text(json.dumps(example))
        self.assertEqual(verify.load_review(self.run_dir / "reviews" / "tests.json")["status"], "failed")

    def test_every_required_reviewer_has_a_brief(self) -> None:
        doc = (SKILL / "references" / "reviewers.md").read_text()
        for name in (*verify.REVIEWERS, verify.COMBINED_REVIEWER):
            self.assertIn(f"\n## {name}\n", doc)
        for basis in verify.BLOCKING_BASES:
            self.assertIn(f"| `{basis}` |", doc)

    def test_documented_report_example_matches_the_tool(self) -> None:
        doc = (SKILL / "references" / "report-format.md").read_text()
        example = json.loads(doc.split("```json\n", 1)[1].split("```", 1)[0])
        self.change_source()
        self.start()
        self.verify("gates")
        self.all_reviews()
        report, _ = self.report(0)
        self.assertEqual(set(example), set(report))
        self.assertEqual(example["schema"], report["schema"])
        self.assertEqual([g["name"] for g in example["gates"]], [g["name"] for g in report["gates"]])


if __name__ == "__main__":
    import unittest

    unittest.main()
