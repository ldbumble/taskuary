// WHAT IT TAKES TO GET A PICKED AI WORKING, IN ORDER AND ON ONE PAGE (the owner, 2026-12-31, over a sign-in that read as a fault in red: "it should just be the normal
// steps ... make the spinning thing in same page in order"): what is done, the one it is on - at work, or his - and what is left. Its button or its words stand under its own step.
import React from "react";
import { Box, CircularProgress, Typography } from "@mui/material";
import { BORDER, DIM, FAINT, INK } from "./theme.jsx";

const BAD = "var(--tq-danger, #9b2c2c)", SAID = { done: "done", now: "now", bad: "did not finish", todo: "still to do", later: "later" };
const Mark = ({ state, running }) => (state === "now" && running ? <CircularProgress size={16} />
  : <Box aria-hidden="true" sx={{ width: 18, height: 18, boxSizing: "border-box", borderRadius: "50%", display: "grid", placeItems: "center", fontSize: 11, fontWeight: 700, lineHeight: 1,
    border: `1.5px solid ${state === "bad" ? BAD : state === "now" ? INK : state === "done" ? DIM : BORDER}`, color: state === "bad" ? BAD : DIM }}>{{ done: "✓", bad: "!" }[state] || ""}</Box>);

export default function AiSteps({ rows, running = false, children = null }) {
  return (
    <Box component="ol" data-tq-ai-steps="" sx={{ listStyle: "none", m: 0, p: 0, display: "flex", flexDirection: "column", gap: 1.25, width: "100%" }}>
      {rows.map(({ key, label, state }) => {
        const on = state === "now" || state === "bad";
        return <Box component="li" key={key} data-tq-ai-step={key} data-state={state} aria-current={on ? "step" : undefined} sx={{ display: "grid", gridTemplateColumns: "20px minmax(0, 1fr)", columnGap: 1.25, alignItems: "center" }}>
          <Mark state={state} running={running} />
          <Typography sx={{ fontSize: 14, fontWeight: on ? 600 : 400, color: on ? INK : state === "done" ? DIM : FAINT }}>{label}
            <Box component="span" sx={{ position: "absolute", width: 1, height: 1, overflow: "hidden", clipPath: "inset(50%)" }}> ({SAID[state]})</Box></Typography>
          {on && children && <Box sx={{ gridColumn: 2, pt: 1, pb: 0.5 }}>{children}</Box>}
        </Box>;
      })}
    </Box>
  );
}
