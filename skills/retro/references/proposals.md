# Clusters and proposals

## Reading the input

`items` in `.orchestrate/retro/input.json` each have an `id` such as `E12`, a `kind`, an `area`, and a `summary`. `groups` is a starting point, not the clustering.
`recurring` lists the ids that share a group; each must be in a proposal. `repairs` and `stuck` show the slices that failed verification.

The kinds are `finding`, `gate`, `gap` (what left a verdict incomplete), `friction` (what slowed an agent down or was wrong in its instructions), `correction` (by the developer), `learning`, `oversize`, `replan` (an approved plan reopened), `backlog`, and `review-comment`.

## Clustering

- Ask what one change would have prevented every item in the cluster. If none would, it is two clusters.
- Advisory findings that recur are a signal: a criterion or a decision keeps leaving the same thing unsaid.
- One review comment is evidence for a slice, not for a rule.

## Choosing the disposition

| Disposition | Choose it when | The proposal states |
|---|---|---|
| `check` | A machine could detect the mistake, or an interface could make it impossible | The rule or interface, where the shape is allowed, the message with the root-cause fix, and what happens to existing occurrences |
| `decision` | Nobody recorded the choice, so each agent chose again | The decision, its alternatives, and what it rules out |
| `agents-file` | It is judgment or process that no tool can see | The sentence, for outside the scaffold block, its reason, and an example of right and wrong |
| `upstream` | The cause is in a skill of this package | What to report, with the evidence |
| `none` | It will not recur, or prevention costs more | The reason |

Prefer an interface that offers no wrong option over a rule that rejects it. Do not propose a rule for taste.
A check usually is a boundary rule or an invariant in `architecture.json`, a rule in the project's linter, or a suppression pattern.
Existing occurrences are fixed with the check or listed as exact, owned exceptions, because agents copy what the code does.

## proposals.json

```json
{
  "schema": "orchestrate-retro-proposals/v1",
  "input_hash": "<the input_hash that collect printed>",
  "proposals": [
    {"cluster": "Timers are created imperatively and leak in tests", "evidence": ["E3", "E9", "E14"], "disposition": "check", "proposal": "Add invariant INV-003: no setTimeout or setInterval outside src/scheduler; the message points to scheduler.after().", "existing_occurrences": "4 in src/ui; move 3 in the same slice, list src/ui/legacy_preview.ts as an owned exception.", "reason": "Three reviews found a leaked timer, and each fix was local."},
    {"cluster": "Reviewers ask for the migration plan in the description", "evidence": ["E21", "E22"], "disposition": "agents-file", "proposal": "A slice that changes stored data states the rollout order in its description.", "why_no_check": "Whether an order is adequate is a judgment.", "reason": "Two merged pull requests drew the same request."}
  ]
}
```

Each item is in at most one proposal, and each recurring item in exactly one.
`proposal` is required except for `none`, `existing_occurrences` for `check`, and `why_no_check` for `agents-file`.

The next retro should show the cluster gone. Remove a change that moved nothing.
