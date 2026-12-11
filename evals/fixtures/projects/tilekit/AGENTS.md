# tilekit

A small TypeScript library for Node.js with three modules: `render` and `ui` never import each other and talk only through the asynchronous `bus`.

<!-- orchestrate:scaffold:begin -->
## Project conventions

This project is scaffolded under the orchestrate conventions; `python3 .orchestrate/scaffold.py status` confirms it.

Make every change to this project through the orchestrate skill when it is installed, a one-line fix included: it plans, verifies, and publishes the change.
To plan without building, use the scope skill.

Run `npm run verify` before proposing any change as complete.
It must exit 0; a check that was skipped or could not run is a failure.

Write everything a person reads in Simplified Technical English (ASD-STE100): short sentences, one idea in each, the active voice, and one word for one thing.
Keep technical names, commands, code, and quoted output exactly as they are.

Stop and ask instead of working around any of these:

1. The task contradicts an accepted decision in `docs/decisions.md`, or needs a choice the ledger does not cover. Record or supersede the decision first (`python3 .orchestrate/scaffold.py next-id`, then `impact D-000N` for a change); never implement first and record afterwards.
2. A check fails and the only way to green is to weaken it. Take the route the failure message names. Never add an exception, an ignore pattern, a suppression, or a skipped test, and never delete or loosen a test, fixture, or rule.
3. The work rests on a decision marked `needs-review`, or on a topic `docs/discovery.md` lists as deferred.

| What                                                                      | Where                                                    |
| ------------------------------------------------------------------------- | -------------------------------------------------------- |
| Decisions, append-only; read the entries for the area you change          | `docs/decisions.md`                                      |
| Product contract, assumptions, open questions                             | `docs/discovery.md`                                      |
| Modules, allowed dependencies, invariants, risk surfaces: the only policy | `architecture.json`, explained in `docs/architecture.md` |
| Every verification technique with its command                             | `docs/verification.md`                                   |
| Features and the journeys that exercise them                              | `docs/features.md`                                       |
| Findings deferred from earlier work                                       | `docs/backlog.md`                                        |

Change the architecture in this order: decision, then `architecture.json`, then code.
Import another module only through its public entry.
<!-- orchestrate:scaffold:end -->
