---
name: scaffold
description: >-
  Set up a software project under the orchestrate conventions, starting with an in-depth discovery interview
  that surfaces blind spots and edge cases, then producing a decision ledger at docs/decisions.md,
  a module architecture contract enforced by a custom static boundary checker, project invariants and risk surfaces,
  a product driver with a feature map, a verification plan, an AGENTS.md that points to those rules, and a marker that other skills check.
  Use when the user asks to scaffold, bootstrap, or initialize a new (greenfield) project,
  to adopt these conventions in an existing (brownfield) project,
  or when another skill reports that the project has not been scaffolded.
license: MIT
compatibility: "Requires Python 3.9 or newer and git on the machine and in the project's CI. The boundary checker is built in the project's own toolchain."
metadata:
  author: "Tobrun Van Nuland"
  version: "0.6.0"
---

# Scaffold

Turn a repository into one where decisions are recorded, module boundaries are executable, and verification is explicit.
Scaffold runs once per project, so it is thorough by design: most of the session is an interview, and files come after.
The result is a set of committed files plus a passing gate.
Scaffold builds the structure of the product, not the product: every feature is built later, one slice at a time, through a plan.
This skill changes files only inside the project root.
It writes no harness memory or notes outside the project: the committed files are the only record.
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

## What scaffold builds

Scaffold writes tooling and empty structure.
It writes no product behavior.

| Scaffold writes | Scaffold does not write |
|---|---|
| The directory layout, and the build, test, lint, and CI configuration | Domain logic, data types of the domain, message or API catalogs |
| One public entry file per module, with no behavior: the module's purpose in a comment and what the language needs to make the file a valid module | Functions, classes, or signatures that a feature will need, and stubs that throw "not implemented" |
| The smallest program that builds and starts, and does nothing else | Unit tests of product behavior |
| The boundary checker, the invariants check, their fixtures, and their self-test | A journey for a feature that is not built |
| The product driver with only its `smoke` journey | Example or demo code that uses product behavior |

A feature that discovery found goes into `docs/features.md` as `planned`.
It becomes `built` in the slice that builds it, through the orchestrate skill, with its journey and its tests.
In brownfield mode the existing code is the product: scaffold writes the same tooling around it and changes no product behavior.
If you write code that a user of the product can observe, stop: that work belongs in a plan.

## Language

Write everything a person reads in Simplified Technical English (ASD-STE100): messages, questions, plans, decisions, reports, and pull request descriptions.
Write short sentences: at most 20 words for an instruction and at most 25 words for a description.
Put one instruction or one idea in each sentence.
Use the active voice and simple verb tenses.
Use one word for one thing, and use the same word each time.
Do not use idioms, and do not put more than three nouns in a row.
Keep technical names, commands, code, and quoted output exactly as they are.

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
4. Create the directory layout, one public entry file per module, and the smallest program that builds and starts. Give them no behavior; see "What scaffold builds".

Brownfield:

1. Record the existing stack and the module map derived from the existing layout as decisions with `Decided by: inherited`.
2. Sort each existing cross-module dependency as the user classified it in discovery. Intended edges go into the contract. Debt becomes an exact, owned exception. Never widen the contract to make an accident legal.
3. Move no source file and change no product behavior. A restructuring the user asks for is a plan for the orchestrate skill, after the project is marked.

### 5. Write the architecture contract

Read references/architecture-contract.md.
Write `architecture.json` at the project root and `docs/architecture.md` beside the ledger.
The JSON file is the only list of allowed dependencies.
The Markdown file explains why the modules exist and links each boundary to its decision.

The contract also carries three lists that discovery already produced the content for:

- `risk`: the paths where a small change can do large or irreversible damage, taken from the trust boundaries, hazardous capabilities, and data lifecycle settled in discovery: migrations, authentication and authorization, payments, deletion of stored data, outbound messages. The verify skill gives any change that touches one a full review with a security reviewer, however small.
- `invariants`: forbidden code shapes other than imports, each with where it is allowed, the root-cause fix, and its decision. Step 6 builds their check.
- `suppressions`: the project's own markers for silencing a check, in addition to the common ones the verify skill already flags.

### 6. Build the boundary checker

Read references/boundary-enforcement.md.
Build a static analysis tool inside the project, in the project's own toolchain, that reads `architecture.json` and fails on any import the contract does not allow.
Write its invalid and near-miss fixtures first.
Add a self-test that plants a forbidden import through the normal command and asserts the gate fails with the right rule id.
A checker that has never rejected anything is not yet a gate.

Give every entry under `invariants` the same treatment: an invalid fixture first, a check with a message that names the root-cause fix, and a place in the self-test.
Use the project's linter when it can express the rule, and the boundary checker's own analysis when it cannot.
Before turning a new invariant on in existing code, fix what already breaks it or list each occurrence as an exact, owned exception; code that still shows the old pattern teaches it to the next agent.

### 7. Plan and wire verification

Read references/verification-catalog.md.
Let the risks and edge cases found in discovery drive the choices: each one should be caught by a named technique or be an explicit open item.
Write `docs/verification.md` from assets/verification.md with a disposition for every technique in the catalog.
Wire every adopted technique into one verify command, for example `make verify`.
In a project with a product driver, also wire a quick command: the same checks without the journeys.
Exclude `.orchestrate/` and `.claude/` from every linter, formatter, and test runner the command invokes; the skills keep working state there, and it is not the project's code.
That command must include the boundary checker, its self-test, the invariants check when the contract has invariants, the `smoke` journey and every built journey of the product driver, and `python3 .orchestrate/scaffold.py check`.
Run the boundary checker before the linter and the type checker: when an import is forbidden, its message names the rule, the sanctioned route, and the decision, and a formatting or type error reported first would hide that.
Add the same command to CI.

### 8. Build the product driver and the feature map

Read references/product-driver.md.
Write `docs/features.md` from assets/features.md: the features a user would name, from the critical journeys settled in discovery, each with one journey name.
In greenfield mode every feature is `planned`, and `mark` refuses a `built` one.
In brownfield mode a feature the product already has is `built`, and the others are `planned`.
Build the driver in the project's own toolchain: one command that runs a named journey against the built product and reports every step.
Give it the `smoke` journey, which starts the product from a clean state, confirms it is up, and stops it.
Write a journey for each `built` feature, and for no `planned` one: the slice that builds a feature adds its journey.
Run each journey once and look at what it captured before trusting it.
If the product cannot be driven from a command at all, record why and pass `--no-driver` in step 10; a library or a command-line tool does not qualify.

### 9. Write AGENTS.md

Read references/agents-file.md.
Insert or replace the scaffold block from assets/agents-block.md in `AGENTS.md`, filled in with this project's real verify command.
Preserve everything outside the block.
The block is an entry map of at most 30 nonblank lines; the check enforces the limit.

### 10. Mark the project as scaffolded

```bash
python3 .orchestrate/scaffold.py mark --mode <greenfield|brownfield> \
  --verify "<verify command>" \
  --boundaries "<boundary checker command>" \
  --boundaries-self-test "<self-test command>" \
  --driver "<product driver command>"          # or --no-driver "<reason>"; add --invariants "<command>" when the contract has invariants
```

Add `--verify-quick "<command>"` when the project has a quick command, `--driver-parallel <N>` when the driver isolates each run, and `--verify-budget <seconds>` when 300 seconds is not the right limit.

The tool validates every artifact, runs the commands, confirms the driver lists `smoke` and every built journey and no planned one, runs `smoke`, and writes `.orchestrate/scaffold.json` only if all of that passes.
The marker records a hash of the installed tool, so `status` reports a copy that was modified afterward.
Never write the marker by hand.

## Verification

Completion is established by evidence from the tool, not by the files existing:

1. `python3 .orchestrate/scaffold.py status` exits 0.
2. The self-test output shows a planted violation rejected with its rule id.
3. The verify command exits 0 on the unmodified tree.
4. In greenfield mode, each file under the source roots is a module entry file or the smallest program, and none of them has product behavior. List the files in the report.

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
- The module map and the forbidden edges the checker enforces, the invariants, and the risk surfaces.
- The features and journeys the driver runs, or the reason there is no driver.
- The planned features, as the next work: each one is built through the orchestrate skill.
- The verify command and the techniques adopted, planned, and not applicable.
- What the boundary checker cannot observe.
- Anything left unverified.

## Resources

- references/decision-ledger.md: ledger format, relationships, the cascade procedure, and conflict handling.
- references/discovery.md: the interview rounds, the blind-spot pass, and the exit criteria.
- references/architecture-contract.md: the `architecture.json` schema and how to write the module map.
- references/boundary-enforcement.md: requirements for the custom static boundary checker and its tests, and for invariants beyond imports.
- references/product-driver.md: the product driver's contract and the feature map.
- references/verification-catalog.md: every verification technique and how to choose a disposition.
- references/agents-file.md: what the AGENTS.md block must contain.
- references/scaffold-marker.md: how any skill detects that scaffold has run.
- assets/decisions.md: ledger template.
- assets/discovery.md: discovery record template.
- assets/verification.md: verification plan template.
- assets/agents-block.md: AGENTS.md block template.
- assets/features.md: feature map template.
- scripts/scaffold.py: deterministic checks, impact analysis, and the marker.
