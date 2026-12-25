# Overview

This repository publishes `orchestrate`, a package of six agent skills that take engineering work from an idea to small, verified pull requests, and learn from each run.
It installs as one plugin and works across harnesses that support the Agent Skills format.

## The idea

The main agent acts as an orchestrator instead of a coder.
It holds the plan and the conversation with the developer, and it does three jobs at once:

1. Get each slice built, itself when the slice is small and through a subagent otherwise, and have it reviewed by separate reviewers.
2. Keep the developer engaged while agents run, with code and questions worth their attention.
3. Separate important from urgent: anything that matters but can wait is logged, not chased.

Rules that matter are enforced by scripts, not by prose.
Each skill ships a standard-library Python script that validates state and refuses invalid steps, so the instructions can stay short and a weaker model still cannot skip a gate.

## The six skills

| Skill | Run by | What it does |
|---|---|---|
| `scaffold` | The developer, once per project | Interviews in depth, then sets up the decision ledger, the architecture contract with a custom boundary checker, a verification plan, `AGENTS.md`, and a marker other skills check. |
| `scope` | The developer, or `orchestrate` | Replaces plan mode. Explores read-only, writes a plan with every decision pre-selected, and revises it until the developer approves. |
| `orchestrate` | The developer, for every piece of work | Gets an approved plan from `scope`, implements it slice by slice, itself for a small two-way slice and through a subagent otherwise, and calls `verify` and `publish` for each slice. |
| `verify` | `orchestrate` | Runs the project's gates and independent reviewers against a change and returns one verdict: pass, fail, or incomplete. |
| `publish` | `orchestrate` | Opens a pull request whose description carries evidence, such as before and after screenshots, and the verification result. |
| `retro` | The developer, every few weeks | Reads the recorded run history, the backlog, and review comments, clusters what recurs, and proposes one fix per cluster: a check first, a decision second, prose last. |

## How work flows

```text
scaffold (once)
    |
request -> scope: explore, plan, approve
              |
           orchestrate: for each slice
              |-- the orchestrator or a subagent implements from a task statement
              |-- verify: gates + reviewers -> verdict
              |-- publish: evidence + pull request
              `-- findings that can wait -> backlog
                                |
every tool appends to the run history
                                |
retro (every few weeks): cluster what recurs -> proposals -> scope
```

A plan is one decision document.
Every decision has a default already chosen, with alternatives collapsed, so the developer approves it whole or changes single decisions.
Changing a decision keeps the ones above it and marks everything that rests on it for re-evaluation.

A slice is one pull request of at most 400 changed lines, tests not counted, with a few observable acceptance criteria.
Those criteria become the task statement for whoever implements the slice, the bar for the reviewers, and the claims the pull request's evidence must show.
Before the developer sees the plan, unless it is one small two-way slice with no decisions, a fresh subagent that reads only the slices challenges each criterion: could it pass while the feature is broken?
Each slice also says which files it touches, whether it can be undone once merged, and how.

The system is meant to get better with use.
Every tool appends what happened to `.orchestrate/history/events.jsonl`: verdicts, findings with their basis, repairs, friction that reviewers and subagents reported, corrections the developer made, and publications.
`orchestrate.py stats` turns that into numbers, and the retro skill turns recurring items into proposals, so a correction made twice becomes a check that makes a third impossible.

## State in a project

Skills never read each other's folders.
They communicate through files in the project they work on.

| Path | Owner | Holds |
|---|---|---|
| `docs/decisions.md` | `scaffold`, then `orchestrate` | The decision ledger: append-only entries with status, who decided, and what each depends on. |
| `docs/decisions-archive.md` | `scaffold.py archive` | The text of superseded and retired decisions, moved out of the ledger word for word. |
| `architecture.json` | `scaffold` | Modules, what each may depend on, and exceptions; enforced by the project's boundary checker. Also invariants beyond imports, the risk surfaces that force a full review, and the project's suppression markers. |
| `docs/features.md` | `scaffold`, then slices | The product as its user sees it: each feature and the journey the product driver runs to exercise it. |
| `docs/verification.md`, `docs/discovery.md` | `scaffold` | Which verification techniques are adopted, and what the interview settled or deferred. |
| `.orchestrate/scaffold.json` | `scaffold` | The marker. A project is scaffolded when `python3 .orchestrate/scaffold.py status` exits 0. |
| `.claude/plans/<slug>.md` | `scope` | The plan, with its approval status. Ignored by git. |
| `.orchestrate/work/` | `orchestrate` | Task statements per slice and the project-wide inbox of deferred findings. Ignored by git. |
| `.orchestrate/verify/` | `verify` | The run record, gate logs, reviewer results, and `report.json` with the verdict. Ignored by git. |
| `.orchestrate/publish/` | `publish` | Evidence, the description, and the result of opening the pull request. Ignored by git. |
| `docs/backlog.md` | `orchestrate` | Deferred findings, shipped inside the next slice's pull request. |
| `.orchestrate/history/events.jsonl` | every skill's tool | The append-only run history that `orchestrate.py stats` and the retro skill read. Ignored by git. |
| `.orchestrate/retro/` | `retro` | The collected input and the proposals of the current retro. Ignored by git. |

## Guarantees the scripts enforce

- No slice starts before the plan is approved, by the decider or by the developer, and scoping changes no project file.
- A slice is marked verified only by a pass verdict for the exact code in the tree, identified by a content hash.
- That verdict rests on one full run of the verify command on that code, also when the rounds before it ran a quick command and the journeys of the changed modules.
- No verification starts on a change of more than 1200 lines outside tests unless the developer accepted the size, and no new slice starts while the verify command is over its time budget.
- A slice is published only from that verified code, with at least one piece of evidence.
- Existing ledger decisions cannot be rewritten, and a contract change needs a new decision.
- A reviewer can block only on a stated basis: an acceptance criterion, an accepted decision, the contract, a regression, weakened evidence, or a security flaw. Everything else is advisory.
- Review scales with risk: one combined reviewer for a change of at most 80 lines that leaves the ledger and contract alone, one reviewer per question otherwise.
- A change that touches a declared risk surface, or that the plan marks one-way, gets separate reviewers and a security reviewer whatever its size, and its pull request says so at the top.
- An added suppression, skipped test, or comment excusing a shortcut is put in front of the reviewers by name.
- A plan is approved only after its acceptance criteria were challenged and every finding answered; a one-way slice needs a decision the developer made.
- The decider answers questions first, unless the developer turned it off. It never approves a plan with a one-way slice, it approves only the plan text that it read, and it allows one repair past the limit for each slice.
- Two slices that touch the same files cannot be in progress together unless one depends on the other.
- In a project with a product driver, a pull request names the journey its evidence came from, or says why none applies.
- The retro skill accepts a prose rule only with the reason no check could do the job, and never turns a single review comment into a project rule.
- `publish` never merges or force-pushes, and refuses authorship trailers the repository does not already use.

## Repository layout

| Path | Purpose |
|---|---|
| `skills/<name>/` | The only place skill content is edited: `SKILL.md`, `references/`, `assets/`, `scripts/`. |
| `release.json` | Single source of the package name, version, and skill list. |
| `plugin.json`, `.claude-plugin/`, `.agents/` | Generated wrappers. Never edited by hand. |
| `scripts/` | Repository tooling: `build_wrappers.py`, `validate.py`, `run_evals.py`. |
| `tests/` | Deterministic tests for every script and for the repository's structure. |
| `evals/` | Selection and execution cases, frozen fixture projects, and recorded runs. |
| `docs/` | Releasing, the support matrix, and this overview. |

## Checks

```bash
uv run scripts/validate.py --release           # structure of every skill
uv run scripts/build_wrappers.py --check       # wrappers match release.json
uv run python -m unittest discover -s tests    # script behavior
uv run scripts/run_evals.py run --label <name> # agent behavior
```

The evaluation runner starts a headless agent per case in a project built from a frozen fixture.
A stand-in `gh` and a local bare repository replace GitHub, so nothing leaves the machine.
A separate judge session grades each check as pass, fail, or unknown from the finished project and the transcript.
`run_evals.py report <label> --against <earlier>` compares two runs, which is how a change to a skill's instructions is accepted or rejected.

## Current state

The package is at version 0.1.0 and is not yet released.
The first recorded baseline passed 7 of 14 graded execution cases and 23 of 25 selection cases.
Its main finding was that reviewers blocked sound changes on requirements the task never set, which led to the blocking-basis rule and risk-scaled review described above.
Three execution cases are not automated yet: the scaffold interview, resuming from review comments, and stale evidence.
Publishing has only been exercised against the stand-in, not against GitHub itself.
