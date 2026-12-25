// THE PUBLIC DEMO ANSWERS THE ONE SEARCH ITSELF (demoSearch.js): its pages' own boxes are gone (2026-12-25), and with no server an unanswered search
// found nothing on taskuary.com/demo.
import test from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { demoSearch } from "../src/demoSearch.js";

const state = JSON.parse(readFileSync(new URL("../src/demoFixtures.json", import.meta.url), "utf8"));
const knobs = { quiet: { label: "Notifications at night", group: "Notifications", desc: "When the app stays quiet" } };
const types = (q) => new Set(demoSearch(state, q, knobs).hits.map((h) => h.type));

test("plain words find every kind the demo holds, the ones named so first", () => {
  assert.ok(types("invoice").has("task") && types("invoice").has("email"));
  assert.ok(types("notifications").has("setting")); assert.ok(types("github").has("connector")); assert.ok(types("importer").has("hub"));
  assert.equal(demoSearch(state, "github").hits.find((h) => h.type === "connector").title, "GitHub");
  assert.deepEqual(demoSearch(state, " ").hits, []);
});

test("the filter words narrow as the app's do", () => {
  assert.deepEqual([...types("is:open")], ["task"]); assert.deepEqual([...types("is:email")], ["email"]); assert.deepEqual([...types("is:hub")], ["hub"]);
  assert.ok(demoSearch(state, "is:closed").hits.every((h) => ["done", "dropped"].includes(h.status)));
  assert.ok(demoSearch(state, 'from:"Priya Shah"').hits.every((h) => h.who === "Priya Shah"));
});
