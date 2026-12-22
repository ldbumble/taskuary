import { currentActivity, watchActivity } from "./taskActivity.js";
// The Assistant page IS the Timeline now. The RAIL on the left is the Timeline's own rail (FeedView),
// with the PIPE at its top: what has not been looked at yet, ranked (funnel.py), next-out FIRST -
// triage moves the important things to the top, new things fall in and slide to their slot, and the
// whole day's Timeline runs on below it, dated. The STAGE on the right is one long conversation with
// Taskuary (concierge.py): one item per turn, said in a breath, with the card that acts on it
// underneath; clicking a row pulls it in, a name or a subject typed into it pulls that thing in.
// Nothing on a task interrupts it: the Assistant speaks when it is asked (2026-11-10). Two ways to use the stage, one toggle: CHAT (the default -
// rows go to the conversation) or TASK (rows open on the stage the way the Timeline always did:
// hover previews, click pins). Past chats slide over; New chat starts a fresh conversation.
// Everything durable lives on the server; this file only draws and pushes buttons.
import React, { useCallback, useEffect, useLayoutEffect, useMemo, useRef, useState } from "react";
import { PendingReply, Transient, useDotsHost } from "./Transient.jsx";
import { workingLine } from "./agentWork.js";
import { todaySpend, dailyUsage, activityError } from "./todaySpend.js";
import { Box, CircularProgress, IconButton, Menu, MenuItem, Popover, Tooltip, Typography, useMediaQuery } from "@mui/material";
import MailOutlineRounded from "@mui/icons-material/MailOutlineRounded";
import TaskAltRounded from "@mui/icons-material/TaskAltRounded";
import AssessmentOutlined from "@mui/icons-material/AssessmentOutlined";
import DataUsageRounded from "@mui/icons-material/DataUsageRounded";
import HistoryIcon from "@mui/icons-material/History";
import EditNoteIcon from "@mui/icons-material/EditNote";
import VolumeUpIcon from "@mui/icons-material/VolumeUp";
import VolumeOffIcon from "@mui/icons-material/VolumeOff";
import SendIcon from "@mui/icons-material/ArrowUpward";
import SentimentSatisfiedAltIcon from "@mui/icons-material/SentimentSatisfiedAlt";
import CloseIcon from "@mui/icons-material/Close";
import CloseFullscreenIcon from "@mui/icons-material/CloseFullscreen";
import OpenInFullIcon from "@mui/icons-material/OpenInFull";
import ViewSidebarIcon from "@mui/icons-material/ViewSidebar";
import api from "./api.js";
import { DEMO_SAID, demoNo } from "./apiError.js";
import { runOperation } from "./taskOps.js";
import { SIDE_NAV } from "./sideNav.js";
import { askReply, openOwnReply } from "./replyDraft.js";
import { DEMO } from "./demoApi.js";
import { lazyView } from "./lazyView.jsx";
import AllDone from "./AllDone.jsx";
import { burstsNow } from "./allDone.js";
import { loadGeneral } from "./lazyGeneral.js";
// the static demo's guided journey: nothing outside the demo build ever draws it, so nothing there fetches it
const DemoJourney = DEMO ? lazyView(() => import("./DemoJourney.jsx")) : () => null;
import { BACK, advisedIn, aimed, navEnd, onPressed, onPressing, press as pressRow, walkMove, leaveRow, rowNow, rowDrawable, rowReady, rowTable, useHosted, useRowHold, useRowVerbs, useVerbs } from "./actionRow.js";
import { afterRead, aheadChat, aheadTask, feedTasks, forgetTasks, heldName, heldTask, keepOpen, lookAgain, prefetchTask, recRead, touchTask, warmTasks, watchReads, watchRecs } from "./taskDetail.js";
import { readLists } from "./connectorLists.js";
import { hint as btnHint, howFar, label as btn, liveVerb, verbOfRow } from "./buttons.js";
import { readTurn, toolTarget } from "./assistantStream.js";
import { onLive, taskIdsOf } from "./live.js";
import { TAB, covers, mine, wroteBy } from "./liveSeq.js";
import { fyiHeaders } from "./fyiBatch.js";
import { adviceShown, stripWord } from "./advice.js";
import { Md, looksMd } from "./md.jsx";
import { chatMd, refParts, refNumber } from "./mdText.js";
import { ChannelIcon, MicButton, TaskuaryMark, fmtDateTime, fmtTime12 } from "./ui.jsx";
import { GrowBox } from "./growBox.jsx";
import { ASSISTANT_NAME } from "./kinds.js";
// TASKUARY'S MARK IN THE CHAT (the owner, 2026-09-28: "the taskuary logo is blue and very obvious ... you can change the
// taskuary logo ... at least how it shows in the assistant"): its six-point star drawn in Taskuary's sage, outlined like
// the avatars on its cards - the bright tile repeated on every line shouted over the card it introduced
// the speaker's mark is TASKUARY'S OWN LOGO, never a second drawing of it (the owner, 2026-10-06: "logo should match the
// taskuary one not a different one")
const AssistantMark = () => <TaskuaryMark size={24} />;
// A TASK NAMED IN AN ANSWER IS A LINK THAT OPENS IT (the owner, 2026-10-28: "it should hit the task and it should open ... like hitting a task
// on the work rail"): its ref pressed is a press of its rail row (actions.openRef). A plain line's refs here; a markdown one's in Md (remarkLinked)
const RefLink = ({ refText, onOpen }) => (
  <a href={`#task=${refNumber(refText)}`} className="tq-ref-link" data-tq-task-link={refNumber(refText)}
    onClick={(e) => { e.preventDefault(); onOpen(refNumber(refText)); }}>{refText}</a>);
const withRefs = (p, onOpen) => (onOpen ? refParts(p).map((x, i) => (i % 2 ? <RefLink key={i} refText={x} onOpen={onOpen} /> : x)) : p);
import { ALERT, DIM, FAINT, INK, LEVEL_COLOR, LEVEL_TINT, PRIORITY_COLOR, ROLES } from "./theme.jsx";
import { dangerLine } from "./strangerLine.js";
import { railShort } from "./batchItems.js";
import ProposalCard from "./ProposalCard.jsx";
import { adviceRead, isIdea, overChat, ownPick, tableOf, tableWords } from "./tableState.js";
import { ReportLink } from "./BugReportDialog.jsx";
import { openBugReport, shownError } from "./bugReportOpen.js";
import { AgentSteps } from "./AgentStepRows.jsx";
import { RemindPicker } from "./RemindMe.jsx";
import ContinueBox from "./ContinueBox.jsx";
import { AgentAsk } from "./RunForm.jsx";
import CloseNote from "./CloseNote.jsx";
import { AttachImage, ImageTray, usePromptImages, useSendWhenUp } from "./promptImages.jsx";
import { startsItems } from "./ItemSections.jsx";
import { handToItem } from "./itemHand.js";
import { afterCancel, afterConfirm, afterExecute, holdsProposal, notStarted, proposalSay } from "./proposalCard.js";
import { AGENT_VERBS, LEVEL_META, LEVEL_ROLE, arrivals, isUrgent, asPressed, withOpened, stillLeaving, bandsOf, canAdvance as canWalkOn, cardFor, currentItemFromPile, madeHere, displayRevision, drawOrder, fillCaps, followsItem, foldsAs, inOrder, interactiveCardIndex, drawnKey, tableCardIndex, keysOf, liveBrowseId, pastView, lastActIndex, chipsOf, receiptChips, CAPPED, FLOOR, FOOT_PX, levelLabel, nextMarkerKey, backMarkerKey, tabStop, trimCaps, ROW_PX, railBook, refreshCurrentPresentation, refreshPilePresentation, rowMeta, itemVerbs, tableItemOf, settledHistory, sinceOpener, tableDrawn, walkOf, walkPlace } from "./funnelPile.js";
import { FYI_PAGE, earlyRail, ageHover, subLine, answersTo, awayFromClear, closedElsewhere, coveredByReload, fyiHasRoom, fyiTail, heldSince, latestLine, pileRows, pinOf, rowKeys, sameRow } from "./funnelPile.js";
import { railStatus, rowWhy } from "./railStatus.js";
import { UndoLine } from "./Removed.jsx";
import { StatusLogo } from "./StatusMark.jsx";
import { isCoveragePending } from "./processingAll.js";
import { actReceipt, lineId, lineKeys, mergeDurableTurns, nextBadge, pickLine, placeLine, pressChip, pressLine, pressedNoteOf, pressedOf, unseenAnswers } from "./assistantTurns.js";
import { lightOf, litAfter, litOn, litPick, litPull } from "./assistantLight.js";
import * as pageView from "./pageView.js";
import { firstAppLink, linkName, navBack, navTarget, onStep, openAppLink, recordPlace } from "./appLinks.js";
import { goStraight } from "./SetupWithAi.jsx";
import { BOARD, hashFor, keepsPlace, opensTask } from "./canvasLinks.js";
import { canSend, cannotStart, useCapabilities } from "./capabilities.js";
import { place } from "./words.js";
import { CONNECT_AI, connectAi } from "./ConnectAi.jsx";
// FirstRun, the walk's workspace and the browse cards are drawn after the pile or a click, never on the first frame: out of the entry chunk
const FirstRun = lazyView(() => import("./FirstRun.jsx"));
import SetupSteps from "./SetupSteps.jsx";
import { BriefCard, CardNav, DashboardCard, DayOpener, onYouCount, FyisCard, IdeaCard, MeetingCard, MessageCard, ReplyCard, ReportCard, SetupCard, SourceMark, WalkCard, sourceColor } from "./assistantCards.jsx";
import { summarize } from "./walkSummary.js";
import { refreshToday, useCalendarToday } from "./calendarToday.js";
import { onFirstRun, readFirstRun } from "./firstRunState.js";
import FeedView from "./FeedView.jsx";
import { MORE_PX, SECTION_WORDS, backAt, dueWord, holdsNew, levelOf, linkLets, madeRow, moveGoes, moveQueue, nextBack, placed, pressOnto, pulledRow, readRow, rowOfTask, showsTask, withWalk } from "./funnelPile.js";
import { STAYS, dropHeld, ghostsOf, keepHeld, movedEntry } from "./movedFyi.js";
import { isImportant, urgentMark } from "./priority.js";
import { age, ago, band, bandUntil, plural } from "./timeWords.js";
const GeneralWorkspace = lazyView(loadGeneral);
import CanvasItem, { CANVAS_ITEM_HEIGHT, wordsCap } from "./CanvasItem.jsx";
import { PaneMoves } from "./TaskRow.jsx";
import ActionRow from "./ActionRow.jsx";
import { floorOf, slackFor } from "./inView.js";
const CanvasBrowse = lazyView(() => import("./CanvasBrowse.jsx"));
import { ROADS, roadOfCard } from "./timelineState.js";
import { walkAdvances } from "./walkStep.js";
import { noteWrite } from "./wrote.js";
import { LIT, STEP_SAID, finishLine } from "./connectorStep.js";
import { revealRing } from "./railReveal.js";
import { pressable } from "./pressable.js";
import { coalesce } from "./coalesce.js";
import { takeAsk } from "./askAssistant.js";
import { atChatBottom, leaveAt, openAt } from "./chatStream.js";
import "./assistantView.css";

// Which walk-through this tab was in. Per-browser and deliberately thin - one task id - because the
// walk itself lives on the server: a reload asks the task whether it is still an open set-up before
// showing anything, so a stale key restores nothing.
const WALK_KEY = "taskuary_walk_tid";
const BUSY = "busy";            // surface's word for "another walk move is out" - a close waits for it (leave)
const MINI_KEY = "taskuary_chat_minimized";   // this tab's put-away chat window: {tid, last} (sessionStorage)
const isOpenWalk = (t) => !!t && t.SourceRef === "assistant:setup" && !["done", "dropped"].includes(t.Status);
// markers the server writes on a line that are NOT cards (concierge.SETUP_QUESTIONS): the line is its words
// ...and a line that carries its own words (concierge: a failed act's way on, the already-seen opens): never an item card
const NOTE_KINDS = new Set(["setup_questions", "words"]);
// a line of the CONVERSATION - the owner's, the Assistant's words, a receipt - drawn in the chat window, never on the canvas; a card is the canvas's
const talkLine = (m) => m?.role === "user" || m?.role === "receipt"
  || (m?.role === "assistant" && !m.proposal && (!m.card || NOTE_KINDS.has(m.card.kind)));
// the cards that ARE the item on the table (not the assistant talking: a proposal, setup, the walk, the brief) - drawn edge to edge like the task view
const ITEM_CARDS = new Set(["report", "dashboard", "message", "fyis", "meeting", "idea", "reply"]);

// what a PERSON sent, whatever lane it landed in (funnel.came_in): a slipped follow-up about a mail
// is still mail, and the walk that skipped it said "0 of them are mail" with five in the pipe

// WHAT THE HEADING ALREADY SAID. A row speaks only when its own word ADDS something: "slipped"
// under fyi does, "fyi" under fyi does not (the owner, 2026-09-16: "show emoji if it says
// something besides for what lane it's in"). Compared on the WORD, not the lane, so a kind that
// overrides its lane's word - agentdone, wrapup - is judged on the word it actually shows.
// An agent WORKING says so with the ring spinning round its icon, not a word (the owner, 2026-10-21), and a GOAL says its steps.
const BAND_SAYS = { reports: "report", fyi: "fyi" };
const CIRCLED = "①②③④⑤⑥⑦⑧⑨⑩⑪⑫⑬⑭⑮⑯⑰⑱⑲⑳";   // a ranked row's place in its batch (HEAD_RANGE tops out at 20)
const ROW_H = 33, CUR_H = 57;   // a Timeline row (30px + its 3px gap); the current one opens up to two lines
const BATCH_TAIL = 13;          // the gap a bracket leaves under itself for its own label
// what sits UNDER the bands and still has to fit: the pile's own padding, the cheer line and the
// two quiet notes, and the scroller's bottom padding (funnelPile.FOOT_PX)
const PILE_FOOT = FOOT_PX;
const EMOJI_REPLIES = [
  ["👍", "Sounds good"], ["❤️", "Love it"], ["😂", "Funny"], ["🎉", "Celebrate"],
  ["👏", "Well done"], ["🙏", "Thank you"], ["✅", "Confirmed"], ["👀", "Looking"],
  ["🤔", "Thinking"], ["😕", "Unsure"], ["👎", "No thanks"], ["🔥", "Excellent"],
];
const errText = (e) => {
  const detail = e?.response?.data?.detail || e?.detail;
  if (detail?.code?.startsWith("selection_")) return detail.message || (detail.code === "selection_unavailable"
    ? "Taskuary could not read the list just now. Press Next to try again."
    : detail.retryable === false
    ? "That Next request may already have completed. Review the refreshed conversation before acting again."
    : "Taskuary could not move on just now. Press Next to try again.");
  if (demoNo(e)) DEMO_SAID.add(demoNo(e));
  // a request that never got an answer: axios's "Network Error" and fetch's "Failed to fetch" are no sentence for the owner
  if (!e?.response && (e?.code === "ERR_NETWORK" || /^(Network Error|Failed to fetch|NetworkError|Load failed$)/.test(String(e?.message || ""))))
    return "Taskuary did not answer - try again in a moment.";
  return (typeof detail === "string" ? detail : null) || e?.message || "Taskuary could not answer.";
};
// THE DEMO SAYING NO (U8, 2026-10-17): a refusal is the demo speaking, so it is posted as a plain line of its own - it came in
// red with "Report this bug" under it, as if the app had broken. setErr below routes any sentence in this set to the chat - the set every
// refusal lands in as it is answered (apiError.DEMO_SAID), so a card's own catch passing one on is the demo's line too.
const picksOf = (providers) => (providers || []).map((p) => p.pick).join("|");
// a press the server answered with a reason and no proposal fails as a refused request does: every catch that draws a row's or a card's
// own line (errText, failOf, proposeFailed) reads its `detail`
const refusedPress = (say) => Object.assign(new Error(say || "That did not go through."), { response: { data: { detail: say || "That did not go through." } } });
// what an empty rail offers: the same doors as the welcome block (runChip knows these three)
// NOTHING ON THE TABLE: the bar's one exception to Back and Next (the owner, 2026-11-10: "even these should just be shortcut to new... that's
// it and myabe change my setup. don't like that many buttons") - the sidebar's own New (sideNav), which starts a task, a report or a routine,
// and Change my setup. `bar`: they stand on the bar, where nothing else but the walk does (actionRow.splitRow)
const NEW_DOOR = SIDE_NAV.find((n) => n.key === "new");
const IDLE_CHIPS = [{ verb: "newtask", label: NEW_DOOR.label, hint: NEW_DOOR.hint, bar: true }, { verb: "tour", label: "Change my setup", bar: true }];
const speakOn = () => { try { return localStorage.getItem("taskuary_speak") === "1"; } catch { return false; } };
const speak = (text) => {
  if (!text || typeof window === "undefined" || !window.speechSynthesis) return;
  try { window.speechSynthesis.cancel(); const u = new SpeechSynthesisUtterance(text.replace(/[*_#`>]/g, "")); u.rate = 1.05; window.speechSynthesis.speak(u); } catch { /* no voice on this box */ }
};
// the pile's key for a Timeline row, so any row on the rail can be pulled into the chat - the same
// key the pipe itself carries, so the server puts the same item on the table either way
export const keyForRow = (r) => r.ReviewStatus === "pending" && r.ReviewId ? `review:${r.ReviewId}`
  : r.AgentWaiting && r.TaskId ? `agent:${r.TaskId}` : r.Channel === "report" ? `report:${r.MessageId}` : `msg:${r.MessageId}`;

// THE DAY'S ROOM, HELD (2026-10-20): the meetings, the counts and the since-line land moments after the Walk row draws, and
// each pushed it down under a reaching pointer. While any of them is still loading, the region above the row keeps the height
// it settled at last time at this width - this browser's memory, so a first load has none and draws as before. Settled, the
// region is its own height again, and the page looks exactly as it did.
const DAY_H = "taskuary_day_height_live";
const dayHeights = () => { try { return JSON.parse(window.localStorage.getItem(DAY_H) || "{}") || {}; } catch { return {}; } };
function DayHold({ loading, children }) {
  const ref = useRef(null), today = useCalendarToday(), settled = !loading && !!today && !today.pending;
  useLayoutEffect(() => {
    const el = ref.current, w = () => String(Math.round(el.clientWidth / 10) * 10);
    if (!el) return undefined;
    if (!settled) { const h = dayHeights()[w()]; el.style.minHeight = h ? `${h}px` : ""; return undefined; }
    el.style.minHeight = "";
    const save = () => {
      const { [w()]: _, ...rest } = dayHeights();   // newest last, a handful of widths kept
      try { window.localStorage.setItem(DAY_H, JSON.stringify(Object.fromEntries([...Object.entries(rest).slice(-7), [w(), el.offsetHeight]]))); } catch { /* memory only */ }
    };
    save();
    const ro = new ResizeObserver(save); ro.observe(el);
    return () => ro.disconnect();
  }, [settled]);
  return <div ref={ref} className="tq-day-hold">{children}</div>;
}

// ── the pipe: the top of the rail ────────────────────────────────────────────────────────────
// An assistant that has just woken up says hello like one (the owner, 2026-09-04: "it should be
// good morning/afternoon or whatever it is and should say how can i help").
function TodayActivity({ onReading }) {
  const [data, setData] = useState(null);
  const [failure, setFailure] = useState("");
  const retry = useRef(null);
  useEffect(() => {
    let timer, failures = 0;
    const requests = coalesce(async (signal) => {
      if (signal.aborted || document.hidden) return;
      clearTimeout(timer);
      let delay = 30000;
      try {
        const { data: next } = await api.get("/api/since?live=true", { signal, timeout: 10000 });
        if (signal.aborted) return;
        if (!next?.spend || typeof next.spend !== "object") throw new Error("Missing activity summary");
        const now = new Date();
        setData({ ...next, received: now });
        failures = 0;
        setFailure("");
        onReading(!!next.reading);
        if (next.reading) delay = 4000;
      } catch (error) {
        if (signal.aborted) return;
        delay = Math.min(30000, 2000 * 2 ** Math.min(failures++, 4));
        setData(previous => previous?.received.toDateString() === new Date().toDateString() ? previous : null);
        setFailure(activityError(error));
        onReading(false);
      } finally {
        if (!signal.aborted) timer = setTimeout(read, delay);
      }
    });
    const read = () => requests.run("today");
    retry.current = read;
    const resume = () => { if (!document.hidden) { read(); refreshToday(10000); } };
    const off = onLive(["arrive", "feed-changed", "task-changed"], read, { wait: 500, max: 3000 });
    document.addEventListener("visibilitychange", resume);
    read();
    return () => { retry.current = null; requests.drop(); clearTimeout(timer); off(); document.removeEventListener("visibilitychange", resume); };
  }, [onReading]);
  const warning = failure && <div role="status">
    {failure} {data && `Showing figures from ${data.received.toLocaleTimeString()}. `}
    Retrying automatically. <button type="button" onClick={() => retry.current?.()}>Retry now</button>
  </div>;
  if (failure && !data) return <div className="tq-day-pane">{warning}</div>;
  const { api: apiCost, hipaa } = todaySpend(data || {});
  const { counts, models, modelCount, groups, total } = dailyUsage(data || {});
  const num = n => n.toLocaleString("en-US");
  const hours = data?.tokens_by_start_hour || [];
  const peak = Math.max(1, ...hours);
  const icons = [MailOutlineRounded, TaskAltRounded, AssessmentOutlined, DataUsageRounded];
  return <section className="tq-day-pane tq-activity" aria-label="Today's activity" data-tq-activity="">
    <div className="tq-day-h">Today so far</div>
    {warning}
    <div className="tq-totals">
      {[["Messages in", data?.mail], ["Tasks closed", data?.closed], ["Reports run", data?.reports],
        ["AI tokens", data ? (data.usage_models && (total || !counts.missing) ? num(total) : "Unknown") : null]].map(([label, value], i) => {
        const Icon = icons[i];
        return <div key={label}><Icon aria-hidden="true" /><span>{label}</span><b>{value ?? "..."}</b></div>;
      })}
    </div>
    {hipaa.total > 0 && !groups.some(group => group.basis === "hipaa") &&
      <div>HIPAA AI &middot; gateway reported <strong>{hipaa.display}</strong></div>}
    {apiCost.total > 0 && !groups.some(group => group.basis === "api") &&
      <div>{apiCost.label} <strong>{apiCost.display}</strong></div>}
    {!!models.length && <details className="tq-token-detail">
      <summary>
        <span className="tq-token-sources">
          {groups.map(({ basis, label, tokens }) => <span key={basis}>
            {label} <strong>{num(tokens)}</strong> tokens
            {basis === "api" && <> &middot; <strong>{apiCost.display}</strong> {data.estimated ? "estimated" : "spent"}</>}
            {basis === "hipaa" && hipaa.total > 0 && <> &middot; <strong>{hipaa.display}</strong> reported</>}
          </span>)}
        </span>
        {!!hours.length && <span className="tq-hourly" aria-label="Tokens by run start hour">
          {hours.map((n, hour) => <i key={hour} title={`${hour}:00 / ${num(n)} tokens`}
            style={{ height: Math.max(2, 34 * n / peak), opacity: n ? 1 : 0.24 }} />)}
        </span>}
        <span className="tq-token-toggle">{modelCount ? modelCount + (modelCount === 1 ? " model" : " models") : "By model"}</span>
      </summary>
      <div className="tq-token-counts">
        <span>Input tokens<b>{num(counts.input)}</b></span>
        <span>Output tokens<b>{num(counts.output)}</b></span>
        <span>Cached input<b>{counts.input ? (100 * counts.cached / counts.input).toFixed(1) + "%" : "n/a"}</b></span>
      </div>
      {groups.filter(group => group.parts.length).map(({ basis, label, tokens, parts }) =>
        <div className="tq-spend" key={basis}>
          <strong>{label} tokens by activity</strong>
        <div className="tq-spend-bar" aria-hidden="true">{parts.map(([who, n]) =>
          <i key={who} data-who={who} style={{ flex: n / tokens }} />)}</div>
        <div className="tq-spend-key">{parts.map(([who, n]) =>
          <span key={who}><i data-who={who} />{who === "Tasks" ? "Task agents" : who} <strong>{num(n)}</strong></span>)}</div>
        </div>)}
      <small>Input includes {num(counts.cached)} cache reads{counts.writes > 0 && ` and ${num(counts.writes)} recorded cache writes`}. </small>
      {hours.length > 0 && <small> Bars group input and output by run start hour, midnight to 11 PM.</small>}
      {models.map((row, i) => <div className="tq-token-model" key={i}>
        <div><strong>{row.model || row.requested || "Unknown model"}</strong>
          {row.requested && !row.model && " (requested only)"}
          {row.requested && row.model && row.model !== row.requested && <strong> (requested {row.requested})</strong>}
          {" "}&middot; {{ api: "API", plan: "Subscription", hipaa: "HIPAA AI", local: "Local" }[row.basis]}
        </div>
        <span>{num(row.input)} in &middot; {num(row.output)} out &middot; {num(row.cached)} cached</span>
      </div>)}
    </details>}
    {(counts.missing > 0 || apiCost.missing > 0) && <small aria-live="polite">
      {counts.missing > 0 && `Missing token counts for ${num(counts.missing)} ${counts.missing === 1 ? "record" : "records"}. `}
      {apiCost.missing > 0 && `${num(apiCost.missing)} API ${apiCost.missing === 1 ? "record" : "records"} excluded from cost.`}
    </small>}
  </section>;
}

// The one hook React runs BEFORE it changes the page (getSnapshotBeforeUpdate, class components only): Pile reads where its rows are
// drawn there, so a glide that changes course starts from that frame - after the change a row React moved has lost it
class BeforeCommit extends React.Component {
  getSnapshotBeforeUpdate() { this.props.take(); return null; }
  componentDidUpdate() {}
  render() { return null; }
}

function Pile({ pile, current, onPull, error, onRetry, onSection, onCurrent, onMoreFyi, settingUp = false, noAi = false, coming = false, moved = {}, presses = 0 }) {
  const items = pile?.items || [];
  const sendCaps = useCapabilities();       // a draft its channel cannot send wears "draft to copy", never the flag (railStatus)
  // a row draws again when a read says its task's one status anew (railStatus.statusOf, newest by its rev)
  const [, reread] = useState(0);
  useEffect(() => watchReads(() => reread((n) => n + 1)), []);
  useLayoutEffect(() => watchActivity(() => reread((n) => n + 1)), []);
  // the plain FYI the page has not asked for whole yet (funnel.page_fyi): counted with their band, drawn when it is opened
  const tail = fyiTail(pile).length;
  // A full account can return dozens of canonical rows together. Painting that entire stack in
  // one React commit leaves the rail blank until the browser has laid out every card. On the
  // first successful load, put the first row down immediately and admit a small batch per
  // animation frame. One row per frame made a 507-row account take at least 8.5 seconds even
  // before layout; batching keeps progressive paint without making the inventory the timer.
  // ...AND ONCE IN, EVERY ROW IS DRAWN (`revealed` Infinity), however many the rail holds a render later: a count held the rows the rail had
  // at its read, and the row of the task he picked in Search (withOpened: one more row, the same rail) was cut off until the next rail read
  // drew it - the task on screen at the click, its row 1.7 s after (the owner, 2026-12-11: "it takes a long time ... to show up on the rail")
  const firstLoad = useRef(null);
  const [revealed, setRevealed] = useState(1);
  useEffect(() => {
    if (!pile) return undefined;
    const revision = displayRevision(pile) || "loaded";
    if (firstLoad.current !== null) {
      firstLoad.current = revision;
      setRevealed(Infinity);
      return undefined;
    }
    firstLoad.current = revision;
    setRevealed(items.length <= 1 ? Infinity : 1);
    if (items.length <= 1) return undefined;
    let frame = 0;
    const addBatch = () => {
      setRevealed((count) => {
        const next = count + 24;
        if (next < items.length) { frame = requestAnimationFrame(addBatch); return next; }
        return Infinity;
      });
    };
    frame = requestAnimationFrame(addBatch);
    return () => cancelAnimationFrame(frame);
  }, [displayRevision(pile)]);                                     // eslint-disable-line react-hooks/exhaustive-deps
  // SHOULD BE A TASK KEEPS THE FYI WHERE IT WAS (movedFyi.js): its row stays in FYI, wearing where it went (a report's moves to Tasks), and the
  // task's own row under Tasks is its twin - the kept row speaks for the table (its ring, its batch), the twin is a plain row of Tasks
  const ghosts = ghostsOf(moved), movedKeys = new Set(ghosts.map((g) => g.key));
  const twin = (i) => !i.moved && movedKeys.has(i.key);
  const stillFyi = new Set(items.filter((i) => movedKeys.has(i.key) && STAYS.has(levelOf(i))).map((i) => i.key));
  const visibleItems = items.slice(0, revealed).map((i) => (stillFyi.has(i.key) ? ghosts.find((g) => g.key === i.key) : i));
  // WHAT IS ON THE TABLE STAYS WHERE IT IS. The current item used to be lifted out of the pile and
  // redrawn at the top of one flat stack. The rail is grouped by category now, so hoisting would
  // tear a row out of its band on every Next - and an fyi BATCH would tear out ten. Nothing is
  // reordered: the row wears the ring where it already sits, and a batch draws ONE bracket around
  // all of its members (the owner, 2026-09-16: "when the fyi is showing in assistant the work
  // timeline should highlight all 4 or 10 ... now i think it condenses"). Every row's `top` is
  // still computed by the same running sum, so the glide the pile has always had is untouched.
  const batch = current?.kind === "fyis" ? current : null;
  // `members` is the server's word for them; `items` is the same list as cards, and is what an
  // older server sends - read either, so the bracket cannot go missing on a version skew.
  const batchKeys = new Set(batch ? (batch.members || (batch.items || []).map((i) => i.key)) : []);
  // ...the rail's own row for it, by key or alias (sameRow): a report that re-ran on the table is that row, not a second one pulled in
  const curKey = current && !batch ? (visibleItems.find((i) => i.key === current.key) || visibleItems.find((i) => sameRow(i, current)))?.key || current.key : null;
  // a task named in the chat is on the table without being in the pile: it joins its own band
  const known = curKey && visibleItems.some((i) => i.key === curKey);
  // SHOWN IS READ, so the moment a batch goes up its rows leave the pile - and the rail had
  // nothing left to ring. While the batch is ON THE TABLE its entries are put back, in their own
  // band, so you can see the four things being talked about instead of watching them disappear.
  const have = new Set(visibleItems.map((i) => i.key));
  const onTable = batch ? (batch.items || []).filter((i) => i.key && !have.has(i.key) && !movedKeys.has(i.key)) : [];
  // the card on the table lends the row its words; WHERE the row sits is the rail's (placed) - its older lane drew a
  // working agent under Your task until the next chat read refreshed it (the owner, 2026-09-28). A row from outside the pile takes
  // its place in the order (inOrder), never the top of its section.
  const drawn = inOrder(drawOrder(visibleItems).map((i) => (i.key === curKey && !i.moved ? { ...placed(i, current), key: i.key } : i)),
    [...(curKey && !known ? [pulledRow(current)].filter(Boolean) : []), ...onTable, ...ghosts.filter((g) => !stillFyi.has(g.key))]);
  const ringed = (i) => i.key === curKey && !twin(i), batched = (i) => batchKeys.has(i.key) && !twin(i);
  const prev = useRef(null);
  const [landing, setLanding] = useState(new Set());
  // ...and only into a rail that had rows: after an empty one (a read that failed, a first sync) every row would fall at once, the
  // whole band squeezed above the pipe and drawn over itself on the way down (G8)
  // ...and never a row this rail has drawn before: a report put on the list leaves the rail and comes back a read later as its task, and it
  // fell in from above the pipe across every row of Tasks (the dead-end walk's SWAP, 2026-10-25) - it comes back in its slot
  const ever = useRef(new Set());
  const arrivalsOf = (was) => (was?.size ? new Set([...arrivals(was, items)].filter((k) => !ever.current.has(k))) : new Set());
  useEffect(() => {
    const fresh = arrivalsOf(prev.current);
    prev.current = keysOf(items);
    for (const k of prev.current) ever.current.add(k);
    if (!fresh.size) return undefined;
    setLanding(fresh);
    const t = setTimeout(() => setLanding(new Set()), 40);       // one frame above the pipe, then it falls to its slot
    return () => clearTimeout(t);
  }, [displayRevision(pile)]);                                     // eslint-disable-line react-hooks/exhaustive-deps
  // ...and above it from its FIRST frame (G8): the mark above is set after that frame is painted, and the arrival was drawn once in its
  // slot, over the row still gliding out of it. Until the effect has run, the rows this pile adds are told apart here.
  const arriving = arrivalsOf(prev.current);
  // ...but never the row on the table: Put it on my list settles the report and brings it back a read later as the task it now is, and it
  // fell in from above the pipe across the rows of Tasks while the canvas already showed it (the dead-end walk's SWAP, 2026-10-25). Like an
  // entering row, the ring lands with its card, in its slot
  // ...AND IT COMES IN AT ITS OWN SLOT (the rail walk, 2026-11-12): rows are in arrival order, so a new one belongs at the foot of its band,
  // and falling from above the band it slid down across every row over it, drawn on each for ~0.5 s. Now it stands unseen in its slot
  // (`landing`) and comes in once the rows under it have glided clear (`entering`), as a row joining a band does
  const falls = (k) => k !== curKey && (landing.has(k) || arriving.has(k));
  // The NEXT ring has to be what the Next button will actually bring up. The server skips what an
  // agent has in hand and what this walk already showed (funnel.next_item); the marker did not, so a
  // coding agent parked on a question wore NEXT while two fyi about lunch came out instead (2026-09-03).
  // New servers capture the selection from the same snapshot as this pile. FYI batches have a
  // composite selected key, so their first ordered member wears the visible NEXT marker.
  const nextKey = nextMarkerKey(pile);
  // ...and its task is read ahead first, so Next opens it whole (taskDetail.js, G8), then every row's behind it, in the rail's order: a row
  // pressed draws from what is held (taskDetail.warmTasks) - one road, once what the screen itself asked is back
  // ...AND THE ROW BACK BRINGS, second (walk.above; the owner, 2026-12-10: "next and back buttons on tasks still takes a good 5 seconds"): its
  // chat is in hand at the press too, whatever its place on the rail
  const nextTid = items.find((i) => i.key === nextKey)?.tid || 0, backTid = items.find((i) => i.key === backMarkerKey(pile))?.tid || 0;
  useEffect(() => { warmTasks([nextTid, backTid, ...items.filter((i) => !i.settling).map((i) => i.tid)]); }, [nextTid, backTid, displayRevision(pile)]);   // eslint-disable-line react-hooks/exhaustive-deps

  // ── the ranked tail, when a connector is in bulk mode ───────────────────────────────────────
  // The server says WHICH row wears the pill and how many wait behind it; on an install that ranks
  // nothing it says null, and every line below is dead. An owner who takes one item at a time never
  // sees any of this (the owner, 2026-09-18: "i should not see it since i process each by itself").
  // ONE PER RANKED INPUT: each has its own queue, its own batch size and its own count, so each
  // wears its own pill under its own last row. An install that ranks nothing gets an empty list and
  // every line below is dead.
  const markers = pile?.more_markers || [];
  const byKey = useMemo(() => Object.fromEntries(markers.map((m) => [m.key, m])), [markers]);
  // BULK PROCESSING: a ranked row's place in its batch, circled (the owner, 2026-09-28: "we should write numbers on it
  // like circle 1 rank") - in the order the batch let them in, which is rank order (rank.rank_numbers)
  const rankNo = pile?.rank_numbers || {};
  // a BATCH row: how far it got, in words and as one bar segment per item (batch.py / batchItems.js)
  const batchNo = pile?.batch_progress || {};
  const [openChannel, setOpenChannel] = useState("");
  const [waiting, setWaiting] = useState(null);
  useEffect(() => {
    if (!openChannel) return;
    let alive = true;
    api.get("/api/funnel/waiting").then(({ data }) => { if (alive) setWaiting(data); }).catch(() => {});
    return () => { alive = false; };
  }, [openChannel]);
  useEffect(() => { if (!markers.length) setOpenChannel(""); }, [markers.length]);

  // ── how much of each band fits ──────────────────────────────────────────────────────────────
  // tasks draw in full; reports and fyi divide what is left of the
  // rail's height, floor of two (funnelPile.fillCaps). It is MEASURED from the scroller, so the
  // answer follows the window instead of being a number somebody picked.
  // PASSED means you moved ON from it: the card on the table has been shown (the walk marks it at once)
  // but you are still on it, so it keeps its band until Next takes you past it (the owner, 2026-09-23:
  // "it started in your task and moved to passed without touching anything")
  const atTable = (i) => !!current && (i.key === current.key || (current.aliases || []).includes(i.key) || (i.aliases || []).includes(current.key));
  // ...and the row on the table stays in the band it was clicked in (2026-10-19 UI walk): a For later row clicked was taken up by the
  // server (no longer put down) and jumped to Tasks under the pointer. It moves when the owner moves on, never while they look.
  const lastLevel = useRef({}), pin = useRef(null);
  const tableRow = current ? drawn.find((i) => !i.moved && atTable(i)) : null;
  // ...and until they press a move on it: the row then goes where that move put it (funnelPile.pinOf)
  pin.current = pinOf(pin.current, tableRow && !movedKeys.has(tableRow.key) ? tableRow : null, lastLevel.current, presses);
  const bands = bandsOf(drawn.map((i) => (i.surfaced && atTable(i) ? { ...i, surfaced: false } : i)), pin.current);
  lastLevel.current = Object.fromEntries(bands.flatMap((b) => b.items.filter((i) => !i.moved).map((i) => [i.key, b.level])));
  // the FYI band is costed whole: its "N more fyi" stays while any of it is not here (fillCaps reads `total`)
  if (tail) for (const b of bands) if (b.level === "fyi") b.total = b.items.length + tail;
  // how close to empty, once that is worth saying (the owner asked for it at "halfway down the
  // funnel", so from fifteen: the count is the encouragement - no header, no total)
  // ...and it is THE HEADINGS ADDED UP, the table's rows with them until they are put down (funnelPile.awayFromClear)
  const left = awayFromClear(bands, tail);
  // ...in ONE phrase, whatever the count (the product audit, 2026-11-08: "2 to go, then you're clear" one moment, "8 away from clear" the next)
  const cheer = !left || left > 15 ? "" : left === 1 ? "1 to go, then you're clear." : `${left} to go, then you're clear.`;
  const sig = bands.map((b) => `${b.level}:${b.items.length}`).join(",");
  const wrapRef = useRef(null);
  // what is on the table is ringed WHERE THE OWNER CAN SEE IT (railReveal.js): once per change, after the rows' .55s glide
  const tableKey = current?.key || null;
  useEffect(() => {
    if (!tableKey) return undefined;
    const t = setTimeout(() => revealRing(wrapRef.current), 620);
    return () => clearTimeout(t);
  }, [tableKey]);
  const [room, setRoom] = useState(0);
  useLayoutEffect(() => {
    const el = wrapRef.current;
    const scroller = el?.closest("[data-tq-rail]");
    if (!el || !scroller) return undefined;
    // only the SCROLLER is observed. Watching the pile too would be a feedback loop, because the
    // pile's own height is the thing this measurement decides.
    // ...where the pile STARTS in the scroller's content, however far it is scrolled: read against the scroller's own top, a rail
    // scrolled down (the ring revealed below the fold) measured a room the height of the scroll larger than it had
    const measure = () => {
      const top = el.getBoundingClientRect().top - scroller.getBoundingClientRect().top + scroller.scrollTop;
      const next = Math.max(0, scroller.clientHeight - top - PILE_FOOT);
      setRoom((was) => (Math.abs(was - next) > 4 ? next : was));
    };
    measure();
    if (typeof ResizeObserver === "undefined") return undefined;
    // ...and again when what sits ABOVE the pile comes, goes or changes height ("Removed <title> - Undo", UndoLine): the scroller keeps
    // its size, so the room measured with the line there stayed after it was dismissed, and the reverse - rows held back under an empty rail
    const ro = new ResizeObserver(measure);
    const watch = () => { ro.disconnect(); ro.observe(scroller); for (let s = el.previousElementSibling; s; s = s.previousElementSibling) ro.observe(s); measure(); };
    watch();
    const mo = typeof MutationObserver === "undefined" ? null : new MutationObserver(watch);
    mo?.observe(scroller, { childList: true });
    return () => { ro.disconnect(); mo?.disconnect(); };
  }, [sig]);
  const [opened, setOpened] = useState(() => new Set());        // bands the owner opened by hand
  // ...and an OPEN fyi band asks for its next page as its "N more fyi" scrolls into view - more as the owner scrolls
  const moreRef = useRef(null);
  const fyiOpen = opened.has("fyi") && tail > 0;
  useEffect(() => {
    const el = moreRef.current;
    if (!fyiOpen || !el || typeof IntersectionObserver === "undefined") return undefined;
    const io = new IntersectionObserver((seen) => { if (seen.some((e) => e.isIntersecting)) onMoreFyi?.(); },
      { root: el.closest("[data-tq-rail]"), rootMargin: "0px 0px 200px 0px" });
    io.observe(el);
    return () => io.disconnect();
  }, [fyiOpen, displayRevision(pile)]);                           // eslint-disable-line react-hooks/exhaustive-deps
  // WHAT THE ESTIMATE MISSED. fillCaps costs what it expects the browser to paint; this is the
  // overflow it actually painted, measured once per change and given back in rows. Bounded by the
  // guard below so a band that cannot shrink any further can never spin.
  // ...and it is given back when the room changes, and when the rail it was taken for has room again: a trim taken in one moment's
  // overflow (a shorter window, a line above the pile) stayed until a band's count changed, so a tall rail kept "9 more fyi" over an
  // empty half (the owner, 2026-10-26). Given back once per change, never right after it was taken, so the two can never take turns.
  const [trim, setTrim] = useState(0), grew = useRef(false);
  useLayoutEffect(() => { setTrim(0); grew.current = false; }, [sig, room]);
  // the row on the table is 24px taller than the rest, and it is drawn inside one of these bands
  const base = fillCaps(room - (curKey ? CUR_H - ROW_H : 0), bands);
  // how many rows the capped bands could still give back before they are at their floor. Past that
  // the rail genuinely does not fit and scrolls: tasks are never trimmed.
  const headroom = CAPPED.reduce((n, level) => n + Math.max(0, (base[level] ?? 0) - FLOOR), 0);
  const caps = trimCaps(base, bands, trim);
  // ...and FYI FILLS THE ROOM like reports do (the owner, 2026-11-09: "why is this not unfurling if there is space until the bottom??"): a
  // fixed 6/4 by window height (2026-11-02, "leave it for now") drew 6 rows, "14 more fyi" and half a rail of nothing. Only what does not fit waits
  // ...and the FYI band asks for its next page while the rail has room for it (fyiHasRoom), not only once it is opened by hand - once
  // per count it has, so a page that brings nothing new is never asked for again
  const fyiHave = bands.find((b) => b.level === "fyi")?.items.length ?? 0, fyiAsked = useRef(-1);
  const fyiFills = !!tail && !trim && fyiHasRoom(room - (curKey ? CUR_H - ROW_H : 0), bands);
  useEffect(() => { if (fyiFills && fyiAsked.current !== fyiHave) { fyiAsked.current = fyiHave; onMoreFyi?.(); } }, [fyiFills, fyiHave]);   // eslint-disable-line react-hooks/exhaustive-deps
  // what a band draws: its cap's worth, and whatever is on the table wherever in the band it sits
  const shownIn = (level, rows) => { const cap = opened.has(level) ? rows.length : (caps[level] ?? rows.length);
    return rows.filter((i, n) => n < cap || ringed(i) || batched(i)); };
  // THE RAIL IS ONE TAB STOP (owner-approved, 2026-10-20): a listbox with a roving tabindex - Tab lands on the row on the table (else
  // the first), Up/Down move the focus ring, Enter opens the row as a click does, Escape gives focus back to where it came from
  const [kbdKey, setKbdKey] = useState(null);
  // ...and the stop goes with the table: a row picked by keyboard, then a mouse Next, left the tab stop on the row the walk had left, so Tab
  // back in and Enter put it on the table again (the 2026-10-25 sweep)
  useEffect(() => { setKbdKey(null); }, [current?.key]);
  const kbdBack = useRef(null);
  const stops = bands.flatMap(({ level, items: rows }) => shownIn(level, rows)).filter((i) => !i.settling).map((i) => i.key);
  const tabKey = tabStop(stops, kbdKey, curKey);
  const railKey = (e) => {
    const all = [...(wrapRef.current?.querySelectorAll('.card[role="option"]:not([aria-disabled="true"])') || [])], at = all.indexOf(document.activeElement);
    if (at < 0 || !["ArrowDown", "ArrowUp", "Enter", "Escape"].includes(e.key)) return;
    e.preventDefault();
    if (e.key === "Enter") { all[at].click(); return; }
    if (e.key === "Escape") { const b = kbdBack.current; kbdBack.current = null; if (b?.isConnected) b.focus(); else all[at].blur(); return; }
    const to = all[Math.max(0, Math.min(all.length - 1, at + (e.key === "ArrowDown" ? 1 : -1)))];
    setKbdKey(to.closest("[data-tq-key]")?.dataset.tqKey || null); to.focus();
  };
  // A ROW THAT JOINS A BAND WAITS FOR THE GLIDE (G8): a row moving in - passed into For later, a slot freed under a cap - was drawn in
  // its slot at once, under the rows still gliding out of it, for ten-odd frames. It comes in once the others have moved. Not on the
  // first draw, and not a row falling in from above the pipe (`landing`), which has its own way in.
  // ...nor the row on the table: the ring lands with its card, in the same frame
  // ...and a row this rail drew before that COMES BACK waits too: it does not fall from above the pipe (`ever`), and it was not in the last
  // pile, so it was drawn in its slot at once while the rows under it glided down out of it - a task closed behind its card put its row
  // back at the top of its band, two rows on one spot for ~15 frames (the dead-end walk's SWAP, faults closed, 2026-10-27)
  const placedNow = useRef([]), placedBefore = useRef(null), enterTimer = useRef(0);
  placedNow.current = [];
  const [entering, setEntering] = useState(() => new Set());
  useLayoutEffect(() => {
    const now = placedNow.current, was = placedBefore.current, inPile = prev.current;
    placedBefore.current = new Set(now);
    const fresh = was ? now.filter((lk) => !was.has(lk)).map((lk) => lk.slice(lk.indexOf(" ") + 1)).filter((k) => k !== curKey && (inPile?.has(k) || ever.current.has(k) || falls(k))) : [];
    if (!fresh.length) return;
    setEntering(new Set(fresh));
    clearTimeout(enterTimer.current); enterTimer.current = setTimeout(() => setEntering(new Set()), 700);
  });
  useEffect(() => () => { clearTimeout(enterTimer.current); }, []);
  // ...AND A ROW REORDERED IN ITS BAND GLIDES TOO: React moves its node in the page to keep the order, and a moved node starts
  // from its new place with no transition - the row put on the table jumped to its slot, full height, over rows still gliding
  // past it (a rail click: 15 frames of rows drawn on each other). Such a row is sent back to where it was drawn and let go from there.
  // ...AND A GLIDE THAT CHANGES COURSE RESTARTS EVERY ROW TOGETHER. A close rings the next row at once (drawn ahead) and the pile's
  // answer lands mid-glide with the closed row gone: the rows whose top changed again began a fresh .55s glide from where they were,
  // while the ringed row's height kept its old one - it grew into the row under it (CI's slow runner, SWAP: 3-6px for a few frames).
  // So on any change of course every row starts again from where it is drawn now, top and height, on the one curve: the drawn frame
  // has no overlap and neither has the end, and one curve over one time never makes one in between.
  // WHERE IT IS DRAWN is read before React changes the page (BeforeCommit). Read after, a row React moved had lost its glide, and it
  // was sent back to where it was last GOING, not where it was: a send moves the row on the table inside its band (the walk's faults
  // pass: 0 -> 99), and when that lands while a glide still runs - CI's slow runner - the row restarted off its drawn place, over the
  // row under it (SWAP, faults unknown, 2026-10-21).
  const rested = useRef(new Map()), restNow = useRef(new Map()), drawnAt = useRef(null);
  restNow.current = new Map();
  const takeDrawn = () => {
    const was = rested.current, now = restNow.current;
    drawnAt.current = null;
    if (!was.size || (now.size === was.size && [...now].every(([k, n]) => was.get(k)?.top === n.top && was.get(k)?.h === n.h))) return;
    drawnAt.current = new Map();
    for (const el of wrapRef.current?.querySelectorAll(".tq-pile-row[data-tq-key]") || []) {
      const cs = getComputedStyle(el);
      drawnAt.current.set(`${el.closest("[data-tq-run]")?.dataset.tqRun} ${el.dataset.tqKey}`, [parseFloat(cs.top), parseFloat(cs.height)]);
    }
  };
  useLayoutEffect(() => {
    const was = rested.current, now = new Map(), drawn = drawnAt.current;
    drawnAt.current = null;
    const els = [...(wrapRef.current?.querySelectorAll(".tq-pile-row[data-tq-key]") || [])].filter((el) => !el.classList.contains("landing"));
    for (const el of els) {
      const k = `${el.closest("[data-tq-run]")?.dataset.tqRun} ${el.dataset.tqKey}`;
      now.set(k, { el, top: parseFloat(el.style.top) || 0, h: (el.classList.contains("current") ? CUR_H : ROW_H) - 3 });   // its rest: less the 3px gap
    }
    rested.current = new Map([...now].map(([k, { top, h }]) => [k, { top, h }]));
    const moved = [...now].some(([k, n]) => !was.has(k) || was.get(k).top !== n.top || was.get(k).h !== n.h) || was.size !== now.size;
    if (!moved || !was.size) return;
    // read every row first, then write: one frame's values for all of them - as drawn before the change, or, new here, where it lands
    const from = [...now].map(([k, { el }]) => {
      const d = was.has(k) && drawn?.get(k);
      if (d) return [el, ...d];
      const cs = getComputedStyle(el);
      return [el, parseFloat(cs.top), parseFloat(cs.height)];
    });
    // ...and a row still coming in (`entering`) waits for THIS glide, not the one it came in on: a second read landing mid-glide (the pile
    // read once, then the rail's own) restarted every row while its .42 s wait ran on, and it showed 8-17px short of its slot, under the
    // ring growing over it (the dead-end walk's SWAP, cards fold, 2026-10-27)
    const back = [...now.values()].map(({ el }) => el).filter((el) => el.classList.contains("entering"));
    for (const el of back) el.style.animation = "none";
    for (const [el, top, h] of from) { el.style.transitionProperty = "opacity, transform"; el.style.top = `${top}px`; el.style.height = `${h}px`; }
    void wrapRef.current.offsetHeight;                         // that frame is the start; then the glide runs from it, for every row at once
    for (const { el, top } of now.values()) { el.style.transitionProperty = ""; el.style.top = `${top}px`; el.style.height = ""; }
    for (const el of back) el.style.animation = "";
    if (back.length) { clearTimeout(enterTimer.current); enterTimer.current = setTimeout(() => setEntering(new Set()), 700); }
  });
  useLayoutEffect(() => {
    const el = wrapRef.current;
    const scroller = el?.closest("[data-tq-rail]");
    if (!el || !scroller) return;
    const over = scroller.scrollHeight - scroller.clientHeight;
    if (over > 4 && trim < headroom) { grew.current = true; setTrim((was) => Math.min(headroom, was + Math.ceil(over / ROW_PX))); return; }
    if (over > 0 || !trim || grew.current) return;
    const box = scroller.getBoundingClientRect(), end = el.getBoundingClientRect().bottom - box.top + scroller.scrollTop;
    const free = Math.floor((scroller.clientHeight - (parseFloat(getComputedStyle(scroller).paddingBottom) || 0) - end) / ROW_PX);
    if (free > 0) setTrim((was) => Math.max(0, was - free));
  });

  // ...the rows it drew last time, so reaching clear in front of the owner plays its burst once (AllDone) - null until the pile has loaded,
  // so a reload onto a clear rail stays quiet
  const lastN = useRef(null), burst = !!pile && burstsNow(lastN.current, drawn.length);
  useEffect(() => { if (pile) lastN.current = drawn.length; }, [pile, drawn.length]);

  return (
    <div className="tq-pile" data-tq-keep ref={wrapRef} role="listbox" aria-label="Your list" onKeyDown={railKey} data-tq-left={left}
      onFocus={(e) => { if (!wrapRef.current?.contains(e.relatedTarget)) kbdBack.current = e.relatedTarget || null; }}>
      <BeforeCommit take={takeDrawn} />
      {!pile ? (error ? (
        /* A LOAD THAT FAILED IS NOT A LOAD IN PROGRESS. This spun on "Loading timeline" for as long
           as the tab stayed open while the server had answered 500 twenty minutes earlier - and the
           owner, on a fresh install on another machine, had nothing to read anywhere (2026-09-22). */
        <div className="tq-pile-empty" role="alert">
          <span className="mark">!</span><b>The timeline did not load</b>{error}
          <button type="button" className="tq-pile-retry" onClick={() => onRetry?.()}>{btn("try_again")}</button>
        </div>
      ) : (
        <div className="tq-pile-empty" role="status"><CircularProgress size={18} /><b>Loading timeline</b>Reading what arrived and what still needs you.</div>
      )
      ) : !drawn.length && settingUp ? (
        // a first run has nothing here because nothing is CONNECTED yet - "All done" read as finished (fresh-install shot, 2026-10-14)
        // ...and says what is next in the first run's own words (firstrun.state's `todo`), not a step count of its own (2026-10-15)
        <div className="tq-pile-empty" data-tq-pile-setup=""><b>Your work shows up here</b>Setup: {settingUp}. What comes in is then sorted into this list.</div>
      ) : !drawn.length && noAi ? (
        // NOTHING COULD BE JUDGED, so nothing is "done" (owner-approved, 2026-10-21): with no AI connected, setup put away, the rail said
        // "All done - nothing is waiting on you" over a day in which nothing that arrives can be read or sorted
        <div className="tq-pile-empty" data-tq-pile-no-ai=""><b>Nothing can be sorted yet</b>No AI is connected, so what comes in cannot be read and sorted into this list.
          <button type="button" className="tq-pile-retry" data-tq-connect-ai="" onClick={connectAi}>{CONNECT_AI}</button>
        </div>
      ) : !drawn.length ? (
        <AllDone burst={burst}><span className="mark">✓</span><b>All done</b>Nothing is waiting on you. New things land here as they arrive, and Taskuary speaks up.</AllDone>
      ) : bands.map(({ level, items: rows }) => {
        const open = opened.has(level);
        const extra = level === "fyi" ? tail : 0;           // the band's rows not here yet - counted, never dropped
        // only the bands the rail is allowed to cap can be folded; tasks are never hidden, so a
        // chevron on them would offer nothing
        const folds = CAPPED.includes(level) && rows.length > FLOOR;
        // what is on the table is never capped away, wherever in its band it sits
        const shown = shownIn(level, rows);
        const hidden = rows.length - shown.length + extra;
        let stackHeight = 0;
        // BULK PROCESSING: the "250 more" pill hangs off the LAST ranked row, where reading stopped -
        // not off the band, which is what the fyi pill means. It takes real height, so the rows under
        // it move down by exactly that and the stack still measures true.
        const moreTops = [];
        let wasInBatch = false;
        const positioned = shown.map((item) => {
          // ...and the ROW AFTER the bracket steps down by the height of the bracket's own label, so
          // "4 fyi" hangs in a gap instead of being printed across the next fyi's
          // subject (the owner, 2026-09-22). One gap, once, while a batch is up: no row is reordered
          // and nothing above it moves, which is what "the row wears the ring where it sits" protects.
          const inBatch = batched(item);
          // ...and when the batch OPENS the band there is nowhere above it for the bracket's own
          // edge to go: the stack starts flush under the sticky heading. Four pixels here put the
          // ring around the first card instead of along its top border.
          if (inBatch && !wasInBatch && stackHeight === 0) stackHeight += 4;
          if (wasInBatch && !inBatch) stackHeight += BATCH_TAIL;
          wasInBatch = inBatch;
          const top = stackHeight;
          stackHeight += ringed(item) ? CUR_H : ROW_H;
          if (byKey[item.key]) { moreTops.push({ top: stackHeight, mark: byKey[item.key] }); stackHeight += MORE_PX; }
          placedNow.current.push(`${level} ${item.key}`);
          if (!falls(item.key)) restNow.current.set(`${level} ${item.key}`, { top, h: (ringed(item) ? CUR_H : ROW_H) - 3 });
          return { item, top };
        });
        // the bracket spans its members where they already are: it adds no height and moves no row
        const mem = positioned.filter(({ item }) => batched(item));
        if (mem.length && wasInBatch) stackHeight += BATCH_TAIL;      // ...the batch ends the band
        // Its bottom edge is where it always was; its TOP is clamped into the stack. Four pixels of
        // breathing room above the first member is four pixels UNDER the band heading, which is
        // sticky, opaque and painted above it - so the bracket's top edge and both its corners
        // simply were not there, and the group read as a row with its top cut off (2026-09-22).
        const bracket = mem.length
          ? { top: Math.max(0, mem[0].top - 4),
              height: mem[mem.length - 1].top + ROW_H + 1 - Math.max(0, mem[0].top - 4) } : null;
        return (
          <div className="tq-pile-band" key={level} data-tq-run={level} style={{ "--band": LEVEL_COLOR[level], "--tint": LEVEL_TINT[level] }}>
            {/* the category, said once, in the one place importance exists in this product - and
                the reason the dock above the rail no longer carries a level dropdown saying it.
                A band that can be opened is also the way to shut it again: opening one had no way
                back at all (the owner, 2026-09-16: "clicking on fyi or reports should close it
                back up or a tiny arrow"). */}
            {/* THE HEADING WALKS ITS SECTION (the canvas redesign, 2026-09-29): its first row goes on the table and Next
                stays inside it until it is empty. Opening a capped band is the chevron's job alone now. */}
            <div className={`tq-pile-head${folds ? " folds" : ""}`} data-tq-section-head={level}
              title={`Walk ${levelLabel(level)} - ${LEVEL_META[level]?.hint || ""}`}
              {...pressable(() => onSection(level))}>
              {/* each band its own SUBTLE tint (the owner, 2026-09-28: "now all the pills are the same. make them subtly
                  different") */}
              <span className={`lvl-${level}`}>{SECTION_WORDS[level] || levelLabel(level)}</span>
              {folds && <i className="fold" title={open ? `Collapse ${levelLabel(level)}` : `Show all ${rows.length + extra}`} aria-expanded={open}
                {...pressable((e) => { e.stopPropagation(); if (!open && extra) onMoreFyi?.(); setOpened((cur) => {
                  const next = new Set(cur);
                  if (next.has(level)) next.delete(level); else next.add(level);
                  return next;
                }); })}>{open ? "▾" : "▸"}</i>}
              <hr /><em>{rows.length + extra}</em>
            </div>
            <div className="tq-pile-stack" style={{ height: stackHeight }}>
              {bracket && (
                <div className="tq-pile-batch" style={{ top: bracket.top, height: bracket.height }}>
                  <b>{mem.length} fyi</b>
                </div>
              )}
              {positioned.map(({ item: i, top }) => {
                const meta = rowMeta(i);
                const isCur = ringed(i);
                const inBatch = batched(i);
                // URGENT IS A QUIET SHADE ON THE ROW, IN ITS PLACE (the owner, 2026-10-22: "remove the urgent section and just add quiet
                // shading around it") - no heading of its own, no icon, no word; Next walks it in its place
                const goal = String(i.kind || "").startsWith("goal");
                const taskRow = i.tid && !goal && !i.moved && i.lane !== "fyi" && !["meeting", "idea", "report"].includes(i.kind);
                const activity = isCur && taskRow && !inBatch ? currentActivity(i.tid) : null;
                const title = (taskRow && (activity?.goal?.trim() || i.task_goal)) || i.title;
                const why = rowWhy(i);
                const st = i.settling || goal || i.kind === "meeting" ? null : railStatus(i, !canSend(sendCaps, i.channel));
                const hot = !i.settling && isUrgent(i);
                // ...and the DOT says the stored priority whatever the band (2026-10-26): a draft waiting for the owner's yes, a blocked agent,
                // a goal or a wait on someone never reaches band 1, so an urgent one drew regular's sage - raising important to urgent
                // visibly lowered its mark. The owner's ruling (2026-10-25): the category IS the dot's colour. The band and the walk stay
                // ...UNTIL IT IS ANSWERED OR DONE (walk 25, 2026-11-26: the red dot stood on a task whose reply had gone an hour before, "agent
                // done" beside it): urgent is on him NOW - a row whose own status reads done wears none (priority.urgentMark)
                const urgentDot = urgentMark(i, hot, st);
                // ...and IMPORTANT a quieter mark of its own, in its place too - never a move (the owner, 2026-10-25: "show it as a mark
                // in its row's place"); urgent outranks it, so an urgent row wears urgent's shade alone
                const imp = isImportant(i, hot);
                const cls = ["tq-pile-row", falls(i.key) ? "landing entering" : entering.has(i.key) ? "entering" : "", i.settling ? "settling" : "", i.moved ? "moved" : "", urgentDot ? "urgent" : imp ? "important" : "",
                  isCur ? "current" : inBatch ? "inbatch" : i.key === nextKey ? "next" : ""].filter(Boolean).join(" ");
                // NO PILLS ON A ROW (the owner, 2026-09-28: "nothing else has pill"): a row's state is its mark and word, the same
                // for every lane - "ready to send" and "agent waiting on you" included
                // ...and every other row says its lane - mark and word - unless that is the very
                // thing the heading above it already said (BAND_SAYS).
                // A MEETING says its clock time instead. "coming up" is what the shade and
                // the age already tell you; what it does not tell you is when to be there (the
                // owner, 2026-09-16: "for calendar invite you need to say the actual time of the
                // meeting"). It goes on the card rather than in the gutter, which is an age column
                // for every row and too narrow for a time.
                // THE ROW'S STATE IS ON ITS ICON (owner-approved 2026-10-21): the ring spinning while an agent works, and a badge on the
                // logo only where the move is the owner's - the hand of somebody waiting on you, waving, and the flag of a reply ready to
                // send (the owner, 2026-10-22: too many emojis on the rail); every other state is the plain logo (railStatus.BADGE, the
                // same reading the task header's pill takes). The words and emoji on the row's right go, so the title has the room; the
                // state's words are the icon's label and hover. A row in a band whose heading already says it (fyi, report) wears none;
                // a goal keeps its own mark. Urgent is the row's shading, a meeting its time.
                const shown = st && (st.spins || meta.word !== BAND_SAYS[level]) ? st : null;
                const word = i.settling ? ""
                  : i.kind === "meeting" ? `invite · ${fmtTime12(i.when)}`
                    // a goal says only that it SLIPPED (red); on track or not started, its steps say enough (the owner, 2026-10-21)
                    // ...and a slipped one says the day it slipped past in the same red word, "slipped Dec 11" - its due date (2026-10-28), or its
                    // late step's while the goal's own is still ahead (`slipped_at`, 2026-11-08: "slipped Dec 23" on Nov 8 read as nonsense)
                    : goal ? (i.kind === "goal_slipped" ? [meta.word, dueWord(i.slipped_at || i.due)].filter(Boolean).join(" ") : "") : "";
                return (
                  <div key={i.key} className={cls} data-tq-key={i.key} data-tq-tid={i.tid || undefined} data-tq-opened={i.opened ? "" : undefined} data-tq-urgent={urgentDot ? "" : undefined} data-tq-important={imp ? "" : undefined}
                    style={{ top }}>
                    {/* For later counts DOWN to when it comes back, in the same short form the age column uses */}
                    {/* ...every other row says its ARRIVAL, never a new age for a reply - and no "+N" for one either: what came in since is
                        read inside the task (the owner, 2026-10-26: "if it's in the task it's fine no?") */}
                    <span className="when" title={level === "later" && backAt(i) ? `back ${ago(backAt(i))}` : i.kind === "meeting" ? undefined : ageHover(i)}>
                      {/* ...a goal's too, its age like every row's: its due date is in its words (the owner, 2026-10-28) */}
                      {level === "later" ? bandUntil(backAt(i)) : band(i.kind === "meeting" ? i.when : i.arrived_at)}</span>
                    {/* the dot is the BAND's colour, the pill's own (the owner, 2026-10-06: one palette, everywhere) - where it
                        came from is the logo inside the row */}
                    {/* ...and an IMPORTANT row's dot is the theme's slate instead - the category IS the dot's colour, in the app's own
                        scheme (the owner, 2026-10-25: "match the app's scheme", no new hues); urgent keeps its shade as it was */}
                    <span className="rail"><i style={{ background: imp ? PRIORITY_COLOR.important : LEVEL_COLOR[level] || sourceColor(i) }} /></span>
                    {/* the row already on the table SHOWS it - on a phone that means closing the drawer over it. Any other row is pulled
                        QUIETLY, as a search hit is: a 'Show me "..."' bubble per click was free text saying what the click did (2026-10-22) */}
                    <div className="card" role="option" aria-selected={isCur}
                      tabIndex={i.key === tabKey && !twin(i) ? 0 : -1} onFocus={() => setKbdKey(i.key)}
                      onClick={(e) => {
                        if (!isCur) return onPull(i.key);
                        onCurrent?.();
                        if (activity?.jump && !batchNo[i.key]?.line && (!e.detail || e.target.closest(".sub"))) activity.jump();
                      }}
                      onPointerEnter={() => { if (!isCur && i.tid) prefetchTask(api, i.tid, true); }}
                      onPointerDown={() => { if (!isCur && i.tid) prefetchTask(api, i.tid, true); }}   /* a touch has no hover: read at the press - ahead too: the open is the walk's move (surface) */
                      aria-label={urgentDot ? `${title} - urgent` : imp ? `${title} - important` : undefined}
                      title={[i.who, st?.word || meta.word, i.ref, i.profile, i.moved ? `moved to Tasks as ${i.moved.ref}` : "", imp ? "important" : "", i.promoted ? 'moved up - it looked urgent' : '', dangerLine(i.danger, i.danger_aim), why].filter(Boolean).join(" · ")}>
                      <div className="t">
                        {/* AN AGENT AT WORK is a ring spinning round the row's icon (the owner, 2026-10-21) - it stops when the agent
                            finishes, asks, fails or is stopped; the highlighted border stays the table's alone. A goal wears its mark. */}
                        <StatusLogo status={shown} agent={i.working || i.agent} className="logo">
                          {goal ? <span className="goal">{meta.mark}</span> : <SourceMark item={i} size={15} />}</StatusLogo>
                        {!!rankNo[i.key] && <span className="tq-pile-rank" title={`#${rankNo[i.key]} of this batch, by importance`}>
                          {CIRCLED[rankNo[i.key] - 1] || rankNo[i.key]}</span>}
                        {/* what triage read the words as trying to make an AI do (message.Danger): its mark leads the title, its line on hover
                            and on the card (B3, 2026-10-29) - a warning in the row's own height, never a gate */}
                        {!!i.danger && <span className="tq-pile-danger" data-tq-danger="" style={{ color: "var(--tq-danger, #8a3646)" }} aria-label={dangerLine(i.danger, i.danger_aim)}>⚠</span>}
                        <b className={goal ? "goal-t" : undefined}>{title}</b>
                        {/* NO CHIP ON THE RAIL (the owner, 2026-11-08: "little card taskuary AI .... on rail. hate that"): with two profiles a row says
                            which in a quiet word where it has the room, whole - and where it has none, nothing: never a title's room, never a
                            cut word (.tq-pile-profile, 2026-11-26). With one profile it is not drawn at all */}
                        {!!i.profile && <span className="tq-pile-profile" data-tq-row-profile="" title={`Profile: ${i.profile}`}><span>{i.profile}</span></span>}
                        {/* NO "+N" FOR NEW REPLIES (the owner, 2026-10-26), on the phone neither. ONE FYI ROW PER EMAIL THREAD (trust audit P2, 2026-10-28): the newest mail speaks; the rest are counted in their own words */}
                        {i.thread_n > 0 && <span className="tq-pile-steps" data-tq-thread-n={i.thread_n} title="it opens on all of them">· {i.thread_n} more on the thread</span>}
                        {/* a goal's row is "🎯 title · 2 of 5 steps" - its count, never its TQ number (the owner, 2026-10-21) */}
                        {goal && Number.isInteger(i.steps) && i.steps > 0 && <span className="tq-pile-steps">· {i.steps_done || 0} of {i.steps} steps</span>}
                        {/* ...and WHEN IT IS DUE, in its words (the owner, 2026-10-28): "Dec 11" in the age column read as an age. It gives
                            way first on a narrow rail - the title keeps its room - and says itself on hover */}
                        {goal && i.kind !== "goal_slipped" && !!dueWord(i.due) && <span className="tq-pile-due" title={`due ${dueWord(i.due)}`}>· due {dueWord(i.due)}</span>}
                        {/* which task this IS. It is how you say "TQ-0588" to the assistant, how you
                            match a row to the Tasks tab, and it was only ever in the tooltip.
                            ...on the row you are looking at: on every row it cut each subject at a laptop's 334px rail to ~14
                            characters (the walk click-through, 2026-10-17) - the others carry it in the hover */}
                        {!!i.ref && isCur && !goal && <span className="tq-pile-ref">{i.ref}</span>}
                        {/* a BATCH says how far it got in the row's own height - "1/4"; the whole line on hover and on the table */}
                        {!!batchNo[i.key] && <span className="tq-pile-ref" title={batchNo[i.key].line}>{railShort(batchNo[i.key].states)}</span>}
                        {i.settling && <span className="tq-pile-tag">reading…</span>}
                        {/* ...an FYI or a report made a task says where it went, quietly, its ref the way to the task (movedFyi.js) */}
                        {/* ...its ref first in the page, drawn last (row-reverse): squeezed, the words drop out whole instead of reading "Mo…" */}
                        {!!i.moved && <span className="tq-pile-moved" data-tq-moved={i.moved.ref}><span className="ref" role="link"
                          title={`Open ${i.moved.ref}`} onClick={(e) => { e.stopPropagation(); onPull(i.key); }}>{i.moved.ref}</span><span className="w">Moved to Tasks ·</span></span>}
                        {!!word && (
                          <span className={`tq-pile-word${goal ? " keep" : ""}`}
                            style={meta.role === "bad" ? { color: ROLES.bad.ink } : undefined}>
                            {!goal && <i>{meta.mark}</i>}<span className="w">{word}</span></span>
                        )}
                      </div>
                      {isCur && <div className="sub" title={activity?.text || undefined}
                        data-tq-activity={activity?.jump && !batchNo[i.key]?.line ? "" : undefined}>
                        {batchNo[i.key]?.line || activity?.text || subLine(i, why)}</div>}
                    </div>
                    {/* no "ON THE TABLE" under the ringed row (audit, 2026-11-05): the ring and its highlight say it */}
                  </div>
                );
              })}
              {moreTops.map(({ top, mark }) => (
                <button key={mark.key} type="button" className="tq-pile-more" style={{ position: "absolute", top }}
                  title="Ranked and waiting to be read - one is read each time you finish one above"
                  onClick={() => setOpenChannel((c) => (c === mark.channel ? "" : mark.channel))}>
                  {mark.count} more
                </button>
              ))}
            </div>
            {moreTops.length > 0 && openChannel && (
              <div className="tq-pile-waiting">
                {/* nothing below the line has been triaged, so there is no lane, no ref and no task
                    list to draw - only what the arrival itself carried, and the rank's own reason */}
                {(waiting?.items || []).filter((w) => w.channel === openChannel).slice(0, 20).map((w) => (
                  <div key={w.mid} className="tq-pile-waitrow">
                    <span className="subj">{w.subject}</span>
                    <span className="why">{[w.who, w.why].filter(Boolean).join(" \u00b7 ")}</span>
                  </div>
                ))}
                {!waiting && <div className="tq-pile-waitrow"><span className="why">Reading the list\u2026</span></div>}
                {waiting && (waiting.items || []).filter((w) => w.channel === openChannel).length > 20 && (
                  <div className="tq-pile-waitrow"><span className="why">
                    {(waiting.items || []).filter((w) => w.channel === openChannel).length - 20} more below these
                  </span></div>
                )}
              </div>
            )}
            {hidden > 0 && (
              <button type="button" className="tq-pile-more" ref={open && extra ? moreRef : undefined}
                onClick={() => { if (extra) onMoreFyi?.(); setOpened((cur) => new Set(cur).add(level)); }}>
                {hidden} more {level === "reports" ? "report" : level === "ideas" ? "idea" : "fyi"}{hidden > 1 && level !== "fyi" ? "s" : ""}
              </button>
            )}
          </div>
        );
      })}
      {!!cheer && <div className="tq-pile-cheer">{cheer}</div>}
      {!!pile?.hidden && <div className="tq-pile-note">+{pile.hidden} more wait behind these</div>}
      {/* nothing disappears silently: what the owner's own standing rules held back is said here */}
      {!!pile?.muted && <div className="tq-pile-note" title={`Your standing rules:\n${(pile.rules || []).join("\n")}\n\nNothing is deleted - search finds what they filed.`}>{pile.muted} filed by your rules</div>}
    </div>
  );
}
// the ways to use the stage - lives in the page's top bar (TaskHubPage), since it decides what the sidebar's rows do.
// Game swaps the whole tab for the office (AssistantGame.jsx): the same pile, walked instead of talked through.

// ── one line of the conversation, with its card ───────────────────────────────────────────
// THE WORDS LIVE IN THE ROW BY THE PROMPT, never as buttons under a chat line (the owner, 2026-10-06: "no button in line ever
// anyway. it should on bottom by the prompt"). A line hands its words to the same row the task view fills (actionRow.js).
// WHAT WAS PRESSED, ON THE CARD IT WAS PRESSED ON (the owner, 2026-10-22: "put a little animation on the corner of the past task - like
// button marked done not free text"): the button's own label as a quiet badge (assistantTurns.pressedOf)
// ...and a Close with a note wears its note after the badge, one muted truncated line, whole on hover (the owner, 2026-10-23: "write on it
// marked done with note")
function Pressed({ label, note = "" }) {
  return <><span className="tq-pressed" data-tq-pressed={label} title={note || undefined}>✓ {label}</span>
    {note && <span className="tq-pressed-note" data-tq-pressed-note="" title={note}>{note}</span>}</>;
}
// THE ITEM'S OWN ROW, ON THE ITEM (the owner, 2026-11-10: "on bottom the only buttons should be nav. all other buttons should be on task"):
// what nothing laid out carries - an FYI batch's, a message's or a proposal's moves, a receipt's Open and Report this bug - is drawn over the
// card on the table, or under the line that holds them when nothing is on it (actionRow.splitRow `item`). One line; the rest fold into its ▾
const ItemMoves = () => <div className="tq-item-moves" data-tq-item-moves=""><PaneMoves sec="item" name="This one" /></div>;
function BarVerbs({ owner, chips, busy, onChip, quiet = false }) {
  // the item's key in the id: the end of the walk offers one "open" chip per item, and one id kept only the last - "Open TQ-0001" opened
  // TQ-0010. The verb stays LAST so isDone's /:done$/ still finds a done chip
  useVerbs(owner, chips.map((c, i) => ({ id: `chat:${c.key ? `${c.key}:` : ""}${c.verb || c.label}`, label: c.label, group: c.verb === "next" ? "next" : "decide",
    tone: i === 0 && c.verb !== "next" && !quiet && !c.bar ? "p" : "s", title: c.hint || "", disabled: busy, ...(c.bar ? { bar: true } : {}),
    run: (e, a) => onChip(c, undefined, a || e?.currentTarget) })), chips.length > 0);
  return null;
}

// A ROW TRIAGE FAILED ON can be judged again from the row by the prompt - this one, or every one that failed (the owner,
// 2026-10-06: "i refreshed the app but it did not retriage??" - a day the brain failed on every call, past the automatic
// sweep's day, with only a per-row Retry on the Timeline). The server works them off the request, oldest first.
function RetryVerbs({ item, failed, onSaid, onDone }) {
  const [busy, setBusy] = useState(false);
  const on = item?.lane === "unjudged" && !!item?.mid;
  const go = async (all) => {
    setBusy(true);
    try {
      if (all) {
        const { data } = await api.post("/api/messages/retriage-failed");
        onSaid(data?.count ? `Sorting ${plural(data.count, "message")} again - each moves to its place as it is read.` : "Nothing is waiting to be sorted any more.");
      } else {
        await api.post(`/api/messages/${item.mid}/retriage`);
        onSaid("Sorted again.");
      }
    } catch (e) { onSaid(`Could not sort them again - ${e?.response?.data?.detail || e?.message || "the server did not answer"}.`, "error"); }
    setBusy(false); onDone?.();
  };
  useVerbs("retriage", [
    { id: "retriage", label: btn("retriage"), group: "decide", tone: "p", disabled: busy, run: () => go(false), title: btnHint("retriage") },
    ...(failed > 1 ? [{ id: "retriage-all", label: `${btn("retriage")} - all ${failed}`, group: "decide", tone: "s", disabled: busy, run: () => go(true),
      title: "Every message that could not be sorted, oldest first - whatever its age" }] : []),
  ], on);
  return null;
}

// WHAT THE CHAT'S ROAD CANNOT CARRY, said on the chip (the owner, 2026-11-05): the turn names a file's path - an AI on this computer opens it,
// an API one is handed pictures only (general._images)
const dockCannot = (i) => (i.image ? "" : "read only by an AI on this computer");
// ...and its chips ride the box's own line, beside the paperclip, never a row over it (the owner, 2026-11-06: every box, chips left of the words)
const DOCK_CHIPS = { flex: "0 1 auto", maxWidth: 220, minWidth: 0, pb: 0 };
function Line({ m, lastBrief = false, live, last, moves = false, actions, fresh, tableChips = [], barHolds = false, pageOver = false, canvas = null }) {
  if (m.role === "user") return <div className="tq-msg you"><div className="body">{m.text}
    {!!m.shots?.length && <div style={{ display: "flex", gap: 6, flexWrap: "wrap", marginTop: 6 }}>{m.shots.map((s) => (
      s.url ? <img key={s.path} src={s.url} alt={s.name} style={{ maxWidth: 160, maxHeight: 120, borderRadius: 6, border: "1px solid var(--tq-border, #ddd6cb)" }} />
        : <span key={s.path} data-tq-file-sent={s.name} style={{ fontSize: 12, padding: "2px 8px", borderRadius: 11, border: "1px solid var(--tq-border, #ddd6cb)", background: "var(--tq-canvas, #f6f4f1)" }}>📎 {s.name}</span>))}</div>}</div></div>;
  // the day's opener draws the welcome, once - an earlier day's sits under it as nothing (actions.welcome)
  if (m.card?.kind === "brief") return lastBrief ? actions.welcome(m) : null;
  // BROWSING (the canvas redesign, 2026-09-29): Connections, Settings, Reports or Hub, walked by clicks on this line
  // ...and one put down is a ROW of the walk like a folded task: the same .tq-msg column, mark gutter and .tq-fold card - as a full-width
  // browse line it ran edge to edge, wider than every task row around it, with no icon (the owner's screenshot, 2026-11-09)
  // ...one put down is not drawn: the page that replaced it is the view (funnelPile.pastView)
  if (m.role === "browse" && canvas?.browsing !== m.id) return null;
  if (m.role === "browse") return (
    <div className="tq-browse-line tq-canvas-live" data-tq-browse-line={m.area}>
      <CanvasBrowse savedNew={m.saved?.new} area={m.area} state={m.state || {}} live={canvas?.browsing === m.id}
        onState={(state) => actions.browseState(m.id, state)} onOpenCard={actions.openCard} onReopen={() => actions.browse(m.area, m.state)}
        onNavigate={actions.navigate} onOpenTask={actions.openTask} onClose={actions.browseClose}
        onTab={(area) => actions.browse(area, undefined, true)} />
    </div>
  );
  if (m.role === "receipt") return (
    <div className="tq-msg receipt"><span /><div className="body">{m.status === "warn" ? "" : m.status && m.status !== "done" ? "✗ " : "✓ "}{m.text}{pressedOf(m) && <Pressed label={pressedOf(m)} note={pressedNoteOf(m)} />}
      {/* a receipt can carry the walk's own word: a sweep puts the table down and OFFERS Next rather
          than jumping to the next thing by itself (the owner, 2026-09-11). Same strip, same buttons.
          ...and its Open and Report this bug go there too: a button in the line is against "no button in line ever" (2026-10-06),
          and an Open TQ-x and a Report this bug link stood in the chat under a failure (the walk click-through, 2026-10-17) */}
      {last && <BarVerbs owner={`line:${m.id}`} chips={receiptChips(m)} busy={actions.busy} onChip={actions.chip} />}
      {moves && <ItemMoves />}
    </div></div>);
  // THE END OF THE WALK SAYS NOTHING (the owner, 2026-10-23: "yes remove the sentence, just the button"): a line with no words and no item
  // is only its buttons - Walk me through my tasks and its Opens - on the row by the prompt, never an empty bubble wearing the mark
  if (m.role === "assistant" && (!m.card || m.card.kind === "words") && !m.proposal && !String(m.text || "").trim() && !pressedOf(m))
    return last ? <><BarVerbs owner={`line:${m.id}`} chips={barHolds ? [] : chipsOf(m)} busy={actions.busy} onChip={actions.chip} />{moves && <ItemMoves />}</> : null;
  // The funnel deliberately renames msg:<mid> to agent:<tid> when somebody takes the task. Follow
  // the task identity across that rename; matching only the old key left a live agent displayed as
  // "nobody on it" until a new chat line happened to replace the card.
  const follows = live && !m.proposal && followsItem(m.card, fresh);   // a proposal is its own card, never the item's
  // ``fresh`` is a complete presentation, not a patch. Exact replacement clears source fields
  // that disappeared while retaining the durable conversation line and the card's local UI state.
  const c = follows ? fresh : m.card;                     // the live card follows the pile
  // NOTE_KINDS mark a line for the server's own bookkeeping (the set-up's pending questions) and draw nothing:
  // read as an item card they hid the sentence and drew an empty "asked you" box where the questions were
  // (the owner, 2026-09-24: "it should show ... like normal but no response??")
  const kind = NOTE_KINDS.has(c?.kind) ? null
    // ...and Set up Taskuary's card is the setup itself: unrouted it fell to a message card - an empty "asked you" box (2026-10-15)
    : c?.kind === "setup" ? "setup" : c?.kind === "walk" ? "walk" : c?.kind === "firstrun" ? "firstrun" : (m.proposal || c?.kind === "proposal") ? "proposal" : cardFor(c);
  // the short line only over a LIVE card, which shows the brief and the repository itself; one read back from
  // history carries only its heading, so there the sentence is still the only place the brief is written
  const text = kind === "proposal" ? proposalSay(m.proposal?.say_card || m.text, m.proposal || c, live) : m.text;
  // From the DURABLE turn, never from `fresh`: the vocabulary was chosen when the line was written and
  // is recorded with it, while a pile refresh rebuilds the live item WITHOUT chips - reading them off
  // `fresh` made the words vanish on the next poll. A verb that has since stopped applying is refused
  // server-side at propose time, which is the only place that can know.
  // A proposal is waiting on its own Confirm: offering the item's verbs beside it invites two answers.
  const own = chipsOf(m);
  const said = last && !m.proposal && kind !== "proposal" ? (own.length || m.card ? own : tableChips) : [];
  // NEVER A DEAD END (the owner, 2026-09-30: "it can write that ... but then should move to next or at least have buttons to
  // navigate"): the newest line with nothing to press - a notice, an answer, a line read back from history - offers Next
  // while the pipe still holds something. Not under an FYI batch: its own "All read, next" IS Next (the owner, 2026-10-02)
  // ...and with the rail EMPTY it offered nothing at all: "Nothing's waiting." ended on no button, and the morning line took
  // the place of the welcome block's own. What there is to do then is start something - the welcome block's doors, as words.
  const idle = !(actions.items || []).length;
  const chips = barHolds && !m.card ? []          // the task view's own row under the chat holds its words, Next included
    : pageOver && !m.card ? [{ verb: "next", label: btn("next") }]   // ...and under a page only the walk's way on (pageOver)
    : said.length || !last || m.role !== "assistant" || m.proposal || kind === "proposal" || kind === "fyis"
    ? said : idle ? IDLE_CHIPS : [{ verb: "next", label: btn("next") }];
  // A REPORT, AN FYI OR A MEETING ON THE TABLE is drawn in a task's three sections, at a task's height (ItemSections, the owner 2026-10-28)
  const table = live && canvas && m.card && !foldsAs(canvas.folded, m.card.key) && !canvas.browsing ? wordsCap(canvas.height) : null;
  const card = live && m.card && kind ? {
    proposal: <ProposalCard p={m.proposal || c} onConfirm={actions.confirm} onCancel={actions.cancel} onPreview={actions.preview} />,
    reply: <ReplyCard card={c} onOpenTask={actions.openTask} onTimeline={actions.timeline} />,
    meeting: <MeetingCard card={c} onDone={actions.done} onOpenTask={actions.openTask} table={table} />,
    report: <ReportCard card={c} onOpenTask={actions.openTask} onTimeline={actions.timeline} onDone={actions.done} table={table} />,
    dashboard: <DashboardCard card={c} onOpenTask={actions.openTask} onDone={actions.done} table={table} />,
    idea: <IdeaCard card={c} onOpenTask={actions.openTask} onTimeline={actions.timeline} onNavigate={actions.navigate} onDone={actions.done} table={table} />,
    message: <MessageCard card={c} onDone={actions.done} onOpenTask={actions.openTask} onTimeline={actions.timeline} onSurface={actions.surface} onNavigate={actions.navigate} table={table} />,
    setup: <SetupCard card={m.card} onNavigate={actions.navigate} onHandOff={actions.handOff} />,
    walk: <WalkCard card={m.card} at={m.card.n} total={m.card.total} onNavigate={actions.navigate}
      onNext={() => actions.walk(m.card.n + 1)} onBack={() => actions.walk(m.card.n - 1)}
      onRestart={actions.walkRestart} onFinish={() => actions.walk(-1)}
      onSaved={() => actions.walkSaved(m.id)} />,
    brief: <BriefCard card={m.card} onStart={actions.start} />,
    // SET UP TASKUARY is the two cards, not the 13-stop walk (the owner, 2026-10-14: "what is this garbage ... where are the cards")
    firstrun: <FirstRun revisit onChanged={actions.reload} onWalk={() => actions.start(null)} />,
    fyis: <FyisCard card={c} onDone={actions.done} onTimeline={actions.timeline} onAgent={actions.agent} table={table}
      movedTo={actions.movedTo} onOpenRef={actions.openRef} />,
  }[kind] : null;
  // A STOP THE WALK HAS MOVED PAST is a finished step, not something the assistant said. Falling
  // through to the title note below drew six near-identical rows, each carrying the message avatar
  // AND the card's own mark - two snowflakes and a title, six times, with nothing saying they were
  // one walk (the owner, running it). It keeps its place in the trail as one muted line that counts
  // itself, so scrolling up reads as the steps already passed.
  const passed = !live && kind === "walk" && !!m.card;
  // THE TASK VIEW ON THE TABLE (the canvas redesign, 2026-09-29): the Tasks tab's own view, not a walk card
  // ...folded to its title line by its X, or while a browse card is open below it (the mockup's Browse board)
  const foldedNow = !!canvas && live && !!m.card && (foldsAs(canvas.folded, m.card.key) || !!canvas.browsing);
  // a broken connection on the table is drawn like the task view beside it - its own frame, no avatar (the owner, 2026-10-15)
  // ...and so is every ITEM on the table - a report, a dashboard, an FYI or a batch of them, a message, an invite: walking from a task to a
  // report moved the card's left edge 38px in, to an avatar column with no avatar in it (the 2026-10-27 sweep)
  const bare = live && !foldedNow && (c?.kind === "connection" || ITEM_CARDS.has(kind));
  if (live && canvas && m.card && showsTask(c, kind) && !foldedNow) return (
    <div className="tq-canvas-live">
      {moves && <ItemMoves />}
      <CanvasItem card={c} height={canvas.height} expanded={canvas.expanded} onExpand={canvas.toggle} phone={canvas.phone}
        onNext={() => actions.next()} busy={actions.busy} nextOff={actions.nextOff} onFold={() => canvas.fold(c.key)} onWalkLeave={(how, x) => actions.leave(c.key, how, x)}
        onLeave={() => canvas.putDown(c.key, c.tid)} onStay={(why) => canvas.pickUp(c.key, why)} onReminded={(out) => actions.reminded(out, c)}
        onListChanged={actions.reload} onChanged={actions.changed} onOpenTask={actions.openTask} lit={canvas.lit} advice={canvas.advice}
 />
    </div>
  );
  // THE WORDS RIDE IN THE CARD (2026-09-23): Next beside the card's verb, every other word on its
  // quiet Also line. Only answer chips (a model's own options) and a card-less line keep the strip.
  const inCard = !!card && kind !== "walk" && kind !== "setup";
  const verbs = inCard ? itemVerbs(kind, chips.filter((c) => c.verb)) : [];
  // a card that has FOLDED or been walked past is not the item any more - its recorded words (Stop and save, Remind me)
  // were still offered while it closed (the owner, 2026-10-06: "why do we still have these buttons while it's closing a task?");
  // all it keeps is the way on
  // ...except the two a SEND folded it with (actions.sent): Mark done and Next are what is left to do with it, not its old words
  const moved = !!m.card && (!live || foldedNow) && !m.sent;
  const strip = moved ? chips.filter((c) => c.verb === "next") : inCard ? chips.filter((c) => !c.verb) : chips;
  const nextChip = verbs.find((c) => c.verb === "next");
  const nav = { busy: actions.busy, items: actions.items, surface: actions.surface, row: live && last && !!canvas, ref: c?.ref || "",   // Next and the words ride in the row above the chat line
    // ...and whether this card is still the item on the table, a line said under it or not: a report's Share went from the row the moment
    // the demo's "switched off" line landed under it, while its Pause and Put it on my list stayed (the 2026-10-28 flow walk)
    table: live && !!canvas,

    onNext: nextChip ? () => actions.chip(nextChip) : null,
    // ...in the word the server gave it: an FYI's is "All read, next", one or a handful (concierge.chips_for)
    next: nextChip ? { label: nextChip.label, title: nextChip.hint } : null,
    also: verbs.filter((c) => c.verb !== "next").map((c) => {
      const off = c.verb === "regular_agent" ? actions.noAi || "" : "";
      return { verb: c.verb, label: c.label, title: off || c.hint, disabled: actions.busy || !!off, onClick: (e) => actions.chip(c, e?.currentTarget) };
    }) };
  return (
    <>
      {/* the item on the table takes the canvas's whole width, whatever card it wears (the owner, 2026-09-29) */}
      {/* ...a PROPOSAL is not the item: it is a line of the chat, and full width beside narrow lines read as a glitch (the owner,
          2026-10-08: "why are some wide and some narrow?") */}
      <div className={passed ? "tq-msg tq-step" : live && card && kind !== "proposal" ? `tq-msg tq-live-card${bare ? " tq-bare" : ""}` : "tq-msg"}>
        {!passed && !bare && <div className="avatar"><AssistantMark /></div>}
        <div className="body">
          {/* NOT OVER A LIVE CARD: the card's lead says who wants what, and the sentence above it said
              the same thing first (the owner, 2026-09-23: "remove the text above the card - it's duplicate").
              A proposal keeps its sentence - that is the question its Confirm answers. */}
          {/* ...nor over one the walk has moved past: the line under it (the item's mark, its title and its
              task) is the trail, and the sentence was that line at length (2026-09-23: "we just hit next,
              don't need all this text") */}
          {/* ...and over a PROPOSAL only what its card does not say - the heading and its line were the sentence's
              first half (the owner, 2026-09-24: "if there is box don't show it again") */}
          {/* WHAT IT LOOKED AT AND PRESSED, over what it says (troubleshoot.py): the general agent's own rows, kept on the line */}
          {!!(m.steps?.length || m.card?.steps?.length) && <AgentSteps data={{ steps: m.steps?.length ? m.steps : m.card.steps }} />}
          {text && !(m.card && kind && !["proposal", "walk", "setup"].includes(kind)) ? (chatMd(text) ? <Md text={text} onTask={actions.openRef} /> : text.split("\n").map((p, i) => <p key={i}>{withRefs(p, actions.openRef)}</p>)) : null}
          {/* a word pressed under a line that carries no item (a failure's Update branch): its badge on that line */}
          {!kind && pressedOf(m) && <Pressed label={pressedOf(m)} />}
          {passed && (
            <div className="tq-step-done"><i>✓</i><b>{(m.card.n ?? 0) + 1} of {m.card.total}</b>
              <span>·</span>{m.card.title}</div>
          )}
          {/* AN EARLIER ITEM FOLDS TO ITS TITLE LINE - a record of the walk, not a door. "Open again" brought it to the bottom as the
              current item, and reopening it in place would leave two current items when the assistant, the bar and Next all work
              the last one (the owner, 2026-10-16: "maybe just remove the open again button"); asking for it brings it back */}
          {/* ...and a task view's receipt is a sentence: no title line under it (Stream B) */}
          {!passed && (!live || foldedNow) && m.card && kind && kind !== "setup" && kind !== "brief" && !(kind === "proposal" && m.card.background_event) && (
            // ...except the item ON THE TABLE, folded by its X or a page opened over it: that line is its door back - nothing reopened
            // it, while the rail kept ringing it and the Advisor kept talking about it (re-audit item 4, 2026-10-18)
            <div className="tq-fold" data-tq-folded={m.card.key} {...(live && foldedNow ? { role: "button", tabIndex: 0, title: "Open it again",
              style: { cursor: "pointer" }, onClick: () => actions.reopen?.(m.card.key, true),
              onKeyDown: (e) => { if (e.key === "Enter") actions.reopen?.(m.card.key, true); } } : {})}>
              <SourceMark item={m.card} size={12} />
              {!!m.card.ref && <span className="ref">{m.card.ref}</span>}
              <b>{m.card.title}</b>
              {pressedOf(m) && <Pressed label={pressedOf(m)} note={pressedNoteOf(m)} />}
            </div>
          )}
          {moves && card && !foldedNow && <ItemMoves />}
          {card && !foldedNow && <CardNav.Provider value={nav}>{card}</CardNav.Provider>}
          {/* The action words, in the assistant's own line - one place to look, chosen by the server from
              the item's kind and already filtered to what this one can carry (concierge.chips_for). A
              strip over the composer and a second row under the bubble said the same things twice and
              neither was where the sentence was (the owner, 2026-09-07). */}
          {last && <BarVerbs owner={`line:${m.id}`} chips={strip} busy={actions.busy} onChip={actions.chip} />}
          {moves && !(card && !foldedNow) && <ItemMoves />}
        </div>
      </div>
    </>
  );
}

// ── the page ─────────────────────────────────────────────────────────────────────────────────
// Counts from its own mount - the turn it waits on - and is the only thing that redraws each second
function WorkingFor() {
  const [t0] = useState(() => Date.now()), [now, setNow] = useState(t0);
  useEffect(() => { const id = setInterval(() => setNow(Date.now()), 1000); return () => clearInterval(id); }, []);
  const line = workingLine(now - t0);
  return line ? <span className="tq-working" data-tq-working="">{line}</span> : null;
}

// THE ANSWER ON ITS WAY (tq-pending, assistantView.css): only what will STAY is in the chat - its words as they stream, its steps, its work. What
// comes and goes - the "…", how long it has been at it, its Stop - stands over the chat's foot in `slot`, taking no room (Transient.jsx; walk 2,
// 2026-12-07: nothing transient in a chat's flow)
export function PendingAnswer({ on, busy, words, steps = [], work = [], timed = false, loadingTask = false, slot = null, onStop }) {
  const streaming = busy && !!words;
  if (!on) return null;
  return <>{(streaming || (busy && !!steps.length) || !!work.length) && <div className="tq-msg tq-pending"><div className="avatar"><AssistantMark /></div>
    <div className="body">{streaming && <div className="tq-words" data-tq-words="">{looksMd(words) ? <Md text={words} /> : words.split("\n").map((p, i) => <p key={i}>{p}</p>)}</div>}
      {busy && !!steps.length && <AgentSteps data={{ steps }} />}
      {!!work.length && <div className="tq-work">{work.map((w, i) => <div key={i}>{w}</div>)}</div>}</div></div>}
    {(!streaming || timed) && <Transient slot={slot}><div className="tq-aui-thinking tq-pending-sign" role="status" aria-label={loadingTask ? "Loading task" : "The answer is on its way"} data-tq-working="">
      {!streaming && !timed && <PendingReply loadingTask={loadingTask} />}
      {/* ...and how long it has been at it, where the dots alone were silent: its own clock, so the chat does not redraw each second */}
      {timed && <WorkingFor />}
      {/* an answer that hangs had no way out: New chat is refused while one is being written (dock/new 409) */}
      {timed && <button type="button" className="tq-chip" style={{ marginLeft: 8 }} title="Stops the answer being written and gives you the chat back." onClick={onStop}>Stop</button>}
    </div></Transient>}</>;
}

// The day card can remain in the transcript after the first item opens. Its Walk stays under the day (the owner, 2026-12-18: "It used to be
// under the dashboard so it's obvious what to do"), and the rail's Next slot starts the same walk.
export function WelcomeWalk({ rail, children, disabled, title, onClick }) {
  useVerbs("welcome", [{ id: "welcome:walk", group: "decide", label: children, tone: "p", disabled, title, run: onClick }], rail);
  return <button type="button" className="tq-chip primary" disabled={disabled} onClick={onClick} title={title}>{children}</button>;
}

export default function AssistantView({ onOpenTask, onNavigate, active = true, request = null, onSetupVisible }) {
  const [state, setState] = useState(null);           // /api/concierge: the dock task, its turns, the AI choices
  // A set-up walk-through, running HERE. The conversation binds to that task's own session - which
  // is the one with the browser and the operator's brain - so the owner never leaves this tab to be
  // walked through something they just asked for. Leaving is a button; the task and its session
  // outlive it either way, so nothing is lost by leaving and nothing is resumed by accident.
  const [walk, setWalk] = useState(null);
  const [msgs, setMsgs] = useState([]);
  const msgsRef = useRef(msgs); msgsRef.current = msgs;      // what is on screen, for a read to tell what it ADDED
  const caps = useCapabilities();
  const [pile, setPile] = useState(null);
  // NOT READ YET IS NOT EMPTY (the owner, 2026-10-20): until the first pile read lands the welcome says it is loading, in the
  // place of "Nothing is waiting on you", and a Walk press made then is kept and run when the rows are in (walkQueued)
  const [pileRead, setPileRead] = useState(false), [walkQueued, setWalkQueued] = useState(false);
  useEffect(() => { pileRef.current = pile; }, [pile]);   // the section walk reads the rail as drawn
  // the day's meetings are asked for NOW, not when the welcome first draws - the strip is ready with it
  useEffect(() => { refreshToday(); }, []);
  const [busy, setBusy] = useState(false);
  // ONE MOVE AT A TIME (the owner, 2026-11-03): Next and Back grey from a press until its answer lands - ten fast clicks are one move, never a
  // queue of them. The press still draws what the walk already knows at once (surface); only the next press waits for the answer.
  // `flight`: the walk move under way - the item it is leaving, whose verbs leave the row at once (actionRow.leaveRow)
  const [flight, setFlight] = useState(null);
  // ...and a rail row drawn over a move in flight (pull): counted, so that move's answer, landing after, never puts its own row back (landed)
  const rowsDrawn = useRef(0);
  // a card was let go and the next one is on its way: the settle and the deferred pick run BEFORE
  // surface() raises busy, and that second drew nothing at all (the owner, 2026-09-25: "for a second
  // there is no ... loading the next"). Its own flag, because busy would make surface() refuse to run.
  const [nextComing, setNextComing] = useState(false);
  // THE TASK BEING PUT DOWN leaves the rail at the press too. The card folded while the close ran behind the "…", but the rail
  // drew the server's pile - and a task closed off a live session waits on its write-up first, so for eighteen seconds it
  // sat on the rail as an open task already seen: under For later (the owner, 2026-10-01: "it first went to Later ... and
  // did not disappear right away"). Held until the pile no longer carries it, so a reopened task is never hidden.
  // ...EVERY ONE PUT DOWN, not the last (the owner, 2026-11-09: a task marked done was back on the rail once the next one was marked done
  // too): one slot, the second press took the first one's place, and the first was drawn again off a rail built before its close. Each
  // is held until the pile no longer carries it, or a pile read begun after its close's answer (`at`) still does - the server's word then
  const [leaving, setLeaving] = useState([]);         // [{ tid, key, was, at }] - `was` the row as it stood at the press (putDownLanded);
                                                      // a read's: [{ key, keys, coming, at }] - `keys` every rail key it took off
  // the moves pressed on the table's task, counted: the rail lets its row go where a move of the owner's put it (funnelPile.pinOf)
  const [presses, setPresses] = useState(0);
  const tablePressed = useCallback(() => setPresses((n) => n + 1), []);
  const putDownRef = useRef([]);
  useEffect(() => { putDownRef.current = leaving; }, [leaving]);
  const dropLeaving = (key) => setLeaving((l) => (l.some((x) => x.key === key) ? l.filter((x) => x.key !== key) : l));
  // NOTHING IS ON THE TABLE WHILE THE CANVAS SHOWS SOMETHING ELSE (the owner, 2026-11-05: "When new is on the canvas nothing is on the table"): a
  // page over it (table.place) or a pull on its way to another row (`opening`, the pulled key) takes the rail's mark off the row at once
  const [opening, setOpening] = useState(null);
  // ...and the rows a walk press READS (rule 4), by key: {keys, coming, after} - `coming` the fyi batch below them, `after` the rail they
  // wait out when the answer brought none (surface)
  // ...held in `leaving` beside the tasks put down - one hold, one release rule (funnelPile.stillLeaving) - and read off it here
  const readGone = useMemo(() => { const r = leaving.filter((x) => x.keys);
    return r.length ? { keys: r.flatMap((x) => x.keys), coming: r[r.length - 1].coming } : null; }, [leaving]);
  // ...and the FYI lines Should be a task made tasks, kept in FYI wearing where they went until the walk moves past their table (movedFyi.js)
  const [movedTo, setMovedTo] = useState({}), movedRef = useRef({});
  movedRef.current = movedTo;
  // A TASK BEING CONTINUED rings at the press the same way: "Continuing" said so at 0.3 s while its row sat still until the next
  // pile, two seconds on (press audit, 2026-10-01). Held until the pile has it working; it stays where it is, under Tasks.
  const [continuingTid, setContinuingTid] = useState(null);
  // the walk validates Current against the pile before it can say anything, and that read was
  // 5-47s (2026-09-09). busy is the TURN's interlock and surface() refuses to run while it is
  // set, so opening needs its own flag - without one the button stayed enabled, said nothing,
  // and looked broken for the whole wait.
  const [starting, setStarting] = useState(false);
  const [resetting, setResetting] = useState(false);  // replacing a chat is housekeeping, never an AI turn
  const [work, setWork] = useState([]);              // the turn's tool calls and progress, as they stream
  const [words, setWords] = useState("");            // ...and the answer's words as they are written - the finished answer replaces them
  const [steps, setSteps] = useState([]);            // ...and its own steps, looking into the app's trouble - kept on the answer after
  const [err, setErrRaw] = useState("");
  const setErr = useCallback((v) => {
    if (typeof v === "string" && DEMO_SAID.has(v)) { setMsgs((m) => [...m, { id: lineId("d"), role: "assistant", text: v, options: [], refused: true }]); return; }
    setErrRaw(v);
  }, []);
  const [current, setCurrent] = useState(null);       // the key on the table - the walk's item
  const [currentItem, setCurrentItem] = useState(null);   // ...and the item itself, drawn at the top of the pipe
  useEffect(() => { setMovedTo((m) => keepHeld(m, currentItem)); }, [currentItem]);   // eslint-disable-line react-hooks/exhaustive-deps
  const [cardKey, setCardKey] = useState(null);       // ...or a task opened by name (the Board's open), which is no pile item
  const [text, setText] = useState("");
  // what the mic is still hearing, shown after the typed words until it settles into them (MicButton's onInterim); micRef cancels it on a send
  const [heard, setHeard] = useState(""), micRef = useRef(null);
  // the one filled button for the key on the table: the task's own recommended move (noteOwn) - on an idea row, the Advisor's decision
  const [advice, setAdvice] = useState(null);
  // the key that last read was for: a new item's row waits for it (actionRow.useRowHold), so the lit button lands with the row
  // instead of reshuffling it under the owner's hand - a lit verb kept in view pushed its neighbour into the ▾ (the dead-end walk's STILL, 2026-10-23)
  const [readFor, setReadFor] = useState(null);
  // ...and the press round on the item (Next is no act on it: it moves the table): a press's row waits for the read made after it
  const [round, setRound] = useState(0), roundRef = useRef(0);
  useEffect(() => onPressing((id) => { if (!walkMove(id)) setRound((roundRef.current += 1)); }), []);
  const [, setChanged] = useState(null);   // {for, reading}: a press refused as changed since the Advisor looked (B6) - said by no strip now
  // THE BOX GROWS WITH WHAT YOU TYPE, like every chat app, to six lines, then scrolls inside: the one box's own (growBox.GrowBox)
  const composeRef = useRef(null);
  const phone = useMediaQuery("(max-width:600px)");     // the composer's hint is one line there
  const deskChat = useMediaQuery("(min-width:760px)");  // ...and from 760px the chat is its own unit in the corner (composeBox)
  const [chatsOpen, setChatsOpen] = useState(false);
  // ...and Esc closes it, as it does every panel that opens over the work (the walk, 2026-11-15: it stood over three tasks in a row, its x the only way out)
  useEffect(() => {
    if (!chatsOpen) return undefined;
    const esc = (e) => { if (e.key === "Escape") { e.stopPropagation(); setChatsOpen(false); } };
    window.addEventListener("keydown", esc, true);
    return () => window.removeEventListener("keydown", esc, true);
  }, [chatsOpen]);
  const [chats, setChats] = useState([]);
  const [chatsLoading, setChatsLoading] = useState(false);
  const [old, setOld] = useState(null);               // an earlier chat, read-only
  const [modelEl, setModelEl] = useState(null);         // the composer's model picker, open (chatAi)
  const [remindOn, setRemindOn] = useState(null);      // the walk's Remind me: { task, anchor }
  const [howOn, setHowOn] = useState(null);            // Not for me's how far: { at, c, how } - the pressed button and its answers
  // THE ASSISTANT'S LIT BUTTON (assistantLight.js): a typed act lights the row's own verb for it until a press or the table moves on
  const [lit, setLit] = useState(null);
  useEffect(() => onPressed(() => setLit(null)), []);
  // an act makes the read held of ITS task old (taskDetail.js) - the task last on the table, since a close has put it down by the time
  // the act is told. Forgetting every read let go of the next item's too, just before the walk went on to it (G8). Next is no act
  const actedTid = useRef(null);
  useEffect(() => { if (currentItem?.tid) actedTid.current = currentItem.tid; }, [currentItem]);
  useEffect(() => onPressed((id) => { if (!walkMove(id)) forgetTasks(actedTid.current ?? null); }), []);
  // ...and a write anywhere - an agent, another tab, a sync - makes that task's held read old (all of them, when it names none)
  // ...every task the event's window touched, not the last one's alone (live._merged)
  // ...and the store keeps itself by them, reading again what a write let go (taskDetail.feedTasks)
  useEffect(() => feedTasks(api), []);
  const [continueOn, setContinueOn] = useState(null);  // the walk's Continue: { task, anchor, ref }
  // ...and the owner's notes the Assistant lit it with ("rerun it with these notes: ..."): its box opens holding them, for that task
  const continueNote = useRef(null);
  const noteFor = (tid) => (continueNote.current && Number(continueNote.current.tid) === Number(tid) ? continueNote.current.note : "");
  // pictures sent with the chat line - and any file (the owner, 2026-11-05): the turn names its path; an API AI is handed pictures only
  const pics = usePromptImages({ files: true });
  // ...a line typed while his files upload waits for them, then goes with them (promptImages.useSendWhenUp) - the box every other box is
  const { go: sendTyped, waiting: sendHeld } = useSendWhenUp(pics, () => send());
  // ...A CONTINUE IN THE AGENT PANE (the owner, 2026-10-29: "Continue box should be inside the canvas always"): a Continue for the task on
  // the table - the walk's, or the Assistant's lit with notes - is the task view's own card, in its Agent pane, when it lays its panes
  // (TaskPage claims it, tq-continue-here, at any width); only an item with no task view up leaves it to the card under the item here.
  // The task view's OWN Continue never comes this way (the owner, 2026-11-09): it opens its box on the task, with nothing asked of here
  useEffect(() => {
    if (!continueOn) return;
    const tid = continueOn.task?.TaskId;
    let claimed = false;
    window.dispatchEvent(new CustomEvent("tq-continue-here", { detail: { tid, note: noteFor(tid), claim: () => { claimed = true; } } }));
    if (claimed) { continueNote.current = null; setContinueOn(null); }
  }, [continueOn]);   // eslint-disable-line react-hooks/exhaustive-deps
  // ...and the pane's card says when it presses and if it failed, for the rail's ring (continuingTid)
  useEffect(() => {
    const on = (e) => setContinuingTid(e.detail?.tid ?? null);
    window.addEventListener("tq-continuing", on);
    return () => window.removeEventListener("tq-continuing", on);
  }, []);
  // ...and Close with a note, the same card: what came of it, and the task view's own close behind the button
  const [noteOn, setNoteOn] = useState(null);           // { task, ref, close(note) }
  // ...and the task view's Run another agent closes them: one agent box open at a time
  // SEND TO AGENT ON AN ITEM WITH NO TASK PAGE - an email, an fyi, a report run, a meeting - opens the agent box under it (RunForm.AgentAsk):
  // { item, coding }. Nothing starts until its Start (the owner, 2026-10-23: "you need to write prompt what about the email ... is the issue")
  const [agentOn, setAgentOn] = useState(null);
  useEffect(() => {
    const on = () => { setContinueOn(null); setNoteOn(null); setAgentOn(null); };
    window.addEventListener("tq-next-run", on);
    return () => window.removeEventListener("tq-next-run", on);
  }, []);
  useEffect(() => {
    const on = (e) => { setContinueOn(null); setAgentOn(null); setNoteOn(e.detail); };
    window.addEventListener("tq-close-note", on);
    return () => window.removeEventListener("tq-close-note", on);
  }, []);
  const noteKey = useRef(undefined);
  useEffect(() => {
    if (noteOn && noteKey.current !== undefined && noteKey.current !== current) setNoteOn(null);
    noteKey.current = noteOn ? (noteKey.current ?? current) : undefined;
  }, [current, noteOn]);
  // ...and it belongs to ITS task: Next, or anything else put on the table, takes it away (the owner, 2026-09-30: "you left the
  // input box there after hitting next?? it has to be connected to the task")
  const continueKey = useRef(undefined);
  useEffect(() => {
    if (continueOn && continueKey.current !== undefined && continueKey.current !== current) setContinueOn(null);
    continueKey.current = continueOn ? (continueKey.current ?? current) : undefined;
  }, [current, continueOn]);
  // ...and the agent box goes with its item the same way
  const agentKey = useRef(undefined);
  useEffect(() => {
    if (agentOn && agentKey.current !== undefined && agentKey.current !== current) setAgentOn(null);
    agentKey.current = agentOn ? (agentKey.current ?? current) : undefined;
  }, [current, agentOn]);
  const [emojiEl, setEmojiEl] = useState(null);
  const [speakOnState, setSpeak] = useState(speakOn);
  const [railOpen, setRailOpen] = useState(false);      // on a phone: the rail instead of the chat
  const bodyRef = useRef(null);
  // Polls and state loads can already be in flight when New chat is pressed. Epoching the
  // conversation prevents an old response from painting the archived thread back over the blank one.
  const chatEpoch = useRef(0);
  const resettingRef = useRef(false);
  const turnFlight = useRef(false);       // React state updates after the event; this closes same-tick double submits
  const arrived = useRef(false);          // the page's first arrive is its opening: the address it opened at is kept (keepsPlace)
  const turnsBegun = useRef(0);           // every turn sent, counted: a read sent before one began is older than its answer (readChat)
  const stopRef = useRef(null);           // the Stop beside the dots: aborts the turn being waited on
  // ...only a turn the model is ANSWERING. Next loading the following item is a fetch, not an answer: it showed "Stop"
  // beside the dots after every let-go (the owner, 2026-10-07: "why is there a button though it should just be ...")
  const answering = useRef(false);
  // Pile construction is comparatively expensive. Never let a timer tick and a websocket
  // notification queue duplicate requests in this tab; remember one forced refresh instead.
  const pileFlight = useRef(null);
  const pileForcePending = useRef(false), pileChatPending = useRef(false), pileFlightChat = useRef(true);   // ...and whether the chat rides it (loadPile `chat`)
  const loadPileRef = useRef(null), dockTid = useRef(0);   // ...dockTid: the Assistant's own chat's task, as its read names it (readChatOnce)
  const forcedLoadStartedAt = useRef(0);       // when the last forced pile load began (funnelPile.coveredByReload)
  // the newest write stamp the rail on screen was read after (liveSeq.js) - moved only by a read the rail takes: an older answer never
  // undoes a newer one (refreshPilePresentation), and its stamp does not either
  const pileSeen = useRef({ seq: null, at: 0 });
  const seePile = (data) => { const at = Number(data?.generated_at) || 0; if (at >= pileSeen.current.at) pileSeen.current = { seq: data?.live_seq ?? null, at }; };
  const currentRef = useRef(null); const surfaceRef = useRef(null); const speakRef = useRef(null);
  const only = useRef(null);                                       // "mail" once the owner chose to start with the mail
  const fyiWant = useRef(FYI_PAGE);                                // how many plain FYI the rail asks for whole (funnel.page_fyi)
  // THE CANVAS (2026-09-29): the task view takes the chat body's height, Expand hides the conversation around it, and
  // its X folds it to one line - three pieces of client state; none of them asks the server for anything
  const [bodyH, setBodyH] = useState(0);
  const [expanded, setExpanded] = useState(false);
  const [foldedKey, setFoldedKey] = useState(null);
  // the card browsed open, in words - what "this" means to the next turn (concierge.say open_card)
  const openCardRef = useRef(null);
  const browseRef = useRef(null), openTaskRef = useRef(null), openMsgRef = useRef(null), browseDownRef = useRef(null), browsingRef = useRef(null);
  const openCard = useCallback((label) => { openCardRef.current = label || null; }, []);
  // the table changed: the next item opens un-expanded and unfolded - a NEW item only. A close once emptied the table on the way to
  // the next one, and resetting the fold then drew the task just closed again until the next landed (the owner, 2026-10-05:
  // "the task stayed open and popped back open before closing")
  const tableKey = currentItem?.key || null;
  // ...and never over setup: setupOn mirrors firstRun, which is declared below this line
  const setupOn = useRef(false);
  // WHAT IS ON THE TABLE, by key: the walk's item, or the task opened by name. The advice is read for this key and shown only
  // when it was read for it - the last item's line never stands over the next one
  const onTable = current || cardKey;
  useEffect(() => { setOpening(null); }, [current]);
  useEffect(() => { if (!busy) setOpening(null); }, [busy]);
  useEffect(() => { if (!tableKey) return; setExpanded(false); setFoldedKey(null); }, [tableKey]);
  // ONE ROAD ONTO THE TABLE (2026-10-18): Next, a chip, a rail click, the Board's open, a reopen, a browse card, the card after a
  // receipt or a failed act - every way something reaches the table comes through here, so the rail's "on the table" mark, the
  // advice and the scroll can never disagree. It was six copies, each setting part of it: the rail marked the item before a Board
  // task, the last item's advice stood over the next, and a card that followed a receipt landed under the row (the walk's SEEN).
  //   how: "pile"   the walk's item (null puts the table down)
  //        "card"   a task opened by name - no pile item, so the rail marks nothing
  //        "view"   a page opened on the canvas, the folded item opened again - the walk's item stays, only the view moves
  //        "sync"   the server's word re-read (a reload, another tab, a refresh): the table follows, the view does not jump
  // a new key re-reads the advice and clears the strip's "this changed" (the effect on onTable below); the same key only refreshes
  const pin = useRef(false);            // the card on the table is held at the top of the view (keepTable below)
  // how the next address is written (recordPlace): "push" once the owner goes somewhere, "replace" for the walk and the server
  const navHow = useRef("replace");
  // ...and whether the place now asked for came from the address itself (Back, Forward, a link): that one is never a step of its own
  const urlStep = useRef(false), lastPlace = useRef("");
  // ...and the task Back, Forward or a link ASKED for, until the table is on it: while it loads the table still shows the task he left, and
  // read against the address that was a move to write - walk 5, 2026-11-19: Back landed on the closed task, its slow open had not drawn yet,
  // and the task he was on was pushed again over it, so the arrow seemed to do nothing and the next Back skipped the closed task
  const urlWant = useRef("");
  // ...set the moment the address moves by Back or Forward (a popstate), however busy the page is: until the table reaches that address,
  // nothing is written over it (the in-flight close of walk 5: the landing wrote the drawn task again over the Back he had pressed)
  // byUrl: the open the address asked for is under way (its move may start only once the page is free) - not a move of his own
  const popped = useRef(false), byUrl = useRef(false);
  useEffect(() => { const on = () => { popped.current = true; }; window.addEventListener("popstate", on); return () => window.removeEventListener("popstate", on); }, []);
  const cardRef = useRef(null);
  // every move of the table made HERE, counted: a server word read before one is older than it (readChat, loadPile)
  const tableMoves = useRef(0), seenItems = useRef(new Map());
  // THE WALK HAS ONE OWNER (railwalk, 2026-10-30): which row comes next, which is above and what leaving one does are the server's - the
  // page sends the row it has on screen and draws the answer. `leftKey`: the row a press just left, so its own Advisor read is not made
  const leftKey = useRef(null), pickedRef = useRef(false);
  // `ahead`: the answer filling in the row its press drew (landed) - the stamp stays the press's own, see there
  const putOnTable = useCallback((card, how = "pile", ahead = false) => {
    if (card?.tid && how !== "card") seenItems.current.set(String(card.tid), card);       // ...what a revisit draws at once (pull)
    if (how !== "sync") tableMoves.current += 1;
    if (how !== "view") {
      const item = how === "card" ? null : card || null;
      currentRef.current = item; cardRef.current = how === "card" ? card?.key || null : null;
      setCurrent(item?.key || null); setCurrentItem(item); setCardKey(cardRef.current);
      // ...and the page the chat was answering about is put away with it: the open page's label stood after a task landed by Next,
      // a chip or a receipt, and the chat went on answering about Settings (re-audit, 2026-10-18)
      if (card) openCardRef.current = null;
    }
    if (how !== "sync") pin.current = true;
    // ...and a sync never takes back a step a move has yet to write (the redesign walk, 2026-11-19): Mark done's move to the next task was
    // a step, a rail sync landed before the address was written and made it a replace - the closed task's place was gone, Back went "home"
    // with the next task still drawn, and the arrow and the bar's Back went out with nothing behind them
    else if (navHow.current !== "push") navHow.current = "replace";
  }, []);
  // THE TASK'S OWN RECOMMENDED MOVE (the owner, 2026-11-09: "the agents while running should recommend actions, no assistant" / "assistant/
  // advisor should only be on rail"): on every row but an idea, the one filled button is the field its task and its rail item are served
  // with (`recommended` - the agent's turn and the task's facts), never an Advisor's read. It arrives three ways - the walk's answer, the
  // rail's `current`, the task view's own read - and the newest by the moment it was asked stands (`at`). Nothing waits on an ask for it
  const ownRef = useRef(null), recAt = useRef(new WeakMap()), viewOff = useRef(false);
  const seenAt = (it) => { const m = recAt.current; if (!m.has(it)) m.set(it, Date.now()); return m.get(it); };
  // ...an idea by the item on the table (its rail key is a processing key like any row's), or by a key that says so
  const ideaOn = (key) => isIdea(currentRef.current?.key === key ? currentRef.current : key);
  const noteOwn = useCallback((key, rec, at = Date.now()) => {
    if (!key || ideaOn(key) || key !== (currentRef.current?.key || cardRef.current)) return;
    if (ownRef.current?.key === key && ownRef.current.at > at) return;
    ownRef.current = { key, at, rec: rec || null };
    const pick = ownPick(rec, key), r = roundRef.current;
    setAdvice((was) => (was && pick && was.for === key && was.by === pick.by && was.verb === pick.verb && was.label === pick.label && was.why === pick.why ? was : pick));
    setReadFor((was) => (was?.key === key && was.round === r ? was : { key, round: r }));
  }, []);
  // the chat body's height is the task view's (CanvasItem): measured, never guessed, and re-measured with the window
  useEffect(() => {
    const el = bodyRef.current;
    if (!el || typeof ResizeObserver === "undefined") return undefined;
    const ro = new ResizeObserver(() => setBodyH(el.clientHeight));
    ro.observe(el); setBodyH(el.clientHeight);
    return () => ro.disconnect();
  }, [walk]);
  // Expand shows the view alone: the body scrolls it into place
  useEffect(() => { if (expanded) bodyRef.current?.querySelector(".tq-canvas-live")?.scrollIntoView({ block: "start" }); }, [expanded]);
  const pileRef = useRef(null);
  // the rails as the server sent them, by revision: each read names the newest, and is answered with what moved from it (railBook)
  const rails = useRef(null); rails.current ||= railBook();
  const pendingPile = useRef(null), pileLoads = useRef(0);   // the rail still riding behind the card on the table (landed)

  // one turn of the assistant, streamed: tool calls show under the dots as they happen, `done` is the answer
  const turnOnce = useCallback(async (body) => {
    turnsBegun.current += 1;
    setWork([]); setWords(""); setSteps([]);
    // EVERY WALK MOVE IS ONE POST TO /api/walk/* (railwalk, 2026-10-30): a row opened by key, the row below, the row above, the top, a close -
    // never the stream, which words a turn around a move instead of making it
    const walkRoute = { next: body.key ? "open" : "next", back: "back", start: "start", leave: "leave", section: "open" }[body.mode];
    // ...the LIGHT answer (the owner, 2026-11-06: Next turns blue as soon as the move saves): the move and the walk's word, never the rail
    // rebuilt for it - that rail is read behind the answer (landed), and the press after it is free at once
    if (walkRoute) return (await api.post(`/api/walk/${walkRoute}`, { key: body.key || null, from_key: body.from_key || null, press: body.press || null,
      read: body.read || [], fyi: fyiWant.current, since: rails.current.since(), light: true, ...(body.have ? { have: body.have } : {}), ...(body.level ? { level: body.level } : {}), ...(body.how ? { how: body.how, note: body.note || null, until: body.until || null, pressed: body.pressed || null } : {}),
      ...(body.away ? { away: true } : {}), ...(walkRoute === "open" && body.key && body.back ? { back: true } : {}) })).data;
    const stop = new AbortController(); stopRef.current = stop;
    const plain = async () => {
      const endpoint = body.mode === "open" ? "/api/concierge/open" : "/api/concierge/say";
      return (await api.post(endpoint, body.mode === "say" ? { text: body.text, key: body.key, images: body.images || [], ...(body.view ? { view: body.view } : {}) } : {})).data;
    };
    // The public demo is intentionally a local script. Do not even attempt the streaming AI
    // endpoint: its invented threads should never look like a model is working behind the page.
    if (DEMO) return plain();
    const token = localStorage.getItem("taskuary_token");
    const res = await fetch("/api/concierge/stream", { method: "POST", signal: stop.signal, headers: { "Content-Type": "application/json", "X-Taskuary-Tab": TAB, ...fyiHeaders(), ...(token ? { "X-Taskuary-Token": token } : {}) }, body: JSON.stringify(body) });
    if (!res.ok) {
      // An old server may not have the streaming door. A selection conflict is authoritative:
      // replaying it through the plain endpoint would submit the same navigation twice.
      if ([404, 405, 501].includes(res.status)) return plain();
      let payload = null;
      try { payload = await res.json(); } catch { /* retain the HTTP status */ }
      const error = new Error(typeof payload?.detail === "string" ? payload.detail : `${ASSISTANT_NAME} could not take that (${res.status})`);
      error.response = { status: res.status, data: payload || {} };
      throw error;
    }
    if (!res.body) return plain();                    // the static demo, or an older server: the plain door
    const answer = await readTurn(res.body, (ev) => {
      // the words as the model writes them (agents.spoken: never its CALL line) - drawn at once, replaced by the answer
      if (ev.type === "words") { setWords(String(ev.detail || "")); return; }
      // ...and the steps it takes looking into the app's own trouble (troubleshoot.py), drawn as the general agent's are
      if (ev.type === "steps") { setSteps(Array.isArray(ev.detail?.steps) ? ev.detail.steps : []); return; }
      if (ev.type === "error") {
        setWords("");
        const error = new Error(ev.error || `${ASSISTANT_NAME} could not answer.`);
        error.code = ev.code; error.detail = ev.detail;
        throw error;
      }
      // only real work shows under the dots - a command, a read, a call - never the CLI's own housekeeping
      if (ev.type === "tool_call" && !/^(ToolSearch|TodoWrite|TaskCreate|TaskUpdate|TaskList|Skill)$/.test(ev.name || ""))
        setWork((w) => [...w, `${ev.name || "tool"} ${toolTarget(ev.detail?.args).slice(0, 90)}`].slice(-6));
    });
    setWords(""); setSteps([]);
    if (answer) { setWork([]); return answer; }
    throw new Error(`${ASSISTANT_NAME} stopped without an answer.`);
  }, []);
  // ...answered, refused or stopped, a turn he typed can change what the sync caption shows (wrote.js) - a walk's move (a row opened, Next,
  // Back, a close) changes nothing it shows, and asked the sync status again at every press
  const turn = useCallback(body => turnOnce(body).finally(() => { if (body?.mode === "say") noteWrite(); }), [turnOnce]);

  const loadState = useCallback(async () => {
    const epoch = chatEpoch.current;
    const { data } = await api.get("/api/concierge");
    if (epoch !== chatEpoch.current) return null;
    // ...keeping what the canvas opened locally meanwhile - a browse card or a task opened before the conversation came
    // back was wiped by it (a sidebar button pressed while the page loads)
    setState(data); setMsgs((cur) => [...settledHistory(data.messages, data.current?.key || null), ...cur.filter((m) => m.role === "browse" || /^t\d/.test(String(m.id)))]);
    // Current is the server's persisted, validated word (PW-162) - never inferred from the last card in the
    // transcript: a handled item stays readable history and is not revived as live work, and an invalid
    // Current comes back null with nothing chosen in its place.
    putOnTable(data.current || null, "sync");
    return data;
  }, [putOnTable]);
  // A decision can schedule the next card a few hundred milliseconds later. Those callbacks
  // belong to the conversation that scheduled them: New chat must cancel them, or the archived
  // walk starts advancing inside the new blank conversation without the owner asking anything.
  const deferredChat = useRef(new Set());
  // ...and while one is out the walk is mid-move: a typed "next" answers, then puts its row up a moment later - Next and Back grey till it has
  const [deferring, setDeferring] = useState(false);
  const deferInChat = useCallback((fn, delay) => {
    // Auto-advance is one intention, not a queue. A card callback and a live pile event can both
    // notice the same transition; retaining both timers makes two /next calls and persists the
    // same Assistant answer twice. The newest transition supersedes the older scheduled read.
    for (const pending of deferredChat.current) clearTimeout(pending);
    deferredChat.current.clear();
    const epoch = chatEpoch.current;
    // ...and the dots stand until what it runs has answered (the owner, 2026-10-30: "nothing shows ... until the first 4 of the fyi come onto
    // the canvas. add a ..."): cleared as the timer fired, they went before the walk had even read which item comes next - seconds on a big
    // home, with nothing on the canvas
    const timer = setTimeout(async () => {
      deferredChat.current.delete(timer);
      // ...but not where it found the walk already at work (a close's own surface in flight): that walk ends the dots itself (surface), and
      // clearing them here blinked them off and on between the put-down and the next item
      try { if (epoch === chatEpoch.current && !resettingRef.current) await fn(); } finally { if (!turnFlight.current) setNextComing(false); setDeferring(deferredChat.current.size > 0); }
    }, delay);
    deferredChat.current.add(timer); setDeferring(true);
    return timer;
  }, []);
  const cancelDeferredChat = useCallback(() => {
    setNextComing(false); setDeferring(false);
    for (const timer of deferredChat.current) clearTimeout(timer);
    deferredChat.current.clear();
  }, []);
  useEffect(() => cancelDeferredChat, [cancelDeferredChat]);
  // Provider messages can arrive while this conversation is already open. The server writes
  // the resulting correction (for example, "you replied in WhatsApp; draft removed") into the
  // durable conversation, so read new turns on every freshness check -- not only when an agent
  // watcher event happens to accompany them.
  // The live socket carries no event for these turns (store.add_comment pokes nothing), so this read
  // runs on the 30 s tick even while the socket is up - the pile beside it does not need to.
  const readChatOnce = useCallback(async (epoch) => {
    const turns = turnsBegun.current, moves = tableMoves.current, mid = turnFlight.current;
    const { data: st } = await api.get("/api/concierge");
    dockTid.current = Number(st.task?.TaskId) || 0;
    if (epoch !== chatEpoch.current || resettingRef.current) return false;
    // ...but never a new line over a move: read before its answer, the server's line for it is not the line drawn at its press - pushed under
    // it, the table scrolled out of view for a moment (the stress walk's blank canvas, ~1 in 100 presses). The next read, at rest, brings them
    setMsgs((m) => mergeDurableTurns(m, st.messages || [], { append: !mid && !turnFlight.current && moves === tableMoves.current }).messages);
    // WHERE THE WALK IS, from the same answer: a hand-off started or ended somewhere else (a second tab, the phone's own
    // "stop") - kept as state only; it locks nothing here (2026-10-23)
    setState((s) => (s && JSON.stringify(s.handoff) !== JSON.stringify(st.handoff) ? { ...s, handoff: st.handoff || null } : s));
    // ...AND WHICH AIs THERE ARE (the first-run walk, 2026-11-15: Claude was connected in setup, and the rail went on saying "No AI is
    // connected ... Connect an AI" - the list read once, when the page opened, before there was one)
    setState((s) => (s && picksOf(s.providers) !== picksOf(st.providers) ? { ...s, providers: st.providers || [] } : s));
    // ...AND WHAT IS ON THE TABLE, from the same answer. The walk can be driven from somewhere
    // else - a phone chat holding the handoff, another tab - and this one followed the WORDS while
    // its rail went on ringing whatever the desk itself last put up: the chat showed four fyis and
    // the rail ringed the report before them (the owner, 2026-09-22: "it's out of sync again while
    // talking to assistant on whatsapp"). Current is the server's persisted, validated word
    // (PW-162) wherever it is read; never while a turn of ours is in flight, because that answer
    // is the newer truth and the poll would drag the table back a step.
    // ...and not over a task the owner opened by name here: the walk's Current is not what this tab is showing then
    // ...nor from a read sent before a turn that has answered since: it was taken before that turn moved the table, and dragged a
    // cold link's task back to the item before it (a link's pull outran the boot's own read, found by the perf pass, 2026-10-20)
    // ...NOR FROM A READ SENT WHILE A TURN WAS IN FLIGHT, OR BEFORE THE TABLE MOVED HERE (the owner, 0.3.9.21: "I clicked on task 1171 and
    // it jumped back to the deep dive one, then right back"). A rail click draws its task at once and its pull runs for seconds on a real
    // brain; a live event mid-pull read the conversation while the server still had the old task as Current, that answer came back after
    // the pull had landed, and it put the old task back up until the next read. The latest click wins: only a read sent after it may move it.
    if (!turnFlight.current && !cardRef.current && !mid && moves === tableMoves.current) {
      const said = st.current || null;
      // ...and the walk beside the rail with it: the phone moved the one walk (Q5), so Back and the prepared Next are read for the row it is on now
      if (turns === turnsBegun.current && (said?.key || null) !== (currentRef.current?.key || null)) { putOnTable(said, "sync"); loadPileRef.current?.(true); }
    }
    return true;
  }, [putOnTable]);
  // ONE CONVERSATION READ AT A TIME (coalesce.js): every chat-changed event, the tick, an arrive and each pile read asked
  // again on its own, and behind a stalled server they stacked up (2026-10-23). A call while one runs shares the one re-read after it
  // - which captures the turn and the table as they stand when IT is sent, so the guards above hold as before.
  const readChatRef = useRef(readChatOnce); readChatRef.current = readChatOnce;
  const chatReads = useRef(null);
  chatReads.current ||= coalesce((epoch) => readChatRef.current(epoch));
  const readChat = useCallback((epoch = chatEpoch.current) => chatReads.current.run(epoch, epoch), []);
  // `chat`: the Assistant's chat read behind the rail (the tab coming up, a reload he asked for). A RAIL READ A WRITE WOKE IS THE RAIL'S ALONE
  // (reloadFor; the walk of 2026-12-10): every agent's every write, and the read behind each task opened, read the whole chat again - its
  // history, its AIs, the walk's place - waiting out the rail's build first. The chat is read when the chat moves (chat-changed, its own lines)
  // `wait`: the read must hold a write of his own, so it waits for the build that has it (the server's `force`). A read a write of somebody
  // else woke never waits behind a build (funnel.pile `wait`): it is answered with the rail last built, and that build's end wakes it again
  const loadPile = useCallback(async (force = false, chat = true, wait = force) => {
    if (resettingRef.current) return;
    if (pileFlight.current) {
      if (force) { pileForcePending.current = true; pileChatPending.current ||= chat; }
      else if (chat && !pileFlightChat.current) readChat().catch(() => {});      // ...the read on its way brings no chat: read beside it
      return pileFlight.current;
    }
    pileFlightChat.current = chat;
    const epoch = chatEpoch.current;
    // The optional `current` response belongs to this exact key. A click can put B on the table
    // while the request for A is in flight; that older response may still refresh the rail, but it
    // must never replace or clear B.
    const requestedCurrentKey = currentRef.current?.key || null, requestedMoves = tableMoves.current;
    pileLoads.current += 1;                    // a rail still riding behind a card is older than this read (landed)
    if (force) forcedLoadStartedAt.current = Date.now();
    const askedAt = Date.now();
    const request = (async () => { try {
      // the key we are holding rides along, so the server can say whether it is still a thing
      const early = !requestedCurrentKey && !force && fyiWant.current === FYI_PAGE ? earlyRail() : null;
      const ask = async (since) => (!since && early && await early) || (await api.get("/api/funnel/pile", { params: {
        ...(requestedCurrentKey ? { current: requestedCurrentKey } : {}),
        fyi: fyiWant.current,
        ...(force && wait ? { force: 1 } : {}),
        ...(since ? { since } : {}),
      } })).data;
      // ...said against a rail this page no longer holds, it is read whole
      const data = rails.current.take(await ask(rails.current.since())) || rails.current.take(await ask(null));
      if (epoch !== chatEpoch.current || resettingRef.current) {
        pileForcePending.current = pileChatPending.current = true;
        return null;
      }
      const captured = walkOf(data);
      seePile(data);
      pileRef.current = refreshPilePresentation(pileRef.current, data);
      setPile((p) => refreshPilePresentation(p, data)); setPileRead(true);
      if (chat && !(await readChat(epoch))) return;
      // ...and the Assistant SAYS NOTHING OF A TASK UNASKED, not even aloud (the owner, 2026-11-10: "the agents don't tell the assistant
      // anything unless you ask assistant questions"): an agent that asked and a new mail on the table's thread are on its row and its task
      // ...the item on the table is live: an agent that stops and starts again changes what its row and card say
      // ...and when the server says the key is GONE - the reply was sent, the task closed, it was swept -
      // the table clears itself instead of showing a draft that is no longer waiting on anybody.
      {
        const cur = currentRef.current;
        // ...nor the same key put up again since (A, B, A): the table was moved here after this read was sent
        if ((cur?.key || null) !== requestedCurrentKey || requestedMoves !== tableMoves.current) return captured;
        // Starting from Tasks/Board changes msg:<mid> into agent:<tid>. The old key is correctly
        // absent, but the task is not gone: prefer its working row before clearing the table.
        const fresh = currentItemFromPile(cur, data);
        if (fresh) {
          // an update about Current is never a line the chat writes by itself, nor says aloud: the card refreshes in place
          const newer = fresh.mid && cur.mid && fresh.mid !== cur.mid;
          const refreshed = refreshCurrentPresentation(cur, fresh);
          if ("recommended" in fresh) recAt.current.set(fresh, askedAt);
          if (newer || refreshed !== cur) putOnTable(refreshed, "sync");
          // ...and the row's own recommended move as this rail read it (funnel's `current.recommended`): an agent that finished fills Mark done
          if ("recommended" in fresh) noteOwn(fresh.key, fresh.recommended, askedAt);
        }
      }
      return captured;
    } catch (error) {
      // membership still settling behind a write: ask again in a moment rather than freeze on stale rows
      if (isCoveragePending(error)) setTimeout(() => loadPileRef.current?.(force, chat), 1200);
      else setPileRead(true);                 // a failed read draws what it drew before; the retry fills it in
      return null; /* the live event or safety timer will retry */
    }
    finally {
      pileFlight.current = null;
      if (pileForcePending.current && !resettingRef.current) {
        const again = pileChatPending.current; pileForcePending.current = pileChatPending.current = false;
        queueMicrotask(() => loadPileRef.current?.(true, again));
      }
    } })();
    pileFlight.current = request;
    return request;
  }, [readChat, putOnTable, noteOwn]);
  useEffect(() => { loadPileRef.current = loadPile; }, [loadPile]);
  // the FYI band asks for its next page - opened, or its "N more fyi" scrolled into view. One ask at a time; the cached rail
  // answers it (no force), and a read already in flight is followed by one that carries the bigger page.
  const morePending = useRef(false);
  const moreFyi = useCallback(() => {
    if (morePending.current || !fyiTail(pileRef.current).length) return;
    morePending.current = true;
    fyiWant.current += 4 * FYI_PAGE;
    Promise.resolve(pileFlight.current).catch(() => {}).then(() => loadPileRef.current?.()).finally(() => { morePending.current = false; });
  }, []);
  // FeedView's initial filter is the unfiltered JSON object below. Treat that as the
  // starting state instead of a change: otherwise mount starts the normal cached read,
  // then immediately queues a forced second rebuild for the exact same scope.
  const sharedFilter = useRef("{}");
  const inventoryFilterChanged = useCallback((filter) => {
    if (sharedFilter.current === filter) return;
    sharedFilter.current = filter;
    only.current = filter === '{}' ? null : `view:${filter}`;
    loadPileRef.current?.(true);
  }, []);
  useEffect(() => { currentRef.current = currentItem; }, [currentItem]);
  useEffect(() => { loadState().catch((e) => setErr(errText(e))); }, [loadState]);
  // THE FILLED BUTTON OF THE ITEM ON THE TABLE, read when the table changes - nothing on the rail moves for it (spec 2026-10-12)
  const readAdvice = useCallback(async (key, keep) => {
    const r = roundRef.current;
    if (!keep) setAdvice(null);                     // a new item starts with no line, never the last item's
    if (!key) return;
    // EVERY OTHER ROW FILLS ITS TASK'S OWN MOVE AND ASKS THE ADVISOR NOTHING (noteOwn): what the item on the table or a read of its task
    // already says stands at once - a press's row waits on no read - and where neither says yet, the task view's own first read brings it
    // (watchRecs). Asked for here only where no view will read the task: an item folded away, or a card that is no task view
    if (!ideaOn(key)) {
      if (ownRef.current?.key !== key) ownRef.current = null;
      const it = currentRef.current?.key === key ? currentRef.current : null, tid = Number(it ? it.tid : /^task:(\d+)$/.exec(key)?.[1]) || 0;
      if (it && "recommended" in it) noteOwn(key, it.recommended, seenAt(it));
      const h = tid && heldTask(tid) ? recRead(tid) : null;
      if (h) noteOwn(key, h.rec, h.at);
      const own = ownRef.current;
      if (own) {
        const pick = ownPick(own.rec, key);
        setAdvice((was) => (was && pick && was.for === key && was.by === pick.by && was.verb === pick.verb && was.label === pick.label && was.why === pick.why ? was : pick));
        setReadFor((was) => (was?.key === key && was.round === r ? was : { key, round: r }));
        return;
      }
      if (!tid) noteOwn(key, null, 0);
      else if (viewOff.current || !(it ? showsTask(it, cardFor(it)) : true)) prefetchTask(api, tid);
      return;
    }
    // AN ADVISOR IDEA'S ROW FILLS NO BUTTON (the owner, 2026-11-15: "remove the entire advisor from buttons thing"): nothing is asked -
    // its decision is the one for a key nothing is decided on, and the strip's quiet pick lights Next as it does for any of them
    setAdvice(adviceRead({ none: "nothing" }, key).advice); setReadFor({ key, round: r });
  }, []);
  // ...re-read when the table changes AND when the card on it refreshes (a reply landing keeps the key and moves the
  // revision: the old pill must go)
  // ...and when its lane moves (an agent continued is at work: its "waiting on you" line must go)
  useEffect(() => { readAdvice(onTable); setChanged(null); }, [onTable, readAdvice]);
  // ...the walk's answer filling in the row its press drew brings the row's field with it (present_turn's item), under the same key
  useEffect(() => { if (currentItem && "recommended" in currentItem) noteOwn(currentItem.key, currentItem.recommended, seenAt(currentItem)); }, [currentItem, noteOwn]);   // eslint-disable-line react-hooks/exhaustive-deps
  // ...and every read of the task on the table - the view's own on mount, after an act, on a write anywhere - is the newest word on it
  useEffect(() => watchRecs((tid, r) => {
    const it = currentRef.current, key = it?.key || cardRef.current;
    if (key && (Number(it ? it.tid : /^task:(\d+)$/.exec(key)?.[1]) || 0) === tid) noteOwn(key, r.rec, r.at);
  }), [noteOwn]);
  // ...the SAME item's revision or lane, that is: a new item is read by the effect above, and this
  // one fired on the same render as a second read of it - three reads of /api/advice a press of Next (the overnight walk, 2026-10-26)
  const revFor = useRef(null);
  useEffect(() => {
    const k = currentItem?.key || null, was = revFor.current; revFor.current = k;
    if (onTable && k && k === was) readAdvice(onTable, true);
  }, [currentItem?.key, currentItem?.view_revision, currentItem?.lane]);   // eslint-disable-line react-hooks/exhaustive-deps
  // ...and after EVERY press on the item, once it settles: the revision covers what an act leaves (advisor.revision - a draft sent,
  // an act refused), so a line judged before the Send is never read back over its "Sent" (2026-10-19)
  const onTableRef = useRef(null);
  useEffect(() => { onTableRef.current = onTable; }, [onTable]);
  // ...except Next: it puts the item down, and the read went for the item being left a moment before the next one's own (overnight walk)
  // ...nor a press that put its item down (leftKey: an FYI batch's "All read, next", a close): the walk is reading the next one's - nor
  // Back, which moves the table the other way (walkMove)
  // ...nor one the table moved off while it ran: the item drawn at its press (an FYI batch's next batch) was read as it came up
  const pressOn = useRef(null);
  useEffect(() => onPressing(() => { pressOn.current = onTableRef.current; }), []);
  useEffect(() => onPressed((id) => {
    const k = onTableRef.current, on = pressOn.current; pressOn.current = null;
    if (k && !walkMove(id) && leftKey.current !== k && (!on || on === k)) readAdvice(k, true);
  }), [readAdvice]);
  // ONE GESTURE, ONE ITEM (2026-10-25): a double-click on Mark done closed two tasks - the close drew the next task up at its press
  // and the second click landed on that task's own Mark done. Every press on the canvas, the row under it and the menus
  // they open is held to the item it lands on (actionRow.aimed): the view under the pointer, else what is on the table. The second click
  // of a double-click, or a press within one press of the last, on another item does nothing at all. The rail is never held - a row
  // clicked is the owner naming the item. Captured on the window, so no card's own handler sees a press that is not one.
  useEffect(() => {
    const gate = (e) => {
      const b = e.target?.closest?.("button, [role=button], [role=menuitem]");
      if (!b || b.closest("[data-tq-rail]") || !b.closest(".tq-asst-col, [role=menu], .MuiPopover-paper")) return;
      const item = b.closest("[data-tq-canvas-item]")?.getAttribute("data-tq-canvas-item") || currentRef.current?.key || "";
      if (!aimed(item, e)) { e.stopPropagation(); e.preventDefault(); }
    };
    window.addEventListener("click", gate, true);
    return () => window.removeEventListener("click", gate, true);
  }, []);
  // ARRIVING (welcome.arrive): the page opening, or the window coming back into focus, is the owner sitting down - the
  // first time on a new day, or after a long gap, the chat opens with the day in a breath. Leaving is noted too, so "what
  // came in while you were away" counts from when they actually went. Code on the server, never a model; a miss is silent.
  useEffect(() => {
    if (!active) return undefined;
    let last = 0;
    const arrive = (leaving = false) => {
      if (!leaving && Date.now() - last < 60_000) return;
      if (!leaving) last = Date.now();
      const opening = !leaving && !arrived.current; if (!leaving) arrived.current = true;
      // ...and a new opener comes up with nothing on the table (the owner, 2026-11-01): the server put the walk down (welcome._clear_walk),
      // and the row the page still held kept "on the table" on the rail under the greeting
      api.post("/api/concierge/arrive", { leaving, keep: keepsPlace({ opening, hash: window.location.hash }) }).then(({ data }) => {
        if (data?.cleared && !turnFlight.current) { putOnTable(null, "sync"); setFoldedKey(null); loadPileRef.current?.(true); }
        if (data?.said || data?.drawn) readChat().catch(() => {});
      }).catch(() => {});
    };
    const back = () => { if (document.visibilityState !== "hidden") arrive(false); };
    const away = () => arrive(true);
    arrive(false);
    window.addEventListener("focus", back); window.addEventListener("blur", away);
    document.addEventListener("visibilitychange", back);
    // a greeting held for the startup catch-up (welcome.py: it said "nothing new came in" while the mail was still being read, B4):
    // the server says when the mail is in, and the page asks again - past the minute's throttle, which the catch-up can beat
    const off = onLive(["arrive"], (ev) => { if (ev?.type === "arrive") { last = 0; arrive(false); } });
    return () => { off(); window.removeEventListener("focus", back); window.removeEventListener("blur", away); document.removeEventListener("visibilitychange", back); };
  }, [active, readChat, putOnTable]);
  // Writes push an event and force one fresh rebuild. The timer is only a disconnected-socket
  // safety net: rebuilding this multi-source pile every five seconds starved Board, Tasks and
  // Past chats behind work whose answer had not changed.
  // The tab becoming active is a full read, the live listener off until then. After it the rail and the chat are read when a write says so
  // (feed-changed, task-changed, chat-changed - and hello, the socket back or the window shown again). The one change no write announces is a
  // Later coming due, read at its moment (funnelPile.nextBack): a tick read the chat every 30 s and the rail every five minutes for it
  // ...AT MOUNT THE CHAT IS loadState's READ, asked beside the rail's: the rail's read asked it a second time, waiting for the rail first
  const cameUp = useRef(false);
  useEffect(() => { const again = cameUp.current; cameUp.current = true; if (active && document.visibilityState !== "hidden") loadPile(false, again); }, [active, loadPile]);
  const backDue = nextBack(pile?.items);
  useEffect(() => {
    if (!active || !backDue) return undefined;
    const t = setTimeout(() => loadPile(false), Math.min(2 ** 31 - 1, Math.max(1000, backDue - Date.now() + 1000)));
    return () => clearTimeout(t);
  }, [active, backDue, loadPile]);
  // A TURN FROM THE PHONE shows here as it happens: the dots while WhatsApp is being answered, and the words the
  // moment they are sent - it used to wait for the 30 s tick (the owner, 2026-09-24: "it takes 20 seconds from when
  // message is responded to in whatsapp to show up on the assistant")
  const [phoneBusy, setPhoneBusy] = useState(false);
  const [mailReading, setMailReading] = useState(false);
  // set up when the page opened? then the canvas IS the setup until its walk starts (FirstRun.jsx); never in the demo
  const [firstRun, setFirstRun] = useState(false), [setupTodo, setSetupTodo] = useState("");
  setupOn.current = firstRun;
  const setupRef = useRef(null);
  // SETUP IS NOT LOST (W2, the 2026-10-21 UI audit): a page or a task opened during setup is drawn OVER it - setup stays mounted, hidden,
  // on the step and the card it was on - and the rail's steps, the Setup chip and Chat take what is over it away. Before, a page opened
  // from the sidebar replaced setup, and only a reload brought it back; a task picked in Search or made on New never opened at all.
  const [overSetup, setOverSetup] = useState(false);                // a task or a message opened by name during setup
  const backToSetup = useCallback(() => { setOverSetup(false); browseDownRef.current?.(); }, []);
  useEffect(() => { if (!firstRun) setOverSetup(false); }, [firstRun]);
  useEffect(() => {
    if (!firstRun) return undefined;
    window.addEventListener("tq-setup-go", backToSetup); window.addEventListener("tq-setup-back", backToSetup);
    return () => { window.removeEventListener("tq-setup-go", backToSetup); window.removeEventListener("tq-setup-back", backToSetup); };
  }, [firstRun, backToSetup]);
  useEffect(() => {
    // the static demo has no first run: its top-bar Setup says how to install Taskuary (setup() below), and nothing more
    if (DEMO) {
      const show = () => setupRef.current?.();
      window.addEventListener("tq-first-run", show);
      return () => window.removeEventListener("tq-first-run", show);
    }
    // ...only an install with nothing sorted yet opens ON it: one already reading mail opens on its day, and the cards are a press away
    // ...until the owner FINISHES it (Finish setup / Walk me through my tasks): it used to end itself on the first sorted email and
    // leave a half-made day under a lone button (the owner, 2026-10-15). An install that was working before is finished (settle_existing),
    // and a server that does not say (an older one) is never read as "not finished": only an explicit false opens setup
    const show = () => setupRef.current?.();                    // the top bar's setup chip asks for the cards
    // what is next, for the rail - read again whenever the first run moves a step (FirstRun fires tq-setup-changed)
    // ...and the first read answers both: the open and the rail's todo were two GETs of the same answer at every start (the overnight
    // setup walk, 2026-10-26)
    // ...and the read is setup's one shared read (firstRunState.js): every answer setup's canvas and rail take moves the todo too
    // ...and a #task link opens its task over setup (the owner, 2026-11-08): read before setup said it was open, it landed under the canvas,
    // the agent's question on it out of reach
    readFirstRun().then((data) => { if (!(data?.step && data.dismissed === false)) return; setFirstRun(true); if (opensTask(window.location.hash)) setOverSetup(true); }).catch(() => {});
    const offRead = onFirstRun((data) => setSetupTodo(data?.todo || ""));
    const todo = () => readFirstRun().catch(() => {});
    window.addEventListener("tq-first-run", show); window.addEventListener("tq-setup-changed", todo);
    return () => { offRead(); window.removeEventListener("tq-first-run", show); window.removeEventListener("tq-setup-changed", todo); };
  }, []);       // the launch still reading the mail (TodayActivity): the counts wait
  useEffect(() => onLive(["chat-changed"], (ev) => {
    setPhoneBusy(!!ev?.thinking);
    readChat().catch(() => { /* the tick reads again */ });
  }), [readChat]);
  // ...AND A LINE FILED ON THE ASSISTANT'S OWN CHAT BY NO TURN OF THIS PAGE (a correction after a message answered elsewhere) is pushed as every
  // chat's lines are (run-tail, store.add_comment): read then. It used to reach the page only by riding behind every rail read, whatever woke
  // that. A turn of this page's brings its own lines with its answer
  useEffect(() => onLive("run-tail", (ev) => { if (ev?.type !== "hello" && !turnFlight.current) readChat().catch(() => {}); },
    { wait: 600, max: 3000, only: (ev) => !!dockTid.current && !!taskIdsOf(ev)?.includes(dockTid.current) }), [readChat]);
  // a sync lands rows several times a second; one forced rebuild after the burst, not one per row -
  // and a CEILING, because a run that keeps talking pushed the trailing timer out indefinitely and
  // left the pile on its 30-second safety poll (2026-09-10 audit).
  // ...and not at all when a forced load already began after the newest event: the turn that
  // caused the write reloaded the rows itself, and this was the fourth full build of one press
  // ...nor when the rail on screen was read after every write of the burst (their stamps, liveSeq.js): the press's own answer held it -
  // and a read already on its way is waited out first, since it may be the one that holds them (a start read twice, the load-once pass)
  // ...and it reads the rail, never the Assistant's chat behind it (loadPile `chat`): the chat's own listener reads that, the socket back too
  const reloadFor = useCallback((meta) => {
    const stale = () => !coveredByReload(meta, forcedLoadStartedAt.current) && !covers(pileSeen.current.seq, meta);
    if (!stale()) return;
    const flight = pileFlight.current;
    if (!flight) { loadPile(true, false, false); return; }
    flight.catch(() => {}).then(() => { if (stale() && !resettingRef.current) loadPile(true, false, false); });
  }, [loadPile]);
  useEffect(() => {
    if (!active) return undefined;
    // ...AND ONLY THE PAGE'S OWN PRESSES WAIT (the owner, 2026-10-27: "yes" to the intake walk's ~2 s from an arrival to its row, 1.5 s of
    // it this wait): a burst of nothing but this tab's writes waits for the press's answer, which brings the rows; anything else - a new
    // arrival, a drafter finishing, another tab - is read at once, at most once a second while a sync keeps landing
    return onLive(["feed-changed", "task-changed"], (ev, meta) => reloadFor(meta),
      { wait: (ev) => (mine(ev) ? 1500 : Math.max(0, forcedLoadStartedAt.current + 1000 - Date.now())), max: 5000 });
  }, [active, reloadFor]);
  // ...but THE ITEM ON THE TABLE is read at once: its agent asking is the one change the owner is looking at, and the burst's 1.5s
  // left its rail row saying "working" under a header that already said it waited on them (G7, 2026-10-20)
  useEffect(() => {
    if (!active) return undefined;
    return onLive("task-changed", (ev, meta) => {
      const tid = Number(currentRef.current?.tid) || 0;
      if (tid && taskIdsOf(ev)?.includes(tid)) reloadFor(meta);
    }, { wait: 150, max: 600 });
  }, [active, reloadFor]);
  // ...but only once there IS a conversation: on the empty welcome it scrolled "Good morning" and the
  // day's meetings off the top of the screen (the owner, 2026-09-23: "this is cutting off the top")
  // ...on a NEW line, not on a line's own state changing: browsing (a chip, a card, Back) rewrites its line in place, and
  // pinning the bottom there threw the card you had just opened out of view (the canvas redesign, 2026-09-29)
  const holdBottom = useRef(false);        // a browse card is being read from its top
  // THE END OF THE THREAD, WHEN A TASK VIEW ENDS IT, IS THAT VIEW'S TOP (the owner, 2026-10-18: "top is not high enough ... should it
  // not fill the entire screen"): the view is the body's height, so scrolled to the bottom it stood ~30px low under a strip of the
  // line before it. Its top meets the body's top instead - the same place the pin puts it.
  // STUCK: the thread was put at its end and nobody has scrolled it since. The thread growing then keeps it there however much it
  // grows - a reload drew the chat, then the task view, 285px at once, and the observer's "within 240px of the end" let go of it, so
  // the answer the reload was for sat under the fold (the 2026-10-19 UI walk)
  const stuck = useRef(true);
  const anchor = useRef(null);          // where the card on the table last stood for him, once the pin let go (the observer below)
  // ...unless a line was said AFTER the view (the owner, 2026-10-28: a phone's answer sat under the chat box): a one-line answer under
  // a tall view is less than toEnd's 48px, and putting the view's top up put the answer below the fold
  // ...and the "…" of a move in flight is no line said (the owner, 2026-11-05: "try to smooth"): read as one after the card, a Send and close or
  // Mark done threw the body to its end the moment the dots came - the card jumped up 50px, then the next one drew back at the top. The dots
  // wait under the card's floor (assistantView.css .tq-canvas-live) and the card holds still until the next one draws in its place
  const lastSaid = (el) => [...el.querySelectorAll(".tq-msg:not(.tq-welcome-msg):not(.receipt)")].pop() || null;
  const saidAfter = (live, said) => !!live && !!said && !live.contains(said) && !!(live.compareDocumentPosition(said) & Node.DOCUMENT_POSITION_FOLLOWING);
  // A CARD PUT ON THE TABLE IS PUT THERE, not slid there (the owner, 2026-11-05: "try to smooth"): the body scrolls smoothly for the owner's
  // reading, and the next task drew a line low under the one put down, then slid up to its place - the card's own placing goes at once
  const placeAt = (el, top) => { el.style.scrollBehavior = "auto"; el.scrollTop = top; el.style.scrollBehavior = ""; };
  const toEnd = (el) => {
    const live = [...el.querySelectorAll(".tq-canvas-live")].pop(), box = el.getBoundingClientRect(), r = live?.getBoundingClientRect(), said = lastSaid(el);
    const top = r && !saidAfter(live, said) && box.bottom + (el.scrollHeight - el.scrollTop - el.clientHeight) - r.bottom < 48;
    if (top) placeAt(el, el.scrollTop + r.top - box.top); else el.scrollTop = el.scrollHeight;
    stuck.current = !top;
    // ...and on a phone the newest line stands clear of the chat box under it, whatever lies over the body's foot
    if (!top && said && window.matchMedia?.("(max-width:600px)").matches) {
      const dock = document.querySelector(".tq-dock")?.getBoundingClientRect(), foot = Math.min(box.bottom, dock?.height ? dock.top : Infinity);
      const over = said.getBoundingClientRect().bottom + 8 - foot;
      if (over > 0) el.scrollTop += over;
    }
  };
  // THE CARD ON THE TABLE STAYS IN VIEW (B15; the walk's SEEN, 2026-10-17): putOnTable pins it, and the pin brings its top to the
  // top of the view once it mounts and KEEPS it there while it loads and grows - a receipt or a failure under it, a draft filling
  // in, used to push it down until only its header (or nothing) stood above the row. The pin lets go when the owner scrolls, types,
  // or the assistant says something that is not a receipt (an answer, a proposal to confirm) - and the next item takes it over.
  const keepTable = useCallback(() => {
    const body = bodyRef.current;
    if (!pin.current || !body) return false;
    const el = [...body.querySelectorAll(".tq-canvas-live, .tq-live-card")].pop();
    if (!el) return false;
    holdBottom.current = true;
    // ...UNLESS A LINK NAMED SOMETHING IN IT (appLinks.focusPlace marks it [data-tq-held]): then that is what is held, in the middle.
    // Two holds on one scroll fought - the card's top pulled back over a setting a search hit had brought up (verify, 2026-10-19)
    const held = el.querySelector("[data-tq-held]"), b = body.getBoundingClientRect(), r = (held || el).getBoundingClientRect();
    // ...and A MOVE LIT ON THE CARD stays clear of a phone's docked strip and row (inView.floorOf): held by the card's top, the refused
    // send's Redraft was pulled back under the dock the moment it was scrolled clear (the matrix's phone pass, 2026-10-20)
    const lit = !held && el.querySelector("[data-tq-lit]")?.getBoundingClientRect();
    const off = held ? r.top + r.height / 2 - (b.top + body.clientHeight / 2) : Math.max(r.top - b.top, lit?.height ? lit.bottom + 8 - floorOf(body, el) : -Infinity);
    if (Math.abs(off) > 2) placeAt(body, body.scrollTop + off);      // the body alone scrolls - scrollIntoView moved the whole page as well
    return true;
  }, []);
  // a NEW line lets go of the hold: the answer to "what does this one do?" must land in view (the final review) - a pinned card
  // stays, and a line that is not a receipt lets go of it
  useEffect(() => {
    const m = msgs[msgs.length - 1];
    if (pin.current && m && (m.proposal || (!m.card && m.role !== "receipt" && m.role !== "browse"))) pin.current = false;
    if (keepTable()) return;
    holdBottom.current = false; const el = bodyRef.current; if (el && stuck.current && el.querySelector(".tq-msg:not(.tq-welcome-msg)")) toEnd(el);
  }, [msgs.length, busy]);   // eslint-disable-line react-hooks/exhaustive-deps
  // ...and again whenever the thread GROWS - a card that loaded its draft, a report that unfolded - so the
  // bottom of the conversation is always what you see, unless you have scrolled up to read, or a card is pinned
  useEffect(() => {
    const el = bodyRef.current, inner = el?.firstElementChild;
    if (!el || !inner || typeof ResizeObserver === "undefined") return undefined;
    // ...AND THE CARD ON THE TABLE STAYS WHERE HE SEES IT (walks 2, 4 and 5, 2026-11-19: the task dropped to mid-screen under the cards put down
    // before it - recorded on a scratch app: a line put in above it pushed it down 54px, and the card shrinking for a beat let the body clamp
    // and it never came back). Once the pin has let go, what grows, shrinks or comes in above it moves nothing: its top is held at the place
    // it last stood for him - set by the pin, the end, or his own scroll - and put back there whenever the body can
    const liveOf = () => [...el.querySelectorAll(".tq-canvas-live, .tq-live-card")].pop() || null;
    const offOf = (c) => c.getBoundingClientRect().top - el.getBoundingClientRect().top;
    const remember = () => { const c = liveOf(); anchor.current = c ? { el: c, off: offOf(c) } : null; };
    // ...and where what went away under it leaves the body too short to put it back (a row taken off at the foot of the page: the body
    // clamps, and the row he just pressed slid down), the body is given the room it lacks under its last line, before the paint - taken
    // back as soon as the page grows again or the hold lets go
    const pad0 = parseFloat(getComputedStyle(el).paddingBottom) || 0;
    let slack = 0;
    const room = (px) => { if (px !== slack) { slack = px; el.style.paddingBottom = px ? `${pad0 + px}px` : ""; } };
    const hold = () => {
      const a = anchor.current, c = liveOf();
      if (!a || !c || a.el !== c || saidAfter(c, lastSaid(el))) { room(0); return false; }
      const want = el.scrollTop + offOf(c) - a.off;
      room(slackFor({ want, scrollHeight: el.scrollHeight, clientHeight: el.clientHeight, slack }));
      if (Math.abs(want - el.scrollTop) > 1) placeAt(el, want);
      return true;
    };
    const ro = new ResizeObserver(() => {
      if (keepTable()) { remember(); return; }
      if (hold()) return;
      if (!holdBottom.current && stuck.current && el.querySelector(".tq-msg:not(.tq-welcome-msg)")) toEnd(el);
      remember();
    });
    ro.observe(inner);
    // the owner's own scroll is theirs: the pin lets go, and so does the end - until they scroll back down to it - and where he scrolled to
    // is where the card is held from then on
    let byHim = 0;
    const own = (event) => { pin.current = false; stuck.current = atChatBottom(el) && !(event?.deltaY < 0); byHim = Date.now(); };
    const atEnd = () => { stuck.current = atChatBottom(el); if (Date.now() - byHim < 1000) remember(); };
    el.addEventListener("wheel", own, { passive: true }); el.addEventListener("touchmove", own, { passive: true });
    el.addEventListener("scroll", atEnd, { passive: true });
    // ...and so is the owner's KEYBOARD (the 2026-10-19 UI walk): a card filled in by Tab and Enter snapped back to its top on Save -
    // 588px up, the button just pressed gone - because only a wheel or a finger let go of the pin. A key pressed in the thread, or
    // focus the keyboard moved into it (a Tab from the box below), is the owner working there; focus the app moves itself is not.
    // ...and at his press, key or Tab in it, the card stands where he sees it then: held from there, never from where it stood before
    // something scrolled it (the intent-box recording: a knob brought up by a link, a row taken off under the picker he pressed, and the card
    // snapped back 181-430px to where it had stood before)
    const release = () => { pin.current = false; remember(); };
    let keyAt = 0;
    const key = () => { keyAt = Date.now(); }, typed = () => { release(); byHim = Date.now(); };
    const tabbed = () => { if (Date.now() - keyAt < 800) release(); };
    // the scrollbar: a press on the body itself, not on a line in it. A press ON a line is the owner working there, as a key is: a
    // Connections step header or switch snapped the card back to its top on every click, the thing pressed gone (the UI audit, 2026-10-21)
    const bar = (e) => { if (e.target === el) own(); else release(); };
    document.addEventListener("keydown", key, true); el.addEventListener("keydown", typed); el.addEventListener("focusin", tabbed);
    el.addEventListener("pointerdown", bar);
    return () => {
      room(0); ro.disconnect(); el.removeEventListener("wheel", own); el.removeEventListener("touchmove", own); el.removeEventListener("scroll", atEnd);
      document.removeEventListener("keydown", key, true); el.removeEventListener("keydown", typed); el.removeEventListener("focusin", tabbed);
      el.removeEventListener("pointerdown", bar);
    };
  }, [walk, keepTable]);
  useEffect(() => { keepTable(); }, [msgs, keepTable]);
  // a box opened under the card (Continue's note, Close with a note) is where the owner is now: the pin lets go before the
  // thread's resize would scroll the card back over it (a layout effect - it must land before the observer runs)
  useLayoutEffect(() => { if (continueOn || noteOn) pin.current = false; }, [continueOn, noteOn]);

  const items = pile?.items || [];
  const ready = items.filter((i) => !i.settling);
  // the walk can START whenever the rail holds a row (Walk is the top); Next can go on while the walk says something is below
  const canAdvance = ready.length > 0, canNext = canWalkOn(pile, ready);
  const pileLoading = pile === null && !pileRead;
  // THE DAY IS STILL BEING COUNTED - the first read, the launch's mail read ("Counting…" on the card), or rows still settling with
  // nothing the walk can pick yet. The opener said "Nothing to walk through" and greyed Walk under On you rows the card was still
  // counting (an owner screenshot, 2026-10-20): while it counts the card says Counting…, and a Walk press is held until it lands (walkQueued)
  const onYou = useMemo(() => onYouCount(items.length ? summarize(items).groups : []), [items]);
  const counting = pileLoading || mailReading || (!canAdvance && items.some((i) => i.settling));
  const say = useCallback((line) => { if (speakOnState) speak(line); }, [speakOnState]);
  useEffect(() => { speakRef.current = say; }, [say]);
  // The rail came WITH an answer - a turn's or a settle's - read on the server after that write. The
  // page holds it and captures Next from it under the scope it will press with, instead of asking for
  // the same rows again: a press of Next was two of those reloads at 1.5-2 s each, and the visible
  // gap between the old rows vanishing and the next four appearing (design B, 2026-09-17).
  const holdPile = useCallback((said) => {
    const data = rails.current.take(said);              // ...said against a rail no longer held: read it whole
    if (!data) { loadPileRef.current?.(true); return; }
    forcedLoadStartedAt.current = heldSince(data);     // the live events this read already saw need no reload
    seePile(data);                                      // ...counted by their write stamps, too (liveSeq.js)
    pileRef.current = refreshPilePresentation(pileRef.current, data);
    setPile((p) => refreshPilePresentation(p, data));
  }, []);
  // THE ANSWER, DRAWN (railwalk, 2026-10-30): every walk move comes back as one Answer - the row, its words and chips, the rail as the
  // move left it - and this is the one place it is drawn. ONE COPY PER ITEM (2026-10-19 UI walk): an item opened again - from search, the
  // Board, the rail - moves its line to the end (placeLine), never a second
  const walkQ = useRef(null); walkQ.current ||= moveQueue();   // the presses waiting behind the walk move that is out (surface)
  const walkOut = useRef(false), walkTurn = useRef(false);     // a walk move is out; the queued press whose turn has come
  // ...a holding move is over: the press that waited behind it goes now, in the order pressed - the flight its own from here - else the walk rests
  const walkEnd = () => { turnFlight.current = walkOut.current = false; if (!walkQ.current.next()) { setBusy(false); setFlight(null); setNextComing(false); walkHow.current = null; } };
  const walkHow = useRef(null);
  const drawnAhead = useRef(null);      // ...the line pull drew this beat, before the messages hold it (surface's `pre`)
  // `off`: the owner has drawn another row since this move went out (pull) - its answer fills the line it drew where it stands, the rail with it,
  // and never takes the table back from the row the owner is on now
  // `below`: { id, key, tid } of the row its press drew before its answer (surface) - the move's own, so two moves out at once each fill their own
  // `extra`: the agent start / act a task opened by name rides in on (openTaskCard), on that task's own move
  const landed = useCallback((data, off = false, below = null, extra = null) => {
    if (data.exhausted && !only.current?.startsWith("view:")) only.current = null;            // the mail ran out: Next continues with the rest of the pipe
    // a task opened to start its agent or an act (the Board's, a workflow's) carries that start onto the row the server answered with
    const card = data.item ? { ...data.item, ...(extra && extra.tid === data.item.tid ? { autostart: extra.autostart, act: extra.act } : {}) } : null;
    // ...the move's answer IS its task's open read (server _walk_answer `open`): nothing queues behind media - or the one word that the read the
    // page drew its row from is still that open (`same`, by its name: taskDetail heldName); one a write let go of meanwhile is read again
    if (data.open?.same) { if (data.item?.tid && !heldTask(data.item.tid)) prefetchTask(api, data.item.tid); }
    else if (data.open) keepOpen(data.open);
    if (data.look) lookAgain(api, data.look);    // ...a read gone old is looked at again behind the move (taskDetail lookAgain)
    if (card?.tid && Number(data.seen) === Number(card.tid)) touchTask(card.tid);    // ...the move touched its CLI (server _walk_answer): its view posts no touch of its own
    // ...the row a press drew ahead (surface) IS this line when it is the same row - its id kept, so the view in it stays mounted - and
    // comes down when the answer brought another
    // ...the SAME ROW by key, or by its task where one side named it `task:N` (New, Back, a link - pull): New's own row came back under its rail
    // key, and the task view was built twice in its first second - its buttons out, then in, then out again (goal walk, 2026-11-22)
    const same = !!below && !!card && (card.key === below.key || (!!below.tid && card.tid === below.tid));
    if (off) {
      if (below) setMsgs((m) => (same ? m.map((x) => (x.id === below.id ? { ...x, text: data.say, options: data.options || [], chips: data.chips || [], card, ahead: false } : x))
        : m.filter((x) => x.id !== below.id)));
      if (data.pile) holdPile(data.pile); else reloadFor(wroteBy(data));
      return;
    }
    // ...a link to a REMOVED task (`gone`) puts down the card that was on the table (trust audit S4, 2026-10-28): it stood under "That task
    // was removed", its buttons on the row, as if it were the task the link named
    if (data.gone && !card && currentRef.current?.key) { setExpanded(false); setFoldedKey(currentRef.current.key); }
    const id = same ? below.id : lineId("a");
    setMsgs((m) => placeLine(below ? m.filter((x) => x.id !== below.id) : m, { id, role: "assistant", text: data.say, options: data.options || [], chips: data.chips || [], card }));
    // ...and its Advisor read, sent at the press, holds for the answer: the row comes back a revision on - the press's own write (shown, so
    // seen), which the Advisor does not judge by - and that move read it again, two GETs a Next (CI, 2026-11-01). Anything else that
    // moves it says so on its own (the `advice` event, a wake)
    putOnTable(card, "pile", same);
    if (card) setFoldedKey((k) => (k === card.key ? null : k));   // the row a close kept (a Send kept open) is back on the table, open
    say(data.say);
    // the turn brought the rail as it left it: hold that, with the new table excluded. Nothing along
    // (the walk ran out, an older server, the demo) is the page's own load, as before.
    if (data.pile) holdPile(data.pile);
    else if (data.pileLater) {
      // THE RAIL FOLLOWS THE CARD (2026-10-20): the card is drawn now and the rail it came from stays up - highlight and
      // counts included - until the turn's own rail lands on the same stream. A rail read begun since is newer and wins.
      const epoch = chatEpoch.current, loads = pileLoads.current;
      const later = pendingPile.current = data.pileLater.then((fresh) => {
        if (pendingPile.current === later) pendingPile.current = null;
        if (epoch !== chatEpoch.current || resettingRef.current || loads !== pileLoads.current) return;
        if (fresh) holdPile(fresh); else loadPile(true);
      });
    }
    // ...no rail rides along (a light answer, 2026-11-06): the rail on screen takes the walk's word from it - the same object in the ref and
    // the state, so a read the press took off stays off (the hold in `leaving`) - and the rail is read behind it, never waited on
    // ...once the row it opened has had its own read (taskDetail.afterRead): built beside it, that rail held the task's own read up
    // ...and read ONCE FOR WHAT THE MOVE WROTE (server live.wrote): its write's wake-up had the rail read already, and this read it a second
    // time a row opened (the frozen-copy walk, 2026-12-08) - the one check every wake-up takes (reloadFor) says whether a read holds it
    else { const p = withWalk(pileRef.current, data.walk); if (p !== pileRef.current) { pileRef.current = p; setPile(p); }
      if (card?.tid) afterRead(card.tid).then(() => reloadFor(wroteBy(data))); else reloadFor(wroteBy(data)); }
  }, [holdPile, loadPile, reloadFor, putOnTable, say]);

  // a line of the assistant's own that needs no turn
  const noteLine = useCallback((text) => setMsgs((m) => [...m, { id: lineId("s"), role: "assistant", text }]), []);
  // ONE ROAD FOR EVERY WALK MOVE (railwalk, 2026-10-30): one POST to /api/walk/*, one Answer back, drawn by landed. A row named (`key`: a
  // click, a link, a name) is opened; else `how` - "next" from the row on screen (or `leaving`, the row a press names), "back", "start", or
  // "leave" with the close `left` names. WHICH row comes is the server's alone: nothing here guesses it - the row a press draws at once is
  // the one the server's walk.below names (rule 7). Returns BUSY when
  // another move is out, else { error, data }: the error a failed move met, or the Answer it drew.
  // A ROW NAMED WAITS BEHIND NOTHING (the owner: "clicking on rail into other tasks and it's instant"; a real walk, 2026-12-10: a move whose
  // answer never came held `busy`, every rail click after it was queued behind it, and for 17 minutes none reached the server): his open goes
  // `beside` whatever is out - a move, a close, the Assistant's turn - holding no interlock of its own, and every answer still out is `off`
  // the table from the moment a later move begins (rowsDrawn), so it fills its own line and never takes him back
  const surface = useCallback(async (key = null, asUser = null, leaving = null, blind = false, how = "next", left = null, extra = null) => {
    // ...AND A PRESS MADE WHILE A WALK MOVE IS OUT IS QUEUED AND SENT AFTER IT, NEVER REFUSED (funnelPile.moveGoes, the owner 2026-12-10): it
    // waits its turn (walkQ) and runs as the move before it ends - `mine`: that turn come, the move it waited on over whatever this render's
    // `busy` still says. A chat swapped meanwhile was the old chat's press: it moves nothing on the new one
    const mine = walkTurn.current; walkTurn.current = false;
    const goes = moveGoes({ key, out: !mine && (busy || turnFlight.current), walk: walkOut.current, resetting, again: !key && walkHow.current === how }),
      beside = goes === "beside";
    if (!goes || goes === "same") return BUSY;
    if (!key) walkHow.current = how;                 // ...the step out, or the last one queued behind it: the same one pressed again is it
    if (goes === "queued") { const epoch0 = chatEpoch.current;
      return walkQ.current.wait(() => { if (epoch0 !== chatEpoch.current) { walkEnd(); return BUSY; }
        walkTurn.current = true;
        // ...one a swap of the chat turned away at its turn ends the flight it was handed, so nothing stays greyed behind it
        return Promise.resolve(surfaceRef.current?.(key, asUser, leaving, blind, how, left, extra)).then((r) => { if (r === BUSY) walkEnd(); return r; }); }); }
    const drawn0 = (rowsDrawn.current += 1);
    setErr("");
    if (!beside) { turnFlight.current = walkOut.current = true; setBusy(true); setFlight({ from: key && key === currentRef.current?.key ? null : currentRef.current?.key || null }); }
    pickedRef.current = !!key;
    navHow.current = "push";                         // every move is a step of the one list both Backs walk (appLinks.navBack), Next too
    if (!byUrl.current) { urlWant.current = ""; popped.current = false; }    // ...a move of his own: no address request waits any more
    const optimisticId = asUser ? lineId("u") : null;
    if (optimisticId) setMsgs((m) => pickLine(m, { id: optimisticId, role: "user", text: asUser, pick: key || undefined }));
    // the row the press moves FROM: the one on the table, or the one the press names
    // ...a row named carries one only when it takes another's place (Put it on my list: the new task, at the report's place)
    const fromKey = how === "start" ? null : key ? leaving || null : leaving || currentRef.current?.key || null;
    // NEXT AND A CLOSE PUT THE TABLE DOWN AT ONCE (the owner, 2026-09-30): the row folds to its title line and the dots stand under it until
    // the answer draws (rule 7: never blank); a move that fails opens it again. Back folds nothing - it never reads or passes anything (rule 3)
    // ...nor does a close whose row is no longer the one on the table (closedElsewhere): the owner opened another while it was on its way
    const away = closedElsewhere(pileRef.current?.items, how, fromKey, currentRef.current);
    const putDown = !key && (how === "next" || (how === "leave" && !away)) ? fromKey : null;
    if (putDown) { setExpanded(false); setFoldedKey(putDown); leftKey.current = putDown; setMovedTo((m) => dropHeld(m, currentRef.current)); }
    // ...AND A PAGE OPEN OVER THE TABLE GOES WITH IT (the owner, 2026-10-29), AND THE REPORT OPEN ON IT IS READ (2026-10-30: "i hit next on
    // reports on github reports and it did not mark it as read and disappear"): its rail rows go with the press, read by the server's Next
    const pageReads = [];
    if (!key && how === "next" && browsingRef.current) {
      const pg = msgsRef.current.find((x) => x.id === browsingRef.current), sid = pg?.area === "reports" ? pg.state?.open : null;
      if (typeof sid === "number") for (const i of (pileRef.current?.items || []).filter((x) => x.source_id === sid)) pageReads.push(i.key);
      browseDownRef.current?.();
    }
    // ...AND NEXT WEARS "Next" like any press (the owner, 2026-10-23) - "Read" on a report, a dashboard or an fyi Next reads (nextBadge)
    const worn = how === "next" ? putDown : null;
    const wear = (on) => setMsgs((m) => { let i = -1;
      for (let j = m.length - 1; j >= 0; j -= 1) if (m[j]?.card?.key === worn) { i = j; break; }
      const word = i < 0 ? "" : nextBadge(m[i].card);
      if (i < 0 || (on ? pressedOf(m[i]) : m[i].pressed !== word)) return m;
      return m.map((x, j) => (j !== i ? x : on ? { ...x, pressed: word } : (({ pressed, ...rest }) => rest)(x))); });
    if (worn) wear(true);
    // RULE 7, THE NEXT ITEM DRAWS AT ONCE: the rail's own row for the one below (walk.below - railwalk.peek, the same line `next` walks) is
    // put up at the press, and the answer fills that line in place (landed) or takes it down for the row it brought. Without it Next and Mark
    // done waited a whole round trip (400-600 ms against ~100 before)
    // ...the walk's row and the one put down are ONE ROW by key or alias (sameKey): a report that re-ran on the table has a new key
    const walkNow = walkOf(pileRef.current), railNow = pileRef.current?.items || [];
    // ...AND BACK THE SAME WAY, the row above (walk.above) at its press (the owner, 2026-11-02: "the Back button takes way too long, not like
    // the Next button"), AND A RAIL ROW PRESSED, its task read since the pointer came down (taskDetail.js, 2026-11-01) - pressOnto
    const { onIt, below } = pressOnto(walkNow, railNow, { putDown, how, fromKey, key, card: currentRef.current });
    // ...AN FYI BATCH TOO, from its rows (railwalk.as_item's shape): it stood as dots for the whole round trip, Next from the last task into
    // FYI slow where task to task was not (the owner, 2026-11-03: "next between task going into fyi still takes a while")
    const fyis = below?.startsWith("fyis:") ? below.slice(5).split(",").map((k) => railNow.find((r) => answersTo(r, k) && !r.settling)) : null;
    const belowItem = !below ? null : !fyis ? railNow.find((i) => i.key === below && !i.settling && !putDownRef.current.some((x) => x.tid && x.tid === i.tid)) || null : fyis.every(Boolean) ? { key: below, kind: "fyis",
      lane: "fyi", title: `${fyis.length} fyi`, who: "", when: fyis[0].when, since: fyis[0].since, channel: fyis[0].channel, why: "people told you things; nothing to do",
      items: fyis, members: fyis.map((r) => r.key) } : null;
    // ...`off`: the table is no longer this press's to draw on - a row the owner drew over it since, or (away) before it came in
    const was = currentRef.current, off = () => away || rowsDrawn.current !== drawn0;
    // ...a row a rail click drew over the move before this one (pull) is this press's own line: filled in place, never drawn twice
    // ...and the line drawn this same beat (pull's ahead: New's own row), which the messages read here hold only from the next render - New's
    // task was built twice in its first second, its answer finding no line to fill (goal walk, 2026-11-22)
    const fresh = drawnAhead.current; drawnAhead.current = null;
    const pre = !key ? null : [...msgsRef.current].reverse().find((x) => x.ahead && x.card?.key === key) || (fresh?.card?.key === key ? fresh : null);
    let drew = pre ? { id: pre.id, key, tid: pre.card?.tid } : null;
    // ...the row drawn ahead taken down, the table back on the row the press left (a failed press, a Back that found the top) - unless the
    // owner has drawn another row since, or drew this one himself (pre: it stays, under the error)
    const undraw = () => { const a = drew; drew = null; if (a && !pre) { setMsgs((m) => m.filter((x) => x.id !== a.id)); if (!off()) putOnTable(was); } };
    if (belowItem && !pre && !(left?.back && (belowItem.closed || belowItem.kind === "agentdone"))) {
      const id = lineId("a");
      drew = { id, key: belowItem.key, tid: belowItem.tid };
      setMsgs((m) => [...m, { id, role: "assistant", text: "", options: [], chips: [], card: belowItem, ahead: true }]);
      putOnTable(belowItem);
      if (how === "back") setFoldedKey((k) => (k === belowItem.key ? null : k));   // ...Back onto a row a close kept folded opens it
      // ...AND ITS PLACE IS A STEP FROM THE PRESS, not from the answer (reproduced on a scratch app, walk 5 2026-11-19): Mark done on a task whose
      // agent is written up first answers seconds later, the address kept naming the closed task while the next one was drawn, and a Back
      // pressed meanwhile skipped the closed task and left the drawn one on screen
      else if (belowItem.tid && !byUrl.current) { recordPlace(`#task=${belowItem.tid}`, "push"); lastPlace.current = `#task=${belowItem.tid}`; navHow.current = "replace"; }
    }
    // ...AND WHAT IT READS LEAVES THE RAIL AT THE PRESS (rule 4): Next on a row the walk says it reads (walk.reads - a report, an idea, an fyi),
    // a batch's "All read, next" (a settle). Held to the answer, a slow one kept a read batch in the FYI heading's count and a passed idea on
    // the rail for seconds (the owner, 2026-11-01); taken off the pile, not unringed, so the band never counts them as "more fyi" (cd80e9000)
    // ...a batch's "All read, next" reads the batch ON THE TABLE whatever the walk last said: behind a slow rail the walk the page holds can
    // be a move old, and the batch stayed drawn until the answer (the owner, 2026-11-09: "it pushes all the current ones down")
    const reads = how === "leave" ? !!putDown && left?.how === "settle" : onIt && walkNow.reads;
    // ...and the batch coming in its place is drawn on the table already: its rows uncapped for that moment, the band said "4 more fyi"
    // ...every rail row they name by key or alias going with them (rowKeys), as the ring finds its row
    // ...but never a line made a task: that row is the task now, under Tasks, and the batch's read is not its read (movedFyi.js)
    const named = onIt ? [walkNow.on, ...(walkNow.members || [])] : [...(putDown?.startsWith("fyis:") ? putDown.slice(5).split(",") : []), ...(currentRef.current?.members || [])];
    const goneKeys = reads ? rowKeys(railNow, [putDown, ...named], currentRef.current).filter((k) => !movedRef.current[k]) : [];
    const goneRows = railNow.filter((r) => goneKeys.some((k) => answersTo(r, k)));
    if (reads) setLeaving((l) => [...l.filter((x) => x.key !== putDown), { tid: null, key: putDown, keys: goneKeys, at: null,
      coming: onIt && walkNow.below?.startsWith("fyis:") ? walkNow.below : null }]);
    const epoch = chatEpoch.current;
    let failed = null, data = null;
    try {
      const press = `p${Date.now()}${Math.random().toString(36).slice(2, 7)}`;
      // ...and the task the move puts on the table is on screen: the touch that keeps its agent's CLI open rides the move (server _walk_answer),
      // so the view drawn at this press posts none beside it (taskDetail.touched)
      // ...AND ITS OPEN IS READ AT THE PRESS, BESIDE THE MOVE - never inside it (the owner, 2026-12-14: "next is still not instant why?" - "and
      // back"): the one read ahead is drawn (warmTasks), else it is asked now; the move answers the move alone (server _walk_answer)
      if (drew?.tid) touchTask(drew.tid);
      data = await turn({ mode: key ? "next" : how, key: key || (how === "leave" ? fromKey : null), from_key: fromKey, press, ...(left || {}),
        ...(pageReads.length ? { read: pageReads } : {}), ...(away ? { away: true } : {}),
        ...(drew?.tid && heldName(drew.tid) ? { have: { [drew.tid]: heldName(drew.tid) } } : {}) });
      if (epoch !== chatEpoch.current) throw new Error("A new chat started.");
      // Back at the top moves nothing: what is on the table stays - and a row Back drew at its press comes down
      if (how === "back" && !data.item && data.top) { undraw(); if (data.pile) holdPile(data.pile); }
      else landed(data, off(), drew, extra);
      // ...the rail the answer brought is the server's word on them; brought later (pileLater), held until that rail lands
      // ...AND NO RAIL BUILT BEFORE THE READ BRINGS A ROW BACK (the owner, 2026-11-02): they stay off until a rail drawn after this answer
      // no longer has them, or the next one does. Only a read the answer says did not happen (`read`, railwalk.next) is given back now
      const said = Array.isArray(data?.read) ? data.read : null;
      const back = said ? rowKeys(goneRows, goneRows.filter((r) => !said.some((k) => answersTo(r, k))).map((r) => r.key)) : [];
      // ...held as a close is (stillLeaving): until a rail no longer has them, or one read begun after this answer still does
      if (reads) { const at = Date.now(); setLeaving((l) => l.map((x) => (x.keys && x.key === putDown ? { ...x, keys: x.keys.filter((k) => !back.includes(k)), at } : x))
        .filter((x) => !x.keys || x.keys.length)); }
      // ...and the close is written now: a rail read begun after this moment that still has the row is the server's word on it
      if (how === "leave" && fromKey) { const at = Date.now(); setLeaving((l) => l.map((x) => (x.key === fromKey && !x.at ? { ...x, at } : x))); }
      // ...and A CLOSE KEPT OPEN (a Send with work still live on it, 2026-11-01) is back on the rail as well as the table: the row put down
      // at the press stayed hidden from the rail, its canvas drawn over nothing - the two say the same thing or the owner is lost
      if (how === "leave" && data?.kept) { leftKey.current = null; dropLeaving(fromKey); }
    } catch (e) {
      failed = e;
      if (optimisticId) setMsgs((m) => m.filter((message) => message.id !== optimisticId));
      if (putDown) { setFoldedKey((k) => (k === putDown ? null : k)); leftKey.current = null; dropLeaving(putDown); }
      if (worn) wear(false);
      undraw();
      if (epoch === chatEpoch.current) setErr(errText(e));
    }
    if (!beside) walkEnd();
    return { error: failed, data };
  }, [busy, landed, resetting, turn]);   // eslint-disable-line react-hooks/exhaustive-deps
  useEffect(() => { surfaceRef.current = surface; }, [surface]);
  // A CLOSE ON THE TABLE IS ONE WALK MOVE (railwalk.leave, rule 5): the act and the row that was below it, in one call - `how` as spec 3.6
  // names it, "left" when the act ran on its own road (a write-up, a hand-off, a typed put-down). A move already out is waited for, never
  // dropped: a close is the owner's word. Resolves to surface's { error, data }
  const leave = (key, how, x = {}) => new Promise((done) => {
    const epoch = chatEpoch.current;
    setNextComing(true);
    const go = async () => {
      if (epoch !== chatEpoch.current) { done({ error: new Error("A new chat started."), data: null }); return; }
      const r = await surfaceRef.current?.(null, null, key, false, "leave", { how, ...x });
      if (r === BUSY) setTimeout(go, 80); else done(r || { error: null, data: null });
    };
    go();
  });
  // ...and a close whose act already ran, wherever the table stands: the walk goes on from the row on it, or from nothing
  const walkOn = () => { const k = currentRef.current?.key; return k ? leave(k, "left") : surfaceRef.current?.(); };
  const startFlight = useRef(false);
  const startLast = useRef(null);   // the newest line when Walk was pressed: the "…" stands until a line lands after it
  // ONE ANSWER TO "CAN THE WALK START?" (the 2026-10-19 UI walk): the button greyed on one list and the press returned on another, so a
  // press could look taken and do nothing. Both read walkOff; the refs only close same-tick double presses the state has not caught.
  const walkOff = busy || resetting || starting;
  const start = async (what) => {
    // A WALK PRESSED WHILE THE WALK IS BUSY IS HELD (owner-approved, 2026-10-20), as the opener's early press is (74861f7d): a turn
    // or a Next in flight dropped it and the button looked taken. Its button says "Getting your first one..." until it runs.
    if (walkOff || turnFlight.current || startFlight.current) { if (!starting && !startFlight.current) setWalkQueued(true); return; }
    startFlight.current = true;
    const epoch = chatEpoch.current;
    // A PRESS IS NOT A TYPED LINE (the owner, 2026-10-23: "it just hung there and we don't need the words"): no "Walk me through my
    // tasks." bubble - only the "…" (tq-pending) from the press until the first item lands, whatever the server takes
    startLast.current = msgs.length ? msgs[msgs.length - 1].id : null;
    setStarting(true); setErr("");
    try {
      only.current = sharedFilter.current && sharedFilter.current !== "{}" ? `view:${sharedFilter.current}` : (pile?.canonical ? null : what);
      if (epoch !== chatEpoch.current || resettingRef.current) return;
      // THE WALK STARTS AT THE TOP OF THE RAIL (the owner, 2026-10-30) - the button, words asking for it, a new chat's Walk
      await surface(null, null, null, true, "start");
    } catch (e) {
      // the "…" went with the press, so a failure has to be answered on screen - and the welcome block (drawn on an empty chat,
      // hidden while starting) returns with its button: the only way to try again
      setErr(`The walk didn't start - ${errText(e)}. Press Walk me through my tasks to try again.`);
    } finally {
      startFlight.current = false;
      setStarting(false);
    }
  };
  // the Walk press kept while the pile loaded: run once the rows are in - and only if there is a walk to start, which is
  // exactly when the button would have been pressable had the rows been there
  // ...and kept while anything else holds the walk (walkOff): run then, never dropped by start()'s own refusal
  // ...and kept while the day is still counted: run the moment the walk can pick one, or once the count lands - then only if there
  // is something on you to walk (the button's own rule), never a press dropped because the rows were still settling
  useEffect(() => {
    if (!walkQueued || walkOff || turnFlight.current || (counting && !canAdvance) || pileLoading) return;
    setWalkQueued(false);
    if (canAdvance || onYou) start(null);
  }, [walkQueued, pileLoading, counting, canAdvance, onYou, walkOff]);   // eslint-disable-line react-hooks/exhaustive-deps

  // The day used to write itself the moment the page opened - a model call nobody asked for, which
  // also landed UNDER a "Set something up" the owner had already pressed (2026-09-03: "I hit new chat
  // to set something up and it ran the email walk through welcome command?"). The welcome block is the
  // door now: what is waiting, in facts, and the walk starts on a button.

  // A LINE TYPED WHILE A TASK COMES UP IS HELD, NEVER DROPPED (the owner, 2026-10-26: asked while a task was loading on the canvas,
  // "it ignored it"): opening a row holds `busy` for its whole read - 9-10 s on a live day - and Enter returned below with no line
  // and no word, the words left sitting in the box. The line is drawn at once and goes when the table is free (the effect beside
  // openTaskCard), about what is then on it - the task that was coming up. A picture still waits in its tray, the words with it.
  const askLater = useRef([]), sending = useRef(null);
  // A LINE THE PAGE SAYS ONCE THE ACT HAPPENED, KEPT (the owner, 2026-11-03: the reply lines vanished on a reload): drawn here, and kept in the
  // conversation as the receipt it is (concierge.keep_line) - a reload draws it again, the next turn's model reads what was done, and the read
  // after this one knows it by its words (mergeDurableTurns)
  const receipt = (text, status = "done") => {
    setMsgs((m) => [...m, { id: lineId("r"), role: "receipt", status, text }]);
    api.post("/api/concierge/line", { text, status }).catch(() => {});
  };
  const send = async (line, held = false, how = {}) => {
    // a picture alone is a line too: "what is this?" is what it means
    const images = line == null ? pics.paths : [];
    const t = String(line ?? (heard ? `${text} ${heard}` : text)).trim() || (images.length ? "What is this?" : "");
    if (!t || pics.busy) return;
    if (busy || resetting || turnFlight.current) {
      // ...but never a second copy: Enter twice in one tick reaches here with the line already going (`sending`)
      if (resetting || images.length || t === sending.current || askLater.current.includes(t)) return;
      askLater.current = [...askLater.current, t];
      if (line == null) setText("");
      if (line == null) { micRef.current?.cancel(); setHeard(""); }   // ...and the dictation with it: its words went with the line
      setMsgs((m) => [...m, { id: lineId("u"), role: "user", text: t, shots: [], heldAsk: true }]);
      return;
    }
    turnFlight.current = answering.current = true; sending.current = t; const drawn0 = rowsDrawn.current, movedOn = () => rowsDrawn.current !== drawn0;
    if (line == null) { micRef.current?.cancel(); setHeard(""); }   // a send ends the dictation: its words went with the line
    setText(""); setLit(null);
    setBusy(true); setErr("");
    // THE PAGE ON SCREEN GOES WITH A LINE THE OWNER ASKED (pageView.context - the owner, 2026-10-30: "it reads the screen when the owner asks
    // it something about what is on it"): its fields and buttons, a secret as its state only. Asking about it starts the conversation the
    // page's own edits are heard in
    const view = how.view !== undefined ? how.view : pageView.context();
    // ...a TYPED line opens the window (it was typed in its box); a line sent for a press elsewhere never does - the window opens only by
    // the owner's own hand or for an error (the owner, 2026-10-28: "when the walk-through ended, the chat reopened by itself")
    if (winOnRef.current && line == null) setPopOpen(true);
    const shots = line == null ? pics.imgs : [];
    if (images.length) pics.clear();
    // ...a held line is on screen already: it is let go, not drawn twice
    setMsgs((m) => { const i = held ? m.findIndex((x) => x.heldAsk && x.text === t) : -1;
      return i >= 0 ? m.map((x, j) => (j === i ? { ...x, heldAsk: false } : x)) : [...m, { id: lineId("u"), role: "user", text: t, shots }]; });
    try {
      // a card browsed open is what "this" means - not the item folded above it (the final review)
      // ...and otherwise WHAT IS OPEN ON THE TABLE, whatever put it there (the owner, 2026-10-01: "the assistant has the open box in
      // context always regardless of what it is"): a task opened by name or from the rail never became the walk's `current`, so a
      // question about it went out about the walk's old item, or about nothing. The newest live card that is not folded leads.
      const table = msgs[tableCardIndex(msgs, current || cardRef.current)]?.card;
      const tableKey = table?.key && table.key !== foldedKey && !browsing ? table.key : null;
      // ...and a page open beside it does not take it off the table: the Assistant's own "turn off background sync" opened Settings, and the
      // next "mark this done" went out about nothing while the rail still said ON THE TABLE (verify, 2026-10-19). Both go; the words say which
      // ...except a DOOR's ask ("Get AI to set it up"), which is about the page it was pressed on: sent with the task on the table, "Help me
      // set up Any mailbox (IMAP)" was answered with that task's story (TQ-1251)
      // ...and NOW NO PAGE CARRIES THE TASK UNDER IT (the owner, 2026-11-05): with Settings, Connections, Reports, the Hub or New on the canvas
      // the question is about that page alone - its view goes, the task beneath does not
      const subject = browsing ? null : tableKey || current || cardRef.current;
      const ask = () => turn({ mode: "say", text: t, key: subject,
                               open_card: openCardRef.current, images, ...(view ? { view } : {}) });
      const data = await ask().catch(async (e) => { if (!isCoveragePending(e)) throw e; await new Promise((r) => setTimeout(r, 1200)); return ask(); });
      if (data.item) {
        landed(data, movedOn());      // the words pointed at something: it is on the table now (unless a row was drawn since)
        // ...and the chat window says so: its words ride the card on the canvas, and the owner's line stood alone in the window
        // ...said as done, once it is (the owner, 2026-11-03: "if it opens it, it should say open"), and kept (receipt)
        const it = data.item;
        if (winOnRef.current) receipt(`Opened ${[it.ref, it.title].filter(Boolean).join(" - ") || "it"}.`);
      }
      else {
        // THE ASSISTANT ROUTES (the owner, 2026-10-19: "it should just surface the correct button"): an act comes back as the row's own button
        // to light (`light`), the page that holds it (`open`) or a new job written into New (`new`) - never a card to confirm, and nothing runs
        const aid = lineId("a");
        // ...and a lit button or a press is no line at all (the owner, 2026-10-23: "what the heck is Lit"): only words get one
        const ops = Array.isArray(data.view_ops) ? data.view_ops : [];
        if (data.say || data.options?.length || data.chips?.length || ops.length)
          setMsgs((m) => [...m, { id: aid, role: "assistant", text: data.say || "", options: data.options || [], chips: data.chips || [], steps: data.steps || [] }]);
        // ...but IN THE CHAT POP-UP a turn that only acted still ends on words (actReceipt): there is no card in it to wear the badge, and the
        // owner's line stood alone over the task (2026-10-27). A drafted reply (`decision`) writes its own receipt
        else if (winOnRef.current && !data.decision) { const r = actReceipt(data, tableKey || current); receipt(r.text, r.status); }
        // WHAT IT BRINGS UP ON THE PAGE (pageView.run): a page opened, a thing pointed at - each a step on this answer as it lands. Nothing is
        // filled or pressed there (the owner, 2026-11-18: "it should just open the task, not do anything on the tasks")
        if (ops.length) {
          const { steps } = await pageView.run(ops, (steps) => setMsgs((m) => m.map((x) => (x.id === aid ? { ...x, steps } : x))));
          // ...and the steps are kept on the answer's own line, so a reload draws them again (concierge.keep_line)
          if (steps.length) api.post("/api/concierge/line", { text: data.say || "", steps }).catch(() => {});
        }
        // A TYPED PUT-DOWN WAS PRESSED (concierge._put_down - the owner, 2026-10-23: "it should collapse the task and write on it marked done
        // with note"): its card wears the button's badge, and on the table it is put down as the row's own press puts it down - folded, the
        // next item up - never a line saying so
        const pr = data.pressed;
        if (pr?.label) {
          setMsgs((m) => pressLine(m, pr, pr.label, pr.note || ""));
          const here = { key: tableKey || current, tid: currentItem?.tid };
          if (litOn({ key: pr.key, tid: pr.tid ? Number(pr.tid) : null }, here) || pr.table) {
            // ...folded as done() folds the card a press lands on
            setMsgs((m) => { const i = interactiveCardIndex(m); return i < 0 ? m : m.map((x, j) => (j === i ? { ...x, done: true } : x)); });
            canvasState.putDown(here.key || pr.key, pr.tid ?? null); leave(here.key || pr.key, "left");
          } else loadPile();
        }
        // a connector card brought up lights its first step - the line is finished with what it lit ("press Sign in with LinkedIn")
        if (String(data.say || "").includes(STEP_SAID)) {
          const done = (e) => { window.removeEventListener(LIT, done); setMsgs((m) => m.map((x) => (x.text === data.say ? { ...x, text: finishLine(x.text, e.detail) } : x))); };
          window.addEventListener(LIT, done); setTimeout(() => window.removeEventListener(LIT, done), 8000);
        }
        if (data.say) say(data.say);
        // THE PAGE IT NAMED, OPENED (appLinks.js): "set up Intacct" puts the Sage Intacct card beside the answer, not a sentence
        // about where to find it. Only a fresh reply opens one - a reloaded history draws its links, it does not open them.
        // ...a reply that carries `open` has decided for itself: "" is the app's own words (no AI), whose links are to press
        // ...but not once he has opened a row of his own while it answered: its words are its line, and nothing it would open takes him back
        const page = movedOn() ? "" : "open" in data ? data.open : firstAppLink(data.say);
        // ...A TASK IT OPENS IS A PRESS OF ITS RAIL ROW (the owner, 2026-10-28: "the assistant should be hitting that button like hitting a task
        // on the work rail"), said in the chat window
        const opens = /^#?task=(\d+)$/.exec(page || "");
        if (opens) {
          const n = Number(opens[1]), row = rowOfTask(pile?.items, n);
          pressRowRef.current?.(n);
          receipt(`Opened ${row?.ref || `TQ-${String(n).padStart(4, "0")}`}${row?.title ? ` - ${row.title}` : ""}.`);
        } else if (page) {
          // ...and any other page or report it opens is said the same way, once it is open - by the name the answer linked it with
          openAppLink(page);
          const name = linkName(data.say, page);
          if (name && !String(data.say || "").trim().startsWith("Opened ")) receipt(`Opened ${name}.`);
        }
        // ...a report, dashboard or routine goes straight into its builder, the setup asked there - the same road New's box takes
        if (data.new && !movedOn() && !goStraight(data.new)) browseRef.current?.("new", data.new);
        const l = movedOn() ? null : lightOf(data.light);
        if (l) {
          setLit(l);
          continueNote.current = data.light?.note ? { tid: data.light.tid, note: String(data.light.note) } : null;
          // ...its item brought up the rail's road when it is not the one on the table, so the rail rings it
          const key = litPull(l, { key: tableKey || current, tid: currentItem?.tid });
          if (key) deferInChat(() => { browseDown(); surfaceRef.current?.(key); }, 300);
          // ...and on the table already, a page open over it is put down: the lit button and its line stood hidden under Settings (verify,
          // 2026-10-19 - "mark this done" asked beside the page the Assistant had opened)
          else browseDown();
        }
        if (data.decision) await decide(data.decision, data);  // the two immediate exceptions: a reply drafts, Next moves (PW-126/128)
      }
    } catch (e) {
      // a typed line that got no answer ended on a red "Assistant request failed (500)" and an empty composer: the line is
      // above, so Try again sends it once more - and Next is there whatever the trouble was
      const why = errText(e), raw = /request failed|network error|stopped without|could not answer/i.test(why);
      if (!images.length) setText((v) => v || t);        // back in the box: a live card under it keeps the row, and its Try again with it
      if (demoNo(e)) setErr(why);
      else setMsgs((m) => [...m, { id: lineId("r"), role: "receipt", status: "error",
        text: e?.name === "AbortError" ? "Stopped." : raw ? "I didn't get an answer through. Nothing was changed." : `Not answered - ${why}`,
        chips: [{ ask: t, label: btn("try_again") }, ...((pile?.items || []).length ? [{ verb: "next", label: btn("next") }] : [])] }]);
    }
    turnFlight.current = answering.current = false; sending.current = null;
    setBusy(false);
  };
  // ...and a line the bell hands over (askAssistant.js), sent as if typed - or left in the box while a turn is running, never dropped
  const askRef = useRef(null);
  askRef.current = (t, how = {}) => (busy || resetting || turnFlight.current ? setText(t) : send(t, false, how));
  // ...the page's acts reach the canvas the way a click does: an area brought up by its sidebar's road, a task's row lit by the Advisor's fill
  const lightRef = useRef(null);
  lightRef.current = (rowId, label) => {
    const key = currentRef.current || cardRef.current;
    if (key) setLit({ ...lightOf({ verb: verbOfRow(rowId) || rowId, label, key }), landed: true });
  };
  useEffect(() => {
    // ...Search everything is a dialog over any view, opened by its link with the words in its box (appLinks #search=)
    pageView.setOpener((area, state) => (area === "board" ? openAppLink(BOARD) : area === "search" ? openAppLink(`#search=${encodeURIComponent(state.query || "")}`)
      : area !== "task" ? browseRef.current?.(area, state) : null));
    pageView.setLighter((rowId, label) => lightRef.current?.(rowId, label));
    return () => { pageView.setOpener(null); pageView.setLighter(null); };
  }, []);
  useEffect(() => {
    const on = () => { const t = takeAsk(); if (!t) return; setPopOpen(true); askRef.current(t); };   // ...open, as the doors do: the bell asked into a closed window
    on(); window.addEventListener("tq-ask", on);
    return () => window.removeEventListener("tq-ask", on);
  }, []);
  const sendEmoji = (emoji) => {
    setEmojiEl(null);
    // Do not destroy a sentence the owner was already writing. With an empty composer this is
    // the promised one-click response; with a draft it behaves like an ordinary emoji keyboard.
    if (text.trim()) setText((v) => `${v}${/\s$/.test(v) ? "" : " "}${emoji}`);
    else send(emoji);
  };
  // the owner decided in words. Only two decisions still run without a confirmation (PW-126/128): a reply
  // request DRAFTS (nothing is sent, nothing is marked), and Next moves the walk without marking, closing
  // or deferring anything. Everything else arrives as a proposal card and runs from its button.
  const decide = async (d, data) => {
    const cur = d.target || [...msgs].reverse().find((m) => m.card && m.card.key === current)?.card || currentItem || null;
    const elsewhere = !!d.target;
    const mid = cur?.mid, verb = d.verb;
    try {
      if (verb === "next") {
        // the capture is kept: the table did not change, so the token still names the pick the rail
        // shows - and the server takes anything else that moved fresh (processing_navigation.reserve)
        deferInChat(() => surfaceRef.current?.(), 300); return;
      }
      // A REPLY OR A REWRITE IS HIS ASK TO THE TASK'S AGENT (replyDraft.askReply, the owner 2026-11-27): it writes it and raises its card -
      // the under-way line is said again in its place by the server, with its task a chip away
      // ...BUT ON AN FYI IT IS HIS OWN BOX, on the FYI (replyDraft.openOwnReply, the owner 2026-11-27, option A): no agent, no task
      if (verb === "reply" && cur?.kind === "fyi" && mid) { openOwnReply(cur.key); return; }
      if ((verb === "reply" || verb === "redraft") && mid) {
        const data = await askReply(api, mid, d.text || null, verb, d.line || null);
        if (!d.line && data?.receipt) setMsgs((m) => [...m, { id: lineId("r"), role: "receipt", tid: data.taskId, ref: data.ref, text: data.receipt.text,
          chips: data.taskId ? [{ verb: "opentask", tid: data.taskId, label: `Open ${data.ref}` }] : [] }]);
        loadPile(); return;
      }
      if (verb === "setting" || verb === "forwarded") { loadPile(); return; }   // Taskuary put these on the task itself
      setMsgs((m) => [...m, { id: lineId("r"), role: "receipt", tid: cur?.tid, ref: cur?.ref,
                              text: `I couldn't line that up${cur?.ref ? ` - ${cur.ref} is untouched` : ""}. Say it again, or use the buttons on the card.`, chips: [{ verb: "next", label: btn("next") }] }]);
    } catch (e) { setErr(errText(e)); }
  };
  // the confirmation button (PW-124/125): the structured proposal by id and version - never a phrase sent
  // back through the interpreter. The receipt is what the server said happened; the walk moves only on a
  // success that settles the item on the table.
  const confirmProposal = async (p) => { if (!busy) await runProposal(p); };
  // A START THAT WENT OPENS ITS TASK IN THE PLACE OF WHAT IT WAS STARTED ON (the owner, 2026-11-30: "the whole view DISAPPEARED" for ~5 s after his
  // line on an Advisor idea, then "went to next advisor idea"): the item stays up - his line and the working line under it, drawn at his press -
  // until the task's own read is in hand (prefetchTask: its view and its chat, his line in it), then the task is put up as its row is (madeRow:
  // the rail rings it where it stands, never the row after the item) and only then is the rail read again. The table was put down at the answer
  // and the task queued behind the press, its row read from the server: a blank canvas, then whatever the walk said was next
  const openStarted = (tid, p) => {
    prefetchTask(api, tid);
    const ready = Promise.all([aheadTask(tid), aheadChat(tid)].filter(Boolean)).catch(() => null);
    Promise.race([ready, new Promise((r) => { setTimeout(r, 2500); })]).then(() => {
      // ...UNDER THE ITEM'S OWN RAIL KEY: the row it was is the task's row now (one processing row, the work it became), so the ring stays on it
      // where it stands - as `task:N` it was a second row pulled into Tasks for a beat, the ring jumping to it and back
      openTaskRef.current?.({ tid, row: { ...madeRow(tid, heldTask(tid)?.task?.Title || p.summary || p.label), ...(p.key ? { key: p.key } : {}) } });
      loadPileRef.current?.();
    });
  };
  // `own`: its caller says a start that did not go where it was pressed (startOnItem: the item's box, in the working line's place) - so it is
  // returned, never said here as well
  const runProposal = async (p, { own = false } = {}) => {
    setBusy(true);
    try {
      let res;
      try { res = (await api.post(`/api/operations/${p.id}/execute`, { version: p.version })).data; }
      catch (e) {
        if (demoNo(e) && !own) { setErr(errText(e)); return null; }     // the demo's own line, not a failed receipt
        const b = e?.response?.data || {};
        res = e?.response?.status === 409 ? { status: b.status || "stale", error: b.detail || errText(e), receipt: b.receipt, chips: b.chips || [] }
          : { status: "error", error: b.detail || errText(e) };
      }
      const out = afterExecute(p, res);
      if (own && notStarted(out)) return out;
      // SHOULD BE A TASK on an FYI: the line stays where it was, wearing where it went (movedFyi.js)
      const mv = out.status === "done" && p.kind === "task.create_from_message"
        ? movedEntry(p.key, out.tid || res?.outcome?.taskId, res?.outcome?.ref, pileRef.current?.items, currentRef.current) : null;
      if (mv) setMovedTo((m) => ({ ...m, [mv.key]: mv }));
      const step = afterConfirm(p, out, current);
      // a sweep cleared what was on the table too: the receipt carries Next, and the walk waits for it
      // ...and an act that did NOT happen carries its way on (concierge.recover): Try again, GitHub's own offers, the
      // item's other verbs, Next - it said "Not done" and offered nothing (2026-09-29)
      // (the repositories stay on the proposal card's own picker here - the chat has them only where there is no card)
      // ...and a SEND that went carries its own (concierge.sent_chips): Mark done and Next - the item stays on the table
      const chips = (out.status !== "done" || p.kind === "review.approve") && res?.chips?.length ? res.chips.filter((c) => !(out.repo && c.verb === "repo"))
        : step === "offer" || out.status !== "done" ? [{ verb: "next", label: btn("next") }] : [];
      // A PRESS THAT WENT THROUGH IS A BADGE ON ITS CARD, never "Done - Mark done · TQ-0001." under it (the owner, 2026-10-22: "we don't
      // need that text ever"). A line stays only where it carries a way on (a send's Mark done and Next, Not ours taken further, a
      // sweep's Next) - and a press that did NOT go through is said, as a failure
      // ...and one with no card here to wear it (a report set up from words) keeps its line, as the server does (concierge.receipt_turn)
      const quiet = out.status === "done" && !chips.length;
      setMsgs((m) => {
        const ms = m.map((x) => (holdsProposal(x, p) ? { ...x, proposal: { ...x.proposal, ...(p.replaces ? p : {}), status: out.status, repo: out.repo || null, outcome: res?.outcome || null } } : x));
        // ...and one that went through wears its badge even where its line stays for the way on: Not ours folded with no mark (the 2026-10-25 sweep)
        const worn = out.status === "done" ? pressLine(ms, { key: p.key, tid: p.tid || res?.outcome?.taskId }, String(p.label || p.title || "").split(": ")[0]) : ms;
        return quiet && worn !== ms ? worn
          : [...worn, { id: lineId("r"), role: "receipt", status: out.status, text: out.receipt, tid: p.tid || res?.outcome?.taskId, ref: p.ref || res?.outcome?.ref, chips }];
      });
      // the server already settled or closed the item; a settle proposal (later, tomorrow, done) must not be
      // re-marked "done" by the page, so it advances without the settle post. A hand-off that STARTED advances
      // once the same way (PW-135): the delegated task stays in Unread as Working, nothing is settled; a
      // repository still to choose, a failed start or a cancel keep the item where it is. A sweep that
      // cleared the table settled it too, but does NOT walk on: the table is put down and Next is offered.
      if (step === "watch") openStarted(out.tid, p);
      else if (step === "advance") walkOn();
      // PUT IT ON MY LIST keeps the new task on the table, at the report's place: no move (the walk has one owner, 2026-10-30, W49)
      else if (step === "keep") deferInChat(() => surfaceRef.current?.(`task:${out.tid}`, null, p.key), 120);
      // ...not awaited: the walk's leave waits for no move to be out, and this press holds `busy` until it returns - awaited, Not ours on an FYI
      // waited on itself and the walk never went on (2026-10-31)
      else if (step === "settle") done(null);
      else { if (step === "offer") clearTable(); loadPile(); }
    } finally { setBusy(false); }
  };
  // a card button on ONE entry (PW-151): the same proposal road the words take, minus the interpreter - the target is explicit
  // ...AND THE PRESS IS THE DECISION (`press`, the 2026-10-25 sweep): it runs here at once, whatever the verb - "Chase them" and "Put it
  // on my list" drew "Nothing happens until you say yes" with the button already pressed, and the server wrote the press into the chat
  // as an owner line ("Not ours: FW: ...") with a second card that folded the item after it (assistant-is-a-router: no confirm cards)
  const proposeDirect = async (verb, key, table = false, revision = null) => {
    // the pill carries the stamp it was judged at, and a moved item refuses it (409); the plain road is unchanged
    const { data } = revision ? await api.post("/api/concierge/propose", { verb, key, table, revision, press: true })
      : await api.post("/api/concierge/propose", { verb, key, table, press: true });
    // refused before any proposal existed: the reason goes back to the press, said on the row or card it was made on - never a line in
    // the Assistant's chat opening its window (the owner, 2026-11-10: "the agents don't tell the assistant anything unless you can
    // assistant questions"; errors inline, never in another place)
    if (!data.id) throw refusedPress(data.say);
    // a move the server runs AT ONCE (concierge.AUTO: Not ours, Mark done, Stop) draws no card: its caller runs it on the spot, and the
    // card it drew stood with Cancel and its own From now on until the run came back (remove-undo.test's race, 2026-10-23)
    if (data.auto) { await runProposal(data); return { ...data, ran: true }; }
    setMsgs((m) => [...m, { id: lineId("a"), role: "assistant", text: data.say, options: [], proposal: data,
                            card: { kind: "proposal", key: data.key, title: data.label, op: data.id, tid: data.tid, ref: data.ref } }]);
    say(data.say);
    return data;
  };
  // THE ADVISOR'S MOVE, pressed: a 409 means the item moved since it was judged - the old button would fail the same way on every
  // press, so the advice is read again for the item as it is now and the strip says so (B6)
  // ONE ROAD FOR AN ADVISOR PRESS (2026-10-18): the Advisor's pick is the row's own button whenever the row has it - pressed, it
  // runs that button's handler, exactly as a click does (a draft's Send sends the box as edited). It went to the proposal road
  // instead and drew an inline "Send / Cancel" card in the chat (the walk's INLINE). Only a verb the row lacks goes there.
  const pressAdvice = async (a, anchor = null) => {
    const key = a.for || a.key;
    setChanged(null);
    const real = advisedIn(rowNow().list.filter((v) => !String(v.id).startsWith("advice:")), a);
    if (real) { pressRow(real.id, null, anchor); return null; }
    // a fix is a place (advisor.for_key's href), never a proposal: with no '<rid>:fix' on the row it opens the place itself
    if (liveVerb(a.verb) === "fix" && a.href) { openAppLink(a.href); return null; }
    // MAKE A TASK TO FIX THIS (advisor.failure): a failure nothing here fixes becomes a task of its own, carrying what failed - made by
    // the same tool the assistant uses, so it has a receipt like any act, then opened
    if (liveVerb(a.verb) === "new_task" && a.task) {
      try {
        const made = await runOperation(api, "task.create_from_text", 0, { text: a.task.text, title: a.task.title, kind: "task" });
        if (made?.taskId) openTaskRef.current?.({ tid: made.taskId });
        noteLine(`Made ${made?.ref || "a task"} to fix it - what failed and why are on it.`);
      } catch (e) { if (demoNo(e)) setErr(errText(e)); else throw e; }
      return null;
    }
    // a move that is no proposal (it drafts, asks for a day, or asks what to add) takes the chip's own road - the server refuses it
    if (["reply", "redraft", "defer", "continue"].includes(liveVerb(a.verb))) { await runChip({ verb: liveVerb(a.verb) }); return null; }
    // ...and an agent start asks what first, as its button does: the box opens, the Advisor's pick never starts one by itself
    if (AGENT_VERBS.includes(liveVerb(a.verb))) { askAgent(currentRef.current, liveVerb(a.verb)); return null; }
    // ...and a move the server runs AT ONCE from the row (concierge.AUTO: Not ours files just this once, its From now on under the
    // receipt) runs at once from here too: the Advisor's copy of Not ours drew a proposal card with Cancel the row's own never does
    // (remove-undo.test, 2026-10-23) - one press, one behaviour, whichever button it was
    try { return await proposeDirect(a.verb, key, true, a.revision); }
    catch (e) {
      if (demoNo(e)) { setErr(errText(e)); return null; }          // the demo saying no is a line in the chat, not the row's error
      if (e?.response?.status !== 409) throw e;
      setChanged({ for: key, reading: true }); await readAdvice(key); setChanged({ for: key });
      return null;
    }
  };
  // THE AGENT BOX FOR AN ITEM: a task on the table opens its own (TaskPage hears tq-agent-ask - the box in its agent step); an email,
  // an fyi or a report run with no task page gets the same box under its card here
  const askAgent = (item, verb) => {
    const coding = verb === "coding_agent" || verb === "coder" || (verb !== "regular_agent" && !!item?.coding);
    if (item?.tid && showsTask(item, cardFor(item))) { window.dispatchEvent(new CustomEvent("tq-agent-ask", { detail: { tid: item.tid, coding } })); return; }
    if (!item?.key) return;
    setContinueOn(null); setNoteOn(null);
    // ...a report, an FYI, a dashboard or an Advisor item takes it in ITS OWN box, the item a chip on it (ItemSections.handToItem; the owner,
    // 2026-11-05: "attach the report or fyi list to the prompt box on bottom and make them type in"): no second box. Its Send is this Start
    const v = coding ? "coding_agent" : "regular_agent";
    // ...A REPORT THE SAME (the owner, 2026-11-16: "report or dashboard or fyi they should all work the same ... it requires user prompt on what
    // they want to know about it"): his words start the task, its Came from the report and the agent working - never an empty task waiting on him
    if (handToItem(item.key, { verb: v, items: [{ key: item.key, title: item.title || item.ref || "this item" }],
      start: (o) => startOnItem(item, { verb: o.verb, text: o.text, files: o.files, line: o.line }) })) { setAgentOn(null); return; }
    setAgentOn({ item, coding });
  };
  // ...and its Start: the hand-off's own proposal, carrying what was said and the agent chosen (concierge.propose_direct), run at
  // once - the box was the confirmation. The walk then does what a hand-off always did: the task opens, working (runProposal)
  // ...`line`: the name his page drew his words by at the press, which the server's line takes (one line, never two); `also`: the other items on
  // the box (an FYI handful's lines) - the task's material beside the item, never words added to his
  const startOnItem = async (item, o) => {
    const { data } = await api.post("/api/concierge/propose", { verb: o.verb, key: item.key, table: true, exact: true, text: o.text || null,
      agent: o.agent || null, brain: o.brain || null, pick: o.pick || null, model: o.model || null, files: o.files || [], press: true,
      line_id: o.line || null, also: o.also || [] });
    if (!data?.id) throw new Error(data?.say || "It did not start.");
    setAgentOn(null);
    const why = notStarted(await runProposal({ ...data, key: data.key || item.key }, { own: true }));
    if (why) throw new Error(why);              // ...its box takes the working line down and says it (ItemAsk)
    // ...his Send is a move on the item: its rail row goes where the start put it - a task, under Tasks - never pinned where the item stood
    // (the owner, 2026-12-22: "in the rail it does not move to task"; funnelPile.pinOf)
    tablePressed();
  };
  // ...and the start every item's own box takes his line by (ItemSections.startsItems): the box is this road, never a second one
  startsItems(startOnItem);
  // THE CALENDAR'S ANSWERS (calwrite.py): Accept and Decline tell the calendar at the press (the owner, 2026-11-26) and say what went;
  // Propose a new time and Find a time are his ask to the task's agent, which raises the answer as its card (server _cal_ask). A send that
  // failed is that card, its way past it on it. A card that may not write says so in one line, with its sign-in as the way out (failures.py's fix).
  const calendarDrafted = (data, item) => {
    if (!data?.ok) {
      setMsgs((m) => [...m, { id: lineId("r"), role: "receipt", status: "error", text: data?.say || "That could not be drafted.", tid: item?.tid, ref: item?.ref,
        chips: [...(data?.fix?.href ? [{ verb: "go", href: data.fix.href, label: data.fix.label }] : []), { verb: "next", label: btn("next") }] }]);
      return;
    }
    if (data.sent || !data.reviewId) {
      setMsgs((m) => [...m, { id: lineId("r"), role: "receipt", status: "done", text: data.say, tid: item?.tid, ref: item?.ref, chips: [{ verb: "next", label: btn("next") }] }]);
      putOnTable(null, "sync"); return;
    }
    setLit({ verb: "approve", label: btn("approve"), line: "", key: `review:${data.reviewId}`,
             tid: item?.tid ? Number(item.tid) : null, landed: false });
    putOnTable(null, "sync"); deferInChat(() => surfaceRef.current?.(`review:${data.reviewId}`), 300);
  };
  const calendarAnswer = async (item, act) => {
    setBusy(true); setErr("");
    try { calendarDrafted((await api.post(`/api/messages/${item.mid}/calendar`, { act })).data, item); }
    catch (e) { setErr(errText(e)); } finally { setBusy(false); }
  };
  // ONE road for every action word in the chat. A word the assistant offered is a word that runs: the
  // verb goes to the same proposal endpoint a card button uses, with the target explicit. The two that
  // are not proposals keep their own immediate behaviour - a reply DRAFTS (PW-126), Next moves the walk
  // and puts down what it left. An OPTIONS choice is not a verb at all: it goes back as the owner's words.
  // `at`: the button pressed, where a question of its own opens (Not for me's how far)
  const runChip = async (c, anchor, at = null) => {
    // ...one move at a time: a press over the Assistant's turn does nothing - but Next over a walk move that is out is queued behind it (surface)
    if ((busy && !(c.verb === "next" && walkOut.current)) || resetting || !c || (c.verb === "next" && deferredChat.current.size)) return;
    if (c.ask) { send(c.ask); return; }
    if (c.verb === "newtask") { browseRef.current?.("new", {}); return; }
    // THE PLACE THAT FIXES IT (concierge.recover, outbound.Fixable): an app link, opened on the canvas like any other
    if (c.verb === "go" && c.href) { openAppLink(c.href); return; }
    // ...a receipt's own task, and its bug report, from the row (they were buttons in the line)
    if (c.verb === "opentask" && c.tid) { openTaskRef.current?.({ tid: c.tid }); return; }
    // ...and the app's own trouble the chat could not fix (troubleshoot.chips): drafted from what it found, not the page's last error
    if (c.verb === "bug") { openBugReport(c.report || shownError(c.text)); return; }
    // ...and the end of the walk's way to walk again: the day card's own button and handler, on the row (the owner, 2026-10-22)
    if (c.verb === "walk") { start(null); return; }
    if (c.verb === "tour") { await setup(); return; }
    const item = currentRef.current || currentItem;
    const key = item?.key || current;
    if (c.verb === "next") { surface(null, null, key, !item); return; }
    // MARK DONE UNDER A SEND'S RECEIPT: the task it names, closed by the one close - the item it was may be gone already (its draft
    // went), so this never asks the table for it - then the walk goes on
    // ...through the walk when it is the task on the table (railwalk.leave); one off the table is closed and the walk left alone
    if (c.verb === "close" && c.tid) {
      const on = Number(item?.tid) === Number(c.tid) ? item.key : null;
      if (on) { if (!(await leave(on, "done")).error) setMsgs((m) => pressChip(m, c)); return; }
      setBusy(true); setErr("");
      try {
        await runOperation(api, "task.complete", c.tid);
        setMsgs((m) => pressChip(m, c));          // ...and Mark done's badge on the send's line, not "TQ-0001 marked done." (2026-10-22)
        loadPile(true);
      } catch (e) { setErr(errText(e)); } finally { setBusy(false); }
      return;
    }
    // SEND TO AGENT ASKS WHAT FIRST (the owner, 2026-10-23): the agent box opens where the item is - nothing starts at the press
    if (AGENT_VERBS.includes(c.verb) && !c.text) { askAgent(item, c.verb); return; }
    // one item by name - one the walk already showed and will not repeat yet ("N things you've already seen")
    if (c.verb === "open" && c.key) { surface(c.key); return; }
    // REMIND ME asks for the day - the task page's own picker - and the walk moves on once it is put away
    // CONTINUE SESSION asks what to tell it (optional), then the agent picks up - the walk moves on (A19)
    if (c.verb === "continue") { if (item?.tid) setContinueOn({ task: { TaskId: item.tid }, anchor: anchor || null, ref: item.ref }); return; }
    // ...an Advisor idea's own day when it has no task: the idea sleeps until then (C5, 2026-09-27)
    if (c.verb === "defer" && item?.kind === "idea" && item?.idea) { setRemindOn({ task: { TaskId: `idea-${item.idea}` }, path: `/api/assistant/ideas/${item.idea}/snooze`, anchor: anchor || null, ref: item.ref }); return; }
    // ...and with its agent still open the picker says to Stop and save first, instead of offering days (2026-10-01)
    if (c.verb === "defer") { if (item?.tid) setRemindOn({ task: { TaskId: item.tid, RemindAt: item.remind_at || "" }, key: item.key, anchor: anchor || null, ref: item.ref, said: litDayRef.current }); return; }
    if (c.verb === "reply" || c.verb === "redraft") { await decide({ verb: c.verb }); return; }
    if ((c.verb === "accept_invite" || c.verb === "decline_invite") && item?.mid) { await calendarAnswer(item, c.verb === "accept_invite" ? "accept" : "decline"); return; }
    if ((c.verb === "propose_time" || c.verb === "find_time") && item?.mid) { await calendarAnswer(item, c.verb === "propose_time" ? "propose" : "schedule"); return; }
    // A FAILED ACT'S WAY ON (concierge.recover): the same confirmation once more, or the close-out's own GitHub button
    if (c.verb === "retry" && c.op) {
      await runProposal({ id: c.op, version: c.version, kind: c.kind, label: btn("try_again"), key: item?.key, tid: item?.tid, ref: item?.ref,
                          settles: !!c.settles });
      return;
    }
    // ...a failed proposal told something more (Send anyway: past a delivery nobody can confirm) - the same proposal, revised, run again
    if (c.verb === "revise" && c.op) {
      setBusy(true); setErr("");
      let op = null;
      try { op = (await api.patch(`/api/operations/${c.op}`, { params: c.params || {} })).data; }
      catch (e) { setErr(errText(e)); }
      finally { setBusy(false); }
      if (op) await runProposal({ ...op, label: c.label, key: item?.key, tid: item?.tid, ref: item?.ref, settles: !!c.settles });
      return;
    }
    // ...a hand-off that stopped for a repository: that repository, then the same confirmation again
    if (c.verb === "repo" && c.op) {
      setBusy(true); setErr("");
      let op = null;
      try { op = (await api.patch(`/api/operations/${c.op}`, { params: { ...(c.params || {}), repo: c.repo } })).data; }
      catch (e) { setErr(errText(e)); }
      finally { setBusy(false); }
      if (op) await runProposal({ ...op, label: c.label, key: item?.key, tid: item?.tid, ref: item?.ref, settles: !!c.settles });
      return;
    }
    if (c.verb === "closeout" && c.rid) {
      setBusy(true); setErr("");
      try {
        await api.post(`/api/reviews/${c.rid}/closeout/${c.act}`);
        setMsgs((m) => pressChip(m, c));          // its badge on the line it was under, not a sentence (the owner, 2026-10-22)
      } catch (e) { setErr(errText(e)); } finally { setBusy(false); }
      return;
    }
    // NOT FOR ME ASKS HOW FAR ON THE DESK TOO (the owner, 2026-11-10: "yes on 1"): the phone asks it with numbered answers; here they are a
    // small menu under the pressed button (buttons.json `choices`), one press to pick - that answer runs once, as its own verb, and nothing
    // is carried onto the next item (452dc79fa: the chip that offered them after the press rode onto the next bar)
    if (liveVerb(c.verb) === "not_ours" && !c.how && at && howFar(item).length > 1) { setHowOn({ at, c, how: howFar(item) }); return; }
    setBusy(true); setErr("");
    try {
      // Prep me is gone (buttons.json `removed`): an old saved chip of a removed verb runs as the verb it became, or not at all
      const verb = liveVerb(c.verb);
      if (!verb) return;
      if (c.revision) await pressAdvice({ verb, key, revision: c.revision }); else await proposeDirect(verb, key, true, null);
    } catch (e) { setErr(errText(e)); } finally { setBusy(false); }
  };
  // a dry run of a proposed report (PW-195): the server refuses anything that could write
  const previewProposal = async (p) => (await api.post(`/api/operations/${p.id}/preview`)).data;
  // ...its card folds at his press (the owner, 2026-12-14: "all buttons instant"): what the DELETE answers changes nothing drawn - one gone
  // already is as cancelled - so the card no longer waited on it
  const cancelProposal = async (p) => {
    api.delete(`/api/operations/${p.id}`).catch(() => { /* it may be gone already */ });
    const out = afterCancel(p);
    setMsgs((m) => [...m.map((x) => (holdsProposal(x, p) ? { ...x, proposal: { ...x.proposal, ...(p.replaces ? p : {}), status: out.status } } : x)),
                     { id: lineId("r"), role: "receipt", text: out.receipt, tid: p.tid, ref: p.ref, chips: [{ verb: "next", label: btn("next") }] }]);
  };
  // the table is put down - nothing is chosen in its place: a sweep does only this and leaves Next to the owner's finger
  const clearTable = () => putOnTable(null, "sync");
  // `pressed`: the label of the button that did it - the folded card wears it as its badge, and no line is said (the owner, 2026-10-22:
  // "we don't need that text ever"). Given, the act landed already; null, only the settle below does it
  // ...ONCE per item while its settle is out: a double-click on an FYI batch's "All read, next" posted two settles of the same batch
  // (the overnight walk, 2026-10-26) - the second click lands before the batch has folded
  const doneFor = useRef(null);
  const done = async (pressed) => {
    if (current && doneFor.current === current) return;
    doneFor.current = current;
    try { await settleDone(pressed); } finally { doneFor.current = null; }
  };
  const settleDone = async (pressed) => {
    // the card folds to its line the moment its verb is pressed - see interactiveCardIndex
    setMsgs((m) => { const i = interactiveCardIndex(m);
      return i < 0 ? m : m.map((x, j) => (j === i ? { ...x, done: true, ...(pressed ? { pressed } : {}) } : x)); });
    // ...and the row is settled and the walk goes on in ONE move (railwalk.leave "settle"); a settle that did NOT happen unfolds the card
    // with the reason - folding it and walking on said it had
    if (!current) { await surfaceRef.current?.(); return; }
    const { error } = await leave(current, "settle", pressed ? { pressed } : {});      // ...its badge the server's too: a reload draws it
    // ...and "didn't answer" only when it did not: a refusal Taskuary gave has its own words on the line below (errText)
    if (error) setMsgs((m) => [...m.map((x) => (x.done && x.card?.key === current ? { ...x, done: false } : x)),
      { id: lineId("r"), role: "receipt", status: "error", chips: [{ verb: "next", label: btn("next") }],
        text: error?.response ? "Not done - it is still here." : "Not done - Taskuary didn't answer. It is still here; press it again." }]);
  };
  // Setting Taskuary up: the scripted walk, one stop per message so the conversation keeps the
  // trail. Nothing here reaches a model - a question typed during it is an ordinary turn, answered
  // beside the walk, and Next picks the script back up where it was.
  // TWO THINGS ARE CALLED "walk" IN THIS FILE. This set - pushStop/setup/walkTo/walking/
  // walkAdvances - is the SCRIPTED TOUR of the app: static stops, no AI, no task behind it.
  // `enterWalk`/`setWalk`/`walk` further down is the AI-LED WALK-THROUGH of one task, which opens
  // GeneralWorkspace on a real session. They share nothing but the word.
  const pushStop = (data) => {
    const stop = (data.stops || [])[data.at];
    if (!stop) return;
    setMsgs((m) => [...m, { id: lineId("w"), role: "assistant",
      card: { ...stop, kind: "walk", lane: "report", total: data.total }, options: [] }]);
  };
  // A stop that did its work in place re-reads itself, so the tick lands on the card you are looking
  // at rather than waiting for the next press. It patches THAT message by id and pushes nothing: a
  // second card for a step you just finished would read as the walk going backwards.
  const walkSaved = async (id) => {
    try {
      const { data } = await api.get("/api/setup/walk");
      setMsgs((m) => m.map((x) => {
        if (x.id !== id || !x.card) return x;
        const fresh = (data.stops || []).find((s) => s.key === x.card.key);
        return fresh ? { ...x, card: { ...fresh, kind: "walk", lane: "report", total: data.total } } : x;
      }));
    } catch { /* the card stays as it is; the save itself already succeeded */ }
  };
  // ...and the OTHER door, which this walk took the name of: "set something up" - a report, a
  // connection, an automation - is the assistant's own walk-through of a thing you describe. The
  // scripted walk inherited the identifier `setup` and with it the welcome block's button, so the
  // chip still reading "Set up a report or workflow" opened the fourteen-stop tour of the app.
  const [walking, setWalking] = useState(false);        // guards the chip against a double-click
  const setup = async () => {
    if (walking) return;
    // typed or pressed, Set up Taskuary is the one setup mode the top bar's Setup opens (the owner, 2026-10-16) - its card in the chat
    // was the same questions with the chat box still under them
    if (!DEMO) { setFirstRun(true); return; }
    if (DEMO) {
      // ...an `a` id: the Assistant speaking up, so the chat window it is said in opens on it (popLast) - a `w` one was said into a shut window
      setMsgs((m) => [...m, { id: lineId("a"), role: "assistant", text:
        "## Set up Taskuary on your own machine\n\nThis browser demo uses fictional data and cannot connect an inbox. "
        + "[Download Taskuary for Windows](https://github.com/ldbumble/taskuary/releases/latest/download/TaskuarySetup.exe) or "
        + "[follow the installation guide](https://taskuary.com/docs/).\n\n"
        + "In your installed app: enter your name, choose an AI, connect one mailbox or chat, and sync your first messages. "
        + "The setup guide helps you through each step. Hosted AI receives the context needed for the task; a local model keeps those prompts on your machine." }]);
      setPopOpen(true);                  // the visitor pressed Setup: their own press opens the window the answer is in
      return;
    }
    setWalking(true);
    try { pushStop((await api.get("/api/setup/walk")).data); }
    catch { setMsgs((m) => [...m, { id: lineId("w"), role: "receipt", status: "error", text: "The walk-through didn't load.", chips: [{ verb: "tour", label: btn("try_again") }] }]); }
    finally { setWalking(false); }
  };
  // -1 is Finish: walking off the end clears the place server-side, so the next press starts over.
  // The same guard as the chip: Next is a POST, so a double-press moved the place twice and pushed
  // two stop cards into the conversation.
  const walkTo = async (at) => {
    if (walking) return;
    setWalking(true);
    try {
      const { data } = await api.post("/api/setup/walk", { at });
      if (walkAdvances(at, data.total)) pushStop(data);
      else setMsgs((m) => [...m, { id: lineId("w"), role: "receipt",
        text: "Walk finished. Change my setup below starts it again any time.", chips: IDLE_CHIPS }]);   // the button it named had gone with the welcome block
    } catch {      // the card stays where it is; nothing was lost - but a press that did nothing says so
      setMsgs((m) => [...m, { id: lineId("w"), role: "receipt", status: "error", text: "That step didn't load. Press it again." }]);
    }
    finally { setWalking(false); }
  };
  // Start over: the server's reset (place -> 0), then the first stop as a fresh card. Not walkTo(0):
  // that is a move to stop 1 from wherever you were, and the receipt trail would read as one.
  const walkRestart = async () => {
    if (walking) return;
    setWalking(true);
    try { pushStop((await api.post("/api/setup/walk/reset")).data); }
    catch { setMsgs((m) => [...m, { id: lineId("w"), role: "receipt", status: "error", text: "The walk didn't start over. Press Start over again." }]); }
    finally { setWalking(false); }
  };
  // The walk's task, fetched once so GeneralWorkspace has the row it needs (it owns everything
  // after that: the session, the provider, the browser beside the thread).
  const enterWalk = async ({ tid, ref, title }) => {
    try {
      const { data } = await api.get(`/api/tasks/${tid}`);
      setWalk({ tid, ref, title: title || data.task?.Title || "", task: data.task });
      try { localStorage.setItem(WALK_KEY, String(tid)); } catch { /* private mode */ }
    } catch (e) { setErr(errText(e)); }
  };
  // Leaving puts the WALK down, never the task: the session keeps whatever it was doing and the
  // row is on the Board. This is a change of what this pane is showing, so it asks the server for
  // nothing (PW-166 - a background update reaches the table by the owner's own navigation).
  const leaveWalk = () => {
    setWalk(null);
    try { localStorage.removeItem(WALK_KEY); } catch { /* private mode */ }
  };
  // A reload does not abandon the walk. The id is all this browser kept; the TASK says whether it
  // is still one - closed, dropped or reopened as something else and this shows the chat instead.
  useEffect(() => {
    let live = true;
    let tid = null;
    try { tid = localStorage.getItem(WALK_KEY); } catch { /* private mode */ }
    if (!tid) return undefined;
    api.get(`/api/tasks/${tid}`).then(({ data }) => {
      if (!live) return;
      if (isOpenWalk(data.task)) setWalk({ tid: Number(tid), ref: data.task.Ref || `TQ-${String(tid).padStart(4, "0")}`, title: data.task.Title, task: data.task });
      else try { localStorage.removeItem(WALK_KEY); } catch { /* private mode */ }
    }).catch(() => { try { localStorage.removeItem(WALK_KEY); } catch { /* private mode */ } });
    return () => { live = false; };
  }, []);
  const handOff = async (text) => {
    if (!text.trim() || busy) return;
    setBusy(true); setErr("");
    setMsgs((m) => [...m, { id: lineId("u"), role: "user", text }]);
    try {
      const { data } = await api.post("/api/concierge/setup", { text });
      // ...and we STAY here, and the walk STARTS here. Opening the task yanked the owner off the
      // Assistant tab the moment they asked for a walk-through (the 2026-09-03 break test) - so it
      // stopped navigating, and then nothing walked them at all: a cold row and "open it when you
      // want to start" (the owner, 2026-09-10: "it's supposed to walk me through this?"). The
      // conversation binds to that task's own session instead. Its browser comes with it, and
      // leaving the walk is a button, not a navigation.
      setMsgs((m) => [...m, { id: lineId("r"), role: "receipt", tid: data.taskId, ref: data.ref,
                              text: `${data.ref} — "${data.title}". The walk is below; nothing changes until you say so.` }]);
      enterWalk({ tid: data.taskId, ref: data.ref, title: data.title });
    } catch (e) { setErr(errText(e)); }
    setBusy(false);
  };
  // past chats are read, a page at a time (PW-157): listing them changes nothing on the server
  const [chatsNext, setChatsNext] = useState(null);
  const [chatsErr, setChatsErr] = useState("");
  const openChats = async () => {
    setChatsOpen(true); setChatsLoading(true); setChatsErr("");
    // said INSIDE the list: the page's own error line sits under this overlay, which read "No earlier chats yet." instead
    try { const { data } = await api.get("/api/concierge/chats", { params: { limit: 25 }, timeout: 10000 }); setChats(data.data || []); setChatsNext(data.next || null); }
    catch (e) { setChatsErr(`Past chats didn't load - ${errText(e)}`); }
    setChatsLoading(false);
  };
  const moreChats = async () => {
    if (!chatsNext) return;
    setChatsLoading(true);
    try { const { data } = await api.get("/api/concierge/chats", { params: { limit: 25, before: chatsNext }, timeout: 10000 }); setChats((c) => [...c, ...(data.data || [])]); setChatsNext(data.next || null); }
    catch (e) { setErr(errText(e)); }
    setChatsLoading(false);
  };
  // New chat and Continue on an earlier one are the same swap: the server changes which chat is live, the page redraws it
  const swapChat = async (path) => {
    if (busy || resetting || turnFlight.current) return;
    chatEpoch.current += 1;
    resettingRef.current = true;
    cancelDeferredChat();
    pileForcePending.current = false;
    setResetting(true);
    // Clear first. Archiving is not a prompt and must never draw Taskuary's thinking animation.
    // Keep provider and pile metadata on screen while the server swaps the hidden durable chat.
    only.current = sharedFilter.current && sharedFilter.current !== "{}" ? `view:${sharedFilter.current}` : null;
    putOnTable(null, "sync");
    setMsgs([]); setText(""); setWork([]); setErr("");
    setOld(null); setChatsOpen(false);
    setState((s) => s ? { ...s, messages: [] } : s);
    try {
      await api.post(path, null, { timeout: 30000 });
      await loadState();
      resettingRef.current = false;
      setResetting(false);
      // If a pre-reset request is still draining, this records one fresh read to run after it.
      await loadPile(true);
    } catch (e) {
      resettingRef.current = false;
      setResetting(false);
      // A failed archive restores the authoritative thread; never leave a client-only blank
      // conversation that would still carry the previous model context on its next turn.
      try { await loadState(); } catch { /* preserve the archive error below */ }
      setErr(errText(e));
    }
  };
  const newChat = () => swapChat("/api/assistant/dock/new");
  // an earlier chat could only be read - going back to where it left off meant making a task of it (TQ-1161)
  const continueOld = () => old && swapChat(`/api/concierge/chats/${old.taskId}/continue`);
  const openOld = async (c) => {
    if (c.open) { setOld(null); setChatsOpen(false); return; }
    try { const { data } = await api.get(`/api/concierge/chats/${c.taskId}`); setOld({ ...c, messages: data.messages || [] }); setChatsOpen(false); }
    catch (e) { setChatsErr(`That chat didn't open - ${errText(e)}. Click it again.`); }
  };
  // THIS CHAT'S OWN AI (the owner, 2026-10-29: the composer's model picker - per chat, never Settings): an empty pick is the Assistant's default again
  const chatAi = async (pick) => {
    setModelEl(null);
    const p = (state?.providers || []).find((x) => x.pick === (pick || state?.defaultPick));
    // ...the pick named on the composer at his press (the owner, 2026-12-14: "all buttons instant"), what the server keeps laid over it after
    const was = state;
    if (p) setState((s) => ({ ...s, pick: p.pick, provider: p.label || p.pick, model: p.model || "", chatPick: !!pick }));
    try { const { data } = await api.post("/api/concierge/chat-ai", { pick, model: null });
      setState((s) => ({ ...s, pick: data.pick, provider: p?.label || data.pick, model: data.model || p?.model || "", chatPick: !!data.chatPick })); }
    catch (e) { if (was) setState((s) => ({ ...s, pick: was.pick, provider: was.provider, model: was.model, chatPick: was.chatPick })); setErr(errText(e)); }
  };
  const toggleSpeak = () => { const v = !speakOnState; setSpeak(v); try { localStorage.setItem("taskuary_speak", v ? "1" : "0"); } catch { /* private mode */ } if (!v) window.speechSynthesis?.cancel(); };
  // a card's link to its message ("<name>'s message ↗", an idea's Based on): that message's own card, on the table (openMsgCard)
  const timeline = (mid) => openMsgRef.current?.(mid);
  const handOver = async (d, mode = "desktop") => {
    if (busy || resetting) return;
    setBusy(true); setErr("");
    try { await api.post("/api/concierge/handoff", { channel: d.channel, mode }); await loadState(); }
    catch (e) { setErr(errText(e)); } finally { setBusy(false); }
  };
  // a row pulled off the rail - the pipe's or the Timeline's - goes on the table exactly as the pipe's
  // own click does, by the same key (so the server puts the same item up, whichever list it came from)
  // The pile IS the assistant's walk, so pulling one always answers in the chat. In task mode the
  // stage was showing the "Pick anything on the left" placeholder instead, so a click on a pipe row
  // put a turn somewhere invisible and read as nothing happening at all (the owner, 2026-09-04: "I
  // clicked on task and it just made the morning digest disappear and nothing hovered and opened").
  const walkSection = (level) => {
    // A HEADING OPENS ITS FIRST ROW, and Next walks on down the rail from it - past the section's end, with no "Reports done." stop
    // (Q6, 2026-10-30). WHICH row is first is railwalk.section's to say, as every walk move is
    // ...AND IT IS THAT ROW'S PRESS (the owner, 2026-12-14: "all buttons instant"): a heading drew only "…" until the server named the row, where
    // the rail the page holds names it - the first row drawn under it - and a row pressed is drawn at once. Only a rail not read yet asks
    setRailOpen(false); if (old) setOld(null); browseDown();
    const first = (pileRef.current?.items || []).find((i) => levelOf(i) === level && !i.settling);
    if (first) railPress(first.key);
    else surface(null, null, null, false, "section", { level });
  };
  // The five pages share a single canvas entry. Keep its identity across tab changes.
  const browse = (area, state = {}, tab = false) => {
    if (area === "connections") readLists(api);        // its lists asked for now, beside its chunk (connectorLists.js)
    navHow.current = "push";
    setRailOpen(false); if (old) setOld(null); setExpanded(false);
    const id = lineId("b");
    // THE SAME AREA MOVES ITS CARD: a link or a button for the area already open re-places that card, never posts a second
    // one - a second unmounted the first mid-dialog (a #skill link opening New skill), and old links posted two
    setMsgs((m) => {
      const live = [...m].reverse().find((x) => x.role === "browse" || (x.card && !x.card.background_event));
      if (tab && live?.role === "browse" && !live.down) {
        const saved = { ...live.saved, [live.area]: live.state };
        return m.map((x) => x === live ? { ...x, area, saved, state: saved[area] || {} } : x);
      }
      if (live?.role === "browse" && live.area === area) return m.map((x) => (x.id === live.id ? { ...x, state, saved: live.down ? undefined : x.saved, down: false } : x));
      return [...m, { id, role: "browse", area, state }];
    });
    putOnTable(null, "view");                          // its top in view, held there while it loads
  };
  // A TASK OPENED BY NAME - a link, a notification, the Board, a card's "Open TQ-0005" - is shown the same way the walk
  // shows one: its task view, as the newest line (the canvas redesign: the Tasks tab is gone)
  // A ROW, A TASK OR AN FYI PUTS THE BROWSE CARD DOWN AT THE CLICK, as one sidebar area replaces another (the owner, 2026-10-01:
  // "if i click on settings while hub is open it closes hub right away ... same should happen if you hit show task after
  // connection tab open"): the open view folds to its line now, and the "…" waits under it while the item loads
  // ...but a New card left behind is no record of anything - nothing was made - so it goes, the way its Cancel takes it: folded,
  // it stood in the chat as a bare "New" (the walk click-through, 2026-10-17)
  const returnFromPages = () => {
    setRailOpen(false);
    browseDown();
    putOnTable(null, "view");
  };
  const browseDown = () => { openCardRef.current = null; setMsgs((m) => m.filter((x) => !(x.role === "browse" && x.area === "new"))
    .map((x) => (x.role === "browse" && !x.down ? { ...x, saved: undefined, down: true } : x))); };
  // ...and it goes the rail's own road (2026-10-19 UI walk): a task opened by name was put down as a bare "task:N" card the server
  // never heard of, so the rail marked nothing, Next served it again and a reload put back the walk's last item. The server answers
  // `task:N` for any task (funnel.item_for_key), through the task's own row when the rail has one. Only a busy walk, which refuses
  // a pull, still lands the bare card - opening must never do nothing.
  // ...and A TASK ASKED FOR WHILE A TURN IS IN FLIGHT goes at once, beside it (surface `beside`): the start or act it rides in on is its own move's
  const openTaskCard = (req) => {
    setExpanded(false); setFoldedKey(null);
    if (setupOn.current) setOverSetup(true);
    pull(req.row?.key || `task:${req.tid}`, null, req.row, !!req.back, req.start || req.act ? { tid: req.tid, autostart: req.start || null, act: req.act || null } : null);
  };
  browseRef.current = browse; openTaskRef.current = openTaskCard; browseDownRef.current = browseDown;
  // ...and a line typed while it came up (askLater, at send) goes once it is up, one at a time: each is its own turn, answered before the next goes
  useEffect(() => {
    if (busy || resetting || turnFlight.current || !askLater.current.length) return;
    const [t, ...rest] = askLater.current; askLater.current = rest;
    send(t, true);
  }, [busy, resetting]);   // eslint-disable-line react-hooks/exhaustive-deps
  // a pull lands through surface() -> landed() -> putOnTable. ONE ASKED FOR WHILE A MOVE IS IN FLIGHT IS DRAWN AT ONCE from its rail row
  // (the owner, 2026-11-03) AND ITS MOVE GOES AT ONCE, beside that one (surface `beside`, 2026-12-10) - whose answer then fills its own line and
  // leaves the table alone (landed `off`). Nothing is queued: one road, busy or not.
  const pullRef = useRef(null), pressRowRef = useRef(null);   // ...pressRowRef: a rail row pressed by number (railPress, below)
  // `made`: the row of a task New just made (funnelPile.madeRow), which no rail row holds yet - drawn at the press as a rail row is
  // `back`: a search pick's own open - an item off the rail is brought back onto it (SearchEverything PICK, railwalk.open)
  const pull = (asked, asUser, made = null, back = false, extra = null) => {
    // ...ONE ROAD TO A TASK (the owner, 2026-11-20: "Back is really slow"): Back, Forward, a link and search ask for `task:N`, which no rail row
    // is keyed by - so nothing was drawn at the press and the table waited for the server's whole read (~800 ms against ~300 for the same task
    // pressed on the rail). The task's own rail row is the one asked for, drawn at once and filled in place, as a rail press does
    const tidOf = /^task:(\d+)$/.exec(asked || "")?.[1];
    const railRow = (pileRef.current?.items || []).find((i) => (i.key === asked || (tidOf && String(i.tid) === tidOf)) && !i.settling);
    // ...and A TASK OFF THE RAIL (closed, done) that this page has had on its table is drawn at once from what it last held, filled in place
    // as its read comes (the owner, 2026-11-20: "revisits never wait") - only a first-ever open waits for the server
    const seen = !railRow && tidOf && seenItems.current.get(tidOf);
    // ...the press's own row first (made - a search hit knows if the task is closed), and a kept copy is drawn on the table only: it is the
    // task as it stood when last seen, so it lends no rail row (offRail) - Search drew a closed task's old open row for a beat (owner, live)
    // ...AND A FIRST-EVER OPEN FROM THE TASK'S OWN READ (readRow): held, or asked ahead and still on its way
    let read = !railRow && !seen && tidOf ? readRow(tidOf, heldTask(tidOf)) : null;
    let row = railRow || (made?.key === asked ? made : null) || (seen ? { ...seen, key: asked, offRail: true } : null) || read;
    const key = row?.key || asked;
    const ahead = () => {
      rowsDrawn.current += 1; setRailOpen(false); browseDown(); setExpanded(false);
      const id = lineId("a"), line = { id, role: "assistant", text: "", options: [], chips: [], card: row, ahead: true };
      drawnAhead.current = line;
      setMsgs((m) => [...m, line]);
      putOnTable(row); setFoldedKey((k) => (k === row.key ? null : k));
    };
    // ...and the task an item on the table just became, under that item's own key (openStarted): the same row, now its task - drawn at once too
    const became = !!made?.tid && key === currentRef.current?.key && Number(made.tid) !== Number(currentRef.current?.tid || 0);
    navHow.current = "push";
    if (setupOn.current) setOverSetup(true);                // during setup it opens over setup, which waits where it was (W2)
    // ...and the row it leaves is off the table at the press (`opening`): New's Send put the new task's pull out and the FYI under New wore
    // "on the table" again until the task loaded (the owner, 2026-11-05)
    setOpening(key && key !== currentRef.current?.key ? key : null);
    // ...but New's own press, opening the task it just made, keeps the card up - its button spinning - until that task is on the table
    // (holdsNew): put down at the press, the task it was opened over came back under the "…" (the owner, 2026-11-09)
    const held = !made && holdsNew(msgsRef.current, browsingRef.current, pileRef.current?.items, key);
    // ...its read - on its way, else asked now (a cold link: nothing read it ahead) - is waited for (the task's whole answer, tens of ms) and drawn,
    // and the move goes behind it to fill it in place
    const go = () => {
      // The search move returns the reopened detail. Never flash its cached closed card first.
      const restoring = back && (row?.closed || ["done", "dropped"].includes(heldTask(tidOf)?.task?.Status));
      if (!restoring && (made || seen || read) && row !== currentRef.current && (key !== currentRef.current?.key || became)) ahead();
      setRailOpen(false); if (old) setOld(null); if (!held) browseDown();
      const going = surface(key, asUser || null, null, false, "next", back ? { back: true } : null, extra);
      if (held) Promise.resolve(going).finally(() => browseDownRef.current?.());
    };
    const coming = !row && tidOf ? aheadTask(tidOf) || prefetchTask(api, tidOf) : null;
    if (coming) coming.then((d) => { if ((read = readRow(tidOf, d))) row = read; go(); }); else go();
  };
  pullRef.current = pull;

  // A MESSAGE ASKED FOR BY ID - a card's "<name>'s message ↗", an idea's "Based on", a #msg= link - is put on the table as ITS card, the
  // one the walk shows for it (funnel.item_for_key answers msg:N for any message, through its task's row when it has one). It opened a
  // second view of the row on the stage - Summary / Message / Triage / Agent, titled "undefined in chat" - which the owner had taken
  // for gone (2026-10-20: "it should not take you there regardless"). Asked for mid-turn, it goes beside the turn as a task does.
  const openMsgCard = (mid) => { if (mid) pull(`msg:${mid}`); };
  openMsgRef.current = openMsgCard;

  // THE DAY'S OPENER, one drawing: the empty chat's welcome, and the "Today" card the chat records when the owner sits down
  // (welcome.arrive) - that card drew a row list of its own, which was not the opener (the owner, 2026-10-08)
  const welcome = (m = null) => firstRun ? (
    // FIRST RUN (the owner, 2026-10-14: "first time you login the setup ... on the assistant canvas"): three questions in place of
    // the day, until the walk starts. The popup checklist is gone; this is the one road.
    <div className="tq-msg tq-welcome-msg"><div className="avatar"><AssistantMark /></div>
    <div className="tq-welcome"><FirstRun onChanged={() => loadPile(true)} onWalk={() => { setFirstRun(false); start(null); }}
      onFinish={() => { setFirstRun(false); loadPile(true); }} hidden={setupCovered.current} /></div></div>
  ) : (
    <div className="tq-msg tq-welcome-msg"><div className="avatar"><AssistantMark /></div>
    <div className="tq-welcome">
      {/* TASKUARY SPEAKING, the way every line of the chat is: the mark is the speaker's avatar in
          the left column, never inline with the greeting (the owner, 2026-09-23: "it should be the
          person talking"), and the whole day fits one screen without scrolling */}
      <DayHold loading={pileLoading || mailReading}>
      <DayOpener groups={items.length ? summarize(railPile ? pileRows(railPile) : items).groups : []} onSection={walkSection} onOpen={(k) => pull(k, null)}
        loading={mailReading || pileLoading} top={<TodayActivity onReading={setMailReading} />} />
      {/* no "Nothing is waiting on you - ask me anything" line when the day is empty: the card above says it and the buttons below
          are the choices (the owner, 2026-10-22: "what is this blank text?? buttons do the talking.." / "I hate free text") */}
      {/* ...nor a "Loading..." line under the card (the owner, 2026-10-28: a stray line under the calendar while the opener loaded): the
          card's own "Counting…" says the first read is not in yet */}
      {/* ...nor a line under a greyed Walk explaining why and pointing at the rail (the owner, 2026-10-22:
          "yes remove that walk line too"): the rail's rows are there to click */}
      </DayHold>
      <div className="tq-modes">
        {/* pressable while the day counts or the walk is busy: the press is held (walkQueued) and runs once it can */}
        {/* ...the day fills in above this row as it lands and moves it under the pointer: the press still lands (secondClick.js) */}
        <WelcomeWalk rail={!!walkHost && chatApart} disabled={walkQueued || starting || resetting || (!counting && !canAdvance && !onYou)}
          onClick={() => (counting || walkOff ? setWalkQueued(true) : start(null))}
          title={btnHint("walk")}>{starting || walkQueued ? "Getting your first one..." : btn("walk")}</WelcomeWalk>
        {/* NO "Set up Taskuary" HERE: setup is the Setup button on the top bar, never a choice in the chat (the owner, 2026-10-19) */}
        {/* RUN, not set up: setting things up is the top bar's Setup; this door goes where the reports and workflows ARE
            (the owner, 2026-10-08: "it should be run report/workflow which will take you to reports/workflows") */}
        <button type="button" className="tq-chip" disabled={resetting} onClick={() => onNavigate?.("Reports")}
          title="Your reports and routines - run one now, or see what each found">Run a report or routine</button>
        {/* Only offer chats the owner has already configured. Pairing lives in Phone & chats. */}
        {(state?.doorways || []).map((d) => {
          const active = state.handoff?.channel === d.channel && state.handoff.chat === d.chat;
          return <button key={d.channel} type="button" className="tq-chip tq-chip-chat" disabled={busy || resetting || !canAdvance}
            onClick={() => handOver(d, active ? "resume" : "desktop")}
            title={active ? "Send the saved card to your phone again" : "Start in your private chat. The desktop stays available."}>
            <ChannelIcon channel={d.channel.replace(/_bot$/, "")} sx={{ fontSize: 14 }} />
            {active ? `Resume on ${d.label}` : `Walk me through them in ${d.label}`}
          </button>;
        })}
      </div>
    </div></div>
  );
  // SETUP REOPENS THE SETUP, on the canvas (the owner, 2026-10-15: "restart the initial walk through from the button on top - not the
  // pop up one"): every question open, the day back on Back to my day
  // ...but the browser demo has no setup to run - it cannot connect an inbox - so its door is the install note (setup() above), never
  // a setup that waits on "Getting set up…" for good (the browser CI, 2026-10-15)
  // ...and on the step asked for (setupSteps.openSetup), where setup is already up under what is over it
  setupRef.current = () => {
    if (DEMO) { setup(); return; }
    setFirstRun(true); backToSetup();
    if (window.__tqSetupAsk) window.dispatchEvent(new CustomEvent("tq-setup-go", { detail: window.__tqSetupAsk }));
  };
  // A REMINDER'S RECEIPT, from the walk's picker or the task view's: where it went - one line, and no Take it back (the owner, 2026-10-19:
  // "no take it back button. hate that"): a day picked wrong is picked again with Remind me
  // ...and since 2026-10-22 not even that line: Remind me's badge on the item's card (the owner: "we don't need that text ever"). The day it
  // went to is on the rail's Later row and on the task; a warning about that day is still worth saying
  const remindReceipt = (out, tid, ref, key = null) => {
    setMsgs((m) => { const ms = pressLine(m, { key, tid }, btn("defer"));
      // ...as a warning, not a success: "✓ That is after it is due" ticked a line saying the day picked may be wrong (the 2026-10-25 sweep)
      return out?.warn ? [...ms, { id: lineId("r"), role: "receipt", status: "warn", tid, ref, text: out.warn }] : ms; });
  };
  // ...the Advisor's own move (a task to fix what failed, a proposal) pressed from a phone's row as from this one: the phone's strip had
  // none, so a move the row lacks drew no line and no button there (the matrix's phone pass, 2026-10-20)
  // SEND TO AGENT WITH NO AI IS GREYED, ITS REASON THE HOVER - on a report, an FYI or a mail as on a task (trust audit F3, 2026-10-28): the
  // card's word stood live there and opened a "No AI connected" box (capabilities.cannotStart, the task page's own check)
  // A MOVE PRESSED ON THE TABLE'S TASK (TaskPage's onChanged): the rail lets its row go where the move put it (funnelPile.pinOf)
  const actions = { noAi: cannotStart(caps), openRef: (n) => pressRowRef.current?.(n), movedTo, done, start, handOff, welcome, openTask: onOpenTask, timeline, navigate: onNavigate, items: pileRows(pile),
    reminded: (out, c) => remindReceipt(out, c?.tid, c?.ref, c?.key),
    next: () => runChip({ verb: "next" }), leave, reload: () => loadPile(true), changed: tablePressed,
    // an earlier line back on the table - or the folded item itself, which only unfolds: it never left the table
    // ...and a page opened over it is put away with the fold: the item under it was folded by the page, not by its X
    reopen: (key, onTable) => { if (onTable) { setFoldedKey(null); browseDown(); putOnTable(null, "view"); } else pull(key); },
    browseState: (id, state) => { navHow.current = "push"; holdBottom.current = true; setMsgs((m) => m.map((x) => (x.id === id ? { ...x, state } : x))); },
    browse,
    browseClose: returnFromPages,
    // ...and pressed: the line that wrote it says what it started, as the server now has it (a reload reads the same words)
    openCard,
    walk: walkTo, walkSaved, walkRestart, chip: runChip, busy: busy || deferring || resetting, nextOff: (busy && !flight) || deferring || resetting,
    confirm: confirmProposal, cancel: cancelProposal, propose: proposeDirect, preview: previewProposal, agent: startOnItem,
    surface: (key, note) => {
      if (note) setMsgs((m) => [...m, { id: lineId("r"), role: "receipt", text: note }]);
      deferInChat(() => key ? surfaceRef.current?.(key) : loadPileRef.current?.(), 900);
    } };
  // THE DAY'S OPENER IS THE TOP OF THE CONVERSATION (the owner, 2026-11-01: "let's move the greeting all the way to the top always"):
  // welcome.arrive records it into the same chat, under yesterday's walk, and a folded task card stood over "Good morning". The lines
  // before the last opener are the record of an earlier day - kept on the server, never drawn above the greeting
  const sinceDay = useMemo(() => sinceOpener(msgs), [msgs]), shown = old ? old.messages : sinceDay;
  const walkDots = starting && (msgs.length ? msgs[msgs.length - 1].id : null) === startLast.current;
  const lastBriefId = [...shown].reverse().find((m) => m.card?.kind === "brief")?.id;
  // the live browse card: the newest one, unless the walk has put an item on the table since
  const browsing = useMemo(() => liveBrowseId(shown), [shown]);
  browsingRef.current = browsing;
  // ...and during setup, the task or message opened over it (overSetup): the newest card, drawn alone like a page (W2)
  const setupCard = firstRun && overSetup && !browsing ? [...shown].reverse().find((m) => m.card && !m.card.background_event) || null : null;
  const setupCovered = useRef(false);
  const setupOver = !!(firstRun && (browsing || setupCard));
  setupCovered.current = setupOver;
  useEffect(() => {
    onSetupVisible?.(!!(active && firstRun && !setupOver));
    const leave = () => { setFirstRun(false); setRailOpen(false); };
    window.addEventListener("tq-leave-setup", leave);
    return () => { window.removeEventListener("tq-leave-setup", leave); onSetupVisible?.(false); };
  }, [active, firstRun, setupOver, onSetupVisible]);
  // THE TABLE, ONE RECORD (tableState.js): folded by its X or under a page opened over it, the item keeps its key - and the Advisor
  // keeps quiet, its button never acting on what nobody can see. The strip speaks only for the item on the table, at rest.
  const drawn = old || firstRun || current || cardKey ? null : drawnKey(shown, (c) => showsTask(c, cardFor(c)));
  const table = tableOf({ current, cardKey, drawn, foldedKey, browsing, setup: setupOn.current, over: !!setupCard });
  // ...and the row draws only ITS verbs from the frame it changes (actionRow.rowTable), none of the one a press is leaving: both in one
  // commit, before the paint - no frame shows the old task's buttons, and a press that fails gives them back in the frame it says so
  useLayoutEffect(() => { rowTable(table.key); leaveRow(flight?.from); }, [table.key, flight?.from]);
  // ...and what the rail's tag and the box say of it: a page over it is not it in view (tableWords)
  // ...ONE BOX ON A TASK (the owner, 2026-11-22: "yes" - every task page had the task's "Message the agent..." and this "Ask..." under it):
  // while a task is in view its own box is the only one; the Assistant's comes back on the rail, or over a page opened on top
  // ...by the item's own task, whatever row opened it ("review:5", "processing:…" - the walk, 2026-11-22: "task:N" alone missed every row)
  // ...and what Taskuary made on its own, whose Agent tab has the box (madeHere)
  const taskInView = !!(currentItem?.tid || drawn || /^task:\d+$/.test(table.key || "") || madeHere(currentItem)) && !table.place && !table.folded;
  const tableSays = tableWords(table, currentItem?.ref || (/^task:(\d+)$/.test(table.key || "") ? `TQ-${table.key.slice(5).padStart(4, "0")}` : ""));
  // THE ASSISTANT'S LIGHT OUTRANKS THE ADVISOR'S while its item is on the table: the owner asked for that act in words, and the Advisor's line
  // over it would name another button (assistantLight.js); it goes out at the next press or when the table moves on
  const litTable = { key: table.key, tid: currentItem?.tid ?? Number(/^task:(\d+)$/.exec(table.key || "")?.[1] || 0) };
  const litNow = litPick(lit, litTable);
  // the day typed with Remind me ("remind me Monday"): the walk's picker leads with it (assistantLight's light.day)
  const litDayRef = useRef(null); litDayRef.current = litNow?.verb === "defer" ? litNow.day || null : null;
  useEffect(() => { setLit((l) => litAfter(l, litTable)); }, [litTable.key, litTable.tid, lit]);   // eslint-disable-line react-hooks/exhaustive-deps
  const shownAdvice = table.speaks && !litNow ? adviceShown(advice, { key: table.key, lane: currentItem?.lane }, busy) : null;
  // ...and the same pick for a narrow window's row, drawn at the view's foot (CanvasItem)
  const tableAdvice = advice?.for === table.key ? advice : null;
  viewOff.current = !!table.folded || !!browsing;
  // ...an answer that landed wins: the strip asking for an AI over a line the Advisor did give hid the line and left its button dark
  // ONE DECISION for the strip's word and the button it lights (advice.stripWord): they were chosen apart, and "Connect an AI" stood
  // over a dark Stop and save on an agent that needed nothing (the UI audit's C2, 2026-10-21)
  const { pick: stripPick } = stripWord({ speaks: table.speaks, busy, shown: shownAdvice, lit: litNow, advice, key: table.key, lane: currentItem?.lane });
  // ON A PHONE THE LINE RIDES WITH ITS ROW: the row is drawn at the task view's foot there (CanvasItem), and the line pinned over the
  // composer stood a screen away from the button it lit (2026-10-19) - the view draws both, and the dock none
  const hostedRow = useHosted();
  // NEVER LEFT HANGING (the owner, 2026-10-08: "assistant is leaving user hanging. We need Next button on bottom at least and say hit
  // next to continue"): a Next the server refused because the list moved under it said so in red and left nothing to press - every
  // card above folded, so no card had a row to register. With nothing on the table and the walk able to go on (or a press just
  // refused), the row's floor is Next.
  // ...and only when the ROW IS EMPTY without it: a task card on the table already registers its own Next and verbs, and the floor's
  // "Press Next below" over them read as a bug (README capture, 2026-10-08). What the owner can press is the test, not which card is up
  const rowVerbs = useRowVerbs();
  // setup's lit move on the row - About your work's Next (`about:next`) included: it was never lit, as its id is not `setup:` (2026-10-19)
  const setupLit = !firstRun ? null : (() => { const v = rowVerbs.list.find((x) => /^(setup|about):/.test(String(x.id)) && x.tone === "p" && !x.disabled); return v ? { id: v.id } : null; })();
  const rowEmpty = !rowVerbs.list.some((v) => !String(v.id).startsWith("floor:"));
  // ...and not under a page the owner opened on the canvas (Reports, Connections): they are working there, and the line read
  // as part of that page (the owner's workflow screenshot, 2026-10-15)
  // ...and under a proposal waiting on its Confirm: the item it came from folded away with its row, and the walk must still go on
  // past it (the walk's INLINE, 2026-10-17: the only way on was the card's own buttons in the chat)
  const asked = shown[interactiveCardIndex(shown)]?.proposal, proposing = !!asked && asked.version != null && (asked.status || "proposed") === "proposed";
  // ...and never while the next one is ON ITS WAY (nextComing): "All read, next" folds the batch and its row with it at the press, and
  // the settle plus the walk's grace ran before surface() took `busy` - the floor's Next stood alone on the row for that second, then
  // the next batch's words replaced it (the owner, 2026-10-22: "a next button shows up for a second while the next 4 are loading why??").
  // The "…" under the table is what that second shows; a settle that fails clears nextComing and its receipt offers Next itself
  const hanging = !!state && !old && !walk && !browsing && shown.length > 0 && !busy && !starting && !nextComing && rowEmpty && (canNext || !!err || proposing);
  useVerbs("floor", [{ id: "floor:next", group: "next", label: btn("next"), tone: "p", title: btnHint("next"),
    run: () => { setErr(""); surface(null, null); } }], hanging);
  // NAV: BACK BESIDE NEXT, NO NEXT ON THE LAST ONE (the owner, 2026-10-27: "on the first one no Back, like no Next on the last one"). Next goes
  // when the walk has nothing below (walk.below); what Back means is appLinks.navTarget's alone, from what the view IS (funnelPile.walkPlace)
  const walkNow = walkOf(pile), viewIs = walkPlace({ table, item: currentItem, pile, off: firstRun || !!old || !!walk }), onWalk = viewIs.onWalk;
  const [, setStepped] = useState(0);                 // ...a step of history moves what a page's Back returns to
  useEffect(() => onStep(() => setStepped((n) => n + 1)), []);
  const backNav = navTarget(viewIs);
  // ...lit through a walk move that is out (`flight`): Back or Next pressed then is queued and sent after it (surface; the owner, 2026-12-10:
  // "next and back buttons on tasks still takes a good 5 seconds") - greyed only for the Assistant's own turn, a chat deferred or swapped
  const moving = (busy && !flight) || deferring || resetting;
  // ...a row's Back draws its row at its press as Next does; it reads nothing and passes nothing, the row it leaves stays exactly as it was
  const goBack = () => {
    if (backNav.disabled || moving || (turnFlight.current && !walkOut.current)) return undefined;
    if (backNav.to === "place") return navBack();
    if (deferredChat.current.size) return undefined;
    setRailOpen(false); browseDown();
    return surface(null, null, null, false, "back");
  };
  const goBackRef = useRef(goBack); goBackRef.current = goBack;
  // ...Alt+Left is the same Back: the window's own history step went to the page he came from on a walk row
  useEffect(() => {
    if (!active) return undefined;
    const k = (e) => { if (e.altKey && e.key === "ArrowLeft" && !e.ctrlKey && !e.metaKey && !e.shiftKey) { e.preventDefault(); goBackRef.current(); } };
    window.addEventListener("keydown", k); return () => window.removeEventListener("keydown", k);
  }, [active]);
  // ...and on a desk Back is ALWAYS on the bar, greyed where there is nowhere to go back to (the owner, 2026-10-29: the bar is Back and Next)
  useVerbs("nav", [{ id: BACK, group: "back", label: btn("back"),      // ...its name never changes: where it goes is its hover (the owner, 2026-12-21: "why does it say back to x")
   
    title: backNav.kind === "row" ? btnHint("back") : backNav.label || backNav.why, disabled: backNav.disabled || moving || (!current && !walk), why: moving ? "" : backNav.why,
    run: goBack }], !browsing);      // ...greyed on the day before a walk, never gone: the bar keeps its two buttons (the owner, 2026-12-18)
  const atEnd = !!current && table.speaks && onWalk && !walkNow.below;
  useEffect(() => { navEnd(atEnd); }, [atEnd]);
  useEffect(() => () => navEnd(false), []);
  const navOn = shown.find((x) => x.id === browsing)?.area || "";
  // ...ONE INPUT ON A SCREEN (the design walk, 2026-11-20): New is a box of its own, and the Assistant's "Ask about this page..." stood under it -
  // two places to type the same ask. While New is the page, its box is the one
  const newOpen = navOn === "new";
  // WHAT THE PAGE ASKS THE CANVAS TO OPEN (TaskHubPage canvasReq): once each, and only once the chat has loaded - the
  // first load replaces the conversation, and a card posted before it would be wiped
  const doneReq = useRef(0);
  useEffect(() => {
    // ...a report's row is looked for on the rail, so that ask waits for the rail: asked first, the demo opened its dashboard's setup page (2026-11-24)
    if (!request?.n || request.n === doneReq.current || !state || (request.kind === "report" && !pile)) return;
    doneReq.current = request.n;
    // ...`at` numbers the ask, so a view already open on the page opens the card a second link names (ConnectorsView, SettingsView)
    if (request.kind === "browse") browseRef.current?.(request.area, { ...(request.state || {}), at: request.n });
    // ...a reload of the address the canvas wrote itself (#task=N, recordPlace) names the task the server already has on the table:
    // opening it again was a pull - a write, and the walk's place taken again (PW-118, 0.3.9.9 CI)
    // ...read off the table NOW, not the boot's answer: a link to the task the page loaded with, pressed in the chat after Next had moved
    // on, was taken for that reload and opened nothing (the dead-end walk's RING, 2026-10-20)
    // ...BUT A PAGE OPEN OVER IT IS PUT DOWN: Back from Reports or Settings opened over the task lands on that task's own address, and this
    // took it for a reload and left the page drawn, the task hidden and no Back left (the 2026-10-25 sweep) - the 'home' road below, here
    // ...and only where that task's card is drawn (tableDrawn): Current with no card of its own in the chat drew nothing over the greeting
    else if (request.kind === "task" && request.fromUrl && !request.start && !request.act && tableDrawn(msgsRef.current, currentRef.current?.key)
      && Number(currentRef.current?.tid ?? /^task:(\d+)$/.exec(currentRef.current?.key || cardRef.current || "")?.[1] ?? 0) === Number(request.tid)) {
      if (browsing) { setRailOpen(false); setFoldedKey(null); browseDownRef.current?.(); putOnTable(null, "view"); }
      navHow.current = "replace";
    }
    else if (request.kind === "task") { if (request.fromUrl) byUrl.current = true; openTaskRef.current?.(request); }
    else if (request.kind === "msg") openMsgRef.current?.(request.mid);   // #msg=N: that message's card (canvasLinks)
    // ...A REPORT'S OWN ROW, drawn as its rail press draws it (the demo opens on its dashboard - the owner, 2026-11-22): the rail row of that
    // report's latest run; none on the rail, its page
    else if (request.kind === "report") {
      const row = (pileRef.current?.items || []).find((i) => Number(i.source_id) === Number(request.sid) && !i.settling);
      if (row) pullRef.current?.(row.key); else browseRef.current?.("reports", { section: "reports", open: Number(request.sid), at: request.n });
    }
    else if (request.kind === "new") browseRef.current?.("new", request.state || {});     // #new-task: the New card in the conversation (addressed: Message them)
    // Back to the address with no place: the walk's own table, the page over it put down (appLinks.onPlace)
    // ...and on a chat that held nothing but pages, the empty chat comes back as it was - its greeting, day card and Walk button: the folded
    // page headers stood in their place over a lone floor Next, one more for every trip (the 2026-10-25 sweep)
    else if (request.kind === "home") { setRailOpen(false); setFoldedKey(null); browseDownRef.current?.(); putOnTable(null, "view");
      setMsgs((m) => (m.length && m.every((x) => x.role === "browse") ? [] : m)); }
    if (request.fromUrl) { navHow.current = "replace"; urlStep.current = true; urlWant.current = request.kind === "task" && request.tid ? `#task=${request.tid}` : ""; }
  }, [request, state, pile]);   // eslint-disable-line react-hooks/exhaustive-deps
  // A COLD LINK TO A TASK (#task=N in a new tab) draws that task first: the conversation came back with the walk's last item on
  // the table, which drew whole - its view and every read behind it - for the 0.6-1 s the link's own pull took, then gave way.
  // The page stays on its loading spinner until the pull has answered (or failed); what it then draws is what it drew before.
  // Before paint (layout effect), so the frame that lands the pull is the first one drawn; every render, as the pull may end in any
  // state (busy, the messages, an error).
  const [linkHold, setLinkHold] = useState(() => (request?.kind === "task" && request.fromUrl ? request.n : 0));
  // ...or until its task stands on the table, drawn from its own read (pull, linkLets): the move goes on behind it and fills it in place
  useLayoutEffect(() => { if (linkLets(linkHold, { answered: doneReq.current === linkHold || request?.n !== linkHold, moving: turnFlight.current, request, onTable: currentItem })) setLinkHold(0); });
  const holding = !!linkHold && !err && !firstRun;
  // THE ROW DRAWS ONCE (actionRow.useRowHold): from the table's change, a press that leaves the item or one that acts on it, the row drawn
  // last stays up until the new one is whole - the item's verbs, the walk move over (and a cold link's pull), the Advisor's read made
  // after it - at most ROW_HOLD_MS; then the new row, in one step
  // ...and a cold link's (#task=N on a reload) until its task is on the table: the boot's lone Next drew a beat before the task's own row
  const [linkRow, setLinkRow] = useState(() => request?.kind === "task" && !!request.fromUrl);
  useEffect(() => { if (linkRow && (table.key || err)) setLinkRow(false); }, [linkRow, table.key, err]);
  const rowAt = { key: table.key, leaving: flight?.from, list: rowVerbs.list,
    keyed: currentItem ? showsTask(currentItem, cardFor(currentItem)) : /^task:/.test(table.key || "") };
  const rowHold = useRowHold(`${table.key || ""}|${flight?.from || ""}|${round}`, rowReady({ ...rowAt, moving: !!flight || holding || linkRow, read: readFor, round }),
    JSON.stringify([stripPick || setupLit, rowVerbs.list.map((v) => [v.id, v.label, v.disabled])]));
  const rowEarly = !linkRow && rowDrawable(rowAt);
  // THE ADDRESS SAYS WHERE THE OWNER IS (the 2026-10-19 UI walk, G2): the page open on the canvas, else the task on the table, else
  // nothing - a reload lands on the server's own table. Never while a turn is landing (the table is about to move) or a link is still
  // on its way (the address is the link's), nor over setup or an old conversation, which are not places
  const liveBrowse = shown.find((x) => x.id === browsing) || null;
  // ...and a task its X folded away is not where the owner is: the address stopped naming it (UX walk, 2026-10-22)
  const placeHash = liveBrowse ? hashFor(liveBrowse.area, liveBrowse.state) : litTable.tid && !table.folded ? `#task=${litTable.tid}` : "";
  // ...and not in the commit that serves one: its page is drawn on the next, and this one still showed the table - written then, the
  // address became the table's before the link's own hashchange was heard, and the link opened the task instead (found by PLACE)
  const reqSeen = useRef(0);
  useEffect(() => {
    if (request?.n && request.n !== reqSeen.current) { if (request.n === doneReq.current) reqSeen.current = request.n; return; }
    if (!active || !state || old || firstRun || busy) return;
    // ...A MOVE FROM ONE TASK TO ANOTHER IS A STEP, whatever road moved the table (walk 2, 2026-11-19: Mark done moved to the next task by a road
    // that never marked its step, the closed task's place was written over, and Back went "home" with the next task drawn and no Back left).
    // Only a place the address itself asked for (Back, Forward, a link) is written in place
    // ...read against the ADDRESS itself, which still names the task the table left (reproduced on a scratch app: the place the effect last
    // wrote is missed whenever a turn or a request held it back, and a link-opened task was never one it wrote)
    const at = window.location.hash || "", task = (h) => /^#task=\d+$/.test(h);
    if (urlWant.current && placeHash !== urlWant.current && at === urlWant.current) return;     // ...the asked-for task is still on its way
    if (popped.current && task(at) && placeHash !== at) return;                                  // ...the task Back went to, still on its way
    popped.current = false; byUrl.current = false;
    urlWant.current = "";
    const moved = (task(placeHash) && task(at) && at !== placeHash) || (!!placeHash && !!lastPlace.current && placeHash !== lastPlace.current && !urlStep.current);
    recordPlace(placeHash, moved ? "push" : navHow.current); navHow.current = "replace"; urlStep.current = false; lastPlace.current = placeHash;
  }, [placeHash, active, state, old, firstRun, busy, request]);   // eslint-disable-line react-hooks/exhaustive-deps
  // BACK IN THE WINDOW ITSELF (TQ-1187): the desktop window has no browser bar, so the step behind a page or task the owner opened is
  // a press away here - the browser's own Back, the road onPlace already takes. Only over a step of ours (appLinks.canGoBack)
  const railPile = useMemo(() => withOpened((leaving.length || continuingTid || readGone) && pile?.items
    ? { ...pile, items: asPressed(pile.items, { leaving: leaving.map((x) => x.tid), continuing: continuingTid, read: readGone?.keys }) } : pile, currentItem,
  leaving.map((x) => x.tid).filter(Boolean)), [pile, leaving, continuingTid, readGone, currentItem]);
  useEffect(() => {                                   // the close has landed: the server's pile no longer has it, or has it For later
    if (leaving.length && pile?.items) setLeaving((l) => { const k = stillLeaving(l, pile, currentItem?.tid ?? null); return k.length === l.length ? l : k; });
  }, [pile, leaving, currentItem]);
  useEffect(() => {                                   // ...and the continue has: the server's pile has it working (or not at all)
    const row = continuingTid && pile?.items ? pile.items.find((i) => i.tid === continuingTid) : undefined;
    if (continuingTid && pile?.items && (!row || row.lane === "working")) setContinuingTid(null);
  }, [pile, continuingTid]);
  // ...and never for long on the page's word alone: a session that ended at once is the server's to say
  useEffect(() => {
    if (!continuingTid) return undefined;
    const t = setTimeout(() => setContinuingTid((x) => (x === continuingTid ? null : x)), 20000);
    return () => clearTimeout(t);
  }, [continuingTid]);
  // ...and the Assistant's lit button with its line, for the phone's row at the view's foot (CanvasItem)
  const canvasState = useMemo(() => ({ height: CANVAS_ITEM_HEIGHT, expanded, folded: foldedKey, browsing, phone, lit: litNow, advice: tableAdvice,
    toggle: () => setExpanded((x) => !x), fold: (key) => { setExpanded(false); setFoldedKey(key); },
    // the task leaves the table the moment it is put down, the "…" under its title line while the close and the walk's answer are out;
    // a close that fails unfolds it and says why
    putDown: (key, tid = null) => { leftKey.current = key; setExpanded(false); setFoldedKey(key); setNextComing(true);
      const was = (pileRef.current?.items || []).find((i) => i.tid === tid) || null;
      if (tid) setLeaving((l) => [...l.filter((x) => x.tid !== tid), { tid, key, was, at: null }]); },
    pickUp: (key, why) => { leftKey.current = null; setFoldedKey((k) => (k === key ? null : k)); setNextComing(false); dropLeaving(key); if (why) setErr(why); } }),
    [bodyH, expanded, foldedKey, browsing, phone, litNow?.verb, litNow?.line, litNow?.hand?.to, litNow?.hand?.note, tableAdvice?.for, tableAdvice?.state, tableAdvice?.line, tableAdvice?.verb, tableAdvice?.none, tableAdvice?.revision]);   // eslint-disable-line react-hooks/exhaustive-deps
  const lastCardIdx = useMemo(() => { const i = tableCardIndex(shown, old ? null : current || cardKey), c = shown[i]?.card;
    // ...the canvas's own fallback (the newest card in the chat) included: a durable line about a closed task landing after Next drew it
    return i; }, [shown, old, current, cardKey]);
  // ...AND A CARD OPENED ONTO THE TABLE FOLLOWS THE RAIL'S ROW OF IT as a walked one follows its item (recorded on the real CLI, 2026-11-15: a
  // task opened by its link - no walk item, no cardKey, the card its line drew - and Taskuary restarted under its agent's turn: the rail's row
  // came back "stopped", the card kept the "working" it was opened with, and the header read "agent working" over "Cut short when Taskuary
  // restarted" for as long as it stayed open)
  const tableItem = useMemo(() => tableItemOf(currentItem, cardKey || shown[lastCardIdx]?.card?.key, pile), [currentItem, cardKey, shown, lastCardIdx, pile]);
  const lastSaidIdx = useMemo(() => lastActIndex(shown), [shown]);
  // ...and the item's own moves are drawn on the item: over the card on the table, else under the line that holds them (ItemMoves)
  const movesIdx = lastCardIdx >= 0 ? lastCardIdx : lastSaidIdx;
  // a reloaded answer is text only: the item still on the table lends it its verbs, so Next is never gone
  // ONE ROW OF WORDS (the owner, 2026-10-05: "why is there buttons both places?"): a task on the table is drawn as its task view,
  // and that view registers its words in the row under the chat (layout B). A bare line under it then borrowed the same item's
  // chips as recorded when it was surfaced - a second row, and a stale one: a note saying the draft was removed and the task
  // closed still offered Close out and Redraft it. While the bar holds the item, a line borrows nothing.
  const barHolds = useMemo(() => {
    const c = shown[lastCardIdx]?.card;
    return !old && !!c && showsTask(c, cardFor(c)) && !foldsAs(canvasState?.folded, c.key) && !canvasState?.browsing;
  }, [shown, lastCardIdx, old, canvasState]);
  const tableChips = useMemo(() => {
    const c = shown[lastCardIdx]?.card;
    return c && current && (c.key === current || (c.aliases || []).includes(current)) ? chipsOf(shown[lastCardIdx]) : [];
  }, [shown, lastCardIdx, current]);
  // ...and UNDER A PAGE the bar is Back and Next, as it is on the task page (the owner, 2026-10-29): a line said after the task - an
  // answer carries the table's own words (concierge.chips_for) - put its Reply, Put it on my list and Not ours on the Reports page's bar,
  // moves on a task nobody could see
  const pageOver = useMemo(() => {
    const c = shown[lastCardIdx]?.card;
    return !old && !!c && showsTask(c, cardFor(c)) && !!canvasState?.browsing;
  }, [shown, lastCardIdx, old, canvasState]);
  // THE ONE-ROW CHAT BAR (the owner, 2026-10-26: "try one row chat bar with ai pop up. let me see what it looks like"): the box is how the
  // owner tells Taskuary what to do with the task ("reply saying Thursday works", "remind me Monday") - a pill at the row's end at rest.
  // `popOn` is only whether a task view holds the table on a desk now - the pill's hint reads it
  const popOn = !phone && !old && !walk && !firstRun && lastCardIdx >= 0 && barHolds;
  // THE CHAT IS A WINDOW OF ITS OWN (the owner, 2026-10-28, 0.3.9.58: "why is it showing up in the actual canvas???? i thought we moved this
  // to the side chat box like in support on most websites"): the pop-up held what was said only while a TASK VIEW held the table (popOn) -
  // a report or an FYI drawn in a task's three sections, a folded view, the day's opener or a phone fell back to drawing the question and its
  // whole answer in the canvas under the card. The conversation - the owner's lines, the answers, the receipts - is now ALWAYS the window's,
  // whatever is on the table and at any width (a bottom sheet on a phone); the canvas keeps the cards. The same Line, mounted while it is
  // shut (a last line's chips stay on the row); only the place changes
  const winOn = !old && !walk && !firstRun;
  // a line keyed by its item (lineKeys): an item opened again keeps the view it has on the table
  const keyOf = useMemo(() => lineKeys(shown), [shown]);
  const winLines = useMemo(() => (winOn ? shown.map((m, i) => [m, i]).filter(([m]) => talkLine(m)).slice(-60) : []), [winOn, shown]);
  const inWin = useMemo(() => new Set(winLines.map(([m]) => m.id)), [winLines]);
  // ...and what the canvas does not draw at all: a page or an item already left (funnelPile.pastView)
  const gone = useMemo(() => new Set(old ? [] : shown.filter((m, i) => pastView(m, i, { browsing, live: lastCardIdx })).map((m) => m.id)), [shown, browsing, lastCardIdx, old]);
  // ...a typed ask's dots, where its answer will land - never a walk move's (Next, a put-down, a row picked: `flight`), whose answer is the next
  // item on the canvas (the owner, 2026-10-30: "it's still a little buggy hitting next and not a task, mark done"): moved into the window, shut or
  // not, they left the canvas blank under the folded item for the length of the move
  const popPending = winOn && (busy || phoneBusy) && !flight;
  const [boxOpen, setBoxOpen] = useState(false);
  const popRef = useRef(null), popBodyRef = useRef(null), boxRef = useRef(null), winOnRef = useRef(false);
  const [popDots, popHost] = useDotsHost(), [tableDots, tableHost] = useDotsHost(true);
  winOnRef.current = winOn;
  // ...MINIMIZED, IT IS PUT AWAY, NOT ENDED (the owner, 2026-10-28: a "collapse" beside the ×, and "getting back is obvious"): the pill
  // says the conversation can be continued and counts the answers that came while it was away; this tab remembers it over a reload
  // (sessionStorage, the conversation's dock task) - a different conversation by then (New chat elsewhere) is not the one put away
  const [mini, setMini] = useState(() => { try { return JSON.parse(sessionStorage.getItem(MINI_KEY) || "null"); } catch { return null; } });
  const keepMini = (v) => { setMini(v); try { if (v) sessionStorage.setItem(MINI_KEY, JSON.stringify(v)); else sessionStorage.removeItem(MINI_KEY); } catch { /* private mode */ } };
  const chatTid = state?.task?.TaskId ?? null;
  const isMini = !!mini && (chatTid == null || mini.tid == null || mini.tid === chatTid);
  useEffect(() => { if (mini && chatTid != null && mini.tid != null && mini.tid !== chatTid) keepMini(null); }, [chatTid]);   // eslint-disable-line react-hooks/exhaustive-deps
  const openBox = () => { setBoxOpen(true); setAway(false); if (mini) keepMini(null); };
  // ...BUT A MOVE TO ANOTHER TASK PUTS IT AWAY (the owner, 2026-11-03): open, it stood over the next task's Close out - Close with a note, Hand it
  // to a person, Share, Draft reply. The owner's own move - Next, Back, another row on the rail - shuts it as its × would, and keeps everything
  // it held: the lines (a question the Assistant asked among them, with its answers on the bar), what is typed, a picture added (`away`
  // holds those shut). An answer that opens a task never shuts it (only its × and Esc, 2026-10-28): it is no press of the owner's
  const [away, setAway] = useState(false);
  const moveRef = useRef(null); moveRef.current = { on: onTable, aliases: currentItem?.aliases || [] };
  useEffect(() => {
    const MOVES = "[data-tq-next], [data-tq-walk-back], [data-tq-rail] .tq-pile-row[data-tq-key]";
    const f = (e) => { const el = e.target?.closest?.(MOVES); if (!el || el.closest(".tq-chat-pop")) return;
      const k = el.getAttribute("data-tq-key"), { on, aliases } = moveRef.current;
      if (k && (k === on || aliases.includes(k))) return;    // the row already on the table: no move
      setBoxOpen(false); setAway(true); setEmojiEl(null); if (document.activeElement === composeRef.current) composeRef.current?.blur(); };
    document.addEventListener("click", f, true);
    return () => document.removeEventListener("click", f, true);
  }, []);
  const picsN = useRef(0);
  useEffect(() => { if (pics.imgs.length > picsN.current) setAway(false); picsN.current = pics.imgs.length; }, [pics.imgs.length]);
  const [dictating, setDictating] = useState(false);   // the box's mic listening or transcribing: the window stays open for it (MicButton)
  // ...and ONCE OPEN IT STAYS OPEN (the owner, 2026-10-27: "it gets smaller and bigger at random times ... when you click in, it stays open
  // until you do X or something"): not shut by a click elsewhere, a look away or an answer coming up - only its ×, Esc or a move (`away`).
  // The box open IS the window open: one panel, the conversation over the box
  const boxWide = boxOpen || dictating || (!away && !!pics.imgs.length) || !!emojiEl, popOpen = winOn && boxWide;
  const setPopOpen = (v) => { if (v) openBox(); else setBoxOpen(false); };
  // ...ONLY ITS × AND ESC SHUT IT (the owner, 2026-10-28: "it randomly closes ... it closed when it responded. Make sure that never happens"):
  // the box's blur and a press on the row used to shut it unless a style read at that instant said the box stood over the canvas - one
  // read away from closing whenever an answer moved the focus (a lit button, a task opened, a page brought up). Nothing reads the focus now
  const shutBox = () => { setBoxOpen(false); if (mini) keepMini(null); composeRef.current?.blur(); };
  // ...MINIMIZE IS NOT × (the owner, 2026-10-28: the two did the same): it folds the window down to its head, a strip standing on the open box -
  // the title, what came since, expand; a press on the strip brings the whole window back. × is the pill again
  // ...HALF ITS HEIGHT, not a strip (the owner, 2026-10-29: "minimize should be half the size not a tiny bit open"): the newest lines
  // stay readable over less of the task; × still folds it all the way down to the bar
  const minimize = () => { keepMini({ tid: chatTid, last: winLines[winLines.length - 1]?.[0]?.id ?? null }); composeRef.current?.blur(); };
  const expand = () => { if (mini) keepMini(null); };
  const winFull = popOpen && !isMini;
  // ...a compose put away by an earlier chat or the setup walk does not come back open with it: only the owner opens it
  useEffect(() => { if (old || walk || firstRun) setBoxOpen(false); }, [old, walk, firstRun]);
  // THE PILL'S HINT FITS THE PILL: with a row beside it and no task on the table the box is the 220px pill, and the long hint ("Ask
  // Taskuary anything — a name or a subject pulls it in…") ran on under its own send button, cut mid-word (the overnight setup walk,
  // 2026-10-26). Measured, because the row beside it is what makes it a pill (the CSS's :has)
  const [boxNarrow, setBoxNarrow] = useState(false);
  const [boxH, setBoxH] = useState(0);
  useEffect(() => {
    const el = boxRef.current;
    if (!el || typeof ResizeObserver === "undefined") return undefined;
    // ...the window's foot is the box (assistantView.css): the conversation stands flush on it (--tq-box-h) - 6px over the dock on a desk,
    // the screen's foot on a phone
    // ...and in the bar it is the FIELD that stands out of the box's slot (assistantView.css): its height is what the window stands on
    const field = el.querySelector(".tq-compose-field");
    const ro = new ResizeObserver(() => {
      const r = el.getBoundingClientRect(), pos = getComputedStyle(el).position, open = el.hasAttribute("data-tq-open"), over = open && (pos === "absolute" || pos === "fixed");
      // ...on a desk the card is the window's floor at rest and open alike, one size: it is measured as that floor always, since opening
      // it changes nothing an observer would see
      const inBar = !!field && ((open && getComputedStyle(field).position === "absolute") || !!el.closest(".tq-chat-unit"));
      setBoxNarrow(r.width < 360); setBoxH(inBar ? Math.round(field.getBoundingClientRect().height) : over ? Math.round(r.height) : 0);
      el.closest(".tq-compose")?.style.setProperty("--tq-box-h", over ? `${Math.round(r.height) + (pos === "fixed" ? 0 : 6)}px` : "-2px");
    });
    ro.observe(el); if (field) ro.observe(field);
    return () => ro.disconnect();
  }, [old, walk, deskChat, firstRun]);                // the box is mounted only while neither is up - and again when it moves (chatApart)
  // ...IT OPENS ONLY BY THE OWNER'S HAND (the owner, 2026-10-28: "when the walk-through ended, the chat reopened by itself"): the pill pressed,
  // a line typed, Continue chat - or an error to be read. A line that lands while it is shut or folded never opens it: the pill (or the strip)
  // counts the answers that came since the owner last had it in view (`seen`; over a reload, the minimize's own mark)
  const popLast = winLines[winLines.length - 1]?.[0];
  const [seen, setSeen] = useState(() => mini?.last ?? null);
  useEffect(() => { if (winFull && popLast) setSeen(popLast.id); }, [winFull, popLast?.id]);   // eslint-disable-line react-hooks/exhaustive-deps
  // ...and only ANSWERS to what he asked count (assistantTurns.unseenAnswers): nothing a task does raises it
  const unseen = useMemo(() => (winFull ? 0 : unseenAnswers(winLines.map(([m]) => m), seen)), [winFull, seen, winLines]);
  // ...and IT NEVER SHUTS BY ITSELF (the owner, 2026-10-27: "it disappeared when done? not sure what happened"): every turn ends on words
  // (actReceipt), and the window stays until its × or Esc
  // ...and A PRESS THAT FAILED SAYS SO WHERE IT CAN BE READ (the 2026-10-28 flow walk): a Next whose request never got an answer wrote its
  // line under the task view, behind the canvas and the dock - the press looked unheard. The failure comes up in the window
  const popErr = winOn && !!err;
  useEffect(() => {
    if (!err) return undefined;
    const id = requestAnimationFrame(() => [...document.querySelectorAll("[data-tq-err-line]")].find((e) => e.getBoundingClientRect().height > 0)?.scrollIntoView?.({ block: "nearest" }));
    return () => cancelAnimationFrame(id);
  }, [err, popOpen]);
  // ...Esc shuts it while the focus is IN it (its box or its conversation) - an Esc on the task view, the rail or a menu is theirs: shutting
  // the window from anywhere was a close the owner never aimed at it. Not the Esc that shuts a menu or a dialog over it either
  // ...AND IT OPENS BY HIS OWN HAND ONLY - a press on it, a key typed in it - never because it was focused (the walk, 2026-11-22: the move-on after
  // Remind me focused the box, and the empty window stood over the next page and every page after)
  const keyIn = (e) => { if (e.key === "Escape") return escShut(e); if (!["Tab", "Shift", "Control", "Alt", "Meta"].includes(e.key)) openBox(); };
  const escShut = (e) => { if (e.key === "Escape" && !e.defaultPrevented && !e.target?.closest?.(".MuiPopover-root, .MuiMenu-root, .MuiDialog-root")) { e.stopPropagation(); shutBox(); } };
  // ...TALL ENOUGH TO TALK IN (the owner, 2026-10-28: "it's too small, it should get a little taller"): a fixed height, the conversation
  // filling it - ~75% of the screen, at least 520px where there is room, never past the canvas's top (its foot stands 6px over the row's
  // line, never over its buttons); a phone's sheet 85% of the screen
  const vh = typeof window === "undefined" ? 800 : window.innerHeight;
  const [room, setRoom] = useState(0);
  useLayoutEffect(() => {
    if (!popOpen || phone) return undefined;
    // ...in the bar the window and its field rise from the box's foot; standing over the dock (no row), from 6px over the line
    const fit = () => { const box = boxRef.current, line = box?.parentElement?.getBoundingClientRect(), body = bodyRef.current?.getBoundingClientRect();
      if (!line || !body) return;
      const foot = getComputedStyle(box).position === "relative" ? box.getBoundingClientRect().bottom : line.top - 6;
      setRoom(Math.round(foot - body.top - 8)); };
    fit(); window.addEventListener("resize", fit);
    return () => window.removeEventListener("resize", fit);
  }, [popOpen, phone, bodyH]);
  // ...at most HALF the screen (the owner, 2026-10-28: "not go all the way up - max 50%"), never past the canvas top
  const winH = phone ? Math.round(vh * 0.85) : Math.min(room || vh, Math.round(vh * 0.5));
  const popH = Math.max(140, winH - boxH);
  // ...opened as every chat (chatStream.openAt: where he left it, else its newest reply), followed only while he stands at its foot
  const popHeld = useRef(true);
  useLayoutEffect(() => {
    const el = popBodyRef.current;
    if (!el || !popOpen) return;
    el.scrollTop = openAt(el, el, "assistant");
    popHeld.current = atChatBottom(el);
    const ro = new ResizeObserver(() => {
      if (popHeld.current && !atChatBottom(el)) el.scrollTop = el.scrollHeight;
    });
    const watch = () => {
      ro.disconnect();
      ro.observe(el);
      for (const child of el.children) ro.observe(child);
    };
    watch();
    const changes = new MutationObserver(watch);
    changes.observe(el, { childList: true });
    return () => { ro.disconnect(); changes.disconnect(); };
  }, [popOpen]);
  useLayoutEffect(() => { const el = popBodyRef.current; if (el && popOpen && popHeld.current) el.scrollTop = el.scrollHeight; }, [isMini, winLines.length, popPending, words, popH]);   // eslint-disable-line react-hooks/exhaustive-deps
  // ...and on a desk the window STANDS ON THE BOX in the bar, edge to edge (the owner, 2026-10-28: "the chat should come out of the bottom
  // bar"): its right edge on the box's, its foot on the box's top - measured, since the two sit in different parents
  useLayoutEffect(() => {
    const pop = popRef.current, box = boxRef.current, field = box?.querySelector(".tq-compose-field");
    if (!pop || !box || !popOpen || phone) { if (pop) { pop.style.right = ""; pop.style.bottom = ""; } return undefined; }
    // ...on the FIELD: in the bar it rises out of the box's slot, as tall as what is typed
    const fit = () => { const par = pop.offsetParent?.getBoundingClientRect(), b = box.getBoundingClientRect(), f = field?.getBoundingClientRect() || b;
      if (!par || getComputedStyle(box).position !== "relative") { pop.style.right = ""; pop.style.bottom = ""; pop.style.width = ""; return; }
      pop.style.right = `${Math.round(par.right - b.right)}px`; pop.style.bottom = `${Math.round(par.bottom - f.top)}px`;
      // ...on a desk the window is the ask bar's own width, whatever room it took (the owner, 2026-10-29: opening never changes its width)
      pop.style.width = box.closest(".tq-chat-unit") ? `${Math.round(b.width)}px` : ""; };
    fit(); window.addEventListener("resize", fit);
    return () => window.removeEventListener("resize", fit);
  }, [popOpen, isMini, phone, popH, boxH]);
  // ...the answer on its way, under the card on the table or in the pop-up over it, where the answer it waits for will be: only what will STAY is
  // in the chat - its words as they stream, its steps, its work (tq-pending, assistantView.css). What comes and goes - the "…", how long it has
  // been at it, its Stop - stands over the chat's foot, taking no room (Transient.jsx; walk 2, 2026-12-07: nothing transient in a chat's flow)
  const pendingLine = <PendingAnswer on={busy || phoneBusy || nextComing || walkDots} busy={busy} words={words} steps={steps} work={work}
    loadingTask={!answering.current && (!!flight || nextComing || walkDots)}
    timed={busy && answering.current && !DEMO} slot={popPending ? popDots : tableDots}
    onStop={() => { api.post("/api/concierge/stop").catch(() => {}); stopRef.current?.abort(); }} />;
  const errLine = err && <Typography component="div" data-tq-err-line="" sx={{ color: "var(--tq-danger, #7a2f3c)", fontSize: 12, mb: 1 }}>{err}<ReportLink text={err} /></Typography>;
  // THE CHAT IS ITS OWN UNIT ON A DESK (the owner, 2026-10-29: "it looks weird coming out of the bottom bar"): from 760px wide the box
  // leaves the bar - the bar ends before it, a gap between them - and stands alone in the corner as a small pill, like any app's chat
  // widget; pressed, it opens up out of its corner into the chat window, and shut it is the small pill again. Under 760px nothing moves
  // ...not during setup, which has no chat: its bar keeps the whole width
  const chatApart = deskChat && !firstRun;
  // ...A TRIAL: THE PILL GROWS UNDER THE MOUSE (the owner, 2026-10-31: "try it"): taller (two lines of words, its tools under them) over
  // its own corner, back to the pill a moment after the mouse leaves - so a pass across it does not flicker. Never wider (the owner,
  // 2026-10-31: "size of the chat should never change"): the open window's width too, so a press on it changes no width. Only the pill:
  // open (focus, dictation, a picture) it is the window and stays until its × or Esc; with words typed it stays grown
  const [hover, setHover] = useState(false), hoverT = useRef(0);
  useEffect(() => () => clearTimeout(hoverT.current), []);
  // ...AND NEVER OVER A TASK'S VIEW (2026-11-09): grown it rises 40px out of its corner, and at 1440x900 that put it across the foot of the
  // task's own composer - its Send under the pill. Over a task the hint is three words and the tools already sit on the pill's row, so
  // growing showed nothing more: there it stays the pill, and a press still opens the window
  const grow = chatApart && !boxWide && !popOn && (hover || !!text.trim());
  const growIn = () => { clearTimeout(hoverT.current); setHover(true); };
  const growOut = () => { clearTimeout(hoverT.current); hoverT.current = setTimeout(() => setHover(false), 350); };
  const iconsInPill = chatApart && overChat(table);
  const newChatIcon = (attr) => <Tooltip title="New chat — archives this one"><IconButton size="small" {...{ [attr]: "" }} onClick={newChat} disabled={busy || resetting}><EditNoteIcon sx={{ fontSize: 19, color: DIM }} /></IconButton></Tooltip>;
  // ...ONE PENCIL ON SCREEN (the owner, 2026-11-09: "drop pencil if it's a duplicate"): while the head's corner holds New chat, the pill's goes
  const headPencil = iconsInPill && !firstRun && !old;
  const ownIcons = <>
    <Tooltip title={speakOnState ? "Reading replies aloud — click to stop" : "Read replies aloud"}><IconButton size="small" className="tq-phone-hide" data-tq-speak="" onClick={toggleSpeak}>{speakOnState ? <VolumeUpIcon sx={{ fontSize: 18, color: "var(--tq-success, #526b53)" }} /> : <VolumeOffIcon sx={{ fontSize: 18, color: DIM }} />}</IconButton></Tooltip>
    <Tooltip title="Past chats"><IconButton size="small" data-tq-past-chats="" onClick={openChats}><HistoryIcon sx={{ fontSize: 18, color: DIM }} /></IconButton></Tooltip>
    {!headPencil && newChatIcon("data-tq-new-chat")}</>;
  const composeBox = (
    <div className="tq-compose-box" style={firstRun || (taskInView && !boxWide) ? { display: "none" } : undefined} ref={boxRef} data-tq-open={boxWide ? "" : undefined}
    data-tq-continue={!boxWide && isMini && winLines.length ? "" : undefined} data-tq-grow={grow ? "" : undefined}
    onMouseEnter={growIn} onMouseLeave={growOut} onPointerDown={openBox} onKeyDown={keyIn}>
    {!boxWide && unseen > 0 && <i className="tq-chat-unseen" data-tq-unseen={unseen} aria-label={`${unseen} new in the chat`}>{unseen}</i>}
    {/* THE FIELD: nothing of its own at rest (display: contents - the pill is the box); in the chat window it is the bordered
        field the words are typed in, tools and send inside it (the owner, 2026-10-28: "it does not look like a prompt input box?") */}
    {/* ...and A PRESS ANYWHERE ON IT OPENS IT: grown under the mouse, the words rise to the top line and where they sat at rest is the field's
        bare middle between the tools and send - a press there, the pill's own middle, opened nothing (chat-window in CI, 2026-11-03) */}
    <div className="tq-compose-field" onMouseDown={(e) => { if (e.target === e.currentTarget) { e.preventDefault(); composeRef.current?.focus(); } }}>
    <div className="tq-compose-tools">
    <AttachImage pics={pics} sx={{ color: DIM }} />
    <ImageTray pics={pics} cannot={dockCannot} sx={DOCK_CHIPS} />
    <MicButton size={18} sx={{ width: 34, height: 34, p: 0, color: DIM }} onActive={setDictating} ctl={micRef} onInterim={setHeard}
      onText={(t) => setText((v) => (v.trim() ? `${v.trimEnd()} ${t}` : t))} />
    <Tooltip title="Send an emoji response">
      <IconButton size="small" className="tq-compose-emoji" aria-label="Choose an emoji response" disabled={busy || resetting}
        onClick={(e) => setEmojiEl(e.currentTarget)} sx={{ width: 34, height: 34, p: 0, color: DIM }}>
        <SentimentSatisfiedAltIcon sx={{ fontSize: 18 }} />
      </IconButton>
    </Tooltip>
    {iconsInPill && <span className="tq-compose-own">{ownIcons}</span>}
    </div>
    {/* a phone's composer is one line tall and the long hint wrapped under its own edge, cut
        mid-word ("name or a subject pulls it in" lost its tail, 2026-09-20): the short hint there - and the pill's at rest, and the open
        box's over the canvas, a column as narrow as a phone's line (2026-10-27) */}
    <GrowBox ref={composeRef} value={heard ? (text.trim() ? `${text.trimEnd()} ${heard}` : heard) : text} disabled={resetting} aria-label={tableSays.name}
      placeholder={!boxWide && isMini && winLines.length ? (phone || deskChat ? "Continue…" : "Continue chat…")
        : boxNarrow && !boxWide ? "Ask…" : tableSays.phone /* the chat window's words: "Talk to Taskuary…" on a task (the owner, 2026-10-28) */}
      onChange={(e) => { const v = e.target.value; setText(heard && v.endsWith(heard) ? v.slice(0, -heard.length).trimEnd() : v); openBox(); }} onKeyDown={(e) => {
        if (e.key === "Enter" && !e.shiftKey) { e.preventDefault(); sendTyped(); }
        // Esc shuts the window, the box back to its pill (escShut, on the box)
      }} />
    <button type="button" className="tq-send" aria-label="Send" disabled={busy || resetting || sendHeld || !(text.trim() || heard || pics.imgs.length || pics.busy)} onClick={sendTyped}>
      {sendHeld ? <CircularProgress size={14} color="inherit" /> : <SendIcon fontSize="small" />}</button>
    {/* THE MODEL PICKER, bottom right (the owner, 2026-10-29: a modern chat composer): the brain this chat speaks on, the Assistant's default
        until another is chosen here - for this chat only, Settings stay as they are. A press opens its list, never the chat window */}
    {chatApart && !!state && <button type="button" className="tq-model-pick" data-tq-model-pick="" aria-haspopup="menu" aria-expanded={!!modelEl}
      title={state?.chatPick ? "This chat's own AI - Settings stay as they are" : `${ASSISTANT_NAME}'s default AI - choose another for this chat`}
      onMouseDown={(e) => e.preventDefault()} onFocus={(e) => e.stopPropagation()} onClick={(e) => { e.stopPropagation(); setModelEl(e.currentTarget); }}>
      <span>{state?.providers?.length ? state?.provider || "AI" : state?.scripted ? "Scripted demo" : "No AI connected"}</span> ▾</button>}
    </div>
    {/* ...its focus kept to itself: a portal's focus bubbles up the React tree, and the box's own onFocus opened the chat window */}
    {chatApart && <Menu open={!!modelEl} anchorEl={modelEl} onClose={() => setModelEl(null)} onFocus={(e) => e.stopPropagation()} anchorOrigin={{ vertical: "top", horizontal: "right" }}
      transformOrigin={{ vertical: "bottom", horizontal: "right" }} slotProps={{ paper: { sx: { minWidth: 220, borderRadius: 2 } } }}>
      {(state?.providers || []).map((p) => {
        const dflt = p.pick === state?.defaultPick;
        return <MenuItem key={p.pick} dense selected={dflt ? !state?.chatPick : !!state?.chatPick && p.pick === state?.pick} data-tq-model-option={p.pick}
          onClick={() => chatAi(dflt ? "" : p.pick)} sx={{ fontSize: 12.5 }}>{p.label}{dflt ? " · default" : ""}</MenuItem>; })}
      {!state?.providers?.length && <MenuItem dense disabled sx={{ fontSize: 12.5 }}>{state?.scripted ? "Scripted demo - no AI is running" : "No AI connected"}</MenuItem>}
    </Menu>}
  </div>
  );
  const [walkHost, setWalkHost] = useState(null);
  const actionRow = <ActionRow walkHost={chatApart ? walkHost : null} advised={stripPick || setupLit} hold={rowHold} early={rowEarly} />;
  const chat = (
    <div className="tq-asst-col" style={{ position: "relative", flex: 1, minHeight: 0 }}>
      <div className="tq-chat-head">
        {/* no mark here: the top bar already carries the logo (the owner, 2026-10-06: "don't need it on top of the assistant") */}
        {/* ONE BACK ON A SCREEN (the design walk, 2026-11-20): the head's arrow and its "Back to TQ-..." chip were two more ways back beside the
            bar's Back, which walks the same list of places (appLinks.navBack) - the bar's is the one */}
        <div className="who" style={{ minWidth: 0 }}><b>{ASSISTANT_NAME}</b>{old && <span>An earlier chat · {fmtDateTime(old.at)}</span>}</div>
        {chatApart && !old && !walk
          ? <div className="tq-head-actions">{actionRow}</div>
          : <div className="grow" />}
        <Tooltip title="Your work"><IconButton size="small" onClick={() => setRailOpen(true)} sx={{ display: { xs: "inline-flex", md: "none" } }}><ViewSidebarIcon sx={{ fontSize: 18, color: DIM }} /></IconButton></Tooltip>
        {/* ONE AI PICKER, THE COMPOSER'S (the owner, 2026-10-29): the header's own AI popover is gone - the model picker at the foot of
            the box chooses this chat's AI, a new chat starts on Settings -> AI defaults, and the default is changed there */}
        {/* ...and THE ASSISTANT'S OWN ICONS ARE IN ITS PILL on a desk while a task or page is open (the owner, 2026-11-06): over the task
            they read as the task's. On the home screen the pane is the Assistant's chat, and they are here, top right (overChat) */}
        {headPencil && newChatIcon("data-tq-new-chat-head")}
        {!iconsInPill && ownIcons}
      </div>
      {remindOn && <RemindPicker task={remindOn.task} path={remindOn.path} anchor={remindOn.anchor || document.body} said={remindOn.said} onClose={() => setRemindOn(null)}
        act={remindOn.key ? async (until) => { const { error, data } = await leave(remindOn.key, "remind", { until }); if (error) throw error; return data?.left || { remindAt: until }; } : null}
        onDone={(out) => remindReceipt(out, remindOn.path ? null : remindOn.task.TaskId, remindOn.ref, remindOn.key)} />}
      {howOn && <Menu open anchorEl={howOn.at} onClose={() => setHowOn(null)} data-tq-how-far=""
        anchorOrigin={{ vertical: "top", horizontal: "left" }} transformOrigin={{ vertical: "bottom", horizontal: "left" }}>
        {howOn.how.map(([verb, words]) => <MenuItem key={verb} dense data-tq-how={verb} sx={{ fontSize: 12.5 }}
          onClick={() => { const h = howOn; setHowOn(null); runChip({ ...h.c, verb, how: true }); }}>{words}</MenuItem>)}
      </Menu>}
      {old && <div className="tq-old-banner"><span>You are reading an earlier chat.</span>
        <button type="button" className="tq-chip" onClick={continueOld} disabled={busy || resetting}>Continue this chat</button>
        <button type="button" className="tq-chip" onClick={() => setOld(null)}>Back to today</button></div>}
      {chatsOpen && (
        <div className="tq-chats">
          <div className="tq-chats-head">Chats<span style={{ flex: 1 }} /><IconButton aria-label="Close past chats" size="small" onClick={() => setChatsOpen(false)}><CloseIcon sx={{ fontSize: 16 }} /></IconButton></div>
          <div className="tq-chats-list">
            {chatsLoading && <Typography sx={{ color: FAINT, fontSize: 12, p: 1.5 }}>Loading past chats…</Typography>}
            {chatsErr && <Typography role="alert" sx={{ color: "var(--tq-danger, #7a2f3c)", fontSize: 12, p: 1.5 }}>{chatsErr}{" "}
              <button type="button" className="tq-chip" onClick={openChats}>{btn("try_again")}</button></Typography>}
            {!chatsLoading && !chatsErr && !chats.length && <Typography sx={{ color: FAINT, fontSize: 12, p: 1.5 }}>No earlier chats yet.</Typography>}
            {chats.map((c) => (
              <div key={c.taskId} className="c" onClick={() => openOld(c)} title={c.started ? `started ${c.started.slice(0, 16)}` : ""}>
                {c.open ? <i /> : <span style={{ width: 7 }} />}<b>{c.title}</b>
                {/* what the walk actually got through, so one transcript can be told from another */}
                <span>{[c.mail ? `${c.mail} mail` : "", c.seen ? `${c.seen} looked at` : "", c.minutes ? `${c.minutes} min` : "", age(c.at)].filter(Boolean).join(" · ")}</span>
              </div>
            ))}
            {chatsNext && !chatsLoading && <button type="button" className="tq-chip" style={{ margin: 8 }} onClick={moreChats}>Earlier chats</button>}
          </div>
        </div>
      )}
      {/* the set-up walk, running in this pane: the task's own conversation, with its browser beside
          it (GeneralWorkspace/SessionPane). The chat underneath is kept, not replaced - Leave puts
          the walk down and the conversation is where it was. */}
      {!old && walk && (
        <>
          <div className="tq-handed" role="status">
            <TaskuaryMark size={17} />
            <div className="txt"><b>Walking you through {walk.ref}</b>
              <span>{walk.title}. Nothing changes until you say so; its browser opens beside this conversation.</span></div>
            <button type="button" className="tq-chip" onClick={leaveWalk}>Leave the walk</button>
          </div>
          <div className="tq-walk"><GeneralWorkspace task={walk.task} compact /></div>
        </>
      )}
      {!walk && (
      <div className={`tq-chat-body${expanded ? " expanded" : ""}`} ref={bodyRef}>
        <div className={`tq-chat-inner${expanded ? " expanded" : ""}`}>
          {/* ...the spinner holds while a cold link's task is on its way (linkHold) */}
          {(!state || holding) && !err && <Box sx={{ display: "grid", placeItems: "center", py: 6 }}><CircularProgress size={22} /></Box>}
          {!holding && <>
          {/* SETUP MODE IS ITS OWN SCREEN (the owner, 2026-10-15: "it should be a distinct setup mode vs regular operations mode"):
              setup alone on the canvas, never under the day's conversation */}
          {/* ...but a place picked from the sidebar during setup opens: it lit up and nothing opened, and nothing said why (re-audit,
              2026-10-18). The place shows alone, with the way back to setup over it */}
          {/* ...and setup stays MOUNTED under it, hidden (W2): the rail's steps, the Setup chip and Chat bring it back as it was left */}
          {firstRun && (browsing || setupCard) && <div data-tq-setup-over="" style={{ display: "contents" }}>
            <div className="tq-next" role="status" data-tq-setup-back=""><div className="tq-next-txt">Setup is waiting where you left it.</div>
              <button type="button" className="tq-chip" onClick={backToSetup}>{`Back to ${place("setup").name}`}</button></div>
            {browsing ? shown.filter((m) => m.id === browsing).map((m) => <Line key={m.id} m={m} live last tableChips={[]} barHolds={false}
                                     actions={actions} fresh={null} canvas={canvasState} />)
              : <Line key={setupCard.id} m={setupCard} live last tableChips={tableChips} barHolds={barHolds}
                  actions={actions} fresh={tableItem} canvas={canvasState} />}
          </div>}
          {firstRun ? state && <div data-tq-setup-under={setupCovered.current ? "hidden" : ""} style={setupCovered.current ? { display: "none" } : undefined}>{welcome()}</div>
            : state && !shown.some((m) => !inWin.has(m.id) && !gone.has(m.id)) && (!busy || popOpen) && !starting && welcome()}
          {!firstRun && shown.map((m, i) => inWin.has(m.id) || gone.has(m.id) ? null : <Line key={keyOf.get(m.id)} m={m} lastBrief={m.id === lastBriefId} live={!old && i === lastCardIdx} last={!old && i === lastSaidIdx} moves={!old && i === movesIdx} tableChips={tableChips} barHolds={barHolds} pageOver={pageOver}
                                     actions={actions} fresh={tableItem} canvas={old ? null : canvasState} />)}
          {/* CONTINUE, IN LINE (the owner, 2026-09-30): a card under the item, like New - the mic and pictures in it */}
          {!old && continueOn && (
            <div className="tq-browse-line" ref={(el) => { if (el && !el.dataset.seen) { el.dataset.seen = "1"; el.scrollIntoView({ block: "nearest", behavior: "smooth" }); } }}>
              <ContinueBox inline task={continueOn.task} taskRef={continueOn.ref} initial={noteFor(continueOn.task.TaskId)}
                onClose={() => { continueNote.current = null; setContinueOn(null); }}
                onPress={() => setContinuingTid(continueOn.task.TaskId)} onFail={() => setContinuingTid(null)}
                onDone={() => {
                  // ...the task view reads its conversation again at once: the note is on it by now (TaskPage hears tq-continued)
                  window.dispatchEvent(new CustomEvent("tq-continued", { detail: { tid: continueOn.task.TaskId } }));
                  // NO RECEIPT: the session on the table shows it working - "Continuing with your note..." under it was clutter
                  // (the owner, 2026-10-13). ...and the table STAYS on it: you continued it to watch it work, not to be walked past it (the owner,
                  // 2026-09-30: "the session started but then closed and moved on without hitting next"); the view shows the
                  // session when it opens (TaskPage hears task-changed)
                }} />
            </div>
          )}
          {/* THE AGENT BOX, under the item it is about - what to do, the mic and pictures, which agent - and its Start is the start */}
          {!old && agentOn && (
            <div className="tq-browse-line">
              <AgentAsk inline coding={agentOn.coding} title={`${btn(agentOn.coding ? "coding_agent" : "regular_agent")}${agentOn.item.ref ? ` · ${agentOn.item.ref}` : ""}`}
                what={agentOn.item.kind === "report" ? "It gets this report and its rows." : agentOn.item.kind === "meeting" ? "It gets the meeting: when, who, where and what the invite says."
                  : agentOn.item.mid ? "It gets the message and its attachments." : "It gets this item."}
                view={{ item: { kind: agentOn.item.kind || "item", id: agentOn.item.key, ...(agentOn.item.ref ? { ref: agentOn.item.ref } : {}), title: agentOn.item.title || "" },
                  title: `${btn(agentOn.coding ? "coding_agent" : "regular_agent")} - ${agentOn.item.kind === "meeting" ? "the meeting " : ""}${agentOn.item.title || agentOn.item.ref || "this item"}` }}
                onClose={() => setAgentOn(null)} onStart={(o) => startOnItem(agentOn.item, o)} />
            </div>
          )}
          {!old && noteOn && (
            <div className="tq-browse-line" ref={(el) => { if (el && !el.dataset.seen) { el.dataset.seen = "1"; el.scrollIntoView({ block: "nearest", behavior: "smooth" }); } }}>
              <CloseNote inline taskRef={noteOn.ref} initial={noteOn.note} onClose={() => setNoteOn(null)}
                onSubmit={async (note) => {
                  // put down at the press with the task it closes; a close that fails brings the card back with its words
                  const on = noteOn;
                  setNoteOn(null);
                  try { await on.close(note); } catch (e) { setNoteOn({ ...on, note }); throw e; }
                  // ...its badge on the item's card, not a sentence repeating the note - the note is on the task (the owner, 2026-10-22)
                  // ...ITS OWN badge, and the note under it (typed-put-down-acts, 2026-10-23): it wore "Mark done" with no note until a reload
                  // drew the server's stamp (the 2026-10-25 sweep)
                  setMsgs((m) => pressLine(m, { tid: on.task.TaskId }, btn("close_note"), String(note || "").trim()));
                }} />
            </div>
          )}
          {!popPending && pendingLine}
          {tableHost}
          {!popOpen && errLine}
          {/* the floor's Next is the filled button under the chat - no line telling the owner to press it (the owner, 2026-10-15: "Don't be
              dumb like saying click next to move on if it's obvious") */}
          </>}
        </div>
      </div>
      )}
      {/* NO "Continue previous work" bar either: a second label along the bottom, for work the rail already
          lists (the owner, 2026-09-23: "still see bottom label"). */}
      {/* NO BOTTOM STRIP. The pinned reminder line restated what the rail and the card already show (the owner,
          2026-09-23: "remove the label that is constantly reminding you of tasks ... it's now in the
          screen"). A new message on the card you are reading refreshes that card; its draft says it is stale. */}
      {/* NO LOCK WHILE THE WALK IS ON THE PHONE (the owner, 2026-10-23: "we used to have that if we were talking on the phone it would
          lock the screen on desktop but we should probably get rid of that"): the box stays, and the table follows the phone's walk */}
      {!old && !walk && (
        <div className="tq-compose" data-tq-empty-foot={chatApart && (newOpen || (taskInView && !boxWide && !popOpen)) ? "" : undefined} data-tq-desk-chat={chatApart ? "" : undefined} {...pics.drop}>
          {/* THE CHAT WINDOW (the owner, 2026-10-28: "let's make that a chat box when you click on the chat box ui to pop up"): a support-style
              panel at the canvas's bottom right, over the dock - its head, the conversation scrolling inside, newest at the foot, and the box
              under it as its floor (the box is the panel's last band, assistantView.css). Shut, it stays mounted: the last line's chips are
              on the row either way, and opened again it is the same conversation */}
          {winOn && (
            <div className="tq-chat-pop" data-tq-chat-pop="" data-tq-chat-win="" data-tq-mini={popOpen && isMini ? "" : undefined} role={popOpen ? "dialog" : undefined} aria-label={`Chat with ${ASSISTANT_NAME}`}
              ref={popRef} hidden={!popOpen} style={{ height: isMini ? Math.round(popH / 2) : popH }} onKeyDown={escShut}>
              {/* ...folded, the head is all there is - and a press anywhere on it brings the window back */}
              <div className="tq-chat-pop-head" onClick={isMini ? expand : undefined} title={isMini ? "Open the chat" : undefined}>
                {/* ...a page over the task is what the chat is about, and the task under it is not named (the owner, 2026-11-05) */}
                <TaskuaryMark size={16} /><b>{ASSISTANT_NAME}</b>{currentItem?.ref && !browsing && <span>{`· ${currentItem.ref}`}</span>}
                {isMini && unseen > 0 && <i className="tq-chat-unseen in-head" data-tq-unseen={unseen} aria-label={`${unseen} new in the chat`}>{unseen}</i>}<span style={{ flex: 1 }} />
                {!isMini && <Tooltip title="Past chats"><IconButton size="small" aria-label="Past chats" onClick={openChats}><HistoryIcon sx={{ fontSize: 16, color: DIM }} /></IconButton></Tooltip>}
                {isMini
                  ? <Tooltip title="Expand the chat"><IconButton size="small" aria-label="Expand the chat" data-tq-box-expand="" onClick={(e) => { e.stopPropagation(); expand(); }}><OpenInFullIcon sx={{ fontSize: 15, color: DIM }} /></IconButton></Tooltip>
                  : <Tooltip title="Minimize - keeps this conversation"><IconButton size="small" aria-label="Minimize the chat" data-tq-box-mini="" onClick={minimize}><CloseFullscreenIcon sx={{ fontSize: 15, color: DIM }} /></IconButton></Tooltip>}
                {/* ...its ×: the one way, with Esc, the window shuts to the pill - what is typed stays for the next time it opens */}
                <Tooltip title="Close (Esc)"><IconButton size="small" aria-label="Close the chat" data-tq-box-close="" onClick={(e) => { e.stopPropagation(); shutBox(); }}><CloseIcon sx={{ fontSize: 16, color: DIM }} /></IconButton></Tooltip></div>
              <div className="tq-chat-pop-body" ref={popBodyRef} onScroll={(e) => { const el = e.currentTarget; popHeld.current = atChatBottom(el); leaveAt("assistant", el.scrollTop); }}>
                {!winLines.length && !popPending && !popErr && <p className="tq-chat-pop-empty">{browsing ? "Ask about this page, or anything on your list." : currentItem?.ref ? `Ask about ${currentItem.ref}, or anything on your list.` : "Ask about anything on your list."}</p>}
                {winLines.map(([m, i]) => <Line key={m.id} m={m} lastBrief={m.id === lastBriefId} live={false} last={!old && i === lastSaidIdx} moves={!old && i === movesIdx} tableChips={tableChips} barHolds={barHolds} pageOver={pageOver}
                  actions={actions} fresh={tableItem} canvas={canvasState} />)}
                {popPending && pendingLine}
                {popOpen && errLine}
              </div>
              {popHost}
            </div>
          )}
          <RetryVerbs item={currentItem} failed={(pile?.items || []).filter((i) => i.lane === "unjudged").length}
            onSaid={(text, status) => setMsgs((m) => [...m, { id: lineId("r"), role: "receipt", status: status || "done", text }])}
            onDone={() => loadPile(true)} />
          {/* ONE PANEL, THREE LAYERS (the owner, 2026-10-13: "i thought there will be one border around all 3"): the Advisor's
              suggestion, the row whose filled button it picked, and the box - one border, the box its floor */}
          <div className={firstRun && !setupCard ? "tq-dock tq-setup-dock" : "tq-dock"}>
          {/* ...setup says its own on the page, never in a bar over the row (the owner, 2026-11-20: "the advisor ideas on the top of the chat in
              the setup is useless. remove it") */}
          {/* NO STRIP OVER THE ROW (the owner, 2026-10-26: "maybe keep the box but remove the advisor? not sure the advisor is really
              useful"): the pick is the row's one dark button and says nothing. IT IS THE TASK'S OWN (the owner, 2026-11-09: "assistant/advisor
              should only be on rail"), and an Advisor idea's row fills none (2026-11-15: "remove the entire advisor from buttons thing") -
              only a mark of what is filled, so the walks can tell a decided item from one still being read */}
          {!firstRun && table.speaks && !holding && !hostedRow && readFor?.key === table.key
            && <div hidden data-tq-recommended={shownAdvice?.verb || ""} />}
          {/* ONE ROW: the row's groups and the box share a line (the one-row chat bar, 2026-10-26) - the box a pill at its end while at rest,
              widened while it is used, the groups folding into their ▾ for the room (ActionRow measures what is left; Next and the lit
              move never fold). With no row - the day's opener, a phone, whose row rides with its task view - the box is the whole line */}
          {/* ...A PRESS ON THE ROW LANDS WHERE IT WAS AIMED (the overnight walk, 2026-10-26): a press that shut the wide box slid the lit button
              away under the pointer. The open box stands over the canvas now and nothing on the row shuts it, so the row never moves */}
          <div className="tq-dock-line">
          {/* ...and during setup the move setup fills (FirstRun's tone) is the one lit - nothing was, so the page said "pick it" over a
              plain Back and a greyed Next (2026-10-19) */}
          {!chatApart && actionRow}
          {!chatApart && !newOpen && composeBox}
          </div>
          </div>
          {chatApart && !newOpen && <div className="tq-chat-unit" data-tq-chat-unit="">{composeBox}</div>}
          <Popover open={!!emojiEl} anchorEl={emojiEl} onClose={() => setEmojiEl(null)}
            anchorOrigin={{ vertical: "top", horizontal: "left" }} transformOrigin={{ vertical: "bottom", horizontal: "left" }}
            slotProps={{ paper: { sx: { p: 1.1, borderRadius: 2.5 } } }}>
            <Typography sx={{ fontSize: 11.5, fontWeight: 600, color: INK, px: 0.4, pb: 0.75 }}>Send a quick response</Typography>
            <Box sx={{ display: "grid", gridTemplateColumns: "repeat(6, 36px)", gap: 0.4 }}>
              {EMOJI_REPLIES.map(([emoji, label]) => (
                <Box key={emoji} component="button" type="button" aria-label={`Send ${label}`} title={label}
                  onClick={() => sendEmoji(emoji)} sx={{ appearance: "none", border: "1px solid transparent", borderRadius: 1.5,
                    bgcolor: "transparent", cursor: "pointer", width: 36, height: 36, p: 0, fontSize: 20, lineHeight: 1,
                    "&:hover": { bgcolor: "var(--tq-panel, #f4f1ec)", borderColor: "var(--tq-border, #e1dcd5)", transform: "scale(1.08)" } }}>
                  {emoji}
                </Box>
              ))}
            </Box>
            {!!text.trim() && <Typography sx={{ fontSize: 10.5, color: FAINT, px: 0.4, pt: 0.75 }}>Added to your draft; press send when ready.</Typography>}
          </Popover>
        </div>
      )}
    </div>
  );


  // A TASK FOLDED BY ITS X IS PUT AWAY (UX walk, 2026-10-22): its rail row lost the "on the table" mark and the address its #task, which
  // said it was still in view - so its row is an ordinary row now, and a click on it opens it again in place, as its folded line does
  const unfoldTable = () => { setRailOpen(false); setFoldedKey(null); browseDown(); putOnTable(null, "view"); };
  // ...AND A ROW ALREADY ON THE TABLE BRINGS ITS CARD BACK: the chat under it (the morning greeting, a digest, an answer) had scrolled
  // the card out of view, and a click on its row did nothing at all - "I should be able to click on the task itself" (TQ-1251)
  // ...or, its card gone from the chat, opens it again
  const backToTable = (key = currentItem?.key) => {
    setRailOpen(false);
    if (table.folded || table.place) unfoldTable();
    else { pin.current = true; if (!keepTable() && key) pull(key, null); }
  };
  // A PRESS OF A RAIL ROW, by key: the rail's own click and a task named in the chat (actions.openRef, a link or the Assistant's open) take
  // the one road - the canvas shows it, the rail rings it, the walk stands on it. The row already on the table is brought back into view
  const railPress = (key, back = false) => {
    const isCur = !!currentItem && !old && !table.folded && currentItem.key === key;
    if (!back && (isCur || (table.folded && key === table.key))) { backToTable(key); return; }
    pull(key, null, null, back);
  };
  // ...a task by number: its row when the rail holds it, else the same pull with its row made at the press from the hit (madeRow, as New's) - by
  // its link it went a hash round trip, the task left standing lit until the read came (a closed one searched while on another, 2026-11-19)
  // ...and a Search hit on a task too (FeedView onPress): it pulled `task:N`, which no rail row is keyed by
  const pressRow = (n, hit = null, o = null) => {
    const row = rowOfTask(pile?.items, n);
    if (!(o?.back && (["done", "dropped"].includes(hit?.status) || row?.kind === "agentdone"))) prefetchTask(api, n);
    if (row) railPress(row.key, !!o?.back); else openTaskCard({ tid: n, row: hit ? madeRow(n, hit.title, ["done", "dropped"].includes(hit.status), hit.arrived_at) : null, back: !!o?.back });
    return !!row;
  };
  pressRowRef.current = pressRow;
  return (
    <>
    {DEMO && <DemoJourney onChanged={() => loadPile(true)} />}
    <FeedView walkHost={setWalkHost} onOpenTask={onOpenTask} active={active} onGo={(tab, key) => browse(key)} onReturn={returnFromPages} navOn={navOn}
      onInventoryFilter={inventoryFilterChanged} unreadInventory={pile}
      // a task Removed as not a task leaves the rail with "Removed <title> - Undo" over it (Removed.jsx); Undo puts it back on the rail
      top={<><UndoLine kinds={["task"]} onRestored={() => loadPile(true)} sx={{ mx: 1, mt: 1, mb: 1 }} /><Pile pile={railPile} settingUp={firstRun ? setupTodo || "finish setting up" : ""} noAi={!!state && !(state.providers || []).length}
        // ...folded by a walk press, its rows keep their place on the rail until the answer lands (rule 7): a batch folded by "All read, next"
        // lost the cap's hold on its rows, and the band counted them as "10 more fyi" between the batch and the next
        // ...unless the press read them: then they are off the pile already (readGone), the ring would only put them back (onTable), and
        // the fyi batch below them takes the bracket at the press - the answer puts the same one on the table
        current={old ? null : readGone?.keys.includes(currentItem?.key) ? (readGone.coming ? { key: readGone.coming, kind: "fyis", members: readGone.coming.slice(5).split(",") } : null)
          : (table.folded && !flight?.from) || (currentItem?.tid && leaving.some((x) => x.tid === currentItem.tid)) || table.place || (opening && opening !== currentItem?.key) ? null : currentItem} coming={nextComing || busy}
        error={pile ? "" : err} onRetry={() => { setErr(""); loadPile(true); }}
        onPull={(key, asUser) => { if (asUser) pull(key, asUser); else railPress(key); }}
        onSection={walkSection} onMoreFyi={moreFyi} onCurrent={() => backToTable()} moved={movedTo} presses={presses} /></>}
      stage={chat}
      onPull={(r, o) => pull(keyForRow(r), o?.quiet ? null : `Tell me about “${r.Subject || r.Title || "this"}”`, null, !!o?.back)} onPress={pressRow}
      railOnNarrow={railOpen} setupMode={firstRun} setupOver={setupOver} setupRail={firstRun ? <SetupSteps /> : null} />
    </>
  );
}
