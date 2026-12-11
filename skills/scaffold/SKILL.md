---
name: scaffold
description: >-
  Set up a software project under the orchestrate conventions, starting with an in-depth discovery interview
  that surfaces blind spots and edge cases, then producing a decision ledger at docs/decisions.md,
  a module architecture contract enforced by a custom static boundary checker,
  a verification plan, an AGENTS.md that teaches those rules, and a marker that other skills check.
  Use when the user asks to scaffold, bootstrap, or initialize a new (greenfield) project,
  to adopt these conventions in an existing (brownfield) project,
  or when another skill reports that the project has not been scaffolded.
license: MIT
compatibility: "Requires Python 3.9 or newer and git on the machine and in the project's CI. The boundary checker is built in the project's own toolchain."
metadata:
  author: "Tobrun Van Nuland"
  version: "0.1.0"
---

# Scaffold

Turn a repository into one where decisions are recorded, module boundaries are executable, and verification is explicit.
Scaffold runs once per project, so it is thorough by design: most of the session is an interview, and files come after.
The result is a set of committed files plus a passing gate.
This skill changes files only inside the project root.
It does not commit, push, deploy, or create remote resources unless the user asks.

A project counts as scaffolded only when `python3 .orchestrate/scaffold.py status` exits 0.
That command is the contract other skills rely on.
Read references/scaffold-marker.md for the marker format.

## Inputs

- The project root. Default: the current repository root.
- The mode: greenfield or brownfield. Detect it in step 1 and confirm it when the evidence is mixed.
- For greenfield: what the product is, who uses it, where it runs, and any stack constraints the user already holds.

Never infer the tech stack, the module map, or the allowed dependencies between modules without recording them as decisions.
Ask the user to decide those three, with your recommendation first.
If the user delegates a choice, examine it just as thoroughly, then record it with `Decided by: agent` so a human can find and review it later.
The purpose of the product, its users, and its trust boundaries are never decided by the agent alone.

## Procedure

Resolve bundled resources from this skill's root, located from the path to this SKILL.md.
Below, `SKILL_ROOT` stands for that path.

### 1. Establish the starting state

Run `python3 SKILL_ROOT/scripts/scaffold.py status --root .`.
If it exits 0 the project is already scaffolded: report that and stop, unless the user asked to revise the scaffold.
If the marker is missing but some artifacts exist, a previous run was interrupted: treat every existing artifact as unverified, keep it, and continue from the first step whose check fails.

Decide the mode.
Greenfield means no product source code exists yet.
Brownfield means source code, a build, or a history of commits already exists.
In brownfield mode the existing stack and layout are inherited, not redesigned.

Run `python3 SKILL_ROOT/scripts/scaffold.py install --root .`.
This copies the tool to `.orchestrate/scaffold.py` so the project and its CI can run the checks without this skill installed.
Use the project copy from here on.

### 2. Start the decision ledger

Read references/decision-ledger.md.
Create `docs/decisions.md` from assets/decisions.md if it does not exist.
If the project already keeps decision records elsewhere, import each one as an entry and leave the originals in place.
Every decision made in the following steps is appended to the ledger before the work that depends on it.
Run `python3 .orchestrate/scaffold.py check --ledger-only` after each batch of entries.

### 3. Run discovery

Read references/discovery.md and follow it in full.
This is the longest step and the one that decides the quality of everything after it.

1. Read before asking. In brownfield mode, inventory the repository without editing: stack, commands, CI, layout, the import graph as it actually is, and existing documents.
2. Interview the user in rounds, one area at a time: product, domain and data, interfaces and trust, architecture, quality and delivery, people and authority, legacy. Each question carries your recommendation and what the answer changes.
3. Play each round back, and return to earlier rounds when a later answer unsettles them.
4. Run the blind-spot pass: premortem, journey walk across every boundary, an attack on each forbidden edge, scale by ten, assumptions, missing owners, reversibility, and the closing questions.
5. Record every settled answer in the ledger as you go, and write `docs/discovery.md` from assets/discovery.md with a disposition for every topic.
6. Read the whole picture back in one message and get the user's confirmation.

Do not start step 4 until the exit criteria in references/discovery.md hold.
If a question the foundation depends on cannot be answered, stop here, deliver the open questions, and leave the project unmarked.

### 4. Fix the foundation

Everything here was settled in discovery; this step writes it down and builds it.

Greenfield:

1. Record the tech stack: language, runtime, build tool, test runner, formatter and linter, and deployment target. Prefer a small stack. Record one decision per choice that could later change independently.
2. Record the modules: for each one a single responsibility, a directory, and a public entry point.
3. Record the allowed dependencies between modules, and name each forbidden edge that matters together with the sanctioned route. Example: `render` and `ui` never import each other; both talk through the asynchronous `bus`.
4. Create the directory layout and the smallest program that builds and runs.

Brownfield:

1. Record the existing stack and the module map derived from the existing layout as decisions with `Decided by: inherited`.
2. Sort each existing cross-module dependency as the user classified it in discovery. Intended edges go into the contract. Debt becomes an exact, owned exception. Never widen the contract to make an accident legal.
3. Move no source file unless the user asked for a restructuring.

### 5. Write the architecture contract

Read references/architecture-contract.md.
Write `architecture.json` at the project root and `docs/architecture.md` beside the ledger.
The JSON file is the only list of allowed dependencies.
The Markdown file explains why the modules exist and links each boundary to its decision.

### 6. Build the boundary checker

Read references/boundary-enforcement.md.
Build a static analysis tool inside the project, in the project's own toolchain, that reads `architecture.json` and fails on any import the contract does not allow.
Write its invalid and near-miss fixtures first.
Add a self-test that plants a forbidden import through the normal command and asserts the gate fails with the right rule id.
A checker that has never rejected anything is not yet a gate.

### 7. Plan and wire verification

Read references/verification-catalog.md.
Let the risks and edge cases found in discovery drive the choices: each one should be caught by a named technique or be an explicit open item.
Write `docs/verification.md` from assets/verification.md with a disposition for every technique in the catalog.
Wire every adopted technique into one verify command, for example `make verify`.
Exclude `.orchestrate/` and `.claude/` from every linter, formatter, and test runner the command invokes; the skills keep working state there, and it is not the project's code.
That command must include the boundary checker, its self-test, and `python3 .orchestrate/scaffold.py check`.
Run the boundary checker before the linter and the type checker: when an import is forbidden, its message names the rule, the sanctioned route, and the decision, and a formatting or type error reported first would hide that.
Add the same command to CI.

### 8. Write AGENTS.md

Read references/agents-file.md.
Insert or replace the scaffold block from assets/agents-block.md in `AGENTS.md`, filled in with this project's real modules and commands.
Preserve everything outside the block.

### 9. Mark the project as scaffolded

```bash
python3 .orchestrate/scaffold.py mark --mode <greenfield|brownfield> \
  --verify "<verify command>" \
  --boundaries "<boundary checker command>" \
  --boundaries-self-test "<self-test command>"
```

The tool validates every artifact, runs the three commands, and writes `.orchestrate/scaffold.json` only if all of them pass.
Never write the marker by hand.

## Verification

Completion is established by evidence from the tool, not by the files existing:

1. `python3 .orchestrate/scaffold.py status` exits 0.
2. The self-test output shows a planted violation rejected with its rule id.
3. The verify command exits 0 on the unmodified tree.

Report any check you could not run and why.
A check that could not run is not a pass.

## Failure and recovery

Every step is safe to repeat.
The ledger is append-only, the AGENTS.md block is replaced in place, and `mark` removes a stale marker before it runs the gates.
If a gate fails, fix the cause; do not weaken the contract, delete a fixture, or add an exception to get to green.
If the user's request conflicts with an accepted decision, stop and follow the conflict procedure in references/decision-ledger.md.
If you cannot finish, leave the marker absent and say which step failed.

## Delivery

Report:

- The mode, and the decisions recorded, by id and title, with who decided each. List agent-decided ones first, for review.
- The assumptions, deferred topics, and open questions from `docs/discovery.md`, each with its owner.
- The module map and the forbidden edges the checker enforces.
- The verify command and the techniques adopted, planned, and not applicable.
- What the boundary checker cannot observe.
- Anything left unverified.

## Resources

- references/decision-ledger.md: ledger format, relationships, the cascade procedure, and conflict handling.
- references/discovery.md: the interview rounds, the blind-spot pass, and the exit criteria.
- references/architecture-contract.md: the `architecture.json` schema and how to write the module map.
- references/boundary-enforcement.md: requirements for the custom static boundary checker and its tests.
- references/verification-catalog.md: every verification technique and how to choose a disposition.
- references/agents-file.md: what the AGENTS.md block must contain.
- references/scaffold-marker.md: how any skill detects that scaffold has run.
- assets/decisions.md: ledger template.
- assets/discovery.md: discovery record template.
- assets/verification.md: verification plan template.
- assets/agents-block.md: AGENTS.md block template.
- scripts/scaffold.py: deterministic checks, impact analysis, and the marker.
