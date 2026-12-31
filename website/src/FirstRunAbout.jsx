// IS THIS YOU? - ONE PAGE OF WHAT THE MAIL SAYS ABOUT HIM (the owner, 2026-12-24: "maybe we can combine all the 3 different steps in the "is this
// you?" that I agree with"; it was nine questions, one a screen). Taskuary reads the mail as the page opens (firstrun.read_me) and fills it in as each
// part comes back: name, title, organisation, signature, systems; then the job with what he works on, how he writes and how he likes to work. Nothing
// here has to be typed, and a box or a draft he touched is his whatever comes back after - kept however he leaves the page. What is still being read has
// its place already, and what he works on, as long as it turns out, comes last: nothing he is reading is pushed away.
// ONE BUTTON, in the row's Next slot: Looks right once it is all there; while any of it is being written, his tasks - the page keeps what it finds and
// waits for him under the top bar's Setup.
import React, { useCallback, useEffect, useLayoutEffect, useRef, useState } from "react";
import { Box, Button, Checkbox, Chip, CircularProgress, LinearProgress, TextField, Typography } from "@mui/material";
import api from "./api";
import AgentSignature from "./AgentSignature.jsx";
import StepHead from "./StepHead.jsx";
import { DIM, FAINT, INK } from "./theme.jsx";
import { useVerbs } from "./actionRow.js";
import { Md } from "./md.jsx";
import { loadWorkstreams } from "./Workstream.jsx";

import { DRAFTS, textsUnder, typed, under, writing, wsAnswer } from "./aboutWork.js";

const errText = (e) => e?.response?.data?.detail || e?.message || "That didn't work.";
const LINE = "var(--tq-border, #ddd5c6)", PANEL = "var(--tq-panel, #fff)", BAD = "var(--tq-danger, #9b2c2c)";
const NONE = { state: "none", why: "", text: "" };
const EMPTY = { name: "", role: "", org: "", signature: "", systems: [] };
const quiet = { color: DIM, fontSize: 12.5, minWidth: 0, px: 1 };
const PARTS = [
  { key: "job", title: "Your job", running: "Reading the last three months of your mail for what you do" },
  { key: "style", title: "How you write", running: "Reading your sent mail for how you write" },
  { key: "soul", title: "How you like to work", running: "Reading how you work with people" },
  { key: "workstreams", title: "What you work on", running: "Reading the last six months of your mail for what you work on" },
];

const Busy = ({ children, sx }) => (
  <Typography sx={{ color: FAINT, fontSize: 13.5, ...sx }}>{children}</Typography>
);

// a few lines of a long draft, faded where it is cut, and the rest one press away; the room it takes is there before the words are
const FOLD = 148;
function Fold({ children, text, open, onLong }) {
  const ref = useRef(null), [long, setLong] = useState(false);
  useLayoutEffect(() => {
    const el = ref.current;
    if (!el) return undefined;
    const f = () => { const x = el.scrollHeight > FOLD + 24; setLong(x); onLong(x); };
    f(); if (typeof ResizeObserver === "undefined") return undefined;
    const ro = new ResizeObserver(f); ro.observe(el);
    return () => ro.disconnect();
  }, [text, onLong]);
  const cut = long && !open, fade = cut ? "linear-gradient(#000 62%, transparent)" : undefined;
  return (
    <Box sx={{ minHeight: FOLD, maxHeight: cut ? FOLD : undefined, overflow: "hidden", maskImage: fade, WebkitMaskImage: fade }}>
      <Box ref={ref} data-tq-job-read="" sx={{ "& h2, & h3": { fontSize: 13.5, fontWeight: 700, color: INK, mt: 1.25, mb: 0.25 }, "& > :first-of-type h2, & > :first-of-type h3, & h2:first-of-type, & h3:first-of-type": { mt: 0 },
        "& p": { fontSize: 14, lineHeight: 1.55, my: 0.5 }, "& ul": { pl: 2.5, my: 0.25 }, "& li": { fontSize: 14, lineHeight: 1.55, mb: 0.25 } }}>{children}</Box>
    </Box>);
}

// a draft as he left it, kept - what he works on as the list he ticked, and then the pickers and labels read it again
const acceptDraft = async (k, { texts, edited, drafts }) => {
  const x = k === "workstreams" ? wsAnswer(drafts.workstreams, texts.workstreams, edited.workstreams) : { doc: k, text: texts[k] };
  if (x) await api.post("/api/setup/first-run/about/accept", x);
  if (x && k === "workstreams") loadWorkstreams(true);
};

// ONE DRAFT: its name, what it says and its own small moves. Read as a document, never its markdown (the owner, 2026-10-16); Edit opens the text
function Draft({ part, d, reading, text, onText, onAgain, busy, list = null }) {
  const [editing, setEditing] = useState(false), [open, setOpen] = useState(false), [long, setLong] = useState(false), box_ = useRef(null);
  const working = d.state === "running" || (d.state === "none" && reading), box = editing || (!working && !text.trim());
  // ...the press that goes with its words leaves the keyboard on this part, never at the top of the page
  const again = () => { setEditing(false); box_.current?.focus(); onAgain(); };
  return (
    <Box component="section" ref={box_} tabIndex={-1} aria-label={part.title} data-tq-draft={working ? "running" : d.state} data-tq-draft-key={part.key}
      sx={{ border: `1px solid ${LINE}`, borderRadius: 2.5, bgcolor: PANEL, px: { xs: 1.75, sm: 2.25 }, py: 1.5, display: "flex", flexDirection: "column", gap: 0.75, outline: 0 }}>
      <Box sx={{ display: "flex", alignItems: "center", minHeight: 30, gap: 0.5, flexWrap: "wrap" }}>
        <Typography component="h3" sx={{ fontSize: 15, fontWeight: 600, color: INK, m: 0, mr: "auto" }}>{part.title}</Typography>
        {!working && <>
          {!list && !box && long && <Button size="small" sx={quiet} aria-expanded={open} aria-label={`${open ? "Show less" : "Show all"}: ${part.title}`} onClick={() => setOpen((v) => !v)}>{open ? "Show less" : "Show all"}</Button>}
          {!list && !!text.trim() && <Button size="small" sx={quiet} aria-label={`${editing ? "Done editing" : "Edit"}: ${part.title}`} onClick={() => setEditing((v) => !v)}>{editing ? "Done" : "Edit"}</Button>}
          <Button size="small" sx={{ ...quiet, mr: -1 }} disabled={busy} aria-label={`Write it again: ${part.title}`} onClick={again}>
            {d.state === "none" ? "Write it" : "Write it again"}</Button>
        </>}
      </Box>
      {working ? <Box sx={{ minHeight: FOLD }}><Busy>{part.running}</Busy></Box> : <>
        {d.state === "empty" && <Typography sx={{ color: DIM, fontSize: 13.5 }}>{d.why}</Typography>}
        {d.state === "failed" && <Typography data-tq-draft-failed="" sx={{ color: BAD, fontSize: 13.5 }}>{`Taskuary couldn't ${list ? "tell" : "write"} this from your mail (${d.why}).${list ? "" : " Say it in your own words, or leave it empty."}`}</Typography>}
        {list ? (d.state === "ready" ? list : d.state === "none" && <Typography sx={{ color: DIM, fontSize: 13.5 }}>Your mail did not show separate workstreams yet.</Typography>) : box ? <TextField multiline fullWidth minRows={editing ? 8 : 4} maxRows={22} value={text} autoFocus={editing} onFocus={() => setEditing(true)} onChange={(e) => onText(e.target.value)}
          sx={{ "& textarea": { fontSize: 14, lineHeight: 1.55 } }} inputProps={{ "aria-label": part.title }} />
          : <Fold text={text} open={open} onLong={setLong}><Md text={text} /></Fold>}
      </>}
    </Box>
  );
}

// `onSaved`: Looks right, all of it kept. `onLeave`: on to his tasks with the page still to answer. `onSource`: back to where another source is added
export default function FirstRunAbout({ onSaved, onLeave, onBack, onSource, sources = [], hidden = false }) {
  const [data, setData] = useState(null), [a, setA] = useState(EMPTY), [texts, setTexts] = useState({ job: "", workstreams: "", style: "", soul: "" });
  const [edited, setEdited] = useState({}), [seen, setSeen] = useState([]), [other, setOther] = useState(""), [all, setAll] = useState(false);
  const [busy, setBusy] = useState(""), [err, setErr] = useState(""), [fails, setFails] = useState(0);
  const touched = useRef(new Set()), editedRef = useRef({}); editedRef.current = edited;
  const mine = useRef(null), here = useRef(true); mine.current = { a, texts, edited, drafts: data?.drafts || {} };
  // what the server has, under what he typed (aboutWork.js)
  const took = useCallback((x) => {
    setData(x); setA((m) => under(m, x, touched.current)); setTexts((m) => textsUnder(m, x.drafts, editedRef.current));
    setSeen((s) => [...new Set([...s, ...(x.systems || [])])]);
  }, []);
  // ...it starts the read, or finds it under way (one read of the mail however often the page is opened); not answered, it asks again by itself
  const read = useCallback(() => api.post("/api/setup/first-run/about/read", typed(mine.current.a, touched.current), { timeout: 30000 })
    .then((r) => { if (here.current) { setErr(""); took(r.data); } }).catch((e) => { if (here.current) { setErr(errText(e)); setFails((n) => n + 1); } }), [took]);
  useEffect(() => { here.current = true; read(); return () => { here.current = false; }; }, [read]);
  useEffect(() => {
    if (data || !fails) return undefined;
    const id = setTimeout(read, 3000);
    return () => clearTimeout(id);
  }, [data, fails, read]);
  const going = writing(data);
  const [pollError, setPollError] = useState(false);
  useEffect(() => {
    if (!going) return undefined;
    let on = true;
    const id = setTimeout(() => api.get("/api/setup/first-run/about", { timeout: 15000 }).then((r) => {
      if (on) { setPollError(false); took(r.data); }
    }).catch(() => {
      if (on) { setPollError(true); setData((d) => ({ ...d })); }
    }), 2500);
    return () => { on = false; clearTimeout(id); };
  }, [data, going, took]);

  const drafts = Object.fromEntries(DRAFTS.map((k) => [k, data?.drafts?.[k] || NONE])), reading = data?.reading?.state === "running";
  const say = (k, v) => { setEdited((x) => ({ ...x, [k]: true })); setTexts((x) => ({ ...x, [k]: v })); };
  const again = async (k) => {
    setErr(""); editedRef.current = { ...editedRef.current, [k]: false }; setEdited((x) => ({ ...x, [k]: false }));
    setData((d) => ({ ...d, drafts: { ...d.drafts, [k]: { ...NONE, state: "running" } } }));
    try { await api.post("/api/setup/first-run/about/learn", { ...typed(a, touched.current), docs: [k] }, { timeout: 30000 }); took((await api.get("/api/setup/first-run/about", { timeout: 15000 })).data); }
    catch (e) {
      setErr(errText(e));
      setData((d) => ({ ...d, drafts: { ...d.drafts, [k]: drafts[k] } }));
    }
  };
  // WHAT HE TYPED IS KEPT HOWEVER HE LEAVES - his tasks, Back, another source, a step on the strip, the top bar - and only that: what the mail guessed is
  // still a guess when he comes back
  const sent = () => { touched.current = new Set(); mine.current = { ...mine.current, edited: {} }; setEdited({}); };      // ...kept: leaving has nothing left to send
  const keepMine = useCallback(async () => {
    const m = mine.current, his = typed(m.a, touched.current), docs = DRAFTS.filter((k) => m.edited[k]);
    if (Object.keys(his).length) await api.post("/api/setup/first-run/about/read", his);
    for (const k of docs) await acceptDraft(k, m);
    sent();
  }, []);
  useEffect(() => () => { keepMine().catch(() => {}); }, [keepMine]);
  const press = (name, go, then) => async () => { setBusy(name); setErr(""); try { await go(); await then?.(); } catch (e) { setErr(errText(e)); } setBusy(""); };
  const right = press("right", async () => {
    const m = mine.current;
    for (const k of ["workstreams", "style", "soul"]) if (k === "workstreams" || m.edited[k]) await acceptDraft(k, m);
    await api.post("/api/setup/first-run/about", { ...m.a, ...(m.edited.job ? { job: m.texts.job } : {}) });
    sent();
  }, onSaved);
  const leave = press("leave", keepMine, onLeave);
  useVerbs("setup-about", [
    { id: "about:back", group: "back", tone: "s", label: "Back", title: "Your main source", run: onBack },
    !data ? null : going ? { id: "about:next", group: "next", tone: "p", disabled: !!busy, label: "Go to my tasks", title: "This page carries on without you - Setup on the top bar brings it back", run: leave }
      : { id: "about:next", group: "next", tone: "p", disabled: !!busy, label: busy === "right" ? "Saving…" : "Looks right", title: "Kept - change any of it later in Settings", run: right },
  ].filter(Boolean), !hidden);
  if (!data) return err ? <Typography role="alert" sx={{ color: BAD, fontSize: 13 }}>{err} Trying again in a moment.</Typography> : <CircularProgress size={16} aria-label="Reading what Taskuary knows about you" />;

  const change = (k, v) => { touched.current.add(k); setA((x) => ({ ...x, [k]: v })); };
  const set = (k) => (e) => change(k, e.target.value);
  const systems = (f) => { touched.current.add("systems"); setA((x) => ({ ...x, systems: f(x.systems) })); };
  const has = (s) => a.systems.includes(s);
  const add = () => { const v = other.trim(); if (v && !has(v)) { systems((x) => [...x, v]); setSeen((x) => [...new Set([...x, v])]); } setOther(""); };
  const shown = all ? [...new Set([...seen, ...(data.offered || [])])] : seen;
  const label = (k, words) => <Box sx={{ display: "flex", alignItems: "center", gap: 0.75, mb: 0.5, minHeight: 18 }}>
    <Typography component={k === "systems" ? "span" : "label"} htmlFor={k === "systems" ? undefined : `tq-you-${k}`} sx={{ fontSize: 12.5, fontWeight: 600, color: DIM }}>{words}</Typography></Box>;
  const field = (k, words, extra = {}) => <Box key={k} sx={{ minWidth: 0 }}>{label(k, words)}
    <TextField size="small" fullWidth id={`tq-you-${k}`} value={a[k]} onChange={set(k)} placeholder={reading ? "Reading your mail…" : ""} sx={{ "& .MuiInputBase-root": { fontSize: 14.5 } }} {...extra} /></Box>;
  const why = data.reading?.state === "failed" ? data.reading.why : "";
  const line = going && pollError ? "Waiting for a connection. Retrying automatically…" : going ? "Taskuary is filling this in from your mail. No need to wait: go to your tasks, and it will be here when you come back."
    : why ? `Taskuary couldn't read this from your mail (${why}). Type what you'd like it to know, then press Looks right.`
      : "This is what your mail says about you. Fix anything that's wrong, then press Looks right.";
  const names = sources.map((s) => s.address || s.title).filter(Boolean);
  return (
    <Box data-tq-firstrun-about={going ? "writing" : "ready"} sx={{ display: "flex", flexDirection: "column", gap: 2, width: "100%" }}>
      <StepHead title="Is this you?" line={<>{line}{why && !going && <Button size="small" sx={{ ...quiet, ml: 0.5, py: 0 }} onClick={read}>Read it again</Button>}</>}>
        <Typography sx={{ color: FAINT, fontSize: 12.5, overflowWrap: "anywhere" }}>{names.length ? `Read from ${names.join(", ")}` : "Nothing is connected yet"}{" · "}
          <Box component="button" type="button" data-tq-about-source="" onClick={onSource} sx={{ border: 0, bgcolor: "transparent", p: 0, font: "inherit", color: DIM, cursor: "pointer", textDecoration: "underline", textUnderlineOffset: 2,
            "&:hover": { color: INK } }}>Add another source</Box></Typography>
        {/* ONE COUNT FOR THE WHOLE PAGE, never a spinner on each part (the owner, 2026-12-31); its room is kept once it is done, so nothing under it moves */}
        <Box data-tq-about-progress="" sx={{ minHeight: 34, mt: 1 }}>{going && <>
          <Typography role="status" sx={{ color: INK, fontSize: 13.5, mb: 0.5 }}>{data.progress?.text || "Reading your mail"}</Typography>
          <LinearProgress aria-label="Progress" {...(data.progress?.of ? { variant: "determinate", value: Math.round(100 * data.progress.n / data.progress.of) } : {})} sx={{ height: 5, borderRadius: 99 }} /></>}</Box>
      </StepHead>
      {err && <Typography role="alert" sx={{ color: BAD, fontSize: 13 }}>{err}</Typography>}
      <Box component="section" aria-label="About you" sx={{ border: `1px solid ${LINE}`, borderRadius: 2.5, bgcolor: PANEL, px: { xs: 1.75, sm: 2.25 }, py: 1.75, display: "flex", flexDirection: "column", gap: 1.5 }}>
        <Box sx={{ display: "grid", gridTemplateColumns: { xs: "1fr", sm: "1fr 1fr" }, gap: 1.5 }}>
          {field("name", "Your name")}{field("role", "Your job title")}
          <Box sx={{ gridColumn: { sm: "1 / -1" } }}>{field("org", "Your organisation")}</Box>
          <Box sx={{ gridColumn: { sm: "1 / -1" }, minWidth: 0 }} data-tq-you-signature="">{label("signature", "Your email signature")}
            <AgentSignature bare value={a.signature} profile={a} onUse={(v) => change("signature", v)}
              plain={<TextField size="small" fullWidth id="tq-you-signature" value={a.signature} onChange={set("signature")} multiline minRows={4}
                sx={{ mb: 0.5, "& .MuiInputBase-root": { fontSize: 14.5 } }} helperText="Your agents put this under the emails they write. You can change it before one is sent." />} />
          </Box>
        </Box>
        <Box>
          {label("systems", "Systems you work in")}
          <Box data-tq-systems="" sx={{ display: "flex", flexWrap: "wrap", gap: 0.75, alignItems: "center", alignContent: "flex-start", minHeight: 26 }}>
            {shown.map((s) => <Chip key={s} label={s} size="small" clickable aria-pressed={has(s)} onClick={() => systems((x) => (has(s) ? x.filter((y) => y !== s) : [...x, s]))}
              color={has(s) ? "primary" : "default"} variant={has(s) ? "filled" : "outlined"} />)}
            {(data.offered || []).some((s) => !seen.includes(s)) && <Button size="small" sx={quiet} onClick={() => setAll((v) => !v)}>{all ? "Show only mine" : "Show the full list"}</Button>}
          </Box>
          <TextField size="small" value={other} placeholder="Add a system" onChange={(e) => setOther(e.target.value)} onBlur={add} onKeyDown={(e) => { if (e.key === "Enter") { e.preventDefault(); add(); } }}
              inputProps={{ "aria-label": "Add a system" }} sx={{ width: "100%", maxWidth: 320, mt: 1, "& .MuiInputBase-root": { fontSize: 14.5 } }} />
        </Box>
      </Box>
      {PARTS.map((p) => <Draft key={p.key} part={p} d={drafts[p.key]} reading={reading} text={texts[p.key]} busy={!!busy} onText={(v) => say(p.key, v)} onAgain={() => again(p.key)}
        list={p.key === "workstreams" ? <WorkstreamsConfirm brief text={texts.workstreams} onChange={(v) => say("workstreams", v)} /> : null} />)}
      {!going && <Typography component="button" type="button" data-tq-about-later="" disabled={!!busy} onClick={leave}
        sx={{ alignSelf: "center", border: 0, bgcolor: "transparent", p: 0, font: "inherit", fontSize: 12.5, color: FAINT, cursor: "pointer", "&:hover": { textDecoration: "underline", color: DIM } }}>Do this later</Typography>}
    </Box>
  );
}

// WHAT YOU WORK ON on About you: grouping, its line in place where the list will be; failed, why; else the list to answer. `d` is the draft {state, why}
export const WorkstreamsSection = ({ d, text, onChange, later = "" }) => (
  <Box data-tq-workstreams={d.state} sx={{ display: "flex", flexDirection: "column", gap: 1 }}>
    {d.state === "running" ? <>
      <Busy>Taskuary reads the last six months of your mail to see what you work on - about a minute.</Busy>
      {later && <Typography data-tq-workstreams-later="" sx={{ color: FAINT, fontSize: 12.5 }}>{later}</Typography>}
    </> : d.state === "failed" ? <Typography data-tq-draft-failed="" sx={{ color: BAD, fontSize: 13.5 }}>{`Taskuary couldn't tell what you work on from your mail (${d.why}).`}</Typography>
      : <WorkstreamsConfirm text={text} onChange={onChange} />}
  </Box>
);

// THE ONE SCREEN: each workstream the mail showed - its name to change, Personal to tick (never learned from), Keep to untick - and
// what JOB.md will say about it. The answer is the list as left: [{slug, name, personal, keep}] (firstrun.accept -> wsboot.confirm).
export const parseWorkstreams = (text) => { try { const x = JSON.parse(text || "[]"); return Array.isArray(x) ? x : []; } catch { return []; } };
export function WorkstreamsConfirm({ text, onChange, brief = false }) {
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
                {!brief && r.section && <Box sx={{ mt: 0.25, "& ul": { pl: 2.5, my: 0.25 }, "& li": { fontSize: 13.5, lineHeight: 1.5 } }}><Md text={r.section} /></Box>}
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
