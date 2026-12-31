// DONE IS AS INSTANT AS NEXT, AND NO PRESS IS REFUSED (the owner, 2026-12-10: "next and back buttons on tasks still takes a good 5 seconds",
// "hitting done should be instant as well, basically like hitting next..", "everything has to feel snappy and instant"). Mark done stood
// 900 ms on its own word before it asked (pressResult's beat), and a Next or a Back pressed while a move was out did nothing. The next task is
// drawn AT THE PRESS from the rail the page holds - no request awaited - and a press over a move that is out waits its turn and is sent after it.
import test from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { moveGoes, moveQueue, nextMarkerKey, pressOnto } from "../src/funnelPile.js";

const src = (f) => readFileSync(new URL(`../src/${f}`, import.meta.url), "utf8");
const between = (s, a, b) => { const i = s.indexOf(a), j = s.indexOf(b, i); assert.ok(i >= 0 && j > i, `${a} ... ${b}`); return s.slice(i, j); };
const rail = [{ key: "task:1", tid: 1, title: "Renew the Payworth contract" }, { key: "task:2", tid: 2, title: "Erin Blake asks for the ledger export" },
  { key: "task:3", tid: 3, title: "Trainly seats for the new hires" }];
const walk = { on: "task:2", below: "task:3", members: ["task:2"] };

test("Done and Next draw the next task with 0 awaited requests: the row is the rail's own, named by the walk the page holds", () => {
  // ...the page's press with the server never answering: what stands on the table is decided before anything is asked
  for (const how of ["next", "leave"]) {
    const { onIt, below } = pressOnto(walk, rail, { putDown: "task:2", how, card: rail[1] });
    assert.deepEqual([onIt, rail.find((r) => r.key === below)?.tid], [true, 3], how);
  }
  // ...and Walk me through: the top of the line, wherever the walk stands - what the start puts up (railwalk._walk `top`)
  for (const w of [{ on: null, ended: false, below: "task:1", top: "task:1" }, { ...walk, top: "task:1" }])
    assert.equal(pressOnto(w, rail, { how: "start" }).below, "task:1", "the walk's start, its first row");
  // ...and on the page nothing is awaited between the press and that row on the table: not in Mark done (TaskPage finish), not in the move
  const finish = between(src("TaskPage.jsx"), "const finish = async (status, note) => {", "try { await (onFinish");
  assert.doesNotMatch(finish, /\bawait\b|setTimeout/, "Mark done asks at the press - no beat before it");
  assert.match(finish, /pressSaid\(note \? "close-note" : "done"\);[\s\S]*onLeave\?\.\(\);[\s\S]*walkLeave\(note \? "note" : "done"/, "its word, the put-down and the close, one beat");
  const surface = between(src("AssistantView.jsx"), "const surface = useCallback(", "data = await turn(");
  const drawn = surface.slice(surface.indexOf('if (goes === "queued")') + 1, surface.indexOf("putOnTable(belowItem);"));
  assert.ok(drawn.length > 0); assert.doesNotMatch(drawn.slice(drawn.indexOf("const drawn0")), /\bawait\b/, "the row is on the table before the move is asked");
  for (const f of ["TaskPage.jsx", "RemindMe.jsx", "CanvasItem.jsx", "AssistantView.jsx", "pressResult.js"]) assert.doesNotMatch(src(f), /pressBeat|PRESS_BEAT|useBeat/, `${f}: the beat is gone`);
  assert.doesNotMatch(src("pressResult.js"), /setTimeout/);
});

// THE WALK'S END PAGE (the owner's live app, 2026-12-15): Walk me through greyed over a blank canvas for 15.7 s - it draws at its press
test("Walk me through from the walk's end page draws the top at the press, from the walk word the end page holds", () => {
  assert.equal(pressOnto({ on: null, ended: true, members: [], below: null, top: "task:1" }, rail, { how: "start", card: null }).below, "task:1");
});

test("a press made while a walk move is out is queued and sent after it, never refused - Done then Next, in the order pressed", async () => {
  assert.equal(moveGoes({ out: true, walk: true }), "queued"); assert.equal(moveGoes({ out: true, walk: true, key: "task:3" }), "beside", "a row named still waits behind nothing");
  // ...the page's own interlock, as surface runs it: one move out, the rest waiting their turn
  const q = moveQueue(), sent = [], answers = {}; let out = false;
  const press = (how) => { if (moveGoes({ out, walk: out }) === "queued") return q.wait(() => press(how));
    out = true; sent.push(how);
    return new Promise((r) => { answers[how] = r; }).then((a) => { out = false; q.next(); return a; }); };
  const done = press("leave"), next = press("next"), walk = press("start");
  assert.deepEqual(sent, ["leave"], "one move at a time on the wire"); assert.equal(q.size(), 2, "and nothing pressed is dropped");
  answers.leave("closed"); assert.equal(await done, "closed");
  await new Promise((r) => setImmediate(r)); assert.deepEqual(sent, ["leave", "next"], "Next goes as Done's answer lands");
  answers.next("moved"); assert.equal(await next, "moved");
  await new Promise((r) => setImmediate(r)); answers.start("top"); assert.equal(await walk, "top");
  assert.deepEqual(sent, ["leave", "next", "start"]); assert.equal(q.size(), 0); assert.equal(q.next(), false);
  // ...and the buttons are lit for it: Next greys for the Assistant's own turn, never for a walk move that is out
  const view = src("AssistantView.jsx");
  assert.match(view, /nextOff: \(busy && !flight\) \|\| deferring,/);
  // ...and EVERY button that moves the walk on is lit by it, a batch's "All read, next" and a chat's Next with it: greyed by `busy`, they waited
  // for the server's answer, seconds of it on a loaded computer (the owner, 2026-12-31: "never ever let buttons wait")
  assert.doesNotMatch(src("assistantCards.jsx"), /nav\.busy/); assert.match(src("assistantCards.jsx"), /moves && nav\.off \?/);
  assert.match(view, /const nav = \{ busy: actions\.busy, off: actions\.nextOff,/); assert.match(view, /disabled: c\.verb === "next" \? off : busy/);
  assert.equal((view.match(/<BarVerbs /g) || []).length, (view.match(/<BarVerbs [^\n]*off=\{actions\.nextOff\}/g) || []).length);
  // ...and lit is taken: Next on the row drawn at the last press is a step of its own, on the row it was pressed on again the same one
  assert.match(view, /again: !key && walkHow\.current === how && walkFrom\.current === \(currentRef\.current\?\.key \|\| null\)/);
  assert.match(src("CanvasItem.jsx"), /useVerbs\("next", \[\{ id: "next", group: "next", label: btnLabel\("next"\), disabled: !!nextOff,/);
});

test("what Next and Back bring is read ahead first, so their chat is in hand at the press", () => {
  assert.equal(nextMarkerKey({ walk }), "task:3");
  assert.match(src("AssistantView.jsx"), /warmTasks\(\[nextTid, backTid, \.\.\.items/, "one store, one road (taskDetail.warmTasks): Next's row, Back's, then the rail's");
});
