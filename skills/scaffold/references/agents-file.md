# AGENTS.md

`AGENTS.md` at the project root is the entry map every agent reads first.
The scaffold skill owns one block inside it, between these two markers:

```text
<!-- orchestrate:scaffold:begin -->
<!-- orchestrate:scaffold:end -->
```

Everything outside the block belongs to the project and is never changed by this skill.

## Writing the block

1. Start from assets/agents-block.md.
2. Replace every placeholder in angle brackets with this project's real values. The check rejects a block that still contains one.
3. If `AGENTS.md` does not exist, create it with a one-line project description followed by the block.
4. If it exists without the markers, append the block at the end.
5. If the markers exist, replace what is between them.

The block states, in this order:

- That the project is scaffolded, and the command that confirms it.
- That every change goes through the orchestrate skill when it is installed, however small. An agent asked for a quick fix reads this file before it reads any skill description, so this is the line that routes the work.
- The single verify command, and that it must exit 0.
- That everything a person reads is written in Simplified Technical English (ASD-STE100), with technical names, commands, code, and quoted output kept as they are.
- The three stop conditions: a conflict with or a gap in the ledger, a check that could only pass by being weakened, and work that would rest on something unsettled.
- A table of pointers: the ledger, the discovery record, the contract with its explanation, the verification plan, the feature map, and the backlog.
- The order of an architecture change, and the public-entry rule.

Delete the feature-map row when the project has no `docs/features.md`, and the backlog row is harmless before the file exists.

Keep the block an entry map.
`scaffold.py check` fails a block of more than 30 nonblank lines.
Every agent reads this file on every task, so each line is paid for on every task, and a long block buries the three lines that matter.
The module table, the technique table, and the detailed procedures live in `docs/architecture.md`, `docs/verification.md`, and `docs/decisions.md`, where an agent reads them when the task touches them.
A rule that a machine can check belongs in a check, not here: the boundary checker's message already teaches the sanctioned route at the moment it is needed.
Do not copy the list of allowed dependencies into prose, because a second list drifts.

Project-specific working agreements go outside the block, in a section the project owns.

## Other instruction files

Some harnesses read a different file, such as `CLAUDE.md`.
Keep `AGENTS.md` canonical.
If the harness file is missing, create it containing only an import of `AGENTS.md` in that harness's syntax, for example a single line `@AGENTS.md`.
If it exists with its own content, leave the content alone, add the import if it is absent, and tell the user that the two files now overlap.

## Keeping it current

When a module, a command, or an adopted technique changes, update the block in the same change.
`python3 .orchestrate/scaffold.py status` fails if the block no longer names the verify command recorded in the marker.
