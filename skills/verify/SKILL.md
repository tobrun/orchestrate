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
  version: "0.5.0"
---

# Verify

Establish whether a change is what it claims to be, with evidence that can contradict the author.
The result is a verdict and a report at `.orchestrate/verify/report.json`.

This skill judges; it does not repair.
It never edits product code, tests, the ledger, the contract, or the plan, and it never commits.
It writes only inside `.orchestrate/verify/` and `.orchestrate/gates/`, which it keeps out of version control.
Fixing what it finds is the caller's job, followed by a new verification of the new candidate.

Most invocations come from another skill.
Read references/report-format.md for the contract a caller relies on.

## Inputs

- The project root. Default: the current repository root.
- The task statement: what the change was meant to achieve, with its acceptance criteria. The caller supplies it. It sets the bar: reviewers block on its criteria, the project's accepted decisions, and regressions, and report everything else as advisory. Without one the spec and tests questions cannot be answered and the verdict cannot be `pass`.
- The base: the commit the change is measured against. Default: `HEAD` when the working tree has uncommitted changes, otherwise the merge base with the default branch.

Never write the task statement yourself from the diff.
A specification derived from the implementation can only confirm it.
If the author's reasoning or self-assessment is available to you, do not pass it to the reviewers.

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
python3 SKILL_ROOT/scripts/verify.py start --task <file>      # or --task-text "<statement>", and --base <ref> when needed
```

This confirms the project is scaffolded, pins the candidate by content hash, writes `.orchestrate/verify/run.json`, and starts the gates in the background.
The output lists the changed files and modules, the gate commands, the required reviewers, and an `attention` list of changes to evidence-producing surfaces: a deleted test, a widened contract, a new lint or type suppression, a skipped test, or a comment that excuses a shortcut.
Review is scaled to risk, not only to size.
A change of at most 80 lines that leaves the ledger, the contract, and the evidence surfaces alone gets one `combined` reviewer for every question; anything larger or riskier gets one reviewer per question.
A change that touches a path the contract lists under `risk`, such as a migration or an authorization check, or whose task statement says `Reversibility: one-way`, always gets separate reviewers plus `security`, whatever its size; the tool decides this, not you.
Pass `--review full` when the caller asks for the full review regardless of size.

`start` refuses a change of more than 1200 lines outside tests: reviews of a change that large do not settle.
Return that to the caller, who splits the change.
Pass `--oversize "<their words>"` only when the developer accepted the size. A sentence in the task statement does not accept it.

When the previous run of the same task failed and the code changed, `start` opens a repair round and `run.json` has a `repair` entry.
The gates run again. The reviewers confirm the earlier findings and review the files the repair changed; they do not search the whole change again.
Pass `--fresh` for a full review when the repair rewrote most of the change.
If it exits 3 with "not scaffolded", stop and tell the caller to run the scaffold skill.

### 2. Start the reviewers while the gates run

The gates already run; `start` launched them.
Do not wait for them. No command waits for the gates alone, and `report` waits for them at the end.

They run the project's boundary checker, its self-test, the invariants check when the marker records one, and the verify command from the scaffold marker, then two checks that need history: decisions were appended and not rewritten, and a contract change came with a new decision.
`gate_plan` in `run.json` says at which level:

- `full`: the full verify command runs in this round.
- `quick`: the project's quick command runs with the journeys of the changed modules. The full verify command runs one time, at the end, in step 4.

A command that already passed on exactly this code is not run again; its result is kept, and the gate says so.
Logs go to `.orchestrate/verify/`.

Read references/reviewers.md and start one fresh subagent per required reviewer, all in one batch so they run concurrently, in the background when the harness allows it so the caller stays free to talk to the developer.
Give each exactly the brief from that reference: the rules, what may block, the result format, its own section, and in a repair round the section "A repair round"; the `combined` reviewer gets the section for each question in `review_questions`.
Each reviewer writes its result to `.orchestrate/verify/reviews/<reviewer>.json`.

The product runs one time for each candidate.
Reviewers never start the product, a device, or a server themselves: they call `python3 SKILL_ROOT/scripts/verify.py journey <name>`.
The tool runs one journey at a time, never beside the verify command, and returns the kept result to each later caller.

Do not add a reviewer for a question that `run.json` lists under `not_applicable_reviewers`; the tool counts its findings as advisory.
Add an optional reviewer when the change earns it: `security` when it touches a trust boundary or a hazardous capability named in `docs/discovery.md` and the tool did not already require it, and one per slow technique that `docs/verification.md` lists as adopted outside the verify command and that covers a changed module.

Reviewers that share the author's model share its blind spots.
When the caller passed `--second-harness "<command>"` to `start`, run the `tests` reviewer through that command instead of as a subagent, with the same brief, and have it record its model; references/reviewers.md says how.
This is optional and off by default.

If the harness cannot start subagents, perform each review yourself, one at a time, rereading the inputs from disk for each, and record `"independence": "same-context"`.
The report will say that independence was reduced.

### 3. Do not touch the candidate

Nothing may modify a tracked or untracked project file while verification runs.
Reviewers that need to experiment, for example to break the code and see whether a test notices, work in a disposable copy that `python3 SKILL_ROOT/scripts/verify.py scratch --name <reviewer>` makes outside the project.
Each copy has its own unique path, so concurrent reviewers and concurrent runs cannot collide, and `report` deletes them.
The report recomputes the candidate hash; if anything changed, the evidence is stale and the verdict is `incomplete`.

### 4. Write the verdict

When every reviewer has finished, and not before: the verdict deletes the disposable copies, and the tool refuses while a reviewer that took a copy has no result.

```bash
python3 SKILL_ROOT/scripts/verify.py report
```

`report` waits for the gates, so run it as a background subprocess when they can take longer than the harness allows one command.
At the `quick` level, a run with nothing left to fail has no verdict yet: `report` exits 3 and names the next command.
Run `python3 SKILL_ROOT/scripts/verify.py gates --full` as a background subprocess, then `report` again.
A failed round skips the full run, because the repair changes the code anyway.

| Exit | Verdict | Meaning |
|---|---|---|
| 0 | `pass` | Every gate passed, every required review passed, and the candidate did not change. |
| 1 | `fail` | A gate failed or a reviewer reported a blocking finding with a valid basis. |
| 3 | `incomplete` | Something required could not run, is missing, or went stale. Not a pass. |

The verdict comes from the tool.
Never state a verdict the tool did not produce, and never restate `incomplete` as a pass with caveats.

## Verification

Before delivering, confirm:

1. `.orchestrate/verify/report.json` exists and its `candidate` equals the one in `run.json`.
2. Each required reviewer has a result file that the tool accepted.
3. For a `fail`, every blocking finding names evidence a reader can check: a file and line, a command and its output, or a decision id.

## Failure and recovery

Every command is safe to repeat; `start` discards the previous run's working files.
What each run concluded is not discarded: `report` appends the verdict, the findings with their bases, and the reviewers' friction to `.orchestrate/history/events.jsonl`, which git ignores.
If a gate command hangs, run `gates --rerun --timeout <seconds>`; a timeout is reported as blocked. `--rerun` also ignores kept results, for example after a change to the toolchain.
If the harness ends background processes, pass `--no-gates` to `start`, and run `gates` yourself at the same time as the reviewers.
If a reviewer subagent dies or returns a malformed result, start that reviewer again; do not write its result for it.
If it cannot be started again, `report --abandon` writes the verdict without it; a required review that is missing makes the verdict `incomplete`.
If a reviewer and a gate disagree, report both; do not reconcile them.
A flaky gate is a finding in its own right: report it and do not rerun until green.

## Delivery

Return to the caller:

- The verdict and the report path.
- For `fail`: the failed gates with their log paths, and each blocking finding with its evidence.
- For `incomplete`: each gap and what would close it.
- Advisory findings, separately, as suggestions that do not affect the verdict.
- Friction the reviewers reported, for the caller to log.
- The `notes` of the report: a verify command over its time budget, a review over its limit, and what a reviewer did not reach.

Do not fix anything, and do not soften the verdict.

## Resources

- references/reviewers.md: the brief, method, and result format for each reviewer.
- references/report-format.md: the run record, the report schema, and how a calling skill consumes them.
- scripts/verify.py: candidate pinning, the size limit, repair rounds, background gates and kept results, journeys, the decisions extract, history checks, and the verdict.
