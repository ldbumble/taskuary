// WHAT OPENS OVER THE PAGE LOOKS ONE WAY (2026-12-25): theme.jsx draws a menu, a pop-over, a dialog and a note with one edge, one shadow and one title -
// five title sizes, three corners and pop-overs with no shadow at all had grown up beside it
import test from "node:test";
import assert from "node:assert/strict";
import { readFileSync, readdirSync } from "node:fs";

const dir = new URL("../src/", import.meta.url), read = (f) => readFileSync(new URL(f, dir), "utf8");

test("a dialog's title is never sized where it is drawn, and its actions are the one button row", () => {
  const bad = [];
  for (const f of readdirSync(dir).filter((x) => x.endsWith(".jsx"))) {
    const s = read(f);
    for (const m of s.matchAll(/<DialogTitle[^>]*>/g)) if (/fontSize|fontWeight|pb:/.test(m[0])) bad.push(`${f}: ${m[0].slice(0, 80)}`);
    if (/<DialogActions/.test(s)) bad.push(`${f}: DialogActions, not ButtonBar`);
  }
  assert.deepEqual(bad, []);
});

test("every raised thing reads the one edge, shadow and scrim, light and dark, and lands still for reduced motion", () => {
  const css = read("appTheme.css"), theme = read("theme.jsx");
  for (const v of ["--tq-lift-edge", "--tq-lift", "--tq-lift-high", "--tq-lift-side", "--tq-scrim"]) assert.equal(css.split(`${v}:`).length, 3, `${v} is set for light and for dark`);
  assert.doesNotMatch(theme, /rgba\(30,50,38,\.(1[2-9]|[23]\d?)\)", ?(back|border)/, "no old green shadow or scrim");
  for (const c of ["MuiPopover", "MuiDialog", "MuiSnackbarContent", "MuiAutocomplete"]) assert.match(theme.slice(theme.indexOf(`    ${c}: {`)).slice(0, 520), /LIFT/, c);
  assert.match(css, /prefers-reduced-motion: reduce\) \{ \.MuiDialog-paper \{ animation: none/);
});

test("a greyed line of a menu is the size of the rest; only a heading or a count keeps its own", () => {
  assert.match(read("theme.jsx"), /"&&:not\(\[data-tq-menu-note\]\)": \{ fontSize: 12\.5 \}/);
  for (const f of ["FeedView.jsx", "WorkflowSteps.jsx"]) assert.match(read(f), /<MenuItem [^>]*disabled data-tq-menu-note=""/, f);
});
