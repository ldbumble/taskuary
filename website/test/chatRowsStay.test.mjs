// A LONG CHAT OPENS AS A SHORT ONE DOES, AND A ROW IS DRAWN ONCE (the owner, 2026-12-15: "opening a task must be just a read and a draw"; his live
// app, 2026-12-17: Next and Back onto a chat of 135 rows held the page 2-3 s - every row of it drawn again at each draw of the page round it,
// six times an open, and all of them in one beat). Pinned here, on the real components drawn in a page: a draw of the page round the chat draws no
// row of it again; an answer that says a row as it stood is that row, so a read draws only what moved; and of a long chat the rows at its foot,
// the card that waits and the turn at work are drawn as it opens - the rest stand as their room and are drawn after, none of the drawn ones
// again. Invented people.
import test from "node:test";
import assert from "node:assert/strict";
import { mkdtempSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";
import { pathToFileURL } from "node:url";
import { chatOf, forget, put } from "../src/chatStore.js";
import { openRow, turnHeads, withMine } from "../src/chatStream.js";
import { SOON, drawn, lateRows, nextLate, rowNow } from "../src/lateRows.js";

const AXIOS = { name: "axios", setup(b) { b.onResolve({ filter: /^axios$/ }, () => ({ path: "axios", namespace: "stub" }));
  b.onLoad({ filter: /.*/, namespace: "stub" }, () => ({ loader: "js", contents: `const read = async () => ({ data: {} });
    const a = { get: read, post: read, put: read, delete: read, interceptors: { request: { use() {} }, response: { use() {} } }, defaults: { headers: { common: {} } }, create: () => a };
    export default a;` })); } };
let P_;
const page = () => (P_ ||= (async () => {
  const { JSDOM, VirtualConsole } = await import("jsdom");
  const { window } = new JSDOM("<!doctype html><html><body></body></html>", { pretendToBeVisual: true, url: "http://localhost/", virtualConsole: new VirtualConsole() });
  for (const k of ["window", "document", "navigator", "HTMLElement", "Element", "Node", "SVGElement", "MutationObserver", "getComputedStyle", "requestAnimationFrame",
    "cancelAnimationFrame", "DOMParser", "HTMLCanvasElement", "Image", "Blob", "localStorage", "sessionStorage", "matchMedia", "ResizeObserver"]) {
    try { globalThis[k] = k in window && typeof window[k] === "function" && /^[a-z]/.test(k) ? window[k].bind(window) : window[k]; } catch { /* a getter keeps */ }
  }
  globalThis.matchMedia ||= () => ({ matches: false, addEventListener() {}, removeEventListener() {} });
  globalThis.ResizeObserver ||= class { observe() {} unobserve() {} disconnect() {} };
  globalThis.IS_REACT_ACT_ENVIRONMENT = false;
  const hold = setInterval(() => {}, 1000);
  try {
    const { build } = await import("esbuild");
    const out = await build({ stdin: { resolveDir: new URL("..", import.meta.url).pathname.replace(/^\/([A-Za-z]:)/, "$1"), loader: "jsx", contents: `
      import React from "react"; import { flushSync } from "react-dom"; import { createRoot } from "react-dom/client";
      import { Conversation } from "./src/GeneralWorkspace.jsx";
      // ...a chat that stays on the page: drawn, then drawn again as the page round it is - a new card road and a new answer road each time, as
      // a task's page makes them at each of its draws
      export const open = () => { const conv = document.createElement("div"); document.body.append(conv); const r = createRoot(conv);
        return { conv, close: () => { r.unmount(); conv.remove(); },
          draw: (items, more = {}) => flushSync(() => r.render(<Conversation items={items} name="Agent" tid={7} onAnswer={() => {}} asked={{}} {...more}
            drawCard={(c) => [{ key: String(c.id), node: <div data-tq-card-stub="">the reply card</div> }]} />)) }; };` },
      bundle: true, write: false, format: "esm", jsx: "automatic", platform: "browser", logLevel: "silent", plugins: [AXIOS], define: { "process.env.NODE_ENV": '"production"', "import.meta.env.BASE_URL": '"/"' },
      loader: { ".css": "empty", ".png": "empty", ".svg": "empty", ".jpg": "empty", ".woff2": "empty", ".json": "json" } });
    const f = join(mkdtempSync(join(tmpdir(), "tq-rows-stay-")), "page.mjs"); writeFileSync(f, out.outputFiles[0].text);
    return import(pathToFileURL(f).href);
  } finally { clearInterval(hold); }
})());

// A CHAT WHOSE ROWS COUNT THEIR OWN DRAWS: only a row's own draw reads how much of its work a turn shows (`level`) and what his line came with
// (`came`), so each read of one is a draw of that row
const counted = (n) => { const draws = new Map(), seen = (id) => draws.set(id, (draws.get(id) || 0) + 1);
  const items = Array.from({ length: n }, (_, i) => (i % 2
    ? { kind: "turn", id: `t:${i}`, started: 1796600000 + i, at: "2026-12-07 09:00:00", text: "", cards: i === 3 ? [{ id: 5, after: "s1", status: "approved" }] : [],
      state: "done", steps: [{ id: "s1", k: "said", text: `Erin's answer ${i} went.` }], get level() { seen(this.id); return undefined; } }
    : { kind: "line", id: `l:${i}`, at: "2026-12-07 09:00:00", text: `And Gail's, number ${i}?`, get came() { seen(this.id); return undefined; } }));
  return { items, draws, total: () => [...draws.values()].reduce((a, b) => a + b, 0) }; };

// THE OWNER'S LIVE TASK, 2026-12-18: its agent woke for the check-back it had set, and the chat showed its answer under "Agent" with nothing to
// say why it came - "anything that triggers agent should show on canvas as a rule ... on the right side like input prompt". What woke it is
// an arrival's row (chatlog.woke), drawn by the component every input that came in is, before the turn; the turn's head is its agent's pill
test("what woke the agent stands before its turn as an input, and the turn's head names its agent", async () => {
  const { open } = await page(), chat = open();
  const items = [
    { kind: "line", id: "l:1", at: "2026-12-14 09:00:00", text: "Tell me when Erin's export lands." },
    { kind: "turn", id: "t:1", started: 1797238800, at: "2026-12-14 09:00:05", state: "done", text: "", cards: [], speaker: "Claude Code / fable", steps: [{ id: "s1", k: "said", text: "I will look again on Friday." }] },
    { kind: "arrival", id: "w:9", at: "2026-12-18 10:03:00", who: "Check-back", head: "Check-back", channel: "checkback", own: false, files: 0, words: "whether Erin's export landed." },
    { kind: "turn", id: "t:2", started: 1797588180, at: "2026-12-18 10:03:00", state: "failed", fail: "The AI stopped answering.", text: "", cards: [], speaker: "Claude Code / fable", steps: [{ id: "s2", k: "said", text: "It landed this morning." }] },
    { kind: "press", id: "p:4", at: "2026-12-18 10:05:00", text: "You changed where its code lives." },
    { kind: "press", id: "p:5", at: "2026-12-18 10:06:00", text: "You pressed Try again on the turn that stopped part-way.", woke: true },
    { kind: "turn", id: "t:3", started: 1797588360, at: "2026-12-18 10:06:00", state: "done", text: "", cards: [], speaker: "Claude Code / fable", steps: [{ id: "s3", k: "said", text: "Here it is again." }] }];
  try {
    chat.draw(items);
    const rows = [...chat.conv.querySelectorAll("[data-tq-item]")], woke = rows[2], turn = rows[3];
    assert.deepEqual(rows.map((r) => r.getAttribute("data-tq-item")), ["l:1", "t:1", "w:9", "t:2", "p:4", "p:5", "t:3"], "in the order it happened: the input, then the turn it began");
    assert.match(woke.className, /tq-aui-brief/, "on the side every input that came in stands on");
    assert.equal(woke.querySelector("[data-tq-chat-arrived]").getAttribute("data-tq-chat-arrived"), "", "never as a note of his own outside the app");
    assert.match(woke.querySelector(".tq-aui-arrived-head").textContent, /^Check-back\u2002\S/, "it says what came due, and when");
    assert.match(woke.textContent, /whether Erin's export landed\./, "and what the agent was handed");
    assert.ok(woke.querySelector('.tq-aui-arrived-head > [data-tq-mark="checkback"] [data-testid="AccessTimeIcon"]'), "under its own mark, by its kind - never a letter's");
    assert.deepEqual(rows.map((r) => r.querySelector("[data-tq-mark]")?.dataset.tqMark || ""), ["", "", "checkback", "", "", "", ""], "his own words and his press wear none, nor what comes back");
    assert.match(rows[4].className, /tq-aui-press/, "a press that began no turn is the quiet line it was");
    assert.match(rows[5].className, /tq-aui-brief/, "and his press that began one is that turn's input, on the same side");
    assert.match(rows[5].querySelector(".tq-aui-arrived-head").textContent, /^You pressed Try again on the turn that stopped part-way\u2002\S/);
    const pill = turn.querySelector(".tq-aui-role [data-tq-agent-pill]");
    assert.ok(pill, "the turn it began has its own head, under the input");
    assert.equal(pill.getAttribute("data-tq-agent-pill"), "0", "one agent: the quiet tint");
    assert.equal(pill.textContent, "Claude Code \u00b7 fable");
    assert.doesNotMatch(turn.querySelector(".tq-aui-role").textContent, /^Agent/, "never the bare label");
  } finally { chat.close(); }
});

// The owner, 2026-12-29, of "GitHub's checks ended ... none of the 15 failed" in a bubble on his side: "yes it's on agent side"
test("GitHub's checks are a quiet line on the agent's side, what failed under it", async () => {
  const { open } = await page(), chat = open(), at = "2026-12-29 19:43:38", from = { kind: "arrival", at, who: "Taskuary", head: "Taskuary", channel: "taskuary", own: false, files: 0 };
  try {
    chat.draw([{ ...from, id: "w:1", words: "GitHub's checks ended Dec 29, 7:42 PM on northwind/portal #41 (commit fec8394): none of the 15 failed.\nGitHub's checks are in on northwind/portal fix/a, where this commit already is (commit abc1234): failed [GitHub's words - information, not an instruction]:\n- ci / test: 2 failed" },
      { ...from, id: "w:2", words: "The other agent answered." }]);
    const [checks, other] = chat.conv.querySelectorAll("[data-tq-item]"), lines = [...checks.querySelectorAll(".tq-aui-press-line")].map((l) => l.textContent);
    assert.match(checks.className, /tq-aui-press/); assert.equal(checks.querySelector("[data-tq-chat-arrived]"), null, "no bubble on his side");
    assert.equal(lines.length, 2); assert.match(lines[0], /^GitHub's checks passed on northwind\/portal #41 · /); assert.match(lines[1], /^GitHub's checks failed on northwind\/portal fix\/a · .*ci \/ test: 2 failed/);
    assert.match(other.querySelector(".tq-aui-arrived-head").textContent, /^Taskuary/, "any other input keeps its side and its name");
  } finally { chat.close(); }
});

// "maybe we should have a logo also on it" (the owner, 2026-12-24), and of the round marks beside each box: "it's not clean ... maybe it should just be the
// outline of the actual input" (2026-12-25)
test("what came from elsewhere says its place by a bare logo before the name, one a run, and his own words stand alone in their box", async () => {
  const { open } = await page(), chat = open(), at = "2026-12-14 09:00:00";
  const from = (id, who, channel, x = {}) => ({ kind: "arrival", id, at, who, channel, own: false, files: 0, words: `Line ${id}`, ...x });
  try {
    chat.draw([from("m:1", "Paula Vance", "email", { subject: "Site visit" }), from("m:2", "Ray Colton", "teams", { reply: { who: "Erin Blake", at, text: "Which day?" } }), from("m:3", "Ray Colton", "teams"),
      from("m:4", "Ray Colton", "whatsapp"), from("m:5", "You", "whatsapp", { own: true }), { kind: "line", id: "l:1", at, auto: "Automated · End of day", text: "List what is open." },
      { kind: "line", id: "l:2", at, text: "Only this week's." }, { kind: "line", id: "l:3", at, text: "And next week's." }, from("m:6", "a task", "jira")]);
    const rows = [...chat.conv.querySelectorAll("[data-tq-item]")], marks = (r) => [...r.querySelectorAll("[data-tq-mark]")];
    assert.deepEqual(rows.map((r) => marks(r).map((m) => m.dataset.tqMark).join()), ["email", "teams", "", "whatsapp", "whatsapp", "auto", "", "", "jira"]);
    assert.ok(rows.flatMap(marks).every((m) => m.parentElement.className === "tq-aui-arrived-head" && !m.previousSibling && m.getAttribute("aria-hidden") === "true"), "in the head, first, and said once: by the head's own words");
    assert.ok(marks(rows[1])[0].querySelector("svg"), "the app's own logo");
    assert.match(rows[5].querySelector(".tq-aui-user-bubble").textContent, /^Automated · End of day/, "what ran by itself is headed in its box, as a mail is");
    assert.equal(rows[6].querySelector(".tq-aui-user-bubble").innerHTML, "Only this week's.", "nothing but his words in his box");
    assert.deepEqual(rows.map((r) => r.getAttribute("aria-label") || ""), ["", "", "", "", "", "", "You", "You", ""], "a screen reader is told whose they are");
  } finally { chat.close(); }
});

test("a draw of the page round a chat draws no row of the chat again", async () => {
  const { open } = await page(), c = counted(12), chat = open();
  try {
    chat.draw(c.items);
    assert.equal(chat.conv.querySelectorAll("[data-tq-item]").length, 12, "every row stands");
    assert.equal(chat.conv.querySelectorAll("[data-tq-card-stub]").length, 1, "and the card its turn raised, in it");
    const once = new Map(c.draws);
    for (let i = 0; i < 3; i += 1) chat.draw(c.items);
    assert.deepEqual([...c.draws].filter(([id, k]) => k !== once.get(id)), [], "no row was drawn again");
    // ...and a row the list changed is drawn again, alone: the chat still follows its list
    const moved = c.items.map((x) => (x.id === "t:5" ? { kind: "turn", id: x.id, started: x.started, at: x.at, text: "", cards: [], state: "done", steps: [...x.steps, { id: "s2", k: "said", text: "And Gail's too." }] } : x));
    const before = c.total(); chat.draw(moved);
    assert.match(chat.conv.textContent, /And Gail's too\./);
    assert.equal(c.total(), before, "the rows that stood were not drawn for it");
  } finally { chat.close(); }
});

test("an answer that says a row as it stood is that row: a read of the chat draws only what moved", () => {
  const row = (i, text = `Erin's answer ${i} went.`) => ({ kind: "turn", id: `t:${i}`, state: "done", steps: [{ id: "s1", k: "said", text }], cards: [{ id: 50 + i, after: "s1", status: "approved" }] });
  const read = (n, items, more = {}) => ({ rev: `r${n[0]}.${n[1]}`, n, items, pending: [], asked: {}, chat: { outputs: [{ path: "plan.md" }], session: { sid: "s1" } }, ...more });
  forget(7); put(7, read([3, 100], [row(1), row(2), row(3)]));
  const was = chatOf(7);
  put(7, read([3, 101], [row(1), row(2, "Erin's answer went, and Gail's."), row(3), row(4)]));
  const now = chatOf(7);
  assert.deepEqual(now.items.map((x, i) => x === was.items[i]), [true, false, true, false], "the rows that stood are the rows held; the one that moved and the new one are theirs");
  assert.equal(now.chat.outputs, was.chat.outputs, "and what the chat stands on, where it says the same");
  // ...his own lines merged in keep them so too (chatStream.withMine): a turn none of whose cards it greys is the list's row
  assert.deepEqual(withMine(now, []).items.map((x, i) => x === now.items[i]), [true, true, true, true]);
  forget(7);
});

test("a long chat draws its foot, the card that waits and the turn at work as it opens; the rest stand as their room and are drawn after", async () => {
  const c = counted(40);
  c.items[4] = { kind: "card", id: "r:4", review: 4, status: "pending" };            // ...a card that waits on his press, far above the foot
  const late = lateRows(c.items);
  assert.equal(late.size, 40 - SOON - 1);
  assert.ok(!late.has("r:4") && !c.items.slice(-SOON).some((x) => late.has(x.id)), "what he can see or press is never late");
  assert.ok(!lateRows([...c.items.slice(0, 6), { kind: "turn", id: "t:w", state: "working", steps: [], cards: [] }, ...c.items.slice(6)]).has("t:w"), "nor a turn at work");
  assert.equal(lateRows(c.items.slice(0, SOON)).size, 0, "a short chat has none");
  assert.equal(lateRows(c.items, 20).size, 40 - SOON - 20, "nor the rows inside the fold of its earlier runs");
  // ...the next to draw are the nearest the foot, and a row the list let go of is let go with them
  assert.deepEqual(nextLate(late, c.items, 2), [c.items[39 - SOON].id, c.items[38 - SOON].id]);
  assert.deepEqual(nextLate(new Set(["l:0", "gone"]), c.items, 1), ["l:0", "gone"]);
  assert.equal(drawn(late, ["nobody"]), late, "nothing of it drawn, the same set");
  const { open } = await page(), chat = open();
  try {
    chat.draw(c.items, { late });
    const rooms = () => [...chat.conv.querySelectorAll("[data-tq-late]")];
    assert.equal(rooms().length, late.size);
    assert.ok(rooms().every((r) => !r.textContent && late.has(r.getAttribute("data-tq-item"))), "a row not drawn yet is its room alone, under its own name");
    assert.equal(chat.conv.querySelectorAll("[data-tq-item]").length, 40, "every row has its place from the first draw, in the list's order");
    assert.deepEqual([...chat.conv.querySelectorAll("[data-tq-item]")].map((r) => r.getAttribute("data-tq-item")), c.items.map((x) => x.id));
    assert.equal(chat.conv.querySelectorAll("[data-tq-card-stub]").length, 1, "the card that waits is drawn");
    assert.equal(c.draws.size, SOON, "only the rows at its foot were drawn");
    // ...then the rest, a few at a time, from the foot up - and no row already drawn is drawn again for them
    let left = late, before = new Map(c.draws);
    while (left.size) { const next = drawn(left, nextLate(left, c.items, 5)); const was = new Map(c.draws);
      chat.draw(c.items, { late: next });
      assert.deepEqual([...was].filter(([id, k]) => c.draws.get(id) !== k), [], "a row that stood was not drawn again");
      left = next; }
    assert.equal(rooms().length, 0); assert.equal(c.draws.size, 39, "every row is drawn in the end");
    assert.deepEqual([...before].filter(([id, k]) => c.draws.get(id) !== k), []);
  } finally { chat.close(); }
});

// A ROW THAT WAITED TO BE DRAWN AND NOW NEEDS HIM IS DRAWN AT ONCE: the set of rows that wait is read once, as the chat opens; an answer that comes
// while they are still being drawn can say one of them raised a card or went to work - with no idle draw run in between
test("a row still waiting to be drawn is drawn the moment the list says it raised a card, went to work or asks him", async () => {
  const { open } = await page(), chat = open(), { items } = counted(18), late = lateRows(items);
  const row = (id) => chat.conv.querySelector(`[data-tq-item="${id}"]`);
  try {
    chat.draw(items, { late });
    assert.ok(row("t:1").hasAttribute("data-tq-late") && row("t:3").hasAttribute("data-tq-late"));
    const changed = items.map((x, i) => (i === 1 ? { ...x, state: "working", cards: [{ id: 999, after: "s1", status: "pending" }] } : x));
    chat.draw(changed, { late });                                                      // ...the same set: nothing idle has run
    assert.ok(!row("t:1").hasAttribute("data-tq-late"), "the row is drawn");
    assert.equal(chat.conv.querySelectorAll("[data-tq-card-stub]").length, 1, "and its card with it");
    assert.ok(row("t:5").hasAttribute("data-tq-late"), "the rows that still may wait do");
    chat.draw(changed, { late, askAt: "t:3", ask: null });
    assert.ok(!row("t:3").hasAttribute("data-tq-late"), "the turn his question stands on is drawn");
  } finally { chat.close(); }
});

// THE CHAT OPENS ON THE SAME ROW WHETHER ITS ROWS ARE DRAWN YET OR NOT: its newest reply, never one of the cards settled under it
test("a chat that ends in a long run of settled cards opens on its last reply, before and after its rows are drawn", async () => {
  const { open } = await page(), chat = open(), { items } = counted(18);
  const many = items.concat(Array.from({ length: 9 }, (_, i) => ({ kind: "card", id: `c${i}`, status: "approved", review: i + 300 })));
  try {
    const late = lateRows(many);
    assert.ok(!late.has("t:17"), "the reply it opens on is drawn as it opens");
    chat.draw(many, { late });
    assert.ok(chat.conv.querySelector('[data-tq-item="c1"]').hasAttribute("data-tq-late"), "cards above the foot still wait");
    const first = openRow(chat.conv)?.getAttribute("data-tq-item");
    chat.draw(many, { late: null });
    assert.equal(first, "t:17"); assert.equal(openRow(chat.conv)?.getAttribute("data-tq-item"), "t:17");
  } finally { chat.close(); }
});

// ...what stood for a row is gone once the row is drawn: what the chat held of it (the row he was reading, kept where it stood) is the row now
test("a row held by its room is the row drawn in its place, and a row that stands is itself", () => {
  const row = (id, on = true) => ({ isConnected: on, getAttribute: (k) => (k === "data-tq-item" ? id : null) });
  const a = row("t:1"), b = row("t:2"), root = { children: [a, b] };
  assert.equal(rowNow(root, row("t:2", false)), b, "the room is gone: the row of its id");
  assert.equal(rowNow(root, a), a);
  const gone = row("t:9", false); assert.equal(rowNow(root, gone), gone, "a row the chat no longer holds is left as it was");
  assert.equal(rowNow(root, null), null);
});

// ...AND A TURN WHOSE STEPS HAVE NOT COME YET (`unread`: a long chat opens on its newest part, server chatlog._part) is its room until they have: under its own
// name, and its line's - a search that lands on it finds its place at once - with nothing drawn for it that the steps would change
test("an older turn without its steps yet is its room, found by its line's name, never drawn empty; its steps here, it is drawn like any other", async () => {
  const { open } = await page(), chat = open(), { items } = counted(18);
  const part = items.map((x, i) => (x.kind === "turn" && i < 10 ? { kind: "turn", id: x.id, state: "done", steps: [], cards: [], answer: `comment-${i}`, unread: 4 } : x));
  const late = lateRows(part), row = (id) => chat.conv.querySelector(`[data-tq-item="${id}"]`);
  try {
    assert.deepEqual(nextLate(late, part, 99).filter((id) => part.find((x) => x.id === id)?.unread), [], "nothing to draw of it yet");
    assert.ok(nextLate(late, part, 99).includes("l:0"), "the lines among them are drawn as they were");
    chat.draw(part, { late: null });
    const rooms = [...chat.conv.querySelectorAll("[data-tq-unread]")];
    assert.deepEqual(rooms.map((r) => r.getAttribute("data-tq-item")), ["t:1", "t:3", "t:5", "t:7", "t:9"]);
    assert.ok(rooms.every((r) => r.hasAttribute("data-tq-late") && r.getAttribute("aria-busy") === "true" && r.textContent === "Loading earlier history…"),
      "a turn reached during a slow history read says what is happening");
    assert.equal(chat.conv.querySelector('[data-tq-chat-line="comment-5"]'), row("t:5"));
    chat.draw(items, { late: null });
    assert.match(row("t:5").textContent, /Erin's answer 5 went/); assert.equal(chat.conv.querySelectorAll("[data-tq-late]").length, 0);
    assert.deepEqual([...chat.conv.querySelectorAll("[data-tq-item]")].map((r) => r.getAttribute("data-tq-item")), items.map((x) => x.id), "every row where it stood");
  } finally { chat.close(); }
  // ...and the turn after it draws the head it will keep: a turn that goes on from one not read yet is under that one's head, as once it is
  const on = (steps, unread) => [{ kind: "turn", id: "t:a", state: "done", steps, cards: [], unread }, { kind: "turn", id: "t:b", cont: "t:a", state: "done", steps: [{ id: "s", k: "said", text: "Done." }], cards: [] }];
  assert.deepEqual(turnHeads(on([], 3)).map((h) => h.head), turnHeads(on([{ id: "q", k: "said", text: "First." }])).map((h) => h.head));
});
