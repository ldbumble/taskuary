// HOW THE AGENT'S WORDS ARRIVE (wordFlow.js, Words.jsx) - the owner, 2026-12-24: an even flow, no raw marks, grey to full in place. Invented people
import test from "node:test";
import assert from "node:assert/strict";
import { mkdtempSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";
import { pathToFileURL } from "node:url";
import { CATCH_UP, FADE, LEAST, REST, flowTo, greys, paceOf, settled } from "../src/wordFlow.js";

const ANSWER = "Erin asked for **three things** by *Tuesday*:\n\n1. The `ledger` totals\n2. A [short note](https://vendor.example/note) for Paula\n\n| Vendor | Cost |\n| --- | --- |\n| Payworth | $1,204 |\n\n```py\ntotal = a ** b\n```\n\nDone.";

test("half-written marks never show: what is open is closed, what is bare waits", () => {
  for (const [half, reads] of [["This is **bo", "This is **bo**"], ["x **", "x "], ["A `co", "A `co`"], ["see [the report](http://a", "see "], ["see [the report](http://a.b) now", "see [the report](http://a.b) now"],
    ["Hi\n\n| a | b |\n| --", "Hi\n"], ["Hi\n\n| a | b |\n| --- | --- |\n| 1 | 2", "Hi\n\n| a | b |\n| --- | --- |"], ["text\n-", "text"], ["```", ""], ["```py\nx = a ** b", "```py\nx = a ** b"],
    ["**two\nlines", "**two\nlines**"], ["5 * 3 = 15", "5 * 3 = 15"], ["snake_case_name", "snake_case_name"], ["5*3 is", "5*3 is"], ["the *.csv files", "the *.csv files"],
    ["1. Run it:\n\n    ```sh\n    ls *", "1. Run it:\n\n    ```sh\n    ls *"], ["> ```\n> a ** b", "> ```\n> a ** b"], ["see [the rep", "see "], [`[0, 1) ${"holds ".repeat(20)}`, `[0, 1) ${"holds ".repeat(20)}`]]) assert.equal(settled(half), reads, JSON.stringify(half));
  assert.equal(settled("The list [first one is", 22), "The list [first one is", "what he has read is never taken back");
  assert.equal(settled(ANSWER), ANSWER, "written whole, it reads as itself");
  // ...at every length of a real answer: outside its code, never a mark the reader would see as one
  for (let n = 1; n < ANSWER.length; n += 1) { const s = settled(ANSWER.slice(0, n)).replace(/```[\s\S]*?(```|$)/g, "");
    assert.equal((s.match(/\*\*/g) || []).length % 2, 0, `${n}: ${s}`); assert.doesNotMatch(s, /\[[^\]]*$|\]\([^)]*$/, `${n}: a link half written`);
    assert.ok(!/^\|/m.test(s) || /^\|[ -]+\|[ -]+\|$/m.test(s), `${n}: a table before its columns are known`); }
});

test("a push is drawn over the time to the next, a word at a time, however much came", () => {
  const long = "word ".repeat(4000), at = [0, 0.25, 0.5, 0.75, 1].map((x) => flowTo(long, 0, x * CATCH_UP));
  assert.deepEqual(at.map((n) => Math.round((n / long.length) * 100)), [0, 25, 50, 75, 100]);
  for (let ms = 0; ms <= CATCH_UP; ms += 7) assert.match(`${"one two three four".slice(0, flowTo("one two three four", 0, ms))}|`, /^$|(^| )\||^\|/);
  assert.equal(flowTo("one two thr", 4, 9999), 8, "a word still being written waits");
  assert.equal(flowTo("今日は良い天気です", 0, 9999), 9, "a script without spaces is not held back");
});

test("one slow draw never makes a clump; an answer slow at every draw is drawn whole, never behind", () => {
  assert.deepEqual(paceOf([0, 0]), { gap: LEAST, whole: false });
  assert.deepEqual(paceOf([0, 90]), { gap: LEAST, whole: false }, "a chat's first draw is slow on any machine");
  assert.deepEqual(paceOf([90, 3]), { gap: LEAST, whole: false }); assert.equal(paceOf([10, 12]).gap, 60);
  assert.equal(paceOf([40, 50]).whole, true);
});

test("new words go grey to full and are never greyed again", () => {
  const marks = [[10, -Infinity], [20, 0], [30, FADE / 2]];
  assert.deepEqual(greys(marks, FADE / 2), [[10, 20, 2], [20, 30, 0]]);
  assert.deepEqual(greys(marks, 5 * FADE), []);
});

let P_;
const page = () => (P_ ||= (async () => {
  const { JSDOM, VirtualConsole } = await import("jsdom"), { build } = await import("esbuild");
  const { window } = new JSDOM("<!doctype html><body></body>", { pretendToBeVisual: true, url: "http://localhost/", virtualConsole: new VirtualConsole() });
  for (const k of ["window", "document", "HTMLElement", "Element", "Node", "Event", "NodeFilter", "getComputedStyle", "requestAnimationFrame", "cancelAnimationFrame", "localStorage", "location", "navigator", "MutationObserver", "SVGElement"])
    if (k in window) Object.defineProperty(globalThis, k, { configurable: true, writable: true, value: typeof window[k] === "function" && /^[a-z]/.test(k) ? window[k].bind(window) : window[k] });
  Object.defineProperty(window.document, "hidden", { configurable: true, get: () => !!globalThis.HIDDEN });
  window.matchMedia = () => ({ matches: !!globalThis.STILL, addEventListener() {}, removeEventListener() {} });
  globalThis.WebSocket = class { addEventListener() {} send() {} close() {} };
  const out = await build({ stdin: { resolveDir: new URL("..", import.meta.url).pathname.replace(/^\/([A-Za-z]:)/, "$1"), loader: "jsx", contents: `
    import React from "react"; import { flushSync } from "react-dom"; import { createRoot } from "react-dom/client"; import { Words } from "./src/Words.jsx";
    export const mount = () => { const box = document.createElement("div"); document.body.append(box); const root = createRoot(box);
      return { box, draw: (p) => flushSync(() => root.render(<Words {...p} />)), end: () => root.unmount() }; };` },
    bundle: true, write: false, format: "esm", jsx: "automatic", platform: "browser", logLevel: "silent", loader: { ".css": "empty", ".svg": "dataurl", ".png": "dataurl", ".woff2": "empty" }, define: { "process.env.NODE_ENV": '"production"', "import.meta.env": "{}" } });
  const at = join(mkdtempSync(join(tmpdir(), "tq-words-")), "w.mjs"); writeFileSync(at, out.outputFiles[0].text);
  return import(pathToFileURL(at).href);
})());
const beat = (ms) => new Promise((r) => setTimeout(r, ms));

test("on the page: words flow in, what stands is not drawn anew, and the turn's end shows all of it", async () => {
  const { mount } = await page(), m = mount(), words = () => m.box.textContent, stood = new Set();
  const first = "Paula asked for the totals by Tuesday, so I read the ledger first.\n\n";
  m.draw({ text: first, live: true, id: "s1", stood }); assert.equal(words(), "", "nothing before its first frame");
  const seen = new Set(); for (let i = 0; i < 40; i += 1) { await beat(12); seen.add(words().length); }
  assert.ok(seen.size >= 4, `an even flow, not one clump: ${[...seen]}`); assert.equal(words(), first.trim());
  const p = m.box.querySelector("p");
  m.draw({ text: `${first}The **grand tot`, live: true, id: "s1", stood }); await beat(CATCH_UP + 150);
  assert.ok(!words().includes("*")); assert.equal(m.box.querySelector("p"), p, "the paragraph he read is the same element");
  await beat(REST + 100); assert.ok(words().includes("**grand tot"), "at rest it is no longer half written: the words as they are");
  m.draw({ text: `${first}The **grand total** is $1,204.`, live: false, id: "s1", stood }); assert.ok(words().endsWith("The grand total is $1,204."), "over: whole at once");
  assert.equal(m.box.querySelector("p"), p); m.end();
});

test("opened mid-turn, with motion turned down, or behind another tab: the words stand at once", async () => {
  const { mount } = await page(), text = "Gail Moreno approved it. ";
  const a = mount(); a.draw({ text, live: true, id: "s1", stood: new Set(["s1"]) }); assert.equal(a.box.textContent.trim(), text.trim()); a.end();
  for (const k of ["STILL", "HIDDEN"]) { globalThis[k] = true; const b = mount(); b.draw({ text, live: true, id: "s1", stood: new Set() }); await beat(30); assert.equal(b.box.textContent.trim(), text.trim(), k); b.end(); globalThis[k] = false; }
});

test("a word that stands stays: nothing drawn is taken back at a pause, and what he has read is never greyed or typed again", async () => {
  const { mount } = await page(), painted = [];
  // ...what is painted grey, by its own words: jsdom has no highlights of its own
  globalThis.window.Highlight = class { add(r) { painted.push(r.toString()); } delete() {} }; globalThis.CSS = { highlights: new Map() }; globalThis.window.Range = globalThis.window.document.createRange().constructor;
  const m = mount(), words = () => m.box.textContent, stood = new Set(), run = async (ms) => { let last = words().length; for (let t = 0; t < ms; t += 12) { await beat(12); const n = words().length; assert.ok(n >= last, `${last} -> ${n}: ${words()}`); last = n; } };
  m.draw({ text: "I checked the totals match.", live: true, id: "s1", stood }); await run(900); assert.equal(words(), "I checked the totals match.", "its last word too");
  painted.length = 0; m.draw({ text: "I checked the totals match. Next, the ledger.", live: true, id: "s1", stood }); await run(900);
  assert.ok(painted.length); assert.ok(!painted.some((w) => /match/.test(w)), painted.join("|"));
  globalThis.HIDDEN = true; m.draw({ text: "I checked the totals match. Next, the ledger. Gail has it now.", live: true, id: "s1", stood }); await beat(30); globalThis.HIDDEN = false;
  painted.length = 0; m.draw({ text: "I checked the totals match. Next, the ledger. Gail has it now. And Paula too.", live: true, id: "s1", stood }); await run(700);
  assert.ok(painted.some((w) => /Paula/.test(w))); assert.ok(!painted.some((w) => /Gail/.test(w)), "written behind another tab, read since");
  // ...the level of detail changed as it writes: the same words in another place in the page
  const n = mount(); n.draw({ text: "I checked the totals match.", live: true, id: "s1", stood }); assert.equal(n.box.textContent, "I checked the totals match."); n.end(); m.end();
});
