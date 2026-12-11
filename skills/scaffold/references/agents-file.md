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

The block must state, in this order:

- The decision ledger and the discovery record: where they are, that the ledger is read before changing code, how to add a decision, and how to handle a conflict and a cascade.
- The architecture: the module table, that `architecture.json` is the only policy, the order of change (decision, then contract, then code), and that boundary failures are fixed by taking the sanctioned route.
- Verification: the single verify command, the boundary command, and the table of adopted techniques with their commands.
- The scaffold marker: how to check that the project is scaffolded.

Keep the block short.
It is an entry map; detail stays in `docs/decisions.md`, `docs/discovery.md`, `docs/architecture.md`, and `docs/verification.md`.
Do not copy the list of allowed dependencies into prose beyond the one-line summary per module, because a second list drifts.

## Other instruction files

Some harnesses read a different file, such as `CLAUDE.md`.
Keep `AGENTS.md` canonical.
If the harness file is missing, create it containing only an import of `AGENTS.md` in that harness's syntax, for example a single line `@AGENTS.md`.
If it exists with its own content, leave the content alone, add the import if it is absent, and tell the user that the two files now overlap.

## Keeping it current

When a module, a command, or an adopted technique changes, update the block in the same change.
`python3 .orchestrate/scaffold.py status` fails if the block no longer names the verify command recorded in the marker.
