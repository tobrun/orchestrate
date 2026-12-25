"""Deterministic repository checks. Agent behavior is evaluated under evals/."""

from __future__ import annotations

import json
import re
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


VERSION = json.loads((ROOT / "release.json").read_text())["packages"][0]["version"]


def run(*args: str, cwd: Path = ROOT) -> subprocess.CompletedProcess:
    return subprocess.run([sys.executable, *args], cwd=cwd, capture_output=True, text=True)


class GeneratedWrappersTest(unittest.TestCase):
    def test_wrappers_are_current(self) -> None:
        result = run("scripts/build_wrappers.py", "--check")
        self.assertEqual(result.returncode, 0, result.stderr)

    def test_manifest_versions_follow_release(self) -> None:
        release = json.loads((ROOT / "release.json").read_text())
        version = release["packages"][0]["version"]
        for rel in ("plugin.json", ".claude-plugin/plugin.json"):
            with self.subTest(manifest=rel):
                self.assertEqual(json.loads((ROOT / rel).read_text())["version"], version)

    def test_portable_manifest_has_no_compatibility_fields(self) -> None:
        manifest = json.loads((ROOT / "plugin.json").read_text())
        self.assertNotIn("skills", manifest)
        self.assertNotIn("interface", manifest)


class SkillStructureTest(unittest.TestCase):
    def test_validator_passes(self) -> None:
        result = run("scripts/validate.py")
        self.assertEqual(result.returncode, 0, result.stderr)

    def test_skill_is_self_contained_after_relocation(self) -> None:
        # Copy each skill alone into a directory with spaces, as an installer would,
        # and confirm every referenced resource travelled with it.
        with tempfile.TemporaryDirectory(prefix="skill root ") as tmp:
            for skill in (ROOT / "skills").iterdir():
                dest = Path(tmp) / skill.name
                shutil.copytree(skill, dest)
                body = (dest / "SKILL.md").read_text()
                mentioned = set(re.findall(r"\b(?:references|scripts|assets)/[\w-]+\.\w+", body))
                for ref in sorted(mentioned):
                    with self.subTest(skill=skill.name, ref=ref):
                        self.assertTrue((dest / ref).exists())
                # A reference or template that SKILL.md never names is text no agent is told to read.
                shipped = {str(f.relative_to(dest)) for d in ("references", "assets") for f in (dest / d).glob("*.md")}
                with self.subTest(skill=skill.name):
                    self.assertEqual(shipped - mentioned, set())

    def test_every_skill_carries_the_same_language_rule(self) -> None:
        # Skills are self-contained, so the rule is repeated in each one; this keeps the copies identical.
        sections = {}
        for skill in sorted((ROOT / "skills").iterdir()):
            body = (skill / "SKILL.md").read_text()
            with self.subTest(skill=skill.name):
                self.assertEqual(body.count("\n## Language\n"), 1)
                section = body.split("\n## Language\n", 1)[1].split("\n## ", 1)[0]
                self.assertIn("Simplified Technical English (ASD-STE100)", section)
                sections[skill.name] = section
        self.assertEqual(len(set(sections.values())), 1, sorted(sections))
        block = (ROOT / "skills/scaffold/assets/agents-block.md").read_text()
        self.assertIn("Simplified Technical English (ASD-STE100)", block)


class ValidatorRejectsBrokenInputTest(unittest.TestCase):
    """The gates must fail on the mistakes they exist to catch."""

    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.repo = Path(self._tmp.name) / "repo"
        shutil.copytree(ROOT, self.repo, ignore=shutil.ignore_patterns(".git", ".venv", "__pycache__"))
        self.skill_md = self.repo / "skills" / "orchestrate" / "SKILL.md"

    def tearDown(self) -> None:
        self._tmp.cleanup()

    def mutate_skill(self, old: str, new: str) -> None:
        text = self.skill_md.read_text()
        self.assertIn(old, text)
        self.skill_md.write_text(text.replace(old, new, 1))

    def assert_validation_error(self, needle: str) -> None:
        result = run("scripts/validate.py", cwd=self.repo)
        self.assertEqual(result.returncode, 1, result.stdout)
        self.assertIn(needle, result.stderr)

    def test_unquoted_metadata_version(self) -> None:
        self.mutate_skill(f'version: "{VERSION}"', "version: 0.1")
        self.assert_validation_error("must be a quoted string")

    def test_duplicate_frontmatter_key(self) -> None:
        self.mutate_skill("license: MIT", "license: MIT\nlicense: Apache-2.0")
        self.assert_validation_error("duplicate key")

    def test_non_standard_field(self) -> None:
        self.mutate_skill("license: MIT", "license: MIT\nuser-invocable: true")
        self.assert_validation_error("non-standard field 'user-invocable'")

    def test_missing_reference(self) -> None:
        self.mutate_skill("Read references/slicing.md.", "Read references/missing.md.")
        self.assert_validation_error("'references/missing.md' does not exist")

    def test_name_folder_mismatch(self) -> None:
        self.mutate_skill("name: orchestrate", "name: orchestrator")
        self.assert_validation_error("does not match folder")

    def test_version_drift_from_release(self) -> None:
        release = self.repo / "release.json"
        release.write_text(release.read_text().replace(f'"{VERSION}"', '"9.9.9"'))
        self.assert_validation_error("!= release.json")
        result = run("scripts/build_wrappers.py", "--check", cwd=self.repo)
        self.assertEqual(result.returncode, 1)
        self.assertIn("plugin.json", result.stderr)

    def test_release_mode_rejects_todo(self) -> None:
        if "TODO" not in self.skill_md.read_text():
            self.skipTest("no TODO markers remain")
        result = run("scripts/validate.py", "--release", cwd=self.repo)
        self.assertEqual(result.returncode, 1)


if __name__ == "__main__":
    unittest.main()
