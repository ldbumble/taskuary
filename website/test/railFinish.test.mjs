// THE RAIL'S FINISH (2026-12-25): what frame-by-frame pictures of the rail showed crooked
import test from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";

const src = (f) => readFileSync(new URL(`../src/${f}`, import.meta.url), "utf8");
const css = src("assistantView.css"), view = src("AssistantView.jsx");
const px = (rule, prop) => Number(css.match(new RegExp(`\\n${rule.replace(/[.*+?^${}()|[\]\\]/g, "\\$&")} \\{[^}]*?\\b${prop}: ([\\d.]+)px`))?.[1]);

// the first load draws a row, then a batch a frame; the band's height glided .55 s to where its rows already stood, and Tasks was drawn over Reports
test("while the rail first fills rows and batch highlights stay still, so no band's rows are drawn over the next", () => {
  assert.match(css, /\.tq-pile\.filling :is\(\.tq-pile-stack, \.tq-pile-row, \.tq-pile-batch\) \{ transition: none; \}/);
  assert.match(view, /className=\{`tq-pile\$\{filled \? "" : " filling"\}`\}/);
  assert.match(view, /drew = !!pile && revealed === Infinity;/, "it is filled once every row is drawn");
  assert.match(view, /if \(!drew \|\| filled\) return undefined;\s+const frame = requestAnimationFrame\(\(\) => setFilled\(true\)\)/, "a frame after them, so the last batch does not glide either");
});

test("a row's dot stands on the middle of its words, and the line runs from the first dot to the last", () => {
  const card = css.match(/\n\.tq-pile-row \.card \{[^}]*padding: (\d+)px/)[1];
  const middle = 1 + Number(card) + px(".tq-pile-row .t", "min-height") / 2;             // its border, its padding, half its line
  assert.equal(px(".tq-pile-row .rail i", "top") + px(".tq-pile-row .rail i", "height") / 2, middle);
  assert.equal(px(".tq-pile-row.first .rail::before", "top"), middle);
  assert.match(css, new RegExp(`\\.tq-pile-row\\.last \\.rail::before \\{ bottom: calc\\(100% - ${middle}px\\); \\}`));
});

test("a mark's badge stands on its row's own ground in either theme", () => {
  assert.doesNotMatch(src("statusMark.css").match(/\.tq-mark \.badge \{([^}]*)\}/)[1], /0 0 0 1px #/, "no ring of a fixed white on the dark rail");
  for (const row of [".tq-pile-row .card:hover", ".tq-pile-row.current .card", ".tq-pile-row.inbatch .card"]) {
    assert.match(css.slice(css.indexOf(`\n${row} {`)).split("}")[0], /--tq-mark-on: /, row);
  }
});

test("reduced motion stops transitions for rows and batch highlights", () => {
  assert.ok(css.indexOf("@media (prefers-reduced-motion: reduce)") > css.indexOf(".tq-pile-batch {"),
    "the reduced-motion rules win over the batch highlight transition");
  assert.match(css, /@media \(prefers-reduced-motion: reduce\) \{ \.tq-pile-stack, \.tq-pile-row, \.tq-pile-batch \{ transition: none; \} \.tq-pile-row\.entering \{ animation: none; \} \}/);
});
