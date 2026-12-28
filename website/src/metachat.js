// WHAT METACHAT SHOWS OF ITS ONE READ (GET /api/metachat, taskuary/metachat.py), kept apart from its drawing (MetaChatView.jsx): which decision
// its waiting line advertises, what its history holds, and which card of a task's chat a decision is.
import { plural } from "./timeWords.js";

// ...the decision on his table is not "waiting" a second time over the box; the first of the others is the one advertised, in the server's order
export const waitingOf = (decisions = [], now = null) => { const rest = decisions.filter((d) => d.id !== now); return { next: rest[0] || null, others: Math.max(0, rest.length - 1), rest }; };

// WHAT SHOW DOES TO THE HISTORY: the decision comes at its foot and is the one on his table - one card waits there at a time, as in a task's chat
// (locked rule 8). One already on the table stays where it is; one he put down waiting comes back to the foot, never twice
export const showIn = (history = [], d) => (history.at(-1)?.id === d.id ? history : [...history.filter((x) => x.id !== d.id), d]);
// ...of the history only a card he never pressed is put down, to its line: its edits are kept by its review (heldEdits). Whatever was settled stays
export const isDown = (history, d, waits, settled) => history.at(-1)?.id !== d.id && !settled.has(d.id) && waits.some((x) => x.id === d.id);

// THE CARD OF A TASK'S CHAT THAT DECISION `d` IS, as the list has it now - by its reviews, never by its place or its words
export const cardIn = (list, d) => {
  const cards = (list?.items || []).flatMap((x) => (x.kind === "card" ? [x] : x.cards || []));
  if (d.sort === "land") return cards.find((c) => c.what === "land" && c.id === d.key) || null;       // ...this ask to land, never a later one's
  const rids = new Set(d.rids || []), has = (c) => rids.has(c.review) || (c.rids || []).some((r) => rids.has(r)) || (c.rows || []).some((r) => rids.has(r.ReviewId));
  return rids.size ? cards.findLast(has) || null : null;
};
// ...the landing card draws the task's newest ask: an older one is only said, once another came after it
export const landedOver = (list, card) => (list?.items || []).flatMap((x) => (x.kind === "card" ? [x] : x.cards || [])).findLast((c) => c.what === "land")?.id !== card?.id;
// ...or, for a question with no card of its own, what the agent asked - this asking of it (`target`), never the same words answered yesterday - with
// the others of its turn, which one card answers together: {qs, q, live, turn}. `live`: the agent's own open request, which says the road an answer
// takes; `turn`: the chat holds it as a card of that turn
export const askIn = (list, d) => {
  const is = (q) => !!q && (d.target ? q.target === d.target : q.request_id === d.request);
  if (!d.request) return null;
  const live = is(list?.asking) ? list.asking : null, turn = Object.values(list?.asked || {}).find((g) => g.some(is)) ;
  return turn || live ? { qs: turn || [{ ...live, open: true }], q: turn?.find(is) || { ...live, open: true }, live, turn: !!turn } : null;
};

// WHAT CAME OF A DECISION, SAID ONLY BY ITS OWN CARD AS READ - never by a list that lacks it, which may be older than the decision. A post still to
// check and a press that failed are his until the server stops saying so (`open`: it is among the decisions still)
export const settledIn = (card, ask, d, open) => (card ? card.status !== "pending" && (d.state === "pending" || !open) : !!ask && !ask.q.open);
// ...and nothing more can come of it: a send still on its way, or with its agent, may yet fail - its task is read until it cannot
export const isOver = (card, ask) => (card ? card.status !== "pending" && !["pressed", "handed", "failed", "pending"].includes(card.view?.state) && !["posting", "handing", "handed", "unconfirmed", "not_seen"].includes(card.view?.post) : !!ask && !ask.q.open);

// HIS UNSENT WORDS, by the decision they answer: kept while its field is off the screen, and let go only as those very words are taken
const WORDS = new Map();
export const wordsFor = (id) => WORDS.get(id) || "";
export const keepWords = (id, text) => { if (text) WORDS.set(id, text); else WORDS.delete(id); };
export const wordsTaken = (id, said) => { if (wordsFor(id).trim() === said) WORDS.delete(id); return wordsFor(id); };

// a read that failed is asked again, further apart each time, and never given up on
export const retryIn = (fails) => Math.min(30000, 3000 * 2 ** (fails - 1));

// ...a letter's to-do, by its row (Deliver.slot): what lets him not send it (SlotList.Letter), where no task's list is at hand
export const slotsOf = (card) => Object.fromEntries([card?.row, ...(card?.rows || [])].flatMap((r) => { if (r?.Kind !== "slot") return [];
  try { const id = JSON.parse(r.Deliver || "{}").slot; return id ? [[r.ReviewId, { id }]] : []; } catch { return []; } }));

// ...said the same way in the line, in Show all and over the card: what he is asked, then whose task it is
export const wants = (d) => { const w = String(d.what || "").trim(); 
  return d.kind === "question" ? w || "It has a question" : d.state === "check" ? `Check whether ${w} went up` : d.state === "failed" ? `Look at ${w || "its next step"}: it did not go` : `Approve ${w || "its next step"}`; };
export const countsLine = (d) => [plural(d.counts?.tasks || 0, "task"), plural(d.counts?.reports || 0, "report"), plural(d.counts?.fyis || 0, "FYI"),
  plural((d.agents || []).filter((a) => a.working).length, "agent working", "agents working"), `${(d.decisions || []).length} waiting on you`];
