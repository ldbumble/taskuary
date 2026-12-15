// HIS PRESS IS WORKING ON ITS CARD AT ONCE, THEN ITS RESULT - THE MATRIX (locked rule 2: "working while it runs, then its result"; the owner,
// 2026-12-07: "don't leave them hanging and say one thing but do another"; 2026-12-06: "all flaws fix like this and then lock"; a recorded walk,
// 2026-12-07: a held shell step was pressed and its card read waiting, Approve lit, until the step had run - 25 s on one road). Every kind of
// card whose press runs something - a letter, an act of a connection, a post, a turn's held steps, a page step on a settled card - through its
// real component, on both roads a press comes by: pressed here (the card's own button, the answer still on its way) and pressed elsewhere (his
// phone, another screen: the server's view says its act runs). In the very render of the press the card stops reading as waiting (the one
// card state, cardView.cardState), draws that it works (a spinner, or its press reading what it is doing…) and lights no press; once answered it says what came of it and works no more.
// Locked: tests/contract/LOCK. Invented people.
import test from "node:test";
import assert from "node:assert/strict";
import { writeFileSync } from "node:fs";
import { join } from "node:path";
import { pathToFileURL } from "node:url";
import { ownTemp } from "../browser/tempdirs.mjs";

// ...the server: every press is held until the test answers it (globalThis.__ANSWER), every read answers empty
const AXIOS = { name: "axios", setup(b) { b.onResolve({ filter: /^axios$/ }, () => ({ path: "axios", namespace: "stub" }));
  b.onLoad({ filter: /.*/, namespace: "stub" }, () => ({ loader: "js", contents: `const read = async () => ({ data: {} });
    const post = (u, body) => (/\\/decide$/.test(u) ? new Promise((ok) => { globalThis.__PRESSED.push([u, body]); globalThis.__ANSWER = (data) => ok({ data }); }) : read());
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
      import ReviewDecision, { ActReview } from "./src/ReviewDecision.jsx"; import HeldSteps from "./src/HeldSteps.jsx"; import { cardOf } from "./src/actionCard.js";
      const DRAW = { card: (r) => <ReviewDecision review={r} onChanged={() => {}} />, act: (r) => <ActReview row={cardOf(r)} tid={7} onChanged={() => {}} />,
        held: (r) => <HeldSteps reviews={[r]} onChanged={() => {}} />,
        step: (r) => <ActReview row={cardOf(r)} tid={7} onChanged={() => {}} step={{ review: 99, what: "Sign in to the site", press: "done" }} /> };
      export const mount = (how, r) => { const el = document.createElement("div"); document.body.append(el); const root = createRoot(el);
        flushSync(() => root.render(DRAW[how](r)));
        return { el, press: (b) => flushSync(() => b.click()), draw: (r2) => flushSync(() => root.render(DRAW[how](r2))), end: () => { root.unmount(); el.remove(); } }; };` },
      bundle: true, write: false, format: "esm", jsx: "automatic", platform: "browser", logLevel: "silent", plugins: [AXIOS], define: { "process.env.NODE_ENV": '"production"' },
      loader: { ".css": "empty", ".png": "empty", ".svg": "empty", ".jpg": "empty", ".woff2": "empty", ".json": "json" } });
    const f = join(ownTemp("tq-pressworking-"), "page.mjs"); writeFileSync(f, out.outputFiles[0].text);
    return import(pathToFileURL(f).href);
  } finally { clearInterval(hold); }
})());

// ── every kind: [how it is drawn, its row as it waits, the press that runs it] ──
const env = (to, subject) => JSON.stringify({ channel: "email", to: [to], subject });
const action = (id, p, more = {}) => ({ ReviewId: id, TaskId: 7, Kind: "action", Status: "pending", DraftText: JSON.stringify(p), CreatedAt: "2026-12-07 09:00:00", ...more });
const POST = { action: "run_tool", type: "linkedin_post", connector_id: 3, text: "Ledger export: totals round to cents now." };
const KINDS = {
  letter: ["card", { ReviewId: 11, TaskId: 7, Kind: "reply", Status: "pending", Channel: "email", MessageId: 5, FromName: "Erin Blake", FromEmail: "erin@northwind.example",
    DraftText: "Thanks Erin - the plans are attached.", CanSend: 1, Deliver: env("erin@northwind.example", "Re: Plans") }, "[data-tq-press]"],
  act: ["card", action(15, { action: "run_tool", type: "mssql", connector_id: 3, query: "SELECT TOP 5 name FROM vendors ORDER BY name", why: "you asked for the vendors" }), "[data-tq-press]"],
  post: ["act", action(40, POST), "[data-tq-act-press]"],
  "pull request": ["card", action(42, { action: "open_pr", pr: { repo: "northwind/reports", title: "Fix the export", branch: "fix/export", base: "main" } }), "[data-tq-press]"],
  "held step": ["held", action(30, { action: "shell_act", sid: "s", command: "git push origin fix", about: "Push the fix", why: "it leaves this computer" }), "[data-tq-held-approve]"],
  // ...a post his press handed to the browser, its sign-in his step now: drawn on that settled card (locked rules 5, 10)
  "page step": ["step", action(41, POST, { Status: "approved", view: { id: 41, state: "handed", verb: "yes", words: "Handed to the agent - it is putting it up", mark: "handed", error: "", url: "",
    presses: [], waits: false, lit: false, aside: "", doubt: false, send: "", post: "handed" } }), "[data-tq-act-step]"],
};
const DONE = "2026-12-07 09:05:00";
// ...what the server answers a press with, and the row the page reads after it
const answered = () => ({ ok: true, status: "approved", result: { said: "ok" } });
const settled = (r) => ({ ...r, Status: r.Kind === "action" ? "approved" : "sent", DecidedAt: DONE, DecidedBy: "owner", FinalText: r.Kind === "action" ? JSON.stringify({ ...JSON.parse(r.DraftText), result: { said: "ok" } }) : r.DraftText,
  DeliveryClaim: null, DeliveryState: r.Kind === "action" ? null : "sent" });
// ...and his press under way from another road, as the row says it (card.state_of `pressed`)
// (a row of its own: what a card pressed here keeps for its review is that review's - sentLine.markOf)
const elsewhere = (r) => ({ ...r, ReviewId: r.ReviewId + 100, DeliveryClaim: "c1", DeliveryState: "sending" });

const cardOf = (el) => el.querySelector("[data-tq-act-state]");
const look = (el) => { const c = cardOf(el);
  return { state: c?.getAttribute("data-tq-act-state") || "", works: !!c?.querySelector('[data-tq-busy][aria-busy="true"]'),
    lit: [...(c?.querySelectorAll("button") || [])].filter((b) => !b.disabled && b.matches("[data-tq-press], [data-tq-act-press], [data-tq-act-dismiss], [data-tq-act-step], [data-tq-held-approve], [data-tq-held-dismiss]"))
      .map((b) => b.textContent.trim()) }; };
const tick = () => new Promise((ok) => setTimeout(ok, 15));
const working = (name, at, l, settledCard) => [
  ...(settledCard ? (l.state === "done" ? [] : [`${name}, ${at}: a settled card reads ${l.state}`]) : l.state === "going" ? [] : [`${name}, ${at}: the card reads "${l.state}", not going`]),
  ...(l.works ? [] : [`${name}, ${at}: nothing drawn says it is working`]), ...(l.lit.length ? [`${name}, ${at}: still lit - ${l.lit.join(", ")}`] : [])];

test("pressed here: every card is working in the render of his press, then says what came of it", async () => {
  const k = await page(), bad = [];
  for (const [name, [how, r, sel]] of Object.entries(KINDS)) {
    const m = k.mount(how, r), step = how === "step", press = [...m.el.querySelectorAll(sel)].find((b) => !b.disabled);
    try {
      if (!press) { bad.push(`${name}: no press to press (${look(m.el).state})`); continue; }
      const before = look(m.el); if (before.works || (!step && before.state !== "waiting")) bad.push(`${name}: before any press it reads ${before.state}${before.works ? ", working" : ""}`);
      globalThis.__PRESSED.length = 0; globalThis.__ANSWER = null;
      m.press(press);
      if (name === "pull request") assert.equal(m.el.querySelector("[data-tq-busy]")?.textContent.trim(), "Opening PR…");
      if (name === "post") {
        assert.ok(m.el.querySelector('[data-tq-busy][aria-busy="true"]'));
        assert.equal(m.el.querySelector('.tq-tk-bar [role="progressbar"]'), null);
      }
      bad.push(...working(name, "the render of his press", look(m.el), step));
      for (let i = 0; i < 40 && !globalThis.__ANSWER; i++) await tick();
      if (!globalThis.__ANSWER) { bad.push(`${name}: the press never reached the server`); continue; }
      bad.push(...working(name, "while its answer is on its way", look(m.el), step));
      if (name === "pull request") {
        const started = Date.now();
        while (!m.el.querySelector(".tq-busy-time") && Date.now() - started < 5000) await tick();
        assert.match(m.el.querySelector("[data-tq-busy]").textContent, /Opening PR… · \d+s/);
        assert.equal(m.el.querySelector("[data-tq-busy]").disabled, true);
      }
      globalThis.__ANSWER(answered(r)); await tick(); if (!step) m.draw(settled(r)); await tick();
      const after = look(m.el);
      if (after.works || ["waiting", "going"].includes(after.state)) bad.push(`${name}, answered: it reads ${after.state}${after.works ? ", still working" : ""}`);
      if (globalThis.__PRESSED.length !== 1) bad.push(`${name}: pressed ${globalThis.__PRESSED.length} times`);
    } finally { m.end(); }
  }
  if (process.env.DUMP) console.log(bad.join("\n"));
  assert.deepEqual(bad, []);
});

test("pressed elsewhere: a card whose act the server says runs is working where it stands, no press lit", async () => {
  const k = await page(), bad = [];
  for (const [name, [how, r]] of Object.entries(KINDS)) {
    if (how === "step") continue;                        // ...a step's press is its own review's: the card under it is settled already
    const there = elsewhere(r), m = k.mount(how, there);
    try { bad.push(...working(name, "pressed elsewhere", look(m.el), false)); m.draw(settled(there)); await tick();
      const after = look(m.el); if (after.works || ["waiting", "going"].includes(after.state)) bad.push(`${name}, settled: it reads ${after.state}${after.works ? ", still working" : ""}`);
    } finally { m.end(); }
  }
  if (process.env.DUMP) console.log(bad.join("\n"));
  assert.deepEqual(bad, []);
});
