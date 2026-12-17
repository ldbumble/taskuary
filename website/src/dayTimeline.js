import { clock, tsMs } from "./dates.js";

// A cold calendar cache reports pending with empty sources, even for connected accounts.
export function agendaState(day) {
  if (day?.off) return null;
  if (!day || day.pending) return "loading";
  if (day.events?.length) return "ready";
  if (day.errors?.length) return "error";
  if (!Array.isArray(day.sources)) return "loading";
  return day.sources.length ? "empty" : "none";
}

const HOUR = 3600000;
export function duration(ms) {
  const minutes = Math.round(ms / 60000);
  return [minutes >= 60 && Math.floor(minutes / 60) + "h", minutes % 60 && (minutes % 60) + "m"].filter(Boolean).join(" ");
}

// Round the countdown up so a meeting in its last seconds never reads "0m left".
export function relativeMeeting(item, now) {
  const left = (until) => duration(Math.ceil((until - now) / 60000) * 60000);
  if (item.start > now) return "Starts in " + left(item.start);
  if (item.end > now) return left(item.end) + " left";
  return item.end > item.start ? "Finished" : "";
}

// Times come from the same configured clock as the rest of the app. Only known
// intervals contribute to scheduled time, and parallel meetings count once.
export function dayTimeline(today, now) {
  const entries = today.events.map((event) => {
    const start = event.all_day ? 0 : tsMs(event.start);
    const end = start && tsMs(event.end);
    const key = JSON.stringify([event.mailbox, event.start, event.subject, event.link]);
    return { event, start, end: end > start ? end : start, key };
  }).sort((a, b) => a.start - b.start);
  const meetings = entries.filter((e) => e.start);
  const next = meetings.find((e) => e.end > now);
  const current = next || meetings.at(-1) || entries[0];
  // Keep the scale on this date, including on daylight saving changeovers.
  const date = today.date || meetings[0]?.event.start.slice(0, 10);
  const first = tsMs(date + " 08:00");
  const midnight = tsMs(date + " 23:59") + 60000;
  const origin = first + 4 * HOUR * Math.floor((Math.min(first, ...meetings.map((e) => e.start), now) - first) / (4 * HOUR));
  const finish = Math.max(first + 12 * HOUR, ...meetings.map((e) => Math.min(midnight, e.end)), now);
  const span = Math.ceil((finish - origin) / (4 * HOUR)) * 4 * HOUR;
  const percent = (at) => 100 * (at - origin) / span;
  const ticks = Array.from({ length: 5 }, (_, i) => clock(new Date(origin + i * span / 4)).replace(":00", ""));
  let until = 0, scheduled = 0;
  const lanes = [];
  for (const m of meetings) {
    const stop = Math.min(m.end, midnight);
    scheduled += Math.max(0, stop - Math.max(m.start, until));
    until = Math.max(until, stop);
    const lane = lanes.findIndex((end) => end <= m.start);
    m.lane = lane === -1 ? lanes.length : lane;
    lanes[m.lane] = m.end;
    m.left = percent(m.start);
    m.width = Math.max(0, percent(stop) - m.left);
    m.state = m.start > now ? "upcoming" : m.end > now ? "live" : "past";
  }
  return { entries, current, meetings, scheduled, ticks, nowAt: percent(now), lanes: lanes.length };
}
