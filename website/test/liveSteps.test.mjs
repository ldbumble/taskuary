// SHOW THE WORK AS IT HAPPENS (the owner, 2026-11-05: "it has to show what it's working on a little more than this like pulling from url's
// etc.. look how other chat libraries show intermediately the tool calls etc.") and THE TURN'S CLOCK ("it should show right when it starts the
// counter on top, then it stops when response is generated")
import assert from "node:assert/strict";

import test from "node:test";
import { describeCall, pageOf, present, stepLabel, stepsOf } from "../src/agentSteps.js";
import { clockText, turnFrom, turnStamp } from "../src/agentWork.js";


const doing = (name, args) => stepLabel({ ...describeCall(name, args), status: "running" });
const did = (name, args) => stepLabel({ ...describeCall(name, args), status: "done" });

test("a running step says what it is doing, from the call's own arguments", () => {
  assert.equal(doing("WebSearch", { query: "northwind budget policy" }), "Searching the web for 'northwind budget policy'");
  assert.equal(doing("WebFetch", { url: "https://docs.northwind.example/budget/review" }), "Reading docs.northwind.example/budget/review");
  assert.equal(doing("Bash", { command: "agent-browser open https://portal.vendor.example/login" }), "Opening portal.vendor.example in the browser");
  assert.equal(doing("Read", { file_path: "/srv/northwind/notes.md" }), "Reading notes.md");
  assert.equal(doing("Write", { file_path: "/work/outputs/report.csv" }), "Writing report.csv");
  assert.equal(doing("Bash", { command: "npm test -- --watch" }), "Running npm test -- --watch");
  assert.equal(doing("mcp__taskuary__my_task", {}), "Reading the task's brief");
  assert.equal(doing("mcp__taskuary__search_messages", { words: "invoice" }), "Searching your mail for 'invoice'");
  // ...and once done, the same step in the past
  assert.equal(did("WebFetch", { url: "https://docs.northwind.example/budget/review" }), "Read docs.northwind.example/budget/review");
  assert.equal(did("mcp__taskuary__my_task", {}), "Read the task's brief");
  assert.equal(present("Edited app.py"), "Editing app.py");
  assert.equal(present("Payworth export"), "Payworth export", "words with no verb of ours stay as they are");
});

test("an address is shown as host and path - never its query string, a sign-in, or a key in its path", () => {
  assert.equal(pageOf("https://user:pw@www.docs.northwind.example/budget/review?token=abc123&x=1#top"), "docs.northwind.example/budget/review");
  assert.equal(pageOf("https://api.vendor.example/v1/files/ab12cd34ef56gh78ij90kl12mn34/raw"), "api.vendor.example/v1/files/…/raw");
  for (const s of [doing("WebFetch", { url: "https://vendor.example/a?key=SECRET" }), doing("Bash", { command: "curl -s 'https://vendor.example/a?key=SECRET'" })])
    assert.ok(!/SECRET|key=|pw@/.test(s), s);
});

test("a run of calls still under way says its newest one", () => {
  const call = (id, file_path) => ({ type: "tool_call", name: "Read", detail: { tool_call_id: id, args: { file_path } } });
  const [s] = stepsOf([call("a", "/n/Budget/StatusBoard.js"), { type: "tool_result", name: "a", detail: { result: "ok" } }, call("b", "/n/Budget/BudgetTable.js")], { keepStart: false });
  assert.equal(s.status, "running");
  assert.equal(stepLabel(s), "Reading BudgetTable.js");
  assert.equal(s.summary, "Read StatusBoard.js and BudgetTable.js");
});

test("the turn's stamp: working m:ss while it runs, ran once it answered, nothing it cannot know", () => {
  const t0 = Date.parse("2026-11-05T15:00:00");
  assert.equal(turnStamp({ running: true, start: t0, now: t0 + 42_000 }), "working 0:42");
  assert.equal(turnStamp({ running: true, start: t0, now: t0 + 72_400 }), "working 1:12");
  assert.equal(turnStamp({ running: false, start: t0, end: t0 + 72_000 }), "ran 1m 12s");
  assert.equal(turnStamp({ running: true, start: null, now: t0 }), "", "no start, no counter");
  assert.equal(turnStamp({ running: false, start: t0, end: t0 + 7 * 3600_000 }), "", "a chat come back to hours later is no turn's run");
  assert.equal(clockText(3_725_000), "1:02:05");
});

// THE OWNER, 2026-11-23: a head read "ran 1m 15s" while its steps went on for five minutes - the work went on in turns drawn under that head
// (a second turn of the session, a wake, its answer filed after), and the head counted its own first part only
test("a head's clock is every turn drawn under it, each to its last step - never the first part, never the gap before a wake", async () => {
  const { turnHeads } = await import("../src/chatStream.js");
  const turn = (id, state, ran) => ({ kind: "turn", id, state, text: "said", ...(ran != null ? { ran } : {}) });
  const items = [{ kind: "line", id: "l1" }, turn("t1", "done", 75), turn("t2", "done", 180), turn("t3", "done", 45), { kind: "line", id: "l2" },
    turn("t4", "failed", 10), turn("t5", "done", 20), turn("t6", "working")];
  const h = turnHeads(items);
  assert.deepEqual(items.map((x, i) => (x.kind === "turn" ? h[i].head : null)), [null, 1, 1, 1, null, 5, 6, 6], "a turn after a turn is under its head - at work too");
  assert.equal(h[1].ran, 300, "75 + 180 + 45: all of it under the one head");
  assert.equal(turnStamp({ start: 1, end: 1 + h[1].ran * 1000 }), "ran 5m 0s");
  assert.equal(h[5].ran, 10, "a failed turn's head is its own - Try again's turn stands under it with its own");
  assert.equal(h[6].ran, 20);
});

// THE OWNER, 2026-12-09 (shape only): "Agent · <time> · ran Ns" drawn twice over one answer. Anything appended while a turn works - his line, a
// note, a press, a card of its own - closes the row above it and the turn goes on in a row under it (chatlog._goes_on: `cont`); that row drew a
// head of its own. One head a turn, on its first drawn row, counting all of it and at work while any of it is
test("a turn has one head over every shape it is drawn in", async () => {
  const { turnHeads } = await import("../src/chatStream.js");
  const t = (id, o = {}) => ({ kind: "turn", id, state: "done", text: "", steps: [], ran: 5, ...o });
  const heads = (items) => items.flatMap((x, i) => (x.kind === "turn" && turnHeads(items)[i].head === i ? [x.id] : []));
  const line = { kind: "line", id: "l1" }, note = { kind: "note", id: "n1" }, card = { kind: "card", id: "c1" };
  // ...text only, text and a card, text, steps and a card: one row, one head
  assert.deepEqual(heads([line, t("a", { text: "Found them." })]), ["a"]);
  assert.deepEqual(heads([line, t("a", { text: "Found them.", cards: [{ id: "c" }] })]), ["a"]);
  assert.deepEqual(heads([line, t("a", { text: "Found them.", steps: [{ k: "tool" }], cards: [{ id: "c" }] })]), ["a"]);
  // ...a turn a note split, and one a card of its own split: the row it went on in is the same turn
  for (const mid of [note, card]) {
    const items = [line, t("a", { text: "Looking.", steps: [{ k: "tool" }] }), mid, t("a+3", { cont: "a", text: "Found them.", ran: 7 })];
    assert.deepEqual(heads(items), ["a"], `split by a ${mid.kind}`);
    assert.equal(turnHeads(items)[1].ran, 12, "the head counts both rows");
  }
  // ...at work below: its head above says working
  const going = [line, t("a", { text: "Looking." }), note, t("a+3", { cont: "a", state: "working" })];
  assert.equal(turnHeads(going)[1].live?.id, "a+3", "its clock the row at work's");
  // ...held at a card below, it is on all the same: its head keeps the way to stop it (the owner's live task, 2026-12-31: the x went with the
  // clock, and a press that got stuck left no way out); over, it has none
  assert.deepEqual([{ ...going[3], state: "waiting" }, { ...going[3], state: "done" }].map((x) => !!turnHeads([...going.slice(0, 3), x])[1].held), [true, false]);
  // ...a turn his line was taken into (a held call's answer, a steer) goes on under his line: still one head
  assert.deepEqual(heads([line, t("a", { text: "Looking." }), { kind: "line", id: "l2" }, t("a+3", { cont: "a", text: "Here they are." })]), ["a"]);
  // ...whose first row had nothing yet: the row with something is the head (a head over nothing is never drawn)
  assert.equal(turnHeads([line, t("a"), note, t("a+3", { cont: "a", text: "Found them." })])[3].head, 3);
  // ...and a new turn his line began (the turn before gave way to it) is a turn of its own, with its own head
  assert.deepEqual(heads([line, t("a", { text: "Looking." }), { kind: "line", id: "l2" }, t("b", { text: "Here they are." })]), ["a", "b"]);
});

// THE OWNER, 2026-12-09 (shape only): "Agent · <time> · ran Ns" drew, then went, after he typed a line while the agent worked - "Make up your
// mind... you can't have both." A head belongs to one turn and, once drawn, stays: every list the chat reads along the way, in order, his own
// line drawn at his press (withMine) before the server's read has it, and the head said by the rows that ConvTurn draws one over
test("a head once drawn stays through his line mid-turn and every read after it; a line that starts a new turn adds that turn's head", async () => {
  const { turnHeads, withMine } = await import("../src/chatStream.js");
  const step = (id) => ({ id, k: "tool", what: "Read the vendor sheet", status: "completed" });
  const t = (id, state, o = {}) => ({ kind: "turn", id, state, steps: [step(`${id}:s`)], ran: 4, started: 100, ...o });
  const line = (id) => ({ kind: "line", id, text: "Use the March export", at: "2026-12-09 09:00:05" });
  const drawn = (list, mine = []) => { const { items } = withMine(list, mine), h = turnHeads(items);
    return items.flatMap((x, i) => (x.kind === "turn" && h[i].head === i ? [x.id] : [])); };
  // ...a turn of its session after the one that answered his first line, at work: his line lands mid-turn, the turn goes on under it, ends
  const before = [line("l1"), t("t1", "done")];
  const mid = [
    { working: true, items: [...before, t("t1+2", "working")] },
    { working: true, items: [...before, t("t1+2", "working")] },
    { working: true, items: [...before, t("t1+2", "done"), line("l2"), t("t1+2+5", "working", { cont: "t1+2", steps: [], began: 100 })] },
    { working: true, items: [...before, t("t1+2", "done"), line("l2"), t("t1+2+5", "working", { cont: "t1+2", began: 100 })] },
    { working: false, items: [...before, t("t1+2", "done"), line("l2"), t("t1+2+5", "done", { cont: "t1+2" })] }];
  const seen = [drawn(mid[0]), drawn(mid[1], [{ ...line("l2"), rest: true }]), ...mid.slice(2).map((l) => drawn(l))];
  assert.deepEqual(seen, Array(5).fill(["t1"]), "one head throughout, never taken off");
  // ...the same with no turn above it: the turn at work carries its own head, and keeps it
  const own = mid.map((l) => ({ ...l, items: l.items.slice(0, 1).concat(l.items.slice(2)) }));
  assert.deepEqual(own.map((l) => drawn(l)), Array(5).fill(["t1+2"]));
  // ...a turn ended, his line, the turn it begins: two heads, both kept on every read
  const next = [
    { working: false, items: [...before] },
    { working: true, items: [...before, line("l2"), t("t:l2:0", "starting", { steps: [] })] },
    { working: true, items: [...before, line("l2"), t("t:l2:0", "working")] },
    { working: false, items: [...before, line("l2"), t("t:l2:0", "done")] }];
  assert.deepEqual(next.slice(2).map((l) => drawn(l)), [["t1", "t:l2:0"], ["t1", "t:l2:0"]]);
  assert.ok(next.slice(0, 2).every((l) => drawn(l, [{ ...line("l2"), rest: true }])[0] === "t1"), "the head above stays while the new one comes");
});


// THE CLOCK COUNTS FROM THE PRESS AND NEVER RESTARTS (the owner, 2026-11-10; the recorded coding walk: "ran 9s" under his line while the adapter
// started, then "ran 2s" once the turn's own row came - its clock from the turn's first step): a running turn counts from the earlier of its own
// start and the line it answers - a mail that joined mid-turn is newer than the turn and never sets it back
test("a running turn's clock is the earlier of its start and the line it answers", () => {
  assert.equal(turnFrom(9000, 1000), 1000, "the adapter took 8 s: still from the press");
  assert.equal(turnFrom(1000, 5000), 1000, "a mail joined at 5 s: still from the turn's start");
  assert.equal(turnFrom(null, 1000), 1000); assert.equal(turnFrom("2026-11-10T10:00:00Z", null), Date.parse("2026-11-10T10:00:00Z"));
  assert.equal(turnFrom(null, null), null);
});
