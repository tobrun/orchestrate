# Evidence

Evidence is an observation of the real product that a reviewer can inspect and reproduce.
It has a claim, a method, a result, its conditions, and a boundary: what it does not show.
No mocked screen, no edited image, no output typed by hand. A passing unit test is not evidence here.

## Coverage

- At least one piece for each criterion in `.orchestrate/verify/task.md`. One capture may serve several.
- The states the change affects, not only the main path: empty, error, loading, and the edge the task names.
- For a fix or a visible change, the same state on the base, as `--before`.
- Each transition of the behavior model, when the plan drew one.

## Choosing the form

| The change is observable as | Capture |
|---|---|
| A screen or visual state | A screenshot from the harness's browser or device tool, or from the project's end-to-end runner |
| An interaction, animation, or sequence | A video of the run, with a GIF preview |
| A command-line program | A screenshot or recording of the real command in a terminal |
| An HTTP or service interface | A screenshot of a client with request and response from the running service, plus the transcript |
| A library | A screenshot of a small example that calls the public entry |
| Nothing | A transcript, with `--no-visual` and the reason |

Use the project's own tools, first its end-to-end runner.

## The product driver and journeys

When `publish.py start` printed a driver, take the journey of each feature the task cites from `docs/features.md`.
Run `<driver> <journey> --out <directory outside the project or under .orchestrate/publish/>`, and record its captures with `--journey <journey>`. Record its structured output as a `transcript` when the steps are the evidence.
A journey step that fails is a finding for the caller; do not capture around it.
When no journey covers a feature the change adds, say so under limits and pass `--no-journey` with the reason.

## Capturing well

- Capture the build of the verified code. Restart an old server.
- Use a fixed fixture and viewport, the same before and after. Crop to the subject; never retouch.
- GitHub shows a video only as a link, so give each one a `--preview`: a GIF when a converter such as ffmpeg is available, otherwise a still frame.
- Images and previews may have at most 10 MB, videos 100 MB.
- Save the complete, unedited output for a transcript.

The tool scans transcripts for common credential formats, but it cannot read images: check them for credentials, internal addresses, and customer or personal data. When there is any, capture again with a safe fixture.
If you changed a project file to get a capture, it shows other code: discard it.

`open` commits the captures to `orchestrate-evidence/<branch>`, outside the pull request diff. Everyone who can read the repository can see them.
