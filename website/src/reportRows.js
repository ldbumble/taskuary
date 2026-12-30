// A data report's body is one JSON object per line (reports.rows_out) - read as a table, not as code.
export const jsonRows = (text) => {
  const lines = String(text || "").split(/\r?\n/).map((l) => l.trim()).filter(Boolean);
  if (!lines.length || !lines.every((l) => l.startsWith("{") && l.endsWith("}"))) return null;
  try {
    const rows = lines.map((l) => JSON.parse(l));
    return rows.every((r) => r && typeof r === "object" && !Array.isArray(r) && Object.values(r).every((v) => v === null || typeof v !== "object")) ? rows : null;
  } catch { return null; }
};
// THE SHAPE OF A DATA REPORT, read off its rows the way the server picks its chart (artifacts.chart_columns): the first column that is a
// number in every row is the measure, the first that is not is the name, and a run of dates is one line over time rather than bars
export const numOf = (v) => (typeof v === "number" ? v : typeof v === "string" && /^\s*-?\$?[\d,]*\.?\d+\s*$/.test(v) ? Number(v.replace(/[$,\s]/g, "")) : null);
const DATED = /^\s*(\d{4}[- ]?Q[1-4]|Q[1-4]\b|FY ?'?\d{2}|(January|February|March|April|May|June|July|August|September|October|November|December)\b|\d{4}-\d{2}-\d{2}|\d{1,2}\/\d{1,2}(\/\d{2,4})?|\d{4}-\d{2}|[A-Z][a-z]{2} \d{1,2})/;
const PERIOD = /^(fiscal[ _]?)?(year|quarter|month|week)$/i, YEAR = /year|(^|[^a-z])(yr|fy)([^a-z]|$)/i;
// ...a column of when: the period it is of by its name, or years under a name that says so (report_year, FY)
// ..., a month's or a week's number, or years that run one after another under any name at all
const NTH = /(^|[ _])(month|quarter|week|period)([ _]|$)/i;
const isPeriod = (rows, c) => { const v = rows.map((r) => r[c]).filter((x) => x != null && x !== "").map((x) => String(x).trim()), years = v.every((x) => /^(19|20)\d\d$/.test(x));
  return PERIOD.test(c) || (NTH.test(c) && v.every((x) => /^\d\d?$/.test(x) && +x <= 53)) || (years && (YEAR.test(c) || (v.length > 1 && (v.every((x, i) => !i || +x > +v[i - 1]) || v.every((x, i) => !i || +x < +v[i - 1]))))); };
export const colWords = (c) => String(c || "").replace(/_/g, " ").trim();
export function reportShape(rows) {
  const cols = [...new Set((rows || []).flatMap((r) => Object.keys(r)))];
  const nums = cols.filter((c) => rows.every((r) => r[c] == null || numOf(r[c]) !== null) && rows.some((r) => numOf(r[c])) && !isPeriod(rows, c));
  // ...a row's id (task_id) is no measure: it numbered the rows, and a chart of it said nothing (the visual audit, 2026-11-13)
  // ...nor is the year or the month it was read in; and one date left out of a column of them makes the rest no parts of a whole
  const said = (c, r) => r[c] != null && r[c] !== "", names = cols.filter((c) => !nums.includes(c)), dates = names.find((c) => rows.some((r) => said(c, r)) && rows.every((r) => !said(c, r) || isPeriod(rows, c) || DATED.test(String(r[c])))) || null, lab = names[0] || null, val = nums.find((c) => !/(^|_)id$/i.test(c)) || null;
  const times = !!dates && dates === lab && rows.every((r) => said(lab, r)), dated = times && rows.length >= 5;
  return { cols, nums, lab, val, dated, times, dates, chart: !val || rows.length < 2 || rows.some((r) => numOf(r[val]) === null) ? null : dated ? "line" : "bars" };
}
// A COLUMN OF CODES IS WRITTEN AS IT IS (walk 35: invoice ids drew as "1,001"): by its data's shape, never its name - whole numbers all one
// width of four digits or more (an id, an invoice number, a year, a zip), or any with a leading zero. Grouping is for measures
export const isCode = (rows, c) => { const s = (rows || []).map((r) => r?.[c]).filter((v) => v != null && v !== "").map((v) => String(v).trim());
  return s.length > 0 && s.every((x) => /^\d+$/.test(x)) && (s.some((x) => x.length > 1 && x[0] === "0") || (s[0].length >= 4 && s.every((x) => x.length === s[0].length))); };
// one column, one number of decimals (at most two): 9,310 and 18,420.55 in one column read as 9,310.00 and 18,420.55, so they align
// ...and MONEY - a currency sign on its column's name or its cells - in cents wherever it has any (walk 38: "Amount ($)" read 1,200.0 and 480.5)
const MONEY = /[$€£¥]/;
const isMoney = (rows, c) => MONEY.test(c) || rows.some((r) => typeof r[c] === "string" && MONEY.test(r[c]));
export const places = (rows, c) => { const p = Math.min(2, Math.max(0, ...rows.map((r) => { const n = numOf(r[c]); return n === null ? 0 : (String(n).split(".")[1] || "").length; })));
  return p && isMoney(rows, c) ? 2 : p; };
// ...one decimal is a measure's own (7.5 hours), never padded: 8 reads 8, not 8.0
const NF = [0, 1, 2].map((p) => new Intl.NumberFormat("en-US", { minimumFractionDigits: p === 1 ? 0 : p, maximumFractionDigits: p }));
export const fmtNum = (n, p = 0) => (n === null || n === undefined ? "" : NF[Math.max(0, Math.min(2, p))].format(n));
// a report's day is the data, not a moment: said as it is written, never moved into a zone
const MON = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"];
const day = (v) => { const m = /^(\d{4})-(\d{2})-(\d{2})/.exec(String(v || "")); return m ? `${MON[+m[2] - 1]} ${+m[3]}` : String(v ?? ""); };
// ...and WHAT IT FOUND, in one line from the rows themselves (no AI): how many, the total where a total means something, and the
// row that stands out - the peak of a run of days, the largest of a ranking
const NO_TOTAL = /avg|average|mean|median|rate|ratio|pct|percent|share|score|index|age_days|days_old/i;
export function reportSummary(rows, shape = reportShape(rows)) {
  const n = rows.length, { lab, val, dated, times, dates } = shape;
  // ...called days where each is one, and never summed: a headcount on five dates is no five headcounts
  const count = dated && new Set(rows.map((r) => (/^\s*\d{4}-\d{2}-\d{2}/.exec(String(r[lab])) || [""])[0])).size === n ? `${n} days` : `${n} ${n === 1 ? "row" : "rows"}`;
  if (!val || !n) return count;
  // ...one row adds up and ranks nothing: it says itself
  if (n === 1) return [lab && rows[0][lab], `${fmtNum(numOf(rows[0][val]), places(rows, val))} ${colWords(val)}`].filter(Boolean).join(" · ");
  const p = places(rows, val), vs = rows.map((r) => numOf(r[val])), had = vs.filter((v) => v !== null), top = Math.max(...had), at = rows[vs.indexOf(top)], end = vs[n - 1];
  const sum = vs.reduce((a, b) => a + b, 0), what = colWords(val);
  const total = dates || had.length < n || NO_TOTAL.test(val) ? "" : `${fmtNum(sum, p)} ${what} in all`;
  // ...the last row is the latest only where the dates run that way, written so that they sort
  const onward = rows.every((r, i) => /^\s*\d{4}(-\d{2}|\s*$)/.test(String(r[lab])) && (!i || String(r[lab]) > String(rows[i - 1][lab])));
  const stand = !lab ? "" : times ? `peak ${fmtNum(top, p)} on ${day(at[lab])}${!onward || end === null ? "" : vs.length > 1 && vs.indexOf(top) !== vs.length - 1 ? `, latest ${fmtNum(end, p)}` : dated || /\d{4}-\d{2}-\d{2}/.test(String(at[lab])) ? ", the latest day" : ", the latest"}`
    : `largest ${at[lab]} at ${fmtNum(top, p)}${total && sum > 0 && n > 1 ? ` (${Math.round((top / sum) * 100)}%)` : ""}`;
  return [count, total, stand].filter(Boolean).join(" · ");
}

// A report's heading split after its own NAME, so the day it ran can sit beside it: "End of day checkup · Yesterday — the last 8
// hours ..." (the owner, 2026-10-22). The row's sender is the report's title (funnel: who = SourceName) and its subject is
// "<title> — <head>" (reports.run_report_source), so the name is that prefix; failing that, up to the last " — " as reports.py reads it.
export const nameAndRest = (title, name) => {
  const t = String(title || "").trim(), n = String(name || "").trim();
  if (n && t.toLowerCase().startsWith(n.toLowerCase())) return [t.slice(0, n.length), t.slice(n.length)];
  const i = t.lastIndexOf(" — ");
  return i > 0 ? [t.slice(0, i), t.slice(i)] : [t, ""];
};
// WHEN A REPORT LAST RAN IS ITS LAST RUN (walk 20: "never ran" on its row beside its own "last run · 1m ago" - Run now leaves no poll stamp)
export const lastRanAt = (source, lastRuns) => lastRuns?.[source?.SourceId]?.at || source?.LastPolledAt || null;
