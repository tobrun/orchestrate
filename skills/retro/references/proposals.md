# Clusters and proposals

A retro is the loop that improves the harness instead of the product.
Its input is what the other skills recorded while they worked; its output is a change that removes a class of mistake.

## Reading the input

`.orchestrate/retro/input.json` holds:

| Key | Meaning |
|---|---|
| `items` | One entry per recorded observation, each with an `id` such as `E12`, a `kind`, an `area`, and a `summary` |
| `groups` | Item ids grouped by kind, basis or gate, and area, largest first. A starting point, not the clustering |
| `recurring` | Ids that share a group with at least one other item. Each must appear in a proposal |
| `repairs` | Per slice: verifications, failed verdicts, and whether it passed |
| `stuck` | Work that failed verification at least twice |
| `review_comments_note` | Why review comments are missing, when they are |

Item kinds:

| Kind | Source |
|---|---|
| `finding` | A reviewer's blocking or advisory finding in a verify report |
| `gate` | A gate that failed or could not run |
| `gap` | Something that left a verdict incomplete |
| `friction` | What a subagent or reviewer said slowed it down or was wrong in its instructions |
| `correction` | Something the developer had to correct |
| `learning` | A lesson logged during the work |
| `oversize` | A slice over its size budget |
| `replan` | An approved plan reopened because a decision was wrong |
| `backlog` | An open backlog entry not already covered by a logged item, and not already seen by a closed retro (`collect --all` brings those back) |
| `review-comment` | A human comment on a merged pull request |

## Clustering

Cluster by cause.

- Ask what one change would have prevented every item in the cluster. If no single change would, it is two clusters.
- Friction and findings often share a cause: an instruction that is wrong produces both the complaint and the defect.
- A gate that fails repeatedly for unrelated reasons is not a cluster. A gate that is flaky is.
- Advisory findings that recur are a signal, even though none of them blocked: the acceptance criteria or a decision keeps leaving the same thing unsaid.
- One reviewer's comment is evidence for a slice. The same comment from review after review is evidence for a rule.

## Choosing the disposition

Work down this list and stop at the first that fits.

| Disposition | Choose it when | The proposal states |
|---|---|---|
| `check` | A machine could detect the mistake, or an interface could make it unrepresentable | The rule or interface change, where it is allowed, the message with the root-cause fix, and what happens to existing occurrences |
| `decision` | The cluster comes from a choice that was never recorded, so each agent chose again | The decision, its alternatives, and what it rules out |
| `agents-file` | The matter is judgment or process that no tool can see | The sentence, its reason, and an example of right and wrong |
| `upstream` | The cause is in a skill of this package: a brief, a gate, a format | What to report, with the evidence |
| `none` | It will not recur, or the cost of preventing it exceeds the cost of it happening | The reason |

Prefer the check.
An instruction depends on being read and remembered; a check does not.
A new check also needs the existing code cleaned up or listed as exact, owned exceptions, because agents copy what the code already does, and an anti-pattern left in place keeps teaching itself.

Prefer removing the hazard over policing it.
An interface that offers no wrong option is better than a rule that rejects the wrong one.

Do not propose a rule for taste.
A weak blocking rule teaches agents to contort good code.

In a scaffolded project a check usually lands in one of three places: a boundary rule or an invariant in `architecture.json`, a lint rule in the project's own linter, or a suppression pattern the verify skill flags.

## proposals.json

```json
{
  "schema": "orchestrate-retro-proposals/v1",
  "input_hash": "<the input_hash that collect printed>",
  "proposals": [
    {
      "cluster": "Timers are created imperatively and leak in tests",
      "evidence": ["E3", "E9", "E14"],
      "disposition": "check",
      "proposal": "Add invariant INV-003 forbidding setTimeout and setInterval outside src/scheduler, with the message pointing to scheduler.after().",
      "existing_occurrences": "4 call sites in src/ui; move 3 to the scheduler in the same slice, list src/ui/legacy_preview.ts as an owned exception.",
      "reason": "Three reviews found a leaked timer; each fix was local and the fourth occurrence was written a week later."
    },
    {
      "cluster": "Reviewers ask for the migration plan in the description",
      "evidence": ["E21", "E22"],
      "disposition": "agents-file",
      "proposal": "A slice that changes stored data states the rollout order in its description.",
      "why_no_check": "Whether a rollout order is adequate is a judgment about production state that no static tool can observe.",
      "reason": "Two merged pull requests drew the same request from two reviewers."
    },
    {
      "cluster": "One flaky network failure in CI",
      "evidence": ["E30"],
      "disposition": "none",
      "reason": "A single registry outage; it did not recur in the window."
    }
  ]
}
```

- Every item id appears in at most one proposal, and every recurring item appears in exactly one.
- `disposition` is exactly one of `check`, `decision`, `agents-file`, `upstream`, `none`.
- `proposal` is required except for `none`.
- `existing_occurrences` is required for `check`, and `why_no_check` for `agents-file`.

## After the developer chooses

The retro ends with `retro.py close` and a request to the scope skill.
The scope skill plans the accepted proposals like any other work: the check is a slice with acceptance criteria, the decision goes to the ledger, and the instruction goes outside the scaffold block of `AGENTS.md`.
Measure afterward: the next retro should show the cluster gone, and `orchestrate.py stats` should show fewer repairs or fewer blocking findings on that basis.
A change that moved nothing is removed again.
