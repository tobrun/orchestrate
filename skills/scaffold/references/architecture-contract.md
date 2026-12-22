# Architecture contract

Two files describe the architecture, each with one job.

- `architecture.json` at the project root is the policy. It is the only list of modules and allowed dependencies, and the boundary checker reads nothing else.
- `docs/architecture.md` is the explanation. It says why the modules exist and what the checker cannot see.

Do not keep a second list of allowed imports anywhere, including in prose.

## Designing the module map

Begin with responsibilities, not layers.
A module owns one responsibility, lives in its own directory, and exposes one narrow public entry point.
Put an invariant in the module that owns the data it protects.
When two modules must not know about each other, name the third module that carries their communication and make it the only dependency both share.
Cross-cutting concerns such as logging, configuration, and messaging are modules with designed interfaces, not exemptions.

Greenfield: the map is a proposal for the user to accept.
Brownfield: the map describes the directories that already exist; record it as inherited before proposing any improvement.

## Schema

```json
{
  "schema": "orchestrate-architecture/v1",
  "default_dependency_policy": "deny",
  "source_roots": ["src"],
  "ignore": ["src/generated/*"],
  "modules": {
    "bus": {
      "purpose": "Asynchronous message transport between modules.",
      "paths": ["src/bus"],
      "public_entry": "src/bus/index.ts",
      "may_depend_on": [],
      "decisions": ["D-0004"]
    },
    "render": {
      "purpose": "Draws frames from scene state.",
      "paths": ["src/render"],
      "public_entry": "src/render/index.ts",
      "may_depend_on": ["bus"],
      "decisions": ["D-0003"]
    },
    "ui": {
      "purpose": "Handles input and presents controls.",
      "paths": ["src/ui"],
      "public_entry": "src/ui/index.ts",
      "may_depend_on": ["bus"],
      "decisions": ["D-0003"]
    }
  },
  "rules": [
    {
      "id": "BOUNDARY-001",
      "from": "ui",
      "to": "render",
      "why": "Render runs off the main thread; a direct call blocks input handling.",
      "instead": "Publish a message through src/bus/index.ts and let render subscribe.",
      "decision": "D-0005"
    },
    {
      "id": "BOUNDARY-002",
      "from": "render",
      "to": "ui",
      "why": "Render must stay usable without a UI, for example in tests and headless export.",
      "instead": "Publish a message through src/bus/index.ts and let ui subscribe.",
      "decision": "D-0005"
    }
  ],
  "exceptions": [],
  "invariants": [
    {
      "id": "INV-001",
      "forbids": "Calling setTimeout or setInterval directly.",
      "allowed_in": ["src/bus/scheduler.ts"],
      "why": "Timers created ad hoc are not cancelled on teardown and leak across tests.",
      "instead": "Use scheduler.after() from src/bus/index.ts, which cancels with its owner.",
      "decision": "D-0005",
      "fixture": "tools/invariants/fixtures/invalid/inv-001"
    }
  ],
  "risk": [
    {
      "id": "RISK-001",
      "capability": "schema migration",
      "paths": ["db/migrations/*"],
      "why": "A migration runs once against production data and cannot be reverted by reverting the commit.",
      "decision": "D-0005"
    }
  ],
  "suppressions": ["tilekit-allow\\("]
}
```

| Key | Meaning |
|---|---|
| `default_dependency_policy` | Always `deny`. A dependency between modules is legal only if `may_depend_on` names it. |
| `source_roots` | Directories in which every file must belong to a module. An unclassified file fails the check. |
| `ignore` | Path patterns under the source roots that belong to no module, such as generated code. `*` also matches `/`. Keep these narrow. |
| `modules.<name>.purpose` | The single responsibility the module owns. |
| `modules.<name>.paths` | Directories that make up the module. Paths of different modules never overlap. |
| `modules.<name>.public_entry` | The only file or directory other modules may import. Omit only when the language already enforces visibility. |
| `modules.<name>.may_depend_on` | Modules this one may import. Cycles are rejected. |
| `modules.<name>.decisions` | Accepted ledger entries that established the module and its dependencies. |
| `modules.<name>.journeys` | Optional. The journeys from `docs/features.md` that exercise this module; empty when none does. A verification round runs the journeys of the changed modules. Not policy: changing the list needs no decision. |
| `modules.<name>.planned` | `true` for a declared module whose directory does not exist yet. A missing directory is otherwise an error, so a typo cannot pass as an empty module. |
| `rules` | Forbidden edges that deserve a teaching message. Each has an id, the reason, the sanctioned route, and its decision. An edge without a rule is still forbidden. |
| `exceptions` | Exact, owned, temporary violations. See below. |
| `invariants` | Forbidden code shapes other than imports. Each has an id, what it forbids, where the shape is allowed, the reason, the root-cause fix, its decision, and the invalid fixture its check must reject. Optional. |
| `risk` | Paths where a small change can do large or irreversible damage. Each has an id, the capability, path patterns, the reason, and its decision. A change that touches one gets separate reviewers and a security review from the verify skill, whatever its size. Optional. |
| `suppressions` | Regular expressions for this project's own ways of silencing a check. The verify skill flags an added line that matches one, alongside the common markers it already knows. Optional. |

## Invariants

An invariant is a rule about the shape of code that a decision established and a machine can check: a hazardous API used only by its owning module, no imperative timers, no raw SQL outside the data module, no secrets read outside configuration.
It gets the same treatment as a boundary rule: an id, a message that teaches the fix, a decision, and proof that its check can say no.

- `forbids` says what is not allowed, precisely enough that two people would agree on a given line.
- `allowed_in` lists where the shape is legitimate, usually the one module that wraps it. Empty means nowhere.
- `instead` is the root-cause fix, not a way to silence the rule.
- `fixture` is a file or directory holding code that breaks the invariant. The invariants check must reject it with this id, exactly as the boundary self-test plants a forbidden import.

`scaffold.py check` validates the declaration and that the fixture exists.
The check itself is project code, built as references/boundary-enforcement.md describes, and recorded in the marker with `mark --invariants`.

Add an invariant when a correction or a review finding recurs, when a decision bans something, or when discovery named a hazard.
Do not add one for taste.

## Risk surfaces

Take the list from discovery: trust boundaries, hazardous capabilities, data ownership and lifecycle, release and rollback.
Typical entries are migrations, authentication and authorization, payment and billing code, deletion or export of stored data, outbound email and notifications, infrastructure and deployment definitions, and the CI workflow itself.

Patterns are relative to the repository root; `*` also matches `/`, and a directory covers everything under it.
Keep the list short and real: a surface that covers half the repository makes every change a full review and teaches everyone to ignore it.
Removing an entry weakens the policy and needs a decision, like removing a rule.

Tests that live inside a module directory belong to that module.
A separate test tree outside the source roots is not classified; say in `docs/architecture.md` how the checker treats it.

## Exceptions

A greenfield project starts with none.
A brownfield project may need them so the gate can be turned on before the debt is repaid.

```json
{
  "file": "src/ui/legacy_preview.ts",
  "to": "render",
  "decision": "D-0009",
  "owner": "tobrun",
  "review_by": "2027-03-01"
}
```

An exception names one file and one target module, cites the decision that accepted the debt, and has an owner and a review date.
It never covers a directory.
The checker fails on any violation not listed, and on any listed exception that no longer corresponds to a real violation, so the list can only shrink.
Never regenerate the list automatically.

## docs/architecture.md

Write, in prose:

- Why each module exists and what it owns.
- Where authority and untrusted data enter the system.
- For each boundary, the decision id that established it and the rule id that enforces it.
- The checker's observation boundary: which kinds of dependency it cannot see, and how each gap is closed or accepted.
- How to change the architecture: decision first, then `architecture.json`, then code.

## Validation

`python3 .orchestrate/scaffold.py check` validates the declaration itself: unknown modules, missing directories, overlapping paths, unclassified files, dependency cycles, rules that contradict `may_depend_on`, stale exceptions, invariants without a fixture, malformed risk surfaces and suppression patterns, and citations of decisions that are not accepted.
It does not read imports.
That is the boundary checker's job.
