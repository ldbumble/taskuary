// METACHAT: EVERY AGENT AT A GLANCE, AND EVERY DECISION THAT WAITS ON HIM, IN ONE PLACE (docs/design/metachat-stage-1.md). This stage draws no
// model's word: the overview, the waiting line and Show all are one read of Taskuary's records (GET /api/metachat), so an approval stands here with
// every AI switched off. Show brings the task's own card - the component and the routes its task draws (chatCard.jsx), on the one copy of that
// task's chat (chatStore) - so a press here is the press there, once, and both say what came of it. Nothing is on the table until he asks for it.
import React, { useCallback, useEffect, useRef, useState } from "react";
import { Box, Button, CircularProgress, TextField, Typography } from "@mui/material";
import api from "./api";
import { answerAgent, sayLine } from "./answerAgent.js";
import { AgentAsks, Conversation, useConversation } from "./GeneralWorkspace.jsx";
import HeldStart from "./HeldStart.jsx";
import LandingCard from "./LandingCard.jsx";
import { AskedCard } from "./ReviewDecision.jsx";
import { label } from "./buttons.js";
import { useCapabilities } from "./capabilities.js";
import { chatCard } from "./chatCard.jsx";
import { closeoutOf } from "./reviewProposal.js";
import { onLive } from "./live.js";
import { askIn, cardIn, countsLine, isDown, isOver, keepWords, landedOver, retryIn, settledIn, showIn, slotsOf, waitingOf, wants, wordsFor, wordsTaken } from "./metachat.js";
import { useNewest } from "./newest.js";
import { withPicks } from "./questionsCard.js";
import { latest } from "./singleFlight.js";
import { ago } from "./timeWords.js";
import { ALERT_INK, BORDER, DIM, FAINT, INK, PANEL } from "./theme.jsx";

const link = { border: 0, p: 0, bgcolor: "transparent", font: "inherit", color: "var(--tq-link, #41525f)", cursor: "pointer", textDecoration: "underline", textUnderlineOffset: "2px", whiteSpace: "nowrap" };
const small = { fontSize: 12.5, minHeight: 32, textTransform: "none", flexShrink: 0 };
const clip = { overflow: "hidden", textOverflow: "ellipsis", whiteSpace: "nowrap" };
const since = (s) => (s ? ago(s * 1000) : "");

// a read asked again after it failed, until it lands (metachat.retryIn): `ask` answers false for one that could not be read
function useAsked(ask, on) {
  const [fails, setFails] = useState(0), [ok, setOk] = useState(false);
  const go = useCallback(() => ask().then((r) => { const bad = r === false; setFails((n) => (bad ? n + 1 : 0)); setOk(!bad); return !bad; }), [ask]);
  useEffect(() => { if (!fails || !on) return undefined; const t = setTimeout(go, retryIn(fails)); return () => clearTimeout(t); }, [fails, on, go]);
  return { fails, ok, go };
}
const NotRead = ({ what, onRetry }) => <Typography role="alert" data-tq-meta-unread="" sx={{ fontSize: 12.5, color: ALERT_INK }}>{what} could not be read. Trying again.{" "}
  <Box component="button" type="button" onClick={onRetry} sx={{ ...link, fontSize: 12.5 }}>{label("try_again")}</Box></Typography>;

// the one read, and read again as anything is written (live.js) - one at a time; unchanged, the server answers with its name alone
const READS = new Map();
function useSnapshot(active) {
  const [data, setData] = useState(null), held = useRef(null);
  const read = useCallback(() => latest(READS, "metachat", () => api.get("/api/metachat", { params: { rev: held.current?.rev || "" } }))
    .then(({ data: d }) => { if (d?.rev && !d.same) { held.current = d; setData(d); } return true; }, () => false), []);
  const { fails, go } = useAsked(read, active);
  useEffect(() => { if (!active) return undefined; go(); return onLive(["feed-changed", "task-changed"], go, { wait: 300, max: 1200 }); }, [active, go]);
  return { data, fails, go };
}

// HIS OWN WORDS FOR THE QUESTION ON THE TABLE: to that task's agent and no other, for that question and no later one (`target`), by the road its own box
// takes. Kept by the decision until they are taken (metachat.keepWords): another decision shown, a slow send or an answer given in the task loses none
function OwnWords({ d, qs, waits, waiting, onSent }) {
  const caps = useCapabilities(), [text, setText] = useState(() => wordsFor(d.id)), [busy, setBusy] = useState(false), [err, setErr] = useState(""), line = useRef(null);
  const type = (v) => { setText(v); keepWords(d.id, v); line.current = null; };
  const send = async () => {
    const said = text.trim(); if (!said || busy || !waits) return;
    setBusy(true); setErr("");
    // ...with the picks he made on its card, and the page's own name for the line, as the task's box sends one: the same again if it did not go
    line.current ||= { text: withPicks(qs, said), line_id: `m${Date.now().toString(36)}${Math.random().toString(36).slice(2, 8)}` };
    try { await sayLine(d.tid, line.current.text, { line_id: line.current.line_id, target: d.target }); setText(wordsTaken(d.id, said)); line.current = null; }
    catch (e) { setErr(e?.response?.data?.detail || "Your answer did not reach the agent - it is still here."); }
    setBusy(false); onSent();
  };
  if (!waits && !text.trim()) return null;
  return <Box sx={{ mt: 1 }}>
    <Box sx={{ display: "flex", gap: 1, alignItems: "flex-end" }}>
      <TextField fullWidth multiline maxRows={5} size="small" value={text} onChange={(e) => type(e.target.value)} placeholder={`Answer ${d.ref} in your own words`}
        onKeyDown={(e) => { if (e.key === "Enter" && !e.shiftKey && !e.nativeEvent?.isComposing) { e.preventDefault(); send(); } }}
        inputProps={{ "aria-label": `Your answer to ${d.title}`, "data-tq-meta-words": "" }} sx={{ "& .MuiInputBase-root": { fontSize: 13.5 } }} />
      <Button variant="contained" disableElevation disabled={busy || !waits || !text.trim()} onClick={send} sx={small}>{label("answer_agent", busy ? "busy" : "send")}</Button>
    </Box>
    {/* ...kept and not yet heard: said, as that task's own box says it, never gone from sight */}
    {waiting.map((x) => <Typography key={x.id} data-tq-meta-kept="" sx={{ fontSize: 12.5, color: DIM, mt: 0.5 }}>
      {caps.ai === false ? "No AI is connected yet, so your answer waits for one" : "Your answer waits for the agent"}: “{x.text}”</Typography>)}
    {!waits && !busy && !err && <Typography data-tq-meta-unsent="" sx={{ fontSize: 12.5, color: DIM, mt: 0.5 }}>This question no longer waits. These words were not sent.</Typography>}
    {err && <Typography role="alert" sx={{ fontSize: 12.5, color: ALERT_INK, mt: 0.5 }}>{err}</Typography>}
  </Box>;
}

// ONE DECISION OF HIS HISTORY: whose it is, then its task's own card, wherever it now stands - waiting, pressed, failed, answered in its task. `open`:
// the server still counts it as waiting. Its task is read while something can still come of it and MetaChat is on his screen, never after
function Decision({ d, open, active, onSettled, onOpenTask, focus }) {
  const [over, setOver] = useState(false), live = active && (open || !over);
  const { list, load } = useConversation(d.tid, live), changed = useNewest(() => { load(); });
  const card = cardIn(list, d), ask = card ? null : askIn(list, d), trust = d.sort === "trust", land = d.sort === "land";
  const found = !!card || !!ask || (trust && open && !!list?.hold), past = land && !!card && landedOver(list, card);
  const waits = card ? card.status === "pending" : !!ask?.q.open, settled = settledIn(card, ask, d, open), done = settled && isOver(card, ask);
  // ...its card not in the list held: read until a list asked for since says so - only then does it say that it waits no more
  const { fails, ok, go } = useAsked(useCallback(() => load().then((r) => r !== null), [load]), live && !found);
  useEffect(() => { if (live && !found) go(); }, [live, found, open, go]);
  useEffect(() => { if (settled) onSettled(d.id); }, [settled]);   // eslint-disable-line react-hooks/exhaustive-deps
  useEffect(() => { setOver(done || (ok && !found && !open)); }, [done, ok, found, open]);
  const head = useRef(null), box = useRef(null), at = useRef(null);
  // ...his press of Show put it here: the keyboard stands on it, once, and the card is brought into view - whole where it fits, else from its head
  const bring = () => { const b = box.current, room = b.parentElement, top = b.offsetTop - room.offsetTop, tall = b.offsetHeight + 16;
    room.scrollTop = tall > room.clientHeight ? top - 8 : top + tall - room.clientHeight; at.current = room.scrollTop; };
  useEffect(() => { if (focus) { head.current?.focus({ preventScroll: true }); bring(); } }, [focus]);
  // ...and once more as its card is in, unless he has gone elsewhere meanwhile
  useEffect(() => { if (focus && found && document.activeElement === head.current && box.current.parentElement.scrollTop === at.current) bring(); }, [found]);   // eslint-disable-line react-hooks/exhaustive-deps
  const answer = async (text) => { try { await answerAgent(d.tid, ask.live || ask.q, text, { sid: list.chat?.session?.sid, coding: d.coding }, d.target); } finally { load(); } };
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
      : ask ? (ask.turn ? <AskedCard qs={ask.qs} onAnswer={waits ? answer : null} /> : <AgentAsks asking={ask.live} name="Agent" onAnswer={answer} />)
      : found ? <HeldStart taskId={d.tid} hold={list.hold} onChanged={changed} />
      : fails ? <NotRead what="This card" onRetry={go} />
      : over ? said(`This no longer waits on you: ${d.what}.`)
      : <CircularProgress size={18} sx={{ my: 2 }} />}
    {d.kind === "question" && <OwnWords d={d} qs={ask?.qs} waits={waits} waiting={(list?.pending || []).filter((x) => x.kind === "line" || x.kind === "prompt")} onSent={load} />}
  </Box>;
}

// one waiting decision as a row: what he is asked, whose it is, since when, and Show
const Row = ({ d, onShow, wide = false }) => (
  <Box data-tq-meta-row={d.id} sx={{ display: "flex", alignItems: "center", gap: 1.25, minHeight: 44 }}>
    <Box sx={{ flex: 1, minWidth: 0 }}>
      <Typography title={wants(d)} sx={{ fontSize: 13.5, fontWeight: 600, color: INK, ...clip }}>{wants(d)}</Typography>
      <Typography title={d.title} sx={{ fontSize: 12.5, color: DIM, ...clip }}>{[d.title, d.ref, since(d.since) && `asked ${since(d.since)}`].filter(Boolean).join(" · ")}</Typography>
    </Box>
    <ShowButton d={d} onShow={onShow} lit={wide} />
  </Box>);
// SHOW OPENS THE DECISION IT STOOD BESIDE WHEN HE PRESSED: the line may move to another between his finger going down and coming up
function ShowButton({ d, onShow, lit }) {
  const down = useRef(null);
  return <Button size="small" variant={lit ? "contained" : "outlined"} disableElevation data-tq-meta-show={d.id} aria-label={`Show ${wants(d)}`} sx={small}
    onPointerDown={() => { down.current = d; }} onPointerLeave={() => { down.current = null; }}
    onClick={() => { const at = down.current || d; down.current = null; onShow(at); }}>Show</Button>;
}

export default function MetaChatView({ onOpenTask, active = true }) {
  const { data, fails, go } = useSnapshot(active);
  const [history, setHistory] = useState([]), [settled, setSettled] = useState(() => new Set()), [over, setOver] = useState(false), [all, setAll] = useState(false);
  const show = (d) => { setHistory((h) => showIn(h, d)); setAll(false); };
  const settle = useCallback((id) => setSettled((s) => (s.has(id) ? s : new Set(s).add(id))), []);
  const waits = data?.decisions || [], now = history.at(-1)?.id || null, line = waitingOf(waits, now), agents = data?.agents || [];
  useEffect(() => { if (all && !line.rest.length) setAll(false); }, [all, line.rest.length]);
  return <Box data-tq-metachat="" sx={{ maxWidth: 900, mx: "auto", display: "flex", flexDirection: "column", height: { xs: "calc(100dvh - 92px)", md: "calc(100dvh - 104px)" }, minHeight: 320 }}>
    <Box sx={{ flexShrink: 0, borderBottom: `1px solid ${BORDER}`, pb: 1 }}>
      <Box component="button" type="button" aria-expanded={over} disabled={!agents.length} onClick={() => setOver((o) => !o)} data-tq-meta-overview=""
        sx={{ display: "flex", flexWrap: "wrap", columnGap: 1.5, rowGap: 0.25, width: "100%", minHeight: 32, alignItems: "center", border: 0, p: 0, bgcolor: "transparent", font: "inherit",
          fontSize: 13, color: DIM, textAlign: "left", cursor: agents.length ? "pointer" : "default" }}>
        {data ? countsLine(data).map((w) => <span key={w}>{w}</span>) : <span>Reading what is waiting…</span>}
        {!!agents.length && <Box component="span" sx={{ ...link, ml: "auto" }}>{over ? "Hide agents" : "Show agents"}</Box>}
      </Box>
      {over && !!agents.length && <Box component="ul" data-tq-meta-agents="" sx={{ listStyle: "none", m: 0, mt: 0.5, p: 0, maxHeight: "32dvh", overflowY: "auto" }}>{agents.map((a) => (
        <Box component="li" key={a.tid} sx={{ display: "flex", alignItems: "baseline", gap: 1.25, py: 0.6 }}>
          <Typography title={a.title} sx={{ flex: 1, minWidth: 0, fontSize: 13, color: INK, ...clip }}>{a.title}</Typography>
          <Typography sx={{ fontSize: 12.5, color: DIM, flexShrink: 0 }}>{[a.agent, a.word, since(a.since)].filter(Boolean).join(" · ")}</Typography>
          <Box component="button" type="button" aria-label={`Open ${a.title}`} onClick={() => onOpenTask(a.tid)} sx={{ ...link, fontSize: 12.5, flexShrink: 0 }}>Open</Box>
        </Box>))}</Box>}
      {!!fails && <NotRead what="What is waiting" onRetry={go} />}
    </Box>
    <Box className="tq-aui-chat" data-tq-meta-history="" sx={{ "--tq-vp-top": "16px", flex: 1, minHeight: 0, overflowY: "auto", py: 2, containerType: "inline-size", containerName: "tq-chat" }}>
      {!history.length && !!data && <Typography sx={{ fontSize: 13.5, color: FAINT }}>{waits.length ? "Press Show below to open what waits. Its result stays here." : "Approvals and questions from every agent come here."}</Typography>}
      {history.map((d) => (isDown(history, d, waits, settled)
        ? <Typography key={d.id} data-tq-meta-down={d.id} sx={{ fontSize: 13, color: DIM, mb: 3 }}>{d.title} · {d.ref} · still waiting on you</Typography>
        : <Decision key={d.id} d={d} open={waits.some((x) => x.id === d.id)} active={active} focus={d.id === now} onSettled={settle} onOpenTask={onOpenTask} />))}
    </Box>
    <Box data-tq-meta-line="" sx={{ flexShrink: 0, border: `1px solid ${BORDER}`, borderRadius: 2, bgcolor: PANEL, px: 1.5, py: 0.75 }}>
      {all && <Box data-tq-meta-all="" sx={{ maxHeight: "40dvh", overflowY: "auto", borderBottom: `1px solid ${BORDER}`, mb: 0.75, pb: 0.75 }}>
        {line.rest.map((d) => <Row key={d.id} d={d} onShow={show} />)}</Box>}
      {all ? <Box component="button" type="button" onClick={() => setAll(false)} sx={{ ...link, fontSize: 12.5, minHeight: 28 }}>Close the list</Box> : <>
        <Box aria-live="polite">{line.next ? <Row d={line.next} onShow={show} wide />
          : <Typography sx={{ fontSize: 13.5, color: FAINT, minHeight: 44, display: "flex", alignItems: "center" }}>{!data ? "" : now && waits.length ? "Nothing else waits on you." : "Nothing waits on you."}</Typography>}</Box>
        <Box sx={{ minHeight: 22, fontSize: 12.5, color: DIM }}>{line.others > 0 && <>{line.others} {line.others === 1 ? "other waits" : "others wait"}{" · "}
          <Box component="button" type="button" data-tq-meta-show-all="" onClick={() => setAll(true)} sx={link}>Show all</Box></>}</Box></>}
    </Box>
  </Box>;
}
