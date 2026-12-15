import { busyButton } from "./busyButton.js";
// Some work is not ours to do: hand it to the person whose job it is - in your own words, as one send card on the task that your press
// sends (the owner, 2026-12-02: "Yes, a normal card"), or as your ask to the task's agent, which writes the forward from the task's own context and raises its card (the owner, 2026-11-27: "side model should
// never work in agent canvas"). Its own module because two places offer it: the Tasks header bar, and the Timeline panel you get by
// hovering a row - same form, wherever you happened to notice the task.
import React, { useEffect, useState } from "react";
import { Box, Button, CircularProgress, MenuItem, Select, TextField, Typography } from "@mui/material";
import ForwardToInboxIcon from "@mui/icons-material/ForwardToInbox";
import api from "./api";
import { ContactPicker, useContacts } from "./ui.jsx";
import { FAINT, selSx } from "./theme.jsx";
import { label } from "./buttons.js";
import { usualHandWhy } from "./taskFilter.js";

const msgOf = (e, fallback) => (e?.response?.status === 404
  ? "This needs the new server — restart Taskuary and try again."
  : e?.response?.data?.detail || fallback);

// `onRaised`: its card is up on the task - the page closes the drawer onto it
// `said`: {to, note} the owner typed to the Assistant ("send this to gail@...") - To and the words filled in
export const Handoff = ({ taskId, onRaised, said = null }) => {
  const [to, setTo] = useState(said?.to || "");
  const [channel, setChannel] = useState("email");
  // the channels with a connection behind them - the same list + New offers
  const [targets, setTargets] = useState([]);
  useEffect(() => {
    api.get("/api/send-targets").then(({ data }) => setTargets((data.data || []).map((x) => x.channel))).catch(() => {});
  }, []);
  const [text, setText] = useState(said?.note || "");
  const [busy, setBusy] = useState("");
  const people = useContacts();
  const [err, setErr] = useState("");
  // THE USUAL RECIPIENT, CHOSEN NOT SENT (the owner, 2026-10-25: "Hand it to a person pre-fills the usual recipient"): the person this
  // sender's asks were handed to before fills To - never over a name already typed - and the owner still presses Send it. Nobody
  // learned, or the ask failing, leaves the form as it always was.
  const [usual, setUsual] = useState(null);
  useEffect(() => {
    let on = true;
    api.get(`/api/tasks/${taskId}/handoff/usual`).then(({ data }) => {
      if (!on || !data?.to) return;
      setUsual(data); setTo((v) => v || data.to);
      if (data.channel) setChannel((c) => (c === "email" ? data.channel : c));
    }).catch(() => {});
    return () => { on = false; };
  }, [taskId]);
  const call = async (body) => (await api.post(`/api/tasks/${taskId}/handoff`, body)).data;
  // SEND TO AGENT: his ask to the task's agent - who, by what, and his words as its note; the agent's card comes back for his Send
  const [asked, setAsked] = useState(false);
  const ask = async () => {
    setBusy("ask"); setErr("");
    try { await call({ to, channel, text, ask: true }); setAsked(true); }
    catch (e) { setErr(msgOf(e, "Could not ask the agent")); }
    setBusy("");
  };
  // ONE SEND CARD: his words go up on the task as a card; its Send goes through the one press road, and what came of it stays on the card
  const raise = async () => {
    setBusy("send"); setErr("");
    try { await call({ to, channel, text }); onRaised?.(); }
    catch (e) { setErr(msgOf(e, "Could not put the card up")); }
    setBusy("");
  };
  if (asked) return (
    <Typography variant="body2" sx={{ color: "var(--tq-success, #47654a)", fontWeight: 600 }}>
      ✓ asked the agent - its card for {to} lands in the task
    </Typography>
  );
  return (
    <Box sx={{ display: "flex", flexDirection: "column", gap: 1 }}>
      <Box sx={{ display: "flex", gap: 1, alignItems: "center", flexWrap: "wrap" }}>
        {/* whatever this install can actually send on, not a hardcoded two. "teams" with nobody
            named still posts into the task's OWN chat, which is why it stays listed separately. */}
        <Select size="small" value={channel} onChange={(e) => setChannel(e.target.value)} sx={{ ...selSx, minWidth: 110 }}>
          <MenuItem value="email" sx={{ fontSize: 12.5 }}>email</MenuItem>
          <MenuItem value="teams" sx={{ fontSize: 12.5 }}>Teams chat</MenuItem>
          {targets.filter((x) => !["email", "teams"].includes(x)).map((x) => (
            <MenuItem key={x} value={x} sx={{ fontSize: 12.5 }}>{x}</MenuItem>
          ))}
        </Select>
        {/* the press opens on the one thing to type first (the 2026-10-28 flow walk: a name typed after Hand it to a person went nowhere) */}
        <ContactPicker people={people} value={to} onChange={setTo} onPick={setTo} channel={channel} autoFocus
          placeholder="who should own this — name or email" sx={{ flex: 1, minWidth: 220 }} />
        <Button size="small" onClick={ask} disabled={!!busy || !to.trim()} title="This task's agent writes the forward and puts it up as a card for your Send">
          {busy === "ask" ? <CircularProgress size={12} /> : label("regular_agent")}
        </Button>
      </Box>
      {usual && to === usual.to && (
        <Typography variant="caption" sx={{ color: FAINT, mt: -0.5 }} data-tq-handoff-usual="">{usualHandWhy(usual)}</Typography>)}
      <TextField multiline minRows={4} size="small" value={text} onChange={(e) => setText(e.target.value)}
        placeholder="What they need to know - its card goes up on the task as you write it, or the note to the agent when you press Send to agent." />
      <Box sx={{ display: "flex", gap: 1, alignItems: "center" }}>
        <Button size="small" variant="contained" disableElevation disabled={!!busy || !to.trim() || !text.trim()}
          {...busyButton(busy === "send", "Preparing the card")} startIcon={busy === "send" ? <CircularProgress size={11} sx={{ color: "#fff" }} /> : <ForwardToInboxIcon sx={{ fontSize: 15 }} />}
          onClick={raise}>Put up its card</Button>
        {err && <Typography variant="caption" sx={{ color: "var(--tq-danger, #6b2733)" }}>{err}</Typography>}
      </Box>
    </Box>
  );
};
