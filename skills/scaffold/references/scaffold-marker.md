# Scaffold marker

Other skills need to know that scaffold has completed before they rely on the ledger, the contract, or the verify command.
The mechanism has two parts, both committed to the project.

- `.orchestrate/scaffold.json`: the marker, written only by the `mark` command after every gate passed.
- `.orchestrate/scaffold.py`: the vendored tool, so the check needs no installed skill.

## Checking from another skill

```bash
python3 .orchestrate/scaffold.py status
```

Exit 0 means scaffolded, and the output names the verify command.
Any other result, including a missing tool, means not scaffolded.
A skill that requires scaffold stops in that case and tells the user to run the scaffold skill first.

`status` does not trust the marker alone.
It revalidates the ledger, the discovery record, the contract, the verification plan, the feature map, and the AGENTS.md block, so a project that drifted after scaffolding reports the drift.
It also compares the vendored tool with the hash the marker recorded, so a copy that was edited after scaffolding is reported instead of trusted.
It does not rerun the verify command; run the command from the marker when you need current evidence.

## Marker format

```json
{
  "schema": "orchestrate-scaffold/v1",
  "skill_version": "0.5.0",
  "mode": "greenfield",
  "completed_on": "2026-12-11",
  "paths": {
    "ledger": "docs/decisions.md",
    "discovery": "docs/discovery.md",
    "architecture": "architecture.json",
    "architecture_doc": "docs/architecture.md",
    "verification_plan": "docs/verification.md",
    "agents": "AGENTS.md",
    "tool": ".orchestrate/scaffold.py",
    "features": "docs/features.md"
  },
  "commands": {
    "boundaries": "make boundaries",
    "boundaries_self_test": "make boundaries-self-test",
    "invariants": "make invariants",
    "verify": "make verify",
    "verify_quick": "make verify-quick",
    "driver": "npm run drive --"
  },
  "verify_budget_seconds": 300,
  "driver_parallel": 3,
  "tool_sha256": "5d0c..."
}
```

Read `commands.verify` to learn how to verify a change in this project.
`commands.invariants` is present only when the contract declares invariants, and `commands.driver` only when the project has a product driver; without one the marker carries `no_driver_reason` instead.
`commands.verify_quick` is present only when the project has a quick command: every check except the journeys. It never replaces `commands.verify` as the proof that a change is complete.
`verify_budget_seconds` is the longest the verify command may take, and `driver_parallel` is how many journeys may run at the same time, proved by `mark`.
Run a journey with `<commands.driver> <journey>`; the built journeys are listed in `docs/features.md`, and `<commands.driver> smoke` only starts the product.
`tool_sha256` is the hash of `.orchestrate/scaffold.py` as installed.
A marker written by an older version has none of these keys and stays valid.
Read `skill_version` to detect a project scaffolded by an older version of the conventions.

## Rules

- The marker is written last. An interrupted run leaves no marker, and its partial output is unverified.
- `mark` deletes an existing marker before it runs the gates, so a failed revision cannot leave a stale claim.
- Never create or edit the marker by hand.
- To adopt a newer version of the conventions, rerun the scaffold skill; it reinstalls the tool and marks again.
