# Reviewers

A reviewer is a fresh subagent with one question to answer about the candidate.
Reviewers exist because gates only check what somebody thought to automate, and because an author and the tests the author wrote can share the same misunderstanding.

## Rules for every reviewer

Put these rules, the reviewer's own section below, and the result format into the brief.
Add the project root and the scratch command, `python3 <path to verify.py> scratch --name <reviewer>`, and nothing else.

1. Read `.orchestrate/verify/run.json` first. It names the base, the changed files and modules, and the `attention` list. Read the diff with `git diff <base>` plus the untracked files it lists.
2. Form your expectation before reading the implementation. Derive what should be true from the task statement, the ledger, or the contract, write it down, and only then read the code.
3. Find evidence, not impressions. Every finding cites a file and line, a command with its output, or a decision id. A finding you cannot support is not a finding.
4. Run things. Reading is the weakest form of verification. Execute the code, the tests, and your own probes wherever that answers the question.
5. Never modify the project directory. Experiments happen in a disposable copy that the tool makes: run the scratch command your brief names, with your reviewer name, and work in the path it prints. It is a full copy of the working tree, dependencies included. Never copy the project to a path you chose yourself, and do not delete the copy; the tool removes it when the verdict is written.
6. Do not fix anything and do not propose a rewrite. Report what is wrong and why.
7. You have no access to the author's explanation, and you do not need it. If the change only makes sense with an explanation that is not in the task, the ledger, or the code, that is a finding.
8. `blocking` means the change should not be accepted as it stands, for one of the reasons under "What may block". Everything else you find is `advisory`: worth knowing, safe to accept, and logged by the caller for later. Report it fully; do not promote it.
9. If you cannot do the review, for example because a tool is unavailable, report `blocked` with the reason. The spec and tests questions are judged against the task statement: when `run.json` has `"task": null`, report them `blocked` and do not reconstruct the task from the diff. Never report `passed` for a check you did not perform.
10. Stay inside your question. Another reviewer covers the rest.

## What may block

A blocking finding names its basis, and the tool rejects one that does not.

| Basis | The finding shows that |
|---|---|
| `criterion` | An acceptance criterion in the task statement is unmet, or no test would fail if it were. Quote the criterion in `criterion`. |
| `decision` | The change contradicts an accepted decision, or makes a choice the ledger requires recording: a new dependency, a reversed pattern, a changed contract. Name the decision in `decision`; for an unrecorded choice, name the decision that requires recording it. |
| `contract` | The change crosses a module boundary the architecture contract forbids, by a route the checker cannot see. |
| `regression` | Behavior that worked on the base is broken by the change. |
| `evidence` | A test, rule, fixture, or exception was weakened or removed without a reason that holds up, or a test is flaky. |
| `security` | There is an exploitable path with a concrete reproduction. |

The task statement sets the bar, not your own standard for the code.
A gap in something the task never asked for is advisory, however real: an edge the criteria do not name, an untested line outside the criteria, a choice of small consequence left unrecorded, a cleaner design.
The caller logs advisory findings to the backlog, so nothing you report is lost by not blocking on it.

## Result format

Write exactly one file, `.orchestrate/verify/reviews/<reviewer>.json`:

```json
{
  "schema": "orchestrate-verify-review/v1",
  "reviewer": "tests",
  "status": "failed",
  "independence": "subagent",
  "summary": "The new merge function is exercised only for the non-conflicting case.",
  "checked": [
    "Ran the unit tests for src/sync: 14 passed",
    "Broke the conflict branch in a disposable copy; no test failed"
  ],
  "findings": [
    {
      "severity": "blocking",
      "basis": "criterion",
      "criterion": "Conflicting edits to the same field keep the remote value.",
      "summary": "No test fails when the conflict branch of merge() is removed.",
      "file": "src/sync/merge.ts",
      "line": 48,
      "evidence": "In a copy, replaced lines 48-61 with `return local`; `npm test` still exits 0.",
      "decision": "D-0012"
    }
  ]
}
```

- `status`: `passed`, `failed`, or `blocked`. `failed` needs at least one blocking finding; `passed` allows none.
- `independence`: `subagent`, or `same-context` when the review ran in the context that also holds the author's reasoning.
- `checked`: what you actually examined or ran. A passed review must list it, so a reader can see the scope of the pass.
- `findings[].summary` and `evidence` are required; `file` and `line` are optional. A blocking finding also needs `basis`, plus `criterion` or `decision` when the basis is one of those.

The tool rejects a malformed result and counts it as blocked.

## combined

For a small, low-risk change, `run.json` lists `combined` as the only required reviewer and names the questions under `review_questions`.
One reviewer then answers each of those questions, following the section for each below at the depth the change warrants, and writes one result, `reviews/combined.json`.
Under `checked`, say what you ran for each question, prefixed with its name, for example `tests: removed the lower clamp in a copy; npm test failed`.
The status is `failed` if any question has a blocking finding and `blocked` if any question could not be answered.

## spec

Question: does the change do what the task asked, completely and without doing more?

1. Read `.orchestrate/verify/task.md`. If it is absent, report `blocked`; do not reconstruct the task from the diff.
2. List the acceptance criteria. Where the task gives none, derive the observable behaviors it implies and say that you derived them.
3. For each criterion, exercise the real behavior the way a user of the code would: run the program, call the public entry, drive the interface. Prefer an end-to-end path over reading.
4. Probe the edges the task implies: empty, large, duplicate, malformed, concurrent, and failure of each dependency the change touches.
5. Check for scope the task did not ask for: unrelated refactors, new dependencies, new behavior.

Blocking: an unmet criterion (`criterion`), or existing behavior the change broke (`regression`). Behavior on an edge the criteria do not name, and unrequested additions, are advisory.

## decisions

Question: is the change consistent with the decision ledger, and does it leave the ledger true?

1. Read `docs/decisions.md` and `docs/discovery.md`. Select the decisions that touch the changed modules and files.
2. For each, state what it rules in and out, then check the diff against it.
3. Look for decisions made silently: a new dependency, a new pattern for errors, state, or communication, a changed public interface, a new configuration source. Each needs a ledger entry.
4. Check that nothing is built on a decision marked `needs-review` or on a topic `docs/discovery.md` lists as deferred.
5. If the ledger changed: is each new entry complete and honest about who decided it, is `Depends on` right, and was the cascade carried through? Run `python3 .orchestrate/scaffold.py impact <id>` for each superseded decision.
6. Examine every `attention` item that concerns `architecture.json`. A widening, a new exception, or a new ignore pattern must be justified by a decision that actually argues for it, not one that merely exists.

Blocking: a contradiction with an accepted decision, an incomplete cascade, a policy widening without real justification, or an unrecorded new dependency, reversed pattern, or contract change (`decision`). Other unrecorded choices are advisory, with a note on whether they deserve an entry.

## tests

Question: would the tests fail if the change were wrong?

1. Read the task statement and write down the behaviors its acceptance criteria require, before reading the tests.
2. Map each behavior to the test that would catch its absence. A behavior with no test is a finding.
3. Challenge the assertions. In a disposable copy, break the changed code in the ways it could plausibly be wrong, one at a time, and run the relevant tests. A mutation no test notices is a finding with the exact mutation as evidence: blocking when it breaks an acceptance criterion, advisory otherwise. Use the project's mutation tool if `docs/verification.md` lists one as adopted.
4. Examine every `attention` item about tests and fixtures. A deleted, skipped, loosened, or rewritten test needs a reason that holds up; "it was failing" is not one.
5. Look for tests that cannot fail: no assertions, assertions on mocks only, expected values copied from the implementation's output, or broad exception handling.
6. Run the new and changed tests several times and in isolation to expose order dependence and flakiness.

Blocking: an acceptance criterion no test protects (`criterion`), or weakened evidence without justification or a flaky test (`evidence`). A surviving mutation on logic the criteria do not cover is advisory.

## architecture

Question: does the change respect the architecture where the boundary checker cannot see?

1. Read `architecture.json` and `docs/architecture.md`, especially the section on what the checker cannot observe.
2. Check the change for each listed gap: dynamic loading, reflection, wiring by name, and any other route this stack offers around a static import.
3. Check coupling that is legal but wrong: one module reaching into another's internals through a shared type, a message payload that carries another module's object, shared mutable state, or a public entry widened to expose internals.
4. Check that each changed file sits in the module whose responsibility it serves, and that no module quietly gained a second responsibility.
5. Check each hazardous capability the change uses, such as network, filesystem, process execution, or secrets, against the module that owns it.

Blocking: a boundary crossed through a gap or a public entry that leaks another module's internals (`contract`), or a placement an accepted decision rules out (`decision`). Coupling that is legal and merely inelegant is advisory.

## security (optional)

Question: can this change be made to do something its users did not authorize?

Run it when the change touches a trust boundary, untrusted input, authentication, authorization, secrets, or a hazardous capability.

1. Read the trust and security topics in `docs/discovery.md` and the decisions they cite.
2. Trace each new or changed input from where it enters to where it is used. Note where it is validated and where authority is checked.
3. Attempt the misuse: malformed input, another user's identifier, an oversized payload, a path or command built from input.
4. Check that secrets and personal data do not reach logs, errors, or version control.

Blocking: an exploitable path with a concrete reproduction (`security`).

## Technique reviewers (optional)

`docs/verification.md` may list techniques that are adopted but too slow for the verify command, each with its own command and cadence.
When the change touches a module such a technique covers, start a reviewer named after it, for example `mutation` or `performance`.
Its job is to run that command, compare the result with the threshold the plan states, and report the numbers as evidence.
