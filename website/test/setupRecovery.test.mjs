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
  const type = async (el, words) => { await Page.act(async () => { Object.getOwnPropertyDescriptor(window.HTMLInputElement.prototype, "value").set.call(el, words); el.dispatchEvent(new window.Event("input", { bubbles: true })); }); };
  return { box, sent, now, button, type, line: () => box.querySelector("[data-tq-setup-line]").textContent, press: async (el, ms) => { await Page.act(async () => el.click()); await beat(ms); }, card: (t) => [...box.querySelectorAll("[data-tq-card]")].find((c) => c.textContent.includes(t)) };
};

test("a picked card and its setup are one box, and its two app choices one size", async () => {
  const p = await open(at("email"), [OUTLOOK]);
  await p.press(p.card("Outlook mail"));
  const one = p.box.querySelectorAll("[data-tq-card]"); assert.equal(one.length, 1);
  assert.ok(one[0].contains(p.box.querySelector("[data-tq-setup-scope]")), "the setup is inside its card, not under it");
  // NEITHER IS PICKED FOR HIM, and what a pick needs comes after it (2026-12-31: six steps on Microsoft's site were the first thing a newcomer saw)
  assert.deepEqual([p.box.querySelector("[data-tq-ms-steps]"), p.box.querySelectorAll(".MuiButton-contained").length, p.box.querySelectorAll('[aria-pressed="true"]').length], [null, 0, 0]);
  assert.equal(p.box.querySelectorAll("[data-tq-setup-lit]").length, 0, "nor lit as if it were");
  const group = p.box.querySelector('[aria-label="Microsoft app"]'), [a, b] = group.children;
  assert.equal(getComputedStyle(group).gridTemplateColumns, "repeat(2, minmax(0, 1fr))");
  assert.equal(getComputedStyle(a).minHeight, getComputedStyle(b).minHeight);
  const [mine, own] = ["Taskuary’s app", "your own app"].map((w) => [a, b].find((x) => x.textContent.includes(w)));
  await p.press(own); assert.ok(p.box.querySelector("[data-tq-ms-steps]")); assert.ok(p.button("Sign in with Microsoft").disabled && !p.button("Sign in with Microsoft").hasAttribute("data-tq-setup-lit"), "greyed, it is not the move");
  const it = p.box.querySelector("[data-tq-ms-it]"); assert.match(it.textContent, /At work\? Send these steps to your IT person/); assert.ok(it.querySelector("[data-tq-copy]"), "one press to have them to send");
  await p.press(mine); assert.equal(p.box.querySelector("[data-tq-ms-steps]"), null); assert.equal(mine.getAttribute("aria-pressed"), "true");
  assert.deepEqual([...one[0].querySelectorAll(".MuiButton-contained")].map((x) => x.textContent), ["Sign in with Microsoft"], "one filled button, the step's move");
});

test("a mailbox signed in with no mail in it keeps the step: why, once, and signing in again", async () => {
  const p = await open(at("email", { mail_error: HELD }), [SIGNED_IN]);
  assert.equal(p.box.textContent.split(HELD).length - 1, 1);
  assert.equal(p.line(), HELD); assert.ok(p.card("Outlook mail"), "under the heading, over its card");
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
  assert.match(p.box.querySelector("[data-tq-step-why]").textContent, /^The sign-in stopped before it finished\./); assert.equal(p.box.textContent.split("stopped before it finished").length, 2, "said once");
  assert.deepEqual([...p.box.querySelectorAll(".MuiButton-contained")].map((x) => x.textContent), ["Try again"]);
  assert.ok(p.button("Pick a different AI") && p.button("Show details"));
  const n = p.sent.filter((u) => u === "/api/cli/setup").length; await p.press(p.button("Try again"));
  assert.equal(p.sent.filter((u) => u === "/api/cli/setup").length, n + 1);
});

const walked = (p) => [...p.box.querySelectorAll("[data-tq-setup-step]")].map((x) => `${x.dataset.tqSetupStep} ${x.dataset.state}`);
test("getting an AI working is one list on one page: a first sign-in is its next step, never a fault", async () => {
  const fix = { name: "claude", title: "Claude", setup: "claude", fix: "signin", why: "Claude is installed. Next, sign in to it once. Press Sign in to Claude." };
  const p = await open(at("ai", { fix, wall: { walled: true, press: "", line: "set up" } }), []);
  assert.deepEqual(walked(p), ["install done", "wall done", "signin now", "check todo"]);
  assert.ok(p.box.querySelector('[data-tq-setup-step="signin"]').contains(p.button("Sign in to Claude")), "its button stands under its own step");
  assert.doesNotMatch(p.box.querySelector("[data-tq-setup-line]").getAttribute("style") || getComputedStyle(p.box.querySelector("[data-tq-setup-line]")).color, /danger/);
  const q = await open(at("ai", { fix: { ...fix, wrong: true, why: "Claude's sign-in didn't finish." } }), []); assert.deepEqual(walked(q), ["install done", "signin bad", "check todo"], "one that did not finish is said as that");
});

// "any failures will be on that step" (the owner, 2026-12-31): said there and nowhere else
test("a failure is said on the step that failed, and the head only says what is being set up", async () => {
  const fix = { name: "claude", title: "Claude", setup: "claude", fix: "retry", why: "Claude is signed in but did not answer." };
  const p = await open(at("ai", { fix, wall: { walled: true, press: "", line: "set up" } }), []);
  assert.deepEqual(walked(p), ["install done", "wall done", "signin done", "check bad"]);
  assert.match(p.box.querySelector('[data-tq-setup-step="check"] [data-tq-step-why]').textContent, /signed in but did not answer/);
  assert.equal(p.box.textContent.split("did not answer").length, 2, "said once"); assert.match(p.line(), /^Setting up Claude\. One step needs another try\./);
});

test("an AI that takes a key is numbered steps too: the key, then the check, which says why it failed", async () => {
  const key = { ConnectorId: 31, Type: "openai", Name: "OpenAI", Active: 0, ConfigJson: "{}", HasSecret: 0 };
  const p = await open(at("ai", { keys: [{ type: "openai", title: "OpenAI", sub: "", cid: 31 }] }), [key], {}, { "/api/setup/first-run/key": { ok: false, why: "OpenAI did not accept that key." } });
  await p.press(p.card("OpenAI")); assert.deepEqual(walked(p), ["key now", "check todo"]);
  const box = p.box.querySelector('[data-tq-setup-step="key"] input[type="password"]'); assert.ok(box, "its box is under its step");
  await Page.act(async () => { Object.getOwnPropertyDescriptor(window.HTMLInputElement.prototype, "value").set.call(box, "sk-something-long-enough"); box.dispatchEvent(new window.Event("input", { bubbles: true })); });
  await p.press(p.button("Connect"));
  assert.deepEqual(walked(p), ["key done", "check bad"]); assert.match(p.box.querySelector('[data-tq-setup-step="check"] [data-tq-step-why]').textContent, /did not accept that key/);
  assert.equal(p.box.textContent.split("did not accept that key").length, 2, "said once"); assert.ok(p.button("Connect"), "the key is still there to change");
});

test("an install walks its steps where it stands: the tool, its connector, then the sign-in", async () => {
  const codex = { name: "codex", title: "Codex", setup: "codex", installed: false, install: "codex", runs: true, connects: true }, phase = { phase: "installing", step: "" };
  const p = await open(at("ai", { ais: [codex] }), [], { "/api/cli/install/state": phase }, { "/api/setup/first-run/ai": (now) => (now.state = { ...now.state, ok: false, why: "Next, sign in to it once.",
    ais: [{ ...codex, installed: true }], fix: { name: "codex", title: "Codex", setup: "codex", fix: "signin", why: "Codex is installed. Next, sign in to it once." } }) });
  await p.press(p.card("Codex")); assert.deepEqual(walked(p), ["install now", "link todo", "signin todo", "check todo"]); assert.ok(p.box.querySelector('[data-tq-setup-step="install"] [role="progressbar"]'), "the spinner is on its step");
  Object.assign(phase, { step: "link" }); await beat(2700); assert.deepEqual(walked(p), ["install done", "link now", "signin todo", "check todo"]);
  Object.assign(phase, { phase: "done", step: "", linked: true }); await beat(2700); assert.deepEqual(walked(p), ["install done", "link done", "signin now", "check todo"]);
  assert.ok(p.button("Sign in to Codex")); assert.equal(p.box.querySelector('[role="alert"]'), null);
});

test("a sandbox that did not set up is tried again, and names no other AI: every AI's agents run in it", async () => {
  const fix = { name: "claude", title: "Claude", setup: "claude", fix: "wall", why: "One thing first. Press Set up." };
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

// WHAT WENT WRONG IS SAID ONCE, under the heading, with the way past it (2026-12-31: "Microsoft did not accept that app" over the same button was a loop)
const WALLED_IN = { "/api/connectors/7/ms/adminlink": { url: "https://login.example/adminconsent" } }, count = (p, w) => p.box.textContent.split(w).length - 1;
test("Microsoft turning a sign-in down says why once, and hands over the link for IT", async () => {
  const p = await open(at("email"), [OUTLOOK], WALLED_IN); const post = Page.api.post;
  Page.api.post = async (u, b) => { if (u.endsWith("/ms/signin")) throw { response: { data: { detail: "AADSTS90999: Something was refused. Trace ID: 1" } } }; return post(u, b); };
  await p.press(p.card("Outlook mail")); await p.press([...p.box.querySelectorAll("[aria-pressed]")].find((b) => b.textContent.includes("Taskuary’s app"))); await p.press(p.button("Sign in with Microsoft"));
  assert.equal(p.line(), "Microsoft refused this sign-in. It said: Something was refused (AADSTS90999)."); assert.equal(count(p, "Something was refused"), 1);
  assert.ok(p.box.querySelector('[data-tq-copy-value="https://login.example/adminconsent"]')); assert.ok(p.button("Try again") && !p.button("Sign in with Microsoft"));
});

test("a company that has to allow it first: the line says whose move it is, not to press the same button again now", async () => {
  const p = await open(at("email"), [OUTLOOK], {}, { "/api/connectors/7/ms/signin": { flow: "f", mode: "browser", url: "https://login.example/" },
    "/api/connectors/7/ms/poll": { status: "error", detail: "your company asked for an admin's approval", admin_consent_url: "https://login.example/adminconsent" } });
  window.open = () => null;
  await p.press(p.card("Outlook mail")); await p.press([...p.box.querySelectorAll("[aria-pressed]")].find((b) => b.textContent.includes("Taskuary’s app"))); await p.press(p.button("Sign in with Microsoft"));
  for (let i = 0; i < 40 && !p.line().includes("IT person"); i++) await Page.act(async () => { await new Promise((r) => setTimeout(r, 100)); });
  assert.equal(p.line(), "Your company has to allow Taskuary before you can sign in. Send the link below to your IT person. Once they say it is done, press Try again.");
  assert.ok(p.button("Copy")); assert.equal(count(p, "admin's approval"), 0);
});

test("while a Microsoft sign-in is under way nothing on the screen reads as a fault", async () => {
  const p = await open(at("email"), [OUTLOOK], {}, { "/api/connectors/7/ms/signin": { flow: "f", mode: "browser", url: "https://login.example/" }, "/api/connectors/7/ms/poll": { status: "pending" } });
  window.open = () => null;
  await p.press(p.card("Outlook mail")); await p.press([...p.box.querySelectorAll("[aria-pressed]")].find((b) => b.textContent.includes("Taskuary’s app"))); await p.press(p.button("Sign in with Microsoft"));
  assert.match(p.box.textContent, /Finish signing in on Microsoft's page/); assert.doesNotMatch(p.box.textContent, /AADSTS/);
});

const IMAP = { ConnectorId: 9, Type: "imap", Name: "Any mailbox", ConfigJson: "{}" }, GMAIL = { ConnectorId: 8, Type: "gmail", Name: "Gmail", ConfigJson: "{}" }, SLACK = { ConnectorId: 5, Type: "slack", Name: "Slack", ConfigJson: "{}" };
test("a mailbox asks for the address and the password before the mail server, and a refusal stands once under the heading", async () => {
  const why = "Couldn't sign in to alex@northwind.example: the server said no.", p = await open(at("email", { source_types: ["imap"] }), [IMAP], {}, { "/api/setup/first-run/mail": { ok: false, why } });
  await p.press(p.card("Any mailbox"));
  const boxes = [...p.box.querySelectorAll("[data-tq-setup-scope] input")], names = boxes.map((i) => p.box.querySelector(`label[for="${i.id}"]`).textContent);
  assert.deepEqual(names, ["Email address", "Email password", "Incoming mail server", "Incoming port", "Outgoing mail server", "Outgoing port"]);
  await p.type(boxes[0], "alex@northwind.example"); assert.match(p.box.textContent, /Leave empty for imap\.northwind\.example/); assert.match(p.box.textContent, /Leave empty for smtp\.northwind\.example/);
  await p.type(boxes[1], "pw"); assert.ok(!p.button("Connect").disabled, "the server is not asked for"); await p.press(p.button("Connect"));
  assert.equal(p.line(), why); assert.equal(count(p, why), 1);
});

test("Gmail's App Password is steps with Google's page one press away; a chat names no button that is not on the screen", async () => {
  const p = await open(at("email", { source_types: ["gmail", "slack"] }), [GMAIL, SLACK]);
  assert.doesNotMatch(p.box.textContent, /Not set up/, "a card says what it is for");
  await p.press(p.card("Gmail")); assert.equal(p.box.querySelectorAll("[data-tq-gmail-steps] li").length, 3);
  assert.equal([...p.box.querySelectorAll("a.MuiButton-root")].find((a) => a.textContent.includes("Google")).href, "https://myaccount.google.com/apppasswords");
  await p.press(p.button("Show all")); await p.press(p.card("Slack"));
  assert.equal(p.line(), "Follow the steps on Slack below."); assert.ok(p.box.querySelector("[data-tq-setup-whose]"));
});

const KEYED = { ConnectorId: 3, Type: "anthropic", Name: "Anthropic API", ConfigJson: "{}" };
test("the AI step has a way on for who has none, says what a key is, and its line names the first card", async () => {
  const p = await open(at("ai"), [KEYED]);
  assert.match(p.line(), /^Claude is already on this computer/); assert.ok(p.box.querySelector("[data-tq-card]").textContent.includes("Claude")); assert.ok(p.button("Set up later"));
  assert.deepEqual([...p.box.querySelectorAll("[data-tq-setup-no-ai] a")].map((a) => new URL(a.href).host), ["chatgpt.com", "claude.com"]);
  await p.press(p.card("Anthropic API")); const line = p.box.querySelector("[data-tq-key-line]");
  assert.match(line.textContent, /long code/); assert.equal(line.querySelector("a").href, "https://console.anthropic.com/"); assert.ok(!p.button("Connect").hasAttribute("data-tq-setup-lit"));
});

test("an allowance used up is not a bug to report, and a finished step is not put off", async () => {
  const fix = { name: "claude", title: "Claude", setup: "claude", fix: "limit", why: "Claude works, but your plan's allowance is used up for now. Try again later, or pick another AI." };
  let p = await open(at("ai", { fix }), []);
  assert.ok(p.button("Try again") && p.button("Pick a different AI")); assert.ok(!p.button("Report this bug"));
  p = await open(at("email"), [OUTLOOK]); await Page.act(async () => window.dispatchEvent(new CustomEvent("tq-setup-go", { detail: "ai" }))); await beat();
  assert.match(p.line(), /^Your AI is Claude/); assert.ok(!p.button("Set up later"));
});

// the walk's own video (2026-12-31): built, the step lit a Next for 80 ms and took it away again on Setup complete
test("the sandbox built, its step reads as at work until Setup complete is up", async () => {
  const rail = (up) => RAIL.map((key, j) => ({ key, label: key, done: j < 3 || up, open: true, sub: "" }));
  const left = at("reading", { rail: rail(false), frontier: "wall", ready: true, wall: { walled: false, press: "Set up", line: "not set up yet" } });
  const p = await open(left, [], {}, { "/api/cli/setup/wall": (now) => { now.state = { ...left, rail: rail(true), frontier: "done", wall: { walled: true, press: "", line: "set up" } }; return { walled: true }; } });
  const get = Page.api.get; Page.api.get = async (u) => { if (u.endsWith("/task")) { await new Promise((r) => setTimeout(r, 80)); return { data: { state: "none" } }; } return get(u); };
  let idle = 0; const look = () => { const t = p.box.textContent; if (t.includes("locked-down account") && !t.includes("Setting up…")) idle++; };
  await p.press(p.button("Set up"), 0); const eye = new window.MutationObserver(look); eye.observe(p.box, { childList: true, subtree: true, characterData: true }); look();
  await beat(200); eye.disconnect();
  assert.match(p.box.textContent, /Setup complete/); assert.equal(idle, 0);
});
