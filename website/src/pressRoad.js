// A PRESS NEVER HOLDS ITS REQUEST (server pressroad.py). Every write this page sends says it can hear the result by push
// (`Prefer: respond-async`). One whose act is not done at once is answered 202 `{working, press}`, and what came of it - its status and
// its answer, exactly as its request would have given them - arrives on the socket as a `press` event (live.js). The caller's promise
// settles with that, so every place that awaits a press reads what it always read. A push this page missed (the socket down, the tab
// hidden, an answer too big to ride it) is read from GET /api/presses/<id>.
import { onLive, liveUp } from "./live.js";

export const PREFER = "respond-async";
export const isPress = (c) => !/^(get|head|options)$/i.test(c?.method || "get") && (!c?.responseType || c.responseType === "json");
export const working = (r) => r?.status === 202 && isPress(r.config) && !!r.data?.working && typeof r.data?.press === "string";

const waiting = new Map();   // press id -> its promise's resolve
const early = new Map();     // a result that beat its own 202 to the page: press id -> event
let read = null, heard = false, poll = 0, ticks = 0;
// A PUSH CAN BE LOST WITH THE SOCKET UP (a real walk, 2026-12-10: a move answered 202, its push never came, no read was ever asked, and the
// page waited on it for good - every press behind it with it). So a press still waiting is read: every tick while the socket is down, every
// fifth (10 s) while it is up - the push stays the fast road, and no press waits on it alone
export const due = (up, n) => !up || n % 5 === 0;

function settle(id, status, data) {
  const done = waiting.get(id);
  if (!done) return;
  waiting.delete(id);
  if (!waiting.size) { clearInterval(poll); poll = 0; }
  done({ status, data });
}
const ask = (id) => read(id).then((r) => { if (!(r.status === 202 && r.data?.working)) settle(id, r.status, r.data); }, () => {});
const askAll = () => [...waiting.keys()].forEach(ask);

// `reader(id)` -> Promise<{status, data}>: GET /api/presses/<id>, whatever its status
export function hear(reader) {
  read = reader;
  if (heard) return;
  heard = true;
  onLive(["press"], (ev) => {
    if (ev.type === "hello") return askAll();          // the socket came back, or the tab was shown: what it missed is read
    if (!("body" in ev)) return waiting.has(ev.id) && ask(ev.id);
    if (waiting.has(ev.id)) return settle(ev.id, ev.status, ev.body);
    early.set(ev.id, ev);
    if (early.size > 20) early.delete(early.keys().next().value);
  });
}

export function pressed(id) {
  return new Promise((resolve) => {
    waiting.set(id, resolve);
    const ev = early.get(id);
    if (ev) { early.delete(id); return settle(id, ev.status, ev.body); }
    if (!poll) { ticks = 0; poll = setInterval(() => { ticks += 1; if (due(liveUp(), ticks)) askAll(); }, 2000); }
  });
}

export function __testReset() { waiting.clear(); early.clear(); clearInterval(poll); poll = 0; read = null; }
