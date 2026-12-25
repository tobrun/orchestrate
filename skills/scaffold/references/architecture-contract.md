# Architecture contract

`architecture.json` is the policy and the only list of modules and allowed dependencies. `docs/architecture.md` explains it. Keep no second list, also not in prose.

## Designing the module map

Begin with responsibilities, not layers. A module owns one responsibility, lives in its own directory, and exposes one narrow public entry.
Put an invariant in the module that owns the data it protects.
When two modules must not know each other, a third one carries their communication.
Logging, configuration, and messaging are modules too, not exemptions.

## Schema

```json
{
  "schema": "orchestrate-architecture/v1",
  "default_dependency_policy": "deny",
  "source_roots": ["src"],
  "ignore": ["src/generated/*"],
  "modules": {
    "bus": {"purpose": "Asynchronous message transport between modules.", "paths": ["src/bus"], "public_entry": "src/bus/index.ts", "may_depend_on": [], "decisions": ["D-0004"]},
    "render": {"purpose": "Draws frames from scene state.", "paths": ["src/render"], "public_entry": "src/render/index.ts", "may_depend_on": ["bus"], "decisions": ["D-0003"]},
    "ui": {"purpose": "Handles input and presents controls.", "paths": ["src/ui"], "public_entry": "src/ui/index.ts", "may_depend_on": ["bus"], "decisions": ["D-0003"]}
  },
  "rules": [{"id": "BOUNDARY-001", "from": "ui", "to": "render", "why": "Render runs off the main thread; a direct call blocks input handling.", "instead": "Publish a message through src/bus/index.ts and let render subscribe.", "decision": "D-0005"}],
  "exceptions": [],
  "invariants": [{"id": "INV-001", "forbids": "Calling setTimeout or setInterval directly.", "allowed_in": ["src/bus/scheduler.ts"], "why": "Timers created ad hoc are not cancelled on teardown and leak across tests.", "instead": "Use scheduler.after() from src/bus/index.ts, which cancels with its owner.", "decision": "D-0005", "fixture": "tools/invariants/fixtures/invalid/inv-001"}],
  "risk": [{"id": "RISK-001", "capability": "schema migration", "paths": ["db/migrations/*"], "why": "A migration runs once against production data and cannot be reverted.", "decision": "D-0005"}],
  "suppressions": ["tilekit-allow\\("]
}
```

| Key | Meaning |
|---|---|
| `source_roots` | Every file under them belongs to a module. Tests inside a module directory belong to it; say in `docs/architecture.md` how a separate test tree is treated |
| `ignore` | Patterns that belong to no module, such as generated code. Keep them narrow |
| `modules.*.public_entry` | The only file or directory other modules may import. Omit it only when the language enforces visibility |
| `modules.*.may_depend_on` | The modules it may import. No cycles |
| `modules.*.journeys` | Optional: the journeys that exercise the module. Not policy, so a change needs no decision |
| `modules.*.planned` | `true` when the directory does not exist yet |
| `rules` | A message for a forbidden edge. An edge without one is still forbidden |
| `invariants` | Forbidden code shapes other than imports. `allowed_in` empty means nowhere; `instead` is the root-cause fix; the check must reject `fixture`. Optional |
| `risk` | Paths where a small change can do large or irreversible damage. A change there always gets the full review. Optional |
| `suppressions` | Regular expressions for the project's own ways to silence a check, beside the common ones. Optional |

`*` also matches `/`, and paths are relative to the repository root.

Typical risk surfaces are migrations, authorization, payments, deletion of stored data, outbound messages, and deployment and CI definitions. Keep the list short. To remove an entry needs a decision.
Add an invariant when discovery named a hazard, a decision bans something, or a correction recurs, never for taste.

## Exceptions

For the debt of a brownfield project. Greenfield starts with none.

```json
{"file": "src/ui/legacy_preview.ts", "to": "render", "decision": "D-0009", "owner": "tobrun", "review_by": "2027-03-01"}
```

One file and one target module, never a directory. The list can only shrink; never generate it.

## docs/architecture.md

Why each module exists and what it owns; where authority and untrusted data enter; for each boundary its decision and rule id; what the checker cannot see and how each gap is closed or accepted; and the order of a change: decision, `architecture.json`, code.
