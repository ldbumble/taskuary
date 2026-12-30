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
import TestIcon from "@mui/icons-material/ScienceOutlined";
import ThoughtIcon from "@mui/icons-material/LightbulbOutlined";
import { Md } from "./md.jsx";
import { activityLabel, beside, helperLine, lineOf, stepLabel, stumbled, withOutputs } from "./agentSteps.js";
import { elapsedText } from "./agentWork.js";
import { WAIT_SAID } from "./chatStream.js";
import api from "./api.js";
import { skillHref } from "./skillLinks.js";
import { openAppLink } from "./appLinks.js";
import "./agentStepRows.css";

// A SMALL MARK BY KIND (the owner, 2026-11-05: "look how other chat libraries show intermediately the tool calls"): a search, a web page, a
// file, a command, the browser - read at a glance down the column, the words beside it say which
const ICON = { web: SearchIcon, page: WebIcon, read: FileIcon, skill: FileIcon, edit: WriteIcon, list: FolderIcon, search: FindIcon, run: CommandIcon, mail: MailIcon,
  task: TaskIcon, data: DataIcon, plan: PlanIcon, helper: HelperIcon, sync: SyncIcon, tool: ToolIcon, thought: ThoughtIcon };
// ...and a test run by its own mark: our words for one start alike, whichever tool ran it (commandWords pytest, SCRIPTS)
const TESTS = /^(?:Ran|Running|Tried to run) (?:the )?(?:[\w' -]+ )?tests\b/;
export const iconOf = (step) => (step.kind === "page" && step.browser ? BrowserIcon : step.kind === "run" && TESTS.test(step.words_ || activityLabel(step)) ? TestIcon : ICON[step.kind] || null);
// ...and at work its mark is the ring that turns, in the mark's own room: the row is the row it will be when done
const Mark = ({ step }) => { const I = iconOf(step);
  return step.status === "running" ? <span className="tq-aui-step-ring"><CircularProgress size={12} thickness={5} aria-label="working" /></span>
    : I ? <I aria-hidden className="tq-aui-step-icon" /> : <span className="tq-aui-tool-dot" />; };
// ...the time by a clock that ticks only while something of it is at work
export const useWaitClock = (on) => {
  const [now, setNow] = React.useState(() => Date.now());
  React.useEffect(() => { if (!on) return undefined; setNow(Date.now()); const t = setInterval(() => setNow(Date.now()), 1000); return () => clearInterval(t); }, [on]);
  return on ? now : 0;
};
// WHAT IS AT WORK NOW, on the one line under a folded turn (chatStream.nowDoing): each by its mark and its words, two and how many more - one on a phone -
// and how long the longest has been at it
export const NowLine = ({ items, slow = "" }) => {
  const from = Math.min(...items.map((x) => x.at || Infinity)), now = useWaitClock(Number.isFinite(from)), s = now && Number.isFinite(from) ? Math.floor(now / 1000 - from) : 0, more = items.length - 2;
  return <span className="tq-now" data-tq-now={items.length} title={items.map((x) => x.words).join(" · ")}>
    {items.slice(0, 2).map((x, i) => { const I = iconOf({ ...x, words_: x.words }) || ToolIcon; return <span key={x.id || i} className="tq-now-item"><I aria-hidden className="tq-aui-step-icon" /><span className="tq-aui-working-line tq-shimmer" data-tq-working-line="">{x.words}</span></span>; })}
    {items.length > 1 && <span className="tq-now-more" data-tq-now-more-phone="">+{items.length - 1}</span>}
    {more > 0 && <span className="tq-now-more" data-tq-now-more="">and {more} more</span>}
    {s >= WAIT_SAID && <span className="tq-aui-step-took">{elapsedText(s * 1000)}</span>}
    {slow && <span className="tq-now-more">{slow}</span>}</span>;
};
// HOW LONG IT TOOK, or has been at it (the owner, 2026-12-29: "you have to explain more"), on every step that took a while (WAIT_SAID, the working
// line's own measure) - from when it began and ended on the server, so it stands as it stood once the step is done
const secs = (at, end, now) => { const t = !at ? 0 : Number.isFinite(end) ? end - at : now ? now / 1000 - at : 0; return t > 0 ? t : 0; };
const Took = ({ step }) => { const now = useWaitClock(step.status === "running" && !!step.at), s = secs(step.at, step.end, now);
  return s >= WAIT_SAID ? <span className="tq-aui-step-took" data-tq-step-took="">{elapsedText(Math.floor(s) * 1000)}</span> : null; };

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
// ...what its words leave out, where they only name the program (agentSteps.lineOf); the command itself, whole, is behind the row
const Ran = ({ step }) => { const l = lineOf(step); return l ? <code className="tq-aui-step-cmd" data-tq-step-cmd="">{l}</code> : null; };
// ...and WHY ONE DID NOT WORK, where its tool said so in words (say.step_why): beside it, in the room the row has - all of it behind the row
const Why = ({ step }) => { const w = step.outcome === "failed" && /^Why: (?!the command ended|exit code)(.+)$/i.exec(step.why || "")?.[1]; return w ? <span className="tq-aui-step-reason">{w}</span> : null; };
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
export const StepRow = ({ step, lane = null }) => {
  const box = React.useRef(null), [detail, fetch] = useFilled(step, box);
  if (step.kind === "said") return <div className="tq-aui-said"><Md text={step.summary} /></div>;
  if (step.kind === "note" || step.kind === "error") return <div className={`tq-aui-note tq-aui-note-${step.kind}`}>{step.summary}</div>;
  // WHAT IT DID, WHAT CAME OF IT, HOW LONG IT TOOK, each beside the one before and the row no wider than they are (the owner, 2026-12-29: "very wide")
  // ...and the files the agent named for it that its title does not (agentSteps.agentWords), as quiet chips beside its words
  const helper = step.kind === "helper", what = <span className="tq-aui-step-what"><span className="tq-aui-step-words"><Label step={step} />
    {(step.chips || []).map((c) => <span key={c} className="tq-aui-step-chip" data-tq-step-chip="">{c}</span>)}</span>
    <Ran step={step} />
    {!!step.outcome && step.outcome !== "failed" && <span className="tq-aui-step-outcome" data-tq-step-outcome="">{step.outcome}</span>}
    {step.unfinished && <span className="tq-aui-step-outcome" data-tq-step-outcome="">stopped</span>}
    {!helper && stumbled(step) && <span className="tq-aui-step-outcome" data-tq-step-outcome="" data-tq-stumbled="">didn't work</span>}
    <Why step={step} />
    {step.times > 1 && <span className="tq-aui-step-outcome" data-tq-step-times="">{step.times} times</span>}
    {!["running", "done"].includes(step.status) && !(step.status === "error" && step.outcome === "failed") && <em>{STATUS_WORD[step.status] || "failed"}</em>}
    <Took step={step} /></span>;
  // ...A HELPER IS TWO LINES, from its first moment on: the work it was given, and under it what it is at now - then what it came back with
  const head = <><Mark step={step} />{helper ? <span className="tq-aui-helper">{what}<span className="tq-aui-helper-line" data-tq-helper-line="">Helper · {helperLine(step)}</span></span> : what}</>;
  const side = lane ? { "data-tq-beside": lane.first ? "first" : lane.last ? "last" : "mid" } : {};
  const cls = `tq-aui-step tq-aui-step-${step.kind} tq-aui-tool-${step.status === "done" ? "complete" : step.status}`;
  // ...a step that FAILED opens on why, in one plain line, and only then the tool's raw output, folded (the owner, 2026-11-05: "i clicked on it it
  // made no sense" - a stack of tool text with no reason in front of it)
  const failed = ["error", "recovered"].includes(step.status);
  // ...a helper's own steps open under its row (agentSteps `kids`), never interleaved with the main agent's
  // - and what it reported, whole, after them (its detail is what it was asked, then that: agentSteps.detailOf)
  const found = helper && step.status !== "running" ? String(detail || "").split("\n→ ").slice(1).join("\n→ ") || step.report : "";
  if (step.kids?.length) return <details className={cls} data-tq-helper="" ref={box} {...side} onToggle={(e) => e.currentTarget.open && whenSeen(e.currentTarget, fetch)}><summary>{head}</summary>
    <div className="tq-aui-helper-steps"><AgentSteps data={{ steps: step.kids }} />{found && <div className="tq-aui-said tq-aui-helper-found"><Md text={found} /></div>}</div></details>;
  // ...A COMMAND AT WORK IS THE ROW IT WILL BE WHEN DONE (the owner, 2026-11-23: "on everything mode it flashes black for the commands then closes
  // quickly"): its newest output (agentSteps.tailOf) waits behind the row's own disclosure, as the whole of it does once it ends - one <details>
  // all its life, so nothing opens or shuts by itself and a row he opened stays open as it finishes
  const output = step.tail ? [step.raw, `→ ${step.tail}`].filter(Boolean).join("\n") : detail;
  const title = stepLabel(step);
  const body = title !== activityLabel(step) && !step.sh && !output?.includes(title) ? [title, output].filter(Boolean).join("\n") : output;
  return body
    ? <details className={cls} ref={box} {...side} onToggle={(e) => e.currentTarget.open && whenSeen(e.currentTarget, fetch)} {...(step.more ? { "data-tq-step-more": "" } : {})}><summary>{head}</summary>
      {failed && <div className="tq-aui-step-why" data-tq-step-why="">{step.why || whyFailed(detail, step.own)}{step.status === "recovered" ? " It tried again another way, and that worked." : ""}</div>}
      {failed ? <details className="tq-aui-step-raw"><summary>Raw output</summary><pre>{body}</pre></details>
        : <pre {...(step.tail ? { "data-tq-step-tail": "" } : {})}>{body}</pre>}</details>
    : <div className={cls} {...side}><div className="tq-aui-step-line">{head}</div></div>;
};
// THE LINE THE ROWS THAT RAN SIDE BY SIDE RUN INTO (agentSteps.beside): how many, how many are done - and, once all are, how long it all took. One
// that is over in a beat has its rail and no line
const LONG = 2;
const Beside = ({ run }) => {
  const now = useWaitClock(run.live && !!run.at), s = secs(run.at, run.end, now);
  if (s < LONG) return null;
  return <div className="tq-aui-beside" data-tq-beside-line="">{run.n} {run.helpers ? "helpers " : ""}in parallel{run.live ? run.done ? ` · ${run.done} done` : "" : Number.isFinite(run.end) ? ` · done in ${elapsedText(Math.round(s) * 1000)}` : ""}</div>;
};
export const AgentSteps = ({ data }) => { const steps = data?.steps || [], lanes = beside(steps);
  return <div className="tq-aui-steps">{steps.map((st, i) => <React.Fragment key={st.id}><StepRow step={st} lane={lanes[i]} />{lanes[i]?.last && <Beside run={lanes[i]} />}</React.Fragment>)}</div>; };
