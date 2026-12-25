// QUIET WORDS STAY GRAY, AND STAY READABLE. The gray of a small label is --tq-muted in both looks: in dark mode some borrowed the
// warning's color and stood yellow among the gray, and in light mode some were too pale to read (2026-12-25).
import test from "node:test";
import assert from "node:assert/strict";
import { readFileSync, readdirSync } from "node:fs";

const src = new URL("../src/", import.meta.url);
const files = readdirSync(src).filter((f) => /\.(jsx|js|css)$/.test(f)).map((f) => [f, readFileSync(new URL(f, src), "utf8")]);
const rgb = (hex) => hex.slice(1).match(/../g).map((s) => parseInt(s, 16));
const lum = (hex) => { const [r, g, b] = rgb(hex).map((n) => n / 255).map((n) => (n <= .04045 ? n / 12.92 : ((n + .055) / 1.055) ** 2.4)); return r * .2126 + g * .7152 + b * .0722; };

test("a gray label never borrows the warning's color for dark mode", () => {
  for (const [f, text] of files) for (const [, hex] of text.matchAll(/var\(--tq-warning, (#[0-9a-f]{6})\)/gi)) {
    const c = rgb(hex);
    assert.ok(Math.max(...c) - Math.min(...c) > 24, `${f}: ${hex} is a gray in light mode, so it is --tq-muted, not --tq-warning`);
  }
});

test("the gray most labels use clears WCAG AA on the light panel, its page and its insets", () => {
  for (const surface of ["#ffffff", "#f6f4f1", "#f1ede5"])
    assert.ok((lum(surface) + .05) / (lum("#6e685f") + .05) >= 4.5, surface);
});

test("the focused browser address placeholder clears WCAG AA in light mode", () => {
  const pane = files.find(([name]) => name === "BrowserPane.jsx")[1];
  const theme = files.find(([name]) => name === "theme.jsx")[1];
  const address = pane.match(/placeholder="Type an address to open a page"[\s\S]*? \/>/)?.[0];
  assert.ok(address);
  assert.match(address, /"&::placeholder": \{ color: FAINT, opacity: 1 \}/);
  const foreground = theme.match(/export const FAINT = "var\(--tq-muted, (#[0-9a-f]{6})\)"/i)?.[1];
  const surface = address.match(/"&:focus": \{[^}]*bgcolor: "var\(--tq-inset, (#[0-9a-f]{6})\)"/i)?.[1];
  assert.ok(foreground && surface);
  const contrast = (lum(surface) + .05) / (lum(foreground) + .05);
  assert.ok(contrast >= 4.5, `focused address placeholder contrast is ${contrast.toFixed(2)}:1`);
});

test("a prompt box's own tools are its words' gray, not the warning's color", () => {
  for (const f of ["AgentSummary.jsx", "ui.jsx"]) for (const l of files.find(([n]) => n === f)[1].split("\n").filter((x) => /<MicButton/.test(x)))
    assert.doesNotMatch(l, /--tq-warning/, `${f}: ${l.trim().slice(0, 80)}`);
});

test("a plain button or field speaks in the app's own face, never the browser's", () =>
  assert.match(files.find(([n]) => n === "appTheme.css")[1], /:where\(button, input, select, textarea\) \{ font-family: inherit; \}/));

test("a to-do's tick box takes its color from the look, never black in both", () =>
  assert.doesNotMatch(files.find(([n]) => n === "TaskPage.jsx")[1], /color: "rgba\(0,0,0/));
