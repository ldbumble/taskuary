import { CopyBlock } from "./CopyCorner.jsx";
import { AccessHistory, disclosure, SystemScope } from "./SystemAccess.jsx";
import { folderLine } from "./systemAccess.js";
import { useEffect, useRef, useState } from "react";
import { Box, LinearProgress, Typography } from "@mui/material";
import ReviewDecision, { ActReview, useNewestViews } from "./ReviewDecision.jsx";
import { cardOf, isCardReview } from "./actionCard.js";
import { aboutOf, bulkBar, countOf, drawnRow, firstOfAct, newest, pressOf, rowOf, rowOpens, running, sharedWhy, tabsOf, unsure } from "./bulkCard.js";
import { hint as btnHint, label as btn } from "./buttons.js";
import { rowState } from "./cardView.js";
import { MovedPast } from "./PassedCard.jsx";
import { CardLine, InBulk, ReviewCard, workWord } from "./Artifact.jsx";
import { DIM, FAINT } from "./theme.jsx";
import api from "./api";
import { onLive } from "./live.js";
import { savedBatch, MOVED_ERROR, SAVE_ERROR } from "./heldEdits.js";

// WHAT ONE CALL RAISED TOGETHER IS ONE CARD (the owner, 2026-11-26; taskuary/cardqueue.py sets): DIFFERENT acts - the same post for X, for Reddit,
// for LinkedIn - are a tab each in the one frame (CardLine), each tab the card of its own act with its own press; the server says which
// (a row's `Tab`), never a count.
// MANY OF ONE ACT IS THE SAME CARD WITH ITS ROWS (bulkCard.js, taskuary/bulkcard.py): the count, a row each - whom or what it goes to, its one line,
// what to check - with a tick box; the first few opened in their own card to review; one press does every ticked one, each by its own road, and a
// bar IN the card says how far it is, failures counted as they come, Stop for the rest. Its agent hears the run once.
const SAMPLE = 2;      // ...review a few: the first ones stand open in their single form
// `step`: the step held on the browser road of one of its tabs (chatlog.advance) - drawn on that tab's own card, its next press
// `run`: its run as its card's row serves it (chatlog.serve: where it stands and its counts, off the rows themselves)
export default function BulkReview({ rows = [], run: served = null, tid, onChanged, past: given = false, step = null }) {
  useNewestViews();
  const key = rows[0]?.Batch, [pushed, setRun] = useState(null), [skip, setSkip] = useState(() => new Set()), [open, setOpen] = useState(() => new Set());
  const [busy, setBusy] = useState(false), [err, setErr] = useState(null);
  // ...HOW FAR IT IS IS PUSHED AS EACH ITEM LANDS (bulkcard._push: the count rides the wake-up): the bar draws from it - no poll, no read of its
  // own, and the rows come with the task's one read as every write to it does. The socket back (hello): only what is served is known
  const connection = useRef(0);
  useEffect(() => onLive("task-changed", (ev) => {
    if (ev?.type === "hello") { connection.current++; setRun(null); }
    // Stop can publish its snapshot after the worker has published another row or the end.
    else if (ev?.batch?.key === key) setRun(last => newest(last, ev.batch, { bothPushed: true }));
  }), [key]);
  const [stopReply, setStopReply] = useState(null);
  const current = newest(served, pushed);
  const run = stopReply?.id && stopReply.id === current?.id ? newest(current, stopReply) : current, live = running(run);
  const raw = rows.map((r) => [r, rowState(r, run)]), past = given || (!live && raw.some(([, s]) => s.aside) && !raw.some(([, s]) => s.waiting));
  const states = raw.map(([r, s]) => [r, s.aside ? { waiting: true } : s]), waiting = states.filter(([, s]) => s.waiting);
  const included = [], excluded = [];
  for (const [r] of waiting) (skip.has(r.ReviewId) ? excluded : included).push(r.ReviewId);
  const n = included.length, scope = disclosure(rows, included);
  const commands = rows.every(r => drawnRow(r).card?.action === "shell_act");
  // Run and Dismiss can both return a snapshot of a run already superseded by a retry.
  const acceptReply = (data, startedOn) => {
    if (startedOn !== connection.current) return;
    setRun(latest => latest !== pushed && latest?.id && latest.id !== run?.id && latest.id !== data.id
      ? latest : newest(latest, data));
  };
  const picked = rows.filter((r) => included.includes(r.ReviewId));
  const go = async (reusable = false, anyway = false) => {
    setBusy(true); setErr(null);
    // ...each row goes as he left it: what he typed into one is on the server before the run reads it (heldEdits.js)
    try { await savedBatch(waiting.map(([r]) => r.ReviewId));
      // ...and each row as this card drew it, held to it as one card's press is (bulkcard.unlike_drawn): a row changed since waits as changed
      const startedOn = connection.current;
      const { data } = await api.post(`/api/reviews/batch/${key}/run`, { approve_system: reusable === true, anyway, skip: excluded,
        shown: Object.fromEntries(waiting.map(([r]) => [r.ReviewId, drawnRow(r)])) });
      acceptReply(data, startedOn); }
    catch (e) {
      // The server can publish the run before its HTTP reply reaches this card.
      const detail = [MOVED_ERROR, SAVE_ERROR].includes(e?.message) ? e.message : e?.response?.data?.detail;
      setErr({ id: e?.response?.data?.run_id ?? run?.id, message: detail || "Start was not confirmed. Check the batch before trying again." });
    }
    finally { setBusy(false); onChanged?.(); }
  };
  const [stopFailed, setStopFailed] = useState(null);
  const lastStop = useRef(null);
  const [stopping, setStopping] = useState(null);
  const stop = async () => {
    lastStop.current = run.id;
    setStopping(run.id);
    setStopFailed(null);
    try {
      const { data } = await api.post(`/api/reviews/batch/${key}/cancel?run_id=${encodeURIComponent(run.id)}`);
      if (lastStop.current === run.id) setStopReply(data);
    } catch {
      if (lastStop.current === run.id) { setStopFailed(run.id); onChanged?.(); }
    } finally {
      if (lastStop.current === run.id) setStopping(null);
    }
  };
  const alertText = live && run.state === "running" && stopFailed === run.id ? "Stop was not confirmed. The batch may continue. Try again."
    : err && (err.id ?? null) === (run?.id ?? null) ? err.message : "";
  // ...HIS NO ON THE WHOLE CARD (bulkcard.dismiss): every row that waits dismissed by a single card's own Dismiss road - nothing runs or is sent
  const dismiss = async () => { setBusy(true); setErr(null);
    const startedOn = connection.current;
    try { const { data } = await api.post(`/api/reviews/batch/${key}/dismiss`); acceptReply(data, startedOn); }
    catch (e) { setErr({ id: run?.id, message: e?.response?.data?.detail || "It was not dismissed - try again" }); }
    finally { setBusy(false); onChanged?.(); } };
  const flip = (setter, id) => setter((s) => { const x = new Set(s); if (x.has(id)) x.delete(id); else x.add(id); return x; });
  // ...an item as the card of its own act: a list row opened to review, and a set's tab
  const own = (r) => (isCardReview(r) ? <ActReview row={cardOf(r)} tid={tid} onChanged={onChanged} past={past} step={step?.card === r.ReviewId ? step : null} /> : <ReviewDecision review={r} onChanged={onChanged} past={past} />);
  const shownRow = (r, i) => rowOpens(r.ReviewId, i, { open, sample: SAMPLE, first: firstOfAct(rows, i) });
  // ...the call's why, said once on its face
  const why = sharedWhy(rows);
  const items = states.map(([r, s], i) => { const w = rowOf(r); return { id: r.ReviewId, target: w.target, line: w.line, flags: w.flags, about: aboutOf(r, why), failed: s.failed || "",
    mark: s.done ? "✓" : s.failed ? "!" : "–", struck: r.Went === "left" || (!!s.waiting && skip.has(r.ReviewId)), ...(s.waiting ? { checked: !skip.has(r.ReviewId), locked: live, onCheck: () => flip(setSkip, r.ReviewId) } : {}),
      open: shownRow(r, i), onOpen: () => flip(setOpen, shownRow(r, i) ? -r.ReviewId : r.ReviewId),
      // ...while the run is at work an open row is looked at, never pressed: the run does it
      body: commands ? <CommandDetail row={r} /> : <div {...(live ? { inert: "" } : {})}><InBulk.Provider value>{own(r)}</InBulk.Provider></div> }; });
  const tabs = tabsOf(rows, run, step);
  if (tabs && !commands) return <MovedPast on={past}><CardLine tabs={tabs}>{rows.map((r) => <div key={r.ReviewId}>{own(r)}</div>)}</CardLine></MovedPast>;
  return (<MovedPast on={past}>
    <ReviewCard id={key} kind="bulk" state={live ? "going" : waiting.length ? "waiting" : "done"} data-tq-bulk-card={key} label={`${countOf(rows)} - review a few, then do them all`}
      why={why} before={<>{processBar(bulkBar(run, { total: rows.length, waiting: waiting.length, past }))}
        {!live && n > 0 && <SystemScope scope={scope} bulk />}
        {commands && <AccessHistory rows={rows} />}</>} items={items}
      // ...WHILE IT RUNS ITS PRESS READS WHAT IT IS DOING IN ITS PLACE (the owner, 2026-12-12: the pressed button turns "Sending…"), and Stop the
      // rest stands quiet where Dismiss stood - nothing comes in over the row, nothing leaves it but Stop once it ends
      press={live ? [{ id: "run", label: workWord(pressOf(rows, rows.length)), tone: "p", spin: true, disabled: true, attrs: { "data-tq-bulk-press": "" } },
          { id: "stop", label: commands ? (run.state === "cancelling" ? "Stopping..." : "Stop run") : "Stop the rest", tone: "q", keep: true, disabled: stopping === run.id || run.state === "cancelling", run: stop, attrs: { "data-tq-bulk-stop": "" } }]
        : [{ id: "run", label: scope.label || (scope.once && n ? "Approve once" : pressOf(rows, waiting.length ? n : rows.length, n ? picked : rows)), tone: "p", disabled: busy || !n, run: () => go(!!scope.label), attrs: { "data-tq-bulk-press": "" } },
          ...(scope.label ? [{ id: "once", label: "Run once", tone: "s", disabled: busy || !n, run: () => go(false) }] : []),
          ...(unsure(picked) ? [{ id: "anyway", label: btn("approve", "unknown"), tone: "s", disabled: busy, run: () => go(false, true), title: btnHint("approve", "unknown") }] : []),
          { id: "reject", label: "Dismiss", tone: "q", disabled: busy || !waiting.length, title: "Dismisses it - nothing runs and nothing is sent", run: dismiss, attrs: { "data-tq-press": "reject" } }]}
      settled={!live && !waiting.length && (states.some(([, s]) => s.done) ? "approved" : rows.every((r) => r.Status === "rejected") ? "dismissed" : states.every(([, s]) => s.failed) ? "failed" : true)}
      tail={<>{!!alertText && <Typography variant="caption" role="alert" sx={{ color: "var(--tq-danger, #7a2f3c)" }}>{alertText}</Typography>}
        {!live && excluded.length > 0 && <Typography variant="caption" sx={{ color: FAINT, ml: "auto" }}>{excluded.length} left out</Typography>}</>} />
  </MovedPast>);
}

// THE ONE CARD OF A PROCESS IS THIS BULK CARD (the owner, 2026-12-09: "the card should be a bulk card for any purpose and it can display the
// process"): its bar and one line of how far it is (bulkCard.js bulkBar, commandBar) over its rows - a bulk run's, or a command his press started
// (HeldSteps.jsx CommandRun), each a ReviewCard of kind "bulk" with this bar
// ...ITS BAR HAS ITS ROOM FROM THE FIRST FRAME (the owner, 2026-11-26: nothing on a card moves at his press - the rows dropped 37 px as the bar came
// in over them): kept empty and unseen until the run begins
// ...AND THAT ROOM IS THE BAR AT NOTHING, never a blank band (the card gallery, 2026-12-11: 37 px of nothing under the card's note read as a gap
// in the card): its empty track and "0 of 3", quiet, until the run fills it
export const processBar = (bar) => <Box {...(bar.shown ? { "data-tq-bulk-progress": "" } : { "data-tq-bulk-room": "" })} sx={{ mb: 1 }}>
  <LinearProgress variant={bar.value == null ? "indeterminate" : "determinate"} value={bar.value ?? 0} sx={{ height: 6, borderRadius: 3, ...(bar.shown ? {} : { opacity: 0.6 }) }} />
  <Typography variant="caption" sx={{ color: DIM }}>{bar.said}</Typography></Box>;

function CommandDetail({ row }) {
  const p = drawnRow(row).card;
  let result;
  try { result = JSON.parse(row.FinalText || "{}").result; } catch { /* A dismissed row has no receipt. */ }
  const run = row.view?.run;
  const output = run?.tail || result?.said || row.ActError;
  const code = result?.exit ?? run?.exit, secs = result?.secs ?? run?.secs;
  const box = { margin: "5px 0", padding: 8, background: "var(--tq-inset, #f6f4f1)", borderRadius: 6,
    whiteSpace: "pre-wrap", overflowWrap: "anywhere", maxHeight: 240, overflow: "auto", fontSize: 12 };
  return <div style={{ minWidth: 0, fontSize: 13, overflowWrap: "anywhere" }}>
    {p.system_offer && <strong>{p.system_offer.system} · {p.system_offer.account} · {p.system_offer.transport}</strong>}
    <div>{folderLine(p)}</div>
    <CopyBlock text={p.command}><pre style={box}>{p.command}</pre></CopyBlock>
    <div>{result?.execution || (row.Went === "ok" ? "Succeeded" : row.Went || "Waiting")}
      {code != null && " · exit " + code}{secs != null && " · " + secs + " s"}</div>
    {output && <CopyBlock text={output}><pre style={box}>{output}</pre></CopyBlock>}
  </div>;
}
