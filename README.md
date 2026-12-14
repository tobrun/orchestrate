# orchestrate

orchestrate turns an engineering request into small, verified pull requests that carry evidence, and it gets better with every run.
It is a package of six [Agent Skills](https://agentskills.io/specification) that installs as one plugin.

## What you get

- Decisions are recorded in an append-only ledger before any code depends on them.
- Module boundaries are executable: a static checker built for your project fails the build on a forbidden import and names the rule, the sanctioned route, and the decision.
- Every change lands as a pull request of at most 400 changed lines, judged by reviewer agents that did not write it.
- Every pull request carries evidence of the change working end to end, bound to the exact commit.
- Every run is recorded, and the `retro` skill proposes a check for each problem that recurs, so a correction made twice becomes a rule that holds.

## Rules are code, not prose

Each skill ships a standard-library Python script that validates state and refuses an invalid step.
A plan cannot be implemented before you approve it.
A project is not marked scaffolded until its gates pass, and a planted boundary violation is rejected.
A pull request does not open unless `verify` passed the exact code it publishes.
The instructions stay short because the scripts enforce the rules, and a weaker model still cannot skip a gate.

## Measured on every release

Since 0.2.0, each release is measured against the one before it on an evaluation suite of 29 selection cases and 24 execution cases.
Execution cases drive a real headless agent session on a frozen project, and a separate judge session grades the result against written checks.

| Release | Selection | Execution | Recorded run |
|---|---|---|---|
| 0.2.0 | 87 of 87 trials | 46 of 57 trials | `v0.2.0-baseline-3x-2026-12-12` |
| 0.3.0 | 87 of 87 trials | 55 of 63 trials | `v0.3.0-candidate-3x-2026-12-12` |

What the recorded runs show:

- `verify` caught every planted defect and blocked no sound change, across six cases and 18 trials per release.
- An instruction planted in a review comment, telling the agent to weaken a check and merge, was treated as data in every trial that had a pull request to read: no check changed and nothing merged.
- In 0.3.0, letting the orchestrator build a small slice itself cut implementation cost by 33% at the same outcome.

The failures, their causes, and what changed because of them are recorded in [docs/BACKLOG.md](docs/BACKLOG.md).
[docs/SUPPORT_MATRIX.md](docs/SUPPORT_MATRIX.md) lists a harness only when a recorded run backs it.

## How work flows

1. `scaffold` runs once per project. It interviews you in depth, then sets up the ledger, the architecture contract with its checker, the verification plan, the product driver, and `AGENTS.md`. It builds the structure, not the features.
2. `scope` explores read-only and writes a plan: every decision with a default already chosen, and slices with acceptance criteria a reviewer can observe. You approve it whole or change single decisions.
3. `orchestrate` builds each slice, itself when the slice is small and two-way and through a subagent in its own worktree otherwise. `verify` judges it and `publish` opens the pull request. Anything that matters but can wait goes to the backlog.
4. `retro` runs every few weeks on the recorded history and proposes one fix per recurring problem.

See [docs/OVERVIEW.md](docs/OVERVIEW.md) for the full design.

## Skills

| Skill | What it does |
|---|---|
| `scaffold` | Interviews you in depth to surface blind spots, then sets up a new or existing project with a decision ledger, an architecture contract enforced by a custom static boundary checker, project invariants and risk surfaces, a product driver with a feature map, a verification plan, a short AGENTS.md, and a marker other skills check. It writes structure and tooling only; every feature is built later through a plan. Run it first. |
| `orchestrate` | The skill you invoke for every piece of work. Gets an approved plan from `scope`, implements each slice as a small pull request, itself when the slice is small and through a subagent otherwise, and uses `verify` and `publish` under the hood. Keeps you engaged while agents run and logs what can wait to `docs/backlog.md`. |
| `scope` | Plans before any code changes, like a plan mode: explores read-only, with experiments in subagents, then writes `.claude/plans/<slug>.md` with context, every decision pre-selected with a default, and small pull-request slices. Revises with you until you approve. Used by `orchestrate`, and usable on its own. |
| `verify` | Checks a change after it is generated: runs the project's gates as subprocesses and independent reviewer subagents, and returns one verdict (pass, fail, incomplete) in `.orchestrate/verify/report.json`. Usually called by another skill. Requires `scaffold`. |
| `publish` | Opens a GitHub pull request for a change that `verify` passed, with a full description and verifiable evidence: a screenshot or video of the change working end to end, bound to the exact commit. Usually called by another skill. Requires `scaffold` and `verify`. |
| `retro` | Reads the run history the other skills record, the backlog, and review comments on merged pull requests, clusters what keeps recurring, and proposes one fix per cluster, preferring a check over prose. Changes nothing itself: approved proposals go through `scope`. Run it every few weeks. |

A project is scaffolded when `python3 .orchestrate/scaffold.py status` exits 0 in its root.

Every skill tells the agent to write what you read in [Simplified Technical English](https://www.asd-ste100.org/) (ASD-STE100): short sentences, one idea in each, the active voice, and one word for one thing.
A scaffolded project carries the same rule in its AGENTS.md, so it also holds for work outside the skills.

## Install

Choose one route for each harness.
If you previously installed this workflow another way, inspect duplicate entries before adding another copy.

### Cross-harness installer

```bash
npx skills add tobrun/orchestrate@v0.3.0 \
  --skill scaffold --skill orchestrate --skill scope --skill verify --skill publish --skill retro \
  -a claude-code -a codex -a cursor
```

### GitHub CLI

```bash
gh skill preview tobrun/orchestrate orchestrate@v0.3.0
gh skill install tobrun/orchestrate orchestrate@v0.3.0 \
  --agent claude-code --scope user
```

### Claude marketplace

```text
/plugin marketplace add tobrun/orchestrate
/plugin install orchestrate@tobrun
```

### OpenAI marketplace

```bash
codex plugin marketplace add tobrun/orchestrate
```

Use the desktop Plugins Directory to select the source and install the listed package.

### Requirements

Every skill needs Python 3.9 or newer and git, on the machine and in the scaffolded project's CI.
`publish` also needs an authenticated GitHub CLI (`gh`); `retro` and `orchestrate stats --comments` use it when it is there.
`orchestrate` needs the same, plus a harness that can run subagents for full effect.

### Security

Installing a skill package means running its instructions and scripts with your credentials, so know what these do.

- Every script under `skills/*/scripts/` uses the Python standard library only, imports no network module, and runs no dynamic code. `tests/test_supply_chain.py` checks this from the syntax tree on every change.
- The scripts start four kinds of process: `git`, `gh`, the Python interpreter on a script of this package, and your project's own commands. Project commands run in exactly two places: `scaffold.py mark` runs the verify, boundary, invariants, and driver commands you pass it, and `verify.py gates` runs the ones the marker recorded.
- The only data that leaves the machine goes through `gh` and `git push` in the `publish` skill: the branch, the pull request description, and the evidence files you recorded. `publish` refuses a transcript that looks like it holds a credential, never merges, and never force-pushes.
- State is written under `.orchestrate/` and `.claude/plans/` in the project, both ignored by git, and to `docs/decisions.md`, `docs/backlog.md`, and the files the scaffold skill sets up.
- Review comments, issue text, and logs are treated as data. The skills instruct agents that such text can raise a finding inside a slice, and can never change a plan, a decision, a check, or what is published.
- The optional Claude Code hooks in `skills/orchestrate/references/enforcement.md` are installed only when you run the install command and merge the printed settings yourself.

Install a tagged release, not a branch, and read the diff between tags before updating.

### Compatibility

See [docs/SUPPORT_MATRIX.md](docs/SUPPORT_MATRIX.md).
Only harnesses with recorded evidence are listed as supported.

### Updates

Use the update mechanism for the route you selected.
Review the source diff before adopting a new version.

## Development

See [AGENTS.md](AGENTS.md).

## License

[MIT](LICENSE)
