# Decisions

The ledger of decisions made in this project by humans and agents.
Read the entries that touch your task before changing code.
Append a decision before the work that depends on it.

Rules:

- Entries are append-only. To change a decision, append a new one that supersedes it.
- `Depends on` lists the decisions this one assumes. When one of those changes, this one is reviewed.
- Run `python3 .orchestrate/scaffold.py impact D-000N` before changing a decision.
- Run `python3 .orchestrate/scaffold.py check` after editing this file.

Statuses: `proposed`, `accepted`, `needs-review`, `superseded`, `retired`.
`Decided by` starts with `human`, `agent`, or `inherited`.

## D-0001: Decisions are recorded in this ledger

- Status: accepted
- Date: <YYYY-MM-DD>
- Decided by: human (<name>)
- Depends on: none
- Supersedes: none
- Enforced by: `python3 .orchestrate/scaffold.py check` in the verify command

Context: Agents and humans both make choices in this project, and chat history does not survive.

Decision: Every choice that a future contributor could reasonably make differently is recorded here before the work that depends on it.
Decisions are linked through `Depends on` and `Supersedes`, and a changed decision triggers a review of everything that rests on it.

Consequences: Work that contradicts an accepted decision is reverted or preceded by a superseding entry.

Reconsider when: the ledger grows too large for one file to stay readable.
