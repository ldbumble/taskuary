// THE BASIC FLOW ON THE PAGE (the owner, 2026-11-12: "have you ever seen a chat that you type something new and the past agent turn changes.
// of course not ... nothing ever goes backwards"): the server's list keeps it (conversation.flow_breaks, run over every list the python
// corpora build); the page must not undo it with its own caches or its own lines. Invented people only.
import test from "node:test";
import assert from "node:assert/strict";
import { readFile } from "node:fs/promises";
import { flowBreaks, newerList, waitingChips, withMine } from "../src/chatStream.js";

const mail = { id: "m:1", kind: "arrival", words: "Can you make Thursday?" };
const answer = { id: "t:m:1:0", kind: "turn", state: "done", text: "Drafted a yes.", steps: [], cards: [{ id: "r:1", review: 1, status: "pending" }] };

test("back on a task, the list asked last is drawn - never an older one over it", () => {
  const left = { items: [mail, answer], working: false, _at: 1000 };
  const ahead = { items: [mail, { ...answer, cards: [{ id: "r:1", review: 1, status: "passed" }] }, { id: "l-2", kind: "line", text: "try now" }], working: true, _at: 2000 };
  assert.equal(newerList(left, ahead), ahead);
  assert.equal(newerList(ahead, left), ahead);
  assert.equal(newerList(null, left), left);
  assert.deepEqual(flowBreaks(newerList(left, ahead), left), []);
});

test("his line sent at rest stands over the turn it began, even when the read already has that turn starting", () => {
  const read = { items: [mail, answer, { id: "t:0:1:1", kind: "turn", state: "starting", text: "", steps: [], cards: [] }], pending: [], working: true };
  const got = withMine(read, [{ id: "l-2", kind: "line", text: "try now", at: new Date(), rest: true }]);
  assert.deepEqual(got.items.map((x) => x.id), ["m:1", "t:m:1:0", "l-2", "t:0:1:1"]);
  assert.deepEqual(flowBreaks(got), []);
  // ...and the old merge, line under the dots, is what the rule names
  assert.match(flowBreaks({ items: [mail, answer, read.items[2], { id: "l-2", kind: "line", text: "try now" }] })[0], /^a: the turn at work/);
});

test("his line sent at rest has the turn it begins under it even in the beat the server says working and has no turn yet", () => {
  const got = withMine({ items: [mail, answer], pending: [], working: true }, [{ id: "l-2", kind: "line", text: "try now", at: new Date(), rest: true }]);
  assert.deepEqual(got.items.map((x) => [x.id, x.state || ""]), [["m:1", ""], ["t:m:1:0", "done"], ["l-2", ""], ["t:l-2:0", "starting"]]);
});

test("his line greys the reply card above it in the same frame, before the server's read is back", () => {
  const card = { id: "r:1", review: 1, what: "draft_reply", status: "pending", was: { text: "Hi Gail, yes." }, aside: 'Not sent - you wrote "{line}" after it' };
  const read = { items: [mail, { ...answer, cards: [card] }], pending: [], working: false };
  const got = withMine(read, [{ id: "l-2", kind: "line", text: "try now", at: new Date(), rest: true }]);
  assert.deepEqual(got.items[1].cards.map((c) => c.status), ["passed"]);
  assert.deepEqual(withMine(read, []).items[1].cards.map((c) => c.status), ["pending"]);     // ...and only then
});

// ...BUT ONLY A CARD THE SERVER SAYS HIS LINE GREYS (`aside`, proposals.bears; a replay, 2026-12-09): his typed answer to the agent's questions card
// drew it passed over from his Enter, then answered a read later - a card with words but no `aside` is one his line answers, and stays as it is
test("his typed answer never greys the questions card it answers, not even for a frame", () => {
  const card = { id: "r:3", review: 3, what: "action", status: "pending", was: { text: "Which vendors?" } };
  const read = { items: [mail, { ...answer, cards: [card] }], pending: [], working: false };
  const got = withMine(read, [{ id: "l-3", kind: "line", text: "Only Payworth", at: new Date(), rest: true }]);
  assert.equal(got.items[1].cards[0].status, "pending");
});

// ...THE SAME CARD, ITS BUTTONS GREYED, NO REASON (the owner, 2026-11-18: "don't need reason. just keep it with buttons but the buttons grayed
// out once you moved on"): greyed from the frame he presses Enter, and no sentence of why rides on it for the chat to draw
test("his line greys the card above it in the same frame, with no reason line", () => {
  const card = { id: "r:1", review: 1, what: "draft_reply", status: "pending", was: { text: "Hi Gail, yes." }, aside: 'Not sent - you wrote "{line}" after it' };
  const read = { items: [mail, { ...answer, cards: [card] }], pending: [], working: false };
  const got = withMine(read, [{ id: "l-2", kind: "line", text: "what is on my plate today", at: new Date(), rest: true }]);
  assert.deepEqual(got.items[1].cards[0], { ...card, status: "passed" });
});

// ...A CARD OF SEVERAL EMAILS TOO (the real-CLI card walk, 2026-11-18): it carries no draft words of its own, so the page left it lit under his
// new line for a read (~230 ms) - two Sends to press over the line that had just set them aside. The server's `aside` says it greys
test("his line greys a card of several emails above it from the same frame", () => {
  const card = { id: "r:2", review: 2, what: "batch", batch: "b1", n: 2, status: "pending", aside: 'Not sent - you wrote "{line}" after it' };
  const read = { items: [mail, { ...answer, cards: [card] }], pending: [], working: false };
  const got = withMine(read, [{ id: "l-2", kind: "line", text: "draft them again", at: new Date(), rest: true }]);
  assert.equal(got.items[1].cards[0].status, "passed"); assert.equal(got.items[1].cards[0].why, undefined);
});

test("what came in waits as a count on its sender's chip, his outside replies as their own, each naming the items it stands for", () => {
  const p = [{ id: "m:5", kind: "arrival", who: "Cat Priem", channel: "email" }, { id: "m:6", kind: "arrival", who: "Cat Priem", channel: "email" },
    { id: "m:7", kind: "arrival", who: "Gail Moreno", channel: "email" }, { id: "m:8", kind: "arrival", own: true, who: "You", channel: "whatsapp" },
    { id: "l-9", kind: "line", text: "and the dates" }];
  assert.deepEqual(waitingChips(p, "From Cat Priem"), [
    { key: "From Cat Priem", came: true, ids: ["m:5", "m:6"], label: "From Cat Priem · 2 new" },
    { key: "From Gail Moreno", came: false, ids: ["m:7"], label: "From Gail Moreno · 1 new" },
    { key: "You on WhatsApp", came: false, ids: ["m:8"], label: "You on WhatsApp · 1" }]);
});

test("nothing drawn goes or moves, and nothing new is drawn above it", () => {
  const was = { items: [mail, answer] };
  assert.deepEqual(flowBreaks({ items: [mail, answer, { id: "l-2", kind: "line", text: "x" }] }, was), []);
  assert.match(flowBreaks({ items: [mail, { id: "p:9", kind: "press", text: "You sent it." }, answer] }, was)[0], /^f: p:9 is drawn above/);
  assert.match(flowBreaks({ items: [mail] }, was)[0], /^c: t:m:1:0 was on the canvas and is gone/);
});

// A CALL THAT WAITS SAYS HOW LONG (another owner's machine, 2026-11-29: "opened youtube.com", then five minutes with no word until Stop): the
// server's row time of a call at work rides to its step, and past a few seconds the working line says the wait beside what it waits on
test("a call at work past a few seconds says what it waits on and for how long, from its row's own start", async () => {
  const { workingLine, eventsOf, turnParts, foldLine, WAIT_SAID } = await import("../src/chatStream.js");
  const { stepLabel } = await import("../src/agentSteps.js");
  const at = 1_800_000_000;
  const parts = turnParts(eventsOf([{ k: "tool", id: "c1", name: "mcp__taskuary__browser", args: { act: "open", url: "https://www.youtube.example/results?q=mso" }, at }], true), { live: true });
  assert.equal(workingLine(parts, stepLabel, { now: (at + 25) * 1000 }), "Opening youtube.example in the browser - 25s");
  assert.equal(workingLine(parts, stepLabel, { now: (at + 302) * 1000 }), "Opening youtube.example in the browser - 5m 02s");
  // ...a quick one is never counted, nor one with no clock
  assert.equal(workingLine(parts, stepLabel, { now: (at + WAIT_SAID - 1) * 1000 }), "Opening youtube.example in the browser");
  assert.equal(workingLine(parts, stepLabel), "Opening youtube.example in the browser");
  // ...and where its row is in sight (the fold open) the line is the wait alone, never its words twice
  assert.equal(workingLine(parts, stepLabel, { now: (at + 25) * 1000, open: true }), "Working - 25s");
  // ...and the fold over it never says it opened what is still opening (the screen read "1 step - opened youtube.com" for five minutes)
  assert.equal(foldLine(parts), "1 step - opening youtube.example in the browser");
});

test("a turn at work says what is happening, or what we wait for, beside its dots - one line, on every level", async () => {
  const { workingLine } = await import("../src/chatStream.js");
  const label = (s) => (s.status === "running" ? s.doing : s.summary);
  const parts = [{ type: "work", steps: [{ summary: "Read invoices.csv", status: "done" }] }, { type: "said", text: "x" },
    { type: "work", steps: [{ summary: "Ran a command", doing: "Running a command", status: "running" }] }];
  assert.equal(workingLine(parts, label), "Running a command");
  // ...and what we wait for, where no step runs: the model writing, a session opening, his press (waitingOn)
  assert.equal(workingLine([{ type: "work", steps: [{ summary: "Read a.csv", status: "done" }] }], label), "Thinking…");
  assert.equal(workingLine([], label, { starting: true }), "Waiting for the agent to start");
  // ...on the chat's first turn only: a later one starting again is the work going on - no words of the app's (the owner, 2026-11-16), and
  // never bare dots either (the walks, 2026-11-17): it reads as the turn it becomes, its agent at work - a later one OPENING is not `later` (ConvTurn)
  assert.equal(workingLine([], label, { starting: true, later: true }), "Thinking…");
  // ...and while it thinks, the thought's latest words (chatlog._now `thinking`) - never a bare "Thinking…" for minutes (the owner, 2026-11-16) -
  // the one place a thought reads: it is never a row (the owner, 2026-11-23)
  const thinking = "The owner wants two bakeries. Tatte opens at 7 on Sundays, so I should check Bakey next.";
  assert.equal(workingLine([{ type: "work", steps: [{ summary: "Read a.csv", status: "done" }] }], label, { thinking }), "Tatte opens at 7 on Sundays, so I should check Bakey next");
  assert.equal(workingLine([], label, { thinking }), "Tatte opens at 7 on Sundays, so I should check Bakey next");
  const { thinkingLine } = await import("../src/chatStream.js");
  assert.ok(thinkingLine("word ".repeat(80)).length <= 110);
  // ...and the answer it is writing is its own row, streamed into it (the owner, 2026-11-23) - never a second copy on this line
  assert.equal(workingLine([{ type: "said", text: "Option one is Salem. Option two is" }], label, { doing: "Option one is Salem. Option two is" }), "Thinking…");
  assert.equal(workingLine(parts, label, { ask: "Waiting for you to sign in" }), "Waiting for you to sign in");
  const { waitingOn } = await import("../src/chatStream.js");
  assert.equal(waitingOn({ permissions: [{}] }), "", "no second kind of approval: a held step is its action card, never a wait on the turn");
  assert.equal(waitingOn({ asking: { ask: "signin", site: "bank.example" } }), "Waiting for you to sign in");
  assert.equal(waitingOn({ asking: { request_id: "q1" } }), "", "a question asked before is no wait while it works");
  assert.equal(waitingOn({}), "");
});

test("an edit still being made is \"Editing x\" in its row and on the working line - never \"Edited x (+1 -1)\" over \"Thinking...\"", async () => {
  const { eventsOf, turnParts, workingLine } = await import("../src/chatStream.js");
  const label = (s) => (s.status === "running" ? s.doing : s.summary);
  const steps = [{ k: "tool", name: "Read", args: { file_path: "a.py" }, status: "completed" },
    { k: "tool", name: "Edit", args: { file_path: "budget.py" }, file: "budget.py", edit: { parts: [{ old: "a", new: "b" }] }, status: "in_progress" }];
  const live = turnParts(eventsOf(steps, true), { live: true });
  assert.equal(live.at(-1).summary, "Editing budget.py");
  assert.equal(workingLine(live, label), "Editing budget.py");
  // ...made once its call returned, or once the turn is over
  const made = turnParts(eventsOf([steps[0], { ...steps[1], status: "completed" }], true), { live: true });
  assert.equal(made.at(-1).summary, "Edited budget.py (+1 −1)");
  assert.equal(workingLine(made, label), "Thinking…");
  assert.ok(!turnParts(eventsOf(steps, false)).some((p) => p.type === "edit"), "one that never returned is no edit made once the turn is over");
});

// ...ONLY A CARD THAT STOOD BEFORE HIS LINE (a walk, 2026-11-18): the agent's answer to his line raised a Post card twelve seconds later, and
// while his line was still the page's own it was drawn greyed "you wrote ... after it" - no button he ever saw lit
test("a card raised after his line is never greyed by it", () => {
  const pad = (n) => String(n).padStart(2, "0"), stamp = (d) => `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())} ${pad(d.getHours())}:${pad(d.getMinutes())}:${pad(d.getSeconds())}`;
  const typed = new Date(Date.now() - 20000), later = new Date(typed.getTime() + 12000), earlier = new Date(typed.getTime() - 30000);
  const card = (n, d) => ({ id: `r:${n}`, review: n, what: "action", status: "pending", at: stamp(d), was: { text: "Post it" }, aside: 'Not sent - you wrote "{line}" after it' });
  const read = { items: [mail, { ...answer, cards: [card(1, earlier), card(2, later)] }], pending: [], working: false };
  const got = withMine(read, [{ id: "l-2", kind: "line", text: "where is the button", at: typed, rest: true }]);
  assert.deepEqual(got.items[1].cards.map((c) => c.status), ["passed", "pending"]);
});

test("a start reads pending only where the server says its agent is opening, or the page drew the turn before any read", async () => {
  const { startPending, workingLine } = await import("../src/chatStream.js");
  const line = (t) => workingLine([], (s) => s.summary, { starting: startPending(t) });
  // ...an answered question, the server's turn a beat from working, its CLI up: the agent is at work, never "waiting to start" (task chat, 2026-12-08)
  assert.equal(line({ id: "t:2", kind: "turn", state: "starting", steps: [] }), "Thinking…");
  assert.equal(line({ id: "t:2", kind: "turn", state: "working", steps: [] }), "Thinking…");
  // ...its CLI really opening, by the server's own trace
  assert.equal(line({ id: "t:2", kind: "turn", state: "starting", opening: true, steps: [] }), "Waiting for the agent to start");
  // ...and the turn the page drew under his line before its read came back
  const got = withMine({ items: [mail], pending: [], working: false }, [{ id: "l-2", kind: "line", text: "Ask Erin", at: new Date(), rest: true }]);
  assert.equal(line(got.items.at(-1)), "Waiting for the agent to start");
});

test("the working dots stand in a strip outside the chat's scroller - never over a line of it, wherever it is scrolled", async () => {
  // jsdom lays nothing out: the box is read from the rules that place it. The dots hang above the footer's host; the scroller ends above them
  const css = (await readFile(new URL("../src/generalWorkspace.css", import.meta.url), "utf-8")).replace(/\/\*[\s\S]*?\*\//g, "");
  const rule = (sel) => { const i = css.search(new RegExp(`(^|\\})\\s*${RegExp.escape?.(sel) ?? sel.replace(/[.*+?^${}()|[\]\\]/g, "\\$&")}\\s*\\{`));
    return i < 0 ? "" : css.slice(css.indexOf("{", i + 1) + 1, css.indexOf("}", css.indexOf("{", i + 1))); };
  // ...a property's px: the first length of its value, or the one added in a calc()
  const px = (sel, prop, last = false) => { const v = rule(sel).match(new RegExp(`(?:^|;)\\s*${prop}:\\s*([^;]+)`))?.[1] || "";
    const all = [...v.matchAll(/(\d+(?:\.\d+)?)px/g)].map((m) => +m[1]); return (last ? all.at(-1) : all[0]) || 0; };
  const host = ".tq-dots-host > .tq-aui-thinking", dots = px(host, "bottom", true) + px(host, "min-height");
  // ...the dots' top, above the footer's top edge: their offset over the host plus their height, less the footer's own padding over the host
  const above = dots - px(".tq-aui-footer", "padding"), strip = px(".tq-aui-viewport:has(+ .tq-aui-footer > .tq-dots-host)", "margin-bottom");
  assert.ok(above > 0, "the dots stand above the footer");
  assert.ok(strip >= above, `the scroller ends ${strip}px above the footer, the dots reach ${above}px up: they would draw over the card at its foot`);
});

// THE OWNER'S CHAT, 2026-12-08: "Agent · working 7s", an empty band, then the dots - a turn at work that has drawn nothing has no head: its dots
// alone say it works, and its head comes with its first words, step or card
test("a turn at work with nothing drawn yet is its dots alone", async () => {
  const { unborn } = await import("../src/chatStream.js");
  assert.equal(unborn({ drawn: [], t: { state: "starting" } }), true);
  assert.equal(unborn({ drawn: [{ type: "said", text: "" }], t: { state: "working" } }), true, "an empty word is nothing drawn");
  assert.equal(unborn({ drawn: [{ type: "said", text: "Looking" }], t: {} }), false);
  assert.equal(unborn({ drawn: [{ type: "work", steps: [{}] }], t: {} }), false);
  assert.equal(unborn({ drawn: [], said: "Done.", t: {} }), false);
  assert.equal(unborn({ drawn: [], marks: [{ id: "r:1" }], t: {} }), false, "a card is drawn");
  assert.equal(unborn({ drawn: [], asked: [{ q: "Which?" }], t: {} }), false);
  assert.equal(unborn({ drawn: [], t: { fail: "429" } }), false);
});
