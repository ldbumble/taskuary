// LOCKED (tests/contract/LOCK, the owner, 2026-12-06: "all flaws fix like this and then lock"): THE TRANSCRIPT HOLDS ONLY WHAT STAYS. Walk 2,
// 2026-12-07: the working dots under the agent's words went as its turn ended, and the turn shrank 27 px while the next item drew - the chat
// moved. A sign that comes and goes (the working dots, what the agent is doing, compacting, starting) is never inside an item of the chat, for
// any kind of item in any state: it stands over the chat's foot, just above the box, in a host of no height (GeneralWorkspace DotsSlot) that
// takes no room. The real components, drawn in a page. Invented people.
import test from "node:test";
import assert from "node:assert/strict";
import { mkdtempSync, readFileSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";
import { pathToFileURL } from "node:url";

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
      import { CardsCtx, Conversation, ConvTurn, DotsSlot, PressedLine } from "./src/GeneralWorkspace.jsx";
      // ...drawn as the chat draws it: the transcript in its scroller, the host of the dots in the footer under it
      export const draw = (node, host = true) => { const chat = document.createElement("div"), conv = document.createElement("div"), foot = document.createElement("div");
        chat.append(conv, foot); document.body.append(chat); let slot = null;
        if (host) { slot = document.createElement("div"); slot.setAttribute("data-tq-dots-host", ""); foot.append(slot); }
        const r = createRoot(conv); flushSync(() => r.render(<DotsSlot.Provider value={slot}>{node}</DotsSlot.Provider>));
        const got = { conv: conv.cloneNode(true), foot: foot.cloneNode(true) }; r.unmount(); chat.remove(); return got; };
      export const turn = (t, more = {}) => <CardsCtx.Provider value={new Map([[t.id, new Map(Object.entries(more.cards || {}).map(([k, v]) => [+k, [<div key={k} data-tq-card-stub="">{v}</div>]]))]])}><ConvTurn t={t} name="Agent" newest={more.newest ?? true} /></CardsCtx.Provider>;
      export const chat = (items) => <Conversation items={items} name="Agent" tid={7} drawCard={(c) => [{ key: String(c.id), node: <div data-tq-card-stub="">the reply card</div> }]} />;
      export const pressed = (line) => <PressedLine line={line} />;` },
      bundle: true, write: false, format: "esm", jsx: "automatic", platform: "browser", logLevel: "silent", plugins: [AXIOS], define: { "process.env.NODE_ENV": '"production"' },
      loader: { ".css": "empty", ".png": "empty", ".svg": "empty", ".jpg": "empty", ".woff2": "empty", ".json": "json" } });
    const f = join(mkdtempSync(join(tmpdir(), "tq-transient-")), "page.mjs"); writeFileSync(f, out.outputFiles[0].text);
    return import(pathToFileURL(f).href);
  } finally { clearInterval(hold); }
})());

// ...WHAT COMES AND GOES: the dots and every line they carry
const TRANSIENT = '.tq-aui-thinking, [data-tq-working], [data-tq-working-line], [data-tq-starting-line], [data-tq-compacting]';
const inItems = (root) => [...root.querySelectorAll("[data-tq-item]")].flatMap((it) => [...it.querySelectorAll(TRANSIENT)]);
const dots = (root) => root.querySelectorAll(".tq-aui-thinking").length;

const T = { id: "t:9", started: 1796600000, at: "2026-12-07 09:00:00", text: "", cards: [] };
const said = (id, text) => ({ id, k: "said", text }), tool = (id, name, status) => ({ id, k: "tool", name, status, args: {} });
// ...A TURN IN EVERY STATE IT CAN STAND IN: [state, steps, cards, does it show the dots while newest]
const STATES = {
  starting: ["starting", [], [], true],
  "at work, nothing yet": ["working", [], [], true],
  "at work, a step running": ["working", [tool("s1", "mcp__taskuary__read_mailbox", "in_progress")], [], true],
  "at work, its words": ["working", [said("s1", "I am reading Erin's mail.")], [], true],
  compacting: ["working", [said("s1", "Reading."), { id: "s2", k: "compact", status: "in_progress" }], [], true],
  // ...a turn whose card waits is sent waiting by the server (chatlog._serve), never working (the 8-move replay, 2026-12-09)
  "its card waits": ["waiting", [said("s1", "I drafted the reply to Erin.")], [{ id: 5, after: "s1", status: "pending" }], false],
  // ...from his press on, the working sign (the owner, 2026-12-22: "Once you hit button show the same thinking"); never while the card waits
  "at work, its card pressed": ["working", [said("s1", "I drafted the reply to Erin.")], [{ id: 5, after: "s1", status: "approved" }], true],
  "at work, its card waiting": ["working", [said("s1", "I drafted the reply to Erin.")], [{ id: 5, after: "s1", status: "pending" }], false],
  "at work past its card": ["working", [said("s1", "I drafted the reply."), said("s2", "Sent. Now the calendar.")], [{ id: 5, after: "s1", status: "approved" }], true],
  done: ["done", [said("s1", "The reply to Erin went.")], [], false],
  failed: ["failed", [said("s1", "Reading.")], [], false],
  stopped: ["stopped", [said("s1", "Reading.")], [], false],
};
const turnOf = ([state, steps, cards]) => ({ ...T, state, steps, cards, ...(state === "failed" ? { fail: "The AI did not answer." } : {}) });

test("a turn in every state holds no sign that comes and goes; the newest at work shows it over the chat's foot", async () => {
  const { draw, turn } = await page();
  for (const [name, s] of Object.entries(STATES)) for (const newest of [true, false]) {
    const t = turnOf(s), got = draw(turn(t, { newest, cards: Object.fromEntries(t.cards.map((c) => [c.id, "the reply card"])) }));
    assert.deepEqual(inItems(got.conv).map((e) => e.outerHTML.slice(0, 80)), [], `${name}: nothing transient in its item`);
    assert.equal(dots(got.conv), 0, `${name}: nothing transient anywhere in the transcript`);
    assert.equal(dots(got.foot), newest && s[3] ? 1 : 0, `${name}${newest ? "" : ", not the newest"}: the dots over the foot ${newest && s[3] ? "show" : "do not show"}`);
  }
  // ...and with no host to stand in, they are drawn nowhere - never back into the turn
  const got = draw(turn(turnOf(STATES["at work, its words"])), false);
  assert.equal(dots(got.conv) + dots(got.foot), 0);
});

test("every kind of item in the chat, at work and at rest, holds no sign that comes and goes", async () => {
  const { draw, chat, pressed } = await page();
  const items = (state) => [
    { kind: "line", id: "l:1", text: "Can you answer Erin?", at: "2026-12-07 09:00:00" },
    { kind: "press", id: "p:1", text: "You pressed Send", at: "2026-12-07 09:01:00" },
    { kind: "card", id: "c:1", cards: [] },
    { ...turnOf(STATES.done), id: "t:1" },
    { kind: "line", id: "l:2", text: "And Gail?", at: "2026-12-07 09:02:00" },
    { ...turnOf(state), kind: "turn", id: "t:2" }];
  for (const [name, s] of Object.entries(STATES)) {
    const got = draw(chat(items(s)));
    assert.ok(got.conv.querySelectorAll("[data-tq-item]").length >= 3, `${name}: the chat drew its items`);
    assert.deepEqual(inItems(got.conv).map((e) => e.outerHTML.slice(0, 80)), [], `${name}: nothing transient in any item`);
    assert.equal(dots(got.conv), 0, `${name}: nor anywhere in the transcript`);
    assert.equal(dots(got.foot), s[3] ? 1 : 0, `${name}: the newest turn's dots over the foot, once`);
  }
  // ...his line pressed in an item's own box, its turn starting: the dots hang under it, outside both
  const got = draw(pressed({ id: "n:1", text: "Reply to Erin", at: Date.now() / 1000 }), false);
  assert.deepEqual(inItems(got.conv), [], "his pressed line and its turn hold nothing transient");
  assert.equal(got.conv.querySelectorAll("[data-tq-dots-host] > .tq-aui-thinking").length, 1, "the dots stand in its own host, under it");
});

test("the host of the dots takes no room: no height, the dots laid over it", () => {
  const css = readFileSync(new URL("../src/generalWorkspace.css", import.meta.url), "utf-8").replace(/\/\*[\s\S]*?\*\//g, "");
  const rule = (sel) => (css.match(new RegExp(`(?:^|\\})\\s*${sel.replace(/[.*+?^${}()|[\]\\]/g, "\\$&")}\\s*\\{([^}]*)\\}`)) || [])[1] || "";
  assert.match(rule(".tq-dots-host"), /position:\s*relative/);
  assert.match(rule(".tq-dots-host"), /height:\s*0/);
  assert.match(rule(".tq-dots-host > .tq-aui-thinking"), /position:\s*absolute/);
  // ...and nothing gives the dots room in the flow of a turn
  assert.doesNotMatch(css, /tq-aui-agent-body[^{]*tq-aui-thinking|:has\(\+ \.tq-aui-thinking\)/);
});
