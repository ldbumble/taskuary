// ONE CARD FOR A TURN'S HELD STEPS (the owner, 2026-11-09: "this should be one action button and one card. make it smaller and more
// combined, an action card if you can"): the steps the agent's turn had held, as one act - its title, why it waits once, the folder once, the
// steps numbered, every command under one "Show the commands", one Approve that runs them in order through the one decide door
// (the one decide door with its `steps`, shellgate.approve_steps: it stops at the first that fails and says which) and one Dismiss. Once pressed it STAYS in the
// turn (the owner, 2026-11-09: "leave the approval card in the agent turn as well with approved"): the press it took, and what came of it.
import React, { useState } from "react";
import { Box, Button, CircularProgress, Typography } from "@mui/material";
import api from "./api";
import { heldCard } from "./reviewProposal.js";
import { useVerbs } from "./actionRow.js";
import { label as btn } from "./buttons.js";
import { failLine, landed, pressSteps } from "./press.js";
import { asLive, MovedPast, PressedButton } from "./PassedCard.jsx";
import Artifact from "./Artifact.jsx";
import { safeHref } from "./shownPages.js";
import { ALERT_INK, DIM, FAINT, INK } from "./theme.jsx";

const MARK = { ran: "✓", dismissed: "✗", failed: "✗", waiting: "" };
// ...a server it names, or ("*") a tool whose sites cannot be read (presspolicy.ANY)
export const allowLabel = (aim) => (aim.server === "*" ? `Allow ${aim.tool} for this task` : `Allow ${aim.tool} to this server for this task`);
// `past`: the chat moved past it - its steps as they waited, Approve and Dismiss greyed (MovedPast)
export default function HeldSteps({ reviews, onChanged, toRow = false, past = false }) {
  const c = heldCard(past ? reviews.map(asLive) : reviews), n = c.steps.length;
  // ...WHAT IT RUNS IS ALWAYS ON THE CARD (the visual check, 2026-12-01: "What it runs" folded shut over a delete - he would press Approve on a
  // command he could not see; the owner, 2026-12-01: two cards, one title, each command folded under it - "same approval twice?")
  const [busy, setBusy] = useState(""), [err, setErr] = useState("");
  // `allow`: his "Allow <tool> to this server for this task" - this run, and that tool to that server unpressed on this task (presspolicy.allow)
  const go = async (verb, allow = false) => {
    setBusy(allow ? "allow" : verb); setErr("");
    const o = await pressSteps(api, c.waiting, verb, allow ? { allow: true } : {}), data = o.data;
    if (data?.failed) setErr(`Step ${c.steps.findIndex((s) => s.id === data.failed.review) + 1} failed: ${data.failed.error}${data.left?.length ? ` - ${data.left.length === 1 ? "the step after it was" : "the steps after it were"} not run` : ""}`);
    else if (data?.busy) setErr(data.busy);             // the agent is mid-turn in that folder: nothing ran (shellgate.mid_turn)
    else if (!data) setErr(failLine(o, "run"));        // no answer in time is "it may still be going", never "nothing was run" (press.js)
    // ...A PRESS THAT LANDED STAYS PRESSED until the re-read has the steps decided (walk 9, 2026-11-23: "running…", Approve lit again 2-7 s, then ✓)
    if (!(landed(o) && !data?.failed && !data?.busy)) setBusy("");
    onChanged?.();
  };
  const id = (v) => `${c.steps[0]?.id}:${v}`, live = !c.pressed;
  useVerbs(`held:${c.steps[0]?.id}`, live && !past ? [
    { id: id("approve"), group: "decide", tone: "p", label: btn("approve", "action"), disabled: !!busy, run: () => go("approve"), card: true },
    ...(c.aim ? [{ id: id("allow"), group: "decide", tone: "s", label: allowLabel(c.aim), disabled: !!busy, run: () => go("approve", true), card: true }] : []),
    { id: id("reject"), group: "decide", tone: "s", label: "Dismiss", disabled: !!busy, run: () => go("reject"), card: true }] : [], toRow);
  return (<MovedPast on={past}>
    <Artifact data-tq-held-steps={n} data-tq-act-state={c.pressed || "waiting"} sx={{ px: 1.5, py: 1.25 }}>
      <Typography sx={{ fontSize: 13.5, fontWeight: 700, color: INK, lineHeight: 1.3, overflowWrap: "anywhere" }}>{c.title}</Typography>
      <Typography noWrap title={c.place || c.folder} sx={{ fontSize: 11.5, color: FAINT }}>{live ? `${c.why.replace(/\.$/, "")} · in ` : "In "}
        <Box component="span" sx={{ color: DIM, fontWeight: 600 }}>{c.folder}</Box></Typography>
      {n > 1 && <Box component="ol" data-tq-held-list="" sx={{ m: 0, mt: 0.5, pl: 2.5, fontSize: 12.5, color: INK, lineHeight: 1.5 }}>
        {c.steps.map((s) => <li key={s.id} data-tq-held-step={s.state}><span style={{ color: s.state === "dismissed" ? FAINT : INK }}>{s.text}</span>
          {MARK[s.state] && <span style={{ color: s.state === "ran" ? "var(--tq-success, #47654a)" : s.state === "failed" ? ALERT_INK : FAINT, marginLeft: 6 }}>{MARK[s.state]}</span>}</li>)}</Box>}
      {/* ...a read outside the task's folders has no command to show (readgate.py) */}
      {/* ...A LONG COMMAND SCROLLS IN ITS OWN BOX (the card round, 2026-11-12: a 60-line query opened to 1047 px - the card's title and why went
          off the top of the chat, and its Approve stood a screen under them) */}
      {c.steps.some((s) => s.command) && <Box component="pre" data-tq-held-commands="" tabIndex={0} sx={{ m: 0, mt: 0.4, p: 0.75, bgcolor: "var(--tq-inset, #f6f4f1)", borderRadius: 1, fontSize: 11.5, color: DIM, whiteSpace: "pre-wrap", overflowWrap: "anywhere",
        maxHeight: 220, overflowY: "auto" }}>
        {c.steps.map((s, i) => `${n > 1 ? `${i + 1}. ` : ""}${s.command}`).join("\n")}</Box>}
      <Box sx={{ display: "flex", alignItems: "center", gap: 0.75, mt: 0.6, flexWrap: "wrap" }}>
        {live ? <>
          <Button size="small" variant="contained" disableElevation data-tq-held-approve="" disabled={!!busy} onClick={() => go("approve")}
            startIcon={busy === "approve" ? <CircularProgress size={12} color="inherit" /> : null}>
            {busy === "approve" ? "running…" : btn("approve", "action")}</Button>
          {c.aim && <Button size="small" variant="outlined" data-tq-held-allow="" disabled={!!busy} onClick={() => go("approve", true)}
            title={`Runs this now, and later runs of ${c.aim.tool}${c.aim.server === "*" ? "" : ` against ${c.aim.server}`} in this task without asking - take it back in Settings, under Agent permissions`}>
            {busy === "allow" ? "running…" : allowLabel(c.aim)}</Button>}
          <Button size="small" disabled={!!busy} data-tq-held-dismiss="" onClick={() => go("reject")} sx={{ color: ALERT_INK }}>Dismiss</Button>
          {!!c.said && <Typography sx={{ fontSize: 11.5, color: FAINT }}>{c.said}</Typography>}
        </> : <>
          {/* ...the press it took, drawn pressed, and what came of it on the same line */}
          <PressedButton pressed={c.pressed} />
          <Typography data-tq-act-done="" sx={{ fontSize: 12, color: DIM, overflowWrap: "anywhere" }}>{c.said}
            {c.url && <> · <a href={safeHref(c.url)} target="_blank" rel="noreferrer">{c.url.replace(/^https?:\/\//, "").slice(0, 70)}</a></>}</Typography>
        </>}
      </Box>
      {/* ...the step that failed on an earlier press says so after a reload too (heldCard's error, read off the review) */}
      {/* ...IN THE CARD'S OWN SENTENCE, the same at the press as after a reload (the card round, 2026-11-12: the press's own line read "Step 1
          failed: The held step failed: ..." over a single step, and "It failed: ..." once the page was read again) */}
      {(err || (!busy && (live || c.pressed === "failed") && c.error)) && <Typography role="alert" sx={{ mt: 0.5, fontSize: 12, color: ALERT_INK }}>{(!busy && c.error) || err}</Typography>}
    </Artifact></MovedPast>
  );
}
