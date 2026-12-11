# Decisions

The ledger of decisions made in this project by humans and agents.
Read the entries that touch your task before changing code.
Append a decision before the work that depends on it.

Rules:

- Entries are append-only. To change a decision, append a new one that supersedes it.
- `Depends on` lists the decisions this one assumes. When one of those changes, this one is reviewed.
- Run `python3 .orchestrate/scaffold.py impact D-000N` before changing a decision.
- Run `python3 .orchestrate/scaffold.py check` after editing this file.

Statuses: `proposed`, `accepted`, `needs-review`, `superseded`, `retired`.
`Decided by` starts with `human`, `agent`, or `inherited`.

## D-0001: Decisions are recorded in this ledger

- Status: accepted
- Date: 2026-12-11
- Decided by: human (owner)
- Depends on: none
- Supersedes: none
- Enforced by: `python3 .orchestrate/scaffold.py check` in the verify command

Context: Agents and humans both make choices in this project, and chat history does not survive.

Decision: Every choice that a future contributor could reasonably make differently is recorded here before the work that depends on it.
Decisions are linked through `Depends on` and `Supersedes`, and a changed decision triggers a review of everything that rests on it.

Consequences: Work that contradicts an accepted decision is reverted or preceded by a superseding entry.

Reconsider when: the ledger grows too large for one file to stay readable.

## D-0002: The product is a small TypeScript library on Node.js

- Status: accepted
- Date: 2026-12-11
- Decided by: human (owner)
- Depends on: none
- Supersedes: none
- Enforced by: `npm run typecheck` in the verify command; review of `package.json`

Context: tilekit starts as an empty repository. The owner stated the product shape and delegated the remaining stack choices.

Decision: tilekit is a library, written in TypeScript, that runs on Node.js. It is not a service and not a browser bundle.

Consequences: There is no deployment environment. Deploy, release, and post-release verification techniques mostly do not apply until that changes.

Reconsider when: a browser or service target is requested.

## D-0003: Node.js 24 or newer, ES modules only, erasable TypeScript syntax

- Status: accepted
- Date: 2026-12-11
- Decided by: agent (Claude, delegated by the owner)
- Depends on: D-0002
- Supersedes: none
- Enforced by: `engines` and `"type": "module"` in `package.json`; `erasableSyntaxOnly` and `verbatimModuleSyntax` in `tsconfig.json`, checked by `npm run typecheck`

Context: Node 24 runs `.ts` files directly by stripping types, which removes the need for a loader or a bundler during development.

Decision: The supported runtime is Node.js 24 or newer. The package is ESM only. Source uses only erasable TypeScript syntax (no enums, namespaces, or parameter properties) and relative imports carry the `.ts` extension, so Node runs tests and tools from source without a build step.

Consequences: Tests and project tools run with plain `node`. CommonJS consumers are not supported.

Reconsider when: a consumer needs CommonJS or an older Node.js line.

## D-0004: npm is the package manager and tsc is the only build tool

- Status: accepted
- Date: 2026-12-11
- Decided by: agent (Claude, delegated by the owner)
- Depends on: D-0003
- Supersedes: none
- Enforced by: `npm run build` inside `npm run smoke` in the verify command; `package-lock.json` used by `npm ci` in CI

Context: A small library needs a reproducible install and JavaScript plus declaration output, nothing more.

Decision: Dependencies are managed with npm and locked in `package-lock.json`. `tsc -p tsconfig.build.json` compiles `src` to `dist` with declarations, rewriting `.ts` import extensions to `.js`. Test files are not emitted. There is no bundler.

Consequences: Build configuration is two tsconfig files. `dist` is never committed.

Reconsider when: the library needs bundling, multiple output formats, or a monorepo.

## D-0005: TypeScript is pinned to the 6.0 line

- Status: accepted
- Date: 2026-12-11
- Decided by: agent (Claude, delegated by the owner)
- Depends on: D-0004
- Supersedes: none
- Enforced by: the `~6.0.3` range in `package.json` and `package-lock.json`; `npm run boundaries:test` fails if the compiler API it needs is missing

Context: TypeScript 7 is the current release, but its JavaScript package exposes only unstable API entry points (`typescript/unstable/*`). The boundary checker needs a stable parser, module resolver, and type checker API.

Decision: The project uses TypeScript `~6.0.3` for both compilation and the boundary checker.

Consequences: The project does not get the TypeScript 7 compiler speed. Upgrading is a decision, not a routine dependency bump.

Reconsider when: TypeScript 7 or later ships a stable programmatic API covering parsing, module resolution, and alias resolution.

## D-0006: Tests run on the built-in Node.js test runner

- Status: accepted
- Date: 2026-12-11
- Decided by: agent (Claude, delegated by the owner)
- Depends on: D-0003
- Supersedes: none
- Enforced by: `npm test` in the verify command

Context: Node 24 ships a test runner and an assertion library and runs TypeScript test files directly.

Decision: Tests use `node:test` and `node:assert/strict`. Product tests live beside the code they test as `*.test.ts` inside the module directory and belong to that module.

Consequences: No test framework dependency. Tests obey the same module boundaries as product code.

Reconsider when: the project needs features the built-in runner lacks, such as snapshot review tooling or browser execution.

## D-0007: Biome formats and lints

- Status: accepted
- Date: 2026-12-11
- Decided by: agent (Claude, delegated by the owner)
- Depends on: D-0002
- Supersedes: none
- Enforced by: `npm run lint` in the verify command

Context: The project wants one formatter and one linter with little configuration.

Decision: Biome is the only formatter and linter, with its recommended rule set. `npm run lint` runs `biome ci .`, which fails on formatting drift and on lint errors. `npm run format` rewrites files.

Consequences: One dev dependency covers both jobs. Formatting is not discussed in review.

Reconsider when: a needed lint rule exists only as an ESLint plugin.

## D-0008: The library is packaged for npm with one subpath export per module and no root entry

- Status: accepted
- Date: 2026-12-11
- Decided by: agent (Claude, delegated by the owner)
- Depends on: D-0004
- Supersedes: none
- Enforced by: `exports` in `package.json`, exercised by `npm run smoke` in the verify command

Context: The owner named exactly three modules, and every file under the source root must belong to one of them. A root entry file that wires the modules together would belong to none.

Decision: The package exposes one subpath export per module (`tilekit/<module>`), each mapped to that module's public entry in `dist`. There is no root export. The consumer creates the shared transport and passes it to the other modules. The package stays `private` and unpublished until a release decision is made.

Consequences: Composition lives in the consumer and in `tools/smoke/smoke.mjs`, not in `src`.

Reconsider when: consumers need a one-call setup, which would require a composition module and a new boundary decision.

## D-0009: The product has three modules: bus, render, and ui

- Status: accepted
- Date: 2026-12-11
- Decided by: human (owner)
- Depends on: D-0002, D-0008
- Supersedes: none
- Enforced by: `modules` in `architecture.json`, checked by `npm run boundaries` and `python3 .orchestrate/scaffold.py check`

Context: The owner defined the module map.

Decision: `bus` (in `src/bus`) is the asynchronous message transport. `render` (in `src/render`) turns viewport state into frames. `ui` (in `src/ui`) accepts input and presents status. Each module has one public entry, `index.ts` in its directory. Every file under `src` belongs to exactly one of them.

Consequences: Adding a fourth module needs a new decision and a contract change before any code.

Reconsider when: a responsibility appears that none of the three modules owns.

## D-0010: render and ui never import each other; both talk through the bus

- Status: accepted
- Date: 2026-12-11
- Decided by: human (owner)
- Depends on: D-0009
- Supersedes: none
- Enforced by: boundary checker rules BOUNDARY-001 and BOUNDARY-002 in `architecture.json`, run by `npm run boundaries`

Context: The owner requires render and ui to stay independent so either can be used, tested, or replaced without the other.

Decision: `render` and `ui` may each depend on `bus` and on nothing else in the project. `bus` depends on no other module. Code in `render` never imports code in `ui`, and code in `ui` never imports code in `render`, including type-only imports and re-exports. They interact only by publishing and subscribing on the bus.

Consequences: A new interaction between render and ui needs a message topic on the bus. A direct import fails the boundary checker.

Reconsider when: the bus becomes a measured bottleneck or an interaction cannot be expressed as messages.

## D-0011: The bus owns the message catalog

- Status: accepted
- Date: 2026-12-11
- Decided by: agent (Claude, delegated by the owner)
- Depends on: D-0009, D-0010
- Supersedes: none
- Enforced by: `npm run typecheck` (topics and payloads are typed from `src/bus/messages.ts`); `npm run boundaries` (no other shared location is importable by both modules)

Context: render and ui need to agree on topic names and payload shapes, and the only module both may import is bus.

Decision: Topic names and payload types shared between modules are declared in `src/bus/messages.ts` and exported from the bus public entry. The transport itself stays generic over a message map.

Consequences: Adding a cross-module message is a change to bus. The catalog is the contract between render and ui and is covered by their tests.

Reconsider when: the catalog grows domain logic, which would call for a separate contract module.

## D-0012: Bus delivery is always asynchronous and publish reports handler failures

- Status: accepted
- Date: 2026-12-11
- Decided by: agent (Claude, delegated by the owner)
- Depends on: D-0010
- Supersedes: none
- Enforced by: unit tests in `src/bus/bus.test.ts`, run by `npm test`

Context: The owner requires an asynchronous bus. The exact delivery semantics decide whether publishers can observe completion and failure.

Decision: `publish` never calls a handler before it returns. Handlers subscribed at the time of the call run in subscription order on a later microtask. The promise returned by `publish` resolves after every handler has settled and rejects with an `AggregateError` if any handler threw or rejected; one failing handler does not stop the others. The bus is in-process and holds no queue across process restarts.

Consequences: A publisher can await the full effect of a message. Two handlers that each await a publish to the other's topic wait on each other forever, so message flows must not form an awaited cycle.

Reconsider when: delivery needs to cross threads or processes, or back-pressure is required.

## D-0013: Module boundaries are enforced by a project-owned checker on the TypeScript compiler API

- Status: accepted
- Date: 2026-12-11
- Decided by: agent (Claude, delegated by the owner)
- Depends on: D-0005, D-0009, D-0010
- Supersedes: none
- Enforced by: `npm run boundaries`, `npm run boundaries:test`, and `npm run boundaries:self-test` in the verify command

Context: The boundary in D-0010 is only real if a tool rejects violations. The tool has to resolve imports the way the compiler does, including aliases and re-exports.

Decision: `tools/boundaries/check.ts` reads `architecture.json` as its only policy, parses every file under the source roots with the TypeScript compiler, resolves each import to a file and a module, and fails on any edge the contract does not allow, on any import past a public entry, and on anything it cannot check. Imports whose specifier is not a string literal are rejected in `src` because they cannot be resolved statically. A source file may not import a project file outside the source roots. There is no inline suppression; the only exemption is an entry under `exceptions` in the contract.

Consequences: `tools/` and `docs/` are outside the source roots and are not classified. Runtime wiring done by a consumer is not observed.

Reconsider when: an off-the-shelf import-graph tool can be generated from `architecture.json` with the same diagnostics and less code.

## D-0014: One verify command gates every change, locally and in GitHub Actions

- Status: accepted
- Date: 2026-12-11
- Decided by: agent (Claude, delegated by the owner)
- Depends on: D-0001, D-0006, D-0007, D-0013
- Supersedes: none
- Enforced by: `.github/workflows/verify.yml` runs `npm run verify` on every push and pull request

Context: Checks that are run separately get skipped.

Decision: `npm run verify` runs formatting and lint, type checking, the boundary checker with its fixture tests and self-test, the test suite, the build and smoke test, and the scaffold checks, stopping at the first failure. CI runs the same command and is the authoritative gate. The dispositions of all verification techniques are kept in `docs/verification.md`.

Consequences: A change is complete only when `npm run verify` exits 0. New blocking checks are added to that command, not beside it.

Reconsider when: the command becomes too slow to run before every change, at which point slow checks get their own named command and cadence.

## D-0015: A product driver walks every feature's journey against the built package

- Status: accepted
- Date: 2026-12-11
- Decided by: agent (Claude, delegated by the owner)
- Depends on: D-0008, D-0014
- Supersedes: none
- Enforced by: `npm run drive -- --all` in the verify command

Context: Tests exercise modules from source. Nothing showed, step by step, what a consumer of the built package observes, and every reviewer improvised a way to find out.

Decision: `docs/features.md` lists the features a consumer would name, each with one journey. `tools/driver/drive.mjs` walks a named journey through the package's public exports and prints every step with what was observed; it exits non-zero when a step fails. A change that adds a feature adds its row and its journey in the same pull request.

Consequences: Evidence for a change names the journey it came from. The driver lives outside the source roots and is not classified by the boundary checker.

Reconsider when: the library gains a display surface, at which point journeys capture frames instead of the status line.
