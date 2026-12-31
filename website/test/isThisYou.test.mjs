// IS THIS YOU? (the owner, 2026-12-24: "maybe we can combine all the 3 different steps in the "is this you?" that I agree with"): one page of what
// the mail says about him, with one button - Looks right, or his tasks while any of it is still being written. What he typed is his.
import test, { after } from "node:test";
import assert from "node:assert/strict";
import { build } from "esbuild";
import { JSDOM, VirtualConsole } from "jsdom";
import { writeFileSync } from "node:fs";
import { join } from "node:path";
import { pathToFileURL } from "node:url";
import { ownTemp } from "../browser/tempdirs.mjs";
import { textsUnder, typed, under, writing } from "../src/aboutWork.js";

const READY = (text) => ({ state: "ready", why: "", text }), RUN = { state: "running", why: "", text: "" };
const YOU = { name: "Alex Doyle", role: "Finance systems lead", org: "Northwind", signature: "Alex Doyle\nNorthwind", systems: ["Workday"] };
const DRAFTS = { job: READY("- Runs the finance systems"), workstreams: READY(JSON.stringify([{ slug: "close", name: "Month-end close", about: "The close", section: "- a long section" }])),
  style: READY("- Short"), soul: READY("- Answers first") };
const DONE = { ...YOU, offered: ["Workday", "Payworth"], reading: { state: "ready", why: "" }, drafts: DRAFTS };

test("what came back goes under what he typed, and only what he typed is sent on", () => {
  const his = new Set(["role"]);
  assert.deepEqual(under({ ...YOU, name: "", role: "Payroll lead" }, YOU, his), { ...YOU, role: "Payroll lead" });
  assert.deepEqual(typed({ ...YOU, role: "Payroll lead" }, his), { role: "Payroll lead" });
  assert.equal(textsUnder({ job: "- mine" }, DRAFTS, { job: true }).job, "- mine"); assert.equal(textsUnder({ job: "- mine" }, DRAFTS, {}).job, "- Runs the finance systems");
  assert.equal(writing({ ...DONE, reading: RUN }), true); assert.equal(writing({ ...DONE, drafts: { ...DRAFTS, soul: RUN } }), true); assert.equal(writing(DONE), false);
});

// the page itself, over a server of its own: what each press sent
let Page, row, ends;
const load = async () => {
  if (Page) return;
  const { window } = new JSDOM("<!doctype html><html><body><main></main></body></html>", { pretendToBeVisual: true, url: "http://localhost/", virtualConsole: new VirtualConsole() });
  for (const k of ["window", "document", "navigator", "HTMLElement", "Element", "Node", "Event", "CustomEvent", "MutationObserver", "getComputedStyle", "localStorage", "requestAnimationFrame", "cancelAnimationFrame"])
    Object.defineProperty(globalThis, k, { configurable: true, writable: true, value: /^[a-z]/.test(k) && typeof window[k] === "function" ? window[k].bind(window) : window[k] });
  globalThis.window.matchMedia ||= () => ({ matches: false, addEventListener() {}, removeEventListener() {} });
  globalThis.WebSocket = globalThis.EventSource = class { addEventListener() {} close() {} send() {} };
  // ...React's act opens a message port per beat in a bundle and closes none: each one holds Node open, and `npm test` never ends
  globalThis.MessageChannel = class { port1 = {}; port2 = { postMessage: () => setImmediate(() => this.port1.onmessage?.({})) }; };
  const out = await build({ stdin: { loader: "jsx", resolveDir: process.cwd(), contents: `
    import React from "react"; import { createRoot } from "react-dom/client"; import { act } from "react";
    import About from "./src/FirstRunAbout.jsx"; import api from "./src/api"; import { press, useRowVerbs } from "./src/actionRow.js";
    const Row = ({ seen }) => { seen(useRowVerbs().list); return null; };
    export { act, api, press }; export const draw = (el, props, seen) => { const root = createRoot(el); act(() => root.render(<><About {...props} /><Row seen={seen} /></>)); return () => act(() => root.unmount()); };` },
    bundle: true, write: false, format: "esm", platform: "node", loader: { ".css": "empty", ".svg": "dataurl", ".png": "dataurl", ".woff2": "empty" },
    define: { "process.env.NODE_ENV": '"test"', "import.meta.env": "{}" }, banner: { js: 'import { createRequire } from "node:module"; const require = createRequire(process.cwd() + "/x.js");' } });
  const f = join(ownTemp("tq-you-"), "page.mjs"); writeFileSync(f, out.outputFiles[0].text);
  globalThis.IS_REACT_ACT_ENVIRONMENT = true; Page = await import(pathToFileURL(f));
};
after(() => { const e = ends; ends = null; e?.(); globalThis.window?.close(); });      // ...the page's own clock holds it open too
const beat = (ms = 20) => Page.act(() => new Promise((r) => setTimeout(r, ms)));
const open = async (data, props = {}) => {
  await load();
  ends?.(); const sent = [], box = document.querySelector("main"); box.innerHTML = "";
  Page.api.post = async (url, body) => { sent.push([url.split("first-run/")[1], body]); return { data: url.endsWith("/read") ? data : {} }; };
  Page.api.get = async () => ({ data });
  ends = Page.draw(box, { sources: [{ address: "alex@northwind.example" }], onBack() {}, onSource() {}, onSaved: () => sent.push("saved"), onLeave: () => sent.push("left"), ...props }, (l) => { row = l; });
  await beat();
  const next = () => row.find((v) => v.id === "about:next");
  const type = (el, v) => Page.act(async () => { Object.getOwnPropertyDescriptor(Object.getPrototypeOf(el), "value").set.call(el, v); el.dispatchEvent(new window.Event("input", { bubbles: true })); });
  const draw = () => { const e = ends; ends = null; e?.(); };
  return { box, sent, next, type, gone: draw, press: () => Page.act(async () => { await Page.press("about:next"); }) };
};

test("read: every answer on the one page, and one press keeps it all", async () => {
  const p = await open(DONE);
  assert.deepEqual(p.sent, [["about/read", {}]], "opening it is one read, begun by the server");
  assert.equal(p.box.querySelector("#tq-you-role").value, "Finance systems lead"); assert.match(p.box.textContent, /Read from alex@northwind\.example/);
  for (const words of ["Runs the finance systems", "Short", "Answers first"]) assert.ok(p.box.textContent.includes(words), words);
  assert.ok(p.box.querySelector('[data-tq-workstream-row="close"]')); assert.ok(!p.box.textContent.includes("a long section"), "what he works on is a line each here");
  const click = (l) => Page.act(async () => p.box.querySelector(`[aria-label="${l}"]`).click());
  await click("Edit: How you write"); assert.equal(p.box.querySelector('textarea[aria-label="How you write"]').value, "- Short"); await click("Done editing: How you write");
  assert.equal(p.box.querySelector('textarea[aria-label="How you write"]'), null);
  assert.equal(p.next().label, "Looks right"); assert.equal(row.filter((v) => v.tone === "p").length, 1);
  await p.type(p.box.querySelector("#tq-you-role"), "Payroll lead"); await p.press();
  const last = p.sent.find(([u]) => u === "about")[1];
  assert.deepEqual([last.role, last.name], ["Payroll lead", "Alex Doyle"]);
  assert.ok(!Object.hasOwn(last, "job"), "an unchanged draft is omitted");
  assert.equal(p.sent.at(-1), "saved");
});

test("agent credit is opt-in, editable and saved once with the confirmed signature", async () => {
  const p = await open(DONE);
  const click = (label) => Page.act(async () => [...p.box.querySelectorAll("button,[role=button]")].find((b) => b.textContent.trim() === label).click());
  const field = () => p.box.querySelector("#tq-you-signature"), kept = () => p.box.querySelector("[data-saved-animation]");
  assert.ok(field() && !kept(), "the box he types in, and no second one");
  await click("Add your agent to it");
  assert.equal(field(), null, "the editor has his details: the box is not drawn over it");
  await click("Echo");
  assert.match(p.box.querySelector("[data-tq-signature-preview]").textContent, /Drafted with Echo/);
  assert.deepEqual([...p.box.querySelectorAll('[data-agent-editor] a')].map((a) => [a.textContent, a.getAttribute("href")]), [["Taskuary", "https://taskuary.com"]], "the one word, and nothing else, is a link");
  assert.match(p.box.querySelector('[data-agent-editor] table').textContent, /Drafted with Echo/);
  await click("Cancel");
  assert.equal(field().value, YOU.signature);
  await click("Add your agent to it");
  await click("Use signature");
  assert.match(kept().textContent, /Drafted with Pip, my Taskuary AI assistant/);
  assert.equal(field(), null, "one signature on the screen, never the same lines twice (2026-12-31)");
  await click("Edit signature");
  await click("Agent first");
  await click("Fig");
  await click("Use signature");
  await p.press();
  assert.equal(p.sent.find(([u]) => u === "about")[1].signature, "Prepared by Fig · Taskuary AI assistant\n" + YOU.signature);
  const q = await open({ ...DONE, signature: YOU.signature + "\nDrafted with Miso, my Taskuary AI assistant" });
  await Page.act(async () => [...q.box.querySelectorAll("button")].find((x) => x.textContent.trim() === "Remove Miso").click());
  assert.equal(q.box.querySelector("#tq-you-signature").value, YOU.signature, "his own again, to type in");
});

test("an agent alone is a usable signature with no blank lines or duplicate credits", async () => {
  const p = await open({ ...DONE, name: "", role: "", org: "", signature: "" });
  const click = (label) => Page.act(async () => [...p.box.querySelectorAll("button,[role=button]")].find((b) => b.textContent.trim() === label).click());
  await click("Add your agent to it");
  await click("Miso");
  await click("Use signature");
  assert.ok(p.box.querySelector("[data-saved-animation] img"));
  assert.match(p.box.querySelector("[data-saved-animation]").textContent, /Miso/);
  await click("Edit signature");
  await click("Agent first");
  await click("Use signature");
  const reopened = await open({ ...DONE, signature: "Prepared by Miso · Taskuary AI assistant" });
  assert.match(reopened.box.querySelector("[data-saved-animation]").textContent, /Miso/);
});

test("personal details appear in both previews and survive applying and reopening", async () => {
  const p = await open({ ...DONE, signature: "" });
  const click = (label) => Page.act(async () => [...p.box.querySelectorAll("button,[role=button]")].find((b) => b.textContent.trim() === label).click());
  await click("Add your agent to it");
  const input = label => p.box.querySelector(`[data-agent-editor] input[aria-label="${label}"]`);
  const values = { "Your name": "Avery Smith", "Job title": "Designer", Company: "Studio", Email: "a@example.com", Phone: "555 111 2345", Website: "example.com" };
  for (const [label, value] of Object.entries(values)) await p.type(input(label), value);
  const plain = p.box.querySelector("[data-tq-signature-preview]");
  assert.ok(plain.hidden);
  for (const value of Object.values(values)) {
    assert.ok(plain.textContent.includes(value));
    assert.ok(p.box.querySelector("[data-agent-editor] table").textContent.includes(value));
  }
  await click("Plain text");
  assert.equal(plain.hidden, false);
  const said = plain.textContent;
  await click("Use signature");
  for (const value of Object.values(values)) assert.ok(p.box.querySelector("[data-saved-animation]").textContent.includes(value) && said.includes(value));
  await click("Edit signature");
  for (const [label, value] of Object.entries(values)) assert.equal(input(label).value, value);
});

test("leaving and confirming both send a deliberately emptied draft", async () => {
  const p = await open(DONE);
  await Page.act(async () => p.box.querySelector('[aria-label="Edit: How you write"]').click());
  await p.type(p.box.querySelector('textarea[aria-label="How you write"]'), "");
  p.gone(); await beat();
  assert.deepEqual(p.sent.slice(1), [["about/accept", { doc: "style", text: "" }]]);

  const q = await open(DONE);
  const job = q.box.querySelector('[data-tq-draft-key="job"]');
  await Page.act(async () => job.querySelector('button[aria-label^="Edit:"]').click());
  await q.type(job.querySelector("textarea"), "");
  await q.press();
  assert.equal(q.sent.find(([url]) => url === "about")[1].job, "");
});

test("still being written: his tasks are the button, only what he typed goes, and nothing is said to be his", async () => {
  const p = await open({ ...YOU, name: "", offered: [], reading: RUN, drafts: Object.fromEntries(Object.keys(DRAFTS).map((k) => [k, { state: "none", why: "", text: "" }])) });
  assert.equal(p.next().label, "Go to my tasks"); assert.equal(p.next().disabled, false);
  assert.equal(p.box.querySelectorAll('[data-tq-draft="running"]').length, 4, "each part has its place, and says it is being read");
  await p.type(p.box.querySelector("#tq-you-name"), "Alex Doyle"); await p.press();
  assert.deepEqual(p.sent.slice(1), [["about/read", { name: "Alex Doyle" }], "left"]);
});

test("a draft that failed says why, with its own way on, and the page can still be answered", async () => {
  const p = await open({ ...DONE, drafts: { ...DRAFTS, style: { state: "failed", why: "the AI is down", text: "" } } });
  assert.match(p.box.querySelector("[data-tq-draft-failed]").textContent, /the AI is down/); assert.ok(p.box.querySelector('[aria-label="Write it again: How you write"]'));
  assert.equal(p.next().label, "Looks right");
});
test("he starts typing in an empty part and the box stays his; however he leaves, what he typed is kept - and only that", async () => {
  const p = await open({ ...DONE, drafts: { ...DRAFTS, style: { state: "failed", why: "the AI is down", text: "" } } });
  const box = p.box.querySelector('textarea[aria-label="How you write"]');
  await Page.act(async () => box.focus()); await p.type(box, "I"); assert.ok(box.isConnected && document.activeElement === box, "one letter in, the same box");
  await p.type(box, "I keep it short"); await p.type(p.box.querySelector("#tq-you-org"), ""); p.gone(); await beat();
  assert.deepEqual(p.sent.slice(1), [["about/read", { org: "" }], ["about/accept", { doc: "style", text: "I keep it short" }]]);
  const q = await open(DONE); await q.press(); const n = q.sent.length; q.gone(); await beat();
  assert.equal(q.sent.length, n, "kept already: leaving sends nothing again");
});

test("not answered, the page says so, asks again by itself and still has its way back", async () => {
  await open(DONE); const post = Page.api.post, p = await open(DONE);
  p.gone(); let asked = 0; Page.api.post = async () => { asked += 1; if (asked < 2) throw new Error("Network Error"); return { data: DONE }; };
  document.querySelector("main").innerHTML = ""; ends = Page.draw(document.querySelector("main"), { onBack() {} }, (l) => { row = l; }); await beat();
  assert.match(document.querySelector('[role="alert"]').textContent, /Network Error.*Trying again/); assert.deepEqual(row.map((v) => v.id), ["about:back"]);
  await beat(3100); assert.ok(document.querySelector("#tq-you-role")); Page.api.post = post;
});
test.after(() => ends?.());
