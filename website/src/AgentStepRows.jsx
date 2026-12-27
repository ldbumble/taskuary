// WHAT IT DID, ONE LINE A STEP - the general agent's trail (agentSteps.js), drawn here so the Assistant's chat draws its own steps the
// same way: looking into the app's own trouble (troubleshoot.py) shows what it read and pressed, as an agent's work does (the owner,
// 2026-10-23: "if we do that we need to see what it's thinking like general agent").
import React from "react";
import { CircularProgress } from "@mui/material";
import SearchIcon from "@mui/icons-material/SearchRounded";
import WebIcon from "@mui/icons-material/LanguageRounded";
import BrowserIcon from "@mui/icons-material/WebRounded";
import FileIcon from "@mui/icons-material/DescriptionOutlined";
import WriteIcon from "@mui/icons-material/EditNoteRounded";
import FolderIcon from "@mui/icons-material/FolderOpenOutlined";
import FindIcon from "@mui/icons-material/ManageSearchRounded";
import CommandIcon from "@mui/icons-material/TerminalRounded";
import MailIcon from "@mui/icons-material/MailOutline";
import TaskIcon from "@mui/icons-material/TaskAltRounded";
import DataIcon from "@mui/icons-material/StorageRounded";
import PlanIcon from "@mui/icons-material/ChecklistRounded";
import HelperIcon from "@mui/icons-material/GroupsOutlined";
import SyncIcon from "@mui/icons-material/SyncRounded";
import ToolIcon from "@mui/icons-material/BuildOutlined";
import ThoughtIcon from "@mui/icons-material/LightbulbOutlined";
import { Md } from "./md.jsx";
import { activityLabel, lineOf, stepLabel, withOutputs } from "./agentSteps.js";
import api from "./api.js";
import { skillHref } from "./skillLinks.js";
import { openAppLink } from "./appLinks.js";
import "./agentStepRows.css";

// A SMALL MARK BY KIND (the owner, 2026-11-05: "look how other chat libraries show intermediately the tool calls"): a search, a web page, a
// file, a command, the browser - read at a glance down the column, the words beside it say which
const ICON = { web: SearchIcon, page: WebIcon, read: FileIcon, skill: FileIcon, edit: WriteIcon, list: FolderIcon, search: FindIcon, run: CommandIcon, mail: MailIcon,
  task: TaskIcon, data: DataIcon, plan: PlanIcon, helper: HelperIcon, sync: SyncIcon, tool: ToolIcon, thought: ThoughtIcon };
export const iconOf = (step) => (step.kind === "page" && step.browser ? BrowserIcon : ICON[step.kind] || null);
const Mark = ({ step }) => { const I = iconOf(step); return I ? <I aria-hidden className="tq-aui-step-icon" /> : <span className="tq-aui-tool-dot" />; };

// A step is one line. What it did is a row whose raw call - the command, its output - waits behind the row's own disclosure, for
// debugging; what it SAID is its own words, in the type the answer is in.
// ...a failure the agent made good by trying again (`recovered`, agentSteps.stepsOf) says so quietly; red is for one it did not
// ...and one Taskuary held for the owner's yes (`held`) waits, quietly - its card below says what Approve runs
// ...and a look whose non-zero exit was its answer (`none`: `ls notes*`, nothing there) found none - plainly, no red
const STATUS_WORD = { running: "working", recovered: "retried - worked", held: "waits for your yes", refused: "not run", none: "found none", notdone: "not done", error: "failed" };
import { whyFailed } from "./stepWhy.js";
// ...and HIS SKILL'S NAME on its row opens it (skillLinks.skillTurn `slug`): Reports -> Skills, that one - never a toggle of the row it sits in
const Label = ({ step }) => {
  const t = activityLabel(step), a = step.slug ? t.indexOf("'") : -1, b = t.lastIndexOf("'");
  if (a >= 0 && b > a) return <span>{t.slice(0, a + 1)}<a href={skillHref(step.slug)} data-tq-skill-link={step.slug} className="tq-aui-step-link"
    onClick={(e) => { e.preventDefault(); e.stopPropagation(); openAppLink(skillHref(step.slug)); }}>{t.slice(a + 1, b)}</a>{t.slice(b)}</span>;
  const l = step.link, c = l ? t.lastIndexOf(l.words) : -1;
  if (c >= 0) return <span>{t.slice(0, c)}<a href={l.href} data-tq-conn-link={l.href} className="tq-aui-step-link"
    onClick={(e) => { e.preventDefault(); e.stopPropagation(); openAppLink(l.href); }}>{l.words}</a>{t.slice(c + l.words.length)}</span>;
  return <span title={t}>{t}</span>;
};
// ...AND THE COMMAND ITSELF BESIDE ITS WORDS, quiet, as much of it as the row has room for (the owner, 2026-12-26, at full detail: "It just says ran
// command, ran git. It's not useful") - all of it, and what it answered, behind the row. Its keys and passwords never leave the server (redact.command)
const Ran = ({ step }) => { const l = lineOf(step); return l ? <code className="tq-aui-step-cmd" data-tq-step-cmd="">{l}</code> : null; };
// A FINISHED TURN'S LONG OUTPUTS COME WHEN HE OPENS A ROW (chatlog._cut - the owner, 2026-12-04: "loading of tasks still is not instant"):
// asked once per turn (`more`), kept for every row of it. Until they come the row shows what it showed - its command, or the output it showed
// while the turn was at work - and nothing drawn moves: the row, its words and its mark are the same either way
// ...and its edits' diffs ({steps, edits}: server.turn_outputs) - one ask per turn for both
const OUTS = new Map();
export const turnMore = (more) => {
  if (!OUTS.has(more)) OUTS.set(more, api.get(more).then((r) => ({ steps: r.data?.steps || {}, edits: r.data?.edits || {} })).catch((e) => { OUTS.delete(more); throw e; }));
  return OUTS.get(more);
};
const outputsOf = (more) => turnMore(more).then((o) => o.steps);
// ...AND ONLY ONCE IT IS ON SCREEN (the owner, 2026-12-14: "Takes 10 seconds after clicking next"): a chat of fifteen turns asked every open row's
// outputs as it drew, and the task's own read queued in the browser behind them - its toggle too: a <details> drawn open fires one as it mounts
export const whenSeen = (el, f) => {
  if (!el || typeof IntersectionObserver === "undefined") { f(); return () => {}; }
  const io = new IntersectionObserver((es) => { if (es.some((e) => e.isIntersecting)) { io.disconnect(); f(); } }, { rootMargin: "200px" });
  io.observe(el); return () => io.disconnect();
};
const useFilled = (step, box) => {
  const [got, setGot] = React.useState(null), seen = React.useRef("");
  if (!step.more && step.detail) seen.current = step.detail;
  const fetch = React.useCallback(() => {
    if (step.more && step.outs) outputsOf(step.more).then((o) => setGot(withOutputs(step.outs, o))).catch(() => {});
  }, [step.more, step.outs]);
  React.useEffect(() => (box.current?.open ? whenSeen(box.current, fetch) : undefined), [fetch, box]);
  return [step.more ? got || seen.current || step.detail : step.detail, fetch];
};
export const StepRow = ({ step }) => {
  const box = React.useRef(null), [detail, fetch] = useFilled(step, box);
  if (step.kind === "said") return <div className="tq-aui-said"><Md text={step.summary} /></div>;
  if (step.kind === "note" || step.kind === "error") return <div className={`tq-aui-note tq-aui-note-${step.kind}`}>{step.summary}</div>;
  // ...and the one at work now says what it is doing, with a quiet spinner where its word was
  // ...one still at work while later ones finished runs alongside them, and says so (agentSteps `alongside`)
  // ...and the files the agent named for it that its title does not (agentSteps.agentWords), as quiet chips beside its words
  const head = <><Mark step={step} /><span className="tq-aui-step-what"><span className="tq-aui-step-words"><Label step={step} />
    {(step.chips || []).map((c) => <span key={c} className="tq-aui-step-chip" data-tq-step-chip="">{c}</span>)}
    {!!step.outcome && <span className="tq-aui-step-outcome" data-tq-step-outcome=""> - {step.outcome}</span>}
    {step.times > 1 && <span className="tq-aui-step-outcome" data-tq-step-times=""> ({step.times} times)</span>}
    {step.status === "running" ? <>{step.alongside && <em data-tq-step-alongside="">still working in parallel</em>}
      <CircularProgress size={10} thickness={5} className="tq-aui-step-spin" aria-label="working" /></>
      : step.status !== "done" && <em>{STATUS_WORD[step.status] || "failed"}</em>}</span><Ran step={step} /></span></>;
  const cls = `tq-aui-step tq-aui-step-${step.kind} tq-aui-tool-${step.status === "done" ? "complete" : step.status}`;
  // ...a step that FAILED opens on why, in one plain line, and only then the tool's raw output, folded (the owner, 2026-11-05: "i clicked on it it
  // made no sense" - a stack of tool text with no reason in front of it)
  const failed = ["error", "recovered"].includes(step.status);
  // ...a helper's own steps open under its row (agentSteps `kids`), never interleaved with the main agent's
  if (step.kids?.length) return <details className={`${cls} tq-aui-step-helper`} data-tq-helper=""><summary>{head}</summary>
    <div className="tq-aui-helper-steps"><AgentSteps data={{ steps: step.kids }} /></div></details>;
  // ...A COMMAND AT WORK IS THE ROW IT WILL BE WHEN DONE (the owner, 2026-11-23: "on everything mode it flashes black for the commands then closes
  // quickly"): its newest output (agentSteps.tailOf) waits behind the row's own disclosure, as the whole of it does once it ends - one <details>
  // all its life, so nothing opens or shuts by itself and a row he opened stays open as it finishes
  const output = step.tail ? [step.raw, `→ ${step.tail}`].filter(Boolean).join("\n") : detail;
  const title = stepLabel(step);
  const body = title !== activityLabel(step) && !step.sh && !output?.includes(title) ? [title, output].filter(Boolean).join("\n") : output;
  return body
    ? <details className={cls} ref={box} onToggle={(e) => e.currentTarget.open && whenSeen(e.currentTarget, fetch)} {...(step.more ? { "data-tq-step-more": "" } : {})}><summary>{head}</summary>
      {failed && <div className="tq-aui-step-why" data-tq-step-why="">{step.why || whyFailed(detail, step.own)}{step.status === "recovered" ? " It tried again another way, and that worked." : ""}</div>}
      {failed ? <details className="tq-aui-step-raw"><summary>Raw output</summary><pre>{body}</pre></details>
        : <pre {...(step.tail ? { "data-tq-step-tail": "" } : {})}>{body}</pre>}</details>
    : <div className={cls}><div className="tq-aui-step-line">{head}</div></div>;
};
export const AgentSteps = ({ data }) => (
  <div className="tq-aui-steps">{(data?.steps || []).map((st) => <StepRow key={st.id} step={st} />)}</div>
);
