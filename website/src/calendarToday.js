// Today's meetings, drawn the moment the page is: the strip used to fetch on mount and pop in a beat
// later, pushing the day's summary down under it (the owner, 2026-09-23: "the calendar widget does not
// load right away and then reloads with it. Show it right away"). The last answer is kept - in memory
// for a tab switch, in the browser for a reload - and shown at once while a fresh one is fetched. Only
// TODAY's answer is ever shown: a stale day's meetings are worse than none.
import { useEffect, useState } from "react";
import api from "./api.js";

const KEY = "taskuary_calendar_today";
const today = () => new Date().toLocaleDateString("en-CA");        // YYYY-MM-DD, local
let held = null, flight = null;
const subs = new Set();

const saved = () => {
  try { const v = JSON.parse(window.localStorage.getItem(KEY) || "null"); return v?.date === today() && !v.pending && (v.off || v.events?.length || v.sources?.length) ? v : null; }
  catch { return null; }
};
const keep = (data) => {
  held = data;
  try { if (!data.pending) window.localStorage.setItem(KEY, JSON.stringify(data)); } catch { /* private window: memory only */ }
  subs.forEach((f) => f(data));
};

export const cachedToday = () => (held?.date === today() ? held : (held = saved()));

// `fresh`: an answer that landed this many ms ago is still today's - each view that draws the day (the strip, the opener, the rail)
// asked again as it mounted, a beat after the last had its answer: two or three GETs at every start (the overnight setup walk, 2026-10-26)
let landed = 0, retry = null, delay = 1000;
function retryPending() {
  if (retry || !subs.size) return;
  retry = setTimeout(() => {
    retry = null;
    if (subs.size && !document.hidden) refreshToday();
  }, delay);
  delay = Math.min(15000, delay * 2);
}
export function refreshToday(fresh = 0) {
  if (fresh && cachedToday() && !held.pending && Date.now() - landed < fresh) return Promise.resolve();
  if (!flight) flight = api.get("/api/calendar/today")
    .then(({ data }) => {
      if (data?.pending) {
        keep({ date: data.date || today(), events: [], pending: true });
        retryPending();
        return;
      }
      landed = Date.now();
      clearTimeout(retry);
      retry = null;
      delay = 1000;
      keep({ ...data, date: data?.date || today() });
    })
    .catch(() => {
      if (!cachedToday() || held.pending) keep({ date: today(), events: [], errors: ["Calendar request failed."] });
    })
    .finally(() => { flight = null; });
  return flight;
}

export function useCalendarToday() {
  const [data, setData] = useState(cachedToday);
  useEffect(() => {
    subs.add(setData);
    refreshToday(10000);
    return () => {
      subs.delete(setData);
      if (!subs.size) { clearTimeout(retry); retry = null; delay = 1000; }
    };
  }, []);
  return data;
}
