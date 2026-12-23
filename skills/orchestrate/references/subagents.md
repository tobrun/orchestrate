# Subagents and when to use them

A subagent starts with nothing but its brief.
It reads the task, the code, and the rules again before it can do anything, and it returns a summary that you cannot check without reading too.
That cost is worth paying for some work and wasted on other work, so delegation is your decision for each piece, not a rule.

## When delegation pays

| Work | Who | Why |
|---|---|---|
| A slice that is two-way and estimated at 80 changed lines or fewer, with no other slice in progress | You, started with `slice S<n> in-progress --direct` | The brief and the subagent's reading cost more than the change, and you already hold the plan |
| A larger slice, a one-way slice, or a slice that runs beside another | Implementation subagent, in its own worktree | The diff and the reading would fill your context, and parallel slices need separate trees |
| Reading across many files to answer a question | Research subagent | You need the conclusion, not the file contents |
| Running an experiment to answer a question: a build, a test suite, or a probe in a disposable copy | Research subagent, also for one question | The output is long, and you need only the conclusion |
| A lookup whose target you already know | You, directly | One read is cheaper than one brief |
| Exploring the project to write the plan | The scope skill | |
| Judging a change | The verify skill's reviewers, always | An author cannot review its own work; this holds for a slice you implemented yourself |
| Capturing evidence and opening the pull request | The publish skill | |
| Sequencing slices, recording decisions, talking to the developer | You | |

The tool enforces the first row: `--direct` is refused for a slice that is larger, one-way, or in parallel with another.
Inside that limit the choice is yours.
Delegate a small slice anyway when it needs reading you would not otherwise do, or when the developer needs your attention for the time it takes.

Your context still has to hold the request, the plan, and the conversation for the whole session.
When a direct slice turns out to need much more reading than its size suggested, say so and log it as friction; the size estimate in the plan was wrong.

Do not delegate a judgment call that belongs to the developer.

## Briefing

A subagent knows only what the brief says.
Write each one so it stands alone:

- The goal, and what the result is for.
- The exact scope: which files or modules, and what is out of bounds.
- The inputs to read, by path, instead of pasted content: the task statement, the plan, the relevant ledger ids.
- What to return and in what form, short enough to act on.
- How much to spend: whether you need a quick answer or a thorough one, and why. A subagent that is told nothing guesses, and usually guesses thorough.
- What to do with anything it notices outside its scope: report it in a separate list, do not act on it.
- That it must say what slowed it down or was wrong in its instructions. Agents work around a stale command, a slow test, or a missing tool without mentioning it, and then the next agent pays the same cost.

Give a research subagent a question, not your hypothesis; an agent handed a conclusion tends to return it confirmed.
Give an implementation subagent the task statement written from the plan, not your idea of the code.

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

Exploration for the plan belongs to the scope skill.
Use a research subagent during implementation for a question that comes up then: why a check fails, how a module a reviewer mentioned behaves, what a review comment refers to.

### Implementation brief

```text
Task statement: <path to .orchestrate/work/<plan>/S<n>-task.md>
Read first: AGENTS.md, then the ledger entries named in the task statement.
Scope: implement exactly this slice. Budget: about <size> changed lines outside tests, at most 400; if it grows past that, stop and report where it could be split.
Work in: <worktree or branch>
Rules:
- Write the tests that would fail without the change, and see them fail before they pass. Each acceptance criterion needs at least one test that exercises it.
- Keep the tests fast: test logic in process against a fake, and start a real process, device, or server only in the product driver's journeys. Say how long the check command takes when you report.
- Give each command a time limit a little above the time you expect, and run it with `</dev/null`. A command that waits for input or for a promise that never settles otherwise stops you for ten minutes.
- As your last step, after the last edit, run <the check command that `slice` printed>. The verification of the same code reuses what passes there. Do not weaken a test, rule, fixture, or exception to make it pass.
- If the task cannot be done within an accepted decision or the architecture contract, stop and report; do not work around it.
- Do not commit, push, or open a pull request. Do not edit docs/decisions.md or docs/backlog.md; report instead.
- A lint or type suppression, a skipped test, or a comment that explains why a shortcut is acceptable is not a fix. Fix the cause, or stop and report.
Return: what you changed, by file; the check command's result; anything in the task you did not do and why;
separately, anything you noticed that is outside this slice;
and friction: what slowed you down or was wrong in your instructions, in AGENTS.md, or in the project's tooling, or "none".
```

### Repair brief

After a failed verification of a delegated slice, brief a fresh subagent with the task statement, the path to `.orchestrate/verify/report.json`, and the instruction to address each blocking finding by fixing the code.
Say which repair this is: the slice gets two failed verifications before the developer decides, or three when the second shows only missing tests, and the second repair should say what the first one tried.
Tell it to fix each finding and no more: the next verification checks the earlier findings and the files the repair changed, so a wide rewrite brings a wide review.
A direct slice you repair yourself, from the same report.
A finding is cleared by changing a test or rule only when the finding itself says the test or rule is wrong.
The repair brief asks for the same friction answer as the implementation brief.

## Running them

- Send independent subagents in one batch so they run concurrently.
- Run a delegated implementation in the background. That time is the developer's, and engaging them is your second job.
- Give each implementation subagent its own worktree when the harness offers isolation, so parallel slices cannot collide and a discarded attempt leaves nothing behind.
- Long builds, benchmarks, and soak tests belong in a background subprocess or a remote environment when one is available, not in your turn.
- If the harness has no subagents, implement every slice yourself in sequence, one at a time, and tell the developer that reviews will not be independent.

## Using what comes back

A subagent's report is a claim, not evidence.
Its mistakes arrive in the same confident tone as its findings.

- Check a research finding you will build a decision on by reading the cited lines yourself.
- Never accept "done" for implementation, a subagent's or your own; the verify skill decides that.
- Move everything a subagent listed as outside its scope into the backlog with `orchestrate.py log`, or to the scope skill as a change to the plan if it blocks the goal.
- Log every friction answer that is not "none" with `orchestrate.py log --kind friction`, in the subagent's words, and fix on the spot what is yours to fix, such as a wrong path in your brief.
- Relay what matters to the developer in your own words; they do not see subagent reports.
