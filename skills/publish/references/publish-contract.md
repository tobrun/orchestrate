# Publish contract

## Preconditions

`publish.py start` refuses, with exit code 3, unless all of these hold:

| Precondition | Established by |
|---|---|
| The project is scaffolded | `python3 .orchestrate/scaffold.py status` exits 0 |
| The change is verified | `.orchestrate/verify/report.json` has verdict `pass` |
| The verification describes this code | The report's `candidate` equals the content hash of the current tree |
| GitHub is reachable | `gh auth status` succeeds and the repository has an `origin` remote |

The content hash covers every tracked and untracked file that git does not ignore.
Committing the verified files does not change it; editing any of them does.
Every later command recomputes it, so code cannot change between verification and publication unnoticed.

## Calling publish from another skill

1. Run the verify skill on the final candidate and confirm the verdict is `pass`.
2. Invoke the publish skill. Pass the target branch and the draft preference if they differ from the defaults.
3. Read `.orchestrate/publish/result.json`.

Publish is the last step of a change, not a checkpoint inside it.
If review feedback leads to new commits, verify the new candidate and invoke publish again; it updates the same pull request with fresh evidence.

Do not pass `--allow-incomplete` on your own judgment.
It exists for a caller, usually a human, who has decided that an early draft with stated gaps is useful.

## result.json

```json
{
  "schema": "orchestrate-publish-result/v1",
  "action": "opened",
  "url": "https://github.com/acme/tilekit/pull/42",
  "number": 42,
  "draft": false,
  "branch": "zoom-to",
  "base": "main",
  "head": "4e1a...",
  "candidate": "9f2c...",
  "verdict": "pass",
  "evidence_branch": "orchestrate-evidence/zoom-to",
  "evidence_commit": "77b0...",
  "evidence": [
    {"id": 1, "kind": "screenshot", "claim": "Publishing zoom 30 results in render state zoom 22", "journey": "zoom-to-level"}
  ],
  "reversibility": "two-way",
  "risk": [],
  "problems": []
}
```

- `action` is `opened` or `updated`.
- `problems` is empty when the post-check passed. A nonempty list means the pull request exists but is not what was intended; the command exits 3.
- `reversibility` and `risk` repeat what the verify report recorded; a one-way change or a touched risk surface puts a merge-danger line at the top of the description.

Each `open` also appends a `publish` event to `.orchestrate/history/events.jsonl`.

## What publish does to the repository

| Action | Where |
|---|---|
| Creates a branch, when the candidate is on the default branch | Local and `origin` |
| Commits the verified files | The pull request branch |
| Pushes without force | `origin/<branch>` |
| Commits evidence files | `origin/orchestrate-evidence/<branch>` |
| Opens or updates one pull request | GitHub |

It does not merge, approve, request reviewers, add labels, close issues, or delete branches.
