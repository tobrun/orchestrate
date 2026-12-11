import assert from "node:assert/strict";
import { test } from "node:test";
import { createBus } from "../bus/index.js";
import { createUi } from "./index.js";
import { previewLabel } from "./preview.js";

test("the status follows rendered frames", async () => {
  const bus = createBus();
  const ui = createUi(bus);
  await bus.publish("frame.rendered", { viewport: { x: 0, y: 0, zoom: 1 }, tiles: 4 });
  assert.equal(ui.status(), "4 tiles at zoom 1");
});

test("the preview label shows the tile count", () => {
  assert.equal(previewLabel(1), "preview: 4 tiles");
});
