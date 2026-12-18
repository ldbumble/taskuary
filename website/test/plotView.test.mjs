// ANY PICTURE OF NUMBERS (the owner, 2026-12-04: "all sorts of JSON visuals"): a view's `plot` (a Vega-Lite spec) and `flow` (a Sankey) pass
// the page's own guard as the server's check does, are drawn - Vega's SVG mounts, the Sankey's bands are laid out - and the code that draws
// them is a chunk of its own, fetched only when a view holds one. Invented numbers.
import assert from "node:assert/strict";
import test from "node:test";
import { mkdtempSync, readFileSync, rmSync, readdirSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";
import { pathToFileURL } from "node:url";
import { normalise, plotSpec, plotFills, plotStacked } from "../src/viewSpec.js";

const STAY = { data: { values: [
    { month: "2026-01-01", charged: 6200, paid: -4100, balance: 2100 }, { month: "2026-02-01", charged: 5900, paid: -6300, balance: 1700 },
    { month: "2026-03-01", charged: 6100, paid: -5000, balance: 2800 }] },
  usermeta: { embedOptions: { actions: true } }, height: 160,
  layer: [
    { layer: [{ mark: "bar", encoding: { x: { field: "month", type: "temporal", timeUnit: "yearmonth" }, y: { field: "charged", type: "quantitative" },
        tooltip: [{ field: "month", type: "temporal" }, { field: "charged" }] } },
      { mark: "bar", encoding: { x: { field: "month", type: "temporal", timeUnit: "yearmonth" }, y: { field: "paid", type: "quantitative" } } },
      { mark: "rule", encoding: { y: { datum: 0 } } }] },
    { mark: { type: "line", interpolate: "step-after" }, encoding: { x: { field: "month", type: "temporal" }, y: { field: "balance", type: "quantitative", axis: { orient: "right" } } } }],
  resolve: { scale: { y: "independent" } } };
const FLOW = [{ source: "Payworth", target: "Paid", value: 15400 }, { source: "Self", target: "Paid", value: 2100 }, { source: "Self", target: "Written off", value: 400 },
  { source: "Paid", target: "Room and board", value: 14000 }, { source: "Paid", target: "Therapy", value: 3500 }];
const one = (type, props) => ({ root: "a", elements: { a: { type, props } } });

test("a plot and a flow pass the page's guard; what the server refuses, it refuses too", () => {
  const p = normalise(one("plot", { title: "The stay", spec: STAY }));
  assert.ok(p && !("usermeta" in p.elements.a.props.spec));
  assert.equal(p.elements.a.props.spec.layer[1].mark.interpolate, "step-after");
  assert.ok(normalise(one("flow", { rows: FLOW, format: "currency" })));
  assert.equal(plotSpec({ ...STAY, data: { url: "https://vendor.example/rows.json" } }), null);
  assert.equal(plotSpec({ ...STAY, layer: [{ mark: "bar", encoding: { href: { field: "link" } } }] }), null);
  assert.equal(plotSpec({ ...STAY, layer: [{ mark: "image" }] }), null);
  assert.equal(plotSpec({ mark: "bar" }), null, "no data");
  assert.equal(plotSpec({ ...STAY, data: { values: Array.from({ length: 1001 }, (_, n) => ({ n })) } }), null);
  assert.equal(normalise(one("flow", { rows: [...FLOW, { source: "Therapy", target: "Payworth", value: 1 }] })), null, "a loop back");
});

test("drawn in a page, the plot's SVG and the flow's bands mount - their code fetched only when a view holds one", async () => {
  const { JSDOM, VirtualConsole } = await import("jsdom");
  const dom = new JSDOM("<!doctype html><html><body><div id=r></div></body></html>", { pretendToBeVisual: true, virtualConsole: new VirtualConsole() });
  const { window } = dom;
  for (const k of ["window", "document", "navigator", "HTMLElement", "Element", "Node", "SVGElement", "MutationObserver", "getComputedStyle",
    "requestAnimationFrame", "cancelAnimationFrame", "DOMParser", "HTMLCanvasElement", "Image"]) {
    try { globalThis[k] = k in window && typeof window[k] === "function" && /^[a-z]/.test(k) ? window[k].bind(window) : window[k]; } catch { /* a getter node keeps */ }
  }
  globalThis.IS_REACT_ACT_ENVIRONMENT = false;
  const dir = mkdtempSync(join(tmpdir(), "tq-plot-"));
  try {
    const { build } = await import("esbuild");
    await build({ stdin: { resolveDir: new URL("..", import.meta.url).pathname.replace(/^\/([A-Za-z]:)/, "$1"), loader: "jsx", contents: `
      import React from "react"; import { createRoot } from "react-dom/client"; import ViewSpec from "./src/ViewSpec.jsx";
      export const draw = (el, spec) => { const r = createRoot(el); r.render(<ViewSpec spec={spec} />); return r; };` },
      loader: { ".css": "empty" }, bundle: true, splitting: true, outdir: dir, write: true, format: "esm", jsx: "automatic", platform: "browser",
      logLevel: "silent", define: { "process.env.NODE_ENV": '"production"' }, banner: { js: "(globalThis.__chunks ||= []).push(import.meta.url);" } });
    const has = (url, s) => readFileSync(new URL(url), "utf8").includes(s);
    const VEGA = "Invalid specification", SANKEY = "circular link";
    const files = readdirSync(dir).filter((f) => f.endsWith(".js"));
    assert.ok(files.some((f) => has(pathToFileURL(join(dir, f)), VEGA)) && files.some((f) => has(pathToFileURL(join(dir, f)), SANKEY)));
    const roots = [];
    const { draw } = await import(pathToFileURL(join(dir, "stdin.js")).href);
    const loaded = (s) => globalThis.__chunks.some((u) => has(u, s));
    assert.ok(!loaded(VEGA) && !loaded(SANKEY), "the page's own code carries neither Vega nor d3-sankey");
    const until = async (f, what) => { for (let i = 0; i < 200; i++) { const x = f(); if (x) return x; await new Promise((r) => setTimeout(r, 25)); } assert.fail(what); };

    // ...a view with no plot fetches neither
    const t = document.createElement("div"); document.body.append(t);
    roots.push(draw(t, normalise(one("table", { columns: ["Month", "Paid"], rows: [["Jan", 4100]] }))));
    await until(() => t.querySelector("table"), "the table");
    assert.ok(!loaded(VEGA) && !loaded(SANKEY), "a table fetched the plot's code");

    const p = document.createElement("div"); p.className = "tq-dash"; document.body.append(p);
    roots.push(draw(p, normalise(one("plot", { title: "The stay", spec: STAY }))));
    const svg = await until(() => p.querySelector("[data-tq-view-plot] svg"), "the plot's SVG");
    assert.ok(loaded(VEGA) && !loaded(SANKEY), "the plot fetched Vega alone");
    await until(() => svg.querySelectorAll("path, rect, line").length > 4, "the plot's marks");
    assert.ok(!p.querySelector("[data-tq-view-plot] .tq-view-err"), p.textContent);

    const f = document.createElement("div"); document.body.append(f);
    roots.push(draw(f, normalise(one("flow", { title: "Where the money went", rows: FLOW, format: "currency" }))));
    await until(() => f.querySelector("[data-tq-view-flow] svg"), "the flow's SVG");
    assert.ok(loaded(SANKEY));
    const source = f.querySelector(".tq-view-figures");
    assert.equal(source.open, false);
    source.querySelector("summary").click();
    await until(() => source.querySelector("td"), "the underlying records");
    assert.equal(source.querySelectorAll("tbody tr").length, FLOW.length);
    assert.equal(f.querySelectorAll("path.link").length, FLOW.length);
    assert.equal(f.querySelectorAll("[data-tq-view-flow] rect").length, 6);
    assert.match(f.querySelector("path.link title").textContent, /^Payworth → Paid: \$15,400$/);
    for (const r of roots) r.unmount();
    await new Promise((r) => setTimeout(r, 50));
  } finally { rmSync(dir, { recursive: true, force: true }); }
});

test("a plot fills its card: the agent's own fixed width is not kept, and each view of a stack takes the card's width", () => {
  assert.ok(plotFills({ width: 560, mark: "line" }), "a single view with a guessed width still fills");
  assert.ok(!plotFills({ hconcat: [] }) && !plotFills({ mark: "bar", encoding: { column: { field: "x" } } }));
  const s = plotStacked({ vconcat: [{ width: 560, mark: "line" }, { mark: "bar" }, { hconcat: [] }] }, 900);
  assert.deepEqual(s.vconcat.map((c) => c.width), [810, 810, undefined]);
});
