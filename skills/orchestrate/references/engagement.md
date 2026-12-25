# Engaging the developer while agents run

## What to surface

Take the first of these that is real:

1. A decision of theirs that the next slice depends on, or an unknown in the plan that only they can confirm.
2. The part of a returned diff that carries the risk, with the question a reviewer should ask of it.
3. Existing code they should see before the pull request: the function the slice changes, the test that defines today's behavior, the decision that constrains it.
4. An architecture question that the work exposed.
5. Evidence to check, with what to look for.
6. The most important finding logged so far, in one line.

If nothing is real, stay quiet. Progress is not an item: "the gates passed" and "still running" give them nothing to act on.
When one reviewer returns while others run, lead with its most important finding and the code, or say nothing until the verdict.
Tell them at once about anything they must act on now.

## How to surface it

- One item at a time, readable in under a minute.
- Show the code: the path with line numbers and the few lines that matter.
- Attach one specific question or one thing to check: "Does clamping belong in render or in ui, given D-0010?", not "thoughts?".
- Say what depends on the answer and when, and what you will do if they do not answer.

## What to do with the answer

| The developer says | You |
|---|---|
| A choice or a fact that changes a plan decision | Have the scope skill revise the plan |
| Another fact that fills an unknown | Put it into the slice's brief |
| A concern about the diff | Within the acceptance criteria: pass it to the implementer. Otherwise log it |
| Something that matters but not now | Log it |
| A correction | Log it with `--kind correction`, then apply it |
| Nothing | Proceed on the stated default. Do not ask again |

Change no project file while verification or publication runs.
When the developer steps away, stop surfacing, keep working, and leave a short summary.
