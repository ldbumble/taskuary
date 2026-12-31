import assert from "node:assert/strict";
import test from "node:test";
import { FYI_HEADER, fyiBatchFor, fyisOf } from "../src/fyiBatch.js";

// SIX ON A DESKTOP, FOUR ON A SMALL SCREEN (the owner, 2026-10-28): a laptop under 800px tall or a phone reads four FYI together
test("the FYI batch follows the screen", () => {
  for (const [w, h, n] of [[1440, 900, 6], [1920, 1080, 6], [1280, 800, 6], [1366, 768, 4], [1280, 720, 4], [390, 844, 4], [600, 1000, 4]])
    assert.equal(fyiBatchFor(w, h), n, `${w}x${h}`);
  assert.equal(FYI_HEADER.toLowerCase(), "x-taskuary-fyi-batch", "the header taskuary/server.py fyi_screen reads");
});

test("a handful of FYI is one item of its rows, and one alone is itself", () => {
  const rows = [1, 2, 3].map((n) => ({ key: `msg:${n}`, when: `2099-01-0${n}`, channel: "email" })), b = fyisOf(rows);
  assert.equal(b.key, "fyis:msg:1,msg:2,msg:3"); assert.equal(b.kind, "fyis"); assert.deepEqual(b.members, ["msg:1", "msg:2", "msg:3"]); assert.equal(b.items.length, 3);
  assert.equal(fyisOf(rows.slice(0, 1)), null); assert.equal(fyisOf([]), null);
});
