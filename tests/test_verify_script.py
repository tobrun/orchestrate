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
                "summary": f"{name} review", "checked": ["read the diff", "ran the tests"], "findings": findings or [], **extra}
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
            "basis must be one of criterion, decision, contract, regression, evidence, security": {},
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
