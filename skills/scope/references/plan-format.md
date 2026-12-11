# The plan file

A plan is one Markdown file, `.claude/plans/<slug>.md`.
It replaces the interview: instead of one round trip per question, the developer sees every decision at once, each already answered, so approving good defaults costs nothing and attention goes where they disagree.

## Layout

```markdown
# Plan: <title>

- Status: draft
- Created: 2026-12-11
- Approved: no

## Goal
## Context
## Decisions
### P1: <choice>
## Slices
### S1: <pull request>
## Out of scope
```

The header's `Status` is `draft` until `scope.py approve` sets it to `approved` with the date.
`.claude/plans/` ignores itself in git, so a plan never enters a commit or a pull request.

## Decisions

A decision is a choice the work requires that a reasonable engineer could make differently.
Choices dictated by the ledger, the architecture contract, or the request are constraints; they belong under Context.
A small change may have no decisions at all; delete the template's `P1` in that case.

For each decision:

- Title: the subject of the choice, for example "Where zoom limits are enforced".
- Recommendation: what will be done, stated as fact. Never "A or B".
- Why: the reason, tied to a finding under Context or a ledger id. One or two sentences.
- Alternatives considered: inside a collapsed `<details>` block. For each, why it lost and the condition under which it would win.

Choose the default you would defend, not the safest-sounding one.
The developer is trusting that a default they did not examine is the right call.

| Field | Values |
|---|---|
| Status | `proposed`, `accepted`, `needs-input`, `invalidated` |
| Depends on | Earlier decisions this one assumes, for example `P1, P2`, or `none` |
| Decided by | `agent` for your recommendation, `human` once the developer chose or changed it |
| Ledger | `yes` if it must be recorded in `docs/decisions.md`, `no` if it matters only within this work, later the `D-` id it was recorded under |

Use `Ledger: yes` when a future contributor could reasonably choose differently and it would matter: a module boundary, a data shape other code will rely on, a public interface, a policy.
A project without a ledger uses `no` throughout.

Use `needs-input` only when no responsible default exists because the answer depends on something only the developer knows.
Write it as `**Question:**` with the options and what each implies.
A plan with several of these is an interview in disguise; explore more first.

## Top-down order

Order decisions from the most consequential and least dependent to the most detailed.
A decision may depend only on decisions above it.
Write `Depends on` whenever changing the earlier decision would force this one to be reconsidered, and be generous: a missing dependency is a decision that silently survives a change that should have reopened it.

The order is also the reading order.
The developer should be able to stop reading where the remaining decisions follow from what they already accepted.

## Slices

A slice is one pull request.
Target 200 to 400 changed lines, tests included, lock files and generated code excluded.

A good slice leaves the project working on its own, delivers something observable, has one concern, and follows the architecture: contract first, then the side that implements it, then the side that uses it.

| Field | Values |
|---|---|
| Status | `planned` in a new plan; the orchestrate skill moves it on |
| Depends on | Earlier slices that must exist first, or `none` |
| Decisions | The decisions this slice implements, or `none` |
| Size | Estimated changed lines, for example `~250` |
| Oversize reason | Only for a slice above 400 lines that cannot be split without leaving the project broken in between |

Each slice also states:

- Files: what it creates or changes.
- Acceptance: observations a person could make of the finished slice, with concrete values, such as "publishing zoom 30 results in render state zoom 22". They become the task statement for verification and the claims the pull request's evidence must show, so they are written before any code exists.
- Evidence: what the pull request will show, such as the screen, command, or example that demonstrates the acceptance criteria.

Ways to cut work that is too large:

| Situation | Cut |
|---|---|
| A capability across modules | The message or interface and its tests, then each module's side |
| A behavior with many cases | The main path end to end, then cases in groups |
| A refactor followed by a change | The behavior-preserving refactor alone, then the change |
| A migration | The new path beside the old, callers in groups, then removal of the old path |
| Something that cannot work until complete | Behind a flag or an unused entry point, enabled in the last slice |

## Presenting

Present once, in the conversation:

1. The goal, in a sentence.
2. The two or three decisions that most deserve attention, and why those: expensive to reverse, bound for the ledger, or where your confidence is lowest.
3. The slices, as a short list with sizes.
4. The path to the file.

Then wait.

## When the developer changes a decision

1. Rewrite the decision as the developer decided it. Set `Decided by: human` and `Status: accepted`. Move your former recommendation into the alternatives, with their reason for rejecting it if they gave one.
2. Run `scope.py invalidate P<n>`. Decisions above stay exactly as they were. Every decision that rests on the changed one, directly or through another, becomes `invalidated`, and the slices that cite any of them are listed. An approved plan becomes a draft again.
3. Re-evaluate the invalidated decisions in the order printed. For each, decide again given the new state above it: rewrite the recommendation if it changes, or keep it and say why it still holds. Set it back to `proposed`. The check refuses a decision that is settled while one it depends on is still invalidated, which enforces the order.
4. Revise the slices that were listed: acceptance, files, sizes, and order may all have moved.
5. Report only what changed, as a short list: "P3 changed as you said; P4 now recommends X instead of Y because of it; P5 is unaffected; S2 grew by about 80 lines."

Do not reopen decisions above the change, and do not use a change as an occasion to revisit unrelated ones.

## Approval and after

`scope.py approve` marks every proposed decision accepted and the plan approved.
From then on the plan belongs to implementation: the orchestrate skill records ledger-bound decisions in `docs/decisions.md` before the first slice starts, and moves slice statuses.
The read-only rule ends at approval, because implementation changes files by design.

The plan stays live.
If implementation shows a decision was wrong, that is a change to the decision, not a detail to absorb in code: change it here, run the cascade, and have the developer approve the revised plan.
