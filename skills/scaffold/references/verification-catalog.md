# Verification catalog

Agent-written code earns trust through layered evidence, not through review alone.
The catalog below is the full menu, grouped by when the technique runs.
It follows Cindy Sridharan's chart from "Testing in Production, the safe way".

`docs/verification.md` must give every technique exactly one disposition:

| Status | Meaning | Evidence column holds |
|---|---|---|
| `adopted` | It exists and runs now. | The command, or the mechanism and where it runs |
| `planned` | It is wanted and not built yet. | The trigger that makes it due, for example "before the first external user" |
| `not-applicable` | It cannot apply to this project. | The reason |

Listing all of them is deliberate.
A technique that is silently absent looks the same as one nobody considered.
`python3 .orchestrate/scaffold.py check` fails when a technique is missing, duplicated, or has no evidence.

## How to choose

Ask of each technique: what plausible failure would it detect here?
Adopt it when the answer is concrete and the consequence matters.
Do not adopt machinery that has no meaningful property to examine; mark it `planned` with a trigger or `not-applicable` with a reason.
Do not mark something `adopted` unless its command runs and can fail.

The minimum blocking baseline at scaffold time, wired into the verify command:

- Lint tests and the formatter.
- Static analysis: the boundary checker and the strictest type checking the language offers.
- The unit test runner, configured and in the verify command, so the first slice only adds tests. Scaffold writes no product behavior, so it writes no tests of behavior. Mark unit tests `planned` with the trigger "the first slice that builds a feature".
- A smoke test that builds and starts the program: the product driver's `smoke` journey, or a separate command when there is no driver.
- The checks from `.orchestrate/scaffold.py check`.

A library or command-line tool with no deployment marks most deploy, release, and post-release techniques `not-applicable`.
A service decides each of them deliberately and usually marks them `planned` with a trigger until it has an environment.

## Pre-production

| Technique | What it establishes |
|---|---|
| Unit tests | Local behavior of one unit in isolation. |
| Functional tests | A feature behaves as specified through its public interface. |
| Component tests | One module works through its public entry with its collaborators replaced. |
| Fuzz tests | Malformed or adversarial input does not crash or corrupt. |
| Property based tests | An invariant holds across a generated family of inputs. |
| Formal verification | A protocol or algorithm satisfies its model under stated assumptions. |
| Static analysis | Structural rules hold without running the code: boundaries, types, forbidden code shapes. |
| Mutation tests | The tests fail when the code is deliberately broken, so assertions are meaningful. |
| Coverage tests | Which code no test exercises. It does not show that assertions are meaningful. |
| Benchmark tests | The speed of a specific operation, tracked over time. |
| Contract tests | Both sides of a module or service seam agree on the interface. |
| Lint tests | Code style and known hazardous patterns. |
| Acceptance tests | The product meets the user-visible criteria for a feature. |
| Regression tests | A defect that was fixed stays fixed. |
| Smoke tests | The build starts and its most basic path works. |
| Usability tests | People can complete tasks; needs human observation. |
| UI/UX tests | The interface renders and behaves as designed, including visual comparison. |
| Penetration tests | An attacker cannot cross authority and data boundaries. |
| Threat modeling | Which assets, entry points, and adversaries the design must withstand. |
| Performance tests | The system meets latency and resource targets under expected conditions. |

## Deploy

| Technique | What it establishes |
|---|---|
| Integration tests | The deployed build works with its real dependencies. |
| Tap compare | The new version answers real requests the same way the current one does. |
| Load tests | Capacity assumptions hold at expected and peak traffic. |
| Shadowing | The new version handles mirrored production traffic without affecting users. |
| Config tests | Configuration is valid and safe before it takes effect. |
| Soak tests | No leak or degradation appears under sustained load over time. |

## Release

| Technique | What it establishes |
|---|---|
| Canarying | A small share of real traffic is healthy on the new version before the rest follows. |
| Monitoring | Release health is visible through metrics and alerts while exposure grows. |
| Traffic shaping | Exposure to the new version can be controlled and reversed. |
| Feature flagging | Behavior can be turned on and off without a deploy. |
| Exception tracking | New errors are captured, grouped, and attributed to the release. |

## Post-release

| Technique | What it establishes |
|---|---|
| Teeing | Production traffic can be copied to another system for comparison. |
| Profiling | Where production time and memory actually go. |
| Logs/events | What happened, in enough structured detail to reconstruct it. |
| Chaos testing | The system tolerates injected failure of its dependencies. |
| Monitoring | Ongoing health against service objectives. |
| A/B tests | Which variant produces the better outcome for users. |
| Tracing | How a single request moved through the system. |
| Dynamic exploration | Unanticipated questions about production can be answered on demand. |
| Real user monitoring | What users actually experience on their devices. |
| Auditing | Who did what, kept for accountability. |
| Oncall experience | The people who are paged can diagnose and repair with what the system gives them. |

## The verify command

One command runs every adopted pre-production technique that is fast enough to block a change.
Name it in the plan, in AGENTS.md, and in CI.
Slower techniques, such as mutation or soak tests, get their own named command and cadence, stated in the evidence column.
A required check that is skipped or cannot run is a failure, not a pass.

The verify command runs in every verification and after every repair, so its time is paid many times in one slice.
It has a time budget: 300 seconds, or what `mark --verify-budget <seconds>` records. State it in `docs/verification.md`.
When a run goes past the budget, the orchestrate skill starts no new slice until the command is faster.
Run independent parts at the same time, make the tests faster, or move the slow technique to its own command; `orchestrate.py stats` shows the longest run for each slice.
A project with a product driver also gets a quick command for the rounds before the last check; references/product-driver.md says how.

Mutation testing belongs here as a technique with a tool and a threshold, when the project wants that assurance.
A tool gives the same surviving set each time, so the gaps can be closed once.
A reviewer that mutates by hand finds a different set each time; the verify skill limits that to one check for each acceptance criterion.
