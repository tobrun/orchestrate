"""Deterministic checks for skills/publish/scripts/publish.py.

GitHub is replaced by a local bare repository as origin and a stand-in `gh` on PATH,
so pushes and the evidence branch are real git operations and only the API is simulated.
"""

from __future__ import annotations

import json
import os
import shutil
import stat
import subprocess
import sys
from pathlib import Path

from test_scaffold_script import ROOT
from test_verify_script import VerifyCase, verify

SKILL = ROOT / "skills" / "publish"
SCRIPT = SKILL / "scripts" / "publish.py"

sys.path.insert(0, str(SCRIPT.parent))
import publish

FAKE_GH = r'''#!/usr/bin/env python3
import json, os, subprocess, sys
state_path, origin = os.environ["FAKE_GH_STATE"], os.environ["FAKE_GH_ORIGIN"]
state = json.load(open(state_path))
args = sys.argv[1:]
state["calls"].append(args)
def save(): json.dump(state, open(state_path, "w"))
def option(name):
    return args[args.index(name) + 1] if name in args else None
def head(branch):
    r = subprocess.run(["git", "--git-dir", origin, "rev-parse", "-q", "--verify", "refs/heads/" + branch], capture_output=True, text=True)
    return r.stdout.strip() or None
save()
if args[:2] == ["auth", "status"]:
    sys.exit(0 if state["auth"] else 1)
if args[:2] == ["repo", "view"]:
    print(json.dumps({"nameWithOwner": "acme/tilekit", "url": "https://github.com/acme/tilekit", "defaultBranchRef": {"name": "main"}}))
elif args[:2] == ["pr", "view"]:
    pr = state["prs"].get(args[2])
    if not pr: sys.exit(1)
    print(json.dumps({**pr, "headRefOid": state.get("force_head") or head(args[2])}))
elif args[:2] == ["pr", "create"]:
    branch = option("--head")
    state["prs"][branch] = {"number": 42, "state": "OPEN", "url": "https://github.com/acme/tilekit/pull/42", "isDraft": "--draft" in args,
                            "title": option("--title"), "base": option("--base"), "body": open(option("--body-file")).read()}
    save()
elif args[:2] == ["pr", "edit"]:
    pr = next(p for p in state["prs"].values() if str(p["number"]) == args[2])
    pr.update(title=option("--title"), body=open(option("--body-file")).read())
    save()
elif args[0] == "api":
    path, ref = args[1].split("/contents/", 1)[1].split("?ref=")
    sys.exit(subprocess.run(["git", "--git-dir", origin, "cat-file", "-e", f"{ref}:{path}"], capture_output=True).returncode)
else:
    sys.exit(f"fake gh: unsupported {args}")
'''

DESCRIPTION = """## Intent

Add a toolbar constant so the ui can render a toolbar.

Requested review: the module placement.

<!-- orchestrate:evidence -->

## What changed

One new file, src/ui/toolbar.ts.

<!-- orchestrate:verification -->

## Risk and limits

Not exercised in a browser.

<!-- orchestrate:snapshot -->
"""

PNG = b"\x89PNG\r\n\x1a\n" + b"\0" * 64


class PublishCase(VerifyCase):
    def setUp(self) -> None:
        super().setUp()
        base = Path(self._tmp.name).parent / (Path(self._tmp.name).name + "-remote")
        base.mkdir()
        self.addCleanup(shutil.rmtree, base, True)
        self.origin = base / "origin.git"
        subprocess.run(["git", "init", "-q", "--bare", str(self.origin)], check=True)
        self.git("remote", "add", "origin", str(self.origin))
        self.git("push", "-q", "origin", "main")
        self.git("config", "user.name", "t")
        self.git("config", "user.email", "t@example.invalid")
        bin_dir = base / "bin"
        bin_dir.mkdir()
        gh = bin_dir / "gh"
        gh.write_text(FAKE_GH.replace("#!/usr/bin/env python3", f"#!{sys.executable}"))
        gh.chmod(gh.stat().st_mode | stat.S_IEXEC)
        self.state = base / "gh-state.json"
        self.state.write_text(json.dumps({"auth": True, "prs": {}, "calls": []}))
        self.env = {**os.environ, "PATH": f"{bin_dir}{os.pathsep}{os.environ['PATH']}",
                    "FAKE_GH_STATE": str(self.state), "FAKE_GH_ORIGIN": str(self.origin)}
        self.captures = base / "captures"
        self.captures.mkdir()
        self.pub_dir = self.project / ".orchestrate" / "publish"

    # -- helpers
    def gh_state(self) -> dict:
        return json.loads(self.state.read_text())

    def publish(self, *args: str) -> subprocess.CompletedProcess:
        return subprocess.run([sys.executable, str(SCRIPT), *args, "--root", str(self.project)], capture_output=True, text=True, env=self.env)

    def ok(self, *args: str) -> subprocess.CompletedProcess:
        result = self.publish(*args)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        return result

    def blocked(self, needle: str, *args: str) -> None:
        result = self.publish(*args)
        self.assertEqual(result.returncode, 3, result.stdout + result.stderr)
        self.assertIn(needle, result.stderr)

    def verified_change(self, branch: bool = True, reviews: bool = True) -> None:
        if branch:
            self.git("checkout", "-q", "-b", "toolbar")
        self.change_source()
        self.start()
        self.assertEqual(self.verify("gates").returncode, 0)
        if reviews:
            self.all_reviews()
        self.verify("report")

    def capture(self, name: str = "after.png", data: bytes = PNG) -> str:
        path = self.captures / name
        path.write_bytes(data)
        return str(path)

    def add_evidence(self, kind: str = "screenshot", file: str | None = None, *extra: str) -> subprocess.CompletedProcess:
        return self.publish("evidence", "--kind", kind, "--file", file or self.capture(), "--claim", "The toolbar constant is exported",
                            "--method", "node -e \"import('./src/ui/toolbar.ts')\"", "--boundary", "Does not show a rendered toolbar", *extra)

    def commit(self) -> None:
        self.git("add", "-A")
        self.git("commit", "-q", "-m", "Add toolbar constant")

    def ready(self) -> None:
        self.verified_change()
        self.ok("start")
        self.assertEqual(self.add_evidence().returncode, 0)
        (self.pub_dir / "description.md").write_text(DESCRIPTION)
        self.commit()


class StartTest(PublishCase):
    def test_requires_a_verify_report(self) -> None:
        self.git("checkout", "-q", "-b", "toolbar")
        self.change_source()
        self.blocked("run the verify skill first", "start")

    def test_refuses_a_failed_verdict(self) -> None:
        self.verified_change()
        self.review("tests", "failed", [{"severity": "blocking", "basis": "regression", "summary": "x", "evidence": "y"}])
        self.verify("report")
        self.blocked("verdict is fail", "start")

    def test_incomplete_needs_explicit_permission(self) -> None:
        self.verified_change(reviews=False)
        self.blocked("verdict is incomplete", "start")
        self.ok("start", "--allow-incomplete")
        self.assertEqual(json.loads((self.pub_dir / "run.json").read_text())["verdict"], "incomplete")

    def test_refuses_code_that_changed_after_verification(self) -> None:
        self.verified_change()
        (self.project / "src" / "ui" / "toolbar.ts").write_text("export const toolbar = 2;\n")
        self.blocked("describes different code", "start")

    def test_requires_authenticated_gh(self) -> None:
        self.verified_change()
        self.state.write_text(json.dumps({"auth": False, "prs": {}, "calls": []}))
        self.blocked("not authenticated", "start")

    def test_run_directory_is_invisible_to_git_and_committing_keeps_the_hash(self) -> None:
        self.verified_change()
        self.ok("start")
        self.assertEqual(self.git("status", "--porcelain").strip(), "?? src/ui/toolbar.ts")
        self.commit()
        self.assertEqual(publish.candidate(self.project), json.loads((self.pub_dir / "run.json").read_text())["candidate"])

    def test_hash_matches_the_verify_skill(self) -> None:
        self.verified_change()
        self.assertEqual(publish.candidate(self.project), verify.candidate_id(verify.manifest(self.project)))


class AttributionTest(PublishCase):
    def test_refuses_a_trailer_the_repository_does_not_use(self) -> None:
        self.verified_change()
        self.ok("start")
        self.add_evidence()
        (self.pub_dir / "description.md").write_text(DESCRIPTION)
        self.git("add", "-A")
        self.git("commit", "-q", "-m", "Add toolbar constant\n\nCo-Authored-By: Some Agent <noreply@example.invalid>")
        self.blocked("an authorship trailer this repository's history does not use", "open", "--title", "Add toolbar constant")
        # Rewording keeps the tree, so the verified candidate still matches.
        self.git("commit", "-q", "--amend", "-m", "Add toolbar constant")
        self.ok("open", "--title", "Add toolbar constant")

    def test_allows_a_trailer_the_repository_already_uses(self) -> None:
        self.git("commit", "-q", "--allow-empty", "-m", "Earlier work\n\nCo-authored-by: A Colleague <c@example.invalid>")
        self.git("push", "-q", "origin", "HEAD")
        self.verified_change()
        self.ok("start")
        self.add_evidence()
        (self.pub_dir / "description.md").write_text(DESCRIPTION)
        self.git("add", "-A")
        self.git("commit", "-q", "-m", "Add toolbar constant\n\nCo-Authored-By: Some Agent <noreply@example.invalid>")
        self.ok("open", "--title", "Add toolbar constant")

    def test_refuses_a_tool_footer_in_the_description(self) -> None:
        self.ready()
        (self.pub_dir / "description.md").write_text(DESCRIPTION.rstrip("\n") + "\n\nGenerated with [Some Tool](https://example.invalid)\n")
        self.blocked("ends with a tool attribution line", "open", "--title", "Add toolbar constant")


class EvidenceTest(PublishCase):
    def setUp(self) -> None:
        super().setUp()
        self.verified_change()
        self.ok("start")

    def test_records_and_copies(self) -> None:
        self.assertEqual(self.add_evidence("screenshot", None, "--before", self.capture("before.png"), "--conditions", "Node 24").returncode, 0)
        item = json.loads((self.pub_dir / "evidence.json").read_text())["items"][0]
        self.assertEqual((item["file"], item["before"]), ("01-the-toolbar-constant-is-exported.png", "01-the-toolbar-constant-is-exported-before.png"))
        self.assertTrue((self.pub_dir / "evidence" / item["file"]).is_file())
        self.assertEqual(self.git("status", "--porcelain").strip(), "?? src/ui/toolbar.ts")

    def test_rejects_wrong_type_empty_and_oversized_files(self) -> None:
        result = self.add_evidence("screenshot", self.capture("notes.txt", b"hello"))
        self.assertIn("screenshot file must be one of", result.stderr)
        self.assertIn("is empty", self.add_evidence("screenshot", self.capture("empty.png", b"")).stderr)
        self.assertIn("the limit is 10 MB", self.add_evidence("screenshot", self.capture("big.png", b"\0" * (publish.IMAGE_LIMIT + 1))).stderr)
        self.assertIn("--preview applies to videos only", self.add_evidence("screenshot", None, "--preview", self.capture("p.gif")).stderr)

    def test_requires_method_and_boundary(self) -> None:
        result = self.publish("evidence", "--kind", "screenshot", "--file", self.capture(), "--claim", "c", "--method", "m", "--boundary", " ")
        self.assertIn("--boundary must not be empty", result.stderr)

    def test_transcript_with_a_credential_is_refused(self) -> None:
        secret = "token: ghp_" + "a" * 36 + "\n"
        result = self.add_evidence("transcript", self.capture("run.log", secret.encode()))
        self.assertEqual(result.returncode, 3)
        self.assertIn("looks like a credential", result.stderr)
        self.assertEqual(list((self.pub_dir / "evidence").iterdir()), [])

    def test_stale_after_code_change(self) -> None:
        (self.project / "src" / "ui" / "toolbar.ts").write_text("export const toolbar = 3;\n")
        self.assertIn("the code changed since it was verified", self.add_evidence().stderr)


class OpenTest(PublishCase):
    def test_opens_a_pull_request_with_evidence(self) -> None:
        self.ready()
        self.ok("open", "--title", "Add toolbar constant")
        pr = self.gh_state()["prs"]["toolbar"]
        result = json.loads((self.pub_dir / "result.json").read_text())
        self.assertEqual((result["action"], result["number"], result["draft"], result["problems"]), ("opened", 42, False, []))
        self.assertEqual((pr["title"], pr["base"]), ("Add toolbar constant", "main"))

        # The branch and the evidence are really on the remote, and the working tree is untouched.
        head = self.git("rev-parse", "HEAD").strip()
        remote = lambda ref: subprocess.run(["git", "--git-dir", str(self.origin), "rev-parse", ref], capture_output=True, text=True).stdout.strip()
        self.assertEqual(remote("refs/heads/toolbar"), head)
        self.assertEqual(remote("refs/heads/orchestrate-evidence/toolbar"), result["evidence_commit"])
        self.assertEqual(self.git("status", "--porcelain").strip(), "")
        self.assertEqual(self.git("rev-parse", "--abbrev-ref", "HEAD").strip(), "toolbar")

        body = pr["body"]
        image = f"https://github.com/acme/tilekit/blob/{result['evidence_commit']}/01-the-toolbar-constant-is-exported.png?raw=true"
        self.assertIn(f"![The toolbar constant is exported]({image})", body)
        self.assertIn("- What it does not show: Does not show a rendered toolbar", body)
        self.assertIn("Verdict: **pass**", body)
        self.assertIn("| spec | passed |", body)
        self.assertIn(f"| Head | `{head}` |", body)
        self.assertIn(f"| Candidate hash | `{result['candidate']}` |", body)
        for marker in publish.MARKERS:
            self.assertNotIn(marker, body)
        self.assertLess(body.index("## Intent"), body.index("## Evidence"))
        self.assertLess(body.index("## Evidence"), body.index("## What changed"))

    def test_second_run_updates_the_same_pull_request(self) -> None:
        self.ready()
        self.ok("open", "--title", "Add toolbar constant")
        first = json.loads((self.pub_dir / "result.json").read_text())["evidence_commit"]
        self.ok("open", "--title", "Add toolbar constant to ui")
        result = json.loads((self.pub_dir / "result.json").read_text())
        self.assertEqual(result["action"], "updated")
        self.assertEqual(self.gh_state()["prs"]["toolbar"]["title"], "Add toolbar constant to ui")
        self.assertEqual(len([c for c in self.gh_state()["calls"] if c[:2] == ["pr", "create"]]), 1)
        parents = subprocess.run(["git", "--git-dir", str(self.origin), "rev-parse", f"{result['evidence_commit']}^"], capture_output=True, text=True)
        self.assertEqual(parents.stdout.strip(), first)  # evidence history is appended, never force-pushed

    def test_dry_run_pushes_nothing(self) -> None:
        self.ready()
        self.assertIn("nothing was pushed", self.ok("open", "--title", "Add toolbar constant", "--dry-run").stdout)
        self.assertTrue((self.pub_dir / "body.md").is_file())
        self.assertEqual(self.gh_state()["prs"], {})
        refs = subprocess.run(["git", "--git-dir", str(self.origin), "for-each-ref", "--format=%(refname)"], capture_output=True, text=True).stdout.split()
        self.assertEqual(refs, ["refs/heads/main"])

    def test_requires_evidence(self) -> None:
        self.verified_change()
        self.ok("start")
        (self.pub_dir / "description.md").write_text(DESCRIPTION)
        self.commit()
        self.blocked("without verifiable evidence is not published", "open", "--title", "T")

    def test_transcript_only_needs_a_stated_reason(self) -> None:
        self.verified_change()
        self.ok("start")
        self.assertEqual(self.add_evidence("transcript", self.capture("run.log", b"line\n" * 100)).returncode, 0)
        (self.pub_dir / "description.md").write_text(DESCRIPTION)
        self.commit()
        self.blocked("no screenshot or video is recorded", "open", "--title", "T")
        self.blocked("no screenshot or video is recorded", "open", "--title", "T", "--no-visual", "n/a")
        self.ok("open", "--title", "T", "--no-visual", "A constant with no rendered surface yet.")
        body = self.gh_state()["prs"]["toolbar"]["body"]
        self.assertIn("No screenshot or video is attached: A constant with no rendered surface yet.", body)
        self.assertIn("last 60 of 100 lines", body)

    def test_video_links_the_recording_behind_its_preview(self) -> None:
        self.verified_change()
        self.ok("start")
        self.assertEqual(self.add_evidence("video", self.capture("run.mp4", b"\0" * 32), "--preview", self.capture("run.gif", b"GIF89a" + b"\0" * 16)).returncode, 0)
        (self.pub_dir / "description.md").write_text(DESCRIPTION)
        self.commit()
        self.ok("open", "--title", "T")
        body = self.gh_state()["prs"]["toolbar"]["body"]
        self.assertRegex(body, r"\[!\[preview of the recording\]\(https://github.com/acme/tilekit/blob/[0-9a-f]{40}/01-[a-z-]+-preview\.gif\?raw=true\)\]\(https://github.com/acme/tilekit/blob/[0-9a-f]{40}/01-[a-z-]+\.mp4\)")

    def test_description_must_be_complete(self) -> None:
        self.ready()
        cases = {
            "is missing; write it from the template": None,
            "template placeholders in {{ }} remain": (SKILL / "assets" / "description.md").read_text(),
            "section '## Risk and limits' is missing": DESCRIPTION.replace("## Risk and limits", "## Notes"),
            "section '## What changed' is empty": DESCRIPTION.replace("One new file, src/ui/toolbar.ts.", ""),
            "marker '<!-- orchestrate:evidence -->' must appear exactly once": DESCRIPTION.replace("<!-- orchestrate:evidence -->", ""),
        }
        for message, text in cases.items():
            with self.subTest(message=message):
                path = self.pub_dir / "description.md"
                path.unlink(missing_ok=True) if text is None else path.write_text(text)
                self.blocked(message, "open", "--title", "T")
        self.assertEqual(self.gh_state()["prs"], {})

    def test_refuses_default_branch_dirty_tree_and_changed_code(self) -> None:
        self.verified_change(branch=False)
        self.ok("start")
        self.add_evidence()
        (self.pub_dir / "description.md").write_text(DESCRIPTION)
        self.blocked("must be committed on its own branch, not on 'main'", "open", "--title", "T")
        self.git("checkout", "-q", "-b", "toolbar")
        self.blocked("uncommitted changes; commit the verified candidate first", "open", "--title", "T")
        (self.project / "src" / "ui" / "toolbar.ts").write_text("export const toolbar = 9;\n")
        self.commit()
        self.blocked("the code changed since it was verified", "open", "--title", "T")

    def test_incomplete_verdict_is_forced_to_draft_with_a_banner(self) -> None:
        self.verified_change(reviews=False)
        self.ok("start", "--allow-incomplete")
        self.add_evidence()
        (self.pub_dir / "description.md").write_text(DESCRIPTION)
        self.commit()
        self.ok("open", "--title", "T")
        pr = self.gh_state()["prs"]["toolbar"]
        self.assertTrue(pr["isDraft"])
        self.assertTrue(pr["body"].startswith("> **Verification is incomplete.**"))
        self.assertIn("required review 'spec' is missing", pr["body"])

    def test_post_check_catches_a_head_mismatch(self) -> None:
        self.ready()
        state = self.gh_state()
        state["force_head"] = "0" * 40
        self.state.write_text(json.dumps(state))
        self.blocked("did not pass its post-check", "open", "--title", "T")
        self.assertIn("expected", json.loads((self.pub_dir / "result.json").read_text())["problems"][0])


class JourneyTest(PublishCase):
    """In a project with a product driver, evidence names the journey the driver walked."""

    def setUp(self) -> None:
        super().setUp()
        (self.project / "docs" / "features.md").write_text(
            "# Features\n\n| Feature | Journey | Status | What the user can do |\n|---|---|---|---|\n| Toolbar | show-toolbar | built | See the toolbar. |\n")
        (self.project / "tools").mkdir()
        (self.project / "tools" / "driver.py").write_text(
            "import json, sys\nif '--list' in sys.argv:\n    print('smoke\\nshow-toolbar')\n"
            "else:\n    print(json.dumps({'journey': sys.argv[1], 'status': 'passed', 'steps': []}))\n")
        self.driver = f'"{sys.executable}" tools/driver.py'
        marked = self.mark("true", "brownfield", "--driver", self.driver)
        self.assertEqual(marked.returncode, 0, marked.stdout + marked.stderr)
        self.git("add", "-A")
        self.git("commit", "-q", "-m", "driver")
        self.git("push", "-q", "origin", "main")

    def test_open_refuses_evidence_that_names_no_journey(self) -> None:
        self.ready()
        self.blocked("this project has a product driver", "open", "--title", "Add toolbar constant")
        self.blocked("this project has a product driver", "open", "--title", "Add toolbar constant", "--no-journey", "none")
        self.ok("open", "--title", "Add toolbar constant", "--dry-run", "--no-journey", "The change is an internal constant no journey reaches.")
        body = (self.pub_dir / "body.md").read_text()
        self.assertIn("No journey was run through the product driver: The change is an internal constant no journey reaches.", body)

    def test_a_journey_is_recorded_rendered_and_reported(self) -> None:
        self.verified_change()
        self.ok("start")
        bad = self.add_evidence("screenshot", None, "--journey", "Show Toolbar")
        self.assertIn("--journey must be the journey's name", bad.stderr)
        self.assertEqual(self.add_evidence("screenshot", None, "--journey", "show-toolbar").returncode, 0)
        (self.pub_dir / "description.md").write_text(DESCRIPTION)
        self.commit()
        self.blocked("--no-journey contradicts the evidence", "open", "--title", "Add toolbar constant", "--no-journey", "No journey covers this internal change.")
        self.ok("open", "--title", "Add toolbar constant")
        body = (self.pub_dir / "body.md").read_text()
        self.assertIn(f"- Journey: `show-toolbar`, run through the product driver `{self.driver}`", body)
        result = json.loads((self.pub_dir / "result.json").read_text())
        self.assertEqual(result["evidence"][0]["journey"], "show-toolbar")
        events = [json.loads(line) for line in (self.project / ".orchestrate" / "history" / "events.jsonl").read_text().splitlines()]
        published = [e for e in events if e["event"] == "publish"]
        self.assertEqual(len(published), 1)
        self.assertEqual((published[0]["tool"], published[0]["number"], published[0]["journeys"]), ("publish", 42, ["show-toolbar"]))


class MergeDangerAndBehaviorTest(PublishCase):
    def test_merge_danger_line(self) -> None:
        risk = [{"id": "RISK-001", "capability": "schema migration", "files": ["db/migrations/1.sql"]}]
        self.assertIsNone(publish.merge_danger({"reversibility": "two-way", "risk": []}))
        self.assertEqual(publish.merge_danger({"risk": risk}),
                         "> **Risk surfaces touched:** schema migration (RISK-001). Reviewed by separate reviewers including security; see Verification.")
        one_way = publish.merge_danger({"reversibility": "one-way", "undo": "Restore from the nightly backup.", "risk": risk})
        self.assertTrue(one_way.startswith("> **Merge danger: this change is one-way.** It cannot be fully undone by reverting the pull request. Restore from the nightly backup."))
        self.assertIn("Risk surfaces touched: schema migration (RISK-001).", one_way)

    def test_one_way_change_puts_the_danger_and_the_behavior_model_in_the_description(self) -> None:
        self.git("checkout", "-q", "-b", "toolbar")
        self.change_source()
        task = ("Add a toolbar constant to ui.\n\n- Reversibility: one-way\n\nUndo: Nothing restores the old export name.\n\n"
                "Behavior:\n\n```mermaid\nstateDiagram-v2\n  [*] --> Hidden\n  Hidden --> Shown: open\n```\n")
        started = self.verify("start", "--no-gates", "--task-text", task)
        self.assertEqual(started.returncode, 0, started.stderr)
        self.assertEqual(self.verify("gates").returncode, 0)
        self.all_reviews()
        self.assertEqual(self.verify("report").returncode, 0)
        self.ok("start")
        self.assertEqual(self.add_evidence().returncode, 0)
        (self.pub_dir / "description.md").write_text(DESCRIPTION)
        self.commit()
        self.ok("open", "--title", "Add toolbar constant", "--dry-run")
        body = (self.pub_dir / "body.md").read_text()
        self.assertTrue(body.startswith("> **Merge danger: this change is one-way.**"), body[:200])
        self.assertIn("Nothing restores the old export name.", body.splitlines()[0])
        self.assertIn("### Behavior model", body)
        self.assertIn("```mermaid\nstateDiagram-v2\n  [*] --> Hidden\n  Hidden --> Shown: open\n```", body)
        self.assertLess(body.index("### Behavior model"), body.index("### 1. The toolbar constant is exported"))

    def test_ordinary_change_has_neither(self) -> None:
        self.ready()
        self.ok("open", "--title", "Add toolbar constant", "--dry-run")
        body = (self.pub_dir / "body.md").read_text()
        self.assertNotIn("Merge danger", body)
        self.assertNotIn("Behavior model", body)
        self.assertNotIn("product driver", body)


class ShippedPublishContentTest(PublishCase):
    def test_tool_version_follows_release(self) -> None:
        release = json.loads((ROOT / "release.json").read_text())
        self.assertEqual(publish.VERSION, release["packages"][0]["version"])

    def test_template_carries_markers_and_required_sections(self) -> None:
        template = (SKILL / "assets" / "description.md").read_text()
        for needle in (*publish.MARKERS, *publish.REQUIRED_HEADINGS):
            self.assertEqual(template.count(needle), 1, needle)

    def test_documented_result_matches_the_tool(self) -> None:
        doc = (SKILL / "references" / "publish-contract.md").read_text()
        example = json.loads(doc.split("```json\n", 1)[1].split("```", 1)[0])
        self.ready()
        self.ok("open", "--title", "T")
        result = json.loads((self.pub_dir / "result.json").read_text())
        self.assertEqual(set(example), set(result))
        self.assertEqual(example["schema"], result["schema"])


if __name__ == "__main__":
    import unittest

    unittest.main()
