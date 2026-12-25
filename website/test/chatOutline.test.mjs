import test from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";

// HIS WORDS ARE AN OUTLINE, WHAT CAME FROM ELSEWHERE A SOFT FILL (the owner, 2026-12-25: "maybe it should just be the outline of the actual input"),
// and the chat keeps no room at its right: its lines end where the box under them does.
const css = readFileSync(new URL("../src/generalWorkspace.css", import.meta.url), "utf8").replace(/\/\*[\s\S]*?\*\//g, "");
const rule = (sel) => css.split("}").find((r) => r.slice(0, r.indexOf("{")).split(/,(?![^(]*\))/).some((s) => s.trim() === sel))?.split("{").at(-1) || "";

test("his line has the box's own ground and corner, with a line round it that shows in both modes", () => {
  const his = rule(".tq-aui-chat .tq-aui-user .tq-aui-user-bubble"), box = rule(".tq-aui-composer");
  assert.match(his, /background: var\(--tq-panel, #fff\)/); assert.match(box, /background: var\(--tq-panel, #fff\)/);
  assert.match(his, /border-color: var\(--tq-border-strong, #[0-9a-f]{6}\)/);
  assert.match(rule(".tq-aui-user-bubble"), /border-radius: 13px/); assert.match(box, /border-radius: 13px/);
  assert.match(rule(".tq-aui-chat .tq-aui-arrived:not(.tq-aui-arrived-own)"), /background: var\(--tq-inset, #[0-9a-f]{6}\); border-color: transparent/);
  assert.match(rule(".tq-aui-chat .tq-aui-arrived.tq-aui-arrived-own"), /border-color: var\(--tq-border-strong/, "his own words sent from elsewhere wear the same line, over the plain border every arrived one starts with");
  assert.doesNotMatch(rule(".tq-aui-chat .tq-aui-arrived"), /transparent|background/, "...and the one rule all of them share says neither");
});

test("the chat's sides are the box's sides, on the canvas too", () => {
  const sides = (r) => [r.match(/padding(?:-left)?: ([^;]*)/)?.[1], r.match(/padding-right: ([^;]*)/)?.[1]];
  assert.match(rule(".tq-aui-viewport"), /padding: var\(--tq-vp-top\) 18px calc/); assert.match(rule(".tq-aui-footer"), /padding: 10px 18px 8px/);
  assert.deepEqual(sides(rule("[data-tq-canvas-item] .tq-aui-viewport")), ["14px", "14px"]); assert.match(rule("[data-tq-canvas-item] .tq-aui-footer"), /padding: 8px 14px/);
  assert.doesNotMatch(css, /--tq-src/, "no column kept for a mark");
});

test("a sender's line has no dot before its time: wrapped, it was left hanging at the line's end", () => {
  const src = readFileSync(new URL("../src/GeneralWorkspace.jsx", import.meta.url), "utf8");
  assert.match(src, /\{!!stamp && <>\{"\\u2002"\}<When>\{stamp\}<\/When><\/>\}/, "room, then the time");
  assert.doesNotMatch(src, /" · "\}<When>/);
});
