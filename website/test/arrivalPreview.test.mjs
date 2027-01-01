import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import test from "node:test";

// THE ARRIVAL CARD LEADS WITH THE SENDER'S NEW WORDS (the owner, 2026-11-09: "preview of the email is the bottom of the email?? ... you can't see
// anything about the email"): the server sends `words` with the stamped banner, the quoted chain and the signature gone (general.mail_row,
// tests/test_mail_preview_new_words.py), and the card draws a mail's subject in bold over them.
const ws = readFileSync(new URL("../src/GeneralWorkspace.jsx", import.meta.url), "utf8");

const body = /export const subjectOf = (\(x, prev\) => \{[\s\S]*?\n  return [^\n]*; \});/.exec(ws)[1];
const subjectOf = new Function(`return ${body}`)();


test("the subject is said once a run, never over a chat line, the owner's own, or words that are only it", () => {
  const m = { subject: "Invoice for October", words: "Attached is the October invoice." };
  assert.equal(subjectOf(m, null), "Invoice for October");
  assert.equal(subjectOf({ ...m, subject: "RE: Invoice for October" }, m), "");
  assert.equal(subjectOf({ ...m, subject: "" }, null), "");
  assert.equal(subjectOf({ ...m, own: true }, null), "");
  assert.equal(subjectOf({ subject: "Fwd: Lunch?", words: "Lunch?" }, null), "");
});

// THE LINE A MESSAGE QUOTES IS READ IN FULL THE SAME WAY (the real-data audit, 2026-12-08: a quoted email stood clamped at two lines in the chat,
// nothing to press for the rest): cut, it carries the one toggle its words do, and the toggle opens it where it stands. Drawn through the real
// component in a page whose boxes say the quote runs past its clamp. Invented people.
test("a quoted line cut at its clamp has Show all, and Show all opens it", async (t) => {
  const { JSDOM, VirtualConsole } = await import("jsdom");
  const { window } = new JSDOM("<!doctype html><html><body></body></html>", { pretendToBeVisual: true, url: "http://localhost/", virtualConsole: new VirtualConsole() });
  for (const k of ["window", "document", "navigator", "HTMLElement", "Element", "Node", "MutationObserver", "getComputedStyle", "requestAnimationFrame", "cancelAnimationFrame", "localStorage", "matchMedia"]) {
    try { globalThis[k] = k in window && typeof window[k] === "function" && /^[a-z]/.test(k) ? window[k].bind(window) : window[k]; } catch { /* a getter keeps */ }
  }
  globalThis.matchMedia ||= () => ({ matches: false, addEventListener() {}, removeEventListener() {} });
  globalThis.IS_REACT_ACT_ENVIRONMENT = false;
  // ...a box measures what it holds as cut: 87 px of words under a 35 px clamp
  Object.defineProperty(window.HTMLElement.prototype, "scrollHeight", { configurable: true, get() { return 87; } });
  Object.defineProperty(window.HTMLElement.prototype, "clientHeight", { configurable: true, get() { return 35; } });
  const AXIOS = { name: "axios", setup(b) { b.onResolve({ filter: /^axios$/ }, () => ({ path: "axios", namespace: "stub" }));
    b.onLoad({ filter: /.*/, namespace: "stub" }, () => ({ loader: "js", contents: "const a = { get: async () => ({ data: {} }), post: async () => ({ data: {} }), interceptors: { request: { use() {} }, response: { use() {} } }, defaults: { headers: { common: {} } }, create: () => a }; export default a;" })); } };
  const hold = setInterval(() => {}, 1000);
  let k;
  try {
    const { build } = await import("esbuild");
    const out = await build({ stdin: { resolveDir: new URL("..", import.meta.url).pathname.replace(/^\/([A-Za-z]:)/, "$1"), loader: "jsx", contents: `
      import React from "react"; import { flushSync } from "react-dom"; import { createRoot } from "react-dom/client";
      import { ArrivedWords, Arrived, OwnWords } from "./src/GeneralWorkspace.jsx";
      export const preview = el => {
        const root = createRoot(el);
        return mail => flushSync(() => root.render(<Arrived mail={mail} />));
      };
      export const own = (el, text) => flushSync(() => createRoot(el).render(<OwnWords text={text} />));
      export const draw = (el, props) => { const r = createRoot(el); flushSync(() => r.render(<ArrivedWords {...props} />)); return r; };` },
      bundle: true, write: false, format: "esm", jsx: "automatic", platform: "browser", logLevel: "silent", plugins: [AXIOS, {
        name: "preview", setup(b) { b.onLoad({ filter: /GeneralWorkspace\.jsx$/ }, () => ({ contents: ws + "\nexport { Arrived };", loader: "jsx" })); }
      }], define: { "process.env.NODE_ENV": '"production"' },
      loader: { ".css": "empty", ".png": "empty", ".svg": "empty", ".jpg": "empty", ".woff2": "empty", ".json": "json" } });
    const { writeFileSync } = await import("node:fs"), { join } = await import("node:path"), { pathToFileURL } = await import("node:url");
    const f = join((await import("../browser/tempdirs.mjs")).ownTemp("tq-arrived-"), "page.mjs"); writeFileSync(f, out.outputFiles[0].text);
    k = await import(pathToFileURL(f).href);
  } finally { clearInterval(hold); }
  // ...his own line: short, it is his words alone; a page of a swarm's goal is cut as any long message is (2027-01-01)
  const [short, long] = ["Check timer", "Check timer\n\nWhat success looks like:\n" + "It signals when time expires. ".repeat(60)].map((t) => { const d = document.createElement("div"); document.body.append(d); k.own(d, t); return d; });
  assert.equal(short.innerHTML, "Check timer");
  assert.match(long.querySelector(".tq-aui-arrived-words").textContent, /What success looks like:/);
  const el = document.createElement("div"); document.body.append(el);
  k.draw(el, { className: "tq-aui-arrived-reply", "data-tq-arrived-reply": "", head: "Erin Blake · Nov 3", words: "Can you send the October numbers? ".repeat(12) });
  await new Promise((ok) => setTimeout(ok, 20));
  const quote = el.querySelector("[data-tq-arrived-reply]"), more = el.querySelector("[data-tq-arrived-expand]");
  assert.ok(quote, "the quote is drawn"); assert.match(quote.textContent, /^Erin Blake · Nov 3 Can you send/);
  assert.ok(more, "a quote cut at its clamp has its way to the rest"); assert.equal(more.textContent, "Show all");
  more.click(); await new Promise((ok) => setTimeout(ok, 20));
  assert.match(el.querySelector("[data-tq-arrived-reply]").className, /tq-aui-arrived-open/, "Show all opens it where it stands");
  assert.equal(el.querySelector("[data-tq-arrived-expand]").textContent, "Show less");

  const panel = document.createElement("div"), preview = k.preview(panel);
  const arrivals = ["one", "two"].map(id => ({ id, who: "Sender", words: id.repeat(100) }));
  preview(arrivals);
  panel.querySelector("[data-tq-arrived-expand]").click();
  await new Promise(resolve => setImmediate(resolve));
  assert.ok(panel.querySelector(".tq-aui-arrived-open"));
  preview(arrivals.slice(1));
  assert.equal(panel.querySelector(".tq-aui-arrived-words").textContent, arrivals[1].words);
  assert.equal(panel.querySelector("[data-tq-arrived-expand]").getAttribute("aria-expanded"), "false",
    "a remaining arrival does not inherit the removed one's Show all");

  // A pending preview rerenders after midnight. Only the quote heading grows, inside the same two lines.
  const noon = new Date(2026, 5, 10, 12).getTime();
  const pending = [{ id: "quote", reply: { at: new Date(noon).toISOString(), text: "Same quote" } }];
  t.mock.timers.enable({ apis: ["Date"], now: noon });
  try {
    Object.defineProperty(window.HTMLElement.prototype, "scrollHeight", { configurable: true,
      get() { return this.textContent.includes("Yesterday") ? 70 : 35; } });
    preview(pending);
    const line = panel.querySelector("[data-tq-arrived-reply]");
    assert.equal(panel.querySelector("[data-tq-arrived-expand]"), null);
    t.mock.timers.setTime(noon + 86400000);
    preview(pending);
    assert.match(line.textContent, /Yesterday/);
    assert.equal(panel.querySelector("[data-tq-arrived-expand]")?.textContent, "Show all");
  } finally {
    t.mock.timers.reset();
    Object.defineProperty(window.HTMLElement.prototype, "scrollHeight", { configurable: true, get() { return 87; } });
  }

  // A skipped body gets its first measurement later. Exercise the observer path as well as the fallback above.
  const watched = new Map();
  globalThis.ResizeObserver = class {
    constructor(report) { this.report = report; }
    observe(target) { watched.set(target, this.report); }
    unobserve(target) { watched.delete(target); }
  };
  const body = document.createElement("div"), words = "Synthetic arrival. ".repeat(20);
  document.body.append(body);
  const toggle = () => body.querySelector("[data-tq-arrived-expand]");
  try {
    for (let mount = 0; mount < 2; mount++) {
      const root = k.draw(body, { words });
      const span = body.querySelector(".tq-aui-arrived-words");
      assert.equal(toggle(), null, "before observer delivery the clamp has no control");
      for (let round = 0; round < 2; round++) {
        watched.get(span)([{ target: span }]);
        assert.equal(toggle().getAttribute("aria-expanded"), "false");
        toggle().click();
        await new Promise(resolve => setImmediate(resolve));
        assert.equal(toggle().getAttribute("aria-expanded"), "true");
        assert.ok(span.classList.contains("tq-aui-arrived-open"));
        assert.equal(span.textContent, words);
        toggle().click();
        await new Promise(resolve => setImmediate(resolve));
        assert.ok(!span.classList.contains("tq-aui-arrived-open"));
      }
      root.unmount();
      assert.ok(!watched.has(span));
    }
  } finally {
    delete globalThis.ResizeObserver;
    window.close();
  }
});
