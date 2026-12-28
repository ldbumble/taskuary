// A QUEUED START, said the same way wherever the task shows (T10, the owner, 2026-09-25). It read "starts by itself
// when it can" on a start that had already failed, and neither page offered the Retry or Cancel the server has had
// since PW-087. What it waits for, or why it could not start - and the two moves.
import React, { useState } from "react";
import { Box, Button, Typography } from "@mui/material";
import api from "./api";
import { ALERT, ROLES } from "./theme.jsx";
import { fmtTime12 } from "./dates.js";
import { openSetup } from "./setupSteps.js";
import { openAppLink } from "./appLinks.js";

// A START THAT WAITS ON SETUP (the owner, 2026-12-07: "nothing should work until setup no?"): no agent starts before Setup's Agent sandbox step
// is done, so it says so and its one lit move is that step - never "couldn't start", never a try that cannot go
export const SETUP_WAIT = "I'm waiting for Setup - the agent sandbox isn't set up yet. I start by myself once it is.";
// ...and A START THAT WAITS ON HIS AI (its connector, its sign-in, its card: general.waits_fix) lights the press that clears it, its line the why
export const FixMove = ({ fix, sx = {} }) => <Button size="small" variant="contained" disableElevation data-tq-queued-fix=""
  onClick={(e) => { e.stopPropagation(); openAppLink(fix.href); }} sx={{ fontSize: 11.5, minHeight: 0, py: 0.25, px: 1, flexShrink: 0, ...sx }}>{fix.label}</Button>;
export const SetupMove = ({ sx = {} }) => <Button size="small" variant="contained" disableElevation data-tq-setup-move=""
  onClick={(e) => { e.stopPropagation(); openSetup("wall"); }} sx={{ fontSize: 11.5, minHeight: 0, py: 0.25, px: 1, flexShrink: 0, ...sx }}>Set up</Button>;

// `line`: A CHAT TASK'S ONE LINE (the owner, 2026-11-06): over the chat it is a line and its Cancel - "Waiting its turn - starts by itself when a
// slot frees up" - and a start that failed says so, its retry what is typed in the box below (never a Start now of its own)
export default function QueuedStart({ taskId, queued, onChanged, compact = false, line = false }) {
  const [busy, setBusy] = useState(""), [err, setErr] = useState("");
  if (!queued) return null;
  const failed = queued.state === "failed", retrying = queued.state === "retrying", ranked = queued.value != null;
  const waiting = queued.wait === "starting" ? "The agent is starting."
    : queued.behind ? `Waiting on ${queued.behind}.`
    : ranked ? "Queued by priority. The agent will start automatically."
    : queued.wait === "capacity" ? "All agent slots are busy. The agent will start when one is free."
    : "Queued to start automatically.";
  // a SETUP error ("unknown agent") fails every Start the same way - Start now is not the fix, and must not be offered as one
  const setup = failed && queued.permanent, onSetup = !!queued.setup && !failed, fix = !failed && !onSetup && queued.fix?.href ? queued.fix : null;
  // a start that failed and will try again read "Waiting for a free agent slot"; and the reason was the raw exception -
  // its first line, cut short, is the part a person reads (the whole of it stays on hover)
  const why = String(queued.lastError || "").split("\n")[0].slice(0, 140), whyLine = why && why[0].toUpperCase() + why.slice(1);
  const at = retrying && queued.nextAt ? fmtTime12(queued.nextAt) : "";
  const act = (e, what) => {
    e.stopPropagation();
    setBusy(what); setErr("");
    (what === "retry" ? api.post(`/api/tasks/${taskId}/dispatch/retry`) : api.delete(`/api/tasks/${taskId}/dispatch`))
      .then(() => onChanged?.())
      .catch((x) => setErr(x?.response?.data?.detail || "That did not go through."))
      .finally(() => setBusy(""));
  };
  const c = failed ? { bg: "var(--tq-inset, #f3e7e9)", bd: ALERT, ink: ALERT } : { bg: ROLES.working.tint, bd: ROLES.working.solid, ink: ROLES.working.ink };
  // ...SAID IN THE CHAT BY THE AGENT (the owner, 2026-11-08: "this should not be on top of the chat but in the chat as the agent talking to
  // you"): the line is the agent's own turn in the stream, in its own voice, with its Cancel beside it
  if (line) return (
    <Box data-tq-queued-line={queued.state || "waiting"} onClick={(e) => e.stopPropagation()} sx={{ display: "flex", alignItems: "baseline", gap: 1, flexWrap: "wrap", minWidth: 0 }}>
      <Typography title={queued.lastError || ""} sx={{ flex: "1 1 auto", minWidth: 0, fontSize: 14, color: failed ? "var(--tq-danger, #8a3646)" : "inherit" }}>
        {failed ? `I couldn't start - ${why || "I ran out of tries"}. Type below and I'll try again.`
          : onSetup ? SETUP_WAIT
          : fix ? queued.lastError
          : queued.waitingForSetup ? "I couldn't start yet. I'm waiting for setup."
          : retrying ? `I couldn't start yet - I'll try again${at ? ` at ${at}` : " shortly"}.`
          : waiting}</Typography>
      {onSetup && <SetupMove />}
      {fix && <FixMove fix={fix} />}
      <Button size="small" disabled={!!busy} onClick={(e) => act(e, "cancel")} sx={{ fontSize: 11.5, minHeight: 0, py: 0, px: 0.75, flexShrink: 0 }}>
        {busy === "cancel" ? "Cancelling…" : "Cancel"}</Button>
      {err && <Typography variant="caption" sx={{ color: "var(--tq-danger, #8a3646)" }}>{err}</Typography>}
    </Box>);
  return (
    <Box onClick={(e) => e.stopPropagation()} sx={{ mt: 0.75, px: 1.1, py: 0.8, bgcolor: c.bg, border: `1px solid ${c.bd}55`,
      borderLeft: `3px solid ${c.bd}`, borderRadius: 1.25 }}>
      <Typography variant="caption" sx={{ color: c.ink, fontWeight: 600, display: "block", fontSize: compact ? 11 : 11.5, lineHeight: 1.4 }}>
        {failed ? "Couldn't start" : onSetup || queued.waitingForSetup ? "Waiting for Setup" : retrying ? `Couldn't start yet - trying again${at ? ` at ${at}` : " shortly"}` : queued.wait === "starting" ? "Starting" : queued.behind ? `Waiting on ${queued.behind}`
          : "Waiting its turn"}
        {!failed && queued.behindTitle ? ` — “${queued.behindTitle}”` : ""}
      </Typography>
      <Typography variant="caption" title={queued.lastError || ""} sx={{ color: c.ink, display: "block", fontSize: 11, lineHeight: 1.45, mt: 0.2 }}>
        {setup ? `${whyLine || "The agent is not set up"}. This is a setup problem, so Start fails the same way until it is fixed - check the agent and the repository this task uses.`
          : onSetup ? SETUP_WAIT
          : failed ? `${whyLine || "It ran out of tries"}. It won't try again by itself - Start now tries once more, Cancel takes it off the queue.`
          : fix ? queued.lastError
          : queued.waitingForSetup ? why || "Automatic retries have paused."
          : retrying ? `${why ? `${why}. ` : ""}Nothing to do yet - Cancel if you'd rather it didn't.`
          : waiting}
      </Typography>
      <Box sx={{ display: "flex", gap: 0.75, mt: 0.6 }}>
        {onSetup && <SetupMove sx={{ fontSize: 11, minHeight: 24, py: 0, px: 1.1 }} />}
        {fix && <FixMove fix={fix} sx={{ fontSize: 11, minHeight: 24, py: 0, px: 1.1 }} />}
        {failed && !setup && <Button size="small" variant="contained" disableElevation disabled={!!busy} onClick={(e) => act(e, "retry")}
          sx={{ fontSize: 11, minHeight: 24, py: 0, px: 1.1 }}>{busy === "retry" ? "Starting…" : "Start now"}</Button>}
        {/* ...alone it stands at the line's own left edge */}
        <Button size="small" disabled={!!busy} onClick={(e) => act(e, "cancel")}
          sx={{ fontSize: 11, minHeight: 24, minWidth: 0, py: 0, px: 1.1, ...(onSetup || fix || (failed && !setup) ? {} : { ml: -1.1 }) }}>{busy === "cancel" ? "Cancelling…" : "Cancel"}</Button>
      </Box>
      {err && <Typography variant="caption" sx={{ color: "var(--tq-danger, #8a3646)", display: "block", mt: 0.4 }}>{err}</Typography>}
    </Box>
  );
}
