// EVERY DASHBOARD IS CONFIGURABLE (the owner, 2026-10-24: "it should be configurable, with a new tab in Reports named Dashboards with
// sources layout like reports"): its sources are a report's source cards, its components are cards beside them, and the built-in
// Taskuary at a glance is an ordinary row, opened and edited in the same editor as any other. The conversions are in setup.js.
import test from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { MAX_COMPONENTS, OWN_KEYS, copyTile, runCfg, freshKey, moveTile, orphans, saidOf, sigOf, swapTile, tileAsk, wantsDrawing, withField } from "../src/dashboard/setup.js";
import { DASH } from "../src/words.js";

const src = (p) => readFileSync(new URL(`../src/${p}`, import.meta.url), "utf8");
const words = JSON.parse(readFileSync(new URL("../../taskuary/words.json", import.meta.url), "utf8"));

// A TILE IS ONE SENTENCE (the owner, 2026-11-06: "it's not generalized ... maybe we should just use text to say what it shows")
test("a tile is its sentence: Enter or leaving the line draws it only when the words changed", () => {
  const c = { kind: "stat", title: "Open now", said: "How many tasks are open right now", source: "tasks" };
  assert.equal(saidOf(c), "How many tasks are open right now");
  assert.equal(saidOf({ kind: "stat", title: "Open now" }), "Open now", "a tile with no sentence yet shows its title, never a blank line");
  assert.equal(wantsDrawing("How many tasks are open right now ", c), false, "the same words are the same tile: no AI is asked");
  assert.equal(wantsDrawing("   ", c), false);
  assert.equal(wantsDrawing("Open tasks by kind", c), true);
  assert.equal(wantsDrawing("Tokens per model per day, stacked", null), true, "the add box draws any words");
});

test("the server is asked with the dashboard's sources, the words and the tile they rewrite", () => {
  const spec = { type: "dashboard", title: "Desk", sources: [{ key: "tasks", type: "taskuary_data", dataset: "tasks" }], components: [{ kind: "stat" }] };
  const c = spec.components[0];
  assert.deepEqual(tileAsk(spec, " open tasks ", c), { config: { type: "dashboard", title: "Desk", sources: spec.sources }, said: "open tasks", current: c });
  assert.equal("current" in tileAsk(spec, "open tasks"), false, "a new tile rewrites nothing");
});

test("the answer lands on the tile asked about, wherever it was dragged since, and on none once removed", () => {
  const a = { said: "a" }, b = { said: "b" }, drawn = { said: "b, redrawn" };
  const moved = moveTile([a, b], 1, 0);
  assert.deepEqual(moved, [b, a]);
  assert.deepEqual(swapTile(moved, b, drawn), [drawn, a]);
  assert.deepEqual(swapTile([a], b, drawn), [a], "removed while drawing: nothing comes back");
  assert.deepEqual(moveTile([a, b], 0, 5), [a, b]);
  const two = copyTile([a, b], 0);
  assert.deepEqual(two, [a, { said: "a" }, b]); assert.notEqual(two[1], a, "a copy is its own tile");
  const full = Array.from({ length: MAX_COMPONENTS }, (_, i) => ({ said: String(i) }));
  assert.equal(copyTile(full, 0), full, "one screen: no copy past the cap");
  assert.deepEqual(withField({ kind: "bar", x: "kind", limit: 8 }, "limit", ""), { kind: "bar", x: "kind" });
});

test("a new source gets a key no other wears; a component reading a gone source is said before Save", () => {
  assert.equal(freshKey([{ key: "mail" }, { key: "s3" }]), "s4");
  assert.equal(freshKey([{ key: "s2" }, { key: "s3" }]), "s4");
  const spec = { sources: [{ key: "mail" }], components: [{ title: "In", source: "mail" }, { title: "Gone", source: "tasks" }] };
  assert.deepEqual(orphans(spec).map((c) => c.title), ["Gone"]);
  assert.notEqual(sigOf(spec), sigOf({ ...spec, sources: [{ key: "mail", days: 30 }] }));
  assert.equal(sigOf(spec), sigOf({ ...spec, components: [] }), "a component edit is not a source edit: the same rows redraw");
});

