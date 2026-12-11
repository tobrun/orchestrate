# Evidence

Evidence is an observation of the change working, captured from the real product, that a reviewer can inspect and reproduce.
A description says the change works; evidence lets the reviewer see it without taking the author's word.

## What counts

Each piece of evidence is a claim, a method, a result, and a boundary.

| Part | Meaning |
|---|---|
| Claim | One acceptance criterion or behavior, in the task's words |
| Method | The exact command or steps, so anyone can produce it again |
| Result | The screenshot, recording, or transcript itself |
| Conditions | The build, data fixture, viewport, device, and environment it was captured under |
| Boundary | What it does not show: states, platforms, and paths not exercised |

The boundary is part of the evidence.
It keeps a narrow observation from reading as a broad assurance.

Evidence comes from exercising the product end to end, the way its user would.
A passing unit test is the verify skill's business; here the question is what a person would see.
Do not stage a result: no mocked screens, no edited images, no output typed by hand.

## Coverage

1. Read `.orchestrate/verify/task.md` and list the acceptance criteria.
2. Capture at least one piece of evidence per criterion. One capture may serve several criteria if it plainly shows each.
3. Capture the states the change affects, not only the happy path: empty, error, loading, and the edge the task names.
4. For a fix or a visible change, capture the same state on the base as well and pass it as `--before`. The pair shows the change; the after alone shows only a state.
5. If a criterion cannot be shown, say so in the description under limits. Never leave it out silently.

## Choosing the form

| The change is observable as | Capture | How |
|---|---|---|
| A screen or visual state | Screenshot | Drive the running app with the harness's browser or device tool, or the project's end-to-end test runner, and save the screenshot it produces |
| An interaction, animation, or sequence | Video, with a GIF preview | Record the end-to-end run. Most browser test runners record video; simulators and emulators have a record command |
| A command-line program | Screenshot or recording of the terminal session | Run the real command in a terminal and capture it, or render the session with a terminal recorder |
| An HTTP or service interface | Screenshot of a client showing request and response, plus the transcript | Call the running service, not a mock |
| A library with no interface of its own | Screenshot of an example or the end-to-end test run exercising the public entry | Prefer a small runnable example whose output a person can read |
| Nothing observable at all | Transcript, with `--no-visual` and the reason | A pure refactor, a build change. Say why nothing can be shown |

Prefer a recording when order or timing matters, and a screenshot when one state tells the story.
Use the tools the project already has before adding one.

## The product driver and journeys

A scaffolded project may record a product driver in its marker: one command that starts the built product, walks a named journey the way a user would, and returns structured output plus captures.
`docs/features.md` maps each feature to its journey.
`publish.py start` prints the driver when there is one.

1. Find the features the task statement cites and their journeys in `docs/features.md`.
2. Run `<driver> <journey> --out <directory outside the project or under .orchestrate/publish/>`.
3. Read its output: every step it reports must have passed. A journey that fails is a finding for the caller, not something to capture around.
4. Record the captures it wrote with `--journey <journey>`, and its structured output as a `transcript` when the steps themselves are the evidence.

A screenshot of the final state shows that the product can be in that state.
It does not show that the path to it works, which is what the journey records.
If the change adds a feature no journey covers, the slice should have added the journey; say so under limits and pass `--no-journey` with the reason.

## The behavior model

When the plan drew a state chart for the slice, the tool renders it under Evidence from the task statement.
Capture evidence for the transitions it shows, not only for the states: each arrow is a claim a reviewer can check against a recording or a journey step.
If the project's verification plan lists UI or end-to-end tests as adopted, use their runner to produce the capture, so the evidence and the gate exercise the same path.

## Capturing well

- Capture the build of the verified code, not a development server left over from earlier work. Restart it.
- Use a fixed fixture and a fixed viewport, and state both under conditions. Match them between before and after.
- Keep the frame on the subject: crop to the relevant region or annotate nothing at all. Never retouch.
- Keep a recording short: the interaction and its result, a few seconds each. Trim dead time before and after.
- GitHub shows an image or GIF inline in a description but shows a video from a repository only as a link. Give every video a `--preview`: a GIF of the same recording when a converter such as ffmpeg is available, otherwise a still frame.
- Images and previews may be at most 10 MB, videos 100 MB.
- For a transcript, save the complete, unedited output. The tool shows the last lines and links the rest.

## Before recording a capture

Open the file and look at it.

- It shows the claimed behavior, clearly enough that a reviewer needs no explanation.
- It shows no credential, token, internal address, customer data, or personal data. The tool scans transcripts for common credential formats; it cannot read images.
- It came from the verified code. If you changed any project file to get the capture, the capture is of different code: discard it.

If something must be redacted, capture again with a safe fixture; do not paint over it.

## Where evidence is stored

Captures are copied into `.orchestrate/publish/evidence/`, which git ignores, so they never alter the verified code.
On `open`, the tool commits them to a separate branch, `orchestrate-evidence/<branch>`, built directly from the files without touching the working tree, and the description links each file at that exact commit.
The pull request diff therefore contains no binary evidence, and the links cannot drift to a later capture.
Delete the evidence branch when the pull request branch is deleted, unless the project keeps evidence longer.

Anyone who can read the repository can see the evidence.
In a public repository that is everyone.
