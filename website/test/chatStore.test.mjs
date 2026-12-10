// ONE COPY OF A TASK'S CHAT, IN THE SERVER'S ORDER (design gap 2, 2026-12-10): the page kept about ten copies of one task and picked among them
// by when each was asked; a press was guessed, then the task read again four ways. Pinned here: answers fed out of order leave the highest in
// the server's order standing; his press is one POST and no GET, its card settled from the answer's own row; a read taken before the press
// never lights the card again. Invented people only (Erin Blake).
import test from "node:test";
import assert from "node:assert/strict";
import { chatOf, forget, HELD_FOR, land, painted, put, settle, waiting } from "../src/chatStore.js";
import { press } from "../src/press.js";

const mail = { id: "m:1", kind: "arrival", who: "Erin Blake", words: "Is the portal live?" };
const view = (more = {}) => ({ state: "pending", mark: "", waits: true, lit: true, ...more });
const card = (more = {}) => ({ id: "r:4", kind: "card", review: 4, status: "pending", waits: true, component: "act", view: view(), row: { ReviewId: 4, Status: "pending" }, ...more });
const turn = (cards) => ({ id: "t:1", kind: "turn", state: "done", steps: [], cards });
const read = (n, items, more = {}) => ({ rev: `r${n[0]}.${n[1]}`, n, items, pending: [], ...more });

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

test("a chat paints the copy held only if it was asked a moment ago or nothing was written since - an older one spins until its read lands", () => {
  // the owner, 2026-11-13: a long task opened on messages from his last visit, the rest coming in after
  forget(7);
  const now = 1_000_000, d = read([3, 100], [mail]);
  assert.equal(painted(7, () => false, now), null, "nothing held: it spins");
  put(7, d, now - 2000);
  assert.equal(painted(7, () => false, now), d, "asked a moment ago: drawn again as its session starts, no blank beat");
  assert.equal(painted(7, () => false, now + HELD_FOR), null, "from his last visit, and the socket cannot say nothing moved: it spins");
  assert.equal(painted(7, (tid, at) => tid === 7 && at === now - 2000, now + HELD_FOR), d, "...but the socket says nothing was written since it was asked: it stands");
  forget(7);
});
