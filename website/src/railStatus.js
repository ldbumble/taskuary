// A ROW'S STATUS, SAID ONCE (the task page redesign, owner-approved 2026-10-21): the rail row's icon and the task page's header pill
// draw the SAME mark and word for one task, from taskuary/lanes.json through the rail's own reading (funnelPile.rowMeta) - so the two
// cannot disagree. The spinning ring is an agent at work; a hand or a flag on the logo is the owner's move; every other state is the
// plain logo, its words in the icon's label.
// Pure, so node --test reads it.
import { KIND_META, LANE_META, STATE_META, rowMeta, taskStateMeta } from "./funnelPile.js";

// THE ONLY BADGES (the owner, 2026-10-22: too many emojis on the rail): the hand of somebody - or an agent - waiting on you, which
// waves - a sender waiting for his Trust among them (the owner, 2026-12-26) - and the flag of a reply ready to send. Every other state is the plain logo; its words are the icon's label and hover.
export const BADGE = { blocked: "👋", asked: "👋", held: "👋", approve: "🏁" };
// where a badge moves: the hand waves; the flag holds still. `ring` is the agent at work.
export const ANIM = { blocked: "wave", asked: "wave" };

// ...a state that wears the hand as its mark (a chat task's waiting move, lanes.json chat_ready) wears it as its badge too, waving
const said = (key, m, spins) => { const badge = spins || !BADGE[key] ? "" : m.mark === BADGE.blocked ? m.mark : BADGE[key];
  return { key, mark: m.mark, word: m.word, role: m.role ?? null, hint: m.hint || "", spins, badge, anim: spins ? "ring" : badge === BADGE.blocked ? "wave" : ANIM[key] || null }; };

// a RAIL ROW (a funnel item: lane, kind, not_sent, settling) as the rail draws it - a kind's word over its lane's, a refused send over both
// ...and A DRAFT ITS CHANNEL CANNOT SEND (`cantSend`: capabilities.canSend / draftCanSend, the caller's live answer) is no flag and no
// "ready to send": a Teams row wore both over a reply nothing here can send (the UI walk, 2026-10-22) - it is a draft to copy
const UNSENDABLE = "unsendable";
// ...a row that wears its task's State reads its one status (statusOf) instead: nothing is taken back over it
// ...WEARS IT: the row carries its task's State and no send the server refused stands over it - asked once, by its status, its line and the header
const wears = (item) => !!item?.State?.key && !item.not_sent;
// A REPLY OWED WITH NO DRAFT YET is no flag and no "ready to send" (the owner, 2026-10-27): the rail, the header and the phone said
// "ready to send" over a reply nothing had written - it reads "reply owed" until the draft lands (funnel: `draft: false`)
const OWED = "owed";
const owedNoDraft = (item) => item?.lane === "approve" && item.kind === "review" && item.draft === false && !item.not_sent;
// A CHAT TASK'S WAITING MOVE IS THE AGENT'S (the owner, 2026-11-05: "we can remove reply ready for you since it can be any action"): its
// "agent waiting on you" and "ready to send" both say "agent ready for you" (lanes.json `chat_ready`; funnel marks the row `chat`) - the
// lane and its rules stay; its words and its mark are chat_ready's - the hand, waving (the owner's walk, 2026-12-02: "rail row and header
// show the waving hand"). A coding task keeps its own
// ...AND ONE CYCLE (the owner, 2026-11-06): agent working -> agent waiting on you (it answered or drafted) -> after you Send, "agent done"
// (lanes.json `chat_done`; the server's taskstate.chat_moved_on marks the row `chat_done` and the task `agentdone`) -> typed to again, working.
// The rail's icon, the header's chip and the Tasks list all read it here
const CHAT_READY = new Set(["blocked", "approve"]), CHAT_DONE = new Set(["agentdone", "wrapup", "chat_done"]);
const chatDone = (st) => ({ ...st, key: "chat_done", word: KIND_META.chat_done.word, hint: KIND_META.chat_done.hint, mark: KIND_META.chat_done.mark,
  role: KIND_META.chat_done.role, badge: "", anim: null, spins: false });
const chatReady = (st, chat) => (!chat || !st ? st : CHAT_READY.has(st.key) ? { ...st, word: KIND_META.chat_ready.word, hint: KIND_META.chat_ready.hint, mark: KIND_META.chat_ready.mark,
  ...(st.spins ? {} : { badge: BADGE.blocked, anim: "wave" }) }
  : CHAT_DONE.has(st.key) ? chatDone(st) : st);
// ...A ROW THAT WEARS ITS TASK'S STATE (funnel.one_state: `State`, taskstate.status) IS THE HEADER'S, the very same object (taskStatus) - a reply
// owed, a draft to copy, a chat's words, "you answered", trying again all said by the server (walk 25; the roads audit #9); only a send the server
// refused says so over it. The rail's own words are a row's that is not a task's (an arrival's, an idea's, a closed task's)
export const railStatus = (item, cantSend = false) => (wears(item) ? taskStatus({ rail: item })
  : chatReady(railStatus_(item, cantSend), !!item?.chat || !!item?.chat_done));
const railStatus_ = (item, cantSend = false) => {
  if (!item?.lane) return null;
  if (owedNoDraft(item)) return said(OWED, { ...rowMeta(item), ...KIND_META[OWED] }, false);
  const copy = cantSend && !item.not_sent && item.lane === "approve" && item.kind === "review";
  // ...a FINISHED run's row (processing_unread: lane yours, `finished`) is the agent's finish, as its line says: the pill read "on you"
  // under "the assistant finished - read what it found" (the product audit, 2026-11-08) - as the server's state_of says it
  const done = item.finished && item.lane === "yours" && !KIND_META[item.kind];
  const key = copy ? UNSENDABLE : item.not_sent ? "not_sent" : item.hold ? "held" : done ? "agentdone" : KIND_META[item.kind] ? item.kind : item.lane;
  const spins = item.lane === "working" && !item.settling;
  return said(key, copy ? { ...rowMeta(item), ...KIND_META[UNSENDABLE] } : done ? { ...rowMeta(item), ...KIND_META.agentdone } : rowMeta(item), spins);

};
// ...and the line under the row on the table: the rail's `why` ("An agent is working on this ...") goes with the lane it explains
// ...but A ROW WITH NOTHING LIT SAYS WHY in its state's own sentence (the owner, 2026-11-10: "if it's consistent do it"): the server's
// line for it (rulebook.recommended `unlit`, the line advisor.decide gives the phone), the same words on the row, the task and the phone
export const unlitWhy = (rec) => (rec && !rec.verb && rec.why) || "";
// ...never what its state means (walk 31: a row read "a reply, an action or a task's finish on GitHub or a tracker ... waits for your yes" -
// lanes.json's definition of the lane, under its own status pill)
// ...AND A ROW THAT WEARS ITS TASK'S STATE SAYS THAT STATE ON ITS LINE TOO (the design judge, 2026-12-07: the header read "waiting for your input"
// over a delete card, the row under it "waiting for their input" - the rail's own `why`, written for the lane it was built in, before the chaser
// was answered): the status' own line where it has one (a slow model, what a watch waits for - never its lane's definition, walk 31), else its
// word, the header chip's. The rail's `why` is the line only of a row with no State of its task's (an arrival's own words, an idea, a goal)
const MEANS = new Set([LANE_META, STATE_META, KIND_META].flatMap((m) => Object.values(m).map((x) => x.hint)));
const ownHint = (s) => (s.hint && !MEANS.has(s.hint) ? s.hint : "");
export const rowWhy = (item) => { const s = wears(item) ? railStatus(item) : null;
  return (s && statusOf(item.tid, item.State).slow) || unlitWhy(item?.recommended) || (s ? ownHint(s) || s.word : item?.why || ""); };
// THE TASK'S ONE STATUS ON THIS PAGE (the code judge, round 3): the server says it once (taskstate.statuses) and every read carries that one
// object - the rail row's `State`, the task's, its chat's. The page draws the newest by its `rev`, the store's write mark it was read at.
const statuses = new Map();
export const noteStatus = (tid, s) => {
  const id = Number(tid), was = statuses.get(id);
  if (id && s?.key && !((Number(was?.rev) || 0) > (Number(s.rev) || 0))) statuses.set(id, s);
  return statuses.get(id) || s || null;
};
export const statusOf = (tid, s = null) => (tid ? noteStatus(tid, s) : s);
export const forgetStatuses = () => statuses.clear();

// THE SERVER'S STATUS FOR THE TASK (taskstate.status, the roads audit 2026-11-19 #9): its key and its words, said once on the server - the
// chat's words, a reply owed and a start that failed already read there - drawn as given, with the rail's mark, badge and ring over it
export const fromServer = (s) => (s?.key ? said(s.key, { ...(taskStateMeta(s.key) || {}), word: s.word, hint: s.hint || "", ...(s.mark ? { mark: s.mark } : {}) }, !!s.spins) : null);

// THE TASK PAGE'S STATUS IS THE TASK'S ONE STATUS (the owner's 'centralize everything', 2026-12-02; one-transcript pass 5): the newest object
// the server said of it - its rail row's, its own read's or its chat's (statusOf) - drawn as given. Nothing here reads a session, a lane or a draft
// `tid`: the task (else its rail row's), `server`: the State a read brought (else its rail row's) - nothing else is read
export const taskStatus = ({ tid = null, rail = null, server = null } = {}) => fromServer(statusOf(tid ?? rail?.tid, server ?? rail?.State ?? null));
// ...whether a row reads as a chat is its own word (the server's `chat`, funnel) - the server's State already says a chat's words
export const chatOf = (rail, general = false) => (rail ? !!(rail.chat || rail.chat_done) : !!general);

// what a row's icon says to a reader that cannot see it: the state's words (a screen reader, a hover, a reader without colour)
export const statusLabel = (st, agent = "") => (!st ? "" : st.spins ? `${agent || "an agent"} is working on this` : st.word);
