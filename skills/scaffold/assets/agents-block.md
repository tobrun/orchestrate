<!-- orchestrate:scaffold:begin -->
## Project conventions

This project is scaffolded under the orchestrate conventions.
Check with `python3 .orchestrate/scaffold.py status`.
Do not edit `.orchestrate/scaffold.json` by hand.

### Decisions

`docs/decisions.md` is the ledger of every decision made by humans and agents.
`docs/discovery.md` records the product contract, the assumptions, and the questions still open.

- Before changing code, read the entries that touch the area you are changing.
- If the task needs a choice the ledger does not cover, append the decision first, then implement. Get the id from `python3 .orchestrate/scaffold.py next-id`.
- If the task contradicts an accepted decision, stop. Either do the task within the decision or ask the human to supersede it. Never implement first and record afterwards.
- If your own change contradicts a decision, revert that part.
- Entries are append-only. To change a decision, run `python3 .orchestrate/scaffold.py impact D-000N`, append a superseding entry, and resolve every dependent it lists.
- `docs/backlog.md`, when present, lists findings deferred from earlier work. Read the entries about the area you are changing.
- Do not build on a decision whose status is `needs-review`, or on a topic that `docs/discovery.md` lists as deferred. Raise it with its owner first.

### Architecture

`architecture.json` is the only policy for module boundaries; `docs/architecture.md` explains it.
Dependencies between modules are denied unless the contract allows them.

| Module | Path | Owns | May depend on |
|---|---|---|---|
| <module> | <path> | <responsibility> | <modules or nothing> |

- Import another module only through its public entry.
- Change the architecture in this order: decision in the ledger, then `architecture.json`, then code.
- When the boundary checker fails, take the route its message names. Do not add an exception, an ignore pattern, or a suppression to get to green.
- Every file under the source roots belongs to a module.

### Verification

Run `<verify command>` before proposing any change as complete.
It must exit 0; a check that was skipped or could not run is a failure.

| Technique | Command |
|---|---|
| Boundary checker (static analysis) | `<boundary command>` |
| Boundary checker self-test | `<self-test command>` |
| Ledger, contract, and plan checks | `python3 .orchestrate/scaffold.py check` |
| <adopted technique> | `<command>` |

`docs/verification.md` lists every verification technique with its status: adopted, planned, or not-applicable.
When you add a kind of check, update that file and this table in the same change.
Do not weaken or delete a test, fixture, or rule to make a change pass.
<!-- orchestrate:scaffold:end -->
