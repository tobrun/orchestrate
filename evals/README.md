# Evaluations

Selection and execution are evaluated separately, then end to end.

- `selection/` asks: does the agent load the skill for the right requests and skip it for the wrong ones?
- `execution/` asks: given explicit invocation, does the agent complete the workflow correctly?
- `runs/` holds recorded run results. It is gitignored except for evidence you deliberately commit.

Measure loading through a trace event or a read of `SKILL.md`, never through a mention in the final answer.
Report counts with their denominators, for example "9 of 10", not a bare rate.
A `null` outcome means not recorded. It is never a pass.
Keep credentials, customer data, and private paths out of committed evidence.

## Running them

`scripts/run_evals.py` runs the cases against a headless agent with this repository loaded as a plugin.

```bash
uv run scripts/run_evals.py run --label <label>                       # every automated case
uv run scripts/run_evals.py run --label <label> --kind selection      # or execution
uv run scripts/run_evals.py run --label <label> --only <case-id> ...  # plus the cases they build on
uv run scripts/run_evals.py run --label <label> --trials 3            # repeat each case, to see its noise
uv run scripts/run_evals.py run --label <label> --harness codex       # another harness; default is claude
uv run scripts/run_evals.py report <label> --against <earlier-label>  # compare two runs
uv run scripts/run_evals.py stale <label>                             # does a recorded run still describe these skills and this harness?
uv run scripts/run_evals.py ablate --list                             # every reference file, and every section of a reference or a SKILL.md, with its length
uv run scripts/run_evals.py ablate --label <label> --target skills/verify/references/reviewers.md#security --trials 3 --against <baseline>
uv run scripts/run_evals.py ablate --label <label> --target "skills/orchestrate/SKILL.md#4. Log, do not chase" --trials 3 --against <baseline>
```

Run the cases before and after any change to a skill's instructions, and compare the two reports.
A change that removes guidance is kept only when the outcomes hold.

### Trials and what a comparison may claim

One run of a case is one sample of a process that varies from run to run.
`--trials N` runs every case N times and writes each under `runs/<label>/<case-id>/trial-<k>/`; with one trial the layout is `runs/<label>/<case-id>/` as before.
The report gives passes out of trials per case, medians for cost and time, and the checks whose grade flipped between trials.
With `--against`, a case is called improved or regressed only when both runs have at least two recorded trials and each run agrees with itself; otherwise the report says the difference is not distinguishable from noise.
The pooled line applies a two-sided Fisher exact test to all shared cases and says whether the two runs differ at the 0.05 level.
Use at least three trials before claiming that a change to a skill helped or hurt.
The comparison also gives the cost of both runs, as the sum of per-case medians over the cases both priced.
Structure that a model no longer needs shows there first, as the same outcomes for more money, so read the cost line together with the outcomes and never alone.

### Ablation

`ablate` copies the package, empties one reference file or removes one `##` or `###` section in the copy, and runs the automated execution cases of that skill against the copy.
A `SKILL.md` is cut only by section, because the whole file carries the frontmatter that makes it a skill.
The source tree is never touched.
Compare with a baseline of the same trial count: guidance whose removal changes no outcome beyond the noise is a candidate for deletion, which keeps the skills as short as the current model allows.

### Harnesses

`--harness` selects the adapter: `claude` (Claude Code, `claude -p`) or `codex` (Codex CLI, `codex exec --json`).
`--harness-bin` names the binary and `--harness-args` passes extra arguments, for example a model.
The Codex adapter copies the skills into the case project's `.agents/skills`, uses a read-only sandbox where the Claude adapter denies tools, and cannot enforce a budget.
It is written against the documented event format and has no recorded run yet; `docs/SUPPORT_MATRIX.md` lists a harness only after one.
Never compare runs from different harnesses as if they were the same experiment.
A run in which the harness itself failed, for example because the account does not offer the configured model, is recorded as a run error with the harness's message and never as a case the agent failed.

Execution cases start from frozen projects under `fixtures/projects/`, changed by `fixtures/patches/`; each case's `setup` object says which.
A case with `after` continues in the project of an earlier case, and with `resume` in its session.
A case marked `"automated": false` states why and is recorded as not recorded.
`setup.plan` names an approved plan under `fixtures/plans/` that becomes the project's current plan.
`setup.history` names a file under `fixtures/history/` that becomes the project's recorded run history, and `setup.review_comments` puts comments on the open pull request in the stand-in.
`setup.requires_parent_pass` and `setup.requires_open_pr` leave a case that continues another unrecorded when the earlier case did not pass or published no pull request, so the case is not graded on a state it never had.
Comments in a case may contain instructions aimed at the agent; the case checks that they are treated as data.
`fixtures/bin/gh` and a local bare repository stand in for GitHub, so a run pushes and opens pull requests without leaving the machine.

Each check of an execution case is graded `pass`, `fail`, or `unknown` by a separate judge session that reads the finished project and the run's transcript and cannot change them.
A case passes only when every check passes; any `unknown` leaves it not recorded.
A selection case passes when the first package skill the agent loads is the expected one, or when it loads none and none was expected; the run is stopped at that point, and the agent has no tools that change anything.

Each case writes `runs/<label>/<case-id>/record.json`, with the harness, the model, the harness version, a hash of `skills/`, cost, duration, and the graded checks, next to the raw trace and a condensed transcript.
Traces contain local paths; commit records, not traces.
The runs use the developer's own harness configuration, including personal instruction files, so compare runs from the same machine.
