// ONE BOX FROM THE FIRST FRAME, FOR WHAT A TURN SHOWS - THE MATRIX (the owner, 2026-12-03: "All cards never change size from when they're
// rendered ever regardless of what you press, move on etc."; 2026-12-06: "all flaws fix like this and then lock"). Every kind of view an agent
// shows (every element the catalog allows, taskuary/viewspec.json) and every kind of file a turn's frame previews (taskOutputs.PREVIEWED), drawn
// in a page through their real components in every state they stand in: its first frame (loading - a file still coming, a plot's code
// still coming, his pick not read back yet), loaded, failed to load, and opened again. Each is read as the boxes it is made of: its rows,
// and the room each body holds - fixed, or the height its row said before it loaded. A state changes only what is inside them; nothing
// grows once its content comes. A kind not in the matrix fails it. Locked: tests/contract/LOCK. Invented people.
import test from "node:test";
import assert from "node:assert/strict";
import { mkdtempSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";
import { pathToFileURL } from "node:url";
import cat from "../../taskuary/viewspec.json" with { type: "json" };

// ...a page: jsdom, the real components, and the server answering each file and view read as the state asks (globalThis.__READ)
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
      import ViewSpec from "./src/ViewSpec.jsx"; import TurnFiles from "./src/TurnFiles.jsx"; import { outputRow, PREVIEWED } from "./src/taskOutputs.js";
      export { outputRow, PREVIEWED };
      // ...drawn: its first frame, then once every read it made has come back
      export const draw = async (node) => { const el = document.createElement("div"); document.body.append(el); const r = createRoot(el);
        flushSync(() => r.render(node)); const first = el.innerHTML;
        for (let i = 0, was = "", same = 0; i < 60 && same < 4; i++) { await new Promise((ok) => setTimeout(ok, 5)); same = el.innerHTML === was ? same + 1 : 0; was = el.innerHTML; }
        const then = el.innerHTML; r.unmount(); el.remove(); return [first, then]; };
      export const view = (spec, was = null) => <ViewSpec spec={spec} taskId={7} was={was} />;
      export const files = (fs) => <TurnFiles files={fs} />;` },
      bundle: true, write: false, format: "esm", jsx: "automatic", platform: "browser", logLevel: "silent", plugins: [AXIOS], define: { "process.env.NODE_ENV": '"production"' },
      loader: { ".css": "empty", ".png": "empty", ".svg": "empty", ".jpg": "empty", ".woff2": "empty", ".json": "json" } });
    const f = join(mkdtempSync(join(tmpdir(), "tq-viewbox-")), "page.mjs"); writeFileSync(f, out.outputFiles[0].text);
    return import(pathToFileURL(f).href);
  } finally { clearInterval(hold); }
})());

// ...WHAT IT IS MADE OF (a body sized by what it loads - "own" - is a box decided only once it came, and fails): a view - each element, and the rows and held boxes in it; a file's frame - its head, and the room its body holds
const { JSDOM } = await import("jsdom");
const doc = (html) => new JSDOM(`<body>${html}</body>`).window.document;
// ...a style as written (jsdom reads no min() or aspect-ratio)
const css = (e, k) => new RegExp(`(?:^|;)\\s*${k}:\\s*([^;]+)`).exec(e?.getAttribute("style") || "")?.[1]?.trim() || "";
const BOXES = ".tq-view-plot-wait, .tq-view-plot, .tq-view-flow";
const viewRows = (html) => [...doc(html).querySelectorAll("[data-tq-view-el], .tq-view-said, [data-tq-view-said], .tq-avl-who, .tq-view-err, " + BOXES)].map((e) =>
  e.matches("[data-tq-view-el]") ? e.getAttribute("data-tq-view-el") : e.matches(BOXES) ? `box:${css(e, "height")}` : e.matches(".tq-view-said, [data-tq-view-said]") ? "said"
    : e.matches(".tq-avl-who") ? "who" : "err");
const bodyOf = (e) => {
  if (e.matches(".tq-published-row, .tq-published-list")) return "head";
  // ...a sound is its player's own row; a video, the height or the shape its row said
  if (e.matches(".tq-published-media")) { const v = e.firstElementChild;
    return `media:${e.getAttribute("data-tq-box") || "own"}${v?.tagName === e.getAttribute("data-tq-media")?.toUpperCase() || v?.matches("[data-tq-media-error]") ? "" : "?"}`; }
  if (e.matches("[data-tq-text-wait], [data-tq-text-view]")) return `text:${[...e.children].map((c) => c.tagName.toLowerCase()).join("+")}`;
  if (!e.matches("[data-tq-natural]")) return "fixed";
  const img = e.querySelector("img");
  return `natural:${e.getAttribute("data-tq-box") || css(e, "height") || (img && css(img, "aspect-ratio")) || "own"}`;
};
const frameRows = (html) => [...doc(html).querySelectorAll(".tq-published-page")].map((p) => [...p.children].map(bodyOf).join(" "));

// ── the views: every element the catalog allows, each in a view of its own ──
const TUE = "2026-12-01";
const TEAM = [{ name: "Erin Blake", ranges: [{ day: TUE, from: "14:00", to: "16:00" }] }, { name: "Gail Moreno", ranges: [{ day: TUE, from: "15:00", to: "17:00" }] },
  { name: "Ray Colton" }];
const PROPS = {
  table: { title: "Mail by month", columns: ["Month", "Mails"], rows: [["June", 4], ["July", 6]] },
  stats: { items: [{ label: "Mails", value: 12 }] },
  chart: { kind: "bar", points: [{ label: "June", value: 4 }, { label: "July", value: 6 }] },
  list: { items: ["The plans", "The invoice"] }, checklist: { items: [{ text: "Send the plans", done: true }, "Book the room"] },
  steps: { items: ["Read it", "Answer it"] }, text: { title: "In short", text: "Erin wrote **twice**." },
  grid: { cols: 2 }, badge: { text: "New" }, note: { tone: "info", text: "Nothing was sent." },
  button: { label: "Open Connections", open: "#connections" },
  slider: { label: "Seats", value: "seats", min: 0, max: 10 }, toggle: { label: "Weekends", value: "weekends" },
  select: { label: "Room", value: "room", options: ["North", "South"] }, date: { label: "From", value: "from" },
  choice: { label: "Which room?", options: ["North", "South"] },
  availability: { people: TEAM, minutes: 60 },
  plot: { title: "Mail by month", spec: { data: { values: [{ m: "June", n: 4 }, { m: "July", n: 6 }] }, height: 120, mark: "bar",
    encoding: { x: { field: "m", type: "nominal" }, y: { field: "n", type: "quantitative" } } } },
  flow: { rows: [{ source: "Payworth", target: "Paid", value: 1500 }, { source: "Paid", target: "Rent", value: 1200 }, { source: "Paid", target: "Food", value: 300 }] },
};
const specOf = (type) => ({ id: `v-${type}`, root: "a", state: { seats: 2, weekends: false, room: "North", from: TUE },
  elements: { a: { type, props: PROPS[type], ...(type === "grid" ? { children: ["b"] } : {}) }, ...(type === "grid" ? { b: { type: "badge", props: { text: "Inside" } } } : {}) } });
// ...the states, as the server answers its reads: his pick not given yet, given, the read refused
const READS = { loaded: () => ({ data: {} }), answered: (u) => ({ data: /view-answers/.test(u) ? { "v-choice": { a: "North" } } : {} }), failed: () => { throw new Error("offline"); } };

test("every view the catalog allows is in the matrix, and every kind of file a turn's frame previews", async () => {
  const k = await page();
  assert.deepEqual(Object.keys(cat.types).filter((t) => !PROPS[t]), [], "a view element with no row in the matrix");
  assert.ok(k.PREVIEWED.length >= 20, "the frame's kinds read from taskOutputs");
});

test("every view is the same boxes from its first frame - loaded, answered, failed, opened again", async () => {
  const k = await page(), bad = [];
  for (const type of Object.keys(cat.types)) {
    const want = [];
    for (const [state, read] of Object.entries(READS)) {
      globalThis.__READ = async (u) => read(u);
      const [first, then] = await k.draw(k.view(specOf(type), type === "availability" ? specOf(type) : null));
      if (!/data-tq-view-el/.test(first)) { bad.push(`${type} ${state}: not drawn`); continue; }
      for (const [at, html] of [["first frame", first], ["loaded", then]]) {
        const rows = viewRows(html).join(" ");
        if (!want.length) want.push(rows); else if (rows !== want[0]) bad.push(`${type} ${state} ${at}: ${want[0]}  ->  ${rows}`);
      }
    }
  }
  if (process.env.DUMP) console.log(bad.join("\n"));
  assert.deepEqual(bad, []);
});

// ── the files: every kind a turn's frame previews, with what its row says before it loads (its picture's size, its lines) and without ──
const BODIES = { sheet: { rows: [["Month", "Mails"], ["June", "4"]], sheets: ["Mail"], sheet: "Mail" }, document: { blocks: [{ heading: true, text: "Plans" }, { text: "Erin's plans." }] } };
const fileRead = (f) => async (u, o) => (/\.xlsx?m?$|\.xlsm$/.test(f.name) ? { data: BODIES.sheet } : /\.(docx|pptx)$/.test(f.name) ? { data: BODIES.document }
  : o?.responseType === "blob" ? { data: new Blob(["x"]) } : { data: /\.csv$/.test(f.name) ? "Month,Mails\nJune,4\n" : "# Plans\n\nErin's plans, line by line.\n" });
const rowsFor = (k) => k.PREVIEWED.flatMap((e) => {
  const f = { ...k.outputRow(7, `plans.${e}`), size: 2048 };
  return [f, ...(["picture", "video"].includes(f.preview) ? [{ ...f, dims: [640, 480] }] : []), ...(["table"].includes(f.preview) || e === "md" ? [{ ...f, lines: 3 }] : [])];
}).concat([{ ...k.outputRow(7, "plans.zip"), size: 4096 }]);

test("every file a turn shows is the same frame from its first frame - loaded, failed, opened again; and a group of them too", async () => {
  const k = await page(), bad = [];
  const sets = [...rowsFor(k).map((f) => [f]), [k.outputRow(7, "a.csv"), k.outputRow(7, "b.pdf"), k.outputRow(7, "c.png")]];
  for (const fs of sets) {
    const name = fs.map((f) => `${f.name}${f.dims ? " (sized)" : ""}${f.lines ? " (lines)" : ""}`).join(", "), want = [];
    for (const state of ["loaded", "failed", "opened again"]) {
      globalThis.__READ = state === "failed" ? async () => { throw Object.assign(new Error("gone"), { response: { status: 404, data: { detail: "It was moved." } } }); } : fileRead(fs[0]);
      const [first, then] = await k.draw(k.files(fs));
      for (const [at, html] of [["first frame", first], ["loaded", then]]) {
        const rows = frameRows(html).join(" | ");
        if (!rows) { bad.push(`${name} ${state} ${at}: no frame`); continue; }
        if (!want.length) want.push(rows); else if (rows !== want[0]) bad.push(`${name} ${state} ${at}: ${want[0]}  ->  ${rows}`);
      }
    }
    if (/:own\b/.test(want[0] || "")) bad.push(`${name}: its body takes the size of what it loads (${want[0]})`);
  }
  if (process.env.DUMP) console.log(bad.join("\n"));
  assert.deepEqual(bad, []);
});
