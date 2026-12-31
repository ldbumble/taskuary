// Settings: a rail on the left that is the whole map - every page, and under it the sections
// that page stacks - beside one scrolling page. Picking a section scrolls to it; it does not
// swap the page out, so a knob two sections down is one scroll away rather than a tab hunt.
// Search reaches EVERYTHING (knobs, rules, help text, the section names themselves)
// and lands you on the same anchor, under the same path the rail shows.
import React, { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { BrowseSearch } from "./BrowseSearch.jsx";
import { logWords, settingsWords } from "./pageWords.js";
import { nameRank, terms } from "./searchHits.js";
import { passes, readWords } from "./searchWords.js";
import { sectionOr } from "./browseSection.js";
import { refreshCapabilities, useCapabilities } from "./capabilities.js";
import { nothingMatches } from "./searchHits.js";
import { matches, placeHits } from "./settingsSearch.js";
import { placeName } from "./words.js";
import { focusPlace, openAppLink, ownerHref } from "./appLinks.js";
import {
  Alert, Box, Button, Chip, CircularProgress, Dialog, DialogContent,
  DialogTitle, IconButton, InputAdornment, MenuItem, Select, Switch, TextField, Typography,
} from "@mui/material";
import { ButtonBar } from "./ButtonBar.jsx";
import AddIcon from "@mui/icons-material/Add";
import PlayArrowIcon from "@mui/icons-material/PlayArrow";
import { SOUNDS, playSound } from "./handraise.js";
import DeleteOutlineIcon from "@mui/icons-material/DeleteOutline";
import SearchIcon from "@mui/icons-material/Search";
import HelpOutlineIcon from "@mui/icons-material/HelpOutline";
import VerifiedIcon from "@mui/icons-material/Verified";
import TuneIcon from "@mui/icons-material/Tune";
import AltRouteIcon from "@mui/icons-material/AltRoute";
import AccountCircleIcon from "@mui/icons-material/AccountCircle";
import ExpandMoreIcon from "@mui/icons-material/ExpandMore";
import AiDefaults from "./AiDefaults.jsx";
import { RecentRoutes, TodayUsage } from "./RouteRules.jsx";
import AgentPermissions from "./AgentPermissions.jsx";
import SharedLinks from "./SharedLinks.jsx";
import DiskUsed from "./DiskUsed.jsx";
import SavedSignins from "./SavedSignins.jsx";
import SignupsUse from "./SignupsUse.jsx";
import HandSignature from "./HandSignature.jsx";
import SendFilter from "./SendFilter.jsx";
import AboutYou from "./AboutYou.jsx";
import UpdateCard from "./UpdateCard.jsx";
import SystemUpdateAltIcon from "@mui/icons-material/SystemUpdateAlt";
import api from "./api";
import { readSignature } from "./signatureRead.js";
import AgentSignature from "./AgentSignature.jsx";
import { useSaveNote } from "./SaveNote.jsx";
import { PANEL2, BORDER, DIM, FAINT, INK, ACCENT2, card, label, mono, ACTION_COLORS } from "./theme.jsx";
import { ChannelIcon, Empty, useAgents } from "./ui.jsx";
import MemoryLines from "./MemoryLines.jsx";
import { RecentlyDeleted, UndoLine, removeNow } from "./Removed.jsx";
import { normalizeBrainOptions } from "./brainOptions.js";
import { recordRow, workingTable } from "./workingNumbers.js";
import { mailboxChoices, mailboxValue } from "./ruleMailbox.js";
import { ABOUT_SECTIONS, AUDIT_SECTIONS, onePage, secId, pageId, scrollToSection, sectionOffset, SCROLL_TOP } from "./settingsMap.js";
import { glance } from "./settingsGlance.js";
import MenuBookIcon from "@mui/icons-material/MenuBook";
import DocsView, { OPERATOR_DOCS } from "./DocsView.jsx";
import LinesSetting from "./LinesSetting.jsx";
import TrustedSenders from "./TrustedSenders.jsx";
import DetailSlider, { chatDefaultsChanged } from "./DetailSlider.jsx";
import { asLevel } from "./chatDetail.js";
import { label as btnLabel } from "./buttons.js";
import PhoneChats from "./PhoneChats.jsx";
import ChatPicker from "./ChatPicker.jsx";
import { noChats } from "./chatPicker.js";
import { CHANNEL_NAME, PHONE_GROUP, PHONE_PAGE, SETUP_STEPS, canHandOver, doorwayStatus } from "./phoneChats.js";
import SmartphoneIcon from "@mui/icons-material/Smartphone";


const KINDS = ["keyword", "sender", "sender_domain", "noreply", "first_time_sender"];
// the stored names are the engine's (policy.py); these are what the owner reads
const KIND_LABEL = { keyword: "Words in the subject or body", sender: "From a sender", sender_domain: "From anyone at a domain",
  noreply: "From an automated address (no-reply)", first_time_sender: "From someone who never wrote before" };
const PATTERN_LABEL = { keyword: "Words to look for — separate several with |, e.g. newsletter|unsubscribe",
  sender: "Addresses — separate several with |, e.g. alerts@vendor.example", sender_domain: "Domains — separate several with |, e.g. vendor.example" };
// skip = never shows on the timeline at all (flood senders); ignore = shows, no task
const ACTIONS = ["skip", "ignore", "escalate"];
const ACTION_LABEL = { skip: "Skip — hide it completely", ignore: "Ignore — keep it visible, never a task",
  escalate: "Escalate — always yours to decide, marked urgent" };
// "ignore" because it is the gentlest of the three - the old default, "draft", was honoured nowhere
// (policy.py) and a rule saved with it looked set and never fired
const NEW_POLICY = { Name: "", Kind: "keyword", Pattern: "", Action: "ignore", Reason: "", SortOrder: 100, Active: true };

// THE EMAIL SIGNATURE, CHECKED (the owner, 2026-10-16: "pull the signature from the email and use that in emails ... have a setting so
// they can check it that it looks good"): the exact block, a preview under an email, and Read it from my sent mail - which fills the
// box and saves, since what it read is what the owner then sees and can still change
function SignatureSetting({ value, save }) {
  const [text, setText] = useState(value), [busy, setBusy] = useState(false), [note, setNote] = useState("");
  const [boxes, setBoxes] = useState(null), [offer, setOffer] = useState("");   // each mailbox's own (null: not read yet); the one read off the sent mail, unconfirmed
  // what the account signs with by itself while nothing is typed here - the one its sent mail plainly ends with (signatures.account)
  const [acct, setAcct] = useState({ accounts: [] });
  useEffect(() => { setText(value); }, [value]);
  // ...SAVED AS IT IS TYPED, a moment after the last key (the walk, 2026-11-21: it saved only on leaving the box, and a page left from it kept nothing)
  useEffect(() => { if (text === value) return undefined; const t = setTimeout(() => save(text.trim()), 800); return () => clearTimeout(t); }, [text]);  // eslint-disable-line react-hooks/exhaustive-deps
  // OFFERED ONCE (2026-10-28): with nothing saved, the signature the sent mail ends with is read and put to the owner to confirm -
  // never saved behind their back
  useEffect(() => {
    let live = true;
    api.get("/api/signature").then(({ data }) => {
      if (!live) return;
      setBoxes(data.mailboxes || []);
      setAcct({ accounts: data.accounts || [] });
      if (data.offer) api.post("/api/signature/learn", {}, { timeout: 120_000 }).then(({ data: d }) => live && d.signature && setOffer(d.signature)).catch(() => {});
    }).catch(() => {});
    return () => { live = false; readSignature(); };          // ...the next card opens with what was set here
  }, []);
  const read = async () => {
    setBusy(true); setNote(""); setOffer("");
    try {
      const { data } = await api.post("/api/signature/learn", {}, { timeout: 120_000 });
      if (data.signature) { setText(data.signature); save(data.signature); setNote("Read from your sent mail - check it below."); }
      else setNote("Your sent mail has no closing lines in common - type it in.");
    } catch (e) { setNote(e?.response?.data?.detail || "Couldn't read your sent mail."); }
    setBusy(false);
  };
  const saveBox = (address, signature) => api.post("/api/signature/mailbox", { address, signature })
    .then(() => setBoxes((bs) => (bs || []).map((b) => (b.address === address ? { ...b, signature } : b))))
    .catch(() => setNote(`Couldn't save the one for ${address}.`));
  return (
    <Box data-tq-signature="" sx={{ display: "grid", alignItems: "center", columnGap: 2, rowGap: 1.25,
      gridTemplateColumns: "minmax(0, 1fr) auto", containerType: "inline-size",
      "&:has([data-saved-animation])": { gridTemplateColumns: "repeat(2, minmax(0, 1fr))" },
      "& > *": { "@container (max-width: 850px)": { gridColumn: "1 / -1" } },
      "&:has([data-agent-editor]) > :not([data-agent-editor])": { display: "none" },
      "& > [data-agent-editor]": { gridColumn: "1 / -1" } }}>
      <Box sx={{ display: "flex", flexDirection: "column", gap: 1.25, minWidth: 0 }}>
        {offer && !text.trim() && (
          <Box data-tq-signature-offer="" sx={{ border: `1px solid ${BORDER}`, borderRadius: 1.5, bgcolor: "var(--tq-panel, #fff)", px: 1.5, py: 1 }}>
            <Typography sx={{ fontSize: 12, color: DIM, mb: 0.5 }}>Your sent mail ends with this - is it your signature?</Typography>
            <Typography sx={{ fontSize: 12.5, color: INK, whiteSpace: "pre-line" }}>{offer}</Typography>
            <Box sx={{ display: "flex", gap: 1, mt: 1 }}>
              <Button size="small" variant="contained" disableElevation onClick={() => { setText(offer); save(offer); setOffer(""); }}>Use this</Button>
              <Button size="small" onClick={() => setOffer("")}>Not this</Button>
            </Box>
          </Box>
        )}
        <TextField multiline minRows={2} size="small" value={text} onChange={(e) => setText(e.target.value)}
          sx={{ bgcolor: "var(--tq-panel, #fff)" }} label="Default signature · plain text" placeholder="Enter your name and sign-off"
          InputLabelProps={{ shrink: true }} inputProps={{ style: { fontSize: 13 }, "aria-label": "Email signature" }}
          onBlur={() => text !== value && save(text.trim())} />
        {!text.trim() && !!acct.accounts.length && (
          <Box component="details" data-tq-account-signature="" sx={{ fontSize: 12, color: DIM, "& summary": { cursor: "pointer" } }}>
            <summary>Signatures found in sent mail</summary>
            {acct.accounts.map((account) => <Box key={account.address} sx={{ mt: 1, whiteSpace: "pre-line", overflowWrap: "anywhere" }}>
              <strong>{account.address}</strong>{"\n"}{account.signature}
            </Box>)}
          </Box>
        )}
      </Box>
      <AgentSignature value={text} disabled={busy} onUse={(v) => { setText(v); save(v); setNote(""); }}>
        <Button size="small" variant="outlined" disabled={busy} onClick={read}>{busy ? "Reading…" : "Read from sent mail"}</Button>
      </AgentSignature>
      {note && <Typography role="status" sx={{ gridColumn: "1 / -1", fontSize: 12, color: DIM }}>{note}</Typography>}
      {!!boxes?.length && <Box component="details" sx={{ gridColumn: "1 / -1", fontSize: 13, color: DIM, "& summary": { cursor: "pointer" } }}>
        <summary>Mailbox signatures{boxes.some((b) => b.signature) && ` (${boxes.filter((b) => b.signature).length} custom)`}</summary>
        <Box sx={{ display: "grid", gridTemplateColumns: "repeat(auto-fit, minmax(min(100%, 320px), 1fr))", gap: 1.5, mt: 1.5 }}>
          {boxes.map((b) => <MailboxSignature key={b.address} box={b} save={saveBox} />)}
        </Box>
      </Box>}
    </Box>
  );
}
// THE POST SIGNATURE (the owner, 2026-12-11): how he usually signs off a post, offered to his agent as a fact (signatures.told) - the
// agent writes the whole post, and its card shows exactly what goes up. Drawn under a post so he sees how one would end
function PostSignatureSetting({ value, save }) {
  const [text, setText] = useState(value);
  useEffect(() => { setText(value); }, [value]);
  useEffect(() => { if (text === value) return undefined; const t = setTimeout(() => save(text.trim()), 800); return () => clearTimeout(t); }, [text]);  // eslint-disable-line react-hooks/exhaustive-deps
  return (
    <Box data-tq-post-signature="" sx={{ display: "flex", flexDirection: "column", gap: 1, width: "100%", maxWidth: 460 }}>
      <TextField multiline minRows={2} value={text} onChange={(e) => setText(e.target.value)} sx={{ bgcolor: "var(--tq-panel, #fff)" }}
        inputProps={{ style: { fontSize: 12.5 }, "aria-label": "Post signature" }} onBlur={() => text !== value && save(text.trim())} />
      <Box sx={{ border: `1px solid ${BORDER}`, borderRadius: 1.5, bgcolor: "var(--tq-panel, #fff)", px: 1.5, py: 1, fontSize: 12.5, whiteSpace: "pre-line", color: INK }}>
        {"We opened the new portal to every team today.\n\n"}{text.trim() || <span style={{ color: DIM }}>(nothing is offered - the agent ends a post as it fits)</span>}
      </Box>
    </Box>
  );
}

// one mailbox's own signature, saved on the card that sends as it (outbound.card_signature) - blank: the default above
function MailboxSignature({ box, save }) {
  const [text, setText] = useState(box.signature || "");
  useEffect(() => { setText(box.signature || ""); }, [box.signature]);
  return (
    <TextField data-tq-mailbox-signature={box.address} multiline minRows={2} size="small" value={text} sx={{ bgcolor: "var(--tq-panel, #fff)" }}
      label={`From ${box.address}`} helperText="Blank uses the default." onChange={(e) => setText(e.target.value)}
      inputProps={{ style: { fontSize: 12.5 } }} onBlur={() => text.trim() !== (box.signature || "") && save(box.address, text.trim())} />
  );
}

import schema from "../../taskuary/settings_schema.json";
import MorningDigest from "./MorningDigest.jsx";
// ONE VOCABULARY for the knobs, in taskuary/settings_schema.json - the assistant reads the same file
// (settings_schema.py, appfacts.py), so a knob is called the same thing on this page and in the chat.
const KNOB_META = schema.knobs;
// "Assistant on your phone" is its own tab, not a row inside Assistant: the rest of that tab is
// how the assistant BEHAVES (how many lines, how long a follow-up waits), and this is where you
// can reach it at all - a different question, asked once, for every channel (the owner,
// 2026-09-17: "make the assistant -> whatsapp/telegram section separate").
/* ── WHERE YOU CAN TALK TO THE ASSISTANT ────────────────────────────────────────────────
   One question - "where can I reach it, and when may it listen" - that used to be three places:
   a bare text box asking for a chat id on the WhatsApp card, another on the Telegram card, and the
   standing permission over here under Notifications, whose own help text had to end with "name the
   Assistant chat on the WhatsApp or Telegram card under Connections first". A setting that tells
   you to go somewhere else to finish is the split this replaces (the owner, 2026-09-17).

   Only chats you are ALONE in are offered, and that is enforced again on the way in
   (remote_assistant.use_chat) - the picker is a convenience, not the guard. */
// the service's own spelling (phoneChats.CHANNEL_NAME): capitalize made "Whatsapp", and the button said "Open the whatsapp card"
const PhoneDoorways = ({ onNavigate }) => {
  const [rows, setRows] = useState(null);
  const [handoff, setHandoff] = useState(null);   // the walk handed to a chat right now ({channel, chat}), or null
  const [busy, setBusy] = useState("");
  const [err, setErr] = useState("");     // could not READ the channels
  const [wErr, setWErr] = useState("");   // could not WRITE a choice
  // A REQUEST THAT FAILED IS NOT AN EMPTY ANSWER. Catching the error into an empty list made a
  // 404 - the app still running the Python from before this shipped - read as "you have no WhatsApp
  // or Telegram connection", which is a lie about the owner's own setup, and the one thing a
  // settings page must never tell you (2026-09-17: "don't see anything there just one setting?").
  const load = useCallback(async () => {
    try { const { data } = await api.get("/api/assistant/doorways"); setRows(data.data || []); setHandoff(data.handoff || null); setErr(""); }
    catch (e) {
      setRows(null);
      setErr(e?.response?.status === 404
        ? "This page needs a newer Taskuary than the one running — restart the app and it appears."
        : (e?.response?.data?.detail || "could not read your channels just now"));
    }
  }, []);
  useEffect(() => { load(); }, [load]);
  // the list fills from chats the app has SEEN, so the owner is told to go and message themselves -
  // coming back to this window is the moment to look again, without a reload
  useEffect(() => { const f = () => load(); window.addEventListener("focus", f); return () => window.removeEventListener("focus", f); }, [load]);
  useEffect(() => {
    if (!handoff) return;
    const timer = setInterval(() => { if (!document.hidden) load(); }, 60000);
    return () => clearInterval(timer);
  }, [handoff, load]);
  const [looking, setLooking] = useState(false);
  const lookAgain = async () => { setLooking(true); await load(); setLooking(false); };
  // a button, not a sentence that names a tab: the card opens with the chat already in front of you
  const toCard = (channel) => openAppLink(`connector=${channel || ""}`);
  const choose = async (channel, chat) => {
    setTestResult("");
    setBusy(channel); setWErr("");
    try { await api.post("/api/assistant/doorways", { channel, chat }); await load(); }
    catch (e) { setWErr(e?.response?.data?.detail || "could not set that chat"); }
    setBusy("");
  };
  const listen = async (channel, how) => {
    setBusy(channel); setWErr("");
    try { await api.post("/api/assistant/doorways/listens", { channel, listens: how }); await load(); }
    catch (e) { setWErr(e?.response?.data?.detail || "could not change that"); }
    setBusy("");
  };
  // HAND THE WALK TO THE PHONE, from here too - the Assistant tab's "Walk me through them in …" by the same road (remote_assistant.start_handoff):
  // it says hello in that chat and the desktop keeps working. Taking it back is the same press the tab's Walk it here makes.
  const [testResult, setTestResult] = useState("");
  const testChat = async ({ channel, chat }) => {
    setBusy(channel); setWErr(""); setTestResult("");
    try {
      await api.post("/api/assistant/doorways/test", { channel, chat });
      setTestResult(chat);
    } catch (e) { setWErr(e?.response?.data?.detail || "Could not send the test. Check the chat connection."); }
    finally { setBusy(""); }
  };
  const walk = async (channel, back = false, mode = "desktop") => {
    setBusy(channel); setWErr("");
    try { await api.post(back ? "/api/concierge/handoff/end" : "/api/concierge/handoff", back ? {} : { channel, mode }); await load(); }
    catch (e) { setWErr(e?.response?.data?.detail || (back ? "could not take the walk back" : "could not hand the walk over")); }
    setBusy("");
  };
  return (
    <Box sx={{ mb: 2 }}>
      {(rows || []).map((r) => {
        return (
          <Box key={`${r.channel}-${r.connectorId}`} sx={{ py: 2, borderBottom: `1px solid ${BORDER}` }}>
            <Box sx={{ display: "flex", gap: 1.5, alignItems: "center", flexWrap: "wrap" }}>
              <Typography sx={{ color: INK, fontWeight: 600, fontSize: 13.5, minWidth: 92, textTransform: "capitalize" }}>
                {CHANNEL_NAME[r.channel] || r.channel}
              </Typography>
              {!r.live ? (
                <Box sx={{ display: "flex", alignItems: "center", gap: 1, flexWrap: "wrap" }}>
                  <Typography variant="body2" sx={{ color: DIM }}>not switched on yet</Typography>
                  <Button size="small" variant="outlined" onClick={() => toCard(r.connectorId || r.channel)}>Open the {CHANNEL_NAME[r.channel] || r.channel} card</Button>
                </Box>
              ) : r.bot ? (
                <>
                  <Typography variant="body2" sx={{ color: DIM }}>{r.listens === "off" ? "Listening off" : r.socket}{r.chat ? " · Private chat paired" : ""}</Typography>
                  {/* PAIRED BY HIS PRESS, as a Telegram chat is picked (the owner, 2026-12-18): each private message the bot has had, his to choose */}
                  {!r.chat && (r.options || []).map((o) => (
                    <Box key={o.to} sx={{ display: "flex", alignItems: "center", gap: 0.75 }}>
                      <Typography variant="body2" sx={{ color: INK }}>{o.name}</Typography>
                      <Button size="small" variant="outlined" disabled={busy === r.channel} data-tq-use-chat={o.to} onClick={() => choose(r.channel, o.to)}
                        title={`Only this person's private chat with the bot reaches Taskuary from then on - check it is yours`}>Use this chat</Button>
                    </Box>))}
                  {r.chat ? <Button size="small" disabled={busy === r.channel} onClick={() => choose(r.channel, "")} sx={{ fontSize: 11.5 }}>disconnect</Button>
                    : <Button size="small" disabled={looking} onClick={lookAgain}>Look again</Button>}
                  <Button size="small" onClick={() => toCard(r.connectorId)}>Manage bot</Button>
                </>
              ) : (
                <>
                  {/* the one chat picker (ChatPicker.jsx) - Agent channels below draw the same one */}
                  <ChatPicker options={r.options} value={r.chat || ""} disabled={busy === r.channel} onChange={(to) => choose(r.channel, to)}
                    onLook={r.chat ? null : lookAgain} looking={looking} noOptionsText={noChats(r.channel)}
                    placeholder="not connected — pick the chat that is only you" />
                  {r.chat && <Button size="small" disabled={busy === r.channel}
                    onClick={() => choose(r.channel, "")} sx={{ fontSize: 11.5 }}>disconnect</Button>}
                </>
              )}
            </Box>
            {/* WHEN, asked of this channel. The answer differs by channel - your own phone is not
                your bot - so a single switch under both rows was answering for both at once. */}
            {r.live && (r.chat || r.bot) && (
              <Box sx={{ display: "flex", gap: 1.5, alignItems: "center", mt: 1, ml: { sm: 12.5 }, flexWrap: "wrap" }}>
                <Select size="small" value={r.listens || "walk"} disabled={busy === r.channel}
                  sx={{ bgcolor: "var(--tq-panel, #fff)", fontSize: 12.5, minWidth: 260 }}
                  onChange={(e) => listen(r.channel, e.target.value)}>
                  <MenuItem value="always" sx={{ fontSize: 12 }}>Whenever I message it</MenuItem>
                  <MenuItem value="during" sx={{ fontSize: 12 }}>Only during a walkthrough</MenuItem>
                  <MenuItem value="off" sx={{ fontSize: 12 }}>Off</MenuItem>
                  <MenuItem value="walk" sx={{ fontSize: 12 }}>After the first handoff (keeps listening)</MenuItem>
                </Select>
                <Typography variant="caption" sx={{ color: FAINT, flex: 1, minWidth: 200 }}>
                  {r.listens === "off" ? "No Assistant replies. Your connection stays linked."
                    : r.listens === "during" ? "Replies stop when you end the walk. After a break, type /resume in your chat."
                    : r.listens === "always"
                    ? "Anything you type there runs the same walk the chat here runs — and may include private mail, tasks, reviews and agent output."
                    : "Quiet until you hand a walk over from the chat here. Once a walk comes back, that chat keeps listening, so a message there picks it up again."}
                </Typography>
              </Box>
            )}
            {/* WHERE IT STANDS, in words - and the steps while no chat is picked, since a chat is offered only once Taskuary has seen it */}
            {(() => {
              const st = doorwayStatus(r, handoff), steps = st.state === "unset" ? SETUP_STEPS[r.channel] || [] : [];
              if (st.state === "off") return null;          // the row above already says so, beside the button to its card
              return (
                <Box data-tq-doorway-state={st.state} sx={{ mt: 1, ml: { sm: 12.5 } }}>
                  <Box sx={{ display: "flex", gap: 1, alignItems: "center", flexWrap: "wrap" }}>
                    <Typography variant="body2" sx={{ color: st.state === "off" || st.state === "unset" ? DIM : "var(--tq-success, #47654a)", fontWeight: 600, fontSize: 12.5 }}>{st.line}</Typography>
                    {canHandOver(r, handoff) && <Button size="small" variant="outlined" disabled={busy === r.channel} data-tq-hand-walk={r.channel}
                      startIcon={<ChannelIcon channel={r.channel.replace(/_bot$/, "")} sx={{ fontSize: 14 }} />} onClick={() => walk(r.channel)}
                      title={`I say hello in ${CHANNEL_NAME[r.channel] || r.channel} and take you through what is waiting there; the desktop keeps working beside it`}>
                      Walk me through them in {CHANNEL_NAME[r.channel] || r.channel}</Button>}
                    {["idle", "paused"].includes(st.state) && <Button size="small" variant="outlined" disabled={!!busy} onClick={() => walk(r.channel, false, "resume")}>Resume on phone</Button>}
                    {["idle", "paused", "walking"].includes(st.state) && <Button size="small" disabled={!!busy} onClick={() => walk(r.channel, false, "restart")}>Start over</Button>}
                    {["idle", "paused", "walking"].includes(st.state) && <Button size="small" disabled={busy === r.channel} onClick={() => walk(r.channel, true)}>{btnLabel("walk_here")}</Button>}
                  </Box>
                  {r.chat && r.listens !== "off" && (
                    <Box sx={{ mt: 1, maxWidth: 600, bgcolor: "var(--tq-panel, #fff)", border: `1px solid ${BORDER}`, borderRadius: 2, p: 1.5 }}>
                      <Typography variant="body2" sx={{ fontWeight: 600 }}>Try it on your phone</Typography>
                      <Typography variant="body2" sx={{ color: DIM, mt: .5 }}>
                        {r.channel === "slack_bot" ? "Use /taskuary menu, /taskuary next, /taskuary back or /taskuary pause in the paired bot DM." : <>{r.listens === "always" || ["idle", "paused", "walking"].includes(st.state) ? "Type /menu in your selected chat, then choose Just what needs me." : "Start or resume a walk here, then type /menu in your chat."}
                        {" "}Use /next to pass a task, /back to revisit it and /pause to save your place.</>} Keep this computer awake and online.
                      </Typography>
                      <Button size="small" disabled={!!busy} onClick={() => testChat(r)}>Send test message</Button>
                      {testResult === r.chat && <Typography role="status" variant="caption">Sent. Check your selected chat for the test message.</Typography>}
                    </Box>
                  )}
                  {st.state === "unset" && r.channel === "whatsapp" && r.options?.length === 1 && r.options[0].mine && (
                    <Box sx={{ mt: 1 }}>
                      <Button size="small" variant="outlined" disabled={!!busy} onClick={() => choose(r.channel, r.options[0].to)}>
                        Use {r.options[0].name || "my private chat"} and send greeting
                      </Button>
                    </Box>
                  )}
                  {!!steps.length && <Box component="ol" sx={{ m: 0, mt: 0.5, pl: 2.25, color: DIM, fontSize: 12.5, lineHeight: 1.6 }}>
                    {steps.map((s) => <li key={s}>{s}</li>)}</Box>}
                </Box>);
            })()}
          </Box>
        );
      })}
      {err && (
        <Typography variant="body2" sx={{ color: "var(--tq-danger, #6b2733)", py: 2 }}>{err}</Typography>
      )}
      {rows && !rows.length && (
        <Box sx={{ py: 2, display: "flex", alignItems: "center", gap: 1.5, flexWrap: "wrap" }}>
          <Typography variant="body2" sx={{ color: DIM }}>No assistant connection yet — add one and it appears here.</Typography>
          <Button size="small" variant="outlined" onClick={() => toCard("whatsapp")}>Set up WhatsApp</Button>
          <Button size="small" variant="outlined" onClick={() => toCard("telegram")}>Set up Telegram</Button>
        </Box>
      )}
      {rows === null && !err && <Typography variant="body2" sx={{ color: FAINT, py: 2 }}>reading your channels…</Typography>}
      <Typography variant="body2" sx={{ color: FAINT, mt: 2 }}>
        Only chats you are alone in are offered. A group can never command the assistant, and an answer
        about your mail must not land where other people are reading.
      </Typography>
      {wErr && <Typography variant="body2" sx={{ color: "var(--tq-danger, #6b2733)", mt: 1 }}>✗ {wErr}</Typography>}
    </Box>
  );
};

const GROUPS = schema.groups;
// Internal state, and settings that live on another page - never shown as knobs. The "Other" tab
// used to catch every bookkeeping value the server ever wrote (digest_report_seeded, task_id_mark,
// learn_pending, owner_bio...), each with a switch that did something nobody could predict.
const HIDDEN = new Set(["ingest_status", "agent_issues_enabled", "agent_push_enabled",   // github card decisions
                        "funnel_hours", "funnel_max", // retained values; All and Unread now share history without an item cap
                        "auto_draft_enabled",   // replies are always drafted (PW-043); the old switch no longer gates anything
                        // A KNOB NOBODY READS IS NOT A KNOB. Four rows on this page changed
                        // nothing at all - verified by reading every Python module for the key,
                        // not by trusting the label (the owner, 2026-09-16: "make sure they change
                        // things"). Two of them were the dangerous kind, a switch about sending and
                        // a failover chain, both of which you would reasonably believe you had set:
                        //   send_enabled, outlook_drafts_enabled - no reader anywhere, ever
                        //   attach_threshold        - routing.route() takes it as a default ARGUMENT
                        //                             and nobody passes the setting (docstring fixed)
                        //   backup_agents           - superseded in the 2026-09-16
                        //                             brain split; store.py says so in as many words
                        // The rows stay in the table (deleting a stored value is a migration, and
                        // `backup_agents` is still the pre-split value an old install may want to
                        // read back); they are simply not offered as something you can set.
                        "send_enabled", "outlook_drafts_enabled", "attach_threshold", "backup_agents",
                        "last_pinged_review", "triage_last_error",                          // bookkeeping
                        // ...and the one step that records having been LOOKED at (setup.SEEN_MODELS,
                        // written by the AI-defaults panel's own mount). A switch for it would
                        // un-tick a setup step you had already done.
                        "setup_dismissed", "setup_seen_models",
                        "task_id_mark", "learn_pending", "learn_last_reflect"]);
// The AI defaults the panel at the top of this section draws as cards - each would otherwise also
// appear as a bare dropdown in the knob list. THE LIST IS NOT KEPT HERE: aidefaults.py grew a
// fifth slot (`judge_ai`, "Where runs go") and this hand-written set did not, so a real setting
// the owner is meant to pick showed up as an unlabelled text box in "Other" - exactly what
// `assistant_ai` did in d3bde8bd. It lives in the schema now, and a Python test fails if a slot
// is missing from it (the owner, 2026-09-18: "what is the other settings in configuration").
const PANEL_OWNED = new Set(schema.panel_owned);
// MACHINE STATE IS NOT CONFIGURATION. The settings table is also where the app keeps its own
// bookkeeping - which CLI session a chat is on, where a per-task cursor got to, when a sweep last
// ran - and every row without a KNOB_META entry fell through to the "Other" tab as an editable
// text box. On a real install that was 185 of 249 rows, 162 of them per-entity ids and
// timestamps: a page of machine state you can type over (the owner, 2026-09-16: "does not feel
// useful"). A per-entity key is `name:<id>` and is state by construction; the scalars are named.
// Nothing here is deleted or stopped being written - it just is not offered as a knob.
// Two more that READ like settings and are not: `handbook_on_by_default` is a one-shot marker
// ("flip it once and remember that we did", store.py) and `processing_membership_rules` is a
// stamp of the grouping-rule version that triggers one reconcile when it changes. Typing in
// either does nothing useful and re-running a migration is the best case.
// `voice_vocabulary` is real, but it is a list of up to 100 terms that /api/voice/vocabulary
// sanitises with voice.normalize_vocabulary on save - a raw text box here writes straight past
// that validation, which is worse than not offering it.
// `assistant_card` and `counsel_enabled` have NO reader anywhere: two more dead knobs found the
// same way as the other four (grep every module for the key, do not trust the label).
// ...and the two the combined "who may start a worker" row now owns: they are still the
// settings senders.py reads, they just are not their own rows any more. Plus two one-shot
// migration sentinels that end in _fixed and _dropped rather than _seeded and so slipped the
// suffix rule - the second of which was the only thing keeping "Other" on the page at all.
const STATE = new Set(["trust_sent_history", "trust_non_email", "trust_trackers", "triage_pr_rule_fixed",
  "whatsapp_star_dropped",
  "handbook_on_by_default", "processing_membership_rules", "voice_vocabulary",
  "assistant_card", "counsel_enabled",
  "app_sessions", "assistant_dock_task_id", "assistant_handoff", "assistant_last_run",
  "assistant_notes", "auto_start_upgraded", "github_login",
  "learn_reflect_log", "problems_dismissed", "wall_rolled_on"]);
// A KEY ENDING `_at` IS A STAMP, NOT A KNOB. Six of them exist and every one is the app writing
// down when it last did something - the morning line, a cleanup sweep, an ingest fetch, where the
// setup walk stopped. Two of those (`setup_walk_at`, `phone_morning_line_at`) were newer than the
// hand-written list and so were being offered as text boxes under "Other"; naming each one as it
// appears is how that keeps happening. No knob in the schema ends in `_at`, and a stamp you can
// type over is at best a re-run and at worst a lie about what already went out.
const isState = (name) => name.includes(":") || name.endsWith("_at") || STATE.has(name);
// WHAT IT WAS BEFORE YOU TOUCHED IT. No description carried its own default, so a page of knobs
// could not tell you which ones you had actually changed, or what the shipped answer had been -
// and a default written into 55 strings is 55 places to drift. The server sends `Default` straight
// from store.DEFAULT_SETTINGS; this only decides how to say it.
// ...a choice by the words its box shows: "Default: 0" sat under a box reading "leave it as it is"
const showValue = (v, m = {}) => {
  if (v === null || v === undefined) return "";
  const s = String(v);
  if (m.type === "switch") return s === "1" ? "on" : "off";
  return m.optionLabels?.[s] || (s === "" ? "blank" : s);
};
const defaultNote = (s, m) => {
  const d = showValue(s.Default, m);
  if (!d) return "";
  const now = showValue(s.Value, m);
  // ...said only where it was changed (the design walk, 2026-11-20: "Default: on - unchanged" under every row said nothing) - by what it
  // says, not its spacing: a list of folders one a line read "Changed" beside the very default (the screens walk, 2026-11-22)
  // ...and one nobody ever set stands at its default whatever it is stored as (the screens walk, 2026-11-22: code_folders, stored blank, read
  // "Changed" under a box showing the default's own folders)
  if (!s.UpdatedBy && (s.Value === "" || s.Value == null)) return "";
  const same = (a, b) => a.replace(/\s+/g, " ").trim() === b.replace(/\s+/g, " ").trim();
  return same(now, d) ? "" : `Changed - the default is ${d}.`;
};

// ONLY A KNOB THE SCHEMA NAMES IS DRAWN (the 2026-10-19 UI walk): Configuration > Other listed twelve one-shot migration flags
// (assistant_report_renamed_advisor, review_task_backfilled...) as switches - each new one the app wrote slipped every rule below.
// The schema is the allowlist; the rules stay for the keys it does name.
const hidden = (name) => !KNOB_META[name] || HIDDEN.has(name) || isState(name)
  || name.startsWith("owner_") || name.endsWith("_seeded");   // owner_* = About you
const meta = (name) => KNOB_META[name] || { group: "Other", label: name, type: "auto" };
// ...a select as wide as its longest choice: picking a shorter one never narrows it, so the row's words do not rewrap under the pointer
const optionWord = (m, o) => (m.optionLabels && m.optionLabels[o]) || String(o).replaceAll("_", " ");
const selectWidth = (m) => `min(320px, max(140px, calc(${Math.max(0, ...(m.options || []).map((o) => optionWord(m, o).length))} * 0.6em + 44px)))`;

const SECTION_HELP = {
  policies: { title: "Mail rules — what always wins over the AI",
    body: "Rules evaluated BEFORE any AI touches a message; no model confidence can override them. Precedence: skip > ignore > escalate — within one action, lowest order number wins.\n\nKINDS: keyword (pipe-separated substrings matched against subject+body), sender (exact addresses), sender_domain (domains), noreply (built-in matcher for automated addresses), first_time_sender (fires when the address has never been seen).\n\nACTIONS: ignore (no task, message stays visible in the feed), escalate (a human always decides, and the task is marked urgent - this is the ONLY thing that marks one urgent, so name the senders whose mail jumps your queue). Everything else is triage's to judge.\n\nNothing writes into this table by itself: 'Not for me' teaches a verdict in LEARNED.md, not a rule here, and muting a sender is 'Skip this sender'." },
  audit: { title: "Activity log — what it is, and how to read it",
    body: "Every consequential thing Taskuary does is one row in an append-only log: a message routed or filed and why, a verdict you gave, a reply sent, an agent session opened or wrapped, a connector saved or signed in, a setting changed, a task deleted. Each row stores a hash of its own contents PLUS the hash of the row before it, so the rows form a chain: change any row after the fact — even one character in the database — and its hash no longer matches, and every row after it points at a parent that no longer exists.\n\nVerify recomputes the whole chain from the first row. Intact means the record you see is the record that was written. 'Contents altered' names the exact rows that were changed after writing — the thing this log exists to catch. 'Out of order' means two writers raced at the same instant once; nothing was changed, and it cannot recur.\n\nThe history below is that log, newest first: when, who (you, the router, an agent, a scheduled report), what was done, to what. It is the answer to 'why did this happen' and 'who did this' for anything on your work rail or the Board." },
};

// ONE WIDTH FOR ALL SIX PAGES, and it is Configuration's. Giving each page the width its own
// content wanted (a form narrow, a table the whole column) meant the block around it changed size
// as you moved down the rail - and because the block is centred, the RAIL slid sideways with it:
// you clicked Routing policies and the menu you had just clicked moved (the owner, 2026-09-18:
// "keep it the same as above"). A settings menu that does not hold still is worse than a table
// with less room, so the tables give up the room. Change this one number, not six.
const PAGE = 980;

const PAGES = {
  about: { title: "About you", icon: AccountCircleIcon, desc: "Who the system knows you are — your identities per channel, the facts only you can add, your avatar." },
  docs: { title: "Docs", icon: MenuBookIcon, desc: "The documents the system writes from and writes to — how you sound, what triage is told, and what it has learned." },
  config: { title: "Configuration", icon: TuneIcon, desc: "Which AI does what, replies, agents and display - how Taskuary behaves." },
  policies: { title: "Mail rules", icon: AltRouteIcon, desc: "Rules the AI always follows — ignore a sender, escalate, auto-answer." },
  phone: { title: "Phone & chats", icon: SmartphoneIcon, desc: "The chats that reach Taskuary from outside — your private Taskuary chat on WhatsApp, Telegram, Teams or Slack, and in Developer mode the chats that talk to your coding agents." },
  audit: { title: "Activity log", icon: VerifiedIcon, desc: "Who did what, when — a record of every action, and a check that proves nobody edited it." },
  updates: { title: "Updates", icon: SystemUpdateAltIcon, desc: "Which build is running, which is the latest release, and one button that installs it and reopens — connections and settings untouched." },
};

// WHAT EACH PAGE STACKS. The rail draws these under the page as sub-entries, the page stamps the
// same id on the matching heading, and search says the same path back to you. Configuration's are
// the schema's groups - add a group there and it appears in all three at once. A page with no
// entry here is one section long and simply has no sub-entries.
const SECTIONS = { about: ABOUT_SECTIONS, config: GROUPS, audit: AUDIT_SECTIONS };

// The heading a rail entry scrolls to. scrollMarginTop is the belt to the offset's braces: a
// keyboard "find in page" or a browser restoring the anchor does not go through scrollToSection.
const SectionHead = ({ page, name }) => (
  <Typography id={secId(page, name)} sx={{ color: INK, fontWeight: 600, fontSize: 14.5, pt: 0.5, pb: 0.75, mb: 1.75,
    borderBottom: `1px solid ${BORDER}`, scrollMarginTop: `${SCROLL_TOP}px` }}>{name}</Typography>
);

// THE HEADING THAT STARTS A PAGE, and the reason the document reads as a document rather than as
// seven of them joined end to end: you always know which one you have scrolled into. Four pages
// used to get this line and three did not, because it was drawn outside SettingsPages and only
// for the pages whose own first row was a knob. It belongs to the page.
const PageHead = ({ page, first }) => (
  // the rule above it is the seam: without one, seven pages end to end read as one page that
  // keeps changing its mind about what it is about
  <Box sx={{ mt: first ? 0 : 7, pt: first ? 0 : 5, borderTop: first ? "none" : `1px solid ${BORDER}` }}>
    <Box id={pageId(page)} sx={{ display: "flex", alignItems: "center", gap: 1, scrollMarginTop: `${SCROLL_TOP}px` }}>
      {React.createElement(PAGES[page].icon, { sx: { fontSize: 17, color: FAINT } })}
      <Typography sx={{ color: INK, fontWeight: 600, fontSize: 15 }}>{PAGES[page].title}</Typography>
    </Box>
    <Typography variant="body2" sx={{ color: DIM, mt: 0.25, mb: 2 }}>{PAGES[page].desc}</Typography>
  </Box>
);

// onNavigate is threaded through: goFromPanel below calls it, and it was declared on
// SettingsView instead - two components apart, so the panel's "go to Connections" was a
// ReferenceError waiting for a click. The scope test only tracks set* setters, so eslint's
// no-undef is what caught it before it shipped.
// `only` (the assistant canvas): draw ONE page - and on Configuration, one group of it - instead of the whole document
function SettingsPages({ q, setQ, onNavigate, onJump, onSections, docSel, setDocSel, onCatalog, onRows = null, onSlots = null, only = null }) {
  const canCode = useCapabilities().coding;                   // no coding tool connected: coding is not offered (capabilities.js)
  const { devMode, models: agentModels } = useAgents();       // Phone & chats' Agent channels are a developer's; each agent's models, off the page's one read
  const [policies, setPolicies] = useState(null);
  const [settings, setSettings] = useState([]);
  // A PAGE THAT READS ITS OWN (the canvas's one page - About you, a document, Updates) needs none of the rules, settings and notes below:
  // each document opened from Settings > Docs read all seven of them first, and drew nothing until they came (the overnight setup walk,
  // 2026-10-26)
  const own = ["about", "docs", "updates"].includes(only?.page);
  // ...the asked knob in view once the rows are in, once per knob - never again while the owner works on the page
  // ...and again when a link names it again (`at`, the request's number): the same knob asked twice was in view only the first time
  const knobShown = useRef("");
  useEffect(() => {
    const k = only?.knob || "", once = `${k}|${only?.at || ""}`;
    // ...once the rows are in, not once the key is among them: a panel card's setting (concierge_model) may have no row at all
    if (!k || knobShown.current === once || !settings.length) return;
    knobShown.current = once;
    // ...found again each frame: the row is redrawn when the group's panel stands up over it (focusPlace holds it there). `~=`: a panel
    // card names every setting it stands for (AiDefaults' Slot) - the model of the General agent is that card, not a row of its own
    const find = () => document.querySelector(`[data-tq-knob~="${k}"]`);
    setTimeout(() => focusPlace(find(), find), 0);   // not drawn yet (the panel's card): focusPlace waits for it
  }, [only?.knob, only?.at, settings]);
  const [draft, setDraft] = useState(null);
  const [verify, setVerify] = useState(null);
  const [help, setHelp] = useState(null);
  const [err, setErr] = useState("");

  const [brains, setBrains] = useState([]);
  const [connectors, setConnectors] = useState([]);
  const [mailboxes, setMailboxes] = useState(null);         // the sending mailboxes a rule can be scoped to (ruleMailbox.js); null until read - no "Applies to" until then

  const load = useCallback(async () => {
    try {
      const [p, s] = await Promise.all([api.get("/api/policies"), api.get("/api/settings")]);
      setPolicies(p.data.data || []); setSettings(s.data.data || []); onRows?.(s.data.data || []);
      api.get("/api/brains").then(({ data }) => setBrains(data.data || [])).catch(() => {});
      api.get("/api/mailboxes").then(({ data }) => setMailboxes(data.data || [])).catch(() => setMailboxes([]));
      api.get("/api/connectors").then(({ data }) => setConnectors(data.data || [])).catch(() => {});
    } catch (e) { setErr(e?.response?.data?.detail || "Failed to load settings"); }
  }, [onRows]);

  const selectedBrains = useMemo(() => {
    const value = (name) => settings.find((s) => s.Name === name)?.Value || "";
    return [value("triage_ai")];
  }, [settings]);
  const brainOptions = useMemo(
    () => normalizeBrainOptions(brains, agentModels, selectedBrains),
    [brains, agentModels, selectedBrains]);
  useEffect(() => { if (!own) load(); }, [load, own]);

  // EVERY WRITE ON THIS PAGE GOES THROUGH `run`: it says "Saved", or why not in words, and the page
  // re-reads either way so what you see is what is stored - a refused switch flips back.
  const { run, note } = useSaveNote();
  const savePolicy = async (p) => { if ((await run(() => api.post("/api/policies", p), { ok: "Rule saved" })).ok) setDraft(null); load(); };
  const togglePolicy = async (p) => { setPolicies((all) => (all || []).map((x) => (x.PolicyId === p.PolicyId ? { ...x, Active: !p.Active } : x)));
    await run(() => api.post("/api/policies", { PolicyId: p.PolicyId, Active: !p.Active }),
    { ok: p.Active ? "Rule switched off" : "Rule switched on" }); load(); };
  // REMOVE IS AT ONCE (the owner, 2026-10-21): "Removed <rule> - Undo" over the list, and Recently deleted keeps it 30 days
  const deletePolicy = async (p) => { await run(() => removeNow(() => api.delete(`/api/policies/${p.PolicyId}`), "rule", p.Name), { ok: "", lead: "Not removed — " }); load(); };
  // `el`: the text box that was typed in - put back to the stored value when the save is refused,
  // or it keeps showing a value that is not the one in force
  // ...AND THE KNOB MOVES AT HIS PRESS (the owner, 2026-12-14: "all buttons instant"): a switch flipped only once the save and two re-reads
  // came back. It stands where he put it now; the re-read after the save is still what is stored, so a refused one flips back
  const saveSetting = async (name, value, el) => {
    setSettings((all) => all.map((s) => (s.Name === name ? { ...s, Value: value } : s)));
    const { ok } = await run(() => api.patch("/api/settings", { name, value }));
    if (!ok && el) el.value = settings.find((s) => s.Name === name)?.Value ?? "";
    if (ok && name === "developer_mode") refreshCapabilities();
    if (ok) chatDefaultsChanged(name, value);                        // an open chat follows its kind's new default     // coding comes or goes on every screen, this one's Coding agent group too
    load();
  };
  const [verifying, setVerifying] = useState(false);
  const runVerify = async () => {
    setVerifying(true); setVerify(null);
    const r = await run(() => api.get("/api/audit/verify"), { ok: "", lead: "Couldn't check the record — " });
    if (r.ok) setVerify(r.r.data);
    setVerifying(false);
  };

  // Where a model is really saved. The AI defaults panel names the owning screen and this opens it, the road every link takes:
  // its own map once sent "the claude connection" to the wrong shelf (the 2026-10-19 UI walk)
  const goFromPanel = (where) => openAppLink(ownerHref(where));

  // Deep search: every hit knows the page and the section it lives in, and scrolls there.
  // Sections lead - they are the rail's own entries, and a search for a place should offer the place.
  const hit = (...parts) => matches(q, ...parts);
  const results = !q ? [] : [
    // the sections themselves, under the same path the rail draws - typing "display" should offer
    // the section, not only the three knobs that happen to sit in it (the owner, 2026-09-18) - and the panels, by what they hold
    ...placeHits(q, { schema, sections: SECTIONS, pages: Object.fromEntries(NAV.map((k) => [k, PAGES[k]])) })
      .map((h) => ({ ...h, section: !h.knob,
        go: () => { setQ(""); onJump(h.page, (SECTIONS[h.page] || []).includes(h.section) ? h.section : "", h.knob ? secId("config", h.knob) : ""); } })),
    ...settings.filter((s) => { if (hidden(s.Name)) return false; const m = meta(s.Name); return hit(s.Name, s.Description, m.label, m.desc, m.help, m.group); })
      .map((s) => ({ key: `k${s.Name}`, label: meta(s.Name).label, crumb: `Configuration → ${meta(s.Name).group}`,
        go: () => { setQ(""); onJump("config", meta(s.Name).group); } })),
    ...(policies || []).filter((p) => hit(p.Name, p.Kind, p.Pattern, p.Action, p.Reason))
      .map((p) => ({ key: `p${p.PolicyId}`, label: p.Name, crumb: PAGES.policies.title, go: () => { setQ(""); onJump("policies"); } })),
  ];

  const control = (s) => {
    const m = meta(s.Name);
    // the brains list is dynamic: AI connectors that actually hold a key + your CLI agents
    if (m.type === "brain") return (
      <Select size="small" displayEmpty value={brainOptions.some((b) => b.value === s.Value) ? s.Value : ""}
        sx={{ minWidth: 250, fontSize: 12.5, bgcolor: "var(--tq-panel, #fff)" }}
        onChange={(e) => saveSetting(s.Name, e.target.value)}>
        {brainOptions.map((b) => (
          <MenuItem key={b.value} value={b.value} disabled={!b.ready} sx={{ fontSize: 12.5 }}>
            {b.label}{b.ready ? "" : " — no key saved"}
          </MenuItem>
        ))}
      </Select>
    );
    // a csv of channels: chips you toggle, which is what "which of these" actually is -
    // a comma-separated text field asked the owner to spell channel names correctly
    // ONE QUESTION, ONE ROW. Three switches asked one thing - who may start a worker without
    // you - and a reader had to hold all three in their head to know the answer (the owner,
    // 2026-09-16). This draws them as one set of pills over the SAME three settings: no new key,
    // no migration, and senders.py still reads exactly what it always read.
    if (m.type === "flags") {
      const keys = Object.keys(m.flags);
      const val = (k) => (settings.find((x) => x.Name === k)?.Value ?? "1") === "1";
      const none = keys.every((k) => !val(k));
      return (
        <Box sx={{ display: "flex", gap: 0.6, flexWrap: "wrap", justifyContent: "flex-end", maxWidth: 360 }}>
          {keys.map((k) => (
            <Box key={k} component="button" type="button" title={m.flags[k].help} aria-pressed={!!val(k)}
              onClick={() => saveSetting(k, val(k) ? "0" : "1")}
              sx={{ display: "inline-flex", alignItems: "center", px: 0.9, py: 0.35, borderRadius: 99,
                cursor: "pointer", fontFamily: "inherit", fontSize: 11.5, fontWeight: val(k) ? 700 : 500, userSelect: "none",
                bgcolor: val(k) ? "var(--tq-inset, #eae4d8)" : "var(--tq-inset, #e9e3d8)", color: val(k) ? "var(--tq-link, #55697a)" : DIM,
                border: `1px solid ${val(k) ? "var(--tq-border, #d8cfbe)" : BORDER}`, "&:hover": { borderColor: "var(--tq-border, #d8cfbe)" } }}>
              {m.flags[k].label}
            </Box>
          ))}
          {/* all three off is a real choice, not a broken row - say what it means */}
          {none && <Typography variant="caption" sx={{ color: FAINT, alignSelf: "center", ml: 0.5 }}>
            nobody — every task waits for your click
          </Typography>}
        </Box>
      );
    }
    if (m.type === "channels") {
      const on = new Set(String(s.Value || "").split(",").map((x) => x.trim()).filter(Boolean));
      const toggle = (ch) => {
        on.has(ch) ? on.delete(ch) : on.add(ch);
        saveSetting(s.Name, m.options.filter((o) => on.has(o)).join(","));
      };
      return (
        <Box sx={{ display: "flex", gap: 0.6, flexWrap: "wrap", justifyContent: "flex-end", maxWidth: 340 }}>
          {m.options.map((ch) => (
            <Box key={ch} component="button" type="button" aria-pressed={on.has(ch)} onClick={() => toggle(ch)}
              sx={{ display: "inline-flex", alignItems: "center", gap: 0.4, px: 0.9, py: 0.35, borderRadius: 99,
                cursor: "pointer", fontFamily: "inherit", fontSize: 11.5, fontWeight: on.has(ch) ? 700 : 500, userSelect: "none",
                bgcolor: on.has(ch) ? "var(--tq-inset, #eae4d8)" : "var(--tq-inset, #e9e3d8)", color: on.has(ch) ? "var(--tq-link, #55697a)" : DIM,
                border: `1px solid ${on.has(ch) ? "var(--tq-border, #d8cfbe)" : BORDER}`, "&:hover": { borderColor: "var(--tq-border, #d8cfbe)" } }}>
              <ChannelIcon channel={ch} sx={{ fontSize: 12 }} />{m.optionLabels?.[ch] || ch}
            </Box>
          ))}
        </Box>
      );
    }
    // THE EMAIL SIGNATURE (responder.signed): the exact block under every email, read off the sent mail and checked here
    if (m.type === "signature") return <SignatureSetting value={s.Value || ""} save={(v) => saveSetting(s.Name, v)} />;
    if (m.type === "block") return <PostSignatureSetting value={s.Value || ""} save={(v) => saveSetting(s.Name, v)} />;
    // ...the chat's detail level, the one slider every chat corner draws too (DetailSlider)
    if (m.type === "detail") return <DetailSlider value={asLevel(s.Value) || asLevel(s.Default) || "summary"} label={m.label} says={false} onChange={(v) => saveSetting(s.Name, v)} />;
    if (m.type === "lines") return <LinesSetting value={s.Value || ""} fallback={s.Default || ""} save={(v) => saveSetting(s.Name, v)} />;
    if (m.type === "sound") {
      return (
        <Box sx={{ display: "flex", alignItems: "center", gap: 1 }}>
          <Select size="small" value={s.Value || "chime"} sx={{ width: 130, bgcolor: "var(--tq-panel, #fff)", fontSize: 12.5 }}
            onChange={(e) => { saveSetting(s.Name, e.target.value); playSound(e.target.value); }}>
            {SOUNDS.map((o) => <MenuItem key={o} value={o} sx={{ fontSize: 12.5 }}>{o}</MenuItem>)}
          </Select>
          <IconButton size="small" title="Preview" disabled={(s.Value || "chime") === "off"} onClick={() => playSound(s.Value || "chime")}>
            <PlayArrowIcon sx={{ fontSize: 18 }} />
          </IconButton>
        </Box>
      );
    }
    // ...a knob whose choices are this install's own (suggest.knob_notes: Off and each decision-model card switched on, by name) takes them from the server
    if (m.type === "select") { const mm = s.Options ? { ...m, options: s.Options, optionLabels: { ...m.optionLabels, ...s.OptionLabels } } : m; return (
      <Select size="small" value={s.Value} onChange={(e) => saveSetting(s.Name, e.target.value)} sx={{ width: selectWidth(mm), fontSize: 12.5, bgcolor: "var(--tq-panel, #fff)" }}>
        {mm.options.map((o) => <MenuItem key={o} value={o} sx={{ fontSize: 12.5 }}>
          {optionWord(mm, o)}
        </MenuItem>)}
      </Select>
    ); }
    // the browser knows every IANA zone - a dropdown, not a spelling test
    if (m.type === "timezone") {
      const zones = typeof Intl.supportedValuesOf === "function" ? Intl.supportedValuesOf("timeZone") : [];
      return (
        <Select size="small" displayEmpty value={zones.includes(s.Value) ? s.Value : ""}
          MenuProps={{ PaperProps: { sx: { maxHeight: 380 } } }}
          sx={{ minWidth: 240, fontSize: 12.5, bgcolor: "var(--tq-panel, #fff)" }}
          onChange={(e) => saveSetting(s.Name, e.target.value)}>
          <MenuItem value="" sx={{ fontSize: 12.5 }}>this machine's local time</MenuItem>
          {zones.map((z) => <MenuItem key={z} value={z} sx={{ fontSize: 12.5 }}>{z}</MenuItem>)}
        </Select>
      );
    }
    if (m.type === "number") return (
      <TextField type="number" defaultValue={s.Value} sx={{ width: 100, bgcolor: "var(--tq-panel, #fff)" }}
        inputProps={{ style: { fontSize: 12.5, padding: "6px 10px" } }}
        onBlur={(e) => e.target.value !== s.Value && saveSetting(s.Name, e.target.value, e.target)} />
    );
    if (m.type === "switch" || ["0", "1"].includes(String(s.Value))) return (
      <Switch checked={s.Value === "1"} title={m.hover || undefined} inputProps={{ "aria-label": m.label || s.Name.replaceAll("_", " ") }}
        onChange={() => saveSetting(s.Name, s.Value === "1" ? "0" : "1")} />
    );
    return (
      <TextField defaultValue={s.Value} sx={{ width: 150, bgcolor: "var(--tq-panel, #fff)" }} inputProps={{ style: { fontSize: 12.5, padding: "6px 10px" } }}
        onBlur={(e) => e.target.value !== s.Value && saveSetting(s.Name, e.target.value, e.target)} />
    );
  };

  // WHAT CONFIGURATION ACTUALLY DRAWS, decided once and told to the rail. A group with nothing in
  // it ("Other", on an install where no stray key fell there) must not be a rail entry: it would
  // scroll nowhere and highlight nothing. The rail cannot work this out - the rows are here.
  // ...never a setting a panel holds: the panel is its one place (the owner, 2026-11-23: no "fallback if that panel cannot load" rows)
  const rowsOf = (g) => settings.filter((s) => !hidden(s.Name) && meta(s.Name).group === g && !PANEL_OWNED.has(s.Name));
  // A PANEL IS A PLACE SEARCH CAN LAND ON: each under its id in settings_schema.json `panels`, which holds the words it is found by
  // (settingsSearch.js) - the id is its anchor and, as a knob, what #settings=config&group=..&key=<id> scrolls to
  const panel = (k, el) => <Box key={k} id={secId("config", k)} data-tq-knob={k} sx={{ scrollMarginTop: `${SCROLL_TOP}px` }}>{el}</Box>;
  const panels = {
    "Which AI does what": panel("panel:aidefaults", <AiDefaults brains={brainOptions} onGo={goFromPanel} onSlots={onSlots} />),
    "Agent permissions": panel("panel:agentperms", <AgentPermissions />),
  };
  // ...and what a section lists UNDER its knobs: the share links still open sit below the switch that allows them
  const after = {
    // ...the backups above it, then the day's AI calls with their limit, and the last routes - read-only
    "Which AI does what": <><TodayUsage /><RecentRoutes /></>,
    Sharing: panel("panel:sharedlinks", <SharedLinks />),
    "Sync & startup": panel("panel:storage", <DiskUsed />),         // ...how big its folders are and what the daily cleanup removed (retention.py)
    Assistant: panel("panel:digest", <MorningDigest />),            // ...the digest it opens the main screen with: its time and on/off (2026-11-22)
    Replies: panel("panel:handsig", <HandSignature />),              // the signature forms are signed with sits beside the one under the email
    "Agent permissions": <>{panel("panel:trusted", <TrustedSenders />)}{panel("panel:signins", <SavedSignins />)}{panel("panel:signups", <SignupsUse />)}{panel("panel:sendfilter", <SendFilter />)}</>,
  };
  // no coding tool connected: the Coding agent section has nothing to set (capabilities.js)
  // ...and the phone's knobs are Phone & chats' (the owner, 2026-11-06: "it's not clear where that is"), never a Configuration group too
  const cfgGroups = GROUPS.filter((g) => g !== PHONE_GROUP && (panels[g] || rowsOf(g).length) && (g !== "Coding agent" || canCode));
  const cfgKey = cfgGroups.join("|");
  useEffect(() => { onSections(cfgKey ? cfgKey.split("|") : []); }, [cfgKey, onSections]);

  // A spinner that never stops is the worst thing this page can show: on the install where
  // /api/settings answered 500, Settings span for ever and said nothing (2026-09-22).
  if (!policies && !own) return err
    ? <Alert severity="error" sx={{ m: 1 }}>{err}</Alert>
    : <CircularProgress size={22} sx={{ m: 4 }} />;

  // ...and the panel's own keys are suppressed wherever they would otherwise land. Scoping this
  // to the panel's tab was fine while every owned key had a KNOB_META entry in that group -
  // then `assistant_ai` lost its entry when it became a card, fell to "Other" by default, and
  // came back as a bare unlabelled text box (d3bde8bd). They keep their KNOB_META entries so search, a link and the Assistant
  // name them, and land on the panel's card.
  // A FUNCTION, NOT A COMPONENT: a component declared in here is a new type on every render,
  // so React would remount every row and the box you are typing in would lose the caret.
  const knobRow = (s) => {
    const m = meta(s.Name);
    // THE KNOB THE ASSISTANT BROUGHT THE PAGE UP FOR (#settings=config&group=..&key=..): outlined and scrolled into view - the setting's
    // own control is the button to press (the owner, 2026-10-19: "like the assistant surfaces a settings ui")
    const asked = only?.knob === s.Name;
    return (
      <Box key={s.Name} data-tq-knob={s.Name} {...(asked ? { "data-tq-asked": "" } : {})}
        sx={{ display: "flex", alignItems: m.type === "signature" ? "stretch" : { xs: "stretch", sm: "center" },
        flexDirection: m.type === "signature" ? "column" : { xs: "column", sm: "row" },
        // ...ITS FRAME INSIDE IT (the owner, 2026-12-07: "weird fit" - an outline 4px out ran past the column, its words flush at the frame's
        // edge): every row keeps the same padding whether it is framed or not, and the frame is drawn on its inside edge - nothing moves for it
        gap: m.type === "signature" ? 1.5 : { xs: 1, sm: 3 }, py: 2.5, px: 1.5, borderRadius: 1, borderBottom: `1px solid ${BORDER}`, ...(asked ? { boxShadow: "inset 0 0 0 2px var(--tq-success, #6f8a6e)" } : {}) }}>
        <Box sx={{ flex: 1, minWidth: 0, cursor: m.help ? "pointer" : "default" }}
          onClick={() => m.help && setHelp({ title: m.label, body: m.help })}>
          {/* the line every description was missing: what shipped, and whether this is still it. Quiet on purpose - it is a fact you
              check, not a thing to read - and ON THE NAME'S LINE, cut short where it runs out: a line of its own under the words grew the row
              21px at the flip, moved the switch out from under a second press (the screen walk, 2026-12-02) */}
          <Typography sx={{ color: INK, fontWeight: 600, fontSize: 13.5, display: "flex", alignItems: "center", gap: 0.75, minWidth: 0 }}>
            <Box component="span" sx={{ minWidth: 0, flexShrink: 0, maxWidth: "calc(100% - 40px)", overflowWrap: "anywhere" }}>{m.label}</Box>
            {m.help && <IconButton size="small" aria-label={`Help for ${m.label}`} sx={{ flexShrink: 0, color: DIM, my: -0.5 }}>
              <HelpOutlineIcon sx={{ fontSize: 16 }} />
            </IconButton>}
            {defaultNote(s, m) && <Typography component="span" variant="caption" data-tq-knob-changed="" title={defaultNote(s, m)}
              sx={{ color: FAINT, fontWeight: 400, minWidth: 0, overflow: "hidden", textOverflow: "ellipsis", whiteSpace: "nowrap" }}>{defaultNote(s, m)}</Typography>}
          </Typography>
          <Typography variant="body2" sx={{ color: DIM, mt: 0.25 }}>{m.desc || s.Description}</Typography>
          {/* ...and what holds for it on this install now, from the server (a ranker refused under HIPAA AI, a card it needs) */}
          {s.Note && <Typography variant="body2" data-tq-knob-note="" sx={{ color: "var(--tq-link, #41525f)", mt: 0.5 }}>{s.Note}
            {s.Link && <> <Box component="button" type="button" data-tq-knob-link={s.Link} onClick={() => goFromPanel(s.Link)}
              sx={{ border: 0, background: "none", p: 0, font: "inherit", color: "inherit", textDecoration: "underline", cursor: "pointer" }}>Open Connections</Box></>}</Typography>}
        </Box>
        <Box sx={{ flexShrink: 0 }}>{control(s)}</Box>
      </Box>
    );
  };
  // WHAT ONE PAGE OF THE DOCUMENT DRAWS. Every one of them is drawn, every time: Settings is
  // one long page you scroll from About you to Updates, so a page is a place in it rather than
  // something that replaces what was there before (the owner, 2026-09-22: "we should have header
  // for each new section and then continue scrolling"). The loads above are shared, so seven
  // pages cost the same requests one page did.
  const body = (page) => {
    if (page === "config") {
      // ONE PAGE, NOT ELEVEN TABS. Every group is a section you scroll past and the rail holds the
      // same eleven names, so nothing runs off the right edge and a knob you half remember is found
      // by reading rather than by guessing which tab it was hiding on (the owner, 2026-09-18).
      return (
        <Box>
          {!only?.group && <AssistantChanges />}
          {cfgGroups.map((g) => (only?.group && g !== only.group ? null :
            <Box key={g} sx={{ mb: 4.5 }}>
              <SectionHead page="config" name={g} />
              {panels[g]}
              {rowsOf(g).map(knobRow)}
              {after[g]}
            </Box>
          ))}
        </Box>
      );
    }

    if (page === "policies") {
      return (
        <Box>
          <Box sx={{ display: "flex", alignItems: "center", gap: 1, mb: 1 }}>
            <Typography variant="body2" sx={{ color: DIM }}>
              {/* the page title above already says what these are; this line is the door to the rules of the rules */}
              <Typography component="button" type="button" variant="body2" onClick={() => setHelp(SECTION_HELP.policies)}
                sx={{ color: "var(--tq-link, #55697a)", cursor: "pointer", border: 0, background: "none", padding: 0, minHeight: 36, font: "inherit", "&:hover": { textDecoration: "underline" } }}>
                How precedence works →
              </Typography>
            </Typography>
            <Box sx={{ flex: 1 }} />
            <Button size="small" variant="contained" startIcon={<AddIcon sx={{ fontSize: 14 }} />} onClick={() => setDraft({ ...NEW_POLICY })}>Add rule</Button>
          </Box>
          <UndoLine kinds={["rule"]} onRestored={load} sx={{ mt: 1.5, mb: 0 }} />
          {!(policies || []).length && !draft && (
            <Box sx={{ ...card, bgcolor: PANEL2, p: 2.25, mt: 2, maxWidth: 680 }}>
              <Typography sx={{ color: INK, fontWeight: 600, fontSize: 13.5 }}>No routing rules yet</Typography>
              <Typography variant="body2" sx={{ color: DIM, mt: 0.5, mb: 1.5, maxWidth: 560 }}>
                Rules are optional — triage judges everything else. Add one when a sender, domain, or kind of
                message should always be hidden, kept out of your tasks, or put in front of you as urgent.
              </Typography>
              <Button size="small" variant="outlined" startIcon={<AddIcon sx={{ fontSize: 14 }} />}
                onClick={() => setDraft({ ...NEW_POLICY })}>Add your first rule</Button>
            </Box>
          )}
          {(policies || []).map((p) => (
            <Box key={p.PolicyId} sx={{ display: "flex", alignItems: "center", gap: 1.5, py: 1.75, borderBottom: `1px solid ${BORDER}`, opacity: p.Active ? 1 : 0.55 }}>
              <Chip size="small" label={p.Action.replace("_", " ")}
                sx={{ bgcolor: ACTION_COLORS[p.Action]?.bg, color: ACTION_COLORS[p.Action]?.fg, height: 21, fontSize: 11, width: 100, justifyContent: "center" }} />
              <Box sx={{ flex: 1, minWidth: 0 }}>
                <Typography sx={{ color: INK, fontWeight: 600, fontSize: 13.5 }} noWrap>{p.Name}</Typography>
                <Typography variant="caption" sx={{ color: FAINT, display: "block" }} noWrap>{KIND_LABEL[p.Kind] || p.Kind}{p.Pattern ? `: ${p.Pattern}` : ""}{p.Mailbox ? ` · only mail to ${p.Mailbox.split("|").join(", ")}` : ""}</Typography>
              </Box>
              <Typography variant="caption" sx={{ color: FAINT, whiteSpace: "nowrap" }}
                title="When two rules with the same action match, the lower number wins">priority {p.SortOrder}</Typography>
              <Button size="small" onClick={() => setDraft({ ...p, Active: !!p.Active })}>Edit</Button>
              <Switch checked={!!p.Active} inputProps={{ "aria-label": `Rule ${p.Name || ""} on`.replace("  ", " ") }} onChange={() => togglePolicy(p)} />
              <IconButton size="small" title="Remove this rule" aria-label="Remove this rule" onClick={() => deletePolicy(p)}><DeleteOutlineIcon sx={{ fontSize: 16 }} /></IconButton>
            </Box>
          ))}
          <RecentlyDeleted kinds={["rule"]} onRestored={load} />
          {draft && (
            <Box sx={{ ...card, bgcolor: PANEL2, p: 2, mt: 2, display: "flex", flexDirection: "column", gap: 1.25 }}>
              <Typography variant="body2" sx={{ color: "var(--tq-link, #55697a)", fontWeight: 600 }}>{draft.PolicyId ? `Edit rule · ${draft.Name}` : "New rule"}</Typography>
              <TextField label="Name" value={draft.Name} onChange={(e) => setDraft({ ...draft, Name: e.target.value })} />
              <Box sx={{ display: "flex", gap: 1, flexWrap: { xs: "wrap", sm: "nowrap" } }}>
                <TextField select fullWidth label="Matches mail" value={draft.Kind} onChange={(e) => setDraft({ ...draft, Kind: e.target.value })}>
                  {KINDS.map((k) => <MenuItem key={k} value={k}>{KIND_LABEL[k]}</MenuItem>)}
                </TextField>
                {/* an old rule may carry an action the engine dropped - shown as "pick one" rather than as a blank box */}
                <TextField select fullWidth label="Then" value={ACTIONS.includes(draft.Action) ? draft.Action : ""}
                  error={!ACTIONS.includes(draft.Action)} helperText={ACTIONS.includes(draft.Action) ? " " : "pick what this rule does"}
                  onChange={(e) => setDraft({ ...draft, Action: e.target.value })}>
                  {ACTIONS.map((a) => <MenuItem key={a} value={a}>{ACTION_LABEL[a]}</MenuItem>)}
                </TextField>
                <TextField label="Priority" type="number" sx={{ width: 110, flexShrink: 0 }} value={draft.SortOrder}
                  helperText="lower wins a tie" onChange={(e) => setDraft({ ...draft, SortOrder: Number(e.target.value) })} />
              </Box>
              {!["noreply", "first_time_sender"].includes(draft.Kind) && (
                <TextField label={PATTERN_LABEL[draft.Kind] || "What to match"}
                  value={draft.Pattern || ""} onChange={(e) => setDraft({ ...draft, Pattern: e.target.value })} />
              )}
              {(() => {
                const boxes = mailboxChoices(mailboxes, draft.Mailbox);
                return boxes.length > 0 && (
                  <TextField select label="Applies to" value={mailboxValue(boxes, draft.Mailbox)} data-tq-rule-mailbox
                    SelectProps={{ displayEmpty: true }} InputLabelProps={{ shrink: true }}
                    onChange={(e) => setDraft({ ...draft, Mailbox: e.target.value })}>
                    {boxes.map((o) => <MenuItem key={o.value || "all"} value={o.value}>{o.label}</MenuItem>)}
                  </TextField>
                );
              })()}
              <TextField label="Reason (shown to the reviewer)" value={draft.Reason} onChange={(e) => setDraft({ ...draft, Reason: e.target.value })} />
              <Box sx={{ display: "flex", gap: 0.75 }}>
                <Button size="small" variant="contained" disabled={!draft.Name || !draft.Reason || !ACTIONS.includes(draft.Action)}
                  onClick={() => savePolicy(draft)}>Save</Button>
                {(!draft.Name || !draft.Reason) && <Typography variant="caption" sx={{ color: FAINT, alignSelf: "center" }}>
                  a name and a reason are needed to save</Typography>}
                <Button size="small" onClick={() => setDraft(null)}>Cancel</Button>
              </Box>
            </Box>
          )}
        </Box>
      );
    }

    // PHONE & CHATS: the Assistant chat and its knobs, then - Developer mode only - the chats bound to coding agents (PhoneChats.jsx)
    if (page === PHONE_PAGE) return (
      <PhoneChats devMode={devMode} head={(name) => <SectionHead page={PHONE_PAGE} name={name} />}
        assistant={<><PhoneDoorways onNavigate={onNavigate} />{rowsOf(PHONE_GROUP).map(knobRow)}</>} />
    );
    if (page === "about") return <AboutYou />;
    if (page === "docs") return <DocsView sel={docSel} onSel={setDocSel} onCatalog={onCatalog} />;
    // ...its Update button lit when the Assistant brought the page up for it (#settings=updates&key=update), the way a knob row is
    if (page === "updates") return <UpdateCard asked={only?.knob === "update"} at={only?.at} />;

    if (page === "audit") {
      return (
        <Box>
          <SectionHead page="audit" name={AUDIT_SECTIONS[0]} />
          <Typography variant="body2" sx={{ color: DIM, mb: 1 }}>
            Every consequential action — a message routed, a verdict given, a reply sent, an agent started, a connector or setting changed —
            is one row in an append-only log. Each row carries a hash of its own contents and of the row before it, so changing history
            after the fact breaks every hash from that point on. <b>Verify</b> recomputes the chain and says whether the record you see is
            the record that was written.
            <Typography component="button" type="button" variant="body2" onClick={() => setHelp(SECTION_HELP.audit)}
              sx={{ color: "var(--tq-link, #55697a)", cursor: "pointer", border: 0, background: "none", padding: 0, minHeight: 36, font: "inherit", ml: 0.75, "&:hover": { textDecoration: "underline" } }}>
              How to read it →
            </Typography>
          </Typography>
          <Button variant="contained" disabled={verifying} onClick={runVerify}
            startIcon={verifying ? <CircularProgress size={14} sx={{ color: "#fff" }} /> : <VerifiedIcon sx={{ fontSize: 16 }} />}>
            {verifying ? "Checking every row…" : "Check the record"}</Button>
          {verify && (
            <Box sx={{ mt: 2 }}>
              {verify.ok && <Typography sx={{ fontWeight: 600, fontSize: 13.5, color: "var(--tq-success, #47654a)" }}>
                ✓ Intact — {verify.rows} rows verified
              </Typography>}
              {/* two different findings, and calling both "BROKEN" cried wolf about a bug in
                  store.py: a row whose CONTENTS were edited is the thing this log exists to catch,
                  and a row that two concurrent writers linked to the same parent is not. */}
              {!!verify.altered_ids?.length && (
                <Alert severity="error" sx={{ mb: 1 }}>
                  <b>Contents altered</b> at {verify.altered_ids.join(", ")} — {verify.altered_ids.length === 1 ? "this row does" : "these rows do"} not
                  match {verify.altered_ids.length === 1 ? "its" : "their"} own hash. This is what the log is for: something changed the record after it was written.
                </Alert>
              )}
              {!!verify.forked_ids?.length && (
                <Alert severity="warning">
                  <b>Out of order</b> at {verify.forked_ids.join(", ")} — nothing was altered.
                  Two writers linked to the same previous row at the same moment, which was a bug in
                  Taskuary's own writer (fixed — it cannot happen to rows written from here on).
                  The contents of every row are intact.
                </Alert>
              )}
              {!verify.ok && <Typography variant="caption" sx={{ color: FAINT, display: "block", mt: 0.75 }}>
                {verify.rows} rows checked.
              </Typography>}
            </Box>
          )}
          <Box sx={{ mt: 4 }}><SectionHead page="audit" name={AUDIT_SECTIONS[1]} /></Box>
          <WorkingNumbers />
          <Box sx={{ mt: 4 }}><SectionHead page="audit" name={AUDIT_SECTIONS[2]} /></Box>
          <AuditHistory />
        </Box>
      );
    }
    return null;
  };

  /* ── searching replaces the document; the rail is always on screen either way ────── */
  if (q) return (
    <Box>
      {err && <Alert severity="error" onClose={() => setErr("")} sx={{ mb: 1.5 }}>{err}</Alert>}
      {note}
      {!results.length ? <Empty>{nothingMatches(q, "Settings")}</Empty> : (
        <>
          <Typography variant="caption" sx={{ color: FAINT, display: "block", mb: 1 }}>
            {results.length} {results.length === 1 ? "result" : "results"}
          </Typography>
          <Box sx={{ display: "grid", gridTemplateColumns: { xs: "minmax(0, 1fr)", md: "repeat(2, minmax(0, 1fr))" }, gap: 1 }}>
            {results.map((r) => (
              <Box key={r.key} onClick={r.go}
                sx={{ ...card, p: 1.5, cursor: "pointer", transition: "border-color .15s, box-shadow .15s",
                  "&:hover": { borderColor: "var(--tq-border, #c8c0b3)", boxShadow: "0 2px 8px rgba(47,56,64,.08)" } }}>
                <Typography sx={{ color: "var(--tq-link, #55697a)", fontWeight: 600, fontSize: 13.5 }}>{r.label}</Typography>
                <Typography variant="caption" sx={{ color: FAINT, display: "block", mt: 0.35 }}>{r.crumb}</Typography>
              </Box>
            ))}
          </Box>
        </>
      )}
    </Box>
  );

  // THE DOCUMENT. Seven pages end to end, each under its own heading, and the scroll carries you
  // from one into the next - which is the whole point: scrolling off the bottom of Configuration
  // used to stop dead, with Routing policies reachable only by clicking the rail.
  return (
    <Box>
      {err && <Alert severity="error" onClose={() => setErr("")} sx={{ mb: 1.5 }}>{err}</Alert>}
      {/* ...or, on the assistant canvas, the one page it opened (`only`), without its heading - the canvas's frame says it */}
      {NAV.map((k, i) => (!only || only.page === k) && (
        <React.Fragment key={k}>
          {!only && <PageHead page={k} first={!i} />}
          {body(k)}
        </React.Fragment>
      ))}
      <HelpDialog help={help} onClose={() => setHelp(null)} />
      {note}
    </Box>
  );
}

// One page, a rail, and a search box that is always reachable. The landing grid meant every
// trip between two settings went section -> back -> section; these six are edited together.
// Docs is a SECTION here rather than a tab of its own: it is configuration you read, it sits
// where About you leaves off, and moving it in keeps the top strip symmetric about the
// Assistant now that Review is gone (the owner, 2026-09-22).
// no "memory" page: the notes it listed are LEARNED.md lines now, under Docs (the owner, 2026-10-27: "probably garbage, remove it")
const NAV = ["about", "docs", "config", "policies", PHONE_PAGE, "audit", "updates"];

// DOCS IS A TREE, not a list of scroll anchors: its rail entries SWITCH the document rather than
// scrolling to a heading, because a document is not a heading you scroll past. Groups are headers
// with their files under them, and the buttons that used to sit on a shelf inside the page - New
// skill - are entries here too. Nothing about this page lives in a header any
// more (the owner, 2026-09-22: "everything moves to sidebar").
const docsTree = ({ people = [] }) => [
  { key: "g:documents", label: "Your documents", head: true, sel: { group: "documents" } },
  ...OPERATOR_DOCS.map((d) => ({ key: `d:${d.name}`, label: d.label, sel: { group: "documents", doc: d.name } })),
  // NO SKILLS HERE: they live on the Reports page beside reports and workflows (the owner, 2026-10-21 - Settings is for regular
  // configuration), SkillShelf.jsx
  // the pages the ledger keeps per person (people_pages.py), by address; none until reflection has compiled one
  ...(people.length ? [{ key: "g:people", label: "People", head: true, sel: { group: "people" } }] : []),
  ...people.map((p) => ({ key: `pp:${p.name}`, label: p.who, sel: { group: "documents", doc: p.name } })),
  { key: "g:how", label: "How it works", head: true, sel: { group: "how" } },
];
const sameSel = (a, b) => !!a && !!b && (a.action || "") === (b.action || "")
  && (a.group || "") === (b.group || "") && (a.doc || "") === (b.doc || "");
const RAIL = 236, GUTTER = 24;   // the rail's own width, and the grid gap beside it

// `browse` (the assistant canvas, CanvasBrowse.jsx): the pages are the sections, Configuration's groups its cards, and one
// group (or one page) opens with its own controls - drawn through the canvas's frame instead of this tab's rail.
// `area` "about": the same view as ABOUT YOU (the owner, 2026-11-06: "general things you care about, how you do your job, personality,
// goals") - You, Docs and Memory on one page of their own; Settings keeps the knobs, Mail rules and Updates. Skills are
// how you work, not who you are: they live on Reports (the owner, the same day; SkillShelf.jsx)
export default function SettingsView({ onNavigate, browse = null, browseState = {}, onBrowseState = null, area = "settings" }) {
  const about = area === "about";
  const canCode = useCapabilities().coding;                   // no coding tool connected: no Coding agent section (capabilities.js)
  const { devMode } = useAgents();                            // the Activity log is a developer's (the owner, 2026-11-06)
  const [page, setPage] = useState(NAV[0]);      // the rail's first entry is where Settings opens - About you
  // Docs' rail entries switch the document, so the selection belongs here beside `page` - and the
  // catalog they draw comes from DocsView, which already fetches and derives both lists.
  const [docSel, setDocSel] = useState({ group: "documents", doc: OPERATOR_DOCS[0].name });
  const [docCat, setDocCat] = useState({ skills: [], people: [] });
  const onCatalog = useCallback((c) => setDocCat((cur) =>
    (cur.skills === c.skills && cur.people === c.people ? cur : c)), []);
  // WHICH RAIL ENTRIES SHOW THEIR SECTIONS. The page you are in shows its own - it has to, or the
  // rail would highlight a section folded away under a title - and the rest stay shut. Scrolling
  // the whole document would otherwise leave all seven open behind you, with eleven Configuration
  // groups and the whole Docs tree among them. A chevron overrides that for its entry, and keeps
  // the override: open{} holds only what you asked for by hand.
  const [open, setOpen] = useState({});
  const [jump, setJump] = useState("");          // a section id waiting for its page to be on screen
  const [here, setHere] = useState("");          // the section the page is actually scrolled to
  const [cfgSecs, setCfgSecs] = useState(null);  // Configuration's sections, as the page reports them
  const [q, setQ] = useState("");
  // The rail draws what the page draws. Configuration's list is the page's own - a group with no
  // rows on this install is not an entry - and every other page's is fixed.
  const sectionsOf = useCallback((k) => (k === "config" && cfgSecs)
    || (k === "docs" ? docsTree(docCat) : null) || SECTIONS[k] || [], [cfgSecs, docCat]);

  // Go to a page, and to a section inside it. NOTHING SWAPS OUT, for either one: a page is a
  // place in the document exactly as a section is, so both are a scroll to an anchor. The anchor
  // may not have settled yet - the page below it is still fetching its rows - so the scroll is
  // retried until it lands or two seconds pass.
  // Picking a document DOES swap what Docs shows, and it also scrolls you to Docs, so a rail
  // click always lands on the thing you clicked. An ACTION entry (New skill)
  // carries a nonce: it is a one-shot, and without it a second click on the same entry would be
  // the same selection and nothing would reopen.
  const pickDoc = useCallback((sel) => {
    setQ(""); setPage("docs");
    setDocSel(sel.action ? { ...sel, n: Date.now() } : sel);
    setJump(pageId("docs"));
  }, []);
  // `at`: a place inside the section to land on instead of its heading - a panel a search found by what it holds
  const goTo = useCallback((pg, section, at = "") => {
    setQ(""); setPage(pg);
    setHere(section || "");
    setJump(at || (section ? secId(pg, section) : pageId(pg)));
  }, []);
  // LANDING ONCE IS NOT LANDING. The heading exists long before the page has stopped growing under
  // it - the AI panel fetches its brains, the rows arrive, the audit log paints - and every one of
  // those pushes the anchor back down past the top bar. So it is nudged until the heading sits
  // still where it belongs, or two seconds have gone by: smooth for the move you asked for, then
  // instant corrections, which read as the page settling rather than as a second scroll.
  useEffect(() => {
    if (!jump) return;
    let tries = 0, settled = 0, t;
    const land = () => {
      const at = sectionOffset(jump);
      if (at?.landed) settled += 1;
      else if (at && (tries === 0 || tries > 8)) { settled = 0; scrollToSection(jump, tries ? "auto" : "smooth"); }
      if (settled > 2 || ++tries > 40) { setJump(""); return; }
      t = setTimeout(land, 50);
    };
    land();
    return () => clearTimeout(t);
  }, [jump]);

  // WHERE YOU ACTUALLY ARE: the last heading that has passed under the top bar, and that heading
  // names BOTH the page and the section. The rail cannot follow the click any more - you scroll
  // out of Configuration and into Routing policies without clicking anything - so it follows the
  // document instead, and the page you are reading is the one it highlights.
  // NOT WHILE A CLICK IS STILL FLYING. The smooth scroll to Docs passes every heading between here
  // and there, and the spy named each one as it went by - so the rail folded Docs shut, opened the
  // pages in between and only opened Docs again on landing: two paints for one click (the owner,
  // 2026-09-24: "it repaints twice ... it should open the sub menu items right away"). The click
  // already said where you are going; the spy takes over again, and measures once, when it lands.
  useEffect(() => {
    if (q) { setHere(""); return; }
    if (jump) return;
    let queued = false;
    const measure = () => {
      queued = false;
      // Docs contributes its page heading and nothing else: its rail entries SWITCH the document
      // rather than scrolling to a heading, and they are objects, not heading names.
      const marks = NAV.flatMap((k) => [{ page: k, section: "", id: pageId(k) },
        ...(k === "docs" ? [] : sectionsOf(k).map((n) => ({ page: k, section: n, id: secId(k, n) })))]);
      let cur = marks[0];
      for (const m of marks) {
        const el = document.getElementById(m.id);
        if (el && el.getBoundingClientRect().top <= SCROLL_TOP + 8) cur = m;
      }
      // the last heading is too short to scroll under the bar: at the foot of the document it is
      // what you are looking at, whatever the arithmetic says about the one above it
      if (window.innerHeight + window.scrollY >= document.documentElement.scrollHeight - 2) cur = marks[marks.length - 1];
      setPage(cur.page); setHere(cur.section);
    };
    const onScroll = () => { if (queued) return; queued = true; requestAnimationFrame(measure); };
    measure();
    window.addEventListener("scroll", onScroll, { passive: true });
    return () => window.removeEventListener("scroll", onScroll);
  }, [q, jump, sectionsOf]);

  // #settings=<page> lands on one of the rail's pages, and &group=<section> scrolls to a section
  // inside it. Some section names contain a `&` ("Sync & startup"), so a link carries them encoded
  // and they are decoded exactly once, here. The hash is read and consumed in this one place: it
  // used to be two effects in two components, and React runs the child's first, so the child
  // blanked the hash before the parent ever read it.
  useEffect(() => {
    // ...the canvas's card is handed its page in `browseState` (canvasLinks.js), and the address is the router's (appLinks.js)
    if (browse) return;
    const hash = window.location.hash || "";
    if (!/settings=/.test(hash)) return;
    const m = /settings=([\w-]+)/.exec(hash);
    const g = /group=([^&]+)/.exec(hash);
    window.history.replaceState(null, "", window.location.pathname + window.location.search);
    if (!m || !NAV.includes(m[1])) return;
    const want = g ? decodeURIComponent(g[1]) : "";
    goTo(m[1], (SECTIONS[m[1]] || []).includes(want) ? want : "");
  }, [goTo]);

  // A LINK TO ONE DOCUMENT (canvasLinks: #settings=docs&doc=learned&view=changes) opens it the way its card would - the
  // browse state names the card, and the document it stands for is picked here, before the detail draws it
  const linked = browse && /^d:/.test(String(browseState?.open || "")) ? `${browseState.open}|${browseState.view || ""}` : "";
  useEffect(() => {
    if (!linked) return;
    const [doc, view] = [linked.split("|")[0].slice(2), linked.split("|")[1]];
    setDocSel({ group: "documents", doc, ...(view ? { view } : {}) });
  }, [linked]);

  // how each knob stands: for the box's `is:` words, read when the box is opened
  const [saved, setSaved] = useState([]);
  const readSaved = useCallback(() => api.get("/api/settings").then(({ data }) => setSaved(data?.data || [])).catch(() => {}), []);
  // ABOUT YOU is its own page now (the owner, 2026-11-06): You, Docs, Memory - Settings keeps the rest, the Activity
  // log only in Developer mode
  const mine = about ? ["you", "docs", "memory"] : ["config", "policies", PHONE_PAGE, ...(devMode ? ["audit"] : []), "updates"];
  const asked = mine.includes(browseState?.section) ? browseState?.section : null, section = sectionOr(asked, mine);
  // ...and for what each section's card says is set (settingsGlance.js): read whenever that list is what stands on the page - by the section drawn,
  // which is Configuration when none was asked for. A change made on a section comes back with its own save (onRows, onSlots), so the card
  // stands at the new value from the first frame
  const [slots, setSlots] = useState([]);
  const listed = !!browse && section === "config" && !GROUPS.includes(browseState.open);
  useEffect(() => {
    if (!listed) return;
    readSaved();
    api.get("/api/ai/defaults").then(({ data }) => setSlots(data?.slots || [])).catch(() => {});
  }, [listed, readSaved]);
  const filterWords = useMemo(() => settingsWords(GROUPS.filter((g) => Object.values(schema.knobs || {}).some((k) => k.group === g) && (g !== "Coding agent" || canCode))), [canCode]);

  if (browse) {
    // a page or a group this install does not have (an old link) opens the list, and says why - never a crash or a blank card
    const SHELF = { docs: ["g:documents", "g:how"] };
    // ...and SAYS WHY (the product audit, 2026-11-08: #settings=audit with Developer mode off drew the list with no pill and no word)
    const hidden = !about && browseState.section === "audit" && !section ? "The Activity log shows only in Developer mode." : "";
    const page = SHELF[section] ? "docs" : section === "you" ? "about" : section;
    const gone = section === "config" && browseState.open && !GROUPS.includes(browseState.open);
    const knobsIn = (g) => Object.values(schema.knobs || {}).filter((k) => k.group === g).length;
    // SEARCH, as the tab had it: a setting you half remember is found by its words, and opens the group it lives in
    // ...and THE PLACES lead: a section by its name, a page by its title, a panel by what it holds (settingsSearch.js) - "agent
    // permissions" found nothing here, nor did "password" the saved sign-ins under it (the owner, 2026-11-10)
    const cfgShown = GROUPS.filter((g) => g !== PHONE_GROUP && knobsIn(g) && (g !== "Coding agent" || canCode));
    // ...and by its filter words (pageWords.js): how a knob stands, and its section. A place has no such state: with a filter on, knobs alone
    const said = about ? { on: [], plain: "" } : readWords(q, filterWords), needle = said.plain.toLowerCase(), asking = !!needle || said.on.length > 0;
    const stands = (k, m) => { const s = saved.find((x) => x.Name === k); return { m, value: s?.Value ?? s?.Default, changed: !!s && !!defaultNote(s, m) }; };
    const hits = asking ? Object.entries(schema.knobs || {}).filter(([k, m]) => (m.group !== "Coding agent" || canCode) && (!needle || matches(needle, k, m.label || "", m.desc || "")) && passes(said.on, stands(k, m))) : [];
    const places = needle && !said.on.length ? placeHits(needle, { schema, sections: { config: cfgShown, [PHONE_PAGE]: [PHONE_GROUP], audit: AUDIT_SECTIONS },
      pages: Object.fromEntries(mine.filter((k) => PAGES[k]).map((k) => [k, PAGES[k]])) })
      .map((h) => (h.page === "config" ? { key: h.section, title: h.label, sub: h.crumb, section: "config", knob: h.knob || "" }
        : { key: h.page, title: h.label, sub: h.crumb, section: h.page })) : [];
    // DOCS IS A SHELF OF FILES, not one page (the owner, 2026-09-29: "I don't see the rest of the docs ... we need sub
    // settings to see all the files soul.md/counsel"): the same tree the tab's rail drew - the operator documents, the people
    // pages, How it works - each a card that opens that document
    // ...each card saying what it is, not which shelf it is on ("Operator documents" in grey under every name)
    // ...and LEARNED.md is Memory's, as sentences (2026-11-06): not a card of raw lines beside it
    const what = { ...Object.fromEntries(OPERATOR_DOCS.map((d) => [`d:${d.name}`, d.blurb])),
      "g:how": "Taskuary's chat and the gates a message passes" };
    let shelf = "";
    const docCards = docsTree(docCat).flatMap((e) => {
      if (e.head) shelf = e.key;
      if (e.head && e.key !== "g:how") return [];
      return [{ key: e.key, shelf, title: e.label, sub: String(what[e.key] || "").split(/(?<=\.)\s/)[0], sel: e.sel }];
    }).filter((c) => (SHELF[section] || []).includes(c.shelf));
    // ...a hit keeps the knob it found: it opened its group at the top, the setting itself somewhere below (the 2026-10-19 UI walk)
    // ...a phone knob opens Phone & chats, where its group is drawn now
    // ...one of a name (a panel and its switch share theirs), and a name that answers the words ahead of a description that mentions them
    const cards = asking ? [...places, ...hits.map(([k, m]) => (m.group === PHONE_GROUP ? { key: PHONE_PAGE, title: m.label || k, sub: `${PAGES[PHONE_PAGE].title} · ${m.desc || ""}`, section: PHONE_PAGE, knob: k }
      : { key: m.group, title: m.label || k, sub: `${m.group} · ${m.desc || ""}`, section: "config", knob: k }))]
        .filter((c, i, cs) => cs.findIndex((x) => x.title === c.title) === i).map((c) => (c.sub === c.title ? { ...c, sub: "" } : c)).sort((a, b) => nameRank(a, terms(needle)) - nameRank(b, terms(needle)))
      // ...a group the schema puts nothing in is not a card: "Other" said "its own panel" over an empty page once strays stopped drawing
      : section === "config" ? cfgShown.map((g) => ({ key: g, title: g, facts: glance(g, saved, slots) }))
      : SHELF[section] ? docCards.filter((c) => c.key !== "d:learned")
      : section === "memory" ? [{ key: "memory", node: <MemoryLines /> }]
      : section ? [{ key: section, title: PAGES[page].title, sub: PAGES[page].desc }] : [];
    // ...a first section that IS its one page (About you's You) opens as that page, as its chip would
    const open = gone || !section ? null : browseState.open ?? (!asked && onePage(section, SHELF) ? section : null);
    const label = (k) => (k === "you" ? "You" : k === "memory" ? "Memory" : PAGES[k].title);
    const where = about ? "About you" : "Settings";
    return browse({
      title: where, wide: about && section === "memory", onePage: onePage(section, SHELF), lands: !!(open && browseState.knob),
      summary: about ? "Your profile, documents and memory" : "",
      sections: mine.map((k) => ({ key: k, label: label(k) })),
      section: asking ? "" : section,
      // a section that is one page opens from its chip, with no card to press first (settingsMap.onePage)
      onSection: (key) => { setQ(""); onBrowseState?.({ section: key, open: onePage(key, SHELF) ? key : null }); },
      cards: cards.map((c, i) => ({ ...c, key: asking ? `${c.key}-${i}` : c.key,
        onOpen: c.node ? undefined : () => {
          setQ("");
          // a document is picked the way the rail picked it; an action entry is a one-shot, so it carries a nonce
          if (c.sel) { const e = c; setDocSel(e.sel.action ? { ...e.sel, n: Date.now() } : e.sel); }
          onBrowseState?.({ ...browseState, section: c.section || section, open: c.key, knob: c.knob || "", at: c.knob ? Date.now() : browseState.at });
        } })),
      query: asking ? q : "", plain: said.plain,
      search: about ? null : <BrowseSearch name="Search settings" value={q} onChange={setQ} words={filterWords} onOpen={readSaved} />,
      // what the assistant changed here - the tab drew it over Configuration
      tools: <>{hidden && <Typography data-tq-settings-hidden="" variant="body2" sx={{ mt: 1.5, color: DIM }}>{hidden}</Typography>}
        {section === "config" && !open && !asking ? <Box sx={{ mt: 1.5 }}><AssistantChanges /></Box>
        // the shelf's people pages come from DocsView's own reads - mounted unseen, as the tab's rail had it
        : SHELF[section] && !open ? <Box sx={{ display: "none" }}><DocsView onCatalog={onCatalog} catalogOnly /></Box> : null}</>,
      detail: open && section !== "memory" ? <SettingsPages only={{ page, group: section === "config" ? open : null, knob: browseState.knob || "", at: browseState.at }} q="" setQ={() => {}} onNavigate={onNavigate}
        onJump={() => {}} onSections={setCfgSecs} docSel={docSel} setDocSel={setDocSel} onCatalog={onCatalog} onRows={setSaved} onSlots={setSlots} /> : null,
      openLabel: !open ? "" : SHELF[section] ? `the document "${docCards.find((c) => c.key === open)?.title || (open === "d:learned" ? "LEARNED.md" : "Docs")}" (${where} - Docs)`
        : section === "you" ? "who you are - your name, your identity on each channel, what the agents are told (About you)"
        : section === PHONE_PAGE ? `Phone & chats (Settings) - your Taskuary chat on WhatsApp or Telegram${devMode ? ", and the chats bound to coding agents" : ""}`
        : `the settings group "${section === "config" ? open : PAGES[section]?.title}" (Settings)`,
      empty: null,
      note: gone ? `“${browseState.open}” is not a settings group any more - here are the ones there are.` : "",
    });
  }

  return (
    // THE BLOCK IS CENTRED, NOT THE PAGE INSIDE IT. Capping the page's width while the grid around
    // it stayed 1560 wide left the rail and the page glued to the left of the window with half a
    // screen of nothing beside them (the owner, 2026-09-18: "it's not centered??"). So the grid is
    // exactly rail + gutter + page and mx:auto centres the lot - and since PAGE is one number,
    // that sum never changes, which is what stops the rail drifting from page to page.
    <Box sx={{ display: "grid", gridTemplateColumns: { xs: "minmax(0, 1fr)", md: `${RAIL}px minmax(0,1fr)` },
      gap: 3, alignItems: "start", mx: "auto", maxWidth: RAIL + GUTTER + PAGE }}>
      <Box sx={{ position: { md: "sticky" }, top: { md: 62 }, maxHeight: { md: "calc(100vh - 74px)" }, overflowY: { md: "auto" } }}>
        <Typography id="tqSettingsRail" sx={{ color: INK, fontWeight: 600, fontSize: 16, mb: 1.5 }}>Settings</Typography>
        <TextField fullWidth placeholder="Search settings…" value={q}
          onChange={(e) => setQ(e.target.value)} sx={{ mb: 1.5, bgcolor: "var(--tq-panel, #fff)", borderRadius: 2 }}
          InputProps={{ startAdornment: <InputAdornment position="start"><SearchIcon sx={{ fontSize: 17, color: FAINT }} /></InputAdornment> }} />
        {/* THE RAIL IS THE MAP: a page, and under it the sections that page stacks. Eleven
            Configuration groups were a pill strip that ran off the right edge of the page, and a
            strip can only ever hold what fits across - a rail grows downward (the owner, 2026-09-18). */}
        {NAV.map((k) => {
          // the page you are in shows its sections unless you shut them yourself; the rest are
          // closed unless you opened them
          const on = !q && page === k, secs = q ? [] : sectionsOf(k), shown = k in open ? open[k] : on;
          return (
            <Box key={k}>
              <Box onClick={() => goTo(k)}
                sx={{ display: "flex", alignItems: "center", gap: 1.1, px: 1.25, height: 34, borderRadius: 1.75,
                  cursor: "pointer", fontSize: 12.5, fontWeight: on ? 600 : 400,
                  color: on ? "var(--tq-link, #41525f)" : DIM, bgcolor: on ? "var(--tq-inset, #eae4d8)" : "transparent",
                  "&:hover": { bgcolor: on ? "var(--tq-inset, #eae4d8)" : "var(--tq-panel, #f4f1ec)" } }}>
                {React.createElement(PAGES[k].icon, { sx: { fontSize: 16 } })}
                <Box component="span" sx={{ flex: 1, minWidth: 0 }}>{PAGES[k].title}</Box>
                {!!secs.length && (
                  <ExpandMoreIcon titleAccess={`${shown ? "hide" : "show"} ${PAGES[k].title}'s sections`}
                    onClick={(e) => { e.stopPropagation(); setOpen((o) => ({ ...o, [k]: !shown })); }}
                    sx={{ fontSize: 17, color: FAINT, transition: "transform .15s", transform: shown ? "none" : "rotate(-90deg)",
                      "&:hover": { color: INK } }} />
                )}
              </Box>
              {shown && secs.map((raw) => {
                // a string is a SECTION (a place on one long page); an object is a docs entry,
                // which switches what the page shows instead of scrolling it
                const e = typeof raw === "string" ? { key: raw, label: raw, section: raw } : raw;
                const at = on && (e.section ? here === e.section : sameSel(docSel, e.sel));
                return (
                  <Box key={e.key} onClick={() => (e.section ? goTo(k, e.section) : pickDoc(e.sel))}
                    sx={{ ml: e.head ? 1.5 : 2.5, pl: 1.25, pr: 0.75, py: e.head ? 0.6 : 0.45, cursor: "pointer",
                      fontSize: 12, lineHeight: 1.35, mt: e.head ? 0.75 : 0,
                      borderLeft: e.head ? "none" : `2px solid ${at ? ACCENT2 : BORDER}`,
                      color: at ? "var(--tq-link, #41525f)" : e.head ? "var(--tq-link, #55697a)" : DIM,
                      fontWeight: at ? 650 : e.head ? 700 : 400,
                      letterSpacing: e.head ? ".02em" : 0,
                      "&:hover": { color: "var(--tq-link, #41525f)", borderLeftColor: at ? ACCENT2 : "var(--tq-border, #c8c0b3)" } }}>
                    {e.label}
                  </Box>
                );
              })}
            </Box>
          );
        })}
        <Typography variant="caption" sx={{ color: FAINT, display: "block", pt: 2, px: 1.25, lineHeight: 1.6 }}>
          Everything here is stored locally, in the same SQLite file as your tasks.
        </Typography>
        {/* the one link out to the docs, and it is here because this is where someone already is
            when they are looking a setting up (taskuary.com/docs/settings is generated from the
            same settings_schema.json this page draws from, so it can never describe another app) */}
        <Typography variant="caption" sx={{ color: FAINT, display: "block", pt: 1, px: 1.25 }}>
          <Box component="a" href="https://taskuary.com/docs/settings" target="_blank" rel="noreferrer"
            sx={{ color: "var(--tq-link, #55697a)", textDecoration: "none", "&:hover": { textDecoration: "underline" } }}>
            Full documentation →
          </Box>
        </Typography>
      </Box>
      {/* every page carries its own heading now (PageHead), because there is no longer a
          "current page" for one heading up here to name - there is a document, and you are
          somewhere in it */}
      <Box sx={{ minWidth: 0 }}>
        <SettingsPages q={q} setQ={setQ} onNavigate={onNavigate} onJump={goTo} onSections={setCfgSecs}
          docSel={docSel} setDocSel={setDocSel} onCatalog={onCatalog} />
      </Box>
    </Box>
  );
}


// The log itself, newest first - the page used to be one button and a sentence, and nobody could
// tell what it was a log OF. Who is said in words: you, the router, an agent, a scheduled report.
const ACTOR_LABEL = { owner: "you", router: "the router", triage: "triage", report: "a report", system: "the app", startup: "startup", "connector-test": "a Test", msauth: "sign-in" };
// WHAT THE ASSISTANT CHANGED - a setting, a report's clock, a connection switched off - kept visible on the page that owns the knobs
// (2026-09-18). A record, with no undo (the owner, 2026-10-19: "no take it back button"): a knob set wrong is set again here. Hidden when empty.
const CHANGED = ["setting", "source", "connector"];
const AssistantChanges = () => {
  const [rows, setRows] = useState([]);
  const load = useCallback(async () => {
    // ...only what it CHANGED in the app - a setting, a report, a connection: its other acts ("review attached", "hub post", a demo's seeding)
    // read in raw internal words under this heading (the product audit, 2026-11-08)
    try { const { data } = await api.get("/api/audit/assistant", { params: { limit: 24 } }); setRows((data.data || []).filter((r) => CHANGED.includes(r.entity)).slice(0, 8)); }
    catch { /* the list is a nicety */ }
  }, []);
  useEffect(() => { load(); }, [load]);
  if (!rows.length) return null;
  const said = (r) => {
    const d = r.detail || {};
    if (r.entity === "setting") return `${d.key}: ${d.from ?? "(blank)"} → ${d.to}`;
    if (r.entity === "source") return `${r.action} · ${d.title || `report ${r.id}`}${d.to ? ` → ${d.to}` : ""}${d.changed ? ` (${d.changed.join(", ")})` : ""}`;
    if (r.entity === "connector") return `${r.action.replace("_", " ")} · ${d.name || `connection ${r.id}`}`;
    return "";
  };
  return (
    <Box sx={{ ...card, mb: 2, px: 1.5, py: 1.1, borderLeft: "4px solid var(--tq-border-strong, #6f8a6e)" }}>
      <Box sx={{ display: "flex", alignItems: "center", gap: 1 }}>
        <Typography sx={{ fontSize: 13, fontWeight: 600, color: INK, flex: 1 }}>What Taskuary changed</Typography>
      </Box>
      {rows.map((r, i) => (
        <Typography key={i} variant="body2" sx={{ fontSize: 12, color: INK, mt: 0.4 }}>
          <Box component="span" sx={{ color: FAINT, mr: 1 }}>{String(r.when || "").slice(0, 16)}</Box>{said(r)}
        </Typography>
      ))}
    </Box>
  );
};

// whether the app's calls stood, 7 and 30 days (workingNumbers.js) - a table of numbers and nothing said about them
const WorkingNumbers = () => {
  const [wins, setWins] = useState(null), [record, setRecord] = useState([]);
  useEffect(() => { api.get("/api/working").then(({ data }) => { setWins(data.windows || []); setRecord(data.record || []); }).catch(() => setWins([])); }, []);
  if (wins === null) return <CircularProgress size={16} sx={{ display: "block", mt: 1 }} />;
  if (!wins.length) return <Empty title="Not counted">Taskuary did not answer.</Empty>;
  const cols = `130px repeat(${wins.length}, minmax(0, 1fr))`;
  return (
    <Box sx={{ mt: 1 }}>
      <Box sx={{ display: "grid", gridTemplateColumns: cols, gap: 1.5, pb: 0.5, borderBottom: `1px solid ${BORDER}` }}>
        <span />{wins.map((w) => <Typography key={w.days} sx={{ ...label }}>Last {w.days} days</Typography>)}
      </Box>
      {workingTable(wins).map((r) => (
        <Box key={r.label} sx={{ display: "grid", gridTemplateColumns: cols, gap: 1.5, alignItems: "baseline", py: 0.75, borderBottom: `1px solid ${BORDER}` }}>
          <Typography variant="caption" sx={{ color: INK, fontWeight: 600 }}>{r.label}</Typography>
          {r.cells.map((c, i) => <Typography key={i} variant="caption" sx={{ color: DIM }}>{c}</Typography>)}
        </Box>
      ))}
      {/* THE TRACK RECORD (2026-10-25): each draft pattern's last 30 days - read-only, and nothing is ever sent on it */}
      <Typography sx={{ ...label, mt: 2, pb: 0.5, borderBottom: `1px solid ${BORDER}` }}
        data-tq-track-record>Track record · last 30 days · nothing is sent without your press</Typography>
      {!record.length && <Typography variant="caption" sx={{ color: FAINT, display: "block", py: 0.75 }}>No drafts in the last 30 days.</Typography>}
      {record.map(recordRow).map((r) => (
        <Box key={r.label} sx={{ display: "grid", gridTemplateColumns: "minmax(0, 260px) minmax(0, 1fr)", gap: 1.5, alignItems: "baseline", py: 0.75, borderBottom: `1px solid ${BORDER}` }}>
          <Typography variant="caption" sx={{ color: INK, fontWeight: 600, overflowWrap: "anywhere" }}>{r.label}</Typography>
          <Typography variant="caption" sx={{ color: DIM }}>{r.cell}</Typography>
        </Box>
      ))}
    </Box>
  );
};

const auditWho = (r) => ACTOR_LABEL[r.Actor] || r.Actor || r.ActorType || "?";
const AuditHistory = () => {
  const [rows, setRows] = useState(null);
  const [q, setQ] = useState("");
  const [failed, setFailed] = useState(false);
  const load = useCallback(() => {
    setFailed(false);
    api.get("/api/audit/recent", { params: { limit: 300 } })
      .then(({ data }) => setRows(data.data || [])).catch(() => setFailed(true));
  }, []);
  useEffect(load, [load]);
  const words = useMemo(() => logWords(rows || [], auditWho), [rows]);
  if (failed) return <Alert severity="error" action={<Button color="inherit" onClick={load}>Retry</Button>}>Couldn't load the activity log.</Alert>;
  if (rows === null) return <CircularProgress size={16} sx={{ display: "block", mt: 3 }} />;
  const said = readWords(q, words), who = auditWho;
  const shown = rows.filter((r) => passes(said.on, r) && (!said.plain || matches(said.plain, r.Actor, r.Action, r.EntityType, r.EntityId, r.Detail || "")));
  return (
    <Box sx={{ mt: 3 }}>
      <Box sx={{ display: "flex", alignItems: "center", gap: 1.5, mb: 1 }}>
        <Typography sx={{ ...label }}>Last {rows.length} actions</Typography>
        <Box sx={{ flex: 1 }} />
        <BrowseSearch small name="Search the log" value={q} onChange={setQ} words={words} sx={{ mt: 0, width: 300 }} />
      </Box>
      {!shown.length && <Empty>Nothing matches.</Empty>}
      {shown.map((r) => (
        <Box key={r.Id} sx={{ display: "grid", gridTemplateColumns: { xs: "minmax(0, 1fr)", md: "150px 110px 150px minmax(0, 1fr) 70px" }, overflowWrap: "anywhere", gap: 1.5, alignItems: "baseline", py: 0.75, borderBottom: `1px solid ${BORDER}` }}>
          <Typography variant="caption" sx={{ ...mono, color: FAINT, fontSize: 11 }}>{String(r.CreatedAt || "").slice(0, 16)}</Typography>
          <Typography variant="caption" sx={{ color: r.ActorType === "human" ? "var(--tq-success, #47654a)" : DIM, fontWeight: 600 }}>{who(r)}</Typography>
          <Typography variant="caption" sx={{ color: INK, fontWeight: 600 }}>{String(r.Action || "").replace(/_/g, " ")}</Typography>
          <Typography variant="caption" sx={{ color: DIM, minWidth: 0, overflow: "hidden", textOverflow: "ellipsis", whiteSpace: "nowrap" }} title={r.Detail || ""}>
            {r.EntityType}{r.EntityId ? ` ${r.EntityType === "task" ? `TQ-${String(r.EntityId).padStart(4, "0")}` : `#${r.EntityId}`}` : ""}
            {r.Detail ? ` — ${typeof r.Detail === "string" ? r.Detail : JSON.stringify(r.Detail)}` : ""}
          </Typography>
          <Typography variant="caption" sx={{ ...mono, color: "var(--tq-muted, #6e685f)", fontSize: 11 }} title={`row hash ${r.RowHash || ""}`}>{String(r.RowHash || "").slice(0, 8)}</Typography>
        </Box>
      ))}
    </Box>
  );
};

const HelpDialog = ({ help, onClose }) => (
  <Dialog open={!!help} onClose={onClose} fullWidth maxWidth="sm">
    {help && (
      <>
        <DialogTitle sx={{ display: "flex", alignItems: "center", gap: 1 }}>
          <HelpOutlineIcon sx={{ fontSize: 18, color: ACCENT2 }} />{help.title}
        </DialogTitle>
        <DialogContent>
          <Typography variant="body2" sx={{ whiteSpace: "pre-wrap", color: INK, lineHeight: 1.6 }}>{help.body}</Typography>
        </DialogContent>
        <ButtonBar><Button variant="contained" onClick={onClose}>Got it</Button></ButtonBar>
      </>
    )}
  </Dialog>
);

