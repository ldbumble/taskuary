// METACHAT'S OWN CHOICES (metachat.js): which decision its line advertises, what its history holds, and which card of a chat a decision is. Invented.
import test from "node:test";
import assert from "node:assert/strict";
import { askIn, cardIn, firstOf, headline, isDown, isOver, landedOver, nextOf, retryIn, settledIn, showIn, slotsOf, threadsOf, wants } from "../src/metachat.js";
import { ADDRESS_OF, inMenu, canvasRequestFromHash, placeOf, VIEW_AT } from "../src/canvasLinks.js";

const d = (id, kind = "approval", more = {}) => ({ id, tid: Number(id.slice(2)), kind, what: "the email to gail@northwind.example", rids: [Number(id.slice(2))], ...more });
const A = d("rv1"), B = d("rv2"), Q = d("rv3", "question", { what: "Which plan should I renew?" });

test("the line advertises the first that waits, never the one on his table", () => assert.deepEqual([nextOf([A, B, Q]), nextOf([A, B, Q], "rv1"), nextOf([A], "rv1")], [A, B, null]));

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
  const q = { id: "ask:4:r1", request: "r1", target: "q1" };
  assert.equal(askIn({ asked: { "t:1": [{ request_id: "r1", target: "q1", answer: "Basic" }] } }, q).q.answer, "Basic");
  assert.equal(askIn({ asked: {}, asking: { request_id: "r1", target: "q1", text: "Which?" } }, q).q.open, true);
  assert.equal(askIn({ asked: {}, asking: { request_id: "r2" } }, q), null);
});

test("the same words asked again are this asking of them, never yesterday's answer, and come with the questions of their turn", () => {
  const list = { asked: { "t:1": [{ request_id: "r1", target: "r1#0", answer: "Basic" }], "t:9": [{ request_id: "r1", target: "r1#1", open: true }, { request_id: "r2", target: "r2#0", open: true }] },
    asking: { request_id: "r1", target: "r1#1", resting: true } };
  const now = askIn(list, { request: "r1", target: "r1#1" }), was = askIn(list, { request: "r1", target: "r1#0" });
  assert.deepEqual([now.q.open, now.qs.length], [true, 2]); assert.deepEqual([was.q.answer, was.qs.length], ["Basic", 1]);
});

test("an ask to land is its own card, and an older one is over once another came", () => {
  const at = (id) => ({ kind: "card", id, what: "land" }), list = { items: [at("land:1"), at("land:2")] }, land = (key) => ({ sort: "land", key });
  assert.equal(cardIn(list, land("land:1")).id, "land:1"); assert.equal(cardIn(list, land("land:3")), null, "not in this list yet: never another's");
  assert.deepEqual([landedOver(list, at("land:1")), landedOver(list, at("land:2"))], [true, false]);
});

test("settled is said by its own card alone; a send on its way is still read, and so is a post to check", () => {
  const c = (status, view = {}) => ({ status, view });
  assert.equal(settledIn(null, null, d("rv1", "approval", { state: "pending" }), false), false, "a list without it settles nothing");
  assert.equal(settledIn(c("approved"), null, d("rv1", "approval", { state: "pending" }), true), true, "pressed, the count not read again yet");
  assert.equal(settledIn(c("approved"), null, d("rv1", "approval", { state: "check" }), true), false, "his Check is still owed");
  const tried = { ...c("pending"), tried: true };
  assert.equal(settledIn(tried, null, d("rv1", "approval", { state: "pending" }), true), true, "pressed and did not go: it stays in the history, never put down as unpressed");
  assert.equal(isOver(tried, null, true), false, "...and its task is still read: Try again is his");
  assert.deepEqual([c("approved", { state: "pressed" }), c("approved", { state: "done", post: "unconfirmed" }), c("approved", { state: "done" })].map((x) => isOver(x)), [false, false, true]);
  const failed = c("approved", { state: "failed" }); assert.deepEqual([isOver(failed, null, true), isOver(failed, null, false)], [false, true], "one that failed is his while the server says so");
});

test("a read that failed is asked again for good, further apart up to half a minute", () => assert.deepEqual([1, 2, 3, 4, 5, 60].map(retryIn), [3000, 6000, 12000, 24000, 30000, 30000]));

test("a letter keeps its Don't send: its to-do is read off its own row", () => {
  assert.deepEqual(slotsOf({ row: { ReviewId: 1, Kind: "slot", Deliver: '{"slot":"5a40"}' } }), { 1: { id: "5a40" } });
  assert.deepEqual(slotsOf({ row: { ReviewId: 1, Kind: "action", Deliver: "" } }), {});
});

test("its words: what he is asked, and the top in one sentence", () => {
  assert.equal(wants(A), "Approve the email to gail@northwind.example"); assert.equal(wants(Q), "Which plan should I renew?");
  assert.equal(wants(d("rv1", "approval", { what: "the LinkedIn post", state: "check" })), "Check whether the LinkedIn post went up");
  assert.equal(wants(d("p1", "approval", { sort: "permit", what: "Run npm install" })), "Its terminal asks your permission: Run npm install");
  const on = (n) => Array.from({ length: n }, () => ({ state: "working" }));
  assert.deepEqual(headline({ agents: [...on(2), { state: "you" }], decisions: [A, B] }), { needs: "Two things need you.", rest: "2 agents are working." });
  assert.deepEqual(headline({ agents: on(1), decisions: [A] }), { needs: "One thing needs you.", rest: "1 agent is working." });
  assert.deepEqual(headline({ agents: [], decisions: [] }), { needs: "", rest: "Nothing needs you." }); assert.equal(headline({ agents: on(1), decisions: [] }).rest, "Nothing needs you. 1 agent is working.");
});

test("a thread is its turns over the last hour: it runs to now at work, stops where it waits on him, and says only what is recorded", () => {
  const now = 100000, at = (m) => now - m * 60, a = (tid, state, more) => ({ tid, title: `T${tid}`, state, word: "", hint: "", since: 0, runs: [], marks: [], step: null, ...more });
  const step = { id: "c1", name: "Read", args: { file_path: "C:/w/notes.md" }, at: at(1), status: "in_progress" };
  const [you, work, bare, done] = threadsOf({ decisions: [A], agents: [a(1, "you", { since: at(6), runs: [[at(90), null]], marks: [at(70), at(30), at(3)] }), a(2, "working", { since: at(15), runs: [[at(45), at(30)], [at(15), null]], step }),
    a(3, "working", { since: at(12), hint: "Trying again" }), a(4, "done", { since: at(12), word: "agent done", runs: [[at(24), at(12)]] })] }, now);
  assert.deepEqual([you.head, you.bars, you.doing, you.ticks.map((x) => x.x)], [90, [{ left: 0, width: 90, live: false }], "Approve the email to gail@northwind.example", [50]], "nothing drawn after it stopped");
  assert.deepEqual([work.head, work.bars], [100, [{ left: 25, width: 25, live: false }, { left: 75, width: 25, live: true }]]); assert.match(work.doing, /^Reading .*notes\.md/);
  assert.deepEqual([bare.doing, bare.bars], ["Trying again", [{ left: 80, width: 20, live: true }]]); assert.deepEqual([done.doing, done.head, done.wait], ["Agent done, 12m ago", 80, null]);
  assert.deepEqual([firstOf([you, work, done], true).map((x) => x.tid), firstOf(Array(8).fill(work), false).length], [[1], 6]);
  assert.deepEqual(firstOf([work, done], true, 4).map((x) => x.tid), [4], "pressed on a phone: its row stays while its card is on the table");
});

test("its tab is not in the menu until it is turned on (canvasLinks.METACHAT_TAB), and never in the website's demo", () => {
  assert.deepEqual([inMenu("metachat"), inMenu("metachat", { dev: true }), inMenu("metachat", { meta: true }), inMenu("metachat", { meta: true, demo: true })], [false, false, true, false]);
  assert.deepEqual([inMenu("chat"), inMenu("game"), inMenu("board"), inMenu("board", { dev: true })], [true, true, false, true]);
});

test("its address is a view's own, never a page of the canvas", () => {
  assert.equal(VIEW_AT["#metachat"], "MetaChat"); assert.equal(ADDRESS_OF.MetaChat, "#metachat");
  assert.equal(placeOf("#metachat"), "#metachat"); assert.equal(canvasRequestFromHash("#metachat"), null);
});
