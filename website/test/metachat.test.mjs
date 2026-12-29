// METACHAT'S OWN CHOICES (metachat.js): what each of his agents' rows says, what its history holds, and which card of a chat a decision is. Invented.
import test from "node:test";
import assert from "node:assert/strict";
import { agentsOf, askIn, boxFor, cameOf, cardIn, fanOf, headline, isDown, isOver, laid, landedOver, lineFor, newsBy, saidOf, saysOf, receiptOf, retryIn, settledIn, slotsOf, wants } from "../src/metachat.js";
import { ADDRESS_OF, inMenu, canvasRequestFromHash, placeOf, VIEW_AT } from "../src/canvasLinks.js";

const d = (id, kind = "approval", more = {}) => ({ id, tid: Number(id.slice(2)), kind, what: "the email to gail@northwind.example", rids: [Number(id.slice(2))], ...more });
const A = d("rv1"), B = d("rv2"), Q = d("rv3", "question", { what: "Which plan should I renew?" });

test("his agents as they stand: who needs him says what for, who works says on what, who is done says so", () => {
  const now = 1798300000000, at = now / 1000 - 300, of = (x) => Object.values(agentsOf(x, now)).map((g) => g.map((r) => [r.title, r.says, r.at]));
  assert.deepEqual(of({ decisions: [{ ...Q, title: "Expense tool", since: at }, { ...A, title: "Offsite", sort: "email", state: "pending" }, { ...B, title: "Venue", sort: "email", state: "failed" }], done: [{ tid: 9, title: "Spend by site", since: at, said: "The report is ready.\nThree sites are over." }],
    working: [{ tid: 5, ref: "TQ-0005", title: "Card feed", since: at, step: { id: "w1", name: "Read", args: { file_path: "exports/november.csv" }, status: "in_progress" } }, { tid: 6, ref: "TQ-0006", title: "", since: 0, step: null }] }),
  [[["Expense tool", "Which plan should I renew?", "5m"], ["Offsite", "The email to gail@northwind.example is ready to send.", ""], ["Venue", "Look at the email to gail@northwind.example: it did not go.", ""]],
    [["Card feed", "Reading november.csv", "5m"], ["TQ-0006", "Reading the task", ""]], [["Spend by site", "The report is ready.", "5m"]]]);
  const acp = { id: "w2", name: "Read", title: "Read the reconciliation notes", tool_kind: "read", paths: ["notes.md"], args: {}, status: "in_progress" };
  assert.equal(agentsOf({ working: [{ tid: 7, step: acp }] }, now).work[0].says, "Reading the reconciliation notes");
  assert.deepEqual(agentsOf(null), { you: [], work: [], done: [] });
});
test("what they say in it: not the one whose card is on his table, nor work he was told of or brought already", () => {
  const all = agentsOf({ decisions: [A, B], done: [{ tid: 7 }, { tid: 8 }, { tid: 9 }] }), who = (...x) => saysOf(all, ...x).map((r) => r.id || r.tid);
  assert.deepEqual(who(), [7, 8, 9, "rv1", "rv2"]); assert.deepEqual(who([{ item: { tid: 7 } }, { news: [{ tid: 8 }] }], "rv1"), [9, "rv2"]);
});
test("every line at work runs into the one row, and opened each goes straight to its own", () => {
  for (const n of [1, 4, 12]) {
    const end = (d) => Number(d.split(" ").at(-1)), folded = fanOf(n, { left: 340, t: 0, mid: 22, high: 34 }), open = fanOf(n, { left: 340, t: 1, mid: 400, high: 34 });
    assert.ok(folded.every((l) => end(l.d) === 22)); assert.equal(new Set(folded.map((l) => l.y)).size, n, "each its own line"); assert.ok(Math.max(...folded.map((l) => Math.abs(l.y - 22))) <= 42);
    open.forEach((l, i) => assert.deepEqual([end(l.d), l.y], [34 * (i + 0.5) + 3, 34 * (i + 0.5) + 3]));
  }
});
test("one card waits on his table: one passed by is a line, and what was settled stays a card", () => {
  const r = (id, x) => ({ id, role: "shown", d: x }), none = new Set();
  assert.equal(isDown(r("s1", A), "s3", [A, Q], none), true);
  assert.equal(isDown(r("s2", B), "s3", [A, Q], none), false, "settled: no longer waiting");
  assert.equal(isDown(r("s1", A), "s3", [A, Q], new Set(["rv1"])), false, "pressed, and the count not read again yet");
  assert.equal(isDown(r("s3", Q), "s3", [A, Q], none), false, "the one on the table");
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
  assert.equal(wants(d("t1", "approval", { sort: "trust", what: "You have not trusted Gail Moreno yet: nothing runs on this until you do." })), "You have not trusted Gail Moreno yet: nothing runs on this until you do.");
  assert.equal(wants(d("p1", "approval", { sort: "permit", what: "Run npm install" })), "Its terminal asks your permission: Run npm install");
  assert.deepEqual(headline({ working: [1, 2], decisions: [A, B], on_you: 2 }), { needs: "Two things need you.", rest: "2 agents are working." });
  assert.deepEqual(headline({ working: [1], decisions: [], on_you: 1 }), { needs: "One thing needs you.", rest: "1 agent is working." });
  assert.deepEqual(headline({ working: [], decisions: [] }), { needs: "", rest: "No waiting cards." }); assert.equal(headline({ working: [1], decisions: [] }).rest, "No waiting cards. 1 agent is working.");
  assert.equal(headline({ working: [], decisions: [A] }).rest, "", "a card just raised, the count a beat behind it: never said to be clear");
  assert.deepEqual([headline({}, true), headline({ on_you: 1 }, true)], [{ needs: "", rest: "Not up to date." }, { needs: "One thing needs you.", rest: "Not up to date." }]);
});

test("what is said and what was brought up stand in the order they came, one decision at its newest place alone", () => {
  const talk = [{ id: "s1", role: "shown", d: A }, { id: "l1", role: "user", text: "Hi", state: "done" }, { id: "c2", role: "assistant", text: "Hello" }, { id: "s2", role: "shown", item: { key: "k" } }, { id: "s3", role: "shown", d: A },
    { id: "l2", role: "user", text: "Book it", state: "has", ref: "TQ-0003", title: "Venue" }];
  assert.deepEqual(laid(talk).map((x) => (x.shown ? x.shown.id : x.under ? `under ${x.under.id}` : x.rows.map((r) => r.id).join("+"))), ["l1+c2", "s2", "s3", "l2", "under l2"]);
});

test("what his moving on did is said once, with why", () => {
  assert.deepEqual([{ did: "closed", why: "Erin says it works." }, { did: "kept", why: "it has to-dos open" }, { did: "gone" }, { did: "read", undone: true }].map((came) => cameOf({ came })), ["Closed: Erin says it works.", "Stays open: it has to-dos open.", "", "It is back."]);
  assert.equal(cameOf({}), "");
});

test("what informs him is told under what it is, in the order it came, and never an empty word beside it", () => {
  const news = [{ key: "a", under: "Finished" }, { key: "b", under: "FYI" }, { key: "c", under: "FYI" }];
  assert.equal(cameOf({ news, came: { did: "read", keys: ["a"] } }), "1 of 3 marked read."); assert.equal(cameOf({ news, came: { did: "read", keys: ["a", "b", "c"] } }), "Marked read.");
  assert.deepEqual(newsBy([...news, { key: "d", under: "Finished" }]).map((g) => g.items.length), [2, 2], "more of it later goes under the heading it has");
  assert.deepEqual(newsBy(news).map((g) => [g.under, g.items.map((c) => c.key)]), [["Finished", ["a"]], ["FYI", ["b", "c"]]]);
  assert.deepEqual([{ who: "Erin Blake", preview: "Back on Monday", why: "information" }, { summary: "All match", preview: "Reconcile" }, {}].map(saidOf), ["Erin Blake · Back on Monday", "All match", ""]);
});

test("the box answers the question on his table while it waits; words typed for one that is over stay on it", () => {
  const no = () => false;
  assert.equal(boxFor(Q, [Q], no), Q); assert.equal(boxFor(A, [A], no), null, "a card is pressed, never typed at");
  assert.equal(boxFor(Q, [], no), null); assert.equal(boxFor(Q, [], () => true), Q);
});

test("a receipt says what is on file and no more", () => {
  assert.equal(receiptOf({ state: "has", ref: "TQ-0003", title: "Venue" }), "Sent to the agent on TQ-0003 Venue."); assert.equal(receiptOf({ state: "waiting", ref: "TQ-0003", title: "Venue" }), "Waiting for the agent on TQ-0003 Venue.");
  assert.match(receiptOf({ state: "failed", ref: "TQ-0003", title: "Venue", among: [], why: "That task is closed." }), /^Not sent to .*That task is closed\.$/); assert.equal(receiptOf({ state: "failed", why: "The disk is full." }), "The disk is full.");
  for (const s of ["unsure", "stopped", "waiting", "trust"]) assert.doesNotMatch(receiptOf({ state: s, ref: "TQ-0003", title: "Venue" }), /^Sent/);
});

test("the same words and files sent again are the same line, and changed ones another", () => {
  let n = 0; const name = () => `l${++n}`, a = lineFor(null, { text: "and now?", attachments: ["C:/x/a.pdf"] }, name);
  assert.equal(lineFor(a, { text: "and now?", attachments: ["C:/x/a.pdf"] }, name).line_id, "l1");
  // ...said of what stood on his table when he first pressed, and still said of it when it goes again
  const m = lineFor(null, { text: "Move on" }, name, { at: "s1" }); assert.equal(m.at, "s1"); assert.equal(lineFor(m, { text: "Move on" }, name, { at: "s2" }), m);
  for (const more of [{ text: "and then?" }, { attachments: [] }, { ask: true }, { to: 4 }]) assert.notEqual(lineFor(a, { text: "and now?", attachments: ["C:/x/a.pdf"], ...more }, name).line_id, "l1");
});

test("its tab is in the menu for everyone, and never in the website's demo", () => {
  assert.deepEqual([inMenu("metachat"), inMenu("metachat", { dev: true }), inMenu("metachat", { demo: true })], [true, true, false]);
  assert.deepEqual([inMenu("chat"), inMenu("game"), inMenu("board"), inMenu("board", { dev: true })], [true, true, false, true]);
});

test("its address is a view's own, never a page of the canvas", () => {
  assert.equal(VIEW_AT["#metachat"], "MetaChat"); assert.equal(ADDRESS_OF.MetaChat, "#metachat");
  assert.equal(placeOf("#metachat"), "#metachat"); assert.equal(canvasRequestFromHash("#metachat"), null);
});

test("a card that waits is always said, though the number every surface counts by has not caught up", () => {
  assert.equal(headline({ decisions: [A], on_you: 0 }).needs, "1 card waits for you."); assert.equal(headline({ decisions: [A], on_you: 0 }).rest, "");
});

test("New opened with his words in it: its kind and the words, as he wrote them", () => {
  assert.deepEqual(canvasRequestFromHash(`#new-task&kind=note&text=${encodeURIComponent("the hall & bar + 2")}`).state, { kind: "note", text: "the hall & bar + 2" });
});
