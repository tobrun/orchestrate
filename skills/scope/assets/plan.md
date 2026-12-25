# Plan: {{ title }}

- Status: draft
- Created: {{ created }}
- Approved: no

## Goal

{{ The outcome, in one or two sentences, and how the developer will see that it worked. }}

Look at first: {{ the two or three decisions below that most deserve the developer's attention, and why }}

## Context

Request: {{ what the developer asked for, in their words }}

Constraints: {{ ledger decisions that apply, by id, with what each rules in or out; deferred topics and backlog entries this touches; or "none recorded" }}

Today: {{ how the affected code works now, each claim with file and line; what the tests cover }}

Unknowns: {{ what could not be established and what would establish it, or "none" }}

## Decisions

Accept the plan as a whole, or change any decision; only the ones that rest on it are decided again.

### P1: {{ the choice to be made, as a short statement }}

- Status: proposed
- Depends on: none
- Decided by: agent
- Ledger: {{ yes or no }}

**Recommendation:** {{ what will be done }}

**Why:** {{ the reason, tied to Context or a ledger id }}

<details><summary>Alternatives considered</summary>

- {{ option }}: {{ why it lost, and the condition under which it would win }}

</details>

## Slices

### S1: {{ what this pull request delivers }}

- Status: planned
- Depends on: none
- Decisions: {{ P1, or none }}
- Size: ~{{ total }} ({{ each file in Files except tests, with its estimated changed lines, also the driver and documents }})
- Reversibility: {{ two-way or one-way }}

Files: {{ the paths this slice will create or change, comma-separated }}

Acceptance:

- {{ an observation of the finished slice by a user or caller, with concrete values; three to five, none about the tests }}

Evidence: {{ the screen, command, or example the pull request will show }}

Undo: {{ how it is rolled back after merge; for one-way, what cannot be undone and why that is acceptable }}

## Out of scope

{{ What this work deliberately does not do, and anything noticed along the way that matters but can wait. }}
