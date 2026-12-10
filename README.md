# orchestrate

Modern day agentic orchestration, packaged as a portable [Agent Skill](https://agentskills.io/specification).

> Status: scaffold. The workflow is not defined yet and no harness support is claimed.

## Install

Choose one route for each harness.
If you previously installed this workflow another way, inspect duplicate entries before adding another copy.

### Cross-harness installer

```bash
npx skills add tobrun/orchestrate@v0.1.0 \
  --skill orchestrate \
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

TODO: State runtime and service requirements once the workflow is defined.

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
