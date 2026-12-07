// A SETTLED CARD'S REVIEW IS READ FROM THE CHAT (one transcript, pass 1): the chat's list carries each card's reviews as they stand on the card
// itself (chatlog._serve: `row`, a card of many's `rows`), so the task's own read sends only the reviews of cards still open, and every part of
// the page that asks a task's reviews - its rounds, what went, the letters - reads the settled ones from here: one road, one copy of a row.
import { useSyncExternalStore } from "react";

const held = new Map(), subs = new Set(), NONE = [];
const cardsIn = (x) => (x.kind === "card" ? [x] : x.kind === "turn" ? x.cards || [] : []);
// ...every review the list's cards carry, its own card's view on it
export const cardRows = (items) => (items || []).flatMap(cardsIn).flatMap((c) => [...(c.row ? [{ ...c.row, view: c.view }] : []), ...(c.rows || [])]);
const sig = (rs) => rs.map((r) => `${r.ReviewId}:${r.Status}:${r.view?.state || ""}:${r.view?.mark || ""}`).join("|");
// ...what the chat of task `tid` now lists: told only where a row of it changed, so a poll that moved nothing redraws nothing
export const noteChat = (tid, items) => {
  const id = Number(tid), rs = cardRows(items), was = held.get(id);
  if (!id || (was && sig(was) === sig(rs))) return;
  held.set(id, rs); subs.forEach((f) => f());
};
export const useChatRows = (tid) => useSyncExternalStore((f) => { subs.add(f); return () => subs.delete(f); }, () => held.get(Number(tid)) || NONE, () => held.get(Number(tid)) || NONE);
// ...the task's reviews: the open ones as its own read has them (`live`, the newer word on a card not yet settled), the rest from its chat
export const withChatRows = (live, chat) => {
  const have = new Set((live || []).map((r) => r.ReviewId));
  return [...(live || []), ...(chat || []).filter((r) => !have.has(r.ReviewId))].sort((a, b) => a.ReviewId - b.ReviewId);
};
