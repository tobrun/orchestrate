# Report format

Everything verify produces lives in `.orchestrate/verify/` inside the project.
The directory ignores itself in git and holds only the latest run.

| File | Written by | Holds |
|---|---|---|
| `run.json` | `start` | The pinned candidate, the base, changed files, modules and line count, gate commands, the review mode with its reason, the questions to answer, required reviewers, attention list |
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
  "gaps": [],
  "notes": []
}
```

- `candidate` is a hash over the content of every tracked and untracked, non-ignored file. Two reports with the same value describe the same code.
- `gates[].status` and review statuses use one vocabulary: `passed` ran and held, `failed` ran and found a violation, `blocked` could not run, `not-applicable` was ruled out by a stated condition.
- `gaps` lists everything that prevents a pass without being a failure: a missing or blocked review, a blocked gate, a candidate that changed during the run.
- `notes` carries caveats that do not change the verdict, such as reduced reviewer independence.

## How the verdict is computed

1. `fail` if any gate failed or any reviewer reported a blocking finding.
2. Otherwise `incomplete` if there is any gap.
3. Otherwise `pass`.

Required reviewers are `spec` and `decisions` always, plus `tests` and `architecture` when the change touches a file under the source roots or `architecture.json`.
Optional reviewers count the same way once their result file exists.

## History checks

Two gates compare the candidate with the base, which the project's own check cannot do.

- `ledger-append-only` fails when a decision that existed at the base was deleted, retitled, or had its text changed. Only `Status`, `Depends on`, and `Enforced by` may change.
- `contract-change-recorded` fails when the policy in `architecture.json` changed and `docs/decisions.md` gained no new decision. Whether the new decision really justifies the change is the `decisions` reviewer's question.
