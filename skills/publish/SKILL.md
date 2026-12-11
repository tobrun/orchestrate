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
  version: "0.2.0"
---

# Publish

Hand a change to a human reviewer in a form they can check without trusting the author.
The result is an open pull request whose description shows the change working, says how that was observed, and states what was not.

This skill creates a branch when the change sits on the default branch, commits the verified candidate, pushes it, pushes an evidence branch, and opens or updates one pull request.
It never merges, never force-pushes, never approves, and never edits product code.
It publishes only code that the verify skill passed, byte for byte.

Most invocations come from another skill.
Read references/publish-contract.md for what a caller supplies and receives.

## Inputs

- The project root. Default: the current repository root.
- A verify report at `.orchestrate/verify/report.json` for the code as it is now. Publish reads the task statement from `.orchestrate/verify/task.md`.
- Optional: the target branch, and whether to open as a draft.

Never infer that the code is verified.
If the report is missing, failed, or describes different code, stop and tell the caller to run the verify skill.

## Language

Write everything a person reads in Simplified Technical English (ASD-STE100): messages, questions, plans, decisions, reports, and pull request descriptions.
Write short sentences: at most 20 words for an instruction and at most 25 words for a description.
Put one instruction or one idea in each sentence.
Use the active voice and simple verb tenses.
Use one word for one thing, and use the same word each time.
Do not use idioms, and do not put more than three nouns in a row.
Keep technical names, commands, code, and quoted output exactly as they are.

## Procedure

Resolve bundled resources from this skill's root, located from the path to this SKILL.md.
Below, `SKILL_ROOT` stands for that path.

### 1. Open the run

```bash
python3 SKILL_ROOT/scripts/publish.py start
```

This confirms the project is scaffolded, the verify verdict is `pass` for the current code, `gh` is authenticated, and the repository is known.
It creates `.orchestrate/publish/`, which is ignored by git.
With an `incomplete` verdict it refuses unless you pass `--allow-incomplete`, which forces a draft that displays the gaps; use that only when the caller asked for it.
A `fail` verdict is never published.
If it refuses because there is no verdict for the current code, stop and tell the caller to run the verify skill first; do not start verification yourself, because the task statement it needs is the caller's.

### 2. Capture evidence

Read references/evidence.md and follow it.
For each acceptance criterion in the task statement, exercise the real product end to end and capture what a reviewer would see: a screenshot for a state, a recording for an interaction or a sequence.
Capture to a path outside the project, or inside `.orchestrate/publish/`, so the verified code does not change.
When `start` printed a `driver`, the project has a product driver: run the journey for each feature the task cites through it, capture what it produces, and pass `--journey <name>` when recording, so the evidence shows the path that was walked and not only where it ended.

Record each capture:

```bash
python3 SKILL_ROOT/scripts/publish.py evidence --kind screenshot --file <path> \
  --claim "<the criterion this shows>" \
  --method "<the exact command or steps that produced it>" \
  --conditions "<build, fixture, viewport, environment>" \
  --boundary "<what this does not show>"
```

Use `--before` to pair a screenshot with the same state on the base, `--preview` to give a video an inline image or GIF, and `--journey` to name the driver journey that produced a capture.
Look at every capture before recording it: it must show the claimed behavior, and it must not show a credential, a token, or personal data.

A screenshot or a video is the expected evidence.
Use `--kind transcript` alone only when the change has no observable surface at all, and then `open` requires `--no-visual` with the reason.
A library or a command-line tool does have an observable surface: a terminal running it against the built product, before and after, is a screenshot.
A criterion that has no capture of its own, such as one about tests, is named under limits in the description together with what does stand behind it; saying so only in your final message leaves the reviewer without it.

### 3. Write the description

Read references/description.md.
Write `.orchestrate/publish/description.md` from assets/description.md.
You write intent, what changed, how to review it, and risk and limits.
The tool writes the evidence, verification, and snapshot sections from recorded data, so that those cannot drift from what was actually run.
It also writes two things you must not write by hand: a merge-danger line at the top when the verify report says the change is one-way or touches a declared risk surface, and the behavior model from the task statement when the plan drew one.
If the repository has its own pull request template, keep its required sections as well.

### 4. Commit the candidate

If the candidate is uncommitted, create a branch when on the default branch, and commit exactly the verified files.
Follow the repository's conventions for branch names and commit messages.
Add no authorship trailer such as `Co-Authored-By` that the repository's history does not already use, and no "Generated with" line to the description, even when your harness adds them by default; `open` refuses both.
Do not change any file while committing; the tool compares the committed tree with the verified hash.

### 5. Open the pull request

```bash
python3 SKILL_ROOT/scripts/publish.py open --title "<title>" --dry-run   # renders .orchestrate/publish/body.md, pushes nothing
python3 SKILL_ROOT/scripts/publish.py open --title "<title>"             # add --base <branch> or --draft when needed
```

In a project with a product driver, `open` refuses when no evidence names a journey, unless `--no-journey "<reason>"` says why no journey covers the change.

Read the dry-run body once, as the reviewer would, before the real run.
The real run pushes the branch, commits the evidence files to `orchestrate-evidence/<branch>` without touching the working tree, opens the pull request or updates the one already open for the branch, and then checks the result on GitHub.

## Verification

`open` verifies its own outcome and exits 3 if any of this fails:

1. The pull request head on GitHub equals the local head.
2. The published description references every evidence file.
3. Every evidence file is retrievable from GitHub at the pinned commit.

Then open the pull request URL and look at it when a browser tool is available: the images must render and the recording must play.
An image that does not render is not evidence.

## Failure and recovery

Every command is safe to repeat.
`start` discards the previous run's evidence, and `open` updates an existing pull request instead of opening a second one.
Each `open` appends its outcome to `.orchestrate/history/events.jsonl`, which git ignores.
If the code changes after `start`, every command refuses; verify again, then start again, because evidence of older code is stale.
If the push is rejected because the remote branch moved, stop and report it; do not force.
If the pull request was created and the post-check failed, the URL is in `.orchestrate/publish/result.json` with the problems; fix them and run `open` again.

## Delivery

Return to the caller:

- The pull request URL, its number, and whether it is a draft.
- The evidence recorded, by claim, and anything a criterion lacks evidence for.
- The limits stated in the description.

`.orchestrate/publish/result.json` holds the same in machine-readable form.

## Resources

- references/evidence.md: what counts as evidence, how to capture it for each kind of product, and how it is hosted.
- references/description.md: how to write the sections of the description that the tool does not generate.
- references/publish-contract.md: preconditions, the result file, and how a calling skill uses publish.
- assets/description.md: the description template.
- scripts/publish.py: precondition checks, evidence recording, upload, and the pull request.
