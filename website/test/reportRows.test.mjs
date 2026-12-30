import test from "node:test";
import assert from "node:assert/strict";
import { jsonRows } from "../src/reportRows.js";

test("a data report's JSON lines read as rows; anything else stays text", () => {
  assert.deepEqual(jsonRows('{"site": "Lakeview", "headcount": 112}\n{"site": "Riverside", "headcount": 98}\n'),
    [{ site: "Lakeview", headcount: 112 }, { site: "Riverside", headcount: 98 }]);
  assert.equal(jsonRows("Three things came in.\n{\"a\": 1}"), null);
  assert.equal(jsonRows('{"nested": {"a": 1}}'), null);
  assert.equal(jsonRows(""), null);
});

// A DATA REPORT READS AS ONE (the owner, 2026-10-28: "the report on the demo site looks horrible"): its measure and its name picked as the
// server picks its chart, a run of days drawn as a line and a ranking as bars, every number of a column at one count of decimals, and one
// line of what it found - the total where a total means something, and the row that stands out
test("a report's rows say their chart, their columns' decimals and one line of what they found", async () => {
  const { reportShape, reportSummary, places, fmtNum } = await import("../src/reportRows.js");
  const ap = [{ vendor: "Alvarez Supply", past_due: 18420.55 }, { vendor: "Northline Linen", past_due: 9310 }, { vendor: "Kesler Medical", past_due: 7715.4 }];
  const s = reportShape(ap);
  assert.deepEqual([s.lab, s.val, s.chart, s.dated], ["vendor", "past_due", "bars", false]);
  assert.equal(places(ap, "past_due"), 2);
  assert.deepEqual(ap.map((r) => fmtNum(r.past_due, 2)), ["18,420.55", "9,310.00", "7,715.40"]);
  // ...money in cents, a measure's one decimal never padded (walk 38: "Amount ($)" read 1,200.0 and 480.5)
  const owed = [{ "Amount ($)": 1200, hours: 8 }, { "Amount ($)": 480.5, hours: 7.5 }];
  assert.deepEqual(owed.map((r) => fmtNum(r["Amount ($)"], places(owed, "Amount ($)"))), ["1,200.00", "480.50"]);
  assert.deepEqual(owed.map((r) => fmtNum(r.hours, places(owed, "hours"))), ["8", "7.5"]);
  assert.equal(reportSummary(ap), "3 rows · 35,445.95 past due in all · largest Alvarez Supply at 18,420.55 (52%)");
  const days = [38, 41, 35, 52, 71].map((t, i) => ({ day: `2026-08-${18 + i}`, tickets: t }));
  assert.equal(reportShape(days).chart, "line");
  assert.equal(reportSummary(days), "5 days · peak 71 on Aug 22, the latest day");
  assert.equal(reportSummary([...days, { day: "2026-08-23", tickets: 9 }]), "6 days · peak 71 on Aug 22, latest 9");
  assert.equal(reportSummary([1, 2, 3, 4, 5].map((m) => ({ month: `2026-0${m}`, headcount: 112 }))), "5 rows · peak 112 on 2026-01, latest 112", "one headcount read five times is no 560");
  assert.equal(reportSummary([1, 2, 3, 4].map((m) => ({ month: `2026-0${m}`, headcount: 112 }))), "4 rows · peak 112 on 2026-01, latest 112");
  assert.equal(reportSummary([5, 4, 3, 2, 1].map((m) => ({ month: `2026-0${m}`, headcount: 100 + m }))), "5 rows · peak 105 on 2026-05", "newest first, the last row is no latest");
  assert.equal(reportSummary([1, 2, 3, 4].map((m) => ({ site: "Lakeview", month: `2026-0${m}`, headcount: 112 }))), "4 rows · largest Lakeview at 112", "a date in any column says these are readings, not parts");
  assert.equal(reportSummary([{ month: "2026-01", headcount: 112 }, { month: "2026-02", headcount: null }]), "2 rows · peak 112 on 2026-01", "one not measured is no zero");
  assert.equal(reportSummary([2024, 2025, 2026].map((year, i) => ({ year, revenue: 100 + i }))), "3 rows · peak 102 on 2026, the latest", "a year is when, not how much");
  for (const c of ["report_year", "FY", "Year of hire", "ReportYear"]) assert.equal(reportSummary([2024, 2025, 2026].map((y) => ({ [c]: y, headcount: 112 }))), "3 rows · peak 112 on 2024, latest 112", c);
  assert.equal(reportSummary([2024, 2025, 2026].map((period) => ({ period, headcount: 112 }))), "3 rows · peak 112 on 2024, latest 112");
  assert.equal(reportSummary([[2025, "East"], [2025, "West"], [2026, "East"], [2026, "West"]].map(([period, site]) => ({ site, period, headcount: 112 }))), "4 rows · largest East at 112", "a year said twice is a year still");
  assert.equal(reportSummary([202601, 202602, 202603].map((fiscal_period) => ({ fiscal_period, headcount: 112 }))).includes("in all"), false);
  for (const [c, v] of [["fiscalMonth", [1, 2, 3]], ["fiscalmonth", [1, 2, 3]], ["reportWeek", [1, 2, 3]], ["date", [20261229, 20261230, 20261231]]])
    assert.equal(reportSummary(v.map((x) => ({ [c]: x, headcount: 112 }))).includes("in all"), false, c);
  assert.equal(reportSummary([{ period: 2026, headcount: 112 }]), "2026 · 112 headcount");
  assert.equal(reportSummary([1, 2, 3].map((report_month) => ({ report_month, headcount: 112 }))).includes("in all"), false);
  assert.equal(reportSummary([{ site: "Lakeview", headcount: 112 }]), "Lakeview · 112 headcount", "one row is not ranked against itself");
  assert.equal(reportSummary([1, 2].map((y) => ({ site: `S${y}`, years_open: y }))), "2 rows · 3 years open in all · largest S2 at 2 (67%)", "how many years is how much");
  assert.equal(reportSummary(["Q1", "Q2"].map((quarter) => ({ quarter, headcount: 112 }))).includes("in all"), false);
  assert.equal(reportSummary(["2026-01", "2026-02", null, "2026-04"].map((month) => ({ month, headcount: 112 }))).includes("in all"), false, "a date left out makes no parts of a whole");
  assert.equal(reportShape([112, 112, null].map((headcount, i) => ({ month: `2026-0${i + 1}`, headcount }))).chart, null, "no line is drawn through what was not measured");
  // an average is not summed; a table with no number has no chart; numbers sent as strings still count
  assert.equal(reportSummary([{ site: "Lakeview", avg_wait: 4 }, { site: "Riverside", avg_wait: 7 }]), "2 rows · largest Riverside at 7");
  assert.equal(reportShape([{ site: "Lakeview", lead: "Erin Blake" }, { site: "Riverside", lead: "Gail Moreno" }]).chart, null);
  assert.equal(reportShape([{ site: "Lakeview", headcount: "1,112" }, { site: "Riverside", headcount: "98" }]).val, "headcount");
  // ...and a row's id is no measure (the visual audit, 2026-11-13: a report of open tasks charted "task_id by ref", TQ-0002 at 2, TQ-0001 at 1)
  const tasks = [{ task_id: 2, ref: "TQ-0002", title: "Reminder" }, { task_id: 1, ref: "TQ-0001", title: "Compare" }];
  assert.deepEqual([reportShape(tasks).val, reportShape(tasks).chart], [null, null]);
  assert.equal(reportShape([{ task_id: 2, ref: "TQ-0002", days_open: 9 }, { task_id: 1, ref: "TQ-0001", days_open: 3 }]).val, "days_open");
});

// walk 20: the End-of-day brief read "daily at 18:00 · never ran" beside its own "last run · 1m ago" - Run now leaves no poll stamp
test("a report's row says it ran when its last run did, whatever road ran it", async () => {
  const { lastRanAt } = await import("../src/reportRows.js");
  assert.equal(lastRanAt({ SourceId: 7, LastPolledAt: null }, { 7: { at: "2026-11-25 03:12:00" } }), "2026-11-25 03:12:00");
  assert.equal(lastRanAt({ SourceId: 7, LastPolledAt: "2026-11-24 18:00:00" }, {}), "2026-11-24 18:00:00");
  assert.equal(lastRanAt({ SourceId: 7 }, {}), null);
});
