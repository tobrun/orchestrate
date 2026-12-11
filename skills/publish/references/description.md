# The pull request description

The description is a review package.
Its job is to let a reviewer decide, quickly and with justified confidence, whether to accept the change.
It is not a transcript of how the work went.

## Who writes what

| Section | Written by | Source |
|---|---|---|
| Intent | You | The task statement |
| Evidence | The tool | The captures you recorded |
| What changed | You | The diff and the ledger |
| Verification | The tool | The verify report |
| Risk and limits | You | The verify report's gaps and advisory findings, the discovery record, your own knowledge of what was not exercised |
| Snapshot | The tool | git |
| Merge-danger line, above everything | The tool | The verify report's reversibility and risk surfaces |
| Behavior model, under Evidence | The tool | The task statement |

The tool-written sections exist so that claims about evidence and verification come from recorded data.
Do not restate them in your own words elsewhere in the description, and never write a verdict, a test count, or "all checks pass" by hand.

## Intent

State the observable problem and who has it, then what the change does about it, in two or three sentences.
Link the task or issue.
End with the requested review: the one or two places where a reviewer's attention is worth the most, and why.
A reviewer who reads only this section should know what they are being asked to approve.

## What changed

Group the change by concern, not by file.
A concern answers one question a reviewer might ask, such as "how is the zoom level bounded?".
Order concerns by consequence, highest first, and within a concern show the contract before the code that depends on it.
For each concern give its purpose, the files with the important lines, and what could go wrong there.

Then state:

- Scope: anything changed beyond the task, with the reason. "Nothing beyond the task" is a valid entry.
- Decisions: each ledger entry added or superseded, by id and title. A change to `architecture.json` must name the decision that justifies it.
- Test changes: tests added, changed, and removed, with the count. A removed or loosened assertion is called out, never buried.

Leave out anything the diff already says plainly.

## Risk and limits

- What could break, for whom, and how it would be noticed.
- What was not verified: platforms, states, scale, and integrations not exercised. Carry over every gap and every relevant advisory finding from the verify report.
- Assumptions the change rests on.
- How to roll back. For a one-way change, say exactly what a revert does not restore, and what to do before merging: the backup, the announcement, the order of deployment.

Write limits as facts, not reassurance.
"Not exercised on mobile viewports" helps a reviewer; "should work everywhere" does not.

## Style

- Lead with the point. A reviewer may read only the first lines of each section.
- Be specific: name files, commands, numbers, and decision ids.
- No praise for the change, no narrative of the effort, no apology.
- Proportion matters. A small correction needs a few lines per section; do not pad it to look thorough.
- If the repository has a pull request template, keep its required sections and checklists, and place them after Risk and limits.
- Follow the repository's convention for the title. Without one, use a short imperative sentence that states the outcome.

## Before opening

Read the dry-run output at `.orchestrate/publish/body.md` as the reviewer would.
Every claim in your sections must be supported by the evidence, the verification section, or the diff.
Remove any that is not.
