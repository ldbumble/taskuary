// AN FYI MADE A TASK IS UNDER TASKS, AND ONLY THERE (the owner, 2026-12-22: "make sure the make a task actually moves it to the task rail"): the
// rail's row is the task's. The batch card it was pressed in keeps the line, saying where it went ("Moved to Tasks · TQ-1290"), until the walk
// moves past that table - the batch read, Next, Back, another row opened. Page-only: a reload lets it go. The server never reads it with the
// batch (railwalk._effect, _settle_unmoved): it is the task now.
// `moved` is {key: {key, tid, ref, on}} - `on` the table's key at the press.
import { levelOf } from "./funnelPile.js";

export const refOf = (tid, ref) => ref || (tid ? `TQ-${String(tid).padStart(4, "0")}` : "");
// the row the press was made on, if it was an FYI: the rail's, or the batch's own line on the table
export function movedEntry(key, tid, ref, rail, cur) {
  if (!key || !tid) return null;
  const row = (rail || []).find((i) => i.key === key) || (cur?.items || []).find((i) => i.key === key) || (cur?.key === key ? cur : null);
  return row && levelOf(row) === "fyi" && !row.tid ? { key, tid: Number(tid), ref: refOf(tid, ref), on: cur?.key || key } : null;
}
// does the table still hold it: the batch it was pressed in, or the task it became, put up at its place (W49)
export const holds = (cur, m) => !!cur && ([cur.key, ...(cur.aliases || []), ...(cur.members || [])].some((k) => k === m.on || k === m.key || k === `task:${m.tid}`)
  || (!cur.members && Number(cur.tid) === m.tid));
const only = (moved, keep) => { const out = Object.fromEntries(Object.entries(moved || {}).filter(([, m]) => keep(m)));
  return Object.keys(out).length === Object.keys(moved || {}).length ? moved : out; };
// ...kept while the table holds it; with nothing on the table (a move in flight) it waits
export const keepHeld = (moved, cur) => (cur ? only(moved, (m) => holds(cur, m)) : moved);
// ...and let go with the table a press puts down
export const dropHeld = (moved, cur) => (cur ? only(moved, (m) => !holds(cur, m)) : moved);
