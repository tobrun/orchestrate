# Publish contract

`publish.py start` exits 3 unless the project is scaffolded, the verify verdict is `pass`, the report's `candidate` is the hash of the current tree, `gh auth status` succeeds, and there is an `origin` remote.
A commit of the verified files keeps the hash; an edit changes it, and every later command refuses.

## Calling publish from another skill

Invoke the publish skill, with the target branch and the draft preference when they differ from the defaults, and read `.orchestrate/publish/result.json`.
After review feedback, verify the new candidate and invoke publish again; it updates the same pull request.
Never pass `--allow-incomplete` on your own judgment. It is for a person who wants an early draft with stated gaps.

## result.json

```json
{
  "schema": "orchestrate-publish-result/v1",
  "action": "opened",
  "url": "https://github.com/...",
  "number": 42,
  "draft": false,
  "branch": "zoom-to",
  "base": "main",
  "head": "4e1a...",
  "candidate": "9f2c...",
  "verdict": "pass",
  "evidence_branch": "orchestrate-evidence/zoom-to",
  "evidence_commit": "77b0...",
  "evidence": [{"id": 1, "kind": "screenshot", "claim": "...", "journey": "zoom-to-level"}],
  "reversibility": "two-way",
  "risk": [],
  "problems": []
}
```

- `action` is `opened` or `updated`.
- A nonempty `problems` means that the pull request exists but is not what was intended.

Publish does not merge, approve, request reviewers, add labels, close issues, or delete branches.
