// WHAT HE CAN PICK AS HE TYPES (suggest.js, SuggestChips.jsx, AgentSummary.OneBox): things from his world offered under his caret, found
// at once and ordered by Jev at a pause; a pick is a token - one unit - and Enter sends his line with its tokens as facts. Invented people.
import test from "node:test";
import assert from "node:assert/strict";
import fs from "node:fs";
import { PAUSE, boxKey, cut, locate, onListKey, pct, pick, picked, picking, placeList, reconcile, relayOnce, segments, skipOf, suggester } from "../src/suggest.js";

const src = (f) => fs.readFileSync(new URL(`../src/${f}`, import.meta.url), "utf8");
// a hand-turned clock and timer, so a test says exactly when he paused
function clockwork() {
  let t = 0, n = 0; const due = new Map();
  return {
    clock: () => t,
    timer: (f, ms) => { const id = ++n; due.set(id, [t + ms, f]); return id; },
    untimer: (id) => due.delete(id),
    async pass(ms) { t += ms; for (const [id, [at, f]] of [...due]) if (at <= t) { due.delete(id); f(); } await new Promise((r) => setImmediate(r)); },
  };
}
const EMAIL = { kind: "action", id: "email", label: "Email", sub: "on Gmail", span: [0, 5], match: "email" };
const ERIN = { kind: "person", id: "erin@northwind.example", label: "Erin Blake", sub: "erin@northwind.example", span: [6, 8], match: "er" };

// ---- a token is one unit ------------------------------------------------------------------------------------------------------

test("a pick swaps the words it matched for one token; the words he typed after it stay his", () => {
  let b = pick("email er", [], EMAIL, 8);
  assert.deepEqual(b, { text: "Email er", toks: [{ start: 0, end: 5, kind: "action", id: "email", label: "Email" }], caret: 8 },
    "picked for an earlier word, the caret stays where he was typing");
  b = pick(b.text, b.toks, ERIN, b.caret);
  assert.equal(b.text, "Email Erin Blake ");
  assert.deepEqual(b.toks.map((t) => [t.start, t.end, t.label]), [[0, 5, "Email"], [6, 16, "Erin Blake"]]);
  assert.equal(b.caret, 17, "...and past the token for the word at his caret, a space after it");
  assert.deepEqual(picked(b.toks), [{ kind: "action", id: "email", label: "Email" }, { kind: "person", id: "erin@northwind.example", label: "Erin Blake" }]);
  assert.deepEqual(skipOf(b.toks), [[0, 5], [6, 16]]);
  // ...a chip whose words moved since it was offered is put where they now are; one whose words are gone puts nothing
  assert.deepEqual(locate({ ...ERIN, span: [0, 2] }, "Email er", 8), [6, 8]);
  assert.equal(pick("Email ", [], ERIN, 6), null);
});

test("a thing found by meaning keeps his words: the token goes after them, never over them", () => {
  // ...the owner, 2026-12-04: "send" picked as Email became "Email" - his word was gone
  const r = pick("send", [], { kind: "action", id: "email", label: "Email", span: [4, 4], match: "" }, 4);
  assert.equal(r.text, "send Email ");
  assert.deepEqual(r.toks.map((t) => [t.start, t.end, r.text.slice(t.start, t.end)]), [[5, 10, "Email"]]);
  assert.equal(r.caret, 11);
});

test("Backspace and Delete take a token out whole - at its edge, inside it, or a selection reaching into it", () => {
  const text = "Email Erin Blake about it", toks = [{ start: 0, end: 5, kind: "action", id: "email", label: "Email" },
    { start: 6, end: 16, kind: "person", id: "erin@northwind.example", label: "Erin Blake" }];
  const bs = cut("Backspace", text, toks, 16);
  assert.deepEqual([bs.text, bs.caret, bs.toks.map((t) => t.label)], ["Email  about it", 6, ["Email"]]);
  const del = cut("Delete", text, toks, 6);
  assert.equal(del.text, "Email  about it");
  assert.equal(cut("Backspace", text, toks, 9).text, "Email  about it", "inside it: the whole token");
  const sel = cut("Backspace", text, toks, 3, 8);
  assert.deepEqual([sel.text, sel.toks], [" about it", []], "a selection into two tokens takes both whole");
  assert.equal(cut("Backspace", text, toks, 20), null, "a plain word is the box's own Backspace");
  assert.equal(cut("Backspace", text, toks, 17), null, "...the space after a token too");
  const after = cut("Backspace", text, toks, 5);
  assert.deepEqual(after.toks.map((t) => [t.start, t.end]), [[1, 11]], "the tokens after it move back");
});

test("his typing moves the tokens after it, and typing into one makes it words again", () => {
  const toks = [{ start: 0, end: 5, kind: "action", id: "email", label: "Email" }, { start: 6, end: 16, kind: "person", id: "e", label: "Erin Blake" }];
  const t = "Email Erin Blake ";
  assert.deepEqual(reconcile(toks, t, `${t}today`), toks);
  assert.deepEqual(reconcile(toks, t, `Please ${t}`).map((x) => [x.start, x.end]), [[7, 12], [13, 23]]);
  assert.deepEqual(reconcile(toks, t, "Email Erik Blake ").map((x) => x.label), ["Email"]);
  assert.deepEqual(reconcile(toks, t, ""), [], "a sent box holds none");
});

test("the layer behind the words: each token its own piece, and a mark at the caret", () => {
  const toks = [{ start: 0, end: 5, kind: "action", id: "email", label: "Email" }];
  assert.deepEqual(segments("Email er", toks, 8), [{ t: "Email", tok: toks[0] }, { t: " er" }, { caret: true }]);
  assert.deepEqual(segments("Email er", toks, 6), [{ t: "Email", tok: toks[0] }, { t: " " }, { caret: true }, { t: "er" }]);
  assert.deepEqual(segments("Email er", toks, 0), [{ caret: true }, { t: "Email", tok: toks[0] }, { t: " er" }]);
  assert.deepEqual(segments("Email er", toks), [{ t: "Email", tok: toks[0] }, { t: " er" }]);
});

// ---- the asks ------------------------------------------------------------------------------------------------------------------

test("each change asks for the things at once, and once more after a pause for Jev's order - stale answers never drawn", async () => {
  const w = clockwork(), asked = [], drawn = [];
  const s = suggester({ ...w, post: async (b) => { asked.push([b.text, b.rank]); return { chips: [b.rank ? ERIN : EMAIL], ranker: b.rank ? "subq" : "plain" }; },
    show: (c, k, ranked) => drawn.push([k, c.map((x) => x.label), ranked]) });
  for (const t of ["e", "em", "email", "email e", "email er"]) { s.typed(t, t.length); await w.pass(40); }
  assert.deepEqual(asked, [["e", false], ["em", false], ["email", false], ["email e", false], ["email er", false]], "(a) at every change, no Jev while he types");
  await w.pass(PAUSE);
  assert.deepEqual(asked.at(-1), ["email er", true], "(b) once he pauses");
  assert.deepEqual(drawn.at(-1), [boxKey("email er", 8), ["Erin Blake"], true]);
});

test("a plain answer never overwrites Jev's order, and a Jev that fails leaves the plain list standing", async () => {
  const w = clockwork(), drawn = [], waits = [];
  const s = suggester({ ...w, show: (c, k, r) => drawn.push([c.map((x) => x.label), r]),
    post: (b) => new Promise((res, rej) => waits.push([b, res, rej])) });
  s.typed("email er", 8); await w.pass(PAUSE);
  const [[plain, plainDone], [ranked, rankDone]] = waits;
  assert.equal(plain.rank, false); assert.equal(ranked.rank, true);
  rankDone({ chips: [ERIN, EMAIL] }); await w.pass(0);
  plainDone({ chips: [EMAIL, ERIN] }); await w.pass(0);
  assert.deepEqual(drawn, [[["Erin Blake", "Email"], true]], "the late plain answer is not drawn over Jev's");
  s.typed("email eri", 9); await w.pass(PAUSE);
  waits[2][1]({ chips: [EMAIL, ERIN] }); await w.pass(0);
  waits[3][2](new Error("slow")); await w.pass(0);
  assert.deepEqual(drawn.at(-1), [["Email", "Erin Blake"], false], "a failed rank leaves (a)'s list, never a blank one");
});

test("typing on aborts what was asked; the server's off quiets the box", async () => {
  const w = clockwork(), aborted = [], asked = [];
  const s = suggester({ ...w, show: () => {}, post: (b, signal) => { asked.push(b.text); signal?.addEventListener?.("abort", () => aborted.push(b.text)); return new Promise(() => {}); } });
  s.typed("draft", 5); s.typed("draft the", 9);
  assert.deepEqual(aborted, ["draft"]);
  const q = suggester({ ...w, show: () => {}, post: async (b) => { asked.push(`q:${b.text}`); return { chips: [], why: "off" }; } });
  q.typed("reply", 5); await w.pass(PAUSE); q.typed("reply to", 8); await w.pass(PAUSE);
  assert.deepEqual(asked.filter((a) => a.startsWith("q:")), ["q:reply", "q:reply"], "nothing more once it said off");
});

test("after a send nothing is drawn or asked for those words until he types again", async () => {
  const w = clockwork(), asked = [], drawn = [];
  const s = suggester({ ...w, post: async (b) => { asked.push(b.text); return { chips: [EMAIL] }; }, show: (c, k) => drawn.push([k, c.length]) });
  s.sent("email er");
  s.typed("email er", 8); await w.pass(PAUSE * 2);
  assert.deepEqual(asked, [], "the words he sent, put back by a refused start, are not asked again");
  s.typed("email er today", 14); await w.pass(PAUSE);
  assert.deepEqual(asked, ["email er today", "email er today"]);
});

// ---- the keys ----------------------------------------------------------------------------------------------------------------

test("arrows move the lit row, Tab takes it, Esc hides; Enter sends the box - except while he picks with '@' or '/'", () => {
  const list = [EMAIL, ERIN], took = [], moved = [];
  let hid = 0, sent = 0;
  const key = (k, o = {}, more = {}) => { let held = false; const e = { key: k, preventDefault() { held = true; }, stopPropagation() {}, nativeEvent: {}, ...o };
    return [onListKey(e, list, { active: 1, take: (c) => took.push(c.label), hide: () => hid++, sent: () => sent++, move: (d) => moved.push(d), ...more }), held]; };
  assert.deepEqual(key("ArrowDown"), [true, true]); assert.deepEqual(key("ArrowUp"), [true, true]); assert.deepEqual(moved, [1, -1]);
  assert.deepEqual(key("Tab"), [true, true]); assert.deepEqual(took, ["Erin Blake"]);
  assert.deepEqual(key("Escape"), [true, true]); assert.equal(hid, 1);
  assert.deepEqual(key("Enter"), [false, false], "Enter is the box's own: it sends");
  assert.equal(sent, 1, "...and the list goes with the send");
  assert.deepEqual(key("Enter", {}, { trigger: true }), [true, true], "picking with '@' or '/', Enter takes the lit row");
  assert.deepEqual(took, ["Erin Blake", "Erin Blake"]);
  assert.deepEqual(key("Tab", { shiftKey: true }), [false, false]);
  assert.equal(onListKey({ key: "Tab", preventDefault() { throw new Error("no list, no hold"); }, nativeEvent: {} }, [], { take() {}, hide() {}, sent() {}, move() {} }), false);
  assert.ok(picking("loop in @er") && picking("/po") && picking("send it /") && !picking("a/b") && !picking("email er") && !picking("mail@x"));
});

test("the list stands by his caret, under it in the window's top half and over it in the bottom half, inside the window", () => {
  assert.deepEqual(placeList({ left: 490, top: 177, bottom: 195 }, { top: 162, bottom: 210 }, 800, 1280), { left: 476, width: 360, top: 201 });
  assert.deepEqual(placeList({ left: 650, top: 667, bottom: 685 }, { top: 652, bottom: 700 }, 800, 1280), { left: 636, width: 360, bottom: 139 });
  assert.equal(placeList({ left: 1270, top: 10, bottom: 20 }, { top: 0, bottom: 30 }, 800, 1280).left, 912, "never off the right edge");
  assert.equal(pct([300, 100, 200, 400], 50), 300);
});

// ---- the doors: picking sends nothing, Enter carries the tokens ----------------------------------------------------------------

test("picking only edits his words: the one call is /api/suggest, and a pick calls put, never a send", () => {
  const sc = src("SuggestChips.jsx");
  assert.deepEqual([...sc.matchAll(/api\.(\w+)\("([^"]+)"/g)].map((m) => `${m[1]} ${m[2]}`), ["post /api/suggest"]);
  assert.match(sc, /const take = \(c\) => \{\s*const got = pick\(t, toks, c, at\);/);
  assert.doesNotMatch(sc, /onSend|submit|sendLine|requestSubmit|\/api\/start|assistant\/messages/);
  assert.match(sc, /const got = cut\(e\.key, t, toks, el\.selectionStart, el\.selectionEnd\);/, "Backspace takes a token whole");
  assert.match(sc, /createPortal\(/); assert.doesNotMatch(sc, /CircularProgress|Spinner|Loading/);
  // ...the recording's findings: the caret is read off the box as it stands (a kept one asked for 'email e' as if after the space, and the
  // list blinked off), and the list stands at the start of the words it is for (it slid with every key)
  assert.match(sc, /at = el0 && el0\.value === t \? Math\.min\(el0\.selectionStart \?\? t\.length, t\.length\) : t\.length;/);
  assert.match(sc, /const anchor = starts\.length \? Math\.min\(at, \.\.\.starts\) : at;/);
  assert.match(sc, /segments\(sg\.text, sg\.toks, sg\.anchor\)/);
  const css = src("generalWorkspace.css");
  assert.match(css, /\.tq-suggest \{ position: fixed;/, "the list never moves the box");
  assert.match(css, /\.tq-tok-layer \{ position: absolute; z-index: 0;[^}]*pointer-events: none; color: transparent;/, "a token is drawn behind his own text");
});

test("Enter carries the tokens: New's start and a task's line post them with his words, read at the press", () => {
  const box = src("AgentSummary.jsx");
  assert.match(box, /<SuggestChips sg=\{sg\} \/>/);
  assert.match(box, /suggest=\{onSend && !busy \? \{ text, put: setText, where, taskId, picks \} : null\}/);
  const nw = src("NewSheet.jsx");
  assert.match(nw, /<PromptBox[^\n]*where="new" picks=\{kind === "chat" \? boxPicks : null\}/);
  assert.match(nw, /const things = boxPicks\.list;\s*setSentLine\(about\); setText\(""\);/, "read before the box empties");
  assert.match(nw, /api\.post\("\/api\/start", \{ text: about, [^\n]*\.\.\.\(things\.length \? \{ picked: things \} : \{\}\) \}\)/);
  const gw = src("GeneralWorkspace.jsx");
  assert.match(gw, /const things = given == null \? boxPicks\.list : \[\];/, "only a line typed in the box carries them");
  assert.match(gw, /assistant\/messages`, \{ text: w, [^\n]*\n\s*\.\.\.\(things\.length \? \{ picked: things \} : \{\}\) \}/);
  assert.match(gw, /suggest=\{\{ text: boxText, put: \(w\) => runtime\.thread\.composer\.setText\(w\), where: "task", taskId: task\?\.TaskId \?\? null, picks: start \? null : boxPicks \}\}/);
});

// WALK 11: typing a long line into a task's box crashed the page ("Maximum update depth exceeded") - the layer behind the words re-laid
// itself over the box each render while the box moved again, and each correction was a render of its own. One correction a line of his:
// what it cannot settle waits for his next key, or a resize
test("the layer behind the words is laid over the box again once a line of his, never in a loop", () => {
  const box = { top: 100.4, left: 600.6 }, off = { top: 99, left: 602 }, held = { current: null };
  assert.equal(relayOnce(held, "Ray says", box, off), true);
  assert.equal(relayOnce(held, "Ray says", box, off), false, "the same line: no second correction, whatever the layer reads");
  assert.equal(relayOnce(held, "Ray says h", box, off), true, "his next key may correct it once more");
  assert.equal(relayOnce({ current: null }, "Ray", box, { top: 100.6, left: 600.3 }), false, "under half a pixel off: nothing to do");
});

test("a step of a system his line names goes after his words; then its table swaps only the letters that start it", () => {
  const line = "check in Finance SQL on t";
  const QUERY = { kind: "action", id: "read:7:mssql", label: "Query Finance SQL", sub: "read on Finance SQL", span: [line.length, line.length], match: "" };
  let b = pick(line, [], QUERY, line.length);
  assert.equal(b.text, "check in Finance SQL on t Query Finance SQL ", "his words kept - 'in Finance SQL' is never swapped");
  assert.deepEqual(picked(b.toks), [{ kind: "action", id: "read:7:mssql", label: "Query Finance SQL" }]);
  const typed = b.text + "inv", at = b.text.length;
  const INV = { kind: "table", id: "7:dbo.Invoices", label: "table dbo.Invoices", sub: "in Finance SQL", span: [at, at + 3], match: "inv" };
  b = pick(typed, b.toks, INV, typed.length);
  assert.equal(b.text, "check in Finance SQL on t Query Finance SQL table dbo.Invoices ");
  assert.deepEqual(picked(b.toks).map((t) => t.kind), ["action", "table"]);
  assert.deepEqual(skipOf(b.toks).length, picked(b.toks).length, "the page sends its tokens and their places in one order");
});
