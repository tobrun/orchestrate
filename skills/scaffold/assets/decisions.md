# Decisions

Read the entries that touch your task before changing code, and append a decision before the work that depends on it.
Entries are append-only: to change one, run `python3 .orchestrate/scaffold.py impact D-000N`, append a new entry that supersedes it, and review everything that depends on it.
Run `python3 .orchestrate/scaffold.py check` after editing this file.

Statuses: `proposed`, `accepted`, `needs-review`, `superseded`, `retired`.
`Decided by` starts with `human`, `agent`, or `inherited`.

## D-0001: Decisions are recorded in this ledger

- Status: accepted
- Date: <YYYY-MM-DD>
- Decided by: human (<name>)
- Depends on: none
- Supersedes: none
- Enforced by: `python3 .orchestrate/scaffold.py check` in the verify command

Context: Chat history does not survive.

Decision: Every choice that a future contributor could reasonably make differently is recorded here before the work that depends on it.

Consequences: Work that contradicts an accepted decision is reverted or preceded by a superseding entry.

Reconsider when: the ledger grows too large for one file to stay readable.
