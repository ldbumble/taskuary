// THE FIRST TASK, ON SETUP'S LAST PAGE (firsttask.py): what somebody asked, what the agent did about it and what came of it, down one line - it lands
// there a part at a time. Read only: the reply is sent, and the question answered, on the task itself, where its card stands.
import React from "react";
import { Box, Typography } from "@mui/material";
import CheckIcon from "@mui/icons-material/Check";
import HelpOutlineIcon from "@mui/icons-material/HelpOutline";
import ReplyIcon from "@mui/icons-material/Reply";
import TaskAltIcon from "@mui/icons-material/TaskAlt";
import { DIM, FAINT, INK } from "./theme.jsx";
import { Md } from "./md.jsx";
import { HeadMark } from "./SourceMark.jsx";
import { LINES, stepsSaid } from "./firstTask.js";
import { ago, plural } from "./timeWords.js";

const LINE = "var(--tq-border, #ddd5c6)", GOOD = "var(--tq-success, #47654a)", PANEL = "var(--tq-panel, #fff)";
// a laptop's window: a little less of each part, so the press is on the screen without a scroll - and in a very short one, who asked and what came of it
const SHORT = "@media (max-height: 820px)", LOW = "@media (max-height: 760px)";
const land = (n) => ({ "@media (prefers-reduced-motion: no-preference)": { animation: `tq-first-in .55s cubic-bezier(.2, .7, .2, 1) ${n * 0.13}s both` } });

// one stop on the thread: its mark, the thread on to the next one, and what stands there
const Stop = ({ mark, last = false, step = false, n, gap = 2, children }) => (
  <Box sx={{ position: "relative", display: "grid", gridTemplateColumns: "22px minmax(0, 1fr)", columnGap: 1.5, ...(step ? { [LOW]: { display: "none" } } : {}), ...land(n) }}>
    {!last && <Box aria-hidden sx={{ position: "absolute", left: "10.5px", top: 11, bottom: -11, width: "1px", bgcolor: LINE }} />}
    <Box aria-hidden sx={{ height: 22, display: "grid", placeItems: "center", color: DIM, position: "relative", "& > *": { bgcolor: PANEL, boxShadow: `0 0 0 1px ${PANEL}`, borderRadius: "50%" }, "& .tq-aui-head-mark": { m: 0 } }}>{mark}</Box>
    <Box sx={{ minWidth: 0, pb: last ? 0 : gap }}>{children}</Box>
  </Box>
);
// a step at hand is an open ring, one done a tick: only the work as a whole breathes
const Ring = () => <Box sx={{ width: 7, height: 7, borderRadius: "50%", boxSizing: "border-box", border: `1.5px solid ${GOOD}` }} />;
const Tick = ({ on }) => (on ? <span><Box sx={{ width: 7, height: 7, borderRadius: "50%", bgcolor: GOOD, animation: "tq-breathe 1.8s ease-in-out infinite", "@media (prefers-reduced-motion: reduce)": { animation: "none" } }} /></span>
  : <CheckIcon sx={{ fontSize: 15, color: GOOD }} />);
// words longer than their sheet fade out at its foot; ones that fit stand whole
const more = (el) => el?.toggleAttribute("data-more", el.scrollHeight > el.clientHeight + 1);
const FADE = "linear-gradient(#000 calc(100% - 20px), transparent calc(100% + 4px))";
const line = { fontSize: 13.5, lineHeight: "22px" }, words = { fontSize: 14, lineHeight: 1.55, color: INK, overflowWrap: "anywhere" };

export default function FirstTask({ t }) {
  const { rows, before } = stepsSaid(t), live = t.state === "working" || t.state === "next", n = rows.length + (before ? 1 : 0);
  const kept = React.useRef(live), room = (h) => h + (LINES - n) * 28;     // a page that opened on the finished work has no room to keep
  if (live) kept.current = true;
  const reply = t.state === "ready" && t.card?.text, plain = reply || t.state === "asks";
  const icon = { ready: reply ? <ReplyIcon sx={{ fontSize: 19, color: GOOD }} /> : <TaskAltIcon sx={{ fontSize: 18, color: GOOD }} />, done: <TaskAltIcon sx={{ fontSize: 18, color: GOOD }} />,
    asks: <HelpOutlineIcon sx={{ fontSize: 18, color: GOOD }} /> }[t.state] || <Tick on />;
  const label = { ready: reply ? `Your ${t.card.kind === "email" ? "email" : "reply"}` : "Ready for your OK", done: "What it found", asks: "Its question" }[t.state]
    || (t.state === "next" ? "Starting" : "Working on it");
  const body = reply ? t.card.text : t.state === "asks" ? t.card?.what : t.state === "ready" ? t.said || t.card?.what : t.state === "done" ? t.said : "";
  return (
    <Box data-tq-first-task={t.state} sx={{ width: "100%", maxWidth: 600, textAlign: "left", position: "relative", zIndex: 1, boxSizing: "border-box", bgcolor: PANEL,
      border: `1px solid ${LINE}`, borderRadius: 3, boxShadow: "0 1px 2px rgb(38 37 33 / .04), 0 18px 40px -24px rgb(38 37 33 / .28)", px: { xs: 1.75, sm: 2.75 }, py: { xs: 1.75, sm: 2.25 },
      "@keyframes tq-first-in": { from: { opacity: 0, transform: "translateY(10px)" }, to: { opacity: 1, transform: "none" } }, ...land(0) }}>
      <Stop n={1} last={t.state === "held"} mark={<HeadMark channel={t.ask.channel} />}>
        <Typography sx={{ fontSize: 13, color: FAINT, lineHeight: "22px" }}><Box component="span" sx={{ color: INK, fontWeight: 600 }}>{t.ask.who}</Box>{t.ask.at ? ` · ${ago(t.ask.at)}` : ""}</Typography>
        <Typography component="h3" sx={{ fontSize: 16.5, lineHeight: 1.35, fontWeight: 600, letterSpacing: -0.2, color: INK, m: 0, overflowWrap: "anywhere" }}>{t.title}</Typography>
        {t.ask.words && <Typography sx={{ ...words, color: DIM, mt: 0.25, display: "-webkit-box", WebkitLineClamp: 2, WebkitBoxOrient: "vertical", overflow: "hidden", [SHORT]: { WebkitLineClamp: 1 }, [LOW]: { display: "none" } }}>{t.ask.words}</Typography>}
      </Stop>
      {t.state !== "held" && <>
        {before > 0 && <Stop step n={2} gap={0.75} mark={<Tick />}><Typography sx={{ ...line, color: FAINT }}>{plural(before, "earlier step")}</Typography></Stop>}
        {rows.map((r, i) => <Stop key={r.id} step n={live ? 0 : 2 + i + (before ? 1 : 0)} gap={0.75} mark={r.running ? <Ring /> : <Tick />}>
          <Typography noWrap sx={{ ...line, color: r.running ? INK : DIM }}>{r.text}</Typography></Stop>)}
        <Stop n={live ? 1 : 2 + n} last mark={icon}>
          <Typography component="div" sx={{ ...line, fontWeight: 600, color: GOOD }}>{live ? <span className="tq-shimmer">{label}</span> : label}</Typography>
          {/* WATCHED FROM THE START, THE RESULT'S SHEET IS THERE BEFORE THE RESULT, and gives its room to the steps as they come: nothing under it moves while he watches */}
          <Box data-tq-first-result="" sx={{ mt: 0.5, [kept.current ? "height" : "maxHeight"]: room(109), [SHORT]: { [kept.current ? "height" : "maxHeight"]: room(88) }, [LOW]: { [kept.current ? "height" : "maxHeight"]: 66 }, overflow: "hidden", boxSizing: "border-box", display: "flex", flexDirection: "column",
            border: `1px solid ${live ? LINE : "transparent"}`, bgcolor: live ? "transparent" : "var(--tq-inset, #f1eee7)", borderRadius: 2, px: 1.75, py: 1.25, transition: "background-color .4s, border-color .4s" }}>
            {live && <Box sx={{ flex: 1, display: "grid", placeItems: "center", textAlign: "center", fontSize: 13, lineHeight: 1.5, color: FAINT }}>What it finds will be here. You don't have to wait for it.</Box>}
            {/* ...keyed by where the task stands: a result that comes while he watches fades in on its sheet */}
            {body && <Box key={t.state} ref={more} sx={{ minHeight: 0, overflow: "hidden", "&[data-more]": { maskImage: FADE, WebkitMaskImage: FADE }, ...words, whiteSpace: plain ? "pre-line" : undefined, ...land(kept.current ? 0 : 3 + n) }}>
              {plain ? body.replace(/\n{2,}/g, "\n") : <Md text={body} />}</Box>}
          </Box>
        </Stop>
      </>}
    </Box>
  );
}
