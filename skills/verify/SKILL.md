---
name: verify
description: >-
  Verify a code change in a scaffolded project after it has been generated and before it is accepted:
  run the project's gates as subprocesses, run independent reviewer subagents against the task, the decision ledger,
  the tests, and the architecture, and produce one verdict (pass, fail, or incomplete) with a machine-readable report.
  Use when another skill or the user asks to verify, check, validate, or review a change, a diff, a branch,
  or freshly generated code, or asks whether work is ready to be accepted.
license: MIT
compatibility: "Requires Python 3.9 or newer, git, and a project set up by the scaffold skill. Reviewer independence needs a harness that can start subagents."
metadata:
  author: "Tobrun Van Nuland"
  version: "0.7.0"
---

# Verify

Establish whether a change is what it claims to be, with evidence that can contradict the author.
The result is a verdict in `.orchestrate/verify/report.json`.

This skill judges; it does not repair or commit. It writes only inside `.orchestrate/verify/` and `.orchestrate/gates/`, which git ignores.
references/report-format.md has the contract for a calling skill.

## Inputs

- The project root. Default: the current repository root.
- The task statement with its acceptance criteria, from the caller. Without one the verdict cannot be `pass`. Never write it yourself from the diff: a specification taken from the code can only confirm the code.
- The base commit. Default: `HEAD` when the working tree has uncommitted changes, otherwise the merge base with the default branch.

Do not pass the author's reasoning or self-assessment to the reviewers.

## Language

Write everything a person reads in Simplified Technical English (ASD-STE100): short active sentences (at most 20 words, 25 for a description), one idea in each, simple tenses, no idioms, and one word for one thing.
Keep technical names, commands, code, and quoted output exactly as they are.

## Procedure

`SKILL_ROOT` is the directory of this SKILL.md.

### 1. Open the run

```bash
python3 SKILL_ROOT/scripts/verify.py start --task <file>      # or --task-text "<statement>"; --base <ref> when needed
```

This pins the candidate by content hash, writes `.orchestrate/verify/run.json`, starts the gates in the background, and prints the required reviewers and an `attention` list of changes to what produces the evidence.
The tool chooses the reviewers by size and risk: one `combined` reviewer for a low-risk change of at most 80 lines, otherwise one for each question, plus `security` for a risk surface or a one-way change.

- `--review full`: the caller wants the full review whatever the size.
- `--oversize "<their words>"`: only when the developer, and not the task statement, accepted a change above 1200 lines outside tests. Otherwise the caller splits it.
- `--fresh`: a full review although the previous run of this task failed. Otherwise `start` opens a repair round, which checks only the earlier findings and the repair. Use it when the repair rewrote most of the change.

If it exits 3 with "not scaffolded", stop and tell the caller to run the scaffold skill.

### 2. Start the reviewers while the gates run

Do not wait for the gates; `report` does that at the end.

Read references/reviewers.md. Start one fresh subagent for each required reviewer, all in one batch, in the background when the harness allows it.
Give each exactly the brief that the reference describes. Each writes `.orchestrate/verify/reviews/<reviewer>.json`.

Add no reviewer that `run.json` lists under `not_applicable_reviewers`.
Add `security` when the change touches a trust boundary or a hazardous capability named in `docs/discovery.md`, and one reviewer for each slow technique that `docs/verification.md` adopts outside the verify command for a changed module.
When the caller gave `--second-harness "<command>"` to `start`, run the `tests` reviewer through that command, as references/reviewers.md says.

If the harness cannot start subagents, do each review yourself, one at a time, reread the inputs from disk for each, and record `"independence": "same-context"`.

### 3. Do not touch the candidate

Nothing may change a project file while verification runs; the verdict is then `incomplete`.
A reviewer that experiments works in the copy that `python3 SKILL_ROOT/scripts/verify.py scratch --name <reviewer>` makes. `report` deletes the copies.

### 4. Write the verdict

When every reviewer has finished, and not before:

```bash
python3 SKILL_ROOT/scripts/verify.py report
```

It waits for the gates, so run it in the background when they can take longer than one command may.
When the gates ran at the `quick` level and nothing failed, it exits 3 and asks for the full verify command: run `python3 SKILL_ROOT/scripts/verify.py gates --full` in the background, then `report` again.

| Exit | Verdict | Meaning |
|---|---|---|
| 0 | `pass` | Every gate and required review passed, and the candidate did not change. |
| 1 | `fail` | A gate failed, or a reviewer reported a blocking finding with a valid basis. |
| 3 | `incomplete` | Something required could not run, is missing, or went stale. Not a pass. |

Never state a verdict the tool did not produce, never restate `incomplete` as a pass with caveats, and do not soften a `fail`.

## Verification

Before you deliver: `report.json` has the `candidate` of `run.json`, and every blocking finding names evidence a reader can check.

## Failure and recovery

Every command is safe to repeat.

- A gate hangs, or the toolchain changed: `gates --rerun --timeout <seconds>`. A timeout is reported as blocked, and `--rerun` ignores kept results.
- The harness ends background processes: `start --no-gates`, then run `gates` yourself beside the reviewers.
- A reviewer dies or returns a malformed result: start it again. Never write its result for it. If it cannot run, `report --abandon` gives a verdict without it, which is `incomplete` when it was required.
- A flaky gate is a finding. Do not rerun it until it is green.

## Delivery

Return the verdict and the report path; for `fail`, the failed gates with their logs and each blocking finding with its evidence; for `incomplete`, each gap and what would close it; and separately the advisory findings, the reviewers' friction, and the report's `notes`.
