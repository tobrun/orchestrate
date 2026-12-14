# Exploration

A plan is only as good as what its author knew about the code.
Exploration is where that knowledge comes from, and it happens before any decision is written.

## Read-only means read-only

Allowed: reading files, searching, listing, `git log` and `git diff`, running the test suite or the program when that writes nothing tracked, and reading documentation.

Not allowed: editing or creating project files, installing or upgrading dependencies, formatting, generating code, committing, pushing, or anything that changes state outside `.claude/plans/`.
If answering a question would need an experiment that writes files, do it in a disposable copy outside the project, or record it as an unknown.

`scope.py check` compares every project file with its state when the plan was started and fails on any difference.

## What to find out

| Question | Where to look |
|---|---|
| What already constrains this work? | `docs/decisions.md` for accepted decisions, `docs/discovery.md` for deferred topics, `architecture.json` for which modules may depend on which |
| How does the affected code work today? | The modules' public entries, the call path the request touches, the data shapes that cross it |
| What do the tests cover? | The tests beside the affected code; what behavior they pin and what they leave open |
| Has this been noticed before? | `docs/backlog.md`, recent history of the files, open pull requests |
| What does the change depend on outside the project? | The documentation of the library, API, or tool, at the version the project pins |
| Where would a change be verified and shown? | The verify command, the end-to-end or UI test setup, an example or demo entry point |

For a project without a ledger, the first row is answered by README, contributor guides, and the code's own conventions.

Stop exploring when you can name the files each slice will touch and say what would break if the change were wrong.
More reading after that point is delay.

## Using subagents

Send independent questions to subagents in one batch so they run concurrently.
Give each a question, a scope, and the form of the answer:

```text
Question: <one question>
Scope: <paths or modules to read>
Return: findings as bullets, each with file:line or a decision id; then what you could not establish.
Do not propose changes. Do not edit files.
Also list, separately, anything that looks wrong but is unrelated to the question.
```

Give a subagent the question, not your hypothesis; an agent handed a conclusion tends to return it confirmed.
A subagent's report is a claim.
Before a decision rests on a finding, open the cited lines and read them yourself.

### Experiments

Send every experiment to a subagent, also when it is the only question.
An experiment is a command run to see what happens: a build, a test suite, the program, or a probe in a disposable copy.
Its output is long, and the plan needs only the conclusion.
Read a file or search the code yourself when you already know where to look.

```text
Question: <one question the experiment answers>
Experiment: <what to run; when it writes files, in a disposable copy outside the project at <path>>
Return: the conclusion; the commands you ran, each with its exit code; only the lines of output that decide it.
Do not edit project files. Delete the copy when you are done.
Also list, separately, anything that looks wrong but is unrelated to the question.
```

Without subagents, explore the same questions yourself, one at a time, and keep only the findings.

## Writing Context

Context holds what is true, not what should happen.

- Request: the developer's words, not your reinterpretation.
- Constraints: each accepted decision that applies, by id, with what it rules in or out for this work.
- Today: how the code behaves now, each claim with file and line.
- Unknowns: what you could not establish and what would establish it.

Anything you noticed that matters but is unrelated to the request goes under Out of scope, in one line each, so it is not lost and does not grow the work.
