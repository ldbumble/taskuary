// SUGGESTIONS AS HE TYPES (suggest.js, SuggestChips.jsx, AgentSummary.OneBox): one ask per pause, the latest words win, a chip only
// edits the box, and Enter sends exactly what is in it. Invented people.
import test from "node:test";
import assert from "node:assert/strict";
import fs from "node:fs";
import { MIN_CHARS, PAUSE, onChipKey, pct, placeChips, rebase, suggester, taken } from "../src/suggest.js";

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
  assert.match(chips, /const take = \(c\) => \{ const box = taken\(c\); setShown\(\{ chips: rebase\(chips, c, t, box\), for: box \}\); put\(box\); focus\?\.\(\); \};/);
  assert.doesNotMatch(chips, /onSend|submit|sendLine|requestSubmit/);
});

test("the chips never move the box: fixed over the page beside it, out of the flow and out of any clipping card, no spinner", () => {
  const css = fs.readFileSync(new URL("../src/generalWorkspace.css", import.meta.url), "utf8");
  assert.match(css, /\.tq-suggest \{ position: fixed;/);
  const chips = fs.readFileSync(new URL("../src/SuggestChips.jsx", import.meta.url), "utf8");
  assert.match(chips, /createPortal\(/);
  assert.match(chips, /placeChips\(box\.getBoundingClientRect\(\)/, "toward the larger side of the window, clear of its card (suggest.placeChips)");
  assert.doesNotMatch(chips, /CircularProgress|Spinner|Loading/);
});

// THE RECORDING'S FINDINGS (recordings/intent-box/NOTES.md, the demo world): chips clear of New's card, no blank beat after a take, nothing
// redrawn after a send. Invented people.
test("a take keeps the other chips standing, rebased onto the box it made, until the next answer replaces them", async () => {
  const box = "reply to Erin", chips = [chip("Blake", box), chip("from Company Hub", box), { text: ", today", insert: "reply to Erin, today" }];
  const now = taken(chips[0]);
  assert.deepEqual(rebase(chips, chips[0], box, now).map((c) => c.insert), ["reply to Erin Blake from Company Hub", "reply to Erin Blake, today"]);
  assert.deepEqual(rebase([{ text: "x", insert: "something else x" }], null, box, now), [], "a chip that is not his words plus its own goes");
  // ...and new words draw no empty set before their answer: the view hides chips for other words itself, so nothing blinks
  const w = clockwork(), drawn = [];
  const s = suggester({ ...w, post: async (t) => ({ chips: t === now ? [chip("about the invoice", t)] : [] }), show: (c, t) => drawn.push([t, c.length]) });
  s.typed(now);
  assert.deepEqual(drawn, [], "no blank beat between the take and the answer");
  await w.pass(PAUSE);
  assert.deepEqual(drawn, [[now, 1]], "the answer replaces them in place");
  s.typed(`${now} please`); await w.pass(PAUSE);
  assert.deepEqual(drawn.at(-1), [`${now} please`, 0], "an empty answer takes them away");
  const sc = fs.readFileSync(new URL("../src/SuggestChips.jsx", import.meta.url), "utf8");
  assert.match(sc, /setShown\(\{ chips: rebase\(chips, c, t, box\), for: box \}\)/, "the take draws the rest for the new box at once");
});

test("after a send nothing is drawn or asked for those words, even when the box comes back with them, until he types again", async () => {
  const w = clockwork(), asked = [], drawn = [];
  const s = suggester({ ...w, post: async (t) => { asked.push(t); return { chips: [chip("Blake", t)] }; }, show: (c, t) => drawn.push([t, c.length]) });
  s.typed("reply to Erin"); await w.pass(PAUSE);
  assert.deepEqual(drawn.at(-1), ["reply to Erin", 1]);
  s.sent("reply to Erin");
  assert.deepEqual(drawn.at(-1), ["reply to Erin", 0], "the send takes them off");
  for (const t of ["", "reply to Erin"]) { s.typed(t); await w.pass(PAUSE * 2); }          // the box clears, then a refused start puts the words back
  assert.deepEqual(drawn.at(-1), ["reply to Erin", 0], "the words he sent are never drawn over again");
  assert.deepEqual(asked, ["reply to Erin"]);
  s.typed("reply to Erin today"); await w.pass(PAUSE);
  assert.deepEqual([asked.at(-1), drawn.at(-1)], ["reply to Erin today", ["reply to Erin today", 1]], "his typing brings them back");
  let sent = 0;
  assert.equal(onChipKey({ key: "Enter", preventDefault() {}, nativeEvent: {} }, [], () => {}, () => {}, () => sent++), false);
  assert.equal(sent, 1, "Enter is a send, not a hide");
  const sc = fs.readFileSync(new URL("../src/SuggestChips.jsx", import.meta.url), "utf8");
  assert.match(sc, /onChipKey\(e, chips, take, hide, \(\) => s\.sent\(t\)\)/);
});

test("chips stand clear of the box's card: under its edge when the card is small, under the box itself when the card is the page", () => {
  const box = { top: 162, bottom: 210, left: 395, width: 825 };
  // New: the box sits in a bordered card that ends 21px under it - the chips go under the card's edge, not through it
  assert.deepEqual(placeChips(box, { top: 114, bottom: 231 }, 800), { left: 403, width: 809, top: 237 });
  // ...the card is the whole column (over half the window): under the box
  assert.deepEqual(placeChips(box, { top: 75, bottom: 778 }, 800), { left: 403, width: 809, top: 216 });
  // a chat's box in the lower half: over it, clear of its card's top edge
  const low = { top: 700, bottom: 748, left: 360, width: 880 };
  assert.deepEqual(placeChips(low, { top: 690, bottom: 760 }, 800), { left: 368, width: 864, bottom: 116 });
  assert.deepEqual(placeChips(low, null, 800), { left: 368, width: 864, bottom: 106 });
});
