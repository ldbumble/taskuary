// THE PAGES' NAMES ARE QUIET PILLS (2026-12-28), and the page under them keeps its top edge: the row was held lower than the page's own top by the
// chat's top space, so it lay over the first line and the corners of the page's box.
import test from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";

const src = (f) => readFileSync(new URL(`../src/${f}`, import.meta.url), "utf8");
const page = src("CanvasBrowse.jsx"), row = page.slice(page.indexOf("QUIET PILLS"), page.indexOf("</Tabs>"));

test("the open page is a soft gray pill, not a green folder tab", () => {
  assert.match(row, /borderRadius: 99/);
  assert.match(row, /"&\.Mui-selected": \{ color: INK, "&::before": \{ bgcolor: `color-mix\(in srgb, \$\{INK\}/);
  assert.doesNotMatch(row, /ROLES|9px 9px 0 0/);
});

test("the row stands at the chat's own top, and a page is moved to just under it", () => {
  assert.match(page, /position: "sticky", top: "calc\(-1 \* var\(--tq-body-top, 0px\)\)"/);
  assert.match(src("assistantView.css"), /\.tq-chat-body \{ --tq-body-top: 18px;/);
  // its 34px with 10 over and 6 under, and the 4px gap: what every way of moving to a page leaves above it
  assert.match(page, /mb: 0\.5, pt: 1\.25, pb: 0\.75/); assert.match(row, /minHeight: 34, px/);
  assert.equal(34 + 10 + 6 + 4, 54);
  assert.equal(page.match(/scrollMarginTop: "54px"/g)?.length, 2);
  assert.match(src("assistantView.css"), /\[role="tabpanel"\] \{ scroll-margin-top: 54px; \}/);
});

test("the edge fade sits behind the selected pill and keyboard focus ring", () => {
  assert.doesNotMatch(row, /maskImage/);
  assert.match(row, /"&::before, &::after": \{[^}]*pointerEvents: "none", zIndex: 1/);
  assert.match(row, /"&\.Mui-selected, &\.Mui-focusVisible": \{ zIndex: 2 \}/);
  assert.match(row, /"&\.Mui-focusVisible::before": \{ outline:/);
});
