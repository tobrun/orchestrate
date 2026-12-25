# The plan file

Keep the headings and fields of the template; `scope.py check` names what is missing.

## Decisions

A decision is a choice that a reasonable engineer could make differently. What the ledger, the contract, or the request dictates is a constraint and belongs under Context.
A small change may have none; delete the template's `P1` then.

- Recommendation: what will be done, stated as fact. Never "A or B". Choose the default you would defend.
- Why: one or two sentences, tied to a finding under Context or a ledger id.
- Alternatives considered, in the collapsed block: why each lost and when it would win.

| Field | Values |
|---|---|
| Status | `proposed`, `accepted`, `needs-input`, `invalidated` |
| Depends on | Earlier decisions this one assumes, or `none` |
| Decided by | `agent` for your recommendation, `human` once the developer chose or changed it |
| Ledger | `yes` when it must go into `docs/decisions.md`, otherwise `no`; later its `D-` id |

Order decisions from the most consequential to the most detailed; each depends only on those above it. Be generous with `Depends on`: a missing one hides a decision from a change that should reopen it.

`Ledger: yes` is for a choice that matters to a future contributor: a module boundary, a shared data shape, a policy. Anything that a consumer of a module can call, import, or subscribe to is always `yes`, however small, because verification blocks it without an entry. A project without a ledger uses `no`.

Use `needs-input` only when no responsible default exists, as `**Question:**` with the options and what each implies.

## Slices

A slice is one pull request of 200 to 400 changed lines; tests, fixtures, lock files, and generated code are not counted. Above 1200 the verify skill refuses it, whatever the reason.
It leaves the project working, delivers something observable, and has one concern. Cut along module boundaries, contract first.
Work that an earlier slice left behind gets a slice of its own.

| Field | Values |
|---|---|
| Status | `planned` |
| Depends on | Earlier slices without which this one cannot be built and tested, or `none`. Not the order you would like |
| Decisions | The decisions it implements, or `none` |
| Size | Changed lines outside tests: the total, then the estimate for each file, also the driver and the documents: `~250 (src/ui/ui.ts 120, tools/drive.mjs 90, docs/features.md 40)` |
| Reversibility | `two-way`, or `one-way` |
| Features | Only with `docs/features.md`: the features it changes, by name, or `none`. A slice that builds a `planned` feature adds its journey to the driver and sets it to `built` |
| Oversize reason | Only above 400 lines, when a split leaves the project broken in between |

The longest chain of `Depends on` sets the time the plan takes, so keep it short: put the shared interface, and a shared edit such as the registration of modules, into the first slice, so the others depend on it and not on each other. Do not invent independence: a slice whose tests need another one depends on it.

Each slice also states:

- Files: the paths it creates or changes. A directory covers what is under it. Two slices that share a file cannot run in parallel.
- Acceptance: see below.
- Evidence: what the pull request will show; with a product driver, the journey.
- Interface: when the files span more than one module, the message, type, or signature they share, written out.
- Behavior: when it introduces or changes a state machine, a mermaid `stateDiagram-v2` block of what the user observes. Each transition is covered by a criterion.

Cut work that is too large by module after the interface, by the main path and then cases in groups, by a refactor alone and then the change, by a new path beside the old, or behind a flag that the last slice enables.

### Acceptance criteria

Verification can block on each criterion, and a test must exercise each. Write three to five for a slice, before any code exists.

- State what a user or caller observes, an input and its result: "publishing zoom 30 results in render state zoom 22". One observation for each criterion.
- Never describe the implementation or the tests. The verify skill already requires a test for each.
- Give the concrete value when the value is the behavior. A tuning value, such as a timeout or a retry count, is not a criterion; when it matters to a user it is a decision.
- Say where it ends: "the title of the open app is different", not "the screen changed", which a clock also does.
- Never write that a rule of the review does not apply.
- Put a detail that the implementer needs below the criteria as a plain paragraph; it blocks nothing.

### Reversibility

A slice is one-way when a revert cannot take back what merging and running it does: stored data dropped or rewritten, a message sent, a published interface others depend on, a deleted resource, a permission change, money moved.
It must cite a decision with `Decided by: human`. Do not choose a default for it: use `needs-input`, with what each option destroys.
Where you can, make the irreversible step a small slice of its own at the end.

## Challenging the acceptance criteria

`scope.py challenge` prints the `slices_hash` and the result path. The brief:

```text
Read <path to the .slices.md file>. It is the list of pull requests a plan proposes, each with acceptance criteria.
You need nothing else. Do not read the project.
For every acceptance criterion, ask:
1. Is it observable? Could a person, a test, or a command see it hold or fail, without reading the code?
2. Does it state a concrete value? "Handles large zoom" does not; "publishing zoom 30 results in render state zoom 22" does.
3. Could it pass with the feature broken? Name the broken implementation that would still satisfy it.
Also report, with the problem "other": a slice whose criteria together leave its title undelivered; a slice that crosses modules without stating the interface; a criterion about which two readers could disagree whether a case counts; and a criterion that describes the tests or the implementation.
Report only real weaknesses. A finding asks for a clearer criterion, not for more criteria or for a clause for each way the code could be wrong.
Write <result path> in this form, and nothing else:
{"schema": "orchestrate-scope-challenge/v1", "slices_hash": "<the hash you were given>", "independence": "subagent",
 "findings": [{"slice": "S1", "criterion": "<quoted>", "problem": "not-observable | no-concrete-value | passes-when-broken | other", "note": "<why, and for passes-when-broken the broken implementation>"}]}
```

Answer a "passes-when-broken" finding by sharpening the one observation, not by adding clauses.
Only new or reworded criteria need another challenge; moving them between slices does not.

## When the developer changes a decision

1. Rewrite it as they decided, with `Decided by: human` and `Status: accepted`. Move your recommendation into the alternatives, with their reason.
2. Run `scope.py invalidate P<n>`. Every decision that rests on it becomes `invalidated`, the slices that cite any of them are listed, and an approved plan is a draft again.
3. Decide each invalidated decision again, in the order printed: rewrite it, or say why it still holds. Set it back to `proposed`.
4. Revise the listed slices: acceptance, files, sizes, order. Challenge new wording again.
5. Report only what changed: "P3 changed as you said; P4 now recommends X instead of Y because of it; S2 grew by about 80 lines."

Do not reopen the decisions above it or unrelated ones.
