---
name: publish
description: >-
  Publish a verified change from a scaffolded project as a GitHub pull request with a complete description
  and verifiable evidence: a screenshot or video of the change working end to end, the commands that produced it,
  and the verify verdict, all bound to the exact commit.
  Use when another skill or the user asks to publish, ship, or hand off a change for review,
  to open or update a pull request, or to write a pull request description with evidence.
license: MIT
compatibility: "Requires Python 3.9 or newer, git, an authenticated GitHub CLI (gh), a GitHub remote named origin, and a project that the scaffold and verify skills have run on."
metadata:
  author: "Tobrun Van Nuland"
  version: "0.6.0"
---

# Publish

Hand a change to a human reviewer in a form they can check without trusting the author.
The result is one open pull request whose description shows the change working, says how that was observed, and states what was not.

This skill never merges, force-pushes, approves, or edits product code.
It publishes only code that the verify skill passed, byte for byte.
references/publish-contract.md has what a calling skill supplies and receives.

## Inputs

- The project root. Default: the current repository root.
- `.orchestrate/verify/report.json` for the code as it is now, and the task statement in `.orchestrate/verify/task.md`.
- Optional: the target branch, and whether to open a draft.

If the report is missing, failed, or describes other code, stop and tell the caller to run the verify skill. Do not start it yourself: the task statement is the caller's.

## Language

Write everything a person reads in Simplified Technical English (ASD-STE100): short active sentences (at most 20 words, 25 for a description), one idea in each, simple tenses, no idioms, and one word for one thing.
Keep technical names, commands, code, and quoted output exactly as they are.

## Procedure

`SKILL_ROOT` is the directory of this SKILL.md.

### 1. Open the run

```bash
python3 SKILL_ROOT/scripts/publish.py start
```

It checks the scaffold, the verdict, `gh`, and the repository, and creates `.orchestrate/publish/`, which git ignores.
`--allow-incomplete` publishes an `incomplete` verdict as a draft that shows the gaps; use it only when the caller asked for it. A `fail` is never published.

### 2. Capture evidence

Read references/evidence.md.
For each acceptance criterion, exercise the real product end to end and capture what a person sees.
Save captures outside the project or in `.orchestrate/publish/`, so the verified code does not change.

```bash
python3 SKILL_ROOT/scripts/publish.py evidence --kind screenshot --file <path> \
  --claim "<the criterion this shows>" \
  --method "<the exact command or steps that produced it>" \
  --conditions "<build, fixture, viewport, environment>" \
  --boundary "<what this does not show>"
```

`--before` pairs a screenshot with the same state on the base. 
Look at every capture first: it must show the claimed behavior, and no credential, token, or personal data.

Use `--kind transcript` alone only when nothing is observable; `open` then needs `--no-visual` with the reason.
A library or a command-line tool is observable: a terminal that runs it against the built product is a screenshot.
Name each criterion without a capture, such as one about tests, under limits in the description, with what stands behind it. The reviewer does not see your final message.

### 3. Write the description

Read references/description.md, and write `.orchestrate/publish/description.md` from assets/description.md.
The tool writes evidence, verification, the snapshot, the merge-danger line, and the behavior model. Do not write those by hand.

### 4. Commit the candidate

Create a branch when on the default branch, and commit exactly the verified files, by the repository's conventions.
Add no authorship trailer such as `Co-Authored-By` that the history does not already use, and no "Generated with" line in the description, also when your harness adds them by default; `open` refuses both.

### 5. Open the pull request

```bash
python3 SKILL_ROOT/scripts/publish.py open --title "<title>" --dry-run   # renders .orchestrate/publish/body.md, pushes nothing
python3 SKILL_ROOT/scripts/publish.py open --title "<title>"             # --base <branch> or --draft when needed
```

Read the dry-run body as the reviewer would before the real run.
With a product driver, `open` needs evidence that names a journey, or `--no-journey "<reason>"`.

## Verification

`open` checks its result on GitHub and exits 3 when something is wrong.
Then look at the pull request when a browser tool is available: an image that does not render is not evidence.

## Failure and recovery

Every command is safe to repeat; `start` discards earlier evidence.

- The code changed after `start`: every command refuses. Verify again, then start again.
- The push is rejected because the remote moved: stop and report it. Do not force.
- The check after opening failed: fix the problems in `.orchestrate/publish/result.json`, and run `open` again.

## Delivery

Return the pull request URL, its number, and whether it is a draft; the evidence by claim, and each criterion without any; and the limits in the description.
