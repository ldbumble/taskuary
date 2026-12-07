// LOCKED (tests/contract/LOCK, the owner, 2026-12-07: "fix the prompt typing regardless. Typing should never ever be slow"): A KEY HE TYPES REDRAWS
// HIS WORDS AND NOTHING AROUND THEM. Measured on the demo world before the fix: a key in a task's box re-rendered 278 components - the whole chat,
// its cards and charts - because the box's words were state in the chat that held it; New's box redrew the whole sheet. His words are a store
// the box reads (SuggestChips.useWords); its holder reads them at the press. For every prompt box - PromptBox (New, an item's Agent tab,
// Continue, the agent box) and OneBox over a store of its own (a task's chat, the composer's words) - typing commits only the words and the list
// beside them: never the holder, never the chat beside it, never the box's frame (paperclip, mic, Send), and no listener is put on or taken off.
// The real components, drawn in a page; what React rendered is read from its own commits.
import test from "node:test";
import assert from "node:assert/strict";
import { mkdtempSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";
import { pathToFileURL } from "node:url";

const AXIOS = { name: "axios", setup(b) { b.onResolve({ filter: /^axios$/ }, () => ({ path: "axios", namespace: "stub" }));
  b.onLoad({ filter: /.*/, namespace: "stub" }, () => ({ loader: "js", contents: `const read = async () => ({ data: {} });
    const a = { get: read, post: read, put: read, delete: read, interceptors: { request: { use() {} }, response: { use() {} } }, defaults: { headers: { common: {} } }, create: () => a };
    export default a;` })); } };
// ...what each commit rendered, by component name (React's own hook for its tools: a fiber that did work in this commit)
const COMMITS = [];
const named = (f) => { const t = f.type; return typeof t === "function" ? t.displayName || t.name : t?.render?.name || t?.type?.name || ""; };
const walk = (f, out) => { for (let c = f; c; c = c.sibling) { const prev = c.alternate;
  if ([0, 1, 11, 14, 15].includes(c.tag) && (!prev || (c.flags & 1) === 1)) out.push(named(c));
  if (c.child && (!prev || c.child !== prev.child)) walk(c.child, out); } };
let P_;
const page = () => (P_ ||= (async () => {
  const { JSDOM, VirtualConsole } = await import("jsdom");
  const { window } = new JSDOM("<!doctype html><html><body></body></html>", { pretendToBeVisual: true, url: "http://localhost/", virtualConsole: new VirtualConsole() });
  for (const k of ["window", "document", "navigator", "HTMLElement", "HTMLTextAreaElement", "Element", "Node", "EventTarget", "Event", "KeyboardEvent", "SVGElement",
    "MutationObserver", "getComputedStyle", "requestAnimationFrame", "cancelAnimationFrame", "DOMParser", "Blob", "localStorage", "sessionStorage", "matchMedia"]) {
    try { globalThis[k] = k in window && typeof window[k] === "function" && /^[a-z]/.test(k) ? window[k].bind(window) : window[k]; } catch { /* a getter keeps */ }
  }
  globalThis.matchMedia ||= () => ({ matches: false, addEventListener() {}, removeEventListener() {} });
  globalThis.ResizeObserver = window.ResizeObserver = class { observe() {} unobserve() {} disconnect() {} };
  globalThis.IS_REACT_ACT_ENVIRONMENT = false;
  globalThis.__REACT_DEVTOOLS_GLOBAL_HOOK__ = { supportsFiber: true, isDisabled: false, renderers: new Map(), inject() { return 1; }, checkDCE() {},
    onScheduleFiberRoot() {}, onCommitFiberUnmount() {}, onPostCommitFiberRoot() {},
    onCommitFiberRoot(_, root) { const out = [], cur = root.current; if (cur.child && cur.child !== cur.alternate?.child) walk(cur.child, out); COMMITS.push(out); } };
  const hold = setInterval(() => {}, 1000);
  try {
    const { build } = await import("esbuild");
    const out = await build({ stdin: { resolveDir: new URL("..", import.meta.url).pathname.replace(/^\/([A-Za-z]:)/, "$1"), loader: "jsx", contents: `
      import React from "react"; import { flushSync } from "react-dom"; import { createRoot } from "react-dom/client";
      import { OneBox, PromptBox } from "./src/AgentSummary.jsx"; import { store, usePicks, useWords, useWordsOf } from "./src/SuggestChips.jsx";
      import { usePromptImages } from "./src/promptImages.jsx";
      export const n = { Holder: 0, Chat: 0 };
      function Chat() { n.Chat++; return <p>Erin Blake asked about the rota.</p>; }
      // ...a box whose words are its holder's to read at the press: New, an item's Agent tab, Continue
      function Holder() { n.Holder++; const words = useWords(""), pics = usePromptImages(), picks = usePicks();
        return <div><Chat /><PromptBox words={words} pics={pics} onSend={() => words.get()} where="task" taskId={7} picks={picks} /></div>; }
      // ...a box over a store of its own (a task's chat: the composer holds the words, its input reads them itself)
      const composer = store("");
      function Input() { return <textarea className="tq-aui-input" value={useWordsOf(composer)} onChange={(e) => composer.set(e.target.value)} />; }
      function Workspace() { n.Holder++; const picks = usePicks();
        return <div><Chat /><OneBox onFiles={() => {}} input={<Input />} words={composer} suggest={{ where: "task", taskId: 7, picks }} send={<button type="button">Send</button>} /></div>; }
      export const draw = (which) => { const el = document.createElement("div"); document.body.append(el); const r = createRoot(el);
        flushSync(() => r.render(which === "store" ? <Workspace /> : <Holder />)); return { el, done: () => { r.unmount(); el.remove(); } }; };
      export const key = (el, ch) => { const v = el.value + ch;
        el.dispatchEvent(new KeyboardEvent("keydown", { key: ch, bubbles: true }));
        flushSync(() => { Object.getOwnPropertyDescriptor(HTMLTextAreaElement.prototype, "value").set.call(el, v); el.setSelectionRange(v.length, v.length);
          el.dispatchEvent(new Event("input", { bubbles: true })); });
        el.dispatchEvent(new KeyboardEvent("keyup", { key: ch, bubbles: true })); };` },
      bundle: true, write: false, format: "esm", jsx: "automatic", platform: "browser", logLevel: "silent", plugins: [AXIOS], define: { "process.env.NODE_ENV": '"production"' },
      loader: { ".css": "empty", ".png": "empty", ".svg": "empty", ".jpg": "empty", ".woff2": "empty", ".json": "json" } });
    const f = join(mkdtempSync(join(tmpdir(), "tq-typing-")), "page.mjs"); writeFileSync(f, out.outputFiles[0].text);
    return import(pathToFileURL(f).href);
  } finally { clearInterval(hold); }
})());

// ...what a key may redraw: his words (Words / the box's own input, and what draws them), the list beside them (SuggestChips), and Send once it
// lights or goes dark (Lit). Never these:
const NEVER = ["Holder", "Workspace", "Chat", "PromptBox", "OneBox", "AttachRow", "MicButton", "Tooltip", "IconButton", "TokenLayer"];
const LINE = "email erin about the rota";

for (const [which, what] of [["state", "a box its holder reads at the press (New, an item's Agent tab, Continue)"], ["store", "a box over its own store (a task's chat)"]]) {
  test(`a key in ${what} redraws his words alone - not the box around them, its holder or the chat beside it - and puts on no listener`, async () => {
    const P = await page(), { el, done } = P.draw(which), box = el.querySelector("textarea");
    const before = { ...P.n }, adds = [];
    const add = EventTarget.prototype.addEventListener, remove = EventTarget.prototype.removeEventListener;
    EventTarget.prototype.addEventListener = function (t, ...a) { adds.push(`+${t}`); return add.call(this, t, ...a); };
    EventTarget.prototype.removeEventListener = function (t, ...a) { adds.push(`-${t}`); return remove.call(this, t, ...a); };
    COMMITS.length = 0;
    try { for (const ch of LINE) P.key(box, ch); } finally { EventTarget.prototype.addEventListener = add; EventTarget.prototype.removeEventListener = remove; }
    assert.equal(box.value, LINE, "every key is in the box");
    assert.deepEqual({ ...P.n }, before, "the holder and the chat beside the box never render for a key");
    const drawn = new Set(COMMITS.flat());
    assert.ok(drawn.has("SuggestChips"), "the list beside his words follows them (read from React's commits)");
    assert.deepEqual(NEVER.filter((n) => drawn.has(n)), [], `a key rendered only his words and the list - it rendered ${[...drawn].join(", ")}`);
    assert.ok(COMMITS.length <= LINE.length + 2, `one commit a key (${COMMITS.length} for ${LINE.length} keys)`);
    assert.deepEqual(adds, [], "no listener is put on or taken off as he types");
    done();
  });
}
