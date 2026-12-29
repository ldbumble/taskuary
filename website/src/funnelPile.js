import vocab from "../../taskuary/lanes.json" with { type: "json" };
import { label } from "./buttons.js";
import { says, subState } from "./laneSays.js";
import { age, ago, band, minsSince } from "./timeWords.js";
import { fmtDateTime, tsMs } from "./dates.js";
import { LEVEL_META, LEVEL_ORDER, SECTION_WORDS, attentionBand, isUrgent, levelOf, notYet, onYou } from "./lanes.js";
import { AGENT_SHOWN } from "./kinds.js";
export { says, subState };
// the rail's sections and the on-you rule are lanes.js's, re-exported where the rail's readers have always found them
export { LEVEL_META, LEVEL_ORDER, SECTION_WORDS, attentionBand, isUrgent, levelOf, onYou };
// The pipe, as the Assistant page draws it: what each lane is called and coloured, which item is a
// new arrival (it drops in from the top and slides to its slot), and which card goes under a line.
// Pure and dependency-free so it runs under bare node (test/funnelPile.test.mjs); colour is named
// by ROLE (theme.jsx ROLES) so this file cannot drift from the palette.

// ONE VOCABULARY, in taskuary/lanes.json - loaded by the chat (funnel.py) from the same file, so a
// lane cannot mean one thing on the rail and another in a sentence. They were two hand-kept tables
// in two languages and had already drifted: this page said a report lane reads "report" while the
// server said "landed", and nothing could tell you which was the mistake (the owner, 2026-09-15:
// "we built one idea and then it was changed... it's in a bunch of places").
//
// The file carries word, role (theme.jsx ROLES, or null for a lane that takes no colour), mark, hint,
// and `loud` on the one lane that is a person waving at you from across the room - the only lane where
// work has actually STOPPED until you answer. `counted` is the plural-counting form ("3 landed", never
// "3 report") and defaults to the word.
const byKey = (rows) => Object.fromEntries(rows.map(({ key, counted, ...meta }) => [key, meta]));
export const LANES = vocab.lanes.map((l) => l.key);
export const LANE_META = byKey(vocab.lanes);
// the word that COUNTS, for a sentence that says how many of each are waiting
export const LANE_COUNTED = Object.fromEntries(vocab.lanes.map((l) => [l.key, l.counted || l.word]));
export const laneCounted = (lane) => LANE_COUNTED[lane] || LANE_COUNTED.fyi;
export const laneMeta = (lane) => LANE_META[lane] || LANE_META.fyi;

// A few KINDS carry more than their lane does. An agent's finished task sits in a task lane under Tasks
// until it is read (the owner, 2026-11-02), but reading "on you" on the agent's own summary is wrong: it
// reads "agent finished" (the owner, 2026-09-03: "it's not a report but agent awaiting little hand no?").
export const KIND_META = byKey(vocab.kinds);
export const STATE_META = byKey(vocab.states);
// A TASK'S STATE (taskstate.py, T1-T9): a lane where the rail has one, else a state (theirs, closed) or a kind (agentdone)
// - every word the Tasks list and the Board draw comes from lanes.json
export const taskStateMeta = (key) => LANE_META[key] || STATE_META[key] || KIND_META[key] || null;
// ...and a reply the server refused (funnel: `not_sent`) wears "not sent" in red, never the lane's "ready to send" (the UI audit, 2026-10-21)
// ...a new sender's held row (`hold`, processing_unread) reads held over its lane and kind: nothing starts it by itself (2026-11-17)
export const rowMeta = (item) => ({ ...laneMeta(item?.lane), ...(KIND_META[item?.kind] || {}), ...(item?.hold ? STATE_META.held : {}),
  ...(item?.not_sent ? KIND_META.not_sent : {}) });

// The column is drawn top → bottom = next out → last out: the SERVER sends next-first and the rail
// keeps that order, so what triage moved up is what you see first (it used to be drawn upside down,
// mouth at the bottom of a funnel; the owner, 2026-09-03: "everything comes out from the top").
export const drawOrder = (items) => [...(items || [])];

// Which keys just LEFT: drawn last time, gone now - they fall out of the mouth
export const departures = (prevItems, items) => {
  if (!prevItems) return [];
  const now = keysOf(items);
  return prevItems.filter((i) => !now.has(i.key));
};

// Which keys just landed: in the new pile, not in the last one we drew. The first paint is not an
// arrival - forty items dropping in at once on page load is a fireworks display, not a pipe.
export const arrivals = (prevKeys, items) => {
  if (!prevKeys) return new Set();
  return new Set((items || []).map((i) => i.key).filter((k) => !prevKeys.has(k)));
};
export const keysOf = (items) => new Set((items || []).map((i) => i.key));

// ``rev`` is retained by the server for older clients, but it only described membership/lane.
// New responses carry a full display revision, including complete cards and backing content.
// Keeping this fallback lets the static demo and an older server continue to paint normally.
export const displayRevision = (pile) => pile?.display_revision || pile?.rev || null;
export const refreshPilePresentation = (current, fresh) => {
  // AN OLDER ANSWER NEVER UNDOES A NEWER ONE (the owner, 2026-09-28: "read agents working for a split second into your
  // task, then goes back"): a poll and a turn's answer race, and whichever landed last was drawn - a build from before
  // the agent spoke put its row back where it had been for a frame
  if (current && Number(fresh?.generated_at) < Number(current?.generated_at)) return current;
  const revision = displayRevision(fresh);
  if (!(current && revision && displayRevision(current) === revision)) return fresh;
  // ...but the walk beside it is not part of the rows' revision: the same rows with the walk moved (a Next, a Back) is a new answer
  return JSON.stringify(current.walk ?? null) === JSON.stringify(fresh.walk ?? null) ? current : fresh;
};

// A RAIL READ SAYS ONLY WHAT MOVED (speed A1, 2026-11-29; funnel_presentation.since): the page names the rail it holds (`since`) and the
// server answers with what differs from it - fields set or dropped, and rows by key (`items`, the FYI tail's `tail`): the rows that differ,
// and where the keys moved their order, as runs of old positions [start, n] and keys alone. Applied here to the rail it was said against;
// an answer said against no rail held is null, and the page reads the rail whole. A whole rail is returned as it came.
const keyedApply = (old, d, key) => {
  if (!d) return old;
  const was = new Map(old.map((o) => [key(o), o])), row = (k) => (k in d.rows ? d.rows[k] : was.get(k));
  const keys = d.order ? d.order.flatMap((e) => (Array.isArray(e) ? old.slice(e[0], e[0] + e[1]).map(key) : [e])) : old.map(key);
  return keys.map(row);
};
// ...A TASK'S CHAT THE SAME WAY (chatlog.stamp): named by `rev`, its rows by `id` - applySince(base, data, "rev", (o) => o?.id)
export const applySince = (base, data, field = "display_revision", key = (o) => o?.key) => {
  if (!data || !("since" in data)) return data || null;
  if (!base || base[field] !== data.since) return null;
  const out = { ...base, ...(data.set || {}), [field]: data[field] };
  for (const k of data.drop || []) delete out[k];
  if (data.items) out.items = keyedApply(base.items || [], data.items, key);
  return out;
};
export const applyRail = (base, data) => {
  const out = applySince(base, data);
  if (!out || !("since" in (data || {}))) return out;
  if (data.tail) out.fyi_tail = { ...base.fyi_tail, rows: keyedApply(base.fyi_tail?.rows || [], data.tail, (o) => o?.[0]) };
  return out;
};
// ...the rails this page holds, by revision - a few, so two reads in flight said against the same one both land
export const railBook = (keep = 4) => {
  const by = new Map();
  return {
    since: () => [...by.keys()].at(-1) || null,
    take(data) {
      const full = applyRail(data && "since" in data ? by.get(data.since) : null, data);
      const rev = full?.display_revision;
      if (rev) { by.delete(rev); by.set(rev, full); while (by.size > keep) by.delete(by.keys().next().value); }
      return full;
    },
    clear: () => by.clear(),
  };
};

// THE WALK BESIDE THE RAIL (railwalk.peek, the walk has one owner, 2026-10-30): every rail carries `walk` - the row on screen (`on`) and the
// keys Back and Next would bring (`above`, `below`). The page keeps no rule of its own about which row comes next or above: it reads them to
// grey its buttons and mark the rail, and draws only what a move answers.
export const walkOf = (pile) => pile?.walk || null;
// THE RAIL'S ONE TAB STOP (owner-approved, 2026-10-20: a listbox with a roving tabindex): the row the keys moved to, else the row on the table,
// else the FIRST row - never another (the owner, 2026-12-05: "nothing should be selected before i start anything and if something is, it
// should be the first one"). LOCKED (test/chatLayout.test.mjs)
export const tabStop = (stops, kbd = null, cur = null) => (stops.includes(kbd) ? kbd : stops.includes(cur) ? cur : stops[0] ?? null);
export const nextMarkerKey = (pile) => { const b = walkOf(pile)?.below; return b ? (b.startsWith("fyis:") ? b.slice(5).split(",")[0] : b) : null; };
// ...and the row Back would bring (walk.above), a batch's last member: the one read ahead beside Next's (AssistantView warmTasks)
export const backMarkerKey = (pile) => { const a = walkOf(pile)?.above; return a ? (a.startsWith("fyis:") ? a.slice(5).split(",").pop() : a) : null; };
// can Next go on from here: the walk says what is below; before any walk was read, anything on the rail
// WHAT THE VIEW ON SCREEN IS, for Back (appLinks.navTarget): a ROW of the walk - the item on the table, in view, a row of the rail (an FYI batch by
// its rows; below the top while the walk's word catches up, there is a row above and the server says which), or the walk's end with nothing on
// the table (Back goes to the last row it walked, railwalk.back from its end) - and its row above; else a page, an item off the rail among them
// (a closed task Search opened: the walk is on it, but it is no row). Read from the view, never from how he got there
// ...A ROW THAT LEFT THE RAIL WHILE IT WAS ON SCREEN IS STILL THAT ROW (`walk.row`, the server's word): its agent finished and closed it, and
// Back, taking it for a page, went to the task he had closed before it (2026-12-28)
export const walkPlace = ({ table, item, pile, off = false }) => {
  const walk = walkOf(pile), rail = pile?.items || [];
  const onWalk = !!item && !!walk && (walk.on === item.key || (walk.members || []).includes(item.key));
  const keys = item ? [item.key, ...(item.members || []), ...(onWalk ? walk.members || [] : [])] : [];
  const onRail = keys.some((k) => rail.some((r) => answersTo(r, k))), underTop = onRail && !answersTo(rail[0], item.key);
  const end = !item && !table?.key && !table?.place && !table?.folded && !!walk?.ended;
  const row = !off && (table?.speaks ? onRail || (onWalk && !!walk.row) : end);
  return { row, above: !row ? null : onWalk || end ? walk.above || null : underTop ? "above" : null, onWalk };
};
export const canAdvance = (pile, ready) => walkOf(pile) ? !!walkOf(pile).below : (ready || []).length > 0;

// Until durable Current lands, reload restores the latest explicitly surfaced card. Passive
// watcher cards stay readable in history but cannot silently become the conversation subject.
// ...a set-up's questions, a line's own words: not an item
const NOT_ON_TABLE = ["brief", "setup", "agentdone", "setup_questions", "words"];
const onTable = (message) => !!message?.card && !message.card.background_event && !NOT_ON_TABLE.includes(message.card.kind);
export const restorableCurrent = (messages) => [...(messages || [])].reverse().find(onTable)?.card || null;
// THE PAGE OPEN ON THE CANVAS: the newest browse card, unless it was put down or an item came onto the table after it. A line's own words
// are no item (the 30 s read brings the setup turn's line back as a `words` card, and it folded the builder under it, draft and all)
export const liveBrowseId = (shown = []) => {
  for (let i = shown.length - 1; i >= 0; i -= 1) {
    if (shown[i].role === "browse") return shown[i].down ? null : shown[i].id;
    if (onTable(shown[i])) return null;
  }
  return null;
};
// GOING TO A PAGE REPLACES THE VIEW (the owner's ruling, 2026-11-20): every page and task visited stayed on the canvas as a folded bar over the one
// in front - Settings, Reports, Hub, About you, another task - and pushed it half off the screen. The canvas draws one view: the page open
// (`browsing`), else the item on the table (`live`, the line tableCardIndex picked). A page or an item left behind is not drawn; the
// conversation's own lines are no view, and a proposal is a question still waiting, so both stay.
// ...a finished agent's row too (2026-12-29): it is no item a reload puts back (NOT_ON_TABLE), but left behind it held its line on the canvas
// and the day's page away
export const pastView = (m, i, { browsing = null, live = -1 } = {}) =>
  m?.role === "browse" ? m.id !== browsing : (onTable(m) || m?.card?.kind === "agentdone") && !m.proposal && (!!browsing || i !== live);
// ...AND THE LAST ONE LEFT IS BEHIND HIM TOO (the owner, 2026-12-29: "when i hit all read next on final message it reopens the main opening
// screen. some times not"): a press put it down (`left`), nothing is on its way and nothing came in its place - no view is live, so the day's
// page is drawn. Folded by its own X (`left` another's, or none) it keeps its line, its door back
export const nothingNext = (card, { onIt = null, folded = null, left = null, moving = false } = {}) =>
  !onIt && !moving && !!card && foldsAs(folded, card.key) && left === card.key;
// Which line carries the action words. It is the LAST thing Taskuary said, card or no card: an answer
// to a typed question offers the same verbs as the line that introduced the item, and a receipt is not a
// place to act. interactiveCardIndex is about the card inside the bubble and stays separate.
export const lastSaidIndex = (messages) => {
  for (let index = (messages || []).length - 1; index >= 0; index -= 1) {
    const message = messages[index];
    if (message?.role !== "assistant") continue;
    // A passive notice is something that HAPPENED, not somewhere to act - it is not about the thing on
    // the table, and letting it take the words moved them off the item the owner was working on the
    // moment a background update landed. interactiveCardIndex skips these for the same reason.
    if (message.card?.background_event) continue;
    return index;
  }
  return -1;
};
// ...except a receipt that CARRIES its way on: "Not done", a cancel, a sweep put Try again or Next on it, and with the
// words held by the line above they were never drawn - a failed act ended on an empty row (2026-10-07)
// A LIVE ITEM CARD keeps them, though: its words are its own buttons (Reply, Make a task...), and a receipt under it saying
// "use the buttons on the card" took them away. A proposal is not such a card - a failed one is exactly the receipt's case.
export const lastActIndex = (messages) => {
  const said = lastSaidIndex(messages), m = messages?.[said];
  if (said >= 0 && said === interactiveCardIndex(messages) && !m.proposal && m.card?.kind !== "proposal") return said;
  for (let index = (messages || []).length - 1; index > said; index -= 1) {
    if (messages[index]?.role === "receipt" && chipsOf(messages[index]).length) return index;
  }
  return said;
};
// The words offered under one line: the item's own verbs
export const chipsOf = (message) => message?.chips || message?.card?.chips || [];
// ...and a RECEIPT's, with its task and its bug report among them: both were buttons drawn in the line, against "no button in line
// ever" (the owner, 2026-10-06) - an Open TQ-x and a Report this bug stood under a failure in the chat (2026-10-17)
export const receiptChips = (m) => {
  const own = chipsOf(m);
  return [...own,
    ...(m?.tid && !own.some((c) => c.verb === "open" || c.verb === "opentask") ? [{ verb: "opentask", tid: m.tid, label: `Open ${m.ref || "the task"}` }] : []),
    ...(m?.status === "error" ? [{ verb: "bug", text: m.text, label: label("report_bug") }] : [])];
};
// A card whose verb was pressed is put down at once (`done`), not when the next card arrives: the
// settle and the next pick take a second, and a card still standing there gets pressed twice (the
// owner, 2026-09-25, on "All read, next"). It stays the newest card, so nothing older comes back to life.
// The card folded on the table is the one whose key the canvas folded - and NOTHING folded is not a key. A proposal made with
// nothing on the table has no key, so `null === null` folded every one of them as it was drawn: "confirm below" over a title
// line with no Confirm under it, and a click on the line put some other task on the table (2026-10-06).
export const foldsAs = (folded, key) => folded != null && key != null && folded === key;
export const interactiveCardIndex = (messages) => {
  for (let index = (messages || []).length - 1; index >= 0; index -= 1) {
    if (messages[index]?.card && !messages[index].card.background_event) return messages[index].done ? -1 : index;
  }
  return -1;
};
// THE CARD DRAWN LIVE IS THE TABLE'S (the dead-end walk's RING, 2026-10-20): the canvas drew the newest item line while the rail ringed the
// table, so after a Next and a link to another task the rail ringed TQ-0005 over TQ-0001's live card - a chat read merged after the pull
// put the item's own durable line back above the one before it. The newest card still leads, unless it is another ITEM while the table's
// own line is in the chat and not put down; a proposal, the walk or the brief after it lead as before.
const keyed = (c, key) => c?.key === key || (c?.aliases || []).includes(key);
// ...the key of the card tableCardIndex draws live when nothing was put on the table - an item `shows` draws as itself (CanvasItem.showsTask) - or null
export const drawnKey = (messages, shows) => { const i = interactiveCardIndex(messages), m = i >= 0 ? messages[i] : null;
  return m && !m.proposal && !NOT_ITEMS.has(m.card.kind) && shows(m.card) ? m.card.key || null : null; };
export const tableCardIndex = (messages, key) => {
  const at = interactiveCardIndex(messages), top = at >= 0 ? messages[at] : null;
  if (!key || !top || top.proposal || NOT_ITEMS.has(top.card.kind) || keyed(top.card, key)) return at;
  for (let i = (messages || []).length - 1; i >= 0; i -= 1) {
    const m = messages[i];
    if (m?.card && !m.card.background_event && !m.done && !m.proposal && keyed(m.card, key)) return i;
  }
  return at;
};
// THE DAY'S OPENER LEADS THE CONVERSATION (the owner, 2026-11-01): welcome.arrive records it in the live chat, after whatever the last
// walk said, and a folded task card stood over "Good morning". The lines before the newest opener are not drawn; the same array back
// when there is nothing above it, so what memoizes on it does not run again
export const sinceOpener = (messages) => {
  const at = (messages || []).findLastIndex((m) => m?.card?.kind === "brief");
  return at > 0 ? messages.slice(at) : messages;
};
// ...and the item on the table IS DRAWN only where its card stands live in what the chat draws: a reload of #task=1 with that task the
// server's Current, its card nowhere in the record since the opener, drew the greeting alone (the screen walk, 2026-12-02)
export const tableDrawn = (messages, key) => !!key && sinceOpener(messages || []).some((m) => m?.card && !m.done && !m.card.background_event && keyed(m.card, key));
// ...and a RELOADED conversation knows only the server's word. The page's `done` mark does not travel in the history, so
// after "All read, next" on the last batch found nothing next, the reload drew the read batch live again while the server
// said nothing was on the table (the owner, 2026-10-02: "it reopens the same 4 again before disappearing"). Every item
// card that is not the server's Current comes back put down; a proposal, the set-up walk and the brief are not items.
const NOT_ITEMS = new Set(["proposal", "walk", "setup", "brief"]);
// A line's own WORDS ride the server's record as a `words` card ({kind: "words", chips}), but the live turn drew them as plain
// chips on a card-less line. Read back as a card, it was put down like an item and kept only Next: the end of the walk's
// "Open TQ-12" buttons were gone after a reload (the 2026-10-07 click-through). Read back, it is the line it was.
export const settledHistory = (messages, currentKey) => (messages || []).map((m) => {
  if (m?.card?.kind === "words") return { ...m, chips: m.chips || m.card.chips || [], card: null };
  const c = m?.card;
  if (!c || c.background_event || m.proposal || NOT_ITEMS.has(c.kind)) return m;
  return currentKey && (c.key === currentKey || (c.aliases || []).includes(currentKey)) ? m : { ...m, done: true };
});

// A live task changes keys as ownership changes: msg:<mid> before dispatch, agent:<tid> while an
// agent has it. The task id is the stable identity across that hand-off.
export const followsItem = (card, fresh) => !!(card && fresh && (fresh.key === card.key
  || (fresh.processing_id && fresh.aliases?.includes(card.key))
  || (fresh.tid && fresh.tid === card.tid && fresh.lane === "working")));
export const currentItemFromPile = (current, pile) => {
  if (!current) return null;
  const items = pile?.items || [];
  // A server response scoped to Current is authoritative even when it says null. The one existing
  // compatibility transition is a dispatched message becoming its task's working-agent row; that
  // same-tid row is the accepted stable identity until shared canonical selection replaces it.
  if (pile && Object.prototype.hasOwnProperty.call(pile, "current")) {
    if (followsItem(current, pile.current)) return pile.current;
    return current.tid ? items.find((i) => i.tid === current.tid && i.lane === "working") || null : null;
  }
  return items.find((i) => i.key === current.key)
    || (current.tid ? items.find((i) => i.tid === current.tid && i.lane === "working") : null)
    || null;
};

// A presentation revision covers the complete card and every backing input its lazy detail reads.
// When it changes, use the server's complete replacement. Spreading over the old card would retain
// fields that were deliberately removed, such as a cleared draft, preview, or agent tail.
export const currentPresentationChanged = (current, fresh) => {
  if (!current || !fresh) return current !== fresh;
  if (current.presentation_revision && fresh.presentation_revision)
    return current.presentation_revision !== fresh.presentation_revision;
  return JSON.stringify(current) !== JSON.stringify(fresh);
};
export const refreshCurrentPresentation = (current, fresh) =>
  currentPresentationChanged(current, fresh) ? fresh : current;
// WHAT THE CARD ON THE TABLE FOLLOWS: the walk's item, or the rail's row of a task opened onto it, by the key of the card that stands there
export const tableItemOf = (current, cardKey, pile) => current || (cardKey ? (pile?.items || []).find((i) => i.key === cardKey) || null : null);

// The card under a line is decided by the item's KIND, never by the model. Every kind maps to
// exactly one card so a reload draws the same conversation.
// WHAT THIS ITEM IS ASKING OF YOU, and the words that say so - the assistant's answer to the task
// page's focusStage, and kept in the same precedence so the two cannot drift: a draft waiting for a
// yes, then an agent that stopped, then work nobody has started, then the job itself.
//
// The lane, not the kind, decides. `kind` alone sent a task handed to an agent that never started
// through `default: "message"` - drawn as "a person wrote something", with no list, no reason and
// no way to start it (the owner, 2026-09-14). A `working` lane is walked like every task (2026-10-21), and an item already in
// front of you can BECOME working while you read it: either way it is the agent's card.
export const assistantFocus = (item) => {
  if (!item) return { card: null, lead: "" };
  const who = item.agent || item.working || AGENT_SHOWN;   // the server's shown name (kinds.shown): Taskuary, never the profile
  if (item.lane === "working" && item.tid) return { card: "agent", lead: `${who} is working on this — nothing for you here yet.` };
  // ONE EVENT SEEN TWICE: an agent parked because it PROPOSED something is released by approving
  // that proposal, so the proposal is what you are shown - not a terminal at a prompt with the
  // thing that unblocks it out of reach. No rid means there is nothing proposed to show, and then
  // it is just a waving agent. taskLifecycle.focusStage carries the same exception, and the two
  // are asserted against each other so this file's "same precedence" promise is enforced.
  if (item.lane === "blocked" && subState(item) === "approval" && item.rid)
    return { card: "reply", lead: "An agent proposed this. Read it, then it runs only if you say so." };
  if (item.lane === "blocked") return { card: "agent", lead: `${item.why || says(subState(item), who)}.` };
  if (item.kind === "review" || item.kind === "action" || item.lane === "approve")
    return { card: "reply", lead: item.kind === "action"
      ? "An agent proposed this. Read it, then it runs only if you say so."
      : "A reply is drafted and waiting for your yes — read what they asked, then send it." };
  // "codex was handed it and has not started" - both halves wrong on the row that prompted it. A
  // session HAD run (08:10 to 10:56 on TQ-0515), so "has not started" was false, and naming the
  // worker made it read as a chosen specialist sitting idle rather than an app that went down under
  // it (the owner, 2026-09-14: "why does the lead say codex and not 'agent has it'?"). `queued` is a
  // statement about NOW: nothing is on it. Who, and what happened, is why_idle's to say - it knows. It was computed and
  // never shown, and the lead said "this one is on you" over a start that was only waiting for a free slot (2026-10-16).
  if (item.lane === "queued" && item.tid)
    return { card: "task", lead: item.why_idle || "No agent is on this right now." };
  return { card: cardKind(item), lead: item.why || "" };
};

const cardKind = (item) => {
  switch (item.kind) {
    case "review": case "action": return "reply";
    case "agent": return "agent";
    case "meeting": return "meeting";
    case "report": return item.dashboard ? "dashboard" : "report";     // a dashboard's row opens the dashboard (dashboards.py)
    case "agentdone": return "agentdone";
    case "idea": return "idea";
    case "triaging": return null;
    case "brief": return "brief";
    case "task": return "task";
    case "fyis": return "fyis";
    case "wrapup": return "wrapup";
    default: return "message";          // asked, todo, fyi - a person wrote something
  }
};

export const cardFor = (item) => (item ? assistantFocus(item).card : null);
// AN ITEM THE CANVAS SHOWS AS A TASK VIEW: it has a task, and it is not a proposal, a set-up step or a batch (concierge.TASK_VIEW_NOT). A line
// filed onto a closed task carries none - it is its message (processing_unread.filed_news `kept_on`), opened as every FYI is, never the task's agent.
// ...and an Advisor's idea is what it found, drawn as a report is (IdeaCard's made page, its box carrying it as a chip) - never the task it names
export const showsTask = (card, kind) => !!card?.tid && !["proposal", "setup", "walk", "brief", "fyis", "meeting", "idea"].includes(kind);
// WHAT TASKUARY MADE ON ITS OWN (the owner, 2026-11-23: "Anything that comes in on the Agent tab shows the input prompt that created it (even if
// automated: a report, routine, dashboard, Advisor)"): a report's run, a dashboard, an Advisor's line open on the Agent tab as a chat with its own
// box (assistantCards madeSection) - so, like a task, it is the one box on screen; what came in from outside stays on Came from
const MADE = ["report", "dashboard", "idea"];
export const madeHere = (item) => MADE.includes(cardFor(item));
// the presses that start an agent on an item - `coder` is coding_agent's old name
export const AGENT_VERBS = ["coding_agent", "regular_agent", "coder"];
// ...and NONE ON WHAT TASKUARY MADE (the owner, 2026-11-24: "don't need both send to agent and message on bottom no?"): its box starts the agent
// on it (AssistantView.startOnItem) and is the one way in - the row keeps the rest. What came in from outside keeps its Send to agent
export const itemVerbs = (card, verbs) => (MADE.includes(card) ? verbs.filter((c) => !AGENT_VERBS.includes(c.verb)) : verbs);

// HOW LONG IT HAS WAITED ON YOU, beside the item's ref on the action row: the rail's gutter says it per row, but the eye is on the
// buttons when deciding, and an old ask looked the same there as a new one (the row-bot comparison, 2026-10-07). Only what is on
// you (lanes.onYou - a stopped agent and a failed check waited as long as an ask did), and only once it is an hour old - under
// that it is simply new, and saying so is noise.
export const waitedText = (item, now = Date.now()) => {
  if (!item || !onYou(item)) return "";
  const a = band(item.since || item.when, now);
  return !a || a.startsWith("<") || a.startsWith("in ") ? "" : `waiting ${a}`;
};

// the header's one line under "Taskuary" - its "on you" is the opener's and the greeting's (lanes.onYou). It counted only an
// agent's question and a reply waiting for a yes, so the lane worded "on you" was left out of the header's own "on you".
export const statusLine = (items, busy) => {
  if (busy) return "thinking…";
  const n = (items || []).length;
  if (!n) return "All caught up";
  const you = (items || []).filter((i) => onYou(i)).length;
  return `${n} in the pipe${you ? ` · ${you} on you` : ""}`;
};

// Unread is ranked by attention, not by the clock, so the dock names the LEVEL the rail is crossing (the owner, 2026-09-07: "the
// date on top makes no sense on the unread tab since we don't sort by date"). One level per thing triage decided: work is one
// run whoever is waiting on it, a landed result is not work, an idea nobody has judged is an fyi. FOR LATER is work walked past
// with Next or put away with Remind me (2026-09-23); ideas have a level of their own until made work or dismissed (2026-09-29).
// The levels, their words, hints, bands and order all live in lanes.json `sections` (lanes.js).
// ...and the rail's CLOCK and ids, which place it among its section (placeOrder): the card on the table - a press's answer, a row drawn
// ahead - can carry another arrival or none, and a pinned row put back by the card's clock went past rows of its own second while the
// server kept it above them (the release walk's sweep SWAP, 2026-10-25)
export const PLACEMENT = ["lane", "order_band", "surfaced", "surfaced_at", "put_down", "unread", "kind", "working", "state", "news",
  "arrived_at", "sort_at", "since", "when", "member_ids", "mid", "brief_today"];
export const placed = (row, card) => {
  const out = { ...row, ...card };
  for (const k of PLACEMENT) { if (k in row) out[k] = row[k]; else delete out[k]; }
  return out;
};
// A TASK PULLED ONTO THE TABLE from outside the pile - search, a name in the chat - has no row to lend it a place, and its card
// speaks through its newest message: a closed task under a GitHub notification was drawn in FYI (the owner, 2026-10-15). What
// you opened is on you while it is open; a message with no task keeps its own lane.
// ...but an AGENT on the table says what the agent is doing: the walk's shown mark takes a row it is showing out of the pile, and
// the agent that asked a question while it stood there read "on you" on the rail under a header saying it waited on you (G7)
const AGENT_LANES = ["blocked", "working", "stopped", "saved"];
// ...and so does any task whose agent is WORKING, whatever kind of card it came as: under Tasks, ring spinning, never on you
// ...but a CLOSED task opened is only shown (the owner, 2026-11-08: a done task opened from Search took Tasks from 20 to 21): no row at all -
// it comes back to Tasks when something acts on it (typed to, reopened, new mail), which the server's rail then says
export const pulledRow = (card) => (card?.closed || card?.offRail ? null : card?.tid && ((card.kind === "agent" && AGENT_LANES.includes(card.lane)) || card.lane === "working")
  ? { ...card, put_down: false, deferred: false, watching: false }
  : card?.tid ? { ...card, lane: "yours", order_band: 2, put_down: false, deferred: false, watching: false } : { ...card });
// ONE ROW BY KEY OR ALIAS - the ring's own matching (AssistantView Pile `atTable`). A row that RE-RAN while it was on the table (a nightly
// report's new run, processing_unread.names) has a new key and answers to the old one, the card on the page still saying the old: a Next
// took off only the card's key, and the ring moved while the passed report stayed on the rail until the answer's (the owner, 2026-11-02)
export const answersTo = (row, key) => !!row && !!key && (row.key === key || (row.aliases || []).includes(key));
export const sameRow = (a, b) => !!a && !!b && (answersTo(a, b.key) || answersTo(b, a.key));
// ...two keys naming one row: the same key, or one rail row (or the card on the table) answering to both
export const sameKey = (items, a, b, card = null) => !!a && !!b
  && (a === b || [...(items || []), ...(card ? [card] : [])].some((r) => answersTo(r, a) && answersTo(r, b)));
// A CLOSE THAT COMES IN AFTER THE OWNER OPENED ANOTHER ROW (the canvas audit, 2026-11-10): Mark done on a working agent is answered when its
// write-up is in, a Send's close a beat after the send - and a rail row clicked in between was taken off the table again, by the row below
// the one closed. Such a close runs its act and moves nothing: the table, and the walk, stay on the row the owner is on (railwalk.leave `away`)
export const closedElsewhere = (rail, how, fromKey, card) => how === "leave" && !!fromKey && !!card?.key && !sameKey(rail, fromKey, card.key, card);
// WHAT A WALK PRESS DRAWS AT ONCE (rule 7): the row the walk names below the one put down (walk.below - railwalk.peek, the same line `next`
// walks), Back's row above, or a rail row pressed. `onIt`: the row put down is the walk's own, so its word holds. A walk older than the row on
// the table names nothing - the press then draws its row when its answer comes, and moves from the row on screen all the same (from_key)
// ...ONE TEST FOR NEXT AND BACK (the owner, 2026-12-14: "and back"): the row Back leaves is the walk's own by key or alias as Next's is - by
// its exact key alone, Back drew nothing at its press under a row on screen by another of its keys (`task:N`, a link, a search) and stood a round trip
// ...AND THE WALK'S START TOO (the owner, 2026-12-14: "all buttons instant"): the row railwalk.start puts up, wherever the walk stands (walk.top)
// ...AND BOTH FROM THE WALK'S END PAGE (the owner's live app, 2026-12-15): nothing on the table, so Back stood on no row and drew nothing until
// its answer, and Walk me through was the server's to say - the canvas blank for seconds under each. Back from the end is the row above it
// (walk.above: railwalk._walk reads it off the end's place), the start the top
export const pressOnto = (walk, rail, { putDown = null, how = "next", fromKey = null, key = null, card = null } = {}) => {
  const from = putDown || (how === "back" ? fromKey : null), stands = !!from && sameKey(rail, walk?.on, from, card);
  const end = how === "back" && !from && !!walk?.ended && !walk.on;
  const onIt = !!putDown && stands, step = stands ? (how === "back" ? walk.above : walk.below) : end ? walk.above : null;
  const top = how === "start" ? walk?.top || null : null;
  const below = step || top || (key && how === "next" && key !== card?.key && !key.startsWith("fyis:") ? key : null);
  return { onIt, below };
};
// HOW A WALK MOVE GOES WHILE ANOTHER IS OUT (`out`: a move, a close or the Assistant's turn in flight). A ROW NAMED - a rail click, a link, a
// name - WAITS BEHIND NOTHING (the owner: "clicking on rail into other tasks and it's instant"; a real walk, 2026-12-10: every click behind
// a move that never answered was lost): it goes "beside" what is out, holding nothing. Next, Back and a close are one at a time ("holds") -
// and one PRESSED WHILE A WALK MOVE IS OUT (`walk`) IS QUEUED AND SENT AFTER IT, NEVER REFUSED (the owner, 2026-12-10: "hitting done should be
// instant as well, basically like hitting next.."; "everything has to feel snappy and instant"): Done then Next is two moves, in the order
// pressed. Only something else at work - a card's act going out - takes none (null)
// ...A STEP PRESSED AGAIN WHILE THE SAME STEP IS OUT IS THAT STEP, never a second one (locked rule 2, a second press does nothing; the owner,
// 2026-12-14: "you hit it and nothing happens. then you hit again and it jumps twice"): `again` - Next behind a Next, Back behind a Back
export const moveGoes = ({ key = null, out = false, walk = false, again = false } = {}) =>
  (!out ? "holds" : key ? "beside" : walk && again ? "same" : walk ? "queued" : null);
// ...THE PRESSES THAT WAIT BEHIND THE MOVE THAT IS OUT, first pressed first sent: `wait(run)` answers with what `run` did once its turn came,
// `next()` sends the one at the head (the move that was out, as it ends), `drop()` forgets them all (a new chat: they were the old one's)
export const moveQueue = () => { const q = [];
  return { wait: (run) => new Promise((done, fail) => q.push(() => Promise.resolve().then(run).then(done, fail))),
    next: () => { const f = q.shift(); if (f) f(); return !!f; }, size: () => q.length, drop: () => { q.length = 0; } }; };
// NEW STAYS UP UNTIL WHAT IT MADE IS ON THE TABLE (the owner, 2026-11-09, said twice: "it closed the new ui, then opened the old task up with
// dots on bottom"): New's press opens a task made a second ago, which no rail row holds yet, so nothing draws at the press (pressOnto) - put
// down then, the card took itself away and the task it had been opened over stood under the "…" until the read landed. Held while it is the
// live page and the rail has no row to draw; a row there draws at once, and the card goes with the press as ever
export const holdsNew = (msgs, browsing, rail, key) => !!key && !!browsing
  && (msgs || []).some((m) => m.id === browsing && m.role === "browse" && m.area === "new")
  && !(rail || []).some((i) => i.key === key && !i.settling);
// ...AND WHAT NEW MADE IS ITS ROW AT THE PRESS (the owner, 2026-11-16: "on new task it says sent to agent and then the bottom of the screen shows
// ... it should show ... on the agent starting, not randomly on the bottom of the canvas"): the task New just made, as the row the table draws -
// put up at the press like a rail row (AssistantView pull), its chat's starting turn under his words from there, and the "…" of the move that
// fetches its real row waiting under the fold, never at the canvas foot under New's card
// A TASK BY NUMBER IS ITS RAIL ROW, whatever key the row wears (review:, processing:, agent:...): a search hit opened `task:N`, which no row's
// key is, so nothing drew at the click, the light went out over the task left standing, and the task came a round trip later (the owner,
// 2026-11-18: "it does nothing then moves to new one slowly ... and then the walk highlight disappears"). Unjudged rows are no row to stand on
export const rowOfTask = (items, n) => (items || []).find((i) => Number(i.tid) === Number(n) && i.lane !== "unjudged") || null;
// ...`closed`: a hit on a task closed or let go, drawn as the closed card it is - with no row on the rail (pulledRow), never one drawn at the
// press and taken off a beat later when its card came back closed (the owner, live 2026-11-20)
// ...`arrived`: when it arrived, as the rail's one clock says it (a closed search hit's - search._tasks): picked, it comes back onto the rail at that
// place (funnel.bring_back), and drawn there at the click it never moves when the rail read lands
export const madeRow = (tid, title, closed = false, arrived = null) => ({ key: `task:${tid}`, kind: "task", tid: Number(tid), title: String(title || "").slice(0, 300),
  ...(closed ? { closed: true } : {}), ...(arrived ? { arrived_at: arrived, since: arrived } : {}) });
// ...AND A TASK'S ROW FROM ITS OWN READ (taskDetail prefetchTask; a real-data replay, 2026-12-09: the server answered the task in 64 ms and the page
// drew it at 1783 ms, held on the walk's move - a write behind the store's others): a first-ever open draws it from that, the move filling it in place
export const readRow = (tid, d) => (d?.task && Number(d.task.TaskId) === Number(tid) ? madeRow(tid, d.task.Title, d.task.Status === "done") : null);
// ...and a cold link (#task=N) holds the page only until its task stands on the table - drawn from its read - never for the move behind it
export const linkLets = (hold, { answered, moving, request, onTable }) => !!hold && answered && (!moving || (request?.kind === "task" && Number(onTable?.tid) === Number(request.tid)));
// ...AND A ROUTINE'S RUN IS ITS NEW TASK AT THE PRESS, as New's is (the owner, live 2026-11-25: "I hit Run on the routine for posting, it first opened
// one I closed, then created a new one"): opened by its #task= link alone, no rail row held the run yet, so the routine's page went down at the press
// and the task under it - the run before, closed - stood there until the new one's read came. `openTask`: the canvas's (TaskHubPage.openTask); a page
// with none follows the link. False when the run made no task (a report runs in the background)
export const openRun = (data, openTask, link) => {
  const tid = Number(data?.task_id) || 0;
  if (!tid) return false;
  if (openTask) openTask(tid, { row: madeRow(tid, data.title) }); else link(`task=${tid}`);
  return true;
};
// NEXT TURNS BLUE AS SOON AS THE MOVE SAVES (the owner, 2026-11-06): a light walk answer (no rail rides) carries the walk's whole word -
// below included - and the rail on screen takes it until its own read lands, so a second press draws its row and Back stands at once
export const withWalk = (pile, walk) => (pile && walk && "below" in walk ? { ...pile, walk } : pile);
// ...and every key the rail rows `keys` name answer to: what a press takes off, whichever of them the page or the server holds
export const rowKeys = (items, keys, card = null) => {
  const out = new Set(keys.filter(Boolean));
  for (const r of items || [])
    if (keys.some((k) => answersTo(r, k) || (card?.key === k && sameRow(r, card)))) for (const k of [r.key, ...(r.aliases || [])]) out.add(k);
  return [...out];
};
// THE RAIL AS PRESSED: a press the server has not answered yet still moves its row (the put-down, ac051beb). `leaving`: the
// task being closed or deleted leaves the rail; `continuing`: a task whose session was just continued is drawn working - its
// ring spinning, where it is under Tasks - not two seconds later with the next pile (press audit B23b, 2026-10-01).
// `read`: the keys a walk press reads (rule 4) - they leave with the press, as the server's answer will have them - a row answering to one
// as an alias with them (answersTo)
// `leaving`: the task, or every task, a press is putting down (AssistantView's `leaving` holds them all)
// THE TASK HE HAS OPEN STANDS ON THE RAIL WHILE IT IS OPEN (the owner, 2026-11-22: "does search bring the new task onto rail perfectly"; walk 5:
// a closed task opened from Search had no row, nothing ringed, Back and Next relative to nothing): one the server's list does not hold is drawn
// in Tasks as it now reads - never a copy kept from before (offRail: an old open row drawn for a closed task, the owner live 2026-11-20)
// ...but never a task he is putting down (`gone`, the tids held off the rail at the press - asPressed): the table keeps it until the walk's answer
// lands, and drawn as "the task he has open" it came back at the BOTTOM of Tasks, then went (the owner, 2026-11-30, Mark done: "Not acceptable")
// THE RAIL AS HIS FILTER LEAVES IT (the owner, 2026-12-24: it picked Teams and every row stayed): the rows of the channels and the one source he
// picked (FeedView fparams), and the row on the table whatever it is. The server's rail is one build for every page, so the pick is the page's
export const filtered = (pile, by, cur = null) => {
  if (!pile?.items || !(by?.channel || by?.source)) return pile;
  const chans = by.channel ? by.channel.split(",") : null, fits = (i) => (!chans || chans.includes(i.channel)) && (!by.source || i.source === by.source);
  const t = pile.fyi_tail, at = t && { channel: t.fields.indexOf("channel"), source: t.fields.indexOf("source") };
  return { ...pile, items: pile.items.filter((i) => fits(i) || (cur && (i.key === cur.key || (!!cur.tid && i.tid === cur.tid)))),
    ...(t?.rows ? { fyi_tail: { ...t, rows: t.rows.filter((r) => fits({ channel: r[at.channel], source: r[at.source] })) } } : {}) };
};
export const withOpened = (pile, cur, gone = []) => {
  if (!pile?.items || !cur?.tid || cur.offRail || !cur.key || gone.includes(cur.tid) || pile.items.some((i) => i.tid === cur.tid || i.key === cur.key)) return pile;
  // ...drawn whole while the server's own row is still on its way: a task just made from New, or a search hit, is its key, title and number alone -
  // the goal walk saw it tall, empty under its title, with no age and a mail icon (2026-11-22). Its lane and its time stand in until then
  const lane = cur.lane || (cur.closed ? "yours" : "working"), since = cur.since || cur.when || cur.arrived_at || new Date().toISOString();
  // ...its number, its mark (his own work unless it says where it came from) and a line of what it is - the server's row says the same a beat later
  const ref = cur.ref || `TQ-${String(cur.tid).padStart(4, "0")}`, channel = cur.channel || "own", why = cur.why || (cur.closed ? "closed" : "starting");
  // ...AT ITS PLACE in the rail's order (inOrder), as the server's rail will have it: appended, a search pick stood at the foot of Tasks and
  // jumped to its place when the rail read landed (2026-12-11)
  return { ...pile, items: inOrder(pile.items, [{ ...cur, lane, since, arrived_at: cur.arrived_at || since, ref, channel, why, opened: true, order_band: 2, deferred: false, watching: false, settling: false }]) };
};
export const asPressed = (items, { leaving = null, continuing = null, read = null } = {}) => { const gone = [].concat(leaving ?? []).filter(Boolean);
  return !gone.length && !continuing && !read?.length ? items
  : items.filter((i) => !gone.includes(i.tid) && !read?.some((k) => answersTo(i, k)))
    .map((i) => (continuing && i.tid === continuing
      ? { ...i, lane: "working", order_band: 2, surfaced: false, put_down: false, deferred: false, watching: false, working: i.working || i.agent || "agent" } : i)); };
// ...and a put-down has LANDED when the server's pile no longer has the row - or has it put away: Remind me keeps the task on the
// rail under For later (`deferred`), so waiting for it to vanish hid a reminded task until a reload (UX walk, 2026-10-22) - and Watch it
// keeps it under Watching (`watching`, watch.py)
// ...put away BY THE PRESS, against `was`, the row as it stood when pressed (the owner, 2026-11-04): Mark done on a row already under
// Watching read the pile it was pressed on as landed - the row was drawn on the rail again until the server's answer took it off
export const putDownLanded = (items, tid, was = null, keys = null) => {
  if (keys) return !(items || []).some((i) => keys.some((k) => answersTo(i, k)));      // ...rows a press READ (keys): landed when none is drawn
  const r = (items || []).find((i) => i.tid === tid);
  return !r || (!!r.deferred && !was?.deferred) || (!!r.watching && !was?.watching); };
// ...and of every row put down, the ones still held off the rail by `pile`: not landed, and no read of it begun after that close's answer
// came back (`at`, the page's clock; `generated_at`, when the read began) - a rail read after the close that still has the row is the server's
// word (a message reopened it), never hidden on the page's (the owner, 2026-11-09: a second Mark done drew the first one's task back)
// ...ONE HOLD FOR EVERY ROW PUT DOWN (2026-11-09): a task closed (`tid`) and the rows a press read (`keys`: "All read, next", Next on a
// report) are held by the same rule - an FYI batch read came back for the seconds between its answer and the next rail read
// ...and a task gone from the rail is still held while it is the one on the table (`onTable`, its tid): the walk's answer has not drawn the next
// row yet, and let go it was drawn again as the task he has open (withOpened), at the bottom of Tasks
export const stillLeaving = (leaving, pile, onTable = null) => (leaving || []).filter((x) => (!putDownLanded(pile?.items, x.tid, x.was, x.keys)
  && !(x.at && Number(pile?.generated_at) > x.at)) || (!!x.tid && x.tid === onTable && !(pile?.items || []).some((i) => i.tid === x.tid)));
// when a For later row comes back: its Remind me date (an open task walked past has no clock - it is back with the next walk)
export const backAt = (item) => item?.back_at || item?.defer_until || null;
// ...and WHEN THE RAIL NEXT CHANGES WITH NO WRITE: the soonest moment a row put off comes back (ms, 0 for none). The rail is read then -
// every other change to it is a write, pushed (the owner, 2026-12-09: it was read every five minutes, and its chat every thirty seconds, for this)
export const nextBack = (items, now = Date.now()) => (items || []).reduce((soon, i) => { const at = tsMs(backAt(i));
  return at > now && (!soon || at < soon) ? at : soon; }, 0);
// ...said by timeWords.bandUntil, and every other gutter age by timeWords.band - one rule for how a time reads
// a GOAL's gutter is its date, not its age: for a goal the date is the clock (spec 2026-10-12)
const MONTHS = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"];
export const dueWord = (iso) => {
  const m = /^(\d{4})-(\d{2})-(\d{2})/.exec(String(iso || ""));
  return m ? `${MONTHS[Number(m[2]) - 1]} ${Number(m[3])}` : "";
};
export const levelLabel = (level) => LEVEL_META[level]?.word || "";
// the levels actually present, in the order the rail draws them - the jump menu's entries
export const levelsOf = (items) => LEVEL_ORDER.filter((level) => (items || []).some((i) => levelOf(i) === level));

// The ink each level's heading takes. Importance exists on the CATEGORY and nowhere else in this
// product (the owner, 2026-09-16: "we don't have importance besides for the 4 categories"), so the
// heading is the only thing on the rail that carries a role colour - the dot beside a row is its
// SOURCE, and a row's own word is gone. theme.jsx ROLES, named rather than copied.
export const LEVEL_ROLE = { task: "you", watching: "passed", later: "passed", reports: "info", ideas: "info", fyi: "muted" };

// ── how the rail divides the height it has ────────────────────────────────────────────────────
// tasks are NEVER capped: a task behind a "4 more" button is a task you do not do. Whatever is left over
// goes to reports, then fyi, each keeping a floor of two - below that a band is a heading and a
// button, which is worse than absent. If that still overflows nothing is crushed further and the
// rail scrolls, so the only thing ever below the fold is work, in rank order.
// The rail's own geometry, in one place - and it has to be what is actually PAINTED, or the rail
// overflows the screen it was measured against. Read off assistantView.css: a row is 30px + its 3px
// gap; a heading is 7 margin + 9/7 padding + its line + a 1px rule; a "more" button is 5 + 3/3 + its
// line + 2. FOOT is what sits under the last band - the pile's own padding and the scroller's.
export const ROW_PX = 33, HEAD_PX = 36, MORE_PX = 28, FOOT_PX = 64;
export const CAPPED = ["reports", "ideas", "fyi"];
export const FLOOR = 2;
// For later is sorted by when each comes back, soonest first (no time known sorts last); every other band keeps the server's order
const soonest = (a, b) => (Date.parse(String(backAt(a) || "").replace(" ", "T")) || Infinity) - (Date.parse(String(backAt(b) || "").replace(" ", "T")) || Infinity);
// the walk's clock for a row (funnel.order_key): when it ARRIVED - never its newest activity, or a reply or an agent moved it (the
// owner, 2026-10-22: "set by time, oldest to newest and then never move") - oldest first inside every section, reports too (2026-10-22:
// "reports should go oldest first like everything else")
const walkAt = (i) => Date.parse(String(i?.arrived_at || "").replace(" ", "T")) || 0;
// ...and a TIE IN THE SAME SECOND by ids that never change - the task number, then the row's first message, then the key - the server's
// own rule (funnel.place_id), line for line. A row put back by arrival alone went after every row of its second while the server had
// it before them: two dashboards filed together swapped and were drawn over each other as the rail moved (the dead-end walk's SWAP,
// 2026-10-25). Never insertion order, never a hash alone.
const num = (x) => (x === null || x === undefined || x === "" || x === true || x === false || !Number.isInteger(Number(x)) ? null : Number(x));
export const placeId = (i) => {
  const tid = num(i?.tid);
  const mids = (i?.member_ids || []).map(String).filter((m) => m.startsWith("message:")).map((m) => num(m.slice(8))).filter((n) => n !== null);
  const mid = tid !== null ? null : mids.length ? Math.min(...mids) : num(i?.mid);       // a task's own rows keep their key between them
  // ...and a row with neither (an idea, a review on its own) by its first member, kind then number - funnel.first_member
  const first = tid !== null || mid !== null ? "" : (i?.member_ids || []).map(String).map((m) => [m.slice(0, m.indexOf(":")), num(m.slice(m.indexOf(":") + 1))])
    .filter(([k, n]) => k && n !== null && n >= 0).map(([k, n]) => `${k}:${String(n).padStart(12, "0")}`).sort()[0] || "";
  return [tid === null ? 1 : 0, tid ?? 0, mid === null ? 1 : 0, mid ?? 0, first, String(i?.key || "")];
};
// a row's place inside its section (funnel.order_key past the section): today's brief, a known arrival, the arrival, then placeId
const placeOf = (i) => [i?.brief_today ? 0 : 1, walkAt(i) ? 0 : 1, walkAt(i), ...placeId(i)];
export const placeOrder = (a, b) => {
  const x = placeOf(a), y = placeOf(b);
  for (let k = 0; k < x.length; k += 1) if (x[k] !== y[k]) return x[k] < y[k] ? -1 : 1;
  return 0;
};
// ...and the age the rail's gutter says is that same clock, so the column reads in the order the rows are drawn
// (the last message was tried on 2026-10-22: placed by arrival, labelled by its newest mail, the column read 1d, 1d, 2h, 1d, 2h - a
// user reported the tasks out of order; the owner, 2026-10-23, chose the arrival)
// ...and a reply never moves the row nor changes that age; the age's hover says both clocks (the owner, 2026-10-23). The "+N" it wore
// beside the age for the replies since it was last opened is gone (2026-10-26): what came in since is read inside the task.
export const ageHover = (i) => [i?.arrived_at && `arrived ${fmtDateTime(i.arrived_at)}`, i?.last_at && `last message ${ago(i.last_at)}`]
  .filter(Boolean).join(" · ") || undefined;
// ...and the line under its title is the newest message, who said it and what
export const latestLine = (i) => (i?.latest?.text ? [i.latest.who, i.latest.text].filter(Boolean).join(": ") : "");
// THE ROW ON THE TABLE SAYS ITS AGE ONCE (the audit, 2026-11-15: "4h" in the gutter, then "asked 4 hours ago. · 4h ago" under the title):
// the gutter is its age. The line under the title carries a time only where it is ANOTHER one - a newer message's, a wait that began
// after it arrived - and a meeting's, which is when it starts. ...never one BEFORE it (his live app, 2026-12-02: a routine's task, made three
// days before and reopened by this morning's run, read "3d ago" under the title - its creation, not its arrival)
export const subLine = (i, why = "", now) => {
  const gutter = band(i?.arrived_at, now), after = (at) => !i?.arrived_at || (minsSince(at, now) ?? 0) < (minsSince(i.arrived_at, now) ?? 0);
  const other = (at) => (at && after(at) && band(at, now) !== gutter ? ago(at, now) : "");
  return (latestLine(i) ? [latestLine(i), other(i.last_at)] : [why, i?.kind === "meeting" ? age(i.when, now) : other(i?.since || i?.when)]).filter(Boolean).join(" · ");
};
// A ROW FROM OUTSIDE THE PILE - the task on the table pulled by name, a batch's members put back - TAKES ITS PLACE in the rail's
// order: it was drawn first, above every row of its section, so the row on the table jumped to the top (2026-10-22: "on the table
// should never move them")
export const inOrder = (rows, extra) => (extra || []).reduce((out, x) => {
  const level = levelOf(x);
  const at = out.findIndex((r) => levelOf(r) === level && placeOrder(r, x) > 0);
  return at < 0 ? [...out, x] : [...out.slice(0, at), x, ...out.slice(at)];
}, [...(rows || [])]);
// `pin` {key, level}: the row on the table keeps the band it was in when it was opened (AssistantView's Pile). A task whose agent
// starts, asks or stops no longer changes band at all: every open task is under Tasks (the owner, 2026-10-21).
// ...and a pinned row sits in its band WHERE THE WALK'S ORDER PUTS IT: it kept its own lane's place in the server's order, so a row
// from a later band was drawn under every row of the band it was pinned to - a day-old task at the bottom of its band, below 1h
// ...UNTIL THE OWNER PRESSES A MOVE ON IT (the owner, 2026-11-11: "i changed task to general agent ... it's still on watching rail"): the pin
// holds a row against a move that only opening it made, never against his own - Stop watching, or who does it changed, left the row under
// Watching until he walked off it. `presses` counts the moves made on the table's task: one more than the pin was taken at lets the band go
export const pinOf = (was, row, levels = {}, presses = 0) => (!row ? null
  : was?.key !== row.key ? { key: row.key, level: levels[row.key] || null, presses }
  : was.presses !== presses ? { ...was, level: null, presses } : was);
export const bandsOf = (items, pin = null) => {
  const held = (i) => !!pin?.level && i.key === pin.key;
  return LEVEL_ORDER
    .map((level) => {
      const rows = (items || []).filter((i) => (held(i) ? pin.level : levelOf(i)) === level);
      if (level === "later") return { level, items: [...rows].sort(soonest) };
      const moved = rows.find((i) => held(i) && levelOf(i) !== level);
      if (!moved) return { level, items: rows };
      const rest = rows.filter((i) => i !== moved);
      const at = rest.findIndex((i) => placeOrder(i, moved) > 0);
      return { level, items: at < 0 ? [...rest, moved] : [...rest.slice(0, at), moved, ...rest.slice(at)] };
    })
    .filter((b) => b.items.length);
};

// avail: pixels the rail can paint without scrolling. Returns {level: rows to draw} for the capped
// bands only; everything else draws in full. Pure, so test/funnelPile.test.mjs can pin the rule.
// ...and what to give back when the guess was still too generous. The cost model above is an
// estimate of what the browser will paint, and an estimate is always a little wrong - fonts, a
// wrapped heading, a scrollbar appearing and taking width. `trim` is the REAL overflow, measured
// after layout and converted to rows, taken off the noisiest band first (the owner, 2026-09-16:
// "why do i still see a scroll bar on the work tab").
export function trimCaps(caps, bands, rows) {
  const out = { ...caps };
  let left = Math.max(0, rows);
  for (const level of [...CAPPED].reverse()) {
    if (!left) break;
    const have = out[level];
    if (!Number.isInteger(have)) continue;
    const give = Math.min(left, Math.max(0, have - FLOOR));
    out[level] = have - give;
    left -= give;
  }
  return out;
}

export function fillCaps(avail, bands, { row = ROW_PX, head = HEAD_PX, more = MORE_PX } = {}) {
  const caps = {};
  const capped = (bands || []).filter((b) => CAPPED.includes(b.level));
  if (!capped.length) return caps;
  // the cost of a band drawn n deep - the "N more" button goes away once nothing is left hidden
  // ...and `total` is a band's whole count when part of it is not here as rows (the FYI tail, pileRows)
  const cost = (b, n) => n * row + (n < (b.total ?? b.items.length) ? more : 0);
  let used = bands.length * head
    + bands.filter((b) => !CAPPED.includes(b.level)).reduce((n, b) => n + b.items.length * row, 0);
  for (const b of capped) { caps[b.level] = Math.min(FLOOR, b.items.length); used += cost(b, caps[b.level]); }
  // ...then reports, then fyi, a row at a time while a row still fits
  for (const b of capped) {
    for (;;) {
      const n = caps[b.level];
      if (n >= b.items.length) break;
      const next = used - cost(b, n) + cost(b, n + 1);
      if (next > avail) break;
      used = next; caps[b.level] = n + 1;
    }
  }
  return caps;
}
// HOW FAR FROM CLEAR is the rail's headings added up - the FYI not paged in yet with theirs - and what is on the table counts until it is
// put down. It counted the pile alone, and shown is read: a batch of 4 fyi on the table under "FYI 13", beside two other rows, said "11 away
// from clear" (the owner, 2026-10-26: "the 11 away which is wrong?"). A row being read away (`settling`) is already going.
export const awayFromClear = (bands, tail = 0) =>
  (bands || []).reduce((n, b) => n + b.items.filter((i) => !i.settling).length + (b.level === "fyi" ? tail : 0), 0);
// THE FYI BAND FILLS THE ROOM IT HAS (the owner, 2026-10-26: "why does the fyi items not scroll out? meaning why does it say 9 more
// fyi"): rows of it the page has not asked for yet (`total` past its rows, pileRows' tail) were only fetched once the band was opened by
// hand, so a tall rail drew a few rows, "N more fyi" and empty space under them. True while every row here is drawn and one more would fit.
export const fyiHasRoom = (avail, bands) => {
  const b = (bands || []).find((x) => x.level === "fyi");
  if (!b || !((b.total ?? 0) > b.items.length)) return false;
  return (fillCaps(avail, (bands || []).map((x) => (x === b ? { ...x, items: [...x.items, {}] } : x))).fyi ?? 0) > b.items.length;
};

// A live event says "something was written". If a FORCED pile load STARTED after the newest event
// of the burst arrived, that load read the database after the write committed (the event is sent
// on commit), so a second reload would fetch the same rows again. A press of Next did exactly that:
// the turn's own reload landed the fresh rows, and the settle's feed-changed still fired a fourth
// full build 1.5s later - the visible gap between the old rows vanishing and the next four appearing
// (2026-09-17). Compared against the load's START, never its end: a load that began before the
// write and finished after it read stale rows and must not be counted.
export const coveredByReload = (meta, forcedStartedAt) =>
  !!(meta && meta.lastAt && forcedStartedAt && meta.lastAt <= forcedStartedAt);

// A rail that came WITH an answer (a turn's, a settle's) was read on the server after that write;
// `generated_at` is when that read began, on the server's clock. Events older than it were seen by
// the read. It is never taken as later than now: a server clock ahead of ours must not cover a write
// the read did not see - the safe error is one reload too many, never one too few.
export const heldSince = (pile, now = Date.now()) => {
  const at = Number(pile?.generated_at);
  return Number.isFinite(at) && at > 0 ? Math.min(at, now) : now;
};

// ── the FYI tail (funnel.page_fyi) ─────────────────────────────────────────────────────────────
// Six months of plain FYI was most of a big mailbox's rail and of every answer, while the rail draws a handful of them. The
// page asks for FYI_PAGE of them whole; the rest come as `fyi_tail`, only the fields the page COUNTS by. So whatever DRAWS
// or ACTS reads pile.items - the row on the table and the walk's next pick are always among them - and whatever COUNTS
// (a heading, the day's opener, "in today", "N more fyi") reads pileRows, which is every row, the same as before paging.
export const FYI_PAGE = 50;
const tails = new WeakMap();
export const fyiTail = (pile) => {
  const t = pile?.fyi_tail;
  if (!t || !Array.isArray(t.rows) || !t.rows.length) return [];
  let rows = tails.get(t);
  if (!rows) {
    rows = t.rows.map((r) => {
      const o = { lane: t.lane, order_band: t.order_band };
      t.fields.forEach((f, n) => { if (f !== "shows_who") o[f] = r[n]; else if (r[n] != null) o.shows = { who: r[n] }; });
      return o;
    });
    tails.set(t, rows);
  }
  return rows;
};
export const pileRows = (pile) => {
  const tail = fyiTail(pile);
  return tail.length ? [...(pile?.items || []), ...tail] : (pile?.items || []);
};
