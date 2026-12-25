// A SHEET WIDER THAN ITS CARD SAYS SO (2026-12-25): it was cut mid-number at the right with nothing to show there was more, as its foot already did.
import test from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";

test("a wide sheet shades its right edge while there is more to the right, and only then", () => {
  const css = readFileSync(new URL("../src/publishedPages.css", import.meta.url), "utf8");
  const rule = css.match(/\[data-tq-sheet-preview\] > \.tq-published-table \{\s*background: ([^}]*right \/ 28px[^}]*)\}/)?.[1] || "";
  assert.match(rule, /right \/ 28px 100% no-repeat local/, "the cover moves with the sheet, so the shade goes at its end");
  assert.match(rule, /right \/ 14px 100% no-repeat scroll/, "the shade itself stays at the card's edge");
});
