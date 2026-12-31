import { AccessHistory, disclosure, SystemScope } from "./SystemAccess.jsx";
import { busyButton } from "./busyButton.js";
// ONE CARD FOR A TURN'S HELD STEPS (the owner, 2026-11-09: "this should be one action button and one card. make it smaller and more
// combined, an action card if you can"): the steps the agent's turn had held, as one act - its title, why it waits once, the folder once, the
// steps numbered, every command under one "Show the commands", one Approve that runs them in order through the one decide door
// (the one decide door with its `steps`, shellgate.approve_steps: it stops at the first that fails and says which) and one Dismiss. Once pressed it STAYS in the
// turn (the owner, 2026-11-09: "leave the approval card in the agent turn as well with approved"): the press it took, and what came of it.
import React, { useEffect, useRef, useState, useSyncExternalStore } from "react";
import { createPortal } from "react-dom";
import { Box, Button, Typography } from "@mui/material";
import api from "./api";
import { heldCard, mergeRun, READ_ALLOWED } from "./reviewProposal.js";
import { processBar } from "./BulkCard.jsx";
import { sameRows } from "./newest.js";
import { commandBar, runPhase } from "./bulkCard.js";
import { useVerbs } from "./actionRow.js";
import { label as btn } from "./buttons.js";
import { landed, pressSteps, whyNot } from "./press.js";
import { KeptPresses, MovedPast, tookOf } from "./PassedCard.jsx";
import { fmtDateTime } from "./dates.js";
import { ASIDE_SAID, asLive, cardState, hearViews, viewOf, viewsHeard } from "./cardView.js";
import { BusyLabel, FoldPress, Result, stampFor, Ticket, linkWords } from "./Artifact.jsx";
import { safeHref } from "./shownPages.js";
import { baseName, outputUrl } from "./taskOutputs.js";
import { CODE_WRAP, FOLDED, folds } from "./codeBox.js";
import { ALERT_INK, DIM, FAINT, INK } from "./theme.jsx";

const KEPT = [{ id: "approve", label: btn("approve", "action"), tone: "p" }, { id: "dismiss", label: "Dismiss", tone: "x" }];
const MARK = { ran: "✓", dismissed: "✗", failed: "Failed", waiting: "", released: "Approved", running: "Running", unknown: "Not confirmed" };
// `past`: the chat moved past it - its steps as they waited, Approve and Dismiss greyed (MovedPast)
// ...drawn again only when a step of it changed, or a newer word on a card landed: its steps are grouped anew at each draw of its page
export default /* @__PURE__ */ React.memo(function HeldSteps({ reviews, onChanged, toRow = false, past = false }) {
  useSyncExternalStore(hearViews, viewsHeard, viewsHeard);
  const c = heldCard(past ? reviews.map(asLive) : reviews), n = c.steps.length;
  // ...WHAT IT RUNS IS ALWAYS ON THE CARD (the visual check, 2026-12-01: "What it runs" folded shut over a delete - he would press Approve on a
  // command he could not see; the owner, 2026-12-01: two cards, one title, each command folded under it - "same approval twice?")
  const [busy, setBusy] = useState(""), [err, setErr] = useState(""), [whole, setWhole] = useState(false);
  const runs = c.steps.filter((s) => s.command).length ? c.steps.map((s, i) => `${n > 1 ? `${i + 1}. ` : ""}${s.command}`).join("\n") : "", fold = folds(runs) && !whole;
  const scope = disclosure(reviews, c.waiting);
  const go = async (verb, reusable = false) => {
    setBusy(verb); setErr("");
    const o = await pressSteps(api, c.waiting, verb, scope.once && verb === "approve" ? {
      shown: scope.shown[c.waiting[0]], shown_steps: scope.shown, approve_system: reusable
    } : {}), data = o.data;
    if (data?.failed) setErr(`Step ${c.steps.findIndex((s) => s.id === data.failed.review) + 1} failed: ${data.failed.error}${data.left?.length ? ` - ${data.left.length === 1 ? "the step after it was" : "the steps after it were"} not run` : ""}`);
    else setErr(whyNot(o, "run"));
    // ...A PRESS THAT LANDED STAYS PRESSED until the re-read has the steps decided (walk 9, 2026-11-23: "running…", Approve lit again 2-7 s, then ✓)
    if (!landed(o)) setBusy("");
    onChanged?.();
  };
  // ...one the chat moved past is settled as set aside, its reason its one mark (ReviewCard's `passed`)
  const pressed = past ? "aside" : c.pressed, says = (!busy && (!pressed || pressed === "failed") && c.error) || (!pressed && err), id = (v) => `${c.steps[0]?.id}:${v}`, live = !pressed;
  // ...HIS PRESS IS WORKING ON THE CARD AT ONCE, WHEREVER IT WAS PRESSED (locked rule 2; a recorded walk, 2026-12-07: pressed, the card read
  // waiting until its step had run): here (`busy`) or as the server says a step's act runs (heldCard's `going`) - the one card state, as every card's
  const going = live && (!!busy || c.going), running = going && busy !== "reject";
  useVerbs(`held:${c.steps[0]?.id}`, live && !past ? [
    ...(scope.label ? [{ id: id("system"), group: "decide", tone: "p", label: scope.label, disabled: going, run: () => go("approve", true), card: true }] : []),
    { id: id("approve"), group: "decide", tone: "p", label: scope.once ? (scope.label ? "Run once" : "Approve once") : btn("approve", "action"), disabled: going, run: () => go("approve"), card: true },
    { id: id("reject"), group: "decide", tone: "s", label: "Dismiss", disabled: going, run: () => go("reject"), card: true }] : [], toRow);
  const took = !live && tookOf(KEPT, pressed);
  const approvedWord = c.run ? "Started" : c.said === READ_ALLOWED ? "Allowed" : "Ran";
  return (<><MovedPast on={past}>
    {/* ...A TICKET (docs/card-design-d): its kind and where it runs on the stub, its title and what it runs on the right, its bar under both -
        pressed, Approve itself reads what came of it, the stub stamped */}
    <Ticket data-tq-held-steps={n} data-tq-act-state={cardState({ past, gone: pressed === "approved", live, going })} word={n > 1 ? `${n} steps` : "Command"}
      stamp={pressed === "handed" ? { tone: "no", word: c.stamp } : stampFor(pressed, pressed === "approved" ? approvedWord : pressed === "failed" ? "Failed" : "")} title={c.title}
      facts={[{ label: "In", value: c.folder, title: c.place || c.folder }, c.why ? { label: "Why held", value: c.why.replace(/\.$/, "") } : null, viewOf(reviews[0]).auto ? { label: "Who", value: viewOf(reviews[0]).auto } : null]}
      bar={<Box className="tq-tk-bar">
        {!live && !took && <Box className="tq-tk-row" data-tq-kept-row="" aria-hidden="true"><KeptPresses shown asWaited press={KEPT} /></Box>}
        <Box data-tq-held-row="" className="tq-tk-row">
        {live ? <>
          {going && !!c.queued ? <Typography noWrap role="status" data-tq-held-queued="" className="tq-tk-said" title={c.queued} sx={{ fontSize: 12.5, color: FAINT }}>{c.queued}</Typography> : !says && !!c.said && <Typography className="tq-tk-said" sx={{ fontSize: 12.5, color: FAINT }}>{c.said}</Typography>}
          {scope.label && <Button size="small" disabled={going} onClick={() => go("approve")}>Run once</Button>}
          <Button size="small" variant="contained" disableElevation data-tq-held-approve="" disabled={going} onClick={() => go("approve", !!scope.label)}
            {...busyButton(running, c.queued ? "Queued" : "Running command")}>
            {running ? <BusyLabel>{c.queued ? "Queued" : "Running…"}</BusyLabel> : scope.label || (scope.once ? "Approve once" : btn("approve", "action"))}</Button>
          {/* ...while Approve runs it is the row: Dismiss steps out of it, unseen in its place (card-design-2), so nothing moves */}
          <Button size="small" color="inherit" disabled={going} data-tq-held-dismiss="" {...busyButton(busy === "reject", "Dismissing")} onClick={() => go("reject")} {...(running ? { "aria-hidden": "true", tabIndex: -1, style: { visibility: "hidden" } } : {})}>Dismiss</Button>
        </> : <>
          {/* ...what came of it where the other button stood, and Approve itself its result */}
          <Typography data-tq-act-done="" className="tq-tk-when tq-tk-said" sx={{ textAlign: "right" }} title={c.said || undefined}>{says ? "" : pressed !== "handed" && reviews[0]?.DecidedAt && !past ? fmtDateTime(reviews[0].DecidedAt) : c.said}
            {c.url && !c.run && <> · <a href={safeHref(c.url)} target="_blank" rel="noreferrer" title={c.url}>{linkWords({ href: c.url, text: c.url })}</a></>}</Typography>
          {took && <KeptPresses asWaited press={KEPT} took={took} />}
          <Result a={{ mark: pressed, label: past ? viewOf(reviews[0]).aside || ASIDE_SAID : pressed === "handed" ? c.stamp : pressed === "approved" ? `✓ ${approvedWord}` : pressed === "failed" ? "✗ Failed" : "✗ Dismissed" }} />
        </>}</Box></Box>}
      // ...THE STEP THAT FAILED SAYS SO, WHOLE, UNDER THE BAR, after a reload too (heldCard's error)
      why={says ? <Box role="alert" className="tq-tk-why" data-tq-review-failed="">
        {says}
        {c.accessHelp && <Box sx={{ mt: 1, color: INK, fontSize: 13, lineHeight: 1.6 }}>
          {c.accessHelp.checks ? <>
            GitHub denied the combined checks query{c.accessHelp.repo && <> for <strong>{c.accessHelp.repo}</strong></>}.
            {" "}The error does not identify a missing permission. Verify the required checks for the reviewed commit.
            {c.accessHelp.checksUrl && <>{" "}<a href={c.accessHelp.checksUrl} target="_blank" rel="noreferrer">View PR checks</a></>}
          </> : <>
          {c.accessHelp.permission ?
            <>To open a PR{c.accessHelp.repo && <> in <strong>{c.accessHelp.repo}</strong></>}, check the token’s repository access and
            set <strong>{c.accessHelp.permission} → {c.accessHelp.access}</strong> under Repository permissions.</> :
            <>It ran, and GitHub refused the connected token{c.accessHelp.repo && <> on <strong>{c.accessHelp.repo}</strong></>}. Check the
            token’s repository access and the Repository permissions this step needs.</>}
          {" "}<a href="https://github.com/settings/personal-access-tokens" target="_blank" rel="noreferrer">Open GitHub tokens</a>
          <div>If you replaced the token, save it in Taskuary → Connections → GitHub before retrying.</div>
          </>}
        </Box>}
      </Box> : null}>
      {!!c.about && <Typography data-tq-held-about="" sx={{ mb: 1, fontSize: 14, lineHeight: 1.5, color: INK, whiteSpace: "pre-wrap", overflowWrap: "anywhere" }}>{c.about}</Typography>}
      {n > 1 && <Box component="ol" data-tq-held-list="" sx={{ m: 0, mb: 1, pl: 2.5, fontSize: 14, color: INK, lineHeight: 1.6 }}>
        {c.steps.map((s) => <li key={s.id} data-tq-held-step={s.state}><span style={{ color: s.state === "dismissed" ? FAINT : INK }}>{s.text}</span>
          {MARK[s.state] && <span style={{ color: s.state === "ran" ? "var(--tq-success, #47654a)" : s.state === "failed" ? ALERT_INK : FAINT, marginLeft: 6 }}>{MARK[s.state]}</span>}</li>)}</Box>}
      {c.execution === "unknown" && <details><summary>How to check</summary>
        Check the affected file or service for the change. For a Git push, compare the branch on the remote with the commit in this command.
        This card will not run it again.
      </details>}
      {/* ...a read outside the task's folders has no command to show (readgate.py) */}
      {/* ...WHAT IT RUNS, DRAWN WHOLE, the same waiting and once pressed (the owner, 2026-12-04): wrapped, never sideways (codeBox.js), folded past the
          one bound every card keeps (codeBox.FOLD), the whole a click away */}
      {!!runs && <><Box component="pre" data-tq-held-commands="" data-tq-code="" tabIndex={0} style={CODE_WRAP} {...(fold ? { "data-tq-folded": "" } : {})}
        sx={{ m: 0, p: 1, bgcolor: "var(--tq-inset, #f6f4f1)", borderRadius: "8px", fontSize: 12, lineHeight: 1.4, color: INK, ...(fold ? FOLDED : {}) }}>{runs}</Box>
        {folds(runs) && <FoldPress open={whole} set={setWhole} />}</>}
      {live && <SystemScope scope={scope} />}
      {!!c.run && <CommandRun tid={c.tid} run={c.run} at={c.runAt} />}
      <AccessHistory rows={reviews} />
    </Ticket>
</MovedPast></>
  );
}, sameRows);

// Keep the process and its controls inside the original ticket; read again every beat while it runs.
const EVERY = 2000;
const useRun = (tid, run, at) => {
  const [st, setSt] = useState(at && at.run === run ? at : null), [read, setRead] = useState(() => Date.now()), [now, setNow] = useState(() => Date.now());
  const [offline, setOffline] = useState(false);
  const on = (!st || st.running) && !(at?.run === run && at.running === false);
  const current = at?.run === run && at.running === false ? at : st;
  // Older servers only report the tail. Count observed silence from the first matching poll.
  const [unchangedSince, setUnchangedSince] = useState(Date.now);
  useEffect(() => setUnchangedSince(Date.now()), [run, current?.tail]);
  const progress = current?.running && current.quiet_secs == null
    ? { ...current, quiet_secs: Math.max(0, (read - unchangedSince) / 1000) } : current;
  useEffect(() => {
    if (!on) return undefined;
    let live = true, t = 0;
    const look = async () => {
      try { const r = await api.get(`/api/tasks/${tid}/runs/${encodeURIComponent(run)}`); if (!live) return; setOffline(false); setSt(prev => mergeRun(prev, r.data)); setRead(Date.now()); if (r.data?.running) t = setTimeout(look, EVERY); }
      catch { if (live) { setOffline(true); t = setTimeout(look, EVERY * 3); } }
    };
    look();
    const tick = setInterval(() => setNow(Date.now()), 1000);
    return () => { live = false; clearTimeout(t); clearInterval(tick); };
  }, [tid, run, on]);
  const stop = async () => { const r = await api.post(`/api/tasks/${tid}/runs/${encodeURIComponent(run)}/stop`); setSt(prev => mergeRun(prev, r.data)); setRead(Date.now()); };
  return { st: progress, offline: on && offline, more: (now - read) / 1000, stop };
};
// ...ITS OUTPUT A FEW LINES, THE SAME BOX FOR LIFE (the owner, 2026-12-09: "that card should never take up the whole screen.. all cards are the same
// left side"): the last TAIL lines by default. Expanded output stays inside the card.
const TAIL = 4, LINE = 15;
export function CommandRun({ tid, run, at }) {
  const { st, more, stop, offline } = useRun(tid, run, at), [stopping, setStopping] = useState(false), live = !!st?.running, log = baseName(st?.log || "");
  const tail = String(st?.tail || "").replace(/\s+$/, "").split("\n").slice(-TAIL).join("\n");
  const [expanded, expand] = useState(false), [full, setFull] = useState(null), [error, setError] = useState(false);
  const follow = useRef(true), output = useRef(null), [links, setLinks] = useState(null);
  useEffect(() => {
    const card = output.current?.closest("[data-tq-kept-run]"), root = card?.closest(".tq-aui-viewport");
    const host = root?.parentElement.querySelector("[data-tq-running-links]");
    if (!live || !host || typeof IntersectionObserver === "undefined") return;
    const observer = new IntersectionObserver(([entry]) => setLinks(entry.isIntersecting ? null : host), { root });
    observer.observe(card);
    return () => observer.disconnect();
  }, [live, run]);
  React.useLayoutEffect(() => {
    const box = output.current;
    if (expanded && full != null && follow.current && box) box.scrollTop = box.scrollHeight;
  }, [expanded, full]);
  useEffect(() => {
    if (!expanded || !log) return;
    const controller = new AbortController();
    setError(false);
    api.get(outputUrl(tid, log), { responseType: "text", signal: controller.signal, transformResponse: [(s) => s] })
      .then(({ data }) => { if (!controller.signal.aborted) setFull(data); })
      .catch(() => { if (!controller.signal.aborted) setError(true); });
    return () => controller.abort();
  }, [tid, run, log, expanded, live, st?.tail]);
  return <Box data-tq-kept-run={run} data-tq-run-state={st ? runPhase(st) : "reading"} sx={{ mt: 1, minWidth: 0 }}>
    {processBar(commandBar(st, more))}
    {live && <Button size="small" data-tq-run-stop="" disabled={stopping} onClick={async () => {
      setStopping(true);
      // A successful response can still report a live run. Leave Stop available for retry.
      try { await stop(); } catch { /* keep the last known state */ } finally { setStopping(false); }
    }}>{stopping ? "Stopping..." : "Stop run"}</Button>}
    {offline && <div role="status">Status unavailable. Retrying...</div>}
    {live && links && createPortal(<Button size="small" title={st.command} onClick={() =>
      output.current?.closest("[data-tq-kept-run]")?.scrollIntoView({ block: "center" })}>
      Show running command · {commandBar(st, more).said}
    </Button>, links)}
    <Box component="pre" ref={output} data-tq-run-tail=""
      onScroll={({ currentTarget: el }) => { follow.current = el.scrollHeight - el.scrollTop - el.clientHeight < LINE; }} tabIndex={expanded ? 0 : undefined} aria-label="Command output" sx={{ m: 0, px: 0.75, py: 0.5, bgcolor: "var(--tq-inset, #f6f4f1)", borderRadius: 1, fontSize: 11, color: DIM, lineHeight: `${LINE}px`,
      height: expanded ? "min(32vh, 300px)" : TAIL * LINE + 8, boxSizing: "border-box", whiteSpace: "pre", overflow: expanded ? "auto" : "hidden", overscrollBehavior: "contain", textOverflow: "ellipsis" }}>
      {expanded ? error ? "Could not load the log. Close and reopen to retry." : full ?? "Loading log…" : tail || (st ? "Nothing printed yet." : "")}</Box>
    <Box sx={{ display: "flex", alignItems: "center", gap: 1, height: 24, fontSize: 12 }}>
      {live && st.url && <a href={safeHref(st.url)} target="_blank" rel="noreferrer" data-tq-run-link="">{st.url.replace(/^https?:\/\//, "")}</a>}
      <Box sx={{ flex: 1 }} />
      {!!log && <FoldPress log open={expanded} set={(next) => { follow.current = true; setFull(null); expand(next); }} />}
    </Box>
  </Box>;
}
