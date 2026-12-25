# Boundary enforcement

The boundary checker is project code that turns `architecture.json` into a gate.
Put it outside the source roots, for example in `tools/boundaries/` with its fixtures, in the project's main language, behind one command such as `make boundaries`.

## Requirements

1. `architecture.json` is the only policy input; hard-code nothing. If you generate the configuration of an import-graph engine from it, commit the output and fail when it is stale.
2. Parse with the language's own parser or compiler API, not with regular expressions.
3. Resolve every import to a file and then a module: relative paths, aliases, package-internal names, re-exports.
4. Fail on a file under a source root without a module, on a cross-module import that `may_depend_on` does not list, and on one that reaches past the target's `public_entry`. Imports within a module and of external packages are out of scope unless a decision says otherwise.
5. Exit non-zero also when it cannot check: unreadable contract, parse error, unresolvable import, zero files scanned, a module with no files that is not `planned`.
6. Print the files scanned, modules seen, and rules loaded, from the run itself.
7. Honor `exceptions` exactly, one file and one target module, and fail on one that matches no violation. Support no inline suppression.

## Diagnostics

```text
src/ui/toolbar.ts:14: BOUNDARY-001: ui imports render (src/render/camera.ts)
  why:      Render runs off the main thread; a direct call blocks input handling.
  instead:  Publish a message through src/bus/index.ts and let render subscribe.
  decision: D-0005 in docs/decisions.md
```

For an edge with no entry under `rules`, print the id `BOUNDARY-DENY`, the modules the source may depend on, and its decisions.
The `instead` route must exist.

## Test the checker before trusting it

Write the fixtures first. It must reject each of these with the expected rule id:

- A direct import of a forbidden module's public entry.
- An import of an internal file of an allowed module.
- An aliased or indirect path to a forbidden module.
- A re-export that leaks a forbidden module through an allowed one.
- A source file outside every module.

It must accept each near miss: an allowed module through its public entry, a local name that resembles a forbidden module, and a string or comment with a forbidden path.

The self-test tests the wiring, as part of the verify command:

1. Copy the project to a disposable directory and plant a forbidden import at a path the contract covers.
2. Run the normal boundary command there, and assert a non-zero exit and the rule id.
3. Remove the file, run again, and assert exit 0.

## Observation boundary

List in `docs/architecture.md` what the checker cannot see in this stack: dynamic imports, reflection, injection by name, plugin discovery, foreign-function calls.
For each: ban it with a lint rule, route it through a registry that the checker validates, or record the accepted gap as a decision.

## Invariants beyond imports

An invariant is a prohibited code shape or API call that a decision established, such as raw SQL outside the data layer.
Prefer an interface that removes the hazardous option.

1. Read ids, `allowed_in`, and messages from `architecture.json`. When the project's linter holds the rule, fail when its configuration disagrees with the contract.
2. Analyze syntax: a string or comment with the forbidden name is not a violation.
3. Print the same diagnostic as the boundary checker, and support no inline suppression.
4. Assert that each invariant rejects its `fixture` with its id, and accepts the same shape in an `allowed_in` path.
5. Use one command, recorded with `mark --invariants`.

In existing code, fix each violation in the same change or list it as an exact, owned exception with a review date. Never use a warning or exclude a directory: agents copy the code they see.
