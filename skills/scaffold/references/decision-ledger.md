# Decision ledger

`docs/decisions.md` records each decision that a future contributor could reasonably make differently and that would matter. Do not record what the code states without ambiguity, or task progress.

## Entry format

A second-level heading, reserved for decisions, followed directly by six fields:

```markdown
## D-0005: Render and UI communicate only through the bus

- Status: accepted
- Date: 2026-12-11
- Decided by: human (tobrun)
- Depends on: D-0003, D-0004
- Supersedes: none
- Enforced by: boundary checker rule BOUNDARY-001 in architecture.json

Context: Render work must never block input handling.

Decision: Render and ui never import each other; both use the asynchronous bus.

Consequences: A new interaction needs a bus message type.

Reconsider when: the bus becomes a latency bottleneck.
```

| Field | Values |
|---|---|
| Status | `proposed`, `accepted`, `needs-review`, `superseded`, `retired` (closed without a replacement) |
| Decided by | Starts with `human`, `agent` (delegated), or `inherited` (found in an existing project); a name in parentheses |
| Depends on | Decisions that would reopen this one if they changed, or `none`. The tool computes the reverse links |
| Supersedes | Earlier decisions this one replaces, or `none` |
| Enforced by | The check, test, or contract entry that keeps it true, or the review route |

Ids are consecutive in file order; `python3 .orchestrate/scaffold.py next-id` gives the next one.

The ledger is append-only. In an existing entry only `Status`, `Depends on` during a cascade, and `Enforced by` may change. Never delete or reorder entries.
`python3 .orchestrate/scaffold.py archive` moves the text of closed entries to `docs/decisions-archive.md`; never move or edit that by hand.

## The cascade

When a decision changes:

1. Run `python3 .orchestrate/scaffold.py impact D-000N`. It lists every decision that rests on it and every `architecture.json` entry that cites one of them.
2. Append the new decision with `Supersedes: D-000N`, and set the old entry to `superseded`.
3. Resolve each listed dependent, nearest first: it still holds, so put the new id into its `Depends on`; or it changes, so supersede it and repeat; or it cannot be settled now, so set it to `needs-review`.
4. Make `architecture.json` cite the live decision, and change the contract if the boundary moved.
5. Run `python3 .orchestrate/scaffold.py archive`, then `check`.

Build nothing on a `needs-review` decision; the project cannot be marked while one is open.

## When something conflicts with the ledger

- Your own change: revert that part and take the sanctioned route.
- The user's request: stop before implementing. Quote the decision id, say what it rules out, and offer two routes: do the task within the decision, or supersede it and run the cascade. The user chooses.
- Existing code: report it. Either the code is a defect or the ledger is stale.

Never edit the old decision's text, and never implement first and record afterwards.
