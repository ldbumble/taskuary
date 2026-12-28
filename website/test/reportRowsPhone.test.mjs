// A REPORT'S ROW ON A PHONE (2026-12-28): its presses shared one line with the AI summary's chip and the switch, so Run now began in one place for a
// report with a summary and in another for one without, and the switch stood wherever the line ended.
import test from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";

const s = readFileSync(new URL("../src/ReportsView.jsx", import.meta.url), "utf8");
const row = s.slice(s.indexOf("data-tq-row-presses"), s.indexOf("<RowPressLine press={press.of(s.SourceId)} />"));

test("on a phone the presses have their own line under the name, the chip last on it, the switch beside the name", () => {
  assert.match(row, /display: \{ xs: "flex", sm: "contents" \}/);
  assert.match(row, /order: \{ xs: 2, sm: 0 \}, flex: "1 0 100%"/);
  assert.match(row, /c\.ai_prompt && <Box sx=\{\{ order: \{ xs: 1, sm: 0 \}, ml: \{ xs: "auto", sm: 0 \}/);
  assert.ok(row.indexOf("Edit</Button>") < row.indexOf("</Box>\n            <Switch sx={{ order: { xs: 1, sm: 0 } }}"));
});

test("a last run's own links never break before their arrow", () => {
  const last = s.slice(s.indexOf("function LastRun"));
  for (const word of ["history ↗", "ideas runs ↗"]) assert.match(last.slice(last.indexOf(word) - 260, last.indexOf(word)), /whiteSpace: "nowrap"/, word);
});
