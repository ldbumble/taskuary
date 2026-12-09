// A TASK OPENED IS DRAWN FROM ITS OWN READ, NEVER HELD ON THE WALK'S MOVE (a real-data replay, 2026-12-09: the server answered the task in
// 64 ms and the page drew it at 1783 ms). A cold link (#task=N) held the whole page on its spinner until the walk's move - a POST, a write
// queued behind the store's others - had answered, and a first-ever open with no rail row drew nothing until then. The task's own read
// (taskDetail prefetchTask: held, on its way, or asked at the pull) is the row drawn, the move fills it in place, and the link lets go of the
// page once that task stands on the table. Invented people.
import test from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { linkLets, readRow } from "../src/funnelPile.js";

const view = readFileSync(new URL("../src/AssistantView.jsx", import.meta.url), "utf8");
const between = (from, to) => view.slice(view.indexOf(from), view.indexOf(to, view.indexOf(from)));
const READ = { task: { TaskId: 18, Title: "Payroll export mismatched two employee ids", Status: "done" } };

test("a task's read is its row: its key, its title, closed where it is done - and another task's read is none", () => {
  assert.deepEqual(readRow(18, READ), { key: "task:18", kind: "task", tid: 18, title: "Payroll export mismatched two employee ids", closed: true });
  assert.equal(readRow("18", { task: { ...READ.task, Status: "open" } }).closed, undefined);
  assert.equal(readRow(19, READ), null); assert.equal(readRow(18, null), null);
});

test("a cold link lets the page go once its task stands on the table, while the move is still out - never on another task", () => {
  const request = { kind: "task", tid: 18, n: 1 };
  assert.equal(linkLets(1, { answered: true, moving: true, request, onTable: null }), false, "nothing on the table yet: held");
  assert.equal(linkLets(1, { answered: true, moving: true, request, onTable: { tid: 3 } }), false, "the boot's table is not the link's task");
  assert.equal(linkLets(1, { answered: true, moving: true, request, onTable: { tid: 18 } }), true, "its task drawn: the move goes on behind it");
  assert.equal(linkLets(1, { answered: true, moving: false, request, onTable: null }), true, "the move answered");
  assert.equal(linkLets(0, { answered: true, moving: false, request, onTable: null }), false);
});

test("the pull draws a first-ever open from the task's read - held, on its way or asked now - before its move goes", () => {
  const pull = between("const pull = (asked", "pullRef.current = pull;");
  assert.match(pull, /readRow\(tidOf, heldTask\(tidOf\)\)/, "a held read is the row");
  assert.match(pull, /aheadTask\(tidOf\) \|\| prefetchTask\(api, tidOf\)/, "one on its way is waited for, and a cold link asks it");
  assert.ok(pull.indexOf("coming.then") > pull.indexOf("const go = ()") && /coming\.then\([^\n]*go\(\)/.test(pull), "the move goes once it is drawn");
  assert.match(view, /useLayoutEffect\(\(\) => \{ if \(linkLets\(linkHold,/, "the link's hold is linkLets'");
});
