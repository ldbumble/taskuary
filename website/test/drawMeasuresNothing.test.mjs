// OPENING A TASK IS A READ AND A DRAW (the owner, 2026-12-15: "opening a task must be just a read and a draw - no per-open measuring work"; his live
// app: Next onto a chat of 1,271 rows held the page 10-14 s - every card's text box sized by script, every table measured cell by cell and every
// mail's clamp read in turn, each read a layout of the whole page). Drawn, a chat of cards with words to change, tables and mail reads no layout at
// all: the browser sizes the text boxes, and what is measured is measured as the browser lays it out (one ResizeObserver each), every box it tells
// of in one read - and a table it has fit before, at the same width, is given what it came to without measuring again. Invented people
import test from "node:test";
import assert from "node:assert/strict";
import { mkdtempSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";
import { pathToFileURL } from "node:url";

let P_;
const page = () => (P_ ||= (async () => {
  const { JSDOM, VirtualConsole } = await import("jsdom");
  const { window } = new JSDOM("<!doctype html><html><body></body></html>", { pretendToBeVisual: true, url: "http://localhost/", virtualConsole: new VirtualConsole() });
  for (const k of ["window", "document", "HTMLElement", "HTMLTextAreaElement", "Element", "Node", "Event", "Range", "getComputedStyle", "requestAnimationFrame", "cancelAnimationFrame", "localStorage", "matchMedia", "location"]) {
    if (k in window) globalThis[k] = typeof window[k] === "function" && /^[a-z]/.test(k) ? window[k].bind(window) : window[k];
  }
  globalThis.IS_REACT_ACT_ENVIRONMENT = false; globalThis.WebSocket = class { addEventListener() {} removeEventListener() {} send() {} close() {} };   // ...the live feed the chat opens on import, kept off the network
  // ...THE LAYOUT READS, COUNTED: what makes a browser lay the page out to answer
  const reads = { n: 0 }, count = (o, k) => { const d = Object.getOwnPropertyDescriptor(o, k);
    Object.defineProperty(o, k, d.get ? { ...d, get() { reads.n += 1; return d.get.call(this); } } : { ...d, value(...a) { reads.n += 1; return d.value.apply(this, a); } }); };
  [[window.Element.prototype, "getBoundingClientRect"], [window.Element.prototype, "clientWidth"], [window.Element.prototype, "clientHeight"], [window.Element.prototype, "scrollHeight"],
    [window.HTMLElement.prototype, "offsetWidth"], [window.HTMLElement.prototype, "innerText"]].forEach(([o, k]) => { if (Object.getOwnPropertyDescriptor(o, k)) count(o, k); });
  if (!Object.getOwnPropertyDescriptor(window.HTMLElement.prototype, "innerText")) {
    Object.defineProperty(window.HTMLElement.prototype, "innerText", { configurable: true, get() { reads.n += 1; return this.textContent; } });
  }
  const gcs = globalThis.getComputedStyle; globalThis.getComputedStyle = window.getComputedStyle = (...a) => { reads.n += 1; return gcs(...a); };
  // ...the browser's own watcher: told of each box once it is laid out - here, when the test says so
  const watchers = [];
  globalThis.ResizeObserver = window.ResizeObserver = class { constructor(f) { this.f = f; this.on = new Set(); watchers.push(this); } observe(e) { this.on.add(e); } unobserve(e) { this.on.delete(e); } disconnect() { this.on.clear(); } };
  const laidOut = () => watchers.forEach((w) => w.on.size && w.f([...w.on].map((target) => ({ target, borderBoxSize: [{ blockSize: 40 }] }))));
  const { build } = await import("esbuild");
  const out = await build({ stdin: { resolveDir: new URL("..", import.meta.url).pathname.replace(/^\/([A-Za-z]:)/, "$1"), loader: "jsx", contents: `
    import React from "react"; import { flushSync } from "react-dom"; import { createRoot } from "react-dom/client";
    import { DraftField } from "./src/ui.jsx"; import { FitTable } from "./src/md.jsx"; import { ArrivedWords } from "./src/GeneralWorkspace.jsx";
    const POST = "Week 3: what we learned rolling out expense approvals.\\n\\n1. The approval flow mattered more than the price.\\n#finance";
    const rows = [["Vendor", "Owner", "Cost", "Next step"], ["Payworth", "Erin Blake", "$1,204", "Ask for last year's rate before the notice window closes"],
      ["Trainly", "Gail Moreno", "$310", "Renew for twelve seats"]];
    const Table = () => <FitTable><tbody>{rows.map((r, i) => <tr key={i}>{r.map((c, j) => <td key={j}>{c}</td>)}</tr>)}</tbody></FitTable>;
    const Chat = ({ n }) => <div>{Array.from({ length: n }, (_, i) => <div key={i}>
      {i % 5 === 0 && <DraftField value={POST} onChange={() => {}} whole inputProps={{ style: { fontSize: 13, lineHeight: 1.5 } }} />}
      {i % 10 === 3 && <Table />}
      <ArrivedWords words={"Ray wrote back about the March offsite bus: forty seats and the earlier pickup. ".repeat(3)} /></div>)}</div>;
    export const draw = (n) => { const el = document.createElement("div"); document.body.append(el); const root = createRoot(el); flushSync(() => root.render(<Chat n={n} />));
      return () => { root.unmount(); el.remove(); }; };` },
    bundle: true, write: false, format: "esm", jsx: "automatic", platform: "browser", logLevel: "silent", define: { "process.env.NODE_ENV": '"production"' },
    loader: { ".css": "empty", ".png": "empty", ".svg": "empty", ".jpg": "empty", ".woff2": "empty", ".mp3": "empty", ".json": "json" } });
  const f = join(mkdtempSync(join(tmpdir(), "tq-draw-")), "page.mjs"); writeFileSync(f, out.outputFiles[0].text);
  return { ...(await import(pathToFileURL(f).href)), reads, laidOut };
})());
const settle = () => new Promise((r) => setTimeout(r, 0));

test("a long chat of cards, tables and mail is drawn without one layout read; laid out, each box is read once", async () => {
  const P = await page();
  P.reads.n = 0; const gone = P.draw(200); await settle();
  assert.equal(P.reads.n, 0, "drawn: nothing measured - the text boxes sized by the browser, the tables and the clamps not yet laid out");
  P.laidOut(); await settle();
  const once = P.reads.n;
  assert.ok(once > 0 && once < 2000, `laid out: each table and each mail read where the browser told of it (${once} reads)`);
  gone();
  // ...and the same tables drawn again at the same width (the task opened again) are given what they came to: no cell measured
  P.reads.n = 0; const again = P.draw(200); await settle(); P.laidOut(); await settle();
  assert.ok(P.reads.n < once, `opened again, its tables kept: ${P.reads.n} reads, against ${once}`);
  again();
});
