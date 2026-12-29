// ONE SCROLLBAR LOOK (2026-12-26): Chrome and Edge drop the app's own bar (theme.jsx) on any box that sets scrollbar-width or scrollbar-color, and
// draw the browser's gray one with its arrows - the chat of an open task wore it beside the app's
import test from "node:test";
import assert from "node:assert/strict";
import { readFileSync, readdirSync } from "node:fs";

const dir = new URL("../src/", import.meta.url);
test("no box asks for a scrollbar of its own, except where the app's cannot be drawn", () => {
  const bad = [];
  for (const f of readdirSync(dir).filter((x) => /\.(css|jsx?)$/.test(x))) {
    const s = readFileSync(new URL(f, dir), "utf8").replace(/\/\*[\s\S]*?\*\//g, "").replace(/^\s*\/\/.*$/gm, "");
    for (const line of s.split("\n")) {
      if (/@supports not selector\(::-webkit-scrollbar\)/.test(line)) continue;
      if (/scrollbar-width:(?!\s*(?:none|auto))|scrollbarWidth:(?!\s*"(?:none|auto))|scrollbar-?[cC]olor:/.test(line)) bad.push(`${f}: ${line.trim().slice(0, 90)}`);
    }
  }
  assert.deepEqual(bad, []);
});

test("the only thing on the canvas leaves its body nothing to scroll", () => {
  const css = readFileSync(new URL("assistantView.css", dir), "utf8");
  const canvasRules = css.split("\n").filter(line => line.startsWith(".tq-chat-inner > ") && line.includes("data-tq-folded"));
  assert.equal(canvasRules.length, 3);
  for (const rule of canvasRules) assert.ok(rule.includes(":not(:has(.tq-fold[data-tq-folded]))"),
    "a folded field loading in an older chat row must not release the canvas margins");
  const only = [...css.matchAll(/^\.tq-chat-inner > (\S*\.tq-canvas-live):first-child[^{]*\{\s*([^}]*)\}/gm)].map((m) => [m[1], m[2].replace(/\s+/g, " ").trim()]);
  // the body's height H = 100cqh + top + foot padding; an item of 100cqh + 14px pulled up by the top padding, its margin (top - 14px) under it, is H
  assert.deepEqual(only, [[".tq-canvas-live", "margin-top: calc(-1 * var(--tq-body-top)); margin-bottom: calc(var(--tq-body-top) - 14px);"],
    [".tq-browse-line.tq-canvas-live", "margin-bottom: 14px; min-height: calc(100cqh + var(--tq-body-top) - 14px);"]]);
  const bodies = [...css.matchAll(/\.tq-chat-body \{ --tq-body-top: (\d+)px;[^}]*padding: var\(--tq-body-top\)/g)].map((m) => m[1]);
  assert.deepEqual(bodies, ["18", "12"], "a canvas and a phone each say their top padding once");
});
