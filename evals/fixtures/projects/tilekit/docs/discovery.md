# Discovery

The record of the interview that preceded this project's foundation.
It exists so nobody has to guess which questions were asked, what was assumed, and what is still open.

## Product contract

tilekit is a small TypeScript library for Node.js that turns viewport state into frames.
Its users are developers who wire its three modules, `bus`, `render`, and `ui`, into their own application.

In its first release it must let a consumer move a viewport and read the status of the frame drawn for it, with `render` and `ui` usable and testable without each other.
It does not draw to a real display, load tile data, run as a service, or collect telemetry.

## Coverage

Every topic has exactly one disposition.
`decided` cites the ledger entries that settle it.
`deferred` names an owner and the trigger that forces the decision.
`not-applicable` gives the reason.

| Area         | Topic                                          | Status         | Evidence                                                                                            |
| ------------ | ---------------------------------------------- | -------------- | --------------------------------------------------------------------------------------------------- |
| Product      | Purpose and users                              | decided        | D-0002                                                                                              |
| Product      | Scope and non-goals                            | decided        | D-0002, D-0009                                                                                      |
| Product      | Success criteria                               | deferred       | owner: project owner; due before the first published release                                        |
| Product      | Critical user journeys                         | decided        | D-0015; listed in `docs/features.md`                                                                |
| Domain       | Domain model and invariants                    | decided        | D-0011, D-0012                                                                                      |
| Domain       | Data ownership and lifecycle                   | not-applicable | The library stores nothing; state lives in the consumer's process and ends with it                  |
| Domain       | Ambiguous and edge-case behavior               | decided        | D-0012                                                                                              |
| Interfaces   | External systems and integrations              | not-applicable | No runtime dependencies and no external systems (D-0002)                                            |
| Interfaces   | Public interface and compatibility             | decided        | D-0008                                                                                              |
| Interfaces   | Trust boundaries and untrusted input           | deferred       | owner: project owner; due when a module parses serialized or untrusted input, such as tile data     |
| Architecture | Module responsibilities                        | decided        | D-0009                                                                                              |
| Architecture | Communication between modules                  | decided        | D-0010, D-0011                                                                                      |
| Architecture | State and concurrency                          | decided        | D-0012                                                                                              |
| Architecture | Failure modes and recovery                     | decided        | D-0012                                                                                              |
| Architecture | Configuration and environments                 | not-applicable | The library reads no configuration at run time                                                      |
| Architecture | Hazardous capabilities                         | decided        | D-0014; the verify command and CI workflow are the risk surface in `architecture.json`              |
| Quality      | Performance and scale                          | deferred       | owner: project owner; due when a latency or throughput target is stated (D-0010, reconsider clause) |
| Quality      | Security and privacy                           | deferred       | owner: project owner; due before the package is published or reads untrusted input                  |
| Quality      | Accessibility and localization                 | not-applicable | A programmatic library with no human-operated interface                                             |
| Quality      | Observability                                  | not-applicable | The library writes no logs; bus messages are its only events and belong to the consumer             |
| Delivery     | Platforms and runtime                          | decided        | D-0003                                                                                              |
| Delivery     | Build and distribution                         | decided        | D-0004, D-0008                                                                                      |
| Delivery     | Release and rollback                           | deferred       | owner: project owner; due before the first published release                                        |
| Delivery     | Dependency policy                              | decided        | D-0004, D-0005                                                                                      |
| People       | Ownership and approval                         | decided        | D-0001                                                                                              |
| People       | Agent authority limits                         | decided        | D-0001, D-0014                                                                                      |
| People       | Constraints and deadlines                      | not-applicable | No deadline or external constraint was stated                                                       |
| Legacy       | Existing debt and violations                   | not-applicable | Greenfield project with no boundary exceptions                                                      |
| Legacy       | Migration and compatibility with current users | not-applicable | No release exists, so there are no current users                                                    |

## Assumptions

Things taken as true without proof. Each names what would break if it is wrong.

- Consumers run Node.js 24 or newer - if wrong: the package fails to load, because it ships erasable TypeScript syntax compiled for ES2023 (D-0003).
- One process and one thread - if wrong: the delivery guarantees of D-0012 no longer describe what a subscriber sees.

## Risks and edge cases

The outcome of the blind-spot pass: what could make this foundation wrong, and where each item is handled.

| Risk or edge case                                       | Handled by                                           |
| ------------------------------------------------------- | ---------------------------------------------------- |
| A handler throws while a message is delivered           | D-0012: `publish` rejects with every handler failure |
| render and ui grow a direct dependency                  | D-0010, `npm run boundaries`                         |
| The verify command is weakened to get a change through  | RISK-001 in `architecture.json`, D-0014              |
| A change works from source and breaks the built package | `npm run smoke` and `npm run drive -- --all`, D-0015 |

## Open questions

Questions nobody could answer yet. Each has an owner and the date or event by which it must be settled.

- What latency does a frame have to meet? - owner: project owner - due: when a display surface is added
