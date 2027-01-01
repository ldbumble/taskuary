// One socket for the Timeline, Board and Studio. The terminal already speaks WebSocket;
// this one pushes feed-changed / ingest-status / task-changed / run-tail so those views refetch only
// when something actually moved. Hand-raise notifications keep their own timer: they
// fire BECAUSE you are on another tab.
//
// Hidden windows stay subscribed (cheap) but do not refetch; showing the tab plays
// the deferred event. A dropped socket reconnects, then sends hello so nothing is missed.
// While it is down a slow fallback keeps the screen from freezing.

import { covers, mine, oldestRead, stampOf } from "./liveSeq.js";
import { rested } from "./wrote.js";

const DEMO = (typeof import.meta !== "undefined" && import.meta.env && import.meta.env.VITE_DEMO === "1");

const subs = new Set();
let ws = null;
let retry = 0;
let timer = 0;
let fallback = 0;
// THE PAGE'S FIRST HELLO IS NEWS ONLY TO A READ OLDER THAN THE SOCKET (the load walk, 2026-12-10: a filled home drawn in 5.7 s, 59 requests).
// The socket was opened by the first listener to mount and its hello named no stamp, so every listener took it as "everything moved" and
// asked again what it had read a moment before - the rail, the Assistant's chat, the bell, capabilities, the runs, since - and the rows read
// ahead were let go. The socket is up before the page reads (main.jsx) and its hello says the newest write as it came up (server
// live.serve): once the reads on their way are back, a hello stamped no later than the oldest of them (liveSeq.oldestRead) wakes nobody -
// each began under the socket. A socket that comes BACK is always news: what it missed while down includes wake-ups that carry no stamp
let greeted = false;

function visible() {
  return typeof document === "undefined" || document.visibilityState !== "hidden";
}

// ...`path`: another socket of this server's, opened the same way (livevoice.js)
export function url(path = "/api/events/ws") {
  const t = typeof localStorage === "undefined" ? "" : localStorage.getItem("taskuary_token");
  const proto = typeof location === "undefined" ? "ws:" : (location.protocol === "https:" ? "wss:" : "ws:");
  const host = typeof location === "undefined" ? "127.0.0.1" : location.host;
  return `${proto}//${host}${path}${t ? `?token=${encodeURIComponent(t)}` : ""}`;
}

function fanout(ev) {
  for (const s of [...subs]) {
    if (s.want.size && ev.type !== "hello" && !s.want.has(ev.type)) continue;
    s.got(ev);
  }
}

function armFallback() {
  if (DEMO || fallback) return;
  fallback = setInterval(() => {
    if (ws && ws.readyState === 1) return;
    fanout({ type: "hello" });
  }, 60000);
}

// ...A SERVER BACK FROM A RESTART IS HEARD WITHIN A SECOND (locked rule 7; both engines' eval round: after a restart his press reached its card
// 18 s late - the socket's retry had doubled out to 15 s while the server was down, and nothing on the page heard it come back). The server
// is this computer's own: trying it again every second while it is down costs nothing
export const RECONNECT_MAX = 1000;
export const reconnectIn = (n) => Math.min(RECONNECT_MAX, 250 * (2 ** n));
function schedule() {
  clearTimeout(timer);
  const ms = reconnectIn(retry);
  retry += 1;
  timer = setTimeout(connect, ms);
}

export function connect() {
  if (DEMO || typeof WebSocket === "undefined") return;
  if (ws && (ws.readyState === WebSocket.CONNECTING || ws.readyState === WebSocket.OPEN)) return;
  try { ws = new WebSocket(url()); } catch { schedule(); armFallback(); return; }
  ws.onopen = () => { retry = 0; if (fallback) { clearInterval(fallback); fallback = 0; } };
  ws.onmessage = (e) => {
    let ev; try { ev = JSON.parse(e.data); } catch { return; /* a non-JSON frame is not one of ours */ }
    if (ev.type !== "hello" || greeted) return fanout(ev);
    greeted = true;
    rested(() => { if (!covers(oldestRead(), { seq: stampOf(ev) })) fanout(ev); });
  };
  ws.onclose = () => { ws = null; schedule(); armFallback(); };
  ws.onerror = () => { try { ws.close(); } catch { /* already gone */ } };
}

// THE TASKS AN EVENT NAMES (live._merged): every task its window touched, or null when it named none - then it is about all of them.
// A task open on the screen re-read itself on every task-changed, so each mail landing on OTHER work re-read the open task and its
// waiting room (the intake walk, 2026-10-26).
export const taskIdsOf = (ev) => {
  const ids = Array.isArray(ev?.task_ids) ? ev.task_ids : ev?.task_id != null ? [ev.task_id] : null;
  return ids ? ids.map(Number).filter(Boolean) : null;
};
export const touches = (ev, tid) => { const ids = taskIdsOf(ev); return !ids || ids.includes(Number(tid)); };

// Whether pushes are arriving right now: a safety poll only needs to run when they are not.
export function liveUp() {
  return !!ws && ws.readyState === 1;
}

// Keep the socket up for the whole page, not only while Timeline is mounted (that tab
// unmounts when you open Board, and tearing the socket down with it was the old bug).
export function holdLive() {
  connect();
  return () => {};
}

// `{wait, max}` coalesces a burst into one call. A sync lands rows several times a second and every
// listener that refetches per row is doing the same expensive read dozens of times. A plain trailing
// debounce is not enough on its own: while the rows keep landing the timer keeps being pushed out, so
// a chatty agent starved the refresh entirely until its 30-second safety poll came round (2026-09-10
// audit). `max` is the ceiling - after that long waiting, the next event goes straight through.
// ...and `wait` may be a function of the event: the rail waits out a burst of the page's OWN presses (their answers bring the rows) and
// reads anything else at once - an event that waits for nothing sends the burst it joins straight through.
// ...`hidden`: heard behind another tab too - the hand-raise watch rings BECAUSE he is elsewhere (handraise.js)
// ...`only`: the events that are this listener's at all (a task's chat: those that touch its task) - another's never joins or flushes its burst
export function onLive(kinds, fn, opts) {
  const want = new Set(!kinds ? [] : (typeof kinds === "string" ? [kinds] : kinds));
  const waitOf = typeof opts?.wait === "function" ? opts.wait : () => Number(opts?.wait) || 0, max = Number(opts?.max) || 0;
  let dirty = false, coalesce = 0, waitingSince = 0, lastAt = 0, burst = null;
  // the callback is told when its burst began and when its newest event arrived, so a listener
  // that already refetched after the newest event can tell it has nothing left to fetch - and (liveSeq.js) the newest write stamp
  // of the burst, null when any of it was unstamped, and whether every event in it was this page's own
  const note = (ev) => {
    const s = stampOf(ev);
    burst = !burst ? { seq: s, mine: mine(ev) } : { seq: burst.seq == null || s == null ? null : Math.max(burst.seq, s), mine: burst.mine && mine(ev) };
  };
  const fire = (ev) => {
    const meta = { firstAt: waitingSince || lastAt, lastAt, ...(burst || { seq: null, mine: false }) };
    clearTimeout(coalesce); coalesce = 0; waitingSince = 0; burst = null; fn(ev, meta);
  };
  // a burst's moment moves later with each event while it trails (a plain `wait`, or a burst that is all this page's own); one with
  // anything else in it keeps the soonest moment any of its events asked for
  const trails = typeof opts?.wait !== "function";
  let dueAt = 0;
  const got = (ev) => {
    if (opts?.only && ev.type !== "hello" && !opts.only(ev)) return;
    if (!visible() && !opts?.hidden) { dirty = true; return; }
    dirty = false;
    lastAt = Date.now();
    const wait = waitOf(ev);
    if (!wait && !coalesce) return fn(ev, { firstAt: lastAt, lastAt, seq: stampOf(ev), mine: mine(ev) });
    note(ev);
    if (!waitingSince) waitingSince = Date.now();
    if (!wait || (max && Date.now() - waitingSince >= max)) return fire(ev);
    const at = lastAt + wait;
    dueAt = !coalesce || trails || burst.mine ? at : Math.min(dueAt, at);
    clearTimeout(coalesce);
    coalesce = setTimeout(() => fire(ev), Math.max(0, dueAt - Date.now()));
  };
  const rec = { want, got };
  subs.add(rec);
  connect();
  const onVis = () => {
    if (visible() && dirty) { dirty = false; fn({ type: "hello" }); }
  };
  if (typeof document !== "undefined") document.addEventListener("visibilitychange", onVis);
  return () => {
    subs.delete(rec);
    clearTimeout(coalesce);
    if (typeof document !== "undefined") document.removeEventListener("visibilitychange", onVis);
  };
}

// A TASK'S OWN READ (its chat's one list, server _chat_read) hears only the events that touch it, and A BURST OF THIS TAB'S OWN WRITES - its
// press's, and the turn that press woke - is read ONCE, after it (the owner, 2026-12-09: an invite's Accept read /conversation and /assistant
// ten times in five seconds, the chat drawn again at each): the press's answer already drew its card. Anything else is read at once
export const OWN_BURST_MS = 1500;
export const onTask = (tid, kinds, fn) => onLive(kinds, (ev) => fn(ev), { only: (ev) => touches(ev, tid), wait: (ev) => (mine(ev) ? OWN_BURST_MS : 0), max: 5000 });

// Tests poke the dirty/visible gate without standing up a socket.
export function __testFanout(ev) {
  fanout(ev);
}

export function __testReset() {
  if (ws) {
    ws.onclose = null; ws.onerror = null; ws.onmessage = null; ws.onopen = null;
    try { ws.close(); } catch { /* already gone */ }
  }
  ws = null; greeted = false;
  retry = 0;
  clearTimeout(timer); timer = 0;
  if (fallback) { clearInterval(fallback); fallback = 0; }
  subs.clear();
}
