# Evaluations

Selection and execution are evaluated separately, then end to end.

- `selection/` asks: does the agent load the skill for the right requests and skip it for the wrong ones?
- `execution/` asks: given explicit invocation, does the agent complete the workflow correctly?
- `runs/` holds recorded run results. It is gitignored except for evidence you deliberately commit.

Measure loading through a trace event or a read of `SKILL.md`, never through a mention in the final answer.
Report counts with their denominators, for example "9 of 10", not a bare rate.
A `null` outcome means not recorded. It is never a pass.
Keep credentials, customer data, and private paths out of committed evidence.
