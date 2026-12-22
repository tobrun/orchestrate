# Important versus urgent

Work constantly uncovers things that matter: a design flaw next to the code being changed, a slow path, a missing test, a better structure.
Chasing them derails the goal.
Ignoring them loses them.
The orchestrator does neither: it writes them down where they will be found, and returns to the goal.

## Sorting a finding

Ask one question: do the current slice's acceptance criteria fail without this?

| Answer | It is | Do |
|---|---|---|
| Yes | Urgent | Handle it in this slice. If it changes a decision, have the scope skill revise the plan |
| No, and it matters | Important | Log it |
| No, and it does not matter | Noise | Drop it |

"It would be cleaner" and "while we are here" are never urgent.
A defect in existing behavior that the slice does not touch is important, not urgent, unless it makes the slice's evidence wrong.

Urgency belongs to the current goal, not to the finding's severity.
A serious security flaw in an unrelated module is important and not urgent for this slice: log it with high importance and tell the developer now, in one line, so they can reprioritize.

## Logging

```bash
python3 SKILL_ROOT/scripts/orchestrate.py log --kind <kind> --importance <high|medium|low> \
  --title "<what is wrong or possible>" --where <path:line> --slice S<n> \
  --note "<what was seen, why it matters, why it can wait, and what a fix might involve>"
```

Kinds: `design-flaw`, `optimization`, `tech-debt`, `test-gap`, `question`, `follow-up`, `learning`, `friction`, `correction`.

Two kinds are about the harness, not the product.
`friction` is what a subagent or reviewer said slowed it down or was wrong in its instructions: a stale command, a slow test, a missing tool, a brief that contradicted the code.
`correction` is something the developer had to correct, in their words.
Log both every time, even when the fix was immediate; the retro skill reads them to find what keeps recurring, and one occurrence means nothing until there is a second.

Write the note for someone with no memory of this session.
"The retry in fetchTiles has no upper bound; a dead tile server blocks the render queue. Not needed for zoom clamping. Fix: cap attempts and surface the error on the bus." is an entry someone can pick up.
"Look at retries" is not.

`log` writes to one project-wide inbox in ignored state, `.orchestrate/work/inbox.json`, so it is safe at any moment, including while verification or publication has the code pinned, and whether or not a plan is open.

`orchestrate.py backlog-sync` moves logged findings into `docs/backlog.md` as numbered entries.
Run it before a slice is verified, so the entries travel in that slice's pull request where reviewers see what was deferred.
Do not run it after verification: it changes a tracked file, and the verdict would describe other code.
Findings logged after a slice is verified, including after the last one, stay in the inbox and travel with the next slice in this project, whatever work it belongs to.
Name them in your report so the developer knows they exist; never open a pull request only to carry them.
The backlog does not count toward a slice's size.

Sources to log from: your own observations, the "outside this slice" lists and friction answers that subagents return, advisory findings and reviewer friction in the verify report, and review comments that are out of a slice's scope.

## The backlog file

```markdown
## B-0007: Retry in fetchTiles has no upper bound

- Status: open
- Date: 2026-12-11
- Kind: design-flaw
- Importance: high
- Found in: zoom-commands S2
- Where: src/render/tiles.ts:88

A dead tile server blocks the render queue. Not needed for zoom clamping.
Fix: cap attempts and surface the error on the bus.
```

The backlog is input to future work.
The scope skill reads the entries about the area being changed when it explores; one that the new work resolves is closed by setting `Status: done` and naming the pull request.
If the project tracks work in an issue tracker, the backlog file is still the place the agent writes; mirroring entries into the tracker is the project's choice.

## Recording approved decisions

The plan marks each decision that belongs in the project's ledger with `Ledger: yes`.
Before the first slice starts, on its branch, append each one to `docs/decisions.md` in the ledger's format: `python3 .orchestrate/scaffold.py next-id` gives the id, `Decided by` is `human` when the developer chose it and `agent` when they accepted your default, and `Depends on` names the ledger ids it rests on.
Then replace `yes` in the plan with the id alone, for example `- Ledger: D-0012`.
When one of them supersedes an older decision, run `python3 .orchestrate/scaffold.py archive` after the cascade, so nobody reads closed text again.
Run `python3 .orchestrate/scaffold.py check --ledger-only` afterward.
The entries ship in the first slice's pull request.

## Turning corrections into checks

When the developer has to correct the same thing twice, the correction is not feedback on this task; it is a missing guard.
A third correction should be impossible, not merely discouraged.

1. Log it: `orchestrate.py log --kind correction`, each time, in the developer's words.
2. State the rule back to the developer in one sentence and confirm it.
3. Ask first whether a machine can hold it. In this order:
   - An interface or type change that removes the wrong option, so the mistake cannot be written.
   - A boundary rule or an invariant in `architecture.json`, enforced by the project's checker.
   - A rule in the project's linter, with a message that names the root-cause fix.
   - A suppression pattern in `architecture.json`, so the verify skill flags the escape hatch.
4. If one of those can hold it, that is the change. Have the scope skill plan it as a slice, with a ledger decision when it is a rule about the product or its architecture.
   The plan must say what happens to the code that already breaks the rule: fixed in the same work, or listed as exact, owned exceptions.
   Existing occurrences left alone teach the next agent the old pattern, because agents copy what the code already does.
5. Only when no check is possible, write prose, and say in the entry why no check could do it:
   - How to work in this project, communicate, format, or review: `AGENTS.md`, in a "Working agreements" section outside the scaffold block.
   - A judgment about the product that no tool can see: a ledger decision, through the scope skill's plan.
6. Write the rule with its reason and a concrete example of right and wrong. A rule without a reason is applied too broadly or not at all.
7. Apply it to the work already done in this session.

Until the check exists, the rule is only as strong as someone's memory of it: tell the developer it is not enforced yet.

Keep instructions short and specific.
When a rule turns out to be wrong or outdated, remove it; a stale instruction costs more than a missing one.
