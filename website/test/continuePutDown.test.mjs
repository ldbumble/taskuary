// CONTINUE AS IS (press audit B23b, 2026-10-01): "Continuing" showed at 299 ms but the row stayed as it was until the
// next pile refresh at 2110 ms. The rail draws the row working AT THE PRESS now - the put-down pattern Mark done
// uses (ac051beb) - held until the server's pile has it working, and put back if the continue fails. Since 2026-10-21 it stays
// where it is, under Tasks, its icon ringed: a task does not change section when its agent starts.
import test from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { fileURLToPath } from "node:url";
import { answersTo, asPressed, levelOf, putDownLanded, rowKeys, sameKey, stillLeaving } from "../src/funnelPile.js";

const read = (f) => readFileSync(fileURLToPath(new URL(`../src/${f}`, import.meta.url)), "utf8");
const rows = [
  { key: "processing:a", tid: 19, lane: "saved", order_band: 2, surfaced: true, put_down: true, kind: "agent" },
  { key: "processing:b", tid: 4, lane: "yours", order_band: 2 },
  { key: "processing:c", tid: null, mid: 7, lane: "fyi", order_band: 4 },
];

// MARK DONE ON A WATCHED ROW (the owner, 2026-11-04): the row was under Watching when pressed, so the pile it was pressed on read as landed and
// the rail drew it again until the server's answer came. Put away counts only when the press put it there.
test("a row put away before the press has landed only when it leaves the pile, or the press puts it away another way", () => {
  const watched = { ...rows[1], watching: true }, reminded = { ...rows[1], deferred: true };
  assert.equal(putDownLanded([watched], 4, watched), false, "Mark done on a watched row: still on the pile, not landed");
  assert.equal(putDownLanded([], 4, watched), true, "gone from the pile: landed");
  assert.equal(putDownLanded([watched], 4, rows[1]), true, "Watch it: the press put it under Watching");
  assert.equal(putDownLanded([reminded], 4, watched), true, "Remind me on a watched row: For later");
  assert.equal(putDownLanded([reminded], 4, reminded), false, "Mark done on a reminded row: still For later, not landed");
});

// MARK DONE SENT THE ROW TO THE BOTTOM, THEN IT WENT (the owner, 2026-11-30: "Not acceptable"): the task stays on the table until the walk's
// answer draws the next row, and the rail drew the table's task as one he has open (withOpened) - appended under Tasks - the moment it was off
// the rail, by the press's own hold or by a rail read after the close. A put-down leaves the rail in one step: held while the table has it.
test("a task put down leaves the rail in one step, never drawn at the bottom as the one he has open", async () => {
  const { withOpened } = await import("../src/funnelPile.js");
  const tasks = [1, 2, 3].map((t) => ({ key: `task:${t}`, tid: t, lane: "yours", order_band: 2 })), table = tasks[1];
  const drawn = (items, leaving) => withOpened({ items: asPressed(items, { leaving }) }, table, leaving).items.map((i) => i.tid);
  assert.deepEqual(drawn(tasks, [2]), [1, 3], "at the press: off, not moved to the end");
  const after = [tasks[0], tasks[2]], held = [{ tid: 2, key: "task:2", was: table, at: null }];
  assert.deepEqual(stillLeaving(held, { items: after }, 2).map((x) => x.tid), [2], "the rail no longer has it, the table still does: held");
  assert.deepEqual(drawn(after, [2]), [1, 3], "...so a rail read after the close draws it nowhere");
  assert.deepEqual(stillLeaving(held, { items: after }, 3), [], "the table moved on: let go");
  assert.deepEqual(stillLeaving(held, { items: tasks, generated_at: 2000 }, 2).length, 1, "still on the rail, read before the close: held as ever");
  assert.deepEqual(stillLeaving([{ ...held[0], at: 1000 }], { items: tasks, generated_at: 2000 }, 2), [], "reopened by the server: shown, the table or not");
  assert.deepEqual(withOpened({ items: after }, { key: "task:7", tid: 7, lane: "done" }, [2]).items.find((i) => i.tid === 7)?.tid, 7, "a closed task he opened still stands");
});
