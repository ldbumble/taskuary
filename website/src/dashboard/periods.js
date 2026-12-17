import { aggregate, dayOf, daysAgo, groupBy, localDay, OTHER } from "./slice.js";

const DAY = 86400000;
const dayNumber = (day) => Date.parse(day + "T00:00:00Z") / DAY;
const iso = (number) => new Date(number * DAY).toISOString().slice(0, 10);
const dated = (rows, date) => rows.filter(r => {
  const day = dayOf(r[date]), n = dayNumber(day);
  return Number.isFinite(n) && iso(n) === day;
});
const groups = (rows, c) => groupBy(rows, c.x, c.agg, c.y, { limit: Math.min(12, Math.max(2, Number(c.limit) || 6)) })
  .map(g => ({ ...g, key: g.key === OTHER ? "Other categories" : g.key }));

// Bucket by calendar days, independent of the length of a daylight-saving day.
// Keep original records on every mark. An absent measurement is not a measured zero.
export function matrix(rows, c, date, days, now) {
  const records = dated(rows, date).filter(r => !days || (dayOf(r[date]) >= daysAgo(days - 1, now) && dayOf(r[date]) <= localDay(now)));
  if (!records.length) return null;
  const dates = records.map(r => dayOf(r[date])).sort();
  const first = dayNumber(days ? daysAgo(days - 1, now) : dates[0]);
  const last = dayNumber(days ? localDay(now) : dates.at(-1));
  const span = last - first + 1;
  const step = span <= 14 ? 1 : Math.ceil(span / 14);
  const bins = Array.from({ length: Math.ceil(span / step) }, (_, i) => ({
    start: iso(first + i * step), end: iso(Math.min(last, first + (i + 1) * step - 1)),
  }));
  const series = groups(records, c).map(g => {
    const cells = bins.map(() => []);
    for (const row of g.rows) cells[Math.floor((dayNumber(dayOf(row[date])) - first) / step)].push(row);
    return { ...g, cells: cells.map(rs => ({ rows: rs, value: aggregate(rs, c.agg, c.y) })) };
  });
  const peak = Math.max(...series.flatMap(g => g.cells.map(cell => Math.abs(cell.value || 0))));
  return { series, bins, peak, step };
}

export function comparePeriods(all, c, date, days, now) {
  const start = days && daysAgo(days - 1, now), before = days && daysAgo(2 * days - 1, now);
  const kept = dated(all, date).filter(r => !days || (dayOf(r[date]) >= before && dayOf(r[date]) <= localDay(now)));
  const previous = r => days && dayOf(r[date]) < start;
  const hasPrior = kept.some(previous);
  const series = groups(kept, c).map(g => {
    const rows = g.rows.filter(r => !previous(r)), prior = g.rows.filter(previous);
    const value = aggregate(rows, c.agg, c.y), was = hasPrior ? aggregate(prior, c.agg, c.y) : null;
    return { key: g.key, rows, prior, value, was, change: value == null || was == null ? null : value - was };
  });
  return { series, hasPrior, max: Math.max(0, ...series.flatMap(g => [Math.abs(g.value || 0), Math.abs(g.was || 0)])) };
}

export function timeline(rows, date, limit) {
  const sorted = dated(rows, date).sort((a, b) => String(b[date]).localeCompare(String(a[date])));
  const byDay = new Map();
  for (const row of sorted.slice(0, Math.min(50, Math.max(1, Number(limit) || 6)))) {
    const key = dayOf(row[date]);
    if (!byDay.has(key)) byDay.set(key, []);
    byDay.get(key).push(row);
  }
  return [...byDay];
}
