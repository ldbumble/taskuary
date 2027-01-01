// ONE COPY OF A TASK'S CHAT, IN THE SERVER'S ORDER (design gap 2, 2026-12-10): the page kept about ten copies of one task and picked among them
// by when each was asked; a press was guessed, then the task read again four ways. Pinned here: answers fed out of order leave the highest in
// the server's order standing; his press is one POST and no GET, its card settled from the answer's own row; a read taken before the press
// never lights the card again. Invented people only (Erin Blake).
import test from "node:test";
import assert from "node:assert/strict";
import { chatOf, forget, hear, land, put, settle, stream } from "../src/chatStore.js";
import { press } from "../src/press.js";

const mail = { id: "m:1", kind: "arrival", who: "Erin Blake", words: "Is the portal live?" };
const view = (more = {}) => ({ state: "pending", mark: "", waits: true, lit: true, ...more });
const card = (more = {}) => ({ id: "r:4", kind: "card", review: 4, status: "pending", waits: true, component: "act", view: view(), row: { ReviewId: 4, Status: "pending" }, ...more });
// ...every row of the copy that waits on him, by the server's word on each row (`waits`)
const waiting = (tid) => chatOf(tid).items.flatMap((x) => (x.kind === "card" ? [x] : x.cards || [])).filter((c) => c.waits);
const turn = (cards) => ({ id: "t:1", kind: "turn", state: "done", steps: [], cards });
const read = (n, items, more = {}) => ({ rev: `r${n[0]}.${n[1]}`, n, items, pending: [], ...more });

test("a waiting card holds an early or delayed parallel call until the server releases it", () => {
  const tid = 193, a = { id: "a", k: "tool" }, b = { id: "b", k: "tool" };
  const poll = (n, steps, c) => land(tid, read([n, n], [{ ...turn(c ? [c] : []), state: "working", steps }]));
  const push = () => stream(tid, [{ tid, turn: "t:1", step: b }]);
  const ids = () => chatOf(tid).items[0].steps.map((s) => s.id);
  poll(1, [a]);
  push();
  assert.deepEqual(ids(), ["a", "b"]);
  poll(2, [a], card({ after: "a" }));
  assert.deepEqual(ids(), ["a"]);
  push();
  assert.deepEqual(ids(), ["a"]);
  poll(3, [a], card({ after: "a" }));
  assert.deepEqual(ids(), ["a"]);
  poll(4, [a, b], card({ after: "a", status: "approved", waits: false }));
  assert.deepEqual(ids(), ["a", "b"]);
  forget(tid);
});

test("a pre-card push delivered late cannot turn a waiting call into an error", async () => {
  const { eventsOf, turnParts, withCards } = await import("../src/chatStream.js");
  const tid = 194, step = { id: "s:call", k: "tool", name: "mcp__taskuary__propose", status: "in_progress" };
  const waitingTurn = { ...turn([card({ after: step.id })]), state: "waiting", steps: [{ ...step, held: "raised" }] };
  land(tid, read([1, 0], [waitingTurn]));
  for (let i = 0; i < 2; i++) {
    stream(tid, [{ tid, turn: waitingTurn.id, step }]);
    const t = chatOf(tid).items[0];
    const parts = turnParts(eventsOf(withCards(t.steps, t.cards), false));
    assert.ok(!parts.some(p => p.type === "work" && p.steps.some(s => s.status === "error")));
    assert.equal(t.steps[0].held, "raised");
  }
  stream(tid, [{ tid, turn: waitingTurn.id, step: { ...step, status: "failed" } }]);
  assert.equal(chatOf(tid).items[0].steps[0].status, "failed");
  forget(tid);
});

test("a queued start cannot rewind a tool result read after approval", async () => {
  const { eventsOf, turnParts } = await import("../src/chatStream.js");
  const tid = 195, step = { id: "s:call", k: "tool", name: "Read", status: "in_progress" };
  const approved = card({ waits: false, status: "approved", view: view({ waits: false, state: "approved" }) });
  const result = { ...step, status: "completed", output: "Ready" };
  land(tid, read([2, 2], [{ ...turn([approved]), steps: [result] }]));
  for (let i = 0; i < 2; i++) {
    stream(tid, [{ tid, turn: "t:1", step }]);
    const steps = chatOf(tid).items[0].steps;
    const parts = turnParts(eventsOf(steps, false));
    assert.equal(parts.find(p => p.type === "work").steps[0].status, "done");
    assert.deepEqual(steps, [result]);
  }
  stream(tid, [{ tid, turn: "t:1", step: { ...step, status: "failed" } }]);
  assert.equal(chatOf(tid).items[0].steps[0].status, "failed");
  forget(tid);
});

test("a delayed poll or push cannot rewind text, but a real correction can shorten it", () => {
  const tid = 91, said = (wordRev, text) => ({ id: "s:1", k: "said", wordRev, text });
  const poll = (n, step) => land(tid, read([n, n], [{ ...turn([]), state: "working", steps: [step] }]));
  const push = (step) => ({ tid, turn: "t:1", step });
  const words = () => chatOf(tid).items[0].steps.map((s) => s.text);
  poll(1, said(1, "One"));
  stream(tid, [push(said(4, "One two three four")), push(said(3, "One two three"))]);
  poll(2, said(2, "One two"));
  poll(3, said(3, "One two three"));
  assert.deepEqual(words(), ["One two three four"]);
  poll(4, said(5, "Done"));
  const current = chatOf(tid);
  let changes = 0;
  const unsubscribe = hear(tid, () => changes++);
  stream(tid, [push(said(4, "One two three four"))]);
  for (let i = 0; i < 2; i++) {
    assert.equal(stream(tid, [push(said(5, "Done"))]), false, "replaying the poll's words leaves the chat alone");
  }
  assert.deepEqual(words(), ["Done"]);
  assert.equal(changes, 0);
  assert.equal(chatOf(tid), current);
  stream(tid, [push(said(3, "Old")), push(said(6, "OK"))]);
  assert.deepEqual(words(), ["OK"]);
  assert.equal(changes, 1);
  unsubscribe();
  forget(tid);
});

test("a delta that omits the streaming turn cannot acknowledge its pushed words", () => {
  const tid = 92, row = (wordRev, text) => ({ ...turn([]), state: "working", steps: [{ id: "s:1", wordRev, text }] });
  for (const items of [undefined, { rows: { "m:1": { ...mail, words: "Updated" } } }]) {
    land(tid, read([1, 1], [mail, row(1, "One")]));
    stream(tid, [{ tid, turn: "t:1", step: row(4, "One two three four").steps[0] }]);
    assert.equal(land(tid, { since: "r1.1", rev: "r2.2", set: { n: [2, 2] }, items }), "put");
    land(tid, read([3, 3], [mail, row(3, "One two three")]));
    assert.equal(chatOf(tid).items[1].steps[0].text, "One two three four");
    land(tid, { since: "r3.3", rev: "r5.5", set: { n: [5, 5] }, items: { rows: { "t:1": row(5, "Done") } } });
    assert.equal(chatOf(tid).items[1].steps[0].text, "Done");
    forget(tid);
  }
});

test("answers fed out of order draw the highest in the server's order", () => {
  const a = read([3, 100], [mail]), b = read([4, 101], [mail, turn([card()])]), c = read([4, 102], [mail, turn([card()]), { id: "l:2", kind: "line", text: "Thanks." }]);
  const orders = [[a, b, c], [a, c, b], [b, a, c], [b, c, a], [c, a, b], [c, b, a]];
  for (const order of orders) {
    forget(7); for (const d of order) put(7, d);
    assert.equal(chatOf(7), c, order.map((d) => d.rev).join(" > "));
  }
  // ...a poll's answers too: the name alone moves nothing, what moved is applied to the list it named, one said against another list is read whole
  forget(7); put(7, a);
  assert.equal(land(7, { rev: a.rev, same: true }), "same");
  assert.equal(land(7, { since: a.rev, rev: b.rev, same: false, set: { n: b.n }, drop: [], items: { rows: { "t:1": b.items[1] }, order: [[0, 1], "t:1"] } }), "put");
  assert.deepEqual(chatOf(7).items.map((x) => x.id), ["m:1", "t:1"]); assert.deepEqual(chatOf(7).n, b.n);
  assert.equal(land(7, { since: "a-list-not-held", rev: c.rev, same: false, set: {}, drop: [] }), "again");
  assert.equal(land(7, a), "old", "an older answer landing last is not drawn");
  assert.deepEqual(waiting(7).map((k) => [k.review, k.component]), [[4, "act"]], "every row that waits says so and names what draws it");
});

test("approve is one POST and no GET: its card is settled from the answer's own row, and a read taken before the press never lights it again", async () => {
  forget(7);
  const before = read([4, 101], [mail, turn([card()])]);
  put(7, before);
  const calls = [], done = view({ state: "done", mark: "approved", waits: false, lit: false });
  const api = { get: async (u) => { calls.push(["GET", u]); return { data: {} }; },
    post: async (u) => { calls.push(["POST", u]); return { data: { ok: true, status: "approved", view: done, row: { task: 7, review: 4, view: done, waits: false, status: "approved", n: [null, 110] } } }; } };
  const o = await press(api, 4, { verb: "approve" });
  assert.deepEqual(calls, [["POST", "/api/reviews/4/decide"]], "one POST, nothing read");
  assert.equal(o.kind, "ok"); assert.equal(o.settled, true, "the page's one copy says what came of it");
  const k = chatOf(7).items[1].cards[0];
  assert.deepEqual([k.waits, k.status, k.view.mark, k.row.Status], [false, "approved", "approved", "approved"], "its result is on its card, where it stands");
  assert.deepEqual(chatOf(7).items.map((x) => x.id), before.items.map((x) => x.id), "nothing else moved");
  assert.deepEqual(waiting(7), [], "nothing waits");
  // ...a read asked before the press and landing after it is older in the server's order: the card stays settled
  assert.equal(put(7, read([4, 105], [mail, turn([card()])])), false);
  assert.equal(put(7, read([5, 106], [mail, turn([card()])])), false, "...whatever Rev it carries: it was counted before the press's answer");
  assert.equal(chatOf(7).items[1].cards[0].view.mark, "approved");
  // ...and the read the press's own write pushes is newer: it replaces the copy
  const after = read([6, 111], [mail, turn([card({ status: "approved", waits: false, view: done })]), { id: "p:1", kind: "press", text: "You approved it" }]);
  assert.equal(put(7, after), true); assert.equal(chatOf(7), after);
  // ...a second answer of the same press (a double click the server answered `already`) settles nothing twice
  assert.equal(settle({ task: 7, review: 4, view: done, waits: false, status: "approved", n: [null, 110] }), false);
});

test("a press that failed, or one on a chat the page does not hold, settles nothing: its caller reads as before", async () => {
  forget(7); forget(8);
  const api = { post: async () => { throw Object.assign(new Error("down"), { response: { data: { detail: "The server is restarting." } } }); } };
  const o = await press(api, 4, { verb: "approve" });
  assert.equal(o.kind, "error"); assert.ok(!o.settled);
  assert.equal(settle({ task: 8, review: 9, view: view({ waits: false }), waits: false, status: "approved", n: [2, 5] }), false);
});

// THE CARD KEPT BEHIND THE ONE HE PRESSED IS DRAWN THOUGH ITS PUSH IS LOST (locked rules 8 and 10; a review of design gap 2: with the socket up
// the press read nothing again, so the next card waited on a push alone): the press's answer tells whoever reads the chat, once, and that one
// poll by the list's name lands the next card. A read that replaces the list is no press, and asks for nothing
test("a press whose push never arrives still draws the next kept card: its answer asks for one poll by the list's name", async () => {
  forget(7);
  const before = read([4, 101], [mail, turn([card()])]), done = view({ state: "done", mark: "approved", waits: false, lit: false });
  const next = card({ id: "r:5", review: 5, row: { ReviewId: 5, Status: "pending" } }), polls = [];
  // ...the server: a poll naming the list held is answered with what moved since it - the card pressed, settled, and the one kept behind it
  const poll = () => { polls.push(chatOf(7).rev);
    return land(7, { since: before.rev, rev: "r6.111", same: false, set: { n: [6, 111] }, drop: [],
      items: { rows: { "t:1": turn([card({ status: "approved", waits: false, view: done })]), "r:5": next }, order: [[0, 1], "t:1", "r:5"] } }); };
  const off = hear(7, (_, pressed) => { if (pressed) poll(); });
  put(7, before);
  assert.deepEqual(polls, [], "a read landing is no press: nothing is asked again");
  const api = { post: async () => ({ data: { ok: true, status: "approved", view: done, row: { task: 7, review: 4, view: done, waits: false, status: "approved", n: [null, 110] } } }) };
  assert.equal((await press(api, 4, { verb: "approve" })).settled, true);
  assert.deepEqual(polls, [before.rev], "one poll, by the name of the list held - no push came");
  assert.deepEqual(waiting(7).map((k) => k.review), [5], "the card kept behind it waits on his screen; the one pressed stays settled");
  assert.equal(chatOf(7).items[1].cards[0].view.mark, "approved");
  off();
});

// A LONG CHAT OPENS ON ITS NEWEST PART (his task of 2,850 rows, 2027-01-01; server chatlog._part): an older turn stands in its place without its steps
// (`unread`), and the next read, said against that part, brings them. Opened again over the chat read whole, no row loses the steps it was drawn with
test("the older turns' steps come with the next read, in place; a part of the chat answered again takes none of them off a chat read whole", () => {
  forget(8);
  const said = (i) => ({ id: `s${i}`, k: "said", text: `Erin's part ${i} is filed.` }), full = (i, more) => ({ id: `t:${i}`, kind: "turn", state: "done", folded: 3, more: `/o/${i}`, steps: [said(i)], cards: [], ...more });
  const stub = (i, more) => ({ id: `t:${i}`, kind: "turn", state: "done", folded: 0, steps: [], cards: [], unread: 1, ...more }), part = { unread: 2 };
  put(8, { ...read([3, 1], [stub(1), stub(2), full(3)], part), rev: "r3~newest" });
  assert.equal(chatOf(8).unread, 2);
  const newest = chatOf(8).items[2];
  assert.equal(land(8, { since: "r3~newest", rev: "r3", same: false, set: { n: [3, 2] }, drop: ["unread"], items: { rows: { "t:1": full(1), "t:2": full(2) } } }), "put");
  assert.deepEqual([chatOf(8).unread, ...chatOf(8).items.map((x) => [x.id, x.steps.length, x.unread])], [undefined, ["t:1", 1, undefined], ["t:2", 1, undefined], ["t:3", 1, undefined]]);
  assert.equal(chatOf(8).items[2], newest, "the row he was looking at is the row it was: nothing of it is drawn again");
  // ...opened again after a write: the newest part says what is new, a card among it, and every older row keeps its steps - the very row, where it stands
  const was = chatOf(8).items;
  put(8, { ...read([4, 3], [stub(1), stub(2, { cards: [card({ status: "passed" })] }), full(3), full(4)], part), rev: "r4~newest" });
  assert.equal(chatOf(8).items[0], was[0], "a row that says the same is the row held");
  assert.deepEqual(chatOf(8).items.map((x) => [x.steps.length, x.folded, x.more]), [1, 2, 3, 4].map((i) => [1, 3, `/o/${i}`]));
  assert.equal(chatOf(8).items[1].cards[0].status, "passed", "what the part does say of an older row stands");
  assert.equal(chatOf(8).unread, 2, "and the rest is still asked for: what was held may have moved");
  forget(8);
});
