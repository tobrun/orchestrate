# Discovery

Scaffold runs once per project, and everything built afterwards inherits its choices.
Discovery is the interview that makes those choices deliberate.
Its job is to find what the user has not thought about yet, before it is expensive to change.

Discovery is a conversation, not a form.
Expect several rounds, and expect to go back to earlier answers when a later one contradicts them.
Do not create the stack, the module map, or any source file until the exit criteria at the end of this document are met.

## Ground rules

1. Evidence before questions. Never ask what the repository, its history, its CI, or its documents can answer. Read first, then present what you found and ask the user to confirm or correct it.
2. One area per round. Ask at most four questions at a time, and group them so each round has a single subject.
3. Every question carries your recommendation, the reason, and what the answer changes. A question the user cannot see the stakes of gets a careless answer.
4. Offer concrete options where the choice is bounded, and always leave room for an answer you did not list. Use the harness's structured question tool when it has one.
5. Ask about behavior, not preferences. "What happens when the renderer is slower than the input events?" finds more than "do you want it to be fast?"
6. Play the answer back. After each round, restate what you now believe in two or three sentences and name what it implies. Corrections at this point are the cheapest ones in the project.
7. Follow the surprising answer. When an answer exposes a new constraint, pursue it before returning to the plan.
8. Say when you disagree. If an answer conflicts with an earlier one, with the evidence, or with sound practice, say so and ask which one holds.
9. Record as you go. Each settled answer becomes a ledger entry or part of one before the next round, so nothing depends on the conversation surviving.

## The rounds

Work through these in order.
Return to an earlier round whenever a later answer unsettles it.

### Round 0: Read before asking

Greenfield: read whatever exists, including a README, notes, issues, a design document, or a prototype.

Brownfield: inventory without editing.

- Languages, frameworks, build and test commands, CI, release process.
- Directory layout and the import graph as it actually is, including cycles and the most depended-upon files.
- Existing decision records, architecture documents, and contributor guides.
- Where tests exist and where they do not; which checks are flaky or disabled.
- Recent history: which areas change most, which changes were reverted, what the recurring review comments are.
- Signs of intent that the code no longer follows, such as a layering that is half respected.

Open the interview with a summary of what you found and what it leaves unanswered.

### Round 1: Product

What the product is, who uses it, and the few journeys that must work.
What is out of scope, stated as explicitly as what is in.
How the user will know the first release succeeded.

### Round 2: Domain and data

The core concepts and the rules that must always hold.
Who owns each piece of data, how long it lives, and what happens when its shape changes.
Behavior at the edges: empty, huge, duplicated, out of order, concurrent, partially failed.

### Round 3: Interfaces and trust

Every system this one talks to, and what happens when each is slow, wrong, or unavailable.
The public interface and the compatibility promise attached to it.
Where untrusted input enters, and who is allowed to do what.

### Round 4: Architecture

Propose the stack, the modules, and the dependencies between them; this is where your proposal is argued over.
For every pair of modules that must not depend on each other, ask how they communicate instead and what that route guarantees: ordering, delivery, backpressure, error propagation.
State, concurrency, failure and recovery, configuration per environment.
Which module owns each hazardous capability, such as network, filesystem, process execution, secrets, or time.

Present at least one serious alternative to your own proposal, with the conditions under which it would be the better choice.

### Round 5: Quality and delivery

Performance and scale targets as numbers, or an explicit statement that there are none yet.
Security, privacy, accessibility, localization, observability.
Platforms, build, distribution, release, rollback, and the policy for adding dependencies.

### Round 6: People and authority

Who owns the project and who approves foundation changes.
What agents may do without asking, and what always needs a human.
Deadlines, budget, compliance, and other constraints that would override a technical preference.

### Round 7: Legacy

Brownfield only; mark both topics `not-applicable` for greenfield.
Which existing violations are debt and which are intended.
What current users and integrations must keep working while the conventions are adopted.

## Blind-spot pass

Run this after the rounds, when you believe you understand the project.
Its purpose is to prove that belief wrong.

1. Premortem. "It is a year from now and this foundation had to be torn up. What happened?" Produce at least five distinct causes yourself, then ask the user for the ones only they would know.
2. Walk each critical journey through the module map, step by step. At every boundary crossing ask what happens when the other side is slow, absent, returns garbage, or is called twice.
3. Attack each forbidden edge. Find the most tempting reason a future contributor will want to cross it, and confirm the sanctioned route really serves that need. A boundary with no workable alternative will be broken.
4. Scale each number by ten, in both directions: users, data, team size, request rate, module count. Note what breaks first.
5. List the assumptions. For each thing you took as true without proof, write what fails if it is false.
6. Look for the missing owner. Every cross-cutting concern, shared type, and piece of shared state needs a module that owns it.
7. Check reversibility. Mark the decisions that would be expensive to undo, and confirm those were the ones the user actually decided rather than delegated.
8. Ask the closing questions: "What have I not asked that I should have?" and "What are you worried about that we have not covered?"

Each finding ends up in one of four places: a new or amended ledger entry, a verification technique in the plan, a deferred topic with an owner, or the risk table in `docs/discovery.md`.
A finding that lands nowhere is lost.

## The record

Write `docs/discovery.md` from assets/discovery.md.
It holds the product contract, the coverage table, the assumptions, the risks and edge cases, and the open questions.

The coverage table has one row per topic:

| Status | Meaning | Evidence column holds |
|---|---|---|
| `decided` | Settled and recorded. | The ledger ids that settle it |
| `deferred` | Deliberately left open. | The owner and the trigger that forces the decision |
| `not-applicable` | Cannot apply to this project. | The reason |

`python3 .orchestrate/scaffold.py check` fails when a topic is missing, when a decided topic cites no live decision, and when a row has no evidence.
A topic is `decided` only if a ledger entry really settles all of it; citing an unrelated decision to fill the row defeats the record.
A topic with a part still open is `deferred`, with the settled part and its decision named in the evidence.
`deferred` is honest and acceptable for a question that cannot be answered yet.
It is not acceptable for a question that the stack, the module map, or a boundary depends on.

## When the user delegates or is unavailable

Delegation changes who decides, not how thoroughly the question is examined.
Still work through every round and the blind-spot pass, answer each question yourself with stated reasoning, record the result with `Decided by: agent`, and list those decisions first in the final report.

If nobody can answer and the question is one that the foundation depends on, do not guess.
Stop after discovery, deliver `docs/discovery.md` with the open questions, and leave the project unmarked.
The purpose of the product, its users, and its trust boundaries are never decided by the agent alone.

## Exit criteria

Discovery is complete when all of these hold:

- Every topic in the coverage table has a disposition, and nothing the foundation depends on is deferred.
- The blind-spot pass has been run and each finding has landed somewhere.
- No two recorded answers contradict each other.
- You have read the whole picture back to the user, in one message: product, modules, boundaries with their sanctioned routes, verification baseline, assumptions, and open questions.
- The user has confirmed that summary, or has explicitly delegated the confirmation.

Only then fix the foundation.
