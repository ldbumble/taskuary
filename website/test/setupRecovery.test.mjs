import test, { after } from "node:test";
import assert from "node:assert/strict";
import { readFileSync, writeFileSync } from "node:fs";
import { join } from "node:path";
import { pathToFileURL } from "node:url";
import { build } from "esbuild";
import { JSDOM, VirtualConsole } from "jsdom";
import { ownTemp } from "../browser/tempdirs.mjs";
import { watchLogin } from "../src/cliSetup.js";

test("an unresponsive login relay ends in a single verification", async (t) => {
  let next, checks = 0, now = 0;
  t.mock.method(Date, "now", () => now);
  const watcher = watchLogin(async () => ({ alive: true }), () => {}, () => checks++, f => { next = f; }, () => {});
  await Promise.resolve();
  now = 901000;
  await next();
  watcher.finish();
  assert.equal(checks, 1);
});

test("a delayed poll cannot undo an AI result or clear a newer poll", async () => {
  const code = readFileSync(new URL("../src/firstRunState.js", import.meta.url), "utf8")
    .replace('import api from "./api";', 'const api = { get: (_, options) => new Promise(resolve => calls.push({resolve, options})) }; export const calls = [];');
  const { calls, readFirstRun, publishFirstRun, onFirstRun } = await import("data:text/javascript," + encodeURIComponent(code));
  let seen = 0;
  const stop = onFirstRun(() => seen++);
  for (let n = 0; n < 1000; n++) {
    const old = readFirstRun();
    const result = { step: "email", n };
    publishFirstRun(result);
    const fresh = readFirstRun();
    const stale = calls.shift();
    assert.ok(stale.options.timeout > 0);
    stale.resolve({ data: { step: "ai" } });
    assert.equal(await old, result);
    assert.equal(readFirstRun(), fresh);
    calls.shift().resolve({ data: result });
    assert.equal(await fresh, result);
  }
  stop();
  assert.equal(seen, 2000);
});

// THE PAGE ITSELF, over a server of its own (the owner, 2026-12-30: "Card stays on top in half sized box while detail is below")
let Page, ends;
const load = async () => {
  if (Page) return;
  const { window } = new JSDOM("<!doctype html><html><body><main></main></body></html>", { pretendToBeVisual: true, url: "http://localhost/", virtualConsole: new VirtualConsole() });
  for (const k of ["window", "document", "navigator", "HTMLElement", "Element", "Node", "Event", "CustomEvent", "MutationObserver", "getComputedStyle", "localStorage", "requestAnimationFrame", "cancelAnimationFrame"])
    Object.defineProperty(globalThis, k, { configurable: true, writable: true, value: /^[a-z]/.test(k) && typeof window[k] === "function" ? window[k].bind(window) : window[k] });
  globalThis.window.matchMedia ||= () => ({ matches: false, addEventListener() {}, removeEventListener() {} });
  globalThis.WebSocket = globalThis.EventSource = class { addEventListener() {} close() {} send() {} };
  globalThis.ResizeObserver = window.ResizeObserver = class { observe() {} disconnect() {} unobserve() {} };
  window.HTMLElement.prototype.scrollIntoView = () => {}; document.elementFromPoint = () => null;
  globalThis.MessageChannel = class { port1 = {}; port2 = { postMessage: () => setImmediate(() => this.port1.onmessage?.({})) }; };
  const out = await build({ stdin: { loader: "jsx", resolveDir: process.cwd(), contents: `
    import React from "react"; import { createRoot } from "react-dom/client"; import { act } from "react";
    import FirstRun from "./src/FirstRun.jsx"; import api from "./src/api"; import { publishFirstRun } from "./src/firstRunState.js";
    export { act, api, publishFirstRun }; export const draw = (el) => { const root = createRoot(el); act(() => root.render(<FirstRun onChanged={() => {}} onFinish={() => {}} />)); return () => act(() => root.unmount()); };` },
    // ...no terminal in jsdom (it draws on a canvas): the pane is an empty box here
    plugins: [{ name: "no-terminal", setup: (b) => { b.onLoad({ filter: /TerminalView\.jsx$/ }, () => ({ contents: "export const SessionPane = () => null, ThemeHint = () => null, TerminalPane = () => null;" })); } }],
    bundle: true, write: false, format: "esm", platform: "node", loader: { ".css": "empty", ".svg": "dataurl", ".png": "dataurl", ".woff2": "empty" },
    define: { "process.env.NODE_ENV": '"test"', "import.meta.env": "{}" }, banner: { js: 'import { createRequire } from "node:module"; const require = createRequire(process.cwd() + "/x.js");' } });
  const f = join(ownTemp("tq-setup-"), "page.mjs"); writeFileSync(f, out.outputFiles[0].text);
  globalThis.IS_REACT_ACT_ENVIRONMENT = true; Page = await import(pathToFileURL(f));
};
after(() => { ends?.(); globalThis.window?.close(); });
const RAIL = ["ai", "mail", "about", "wall"], HELD = "Signed in as alex@northwind.example, but Microsoft shows no email in it.";
const OUTLOOK = { ConnectorId: 7, Type: "outlook", Name: "Outlook mail", ConfigJson: "{}", HasSecret: false, MsAcropora: "pending" };
const SIGNED_IN = { ...OUTLOOK, HasSecret: true, Active: true, MsApp: "acropora", ConfigJson: JSON.stringify({ auth: "user", account: "alex@northwind.example" }), State: { state: "connected" } };
const at = (step, more = {}) => { const i = { ai: 0, email: 1, reading: 2 }[step]; return { step, checking: false, fix: null, ai_error: "", mail_error: "", first_time: true, sources: [], brain: { ready: i > 0, name: "Claude", pick: "" },
  ais: [{ name: "claude", title: "Claude", setup: "claude", installed: true, runs: true }], rail: RAIL.map((key, j) => ({ key, label: key, done: j < i, open: j <= i, sub: "" })), frontier: RAIL[i], ...more }; };
const beat = (ms = 30) => Page.act(() => new Promise((r) => setTimeout(r, ms)));
const open = async (state, conns, gets = {}, posts = {}) => {
  await load(); ends?.(); ends = null; const sent = [], box = document.querySelector("main"); box.innerHTML = ""; const now = { state, conns };
  Page.api.get = async (u) => ({ data: gets[u] || (u === "/api/setup/first-run" ? now.state : u === "/api/connectors" ? { data: now.conns } : { data: [] }) });
  Page.api.post = async (u, b) => { sent.push(u); const a = posts[u]; return { data: (typeof a === "function" ? a(now, b) : a) || {} }; };
  Page.publishFirstRun(state); ends = Page.draw(box); await beat();
  const button = (w) => [...box.querySelectorAll("button")].find((b) => b.textContent.trim() === w);
  return { box, sent, now, button, press: async (el, ms) => { await Page.act(async () => el.click()); await beat(ms); }, card: (t) => [...box.querySelectorAll("[data-tq-card]")].find((c) => c.textContent.includes(t)) };
};

test("a picked card and its setup are one box, and its two app choices one size", async () => {
  const p = await open(at("email"), [OUTLOOK]);
  await p.press(p.card("Outlook mail"));
  const one = p.box.querySelectorAll("[data-tq-card]"); assert.equal(one.length, 1);
  assert.ok(one[0].contains(p.box.querySelector("[data-tq-setup-scope]")), "the setup is inside its card, not under it");
  const group = p.box.querySelector('[aria-label="Microsoft app"]'), [a, b] = group.children;
  assert.equal(getComputedStyle(group).gridTemplateColumns, "repeat(2, minmax(0, 1fr))");
  assert.equal(getComputedStyle(a).height, getComputedStyle(b).height); assert.equal(getComputedStyle(a).height, "40px");
  await p.press(b); assert.equal(b.getAttribute("aria-pressed"), "true");
  assert.deepEqual([...one[0].querySelectorAll(".MuiButton-contained")].map((x) => x.textContent), ["Sign in with Microsoft"], "one filled button, the step's move");
});

test("a mailbox signed in with no mail in it keeps the step: why, once, and signing in again", async () => {
  const p = await open(at("email", { mail_error: HELD }), [SIGNED_IN]);
  assert.equal(p.box.textContent.split(HELD).length - 1, 1);
  assert.ok(p.card("Outlook mail").textContent.includes(HELD));
  assert.deepEqual([...p.box.querySelectorAll(".MuiButton-contained")].map((x) => x.textContent), ["Sign in again"]);
  assert.ok(!p.sent.some((u) => u.includes("about/read")), "his mail is not read for Is this you? while the step is held");
  await p.press(p.button("Show all")); assert.ok(p.box.querySelectorAll("[data-tq-card]").length > 1 || p.box.querySelector("[data-tq-setup-grid]"), "and it stays shut once he shuts it");
});

test("a sign-in whose CLI ended says it stopped, with one press to start it again", async () => {
  const fix = { name: "claude", title: "Claude", setup: "claude", fix: "signin", why: "Claude is on this computer but not signed in." };
  const p = await open(at("ai", { fix }), [], { "/api/cli/setup/s1/progress": { alive: false, ready: false } },
    { "/api/cli/setup": { sid: "s1" }, "/api/setup/first-run/ai": (now) => ({ ...now.state, ok: false, why: "Claude is not signed in." }) });
  await p.press(p.button("Sign in to Claude"), 2500);
  const said = p.box.querySelector("[data-tq-signin-stopped]"); assert.ok(said, p.box.textContent);
  assert.match(said.textContent, /The sign-in stopped before it finished\./);
  assert.deepEqual([...p.box.querySelectorAll(".MuiButton-contained")].map((x) => x.textContent), ["Try again"]);
  assert.ok(p.button("Pick a different AI") && p.button("Show details"));
  const n = p.sent.filter((u) => u === "/api/cli/setup").length; await p.press(p.button("Try again"));
  assert.equal(p.sent.filter((u) => u === "/api/cli/setup").length, n + 1);
});

test("a sandbox that did not set up is tried again, and names no other AI: every AI's agents run in it", async () => {
  const fix = { name: "claude", title: "Claude", setup: "claude", fix: "wall", why: "Claude needs the agent sandbox first." };
  const p = await open(at("ai", { fix }), [], {}, { "/api/cli/setup/wall": { error: "the admin prompt was declined" } });
  await p.press(p.box.querySelector(".MuiButton-contained"));
  const said = p.box.querySelector("[data-tq-setup-line]").textContent;
  assert.match(said, /admin prompt was declined\. Press Set up to try again\.$/); assert.doesNotMatch(said, /ChatGPT|API key/);
});

test("an AI this computer cannot have offers another one, never the same press again", async () => {
  const why = "Gemini CLI can't be installed on this computer - pick ChatGPT or an API key instead.";
  const ais = [{ name: "gemini", title: "Gemini CLI", setup: "gemini", installed: false, install: "", runs: true }, { name: "claude", title: "Claude", setup: "claude", installed: true, runs: true }];
  const p = await open(at("ai", { ais, fix: { name: "gemini", title: "Gemini CLI", setup: "gemini", fix: "", install: "", why } }), []);
  const filled = () => [...p.box.querySelectorAll(".MuiButton-contained")].map((x) => x.textContent);
  assert.deepEqual(filled(), ["Pick a different AI"]); assert.ok(!p.button("Try again"));
  assert.equal([...p.box.querySelectorAll("button")].filter((b) => b.textContent.trim() === "Pick a different AI").length, 1, "said once");
  await p.press(p.box.querySelector(".MuiButton-contained")); assert.ok(p.card("Claude"), "every AI is on the screen again");
});
