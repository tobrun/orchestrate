# Report format

Everything verify produces lives in `.orchestrate/verify/` inside the project.
The directory ignores itself in git and holds only the latest run.
Each verdict is also appended, in condensed form, to `.orchestrate/history/events.jsonl`, which is never overwritten.

| File | Written by | Holds |
|---|---|---|
| `run.json` | `start` | The pinned candidate, the base, changed files, modules and line count, gate commands, the review mode with its reason, the questions to answer, required reviewers, attention list, risk surfaces touched, reversibility, the product driver, and the second harness when one was named |
| `task.md` | `start` | The task statement the caller supplied |
| `<gate>.log` | `gates` | Full output of each gate command |
| `gates.json` | `gates` | Status of each gate |
| `reviews/<reviewer>.json` | each reviewer | One reviewer's result |
| `report.json` | `report` | The verdict |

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
| `fail` | Repair the blocking findings and failed gates, then verify the new candidate from the start. Never edit a test, rule, or exception to clear a finding unless the finding says the test or rule is wrong. |
| `incomplete` | Close each listed gap, or hand the decision to a human. Do not treat it as a pass. |

Bound the repair loop.
If the same finding survives two repairs, stop and escalate to the user; the task or a decision is probably wrong, not the code.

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
  "blocking": [
    {"reviewer": "tests", "severity": "blocking", "basis": "criterion", "criterion": "...", "summary": "...", "file": "src/sync/merge.ts", "line": 48, "evidence": "..."}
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
- `reviews[].model` is present when a reviewer recorded the model that ran it.

## How the verdict is computed

1. `fail` if any gate failed or any reviewer reported a blocking finding.
2. Otherwise `incomplete` if there is any gap.
3. Otherwise `pass`.

Required reviewers are `spec` and `decisions` always, plus `tests` and `architecture` when the change touches a file under the source roots or `architecture.json`, plus `security` when the change touches a risk surface from the contract or the task statement marks it one-way.
Optional reviewers count the same way once their result file exists.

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

`report` appends one line to `.orchestrate/history/events.jsonl`:

```json
{"schema": "orchestrate-history/v1", "at": "2026-12-11T14:02:11+0100", "tool": "verify", "event": "verify-report", "verdict": "fail", "candidate": "9f2c...", "task_source": ".orchestrate/work/zoom-commands/S2-task.md", "review_mode": "separate: 212 changed lines, above 80", "gates": [{"name": "verify", "status": "passed", "seconds": 41.0}], "reviews": [{"reviewer": "tests", "status": "failed", "independence": "subagent", "model": null}], "blocking": [{"reviewer": "tests", "basis": "criterion", "summary": "...", "file": "src/sync/merge.ts"}], "advisory": [], "friction": [], "gaps": []}
```

The scope, orchestrate, publish, and retro tools append their own events to the same file.
`orchestrate.py stats` and the retro skill read it; nothing else depends on it, and deleting it loses only the record.

## History checks

Two gates compare the candidate with the base, which the project's own check cannot do.

- `ledger-append-only` fails when a decision that existed at the base was deleted, retitled, or had its text changed. Only `Status`, `Depends on`, and `Enforced by` may change.
- `contract-change-recorded` fails when the policy in `architecture.json` changed and `docs/decisions.md` gained no new decision. Whether the new decision really justifies the change is the `decisions` reviewer's question.
