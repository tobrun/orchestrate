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
  "exceptions": []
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
| `modules.<name>.planned` | `true` for a declared module whose directory does not exist yet. A missing directory is otherwise an error, so a typo cannot pass as an empty module. |
| `rules` | Forbidden edges that deserve a teaching message. Each has an id, the reason, the sanctioned route, and its decision. An edge without a rule is still forbidden. |
| `exceptions` | Exact, owned, temporary violations. See below. |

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

`python3 .orchestrate/scaffold.py check` validates the declaration itself: unknown modules, missing directories, overlapping paths, unclassified files, dependency cycles, rules that contradict `may_depend_on`, stale exceptions, and citations of decisions that are not accepted.
It does not read imports.
That is the boundary checker's job.
