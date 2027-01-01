// THE STEPS OF SETTING SOMETHING UP, ONE LOOK EVERYWHERE (the owner, 2026-12-31: "like we have numbers on each card the steps to walk though connecting ... the ai cards should be
// teh same things. All the stesp required to make the ai work should be in steps. any failures will be on that step"): numbered, in order, on one page. The one it is on is lit, or
// spins while Taskuary works on it, with its button and its words under it; one that failed says why there. A picked AI, an AI card's key, WhatsApp's pairing - and, by its
// number alone (StepMark), the steps of every connection's card.
import React from "react";
import { Box, CircularProgress, Typography } from "@mui/material";
import { BORDER, DIM, INK, PANEL } from "./theme.jsx";

const BAD = "var(--tq-danger, #9b2c2c)", GOOD = "var(--tq-success, #47654a)", SAID = { done: "done", now: "now", bad: "did not finish", todo: "still to do", later: "later", kept: "left as it was" }, SIZE = 24;

export const StepMark = ({ n, state, running = false }) => (
  <Box aria-hidden="true" sx={{ width: SIZE, height: SIZE, position: "relative", boxSizing: "border-box", borderRadius: "50%", display: "grid", placeItems: "center", fontSize: 12.5, fontWeight: 700, lineHeight: 1, flexShrink: 0,
    border: "1.5px solid", borderColor: running ? "transparent" : { bad: BAD, now: INK, done: GOOD }[state] || BORDER, color: { bad: "#fff", now: running ? INK : PANEL, done: "#fff" }[state] || DIM,
    bgcolor: running ? "transparent" : { bad: BAD, now: INK, done: GOOD }[state] || "transparent" }}>
    {running && <CircularProgress size={SIZE} thickness={3} sx={{ position: "absolute", inset: 0 }} />}{{ done: "✓", bad: "!" }[state] || n}</Box>);

// `rows`: [{key, label, state, body, why, running}] - `running` its own where it differs from the list's, `body` stands under its step whatever its state, `children` under the one it is on, `why` under the one that failed
export default function NumberedSteps({ rows, running = false, children = null }) {
  return (
    <Box component="ol" data-tq-setup-steps="" sx={{ listStyle: "none", m: 0, p: 0, width: "100%" }}>
      {rows.map(({ key, label, state, body = null, why = "", running: spins = running }, i) => {
        const on = state === "now" || state === "bad", under = (on && children) || body || why;
        return <Box component="li" key={key} data-tq-setup-step={key} data-state={state} aria-current={on ? "step" : undefined}
          sx={{ display: "grid", gridTemplateColumns: `${SIZE}px minmax(0, 1fr)`, columnGap: 1.5, position: "relative", pb: i < rows.length - 1 ? 2 : 0,
            "&:not(:last-child)::before": { content: '""', position: "absolute", left: SIZE / 2 - 0.5, top: SIZE + 4, bottom: 4, width: "1px", bgcolor: BORDER } }}>
          <StepMark n={i + 1} state={state} running={on && spins} />
          <Typography component="div" sx={{ fontSize: 14.5, lineHeight: `${SIZE}px`, fontWeight: on ? 600 : 400, color: on || state === "done" ? INK : DIM }}>{label}
            <Box component="span" sx={{ position: "absolute", width: 1, height: 1, overflow: "hidden", clipPath: "inset(50%)" }}> ({SAID[state]})</Box></Typography>
          {under && <Box sx={{ gridColumn: 2, pt: 1, pb: 0.5, minWidth: 0, display: "flex", flexDirection: "column", gap: 1.25 }}>
            {why && <Typography role="alert" data-tq-step-why="" sx={{ fontSize: 14, lineHeight: 1.5, color: BAD, overflowWrap: "anywhere" }}>{why}</Typography>}
            {body}{on && children}</Box>}
        </Box>;
      })}
    </Box>
  );
}
