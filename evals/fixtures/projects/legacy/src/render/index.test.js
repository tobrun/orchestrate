import assert from "node:assert/strict";
import { test } from "node:test";
import { tileCount } from "./index.js";

test("tile count grows by four per zoom level", () => {
  assert.equal(tileCount(0), 1);
  assert.equal(tileCount(2), 16);
});
