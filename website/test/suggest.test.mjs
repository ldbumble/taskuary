// SUGGESTIONS AS HE TYPES (suggest.js, SuggestChips.jsx, AgentSummary.OneBox): one ask per pause, the latest words win, a chip only
// edits the box, and Enter sends exactly what is in it. Invented people.
import test from "node:test";
import assert from "node:assert/strict";
import fs from "node:fs";
import { MIN_CHARS, PAUSE, onChipKey, pct, suggester, taken } from "../src/suggest.js";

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
const chip = (text, box) => ({ text, insert: `${box} ${text}` });

test("one ask per pause: typing on cancels the wait, and only the words in the box when he paused are asked", async () => {
  const w = clockwork(), asked = [], drawn = [];
  const s = suggester({ ...w, post: async (t) => { asked.push(t); return { chips: [chip("Blake", t)], ms: 40 }; }, show: (c, t) => drawn.push([t, c.length]) });
  for (const t of ["r", "re", "rep", "repl", "reply to erin"]) { s.typed(t); await w.pass(30); }
  assert.deepEqual(asked, [], "no ask while he types faster than the pause");
  await w.pass(PAUSE);
  assert.deepEqual(asked, ["reply to erin"]);
  assert.deepEqual(drawn.at(-1), ["reply to erin", 1]);
});

test("the latest answer wins: an answer to older words is never drawn, and the call in flight is cancelled", async () => {
  const w = clockwork(), drawn = [], aborted = [], answers = {};
  const s = suggester({ ...w, show: (c, t) => drawn.push([t, c.map((x) => x.text)]),
    post: (t, signal) => { signal?.addEventListener?.("abort", () => aborted.push(t)); return new Promise((r) => { answers[t] = r; }); } });
  s.typed("draft the census"); await w.pass(PAUSE);
  s.typed("draft the census report"); await w.pass(PAUSE);
  assert.deepEqual(aborted, ["draft the census"], "typing on aborts the older call");
  answers["draft the census report"]({ chips: [chip("for Gail Moreno", "draft the census report")] });
  answers["draft the census"]({ chips: [chip("STALE", "draft the census")] });       // the older one comes back last
  await w.pass(0);
  assert.ok(!drawn.some(([, c]) => c.includes("STALE")), "an older answer is never drawn");
  assert.deepEqual(drawn.at(-1), ["draft the census report", ["for Gail Moreno"]]);
});

test("no ask for an empty, short or unchanged box", async () => {
  const w = clockwork(), asked = [];
  const s = suggester({ ...w, post: async (t) => { asked.push(t); return { chips: [chip("x", t)] }; }, show: () => {} });
  for (const t of ["", "  ", "ab".slice(0, MIN_CHARS - 1)]) { s.typed(t); await w.pass(PAUSE * 2); }
  assert.deepEqual(asked, []);
  s.typed("pay the Payworth bill"); await w.pass(PAUSE);
  s.typed("pay the Payworth bill!"); await w.pass(10);                 // a key, then back before the pause
  s.typed("pay the Payworth bill"); await w.pass(PAUSE * 2);
  assert.deepEqual(asked, ["pay the Payworth bill"], "the words already answered are not asked again");
});

test("the server's off or no AI quiets the box: nothing more is asked for a while", async () => {
  const w = clockwork(), asked = [];
  const s = suggester({ ...w, post: async (t) => { asked.push(t); return { chips: [], why: "off" }; }, show: () => {} });
  s.typed("reply to Erin"); await w.pass(PAUSE);
  s.typed("reply to Erin Blake"); await w.pass(PAUSE);
  assert.deepEqual(asked, ["reply to Erin"]);
});

test("Tab takes the first chip, Esc hides, Enter is never held - and nothing is sent by a key", () => {
  const chips = [chip("Blake", "reply to Erin"), chip("about the invoice", "reply to Erin")], took = [], hid = [];
  const key = (k, extra = {}) => { let stopped = false; const e = { key: k, preventDefault() { stopped = true; }, stopPropagation() {}, nativeEvent: {}, ...extra };
    return [onChipKey(e, chips, (c) => took.push(taken(c)), () => hid.push(1)), stopped]; };
  assert.deepEqual(key("Tab"), [true, true]);
  assert.deepEqual(took, ["reply to Erin Blake"]);
  assert.deepEqual(key("Escape"), [true, true]); assert.equal(hid.length, 1);
  assert.deepEqual(key("Enter"), [false, false], "Enter is the box's own: it sends the box, never held");
  assert.equal(hid.length, 2, "...and the chips go with the send, so nothing stands over what answers it");
  assert.deepEqual(key("Tab", { shiftKey: true }), [false, false]);
  assert.deepEqual(onChipKey({ key: "Tab", preventDefault() { throw new Error("no chips, no hold on Tab"); }, nativeEvent: {} }, [], () => {}, () => {}), false);
  let gone = 0;   // ...Enter before the chips came: they never come for words already sent
  assert.equal(onChipKey({ key: "Enter", preventDefault() { throw new Error("Enter is never held"); }, nativeEvent: {} }, [], () => {}, () => gone++), false);
  assert.equal(gone, 1);
});

test("a chip's insert is the whole box: his words, then the chip's", () => {
  assert.equal(taken({ text: "Blake", insert: "reply to Erin Blake" }), "reply to Erin Blake");
  assert.equal(taken(null), "");
  assert.equal(pct([300, 100, 200, 400], 50), 300); assert.equal(pct([], 95), 0);
});

test("every box has them: OneBox draws the chips, takes the keys first, and only edits the words", () => {
  const box = fs.readFileSync(new URL("../src/AgentSummary.jsx", import.meta.url), "utf8");
  assert.match(box, /useSuggest\(suggest/);
  assert.match(box, /<SuggestChips chips=\{sg\.chips\} take=\{sg\.take\}/);
  assert.match(box, /onKeyDownCapture=\{\(e\) => \{ if \(!sg\.onKeyDownCapture\(e\)\)/);
  assert.match(box, /onBlurCapture=\{\(e\) => \{ if \(!e\.currentTarget\.contains\(e\.relatedTarget\)\) sg\.hide\(\)/, "leaving the box hides them");
  assert.match(box, /suggest=\{onSend && !busy \? \{ text, put: setText, where, taskId \} : null\}/);
  const gw = fs.readFileSync(new URL("../src/GeneralWorkspace.jsx", import.meta.url), "utf8");
  assert.match(gw, /suggest=\{\{ text: boxText, put: \(w\) => runtime\.thread\.composer\.setText\(w\)/, "the task chat's box");
  const nw = fs.readFileSync(new URL("../src/NewSheet.jsx", import.meta.url), "utf8");
  assert.match(nw, /<PromptBox[^\n]*where="new"/, "New's box");
  // ...a chip's road is the box's words alone: the only call it makes is /api/suggest, and taking one calls `put`, never a send
  const chips = fs.readFileSync(new URL("../src/SuggestChips.jsx", import.meta.url), "utf8");
  assert.deepEqual([...chips.matchAll(/api\.(\w+)\("([^"]+)"/g)].map((m) => `${m[1]} ${m[2]}`), ["post /api/suggest"]);
  assert.match(chips, /const take = \(c\) => \{ put\(taken\(c\)\); focus\?\.\(\); \}, hide = /);
  assert.doesNotMatch(chips, /onSend|submit|sendLine|requestSubmit/);
});

test("the chips never move the box: fixed over the page beside it, out of the flow and out of any clipping card, no spinner", () => {
  const css = fs.readFileSync(new URL("../src/generalWorkspace.css", import.meta.url), "utf8");
  assert.match(css, /\.tq-suggest \{ position: fixed;/);
  const chips = fs.readFileSync(new URL("../src/SuggestChips.jsx", import.meta.url), "utf8");
  assert.match(chips, /createPortal\(/);
  assert.match(chips, /const below = r\.top \+ r\.height \/ 2 < window\.innerHeight \/ 2;/, "toward the larger side of the window");
  assert.doesNotMatch(chips, /CircularProgress|Spinner|Loading/);
});
