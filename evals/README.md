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
uv run scripts/run_evals.py report <label> --against <earlier-label>  # compare two runs
```

Run the cases before and after any change to a skill's instructions, and compare the two reports.
A change that removes guidance is kept only when the outcomes hold.

Execution cases start from frozen projects under `fixtures/projects/`, changed by `fixtures/patches/`; each case's `setup` object says which.
A case with `after` continues in the project of an earlier case, and with `resume` in its session.
A case marked `"automated": false` states why and is recorded as not recorded.
`fixtures/bin/gh` and a local bare repository stand in for GitHub, so a run pushes and opens pull requests without leaving the machine.

Each check of an execution case is graded `pass`, `fail`, or `unknown` by a separate judge session that reads the finished project and the run's transcript and cannot change them.
A case passes only when every check passes; any `unknown` leaves it not recorded.
A selection case passes when the first package skill the agent loads is the expected one, or when it loads none and none was expected; the run is stopped at that point, and the agent has no tools that change anything.

Each case writes `runs/<label>/<case-id>/record.json`, with the model, harness version, a hash of `skills/`, cost, duration, and the graded checks, next to the raw trace and a condensed transcript.
Traces contain local paths; commit records, not traces.
The runs use the developer's own harness configuration, including personal instruction files, so compare runs from the same machine.
