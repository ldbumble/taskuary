// METACHAT: ONE CONVERSATION OVER ALL HIS WORK (docs/design/r1-home.md). What waits on him is Taskuary's own records (GET /api/metachat), so an approval
// stands here with every AI switched off. It reads from the top down, each thing he is brought a card in it with its own buttons; beside it his agents are drawn at work, to look at. Show brings the task's own card - the component and the routes its task draws (chatCard.jsx), on the one copy
// of that task's chat (chatStore) - so a press here is the press there, once. Nothing is on the table until he asks for it. His box speaks to MetaChat,
// which passes his words on.
import React, { useCallback, useEffect, useLayoutEffect, useMemo, useRef, useState } from "react";
import { Box, CircularProgress, IconButton, Tooltip, Typography } from "@mui/material";
import api from "./api";
import EditNoteIcon from "@mui/icons-material/EditNote";
import ExpandMoreIcon from "@mui/icons-material/ExpandMore";
import { lineName } from "./answerAgent.js";
import { openAppLink } from "./appLinks.js";
import { AssistantThread, Conversation, useConversation } from "./GeneralWorkspace.jsx";
import { cardFor } from "./funnelPile.js";
import { FullText, FyiMessage, IdeaCard, MadeRun, MeetingCard, MessageCard } from "./assistantCards.jsx";
import { whenSeen } from "./AgentStepRows.jsx";
import HeldStart from "./HeldStart.jsx";
import LandingCard from "./LandingCard.jsx";
import { AskedCard } from "./ReviewDecision.jsx";
import { hint, label } from "./buttons.js";
import { chatCard } from "./chatCard.jsx";
import { closeoutOf } from "./reviewProposal.js";
import { VIEW_PLACED } from "./chatStream.js";
import { onLive } from "./live.js";
import { began, adviceOf, agentsOf, askIn, cameOf, chose, choicesSaid, cardIn, firstOf, headline, heard, isDown, isOver, keepChose, laid, landedOver, newsBy, receiptOf, retryIn, saidOf, settledIn, slotsOf, taskOf, titleOf, wants, wordStands } from "./metachat.js";
import { Md } from "./md.jsx";
import { looksMd } from "./mdText.js";
import { useNewest } from "./newest.js";
import { latest } from "./singleFlight.js";
import { TalkButton, TalkLine, useTalk } from "./LiveVoice.jsx";
import { AssistantAi } from "./SwitchAi.jsx";
import { usePromptImages } from "./promptImages.jsx";
import PickList from "./PickList.jsx";
import { MovedPast } from "./PassedCard.jsx";
import { ALERT_INK, DIM, FAINT, INK } from "./theme.jsx";
import { Agents } from "./MetaAgents.jsx";
import "./metaThreads.css";

const link = { border: 0, p: 0, bgcolor: "transparent", font: "inherit", color: "var(--tq-link, #41525f)", cursor: "pointer", fontWeight: 500, whiteSpace: "nowrap", textUnderlineOffset: "3px", "&:hover": { textDecoration: "underline" } };
const clip = { overflow: "hidden", textOverflow: "ellipsis", whiteSpace: "nowrap" };

// a read asked again after it failed, until it lands (metachat.retryIn): `ask` answers false for one that could not be read
function useAsked(ask, on) {
  const [fails, setFails] = useState(0);
  const go = useCallback(() => ask().then((r) => setFails((n) => (r === false ? n + 1 : 0))), [ask]);
  useEffect(() => { if (!fails || !on) return undefined; const t = setTimeout(go, retryIn(fails)); return () => clearTimeout(t); }, [fails, on, go]);
  return go;
}
const NotRead = ({ what, onRetry }) => <Typography role="alert" data-tq-meta-unread="" sx={{ fontSize: 12.5, color: ALERT_INK }}>{what} could not be read. Trying again.{" "}
  <Box component="button" type="button" onClick={onRetry} sx={{ ...link, fontSize: 12.5 }}>{label("try_again")}</Box></Typography>;

// the one read, and read again as anything is written (live.js) - one at a time; unchanged, the server answers with its name alone
// ...`late`: what it says may be behind - it could not be read, part of it could not, or an older inbox is all there is
const READS = new Map();
function useSnapshot(active) {
  const [data, setData] = useState(null), [down, setDown] = useState(false), held = useRef(null), from = useRef(0);          // ...`from`: where his conversation begins here, so nothing this page drew goes
  const read = useCallback(() => latest(READS, "metachat", () => api.get("/api/metachat", { params: { rev: held.current?.rev || "", since: from.current } }))
    .then(({ data: d }) => { if (d?.rev && !d.same) { held.current = d; from.current ||= d.since || 0; setData(d); } setDown(false); return !held.current?.unread && !held.current?.old; }, () => { setDown(true); return false; }), []);
  const go = useAsked(read, active);
  useEffect(() => { if (!active) return undefined; go();
    return onLive(["feed-changed", "task-changed"], go, { wait: 300, max: 1200 }); }, [active, go]);
  // ...and while an agent works, as its steps come (run-tail): what each is on stands beside his conversation
  const works = active && !!data?.working?.length; useEffect(() => (works ? onLive("run-tail", go, { wait: 800, max: 3000 }) : undefined), [works, go]);
  const missed = down || !!data?.unread;
  const earlier = useCallback(() => { from.current = held.current?.earlier || from.current; return go(); }, [go]);
  return { data, down, missed, late: missed || !!data?.old, go, held, earlier };
}
// UNDER A LINE OF HIS: what came of it, and - while it is his to move - whom it goes to, once more, or let go
function Under({ r, busy, onPress }) {
  const [at, setAt] = useState(false), [err, setErr] = useState(""), does = (f) => async () => { setAt(true); setErr(""); setErr(await f() || ""); setAt(false); }, off = busy || at, his = ["pick", "failed", "unfinished"].includes(r.state);
  return <Box data-tq-meta-under={r.state} sx={{ mb: 2.5, mt: -1, textAlign: "right", fontSize: 12.5, color: his && r.state !== "pick" || r.state === "unsure" ? ALERT_INK : DIM }}>
    <span role="status">{receiptOf(r)}</span>{" "}
    {his && <Box sx={{ display: "flex", gap: 1, flexWrap: "wrap", justifyContent: "flex-end", mt: 0.75 }}>
      {r.among?.map((a) => <Press key={a.tid} disabled={off} data-tq-meta-pick={a.tid} onClick={does(() => onPress(r, { tid: a.tid }))}>{r.state === "pick" ? `Send to ${taskOf(a)}` : `Send again to ${taskOf(a)}`}</Press>)}
      {!r.among && <Press word="try_again" disabled={off} data-tq-meta-again="" onClick={does(() => onPress(r, { again: true }))} />}
      <Press word="let_go" disabled={off} data-tq-meta-letgo="" onClick={does(() => onPress(r, {}))} /></Box>}
    {err && <div role="alert" data-tq-meta-press-err="" style={{ color: ALERT_INK, marginTop: 4 }}>{err}</div>}
  </Box>;
}

// WHAT IS BROUGHT UP is a row of the one chat, which brings what is new into view as it does everywhere (AssistantThread). Here: the keyboard goes with it where his own press brought it
// (`at.press`) - and it comes into view then even where he had scrolled away. `near`: it is read only once it is on his screen
const roomOf = (e) => e?.closest(".tq-aui-viewport");
function useBrought(focus, at) {
  const box = useRef(null), head = useRef(null), [near, setNear] = useState(false);
  useEffect(() => whenSeen(box.current, () => setNear(true)), []);
  // ...as it is drawn, before a press can land on what is drawn with it: a card that came by itself took the keyboard of the one he pressed for
  useLayoutEffect(() => { if (!focus || !at.press.current) return undefined; at.press.current = false; setNear(true); head.current?.focus({ preventScroll: true });
    const f = requestAnimationFrame(() => { const v = roomOf(box.current); if (!v) return; const b = box.current.getBoundingClientRect(), r = v.getBoundingClientRect();
      if (b.top < r.top || b.top > r.bottom - 80) { v.scrollTop += b.top - r.top - 8; v.dispatchEvent(new Event(VIEW_PLACED)); } }); return () => cancelAnimationFrame(f); }, [focus, at]);
  return { box, head, near };
}
// WHAT IT SAYS AS IT BRINGS ONE: whose it is, then what it is, why now and what he decides - its words in the chat, over the thing itself
const Words = ({ at, title, why, whose }) => <div ref={at} tabIndex={-1} className="tq-mt-words" data-tq-meta-why="">{(whose || !why) && <b>{title}</b>}{whose && why && <br />}{looksMd(why) ? <Md text={why} /> : why}</div>;          // ...`whose`: of one thing its name is always said - he comes to it from other work
// A BUTTON HERE IS THE REGULAR ROW'S OWN (ActionRow): its classes, its word and its hint, so a press looks and reads the same on both pages (the owner, 2026-12-30)
const Press = ({ tone = "s", way, word, state, children, ...on }) => <button type="button" className={`tq-ab ${tone}${way ? " next" : ""}`} title={word ? hint(word, state) || undefined : undefined} {...on}>{children || label(word, state)}</button>;
const Group = ({ nav, children }) => <div className={nav ? "tq-cl tq-cl-next" : "tq-cl"} role="group"><div className="tq-cl-b">{children}</div></div>;
// WHAT HE CAN DO WITH IT, under it: nothing about a task, and no read mark, changes but by his press here or on the card
const Moves = ({ r, move, next, done }) => move && !move.below && !r.came && <div className="tq-mt-moves" data-tq-meta-moves="">
  <Group nav><Press way word="next" state={next} disabled={move.busy} aria-busy={move.busy} data-tq-meta-move="" onClick={() => move.go(false, label("next", next))} /></Group>
  {done && <Group><Press word="close" disabled={move.busy} data-tq-meta-done="" onClick={() => move.go(true, label("close"))} /></Group>}</div>;

// WHAT AN AGENT CAME BACK WITH: the turn it was then (`turn`), as its task's chat has it, never a later one - its words, its files, its views
function LastTurn({ c, turn, active }) {
  const { list, load, failed } = useConversation(c.tid, active), changed = useNewest(() => { load(); }), last = list?.items?.find((x) => x.id === turn);
  useEffect(() => { if (active) load(); }, [active, load]);
  return failed ? <NotRead what="What it did" onRetry={load} /> : !list ? <CircularProgress size={18} sx={{ my: 2 }} />
    : last ? <Conversation items={[last]} drawCard={(x) => chatCard(x, { tid: c.tid, onChanged: changed })} name="Agent" tid={c.tid} onChanged={changed} />
    : <Typography sx={{ fontSize: 14, color: INK }}>{c.summary || c.why}</Typography>;
}
const madeBy = (c) => ["report", "dashboard"].includes(cardFor(c)) && !!c.mid;
// ONE THING OF HIS INBOX AS ITS OWN PAGE HAS IT: a report's run, an FYI's mails, an agent's work, else its own card
function Whole({ c, turn, active, onDone, onOpenTask }) {
  const kind = cardFor(c), props = { card: c, onDone, onOpenTask, onTimeline: (mid) => openAppLink(`#msg=${mid}`), onNavigate: () => {}, onSurface: () => c.tid && onOpenTask(c.tid) };
  return ["agentdone", "agent"].includes(c.kind) && c.tid ? <LastTurn c={c} turn={turn} active={active} />
    : madeBy(c) ? <MadeRun run={{ kind: c.dashboard ? "dashboard" : "report", mid: c.mid, source_id: c.source_id, name: c.who }} />
    : kind === "idea" ? <IdeaCard {...props} /> : kind === "meeting" ? <MeetingCard {...props} />
    : c.kind === "fyi" ? <div className="tq-item-msgs">{[...(c.thread_items || []), c].map((m) => <FyiMessage key={m.key || m.mid} item={m}>{m.mid && <FullText fyi mid={m.mid} />}</FyiMessage>)}</div>
    : <MessageCard {...props} />;
}
// ...and what became of it, with the way back
function Came({ r, onReopen, beside }) {
  const came = cameOf(r);
  return came && <Typography role="status" data-tq-meta-came={r.came.did} sx={{ fontSize: 12.5, color: DIM, mt: beside ? 0 : 0.75 }}>{came}{" "}
    {["closed", "read"].includes(r.came.did) && !r.came.undone && <Box component="button" type="button" data-tq-meta-reopen="" onClick={() => onReopen(r)} sx={{ ...link, fontSize: 12.5 }}>Reopen</Box>}</Typography>;
}
// WHAT ONLY INFORMS HIM, brought up as one card (metawalk._put): the short account of it, and under that a line each by what it is, each opening where it stands. It is
// read by his press on it, and by nothing else. More than his screen holds comes folded under its headings, the longest first
// HIS WEEK, where it was brought up: its numbers, and the tokens by day
const Week = ({ w }) => { const top = Math.max(1, ...w.days.map((d) => d.tokens)), n = (x) => Number(x || 0).toLocaleString("en-US");
  return <figure className="tq-mt-week" data-tq-meta-week="">
    <dl>{[["Messages in", w.messages_in], ["Tasks closed", w.tasks_closed], ["Reports run", w.reports_run], ["AI tokens", w.ai_tokens]].map(([k, v]) => <div key={k}><dt>{k}</dt><dd>{n(v)}</dd></div>)}</dl>
    <div className="tq-mt-weekdays" role="img" aria-label={`AI tokens by day: ${w.days.map((d) => `${d.day} ${n(d.tokens)}`).join(", ")}`}>{w.days.map((d) => <span key={d.day} title={`${n(d.tokens)} tokens`}><i style={{ height: `${Math.max(3, 100 * d.tokens / top)}%` }} /><small>{new Date(`${d.day}T12:00:00`).toLocaleDateString("en-US", { weekday: "short" })}</small></span>)}</div>
  </figure>; };
// WHAT IT SAYS WITH NOTHING OF HIS INBOX UNDER IT: its words, and his week where it speaks of that
// ...or what is old, counted: one press clears the very rows counted (metawalk.clear_old)
const clears = (r) => (r.old.named ? `${label(r.old.verb === "remove" ? "remove" : "close")} (${r.old.n})` : `Clear ${r.old.n}`);
function Says({ r, focus, at, move, onClear }) { const { box, head } = useBrought(focus, at);
  return <Box ref={box} component="section" data-tq-meta-says="" aria-label="From your assistant" sx={{ minWidth: 0 }}><Words at={head} why={r.why} />{r.week && <Week w={r.week} />}
    {/* ...tasks he named: which ones, by name, over the one press that closes them */}
    {r.old?.named && <ul className="tq-mt-words" data-tq-meta-named="" style={{ margin: "4px 0 8px", paddingLeft: 20 }}>{r.old.named.map((t, i) => <li key={i}>{t}</li>)}</ul>}
    {r.old && <button type="button" className="tq-chip primary" data-tq-meta-clear="" disabled={!move || move.busy || !!r.came} onClick={() => onClear(r)}>{clears(r)}</button>}
    <Moves r={r} move={move} />{r.came?.did === "cleared" && <Came r={r} />}</Box>; }
function News({ r, active, focus, at, move, onReopen, onOpenTask }) {
  const flip = (set) => (k) => set((o) => { const n = new Set(o); if (!n.delete(k)) n.add(k); return n; }), { box, head } = useBrought(focus, at), by = newsBy(r.news);
  const [open, setOpen] = useState(() => new Set()), [shut, setShut] = useState(() => new Set()), turn = flip(setOpen), fold = flip(setShut);
  // ...and the lines folded before he saw them, until he opens their heading: his Next is no word on those (metawalk.move `unseen`)
  const never = useRef(new Set()); at.unseen = { ...at.unseen, [r.id]: () => r.news.filter((c) => never.current.has(c.under)).map((c) => c.key) }; by.forEach(({ under }) => { if (never.current.has(under) && !shut.has(under)) never.current.delete(under); });
  useLayoutEffect(() => { if (r.open) return; let over = box.current.offsetHeight - (roomOf(box.current)?.clientHeight || Infinity);
    const long = [...box.current.querySelectorAll("[data-tq-meta-lines]")].sort((a, b) => b.offsetHeight - a.offsetHeight).filter((e) => { const fold = over > 0; over -= e.offsetHeight; return fold; });
    if (long.length) setShut(never.current = new Set(long.map((e) => e.getAttribute("data-tq-meta-lines")))); }, []);
  return <Box ref={box} component="section" data-tq-meta-news={r.came ? "" : "unread"} aria-label="For you to know" sx={{ minWidth: 0 }}>
    <Words at={head} title={r.news.length === 1 ? "One thing to know." : `${r.news.length} things to know.`} why={r.why} />
    {by.map(({ under, items }) => <Box key={under} sx={{ mb: 1 }}>
      <Typography component="h2" sx={{ fontSize: 13.5, fontWeight: 600, color: INK, mb: 0.25 }}>
        <Box component="button" type="button" data-tq-meta-under-of={under} aria-expanded={!shut.has(under)} onClick={() => fold(under)} sx={{ ...link, fontWeight: 600, color: "inherit", textDecoration: "none" }}>{under} <Box component="span" sx={{ fontWeight: 400, color: DIM }}>{items.length}</Box> <ExpandMoreIcon aria-hidden sx={{ fontSize: 17, color: FAINT, verticalAlign: "-4px", transition: "transform .15s", transform: shut.has(under) ? "rotate(-90deg)" : "none" }} /></Box></Typography>
      {!shut.has(under) && <div data-tq-meta-lines={under}>{items.map((c) => <Box key={c.key} sx={{ fontSize: 13.5, color: INK, py: 0.5 }}>
        <Box data-tq-meta-line-of={c.key} sx={{ display: "flex", flexWrap: "wrap", columnGap: 1, alignItems: "baseline", minWidth: 0 }}>
          <Box component="button" type="button" data-tq-meta-tell={c.key} aria-expanded={open.has(c.key)} onClick={() => turn(c.key)} sx={{ ...link, whiteSpace: "normal", textAlign: "left", textDecoration: "underline", textDecorationColor: "color-mix(in srgb, currentColor 35%, transparent)", "&:hover": { textDecorationColor: "currentColor" } }}>{c.title}</Box>
          {saidOf(c) && <Typography component="span" sx={{ flexBasis: "100%", fontSize: 12.5, color: DIM, minWidth: 0, overflowWrap: "anywhere" }}>{saidOf(c)}</Typography>}
          {/* ...and the mails this one line stands for, each by its name: they are read with it */}
          {c.thread_items?.map((m) => <Typography key={m.key || m.mid} component="span" data-tq-meta-with={m.key} sx={{ flexBasis: "100%", fontSize: 12.5, color: DIM, minWidth: 0, overflowWrap: "anywhere" }}>{[m.who, m.title || m.subject].filter(Boolean).join(": ")}</Typography>)}</Box>
        {open.has(c.key) && <Box sx={{ my: 1 }}><Whole c={c} turn={c.turn} active={active} onDone={() => {}} onOpenTask={onOpenTask} /></Box>}</Box>)}</div>}</Box>)}
    <Moves r={r} move={move} next="batch" />
    <Came r={r} onReopen={onReopen} />
  </Box>;
}
// OLD OPEN TASKS GONE THROUGH TOGETHER (metawalk._advise): the advice on each is what his one press does, and each is his to change first - then each says what came of it
// ...what he chooses is kept with the list as he chooses it (metawalk.word), one after another; until that is read back, what he chose here is what stands, in this tab opened anew too (chose).
// His press goes once his choices are there: it does what stood before him, or nothing
function Sweep({ r, focus, at, move, onWord, onSettle, onReopen, onOpenTask }) {
  const { box, head } = useBrought(focus, at), [mine, setMine] = useState(() => ({ ...(r.was && chose(r.was)), ...chose(r.id) })), [goes, setGoes] = useState(false), sent = useRef(Promise.resolve()), word = adviceOf(r, mine), set = (tid, w) => { setMine((x) => { const { was = [], ...at } = x[tid] || word[tid]; return { ...x, [tid]: { ...at, ...w, was: [...was, at] } }; }); }, is = move && !r.came;
  const save = async () => { const ok = await onWord(r, mine); if (ok) setMine((x) => Object.fromEntries(Object.entries(x).filter(([tid, w]) => mine[tid] !== w))); return ok; };          // ...heard and read back, what the list says stands: his, or one chosen since in another tab
  useEffect(() => { if (r.came || !Object.keys(mine).length) return undefined;
    let t = 0, n = 0; const go = () => { sent.current = sent.current.then(async () => { if (t !== null && !await save() && t !== null) t = setTimeout(go, retryIn(++n)); }); };
    go(); return () => { clearTimeout(t); t = null; }; }, [mine, !!r.came]);   // eslint-disable-line react-hooks/exhaustive-deps
  useEffect(() => { if (r.was) keepChose(r.was, {}); }, [r.was]);          // ...drawn again under an answer, with what he had chosen on it and the server had not yet
  useEffect(() => { keepChose(r.id, r.came ? {} : mine); }, [r.id, mine, !!r.came]);   // eslint-disable-line react-hooks/exhaustive-deps
  // ...ALL HE CHOSE HERE IS THERE FIRST, the choices made while an earlier one was still on its way with it: his press waits for this
  const last = () => (Object.keys(mine).length ? (sent.current = sent.current.then(save)) : sent.current);
  const settle = async () => { setGoes(true); await last(); await onSettle(r, word); setGoes(false); };
  const off = !is || move.busy || goes, field = { font: "inherit", fontSize: 12.5, minHeight: 28, padding: "2px 8px", boxSizing: "border-box", borderRadius: 8, border: "1px solid var(--tq-border, #d8d1c5)", background: "transparent", color: "inherit" };
  return <Box ref={box} component="section" data-tq-meta-sweep="" aria-label="Open tasks" sx={{ minWidth: 0 }}>
    <Words at={head} title={r.came?.said ? "As you asked:" : `${r.sweep.length} open tasks. What should happen to each?`} why={r.why} />          {/* ...`said`: closed at his word, and only said here with the way back */}
    {r.sweep.map((x) => { const w = word[x.tid], came = r.came?.each?.[x.tid] || r.came;
      return <Box key={x.tid} data-tq-meta-old={x.tid} sx={{ py: 0.75, borderTop: "1px solid var(--tq-border, #e4ddd1)", display: "flex", gap: 1, flexWrap: "wrap", alignItems: "center" }}>
        <Box sx={{ flex: "1 1 260px", minWidth: 0 }}>
          <Box component="button" type="button" title={x.title} onClick={() => onOpenTask(x.tid)} sx={{ ...link, ...clip, fontSize: 13.5, maxWidth: "100%", textAlign: "left" }}>{x.title}</Box>
          <Typography sx={{ fontSize: 12.5, color: DIM }}>{[x.ref, x.who, x.why].filter(Boolean).join(" · ")}</Typography></Box>
        {!r.came?.said && <PickList native name={`What to do with ${x.title}`} value={w.is} disabled={off} onPick={(is) => set(x.tid, { is })}
          options={[{ value: "wanted", label: "Keep it open" }, { value: "over", label: label("close") }, { value: "later", label: label("defer") }]} />}
          {w.is === "later" && <input type="date" aria-label={`The day ${x.title} comes back`} value={w.until} disabled={off} onChange={(e) => set(x.tid, { until: e.target.value })} style={field} />}
        {r.came && <Came beside r={{ id: r.id, came }} onReopen={() => onReopen(r, x.tid)} />}</Box>; })}
    {!r.came?.said && <Press tone="p" word="approve" state="sweep" disabled={off || !wordStands(word)} data-tq-meta-settle="" onClick={settle} style={{ marginTop: 8 }} />}
    <Moves r={r} move={move} />
  </Box>;
}
function Item({ r, active: shows, focus, at, move, onDid, onReopen, onOpenTask }) {
  const c = r.item, { box, head, near } = useBrought(focus, at), made = madeBy(c);
  return <Box ref={box} component="section" data-tq-meta-item={c.key} aria-label={c.title} sx={{ minWidth: 0 }}>
    <Words whose at={head} title={made ? c.who : c.title} why={r.why} />
    {r.note === "new" && <Typography data-tq-meta-note="" sx={{ fontSize: 12.5, color: DIM, mb: 0.75 }}>Something new came since you were shown this. Nothing was closed.</Typography>}
    {/* ...given to its agent, closed (what an agent made stays open to read), or gone past: its own buttons are history, as on any card the chat moved past */}
    {near ? <MovedPast on={["handed", "kept", "gone"].includes(r.came?.did) || c.kind !== "agentdone" && r.came?.did === "closed" && !r.came.undone}><Whole c={c} turn={r.turn} active={shows} onDone={() => onDid(r)} onOpenTask={onOpenTask} /></MovedPast> : <Box sx={{ minHeight: 60 }} />}
    <Moves r={r} move={move} done={c.kind === "agent"} />
    <Came r={r} onReopen={onReopen} />
  </Box>;
}

// ONE DECISION OF HIS HISTORY: whose it is, then its task's own card, wherever it now stands - waiting, pressed, failed, answered in its task. `open`:
// the server still counts it as waiting. Its task is read while something can still come of it and MetaChat is on his screen, never after
function Decision({ d, why, does, open, active: shows, onSettled, onOpenTask, focus, at, move, onSend }) {
  const { box, head, near } = useBrought(focus, at), active = shows && near;
  const [over, setOver] = useState(false), live = active && (open || !over);
  const { list, load, failed } = useConversation(d.tid, live), [read, setRead] = useState(false), changed = useNewest(() => { load(); });
  const card = cardIn(list, d), ask = card ? null : askIn(list, d), trust = d.sort === "trust", land = d.sort === "land", permit = d.sort === "permit";
  const found = !!card || !!ask || (trust && open && !!does?.hold) || (permit && open), past = land && !!card && landedOver(list, card);
  const waits = card ? card.status === "pending" : !!ask?.q.open, settled = settledIn(card, ask, d, open), done = settled && isOver(card, ask, open);
  // ...its card not in the list held, or that list not read: asked again until it is there - or, no longer his, until a list asked for since lacks it
  useEffect(() => { if (!live || found && !failed) return undefined;
    let t = 0, n = 0;
    const go = () => load().then((r) => { if (t === null) return; setRead(r !== null); if (r === null || open) t = setTimeout(go, retryIn(++n)); });
    setRead(false); go(); return () => { clearTimeout(t); t = null; }; }, [live, found, failed, open, load]);
  useEffect(() => { if (settled) onSettled(d.id); }, [settled]);   // eslint-disable-line react-hooks/exhaustive-deps
  useEffect(() => { setOver(done || (read && !found && !open)); }, [done, read, found, open]);
  const mine = useRef(null), answer = async (text) => { const why = await onSend(mine.current = mine.current?.text === text ? mine.current : { text, attachments: [], to: d.tid, target: d.target, line_id: lineName() }); load(); if (why) throw new Error(why); };
  const draw = (c) => chatCard(c, { tid: d.tid, onChanged: changed, letterOf: slotsOf(c), extra: (n) => (n.type === "reply" ? { closeout: (c.rows || []).find((r) => closeoutOf(r)) || null } : {}) });
  const landing = <LandingCard taskId={d.tid} inChat onChanged={changed} rev={list?.rev || ""} />;
  const said = (w) => <Typography data-tq-meta-over="" sx={{ fontSize: 13.5, color: DIM }}>{w}</Typography>;
  return <Box ref={box} component="section" data-tq-meta-decision={d.id} aria-label={d.title} sx={{ minWidth: 0 }}>
    <Words whose at={head} title={d.title} why={why} />
    {past ? said(`${d.what}: the agent asked again after this, so what came of it is in the task.`)
      : card ? <Conversation items={[{ ...card, kind: "card" }]} drawCard={draw} landing={landing} name="Agent" tid={d.tid} onChanged={changed} />
      : permit && open ? said(<>{wants(d)}. Allow or refuse it in <Box component="button" type="button" data-tq-meta-terminal="" onClick={() => onOpenTask(d.tid)} sx={{ ...link, fontSize: "inherit" }}>its terminal</Box>.</>)
      : ask ? <AskedCard qs={ask.qs} onAnswer={waits ? answer : null} />
      : found ? <div className="tq-turn-frame tq-mt-trust"><HeldStart taskId={d.tid} hold={does.hold} does={does} onChanged={changed} onOpenTask={onOpenTask} /></div>
      : failed ? null
      : over ? said(`This no longer waits on you: ${d.what}.`)
      : <CircularProgress size={18} sx={{ my: 2 }} />}
    {failed && live && <NotRead what="This card" onRetry={load} />}
    {/* ...a question is answered, or passed in words: nothing under it asks him to walk past it (the owner, 2026-12-30) */}
    {!(open && d.kind === "question") && <Moves r={{}} move={move} />}
  </Box>;
}

// ...before a word is said here: what needs him, by name, and the one way in
const Hello = ({ head, first, more, old, works, begin, walk }) => <div className="tq-mt-hello" data-tq-meta-hello=""><h2>{head.needs || (old ? "MetaChat" : walk ? "You have updates" : works ? "Your agents are on it" : "All clear")}</h2>{first.length ? <ul>{first.map((x) => <li key={x}>{x}</li>)}{more > 0 && <li>and {more} more</li>}</ul> : <p>Ask about any of your work, or say what you want done.</p>}{begin}</div>;
// A DECISION HE WENT PAST UNPRESSED is one line where it stood, still waiting, until it is brought up again (rule 10)
const Passed = ({ d, why, onShow }) => <>{why && <div className="tq-mt-words">{looksMd(why) ? <Md text={why} /> : why}</div>}<p className="tq-mt-words tq-mt-past" data-tq-meta-down={d.id}>{d.title} still waits for you. <Box component="button" type="button" data-tq-meta-show={d.id} onClick={() => onShow(d.kind === "question" ? label("answer_agent") : "Look")} sx={{ ...link, fontSize: "inherit" }}>{d.kind === "question" ? label("answer_agent") : "Look"}</Box></p></>;

// WHAT STANDS BEFORE HIM STAYS WHERE IT WAS BROUGHT UP while he asks and is answered under it (rule 10: nothing in a chat moves): under the newest words, one line back to it and its way on
// ...`near`: it stands right over this one answer, in plain sight - three new users read "still waits for you. Go to it" under the very thing as nagging (2026-12-31)
const Standing = ({ r, move, near, onGo }) => <div data-tq-meta-standing={r.id}>
  {(r.d || r.sweep) && !near && <p className="tq-mt-words tq-mt-past">{titleOf(r)} still {r.d ? "waits" : "wait"} for you. <Box component="button" type="button" data-tq-meta-back="" onClick={onGo} sx={{ ...link, fontSize: "inherit" }}>Go to it</Box></p>}
  {r.d?.kind !== "question" && <Moves r={{}} move={move} next={r.news?.length ? "batch" : undefined} done={r.item?.kind === "agent"} />}</div>;

const HERE = { TaskId: "metachat" };          // the one chat's name for this conversation: what is typed and not sent, and where he scrolled to, are kept by it
export default function MetaChatView({ onOpenTask, active = true }) {
  const { data, down: lost, missed, late, go, held: read, earlier } = useSnapshot(active);
  const [step, setStep] = useState(null), [stuck, setStuck] = useState(""), [lag, setLag] = useState(false), [typed, setTyped] = useState(null), [settled, setSettled] = useState(() => new Set()), [going, setGoing] = useState("");
  const talk = data?.talk || [], waits = data?.decisions || [], walk = data?.walk || {}, away = data?.elsewhere || null, table = talk.find((r) => r.id === walk.focus && !r.came) || null;
  const [clock, setClock] = useState(() => Date.now()); useEffect(() => { setClock(Date.now()); const t = setInterval(() => setClock(Date.now()), 30000); return () => clearInterval(t); }, [data]);
  // WHAT IT SAYS, AS IT IS WRITTEN (live.WORDS): drawn in the turn at work until the read brings the whole of it
  const [saying, setSaying] = useState(null); useEffect(() => onLive("words", (ev) => ev.text && setSaying({ line: ev.line, text: ev.text })), []);
  const agents = agentsOf(data), place = useRef({ press: { current: false } }).current, tried = useRef("");
  // HIS WALK IS THE SERVER'S (metawalk): each step is asked of it, and what stands on his table is the read's - in every tab, and after a restart
  const go1 = useCallback(async (what, id = null, more = {}) => { const mine = { what, id, said: more.said, line_id: lineName() }; setStep(mine); setStuck(""); if (["show", "begin", "move", "settle"].includes(what)) place.press.current = true;
    const why = await api.post("/api/metachat/focus", { do: what, id, ...more, line_id: mine.line_id }, { timeout: 0 }).then(() => "", (e) => e?.response?.data?.detail || "That did not arrive. Try again.");
    await go(); setStep((s) => (s === mine ? null : s)); if (what === "on") setLag(!!why); if (why && !["on", "did"].includes(what)) { setStuck(why); place.press.current = false; } return !why; }, [go, place]);
  const did = async (id, n = 1) => { if (!await go1("did", id)) setTimeout(() => did(id, n + 1), retryIn(n)); };          // ...said until it is heard
  const show = useCallback((d, said) => { go1("show", d.id, { said }); }, [go1]);
  // ...said to the server beside his steps, and heard by the read its write brings
  const tell = useCallback((id, what, more) => api.post("/api/metachat/focus", { do: what, id, ...more }, { timeout: 0 }).then(() => true, () => false), []);
  const pics = usePromptImages(), files = useRef([]); files.current = pics.imgs.map(({ path, name, image }) => ({ path, name, image }));
  const talking = useTalk(active && !away);          // ...out loud: what he says is a line here by the server's own hand (livevoice), and this page reads it as any other
  const holds = !!typed || pics.imgs.length > 0 || pics.busy;
  // THE NEXT THING COMES BY ITSELF once his press is through with the one before it - never over words he is typing or saying, and once a read, so a rail with nothing to bring is not asked again
  // ONE CHANNEL AT A TIME: while he talks to it on his phone this page only shows what was said here, till he brings it back
  const rest = active && !away && walk.on && walk.ready && !walk.his && typed !== null && !holds && talking.state !== "hearing" && !going && !step && !data.busy, comes = useAsked(useCallback(() => go1("on"), [go1]), rest);
  useEffect(() => { if (rest && tried.current !== data.rev) { tried.current = data.rev; comes(); } }, [rest, data?.rev, comes]);   // eslint-disable-line react-hooks/exhaustive-deps
  const settle = useCallback((id) => setSettled((s) => (s.has(id) ? s : new Set(s).add(id))), []);
  // POSTED UNDER ITS OWN NAME: the server holds one line of that name, so one with no answer is there once its row is read, and sent again is still the one. -> why it is not
  const send = async (line) => {
    setGoing(line.line_id);
    const why = await api.post("/api/metachat/turn", line, { timeout: 0 }).then(() => "", (e) => (e?.response?.status < 500 && e.response.data?.detail) || "This did not arrive, as far as is known. Sent again, it goes once.");
    await go(); setGoing(""); return read.current?.talk?.some((r) => r.line === line.line_id) ? "" : why;
  };
  // HIS LINE FROM THE BOX, about what stood before him as he began it - sent again after it failed, still about that
  const stood = useRef(undefined), about = useRef(new Map()); if (stood.current === undefined) stood.current = began();
  if (typed !== null && data) { const was = stood.current; stood.current = holds ? was || { at: table?.id } : null; if (was !== stood.current) began(stood.current); }          // ...the words he left in the box are still about it when he comes back to them
  const start = useNewest(async ({ text, files: paths, line }) => { if (!about.current.has(line)) about.current.set(line, (stood.current || { at: table?.id }).at);
    const at = about.current.get(line), why = await send({ line_id: line, text, attachments: paths, ...(at ? { at } : {}) }); if (why) throw new Error(why); about.current.delete(line); });
  const press = async (r, body) => { setGoing(r.line); const why = await api.post(`/api/metachat/line/${r.line}`, body, { timeout: 0 }).then(() => "", (e) => e?.response?.data?.detail || "That did not arrive. Try again."); await go(); setGoing(""); return why; };      // ...what came of it is on its row, and why it did not arrive under it
  const steps = ["begin", "move", "settle"].includes(step?.what) || step?.what === "on" && !table, begins = !!data && !away && !step && !table && (walk.on ? (walk.ready ? (holds || walk.his) && !going : waits.length > 0 || !!walk.left) : !!walk.ready);          // ...never beside a thing already in front of him: its own Next goes on
           // ...held by words he has not sent, or by an answer that is his to take up, the next is his to bring
  // ...AND A WAY IN WHERE NOTHING WAITS (the owner, 2027-01-01: "where is the button to start my chief of staff?"): the page said his agents are on it and offered nothing to press
  const up = <button type="button" className="tq-chip primary" title={hint("catch_up")} data-tq-meta-catch-up="" onClick={() => send({ line_id: lineName(), text: label("catch_up"), attachments: [] }).then((why) => why && setStuck(why))}>{label("catch_up")}</button>;
  // ...what he pressed is his line at once, under the name the server keeps it by
  const said = step?.said && !talk.some((r) => r.id === step.line_id) ? [{ kind: "line", id: step.line_id, text: step.said, at: null, files: [] }] : [];
  // ...the one chat's list of it: what is being fetched for him is a turn at work at its foot, as an answer being written is
  const list = useMemo(() => data && { items: heard([...(data.earlier ? [{ kind: "own", id: "earlier", earlier: true }] : []), ...laid(talk), ...said, ...(steps && !data.busy ? [{ kind: "turn", id: "step", state: "starting", cards: [], steps: [] }] : [])], saying, step), pending: [], asked: {}, working: !!data.busy }, [data, steps, said.length, saying, step]);   // eslint-disable-line react-hooks/exhaustive-deps
  const under = table && talk.at(-1)?.id !== table.id && !step && !data?.busy && !said.length;
  const moves = (r) => (r.id === table?.id ? { below: !!under, busy: !!going || step?.id === r.id, go: (done, said) => { const unseen = place.unseen?.[r.id]?.(); return go1("move", r.id, { said, ...(done ? { done } : {}), ...(unseen?.length ? { unseen } : {}) }); } } : null);
  const back = () => { const e = document.querySelector(`[data-tq-metachat] [data-tq-item="${CSS.escape(table.id)}"]`); e?.scrollIntoView({ block: "start" }); e?.querySelector("[data-tq-meta-why]")?.focus({ preventScroll: true }); };
  // ...greyed where it stands while he talks elsewhere, as a card moved past is: one place acts at a time, and nothing here is hidden
  const draw = (x) => (x.earlier ? row(x) : <MovedPast on={!!away}>{row(x)}</MovedPast>), row = (x) => (x.earlier ? <Box component="button" type="button" data-tq-meta-earlier="" onClick={earlier} sx={{ ...link, fontSize: 12.5, justifySelf: "center" }}>Show earlier</Box>
        : x.under ? <Under r={x.under} busy={!!going} onPress={press} />
        : x.again ? <>{x.again.why && <Words why={x.again.why} />}<p className="tq-mt-words tq-mt-past" data-tq-meta-up-again={x.again.d?.id || x.again.id}>{titleOf(x.again)} came up again further down.</p></>
        : x.shown.news && !x.shown.news.length ? <Says r={x.shown} focus={x.shown.id === table?.id} at={place} move={moves(x.shown)} onClear={(r) => go1("clear_old", r.id, { said: clears(r) })} />
        : x.shown.news ? <News r={x.shown} active={active} focus={x.shown.id === table?.id} at={place} move={moves(x.shown)} onReopen={(r) => go1("reopen", r.id)} onOpenTask={onOpenTask} />
        : x.shown.sweep ? <Sweep r={x.shown} focus={x.shown.id === table?.id} at={place} move={moves(x.shown)} onWord={(r, word) => tell(r.id, "word", { word }).then(async (ok) => ok && (await go(), true))} onSettle={(r, word) => go1("settle", r.id, { word, said: choicesSaid(r, word) })} onReopen={(r, tid) => go1("reopen", r.id, { tid })} onOpenTask={onOpenTask} />
        : x.shown.item ? <Item r={x.shown} active={active} focus={x.shown.id === table?.id} at={place} move={moves(x.shown)} onDid={(r) => did(r.id)} onReopen={(r) => go1("reopen", r.id)} onOpenTask={onOpenTask} />
        : isDown(x.shown, table?.id, waits, settled) ? <Passed d={x.shown.d} why={x.shown.why} onShow={(said) => show(x.shown.d, said)} />
        : <Decision d={x.shown.d} why={x.shown.why} does={waits.find((w) => w.id === x.shown.d.id)} open={waits.some((w) => w.id === x.shown.d.id)} active={active} focus={x.shown.id === table?.id} at={place} move={moves(x.shown)} onSettled={settle} onOpenTask={onOpenTask} onSend={send} />);
  const home = async () => { setGoing("home"); setStuck(await api.post("/api/concierge/handoff/end", {}).then(() => "", (e) => e?.response?.data?.detail || "That did not arrive. Try again.")); await go(); setGoing(""); };
  const head = headline(data || {}, late), walks = away ? <div data-tq-meta-away=""><p className="tq-mt-words">You are talking on {away.label}.</p><button type="button" className="tq-chip primary" title={hint("walk_here")} disabled={!!going} onClick={home}>{label("walk_here")}</button></div> : begins && !step && <button type="button" className="tq-chip primary" title={hint("walk")} data-tq-meta-begin="" onClick={() => go1(walk.on && walk.ready ? "on" : "begin", null, { said: label(walk.his ? "next" : "walk") })}>{label(walk.his ? "next" : "walk")}</button>;
  // ...a task named in what was said opens here, as itself: "View all 16 chapters" threw three new users into another tab (2027-01-01). One no longer on his list is at its own page
  const opens = (e) => { const tid = Number(/^#task=(\d+)$/.exec(e.target.closest?.("a[href]")?.getAttribute("href") || "")?.[1]); if (!tid || e.ctrlKey || e.metaKey || e.shiftKey || away) return;
    e.preventDefault(); e.stopPropagation(); go1("bring", null, { tid }).then((ok) => { if (!ok) { setStuck(""); onOpenTask(tid); } }); };
  return <Box data-tq-metachat="" onClickCapture={opens} className="tq-mt" sx={{ mx: { xs: -1.5, md: -1.75 }, my: { xs: -1.5, md: -2.25 } }}>
    <h1 className="tq-mt-sr" aria-live="polite" data-tq-meta-head="">{!data ? (late ? head.rest : "Reading what is waiting…") : [head.needs, head.rest].filter(Boolean).join(" ")}</h1>
    <div className="tq-mt-chat" data-tq-meta-history="" {...(away ? {} : pics.drop)}>
    {/* ...the regular page's New chat, its icon and its word: this one is put away and he starts at the top - nothing is closed and nothing marked read */}
    {!!data && (talk.length > 0 || walk.on) && <Tooltip title="New chat"><span className="tq-mt-new"><IconButton size="small" aria-label="New chat" data-tq-meta-new="" disabled={!!away || !!going || !!step || !!data.busy} onClick={async () => { if (!await go1("fresh")) return; about.current.clear(); if (holds) began(stood.current = {}); }}><EditNoteIcon sx={{ fontSize: 19, color: DIM }} /></IconButton></span></Tooltip>}
    <AssistantThread task={HERE} chat list={list} reloadList={go} start={start} drawRow={draw} onTyped={setTyped} picker={<><TalkButton talk={talking} off={!!away} /><AssistantAi /></>} attachmentsRef={files} pics={pics} onAttach={pics.add}
      onClearAttachments={(paths) => (paths == null ? pics.clear() : [paths].flat().forEach(pics.remove))}
      off={!!away} placeholder={away ? `You are talking on ${away.label}` : table?.d?.kind === "question" ? "Answer, or say next to come back to it" : "Ask, or say what you want done"}
      reading={!steps && <Hello head={head} first={firstOf(waits)} more={(data?.on_you || waits.length) - firstOf(waits).length} old={late || missed} walk={walks} works={agents.work.length} begin={walks || !!data && !away && !data.busy && !going && !waits.length && !late && !missed && up} />}
      cards={<>
        {under && <MovedPast on={!!away}><Standing r={table} near={talk.length - talk.indexOf(table) <= 3} move={{ ...moves(table), below: false }} onGo={back} /></MovedPast>}
        {walks && talk.length > 0 && <div className="tq-mt-start">{head.needs && !table && !away && !walk.his && <p className="tq-mt-words">{head.needs}</p>}{walks}</div>}
        {walk.on && !table && !walk.ready && !waits.length && !step && !missed && !late && <Typography data-tq-meta-end="" sx={{ fontSize: 13.5, color: DIM, mb: 3 }}>{walk.left ? "That is everything new. What you left open is still in your inbox." : "That is everything for now."}</Typography>}</>}
      noAi={(missed || late || lag && rest || stuck || talking.on || talking.err) && <div className="tq-mt-end">
        {late && <span>{head.rest}</span>}{missed && <NotRead what={lost ? "What is waiting" : "Some of what is waiting"} onRetry={go} />}{lag && rest && <NotRead what="What comes next" onRetry={comes} />}
        <TalkLine talk={talking} />
        {stuck && <Typography role="alert" data-tq-meta-stuck="" sx={{ fontSize: 12.5, color: ALERT_INK }}>{stuck}</Typography>}</div>} />
    </div>
    <Agents rows={agents.work} asks={agents.asks} done={agents.done} doneAll={data?.done_n} inbox={data?.inbox} onYou={data?.on_you} />
  </Box>;
}
