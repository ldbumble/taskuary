// ONE PAGE FOR A WORKFLOW (the owner, 2026-10-15: "there are a lot of buttons in weird places in workflows"). A workflow wore
// the report wizard - Pipeline, Test & preview, Schedule & save - whose steps are about rows and a summary prompt; a workflow
// has none of those. It is what workflows.definition reads: what to do, who does it, the connections it works in, what it
// asks first, when it is done, and when it runs. Every one of those is a field here, the actions sit in one place at the top,
// and Run now is there for a workflow that is not saved yet (it saves, then runs).
import React, { useEffect, useMemo, useState } from "react";
import { Alert, Autocomplete, Box, Button, Chip, CircularProgress, MenuItem, Select, Switch, TextField, Typography } from "@mui/material";
import PlayArrowIcon from "@mui/icons-material/PlayArrow";
import DeleteOutlineIcon from "@mui/icons-material/DeleteOutline";
import api from "./api";
import { SkillDetail } from "./SkillShelf.jsx";
import { label as btnLabel } from "./buttons.js";
import { BORDER, DIM, FAINT, INK, card } from "./theme.jsx";
import { removeNow } from "./Removed.jsx";
import { effortChoices, keepEffort, modelChoices } from "./workflowBrain.js";
import WorkflowSteps from "./WorkflowSteps.jsx";
import ApproveWrite, { useWrites } from "./ApproveWrite.jsx";
import { REPAIR, REPORT_WORDS, asReport, asSteps, askFor, diffKeys, firstMissing, onlyReads, outputsOf, toSaved } from "./workflowFlow.js";
import { openAppLink } from "./appLinks.js";
import { openRun } from "./funnelPile.js";
import { useScheduleWords } from "./reportWords.js";

const parse = (s) => { try { return JSON.parse(s || "{}"); } catch { return {}; } };
const DAYS = ["Sun", "Mon", "Tue", "Wed", "Thu", "Fri", "Sat"];
const hm = (t) => { const [h, m] = String(t || "08:00").split(":"); return [Number(h) || 0, Number(m) || 0]; };
const pad = (n) => String(n).padStart(2, "0");

// the schedule as one of the shapes people say, read off whichever key the config carries
export const scheduleOf = (c) => {
  if (c.every_minutes) return { mode: "every", minutes: c.every_minutes };
  if (c.daily_at) return { mode: "daily", at: c.daily_at };
  const f = String(c.cron || "").trim().split(/\s+/);
  if (f.length === 5 && /^\d+$/.test(f[0]) && /^\d+$/.test(f[1]) && f[3] === "*") {
    const at = `${pad(f[1])}:${pad(f[0])}`;
    if (f[2] === "*" && /^[0-6](,[0-6])*$/.test(f[4])) return { mode: "weekly", at, days: f[4].split(",").map(Number) };
    if (f[2] === "*" && f[4] === "1-5") return { mode: "weekly", at, days: [1, 2, 3, 4, 5] };
    if (/^\d+$/.test(f[2]) && f[4] === "*") return { mode: "monthly", at, day: Number(f[2]) };
  }
  if (c.cron) return { mode: "cron", cron: c.cron };
  return { mode: "manual" };
};

// ...and back: exactly one key, the others cleared, so the scheduler never reads two answers
export const withSchedule = (c, s) => {
  const out = { ...c }; delete out.every_minutes; delete out.daily_at; delete out.cron;
  const [h, m] = hm(s.at);
  if (s.mode === "every" && s.minutes) out.every_minutes = Number(s.minutes);
  if (s.mode === "daily") out.daily_at = `${pad(h)}:${pad(m)}`;
  if (s.mode === "weekly") out.cron = `${m} ${h} * * ${[...(s.days?.length ? s.days : [1])].sort().join(",")}`;
  if (s.mode === "monthly") out.cron = `${m} ${h} ${s.day || 1} * *`;
  if (s.mode === "cron" && String(s.cron || "").trim()) out.cron = String(s.cron).trim();
  return out;
};
// ...a run replaces the last one unless switched off (taskuary/workflows.py replaces)
export const replacesRuns = (c) => c?.replace_runs !== false;

const Field = ({ label, hint, children }) => (
  <Box sx={{ mb: 2 }}>
    <Typography sx={{ color: INK, fontWeight: 600, fontSize: 13, mb: 0.25 }}>{label}</Typography>
    {hint && <Typography variant="caption" sx={{ color: FAINT, display: "block", mb: 0.75 }}>{hint}</Typography>}
    {children}
  </Box>
);

// WHEN IT RUNS: one picker for a workflow and a report alike (the 2026-10-21 UI audit, B3) - the report's free "daily at HH:MM" box
// saved "7am", which the scheduler cannot read. Every choice here writes a key it can (withSchedule); Custom keeps cron for the rest.
export const SchedulePicker = ({ sched, setSched, cron = "" }) => (
  <Box sx={{ display: "flex", alignItems: "center", gap: 1, flexWrap: "wrap" }}>
    <Select size="small" value={sched.mode} onChange={(e) => setSched((s) => ({ at: s.at || "08:00", days: s.days || [1], day: s.day || 1,
      minutes: s.minutes || 60, cron: s.cron || cron || "", mode: e.target.value }))} sx={{ minWidth: 190, bgcolor: "var(--tq-panel, #fff)", fontSize: 13 }}>
      <MenuItem value="manual" sx={{ fontSize: 13 }}>Only when I press Run now</MenuItem>
      <MenuItem value="daily" sx={{ fontSize: 13 }}>Every day</MenuItem>
      <MenuItem value="weekly" sx={{ fontSize: 13 }}>Every week</MenuItem>
      <MenuItem value="monthly" sx={{ fontSize: 13 }}>Every month</MenuItem>
      <MenuItem value="every" sx={{ fontSize: 13 }}>Every few minutes</MenuItem>
      <MenuItem value="cron" sx={{ fontSize: 13 }}>Custom (cron)</MenuItem>
    </Select>
    {sched.mode === "weekly" && DAYS.map((d, i) => {
      const on = (sched.days || []).includes(i);
      return <Chip key={d} size="small" label={d} variant={on ? "filled" : "outlined"} color={on ? "primary" : "default"}
        onClick={() => setSched((s) => ({ ...s, days: on ? s.days.filter((x) => x !== i) : [...(s.days || []), i] }))} />;
    })}
    {sched.mode === "monthly" && <TextField size="small" type="number" label="day" value={sched.day}
      inputProps={{ min: 1, max: 28 }} sx={{ width: 80, bgcolor: "var(--tq-panel, #fff)" }}
      onChange={(e) => setSched((s) => ({ ...s, day: Math.min(28, Math.max(1, Number(e.target.value) || 1)) }))} />}
    {/* 140, not 120: an en-US clock reads "07:00 AM" plus its clock icon, and at 120 it showed "07:00 A" cut off (the audit, 2026-11-13) */}
    {["daily", "weekly", "monthly"].includes(sched.mode) && <TextField size="small" type="time" label="at" value={sched.at}
      sx={{ width: 140, bgcolor: "var(--tq-panel, #fff)" }} onChange={(e) => setSched((s) => ({ ...s, at: e.target.value }))} />}
    {sched.mode === "every" && <TextField size="small" type="number" label="minutes" value={sched.minutes}
      sx={{ width: 110, bgcolor: "var(--tq-panel, #fff)" }} onChange={(e) => setSched((s) => ({ ...s, minutes: e.target.value }))} />}
    {sched.mode === "cron" && <TextField size="small" label="cron" value={sched.cron} placeholder="0 8 * * 1"
      sx={{ width: 160, bgcolor: "var(--tq-panel, #fff)" }} onChange={(e) => setSched((s) => ({ ...s, cron: e.target.value }))} />}
  </Box>
);


export default function WorkflowEditor({ sourceId, sources, connectors, types, draft, reload, onBack, onSaved, note, composer, lastRun,
  lastRunRec, fixRun, onFixTaken, onReport, onOpenTask = null }) {
  const cur = sources.find((s) => s.SourceId === sourceId) || null;
  const [cfg, setCfg] = useState(() => ({ type: "agent", access: "write", ...(cur ? parse(cur.ConfigJson) : draft || {}) }));
  const [sched, setSched] = useState(() => scheduleOf(cur ? parse(cur.ConfigJson) : draft || {}));
  // a draft the composer fills in while this page is open replaces the form - it is what the owner just asked for
  useEffect(() => { if (!cur && draft) { setCfg({ type: "agent", access: "write", ...draft }); setSched(scheduleOf(draft)); } }, [draft, cur]);
  const [busy, setBusy] = useState("");
  const [msg, setMsg] = useState(null);
  // his skills, for "Uses skill" - the one library (GET /api/skills); none read yet is no list, and the box still takes a name
  const [skillList, setSkillList] = useState([]);
  const [openSkill, setOpenSkill] = useState("");
  useEffect(() => { let on = true; api.get("/api/skills").then(({ data }) => { if (on) setSkillList(data?.data || []); }).catch(() => {}); return () => { on = false; }; }, []);
  // REMOVE IS AT ONCE (the owner, 2026-10-21): the Workflows list says "Removed <it> - Undo", and Recently deleted keeps it 30 days
  const remove = async () => {
    try { await removeNow(() => api.delete(`/api/sources/${cur.SourceId}`), "workflow", cfg.title || cur.Address); await reload(); onBack(); }
    catch (e) { setMsg({ ok: false, text: e?.response?.data?.detail || "It could not be removed." }); }
  };
  const live = useMemo(() => (connectors || []).filter((c) => c.Active), [connectors]);
  const uses = (cfg.uses || []).map(Number);
  const set = (k, v) => setCfg((c) => ({ ...c, [k]: v }));
  // which model it runs on: the general agents' brain unless this job asks for more (workflows.brain_options)
  const [brain, setBrain] = useState(null);
  useEffect(() => { api.get("/api/workflows/brain").then(({ data }) => setBrain(data?.models ? data : null)).catch(() => setBrain(null)); }, []);
  const models = modelChoices(brain);
  if (cfg.model && models.length && !models.some((m) => m.value === cfg.model)) models.push({ value: cfg.model, label: cfg.model });
  const efforts = effortChoices(brain, cfg.model);
  // STEPS (flow.py): what each step last came back with - the last run's, then every test - and a repair not yet kept
  const steps = asSteps(cfg);
  const [outputs, setOutputs] = useState(() => outputsOf(lastRunRec?.steps));
  const [repair, setRepair] = useState(null);       // {was, explain} while the AI's repair waits on Keep or Discard
  const setFlow = (f) => setCfg((c) => ({ ...c, flow: typeof f === "function" ? f(c.flow || []) : f }));
  const [writes, reloadWrites] = useWrites(cur?.SourceId, cur?.ConfigJson);     // its write steps as saved, each with "Approve this write"
  const names = Object.fromEntries((connectors || []).map((c) => [c.ConnectorId, c.Name || c.Type]));
  const turnIntoSteps = async () => {
    setBusy("steps"); setMsg(null);
    try {
      const { data } = await api.post("/api/workflows/compose", { ask: askFor(cfg, names) });
      if (data.config?.flow?.length) {
        setCfg((c) => ({ ...c, flow: data.config.flow, ...(data.config.repair ? { repair: data.config.repair } : {}),
          ...(c.show_result === undefined && typeof data.config.show_result === "boolean" ? { show_result: data.config.show_result } : {}) }));
        setMsg({ ok: true, text: `${data.explain || "Drafted as steps."} Test each step, then Save - nothing is saved yet.` });
      } else if (data.questions?.length) setMsg({ ok: false, text: `It needs to know: ${data.questions.join(" ")}` });
      else if (data.config) setMsg({ ok: true, text: "It reads as work for an agent's hands throughout, so it stays one prompt." });
      else setMsg({ ok: false, text: data.error || "It could not be turned into steps." });
    } catch (e) { setMsg({ ok: false, text: e?.response?.data?.detail || "It could not be turned into steps." }); }
    finally { setBusy(""); }
  };
  // Fix with AI: a failed run's failed step, repaired by the model and shown as an unsaved change - Keep, then Save, or Discard
  const fix = async (runId) => {
    if (!cur || !runId) return;
    setBusy("fix"); setMsg(null);
    try {
      const { data } = await api.post(`/api/workflows/${cur.SourceId}/repair`, { run_id: runId, ...(cfg.flow?.length ? { flow: toSaved(cfg.flow) } : {}) });
      if (data.flow) { setRepair({ was: cfg.flow || [], explain: data.explain || "" }); setCfg((c) => ({ ...c, flow: data.flow })); }
      else setMsg({ ok: false, text: data.questions?.length ? `It needs to know: ${data.questions.join(" ")}` : data.error || "No fix was found.",
        fix: data.fix?.href ? data.fix : null });      // no AI, or the app broke and not the steps: where that is fixed
    } catch (e) { setMsg({ ok: false, text: e?.response?.data?.detail || "No fix was found." }); }
    finally { setBusy(""); }
  };
  // ...and once the workflow has loaded: a fix asked for from the run task arrives before it has
  useEffect(() => { if (fixRun && cur) { fix(fixRun); onFixTaken?.(); } }, [fixRun, cur?.SourceId]);   // eslint-disable-line react-hooks/exhaustive-deps
  const changed = repair ? diffKeys(repair.was, cfg.flow) : null;
  const canFix = !!(cur && steps && lastRunRec?.failed && lastRunRec?.run_id && (lastRunRec.steps || []).some((r) => r.status === "failed"));

  const body = () => {
    const c = withSchedule({ ...cfg, type: "agent", access: "write" }, sched);
    if (Array.isArray(c.flow)) c.flow = toSaved(c.flow);
    for (const k of Object.keys(c)) if (c[k] === "" || c[k] == null || (Array.isArray(c[k]) && !c[k].length)) delete c[k];
    if (!c.browser) delete c.browser;
    if (replacesRuns(c)) delete c.replace_runs;           // ...on is its default: only off is kept
    if (c.repair === "auto") delete c.repair;
    return c;
  };
  const missing = !String(cfg.title || "").trim() ? "a name"
    : steps ? (!(cfg.flow || []).length ? "a first step" : "") : !String(cfg.prompt || cfg.skill || "").trim() ? "what it does" : "";
  const stepMissing = steps ? firstMissing(cfg.flow) : "";
  // ...and WHEN IT RUNS, as it is held now, in the server's one phrase (reports.schedule_words) - what the list and its task say once saved
  const runs = useScheduleWords(withSchedule({ on_mail: cfg.on_mail }, sched));
  const save = async () => {
    if (missing) { setMsg({ ok: false, text: `Give it ${missing} first.` }); return null; }
    if (stepMissing) { setMsg({ ok: false, text: `Not yet: ${stepMissing}.` }); return null; }
    setBusy("save"); setMsg(null);
    try {
      const c = body();
      const { data } = await api.post("/api/sources", { ...(cur ? { SourceId: cur.SourceId } : {}), Channel: "report",
        Address: c.title, ConfigJson: JSON.stringify(c), Active: cur ? !!cur.Active : true });
      await reload();
      setMsg({ ok: true, text: `Saved — runs ${runs}.` }); setRepair(null);
      if (!cur) onSaved?.(data.sourceId);
      return data.sourceId || cur?.SourceId;
    } catch (e) { setMsg({ ok: false, text: e?.response?.data?.detail || "It could not be saved." }); return null; }
    finally { setBusy(""); }
  };
  // Run now: saved first (the run reads the stored definition), then started - and the run is a task, so it opens there
  const runNow = async () => {
    const sid = await save();
    if (!sid) return;
    setBusy("run");
    try {
      const { data } = await api.post(`/api/reports/${sid}/rerun`);
      if (openRun(data, onOpenTask, openAppLink)) return;
      setMsg({ ok: true, text: `${data.title || "It"} is running.` });
    } catch (e) { setMsg({ ok: false, text: e?.response?.data?.detail || "It could not be started." }); }
    finally { setBusy(""); }
  };
  // ...its switch stands where he put it at his press (the owner, 2026-12-14: "all buttons instant") until the re-read says what is stored
  const [onNow, setOnNow] = useState(null), active = onNow ?? !!cur?.Active;
  const toggle = async () => {
    setOnNow(!active);
    try { await api.post("/api/sources", { SourceId: cur.SourceId, Active: !active }); await reload(); }
    catch (e) { setMsg({ ok: false, text: e?.response?.data?.detail || "It could not be switched." }); }
    setOnNow(null);
  };

  return (
    <Box sx={{ maxWidth: 820, mx: "auto" }}>
      {/* the title alone: the back button above already says Workflows */}
      <Typography sx={{ color: INK, fontWeight: 600, fontSize: 20, lineHeight: 1.2, mb: 1.5 }}>{cur ? (cfg.title || "Routine") : "New routine"}</Typography>
      {/* the actions, together: what it is doing now, and the three things you can do about it */}
      <Box sx={{ display: "flex", alignItems: "center", gap: 1, flexWrap: "wrap", mb: 2, mt: -1 }}>
        <Typography variant="body2" sx={{ color: DIM, flex: { xs: "1 0 100%", sm: 1 }, minWidth: 200 }}>
          {cur ? `${active ? "On" : "Off"} · runs ${runs}` : ["Not saved yet", runs && `will run ${runs}`].filter(Boolean).join(" · ")}
        </Typography>
        {cur && <Box sx={{ display: "flex", alignItems: "center" }}>
          {/* named, so the Assistant can find it (the everyday-asks audit, 2026-11-02): a switch with no label never reached its view */}
          <Switch size="small" checked={active} onChange={toggle} inputProps={{ "aria-label": `${cfg.title || "Routine"} on its clock` }} />
          <Typography variant="caption" sx={{ color: DIM }}>{active ? "on" : "off"}</Typography>
        </Box>}
        <Button variant="outlined" size="small" disabled={!!busy} onClick={runNow}
          startIcon={busy === "run" ? <CircularProgress size={12} /> : <PlayArrowIcon sx={{ fontSize: 16 }} />}>
          {cur ? "Run now" : "Save & run now"}</Button>
        <Button variant="contained" size="small" disableElevation disabled={!!busy} onClick={save}>
          {busy === "save" ? "Saving…" : "Save"}</Button>
      </Box>
      {msg && <Alert severity={msg.ok ? "success" : "warning"} sx={{ mb: 1.5, fontSize: 12.5 }} onClose={() => setMsg(null)}
        action={msg.fix ? <Button size="small" component="a" href={msg.fix.href} sx={{ fontSize: 12 }}>{msg.fix.label || btnLabel("fix")}</Button> : null}>{msg.text}</Alert>}
      {lastRun && lastRun({ onFix: canFix ? () => fix(lastRunRec.run_id) : null, fixing: busy === "fix",
        // a repair taken back puts the old steps on the saved workflow: the page shows them too
        onChanged: async () => { await reload(); const { data } = await api.get("/api/sources"); const row = (data.data || []).find((x) => x.SourceId === cur?.SourceId);
          if (row) setCfg((c) => ({ ...c, flow: parse(row.ConfigJson).flow })); } })}
      {repair && <Alert severity="info" sx={{ mb: 1.5, fontSize: 12.5 }} action={<Box sx={{ display: "flex", gap: 0.5 }}>
        <Button size="small" color="inherit" onClick={() => { setRepair(null); setMsg({ ok: true, text: "Kept - Save to make it this routine's steps." }); }}>Keep</Button>
        <Button size="small" color="inherit" onClick={() => { setCfg((c) => ({ ...c, flow: repair.was })); setRepair(null); }}>Discard</Button></Box>}>
        The AI's repair{repair.explain ? `: ${repair.explain}` : "."} The changed steps are marked below - nothing is saved yet.</Alert>}
      {/* describing it is how a new one starts; a draft that arrived built (New, or this box) is already past that */}
      {!cur && !draft && (typeof composer === "function" ? composer(cfg) : composer)}
      {note && <Alert severity={note.severity} sx={{ mb: 1.5, fontSize: 12.5 }}>{note.text}</Alert>}

      <Box sx={{ ...card, p: 2.5 }}>
        <Field label="Name" hint="the headline each run's task carries">
          <TextField size="small" fullWidth value={cfg.title || ""} placeholder="Weekly duplicate employee check"
            onChange={(e) => set("title", e.target.value)} sx={{ bgcolor: "var(--tq-panel, #fff)" }} />
        </Field>
        {/* A WORKFLOW IS A GOAL (flow.repair): a broken step is fixed by itself only while this still holds */}
        {steps && <Field label="Goal" hint="what it is for, in plain words - a step that breaks is repaired toward this, and anything that would change it asks you first">
          <TextField size="small" fullWidth multiline minRows={1} value={cfg.goal || ""} placeholder="Every Monday, catch AP bills posted twice and get finance to void them."
            onChange={(e) => set("goal", e.target.value)} sx={{ bgcolor: "var(--tq-panel, #fff)" }} />
        </Field>}
        {steps ? <Field label="Steps" hint="top to bottom, each the same every run - test one before you save, and only the AI steps use a model">
          {/* READS ONLY IS A REPORT (the owner, 2026-10-18): every workflow run is a task, so steps that only read and judge are
              offered as the report they are - the same reads and prompt, one press away. Saving as a workflow still works. */}
          {onlyReads(cfg.flow, types) && <Alert severity="info" data-tq-report-suggestion="" sx={{ mb: 1.25, fontSize: 12.5 }}
            action={onReport ? <Button size="small" color="inherit" sx={{ whiteSpace: "nowrap" }} onClick={() => onReport(asReport(cfg))}>{btnLabel("make_report")}</Button> : null}>
            {REPORT_WORDS} Add a step that acts - open a task, draft a message, write to a system - or make it a report.</Alert>}
          <WorkflowSteps flow={cfg.flow || []} setFlow={setFlow} outputs={outputs} setOutputs={setOutputs} connectors={connectors} types={types}
            title={cfg.title} sourceId={cur?.SourceId} inputs={cfg.inputs} changed={changed}
            writes={writes} savedFlow={cur ? parse(cur.ConfigJson).flow || [] : []} onWrites={reloadWrites} />
          {!(cfg.flow || []).length && <Typography component="button" type="button" onClick={() => setCfg((c) => { const n = { ...c }; delete n.flow; return n; })}
            sx={{ border: 0, bgcolor: "transparent", p: 0, mt: 0.5, cursor: "pointer", color: "var(--tq-link, #55697a)", fontSize: 12, fontWeight: 600 }}>
            Use one agent prompt instead</Typography>}
        </Field>
        : null}
        {/* the site buttons its runs press for him (flow.allowed_clicks) - each with Take back */}
        {Object.values(writes).some((w) => w.type === "press") && <Field label="Clicks without asking" hint="its runs press these for you, each with its card in the chat">
          <Box sx={{ display: "grid", gap: 0.75 }}>{Object.values(writes).filter((w) => w.type === "press").map((w) => <ApproveWrite key={w.key} sid={cur?.SourceId} w={w} onChanged={reloadWrites} />)}</Box>
        </Field>}
        {!steps && <Field label="What it does" hint="the job, in plain words - the agent reads exactly this on every run">
          <TextField size="small" fullWidth multiline minRows={3} value={cfg.prompt || ""}
            placeholder="Check Intacct for active employees that share a name or SSN last four, and open a task for finance per pair."
            onChange={(e) => set("prompt", e.target.value)} sx={{ bgcolor: "var(--tq-panel, #fff)" }} />
          {/* the same job as steps: code for the reads and writes, a model only where it judges (flow.py) */}
          <Box sx={{ display: "flex", alignItems: "center", gap: 1.5, mt: 0.75, flexWrap: "wrap" }}>
            <Button size="small" variant="outlined" disabled={!!busy || !String(cfg.prompt || "").trim()} onClick={turnIntoSteps}
              startIcon={busy === "steps" ? <CircularProgress size={12} /> : null}>{busy === "steps" ? "Drafting steps…" : "Turn into steps"}</Button>
            <Typography component="button" type="button" onClick={() => set("flow", [])}
              sx={{ border: 0, bgcolor: "transparent", p: 0, cursor: "pointer", color: "var(--tq-link, #55697a)", fontSize: 12, fontWeight: 600 }}>or build the steps yourself</Typography>
            <Typography variant="caption" sx={{ color: FAINT }}>so the same reads and writes run as code, and the AI only judges</Typography>
          </Box>
        </Field>}
        {/* A ROUTINE'S TWO PARTS (the owner, 2026-11-26): its own instructions above, and - optionally - one of his skills it uses to do
            the job. A link to Reports -> Skills, never a copy: the skill is edited there. A coding routine names its CLI's own slash command */}
        <Field label="Uses skill" hint="optional - one of your skills, read by the agent on every run. What it does, above, stays this routine's own.">
          <Autocomplete size="small" freeSolo autoHighlight options={skillList.map((b) => b.slug)} value={cfg.skill || ""} data-tq-routine-skill=""
            onChange={(e, v) => set("skill", String(v || "").replace(/^\//, ""))}
            onInputChange={(e, v, why) => { if (why === "input") set("skill", v.replace(/^\//, "")); }}
            renderOption={(props, o) => { const b = skillList.find((x) => x.slug === o); return (
              <Box component="li" {...props} key={o} sx={{ display: "block !important" }}>
                <Typography sx={{ fontSize: 13, fontWeight: 600, color: INK }}>{b?.title || o}</Typography>
                <Typography variant="caption" sx={{ color: FAINT, display: "block" }} noWrap>{b?.description}</Typography>
              </Box>); }}
            renderInput={(p) => <TextField {...p} placeholder="none" />} sx={{ width: 380, maxWidth: "100%", bgcolor: "var(--tq-panel, #fff)" }} />
          {skillList.some((s) => s.slug === cfg.skill) && <>
            <Button size="small" aria-expanded={openSkill === cfg.skill}
              onClick={() => setOpenSkill(openSkill === cfg.skill ? "" : cfg.skill)}>
              {openSkill === cfg.skill ? "Hide skill" : `View and edit ${cfg.skill}`}
            </Button>
            {openSkill === cfg.skill && <SkillDetail key={cfg.skill} slug={cfg.skill}
              onGone={() => { setOpenSkill(""); setSkillList((list) => list.filter((s) => s.slug !== cfg.skill)); }} />}
          </>}
        </Field>
        {brain && <Field label="Model" hint="the general agents' own unless this job is hard enough to need a stronger model or more thought">
          <Box sx={{ display: "flex", gap: 1, flexWrap: "wrap" }}>
            <Select size="small" displayEmpty value={cfg.model || ""} sx={{ minWidth: 280, bgcolor: "var(--tq-panel, #fff)", fontSize: 13 }}
              onChange={(e) => setCfg((c) => ({ ...c, model: e.target.value, effort: keepEffort(brain, e.target.value, c.effort) }))}>
              {models.map((m) => <MenuItem key={m.value || "same"} value={m.value} sx={{ fontSize: 13 }}>{m.label}</MenuItem>)}
            </Select>
            {!!efforts.length && <Select size="small" displayEmpty value={efforts.some((x) => x.value === cfg.effort) ? cfg.effort : ""}
              onChange={(e) => set("effort", e.target.value)} sx={{ minWidth: 150, bgcolor: "var(--tq-panel, #fff)", fontSize: 13 }}>
              {efforts.map((x) => <MenuItem key={x.value || "default"} value={x.value} sx={{ fontSize: 13 }}>{x.label}</MenuItem>)}
            </Select>}
          </Box>
        </Field>}
        <Field label="Works in" hint="the connections it may read and change - nothing outside them without asking">
          <Box sx={{ display: "flex", flexWrap: "wrap", gap: 0.75 }}>
            {live.map((c) => {
              const on = uses.includes(c.ConnectorId);
              return <Chip key={c.ConnectorId} size="small" label={c.Name || c.Type} variant={on ? "filled" : "outlined"}
                color={on ? "primary" : "default"}
                onClick={() => set("uses", on ? uses.filter((x) => x !== c.ConnectorId) : [...uses, c.ConnectorId])} />;
            })}
            {!live.length && <Typography variant="caption" sx={{ color: FAINT }}>No connections are switched on - Connections tab.</Typography>}
          </Box>
          <Box sx={{ display: "flex", alignItems: "center", mt: 1 }}>
            <Switch size="small" checked={!!cfg.browser} onChange={(e) => set("browser", e.target.checked)} />
            <Typography variant="caption" sx={{ color: DIM }}>works on web pages, in a browser you can watch</Typography>
          </Box>
        </Field>
        <Field label="Ask me before" hint="Saved steps run automatically within their approved scope. Payments always need approval.">
          <TextField size="small" fullWidth value={cfg.ask_first || ""} placeholder="changing or deleting any Intacct record"
            onChange={(e) => set("ask_first", e.target.value)} sx={{ bgcolor: "var(--tq-panel, #fff)" }} />
        </Field>
        <Field label="Automatic email recipients" hint="Optional. Allow this routine to send emails, including bulk sends, only to these addresses. Separate addresses with commas. Leave blank to review every email.">
          <TextField size="small" fullWidth multiline value={cfg.auto_email_to || ""} placeholder="team@example.com, reports@example.com"
            onChange={(e) => set("auto_email_to", e.target.value)} sx={{ bgcolor: "var(--tq-panel, #fff)" }} />
        </Field>
        <Field label="Done when" hint="what a finished run looks like - and what it says when there was nothing to do">
          <TextField size="small" fullWidth value={cfg.done_when || ""} placeholder='one finance task per duplicate pair; "all clear" when there are none'
            onChange={(e) => set("done_when", e.target.value)} sx={{ bgcolor: "var(--tq-panel, #fff)" }} />
        </Field>
        {/* A MAIL STARTS IT (the owner, 2026-10-21): said in words, like a skill's "when" - triage is shown it beside the skills
            and starts this workflow on a mail that is one; the run is that mail's task, and its steps read it as {{mail.subject}} */}
        <Field label="Start when a mail like this arrives" hint="optional - describe the mail in words; triage starts this routine when one like it comes in, and the steps read it as {{mail.from}}, {{mail.subject}}, {{mail.body}}">
          <TextField size="small" fullWidth value={cfg.on_mail || ""} placeholder="a vendor sends an invoice for something we ordered"
            onChange={(e) => set("on_mail", e.target.value)} sx={{ bgcolor: "var(--tq-panel, #fff)" }} />
        </Field>
        <Field label="When it runs">
          <SchedulePicker sched={sched} setSched={setSched} cron={cfg.cron} />
          {/* ...AND WHETHER A RUN REPLACES THE LAST ONE (the owner, 2026-11-29: "by default routines should overwrite each other ... it should be
              a setting"): on, the routine keeps one task and each run is its next turn (workflows.replaces); off, a task per run */}
          <Box sx={{ display: "flex", alignItems: "center", mt: 1 }}>
            <Switch size="small" checked={replacesRuns(cfg)} onChange={(e) => set("replace_runs", e.target.checked)}
              inputProps={{ "aria-label": "Each run replaces the last one", "data-tq-replace-runs": "" }} />
            <Typography variant="caption" sx={{ color: DIM }}>{replacesRuns(cfg) ? "each run replaces the last one, in one task" : "each run is a task of its own"}</Typography>
          </Box>
        </Field>
        <Field label="After a successful run" hint="Failures and requests for approval still appear.">
          <Select size="small" value={cfg.keep_open ? "open" : typeof cfg.show_result === "boolean" ? String(cfg.show_result) : "auto"}
            onChange={(e) => {
              const value = e.target.value;
              setCfg((c) => ({ ...c, keep_open: value === "open", show_result: ["true", "false"].includes(value) ? value === "true" : null }));
            }}
            inputProps={{ "aria-label": "After a successful run" }} fullWidth>
            <MenuItem value="open">Keep the task open for my decision</MenuItem>
            <MenuItem value="true">Keep the result until I read it</MenuItem>
            <MenuItem value="false">Clear the task when the work is done</MenuItem>
            <MenuItem value="auto">Automatic (let the agent decide, clear step-only runs)</MenuItem>
          </Select>
        </Field>
        <Box component="details" sx={{ mt: 1, borderTop: `1px solid ${BORDER}`, pt: 1.5 }}>
          <Box component="summary" sx={{ cursor: "pointer", color: DIM, fontSize: 12.5, fontWeight: 600 }}>More</Box>
          <Box sx={{ mt: 1.5 }}>
            {steps && <Field label="When a step fails" hint="the AI repairs the step toward the goal; a fix that would change the goal, or send or write somewhere new, always waits for you">
              <Select size="small" value={cfg.repair || "auto"} onChange={(e) => set("repair", e.target.value)} sx={{ minWidth: 300, bgcolor: "var(--tq-panel, #fff)", fontSize: 13 }}>
                {REPAIR.map(([v, w]) => <MenuItem key={v} value={v} sx={{ fontSize: 13 }}>{w}</MenuItem>)}
              </Select>
            </Field>}
            <Field label="Repository folder" hint="only for work on code: the run is a coding session in this checkout">
              <TextField size="small" fullWidth value={cfg.cwd || ""} placeholder="C:/work/census"
                onChange={(e) => set("cwd", e.target.value)} sx={{ bgcolor: "var(--tq-panel, #fff)" }} />
            </Field>
            {cur && <Button size="small" color="error" startIcon={<DeleteOutlineIcon sx={{ fontSize: 15 }} />}
              onClick={remove}>Remove routine</Button>}
          </Box>
        </Box>
      </Box>
    </Box>
  );
}
