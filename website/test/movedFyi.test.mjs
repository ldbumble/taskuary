import assert from "node:assert/strict";
import test from "node:test";
import { readFileSync } from "node:fs";
import { awayFromClear, bandsOf, pinOf } from "../src/funnelPile.js";
import { dropHeld, holds, keepHeld, movedEntry, refOf } from "../src/movedFyi.js";

/* AN FYI MADE A TASK IS UNDER TASKS, AND ONLY THERE (the owner, 2026-12-22: "make sure the make a task actually moves it to the task rail"); its
   batch's own line says where it went until the walk moves past the table it was pressed on - never on a clock. Invented Northwind world. */
const fyi = (k, t) => ({ key: k, kind: "fyi", lane: "fyi", order_band: 4, title: t, who: "Paula Vance", arrived_at: "2026-11-03 09:00:00" });
const batch = { key: "fyis:p:1,p:2,p:3", kind: "fyis", members: ["p:1", "p:2", "p:3"], items: [fyi("p:1", "Floor notice 1"), fyi("p:2", "Floor notice 2"), fyi("p:3", "Floor notice 3")] };

test("only an FYI line made a task is kept, by the row it was", () => {
  const m = movedEntry("p:2", 1290, null, [fyi("p:2", "Floor notice 2")], batch);
  assert.deepEqual([m.key, m.tid, m.ref, m.on], ["p:2", 1290, "TQ-1290", batch.key]);
  assert.equal(movedEntry("p:2", 7, null, [], batch).ref, "TQ-0007", "from the batch's own line when the rail has paged it out");
  assert.equal(movedEntry("t:9", 9, "TQ-0009", [{ key: "t:9", lane: "asked", tid: 9 }], null), null, "a task's own Put it on my list is no FYI");
  assert.equal(movedEntry("p:2", null, null, [fyi("p:2")], batch), null, "no task, nothing moved");
  assert.equal(refOf(12, "TQ-0012"), "TQ-0012");
});

// A REPORT SENT TO AN AGENT MOVES (the owner, 2026-11-13: "send to agent and that will move it to task"): kept in Reports it was the same title
// twice on the rail - under Tasks, and greyed in Reports showing only the task's ref. No ghost: the task's own row under Tasks is the row
test("a report made a task leaves Reports - no ghost of it stays", () => {
  const rep = { key: "r:1", kind: "report", lane: "report", order_band: 3, title: "Headcount by site, nightly" };
  assert.equal(movedEntry("r:1", 31, null, [rep], rep), null);
});

test("it stays while the table holds it and goes when the walk moves past - a batch, or the task it became", () => {
  const m = { "p:2": movedEntry("p:2", 1290, "TQ-1290", [], batch) };
  assert.equal(keepHeld(m, { ...batch }), m, "the batch it was pressed in");
  assert.equal(keepHeld(m, { key: "p:2", tid: 1290, lane: "asked" }), m, "the task it became, at its place");
  assert.equal(keepHeld(m, { key: "task:1290", tid: 1290 }), m);
  assert.equal(keepHeld(m, null), m, "a move in flight lets nothing go");
  assert.deepEqual(keepHeld(m, { key: "fyis:p:4,p:5", kind: "fyis", members: ["p:4", "p:5"] }), {}, "the next batch");
  assert.deepEqual(keepHeld(m, { key: "t:3", tid: 3 }), {}, "another row opened");
  assert.deepEqual(dropHeld(m, batch), {}, "All read, next on its batch");
  assert.equal(dropHeld(m, { key: "t:3", tid: 3 }), m);
});

test("its rail row goes under Tasks at the press, on the table or not, and is counted once", () => {
  const was = fyi("p:2", "Floor notice 2"), made = { ...was, kind: "todo", lane: "yours", order_band: 2, tid: 1290 }, rest = [fyi("p:1", "Floor notice 1"), fyi("p:3", "Floor notice 3")];
  const at = (pin) => bandsOf([made, ...rest], pin).map((b) => [b.level, b.items.map((i) => i.key)]);
  const before = pinOf(null, was, { "p:2": "fyi" }, 0);
  const [[level, keys], [fyis, left]] = at(pinOf(before, made, { "p:2": "fyi" }, 1));
  assert.notEqual(level, "fyi"); assert.deepEqual(keys, ["p:2"]);
  assert.deepEqual([fyis, left], ["fyi", ["p:1", "p:3"]], "no copy of it stays in FYI");
  assert.equal(awayFromClear(bandsOf([made, ...rest])), 3);
});
