// Board: the agent kanban - every task as a card in a status column. Some cards arrive
// from triage, some you start yourself; click a card to open the task (where you can message the agent
// working it). No drag-and-drop: dragging between columns changed status behind every other rule, so a
// card "moved to Done" skipped Mark done (the owner, 2026-09-24: "remove that feature"). House design.
import { says, subState } from "./laneSays.js";
import React, { useCallback, useEffect, useState } from "react";
import {
  Alert, Box, Button, Chip, CircularProgress, Dialog, DialogContent,
  DialogTitle, MenuItem, Select, Switch, TextField, Tooltip, Typography,
} from "@mui/material";
import { ButtonBar } from "./ButtonBar.jsx";
import ViewKanbanIcon from "@mui/icons-material/ViewKanban";
import WallView from "./WallView.jsx";
import GridViewIcon from "@mui/icons-material/GridView";
import ForumIcon from "@mui/icons-material/Forum";
import AddIcon from "@mui/icons-material/Add";
import api from "./api";
import { durSince, plural } from "./timeWords.js";
import AgentWall from "./AgentWall.jsx";
import NewSheet from "./NewSheet.jsx";
import { agentName, saidOf } from "./agentWork.js";
import { isAgentKind, isGeneralKind } from "./autostart.js";
import { onLive } from "./live.js";
import { byTask, watchRuns } from "./liveRuns.js";
import { GRADIENT, PANEL, PANEL2, BORDER, CATPPUCCIN, DIM, FAINT, INK, ROLES, card, hoverable, mono } from "./theme.jsx";
import { ChannelIcon, ActionChip, useAgents, codingAgent, timeAgo, Empty, IDLE_WAITING, isWaiting, StateChip, TellAgent, WorkPane, assignedAgent } from "./ui.jsx";
import QueuedStart from "./QueuedStart.jsx";
import { label } from "./buttons.js";
import { LANE_META, KIND_META } from "./funnelPile.js";
import { remindWaiting } from "./taskFilter.js";
import { AGENT_SHOWN, shownAgent } from "./kinds.js";
import StateGlyph from "./StateGlyph.jsx";

// Not every ask is about a codebase - "what does this policy mean", "draft me a note", "prepare
// me for this meeting". The task carries `repo:none`, which is the one answer the picker could
// never give before: with the field left blank Taskuary still GUESSED a checkout, so a general
// question opened in whichever repo scored highest and the agent went looking for code to change.

// "coding · running" says nothing you can act on. How long it has been going, and what it is
// touching right now, is what tells you whether to leave it alone or go look.
const elapsed = (since) => (since ? durSince(since) : "");

const repoOf = (t) => (String(t?.Tags || "").match(/repo:([^\s,]+)/) || [])[1] || null;

// the board speaks CLI names (claude, codex, gemini), a path or an .exe read as the CLI it is
export const cliName = (name) =>
  String(name || "").split(/[\\/]/).pop().replace(/\.(cmd|exe|bat|ps1)$/i, "").toLowerCase();

// THE CARD AT A GLANCE (2026-12-27): it said the agent on its border and again in a chip, the state in its column's title, in that chip and in the live
// lines, in letters of 8.5 to 10px, and "open →" on a card that opens wherever it is pressed. The title is first, as on the Tasks row; under it, once,
// which task, whose agent and for how long. Its column says the state, and the card only a word that is not its column's (stateWord). Nothing under 11px
const SMALL = 11, chipSx = { height: 20, fontSize: SMALL, fontWeight: 600, "& .MuiChip-label": { px: 0.8 } };
export const stateWord = (t, title) => !t.State?.word || t.State.word === title || t.State.key === "closed" || t.ReviewStatus === "pending"
  || (t.State.column === "queued" && t.Queued) ? "" : t.State.word;

// A card's peephole into the running agent: the last couple of console lines, live - and the
// blackboard line above them: the files THIS agent has modified so far (git-attributed, so it
// is true even when the agent never says so). Every other agent is told the same list.
const basename = (f) => String(f).split(/[\\/]/).pop();
export const FileChips = ({ files }) => (files || []).length === 0 ? null : (
  <Box sx={{ display: "flex", flexWrap: "wrap", alignItems: "center", gap: 0.5, mb: 0.5 }}>
    {files.slice(0, 4).map((f) => (
      <Tooltip key={f} title={f} arrow>
        <Typography variant="caption" sx={{ ...mono, fontSize: SMALL, lineHeight: "16px", px: 0.6,
          color: CATPPUCCIN.green, border: `1px solid ${CATPPUCCIN.surface}`, borderRadius: 0.75 }}>
          ✎ {basename(f)}
        </Typography>
      </Tooltip>
    ))}
    {files.length > 4 && (
      <Tooltip title={files.slice(4).map(basename).join(", ")} arrow>
        <Typography variant="caption" sx={{ ...mono, fontSize: SMALL, color: CATPPUCCIN.dim }}>+{files.length - 4}</Typography>
      </Tooltip>
    )}
  </Box>
);

// A CHAT on the board was drawn as a console: a black pane of "assistant> ... you>" with the
// question truncated mid-word, under a shell prompt nobody types into, on a card whose whole news
// IS what it asked (the owner, 2026-09-08: "assistant still looks like coding cli?"). A
// conversation's peephole is its words.
// ...which ask it is (a question, an approval, stuck) is news; that it works, or only waits, is its column's to say
const ChatTail = ({ run, name }) => {
  const sub = run.kind === "session" && isWaiting(run) ? subState(run) : "", said = saidOf(run), asks = sub && sub !== "parked" ? says(sub, name) : "";
  if (!said && !asks) return null;
  return (
    <Box sx={{ mt: 0.7 }}>
      {asks && <Typography sx={{ color: ROLES.you.ink, fontWeight: 600, fontSize: SMALL, lineHeight: 1.45 }}>{asks}</Typography>}
      {said && <Typography sx={{ color: INK, fontSize: 11.5, lineHeight: 1.45, mt: 0.2,
        display: "-webkit-box", WebkitLineClamp: 4, WebkitBoxOrient: "vertical", overflow: "hidden" }}>{said}</Typography>}
    </Box>
  );
};

const LiveTail = ({ run, chat, name }) => {
  if (chat) return <ChatTail run={run} name={name} />;
  // a session reports what the agent HOLDS (ui.WorkPane); the raw-tail pane below stays only for
  // a run with no witness at all
  if (run.work || run.promptPending) return <WorkPane run={run} />;
  const waiting = run.kind === "session" && isWaiting(run), sub = waiting ? subState(run) : "";
  const asks = waiting ? run.line || (sub === "parked" ? "" : says(sub, shownAgent(run))) : "", tail = (run.tail || []).slice(-2);
  if (!tail.length && !asks && !run.files?.length) return null;
  return (
  <Box sx={{ mt: 0.6, bgcolor: CATPPUCCIN.bg, border: `1px solid ${CATPPUCCIN.surface}`, borderRadius: 1.25, px: 0.85, py: 0.5 }}>
    <FileChips files={run.files} />
    {tail.map((l, i, all) => (
      <Typography key={i} noWrap variant="caption"
        sx={{ ...mono, display: "block", fontSize: SMALL, lineHeight: 1.5,
          color: l.startsWith("→") ? CATPPUCCIN.blue : l.startsWith("✗") ? CATPPUCCIN.red : CATPPUCCIN.dim,
          opacity: i === all.length - 1 ? 1 : 0.55 }}>
        {l.replace(/\n/g, " ")}
      </Typography>
    ))}
    {asks && <Typography variant="caption" sx={{ ...mono, display: "block", fontSize: SMALL, color: CATPPUCCIN.yellow }}>{asks}</Typography>}
  </Box>
  );
};

// What one agent left for the next. The note was already written and already re-seeded into
// the next agent's prompt - the owner just could never SEE it, so the board could not answer
// "what did the last one work out?". A chip on the card, the whole thing in a dialog.
const NOTE_FIELDS = ["found", "did", "next"];
const noteBody = (n) => String(n || "").replace(/^HANDOVER NOTE\s*/i, "").trim();

const NoteChip = ({ onOpen }) => (
  <Chip size="small" label="note" icon={<StateGlyph mark="📄" size={13} />} title="what this agent left for whoever picks the task up next"
    onClick={(e) => { e.stopPropagation(); onOpen(); }}
    sx={{ ...chipSx, bgcolor: ROLES.working.tint, border: `1px solid ${ROLES.working.bd}`, color: ROLES.working.ink, cursor: "pointer",
      "& .MuiChip-icon": { color: "inherit", fontSize: 13, ml: 0.75, mr: -0.5 } }} />
);

// found / did / next as sections, each with its own colour and icon so the eye can jump
// straight to "the next step" - plus the files git says that agent actually touched, which
// is the other half of the handover (the note tells you the thinking, the files tell you
// the blast radius). Anything the agent wrote outside the found/did/next shape is shown
// verbatim rather than dropped: a note we cannot parse is still the note it left.
const SECTION = {
  found: { title: "WHAT IT WORKED OUT", icon: "🔍", fg: "var(--tq-success, #6f8a6e)", bg: "var(--tq-inset, #e3e6e1)", bd: "var(--tq-border, #d2d6cf)" },
  did: { title: "WHAT IT ALREADY CHANGED", icon: "✓", fg: "var(--tq-success, #47654a)", bg: "var(--tq-inset, #dfeade)", bd: "var(--tq-border, #c8d9c7)" },
  next: { title: "THE NEXT STEP", icon: "→", fg: "var(--tq-link, #55697a)", bg: "var(--tq-inset, #eae4d8)", bd: "var(--tq-border, #d8cfbe)" },
};

const NoteDialog = ({ open, task, onClose }) => {
  const body = noteBody(task?.HandoverNote);
  const [proof, setProof] = useState(null);
  useEffect(() => {
    setProof(null);
    if (!open || !task?.TaskId) return;
    api.get(`/api/tasks/${task.TaskId}/proof`).then(({ data }) => setProof(data)).catch(() => {});
  }, [open, task?.TaskId]);
  const secs = NOTE_FIELDS.map((k) => {
    const m = body.match(new RegExp(`^\\s*${k}\\s*:\\s*([\\s\\S]*?)(?=^\\s*(?:${NOTE_FIELDS.join("|")})\\s*:|$)`, "im"));
    return [k, (m?.[1] || "").trim()];
  }).filter(([, v]) => v);
  const files = proof?.files || [];
  return (
    <Dialog open={!!open} onClose={onClose} maxWidth="sm" fullWidth
     >
      <DialogTitle>
        <Box sx={{ display: "flex", alignItems: "center", gap: 1 }}>
          <Typography sx={{ ...mono, color: "var(--tq-link, #55697a)", fontWeight: 600, fontSize: 12 }}>{task?.ref}</Typography>
          <Typography sx={{ color: INK, fontWeight: 600, fontSize: 14 }}>the handover note</Typography>
        </Box>
        <Typography variant="caption" sx={{ color: FAINT, display: "block", fontWeight: 400, mt: 0.25 }}>
          Written when this session paused — and this is the same text the next agent is seeded
          with, so what you read here is what it will know.
        </Typography>
      </DialogTitle>
      <DialogContent sx={{ pb: 1 }}>
        {!body && <Empty>No note on this task.</Empty>}
        {secs.length ? secs.map(([k, v]) => (
          <Box key={k} sx={{ mb: 1, px: 1.25, py: 0.9, bgcolor: SECTION[k].bg,
            border: `1px solid ${SECTION[k].bd}`, borderRadius: 2 }}>
            <Typography variant="caption" sx={{ color: SECTION[k].fg, fontWeight: 600, fontSize: 9.5,
              letterSpacing: ".08em", display: "block", mb: 0.35 }}>
              <Box component="span" sx={{ display: "inline-flex", verticalAlign: "-2px", mr: 0.5 }}><StateGlyph mark={SECTION[k].icon} size={13} /></Box>{SECTION[k].title}
            </Typography>
            <Typography variant="body2" sx={{ color: INK, whiteSpace: "pre-wrap", fontSize: 12.5, lineHeight: 1.55 }}>{v}</Typography>
          </Box>
        )) : body && (
          <Typography variant="body2" sx={{ color: INK, whiteSpace: "pre-wrap", fontSize: 12.5 }}>{body}</Typography>
        )}
        {/* the note is the agent's account of itself; this is git's */}
        {files.length > 0 && (
          <Box sx={{ mt: 1.5 }}>
            <Typography variant="caption" sx={{ color: ROLES.working.ink, fontWeight: 600, fontSize: 9.5,
              letterSpacing: ".08em", display: "block", mb: 0.5 }}>
              ✎ FILES IT TOUCHED — {files.length}, per git
            </Typography>
            <Box sx={{ maxHeight: 168, overflowY: "auto", border: `1px solid ${BORDER}`, borderRadius: 2 }}>
              {files.map((f, i) => (
                <Box key={f.path} sx={{ display: "flex", gap: 1, alignItems: "baseline", px: 1, py: 0.45,
                  borderTop: i ? `1px solid ${BORDER}` : "none" }}>
                  <Typography sx={{ ...mono, color: INK, fontSize: 10.5, flex: 1, minWidth: 0 }} noWrap
                    title={f.path}>{f.path}</Typography>
                  <Typography sx={{ ...mono, color: "var(--tq-success, #47654a)", fontSize: 10 }}>+{f.added}</Typography>
                  <Typography sx={{ ...mono, color: "var(--tq-danger, #6b2733)", fontSize: 10 }}>−{f.removed}</Typography>
                </Box>
              ))}
            </Box>
          </Box>
        )}
        {proof && !files.length && (
          <Typography variant="caption" sx={{ color: FAINT, display: "block", mt: 1.5 }}>
            No file changes recorded yet — the agent may have only read, or not committed.
          </Typography>
        )}
      </DialogContent>
      <ButtonBar><Button onClick={onClose}>Close</Button></ButtonBar>
    </Dialog>
  );
};

// WHERE A CARD SITS IS THE TASK'S STATE (T2, T8, T9, the owner, 2026-09-25: "everything should be the task list and
// the board just follows whatever is going on there"). The server decides it once (taskstate.py) and the Tasks list
// draws the same field; this board used to decide again in the browser, from its own facts, and the two disagreed.
// Its columns are the agent's states, in lanes.json's words: "Queued" held waiting-to-start, stopped, saved and
// Taskuary-closed alike, and "Waiting on you" held an asking agent, a drafted reply and a task waiting on somebody else.
// ...a new sender's held task stands with them, in its own word on the card (taskstate, 2026-11-17)
const laneOf = (t) => t.State?.column || null;           // ...its column is the server's (taskstate.column), never decided again here

// Done is a TODAY column: yesterday's finished work is history, not board furniture - it
// lives on in Tasks, reopenable any time.
const localToday = () => {
  const d = new Date();
  return `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, "0")}-${String(d.getDate()).padStart(2, "0")}`;
};
// ...each headed by its state's own mark and colour, off the table the Tasks list draws them from (lanes.json through ROLES, ui.stateOf): "agent working"
// was green here and slate there, "waiting for your input" an alarm's red here and sage there (2026-12-27)
const colOf = (key, m) => ({ key, title: m.word, mark: m.mark, ink: ROLES[m.role].mark });
const COLS = [
  colOf("queued", LANE_META.queued), colOf("working", LANE_META.working), colOf("blocked", LANE_META.blocked),
  // ...one name for both lanes it holds (the owner, 2026-10-28): "stopped and saved · agent stopped" wrapped to two lines at 1366px - a
  // session ended by you is an agent stopped too
  colOf("left", LANE_META.stopped), colOf("agentdone", KIND_META.agentdone),
];

// ...and the column of agents waiting on the owner says "agent ready for you" for chat tasks (the owner, 2026-11-05: their next move can be any
// action - railStatus.chatReady): its own words come back only while a coding task is in it, which keeps them
const titleOf = (col, cards) => (col.key === "blocked" && !cards.some((t) => !isGeneralKind(t.Kind))
  ? KIND_META.chat_ready.word : col.title);

export default function BoardView({ onOpenTask, active = true }) {
  const [tasks, setTasks] = useState(null);
  const [err, setErr] = useState("");
  const [view, setView] = useState("columns");   // columns | wall - the Studio's office is the Game's now (2026-10-15)
  const [boardTick, setBoardTick] = useState(0); // bumped when a session starts here: the active board view reloads at once
  const [newOpen, setNewOpen] = useState(false);
  const [noteFor, setNoteFor] = useState(null);   // the task whose handover note is open
  const [feedOpen, setFeedOpen] = useState(false); // Feed the agent: the funnel's front door
  const [feedTask, setFeedTask] = useState(null);
  useEffect(() => {
    if (!feedOpen) return;
    const liveIds = Object.keys(live || {}).map(Number);
    if (!feedTask || !(tasks || []).some((t) => t.TaskId === feedTask)) setFeedTask(liveIds.length === 1 ? liveIds[0] : (liveIds[0] || null));
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [feedOpen]);
  const { agents, models, kinds, brains, brainList, brainModels } = useAgents();
  const [live, setLive] = useState({});                // TaskId -> {tail, AgentName} while a run works

  const load = useCallback(async () => {
    // the floor shows work a SESSION runs: a reply is drafted by the model triage uses and never
    // opens one, a to-do is the owner's own list. Both stay in Tasks and Review (isAgentKind).
    try { setTasks(((await api.get("/api/tasks", { params: { active: 1 } })).data.data || [])
      .filter((t) => t.Status !== "dropped" && isAgentKind(t.Kind))); }
    catch (e) { setErr(e?.response?.data?.detail || "Failed to load the board"); }
  }, []);
  useEffect(() => { load(); return active ? onLive("task-changed", load) : undefined; }, [load, active]);
  // live tails arrive as run-tail (the cards are a status wall you watch); the task page has the full trace
  useEffect(() => {
    let sig = null;
    return !active ? undefined : watchRuns((rows) => {
      setLive(byTask(rows));
      // A SESSION THAT GOES QUIET is an agent waiting on you, and nothing else announces it: the rows are read again,
      // so the column is still the task's own state, never a second verdict made here (T9)
      const now = rows.map((r) => `${r.TaskId}:${isWaiting(r) ? 1 : 0}`).sort().join(",");
      if (sig !== null && now !== sig) load();
      sig = now;
    }, true);
  }, [active, load]);


  if (!tasks) return <CircularProgress size={22} sx={{ m: 4 }} />;
  return (
    // THE BOARD IS A VIEW THE ASSISTANT READS (pageView.js, the assistant audit 2026-11-02): unmarked, "switch to the wall" asked on it had
    // no page under it, and a VIEW open of the Board waited on a root that never drew
    <Box data-tq-browse="board" data-tq-view-label="Agent board">
      {err && <Alert severity="error" onClose={() => setErr("")} sx={{ mb: 1.5 }}>{err}</Alert>}
      {/* four things on one line is a laptop's worth of room; below that they wrap rather than
          push the page sideways */}
      <Box sx={{ display: "flex", alignItems: "center", mb: 1.25, gap: 1.5, flexWrap: "wrap" }}>
        <Typography sx={{ color: INK, fontWeight: 600, fontSize: 15, flex: "1 1 auto" }}>Agent board</Typography>
        {view === "notes" && <Typography variant="caption" sx={{ color: FAINT, fontSize: 10.5 }}>
          Short-lived task and checkout coordination — agents read it before starting; hard-earned reusable discoveries belong in the Hub.
        </Typography>}
        {view === "floor" && <Typography variant="caption" sx={{ color: FAINT, fontSize: 10.5 }}>
          One desk per agent that can run at once — an empty desk is capacity you are not using.
        </Typography>}
        {/* the same board, two ways to look at it - columns to move work, the floor to see how
            much of your capacity is actually busy */}
        <Box role="tablist" aria-label="Board view"
          sx={{ display: "flex", gap: 0.25, bgcolor: PANEL2, border: `1px solid ${BORDER}`, borderRadius: 2, p: "3px" }}>
          {[{ k: "columns", label: "Columns", icon: <ViewKanbanIcon sx={{ fontSize: 14 }} /> },
            { k: "wall", label: "Wall", icon: <GridViewIcon sx={{ fontSize: 14 }} /> },
            { k: "notes", label: "Live handoffs", icon: <ForumIcon sx={{ fontSize: 14 }} /> }].map((o) => (
              <Box key={o.k} role="tab" tabIndex={0} aria-selected={view === o.k}
                onClick={() => setView(o.k)}
                onKeyDown={(e) => { if (e.key === "Enter" || e.key === " ") { e.preventDefault(); setView(o.k); } }}
                sx={{ display: "flex", alignItems: "center", gap: 0.6, height: 24, px: 1.1, borderRadius: 1.5,
                  fontSize: 12, fontWeight: view === o.k ? 700 : 500, cursor: "pointer",
                  color: view === o.k ? INK : DIM, bgcolor: view === o.k ? PANEL : "transparent",
                  boxShadow: view === o.k ? "0 1px 2px rgba(30,50,38,.10)" : "none" }}>
                {o.icon}{o.label}
              </Box>
            ))}
        </Box>
        {/* the funnel's front door, as big as the task button: pick the agent, paste the prompts */}
        <Button size="small" variant="outlined" disableElevation onClick={() => setFeedOpen(true)}
          sx={{ color: "var(--tq-warning, #6b5f45)", borderColor: "var(--tq-border, #d8cfbe)", bgcolor: "var(--tq-tint-brass, #f1ead9)", "&:hover": { borderColor: "var(--tq-edge-brass, #8a7a5c)", bgcolor: "var(--tq-tint-brass, #e9dfc5)" } }}>✎ Feed the agent</Button>
        <Button size="small" variant="contained" disableElevation startIcon={<AddIcon sx={{ fontSize: 15 }} />}
          onClick={() => setNewOpen(true)} sx={{ color: "#fff", background: GRADIENT }}>{label("new_task")}</Button>
      </Box>
      <Dialog open={feedOpen} onClose={() => setFeedOpen(false)} maxWidth="md" fullWidth>
        <DialogTitle>Feed the agent
          <Typography variant="caption" sx={{ color: FAINT, display: "block", fontWeight: 400, mt: 0.25 }}>
            Queue prompts for an agent - one, or a whole list. They land one per stop, in order, never mid-turn.
          </Typography>
        </DialogTitle>
        <DialogContent>
          <Box sx={{ display: "flex", gap: 0.75, flexWrap: "wrap", mb: 1.25 }}>
            {(tasks || []).filter((t) => t.Kind !== "reply" && t.Status !== "done" && t.Status !== "dropped")
              .sort((a, b) => (live[b.TaskId] ? 1 : 0) - (live[a.TaskId] ? 1 : 0))
              .map((t) => (
                <Box key={t.TaskId} onClick={() => setFeedTask(t.TaskId)}
                  sx={{ px: 1.1, py: 0.5, borderRadius: 99, cursor: "pointer", fontSize: 11.5, fontWeight: 600, maxWidth: 360, whiteSpace: "nowrap", overflow: "hidden", textOverflow: "ellipsis",
                    border: `1px solid ${feedTask === t.TaskId ? "var(--tq-edge-brass, #8a7a5c)" : BORDER}`, bgcolor: feedTask === t.TaskId ? "var(--tq-tint-brass, #f1ead9)" : PANEL, color: INK }}>
                  {live[t.TaskId] ? "▮ " : ""}{t.ref} · {t.Title}
                </Box>
              ))}
            {(tasks || []).filter((t) => t.Kind !== "reply" && t.Status !== "done" && t.Status !== "dropped").length === 0 && (
              <Typography variant="caption" sx={{ color: FAINT }}>No open coding task yet - make one with New task for the agent, then feed it.</Typography>
            )}
          </Box>
          {feedTask ? <TellAgent taskId={feedTask} taskRef={(tasks || []).find((t) => t.TaskId === feedTask)?.ref} onQueued={load} />
            : <Typography variant="caption" sx={{ color: FAINT }}>Pick the task above - ▮ marks one with an agent on it right now.</Typography>}
        </DialogContent>
      </Dialog>

      {/* what the agents are telling EACH OTHER - the half of the board git cannot show */}
      {view === "notes" && <AgentWall onOpenTask={onOpenTask} refresh={boardTick} active={active} />}
      {view === "wall" && <WallView onOpenTask={onOpenTask} refresh={boardTick} active={active} />}

      <Box sx={{ display: view === "columns" ? "grid" : "none", gridTemplateColumns: { xs: "minmax(0, 1fr)", md: "repeat(5, minmax(0, 1fr))" }, gap: 1.5, alignItems: "start" }}>
        {COLS.map((col) => {
          const today = localToday();
          // Done is agent work finished today. A reply the owner answered by hand, or a to-do
          // ticked off in Tasks, never came through here - it lives in Tasks, not on this board.
          const agentWork = (t) => t.HadAgent || t.Kind === "coding" || t.Kind === "setup" || !!t.Session
            || String(t.Assignee || "").startsWith("agent:");
          const cards = tasks.filter((t) => laneOf(t) === col.key && agentWork(t)
            // REMIND ME holds a card off the board until its day - unless its agent is asking you (T7, A11)
            && (!remindWaiting(t) || t.State?.key === "blocked")
            // ...and a finished one is today's: finished today, or handled on the work rail today (2026-09-24)
            && (col.key !== "agentdone" || ["approve", "owed", "unsendable"].includes(t.State?.key) || String(t.ClosedAt || t.UpdatedAt || "").startsWith(today) || t.OnWorkToday));
          // rank mode: the Queued lane reads top-down in the order the funnel will take them
          if (col.key === "queued") cards.sort((a, b) => (b.Queued?.value ?? 0.5) - (a.Queued?.value ?? 0.5));
          const title = titleOf(col, cards);
          return (
            // the lanes run to the bottom of the window: four columns of different heights
            // read as four unrelated boxes floating on the page
            <Box key={col.key}
              sx={{ bgcolor: "var(--tq-inset, #e9e3d8)", border: `1px solid ${BORDER}`, borderRadius: 2.5, p: 0.85,
                // stacked on a phone, an EMPTY column that keeps a desktop's height is 200px of
                // "Nothing here." between you and the column that has the work in it
                minHeight: { xs: cards.length ? 200 : 0, md: "calc(100vh - 190px)" }, alignSelf: "stretch" }}>
              {/* the mark and the count on the title's FIRST line: a title that wraps ("stopped and saved · agent stopped" on a laptop) dropped
                  both to the middle of two lines, out of line with the columns beside it (the 2026-10-27 sweep) */}
              <Box sx={{ display: "flex", alignItems: "flex-start", gap: 0.6, px: 0.4, pb: 0.85 }}>
                <Box sx={{ mt: "2px", flexShrink: 0, color: col.ink }}><StateGlyph mark={col.mark} size={14} /></Box>
                <Typography variant="body2" sx={{ color: INK, fontWeight: 600, flex: 1, fontSize: 12, lineHeight: 1.5 }}>{title}</Typography>
                <Chip size="small" label={cards.length} sx={{ height: 18, fontSize: SMALL, bgcolor: PANEL,
                  border: `1px solid ${BORDER}`, color: DIM, "& .MuiChip-label": { px: 0.65 } }} />
              </Box>
              {col.key === "agentdone" && <Typography variant="caption" sx={{ display: "block", color: FAINT, fontSize: SMALL, px: 0.4, mb: 0.85, lineHeight: 1.3 }}>
                Finished today, or a reply it drafted waiting for your yes — search finds older finished work.
              </Typography>}
              {!cards.length && <Empty>Nothing here.</Empty>}
              {cards.map((t) => {
                // a chat session reports its agent as the literal string "assistant" - the name of
                // the thing that helps you run Taskuary, not of the agent working this task
                const chat = isGeneralKind(t.Kind);
                // WHICH CODING AGENT has it, which is no longer the role: every coding task's
                // role is the one coding agent, so the name worth showing is the BRAIN. A live session knows
                // exactly what it launched (`cli`); an idle one takes the brain settings name.
                const brain = live[t.TaskId]?.cli || brains[assignedAgent(t.Assignee) || codingAgent(agents, kinds)] || "";
                const run = live[t.TaskId], on = run && elapsed(run.StartedAt), word = stateWord(t, title);
                const who = run || t.RunStatus || assignedAgent(t.Assignee) ? (chat ? AGENT_SHOWN : brain || AGENT_SHOWN) : "";
                const review = t.ReviewStatus && (t.ReviewStatus === "pending" || t.Status !== "done");
                return (
                <Box key={t.TaskId} data-tq-board-task={t.TaskId} onClick={() => onOpenTask(t.TaskId)}
                  sx={{ ...card, ...hoverable, p: 1.1, mb: 0.9, cursor: "pointer" }}>
                  <Typography variant="body2" sx={{ color: INK, fontWeight: 600, fontSize: 12.5, lineHeight: 1.35, overflowWrap: "anywhere", textWrap: "pretty",
                    display: "-webkit-box", WebkitLineClamp: 2, WebkitBoxOrient: "vertical", overflow: "hidden" }}>
                    {t.Title}
                  </Typography>
                  <Box sx={{ display: "flex", alignItems: "center", gap: 0.6, mt: 0.35, minWidth: 0 }}>
                    <ChannelIcon channel={t.Source} sx={{ fontSize: 13, flexShrink: 0 }} />
                    <Typography noWrap data-tq-board-who="" title={[t.ref, t.Kind, who && on ? `${who}, running for ${on}` : who].filter(Boolean).join(" · ")}
                      sx={{ color: FAINT, fontSize: SMALL, flex: 1, minWidth: 0 }}>
                      <Box component="span" sx={{ color: "var(--tq-link, #55697a)", fontWeight: 600, fontVariantNumeric: "tabular-nums" }}>{t.ref}</Box>
                      {who ? ` · ${who}` : ""}{on ? ` for ${on}` : ""}{t.RunStatus === "error" && <Box component="span" sx={{ color: "var(--tq-danger, #6b2733)" }}> · failed</Box>}
                    </Typography>
                    {/* ...its age closes this line, so the title has the whole width */}
                    <Typography variant="caption" sx={{ color: FAINT, fontSize: SMALL, whiteSpace: "nowrap", flexShrink: 0 }}>{timeAgo(t.CreatedAt)}</Typography>
                  </Box>
                  {t.Skill && (
                    <Typography variant="caption" title={t.Skill.uses?.length ? `uses ${t.Skill.uses.join(", ")}` : ""}
                      sx={{ color: "var(--tq-warning, #6b5f45)", display: "block", mt: 0.35, fontSize: SMALL, fontWeight: 600,
                        whiteSpace: "nowrap", overflow: "hidden", textOverflow: "ellipsis" }}>
                      Skill · {t.Skill.title}
                    </Typography>
                  )}
                  {!t.Skill && t.Source === "report" && t.SearchSources && (
                    <Typography variant="caption" sx={{ color: "var(--tq-warning, #6b5f45)", display: "block", mt: 0.35, fontSize: SMALL,
                      whiteSpace: "nowrap", overflow: "hidden", textOverflow: "ellipsis" }}>
                      Report · {String(t.SearchSources).split(",")[0]}
                    </Typography>
                  )}
                  {/* a held-back dispatch says so ON the card - who it waits for and why, readable
                      without hovering anything */}
                  <QueuedStart taskId={t.TaskId} queued={t.State?.column === "queued" ? t.Queued : null} onChanged={load} compact />
                  {run && <LiveTail run={run} chat={chat} name={agentName(t)} />}
                  {(word || review || t.HandoverNote || t.Waiting > 0) && <Box sx={{ display: "flex", alignItems: "center", flexWrap: "wrap", gap: 0.6, mt: 0.7 }}>
                    {word && <StateChip task={t} />}
                    {review && <ActionChip reviewStatus={t.ReviewStatus} taskStatus={t.Status}
                      action={t.ReviewKind === "auto" ? "auto" : "draft"} />}
                    {t.HandoverNote && <NoteChip onOpen={() => setNoteFor(t)} />}
                    {/* the funnel is invisible until it isn't: a queued prompt is a promise the owner made
                        to this agent, and the card is where they look for it */}
                    {t.Waiting > 0 && (
                      <Chip size="small" onClick={(e) => { e.stopPropagation(); setFeedTask(t.TaskId); setFeedOpen(true); }}
                        label={plural(t.Waiting, "queued prompt")}
                        title="waiting in the funnel - lands at the agent's next stop; click to add more"
                        sx={{ ...chipSx, bgcolor: "var(--tq-tint-brass, #f1ead9)", border: "1px solid var(--tq-border, #d8cfbe)", color: "var(--tq-warning, #6b5f45)", cursor: "pointer" }} />
                    )}
                  </Box>}
                </Box>
                );
              })}
            </Box>
          );
        })}
      </Box>

      {/* ── start a task for the agent: New's own "Give an agent a job" (the owner, 2026-10-15: "look like a coding or general
          agent - same as in new button") - a live session in a checkout, or a general agent, one form app-wide ── */}
      <NewSheet open={newOpen} onClose={() => setNewOpen(false)}
        onDone={() => { setBoardTick((n) => n + 1); load(); }} />

      <NoteDialog open={!!noteFor} task={noteFor} onClose={() => setNoteFor(null)} />
    </Box>
  );
}
