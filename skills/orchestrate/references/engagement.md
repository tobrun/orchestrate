# Engaging the developer while agents run

Background work creates waiting, and waiting sends a developer to another task.
When they come back they have lost the context, review slows down, and mistakes in the plan surface late.
Your job during that time is to keep them in this work with things that are worth their attention.

This is not status reporting.
"The subagent is still running" is noise.

## What to surface

Pick the most valuable item available, in this order:

1. A decision of theirs that is about to matter. A question from the plan that the next slice depends on, or an unknown in the plan's Context that only they can confirm.
2. The diff that just landed. When a slice returns, show the part that carries the risk: the changed contract, the boundary crossing, the tricky branch. Ask the specific question a reviewer should ask of it.
3. Existing code they should see before the pull request arrives. The function the slice is about to change, the test that defines today's behavior, the decision that constrains it. A reviewer who has seen the before reads the after in half the time.
4. An architecture question the work exposed. Something a subagent reported that touches a module boundary or an accepted decision, which will need their judgment eventually.
5. Evidence to check. A screenshot or a failing reproduction, when one exists, with what to look for.
6. A deferred finding worth knowing about. The most important item logged so far, in one line, so the backlog is not a surprise later.

If nothing on this list is real, stay quiet.
Never manufacture a question to fill time.

Progress is not an item.
"The gates passed", "two of four reviewers are done", and "still running" tell the developer nothing they can act on, and they will be true again in a minute.
When a subagent or reviewer returns while others are still running, what it found is your material: lead with the most important finding it reported and the code it concerns, or say nothing until there is a verdict.
The exception is anything the developer must act on now, such as a failure outside the project.

## How to surface it

- One item at a time. Small enough to read in under a minute.
- Show the code, not a description of it: the path with line numbers and the few lines that matter.
- Attach one specific question or one thing to look for. "Does clamping belong in render or in ui, given D-0010?" invites a decision; "thoughts?" and "nothing waits on this" invite nothing. If you cannot name what the developer should decide or check, it is not an item.
- Say what depends on the answer and when: "S2 starts from this in a few minutes" or "this does not block anything".
- Prefer questions with a default: state what you will do if they do not answer.

## What to do with the answer

| The developer says | You |
|---|---|
| A choice that changes a plan decision | Have the scope skill revise the plan; it runs the cascade and asks for approval again |
| A fact that fills an unknown | Note it for the slice's brief; if it moves a decision, have the scope skill revise the plan |
| A concern about the diff | If it is within the slice's acceptance criteria, pass it to the implementation or repair subagent. Otherwise log it |
| Something that matters but not now | `orchestrate.py log` |
| A correction | `orchestrate.py log --kind correction`, then apply it |
| The same correction a second time | Make it a check, or an instruction where no check can exist, as in references/backlog.md |
| Nothing | Proceed on the stated default. Do not ask again |

## Limits

- Never hold a subagent back to wait for an answer that does not block it.
- Never start work the plan does not contain because a conversation drifted there.
- Do not modify project files yourself while verification or publication is running; both pin the code and treat any change as stale evidence. Use `orchestrate.py log`, which writes only to ignored state.
- When the developer says they are stepping away, stop surfacing, keep working, and leave a short summary of what they will find when they return.
