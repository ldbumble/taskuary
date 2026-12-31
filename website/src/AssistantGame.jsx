// THE GAME: everything that waits on you is a line at your desk (assistantGame.js, the rules). One stands in front of you with what they brought
// (gameItem.jsx, their card); you deal with it, it is stamped, they leave and the next steps up (GameScene.jsx, the office). Five make a round. The
// line is the rail's own list in the rail's own order, every press is the chat's own, and what is counted is what was dealt with - never what was
// only looked at. There is no clock: nothing here is worth more for being sent in a hurry.
import React, { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { Box, Button, CircularProgress, IconButton, Popover, Tooltip, Typography, useMediaQuery, useTheme } from "@mui/material";
import VolumeUpOutlinedIcon from "@mui/icons-material/VolumeUpOutlined";
import VolumeOffOutlinedIcon from "@mui/icons-material/VolumeOffOutlined";
import WeekendOutlinedIcon from "@mui/icons-material/WeekendOutlined";
import CloseIcon from "@mui/icons-material/Close";
import CheckIcon from "@mui/icons-material/Check";
import ChevronLeft from "@mui/icons-material/ChevronLeftRounded";
import ChevronRight from "@mui/icons-material/ChevronRightRounded";

import api from "./api";
import VisitorCard from "./gameItem.jsx";
import { browseLine, titleOf } from "./assistantGame.js";
import { onLive } from "./live.js";
import { byTask, watchRuns } from "./liveRuns.js";
import { isAgentKind } from "./autostart.js";
import { BORDER, DIM, FAINT, INK, LIFT, LIFT_EDGE, PANEL, RISE } from "./theme.jsx";
import { studioSeats, studioTaskWaits } from "./studioModel.js";
import { MOVES, ROUND, THINGS, call, count, freshRun, leave, letWait, lineOf, loadScore, nextRound, nextThing, roundOver, roundSays, withHeld, saveScore, scoreNow, shareText, thingsAt, visitorsOf, whoOf } from "./assistantGame.js";
import { firstName, personName } from "./personName.js";
import { isOwn } from "./assistantCards.jsx";
import { plural } from "./timeWords.js";
import { label as btn } from "./buttons.js";

const GameScene = React.lazy(() => import("./GameScene.jsx"));
// ...a browser without 3D plays with the card alone, in the middle: no empty half where an office should be, and none of its code loaded
const has3D = () => { try { return !!document.createElement("canvas").getContext("webgl2"); } catch { return false; } };
const SOUND = "taskuary.line.sound", STAMP_MS = 620;

// two small sounds, made here, nothing to download - and off until you turn them on: a game in an office starts quiet
function useSound() {
  const [on, setOn] = useState(() => { try { return localStorage.getItem(SOUND) === "1"; } catch { return false; } }), ctx = useRef(null);
  const play = (notes) => { try {
    const c = (ctx.current ||= new window.AudioContext()), t = c.currentTime;
    for (const [f, at, len, type = "sine", loud = 0.07] of notes) { const o = c.createOscillator(), g = c.createGain(); o.type = type; o.frequency.setValueAtTime(f, t + at); if (type === "triangle") o.frequency.exponentialRampToValueAtTime(f / 2.4, t + at + len);
      g.gain.setValueAtTime(0.0001, t + at); g.gain.exponentialRampToValueAtTime(loud, t + at + 0.008); g.gain.exponentialRampToValueAtTime(0.0001, t + at + len); o.connect(g).connect(c.destination); o.start(t + at); o.stop(t + at + len + 0.02); }
  } catch { /* no sound here: it plays without */ } };
  const stamp = () => play([[190, 0, 0.13, "triangle", 0.2]]), round = () => play([[523, 0, 0.16], [659, 0.1, 0.16], [784, 0.2, 0.34]]);
  return { on, stamp: () => on && stamp(), round: () => on && round(), toggle: () => { try { localStorage.setItem(SOUND, on ? "0" : "1"); } catch { /* for this visit */ } if (!on) stamp(); setOn(!on); } };
}

const holdsOf = (i) => (i.kind === "fyis" || i.lane === "report" ? "mail" : i.kind?.startsWith("goal") || isOwn(i) ? "list" : ["email", "outlook", "gmail", "imap", "exchange"].includes(i.channel) ? "letter" : "phone");
const figureOf = (v) => { const agent = ["agent", "wrapup", "agentdone"].includes(v.item.kind); return { key: v.key, who: agent ? "An agent" : v.item.lane === "report" ? "A report" : isOwn(v.item) ? "Your own task" : personName(whoOf(v)), look: whoOf(v) || v.key, agent, holds: holdsOf(v.item) }; };
const rise = { "@keyframes tqRise": { from: { opacity: 0, transform: "translateY(14px)" }, to: { opacity: 1, transform: "none" } }, animation: "tqRise .3s cubic-bezier(.2,.8,.3,1)", "@media (prefers-reduced-motion: reduce)": { animation: "none" } };

export default function AssistantGame({ onOpenTask, onExit, onNavigate, active = true }) {
  const [items, setItems] = useState(null), [failed, setFailed] = useState(false), [tasks, setTasks] = useState([]), [live, setLive] = useState({});
  const [run, setRun] = useState(freshRun), [score, setScore] = useState(loadScore), [act, setAct] = useState(null);
  const [stamp, setStamp] = useState(null), [note, setNote] = useState(""), [office, setOffice] = useState(null), [copied, setCopied] = useState(false);
  const [office3D] = useState(has3D), sound = useSound(), wide = useMediaQuery("(min-width:900px)"), dark = useTheme().palette.mode === "dark", acts = useRef(0), runNow = useRef(run), scoreRef = useRef(score);
  runNow.current = run; scoreRef.current = score;

  const readPile = useCallback(async () => {
    try { const { data } = await api.get("/api/funnel/pile"); setItems(data?.items || []); setFailed(false); return data?.items || []; }
    catch { setFailed(true); return null; }
  }, []);
  const readTasks = useCallback(() => api.get("/api/tasks", { params: { active: 1 } }).then(({ data }) => setTasks((data.data || []).filter((t) => isAgentKind(t.Kind)))).catch(() => {}), []);
  useEffect(() => {
    if (!active) return undefined;
    readPile(); readTasks();
    const off = onLive(["feed-changed", "task-changed"], () => { readPile(); readTasks(); }, { wait: 1200, max: 5000 }), stop = watchRuns((rows) => setLive(byTask(rows)), true);
    return () => { off?.(); stop?.(); };
  }, [active, readPile, readTasks]);

  // whoever steps up is held as they stood: a list read again behind the card never swaps the thing in your hands
  const held = useRef(null), begun = useRef(false), out = useRef(""), hold = (v) => { held.current = v; begun.current = false; };
  const listed = useMemo(() => lineOf(visitorsOf(items || []), run), [items, run]), line = withHeld(listed, held.current, begun.current), front = line[0] || null;
  if (!stamp && held.current?.key !== front?.key) hold(front);
  const visitor = held.current, over = !stamp && roundOver(run, line.length);
  const [cursor, setCursor] = useState(null);
  const [locked, setLocked] = useState(false);
  const browsing = active && !stamp && !over && !office && !locked && line.length > 1;
  const selected = browsing ? line.findIndex((v) => v.key === cursor) : -1;
  const target = selected > 0 ? line[selected] : null;
  useEffect(() => { setCursor(null); }, [visitor?.key, browsing]);
  const pick = (key) => {
    if (!browsing || !key) return;
    setCursor(null);
    if (key === visitor?.key) return;
    hold(null); setNote(""); setRun((r) => call(r, key));
  };
  const step = (direction) => setCursor((key) => browseLine(line, key, direction));
  useEffect(() => {
    if (!browsing) return undefined;
    const navigate = (e) => {
      if (e.defaultPrevented || e.metaKey || e.ctrlKey || e.altKey || e.shiftKey || e.repeat ||
          e.target?.closest?.("input, textarea, select, [contenteditable], [role=menu], [role=dialog], [role=presentation], [role=slider]")) return;
      const key = e.key.toLowerCase();
      if (["arrowleft", "arrowup", "a"].includes(key)) step(-1);
      else if (["arrowright", "arrowdown", "d"].includes(key)) step(1);
      else if (target && (key === "e" || (key === "enter" && !e.target?.closest?.("button,a,[role=button]")))) pick(target.key);
      else if (cursor && key === "escape") setCursor(null);
      else return;
      e.preventDefault();
    };
    window.addEventListener("keydown", navigate);
    return () => window.removeEventListener("keydown", navigate);
  });
  useEffect(() => { if (front && run.at !== front.key && !over) setRun((r) => (r.at === front.key ? r : call(r, front.key))); }, [front, run.at, over]);

  const people = useMemo(() => (over ? line.map(figureOf) : (stamp ? line.filter((v) => v.key !== stamp.key) : line).map(figureOf)), [line, stamp, over]);
  const seats = useMemo(() => studioSeats(tasks, 4).map((t) => (t ? { state: studioTaskWaits(t, live[t.TaskId]) ? "waiting" : "working" } : null)), [tasks, live]);
  // on a phone the card is below the office: the next one is read from its top, not from where the last one was left
  const top = useRef(null);
  useEffect(() => { if (!wide && run.at) top.current?.scrollIntoView({ block: "start" }); }, [run.at, over, wide]);
  const today = scoreNow(score), things = useMemo(() => thingsAt(score.cleared).map((t) => t.key), [score.cleared]), coming = nextThing(score.cleared);

  const dealt = (move, why = "") => {
    const v = visitor; if (!v || stamp || out.current === v.key) return;      // a send reports itself twice (decided, then sent): one person leaves once
    out.current = v.key; setNote(why); setAct({ id: ++acts.current, move, key: v.key });
    if (move) { const s = count(scoreRef.current); setScore(s); saveScore(s); sound.stamp(); }
    setStamp({ key: v.key, move, word: move ? MOVES[move].stamp : "" });
    setTimeout(() => { const r = leave(runNow.current, v, move); hold(null); out.current = ""; setRun(r); setStamp(null); if (roundOver(r, line.length - 1)) sound.round(); readPile(); }, move ? STAMP_MS : 260);
  };
  const wait = () => { if (!visitor || stamp) return; setNote(""); hold(null); setRun((r) => letWait(r, visitor.key)); };
  const stillHere = async (item) => { const rows = await readPile(); return rows?.find((i) => i.key === item.key || (item.tid && i.tid === item.tid)) || null; };
  const copy = () => navigator.clipboard.writeText(shareText(run.round, today)).then(() => { setCopied(true); setTimeout(() => setCopied(false), 1800); }).catch(() => {});

  const next = line[1] ? figureOf(line[1]).who : "", done = run.round.length, earned = over ? THINGS.find((t) => score.cleared >= t.at && score.cleared - done < t.at) : null;
  const cardW = "min(560px, 43%)";
  const icon = { color: DIM, "&:hover": { color: INK } };
  return (
    <Box data-tq-game="" ref={top} sx={{ position: "relative", scrollMarginTop: "72px", height: wide ? "calc(100vh - 84px)" : "auto", minHeight: 560, borderRadius: "14px", overflow: "hidden", display: "flex", flexDirection: "column",
      background: "radial-gradient(ellipse at 34% 46%, var(--tq-panel, #fffdfb) 0%, var(--tq-canvas, #f6f4f1) 46%, var(--tq-inset, #e9e3d8) 115%)" }}>
      <Box sx={wide ? { position: "absolute", inset: 0 } : { position: "relative", mt: "52px", height: office3D ? 226 : 12, flexShrink: 0 }}>
        <React.Suspense fallback={null}>
          {items && office3D && <GameScene people={people} selected={target?.key} seats={seats} things={things} act={act} dark={dark} active={active} right={wide ? Math.min(560, 0.43 * window.innerWidth) + 20 : 0} onPick={pick} />}
        </React.Suspense>
      </Box>

      {browsing && <Box data-tq-line-controls="" sx={{ display: "flex", alignItems: "center", gap: 0.75, p: 0.75, zIndex: 3,
        bgcolor: PANEL, border: `1px solid ${LIFT_EDGE}`, borderRadius: 2, boxShadow: wide ? LIFT : RISE,
        ...(wide ? { position: "absolute", bottom: 16, left: 18, width: office3D ? "min(450px, 48%)" : "min(450px, 85%)" } : { mx: 1.25, mb: 1 }) }}>
        <IconButton size="small" aria-label="Previous visitor" onClick={() => step(-1)}><ChevronLeft fontSize="small" /></IconButton>
        <IconButton size="small" aria-label="Next visitor" onClick={() => step(1)}><ChevronRight fontSize="small" /></IconButton>
        <Box aria-live="polite" sx={{ minWidth: 0, flex: 1 }}>
          <Typography noWrap sx={{ fontSize: 13, fontWeight: 600, color: INK }}>{target ? `${selected + 1}/${line.length} · ${figureOf(target).who}` : "Choose a visitor"}</Typography>
          <Typography noWrap sx={{ fontSize: 12, color: DIM }}>{target ? titleOf(target) || "Waiting in line" : "Arrow keys to browse · E to call"}</Typography>
        </Box>
        {target && <Button size="small" variant="contained" disableElevation onClick={() => pick(target.key)}>Call to desk</Button>}
        {target && <IconButton size="small" aria-label="Cancel selection" title="Cancel selection (Esc)" onClick={() => setCursor(null)}><CloseIcon fontSize="small" /></IconButton>}
      </Box>}
      <Box sx={{ position: "absolute", top: wide ? 18 : 12, left: wide ? 22 : 16, zIndex: 2, pointerEvents: "none" }} aria-live="polite">
        {items && <><Typography sx={{ fontSize: wide ? 26 : 21, lineHeight: 1.1, fontWeight: 600, color: INK }}>{line.length ? `${line.length} in line` : "Nobody in line"}</Typography>
          <Box sx={{ display: "flex", gap: "5px", mt: 1.1 }} role="img" aria-label={`${done} of ${ROUND} this round`}>{Array.from({ length: ROUND }, (_, n) => (
            <Box key={n} sx={{ width: 26, height: 5, borderRadius: "3px", bgcolor: n < done ? "var(--tq-success, #5f7a5f)" : "var(--tq-border-strong, #cfc8bb)", opacity: n < done ? 1 : 0.55, transition: "background-color .25s" }} />))}</Box></>}
      </Box>
      <Box sx={{ position: "absolute", top: 12, right: wide ? 16 : 10, zIndex: 3, display: "flex" }}>
        {office3D && <Tooltip title="Your office"><IconButton size="small" sx={icon} aria-label="Your office" onClick={(e) => setOffice(e.currentTarget)}><WeekendOutlinedIcon sx={{ fontSize: 20 }} /></IconButton></Tooltip>}
        <Tooltip title={sound.on ? "Sound on" : "Sound off"}><IconButton size="small" sx={icon} aria-label={sound.on ? "Turn sound off" : "Turn sound on"} onClick={sound.toggle}>{sound.on ? <VolumeUpOutlinedIcon sx={{ fontSize: 20 }} /> : <VolumeOffOutlinedIcon sx={{ fontSize: 20 }} />}</IconButton></Tooltip>
        <Tooltip title="Back to chat"><IconButton size="small" sx={icon} aria-label="Back to chat" onClick={onExit}><CloseIcon sx={{ fontSize: 20 }} /></IconButton></Tooltip>
      </Box>

      <Box inert={target ? "" : undefined} sx={wide ? { position: "absolute", zIndex: 2, right: 20, top: 58, bottom: 24, width: cardW, ...(office3D ? {} : { left: 0, right: 0, bottom: browsing ? 90 : 24, mx: "auto", width: "min(640px, 90%)" }), display: "flex", flexDirection: "column", justifyContent: "center", gap: 1.25, pointerEvents: "none", "& > *": { pointerEvents: "auto" } }
        : { position: "relative", zIndex: 2, p: 1.25, pt: 0, display: "flex", flexDirection: "column", gap: 1.25 }}>
        {note && !over && <Typography role="status" sx={{ ...rise, alignSelf: "flex-start", fontSize: 13, color: DIM, px: 0.5 }}>{note}</Typography>}
        {!items ? (failed ? <Sheet><Box sx={{ p: 3 }}><Typography sx={{ fontSize: 15, color: INK }}>The line could not be read.</Typography><Button sx={{ mt: 1.5 }} variant="contained" disableElevation onClick={readPile}>{btn("try_again")}</Button></Box></Sheet> : <CircularProgress size={22} sx={{ alignSelf: "center" }} />)
          : over ? <RoundOver run={run} today={today} earned={office3D ? earned : null} coming={office3D ? coming : null} left={line.length} copied={copied} onCopy={copy} onNext={() => { setNote(""); setRun((r) => nextRound(r)); }} onExit={onExit} />
          // ...whoever is next has their card laid out behind the one you are on, out of sight: they step up with everything on it, never a card that grows
          : visitor ? [visitor, line.find((v) => v.key !== visitor.key)].filter(Boolean).map((v, n) => <Sheet key={v.key} asleep={n > 0} going={!n && !!stamp} onBegin={n ? undefined : () => { begun.current = true; }}>
            <VisitorCard asleep={n > 0 || !active || !!target || !!stamp || !!office} onLock={n ? undefined : setLocked} onBegin={() => { begun.current = true; }} visitor={v} next={next} waiting={line.length - 1} pile={stillHere} onLeave={dealt} onWait={wait} onOpenTask={onOpenTask} onNavigate={onNavigate} />
            {!n && stamp?.word && <Stamp word={stamp.word} />}</Sheet>)
          : <Sheet><Box sx={{ p: 3.5 }}>
            <Typography component="h2" sx={{ fontSize: 22, fontWeight: 600, color: INK }}>Nobody is waiting on you.</Typography>
            <Typography sx={{ fontSize: 14.5, color: DIM, mt: 0.75 }}>{today.today ? `You dealt with ${plural(today.today, "thing")} today. ` : ""}Whoever comes next walks in by themselves.</Typography>
            <Button sx={{ mt: 2.5 }} variant="contained" disableElevation onClick={onExit}>Back to chat</Button></Box></Sheet>}
      </Box>

      <Popover open={!!office} anchorEl={office} onClose={() => setOffice(null)} anchorOrigin={{ vertical: "bottom", horizontal: "right" }} transformOrigin={{ vertical: "top", horizontal: "right" }}>
        <Box sx={{ p: 2.5, width: 290 }}>
          <Typography sx={{ fontSize: 15, fontWeight: 600, color: INK }}>Your office</Typography>
          <Typography sx={{ fontSize: 13, color: DIM, mt: 0.25, mb: 1.25 }}>{`${today.today} today, ${score.cleared} in all.${today.days > 1 ? ` ${today.days} days running.` : ""}${score.best > today.today ? ` Best day: ${score.best}.` : ""}`}</Typography>
          {THINGS.map((t) => { const got = score.cleared >= t.at; return (
            <Box key={t.key} sx={{ display: "flex", alignItems: "center", py: 0.55, fontSize: 13.5, color: got ? INK : FAINT }}>{t.name}
              <Box component="span" sx={{ ml: "auto", fontSize: 12.5, color: got ? "var(--tq-success, #5f7a5f)" : FAINT, display: "flex" }}>{got ? <CheckIcon sx={{ fontSize: 17 }} aria-label="Yours" /> : `at ${t.at}`}</Box></Box>); })}
        </Box>
      </Popover>
    </Box>
  );
}

function Sheet({ children, going = false, asleep = false, onBegin }) {
  return <Box aria-hidden={asleep || undefined} onPointerDownCapture={onBegin} onKeyDownCapture={onBegin} sx={{ ...(asleep ? { visibility: "hidden" } : rise), position: asleep ? "absolute" : "relative", left: 0, right: 0, display: "flex", flexDirection: "column", minHeight: 0, maxHeight: "100%", bgcolor: PANEL, border: `1px solid ${BORDER}`, borderRadius: "16px", overflow: "hidden", boxShadow: "var(--tq-lift, 0 8px 24px rgba(38,37,33,.14))",
    pointerEvents: going || asleep ? "none !important" : undefined, transition: "opacity .18s ease-in .43s, transform .19s ease-in .43s", ...(going ? { opacity: 0, transform: "translateX(-34px)" } : {}) }}>{children}</Box>;
}

const Stamp = ({ word }) => <Box aria-hidden="true" data-tq-stamp="" sx={{ position: "absolute", inset: 0, display: "grid", placeItems: "center", bgcolor: "rgb(var(--tq-panel-rgb, 255 253 251) / .55)" }}>
  <Box sx={{ px: 2.5, py: 0.9, border: "3px solid var(--tq-success, #4c6e50)", borderRadius: "10px", color: "var(--tq-success, #4c6e50)", bgcolor: PANEL, fontSize: 34, lineHeight: 1.15, fontWeight: 600, transform: "rotate(-6deg)",
    "@keyframes tqStamp": { from: { opacity: 0, transform: "rotate(-6deg) scale(1.7)" }, "70%": { opacity: 1, transform: "rotate(-6deg) scale(.96)" }, to: { transform: "rotate(-6deg)" } }, animation: "tqStamp .2s cubic-bezier(.3,0,.6,1)", "@media (prefers-reduced-motion: reduce)": { animation: "none" } }}>{word}</Box></Box>;

function RoundOver({ run, today, earned, coming, left, copied, onCopy, onNext, onExit }) {
  const n = run.round.length, kinds = new Set(run.round.map((r) => r.move)).size;
  const says = [kinds > 1 && `${roundSays(run.round).replace(/^./, (c) => c.toUpperCase())}.`, today.today > n && `${today.today} today.`].filter(Boolean).join(" ");
  return <Sheet><Box sx={{ p: 3.5, overflowY: "auto" }}>
    <Typography component="h2" sx={{ fontSize: 24, lineHeight: 1.25, fontWeight: 600, color: INK }}>{left ? `${n} dealt with.` : "The line is empty."}</Typography>
    {says && <Typography sx={{ fontSize: 14.5, color: DIM, mt: 0.5 }}>{says}</Typography>}
    <Box sx={{ mt: 2, borderTop: `1px solid ${BORDER}` }}>{run.round.map((r, i) => (
      <Box key={`${r.key}${i}`} sx={{ display: "flex", gap: 2, py: 1.05, borderBottom: `1px solid ${BORDER}`, fontSize: 13.5 }}>
        <Box component="span" sx={{ color: INK, minWidth: 0, overflow: "hidden", textOverflow: "ellipsis", whiteSpace: "nowrap" }}>{r.title}</Box>
        <Box component="span" sx={{ ml: "auto", color: "var(--tq-success, #4c6e50)", fontWeight: 600, whiteSpace: "nowrap" }}>{MOVES[r.move].stamp}</Box></Box>))}</Box>
    {(earned || coming) && <Typography sx={{ fontSize: 14, color: earned ? INK : DIM, fontWeight: earned ? 600 : 400, mt: 2 }}>{earned ? `${earned.name} is new in your office.` : `${coming.name} for your office after ${coming.at - today.cleared} more.`}</Typography>}
    <Box sx={{ display: "flex", gap: 1, mt: 2.5, flexWrap: "wrap" }}>
      {left > 0 && <Button variant="contained" disableElevation onClick={onNext}>{left >= ROUND ? `Next ${ROUND}` : `Last ${left}`}</Button>}
      <Button variant={left ? "outlined" : "contained"} disableElevation onClick={onExit}>{left ? "Stop here" : "Back to chat"}</Button>
      <Button sx={{ color: DIM, ml: "auto" }} title="Counts only. No names or subjects" onClick={onCopy}>{copied ? "Copied it" : "Copy result"}</Button>
    </Box></Box></Sheet>;
}
