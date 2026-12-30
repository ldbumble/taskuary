// WHAT HE CAN PICK AS HE TYPES (suggest.js, SuggestChips.jsx, AgentSummary.OneBox): things from his world offered under his caret, found
// at once and ordered by Jev at a pause; a pick is a token - one unit - and Enter sends his line with its tokens as facts. Invented people.
import test from "node:test";
import assert from "node:assert/strict";
import fs from "node:fs";
import { PAUSE, boxKey, cut, kindWord, locate, onListKey, pct, pick, picked, picking, placeList, reconcile, relayOnce, segments, skipOf, suggester, fits, standing } from "../src/suggest.js";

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

// PROMPT COMPLETION ONLY ON PAUSE (the owner, 2026-12-04: "Typing should never be slow.. Prompt completion only on pause.."): nothing is asked
// while he types - one ask, at his pause, in the decision model's order (its plain order where there is none)
test("a burst asks nothing per keystroke; one ask at his pause - stale answers never drawn", async () => {
  const w = clockwork(), asked = [], drawn = [];
  const s = suggester({ ...w, post: async (b) => { asked.push([b.text, b.rank]); return { chips: [ERIN], ranker: "subq" }; },
    show: (c, k, ranked) => drawn.push([k, c.map((x) => x.label), ranked]) });
  for (const t of ["e", "em", "email", "email e", "email er"]) { s.typed(t, t.length); await w.pass(40); }
  assert.deepEqual(asked, [], "nothing while he types");
  await w.pass(PAUSE);
  assert.deepEqual(asked, [["email er", true]], "one ask, at the pause, for the box as it stands");
  assert.deepEqual(drawn.at(-1), [boxKey("email er", 8), ["Erin Blake"], true]);
});

test("a 40-character burst sends no request per keystroke, and the same box asked again re-arms nothing", async () => {
  const w = clockwork(), asked = [];
  const s = suggester({ ...w, post: async (b) => { asked.push(b.rank); return { chips: [EMAIL] }; }, show: () => {} });
  const line = "email erin about the plans for tuesday ok";
  for (let i = 1; i <= 40; i++) { s.typed(line.slice(0, i), i); s.typed(line.slice(0, i), i); await w.pass(30); }
  assert.deepEqual(asked, [], "no request during the burst");
  await w.pass(PAUSE);
  assert.deepEqual(asked, [true], "one ask after it");
});

test("a late answer for words he has typed past is never drawn; a failed ask leaves what stands", async () => {
  const w = clockwork(), drawn = [], waits = [];
  const s = suggester({ ...w, show: (c, k, r) => drawn.push([c.map((x) => x.label), r]),
    post: (b) => new Promise((res, rej) => waits.push([b, res, rej])) });
  s.typed("email er", 8); await w.pass(PAUSE);
  s.typed("email eri", 9);
  waits[0][1]({ chips: [ERIN] }); await w.pass(0);
  assert.deepEqual(drawn, [], "the answer for 'email er' is nobody's once he typed on");
  await w.pass(PAUSE); waits[1][2](new Error("slow")); await w.pass(0);
  assert.deepEqual(drawn, [], "a failed ask draws no blank list over what stands");
});

test("typing on aborts what was asked; the server's off quiets the box", async () => {
  const w = clockwork(), aborted = [], asked = [];
  const s = suggester({ ...w, show: () => {}, post: (b, signal) => { asked.push(b.text); signal?.addEventListener?.("abort", () => aborted.push(b.text)); return new Promise(() => {}); } });
  s.typed("draft", 5); await w.pass(PAUSE); s.typed("draft the", 9);
  assert.deepEqual(aborted, ["draft"]);
  const q = suggester({ ...w, show: () => {}, post: async (b) => { asked.push(`q:${b.text}`); return { chips: [], why: "off" }; } });
  q.typed("reply", 5); await w.pass(PAUSE); q.typed("reply to", 8); await w.pass(PAUSE);
  assert.deepEqual(asked.filter((a) => a.startsWith("q:")), ["q:reply"], "nothing more once it said off");
});

test("after a send nothing is drawn or asked for those words until he types again", async () => {
  const w = clockwork(), asked = [], drawn = [];
  const s = suggester({ ...w, post: async (b) => { asked.push(b.text); return { chips: [EMAIL] }; }, show: (c, k) => drawn.push([k, c.length]) });
  s.sent("email er");
  s.typed("email er", 8); await w.pass(PAUSE * 2);
  assert.deepEqual(asked, [], "the words he sent, put back by a refused start, are not asked again");
  s.typed("email er today", 14); await w.pass(PAUSE);
  assert.deepEqual(asked, ["email er today"]);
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
  assert.match(sc, /const take = \(c\) => \{\s*const \{ text, toks \} = now\(\), set = ctx\.current\.put, got = pick\(text, toks, c, caretNow\(\)\);/);
  assert.doesNotMatch(sc, /onSend|submit|sendLine|requestSubmit|\/api\/start|assistant\/messages/);
  assert.match(sc, /const got = cut\(e\.key, text, toks, el\.selectionStart, el\.selectionEnd\);/, "Backspace takes a token whole");
  assert.match(sc, /createPortal\(/); assert.doesNotMatch(sc, /CircularProgress|Spinner|Loading/);
  // ...the recording's findings: the caret is read off the box as it stands (a kept one asked for 'email e' as if after the space, and the
  // list blinked off), and the list stands at the start of the words it is for (it slid with every key)
  assert.match(sc, /return el && el\.value === v \? Math\.min\(el\.selectionStart \?\? v\.length, v\.length\) : v\.length;/);
  assert.match(sc, /const anchor = Math\.min\(asked \?\? lay\.text\.length, lay\.text\.length, \.\.\.starts\);/);
  assert.match(sc, /segments\(lay\.text, lay\.toks, anchor\)/);
  const css = src("generalWorkspace.css");
  assert.match(css, /\.tq-suggest \{ position: fixed;/, "the list never moves the box");
  assert.match(css, /\.tq-tok-layer \{ position: absolute; z-index: 0;[^}]*pointer-events: none; color: transparent;/, "a token is drawn behind his own text");
});

// ...AND NOTHING THE SUGGESTIONS DO WRITES HIS WORDS OR REDRAWS HIS BOX: an answer goes to the list's own store, read by the list alone; his
// words are set only by his own pick (take) or his Backspace through a token (cut) - and the layer behind them is drawn a beat behind
test("the suggestion path never writes the textarea: answers land in the list's store, the box re-renders for none of them", () => {
  const sc = src("SuggestChips.jsx"), hook = sc.slice(sc.indexOf("export function useSuggest"), sc.indexOf("const TokenLayer"));
  const show = hook.slice(hook.indexOf("show: (chips, key) =>"), hook.indexOf("// ...where his caret is"));
  assert.match(show, /st\.set\(/); assert.doesNotMatch(show, /put|set\(got|\.value\s*=|setState|setShown/, "an answer only draws the list");
  assert.deepEqual([...hook.matchAll(/(?<![.\w])(set|put)\((got\.text|[^)]*)\)/g)].map((m) => m[0]), ["set(got.text)", "set(got.text)"], "his words change only by his pick or his Backspace");
  assert.doesNotMatch(sc, /\.value\s*=[^=]/, "never a write of the box's value");
  assert.doesNotMatch(hook, /useState\(/, "nothing in the box's own component is redrawn by the list: its state lives in the store");
  assert.match(sc, /useSyncExternalStore\(sg\.st\.sub/, "only the list subscribes");
  assert.match(sc, /useDeferredValue\(held\.current\)/, "the token layer follows his words a beat behind, off the keystroke");
  assert.match(sc, /const TokenLayer = React\.memo\(/);
  assert.doesNotMatch(sc.slice(sc.indexOf("const TokenLayer")), /\}, \[sg\.text\]\)/, "the layer is not measured again per keystroke");
});

test("Enter carries the tokens: New's start and a task's line post them with his words, read at the press", () => {
  const box = src("AgentSummary.jsx");
  assert.match(box, /<SuggestChips sg=\{sg\} words=\{words\} on=\{!!suggest\} \/>/);
  assert.match(box, /words=\{words\} suggest=\{onSend && !busy \? \{ where, taskId, picks \} : null\}/);
  const nw = src("NewSheet.jsx");
  assert.match(nw, /<PromptBox[^\n]*where="new" picks=\{kind === "chat" \? boxPicks : null\}/);
  assert.match(nw, /const things = boxPicks\.list;\s*setSentLine\(about\); setText\(""\);/, "read before the box empties");
  assert.match(nw, /api\.post\("\/api\/start", \{ text: about, [^\n]*\.\.\.\(things\.length \? \{ picked: things \} : \{\}\) \}\)/);
  const gw = src("GeneralWorkspace.jsx");
  assert.match(gw, /const things = given == null \? boxPicks\.list : own\.things \|\| \[\];/, "a line typed in the box carries them, and its Try again");
  assert.match(gw, /sayLine\(task\.TaskId, \{ text: w, [^\n]*\.\.\.\(things\.length \? \{ picked: things \} : \{\}\) \}/);
  assert.match(gw, /words=\{boxWords\} suggest=\{\{ where: "task", taskId: Number\(task\?\.TaskId\) \? task\.TaskId : null, picks: start \? null : boxPicks \}\}/);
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
  const INV = { kind: "object", word: "table", id: "7:dbo.Invoices", label: "table dbo.Invoices", sub: "in Finance SQL", span: [at, at + 3], match: "inv" };
  b = pick(typed, b.toks, INV, typed.length);
  assert.equal(b.text, "check in Finance SQL on t Query Finance SQL table dbo.Invoices ");
  assert.deepEqual(picked(b.toks).map((t) => t.kind), ["action", "object"]);
  assert.deepEqual(skipOf(b.toks).length, picked(b.toks).length, "the page sends its tokens and their places in one order");
});

test("a system's object is headed by its connector's own word; every other kind by its kind", () => {
  assert.equal(kindWord({ kind: "object", word: "project", label: "project Ledger" }), "Project");
  assert.equal(kindWord({ kind: "object", word: "table", label: "table dbo.Invoices" }), "Table");
  assert.equal(kindWord({ kind: "person", label: "Erin Blake" }), "Person");
  // ...his skills and routines are drawn by the same chip, by their kind - a report or dashboard by its own word
  assert.equal(kindWord({ kind: "skill", label: "user management skill" }), "Skill");
  assert.equal(kindWord({ kind: "routine", word: "routine", label: "Weekly payroll check routine" }), "Routine");
  assert.equal(kindWord({ kind: "routine", word: "dashboard", label: "Vendor spend dashboard" }), "Dashboard");
});

test("a row stands only while it still completes what he typed on, like any completion", () => {
  const mail = { kind: "action", id: "email", label: "Email", match: "em", span: [0, 2] };
  const gail = { kind: "person", id: "gail@northwind.example", label: "Gail Moreno", match: "gai", span: [5, 8] };
  const near = { kind: "task", id: 7, label: "Menu tasting" };
  assert.equal(fits(mail, "em"), true);
  assert.equal(fits(mail, "ema"), true);
  assert.equal(fits(mail, "emx"), false);
  assert.equal(fits(mail, "email the team"), false);
  assert.equal(fits(gail, "tell gail m"), true);
  assert.equal(fits(gail, "tell gail x"), false);
  assert.deepEqual(standing([mail, near], "emx", 3), [near]);
  assert.deepEqual(standing([mail], "   ", 3), []);
  // ...the start of any word of its name, never mid-word (the owner, 2026-12-11: chips that "don't make sense")
  const teams = { kind: "action", id: "chat:teams", label: "Message on Microsoft Teams", match: "tea", span: [9, 12] };
  assert.equal(fits(teams, "check on team"), true);
  assert.equal(fits(teams, "check on teax"), false);
  assert.equal(fits({ ...teams, label: "Steam" }, "check on team"), false);
  // ...and a row an earlier word found never stays once he types on: the list asked at 'the' is not the list at 'the fin'
  const bill = { kind: "action", id: "quickbooks:quickbooks_bill", label: "Enter the bill on QuickBooks", match: "the", span: [5, 8] };
  assert.deepEqual(standing([bill], "pull the", 8), [bill]);
  assert.deepEqual(standing([bill], "pull the fin", 12), []);
});
