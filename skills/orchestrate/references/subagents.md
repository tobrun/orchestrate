# Driving subagents

Your context is the scarce resource.
It must hold the request, the plan, and the conversation with the developer for the whole session.
Subagents do the reading and the writing, and return conclusions.

## When to delegate

| Work | Who |
|---|---|
| Exploring the project to write the plan | The scope skill |
| Reading across several files to answer a question | Research subagent |
| Writing or changing product code and tests | Implementation subagent |
| Judging a change | The verify skill's reviewers |
| Capturing evidence and opening the pull request | The publish skill |
| Sequencing slices, recording decisions, talking to the developer | You |
| A lookup whose target you already know | You, directly |

Do not delegate a judgment call that belongs to the developer.

## Briefing

A subagent knows only what the brief says.
Write each one so it stands alone:

- The goal, and what the result is for.
- The exact scope: which files or modules, and what is out of bounds.
- The inputs to read, by path, instead of pasted content: the task statement, the plan, the relevant ledger ids.
- What to return and in what form, short enough to act on.
- What to do with anything it notices outside its scope: report it in a separate list, do not act on it.
- That it must say what slowed it down or was wrong in its instructions. Agents work around a stale command, a slow test, or a missing tool without mentioning it, and then the next agent pays the same cost.

Give a research subagent a question, not your hypothesis; an agent handed a conclusion tends to return it confirmed.
Give an implementation subagent the task statement written from the plan, not your idea of the code.

### Research brief

```text
Question: <one question>
Scope: <paths or modules to read>
Return: findings as bullets, each with file:line or a decision id; then what you could not establish.
Do not propose changes. Do not edit files.
Also list, separately, anything that looks wrong but is unrelated to the question.
Friction: what slowed you down or was wrong in these instructions or in the project's own documents, or "none".
```

Exploration for the plan belongs to the scope skill.
Use a research subagent during implementation for a question that comes up then: why a check fails, how a module a reviewer mentioned behaves, what a review comment refers to.

### Implementation brief

```text
Task statement: <path to .orchestrate/work/<plan>/S<n>-task.md>
Read first: AGENTS.md, then the ledger entries named in the task statement.
Scope: implement exactly this slice. Budget: about <size> changed lines, at most 400.
Work in: <worktree or branch>
Rules:
- Write the tests that would fail without the change, and see them fail before they pass.
- Run the project's verify command before reporting. Do not weaken a test, rule, fixture, or exception to make it pass.
- If the task cannot be done within an accepted decision or the architecture contract, stop and report; do not work around it.
- Do not commit, push, or open a pull request. Do not edit docs/decisions.md or docs/backlog.md; report instead.
- A lint or type suppression, a skipped test, or a comment that explains why a shortcut is acceptable is not a fix. Fix the cause, or stop and report.
Return: what you changed, by file; the verify command's result; anything in the task you did not do and why;
separately, anything you noticed that is outside this slice;
and friction: what slowed you down or was wrong in your instructions, in AGENTS.md, or in the project's tooling, or "none".
```

### Repair brief

After a failed verification, brief a fresh subagent with the task statement, the path to `.orchestrate/verify/report.json`, and the instruction to address each blocking finding by fixing the code.
A finding is cleared by changing a test or rule only when the finding itself says the test or rule is wrong.
The repair brief asks for the same friction answer as the implementation brief.

## Running them

- Send independent subagents in one batch so they run concurrently.
- Run implementation in the background. That time is the developer's, and engaging them is your second job.
- Give each implementation subagent its own worktree when the harness offers isolation, so parallel slices cannot collide and a discarded attempt leaves nothing behind.
- Long builds, benchmarks, and soak tests belong in a background subprocess or a remote environment when one is available, not in your turn.
- If the harness has no subagents, do the same steps yourself in sequence, keep each step's output out of the conversation, and tell the developer that reviews will not be independent.

## Using what comes back

A subagent's report is a claim, not evidence.
Its mistakes arrive in the same confident tone as its findings.

- Check a research finding you will build a decision on by reading the cited lines yourself.
- Never accept "done" for implementation; the verify skill decides that.
- Move everything a subagent listed as outside its scope into the backlog with `orchestrate.py log`, or to the scope skill as a change to the plan if it blocks the goal.
- Log every friction answer that is not "none" with `orchestrate.py log --kind friction`, in the subagent's words, and fix on the spot what is yours to fix, such as a wrong path in your brief.
- Relay what matters to the developer in your own words; they do not see subagent reports.
