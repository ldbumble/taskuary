// THE END OF DAY CHECKUP, READ AS ITS SHAPE (reportBrief.js): roll-ups, groups of bullets, a closing line - invented people throughout.
import test from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { briefItem, briefOf, briefSnapshot } from "../src/reportBrief.js";

test("a status mark alone can start a row, including reversed source and status marks", () => {
  const b = briefOf("Done today: Sent the file.\nTomorrow: Confirm.\nWhat I accomplished today\n✅ ✉️ You — Export — sent it\nFocus for tomorrow\n🔍 ✉️ Erin — Budget — confirm the total");
  assert.deepEqual(b.groups.map(g => g.items[0].status), [["done"], ["next"]]);
  assert.equal(b.groups[1].items[0].who, "Erin");
  assert.equal(b.groups[1].items[0].what, "Budget");
  assert.equal(b.groups[1].items[0].gist, "confirm the total");
});

test("metrics use saved counts only, preserve zero, and label capped evidence", () => {
  const snapshot = (data, morning = false) => briefSnapshot(JSON.stringify({ brief_snapshot: data }), morning);
  assert.deepEqual(briefSnapshot("TASKUARY AGENT RUNS IN THE WINDOW (7):"), {});
  assert.deepEqual(snapshot({kind:"evening", closed: 1}), {});
  assert.deepEqual(snapshot({kind:"morning", inbound:"3", open:1}, true), {});
  assert.deepEqual(snapshot({kind:"morning", inbound:500, open:1}, true).metrics, [["Inbound items","500+"], ["Open at run","1"]]);
  assert.deepEqual(snapshot({kind:"evening", hours:8, closed:0, runs:80, open:40}), {
    period: "Last 8 hours at report time", metrics: [["Tasks closed", "0"], ["Agent runs", "80+"], ["Open at run", "40+"]] });
});

const src = (p) => readFileSync(new URL(`../src/${p}`, import.meta.url), "utf8");
const EOD = `Done today: settled the AP cutover date and approved the agency invoices; 1 meeting invite handled.
Tomorrow: the census export move and Ray's schema sign-off.

**What I accomplished today**
- ✉️ ✅ Erin Blake — AP cutover — confirmed Thursday and shared the checklist.
- 🗓️ 📅 ✅ Paula Vance — AP cutover dry run — accepted for Wednesday 10:00.

### Focus for tomorrow
- 📌 🔍 Migrate the census export off the old portal — the old portal goes read-only on Monday.

A good day: the cutover is settled.`;

test("a brief reads as roll-ups, its groups of bullets and a closing line", () => {
  const b = briefOf(EOD);
  assert.deepEqual(b.rollups.map(([k]) => k), ["Done today", "Tomorrow"]);
  assert.deepEqual(b.groups.map((g) => [g.title, g.items.length]), [["What I accomplished today", 2], ["Focus for tomorrow", 1]]);
  assert.deepEqual(b.closing, ["A good day: the cutover is settled."]);
  assert.deepEqual(b.notes, []);
});

test("the server's line on a connection it could not read is a note above the brief, not a roll-up", () => {
  const b = briefOf(`Not read this run: Outlook - signed out\n${EOD}`);
  assert.deepEqual(b.notes, ["Not read this run: Outlook - signed out"]);
  assert.equal(b.rollups.length, 2);
});

test("a report without the shape stays markdown", () => {
  assert.equal(briefOf("## Repos\n- org/app: 12 stars"), null);
  assert.equal(briefOf("Done today: little.\nTomorrow: the budget."), null);
  assert.equal(briefOf(""), null);
});

// 2026-11-15: a trending report whose title line looks like a roll-up ("Morning Report: ...") was laid out a line per box, its
// markdown table cut into rows of pipes. A table, a fenced block, or a page of loose lines is markdown, never the brief.
test("a report with a markdown table is never read as a brief", () => {
  const trending = `Morning Report: Repo Trending, 2026-11-15

Top 5 (daily), stars today

| # | Repo | Stars today |
|---|---|---|
| 1 | [org/app](https://github.example/org/app) | 1,041 |
| 2 | [northwind/ledger](https://github.example/northwind/ledger) | 393 |

Themes:
- agent tooling
- code review`;
  assert.equal(briefOf(trending), null);
  assert.equal(briefOf("Status: fine\n\n```\nlog\n```\n- one"), null);
  assert.equal(briefOf("Status: fine\nline a\n\nline b\n\nline c\n\nline d\n\nline e\n- one"), null);
  assert.ok(briefOf(EOD), "the End of day checkup's own shape still reads as one");
});
