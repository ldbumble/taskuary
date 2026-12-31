// BACK IS WHAT WAS ON THE SCREEN JUST BEFORE THIS (the owner, 2026-12-31: "fix back buttons as well. it's not instant? it's also confusing what back
// goes back to"). It was the rail's row above for a row and the browser's history for anything else. One list now (steps.js): these are the page's
// presses over it - what is drawn at each is decided before the server is asked anything.
import assert from "node:assert/strict";
import test from "node:test";
import { NONE, forget, seen, stepBack, stepName } from "../src/steps.js";

const T = (n, x = {}) => ({ key: `task:${n}`, tid: n, kind: "task", title: `Task ${n}`, ...x });
const fyis = { key: "fyis:msg:4,msg:5", kind: "fyis", title: "2 fyi", members: ["msg:4", "msg:5"], items: [{ key: "msg:4" }, { key: "msg:5" }] };
const report = { key: "report:7", kind: "report", title: "Nightly ledger check" }, idea = { key: "idea:3", kind: "idea", tid: 1, title: "Drop the unused Trainly seats" };
// the page: `show` puts an item on the table (Next, a row, a heading, search, New), null puts it down; `back` presses Back and answers what it drew
const page = () => { let t = NONE; const show = (card, via) => { t = seen(t, card && { card }, { via }); };
  return { show, back: () => { const s = t.behind.at(-1); if (!s) return null; t = stepBack(t); if (s.card) show(s.card); return s.card?.key || s.place; }, close: (card) => { t = forget(t, card); show(null); },
    popped: (card) => { t = seen(t, { card }, { popped: true }); }, name: () => stepName(t.behind.at(-1)), depth: () => t.behind.length }; };

test("Back goes where he came from, step by step, however he got there - never to the row above", () => {
  const p = page(); assert.equal(p.back(), null, "nothing before the first: greyed");
  for (const c of [T(1), T(9), report, fyis, T(3, { closed: true })]) p.show(c);      // the walk, a row far down, Next, a heading, a closed one from search
  assert.deepEqual([p.back(), p.back(), p.back(), p.back(), p.back()], ["fyis:msg:4,msg:5", "report:7", "task:9", "task:1", null], "several presses are several steps");
  p.show(T(2)); assert.equal(p.back(), "task:1", "and from there Next goes forward again, one step behind it");
});

test("the button says where it goes before it is pressed", () => {
  const p = page(); p.show(T(1)); assert.equal(p.name(), "");
  p.show(fyis); assert.equal(p.name(), "Task 1"); p.show(report); assert.equal(p.name(), "2 FYI");
  p.show(report, "#metachat"); p.show(T(4), "#metachat"); assert.equal(p.name(), "MetaChat"); assert.equal(p.back(), "#metachat", "a task opened from MetaChat goes back to it");
});

test("a task he closed is passed over, wherever it stands; read, reminded or handed to an agent it is still a step", () => {
  const p = page(); p.show(T(1)); p.show(T(2)); p.show(T(1)); p.show(T(3));
  p.show(T(1)); p.close(T(1)); p.show(T(4));
  assert.deepEqual([p.back(), p.back(), p.back()], ["task:3", "task:2", null]);
  const q = page(); q.show(T(5)); q.show(null); q.show(T(6)); assert.equal(q.back(), "task:5", "put down by Next or Remind me, then the next one");
});

test("the walk's end goes back to the last item; a press that failed or an item folded away and opened again is no step", () => {
  const p = page(); p.show(T(1)); p.show(T(2)); p.show(null); assert.equal(p.back(), "task:2");
  p.show(null); p.show(T(2)); assert.equal(p.back(), "task:1");
});

test("a row renamed while he looks is the same item; an idea is never the task it names", () => {
  const p = page(); p.show(T(1)); p.show(T(2)); p.show({ ...T(2), key: "review:8", kind: "review" }); p.show(T(2, { key: "agent:2", kind: "agent", title: "Task 2, answered" }));
  assert.equal(p.depth(), 1);
  p.show(T(3)); assert.equal(p.name(), "Task 2, answered", "as it was when he left it");
  const q = page(); q.show(idea); q.show(T(1)); assert.equal(q.back(), "idea:3");
});

test("the window's own Back onto the last step takes it, and does not add one", () => {
  const p = page(); p.show(T(1)); p.show(T(2)); p.show(T(3)); p.popped(T(2)); assert.equal(p.back(), "task:1");
});
