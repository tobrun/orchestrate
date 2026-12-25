"""Deterministic checks for skills/orchestrate/scripts/orchestrate.py."""

from __future__ import annotations

import json
import shutil
import subprocess
import sys
from pathlib import Path

from test_publish_script import DESCRIPTION, PublishCase
from test_scaffold_script import ROOT

SKILL = ROOT / "skills" / "orchestrate"
SCRIPT = SKILL / "scripts" / "orchestrate.py"

sys.path.insert(0, str(SCRIPT.parent))
import orchestrate


def decision(number: int, depends: str = "none", status: str = "accepted", ledger: str = "no") -> str:
    return (f"### P{number}: Decision {number}\n\n- Status: {status}\n- Depends on: {depends}\n- Decided by: agent\n- Ledger: {ledger}\n\n"
            "**Recommendation:** Do it.\n\n<details><summary>Alternatives considered</summary>\n\n- Other: lost.\n\n</details>\n\n")


def slice_(number: int, depends: str = "none", decisions: str = "P1", status: str = "planned", reversibility: str | None = "two-way",
           files: str | None = None, size: str = "~120") -> str:
    files = f"src/ui/slice{number}.ts" if files is None else files
    reversible = f"- Reversibility: {reversibility}\n" if reversibility else ""
    return (f"### S{number}: Slice {number}\n\n- Status: {status}\n- Depends on: {depends}\n- Decisions: {decisions}\n- Size: {size}\n{reversible}\n"
            f"Acceptance:\n\n- The toolbar constant equals 1.\n\nFiles: {files}\n\nUndo: Revert the pull request.\n\n")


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
        for pattern, value in ((r"- Ledger: \{\{.*?\}\}", "- Ledger: no"), (r"- Size: ~\{\{.*?\}\}", "- Size: ~100"), (r"- Decisions: \{\{.*?\}\}", "- Decisions: P1"),
                               (r"- Reversibility: \{\{.*?\}\}", "- Reversibility: two-way"), (r"\{\{.*?\}\}", "text")):
            text = re.sub(pattern, value, text)
        self.plan_file.write_text(text)
        from test_scope_script import write_challenge
        write_challenge(self.plan_file)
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


class ParallelTest(OrchestrateCase):
    def tree(self, name: str) -> Path:
        path = Path(self._tmp.name + "-" + name)
        self.git("worktree", "add", "-q", "-b", name, str(path), "main")
        self.addCleanup(shutil.rmtree, path, True)
        return path

    def at(self, tree: Path, script: Path, *args: str) -> subprocess.CompletedProcess:
        return subprocess.run([sys.executable, str(script), *args, "--root", str(tree)], cwd=tree, capture_output=True, text=True, env=self.env)

    def test_two_slices_are_built_and_verified_in_their_own_worktrees(self) -> None:
        self.write_plan(plan(slices=slice_(1) + slice_(2)))
        verify = ROOT / "skills" / "verify" / "scripts" / "verify.py"
        trees = {number: self.tree(f"s{number}") for number in (1, 2)}
        for number, tree in trees.items():
            started = self.at(tree, SCRIPT, "slice", f"S{number}", "in-progress")
            self.assertEqual(started.returncode, 0, started.stderr)
            task = self.project / ".orchestrate" / "work" / self.slug / f"S{number}-task.md"
            self.assertIn(str(task.resolve()), started.stdout)
            (tree / "src" / "ui" / f"slice{number}.ts").write_text(f"export const slice{number} = 1;\n")
        for number, tree in trees.items():
            task = self.project / ".orchestrate" / "work" / self.slug / f"S{number}-task.md"
            self.assertEqual(self.at(tree, verify, "start", "--no-gates", "--task", str(task)).returncode, 0)
            early = self.at(tree, SCRIPT, "slice", f"S{number}", "verified")
            self.assertIn("the verify verdict is missing", early.stderr)
            self.assertEqual(self.at(tree, verify, "gates").returncode, 0)
            run = tree / ".orchestrate" / "verify"
            for name in json.loads((run / "run.json").read_text())["required_reviewers"]:
                (run / "reviews" / f"{name}.json").write_text(json.dumps({
                    "schema": "orchestrate-verify-review/v1", "reviewer": name, "status": "passed", "independence": "subagent",
                    "summary": "ok", "checked": ["read the diff"], "findings": [], "friction": ""}))
            reported = self.at(tree, verify, "report")
            self.assertEqual(reported.returncode, 0, reported.stdout + reported.stderr)
            done = self.at(tree, SCRIPT, "slice", f"S{number}", "verified")
            self.assertEqual(done.returncode, 0, done.stderr)
        self.assertEqual([self.fields(s)["status"] for s in ("S1", "S2")], ["verified", "verified"])
        # A verdict belongs to one tree: the main one has none, and the plan was not copied into a worktree.
        self.bad("it cannot move to verified", "slice", "S1", "verified", code=3)
        self.assertFalse((trees[1] / ".claude" / "plans").exists())

    def test_status_in_the_main_worktree_accepts_a_decision_recorded_on_a_slice_branch(self) -> None:
        self.write_plan(plan(decision(1, ledger="D-0005"), slice_(1) + slice_(2)))
        self.assertIn("P1 names D-0005", self.good("status"))
        tree = self.tree("s1")
        with (tree / "docs" / "decisions.md").open("a") as ledger:
            ledger.write("\n## D-0005: Where the constant is\n\n- Status: accepted\n- Date: 2026-12-12\n- Decided by: human\n- Depends on: none\n"
                         "- Supersedes: none\n- Enforced by: review\n\nContext: One constant.\n\nDecision: It is in ui.\n\nConsequences: None.\n")
        subprocess.run(["git", "commit", "-qam", "Record D-0005"], cwd=tree, check=True)
        self.assertIn("parallel: S1, S2 can run at the same time", self.good("status"))
        # The slice itself needs the entry in its own tree, or its reviewers do not see the decision.
        self.bad("P1 names D-0005, which is not in docs/decisions.md of this worktree", "slice", "S1", "in-progress")
        started = self.at(tree, SCRIPT, "slice", "S1", "in-progress")
        self.assertEqual(started.returncode, 0, started.stderr)

    def test_backlog_ids_do_not_repeat_across_worktrees(self) -> None:
        self.write_plan(plan(slices=slice_(1) + slice_(2)))
        found = []
        for name in ("one", "two"):
            tree = self.tree(name)
            self.at(tree, SCRIPT, "log", "--kind", "question", "--importance", "low", "--title", name, "--note", "later")
            found.append(self.at(tree, SCRIPT, "backlog-sync").stdout.split(":")[0])
        self.assertEqual(len(set(found)), 2, found)

    def test_status_names_what_can_start_now(self) -> None:
        self.write_plan(plan(slices=slice_(1) + slice_(2) + slice_(3, "S1") + slice_(4, files="src/ui/slice1.ts")))
        # S1 comes first because S3 waits for it. S4 touches a file of S1.
        self.assertIn("parallel: S1, S2 can run at the same time. Start each one now", self.good("status"))
        self.good("slice", "S1", "in-progress")
        self.assertIn("parallel: S2 can run at the same time as S1", self.good("status"))
        self.good("slice", "S2", "in-progress")
        self.assertNotIn("parallel:", self.good("status"))

    def test_status_proposes_at_most_three_and_nothing_beside_a_direct_slice(self) -> None:
        self.write_plan(plan(slices="".join(slice_(n) for n in range(1, 6))))
        self.assertIn("parallel: S1, S2, S3 can", self.good("status"))
        self.write_plan(plan(slices=slice_(1, size="~10") + slice_(2)))
        self.good("slice", "S1", "in-progress", "--direct")
        self.assertNotIn("parallel:", self.good("status"))
        self.write_plan(plan(slices=slice_(1) + slice_(2, "S1")))
        self.assertNotIn("parallel:", self.good("status"))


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


class DirectSliceTest(OrchestrateCase):
    def test_a_small_two_way_slice_may_be_implemented_by_the_orchestrator(self) -> None:
        self.write_plan(plan(slices=slice_(1, size="~12") + slice_(2, "S1")))
        self.assertIn("you may implement it yourself with 'slice S1 in-progress --direct'", self.good("status"))
        out = self.good("slice", "S1", "in-progress", "--direct")
        self.assertIn("you implement this slice yourself", out)
        self.assertEqual(self.fields("S1")["implementer"], "orchestrator")
        self.assertRegex(self.good("status"), r"S1 \[in-progress\] Slice 1 \(implemented by you; 0 min since it started; 0 failed verification\(s\) in a row, limit 2\)")
        event = [e for e in orchestrate.load_history(self.project) if e["event"] == "slice"][-1]
        self.assertEqual(event["implementer"], "orchestrator")

    def test_a_delegated_slice_is_recorded_as_such_and_status_offers_no_direct_start(self) -> None:
        self.write_plan(plan())
        self.assertNotIn("--direct", self.good("status"))
        self.good("slice", "S1", "in-progress")
        self.assertEqual(self.fields("S1")["implementer"], "subagent")
        self.assertIn("(implemented by a subagent; 0 min since it started; 0 failed verification(s) in a row, limit 2)", self.good("status"))

    def test_direct_is_refused_for_a_large_a_one_way_or_a_parallel_slice(self) -> None:
        self.write_plan(plan())
        self.bad("S1 goes to a subagent: it is estimated at 120 changed lines, above the 80", "slice", "S1", "in-progress", "--direct", code=3)
        self.assertEqual(self.fields("S1")["status"], "planned")
        human = decision(1).replace("Decided by: agent", "Decided by: human")
        self.write_plan(plan(decisions=human, slices=slice_(1, size="~10", reversibility="one-way")))
        self.bad("it is not two-way", "slice", "S1", "in-progress", "--direct", code=3)
        self.write_plan(plan(slices=slice_(1) + slice_(2, size="~10")))
        self.good("slice", "S1", "in-progress")
        self.bad("S1 is in progress, and two slices at once need a worktree and a subagent each", "slice", "S2", "in-progress", "--direct", code=3)
        self.bad("--direct says who implements a slice", "slice", "S1", "verified", "--direct", code=3)

    def test_nothing_starts_beside_a_slice_the_orchestrator_is_implementing(self) -> None:
        self.write_plan(plan(slices=slice_(1, size="~10") + slice_(2)))
        self.good("slice", "S1", "in-progress", "--direct")
        self.bad("you are implementing S1 yourself in this working tree", "slice", "S2", "in-progress", code=3)

    def test_status_says_when_the_repairs_are_used_up(self) -> None:
        self.write_plan(plan())
        self.good("slice", "S1", "in-progress")
        history = self.project / ".orchestrate" / "history" / "events.jsonl"
        fail = {"schema": "orchestrate-history/v1", "event": "verify-report", "verdict": "fail", "task_source": f".orchestrate/work/{self.slug}/S1-task.md"}
        with history.open("a") as handle:
            handle.write(json.dumps(fail) + "\n")
        self.bad("the limit of 2 is not reached", "allow-repair", "S1", "--reason", "go on", code=3)
        with history.open("a") as handle:
            handle.write(json.dumps(fail) + "\n")
        status = self.good("status")
        self.assertIn("2 failed verification(s) in a row, limit 2; stop and bring the findings to the developer", status)
        self.assertIn("next: decide: S1 failed verification 2 times in a row. Do not repair it again.", status)
        # The developer may allow one more round, and only one.
        self.assertIn("one more repair allowed", self.good("allow-repair", "S1", "--reason", "The last gap is real; fix it."))
        self.assertIn("next: implement: finish S1", self.good("status"))
        with history.open("a") as handle:
            handle.write(json.dumps(fail) + "\n")
        self.assertIn("next: decide: S1 failed verification 3 times", self.good("status"))
        # A pass ends the count.
        with history.open("a") as handle:
            handle.write(json.dumps({**fail, "verdict": "pass"}) + "\n" + json.dumps(fail) + "\n")
        self.assertIn("1 failed verification(s) in a row", self.good("status"))

    def test_missing_tests_alone_get_one_more_repair(self) -> None:
        self.write_plan(plan())
        self.good("slice", "S1", "in-progress")
        history = self.project / ".orchestrate" / "history" / "events.jsonl"
        gap = {"schema": "orchestrate-history/v1", "event": "verify-report", "verdict": "fail", "task_source": f".orchestrate/work/{self.slug}/S1-task.md",
               "blocking": [{"reviewer": "tests", "basis": "coverage"}], "gates": [{"name": "verify", "status": "passed"}]}

        def status_after(*reports: dict) -> str:
            before = history.read_text()
            history.write_text(before + "".join(json.dumps(r) + "\n" for r in reports))
            out = self.good("status")
            history.write_text(before)
            return out

        self.assertIn("limit 3", status_after(gap, gap))
        self.assertIn("next: implement: finish S1", status_after(gap, gap))
        self.assertIn("next: decide", status_after(gap, gap, gap))
        unmet = {**gap, "blocking": gap["blocking"] + [{"reviewer": "spec", "basis": "criterion"}]}
        self.assertIn("next: decide", status_after(gap, unmet))
        red = {**gap, "gates": [{"name": "verify", "status": "failed"}]}
        self.assertIn("next: decide", status_after(gap, red))


class DeciderTest(OrchestrateCase):
    def on(self, *more: str) -> str:
        return self.good("decider", "on", "--reason", "You may push.", *more)

    def reply(self, question: str = "Q1", **answer: object) -> None:
        base = self.project / ".orchestrate" / "work" / "questions"
        (base / f"{question}.answer.json").write_text(json.dumps({"reason": "It fits the request.", "evidence": ["src/ui/ui.ts:1"], **answer}))

    def choice(self) -> str:
        return self.good("ask", "--kind", "choice", "--question", "Where does it go?", "--option", "In ui", "--option", "In render", "--recommend", "A", "--context", "See src/ui/ui.ts:1")

    def test_it_is_on_until_the_developer_turns_it_off(self) -> None:
        self.write_plan(plan())
        status = self.good("status")
        self.assertIn("decider: on; put each question", status)
        self.assertNotIn("allows pushing", status)
        self.bad("only the developer allows pushing", "decider", "on", "--push", code=3)
        out = self.on()
        self.assertIn("It cannot be undone", out)
        self.assertIn("Pushing and opening pull requests are not allowed yet", out)
        self.assertIn("decider: on; put each question", self.good("status"))
        self.assertNotIn("not allowed yet", self.on("--push"))
        self.assertIn("allows pushing slice branches", self.good("status"))
        self.good("decider", "off")
        self.assertIn("decider: off; every question goes to the developer", self.good("status"))
        self.bad("the decider is off", "ask", "--kind", "choice", "--question", "Where?", "--option", "a", "--option", "b", code=3)
        (self.project / ".orchestrate/work/decider.json").write_text("{")
        self.assertIn("decider: off", self.good("status"))
        self.assertEqual(self.git("status", "--porcelain").strip(), "")

    def test_a_choice_is_decided_and_reported(self) -> None:
        self.write_plan(plan())
        self.on()
        self.assertIn("Q1: start one fresh subagent", self.choice())
        brief = (self.project / ".orchestrate/work/questions/Q1.md").read_text()
        for text in ("- A: In ui", "- B: In render", "See src/ui/ui.ts:1", "`weaker-check`", "Q1.answer.json"):
            self.assertIn(text, brief)
        self.assertNotIn("recommend", brief)
        self.assertNotIn("allows pushing", brief)
        self.assertIn("Q1 waits for the decider: Where does it go?", self.good("status"))
        self.bad("has not written a readable answer", "answer", "Q1", code=3)
        self.reply(verdict="decide", choice="B")
        out = self.good("answer", "Q1")
        self.assertIn("Q1: decided B: In render", out)
        self.assertIn("agent (decider, Q1)", out)
        self.assertEqual(out, self.good("answer", "Q1"))
        self.assertNotIn("Q1 waits", self.good("status"))
        self.assertIn("decided 1, returned 0, escalated 0, overruled by the developer 0", self.good("stats"))
        self.assertIn("it replaces the decider's", self.good("answer", "Q1", "--developer", "No, in ui."))
        stats = json.loads(self.good("stats", "--json"))["decider"]
        self.assertEqual((stats["asked"], stats["decide"], stats["overruled"]), (1, 1, 1))

    def test_an_escalated_question_waits_for_the_developer(self) -> None:
        self.write_plan(plan())
        self.on()
        self.choice()
        self.reply(verdict="escalate", category="weaker-check")
        self.assertIn("for the developer (weaker-check)", self.good("answer", "Q1"))
        self.assertIn("Q1 waits for the developer", self.good("status"))
        self.good("answer", "Q1", "--developer", "Keep the target.")
        self.assertNotIn("Q1 waits", self.good("status"))
        self.assertIn("the developer answered", self.good("answer", "Q1"))

    def test_an_answer_that_says_too_little_is_refused(self) -> None:
        self.write_plan(plan())
        self.on()
        self.choice()
        for needle, answer in (("'verdict' must be", {"verdict": "yes"}), ("'reason' is empty", {"verdict": "return", "reason": " "}),
                               ("'evidence' names nothing", {"verdict": "return", "evidence": []}), ("'choice' must be one of A, B", {"verdict": "decide", "choice": "C"}),
                               ("'category' must be one of", {"verdict": "escalate", "category": "hard"})):
            self.reply(**answer)
            self.bad(needle, "answer", "Q1", code=3)

    def test_two_returns_in_a_row_go_to_the_developer(self) -> None:
        self.write_plan(plan())
        self.on()
        for question in ("Q1", "Q2"):
            self.choice()
            self.reply(question, verdict="return")
            self.assertIn("returned", self.good("answer", question))
        ask = ("ask", "--kind", "choice", "--question", "Again?", "--option", "a", "--option", "b")
        self.bad("answer Q2 --developer", *ask, code=3)
        self.good("answer", "Q2", "--developer", "Take a.")
        self.good(*ask)

    def test_it_allows_one_repair_past_the_limit(self) -> None:
        self.write_plan(plan())
        self.on()
        self.good("slice", "S1", "in-progress")
        history = self.project / ".orchestrate" / "history" / "events.jsonl"
        fail = json.dumps({"schema": "orchestrate-history/v1", "event": "verify-report", "verdict": "fail", "task_source": f".orchestrate/work/{self.slug}/S1-task.md"}) + "\n"
        ask = ("ask", "--kind", "repair", "--slice", "S1", "--question", "One more?")
        self.bad("not at the repair limit", *ask, code=3)
        with history.open("a") as handle:
            handle.write(fail * 2)
        self.assertIn("put the choice to it first with 'ask --kind repair --slice S1'", self.good("status"))
        self.good(*ask)
        self.assertIn("S1-task.md", (self.project / ".orchestrate/work/questions/Q1.md").read_text())
        self.bad("Q1 does not allow this repair", "allow-repair", "S1", "--answer", "Q1", code=3)
        self.reply(verdict="decide", choice="A")
        self.good("answer", "Q1")
        self.good("allow-repair", "S1", "--answer", "Q1")
        self.assertIn("next: implement: finish S1", self.good("status"))
        with history.open("a") as handle:
            handle.write(fail)
        self.assertNotIn("put the choice to it", self.good("status"))
        self.bad("already allowed one repair of S1", *ask, code=3)
        self.bad("Q1 does not allow this repair", "allow-repair", "S1", "--answer", "Q1", code=3)

    def test_a_plan_that_cannot_be_undone_is_the_developers(self) -> None:
        self.on()
        self.write_plan(plan(decision(1, status="proposed"), slices=slice_(1, reversibility="one-way"), status="draft"))
        self.bad("S1 cannot be undone, so the developer approves this plan", "ask", "--kind", "plan", "--question", "Approve?", code=3)

    def test_it_approves_only_the_plan_it_read(self) -> None:
        from test_scope_script import SCRIPT as SCOPE, plan as scoped, write_challenge
        run = lambda *a: subprocess.run([sys.executable, str(SCOPE), *a, "--root", str(self.project)], capture_output=True, text=True)
        self.assertEqual(run("start", "Toolbar constant").returncode, 0)
        self.plan_file = self.project / ".claude" / "plans" / "toolbar-constant.md"
        self.plan_file.write_text(scoped())
        write_challenge(self.plan_file)
        self.on()
        self.assertIn("its decider answers first", run("status").stdout)
        self.assertIn("ask --kind plan", self.good("status"))
        self.good("ask", "--kind", "plan", "--question", "Approve?")
        self.assertIn("Q1 is not an approval", run("approve", "--answer", "Q1").stderr)
        self.reply(verdict="decide", choice="A")
        self.good("answer", "Q1")
        text = self.plan_file.read_text()
        self.plan_file.write_text(text + "\nMore.\n")
        self.assertIn("the plan changed after the decider approved it", run("approve", "--answer", "Q1").stderr)
        self.plan_file.write_text(text)
        self.good("decider", "off")
        self.assertIn("the decider is off", run("approve", "--answer", "Q1").stderr)
        self.on()
        result = run("approve", "--answer", "Q1")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("by the decider (Q1)", self.plan_file.read_text())


class ParallelAndReversibilityTest(OrchestrateCase):
    def test_independent_slices_on_the_same_files_cannot_run_together(self) -> None:
        self.write_plan(plan(slices=slice_(1, files="src/ui/toolbar.ts, src/ui/index.ts") + slice_(2, files="`src/ui`") + slice_(3, files="src/render/frame.ts")))
        self.good("slice", "S1", "in-progress")
        self.bad("S2 cannot run in parallel: S1 is in progress and also touches src/ui", "slice", "S2", "in-progress", code=3)
        self.assertEqual(self.fields("S2")["status"], "planned")
        self.good("slice", "S3", "in-progress")
        task = (self.project / ".orchestrate" / "work" / self.slug / "S3-task.md").read_text()
        self.assertIn("## Sibling slices not merged yet", task)
        self.assertIn("- S1 [in-progress] Slice 1: src/ui/toolbar.ts, src/ui/index.ts", task)

    def test_a_dependency_orders_two_slices_that_share_files(self) -> None:
        self.assertTrue(orchestrate.paths_overlap("src/ui", "src/ui/toolbar.ts"))
        self.assertTrue(orchestrate.paths_overlap("src/ui/*.ts", "src/ui/toolbar.ts"))
        self.assertFalse(orchestrate.paths_overlap("src/ui", "src/ui2/toolbar.ts"))
        self.write_plan(plan(slices=slice_(1, files="src/ui/toolbar.ts") + slice_(2, "S1", files="src/ui/toolbar.ts") + slice_(3, "S2", files="src/ui/toolbar.ts")))
        parsed = orchestrate.Plan(self.plan_file)
        self.assertTrue(orchestrate.depends_on(parsed, parsed.items["S3"], "S1"))
        self.assertFalse(orchestrate.depends_on(parsed, parsed.items["S1"], "S3"))

    def test_a_slice_cannot_start_without_reversibility(self) -> None:
        self.write_plan(plan(slices=slice_(1, reversibility=None)))
        self.bad("S1 has no 'Reversibility' of two-way or one-way", "slice", "S1", "in-progress")
        self.assertEqual(self.fields("S1")["status"], "planned")

    def test_a_one_way_slice_needs_a_decision_the_developer_made(self) -> None:
        self.write_plan(plan(slices=slice_(1, reversibility="one-way")))
        self.bad("S1 is one-way", "slice", "S1", "in-progress")
        self.write_plan(plan(decision(1).replace("- Decided by: agent", "- Decided by: human (tester)"), slice_(1, reversibility="one-way")))
        self.good("slice", "S1", "in-progress")
        task = (self.project / ".orchestrate" / "work" / self.slug / "S1-task.md").read_text()
        self.assertIn("Reversibility: one-way", task)
        self.assertIn("Undo: Revert the pull request.", task)

    def test_merging_lists_the_verdicts_that_went_stale(self) -> None:
        self.write_plan(plan(slices=slice_(1, status="published") + slice_(2, "S1", status="verified") + slice_(3, status="published") + slice_(4)))
        out = self.good("slice", "S1", "merged")
        self.assertIn("the base moved; these verdicts now describe a stale base:", out)
        self.assertIn("S2 [verified] stacked on S1: retarget it to the default branch, rebase, then 'slice S2 in-progress', verify, and publish again", out)
        self.assertIn("S3 [published] independent: rebase it on the default branch", out)
        self.assertNotIn("S4", out)


class HistoryAndStatsTest(OrchestrateCase):
    def events(self) -> list[dict]:
        return orchestrate.load_history(self.project)

    def test_transitions_sizes_and_logs_are_recorded(self) -> None:
        self.write_plan(plan())
        self.good("slice", "S1", "in-progress")
        self.good("size")
        self.good("log", "--kind", "correction", "--importance", "high", "--title", "Use the bus, not a direct call", "--note", "Said twice.")
        self.good("log", "--kind", "friction", "--importance", "low", "--title", "Test command undocumented", "--note", "Cost ten minutes.")
        events = self.events()
        self.assertEqual([e["event"] for e in events], ["slice", "size", "log", "log"])
        self.assertEqual({e["schema"] for e in events}, {orchestrate.HISTORY_SCHEMA})
        self.assertEqual((events[0]["plan"], events[0]["slice"], events[0]["previous"], events[0]["status"], events[0]["reversibility"]),
                         (self.slug, "S1", "planned", "in-progress", "two-way"))
        self.assertEqual([e["kind"] for e in events[2:]], ["correction", "friction"])
        self.assertNotIn(".orchestrate/history", self.git("status", "--porcelain", "--untracked-files=all"))
        out = self.good("stats")
        self.assertIn("developer corrections logged: 1; friction reports: 1", out)
        self.assertIn("deferred findings by kind: correction 1, friction 1", out)

    def test_a_damaged_history_line_is_skipped(self) -> None:
        history = self.project / ".orchestrate" / "history"
        history.mkdir(parents=True)
        good = {"schema": orchestrate.HISTORY_SCHEMA, "event": "log", "kind": "friction"}
        (history / "events.jsonl").write_text(json.dumps(good) + '\nnot json\n[1]\n{"schema": "other/v1", "event": "log"}\n')
        self.assertEqual(self.events(), [good])
        self.assertIn("history: 1 event(s)", self.good("stats", "--all"))

    def test_stats_fold_the_history_per_slice(self) -> None:
        def report(slice_id: str, verdict: str, plan_slug: str = "toolbar-constant", **extra) -> dict:
            return {"event": "verify-report", "verdict": verdict, "task_source": f".orchestrate/work/{plan_slug}/{slice_id}-task.md", **extra}
        finding = {"reviewer": "tests", "basis": "criterion", "summary": "No test."}
        events = [
            {"event": "slice", "plan": "toolbar-constant", "slice": "S1", "status": "in-progress", "implementer": "subagent"},
            {"event": "slice", "plan": "toolbar-constant", "slice": "S2", "status": "in-progress", "implementer": "orchestrator"},
            report("S1", "fail", blocking=[finding], friction=[{"reviewer": "spec", "text": "x"}]),
            report("S1", "incomplete"),
            report("S1", "pass", advisory=[{"reviewer": "spec", "summary": "Name."}], reviews=[{"reviewer": "combined", "independence": "same-context"}]),
            report("S2", "pass"),
            report("S3", "fail", blocking=[finding, {"reviewer": "security", "basis": "security", "summary": "Leak."}]),
            report("S3", "fail", blocking=[finding]),
            report("S1", "fail", plan_slug="other"),
            {"event": "verify-report", "verdict": "pass", "task_source": None},
            {"event": "log", "plan": "toolbar-constant", "kind": "correction"},
            {"event": "log", "plan": "other", "kind": "correction"},
            {"event": "size", "plan": "toolbar-constant", "over": True},
            {"event": "size", "plan": "toolbar-constant", "over": False},
            {"event": "slice", "plan": "toolbar-constant", "slice": "S2", "status": "published", "pr": "https://github.com/acme/tilekit/pull/42"},
            {"event": "publish", "number": 42, "url": "https://github.com/acme/tilekit/pull/42", "draft": False},
            {"event": "publish", "number": 42, "url": "https://github.com/acme/tilekit/pull/42", "draft": False},
            {"event": "publish", "number": 7, "url": "https://github.com/acme/tilekit/pull/7", "draft": True},
        ]
        stats = orchestrate.gather_stats(events, "toolbar-constant")
        self.assertEqual((stats["verifications"], stats["slices_verified"], stats["first_pass"], stats["repairs"], stats["incomplete"]), (6, 3, 1, 3, 1))
        self.assertEqual(stats["slices"]["toolbar-constant S1"], {"verifications": 3, "first_verdict": "fail", "passed": True, "repairs": 1, "implementer": "subagent",
                                                                 "failed_rounds": 0, "limit": 2, "repeated_rules": [], "stop": False, "verify_seconds": None})
        self.assertEqual(stats["by_implementer"], {"orchestrator": {"slices": 1, "first_pass": 1, "repairs": 0},
                                                   "subagent": {"slices": 1, "first_pass": 0, "repairs": 1}})
        self.assertEqual(stats["stuck"], ["toolbar-constant S3"])
        self.assertEqual(stats["blocking_by_basis"], {"criterion": 3, "security": 1})
        self.assertEqual((stats["advisory"], stats["same_context_reviews"], stats["corrections"], stats["friction"]), (1, 1, 1, 1))
        self.assertEqual((stats["size_checks"], stats["size_overruns"]), (2, 1))
        self.assertEqual(stats["pull_requests"], {42: {"url": "https://github.com/acme/tilekit/pull/42", "draft": False, "updates": 1}})
        everything = orchestrate.gather_stats(events, None)
        self.assertEqual((everything["verifications"], everything["slices_verified"], everything["corrections"]), (8, 5, 2))
        self.assertEqual(sorted(everything["pull_requests"]), [7, 42])
        self.assertIn("unplanned work", everything["slices"])

    def test_stats_command_reads_the_history_and_counts_review_comments(self) -> None:
        self.write_plan(plan())
        self.assertIn("nothing recorded yet", self.good("stats"))
        history = self.project / ".orchestrate" / "history"
        history.mkdir(parents=True, exist_ok=True)
        lines = [{"event": "verify-report", "verdict": "fail", "task_source": f".orchestrate/work/{self.slug}/S1-task.md", "blocking": [{"basis": "regression"}]},
                 {"event": "verify-report", "verdict": "pass", "task_source": f".orchestrate/work/{self.slug}/S1-task.md"},
                 {"event": "slice", "plan": self.slug, "slice": "S1", "status": "published", "pr": "https://github.com/acme/tilekit/pull/42"},
                 {"event": "publish", "number": 42, "url": "https://github.com/acme/tilekit/pull/42", "draft": False}]
        (history / "events.jsonl").write_text("".join(json.dumps({"schema": orchestrate.HISTORY_SCHEMA, **line}) + "\n" for line in lines))
        out = self.good("stats", "--comments")
        self.assertIn("first-pass verify: 0 of 1", out)
        self.assertIn("repairs: 1 in total", out)
        self.assertIn("blocking findings by basis: regression 1", out)
        self.assertIn("pull requests published: 1", out)
        self.assertIn("#42:", out)
        data = json.loads(self.good("stats", "--json"))
        self.assertEqual(data["plan"], self.slug)
        self.assertEqual(data["slices"][f"{self.slug} S1"]["repairs"], 1)


class VerifyBudgetTest(OrchestrateCase):
    def event(self, seconds: float | None, over: bool = False, **extra) -> None:
        path = self.project / ".orchestrate" / "history" / "events.jsonl"
        path.parent.mkdir(parents=True, exist_ok=True)
        with path.open("a") as handle:
            handle.write(json.dumps({"schema": "orchestrate-history/v1", "event": "verify-report", "verdict": "pass", "task_source": None,
                                     "timing": {"verify_seconds": seconds, "budget_seconds": 300, "over_budget": over}, **extra}) + "\n")

    def test_a_slow_verify_command_comes_before_the_next_feature(self) -> None:
        self.write_plan(plan())
        self.event(1210, True)
        self.event(None)  # a later round at the quick level does not hide it
        self.assertIn("next: speed up: the last full verify command took 1210 s", self.good("status"))
        self.bad("above its budget of 300 s", "slice", "S1", "in-progress", code=3)
        self.good("slice", "S1", "in-progress", "--over-budget", "makes verify faster")
        events = [json.loads(line) for line in (self.project / ".orchestrate" / "history" / "events.jsonl").read_text().splitlines()]
        self.assertEqual(events[-1]["over_budget"], "makes verify faster")

    def test_the_implementer_gets_the_command_whose_result_is_reused(self) -> None:
        self.write_plan(plan())
        self.assertIn("run from their worktree: true", self.good("slice", "S1", "in-progress"))
        left = self.project / ".orchestrate" / "gates" / "check.py"
        left.parent.mkdir(exist_ok=True)
        left.write_text("")
        self.write_plan(plan())
        self.assertIn("/.orchestrate/gates/check.py", self.good("slice", "S1", "in-progress"))

    def test_a_fast_run_clears_it(self) -> None:
        self.write_plan(plan())
        self.event(1210, True)
        self.event(200)
        self.assertIn("next: implement: start S1", self.good("status"))
        self.good("slice", "S1", "in-progress")

    def test_a_rule_that_blocks_twice_goes_back_to_scope(self) -> None:
        self.write_plan(plan())
        self.good("slice", "S1", "in-progress")
        source = f".orchestrate/work/{self.slug}/S1-task.md"
        for summary in ("first", "second"):
            self.event(None, verdict="fail", task_source=source, blocking=[{"basis": "criterion", "criterion": "The screen changed.", "summary": summary}])
        out = self.good("status")
        self.assertIn("The same rule blocked it twice: 'The screen changed.'. Take that rule back to the scope skill", out)

    def test_both_tools_use_the_same_hard_limit(self) -> None:
        sys.path.insert(0, str(ROOT / "skills" / "verify" / "scripts"))
        import verify
        self.assertEqual((orchestrate.HARD_LIMIT, orchestrate.LOCKFILES), (verify.HARD_LIMIT, verify.LOCKFILES))
        (self.project / "src" / "ui" / "big.ts").write_text("x\n" * (orchestrate.HARD_LIMIT + 1))
        self.bad("the verify skill does not start on this change", "size")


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

    def test_tests_and_fixtures_are_counted_apart_from_the_budget(self) -> None:
        (self.project / "src" / "ui" / "big.ts").write_text("export const x = 1;\n" * 300)
        (self.project / "src" / "ui" / "big.test.ts").write_text("it('x', () => {});\n" * 500)
        (self.project / "tests").mkdir(exist_ok=True)
        (self.project / "tests" / "test_big.py").write_text("pass\n" * 200)
        out = self.good("size")
        self.assertIn("300 changed line(s) against HEAD; budget 400 (700 line(s) of tests and fixtures", out)
        self.assertIn("(test, not counted)", out)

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
