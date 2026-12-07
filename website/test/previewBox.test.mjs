// A FILE'S PREVIEW IS ONE HEIGHT FROM ITS FIRST PAINT, AND NO TALLER THAN WHAT IT DRAWS - THE MATRIX (the owner, 2026-12-03: "All cards never
// change size from when they're rendered ever"; 2026-12-06: "all flaws fix like this and then lock"; a recorded walk, 2026-12-07: a 4-row
// workbook stood in the turn's fixed file body, most of it blank, and on another road its box grew as it loaded). Every kind of file a turn's
// frame previews (taskOutputs.PREVIEWED), its row as the server says it (outputs.row: a picture's size, the lines a table, a workbook or a page
// of words draws), short and long, through the real components: loading, loaded, and why it could not be read. Each keeps one box; one drawn
// as rows stands in its rows' room - never the turn's fixed body with a gap over one row under it. Locked: tests/contract/LOCK. Invented people.
import test from "node:test";
import assert from "node:assert/strict";
import { writeFileSync } from "node:fs";
import { join } from "node:path";
import { pathToFileURL } from "node:url";
import { ownTemp } from "../browser/tempdirs.mjs";

const AXIOS = { name: "axios", setup(b) { b.onResolve({ filter: /^axios$/ }, () => ({ path: "axios", namespace: "stub" }));
  b.onLoad({ filter: /.*/, namespace: "stub" }, () => ({ loader: "js", contents: `const read = (u, o) => globalThis.__READ(u, o);
    const a = { get: read, post: read, put: read, delete: read, interceptors: { request: { use() {} }, response: { use() {} } }, defaults: { headers: { common: {} } }, create: () => a };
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
  URL.createObjectURL ||= () => "blob:file"; URL.revokeObjectURL ||= () => {};
  globalThis.IS_REACT_ACT_ENVIRONMENT = false;
  globalThis.__READ = async () => ({ data: {} });
  const hold = setInterval(() => {}, 1000);
  try {
    const { build } = await import("esbuild");
    const out = await build({ stdin: { resolveDir: new URL("..", import.meta.url).pathname.replace(/^\/([A-Za-z]:)/, "$1"), loader: "jsx", contents: `
      import React from "react"; import { flushSync } from "react-dom"; import { createRoot } from "react-dom/client";
      import TurnFiles from "./src/TurnFiles.jsx"; import { outputRow, PREVIEWED, linesFit } from "./src/taskOutputs.js";
      export { outputRow, PREVIEWED, linesFit };
      // ...drawn: its first frame, then once every read it made has come back
      export const draw = async (f) => { const el = document.createElement("div"); document.body.append(el); const r = createRoot(el);
        flushSync(() => r.render(<TurnFiles files={[f]} />)); const first = el.innerHTML;
        for (let i = 0, was = "", same = 0; i < 60 && same < 4; i++) { await new Promise((ok) => setTimeout(ok, 5)); same = el.innerHTML === was ? same + 1 : 0; was = el.innerHTML; }
        const then = el.innerHTML; r.unmount(); el.remove(); return [first, then]; };` },
      bundle: true, write: false, format: "esm", jsx: "automatic", platform: "browser", logLevel: "silent", plugins: [AXIOS], define: { "process.env.NODE_ENV": '"production"' },
      loader: { ".css": "empty", ".png": "empty", ".svg": "empty", ".jpg": "empty", ".woff2": "empty", ".json": "json" } });
    const f = join(ownTemp("tq-previewbox-"), "page.mjs"); writeFileSync(f, out.outputFiles[0].text);
    return import(pathToFileURL(f).href);
  } finally { clearInterval(hold); }
})());

const { JSDOM } = await import("jsdom");
// ...the body of a file's frame: what stands under its name's row
const bodyOf = (html) => [...new JSDOM(`<body>${html}</body>`).window.document.querySelector(".tq-published-page").children].find((e) => !e.matches(".tq-published-row, .tq-published-list"));
// ...and the room it holds: its own (a style it carries from its row, or its lines' block), or the turn's fixed file body (publishedPages.css)
const css = (e, k) => new RegExp(`(?:^|;)\\s*${k}:\\s*([^;]+)`).exec(e?.getAttribute("style") || "")?.[1]?.trim() || "";
const roomOf = (e) => e.matches(".tq-published-media") ? `media:${e.getAttribute("data-tq-box")}` : e.matches("[data-tq-text-wait], [data-tq-text-view]") ? "text"
  : e.matches("[data-tq-natural]") ? `own:${e.getAttribute("data-tq-box") || css(e.querySelector("img"), "aspect-ratio")}` : "fixed";

// ── the files, as the server reads them: short and long ──
const ROW = 27.8, LINE = 17, TAB = 27.8;                     // a table's row, a page of words' line, a workbook's row of tabs (publishedPages.css)
const SIZES = { short: 4, long: 240 };
const cells = (n) => Array.from({ length: n }, (_, i) => (i ? [`Vendor ${i}`, String(i * 10)] : ["Vendor", "Amount"]));
const KINDS = (k) => k.PREVIEWED.flatMap((e) => {
  const f = { ...k.outputRow(7, `plans.${e}`), size: 2048 }, rows = f.preview === "sheet" || f.preview === "table", words = e === "md";
  return Object.entries(SIZES).flatMap(([size, n]) => [
    [`${e} ${size}`, { ...f, ...(rows || words ? { lines: n } : {}), ...(["picture", "video"].includes(f.preview) ? { dims: [640, 480] } : {}) }, n, 1],
    // ...a workbook of several sheets: its row of tabs is one of the lines its preview draws (outputs.lines)
    ...(f.preview === "sheet" ? [[`${e} ${size}, 3 sheets`, { ...f, lines: n + 1 }, n, 3]] : [])]);
});
const read = (f, n, sheets) => async (u, o) => (f.preview === "sheet" ? { data: { rows: cells(n), sheets: Array.from({ length: sheets }, (_, i) => `Sheet ${i + 1}`), sheet: "Sheet 1" } }
  : f.preview === "document" ? { data: { blocks: [{ heading: true, text: "Plans" }, ...Array.from({ length: n }, () => ({ text: "Erin Blake's plans." }))] } }
  : o?.responseType === "blob" ? { data: new Blob(["x"]) }
  : { data: f.preview === "table" ? cells(n).map((r) => r.join(",")).join("\n") + "\n" : Array.from({ length: n }, (_, i) => `Line ${i + 1} of Erin Blake's plans.`).join(/markdown/.test(f.content_type) ? "  \n" : "\n") });
const gone = async () => { throw Object.assign(new Error("gone"), { response: { status: 404, data: { detail: "It was moved." } } }); };
// ...a frame that fills its body whatever it holds - the browser's own viewer, a page in its frame, a document's wrapped words - keeps the fixed
// body; a kind drawn as rows is never one of them
const FIXED = new Set(["pdf", "page", "document"]);

test("every kind of file a turn previews is in the matrix, short and long", async () => {
  const k = await page(), all = KINDS(k);
  assert.ok(k.PREVIEWED.length >= 20 && k.PREVIEWED.every((e) => all.some(([name]) => name.startsWith(`${e} `))), "a kind with no row in the matrix");
});

test("every preview keeps one height: loading, loaded, and why it could not be read", async () => {
  const k = await page(), bad = [];
  for (const [name, f, n, sheets] of KINDS(k)) {
    const rooms = [];
    for (const [state, reads] of [["loads", read(f, n, sheets)], ["fails", gone]]) {
      globalThis.__READ = reads;
      const [first, then] = await k.draw(f);
      rooms.push([`${state}, first paint`, roomOf(bodyOf(first))], [`${state}, in the end`, roomOf(bodyOf(then))]);
    }
    for (const [at, room] of rooms) if (room !== rooms[0][1]) bad.push(`${name} ${at}: ${rooms[0][1]}  ->  ${room}`);
    if (/own:$/.test(rooms[0][1])) bad.push(`${name}: its body takes the size of what it loads`);
  }
  if (process.env.DUMP) console.log(bad.join("\n"));
  assert.deepEqual(bad, []);
});

test("a preview drawn as rows stands in its rows' room - no gap over one row, and a long one scrolls inside the turn's file body", async () => {
  const k = await page(), bad = [];
  for (const [name, f, n, sheets] of KINDS(k)) {
    globalThis.__READ = read(f, n, sheets);
    const body = bodyOf((await k.draw(f))[1]), room = roomOf(body);
    if (room === "fixed") { if (!FIXED.has(f.preview)) bad.push(`${name}: in the turn's fixed file body, whatever it draws`); continue; }
    if (!("lines" in f)) continue;
    const box = /^own:min\(min\(60vh, 360px\), (\d+)px\)$/.exec(room), trs = body.querySelectorAll("tr").length;
    if (!box) { bad.push(`${name}: its room is not its lines' (${room})`); continue; }
    if (f.preview !== "text" && trs !== n) bad.push(`${name}: drew ${trs} rows of ${n}`);
    // ...what it draws: its rows (and its tabs), or its lines of words
    const drawn = trs ? trs * ROW + (body.querySelector("[role=tablist]") ? TAB : 0) : n * LINE, gap = Number(box[1]) - drawn;
    if (sheets > 1 && !body.querySelector("[role=tablist]")) bad.push(`${name}: no tabs drawn`);
    if (gap < 0 || gap > ROW) bad.push(`${name}: its box is ${box[1]}px for ${Math.round(drawn)}px drawn`);
  }
  if (process.env.DUMP) console.log(bad.join("\n"));
  assert.deepEqual(bad, []);
});
