import { checkBackOf, checkBackLine } from "./checkBack.js";
import { fmtDateTime, tsMs } from "./dates.js";

// The selected row describes an actual line in the open conversation.
// A future appointment is ordered by when it was set, never its due date.
export function taskActivity(task, items = []) {
  const due = checkBackOf(task);
  let latest = null;
  function offer(item, text, at, review) {
    const time = typeof at === "number" ? at * 1000 : tsMs(at);
    if (item.id && text && (!latest || time >= latest.time))
      latest = { id: item.id, text, time, review };
  }
  for (const item of items) {
    if (item.kind === "arrival") {
      const words = (item.words || item.subject || "").replace(/\s+/g, " ").trim().slice(0, 160);
      offer(item, [item.own ? "You" : item.who, words].filter(Boolean).join(": "), item.at);
    }
    if (item.kind === "press" && item.closes && ["done", "dropped"].includes(task.Status))
      offer(item, item.text, item.at);
    if (item.kind === "turn" && due && item.steps?.some((step) =>
      step.status === "completed" && /(?:^|__)check_back$/.test(step.name) && step.text?.startsWith(due.at.slice(0, 10))))
      offer(item, checkBackLine(due.at), item.ended || item.at);
    for (const card of item.kind === "card" ? [item] : item.cards || []) {
      const row = card.row;
      if (card.what !== "draft_reply" || !(card.view?.send === "sent" || row?.DeliveryState === "sent")) continue;
      const at = row?.DecidedAt || card.decided || row?.DeliveryAttemptedAt;
      if (at) offer(item, ["You replied", fmtDateTime(at)].filter(Boolean).join(" · "), at, card.review);
    }
  }
  return latest;
}

// Only mounted conversations have a jump target. Publish when the visible
// line changes, without rerendering the pile for every streamed token.
const open = new Map(), listeners = new Set();
export const watchActivity = (fn) => { listeners.add(fn); return () => listeners.delete(fn); };
export const currentActivity = (tid) => open.get(Number(tid));
export function showActivity(tid, activity) {
  const key = Number(tid);
  if (activity) open.set(key, activity);
  else open.delete(key);
  listeners.forEach((fn) => fn());
}
