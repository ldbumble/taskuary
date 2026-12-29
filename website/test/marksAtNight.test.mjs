// EVERY MARK CAN BE SEEN IN THE DARK (2026-12-28): drawn on the dark card's square, each has something in it that stands off the ground. Sentry's and
// Fireworks' near-black violets had not. And the open tab of the row over a page comes back in when its row gets narrower.
import test from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
const read = (f) => readFileSync(new URL(`../src/${f}`, import.meta.url), "utf8"), css = read("appTheme.css"), logos = read("logos.jsx");
const night = css.split("\n").filter((l) => l.startsWith('html[data-theme="dark"]')).join("\n"), GROUND = "#3d3b34";
const lum = (hex) => { const h = hex.slice(1), v = h.length === 3 ? [...h].map((c) => c + c) : h.match(/../g);
  const [r, g, b] = v.slice(0, 3).map((x) => parseInt(x, 16) / 255).map((c) => (c <= 0.03928 ? c / 12.92 : ((c + 0.055) / 1.055) ** 2.4)); return 0.2126 * r + 0.7152 * g + 0.0722 * b; };
const contrast = (a, b) => { const [x, y] = [lum(a), lum(b)].sort((p, q) => q - p); return (x + 0.05) / (y + 0.05); };

test("a mark with one colour of its own is seen on a dark card", () => {
  const marks = logos.split(/\n(?=  [a-z_0-9]+: \(p\)|LOGOS\.)/).slice(1), dim = [];
  for (const m of marks) {
    if (/<T |<M |\w+Gradient|LOGOS\.\w+ = LOGOS/.test(m)) continue;            // a lettered tile, a picture, a gradient: light by what is on them
    const name = /^\s*(?:LOGOS\.)?(\w+)/.exec(m)[1], own = [...m.matchAll(/(?:fill|stroke)="(#[0-9a-fA-F]{3,6})"/g)].map((x) => x[1]);
    const vars = [...m.matchAll(/var\((--tq-mark-\w+)/g)].map((x) => new RegExp(`${x[1]}: (#[0-9a-f]{6})`).exec(night)?.[1]);
    assert.ok(vars.every(Boolean), `${name}: its night colour is set`);
    if (/var\(--tq-(text|link)/.test(m)) continue;                             // drawn in the page's own ink
    const all = [...own, ...vars]; if (all.length && !all.some((c) => contrast(c, GROUND) >= 1.6)) dim.push(name);
  }
  assert.deepEqual(dim, []);
});

test("the open tab comes back in when its row narrows, and the watch ends with the page", () => {
  const page = read("CanvasBrowse.jsx");
  assert.match(page, /if \(w && w < width\) bring\(true\)/); assert.match(page, /seen\?\.disconnect\(\)/);
});
