// THE PAGES' NAMES ARE QUIET PILLS (2026-12-28), and the page under them keeps its top edge: it was scrolled to 54px, short of the row's own foot,
// so the box's first line and corners went under the names.
import test from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";

const src = (f) => readFileSync(new URL(`../src/${f}`, import.meta.url), "utf8");
const page = src("CanvasBrowse.jsx"), row = page.slice(page.indexOf("QUIET PILLS"), page.indexOf("</Tabs>"));

test("the open page is a soft gray pill, not a green folder tab", () => {
  assert.match(row, /borderRadius: 99/);
  assert.match(row, /"&\.Mui-selected": \{ bgcolor: `color-mix\(in srgb, \$\{INK\}/);
  assert.doesNotMatch(row, /ROLES|9px 9px 0 0/);
});

test("a page is moved to where it rests, under the row and its gap", () => {
  const rest = "calc(var(--tq-vp-top, 14px) + 50px)";            // the row is 34px and its two 6px, then 4px of gap
  assert.match(row, /minHeight: 34/);
  assert.ok(/py: 0\.75/.test(page) && /mb: 0\.5, py: 0\.75/.test(page));
  assert.equal(page.match(/scrollMarginTop: UNDER_TABS/g)?.length, 2);
  assert.ok(page.includes(`UNDER_TABS = "${rest}"`) && src("assistantView.css").includes(`[role="tabpanel"] { scroll-margin-top: ${rest}; }`));
});
