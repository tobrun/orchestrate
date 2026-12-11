# The product driver and the feature map

Two artifacts make "it works" something an agent can show and a reviewer can check.

- The product driver: one command that starts the built product, walks a named journey the way a user would, and reports what happened.
- The feature map, `docs/features.md`: the product from the user's point of view, one row per feature, each with the journey that exercises it.

Without them, every reviewer and every pull request improvises its own way of driving the product, and the evidence is a picture of a final state with no record of the path to it.

## The feature map

Write `docs/features.md` from assets/features.md.

- A feature is something a user can do, named the way the user would name it: "Zoom to a level", not "ZoomController".
- Take the features from the critical user journeys settled in discovery. Start with those; the map grows with the product.
- One journey per feature, named in lowercase with dashes: `zoom-to-level`.
- The third column says what the user can do, in a sentence. It is the vocabulary plans and reviews use.

Plans cite features by name in each slice's `Features` field, and a slice that adds a feature adds its row and its journey in the same pull request.

## The driver

Build it in the project, in the project's own toolchain, outside the product source roots, for example `tools/driver/`.
It is project code: reviewed, tested, and run by the verify command.

The contract every skill relies on:

| Invocation | Behavior |
|---|---|
| `<driver> --list` | Prints every journey name, one per line, and exits 0 |
| `<driver> <journey> [--out DIR]` | Builds or starts the product as a user would get it, walks the journey, writes captures into `DIR`, prints one JSON object, and exits 0 only if every step passed |

The JSON it prints:

```json
{
  "journey": "zoom-to-level",
  "status": "passed",
  "steps": [
    {"name": "open the map", "status": "passed", "capture": "01-open.png"},
    {"name": "zoom to 30", "status": "passed", "observed": "render state zoom 22", "capture": "02-zoomed.png"}
  ],
  "captures": ["01-open.png", "02-zoomed.png"]
}
```

Requirements:

1. Drive the real product through its real surface: the browser for a web application, the terminal for a command-line tool, the public entry for a library, the network for a service. No mocks of the product itself.
2. Record every step, not only the last. A step has a name a person understands, a status, and what was observed.
3. Fail loudly. A step that cannot run is `failed`, the journey is `failed`, and the exit code is non-zero.
4. Be deterministic: fixed fixtures, fixed viewport, no dependence on the clock or the network beyond the product itself.
5. Start from a clean state and leave nothing running.
6. Write only into `--out`, so a journey can run while the verify and publish skills have the code pinned.

What the surface means per kind of product:

| Product | The driver uses |
|---|---|
| Web application | The project's end-to-end test runner in headed or recording mode |
| Command-line tool | A pseudo-terminal session against the built binary, with the session captured |
| Library | A small runnable example per journey, against the built package, with its output captured |
| Service | Real requests against a locally started instance, with requests and responses captured |
| Mobile or desktop application | The platform's simulator or automation tool, with its recorder |

## Wiring

- The verify command runs every journey, so a broken journey fails the gate like a broken test.
- `scaffold.py mark --driver "<command>"` runs `<command> --list` and refuses when a journey in `docs/features.md` is missing from it.
- The marker records the command; the verify skill's spec reviewer and the publish skill read it from there.

## When there is no driver

Some products cannot be driven end to end from a command: hardware in the loop, a deployment only a third party can run.
Pass `--no-driver "<reason>"` to `mark` instead.
The marker records the reason, evidence falls back to what the harness can capture by hand, and the reason belongs in the delivery report as a gap.
A library or a command-line tool is not such a case: both have a surface a driver can exercise.
