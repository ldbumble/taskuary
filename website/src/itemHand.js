// AN ITEM ON THE PROMPT BOX AS A CHIP (the owner, 2026-11-05: "attach the report or fyi list to the prompt box on bottom and make them type in"):
// the item's own ItemSections takes the hand (takeHands) and draws its Agent tab's box with the item a chip on it; his words start the agent.
// `hand`: { verb, items: [{ key, title }], start({ verb, text, files, items }) }. false: no box of the item's is drawn to take it
import { runOperation } from "./taskOps.js";
import { pressStarts } from "./trustStart.js";
const HANDS = new Map();
export const handToItem = (key, hand) => { const f = key && HANDS.get(key); if (!f) return false; f(hand); return true; };
export const takeHands = (key, f) => { HANDS.set(key, f); return () => { if (HANDS.get(key) === f) HANDS.delete(key); }; };
// ...AND ON A TASK THAT IS ALREADY HERE THE PRESS STARTS ITS AGENT (locked rule 13; the owner, 2026-12-01: "either start agent or put in prompt box
// for me to write something. it did neither?"): a watched task, a promise of his, a to-do no agent touched - it is his, out of Watching, and its
// agent starts at once on what made it (conversation.started_by, read first), his words when he gave any. One door for the page's button and a
// card's hand-off alike: the task's own dispatch operation - its turn drawn at work from the press, as his Trust's is (trustStart.pressStarts)
export const sendToAgent = (api, tid, { kind = "general", text = "", ...o } = {}) =>
  pressStarts(tid, () => runOperation(api, "dispatch.prepare", tid, { kind, instructions: String(text || "").trim() || null, ...o }));

// ONE MOVE ON AN ARRIVAL IN THE LIST (the owner, 2026-11-25: under a marketing mail the row stood Make it a task, Send to coding agent, Send to
// agent, Not for me and Talk about it): a message not yet on a task has Send to agent - the press puts it, and the list's other messages, on the
// box as chips, the pressed one first; one agent starts on the first chip left, the rest named for it to read. `moved`: the line went to a task
export const whoName = (w) => String(w || "someone").replace(/\s*<[^>]*>/g, "") || "someone";
export const AGENT = "regular_agent";
export const arrivalMoves = (i, moved = null) => (i?.mid && !i.tid && !moved ? [AGENT] : []);
// ...and REPLY BESIDE IT where a person wrote it (the owner, 2026-11-27, option A; 2026-11-29: "on each fyi next to send to agent"): his own box,
// no agent - only where somebody reads a reply (the server's `replies`, wrapup.reads_reply_row) and never on what triage read as a trick (`danger`)
// THE ROW WORDS A MESSAGE'S CARD DRAWS ITSELF, so the row leaves them out (Foot `covers`): its agent hand-off where the work is his own, else its
// Reply - save where the row's Reply opens HIS box on the card (`replyHere`: an FYI's OwnReply), so covering it hid the FYI's one Reply
export const cardCovers = ({ agentish = false, coding = false, mineAlone = false, replyHere = false } = {}) =>
  [...(agentish ? (coding ? ["coding_agent", "coder"] : [AGENT]) : replyHere ? [] : ["reply"]), ...(mineAlone ? ["reply", "not_ours"] : [])];
export const ownReplies =(i, moved = null) => arrivalMoves(i, moved).length > 0 && !!i.replies && !i.danger;
export const arrivalHand = (i, items, movedTo, onAgent) => ({ verb: AGENT,
  items: [i, ...items.filter((x) => x.key !== i.key)].filter((x) => arrivalMoves(x, movedTo[x.key]).length).map((x) => ({ key: x.key, title: `${whoName(x.who)}: ${x.title || ""}` })),
  start: async (o) => {
    // ...HIS WORDS ARE HIS, AND ONLY HIS (the owner, 2026-11-30): the handful's other lines ride beside them as the task's material (`also`,
    // server._start_on_item) - written into his words, his line showed a block of message ids he never typed
    const [lead, ...rest] = o.items.map((c) => items.find((x) => x.key === c.key)).filter(Boolean);
    await onAgent?.(lead, { verb: o.verb, text: o.text, files: o.files, line: o.line, also: rest.map((x) => x.key) });
  } });
