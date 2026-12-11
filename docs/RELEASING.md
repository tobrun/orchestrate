# Releasing

A release is a decision about a particular set of bytes, identified by its source commit.

## Versioning

The package and all of its skills share one version.
Every `SKILL.md` and every skill script's `VERSION` must equal the version in `release.json`; the tests enforce it.
Choose the semantic-version bump by behavioral effect, not diff size:

- Clarified instruction with the same contract: patch.
- New optional input or capability: minor.
- Changed input contract, action boundary, required authority, or invocation behavior: major.

Release notes describe the user-visible change, not the files touched.

## Steps

1. Bump `version` in `release.json` and `metadata.version` in each `SKILL.md`.
2. Run `uv run scripts/build_wrappers.py` and commit the generated files.
3. Run `uv run scripts/validate.py --release` and the test suite.
4. Run the affected selection and execution evaluations and record them under `evals/runs/`.
5. Run `gh skill publish . --dry-run`.
6. Tag the reviewed commit `vX.Y.Z` and push the tag.
7. Install the tag into a clean environment through each claimed channel and confirm the inventory.

## Checklist

- The changed task behavior is clear.
- Standard frontmatter and reference paths validate.
- Portable and native manifests use their own schemas.
- Deterministic checks cover changed parsing, rendering, or action behavior.
- Selection cases cover changed descriptions.
- Execution cases cover changed procedures.
- Newly claimed surfaces have recorded runs.
- Installer, validator, and runtime versions are recorded.
- A previous supported release can be restored.
- README examples agree with the package and current interface.
