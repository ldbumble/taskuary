import React, { useLayoutEffect, useRef } from "react";

// THE DAY'S ROOM, HELD (2026-10-20): the meetings, the counts and the since-line land moments after the Walk row draws, and
// each pushed it down under a reaching pointer. While any of them is still loading, the region above the row keeps the height
// it settled at last time at this width - this browser's memory, so a first load has none and draws as before. Settled, the
// region is its own height again, and the page looks exactly as it did.
// ...AND EACH PANE HOLDS ITS OWN (2026-12-25): with the whole held and its parts not, today's tokens landing still pushed the calendar and
// the open tasks down inside it. `name` says whose height it is; the day's whole has none
const KEY = "taskuary_day_height_live";
const keyOf = (name) => (name ? `${KEY}:${name}` : KEY);
const heights = (name) => { try { return JSON.parse(window.localStorage.getItem(keyOf(name)) || "{}") || {}; } catch { return {}; } };

export default function DayRoom({ name = "", settled, children }) {
  const ref = useRef(null);
  useLayoutEffect(() => {
    const el = ref.current, w = () => String(Math.round(el.clientWidth / 10) * 10);
    if (!el) return undefined;
    if (!settled) { const h = heights(name)[w()]; el.style.minHeight = h ? `${h}px` : ""; return undefined; }
    el.style.minHeight = "";
    const save = () => {
      if (el.querySelector("details[open]")) return;              // the tokens opened to read are not the room the next load needs
      const { [w()]: _, ...rest } = heights(name);   // newest last, a handful of widths kept
      try { window.localStorage.setItem(keyOf(name), JSON.stringify(Object.fromEntries([...Object.entries(rest).slice(-7), [w(), Math.round(100 * el.getBoundingClientRect().height) / 100]]))); } catch { /* memory only */ }
    };
    save();
    const ro = new ResizeObserver(save); ro.observe(el);
    return () => ro.disconnect();
  }, [settled, name]);
  return <div ref={ref} className={name ? "tq-day-room" : "tq-day-hold"} data-tq-day-room={name || undefined}>{children}</div>;
}
