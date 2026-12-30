// A CHANGE TO PROSE IS ITS NEW WORDS WHOLE, A CHANGED SENTENCE QUIETLY TINTED, THE WORDS BEFORE A PRESS AWAY (the owner, 2026-12-11, of a routine's
// change card drawn as a word diff: "It's hard to show exactly what changed. You made it like a diff, but that's only for code..."). The real
// card (ReviewDecision -> Artifact.Change) in jsdom: his box holds the new text whole, only its changed and added sentences are tinted, one line
// says what changed, "Show before" opens the old words under it (nothing above moves), and his edit is what the press sends. Invented people.
import test from "node:test";
import assert from "node:assert/strict";
import { writeFileSync } from "node:fs";
import { join } from "node:path";
import { pathToFileURL } from "node:url";
import { ownTemp } from "../browser/tempdirs.mjs";

const AXIOS = { name: "axios", setup(b) { b.onResolve({ filter: /^axios$/ }, () => ({ path: "axios", namespace: "stub" }));
  b.onLoad({ filter: /.*/, namespace: "stub" }, () => ({ loader: "js", contents: `const read = async (u) => ({ data: (/\\/signature$/.test(u) && globalThis.__SIGN) || {} });
    const post = async (u, body) => { if (/\\/decide$/.test(u)) globalThis.__PRESSED.push([u, body]); return { data: { ok: true, status: "approved" } }; };
    const a = { get: read, post, put: read, delete: read, interceptors: { request: { use() {} }, response: { use() {} } }, defaults: { headers: { common: {} } }, create: () => a };
    export default a;` })); } };
let P_;
const page = () => (P_ ||= (async () => {
  const { JSDOM, VirtualConsole } = await import("jsdom");
  const { window } = new JSDOM("<!doctype html><html><body></body></html>", { pretendToBeVisual: true, url: "http://localhost/", virtualConsole: new VirtualConsole() });
  for (const k of ["window", "document", "navigator", "HTMLElement", "Element", "Node", "SVGElement", "MutationObserver", "getComputedStyle", "requestAnimationFrame",
    "cancelAnimationFrame", "DOMParser", "HTMLCanvasElement", "Image", "Blob", "localStorage", "sessionStorage", "matchMedia"]) {
    try { globalThis[k] = k in window && typeof window[k] === "function" && /^[a-z]/.test(k) ? window[k].bind(window) : window[k]; } catch { /* a getter keeps */ }
  }
  globalThis.matchMedia ||= () => ({ matches: false, addEventListener() {}, removeEventListener() {} });
  globalThis.ResizeObserver ||= class { observe() {} unobserve() {} disconnect() {} };
  globalThis.IS_REACT_ACT_ENVIRONMENT = false; globalThis.__PRESSED = [];
  const hold = setInterval(() => {}, 1000);
  try {
    const { build } = await import("esbuild");
    const out = await build({ stdin: { resolveDir: new URL("..", import.meta.url).pathname.replace(/^\/([A-Za-z]:)/, "$1"), loader: "jsx", contents: `
      import React from "react"; import { flushSync } from "react-dom"; import { createRoot } from "react-dom/client";
      import ReviewDecision from "./src/ReviewDecision.jsx";
      export const mount = (r, more = {}) => { const el = document.createElement("div"); document.body.append(el); const root = createRoot(el);
        flushSync(() => root.render(<ReviewDecision review={r} onChanged={() => {}} {...more} />));
        return { el, press: (b) => flushSync(() => b.click()), end: () => { root.unmount(); el.remove(); } }; };` },
      bundle: true, write: false, format: "esm", jsx: "automatic", platform: "browser", logLevel: "silent", plugins: [AXIOS], define: { "process.env.NODE_ENV": '"production"' },
      loader: { ".css": "empty", ".png": "empty", ".svg": "empty", ".jpg": "empty", ".woff2": "empty", ".json": "json" } });
    const f = join(ownTemp("tq-changecard-"), "page.mjs"); writeFileSync(f, out.outputFiles[0].text);
    return import(pathToFileURL(f).href);
  } finally { clearInterval(hold); }
})());
const tick = () => new Promise((ok) => setTimeout(ok, 15));

const WAS = "Write three posts a week about what Northwind learned. Each post should be long and detailed, around 300 words. Add a story. End with a question.";
const NOW = "Write three posts a week about what Northwind learned. Each post should be short, under 80 words. Use no hashtags. End with a question.";
let id = 40;   // ...each card its own: his held edit is kept by its review (rule 11)
const change = (more = {}) => ({ ReviewId: ++id, TaskId: 7, Kind: "action", Status: "pending", CreatedAt: "2026-12-11 09:00:00",
  DraftText: JSON.stringify({ action: "repair_workflow", source_id: 3, title: "Social post drafts", why: "Make future posts short", flow: [], was: [], rows: [],
    texts: [{ key: "flow.s1.prompt", label: "The routine will say", was: WAS, now: NOW }] }), ...more });

test("a routine's change: the new words whole in his box, its changed and added sentences tinted, nothing struck through", async () => {
  const { mount } = await page(), c = mount(change()); await tick();
  try {
    const box = c.el.querySelector("[data-tq-change-box]");
    assert.equal(box.value, NOW, "the new text whole, as it will read"); assert.equal(box.readOnly, false, "his to change");
    assert.deepEqual([...c.el.querySelectorAll("[data-tq-change] mark[data-tq-tint]")].map((m) => m.textContent), ["Each post should be short, under 80 words.", "Use no hashtags."]);
    assert.equal(c.el.querySelectorAll("del, ins, [data-tq-removed-at]").length, 0, "nothing struck through, nothing removed mixed in");
    assert.doesNotMatch(c.el.querySelector("[data-tq-change]").textContent, /Add a story|long and detailed/, "a removed sentence is only in the words before");
    assert.equal(c.el.querySelector("[data-tq-change-count]").textContent, "1 sentence changed, 1 added, 1 removed");
  } finally { c.end(); }
});

test("Show before opens the old words whole, read only, under the line - nothing above it moves - and folds them again", async () => {
  const { mount } = await page(), c = mount(change()); await tick();
  try {
    const field = c.el.querySelector("[data-tq-change]"), above = [...field.children].slice(0, 3), toggle = c.el.querySelector("[data-tq-change-before]");
    assert.equal(c.el.querySelector("[data-tq-change-was]"), null, "folded by default");
    assert.equal(toggle.getAttribute("aria-expanded"), "false"); assert.equal(toggle.textContent, "Show before");
    c.press(toggle); await tick();
    const was = c.el.querySelector("[data-tq-change-was]");
    assert.equal(was.textContent, WAS, "the old text whole");
    assert.equal(was.querySelector("textarea, input, [contenteditable]"), null, "read only");
    assert.deepEqual([...was.querySelectorAll("mark[data-tq-tint]")].map((m) => m.textContent), ["Each post should be long and detailed, around 300 words.", "Add a story."]);
    assert.deepEqual([...field.children].slice(0, 3), above, "what stood above stands where it stood"); assert.equal(field.lastElementChild, was, "it grows downward");
    assert.equal(toggle.textContent, "Hide before");
    c.press(toggle); await tick();
    assert.equal(c.el.querySelector("[data-tq-change-was]"), null);
  } finally { c.end(); }
});

test("his edit is what the press sends, and the tint follows his words", async () => {
  const { mount } = await page(), c = mount(change()); await tick();
  try {
    const box = c.el.querySelector("[data-tq-change-box]"), mine = `${NOW} Sign each post Alex.`;
    Object.getOwnPropertyDescriptor(window.HTMLTextAreaElement.prototype, "value").set.call(box, mine);
    box.dispatchEvent(new window.Event("input", { bubbles: true })); await tick();
    assert.equal(c.el.querySelector("[data-tq-change-box]").value, mine);
    assert.equal(c.el.querySelector("[data-tq-change-count]").textContent, "1 sentence changed, 2 added, 1 removed");
    const go = [...c.el.querySelectorAll("button[data-tq-press]")].find((b) => /Approve/.test(b.textContent));
    assert.ok(go, "its press"); globalThis.__PRESSED.length = 0;
    c.press(go); await tick();
    assert.equal(globalThis.__PRESSED.length, 1);
    assert.match(JSON.stringify(globalThis.__PRESSED[0][1]), /Sign each post Alex\./, "his words went");
  } finally { c.end(); }
});

test("settled, every part stays - the box read only, its tints, the line and Show before", async () => {
  const { mount } = await page(), r = change(), done = { ...r, Status: "approved", DecidedAt: "2026-12-11 09:05:00", DecidedBy: "owner",
    FinalText: JSON.stringify({ ...JSON.parse(r.DraftText), result: { said: "Saved" } }) };
  const c = mount(done); await tick();
  try {
    assert.equal(c.el.querySelector("[data-tq-change-box]").readOnly, true);
    assert.equal(c.el.querySelectorAll("[data-tq-change] mark[data-tq-tint]").length, 2);
    assert.ok(c.el.querySelector("[data-tq-change-count]")); assert.ok(c.el.querySelector("[data-tq-change-before]"));
  } finally { c.end(); }
});

test("identical words say No change and tint nothing", async () => {
  const { mount } = await page(), r = change(), p = JSON.parse(r.DraftText);
  p.texts[0].now = `${WAS}\n`;
  const c = mount({ ...r, DraftText: JSON.stringify(p) }); await tick();
  try {
    assert.equal(c.el.querySelector("[data-tq-change-count]").textContent, "No change");
    assert.equal(c.el.querySelectorAll("[data-tq-change] mark[data-tq-tint]").length, 0);
  } finally { c.end(); }
});

// ...A QUERY KEEPS ITS LINE DIFF, AND A LONG TEXT FOLDS BY THE ONE RULE (codeBox.FOLD), its tints on the lines shown, a click opening the box whole
test("a report's query is read in lines; a long instruction folds, tinted, and opens whole into his box", async () => {
  const { mount } = await page();
  const q = mount({ ...change(), DraftText: JSON.stringify({ action: "repair_workflow", source_id: 4, title: "Headcount by site", why: "Only active staff", flow: [], was: [], rows: [],
    texts: [{ key: "query", label: "Query", was: "SELECT site, count(*)\nFROM staff\nGROUP BY site", now: "SELECT site, count(*)\nFROM staff\nWHERE active = 1\nGROUP BY site" }] }) });
  await tick();
  try {
    assert.equal(q.el.querySelector("[data-tq-change-count]").textContent, "1 line added");
    assert.deepEqual([...q.el.querySelectorAll("[data-tq-change] mark[data-tq-tint]")].map((m) => m.textContent), ["WHERE active = 1"]);
  } finally { q.end(); }
  const long = Array.from({ length: 30 }, (_, i) => `Step ${i + 1} of the routine is plain.`).join("\n");
  const c = mount({ ...change(), DraftText: JSON.stringify({ action: "repair_workflow", source_id: 5, title: "Long routine", why: "One step more", flow: [], was: [], rows: [],
    texts: [{ key: "flow.s1.prompt", label: "The routine will say", was: long, now: `${long}\nStep 31 sends the summary.` }] }) });
  await tick();
  try {
    const folded = c.el.querySelector("[data-tq-change-text][data-tq-folded]");
    assert.ok(folded, "folded by the one rule"); assert.equal(c.el.querySelector("[data-tq-change-box]"), null);
    assert.deepEqual([...folded.querySelectorAll("mark[data-tq-tint]")].map((m) => m.textContent), ["Step 31 sends the summary."]);
    c.press(folded); await tick();
    assert.ok(c.el.querySelector("[data-tq-change-box]"), "a click opens his box, whole");
    assert.equal(c.el.querySelector("[data-tq-change-count]").textContent, "1 sentence added");
  } finally { c.end(); }
});

test("an email's signature stands in its box as it is sent: his typing leaves it be, a press on it opens it as text to change or take out, and what the box says is what goes", async () => {
  const sign = "Alex Doyle\nalex@northwind.example\nDrafted with Pip, my Taskuary AI assistant"; globalThis.__SIGN = { on: true, default: sign, mailboxes: [], animated_email: true };
  const { mount } = await page(), c = mount({ ReviewId: 91, TaskId: 7, Kind: "reply", Status: "pending", Channel: "email", MessageId: 5, FromName: "Erin Blake", FromEmail: "erin@northwind.example", DraftText: "Tuesday works.", CanSend: 1, Deliver: JSON.stringify({ channel: "email", to: ["erin@northwind.example"], subject: "Re: Plans" }) });
  try {
    const box = () => c.el.querySelector("textarea[data-tq-draft]"), art = () => c.el.querySelector("[data-tq-mail-signature]"), send = () => [...c.el.querySelectorAll("button")].find((b) => /^Send/.test(b.textContent.trim()));
    const type = (v) => { Object.getOwnPropertyDescriptor(window.HTMLTextAreaElement.prototype, "value").set.call(box(), v); box().dispatchEvent(new window.Event("input", { bubbles: true })); };
    for (let i = 0; i < 60 && !art(); i++) await tick();
    assert.ok(art() && box().closest("[data-tq-draft-box]").contains(art())); assert.equal(box().value, "Tuesday works."); assert.doesNotMatch(c.el.textContent, /Use plain text|Remove signature|Add signature/);
    box().focus(); type("Wednesday works."); await tick(); assert.equal(box().value, "Wednesday works."); assert.ok(art(), "typing leaves it where it is");
    const link = art().querySelector('a[href="https://taskuary.com"]'); link.addEventListener("click", (e) => e.preventDefault()); c.press(link); await tick(); assert.ok(art(), "its link is a link, and opens nothing here");
    c.press(art()); for (let i = 0; i < 20 && art(); i++) await tick(); assert.equal(box().value, `Wednesday works.\n\n${sign}`);
    type("Wednesday works."); await tick(); box().dispatchEvent(new window.FocusEvent("focusout", { bubbles: true })); await tick(); assert.ok(!art(), "taken out, it stays out"); assert.equal(box().value, "Wednesday works.");
    globalThis.__PRESSED.length = 0; c.press(send()); for (let i = 0; i < 40 && !globalThis.__PRESSED.length; i++) await tick();
    const [, body] = globalThis.__PRESSED[0]; assert.equal(body.final_text, "Wednesday works."); assert.ok(!body.signature_art);
  } finally { c.end(); globalThis.__SIGN = null; }
});
