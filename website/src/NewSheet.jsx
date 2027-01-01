// ＋ New — the only door on the Timeline that starts something instead of reacting to it.
//
// Until now every row on the Timeline was something that HAPPENED to the owner. Sending a
// message meant opening Outlook (the app this one exists to keep them out of); starting a job
// meant the Board; and a reminder had nowhere to go at all, so it went in a notebook and the
// screen they watch all day knew nothing about it.
//
// One box (TQ-1397): what you need, in your words. The Assistant makes it what it is - an agent's
// job, a routine, a report, a message, a meeting, a goal, a note - and brings up that card with only
// its own fields. All of them land on the Timeline at the minute the button was pressed. Nothing here sends: "Send something" produces a DRAFT the owner approves, which is
// the one send path the app has and the only one that respects the per-channel reply switches.
import React, { forwardRef, useCallback, useEffect, useId, useImperativeHandle, useRef, useState } from "react";
import {
  Alert, Autocomplete, Box, Button, Chip, CircularProgress, Dialog, DialogContent, DialogTitle, IconButton,
  TextField, Typography,
} from "@mui/material";
import { ButtonBar } from "./ButtonBar.jsx";
import CloseIcon from "@mui/icons-material/Close";
import api from "./api";
import { prefetchTask } from "./taskDetail.js";
import { ACCENT, BORDER, DIM, FAINT, INK, PANEL, ROLES, label as smallLabel, mono } from "./theme.jsx";
import { ChannelIcon, MicButton, NoCodingTool, useAgents, usePeopleSearch } from "./ui.jsx";
import { withFound } from "./peopleSearch.js";
import { outcomeOf } from "./dispatchOutcome.js";
import DebatePicker from "./DebatePicker.jsx";
import { canLead, debateChoices, debateBody, swarmChoice, swarmBody, swarmWait } from "./debate.js";
import { NO_REPO, REPEATS, hasWords, planTask, withDesktop } from "./newTask.js";
import { AttachImage, ImageTray, usePromptImages } from "./promptImages.jsx";
import { emailRecipientOptions, normalizeEmails, recipientId, recipientLabel, recipientOptions, sendPrefill, validEmail } from "./recipientOptions.js";
import FormControlLabel from "@mui/material/FormControlLabel";
import Checkbox from "@mui/material/Checkbox";
import SetupWithAi, { NEW_HASH } from "./SetupWithAi.jsx";
import { useVerbs } from "./actionRow.js";
import ConnectAi from "./ConnectAi.jsx";
import NewMeeting from "./NewMeeting.jsx";

// the server's own words for it (general.NO_AI)
const NO_AI_LINE = "No AI is connected, so an agent can't run this yet - connect one, then send it again.";
const NO_AI_PLAN = "No AI is connected to plan the steps - connect one, or choose Track it and add the steps yourself.";
import { connectorNamed } from "./connectorCatalog.js";
import { openAppLink } from "./appLinks.js";
import { NEW_PB, askSkill } from "./skillOpen.js";
import { place } from "./words.js";
import { label as btn } from "./buttons.js";
import { aiFor, capabilities, useCapabilities } from "./capabilities.js";
import { PromptBox } from "./AgentSummary.jsx";
import { FOCUS_RING, pressable } from "./pressable.js";
import { madeRow } from "./funnelPile.js";
import SwitchAi from "./SwitchAi.jsx";
import { LEADS } from "./brainOptions.js";
import { usePicks, useWords, useWordsOf } from "./SuggestChips.jsx";
import { PendingReply, Transient, useDotsHost } from "./Transient.jsx";

// what the card IS, as its title: New's own box asks, and a card the Assistant wrote from it says what it made of the words
const TITLE = { chat: "What do you need?", agent: "An agent's job", workflow: "A routine", report: "A report", dashboard: "A dashboard",
  skill: "A skill", send: "A message", meeting: "A meeting", goal: "A goal", note: "A note" };

const Label = ({ children }) => (
  <Typography sx={{ ...smallLabel, mb: 0.75 }}>{children}</Typography>
);

const Fork = ({ on, title, hint, onClick }) => (
  <Box onClick={onClick} role="button" tabIndex={0}
    onKeyDown={(e) => (e.key === "Enter" || e.key === " ") && onClick()}
    sx={{ flex: 1, minWidth: 0, border: `1px solid ${on ? ACCENT : BORDER}`, borderRadius: 2,
      p: 1.25, cursor: "pointer", bgcolor: on ? "var(--tq-panel, #fff)" : "var(--tq-panel, #fcfaf7)",
      boxShadow: on ? `inset 0 0 0 1px ${ACCENT}` : "none", transition: "border-color .15s" }}>
    <Typography sx={{ fontSize: 12.5, fontWeight: 600, color: INK, mb: 0.4 }}>{title}</Typography>
    <Typography sx={{ fontSize: 11, color: FAINT, lineHeight: 1.5 }}>{hint}</Typography>
  </Box>
);

// A WHOLE ADDRESS TYPED IS AN ADDRESS GIVEN, however the box is left: Tab or a click away threw it away, and the reply went to
// nobody (the UI audit, 2026-10-21). Only a whole address is taken - half a name never becomes a recipient behind the owner's back.
// `label`: its name for the Assistant (pageView.labelOf) - its placeholder turns "Add another email" once one is in, a box renamed mid-ask
export const EmailRecipients = ({ value, onChange, options, placeholder, label = "" }) => {
  const [typed, setTyped] = useState("");
  // ...and the server's search beside the list this form was given: "dynamo" is everyone at Dynamo (peopleSearch.js)
  const found = usePeopleSearch(typed, "email");
  const take = () => { const v = typed.trim(); if (validEmail(v)) { onChange(normalizeEmails([...value, v])); setTyped(""); } };
  return (
  <Autocomplete multiple freeSolo autoHighlight openOnFocus size="small" fullWidth
    options={options}
    value={value} inputValue={typed} onInputChange={(_event, v, why) => { if (why !== "reset") setTyped(v); }}
    onBlur={take}
    onChange={(_event, values) => { onChange(normalizeEmails(values)); setTyped(""); }}
    getOptionLabel={(option) => typeof option === "string" ? option : (option.name || option.to || "")}
    isOptionEqualToValue={(option, selected) => option.to?.toLowerCase() === String(selected).toLowerCase()}
    filterOptions={(rows, state) => withFound(emailRecipientOptions(rows, state.inputValue), found, state.inputValue)}
    renderTags={(emails, getTagProps) => emails.map((email, index) => (
      <Chip {...getTagProps({ index })} key={email} label={email} size="small" sx={{ maxWidth: 260 }} />
    ))}
    renderOption={(props, option) => {
      const address = typeof option === "string" ? option : option.to;
      return (
        <Box component="li" {...props} key={address} sx={{ display: "block !important", fontSize: 12.5 }}>
          <Box sx={{ fontWeight: 600 }}>{typeof option === "string" ? `Use ${address}` : (option.name || address)}</Box>
          {typeof option !== "string" && <Box sx={{ fontSize: 11, color: FAINT }}>{option.found && option.hint ? `${option.hint} · ${address}` : address}</Box>}
        </Box>
      );
    }}
    renderInput={(params) => (
      <TextField {...params} placeholder={value.length ? "Add another email" : placeholder}
        inputProps={{ ...params.inputProps, ...(label ? { "data-tq-label": label } : {}) }}
        sx={{ "& .MuiInputBase-root": { fontSize: 13, bgcolor: "var(--tq-panel, #fcfaf7)" } }} />
    )} />
  );
};

// WHO A CHAT GOES TO, picked by name: the known chats on this channel, and the server's search over them as you type - a description
// the plain match cannot place goes to the model once (peopleSearch.js). Its own component, so a keystroke redraws the box, not the sheet.
export const ChatRecipient = ({ channel, options, value, onChange }) => {
  const [typed, setTyped] = useState("");
  const found = usePeopleSearch(typed, channel);
  return (
    <Autocomplete size="small" fullWidth openOnFocus autoHighlight options={options} value={value}
      onInputChange={(_event, v, why) => { if (why !== "reset") setTyped(v || ""); }}
      onChange={(_event, target) => onChange(target)}
      getOptionLabel={recipientLabel}
      isOptionEqualToValue={(option, v) => option.to === v.to}
      filterOptions={(rows, state) => withFound(recipientOptions(rows, state.inputValue), found, state.inputValue)}
      noOptionsText={options.length ? "No matching conversation" : "nothing known on this channel yet"}
      renderOption={(props, target) => (
        <Box component="li" {...props} key={target.to} sx={{ display: "block !important", fontSize: 12.5 }}>
          <Box sx={{ fontWeight: 600 }}>{recipientLabel(target)}</Box>
          {recipientId(target) && <Box sx={{ ...mono, fontSize: 11, color: FAINT }}>{recipientId(target)}</Box>}
          {target.hint && <Box sx={{ fontSize: 11, color: FAINT }}>{target.hint}</Box>}
        </Box>
      )}
      renderInput={(params) => (
        <TextField {...params} placeholder="Search people and conversations"
          sx={{ "& .MuiInputBase-root": { fontSize: 13, bgcolor: "var(--tq-panel, #fcfaf7)" } }} />
      )} />
  );
};

// Keep the large freeform field below its own render boundary. The sheet contains provider
// discovery, menus, forks, and a MUI dialog; owning this value at the sheet level rebuilt all of
// that on every keystroke and made an ordinary sentence feel like terminal input over a slow
// connection. The parent only hears when empty/non-empty changes and reads the value on submit.
const AboutField = React.memo(forwardRef(function AboutField({ kind, onReady, bus, pics, initial = "", onWords, label = "" }, ref) {
  const [value, setValue] = useState(initial);
  const ready = useRef(false);
  // the words the Assistant wrote it up with (concierge._new) count as typed: the button is live from the first render
  useEffect(() => { if (initial.trim()) { ready.current = true; onReady(true); bus?.current?.(initial); } }, []);   // eslint-disable-line react-hooks/exhaustive-deps
  const timer = useRef(0);
  useEffect(() => () => clearTimeout(timer.current), []);
  useImperativeHandle(ref, () => ({ value, clear: () => { ready.current = false; setValue(""); bus?.current?.(""); } }), [value, bus]);
  const changed = (e) => {
    const next = e.target.value;
    setValue(next);
    const hasText = !!next.trim();
    if (hasText !== ready.current) { ready.current = hasText; onReady(hasText); }
    // the repository picker hears the words on a pause in typing, never per key (only it re-renders, not the card)
    if (bus?.current || onWords) { clearTimeout(timer.current); timer.current = setTimeout(() => { bus?.current?.(next); onWords?.(next); }, 200); }
  };
  // ...and a picture pasted or dropped into it goes with the words (a note to self keeps words only)
  const withPics = pics && !["note", "skill", "chat"].includes(kind);     // ...New skill and the chat hand-off take words only
  return (
    <>
    <TextField fullWidth multiline minRows={kind === "note" ? 2 : 3} value={value} autoFocus
      onChange={changed} {...(withPics ? pics.drop : {})}
      // ...named for the Assistant by the label over it (pageView.labelOf): it read as its placeholder - "chase the Payworth AP replacement" -
      // a box the model could not tell held the job's own words (the audit of New, 2026-11-02)
      inputProps={{ "data-tq-field": "about", "data-tq-label": label }}
      placeholder={kind === "goal" ? "the nightly census lands in the new ledger for all three sites, and the old portal's export is switched off"
        : kind === "send" ? "the census numbers he asked for, plus why Site 7 moved"
        : kind === "skill" ? "when someone asks for their leave balance, gather it from payroll and draft the reply for my review"
        : kind === "chat" ? "what's still open with Payworth, and which of it comes first?"
        : "chase the Payworth AP replacement"}
      // SAID, NOT TYPED (the owner, 2026-09-30: "can't ... use voice notes to write this prompt?"): the composer's own mic,
      // its words appended where the typing would go
      InputProps={{ endAdornment: (
        <Box sx={{ display: "flex", alignSelf: "flex-start", gap: 0.25 }}>
          {withPics && <AttachImage pics={pics} sx={{ width: 30, height: 30 }} />}
          <MicButton size={18} sx={{ width: 30, height: 30, p: 0, color: "var(--tq-secondary, #6e685f)" }}
            onText={(t) => changed({ target: { value: value ? `${value} ${t}` : t } })} />
        </Box>) }}
      sx={{ "& .MuiInputBase-root": { fontSize: 13, bgcolor: "var(--tq-panel, #fcfaf7)", alignItems: "flex-start" } }} />
    {withPics && <ImageTray pics={pics} sx={{ mt: 0.75 }} />}
    </>
  );
}));

// `inline`: the card the sidebar's New button posts into the conversation (the canvas redesign) - the same tabs and fields,
// drawn in the conversation's own width instead of a dialog over the page. Without it the dialog stays for any other door.
// `line`: the Assistant's line that wrote this card (concierge._new)
// `initialChannel` / `initialTo`: Send something already addressed - a People hit's Message them (SearchEverything, trust audit F6)
// HIS LINE SENT FROM NEW, as the chat draws his line - its own bubble, in the chat's one column (walk 8, 2026-11-20: outside the chat the message
// grid's 66 px gutter took it, and his ask stood one word wide down the page) - and its "Working…" hanging under it, taking no room: a sign that
// comes and goes is never in a chat's flow (Transient.jsx)
export function SentLine({ text }) {
  const [slot, host] = useDotsHost(true);
  return <Box data-tq-new-sent="" sx={{ mt: 1.25 }}>
    <div className="tq-aui-chat"><div className="tq-aui-message tq-aui-user" data-tq-chat-line="new"><div className="tq-aui-user-bubble" dir="auto">{text}</div></div></div>
    {host}<Transient slot={slot}><div className="tq-aui-thinking" role="status" data-tq-working="" style={{ gap: 8, color: DIM, fontSize: 13 }}>
      <PendingReply /></div></Transient></Box>;
}

// WHAT EACH AI'S SIGN-IN ANSWERED, for the page's life: asked anew on every open (it runs the CLI, a second or more), the swarm button was not there
// and then was (the owner, 2026-12-27). Asked again behind it; Start checks it on the server too
const SWARMS = new Map();
export default function NewSheet({ open, active = true, onClose, onDone, onOpenTask, inline = false, initialKind = "chat", initialHow = "", initialText = "", line = null,
  initialChannel = "", initialTo = "", initialMeeting = null }) {
  const [kind, setKind] = useState(initialKind);
  const said = useRef(null);      // the words, as the field debounces them
  const [busy, setBusy] = useState(false);
  // ...HIS LINE, AT WORK FROM THE PRESS (the owner's rule, walk 4 2026-11-19): while the start reads whether an open task is already this work,
  // his words stand under the box with the working dots - never a second task's row, never a blank beat - until the task it went to opens
  const [sentLine, setSentLine] = useState("");
  const [err, setErr] = useState("");
  const [errAi, setErrAi] = useState(false);      // the error is "no AI is connected": it carries Connect an AI
  const [ok, setOk] = useState("");
  const [unplanned, setUnplanned] = useState(null);

  // send
  const [targets, setTargets] = useState([]);          // [{channel, to: [{to, name, hint}]}]
  const [targetError, setTargetError] = useState(false);
  const [targetAttempt, setTargetAttempt] = useState(0);
  const [targetsRead, setTargetsRead] = useState(false);   // an empty list before the answer is not "nothing can send"
  const [channel, setChannel] = useState("");
  const [to, setTo] = useState("");
  const [emailTo, setEmailTo] = useState([]);
  const [cc, setCc] = useState([]);
  const [hasAbout, setHasAbout] = useState(false);
  const aboutRef = useRef(null);
  const pics = usePromptImages();          // ...a pasted, dropped or picked file of any kind, as every box takes (2026-11-16)
  // agent
  // NOTHING THAT MUST BE PICKED (the owner, TQ-1397: "you ask the agent what you need and it should do it ... never, ever be stuck on a repo
  // thing"): no agent or repository picker - a live session opens in its task's own folder and picks its repository itself (repochoice.block).
  // ...BUT THE AI IS HIS TO CHOOSE (the owner, 2026-11-24: "in New I asked for a certain model astra, the agent did not start with it? ... we
  // already have the component ... on top of each task"): the one chooser (SwitchAi), on Auto - what routing picks - until he
  // picks another, and its agent starts on exactly that AI and model. A list not read yet never holds the Send: Auto is always a start
  const { agentsRead, codingReady, devMode, generalBrains, generalRuns, codingOptions = [], codingPick, brainModels } = useAgents();
  const [ai, setAi] = useState({ pick: "", model: "" }), aiRef = useRef(ai);
  const [pair, setPair] = useState(null);
  const choices = debateChoices(generalBrains);
  const debating = kind === "chat" && !!pair;
  const candidate = swarmChoice(generalBrains, ai.pick ? ai : generalRuns);
  const candidatePick = open && kind === "chat" ? candidate?.pick : null;
  const [verification, setVerification] = useState(null);     // {pick, ok, roles}
  useEffect(() => {
    let active = true;
    if (candidatePick) api.get("/api/swarm-available", { params: { pick: candidatePick } })
      .then(({ data }) => { SWARMS.set(candidatePick, { pick: candidatePick, ok: !!data?.available, roles: data?.perspectives || [] }); if (active) setVerification(SWARMS.get(candidatePick)); })
      .catch(() => { if (active && !SWARMS.has(candidatePick)) setVerification({ pick: candidatePick, ok: false }); });
    return () => { active = false; };
  }, [candidatePick]);
  const known = verification?.pick === candidatePick ? verification : SWARMS.get(candidatePick);
  const swarm = candidatePick && known?.ok && (!pair?.swarm || pair.pick === candidatePick) ? candidate : null;
  const selectedPair = debating && (pair.swarm ? swarmBody(swarm, pair) : debateBody(choices, pair));
  aiRef.current = debating ? selectedPair : ai;
  useEffect(() => { if (!open || kind !== "chat") setPair(null); }, [open, kind]);
  // "terminal" = a CLI on a keyboard, "general" = a general agent with no repository. Held here rather
  // than inferred from the words: a question landing in a terminal by ACCIDENT is exactly what
  // newTask.planTask exists to stop, and it will not guess for us.
  // ...and with Developer mode off there is no terminal to pick: every job is a general agent's (the owner, 2026-11-02 and 2026-11-03)
  const how = devMode ? initialHow || "terminal" : "general", coding = kind === "agent" && how !== "general";
  // ...A SWARM'S IS ITS LEAD'S (the owner, 2027-01-01: "for agent swarms you are not picking the specific model per agent but the coordinator"): the same
  // picker in the same place, of the AIs that can lead one - what it was asked for stays as he picks another. Dual has its own two
  const leads = debating && !!pair.swarm, roles = known?.roles?.length ? known.roles : [...SWARMS.values()].find((s) => s.roles?.length)?.roles;
  const aiAsk = leads ? { generalBrains: generalBrains.filter(canLead), current: pair.pick, model: candidate?.model || "" }
    : { coding, codingOptions, generalBrains, brainModels, current: ai.pick, model: ai.model,
      auto: coding ? { brain: codingOptions.find((o) => o.value === codingPick)?.label || "" } : generalRuns || {} };
  const pickAi = ({ pick, model }) => { setAi({ pick, model }); if (leads) setPair((p) => ({ ...p, pick })); };
  // A session you open here is usually one you mean to sit in, so it does not end itself: the
  // judge that closes a router's task on a quiet screen would close this one while you read it.
  // note
  const [when, setWhen] = useState("");
  // a goal (spec 2026-10-12): what done looks like is the words above; by when, who is involved, and whether the AI plans the steps
  // ONE ANSWER PER JOB (capabilities.aiFor): the box starts a general agent; Plan it asks the Assistant, which writes the steps (goals.plan).
  // Plan it read triage's AI while its press read the general agents' list - one sheet, two answers (2026-11-19)
  const caps = useCapabilities(), noAi = !aiFor(caps, "general"), noPlanner = !aiFor(caps, "assistant");
  // ...Plan it only with an AI to plan: pre-selected with none, the goal's first press failed into NO_AI_PLAN (2026-10-22 walk). The
  // capability lands after the first draw, so it is followed until the owner picks a side
  const [by, setBy] = useState(""); const [who, setWho] = useState(""); const [plan, setPlan] = useState(!noPlanner), planPicked = useRef(false);
  useEffect(() => { if (!planPicked.current) setPlan(!noPlanner); }, [noPlanner]);
  const filed = useRef(null);      // a task this sheet filed whose start was refused: {taskId, ref, about, how}

  useEffect(() => { if (!open) return; setErr(""); setOk(""); setSentLine(""); setKind(initialKind); }, [open, initialKind]);
  // "needs desktop": offered only while the Agent Desktop card is on (agentdesktop.py) - off, the box is not there at all
  const [deskOn, setDeskOn] = useState(false);
  const [desk, setDesk] = useState(false);
  useEffect(() => { if (open) api.get("/api/desktop").then(({ data }) => setDeskOn(!!data?.active)).catch(() => setDeskOn(false)); }, [open]);
  useEffect(() => {
    if (!open) return;
    let current = true;
    setTargetsRead(false); setTargetError(false); setTargets([]);
    api.get("/api/send-targets").then(({ data }) => {
      if (!current) return;
      const list = data.data || [];
      setTargets(list); setTargetsRead(true);
      const asked = sendPrefill(list, initialChannel, initialTo);
      setChannel((c) => asked.channel || c || list[0]?.channel || "");
      if (asked.emailTo.length) setEmailTo(asked.emailTo); else if (asked.to) setTo(asked.to);
    }).catch(() => { if (current) setTargetError(true); });
    return () => { current = false; };
  }, [open, targetAttempt]);
  // A CONNECTOR NAMED IN AN AGENT'S JOB is offered its card on the row, beside Start (connectorCatalog.connectorNamed): "connect taskuary
  // to linkedin" was only ever an agent job, with no way to Connections (a tester, 2026-10-20). The words still go to an agent if pressed.
  const words = useWords(initialText), setText = words.set;
  // ...an agent's job is typed into the agent chat's own box (PromptBox) - its words are read at the press from here
  const agentBox = kind === "agent" || kind === "chat", agentBoxRef = useRef(agentBox);
  agentBoxRef.current = agentBox;
  // ...read off the box as he types, this sheet redrawn only when what it draws from them changes (PromptBox.words) - never per key
  const named = useWordsOf(words, (t) => (kind === "agent" ? connectorNamed(t) : null)), typed = useWordsOf(words, (t) => !!t.trim());
  // each sheet registers as ITSELF: the Feed's closed dialog and the chat's open card both said "new-send", one cleared what the
  // other put, and every put re-drew both - the Send something tab died in that loop (React #185, the UI audit 2026-10-21)
  const me = useId();
  useVerbs(`new-connect${me}`, named ? [{ id: "new:open-connector", group: "decide", tone: "s", label: `Open the ${named.title} card`,
    title: `${named.title} is connected on its own card under Connections - no agent needed`,
    run: () => { onClose?.(); openAppLink(`#connector=${named.type}`); } }] : [], open && active && !!named);
  // ...and what it needs is a button on the row, not a sentence pointing at Connections
  useVerbs(`new-send${me}`, [{ id: "new:connect-sending", group: "decide", tone: "s", label: "Connect a mailbox",
    title: "Sending needs a mailbox or a chat with replies on", run: () => openAppLink(place("mail").href) }], open && active && targetsRead && kind === "send" && !targets.length);

  const chanTargets = (targets.find((t) => t.channel === channel)?.to) || [];
  const mailTargets = (targets.find((t) => t.channel === "email")?.to) || [];
  const close = () => { if (!busy) onClose?.(); };

  const boxPicks = usePicks();
  const channelReady = targetsRead && targets.some((t) => t.channel === channel);
  const submit = useCallback(async () => {
    if (kind === "send" && !channelReady) return;
    setBusy(true); setErr(""); setErrAi(false); setOk("");
    const about = String((agentBoxRef.current ? words.get() : aboutRef.current?.value) || "").trim();
    // THE BUTTON SPINS UNTIL WHAT IT MADE IS UP (the owner, 2026-11-09: "it should open new task right away or if it needs a second the create
    // new agent button should spin"): the card in the conversation is put down by the task landing on the table (AssistantView pull, holdsNew),
    // so its press stays busy until then - free again, it could be pressed twice and file the task twice. A dialog's host closes it itself
    let opened = false;
    // ...drawn at the press as its row (funnelPile.madeRow): the task, his words and its agent starting, never New's card over a "…"
    // ...its read asked with its chat as it opens, as a rail row's press asks it (taskDetail.prefetchTask): read only once its view had mounted,
    // New's task drew its head over the chat's own spinner for that read (the nothing-above run, 2026-11-18)
    const openIt = (tid) => { opened = !!tid && !!onOpenTask; if (tid) prefetchTask(api, tid); onOpenTask?.(tid, { row: madeRow(tid, about) }); };
    try {
      if (kind === "send") {
        const { data } = await api.post("/api/outbox", {
          channel, to: channel === "email" ? emailTo : to.trim(),
          cc: channel === "email" ? cc : [], about, files: pics.paths,
        });
        // ...its agent writes it and raises its card for his Send (outbox.compose, the owner 2026-11-27)
        setOk(data.asked ? `${data.ref} — its agent is writing it; its card waits for your Send.` : `${data.ref} — made, but its agent could not be started.`);
        aboutRef.current?.clear(); setHasAbout(false); pics.clear(); onDone?.(); openIt(data.taskId);
      } else if (kind === "agent") {
        // one module decides chat-vs-terminal for the whole app, so the Board and this sheet can
        // never disagree about what "no repository" means
        const general = how === "general";
        // NOTHING TO RUN IT ON, SAID HERE AND THE SHEET STAYS OPEN (owner-approved, 2026-10-21): the task was made, its agent failed a
        // second later, and it sat on the rail under "waiting on you". Read fresh - the list loaded with the sheet may be from before
        // ...read off the one capability (capabilities.has_ai): the demo's agents work with no AI connected, and its box said "No AI connected"
        if (general && !aiFor(await capabilities(), "general")) { setErr(NO_AI_LINE); setBusy(false); return; }
        // a session opens where the picker says (auto = the repository the words name, else the server guesses as ever);
        // the choice is the task's `repo:` tag, the override that always wins

        // a general agent: kind general with no repository, started below like the task page's hand-off - never the
        // assistant's thread, which does nothing itself (2026-10-15)
        const plan = planTask(general ? NO_REPO : null, general ? "file" : "terminal", false, true);
        // A START REFUSED FILES ONE TASK, NOT ONE PER PRESS (the UI audit, 2026-10-21): the task was made before the start was asked
        // for, so each retry of a refused start filed another copy nobody worked on. The same words pressed again start the one filed.
        const again = filed.current?.about === about && filed.current.how === how ? filed.current : null;
        const data = again || (await api.post("/api/tasks", { Title: about.slice(0, 300), Summary: about, Files: pics.paths,
          Kind: plan.kind, Tags: withDesktop(plan.tags, deskOn && desk) })).data;
        // HIS ASK IS NOT READ FOR HIM (2026-11-23): no summary, no to-dos written off his words - its agent reads them
        if (!again) filed.current = { ...data, about, how };
        let out;
        try {
          // WHAT THE ANSWER SAID, not what the button hoped. A task with no checkout comes back
          // `needs_repo` with started: false, and this announced "is on it in a live session" over
          // the top of it (the owner, 2026-09-22: "hit the new button with coding agent but it did
          // not start"). One reading of a dispatch answer, the same one every other surface uses.
          ({ data: out } = await api.post(`/api/tasks/${data.taskId}/dispatch`, { ...(general ? { kind: "general" } : {}), pick: aiRef.current.pick || null, model: aiRef.current.model || null }));
        } catch (e) {
          // ...and the line says the task is there: "nothing started" over a task already filed sent the owner to press again
          throw { response: { data: { detail: `${data.ref} is filed but did not start - ${String(e?.response?.data?.detail || "the start was refused").replace(/\.$/, "")}. Press ${verb} to try it again.` } } };
        }
        filed.current = null;
        if (!onOpenTask) setOk(`${data.ref} — ${outcomeOf({ ...out, ref: "" }).text}.`);      // the line leads with the ref: said once, not twice; the task opening says it
        aboutRef.current?.clear(); setText(""); setHasAbout(false); pics.clear(); onDone?.(); openIt(data.taskId);
      } else if (kind === "chat") {
        // NEW'S BOX IS THE ONE START (F1, the walks 2026-11-18): his words and files go to the server's one start (/api/start ->
        // concierge.handoff_task), its task opens with its agent at work. They went through the Assistant's model, which picked a form - "send
        // me this every Monday" with a CSV landed on an empty SQL report, his words and file gone. What the work is is the agent's to do
        // ...and the things he picked in the box, for its agent to hear what each one is (suggest.facts) - read at the press, before the box empties
        if (!aiRef.current) { setErr(pair?.swarm ? "Reconnect your subscription or choose Solo." : "Choose two different available models."); setBusy(false); return; }
        const things = boxPicks.list;
        setSentLine(about); setText("");          // ...his words move from the box to his line; a start that fails puts them back
        const { data } = await api.post("/api/start", { text: about, images: pics.paths || [], ...aiRef.current, ...(things.length ? { picked: things } : {}) })
          .catch((e) => { setText(about); setSentLine(""); throw e; });
        // ...HIS LINE STANDS UNTIL ITS TASK OPENS (the owner, 2026-12-21: "it flickers ... Just open up in task instantly"): it was taken down at the
        // answer and a green "TQ-… an agent is on it" put up for the beat before the task drew - three screens in half a second. The task is the answer
        setPair(null); setText(""); pics.clear();
        if (!onOpenTask) { setSentLine(""); setOk(`${data.ref} — ${data.joined ? "already that work: its agent was told." : "an agent is on it."}`); }
        onDone?.(); openIt(data.taskId);
      } else if (kind === "skill") {
        // the one road to a skill is the shelf's New skill: this press is its Set up with AI, made there once with these words
        askSkill(about, true); onClose?.(); openAppLink(`report=${NEW_PB}`);
      } else if (kind === "goal") {
        // PLAN IT WITH NO AI SAYS SO (owner-approved, 2026-10-21): it promised "planning the steps; they land in a moment" and none came
        if (plan && !aiFor(await capabilities(), "assistant")) {
          setErr(NO_AI_PLAN); setErrAi(true); setBusy(false); return;
        }
        const title = about.split(/[.\n]/)[0].trim().slice(0, 120) || about.slice(0, 120);
        const { data } = await api.post("/api/tasks", { Title: title, Summary: who ? `${about}\nInvolved: ${who}` : about, Files: pics.paths,
          DoneWhen: about.slice(0, 1000), DueAt: by || null, Kind: "task", Tags: "goal" });
        // the model writes the steps (server.plan_goal); "Track it" leaves the boxes to you
        if (plan && !noPlanner) {
          try { await api.post(`/api/tasks/${data.taskId}/read-ask`, { goal: true }); }
          catch {
            setUnplanned(data.taskId);
            aboutRef.current?.clear(); setHasAbout(false); pics.clear(); onDone?.(); setBusy(false);
            return;
          }
        }
        // ...and with no AI nothing plans them: it promised steps that never came (the UI audit, 2026-10-21)
        setOk(`${data.ref} — ${!plan ? "on your rail; add the steps on the task." : noPlanner ? "on your rail. No AI is connected, so nothing can plan the steps - add them on the task."
          : "planning the steps; they land on the task in a moment."}`);
        aboutRef.current?.clear(); setHasAbout(false); setBy(""); setWho(""); pics.clear(); onDone?.(); openIt(data.taskId);
      } else {
        const { data } = await api.post("/api/notes", { title: about.slice(0, 300), body: about.length > 300 || about.includes("\n") ? about : "", when: when || null });
        setOk(`Noted — it sits on ${String(data.at).slice(0, 16)} and nothing will touch it.`);
        aboutRef.current?.clear(); setHasAbout(false); setWhen(""); onDone?.();
      }
    } catch (e) { setErr(e?.response?.data?.detail || "That did not go through"); }
    if (!(inline && opened)) setBusy(false);
  }, [kind, channelReady, channel, to, emailTo, cc, how, when, by, who, plan, noAi, noPlanner, onDone, onOpenTask, onClose, pics, line, inline]);

  // ...and no live session without a coding tool the owner chose (owner-approved, 2026-10-21): Send to coding agent stays disabled
  const noCodingTool = coding && (!agentsRead || !codingReady);
  const canGo = hasWords({ agentBox, typed, field: hasAbout }) && !noCodingTool && (kind !== "send" || (channelReady && (channel === "email" ? emailTo.length : to.trim())));
  // a hand-off is the one Send to agent / Send to coding agent (buttons.json); the others are this form's own words
  const verb = kind === "send" ? btn("regular_agent")
    : kind === "agent" ? btn(how === "general" ? "regular_agent" : "coding_agent") : kind === "goal" ? (plan ? "Plan it" : "Track it")
    : kind === "skill" ? "Set up with AI" : kind === "chat" ? "Go" : "Note it";

  const aboutLabel = kind === "goal" ? "What does done look like" : kind === "send" ? "What's this about"
    : kind === "agent" ? (how === "general" ? "What should it find out or write" : "What should it do")
    : kind === "skill" ? "What should this skill do" : kind === "chat" ? "What do you need" : "What do you want to remember";

  // the card: a bordered block in the conversation's width, Esc closes it, nothing floats over the page
  const Shell = inline ? Box : Dialog;
  const shell = inline
    ? { "data-tq-new": "", onKeyDown: (e) => { if (e.key === "Escape") close(); },
        sx: { border: `1px solid ${BORDER}`, borderRadius: "12px", bgcolor: PANEL, overflow: "hidden", scrollMarginTop: "8px" } }
    : { open: !!open, onClose: close, fullWidth: true, maxWidth: "md", "data-tq-keep": true };   // md: the tabs fit on one line, and scroll sideways when they do not
  if (inline && !open) return null;
  // HIS PRESS IS THE CHAT, AT ONCE (the owner, 2026-12-27: "why doesn't the task open right away ... things should be instant"): his line stood under
  // New's own form - its box, its modes, a swarm's settings - until the task was made. The form is kept (a start that fails gives it back), not shown
  const sent = !!sentLine && !err;
  return (
    <Shell {...shell}>
      {/* ...in the page, its words stand on the same left edge as the other tabs' heads (CanvasBrowse BrowseFrame) */}
      {sent && <Box data-tq-new-starting="" sx={{ px: 2, pt: 1, pb: 4, minHeight: inline ? "min(60vh, 520px)" : 220 }}><SentLine text={sentLine} /></Box>}
      <DialogTitle sx={{ display: sent ? "none" : "flex", alignItems: "center", gap: 1, ...(inline ? { px: 2, pt: 1.75 } : {}) }}>
        <Box sx={{ flex: 1 }}>{TITLE[kind] || "What are we starting?"}</Box>
        {!inline && <IconButton aria-label="Close new task" size="small" onClick={close}><CloseIcon sx={{ fontSize: 17 }} /></IconButton>}
      </DialogTitle>

      {/* NEW IS ONE BOX (the owner, TQ-1397: "we could have new as you just ask ... you ask the agent what you need and it should do it"): no
          tabs. The words go to the Assistant, which makes them what they are - an agent's job it starts, a routine, a report, a dashboard,
          a skill, a message, a meeting, a goal or a note (concierge._new) - and that card comes up in the chat with only its own fields */}
      <DialogContent sx={{ display: sent ? "none" : "flex", flexDirection: "column", gap: 2, pt: 2.5, ...(inline ? { px: 2 } : {}) }}>
        {kind === "send" && (
          <>
            <Box>
              <Label>Channel</Label>
              <Box sx={{ display: "flex", gap: 0.75, flexWrap: "wrap" }}>
                {targets.map((t) => (
                  <Box key={t.channel} component="button" type="button" aria-pressed={channel === t.channel} onClick={() => { setChannel(t.channel); setTo(""); setEmailTo([]); setCc([]); }}
                    sx={{ display: "flex", alignItems: "center", gap: 0.75, px: 1.25, py: 0.75, cursor: "pointer",
                      border: `1px solid ${channel === t.channel ? ACCENT : BORDER}`, borderRadius: 2,
                      boxShadow: channel === t.channel ? `inset 0 0 0 1px ${ACCENT}` : "none",
                      fontSize: 12.5, fontWeight: 600, color: channel === t.channel ? INK : DIM }}>
                    <ChannelIcon channel={t.channel} sx={{ fontSize: 15 }} />{t.channel}
                  </Box>
                ))}
                {targetError ? <Alert severity="error" action={<Button color="inherit" onClick={() => setTargetAttempt((i) => i + 1)}>Retry</Button>}>
                  Couldn't load sending channels.
                </Alert> : !targets.length && <Typography role="status" variant="caption" sx={{ color: DIM }}>
                  {targetsRead ? "Connect a mailbox or turn on replies for a chat to send messages." : "Loading sending channels…"}
                </Typography>}
              </Box>
            </Box>
            <Box>
              <Label>To</Label>
              {channel === "email" ? (
                <EmailRecipients value={emailTo} onChange={setEmailTo} options={chanTargets} label="To"
                  placeholder="Search contacts or type any email address" />
              ) : <ChatRecipient key={channel} channel={channel} options={chanTargets}
                value={chanTargets.find((target) => target.to === to) || (to ? { to, name: "" } : null)}
                onChange={(target) => setTo(target?.to || "")} />}
            </Box>
            {channel === "email" && (
              <Box>
                <Label>CC</Label>
                <EmailRecipients value={cc} onChange={setCc} options={chanTargets} label="CC"
                  placeholder="Search contacts or type any email address" />
                <Typography variant="caption" sx={{ color: FAINT, display: "block", mt: 0.75 }}>
                  Drafts use STYLE.md. Docs → STYLE.md → Generate from history learns your recurring email signature.
                </Typography>
              </Box>
            )}
          </>
        )}

        {kind === "agent" && (
          <>
            {deskOn && (
              <FormControlLabel sx={{ ml: 0 }} control={<Checkbox size="small" checked={desk} onChange={(e) => setDesk(e.target.checked)} />}
                label={<Typography variant="body2">Needs desktop - its agent may operate the desktop apps on this computer</Typography>} />
            )}
          </>
        )}

        {REPEATS.includes(kind) && (
          // ...THE DESCRIBE BOX IS THE CHAT'S NOW (2026-10-30): its builder comes up, and the Assistant sets it up there with you - or by hand
          <Box data-tq-new-repeat={kind} sx={{ display: "flex", alignItems: "center", gap: 1, flexWrap: "wrap" }}>
            <SetupWithAi kind={kind} words={kind === initialKind ? initialText : ""} onOpen={() => { onClose?.(); openAppLink(NEW_HASH[kind]); }} />
            <Button size="small" onClick={() => { onClose?.(); openAppLink(NEW_HASH[kind]); }}>Set it up by hand</Button>
          </Box>
        )}

        {kind === "meeting" && (
          // ...its own form, its own Find times: the pick is the press, so the footer keeps only Cancel
          <NewMeeting renderTo={(p) => <EmailRecipients {...p} />} options={mailTargets} initial={initialKind === "meeting" ? initialMeeting || { about: initialText } : {}}
            onPicked={(d) => { setOk(`${d.ref} — the invite is drafted in its chat, waiting for your ${btn("approve")}. Nothing went out.`); onDone?.(); onOpenTask?.(d.taskId); }} />
        )}

        {agentBox ? <Box data-tq-new-agent-box="">
          {kind !== "chat" && <Label>{aboutLabel}</Label>}{/* ...New's own box: its title already asks it */}
          {/* ...THE CHAT'S OWN BOX (AgentSummary.PromptBox): paperclip, words, mic, Send - typing and Send make the task, start its agent and open
              its chat. With no AI connected it says so, with the way to connect one */}
          <PromptBox words={words} pics={pics} busy={busy} onSend={submit} label={aboutLabel} title={verb} autoFocus where="new" picks={kind === "chat" ? boxPicks : null}
            placeholder={kind === "chat" ? "build a website · an overdue-invoices report · reply to Erin" : coding ? "work out why the nightly export drops the last facility" : "why did Site 3's census move four points in July?"}
            sendOff={(coding ? noCodingTool : noAi) || (debating && !selectedPair)} extra={(!debating || leads) && (coding ? !!codingOptions.length : !noAi && !!generalBrains.length) && <SwitchAi ask={aiAsk}
              title={leads ? LEADS : "The AI this job starts on - pick another AI or model"} onPick={pickAi} />} />
          {kind === "chat" && !noAi && <DebatePicker swarm={swarm} swarmWait={swarmWait(candidatePick, known)} roles={roles} choices={choices} pair={pair} change={setPair} busy={busy} primary={ai} />}
          {coding && agentsRead && noCodingTool && <Box sx={{ mt: 0.75 }}><NoCodingTool /></Box>}
          {!coding && noAi && <Typography data-tq-new-no-ai="" variant="caption" sx={{ color: DIM, display: "block", mt: 0.75 }}>
            No AI is connected, so an agent can't run this yet - <Box component="a" href={place("ai").href}
              target="_blank" rel="noopener noreferrer" sx={{ color: "inherit", fontWeight: 600 }}>connect one in a new tab</Box>.</Typography>}
        </Box> : !REPEATS.includes(kind) && kind !== "meeting" && <Box>
          <Label>{aboutLabel}</Label>
          <AboutField ref={aboutRef} kind={kind} onReady={setHasAbout} bus={said} pics={pics} initial={initialText} onWords={setText} label={aboutLabel} />
          {kind === "send" && (
            <Typography variant="caption" sx={{ color: FAINT, display: "block", mt: 0.75 }}>
              Shorthand is fine — this is what you are telling the drafter, not what they read.
            </Typography>
          )}
          {kind === "skill" && (
            <Typography variant="caption" sx={{ color: FAINT, display: "block", mt: 0.75 }}>
              It opens under Reports → Skills, where Taskuary drafts the steps with you — Approve there saves it.
            </Typography>
          )}
        </Box>}

        {kind === "goal" && (
          <>
            <Box>
              <Label>By</Label>
              <TextField type="date" size="small" value={by} onChange={(e) => setBy(e.target.value)} inputProps={{ "data-tq-field": "by", "data-tq-label": "By" }} sx={{ "& .MuiInputBase-root": { fontSize: 13, bgcolor: "var(--tq-panel, #fcfaf7)" } }} />
              <Typography sx={{ fontSize: 11, color: FAINT, mt: 0.5 }}>The date shows on the goal's row on your rail, as "due" and the day.</Typography>
            </Box>
            <Box>
              <Label>Who is involved</Label>
              <TextField fullWidth size="small" value={who} onChange={(e) => setWho(e.target.value)} placeholder="Ray Colton, Payworth (Marcus), the coding agent"
                inputProps={{ "data-tq-field": "who", "data-tq-label": "Who is involved" }}
                sx={{ "& .MuiInputBase-root": { fontSize: 13, bgcolor: "var(--tq-panel, #fcfaf7)" } }} />
              <Typography sx={{ fontSize: 11, color: FAINT, mt: 0.5 }}>People it may chase and systems it may touch. Anyone else is a question to you first.</Typography>
            </Box>
            <Box>
              <Label>And then</Label>
              <Box sx={{ display: "flex", gap: 1 }}>
                <Fork on={plan} onClick={() => { planPicked.current = true; setPlan(true); }} title="Plan it and show me"
                  hint="the AI proposes the steps from your words; you cut or add, then start the first one. It lands on the rail as a goal." />
                <Fork on={!plan} onClick={() => { planPicked.current = true; setPlan(false); }} title="Track it, I have the plan"
                  hint="type the steps yourself on the task; it chases the people on them and reports against the date." />
              </Box>
            </Box>
          </>
        )}

        {kind === "note" && (
          <Box>
            <Label>Come back to it</Label>
            {/* the note's row is stamped with WHEN IT IS FOR, so the Timeline's own clock is the
                reminder: it sits in that day, out of the way until then (ownwork.note) */}
            {/* ...it and the goal's By and Who are named for the Assistant (pageView.labelOf): a box with no label of its own was never on
                the view it was sent, so "come back to it friday" had nothing to fill (2026-11-02) */}
            <TextField type="datetime-local" size="small" value={when} onChange={(e) => setWhen(e.target.value)}
              inputProps={{ "data-tq-field": "when", "data-tq-label": "Come back to it" }}
              sx={{ "& .MuiInputBase-root": { fontSize: 13, bgcolor: "var(--tq-panel, #fcfaf7)" } }} />
            <Typography variant="caption" sx={{ color: FAINT, display: "block", mt: 0.75 }}>
              Leave it empty for now. A date puts the row in that day and it stays quiet until then.
            </Typography>
          </Box>
        )}

        {unplanned && <Alert severity="warning" onClose={() => setUnplanned(null)}>
          Goal saved. Planning didn't start. Open the goal to retry or add steps yourself.
          <Button color="inherit" onClick={() => onOpenTask?.(unplanned)}>Open goal</Button>
        </Alert>}
        {err && <Alert severity="error"
          action={errAi ? <ConnectAi onGo={() => onClose?.()} /> : null}>{err}</Alert>}
        {ok && <Alert severity="success">{ok}</Alert>}
      </DialogContent>

      {/* ...NO CANCEL BESIDE THE × (the design walk, 2026-11-20: two ways to close one card) - the × at its top and Esc close it */}
      {!REPEATS.includes(kind) && kind !== "meeting" && !agentBox && <ButtonBar>
        {/* ...a skill's Set up with AI opens the build in the chat: a door, out of the Assistant's view (the owner, 2026-11-02) */}
        <Button size="small" variant="contained" disableElevation disabled={!canGo || busy} onClick={submit}
          {...(kind === "skill" ? { "data-tq-view-skip": "" } : {})}
          startIcon={busy ? <CircularProgress size={12} sx={{ color: "#fff" }} /> : null}>{busy ? "Working…" : verb}</Button>
      </ButtonBar>}
    </Shell>
  );
}
