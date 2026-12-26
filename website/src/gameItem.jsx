// WHOEVER IS AT YOUR DESK, on one card (AssistantGame): who they are, what they brought, and the one decision - drawn by the app's own parts, so the
// game can do whatever the chat can: a draft or an act is the review's own card (ReviewDecision - every field, file and refusal it knows), the words are
// FullText, the buttons the server's own for that item (concierge chips) down the chat's own road (propose, then execute). Nothing is sent, run or closed
// but by the press that says so. What came of it is told to the game: onLeave(move) - they are dealt with; onLeave(null, why) - they left without it.
import React, { useCallback, useEffect, useRef, useState } from "react";
import { Box, Button, Checkbox, Menu, MenuItem, TextField, Tooltip, Typography } from "@mui/material";
import KeyboardArrowDownIcon from "@mui/icons-material/KeyboardArrowDown";
import EastIcon from "@mui/icons-material/East";

import api from "./api";
import { FyiMessage, FullText, MadeRun, SourceMark, channelWord, isOwn, readReport, reportOf, sendsBy } from "./assistantCards.jsx";
import ReviewDecision from "./ReviewDecision.jsx";
import { AgentAsk } from "./RunForm.jsx";
import { RemindPicker } from "./RemindMe.jsx";
import { RepoPicker } from "./RepoPicker.jsx";
import { Md } from "./md.jsx";
import { TaskuaryMark } from "./ui.jsx";
import { BORDER, DIM, FAINT, INK } from "./theme.jsx";
import { AGENT_VERBS, rowMeta } from "./funnelPile.js";
<<<<<<< HEAD
import { VERB_MOVE, agentSaid, movesFor, titleOf, whoOf } from "./assistantGame.js";
=======
import { VERB_MOVE, agentSaid, cameTo, movesFor, titleOf, underWay, whoOf } from "./assistantGame.js";
>>>>>>> play-the-line
import { afterExecute, proposalOf } from "./proposalCard.js";
import { askReply } from "./replyDraft.js";
import { proposalPresentation } from "./reviewProposal.js";
import { press, sure } from "./press.js";
import { openAppLink } from "./appLinks.js";
import { restartBridge } from "./waBridge.js";
import { label as btn, hint as btnHint } from "./buttons.js";
import { firstName, personName } from "./personName.js";
import { ago } from "./timeWords.js";

export const errText = (e) => e?.response?.data?.detail || e?.message || "That did not go through. Try again.";
const label = { fontSize: 12, fontWeight: 600, color: DIM, mb: 0.5 };
const quiet = { color: DIM, minWidth: 0, px: 1 };

const useGet = (url, again = 0) => {
  const [got, setGot] = useState(null);
  useEffect(() => { let on = true; if (!url) { setGot(null); return undefined; }
    api.get(url).then(({ data }) => on && setGot(data)).catch((e) => on && setGot({ error: errText(e) })); return () => { on = false; }; }, [url, again]);
  return got;
};

// the review this item waits on: the one its row names, else the one its task holds (an agent's post to approve rides on the task, not the row)
const reviewOf = (item, rows) => rows.find((r) => r.ReviewId === item.rid) || rows.find((r) => (item.aliases || []).includes(`review:${r.ReviewId}`))
  || (item.lane === "blocked" || item.lane === "approve" ? rows.find((r) => item.tid && r.TaskId === item.tid) : null) || null;

const Steps = ({ tid, list, onTick }) => {
  const [busy, setBusy] = useState("");
  const tick = async (c) => { setBusy(c.id); try { const { data } = await api.patch(`/api/tasks/${tid}/checklist/${c.id}`, { done: !c.done }); onTick(data.checklist); } finally { setBusy(""); } };
  return <Box sx={{ mt: 1.5, display: "grid", gap: 0.25 }}>{list.map((c) => (
    <Box key={c.id} component="label" sx={{ display: "flex", alignItems: "flex-start", gap: 1, py: 0.35, cursor: "pointer", fontSize: 13.5, lineHeight: 1.5, color: c.done ? FAINT : INK, textDecoration: c.done ? "line-through" : "none" }}>
      <Checkbox size="small" checked={!!c.done} disabled={busy === c.id} onChange={() => tick(c)} sx={{ p: 0, mt: "1px" }} />{c.text}</Box>))}</Box>;
};

// your words to the agent, typed here
function Tell({ busy, onSay, hint = "Your answer", focus = false }) {
  const [text, setText] = useState(""), box = useRef(null);
  useEffect(() => { if (focus) box.current?.focus(); }, [focus]);
  return <Box sx={{ display: "flex", gap: 1, mt: 1.5, alignItems: "flex-end" }}>
    <TextField fullWidth multiline maxRows={5} size="small" inputRef={box} value={text} onChange={(e) => setText(e.target.value)} placeholder={hint} inputProps={{ "aria-label": "Your answer" }} />
    <Button variant="contained" disableElevation disabled={busy || !text.trim()} onClick={() => onSay(text.trim())} sx={{ whiteSpace: "nowrap", flexShrink: 0 }}>{btn("answer_agent")}</Button></Box>;
}

// an agent stopped for you: its question, its choices where it gave some, and your own words
function Answer({ item, busy, run }) {
  const said = useGet(item.tid && !item.paused ? `/api/tasks/${item.tid}/worker` : null);
  const words = String(said?.said || (item.tail || []).join("\n") || item.why || "").trim();
  const answer = (t) => run("answered", () => (item.request_id ? api.post(`/api/tasks/${item.tid}/worker/answer`, { request_id: item.request_id, text: t }) : api.post(`/api/tasks/${item.tid}/waitroom`, { text: t })));
  if (item.paused) return <>
    <Typography sx={{ fontSize: 14, color: INK }}>It was saved when Taskuary stopped, and can pick up where it was.</Typography>
    <Button variant="contained" disableElevation disabled={busy} sx={{ mt: 1.5 }} onClick={() => run("handed", () => api.post(`/api/tasks/${item.tid}/resume`))}>{btn("continue")}</Button></>;
  return <>
    <Box sx={{ fontSize: 14.5, lineHeight: 1.6, color: INK, "& p": { my: 0.5 } }}><Md text={words} /></Box>
    {(item.choices || []).length > 0 && <Box sx={{ display: "grid", gap: 0.75, mt: 1.5 }}>{item.choices.map((c) => (
      <Button key={c} variant="outlined" disabled={busy} onClick={() => answer(c)} sx={{ justifyContent: "flex-start", textAlign: "left" }}>{c}</Button>))}</Box>}
    <Tell busy={busy} onSay={answer} hint={(item.choices || []).length ? "Or say it in your own words" : undefined} /></>;
}

// a reply without a draft: say it here and send it, or have the agent write it - then they come back with the draft
function Reply({ item, busy, run, onClose, onDraft }) {
  const [text, setText] = useState(""), box = useRef(null);
  useEffect(() => { box.current?.focus(); }, []);
  return <Box sx={{ mt: 2 }}>
    <TextField fullWidth multiline minRows={3} maxRows={10} size="small" inputRef={box} value={text} onChange={(e) => setText(e.target.value)} placeholder={`Your reply to ${firstName(item.who)}`} inputProps={{ "aria-label": "Your reply" }} />
    <Box sx={{ display: "flex", gap: 1, mt: 1, alignItems: "center", flexWrap: "wrap" }}>
      <Button variant="contained" disableElevation disabled={busy || !text.trim()} title={`Send ${sendsBy(item.channel, personName(item.who))}, as you wrote it`}
        onClick={() => run("sent", async () => { const { data } = await api.post(`/api/messages/${item.mid}/reply`, { write: true });
          if (!data?.reviewId) throw new Error("There is nobody to send this to. Open the task to answer there.");
          return sure(await press(api, data.reviewId, { verb: "approve", final_text: text }), "sent"); })}>{btn("approve")}</Button>
      <Button variant="outlined" disabled={busy} onClick={() => onDraft(text.trim())} title="The task's agent writes it. Nothing is sent until you press Send">Have it drafted</Button>
      <Button sx={quiet} disabled={busy} onClick={onClose}>Cancel</Button>
    </Box></Box>;
}

<<<<<<< HEAD
export default function VisitorCard({ visitor, asleep = false, next, waiting, pile, onLeave, onWait, onOpenTask, onNavigate }) {
=======
export default function VisitorCard({ visitor, asleep = false, next, waiting, pile, onBegin, onLeave, onWait, onOpenTask, onNavigate }) {
>>>>>>> play-the-line
  const item = visitor.item, bundle = item.kind === "fyis", closing = ["wrapup", "agentdone"].includes(item.kind), toRead = bundle || ["fyi", "report"].includes(item.lane) || item.kind === "report";
  const [again, setAgain] = useState(0), [busy, setBusy] = useState(false), [err, setErr] = useState("");
  const [review, setReview] = useState(undefined);           // undefined: not read yet; null: nothing to approve
  const [chips, setChips] = useState(null), [mode, setMode] = useState(""), [prop, setProp] = useState(null), [repo, setRepo] = useState(null), [asked, setAsked] = useState(null);
  const [menu, setMenu] = useState(null), [remind, setRemind] = useState(null), [open, setOpen] = useState(null), [went, setWent] = useState("");
  const task = useGet(item.tid ? `/api/tasks/${item.tid}` : null, again), talk = useGet(closing && item.tid ? `/api/tasks/${item.tid}/conversation` : null, again), [steps, setSteps] = useState(null), live = useRef(true);
  useEffect(() => { live.current = true; return () => { live.current = false; }; }, []);
  useEffect(() => { try { const a = JSON.parse(task?.task?.Checklist || "[]"); setSteps(Array.isArray(a) ? a.filter((c) => c?.text && !c.out) : []); } catch { setSteps([]); } }, [task]);

  const read = useCallback(async () => {
    if (bundle) { setReview(null); setChips([]); return null; }
    const [r, c] = await Promise.all([api.get("/api/reviews", { params: { status: "pending" } }).catch(() => null), api.get("/api/concierge/chips", { params: { key: item.key } }).catch(() => null)]);
    const now = reviewOf(item, r?.data?.data || []);
    if (live.current) { setReview(now); setChips(c?.data?.chips || []); }
    return now;
  }, [item, bundle]);
  useEffect(() => { read(); }, [read]);

  // WHAT A PRESS LEAVES BEHIND: a reply that went closes nothing (sending and closing are two steps, the owner 2026-10-18), and the first game let the
  // same person come straight back for it. So where the task is still theirs to close it is asked here, once - and one that moved on leaves at once
<<<<<<< HEAD
  const settled = async (move) => { const t = item.tid ? (await api.get(`/api/tasks/${item.tid}`).catch(() => null))?.data?.task : null; if (!live.current) return; if (t && !["done", "dropped"].includes(t.Status)) setWent(move); else onLeave(move); };
  const run = async (move, f) => {
    setBusy(true); setErr("");
=======
  const stillOpen = async () => { const t = item.tid ? (await api.get(`/api/tasks/${item.tid}`).catch(() => null))?.data?.task : null; return !!t && !["done", "dropped"].includes(t.Status); };
  const settled = async (move) => { const open = await stillOpen(); if (!live.current) return; if (open) setWent(move); else onLeave(move); };
  const run = async (move, f) => {
    onBegin?.(); setBusy(true); setErr("");       // ...a key's press begins on the card as a click does
>>>>>>> play-the-line
    try { const out = await f(); if (move) await (["sent", "approved"].includes(move) ? settled(move) : onLeave(move)); return out ?? true; }
    catch (e) { if (live.current) { setErr(errText(e)); if (move === "sent") { setMode(""); read(); } } return null; }     // a letter that did not go is on its own card now, with why
    finally { if (live.current) setBusy(false); }
  };
  const decided = async () => {
    const was = review, { data } = await api.get("/api/reviews").catch(() => ({ data: null })), r = (data?.data || []).find((x) => x.ReviewId === was?.ReviewId);
    if (!live.current) return;
<<<<<<< HEAD
    if (r?.Status === "pending") setReview(r);
    else if (r && /reject|dismiss|withdraw/.test(r.Status)) { setErr(""); read(); }
    else settled(was?.Kind === "action" ? "approved" : "sent");
  };

  const execute = (p) => run(VERB_MOVE[p.verb] || "done", async () => {
    let res; try { res = (await api.post(`/api/operations/${p.id}/execute`, { version: p.version })).data; } catch (e) { res = { status: e?.response?.status === 409 ? "stale" : "error", error: errText(e) }; }
    const done = afterExecute(p, res); setProp(null);
    if (done.repo) setRepo(done.repo);
    if (done.status !== "done") throw new Error(done.receipt);
  });
  const propose = async (body) => { const { data } = await api.post("/api/concierge/propose", { key: item.key, table: true, ...body }); return data; };
  const doVerb = async (verb) => {
    setMenu(null); setErr("");
    if (verb === "defer") { setRemind(menu || document.body); return; }
    if (verb === "reply") { setMode("reply"); return; }
    if (AGENT_VERBS.includes(verb)) { setMode(verb); return; }
    if (verb === "continue") { run("handed", () => api.post(`/api/tasks/${item.tid}/continue-work`, { note: null })); return; }
    const p = await run(null, () => propose({ verb }));
    if (!p) return;
    // ...an answer with nothing to run (a verb refused, the demo's own page): its line, and they leave only if the row did
    if (!p.id) { if (await pile(item)) setErr(p.say || ""); else onLeave(VERB_MOVE[verb] || "done"); return; }
    const got = { ...(proposalOf({ proposal: p }) || p), verb };
    if (got.auto || verb === "close") execute(got); else setProp(got);
  };
  const handOver = (o) => { setAsked(o); return run("handed", async () => {
    const p = await propose({ verb: o.verb, exact: true, text: o.text || null, files: o.files || [], agent: o.agent || null, brain: o.brain || null, pick: o.pick || null, model: o.model || null });
    if (!p?.id) throw new Error(p?.say || "It did not start.");
    let res; try { res = (await api.post(`/api/operations/${p.id}/execute`, { version: p.version })).data; } catch (e) { res = { status: e?.response?.status === 409 ? "stale" : "error", error: errText(e) }; }
    const done = afterExecute(p, res);
    if (done.repo) { setMode(""); setRepo(done.repo); }
    if (done.status !== "done") throw new Error(done.receipt);
  }); };
=======
    const came = cameTo(r);
    if (came === "went") return settled(was?.Kind === "action" ? "approved" : "sent");
    if (came === "stays") return setReview(r);
    // ...put down unsent: the card goes back to its buttons, unless that closed the task with it
    setErr(""); if (item.tid && !(await stillOpen())) onLeave("done"); else read();
  };
  // a press still running is looked at again until it comes to something
  useEffect(() => { if (!underWay(review)) return undefined; const t = setTimeout(decided, 2000); return () => clearTimeout(t); }, [review]);

  // ...one road for all of them: the server's answer is read, and anything but done is said on the card and leaves it here
  const perform = async (p) => {
    let res; try { res = (await api.post(`/api/operations/${p.id}/execute`, { version: p.version })).data; } catch (e) { res = { status: e?.response?.status === 409 ? "stale" : "error", error: errText(e) }; }
    const done = afterExecute(p, res); setProp(null);
    if (done.repo) { setMode(""); setRepo(done.repo); }
    if (done.status !== "done") throw new Error(done.receipt);
  };
  const execute = (p) => run(VERB_MOVE[p.verb] || "done", () => perform(p));
  const propose = async (body) => { const { data } = await api.post("/api/concierge/propose", { key: item.key, table: true, ...body }); return data; };
  const doVerb = async (verb) => {
    setMenu(null); setErr("");
    if (verb === "defer") { setRemind(menu || document.body); return; }
    if (verb === "reply") { setMode("reply"); return; }
    if (AGENT_VERBS.includes(verb)) { setMode(verb); return; }
    if (verb === "continue") { run("handed", () => api.post(`/api/tasks/${item.tid}/continue-work`, { note: null })); return; }
    const p = await run(null, () => propose({ verb }));
    if (!p) return;
    // ...an answer with nothing to run (a verb refused, the demo's own page): its line, and they leave only if the row did
    if (!p.id) { if (await pile(item)) setErr(p.say || ""); else onLeave(VERB_MOVE[verb] || "done"); return; }
    const got = { ...(proposalOf({ proposal: p }) || p), verb };
    if (got.auto || verb === "close") execute(got); else setProp(got);
  };
  const handOver = (o) => { setAsked(o); return run("handed", async () => {
    const p = await propose({ verb: o.verb, exact: true, text: o.text || null, files: o.files || [], agent: o.agent || null, brain: o.brain || null, pick: o.pick || null, model: o.model || null });
    if (!p?.id) throw new Error(p?.say || "It did not start.");
    await perform(p);
  }); };
  const closeAfter = () => run(null, async () => {
    const p = await propose({ verb: "close" });
    if (p?.id) await perform({ ...p, verb: "close" }); else if (await stillOpen()) throw new Error(p?.say || "The task was not closed. Try again.");
    onLeave(went);
  });
>>>>>>> play-the-line
  const gotIt = () => run("read", () => Promise.all((bundle ? item.items : [item]).map((i) => api.post("/api/funnel/settle", { key: i.key, verb: "surfaced", read: true }))));
  const draft = (words) => run(null, async () => { await askReply(api, item.mid, words || null, "reply"); onLeave(null, `An agent is writing the reply. ${firstName(item.who) || "They"} will be back with it.`); });

  const { lead, more } = movesFor(item, chips || [], { decided: !!review }), keys = useRef([]);
  const asking = item.kind === "agent" || (item.lane === "blocked" && !!item.request_id);
  const showLead = !review && !mode && !asking && !repo && !went && review !== undefined && chips !== null;
  keys.current = showLead ? (toRead ? [{ verb: "" }, ...lead] : lead) : [];
  useEffect(() => {
<<<<<<< HEAD
    if (asleep) return undefined;
=======
    if (asleep || went) return undefined;
>>>>>>> play-the-line
    // 1, 2, 3 press the buttons in their order; W lets them wait. No key ever sends: Send is its own button
    const f = (e) => { if (e.target?.closest?.("input, textarea, [contenteditable=true], [role=menu], [role=dialog], [role=presentation]") || e.metaKey || e.ctrlKey || e.altKey || e.repeat || busy) return;
      const m = keys.current[Number(e.key) - 1];
      if (m) { e.preventDefault(); if (m.verb) doVerb(m.verb); else gotIt(); } else if (e.key === "w" || e.key === "W") { e.preventDefault(); onWait(); } };
    window.addEventListener("keydown", f); return () => window.removeEventListener("keydown", f);
  });

  const report = closing && task ? readReport(reportOf(task)?.Body || "") : null, who = isOwn(item) ? "Your own task" : personName(whoOf(visitor)), meta = bundle ? null : rowMeta(item);
  const words = item.mid && !closing, quoted = review && !!review.Preview && !proposalPresentation(review);     // a draft's own card shows what they wrote, above the answer
  return (
    <Box data-tq-visitor={item.key} sx={{ display: "flex", flexDirection: "column", minHeight: 0, maxHeight: "100%" }}>
      <Box sx={{ px: 3, pt: 2.5, pb: 1.5 }}>
        <Box sx={{ display: "flex", alignItems: "center", gap: 0.9, color: DIM, fontSize: 13, minHeight: 20 }}>
          {asking || closing ? <TaskuaryMark size={17} /> : <SourceMark item={bundle ? { kind: "fyis" } : item} size={17} />}
          <Box component="span" sx={{ fontWeight: 600, color: INK, whiteSpace: "nowrap", overflow: "hidden", textOverflow: "ellipsis" }}>{asking || closing ? "An agent" : who}</Box>
          {!bundle && !asking && !closing && item.channel && item.channel !== "own" && <span>{channelWord(item.channel)}</span>}
          {meta && !went && meta.word.toLowerCase() !== channelWord(item.channel)?.toLowerCase() && <Box component="span" sx={{ color: FAINT, whiteSpace: "nowrap" }}>{meta.word}</Box>}
          <Box component="span" sx={{ ml: "auto", color: FAINT, whiteSpace: "nowrap" }}>{ago(item.since || item.when)}</Box>
        </Box>
        <Typography component="h2" sx={{ fontSize: 20, lineHeight: 1.3, fontWeight: 600, color: INK, mt: 0.9, textWrap: "balance", overflowWrap: "anywhere" }}>{titleOf(visitor)}</Typography>
      </Box>
      <Box sx={{ px: 3, pb: 2, overflowY: "auto", minHeight: 0, "& .tq-card-full": { maxHeight: "none", border: 0, background: "none", p: 0, fontSize: 14, lineHeight: 1.6 } }}>
        {bundle ? <div className="tq-item-msgs">{item.items.map((i) => <FyiMessage key={i.key} item={i} open={open === i.key} onHead={() => setOpen((o) => (o === i.key ? null : i.key))}>{i.mid && <FullText mid={i.mid} fyi />}</FyiMessage>)}</div>
          : asking && !review ? <Answer item={item} busy={busy} run={run} />
          : item.kind === "connection" ? <>
            <Typography sx={{ fontSize: 14, color: INK }}>{item.why}</Typography>
            <Box sx={{ display: "flex", gap: 1, mt: 1.5 }}>
              {item.restart && <Button variant="contained" disableElevation disabled={busy} onClick={() => run("done", () => restartBridge(String(item.key).split(":")[1]))}>Restart it</Button>}
              <Button variant={item.restart ? "outlined" : "contained"} disableElevation onClick={() => { openAppLink(`connector=${item.channel}`); onNavigate?.("Connections"); }}>Open the connection</Button></Box></>
          : item.kind === "meeting" ? <>
            <Typography sx={{ fontSize: 14, color: INK, whiteSpace: "pre-wrap" }}>{[item.why, item.event?.who?.length && `With ${item.event.who.slice(0, 6).join(", ")}`, item.event?.where, item.event?.about].filter(Boolean).join("\n")}</Typography>
            {item.event?.join && <Button variant="contained" disableElevation component="a" href={item.event.join} target="_blank" rel="noreferrer" sx={{ mt: 1.5 }}>Join</Button>}</>
          : toRead && item.lane === "report" && item.mid ? <MadeRun run={{ kind: item.dashboard ? "dashboard" : "report", mid: item.mid, source_id: item.source_id, name: item.who }} />
          : closing ? <Box sx={{ fontSize: 14, lineHeight: 1.6, color: INK, "& p": { my: 0.5 } }}>
            {report?.summary ? <><Box sx={label}>What the agent found</Box><Md text={report.summary} />{report.actions && <><Box sx={{ ...label, mt: 1.5 }}>What it did</Box><Md text={report.actions} /></>}</>
              : task && talk ? <><Box sx={label}>What the agent found</Box><Md text={report?.text || agentSaid(talk.items) || item.summary || "The agent finished. Its work is on the task."} /></> : null}
            {mode === "tell" && <Tell focus busy={busy} onSay={(t) => run("answered", () => api.post(`/api/tasks/${item.tid}/waitroom`, { text: t }))} />}</Box>
          : <>
            {quoted ? null : words ? <FullText mid={item.mid} /> : <Typography sx={{ fontSize: 14, lineHeight: 1.6, color: INK }}>{task?.task?.Summary || item.preview || item.why}</Typography>}
          </>}
        {!bundle && !closing && !review && steps?.length > 0 && <Steps tid={item.tid} list={steps} onTick={setSteps} />}
<<<<<<< HEAD
        {review && !went && <Box sx={{ mt: quoted ? 0.5 : 2 }} data-tq-game-decision=""><ReviewDecision review={review} onChanged={decided} onSent={() => settled("sent")} onOpenTask={onOpenTask} /></Box>}
=======
        {review && !went && <Box sx={{ mt: quoted ? 0.5 : 2 }} data-tq-game-decision=""><ReviewDecision review={review} onChanged={decided} onSent={decided} onOpenTask={onOpenTask} /></Box>}
>>>>>>> play-the-line
        {mode === "reply" && <Reply item={item} busy={busy} run={run} onClose={() => setMode("")} onDraft={draft} />}
        {AGENT_VERBS.includes(mode) && <Box sx={{ mt: 2 }}><AgentAsk inline coding={mode !== "regular_agent"} what={item.mid ? "It gets the message and its attachments." : "It gets this task."} onClose={() => setMode("")} onStart={handOver} /></Box>}
        {repo && <Box sx={{ mt: 2 }}><Box sx={label}>Which repository should it work in?</Box><RepoPicker taskId={repo.taskId} agent={repo.agent} onDone={(d) => { if (d?.repo) { setRepo(null); handOver({ ...(asked || {}), verb: "coding_agent" }); } }} /></Box>}
        {prop && <Box sx={{ mt: 2, pt: 1.5, borderTop: `1px solid ${BORDER}` }}>
          <Typography sx={{ fontSize: 13.5, color: INK, mb: 1 }}>{prop.say || prop.label}</Typography>
          <Button variant="contained" disableElevation disabled={busy} onClick={() => execute(prop)}>{prop.label || "Yes"}</Button>
          <Button sx={{ ...quiet, ml: 1 }} onClick={() => { api.delete(`/api/operations/${prop.id}`).catch(() => {}); setProp(null); }}>Cancel</Button></Box>}
        {err && <Typography role="alert" sx={{ fontSize: 13, color: "var(--tq-danger, #7a2f3c)", mt: 1.5 }}>{err}</Typography>}
      </Box>
      <Box sx={{ px: 3, py: 1.75, borderTop: `1px solid ${BORDER}`, display: "flex", alignItems: "center", gap: 1, flexWrap: "wrap" }}>
        {went ? <>
          <Typography sx={{ fontSize: 14, fontWeight: 600, color: INK, mr: 0.5, flexBasis: { xs: "100%", sm: "auto" } }}>{went === "sent" ? "Sent. Is that everything?" : "Approved. Is that everything?"}</Typography>
<<<<<<< HEAD
          <Button variant="contained" disableElevation disabled={busy} title={btnHint("close")} onClick={async () => { const p = await run(null, () => propose({ verb: "close" })); if (p?.id) run(went, async () => { await api.post(`/api/operations/${p.id}/execute`, { version: p.version }); onLeave(went); }); else if (p) onLeave(went); }}>{btn("close")}</Button>
=======
          <Button variant="contained" disableElevation disabled={busy} title={btnHint("close")} onClick={closeAfter}>{btn("close")}</Button>
>>>>>>> play-the-line
          <Button variant="outlined" disabled={busy} title="The task stays on your list" onClick={() => onLeave(went)}>Keep it open</Button>
        </> : <>
          {showLead && toRead && <Tooltip title="Read. It leaves the list, and search still finds it (1)"><Button variant="contained" disableElevation disabled={busy} onClick={gotIt}>Got it</Button></Tooltip>}
          {showLead && lead.map((c, n) => <Button key={c.verb} variant={n || toRead ? "outlined" : "contained"} disableElevation disabled={busy} title={c.hint} onClick={() => doVerb(c.verb)}>{c.label}</Button>)}
          {showLead && closing && item.tid && <Button variant="outlined" disabled={busy} title="Tell the agent what comes next. It picks up where it stopped" onClick={() => setMode("tell")}>{btn("answer_agent")}</Button>}
          {review && more.some((c) => c.verb === "close") && <Button variant="outlined" disabled={busy} title={btnHint("close")} onClick={() => doVerb("close")}>{btn("close")}</Button>}
          {(more.length > 0 || item.tid) && <Button sx={quiet} disabled={busy} onClick={(e) => setMenu(e.currentTarget)} endIcon={<KeyboardArrowDownIcon sx={{ fontSize: "16px !important", ml: -0.75 }} />} aria-haspopup="menu">More</Button>}
          {waiting > 0 && <Button sx={{ ...quiet, ml: "auto" }} disabled={busy} onClick={onWait} endIcon={<EastIcon sx={{ fontSize: "15px !important" }} />} title={`To the back of the line${next ? `. ${next} is next` : ""} (W)`}>Let them wait</Button>}
        </>}
        <Menu open={!!menu} anchorEl={menu} onClose={() => setMenu(null)}>
          {more.filter((c) => !review || c.verb !== "close").map((c) => <MenuItem key={c.verb} title={c.hint} onClick={() => doVerb(c.verb)}>{c.label}</MenuItem>)}
          {item.tid && <MenuItem onClick={() => { setMenu(null); onOpenTask?.(item.tid, { start: false }); }}>Open the task</MenuItem>}
        </Menu>
        {remind && <RemindPicker task={{ TaskId: item.tid || `idea-${item.idea}`, RemindAt: "" }} anchor={remind} onClose={() => setRemind(null)} path={item.kind === "idea" && item.idea ? `/api/assistant/ideas/${item.idea}/snooze` : undefined}
          onDone={(out) => (out?.remindAt || out?.until) && onLeave("later")} />}
      </Box>
    </Box>
  );
}
