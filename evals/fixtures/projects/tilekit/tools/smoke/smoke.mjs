// Smoke test: loads the built package through its public exports, wires the three
// modules the way a consumer would, and checks one message makes the full round trip.
import assert from "node:assert/strict";
import { createBus } from "tilekit/bus";
import { createRenderer } from "tilekit/render";
import { createUi } from "tilekit/ui";

const bus = createBus();
const renderer = createRenderer(bus);
const ui = createUi(bus);

await ui.moveTo({ x: 0, y: 0, zoom: 2 });
assert.equal(ui.status(), "frame 1: 16 tile(s) at zoom 2");

renderer.dispose();
ui.dispose();
console.log(`smoke: ok (${ui.status()})`);
