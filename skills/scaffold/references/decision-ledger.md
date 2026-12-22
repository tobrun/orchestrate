# Decision ledger

`docs/decisions.md` is the single ledger of decisions made by humans and agents.
It exists so that an agent can implement a feature without re-deriving past choices, notice when a change contradicts one, and know what else moves when a decision changes.

## What belongs in the ledger

Record a decision when a future contributor could reasonably choose differently and that would matter.
Typical entries: a stack choice, a module boundary, a data ownership rule, a verification policy, a product rule that constrains implementation.
Do not record what the code already states without ambiguity, and do not record task progress.

## Entry format

Each decision is a second-level heading followed directly by six fields.
Second-level headings are reserved for decisions.

```markdown
## D-0005: Render and UI communicate only through the bus

- Status: accepted
- Date: 2026-12-11
- Decided by: human (tobrun)
- Depends on: D-0003, D-0004
- Supersedes: none
- Enforced by: boundary checker rule BOUNDARY-001 in architecture.json

Context: Render work runs off the main thread and must never block input handling.

Decision: Code in render and code in ui never import each other.
Both publish and subscribe on the asynchronous bus.

Consequences: A new interaction between the two needs a bus message type.
Direct calls fail the boundary checker.

Reconsider when: the bus becomes a measured latency bottleneck.
```

| Field | Values |
|---|---|
| Status | `proposed`, `accepted`, `needs-review`, `superseded`, `retired` |
| Date | The day the entry was written, `YYYY-MM-DD` |
| Decided by | Starts with `human`, `agent`, or `inherited`; add a name in parentheses |
| Depends on | Decision ids this one assumes still hold, or `none` |
| Supersedes | Earlier decision ids this one replaces, or `none` |
| Enforced by | The check, test, or contract entry that keeps it true, or the named review route when no machine can check it |

`inherited` marks a state of an existing project that was found, not chosen in this session.
`agent` marks a choice a human delegated; it stays visible so a human can review it.

Ids are consecutive in file order, starting at `D-0001`.
Get the next one with `python3 .orchestrate/scaffold.py next-id`.

## The ledger is append-only

The meaning of an accepted decision is never edited.
To change a decision, append a new one that lists the old id under `Supersedes`, then set the old entry's status to `superseded`.
The only edits allowed on an existing entry are its `Status`, its `Depends on` list during a cascade, and its `Enforced by` field when the mechanism moves.
Entries are never deleted or reordered.
`retired` closes a decision that no longer applies and has no replacement.

Closed text does not have to stay where everybody reads it.
`python3 .orchestrate/scaffold.py archive` moves the text of each superseded or retired entry, word for word, to `docs/decisions-archive.md`.
The heading and the fields stay in the ledger with the line `Archived: docs/decisions-archive.md`, so ids, references, and the cascade work as before.
Never move or edit archived text by hand; the verify skill compares it with the base.

## Relationships and the cascade

`Depends on` is the relationship that makes change propagate.
Write it whenever a decision would have to be reconsidered if another one changed.
Reverse links are computed by the tool and are never written by hand.

When a decision changes:

1. Run `python3 .orchestrate/scaffold.py impact D-000N` for the decision that is about to change. It lists every decision that rests on it, at any depth, and every `architecture.json` entry that cites one of them.
2. Append the new decision with `Supersedes: D-000N` and set the old entry to `superseded`.
3. Visit each listed dependent, nearest first, and resolve it one of three ways:
   - Still holds: replace the old id in its `Depends on` with the new id.
   - Holds in a changed form: append a new decision that supersedes it, and repeat this procedure for that one.
   - Cannot be settled now: set its status to `needs-review`.
4. Update `architecture.json` entries that cite a superseded decision so they cite the live one, and change the contract if the boundary itself moved.
5. Run `python3 .orchestrate/scaffold.py archive`, then `python3 .orchestrate/scaffold.py check`.

The check makes the cascade impossible to skip.
It fails when an accepted decision depends on a superseded or retired one, and when the contract cites a decision that is not accepted.
`needs-review` entries pass the check with a warning so work can continue elsewhere, but nothing new may be built on them, and the project cannot be marked scaffolded while one is open.

## Before changing code

1. Read the entries that touch the area you are about to change. Search by module name and by the files' purpose.
2. If the task fits the accepted decisions, proceed.
3. If the task needs a choice the ledger does not cover, append the decision first, then implement.

## When something conflicts with the ledger

A conflict is a request, a plan, or existing code that contradicts an accepted decision.

- If your own in-progress change is the conflict, revert that part and take the sanctioned route named in the decision.
- If the user's request is the conflict, stop before implementing. Quote the decision id, say what it rules out, and offer two routes: do the task within the decision, or supersede the decision and run the cascade. The user chooses.
- If existing code is the conflict, report it. Either the code is a defect to fix, or the ledger is stale and needs a superseding entry. Do not quietly build on the drift.

Never resolve a conflict by editing the old decision's text, and never implement the contradicting change first and record the decision afterwards.
