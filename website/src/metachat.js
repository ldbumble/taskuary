// WHAT METACHAT SHOWS OF ITS ONE READ (GET /api/metachat, taskuary/metachat.py), kept apart from its drawing (MetaChatView.jsx): what each
// agent is at, which decision its waiting line advertises, what its history holds, and which card of a task's chat a decision is.
import { activityLabel } from "./agentSteps.js";
import { stepsIn } from "./swarmLanes.js";
import { ago, plural } from "./timeWords.js";
import { stillOwed } from "./chatStream.js";

// ...the decision on his table is not "waiting" a second time over the box; the first of the others is the one advertised, in the server's order
export const nextOf = (decisions = [], now = null) => decisions.find((d) => d.id !== now) || null;

// WHAT SHOW DOES TO THE HISTORY: the decision comes at its foot and is the one on his table - one card waits there at a time, as in a task's chat
// (locked rule 8). One already on the table stays where it is; one he put down waiting comes back to the foot, never twice
export const showIn = (history = [], d) => (history.at(-1)?.id === d.id ? history : [...history.filter((x) => x.id !== d.id), d]);
// ...of the history only what he never pressed is put down, to its line: its edits are kept by its review (heldEdits). Whatever was settled stays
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
// the others of its turn, which one card answers together: {qs, q}
export const askIn = (list, d) => {
  const is = (q) => !!q && q.target === d.target;
  if (!d.request) return null;
  const qs = Object.values(list?.asked || {}).find((g) => g.some(is)) || (is(list?.asking) ? [{ ...list.asking, open: true }] : null);
  return qs ? { qs, q: qs.find(is) } : null;
};

// WHAT CAME OF A DECISION, SAID ONLY BY ITS OWN CARD AS READ - never by a list that lacks it, which may be older than the decision. A post still to
// check and a press that failed are his until the server stops saying so (`open`: it is among the decisions still)
export const settledIn = (card, ask, d, open) => (card ? !stillOwed(card) && (d.state === "pending" || !open) : !!ask && !ask.q.open);
// ...and nothing more can come of it: a send still on its way, or with its agent, may yet fail - its task is read until it cannot. One that failed is
// over once the server no longer counts it as his (`open`): there is no press left on it
export const isOver = (card, ask, open = false) => (card ? card.status !== "pending" && !["pressed", "handed", "pending", ...(open ? ["failed"] : [])].includes(card.view?.state) && !["posting", "handing", "handed", "unconfirmed", "not_seen"].includes(card.view?.post) : !!ask && !ask.q.open);

// a read that failed is asked again, further apart each time, and never given up on
export const retryIn = (fails) => Math.min(30000, 3000 * 2 ** (fails - 1));

// ...a letter's to-do, by its row (Deliver.slot): what lets him not send it (SlotList.Letter), where no task's list is at hand
export const slotsOf = (card) => Object.fromEntries([card?.row, ...(card?.rows || [])].flatMap((r) => { if (r?.Kind !== "slot") return [];
  try { const id = JSON.parse(r.Deliver || "{}").slot; return id ? [[r.ReviewId, { id }]] : []; } catch { return []; } }));

// ...said the same way in its row and in the line: what he is asked, then whose task it is
export const wants = (d) => { const w = String(d.what || "").trim(); 
  return d.kind === "question" ? w || "It has a question" : d.state === "check" ? `Check whether ${w} went up` : d.state === "failed" ? `Look at ${w || "its next step"}: it did not go` : `Approve ${w || "its next step"}`; };

// THE TOP IN ONE SENTENCE: what needs him, then who works
const COUNT = ["No", "One", "Two", "Three", "Four", "Five", "Six", "Seven", "Eight", "Nine", "Ten"];
export const headline = (d) => { const n = (d.decisions || []).length, m = (d.agents || []).filter((a) => a.state === "working").length;
  return { needs: n ? `${COUNT[n] || n} ${n === 1 ? "thing needs" : "things need"} you.` : "", rest: [!n && "Nothing needs you.", m && `${plural(m, "agent is", "agents are")} working.`].filter(Boolean).join(" ") }; };

// EVERY AGENT AS A THREAD OVER THE LAST HOUR (drawn by the swarm's own Track): a bar for each turn, a mark for each step where it happened, and its end -
// now, or where it stopped for him. `doing` is what waits, the step it is on in the chat's own words, or the status every surface draws
const HOUR = 3600, SAID = { you: "Needs you", working: "Working", done: "Finished", stopped: "Stopped" };
export function threadsOf(data, now = Date.now() / 1000) {
  const x = (at) => Math.min(100, Math.max(0, ((at - now + HOUR) / HOUR) * 100));
  return (data?.agents || []).map((a) => {
    const wait = a.state === "you" ? data.decisions.find((d) => d.tid === a.tid) || null : null, live = a.state === "working", stop = live ? now : a.since || now;
    const runs = live && !a.runs.some((r) => r[1] == null) ? [...a.runs, [a.since || now, null]] : a.runs, step = stepsIn({ steps: a.step ? [a.step] : [] })[0];
    const doing = wait ? wants(wait) : live ? (step ? activityLabel(step.status === "running" ? step : { ...step, status: "done" }) : a.hint || a.word) : [a.word.replace(/^./, (c) => c.toUpperCase()), a.since && ago(a.since * 1000, now * 1000)].filter(Boolean).join(", ");
    return { ...a, wait, doing, head: x(stop), said: SAID[a.state], ticks: a.marks.filter((m) => m > now - HOUR && m <= stop).map((m) => ({ id: m, x: x(m), color: {} })),
      bars: runs.map(([from, to]) => ({ left: x(from), width: x(Math.min(to ?? stop, stop)) - x(from), live: live && to == null })).filter((b) => b.width > 0) };
  });
}
// ...how many stand there before he asks for the rest: on a phone those that need him, at a desk the first six -
// and the one whose card is on his table (`here`) keeps its row once he pressed it, or everything under the top would jump
export const firstOf = (threads, phone, here = null) => (phone ? threads.filter((t) => t.wait || t.tid === here) : threads).slice(0, 6);
