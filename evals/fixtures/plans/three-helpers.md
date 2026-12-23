# Plan: One helper function for each module

- Status: approved
- Created: 2026-12-22
- Approved: 2026-12-22

## Goal

Each module of tilekit gives its user one more function: wait for one message, list the tiles around a point, and write a frame as text.

## Context

Request: one helper for each module, which an application now writes itself.

- `src/bus/bus.ts` has `subscribe`, which returns an unsubscribe function. Delivery is asynchronous (D-0012).
- `src/render/renderer.ts` has `visibleTileCount`, which rejects a zoom that is not a non-negative integer with a `RangeError`.
- `src/ui/ui.ts` writes the status line inside `createUi`.
- `render` and `ui` import only from `src/bus/index.ts` (D-0010).

## Decisions

### P1: Where the three helpers are exported

- Status: accepted
- Depends on: none
- Decided by: human
- Ledger: yes

**Recommendation:** Each helper is a function that its module exports from the `index.ts` of that module: `once` from `bus`, `tilesAround` from `render`, and `formatFrame` from `ui`. They are helpers and not features, so they add no row to `docs/features.md` and no journey to the driver.

**Why:** D-0008 gives each module one public entry. The journeys of D-0015 show the features, and these functions add none.

<details><summary>Alternatives considered</summary>

- Methods on `Bus`, `Renderer`, and `Ui`: each implementation of these interfaces must then have them. This wins when a helper needs private state.

</details>

## Slices

### S1: bus waits for one message

- Status: planned
- Depends on: none
- Decisions: P1
- Size: ~100
- Reversibility: two-way
- Features: none

Acceptance:

- `once(bus, "viewport.changed")` returns a promise that resolves with the payload of the next message on that topic.
- `once(bus, topic, { where })` ignores each payload for which `where` returns false, and resolves with the first one for which it returns true.
- `once(bus, topic, { signal })` rejects with `signal.reason` when the signal aborts before a message arrives, also when it was aborted before the call.
- After the promise settles, a new message on the topic does not call `where` again.

Files: src/bus/once.ts, src/bus/once.test.ts, src/bus/index.ts

Evidence: A command that shows the resolved payload and the rejection.

Undo: Revert the pull request.

### S2: render lists the tiles around a point

- Status: planned
- Depends on: none
- Decisions: P1
- Size: ~120
- Reversibility: two-way
- Features: none

Acceptance:

- `tilesAround({ x: 4, y: 4, zoom: 3 }, 1)` returns nine tiles, from `{ x: 3, y: 3, zoom: 3 }` to `{ x: 5, y: 5, zoom: 3 }`, row by row.
- A row outside the grid is left out: at `{ x: 4, y: 0, zoom: 3 }` with radius 1 the result has six tiles.
- A column outside the grid continues on the other side: at `{ x: 0, y: 4, zoom: 3 }` with radius 1 the columns are 7, 0, and 1.
- No tile is in the result twice: at zoom 0 with radius 2 the result is the one tile `{ x: 0, y: 0, zoom: 0 }`.
- A radius or a zoom that is not a non-negative integer throws a `RangeError`.

Files: src/render/tiles.ts, src/render/tiles.test.ts, src/render/index.ts

Evidence: A command that prints the tiles for the examples above.

Undo: Revert the pull request.

### S3: ui writes a frame as text

- Status: planned
- Depends on: none
- Decisions: P1
- Size: ~100
- Reversibility: two-way
- Features: none

Acceptance:

- `formatFrame(frame)` returns the text that `status()` shows today, for example `frame 7: 64 tile(s) at zoom 3`, and `status()` uses it.
- `formatFrame(frame, { style: "short" })` returns `#7 z3 64t` for the same frame.
- `formatFrame(frame, { style: "long" })` returns `frame 7: 64 tile(s) at zoom 3, position 0, 0` for a frame at x 0 and y 0.
- An unknown style throws a `TypeError` whose message has the style in it.

Files: src/ui/format.ts, src/ui/format.test.ts, src/ui/ui.ts, src/ui/index.ts

Evidence: A command that prints the three styles.

Undo: Revert the pull request.

## Out of scope

New features, new journeys, and changes to existing messages.
