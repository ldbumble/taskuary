// Who sits at the agents' desks in the game's office (AssistantGame).
const studioTaskIsLive = (task) => !!(task && (task.Session || task.RunStatus === "running"));
// WAITING IS THE BOARD'S RULE (B20): the game said "working · 21m" over agents the Board listed as waiting on you - a running session
// sitting at its prompt is waiting, not working. Same reading as ui.isWaiting (the server's verdict, else 45s of quiet) and the
// Board's blocked state; written here because node tests this file without the JSX
const asks = (s) => !!s && (s.waiting ?? (s.idle >= 45));
export const studioTaskWaits = (task, liveRow = null) => !!task && (task.Status === "waiting" || task.ReviewStatus === "pending" || task.State?.key === "blocked"
  || (liveRow?.kind === "session" && asks(liveRow)) || (!!task.Session?.alive && asks(task.Session)));

export function studioSeats(tasks = [], capacity = 4) {
  const count = Math.max(1, Math.min(8, Number(capacity) || 4));
  const live = tasks.filter(studioTaskIsLive);
  const waiting = tasks.filter((task) => !live.includes(task) && studioTaskWaits(task));
  const occupied = [...live, ...waiting].slice(0, count);
  return Array.from({ length: count }, (_, index) => occupied[index] || null);
}
