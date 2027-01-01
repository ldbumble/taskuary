import { taskActivity, showActivity } from "./taskActivity.js";
import ReviewExchange from "./ReviewExchange.jsx";
import React, { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { flushSync } from "react-dom";
import { DotsSlot, PendingReply, Transient, useDotsHost } from "./Transient.jsx";
import { noteChat } from "./chatRows.js";
import { landingKey } from "./landing.js";
import { says, subState } from "./laneSays.js";
import {
  AssistantRuntimeProvider, ComposerPrimitive, ThreadPrimitive, useLocalRuntime,
} from "@assistant-ui/react";
import { Alert, Box, Button, CircularProgress, Popover, Typography } from "@mui/material";
import SendIcon from "@mui/icons-material/ArrowUpward";
import OpenInFullIcon from "@mui/icons-material/OpenInFull";
import CloseFullscreenIcon from "@mui/icons-material/CloseFullscreen";
import api from "./api.js";
import { SETUP_CHANGED } from "./wrote.js";
import { liveUp, onTask } from "./live.js";
import { AHEAD, changes, coalesced, looking, whenSeen } from "./visible.js";
import { noteRead, viewOf } from "./cardView.js";
import { aheadChat, noteState, openRead, touchTask, touched, unmoved } from "./taskDetail.js";
import { askedAt, chatOf, hear, land, stream } from "./chatStore.js";
import { AttachChip, fileChips, fileState, usePromptImages, useSendWhenUp } from "./promptImages.jsx";
import { holdUnsent, putBack } from "./unsent.js";
import { baseName } from "./agentSteps.js";
import { AgentSteps, NowLine, turnMore, useWaitClock } from "./AgentStepRows.jsx";
import SwarmStrip from "./SwarmStrip.jsx";
import HeldSteps from "./HeldSteps.jsx";
import { agentPills, calmParts, chatSource, waitingShown, eventsOf, turnSteps, hasParts, isPastCard, standing, heldAtEnd, atChatBottom, VIEW_PLACED, wheelLetsGo, foldHolds, followAt, anchorOf, anchorShift, endAt, footOf, openAt, openRow, leaveAt, lastRow, followsNew, comeForward, revealAt, signAt, PRESSED_FOR, turnParts, withCards, cardWaits, stillOwed, turnHeads, activityHeading, nowDoing, withMine, waitingChips, workingLine, startPending, unborn, waitingOn, askTurn, askedFirst, runsOf, saidOf, foldShown, folding, viewHomes, viewAt, runFold, paneRuns } from "./chatStream.js";
import { activityLabel } from "./agentSteps.js";
import { detailFor, ownDetail, useOwnDetail } from "./chatDetail.js";
import { useChatDefaults } from "./DetailSlider.jsx";
import { Hunk } from "./DiffView.jsx";
import { editHunks } from "./diffView.js";
// ...a file he sent, by its own name: the upload's stamp (server.prompt_file) is not his, and neither is the folder
export const fileName = (p) => String(p).split(/[\\/]/).pop().replace(/^\d{8}-\d{6}-[0-9a-f]{6}-/, "");
import { latest } from "./singleFlight.js";
import WriteIcon from "@mui/icons-material/EditNoteRounded";
import ViewSpec, { PlanRow } from "./ViewSpec.jsx";
import { itemRows } from "./madeTask.js";
import { wantsAsk, withoutAsk } from "./newTask.js";
import { FULL_SX, useFullScreen } from "./fullScreen.js";
import { pickFor } from "./assistantProvider.js";
import { agentName, turnStamp } from "./agentWork.js";
import { RunClock, StopBox, StopCtx, StopRun, turnStart, when } from "./RunClock.jsx";
import { AGENT_TURN, MESSAGE } from "./kinds.js";
import { LocalFiles, Md, TaskLinks } from "./md.jsx";
import { Words } from "./Words.jsx";
import { HeadMark } from "./SourceMark.jsx";
import { glider, gliderOf } from "./chatGlide.js";
import { cameIn, floatUp, landing as landingOf, landed, seats, sent as lineSent, waitedFor } from "./landLine.js";
import { SkillNames, useSkillNames } from "./skillNames.js";
import { skillTurn } from "./skillLinks.js";
import PublishedPages from "./PublishedPages.jsx";
import FolderFiles from "./FolderFiles.jsx";
import { Attachments } from "./Attachments.jsx";
import { carried, forTurn } from "./taskOutputs.js";
import TurnFiles from "./TurnFiles.jsx";
import CopyCorner from "./CopyCorner.jsx";
import { SessionPane, TerminalPane } from "./TerminalView.jsx";
import ThreadReading from "./ThreadReading.jsx";
import { askPlaceholder, heldOn, pageBars, pressable, waitsOnPage } from "./browserSplit.js";
import { BORDER, DIM, FAINT, INK, PANEL, PANEL2, mono } from "./theme.jsx";
import "./generalWorkspace.css";
import "./agentStepRows.css";
import { TaskuaryMark, useAgents } from "./ui.jsx";
import SwitchAi from "./SwitchAi.jsx";
import { confirmProviderSwitch, taskAi } from "./brainOptions.js";
import { useNewest } from "./newest.js";
import { drawn, lateNear, lateRows, nextLate, rowNow, standsNow, whenIdle } from "./lateRows.js";
import { label as btn, hint as btnHint } from "./buttons.js";
import { placeName } from "./words.js";
import ConnectAi from "./ConnectAi.jsx";
import ReviewDecision, { ActReview, AskedCard, PageCtx } from "./ReviewDecision.jsx";
import { withPicks } from "./questionsCard.js";
import { heldActsLine, proposalFrom } from "./reviewProposal.js";
import { Lit, OneBox, micInto } from "./AgentSummary.jsx";
import { usePicks } from "./SuggestChips.jsx";
import HeldStart from "./HeldStart.jsx";
import { lineName, sayLine } from "./answerAgent.js";
import { TRUST_PRESS, trustTask } from "./trustTask.js";
import { TRUST_CHANGED, heldShown, startSeen, trustPressedAt, trustStarted, withPressedStart } from "./trustStart.js";
import { readingOf } from "./threadReading.js";
import DeleteOutlineIcon from "@mui/icons-material/DeleteOutline";
import { ReviewCard } from "./Artifact.jsx";
import { GrowBox } from "./growBox.jsx";

const errText = (e) => e?.response?.data?.detail || e?.message || "The assistant could not respond.";


// The speaker of the agent's turns. In the dock this IS Taskuary's assistant; on a work window it
// is the agent named on the task, and calling it "Taskuary" there was the fourth place one window
// wore the concierge's name.
const AgentNameCtx = React.createContext("Taskuary");

// THE TASK'S OUTPUTS, for the turns that made them (taskOutputs.js): its files listed, and each file's versions
const OutputsCtx = React.createContext(null);
// ...each turn's own: the version of a file IT made, where a later turn changed it (taskOutputs.forTurn, the owner 2026-11-07)
const useTurnOutputs = (id) => { const at = React.useContext(OutputsCtx); return at && { ...at, listed: forTurn(at.listed, at.versions, id) }; };
// ...AND WHAT CAME WITH IT (the owner, 2026-11-08: a screenshot and a voice note came in on WhatsApp, and the chat showed only the words): the
// message's own files under its words, by the panel's one Attachments - a picture drawn small (a click opens it whole), a voice note a player
// over its transcript (the words), any other file a chip that opens. Every channel's bubble alike (general.mail_row `mid`, `files`)
// ...a row kept before rows carried their files (`atts`) asks for them once it is near, never every one of them as the chat opens
const CameWith = ({ x }) => x.files > 0 && x.mid ? <CameFiles x={x} /> : null;
const CameFiles = ({ x }) => { const box = useRef(null), [near, setNear] = useState(!!x.atts);
  useEffect(() => (near ? undefined : whenSeen(box.current, () => setNear(true), AHEAD)), [near]);
  return <div ref={box} className="tq-aui-arrived-files" data-tq-chat-files={x.files}>{near && <Attachments messageId={x.mid} rows={x.atts || null} dense />}</div>; };
// ...a picture with no words came in as "(no text - see the attachment)": with the picture drawn under it, the words say nothing
const mailWords = (x) => x.files > 0 && /^\(no text - see the attachments?\)$/.test(String(x.words || "").trim()) ? "" : x.words;
// WHERE THE CHAT IS THE TASK'S HOME (taskLayout.chatHome) it is one stream, oldest to newest (the owner, 2026-11-04: "it should be one chat as
// a agent thinking"): triage's reading opens it, Taskuary's instructions are not drawn, and the mail that woke a turn is a timestamped line
// over the turn it woke - "↓ 2:14 PM · Ray Colton wrote again: …" - its words whole on hover. A brief with no mail (the first) says nothing
const ChatCtx = React.createContext(false);

// IT IS A CHAT (the owner, 2026-11-05: "show the taskuary stuff on left. the inputs on right meaning little email logo like the rail ... that
// shows trigger says something emails came in from x and was sent to agent.. then as new one comes in another one on right side"): each mail that
// started or woke a turn is a prompt on the RIGHT - its channel's mark, who, when - with the answer it woke under it on the left. The owner's own
// reply sent outside Taskuary is no prompt: it stands on the left among the lines it answers (Arrived, 2026-11-08)
const CHANNEL_WORD = { email: "Email", whatsapp: "WhatsApp message", teams: "Teams message", slack: "Slack message", telegram: "Telegram message", sms: "Text" };
// ...and a burst from one sender reads as one: the next message of the same person on the same channel carries its time alone (the owner's
// four WhatsApp messages in a minute, 2026-11-05: the same "WhatsApp message from … · sent to Taskuary" over each)
// ...who and when, after its place's logo (SourceMark) - no "sent to Taskuary" (the owner, 2026-11-05: every input goes to it; the words said nothing)
const sameAs = (a, b) => !!a && !!b && a.who === b.who && String(a.channel || "") === String(b.channel || "");
// ...and in the same minute as the one before, no head at all: "6:22 PM" over three lines in a row said nothing (the scenario run, 2026-11-06)
// ...THE OWNER'S OWN REPLY, sent from their phone between the other side's lines, stands among them in time order (the owner, 2026-11-08: "it
// should be left side thing but written as you responded"): on the LEFT, "You · on WhatsApp · 5:20 PM" - their answer on the thread, never a
// prompt to the agent (channels.ingest_own_message wakes no turn; the next one hears it)
const ON_WORD = { email: "by email", whatsapp: "on WhatsApp", teams: "on Teams", slack: "on Slack", telegram: "on Telegram", sms: "by text" };
// ...and a start nobody typed - a routine's run, a report's - names itself: "From the routine Weekly post drafts" (conversation.started_by)
// ...its time beside it, lighter, set off by room as the agent's own is, and never broken over two lines: a dot before it was left hanging at the
// line's end where a long name put the time under it
const When = ({ children }) => <span className="tq-aui-when">{children}</span>;
const headOf = (x) => x.head ? [x.head] : x.own ? ["You", ON_WORD[String(x.channel || "").toLowerCase()] || "outside Taskuary"]
  : [`${CHANNEL_WORD[String(x.channel || "").toLowerCase()] || "Message"} from ${x.who || "someone"}`];
// the subject when it says something the words do not: not over a chat line (none), not the same as the line before's, not the words themselves
export const subjectOf = (x, prev) => { const sub = String(x?.subject || "").trim(), bare = (v) => String(v || "").replace(/^\s*((re|fw|fwd)\s*:\s*)+/i, "").trim().toLowerCase();
  return !sub || x.own || bare(sub) === bare(prev?.subject) || bare(sub) === bare(x.words) ? "" : sub; };
/* WHAT CAME IN READS IN PLACE (the owner, 2026-11-11: "you should be able to hit expand and read the whole email"): a few lines, and - only
   where they are cut - one toggle that opens the whole message where it stands, whatever channel it came on. The line it quotes is cut and
   opened the same way (the real-data audit, 2026-12-08: a quoted email stood clamped at two lines with no way to the rest): `head` over it */
// ...ITS WORDS CUT OR NOT, READ AS IT IS LAID OUT (his live app, 2026-12-15: a chat of 200 mails held the page while each read its own height in
// turn): ONE watcher for every line (a ResizeObserver tells it once the line is laid out, before it is painted - a row far off screen is not laid
// out and not read), every line it tells of read together, then drawn together - its "Show all" in the same frame
const cuts = new Map();
let cutRo = null;
const watchCut = (e, set) => {
  if (typeof ResizeObserver === "undefined") { set(e.scrollHeight > e.clientHeight + 1); return () => {}; }
  cutRo ||= new ResizeObserver((es) => { const got = es.map(({ target: t }) => [cuts.get(t), t.scrollHeight > t.clientHeight + 1]).filter(([f]) => f);
    flushSync(() => got.forEach(([f, on]) => f(on))); });
  cuts.set(e, set); cutRo.observe(e);
  return () => { cuts.delete(e); cutRo.unobserve(e); };
};
// A LONG CHAT OPENS AS A SHORT ONE DOES (the owner, 2026-12-15: "opening a task must be just a read and a draw"; his live app: Next onto 1,271 rows
// held the page 10-14 s): a row far off screen is not laid out (generalWorkspace.css, content-visibility) and stands at the height it had when it
// was last drawn - kept here by the task and the row, for the page's life - so the chat's height, where it opens and where he left it hold as if
// every row were laid out. Read as the browser lays a row out (a ResizeObserver: no layout of its own), never while it is skipped
const rowHigh = new Map(), rowOf = new WeakMap();
let rowRo = null;
const keepRows = (el, tid) => {
  if (!el || typeof ResizeObserver === "undefined") return;
  // ...every row READ before any is written, and only a height that changed written: a write between two checkVisibility reads made the
  // next read lay the page out again - once per row, 469 ms on one Next onto a long chat (his live app, 2026-12-17)
  rowRo ||= new ResizeObserver((es) => es.map(({ target: r, borderBoxSize: [b] = [] }) => [r, rowOf.get(r), b?.blockSize])
    .filter(([r, k, h]) => k && h > 0 && rowHigh.get(k) !== h && r.checkVisibility?.({ contentVisibilityAuto: true }) !== false)
    .forEach(([r, k, h]) => { rowHigh.set(k, h); r.style.setProperty("--tq-row-kept", `${h}px`); }));
  // ...a row not drawn yet (lateRows.js) stands at the height kept for it and is never read: its room is no height of its own
  for (const r of el.children) { const id = r.getAttribute("data-tq-item"); if (!id) continue;
    const k = `${tid}:${id}`; if (rowOf.get(r) === k) continue;
    rowOf.set(r, k); const h = rowHigh.get(k); if (h) r.style.setProperty("--tq-row-kept", `${h}px`); if (!r.hasAttribute("data-tq-late")) rowRo.observe(r); }
};
const BLANKS = /\n\s*\n/g;
// ...and while it is cut its few lines are words, never the blank ones between its paragraphs ("Hi Alex," and nothing under it)
export const ArrivedWords = ({ words, head = null, className = "tq-aui-arrived-words", ...rest }) => {
  const el = useRef(null), [open, setOpen] = useState(false), [cut, setCut] = useState(false);
  // ...read again whenever its box changes size: read once, a card first drawn before its width settled read "not cut" for good, and
  // its words stood clipped with no way to read them (the owner, 2026-12-07: "where is read more on email input prompt???")
  // ...and cut once, it stays cut with its blank lines out: that fits more, and asked again it would say "not cut" and grow back
  React.useLayoutEffect(() => { const e = el.current; return !e || open ? undefined : watchCut(e, (on) => setCut((was) => on || (was && String(words || "").search(BLANKS) >= 0))); }, [words, head, open]);
  return <><span ref={el} className={`${className}${open ? " tq-aui-arrived-open" : ""}`} dir="auto" {...rest}>{head && <span className="tq-aui-arrived-reply-head">{head}</span>}{head && " "}{cut && !open ? String(words || "").replace(BLANKS, "\n") : words}</span>
    {(cut || open) && <button type="button" className="tq-aui-arrived-more-btn" data-tq-arrived-expand="" aria-expanded={open} onClick={() => setOpen((o) => !o)}>{open ? "Show less" : "Show all"}</button>}</>;
};
// HIS OWN LONG LINE IS CUT THE SAME WAY (the owner, 2027-01-01: "it can be cut off like long prompts"): a page of a swarm's goal filled his screen. By its length, known
// before it is drawn, so a line never lands whole and then folds
export const LONG_LINE = 900;
export const OwnWords = ({ text }) => String(text || "").length > LONG_LINE ? <ArrivedWords words={text} /> : text;
// ...AND A LINE KEPT FROM THE AGENT CARRIES ITS WAY ON (walk 8, 2026-12-03: "Not passed to the agent - sender not verified" with nothing to
// press anywhere): his Trust, on the line itself - the one Trust press (server.task_trust), which hands the agent what was kept
const KeptTrust = ({ tid, label, seen, onChanged }) => {
  const [busy, setBusy] = useState(false), [err, setErr] = useState("");
  const trust = () => { setBusy(true); setErr(""); trustTask(tid, "", seen).then(() => onChanged?.()).catch((e) => { setErr(errText(e)); setBusy(false); onChanged?.(); }); };
  return <><button type="button" className="tq-aui-arrived-trust" data-tq-trust-sender="" {...TRUST_PRESS} disabled={busy} onClick={trust}>{busy ? "Starting…" : label}</button>
    {!!err && <span className="tq-aui-arrived-kept">{err}</span>}</>;
};
// ...`row`: it is a row of the chat, and lands as his own lines do (useLand)
const Arrived = ({ mail, prev = null, tid = null, onChanged = null, row = null }) => mail.map((x, i0, list) => {
  const all = prev ? [prev, ...list] : list, i = i0 + (prev ? 1 : 0);
  const more = sameAs(all[i - 1], x), stamp = x.at ? when(x.at) : "", again = more && stamp === (all[i - 1].at ? when(all[i - 1].at) : "");
  return <div key={x.id ?? i0} className={`tq-aui-arrived${more ? " tq-aui-arrived-more" : ""}${x.own ? " tq-aui-arrived-own" : ""}`} data-tq-chat-arrived={x.own ? "own" : ""} {...(row || {})}>
    {!again && <span className="tq-aui-arrived-head">{more ? stamp : <><HeadMark channel={x.channel} />
      {headOf(x).filter(Boolean).join(" · ")}{!!stamp && <>{"\u2002"}<When>{stamp}</When></>}</>}</span>}
    {/* ...a mail's subject over its words, once a run (the owner, 2026-11-09: "you can't see anything about the email") - the words are the
        sender's NEW ones, the stamp and the quoted chain left out on the server (general.mail_row) */}
    {!!subjectOf(x, all[i - 1]) && <span className="tq-aui-arrived-subject" dir="auto">{x.subject}</span>}
    {/* ...and the line it answers or quotes, over its words (the owner, 2026-11-25: a Teams quote came in as a bare "follow up regarding this
        issue") - who, when and their words, clamped with the rest a press away; the server keeps it on the arrival (ingest.with_parent, general.replied) */}
    {!!x.reply?.text && <ArrivedWords className="tq-aui-arrived-reply" data-tq-arrived-reply="" words={x.reply.text}
      head={[x.reply.who || "Earlier message", x.reply.at ? when(x.reply.at) : ""].filter(Boolean).join(" · ")} />}
    {!!mailWords(x) && <ArrivedWords words={mailWords(x)} />}
    <CameWith x={x} />
    {!!x.earlier?.length && <Earlier mail={x.earlier} />}
    {/* ...a notice kept from the agent says so on itself, in one line (origin.QUIET_LINE, the owner 2026-11-25) */}
    {!!x.kept && <span className="tq-aui-arrived-kept" data-tq-arrived-kept="">{x.kept}</span>}
    {!!x.kept && !!x.trust && !!tid && <KeptTrust tid={tid} label={x.trust} seen={x.seen} onChanged={onChanged} />}
  </div>;
});
// ...what came in as a row of the chat, drawn again only when it changed (Conversation)
const ArrivalRow = /* @__PURE__ */ React.memo(({ x, prev, tid, onChanged }) => { const row = useLand(x.id, x.words || x.head);
  return <div className="tq-aui-message tq-aui-brief" data-tq-item={x.id}><Arrived mail={[x]} prev={prev} tid={tid} onChanged={onChanged} row={row} /></div>; });
// GITHUB'S CHECKS ARE THE AGENT'S BUSINESS, NOT A MESSAGE TO HIM (the owner, 2026-12-29, of its bubble on his side: "yes it's on agent side"): each result one
// quiet line on the agent's side, what failed under it. Known by the sentence Taskuary writes (ci._checks_said)
const CHECKS = /^GitHub's checks (?:ended .+?|are in) on (.+?)(?:, where this commit already is)? \(commit \w+\): (none of the|failed)/;
export const checksOf = (x) => { if (x.kind !== "arrival" || !/^GitHub's checks /.test(x.words || "")) return null; const out = [];
  for (const l of x.words.split("\n")) { const m = l.match(CHECKS);
    if (m) out.push({ line: `GitHub's checks ${m[2] === "failed" ? "failed" : "passed"} on ${m[1]}`, more: [] }); else if (!out.length) return null; else if (l.trim()) out.at(-1).more.push(l); }
  return out; };
const ChecksRow = ({ x, rows }) => <div className="tq-aui-message tq-aui-press" data-tq-item={x.id} data-tq-checks="">{rows.map((r, i) =>
  <div key={i} className="tq-aui-press-line">{pressLine(r.line, x.at ? when(x.at) : "")}{!!r.more.length && <div className="tq-aui-checks-more"><ArrivedWords words={r.more.join("\n")} /></div>}</div>)}</div>;
// HOW A LINE ON THE RIGHT LANDS, whoever it is from (landLine.js): the attributes its bubble wears for the moment it takes, once
// ...`typed`: his own, floating up out of the box he typed it in (landLine.floatUp) - from the frame that first paints it, the chat at its end by then
const useLand = (id, words, typed = false) => { const [land, setLand] = useState(() => landingOf(id, words)), at = useRef(null);
  useEffect(() => { if (land) landed(id); }, []);
  React.useLayoutEffect(() => { if (!land || !typed) return undefined; let down = null; const f = requestAnimationFrame(() => { down = floatUp(at.current, () => setLand(""), ((g) => (g?.landing() ? g.box : null))(gliderOf(at.current?.closest(".tq-aui-viewport")))); }); return () => { cancelAnimationFrame(f); down?.(); }; }, []);
  return land ? { ref: at, "data-tq-land": typed ? `${land} typed` : land, onAnimationEnd: (e) => e.target === e.currentTarget && e.animationName === "tqLand" && setLand("") } : {}; };
// ...AND A THREAD'S OLDER MESSAGES RIDE ON IT AS A MAIL'S CHAIN DOES (the owner, 2026-12-02: a thread that joins arrives like every other input,
// chatlog._chain): one toggle under its words opens them where it stands, each drawn as every arrival is
const Earlier = ({ mail }) => {
  const [open, setOpen] = useState(false);
  return <><button type="button" className="tq-aui-arrived-more-btn" data-tq-arrived-earlier={mail.length} aria-expanded={open} onClick={() => setOpen((o) => !o)}>
    {open ? "Hide earlier messages" : `${mail.length} earlier message${mail.length === 1 ? "" : "s"}`}</button>
    {open && <div className="tq-aui-arrived-earlier"><Arrived mail={mail} /></div>}</>;
};
// A TURN WITH NOTHING DRAWN YET, ENDING THE CHAT: the row above it ends flush on the working row (generalWorkspace.css), told so by an attribute
// set here - a sibling :has() rule restyled every row of a long chat at each key typed into a card (the owner, 2026-12-15)
const Unborn = ({ children, ...p }) => {
  const at = useRef(null);
  React.useLayoutEffect(() => {
    const prev = at.current?.previousElementSibling;
    if (!prev || at.current.nextElementSibling) return undefined;
    prev.setAttribute("data-tq-before-unborn", ""); return () => prev.removeAttribute("data-tq-before-unborn");
  });
  return <div ref={at} {...p} data-tq-turn-unborn="" style={{ display: "contents" }}>{children}</div>;
};
// a press's event line: its words without the closing stop, then the time - "You changed its workstream · 3:12 PM"
// ...one object a row, so a draw of the page round it draws it once (ArrivalRow's memo)
const WOKE = new WeakMap();
const wokeBy = (x) => WOKE.get(x) || WOKE.set(x, { id: x.id, at: x.at, who: "You", head: pressLine(x.text, ""), channel: "press", own: false, files: 0, words: "" }).get(x);
export const pressLine = (words, stamp) => [String(words || "").trim().replace(/\.$/, ""), stamp].filter(Boolean).join(" · ");
// WHAT `show` HANDED HIM, DRAWN AT THE STEP THAT SHOWED IT (the owner's live app, 2026-12-02: a page shown, then a question card drawn above it,
// then a video between them - each placed by its turn at the turn's foot, under whatever came after): a file of the task's folder as the file
// of the folder (its turn's version, TurnFiles), a copy or a published page as the page it is - all one call's files one artifact. Never a
// file a card it draws carries: that is drawn on the card only (`skip`)
const StepCtx = React.createContext({ skip: new Set(), turn: null });
const StepFiles = ({ p }) => {
  const { skip, turn } = React.useContext(StepCtx), at = useTurnOutputs(turn), files = (p.files || []).filter((f) => !skip.has(f.name));
  const own = files.filter((f) => f.kind === "output").map((f) => at?.listed?.find((r) => r.path === f.path && !r.light) || f), pages = files.filter((f) => f.kind !== "output" && f.kind !== "folder");
  const folders = files.filter((f) => f.kind === "folder");
  return <>{!!own.length && <TurnFiles files={own} />}{!!pages.length && <PublishedPages pages={pages} open />}{folders.map((f) => <FolderFiles key={f.id} folder={f} />)}</>;
};
// ...0 and 1 by turns, a step each time `text` grows (Turn: its working row waits for its words to rest)
const useBeat = (text) => { const at = useRef({ text, n: 0 }); if (at.current.text !== text) at.current = { text, n: 1 - at.current.n }; return at.current.n; };
const WorkCtx = React.createContext(null);
// ...and that a task's page stands round the chat at all, said apart: what a row asks of it is only that, and the page's own pieces (WorkCtx: its
// reviews, its trailing block) are made anew at each of its draws - read off them, every row was drawn again with the page
const InTask = React.createContext(false);
// a turn still running is ONE LINE, "Working on this…", its steps folded under it (the closeout-in-chat spec, 2026-11-04)
// ...and a fold the owner opened stays open: the server's live message is `live-<sid>-<trace revision>` - a new id at every step - and the pane
// itself mounts again when the owner comes back to the task. Kept by the turn, never by the message's id or the DOM
const OPEN_FOLDS = new Set();
const foldKey = (id) => String(id || "").replace(/^(live-.+)-\d+$/, "$1");
// HOW MUCH OF THE WORK IS DRAWN (chatDetail.js): "summary", "steps" or "everything" - the task's own, else its kind's default from Settings
const LevelCtx = React.createContext("steps");
// AN EDIT IS A ROW THAT OPENS ON ITS DIFF: "Edited budget.py (+12 −3)", the code with its line numbers under it
// ...AND A FILE IT WROTE STANDS OPEN ON WHAT IT WROTE, as a terminal shows it (the owner, 2026-11-15): where the agent saved something and
// never showed it, opening the turn's steps is enough to read it - nothing it wrote is a row to hunt through. In a chat; a coding turn's
// rows stay shut, there the list of edits is the thing read
// ...a finished turn's long diff (`cut`) is fetched as it opens (AgentStepRows.turnMore) - its row and counts the same before and after it comes
const EditRow = ({ p }) => { const chat = React.useContext(ChatCtx), [got, setGot] = useState(null), box = useRef(null);
  const hunks = got || p.hunks, opens = chat && p.wrote && (p.cut || p.hunks.length);
  const fetch = useCallback(() => { if (p.cut && p.more && !got) turnMore(p.more).then((o) => setGot(editHunks(o.edits?.[p.id]))).catch(() => {}); }, [p.cut, p.more, p.id, got]);
  useEffect(() => (box.current?.open ? whenSeen(box.current, fetch) : undefined), [fetch]);
  return (
  <details ref={box} className="tq-aui-step tq-aui-step-edit tq-cc-edit" data-tq-edit={baseName(p.file)} onToggle={(e) => e.currentTarget.open && whenSeen(e.currentTarget, fetch)}
    {...(opens ? { open: true, "data-tq-wrote": "" } : {})}>
    <summary><WriteIcon aria-hidden className="tq-aui-step-icon" /><span>{p.summary}</span></summary>
    <div className="tq-cc-diff">{hunks.length ? hunks.map((h, i) => <Hunk key={i} h={h} path={p.file} />)
      : p.cut && !got ? <div className="tq-dv-empty">Opening its diff…</div> : <div className="tq-dv-empty">Its log keeps no diff for this one.</div>}</div>
  </details>); };
// ...a fold the owner opened stays open across the live turn's new ids (OPEN_FOLDS)
// ...and what reads it beside the fold (the working line, ConvTurn) hears it open and shut as the fold does
const FOLD_HEARD = new Set();
const useFoldOpen = (k) => {
  const [open, setOpen] = useState(() => OPEN_FOLDS.has(k));
  useEffect(() => { const heard = () => setOpen(OPEN_FOLDS.has(k)); heard(); FOLD_HEARD.add(heard); return () => { FOLD_HEARD.delete(heard); }; }, [k]);
  return open;
};
const Fold = ({ k, label, quiet = false, children }) => {
  const open = useFoldOpen(k);
  // ...FROM HIS CLICK, in the render it causes (the judges' recording, 2026-11-18): heard from the native toggle, which fires a task later,
  // the working line on ACP followed the opened fold 75-90 ms late - "Editing budget.py" as a row and on the line under it. The click sets it;
  // the toggle only agrees (a fold opened another way)
  const set = (o) => { if (o === OPEN_FOLDS.has(k)) return; if (o) OPEN_FOLDS.add(k); else OPEN_FOLDS.delete(k); FOLD_HEARD.forEach((f) => f()); };
  return <details className="tq-aui-working-fold" data-tq-steps-fold={quiet ? "summary" : ""} open={open} onToggle={(e) => set(e.currentTarget.open)}>
    {/* ...its count a real button, named and pressable by keyboard (the UX walk, 2026-11-18: a click on "6 steps" found no button) */}
    <summary onClick={(e) => { e.preventDefault(); set(!OPEN_FOLDS.has(k)); }}><button type="button" className="tq-aui-fold-btn" aria-expanded={open}>
      <span className="tq-activity-count">{label.count ?? label}</span>
      {label.action && <span className="tq-activity-action" title={label.action}>{label.action}</span>}
    </button></summary>{children}</details>;
};
// ONE RULE FOR EVERY FOLD OF A TURN'S WORK: it is drawn round steps of work. One with none in it - only Taskuary's own notes, as a turn the app
// started holds before its first step - read "Along the way ▸" over nothing he could see (the overnight walk, 2026-11-11): its notes stand open
const WorkFold = ({ k, quiet = false, parts, draw, below = false }) => { const n = folding(parts);
  return n ? <Fold k={k} quiet={quiet} label={activityHeading(parts, below)}>{parts.map((p, i) => draw(p, i, "everything"))}</Fold>
    : <>{parts.filter((p) => p.type !== "said").map((p, i) => draw(p, i, "everything"))}</>; };
// ...a card the agent raised, where it raised it: the nodes Conversation drew for it (CardsCtx, by its turn's id and the card's)
// ...READ HERE, NEVER HANDED DOWN THROUGH ITS TURN (his live app, 2026-12-17: Next onto a long chat held the page 2-3 s - a card is drawn anew
// at each draw of its page, so handed to its turn every turn of the chat, its words and its steps, was drawn again with it, six times an open)
export const CardsCtx = React.createContext(null);
const CardPart = ({ p, turn }) => { const got = React.useContext(CardsCtx)?.get(turn)?.get(p.card.id); return got?.length ? <div data-tq-turn-cards="">{got}</div> : null; };
// `stood`: the words this page has drawn, those it first drew the turn with among them - they stand whole, and only what comes after flows in (Words.jsx)
const TurnWorkView = ({ data, now, k, stood = null, below = false }) => {
  const at = React.useContext(InTask);
  const outs = React.useContext(OutputsCtx), key = foldKey(k), level = levelOf(data?.level, React.useContext(LevelCtx)), chat = React.useContext(ChatCtx);
  const parts = calmParts(data?.parts || (data?.steps ? [{ type: "work", id: "p0", steps: data.steps }] : []), now, chat);
  // ...where nothing sums a turn up (the dock), its trail as ever: one line a step, its edits among them
  if (!at) return <>{runsOf(parts).map((r) => (r.parts[0].type === "card" ? <CardPart key={r.id} p={r.parts[0]} turn={k} />
    : <AgentSteps key={r.id} data={{ steps: r.parts.flatMap((p) => (p.type === "work" ? p.steps : p.type === "said" ? [{ id: p.id, kind: "said", summary: p.text }]
      : p.type === "edit" ? [{ id: p.id, kind: "edit", summary: p.summary, status: "done" }] : [])) }} />))}</>;
  const draw = (p, i, lvl) => p.type === "said" ? <Words key={p.id} id={p.id} text={p.text} live={!!now && p === parts.at(-1)} stood={stood} /> : p.type === "edit" ? <EditRow key={p.id} p={p} />
    : p.type === "card" ? <CardPart key={p.id} p={p} turn={k} />
    : p.type === "plan" ? <PlanRow key={p.id} p={p} />
    // ...a view shown again under its name is drawn once, at its newest place; an older copy is never kept above it (chatStream.viewHomes)
    : p.type === "view" ? (viewAt(outs?.views, k, p) ? <ViewSpec key={p.id} spec={p.spec} was={outs?.views?.get(p.spec.id)?.was} taskId={outs?.tid} /> : null)
    : p.type === "exchange" ? <ReviewExchange key={p.id} exchange={p.exchange} />
    : p.type === "files" ? <StepFiles key={p.id} p={p} />
    : lvl === "everything" ? <AgentSteps key={p.id} data={{ steps: p.steps }} />
    : <WorkFold key={p.id} k={`${key}:${p.id}`} parts={[p]} draw={draw} below={below} />;
  // ONE LAYOUT, AT WORK AND FILED (the owner, 2026-11-23: "the live layout IS the finished layout" - words stay where they were said): the level
  // decides from the turn's first row and never again. SUMMARY: what it said and showed where it said it, each run of work between them behind
  // its own quiet "n steps" line that climbs as it works (the owner, 2026-11-17) and opens on every step at a press - keyed by its first part,
  // so the turn's end moves nothing. STEPS and EVERYTHING: every row as it comes
  if (level === "summary") return <>{runsOf(parts).map((r) => (r.fold ? <WorkFold key={r.id} k={`${key}:${r.id}`} quiet parts={r.parts} draw={draw} below={below} />
    : r.parts.map((p, i) => draw(p, i, "everything"))))}</>;
  return <>{parts.map((p, i) => draw(p, i, level))}</>;
};
// the level a turn is drawn at: its own once the server has applied it (chatlog.detailed), else the chat's - a turn at work reads the chat's
const levelOf = (own, given) => (own && own !== "live" ? own : given);




// WHAT THE AGENT ASKED (the UI audit's W6): the question in its own words, and a press for each answer it offered - its question tool's,
// an on-screen chooser's, or the choices it gave ask_owner (walk 13: written as prose, nothing to press) - plus Taskuary's own Signed in and Done. ONE BOX TYPES AN ANSWER (the owner, 2026-11-03: "i hate this
// double ui. we don't need question box if we have way to answer on the bottom"): the card's own field and Answer button went - what is
// typed in the composer while a question is open is its answer (AssistantThread's answerTyped). `onAnswer(text)` delivers either - a
// reply in this conversation, or the worker's own answer road - and throws with the reason when it could not.
// A STEP ON THE PAGE - a sign-in, his turn - IS NO LINE HERE (pagestep: the card gallery, 2026-11-25: the sign-in said its words twice, a line with
// "fill it in securely" over its card): its card says it once, with I'm done and the way to the fill page (ReviewDecision FillLink)
export function AgentAsks({ asking, name, onAnswer }) {
  const [going, setGoing] = useState(false), [err, setErr] = useState("");
  const choices = asking.choices || [];
  useEffect(() => { setErr(""); setGoing(false); }, [asking?.request_id]);
  const send = async (w) => {
    if (going) return;
    setGoing(true); setErr("");
    try { await onAnswer?.(w); } catch (e) { setErr(errText(e)); } finally { setGoing(false); }
  };
  // A QUESTION IS SAID IN PLAIN WORDS (the closeout-in-chat spec, 2026-11-04): the agent's own sentence, a line of the conversation - not
  // a card headed "Taskuary asked you something". NOTHING THE AGENT ASKS IS A BOX (the owner, 2026-11-11: "Stop making popups for approvals.
  // just ask" - "only actions should have boxes"): a request for leave or a stuck turn used to keep a boxed lead ("Agent needs your
  // approval") over its words; it is a line of the chat as a question is, its buttons under it where it has any
  const plain = String(asking.text || "").trim() || says(subState({ request: asking }), name);
  // ...AND SAID ONCE: a question its turn's own answer ends in (the list's `said`, conversation.items) stands there, above its card - it was
  // drawn a second time under the card. Only its buttons, where it has any, are drawn here
  if (asking.said && !choices.length && !err) return null;
  return (
    <div className="tq-aui-asked" data-tq-asking={asking.request_id}>
      {!asking.said && <p className="tq-aui-asked-q">{plain}</p>}
      {!!choices.length && <div className="tq-aui-asking-choices">
        {choices.map((c) => <Button key={c} size="small" variant="outlined" disabled={going} onClick={() => send(c)}>{c}</Button>)}
      </div>}
      {err && <span className="tq-aui-asking-err" role="alert">{err}</span>}
    </div>
  );
}

// the arrow of a box whose turn is running: live over words (or a file), and its press holds the line (holdText) - what Enter does there
// ── THE CONVERSATION: ONE LIST, DRAWN AS IT STANDS (the owner, 2026-11-11: "this needs a rebuild with one pass robust code, with shared code for
// general and coding agents") ─────────────────────────────────────────────────────────────────────────────────────────────────────────────
// The server owns the list (conversation.py): what came in, his lines, his presses, the agent's turns - each where the agent heard it - and
// what still waits for the agent, apart. This draws it: one row per item, keyed by the item's own name, whatever agent works the task and
// whatever road it runs on. Nothing here decides an order, a place for a card, or whether a line was heard.
// ...the list last read of each task: a chat drawn again (the pane remounts when its session starts) draws what it held at once, never a blank beat
// ...and one never read here draws the list that was asked for ahead with its task (taskDetail.prefetchTask: the row Next brings, a rail row
// under the pointer) on its first frame - the read on mount still follows, so what is held is only ever the first paint
// ONE COPY, IN THE SERVER'S ORDER (chatStore): every answer of a task's chat - this view's read, the open's, one read ahead, a start's - lands
// in the one store, which a lower `n` never replaces; this view draws that copy and holds none of its own
const READS = new Map();      // ...the read of each task's list on its way (singleFlight.latest)
// ...WHAT A CHAT MAY PAINT BEFORE ITS OWN READ LANDS (the owner, 2026-11-13: a long task opened on messages from his last visit - "if you need
// time to load full convo then just spin, don't open with weird data"): the copy held, while the socket has said nothing of its task since it
// was asked (taskDetail.unmoved) or it was asked a moment ago; else the chat spins until its read lands
export const HELD_FOR = 15000;
const paints = (tid) => { const l = chatOf(tid), at = askedAt(tid); return l && (unmoved(tid, at) || Date.now() - at < HELD_FOR) ? l : null; };
// ONE READER OF ONE ROUTE (the owner, 2026-12-09: "we made this one chat, append only, how can it not be? Do this and lock this forever please"):
// the chat's transcript and everything it stands on - the agent's state, its pick, what it holds (`chat`) - are one answer (server _chat_read),
// read here alone, woken by one listener, named by one `rev`. `busy`: a start the page knows of before the list says it works
export function useConversation(tid, on, busy = false) {
  const [list, setList] = useState(() => paints(tid)), [failed, setFailed] = useState(false);          // ...`failed`: the last read of it did not come
  useEffect(() => { setList(paints(tid)); return hear(tid, setList); }, [tid]);
  // ...ONE READ OF THE TASK'S LIST AT A TIME, whichever view or listener asks (singleFlight.latest): one asked while a read is on its way is the one read after it, never lost
  // ...AND A CHANGED POLL SAYS ONLY WHAT MOVED from the list it named (funnel_presentation.since): landed on the copy held, by row id; one said
  // against a list no longer held is read again whole (chatStore.land)
  const load = useCallback(() => { const at = Date.now(), ask = (r) => api.get(`/api/tasks/${tid}/conversation`, { params: { rev: r, level: ownDetail(tid) || "" } });
    return (on ? latest(READS, tid, () => ask(chatOf(tid)?.rev || "").then((res) => { const got = land(tid, res.data, at); return got === "again" ? ask("").then((r) => land(tid, r.data, at)) : got; })
      .then((got) => {
        // ...a chat no read has painted yet draws the copy the moment a read says it is the newest word
        const d = chatOf(tid); if (d) setList((cur) => cur || d);
        if (got !== "put" || !d) return false;
        noteRead(d.items, at); noteRead(d.chat, at);      // ...its cards' word, over what a read asked before it said (cardView.noteRead)
        noteState(tid, d.State); return true;     // ...the rail and the header read with it
      })).then((r) => { setFailed(false); return r; }, () => { setFailed(true); return null; }) : Promise.resolve(false)); }, [tid, on]);      // ...null: it could not be read
  // ...AND OPENING IT IS ONE READ (the owner, 2026-12-03: "opening a task is just loading a transcript"): the list the open read brought
  // (taskDetail.openRead - put in the one copy as it landed) is drawn and not asked again; one still on its way is waited for, never asked beside
  useEffect(() => {
    let live = true;
    // ...only one it can draw: a task read again kept the older chat beside it, which was neither drawn nor asked for - a spinner with nothing on its way
    const inHand = () => openRead(tid, "conv") && paints(tid);
    if (inHand()) return undefined;
    const ahead = on && aheadChat(tid);
    // ...what it brought is drawn as it lands, the newest word or not; only one that is not is read again
    if (ahead) ahead.then(() => { if (!live) return; setList(paints(tid)); if (!inHand()) load(); });
    else load();
    return () => { live = false; };
  }, [load]);   // eslint-disable-line react-hooks/exhaustive-deps
  // ...A LONG CHAT'S OPEN BRINGS ITS NEWEST PART (`unread` turns stand without their steps: chatlog._part): the rest is this one read, asked once what
  // he opened is drawn - and again a moment later for as long as some of it has not come
  const part = list?.unread ? list.rev : "";
  useEffect(() => {
    if (!on || !part) return undefined;
    let live = true, t = 0;
    const go = () => load().then(() => { if (live && chatOf(tid)?.unread) t = setTimeout(go, 1000); });
    const off = whenIdle(go);
    return () => { live = false; off(); clearTimeout(t); };
  }, [on, part, load, tid]);
  const going = !!list?.working || !!list?.chat?.starting || busy;
  // ...a turn at work is read as it moves: each step it records is pushed (run-tail - general.GeneralSession._moved, a pty's output, an ACP
  // step) - a push with no row of its own read at most every 600 ms; a write to the task - a press, a card settled or raised, mail - is pushed too (task-changed). ONE
  // LISTENER hears both and wakes the one read. A slow look backs it up while at work - every tick while the socket is down, under it every 3 s
  // ...AND THE STEPS IT PUSHED AS IT WROTE THEM GO INTO THE SAME LIST AT ONCE (the owner, 2026-11-23: words stream into their row): each run-tail's
  // steps (chatlog.pushed) are appended to their turn by id, once per animation frame - the next read finds the same rows, and grows the list
  const queued = useRef([]), frame = useRef(0);
  useEffect(() => () => { if (frame.current) cancelAnimationFrame(frame.current); }, []);
  const patch = useCallback((steps) => {
    queued.current.push(...steps);
    if (frame.current) return;
    frame.current = requestAnimationFrame(() => {
      const q = queued.current; queued.current = []; frame.current = 0;
      stream(tid, q);
    });
  }, [tid]);
  useEffect(() => {
    if (!on) return undefined;
    // ...AND AT REST NOTHING IS READ BY THE CLOCK (the owner, 2026-12-09: "if code is running for no reason it should be fixed" - 1359 reads of
    // /conversation in his log): every write a chat shows is pushed now, a comment too (store.add_comment), and a socket that was down says
    // hello as it comes back (live.js), which the listener below reads
    const [wake, stop] = going ? looking(load, 600, 600, 3000, liveUp) : coalesced(load, 600);
    // ...A STEP PUSHED IS ITS ROW AS THE READ SERVES IT (chatlog.pushed), SO IT IS NEVER READ AGAIN (his live app, 2026-12-15: each streamed step
    // woke a read of the whole chat and its agent's state, 0.2-0.4 s of the server each on a long task - every other press queued behind them):
    // only a step on a turn this copy does not hold yet wakes the read; the look every 3 s still backs it up
    const off = onTask(tid, ["run-tail", "task-changed"], (ev) => {
      const held = ev?.type === "run-tail" && ev.steps?.length && ev.steps.every((p) => chatOf(tid)?.items?.some((x) => x.id === p.turn));
      if (ev?.steps?.length) patch(ev.steps);
      if (!held) wake();
    });
    // ...AND HIS PRESS IS A WAKE TOO (locked rules 8 and 10: the card kept behind the one he settled is drawn then): its answer settles its own
    // row and reads nothing else (ReviewDecision `reads`), so with its push lost the next card stood undrawn - one poll by the list's name
    const offPress = hear(tid, (_, pressed) => pressed && wake());
    return () => { off(); offPress(); stop(); };
  }, [on, going, load, tid, patch]);
  // ...HOW MUCH OF THE WORK IT SHOWS IS THE SERVER'S TO APPLY (chatlog.detailed, the one place): the chat's own choice changed is read again
  useEffect(() => { const f = (e) => { if (String(e.detail?.tid) === String(tid)) load(); }; window.addEventListener("tq-chat-detail", f);
    return () => window.removeEventListener("tq-chat-detail", f); }, [tid, load]);
  return { list, load, failed };
}
// A TURN'S HEAD SAYS ONE TIME, SET ONCE (design round 5, I3): when it began in the chat (the list's `at`, conversation.dated) - at work and done
// alike. It read its start while it worked and its END once done, and a turn begun at 4:57 was re-dated 5:12 under the owner's eyes
// ...a turn's time as the log keeps it: a stamp, or the epoch seconds a row put with no stamp of its own carries (walk 5: a follow-up turn
// showed no time - its `at` was 1795135... and read as no date), else when it began
const stampOf = (v) => { const d = typeof v === "number" ? new Date(v * 1000) : v ? new Date(String(v).replace(" ", "T")) : null; return d && !Number.isNaN(+d) ? d : null; };
export const turnAt = (t) => stampOf(t?.at) || stampOf(t?.started);
// ...and how long it ran: all of it, every row drawn under this head (chatStream.turnHeads)
const TurnTime = ({ t, secs }) => {
  const at = turnAt(t);
  if (!at) return null;
  const ran = secs > 0 ? turnStamp({ start: at, end: +at + secs * 1000 }) : "";
  return <span data-tq-ran="">{when(at)}{ran ? ` · ${ran}` : ""}</span>;
};
const NONE = new Set();
// ...THE WORKING DOTS HANG UNDER THE TRANSCRIPT, never in a turn (Transient.jsx): the newest turn at work draws them there
export { DotsSlot, WorkCtx, LevelCtx, ChatCtx };
// `later`: a turn after the chat's first - its agent starting again is the work going on, never "waiting for the agent" (workingLine)
// ...A ROW IS DRAWN AGAIN ONLY WHEN IT CHANGED (memo, on every row of the chat): what it is handed is the list's own row and facts of it
// ...`slot`: where its dots go, handed to it - read by each turn, the host standing a beat after the rows drew every turn of the chat again
const Turn = /* @__PURE__ */ React.memo(({ t, more, ran = 0, going, held = t.state === "waiting", name, pill = null, ask = null, asked = null, onAnswer = null, later = false, newest = false, skip = NONE, slot = null }) => {
  const live = t.state === "working" || t.state === "starting";
  // ...its cards among its steps, where it raised them (chatStream.withCards): every one the server served, no second opinion
  const marks = t.cards || [], mk = marks.map((c) => `${c.id}>${c.after}:${c.status}`).join("|");
  const base = useMemo(() => turnParts(eventsOf(withCards(turnSteps(t), marks), live), { live, broke: ["stopped", "failed"].includes(t.state) }), [t.steps, t.fail, t.state, live, mk]);
  const key = t.answer || t.id, at = React.useContext(OutputsCtx), step = useMemo(() => ({ skip, turn: key }), [skip, key]);
  const copy = saidOf(t);
  // ...HIS SKILLS AS IT USED THEM (skillLinks.skillTurn): each one read links to it, and one its words name that it never opened says so
  const skills = React.useContext(SkillNames), parts = useMemo(() => skillTurn(base, copy, skills, live), [base, copy, skills, live]);
  const drawn = useMemo(() => foldShown(parts, "", live).parts, [parts, live]);
  const [stood] = useState(() => new Set(drawn.map((p) => p.id)));
  // ...a turn whose only part is a view shown again since stands at that newer place: nothing of its own here, so no head over nothing
  const quiet = !live && !hasParts(parts.filter((p) => p.type !== "view" || viewAt(at?.views, t.id, p))) && !t.fail && !marks.length && !ask && !asked?.length;
  const again = React.useContext(AgainCtx);
  // ...WHILE THE CLI COMPACTS ITS CONTEXT the turn at work says so (the owner, 2026-11-10: "show compacting like claude code does"): its newest
  // step is the compaction, not yet over
  const compacting = live && ((x) => x?.k === "compact" && !!x.status && !["completed", "failed", "cancelled"].includes(x.status))((t.steps || []).at(-1));
  // ...`opening`: its agent's process really is starting (conversation.items) - said on any turn then, and only then
  // ...naming what no row in sight says: its rows stand open at a level that lists them, inside the newest fold he opened, and on the dock's
  // trail (no WorkCtx) always. What it is writing is its own row, streamed into it - never said again on this line
  const lastFold = runsOf(drawn).findLast((r) => r.fold), level = levelOf(t.level, React.useContext(LevelCtx));
  const folded = useFoldOpen(lastFold ? `${foldKey(t.id)}:${lastFold.id}` : ""), work = React.useContext(InTask), open = folded || !work || level === "everything";
  // ...the clock its working line says a call's wait by (chatStream.waited): ticking only while a call of this turn is at work
  const now = useWaitClock(live && parts.some((p) => p.type === "work" && p.steps?.some((st) => st.status === "running" && st.at)));
  // ...read on every render, live or not: read only while live, a turn that ended dropped two hooks and React warned of their order
  const waitOn = React.useContext(WaitOnCtx), slow = React.useContext(SlowCtx);
  const last = drawn.at(-1), pressed = last?.type === "card" && !stillOwed(last.card) ? (viewOf({ ...last.card, ReviewId: last.card.review }).execution === "running" ? "Running the command" : "") : null;
  const doing = live ? workingLine(parts, activityLabel, { starting: startPending(t), later: later && !t.opening, ask: waitOn, pressed, slow, thinking: t.thinking || "", open, now }) : "";
  const said = live && !doing && last?.type === "said" ? last.text : "", beat = useBeat(said);
  if (quiet) return null;
  // ...NEVER UNDER A CARD THAT WAITS FOR HIM, and from his press on till the agent writes (the owner, 2026-12-22, on a slow AI: "it looks like
  // nothing happens after approval" - "Once you hit button show the same thinking"): hidden under any card, it stayed away until the next words
  // ...what it is waiting on, where that stands in rows of its own: under three commands at work "Preparing a reply" was not so
  const atWork = live ? parts.reduce((n, p) => n + (p.type === "work" ? p.steps.filter((st) => st.status === "running").length : 0), 0) : 0;
  // ...and in a fold, what those are, on the one line under it
  const atOnce = live && !open && !waitOn && pressed == null ? nowDoing(parts) : [];
  const waitsUnder = last?.type === "card" && stillOwed(last.card);
  const dots = live && newest && !!slot && !waitsUnder && <Transient slot={slot}><div className="tq-aui-thinking" role="status" aria-label="The agent is at work" data-tq-after-words={said ? beat : undefined}
    data-tq-working="" {...(t.state === "starting" ? { "data-tq-starting-line": "" } : {})}>{compacting
    ? <span className="tq-shimmer" data-tq-compacting="">Compacting…</span>
    : atOnce.length ? <NowLine items={atOnce} slow={slow} />
    : doing ? <span className="tq-aui-working-line tq-shimmer" data-tq-working-line="" title={doing}>{doing}</span> : <PendingReply going={atWork} stepped={open && level === "everything" && ["work", "edit"].includes(last?.type)} />}</div></Transient>;
  // ...A TURN AT WORK WITH NOTHING TO SHOW YET IS ITS DOTS ALONE (the owner's chat, 2026-12-08: "Agent · working 7s", an empty band, then the
  // dots): its head is drawn with its first words, step or card - the chat grows at its foot then, nothing above it moves
  if (dots && unborn({ drawn, marks, ask, asked, t })) return <Unborn data-tq-item={t.id} data-tq-chat-line={key} data-tq-turn={t.state}>{dots}</Unborn>;
  return <div className={`tq-aui-message tq-aui-agent${copy && !live ? " tq-copy-host" : ""}${more ? " tq-aui-agent-more" : ""}`} data-tq-item={t.id} data-tq-chat-line={key} data-tq-turn={t.state}>
    {!!copy && !live && <CopyCorner text={copy} label="Copy this answer" />}
    {!more && <div className="tq-aui-role">{pill ? <span className="tq-aui-pill" data-tq-agent-pill={pill.seat} title={pill.seat ? `Agent ${pill.seat}` : undefined}>{pill.text}</span> : name}{going ?? live ? <RunClock start={turnStart(going || t)} at={turnAt(t)} /> : <><TurnTime t={t} secs={ran} />{held && <StopRun />}</>}</div>}
    <div className="tq-aui-agent-body">
      <StepCtx.Provider value={step}><TurnWorkView data={{ parts: drawn, level: t.level }} now={live} k={t.id} stood={stood} below={!!dots && !open} /></StepCtx.Provider>
      {/* THE NEWEST TURN THAT FAILED carries one button (the API walk, 2026-11-18: a provider's outage left "⚠ ... 429" and nothing
          to press) - each try that failed keeps its own dated line (general.say_failure); only the newest carries the button */}
      {t.state === "failed" && !!t.fail && <div className="tq-aui-note tq-aui-note-error" role="alert" data-tq-turn-failed="">⚠ {t.fail}
        {/* ...but where ITS AI CANNOT ANSWER NOW (the server's `off`: its budget spent, out of reach, resting) a Try again could only fail again:
            the way on is another AI, by the picker at the task's head (`switch`: one is ready), whose pick goes on with the work (the owner, 2026-12-09) */}
        {newest && !!again && (t.off ? t.switch && !!again.switchAi : true) && <div style={{ marginTop: 8, display: "flex", gap: 8 }}>{t.off ? <button type="button" className="tq-chip primary" data-tq-turn-switch-ai="" title={btnHint("switch_ai")} onClick={again.switchAi}>{btn("switch_ai")}</button>
          : <AgainButton again={again} />}</div>}</div>}
      {/* ...AND WHAT IT LEFT BEHIND, once, under its line (general.left_behind: files, branch, what is not committed - what its agent is told too) */}
      {t.state === "failed" && !!t.behind && <div className="tq-aui-note" data-tq-turn-behind="">{t.behind}</div>}
      {/* ...what this turn asked him, where it asked it (the list's `asking.turn`): above its card, never at the chat's foot */}
      {ask}
      {/* ...what it left on him, at its FOOT, under its cards (design round 5, I3): said once they are pressed, it stood up over them - a line
          drawn in the middle of what was already there */}
      {/* ...and the dots say what is happening, or what we wait for, on every level: one quiet line (workingLine), under the transcript's end (DotsSlot) -
          never while its card is the newest thing it drew (an eval's frames, 2026-12-06): the card says what its press is doing */}
      {dots}
      {/* ...AND WHAT IT ASKED HIM IN WORDS, THE QUESTIONS CARD AT ITS FOOT (the owner, 2026-11-27: "shouldn't all questions if possible be a card?"):
          answered on it or in the box, and kept there with his answer (chatlog.asked_in) */}
      {!!asked?.length && <div data-tq-turn-asked=""><AskedCard qs={asked} onAnswer={asked.some((q) => q.open) ? onAnswer : null} /></div>}
    </div></div>;
});
// ...a turn drawn by itself reads where its dots go (DotsSlot); in a chat its list hands that to its newest turn alone (Conversation)
export const ConvTurn = (p) => <Turn {...p} slot={React.useContext(DotsSlot)} />;
const RetryCtx = React.createContext(null);
const AgainCtx = React.createContext(null);
// the press, what it is doing, and why it did not go - on the button he pressed
const AgainButton = ({ again }) => <><button type="button" className="tq-chip primary" data-tq-turn-retry="" disabled={!!again.going} onClick={again.go}>
  {again.going ? "Trying again…" : btn("try_again")}</button>{again.err && <span data-tq-line-failed="" style={{ marginLeft: 8 }}>{again.err}</span>}</>;
// the line a Try again press puts in his voice - the agent reads it as the go-ahead to try what failed once more
const WaitOnCtx = React.createContext("");
// ...and what the task's status says of its model's pace (taskstate `slow`): its working line says it
const SlowCtx = React.createContext("");
// ...AN ASK NOBODY TYPED (madeTask: the prompt a report, a dashboard or an Advisor look ran on) heads as what asked for it, marked automated, its
// whole prompt the line - its first lines, the rest one press away, as any long one (the owner, 2026-11-24)
// `before`: his next line in a row comes under it (the row says so itself: a sibling rule restyled every row of a long chat at each key, 2026-12-15)
const ConvLine = /* @__PURE__ */ React.memo(({ x, more, before = false }) => {
  const stamp = x.at ? when(x.at instanceof Date ? x.at : String(x.at)) : "", retry = React.useContext(RetryCtx);
  const land = useLand(x.id, x.text, !x.auto), bubble = !x.auto || !!x.text, autoHead = !!x.auto && <><HeadMark channel="auto" />{x.auto}</>;
  return <div className={`tq-aui-message tq-aui-user${more ? " tq-aui-user-more" : ""}${before ? " tq-aui-before-more" : ""}`} data-tq-item={x.id} data-tq-chat-line={x.id} data-tq-auto-line={x.auto ? "" : undefined} data-tq-lands={land.ref && !x.auto ? "" : undefined}
    {...(x.auto ? {} : { role: "group", "aria-label": "You" })}>
    {!more && !!(x.auto ? !bubble : stamp) && <div className="tq-aui-user-head">{x.auto ? autoHead : stamp}</div>}
    {bubble && <div className="tq-aui-user-bubble" {...land} dir="auto">{!more && bubble && !!x.auto && <div className="tq-aui-arrived-head">{autoHead}</div>}{(!!x.came || !!x.files?.length) && <div data-tq-line-came="" style={{ marginBottom: 6, display: "flex", flexWrap: "wrap", gap: 4 }}>
      {!!x.came && <AttachChip name={x.came} title={`Sent with ${x.came}`} />}
      {/* ...AND EVERY FILE HE SENT WITH IT (the owner, 2026-11-17: "the prompt box should show attachment of whatever goes into prompt"): a pill each,
          as on the box he typed it in - from the press (his own line, drawn at once) to the heard line (conversation's `files`) */}
      {(x.files || []).map((f) => <AttachChip key={f} name={fileName(f)} title={`Sent with ${fileName(f)}`} data-tq-line-file="" />)}</div>}{x.auto ? <ArrivedWords words={x.text} /> : <OwnWords text={x.text} />}</div>}
    {/* ...a send that failed: ONE plain line under his words, with the way past it - never glued into them */}
    {!!x.err && <div className="tq-aui-note tq-aui-note-error" role="alert" data-tq-line-failed="">{x.err}{retry && !x.over && <> · <button type="button" className="tq-aui-arrived-more-btn"
      data-tq-try-again="" onClick={() => retry(x)}>{btn("try_again")}</button></>}</div>}</div>;
});
/* HIS LINE AND THE TURN IT BEGINS, AT HIS PRESS, where no chat holds them yet - an item's own box (ItemSections ItemAsk), its task still being
   made (the owner's rule, ~10x: after he sends a line the working indicator shows under it at once, no gap through a slow start). The chat's own
   rows, so the task that takes over draws the same two in the same place. `line`: { id, text, files, at, came } */
export const PressedLine = ({ line, name = "Agent" }) => { const [slot, host] = useDotsHost(true);
  useState(() => { if (Date.now() - line.at < 1500) lineSent(line.id); });      // ...his press just now, never the item opened again
  return <><div className="tq-aui-thread" data-tq-pressed-line={line.id}>
    <ConvLine x={line} />
    <DotsSlot.Provider value={slot}><ConvTurn t={{ id: `t:${line.id}:0`, kind: "turn", state: "starting", mine: true, steps: [], text: "", cards: [], started: +line.at / 1000 }} name={name} newest /></DotsSlot.Provider>
  </div>{host}</>; };
/* A CARD THE CHAT MOVED PAST IS THE CARD IT WAS, ITS BUTTONS GREYED (the owner, 2026-11-18: "don't need reason. just keep it with buttons but
   the buttons grayed out once you moved on"): rewritten by a later turn, set aside as he wrote again, or taken back by its agent - drawn in its
   own place from the words it had then (`was`), never moved, never gone, and no line saying why */
// ...the one thing while the list's card is (WAS): made anew at each draw, the card was drawn again at each
const WAS = new WeakMap();
const wasOf = (c, rv) => WAS.get(c) || WAS.set(c, c.what !== "action" ? { ...(rv || { ReviewId: c.review, Kind: c.what }), DraftText: c.was.text }
  : rv || { ReviewId: c.review, Kind: "action", DraftText: JSON.stringify({ what: c.was.text }) }).get(c);
const POSTS = new WeakMap(), postOf = (c) => { const was = POSTS.get(c.post); return was?.view === c.view ? was : POSTS.set(c.post, { ...c.post, view: c.view }).get(c.post); };
const wasCard = (c, rv) => <ReviewDecision key={c.id} past review={wasOf(c, rv)} />;
/* A SKILL THE WORK TAUGHT (skill_learn.py; the owner, 2026-12-03: "Can have [a] skill update [note] on bottom if user wants to see it"): one quiet
   line at the chat's foot, never a card - the change a press away, drawn by the review card's own `change` field (its old words against its new,
   all of it new for a new skill), and Undo: the old words back, or the new skill removed. Its result is said on the line itself.
   ...AND A PART ITS AGENT MOVED TO A TASK OF ITS OWN (proposals.unasked): the same line, its Undo bringing back what moved */
export function SkillLine({ x, tid, onChanged, more }) {
  const [open, setOpen] = useState(false), [busy, setBusy] = useState(false), [why, setWhy] = useState("");
  const undo = () => { setBusy(true); setWhy(""); api.post(`/api/tasks/${tid}/${x.split ? "split" : "skill-learned"}/undo`, { key: x.id })
    .then((r) => { if (!r.data?.ok) setWhy(r.data?.why || "It could not be undone."); onChanged?.(); })
    .catch(() => setWhy("It could not be undone.")).finally(() => setBusy(false)); };
  return <div className={`tq-aui-message tq-aui-press${more ? " tq-aui-press-more" : ""}`} data-tq-item={x.id} data-tq-skill-learned={x.skill} data-tq-split={x.split}>
    <div className="tq-aui-press-line">{pressLine(x.text, x.at ? when(String(x.at)) : "")}
      {!!x.skill && <>{" · "}<button type="button" className="tq-aui-arrived-more-btn" data-tq-skill-see="" aria-expanded={open} onClick={() => setOpen((o) => !o)}>
        {open ? "Hide" : x.was == null ? "See it" : "See the change"}</button></>}
      {!x.undone && <>{" · "}<button type="button" className="tq-aui-arrived-more-btn" data-tq-skill-undo="" disabled={busy} onClick={undo}>Undo</button></>}</div>
    {!!why && <div className="tq-aui-note tq-aui-note-error" role="alert">{why}</div>}
    {open && <ReviewCard id={x.id} kind="skill" state="done" label={x.skill} why={x.why || ""}
      fields={[{ key: "skill", type: "change", label: "SKILL.md", value: String(x.now || ""), was: x.was == null ? "" : String(x.was) }]} />}
  </div>;
}
/* `items`: the server's list, with this page's own lines the server has not answered for yet (`mine`) already merged in by their names.
   `drawCard`: the nodes of one card of the list ([{key, rid, node}]), drawn from its own rows alone (`row`, `rows`, `post`: one transcript, pass 1);
   `next`: the reply that waits, at the card it is.
   `late`: the rows of a long chat not drawn yet (lateRows.js), each its room alone - only where what stands round it draws them as they near the view */
export function Conversation({ items: list, drawCard = null, next = null, landing = null, name, shared = false, tid, onChanged, ask = null, askAt = "", asked = {}, onAnswer = null, late = null, drawRow = null }) {
  const items = useMemo(() => (list || []).flatMap((x) => itemRows(x, !!drawCard)), [list, !drawCard]);        // ...what Taskuary made its two rows: its prompt, then the result
  // EVERY CARD STANDS WHERE THE AGENT RAISED IT (the owner, 2026-12-01: "just cards should show where the agent needs the user"): its call is
  // held at it, so nothing waits out of sight. Separate calls are separate cards, never tabs of one another (the owner, 2026-11-26); a set
  // raised in one call is its own one card (BulkCard.jsx: tabs, or the list)
  // ...every review the list places, in whatever state: a card is drawn where the list has it and nowhere else
  // ...and what a card it draws carries - a post's picture, an email's attachment - is that card's alone, never a file of a turn again (carried)
  // ...ALL OF IT READ ONCE A LIST, never once a draw: what a row is handed stays the same thing while the list does, so the row is not drawn again
  const { stands, owned: files, runs, heads, pills, first, last } = useMemo(() => { const runs = runFold(items), turn = (x) => x.kind === "turn";
    const listed = items.flatMap((x) => (x.kind === "card" ? [x] : x.kind === "turn" ? x.cards || [] : []));
    return { stands: standing(items), runs, heads: turnHeads(items, runs?.at, shared), pills: agentPills(items, shared), first: items.findIndex(turn), last: items.findLastIndex(turn),
      owned: carried(listed.flatMap((c) => [...(c.row ? [c.row] : []), ...(c.rows || []), ...(c.post ? [c.post] : [])])) }; }, [items, shared]);
  // ...the same set while it names the same files: every turn is handed it
  const slot = React.useContext(DotsSlot), kept = useRef(files); if (kept.current !== files && (kept.current.size !== files.size || [...files].some((f) => !kept.current.has(f)))) kept.current = files;
  const owned = kept.current;
  // ...A CARD IS DRAWN FROM ITS OWN ROW IN THE LIST (one transcript, pass 1): its reviews (`row`, and a card of many's others: `rows`) and a post's card (`post`) ride on it, so the
  // chat never waits on a second read of the task to draw, grey or settle it - nor picks among what two reads made of one review
  const one = (c) => {
    if (c.spec) return [<ViewSpec key={c.id} spec={c.spec} />];
    if (c.what === "land") return landing ? [<React.Fragment key="land">{landing}</React.Fragment>] : [];
    // ...a draft no longer to press carries what it said (`was`); one he said no to says so - an earlier version is drawn from its own words
    // ...AND THE CARD HE SAID NO TO IS STILL THE CARD (the owner, 2026-11-26: "cards never just disappear"; 2026-12-04: a settled card keeps
    // every option, greyed, his choice marked): its own card, Don't send marked where Send would be - never a note in its place (walk, 2026-12-07:
    // a 334 px email turned into a 101 px line). Where it has no card of its own, or is an earlier version of one that stands again, it is the
    // card it was, from its words (wasCard)
    const got = c.post ? [] : drawCard?.(c) || [], no = isPastCard(c) && c.status === "rejected";
    if (isPastCard(c) && (stands.has(c.review) || (no && !got.length && !c.post))) return [wasCard(c, c.row)];
    const grey = (isPastCard(c) && !no) || c.status === "passed";
    // ...a card moved past is its own card with `past`: greyed in its place, nothing to press
    if (grey && !got.length && !c.post) return c.was ? [wasCard(c, c.row)] : [];
    // ...and a set carries the step held on one of its tabs to that tab (`steps`: BulkCard), as a card of one carries its own
    const mine = (n) => ({ ...(grey ? { past: true } : {}), ...(n.steps && c.step ? { step: c.step } : {}) });
    return c.post ? [<ActReview key={`post:${c.review}`} row={postOf(c)} tid={tid} onChanged={onChanged} past={grey} step={c.step || null} />]
      : got.map((n) => <React.Fragment key={n.key}>{Object.keys(mine(n)).length ? React.cloneElement(n.node, mine(n)) : n.node}</React.Fragment>);
  };
  // ...AND WHAT ITS WORDS SAY OF HIM THAT NOTHING ON FILE BACKS, QUIETLY, BEFORE HE PRESSES (`unbacked`, card.sources_of; the replays, 2026-12-09)
  const draw = (cs) => (cs || []).flatMap((c) => { const got = one(c);
    return got.length ? [...(c.unbacked?.length ? [<div key={`unbacked:${c.id}`} className="tq-aui-unbacked" data-tq-unbacked="">Nothing on file backs: {c.unbacked.map((u) => `“${u}”`).join(", ")}</div>] : []),
      ...got] : got; });
  // A TURN'S CARDS, each drawn where the log placed it among its steps (CardPart, by its turn's id and its own)
  const cards = new Map(items.filter((x) => x.kind === "turn" && x.cards?.length).map((x) => [x.id, new Map(x.cards.map((c) => [c.id, draw([c])]))]));
  const rows = items.map((x, i) => {
    // ...a room only while the row may still wait, as the list says it NOW (a card raised on it, its turn at work, his question on it: drawn at
    // once), and a card's own row is marked as one from its room on (data-tq-row-cards: chatStream.openRow never opens a chat on it)
    // ...and its line's own name, so a search that lands on it finds its room at once (searchHits.lineOf) and it is drawn there
    if (x.unread || (late?.has(String(x.id)) && i >= (runs?.at || 0) && !standsNow(x) && x.id !== askAt)) return <div key={x.id} className="tq-aui-message" data-tq-item={x.id} data-tq-late=""
      data-tq-unread={x.unread ? "" : undefined} data-tq-chat-line={x.kind === "turn" ? x.answer || x.id : x.kind === "line" ? x.id : undefined}
      data-tq-row-cards={x.kind === "card" ? "" : undefined} aria-busy={x.unread ? true : undefined}>
      {!!x.unread && <span className="tq-aui-note">Loading earlier history…</span>}
    </div>;
    if (x.kind === "own") return <div key={x.id} className="tq-aui-message tq-aui-own" data-tq-item={x.id}>{drawRow?.(x)}</div>;          // ...a thing the chat's own page draws (MetaChat)
    const prev = i === runs?.at ? null : items[i - 1];       // ...a run's first row starts its own chat, never under the last run's
    // ...ONE HEAD A TURN, BY ITS STORED ROWS (turnHeads): a row it went on in draws none of its own, and the head above says it works and since when
    if (x.kind === "turn") return <Turn key={x.id} slot={last <= i ? slot : null} t={x} more={heads[i].head !== i} ran={heads[i].ran} going={heads[i].live} held={!!heads[i].held} name={x.by || name} pill={pills.get(x.id) || null} ask={x.id === askAt ? ask : null} asked={asked?.[x.id] || null}
      onAnswer={asked?.[x.id] ? onAnswer : null} skip={owned} later={first < i} newest={last <= i} />;
    if (x.kind === "line") return <ConvLine key={x.id} x={x} more={prev?.kind === "line" && (prev.auto || "") === (x.auto || "")}
      before={items[i + 1]?.kind === "line" && i + 1 !== runs?.at} />;
    const checks = checksOf(x);
    if (checks) return <ChecksRow key={x.id} x={x} rows={checks} />;
    if (x.kind === "arrival") return <ArrivalRow key={x.id} x={x} prev={prev?.kind === "arrival" && !checksOf(prev) ? prev : null} tid={tid} onChanged={onChanged} />;
    // ...and his press that began a turn (`woke`, chatlog.read) is that turn's input, where every input stands
    if (x.woke) return <ArrivalRow key={x.id} x={wokeBy(x)} prev={null} tid={tid} onChanged={onChanged} />;
    if (x.skill || x.split) return <SkillLine key={x.id} x={x} tid={tid} onChanged={onChanged} more={prev?.kind === "press" || prev?.kind === "note"} />;
    if (x.kind === "card") { const got = draw([x]); return got.length ? <div key={x.id} className="tq-aui-message tq-aui-agent" data-tq-item={x.id} data-tq-row-cards=""><div className="tq-aui-agent-body">{got}</div></div> : null; }
    return <div key={x.id} className={`tq-aui-message tq-aui-press${prev && (prev.kind === "press" || prev.kind === "note") ? " tq-aui-press-more" : ""}`} data-tq-item={x.id} data-tq-chat-press="">
      <div className="tq-aui-press-line">{pressLine(x.text, x.at ? when(String(x.at)) : "")}</div></div>;
  });
  return <><CardsCtx.Provider value={cards}>{runs ? <><div data-tq-earlier-runs={runs.n}><Fold k={`runs:${tid}:${items[runs.at].id}`} label={`Earlier runs (${runs.n})`}>{rows.slice(0, runs.at)}</Fold></div>
    {rows.slice(runs.at)}</> : rows}</CardsCtx.Provider>
    {/* ...EVERY CARD IS A ROW THE LOG PLACED (chatlog.advance - one road): under everything only the page's own block, never a card of the
        line - and never under a card that waits (cardWaits, locked rule 10) */}
    {!!next && !cardWaits(items) && <Box data-tq-next-steps="" className="tq-aui-summary" sx={{ mt: 1, mx: { xs: 1, sm: 2 } }}>{next}</Box>}</>;
}
/* WHAT WAITS FOR THE AGENT, BY THE BOX: accepted, not yet handed over - never in the conversation until it is (the heard rule).
   ...A ROW IS NOT MARKED [data-tq-held] (seen 2026-11-11: with lines waiting, the task's card stood 8 px under the canvas's head): that name
   is the place a link asked the canvas to hold in the middle of its view (appLinks.focusPlace, AssistantView keepTable) - one waiting line
   and the canvas scrolled the whole task to centre it, as far as it would go */
/* WHAT WAITS FOR THE AGENT, OVER THE BOX (the owner, 2026-11-12, as Codex shows a queued message): HIS lines typed while a turn works, one
   slim row each on his side - the newest two, "+N more" over them - with Send now where the turn takes words mid-turn (the list's `now`) and a
   trash that takes it back. What came in waits as a count on its sender's chip (waitingChips), never a row here. Each in one place: here
   until the agent hears it, then in the chat where it heard it. */
const PendingStrip = ({ items, now = false, later = "", onRetry = null, onDrop = null, onNow = null }) => {
  const rows = items.filter((x) => x.kind !== "arrival"), shown = waitingShown(rows, 2), more = rows.length - shown.length;
  const [going, setGoing] = useState(""), [why, setWhy] = useState("");
  // ...one he sent just now (its time still the page's own) rises out of the box into its place here; one that waited as he opened the task stands
  const mine = useRef(new Set()); rows.forEach((x) => { if (x.at instanceof Date) mine.current.add(x.id); });
  return !rows.length ? null : <div className="tq-conv-pending" data-tq-pending="" role="status" aria-label="Waiting for the agent">
  {!!why && <div className="tq-conv-pending-more" data-tq-send-now-why="">{why}</div>}
  {/* ...and where this agent's road takes no words mid-turn, it says so once, over his lines (the list's `later`, conversation.LATER) */}
  {!!later && <div className="tq-conv-pending-more" data-tq-pending-later="">{later}</div>}
  {more > 0 && <div className="tq-conv-pending-more" data-tq-pending-more="" data-tq-pending-ids={rows.filter((x) => !shown.includes(x)).map((x) => x.id).join(" ")}>+{more} more</div>}
  {shown.map((x) => <div key={x.id} className="tq-conv-pending-row" data-tq-pending-item={x.id} data-tq-just-sent={mine.current.has(x.id) ? "" : undefined} dir="auto" title={[x.text || x.words, ...(x.files || []).map(fileName)].filter(Boolean).join(" · ")}>
    {/* ...WITH A PILL FOR EACH FILE HE SENT WITH IT, as his heard line has (the attach stress round, 2026-11-18): waiting here it drew its words
        alone, and a picture sent alone was an empty row with a trash can */}
    {(x.files || []).map((f) => <AttachChip key={f} name={fileName(f)} title={`Sent with ${fileName(f)}`} data-tq-line-file="" />)}
    <span className="tq-conv-pending-words">{x.text || x.words || ""}</span>
    {/* ...spinning from the press until the line has left this strip, or says why it did not (the owner, 2026-12-01: "it should spin until it goes") */}
    {x.kind === "line" && now && onNow && <button type="button" className="tq-conv-pending-act" data-tq-send-now="" disabled={going === x.id} aria-busy={going === x.id}
      onClick={async () => { setGoing(x.id); setWhy(""); try { setWhy(await onNow(x) || ""); } finally { setGoing(""); } }}>
      {going === x.id && <CircularProgress size={11} sx={{ color: "inherit", mr: 0.5 }} />}Send now</button>}
    {x.kind === "line" && onDrop && <button type="button" className="tq-conv-pending-act" aria-label="Take it back" title="Take it back - it never reaches the agent"
      data-tq-drop-line="" onClick={() => onDrop(x)}><DeleteOutlineIcon sx={{ fontSize: 15 }} /></button>}</div>)}
  {/* ...a send that failed says so in its own plain line, never inside his words (the owner's live task, 2026-11-12) */}
  {shown.filter((x) => x.err).map((x) => <div key={`e-${x.id}`} className="tq-aui-note tq-aui-note-error" role="alert" data-tq-line-failed="">{x.err}{onRetry && <> · <button type="button"
    className="tq-aui-arrived-more-btn" data-tq-try-again="" onClick={() => onRetry(x)}>{btn("try_again")}</button></>}</div>)}
</div>; };

// ...THE ONE CHAT, whoever is talked to: a task's agent, an item's, or the one over all of them (MetaChatView: `list` its own, `start` its send, `drawRow` a row that is a thing
// brought up, `onTyped` whether words stand in its box) - so a line lands, waits, fails and scrolls the same everywhere (the owner, 2026-12-30: "should use the same code as the agent chat")
export function AssistantThread({ task, onAsked, onStop, picker = null, attachmentsRef, onClearAttachments, onAttach, pics = null,
  prompt, onPromptUsed, onAnswering, name = "Taskuary", asking, answers = null, onAnswer, acts = [], onDraftDecided,
  chat = false, reading = null, came = null, noAi = null, closedLine = "", road = null, cards = null, landing = null, drawCard = null, queued = null,  trustOnRow = false, trustQuiet = false, onHold = null, idle = "", onTrusted, hint = "", placeholder = "",
  empty = "", list = null, reloadList = null, start = null, switchAi = null, drawRow = null, onTyped = null, off = false }) {
  // A TASK'S CHAT DRAWS THE SERVER'S LIST (Conversation) - whatever agent works it; this holds the box, what it sent, and the view's end
  const turnName = React.useContext(AgentNameCtx);
  // ...and the turn his Trust started, under it from the press (trustTask.withPressedStart) until this list has its own at work
  const [trustAt, setTrustAt] = useState(() => trustPressedAt(task.TaskId));
  useEffect(() => { const on = (e) => e.detail?.tid === Number(task.TaskId) && setTrustAt(trustPressedAt(task.TaskId)); setTrustAt(trustPressedAt(task.TaskId));
    window.addEventListener(TRUST_CHANGED, on); return () => window.removeEventListener(TRUST_CHANGED, on); }, [task.TaskId]);
  useEffect(() => { if (trustAt && startSeen(list, trustAt)) trustStarted(task.TaskId); }, [trustAt, list, task.TaskId]);
  const pressed = useMemo(() => withPressedStart(list, trustAt), [list, trustAt]), hold = heldShown(pressed);      // ...the hold, never under a turn at work
  // ...told to the page before it is painted: its row draws the Trust whenever this line does not (trustStart rowTrust)
  React.useLayoutEffect(() => { if (!hold || !onHold) return undefined; onHold(true); return () => onHold(false); }, [!!hold, onHold]);
  const [mine, setMine] = useState([]), merged = useMemo(() => withMine(pressed, mine), [pressed, mine]);
  const [look] = useState(() => ({}));
  useMemo(() => waitedFor(look, task.TaskId, (merged.pending || []).filter((x) => x.kind === "line").map((x) => x.id)), [merged, task.TaskId]);      // ...before its rows are drawn: which of his lines land
  useMemo(() => list && cameIn(look, task.TaskId, merged.items.filter((x) => !x.own && (["line", "arrival"].includes(x.kind) || x.woke)).map((x) => x.id)), [merged, task.TaskId]);      // ...and what came in while he has it open
  useEffect(() => { if (list?.items) noteChat(task?.TaskId, list.items); }, [list, task?.TaskId]);      // ...its cards' reviews, for the task (chatRows)
  const hadIt = useRef(new Set());
  // ...let go of a line he sent only once the server's copy carries its words (chatStream.withMine `said`): placed before it is filed, it has none
  useEffect(() => { if (!list) return; const known = new Set([...list.items, ...list.pending].filter((x) => x.kind !== "line" || String(x.text || "").trim() || (x.files || []).length).map((x) => x.id));
    // ...and a failed one the server had after all goes with that server's copy (MetaChat's New chat puts it away): it was said, whatever its send answered
    const gone = (l) => (l.err ? hadIt.current.has(l.id) && !known.has(l.id) : known.has(l.id)); setMine((m) => (m.some(gone) ? m.filter((l) => !gone(l)) : m)); known.forEach((id) => hadIt.current.add(id)); }, [list]);
  // ...A LINE THAT NEVER WENT IS NEVER LOST WITH THIS CHAT: he opened another task before its send failed, or left it standing failed here - his words
  // go back in this task's box (unsent.putBack), unless the server has them after all
  const mineNow = useRef(mine); mineNow.current = mine;
  const checkingSend = useRef(new Set());  // wait for the server read before restoring a failed send
  const backIn = useRef(new Set());       // ...once each: he can leave while the read after its failure is still out
  const boxAgain = (l) => { const c = chatOf(task.TaskId);
    if (!l.text || backIn.current.has(l.id) || hadIt.current.has(l.id) || [...(c?.items || []), ...(c?.pending || []), ...(listNow.current?.items || []), ...(listNow.current?.pending || [])].some((x) => x.id === l.id)) return;
    backIn.current.add(l.id); putBack(task.TaskId, l.said || l.text); };
  // ...as the chat closes, or the page does: a reload takes nothing down first
  useEffect(() => { const back = (e) => !e?.persisted && mineNow.current.filter((l) => l.err && !checkingSend.current.has(l.id) && !backIn.current.has(l.id)).forEach(boxAgain); window.addEventListener("pagehide", back); return () => { window.removeEventListener("pagehide", back); back(); }; }, []);   // eslint-disable-line react-hooks/exhaustive-deps
  const stick = useRef(true), pinned = useRef(null), foot = useRef(Infinity), last = useRef(null), inner = useRef(null), viewport = useRef(null), listNow = useRef(list); listNow.current = list;
  const [dotsAt, dotsHost] = useDotsHost(true);
  // A LONG CHAT DRAWS WHAT HE CAN SEE AS IT OPENS, THE REST IN THE MOMENTS AFTER (lateRows.js): which rows wait is read once, as its rows are
  // first drawn; each is drawn the moment it comes near the view - as the chat is placed, at his scroll and at a change of size, each before a
  // paint and where the page is laid out already (read after every draw, the page was laid out again at each) - and the rest a few at a time
  // while the page has nothing else to do
  const [late, setLate] = useState(null), itemsNow = useRef(merged.items), lateNow = useRef(late); itemsNow.current = merged.items; lateNow.current = late;
  const activity = useMemo(() => taskActivity(task, merged.items), [task, merged.items]);
  const previewLine = activity?.text, target = activity?.id, review = activity?.review;
  React.useLayoutEffect(() => {
    if (!list || !task.TaskId) return;
    const jump = target ? () => {
      stick.current = false;
      setLate((l) => drawn(l, [String(target)]));
      requestAnimationFrame(() => {
        const row = [...(inner.current?.children || [])].find((el) => el.dataset.tqItem === String(target));
        const node = (review && row?.querySelector(`[data-tq-review-card="${review}"]`)) || row;
        if (!node) return;
        node.scrollIntoView({ block: "center" });
        node.animate?.([{ backgroundColor: "var(--tk-ok-bg)" }, { backgroundColor: "transparent" }], 1600);
      });
    } : null;
    showActivity(task.TaskId, { text: previewLine, jump });
    return () => showActivity(task.TaskId, null);
  }, [!!list, task.TaskId, previewLine, target, review]);
  if (!!list && !late) setLate(lateRows(merged.items, runFold(merged.items)?.at || 0));
  // ...`now`: at his scroll or a change of size the draw is done before this frame is painted, never a frame after it
  // ...`fresh`: rows were drawn and the chat has not been placed round them yet (until the next frame's own work): his scroll in that beat
  // first puts what he was reading where it belongs (the placing effect below), instead of reading a new row off a page half settled
  const afterRows = useRef(null);
  const fresh = useRef(false), draw = useCallback((f, sync = true) => {
    fresh.current = true;
    requestAnimationFrame(() => { fresh.current = false; });
    if (sync) flushSync(f); else f();
  }, []);
  const near = useCallback((now = false) => { const ids = lateNear(viewport.current, inner.current), go = () => setLate((l) => drawn(l, ids));
    if (ids.length) { if (now) draw(go); else go(); } }, [draw]);
  // ...a row at a time for as long as the moment lasts (whenIdle's `left`), each drawn whole before the next: never a beat he could feel
  const waits = !!list?.unread;
  useEffect(() => { if (!late?.size) return undefined; let off = null, live = true;
    const more = () => live && nextLate(lateNow.current || new Set(), itemsNow.current).length > 0;
    // ...as many at once as draw in about a frame, by how long the last ones took: one at a time, the chat round them was drawn again for each
    let n = 2;
    const some = (left) => { do { const t = performance.now(); draw(() => setLate((l) => drawn(l, nextLate(l, itemsNow.current, n))));
      n = Math.max(1, Math.min(12, Math.round(n * 12 / Math.max(1, performance.now() - t)))); } while (more() && left() > 0);
      off = more() ? whenIdle(some) : null; };
    if (more()) off = whenIdle(some); return () => { live = false; off?.(); }; }, [!!late?.size, waits]);   // eslint-disable-line react-hooks/exhaustive-deps
  const nextAt = React.useContext(WorkCtx);
  // ...the box is assistant-ui's composer (its text, its Enter, its files): the runtime under it answers nothing - a line goes by sendLine
  const runtime = useLocalRuntime(useMemo(() => ({ async *run() { /* the server's list is the conversation */ } }), []));
  // ...ITS WORDS ARE THE COMPOSER'S, read by the box alone (OneBox.words): held here as state they redrew the whole chat on every key of his
  const boxWords = useMemo(() => { const c = runtime.thread.composer, get = () => c.getState().text || "";
    return { get, sub: (f) => c.subscribe(f), set: (f) => c.setText(typeof f === "function" ? f(get()) : f) }; }, [runtime]);
  // ...and the things he picked in it (SuggestChips.usePicks): the line typed in the box carries them, for its agent to hear what each one is
  const boxPicks = usePicks();
  useEffect(() => { if (!onTyped) return undefined; const say = () => onTyped(!!boxWords.get().trim()); say(); return boxWords.sub(say); }, [boxWords, onTyped]);
  /* ONE ROAD FOR A LINE HE SENDS, whatever the agent is and whatever it is doing: named here, drawn at once, posted with that name - the
     server's list answers for it from then on (general.take_line: heard now by an agent at rest, kept for one at work) */
  // ...THE BOX'S FILES GO WITH THE LINE TYPED IN IT, ONCE (the Hydrogen walk, 2026-11-19: a file's chip stayed in the box after its line went and
  // rode on his next two lines, Try again among them): a line the page sends itself (`given`: Try again) takes none, and a send empties the box
  // ...`target`: the one question it answers, a choice pressed on its card
  // `target`: the one asking his words answer, as he saw it when he pressed; `own`: a failed line's own files and picks, sent again
  const sendLine = useCallback((given = null, target = null, own = {}, id = lineName()) => {
    // ...and a line that answers the agent's questions carries the picks he made on their card, each to its own question (questionsCard.withPicks)
    const c = runtime.thread.composer, typed = String(given ?? c.getState().text).trim(), files = given == null ? [...attachmentsRef.current] : own.files || [];
    const { text: w, taken } = withPicks(typed && given == null ? Object.values(listNow.current?.asked || {}).flat() : [], typed);
    const things = given == null ? boxPicks.list : own.things || [];
    if (!w && !files.length) return;
    // Remember the launch position for the outgoing message: the box's seat, where its edge stands once his lines have left it.
    const g = gliderOf(viewport.current), box = viewport.current?.closest(".tq-aui-thread")?.querySelector(".tq-box-seat"), boxAt = box?.getBoundingClientRect();
    if (g && boxAt) { g.look(); g.lands(); g.box = boxAt.top; }
    if (given == null) c.setText("");
    if (given == null && files.length) onClearAttachments(null);
    if (target) onAnswering?.(target);
    const rest = !listNow.current?.working && !listNow.current?.hold; if (rest) lineSent(id);
    setMine((m) => [...m, { id, kind: "line", text: w, said: typed, files: files.map((a) => a.path), own: { files, things }, at: new Date(), rest, target }]);      // ...on an untrusted sender's task it waits by the box at once (the list's `hold`)
    stick.current = true;
    // ...on an item Taskuary made (`start`, madeTask) the line starts its agent: the item its Came from, his words the ask (AssistantView.startOnItem)
    // ...under the name it was drawn by (`line`): the task it starts holds this very line, never a second one beside it
    (start ? start({ text: w, files: files.map((a) => a.path), line: id }).then(() => ({}))
      : sayLine(task.TaskId, { text: w, files: files.map((a) => a.path), id, target, ...(things.length ? { picked: things } : {}) }))
      // ...once the server's own word on it is read, that word alone says whether the question still waits
      .then(async (r) => { taken(); await (road ? road() : reloadList?.()); if (target) onAnswering?.(target, false); })
      .catch(async (x) => {
        checkingSend.current.add(id);
        setMine((m) => m.map((l) => (l.id === id ? { ...l, err: errText(x) } : l)));
        if (target) onAnswering?.(target, false);
        try { await reloadList?.(); }
        finally {
          checkingSend.current.delete(id);
          if (!viewport.current) boxAgain({ id, text: w, said: typed });
        }
      });
  }, [runtime, attachmentsRef, onClearAttachments, onAnswering, road, reloadList, task.TaskId, start, boxPicks]);
  // ...and a line whose send failed is sent again as it was typed, the failed one taken off the screen
  // ...with its own files, never what the box holds since, and for the one question it answered (`target`): refused where that waits no more
  // ...one function for the chat's life (useNewest): every line of his reads it, and made anew with the send it was each line drawn again
  const retry = useNewest((l) => { setMine((m) => m.filter((x) => x.id !== l.id)); sendLine(String(l.text || ""), l.target, l.own || { files: (l.files || []).map((f) => (typeof f === "string" ? { path: f } : f)) }, l.id); });
  // ...TRY AGAIN IS A PRESS, never his words (the owner, 2026-11-22): the agent hears he pressed it; the button says what became of it
  const [againAt, setAgainAt] = useState(null);
  const againGo = useCallback(() => { if (againAt?.going) return; setAgainAt({ going: true });
    api.post(`/api/tasks/${task.TaskId}/again`).then((r) => setAgainAt(r.data?.ok ? null : { err: r.data?.why || "It could not start again." }))
      .catch((x) => setAgainAt({ err: errText(x) })).finally(() => reloadList?.()); }, [againAt, task.TaskId, reloadList]);
  const again = useMemo(() => ({ go: againGo, ...againAt, switchAi }), [againGo, againAt, switchAi]);
  // ...and what waits, taken back or sent in now - the server's word, read again at once (the list moves it, never the page)
  const dropLine = useCallback((l) => { setMine((m) => m.filter((x) => x.id !== l.id)); api.post(`/api/tasks/${task.TaskId}/waiting/${encodeURIComponent(l.id)}/drop`).catch(() => {}).finally(() => reloadList?.()); }, [task.TaskId, reloadList]);
  // ...resolves once the list is read again (the line gone from the strip) - with why, where it did not go now
  const sendNow = useCallback(async () => {
    let why = "";
    try { const { data } = await api.post(`/api/tasks/${task.TaskId}/waiting/now`); if (data && data.ok === false) why = data.why ? `Not sent yet - ${data.why}.` : ""; }
    catch (e) { why = e?.response?.data?.detail || "It did not go - try again."; }
    await reloadList?.();
    return why;
  }, [task.TaskId, reloadList]);
  const chipsWaiting = waitingChips(merged.pending, came?.label || "");
  const [preview, setPreview] = useState(null);
  const pendingChip = preview?.tid === task.TaskId && chipsWaiting.find((c) => c.key === preview.key);
  const pendingIds = pendingChip && new Set(pendingChip.ids);
  const pendingMail = pendingIds ? merged.pending.filter((x) => pendingIds.has(x.id)) : [];
  const previewProps = (chip) => ({
    component: "button", type: "button", "aria-haspopup": "dialog", title: `Preview ${chip.label}`,
    onClick: (e) => setPreview({ anchor: e.currentTarget, key: chip.key, tid: task.TaskId }),
  });
  // WHERE IT OPENS (chatStream.openAt), BEFORE THE FIRST PAINT (a layout effect): the lines of a long chat measure themselves as they are drawn;
  // what it opened on is held still while rows above measure in - until his move. Held at its foot it follows only what is NEW (chatStream.followsNew);
  // else the row he reads stays where it stood. No timer re-places it after the paint (recorded: a report opened, then slid 90px at 241ms)
  React.useLayoutEffect(() => {
    const v = viewport.current, el = inner.current, key = task.TaskId;
    if (!v || !el) return undefined;
    // ...HIS scroll, not the chat's own growth (chatStream.heldAtEnd): a wheel, a finger, a key, or a press still down (the scrollbar's drag)
    let was = v.scrollTop, used = -Infinity, mark = null, opened = null, line = "", held = v.scrollTop;
    // ...what is placed at once is drawn as one glide (chatGlide): only what comes in at the end he is held at - never his typing, a change of width,
    // or a chat still measuring itself as it opens
    const g = glider(v, el, { find: (r) => rowNow(el, r), riders: () => seats(v.parentElement) });
    // Only new content can start a glide. A scroll notification or a delayed
    // measurement of the opening rows must never replay the distance travelled.
    const glides = (arrived) => {
      const moves = stick.current && (arrived || g.landing()), by = g.look(moves);
      // The composer can shrink in the same frame. Include its signed offset
      // so a multiline send doesn't push the old text down before it rises.
      if (moves && Math.abs(by) > 1) g.go(by);
    };
    const arrived = () => lastRow(el) !== rowNow(el, last.current);
    pinned.current = () => glides(arrived());
    const mine = () => { used = performance.now(); opened = null; line = ""; }, down = () => { used = Infinity; opened = null; line = ""; };
    // ...the row it opened on, else held at the end its last row, else the row he was reading (chatStream.anchorOf): kept where it stood through a change of size
    const at = (r) => (r ? { el: r, off: r.getBoundingClientRect().top - v.getBoundingClientRect().top } : null);
    // ...and a line a search brought him to (appLinks.focusPlace: [data-tq-held]), by its name - its room gives way to the row drawn there - ahead of the
    // top row in sight, till his own next move
    const brought = () => { line = el.querySelector(":scope > [data-tq-held]")?.getAttribute("data-tq-item") || line; return line ? [...el.children].find((r) => r.getAttribute("data-tq-item") === line) : null; };
    const hold = () => { mark = opened || (stick.current ? at(lastRow(el)) : at(brought()) || anchorOf(v, el)); held = v.scrollTop; };
    // ...his wheel up lets go of the bottom at once (chatStream.wheelLetsGo)
    const touch = () => { mine(); pressAt.current = -Infinity; if (g.yield()) was = v.scrollTop; };
    const wheel = (e) => { touch(); if (wheelLetsGo(v, e)) stick.current = false; };
    const place = () => { const first = listNow.current?.startAtBeginning;
      v.scrollTop = openAt(v, el, key, first); stick.current = atChatBottom(v); was = v.scrollTop; foot.current = footOf(v, Infinity); last.current = lastRow(el);
      const r = openRow(el, key, first); opened = r ? at(r) : null; };
    const on = () => { const by = v.scrollTop - held; stick.current = heldAtEnd(stick.current, { view: v, was, own: performance.now() - used < 1500 }); was = v.scrollTop; foot.current = footOf(v, foot.current);
      // ...rows drawn and the chat not placed round them yet (`fresh`): what he was reading is first put where his own scroll alone carries it
      // (`held`: where the view stood when the mark was last true - the chat's own scroll to keep it is none of his), and only then is the row
      // he reads now read off the page - read at once, the rows' new heights were taken for his scroll and never given back
      if (fresh.current && mark && !stick.current) { mark.el = rowNow(el, mark.el); mark.off -= by; const d = anchorShift(v, mark); if (Math.abs(d) > 1) v.scrollTop += d; }
      hold(); };
    // ...NOTHING HOLDS A HEIGHT THE CHAT NO LONGER HAS (the owner, 2026-12-09: "extra space" - a fold at the end kept its old height for a beat, an
    // empty band between the last step and the working row): what it is now is what is drawn
    let wide = v.clientWidth;
    const settle = () => {
      // ...and a chat laid out again at another width before his move (the page settling round it) opens again by the same rule, never at its end
      if (opened && v.clientWidth !== wide) place();
      // ...held at its bottom it follows (chatStream.followAt) and is held on only where that left it at the bottom: what is new and taller than
      // the view is shown from its top, and he reads on from there by himself. What it opened on stays the row held while only rows above it change
      else if (stick.current && !(opened && !followsNew(el, last.current) && v.clientWidth === wide)) { opened = null; v.scrollTop = followAt(v, el, true, { last: last.current, foot: foot.current, wide }); stick.current = atChatBottom(v); }
      else { if (mark) mark.el = rowNow(el, mark.el); const d = anchorShift(v, mark); if (Math.abs(d) > 1) { v.scrollTop += d; held = v.scrollTop; } stick.current = (stick.current && atChatBottom(v)) || foldHolds(v, folding === "shut"); }
      glides(v.clientWidth === wide && arrived());
      foot.current = footOf(v, foot.current); last.current = lastRow(el); wide = v.clientWidth; folding = false; hold();
    };
    // ...and the rows that brings near the view are drawn in the same beat, what he reads held through that too
    // Leave room for the network tabs, author and video controls. Measure only
    // the viewport, never the media itself or the growing conversation.
    const fitMedia = () => v.style.setProperty("--tq-post-height", Math.max(120, v.clientHeight - 132) + "px");
    fitMedia();
    const ro = new ResizeObserver((entries) => {
      if (entries.some(({ target }) => target === v)) fitMedia();
      g.bare(settle); near(true);
    });
    // ...AND A LINE HE OPENS OR SHUTS HIMSELF ("Show all" / "Show less", ArrivedWords) is his move, never the chat's own growth or fold: the end lets
    // go, and what he pressed stays where it stood - the line's top as it opens, its toggle as it shuts (the owner, 2026-11-25: Show less "reloaded
    // the page" - held at the end, the chat kept its old height over nothing for a beat, a blank view, then dropped back to the top)
    // ...through the scroll the shrink itself makes (the browser pulls the view up to the new end, which read as "at the end" again) until the
    // observer has placed it
    let folding = false;
    // ...AND SO IS ANY PRESS THAT OPENS SOMETHING UNDER IT (`data-tq-opens-under`: a bulk row opened to review): held at its end, the chat jumped
    // to the foot of what opened, the row he pressed a screen above
    const fold = (e) => { const b = e.target?.closest?.("[data-tq-arrived-expand], [data-tq-opens-under]"); if (!b) return;
      const at = b.getAttribute("aria-expanded") === "true" ? b : b.closest("[data-tq-item], .tq-aui-arrived") || b;
      mine(); stick.current = false; folding = b.getAttribute("aria-expanded") === "true" ? "shut" : "open"; mark = { el: at, off: at.getBoundingClientRect().top - v.getBoundingClientRect().top }; };
    const scrolled = () => {
      g.bare(() => {
        if (folding) was = v.scrollTop; else on();
        seats(v.parentElement);
        glides(false);
      });
      if (!opened && last.current) leaveAt(key, v.scrollTop);
      near(true);
    };
    const placed = () => { opened = null; stick.current = atChatBottom(v); was = v.scrollTop; foot.current = footOf(v, foot.current); hold(); };
    el.addEventListener("click", fold, true); v.addEventListener(VIEW_PLACED, placed);
    v.addEventListener("scroll", scrolled, { passive: true }); ro.observe(el); ro.observe(v);
    const off = [[v, "wheel", wheel], [v, "touchmove", touch], [v, "pointerdown", down], [window, "pointerup", mine], [window, "pointercancel", mine], [document, "keydown", mine]];
    off.forEach(([t, n, f]) => t.addEventListener(n, f, { passive: true, capture: true }));
    place(); hold(); near(); g.look();
    // Replacing placeholders can move the visible row even if total height is
    // unchanged. Restore its position during the commit, before a scroll event.
    afterRows.current = () => g.bare(() => {
      if (!mark || folding) return;
      mark.el = rowNow(el, mark.el);
      const delta = anchorShift(v, mark);
      if (Math.abs(delta) > 1) { v.scrollTop += delta; held = was = v.scrollTop; }
    });
    // Include the first nearby rows and child layout effects in the opening measurement.
    const initial = afterRows.current;
    queueMicrotask(() => {
      if (afterRows.current !== initial || !opened || used !== -Infinity || arrived()) return;
      place(); hold(); g.look();
    });
    return () => { afterRows.current = null; g.end(); v.removeEventListener("scroll", scrolled); v.removeEventListener(VIEW_PLACED, placed); el.removeEventListener("click", fold, true); ro.disconnect(); off.forEach(([t, n, f]) => t.removeEventListener(n, f, { capture: true })); };
  }, [!!list]);   // eslint-disable-line react-hooks/exhaustive-deps
  // ...after EVERY draw, not only the list's: a card's own words (the page's node) grow the chat too - and once more when the draw is whole
  // (a microtask: after the rows that measured themselves in this same draw have grown), still before anything is painted
  // ...to its end, or where that would carry the top of what came since he stood there out of the view, to that top (chatStream.endAt)
  // ...AND THE CARD HIS PRESS BROUGHT FORWARD, INTO THE VIEW (chatStream.comeForward): the next in line, as the one he pressed settles
  const seen = useRef(new Set()), pressAt = useRef(-Infinity), signed = useRef(false);
  React.useLayoutEffect(() => { const pin = () => { const v = viewport.current; if (v && stick.current && followsNew(inner.current, last.current) && v.scrollTop + v.clientHeight < v.scrollHeight) { v.scrollTop = endAt(v, inner.current, foot.current); stick.current = atChatBottom(v); foot.current = footOf(v, foot.current); pinned.current?.(); } };
    const bare = (f) => { const g = gliderOf(viewport.current); return g ? g.bare(f) : f(); };
    const reveal = () => { const v = viewport.current, c = comeForward(inner.current, seen.current);
      const pressed = performance.now() - pressAt.current < PRESSED_FOR, sign = !!v?.querySelector("[data-tq-dots-host] > .tq-aui-thinking");
      if (v && c && pressed) v.scrollTop = revealAt(v, c);
      else if (v && sign && !signed.current && pressed) v.scrollTop = signAt(v);
      signed.current = sign; };
    bare(pin); queueMicrotask(() => { bare(pin); bare(reveal); }); });
  // Hold the scroll anchor before paint as the nearby history replaces its placeholders.
  React.useLayoutEffect(() => { if (list && !waits) draw(near, false); }, [waits]);   // eslint-disable-line react-hooks/exhaustive-deps
  // ...EACH ROW'S HEIGHT KEPT FOR ITS NEXT OPEN (keepRows): a row far off screen is not laid out, and stands at the height it last had
  React.useLayoutEffect(() => keepRows(inner.current, task.TaskId));
  React.useLayoutEffect(() => { if (fresh.current) afterRows.current?.(); }, [late, waits]);
  // WORDS ANOTHER DOOR HANDS THIS CHAT (`prompt`: an answer picked on the question's card): his next line, once
  const prompted = useRef(null);
  useEffect(() => {
    if (!prompt?.text || prompted.current === prompt.id) return;
    prompted.current = prompt.id;
    sendLine(prompt.text, prompt.target);
    onPromptUsed?.(prompt.id);
  }, [onPromptUsed, prompt, sendLine]);
  /* "New task for the agent" with no repository: the prompt the owner typed is the first thing said here, so they watch the answer arrive
     instead of finding a task with their own words sitting in it, unanswered. Read off the TASK (newTask.js: the ask tag), only into a chat
     that has nothing yet, and only once - the tag is stripped as it is asked, so a reload never re-asks. */
  const asked = useRef(false);
  useEffect(() => {
    const text = String(task.Summary || "").trim();
    if (asked.current || road || !list || list.items.some((x) => x.kind === "turn" || x.kind === "line") || !text || !wantsAsk(task)) return;
    asked.current = true;
    onAsked?.();
    sendLine(text);
  }, [task, list, onAsked, road, sendLine]);
  // ...a coding source keeps Reopen, then Continue, over a closed task (a chat task is typed into to go on, closed or not)
  const closedChat = !chat && ["done", "dropped"].includes(String(task?.Status || ""));
  // WHAT IS TYPED AND NOT SENT is this task's, and outlives a reload and this pane drawn afresh (unsent.js): put back into an empty box, kept
  // as it is typed, gone once the box is empty - sent or wiped
  const boxOf = useRef(task.TaskId);
  useEffect(() => holdUnsent(runtime.thread.composer, task.TaskId, boxOf), [runtime, task.TaskId]);
  // ...a line sent while his files upload waits for them (promptImages.useSendWhenUp) - Enter and Send alike
  // ...for the question he saw as he pressed (`answers`, the list's), whatever is asked while they upload
  const forAsk = useRef(null), { go: sendUp, waiting: sendHeld } = useSendWhenUp(pics, useCallback(() => sendLine(null, forAsk.current), [sendLine]));
  const sendBox = () => { forAsk.current = answers; sendUp(); };
  const onKey = (e) => { if (e.key === "Enter" && !e.shiftKey && !e.nativeEvent?.isComposing) { e.preventDefault(); sendBox(); } };
  // ...what the card read (LandingCard's onState) places it, and is handed back so it draws at once wherever it lands
  const [landS, setLandS] = useState(undefined);
  const landNode = landing ? React.cloneElement(landing, { onState: setLandS, rev: landingKey(list), ...(landS ? { initial: landS } : {}) }) : null;
  // WHAT THE AGENT ASKS STANDS IN THE TURN THAT ASKED IT (conversation.items `asking.turn`): one node, drawn there
  // ...but a step handed to him on the page is its card (pagestep): its words and I'm done stand there once, never again as a line here
  // ...and a question it asked in words is its turn's questions card (chatlog.asked_in), never a second line here - only an approval, a stalled
  // turn, or a question no drawn turn holds yet stays this line
  const askedBy = list?.asked || {}, carded = !!asking && merged.items.some((x) => x.kind === "turn" && (askedBy[x.id] || []).some((q) => q.request_id === asking.request_id));
  const askNode = asking && !waitsOnPage(asking) && !carded ? <AgentAsks asking={asking} name={name} onAnswer={onAnswer} /> : null;
  const askAt = askTurn(asking, merged.items);
  const askWords = askPlaceholder(asking);
  return (
    <AssistantRuntimeProvider runtime={runtime}><StopCtx.Provider value={onStop}>
      <ThreadPrimitive.Root className={chat ? "tq-aui-thread tq-aui-chat" : "tq-aui-thread"}>
        {/* ...`data-tq-follows-end`: this scroller keeps its own place - its end, or where he scrolled to - and nothing else moves it (inView.unclip).
            A plain scroller, never assistant-ui's Viewport: that watched every change in the chat (a MutationObserver on its whole tree) and read its
            height at each, a layout of the whole chat per key he typed in a card (his live app, 2026-12-15: each key lagged in a long chat) */}
        <div data-tq-running-links="" />
        {/* AN UNTRUSTED SENDER'S TASK: one plain line why no agent works on it, its Trust beside it, at the top where he reads first (the owner, 2026-12-24;
            the list's `hold`, origin.hold) - a state, so it stands over the chat and never in the transcript, where a row that lands after it would go
            in above it (cards-stay A8) */}
        <HeldStart key={task.TaskId} taskId={task.TaskId} hold={hold} onChanged={onTrusted} onRow={trustOnRow} quiet={trustQuiet} />
        <div ref={viewport} className="tq-aui-viewport" data-tq-follows-end="">
          <div className="tq-sheet"><div ref={inner} className="tq-conv" data-tq-conv={list ? "loaded" : ""} onClickCapture={(e) => { if (e.target?.closest?.("[data-tq-review-card]")) pressAt.current = performance.now(); }}>
            {!list && <Box data-tq-chat-reading="" sx={{ py: 6, display: "grid", placeItems: "center" }}><CircularProgress size={22} /></Box>}
            {chat && !!list && !merged.items.length && reading}
            {!!list && !merged.items.length && !!empty && <div className="tq-aui-hint" style={{ margin: "8px 0 16px" }}>{empty}</div>}
            {!!list && !merged.items.length && !empty && !(chat && reading) && <div className="tq-aui-welcome"><TaskuaryMark size={22} /><div>
              <div className="tq-aui-welcome-title">Work on this with your assistant</div>
              <div className="tq-aui-welcome-copy">Research, plan, write, analyze, or coordinate. This conversation stays on the task.</div></div></div>}
            <RetryCtx.Provider value={retry}><AgainCtx.Provider value={again}><WaitOnCtx.Provider value={waitingOn(list)}><SlowCtx.Provider value={list?.State?.slow || ""}><DotsSlot.Provider value={dotsAt}><Conversation items={merged.items} drawCard={drawCard} next={askedFirst(asking, nextAt?.reviews) ? null : nextAt?.next || null}
              landing={landNode} name={turnName} shared={!!task.AgentPair} tid={task.TaskId} onChanged={nextAt?.refresh} ask={askNode} askAt={askAt} asked={askedBy} onAnswer={onAnswer} late={late} drawRow={drawRow} /></DotsSlot.Provider></SlowCtx.Provider></WaitOnCtx.Provider></AgainCtx.Provider></RetryCtx.Provider>
            {/* WHAT THE SOURCE WAITS ON THE OWNER FOR, while it works too (`cards`): a CLI's screen while it asks */}
            {cards}
            {/* ...under everything only while the list names no turn for it (a read behind, a chat with no turn yet) */}
            {!askAt && askNode}
            {/* ...a chat whose page places no cards itself (a walk's, a journey's): a held act is approved here */}
            {!drawCard && !!acts?.length && <Box data-tq-browser-acts="" sx={{ mt: 1.5, mx: { xs: 1, sm: 2 }, p: 1.5, border: `1px solid ${BORDER}`, borderRadius: 1.5, bgcolor: "var(--tq-panel, #fff)" }}>
              <Typography variant="caption" sx={{ display: "block", color: DIM, mb: 0.75 }}>{heldActsLine(acts)}</Typography>
              {acts.map((r) => <ReviewDecision key={r.ReviewId} review={r} onChanged={onDraftDecided} />)}</Box>}
            {/* A START THAT DID NOT HAPPEN, AND WHY (the list's `idle`): one plain line under the chat until a turn begins - the box is the way on.
                ...never under a card that waits (locked rule 10): the card is the way on then, and the queued start goes once it is pressed */}
            {!hold && !!idle && !cardWaits(merged.items) && <Box data-tq-not-started="" className="tq-aui-summary" sx={{ mt: 1, mx: { xs: 1, sm: 2 }, fontSize: 13.5, color: "var(--tq-text, #292824)" }}>{idle}</Box>}
            {queued && !cardWaits(merged.items) && <div className="tq-aui-message tq-aui-agent" data-tq-queued-turn=""><div className="tq-aui-role">{AGENT_TURN}</div><div className="tq-aui-agent-body">{queued}</div></div>}
            {/* ...said once: where the list holds his close as a press (`closes`), that line is the close (one press, one line) */}
            {closedLine && !merged.items.some((x) => x.closes) && <div className="tq-aui-closed" data-tq-chat-closed="">{closedLine}</div>}
          </div>
          {/* ...THE WORKING ROW HANGS UNDER THE NEWEST LINE, as its next step (the owner, 2026-12-09: "i told you to fix this 10 times ... extra
              space"): its host stands at the transcript's end, in the scroller - never over the box, a band of room under the steps */}
          {dotsHost}</div>
        </div>
          {/* ...`off`: greyed and taking nothing, where he speaks to this conversation from another place */}
          <div className="tq-aui-footer" {...(off ? { inert: "", "data-tq-box-off": "" } : {})}>
            {/* HIS LINE THAT WAITS IS PINNED JUST OVER THE BOX until the agent takes it, then it lands in the chat where it was heard (the owner,
                2026-11-15: under the turn at work it went down the screen for as long as that turn wrote - a minute, on a terminal). It keeps its
                place whatever the turn does: a little room between it and the box, each line in its own border. Every kind of agent, one strip */}
            {/* ...WHAT STANDS OVER THE BOX GIVES WAY BEFORE THE BOX DOES (the owner, 2026-12-14: "and no input box??"): a stranger's line, the no-AI line
                and his waiting lines scroll in their own room once the chat is short, and the box under them keeps its whole height (generalWorkspace.css) */}
            {/* A SWARM'S HELPERS AT WORK, over the box and never in the chat (SwarmStrip): lanes that change all the time would write above newer lines */}
            {chat && !!task.SwarmPick && <SwarmStrip taskId={task.TaskId} working={!!list?.working} />}
            <div className="tq-aui-over-box">
              <PendingStrip items={merged.pending} now={!!list?.now} later={list?.later || ""} onRetry={retry} onDrop={start ? null : dropLine} onNow={sendNow} />
              {/* NO AI: one small line over the box, its Connect an AI beside it (the owner, 2026-11-06) - the box stays the box */}
              {noAi}
            </div>
            {/* ONE DOOR: while the conversation is open the box is how it goes on, but once a coding run has ENDED on a closed task the bar
                offers Reopen, then Continue. A CHAT task is typed into to go on, closed or not
                (server._refuse_closed_chat): the box stays, under "Type to reopen it" */}
            {closedChat && road ? <div className="tq-aui-hint" role="status" style={{ padding: "10px 4px" }}>
              This task is closed. Press {btn("reopen")}, then {btn("continue")}, to pick the conversation back up.</div> : <>
            {closedChat && <div className="tq-aui-hint" role="status" data-tq-closed-type="" style={{ padding: "6px 4px 0" }}>This task is closed. Type to reopen it.</div>}
            {/* THE ONE BOX (AgentSummary.OneBox): paperclip, chips, words, mic, Send - the same component as every other box, assistant-ui's
                composer its root and input. Its files inside it, the one attachment look in one line (the owner, 2026-11-05), and WHERE IT CAME
                FROM a chip at its left (2026-11-06) - a press opens it. A turn at work stops on the x of its own head, and here in Send's place while nothing is typed */}
            <div className="tq-box-seat"><OneBox root={ComposerPrimitive.Root} rootProps={{ onSubmit: (e) => { e.preventDefault(); sendBox(); } }} onFiles={onAttach} door
              chips={attachmentsRef.current.length || pics?.busy || pics?.err || came || chipsWaiting.length ? <>
                {came && ((w) => <AttachChip data-tq-came-chip="" {...(w ? { "data-tq-pending-ids": w.ids.join(" ") } : {})} name={w ? w.label : came.label}
                  title={came.title || came.label} icon={came.icon || false} onClick={came.onOpen} {...(w ? previewProps(w) : {})} />)(chipsWaiting.find((c) => c.came))}
                {chipsWaiting.filter((c) => !c.came).map((c) => <AttachChip key={c.key} data-tq-waiting-chip="" data-tq-pending-ids={c.ids.join(" ")} name={c.label} {...previewProps(c)} icon={false} />)}
                {pendingChip && <Popover open anchorEl={preview.anchor} onClose={() => setPreview(null)}
                  anchorOrigin={{ vertical: "top", horizontal: "left" }} transformOrigin={{ vertical: "bottom", horizontal: "left" }}>
                  <Box role="dialog" aria-label="New messages" sx={{ width: "min(480px, 90vw)", p: 1.5 }}>
                    <Typography variant="body2">These messages are waiting for the agent to review.</Typography>
                    <Box sx={{ display: "flex", flexDirection: "column", gap: 1, my: 1, maxHeight: "48vh", overflow: "auto" }}>
                      <Arrived mail={pendingMail} tid={task.TaskId} />
                    </Box>
                    <Box sx={{ display: "flex", justifyContent: "flex-end", gap: 1 }}>
                      {pendingChip.came && came?.onOpen && <Button onClick={() => { setPreview(null); came.onOpen(); }}>Open source</Button>}
                      <Button onClick={() => setPreview(null)}>Close</Button>
                      {!list?.working && !hold && !start && <Button variant="contained" onClick={() => {
                        setPreview(null);
                        sendLine("Review all new messages and attachments. Update any pending drafts for my review. Do not send anything.");
                      }}>Review with agent</Button>}
                    </Box>
                  </Box>
                </Popover>}
                {/* ...his files, and their upload's state or why one failed, ON THE BOX (the owner, 2026-11-16: a paste's "Attaching..." stood at the
                    top of the chat and never resolved): the one attach road every box takes (promptImages.usePromptImages) */}
                {pics && <>{fileChips(pics)}{fileState(pics)}</>}</> : null}
              input={<ComposerPrimitive.Input asChild onKeyDown={onKey}><GrowBox className="tq-aui-input" placeholder={askWords || placeholder || MESSAGE} /></ComposerPrimitive.Input>}
              onMic={micInto(boxWords.set)} words={boxWords} suggest={{ where: "task", taskId: Number(task?.TaskId) ? task.TaskId : null, picks: start ? null : boxPicks }} extra={picker}
              send={<Lit words={boxWords} off={(t) => !t.trim()}>{(none) => none && list?.working && onStop && !sendHeld && !attachmentsRef.current.length && !pics?.busy ? <StopBox />
                : <button type="button" className="tq-aui-send" aria-label="Send" data-tq-send="" disabled={sendHeld} onClick={sendBox}>
                  {sendHeld ? <CircularProgress size={14} color="inherit" /> : <SendIcon fontSize="small" />}</button>}</Lit>} /></div>
            <div className="tq-aui-hint">{hint || "Enter sends · Shift+Enter adds a line · paste, drop or attach a file"}</div></>}
          </div>
      </ThreadPrimitive.Root>
    </StopCtx.Provider></AssistantRuntimeProvider>
  );
}

// WHAT THE CHAT'S ROWS READ OF THE PAGE ROUND THEM IS ONE VALUE WHILE IT SAYS THE SAME (his live app, 2026-12-17: Next onto a long chat held the
// page 2-3 s): made anew at each draw of the page, every row that reads it - each turn, each line of its words - was drawn again with the page
const Same = ({ of: C, value, children }) => { const was = useRef(value), ks = Object.keys(value);
  if (ks.length !== Object.keys(was.current).length || ks.some((k) => value[k] !== was.current[k])) was.current = value;
  return <C.Provider value={was.current}>{children}</C.Provider>; };
// ...and where each view it showed stands now (chatStream.viewHomes), read once a list
const HOMES = new WeakMap(), NO_ROWS = [];
const homesOf = (items = NO_ROWS) => HOMES.get(items) || HOMES.set(items, viewHomes(items.filter((x) => x.kind === "turn"))).get(items);
export function GeneralWorkspace({ task, onSession, onAnswered, compact = false,
  prompt, onPromptUsed, noAiSaid = false, noTools = false, liveSid = "", reread = 0, mails = [], reviews = [],
  checklist = null, opening = false, next = null, chat = false, came = null, closedLine = "", term = null, landing = null, drawCard = null, queued = null, onChanged, trustOnRow = false, trustQuiet = false, onHold = null,
  made = null, switchAi = null, picker = null }) {
  // `made`: { list, start } - an item Taskuary made (madeTask): its chat is its own list, nothing on the server to read or poll yet, and its box
  // starts the agent on it. The same chat, rows, cards and box as every task's
  // ONE CHAT, WHATEVER THE SOURCE (chatStream.chatSource): a coding task's sessions, or the general agent's conversation - and how much of the
  // work it draws (chatDetail.js): this task's own choice, else its kind's default from Settings. Off a task's own chat (the Wall), as ever
  const source = chatSource(task, term), coding = source === "coding";
  const served = useConversation(task.TaskId, !made, opening), madeList = made?.list;
  const conv = useMemo(() => (madeList ? { list: madeList, load: () => Promise.resolve(false) } : served), [madeList, served]);
  // ...WHAT THE CHAT STANDS ON IS THE ONE LIST'S (`chat`: the agent's state, its picks, what it holds) - never a second read beside it
  // ...a coding task's as every task's (the owner, 2026-11-25: "exactly the same")
  const data = useMemo(() => (made ? { messages: [], made: true } : conv.list?.chat || null), [made, conv.list?.chat]);   // eslint-disable-line react-hooks/exhaustive-deps
  // ...ITS FILES TAKE THE ONE ATTACH ROAD (promptImages.usePromptImages): paperclip, paste and drop alike, any file, on the box
  const pics = usePromptImages();
  const skills = useSkillNames();          // ...his skills by name: the agent's words and rows link them (skillLinks.js)
  const [error, setError] = useState("");
  const [ownPrompt, setOwnPrompt] = useState(null);
  const [answered, setAnswered] = useState("");          // the question this card answered (AgentAsks)
  // ...and whether the page of his step is on his screen, once read for it (SessionPane.onPage): its card says where it is (PageCtx)
  const [pageOn, pageOnIs] = useState(null);
  // the whole window, where it stands
  const { full, toggle: toggleFull } = useFullScreen();
  const attachmentsRef = useRef([]);
  // ..."WORKING" IS ONE FACT ON THE WHOLE PAGE (the recorded walk, 2026-11-11: the chat stood finished under a header that still read "agent
  // working"): the moment the list's own word on it changes, the task's header and its row are read again
  // ...but only when it CHANGES, and only by itself where no push will say it: an opening that holds the list already read its task and its rail,
  // and a turn's start and end are pushed (task-changed -> reloadFor, TaskPage's own listener) - asked again here they were a second forced
  // rebuild of every rail row (measured 2026-11-18). The look stays for a socket that is down, as every poll's safety look does (restLook)
  const convWorks = !!conv.list?.working, answeredRef = useRef(onAnswered); answeredRef.current = onAnswered;
  const workMoved = useRef(null); workMoved.current ||= changes(convWorks);
  useEffect(() => { if (workMoved.current(convWorks) && conv.list && !liveUp()) answeredRef.current?.(); }, [convWorks]);   // eslint-disable-line react-hooks/exhaustive-deps
  const defaults = useChatDefaults(), own = useOwnDetail(task.TaskId);
  const level = chat ? detailFor({ source, settings: defaults, own }) : "steps";
  // ...and the CLI that runs and what it asks: the list's own (conversation.items `live`, `asking`)
  const cli = conv.list?.live || null;
  attachmentsRef.current = pics.imgs;

  // asked once, and only once: the marker is cleared on the server as the question goes
  const dropAsk = useCallback(() => {
    api.patch(`/api/tasks/${task.TaskId}`, { Tags: withoutAsk(task.Tags) }).catch(() => {});
  }, [task.TaskId, task.Tags]);

  useEffect(() => { if (data && !made) onSession?.(data.session || null); }, [data]);   // eslint-disable-line react-hooks/exhaustive-deps
  useEffect(() => { setError(""); pics.clear(); }, [task.TaskId]);   // eslint-disable-line react-hooks/exhaustive-deps

  // ...THE BOX'S AI (SwitchAi): the page's own picker where the task page draws this (`picker`), else this task's, by the same road. HIS LINES NAME NO AI:
  // each one posted the AI this page had last read, which put back the one he had just switched from
  const agents = useAgents(), on = !picker && !made && data ? pickFor(data) : null, [handing, setHanding] = useState(false);
  const aiNow = on && taskAi({ task, detail: { ranOn: { pick: on.pick || on.id, model: data.session?.model || on.model || "", brain: on.label }, nextAi: data.session?.next_ai }, agents });
  const handTo = async (o) => {
    if (handing || !confirmProviderSwitch(agents.generalBrains, aiNow.current, o)) return;
    setHanding(true); setError("");
    try { await api.post(`/api/tasks/${task.TaskId}/continue-work`, { pick: o.pick, model: o.model || null }); await conv.load(); } catch (e) { setError(errText(e)); }
    setHanding(false);
  };
  // one path (a chip's x), or the paths a send took - never the whole box, so a file added since stays
  const clearAttachments = useCallback((paths) => (paths == null ? pics.clear() : [paths].flat().forEach(pics.remove)), [pics.clear, pics.remove]);   // eslint-disable-line react-hooks/exhaustive-deps
  const stopRun = useCallback(() => {
    if (coding) api.post(`/api/tasks/${task.TaskId}/agent/cancel`).then(() => setTimeout(conv.load, 600)).catch((x) => setError(errText(x)));
    else api.post(`/api/tasks/${task.TaskId}/assistant/cancel`).catch(() => {});
  }, [task.TaskId, coding, conv.load]);
  /* On screen, the agent's CLI stays open: the server reaps one nobody touches for 30 minutes, and this is the touch. Nothing starts here. */
  useEffect(() => {
    if (made) return undefined;
    // ...the open was the first touch (taskDetail.touched: its read, or the walk's move): posted here only where this view was drawn without one
    const seen =() => { if (!document.hidden) { touchTask(task.TaskId); api.post(`/api/tasks/${task.TaskId}/assistant/seen`).catch(() => {}); } };
    if (!touched(task.TaskId)) seen();
    const t = setInterval(seen, 60000);
    return () => clearInterval(t);
  }, [task.TaskId]);   // eslint-disable-line react-hooks/exhaustive-deps

  // ...`working`: the list's one fact (taskstate.working, as the header's) - a start in flight for a line, or a turn at work
  const busy = !!conv.list?.working || opening;
  // ...what its agent did with the browser after each line of his (chatStream.paneRuns): the pane beside the chat follows it (browserSplit.paneFolds)
  const paneAt = useMemo(() => paneRuns(conv.list?.items), [conv.list?.items]);
  // ...and whether this turn has drawn anything yet: its trace holds more than what Taskuary itself writes as a turn opens - the `start`,
  // the prompt it sent and the CLI's launch line (server's run-tail reads them the same way: ours, not news)
  const drawn = (data?.session?.trace || []).some((e) => e?.type && !["start", "prompt"].includes(e.type) && !(e.type === "tool" && e.name === "cli"));
  // ...WHAT CHANGES IT IS READ BY THE ONE READER (useConversation): a press, a send, a session another door started - the canvas's Continue card,
  // the Assistant, the phone (`liveSid`, `reread`), a start the page learns of (`opening`) - asks that one read again, never a second route
  const refresh = conv.load;
  const loaded = !!data, knownSid = data?.session?.sid || "";
  useEffect(() => { if (loaded && liveSid && knownSid !== liveSid) refresh(); }, [loaded, liveSid, knownSid, refresh]);
  useEffect(() => { if (loaded && reread) refresh(); }, [reread]);  // eslint-disable-line react-hooks/exhaustive-deps
  useEffect(() => { if (loaded && opening) refresh(); }, [opening]);  // eslint-disable-line react-hooks/exhaustive-deps
  // ...and when an AI card or setting moves (wrote.movesSetup): "No AI is connected yet" read the AIs once, and stood after the card came back on
  const quietRef = useRef(false); quietRef.current = loaded && !busy;
  useEffect(() => { const f = () => { if (quietRef.current) refresh(); }; window.addEventListener(SETUP_CHANGED, f); return () => window.removeEventListener(SETUP_CHANGED, f); }, [refresh]);
  const { onPaste: pasted, onDrop: dropped, onDragOver: dragging } = pics.drop;

  // ...what the agent asks, by the one read both payloads carry (taskstate.asking): gone from the card the moment it is answered
  const ask = (conv.list || data)?.asking, asking = ask && ask.target !== answered ? ask : null, answers = conv.list?.answers || null;
  // ...an answer hides its question until the list says so itself: one that never got there waits again, by the same name (workerstate.settle)
  useEffect(() => { if (answered && ask?.target !== answered && answers !== answered) setAnswered(""); }, [answered, ask?.target, answers]);
  const answering = useCallback((target, on = true) => setAnswered((a) => (on ? target : a === target ? "" : a)), []);
  // ...whether he has a part on the page is the server's one answer (browserview.pane), read from the payload that carries the ask - a coding
  // task reads its chat's state once, and its agent's hand-over never drew (the design loop, 2026-11-20); an ask he has just answered here stops it at once
  // ...shown while the server says so, and no longer (the owner, 2026-11-11: "seamlessly hand off once login is in to go back to normal chat"):
  // a sign-in's ask stays open through every page of it (signin.watch), so no gap between its pages is the page's to cover
  const needNow = !!(conv.list || data)?.needsOwner && !(ask && ask.target === answered);

  // ...a start the page already knows of says so before the conversation's first read lands, never a 520px spinner over nothing
  // ...never drawn from the list alone before this read: the files and cards it carries landed a beat later and grew the turn by 900 px under
  // the owner's eyes (recorded 2026-11-12) - the task view waits for the read asked ahead with it instead (TaskPage loadDetail, aheadChat)
  // ...AND A START ALREADY HEARD IS ITS CHAT FROM THERE: his words and the turn starting under them, from the list (the owner, 2026-11-16: the
  // dots stood in a box of their own, then the chat came in around them) - the one place a starting turn is drawn is the chat's (ConvTurn)
  if (!data && !error && !(opening && conv.list?.items?.length)) return <Box data-tq-chat-reading="" sx={{ height: 520, display: "grid", placeItems: "center" }}><CircularProgress size={22} /></Box>;
  const session = data?.session;
  // ...the agent's turns, as the list holds them: what each said, by the name the page keys a turn by
  const turnsNow = (conv.list?.items || []).filter((x) => x.kind === "turn");
  // ...and what typing does there: into the running CLI as its next line, or the session picked back up with these words leading - the files
  // a field beside the words, named to the CLI by their paths under them as the server builds its prompt (general.with_files)
  // ...and what a coding source reads once a line is in: its own sessions (the line itself goes the one road, holdText)
  const road = coding ? () => { onChanged?.(); return conv.load(); } : null;
  // ...its screen is a card only on the pty road, and only while it asks (codingchat.live_of `asking`); over ACP Stop ends the turn
  const acp = cli?.transport === "acp", screenAsks = !!cli?.asking && !acp && !!cli?.sid;
  const liveCards = <>
    {/* THE AGENT'S SCREEN, WHILE IT ASKS: the live terminal in the stream, answered there; gone once it stops asking */}
    {screenAsks && <div className="tq-cc-screen" data-tq-chat-screen="" role="group" aria-label="The agent's screen is asking something">
      <div className="tq-cc-screen-head">The agent's screen is asking something</div>
      <TerminalPane sid={cli.sid} height="300px" onExit={conv.load} /></div>}</>;
  const closedTask = ["done", "dropped"].includes(String(task.Status || ""));
  // WHO is on this task, what its turn has done so far, and when the turn began - all three read
  // off what this pane already has (agentWork.js).
  // Plain calls, NOT useMemo: this sits after the early return for "no data yet", so a hook here
  // runs on some renders and not others - which is React #310, and it blanked the whole view.
  const name = agentName(task);
  // STARTED AND SILENT: the agent is on its way and has filed nothing - the pane is that one line high, not the room an answer gets
  // ...and only while this turn has drawn nothing: a page opened four minutes into a first turn read "Starting… 3s" over its steps (2026-11-07)
  // ...read off the one list, as the chat itself is: the moment a turn has said or done anything the room is its answer's
  const quiet = busy && !drawn && !turnsNow.some((x) => x.text || x.steps?.length);
  // the chat IS the workspace, running or not - a session only decides whether a browser sits
  // beside it. It used to be one of four bodies behind a switcher (a fake terminal of the same
  // conversation, a browser button, a numbers panel); a general agent is a chat the way a coding
  // agent is a terminal, so there is nothing to switch (the owner, 2026-09-22).
  // THE ANSWER GOES WHERE THE QUESTION CAME FROM, by the one asking he pressed it on (`target`; answerAgent.js): one that is his next line
  // (`line`, workerstate.takes_line) is drawn as his line at once, any other when its worker has taken it
  const answerAsk = async (text, target = asking?.target) => {
    if (asking?.target === target && asking?.line) { setOwnPrompt({ id: `ask:${target}:${lineName()}`, text, target }); return; }
    await sayLine(task.TaskId, { text, target }); setAnswered(target);
    onAnswered?.();
    // ...once the server's own word on it is read, that word alone says whether the question still waits: one never typed is his again
    await (road ? road() : conv.load()); answering(target, false);
  };
  /* WHAT WAITS ON THE BROWSER IS ON THE BROWSER (the owner, 2026-10-28: "it should show up as a BROWSER inside the agent canvas ... so it
     flows better to go back and continue"). A held act of this session's browser shows its Approve / Dismiss on the view, and the
     agent's hand-over of the page ("your turn") its Done - both into this same conversation. Off screen (a phone's chip), their cards. */
  // ...only a card the chat draws for his press now (pressable): never a line about a card that is not there
  const onChat = pressable(conv.list);
  const viewActs = (data?.browserActs || []).map((r) => heldOn(r, session?.sid)).filter((h) => h && onChat.has(h.id));
  // ...EVERY WAIT ON THE PAGE IS ONE TURN (a sign-in too - the Claude walk, 2026-11-19: a sign-in drew the toolbar's "I'm done", which only let
  // go of the page and told nobody): its one hand-back is its card's I'm done (pagestep.perform) - the page only says what the step is
  const turn = asking && waitsOnPage(asking) ? asking : null;
  // ...a held SHELL step is the task page's card in Next steps, one card for the turn (HeldSteps) - it was drawn here a second time, per step.
  // AND WHAT THE CHAT DRAWS NEVER HANGS ON THE PANE (the owner, 2026-12-02: "when you close browser the whole thing reloads instead of just
  // closing side bar"): its card and its ask stand in the chat whether the browser beside it is open or folded - closing only hides the pane
  const actsHere = (data?.browserActs || []).filter((r) => proposalFrom(r)?.action !== "shell_act");
  // Approve runs the act and tells the agent on a thread of its own (browsergate._tell): its next turn starts a moment after the press
  const decidedOnView = refresh;
  const promptUsed = (id) => { if (ownPrompt?.id === id) setOwnPrompt(null); else onPromptUsed?.(id); };
  // the task's checklist where the page has not handed it in: the row carries it (store.list_tasks selects t.*)
  const steps = checklist || (() => { try { const a = JSON.parse(task?.Checklist || "[]"); return Array.isArray(a) ? a : []; } catch { return []; } })();
  const thread = (
    <SkillNames.Provider value={skills}><LevelCtx.Provider value={level}><ChatCtx.Provider value={chat}><AgentNameCtx.Provider value={made ? "Taskuary" : AGENT_TURN}>
    <WorkCtx.Provider value={{ reviews, checklist: steps, acts: data?.browserActs || [], next,
      refresh }}><InTask.Provider value>
    <Same of={PageCtx} value={{ gone: !!(waitsOnPage(asking) && asking?.gone), on: pageOn, refresh }}>
    <Same of={OutputsCtx} value={{ tid: task.TaskId, listed: data?.outputs, versions: data?.turnOutputs, views: homesOf(conv.list?.items) }}><TaskLinks tid={task.TaskId}>
    <Same of={LocalFiles} value={{ tid: task.TaskId }}>
      <AssistantThread key={task.TaskId} task={task} list={conv.list} reloadList={conv.load}
        onAsked={dropAsk} onStop={stopRun} picker={picker || (!!aiNow && agents.agentsRead && <SwitchAi ask={aiNow} busy={handing} onPick={handTo} />)}
        attachmentsRef={attachmentsRef} onClearAttachments={clearAttachments}
        onAttach={pics.add} pics={pics}
        prompt={ownPrompt || prompt} onPromptUsed={promptUsed} onAnswering={answering} answers={answers === answered ? null : answers}
        asking={asking} onAnswer={answerAsk}
        name={name}
        acts={actsHere} onDraftDecided={refresh} switchAi={switchAi}
        chat={chat} reading={chat && readingOf(data?.thread || task?.ThreadJson)?.asking
          ? <div className="tq-aui-ask" data-tq-chat-ask="">{readingOf(data?.thread || task?.ThreadJson).asking}</div> : null}
        came={chat ? came : null} closedLine={chat ? closedLine : ""} queued={chat ? queued : null} trustOnRow={trustOnRow} trustQuiet={trustQuiet} onHold={onHold} idle={conv.list?.idle || ""} onTrusted={() => { conv.load(); onAnswered?.(); onChanged?.(); }}
        road={road} cards={liveCards} landing={chat ? landing : null} drawCard={chat ? drawCard : null} start={made?.start || null}
        // ...THE BOX SAYS WHAT THE HEADER SAYS (the owner's live task, 2026-11-12: "Write to pick the session back up" under a turn at work - its
        // session was being opened again for his line): "working" is the list's one fact, whatever process is up yet
        placeholder={coding ? (closedTask && !convWorks ? "Write to pick it back up…" : cli || convWorks || !conv.list?.ran ? MESSAGE : "Write to pick the session back up…") : ""}
        hint={!coding ? "" : acp ? (cli.working || convWorks ? "Enter sends it when this turn ends · Shift+Enter adds a line" : "Enter sends it to the agent · Shift+Enter adds a line")
          : cli ? "Enter types it into the running agent · Shift+Enter adds a line" : convWorks ? "Enter sends it when this turn ends · Shift+Enter adds a line"
          : "Enter picks the session back up with what you wrote · Shift+Enter adds a line"}
        empty={coding && conv.list ? (cli ? "The agent is starting - its turns show here as it works." : "No session has run on this task yet - write below to start one.") : ""}
        noAi={!coding && chat && !made && !data?.providers?.length && !noAiSaid && !data?.demo
          ? <div className="tq-aui-noai" data-tq-no-ai="">No AI is connected yet - what you type waits for one. <ConnectAi size="small" variant="text" /></div> : null} />
    </Same>
    </TaskLinks></Same>
    </Same>
    </InTask.Provider></WorkCtx.Provider>
    </AgentNameCtx.Provider></ChatCtx.Provider></LevelCtx.Provider></SkillNames.Provider>
  );
  const tools = (<>
    <Button size="small" onClick={toggleFull} aria-label={full ? "Exit full screen" : "Full screen"} sx={{ minWidth: 0, fontSize: 11, flexShrink: 0, whiteSpace: "nowrap" }}
      title={full ? "Back to the page (Esc)" : "Give this conversation and its browser the whole window"}
      startIcon={full ? <CloseFullscreenIcon sx={{ fontSize: 13 }} /> : <OpenInFullIcon sx={{ fontSize: 13 }} />}>
      <span data-tq-full-word="">{full ? "Exit full screen" : "Full screen"}</span>
    </Button>
  </>);
  return (
    <Box onPaste={pasted} onDrop={dropped} onDragOver={dragging} data-tq-starting={quiet ? "" : undefined} sx={{ border: `1px solid ${BORDER}`, borderRadius: 1.75, overflow: "hidden", bgcolor: PANEL2,
      minHeight: 0, display: "flex", flexDirection: "column",
      ...(compact ? { height: quiet ? "auto" : "100%" } : { flex: quiet ? "0 0 auto" : "1 1 auto" }),
      ...(full ? FULL_SX : null) }}>
      {/* the strip wraps when its box is narrow - a phone, or a half-width Wall pane; scrolled sideways it hid its buttons entirely */}
      {/* ...and none at all on a card whose session is not live (`noTools`, the owner 2026-10-25): a failed or closed agent's heading carried
          the agent picker, "provider default" and Full screen for a chat nothing is running in - the bar's Run another agent starts one */}
      {/* ...and none in a chat task's chat (the owner's ruling, 2026-11-05: "remove as much as possible ui components in the chat unless it's
          actions"): the agent picker, "provider default" and Full screen are settings, not a step of the task - the chat is the ask, the work, the reply */}
      {!noTools && !chat && <Box sx={{ minHeight: 39, px: 1.25, py: { xs: 0.5, md: 0 }, display: "flex", alignItems: "center", gap: 0.8, borderBottom: `1px solid ${BORDER}`, bgcolor: PANEL,
        flexWrap: "wrap", flexShrink: 0 }}>
        <Box sx={{ width: 7, height: 7, borderRadius: 99, bgcolor: session?.alive ? "#78a17b" : "#c7a258" }} />
        {/* the strip named the window after the concierge; it belongs to the agent working in it */}
        <Typography noWrap sx={{ ...mono, fontSize: 11, letterSpacing: ".13em", textTransform: "uppercase", color: DIM, flexShrink: 0 }}>{name}</Typography>
        <Box sx={{ flex: 1, minWidth: 8 }} />
        {tools}
      </Box>}
      {error && <Alert severity="error" sx={{ borderRadius: 0, borderWidth: "0 0 1px" }}>{error}</Alert>}
      {/* "Connections → AI", as the chat says it (concierge.py, no AI connected): the AI CLI agents page's own name is a word the owner never reads
          (words.json jargon), and the walk read it here on a box with no AI (WORDS, 2026-10-20) */}
      {/* ...with the button that does it (owner-approved, 2026-10-21): every "no AI" line carries Connect an AI */}
      {/* ...but not where it is already said or no longer matters (`noAiSaid`, the owner 2026-10-25): a closed task, or a failure whose own
          line is that no AI is connected - the banner was the same fact a third time under it */}
      {/* ...nor in the demo, whose turns were written in advance and whose box answers that it is the demo (server._demo_turn) */}
      {!chat && !data?.providers?.length && !noAiSaid && !data?.demo && <Alert severity="info" data-tq-no-ai="" sx={{ borderRadius: 0, borderWidth: "0 0 1px" }}
        action={<ConnectAi variant="outlined" />}>No AI is connected, so this work cannot run yet - connect one under {placeName("ai")}.</Alert>}
      {/* ...never in a chat task (the owner, 2026-11-05: no banners): a conversation picked back up reads as the same conversation */}
      {session?.resume_notice && !chat && <Typography sx={{ px: 1.5, py: 0.5, fontSize: 12, color: FAINT }}>{session.resume_notice}</Typography>}
      {!chat && <ThreadReading reading={data?.thread} mails={mails} variant="chat" />}
      <Box sx={{ flex: 1, minHeight: 0, display: "flex", flexDirection: "column" }}>
        {/* ALWAYS inside the pane, session or not: a session that arrives mid-turn (`started`) must not
            change the tree around the thread, or the answer streaming into it is remounted away
            ...and no sid on a card whose session is not live (`noTools`): its browser was asked for every 3 s under a stopped, saved
            or failed agent's Result, for as long as it stayed open (the agents walk, 2026-10-26) */}
        {/* ...a coding agent's browser is its session's too, shown only while he is needed on its page (the recorded coding walk, 2026-11-12:
            the agent asked to be signed in, and with no chat session to name, no page was ever shown him) */}
        {/* ...and the live session of the page on his screen (browserview.pane) before the page's session list is read: drawn whole first,
            the chat narrowed to its half a beat later (walk 6) */}
        <SessionPane sid={(!noTools && session?.sid) || (coding && needNow && cli?.sid) || ((needNow || (conv.list || data)?.page?.shown) && (conv.list || data)?.page?.sid) || null} height="100%" yourTurn={waitsOnPage(asking)} idle={!busy}
          stack taskId={task.TaskId} held={pageBars(turn, viewActs).held} turn={turn} onDecided={decidedOnView}
          onPage={pageOnIs} quiet={chat} need={needNow} page={(conv.list || data)?.page} runs={paneAt}>{thread}</SessionPane>
      </Box>
    </Box>
  );
}

export default GeneralWorkspace;
