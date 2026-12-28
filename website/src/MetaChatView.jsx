// METACHAT: EVERY DECISION THAT WAITS ON HIM IN ONE CONVERSATION, HIS AGENTS FOLDED INTO ONE LINE OVER IT (docs/design/metachat-stage-1.md). This stage draws no
// model's word: the threads and the waiting line are one read of Taskuary's records (GET /api/metachat), so an approval stands here with
// every AI switched off. Show brings the task's own card - the component and the routes its task draws (chatCard.jsx), on the one copy of that
// task's chat (chatStore) - so a press here is the press there, once, and both say what came of it. Nothing is on the table until he asks for it.
import React, { useCallback, useEffect, useRef, useState } from "react";
import { Box, Button, CircularProgress, TextField, Typography, useMediaQuery } from "@mui/material";
import api from "./api";
import { sayLine } from "./answerAgent.js";
import { Conversation, useConversation } from "./GeneralWorkspace.jsx";
import HeldStart from "./HeldStart.jsx";
import LandingCard from "./LandingCard.jsx";
import { AskedCard } from "./ReviewDecision.jsx";
import { label } from "./buttons.js";
import { useCapabilities } from "./capabilities.js";
import { chatCard } from "./chatCard.jsx";
import { closeoutOf } from "./reviewProposal.js";
import { onLive } from "./live.js";
import { askIn, cardIn, firstOf, headline, isOver, landedOver, nextOf, retryIn, settledIn, showIn, slotsOf, threadsOf, wants } from "./metachat.js";
import { useNewest } from "./newest.js";
import { withPicks } from "./questionsCard.js";
import { latest } from "./singleFlight.js";
import { Track } from "./SwarmStrip.jsx";
import { plural } from "./timeWords.js";
import { keepUnsent, unsent } from "./unsent.js";
import { ALERT_INK, DIM, FAINT, INK } from "./theme.jsx";
import "./metaThreads.css";

const link = { border: 0, p: 0, bgcolor: "transparent", font: "inherit", color: "var(--tq-link, #41525f)", cursor: "pointer", textDecoration: "underline", textUnderlineOffset: "2px", whiteSpace: "nowrap" };
const small = { fontSize: 12.5, minHeight: 32, textTransform: "none", flexShrink: 0 };
const clip = { overflow: "hidden", textOverflow: "ellipsis", whiteSpace: "nowrap" };

// a read asked again after it failed, until it lands (metachat.retryIn): `ask` answers false for one that could not be read
function useAsked(ask, on) {
  const [fails, setFails] = useState(0);
  const go = useCallback(() => ask().then((r) => setFails((n) => (r === false ? n + 1 : 0))), [ask]);
  useEffect(() => { if (!fails || !on) return undefined; const t = setTimeout(go, retryIn(fails)); return () => clearTimeout(t); }, [fails, on, go]);
  return { fails, go };
}
const NotRead = ({ what, onRetry }) => <Typography role="alert" data-tq-meta-unread="" sx={{ fontSize: 12.5, color: ALERT_INK }}>{what} could not be read. Trying again.{" "}
  <Box component="button" type="button" onClick={onRetry} sx={{ ...link, fontSize: 12.5 }}>{label("try_again")}</Box></Typography>;

// the one read, and read again as anything is written (live.js) - one at a time; unchanged, the server answers with its name alone. `rows`: the agents
// with their last hour as well, asked for only while he has them open - and a read asked for before he opened or folded them is not the one held
const READS = new Map();
function useSnapshot(active, rows) {
  const [data, setData] = useState(null), held = useRef(null), want = useRef(rows); want.current = rows;
  const read = useCallback(() => latest(READS, `metachat:${rows}`, () => api.get("/api/metachat", { params: { rev: held.current?.rev || "", ...(rows ? { rows } : {}) } }))
    .then(({ data: d }) => { if (d?.rev && !d.same && want.current === rows) { held.current = d; setData(d); } return true; }, () => false), [rows]);
  const { fails, go } = useAsked(read, active);
  useEffect(() => { if (!active) return undefined; go();
    // ...a step an agent takes is pushed as its output (run-tail), many a second at a busy desk: its mark can wait a moment
    const off = [onLive(["feed-changed", "task-changed"], go, { wait: 300, max: 1200 }), onLive("run-tail", go, { wait: 2000, max: 4000 })]; return () => off.forEach((f) => f()); }, [active, go]);
  return { data, fails, go };
}

// HIS OWN WORDS UNDER ONE DECISION: to that task's agent and no other, as the answer to that question and no later one (`target`), or as his Reply to that
// card as he saw it (`d.reply`), by the road its own box takes. Kept by the decision until they are taken (unsent.js): a slow send or an answer given in the task loses none
function OwnWords({ d, qs, waits, waiting, onSent }) {
  const caps = useCapabilities(), key = `meta:${d.id}`, [text, setText] = useState(() => unsent(key)), [busy, setBusy] = useState(false), [err, setErr] = useState("");
  const reply = d.kind !== "question", [open, setOpen] = useState(!reply || !!text), to = useRef(null);
  // ...the card he read as he began to write: one changed since refuses his words, and only then is the new one what he answers
  if (reply && open && !to.current) to.current = d.reply;
  const type = (v) => { setText(v); keepUnsent(key, v); };
  const send = async () => {
    const said = text.trim(); if (!said || busy || !waits) return;
    setBusy(true); setErr("");
    // ...with the picks he made on its card, as the task's box sends one
    const { text: w, taken } = withPicks(qs, said);
    try { await sayLine(d.tid, reply ? { text: w, forward: to.current } : { text: w, target: d.target }); taken(); if (unsent(key).trim() === said) type(""); }
    catch (e) { to.current = null; setErr(e?.response?.data?.detail || "Your answer did not reach the agent - it is still here."); }
    setBusy(false); onSent();
  };
  if (!waits && !text.trim()) return null;
  if (!open) return <Button onClick={() => setOpen(true)} data-tq-meta-reply="" sx={small}>{label("meta_reply")}</Button>;
  return <Box sx={{ mt: 1 }}>
    {reply && waits && <Typography sx={{ fontSize: 12.5, color: DIM, mb: 0.75 }}>{d.state === "failed" ? "This goes to its agent." : "This sets the card aside. The agent hears you and can raise a new one."}</Typography>}
    <Box sx={{ display: "flex", gap: 1, alignItems: "flex-end" }}>
      <TextField fullWidth autoFocus={reply && !text} multiline maxRows={5} size="small" value={text} onChange={(e) => type(e.target.value)} placeholder={reply ? `Reply to ${d.title}` : `Answer ${d.ref} in your own words`}
        onKeyDown={(e) => { if (e.key === "Enter" && !e.shiftKey && !e.nativeEvent?.isComposing) { e.preventDefault(); send(); } }}
        inputProps={{ "aria-label": `Your ${reply ? "reply" : "answer"} to ${d.title}`, "data-tq-meta-words": "" }} sx={{ "& .MuiInputBase-root": { fontSize: 13.5 } }} />
      <Button variant="contained" disableElevation disabled={busy || !waits || !text.trim()} onClick={send} sx={small}>{label(reply ? "meta_reply" : "answer_agent", busy ? "busy" : "send")}</Button>
    </Box>
    {/* ...kept and not yet heard: said, as that task's own box says it, never gone from sight */}
    {waiting.map((x) => <Typography key={x.id} data-tq-meta-kept="" sx={{ fontSize: 12.5, color: DIM, mt: 0.5 }}>
      {caps.ai === false ? "No AI is connected yet, so your words wait for one" : "Your words wait for the agent"}: “{x.text}”</Typography>)}
    {!waits && !busy && !err && <Typography data-tq-meta-unsent="" sx={{ fontSize: 12.5, color: DIM, mt: 0.5 }}>This {reply ? "card" : "question"} no longer waits. These words were not sent.</Typography>}
    {err && <Typography role="alert" sx={{ fontSize: 12.5, color: ALERT_INK, mt: 0.5 }}>{err}</Typography>}
  </Box>;
}

// ONE DECISION OF HIS HISTORY: whose it is, then its task's own card, wherever it now stands - waiting, pressed, failed, answered in its task. `open`:
// the server still counts it as waiting. Its task is read while something can still come of it and MetaChat is on his screen, never after
function Decision({ d, open, active, onOpenTask, focus }) {
  const [over, setOver] = useState(false), live = active && (open || !over);
  const { list, load, failed } = useConversation(d.tid, live), [read, setRead] = useState(false), changed = useNewest(() => { load(); });
  const card = cardIn(list, d), ask = card ? null : askIn(list, d), trust = d.sort === "trust", land = d.sort === "land", permit = d.sort === "permit";
  const found = !!card || !!ask || (trust && open && !!list?.hold) || (permit && open), past = land && !!card && landedOver(list, card);
  const waits = card ? card.status === "pending" : !!ask?.q.open, done = settledIn(card, ask, d, open) && isOver(card, ask, open);
  // ...its card not in the list held, or that list not read: asked again until it is there - or, no longer his, until a list asked for since lacks it
  useEffect(() => { if (!live || found && !failed) return undefined;
    let t = 0, n = 0;
    const go = () => load().then((r) => { if (t === null) return; setRead(r !== null); if (r === null || open) t = setTimeout(go, retryIn(++n)); });
    setRead(false); go(); return () => { clearTimeout(t); t = null; }; }, [live, found, failed, open, load]);
  useEffect(() => { setOver(done || (read && !found && !open)); }, [done, read, found, open]);
  const head = useRef(null), box = useRef(null), at = useRef(null);
  // ...his press of Show put it here: the keyboard stands on it, once, and the card is brought into view - whole where it fits, else from its head
  const bring = () => { const b = box.current, room = b.parentElement, top = b.offsetTop - room.offsetTop, tall = b.offsetHeight + 16;
    room.scrollTop = tall > room.clientHeight ? top - 8 : top + tall - room.clientHeight; at.current = room.scrollTop; };
  useEffect(() => { if (focus) { head.current?.focus({ preventScroll: true }); bring(); } }, [focus]);
  // ...and once more as its card is in, unless he has gone elsewhere meanwhile
  useEffect(() => { if (focus && found && document.activeElement === head.current && box.current.parentElement.scrollTop === at.current) bring(); }, [found]);   // eslint-disable-line react-hooks/exhaustive-deps
  const answer = async (text) => { try { await sayLine(d.tid, { text, target: d.target }); } finally { load(); } };
  const draw = (c) => chatCard(c, { tid: d.tid, onChanged: changed, letterOf: slotsOf(c), extra: (n) => (n.type === "reply" ? { closeout: (c.rows || []).find((r) => closeoutOf(r)) || null } : {}) });
  const landing = <LandingCard taskId={d.tid} inChat onChanged={changed} rev={list?.rev || ""} />;
  const said = (w) => <Typography data-tq-meta-over="" sx={{ fontSize: 13.5, color: DIM }}>{w}</Typography>;
  return <Box ref={box} component="section" data-tq-meta-decision={d.id} aria-label={d.title} sx={{ mb: 3 }}>
    <Box ref={head} tabIndex={-1} sx={{ display: "flex", alignItems: "baseline", gap: 1, mb: 0.75, outline: "none" }}>
      <Typography component="h2" sx={{ fontSize: 13.5, fontWeight: 600, color: INK, minWidth: 0, ...clip }}>{d.title}</Typography>
      <Typography sx={{ fontSize: 12.5, color: FAINT, flexShrink: 0 }}>{d.ref}</Typography>
      <Box component="button" type="button" onClick={() => onOpenTask(d.tid)} sx={{ ...link, fontSize: 12.5 }}>Open the task</Box>
    </Box>
    {past ? said(`${d.what}: the agent asked again after this, so what came of it is in the task.`)
      : card ? <Conversation items={[{ ...card, kind: "card" }]} drawCard={draw} landing={landing} name="Agent" tid={d.tid} onChanged={changed} />
      : permit && open ? said(`${wants(d)}. Allow or refuse it in its task, on the terminal's own screen.`)
      : ask ? <AskedCard qs={ask.qs} onAnswer={waits ? answer : null} />
      : found ? <HeldStart taskId={d.tid} hold={list.hold} onChanged={changed} />
      : failed ? null
      : over ? said(`This no longer waits on you: ${d.what}.`)
      : <CircularProgress size={18} sx={{ my: 2 }} />}
    {failed && live && <NotRead what="This card" onRetry={load} />}
    {(d.kind === "question" || d.reply && card) && <OwnWords d={d} qs={ask?.qs} waits={d.reply ? open && (waits || d.state === "failed") : waits} waiting={(list?.pending || []).filter((x) => x.kind === "line" || x.kind === "prompt")} onSent={load} />}
  </Box>;
}

// A PRESS IS FOR WHAT STOOD UNDER HIS FINGER AS IT WENT DOWN: a row, or the line, may move to another task before it comes up
function usePressed(d, go) {
  const down = useRef(null);
  return { onPointerDown: () => { down.current = d; }, onPointerLeave: () => { down.current = null; }, onClick: () => { const at = down.current || d; down.current = null; go(at); } };
}
function ShowButton({ d, onShow }) {
  return <button type="button" className="tq-mt-show" data-tq-meta-show={d.id} aria-label={`Show ${wants(d)}`} {...usePressed(d, onShow)}>Show</button>;
}
function Thread({ t, here, onPick }) {
  return <button type="button" className="tq-mt-row" data-state={t.state} data-tq-meta-thread={t.tid} aria-current={here || undefined} aria-label={`${t.title}. ${t.said}: ${t.doing}. ${t.wait ? "Show it" : "Open the task"}`} {...usePressed(t, onPick)}>
    <span className="tq-mt-name" title={t.title}>{t.title}</span><Track lane={t} /><span className="tq-mt-does" title={t.doing}>{t.doing}</span></button>;
}
// WHAT IS GOING ON, IN ONE LINE. Opened, a thread for each agent over the last hour (metachat.threadsOf), on a clock that moves by itself
function Now({ data, tid, active, open, onOpen, onShow, onOpenTask, children }) {
  const phone = useMediaQuery("(max-width:720px)"), [all, setAll] = useState(false), [now, setNow] = useState(() => Date.now() / 1000);
  useEffect(() => { if (!active || !open) return undefined; setNow(Date.now() / 1000); const t = setInterval(() => setNow(Date.now() / 1000), 10000); return () => clearInterval(t); }, [active, open, data]);
  const threads = open ? threadsOf(data, now) : [], first = firstOf(threads, phone, tid), more = threads.length - first.length, { needs, rest } = headline(data || {});
  return <section className="tq-mt" data-tq-meta-now="" aria-label="What your agents are doing"><div className="tq-mt-wrap">
    <h1><button type="button" className="tq-mt-head" data-tq-meta-fold="" aria-expanded={open} onClick={onOpen}>
      <span aria-live="polite" data-tq-meta-head="">{!data ? "Reading what is waiting…" : <>{needs && <b>{needs}</b>}{needs && rest && " "}{rest}</>}</span><i aria-hidden /></button></h1>
    {children}
    {!!threads.length && <div className="tq-mt-rows">{(all ? threads : first).map((t) => <Thread key={t.tid} t={t} here={t.tid === tid} onPick={(x) => (x.wait ? onShow(x.wait) : onOpenTask(x.tid))} />)}</div>}
    {more > 0 && <button type="button" className="tq-mt-more" data-tq-meta-more="" aria-expanded={all} onClick={() => setAll((a) => !a)}>{all ? "Show less" : `Show ${plural(more, first.length ? "other" : "agent")}`}</button>}
    {open && !!data?.agents && !threads.length && <p className="tq-mt-none">No agent has worked in the last hour.</p>}
    {!!threads.length && <div className="tq-mt-axis" aria-hidden><span>an hour ago</span><span>now</span></div>}
  </div></section>;
}

const MID = "max(14px, calc(50% - 380px))";          // the conversation's one narrow column, its room still scrolled from edge to edge
export default function MetaChatView({ onOpenTask, active = true }) {
  const [open, setOpen] = useState(false), { data, fails, go } = useSnapshot(active, open);
  const [history, setHistory] = useState([]), [focus, setFocus] = useState(null);
  const show = (d) => { setHistory((h) => showIn(h, d)); setFocus({ id: d.id, tid: d.tid }); };
  const waits = data?.decisions || [], next = nextOf(waits, history);
  return <Box data-tq-metachat="" sx={{ mx: { xs: -1.5, md: -1.75 }, my: { xs: -1.5, md: -2.25 }, display: "flex", flexDirection: "column", height: { xs: "calc(100dvh - 68px)", md: "calc(100dvh - 68px)" }, minHeight: 320 }}>
    <Now data={data} tid={focus?.tid} active={active} open={open} onOpen={() => setOpen((o) => !o)} onShow={show} onOpenTask={onOpenTask}>{!!fails && <NotRead what="What is waiting" onRetry={go} />}</Now>
    <Box className="tq-aui-chat" data-tq-meta-history="" sx={{ "--tq-vp-top": "16px", flex: 1, minHeight: 0, overflowY: "auto", py: 3, px: MID, containerType: "inline-size", containerName: "tq-chat" }}>
      {!history.length && !!data && <Typography sx={{ fontSize: 13.5, color: FAINT }}>{waits.length ? "Press Show to bring up what waits. Its result stays here." : "Approvals and questions from every agent come here."}</Typography>}
      {history.map((d) => { const now = waits.find((x) => x.id === d.id);
        return <Decision key={d.id} d={now || d} open={!!now} active={active} focus={focus?.id === d.id ? focus : null} onOpenTask={onOpenTask} />; })}
    </Box>
    <Box data-tq-meta-line="" aria-live="polite" sx={{ flexShrink: 0, px: MID, pt: 0.75, pb: 2 }}>
      <div className="tq-mt-next">{next && <><i aria-hidden /><span title={`${next.title}: ${wants(next)}`}>{next.title}: {wants(next)}</span><ShowButton d={next} onShow={show} /></>}</div>
    </Box>
  </Box>;
}
