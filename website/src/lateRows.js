/* A LONG CHAT OPENS AS A SHORT ONE DOES (the owner, 2026-12-15: "opening a task must be just a read and a draw"; his live app, 2026-12-17: Next
   and Back onto a chat of 135 rows held the page 2-3 s - every row drawn in one beat, his press's own feedback behind it). What a chat draws as
   it opens is what he can see: the rows at its foot, the card that waits on his press and the turn at work. Every row above them stands as its
   room alone - the height it last had, as a row far off screen already does (generalWorkspace.css, --tq-row-kept) - and is drawn in the moments
   after, a few at a time from the foot up, or at once when it comes near the view (GeneralWorkspace). Nothing he sees differs: a row is drawn
   before it can be in sight. No React, no DOM of its own beyond the two elements it is handed: it runs under bare node. */
export const SOON = 6;        // the rows at a chat's foot drawn as it opens (the last five are always laid out: generalWorkspace.css)
export const SLICE = 24;      // ...and how long the rest are drawn for at a time, in ms: under what he can feel, a row's own draw on top
const cardsIn = (x) => (x.kind === "card" ? [x] : x.kind === "turn" ? x.cards || [] : []);
// ...what he may be shown or asked at the open, wherever it stands: a card that waits on his press or carries his step, a turn at work
// ...read of the row as it is NOW, at every draw (`standsNow`): a row that waited to be drawn and has since raised a card or gone to work is drawn
// at once, where the agent needs him - never left as its room until its turn in the idle draws comes
export const standsNow = (x) => x.state === "working" || x.state === "starting" || cardsIn(x).some((c) => c.status === "pending" || c.step);
// -> the ids of the rows that wait to be drawn (a Set of strings). `from`: where the chat's own rows start (chatStream.runFold: the rows
// before it are inside a fold, drawn when he opens it)
// ...nor is the row the chat opens on ever late (chatStream.openRow: its newest row that is not a card's own row) - under a long tail of settled
// cards it stands above the foot, and as a room the chat opened on a card instead of the reply
export const lateRows = (items, from = 0, soon = SOON) => { const all = items || [], reply = all.findLastIndex((x) => x.kind !== "card");
  return new Set(all.slice(from, Math.max(from, all.length - soon)).filter((x) => !standsNow(x) && x !== all[reply]).map((x) => String(x.id))); };
// ...the next of them to draw, from the foot up; rows the list no longer holds are let go with them - and a row whose steps have not come yet
// (`unread`: the open brings a long chat's newest part, chatlog._part) waits as its room until the read that brings them
export const nextLate = (late, items, n = 1) => { const out = [], here = new Set((items || []).map((x) => String(x.id)));
  for (let i = (items || []).length - 1; i >= 0 && out.length < n; i -= 1) if (!items[i].unread && late.has(String(items[i].id))) out.push(String(items[i].id));
  return [...out, ...[...late].filter((id) => !here.has(id))]; };
// ...`late` without `ids`: the same Set where none of them waited, so nothing is drawn again for it
export const drawn = (late, ids) => (late && ids.some((id) => late.has(id)) ? new Set([...late].filter((id) => !ids.includes(id))) : late);
// ...and those that stand within half a view's height of the view: drawn before the next paint. `pad`: how far outside it counts
export const lateNear = (view, root, pad = (view?.clientHeight || 0) / 2) => {
  const rows = [...(root?.querySelectorAll?.(":scope > [data-tq-late]:not([data-tq-unread])") || [])];
  if (!view || !rows.length) return [];
  const { top, bottom } = view.getBoundingClientRect();
  return rows.filter((r) => { const b = r.getBoundingClientRect(); return b.bottom > top - pad && b.top < bottom + pad; }).map((r) => r.getAttribute("data-tq-item"));
};
// ...a row held by what stood for it (its room, gone once it is drawn) is the row drawn in its place: the same row, by its id
export const rowNow = (root, was) => { const id = was?.isConnected === false && was.getAttribute?.("data-tq-item");
  return (id && [...(root?.children || [])].find((r) => r.getAttribute("data-tq-item") === id)) || was; };
// ...at a moment the page has nothing else to do, soon either way: `f(left)` - how many ms of that moment are left (never more than SLICE of
// it, nor than the browser says its idle time is). -> its cancel
export const whenIdle = (f, w = globalThis) => { const idle = typeof w.requestIdleCallback === "function", now = () => w.performance.now();
  const run = (d) => { const t = now(); f(() => Math.min(SLICE - (now() - t), d?.timeRemaining ? d.timeRemaining() : Infinity)); };
  const id = idle ? w.requestIdleCallback(run, { timeout: 400 }) : setTimeout(run, 30);
  return () => (idle ? w.cancelIdleCallback(id) : clearTimeout(id)); };
