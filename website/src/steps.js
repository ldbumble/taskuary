// WHAT BACK GOES BACK TO, DECIDED HERE ALONE: what was on the screen just before this, as it was, step by step (the owner, 2026-12-31: "it's also
// confusing what back goes back to"). It was the row ABOVE on the rail - after a click, a search or a heading that is somewhere he never was - and on an
// item off the rail it was the browser's own history: two answers under one button. railwalk keeps the same steps for the phone, and for a reload.
//   a step     an item that was on the table ({ card }), or the full-screen view he opened one from ({ place }: the Board, MetaChat)
//   no step    a page opened over the item (Settings, Reports): it lies on top, and its own Back takes it off
//   forgotten  an item he closed (the owner, 2026-12-26: "it went back to closed task.. something is wrong"). One read, put away with a date or handed
//              to an agent is still what he was looking at: Back shows it, reads nothing and reopens nothing
import { madeHere, sameRow } from "./funnelPile.js";
import { placeLabel } from "./appLinks.js";

export const NONE = { on: null, behind: [] };
const DEEP = 30;                                     // railwalk.STEPS
// one item by any of its keys, or by its task - a task's row is renamed as it moves (review:, agent:, task:). An idea or a report is itself, never the task it names
export const sameItem = (a, b) => sameRow(a, b) || (!!a?.tid && Number(a.tid) === Number(b?.tid) && !madeHere(a) && !madeHere(b));
const same = (a, b) => !!a && !!b && (a.place || b.place ? a.place === b.place : sameItem(a.card, b.card));

// THE SCREEN AS IT STANDS (`now`: a step, or null with nothing on the table). Another item in view puts the one before it a step behind; the last one
// in view again is that step taken back - its press failed, or (`popped`) the window's own Back brought it. `via`: the full-screen view he opened
// this item from, a step between the two - told only as the item comes up, or the item he had left under that view would be one more step after it
export const seen = (t, now, { popped = false, via = null } = {}) => {
  if (same(t.on, now)) return t.on === now || t.on.card === now.card ? t : { ...t, on: now };
  if (!t.on && !now) return t;
  if (now && (!t.on || popped) && same(t.behind.at(-1), now)) return { on: now, behind: t.behind.slice(0, -1) };
  return { on: now, behind: [...t.behind, t.on, now && via && { place: via }].filter(Boolean).slice(-DEEP) };
};
// ...one press of Back: `on` from then
export const stepBack = (t) => ({ on: t.behind.at(-1) || null, behind: t.behind.slice(0, -1) });
// ...an item he closed is no step, wherever it stands
export const forget = (t, card) => ({ on: same(t.on, { card }) ? null : t.on, behind: t.behind.filter((s) => !same(s, { card })) });
// where Back goes, in words: the button's hover, read before it is pressed
export const stepName = (s) => (!s ? "" : s.place ? placeLabel(s.place) : s.card.kind === "fyis" ? `${(s.card.members || s.card.items || []).length} FYI` : s.card.title || s.card.ref || "");
