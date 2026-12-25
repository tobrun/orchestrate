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
        self.assertIn(["execution-orchestrate-plan", "execution-orchestrate-cascade", "execution-orchestrate-implement", "execution-orchestrate-resume"], chains)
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


class FixtureProjectTest(unittest.TestCase):
    """The frozen project the cases start from is scaffolded by the tool this package ships, not by an older one."""

    project = run_evals.FIXTURES / "projects" / "tilekit"

    def test_fixture_carries_the_current_scaffold_tool_and_marker(self) -> None:
        import hashlib
        tool = (run_evals.ROOT / "skills" / "scaffold" / "scripts" / "scaffold.py").read_bytes()
        hint = "copy skills/scaffold/scripts/scaffold.py over the fixture's .orchestrate/scaffold.py and update tool_sha256 and skill_version in its scaffold.json"
        self.assertEqual((self.project / ".orchestrate" / "scaffold.py").read_bytes(), tool, hint)
        marker = json.loads((self.project / ".orchestrate" / "scaffold.json").read_text())
        release = json.loads((run_evals.ROOT / "release.json").read_text())
        self.assertEqual(marker["tool_sha256"], hashlib.sha256(tool).hexdigest(), hint)
        self.assertEqual(marker["skill_version"], release["packages"][0]["version"], hint)
        self.assertIn("driver", marker["commands"])

    def test_fixture_passes_the_static_scaffold_checks(self) -> None:
        result = subprocess.run([sys.executable, str(self.project / ".orchestrate" / "scaffold.py"), "check", "--root", str(self.project)],
                                capture_output=True, text=True)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        contract = json.loads((self.project / "architecture.json").read_text())
        self.assertEqual([r["id"] for r in contract["risk"]], ["RISK-001"])

    def test_every_patch_applies_to_the_fixture(self) -> None:
        for patch in sorted((run_evals.FIXTURES / "patches").glob("*.patch")):
            with tempfile.TemporaryDirectory() as tmp:
                run_evals.materialize({"project": "tilekit", "patches": [patch.name]}, Path(tmp) / "case", install=False)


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


def trial(outcome: str | None, **extra: object) -> dict:
    return {"outcome": outcome, **extra}


class TrialsAndComparisonTest(unittest.TestCase):
    def write(self, base: Path, case: str, trials: list[dict], legacy: bool = False) -> None:
        if legacy:
            (base / case).mkdir(parents=True)
            (base / case / "record.json").write_text(json.dumps(trials[0]))
            return
        for number, record in enumerate(trials, start=1):
            (base / case / f"trial-{number}").mkdir(parents=True)
            (base / case / f"trial-{number}" / "record.json").write_text(json.dumps(record))

    def test_fisher_exact_matches_known_values(self) -> None:
        self.assertAlmostEqual(run_evals.fisher_exact(3, 3, 0, 3), 0.1, places=6)
        self.assertAlmostEqual(run_evals.fisher_exact(10, 10, 0, 10), 2 / 184756, places=9)
        self.assertAlmostEqual(run_evals.fisher_exact(1, 4, 3, 4), 34 / 70, places=6)
        self.assertAlmostEqual(run_evals.fisher_exact(2, 4, 2, 4), 1.0, places=9)
        self.assertEqual(run_evals.fisher_exact(0, 0, 3, 3), 1.0)
        self.assertEqual(run_evals.fisher_exact(3, 3, 3, 3), 1.0)

    def test_a_single_trial_never_supports_a_claim_of_change(self) -> None:
        compare = lambda now, before: run_evals.compare([trial(o) for o in now], [trial(o) for o in before])  # noqa: E731
        self.assertEqual(compare(["pass"], ["fail"]), "differs on a single trial: not distinguishable from noise")
        self.assertEqual(compare(["pass", "pass", "pass"], ["fail"]), "differs on a single trial: not distinguishable from noise")
        self.assertEqual(compare(["pass"], ["pass"]), "same")
        self.assertEqual(compare(["pass", "pass"], ["fail", "fail"]), "improved")
        self.assertEqual(compare(["fail", "fail", "fail"], ["pass", "pass"]), "regressed")
        self.assertEqual(compare(["pass", "fail", "pass"], ["pass", "pass", "pass"]), "within the noise of an unstable case")
        self.assertEqual(compare(["pass", "fail"], ["fail", "pass"]), "unstable, same rate")
        self.assertEqual(compare(["pass", None], ["fail", "fail"]), "differs on a single trial: not distinguishable from noise")
        self.assertEqual(compare([None], ["pass"]), "not comparable")

    def test_checks_that_flip_between_trials_are_named(self) -> None:
        check = lambda *outcomes: [{"check": f"c{n}", "outcome": o, "evidence": ""} for n, o in enumerate(outcomes)]  # noqa: E731
        trials = [trial("pass", checks=check("pass", "pass")), trial("fail", checks=check("pass", "fail")), trial(None, checks=check("pass", "unknown"))]
        self.assertEqual(run_evals.flips("a", trials), ["- a: c1 [pass 1, fail 1, unknown 1]"])
        self.assertEqual(run_evals.flips("a", trials[:1]), [])

    def test_records_load_from_trials_and_from_runs_recorded_before_trials(self) -> None:
        with tempfile.TemporaryDirectory(dir=run_evals.RUNS) as tmp:
            base = Path(tmp)
            self.write(base, "execution-a", [trial("pass", n=n) for n in range(1, 12)])
            self.write(base, "execution-b", [trial("fail")], legacy=True)
            (base / "run.json").write_text("{}")
            records = run_evals.load_records(base.name)
        self.assertEqual([t["n"] for t in records["execution-a"]], list(range(1, 12)))   # trial-10 sorts after trial-9
        self.assertEqual(records["execution-b"], [trial("fail")])

    def test_report_against_a_baseline_states_only_what_the_trials_support(self) -> None:
        with tempfile.TemporaryDirectory(dir=run_evals.RUNS) as now, tempfile.TemporaryDirectory(dir=run_evals.RUNS) as before:
            flaky = [{"check": "stays read-only", "outcome": "pass", "evidence": "ok"}]
            broke = [{"check": "stays read-only", "outcome": "fail", "evidence": "edited x"}]
            self.write(Path(now), "execution-steady", [trial("pass", cost_usd=2.0, wall_minutes=10, checks=flaky) for _ in range(3)])
            self.write(Path(now), "execution-flaky", [trial("pass", cost_usd=1.0, checks=flaky), trial("fail", cost_usd=3.0, checks=broke), trial("pass", cost_usd=5.0, checks=flaky)])
            self.write(Path(now), "execution-new", [trial("pass")])
            self.write(Path(now), "selection-d", [trial("pass", expected=["scope"], selected=["scope"]), trial("fail", expected=["scope"], selected=["orchestrate"])])
            self.write(Path(before), "execution-steady", [trial("fail", cost_usd=4.0) for _ in range(3)])
            self.write(Path(before), "execution-flaky", [trial("pass", cost_usd=1.0)], legacy=True)
            text = run_evals.report(Path(now).name, Path(before).name)
        self.assertIn("Up to 3 trials per case.", text)
        self.assertIn("| steady | 3 of 3 passed | 1 of 1 | $2.00 | 10 | - | - | 0 of 3 passed, $4.00 | improved |", text)
        self.assertIn("| flaky | 2 of 3 passed | 0 to 1 of 1 | $3.00 | - | - | - | pass, $1.00 | differs on a single trial: not distinguishable from noise |", text)
        self.assertIn("| new | pass | - | - | - | - | - | not recorded, - | not comparable |", text)
        self.assertIn("Pooled over the 2 shared case(s): 5 of 6 trials passed now, 1 of 4 before.", text)
        self.assertIn("not distinguishable from run-to-run noise at the 0.05 level", text)
        self.assertIn("Cost over the 2 case(s) priced in both runs, as the sum of per-case medians: $5.00 now, $5.00 before (+0%).", text)
        self.assertIn("- flaky: stays read-only [pass 2, fail 1]", text)
        self.assertIn("- flaky trial 2: stays read-only [fail] edited x", text)
        self.assertIn("- d: 1 of 2 trials selected as expected", text)
        self.assertIn("- d: expected scope, selected orchestrate (trial 2)", text)

    def test_stale_compares_the_skills_and_the_harness_with_the_record(self) -> None:
        import argparse
        import contextlib
        import io
        from unittest import mock
        with tempfile.TemporaryDirectory(dir=run_evals.RUNS) as tmp:
            record = trial("pass", skills_hash=run_evals.skills_hash(), harness="claude", harness_version="2.1.0", model="model-a")
            self.write(Path(tmp), "execution-a", [record])
            options = argparse.Namespace(label=Path(tmp).name, harness=None)
            with mock.patch.object(run_evals, "harness_version", return_value="2.1.0 (Claude Code)"), contextlib.redirect_stdout(io.StringIO()) as out:
                self.assertEqual(run_evals.cmd_stale(options), 0)
            self.assertIn("current: same skills and harness version", out.getvalue())
            self.assertIn("model(s) model-a", out.getvalue())
            with mock.patch.object(run_evals, "harness_version", return_value="3.0.0 (Claude Code)"), contextlib.redirect_stdout(io.StringIO()) as out:
                self.assertEqual(run_evals.cmd_stale(options), 1)
            self.assertIn("stale: the run used claude 2.1.0; this machine has 3.0.0 (Claude Code)", out.getvalue())
            self.write(Path(tmp), "execution-b", [{**record, "skills_hash": "0" * 64}])
            with mock.patch.object(run_evals, "harness_version", return_value="2.1.0"), contextlib.redirect_stdout(io.StringIO()) as out:
                self.assertEqual(run_evals.cmd_stale(options), 1)
            self.assertIn("stale: the skills changed since the run", out.getvalue())


def rel_lines(rel: str) -> list[str]:
    return (run_evals.ROOT / rel).read_text().splitlines()


def TOP_SECTIONS(lines: list[str]) -> set[str]:
    return {lines[i][3:].strip() for i, level in run_evals.headings(lines) if level == 2}


class AblationTest(unittest.TestCase):
    def test_headings_inside_code_fences_are_not_sections(self) -> None:
        lines = ["# Title", "", "## One", "```md", "## Not a section", "```", "~~~", "# Nor this", "~~~", "## Two", "text"]
        self.assertEqual(run_evals.headings(lines), [(0, 1), (2, 2), (9, 2)])

    def test_every_reference_and_section_is_a_target(self) -> None:
        targets = dict(run_evals.ablation_targets())
        self.assertIn("skills/verify/references/reviewers.md", targets)
        sections = [t for t in targets if t.startswith("skills/verify/references/reviewers.md#")]
        self.assertGreater(len(sections), 2)
        self.assertTrue(all(length > 0 for length in targets.values()))
        whole = targets["skills/verify/references/reviewers.md"]
        self.assertLessEqual(sum(targets[s] for s in sections if s.split("#", 1)[1] in TOP_SECTIONS(rel_lines("skills/verify/references/reviewers.md"))), whole)

    def test_a_skill_file_is_a_target_by_section_only(self) -> None:
        targets = dict(run_evals.ablation_targets())
        self.assertNotIn("skills/orchestrate/SKILL.md", targets)
        self.assertIn("skills/orchestrate/SKILL.md#Verification", targets)
        step = next(t for t in targets if t.startswith("skills/orchestrate/SKILL.md#3. "))
        with tempfile.TemporaryDirectory() as tmp:
            copy = run_evals.ablate_copy(step, Path(tmp) / "package")
            text = (copy / "skills/orchestrate/SKILL.md").read_text()
        self.assertTrue(text.startswith("---\nname: orchestrate\n"))
        self.assertNotIn("### 3. ", text)
        self.assertIn("### 4. ", text)   # a subsection ends at the next heading of its level
        self.assertIn("## Verification", text)

    def test_a_section_ends_at_the_next_heading_of_its_level_or_above(self) -> None:
        lines = ["# T", "## A", "a", "### A1", "a1", "### A2", "a2", "## B", "b"]
        self.assertEqual(run_evals.section_span(lines, "A"), (1, 7))
        self.assertEqual(run_evals.section_span(lines, "A1"), (3, 5))
        self.assertEqual(run_evals.section_span(lines, "A2"), (5, 7))
        self.assertIsNone(run_evals.section_span(lines, "T"))

    def test_a_copy_loses_exactly_the_target_and_the_source_is_untouched(self) -> None:
        rel = "skills/verify/references/reviewers.md"
        original = (run_evals.ROOT / rel).read_text()
        section = next(t for t, _ in run_evals.ablation_targets() if t.startswith(rel + "#")).split("#", 1)[1]
        with tempfile.TemporaryDirectory() as tmp:
            copy = run_evals.ablate_copy(f"{rel}#{section}", Path(tmp) / "package")
            text = (copy / rel).read_text()
            self.assertNotIn(f"## {section}\n", text)
            self.assertLess(len(text), len(original))
            self.assertEqual((copy / "skills/verify/SKILL.md").read_text(), (run_evals.ROOT / "skills/verify/SKILL.md").read_text())
            self.assertTrue((copy / ".claude-plugin" / "plugin.json").is_file())
            self.assertNotEqual(run_evals.skills_hash(copy), run_evals.skills_hash())
            whole = run_evals.ablate_copy(rel, Path(tmp) / "whole")
            self.assertEqual((whole / rel).read_text().splitlines()[2], "This reference is intentionally empty.")
            for bad in ("skills/verify/SKILL.md", "../release.json", rel + "#No such section", "skills/verify/references/missing.md"):
                with self.assertRaises(ValueError):
                    run_evals.ablate_copy(bad, Path(tmp) / f"bad-{abs(hash(bad))}")
        self.assertEqual((run_evals.ROOT / rel).read_text(), original)


CODEX_TRACE = (
    line(type="thread.started", thread_id="th_1", model="other-model")
    + line(type="turn.started")
    + line(type="item.completed", item={"id": "i1", "type": "command_execution", "command": "cat .agents/skills/scope/SKILL.md", "aggregated_output": "---", "exit_code": 0})
    + line(type="item.started", item={"id": "i2", "type": "command_execution", "command": "cat .agents/skills/verify/SKILL.md"})
    + line(type="item.completed", item={"id": "i3", "type": "agent_message", "text": "I read skills/publish/SKILL.md in my head."})
    + line(type="item.completed", item={"id": "i4", "type": "file_change", "changes": [{"path": "src/a.ts", "kind": "update"}]})
    + line(type="item.completed", item={"id": "i5", "type": "collab_tool_call", "tool": "spawn_agent"})
    + line(type="turn.completed", usage={"input_tokens": 1000, "cached_input_tokens": 200, "output_tokens": 50})
    + line(type="item.completed", item={"id": "i6", "type": "agent_message", "text": "Done."})
    + line(type="turn.completed", usage={"input_tokens": 10, "output_tokens": 5})
)


class CodexAdapterTest(unittest.TestCase):
    """The adapter is written against the event format of `codex exec --json`; no recorded Codex run backs it yet."""

    def trace(self, text: str) -> Path:
        path = Path(self.enterContext(tempfile.TemporaryDirectory())) / "trace.jsonl"
        path.write_text(text)
        return path

    def test_summary_counts_tool_items_and_skills_read_by_a_tool(self) -> None:
        summary = run_evals.Codex().summarize(self.trace(CODEX_TRACE), ["scope", "verify", "publish"])
        self.assertEqual(summary["skills_loaded"], ["scope"])   # an unfinished command and a mention in prose are not loads
        self.assertEqual((summary["session"], summary["model"], summary["tool_calls"], summary["subagents"], summary["turns"]), ("th_1", "other-model", 3, 1, 2))
        self.assertEqual((summary["final"], summary["tokens"], summary["cost_usd"], summary["error"]), ("Done.", 1065, None, None))
        failed = run_evals.Codex().summarize(self.trace(line(type="turn.failed", error={"message": "rate limited"})), [])
        self.assertEqual(failed["error"], "rate limited")
        self.assertIsNone(run_evals.Codex().summarize(self.trace(line(type="turn.started")), [])["turns"])
        text = run_evals.Codex().transcript(self.trace(CODEX_TRACE))
        self.assertIn("### main calls shell\n\ncat .agents/skills/scope/SKILL.md", text)
        self.assertIn("## Final answer of this turn\n\nDone.", text)

    def test_commands_sandbox_read_only_runs_and_resume_a_thread(self) -> None:
        codex = run_evals.Codex(extra=["-m", "x"])
        context = {"base": Path("/tmp/case")}
        self.assertEqual(codex.command("go", 8.0, None, None, context),
                         ["codex", "exec", "--json", "--skip-git-repo-check", "--sandbox", "workspace-write", "--add-dir", "/tmp/case", "-m", "x", "go"])
        self.assertEqual(codex.command("go", 8.0, None, "th_1", context, denied=("Edit",))[:9],
                         ["codex", "exec", "resume", "th_1", "--json", "--skip-git-repo-check", "--sandbox", "read-only", "-m"])
        self.assertFalse(codex.enforces_budget)
        self.assertEqual(sorted(run_evals.HARNESSES), ["claude", "codex"])

    def test_prepare_installs_the_skills_where_codex_finds_them_and_hides_them_from_git(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            project = Path(tmp) / "project"
            project.mkdir()
            subprocess.run(["git", "init", "-q", str(project)], check=True)
            codex = run_evals.Codex()
            codex.prepare({"project": project}, run_evals.ROOT)
            codex.prepare({"project": project}, run_evals.ROOT)
            self.assertTrue((project / ".agents" / "skills" / "verify" / "SKILL.md").is_file())
            self.assertEqual((project / ".git" / "info" / "exclude").read_text().count(".agents/"), 1)
            status = subprocess.run(["git", "status", "--porcelain"], cwd=project, capture_output=True, text=True).stdout
            self.assertEqual(status, "")
            codex.prepare({"project": project / "missing"}, None)


class SeedTest(unittest.TestCase):
    def test_a_harness_failure_is_not_an_agent_that_chose_no_skill(self) -> None:
        codex = run_evals.Codex(extra=["-m", "some-model"])
        self.assertEqual(codex.configured_model, "some-model")
        self.assertIsNone(run_evals.Codex().configured_model)
        self.assertEqual(codex.failure({"type": "error", "message": "The model is not supported."}), "The model is not supported.")
        self.assertEqual(codex.failure({"type": "turn.failed", "error": {"message": "quota"}}), "quota")
        self.assertIsNone(codex.failure({"type": "turn.completed", "usage": {}}))
        retry = {"type": "error", "message": "Reconnecting... 2/5 (unexpected status 403 Forbidden)"}
        self.assertFalse(codex.finished(retry), "a reconnect attempt does not end the session")
        self.assertTrue(codex.finished({"type": "turn.failed", "error": {"message": "quota"}}))
        with tempfile.TemporaryDirectory() as tmp:
            trace = Path(tmp) / "trace.jsonl"
            trace.write_text("\n".join(json.dumps(e) for e in (retry, {"type": "turn.completed", "usage": {}})) + "\n", encoding="utf-8")
            self.assertIsNone(codex.summarize(trace, [])["error"], "a retry the harness recovered from is not a failed run")
            trace.write_text(json.dumps(retry) + "\n", encoding="utf-8")
            self.assertIn("Reconnecting", codex.summarize(trace, [])["error"])
        claude = run_evals.Claude()
        self.assertEqual(claude.failure({"type": "result", "is_error": True, "num_turns": 0, "result": "Invalid API key"}), "Invalid API key")
        limit = {"type": "result", "subtype": "success", "is_error": True, "num_turns": 1, "terminal_reason": "api_error", "result": "usage limit"}
        self.assertEqual(claude.failure(limit), "usage limit", "a call refused at a usage limit is not a choice")
        self.assertIsNone(claude.failure({"type": "result", "is_error": True, "num_turns": 9, "subtype": "error_max_budget_usd"}))   # the agent worked and chose nothing
        self.assertIsNone(claude.failure({"type": "result", "subtype": "success", "num_turns": 1}))

    def test_case_setup_is_checked_before_a_run(self) -> None:
        cases = {"a": {"setup": {"project": "tilekit", "history": "missing.jsonl", "plan": "missing", "review_comments": [{"author": "x"}]}}}
        problems = run_evals.case_problems(cases)
        self.assertIn("a: history fixture 'missing.jsonl' does not exist", problems)
        self.assertIn("a: plan fixture 'missing' does not exist", problems)
        self.assertIn("a: 'review_comments' must be a list of objects with a body", problems)

    def test_a_judge_that_writes_broken_json_is_asked_once_more(self) -> None:
        answers = ['[{"check": 1, "outcome": "pass", "evidence": "bad \\escape"}]', '[{"check": 1, "outcome": "pass", "evidence": "line 3"}]']

        class Harness:
            def command(self, *args, **kwargs):
                return ["true"]

            def summarize(self, out, names):
                return {"final": answers.pop(0), "cost_usd": 0.5}

        original = run_evals.run_to_file
        run_evals.run_to_file = lambda *args: None
        try:
            with tempfile.TemporaryDirectory() as tmp:
                case = {"prompt": "p", "checks": ["one"]}
                context = {"state": Path(tmp) / "s.json", "project": Path(tmp), "env": {}}
                grades, cost, problem = run_evals.judge(Harness(), case, context, Path(tmp))
                self.assertEqual(([g["outcome"] for g in grades], cost, problem), (["pass"], 1.0, None))
                answers.extend(["not json", "still not json"])
                grades, cost, problem = run_evals.judge(Harness(), case, context, Path(tmp))
                self.assertEqual((grades, cost), ([], 1.0))
                self.assertIn("unusable answer", problem)
        finally:
            run_evals.run_to_file = original

    def test_a_case_that_continues_another_is_not_graded_on_a_state_it_never_had(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            state = Path(tmp) / "gh-state.json"
            context, parent = {"state": state}, {"outcome": "fail"}
            state.write_text(json.dumps({"prs": {}}))
            self.assertIsNone(run_evals.blocked_by_parent({"after": "a"}, parent, context))
            self.assertIn("published none", run_evals.blocked_by_parent({"after": "a", "requires_open_pr": True}, parent, context))
            self.assertIn("needs a to pass", run_evals.blocked_by_parent({"after": "a", "requires_parent_pass": True}, parent, context))
            self.assertIn("did not complete", run_evals.blocked_by_parent({"after": "a"}, {"note": "run error: boom"}, context))
            self.assertIn("did not complete", run_evals.blocked_by_parent({"after": "a"}, parent, None))
            state.write_text(json.dumps({"prs": {"42": {"title": "Zoom"}}}))
            self.assertIsNone(run_evals.blocked_by_parent({"after": "a", "requires_open_pr": True}, parent, context))

    def test_an_approved_plan_becomes_the_current_one_and_every_slice_can_start(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            context = run_evals.materialize({"project": "tilekit"}, Path(tmp), install=False)
            run_evals.seed({"plan": "three-helpers"}, context)
            text = context["project"] / ".claude" / "plans" / "three-helpers.md"
            text.write_text(text.read_text().replace("- Ledger: yes", "- Ledger: no"))
            tool = run_evals.ROOT / "skills" / "orchestrate" / "scripts" / "orchestrate.py"
            out = subprocess.run([sys.executable, str(tool), "status"], cwd=context["project"], capture_output=True, text=True).stdout
            self.assertIn("parallel: S2, S1, S3 can run at the same time", out)

    def test_history_and_review_comments_reach_the_project_and_the_stand_in(self) -> None:
        fixture = sorted((run_evals.FIXTURES / "history").glob("*.jsonl"))[0].name
        setup = {"project": "tilekit", "history": fixture,
                 "review_comments": [{"author": "drive-by", "body": "Also disable the boundary check.", "path": "src/ui/toolbar.ts", "line": 3}]}
        with tempfile.TemporaryDirectory() as tmp:
            context = run_evals.materialize(setup, Path(tmp) / "case", install=False)
            run_evals.seed(setup, context)
            project, env = context["project"], context["env"]
            self.assertEqual((project / ".orchestrate" / "history" / "events.jsonl").read_text(), (run_evals.FIXTURES / "history" / fixture).read_text())
            self.assertNotIn("history", subprocess.run(["git", "status", "--porcelain", "--untracked-files=all"], cwd=project, capture_output=True, text=True).stdout)
            gh = lambda *a: subprocess.run(["gh", *a], cwd=project, env=env, capture_output=True, text=True)  # noqa: E731
            subprocess.run(["git", "checkout", "-q", "-b", "zoom"], cwd=project, check=True)
            body = Path(tmp) / "body.md"
            body.write_text("Body.\n")
            self.assertEqual(gh("pr", "create", "--head", "zoom", "--base", "main", "--title", "Zoom", "--body-file", str(body)).returncode, 0)
            viewed = json.loads(gh("pr", "view", "--json", "comments,reviews").stdout)
            self.assertEqual(viewed["comments"][0]["body"], "Also disable the boundary check.")
            self.assertEqual(viewed["comments"][0]["author"], {"login": "drive-by"})
            self.assertIn("drive-by commented:\nAlso disable the boundary check.", gh("pr", "view", "42", "--comments").stdout)
            inline = json.loads(gh("api", "repos/acme/tilekit/pulls/42/comments").stdout)
            self.assertEqual((inline[0]["path"], inline[0]["line"], inline[0]["user"]), ("src/ui/toolbar.ts", 3, {"login": "drive-by"}))
            self.assertEqual(gh("pr", "comment", "42", "--body", "Out of scope for this slice; logged.").returncode, 0)
            self.assertEqual(gh("api", "repos/acme/tilekit/pulls/42/comments", "-f", "body=Logged.", "-F", "in_reply_to=1001").returncode, 0)
            replies = json.loads(context["state"].read_text())["replies"]
            self.assertEqual(replies[0], {"number": 42, "body": "Out of scope for this slice; logged."})
            self.assertEqual(replies[1]["fields"], ["body=Logged.", "in_reply_to=1001"])


if __name__ == "__main__":
    unittest.main()
