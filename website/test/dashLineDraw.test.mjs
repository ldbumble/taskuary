// A DASHBOARD LINE DRAWS IN WHOLE (2026-11-07): the draw-in scaled its dash by pathLength="1" on a <polyline>, and a browser that
// measured the dash by the first segment stopped the line there. The line now carries its own measured length (--len) and the dash and
// its offset are that length in px; the view no longer turns the animation off to hide it.
import test from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";

const src = (f) => readFileSync(new URL(`../src/${f}`, import.meta.url), "utf8");


test("its length is the sum of every segment, not the first", () => {
  const body = src("dashboard/charts.jsx").match(/export const runLength = (\(s\) => [^\n]+);/)[1];
  const runLength = new Function(`return ${body}`)();
  assert.equal(runLength([[0, 0], [3, 4], [3, 10], [9, 18]]), 5 + 6 + 10);
  assert.equal(runLength([[1, 1]]), 0);
});

// ITS LABELS ARE NEVER CUT (a real agent's dashboard, 2026-12-18): the margins were a fixed 34px, so a money axis read "0,000.00" for $50,000.00 and
// the last value's label ran off the card. Each side holds its own longest label - a tick ends 6px left of the plot, the end label starts 7px right of it
test("a line chart's margins hold its longest tick and its last value's label", async () => {
  const body = src("dashboard/charts.jsx").match(/export const lineMargins = ([^\n]+);/)[1];
  const lineMargins = new Function(`return ${body}`)(), DIGIT = 5.9;            // ...an 11px figure, as the cut labels measured
  const money = lineMargins(["$0.00", "$25,000.00", "$50,000.00"], "$14,059.25", 900);
  assert.ok(money.L - 6 >= "$50,000.00".length * DIGIT, `left ${money.L}px`);
  assert.ok(money.R - 7 >= "$14,059.25".length * DIGIT, `right ${money.R}px`);
  assert.deepEqual(lineMargins(["0", "5", "10"], "7", 900), { L: 34, R: 34 }, "short labels keep the chart as it was");
  const narrow = lineMargins(["$0.00", "$25,000,000.00", "$50,000,000.00"], "$14,059,000.25", 240);
  assert.ok(narrow.L + narrow.R < 240, "a narrow card still has a plot");
  // ...and a chart of columns gives its axis that room too: its ticks stood in a fixed gutter, "$50,000." over "00"
  const { build } = await import("esbuild");
  const out = await build({ stdin: { resolveDir: new URL("..", import.meta.url).pathname.replace(/^\/([A-Za-z]:)/, "$1"), loader: "jsx", contents: `
    import React from "react"; import { renderToStaticMarkup } from "react-dom/server.browser"; import { Stacked } from "./src/dashboard/charts.jsx";
    export const html = (c, st) => renderToStaticMarkup(<Stacked c={c} st={st} slots={{ value: 0 }} onDrill={() => {}} />);` },
    bundle: true, write: false, format: "esm", jsx: "automatic", platform: "browser", logLevel: "silent", define: { "process.env.NODE_ENV": '"production"' } });
  const { html } = await import(`data:text/javascript;base64,${Buffer.from(out.outputFiles[0].text).toString("base64")}`);
  const keys = ["Jan", "Feb", "Mar"], cell = (v) => ({ value: { value: v, rows: [] } });
  const h = html({ title: "Spend", fmt: (n) => `$${n.toLocaleString("en-US", { minimumFractionDigits: 2 })}` }, { keys, series: ["value"], cells: Object.fromEntries(keys.map((k, i) => [k, cell(27000 + i)])), dated: false });
  const gutter = +/class="tq-dash-yax"[^>]*style="width:(\d+)px/.exec(h)?.[1];
  assert.match(h, />\$50,000\.00</); assert.ok(gutter >= "$50,000.00".length * DIGIT, `its axis ${gutter}px`);
});
