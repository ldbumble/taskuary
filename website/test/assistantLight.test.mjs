// The Assistant is a router (the owner, 2026-10-19: "it should just surface the correct button"): a typed act comes back as the row's
// own button, lit - never a card to confirm, never a button of its own, and nothing runs until the owner presses it.
import test from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { fileURLToPath } from "node:url";
import { lightOf, litAfter, litOn, litPick, litPull } from "../src/assistantLight.js";
import { rowOf } from "../src/actionRow.js";
import { label } from "../src/buttons.js";

const src = (f) => readFileSync(fileURLToPath(new URL(`../src/${f}`, import.meta.url)), "utf8");

test("\"mark this done\" fills the row's own Mark done and adds no button", () => {
  const lit = lightOf({ verb: "close", label: label("close"), key: "msg:4", tid: 7 });
  const v = (id, l, extra = {}) => ({ id, label: l, group: "decide", tone: "s", ...extra });
  const list = [v("reply", label("reply")), v("done", label("close"), { group: "more" }), v("remind", label("defer"), { group: "more" }), v("next", label("next"), { group: "next" })];
  const row = rowOf({ list, ref: "TQ-0007" }, litPick(lit, { key: "msg:4", tid: 7 }));
  const all = [...row.decide, ...row.agent, ...row.more];
  assert.deepEqual(all.filter((x) => x.tone === "p").map((x) => x.id), ["done"]);
  assert.equal(all.length, list.length - 1, "the same buttons - Next aside - and not one more");
});

test("the light lands on its item - by key, or by its task - and goes out when the table moves on", () => {
  const lit = lightOf({ verb: "defer", label: label("defer"), key: "task:12", tid: 12 });
  assert.equal(litPull(lit, { key: "msg:3", tid: 3 }), "task:12", "not on the table: brought up the rail's road");
  assert.equal(litPick(lit, { key: "msg:3", tid: 3 }), null);
  const up = { key: "msg:40", tid: 12 };                    // the task came up as its mail's row
  assert.ok(litOn(lit, up)); assert.equal(litPull(lit, up), null);
  const landed = litAfter(lit, up);
  assert.equal(landed.landed, true);
  assert.deepEqual(litPick(landed, up), { verb: "defer", label: label("defer"), line: "" });
  assert.equal(litAfter(landed, { key: "msg:41", tid: 13 }), null, "another item puts it out");
  assert.equal(litAfter(lit, { key: "msg:41", tid: 13 }), lit, "...but not before it has landed");
  assert.equal(lightOf(null), null);
  assert.equal(litPick(lightOf({ verb: "", key: "task:12", tid: 12 }), up), null, "brought up with nothing to light");
});

