# orchestrate

Modern day agentic orchestration, packaged as a portable [Agent Skill](https://agentskills.io/specification).

> Status: early. No harness support is claimed until a run is recorded in the support matrix.

## Skills

| Skill | What it does |
|---|---|
| `scaffold` | Interviews you in depth to surface blind spots, then sets up a new or existing project with a decision ledger, an architecture contract enforced by a custom static boundary checker, a verification plan, an AGENTS.md, and a marker other skills check. Run it first. |
| `orchestrate` | The skill you invoke for every piece of work. Gets an approved plan from `scope`, drives subagents to implement each slice as a small pull request, and uses `verify` and `publish` under the hood. Keeps you engaged while agents run and logs what can wait to `docs/backlog.md`. |
| `scope` | Plans before any code changes, like a plan mode: explores read-only, then writes `.claude/plans/<slug>.md` with context, every decision pre-selected with a default, and small pull-request slices. Revises with you until you approve. Used by `orchestrate`, and usable on its own. |
| `verify` | Checks a change after it is generated: runs the project's gates as subprocesses and independent reviewer subagents, and returns one verdict (pass, fail, incomplete) in `.orchestrate/verify/report.json`. Usually called by another skill. Requires `scaffold`. |
| `publish` | Opens a GitHub pull request for a change that `verify` passed, with a full description and verifiable evidence: a screenshot or video of the change working end to end, bound to the exact commit. Usually called by another skill. Requires `scaffold` and `verify`. |

A project is scaffolded when `python3 .orchestrate/scaffold.py status` exits 0 in its root.

## Install

Choose one route for each harness.
If you previously installed this workflow another way, inspect duplicate entries before adding another copy.

### Cross-harness installer

```bash
npx skills add tobrun/orchestrate@v0.1.0 \
  --skill scaffold --skill orchestrate --skill scope --skill verify --skill publish \
  -a claude-code -a codex -a cursor
```

### GitHub CLI

```bash
gh skill preview tobrun/orchestrate orchestrate@v0.1.0
gh skill install tobrun/orchestrate orchestrate@v0.1.0 \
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

`scaffold`, `verify`, and `publish` need Python 3.9 or newer and git, on the machine and in the scaffolded project's CI.
`publish` also needs an authenticated GitHub CLI (`gh`).
`orchestrate` needs the same, plus a harness that can run subagents for full effect.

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
