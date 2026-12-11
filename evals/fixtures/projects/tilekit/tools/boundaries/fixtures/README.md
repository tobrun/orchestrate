# Boundary checker fixtures

`base/` is a small valid project with its own `architecture.json`.
Each directory under `invalid/` and `valid/` is an overlay: the test copies `base/` to a temporary
directory, copies the overlay on top, and runs the checker there.

- `invalid/<case>` must be rejected with exactly the rule ids listed for it in `../check.test.ts`.
- `valid/<case>` is a near miss and must be accepted.

Every case directory must be listed in `../check.test.ts`; the test fails on an unlisted one.
These files are deliberately wrong. They are excluded from type checking, linting, and formatting.
