// METACHAT: ONE CONVERSATION OVER ALL HIS WORK (docs/design/r1-home.md). What waits on him is Taskuary's own records (GET /api/metachat), so an approval
// stands here with every AI switched off. Show brings the task's own card - the component and the routes its task draws (chatCard.jsx), on the one copy
// of that task's chat (chatStore) - so a press here is the press there, once. Nothing is on the table until he asks for it. His box speaks to MetaChat, or
// to the one agent whose question is on the table, and says which.
import React, { useCallback, useEffect, useRef, useState } from "react";
import { Box, Button, CircularProgress, TextField, Typography } from "@mui/material";
import api from "./api";
import SendIcon from "@mui/icons-material/Send";
import { lineName } from "./answerAgent.js";
import { openAppLink } from "./appLinks.js";
import { Conversation, useConversation } from "./GeneralWorkspace.jsx";
import HeldStart from "./HeldStart.jsx";
import LandingCard from "./LandingCard.jsx";
import { AskedCard } from "./ReviewDecision.jsx";
import { label } from "./buttons.js";
import { chatCard } from "./chatCard.jsx";
import { closeoutOf } from "./reviewProposal.js";
import { onLive } from "./live.js";
import { askIn, boxFor, cardIn, headline, isDown, isOver, laid, landedOver, leftIn, nextOf, onItsWay, receiptOf, retryIn, settledIn, showIn, slotsOf, wants } from "./metachat.js";
import { useNewest } from "./newest.js";
import { withPicks } from "./questionsCard.js";
import { latest } from "./singleFlight.js";
import { AttachImage, ImageTray, usePromptImages, useSendWhenUp } from "./promptImages.jsx";
import { PendingReply, Transient, useDotsHost } from "./Transient.jsx";
import { keepSending, keepUnsent, sending, unsent } from "./unsent.js";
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

// the one read, and read again as anything is written (live.js) - one at a time; unchanged, the server answers with its name alone
const READS = new Map();
function useSnapshot(active) {
  const [data, setData] = useState(null), held = useRef(null);
  const read = useCallback(() => latest(READS, "metachat", () => api.get("/api/metachat", { params: { rev: held.current?.rev || "" } }))
    .then(({ data: d }) => { if (d?.rev && !d.same) { held.current = d; setData(d); } return true; }, () => false), []);
  const { fails, go } = useAsked(read, active);
  useEffect(() => { if (!active) return undefined; go();
    return onLive(["feed-changed", "task-changed"], go, { wait: 300, max: 1200 }); }, [active, go]);
  return { data, fails, go };
}

// HIS ONE BOX, one for each whom it speaks to. `to`: the question on the table it answers, by its asking (`target`), and no later one - else it is MetaChat's to
// read, and with `ask` for it alone. Words, files and a press that waits for a file are that box's own: another card shown lets the press go and keeps the
// rest there, hidden with it (`on`). A line refused comes back to it; one no answer came to is kept on its way (MetaChatView)
function Composer({ to, open, on, ask, qs, busy, onSend, onTurn, hold }) {
  const key = `meta:${to?.id || ""}`, [text, setText] = useState(() => unsent(key)), [err, setErr] = useState(""), pics = usePromptImages({ files: true });
  const type = (v) => { setText(v); keepUnsent(key, v); }, back = (v) => type([v, unsent(key)].filter(Boolean).join("\n")), off = !!to && !open;
  const { go, waiting, drop } = useSendWhenUp(pics, async () => {
    const said = text.trim(), files = pics.imgs; if (!said && !files.length || busy || off || !on) return;
    // ...with the picks he made on its card, as the task's box sends one
    const { text: w, taken } = to ? withPicks(qs, said) : { text: said, taken: () => {} };
    setErr(""); type(""); pics.clear();
    try { await onSend({ line_id: lineName(), text: w, attachments: files.map((f) => f.path), ...(to ? { to: to.tid, target: to.target } : ask ? { ask: true } : {}) }); taken(); }
    catch (e) { back(said); pics.put(files); setErr(e.response.data?.detail || "That did not go - it is still here."); }
  });
  useEffect(() => { if (!on) drop(); }, [on, drop]);
  hold.current[to?.id || ""] = { take: (words, files) => { back(words); pics.put(files); } };
  const turn = () => { if (off) { hold.current[""].take(text, pics.imgs); type(""); pics.clear(); } onTurn(to ? to.id : ""); };
  return <Box {...pics.drop} sx={{ display: on ? "block" : "none" }}>
    {on && (to || ask) && <Typography component="div" data-tq-meta-to="" sx={{ fontSize: 12.5, color: DIM, mb: 0.5, display: "flex", gap: 1, flexWrap: "wrap" }}>
      <span data-tq-meta-unsent={off ? "" : undefined}>{off ? "This question no longer waits. These words were not sent." : to ? `Your answer to ${to.title}` : "To MetaChat. No agent gets this."}</span>
      <Box component="button" type="button" data-tq-meta-aside="" onClick={turn} sx={{ ...link, fontSize: 12.5 }}>{off ? "Move them to MetaChat" : to ? "Ask MetaChat instead" : "Answer this question"}</Box></Typography>}
    <ImageTray pics={pics} />
    <Box sx={{ display: "flex", gap: 1, alignItems: "flex-end" }}>
      <AttachImage pics={pics} />
      <TextField fullWidth multiline maxRows={7} size="small" value={text} onChange={(e) => type(e.target.value)} placeholder={to ? "Answer in your own words" : "Ask, or tell an agent something"}
        onKeyDown={(e) => { if (e.key === "Enter" && !e.shiftKey && !e.nativeEvent?.isComposing) { e.preventDefault(); go(); } }}
        inputProps={{ "aria-label": to ? `Your answer to ${to.title}` : "Message MetaChat", ...(on ? { "data-tq-meta-words": "" } : {}) }} sx={{ "& .MuiInputBase-root": { fontSize: 14 } }} />
      <button type="button" className="tq-aui-send" aria-label={to ? label("answer_agent", "send") : label("approve")} {...(on ? { "data-tq-meta-send": "" } : {})} disabled={busy || off || !text.trim() && !pics.paths.length} onClick={go}>
        {busy || waiting ? <CircularProgress size={14} color="inherit" /> : <SendIcon fontSize="small" />}</button>
    </Box>
    {err && <Typography role="alert" data-tq-meta-err="" sx={{ fontSize: 12.5, color: ALERT_INK, mt: 0.5 }}>{err}</Typography>}
  </Box>;
}

// UNDER A LINE OF HIS THAT WAS NOT ANSWERED: why, and his press that sends it - `again` as a new one, for what the first did is not known
const Unanswered = ({ said, press, onPress, busy }) => <Box data-tq-meta-again="" sx={{ mb: 2.5, mt: -1, textAlign: "right", fontSize: 12.5, color: ALERT_INK }}>
  <span role="status">{said}</span>{" "}<Box component="button" type="button" disabled={busy} onClick={onPress} sx={{ ...link, fontSize: 12.5 }}>{press}</Box></Box>;

// WHAT THE ASSISTANT PUT TO HIM: its words, and the button that does it - once, and what came of it said there, both buttons where they were
const ACT_SAID = { running: "Working…", cancelled: "Not done, as you said.", unsure: "It is not known whether this was done: Taskuary closed as it ran." };
function Put({ r, onDone }) {
  const [busy, setBusy] = useState(false), at = useRef(false), [err, setErr] = useState(""), waits = r.state === "proposed" || r.state === "error", on = waits && !busy;
  const press = async (yes) => { if (at.current) return; at.current = true; setBusy(true); setErr(""); try { await api.post(`/api/metachat/act/${r.op}`, { version: r.version, yes }); } catch (e) { setErr(e?.response?.data?.detail || "That did not go."); } await onDone(); at.current = false; setBusy(false); };
  const said = busy ? ACT_SAID.running : err || (r.state === "error" ? r.why || "It did not go." : r.state === "done" ? r.said || "Done." : ACT_SAID[r.state] || "");
  return <Box data-tq-meta-act={r.state} sx={{ mb: 3, fontSize: 14, color: INK }}>
    <Typography sx={{ fontSize: 14, whiteSpace: "pre-wrap", mb: 1 }}>{r.text}</Typography>
    <Box sx={{ display: "flex", gap: 1, alignItems: "center", flexWrap: "wrap" }}>
      <Button variant="contained" disableElevation disabled={!on} data-tq-meta-yes="" onClick={() => press(true)} sx={small}>{r.state === "error" ? label("try_again") : r.label}</Button>
      <Button disabled={!on} data-tq-meta-no="" onClick={() => press(false)} sx={small}>Don't do it</Button>
      <Typography role="status" sx={{ fontSize: 12.5, color: err || r.state === "error" || r.state === "unsure" ? ALERT_INK : DIM }}>{said}</Typography></Box>
  </Box>;
}

// WHAT BECAME OF WORDS HE PASSED ON, under his line - and, where the line names no one task, his to say which
function Receipt({ r, onOpenTask, onPicked }) {
  const [busy, setBusy] = useState(false), pick = async (tid) => { setBusy(true); try { await api.post(`/api/metachat/passed/${r.id}`, { tid }); } catch { /* it says where it stands as it is read again */ } setBusy(false); onPicked(); };
  return <Box data-tq-meta-receipt={r.state} sx={{ mb: 2.5, mt: -1, textAlign: "right", fontSize: 12.5, color: r.state === "failed" || r.state === "unsure" ? ALERT_INK : DIM }}>
    <span role="status">{receiptOf(r)}</span>{" "}
    {r.tid && <Box component="button" type="button" onClick={() => onOpenTask(r.tid)} sx={{ ...link, fontSize: 12.5 }}>Open the task</Box>}
    {(r.state === "pick" || r.state === "failed" && r.among) && <Box sx={{ display: "flex", gap: 1, flexWrap: "wrap", justifyContent: "flex-end", mt: 0.75 }}>
      {r.among.map((a) => <Button key={a.tid} variant="outlined" disabled={busy} data-tq-meta-pick={a.tid} onClick={() => pick(a.tid)} sx={small}>{r.state === "pick" ? `Send to ${a.title}` : `Send again to ${a.title}`}</Button>)}
      <Button disabled={busy} data-tq-meta-pick="" onClick={() => pick(null)} sx={small}>None of these</Button></Box>}
  </Box>;
}

// ONE DECISION OF HIS HISTORY: whose it is, then its task's own card, wherever it now stands - waiting, pressed, failed, answered in its task. `open`:
// the server still counts it as waiting. Its task is read while something can still come of it and MetaChat is on his screen, never after
function Decision({ d, open, active, onSettled, onOpenTask, focus, onAsks, onSend }) {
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
  const head = useRef(null), box = useRef(null), at = useRef(null);
  // ...his press of Show put it here: the keyboard stands on it, once, and the card is brought into view - whole where it fits, else from its head
  const bring = () => { const b = box.current, room = b.parentElement, top = b.offsetTop - room.offsetTop, tall = b.offsetHeight + 16;
    room.scrollTop = tall > room.clientHeight ? top - 8 : top + tall - room.clientHeight; at.current = room.scrollTop; };
  useEffect(() => { if (focus) { head.current?.focus({ preventScroll: true }); bring(); } }, [focus]);
  // ...and once more as its card is in, unless he has gone elsewhere meanwhile
  useEffect(() => { if (focus && found && document.activeElement === head.current && box.current.parentElement.scrollTop === at.current) bring(); }, [found]);   // eslint-disable-line react-hooks/exhaustive-deps
  const answer = async (text) => { try { await onSend({ line_id: lineName(), text, to: d.tid, target: d.target }); } finally { load(); } };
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
// WHAT IS GOING ON, IN ONE LINE. Opened: what waits, who works, and what is left in his inbox
function Now({ data, old, open, onOpen, onShow, onOpenTask, children }) {
  const { needs, rest } = headline(data || {}, old), left = leftIn(data?.inbox), row = (k, name, does, press) => <div key={k} className="tq-mt-row"><span className="tq-mt-name" title={name}>{name}</span><span className="tq-mt-does" title={does}>{does}</span>{press}</div>;
  return <section className="tq-mt" data-tq-meta-now="" aria-label="What is going on"><div className="tq-mt-wrap">
    <h1 className="tq-mt-row"><button type="button" className="tq-mt-head" data-tq-meta-fold="" aria-expanded={open} onClick={onOpen}>
      <span aria-live="polite" data-tq-meta-head="">{!data ? (old ? rest : "Reading what is waiting…") : <>{needs && <b>{needs}</b>}{needs && rest && " "}{rest}</>}</span><i aria-hidden /></button>
      <button type="button" className="tq-mt-show" data-tq-meta-new="" onClick={() => openAppLink("#new-task")}>+ {label("new_task")}</button></h1>
    {children}
    {open && !!data && <div className="tq-mt-rows" data-tq-meta-all="">
      {data.decisions.map((d) => row(d.id, d.title, wants(d), <ShowButton d={d} onShow={onShow} />))}
      {data.working.map((a) => row(a.tid, a.title, "Its agent is working", <button type="button" className="tq-mt-show" data-tq-meta-open={a.tid} aria-label={`Open ${a.title}`} onClick={() => onOpenTask(a.tid)}>Open</button>))}
      {left && <p className="tq-mt-none" data-tq-meta-left="">In your inbox: {left}</p>}
    </div>}
  </div></section>;
}

const MID = "max(14px, calc(50% - 380px))";          // the conversation's one narrow column, its room still scrolled from edge to edge
export default function MetaChatView({ onOpenTask, active = true }) {
  const [open, setOpen] = useState(false), { data, fails, go } = useSnapshot(active), [alone, setAlone] = useState(""), asks = useRef({}), boxes = useRef({}), [opened, setOpened] = useState([]);
  const [history, setHistory] = useState([]), [settled, setSettled] = useState(() => new Set()), [lines, setLines] = useState(sending), [going, setGoing] = useState(""), [slot, host] = useDotsHost(), room = useRef(null);
  const talk = data?.talk || [], last = talk.at(-1)?.id ?? null, waits = data?.decisions || [], now = history.at(-1) || null, next = nextOf(waits, now?.id), held = useRef(null); held.current = { last, waits };
  const show = useCallback((d) => { setOpen(false); setAlone(""); if (d.kind === "question") setOpened((o) => (o.some((x) => x.id === d.id) ? o : [...o, d])); setHistory((h) => showIn(h, { ...d, after: held.current.last })); }, []);
  const settle = useCallback((id) => setSettled((s) => (s.has(id) ? s : new Set(s).add(id))), []), asked = useCallback((id, qs) => { asks.current[id] = qs; }, []);
  // ...HIS LINE IS KEPT WHOLE BEFORE IT IS POSTED, and until the read has what came of it: refused, it is his box's again; with no answer it stays, to be asked about by its name
  const send = async (body) => {
    setLines(keepSending(body.line_id, { after: held.current.last, ...body })); setGoing(body.line_id);
    try { const { after: _, ...line } = body, { data: r } = await api.post("/api/metachat/turn", line, { timeout: 0 }); await go();
      if (r?.show) { const d = held.current.waits.find((x) => x.tid === r.show); if (d) show(d); }
      if (r?.open) openAppLink(r.open); }
    catch (e) { if (e?.response?.status >= 400 && e.response.status < 500) { setLines(keepSending(body.line_id, null)); throw e; } }
    finally { setGoing(""); }
  };
  const again = (r) => send({ line_id: lineName(), text: r.text, attachments: r.files || [], ...(r.ask ? { ask: true } : {}) }).catch(() => go());
  const { over, mine } = onItsWay(lines, data?.talk);
  useEffect(() => { if (over.length) { over.forEach((id) => keepSending(id, null)); setLines(sending()); } }, [over.join()]);   // eslint-disable-line react-hooks/exhaustive-deps
  useEffect(() => { const f = () => setLines(sending()); window.addEventListener("storage", f); return () => window.removeEventListener("storage", f); }, []);
  // ...his line, drawn from the press until the read has it
  const said = mine.map((l) => ({ kind: "line", id: l.line_id, text: l.text, files: l.attachments })), reply = !!data?.busy || !!going;
  const down = () => { const e = room.current; if (e) e.scrollTop = e.scrollHeight; }, foot = useRef(true), first = useRef(true);
  // ...what is said comes into view as it is said, unless he has scrolled away or a card of his stands there; and the page opens on its newest words
  useEffect(() => { if (going) down(); }, [going]);   // eslint-disable-line react-hooks/exhaustive-deps
  useEffect(() => { if (last && (first.current || foot.current && !(now && waits.some((d) => d.id === now.id)))) { down(); first.current = false; } }, [last]);   // eslint-disable-line react-hooks/exhaustive-deps
  const to = boxFor(now, waits, alone, (id) => !!unsent(`meta:${id}`).trim());
  return <Box data-tq-metachat="" sx={{ mx: { xs: -1.5, md: -1.75 }, my: { xs: -1.5, md: -2.25 }, display: "flex", flexDirection: "column", height: { xs: "calc(100dvh - 68px)", md: "calc(100dvh - 68px)" }, minHeight: 320 }}>
    <Now data={data} old={!!fails} open={open} onOpen={() => setOpen((o) => !o)} onShow={show} onOpenTask={onOpenTask}>{!!fails && <NotRead what="What is waiting" onRetry={go} />}</Now>
    <Box ref={room} className="tq-aui-chat" data-tq-meta-history="" onScroll={(e) => { const b = e.currentTarget; foot.current = b.scrollHeight - b.scrollTop - b.clientHeight < 60; }}
      sx={{ "--tq-vp-top": "16px", flex: 1, minHeight: 0, overflowY: "auto", py: 3, px: MID, containerType: "inline-size", containerName: "tq-chat" }}>
      {!history.length && !talk.length && !said.length && !!data && <Typography sx={{ fontSize: 13.5, color: FAINT }}>{waits.length ? "Press Show to bring up what waits, or ask about any of your work." : "Ask about any of your work. What needs you comes up here."}</Typography>}
      {laid(talk, history).map((x) => (x.rows ? <Conversation key={x.rows[0].id} items={x.rows} name="MetaChat" tid={null} onChanged={go} />
        : x.act ? <Put key={x.act.id} r={x.act} onDone={go} />
        : x.again ? <Unanswered key={`${x.again.id}:again`} said={x.again.state === "failed" ? x.again.why : "This did not finish: Taskuary closed as it was read. What it did by then is not known."} press={label("try_again")} busy={!!going} onPress={() => again(x.again)} />
        : x.receipt ? <Receipt key={x.receipt.id} r={x.receipt} onOpenTask={onOpenTask} onPicked={go} />
        : isDown(history, x.d, waits, settled) ? <Typography key={x.d.id} data-tq-meta-down={x.d.id} sx={{ fontSize: 13, color: DIM, mb: 3 }}>{x.d.title} · {x.d.ref} · still waiting on you</Typography>
        : <Decision key={x.d.id} d={x.d} open={waits.some((w) => w.id === x.d.id)} active={active} focus={x.d.id === now.id} onSettled={settle} onOpenTask={onOpenTask} onAsks={asked} onSend={send} />))}
      {mine.map((l, i) => <React.Fragment key={l.line_id}><Conversation items={[said[i]]} name="MetaChat" tid={null} />
        {!!data && going !== l.line_id && <Unanswered said="No answer came, so it is not known whether this went." press={label("try_again")} busy={!!going} onPress={() => send(l).catch(() => go())} />}</React.Fragment>)}
      {reply && <Transient slot={slot}><div className="tq-aui-thinking"><PendingReply /></div></Transient>}
    </Box>
    <Box sx={{ flexShrink: 0, px: MID, pb: 2 }}>{host}
      <div data-tq-meta-line="" aria-live="polite" className="tq-mt-next">{next && <><i aria-hidden /><span title={`${next.title}: ${wants(next)}`}>{next.title}: {wants(next)}</span>
        {waits.length > (now && waits.some((d) => d.id === now.id) ? 2 : 1) && <button type="button" className="tq-mt-more" data-tq-meta-showall="" onClick={() => setOpen(true)}>Show all {waits.length}</button>}
        <ShowButton d={next} onShow={show} /></>}</div>
      {[null, ...opened].map((d) => <Composer key={d?.id || ""} to={d} on={(to?.id || "") === (d?.id || "")} open={!!d && waits.some((w) => w.id === d.id)} ask={!d && !!now && alone === now.id && waits.some((w) => w.id === now.id)}
        qs={asks.current[d?.id]} busy={!!going} onSend={send} onTurn={setAlone} hold={boxes} />)}
    </Box>
  </Box>;
}
