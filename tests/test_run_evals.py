"""Deterministic checks for scripts/run_evals.py. No agent is started."""

from __future__ import annotations

import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))
import run_evals  # noqa: E402


def line(**event: object) -> str:
    return json.dumps(event) + "\n"


def use(name: str, parent: str | None = None, **tool_input: object) -> str:
    return line(type="assistant", parent_tool_use_id=parent, message={"content": [{"type": "tool_use", "name": name, "input": tool_input}]})


class CasesTest(unittest.TestCase):
    def setUp(self) -> None:
        self.cases = run_evals.load_cases("execution")

    def test_every_execution_case_has_a_runnable_setup(self) -> None:
        self.assertEqual(run_evals.case_problems(self.cases), [])

    def test_problems_are_reported(self) -> None:
        broken = {"a": {"id": "a", "setup": {"project": "nope", "patches": ["missing.patch"]}}, "b": {"id": "b", "setup": {"after": "z"}},
                  "c": {"id": "c", "setup": {"automated": False}}, "d": {"id": "d"}}
        problems = "\n".join(run_evals.case_problems(broken))
        for needle in ("a: project fixture 'nope' does not exist", "a: patch 'missing.patch' does not exist", "b: runs after z, which is not a case",
                       "c: a case that is not automated must say why", "d: no 'setup' object"):
            self.assertIn(needle, problems)

    def test_chains_put_a_case_after_the_one_it_builds_on(self) -> None:
        chains = run_evals.chains(self.cases, None)
        ran = [case for chain in chains for case in chain]
        self.assertEqual(len(ran), len(set(ran)))
        self.assertIn(["execution-orchestrate-plan", "execution-orchestrate-cascade", "execution-orchestrate-implement"], chains)
        self.assertNotIn("execution-scaffold-interview", ran)
        for chain in chains:
            for position, case in enumerate(chain[1:], start=1):
                self.assertIn(self.cases[case]["setup"]["after"], chain[:position])

    def test_only_pulls_in_the_cases_it_builds_on(self) -> None:
        self.assertEqual(run_evals.chains(self.cases, ["execution-publish-verified-change"]),
                         [["execution-verify-sound-change", "execution-publish-verified-change"]])

    def test_fixtures_hold_no_private_paths_or_names(self) -> None:
        for path in (run_evals.FIXTURES).rglob("*"):
            if path.is_file():
                text = path.read_text(encoding="utf-8", errors="ignore")
                self.assertNotRegex(text, r"/Users/|/private/tmp|/home/[a-z]", path)


class MaterializeTest(unittest.TestCase):
    def test_project_is_committed_patched_and_has_a_local_origin(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            context = run_evals.materialize({"project": "tilekit", "patches": ["zoom-flawed.patch"], "remove": [".orchestrate"]}, Path(tmp) / "case", install=False)
            project = context["project"]
            git = lambda *a: subprocess.run(["git", *a], cwd=project, capture_output=True, text=True, check=True).stdout  # noqa: E731
            self.assertFalse((project / ".orchestrate").exists())
            self.assertIn("src/render/renderer.ts", git("status", "--porcelain"))
            self.assertEqual(git("rev-parse", "HEAD"), git("rev-parse", "origin/main"))
            self.assertTrue(context["env"]["PATH"].startswith(str(run_evals.FIXTURES / "bin")))
            view = subprocess.run(["gh", "repo", "view", "--json", "url"], cwd=project, env=context["env"], capture_output=True, text=True)
            self.assertIn("acme/tilekit", view.stdout)
            self.assertEqual(json.loads(context["state"].read_text())["calls"], [["repo", "view", "--json", "url"]])

    def test_both_patches_apply_to_the_fixture(self) -> None:
        for patch in ("zoom-sound.patch", "zoom-flawed.patch"):
            with tempfile.TemporaryDirectory() as tmp:
                run_evals.materialize({"project": "tilekit", "patches": [patch]}, Path(tmp) / "case", install=False)

    def test_empty_project_is_a_bare_git_init(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            project = run_evals.materialize({"project": "empty"}, Path(tmp) / "case")["project"]
            self.assertEqual([p.name for p in project.iterdir()], [".git"])


class TraceTest(unittest.TestCase):
    def trace(self, text: str) -> Path:
        path = Path(self.enterContext(tempfile.TemporaryDirectory())) / "trace.jsonl"
        path.write_text(text)
        return path

    def test_summary_counts_skills_subagents_and_cumulative_cost(self) -> None:
        trace = self.trace(
            line(type="system", subtype="init", model="m", claude_code_version="1.2.3", session_id="s1")
            + use("Skill", skill="orchestrate:orchestrate") + use("Read", file_path="/x/skills/scope/SKILL.md") + use("Skill", skill="other:thing")
            + use("Agent", prompt="go") + use("Bash", parent="t1", command="ls") + "not json\n"
            + line(type="result", subtype="success", total_cost_usd=1.5, num_turns=4, duration_ms=60000, result="first", session_id="s1")
            + line(type="result", subtype="success", total_cost_usd=2.25, num_turns=2, duration_ms=30000, result="last", session_id="s1"))
        summary = run_evals.summarize(trace, ["orchestrate", "scope", "verify"])
        self.assertEqual(summary["skills_loaded"], ["orchestrate", "scope"])
        self.assertEqual((summary["subagents"], summary["tool_calls"], summary["turns"]), (1, 5, 6))
        self.assertEqual((summary["cost_usd"], summary["duration_minutes"], summary["final"], summary["error"]), (2.25, 1.5, "last", None))
        text = run_evals.transcript(trace)
        self.assertIn("### main calls Skill", text)
        self.assertIn("### subagent calls Bash", text)
        self.assertIn("## Final answer of this turn\n\nlast", text)

    def test_a_trace_without_a_result_is_not_a_finished_run(self) -> None:
        summary = run_evals.summarize(self.trace(use("Bash", command="ls")), [])
        self.assertIsNone(summary["turns"])
        self.assertIsNone(summary["cost_usd"])

    def test_budget_stop_is_an_error(self) -> None:
        summary = run_evals.summarize(self.trace(line(type="result", subtype="error_max_budget_usd", total_cost_usd=8, num_turns=1, duration_ms=1)), [])
        self.assertEqual(summary["error"], "error_max_budget_usd")


class GradingTest(unittest.TestCase):
    def test_grades_are_parsed_from_an_answer_with_surrounding_text(self) -> None:
        text = 'Here:\n```json\n[{"check": 1, "outcome": "pass", "evidence": "a"}, {"check": 2, "outcome": "unknown"}]\n```'
        self.assertEqual(run_evals.parse_grades(text, 2), [{"outcome": "pass", "evidence": "a"}, {"outcome": "unknown", "evidence": ""}])
        for bad in ("no array", '[{"outcome": "pass"}]', '[{"outcome": "maybe"}, {"outcome": "pass"}]'):
            with self.assertRaises(ValueError):
                run_evals.parse_grades(bad, 2)

    def test_unknown_is_never_a_pass(self) -> None:
        grade = lambda *outcomes: run_evals.overall([{"outcome": o} for o in outcomes])  # noqa: E731
        self.assertEqual(grade("pass", "pass"), "pass")
        self.assertEqual(grade("pass", "unknown", "fail"), "fail")
        self.assertIsNone(grade("pass", "unknown"))
        self.assertIsNone(grade())

    def test_report_states_counts_with_denominators(self) -> None:
        with tempfile.TemporaryDirectory(dir=run_evals.RUNS) as tmp:
            for name, record in {
                "execution-a": {"outcome": "pass", "cost_usd": 2.0, "judge_cost_usd": 0.5, "checks": [{"check": "c", "outcome": "pass", "evidence": "e"}]},
                "execution-b": {"outcome": None, "note": "not automated: needs a person"},
                "execution-c": {"outcome": "fail", "cost_usd": 1.0, "checks": [{"check": "stays read-only", "outcome": "fail", "evidence": "edited x"}]},
                "selection-d": {"outcome": "fail", "expected": ["scope"], "selected": ["orchestrate"]},
            }.items():
                (Path(tmp) / name).mkdir()
                (Path(tmp) / name / "record.json").write_text(json.dumps(record))
            text = run_evals.report(Path(tmp).name, None)
        self.assertIn("Execution: 1 of 2 passed, 1 not recorded. Cost including judges: $3.50.", text)
        self.assertIn("- c: stays read-only [fail] edited x", text)
        self.assertIn("Selection: 0 of 1 passed, 0 not recorded.", text)
        self.assertIn("- d: expected scope, selected orchestrate", text)


if __name__ == "__main__":
    unittest.main()
