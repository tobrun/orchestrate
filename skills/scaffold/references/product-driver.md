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
- The status is `planned` or `built`. A feature is `built` only when the product does it and its journey passes.
- The last column says what the user can do, in a sentence. It is the vocabulary plans and reviews use.

Scaffold builds no features.
In a greenfield project every row starts `planned`, and `mark` refuses a `built` one.
In a brownfield project the features the product already has are `built`.

Plans cite features by name in each slice's `Features` field.
The slice that builds a feature adds its journey to the driver and sets its row to `built` in the same pull request.
A slice that adds a feature nobody planned adds its row too.

## The driver

Build it in the project, in the project's own toolchain, outside the product source roots, for example `tools/driver/`.
It is project code: reviewed, tested, and run by the verify command.

The contract every skill relies on:

| Invocation | Behavior |
|---|---|
| `<driver> --list` | Prints `smoke` and every built journey, one per line, and exits 0. It does not print a planned journey. |
| `<driver> <journey> [--out DIR]` | Builds or starts the product as a user would get it, walks the journey, writes captures into `DIR`, prints one JSON object, and exits 0 only if every step passed |
| `<driver> smoke [--out DIR]` | Starts the product from a clean state, confirms it is up, and stops it. It checks no feature. |

`smoke` is the only journey a driver has at greenfield scaffold time.
It proves the driver can build, start, and stop the product before any feature exists.
For a web application it opens the empty page, for a service it waits for the process to accept a connection, and for a library it loads each public entry.
`mark` runs it and refuses the project when it does not pass.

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
7. Own what it starts. Use a free port and a device or instance of its own, not a fixed one that another process can hold. Several journeys can then run at the same time; `mark --driver-parallel N` proves it with N `smoke` runs at once, and without that proof the verify skill runs one at a time.
8. Fail fast. Give each wait a short limit that fits a healthy machine, and make the limit a setting. A boot that waits five minutes before it fails costs five minutes in every review that meets it.
9. Make "clean state" mean the product's state: clear the product's data. Do not erase and boot a whole device or machine for each run when a clean product on a warm device shows the same thing. When a journey does need a fresh device, start it from a saved snapshot and not from a cold boot.

What the surface means per kind of product:

| Product | The driver uses |
|---|---|
| Web application | The project's end-to-end test runner in headed or recording mode |
| Command-line tool | A pseudo-terminal session against the built binary, with the session captured |
| Library | A small runnable example per journey, against the built package, with its output captured |
| Service | Real requests against a locally started instance, with requests and responses captured |
| Mobile or desktop application | The platform's simulator or automation tool, with its recorder |

## Tests of the driver

The driver is project code, so it has tests, and they run in the verify command with every change.
Keep them fast, or every verification and every repair pays for them.

- Test the driver's logic in process: parsing, step order, the decisions on what was observed. Give it a fake of the platform tool as an object or a function, not as a second program.
- Start a real process, a real device, or a real port only in a journey. A test that binds a fixed port collides with a journey that runs at the same time.
- A test of one step runs that step, not the whole journey before it.
- Each test that waits has a time limit, so a broken wait fails in seconds.

## Wiring

- The verify command runs `smoke` and every built journey, so a broken journey fails the gate like a broken test. It builds the product one time and runs the journeys at the same time, on as many instances as the machine can hold. Journeys that run one after the other make the verify command slower with every feature.
- Give the project a second command, for example `make verify-quick`, with every check of the verify command except the journeys, and pass it to `mark --verify-quick`. Each module then lists under `journeys` in `architecture.json` the journeys that exercise it. A verification round runs the quick command and the journeys of the changed modules, and the full verify command runs one time before the change passes.
- A slice that adds a journey adds its name to each module that the journey exercises. `scaffold.py check` refuses a built journey that no module lists. When you are not sure whether a journey exercises a module, list it.
- `scaffold.py mark --driver "<command>"` runs `<command> --list` and refuses when `smoke` or a built journey is missing from it, or when it lists a planned journey. Then it runs `<command> smoke`.
- The marker records the command; the verify skill's spec reviewer and the publish skill read it from there.

## When there is no driver

Some products cannot be driven end to end from a command: hardware in the loop, a deployment only a third party can run.
Pass `--no-driver "<reason>"` to `mark` instead.
The marker records the reason, evidence falls back to what the harness can capture by hand, and the reason belongs in the delivery report as a gap.
A library or a command-line tool is not such a case: both have a surface a driver can exercise.
