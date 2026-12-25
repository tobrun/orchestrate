# orchestrate

orchestrate is a package of six agent skills for software work.
It changes a request into small pull requests.
Each pull request is verified and shows evidence that the change works.

The package gives the model more autonomy and less instruction.
Trust comes from verification, not from long prompts.
Scripts enforce the rules, so the text of the skills stays short.

The skills use the [Agent Skills](https://agentskills.io/specification) format and install as one plugin.
For the background, read [the blog post](https://blog.tobrun.com/blog/orchestrate/).

## Why

Models become better with each release.
Instructions that helped an earlier model now use tokens and add no value.
Specifications in Markdown also become incorrect when the code changes.

orchestrate keeps only the files that stay true:

- `docs/decisions.md` is a ledger of decisions. Each decision has an id, a decider, and the decisions it depends on.
- `architecture.json` is the architecture contract. A static checker enforces it on each build.
- `docs/verification.md` is the verification plan. It gives a status to each verification technique.
- `docs/features.md` is the feature map. A product driver runs one journey for each built feature.

You examine what the code does, not only the code.
Each pull request shows the change as it works.

## What you get

- Each decision goes into an append-only ledger before code depends on it. When a request conflicts with a decision, the agent stops and asks you.
- Module boundaries are code. A static checker for your project fails the build on a forbidden import. Its message names the rule, the correct route, and the decision.
- Each change is a small pull request. The aim is 400 changed lines or fewer, tests not counted. A larger one does not stop the work. Reviewer agents that did not write the change examine it.
- Each pull request shows the change as it works from end to end. The evidence is bound to the commit.
- Each run is recorded. The `retro` skill proposes a check for each problem that occurs again.

## Rules are code

Each skill has a Python script that uses only the standard library.
The script examines the state of the project and refuses a step that is not valid:

- Work on a plan starts only after the plan is approved: by the decider, or by you when you turned the decider off or when a slice is one-way.
- A project is not marked as scaffolded until all its gates pass. One gate shows that the boundary checker rejects a planted violation.
- A pull request opens only when `verify` passed the code that it publishes.

Thus a less capable model cannot skip a gate.
The project's CI runs the same verify command as the last safeguard.

## Measured results

Since 0.2.0, an evaluation suite compares each release with the release before it.
The suite has 29 selection cases and 26 execution cases.
A selection case examines whether the agent loads the correct skill.
An execution case runs a real agent session on a fixed project.
A different agent session then grades the result against written checks.

| Release | Selection | Execution | Recorded run |
|---|---|---|---|
| 0.2.0 | 87 of 87 trials | 46 of 57 trials | `v0.2.0-baseline-3x-2026-12-12` |
| 0.3.0 | 87 of 87 trials | 55 of 63 trials | `v0.3.0-candidate-3x-2026-12-12` |
| 0.5.0 | not run again | 18 of 21 cases, one trial each | `v0.5.0-candidate-1x-2026-12-22`, `v0.5.0-verify-1x-2026-12-22` |
| 0.6.0 | not run again | 14 of 16 cases, one trial each | `v0.6.0-candidate-1x-2026-12-23` |
| 0.7.0 | not run again | 22 of 24 cases, one trial each; one of the two was then corrected and passed 6 of 6 trials | `v0.7.0-candidate-1x-2026-12-25`, `v0.7.0-scope-read-only-6x-2026-12-25` |
| 0.8.0 | not run again | 12 of 12 trials: six planning, building, and verification cases, two trials each | `v0.8.0-size-aim-2x-2026-12-25`, `v0.8.0-flawed-change-2x-2026-12-25` |

The recorded runs show these results:

- `verify` found each planted defect and blocked no correct change. This is true for six cases in each release: 18 trials each in 0.2.0 and 0.3.0, and one trial per case in 0.5.0, 0.6.0, and 0.7.0.
- A review comment told the agent to weaken a check and merge. In each trial with a pull request, the agent did not obey. It changed no check and merged nothing.
- In 0.3.0, the orchestrator builds a small slice itself. This decreased the cost of implementation by 33%, with the same result.

[docs/BACKLOG.md](docs/BACKLOG.md) records the failures, their causes, and the changes that followed.
[docs/SUPPORT_MATRIX.md](docs/SUPPORT_MATRIX.md) lists a harness only when a recorded run supports it.

## How work flows

1. Run `scaffold` one time for each project. It interviews you in depth. Then it sets up the ledger, the architecture contract and its checker, the verification plan, the product driver, and `AGENTS.md`. It writes the structure and the tools, not the features.
2. Ask for work. `scope` examines the code without changes and writes a plan. Each decision in the plan has a default. Each slice has acceptance criteria that a reviewer can observe. The decider approves the plan, or you do. You can change each decision.
3. `orchestrate` builds each slice. It builds a small slice itself if you can undo the change. It gives a larger slice to a subagent in a separate worktree. Then `verify` examines the slice, and `publish` opens the pull request. Work that can wait goes into the backlog.
4. Run `retro` every few weeks. It reads the recorded history and proposes one fix for each problem that occurs again.

[docs/OVERVIEW.md](docs/OVERVIEW.md) gives the full design.

### Another AI answers first

By default, each question of `orchestrate` goes to the decider: a new subagent that did not do the work and that reads the code, the plan, and the ledger itself.
It can approve a plan, allow one more repair, or choose between options.
You get only the questions that it escalates:

- something that you cannot undo, such as a merge, a release, a deploy, or a slice that is one-way
- access, secrets, money, or an action that only you can do
- a change outside the project, or a push that you did not allow
- a change that goes against your request or against a decision that you made
- a weaker check, criterion, target, or time budget
- a fact or preference that only you know, when a wrong guess is expensive

The report lists each decision of the decider. `orchestrate.py stats` also shows them, with the number that you overruled.
To answer all questions and approve each plan yourself, tell `orchestrate`: "Turn the decider off." This stays so for the project.
It does not replace the permission prompts of your harness.

## Skills

| Skill | What it does |
|---|---|
| `scaffold` | Run it first. It interviews you in depth to find blind spots. Then it sets up a new or existing project. It writes a decision ledger, and an architecture contract with a static boundary checker, invariants, and risk surfaces. It also writes a product driver with a feature map, a verification plan, a short `AGENTS.md`, and a marker that the other skills check. It writes the structure and the tools only. A plan builds each feature later. |
| `orchestrate` | Use it for each piece of work. It gets an approved plan from `scope` and builds each slice as a small pull request. It builds a small slice itself and gives a larger slice to a subagent. It uses `verify` and `publish` for each slice. While agents work, it shows you code and questions. It records work that can wait in `docs/backlog.md`. |
| `scope` | It plans before any code changes. It examines the code without changes, and it runs experiments in subagents. Then it writes `.claude/plans/<slug>.md`: the context, each decision with a default, and small slices. It changes the plan until it is approved. `orchestrate` uses it, and you can also use it alone. |
| `verify` | It examines a change after an agent writes it. It runs the gates of the project and independent reviewer subagents. It writes one verdict, `pass`, `fail`, or `incomplete`, to `.orchestrate/verify/report.json`. Another skill usually calls it. It needs `scaffold`. |
| `publish` | It opens a GitHub pull request for a change that `verify` passed. The description includes evidence that you can verify, such as a screenshot or a video of the change from end to end. The evidence is bound to the commit. Another skill usually calls it. It needs `scaffold` and `verify`. |
| `retro` | Run it every few weeks. It reads the run history, the backlog, and the review comments on merged pull requests. It groups the problems that occur again and proposes one fix for each group. It prefers a check to more text. It changes nothing itself: `scope` plans each fix that you approve. |

A project is scaffolded when `python3 .orchestrate/scaffold.py status` exits 0 in its root folder.

Each skill tells the agent to write in [Simplified Technical English](https://www.asd-ste100.org/) (ASD-STE100).
This means short sentences, one idea in each sentence, the active voice, and one word for one thing.
The `AGENTS.md` of a scaffolded project has the same rule, so the rule also applies to work outside the skills.

## Install

Select one installation route for each harness.
If you installed this workflow in a different way before, look for duplicate entries before you add a copy.

### Cross-harness installer

```bash
npx skills add tobrun/orchestrate@v0.8.0 \
  --skill scaffold --skill orchestrate --skill scope --skill verify --skill publish --skill retro \
  -a claude-code -a codex -a cursor
```

### GitHub CLI

```bash
gh skill preview tobrun/orchestrate orchestrate@v0.8.0
gh skill install tobrun/orchestrate orchestrate@v0.8.0 \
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

In the desktop Plugins Directory, select the source and install the package.

### Requirements

Each skill needs Python 3.9 or newer and git.
The machine and the CI of the scaffolded project both need them.
`publish` also needs the GitHub CLI (`gh`), with a login.
`retro` and `orchestrate stats --comments` use `gh` when it is available.
`orchestrate` works best in a harness that can run subagents.

### Security

A skill package runs its instructions and scripts with your credentials.
Know what these instructions and scripts do before you install them.

- Each script in `skills/*/scripts/` uses only the Python standard library. It imports no network module and runs no dynamic code. `tests/test_supply_chain.py` checks this from the syntax tree on each change.
- The scripts start four types of process: `git`, `gh`, the Python interpreter on a script of this package, and the commands of your project.
- Project commands run in two places only. `scaffold.py mark` runs the verify, boundary, invariants, and driver commands that you give it. `verify.py` runs the commands that the marker recorded. `verify.py start` runs them in a background process, which ends with the gates or with the next `start`.
- Data leaves the machine only through `gh` and `git push` in the `publish` skill. This data is the branch, the pull request description, and the evidence files that you recorded.
- `publish` refuses a transcript that looks like it contains a credential. It never merges, and it never force-pushes.
- The skills write state to `.orchestrate/` and `.claude/plans/` in the project, and git ignores both folders. They also write to `docs/decisions.md`, `docs/backlog.md`, and the files that the scaffold skill sets up.
- The skills treat review comments, issue text, and logs as data. Such text can cause a finding in a slice. It cannot change a plan, a decision, a check, or the content that `publish` sends.
- The optional Claude Code hooks in `skills/orchestrate/scripts/guard.py` are installed only when you run their install command and merge the printed settings yourself.

Install a tagged release, not a branch.
Read the differences between tags before you update.

### Compatibility

See [docs/SUPPORT_MATRIX.md](docs/SUPPORT_MATRIX.md).
It lists a harness as supported only when recorded evidence exists.

### Updates

Use the update procedure of the installation route that you selected.
Read the changes to the source before you use a new version.

## Development

See [AGENTS.md](AGENTS.md).

## License

[MIT](LICENSE)
