// HOW HIS LINE LANDS (landLine.js; the owner, 2026-12-24: "it gets bigger, and then it gets smaller as it lands ... don't jump it"): it sinks to its
// size where it stands, once and never again, and is painted only
import test from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { cameIn, landed, landing, sent, waitedFor } from "../src/landLine.js";

test("his line lands once, where it stands: sent at rest, or heard after its wait here", () => {
  sent("l1"); assert.equal(landing("l1", "Hi"), "sent"); landed("l1"); assert.equal(landing("l1", "Hi"), "", "never again");
  waitedFor(7, ["l2", "l3"]); assert.equal(landing("l2"), "", "still waiting by the box");
  waitedFor(7, ["l3"]); assert.equal(landing("l2", "x".repeat(200)), "heard long"); landed("l2");
  waitedFor(8, []); assert.equal(landing("l3"), "", "heard while he was on another task: drawn as it stands");
  assert.equal(landing("old"), "", "a line of a chat he opens");
});

test("whatever comes in on the right while he has the task open lands the same way, and nothing he opened does", () => {
  cameIn(7, ["m:1", "l9"]); assert.equal(landing("m:1"), "", "there as he opened it");
  cameIn(7, ["m:1", "l9", "m:2", "w:3"]); assert.equal(landing("m:2", "Ok"), "sent"); assert.equal(landing("w:3", "x".repeat(300)), "sent long"); landed("m:2"); landed("w:3");
  cameIn(7, ["m:1", "l9", "m:2", "w:3"]); assert.equal(landing("m:2"), "", "once");
  cameIn(7, ["m:0", "m:1", "l9", "m:2", "w:3"]); assert.equal(landing("m:0"), "", "an older one, read later, came in before");
  cameIn(8, ["m:5"]); cameIn(7, ["m:1", "m:6"]); assert.equal(landing("m:6"), "", "came in while he was on another task: drawn as it stands");
  waitedFor(9, ["l4"]); cameIn(9, ["m:7"]); waitedFor(9, []); cameIn(9, ["m:7", "l4"]); assert.equal(landing("l4"), "heard", "his own that waited is heard, not new"); landed("l4");
});

test("only its paint is scaled, and nothing moves where motion is turned down", () => {
  const css = readFileSync(new URL("../src/generalWorkspace.css", import.meta.url), "utf8"), i = css.indexOf("[data-tq-land]");
  assert.ok(css.slice(0, i).trimEnd().endsWith("@media (prefers-reduced-motion: no-preference) {"));
  assert.match(css.slice(i, css.indexOf("}", i)), /transform-origin: 100% 50%/, "its right edge stands still: never past the chat's");
  const frames = css.slice(css.indexOf("@keyframes tqLand "), css.indexOf("/* ITS MARK STANDS"));
  assert.deepEqual([...new Set([...frames.matchAll(/[{;]\s*([a-z-]+):/g)].map((m) => m[1]))].sort(), ["opacity", "transform"]);
});
