// A LONG RUN'S OWN PAGE (the owner, 2026-12-08, over an hour-long job pressed from a chat: "the feedback loop for long running task we need better
// ui, probably should be its own task"): a command his press started that runs past a moment is a task of its own (serve.make_task), and this
// is its page - what runs and where, how long, how far (its output's own counter or percent, serve.progress), its last lines, Stop - and once
// it ended, its exit code, how long it took, its whole log, and what came next on the task that raised it. Everything here is the run's one
// record (serve.state), read again every beat while it runs; nothing else says what it is.
// ...ONE LAYOUT FOR ITS WHOLE LIFE (cards never change size): the progress row and the output box stand from the first frame, running or ended
import React, { useEffect, useRef, useState } from "react";
import { Box, Button, LinearProgress, Typography } from "@mui/material";
import api from "./api";
import { PHASES, barOf, runPhase, runSaid, taskRef, took } from "./reviewProposal.js";
import { RUN_DOT, RUN_INK, useRun } from "./HeldSteps.jsx";
import { outputUrl } from "./taskOutputs.js";
import { CODE_WRAP } from "./codeBox.js";
import { ALERT_INK, BORDER, DIM, FAINT, INK, PANEL } from "./theme.jsx";

const LINES = 18, LINE = 16;
export default function RunView({ tid, run: at }) {
  const { st: live, more, stop } = useRun(tid, at.run, at), st = live || at, ph = runPhase(st), bar = barOf(st);
  const [stopping, setStopping] = useState(false), out = useRef(null);
  const lines = String(st.tail || "").replace(/\s+$/, "").split("\n").slice(-200).join("\n");
  // ...the newest line in sight, as a log follows - unless he scrolled up to read
  useEffect(() => { const el = out.current; if (el && el.scrollHeight - el.scrollTop - el.clientHeight < LINE * 3) el.scrollTop = el.scrollHeight; }, [lines]);
  const press = async () => { setStopping(true); try { await stop(); } finally { setStopping(false); } };
  const log = async () => {
    const r = await api.get(outputUrl(st.tid, at.logName), { responseType: "blob" });
    const a = Object.assign(document.createElement("a"), { href: URL.createObjectURL(r.data), download: at.logName });
    a.click(); setTimeout(() => URL.revokeObjectURL(a.href), 4000);
  };
  const from = st.tid ? taskRef(st.tid) : "";
  return (<Box data-tq-run-view={st.run} data-tq-run-state={ph} sx={{ display: "flex", flexDirection: "column", gap: 1.25, p: 2, bgcolor: PANEL, border: `1px solid ${BORDER}`,
    borderRadius: 2, minHeight: 0, overflow: "hidden" }}>
    <Box sx={{ display: "flex", alignItems: "center", gap: 1, minHeight: 32 }}>
      <Typography data-tq-run-said="" sx={{ fontSize: 17, fontWeight: 700, color: RUN_INK[ph] || FAINT, whiteSpace: "nowrap" }}>{RUN_DOT[ph] || "○"} {runSaid(st, more)}</Typography>
      <Box sx={{ flex: 1 }} />
      {st.running ? <Button size="small" variant="outlined" disabled={stopping} data-tq-run-stop="" onClick={press} sx={{ color: ALERT_INK, borderColor: ALERT_INK }}>
        {stopping ? "Stopping…" : "Stop"}</Button>
        : !!at.logName && <Button size="small" variant="outlined" data-tq-run-log="" onClick={() => log().catch(() => {})}>Whole log</Button>}
    </Box>
    <Box component="pre" data-tq-run-command="" sx={{ ...CODE_WRAP, m: 0, p: 1, fontSize: 12, color: INK, bgcolor: "var(--tq-inset, #f6f4f1)", borderRadius: 1, maxHeight: 72, overflowY: "auto" }}>
      {st.command}</Box>
    <Typography noWrap sx={{ fontSize: 12, color: FAINT }} title={st.cwd || ""}>
      {st.cwd ? <>In <span style={{ color: DIM, fontWeight: 600 }}>{st.cwd}</span> · </> : null}
      started {String(st.since || "").slice(11, 16)}{from ? <> from <a href={`#task=${st.tid}`} data-tq-run-from={st.tid}>{from}</a> on your press</> : null}
      {ph !== "running" && st.secs != null ? ` · ran ${took(st.secs)}` : ""}</Typography>
    <Box sx={{ display: "flex", alignItems: "center", gap: 1, height: 20 }}>
      <LinearProgress data-tq-run-bar={bar.variant} variant={bar.variant} value={bar.value} sx={{ flex: 1, height: 6, borderRadius: 3,
        "& .MuiLinearProgress-bar": { bgcolor: ph === "running" ? "var(--tq-success, #47654a)" : RUN_INK[ph] || FAINT } }} />
      <Typography data-tq-run-progress="" sx={{ fontSize: 12, color: DIM, minWidth: 120, textAlign: "right", whiteSpace: "nowrap" }}>{bar.label}</Typography>
    </Box>
    <Box component="pre" ref={out} data-tq-run-tail="" sx={{ m: 0, p: 1, fontSize: 11.5, lineHeight: `${LINE}px`, color: DIM, bgcolor: "var(--tq-inset, #f6f4f1)", borderRadius: 1,
      height: LINES * LINE + 16, boxSizing: "border-box", overflowY: "auto", whiteSpace: "pre-wrap", overflowWrap: "anywhere" }}>{lines || "Nothing printed yet."}</Box>
    {/* ...WHAT CAME NEXT: how it ended went to the agent of the task that raised it, which goes on there */}
    <Typography data-tq-run-next="" sx={{ fontSize: 12.5, color: DIM, minHeight: 20 }}>
      {ph === "running" ? `When it ends, ${from || "the task that started it"}'s agent hears how it went and goes on from there.`
        : <>{PHASES[ph]}{st.exit != null ? ` with exit ${st.exit}` : ""} - {from ? <><a href={`#task=${st.tid}`}>{from}</a>'s agent was told and goes on there.</> : "its agent was told."}</>}
    </Typography>
  </Box>);
}
