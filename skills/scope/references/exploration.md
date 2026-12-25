# Exploration

You may read, search, and run the tests or the program when that writes nothing tracked. Change no project file, dependency, or state outside `.claude/plans/`: an experiment that writes files runs in a disposable copy outside the project.

## What to find out

| Question | Where to look |
|---|---|
| What constrains this work? | `docs/decisions.md`, deferred topics in `docs/discovery.md`, `architecture.json`. Without a ledger: README, contributor guides, and the code's conventions |
| How does the affected code work today? | The modules' public entries, the call path, the data that crosses it |
| What do the tests pin, and what do they leave open? | The tests beside the affected code |
| Has this been noticed before? | `docs/backlog.md`, recent history of the files, open pull requests |
| What does it depend on outside the project? | The documentation, at the version the project pins |
| Where would it be verified and shown? | The verify command, the end-to-end setup, an example or demo |

Stop when you can name the files each slice will touch and say what would break if the change were wrong.

## Using subagents

Send independent questions in one batch. Give each the question, not your hypothesis:

```text
Question: <one question>
Scope: <paths or modules to read>
Return: findings as bullets, each with file:line or a decision id; then what you could not establish.
Do not propose changes. Do not edit files.
Also list, separately, anything that looks wrong but is unrelated to the question.
```

Send every experiment, such as a build, a test suite, or a probe, to a subagent, also when it is the only question: its output is long and you need only the conclusion.
Replace every line after the question with:

```text
Experiment: <what to run; when it writes files, in a disposable copy outside the project at <path>>
Return: the conclusion; the commands you ran, each with its exit code; only the lines of output that decide it.
Do not edit project files. Delete the copy when you are done.
Also list, separately, anything that looks wrong but is unrelated to the question.
```

A report is a claim: open the cited lines yourself before a decision rests on them.
When you already know where to look, read it yourself.

## Writing Context

- Request: the developer's words.
- Constraints: each accepted decision that applies, by id, with what it rules in or out.
- Today: how the code behaves now, each claim with file and line.
- Unknowns: what you could not establish and what would establish it.

Put what matters but is unrelated under Out of scope, one line each.
