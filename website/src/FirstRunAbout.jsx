// ABOUT YOUR WORK, ONE QUESTION A SCREEN (the owner, 2026-10-16: "about your work is too much on one screen. ask one then hit next
// button ... let them fill out name/org/name of role/ then what they are responsible or job description should be prefilled using ai
// from their email and ask them if it's good description"). Name, organisation, title and systems, each filled from the mail where it
// can (firstrun.suggest_about) and never over what was typed; the title answered, JOB.md is written from the mail with them in hand
// (firstrun.learn) and the last screen asks whether it is right. No placeholder text: a box is either filled from the mail or empty.
// The row's Back and Next are this component's while it is on the canvas; what each question asks is page text under its heading,
// written here (the owner, 2026-11-20: "anything important put on page and should be hard coded. no assistant things any more").
// EVERY SOURCE BEFORE THE JOB (the owner, 2026-10-20; any source, 2026-10-21): the job is read out of what comes in, so a step lists the
// sources connected so far - mailboxes, chats, task systems (firstrun.sources) - and adds the rest with the main source step's own
// cards (FirstRun hands its shelf in as `mailShelf`). It is never skipped - Skip on a question before it lands on it - and
// Next moves on once one is connected.
// ...AND THREE DRAFTS, each written from the mail, edited, then accepted: the job (JOB.md), how you write (STYLE.md - it was written
// silently after the job and its failure only logged) and who you are (SOUL.md). Each says its state, and a failure is said with
// Write it again.
// ...AND THE JOB WITH WHAT YOU WORK ON, ONE STEP (the owner, 2026-11-06): the workstreams the mail was grouped into sit under the job
// description, their own line in place while the grouping runs, and one Next keeps both - never waiting on the grouping (aboutWork.js).
import React, { useEffect, useRef, useState } from "react";
import { Box, Button, Checkbox, Chip, CircularProgress, TextField, Typography } from "@mui/material";
import api from "./api";
import { DIM, FAINT, INK } from "./theme.jsx";
import { useVerbs } from "./actionRow.js";
import { Md } from "./md.jsx";
import { loadWorkstreams } from "./Workstream.jsx";

import { DRAFTS, STEPS, WS_LATER, canSkip, counter, skipTo, wsAnswer } from "./aboutWork.js";
export { DRAFTS, MAIL_AT, STEPS, canSkip, skipTo } from "./aboutWork.js";

const errText = (e) => e?.response?.data?.detail || e?.message || "That didn't work.";
const KIND = { outlook: "Microsoft 365 / Outlook", gmail: "Gmail", imap: "Email (IMAP)" };
const LABEL = { name: "Your name", org: "Your organisation", role: "Your job title", signature: "Your email signature",
  systems: "Systems you work in", mailboxes: "Connect your sources", job: "About your work", workstreams: "What you work on", style: "How you write", soul: "Who you are" };
const ASK = {
  name: "What's your name?", org: "What organisation do you work for?",
  role: "What's your job title? Next, Taskuary writes your job description from your email.",
  // the block his agents are given to sign emails with - read off the sent mail, checked here (the owner, 2026-10-16: "pull the signature
  // from the email and use that in emails ... have a setting so they can check it that it looks good")
  signature: "Is this your email signature? Your agents are given it to sign the emails they write for you - fix anything that's off.",
  systems: "Which systems do you work in? The ones ticked came up in your email - add any that are missing.",
  // short enough that the line still names the button at 1440 px - it ran out past "Th…" (the setup sweep, 2026-10-27)
  mailboxes: "Add any other place your work comes in with its card - your job is read from all of them.",
};
// each draft's line, by its state - the job's as it was, the other two in the same words
const SAYS = {
  job: { running: "Taskuary reads the last three months of your email to write your job description - about a minute.",
    failed: (why) => `Taskuary couldn't write it from your email (${why}). Press Write it again, or say it in your own words.`,
    ready: "This is your job as your email describes it, and below it what you work on. Is it right? Fix anything that's wrong, then press Next.",
    none: "Press Write it - Taskuary reads your email and describes your job." },
  // HERE'S WHAT I THINK YOU WORK ON (the owner, 2026-11-01): six months of mail grouped into workstreams - rename one, mark it personal,
  // or leave it out; a personal one is never learned from. Drawn under the job since 2026-11-06, where `busy` is its line in place
  workstreams: { running: "Taskuary reads the last six months of your mail to see what you work on - about a minute.",
    failed: (why) => `Taskuary couldn't tell what you work on from your mail (${why}).`,
    ready: "This is what your mail shows you work on. Rename any, untick anything that isn't your work, then press Next.",
    none: "Press Write it - Taskuary reads six months of your mail and lists what you work on." },
  style: { running: "Taskuary reads your sent mail to describe how you write - about a minute.",
    failed: (why) => `Taskuary couldn't write it from your sent mail (${why}). Press Write it again, or describe it in your own words.`,
    ready: "This is how you write, as your sent mail shows it. Edit anything that's off, then press Next.",
    none: "Press Write it - Taskuary reads your sent mail and describes how you write." },
  soul: { running: "Taskuary reads your mail and your answers to describe how you like to work - about a minute.",
    failed: (why) => `Taskuary couldn't write it from your mail (${why}). Press Write it again, or say it in your own words.`,
    ready: "This is how you like to work, from your mail and your answers. Edit anything that's off, then press Next.",
    none: "Press Write it - Taskuary describes how you like to work from your mail and your answers." },
};
const NONE = { state: "none", why: "", text: "" };
// ...A DRAFT STARTS ONCE THE FIRST READ OF THE MAIL IS IN (firstrun._await_first_read): until then it is running, and says only that
// what the job was written from: the answers and every mailbox it read - one added since is a reason to write it again
const who = (a, boxes = []) => JSON.stringify([...[a.name, a.org, a.role].map((x) => (x || "").trim()), ...boxes.map((b) => b.address.toLowerCase()).sort()]);

export default function FirstRunAbout({ onSaved, onBack, onStep, again = false, mailboxes = [], mailShelf = null, hidden = false }) {
  const [a, setA] = useState(null), [offered, setOffered] = useState([]), [seen, setSeen] = useState([]), [all, setAll] = useState(false);
  const [at, setAt] = useState(0), [reading, setReading] = useState(false), [note, setNote] = useState("");
  const [busy, setBusy] = useState(""), [err, setErr] = useState(""), [other, setOther] = useState("");
  // the three drafts: {state, why, text} as the server has them, the text as the owner left it, which they changed, which is open
  const [drafts, setDrafts] = useState({ job: NONE, workstreams: NONE, style: NONE, soul: NONE }), [texts, setTexts] = useState({ job: "", workstreams: "", style: "", soul: "" });
  const [edited, setEdited] = useState({}), [editing, setEditing] = useState("");      // read as a document; Edit opens its text
  const touched = useRef(new Set()), learnedFor = useRef(""), editedRef = useRef({});
  editedRef.current = edited;
  // what came back: each draft's state, and its text wherever the owner has not typed over it
  const took = (ds) => {
    setDrafts((x) => ({ ...x, ...ds }));
    setTexts((x) => ({ ...x, ...Object.fromEntries(Object.entries(ds).filter(([k, d]) => d.state === "ready" && !editedRef.current[k]).map(([k, d]) => [k, d.text])) }));
  };
  useEffect(() => {
    let on = true;
    api.get("/api/setup/first-run/about").then(async ({ data }) => {
      if (!on) return;
      const got = { name: data.name || "", org: data.org || "", role: data.role || "", signature: data.signature || "", systems: data.systems || [] };
      setOffered(data.offered || []); setA(got); setSeen(got.systems);
      // answered before and drafts already written for those answers: no need to write them again unless one of them changes
      if (data.done && data.job) learnedFor.current = who(got, mailboxes);
      if (data.done) took(Object.fromEntries(DRAFTS.filter((k) => data[k]).map((k) => [k, { state: "ready", why: "", text: data[k] }])));
      if (data.done && data.org && data.role) return;
      // what the mail says, for every box not typed in - the name guessed from the address included
      setReading(true);
      try {
        const { data: s } = await api.post("/api/setup/first-run/about/suggest", {}, { timeout: 180_000 });
        if (!on) return;
        if (s.error) setNote(`Taskuary couldn't fill these in from your email (${s.error}) - type them in.`);
        else {
          // a box the owner answered - now or before - is theirs; only an empty one, or the name guessed from the address, takes the mail's
          setA((x) => ({ ...x, ...Object.fromEntries(["name", "org", "role", "signature"].filter((k) => !touched.current.has(k) && s[k]
            && (!x[k] || (data.guessed || []).includes(k))).map((k) => [k, s[k]])),
            systems: touched.current.has("systems") || x.systems.length ? x.systems : s.systems || [] }));
          setSeen((x) => [...new Set([...x, ...(s.systems || [])])]);
        }
      } catch (e) { if (on) setNote(`Taskuary couldn't fill these in from your email (${errText(e)}) - type them in.`); }
      if (on) setReading(false);
    }).catch((e) => on && setErr(errText(e)));
    return () => { on = false; };
  }, []);
  // a draft being written: read again every few seconds until each is ready or says why not
  const writing = DRAFTS.some((k) => drafts[k].state === "running");
  useEffect(() => {
    if (!writing) return undefined;
    const id = setTimeout(() => api.get("/api/setup/first-run/about/drafts").then(({ data }) => took(data)).catch(() => setDrafts((d) => ({ ...d }))), 3000);
    return () => clearTimeout(id);
  }, [drafts, writing]);
  const step = STEPS[at], draft = DRAFTS.includes(step) ? drafts[step] : null;
  useEffect(() => { onStep?.(step); }, [step, onStep]);
  useEffect(() => () => onStep?.(""), [onStep]);
  const boxes = mailboxes.length;
  // write these drafts from the mail (the job also from the answers, which are saved on the way)
  const learn = async (docs = DRAFTS, x = a) => {
    if (!docs.length) return;
    if (docs.includes("job")) learnedFor.current = who(x, mailboxes);
    setEdited((e) => ({ ...e, ...Object.fromEntries(docs.map((k) => [k, false])) }));
    setDrafts((d) => ({ ...d, ...Object.fromEntries(docs.map((k) => [k, { state: "running", why: "", text: "" }])) }));
    try { took((await api.post("/api/setup/first-run/about/learn", { ...x, docs })).data.drafts || {}); }
    catch (e) { setDrafts((d) => ({ ...d, ...Object.fromEntries(docs.map((k) => [k, { state: "failed", why: errText(e), text: "" }])) })); }
  };
  // a draft as the owner left it, kept: only when it was written or they wrote it themselves
  const accept = (k) => (drafts[k].state === "ready" || edited[k]) && texts[k].trim()
    ? api.post("/api/setup/first-run/about/accept", { doc: k, text: texts[k] }) : Promise.resolve();
  // ...and the workstreams under the job, sent with the same Next - still grouping, kept with the defaults once they land (wsAnswer)
  const acceptWs = () => { const x = wsAnswer(drafts.workstreams, texts.workstreams, edited.workstreams); return x ? api.post("/api/setup/first-run/about/accept", x).then(() => { loadWorkstreams(true); }) : Promise.resolve(); };   // ...two kept here are his profiles at once: the pickers and labels read the list again
  // ON ITS STEP THE GROUPING IS UNDER WAY (the owner, 2026-11-06): queued behind the job as the mailboxes are passed; one never started
  // (setup reopened, a draft cleared) starts as the step opens - once, so a mail that shows nothing is not read over and over
  const wsStarted = useRef(false);
  useEffect(() => {
    if (step !== "job" || !a || wsStarted.current || drafts.workstreams.state !== "none") return;
    wsStarted.current = true; learn(["workstreams"]);
  }, [step, a, drafts.workstreams.state]);
  const save = async () => {
    setBusy("save"); setErr("");
    try { await accept("soul"); await api.post("/api/setup/first-run/about", { ...a, job: drafts.job.state === "ready" || edited.job ? texts.job : "" }); onSaved?.(); }
    catch (e) { setErr(errText(e)); }
    setBusy("");
  };
  const skip = async () => {
    setErr("");
    const to = skipTo(at);
    if (to !== null) return setAt(to);              // never past the mailboxes: Skip lands on them
    setBusy("skip");
    try { await api.post("/api/setup/first-run/about/skip"); onSaved?.(); } catch (e) { setErr(errText(e)); }
    setBusy("");
  };
  const next = async () => {
    setErr(""); setEditing("");
    if (step === "role" && who(a, mailboxes) !== learnedFor.current) learn(["job"]);     // written while the systems are picked
    // ...and all three once every mailbox is in - the job again only when a mailbox (or an answer) changed since it was written
    if (step === "mailboxes") learn(who(a, mailboxes) !== learnedFor.current ? DRAFTS : DRAFTS.filter((k) => k !== "job" && drafts[k].state === "none"));
    if (step === "soul") return save();
    if (draft) {
      setBusy("save");
      try { await accept(step); if (step === "job") await acceptWs(); } catch (e) { setBusy(""); return setErr(errText(e)); }
      setBusy("");
    }
    setAt((i) => Math.min(i + 1, STEPS.length - 1));
  };
  const back = () => { setEditing(""); return at ? setAt(at - 1) : onBack?.(); };
  const ready = !!a && (!draft || draft.state !== "running") && (step !== "mailboxes" || boxes > 0);
  const last = step === "soul";
  // THE ONE LIT MOVE (FirstRun.jsx, the owner 2026-10-19): Write it while there is no draft to look at, else the row's Next - and the
  // line names it by its label
  const working = draft?.state === "running";
  const writeLit = !!draft && ["none", "failed"].includes(draft.state);
  // ...and it says Next on every step (the owner, 2026-11-03): "Looks right", "That's all my sources" and "Save" named what each press did,
  // and a word that changes per step is one more thing to read before the same press. What it does is said on the line and in its hover
  const nextLabel = busy === "save" ? "Saving…" : "Next";
  useVerbs("setup-about", a ? [
    // ...in the walk's Nav pill, Back and Next in their own slots, as every setup step's (FirstRun, the owner 2026-11-03)
    { id: "about:back", group: "back", tone: "s", label: "Back", title: at ? "The question before" : "Your main source", run: back },
    { id: "about:next", group: "next", tone: writeLit ? "s" : "p", disabled: !ready || !!busy,
      why: draft ? `${LABEL[step].toLowerCase()} is still being written` : step === "mailboxes" ? "connect a source first" : "",
      label: nextLabel,
      title: last ? "Saved to what Taskuary knows about you - change it any time in Settings" : step === "mailboxes" ? "Every place your work comes in is connected"
        : draft ? "Kept as it is here - change it any time in Settings" : "The next question", run: next },
  ] : [], !!a && !hidden);
  // the question, under its heading; a draft being written or one that failed says so where the draft will be, once
  const says = draft && SAYS[step];
  const line = !a ? "" : draft ? (["ready", "none"].includes(draft.state) ? says[draft.state] : "")
    : step === "mailboxes" ? (boxes ? `${boxes === 1 ? "One source is" : `${boxes} sources are`} connected. ${ASK.mailboxes} Then press ${nextLabel}.`
      : "Connect your email, chat or task system with its card - your job is read from everything you connect.")
    // ...and "the ones ticked" only when the mail ticked some: with none it pointed at nothing
    : step === "systems" && !reading && !seen.length ? `Which systems do you work in? Type each one and press Add a system. Then press ${nextLabel}.`
    : `${ASK[step]} Then press ${nextLabel}.`;
  if (!a) return err ? <Typography sx={{ color: "var(--tq-danger, #9b2c2c)", fontSize: 13 }}>{err}</Typography> : <CircularProgress size={16} />;

  const set = (k) => (e) => { touched.current.add(k); setA((x) => ({ ...x, [k]: e.target.value })); };
  const has = (s) => a.systems.includes(s);
  const toggle = (s) => { touched.current.add("systems"); setA((x) => ({ ...x, systems: has(s) ? x.systems.filter((y) => y !== s) : [...x.systems, s] })); };
  const addOther = () => {
    const v = other.trim();
    if (v && !has(v)) { touched.current.add("systems"); setA((x) => ({ ...x, systems: [...x.systems, v] })); setSeen((x) => [...new Set([...x, v])]); }
    setOther("");
  };
  const field = { "& .MuiInputBase-root": { fontSize: 15, bgcolor: "var(--tq-panel, #fff)" } };
  const enter = (e) => { if (e.key === "Enter" && !e.shiftKey) { e.preventDefault(); next(); } };
  const shown = all ? [...new Set([...seen, ...offered])] : seen;
  const text = draft ? texts[step] : "";
  // ONE SHAPE FOR ALL TEN (the owner, 2026-11-03: a lone card, a bare "Write it again" and no way forward on "What you work on"): the question's
  // name with where it stands beside it, what to answer, then one quiet line of the step's own small moves - Skip at its far end. The way on
  // is always the bar's Next in the corner
  const quiet = { color: DIM, fontSize: 12.5, minWidth: 0, px: 1 };
  const moves = [
    ...(step === "systems" ? [<Button key="all" size="small" sx={quiet} onClick={() => setAll((v) => !v)}>{all ? "Show only mine" : "Show the full list"}</Button>] : []),
    ...(draft && !working ? [
      ...(text.trim() ? [<Button key="edit" size="small" sx={quiet} onClick={() => setEditing((v) => (v === step ? "" : step))}>
        {editing === step ? "Done editing" : "Edit"}</Button>] : []),
      <Button key="write" size="small" sx={quiet} onClick={() => { setEditing(""); learn([step]); }} disabled={!!busy}
        data-tq-setup-lit={writeLit ? "about" : undefined}>{draft.state === "none" ? "Write it" : "Write it again"}</Button>] : []),
  ];
  const under = step === "job";          // what you work on, under the job
  // ...and Skip only while nothing runs on this question: the email being read is not a thing to skip past (the owner, 2026-11-20)
  const skipper = !again && canSkip(step) && !reading && !working && !(under && drafts.workstreams.state === "running");
  return (
    <Box data-tq-firstrun-about={step} sx={{ display: "flex", flexDirection: "column", gap: 1.5, maxWidth: 720, width: "100%", mx: "auto" }}>
      <Box sx={{ display: "flex", alignItems: "baseline", justifyContent: "space-between", gap: 2, flexWrap: "wrap" }}>
        <Typography component="h2" sx={{ fontSize: 17, fontWeight: 600, color: INK, m: 0 }}>{LABEL[step]}</Typography>
        <Typography sx={{ color: FAINT, fontSize: 12, whiteSpace: "nowrap" }}>About your work · {counter(at)}</Typography>
      </Box>
      {line && <Typography role="status" data-tq-setup-line="" sx={{ color: DIM, fontSize: 14, mt: -0.5 }}>{line}</Typography>}
      {["name", "org", "role"].includes(step) && <>
        <TextField key={step} size="small" fullWidth autoFocus value={a[step]} onChange={set(step)} onKeyDown={enter} sx={field}
          inputProps={{ "aria-label": LABEL[step] }} />
        {reading && !a[step] && <Box sx={{ display: "flex", gap: 1, alignItems: "center" }}><CircularProgress size={13} />
          <Typography sx={{ color: DIM, fontSize: 13 }}>Reading your email to fill this in - you can type it yourself.</Typography></Box>}
      </>}
      {step === "signature" && <>
        <TextField multiline fullWidth minRows={4} value={a.signature || ""} onChange={set("signature")} sx={{ ...field, "& textarea": { fontSize: 14 } }}
          inputProps={{ "aria-label": LABEL.signature }} />
        {reading && !a.signature && <Box sx={{ display: "flex", gap: 1, alignItems: "center" }}><CircularProgress size={13} />
          <Typography sx={{ color: DIM, fontSize: 13 }}>Reading your sent mail for it…</Typography></Box>}
        <Typography sx={{ color: DIM, fontSize: 12 }}>How it sits under an email:</Typography>
        <Box data-tq-signature-preview="" sx={{ border: "1px solid var(--tq-border, #ddd5c6)", borderRadius: 1.5, bgcolor: "var(--tq-panel, #fff)", px: 2, py: 1.25, fontSize: 13.5,
          whiteSpace: "pre-line", color: "var(--tq-text, #2b2b2b)", maxWidth: 520 }}>
          {"Hi Erin,\n\nThanks - that's done.\n\n"}{(a.signature || "").trim() || <span style={{ color: DIM }}>(no signature - leave it blank and drafts sign the way your writing style does)</span>}
        </Box>
      </>}
      {step === "systems" && <>
        {reading && <Box sx={{ display: "flex", gap: 1, alignItems: "center" }}><CircularProgress size={13} />
          <Typography sx={{ color: DIM, fontSize: 13 }}>Reading your email for the systems you use…</Typography></Box>}
        {shown.length > 0 && <Box sx={{ display: "flex", flexWrap: "wrap", gap: 0.6 }}>
          {shown.map((s) => <Chip key={s} label={s} size="small" clickable onClick={() => toggle(s)}
            color={has(s) ? "primary" : "default"} variant={has(s) ? "filled" : "outlined"} />)}
        </Box>}
        <Box sx={{ display: "flex", gap: 1, maxWidth: 460, alignItems: "center" }}>
          <TextField size="small" fullWidth value={other} onChange={(e) => setOther(e.target.value)} sx={field}
            inputProps={{ "aria-label": "Another system" }} onKeyDown={(e) => { if (e.key === "Enter") { e.preventDefault(); addOther(); } }} />
          <Button size="small" variant="outlined" onClick={addOther} disabled={!other.trim()} sx={{ whiteSpace: "nowrap", flexShrink: 0 }}>Add a system</Button>
        </Box>
      </>}
      {step === "mailboxes" && <>
        <Box data-tq-mailboxes="" sx={{ display: "flex", flexDirection: "column", gap: 0.4 }}>
          {boxes ? mailboxes.map((m) => <Typography key={m.address} sx={{ fontSize: 14 }}>{m.address}
            <span style={{ color: DIM, fontSize: 12.5 }}> · {KIND[m.type] || m.title || "Email"}</span></Typography>)
            : <Typography sx={{ color: DIM, fontSize: 13.5 }}>Nothing is connected yet.</Typography>}
        </Box>
        {mailShelf}
      </>}
      {draft && <Box data-tq-draft={draft.state} sx={{ display: "flex", flexDirection: "column", gap: 1.25 }}>{working ? (
        <Box sx={{ display: "flex", gap: 1, alignItems: "center" }}><CircularProgress size={14} />
          <Typography sx={{ color: DIM, fontSize: 13.5 }}>{says.running}</Typography></Box>
      ) : <>
        {draft.state === "failed" && <Typography data-tq-draft-failed="" sx={{ color: "var(--tq-danger, #9b2c2c)", fontSize: 13.5 }}>
          {says.failed(draft.why)}</Typography>}
        {/* READ AS A DOCUMENT, not its markdown (the owner, 2026-10-16: the box showed "### What my job is"): Edit opens the text */}
        {editing === step || !text.trim()
          ? <TextField key={step} multiline fullWidth minRows={10} maxRows={22} value={text} sx={{ ...field, "& textarea": { fontSize: 14, lineHeight: 1.5 } }}
            onChange={(e) => { const v = e.target.value; setEdited((x) => ({ ...x, [step]: true })); setTexts((x) => ({ ...x, [step]: v })); }}
            inputProps={{ "aria-label": LABEL[step] }} autoFocus={editing === step} />
          : <Box data-tq-job-read="" sx={{ border: "1px solid var(--tq-border, #ddd5c6)", borderRadius: 1.5, bgcolor: "var(--tq-panel, #fff)", px: 2, py: 1, maxHeight: under ? "36vh" : "52vh", overflowY: "auto",
              "& h2": { fontSize: 15.5, fontWeight: 700, mt: 2, mb: 0.5, borderBottom: "1px solid var(--tq-border, #ece6db)" }, "& h2:first-of-type": { mt: 0.5 },
              "& h3": { fontSize: 14.5, fontWeight: 700, mt: 1.5, mb: 0.5 }, "& h3:first-of-type": { mt: 0.5 }, "& ul": { pl: 2.5, my: 0.5 },
              "& li": { fontSize: 14, lineHeight: 1.55, mb: 0.4 } }}><Md text={text} /></Box>}
      </>}</Box>}
      {/* ...the job's own Edit and Write it again stay under the job, not under the list that follows it */}
      {under && moves.length > 0 && <Box data-tq-job-moves="" sx={{ display: "flex", alignItems: "center", gap: 0.5, ml: -1, mt: -0.75 }}>{moves}</Box>}
      {under && <WorkstreamsSection d={drafts.workstreams} text={texts.workstreams} busy={!!busy} onAgain={() => learn(["workstreams"])}
        onChange={(v) => { setEdited((x) => ({ ...x, workstreams: true })); setTexts((x) => ({ ...x, workstreams: v })); }} />}
      {note && !draft && <Typography sx={{ color: DIM, fontSize: 13 }}>{note}</Typography>}
      {err && <Typography sx={{ color: "var(--tq-danger, #9b2c2c)", fontSize: 13 }}>{err}</Typography>}
      {((!under && moves.length > 0) || skipper) && <Box data-tq-about-moves="" sx={{ display: "flex", alignItems: "center", gap: 0.5, ml: -1, flexWrap: "wrap" }}>
        {!under && moves}
        {skipper && <Button size="small" disabled={!!busy} onClick={skip} sx={{ ...quiet, ml: "auto" }}>Skip these questions</Button>}
      </Box>}
    </Box>
  );
}

// WHAT YOU WORK ON, UNDER THE JOB (the owner, 2026-11-06) - and the same list on About you: grouping, its line in place where the list
// will be and why Next need not wait; failed, why and Write it again; else the list to answer. `d` is the draft {state, why}
export function WorkstreamsSection({ d, text, onChange, onAgain = null, busy = false, later = WS_LATER, heading = true }) {
  const quiet = { color: DIM, fontSize: 12.5, minWidth: 0, px: 1, ml: -1 };
  return (
    <Box data-tq-workstreams={d.state} sx={{ display: "flex", flexDirection: "column", gap: 1, mt: heading ? 1 : 0 }}>
      {heading && <Typography component="h3" sx={{ fontSize: 15, fontWeight: 600, color: INK, m: 0 }}>What you work on</Typography>}
      {d.state === "running" ? <>
        <Box sx={{ display: "flex", gap: 1, alignItems: "center" }}><CircularProgress size={14} />
          <Typography sx={{ color: DIM, fontSize: 13.5 }}>{SAYS.workstreams.running}</Typography></Box>
        {later && <Typography data-tq-workstreams-later="" sx={{ color: FAINT, fontSize: 12.5 }}>{later}</Typography>}
      </> : d.state === "failed" ? <>
        <Typography data-tq-draft-failed="" sx={{ color: "var(--tq-danger, #9b2c2c)", fontSize: 13.5 }}>{SAYS.workstreams.failed(d.why)}</Typography>
        {onAgain && <Box><Button size="small" sx={quiet} disabled={busy} onClick={onAgain}>Write it again</Button></Box>}
      </> : <WorkstreamsConfirm text={text} onChange={onChange} />}
    </Box>
  );
}

// THE ONE SCREEN: each workstream the mail showed - its name to change, Personal to tick (never learned from), Keep to untick - and
// what JOB.md will say about it. The answer is the list as left: [{slug, name, personal, keep}] (firstrun.accept -> wsboot.confirm).
export const parseWorkstreams = (text) => { try { const x = JSON.parse(text || "[]"); return Array.isArray(x) ? x : []; } catch { return []; } };
export function WorkstreamsConfirm({ text, onChange }) {
  const rows = parseWorkstreams(text);
  const put = (i, patch) => onChange(JSON.stringify(rows.map((r, j) => (j === i ? { ...r, ...patch } : r))));
  if (!rows.length) return <Typography sx={{ color: DIM, fontSize: 13.5 }}>Your mail did not show separate workstreams yet.</Typography>;
  // ONE LIST, EACH LINE READ AT A GLANCE (the owner, 2026-11-03: "Personal" and "Keep" ticked on a lone card said nothing): the box at the
  // start keeps a workstream, the name is the field beside it, and "Personal" is spelled out once above and again on the line it marks
  return (
    <Box data-tq-workstreams-confirm="" sx={{ display: "flex", flexDirection: "column", gap: 1 }}>
      {/* ONE TICK (the owner, 2026-11-09: "either you want taskuary to use this or not. no need for personal button. wording is confusing") */}
      <Typography sx={{ fontSize: 13, color: DIM }}>Taskuary uses what's ticked. Untick anything that isn't your work.</Typography>
      <Box sx={{ border: "1px solid var(--tq-border, #ddd5c6)", borderRadius: 1.5, bgcolor: "var(--tq-panel, #fff)" }}>
        {rows.map((r, i) => { const kept = r.keep !== false; return (
          <Box key={r.slug} data-tq-workstream-row={r.slug} sx={{ px: 1.5, py: 1.25, "& + &": { borderTop: "1px solid var(--tq-border, #ece6db)" } }}>
            <Box sx={{ display: "flex", alignItems: "center", gap: 1 }}>
              <Checkbox size="small" checked={kept} onChange={(e) => put(i, { keep: e.target.checked })} sx={{ p: 0.5, ml: -0.5 }}
                inputProps={{ "aria-label": `Keep ${r.name || "this workstream"}` }} />
              <TextField size="small" value={r.name} onChange={(e) => put(i, { name: e.target.value })} disabled={!kept}
                sx={{ flex: 1, minWidth: 0, "& .MuiInputBase-root": { fontSize: 14.5 } }} inputProps={{ "aria-label": "Workstream name" }} />
            </Box>
            <Box sx={{ pl: 4, pt: 0.5, opacity: kept ? 1 : 0.55 }}>
              {!kept ? <Typography sx={{ fontSize: 12.5, color: DIM }}>Left out - Taskuary won't use this.</Typography> : <>
                {r.about && <Typography sx={{ fontSize: 13, color: DIM }}>{r.about}</Typography>}
                {r.section && <Box sx={{ mt: 0.25, "& ul": { pl: 2.5, my: 0.25 }, "& li": { fontSize: 13.5, lineHeight: 1.5 } }}><Md text={r.section} /></Box>}
                {/* ...and, once there are two profiles, what else is this one's own: its accounts and what was learned under it (2026-11-26) */}
                {!!r.accounts?.length && <Typography data-tq-profile-accounts="" sx={{ fontSize: 12.5, color: DIM, mt: 0.5 }}>Accounts: {r.accounts.join(", ")}</Typography>}
                {!!r.memories?.length && <Box data-tq-profile-memories="" sx={{ mt: 0.5, "& ul": { pl: 2.5, my: 0.25 }, "& li": { fontSize: 12.5, lineHeight: 1.5, color: DIM } }}>
                  <Typography sx={{ fontSize: 12.5, color: DIM }}>Learned here:</Typography><Md text={r.memories.map((x) => `- ${x}`).join("\n")} /></Box>}
              </>}
            </Box>
          </Box>); })}
      </Box>
    </Box>
  );
}
