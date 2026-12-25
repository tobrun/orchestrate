# The pull request description

Never write a verdict, a test count, or "all checks pass" by hand; the tool writes those from recorded data.

## Intent

In two or three sentences: the observable problem, who has it, and what the change does about it. Link the task or issue.
End with the requested review: the one or two places that deserve the most attention, and why.

## What changed

Group by concern, not by file, with the highest consequence first and the contract before the code that uses it.
For each concern: its purpose, the files with the important lines, and what could go wrong there. Leave out what the diff says plainly.

Then state:

- Scope: anything changed beyond the task, with the reason, or "Nothing beyond the task".
- Decisions: each ledger entry added or superseded, by id and title. A change to `architecture.json` names its decision.
- Test changes: added, changed, and removed. Call out a removed or loosened assertion.

## Risk and limits

- What could break, for whom, and how it would be noticed.
- What was not verified: platforms, states, scale, integrations, and every gap and relevant advisory finding of the verify report.
- Each criterion without a capture, such as one about tests, and what stands behind it.
- The assumptions.
- How to roll back. For a one-way change: what a revert does not restore, and what to do before merging.

Write limits as facts: "Not exercised on mobile viewports", not "should work everywhere".

## Style

- Lead with the point. Be specific. A small change gets a few lines for each section.
- No praise, no story of the effort.
- Put the sections of the repository's own template after Risk and limits.
- Follow the repository's convention for the title, or use a short imperative sentence with the outcome.

Before opening, remove every claim that the evidence, the verification section, or the diff does not support.
