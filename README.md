# orchestrate

Modern day agentic orchestration, packaged as a portable [Agent Skill](https://agentskills.io/specification).

> Status: early. No harness support is claimed until a run is recorded in the support matrix.

## Skills

| Skill | What it does |
|---|---|
| `scaffold` | Interviews you in depth to surface blind spots, then sets up a new or existing project with a decision ledger, an architecture contract enforced by a custom static boundary checker, project invariants and risk surfaces, a product driver with a feature map, a verification plan, a short AGENTS.md, and a marker other skills check. Run it first. |
| `orchestrate` | The skill you invoke for every piece of work. Gets an approved plan from `scope`, implements each slice as a small pull request, itself when the slice is small and through a subagent otherwise, and uses `verify` and `publish` under the hood. Keeps you engaged while agents run and logs what can wait to `docs/backlog.md`. |
| `scope` | Plans before any code changes, like a plan mode: explores read-only, then writes `.claude/plans/<slug>.md` with context, every decision pre-selected with a default, and small pull-request slices. Revises with you until you approve. Used by `orchestrate`, and usable on its own. |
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
