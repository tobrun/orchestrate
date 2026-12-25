# Important versus urgent

Ask one question about a finding: do the current slice's acceptance criteria fail without this?

| Answer | Do |
|---|---|
| Yes | Handle it in this slice. If it changes a decision, the scope skill revises the plan |
| No, and it matters | Log it |
| Otherwise | Drop it |

"It would be cleaner" and "while we are here" are never urgent.
A serious flaw in an unrelated module is still not urgent for this slice: log it with high importance, and tell the developer now, in one line.

## Logging

```bash
orchestrate.py log --kind <kind> --importance <high|medium|low> \
  --title "<what is wrong or possible>" --where <path:line> --slice S<n> \
  --note "<what was seen, why it matters, why it can wait, and what a fix might involve>"
```

Kinds: `design-flaw`, `optimization`, `tech-debt`, `test-gap`, `question`, `follow-up`, `learning`, `friction`, `correction`.
Log each `friction` (what slowed a subagent or reviewer down or was wrong in its instructions) and each `correction` (in the developer's words), also when the fix was immediate.

Write the note for someone with no memory of this session: "The retry in fetchTiles has no upper bound; a dead tile server blocks the render queue. Not needed for zoom clamping. Fix: cap attempts and surface the error on the bus."

Log your own observations, the lists that subagents return, advisory findings and friction in the verify report, and review comments outside the slice.
`log` writes to an ignored inbox, so it is safe at any moment.

`backlog-sync` moves the inbox into `docs/backlog.md`. Run it before a slice is verified and never after: it changes a tracked file.
Later findings wait for the next slice; name them in your report.
To close an entry that the work resolved, set `Status: done` and name the pull request.

## Turning corrections into checks

When the developer corrects the same thing twice, a guard is missing.

1. State the rule back in one sentence and confirm it.
2. Take the first of these that can hold it: an interface or type that removes the wrong option; a boundary rule or an invariant in `architecture.json`; a linter rule whose message names the root-cause fix; a suppression pattern in `architecture.json`.
3. Have the scope skill plan that as a slice. The plan says what happens to code that already breaks the rule: fixed in the same work, or listed as exact, owned exceptions, because agents copy what the code does.
4. Only when no check is possible, write prose with the reason why: for how to work in this project, `AGENTS.md`, in a "Working agreements" section outside the scaffold block; for a judgment about the product, a ledger decision. Give the rule its reason and an example of right and wrong.
5. Apply it to the work already done in this session, and tell the developer that it is not enforced until the check exists.

