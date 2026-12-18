// A TASK OPENED IS DRAWN FROM ITS OWN READ, NEVER HELD ON THE WALK'S MOVE (a real-data replay, 2026-12-09: the server answered the task in
// 64 ms and the page drew it at 1783 ms). A cold link (#task=N) held the whole page on its spinner until the walk's move - a POST, a write
// queued behind the store's others - had answered, and a first-ever open with no rail row drew nothing until then. The task's own read
// (taskDetail prefetchTask: held, on its way, or asked at the pull) is the row drawn, the move fills it in place, and the link lets go of the
// page once that task stands on the table. Invented people.
import test from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { linkLets, moveGoes, readRow } from "../src/funnelPile.js";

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

// HIS CLICK ON A ROW IS NEVER QUEUED BEHIND ANYTHING (a real walk, 2026-12-10, a big home with several agents at work: a move was answered
// "working" and what came of it never reached the page, so `busy` stood for good; two clicks on other rail rows after it were queued behind
// it - 17 minutes, nothing asked of the server for either, the pane back on the task he had left). A row named goes at once, beside whatever
// is out; only the walk's own steps (Next, Back's step, a close) are one at a time.
test("a row named while a move or the Assistant's turn is out goes at once, beside it - only the walk's own steps wait", () => {
  assert.equal(moveGoes({ key: "task:18", out: true }), "beside", "a rail click, a link, a name: behind nothing");
  assert.equal(moveGoes({ key: "task:18", out: false }), "holds", "alone, it is the move that is out");
  assert.equal(moveGoes({ key: null, out: true }), null, "the walk's own step takes none of the Assistant's turn");
  assert.equal(moveGoes({ key: null, out: true, walk: true }), "queued", "behind a walk move it is queued and sent after it, never refused (movesInstant.test.mjs)");
  assert.equal(moveGoes({ key: null, out: true, walk: true, again: true }), "same", "Next pressed again while that Next is out is that Next - one jump, never two");
  assert.equal(moveGoes({ key: null, out: false }), "holds");
  assert.equal(moveGoes({ key: "task:18", out: true, resetting: true }), null, "a chat being swapped has no table to open on");
});

test("nothing on the open's road queues it, and two moves out at once each fill their own line", () => {
  const pull = between("const pull = (asked", "pullRef.current = pull;"), surface = between("const surface = useCallback(", "useEffect(() => { surfaceRef.current = surface; }");
  assert.doesNotMatch(view, /openLater/, "no open is kept for later: the queue is gone");
  assert.doesNotMatch(pull, /\bbusy\b|turnFlight/, "the pull asks nobody whether it may go");
  assert.doesNotMatch(between("const openTaskCard = ", "browseRef.current = browse;") + between("const openMsgCard = ", "openMsgRef.current"), /\bbusy\b|turnFlight/, "nor a task or a message opened by name");
  assert.match(surface, /const goes = moveGoes\(\{ key, out: !mine && \(busy \|\| turnFlight\.current\), walk: walkOut\.current, resetting, again: [^}]+\}\),\s+beside = goes === "beside";\s+if \(!goes \|\| goes === "same"\) return BUSY;/, "the one gate is moveGoes'");
  // ...the move beside another takes no interlock and gives none back: the one that held it still does
  assert.match(surface, /if \(!beside\) \{ turnFlight\.current = walkOut\.current = true; setBusy\(true\);/);
  assert.match(surface, /if \(!beside\) walkEnd\(\);/);
  assert.match(view, /const walkEnd = \(\) => \{ turnFlight\.current = walkOut\.current = false; if \(!walkQ\.current\.next\(\)\) \{ setBusy\(false\);/);
  // ...every answer still out is off the table once a later move begins: it never takes him back to the task he left
  assert.match(surface, /const drawn0 = \(rowsDrawn\.current \+= 1\);/);
  assert.match(surface, /landed\(data, off\(\), drew, extra\)/, "its own line and its own start ride the move, not a ref two moves share");
  assert.doesNotMatch(view, /belowRef|openExtra/);
  // ...the Assistant's answer too: its words are its line, and what it would open stays shut once he has moved on
  assert.match(between("const send = async (line", "askRef.current = "), /const page = movedOn\(\) \? "" :/);
});

test("a row triage is still reading opens at its click: the arrival is there to read", () => {
  const row = between('<div className="card" role="option"', "</div>");
  assert.match(row, /if \(!isCur\) return onPull\(i\.key\);\s*onCurrent\?\.\(\);/);   // ...its activity line may also jump, once it is the row on the table
  assert.doesNotMatch(row, /aria-disabled/);
});
