# Verification catalog

assets/verification.md lists the techniques (after Cindy Sridharan, "Testing in Production, the safe way"). Give each exactly one disposition:

| Status | Evidence column holds |
|---|---|
| `adopted` | The command, or the mechanism and where it runs. It runs now and can fail |
| `planned` | The trigger that makes it due, for example "before the first external user" |
| `not-applicable` | The reason |

## How to choose

Ask of each technique what plausible failure it would detect here, and adopt it when the answer is concrete and the consequence matters. Do not mark a technique `adopted` unless its command runs and can fail; a document or a policy is not a command.
A library or command-line tool without a deployment marks most deploy, release, and post-release techniques `not-applicable`. A service usually marks them `planned` until it has an environment.

The minimum at scaffold time, in the verify command:

- Lint tests and the formatter.
- Static analysis: the boundary checker and the strictest type checking of the language.
- The unit test runner, configured. There is no product behavior to test yet, so mark unit tests `planned`, with the trigger "the first slice that builds a feature".
- A smoke test: the driver's `smoke` journey, or a separate command without a driver.
- `.orchestrate/scaffold.py check`.

## The verify command

One command runs every adopted pre-production technique that is fast enough to block a change. A required check that is skipped or cannot run is a failure.
A slower technique, such as mutation or soak tests, gets its own command and cadence, stated in the evidence column.

Its time is paid in every verification round, so it has a budget: 300 seconds, or what `mark --verify-budget <seconds>` records. State it in `docs/verification.md`, and run independent parts at the same time.
