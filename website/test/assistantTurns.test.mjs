import test from "node:test";
import assert from "node:assert/strict";
import { actReceipt, mergeDurableTurns, placeLine } from "../src/assistantTurns.js";

test("durable chat turns reconcile with their optimistic bubbles instead of drawing twice", () => {
  const local = [
    { id: "u100", role: "user", text: "skip it" },
    { id: "a101", role: "assistant", text: "Tomorrow, then." },
  ];
  const durable = [
    { id: 1141, role: "user", text: "skip it" },
    { id: 1142, role: "assistant", text: "Tomorrow, then." },
  ];
  const result = mergeDurableTurns(local, durable);
  assert.equal(result.messages.length, 2);                     // one bubble each, not two
  assert.deepEqual(result.messages.map((m) => m.text), ["skip it", "Tomorrow, then."]);
  assert.deepEqual(result.messages.map((m) => m.commentId), [1141, 1142]);
  assert.deepEqual(result.added, []);
});

// AssistantView renders the chat as `shown.map((m) => <Line key={m.id} …>)`. A key that changes under
// a line unmounts it and mounts a new one, which tore down the card inside it and drew it again - the
// flicker every message did on the first freshness read after it was sent.
test("reconciling never changes the key a line is already drawn under", () => {
  const local = [
    { id: "u100", role: "user", text: "next" },
    { id: "a101", role: "assistant", text: "A report landed.", card: { key: "report:9", kind: "report" } },
  ];
  const durable = [
    { id: 1141, role: "user", text: "next" },
    { id: 1142, role: "assistant", text: "A report landed.", card: { key: "report:9", kind: "report" } },
  ];
  const once = mergeDurableTurns(local, durable);
  assert.deepEqual(once.messages.map((m) => m.id), ["u100", "a101"]);
  // ...and the second read is a no-op: nothing re-matched, nothing appended, no key moved
  const twice = mergeDurableTurns(once.messages, durable);
  assert.deepEqual(twice.messages.map((m) => m.id), ["u100", "a101"]);
  assert.deepEqual(twice.added, []);
});

test("repeated intentional turns with distinct durable ids are preserved", () => {
  const durable = [
    { id: 1, role: "user", text: "yes" },
    { id: 2, role: "assistant", text: "Okay." },
    { id: 3, role: "user", text: "yes" },
  ];
  assert.deepEqual(mergeDurableTurns(durable, durable).messages, durable);
});

test("new server-side events are appended and reported as fresh", () => {
  const old = [{ id: 1, role: "assistant", text: "Working." }];
  const incoming = [...old, { id: 2, role: "assistant", text: "New message arrived." }];
  const result = mergeDurableTurns(old, incoming);
  assert.deepEqual(result.messages, incoming);
  assert.deepEqual(result.added, [incoming[1]]);
});

test("an answer keeps its verbs when the server's text-only copy comes back - Next is never lost", () => {
  const chips = [{ verb: "reply", label: "Reply" }, { verb: "next", label: "Next" }];
  const { messages } = mergeDurableTurns([{ id: "a1", role: "assistant", text: "Erin sent it.", chips }],
    [{ id: 51, role: "assistant", text: "Erin sent it.", options: [], card: null }]);
  assert.deepEqual(messages[0].chips, chips);
});

test("the receipt drawn at the click and the server's recorded line are one turn", () => {
  const { messages, added } = mergeDurableTurns([{ id: "r1", role: "receipt", text: "Done - Put it on my list.", tid: 9, ref: "TQ-0009" }],
    [{ id: 52, role: "assistant", text: "Done - Put it on my list.", card: null }]);
  assert.equal(messages.length, 1); assert.deepEqual(added, []);
  assert.equal(messages[0].role, "receipt"); assert.equal(messages[0].ref, "TQ-0009");
  // ...but a line that carries a card (the undo offer) is its own turn
  assert.equal(mergeDurableTurns([{ id: "r2", role: "receipt", text: "Done." }], [{ id: 53, role: "assistant", text: "Done.", card: { kind: "proposal" } }]).messages.length, 2);
});

test("a card put down on the page stays down when the server's copy of its turn arrives", () => {
  // the owner, 2026-10-02: "if you click all read next on fyi mail too quickly it reopens the same 4 again before
  // disappearing" - the freshness read swapped the folded bubble for the durable turn and dropped its `done` mark
  const card = { key: "fyis:processing:p1,processing:p2", kind: "fyis" };
  const local = [{ id: "a201", role: "assistant", text: "2 things people told you.", card, done: true }];
  const durable = [{ id: 1301, role: "assistant", text: "2 things people told you.", card }];
  const merged = mergeDurableTurns(local, durable).messages;
  assert.equal(merged.length, 1);
  assert.equal(merged[0].done, true);
  assert.equal(merged[0].commentId, 1301);
});

test("the day's opener filled in its place is redrawn where it stands, not skipped by id", () => {
  const local = [{ id: 7, role: "assistant", text: "Good morning.", card: { kind: "brief", reading: true } },
    { id: "u1", commentId: 8, role: "user", text: "Walk me through my tasks" }];
  const { messages, added } = mergeDurableTurns(local, [
    { id: 7, role: "assistant", text: "Good morning. Three came in.", card: { kind: "brief", away: "Overnight: 3 came in." } },
    { id: 8, role: "user", text: "Walk me through my tasks" }]);
  assert.deepEqual(messages.map((m) => m.id), [7, "u1"]);
  assert.equal(messages[0].card.away, "Overnight: 3 came in.");
  assert.equal(added.length, 0);
});

test("a failed press's receipt is the server's recorded line even when that line carries its way on", () => {
  // concierge.receipt_turn records a failure WITH its chips as a words card: read as a turn of its own, it drew twice (re-audit, 2026-10-18)
  const text = "Not done - the agent did not start. TQ-0007 is where it was.";
  const local = [{ id: "r200", role: "receipt", status: "error", text, chips: [{ verb: "next", label: "Next" }] }];
  const durable = [{ id: 901, role: "assistant", text, card: { kind: "words", chips: [{ verb: "retry", label: "Try again" }] } }];
  const out = mergeDurableTurns(local, durable).messages;
  assert.equal(out.length, 1);
  assert.equal(out[0].role, "receipt");
  assert.equal(out[0].commentId, 901);
});

// SWAP, NEVER CLEAR (G8, 2026-10-20): an item shown before was opened again - placeLine moved its line to the end and kept the old
// line's id as an alias - and the read that matched the new line to its durable turn dropped that alias. The next read found the old
// line unknown, pushed it at the end, and oneCopy kept it: the item before came back live on the table while the rail rang the new one
test("a line that replaced an item's older line keeps that line's id through every read, so the old line never comes back last", async () => {
  const { placeLine } = await import("../src/assistantTurns.js");
  const card = (key) => ({ key, kind: "todo" });
  const old = [{ id: 33, role: "assistant", text: "Erin asked for the August numbers.", card: card("processing:a") },
    { id: 38, role: "assistant", text: "Ray asked about the cutover.", card: card("processing:b") }];
  // the walk opens item a again, then item b again - each from the server's turn, with its own words
  let m = placeLine(old, { id: "a1", role: "assistant", text: "Erin asked for the August numbers (2h ago).", card: card("processing:a") });
  const durable1 = [...old, { id: 41, role: "assistant", text: "Erin asked for the August numbers (2h ago).", card: card("processing:a") }];
  m = mergeDurableTurns(m, durable1).messages;
  assert.deepEqual(m.find((x) => x.id === "a1").alias, [33], "the old line's id is still one of its names");
  m = placeLine(m, { id: "a2", role: "assistant", text: "Ray asked about the cutover (1h ago).", card: card("processing:b") });
  const durable2 = [...durable1, { id: 42, role: "assistant", text: "Ray asked about the cutover (1h ago).", card: card("processing:b") }];
  for (let read = 0; read < 3; read++) m = mergeDurableTurns(m, durable2).messages;
  assert.equal(m.at(-1).card.key, "processing:b", "the item the walk brought last is the last line - the one on the table");
  assert.equal(m.filter((x) => x.card?.key === "processing:a").length, 1);
});

// AN ITEM OPENED TWICE BEFORE ONE READ (railwalk.open records each opening): the server has two lines for it, the page one - and the page
// opened since (a connection's card) stays the last line; the newer line was pushed after it and took the canvas (the search walk)
test("an item opened twice before one read is one line, and the page opened after it stays last", async () => {
  const { placeLine } = await import("../src/assistantTurns.js");
  const card = { key: "processing:x", kind: "fyi" };
  let m = [{ id: "a1", role: "assistant", text: "Opened TQ-0023.", card }, { id: "a2", role: "assistant", text: "Opened TQ-0022.", card: { key: "processing:y", kind: "fyi" } }];
  m = [...placeLine(m, { id: "a3", role: "assistant", text: "Opened TQ-0023.", card }), { id: "b1", role: "browse", area: "connections" }];
  const durable = [{ id: 12, role: "assistant", text: "Opened TQ-0023.", card }, { id: 14, role: "assistant", text: "Opened TQ-0022.", card: { key: "processing:y", kind: "fyi" } },
    { id: 16, role: "assistant", text: "Opened TQ-0023.", card }];
  const { messages, added } = mergeDurableTurns(m, durable);
  assert.deepEqual(messages.map((x) => x.id), ["a2", "a3", "b1"]);
  assert.deepEqual(added, []);
  assert.deepEqual(mergeDurableTurns(messages, durable).messages.map((x) => x.id), ["a2", "a3", "b1"], "and on every read after");
});

// AN ITEM'S LINE DRAWN AGAIN BEFORE ANY READ MATCHED IT (flow-walk, 2026-11-03): Back opened TQ-0001 ("Opened TQ-0001."), Next came back
// over it ("Next up: TQ-0001.") and walked on into the fyi, all between two 30 s reads. The page's first line was replaced before a read
// gave it its server id, so the next read found that turn unknown and pushed it at the end - oneCopy kept it as the task's newest line, after
// the batch on the table, and the bar offered the task's Back and Next over the batch and at the walk's end
test("an item's older line the page drew again before a read stays its past, never the last line", async () => {
  const { placeLine } = await import("../src/assistantTurns.js");
  const task = { key: "processing:t1", kind: "todo" }, batch = { key: "fyis:processing:f1,processing:f2", kind: "fyis" };
  let m = [{ id: "a1", role: "assistant", text: "Opened TQ-0001.", card: task }];
  m = placeLine(m, { id: "a2", role: "assistant", text: "Next up: TQ-0001.", card: task });
  m = placeLine(m, { id: "a3", role: "assistant", text: "Next up: 2 FYIs.", card: batch });
  const durable = [{ id: 20, role: "assistant", text: "Opened TQ-0001.", card: task }, { id: 22, role: "assistant", text: "Next up: TQ-0001.", card: task },
    { id: 24, role: "assistant", text: "Next up: 2 FYIs.", card: batch }];
  for (let read = 0; read < 3; read++) {
    const { messages, added } = mergeDurableTurns(m, durable);
    assert.deepEqual(messages.map((x) => x.id), ["a2", "a3"], `the batch on the table stays the last line (read ${read + 1})`);
    assert.deepEqual(added, []);
    m = messages;
  }
  // ...while a line about an item the page has, newer than anything it knows (the phone opened it again), still comes to the end
  const { messages } = mergeDurableTurns(m, [...durable, { id: 30, role: "assistant", text: "Opened TQ-0001.", card: task }]);
  assert.deepEqual(messages.map((x) => x.id), ["a3", 30]);
});

// On the desk an item comes up under a few words naming only its kind: three reports in a row each say "Next up: a report.", and the
// second's durable turn matched the first's bubble - its card replaced the first's, and the report the walk left had no line (RECEIPT)
test("two lines with the same words but different items are two turns", () => {
  const card = (key, title) => ({ kind: "report", key, title });
  const local = [
    { id: "a1", role: "assistant", text: "Next up: a report.", card: card("report:1", "Tickets by day"), done: true },
    { id: "a2", role: "assistant", text: "Next up: a report.", card: card("report:2", "Ageing by vendor") },
  ];
  const durable = [
    { id: 501, role: "assistant", text: "Next up: a report.", card: card("report:2", "Ageing by vendor") },
    { id: 500, role: "assistant", text: "Next up: a report.", card: card("report:1", "Tickets by day") },
  ];
  const { messages, added } = mergeDurableTurns(local, durable);
  assert.deepEqual(messages.map((m) => [m.id, m.commentId, m.card.title]), [["a1", 500, "Tickets by day"], ["a2", 501, "Ageing by vendor"]]);
  assert.equal(messages[0].done, true);
  assert.deepEqual(added, []);
});

// AN ACT WITH NO WORDS STILL ENDS ON WORDS in the chat pop-up (the owner, 2026-10-27: it "disappeared when done"): what it did and where,
// one sentence for every act, the server's own line when it gave one
test("an act-only turn gets one receipt read off the act", () => {
  const light = { verb: "defer", label: "Remind me", key: "msg:4", tid: 4, ref: "TQ-0004", line: "" };
  assert.deepEqual(actReceipt({ say: "", light }, "msg:4"), { text: "Remind me is ready on the row for this task - yours to press.", status: "warn" });
  assert.match(actReceipt({ say: "", light }, "msg:9").text, /for TQ-0004/);
  // ...and a said day is in the words (F4)
  assert.equal(actReceipt({ light: { ...light, day: { until: "2026-11-02 09:00", day: "Mon 2 Nov" } } }, "msg:4").text,
    "Remind me (Mon 2 Nov) is ready on the row for this task - yours to press.");
  assert.deepEqual(actReceipt({ pressed: { label: "Mark done", key: "msg:4", ref: "TQ-0004", note: "paid Friday" } }, "msg:9"),
    { text: "Mark done - TQ-0004: paid Friday.", status: "done" });
  assert.equal(actReceipt({ light: { ...light, line: "Remind me is lit for Monday." } }).text, "Remind me is lit for Monday.");
  assert.match(actReceipt({ light: { ...light, label: "" } }, "msg:4").text, /^Opened this task/);
  assert.equal(actReceipt({}).status, "warn");
  assert.ok(actReceipt({}).text, "even nothing back is said");
});

// AN ITEM OPENED AGAIN KEEPS ITS VIEW (agent-presses, 2026-11-01): a #task= link's pull landed after the task had come up on its own line,
// placeLine moved the line to the end under the answer's id, and keyed by id the task view was torn down and built again - the Send to
// agent pressed in between was lost. On screen a line is keyed by its item, so the moved line is the same line
test("a line is keyed by its item, so placeLine moving it under a new id keeps it mounted", async () => {
  const { lineKeys, placeLine } = await import("../src/assistantTurns.js");
  const card = (key) => ({ key, kind: "todo", title: "Fix the vendor export" });
  const before = [{ id: "u1", role: "user", text: "hi" }, { id: "2", role: "assistant", text: "", card: card("processing:a") }];
  const after = placeLine(before, { id: "a9", role: "assistant", text: "", card: card("processing:a") });
  assert.equal(lineKeys(before).get("2"), "item:processing:a");
  assert.equal(lineKeys(after).get("a9"), "item:processing:a", "the same key as the line it replaced");
  assert.equal(lineKeys(after).get("u1"), "u1", "a line with no item keeps its id");
  // ...and two copies of one item (a line not yet folded in) never share a key: the newest wears the item
  const two = [{ id: "a1", role: "assistant", text: "", card: card("task:7") }, { id: "a2", role: "assistant", text: "", card: card("task:7") }];
  assert.deepEqual([...lineKeys(two).values()], ["item:task:7", "a1"]);
  // ...and the line Next draws ahead keeps its key when its answer fills it in place (landed: same id, `ahead` gone)
  const ahead = [...before, { id: "a5", role: "assistant", text: "", card: card("task:8"), ahead: true }];
  const filled = placeLine(ahead.filter((m) => m.id !== "a5"), { id: "a5", role: "assistant", text: "Next up", card: card("task:8") });
  assert.equal(lineKeys(ahead).get("a5"), lineKeys(filled).get("a5"), "the card drawn at once is not remounted");
});

test("a receipt kept by the server comes back as the line drawn at the act, never a second copy, and stands after a reload", () => {
  // the owner, 2026-11-03: the Assistant's reply lines vanished on a reload - each is kept (concierge.keep_line) and read back a receipt
  const local = [{ id: "u1", role: "user", text: "open the invoice task" }, { id: "r2", role: "receipt", status: "done", text: "Opened TQ-0004 - Payworth invoice." }];
  const durable = [{ id: 11, role: "user", text: "open the invoice task" }, { id: 12, role: "receipt", status: "done", text: "Opened TQ-0004 - Payworth invoice.", card: null }];
  const { messages } = mergeDurableTurns(local, durable);
  assert.deepEqual(messages.map((m) => [m.id, m.role, m.commentId]), [["u1", "user", 11], ["r2", "receipt", 12]]);
  const reloaded = mergeDurableTurns([], durable).messages;
  assert.deepEqual(reloaded.map((m) => [m.role, m.status, m.text]), [["user", undefined, "open the invoice task"], ["receipt", "done", "Opened TQ-0004 - Payworth invoice."]]);
});

// A MISS IS SAID ONCE (a colleague, 2026-11-03: a Search pick that opened nothing put "I can't find that one ..." in the chat three times):
// the same card-less line again, straight after itself, is that line - not a second copy under it
test("the same card-less line twice in a row stands once", async () => {
  const { placeLine } = await import("../src/assistantTurns.js");
  const say = "That message is no longer in Taskuary, so it can't be opened.";
  let m = placeLine([], { id: "a1", role: "assistant", text: say, card: null });
  m = placeLine(m, { id: "a2", role: "assistant", text: say, card: null });
  assert.deepEqual(m.map((x) => x.text), [say]);
  assert.ok(m[0].id === "a2" && m[0].alias.includes("a1"), "the old line's id rides as an alias, so the server's copy is known");
  m = placeLine(m, { id: "a3", role: "assistant", text: "Opened TQ-0004.", card: null });
  m = placeLine(m, { id: "a4", role: "assistant", text: say, card: null });
  assert.equal(m.length, 3, "said again after something else, it is a new line");
});

// THE PILL COUNTS ONE THING (the owner, 2026-11-10: "the agents don't tell the assistant anything unless you ask assistant questions")
test("the pill's number counts answers to the owner's own questions, never what a task said", async () => {
  const { unseenAnswers } = await import("../src/assistantTurns.js");
  const asked = [{ id: 501, role: "user", text: "what's on today?" }, { id: 502, role: "assistant", text: "Two meetings and a draft." }];
  // a task's news landing in the chat - an agent asked, finished, a draft, a failed send, a card waiting, new mail - with no question before it
  const task = ["Not sent - the server refused it.", "Sent. Mark done or Next.", "By the way - researcher asked you: keep the rows?",
    "TQ-0007 finished.", "A reply is waiting for your yes.", "New message from Erin Blake arrived on TQ-0009."]
    .map((text, i) => ({ id: 600 + i, role: i < 2 ? "receipt" : "assistant", text }));
  assert.equal(unseenAnswers([...asked, ...task], 502), 0, "nothing a task said raises it");
  // ...he asked, shut the window, and the answer came: one; seeing it clears it
  const q = [...asked, ...task, { id: "u9", role: "user", text: "and tomorrow?" }];
  assert.equal(unseenAnswers([...q, { id: "a10", role: "assistant", text: "Clear." }], "u9"), 1);
  assert.equal(unseenAnswers([...q, { id: "context9", role: "assistant", text: "The thread moved." }, { id: "a10", role: "assistant", text: "Clear." }], "u9"), 1, "one per question");
  assert.equal(unseenAnswers([...q, { id: "a10", role: "assistant", text: "Clear." }], "a10"), 0);
  assert.equal(unseenAnswers([...q, { id: "a10", role: "assistant", text: "Clear." }, ...task], "u9"), 1, "task lines after the answer add nothing");
  // ...nothing seen yet: a reload's history is not news
  assert.equal(unseenAnswers([...asked, ...task]), 0);
});

test("a task's line keeps its key when its row comes back under another name: New's task view is built once", async () => {
  const { lineKeys } = await import("../src/assistantTurns.js");
  // New draws `task:N` at the press; the walk's answer names the same task by its rail key (goal walk, 2026-11-22: built twice in a second)
  const drawn = [{ id: "a1", role: "assistant", card: { key: "task:21", kind: "task", tid: 21 } }];
  const answered = [{ id: "a1", role: "assistant", card: { key: "processing:pi_1", kind: "wrapup", tid: 21 } }];
  assert.equal(lineKeys(drawn).get("a1"), lineKeys(answered).get("a1"));
  // ...and two lines of one task still take one key between them, the newest keeping it
  const two = [{ id: "a1", role: "assistant", card: { key: "reply:5", kind: "reply", tid: 9 } }, { id: "a2", role: "assistant", card: { key: "task:9", kind: "task", tid: 9 } }];
  const k = lineKeys(two);
  assert.equal(k.get("a2"), "item:task:9"); assert.equal(k.get("a1"), "a1");
});

// "open TQ-0001" answered "Here: [TQ-0001](#task=1)." and opened the task in the same tick: the words' line and the row drawn ahead under
// them were both `a<now>`, and the row's answer, taking its drawn-ahead line down by id (AssistantView surface), took his answer with it -
// gone until the chat's next read put the server's copy back at the foot (CI's rule-checks, 2026-12-14)
test("an answer and the row it opens, drawn in one tick, are two lines: the row's answer takes only its own line down", async () => {
  const { lineId } = await import("../src/assistantTurns.js");
  const words = { id: lineId("a"), role: "assistant", text: "Here: [TQ-0001](#task=1)." };
  const ahead = { id: lineId("a"), role: "assistant", text: "", card: { key: "processing:pi_1", kind: "task", tid: 1 }, ahead: true };
  assert.notEqual(words.id, ahead.id);
  const shown = placeLine([{ id: lineId("u"), role: "user", text: "open TQ-0001" }, words, ahead].filter((x) => x.id !== ahead.id),
    { id: ahead.id, role: "assistant", text: "Opened TQ-0001.", card: ahead.card });
  assert.deepEqual(shown.map((m) => m.text), ["open TQ-0001", "Here: [TQ-0001](#task=1).", "Opened TQ-0001."]);
  // ...and each is still an optimistic bubble: the server's copy reconciles with it, never drawn a second time at the foot
  const merged = mergeDurableTurns(shown, [{ id: 7, role: "user", text: "open TQ-0001" }, { id: 8, role: "assistant", text: "Here: [TQ-0001](#task=1)." }]);
  assert.equal(merged.messages.length, 3); assert.deepEqual(merged.added, []);
  // ...a thousand in one millisecond, a thousand names
  assert.equal(new Set(Array.from({ length: 1000 }, () => lineId("r"))).size, 1000);
});

test("no chat line is named by the clock alone: two drawn in one tick would share it", async () => {
  const { readFileSync } = await import("node:fs");
  const src = readFileSync(new URL("../src/AssistantView.jsx", import.meta.url), "utf8");
  assert.deepEqual(src.match(/id: `\w\$\{Date\.now\(\)\}`|= `\w\$\{Date\.now\(\)\}`;/g) || [], []);
});
