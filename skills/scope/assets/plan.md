# Plan: {{ title }}

- Status: draft
- Created: {{ created }}
- Approved: no

## Goal

{{ The outcome, in one or two sentences, and how the developer will see that it worked. }}

Look at first: {{ the two or three decisions below that most deserve the developer's attention, and why }}

## Context

Request: {{ what the developer asked for, in their words }}

Constraints: {{ accepted ledger decisions that apply, by id, with what each rules in or out; deferred discovery topics and backlog entries this touches; "none recorded" for a project without a ledger }}

Today: {{ how the affected code works now, each claim with file and line; what the tests cover and what they do not }}

Unknowns: {{ what could not be established and what would establish it, or "none" }}

## Decisions

Every decision has a default already chosen.
Accept the plan as a whole, or change any decision; decisions above it stay accepted and the ones that rest on it are re-evaluated.

### P1: {{ the choice to be made, as a short statement }}

- Status: proposed
- Depends on: none
- Decided by: agent
- Ledger: {{ yes if a future contributor could reasonably choose differently and it would matter, otherwise no }}

**Recommendation:** {{ the chosen option, stated as what will be done }}

**Why:** {{ the reason, tied to a finding under Context or a ledger decision by id }}

<details><summary>Alternatives considered</summary>

- {{ option }}: {{ why it lost, and the condition under which it would win }}

</details>

## Slices

Each slice is one pull request of at most 400 changed lines, tests not counted, that can be reviewed and verified on its own.

### S1: {{ what this pull request delivers }}

- Status: planned
- Depends on: none
- Decisions: {{ P1, or none }}
- Size: ~{{ estimated changed lines outside tests }}
- Reversibility: {{ two-way, or one-way when it cannot be undone once merged and run }}

Files: {{ the paths this slice will create or change, comma-separated }}

Acceptance:

- {{ an observation a user or caller could make of the finished slice, with concrete values; three to five in a slice, none about the tests }}

Evidence: {{ what the pull request will show: the screen, command, or example that demonstrates the acceptance criteria }}

Undo: {{ how the change is rolled back after merge; for a one-way slice, what cannot be undone and why that is acceptable }}

## Out of scope

{{ What this work deliberately does not do, and anything noticed along the way that matters but can wait. }}
