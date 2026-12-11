# tilekit

A small TypeScript library for Node.js with three modules: `render` and `ui` never import each other and talk only through the asynchronous `bus`.

<!-- orchestrate:scaffold:begin -->
## Project conventions

This project is scaffolded under the orchestrate conventions.
Check with `python3 .orchestrate/scaffold.py status`.
Do not edit `.orchestrate/scaffold.json` by hand.

### Decisions

`docs/decisions.md` is the ledger of every decision made by humans and agents.

- Before changing code, read the entries that touch the area you are changing.
- If the task needs a choice the ledger does not cover, append the decision first, then implement. Get the id from `python3 .orchestrate/scaffold.py next-id`.
- If the task contradicts an accepted decision, stop. Either do the task within the decision or ask the human to supersede it. Never implement first and record afterwards.
- If your own change contradicts a decision, revert that part.
- Entries are append-only. To change a decision, run `python3 .orchestrate/scaffold.py impact D-000N`, append a superseding entry, and resolve every dependent it lists.
- Do not build on a decision whose status is `needs-review`.

### Architecture

`architecture.json` is the only policy for module boundaries; `docs/architecture.md` explains it.
Dependencies between modules are denied unless the contract allows them.

| Module | Path         | Owns                                                                           | May depend on |
| ------ | ------------ | ------------------------------------------------------------------------------ | ------------- |
| bus    | `src/bus`    | Asynchronous message transport and the message catalog (`src/bus/messages.ts`) | nothing       |
| render | `src/render` | Turning viewport state into frames                                             | bus           |
| ui     | `src/ui`     | Accepting input and presenting status                                          | bus           |

- Import another module only through its public entry, `index.ts` in its directory.
- `render` and `ui` never import each other, not even for types. To make them interact, declare a topic in `src/bus/messages.ts`, publish on one side, and subscribe on the other.
- Change the architecture in this order: decision in the ledger, then `architecture.json`, then code.
- When the boundary checker fails, take the route its message names. Do not add an exception, an ignore pattern, or a suppression to get to green.
- Every file under the source roots belongs to a module. There is no `src/index.ts`; consumers compose the modules.

### Verification

Run `npm run verify` before proposing any change as complete.
It must exit 0; a check that was skipped or could not run is a failure.

| Technique                          | Command                                    |
| ---------------------------------- | ------------------------------------------ |
| Boundary checker (static analysis) | `npm run boundaries`                       |
| Boundary checker fixtures          | `npm run boundaries:test`                  |
| Boundary checker self-test         | `npm run boundaries:self-test`             |
| Ledger, contract, and plan checks  | `python3 .orchestrate/scaffold.py check`   |
| Format and lint                    | `npm run lint` (fix with `npm run format`) |
| Type checking (static analysis)    | `npm run typecheck`                        |
| Unit and component tests           | `npm test`                                 |
| Build and smoke test               | `npm run smoke`                            |

`docs/verification.md` lists every verification technique with its status: adopted, planned, or not-applicable.
When you add a kind of check, update that file and this table in the same change.
Do not weaken or delete a test, fixture, or rule to make a change pass.
<!-- orchestrate:scaffold:end -->
