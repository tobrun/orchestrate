"""Deterministic checks for skills/scaffold/scripts/scaffold.py.

Each gate is exercised both ways: it accepts a valid project and rejects the mistake it exists to catch.
"""

from __future__ import annotations

import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SKILL = ROOT / "skills" / "scaffold"
SCRIPT = SKILL / "scripts" / "scaffold.py"

sys.path.insert(0, str(SCRIPT.parent))
import scaffold

LEDGER = """# Decisions

## D-0001: Decisions are recorded in this ledger

- Status: accepted
- Date: 2026-12-11
- Decided by: human (tester)
- Depends on: none
- Supersedes: none
- Enforced by: scaffold.py check

## D-0002: TypeScript on Node

- Status: accepted
- Date: 2026-12-11
- Decided by: human (tester)
- Depends on: none
- Supersedes: none
- Enforced by: tsconfig strict mode

## D-0003: Modules are bus, render, and ui

- Status: accepted
- Date: 2026-12-11
- Decided by: agent (delegated by tester)
- Depends on: D-0002
- Supersedes: none
- Enforced by: architecture.json

## D-0004: Render and UI communicate only through the bus

- Status: accepted
- Date: 2026-12-11
- Decided by: human (tester)
- Depends on: D-0003
- Supersedes: none
- Enforced by: BOUNDARY-001

```markdown
## This heading is inside a fence and is not a decision
```
"""

CONTRACT = {
    "schema": "orchestrate-architecture/v1",
    "default_dependency_policy": "deny",
    "source_roots": ["src"],
    "modules": {
        "bus": {"purpose": "Message transport.", "paths": ["src/bus"], "public_entry": "src/bus/index.ts",
                "may_depend_on": [], "decisions": ["D-0003"]},
        "render": {"purpose": "Draws frames.", "paths": ["src/render"], "public_entry": "src/render/index.ts",
                   "may_depend_on": ["bus"], "decisions": ["D-0003"]},
        "ui": {"purpose": "Handles input.", "paths": ["src/ui"], "public_entry": "src/ui/index.ts",
               "may_depend_on": ["bus"], "decisions": ["D-0003"]},
    },
    "rules": [
        {"id": "BOUNDARY-001", "from": "ui", "to": "render", "why": "Render is off the main thread.",
         "instead": "Publish on the bus.", "decision": "D-0004"},
    ],
    "exceptions": [],
}

NO_DRIVER = "The fixture is a bare module tree with no runnable product."

AGENTS = """# Fixture

<!-- orchestrate:scaffold:begin -->
Ledger: docs/decisions.md. Discovery: docs/discovery.md. Policy: architecture.json, explained in docs/architecture.md.
Plan: docs/verification.md. Check with `python3 .orchestrate/scaffold.py status`.
Run `true` before proposing a change as complete.
<!-- orchestrate:scaffold:end -->
"""


def discovery(overrides: dict[tuple[str, str], tuple[str, str]] | None = None, skip: tuple[str, str] | None = None) -> str:
    rows = ["| Area | Topic | Status | Evidence |", "|---|---|---|---|"]
    for area, topics in scaffold.TOPICS.items():
        for topic in topics:
            if (area, topic) == skip:
                continue
            default = ("not-applicable", "greenfield fixture") if area == "Legacy" else ("decided", "D-0003, D-0004")
            status, evidence = (overrides or {}).get((area, topic), default)
            rows.append(f"| {area} | {topic} | {status} | {evidence} |")
    return "# Discovery\n\n" + "\n".join(rows) + "\n"


def plan(overrides: dict[tuple[str, str], str] | None = None, skip: tuple[str, str] | None = None) -> str:
    rows = ["| Phase | Technique | Status | Evidence |", "|---|---|---|---|"]
    for phase, names in scaffold.CATALOG.items():
        for name in names:
            if (phase, name) == skip:
                continue
            status = (overrides or {}).get((phase, name), "adopted" if name == "Static analysis" else "not-applicable")
            rows.append(f"| {phase} | {name} | {status} | fixture project |")
    return "# Verification plan\n\n" + "\n".join(rows) + "\n"


class ProjectCase(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory(prefix="scaffold project ")
        self.project = Path(self._tmp.name)
        for module in ("bus", "render", "ui"):
            (self.project / "src" / module).mkdir(parents=True)
            (self.project / "src" / module / "index.ts").write_text("export {};\n")
        (self.project / "docs").mkdir()
        (self.project / "docs" / "decisions.md").write_text(LEDGER)
        (self.project / "docs" / "architecture.md").write_text("# Architecture\n")
        (self.project / "docs" / "verification.md").write_text(plan())
        (self.project / "docs" / "discovery.md").write_text(discovery())
        (self.project / "AGENTS.md").write_text(AGENTS)
        self.write_contract(CONTRACT)

    def tearDown(self) -> None:
        self._tmp.cleanup()

    def write_contract(self, contract: dict) -> None:
        (self.project / "architecture.json").write_text(json.dumps(contract, indent=2))

    def contract(self) -> dict:
        return json.loads(json.dumps(CONTRACT))

    def edit(self, rel: str, old: str, new: str, count: int = 1) -> None:
        path = self.project / rel
        text = path.read_text()
        self.assertIn(old, text)
        path.write_text(text.replace(old, new, count))

    def tool(self, *args: str) -> subprocess.CompletedProcess:
        return subprocess.run([sys.executable, str(SCRIPT), *args, "--root", str(self.project)],
                              capture_output=True, text=True)

    def assert_ok(self, *args: str) -> subprocess.CompletedProcess:
        result = self.tool(*args)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        return result

    def assert_fails(self, needle: str, *args: str) -> subprocess.CompletedProcess:
        result = self.tool(*(args or ("check",)))
        self.assertEqual(result.returncode, 1, result.stdout + result.stderr)
        self.assertIn(needle, result.stderr)
        return result

    def mark(self, verify: str = "true", mode: str = "greenfield", *extra: str) -> subprocess.CompletedProcess:
        driver = () if "--driver" in extra else ("--no-driver", NO_DRIVER)
        return self.tool("mark", "--mode", mode, "--verify", verify, "--boundaries", "true",
                         "--boundaries-self-test", "true", *driver, *extra)


class LedgerTest(ProjectCase):
    def test_valid_project_passes(self) -> None:
        self.assert_ok("check")
        self.assert_ok("check", "--ledger-only")

    def test_next_id(self) -> None:
        self.assertEqual(self.assert_ok("next-id").stdout.strip(), "D-0005")

    def test_missing_ledger(self) -> None:
        (self.project / "docs" / "decisions.md").unlink()
        self.assert_fails("docs/decisions.md: file is missing")

    def test_malformed_heading(self) -> None:
        self.edit("docs/decisions.md", "## D-0002: TypeScript on Node", "## D-2 TypeScript on Node")
        self.assert_fails("headings are reserved for decisions")

    def test_deleted_decision_leaves_gap(self) -> None:
        self.edit("docs/decisions.md", "## D-0002: TypeScript on Node", "Removed: TypeScript on Node")
        self.assert_fails("where D-0002 belongs")

    def test_missing_and_unknown_fields(self) -> None:
        self.edit("docs/decisions.md", "- Enforced by: tsconfig strict mode", "- Enforcement: tsconfig strict mode")
        result = self.assert_fails("D-0002 is missing field 'enforced by'")
        self.assertIn("D-0002 has unknown field 'enforcement'", result.stderr)

    def test_invalid_status_date_and_decider(self) -> None:
        self.edit("docs/decisions.md", "- Status: accepted\n- Date: 2026-12-11\n- Decided by: human (tester)",
                  "- Status: done\n- Date: 2026-13-45\n- Decided by: tester")
        result = self.assert_fails("status 'done' is not one of")
        self.assertIn("is not a YYYY-MM-DD date", result.stderr)
        self.assertIn("'decided by' must start with", result.stderr)

    def test_template_placeholder(self) -> None:
        self.edit("docs/decisions.md", "- Decided by: human (tester)", "- Decided by: human (<name>)")
        self.assert_fails("still contains a template placeholder")

    def test_dangling_reference(self) -> None:
        self.edit("docs/decisions.md", "- Depends on: D-0003", "- Depends on: D-0042")
        self.assert_fails("D-0004 references D-0042, which does not exist")

    def test_dependency_cycle(self) -> None:
        self.edit("docs/decisions.md", "- Depends on: D-0002", "- Depends on: D-0004")
        self.assert_fails("forms a cycle")

    def supersede_stack_decision(self, old_status: str = "superseded") -> None:
        self.edit("docs/decisions.md", "- Status: accepted", "- Status: STACK", 2)
        self.edit("docs/decisions.md", "- Status: STACK", "- Status: accepted")
        self.edit("docs/decisions.md", "- Status: STACK", f"- Status: {old_status}")
        with (self.project / "docs" / "decisions.md").open("a") as ledger:
            ledger.write(
                "\n## D-0005: Rust instead of TypeScript\n\n- Status: accepted\n- Date: 2026-12-12\n"
                "- Decided by: human (tester)\n- Depends on: none\n- Supersedes: D-0002\n- Enforced by: Cargo.toml\n"
            )

    def test_cascade_blocks_until_dependents_are_reviewed(self) -> None:
        self.supersede_stack_decision()
        self.assert_fails("D-0003 is accepted but depends on D-0002, which is superseded by D-0005", "check", "--ledger-only")

        # Setting the dependent aside is allowed, with a visible warning.
        self.edit("docs/decisions.md", "- Decided by: agent (delegated by tester)\n- Depends on: D-0002",
                  "- Decided by: agent (delegated by tester)\n- Depends on: D-0002\n- Status: needs-review")
        self.edit("docs/decisions.md", "- Status: accepted\n- Date: 2026-12-11\n- Decided by: agent", "- Date: 2026-12-11\n- Decided by: agent")
        result = self.assert_ok("check", "--ledger-only")
        self.assertIn("D-0003 needs review", result.stderr)
        # The contract rests on D-0003, so the full check surfaces the open review there too.
        self.assertIn("cites D-0003, which needs review", self.assert_ok("check").stderr)

        # Reaffirming it against the new decision closes the cascade.
        self.edit("docs/decisions.md", "- Depends on: D-0002\n- Status: needs-review", "- Depends on: D-0005\n- Status: accepted")
        self.assertNotIn("needs review", self.assert_ok("check").stderr)

    def test_superseded_target_must_change_status(self) -> None:
        self.supersede_stack_decision(old_status="accepted")
        self.assert_fails("D-0002 is superseded by D-0005 but its status is 'accepted'")

    def test_superseded_without_replacement(self) -> None:
        self.edit("docs/decisions.md", "- Status: accepted", "- Status: superseded")
        self.assert_fails("D-0001 is marked superseded but no decided entry lists it")

    def test_impact_is_transitive_and_reaches_the_contract(self) -> None:
        out = self.assert_ok("impact", "D-0002").stdout
        self.assertIn("depth 1: D-0003", out)
        self.assertIn("depth 2: D-0004", out)
        self.assertIn("module 'render' cites D-0003", out)
        self.assertIn("rules entry 'BOUNDARY-001' cites D-0004", out)
        self.assertIn("decisions that rest on it: none", self.assert_ok("impact", "D-0004").stdout)
        self.assert_fails("D-0099 does not exist", "impact", "D-0099")


class ContractTest(ProjectCase):
    def test_unknown_module(self) -> None:
        contract = self.contract()
        contract["modules"]["ui"]["may_depend_on"] = ["buss"]
        self.write_contract(contract)
        self.assert_fails("may_depend_on names unknown module 'buss'")

    def test_policy_must_be_deny(self) -> None:
        contract = self.contract()
        contract["default_dependency_policy"] = "allow"
        self.write_contract(contract)
        self.assert_fails("default_dependency_policy must be 'deny'")

    def test_misspelled_directory_is_not_an_empty_module(self) -> None:
        contract = self.contract()
        contract["modules"]["ui"]["paths"] = ["src/uii"]
        self.write_contract(contract)
        self.assert_fails("path 'src/uii' is not a directory")

    def test_planned_module_may_lack_a_directory(self) -> None:
        contract = self.contract()
        contract["modules"]["audio"] = {"purpose": "Plays sound.", "paths": ["src/audio"], "planned": True,
                                        "may_depend_on": ["bus"], "decisions": ["D-0003"]}
        self.write_contract(contract)
        self.assert_ok("check")

    def test_overlapping_paths(self) -> None:
        contract = self.contract()
        (self.project / "src" / "ui" / "widgets").mkdir()
        contract["modules"]["widgets"] = {"purpose": "Controls.", "paths": ["src/ui/widgets"],
                                          "may_depend_on": [], "decisions": ["D-0003"]}
        self.write_contract(contract)
        self.assert_fails("overlap")

    def test_unclassified_source_file(self) -> None:
        (self.project / "src" / "helpers").mkdir()
        (self.project / "src" / "helpers" / "util.ts").write_text("export {};\n")
        self.assert_fails("'src/helpers/util.ts' belongs to no module")
        contract = self.contract()
        contract["ignore"] = ["src/helpers/*"]
        self.write_contract(contract)
        self.assert_ok("check")

    def test_module_cycle(self) -> None:
        contract = self.contract()
        contract["modules"]["bus"]["may_depend_on"] = ["ui"]
        self.write_contract(contract)
        self.assert_fails("module dependencies form a cycle")

    def test_rule_contradicting_allowed_edge(self) -> None:
        contract = self.contract()
        contract["rules"][0]["to"] = "bus"
        self.write_contract(contract)
        self.assert_fails("may_depend_on allows that edge")

    def test_rule_must_teach(self) -> None:
        contract = self.contract()
        del contract["rules"][0]["instead"]
        self.write_contract(contract)
        self.assert_fails("'instead' is required")

    def test_public_entry_must_exist_inside_module(self) -> None:
        contract = self.contract()
        contract["modules"]["ui"]["public_entry"] = "src/render/index.ts"
        self.write_contract(contract)
        self.assert_fails("public_entry must be a path inside the module")

    def test_contract_must_rest_on_accepted_decisions(self) -> None:
        contract = self.contract()
        contract["rules"][0]["decision"] = "D-0077"
        self.write_contract(contract)
        self.assert_fails("cites decision 'D-0077', which is not in docs/decisions.md")
        self.write_contract(self.contract())
        self.edit("docs/decisions.md", "- Status: accepted\n- Date: 2026-12-11\n- Decided by: human (tester)\n- Depends on: D-0003",
                  "- Status: retired\n- Date: 2026-12-11\n- Decided by: human (tester)\n- Depends on: D-0003")
        self.assert_fails("cites D-0004, which is retired")

    def test_stale_and_unowned_exceptions(self) -> None:
        contract = self.contract()
        contract["exceptions"] = [{"file": "src/ui/gone.ts", "to": "render", "decision": "D-0004", "review_by": "2999-01-01"}]
        self.write_contract(contract)
        result = self.assert_fails("remove exceptions that no longer apply")
        self.assertIn("owner is required", result.stderr)


class PlanAndAgentsTest(ProjectCase):
    def test_every_technique_needs_a_disposition(self) -> None:
        (self.project / "docs" / "verification.md").write_text(plan(skip=("Deploy", "Soak tests")))
        self.assert_fails("no disposition for 'Deploy / Soak tests'")

    def test_monitoring_is_tracked_per_phase(self) -> None:
        (self.project / "docs" / "verification.md").write_text(plan(skip=("Post-release", "Monitoring")))
        self.assert_fails("no disposition for 'Post-release / Monitoring'")

    def test_invalid_status_unknown_technique_and_placeholder(self) -> None:
        self.edit("docs/verification.md", "| Deploy | Load tests | not-applicable | fixture project |",
                  "| Deploy | Load tests | later | <command, trigger, or reason> |\n| Deploy | Vibes | adopted | x |")
        result = self.assert_fails("status 'later' is not one of")
        self.assertIn("'Deploy / Vibes' is not in the catalog", result.stderr)
        self.assertIn("state the command or mechanism", result.stderr)

    def test_static_analysis_must_be_adopted(self) -> None:
        (self.project / "docs" / "verification.md").write_text(plan({("Pre-production", "Static analysis"): "planned"}))
        self.assert_fails("'Pre-production / Static analysis' must be adopted")

    def test_agents_block_required(self) -> None:
        self.edit("AGENTS.md", "<!-- orchestrate:scaffold:end -->", "")
        self.assert_fails("expected exactly one block")

    def test_agents_block_must_reference_artifacts_and_be_filled_in(self) -> None:
        self.edit("AGENTS.md", "Ledger: docs/decisions.md.", "Run `<verify command>`.")
        result = self.assert_fails("does not mention docs/decisions.md")
        self.assertIn("still contains template placeholders", result.stderr)


class DiscoveryTest(ProjectCase):
    def write(self, **kwargs) -> None:
        (self.project / "docs" / "discovery.md").write_text(discovery(**kwargs))

    def test_missing_record(self) -> None:
        (self.project / "docs" / "discovery.md").unlink()
        self.assert_fails("docs/discovery.md: file is missing")

    def test_every_topic_needs_a_disposition(self) -> None:
        self.write(skip=("Architecture", "Failure modes and recovery"))
        self.assert_fails("no disposition for 'Architecture / Failure modes and recovery'")

    def test_decided_topic_must_cite_a_live_decision(self) -> None:
        topic = ("Quality", "Security and privacy")
        self.write(overrides={topic: ("decided", "we talked about it")})
        self.assert_fails("'Quality / Security and privacy' is decided but cites no decision id")
        self.write(overrides={topic: ("decided", "D-0099")})
        self.assert_fails("cites D-0099, which is not in docs/decisions.md")

    def test_deferred_topic_needs_owner_and_trigger_text(self) -> None:
        topic = ("Quality", "Performance and scale")
        self.write(overrides={topic: ("deferred", "<decision ids, owner and trigger, or reason>")})
        self.assert_fails("cite the decision ids (decided), the owner and trigger (deferred)")
        self.write(overrides={topic: ("deferred", "owner: tester; before the first external user")})
        self.assert_ok("check")

    def test_invalid_status(self) -> None:
        self.write(overrides={("People", "Ownership and approval"): ("tbd", "later")})
        self.assert_fails("status 'tbd' is not one of decided, deferred, not-applicable")


class OtherTablesTest(ProjectCase):
    def test_a_table_of_another_shape_is_not_the_disposition_table(self) -> None:
        # The discovery template itself carries a two-column table of risks.
        path = self.project / "docs" / "discovery.md"
        path.write_text(path.read_text() + "\n## Risks and edge cases\n\n| Risk or edge case | Handled by |\n|---|---|\n| A handler throws | D-0003 |\n")
        self.assert_ok("check")
        lines = path.read_text().splitlines()
        row = next(i for i, line in enumerate(lines) if line.startswith("| Product |"))
        lines[row] = lines[row].rsplit("|", 2)[0] + "|"   # a short row inside the disposition table is still an error
        path.write_text("\n".join(lines) + "\n")
        self.assert_fails("expected 4 cells")


class MarkerTest(ProjectCase):
    def test_unscaffolded_project_reports_no(self) -> None:
        result = self.assert_fails("the scaffold skill has not completed", "status")
        self.assertIn("scaffolded: no", result.stdout)

    def test_mark_then_status(self) -> None:
        result = self.mark()
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        marker = json.loads((self.project / ".orchestrate" / "scaffold.json").read_text())
        self.assertEqual(marker["schema"], "orchestrate-scaffold/v1")
        self.assertEqual(marker["mode"], "greenfield")
        self.assertEqual(marker["commands"]["verify"], "true")
        self.assertEqual((self.project / ".orchestrate" / "scaffold.py").read_bytes(), SCRIPT.read_bytes())

        # Other skills call the vendored copy, with no skill installed.
        vendored = subprocess.run([sys.executable, ".orchestrate/scaffold.py", "status"], cwd=self.project,
                                  capture_output=True, text=True)
        self.assertEqual(vendored.returncode, 0, vendored.stderr)
        self.assertIn("scaffolded: yes (greenfield", vendored.stdout)
        self.assertIn("verify: true", vendored.stdout)

    def test_status_detects_drift_after_marking(self) -> None:
        self.assertEqual(self.mark().returncode, 0)
        (self.project / "src" / "stray.ts").write_text("export {};\n")
        self.assert_fails("'src/stray.ts' belongs to no module", "status")

    def test_failing_gate_leaves_no_marker(self) -> None:
        self.assertEqual(self.mark().returncode, 0)
        self.edit("AGENTS.md", "Run `true`", "Run `false`")
        result = self.mark(verify="false")
        self.assertEqual(result.returncode, 1)
        self.assertIn("the verify command failed", result.stderr)
        self.assertFalse((self.project / ".orchestrate" / "scaffold.json").exists())

    def test_mark_requires_agents_to_state_the_verify_command(self) -> None:
        result = self.mark(verify="make verify")
        self.assertEqual(result.returncode, 1)
        self.assertIn("does not state the verify command 'make verify'", result.stderr)

    def test_mark_refuses_open_reviews(self) -> None:
        self.edit("docs/decisions.md", "- Status: accepted\n- Date: 2026-12-11\n- Decided by: human (tester)\n- Depends on: D-0003",
                  "- Status: needs-review\n- Date: 2026-12-11\n- Decided by: human (tester)\n- Depends on: D-0003")
        result = self.mark()
        self.assertEqual(result.returncode, 1)
        self.assertIn("must be resolved before the project is marked", result.stderr)

    def test_greenfield_starts_without_exceptions(self) -> None:
        (self.project / "src" / "ui" / "legacy.ts").write_text("export {};\n")
        contract = self.contract()
        contract["exceptions"] = [{"file": "src/ui/legacy.ts", "to": "render", "decision": "D-0004",
                                   "owner": "tester", "review_by": "2999-01-01"}]
        self.write_contract(contract)
        self.assertIn("starts with no boundary exceptions", self.mark().stderr)
        self.assertEqual(self.mark(mode="brownfield").returncode, 0)

    def test_hand_written_marker_is_not_enough(self) -> None:
        (self.project / ".orchestrate").mkdir()
        (self.project / ".orchestrate" / "scaffold.json").write_text('{"schema": "orchestrate-scaffold/v1"}')
        self.assert_fails("commands.verify is missing", "status")


class DriverInvariantsAndRiskTest(ProjectCase):
    FEATURES = ("# Features\n\n| Feature | Journey | Status | What the user can do |\n|---|---|---|---|\n"
                "| Zoom to a level | zoom-to-level | built | Jump the map to a zoom level they type. |\n"
                "| Pan the map | pan-map | built | Drag the map to another place. |\n")

    def driver(self, *journeys: str, smoke: str = "passed") -> str:
        """A fake driver: '--list' prints the journeys, 'smoke' reports the given status."""
        script = self.project / "tools" / "driver.py"
        script.parent.mkdir(exist_ok=True)
        script.write_text(
            "import json, sys\n"
            "if '--list' in sys.argv:\n    print(" + repr("\n".join(journeys)) + ")\n"
            "elif 'smoke' in sys.argv:\n"
            "    assert sys.argv[sys.argv.index('--out') + 1]\n"
            "    print('building...')\n"
            "    print(json.dumps({'journey': 'smoke', 'status': " + repr(smoke) + ", 'steps': []}, indent=2))\n"
            "    sys.exit(0 if " + repr(smoke) + " == 'passed' else 1)\n")
        return f'"{sys.executable}" tools/driver.py'

    def test_mark_needs_a_driver_or_a_real_reason(self) -> None:
        bare = self.tool("mark", "--mode", "greenfield", "--verify", "true", "--boundaries", "true", "--boundaries-self-test", "true")
        self.assertEqual(bare.returncode, 2)
        self.assertIn("--driver", bare.stderr)
        short = self.tool("mark", "--mode", "greenfield", "--verify", "true", "--boundaries", "true", "--boundaries-self-test", "true", "--no-driver", "n/a")
        self.assertEqual(short.returncode, 1)
        self.assertIn("--no-driver needs the reason", short.stderr)
        self.assertEqual(self.mark().returncode, 0)
        marker = json.loads((self.project / ".orchestrate" / "scaffold.json").read_text())
        self.assertEqual(marker["no_driver_reason"], NO_DRIVER)
        self.assertNotIn("driver", marker["commands"])

    def test_driver_must_list_smoke_and_every_built_journey(self) -> None:
        missing_map = self.mark("true", "brownfield", "--driver", self.driver("smoke", "zoom-to-level"))
        self.assertIn("docs/features.md: file is missing", missing_map.stderr)
        (self.project / "docs" / "features.md").write_text(self.FEATURES)
        partial = self.mark("true", "brownfield", "--driver", self.driver("smoke", "zoom-to-level"))
        self.assertEqual(partial.returncode, 1)
        self.assertIn("it does not list pan-map", partial.stderr)
        self.assertFalse((self.project / ".orchestrate" / "scaffold.json").exists())
        no_smoke = self.mark("true", "brownfield", "--driver", self.driver("zoom-to-level", "pan-map"))
        self.assertIn("it does not list smoke", no_smoke.stderr)
        command = self.driver("smoke", "zoom-to-level", "pan-map")
        result = self.mark("true", "brownfield", "--driver", command)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        marker = json.loads((self.project / ".orchestrate" / "scaffold.json").read_text())
        self.assertEqual(marker["commands"]["driver"], command)
        self.assertEqual(marker["paths"]["features"], "docs/features.md")
        self.assertNotIn("no_driver_reason", marker)
        self.assert_ok("status")
        (self.project / "docs" / "features.md").unlink()
        self.assert_fails("docs/features.md: file is missing", "status")

    def test_mark_runs_the_smoke_journey(self) -> None:
        (self.project / "docs" / "features.md").write_text(self.FEATURES)
        failing = self.mark("true", "brownfield", "--driver", self.driver("smoke", "zoom-to-level", "pan-map", smoke="failed"))
        self.assertEqual(failing.returncode, 1)
        self.assertIn("smoke' must start the product", failing.stderr)
        self.assertFalse((self.project / ".orchestrate" / "scaffold.json").exists())

    def test_greenfield_scaffold_builds_no_features(self) -> None:
        """Scaffold writes structure. Features start planned and get built later, one slice at a time."""
        path = self.project / "docs" / "features.md"
        path.write_text(self.FEATURES)
        built = self.mark("true", "greenfield", "--driver", self.driver("smoke", "zoom-to-level", "pan-map"))
        self.assertEqual(built.returncode, 1)
        self.assertIn("the feature with journey 'zoom-to-level' is built; a greenfield scaffold builds no features", built.stderr)
        path.write_text(self.FEATURES.replace("| built |", "| planned |"))
        early = self.mark("true", "greenfield", "--driver", self.driver("smoke", "zoom-to-level"))
        self.assertEqual(early.returncode, 1)
        self.assertIn("it lists zoom-to-level, which docs/features.md marks planned", early.stderr)
        result = self.mark("true", "greenfield", "--driver", self.driver("smoke"))
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assert_ok("status")

    def test_feature_map_rules(self) -> None:
        path = self.project / "docs" / "features.md"
        for text, needle in (
                (self.FEATURES + "| Pan the map | pan-again | built | Drag. |\n", "feature 'Pan the map' is empty or listed twice"),
                (self.FEATURES + "| Tilt | Tilt Map | built | Tilt the map. |\n", "journey 'Tilt Map' must be a name the driver accepts"),
                (self.FEATURES + "| Tilt | pan-map | built | Tilt the map. |\n", "journey 'pan-map' is listed twice"),
                (self.FEATURES + "| Tilt | smoke | built | Tilt the map. |\n", "journey 'smoke' is reserved"),
                (self.FEATURES + "| Tilt | tilt | done | Tilt the map. |\n", "status 'done' must be one of planned, built"),
                (self.FEATURES + "| Tilt | tilt | planned | <the outcome> |\n", "say what the user can do with 'Tilt'"),
                (self.FEATURES + "| Tilt | tilt | Tilt the map. |\n", "expected 4 cells"),
                ("# Features\n", "no features listed")):
            path.write_text(text)
            self.assert_fails(needle)
        path.write_text(self.FEATURES)
        self.assert_ok("check")
        template = (SKILL / "assets" / "features.md").read_text()
        path.write_text(template)
        self.assertEqual(self.tool("check").returncode, 1)

    def invariant_contract(self, **overrides) -> dict:
        contract = self.contract()
        contract["invariants"] = [{"id": "INV-001", "forbids": "Calling setTimeout directly.", "allowed_in": ["src/bus/scheduler.ts"],
                                   "why": "Timers leak across tests.", "instead": "Use scheduler.after() from the bus.",
                                   "decision": "D-0003", "fixture": "tools/fixtures/inv-001", **overrides}]
        return contract

    def test_invariants_need_a_fixture_a_decision_and_a_command(self) -> None:
        self.write_contract(self.invariant_contract())
        self.assert_fails("invariants[0]")
        (self.project / "tools" / "fixtures" / "inv-001").mkdir(parents=True)
        self.assert_ok("check")
        self.write_contract(self.invariant_contract(decision="D-0099"))
        self.assert_fails("invariants[0]")
        self.write_contract(self.invariant_contract(instead=""))
        self.assert_fails("invariants[0]")
        self.write_contract(self.invariant_contract())
        without = self.mark()
        self.assertEqual(without.returncode, 1)
        self.assertIn("declares invariants; pass --invariants", without.stderr)
        failing = self.mark("true", "greenfield", "--invariants", "false")
        self.assertIn("the invariants command failed", failing.stderr)
        self.assertEqual(self.mark("true", "greenfield", "--invariants", "true").returncode, 0)
        marker = json.loads((self.project / ".orchestrate" / "scaffold.json").read_text())
        self.assertEqual(list(marker["commands"]), ["boundaries", "boundaries_self_test", "invariants", "verify"])

    def test_risk_surfaces_and_suppressions_are_validated(self) -> None:
        contract = self.contract()
        contract["risk"] = [{"id": "RISK-001", "capability": "schema migration", "paths": ["db/migrations/*"], "why": "Runs once.", "decision": "D-0003"}]
        contract["suppressions"] = [r"tilekit-allow\("]
        self.write_contract(contract)
        self.assert_ok("check")
        contract["risk"].append(dict(contract["risk"][0]))
        self.write_contract(contract)
        self.assert_fails("risk[1]")
        contract["risk"] = [{"id": "RISK-001", "capability": "schema migration", "paths": [], "why": "Runs once.", "decision": "D-0003"}]
        self.write_contract(contract)
        self.assert_fails("risk[0]")
        contract["risk"] = []
        contract["suppressions"] = ["("]
        self.write_contract(contract)
        self.assert_fails("is not a valid regular expression")

    def test_a_modified_tool_is_reported(self) -> None:
        self.assertEqual(self.mark().returncode, 0)
        marker = json.loads((self.project / ".orchestrate" / "scaffold.json").read_text())
        self.assertEqual(len(marker["tool_sha256"]), 64)
        with (self.project / ".orchestrate" / "scaffold.py").open("a") as tool:
            tool.write("\n# a local patch that makes status always pass\n")
        self.assert_fails("differs from the copy the marker was written with", "status")

    def test_a_marker_from_the_previous_version_stays_valid(self) -> None:
        self.assertEqual(self.mark().returncode, 0)
        path = self.project / ".orchestrate" / "scaffold.json"
        marker = json.loads(path.read_text())
        for key in ("tool_sha256", "no_driver_reason"):
            marker.pop(key, None)
        marker["paths"].pop("features", None)
        marker["skill_version"] = "0.1.0"
        path.write_text(json.dumps(marker))
        self.assert_ok("status")

    def test_the_agents_block_is_a_short_entry_map(self) -> None:
        self.edit("AGENTS.md", "Run `true` before", "\n".join(f"Rule {n}." for n in range(scaffold.BLOCK_MAX_LINES)) + "\nRun `true` before")
        self.assert_fails(f"nonblank lines; the limit is {scaffold.BLOCK_MAX_LINES}")
        shipped = (SKILL / "assets" / "agents-block.md").read_text()
        self.assertLessEqual(sum(1 for line in shipped.splitlines()[1:-1] if line.strip()), scaffold.BLOCK_MAX_LINES)


class ArchiveTest(ProjectCase):
    def close_d2(self) -> None:
        ledger = self.project / "docs" / "decisions.md"
        ledger.write_text(LEDGER.replace("- Enforced by: tsconfig strict mode\n", "- Enforced by: tsconfig strict mode\n\nContext: Types.\n\n```text\n## D-0009: not a heading\n```\n")
                          .replace("## D-0002: TypeScript on Node\n\n- Status: accepted", "## D-0002: TypeScript on Node\n\n- Status: superseded")
                          .replace("- Depends on: D-0002", "- Depends on: D-0005")
                          + "\n## D-0005: Kotlin\n\n- Status: accepted\n- Date: 2026-12-12\n- Decided by: human (tester)\n- Depends on: none\n- Supersedes: D-0002\n- Enforced by: the build\n\nContext: Live text.\n")

    def test_closed_text_moves_and_the_ledger_stays_valid(self) -> None:
        self.close_d2()
        self.assertIn("archived 1 decision(s)", self.assert_ok("archive").stdout)
        ledger, archive = ((self.project / "docs" / n).read_text() for n in ("decisions.md", "decisions-archive.md"))
        self.assertIn("- Status: superseded", ledger)
        self.assertIn("Archived: docs/decisions-archive.md", ledger)
        self.assertNotIn("Context: Types.", ledger)
        self.assertIn("Context: Live text.", ledger)
        self.assertIn("## D-0002: TypeScript on Node\n\nContext: Types.", archive)
        self.assertIn("## D-0009: not a heading", archive)
        self.assert_ok("check")
        self.assertEqual(self.assert_ok("next-id").stdout.strip(), "D-0006")
        self.assertIn("nothing to archive", self.assert_ok("archive").stdout)
        self.assertEqual((self.project / "docs" / "decisions.md").read_text(), ledger)

    def test_a_lost_archive_entry_is_an_error(self) -> None:
        self.close_d2()
        self.assert_ok("archive")
        (self.project / "docs" / "decisions-archive.md").unlink()
        result = self.tool("check")
        self.assertEqual(result.returncode, 1)
        self.assertIn("D-0002 points to docs/decisions-archive.md, which does not have it", result.stderr)


class QuickVerifyTest(ProjectCase):
    def test_module_journeys_are_checked_against_the_feature_map(self) -> None:
        (self.project / "docs" / "features.md").write_text(
            "# Features\n\n| Feature | Journey | Status | What the user can do |\n|---|---|---|---|\n| Zoom | zoom | built | Zoom the map. |\n")
        contract = self.contract()
        contract["modules"]["ui"]["journeys"] = ["zom"]
        self.write_contract(contract)
        result = self.tool("check")
        self.assertIn("module 'ui' lists journey 'zom', which is not in docs/features.md", result.stderr)
        self.assertIn("no module lists the built journey 'zoom'", result.stderr)
        contract["modules"]["ui"]["journeys"] = ["zoom"]
        self.write_contract(contract)
        self.assert_ok("check")

    def test_the_marker_records_the_budget_and_the_quick_command(self) -> None:
        self.assertEqual(self.mark("true", "greenfield", "--verify-quick", "true", "--verify-budget", "120").returncode, 0)
        marker = json.loads((self.project / ".orchestrate" / "scaffold.json").read_text())
        self.assertEqual((marker["commands"]["verify_quick"], marker["verify_budget_seconds"]), ("true", 120))
        self.assert_ok("status")
        failed = self.mark("true", "greenfield", "--verify-quick", "false")
        self.assertEqual(failed.returncode, 1)
        self.assertIn("the verify_quick command failed", failed.stderr)

    def test_quick_needs_a_journey_list_in_every_module_when_there_is_a_driver(self) -> None:
        result = self.mark("true", "greenfield", "--driver", "true", "--verify-quick", "true")
        self.assertIn("--verify-quick needs the list 'journeys' in every module", result.stderr)

    def test_parallel_runs_must_not_share_a_resource(self) -> None:
        driver = self.project / "drive.py"
        driver.write_text("import json, os, sys, time\nif sys.argv[1] == '--list':\n    print('smoke'); sys.exit()\n"
                          "os.mkdir('device')\ntime.sleep(1)\nos.rmdir('device')\nprint(json.dumps({'journey': 'smoke', 'status': 'passed'}))\n")
        (self.project / "docs" / "features.md").write_text(
            "# Features\n\n| Feature | Journey | Status | What the user can do |\n|---|---|---|---|\n| Zoom | zoom | planned | Zoom the map. |\n")
        command = f'"{sys.executable}" drive.py'
        self.assertEqual(self.mark("true", "greenfield", "--driver", command).returncode, 0)
        shared = self.mark("true", "greenfield", "--driver", command, "--driver-parallel", "2")
        self.assertEqual(shared.returncode, 1)
        self.assertIn("also with 2 runs at the same time", shared.stderr)


class ShippedContentTest(unittest.TestCase):
    def test_tool_version_follows_release(self) -> None:
        release = json.loads((ROOT / "release.json").read_text())
        self.assertEqual(scaffold.VERSION, release["packages"][0]["version"])

    def test_catalog_is_listed_in_template_and_reference(self) -> None:
        template = (SKILL / "assets" / "verification.md").read_text()
        reference = (SKILL / "references" / "verification-catalog.md").read_text()
        for phase, names in scaffold.CATALOG.items():
            self.assertIn(f"## {phase}", reference)
            for name in names:
                with self.subTest(phase=phase, technique=name):
                    self.assertIn(f"| {phase} | {name} |", template)
                    self.assertIn(f"| {name} |", reference)

    def test_topics_are_listed_in_template_and_covered_by_the_interview(self) -> None:
        template = (SKILL / "assets" / "discovery.md").read_text()
        for area, topics in scaffold.TOPICS.items():
            for topic in topics:
                with self.subTest(area=area, topic=topic):
                    self.assertIn(f"| {area} | {topic} |", template)

    def test_templates_carry_the_markers_and_ledger_format(self) -> None:
        block = (SKILL / "assets" / "agents-block.md").read_text()
        self.assertTrue(block.startswith(scaffold.BLOCK_BEGIN))
        self.assertTrue(block.rstrip().endswith(scaffold.BLOCK_END))
        report = scaffold.Report()
        decisions = scaffold.parse_ledger((SKILL / "assets" / "decisions.md").read_text(), report)
        self.assertEqual(list(decisions), ["D-0001"])
        self.assertEqual(set(decisions["D-0001"]["fields"]), set(scaffold.LEDGER_FIELDS))
        self.assertEqual(report.errors, [])

    def test_documented_examples_are_valid(self) -> None:
        # The contract and marker examples in the references must match what the tool accepts and writes.
        contract_doc = (SKILL / "references" / "architecture-contract.md").read_text()
        example = json.loads(contract_doc.split("```json\n", 1)[1].split("```", 1)[0])
        with tempfile.TemporaryDirectory() as tmp:
            project = Path(tmp)
            for module in example["modules"].values():
                (project / module["paths"][0]).mkdir(parents=True)
                (project / module["public_entry"]).write_text("export {};\n")
            for invariant in example["invariants"]:
                (project / invariant["fixture"]).mkdir(parents=True)
            (project / "architecture.json").write_text(json.dumps(example))
            accepted = {"status": "accepted"}
            report = scaffold.Report()
            scaffold.load_contract(project, {f"D-000{n}": accepted for n in range(1, 6)}, report)
            self.assertEqual(report.errors, [])
        marker_doc = (SKILL / "references" / "scaffold-marker.md").read_text()
        marker = json.loads(marker_doc.split("```json\n", 1)[1].split("```", 1)[0])
        self.assertEqual(marker["schema"], scaffold.MARKER_SCHEMA)
        self.assertEqual(marker["skill_version"], scaffold.VERSION)
        self.assertEqual(marker["paths"]["tool"], scaffold.TOOL)


if __name__ == "__main__":
    unittest.main()
