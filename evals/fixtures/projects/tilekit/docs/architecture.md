# Architecture

`architecture.json` at the project root is the policy: the only list of modules and of the dependencies allowed between them.
This file explains that policy. It does not repeat the list of allowed imports; read the contract for that.

## Modules

tilekit is a library of three modules (D-0009). Each lives in one directory under `src` and is imported by other modules only through its `index.ts`.

**bus** (`src/bus`) is the asynchronous message transport.
It owns delivery semantics (D-0012): a handler never runs before `publish` returns, and the promise from `publish` settles after every handler has.
It also owns the message catalog in `src/bus/messages.ts` (D-0011), because it is the only place both other modules can see.
It depends on no other module.

**render** (`src/render`) turns viewport state into frames.
It subscribes to viewport messages, computes a frame, and announces the result on the bus.
It does not know who moved the viewport.

**ui** (`src/ui`) accepts input and presents status.
It publishes what the user did and shows what comes back.
It does not know who draws.

There is no composition module and no root entry (D-0008).
A consumer creates a bus and hands it to `createRenderer` and `createUi`; `tools/smoke/smoke.mjs` does exactly that against the built package.

## Boundaries

| Boundary                                                                             | Decision       | Enforced by             |
| ------------------------------------------------------------------------------------ | -------------- | ----------------------- |
| ui never imports render                                                              | D-0010         | `BOUNDARY-001`          |
| render never imports ui                                                              | D-0010         | `BOUNDARY-002`          |
| Any other dependency the contract does not list, such as bus importing either module | D-0009, D-0010 | `BOUNDARY-DENY`         |
| A module is imported only through its public entry                                   | D-0009         | `BOUNDARY-ENTRY`        |
| Every file under `src` belongs to a module                                           | D-0009         | `BOUNDARY-UNCLASSIFIED` |
| Source files do not import project files outside `src`                               | D-0013         | `BOUNDARY-OUTSIDE`      |

The sanctioned route between render and ui is a message: declare the topic in `src/bus/messages.ts`, publish from one side, subscribe on the other.

## Authority and untrusted data

The library runs in the consumer's process with the consumer's authority.
It opens no files, sockets, or child processes, and nothing in `src` imports a Node.js capability module.
The only data entering the system is what the consumer passes to the public functions and publishes on the bus; payloads are trusted to match their TypeScript types and are not validated at run time.
`render` rejects a zoom level that is not a non-negative integer, because it computes with it.
When a module starts to read serialized or external data, that module owns its validation and the threat model in `docs/verification.md` becomes due.

## How boundaries are checked

`npm run boundaries` runs `tools/boundaries/check.ts` (D-0013).
It reads `architecture.json`, loads every file under the source roots into a TypeScript program, resolves each import with the compiler's own module resolution (so `tsconfig.json` path aliases and `package.json` `imports` are followed), and maps the resolved file to a module.
It also resolves imported bindings to their original declarations, so a binding from a forbidden module that arrives re-exported through an allowed module is reported at the importing file.
It fails on violations and on anything it cannot check: an unreadable contract, a file that does not parse, an import that does not resolve, a module with no files, or an exception that matches nothing.

Tests inside a module directory (`*.test.ts`) belong to that module and obey the same rules.
`tools/` and `docs/` are outside the source roots: the checker does not classify them and does not restrict what they import. Nothing in `src` may import them.

## What the checker cannot observe

| Gap                                                                                                                                                       | How it is handled                                                                                                              |
| --------------------------------------------------------------------------------------------------------------------------------------------------------- | ------------------------------------------------------------------------------------------------------------------------------ |
| `import()` or `require()` with a computed specifier                                                                                                       | Banned in `src`: the checker rejects it as `BOUNDARY-DYNAMIC`.                                                                 |
| Module loading that does not use `import` or a function named `require`, such as `import.meta.resolve`, a renamed `createRequire` result, `eval`, or `vm` | Accepted gap (D-0013). Caught in review; none of these has a use in this library.                                              |
| Runtime wiring by a consumer, for example passing a render object into ui through a callback or a bus payload                                             | Accepted gap. The payload types in `src/bus/messages.ts` are plain data, and review of that file is the control.               |
| Structural coupling without an import: ui declaring a type that happens to match a render internal                                                        | Accepted gap. No import exists, so no dependency is recorded.                                                                  |
| Types that reach a module through an allowed module's signatures without being re-exported by name                                                        | Accepted gap. bus may depend on nothing, so its signatures cannot mention render or ui types without a `BOUNDARY-DENY` in bus. |
| Imports of external packages and Node.js built-ins                                                                                                        | Out of scope by design. The library has no runtime dependencies; adding one is a decision.                                     |
| Code outside `src` (`tools/`, the smoke test)                                                                                                             | Not classified. The smoke test imports all three modules on purpose, as a consumer does.                                       |

A green result means these properties held for the files under `src` at the time of the run.

## Risk surfaces

`architecture.json` lists under `risk` the paths where a small change can do large damage.
There is one: `package.json` and the CI workflow, which define what `npm run verify` runs and what the package exports (D-0014).
A change that touches it is reviewed by separate reviewers, including a security reviewer, whatever its size.

## Features and the product driver

`docs/features.md` lists what a consumer can do with the library, and `tools/driver/drive.mjs` walks the journey for each against the built package (D-0015).
The driver is outside the source roots, like the smoke test, and imports all three modules on purpose.

## Changing the architecture

1. Record the decision in `docs/decisions.md`. If it changes an accepted decision, run `python3 .orchestrate/scaffold.py impact D-000N` and follow the cascade.
2. Change `architecture.json`.
3. Change the code.
4. Run `npm run verify`.

Do not add an entry under `exceptions`, an `ignore` pattern, or a wider `may_depend_on` to make a failing change pass.
A greenfield project has no exceptions, and this one should not acquire any.
