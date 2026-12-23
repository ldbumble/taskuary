// HOW LONG A MOVE TOOK HIM, PRESS TO READABLE (docs/plans/task-navigation-latency.md, step 0): the server's log says what its answer cost, never when
// the task could be read. Watched a frame at a time from the press and sent with the NEXT move (`was`) - never a request of its own. It names the
// press, the kind of move and task numbers: no words of his
const LONGEST = 30000;
let last = null;
export const takeMove = () => { const m = last; last = null; return m; };
// ...a task is readable once its page stands with neither its own wait nor its chat's in it, (the copy of it kept from last time reads too)
export const readable = (tid, doc = document) => { const p = doc.querySelector(`[data-tq-task-page="${tid}"]`);
  return !!p && !p.querySelector("[data-tq-task-loading], [data-tq-chat-reading]"); };
export function watchMove({ press, how, pressed, ahead = null }, { now = () => performance.now(), frame = requestAnimationFrame, seen = readable } = {}) {
  const ms = () => Math.round(now() - pressed), m = { press, how, queued: ms(), ahead, landed: null, answered: null, drawn: null };
  let tid = ahead, over = false;
  const end = () => { over = true; last = m; };
  const look = () => {
    if (over) return;
    if (tid && m.drawn == null && seen(tid)) m.drawn = ms();
    if (m.answered != null && (!tid || m.drawn != null) || ms() > LONGEST) return end();
    frame(look);
  };
  frame(look);
  // ...the row the answer brought: another than the one drawn at the press is waited for anew
  return { answered: (to) => { m.answered = ms(); m.landed = to || null; if (m.landed !== tid) { tid = m.landed; m.drawn = null; } }, failed: () => { over = true; } };
}
