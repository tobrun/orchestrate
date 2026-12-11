import assert from "node:assert/strict";
import { test } from "node:test";
import { createBus, type Viewport } from "../bus/index.ts";
import { createUi } from "./ui.ts";

test("moveTo publishes the viewport on the bus", async () => {
  const bus = createBus();
  const moves: Viewport[] = [];
  bus.subscribe("viewport.changed", (viewport) => {
    moves.push(viewport);
  });
  const ui = createUi(bus);

  await ui.moveTo({ x: 5, y: 6, zoom: 2 });

  assert.deepEqual(moves, [{ x: 5, y: 6, zoom: 2 }]);
});

test("status reflects the latest rendered frame", async () => {
  const bus = createBus();
  const ui = createUi(bus);
  assert.equal(ui.status(), "no frame yet");

  await bus.publish("frame.rendered", {
    sequence: 7,
    viewport: { x: 0, y: 0, zoom: 3 },
    tileCount: 64,
  });

  assert.equal(ui.status(), "frame 7: 64 tile(s) at zoom 3");
});

test("a disposed ui ignores frames", async () => {
  const bus = createBus();
  const ui = createUi(bus);

  ui.dispose();
  await bus.publish("frame.rendered", {
    sequence: 1,
    viewport: { x: 0, y: 0, zoom: 0 },
    tileCount: 1,
  });

  assert.equal(ui.status(), "no frame yet");
});
