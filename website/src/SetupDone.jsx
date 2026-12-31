// SETUP COMPLETE (the owner, 2026-10-16: "when setup is complete confetti should come down say setup complete with big button to move
// to normal"): shown once, the first time the required steps are done - confetti falls, one big move into the day, and a quiet way to
// connect more first. A computer set to reduce motion gets the words without the confetti.
import React, { useEffect, useRef } from "react";
import { Box, Button, Typography } from "@mui/material";
import CheckIcon from "@mui/icons-material/Check";
import FirstTask from "./FirstTask.jsx";
import { noneSaid, saidOf } from "./firstTask.js";
import { DIM, INK } from "./theme.jsx";

const COLORS = ["#4f6d5a", "#c08a3e", "#8a5a83", "#4a6a8a", "#b5523b", "#d8b45a"];

// OVER THE WHOLE WINDOW, AND NEVER OVER THE WORDS (2026-12-31: it fell across the line and was cut off at the box's edge): a piece is not drawn where `keep`, what is read and pressed, stands
function Confetti({ keep }) {
  const ref = useRef(null);
  useEffect(() => {
    const c = ref.current;
    if (!c || window.matchMedia?.("(prefers-reduced-motion: reduce)").matches) return undefined;
    const ctx = c.getContext("2d"), px = window.devicePixelRatio || 1;
    const fit = () => { c.width = c.offsetWidth * px; c.height = c.offsetHeight * px; };
    fit();
    const W = () => c.width, H = () => c.height, r = Math.random;
    const bits = Array.from({ length: 160 }, () => ({ x: r() * W(), y: -r() * H(), w: (6 + r() * 6) * px, h: (3 + r() * 4) * px,
      vy: (1.5 + r() * 2.5) * px, vx: (r() - 0.5) * 1.2 * px, a: r() * 6, va: (r() - 0.5) * 0.2, col: COLORS[(r() * COLORS.length) | 0] }));
    let id, until = performance.now() + 4500;
    const tick = (t) => {
      ctx.clearRect(0, 0, W(), H());
      const boxes = [...(keep.current?.children || []), ...document.querySelectorAll(".tq-setup-dock .tq-ab")].filter((e) => e !== c).map((e) => e.getBoundingClientRect()), m = 14;
      const top = document.querySelector("[data-tq-setup-steps]")?.getBoundingClientRect().bottom || 0;          // ...and under the steps' own names
      const clear = (x, y) => y > top + 8 && boxes.every((k) => x < k.left - m || x > k.right + m || y < k.top - m || y > k.bottom + m);
      let live = 0;
      for (const b of bits) {
        b.x += b.vx + Math.sin(b.a) * 0.6; b.y += b.vy; b.a += b.va;
        if (b.y > H() && t < until) { b.y = -10; b.x = r() * W(); }   // it keeps falling for a few seconds, then lets the last ones land
        if (b.y <= H()) live += 1;
        if (!clear(b.x / px, b.y / px)) continue;
        ctx.save(); ctx.translate(b.x, b.y); ctx.rotate(b.a); ctx.fillStyle = b.col; ctx.fillRect(-b.w / 2, -b.h / 2, b.w, b.h); ctx.restore();
      }
      if (live) id = requestAnimationFrame(tick);
    };
    id = requestAnimationFrame(tick);
    window.addEventListener("resize", fit);
    return () => { cancelAnimationFrame(id); window.removeEventListener("resize", fit); };
  }, []);
  return <canvas ref={ref} data-tq-confetti="" aria-hidden="true"
    style={{ position: "fixed", inset: 0, width: "100%", height: "100%", pointerEvents: "none", zIndex: 0 }} />;
}

// `aiError`: the AI failing on the real mail. Then it is not complete: "reading and sorting your mail" with a big Go to my day stood over
// a line saying the AI was not sorting anything (the non-coder audit, 2026-10-17) - the problem, and Change AI as the one big button
// `more`: [step, label] of what is optional, a quiet press each (setupSteps.EXTRAS) - they were steps of their own in the strip, and read as more to do.
// `again`: setup reopened and done already - the same way on, without the celebration
// `task`: the first task an agent worked on (firsttask.py) - SETUP ENDS ON REAL WORK, NOT ON CONFETTI ALONE (the owner, 2026-12-25): what was asked, what the
// agent did and what came of it, with the press that opens it; undefined while it is being read, and with none to show ({state: "none"}) what came in.
// `complete`: false when he left Is this you? to be answered later - then it is not called complete
const over = { position: "relative", zIndex: 1 };
export default function SetupDone({ onDay, onMore, onTask, task, complete = true, more = [], again = false, aiError = "", onChangeAi }) {
  const keep = useRef(null);
  if (aiError) return (
    <Box data-tq-setup-done="ai-error" sx={{ minHeight: "56vh", display: "flex", flexDirection: "column", alignItems: "center",
      justifyContent: "center", gap: 2, textAlign: "center", px: 2 }}>
      <Typography component="h2" sx={{ fontSize: 30, fontWeight: 700, letterSpacing: -0.5 }}>One thing left: your AI</Typography>
      <Typography sx={{ color: DIM, fontSize: 15.5, maxWidth: 560 }}>{aiError} Pick another one - it is checked on a test email first.</Typography>
      <Button variant="contained" disableElevation size="large" onClick={onChangeAi}
        sx={{ fontSize: 18, px: 5, py: 1.5, borderRadius: 2.5, mt: 1 }}>Change AI</Button>
      <Button size="small" onClick={onDay} sx={{ color: DIM }}>Go to my day anyway</Button>
    </Box>
  );
  const has = !again && !!task?.tid, said = has ? saidOf(task) : null;
  if (!again && !task) return <Box data-tq-setup-done="reading" sx={{ minHeight: "56vh" }} />;
  return (
    <Box ref={keep} data-tq-setup-done="" sx={{ position: "relative", minHeight: "56vh", display: "flex", flexDirection: "column", alignItems: "center",
      justifyContent: "center", gap: has ? 1.75 : 2, textAlign: "center", px: { xs: 0, sm: 2 } }}>
      {!again && complete && <Confetti keep={keep} />}
      <Box sx={{ ...over, px: 1 }}>
        {has && complete && <Typography sx={{ display: "flex", alignItems: "center", justifyContent: "center", gap: 0.5, fontSize: 13, fontWeight: 600, color: "var(--tq-success, #47654a)", mb: 0.75 }}>
          <CheckIcon sx={{ fontSize: 15 }} />Setup complete</Typography>}
        <Typography component="h2" sx={{ color: INK, fontSize: has ? { xs: 24, sm: 29 } : 34, lineHeight: 1.2, fontWeight: 700, letterSpacing: -0.5, textWrap: "balance" }}>
          {has ? said.title : again ? "You're all set" : "Setup complete"}</Typography>
        <Typography role="status" sx={{ color: DIM, fontSize: 15, maxWidth: 540, mx: "auto", mt: 0.75, textWrap: "balance" }}>
          {has ? said.line : again ? "Your AI, your main source and your answers are in." : noneSaid(task)}</Typography>
      </Box>
      {has && <FirstTask t={task} />}
      <Box sx={{ ...over, display: "flex", flexWrap: "wrap", justifyContent: "center", alignItems: "center", gap: 1.25 }}>
        {has && <Button variant="contained" disableElevation size="large" onClick={() => onTask(task.tid)} data-tq-first-open=""
          sx={{ fontSize: 16, px: 4, py: 1, borderRadius: 2.5 }}>{said.press}</Button>}
        <Button variant={has ? "outlined" : "contained"} disableElevation size="large" onClick={onDay}
          sx={has ? { fontSize: 16, px: 3, py: 1, borderRadius: 2.5 } : { fontSize: 18, px: 5, py: 1.5, borderRadius: 2.5, mt: 1 }}>Go to my day</Button>
      </Box>
      <Box sx={{ ...over, display: "flex", flexWrap: "wrap", justifyContent: "center", gap: 0.5 }}>
        {more.map(([step, words]) => <Button key={step} size="small" data-tq-setup-more={step} onClick={() => onMore(step)} sx={{ color: DIM }}>{words}</Button>)}</Box>
    </Box>
  );
}
