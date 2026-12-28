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
  if (d.sort === "land") return cards.find((c) => c.what === "land") || null;
  const rids = new Set(d.rids || []), has = (c) => rids.has(c.review) || (c.rids || []).some((r) => rids.has(r)) || (c.rows || []).some((r) => rids.has(r.ReviewId));
  return rids.size ? cards.findLast(has) || null : null;
};
// ...or, for a question with no card of its own, what the agent asked: {request_id, text, choices, answer, open}
export const askIn = (list, d) => {
  if (!d.request) return null;
  const asked = Object.values(list?.asked || {}).flat().find((q) => q.request_id === d.request);
  return asked || (list?.asking?.request_id === d.request ? { ...list.asking, open: true } : null);
};

// ...a letter's to-do, by its row (Deliver.slot): what lets him not send it (SlotList.Letter), where no task's list is at hand
export const slotsOf = (card) => Object.fromEntries([card?.row, ...(card?.rows || [])].flatMap((r) => { if (r?.Kind !== "slot") return [];
  try { const id = JSON.parse(r.Deliver || "{}").slot; return id ? [[r.ReviewId, { id }]] : []; } catch { return []; } }));

// ...said the same way in the line, in Show all and over the card: what he is asked, then whose task it is
export const wants = (d) => { const w = String(d.what || "").trim(); return d.kind === "question" ? w || "It has a question" : `Approve ${w || "its next step"}`; };
export const countsLine = (d) => [plural(d.counts?.tasks || 0, "task"), plural(d.counts?.reports || 0, "report"), plural(d.counts?.fyis || 0, "FYI"),
  plural((d.agents || []).filter((a) => a.working).length, "agent working", "agents working"), `${(d.decisions || []).length} waiting on you`];
