# Subagents

| Work | Who |
|---|---|
| A small two-way slice, when `TOOL status` offers `--direct` | You. Delegate it when it needs much reading or the developer needs you |
| Every other slice | An implementation subagent, in its own worktree |
| Reading across many files, or an experiment such as a build, a test suite, or a probe | A research subagent |
| Judging a change, also your own | The verify skill's reviewers, always |

## Briefing

Each brief stands alone: the goal, the exact scope and what is out of bounds, the inputs by path, the form of the answer, and how thorough to be.
Give a question or the task statement, not your hypothesis or your idea of the code.

### Research brief

```text
Question: <one question>
Scope: <paths or modules to read>
Depth: <quick: stop at the first sufficient answer | thorough: the answer decides <what>, so check it from two sides>
Return: findings as bullets, each with file:line or a decision id; then what you could not establish.
Do not propose changes. Do not edit files.
Also list, separately, anything that looks wrong but is unrelated to the question.
Friction: what slowed you down or was wrong in these instructions or in the project's own documents, or "none".
```

### Implementation brief

```text
Task statement: <path to .orchestrate/work/<plan>/S<n>-task.md>
Read first: AGENTS.md, then the ledger entries named in the task statement.
Scope: implement exactly this slice. Budget: about <size> changed lines outside tests, at most 400; if it grows past that, stop and report where it could be split.
Work in: <worktree or branch>
Rules:
- Write the tests that fail without the change, and see them fail first. Each acceptance criterion needs a test that exercises it.
- Keep the tests fast: test logic in process against a fake, and start a real process, device, or server only in the product driver's journeys.
- Give each command a time limit a little above the time you expect, and run it with `</dev/null`.
- As your last step, after the last edit, run <the check command that `slice` printed>. The verification reuses what passes there.
- If the task cannot be done within an accepted decision or the architecture contract, stop and report.
- Do not commit, push, or open a pull request. Do not edit docs/decisions.md or docs/backlog.md.
- Never weaken a test, rule, fixture, or exception. A suppression, a skipped test, or a comment that excuses a shortcut is not a fix: fix the cause, or stop and report.
Return: what you changed, by file; the check command's result and duration; what you did not do and why;
separately, anything you noticed outside this slice;
and friction: what slowed you down or was wrong in your instructions, in AGENTS.md, or in the tooling, or "none".
```

### Repair brief

Give a fresh subagent the rules and the return lines above, the task statement, the path to `.orchestrate/verify/report.json`, which repair this is, and what the earlier one tried.
It fixes each blocking finding in the code, and no more: a wide rewrite brings a wide review.
It changes a test or rule only when the finding says that the test or rule is wrong.

## Running them

Start independent subagents in one batch, and implementations in the background.
Without subagents, implement the slices in sequence and tell the developer that the reviews are not independent.

A report is a claim, not evidence.

- Read the cited lines yourself before you build a decision on a finding.
- Never accept "done", a subagent's or your own; the verify skill decides that.
- Log what it listed as outside its scope, and each friction answer that is not "none" with `--kind friction`, in its words.
- Tell the developer what matters; they do not see the report.
