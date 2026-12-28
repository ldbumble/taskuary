// THE TASK PAGE'S LAYOUT: what it came FROM, and the one chat where the agent works and every draft, Send and close is (the owner,
// 2026-11-06: "there should no longer be close out code anywhere"). Pure, so node --test reads it.
import { channelName } from "./taskSources.js";
import { personName, senderName } from "./personName.js";
import { plural } from "./timeWords.js";
import { fmtDate } from "./dates.js";
import { drawerLit, mainView, sectionOf, stageOf } from "./stages.js";
import { waitingEmails } from "./taskLifecycle.js";

// THE MESSAGE BOX IS ALWAYS ON SCREEN (the owner, 2026-12-14, a question card on his screen: "and no input box?? what happened here"): the chat's
// box is its room's foot, so nothing over it may be taller than the view it is seen in. The canvas view is the chat body's height and no more
// (CanvasItem; 100cqh + 14px + its 12px margin is the body's whole height) - a 340px floor stood taller than the body of a window ~560px high,
// and the box went under the dock's Back / Next. The chat's room in a section laid side by side fills that section (it is absolutely placed, its
// height known) by flex - a 240px floor over a guess at the heads above it (100cqh - 113px) ran past the section's foot whenever the window
// was short or the strip's buttons took a second row. Only a stacked page (a phone's) keeps a floor: it scrolls as a whole there
export const CANVAS_ITEM_HEIGHT = "calc(100cqh + 14px)";
export const chatRoomFloor = ({ canvas = false, twoUp = false } = {}) => (twoUp ? 0 : canvas ? "max(240px, calc(100cqh - 113px))" : { xs: 360, md: 420 });

// WHILE AN AGENT WORKS THE WORK TAKES THE WHOLE WIDTH: a live session - coding or general, working or waiting on you (the rail's
// spinning ring, or its hand) - and From folds to one line over it; the terminal is never covered or squeezed. `sessionView` is the
// page's own "the session fills the page" (a live session the owner has not stepped back from).
// ...AND ONCE IT HAS ACTED (the owner, 2026-10-22): an agent that stopped or finished with its Result (`result`), or whose run failed
// (`failed`, its reason and Try again), keeps the whole width too, From folded over it. Two columns - From | Reply - only where no
// agent ran or none was ever started: a plain mail or chat task with its draft, a held task.
// ...UNTIL 2026-10-25 (the owner: "keep agent working and everything the same with full agent screen ... but keep the 2 columns for when
// agent is not working"): only a LIVE session takes the whole width now.

// THE FOCUS (the owner, 2026-10-25: "shading for what to focus on"), which makes the stage: the agent's part once it has a Result (or its run
// failed); the reply where it is the move ("reply"); a goal's Steps or a to-do's checklist (`list`), else the block that carries the ask
// ("source"). A task waiting on a person has nothing white ("none"). A draft or emails waiting for Send (`owed`) are the move even under a
// finished agent (the owner, 2026-10-27).
export const focusOf = ({ live = false, result = false, failed = false, pane = "", waiting = false, list = false, owed = false } = {}) =>
  live ? null : waiting ? "none" : owed ? "reply" : result || failed ? "agent" : pane === "agent" ? (list ? "list" : "source") : "reply";

// THE MAIN VIEW, read from the one stage model (stages.json, the owner 2026-10-26: "we should define this well"): the focus and what is
// drafted (`drafted`: a draft, emails owed, a close, a write-up) make the stage, and the stage names its main view and whether the other
// part's tab is lit. `stacked`: a phone's narrow body keeps its one stacked page (null). `closed`: a closed task is `done`
export const mainOf = ({ sessionView = false, stacked = false, focus = null, drafted = false, closed = false } = {}) =>
  mainView({ stage: stageOf({ focus, drafted, closed }), sessionView, stacked });
// ...WHICH DRAWER HOLDS WHAT IS NEXT, so its tab is lit: the right one where the task is the page but the move is the reply (nothing
// drafted yet) or an agent (an ask nothing has worked: "source"). A to-do's or a goal's list is itself the move; Came from is context only.
export const nextInDrawer = ({ main = null, focus = null } = {}) => drawerLit({ main, stage: stageOf({ focus }) });

// WHAT THE TASK IS UP TO, the agent or the reply - the focus the stage is read from. The page's focus (taskLifecycle.focusStage) decides
// between them; where it named the task itself, what the task is for: the reply for a reply with somebody to answer, else the agent.
// An agent's RESULT stays the move while nothing waits on a Send (the owner, 2026-10-22). `replyHas`: a draft, emails, a close, a failed
// write-up. `picked`: opened by hand.
export const workPane = ({ stage, kind, hasSender, codeRun = false, result = false, replyHas = false, picked = false }) => {
  if (stage === "reply" && result && !hasSender && !replyHas && !picked) return "agent";
  if (stage === "agent" || stage === "reply") return stage;
  if (codeRun) return "reply";
  return hasSender && !["coding", "general"].includes(kind) ? "reply" : "agent";
};

// WHAT WAITS ON THE OWNER'S SEND, which makes the stage: `waits` - a reply draft, a proposal or a drafted email waiting for Send (the next
// move); `has` - that, or a reply that went, a close, an answer given outside. An email the checklist owes with
// NOTHING DRAFTED for it is not a draft (the owner, 2026-11-02); the server's stage reads the same (stages.facts `drafted`)
export const replyHolds = ({ pending = false, sent = false, proposals = 0, checklist = [], reviews = [], ended = false, outside = 0, closed = false } = {}) => {
  const waits = !!(pending || proposals || waitingEmails(checklist, reviews));
  return { has: waits || !!(sent || ended || outside || closed), waits };
};

// THE ONE LINE From folds to: who it came from and how many messages ("Gail Moreno · 3 messages"), a workflow's name, or - with
// no message at all - where it was made
export const fromLine = ({ sender = null, count = 0, workflow = null, made = "" } = {}) => {
  if (count && sender) return [senderName(sender) || channelName(sender.Channel), plural(count, "message")].join(" · ");
  if (workflow) return `Routine · ${workflow.title}`;
  return made || "";
};

// TWO SECTIONS, IN THE ORDER THE WORK FLOWS: what came in, and the one chat (the owner, 2026-11-06, on a to-do still showing Close out: "i
// thought we removed this from everywhere? ... there should no longer be close out code anywhere"). Every kind - general, reply, coding, a
// plain to-do - is Came from and its chat; a draft's Send, the emails owed, the landing, the hand-off and the close are cards in the chat,
// and the task's buttons ride its strip. One is open and fills the width, the other a closed tab that says where it stands.
export const SECTIONS = [{ key: "from", n: 1, name: "Came from" }, { key: "agent", n: 2, name: "Agent" }];
// ...a live CODING terminal: a general agent's own chat is a session too (mode "assistant"); a coding CLI's is a toggle in its chat (GeneralWorkspace)
export const liveTerminal = (term) => !!term?.alive && term.mode !== "assistant";
// ...A PLAIN TO-DO NO AGENT HAS TOUCHED IS ONE SECTION (the owner, 2026-11-06: the "Agent - not started" column beside a to-do): what came in,
// the box under it - typing there starts the agent, and its chat then joins as the second section. `started`: any agent ever on it
export const soloTodo = ({ kind, started = false } = {}) => kind === "task" && !started;
// ...and it opens where triage put it - on what came in (the owner, 2026-11-05: "if the triage says it is just a todo ... it should open on
// the came from section only") or, once an agent has a Result or a draft on it, where its stage is; every other kind opens on its chat
// ...ONE RULE FOR EVERY KIND (the owner, 2026-11-08): a task with any agent or chat on it - a session, a turn, a draft - opens on its chat, Came
// from folded to the thin arrow tab, so the message shows once, in the chat; one with nothing but what came in opens on Came from. `chat`: the
// page's own reading (TaskPage anyChat); left out, a to-do's stage or any other kind's chat answers it
export const homeSection = (kind, stage, chat = kind !== "task" || sectionOf(stage) === "agent") => (chat ? "agent" : "from");
// ...AND A CHAT THAT LANDS LATE STILL OPENS IT (New's Draft it, 2026-11-12): a task read before its draft was written homed on Came from, and the
// draft and its Send sat in the folded chat under "ready to send". Whether the task has a chat is latched per task (`of`): once there it stays,
// so a Send that takes the draft away never folds the page back
export const chatLatch = (memo, of, chat) => ({ of, on: (memo?.of === of && memo.on) || !!chat });
// THE FADE IS A SWITCH'S (the rail walk, 2026-11-12): a section opened by a switch fades its words in once its slot has widened (TaskPage
// SECTION); the one an item is FIRST drawn on draws at once - the fade ran there too, and every Next and row click drew the next task's
// header over an empty body for ~0.4s. `memo`: the page's own record, kept per item (`of`); `home`: the section it opens on, where known
// (else its first one drawn). Returns the next record; its `moved` says whether the open section fades.
export const sectionFade = (memo, open, of, home = null) => (!memo || memo.of !== of || memo.first == null
  ? { of, first: home ?? open, moved: false }
  // ...and the page's OWN move home is no switch (the bug hunt, 2026-11-12: a job just made was laid on Came from before its chat was read,
  // then homed on the chat and faded it in over ~0.4s of empty body): it becomes the section first drawn
  : open != null && open === home && open !== memo.first && !memo.moved ? { ...memo, first: open }
  : { ...memo, moved: memo.moved || (open != null && open !== memo.first) });
// ...EACH SECTION'S SLOT (TaskPage, ItemSections): a closed one its tab's width `w`, the open one the rest
export const SLOT_MS = 220;
// ...and ONLY HIS SWITCH MOVES (`move`, taskLayout.sectionFade, as the fade): the page's own placing - a task drawn from the rail, then homed on its
// chat once its detail lands - draws at once (the owner, 2026-12-07: "It switches mostly instantly but the task does not expand to wider size right away")
export const SLOT = (open, w, move) => ({ position: "relative", overflow: "hidden", minWidth: 0, minHeight: 0, flex: open ? "1 1 0px" : `0 0 ${w}px`,
  transition: move ? `flex-grow ${SLOT_MS}ms ease, flex-basis ${SLOT_MS}ms ease` : "none", "@media (prefers-reduced-motion: reduce)": { transition: "none" } });
// ...a closed tab says MORE than its name (the owner, 2026-10-27: "maybe a little smaller and have more summary on each one"): three or four
// short lines, each clamped so a tab never scrolls. Words quoted are somebody's own; each line only where there is something to say.
// ...and read like a book's SPINE (the owner, 2026-10-27): its `lines` at the top under the name, its `foot` - the one status line - at the
// bottom over a thin rule, the section's number under it
const q = (s) => (s ? `“${String(s).replace(/\s+/g, " ").trim()}”` : "");
// ...Came from: who, on what, when; their latest words; how many - and at its foot what triage made of it ("✓ Sorted: a reply to send · normal priority")
// ...AT A GLANCE (the owner, 2026-10-27: "show more"): on what and how many, then every message newest first - who, and a short line each;
// the tab draws as many as fit, newest down with none skipped (TaskPage fitTabLines) - a fixed three under "4 messages" read as one lost
// ...never more than a spine can hold, though (TAB_MOST): a 1,500-line chat drew 1,500 lines into the tab to measure and hide all but a dozen,
// a second of the click that opened it (the owner, 2026-11-01: "this still happens")
export const TAB_MOST = 40;
// ...and under the first line whom it went to, when anyone but the owner was on it (`to`, taskSources.toLine - the owner, 2026-11-03)
// ...WHO it came from, for its first line: an email's sender by name - its SourceName is the owner's own mailbox, and the spine of every mail
// task read "alex@northwind.example · 1 message" (the overnight run, 2026-11-03) - and a chat's room (a WhatsApp group, a Teams channel) by its own
// ...and A ROOM THAT IS AN ACCOUNT IS WHERE IT CAME IN, never the chat (the owner, 2026-11-17, of a Teams task: "why does it say my email when
// it's from a teams thing?" - the Teams reader names the mailbox it read through): the chat is its topic, and a chat with no topic is its person
const UNNAMED = /^Teams (?:chat with (.+)|group|meeting|chat)$/i;
export const cameFrom = (m) => {
  if (!m) return "";
  if (String(m.Channel || "").toLowerCase() === "email") return senderName(m);
  if (!String(m.SourceName || "").includes("@")) return String(m.SourceName || "");
  const s = String(m.Subject || "").trim(), u = s.match(UNNAMED);
  return (u ? u[1] || personName(m.FromName) : s || personName(m.FromName)) || String(m.FromEmail || "");
};
// THE PILL ON THE BOX IS THE CONNECTION AND THE CHAT (the owner, 2026-11-17: "pill should be what the message connection card source is"):
// "Teams · MFA Security App Help", "WhatsApp · Finance team", "Email · Gail Moreno", "Report · End of day checkup"
// ...his own ask is the channel alone: its source is himself (ownwork.SOURCE "you"), never a second word for him
export const cameChip = (m) => { const f = cameFrom(m); return !f ? "" : /^you$/i.test(f) ? channelName(m.Channel) : `${channelName(m.Channel)} · ${f}`; };
// ...and THE MARKS triage put on the message (its `judged`: how hard the work, whether its data is sensitive), only where not ordinary - drawn
// beside who sent it on What came in (the owner, 2026-11-25: "sensitive data" stood under the attachments pill)
export const judgedMarks = (j) => [j?.difficulty === "hard" && "hard work", j?.data_class === "sensitive" && "sensitive data"].filter(Boolean).join(" · ");
export const fromStatus = ({ channel = "", count = 0, msgs = [], workflow = null, made = "", sorted = "", to = "" } = {}) => ({
  lines: [count ? [channel, plural(count, "message")].filter(Boolean).join(" · ") : workflow ? `Routine · ${workflow.title}` : made, to,
    ...msgs.slice(0, TAB_MOST).map((m) => `${m.who}: ${q(m.words)}`)].filter(Boolean),
  foot: sorted ? `✓ ${sorted}` : "" });
// ...the Agent: its name and where it stands, what it did in a line, what it made - and at its foot its state
// ...and a start held back for a free agent slot says so (`queued`, QueuedStart), never "not started" over a start already on its way (2026-11-04)
export const agentWord = ({ live = false, waiting = false, failed = false, stopped = false, result = false, record = false, codeRun = false, queued = false } = {}) =>
  live ? (waiting ? "needs you" : "working") : queued ? "waiting its turn" : failed ? "failed" : stopped ? "stopped" : result ? "replied" : record ? "ran" : codeRun ? "steps ran by code" : "not started";
// ...what an AGENT REPORT says in a line: its Summary, else its first line of words - never the "AGENT REPORT" marker it opens with (the
// state matrix, 2026-10-28: the Agent tab of a task whose sender wrote again read "general · ran / AGENT REPORT")
export const reportLine = (body) => {
  const ls = String(body || "").split("\n").map((l) => l.trim()).filter((l) => l && !/^(AGENT REPORT|LAST MESSAGE)$/i.test(l));
  const i = Math.max(0, ls.findIndex((l) => /^Summary:/i.test(l)));
  const line = (ls[i] || "").replace(/^(Summary|Determination):\s*/i, "");
  // ...and a line that ends on a colon is not a summary, it introduces the next one ("It says:" with nothing after - the email walk,
  // 2026-10-29): the line it opens rides with it
  return line.endsWith(":") && ls[i + 1] ? `${line} ${ls[i + 1]}` : line;
};
export const agentStatus = ({ name = "", word = "not started", said = "", made = "" } = {}) => ({
  lines: [[name, word].filter(Boolean).join(" · "), said, made ? `Made: ${made}` : ""].filter(Boolean),
  foot: word === "replied" ? "✓ Replied" : "" });

// THE ASK IS THE MESSAGE'S OWN WORDS when triage left no summary of its own (the task-view cleanup, owner-approved 2026-10-25): said
// once, under the title, and From does not open the same words again as the message under it. Spacing and line breaks aside.
// ...kept for the last few strings: a task's whole mail bodies were squashed again for every test of every line, on every draw
const squashed = new Map();
const squash = (s) => { s = String(s || ""); if (s.length < 200) return s.replace(/\s+/g, " ").trim();
  let v = squashed.get(s); if (v === undefined) { if (squashed.size > 64) squashed.clear(); squashed.set(s, v = s.replace(/\s+/g, " ").trim()); } return v; };
export const sameWords = (a, b) => !!squash(a) && squash(a) === squash(b);
// ...and AN ASK THAT IS THE MESSAGE'S OWN WORDS - all of them, or a stretch of them - is read once, in What came in (the product audit, 2026-11-08)
export const askInBody = (ask, body) => !!squash(ask) && squash(ask).length >= 20 && squash(body).includes(squash(ask));
// ...and THE ASK THAT IS THE TITLE is not said under it again (the owner, 2026-10-26, a skill task on a laptop: "you can't see anything.
// there are too many lines on top"): the same words, or a title cut from the ask's own start (a skill's is its first 100 characters) -
// whoever waits on it still gets the band, and the ask's whole words are the title's hover
export const askIsTitle = (ask, title) => {
  const a = squash(ask).toLowerCase(), t = squash(title).replace(/(…|\.\.\.)$/, "").trim().toLowerCase();
  return !!a && (a === t || (t.length >= 24 && a.startsWith(t)) || (a.length >= 24 && t.endsWith(a)));
};
// WHAT THE TASK IS ABOUT, the first box of Came from (the owner, 2026-11-29: "The left box on top should say clearly what this task is about
// with todo's ... it's just a bunch of things to look at and nothing stands out"): its ask in one sentence - one that is neither the title's
// words nor the one message's (askIsTitle, askInBody: those are read where they stand) - else the title itself, so the box is never empty;
// and where it stands now, the stored lines that say so (whom it waits on, what a watch waits for, the news that opened it again, the day it
// is put away until). Stored facts only: triage only routes, and an agent's own account is in its chat
// ...and A SENTENCE ABOUT IT, NEVER THE MAIL'S WORDS (the owner, 2026-11-30: the box led with a CFO's one-line note, her signature and a
// confidentiality notice): a written summary, else triage's why - each only when it is not a stretch of what came in (`words`, the raw
// bodies) - else the title. A line of `now` given as [line, short] says `short` when `line` already holds the lead: a watch's "Watching:
// <why> - back when ..." under that same why reads "Watching - back when ..."
const bare = (s) => squash(s).toLowerCase().replace(/[.\s]+$/, "");
export const aboutOf = ({ title = "", summary = "", why = "", words = "", now = [] } = {}) => {
  const lead = squash([summary, why].find((s) => squash(s) && !askIsTitle(s, title) && !askInBody(s, words) && !sameWords(s, words)) || "");
  const said = (l) => Array.isArray(l) ? (lead && bare(l[0]).includes(bare(lead)) ? l[1] : l[0]) : l;
  return { lead: lead || squash(title), said: !!lead, now: now.map(said).map(squash).filter(Boolean) };
};

// WHO A TASK WAITS ON (the owner, 2026-10-25): a task handed to a person opens on them - "Waiting on Ray. Due Oct 23, 2 days late."
// The name is the one their own mail on the task signs with, else the address read as a name, the way the server reads a step's
// holder (processing_unread.holder_name). Null where the task waits on nobody: not waiting, or held by an agent.
export const holderName = (addr) => String(addr || "").split("@")[0].split(/[._-]+/).filter(Boolean)
  .map((p) => p[0].toUpperCase() + p.slice(1)).join(" ");
export const waitingOn = ({ task = {}, messages = [], now = new Date() } = {}) => {
  const who = String(task.Assignee || "");
  if (task.Status !== "waiting" || !who.startsWith("person:")) return null;
  const addr = who.slice(7), mail = messages.find((m) => String(m.FromEmail || "").toLowerCase() === addr.toLowerCase() && m.FromName);
  const name = personName(mail?.FromName) || holderName(addr) || addr;
  const due = /^\d{4}-\d{2}-\d{2}/.test(String(task.DueAt || "")) ? new Date(`${String(task.DueAt).slice(0, 10)}T00:00:00`) : null;
  const today = new Date(now.getFullYear(), now.getMonth(), now.getDate());
  const late = due ? Math.round((today - due) / 86400000) : 0;
  const when = !due ? "" : ` Due ${fmtDate(due, [], { month: "short", day: "numeric" })}${late > 0 ? `, ${plural(late, "day")} late` : late === 0 ? ", today" : ""}.`;
  return { name, line: `Waiting on ${name}.${when}` };
};
