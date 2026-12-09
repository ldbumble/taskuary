// THE LIVE RUNS, READ ONCE FOR EVERY VIEW THAT SHOWS THEM (the owner, 2026-12-09: "if code is running for no reason it should be fixed" -
// /api/runs/live 4069 times in his log). The hand-raise watch read it every 8 s on every page, and the Board, Tasks, the Wall and the Studio
// each read it again every 3 s while they were up: five clocks asking one question. Now there is one read, asked when the socket says a
// run or a task moved (run-tail, task-changed - behind another tab too: the hand-raise rings BECAUSE he is elsewhere) and by itself only
// while a session at work can go quiet with no event (handraiseState.nextLook). With nothing live, or every session waiting on him, it asks nothing.
import api from "./api";
import { onLive } from "./live.js";
import { LOOK, nextLook } from "./handraiseState.js";

const subs = new Map();                  // fn -> close: a view that draws the runs' own lines follows a burst at 3 s, as its clock did
let timer = 0, quiet = 0, busy = false, again = false, off = null, last = null;
const read = async () => {
  if (busy) { again = true; return; }
  busy = true; clearTimeout(timer); timer = 0;
  try {
    const rows = (await api.get("/api/runs/live", { params: { lines: 4 } })).data?.data || [];
    last = rows;
    for (const fn of [...subs.keys()]) fn(rows);
    const ms = nextLook({}, rows, quiet); quiet += 1;
    if (ms != null && subs.size && !timer) timer = setTimeout(read, ms);
  } catch { /* the server is asleep: its coming back is said on the socket (hello) */ }
  busy = false;
  if (again) { again = false; read(); }
};
const listen = () => {
  off?.();
  const close = [...subs.values()].some(Boolean);
  off = subs.size ? onLive(["task-changed", "run-tail"], () => { quiet = 0; read(); }, { wait: close ? 300 : 1500, max: close ? 3000 : LOOK, hidden: true }) : null;
};
// `fn(rows)` at every read, and at once with the rows in hand. Returns its stop
export function watchRuns(fn, close = false) {
  subs.set(fn, close); listen();
  if (last && subs.size > 1) fn(last); else read();
  return () => { subs.delete(fn); listen(); if (!subs.size) { clearTimeout(timer); timer = 0; last = null; } };
}
// ...a watcher that saw something it must see twice (the hand-raise's unconfirmed change) asks for the next look itself
export const runsAgain = (ms) => { clearTimeout(timer); timer = setTimeout(read, ms); };
// the rows as a view draws them: three lines of each run's tail (the read brings the hand-raise's four)
export const byTask = (rows) => Object.fromEntries((rows || []).map((r) => [r.TaskId, r.tail?.length > 3 ? { ...r, tail: r.tail.slice(-3) } : r]));
