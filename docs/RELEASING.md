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
4. Run `uv run scripts/run_evals.py stale <previous-release-label>`. If it reports that the harness or the skills changed, the earlier results no longer describe this release.
5. Run the affected selection and execution evaluations on the current model and harness, with at least three trials for any case you will claim changed, and record them under `evals/runs/`.
6. Compare with the previous release: `uv run scripts/run_evals.py report <label> --against <previous-release-label>`. State only the changes the report supports.
7. Run `gh skill publish . --dry-run`.
8. Tag the reviewed commit `vX.Y.Z` and push the tag.
9. Install the tag into a clean environment through each claimed channel and confirm the inventory.

## When the model or the harness changes

Instructions are written for the model that reads them, and a new model changes which of them earn their place.
Treat a new default model or a new major harness version like a release, even when no file in this repository changed.

1. Run `uv run scripts/run_evals.py stale <last-label>` to confirm what changed.
2. Rerun the full suite under a new label and compare it with the last one.
3. Run an ablation pass: `uv run scripts/run_evals.py ablate --list`, then `ablate --label <label> --target <file or file#Section> --trials 3 --against <new-baseline>` for the longest references first. Remove guidance the new model no longer needs; keep what still moves an outcome.
4. Record what was removed and why in the release notes.

## Checklist

- The changed task behavior is clear.
- Standard frontmatter and reference paths validate.
- Portable and native manifests use their own schemas.
- Deterministic checks cover changed parsing, rendering, or action behavior.
- Selection cases cover changed descriptions.
- Execution cases cover changed procedures.
- Newly claimed surfaces have recorded runs.
- Results come from the current model and harness; `run_evals.py stale` reports the previous release's label as the comparison, not as current.
- Every claimed improvement or regression is one the comparison report states, not one read off single trials.
- `tests/test_supply_chain.py` passes, and any new entry in its lists of exceptions is explained in the release notes.
- Installer, validator, and runtime versions are recorded.
- A previous supported release can be restored.
- README examples agree with the package and current interface.
