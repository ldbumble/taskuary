// METACHAT: ONE CONVERSATION OVER ALL HIS WORK (docs/design/r1-home.md). What waits on him is Taskuary's own records (GET /api/metachat), so an approval
// stands here with every AI switched off. It reads from the top down, each thing he is brought a card in it with its own buttons; beside it his agents are drawn at work, to look at. Show brings the task's own card - the component and the routes its task draws (chatCard.jsx), on the one copy
// of that task's chat (chatStore) - so a press here is the press there, once. Nothing is on the table until he asks for it. His box speaks to MetaChat, or
// to the one agent whose question is on the table, and says which.
import React, { useCallback, useEffect, useLayoutEffect, useRef, useState } from "react";
import { Box, Button, CircularProgress, Typography } from "@mui/material";
import api from "./api";
import SendIcon from "@mui/icons-material/ArrowUpward";
import { OneBox, micInto } from "./AgentSummary.jsx";
import { GrowBox } from "./growBox.jsx";
import { lineName } from "./answerAgent.js";
import { openAppLink } from "./appLinks.js";
import { Conversation, useConversation } from "./GeneralWorkspace.jsx";
import { cardFor } from "./funnelPile.js";
import { FullText, FyiMessage, IdeaCard, MadeRun, MeetingCard, MessageCard } from "./assistantCards.jsx";
import { whenSeen } from "./AgentStepRows.jsx";
import HeldStart from "./HeldStart.jsx";
import LandingCard from "./LandingCard.jsx";
import { AskedCard } from "./ReviewDecision.jsx";
import { label } from "./buttons.js";
import { chatCard } from "./chatCard.jsx";
import { closeoutOf } from "./reviewProposal.js";
import { onLive } from "./live.js";
import { adviceOf, agentsOf, askIn, boxesFor, boxFor, boxOf, cameOf, chose, cardIn, headline, isDown, isOver, keepBox, keepChose, laid, landedOver, lineFor, newsBy, receiptOf, retryIn, saidOf, settledIn, slotsOf, taskOf, wants, wordStands } from "./metachat.js";
import { useNewest } from "./newest.js";
import { withPicks } from "./questionsCard.js";
import { latest } from "./singleFlight.js";
import { fileChips, fileState, usePromptImages, useSendWhenUp } from "./promptImages.jsx";
import { PendingReply, Transient, useDotsHost } from "./Transient.jsx";
import PickList from "./PickList.jsx";
import { ALERT_INK, DIM, FAINT, INK } from "./theme.jsx";
import { Agents } from "./MetaAgents.jsx";
import "./metaThreads.css";

const link = { border: 0, p: 0, bgcolor: "transparent", font: "inherit", color: "var(--tq-link, #41525f)", cursor: "pointer", fontWeight: 500, whiteSpace: "nowrap", textUnderlineOffset: "3px", "&:hover": { textDecoration: "underline" } };
const small = { fontSize: 12.5, minHeight: 32, textTransform: "none", flexShrink: 0 };
const BOX_REST = 56 + 13 * 1.45;   // his box with one line in it (OneBox, generalWorkspace.css)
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
// HIS ONE BOX, one for each whom it speaks to: MetaChat, MetaChat alone (`ask`: no agent gets it), or the question on the table (`to`), by its asking (`target`)
// and no later one. Whom it is for is that box's own and never changes under him: only his press brings another. Words, files and a press that waits for a
// file are that box's too: another one shown lets the press go and keeps the rest there, hidden with it (`on`). They stay in it until the server has the line
// (`got`: its row is read, or its post answered) - one that did not get there is still here, and goes again as the same line
const draft = (id) => { const b = boxOf(id); return !!(b.text?.trim() || b.files?.length); };
function Composer({ id, to, open, on, ask, stands, qs, busy, going, waits, got, onSend, onTurn, onShow, onClear, onTyped, hold }) {
  const [was] = useState(() => boxOf(id)), [text, setText] = useState(was.text || ""), [err, setErr] = useState(""), pics = usePromptImages({ files: true }), sent = useRef(was.sent || null), taken = useRef(null), stood = useRef(was.stood || null);
  const files = pics.imgs.map(({ path, name, image }) => ({ path, name, image, key: path, url: "" })), flies = !!going && sent.current?.line.line_id === going, off = !!to && !open && !flies;
  const kept = () => keepBox(id, { text, files, sent: sent.current, stood: stood.current, to });
  useEffect(() => { if (was.files?.length) pics.put(was.files); }, []);   // eslint-disable-line react-hooks/exhaustive-deps
  // ...what stood before him as he began it is what his line is about, whatever comes up there since
  const typed = !!text.trim() || pics.imgs.length > 0; if (!typed) stood.current = null; else stood.current ||= stands();
  const write = (t) => { stood.current ||= stands(); setText(t); };
  const drawn = useRef(false); useEffect(() => { if (drawn.current) kept(); drawn.current = true; }, [text, pics.imgs]);   // eslint-disable-line react-hooks/exhaustive-deps
  const clear = () => { keepBox(id, null); sent.current = null; setText(""); setErr(""); pics.clear(); onClear(id); };
  // ...what he has typed there since one that did not seem to arrive is not that line, and stays
  const over = (line) => { const s = sent.current; if (s?.line.line_id !== line) return; taken.current?.(); if (s.typed === text && s.line.attachments.join() === files.map((x) => x.path).join()) return clear(); sent.current = null; setErr(""); kept(); };
  const { go, waiting, drop } = useSendWhenUp(pics, async () => {
    const said = text.trim(), paths = files.map((f) => f.path); if (!said && !paths.length || busy || off || !on) return;
    // ...with the picks he made on its card, as the task's box sends one
    const w = to ? withPicks(qs, said) : { text: said }; taken.current = w.taken;
    const line = lineFor(sent.current?.line, { text: w.text, attachments: paths, ...(to ? { to: to.tid, target: to.target } : ask ? { ask: true } : {}) }, lineName, stood.current || stands());
    sent.current = { line, typed: text }; kept(); setErr(""); const why = await onSend(line);
    if (!why) over(line.line_id); else if (sent.current?.line === line) setErr(why);
  });
  useEffect(() => { if (!on) drop(); }, [on, drop]);
  useEffect(() => { if (on) onTyped(typed); }, [on, typed, onTyped]);
  const has = got(sent.current?.line.line_id); useEffect(() => { if (has) over(sent.current.line.line_id); }, [has]);   // eslint-disable-line react-hooks/exhaustive-deps
  hold.current[id] = { take: (words, more, began) => { stood.current ||= began; setText([words, text].filter(Boolean).join("\n")); pics.put(more); },
    // ...a choice he makes on that list himself, here, is one he saw
    chose: (at, tid, w) => { if (stood.current?.at === at) { stood.current = { ...stood.current, word: { ...stood.current.word, [tid]: w } }; kept(); } } };
  const turn = () => { if (off) { hold.current.ask.take(text, files, stood.current); clear(); } onTurn(ask ? null : "ask"); };
  return <>{!on && err && <Typography role="alert" data-tq-meta-kept="" sx={{ fontSize: 12.5, color: ALERT_INK, mb: 0.5 }}>{to ? `Your answer to ${to.title}` : "Your words to MetaChat"}: {err}{" "}
    <Box component="button" type="button" onClick={onShow} sx={{ ...link, fontSize: 12.5 }}>Show them</Box></Typography>}
  <Box {...pics.drop} sx={{ display: on ? "block" : "none" }}>
    {on && err && <Typography role="alert" data-tq-meta-err="" sx={{ fontSize: 12.5, color: ALERT_INK, mb: 0.5 }}>{err}</Typography>}
    {on && (to || ask) && <Typography component="div" data-tq-meta-to="" sx={{ fontSize: 12.5, color: DIM, mb: 0.75, px: 0.5, display: "flex", gap: 1, flexWrap: "wrap", justifyContent: "space-between" }}>
      <span data-tq-meta-unsent={off ? "" : undefined}>{off ? "This question no longer waits. These words were not sent." : to ? `Your answer to ${to.title}` : "To MetaChat. No agent gets this."}</span>
      <Box component="button" type="button" data-tq-meta-aside="" onClick={turn} sx={{ ...link, fontSize: 12.5 }}>{off ? "Move them to MetaChat" : to ? "Ask MetaChat instead" : waits ? "Answer this question" : "Write to agents too"}</Box></Typography>}
    <OneBox door={on} rootProps={{ onSubmit: (e) => e.preventDefault() }} onFiles={pics.add} attachBusy={pics.busy} chips={pics.imgs.length || pics.busy || pics.err ? <>{fileChips(pics)}{fileState(pics)}</> : null}
      input={<GrowBox className="tq-aui-input" value={text} readOnly={waiting || flies} onChange={(e) => write(e.target.value)} placeholder={to ? "Answer in your own words" : ask ? "Ask MetaChat" : "Ask, or tell an agent something"}
        onKeyDown={(e) => { if (e.key === "Enter" && !e.shiftKey && !e.nativeEvent?.isComposing) { e.preventDefault(); go(); } }} aria-label={to ? `Your answer to ${to.title}` : "Message MetaChat"} {...(on ? { "data-tq-meta-words": "" } : {})} />}
      onMic={micInto((f) => { if (!waiting && !flies) write(f(text)); })}
      send={<button type="button" className="tq-aui-send" aria-label={to ? label("answer_agent", "send") : label("approve")} {...(on ? { "data-tq-meta-send": "" } : {})} disabled={busy || off || !text.trim() && !pics.paths.length} onClick={go}>
        {busy || waiting ? <CircularProgress size={14} color="inherit" /> : <SendIcon fontSize="small" />}</button>} />
  </Box></>;
}

// UNDER A LINE OF HIS: what came of it, and - while it is his to move - whom it goes to, once more, or let go
function Under({ r, busy, onPress, onOpenTask }) {
  const [at, setAt] = useState(false), does = (f) => async () => { setAt(true); await f(); setAt(false); }, off = busy || at, his = ["pick", "failed", "unfinished"].includes(r.state);
  return <Box data-tq-meta-under={r.state} sx={{ mb: 2.5, mt: -1, textAlign: "right", fontSize: 12.5, color: his && r.state !== "pick" || r.state === "unsure" ? ALERT_INK : DIM }}>
    <span role="status">{receiptOf(r)}</span>{" "}
    {r.tid && <Box component="button" type="button" onClick={() => onOpenTask(r.tid)} sx={{ ...link, fontSize: 12.5 }}>Open the task</Box>}
    {his && <Box sx={{ display: "flex", gap: 1, flexWrap: "wrap", justifyContent: "flex-end", mt: 0.75 }}>
      {r.among?.map((a) => <Button key={a.tid} variant="outlined" disabled={off} data-tq-meta-pick={a.tid} onClick={does(() => onPress(r, { tid: a.tid }))} sx={small}>{r.state === "pick" ? `Send to ${taskOf(a)}` : `Send again to ${taskOf(a)}`}</Button>)}
      {!r.among && <Button variant="outlined" disabled={off} data-tq-meta-again="" onClick={does(() => onPress(r, { again: true }))} sx={small}>{label("try_again")}</Button>}
      <Button disabled={off} data-tq-meta-letgo="" onClick={does(() => onPress(r, {}))} sx={small}>{label("let_go")}</Button></Box>}
  </Box>;
}

// WHAT IS BROUGHT UP COMES INTO VIEW, whole where it fits, else from its head, and again as what it holds comes in, until he scrolls or presses in it. The keyboard goes with
// it only where his own press brought it (`at.press`), and nothing moves under him while he reads further up. `near`: it is read only once it is on his screen
function useBrought(focus, at) {
  const box = useRef(null), head = useRef(null), stood = useRef(null), [near, setNear] = useState(false);
  const bring = () => { const b = box.current, room = b.parentElement, top = b.offsetTop - room.offsetTop, tall = b.offsetHeight + 30;           // ...with room for the word that it is at work
    room.scrollTop = tall > room.clientHeight ? top - 8 : top + tall - room.clientHeight; stood.current = room.scrollTop; };
  const held = () => stood.current !== null && box.current?.parentElement?.scrollTop === stood.current && (bring(), true);          // ...unless he has scrolled since
  useEffect(() => whenSeen(box.current, () => setNear(true)), []);
  useEffect(() => { const b = box.current, his = () => { stood.current = null; }, grown = new ResizeObserver(held);
    grown.observe(b); b.addEventListener("pointerdown", his); b.addEventListener("keydown", his); return () => { grown.disconnect(); b.removeEventListener("pointerdown", his); b.removeEventListener("keydown", his); }; }, []);   // eslint-disable-line react-hooks/exhaustive-deps
  useEffect(() => { stood.current = null; if (!focus || !at.press.current && !at.foot.current) return; if (at.press.current) head.current?.focus({ preventScroll: true }); at.press.current = false; setNear(true);
    bring(); at.held.current = held; return () => { at.held.current = null; }; }, [focus, at]);   // eslint-disable-line react-hooks/exhaustive-deps
  return { box, head, near };
}
// WHAT IT SAYS AS IT BRINGS ONE: whose it is, then what it is, why now and what he decides - its words in the chat, over the thing itself
const Words = ({ at, title, why }) => <p ref={at} tabIndex={-1} className="tq-mt-words" data-tq-meta-why=""><b>{title}</b>{why ? `\n${why}` : ""}</p>;
// WHAT HE CAN DO WITH IT, under it: nothing about a task, and no read mark, changes but by his press here or on the card
const Moves = ({ r, move, next, done, onOpen }) => { const mine = move && !r.came; return (mine || onOpen) && <div className="tq-mt-moves" data-tq-meta-moves="">
  {mine && <Button variant="outlined" disabled={move.busy} aria-busy={move.busy} data-tq-meta-move="" onClick={() => move.go()} sx={small}>{label("next", next)}</Button>}
  {mine && done && <Button variant="outlined" disabled={move.busy} data-tq-meta-done="" onClick={() => move.go(true)} sx={small}>{label("close")}</Button>}
  {onOpen && <Box component="button" type="button" onClick={onOpen} sx={{ ...link, fontSize: 12.5 }}>Open the task</Box>}</div>; };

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
function Came({ r, onReopen }) {
  const came = cameOf(r);
  return came && <Typography role="status" data-tq-meta-came={r.came.did} sx={{ fontSize: 12.5, color: DIM, mt: 0.75 }}>{came}{" "}
    {["closed", "read"].includes(r.came.did) && !r.came.undone && <Box component="button" type="button" data-tq-meta-reopen="" onClick={() => onReopen(r)} sx={{ ...link, fontSize: 12.5 }}>Reopen</Box>}</Typography>;
}
// WHAT ONLY INFORMS HIM, brought up as one card (metawalk._put): the short account of it, and under that a line each by what it is, each opening where it stands. It is
// read by his press on it, and by nothing else. More than his screen holds comes folded under its headings, the longest first
function News({ r, active, focus, at, move, onReopen, onOpenTask }) {
  const flip = (set) => (k) => set((o) => { const n = new Set(o); if (!n.delete(k)) n.add(k); return n; }), { box, head } = useBrought(focus, at), by = newsBy(r.news);
  const [open, setOpen] = useState(() => new Set()), [shut, setShut] = useState(() => new Set()), turn = flip(setOpen), fold = flip(setShut);
  useLayoutEffect(() => { let over = box.current.offsetHeight - box.current.parentElement.clientHeight;
    const long = [...box.current.querySelectorAll("[data-tq-meta-lines]")].sort((a, b) => b.offsetHeight - a.offsetHeight).filter((e) => { const fold = over > 0; over -= e.offsetHeight; return fold; });
    if (long.length) setShut(new Set(long.map((e) => e.getAttribute("data-tq-meta-lines")))); }, []);
  return <Box ref={box} component="section" data-tq-meta-news={r.came ? "" : "unread"} aria-label="For you to know" sx={{ mb: 3 }}>
    <Words at={head} title={r.news.length === 1 ? "One thing to know." : `${r.news.length} things to know.`} why={r.why} />
    {by.map(({ under, items }) => <Box key={under} sx={{ mb: 1 }}>
      <Typography component="h2" sx={{ fontSize: 13.5, fontWeight: 600, color: INK, mb: 0.25 }}>
        <Box component="button" type="button" data-tq-meta-under-of={under} aria-expanded={!shut.has(under)} onClick={() => fold(under)} sx={{ ...link, fontWeight: 600, color: "inherit", textDecoration: "none" }}>{under} <Box component="span" sx={{ fontWeight: 400, color: DIM }}>{items.length}</Box> <Box component="span" aria-hidden sx={{ color: FAINT }}>{shut.has(under) ? "\u203a" : "\u2304"}</Box></Box></Typography>
      {!shut.has(under) && <div data-tq-meta-lines={under}>{items.map((c) => <Box key={c.key} sx={{ fontSize: 13.5, color: INK, py: 0.25 }}>
        <Box data-tq-meta-line-of={c.key} sx={{ display: "flex", gap: 1, alignItems: "baseline", minWidth: 0 }}>
          <Box component="button" type="button" data-tq-meta-tell={c.key} aria-expanded={open.has(c.key)} onClick={() => turn(c.key)} sx={{ ...link, ...clip, maxWidth: "60%", flexShrink: 0, textAlign: "left" }}>{c.title}</Box>
          <Typography component="span" title={saidOf(c)} sx={{ fontSize: 12.5, color: DIM, minWidth: 0, ...clip }}>{saidOf(c)}</Typography></Box>
        {open.has(c.key) && <Box sx={{ my: 1 }}><Whole c={c} turn={c.turn} active={active} onDone={() => {}} onOpenTask={onOpenTask} />
          {c.tid && <Box component="button" type="button" onClick={() => onOpenTask(c.tid)} sx={{ ...link, fontSize: 12.5, mt: 0.5 }}>Open the task</Box>}</Box>}</Box>)}</div>}</Box>)}
    <Moves r={r} move={move} next="batch" />
    <Came r={r} onReopen={onReopen} />
  </Box>;
}
// OLD OPEN TASKS GONE THROUGH TOGETHER (metawalk._advise): the advice on each is what his one press does, and each is his to change first - then each says what came of it
// ...what he chooses is kept with the list as he chooses it (metawalk.word), one after another; until that is read back, what he chose here is what stands, in this tab opened anew too (chose).
// His press goes once his choices are there: it does what stood before him, or nothing
function Sweep({ r, focus, at, move, saves, onChose, onWord, onSettle, onReopen, onOpenTask }) {
  const { box, head } = useBrought(focus, at), [mine, setMine] = useState(() => chose(r.id)), [goes, setGoes] = useState(false), sent = useRef(Promise.resolve()), word = adviceOf(r, mine), set = (tid, w) => { onChose(tid, { ...word[tid], ...w }); setMine((x) => { const { was = [], ...at } = x[tid] || word[tid]; return { ...x, [tid]: { ...at, ...w, was: [...was, at] } }; }); }, is = move && !r.came;
  const save = async () => { const ok = await onWord(r, mine); if (ok) setMine((x) => Object.fromEntries(Object.entries(x).filter(([tid, w]) => mine[tid] !== w))); return ok; };          // ...heard and read back, what the list says stands: his, or one chosen since in another tab
  useEffect(() => { if (r.came || !Object.keys(mine).length) return undefined;
    let t = 0, n = 0; const go = () => { sent.current = sent.current.then(async () => { if (t !== null && !await save() && t !== null) t = setTimeout(go, retryIn(++n)); }); };
    go(); return () => { clearTimeout(t); t = null; }; }, [mine, !!r.came]);   // eslint-disable-line react-hooks/exhaustive-deps
  useEffect(() => { keepChose(r.id, r.came ? {} : mine); }, [r.id, mine, !!r.came]);   // eslint-disable-line react-hooks/exhaustive-deps
  // ...ALL HE CHOSE HERE IS THERE FIRST, the choices made while an earlier one was still on its way with it: his press waits for this, and so does his line (send)
  const last = () => (Object.keys(mine).length ? (sent.current = sent.current.then(save)) : sent.current);
  useLayoutEffect(() => { if (!focus || r.came) return undefined; saves.current = last; return () => { if (saves.current === last) saves.current = null; }; });
  const settle = async () => { setGoes(true); await last(); await onSettle(r, word); setGoes(false); };
  const off = !is || move.busy || goes, field = { font: "inherit", fontSize: 12.5, minHeight: 28, padding: "2px 8px", boxSizing: "border-box", borderRadius: 8, border: "1px solid var(--tq-border, #d8d1c5)", background: "transparent", color: "inherit" };
  return <Box ref={box} component="section" data-tq-meta-sweep="" aria-label="Open for a while" sx={{ mb: 3 }}>
    <Words at={head} title={`${r.sweep.length} tasks have been open for a while.`} why={r.why} />
    {r.sweep.map((x) => { const w = word[x.tid], came = r.came?.each?.[x.tid] || r.came;
      return <Box key={x.tid} data-tq-meta-old={x.tid} sx={{ py: 0.75, borderTop: "1px solid var(--tq-border, #e4ddd1)", display: "flex", gap: 1, flexWrap: "wrap", alignItems: "center" }}>
        <Box sx={{ flex: "1 1 260px", minWidth: 0 }}>
          <Box component="button" type="button" title={x.title} onClick={() => onOpenTask(x.tid)} sx={{ ...link, ...clip, fontSize: 13.5, maxWidth: "100%", textAlign: "left" }}>{x.title}</Box>
          <Typography sx={{ fontSize: 12.5, color: DIM }}>{[x.ref, x.who, x.why].filter(Boolean).join(" · ")}</Typography></Box>
        <PickList native name={`What to do with ${x.title}`} value={w.is} disabled={off} onPick={(is) => set(x.tid, { is })}
          options={[{ value: "wanted", label: "Keep it open" }, { value: "over", label: label("close") }, { value: "later", label: label("defer") }]} />
          {w.is === "later" && <input type="date" aria-label={`The day ${x.title} comes back`} value={w.until} disabled={off} onChange={(e) => set(x.tid, { until: e.target.value })} style={field} />}
        {r.came && <Came r={{ id: r.id, came }} onReopen={() => onReopen(r, x.tid)} />}</Box>; })}
    <Button variant="outlined" disabled={off || !wordStands(word)} data-tq-meta-settle="" onClick={settle} sx={{ ...small, mt: 1 }}>{label("approve", "action")}</Button>
    <Moves r={r} move={move} />
  </Box>;
}
function Item({ r, active: shows, focus, at, move, onDid, onReopen, onOpenTask }) {
  const c = r.item, { box, head, near } = useBrought(focus, at), made = madeBy(c);
  return <Box ref={box} component="section" data-tq-meta-item={c.key} aria-label={c.title} sx={{ mb: 3 }}>
    <Words at={head} title={made ? c.who : c.title} why={r.why} />
    {r.note === "new" && <Typography data-tq-meta-note="" sx={{ fontSize: 12.5, color: DIM, mb: 0.75 }}>Something new came since you were shown this. Nothing was closed.</Typography>}
    {near ? <Whole c={c} turn={r.turn} active={shows} onDone={() => onDid(r)} onOpenTask={onOpenTask} /> : <Box sx={{ minHeight: 60 }} />}
    <Moves r={r} move={move} next={c.tid ? undefined : "read"} done={["agentdone", "agent"].includes(c.kind)} onOpen={c.tid ? () => onOpenTask(c.tid) : null} />
    <Came r={r} onReopen={onReopen} />
  </Box>;
}

// ONE DECISION OF HIS HISTORY: whose it is, then its task's own card, wherever it now stands - waiting, pressed, failed, answered in its task. `open`:
// the server still counts it as waiting. Its task is read while something can still come of it and MetaChat is on his screen, never after
function Decision({ d, why, open, active: shows, onSettled, onOpenTask, focus, at, move, onAsks, onSend }) {
  const { box, head, near } = useBrought(focus, at), active = shows && near;
  const [over, setOver] = useState(false), live = active && (open || !over);
  const { list, load, failed } = useConversation(d.tid, live), [read, setRead] = useState(false), changed = useNewest(() => { load(); });
  const card = cardIn(list, d), ask = card ? null : askIn(list, d), trust = d.sort === "trust", land = d.sort === "land", permit = d.sort === "permit";
  const found = !!card || !!ask || (trust && open && !!list?.hold) || (permit && open), past = land && !!card && landedOver(list, card);
  const waits = card ? card.status === "pending" : !!ask?.q.open, settled = settledIn(card, ask, d, open), done = settled && isOver(card, ask, open);
  // ...its card not in the list held, or that list not read: asked again until it is there - or, no longer his, until a list asked for since lacks it
  useEffect(() => { if (!live || found && !failed) return undefined;
    let t = 0, n = 0;
    const go = () => load().then((r) => { if (t === null) return; setRead(r !== null); if (r === null || open) t = setTimeout(go, retryIn(++n)); });
    setRead(false); go(); return () => { clearTimeout(t); t = null; }; }, [live, found, failed, open, load]);
  useEffect(() => { onAsks(d.id, ask?.qs); });       // ...what its card asks, for the box that answers it
  useEffect(() => { if (settled) onSettled(d.id); }, [settled]);   // eslint-disable-line react-hooks/exhaustive-deps
  useEffect(() => { setOver(done || (read && !found && !open)); }, [done, read, found, open]);
  const mine = useRef(null), answer = async (text) => { const why = await onSend(mine.current = lineFor(mine.current, { text, attachments: [], to: d.tid, target: d.target }, lineName)); load(); if (why) throw new Error(why); };
  const draw = (c) => chatCard(c, { tid: d.tid, onChanged: changed, letterOf: slotsOf(c), extra: (n) => (n.type === "reply" ? { closeout: (c.rows || []).find((r) => closeoutOf(r)) || null } : {}) });
  const landing = <LandingCard taskId={d.tid} inChat onChanged={changed} rev={list?.rev || ""} />;
  const said = (w) => <Typography data-tq-meta-over="" sx={{ fontSize: 13.5, color: DIM }}>{w}</Typography>;
  return <Box ref={box} component="section" data-tq-meta-decision={d.id} aria-label={d.title} sx={{ mb: 3 }}>
    <Words at={head} title={d.title} why={why} />
    {past ? said(`${d.what}: the agent asked again after this, so what came of it is in the task.`)
      : card ? <Conversation items={[{ ...card, kind: "card" }]} drawCard={draw} landing={landing} name="Agent" tid={d.tid} onChanged={changed} />
      : permit && open ? said(`${wants(d)}. Allow or refuse it in its task, on the terminal's own screen.`)
      : ask ? <AskedCard qs={ask.qs} onAnswer={waits ? answer : null} />
      : found ? <HeldStart taskId={d.tid} hold={list.hold} onChanged={changed} />
      : failed ? null
      : over ? said(`This no longer waits on you: ${d.what}.`)
      : <CircularProgress size={18} sx={{ my: 2 }} />}
    {failed && live && <NotRead what="This card" onRetry={load} />}
    <Moves r={{}} move={move} onOpen={() => onOpenTask(d.tid)} />
  </Box>;
}

// ...before a word is said here: what needs him, and the one way in
const Hello = ({ head, old, works, begin }) => <div className="tq-mt-hello" data-tq-meta-hello=""><h2>{head.needs || (old ? "MetaChat" : works ? "Your agents are on it" : "All clear")}</h2><p>Ask about any of your work, or say what you want done.</p>{begin}</div>;
// A DECISION HE WENT PAST UNPRESSED is one line where it stood, still waiting, until it is brought up again (rule 10)
const Passed = ({ d, onShow }) => <p className="tq-mt-words" data-tq-meta-down={d.id}>{d.title} still waits for you. <Box component="button" type="button" data-tq-meta-show={d.id} onClick={onShow} sx={{ ...link, fontSize: "inherit" }}>{d.kind === "question" ? label("answer_agent") : "Look"}</Box></p>;

const MID = "max(14px, calc(50% - 380px))";          // the conversation's one narrow column, its room still scrolled from edge to edge
export default function MetaChatView({ onOpenTask, active = true }) {
  const { data, down: lost, missed, late, go, held: read, earlier } = useSnapshot(active), [turned, setTurned] = useState(() => (draft("ask") ? "ask" : null)), asks = useRef({}), boxes = useRef({}), [opened, setOpened] = useState(boxesFor);
  const [step, setStep] = useState(null), [stuck, setStuck] = useState(""), [typed, setTyped] = useState(false), [settled, setSettled] = useState(() => new Set()), [going, setGoing] = useState(""), [slot, host] = useDotsHost(), room = useRef(null);
  const talk = data?.talk || [], last = talk.at(-1)?.id ?? null, came = talk.at(-1)?.came?.did || talk.at(-1)?.state, waits = data?.decisions || [], walk = data?.walk || {}, table = talk.find((r) => r.id === walk.focus && !r.came) || null, now = table?.d || null;
  const [clock, setClock] = useState(() => Date.now()); useEffect(() => { setClock(Date.now()); const t = setInterval(() => setClock(Date.now()), 30000); return () => clearInterval(t); }, [data]);
  const agents = agentsOf(data, clock);
  const foot = useRef(true), place = useRef({ press: { current: false }, held: { current: null }, foot }).current, tried = useRef("");
  // HIS WALK IS THE SERVER'S (metawalk): each step is asked of it, and what stands on his table is the read's - in every tab, and after a restart
  const go1 = useCallback(async (what, id = null, more = {}) => { const mine = { what, id }; setStep(mine); setStuck(""); if (["show", "begin", "move", "settle"].includes(what)) place.press.current = true;
    const why = await api.post("/api/metachat/focus", { do: what, id, ...more }, { timeout: 0 }).then(() => "", (e) => e?.response?.data?.detail || "That did not arrive. Try again.");
    await go(); setStep((s) => (s === mine ? null : s)); if (why && !["on", "did"].includes(what)) { setStuck(why); place.press.current = false; } return !why; }, [go, place]);
  const did = async (id, n = 1) => { if (!await go1("did", id)) setTimeout(() => did(id, n + 1), retryIn(n)); };          // ...said until it is heard
  const show = useCallback((d) => { setTurned(null); go1("show", d.id); }, [go1]);
  const was = useRef(null);       // ...what the page opened on turns no box: the words he left are in the one he left them in
  useEffect(() => { if (!data) return; if (now && was.current !== null) setTurned(null); was.current = now?.id || ""; if (now?.kind === "question") setOpened((o) => (o.some((x) => x.id === now.id) ? o : [...o, now])); }, [now?.id, !data]);   // eslint-disable-line react-hooks/exhaustive-deps
  // ...said to the server beside his steps, and heard by the read its write brings
  const tell = useCallback((id, what, more) => api.post("/api/metachat/focus", { do: what, id, ...more }, { timeout: 0 }).then(() => true, () => false), []);
  // THE NEXT THING COMES BY ITSELF once his press is through with the one before it - never over words he is typing, and once a read, so a rail with nothing to bring is not asked again
  const rest = active && walk.on && walk.ready && !typed && !going && !step && !data.busy, comes = useAsked(useCallback(() => go1("on"), [go1]), rest);
  useEffect(() => { if (rest && tried.current !== data.rev) { tried.current = data.rev; comes(); } }, [rest, data?.rev, comes]);   // eslint-disable-line react-hooks/exhaustive-deps
  const settle = useCallback((id) => setSettled((s) => (s.has(id) ? s : new Set(s).add(id))), []), asked = useCallback((id, qs) => { asks.current[id] = qs; }, []);
  // POSTED UNDER ITS OWN NAME: the server holds one line of that name, so one with no answer is there once its row is read, and sent again is still the one. -> why it is not
  const got = (id, rows = talk) => !!id && rows.some((r) => r.line === id);
  const saving = useRef(null), send = async (line) => {
    setGoing(line.line_id); await saving.current?.();          // ...what he chose on a list is there before his yes to it
    const why = await api.post("/api/metachat/turn", line, { timeout: 0 }).then(() => "", (e) => (e?.response?.status < 500 && e.response.data?.detail) || "This did not arrive, as far as is known. Sent again, it goes once.");
    await go(); setGoing(""); return got(line.line_id, read.current?.talk) ? "" : why;
  };
  const press = async (r, body) => { setGoing(r.line); await api.post(`/api/metachat/line/${r.line}`, body, { timeout: 0 }).catch(() => {}); await go(); setGoing(""); };      // ...what came of it is on its row
  const reply = !!data?.busy || !!going || ["begin", "move", "settle"].includes(step?.what) || step?.what === "on" && !table, begins = !!data && !step && (walk.on ? !table && (walk.ready ? typed && !going : waits.length > 0 || !!walk.left) : !!walk.ready);          // ...held by words he has not sent, the next is his to bring
  const down = () => { const e = room.current; if (e) e.scrollTop = e.scrollHeight; }, first = useRef(true);
  // ...what is said comes into view as it is said, and what came of it under it, unless he has scrolled away or it is news while a card of his stands there; and the page opens on its newest words
  useEffect(() => { if (going) down(); }, [going]);   // eslint-disable-line react-hooks/exhaustive-deps
  useEffect(() => { if (last && (first.current || foot.current && (!table || talk.slice(-2).some((r) => r.role === "user")))) { down(); first.current = false; } }, [last, came]);   // eslint-disable-line react-hooks/exhaustive-deps
  const tall = useRef(0), older = () => { tall.current = room.current.scrollHeight; earlier(); };           // ...what is older comes in above, and what he looks at stays where it is
  useLayoutEffect(() => { const e = room.current; if (tall.current) { e.scrollTop += e.scrollHeight - tall.current; tall.current = 0; } }, [data?.since]);
  // A LONG TEXT NEVER MOVES THE CHAT: as his box grows, all that stands on it goes up over the chat's end with it, and the chat keeps its height
  const stand = useRef(null); useLayoutEffect(() => { if (!window.CSS?.supports?.("field-sizing", "content")) return undefined;
    const e = stand.current, o = new ResizeObserver(() => { const b = [...e.querySelectorAll(".tq-aui-composer")].find((x) => x.offsetHeight); e.style.marginTop = `${Math.min(0, BOX_REST - (b?.getBoundingClientRect().height || 0))}px`; });
    o.observe(e); return () => o.disconnect(); }, []);
  // ...and stays at its foot, or with the card just brought there, as the row over his box opens and folds
  useEffect(() => { const o = new ResizeObserver(() => { if (!place.held.current?.() && foot.current) down(); }); o.observe(room.current); return () => o.disconnect(); }, []);
  const box = turned ?? (boxFor(now, waits, draft)?.id || "");
  const moves = (r) => (walk.on && r.id === table?.id ? { busy: !!going || step?.id === r.id, go: (done) => go1("move", r.id, done === true ? { done } : {}) } : null);
  const stands = () => (walk.on && table ? { at: table.id, ...(table.sweep ? { word: adviceOf(table, chose(table.id)) } : {}) } : {});          // ...what is before him as he presses Enter
  const draw = (x) => (x.rows ? <Conversation key={x.rows[0].id} items={x.rows} name="MetaChat" tid={null} onChanged={go} />
        : x.under ? <Under key={`${x.under.id}:under`} r={x.under} busy={!!going} onPress={press} onOpenTask={onOpenTask} />
        : x.shown.news ? <News key={x.shown.id} r={x.shown} active={active} focus={x.shown.id === table?.id} at={place} move={moves(x.shown)} onReopen={(r) => go1("reopen", r.id)} onOpenTask={onOpenTask} />
        : x.shown.sweep ? <Sweep key={x.shown.id} r={x.shown} saves={saving} focus={x.shown.id === table?.id} at={place} move={moves(x.shown)} onChose={(tid, w) => Object.values(boxes.current).forEach((b) => b.chose(x.shown.id, tid, w))} onWord={(r, word) => tell(r.id, "word", { word }).then(async (ok) => ok && (await go(), true))} onSettle={(r, word) => go1("settle", r.id, { word })} onReopen={(r, tid) => go1("reopen", r.id, { tid })} onOpenTask={onOpenTask} />
        : x.shown.item ? <Item key={x.shown.id} r={x.shown} active={active} focus={x.shown.id === table?.id} at={place} move={moves(x.shown)} onDid={(r) => did(r.id)} onReopen={(r) => go1("reopen", r.id)} onOpenTask={onOpenTask} />
        : isDown(x.shown, table?.id, waits, settled) ? <Passed key={x.shown.d.id} d={x.shown.d} onShow={() => show(x.shown.d)} />
        : <Decision key={x.shown.d.id} d={x.shown.d} why={x.shown.why} open={waits.some((w) => w.id === x.shown.d.id)} active={active} focus={x.shown.id === table?.id} at={place} move={moves(x.shown)} onSettled={settle} onOpenTask={onOpenTask} onAsks={asked} onSend={send} />);
  const head = headline(data || {}, late), start = begins && <Button variant="outlined" data-tq-meta-begin="" onClick={() => go1(walk.on && walk.ready ? "on" : "begin")} sx={small}>{label("walk")}</Button>;
  return <Box data-tq-metachat="" className="tq-mt" sx={{ mx: { xs: -1.5, md: -1.75 }, my: { xs: -1.5, md: -2.25 } }}>
    <h1 className="tq-mt-sr" aria-live="polite" data-tq-meta-head="">{!data ? (late ? head.rest : "Reading what is waiting…") : [head.needs, head.rest].filter(Boolean).join(" ")}</h1>
    <div className="tq-mt-chat">
    <Box ref={room} className="tq-aui-chat tq-mt-room" data-tq-meta-history="" onScroll={(e) => { const b = e.currentTarget; foot.current = b.scrollHeight - b.scrollTop - b.clientHeight < 60; }}
      sx={{ "--tq-vp-top": "24px", flex: 1, minHeight: 0, overflowY: "auto", py: 3, px: MID, containerType: "inline-size", containerName: "tq-chat" }}>
      {!!data && !talk.length && !going && !step && <Hello head={head} old={late || missed} works={agents.work.length} begin={start} />}
      {!!data?.earlier && <Box component="button" type="button" data-tq-meta-earlier="" onClick={older} sx={{ ...link, fontSize: 12.5, display: "block", mx: "auto", mb: 3 }}>Show earlier</Box>}
      {laid(talk).map(draw)}
      {start && talk.length > 0 && <div style={{ marginBottom: 24 }}>{head.needs && !table && <p className="tq-mt-words">{head.needs}</p>}{start}</div>}
      {(missed || late) && <div className="tq-mt-end">
        {late && <span>{head.rest}</span>}{missed && <NotRead what={lost ? "What is waiting" : "Some of what is waiting"} onRetry={go} />}</div>}
      {walk.on && !table && !walk.ready && !waits.length && !step && <Typography data-tq-meta-end="" sx={{ fontSize: 13.5, color: DIM, mb: 3 }}>{walk.left ? "That is everything new. What you left open is still in your inbox." : "That is everything for now."}</Typography>}
      {reply && <Transient slot={slot}><div className="tq-aui-thinking"><PendingReply /></div></Transient>}
    </Box>
    <Box ref={stand} className="tq-mt-foot" sx={{ px: MID }}>{host}
      {stuck && <Typography role="alert" data-tq-meta-stuck="" sx={{ fontSize: 12.5, color: ALERT_INK, mb: 0.5 }}>{stuck}</Typography>}
      {[{ id: "" }, { id: "ask", ask: true }, ...opened.map((d) => ({ id: d.id, to: d }))].map((x) => <Composer key={x.id} {...x} stands={stands} on={box === x.id} open={waits.some((w) => w.id === x.id)}
        waits={now?.kind === "question" && waits.some((w) => w.id === now.id)} qs={asks.current[x.id]} busy={!!going} going={going} got={got} onSend={send} onTurn={setTurned} onShow={() => (x.to ? show(x.to) : setTurned(x.id))} onClear={() => setTurned((b) => (b === "" ? null : b))} onTyped={setTyped} hold={boxes} />)}
    </Box>
    </div>
    <Agents rows={agents.work} done={agents.done} />
  </Box>;
}
