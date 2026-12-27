import test from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";

// EVERY BOX IN THE CHAT IS ONE SOFT GREY, NO LINE ROUND IT (the owner, 2026-12-27, choosing among looks drawn side by side: "all gray"),
// and the chat keeps no room at its right: its lines end where the box under them does.
const css = readFileSync(new URL("../src/generalWorkspace.css", import.meta.url), "utf8").replace(/\/\*[\s\S]*?\*\//g, "");
const rule = (sel) => css.split("}").find((r) => r.slice(0, r.indexOf("{")).split(/,(?![^(]*\))/).some((s) => s.trim() === sel))?.split("{").at(-1) || "";

test("what he types, what came in and what still waits wear one fill, set once, and no line", () => {
  const boxes = [".tq-aui-user-bubble", ".tq-aui-chat .tq-aui-arrived", ".tq-conv-pending-row"], fill = css.split("}").filter((r) => /background: var\(--tq-bubble,/.test(r));
  assert.equal(fill.length, 1); assert.deepEqual(fill[0].slice(0, fill[0].indexOf("{")).split(",").map((s) => s.trim()), boxes);
  // ...nothing says it again for one kind of them: a sender's fill, his own outline
  const again = css.split("}").filter((r) => r !== fill[0] && /tq-aui-user-bubble|tq-aui-arrived(?![-\w])|tq-aui-arrived-own|tq-conv-pending-row/.test(r.slice(0, r.indexOf("{"))) && /background|border-color/.test(r.slice(r.indexOf("{"))));
  assert.ok(again.every((r) => /tq-aui-arrived-earlier/.test(r)), `only a thread's older messages, inside a box already: ${again}`);
  for (const sel of boxes) assert.match(css.split("}").filter((r) => r.slice(0, r.indexOf("{")).trim() === sel).join(), /border: 1px solid transparent; border-radius: 13px/, sel);
});

test("the small grey words read on that fill, by day and at night", async () => {
  const { DARK } = await import("../src/appPalette.js"), day = (name) => css.match(new RegExp(`var\\(--tq-${name}, (#[0-9a-f]{6})\\)`))[1];
  const lum = (hex) => { const c = hex.slice(1).match(/../g).map((s) => parseInt(s, 16) / 255).map((n) => n <= .04045 ? n / 12.92 : ((n + .055) / 1.055) ** 2.4); return c[0] * .2126 + c[1] * .7152 + c[2] * .0722; };
  const on = (a, b) => { const x = lum(a), y = lum(b); return (Math.max(x, y) + .05) / (Math.min(x, y) + .05); };
  assert.ok(on(day("bubble-muted"), day("bubble")) >= 4.5); for (const ink of ["text", "secondary", "bubble-muted", "link"]) assert.ok(on(DARK[ink], DARK.bubble) >= 4.5, ink);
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
