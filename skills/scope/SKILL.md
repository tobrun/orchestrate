---
name: scope
description: >-
  Plan a piece of engineering work before any code changes, the way a plan mode does:
  explore the project read-only, then write a plan as a Markdown file under .claude/plans/ with the context,
  every decision pre-selected with a default, small pull-request slices with acceptance criteria, and what is out of scope,
  and revise it with the developer until they approve.
  Use when the user asks to plan, scope, design, or think through a change before building it,
  asks what it would take to do something, or when the orchestrate skill needs a plan for new work.
license: MIT
compatibility: "Requires Python 3.9 or newer and git. Uses the decision ledger when the scaffold skill set up the project."
metadata:
  author: "Tobrun Van Nuland"
  version: "0.8.0"
---

# Scope

Turn a request into an approved plan.
The result is one Markdown file, `.claude/plans/<slug>.md`, that a developer has approved and that another agent could implement without this conversation.

Scoping is read-only: do not change a project file, install anything, commit, or push. Write only the plan and its sidecars under `.claude/plans/`, which git ignores; the tool refuses to approve a plan when a project file changed.
Implementation starts after approval, and it is the orchestrate skill's job.

## Inputs

- What the developer wants, in their words. If it is too vague to explore, ask one question about the outcome. Answer everything else by exploring or by a default in the plan.
- The project root. Default: the current repository root.

## Language

Write everything a person reads in Simplified Technical English (ASD-STE100): short active sentences (at most 20 words, 25 for a description), one idea in each, simple tenses, no idioms, and one word for one thing.
Keep technical names, commands, code, and quoted output exactly as they are.

## Procedure

`TOOL` is `python3 SKILL_ROOT/scripts/scope.py`, and `SKILL_ROOT` is the directory of this SKILL.md.

### 1. Open the plan

```bash
TOOL list                      # is there already a plan for this?
TOOL start "<short title>"     # creates .claude/plans/<slug>.md from assets/plan.md
```

Continue an existing plan instead of starting a second one for the same work.

### 2. Explore

Read references/exploration.md.
Write what constrains the work and how the affected code behaves today into the plan's Context as facts, each with file and line or a decision id. Context proposes nothing.

### 3. Write the plan

Read references/plan-format.md, and fill in the rest of the file.
Run `TOOL check` until it passes, or until only the challenge is missing.

### 4. Have the criteria challenged

Do this when `TOOL check` asks for it; only a small plan without decisions needs none:

```bash
TOOL challenge     # writes the slices alone to .claude/plans/<slug>.slices.md and prints the hash and the result path
```

Start one fresh subagent with the brief in references/plan-format.md and that file as its only input: no goal, no context, no reasoning.
For each finding, rewrite the criterion and run the challenge again, or keep it and write why in the finding's `response`.
Without subagents, do the challenge yourself from that file alone and record `"independence": "same-context"`.

### 5. Present it once

Do not interview the developer one question at a time. In one message give:

1. The goal, in a sentence.
2. The two or three decisions that most deserve attention, and why: expensive to reverse, bound for the ledger, or low confidence.
3. The slices with sizes, naming any that is one-way.
4. Any disputed criterion that you kept, with the reason.
5. The path to the file.

Then stop and wait; if orchestrate invoked you with its decider on, return to it instead.

### 6. Revise

When the developer changes a decision, follow "When the developer changes a decision" in references/plan-format.md.
If they ask for more exploration, update Context before you touch decisions.

### 7. Record approval

Only when the developer has said that they approve, or with `--answer Q<n>` when the orchestrate skill's decider approved the plan in that question:

```bash
TOOL approve
```

Never run it on your own judgment. Silence, a question, or "looks interesting" is not approval.

Then stop. If the orchestrate skill invoked you, return to it with the plan's path; otherwise say that the plan is approved and that the orchestrate skill implements it.
Do not begin implementing yourself.

## Verification

Scoping is complete when `TOOL check` exits 0, `TOOL status` reports the plan as approved, and you have read the cited lines yourself for every claim that a decision rests on.

## Failure and recovery

The plan is a file: after a lost session, `TOOL status` says where it stands.

- `check` reports changed project files: undo them if you caused them. If the developer did, confirm with them and run `TOOL rebaseline`.
- Exploration cannot establish something a decision needs: write it under Unknowns, and mark the decision `needs-input` or state the assumption in its reasoning.
- An approved plan must change after implementation started: change the decision and run `TOOL invalidate`. The plan is a draft again and needs approval before any further slice.
- The developer rejects the whole plan: ask what outcome it misses, and work down from the goal.

## Delivery

Return the path and whether the plan is approved; the decisions by id and title, and which the developer chose; the slices in order with sizes, and which are one-way; and the open unknowns and what is out of scope.
