// WHAT A PAGE OPENS WITH, READ BEFORE IT IS OPENED (the owner, 2026-12-25: "get the loading to be instant"). A page asked the server for its
// lists once it was drawn, and stood on a spinner while they came. They are asked for as the pointer reaches what opens it (pageAhead.js),
// and the first screen's by index.html before the bundle runs. The page asks as it always did: api.js hands it the answer already here.
//
// NEVER AN OLD ANSWER: one is held a few seconds, given once, and all of them are let go as anything is written - here (api.js) or
// anywhere the live socket tells of (main.jsx). Whoever asks next reads the server.
import { isWrite } from "./wrote.js";
export const HOLD = 3000, EARLY = 15000;       // ...the first screen's wait out a bundle that is slow to come
let held = new Map();                          // url -> { at, hold, p }
const fresh = (e, share = 1) => !!e && Date.now() - e.at < e.hold * share;
// `read(url)` -> the answer's promise. One over half its time held is asked again: a press must not find it just gone
export const readAhead = (urls, read) => {
  for (const url of urls) {
    if (fresh(held.get(url), 0.5)) continue;
    const e = { at: Date.now(), hold: HOLD, p: read(url) };
    e.p.catch(() => { if (held.get(url) === e) held.delete(url); });
    held.set(url, e);
  }
};
export const takeAhead = (url) => {
  const e = held.get(url); held.delete(url);
  if (e?.hold === EARLY && ![...held.values()].some((x) => x.hold === EARLY)) used();
  return fresh(e) ? e.p : null;
};
export const letGo = () => { held.clear(); };
// ...and the page's own first read finds it (api.js, an axios request interceptor): one that failed is asked again, and a write lets every one
// of them go as it is sent
export const heardAhead = (c, axios) => {
  if (isWrite(c)) letGo();
  const p = c.method === "get" && !c.ahead && !c.responseType ? takeAhead(axios.getUri(c)) : null;
  if (p) { const send = c.adapter; c.adapter = () => p.catch(() => axios.getAdapter(send)(c)); }
  return c;
};
// index.html's own reads, { url: promise of an axios-shaped answer }, taken in as the bundle starts; `at` is when the page began
export const takeEarly = (w, at, seen) => {
  for (const [url, p] of Object.entries(w.__tqEarly || {})) { held.set(url, { at, hold: EARLY, p }); seen(p); }
  const all = Object.entries(w.__tqEarly || {}), of = (list) => Promise.allSettled(list.map(([, p]) => p));
  early = of(all); body = of(all.filter(([url]) => /^\/api\/(funnel\/pile|concierge)\b/.test(url)));
  delete w.__tqEarly;
};
let early = Promise.resolve(), body = early, used;
export const earlyIn = () => early;            // ...told once every one of them has come, or failed
export const earlyBody = () => body;           // ...once the two that are most of the screen have, the rail and the chat
export const earlyUsed = new Promise((r) => { used = r; });   // ...and once the page has asked for the last of them
export const earlyOver = () => { for (const [url, e] of held) if (e.hold === EARLY) held.delete(url); };     // ...and once it is drawn, what it had no use for is no later page's
