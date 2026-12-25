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
compatibility: "Requires Python 3.9 or newer and git on the machine and in the project's CI."
metadata:
  author: "Tobrun Van Nuland"
  version: "0.7.0"
---

# Scaffold

Turn a repository into one where decisions are recorded, module boundaries are executable, and verification is explicit.
Most of the session is an interview; files come after.
Scaffold builds the structure of the product, not the product: every feature is built later, one slice at a time, through a plan.
It changes files only inside the project root, and writes no harness memory or notes elsewhere.
It does not commit, push, deploy, or create remote resources unless the user asks.

A project counts as scaffolded only when `python3 .orchestrate/scaffold.py status` exits 0; other skills rely on that.

## Inputs

- The project root. Default: the current repository root.
- The mode, greenfield or brownfield. Detect it in step 1, and confirm it when the evidence is mixed.
- For greenfield: what the product is, who uses it, where it runs, and the stack constraints the user already holds.

The user decides the tech stack, the module map, and the allowed dependencies between modules, with your recommendation first.
The product's purpose, its users, and its trust boundaries are never decided by the agent alone.

## What scaffold builds

It writes the directory layout; the build, test, lint, and CI configuration; one public entry file for each module, with its purpose in a comment and only what the language needs; the smallest program that builds and starts, and does nothing else; the boundary and invariants checks with their fixtures and self-test; and the product driver with only its `smoke` journey.

It does not write domain logic, domain types, message or API catalogs, signatures or stubs that a feature will need, tests of product behavior, demo code, or a journey for a feature that is not built.

In brownfield mode the existing code is the product: write the same tooling around it.
If you write code that a user of the product can observe, stop: that work belongs in a plan.

## Language

Write everything a person reads in Simplified Technical English (ASD-STE100): short active sentences (at most 20 words, 25 for a description), one idea in each, simple tenses, no idioms, and one word for one thing.
Keep technical names, commands, code, and quoted output exactly as they are.

## Procedure

`SKILL_ROOT` is the directory of this SKILL.md.

### 1. Establish the starting state

Run `python3 SKILL_ROOT/scripts/scaffold.py status --root .`.
If it exits 0, report that the project is scaffolded and stop, unless the user asked to revise the scaffold.
Artifacts without a marker come from an interrupted run: keep them, and continue from the first step whose check fails.

Greenfield means that no product source code or build exists yet; otherwise the mode is brownfield, and the stack and the layout are inherited.

Run `python3 SKILL_ROOT/scripts/scaffold.py install --root .`, and use the project's copy, `.orchestrate/scaffold.py`, from here on.

### 2. Start the decision ledger

Read references/decision-ledger.md, and create `docs/decisions.md` from assets/decisions.md.
Import decision records the project keeps elsewhere as entries, and leave the originals in place.
Append every decision of the following steps before the work that depends on it.
Run `python3 .orchestrate/scaffold.py check --ledger-only` after each batch.

### 3. Run discovery

Read references/discovery.md and follow it in full: the rounds, the blind-spot pass, `docs/discovery.md` from assets/discovery.md, and the user's confirmation of the whole picture.
Do not start step 4 until its exit criteria hold.

### 4. Fix the foundation

Greenfield:

1. Record the tech stack: language, runtime, build tool, test runner, formatter and linter, deployment target. Prefer a small stack, and record independent choices separately.
2. Record the modules, each with one responsibility, a directory, and a public entry.
3. Record the allowed dependencies, and each forbidden edge that matters with its sanctioned route.
4. Create the layout, the entry files, and the smallest program, without behavior.

Brownfield:

1. Record the existing stack and module map with `Decided by: inherited`, also when the user confirms them.
2. Put each existing cross-module dependency that the user calls intended into the contract. Debt becomes an exact, owned exception. Never widen the contract to make an accident legal.
3. Change no existing source file, also not with a new formatter: run it in check mode, and exclude the files it would rewrite.

### 5. Write the architecture contract

Read references/architecture-contract.md.
Write `architecture.json`, the only list of allowed dependencies, and `docs/architecture.md`, which explains it.
Fill its lists `risk`, `invariants`, and `suppressions` from what discovery settled.

### 6. Build the boundary checker

Read references/boundary-enforcement.md.
Build a static analysis tool in the project that fails on any import `architecture.json` does not allow.
Write its fixtures first, and a self-test that plants a forbidden import. Give each entry under `invariants` the same.

### 7. Plan and wire verification

Read references/verification-catalog.md.
Write `docs/verification.md` from assets/verification.md. Each risk that discovery found is caught by a named technique or is an open item.
Wire every adopted technique into one verify command, for example `make verify`, and into CI. It includes the boundary checker, its self-test, the invariants check, the driver's `smoke` and every built journey, and `python3 .orchestrate/scaffold.py check`.
Run the boundary checker before the linter and the type checker.
Exclude `.orchestrate/` and `.claude/` from every linter, formatter, and test runner.
With a product driver, also wire a quick command without the journeys.

### 8. Build the product driver and the feature map

Read references/product-driver.md.
Write `docs/features.md` from assets/features.md, with the features from discovery's critical journeys. In greenfield every feature is `planned`; in brownfield a feature the product already has is `built`.
Build the driver, with `smoke` and a journey for each `built` feature only. Run each once and look at what it captured.
If no command can drive the product, pass `--no-driver` in step 10 with the reason; a library or a command-line tool does not qualify.

### 9. Write AGENTS.md

Read references/agents-file.md.
Insert or replace the block from assets/agents-block.md in `AGENTS.md`, with the real verify command. Keep everything outside the block.

### 10. Mark the project as scaffolded

```bash
python3 .orchestrate/scaffold.py mark --mode <greenfield|brownfield> \
  --verify "<verify command>" \
  --boundaries "<boundary checker command>" \
  --boundaries-self-test "<self-test command>" \
  --driver "<product driver command>"          # or --no-driver "<reason>"
```

Add `--invariants "<command>"` when the contract has invariants, `--verify-quick "<command>"` for the quick command, `--driver-parallel <N>` when the driver isolates each run, and `--verify-budget <seconds>` when 300 seconds is not the right limit.

It validates every artifact, runs the commands, and writes the marker `.orchestrate/scaffold.json` only when all of them pass. Commit the marker and the tool. Never write the marker by hand. To adopt a newer version of this skill in a project, run it again.

## Verification

1. `python3 .orchestrate/scaffold.py status` exits 0.
2. The self-test output shows a planted violation rejected with its rule id.
3. The verify command exits 0 on the unmodified tree.
4. In greenfield mode, each file under the source roots is a module entry or the smallest program, without product behavior. List them in the report.

Report a check that could not run; it is not a pass.

## Failure and recovery

Every step is safe to repeat. If a gate fails, fix the cause. Do not weaken the contract, delete a fixture, or add an exception to get to green.
If you cannot finish, leave the marker absent and say which step failed.

## Delivery

Report:

- The mode.
- The decisions you made for the user, by id and title, first, so that they can review them. Then the user's decisions and the inherited ones.
- The assumptions, deferred topics, and open questions, each with its owner.
- The module map, the forbidden edges, the invariants, the risk surfaces, and what the checker cannot observe.
- The verify command, the journeys, and the techniques adopted and planned.
- The planned features, as the next work for the orchestrate skill, and anything left unverified.
