// THE WORKING ROW IS THE NEXT STEP LINE (the owner, 2026-12-09: "i told you to fix this 10 times ... extra space"): on his live chat, his line,
// "Agent · working 44s", its sentence, two step lines, then an empty band of about one line, then the dots. The row stands under the newest
// thing the turn drew exactly where its next step line would - the step gap under it - in every state and at every level, and nothing between
// them keeps room: no foot margin, no padding, no strip under the scroller, no held height. The real components drawn in a page with every
// stylesheet of the app, the room between the two added up from the cascade. Invented people.
import test from "node:test";
import assert from "node:assert/strict";
import { mkdtempSync, readFileSync, readdirSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";
import { pathToFileURL } from "node:url";

const SRC = new URL("../src/", import.meta.url);
const AXIOS = { name: "axios", setup(b) { b.onResolve({ filter: /^axios$/ }, () => ({ path: "axios", namespace: "stub" }));
  b.onLoad({ filter: /.*/, namespace: "stub" }, () => ({ loader: "js", contents: `const read = async () => ({ data: {} });
    const a = { get: read, post: read, put: read, delete: read, interceptors: { request: { use() {} }, response: { use() {} } }, defaults: { headers: { common: {} } }, create: () => a };
    export default a;` })); } };
let P_;
const page = () => (P_ ||= (async () => {
  const { JSDOM, VirtualConsole } = await import("jsdom");
  const { window } = new JSDOM("<!doctype html><html><head></head><body></body></html>", { pretendToBeVisual: true, url: "http://localhost/", virtualConsole: new VirtualConsole() });
  for (const k of ["window", "document", "navigator", "HTMLElement", "Element", "Node", "SVGElement", "MutationObserver", "getComputedStyle", "requestAnimationFrame",
    "cancelAnimationFrame", "DOMParser", "HTMLCanvasElement", "Image", "Blob", "localStorage", "sessionStorage", "matchMedia", "ResizeObserver"]) {
    try { globalThis[k] = k in window && typeof window[k] === "function" && /^[a-z]/.test(k) ? window[k].bind(window) : window[k]; } catch { /* a getter keeps */ }
  }
  globalThis.matchMedia ||= () => ({ matches: false, addEventListener() {}, removeEventListener() {} });
  globalThis.ResizeObserver ||= class { observe() {} unobserve() {} disconnect() {} };
  globalThis.IS_REACT_ACT_ENVIRONMENT = false;
  // ...every stylesheet of the app, as the page has them
  for (const f of readdirSync(SRC, { recursive: true }).filter((x) => String(x).endsWith(".css"))) {
    const s = window.document.createElement("style"); s.textContent = readFileSync(new URL(String(f).replace(/\\/g, "/"), SRC), "utf-8"); window.document.head.append(s);
  }
  const hold = setInterval(() => {}, 1000);
  try {
    const { build } = await import("esbuild");
    const out = await build({ stdin: { resolveDir: new URL("..", import.meta.url).pathname.replace(/^\/([A-Za-z]:)/, "$1"), loader: "jsx", contents: `
      import React from "react"; import { flushSync } from "react-dom"; import { createRoot } from "react-dom/client";
      import { Conversation, DotsSlot, WorkCtx, LevelCtx, ChatCtx } from "./src/GeneralWorkspace.jsx"; import { useDotsHost } from "./src/Transient.jsx";
      // ...laid out as the task chat lays it out (GeneralWorkspace): the transcript in the scroller, the host of the working row ending it
      const Chat = ({ items, level }) => { const [slot, host] = useDotsHost(true);
        return <div className="tq-aui-thread tq-aui-chat"><div className="tq-aui-viewport"><div className="tq-conv">
          <LevelCtx.Provider value={level}><ChatCtx.Provider value={true}><WorkCtx.Provider value={{ reviews: [], checklist: [], acts: [], next: null, refresh() {} }}>
          <DotsSlot.Provider value={slot}><Conversation items={items} name="Agent" tid={7}
            drawCard={(c) => [{ key: String(c.id), node: <div data-tq-card-stub="">the reply card</div> }]} /></DotsSlot.Provider>
          </WorkCtx.Provider></ChatCtx.Provider></LevelCtx.Provider></div>{host}</div><div className="tq-aui-footer" /></div>; };
      export const draw = async (items, level) => { const el = document.createElement("div"); document.body.append(el); const r = createRoot(el);
        flushSync(() => r.render(<Chat items={items} level={level} />)); await new Promise((ok) => setTimeout(ok, 0)); flushSync(() => {});
        return { root: el, done: () => { r.unmount(); el.remove(); } }; };` },
      bundle: true, write: false, format: "esm", jsx: "automatic", platform: "browser", logLevel: "silent", plugins: [AXIOS], define: { "process.env.NODE_ENV": '"production"' },
      loader: { ".css": "empty", ".png": "empty", ".svg": "empty", ".jpg": "empty", ".woff2": "empty", ".json": "json" } });
    const f = join(mkdtempSync(join(tmpdir(), "tq-workingrow-")), "page.mjs"); writeFileSync(f, out.outputFiles[0].text);
    return import(pathToFileURL(f).href);
  } finally { clearInterval(hold); }
})());

// THE CASCADE, for the few properties a vertical gap is made of: every rule of every sheet (an @media block is a phone's, never this width's),
// by importance, specificity and order, then the element's own style; var() and calc() of px resolved
const topLevel = (s, by = ",") => { const out = []; let d = 0, cur = ""; for (const ch of s) { if (ch === "(") d++; if (ch === ")") d--; if ((by === " " ? /\s/.test(ch) : ch === by) && !d) { out.push(cur); cur = ""; } else cur += ch; } return [...out, cur].map((x) => x.trim()).filter(Boolean); };
const cmp = (a, b) => a[0] - b[0] || a[1] - b[1] || a[2] - b[2];
const spec = (sel) => { let a = 0, b = 0, c = 0;
  const rest = sel.replace(/::[\w-]+/g, "").replace(/:(is|not|has|where)\(((?:[^()]|\((?:[^()]|\([^()]*\))*\))*)\)/g, (m, fn, inner) => {
    if (fn !== "where") { const best = topLevel(inner).map((x) => spec(x.replace(/^[>+~]\s*/, ""))).sort(cmp).at(-1); a += best[0]; b += best[1]; c += best[2]; } return " "; });
  a += (rest.match(/#[\w-]+/g) || []).length; b += (rest.match(/\.[\w-]+|\[[^\]]*\]|:[\w-]+(\([^)]*\))?/g) || []).length;
  c += (rest.match(/(?:^|[\s>+~])[a-z][\w-]*/gi) || []).length; return [a, b, c]; };
const SIDES = ["top", "right", "bottom", "left"];
const expand = (prop, v) => { if (prop !== "margin" && prop !== "padding") return { [prop]: v };
  const [t, r = t, bt = t, l = r] = topLevel(v, " "); return Object.fromEntries(SIDES.map((s, i) => [`${prop}-${s}`, [t, r, bt, l][i]])); };
const decls = (doc) => [...doc.styleSheets].flatMap((sh) => [...sh.cssRules]).filter((r) => r.selectorText).flatMap((r, order) =>
  Array.from({ length: r.style.length }, (_, i) => r.style[i]).flatMap((prop) => Object.entries(expand(prop, r.style.getPropertyValue(prop))).map(([k, v]) => ({ sel: r.selectorText, k, v, imp: !!r.style.getPropertyPriority(prop), order }))));
const cascade = (all, el, k) => { let best = null;
  for (const d of all) { if (d.k !== k) continue;
    for (const s of topLevel(d.sel)) { let hit = false; try { hit = el.matches(s); } catch { /* a selector jsdom cannot read */ } if (!hit) continue;
      const w = [d.imp ? 1 : 0, ...spec(s), d.order]; if (!best || cmp(w, best.w) > 0 || (cmp(w, best.w) === 0 && w[4] >= best.w[4])) best = { w, v: d.v }; } }
  const own = el.style?.getPropertyValue(k); return own ? own : best?.v; };
const value = (all, el, k) => { let v = cascade(all, el, k);
  if (v == null && k.startsWith("--")) return el.parentElement ? value(all, el.parentElement, k) : undefined;
  return v == null ? undefined : String(v).replace(/var\((--[\w-]+)(?:,\s*([^)]*))?\)/g, (m, name, dflt) => value(all, el, name) ?? dflt ?? ""); };
const px = (all, el, k) => { const v = (value(all, el, k) || "0").trim().replace(/^calc\((.*)\)$/, "$1");
  return v.split(/\s+(?=[+-]\s)/).reduce((n, t) => { const m = /^([+-]?)\s*(-?[\d.]+)(px)?$/.exec(t.trim()); assert.ok(m || t.trim() === "auto", `${k}: "${v}" is not px`); return m ? n + (m[1] === "-" ? -1 : 1) * +m[2] : n; }, 0); };

// ...what the eye sees as the newest line: the last thing in flow, through wrappers, into an open fold, never into a shut one's rows
const ROW = ".tq-aui-step, .tq-aui-said, .tq-md, .tq-aui-user-bubble, .tq-aui-role, [data-tq-card-stub], details > summary";
const inFlow = (all, el) => [...el.children].flatMap((c) => { const d = value(all, c, "display"), pos = value(all, c, "position");
  if (d === "none" || pos === "absolute" || pos === "fixed" || c.tagName === "STYLE") return [];
  if (el.tagName === "DETAILS" && !el.open && c.tagName !== "SUMMARY") return [];
  return d === "contents" ? inFlow(all, c) : [c]; });
const lastRow = (all, el) => { const kids = inFlow(all, el); if (!kids.length) return null; const k = kids.at(-1); return k.matches(ROW) ? k : lastRow(all, k) || k; };

const T = { started: 1796600000, at: "2026-12-09 09:00:00", text: "", cards: [] };
const said = (id, text) => ({ id, k: "said", text }), tool = (id, status, command) => ({ id, k: "tool", name: "Bash", status, args: { command } });
const LINE = { kind: "line", id: "l:1", text: "Can you answer Erin?", at: "2026-12-09 09:00:00" };
// ...A TURN AT WORK IN EVERY STATE IT STANDS IN, and whether its working row shows
const STATES = {
  starting: [{ state: "starting", steps: [] }, true],
  "at work, nothing yet": [{ state: "working", steps: [] }, true],
  "a step running": [{ state: "working", steps: [said("s0", "I'll look at the thread."), tool("s1", "completed", "ls /work"), tool("s2", "in_progress", "cat notes.md")] }, true],
  "its steps finished": [{ state: "working", steps: [said("s0", "I'll look at the thread."), tool("s1", "completed", "ls /work"), tool("s2", "completed", "cat notes.md")] }, true],
  "its words last": [{ state: "working", steps: [tool("s1", "completed", "ls /work"), said("s2", "Erin wants the plans; I'm finding them.")] }, true],
  "past its card": [{ state: "working", steps: [said("s0", "I drafted the reply."), said("s1", "Sent. Now the calendar."), tool("s2", "in_progress", "ls /cal")],
    cards: [{ id: 5, after: "s0", status: "approved" }] }, true],
  "its card waits": [{ state: "working", steps: [said("s0", "I drafted the reply to Erin.")], cards: [{ id: 5, after: "s0", status: "pending" }] }, false],
  "after a restart": [{ state: "working", opening: true, steps: [said("s0", "Picking up where I was."), tool("s1", "completed", "ls /work")] }, true],
};
const LEVELS = ["summary", "steps", "everything"];
const each = async (fn) => { const { draw } = await page();
  for (const level of LEVELS) for (const [name, [turn, shows]] of Object.entries(STATES)) {
    const got = await draw([LINE, { ...T, ...turn, kind: "turn", id: "t:1" }], level);
    try { await fn({ got, doc: got.root.ownerDocument, name: `${level}, ${name}`, shows }); } finally { got.done(); } } };

test("the working row stands under the newest line exactly where its next step line would, in every state at every level", async () => {
  let all = null;
  await each(({ got, doc, name, shows }) => {
    all ||= decls(doc);
    const conv = got.root.querySelector(".tq-conv"), dots = got.root.querySelector(".tq-aui-thinking");
    assert.equal(!!dots, shows, `${name}: the working row ${shows ? "shows" : "does not show under a card that waits"}`);
    if (!dots) return;
    const host = dots.parentElement, gap = px(all, host, "--tq-step-gap");
    assert.ok(gap > 0 && gap === px(all, got.root.querySelector(".tq-aui-steps") || host, "gap") || !got.root.querySelector(".tq-aui-steps"), `${name}: one gap between step lines`);
    assert.equal(host.previousElementSibling, conv, `${name}: nothing stands between the transcript's end and the working row`);
    const row = lastRow(all, conv);
    // ...from the newest line's foot to the transcript's: each box it sits in ends with it, and adds no room under it
    let room = 0;
    for (let e = row; e !== conv; e = e.parentElement) {
      const p = e.parentElement, kids = inFlow(all, p);
      if (p !== conv && value(all, p, "display") !== "contents") assert.equal(kids.at(-1), e, `${name}: nothing is drawn under ${e.className || e.tagName} in ${p.className || p.tagName}`);
      if (e !== row) room += px(all, e, "margin-bottom");
      if (p !== conv) room += px(all, p, "padding-bottom") + px(all, p, "border-bottom-width");
    }
    room += px(all, conv, "padding-bottom") + px(all, conv, "margin-bottom") + px(all, host, "margin-top") + px(all, host, "height") + px(all, dots, "top");
    assert.equal(room, gap, `${name}: under ${row.className || row.tagName} ("${row.textContent.slice(0, 30)}"), the working row stands ${room}px down, not the step gap's ${gap}px`);
    // ...and the scroller keeps the row's own height under the transcript, so its coming and going moves nothing
    assert.equal(px(all, conv.parentElement, "padding-bottom"), gap + px(all, dots, "min-height"), `${name}: the scroller's foot room is the working row`);
  });
});

test("nothing hidden keeps a box in the chat, and nothing holds a height it no longer has", async () => {
  let all = null;
  await each(({ got, doc, name }) => {
    all ||= decls(doc);
    for (const el of got.root.querySelectorAll(".tq-aui-viewport *")) {
      const v = value(all, el, "visibility"), o = value(all, el, "opacity");
      assert.ok(v !== "hidden" && o !== "0", `${name}: ${el.className || el.tagName} is hidden but keeps its box`);
      assert.ok(!el.style?.minHeight, `${name}: ${el.className || el.tagName} holds a height (${el.style?.minHeight})`);
    }
  });
  // ...the transcript is never held at an old height by script (the shrink hold went: a fold at the end kept its height, a band under the steps)
  assert.doesNotMatch(readFileSync(new URL("GeneralWorkspace.jsx", SRC), "utf-8"), /\.style\.minHeight\s*=/);
  // ...and the task chat's working row is hosted where this page hosts it: ending the scroller, hanging under it
  const src = readFileSync(new URL("GeneralWorkspace.jsx", SRC), "utf-8");
  assert.match(src, /\[dotsAt, dotsHost\] = useDotsHost\(true\)/);
  assert.match(src, /\{dotsHost\}\s*<\/ThreadPrimitive\.Viewport>/);
});

// THE OWNER'S CHAT, 2026-12-10: "Agent · 8:57 AM · working 25s", the agent's line and one step, then "Thinking..." under them - "this should not
// have thinking on bottom and on top? it's a freaking chat". A turn at work says it works ONCE, by its working row at its foot: its head says
// when it began and how long it has run, never that it is working, and the chat holds one working row at most
test("a turn at work says it works once: its working row at its foot, its head only its time", async () => {
  await each(({ got, name, shows }) => {
    const head = got.root.querySelector("[data-tq-run-clock]");
    if (head) assert.doesNotMatch(head.textContent, /work|think/i, `${name}: its head says "${head.textContent}"`);
    assert.equal(got.root.querySelectorAll(".tq-aui-thinking").length, shows ? 1 : 0, `${name}: one working row`);
  });
});
