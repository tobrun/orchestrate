# Boundary enforcement

The boundary checker is a static analysis tool that lives in the project and turns `architecture.json` into a gate.
When code in one module imports code the contract does not allow, the checker halts the build and says what to do instead.
It is project code: reviewed, tested, and run on every change.

## Where it lives

Put it in a dedicated directory outside the product source roots, for example `tools/boundaries/`, with its fixtures beside it.
Write it in the project's main language so the project's own toolchain runs it and contributors can maintain it.
Give it one stable command, for example `make boundaries`, and call that same command locally, in the verify command, and in CI.

## Requirements

Policy:

1. `architecture.json` is the only policy input. Module names, paths, allowed edges, rule ids, messages, and exceptions are read from it, never hard-coded.
2. If you build on an existing import-graph engine, generate its configuration from `architecture.json`, commit the output, and fail when regeneration would change it. Never hand-edit generated configuration.

Analysis:

3. Parse source with the language's own parser or compiler API. Do not match import statements with regular expressions.
4. Resolve every import to a file, then to a module. Handle relative paths, path aliases, package-internal names, and re-exports.
5. Fail when a file under a source root belongs to no module.
6. Fail when a cross-module import is not listed in `may_depend_on`.
7. Fail when a cross-module import reaches past the target's `public_entry`.
8. Imports within one module and imports of external packages are out of scope unless a decision says otherwise.

Honesty:

9. Exit non-zero on any violation and on any inability to check: unreadable contract, parse error, unresolvable import, zero files scanned.
10. Print a summary that is derived from the run: files scanned, modules seen, rules loaded. A module with no files that is not marked `planned` is an error.
11. Honor `exceptions` exactly: one file, one target module. Fail on an exception that matches no current violation.
12. Support no inline suppression comment. An exception is a recorded decision in `architecture.json`.

## Diagnostics

A failure must let a human or an agent repair the code without guessing.

```text
src/ui/toolbar.ts:14: BOUNDARY-001: ui imports render (src/render/camera.ts)
  why:      Render runs off the main thread; a direct call blocks input handling.
  instead:  Publish a message through src/bus/index.ts and let render subscribe.
  decision: D-0005 in docs/decisions.md
```

Every diagnostic has the file and line, the rule id, both modules, the reason, the sanctioned route, and the decision id.
For a forbidden edge with no entry under `rules`, use a generic id such as `BOUNDARY-DENY`, print the modules the source may depend on, and point to the decisions of the source module.
Keep the `instead` text true: a route that does not exist starts another failure loop.

## Test the checker before trusting it

Write the fixtures before the implementation.

Invalid fixtures, each must be rejected with the expected rule id:

- A direct import of a forbidden module's public entry.
- An import of an internal file of an allowed module, past its public entry.
- An aliased or indirect path that resolves to a forbidden module.
- A re-export that leaks a forbidden module through an allowed one.
- A source file outside every module.

Near-miss fixtures, each must be accepted:

- An import of an allowed module through its public entry.
- A local name that resembles a forbidden module's name.
- A string literal or comment that contains a forbidden path.

Then test the installed path, because fixtures test the logic and not the wiring.
The self-test command must:

1. Copy the project to a disposable directory.
2. Plant a forbidden import at a path the production contract covers.
3. Run the normal boundary command there, the same one CI runs.
4. Assert a non-zero exit and the expected rule id in the output.
5. Remove the planted file, run again, and assert a zero exit.

This catches wrong file globs, an unregistered rule, a wrapper that swallows the exit status, and a checker that scans nothing.
The self-test runs as part of the verify command so the gate keeps proving it can still say no.

## Observation boundary

Every mechanism sees only some dependencies.
List in `docs/architecture.md` what this checker cannot observe in this stack, for example dynamic imports built from strings, reflection, dependency injection by name, runtime plugin discovery, or foreign-function calls.
For each gap choose one: ban the construct with a lint rule, route it through a declared registry the checker validates, or record the accepted gap as a decision.
A green result means the checked properties held within the observed scope.

## Wiring

- The verify command runs the boundary command and the self-test, and CI runs the verify command. CI is the authoritative gate.
- A local pre-commit hook is useful for fast feedback and is not a substitute for CI.
- Where the agent harness supports hooks that run after file edits, the boundary command is a good candidate; treat that as an optional accelerator.
- Changes to the checker, its fixtures, or `architecture.json` need the same review as product code, plus a ledger entry when policy changes.

## Other properties worth a custom check

Import boundaries are the baseline.
When a decision states another structural invariant, classify it before writing a rule.

| Property | Start with |
|---|---|
| A forbidden dependency edge | The boundary checker |
| A prohibited code shape or API call | A syntax-aware lint rule with fixtures |
| A value that must have a valid shape | Parsing, types, and parser tests |
| A hazardous capability, such as network or filesystem access | One owning module, and a rule that only it imports the capability |
| A behavior across a module seam | Contract tests |
| A style preference | The formatter, or nothing |

Prefer an interface that removes the hazardous option over a rule that polices it.
Block only on invariants; a weak blocking rule teaches agents to contort good code.
