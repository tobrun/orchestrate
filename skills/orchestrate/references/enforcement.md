# Enforcing who edits a slice with hooks

The slice, verify, and publish gates are enforced by scripts.
One rule is not: a slice that was handed to a subagent is changed only by that subagent, not by the orchestrator beside it.
That rule is prose in the skill, and prose is the weakest kind of guard.

In Claude Code the rule can be made mechanical with two hooks.
They are optional and opt-in per project, so the skills stay portable to harnesses without hooks.

## What the hooks do

| Hook | Behavior |
|---|---|
| `PreToolUse` on `Edit`, `Write`, and `NotebookEdit` | While a delegated slice of the current plan is `in-progress`, an edit from the main conversation to a project file that git does not ignore is denied, with a message that says to brief a subagent. Edits from a subagent are allowed |
| `Stop` | When the main conversation stops while a slice is `in-progress` or `verified`, the hook adds one line of context with the open slices and the command that reports the next action, once |

The guard never blocks:

- Edits made inside a subagent.
- Edits from the main conversation while the only slices in progress were started with `--direct`; the plan records that as `Implementer: orchestrator`.
- Files under `.orchestrate/` and `.claude/`, where the skills keep state.
- `docs/decisions.md` and `docs/backlog.md`, the two bookkeeping files the orchestrator writes itself.
- Files outside the project, and files git ignores.
- Anything when no slice is in progress, so ordinary work in the project is unaffected.

## Installing

```bash
python3 SKILL_ROOT/scripts/guard.py install --root .
```

This copies the handler to `.claude/hooks/orchestrate_guard.py` and prints the `hooks` object to merge into the project's `.claude/settings.json`.
It does not edit the settings file; merge the snippet yourself, and commit both files if the team should share the guard.

Set `ORCHESTRATE_GUARD=off` in the environment to disable both hooks without removing them.

## What it relies on

The guard tells a subagent from the main conversation by the `agent_id` field that Claude Code puts in the hook input when a hook fires inside a subagent.
Check this once after installing: start a slice, have a subagent edit a file, and confirm the edit goes through.
If your version of Claude Code does not send `agent_id`, the guard would deny subagents too; turn it off and report it.

The guard reads the plan under `.claude/plans/` directly and starts only `git`.
It does not know about worktrees a subagent creates outside the project directory, which is the safe direction: those edits are outside the project and are never blocked.

## Limits

The hook sees file edits made with the editing tools.
A shell command that writes a file is not an edit tool call, so the guard does not see it; the rule stays in force there as an instruction.
Other harnesses have no equivalent yet; in them the rule is prose only.
