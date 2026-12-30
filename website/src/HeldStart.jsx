// AN UNTRUSTED SENDER'S TASK IS WORKED BY NO AGENT, AND SAYS SO WITH ITS ONE WAY ON (the owner, 2026-11-11): the chat shows what came in, this
// one plain line why nothing is working on it (origin.hold, the list's `hold`), and one lit action - Trust <sender>. The press records the
// trust and starts the agent as any task's (server.task_trust); what waited by the box is handed over with it. No "Run anyway": an agent
// either works a sender's words or it does not.
// ...THE LINE AND ITS TRUST STAND TOGETHER AT THE TOP OF THE CHAT (the owner, 2026-12-24), so the task's row draws it only while
// this line does not: a turn at work, the chat not read yet, its pane folded (trustStart rowTrust). On a phone the row, always on screen, keeps it (`onRow`,
// taskMoves.js trust; walk 14, 2026-11-24) and the line names it. A watched task is nobody's work for him: its Trust stands here unlit (`quiet`). ...NEVER IN THE TRANSCRIPT (cards-stay A8): it is the task's state, not a row
import React, { useState } from "react";
import { Box, Button, CircularProgress, Typography } from "@mui/material";
import { TRUST_PRESS, trustTask } from "./trustTask.js";
import { heldPointer } from "./strangerLine.js";
import { cleanText } from "./ui.jsx";
export default function HeldStart({ taskId, hold, onChanged, onRow = false, quiet = false, does = null, onOpenTask = null }) {
  const [busy, setBusy] = useState(false), [err, setErr] = useState("");
  const trust = async () => {
    setBusy(true); setErr("");
    try { await trustTask(taskId, "", hold.seen, does?.starts); onChanged?.(); }
    catch (e) { setErr(e?.response?.data?.detail || "It was not trusted - try again."); onChanged?.(); }
    finally { setBusy(false); }
  };
  // ...under all it does, where it does more than its line says (MetaChat): nobody presses it before the last of that
  const press = !onRow && <Button size="small" variant={quiet ? "outlined" : "contained"} disableElevation disabled={busy} onClick={trust} data-tq-trust-sender="" {...TRUST_PRESS}
    startIcon={busy ? <CircularProgress size={12} color="inherit" /> : null} sx={{ flexShrink: 0, fontSize: 12.5, minHeight: 30, textTransform: "none", ...(does ? { mt: 1.25 } : {}) }}>
    {busy ? "Starting…" : hold?.person || "Trust them"}</Button>;
  // The optimistic turn hides the note while Trust is pending. Keep this component mounted so a refusal survives.
  if (!hold) return null;
  return (
    <Box data-tq-held-start="" className="tq-aui-summary" sx={{ flex: "0 1 auto", minHeight: 0, overflowY: "auto", px: 2.25, py: 1.25, borderBottom: "1px solid var(--tq-border, #e4e0d9)" }}>
      <Box sx={{ display: "flex", alignItems: "center", columnGap: 1.5, rowGap: 0.75, flexWrap: "wrap" }}>
        <Typography sx={{ flex: "1 1 260px", minWidth: 0, fontSize: 13.5, color: "var(--tq-text, #292824)" }}>{hold.line}{onRow ? ` ${heldPointer(hold)}` : ""}</Typography>
        {!does && press}
      </Box>
      {/* ...what they wrote, there to judge them by where the mail itself is not on the page */}
      {does?.wrote?.length > 0 && <Box component="details" data-tq-trust-wrote="" sx={{ fontSize: 13.5, mt: 0.75, "& summary": { cursor: "pointer", fontWeight: 500 } }}><summary>What they wrote</summary>
        {does.before > 0 && <Box sx={{ mt: 0.75, color: "var(--tq-faint, #8a857b)" }}>{does.before} earlier {does.before === 1 ? "message is" : "messages are"} in the task.</Box>}
        {does.wrote.map((m, i) => <Box key={i} sx={{ whiteSpace: "pre-wrap", overflowWrap: "anywhere", maxHeight: 260, overflowY: "auto", mt: 0.75, pl: 1.5, borderLeft: "2px solid var(--tq-border, #e4e0d9)" }}>{does.wrote.length > 1 && <b>{m.who}: </b>}{cleanText(m.text)}{m.cut && <Box sx={{ color: "var(--tq-faint, #8a857b)" }}>… The rest is in the task.</Box>}</Box>)}</Box>}
      {/* ...`does`: all the same press does, where it is asked once for all of it (MetaChat): whom else it trusts, and the other tasks it starts - those and no others */}
      {does?.people?.length > 0 && <Typography sx={{ fontSize: 13.5, mt: 0.75 }} data-tq-trust-people="">This also trusts {does.people.join(", ")}, whose words are on it too.</Typography>}
      {does?.starts?.length > 0 && <Typography component="div" sx={{ fontSize: 13.5, mt: 0.75, "& ul": { m: 0, pl: 2.25 } }} data-tq-trust-also="">This also starts {does.starts.length === 1 ? "their other task" : `their ${does.starts.length} other tasks`}:
        <ul>{does.starts.map((x, i) => <li key={x.tid ?? i}>{onOpenTask && x.tid ? <Box component="button" type="button" data-tq-trust-opens={x.tid} onClick={() => onOpenTask(x.tid)} sx={{ border: 0, p: 0, bgcolor: "transparent", font: "inherit", color: "var(--tq-link, #41525f)", cursor: "pointer", textAlign: "left", textDecoration: "underline", textUnderlineOffset: "3px" }}>{x.title}</Box> : x.title}</li>)}</ul></Typography>}
      {hold.after && <Typography variant="caption" sx={{ display: "block", color: "var(--tq-faint, #8a857b)", mt: 0.5, ...(does ? { fontSize: 13.5, color: "inherit", mt: 0.75 } : {}) }} data-tq-trust-after="">{hold.after}</Typography>}
      {does && press}
      {err && <Typography role="alert" variant="caption" sx={{ display: "block", color: "var(--tq-danger, #8a3646)", mt: 0.5 }}>{err}</Typography>}
    </Box>);
}
