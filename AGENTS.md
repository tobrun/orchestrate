# Contributor guidance

This repository publishes the `orchestrate` agent skill across harnesses.
It follows the pattern in [Publishing Agent Skills That Work Across Harnesses](https://github.com/tobrun/books/blob/main/PUBLISHING_AGENT_SKILLS_ACROSS_HARNESSES.md).

## Layout

- `skills/<name>/` is the only place shared workflow content is edited.
- `release.json` is the single source of package name, version, and description.
- `plugin.json`, `.claude-plugin/*.json`, and `.agents/plugins/marketplace.json` are generated. Never edit them by hand.
- `scripts/` holds repository tooling. Skill-owned scripts live in `skills/<name>/scripts/`.
- `tests/` holds deterministic checks. `evals/` holds agent selection and execution cases.
- `docs/SUPPORT_MATRIX.md` lists only harnesses with recorded evidence.

## Rules

Edit shared workflow content under `skills/`.
Keep published skill folders self-contained: no parent-directory imports, no paths into a developer's machine, no dependency on another installed skill's files.
A skill may invoke a sibling skill from this package by name through the harness, and may read the project state that skill writes under `.orchestrate/`; it never reads a sibling's folder.
State such a requirement in the skill's `compatibility` field.
Use only the six standard frontmatter fields in `SKILL.md`; put harness-specific settings in documented sidecars such as `agents/openai.yaml`.
Quote every `metadata` value so it stays a string.
Regenerate wrapper files with `uv run scripts/build_wrappers.py` after changing `release.json`.
Bump `metadata.version` in each changed `SKILL.md` to match `release.json`.
Run structural validation and the affected script checks before pushing.
Run selection and execution evaluations for changed behavior.
Update the support matrix only when a new harness run is recorded.

## Commands

```bash
uv run scripts/build_wrappers.py           # regenerate wrappers
uv run scripts/build_wrappers.py --check   # fail on stale wrappers
uv run scripts/validate.py                 # structural checks (TODOs warn)
uv run scripts/validate.py --release       # TODOs fail
uv run python -m unittest discover -s tests
uv run scripts/run_evals.py run --label <label>   # selection and execution evaluations, see evals/README.md
```

## Local testing

Load the source folder into a harness without installing through a channel:

```bash
npx skills add ./ --skill orchestrate -a claude-code   # or -a codex, -a cursor
claude --plugin-dir .                                  # Claude Code, as a plugin
```

Remove the local install before testing a published channel to avoid duplicate discovery.
