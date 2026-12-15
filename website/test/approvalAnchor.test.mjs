import assert from "node:assert/strict";
import test from "node:test";
import { anchorShift } from "../src/chatStream.js";

test("settling a tall post keeps the visible action row in the laptop viewport", () => {
  const viewport = { clientHeight: 381, getBoundingClientRect: () => ({ top: 204 }) };
  const bar = { getBoundingClientRect: () => ({ top: 527, bottom: 584 }) };
  const el = { isConnected: true, getBoundingClientRect: () => ({ top: -63 }),
    closest: () => ({ querySelector: () => bar }) };
  assert.equal(anchorShift(viewport, { el, off: 8 }), 0);
  // Regular rows still compensate for content resizing above them.
  assert.equal(anchorShift(viewport, { el: { ...el, closest: () => null }, off: 8 }), -275);
});
