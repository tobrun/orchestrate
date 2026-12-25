# Report format

`.orchestrate/verify/` holds the latest run, and git ignores it.

| File | Holds |
|---|---|
| `run.json` | The candidate, the base, the changed files and modules, the gate commands and `gate_plan`, the required reviewers, `attention`, `risk`, and `repair` |
| `task.md`, `decisions.md` | The task statement, and the ledger for this change |
| `<gate>.log`, `gates.json`, `gates.out` | The output of each gate, their status, and what the background process printed |
| `journeys/<name>/` | One journey's captures and `result.json` |
| `reviews/<reviewer>.json`, `report.json` | One reviewer's result, and the verdict |

`.orchestrate/gates/` survives a new run. It has the kept results and `check.py`, which runs `verify.py check` from any worktree.

## Calling verify from another skill

Supply the task statement and the criteria that existed before the code was written. Read the verdict from `.orchestrate/verify/report.json`; if a project file changed since, verify again.

| Verdict | The caller should |
|---|---|
| `pass` | Proceed, and show the advisory findings to the user. |
| `fail` | Repair the blocking findings and failed gates, then verify again. Never edit a test, rule, or exception to clear a finding unless the finding says that it is wrong. |
| `incomplete` | Close each gap, or give the decision to a human. |

After two failed verifications of a task, for any reason, stop and bring the open findings to the user: the task or a decision is probably wrong.

## Gate levels

`gate_plan` has the level, the reason, and the journeys.

- `quick`: the marker has `commands.verify_quick`, every changed file except Markdown is inside a module, and in a project with a driver each of those modules lists its `journeys` in `architecture.json`. The gates run the quick command and those journeys, or `smoke` when there are none.
- `full`: every other case.

A `pass` always rests on one full run of the verify command. `gates --full` runs it after every quick gate passed and every required review has a result.

## Kept results

A command that passed is not run again while no file changed except ignored ones and `docs/backlog.md`. `verify.py check` fills the same store, so the implementer's last check counts.

## report.json

```json
{
  "schema": "orchestrate-verify-report/v1",
  "verdict": "fail",
  "candidate": "9f2c...",
  "base": "4e1a...",
  "head": "4e1a...",
  "gates": [
    {"name": "boundaries", "status": "passed", "seconds": 2.1, "log": ".orchestrate/verify/boundaries.log"},
    {"name": "boundaries_self_test"}, {"name": "verify"}, {"name": "ledger-append-only"}, {"name": "contract-change-recorded"}
  ],
  "reviews": [{"reviewer": "tests", "status": "failed", "independence": "subagent", "summary": "...", "checked": ["..."]}],
  "not_applicable_reviewers": [],
  "repair": null,
  "journeys": [{"journey": "zoom-to-level", "status": "passed", "seconds": 12.4, "current": true}],
  "timing": {"verify_seconds": 41.0, "budget_seconds": 300, "over_budget": false, "gates_minutes": 0.8, "review_minutes": {"tests": 9.5}},
  "blocking": [{"reviewer": "tests", "severity": "blocking", "basis": "coverage", "criterion": "...", "summary": "...", "file": "...", "line": 48, "evidence": "..."}],
  "advisory": [],
  "friction": [{"reviewer": "tests", "text": "..."}],
  "risk": [{"id": "RISK-001", "capability": "schema migration", "files": ["..."]}],
  "reversibility": "one-way",
  "undo": "...",
  "gaps": [],
  "notes": []
}
```

- `gaps` prevent a pass and are not failures. `notes` do not change the verdict.
- A gate with `"reused": true` has a kept result. A journey with `current` false is from an earlier candidate.

## History checks

Two gates compare the candidate with the base:

- `ledger-append-only`: only `Status`, `Depends on`, and `Enforced by` of an existing decision may change. Text that `scaffold.py archive` moved to `docs/decisions-archive.md` counts as unchanged.
- `contract-change-recorded`: a changed policy in `architecture.json` needs a new decision in `docs/decisions.md`.
