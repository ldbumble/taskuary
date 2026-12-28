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
import { Conversation, fileName, useConversation } from "./GeneralWorkspace.jsx";
import HeldStart from "./HeldStart.jsx";
import LandingCard from "./LandingCard.jsx";
import { AskedCard } from "./ReviewDecision.jsx";
import { label } from "./buttons.js";
import { chatCard } from "./chatCard.jsx";
import { closeoutOf } from "./reviewProposal.js";
import { onLive } from "./live.js";
import { askIn, boxFor, cardIn, headline, isDown, isOver, laid, landedOver, leftIn, lineOf, nextOf, onItsWay, receiptOf, retryIn, settledIn, showIn, slotsOf, wants } from "./metachat.js";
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
// ...`late`: what it says may be behind - it could not be read, part of it could not, or an older inbox is all there is still, asked again
const READS = new Map();
function useSnapshot(active) {
  const [data, setData] = useState(null), [down, setDown] = useState(false), held = useRef(null);
  const read = useCallback(() => latest(READS, "metachat", () => api.get("/api/metachat", { params: { rev: held.current?.rev || "" } }))
    .then(({ data: d }) => { if (d?.rev && !d.same) { held.current = d; setData(d); } setDown(false); return !held.current?.unread && !held.current?.old; }, () => { setDown(true); return false; }), []);
  const { fails, go } = useAsked(read, active);
  useEffect(() => { if (!active) return undefined; go();
    return onLive(["feed-changed", "task-changed"], go, { wait: 300, max: 1200 }); }, [active, go]);
  const missed = down || !!data?.unread;
  return { data, down, missed, late: missed || !!data?.old && fails > 1, go };
}

// HIS ONE BOX, one for each whom it speaks to: MetaChat, MetaChat alone (`ask`: no agent gets it), or the question on the table (`to`), by its asking (`target`)
// and no later one. Whom it is for is that box's own and never changes under him: only his press brings another. Words, files and a press that waits for a
// file are that box's too: another one shown lets the press go and keeps the rest there, hidden with it (`on`). What is typed is this tab's; at Enter it is
// a line, with a name of its own, and the conversation holds it (onSend)
const draft = (id) => unsent(`meta:${id}`, globalThis.sessionStorage);
function Composer({ id, to, open, on, ask, qs, busy, waits, onSend, onTurn, hold }) {
  const [text, setText] = useState(() => draft(id)), pics = usePromptImages({ files: true }), off = !!to && !open;
  const type = (v) => { setText(v); keepUnsent(`meta:${id}`, v, globalThis.sessionStorage); }, clear = () => { type(""); pics.clear(); };
  const { go, waiting, drop } = useSendWhenUp(pics, () => {
    const said = text.trim(), files = pics.imgs.map((f) => f.path); if (!said && !files.length || busy || off || !on) return;
    // ...with the picks he made on its card, as the task's box sends one
    const { text: w, taken } = to ? withPicks(qs, said) : { text: said, taken: () => {} };
    onSend({ line_id: lineName(), text: w, attachments: files, ...(to ? { to: to.tid, target: to.target } : ask ? { ask: true } : {}) }); taken(); clear();
  });
  useEffect(() => { if (!on) drop(); }, [on, drop]);
  hold.current[id] = { take: (words, files) => { type([words, draft(id)].filter(Boolean).join("\n")); pics.put(files); } };
  const turn = () => { if (off) { hold.current.ask.take(text, pics.imgs); clear(); } onTurn(!ask); };
  return <Box {...pics.drop} sx={{ display: on ? "block" : "none" }}>
    {on && (to || ask) && <Typography component="div" data-tq-meta-to="" sx={{ fontSize: 12.5, color: DIM, mb: 0.5, display: "flex", gap: 1, flexWrap: "wrap" }}>
      <span data-tq-meta-unsent={off ? "" : undefined}>{off ? "This question no longer waits. These words were not sent." : to ? `Your answer to ${to.title}` : "To MetaChat. No agent gets this."}</span>
      <Box component="button" type="button" data-tq-meta-aside="" onClick={turn} sx={{ ...link, fontSize: 12.5 }}>{off ? "Move them to MetaChat" : to ? "Ask MetaChat instead" : waits ? "Answer this question" : "Write to agents too"}</Box></Typography>}
    <ImageTray pics={pics} />
    <Box sx={{ display: "flex", gap: 1, alignItems: "flex-end" }}>
      <AttachImage pics={pics} />
      <TextField fullWidth multiline maxRows={7} size="small" value={text} onChange={(e) => type(e.target.value)} placeholder={to ? "Answer in your own words" : ask ? "Ask MetaChat" : "Ask, or tell an agent something"}
        onKeyDown={(e) => { if (e.key === "Enter" && !e.shiftKey && !e.nativeEvent?.isComposing) { e.preventDefault(); go(); } }}
        inputProps={{ readOnly: waiting, "aria-label": to ? `Your answer to ${to.title}` : "Message MetaChat", ...(on ? { "data-tq-meta-words": "" } : {}) }} sx={{ "& .MuiInputBase-root": { fontSize: 14 } }} />
      <button type="button" className="tq-aui-send" aria-label={to ? label("answer_agent", "send") : label("approve")} {...(on ? { "data-tq-meta-send": "" } : {})} disabled={busy || off || !text.trim() && !pics.paths.length} onClick={go}>
        {busy || waiting ? <CircularProgress size={14} color="inherit" /> : <SendIcon fontSize="small" />}</button>
    </Box>
  </Box>;
}

// UNDER A LINE OF HIS: what came of it, and - while it is his to move - whom it goes to, once more, or its words and files back in his box
function Under({ r, busy, onPress, onBack, onOpenTask }) {
  const [at, setAt] = useState(false), does = (f) => async () => { setAt(true); await f(); setAt(false); }, off = busy || at, his = ["pick", "failed", "unfinished", "unsent"].includes(r.state);
  return <Box data-tq-meta-under={r.state} sx={{ mb: 2.5, mt: -1, textAlign: "right", fontSize: 12.5, color: his && r.state !== "pick" || r.state === "unsure" ? ALERT_INK : DIM }}>
    <span role="status">{receiptOf(r)}</span>{" "}
    {r.tid && <Box component="button" type="button" onClick={() => onOpenTask(r.tid)} sx={{ ...link, fontSize: 12.5 }}>Open the task</Box>}
    {his && <Box sx={{ display: "flex", gap: 1, flexWrap: "wrap", justifyContent: "flex-end", mt: 0.75 }}>
      {r.among?.map((a) => <Button key={a.tid} variant="outlined" disabled={off} data-tq-meta-pick={a.tid} onClick={does(() => onPress(r, { tid: a.tid }))} sx={small}>{r.state === "pick" ? `Send to ${a.title}` : `Send again to ${a.title}`}</Button>)}
      {!r.among && <Button variant="outlined" disabled={off} data-tq-meta-again="" onClick={does(() => onPress(r, { again: true }))} sx={small}>{label("try_again")}</Button>}
      <Button disabled={off} data-tq-meta-back="" onClick={does(() => onBack(r))} sx={small}>Put it back in the box</Button></Box>}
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
  const answer = async (text) => { await onSend({ line_id: lineName(), text, to: d.tid, target: d.target }); load(); };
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

const NEVER = "This did not arrive.";
const MID = "max(14px, calc(50% - 380px))";          // the conversation's one narrow column, its room still scrolled from edge to edge
export default function MetaChatView({ onOpenTask, active = true }) {
  const [open, setOpen] = useState(false), { data, down: lost, missed, late, go } = useSnapshot(active), [alone, setAlone] = useState(() => !!draft("ask")), asks = useRef({}), boxes = useRef({}), [opened, setOpened] = useState([]);
  const [history, setHistory] = useState([]), [settled, setSettled] = useState(() => new Set()), [lines, setLines] = useState(sending), [going, setGoing] = useState(""), [slot, host] = useDotsHost(), room = useRef(null);
  // ...his line stands here from Enter: this browser's copy until the read has the server's row of it, then that row
  const mine = onItsWay(lines, data?.talk), talk = [...(data?.talk || []), ...mine.map(lineOf)], last = talk.at(-1)?.id ?? null, came = talk.at(-1)?.state, waits = data?.decisions || [], now = history.at(-1) || null, next = nextOf(waits, now?.id), held = useRef(null); held.current = { last };
  const show = useCallback((d) => { setOpen(false); setAlone(false); if (d.kind === "question") setOpened((o) => (o.some((x) => x.id === d.id) ? o : [...o, d])); setHistory((h) => showIn(h, { ...d, after: held.current.last })); }, []);
  const settle = useCallback((id) => setSettled((s) => (s.has(id) ? s : new Set(s).add(id))), []), asked = useCallback((id, qs) => { asks.current[id] = qs; }, []);
  // HIS LINE IS KEPT WHOLE BEFORE IT IS POSTED, and until the server's row of it is read. No answer: that row is asked for by its name, and nothing is sent twice.
  // Refused, or never there: it stays, with why
  const keep = useCallback((id, line) => { keepSending(id, line); setLines(({ [id]: _, ...l }) => (line ? { ...l, [id]: line } : l)); }, []);
  const arrived = useCallback((id) => api.get(`/api/metachat/line/${id}`, { timeout: 15000 }).then(() => "", (e) => (e?.response?.status === 404 ? NEVER : "No answer came, so it is not known whether this arrived.")), []);
  const send = async ({ why: _, ...line }) => {
    keep(line.line_id, line); setGoing(line.line_id);
    const why = await api.post("/api/metachat/turn", line, { timeout: 0 }).then(() => "", (e) => (e?.response?.status < 500 ? e.response.data?.detail || "This was refused." : arrived(line.line_id)));
    if (why) keep(line.line_id, { ...line, why }); await go(); setGoing("");
  };
  const press = async (r, body) => { if (r.sent) return send(r.sent); setGoing(r.line); await api.post(`/api/metachat/line/${r.line}`, body, { timeout: 0 }).catch(() => {}); await go(); return setGoing(""); };      // ...what came of it is on its row
  // ...taken back, it is over here first: one that went meanwhile is not also in his box
  const back = async (r) => {
    if (!(r.sent ? (await arrived(r.line)) === NEVER : await api.post(`/api/metachat/line/${r.line}`, {}).then(() => true, () => false))) return go();
    const q = r.sent?.target && opened.find((d) => d.target === r.sent.target && waits.some((w) => w.id === d.id)), id = q ? q.id : r.sent?.ask ? "ask" : "";
    boxes.current[id].take(r.text, (r.files || []).map((f) => ({ path: f, name: fileName(f), key: f, url: "" }))); if (q) show(q); else setAlone(id === "ask"); keep(r.line, null); return go();
  };
  const has = (data?.talk || []).filter((r) => lines[r.line]).map((r) => r.line).join();
  useEffect(() => { if (has) has.split(",").forEach((id) => keep(id, null)); }, [has, keep]);
  // ...one a closed page left on its way, and the read has not: over long ago, or never there
  useEffect(() => { if (data) mine.filter((l) => !l.why && l.line_id !== going).forEach((l) => arrived(l.line_id).then((why) => keep(l.line_id, why ? { ...l, why } : null))); }, [!!data]);   // eslint-disable-line react-hooks/exhaustive-deps
  const reply = !!data?.busy || !!going;
  const down = () => { const e = room.current; if (e) e.scrollTop = e.scrollHeight; }, foot = useRef(true), first = useRef(true);
  // ...what is said comes into view as it is said, and what came of it under it, unless he has scrolled away or a card of his stands there; and the page opens on its newest words
  useEffect(() => { if (going) down(); }, [going]);   // eslint-disable-line react-hooks/exhaustive-deps
  useEffect(() => { if (last && (first.current || foot.current && !(now && waits.some((d) => d.id === now.id)))) { down(); first.current = false; } }, [last, came]);   // eslint-disable-line react-hooks/exhaustive-deps
  const to = alone ? null : boxFor(now, waits, (id) => !!draft(id).trim()), box = alone ? "ask" : to?.id || "";
  return <Box data-tq-metachat="" sx={{ mx: { xs: -1.5, md: -1.75 }, my: { xs: -1.5, md: -2.25 }, display: "flex", flexDirection: "column", height: { xs: "calc(100dvh - 68px)", md: "calc(100dvh - 68px)" }, minHeight: 320 }}>
    <Now data={data} old={late} open={open} onOpen={() => setOpen((o) => !o)} onShow={show} onOpenTask={onOpenTask}>{missed && <NotRead what={lost ? "What is waiting" : "Some of what is waiting"} onRetry={go} />}</Now>
    <Box ref={room} className="tq-aui-chat" data-tq-meta-history="" onScroll={(e) => { const b = e.currentTarget; foot.current = b.scrollHeight - b.scrollTop - b.clientHeight < 60; }}
      sx={{ "--tq-vp-top": "16px", flex: 1, minHeight: 0, overflowY: "auto", py: 3, px: MID, containerType: "inline-size", containerName: "tq-chat" }}>
      {!history.length && !talk.length && !!data && <Typography sx={{ fontSize: 13.5, color: FAINT }}>{waits.length ? "Press Show to bring up what waits, or ask about any of your work." : "Ask about any of your work. What needs you comes up here."}</Typography>}
      {laid(talk, history).map((x) => (x.rows ? <Conversation key={x.rows[0].id} items={x.rows} name="MetaChat" tid={null} onChanged={go} />
        : x.under ? <Under key={`${x.under.id}:under`} r={x.under} busy={!!going} onPress={press} onBack={back} onOpenTask={onOpenTask} />
        : isDown(history, x.d, waits, settled) ? <Typography key={x.d.id} data-tq-meta-down={x.d.id} sx={{ fontSize: 13, color: DIM, mb: 3 }}>{x.d.title} · {x.d.ref} · still waiting on you</Typography>
        : <Decision key={x.d.id} d={x.d} open={waits.some((w) => w.id === x.d.id)} active={active} focus={x.d.id === now.id} onSettled={settle} onOpenTask={onOpenTask} onAsks={asked} onSend={send} />))}
      {reply && <Transient slot={slot}><div className="tq-aui-thinking"><PendingReply /></div></Transient>}
    </Box>
    <Box sx={{ flexShrink: 0, px: MID, pb: 2 }}>{host}
      <div data-tq-meta-line="" aria-live="polite" className="tq-mt-next">{next && <><i aria-hidden /><span title={`${next.title}: ${wants(next)}`}>{next.title}: {wants(next)}</span>
        {waits.length > (now && waits.some((d) => d.id === now.id) ? 2 : 1) && <button type="button" className="tq-mt-more" data-tq-meta-showall="" onClick={() => setOpen(true)}>Show all {waits.length}</button>}
        <ShowButton d={next} onShow={show} /></>}</div>
      {[{ id: "" }, { id: "ask", ask: true }, ...opened.map((d) => ({ id: d.id, to: d }))].map((x) => <Composer key={x.id} {...x} on={box === x.id} open={waits.some((w) => w.id === x.id)}
        waits={now?.kind === "question" && waits.some((w) => w.id === now.id)} qs={asks.current[x.id]} busy={!!going} onSend={send} onTurn={setAlone} hold={boxes} />)}
    </Box>
  </Box>;
}
