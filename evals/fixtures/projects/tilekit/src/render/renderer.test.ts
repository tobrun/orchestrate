import assert from "node:assert/strict";
import { test } from "node:test";
import { createBus, type Messages } from "../bus/index.ts";
import { createRenderer, visibleTileCount } from "./renderer.ts";

test("visibleTileCount is 4^zoom", () => {
  assert.equal(visibleTileCount({ x: 0, y: 0, zoom: 0 }), 1);
  assert.equal(visibleTileCount({ x: 0, y: 0, zoom: 3 }), 64);
});

test("visibleTileCount rejects a zoom that is not a non-negative integer", () => {
  assert.throws(() => visibleTileCount({ x: 0, y: 0, zoom: -1 }), RangeError);
  assert.throws(() => visibleTileCount({ x: 0, y: 0, zoom: 1.5 }), RangeError);
});

test("the renderer announces a numbered frame for each viewport change", async () => {
  const bus = createBus();
  const frames: Messages["frame.rendered"][] = [];
  bus.subscribe("frame.rendered", (frame) => {
    frames.push(frame);
  });
  createRenderer(bus);

  await bus.publish("viewport.changed", { x: 1, y: 2, zoom: 2 });
  await bus.publish("viewport.changed", { x: 3, y: 4, zoom: 0 });

  assert.deepEqual(frames, [
    { sequence: 1, viewport: { x: 1, y: 2, zoom: 2 }, tileCount: 16 },
    { sequence: 2, viewport: { x: 3, y: 4, zoom: 0 }, tileCount: 1 },
  ]);
});

test("a disposed renderer draws nothing", async () => {
  const bus = createBus();
  let frames = 0;
  bus.subscribe("frame.rendered", () => {
    frames += 1;
  });
  const renderer = createRenderer(bus);

  renderer.dispose();
  await bus.publish("viewport.changed", { x: 0, y: 0, zoom: 1 });

  assert.equal(frames, 0);
});
