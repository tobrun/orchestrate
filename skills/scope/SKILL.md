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
compatibility: "Requires Python 3.9 or newer and git. Uses the decision ledger when the project was set up by the scaffold skill. Works best in a harness that can run subagents."
metadata:
  author: "Tobrun Van Nuland"
  version: "0.6.0"
---

# Scope

Turn a request into an approved plan.
The result is one Markdown file, `.claude/plans/<slug>.md` at the project root, that a developer has approved and that another agent could implement without this conversation.

Scoping is read-only.
You read, search, and run commands that change nothing.
You do not edit, create, or delete any project file, install anything, commit, or push; the only files you write are the plan and its sidecar under `.claude/plans/`, which git ignores.
The tool proves it: the plan cannot be approved if a project file differs from when scoping began.
Implementation starts only after approval, and it is the orchestrate skill's job, not yours.

## Inputs

- What the developer wants, in their words.
- The project root. Default: the current repository root.

If the request is too vague to explore, ask one clarifying question about the outcome before starting.
Everything else is answered by exploring or by a default in the plan.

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
Below, `TOOL` stands for `python3 SKILL_ROOT/scripts/scope.py`.

### 1. Open the plan

```bash
TOOL list                      # is there already a plan for this?
TOOL start "<short title>"     # creates .claude/plans/<slug>.md from the template
```

Continue an existing plan instead of starting a second one for the same work.

### 2. Explore

Read references/exploration.md.
Find out what constrains the work and how the affected code behaves today, with subagents in parallel when the harness has them.
Send every experiment, such as a build or a probe in a disposable copy, to a subagent, and keep only its conclusion.
Write the findings into the plan's Context section as facts with file and line, and decision ids where the project has a ledger.
Context proposes nothing.

### 3. Write the plan

Read references/plan-format.md.
Fill in the rest of the file:

- Goal: the outcome and how the developer will see it worked.
- Decisions: every choice the work requires, ordered top-down so each depends only on those above it, each with your recommendation already selected and the rejected options folded into a collapsed block.
- Slices: pull requests of at most 400 changed lines outside tests, each with the files it touches, three to five acceptance criteria as observations of the product with concrete values, the evidence its pull request will show, whether it can be undone, and how. Two slices depend on each other only when the later one cannot be built and tested without the earlier one, so that the rest can run in parallel.
- Out of scope: what this deliberately does not do.

Run `TOOL check` until only the challenge is missing, or until it passes for a plan that needs none.

### 4. Have the criteria challenged

A weak acceptance criterion is cheapest to find now and most expensive after two failed repairs.
The smallest plan needs no challenge: one two-way slice of 80 estimated lines or fewer, with no decisions.
The developer reads all of such a plan when approving it, and `TOOL check` passes without a challenge result; go to step 5.
For every other plan:

```bash
TOOL challenge     # writes the slices alone to .claude/plans/<slug>.slices.md and prints the hash and the result path
```

Start one fresh subagent with the brief in references/plan-format.md and that file as its only input: not the goal, not the context, not your reasoning.
It reports each criterion that is not observable, has no concrete value, or could pass with the feature broken, and writes `.claude/plans/<slug>.challenge.json`.
For each finding, either rewrite the criterion and run the challenge again, or keep it and write why in the finding's `response`.
`TOOL check` and `TOOL approve` refuse a plan with a criterion that was not challenged in its current wording, or with a finding left unanswered.
A revision that only moves criteria between slices needs no new challenge.
If the harness has no subagents, do the challenge yourself from the extracted file alone and record `"independence": "same-context"`.

### 5. Present it once

Do not interview the developer one question at a time.
Give them, in the conversation: the goal in a sentence, the two or three decisions that most deserve their attention and why, the slices with sizes, any slice that is one-way, any criterion the challenge disputed that you kept and why, and the path to the file.
Then stop and wait.
Mark a decision `needs-input` only when no responsible default exists.

### 6. Revise

When the developer changes a decision, rewrite it as they decided, then:

```bash
TOOL invalidate P3     # decisions above P3 stay as they are; everything resting on P3 is marked for re-evaluation
```

Re-evaluate the invalidated decisions top-down, each against the new state above it, revise the slices that were listed, and report only what changed.
Slices whose wording changed need a new challenge; the check says so.
If the developer asks for more exploration, do it and update Context before touching decisions.

### 7. Record approval

Only when the developer has said they approve:

```bash
TOOL approve
```

It refuses while a decision needs input or is invalidated, while the plan fails its check, while the criteria challenge is missing or stale, or if a project file changed during scoping.
Never run it on your own judgment, and never treat silence, a question, or "looks interesting" as approval.

Then stop scoping.
If the orchestrate skill invoked you, return to it with the plan's path; otherwise say that the plan is approved and that the orchestrate skill implements it.
Do not begin implementing yourself, even if the next step looks obvious.

## Verification

Scoping is complete when:

1. `TOOL check` exits 0, which includes that the criteria were challenged in their current wording where the plan needs it, and that no project file changed.
2. `TOOL status` reports the plan as approved.
3. Every claim under Context cites where it comes from, and you have read the cited lines yourself for anything a decision rests on.

## Failure and recovery

The plan is a file, so nothing is lost with the session: `TOOL status` says where it stands.
If `check` reports changed project files and you caused them, undo them; if the developer changed files meanwhile, confirm with them and run `TOOL rebaseline`.
If exploration cannot establish something a decision depends on, say so under Unknowns and either mark the decision `needs-input` or state the assumption in its reasoning.
If an approved plan must change after implementation started, change the decision and run `TOOL invalidate`: the plan becomes a draft again, files changed by implementation are accepted as the new baseline, and it needs the developer's approval before any further slice.
If the developer rejects the plan as a whole, ask what outcome it misses, then revise the goal and work down from the first decision that changes.

## Delivery

Return:

- The path to the plan and whether it is approved.
- The decisions, by id and title, marking which the developer chose and which are accepted defaults.
- The slices in order, with sizes, and which are one-way.
- Open unknowns and what is out of scope.

## Resources

- references/exploration.md: what to find out before planning, and how to do it read-only.
- references/plan-format.md: the plan file's format, how to write decisions and slices, and the top-down cascade.
- assets/plan.md: the plan template.
- scripts/scope.py: plan creation, validation, the criteria challenge, the cascade, approval, and the read-only proof.
