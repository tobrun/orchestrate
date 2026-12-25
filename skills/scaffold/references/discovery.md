# Discovery

Create no stack, module map, or source file until the exit criteria hold.

## Ground rules

1. Evidence before questions. Never ask what the repository, its history, its CI, or its documents can answer. Present what you found and ask the user to confirm it.
2. One area for each round, at most four questions, each with your recommendation, the reason, and what the answer changes. Offer options where the choice is bounded; use the harness's question tool when it has one.
3. Ask about behavior, not preferences: "What happens when the renderer is slower than the input events?", not "do you want it to be fast?"
4. After each round, say in two or three sentences what you now believe and what it implies.
5. Pursue a surprising answer. When one conflicts with an earlier answer, the evidence, or sound practice, say so and ask which holds.
6. Record each settled answer in the ledger before the next round.

## The rounds

0. **Read before asking.** Greenfield: any README, notes, issues, design, or prototype. Brownfield: stack, commands, CI, release process; the import graph as it is, with cycles; decision records; where tests exist, and which checks are flaky or disabled; what changes most and what was reverted. Open with what you found and what it leaves unanswered.
1. **Product.** What it is, who uses it, the few journeys that must work, what is out of scope, and how the user will know that the first release succeeded.
2. **Domain and data.** The concepts and the rules that always hold. Who owns each piece of data, how long it lives, what happens when its shape changes. The edges: empty, huge, duplicated, out of order, concurrent, partially failed.
3. **Interfaces and trust.** Each external system, and what happens when it is slow, wrong, or unavailable. The public interface and its compatibility promise. Where untrusted input enters, and who may do what.
4. **Architecture.** Propose the stack, the modules, and their dependencies, with at least one serious alternative and when it would be better. For each forbidden pair: how they communicate instead, and what that route guarantees about ordering, delivery, backpressure, and errors. State, concurrency, failure and recovery, configuration. Which module owns each hazardous capability: network, filesystem, process execution, secrets, time.
5. **Quality and delivery.** Performance and scale as numbers, or a statement that there are none. Security, privacy, accessibility, localization, observability. Platforms, build, distribution, release, rollback, dependency policy.
6. **People and authority.** Who owns the project and approves foundation changes. What agents may do without asking. Deadlines, budget, compliance.
7. **Legacy**, brownfield only. Which violations are debt and which are intended. What current users and integrations must keep.

## Blind-spot pass

Run this when you believe that you understand the project.

1. Premortem: "It is a year from now and this foundation had to be torn up. What happened?" Give at least five causes, then ask the user for theirs.
2. Walk each critical journey through the modules. At each boundary: what if the other side is slow, absent, returns garbage, or is called twice?
3. Attack each forbidden edge: find the most tempting reason to cross it, and confirm that the sanctioned route serves that need.
4. Scale each number by ten, up and down. What breaks first?
5. List the assumptions, each with what fails if it is false.
6. Find an owner for each cross-cutting concern, shared type, and piece of shared state.
7. Mark the decisions that are expensive to undo, and confirm that the user decided those.
8. Ask: "What have I not asked that I should have?" and "What are you worried about that we have not covered?"

Each finding becomes a ledger entry, a verification technique, a deferred topic with an owner, or a row in the risk table.

## The record

`docs/discovery.md` has one row for each topic in its coverage table:

| Status | Evidence column holds |
|---|---|
| `decided` | The ids of the ledger entries that really settle all of it. Read each one; an unrelated decision is a false record |
| `deferred` | The owner and the trigger that forces the decision; name a settled part and its decision too |
| `not-applicable` | The reason |

Do not defer a question that the stack, the module map, or a boundary depends on.

## When the user delegates or is unavailable

Still work through every round and the blind-spot pass. Answer each question yourself with reasons, and record it with `Decided by: agent`.
When nobody can answer a question the foundation depends on, do not guess: deliver `docs/discovery.md` with the open questions, and leave the project unmarked.

## Exit criteria

- Every topic has a disposition, and nothing the foundation depends on is deferred.
- Each finding of the blind-spot pass has landed somewhere, and no two answers contradict each other.
- You have read the whole picture back in one message: product, modules, boundaries with their routes, verification baseline, assumptions, open questions.
- The user confirmed it, or explicitly delegated that.
