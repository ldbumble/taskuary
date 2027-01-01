// THE AI IS PICKED IN THE BOX HE TYPES IN, BESIDE THE MIC, THE SAME IN EVERY ONE (the owner, 2027-01-01: "model choice should be on the bottom in the
// prompt box next to the mic no? The same across every single prompt box") - and what he picks is what the press sends. The real boxes over a stub
// server: each one's menu is opened, an AI's model pressed, and the body it posts read. Invented people.
import test from "node:test";
import assert from "node:assert/strict";
import { writeFileSync } from "node:fs";
import { join } from "node:path";
import { pathToFileURL } from "node:url";
import { ownTemp } from "../browser/tempdirs.mjs";

const CLAUDE = { pick: "cli:claude", label: "Claude Code", type: "cli", cmd: "claude", ready: true, model: "opus", models: [{ id: "opus", label: "opus" }] };
const CODEX = { pick: "cli:codex", label: "OpenAI Codex CLI", type: "cli", cmd: "codex", ready: true, model: "gpt-6.2", models: [{ id: "gpt-6.2", label: "gpt-6.2" }] };
const CARD = { pick: "connector:7", label: "HIPAA AI", type: "hipaa", ready: true, models: [] };
const AGENTS = { developer_mode: true, coding_ready: true, data: [], default: "coding", models: {}, brains: {}, brain_list: ["claude", "codex"], brain_models: { claude: { choices: ["opus"] }, codex: { choices: ["gpt-6.2"] } },
  general_brains: [CLAUDE, CODEX, CARD], general_runs: { pick: "cli:claude", brain: "Claude Code", model: "" }, assistant_ai: { pick: "cli:claude", model: "opus" },
  coding_options: [{ value: "cli:claude", key: "claude", kind: "cli", label: "Claude Code", ready: true }, { value: "cli:codex", key: "codex", kind: "cli", label: "OpenAI Codex CLI", ready: true }], coding_pick: "cli:claude" };
const AXIOS = { name: "axios", setup(b) { b.onResolve({ filter: /^axios$/ }, () => ({ path: "axios", namespace: "stub" }));
  b.onLoad({ filter: /.*/, namespace: "stub" }, () => ({ loader: "js", contents: `const empty = async () => ({ data: {} });
    const get = async (u, o) => ({ data: globalThis.__GET(u, o) || {} }), post = async (u, body) => { globalThis.__POSTS.push([u, body]); return { data: {} }; };
    const a = { get, post, put: empty, patch: empty, delete: empty, interceptors: { request: { use() {} }, response: { use() {} } }, defaults: { headers: { common: {} } }, create: () => a };
    export default a;` })); } };
let P_;
const page = () => (P_ ||= (async () => {
  const { JSDOM, VirtualConsole } = await import("jsdom");
  const { window } = new JSDOM("<!doctype html><html><body></body></html>", { pretendToBeVisual: true, url: "http://localhost/", virtualConsole: new VirtualConsole() });
  for (const k of ["window", "document", "navigator", "HTMLElement", "Element", "Node", "SVGElement", "MutationObserver", "getComputedStyle", "requestAnimationFrame", "DocumentFragment", "ShadowRoot",
    "HTMLInputElement", "cancelAnimationFrame", "DOMParser", "HTMLCanvasElement", "Image", "Blob", "localStorage", "sessionStorage", "matchMedia", "CustomEvent", "Event"]) {
    try { globalThis[k] = k in window && typeof window[k] === "function" && /^[a-z]/.test(k) ? window[k].bind(window) : window[k]; } catch { /* a getter keeps */ }
  }
  globalThis.matchMedia ||= () => ({ matches: false, addEventListener() {}, removeEventListener() {} }); window.confirm = globalThis.confirm = () => true;
  for (const k of ["ResizeObserver", "IntersectionObserver"]) globalThis[k] ||= class { observe() {} unobserve() {} disconnect() {} };
  globalThis.WebSocket = class { static CONNECTING = 0; static OPEN = 1; readyState = 1; close() {} };
  globalThis.IS_REACT_ACT_ENVIRONMENT = false; globalThis.__POSTS = [];
  const CHAT = { messages: [], providers: [{ id: "cli:claude", label: "Claude Code" }], session: { pick: "cli:claude", model: "opus" }, outputs: [], turnOutputs: [] };
  globalThis.__GET = (u, o) => (u === "/api/agents" ? AGENTS : /^\/api\/tasks\/\d+\/(conversation|assistant)$/.test(u) ? { rev: "1", n: [1, 1], items: [], pending: [], working: false, chat: CHAT }
    : u === "/api/swarm-available" ? { available: true, perspectives: [{ id: "tester", label: "Tester" }] }
    : u === "/api/capabilities" ? { coding: true, agent: true } : null);
  const hold = setInterval(() => {}, 1000);
  try {
    const { build } = await import("esbuild");
    const out = await build({ stdin: { resolveDir: new URL("..", import.meta.url).pathname.replace(/^\/([A-Za-z]:)/, "$1"), loader: "jsx", contents: `
      import React from "react"; import { flushSync } from "react-dom"; import { createRoot } from "react-dom/client";
      import { GeneralWorkspace } from "./src/GeneralWorkspace.jsx"; import ContinueBox from "./src/ContinueBox.jsx"; import NewSheet from "./src/NewSheet.jsx";
      import { ItemAsk } from "./src/ItemSections.jsx"; import { AgentAsk } from "./src/RunForm.jsx"; import { AssistantAi } from "./src/SwitchAi.jsx";
      import { useWords } from "./src/SuggestChips.jsx"; import { usePromptImages } from "./src/promptImages.jsx"; import { PromptBox } from "./src/AgentSummary.jsx";
      const Item = ({ start, verb }) => { const words = useWords(""), pics = usePromptImages(), [hand] = React.useState({ verb, start, items: [{ key: "fyi:1", title: "October close" }] });
        return <ItemAsk ask={{ key: "fyi:1", title: "October close" }} hand={hand} draft={{ words, pics }} />; };
      const Meta = () => { const words = useWords(""), pics = usePromptImages(); return <PromptBox words={words} pics={pics} onSend={() => {}} extra={<AssistantAi />} />; };
      const BOX = { chat: (p) => <GeneralWorkspace chat {...p} />, next: (p) => <ContinueBox inline {...p} />, item: Item, ask: (p) => <AgentAsk {...p} />, meta: Meta, fresh: (p) => <NewSheet open inline {...p} /> };
      export const mount = (k, p = {}) => { const B = BOX[k], el = document.createElement("div"); document.body.append(el); const root = createRoot(el);
        flushSync(() => root.render(<B {...p} />)); return { el, end: () => { root.unmount(); el.remove(); } }; };` },
      bundle: true, write: false, format: "esm", jsx: "automatic", platform: "browser", logLevel: "silent", plugins: [AXIOS], define: { "process.env.NODE_ENV": '"production"', "import.meta.env": '{"BASE_URL":"/"}' },
      loader: { ".css": "empty", ".png": "empty", ".svg": "empty", ".jpg": "empty", ".woff2": "empty", ".json": "json" } });
    const f = join(ownTemp("tq-picker-"), "page.mjs"); writeFileSync(f, out.outputFiles[0].text);
    return import(pathToFileURL(f).href);
  } finally { clearInterval(hold); }
})());

const wait = (ms) => new Promise((r) => setTimeout(r, ms)), until = async (f) => { for (let i = 0; i < 300 && !f(); i++) await wait(10); return f(); };
const pill = (v) => v.el.querySelector("[data-tq-one-box] [data-tq-switch-ai]");
const offered = () => [...document.querySelectorAll("[data-tq-switch-option]")].map((e) => e.dataset.tqSwitchOption);
const choose = async (v, k) => { assert.ok(await until(() => pill(v) && !pill(v).disabled), "the picker is in the box"); pill(v).click();
  assert.ok(await until(() => offered().includes(k)), `${k} is offered: ${offered()}`); const all = offered(); document.querySelector(`[data-tq-switch-option="${k}"]`).click(); await wait(60); return all; };
const type = async (v, text) => { const box = v.el.querySelector("textarea.tq-aui-input"); Object.getOwnPropertyDescriptor(window.HTMLTextAreaElement.prototype, "value").set.call(box, text);
  box.dispatchEvent(new window.Event("input", { bubbles: true })); await wait(30); };
const posted = async (re) => { await until(() => globalThis.__POSTS.some(([u]) => re.test(u))); return globalThis.__POSTS.find(([u]) => re.test(u))?.[1]; };
const inBox = async (k, props, f) => { const { mount } = await page(); globalThis.__POSTS = []; localStorage.clear(); const v = mount(k, props);
  try { await f(v); } finally { v.end(); document.querySelectorAll(".MuiPopover-root").forEach((e) => e.remove()); } };
const TASK = { TaskId: 7, Kind: "general", Status: "open", Title: "October close" };

test("a task's chat hands the task to the AI picked beside the mic, and his next line names none to put back", () => inBox("chat", { task: TASK }, async (v) => {
  await choose(v, "cli:codex/gpt-6.2");
  assert.deepEqual(await posted(/\/tasks\/7\/continue-work$/), { pick: "cli:codex", model: "gpt-6.2" });
  await type(v, "And tell Gail"); v.el.querySelector("textarea.tq-aui-input").dispatchEvent(new window.KeyboardEvent("keydown", { key: "Enter", bubbles: true, cancelable: true }));
  const line = await posted(/assistant\/messages$/); assert.equal(line.text, "And tell Gail"); assert.ok(!("pick" in line) && !("model" in line), "the task's AI is the task's, never the line's");
}));

test("picked while its agent works, the box names the AI his next prompt goes to", async () => {
  const { taskAi, switchChoices } = await import("../src/brainOptions.js"), term = { pick: "cli:claude", model: "opus", next_ai: { pick: "cli:codex", model: "gpt-6.2" } };
  const ai = taskAi({ task: TASK, term, agents: { agentsRead: true, generalBrains: [{ pick: "cli:claude", label: "Claude Code" }, { pick: "cli:codex", label: "Codex CLI" }] } });
  assert.deepEqual([ai.current, ai.model, ai.later, switchChoices(ai).said], ["cli:codex", "gpt-6.2", true, "Codex CLI · gpt-6.2"]);
  assert.equal(taskAi({ task: TASK, term: { ...term, next_ai: null } }).later, false);
});

test("Continue goes on with the AI picked in its box; a swarm's offers what can lead one", async () => {
  await inBox("next", { task: TASK }, async (v) => { await choose(v, "connector:7/"); v.el.querySelector(".tq-aui-send").click();
    const b = await posted(/continue-work$/); assert.deepEqual([b.pick, b.model], ["connector:7", null]); });
  await inBox("next", { task: { ...TASK, SwarmPick: "cli:claude" } }, async (v) => { const all = await choose(v, "cli:codex/gpt-6.2"); assert.ok(!all.some((k) => k.startsWith("connector:")), String(all));
    v.el.querySelector(".tq-aui-send").click(); assert.equal((await posted(/continue-work$/)).pick, "cli:codex"); });
});

test("an item's Send to agent and the agent box start on the AI picked", async () => {
  for (const verb of ["regular_agent", "coding_agent"]) { const got = [];
    await inBox("item", { verb, start: async (o) => got.push(o) }, async (v) => { await choose(v, "cli:codex/gpt-6.2"); await type(v, "Total it"); v.el.querySelector(".tq-aui-send").click(); await until(() => got.length); });
    assert.deepEqual([got[0].verb, got[0].pick, got[0].model], [verb, "cli:codex", "gpt-6.2"]); }
  for (const coding of [false, true]) { const got = [];
    await inBox("ask", { coding, onStart: async (o) => got.push(o) }, async (v) => { await choose(v, "cli:codex/gpt-6.2"); await type(v, "Total it"); await until(() => !v.el.querySelector("[data-tq-agent-start]")?.disabled);
      v.el.querySelector("[data-tq-agent-start]").click(); await until(() => got.length); });
    assert.deepEqual([got[0].pick, got[0].model], ["cli:codex", "gpt-6.2"]); }
});

test("MetaChat's box changes the AI that answers him", () => inBox("meta", {}, async (v) => {
  await choose(v, "cli:codex/gpt-6.2"); assert.deepEqual(await posted(/concierge\/ai$/), { pick: "cli:codex", model: "gpt-6.2" }); }));

test("New starts a swarm led by the AI picked in its box, what he asked of it kept", () => inBox("fresh", {}, async (v) => {
  await type(v, "Plan the October close"); const press = (t) => [...v.el.querySelectorAll("button")].find((b) => t.test(b.textContent));
  assert.ok(await until(() => press(/Agent Swarms/)), "the swarm's choice"); press(/Agent Swarms/).click();
  const vision = await until(() => [...v.el.querySelectorAll("textarea")].find((e) => !e.classList.contains("tq-aui-input") && !e.ariaHidden && !e.readOnly));
  Object.getOwnPropertyDescriptor(window.HTMLTextAreaElement.prototype, "value").set.call(vision, "Closed by Friday"); vision.dispatchEvent(new window.Event("input", { bubbles: true })); await wait(30);
  const all = await choose(v, "cli:codex/gpt-6.2"); assert.deepEqual([...new Set(all.map((k) => k.split("/")[0]))], ["cli:claude", "cli:codex"]);
  assert.match(pill(v).getAttribute("aria-label"), /leads this swarm/);
  assert.ok(await until(() => !v.el.querySelector(".tq-aui-send").disabled)); v.el.querySelector(".tq-aui-send").click();
  const b = await posted(/^\/api\/(start|tasks|swarm)/); assert.ok(b, JSON.stringify(globalThis.__POSTS)); const s = JSON.stringify(b);
  assert.match(s, /cli:codex/); assert.match(s, /gpt-6\.2/); assert.match(s, /Closed by Friday/); assert.doesNotMatch(s, /cli:claude/);
}));

test("New's agent box starts its agent, coding or not, on the AI picked", async () => {
  for (const how of ["terminal", "general"]) {
    await inBox("fresh", { initialKind: "agent", initialHow: how }, async (v) => {
      await type(v, "Fix the export"); await choose(v, "cli:codex/gpt-6.2"); v.el.querySelector(".tq-aui-send").click();
      const b = await posted(/\/dispatch$/); assert.deepEqual([b.kind, b.pick, b.model], [how === "general" ? "general" : undefined, "cli:codex", "gpt-6.2"]); }); }
});
