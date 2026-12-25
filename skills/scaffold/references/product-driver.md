# The product driver and the feature map

## The feature map

- A feature is something a user can do, in the user's words: "Zoom to a level", not "ZoomController".
- One journey for each feature, in lowercase with dashes: `zoom-to-level`.
- It is `built` only when the product does it and its journey passes.

## The driver

Build it in the project's own toolchain, outside the source roots, for example in `tools/driver/`.

| Invocation | Behavior |
|---|---|
| `<driver> --list` | Prints `smoke` and every built journey, one for each line. Never a planned one |
| `<driver> <journey> [--out DIR]` | Starts the product as a user would get it, walks the journey, writes captures into `DIR`, prints one JSON object, and exits 0 only if every step passed |
| `<driver> smoke [--out DIR]` | Starts the product from a clean state, confirms that it is up, and stops it. For a library it loads each public entry |

```json
{
  "journey": "zoom-to-level",
  "status": "passed",
  "steps": [
    {"name": "zoom to 30", "status": "passed", "observed": "render state zoom 22", "capture": "02-zoomed.png"}
  ],
  "captures": ["02-zoomed.png"]
}
```

1. Drive the real product through its real surface: an end-to-end runner, a pseudo-terminal, an example against the built package, requests to a local instance, or a simulator. No mocks of the product.
2. Report every step with a name a person understands, a status, and what was observed. A step that cannot run is `failed`, and so is the journey.
3. Be deterministic: fixed fixtures and viewport, no dependence on the clock or an outside network.
4. Start from a clean state and leave nothing running. Clean means the product's data: do not erase or cold-boot a device when a clean product on a warm device, or a saved snapshot, shows the same thing.
5. Write only into `--out`.
6. Use a free port and an instance of its own, so journeys can run at the same time. `mark --driver-parallel N` proves it.
7. Give each wait a short limit that is a setting.

The driver's tests run with every change, so keep them fast: test its logic in process against a fake, start a real process, device, or port only in a journey, and give each wait a limit.

## Wiring

- The verify command builds the product one time and runs `smoke` and every built journey, at the same time where the machine allows it.
- The quick command, for example `make verify-quick`, has every check except the journeys. Each module lists under `journeys` in `architecture.json` the journeys that exercise it; list one when you are not sure. A verification round runs the quick command and the journeys of the changed modules, then the full command one time.

With `--no-driver`, evidence is captured by hand. Report that as a gap.
