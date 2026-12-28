// METACHAT'S OWN CHOICES (metachat.js): which decision its line advertises, what its history holds, and which card of a chat a decision is. Invented.
import test from "node:test";
import assert from "node:assert/strict";
import { askIn, cardIn, countsLine, isDown, showIn, slotsOf, waitingOf, wants } from "../src/metachat.js";
import { ADDRESS_OF, canvasRequestFromHash, placeOf, VIEW_AT } from "../src/canvasLinks.js";

const d = (id, kind = "approval", more = {}) => ({ id, tid: Number(id.slice(2)), kind, what: "the email to gail@northwind.example", rids: [Number(id.slice(2))], ...more });
const A = d("rv1"), B = d("rv2"), Q = d("rv3", "question", { what: "Which plan should I renew?" });

test("the line advertises the first that waits, never the one on his table, and counts the others", () => {
  assert.deepEqual(waitingOf([A, B, Q]), { next: A, others: 2, rest: [A, B, Q] });
  assert.deepEqual(waitingOf([A, B, Q], "rv1"), { next: B, others: 1, rest: [B, Q] });
  assert.deepEqual(waitingOf([A], "rv1"), { next: null, others: 0, rest: [] });
});

test("Show puts a decision at the foot once; one on the table does not move", () => {
  const h = showIn(showIn([], A), Q);
  assert.deepEqual(h.map((x) => x.id), ["rv1", "rv3"]);
  assert.equal(showIn(h, Q), h);
  assert.deepEqual(showIn(h, A).map((x) => x.id), ["rv3", "rv1"]);
});

test("one card waits on his table: another shown puts it down, and what was settled stays a card", () => {
  const h = [A, B, Q], none = new Set();
  assert.equal(isDown(h, A, [A, Q], none), true);
  assert.equal(isDown(h, B, [A, Q], none), false, "settled: no longer waiting");
  assert.equal(isDown(h, A, [A, Q], new Set(["rv1"])), false, "pressed, and the count not read again yet");
  assert.equal(isDown(h, Q, [A, Q], none), false, "the one on the table");
});

test("a decision is its own card of the chat, by its reviews: in a turn, on a row of its own, in a set, and settled", () => {
  const list = { items: [{ kind: "line", id: "a:1" }, { kind: "turn", id: "t:1", cards: [{ id: "r:1", review: 1, status: "approved" }, { id: "r:2", review: 2, status: "pending" }] },
    { kind: "card", id: "r:5", review: 5, rows: [{ ReviewId: 6 }] }] };
  assert.equal(cardIn(list, A).id, "r:1"); assert.equal(cardIn(list, A).status, "approved", "pressed elsewhere: its outcome, never another card");
  assert.equal(cardIn(list, d("rv6")).id, "r:5");
  assert.equal(cardIn(list, d("rv9")), null); assert.equal(cardIn(null, A), null);
});

test("a question with no card of its own is what the agent asked, by its request", () => {
  const q = { id: "ask:4:r1", request: "r1" };
  assert.equal(askIn({ asked: { "t:1": [{ request_id: "r1", answer: "Basic" }] } }, q).answer, "Basic");
  assert.equal(askIn({ asked: {}, asking: { request_id: "r1", text: "Which?" } }, q).open, true);
  assert.equal(askIn({ asked: {}, asking: { request_id: "r2" } }, q), null);
});

test("a letter keeps its Don't send: its to-do is read off its own row", () => {
  assert.deepEqual(slotsOf({ row: { ReviewId: 1, Kind: "slot", Deliver: '{"slot":"5a40"}' } }), { 1: { id: "5a40" } });
  assert.deepEqual(slotsOf({ row: { ReviewId: 1, Kind: "action", Deliver: "" } }), {});
});

test("its words: what he is asked, and every count said", () => {
  assert.equal(wants(A), "Approve the email to gail@northwind.example"); assert.equal(wants(Q), "Which plan should I renew?");
  assert.deepEqual(countsLine({ counts: { tasks: 2, reports: 1, fyis: 0 }, agents: [{ working: true }, { working: false }], decisions: [A] }),
    ["2 tasks", "1 report", "0 FYIs", "1 agent working", "1 waiting on you"]);
});

test("its address is a view's own, never a page of the canvas", () => {
  assert.equal(VIEW_AT["#metachat"], "MetaChat"); assert.equal(ADDRESS_OF.MetaChat, "#metachat");
  assert.equal(placeOf("#metachat"), "#metachat"); assert.equal(canvasRequestFromHash("#metachat"), null);
});
