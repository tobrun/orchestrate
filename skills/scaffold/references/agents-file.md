# AGENTS.md

The scaffold skill owns the block between `<!-- orchestrate:scaffold:begin -->` and `<!-- orchestrate:scaffold:end -->`. Never change anything outside it.

1. Take assets/agents-block.md, and replace every placeholder in angle brackets with the project's real values.
2. Replace the existing block, or append the block at the end. Without an `AGENTS.md`, create one with a one-line project description and the block.
3. Delete the feature-map row when the project has no `docs/features.md`.

Every agent reads this file on every task, so the check fails above 30 nonblank lines. Do not copy the module table, the allowed dependencies, or a procedure into it.
Project-specific working agreements go outside the block.

Do not create `CLAUDE.md` or another file for one harness. If one exists, leave it alone, and tell the user when it repeats or contradicts the block.
