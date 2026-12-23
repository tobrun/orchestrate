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
A decision that adds or changes something a consumer of a module can call, import, or subscribe to is always `Ledger: yes`, however small: verification blocks a new public method, export, or message topic that has no entry, and by then the code exists.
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
Target 200 to 400 changed lines. Tests, fixtures, lock files, and generated code are not counted: a reviewer reads them differently, and a repair adds tests.
The verify skill refuses a slice of more than 1200 such lines, also one with an `Oversize reason`.
Put work that an earlier slice left behind into a slice of its own, and not into the next slice with another purpose.
Estimate the tests too when you judge whether a slice is one piece of work: a slice often carries as many test lines as product lines.

A good slice leaves the project working on its own, delivers something observable, has one concern, and follows the architecture: contract first, then the side that implements it, then the side that uses it.

| Field | Values |
|---|---|
| Status | `planned` in a new plan; the orchestrate skill moves it on |
| Depends on | Earlier slices without which this one cannot be built and tested, or `none`. Not the order you would like: a slice that waits for nothing runs at the same time as the others |
| Decisions | The decisions this slice implements, or `none` |
| Size | Estimated changed lines outside tests and fixtures, for example `~250` |
| Reversibility | `two-way` when reverting the pull request restores the previous state, `one-way` when something cannot be put back once it merged and ran |
| Features | Only in a project with `docs/features.md`: the features from that map this slice changes, by name, or `none`. A slice that builds a `planned` feature adds its journey to the driver and sets the feature to `built`. |
| Oversize reason | Only for a slice above 400 lines that cannot be split without leaving the project broken in between |

The longest chain of `Depends on` sets the shortest time in which the plan can finish. Cut the slices so that the chain is short:

- Put the shared interface into the first slice. The side that implements it and the side that uses it then depend on that slice, and not on each other.
- Do not let two slices that could run together edit the same file. Give the shared edit, such as the registration of new modules, to the slice they both depend on.
- Do not invent independence. When a slice needs the behavior of another one for its tests, it depends on it.

`scope.py check` prints a note when one chain holds more than two thirds of the work.

Each slice also states:

- Files: the paths it creates or changes, comma-separated on the line or one per bullet below it, path first. A directory covers everything under it. The orchestrate skill uses this list to refuse two parallel slices that touch the same file, so list what the slice really touches.
- Acceptance: observations a person could make of the finished slice, with concrete values, such as "publishing zoom 30 results in render state zoom 22". They become the task statement for verification and the claims the pull request's evidence must show, so they are written before any code exists. The rules for them are below.
- Evidence: what the pull request will show, such as the screen, command, or example that demonstrates the acceptance criteria. In a project with a product driver, name the journey.
- Undo: how the change is rolled back after it merged. For a one-way slice, what cannot be undone and what makes that acceptable.
- Interface: required when the slice's files span more than one module. The message, type, or signature the modules will share, written out, so the pull request matches a shape that was agreed before any code existed.
- Behavior: when the slice introduces or changes a state machine, a mermaid `stateDiagram-v2` block of the states and transitions as the user observes them. The publish skill shows the same chart to the reviewer beside the captures.

### Acceptance criteria

Each criterion is a thing verification can block the slice on, and a thing the tests must exercise.
Write few, and write them about the product.

- State what a user or a caller observes: an input and the result. Do not state how the code gets there.
- Do not write a criterion about the tests, such as "the tests prove that the tap goes to the center of the tile". The verify skill already requires a test for each criterion. A list of what the tests must prove makes each item in it a criterion of its own.
- Give a concrete value where the value is the behavior: "zoom 30 results in zoom 22". Do not put a tuning value into a criterion, such as a timeout, a retry count, or a buffer size. If such a value matters to a user, it is a decision; cite the decision.
- Say where the criterion ends. "The screen changed" has no boundary: a clock, an animation, and a cursor also change a screen, and each review finds one more case. Name what counts and what does not: "the title of the open app is different".
- Do not write that a rule of the review does not apply, such as "the size is not a blocking finding". The verify skill ignores it.
- One observation for each criterion. A sentence that joins four observations with semicolons is four criteria.
- Aim for three to five criteria in a slice. `scope.py check` prints a note above seven. A slice that needs more is two slices, or its criteria describe the implementation.
- A detail that the implementer needs and that is not an observation goes below the criteria as a plain paragraph, or into a decision. It guides the work and blocks nothing.

### Reversibility

Most changes are two-way: revert the pull request and the previous behavior is back.
A slice is one-way when merging and running it does something a revert cannot take back: a migration that drops or rewrites stored data, a message or notification sent to real recipients, a published interface or event format that others start to depend on, a deleted resource, a key or permission change, money moved.

A one-way slice must cite at least one decision that is `Decided by: human`; the check refuses it otherwise.
Do not choose a default for an irreversible step: mark the decision `needs-input`, state the options and what each destroys, and let the developer decide.
Where you can, split the work so the irreversible step is its own small slice at the end, after everything reversible has merged and been observed.
The verify skill gives a one-way slice separate reviewers plus a security review whatever its size, and the publish skill puts a merge-danger line at the top of its description.

### A behavior model

````markdown
Behavior:

```mermaid
stateDiagram-v2
    [*] --> Idle
    Idle --> Zooming: zoomTo(level)
    Zooming --> Idle: frame rendered
    Zooming --> Idle: level out of range, clamped
```
````

Draw what a user can observe, not the implementation's internal states.
Every transition should correspond to an acceptance criterion or be covered by one.

## Challenging the acceptance criteria

Acceptance criteria written by the agent that explored the code tend to describe the implementation it already has in mind.
Before the plan is presented, one fresh subagent reads the slices alone and tries to break the criteria.

The tool requires this for every plan except the smallest: one two-way slice estimated at 80 changed lines or fewer, with no decisions.
There the developer reads every criterion when approving, and a subagent would cost more than the slice.
You may still run the challenge for such a plan when a criterion looks weak to you; a result that exists is checked like any other.

`scope.py challenge` writes the slices to `.claude/plans/<slug>.slices.md` and prints the `slices_hash` and the result path.
The brief:

```text
Read <path to the .slices.md file>. It is the list of pull requests a plan proposes, each with acceptance criteria.
You have nothing else and need nothing else. Do not read the project.
For every acceptance criterion, ask three questions:
1. Is it observable? Could a person, a test, or a command see it hold or fail, without reading the code?
2. Does it state a concrete value? "Handles large zoom" does not; "publishing zoom 30 results in render state zoom 22" does.
3. Could it pass with the feature broken? Name the broken implementation that would still satisfy it.
Also report a slice whose criteria, taken together, leave its title undelivered, and a slice that crosses modules without stating the interface.
Also report a criterion with no clear boundary, for which two readers could disagree about whether a given case counts, with the problem "other".
Also report a criterion that describes the tests or the implementation and not the product, with the problem "other".
Report only real weaknesses. A criterion that survives all three questions is not a finding.
A finding asks for a clearer criterion, not for more criteria: do not ask for a clause for each way the code could be wrong.
Write <result path> in this form, and nothing else:
{"schema": "orchestrate-scope-challenge/v1", "slices_hash": "<the hash you were given>", "independence": "subagent",
 "findings": [{"slice": "S1", "criterion": "<quoted>", "problem": "not-observable | no-concrete-value | passes-when-broken | other", "note": "<why, and for passes-when-broken the broken implementation>"}]}
```

For each finding, do one of two things.
Rewrite the criterion, then run `scope.py challenge` and the subagent again, because the hash covers the wording.
Or keep the criterion and add a `response` to the finding saying why it stands; tell the developer about these when you present.
Answer a "passes-when-broken" finding by sharpening the one observation. Do not answer it by adding a clause for each broken implementation the challenger named; each clause becomes a criterion that verification can block on.

A challenge covers criteria, not slices.
`scope.py challenge` records the criteria each extract held.
When a later revision only moves criteria between slices, or changes sizes, files, and titles, the plan stays challenged: every criterion was challenged in its present wording.
A new or reworded criterion needs a new challenge.

The hash ignores the fields the orchestrate skill moves during implementation, so an approved plan stays challenged while its slices progress.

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
3. The slices, as a short list with sizes, naming any that is one-way.
4. Any criterion the challenge disputed that you kept, with your reason.
5. The path to the file.

Then wait.

## When the developer changes a decision

1. Rewrite the decision as the developer decided it. Set `Decided by: human` and `Status: accepted`. Move your former recommendation into the alternatives, with their reason for rejecting it if they gave one.
2. Run `scope.py invalidate P<n>`. Decisions above stay exactly as they were. Every decision that rests on the changed one, directly or through another, becomes `invalidated`, and the slices that cite any of them are listed. An approved plan becomes a draft again.
3. Re-evaluate the invalidated decisions in the order printed. For each, decide again given the new state above it: rewrite the recommendation if it changes, or keep it and say why it still holds. Set it back to `proposed`. The check refuses a decision that is settled while one it depends on is still invalidated, which enforces the order.
4. Revise the slices that were listed: acceptance, files, sizes, and order may all have moved. Changed wording needs a new challenge.
5. Report only what changed, as a short list: "P3 changed as you said; P4 now recommends X instead of Y because of it; P5 is unaffected; S2 grew by about 80 lines."

Do not reopen decisions above the change, and do not use a change as an occasion to revisit unrelated ones.

## Approval and after

`scope.py approve` marks every proposed decision accepted and the plan approved.
From then on the plan belongs to implementation: the orchestrate skill records ledger-bound decisions in `docs/decisions.md` before the first slice starts, and moves slice statuses.
The read-only rule ends at approval, because implementation changes files by design.

The plan stays live.
If implementation shows a decision was wrong, that is a change to the decision, not a detail to absorb in code: change it here, run the cascade, and have the developer approve the revised plan.
