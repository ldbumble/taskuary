// Shared Task Hub atoms: chips, channel icons, relative time. Light + compact.
import { says } from "./laneSays.js";
import { taskStateMeta } from "./funnelPile.js";
import { AGENT, NOT_SENT, READY } from "./taskLifecycle.js";
import { WORD } from "./lanes.js";
import { ago, agoMins, durSince, plural } from "./timeWords.js";
import React, { useEffect, useLayoutEffect, useRef, useState } from "react";
import { NO_CODING_TOOL } from "./capabilities.js";
import { validEmail } from "./recipientOptions.js";
import { addressLines, bareAddresses } from "./replyDelivery.js";
import { keepAddresses, linkParts } from "./mailLinks.js";
import { Alert, Autocomplete, Box, Button, Chip, CircularProgress, Dialog, DialogContent,
  DialogContentText, DialogTitle, InputAdornment, MenuItem, Select, TextField, Tooltip, Typography } from "@mui/material";
import { ButtonBar } from "./ButtonBar.jsx";
import SearchIcon from "@mui/icons-material/Search";
import api from "./api";
import { SETUP_CHANGED } from "./wrote.js";
import { sharedRead } from "./sharedRead.js";
import { browserRecogniser, dictate, dictationError, inAppWindow, micFix } from "./dictation.js";
import { chooseVoice, voiceChoice, micRoute } from "./voiceChoice.js";
import { onLive, touches } from "./live.js";
import { Md } from "./md.jsx";
import MailOutlineIcon from "@mui/icons-material/MailOutline";
import GroupsIcon from "@mui/icons-material/Groups";
import AccountTreeOutlinedIcon from "@mui/icons-material/AccountTreeOutlined";
import GitHubIcon from "@mui/icons-material/GitHub";
// the assistant wears TASKUARY's own mark, not a robot head: it is this app talking, and a
// generic bot glyph read as some third party bolted on the side
import PersonOutlineIcon from "@mui/icons-material/PersonOutline";
import AssessmentIcon from "@mui/icons-material/Assessment";
import TerminalIcon from "@mui/icons-material/Terminal";
import TagIcon from "@mui/icons-material/Tag";
import AutoAwesomeIcon from "@mui/icons-material/AutoAwesome";
import ChevronRightIcon from "@mui/icons-material/ChevronRight";
import SendIcon from "@mui/icons-material/Send";
import WhatsAppIcon from "@mui/icons-material/WhatsApp";
import BugReportIcon from "@mui/icons-material/BugReport";
import ChecklistIcon from "@mui/icons-material/Checklist";
import ViewKanbanIcon from "@mui/icons-material/ViewKanban";
import MergeTypeIcon from "@mui/icons-material/MergeType";
import ArticleIcon from "@mui/icons-material/Article";
import SupportAgentIcon from "@mui/icons-material/SupportAgent";
import ErrorOutlineIcon from "@mui/icons-material/ErrorOutline";
import NotificationsActiveIcon from "@mui/icons-material/NotificationsActive";
import CloudQueueIcon from "@mui/icons-material/CloudQueue";
import StorageIcon from "@mui/icons-material/Storage";
import MicIcon from "@mui/icons-material/Mic";
import MicOffIcon from "@mui/icons-material/MicOff";
import StopCircleIcon from "@mui/icons-material/StopCircle";
import { IconButton as MuiIconButton, Popover, Popper, Tooltip as MuiTooltip } from "@mui/material";
import CloseIcon from "@mui/icons-material/Close";
import { openAppLink } from "./appLinks.js";
import { place, placeName } from "./words.js";
import ConnectAi from "./ConnectAi.jsx";
import { Logo, hasLogo } from "./logos.jsx";
import PublishedPages, { isPublished } from "./PublishedPages.jsx";
import { choice, label as btnLabel } from "./buttons.js";   // buttons.json's words; theme.jsx owns `label`
import { asUtc, setTz } from "./dates.js";
import { FOCUS_RING, pressable } from "./pressable.js";
import { readContacts } from "./contacts.js";
import { personLine, runSearch, withFound } from "./peopleSearch.js";
export { agentAssignee, assignedAgent, assigneeLabel } from "./agentIdentity.js";
import { ROLES, ACTION_COLORS, TAGS, ASSISTANT, ALERT, BORDER, CATPPUCCIN, TASK_STATUS_COLORS, mono, DIM, FAINT, INK, PANEL, ACCENT2, PANEL2, breathe, label, PICKED, REST } from "./theme.jsx";
import StateGlyph from "./StateGlyph.jsx";
import { MESSAGE, shownAgent } from "./kinds.js";
import { codingChoice, codingChoices } from "./brainOptions.js";
import { devSeen, rememberDev } from "./devSeen.js";
import { CODE_ROWS } from "./codeBox.js";
const DRAFT_ROWS = 24;          // ...a draft's words grow to this many rows, then scroll in the box he types in
// a waiting note the Assistant passed on keeps the owner's words and its own version apart (waitroom.SEP): the owner's are what is shown
export const ownWords = (note) => String(note || "").split("\x1f")[0].trim();

// Taskuary actions wear Taskuary's actual product mark. The generic robot glyph suggested a
// third-party bot and, on a quiet text button, did not make the dispatch action read as a button.
// TASKUARY'S STAR, drawn in the ink around it (the owner, 2026-09-28: "don't like the taskuary logo in the assistant ...
// doesn't look right") - the bright image tile read as a foreign badge on the Assistant's own surfaces
export const StarMark = ({ size = 14 }) => (
  <svg width={size} height={size} viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.2" strokeLinecap="round" aria-hidden>
    <line x1="12" y1="3.5" x2="12" y2="20.5" /><line x1="4.6" y1="7.75" x2="19.4" y2="16.25" /><line x1="4.6" y1="16.25" x2="19.4" y2="7.75" />
    <circle cx="12" cy="12" r="1.7" fill="currentColor" stroke="none" />
  </svg>
);

// the product mark - recoloured purple to Taskuary green in the image itself, the glyph unchanged (the owner, 2026-10-06)
export const TaskuaryMark = ({ size = 18, sx }) => (
  <Box component="img" src={`${import.meta.env.BASE_URL}favicon.png?v=4`} alt="" aria-hidden
    sx={{ width: size, height: size, display: "block", flexShrink: 0, borderRadius: "27%", ...sx }} />
);

// Brand colors so a glance says where a message came from: Teams purple, Outlook blue - and
// amber for scheduled reports, the one row that is ours and not a person, so it has to read
// from across the room rather than blend into the paper the way sage did.
// a workflow is a report's sibling that WRITES - its own mark, in the rail's sage, never the report's amber
export const CHANNEL_COLORS = { teams: "#6264A7", email: "#41525f", github: "#2b2a26", report: "#c47d1a", workflow: "#6f8a6e", assistant: ASSISTANT.solid,
  followup: "#6f8a6e", promise: "#55697a", prep: "#8a7a5c", cold: "#8a3646", idea: "#55697a",     // the assistant's producers (Settings)
  slack: "#611f69", telegram: "#229ED9", whatsapp: "#25D366", imessage: "#34C759", ai: "#55697a",
  jira: "#0052CC", asana: "#F06A6A", monday: "#6161FF", clickup: "#7b68ee", todoist: "#e44332",
  gitlab: "#fc6d26", azdo: "#0078d4", linear: "#5e6ad2", trello: "#0079bf", notion: "#37352f",
  discord: "#5865F2", sentry: "#7b6bc9", pagerduty: "#048a24",
  zendesk: "#03363d", freshdesk: "#25c16f", intercom: "#1f8ded", servicenow: "#62d84e", shortcut: "#58b1e4", wrike: "#08cf65",
  smartsheet: "#0073ec", airtable: "#fcb400", github_projects: "#2b2a26", bitbucket: "#0052cc", ms_planner: "#31752f",
  zulip: "#6492fe", signal: "#3a76f0", twilio: "#f22f46", discourse: "#231f20", reddit: "#ff4500", youtube: "#ff0000",
  calendly: "#006bff", shipstation: "#84c225", shopify: "#5e8e3e", square: "#3e4348", paypal: "#003087", woocommerce: "#7f54b3", bigcommerce: "#121118",
  instagram: "#e1306c", facebook_pages: "#1877f2", x: "#0f1419", wordpress: "#21759b",
  meeting: "#55697a", aws: "#ff9900", azure: "#0078d4", database: "#6b6459", smb_file: "#6b6459", own: "#8a7a5c" };
// ...and the ONE colour that stands for a source, for the dot on the work rail. A channel with its
// own brand mark is not in the table above (the mark colours itself), so its logo's colour is named
// here rather than falling through to the grey everything-else takes.
const BRAND_COLORS = { outlook: "#0F6CBD", gmail: "#EA4335", imap: "#41525f", calendar: "#55697a" };
export const channelColor = (ch) => BRAND_COLORS[ch] || CHANNEL_COLORS[ch] || "#a9a294";
const CHANNEL_ICONS = { teams: GroupsIcon, github: GitHubIcon, report: AssessmentIcon, workflow: AccountTreeOutlinedIcon,
  followup: SendIcon, promise: ChecklistIcon, prep: GroupsIcon, cold: ErrorOutlineIcon, idea: AutoAwesomeIcon,
  email: MailOutlineIcon, slack: TagIcon, telegram: SendIcon, whatsapp: WhatsAppIcon, imessage: SendIcon,
  ai: AutoAwesomeIcon, jira: BugReportIcon, asana: ChecklistIcon, monday: ViewKanbanIcon,
  clickup: ViewKanbanIcon, todoist: ChecklistIcon,
  gitlab: MergeTypeIcon, azdo: ViewKanbanIcon, linear: ChecklistIcon, trello: ViewKanbanIcon,
  notion: ArticleIcon, discord: TagIcon, sentry: ErrorOutlineIcon, pagerduty: NotificationsActiveIcon,
  zendesk: SupportAgentIcon, freshdesk: SupportAgentIcon, intercom: SupportAgentIcon, servicenow: SupportAgentIcon,
  shortcut: ChecklistIcon, wrike: ChecklistIcon, smartsheet: ViewKanbanIcon, airtable: ViewKanbanIcon, github_projects: ViewKanbanIcon,
  bitbucket: MergeTypeIcon, ms_planner: ChecklistIcon,
  zulip: TagIcon, signal: SendIcon, twilio: SendIcon, discourse: TagIcon, reddit: TagIcon, youtube: TagIcon,
  calendly: GroupsIcon, shipstation: StorageIcon, shopify: StorageIcon, square: ErrorOutlineIcon, paypal: ErrorOutlineIcon, woocommerce: StorageIcon, bigcommerce: StorageIcon,
  front: SupportAgentIcon, helpscout: SupportAgentIcon, gorgias: SupportAgentIcon, ringcentral: SendIcon, aircall: SendIcon, dialpad: SendIcon,
  typeform: ArticleIcon, jotform: ArticleIcon, surveymonkey: ArticleIcon, tally: ArticleIcon, google_forms: ArticleIcon, lever: GroupsIcon, meeting: GroupsIcon,
  instagram: TagIcon, facebook_pages: TagIcon, x: TagIcon, wordpress: TagIcon,
  aws: CloudQueueIcon, azure: CloudQueueIcon, database: StorageIcon, smb_file: StorageIcon,
  own: PersonOutlineIcon };
// A product named on a card wears its OWN logo where we have one (logos.jsx, self-colored);
// everything else falls back to a Material glyph tinted with the channel's brand color.
export const ChannelIcon = ({ channel, sx }) => {
  if (channel === "assistant") return <TaskuaryMark size={15} sx={sx} />;
  if (hasLogo(channel)) return <Logo name={channel} sx={sx} />;
  const Icon = CHANNEL_ICONS[channel] || TerminalIcon;
  return <Icon sx={{ fontSize: 15, color: CHANNEL_COLORS[channel] || "var(--tq-muted, #a9a294)", ...sx }} />;
};

/* One dialog for everything that destroys something.

   Deleting a report, an agent or a connection, and "Not a task" - which deletes the task AND
   writes a verdict triage reads on every later message - were all a single unconfirmed click; "Not a task" was one
   click inside a MENU, where the pointer is already moving. None of it is undoable.

   `what` names the thing in the user's own words, `consequence` says what actually happens
   beyond the obvious (a sender rule written, credentials wiped, a schedule stopped) - a dialog
   that only says "are you sure?" tells you nothing you did not already know. The failure is
   shown here rather than swallowed: these calls can be refused, and a dialog that closes on a
   failed delete claims the thing is gone. */
/* One in-app question in the app's own voice. A native confirm() paints the browser's
   "127.0.0.1:7787 says" box over the page - the one dialog in the product that does not look
   like the product. */
export const Confirm = ({ open, title, text, confirmLabel = "OK", onConfirm, onClose }) => {
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState("");
  const go = async () => {
    setBusy(true); setErr("");
    try { await onConfirm(); setBusy(false); onClose(); }
    catch (e) { setErr(e?.response?.data?.detail || e?.message || "that did not work"); setBusy(false); }
  };
  return (
    <Dialog open={!!open} onClose={busy ? undefined : onClose} maxWidth="xs" fullWidth>
      <DialogTitle>{title}</DialogTitle>
      <DialogContent>
        <DialogContentText sx={{ fontSize: 13, color: DIM, whiteSpace: "pre-wrap" }}>{text}</DialogContentText>
        {err && <Alert severity="error" sx={{ mt: 1.5 }}>{err}</Alert>}
      </DialogContent>
      <ButtonBar>
        <Button variant="contained" disableElevation onClick={go} disabled={busy}>
          {busy ? <CircularProgress size={14} sx={{ color: "#fff" }} /> : confirmLabel}</Button>
        <Button onClick={onClose} disabled={busy}>Cancel</Button>
      </ButtonBar>
    </Dialog>
  );
};

export const ConfirmDelete = ({ open, what, consequence, confirmLabel = "Delete", title = null, undoable = false, onConfirm, onClose }) => {
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState("");
  const go = async () => {
    setBusy(true); setErr("");
    try { await onConfirm(); setBusy(false); onClose(); }
    catch (e) { setErr(e?.response?.data?.detail || e?.message || "that did not work"); setBusy(false); }
  };
  return (
    <Dialog open={!!open} onClose={busy ? undefined : onClose} maxWidth="xs" fullWidth>
      <DialogTitle>{title || `Delete ${what}?`}</DialogTitle>
      <DialogContent>
        <DialogContentText sx={{ fontSize: 13, color: DIM }}>
          {consequence}{undoable ? "" : " This cannot be undone."}
        </DialogContentText>
        {err && <Alert severity="error" sx={{ mt: 1.5 }}>{err}</Alert>}
      </DialogContent>
      <ButtonBar>
        {/* Cancel is the default focus and sits where the eye lands - first: the safe one is not the one you hit by reflex */}
        <Button onClick={onClose} disabled={busy} autoFocus>Cancel</Button>
        <Button onClick={go} disabled={busy} color="error" variant="contained" disableElevation>{busy ? "…" : confirmLabel}</Button>
      </ButtonBar>
    </Dialog>
  );
};

export const RefChip = ({ taskId, onClick }) => taskId ? (
  <Chip size="small" label={`TQ-${String(taskId).padStart(4, "0")}`} onClick={onClick}
    sx={{ fontFamily: "'IBM Plex Sans', 'Segoe UI', Arial, sans-serif", fontVariantNumeric: "tabular-nums",
      letterSpacing: ".015em", fontWeight: 600, bgcolor: "var(--tq-inset, #eae4d8)", color: "var(--tq-link, #55697a)",
      height: 19, fontSize: 11 }} />
) : null;

export const ActionChip = ({ action, reviewStatus, taskStatus, needsYou, category, working }) => {
  // an agent in a live session on this task: the row says so, by name - not "needs you"
  if (working && taskStatus !== "done" && reviewStatus !== "pending") {
    // "agent", not the agent's name: the name is whichever CLI happens to be configured (claude,
    // codex, a wrapper) and reads as a brand on a status chip; the tooltip still says who
    return <Chip size="small" label="agent working" title={`${working} has this task open in a live session right now`}
      sx={{ bgcolor: ROLES.working.tint, color: ROLES.working.ink, height: 19, fontSize: 11, fontWeight: 600 }} />;
  }
  // a category that is NOT a review state (info, promo, ignored…) is the whole story - a
  // stray review row must not turn a colleague's FYI into "reviewed · edited"
  const cat = category && TAGS[category];
  if (cat && !["coding", "todo", "review", "triaging"].includes(category) && taskStatus !== "done") {
    return <Chip size="small" label={cat.label} title={cat.hint} sx={{ bgcolor: cat.bg, color: cat.fg, height: 19, fontSize: 11, fontWeight: 600 }} />;
  }
  // A finished task outranks everything else the chip could say.
  if (taskStatus === "done" && reviewStatus !== "pending") {
    return <Chip size="small" label="done" sx={{ bgcolor: "var(--tq-inset, #dfeade)", color: "var(--tq-success, #47654a)", height: 19, fontSize: 11, fontWeight: 600 }} />;
  }
  // and "nobody is moving this" outranks the verdict: what happened to it matters less
  // than whether it is sitting on you right now
  if (needsYou) {
    return <Chip size="small" label="needs you" sx={{ bgcolor: ALERT, color: "#fffdfb",
      height: 19, fontSize: 11, fontWeight: 600 }} />;
  }
  // What actually matters to the reader: current state, not just the original verdict.
  // 'report' and 'feed' are NOT verdicts - nothing judged those items; they are here to be
  // read. Only 'ignored' means a policy actually rejected something.
  if (action === "triaging") {                     // decided in seconds: the pill breathes until then
    return <Chip size="small" label="triaging…" sx={{ bgcolor: "var(--tq-inset, #e6e0d5)", color: "var(--tq-secondary, #6f6960)", height: 19, fontSize: 11, fontWeight: 600,
      ...breathe }} />;
  }
  const key = ["report", "feed", "filed"].includes(action) ? action
    : reviewStatus === "auto" ? "auto"
      : reviewStatus === "pending" ? "draft"
        : action || "task_only";
  const c = (cat && !["pending", "auto"].includes(reviewStatus || "") ? cat : null) || ACTION_COLORS[key] || ACTION_COLORS.task_only;
  const decided = reviewStatus && !["pending", "auto"].includes(reviewStatus);
  const label = !decided ? c.label : reviewStatus === "no_reply" ? "no reply needed" : `reviewed · ${reviewStatus}`;
  return <Chip size="small" label={label}
    sx={{ bgcolor: decided ? (reviewStatus === "no_reply" ? "var(--tq-inset, #e9e3d8)" : "var(--tq-inset, #dfeade)") : c.bg,
      color: decided ? (reviewStatus === "no_reply" ? "var(--tq-muted, #6e685f)" : "var(--tq-success, #47654a)") : c.fg, height: 19, fontSize: 11 }} />;
};

export const StatusDot = ({ ok, warn }) => (
  <Box component="span" sx={{ display: "inline-block", width: 8, height: 8, borderRadius: "50%", mr: 1,
    bgcolor: ok ? ROLES.done.solid : warn ? ROLES.working.solid : "var(--tq-inset, #cfc9bf)" }} />
);

// Expandable "prompt sent to agent" block inside a run trace - collapsed by default.
export const PromptBlock = ({ text }) => (
  <Box component="details" sx={{ my: 0.5 }}>
    <Box component="summary" sx={{ ...mono, cursor: "pointer", color: ACCENT2, fontSize: 11 }}>
      ▸ prompt sent to agent · {(text || "").length.toLocaleString()} chars — click to expand
    </Box>
    <Box component="pre" sx={{ ...mono, whiteSpace: "pre-wrap", bgcolor: PANEL2, borderRadius: 1.5,
      p: 1, mt: 0.5, fontSize: 11, lineHeight: 1.45, maxHeight: 320, overflow: "auto", color: DIM }}>
      {text}
    </Box>
  </Box>
);

// The live agent console: a run's trace rendered like a terminal. Contiguous 'live'
// events (streamed CLI output - tool calls, text) group into one dark scroll box that
// follows the tail while the run is going; prompts stay collapsible; everything else
// stays a one-line caption.
export const RunTrace = ({ traceJson, running }) => {
  let evs = [];
  try { evs = JSON.parse(traceJson || "[]"); } catch { /* mid-write JSON: next poll fixes it */ }
  const boxRef = React.useRef(null);
  React.useEffect(() => { if (running && boxRef.current) boxRef.current.scrollTop = boxRef.current.scrollHeight; });
  const groups = [];
  evs.forEach((ev) => {
    const last = groups[groups.length - 1];
    if (ev.kind === "live" && last?.kind === "live") last.items.push(ev);
    else groups.push(ev.kind === "live" ? { kind: "live", items: [ev] } : { kind: ev.kind, ev });
  });
  return groups.map((g, i) => {
    const tail = i === groups.length - 1;
    if (g.kind === "live") return (
      <Box key={i} ref={tail ? boxRef : null} sx={{ bgcolor: CATPPUCCIN.bg, borderRadius: 1.5, px: 1.25, py: 0.75,
        my: 0.5, maxHeight: 280, overflowY: "auto", border: `1px solid ${CATPPUCCIN.surface}` }}>
        {g.items.map((ev, k) => (
          <Typography key={k} variant="caption" sx={{ ...mono, display: "block", fontSize: 11, lineHeight: 1.6,
            whiteSpace: "pre-wrap", wordBreak: "break-word",
            color: ev.detail.startsWith("→") ? CATPPUCCIN.blue : ev.detail.startsWith("✗") ? CATPPUCCIN.red : CATPPUCCIN.dim }}>
            <span style={{ color: CATPPUCCIN.faint }}>{(ev.at || "").slice(11)}</span> {ev.detail}
          </Typography>
        ))}
        {running && tail && (
          <Typography variant="caption" sx={{ ...mono, color: CATPPUCCIN.cyan, fontSize: 11,
            ...breathe }}>
            ▮ agent working…
          </Typography>
        )}
      </Box>
    );
    if (g.kind === "prompt") return <PromptBlock key={i} text={g.ev.detail} />;
    return (
      <Typography key={i} variant="caption" sx={{ ...mono, display: "block", color: FAINT, fontSize: 11 }}>
        {(g.ev.at || "").slice(11)} [{g.ev.kind}] {g.ev.name}: {(g.ev.detail || "").slice(0, 120)}
      </Typography>
    );
  });
};

// Unified-diff viewer: green adds, red removes, purple hunks, bold file headers.
export const DiffBlock = ({ text }) => {
  if (!text) return null;
  const lines = String(text).split("\n");
  const style = (l) => l.startsWith("+++") || l.startsWith("---") || l.startsWith("diff --git")
    ? { color: "var(--tq-text, #2b2a26)", fontWeight: 600, bgcolor: "var(--tq-inset, #e9e3d8)" }
    : l.startsWith("@@") ? { color: "var(--tq-success, #6f8a6e)", bgcolor: "var(--tq-inset, #e3e6e1)" }
      : l.startsWith("+") ? { color: "var(--tq-success, #47654a)", bgcolor: "var(--tq-inset, #dfeade)" }
        : l.startsWith("-") ? { color: "var(--tq-danger, #6b2733)", bgcolor: "var(--tq-inset, #f0e2e4)" }
          : { color: "var(--tq-secondary, #5e685f)" };
  return (
    <Box sx={{ border: "1px solid var(--tq-border, #e1dcd5)", borderRadius: 1.5, overflow: "auto", maxHeight: 360, bgcolor: "var(--tq-panel, #fff)" }}>
      {lines.map((l, i) => (
        <Box key={i} component="pre" sx={{ ...mono, m: 0, px: 1.25, py: 0.1, fontSize: 11,
          lineHeight: 1.5, whiteSpace: "pre-wrap", wordBreak: "break-all", ...style(l) }}>
          {l || " "}
        </Box>
      ))}
    </Box>
  );
};

/* The same diff, per FILE. One 360px box holding a five-file change is not a review - you
   scroll it once and approve on vibes. A row per file with its own counts is a list you can
   work through, and the first file opens because a one-file change should need no clicks. */
export const DiffFiles = ({ files, cwd, branch }) => {
  const [open, setOpen] = React.useState(() => new Set(files.length === 1 ? [0] : []));
  const flip = (i) => setOpen((s) => { const n = new Set(s); n.has(i) ? n.delete(i) : n.add(i); return n; });
  if (!files.length) return <Empty title="Nothing to push">No commits waiting, and the working tree is clean.</Empty>;
  return (
    <Box>
      <Typography variant="caption" sx={{ ...mono, color: FAINT, display: "block", mb: 0.75, wordBreak: "break-all" }}>
        {cwd}{branch ? ` · ${branch}` : ""}
      </Typography>
      {files.map((f, i) => (
        <Box key={f.path} sx={{ border: `1px solid ${BORDER}`, borderRadius: 1.5, mb: 0.75, overflow: "hidden", bgcolor: "var(--tq-panel, #fff)" }}>
          <Box onClick={() => flip(i)}
            sx={{ display: "flex", alignItems: "center", gap: 1, px: 1.25, py: 0.7, cursor: "pointer",
              bgcolor: "var(--tq-panel, #f4f1ec)", "&:hover": { bgcolor: "var(--tq-inset, #e9e3d8)" } }}>
            <ChevronRightIcon sx={{ fontSize: 16, color: FAINT, flexShrink: 0,
              transform: open.has(i) ? "rotate(90deg)" : "none", transition: "transform .12s" }} />
            <Typography sx={{ ...mono, fontSize: 11.5, color: INK, flex: 1, minWidth: 0,
              overflow: "hidden", textOverflow: "ellipsis", direction: "rtl", textAlign: "left" }}>
              {f.path}
            </Typography>
            {/* the two numbers people actually scan a file list for */}
            <Typography sx={{ ...mono, fontSize: 11, color: "var(--tq-success, #47654a)", fontVariantNumeric: "tabular-nums" }}>+{f.added}</Typography>
            <Typography sx={{ ...mono, fontSize: 11, color: "var(--tq-danger, #6b2733)", fontVariantNumeric: "tabular-nums" }}>−{f.removed}</Typography>
          </Box>
          {open.has(i) && (f.binary
            ? <Typography variant="caption" sx={{ color: FAINT, display: "block", px: 1.5, py: 1 }}>Binary file — git reports it changed, there is no text to show.</Typography>
            : f.truncated
              ? <Typography variant="caption" sx={{ color: FAINT, display: "block", px: 1.5, py: 1 }}>Too large to render here — open it in your editor.</Typography>
              : <DiffBlock text={f.patch} />)}
        </Box>
      ))}
    </Box>
  );
};

/* The four things you can do with a timeline item were four buttons of four different sizes
   and colours, two rows apart, half of them right-aligned - so the reader had to hunt for
   the set. One list, one shape per row: what it is, and what it does. */
/* ── Voice into prompts. Is there a speech-to-text connector at all (Connections → AI — voice)?
   Asked once per mount; the mic explains itself when there is none. ── */
// ...the answer kept a minute for every mic drawn after it (a task opened asked again beside its chat); a choice changed asks at once
let voiceHeld = null;
export const useVoiceReady = () => {
  const [v, setV] = React.useState(() => (voiceHeld && Date.now() - voiceHeld.at < 60000 ? voiceHeld.data : null)), [n, setN] = React.useState(0);
  React.useEffect(() => {
    let alive = true;
    if (!n && voiceHeld && Date.now() - voiceHeld.at < 60000) { setV(voiceHeld.data); return () => { alive = false; }; }
    api.get("/api/voice/status", { params: { builtin: true } }).then(({ data }) => { voiceHeld = { at: Date.now(), data }; if (alive) setV(data); })
      .catch(() => alive && setV({ ready: false }));
    return () => { alive = false; };
  }, [n]);
  React.useEffect(() => {
    const changed = () => setN((x) => x + 1);
    window.addEventListener("taskuary-voice-choice", changed);
    window.addEventListener("storage", changed);
    return () => { window.removeEventListener("taskuary-voice-choice", changed); window.removeEventListener("storage", changed); };
  }, []);
  return v && { ...v, choice: voiceChoice(), recheck: () => setN((x) => x + 1) };
};

// A MIC THAT HEARD NOTHING SAYS WHY (the owner, 2026-11-09: "you start it and end it and no words show up???") - the stop of an empty
// recording or session named nothing, or "nothing audible" for a moment. Each says what heard nothing and what to check.
export const heardNothing = (who) => `${who} heard no words - check the microphone is the right one and not muted in the computer's sound settings, then press the mic and talk`;
// a refused microphone: the Taskuary window has no address bar to allow it in, so it points at Windows' own setting there
export const micRefused = (name, inWindow = inAppWindow()) => name === "NotAllowedError"
  ? (inWindow ? "Windows kept the microphone from this window - turn on \"Let desktop apps access your microphone\" in Windows' microphone privacy settings" : dictationError("not-allowed"))
  : inWindow ? "No microphone Windows will lend this window - plug one in or pick it in Windows' Sound settings"
  : "No microphone this browser can use - plug one in or allow it in the address bar";

// SILENCE IS NOT SENT TO BE MADE UP (the owner, 2026-11-09): a model handed a silent clip writes a sentence anyway, and the webm a
// recording makes cannot be measured on the server - so the recording measures itself: the loudest ~20 ms window's RMS (0-1) and its
// length ride along as X-Voice-Level / X-Voice-Seconds, and the server answers a silent one "nothing heard" (voice.silent). A meter that
// never ran (no AudioContext, a suspended one) sends no level, so it can never call real speech silence.
export const levelMeter = (stream, AC = typeof window !== "undefined" && (window.AudioContext || window.webkitAudioContext)) => {
  const t0 = Date.now();
  let peak = 0, n = 0, ctx = null, timer = null;
  try {
    ctx = new AC(); ctx.resume?.().catch(() => {});
    const an = ctx.createAnalyser(); an.fftSize = 1024; ctx.createMediaStreamSource(stream).connect(an);
    const buf = new Float32Array(an.fftSize);
    timer = setInterval(() => {
      if (ctx.state !== "running") return;
      an.getFloatTimeDomainData(buf); n += 1;
      peak = Math.max(peak, Math.sqrt(buf.reduce((a, x) => a + x * x, 0) / buf.length));
    }, 25);
  } catch { ctx = null; }
  return { stop: () => {
    clearInterval(timer); try { ctx?.close?.(); } catch { /* closed already */ }
    const h = { "X-Voice-Seconds": ((Date.now() - t0) / 1000).toFixed(2) };
    if (n) h["X-Voice-Level"] = peak.toFixed(4);
    return h;
  } };
};

// the prompt box a mic belongs to: the nearest text box in the mic's own surroundings, for Windows voice typing to type into
export const boxNear = (el) => { for (let p = el?.parentElement; p; p = p.parentElement) { const b = p.querySelector("textarea, input[type=text], [contenteditable=true]"); if (b) return b; } return null; };

// One mic. Press to record, press again to stop; the clip goes to /api/voice/transcribe as its
// raw bytes and the text lands through onText - into a prompt box, or straight into a session.
export const MicButton = ({ onText, onInterim, onActive, ctl, size = 18, sx }) => {
  const voice = useVoiceReady();
  const live = React.useRef({}); live.current = { onText, onInterim };   // the latest handlers: a session outlives many renders
  const [rec, setRec] = React.useState(null);
  const [busy, setBusy] = React.useState(false);
  // ...and SAYS WHILE IT LISTENS OR TRANSCRIBES (the owner, 2026-10-27: "I click on the voice thing, it expands, but while I'm talking it
  // gets small"): the browser's mic prompt takes the focus, and the chat box that opened for it read that as a look away and shut - its
  // mic with it, mid-sentence. The box holds itself open while this is true
  React.useEffect(() => { onActive?.(!!rec || busy); }, [!!rec, busy]);   // eslint-disable-line react-hooks/exhaustive-deps
  const [err, setErr] = React.useState("");
  const [ask, setAsk] = React.useState(null);
  // ...and a mic that stops SAYS WHY, beside it, not in a tooltip nobody hovers (the owner, 2026-10-28: "it just turns right off")
  // ...and IT STAYS SAID until the next press or its x (the owner, 2026-11-09: "this is not a error??" - an 8 s tooltip had faded before
  // it was read): a line beside the mic, with the fix as a button. A Windows setting opened from it is checked again when the window
  // comes back into focus, so the mic is live the moment the setting is
  const recRef = React.useRef(null), anchor = React.useRef(null); recRef.current = rec;
  const flash = (s) => setErr(s || "");
  React.useEffect(() => () => { recRef.current?.cancel?.(); }, []);
  // the voice this computer has besides the browser's: the voice card, else Windows voice typing - a dead browser service offers it as the fix
  const other = voice?.ready ? { label: voice.label || "the voice AI", choice: "auto" } : voice?.builtin ? { label: voice.builtin.label, choice: "windows" } : null;
  const fix = micFix(err, other);
  const openSettings = async (which) => {
    try { await api.post("/api/voice/open-settings", null, { params: { which } }); }
    catch (e) { flash(e?.response?.data?.detail || "Windows would not open its settings - open Settings > Privacy & security yourself"); return; }
    const back = () => { window.removeEventListener("focus", back); setErr(""); voice?.recheck(); };
    window.addEventListener("focus", back);
  };
  const [hover, setHover] = React.useState(false);
  // NO VOICE AI, NO LIVE MIC (the owner, 2026-10-15: "if there is no voice provider the mic icon ... should be crossed out with popup
  // to configure voice ai before it will activate") - ...UNLESS A VOICE IS FOUND, AND THEN NO PRESS TO TURN IT ON (the owner, 2026-11-01:
  // "local voice using microsoft edge is not working. it should be built in without having to turn it on if it finds it"). The mic stayed
  // crossed out until "use this browser's own" was pressed, and in the desktop window there was nothing to press. Now, with no card: a
  // computer's own: Windows voice typing, toggled with its own Win+H on the box (voice.py builtin), in the desktop window and in a tab on
  // this computer alike; else a tab's own recogniser (the Web Speech API); only with none is the mic crossed out and its press asks. A card still wins, and is
  // still what transcribes a voice-note FILE. A tab whose speech service will not answer says so, with the other voice as its button (micFix).
  const SR = browserRecogniser(), route = micRoute(voice, SR, voice?.choice);
  const builtin = route !== "connector" ? voice?.builtin : null;
  const viaBrowser = !!(voice && route === "browser");
  const viaBuiltin = !!(builtin && route === "windows");
  const off = !!(voice && route !== "connector" && !viaBrowser && !viaBuiltin);
  const press = (e) => { setErr(""); if (!off) return start(); setAsk(e.currentTarget); voice.recheck(); };
  // WINDOWS VOICE TYPING, AS EVERY OTHER APP GETS IT (the owner, 2026-11-16: "Use the Windows voice rec"): the box nearest the mic takes the
  // focus and the server sends Win+H (voice.toggle_voice_typing), so Windows' own bar types into it; the next press - or the bar's own
  // stop - closes it. Nothing here listens or records: the words arrive as typing.
  const keys = async () => {
    const box = boxNear(anchor.current); box?.focus();
    try { await api.post("/api/voice/keys"); }
    catch (e) { flash(e?.response?.data?.detail || "Windows voice typing did not start - click in the box and press Win+H yourself, or set up a voice AI"); }
  };
  // set up in the meantime (the popup's own button, or another tab): the mic is live the moment the status says so
  React.useEffect(() => { if (ask && voice?.ready) setAsk(null); }, [ask, voice?.ready]);
  const start = async () => {
    setErr("");
    if (viaBrowser) {
      // ...it keeps listening until the owner stops it (dictate, dictation.js): Chrome's own ends are started again, and a stop it will
      // not take back says why. With onInterim (the chat box) each settled phrase lands as it is said and the rest shows as it is heard;
      // elsewhere the whole lands at the stop, as before
      let all = "";
      const vocab = voice?.vocabulary?.length && window.SpeechRecognitionPhrase ? () => voice.vocabulary.map((term) => new window.SpeechRecognitionPhrase(term, 5)) : null;
      try {
        const d = dictate({ SR, lang: navigator.language || "en-US", phrases: vocab,
          onFinal: (t) => { if (live.current.onInterim) live.current.onText?.(t); else all = all ? `${all} ${t}` : t; },
          onInterim: (t) => live.current.onInterim?.(t),
          onEnd: (line) => {
            setRec(null); if (ctl) ctl.current = null; if (all) live.current.onText?.(all);
            if (line) flash(line);
          } });
        setRec(d); if (ctl) ctl.current = { cancel: () => d.cancel() };
      } catch { flash("This browser cannot dictate here - set up a voice AI instead"); }
      return;
    }
    if (viaBuiltin) return keys();
    try {
      // one voice, mono at 32 kbps: speech needs no more, and the browser's default (~128 kbps) was four times the bytes to upload
      const stream = await navigator.mediaDevices.getUserMedia({ audio: { channelCount: 1 } });
      const type = window.MediaRecorder?.isTypeSupported?.("audio/webm;codecs=opus") ? "audio/webm;codecs=opus" : undefined;
      const mr = new MediaRecorder(stream, { audioBitsPerSecond: 32000, ...(type ? { mimeType: type } : {}) });
      const chunks = [], meter = levelMeter(stream);
      mr.ondataavailable = (e) => { if (e.data.size) chunks.push(e.data); };
      mr.onstop = async () => {
        const measured = meter.stop();
        stream.getTracks().forEach((t) => t.stop());
        const clip = new Blob(chunks, { type: mr.mimeType || "audio/webm" });
        setBusy(true);
        try {
          const blob = clip;
          const { data } = await api.post("/api/voice/transcribe", blob, { headers: { "Content-Type": blob.type || "audio/webm", ...measured } });
          // the latest handler (the box may have re-rendered while it transcribed), and an empty answer says why, never a bare "nothing"
          if (data.text) live.current.onText?.(data.text); else flash(heardNothing(voice?.label || "The voice AI"));
        } catch (e) { flash(e?.response?.data?.detail || "transcription failed"); }
        setBusy(false);
      };
      mr.start(); setRec(mr);
    } catch (e) { flash(micRefused(e?.name)); }
  };
  const stop = () => { rec?.stop(); if (!viaBrowser) setRec(null); };   // the browser's dictation reports back itself
  const title = err || (!voice ? ""
    : rec ? "Stop and transcribe"
    : busy ? `Transcribing with ${voice.label || voice.provider}…`
    : route === "connector" ? `Dictate (${voice.label || voice.provider})`
    : viaBrowser ? `Dictate — your browser's own recogniser. A voice AI (${placeName("voice")}) is more accurate and reads voice notes.`
    : viaBuiltin ? `Dictate — ${builtin.label} (Win+H): its bar types into the box; press again, or its own stop, to end`
    : voice.choice !== "auto" ? "The selected built-in speech service is unavailable here — check Windows / browser voice in Connections"
    : "Voice is off — no voice AI is set up yet");
  return (<>
    <MuiTooltip title={ask || err ? "" : title} open={!ask && !err && hover && !!title}
      onOpen={() => setHover(true)} onClose={() => setHover(false)}><span ref={anchor}>
      <MuiIconButton size="small" onClick={rec ? stop : press} disabled={busy || !voice} sx={sx} data-tq-mic={off ? "off" : "on"}
        onMouseDown={(e) => viaBuiltin && e.preventDefault()}
        aria-label={rec ? "stop recording" : off ? "voice is off - set up a voice AI" : "dictate"}>
        {busy ? <CircularProgress size={size - 4} /> : rec ? <StopCircleIcon sx={{ fontSize: size, color: "var(--tq-danger, #8a3646)" }} />
          : off ? <MicOffIcon sx={{ fontSize: size, opacity: 0.7 }} /> : <MicIcon sx={{ fontSize: size }} />}
      </MuiIconButton>
    </span></MuiTooltip>
    <Popper open={!!err && !ask && !!anchor.current} anchorEl={anchor.current} placement="top-start" sx={{ zIndex: 1500 }}>
      <Box data-tq-mic-err="" role="alert" sx={{ display: "flex", alignItems: "flex-start", gap: 1, p: 1.25, mb: 0.75, maxWidth: 360, bgcolor: "var(--tq-panel, #fff)",
        border: "1px solid var(--tq-edge-red, #e3c9ce)", borderRadius: 1.5, boxShadow: "0 4px 14px rgba(0,0,0,.08)" }}>
        <Box sx={{ flex: 1, minWidth: 0 }}>
          <Typography sx={{ fontSize: 12.5, color: INK, lineHeight: 1.45 }}>{err}</Typography>
          {fix && <Button size="small" variant="contained" disableElevation data-tq-mic-fix={fix.settings || fix.choose || "voice"} sx={{ textTransform: "none", mt: 0.75 }}
            onClick={() => fix.settings ? openSettings(fix.settings) : fix.choose ? (setErr(""), chooseVoice(fix.choose)) : (setErr(""), openAppLink(place("voice").href))}>{fix.label}</Button>}
        </Box>
        <MuiIconButton size="small" aria-label="dismiss" onClick={() => setErr("")} sx={{ p: 0.25, mt: -0.25 }}><CloseIcon sx={{ fontSize: 15 }} /></MuiIconButton>
      </Box>
    </Popper>
    <Popover open={!!ask} anchorEl={ask} onClose={() => setAsk(null)} data-tq-voice-ask
      anchorOrigin={{ vertical: "top", horizontal: "center" }} transformOrigin={{ vertical: "bottom", horizontal: "center" }}
      slotProps={{ paper: { sx: { p: 1.75, maxWidth: 320, borderRadius: 2, mt: -0.75 } } }}>
      {voice?.choice !== "auto" ? <>      </> : voice?.choice !== "auto" ? <>
        <Typography sx={{ fontSize: 13.5, fontWeight: 600, color: INK }}>Built-in speech is unavailable here</Typography>
        <Typography sx={{ fontSize: 12.5, color: DIM, mt: 0.5, lineHeight: 1.5 }}>
          Open Windows / browser voice under {placeName("voice")} to check availability or choose another built-in service.
        </Typography>
      </> : <>
        <Typography sx={{ fontSize: 13.5, fontWeight: 600, color: INK }}>Set up voice to talk instead of type</Typography>
        <Typography sx={{ fontSize: 12.5, color: DIM, mt: 0.5, lineHeight: 1.5 }}>
          Pick a voice AI under {placeName("voice")}.
        </Typography>
      </>}
      {/* a Mac's own voice typing takes any box with the cursor in it - this window cannot call it, the owner can */}
      {/Mac/.test(navigator.platform || navigator.userAgent || "") && <Typography sx={{ fontSize: 12.5, color: DIM, mt: 0.75, lineHeight: 1.5 }}>
        Or use the Mac's own Dictation: click in the box and press the Dictation key (🎤), or Fn twice.
      </Typography>}
      <Box sx={{ display: "flex", gap: 1, mt: 1.5, flexWrap: "wrap" }}>
        <Button size="small" variant="contained" disableElevation sx={{ textTransform: "none" }}
          onClick={() => { setAsk(null); openAppLink(place("voice").href); }}>{voice?.choice !== "auto" ? "Voice settings" : "Set up voice AI"}</Button>
      </Box>
    </Popover>
  </>);
};

export const ChoiceRow = ({ icon, label, hint, tint = "var(--tq-inset, #eae4d8)", onClick, first, busy }) => (
  <Box onClick={busy ? undefined : onClick}
    sx={{ display: "flex", alignItems: "center", gap: 1.1, px: 1.25, py: 0.55, cursor: busy ? "default" : "pointer",
      borderTop: first ? "none" : `1px solid ${BORDER}`, transition: "background .12s",
      "&:hover": { bgcolor: busy ? "transparent" : "var(--tq-panel, #f4f1ec)" }, "&:hover .thubChoiceGo": { opacity: 1, transform: "none" } }}>
    <Box sx={{ width: 24, height: 24, borderRadius: 1.5, bgcolor: tint, flexShrink: 0,
      display: "flex", alignItems: "center", justifyContent: "center" }}>{icon}</Box>
    {/* one line per choice: the label, then its hint trailing in the same line (ellipsis on
        a narrow panel, the whole of it on hover) - eight two-line rows needed a scrollbar */}
    <Box sx={{ flex: 1, minWidth: 0, display: "flex", alignItems: "baseline", gap: 0.9 }} title={hint || undefined}>
      <Typography variant="body2" sx={{ color: INK, fontWeight: 600, lineHeight: 1.3, whiteSpace: "nowrap" }}>{label}</Typography>
      {hint && <Typography variant="caption" noWrap sx={{ color: FAINT, fontSize: 11, minWidth: 0 }}>{hint}</Typography>}
    </Box>
    {busy ? <CircularProgress size={13} />
      : <ChevronRightIcon className="thubChoiceGo" sx={{ fontSize: 16, color: FAINT, opacity: 0,
          transform: "translateX(-3px)", transition: "opacity .12s, transform .12s" }} />}
  </Box>
);

export const ChoiceList = ({ children }) => (
  <Box sx={{ bgcolor: PANEL, border: `1px solid ${BORDER}`, borderRadius: 2, overflow: "hidden" }}>{children}</Box>
);

export const AgentReport = ({ body, artifacts: all = [] }) => {
  // WHAT THE AGENT DID (the owner, 2026-10-09: "Just show the last message/summary and that's all"; then "the original summary
  // was much more in detail? what happened to that?"). The detailed account is the ANSWER the agent saved for the task
  // (session_artifacts.result - the seven items); a later session's last message is only that session's own news (the deploy),
  // so showing it alone dropped the answer. The answer in full, the newest session's own account in full under it, and what
  // it made.
  // With no saved answer: the session's last message, else its summary.
  const answer = all.find((a) => a.kind === "agent_result");             // newest first, as the API sends them
  // ...and what it MADE: pages it published, files a chat showed (the owner, 2026-10-09: "agent work ... should reflect what it
  // did. simple task and any related artifacts it creates. replies, actions should be on the close out tab")
  const pages = all.filter((a) => isPublished(a) || a.kind === "shown");
  // the session's last message rides at the END of the report (the agent's finish: AGENT REPORT ... LAST MESSAGE ...)
  const [report, last] = String(body || "").replace(/^(AGENT REPORT|HANDOVER NOTE)\n?/, "").trim().split(/\n+LAST MESSAGE\n/);
  const lead = (/^Summary:[ \t]*([\s\S]*?)(?=^(?:Triage|Determination|Actions|Found|Did|Next):|(?![\s\S]))/m.exec(report)?.[1] ?? report).trim();
  const [said, setSaid] = useState(answer?.url ? null : "");
  useEffect(() => {
    let live = true;
    // its '# TQ-0001 - <title>' heading is the task's title, not the answer
    if (answer?.url) api.get(answer.url, { responseType: "text", transformResponse: (x) => x })
      .then(({ data }) => live && setSaid(String(data || "").replace(/^# [\s\S]*?(\n\s*\n|$)/, "").trim())).catch(() => live && setSaid(""));
    else setSaid("");
    return () => { live = false; };
  }, [answer?.url]);
  if (said == null) return <CircularProgress size={12} />;
  const words = (said || last || lead || "").trim();
  // the newest session's own account, in full, under the answer it followed (the owner, 2026-10-09: "i want to see the full
  // output of the session summary") - its last message, else its summary
  const since = said ? (last || lead || "").trim() : "";
  if (!words && !pages.length) return null;
  return (
    <Box sx={{ width: "100%", bgcolor: PANEL, px: 1.35, py: 1.15 }}>
      {words && <Box sx={{ fontSize: 13, color: INK }}><Md text={words} /></Box>}
      {since && since !== said && (
        <Box sx={{ mt: 1.2, pt: 1, borderTop: `1px solid ${BORDER}` }}>
          <Typography sx={{ fontSize: 11.5, fontWeight: 600, color: DIM, mb: 0.4 }}>Latest session</Typography>
          <Box sx={{ fontSize: 13, color: INK }}><Md text={since} /></Box>
        </Box>
      )}
      {!!pages.length && <Box sx={{ mt: words ? 1 : 0 }}><PublishedPages pages={pages} deliver /></Box>}
    </Box>
  );
};

// ...and every task page opens on the LAST READ, re-read behind it: each page read /api/agents afresh, so its agent buttons drew as
// "nothing known yet" and flipped a beat later (the owner, 2026-10-26: "when you load task the buttons load then go gray then reload")
const agentsOf = (data) => ({
  agentsRead: true, codingReady: data.coding_ready ?? !!(data.brain_list || []).length,
  // ...and Developer mode (agents.developer_mode): off, every job is a general agent's and no coding door is drawn (the owner, 2026-11-02)
  devMode: data.developer_mode ?? false,      // ...and off until the server says so: no coding UI flashes while settings load (audit 2026-11-05)
  agents: (data.data || []).map((a) => a.Name),
  models: data.models || {},
  // which row is the coding agent's - found by its kind (codingAgent)
  kinds: Object.fromEntries((data.data || []).map((a) => [a.Name, a.Kind])),
  // ...and WHICH BRAIN each row runs on - every coding task's is the one coding agent (the owner, 2026-09-16).
  brains: data.brains || {}, brainList: data.brain_list || [], brainModels: data.brain_models || {},
  // the brains a NON-coding hand-off may choose: one per installed CLI, then the API connectors
  generalBrains: data.general_brains || [], generalRuns: data.general_runs || null,      // ...and what Auto starts one on (New's chooser)
  // ...and every AI a CODING task can run on - each CLI and each active AI card - with what a start naming none runs (resolve_brain)
  codingOptions: data.coding_options || [], codingPick: data.coding_pick || "",
});
// agentsRead: [] read is "no AI connected"; [] not yet read is nothing yet. codingReady: a coding agent can start (agents.coding_ready)
const AGENTS_UNREAD = { agents: [], models: {}, kinds: {}, brains: {}, brainList: [], brainModels: {}, generalBrains: [], generalRuns: null, codingOptions: [], codingPick: "", agentsRead: false, codingReady: false, devMode: false };
// ...and Developer mode as this browser last read it, from the first frame (devSeen.js): the Board tab stood out of the top bar on every load
// and came in a beat later
// ...ONE READ, SHARED (sharedRead.js): once a minute at most, not on every view that mounts (the owner, 2026-12-03: "opening a task is just
// loading a transcript"), and one for every view of a load's first frame - each had asked for itself before the first answer was back. A
// change still reads at once, once: when an AI card or setting moves (wrote.movesSetup)
const agentsRead = sharedRead(() => api.get("/api/agents").then(({ data }) => { const v = agentsOf(data); rememberDev(v.devMode); return v; }), 60000);
if (typeof window !== "undefined") window.addEventListener(SETUP_CHANGED, agentsRead.read);
export const useAgents = () => {
  const [v, setV] = useState(() => agentsRead.last() || { ...AGENTS_UNREAD, devMode: devSeen() });
  useEffect(() => agentsRead.hear(setV), []);
  return v;
};
// THE CODING AGENT IS FOUND BY ITS KIND, never by a name - and blank when there is none, so the server (which resolves the same way)
// chooses rather than this page naming one that is not there. A coding picker asks only which CLI runs it (the owner, 2026-09-14).
export const codingAgent = (agents = [], kinds = {}) => agents.find((a) => String(kinds[a] || "").toLowerCase() === "coding") || "";

// One row of model choices, wherever they are asked for. `info.models` carries the CLI's own
// [{id,label}] - Claude Code's catalog, codex's models_cache - so the menu reads the way that CLI's
// own /model does; `choices` is the flat id list older payloads still send.
export const ModelSelect = ({ info = {}, model, onModel, size = 30, whose = "tool", sx, menuProps, empty }) => {
  const rows = (info.models || []).filter((m) => m && m.id);
  const ids = rows.length ? rows.map((m) => m.id) : (info.choices || []);
  const labels = Object.fromEntries(rows.map((m) => [m.id, m.label || m.id]));
  // a model saved before its CLI changed hands is still what this run would use: show it, do not
  // silently fall back to the default and report a model nobody chose
  const list = model && !ids.includes(model) ? [model, ...ids] : ids;
  const fs = sx?.fontSize || 12.5;
  return (
    <Select size="small" displayEmpty value={model || ""} onChange={(e) => onModel(e.target.value)} MenuProps={menuProps} inputProps={{ "aria-label": "Model" }}
      sx={{ fontSize: 12.5, height: size, bgcolor: "var(--tq-panel, #fff)", minWidth: 150, ...sx }}>
      <MenuItem value="" sx={{ fontSize: fs }}>
        {empty || (info.default ? `default · ${info.default}` : `the ${whose}'s default model`)}
      </MenuItem>
      {list.map((m) => <MenuItem key={m} value={m} sx={{ fontSize: fs }}>{labels[m] || m}</MenuItem>)}
    </Select>
  );
};

export { NO_CODING_TOOL };            // one wording, beside the check that greys on it (capabilities.cannotStart)
export const NoCodingTool = () => (
  <Box data-tq-no-coding-tool="" sx={{ display: "flex", alignItems: "center", gap: 1, fontSize: 12.5, color: INK }}>
    <span>{NO_CODING_TOOL} -</span>
    <Button size="small" variant="outlined" onClick={() => openAppLink(place("ai_apps").href)}>Connect one</Button>
  </Box>);

// WHAT MATTERS FOR COMPUTER USE, in the brain menu itself (2026-10-25): four equal items gave no basis for the key choice. Only on a
// task that wants a browser, and only where it is not ordinary. Text in an existing control.
export const brainNote = (b, browser) => [b?.signed_out ? "not signed in" : "",
  browser ? (b?.browser === false ? "can't use the browser" : "") : ""]
  .filter(Boolean).map((t) => ` · ${t}`).join("");

export const AgentPicker = ({ models, model, onModel, size = 30,
                             coding = false, brains = [], brain = "", onBrain, brainModels = {},
                             generalBrains = [], brainsRead = false, codingReady = true, pick = "", onPick, browser = false }) => {
  // A coding picker chooses the BRAIN - which CLI or AI card runs the work; a hand-off chooses the brain and its model (2026-09-16).
  // A CODING TASK RUNS ON A CLI OR AN AI CARD (brainOptions.codingChoices): every one is listed, and blank shows what will run. A card
  // reaches the start as `pick`, so a picker whose caller sends none (onPick) offers the CLIs alone.
  const { codingOptions, codingPick } = useAgents();
  const code = codingChoices({ options: (codingOptions || []).filter((o) => onPick || o.kind === "cli"), brains, brain, pick, codingPick });
  const handOff = !coding && !!onPick;
  const selected = coding ? code.value : "";
  const onCard = coding && String(selected).startsWith("connector:");
  const card = onCard ? generalBrains.find((b) => b.pick === selected) || {} : {};
  const info = (coding ? (onCard ? { models: card.models, default: card.model } : brainModels[String(selected).slice(4)]) : models[selected]) || {};
  const chosenBrain = generalBrains.find((b) => b.pick === pick) || {};
  // NO CODING TOOL CHOSEN, SAID IN PLACE OF A BLANK PICKER (owner-approved, 2026-10-21): the picker drew an empty box and the start
  // found a tool on the computer by itself. The server refuses that start too (terminal.start_on_task).
  if (coding && brainsRead && !codingReady) return <NoCodingTool />;
  return (
    <>
      {/* ...each picker named for the Assistant (pageView.labelOf reads aria-label): unnamed, New's and the task's pickers were never on
          the view it was sent, and "use Claude Code for it" had nothing to pick (the audit of New, 2026-11-02) */}
      {coding && <Select size="small" value={selected || ""} inputProps={{ "aria-label": "Coding tool" }} data-tq-coding-brain=""
        onChange={(e) => { const c = codingChoice(e.target.value); onBrain?.(c.brain); onPick?.(c.pick); }}
        sx={{ fontSize: 12.5, height: size, bgcolor: "var(--tq-panel, #fff)", minWidth: 120 }}>
        {code.list.map((o) => (
          <MenuItem key={o.value} value={o.value} data-tq-coding-option={o.value} sx={{ fontSize: 12.5 }}>
            {o.label}{o.kind === "cli" && brainModels[o.key] && brainModels[o.key].installed === false ? " · not installed" : ""}
          </MenuItem>
        ))}
      </Select>}
      {handOff && (
        <Select size="small" displayEmpty value={pick || ""} inputProps={{ "aria-label": "Brain" }} onChange={(e) => { onPick(e.target.value); onModel(""); }}
          sx={{ fontSize: 12.5, height: size, bgcolor: "var(--tq-panel, #fff)", minWidth: 150 }}>
          <MenuItem value="" sx={{ fontSize: 12.5 }}>
            {!generalBrains.length ? "No AI connected" : browser ? "an AI that can use the browser" : "the brain it runs on"}
          </MenuItem>
          {generalBrains.map((b) => <MenuItem key={b.pick} value={b.pick} sx={{ fontSize: 12.5 }}>{b.label}{brainNote(b, browser)}</MenuItem>)}
        </Select>
      )}
      {/* "No AI connected" in the menu, and the button that connects one beside it (owner-approved, 2026-10-21) */}
      {handOff && brainsRead && !generalBrains.length && <ConnectAi variant="outlined" sx={{ height: size }} />}
      <ModelSelect size={size} model={model} onModel={onModel} whose={coding ? "tool" : "agent"}
        info={handOff ? { models: chosenBrain.models, default: chosenBrain.model } : info} />
    </>
  );
};

export const TASK_STATES = [
  { key: "needs_you", label: WORD.blocked, solid: ALERT, c: { bg: ALERT, fg: "#fffdfb", bd: ALERT } },
  { key: "working", label: WORD.working, solid: ROLES.working.solid, c: { bg: ROLES.working.tint, fg: ROLES.working.ink, bd: ROLES.working.bd } },
  { key: "queued", label: WORD.queued, solid: "#a09787", c: { bg: "var(--tq-inset, #eae4d8)", fg: "var(--tq-link, #55697a)", bd: "var(--tq-border, #d8cfbe)" } },
  { key: "done", label: WORD.closed, solid: "#47654a", c: { bg: "var(--tq-inset, #dfeade)", fg: "var(--tq-success, #47654a)", bd: "var(--tq-border, #c8d9c7)" } },
  { key: "dropped", label: WORD.dropped, solid: "#a09787", c: { bg: "var(--tq-inset, #e9e3d8)", fg: "var(--tq-muted, #6e685f)", bd: "var(--tq-border, #e1dcd5)" } },
];
const ST = Object.fromEntries(TASK_STATES.map((x) => [x.key, x]));
// A CLI that has printed nothing for this long is parked at its own prompt - the next move
// is yours, not its. Thinking agents print constantly; a question is silence.
export const IDLE_WAITING = 45;
// `waiting` is the server's verdict (the CLI's own screen, silence as fallback); older rows
// without it fall back to the clock here
export const isWaiting = (s) => (s?.waiting ?? (s?.idle >= IDLE_WAITING));
// How long a parked agent has been holding its question - "asked you 5m ago". The row already carries the session that stateOf()
// reads, so this costs nothing, and a question left for an hour should say so on the rail rather than only inside the task. The task
// list and the task page each typed this once (2026-10-18).
export const askedAgo = (t) => (t?.Session && isWaiting(t.Session) ? `asked you ${agoMins((Number(t.Session.idle) || 0) / 60)}` : "");
// THE SERVER'S STATE IS THE TASK'S STATE (taskstate.status, sent as `State` on every task row - T1-T9): its key, its word and its mark,
// the rail's and the header's own. `key` stays the bucket the list files it under - a closed task, the agent's or yours, is done; a
// continued one is live work again. The page never reads a state of its own from the session or the run (the list's "agent working" over a
// session that only waited, 2026-09-18; task 1536, 2026-12-02).
export const stateOf = (t) => {
  const s = t?.State, k = s?.key;
  if (!k) return t?.Status === "dropped" ? ST.dropped : t?.Status === "done" ? ST.done : ST.queued;
  if (k === "closed") return ST.done;
  if (k === "dropped") return ST.dropped;
  const c = ROLES[(taskStateMeta(k) || {}).role || "muted"];
  return { key: k === "agentdone" ? "done" : k, state: k, label: s.word, mark: s.mark, solid: c.solid, c: { bg: c.tint, fg: c.ink, bd: c.bd, mark: c.mark } };
};
export const StateChip = ({ task }) => {
  const st = stateOf(task);
  // the rail's mark leads the word, as it does on the rail (an hourglass waiting to start, a hand waiting on you)
  return <Chip size="small" label={st.label} icon={st.mark && st.mark !== "spinner" ? <StateGlyph mark={st.mark} size={13} /> : undefined}
    // (a small Chip makes its icon 18px in a chip of 19: the mark keeps its own size, with room above and below)
    sx={{ "& .MuiChip-icon": { color: st.c.mark || "inherit", fontSize: 13, ml: 0.75, mr: -0.5 }, bgcolor: st.c.bg, color: st.c.fg, border: `1px solid ${st.c.bd}`, height: 19, fontSize: 11, fontWeight: 600 }} />;
};

export const TaskStatusChip = ({ status }) => (
  <Chip size="small" label={String(status || "").replace(/_/g, " ")} sx={{ bgcolor: "transparent", border: `1px solid ${TASK_STATUS_COLORS[status] || "var(--tq-border-strong, #a9a294)"}55`,
    color: TASK_STATUS_COLORS[status] || "var(--tq-muted, #a9a294)", height: 19, fontSize: 11 }} />
);

const LC = {
  neutral: { bg: "var(--tq-panel, #f4f1ec)", fg: "var(--tq-link, #55697a)", bd: "var(--tq-border, #d8cfbe)" },
  working: { bg: "var(--tq-inset, #e3e6e1)", fg: "var(--tq-success, #526b55)", bd: "var(--tq-border, #cbd5c9)" },
  you: { bg: "var(--tq-inset, #e3eadf)", fg: "var(--tq-success, #3f5943)", bd: "var(--tq-border, #c4d2c0)" },          // on you is sage, the palette's (2026-10-06), not oxblood
  // theme.jsx has always called ALERT "the needs-you pill" and this wore the tint instead - the
  // same weight as four calmer phases, so the one state where work has STOPPED until the owner
  // answers read like the rest (the owner, 2026-09-11: "make the needs you a little redder").
  needsYou: { bg: "#5f7a5f", fg: "#fffdfb", bd: "#5f7a5f" },  // ...solid, as the On you pill is
  done: { bg: "var(--tq-inset, #dfeade)", fg: "var(--tq-success, #47654a)", bd: "var(--tq-border, #c8d9c7)" },
  reply: { bg: "var(--tq-tint-brass, #f1ead9)", fg: "var(--tq-warning, #765f38)", bd: "var(--tq-edge-brass, #ded0ad)" },
  bad: { bg: ROLES.bad.tint, fg: ROLES.bad.ink, bd: ROLES.bad.bd },
};

const lifecycleColor = (kind, phase) => {
  const value = String(phase || "");
  if (value === AGENT.waiting) return LC.needsYou;        // an agent blocked on you, and only that
  if (value === NOT_SENT) return LC.bad;                  // a refused send is a failure, never the green of ready
  if (value === READY || value === "approval needed" || value === "ready") return LC.you;
  if (value === AGENT.working || value === "in progress") return LC.working;
  if (value === "done" || value === "sent" || value === AGENT.saved || value === AGENT.finished) return LC.done;
  if (kind === "reply") return LC.reply;
  return LC.neutral;
};

// Always name the state machine. A naked "done" beside an active terminal was the original
// ambiguity: the task can be done while an agent is stopped and a reply is still unsent.
export const LifecycleChip = ({ kind, phase, compact = false, sx = {} }) => {
  const c = lifecycleColor(kind, phase);
  // ...unless the phase names it already: "agent · agent working" says it twice
  return <Chip size="small" label={String(phase || "").startsWith(kind) ? phase : `${kind} · ${phase}`}
    sx={{ bgcolor: c.bg, color: c.fg, border: `1px solid ${c.bd}`, height: compact ? 17 : 20,
      fontSize: compact ? 11 : 11.5, fontWeight: 500, "& .MuiChip-label": { px: compact ? 0.7 : 0.9 }, ...sx }} />;
};

// a stamp's age, said by the one rule (timeWords.ago, which reads every stamp in the server's zone)
export const timeAgo = (s) => (s ? ago(s) : "");

// Bodies arrive as HTML (email) or oddly-spaced stripped text - make them readable.
// A MAIL SYSTEM'S EXTERNAL-SENDER BANNER is not something anybody said (the owner, 2026-09-23: "this email ... template of all
// emails should be removed from everywhere") - and which text is one is the model's word, never a phrase list here (2026-10-28):
// triage names it (its verdict's `wrapper`) and the server leaves it out of ReadText, what every screen shows.
// the line Taskuary writes over a GitHub/Asana/monday item for TRIAGE ("[pull request by X - association: Y]") is
// evidence for the judge, never what they said - remote_assistant.PROVENANCE is the same rule for the phone
export const PROVENANCE = /^\s*\[(?:pull request|issue) by [^\]\n]*\]\s*|^\s*\[(?:Asana task|Monday item)[^\]\n]*\]\s*/i;
export const cleanText = (s) => keepAddresses(s).replace(PROVENANCE, "").replace(/<(style|script|head)[^>]*>[\s\S]*?<\/\1>/gi, " ")
  .replace(/<[^>]+>/g, " ").replace(/&nbsp;|&#\d+;|&\w+;/g, " ")
  .replace(/[^\S\n]+/g, " ").replace(/ ?\n ?/g, "\n").replace(/\n{3,}/g, "\n\n").trim();
// a mail's text with its addresses as links (mailLinks.js), each opened in a new tab - the system browser, from the desktop window - and
// `links`, the words its HTML put a link behind (message.Links)
export const LinkedText = ({ text, links }) => linkParts(text, links).map((p, i) => p.href
  ? <a key={i} href={p.href} target="_blank" rel="noopener noreferrer" style={{ color: "var(--tq-link, #55697a)", overflowWrap: "anywhere" }}>{p.text}</a>
  : <React.Fragment key={i}>{p.text}</React.Fragment>);

// Mail carries the whole thread quoted underneath the new text. Find where the new part
// ends so the panel can lead with what actually just arrived and fold the history away.
const QUOTE_MARKS = [
  /^\s*-{2,}\s*(original message|forwarded message)\s*-{2,}/im,
  /^\s*from:\s*\S.*$/im,
  /^\s*on .{5,140}\bwrote:\s*$/im,
  /^\s*_{5,}\s*$/m,
  /^\s*>{1,}\s?\S.*$/m,
];
export const splitQuoted = (text) => {
  const t = String(text || "");
  const at = QUOTE_MARKS.map((re) => t.search(re)).filter((i) => i > 0).sort((a, b) => a - b)[0];
  // a body that IS a forward (marker at the very top) stays whole - there's no "new" half
  // to lead with - and a stub of a quote (a truncated tail) isn't worth its own fold
  if (at == null || t.length - at < 40) return { latest: t, quoted: "" };
  return { latest: t.slice(0, at).trim(), quoted: t.slice(at).trim() };
};

// The time helpers live in dates.js, where each formatter is built once (2026-10-19); these are the names every screen imports.
export { asUtc, tzLabel, fmtTime12, tsMs, fmtDateTime, localDay, tzNow } from "./dates.js";
export const loadTz = (settings) => { setTz((settings.find((s) => s.Name === "timezone") || {}).Value || ""); };
api.get("/api/settings").then(({ data }) => loadTz(data.data || [])).catch(() => {});   // once per page load

// ── Stripe-style two-level navigation atoms (Settings/Docs/Connectors share these) ──
export const Crumb = ({ section, onBack, title }) => (
  <Box sx={{ mb: 2.5 }}>
    <Typography variant="caption" onClick={onBack}
      sx={{ color: "var(--tq-link, #55697a)", fontWeight: 600, cursor: "pointer", "&:hover": { textDecoration: "underline" } }}>
      {section}
    </Typography>
    <Typography sx={{ color: "var(--tq-text, #2b2a26)", fontWeight: 600, fontSize: 20, lineHeight: 1.2, mt: 0.25 }}>{title}</Typography>
  </Box>
);

/* The Docs/Settings shell, lifted out so every tab that has sections wears it: a sticky rail
   on the left, the open section beside it. Connectors and Reports were the last two opening on
   a full-width wall - the layout the rest of the app stopped using - so a search and a section
   list are here rather than copied twice more. `right` renders above the section content, for
   the actions a tab keeps on screen (Sync now, New report). */
export const SideRail = ({ title, note, items, value, onChange, q, setQ, placeholder, children }) => (
  <Box sx={{ display: "grid", gridTemplateColumns: { xs: "minmax(0, 1fr)", md: "236px minmax(0,1fr)" },
    gap: 3, alignItems: "start", maxWidth: 1320, mx: "auto" }}>
    <Box sx={{ position: { md: "sticky" }, top: { md: 62 } }}>
      <Typography sx={{ color: INK, fontWeight: 600, fontSize: 16, mb: 1.5 }}>{title}</Typography>
      {setQ && (
        <TextField fullWidth placeholder={placeholder} value={q} onChange={(e) => setQ(e.target.value)}
          sx={{ mb: 1.5, bgcolor: "var(--tq-panel, #fff)", borderRadius: 2 }}
          InputProps={{ startAdornment: <InputAdornment position="start"><SearchIcon sx={{ fontSize: 17, color: FAINT }} /></InputAdornment> }} />
      )}
      {items.map((it) => {
        if (it.section) return (
          <Typography key={`section-${it.section}`} variant="overline"
            sx={{ display: "block", color: ACCENT2, fontWeight: 600,
              fontSize: 11, px: 1.25, mt: it.first ? 0 : 1.6, mb: 0.3 }}>
            {it.section}
          </Typography>
        );
        const key = it.key ?? it, on = !q && value === key;
        return (
          <Box key={key} onClick={() => { setQ?.(""); onChange(key); }}
            sx={{ display: "flex", alignItems: "center", gap: 1, px: 1.25, height: 34, borderRadius: 1.75,
              cursor: "pointer", fontSize: 12.5, fontWeight: on ? 600 : 400,
              color: on ? "var(--tq-link, #41525f)" : DIM, bgcolor: on ? "var(--tq-inset, #eae4d8)" : "transparent",
              "&:hover": { bgcolor: on ? "var(--tq-inset, #eae4d8)" : "var(--tq-panel, #f4f1ec)" } }}>
            <Box sx={{ flex: 1, minWidth: 0, whiteSpace: "nowrap", overflow: "hidden", textOverflow: "ellipsis" }}>
              {it.label ?? it}
            </Box>
            {it.n != null && <Typography variant="caption" sx={{ color: FAINT, fontSize: 11 }}>{it.n}</Typography>}
          </Box>
        );
      })}
      {note && <Typography variant="caption" sx={{ color: FAINT, display: "block", pt: 2, px: 1.25, lineHeight: 1.6 }}>{note}</Typography>}
    </Box>
    <Box sx={{ minWidth: 0 }}>{children}</Box>
  </Box>
);

// `under`: a line under a tab's name, where each tab is a choice that needs saying (a system's two ways to connect, ConnectorsView.SystemWays)
export const UnderTabs = ({ tabs, value, onChange, under = null }) => (
  <Box role={under ? "tablist" : undefined} sx={{ display: "flex", gap: 2.5, borderBottom: "1px solid var(--tq-border, #e1dcd5)", mb: 2, flexWrap: "wrap" }}>
    {tabs.map((t) => (
      <Box key={t} onClick={() => onChange(t)} role={under ? "tab" : undefined} aria-selected={under ? value === t : undefined} data-tq-tab={t}
        sx={{ pb: 1, cursor: "pointer", fontSize: 13, fontWeight: 600, mb: "-1px", flexShrink: under ? 1 : 0, ...(under ? { flex: "1 1 220px", maxWidth: 360 } : {}),
          color: value === t ? "var(--tq-link, #55697a)" : DIM,
          borderBottom: `2px solid ${value === t ? "#55697a" : "transparent"}`,
          "&:hover": { color: "var(--tq-text, #2b2a26)" } }}>
        {t}
        {under?.[t] && <Box component="span" sx={{ display: "block", fontWeight: 400, fontSize: 12.5, color: DIM, mt: 0.25 }}>{under[t]}</Box>}
      </Box>
    ))}
  </Box>
);

// `foot` is a line UNDER the description that is not part of the card's click (an Install
// button there must not also open the card's form)
export const LandingCard = ({ icon, title, desc, onOpen, foot }) => (
  <Box onClick={onOpen} sx={{ display: "flex", gap: 1.5, cursor: "pointer", alignItems: "flex-start",
    "&:hover .thubPgTitle": { textDecoration: "underline" } }}>
    <Box sx={{ width: 38, height: 38, borderRadius: 2, bgcolor: "var(--tq-panel, #fff)", border: "1px solid var(--tq-border, #e1dcd5)",
      display: "flex", alignItems: "center", justifyContent: "center", flexShrink: 0,
      boxShadow: REST }}>
      {icon}
    </Box>
    <Box sx={{ minWidth: 0 }}>
      <Typography className="thubPgTitle" sx={{ color: "var(--tq-link, #55697a)", fontWeight: 600, fontSize: 14.5, lineHeight: 1.3 }}>{title}</Typography>
      <Typography variant="body2" sx={{ color: DIM, mt: 0.25 }}>{desc}</Typography>
      {foot && <Box onClick={(e) => e.stopPropagation()}>{foot}</Box>}
    </Box>
  </Box>
);

export const SectionLabel = ({ children, right }) => (
  <Box sx={{ display: "flex", alignItems: "center", justifyContent: "space-between", mb: 1, mt: 2 }}>
    <Typography variant="overline" sx={{ color: ACCENT2, fontWeight: 600, fontSize: 11 }}>{children}</Typography>
    {right}
  </Box>
);

// NOTHING HERE YET, SAID ONE WAY (2026-12-28): a short title over one quiet line, in the middle - a lone gray line, a dashed box and a line
// against the left edge had each said it their own way. `title` is what stands, the children what puts something here; with no title (a
// search that found nothing) it stays the one quiet line. `words`: the same as data, for a page that hands its line on - {title, line}, or a
// sentence alone
export const Empty = ({ words = null, title = words?.title || "", children = title ? words?.line : words }) => !title
  ? <Typography variant="body2" data-tq-empty="" sx={{ color: FAINT, py: 3, textAlign: "center", overflowWrap: "anywhere" }}>{children}</Typography>
  : (
    <Box data-tq-empty="" sx={{ px: 3, py: 5, textAlign: "center" }}>
      <Typography sx={{ fontSize: 14, fontWeight: 600, lineHeight: 1.4, color: INK, textWrap: "balance" }}>{title}</Typography>
      {!!children && <Typography sx={{ fontSize: 12.5, lineHeight: 1.6, color: DIM, mt: 0.5, mx: "auto", maxWidth: 440, textWrap: "balance" }}>{children}</Typography>}
    </Box>);

export const scoreBar = (v) => (
  <Tooltip title={v?.toFixed ? v.toFixed(2) : v}>
    <Box sx={{ width: 54, height: 4, bgcolor: PANEL2, border: "1px solid var(--tq-border, #e1dcd5)", borderRadius: 3, overflow: "hidden", display: "inline-block", mr: 1 }}>
      <Box sx={{ width: `${Math.min(100, (v || 0) * 100)}%`, height: "100%", bgcolor: "#55697a" }} />
    </Box>
  </Tooltip>
);

// Compact filter pill row used across views.
// Segmented control: one contained housing, obviously interactive; the active segment
// fills with its muted color pair {bg, fg, bd} (indigo default), the rest stay quiet.
// Screenshots on a prompt box, wherever there is one. A pty carries text only, so the image
// goes to disk when you send and the NOTE names the file - a coding CLI reads images from a
// path (Claude Code's Read does), which is how it gets to see what you pasted. Shared, because
// "paste a screenshot" that works in one prompt box and silently does nothing in the next is
// the bug: the Wall's queue had it, the New task dialog did not.
export const usePromptImages = () => {
  const [imgs, setImgs] = React.useState([]);
  const add = (files) => setImgs((s) => [...s, ...[...(files || [])].filter((f) => f && /^image\//.test(f.type))
    .map((f) => ({ id: Math.random().toString(36).slice(2), file: f, url: URL.createObjectURL(f) }))]);
  const onPaste = (e) => {
    const files = [...(e.clipboardData?.items || [])].filter((i) => i.kind === "file" && /^image\//.test(i.type)).map((i) => i.getAsFile()).filter(Boolean);
    if (!files.length) return;
    e.preventDefault(); add(files);
  };
  const drop = (id) => setImgs((s) => { const g = s.find((x) => x.id === id); if (g) URL.revokeObjectURL(g.url); return s.filter((x) => x.id !== id); });
  const clear = () => setImgs((s) => { s.forEach((x) => URL.revokeObjectURL(x.url)); return []; });
  // needs a task to hang them on, so this runs after the task exists; returns the sentence
  // that names the saved files, to be joined onto the prompt the agent is seeded with.
  const upload = async (taskId) => {
    const paths = [];
    for (const im of imgs) paths.push((await api.post(`/api/tasks/${taskId}/waitroom/image`, im.file, { headers: { "Content-Type": im.file.type } })).data.path);
    if (!paths.length) return "";
    return `${paths.length === 1 ? "Pasted image - open it with your image/Read tool:" : "Pasted images - open them with your image/Read tool:"} ${paths.map((x) => `"${x}"`).join(" ")}`;
  };
  return { imgs, add, onPaste, drop, clear, upload };
};

// The pasted screenshots, as a strip of thumbnails under the box they were pasted into.
export const PromptThumbs = ({ imgs, onDrop, h = 40, note = true }) => !imgs.length ? null : (
  <Box sx={{ display: "flex", gap: 0.75, flexWrap: "wrap", alignItems: "center", mt: 0.5 }}>
    {imgs.map((im) => (
      <Box key={im.id} sx={{ position: "relative" }}>
        <Box component="img" src={im.url} alt="" sx={{ height: h, borderRadius: 0.75, border: "1px solid var(--tq-edge-brass, #ddd2b9)", display: "block" }} />
        <Box component="button" type="button" onClick={() => onDrop(im.id)} aria-label="Remove this image" sx={{ position: "absolute", top: -5, right: -5, width: 14, height: 14, borderRadius: 99,
          bgcolor: "#6b5f45", color: "#fff", fontSize: 9, lineHeight: "14px", textAlign: "center", cursor: "pointer", border: 0, p: 0 }}>×</Box>
      </Box>
    ))}
    {note && <Typography variant="caption" sx={{ color: "var(--tq-secondary, #6b5f45)", fontSize: 11 }}>
      {imgs.length === 1 ? "goes with the prompt, as a file the agent opens" : `${imgs.length} images go with the prompt`}
    </Typography>}
  </Box>
);

// THE WAITING ROOM, as a box you can type into from anywhere a task shows. What you think of
// while the agent works goes in here and is typed into its session as one batch the moment it
// stops - never mid-turn, never on top of a question it is waiting on you to answer. The same
// box on the task page, on a Board card and in the Timeline's funnel bar, so the idea goes
// where you are instead of you going to find the room.
export const TellAgent = ({ taskId, taskRef, compact = false, onQueued }) => {
  const [wait, setWait] = React.useState({ data: [], state: null });
  const [text, setText] = React.useState("");
  const [flash, setFlash] = React.useState("");
  // a refusal is not a hint: in compact it was grey placeholder text in an empty box, read as the box's own suggestion
  const [fail, setFail] = React.useState("");
  const failed = (s) => { setFail(s); setTimeout(() => setFail(""), 8000); };
  const [many, setMany] = React.useState(false);      // paste a list: one prompt per line, queued in order
  const { imgs, onPaste, drop: dropImg, clear: dropImgs, upload: uploadImgs } = usePromptImages();
  const [showQ, setShowQ] = React.useState(false);    // Wall badge peeks at the queue, then folds itself away
  const peekTimer = React.useRef(null);
  const load = React.useCallback(async () => {
    if (!taskId) return;
    try { setWait((await api.get(`/api/tasks/${taskId}/waitroom`)).data); } catch { setWait({ data: [], state: null }); }
  }, [taskId]);
  React.useEffect(() => { load(); return onLive("task-changed", (ev) => { if (touches(ev, taskId)) load(); }); }, [load, taskId]);
  React.useEffect(() => () => clearTimeout(peekTimer.current), []);
  const lines = text.split("\n").map((l) => l.replace(/^\s*(?:[-*•]|\d+[.)])\s*/, "").trim()).filter(Boolean).length;
  const sending = React.useRef(false);
  const [busy, setBusy] = React.useState(false);
  const queue = async () => {
    if (sending.current || (!text.trim() && !imgs.length)) return;
    if (many && imgs.length) {
      failed("Switch to one note to send images with your text, or remove the images to queue a list.");
      return;
    }
    sending.current = true;
    setBusy(true);
    setFail("");
    try {
      const ref = await uploadImgs(taskId);
      const body = [text.trim(), ref].filter(Boolean).join(" ");
      const { data } = many
        ? await api.post(`/api/tasks/${taskId}/waitroom/bulk`, { text: body })
        : await api.post(`/api/tasks/${taskId}/waitroom`, { text: body });
      dropImgs(); setText(""); setMany(false);
      if (many) { setFlash(`${data.queued} prompts queued — they drip in one per stop`); setTimeout(() => setFlash(""), 5000); load(); onQueued?.(data); return; }
      setFlash(data.delivered ? (data.state === "restarted" ? "session reopened with it" : "typed in — the agent was parked") : data.state === "failed" ? `did not go in: ${data.why}` : "queued — goes in when the agent stops");
      setTimeout(() => setFlash(""), 4000);
      load(); onQueued?.(data);
    } catch (e) { failed(`Not sent - ${e?.response?.data?.detail || "Taskuary didn't answer"}. Your words are still in the box; try again.`); }
    finally { sending.current = false; setBusy(false); }
  };
  const pending = wait.data.filter((w) => !w.DeliveredAt);
  const peekQueue = () => {
    if (!pending.length) return;
    clearTimeout(peekTimer.current); setShowQ(true);
    peekTimer.current = setTimeout(() => setShowQ(false), 3000);
  };
  const stateLine = wait.state === "working" ? "agent is working — this waits for its next stop"
    : wait.state === "asking" ? "agent is asking you something — what you write here IS the answer, and goes in at once"
    : wait.state === "parked" ? "agent is parked — this goes straight in"
    : wait.state === "no_session" ? "no live session — this reopens one with your note as the ask" : "";
  // compact has no room for a header line, so the placeholder carries the state instead
  const straight = ["asking", "parked", "no_session"].includes(wait.state), verb = straight && !many ? "Send" : "Queue";
  const ph = many ? "One prompt per line — twenty is fine. Bullets and numbers are stripped; they drip in one per stop, in this order."
    : !compact ? "Anything you think of while it works — queued, typed in when it stops. Enter to queue, Shift+Enter for a new line. Paste a screenshot to send it along."
    : wait.state === "asking" ? "It is asking — answer here and it goes straight in"
    : wait.state === "parked" ? "Tell the agent — goes straight in. Enter to send, paste a screenshot to attach it"
    : wait.state === "no_session" ? "Tell the agent — reopens a session with this as the ask"
    : "Tell the agent — queued, typed in when it stops. Enter to send, paste a screenshot to attach it";
  const input = (
    <TextField fullWidth multiline minRows={many ? 6 : 1} maxRows={many ? 14 : (compact ? 1 : 5)} size="small" value={text}
      disabled={busy} placeholder={compact && flash ? flash : ph}
      onChange={(e) => setText(e.target.value)} onPaste={onPaste}
      onKeyDown={(e) => { if (!many && e.key === "Enter" && !e.shiftKey) { e.preventDefault(); queue(); } }}
      sx={{ bgcolor: "var(--tq-panel, #fffdfb)", "& .MuiInputBase-input": { fontSize: compact ? 11.5 : 12.5 },
        ...(compact ? { "& .MuiInputBase-root": { py: "3px", px: 1 } } : {}) }} />
  );
  const thumbs = <PromptThumbs imgs={imgs} onDrop={dropImg} h={compact ? 28 : 40} />;
  const queueRows = pending.map((w, i) => (
        <Box key={w.WId} sx={{ display: "flex", gap: 0.75, alignItems: "baseline" }}>
          <Typography variant="caption" sx={{ ...mono, color: "var(--tq-secondary, #6b5f45)", fontSize: 11, flexShrink: 0 }}>{i + 1}.</Typography>
          {/* the owner's own words, never the Assistant's version kept beside them (waitroom.parts, the owner 2026-11-04) */}
          <Typography variant="body2" noWrap={compact} title={ownWords(w.Note)}
            sx={{ fontSize: compact ? 11 : 11.5, flex: 1, minWidth: 0, whiteSpace: compact ? "nowrap" : "pre-wrap", color: INK }}>{ownWords(w.Note)}</Typography>
          <Typography variant="caption" onClick={async () => {
              try { await api.delete(`/api/tasks/${taskId}/waitroom/${w.WId}`); } catch { failed("Couldn't withdraw it - it may already have gone in."); }
              load(); }}
            sx={{ color: FAINT, cursor: "pointer", fontSize: 11, "&:hover": { color: "var(--tq-danger, #8a3646)" } }}>withdraw</Typography>
        </Box>
  ));
  // The full task page keeps the durable queue list open. The Wall gets the same list only as a
  // three-second overlay, so checking it never changes the terminal's geometry.
  const queued = !compact && pending.length > 0 && (
    <Box sx={{ mt: 0.5, display: "flex", flexDirection: "column", gap: 0.25 }}>
      {queueRows}
    </Box>
  );
  // Compact (the Wall): exactly one fixed-height row. The corner badge is the only queue-size
  // change; clicking it briefly overlays the list without moving or resizing the terminal.
  if (compact) {
    return (
      <Box sx={{ position: "relative", height: 40 }}>
        {fail && (
          <Box role="alert" sx={{ position: "absolute", zIndex: 6, left: 0, right: 0, bottom: "calc(100% + 4px)", bgcolor: "var(--tq-inset, #f3e7e9)",
            border: "1px solid #8a364655", borderRadius: 1.5, px: 1, py: 0.5 }}>
            <Typography variant="caption" sx={{ color: "var(--tq-danger, #8a3646)", fontSize: 11 }}>{fail}</Typography>
          </Box>
        )}
        {showQ && pending.length > 0 && (
          <Box sx={{ position: "absolute", zIndex: 5, left: 0, right: 0, bottom: "calc(100% + 4px)",
            maxHeight: 104, overflowY: "auto", display: "flex", flexDirection: "column", gap: 0.3,
            bgcolor: "var(--tq-panel, #fffdfb)", border: "1px solid var(--tq-edge-brass, #ddd2b9)", borderRadius: 1.5, p: 0.75,
            boxShadow: "0 5px 16px rgba(60,50,35,.14)" }}>
            {queueRows}
          </Box>
        )}
        <Box sx={{ height: 40, boxSizing: "border-box", overflow: "hidden", bgcolor: "var(--tq-tint-brass, #f1ead9)",
          border: "1px solid var(--tq-edge-brass, #ddd2b9)", borderRadius: 1.5, px: 0.75, py: 0.45 }}>
          <Box sx={{ height: "100%", display: "flex", alignItems: "center", gap: 0.5 }}>
          <Box title={pending.length ? `${plural(pending.length, "prompt")} waiting to go in — click to peek for 3 seconds; open the full task to withdraw them` : stateLine}
            onClick={peekQueue}
            sx={{ position: "relative", display: "flex", alignItems: "center", justifyContent: "center",
              width: 20, height: 24, color: "var(--tq-secondary, #6b5f45)", flexShrink: 0, userSelect: "none",
              cursor: pending.length ? "pointer" : "default" }}>
            <Typography sx={{ ...mono, fontSize: 11, fontWeight: 600, color: "inherit" }}>✎</Typography>
            {pending.length > 0 && (
              <Box sx={{ position: "absolute", top: -4, right: -5, minWidth: 14, height: 14, px: 0.3,
                display: "flex", alignItems: "center", justifyContent: "center", borderRadius: 99,
                bgcolor: "#6b5f45", color: "#fffdfb", border: "1px solid var(--tq-border, #f1ead9)",
                ...mono, fontSize: 8, fontWeight: 600, lineHeight: 1 }}>
                {pending.length > 99 ? "99+" : pending.length}
              </Box>
            )}
          </Box>
          {input}
          {imgs.length > 0 && (
            <Tooltip title={`${plural(imgs.length, "image")} attached — click to remove`}>
              <Box component="button" onClick={dropImgs}
                sx={{ ...mono, height: 24, px: 0.6, borderRadius: 1, border: "1px solid var(--tq-edge-brass, #ddd2b9)",
                  bgcolor: "var(--tq-panel, #fffdfb)", color: "var(--tq-secondary, #6b5f45)", cursor: "pointer", fontSize: 11, whiteSpace: "nowrap" }}>
                ▧ {imgs.length} ×
              </Box>
            </Tooltip>
          )}
          <MicButton size={15} sx={{ color: "var(--tq-secondary, #6b5f45)", p: 0.25 }} onText={(t) => setText((s) => (s.trim() ? `${s.trimEnd()} ${t}` : t))} />
          <Button size="small" variant="contained" disableElevation onClick={queue} disabled={busy || (!text.trim() && !imgs.length)}
            sx={{ color: "#fff", bgcolor: "#8a7a5c", "&:hover": { bgcolor: "#6b5f45" }, minWidth: 0, px: 1, py: 0.2, fontSize: 11, lineHeight: 1.4, whiteSpace: "nowrap" }}>{verb}</Button>
          </Box>
        </Box>
      </Box>
    );
  }
  return (
    <Box sx={{ bgcolor: "var(--tq-tint-brass, #f1ead9)", border: "1px solid var(--tq-edge-brass, #ddd2b9)", borderRadius: 2, p: 1.25 }}>
      <Box sx={{ display: "flex", alignItems: "center", gap: 0.75, mb: 0.5 }}>
        <Typography sx={{ ...label, color: "var(--tq-secondary, #6b5f45)" }}>
          ✎ Tell the agent{taskRef ? ` · ${taskRef}` : ""}{pending.length ? ` · ${pending.length} waiting to go in` : ""}
        </Typography>
        <Box sx={{ flex: 1 }} />
        {stateLine && <Typography variant="caption" sx={{ color: "var(--tq-secondary, #6b5f45)", fontSize: 11 }}>{stateLine}</Typography>}
        <Typography variant="caption" onClick={() => setMany((m) => !m)}
          sx={{ color: "var(--tq-secondary, #6b5f45)", fontSize: 11, cursor: "pointer", textDecoration: "underline", ml: 1 }}>
          {many ? "one note" : "paste a list"}
        </Typography>
      </Box>
      <Box sx={{ display: "flex", gap: 1 }}>
        {input}
        <MicButton sx={{ alignSelf: "flex-end", color: "var(--tq-secondary, #6b5f45)" }} onText={(t) => setText((s) => (s.trim() ? `${s.trimEnd()} ${t}` : t))} />
        <Button size="small" variant="contained" disableElevation onClick={queue} disabled={busy || (!text.trim() && !imgs.length)}
          sx={{ alignSelf: "flex-end", color: "#fff", bgcolor: "#8a7a5c", "&:hover": { bgcolor: "#6b5f45" }, whiteSpace: "nowrap" }}>
          {many ? `Queue ${lines || ""} prompt${lines === 1 ? "" : "s"}` : verb}</Button>
      </Box>
      {thumbs}
      {flash && <Typography variant="caption" sx={{ color: "var(--tq-success, #47654a)", display: "block", mt: 0.5 }}>{flash}</Typography>}
      {fail && <Typography variant="caption" role="alert" sx={{ color: "var(--tq-danger, #8a3646)", display: "block", mt: 0.5 }}>{fail}</Typography>}
      {queued}
      {wait.data.some((w) => w.DeliveredAt) && (
        <Typography variant="caption" sx={{ color: FAINT, display: "block", mt: 0.5 }}>
          {plural(wait.data.filter((w) => w.DeliveredAt).length, "earlier note")} already typed in.
        </Typography>
      )}
    </Box>
  );
};

/* ── Said and did: what the agent HOLDS, in the terminal's own colours ─────────────────────
   The Board pane used to show two raw trace lines - nobody read them. This is the same dark pane
   with lines a person checks: the tool in hand (agent · tool · file · seconds), the agent's own
   list with the current item lit, the files it has written hottest first. Fed by /api/runs/live
   -> session.work (taskuary/witness.py: Claude hooks, Codex rollout, git). A pane always says
   which rung it stands on: tool line -> last screen line -> files only. Red is spent on exactly
   one thing: a file written after the agent said done. ── */
const fileName = (p) => String(p || "").split(/[\\/]/).pop();
const secsAgo = (at) => (at ? durSince(at) : "");
const isHot = (at) => at && Date.now() - new Date(String(at).replace(" ", "T")) < 20000;
// up to `max` list lines: everything when it fits; otherwise the current item with what is around it
const todoWindow = (todos, max = 4) => {
  if (todos.length <= max) return { rows: todos, hidden: 0 };
  const i = Math.max(0, todos.findIndex((t) => t.status === "now"));
  const start = Math.max(0, Math.min(i - 1, todos.length - max));
  return { rows: todos.slice(start, start + max), hidden: todos.length - max, before: start };
};
const TERM_MARK = { done: "✓", now: "▸", todo: "○" };
const TERM_TONE = { done: CATPPUCCIN.faint, now: CATPPUCCIN.yellow, todo: CATPPUCCIN.faint };

// the one header line of the compact WorkLine (the pane has its own, paneHead)
const workHead = (work, who, waiting, asking, startedAt, promptPending = false, state = "", detail = "") => {
  if (promptPending) return { tone: CATPPUCCIN.yellow, mark: "▮", text: who,
    tool: "prompt sent · waiting for first response", t: startedAt ? secsAgo(startedAt) : "", blink: true };
  // the ONE sentence for the state (laneSays): a stall reads "stuck", never "asked you"; the request's words ride in the tool slot
  if (waiting) return { tone: CATPPUCCIN.yellow, mark: "⏸", text: says(state || (asking ? "asking" : "parked"), who), tool: String(detail || "").slice(0, 120), t: "" };
  // a tool that FAILED (the PostToolUseFailure hook) shows its failure where a running tool shows its name
  if (work?.tool?.name) return { tone: work.tool.error ? CATPPUCCIN.red : CATPPUCCIN.cyan, mark: work.tool.error ? "✗" : "▮", text: who,
    tool: `${work.tool.name} ${fileName(work.tool.target) || work.tool.target || ""}${work.tool.error ? ` — failed: ${work.tool.error}` : ""}`.trim(), t: secsAgo(work.tool.at), blink: !work.tool.error };
  if (work?.last_line) return { tone: CATPPUCCIN.cyan, mark: "▮", text: who, tool: `last line: ${work.last_line}`, t: startedAt ? secsAgo(startedAt) : "", blink: true, muted: true };
  return { tone: CATPPUCCIN.cyan, mark: "▮", text: `${who} working`, tool: "", t: startedAt ? secsAgo(startedAt) : "", blink: true };
};

// WHAT THE AGENT IS DOING NOW, or what it asks: its card says who it is and for how long, and its column that it works or waits - so a line that would only
// say that again is not drawn (2026-12-27)
const paneHead = (run, who, waiting) => {
  const tool = run?.work?.tool, ask = String(run?.request?.text || "").replace(/\s+/g, " ").trim(), sub = run?.state || (run?.asking ? "asking" : "parked");
  if (run?.promptPending) return { text: "Prompt sent, waiting for its first words", live: true };
  if (waiting) return sub === "parked" && !ask ? null : { text: says(sub, who), code: ask.slice(0, 160), you: true };
  if (tool?.name) return { code: `${tool.name} ${fileName(tool.target) || tool.target || ""}`.trim(), bad: tool.error ? `failed: ${tool.error}` : "", t: secsAgo(tool.at), live: !tool.error };
  return run?.work?.last_line ? { said: run.work.last_line, live: true } : null;
};

// ...in the board's own paper and colours: a near-black slab in every card was the loudest thing on the page (2026-12-28). The code face is for code alone
const oneLine = { whiteSpace: "nowrap", overflow: "hidden", textOverflow: "ellipsis", minWidth: 0 };
export const paneSx = { mt: 0.75, bgcolor: `color-mix(in srgb, ${INK} 5%, transparent)`,
  borderRadius: 1.25, px: 1, py: 0.7, fontSize: 11, lineHeight: 1.6, color: DIM };
export const WorkPane = ({ run }) => {
  // the CLI it runs, not the profile's nickname: a profile called codex that runs claude is claude here
  const work = run?.work || {}, who = shownAgent(run);
  const waiting = run?.kind === "session" && (run.asking || isWaiting(run));
  const h = paneHead(run, who, waiting);
  const todos = work.todos || [];
  const files = (work.files?.length ? work.files : (run?.files || []).map((p) => ({ path: p, n: 0 }))).slice(0, 4);
  const more = Math.max(0, (work.files?.length || run?.files?.length || 0) - files.length);
  const { rows, hidden, before } = todoWindow(todos);
  const flag = (work.flags || []).find((f) => f.level === "check");
  const fin = !!work.done_at && !work.tool;
  if (!h && !todos.length && !files.length && !flag) return null;
  return (
    <Box data-tq-work-pane="" sx={paneSx}>
      {h && <Box sx={{ display: "flex", alignItems: "center", gap: 0.7 }}>
        {h.live && <Box component="span" sx={{ width: 6, height: 6, borderRadius: "50%", flexShrink: 0, bgcolor: ROLES.working.mark, ...breathe }} />}
        {h.text && <Box component="span" sx={{ fontWeight: 600, color: h.you ? ROLES.you.ink : INK }}>{h.text}</Box>}
        {!h.you && h.code && <Box component="span" sx={{ ...mono, ...oneLine, color: h.bad ? ROLES.bad.ink : ROLES.working.ink, fontWeight: 600 }}>{h.code}</Box>}
        {h.said && <Box component="span" sx={oneLine}>{h.said}</Box>}
        <Box sx={{ flex: 1 }} />
        {h.t && <Box component="span" sx={{ color: FAINT, flexShrink: 0 }}>{h.t}</Box>}
      </Box>}
      {h?.you && h.code && <Box sx={{ ...mono, color: INK, lineHeight: 1.45, overflowWrap: "anywhere", display: "-webkit-box", WebkitLineClamp: 2, WebkitBoxOrient: "vertical", overflow: "hidden" }}>{h.code}</Box>}
      {h?.bad && <Box sx={{ color: ROLES.bad.ink, lineHeight: 1.45 }}>{h.bad}</Box>}
      {!!todos.length && (
        <Box sx={{ mt: h ? 0.4 : 0 }}>
          {fin ? (
            <Box sx={{ color: ROLES.done.ink }}>✓ {work.n_done} of {work.n_todos} done{work.said ? <Box component="span" sx={{ color: FAINT }}> · {work.said.slice(0, 60)}</Box> : null}</Box>
          ) : (
            <>
              {before > 0 && <Box sx={{ color: FAINT }}>✓ {before} done</Box>}
              {rows.map((t, i) => (
                <Box key={i} sx={{ display: "grid", gridTemplateColumns: "12px 1fr auto", gap: "0 6px", color: t.status === "now" ? INK : FAINT, fontWeight: t.status === "now" ? 600 : 400 }}>
                  <Box component="span" sx={{ textAlign: "center", color: t.status === "todo" ? FAINT : t.status === "done" ? ROLES.done.mark : ROLES.working.mark }}>{TERM_MARK[t.status] || "○"}</Box>
                  <Box component="span" sx={oneLine}>{t.text}</Box>
                  <Box component="span" sx={{ color: FAINT, fontWeight: 400 }}>{t.status === "now" ? `${work.n_done + 1} of ${work.n_todos}` : ""}</Box>
                </Box>
              ))}
              {hidden - (before || 0) > 0 && <Box sx={{ color: FAINT }}>+{hidden - (before || 0)} more</Box>}
            </>
          )}
        </Box>
      )}
      {!!files.length && (
        <Box sx={{ mt: h || todos.length ? 0.6 : 0, display: "flex", flexWrap: "wrap", gap: "4px", alignItems: "center" }}>
          {files.map((f) => (
            <Tooltip key={f.path} title={`${f.path}${f.n > 0 ? ` - changed ${f.n === 1 ? "once" : `${f.n} times`}` : ""}`} arrow>
              <Box component="span" sx={{ ...mono, ...oneLine, maxWidth: "100%", px: 0.7, borderRadius: 0.9, lineHeight: "18px", bgcolor: "var(--tq-panel, #fffdfb)", border: `1px solid ${BORDER}`,
                color: f.late ? ROLES.info.ink : isHot(f.last) ? ROLES.working.ink : DIM }}>
                {fileName(f.path)}
              </Box>
            </Tooltip>
          ))}
          {more > 0 && <Box component="span" sx={{ color: FAINT }}>+{more}</Box>}
        </Box>
      )}
      {flag && <Box sx={{ color: ROLES.bad.ink, lineHeight: 1.45, mt: 0.35 }}>✗ {flag.text}</Box>}
    </Box>
  );
};

// one line, for a header: ● agent · Edit server.py · 4s  |  ● agent · last line: "…"
export const WorkLine = ({ work, who = "agent", waiting = false, asking = false, startedAt, promptPending = false, state = "", detail = "" }) => {
  const h = workHead(work, who, waiting, asking, startedAt, promptPending, state, detail);
  if (!h.tool && !waiting) return null;
  return (
    <Box sx={{ display: "inline-flex", alignItems: "center", gap: 0.6, minWidth: 0, maxWidth: "100%", ...mono, fontSize: 11 }}>
      <Box component="span" sx={{ width: 6, height: 6, borderRadius: "50%", flexShrink: 0, bgcolor: waiting ? ROLES.you.solid : ROLES.working.solid,
        ...(waiting ? {} : breathe) }} />
      <Box component="span" sx={{ fontWeight: 600, color: waiting ? ROLES.you.ink : INK, whiteSpace: "nowrap" }}>{waiting ? h.text : who}</Box>
      {h.tool && <Box component="span" noWrap sx={{ px: 0.6, borderRadius: 0.75, overflow: "hidden", textOverflow: "ellipsis", whiteSpace: "nowrap", minWidth: 0,
        bgcolor: h.muted ? ROLES.muted.tint : ROLES.working.tint, color: h.muted ? ROLES.muted.ink : ROLES.working.ink }}>{h.tool}</Box>}
      {h.t && <Box component="span" sx={{ color: FAINT, flexShrink: 0 }}>{h.t}</Box>}
    </Box>
  );
};

export const FilterPills = ({ options, value, onChange }) => (
  // A segmented control reads as one control only in one row, so it never wraps - which on a
  // phone dragged the whole page sideways. It scrolls inside itself instead, with the scrollbar
  // hidden: the pills are the affordance.
  <Box sx={{ display: "inline-flex", alignItems: "center", gap: 0.25, p: 0.4, height: 34, boxSizing: "border-box",
    bgcolor: "var(--tq-inset, #e9e3d8)", maxWidth: "100%",
    overflowX: "auto", scrollbarWidth: "none", "&::-webkit-scrollbar": { display: "none" },
    border: "1px solid var(--tq-border, #e1dcd5)", borderRadius: 2.5 }}>
    {options.map((o) => {
      const key = o.key ?? o, on = value === key;
      const c = o.c || { bg: "var(--tq-inset, #eae4d8)", fg: "var(--tq-link, #55697a)", bd: "var(--tq-border, #d8cfbe)" };
      return (
        <Box key={key} onClick={() => onChange(key)}
          sx={{ px: 1.25, py: 0.45, borderRadius: 1.75, cursor: "pointer", fontSize: 11.5,
            display: "inline-flex", alignItems: "center", gap: 0.55,
            fontWeight: on ? 700 : 500, lineHeight: 1.4, userSelect: "none", whiteSpace: "nowrap",
            bgcolor: on ? c.bg : "transparent", color: on ? c.fg : DIM,
            border: `1px solid ${on ? c.bd : "transparent"}`,
            boxShadow: on ? PICKED : "none",
            transition: "all .15s", "&:hover": on ? {} : { bgcolor: "var(--tq-inset, #eae5dd)", color: "var(--tq-text, #2b2a26)" } }}>
          {o.label ?? (o || "all")}
          {/* the count is a BADGE, not the last word of the label - glued on with a space,
              "needs you 2" reads as one phrase and the number disappears into the name */}
          {o.n != null && (
            <Box component="span" sx={{ px: 0.55, py: 0.05, borderRadius: 99, fontSize: 11, fontWeight: 600,
              fontVariantNumeric: "tabular-nums", lineHeight: 1.5,
              bgcolor: on ? "rgb(var(--tq-panel-rgb, 255 255 255) / .7)" : "var(--tq-inset, #e6e2da)", color: on ? c.fg : "var(--tq-muted, #6e685f)" }}>{o.n}</Box>
          )}
        </Box>
      );
    })}
  </Box>
);

// ── PICKING A PERSON ────────────────────────────────────────────────────────────────────
// Everyone Taskuary has seen (/api/people), searched by name OR address, with the option row
// laid out so it survives a long name beside a long address. It used to be a bare Autocomplete
// whose <li> had no width control at all, so "Paula Vance, CPA · PVance@vendor.example" wrapped over
// the row beneath it and the list read as broken (owner, 2026-09-02). One component now, because
// there is no reason for looping someone in and handing work over to disagree about how a person
// is chosen.
//
// freeSolo on purpose: the right recipient is often somebody who has never written to you.
// ...one read shared by every picker drawn within a minute (contacts.js)
export const useContacts = () => {
  const [people, setPeople] = useState([]);
  useEffect(() => { let on = true; readContacts((u) => api.get(u)).then((p) => { if (on) setPeople(p); }).catch(() => {}); return () => { on = false; }; }, []);
  return people;
};

// ...and the server's search as you type: company, domain, a fragment of a name, the model's pick when nothing plain fits (peopleSearch.js)
export const usePeopleSearch = (q, channel = "email") => {
  const [found, setFound] = useState({ q: "", rows: [], ai: false });
  useEffect(() => runSearch((u, o) => api.get(u, o), q, channel, setFound), [q, channel]);
  return found;
};

// `channel`: a chat's picker offers that channel's chats (their handle is what goes); the address book is email's alone
export const ContactPicker = ({ value, onChange, onPick, placeholder = "name or email address",
                               people, autoFocus, size = "small", sx, onKeyDown, disabled = false, clearOnPick, channel = "email" }) => {
  const rows = String(channel || "email").toLowerCase() === "email" ? people || [] : [];
  const found = usePeopleSearch(value, channel);
  const q = String(value || "").trim().toLowerCase();
  // search the NAME as well as the address: nobody remembers how a colleague's mailbox is spelled
  const local = rows.filter((p) => p.Email && (!q || `${p.Name || ""} ${p.Email}`.toLowerCase().includes(q)))
    .slice(0, 50).map((p) => ({ to: p.Email, name: p.Name || "" }));
  const opts = withFound(local, found, value).slice(0, 50);
  const of = (o) => opts.find((x) => x.to === o) || {};
  return (
    <Autocomplete freeSolo autoHighlight disabled={disabled} size={size} sx={sx}
      options={opts.map((o) => o.to)}
      inputValue={value ?? ""}
      onInputChange={(_e, v) => onChange?.(v || "")}
      onChange={(_e, v) => { if (v) { onPick?.(String(v)); if (clearOnPick) onChange?.(""); } }}
      getOptionLabel={(o) => String(o)}
      filterOptions={(x) => x}
      renderOption={(props, o) => {
        const p = of(o), line = personLine(p);
        return (
          <li {...props} key={o} data-tq-person={o} style={{ display: "block", padding: "4px 10px", minWidth: 0 }}>
            {p.name && (
              <div style={{ fontSize: 12.5, color: INK, fontWeight: 600, overflow: "hidden",
                textOverflow: "ellipsis", whiteSpace: "nowrap" }}>{p.name}</div>
            )}
            <div style={{ fontSize: 11.5, color: FAINT, overflow: "hidden",
              textOverflow: "ellipsis", whiteSpace: "nowrap" }}>{line ? `${line} · ${o}` : o}</div>
          </li>
        );
      }}
      renderInput={(params) => (
        <TextField {...params} autoFocus={autoFocus} placeholder={placeholder} onKeyDown={onKeyDown}
          inputProps={{ ...params.inputProps, style: { ...(params.inputProps || {}).style, fontSize: 12.5 } }} />
      )} />
  );
};

// Who else gets this answer. Held by the caller and passed on the send, never stored: the copy
// list you can SEE is the one that goes, and a reloaded page starts empty rather than quietly
// copying somebody you added an hour ago (verdicts.decide).
// WHO AN EMAIL DRAFT GOES TO, corrected at the card: the TO line was text, so a wrong name or one with no address ("Devorah
// Cohn ?") could only be dropped (the owner, 2026-10-06: "i should be able to edit the email address"). Saves on pick.
// ...the line wears the sender's name ("Erin Blake <erin@…>", replyDelivery.deliveryTo); the box and the save carry the addresses alone -
// saved back as it stood, the name went into the envelope as the address
// ...and an email with NO address asks for one (`needs`, replyDelivery.needsAddress): the box open and focused, never a name in To
// ...AN ADDRESS BREAKS WHERE A READER WOULD BREAK IT (the design judge, 2026-12-12: at phone width "ray.colton@northwind.exa|mple", a lone ">"
// on a line): after its "@" and before each dot of its domain - mid-word only where even its domain is wider than the card
const breakable = (s) => String(s).split(/(@[^\s,>]*)/).map((p, i) => (p.startsWith("@")
  ? <React.Fragment key={i}>@<wbr />{p.slice(1).split(".").map((d, j) => <React.Fragment key={j}>{j ? <><wbr />.</> : null}{d}</React.Fragment>)}</React.Fragment> : p));
// ...ONE PERSON A LINE (docs/card-design-d: a ticket's stub): "Name <address>" read as its name over its address - an address alone named as
// the address book names it - every one whole, never cut. `tail`: a press beside the person (Remove)
export const personsOf = (to, book = []) => addressLines(to).map((s) => {
  const m = s.match(/^([\s\S]*)<([^<>]+)>$/), addr = (m ? m[2] : s).trim();
  const name = (m && m[1].trim().replace(/^"([\s\S]*)"$/, "$1").replace(/\\"/g, '"')) || book.find((x) => String(x.Email || "").toLowerCase() === addr.toLowerCase())?.Name || "";
  return { name: name && name.toLowerCase() !== addr.toLowerCase() ? name : "", addr }; });
// ...EACH ON ONE LINE (the owner, 2026-12-14: a long display name broke in the stub, its last word alone on a line): a name or an address too long
// for the stub is cut with an ellipsis, the whole of it on hover - never wrapped, never broken after its "@". Its Remove beside it, on its line's middle
function Line({ cls, text, dim, tail }) {
  const ref = useRef(null);
  const [clipped, setClipped] = useState(false);
  useLayoutEffect(() => {
    const el = ref.current;
    const measure = () => setClipped(el.scrollWidth > el.clientWidth);
    measure();
    if (!window.ResizeObserver) return;
    const observer = new ResizeObserver(measure);
    observer.observe(el);
    return () => observer.disconnect();
  }, [text]);
  return <span className={cls} style={dim ? { color: DIM } : undefined}>
    <Tooltip title={text} disableInteractive disableTouchListener={!clipped} enterTouchDelay={0} placement="bottom" describeChild>
      <span ref={ref} className="tq-tk-clip" tabIndex={clipped ? 0 : undefined}>{text}</span>
    </Tooltip>{tail}
  </span>;
}
export const Person = ({ p, dim = false, tail = null }) => <Box data-tq-person-line="" className="tq-tk-person">
  {p.name && <Line cls="tq-tk-name" text={p.name} dim={dim} tail={!p.addr ? tail : null} />}
  {p.addr && <Line cls={p.name ? "tq-tk-addr" : "tq-tk-name"} text={p.addr} dim={dim && !p.name} tail={tail} />}</Box>;
// ...a stub's label over its value, and the small presses of its row at the label's far end (Change, Add, Cc)
export const StubLabel = ({ children, end = null }) => <Box className="tq-tk-label-row"><span className="tq-tk-label">{children}</span>{end}</Box>;
const STUB_LINK = (disabled) => ({ ...FOCUS_RING, fontSize: 11.5, fontWeight: 600, whiteSpace: "nowrap", display: "inline-block",
  ...(disabled ? { visibility: "hidden" } : { color: "var(--tq-link, #55697a)", cursor: "pointer", "&:hover": { textDecoration: "underline" } }) });   // ...once it went, kept unseen in place: no press left standing
// Hold approval while any recipient field is open, including during the To save.
function useRecipientEdit(editors, name, open) {
  useLayoutEffect(() => {
    if (!editors || !open) return;
    editors((prev) => ({ ...prev, [name]: true }));
    return () => editors((prev) => ({ ...prev, [name]: false }));
  }, [editors, name, open]);
}

function RecipientActions({ label, apply, cancel, saving = false }) {
  return <Box sx={{ display: "flex", gap: 1, mt: 0.5 }}>
    <Button size="small" disabled={saving} onClick={apply}>{saving ? "Saving…" : label}</Button>
    <Button size="small" disabled={saving} onClick={cancel}>Cancel</Button>
  </Box>;
}

export const ToRow = ({ editors, to, onSave, disabled, needs = false, who = "", stacked = false, trail = null }) => {
  const [open, setOpen] = useState(needs && !disabled);
  useEffect(() => { if (needs && !disabled) setOpen(true); }, [needs, disabled]);
  const [text, setText] = useState("");
  const [err, setErr] = useState("");
  const people = useContacts();
  const [saving, setSaving] = useState(false);
  useRecipientEdit(editors, "To", open && !disabled);
  const cancel = () => { if (!saving) { setOpen(false); setErr(""); } };
  const save = async (a) => {
    if (saving) return;
    const v = bareAddresses(a);
    if (!v.length || !v.every(validEmail)) { setErr("Choose a contact or enter a valid email address."); return; }
    setSaving(true);
    try { await onSave(v); setText(""); setErr(""); setOpen(false); }
    catch (e) { setErr(e?.response?.data?.detail || "could not change who it goes to"); }
    finally { setSaving(false); }
  };
  // ...IN A TICKET'S STUB (docs/card-design-d): its label over its people, one a line - Change and the Cc / Bcc adds at the label's end, greyed
  // in place once it went, so the stub keeps its size
  if (stacked) return (
    <Box data-tq-to-line="" className="tq-tk-fact">
      <StubLabel end={<Box sx={{ display: "flex", gap: 1, alignItems: "baseline" }}>{trail}{!needs && !open && <Typography component="span"
        {...(disabled ? { "aria-hidden": "true" } : pressable(() => { setText(bareAddresses(to).join(", ")); setOpen(true); }))} data-tq-to-change sx={STUB_LINK(disabled)}>Change</Typography>}</Box>}>To</StubLabel>
      {open ? <><ContactPicker disabled={saving} people={people} value={text} onChange={setText} onPick={save} autoFocus placeholder="name or email address" sx={{ width: "100%" }}
          onKeyDown={(e) => { if (e.key === "Escape") cancel(); }} />
          <RecipientActions label="Apply" saving={saving} apply={() => save(text)} cancel={cancel} /></>
        : needs ? <Typography {...(disabled ? {} : pressable(() => { setText(""); setOpen(true); }))} data-tq-to-change
          sx={{ ...FOCUS_RING, fontSize: 13, color: "var(--tq-warning, #6b4a1f)", fontWeight: 600, cursor: disabled ? "default" : "pointer" }}>needs an email address</Typography>
        : to ? personsOf(to, people).map((p, i) => <Person key={i + ":" + p.addr} p={p} dim={disabled} />) : <span className="tq-tk-name">nobody yet</span>}
      {!!err && <Typography variant="caption" sx={{ color: "var(--tq-danger, #6b2733)" }}>{err}</Typography>}
      {needs && !err && open && <Typography variant="caption" data-tq-to-needed="" sx={{ color: "var(--tq-warning, #6b4a1f)" }}>
        needs an email address - {who ? `none found for ${who}` : "none found"}; Send waits for one</Typography>}
    </Box>);
  return (
    // ...ITS ADDRESSES WHOLE, CHANGE BESIDE THEM (the design judge, 2026-12-11: at phone width Change fell to a line of its own under the address;
    // cut with "…", a second recipient was hidden - an email card never hides who it goes to): the addresses wrap in their own column
    <Box sx={{ display: "flex", alignItems: open ? "center" : "baseline", gap: 0.8, mb: 0.75, flexWrap: open || needs || err ? "wrap" : "nowrap", minWidth: 0 }}>
      <Typography className="tq-head-col" sx={{ ...label, flexShrink: 0 }}>To</Typography>
      {open ? (
        <ContactPicker people={people} value={text} onChange={setText} onPick={save} autoFocus
          placeholder="name or email address" sx={{ width: 300 }}
          onKeyDown={(e) => { if (e.key === "Enter") { e.preventDefault(); save(text); }
                              if (e.key === "Escape") { setOpen(false); setErr(""); } }} />
      ) : needs ? (
        <Typography {...(disabled ? {} : pressable(() => { setText(""); setOpen(true); }))} variant="body2" data-tq-to-change
          sx={{ ...FOCUS_RING, color: "var(--tq-warning, #6b4a1f)", fontWeight: 600, cursor: disabled ? "default" : "pointer" }}>needs an email address</Typography>
      ) : (
        // ...ONE ADDRESS A LINE, STACKED UNDER ITS LABEL (the owner, 2026-12-12: "email addresses list are still horizontal and not vertical no?"):
        // each whole on its own line, as a mail client lists them; Change follows the last. Once it went Change keeps its room, unseen - a settled
        // card shows no press (the owner, 2026-12-12: "don't have extra buttons after"), and its lines do not move
        <Box data-tq-to-list="" sx={{ minWidth: 0, flex: "0 1 auto" }}>
          {(to ? addressLines(to) : ["nobody yet"]).map((a, i, all) => <Box key={`${i}:${a}`} data-tq-address="" sx={{ minWidth: 0, lineHeight: 1.5 }}>
            <Typography variant="body2" component="span" sx={{ color: disabled ? DIM : INK, fontWeight: 600, overflowWrap: "anywhere", mr: 0.75 }}>{breakable(a)}</Typography>
            {/* ...opened on the address it has: "change" emptied To while the footer still named the old one (the UI audit, 2026-10-21) */}
            {i === all.length - 1 && <Typography {...(disabled ? { "aria-hidden": "true" } : pressable(() => { setText(bareAddresses(to).join(", ")); setOpen(true); }))} data-tq-to-change
              sx={{ ...FOCUS_RING, fontSize: 11.5, fontWeight: 600, flexShrink: 0, whiteSpace: "nowrap", ...(disabled ? { visibility: "hidden" }
                : { color: "var(--tq-link, #55697a)", cursor: "pointer", "&:hover": { textDecoration: "underline" } }), display: "inline-block" }}>Change</Typography>}</Box>)}
        </Box>
      )}
      {!!err && <Typography variant="caption" sx={{ color: "var(--tq-danger, #6b2733)" }}>{err}</Typography>}
      {needs && !err && open && <Typography variant="caption" data-tq-to-needed="" sx={{ color: "var(--tq-warning, #6b4a1f)" }}>
        needs an email address - {who ? `none found for ${who}` : "none found"}; Send waits for one</Typography>}
    </Box>
  );
};

// ...ONE ROW FOR CC AND BCC (the owner, 2026-11-08: "share code as much as possible with to/cc/bcc"): `label` names it, BCC the same row
// ...`disabled`: once it went - the same row, its people and its presses greyed (a settled card keeps every option: drawn another way, it moved the card)
export const CcRow = ({ editors, cc, setCc, channel, label: name = "Cc", autoOpen = false, onClose, disabled = false, stacked = false }) => {
  // `autoOpen`: opened from the To line's Cc / Bcc, its box ready; `onClose`: left empty, the row folds back to that link
  const [open, setOpen] = useState(!!autoOpen);
  useRecipientEdit(editors, name, open && !disabled);
  const cancel = () => { setOpen(false); setText(""); setErr(""); if (!cc?.length) onClose?.(); };
  const [text, setText] = useState("");
  const [err, setErr] = useState("");
  const people = useContacts();
  if (String(channel || "").toLowerCase() !== "email") return null;   // a chat has members, not recipients
  // ...a name nobody matched is said, as To says it (the overnight walk, 2026-10-27: Enter on "gail" did nothing and said nothing)
  const entries = addressLines(cc);
  const add = (a) => {
    const next = addressLines(a, true);
    if (!next.length || !bareAddresses(next).every(validEmail)) { setErr("Choose a contact or enter a valid email address."); return; }
    const added = new Set(next.map(x => x.toLowerCase()));
    setCc([...entries.filter(x => !added.has(x.toLowerCase())), ...next]);
    setText(""); setErr(""); setOpen(false);
  };
  const drop = (a) => { const left = entries.filter((x) => x !== a); setCc(left); if (!left.length && !open) onClose?.(); };
  // ...IN A TICKET'S STUB: one person a line, each its own Remove beside it, Add at the label's end
  if (stacked) return (
    <Box data-tq-cc-row={name} className="tq-tk-fact">
      <StubLabel end={!open && <Typography component="span" {...(disabled ? { "aria-hidden": "true" } : pressable(() => setOpen(true)))} data-tq-cc-add="" sx={STUB_LINK(disabled)}>
        {(cc || []).length ? "Add" : `Add ${name}`}</Typography>}>{name}</StubLabel>
      {entries.map((entry, i) => {
        const [p] = personsOf([entry], people);
        return p && <Person key={i + ":" + entry} p={p} dim={disabled} tail={disabled
          ? <Box component="span" aria-hidden="true" sx={{ width: 24, height: 24, ml: 0.25 }} />
          : <Box component="button" type="button" aria-label={`Remove ${p.addr} from ${name}`}
          onClick={() => drop(entry)} sx={{ cursor: "pointer", color: FAINT, fontSize: 12, lineHeight: 1, border: 0, bgcolor: "transparent", p: 0, width: 24, minHeight: 24, ml: 0.25, fontFamily: "inherit",
          "&:hover": { color: "var(--tq-danger, #6b2733)" } }}>✕</Box>} />;
      })}
      {open && !disabled && <><ContactPicker people={people} value={text} onChange={setText} onPick={add} autoFocus placeholder="name or email address" sx={{ width: "100%" }}
        onKeyDown={(e) => { if (e.key === "Escape") cancel(); }} />
        <RecipientActions label="Add" apply={() => add(text)} cancel={cancel} /></>}
      {!!err && open && <Typography variant="caption" sx={{ color: "var(--tq-danger, #6b2733)" }}>{err}</Typography>}
    </Box>);
  return (
    // ...ITS PEOPLE AND ITS ADD WRAP IN THEIR OWN COLUMN, the label's beside them (the design judge, 2026-12-12: at phone width "Add another" fell
    // to the card's left edge, under the label)
    <Box sx={{ display: "flex", alignItems: "baseline", gap: 0.8, mb: 0.75, minWidth: 0 }}>
      <Typography className="tq-head-col" sx={{ ...label, flexShrink: 0 }}>{name}</Typography>
      {/* ...ONE ADDRESS A LINE (the owner, 2026-12-12: "email addresses list are still horizontal and not vertical no?"), its remove beside it while
          it can change - kept unseen once it went, so nothing moves - and Add another on the line under them */}
      <Box data-tq-cc-list="" sx={{ display: "flex", flexDirection: "column", alignItems: "flex-start", gap: 0.25, flex: 1, minWidth: 0 }}>
      {/* ...Add another follows the last address on its line, as Change follows To's: once it went it keeps that room unseen - no line of its own
          left blank under the addresses */}
      {(() => { const addLink = !(open && !disabled) && <Typography {...(disabled ? { "aria-hidden": "true" } : pressable(() => setOpen(true)))} data-tq-cc-add="" component="span"
          sx={{ ...FOCUS_RING, fontSize: 11.5, fontWeight: 600, whiteSpace: "nowrap", flexShrink: 0,
            ...(disabled ? { visibility: "hidden" } : { color: "var(--tq-link, #55697a)", cursor: "pointer", "&:hover": { textDecoration: "underline" } }) }}>
          {(cc || []).length ? "Add another" : `Add ${name}`}</Typography>;
        return <>{entries.map((a, i, all) => (
        <Box key={a} data-tq-address="" sx={{ display: "inline-flex", alignItems: "baseline", flexWrap: "wrap", columnGap: 0.75, minWidth: 0, maxWidth: "100%" }}>
          <Typography variant="body2" component="span" sx={{ color: disabled ? DIM : INK, overflowWrap: "anywhere", minWidth: 0 }}>{breakable(a)}</Typography>
          <Box component="button" type="button" aria-label={`Remove ${a} from ${name}`} disabled={disabled} {...(disabled ? { "aria-hidden": "true", tabIndex: -1 } : {})}
            onClick={() => drop(a)}
            sx={{ cursor: "pointer", color: FAINT, fontSize: 11, lineHeight: 1, border: 0, bgcolor: "transparent", p: 0, fontFamily: "inherit", flexShrink: 0,
              ...(disabled ? { visibility: "hidden" } : {}), "&:hover": { color: "var(--tq-danger, #6b2733)" } }}>✕</Box>
          {i === all.length - 1 && addLink}
        </Box>))}
        {!(cc || []).length && addLink}</>; })()}
      {open && !disabled && <ContactPicker people={people} value={text} onChange={setText} onPick={add} autoFocus
          placeholder="name or email address" sx={{ width: 260 }}
          onKeyDown={(e) => { if (e.key === "Enter") { e.preventDefault(); add(text); }
                              if (e.key === "Escape") { setOpen(false); setErr(""); if (!(cc || []).length) onClose?.(); } }} />}
      {!!err && open && <Typography variant="caption" sx={{ color: "var(--tq-danger, #6b2733)" }}>{err}</Typography>}
      </Box>
    </Box>
  );
};

// THE SUBJECT, ON THE EMAIL CARD (the owner, 2026-11-08: one email card, every field editable): the line its reader sees, changed in place -
// its name in the To line's own label (the visual pass, 2026-11-18: a green 9.5px "SUBJECT" sat under a plain "To") -
// held like CC and sent with Send. `subject`: what goes now; `onChange` takes the owner's words
export const SubjectRow = ({ subject, onChange, disabled }) => (
  <Box sx={{ display: "flex", alignItems: "center", gap: 0.8, mb: 0.75, minWidth: 0 }}>
    <Typography className="tq-head-col" sx={{ ...label, flexShrink: 0 }}>Subject</Typography>
    <Box component="input" data-tq-subject="" value={subject || ""} disabled={disabled} aria-label="Subject" placeholder="(no subject)"
      onChange={(e) => onChange(e.target.value)}
      sx={{ ...FOCUS_RING, flex: 1, minWidth: 0, border: 0, borderBottom: "1px dashed var(--tq-border, #d9e0d6)", bgcolor: "transparent", font: "inherit",
        fontSize: 13, fontWeight: 600, color: INK, py: 0.25, outline: 0, "&:focus": { borderBottomColor: "var(--tq-border-strong, #6f8a6e)" } }} />
  </Box>
);

// THE REPLY DRAFT BOX, one for every surface that shows a draft (task Close out, the walk's reply card) - a long email
// read through an 8-line slot with its own scrollbar (the owner, 2026-10-19). It grows with the text up to 60% of the
// window, and the corner handle drags it taller or shorter. The drag is fed back as autosize's own floor (minRows) rather
// than a height autosize would overwrite on the next keystroke, so the two never fight: the box keeps the size you gave it
// and still grows past it with the text.
// `marks`: [start, end] spans of the text to light - the blanks Send refuses over (blanks.js, the owner 2026-10-30). A textarea
// cannot colour its own words, so a copy of the text set the same way lies over it, transparent but for the marks, and scrolls with it.
// `code`: a command, a query, a script - wrapped, never scrolled sideways, and as tall as a generous height before it scrolls (codeBox.js)
// ...ITS HEIGHT IS ITS WORDS', UP TO ONE FIXED CAP (the real-data audit, 2026-12-08: a settled post card stood 523 px, then 427 - its box's cap
// was read off how much of its column lay under it, so a card opened below the fold shrank to four rows, and the same card was a
// different size on every load): never where the card happens to stand
// `whole`: on a card - it grows with every row it has, never a scroller inside the card (codeBox.FOLD folds a long one, a click away)
// ...THE ONE QUIET TINT OF A CHANGED SENTENCE (textDiff.tints), in the box he types in and in the words before
export const TINT = "var(--tq-tint, rgba(111, 158, 110, 0.16))";
export const DraftField = ({ value, onChange, sx, inputProps, marks = [], code = false, whole = false, ...rest }) => {
  const ref = useRef(null), drag = useRef(null), wrap = useRef(null), cap = code ? CODE_ROWS : DRAFT_ROWS;
  const [rows, setRows] = useState(0);
  const [box, setBox] = useState(null), [top, setTop] = useState(0);
  const marked = marks.length > 0;
  useLayoutEffect(() => {
    const el = ref.current, w = wrap.current;
    if (!marked || !el || !w) { setBox(null); return undefined; }
    const place = () => {
      const a = el.getBoundingClientRect(), b = w.getBoundingClientRect(), cs = getComputedStyle(el);
      setBox({ top: a.top - b.top, left: a.left - b.left, width: el.clientWidth, height: el.clientHeight, font: cs.font,
        lineHeight: cs.lineHeight, letterSpacing: cs.letterSpacing, padding: cs.padding });
      setTop(el.scrollTop);
    };
    place();
    const ro = new ResizeObserver(place); ro.observe(el);
    return () => ro.disconnect();
  }, [marked, value]);
  const line = (el) => parseFloat(getComputedStyle(el).lineHeight) || 18;
  useEffect(() => {
    const el = ref.current; if (!el) return;
    // a resize while the pointer is down on the box is the handle being dragged; settle it once the drag goes quiet
    const ro = new ResizeObserver(() => { if (!drag.current) return;
      clearTimeout(drag.current.t); drag.current.t = setTimeout(() => { setRows(Math.max(2, Math.round(el.clientHeight / line(el)))); el.style.height = ""; }, 250); });
    ro.observe(el);
    const up = () => { drag.current = null; };   // the settle already queued still lands
    window.addEventListener("pointerup", up);
    return () => { ro.disconnect(); window.removeEventListener("pointerup", up); };
  }, []);
  // ...SIZED BY THE BROWSER, NOT BY SCRIPT (his live app, 2026-12-15: Next onto a chat of 40 such cards held the page 7.6 s - MUI's autosize read
  // each box's style and measured a hidden copy, a layout of the whole page per box): the box is as tall as its words (field-sizing), its rows
  // the floor and the cap as heights in its own lines. A drag on its handle settles into that floor, its dragged height let go
  const field = <TextField fullWidth multiline value={value} onChange={onChange} {...rest} InputProps={{ inputComponent: "textarea" }}
    inputRef={ref} inputProps={{ ...inputProps, "data-tq-draft": "", onPointerDown: () => { drag.current = { t: 0 }; },
      onScroll: (e) => { if (marked) setTop(e.currentTarget.scrollTop); inputProps?.onScroll?.(e); } }}
    sx={{ ...sx, "& textarea": { ...(sx?.["& textarea"] || {}), resize: "vertical", fieldSizing: "content", minHeight: `${Math.max(2, rows)}lh`,
      ...(whole ? {} : { maxHeight: `${Math.max(cap, rows)}lh` }), ...(code ? { overflowX: "hidden" } : {}) } }} />;
  const text = String(value ?? "");
  const pieces = [];
  // ...a mark's kind: "tint" a sentence a change brings or rewrites (textDiff.tints), quiet; none is a blank
  marks.reduce((at, [a, b, k], i) => { pieces.push(text.slice(at, a),
    <mark key={i} {...(k === "tint" ? { "data-tq-tint": "" } : { "data-tq-blank": "" })}>{text.slice(a, b)}</mark>); return b; }, 0);
  if (marked) pieces.push(text.slice(marks.at(-1)[1]), "​");
  return (
    <Box ref={wrap} sx={{ position: "relative" }}>
      {field}
      {box && <Box aria-hidden sx={{ position: "absolute", top: box.top, left: box.left, width: box.width, height: box.height, overflow: "hidden", pointerEvents: "none" }}>
        <Box sx={{ font: box.font, lineHeight: box.lineHeight, letterSpacing: box.letterSpacing, padding: box.padding, boxSizing: "border-box",
          whiteSpace: "pre-wrap", overflowWrap: "break-word", color: "transparent", transform: `translateY(${-top}px)`,
          "& mark": { color: "transparent", bgcolor: "rgba(232, 168, 56, 0.38)", borderRadius: "2px", boxShadow: "0 1px 0 #c98a1e" },
          "& mark[data-tq-tint]": { bgcolor: TINT, boxShadow: "none" } }}>
          {pieces}</Box>
      </Box>}
    </Box>
  );
};
