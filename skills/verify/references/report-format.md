# Report format

Everything verify produces lives in `.orchestrate/verify/` inside the project.
The directory ignores itself in git and holds only the latest run.
Each verdict is also appended, in condensed form, to `.orchestrate/history/events.jsonl`, which is never overwritten.

| File | Written by | Holds |
|---|---|---|
| `manifest.json` | `start` | The content hash of every file of the candidate. It is large; no reviewer needs it |
| `journeys/<name>/` | `journey` | One journey's captures and `result.json`: the exit code, the seconds, and the JSON the driver printed |
| `run.json` | `start` | The pinned candidate, the base, changed files, modules and line count, gate commands, the review mode with its reason, the questions to answer, required reviewers, attention list, risk surfaces touched, reversibility, the product driver, the second harness when one was named, and `repair` in a repair round |
| `task.md` | `start` | The task statement the caller supplied |
| `decisions.md` | `start` | The ledger for this change: the decisions that bear on it in full, and the others as titles |
| `<gate>.log` | the gates | Full output of each gate command |
| `gates.json` | the gates | Status of each gate, and the level they ran at |
| `gates.out` | the gates | What the background process printed, for when it ended without a result |
| `reviews/<reviewer>.json` | each reviewer | One reviewer's result |
| `report.json` | `report` | The verdict |

`.orchestrate/gates/` is beside it and survives a new run:

| File | Holds |
|---|---|
| `results.json` | The gate commands that passed, with the hash of the code they passed on |
| `journeys/<name>/` | Journeys that `check` ran |
| `check.py` | A command that runs `verify.py check` from any worktree, for whoever implements a change |

## Calling verify from another skill

A skill cannot depend on another installed skill's files, so the contract is the project state, not this skill's script.

1. Supply the task statement and acceptance criteria that existed before the code was written.
2. Invoke the verify skill.
3. Read the verdict from `.orchestrate/verify/report.json`.
4. Before acting on it, confirm the report still describes the code in front of you: if any project file changed since, verify again.

Act on the verdict as follows:

| Verdict | The caller should |
|---|---|
| `pass` | Proceed. Surface advisory findings to the user. |
| `fail` | Repair the blocking findings and failed gates, then verify the new candidate. Never edit a test, rule, or exception to clear a finding unless the finding says the test or rule is wrong. |
| `incomplete` | Close each listed gap, or hand the decision to a human. Do not treat it as a pass. |

Bound the repair loop.
When a task has failed verification two times, for any reason, stop and bring the open findings to the user; the task or a decision is probably wrong, not the code.

## Repair rounds

`start` keeps what the previous run concluded when that run failed, the task and the base are the same, and the code changed.
The new run is then a repair round, and `run.json` says so:

```text
"repair": {
  "round": 2,
  "previous_candidate": "9f2c...",
  "changed_files": ["src/sync/merge.ts", "src/sync/merge.test.ts"],
  "findings": [{"reviewer": "tests", "basis": "coverage", "criterion": "...", "summary": "...", "file": "src/sync/merge.ts", "line": 48, "evidence": "..."}],
  "failed_gates": []
}
```

The gates run in every round, at the level the next section describes.
The reviewers confirm the earlier findings and review the changed files; references/reviewers.md has their rules.
A new `coverage` finding outside `changed_files`, not marked `carried`, counts as advisory, with the reason under `demoted`.
`start --fresh` opens a full review instead, for example after a repair that rewrote most of the change.

## Gate levels

`gate_plan` in `run.json` has the level, the reason, and the journeys.

- `quick` needs three things: the marker has `commands.verify_quick`, every changed file except Markdown is inside a module, and, in a project with a driver, each of those modules lists its `journeys` in `architecture.json`. The gates then run the quick command and those journeys, or `smoke` when the modules list none.
- `full` is every other case. A build file, the driver, or the contract can affect any journey, so a change to one runs everything.

A `pass` always rests on one full run of the verify command on the candidate.
At the `quick` level `report` refuses to pass before `gates --full` ran, and `gates --full` refuses to run before every quick gate passed and every required review has a result.

## Kept results

A command that passed is not run again on the same code.
The same code means the same content in every tracked and untracked, non-ignored file, except `docs/backlog.md`, which the orchestrate tool writes between the implementer's check and the verification.
`verify.py check` fills the same store before a run exists, so the implementer's last check counts for the verification.
A gate with a kept result has `"reused": true`, and its `seconds` are those of the real run.
Only a pass is kept. What git ignores is not part of the comparison: after a change to the toolchain or to installed dependencies alone, use `gates --rerun`.

## report.json

```json
{
  "schema": "orchestrate-verify-report/v1",
  "verdict": "fail",
  "candidate": "9f2c...",
  "base": "4e1a...",
  "head": "4e1a...",
  "gates": [
    {"name": "boundaries", "command": "npm run boundaries", "status": "passed", "detail": "exit 0", "seconds": 2.1, "log": ".orchestrate/verify/boundaries.log"},
    {"name": "boundaries_self_test", "command": "npm run boundaries:self-test", "status": "passed", "detail": "exit 0", "seconds": 6.4, "log": ".orchestrate/verify/boundaries_self_test.log"},
    {"name": "verify", "command": "npm run verify", "status": "passed", "detail": "exit 0", "seconds": 41.0, "log": ".orchestrate/verify/verify.log"},
    {"name": "ledger-append-only", "status": "passed", "detail": "existing decisions are unchanged apart from status, depends on, and enforced by"},
    {"name": "contract-change-recorded", "status": "passed", "detail": "architecture policy is unchanged"}
  ],
  "reviews": [
    {"reviewer": "spec", "status": "passed", "independence": "subagent", "summary": "...", "checked": ["..."]},
    {"reviewer": "tests", "status": "failed", "independence": "subagent", "summary": "...", "checked": ["..."]}
  ],
  "not_applicable_reviewers": [],
  "repair": null,
  "journeys": [{"journey": "zoom-to-level", "status": "passed", "seconds": 12.4, "current": true}],
  "timing": {"verify_seconds": 41.0, "budget_seconds": 300, "over_budget": false, "gates_minutes": 0.8, "review_minutes": {"spec": 4.2, "tests": 9.5}},
  "blocking": [
    {"reviewer": "tests", "severity": "blocking", "basis": "coverage", "criterion": "...", "summary": "...", "file": "src/sync/merge.ts", "line": 48, "evidence": "..."}
  ],
  "advisory": [],
  "friction": [{"reviewer": "tests", "text": "npm test takes four minutes because the fixture server starts per file."}],
  "risk": [{"id": "RISK-001", "capability": "schema migration", "files": ["db/migrations/0042_add_zoom.sql"]}],
  "reversibility": "one-way",
  "undo": "The dropped column cannot be restored; a backup is taken before deploy.",
  "gaps": [],
  "notes": []
}
```

- `candidate` is a hash over the content of every tracked and untracked, non-ignored file. Two reports with the same value describe the same code.
- `gates[].status` and review statuses use one vocabulary: `passed` ran and held, `failed` ran and found a violation, `blocked` could not run, `not-applicable` was ruled out by a stated condition.
- `gaps` lists everything that prevents a pass without being a failure: a missing or blocked review, a blocked gate, a candidate that changed during the run.
- `notes` carries caveats that do not change the verdict, such as reduced reviewer independence.
- `friction` is what reviewers said slowed them down or was wrong in their instructions. It never affects the verdict; the caller logs it.
- `risk` lists the surfaces from the contract's `risk` list that the change touches, and `reversibility` and `undo` repeat what the task statement says. The publish skill renders them at the top of the description.
- `repair` repeats the entry from `run.json`, and is `null` for a first review.
- `journeys` lists each journey the `journey` command ran, with its seconds. `current` is false for a result from an earlier candidate.
- `timing` compares the full verify command with the budget from the marker, 300 seconds by default. `verify_seconds` is `null` when only the quick level ran. Over budget does not change the verdict; the orchestrate tool then asks for a faster verify command before the next slice.
- An advisory finding with `demoted` was reported as blocking; the text says why it does not block.
- `reviews[].model` is present when a reviewer recorded the model that ran it.

## How the verdict is computed

1. `fail` if any gate failed or any reviewer reported a blocking finding.
2. Otherwise `incomplete` if there is any gap.
3. Otherwise `pass`.

Required reviewers are `spec` and `decisions` always, plus `tests` and `architecture` when the change touches a file under the source roots or `architecture.json`, plus `security` when the change touches a risk surface from the contract or the task statement marks it one-way.
The optional reviewers that the verify skill names count the same way once their result file exists: `security` and a technique reviewer.
A result from a reviewer that `run.json` lists under `not_applicable_reviewers` is recorded, and its findings count as advisory.

`report` refuses to write a verdict while a reviewer that took a disposable copy has no result file, because the verdict deletes the copies.
Pass `--abandon` only when that reviewer died.

`start` refuses a change of more than 1200 lines outside tests, lock files, ignored paths, and the backlog, unless `--oversize` has the developer's words.
The report repeats them under `notes`.

## The attention list

`run.json` lists what reviewers must look at because it changes how evidence is produced.

| Note | Raised when |
|---|---|
| A contract change, with widenings and weakenings named | `architecture.json` differs from the base |
| Marker or tool modified | `.orchestrate/scaffold.json` or `.orchestrate/scaffold.py` changed |
| Verification plan changed | `docs/verification.md` differs from the base |
| Test or fixture deleted or modified | A path that looks like a test changed |
| `suppression added` | An added line carries a lint, type, or coverage suppression: the common markers, plus the project's own patterns under `suppressions` in `architecture.json` |
| `skipped test added` | An added line skips or disables a test |
| `justification comment added` | An added comment in source or tests argues that a shortcut is acceptable: workaround, hack, for now, temporary, safe to ignore, and to-do or fix-me markers |

Every note except a modified test makes the change ineligible for the combined reviewer.
The last three are the usual ways an agent gets to green without fixing the cause, so each needs a reason that holds up.

## Run history

`report` appends one line to `.orchestrate/history/events.jsonl`.
In a linked git worktree the file is the one in the main worktree, so the record outlives the worktree of a slice.

```json
{"schema": "orchestrate-history/v1", "at": "2026-12-11T14:02:11+0100", "tool": "verify", "event": "verify-report", "verdict": "fail", "candidate": "9f2c...", "task_source": ".orchestrate/work/zoom-commands/S2-task.md", "review_mode": "separate: 212 changed lines, above 80", "gates": [{"name": "verify", "status": "passed", "seconds": 41.0}], "reviews": [{"reviewer": "tests", "status": "failed", "independence": "subagent", "model": null}], "blocking": [{"reviewer": "tests", "basis": "criterion", "summary": "...", "file": "src/sync/merge.ts"}], "advisory": [], "friction": [], "gaps": []}
```

The scope, orchestrate, publish, and retro tools append their own events to the same file.
`orchestrate.py stats` and the retro skill read it; nothing else depends on it, and deleting it loses only the record.

## History checks

Two gates compare the candidate with the base, which the project's own check cannot do.

- `ledger-append-only` fails when a decision that existed at the base was deleted, retitled, or had its text changed. Only `Status`, `Depends on`, and `Enforced by` may change. Text that `scaffold.py archive` moved to `docs/decisions-archive.md` counts as unchanged, and an edit of it there fails.
- `contract-change-recorded` fails when the policy in `architecture.json` changed and `docs/decisions.md` gained no new decision. Whether the new decision really justifies the change is the `decisions` reviewer's question.
