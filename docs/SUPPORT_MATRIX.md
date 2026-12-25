# Support matrix

Each row is backed by a recorded run under `evals/runs/` or a linked CI job.
Do not add a row before its evidence exists.
Label documented-but-untested paths as such.

| Harness | Surface | Install | Version tested | Evidence |
|---|---|---|---|---|
| Claude Code | command line, headless | `claude --plugin-dir .` | Claude Code 2.1.346, claude-fable-5-2, package 0.3.0 | `evals/runs/v0.3.0-candidate-3x-2026-12-12`: selection 87 of 87 trials, execution 55 of 63 |
| Claude Code | command line, headless | `claude --plugin-dir .` | Claude Code 2.1.356, claude-opus-5-6, package 0.5.0 | `evals/runs/v0.5.0-candidate-1x-2026-12-22` and `evals/runs/v0.5.0-verify-1x-2026-12-22`: execution 18 of 21 cases, one trial each; selection not run |
| Claude Code | command line, headless | `claude --plugin-dir .` | Claude Code 2.1.357, claude-opus-5-6, package 0.6.0 | `evals/runs/v0.6.0-candidate-1x-2026-12-23`: execution 14 of 16 cases of orchestrate, scope, and verify, one trial each; selection not run |
| Claude Code | command line, headless | `claude --plugin-dir .` | Claude Code 2.1.358, claude-opus-5-6, package 0.7.0 | `evals/runs/v0.7.0-candidate-1x-2026-12-25`: execution 22 of 24 cases, one trial each; selection not run |
| Claude Code | command line, headless | `claude --plugin-dir .` | Claude Code 2.1.358, claude-opus-5-6, package 0.8.0 | `evals/runs/v0.8.0-size-aim-2x-2026-12-25` and `evals/runs/v0.8.0-flawed-change-2x-2026-12-25`: execution 12 of 12 trials, six cases of orchestrate, scope, and verify, two trials each; selection not run |

Codex has one recorded selection case and no row; see B-0005 in `docs/BACKLOG.md`.
