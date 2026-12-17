import React, { useRef, useState } from "react";
import { Alert, Box, Button, Typography } from "@mui/material";
import api from "./api.js";
import { doorOf, parseDigest } from "./digestText.js";
import { label as btnLabel } from "./buttons.js";
import { openAppLink } from "./appLinks.js";
import { placeHref } from "./words.js";
import ConnectAi from "./ConnectAi.jsx";
import BriefDashboard from "./BriefDashboard.jsx";

// A failed digest names its way on: the connection that would fix it, and the digest written again. `sourceId` is
// the Morning digest report when the caller knows it; else it is looked up by name, the way the cards spot one.
function DigestWayOn({ sourceId, noAi = false }) {
  const [busy, setBusy] = useState(false);
  const [said, setSaid] = useState("");
  const again = async () => {
    setBusy(true); setSaid("");
    try {
      let sid = sourceId;
      if (sid == null) sid = ((await api.get("/api/sources")).data?.data || [])
        .find((s) => s.Channel === "report" && /^Morning digest\b/i.test(s.Address || ""))?.SourceId;
      if (sid == null) throw new Error("the Morning digest report is not here any more");
      const { data } = await api.post(`/api/reports/${sid}/rerun`);
      setSaid(`Writing it again in the background. ${data?.lands || "If it fails, the bell says why."}`);
    } catch (e) { setSaid(`It could not be started - ${e?.response?.data?.detail || e?.message || "the app did not answer"}.`); }
    setBusy(false);
  };
  return <Box sx={{ mt: 0.75 }}>
    <Box sx={{ display: "flex", gap: 1, flexWrap: "wrap" }}>
      <Button size="small" variant="outlined" disabled={busy} onClick={again}>{busy ? "Starting…" : btnLabel("try_again")}</Button>
      {/* the AI section, by its place (words.json): "#connector=" named no card, and the bare Connections landing opened (2026-10-19) */}
      {/* ...and with none connected, the one button every "no AI" line carries (owner-approved, 2026-10-21) */}
      {noAi ? <ConnectAi variant="outlined" />
        : <Button size="small" component="a" href={placeHref("ai")} onClick={(e) => { e.preventDefault(); openAppLink(placeHref("ai")); }}>Check the AI connection</Button>}
    </Box>
    {said && <Typography sx={{ fontSize: 12, mt: 0.5, color: "var(--tq-link, #55697a)" }}>{said}</Typography>}
  </Box>;
}

const URL = /(https?:\/\/[^\s<>"')\]]+)/g;
const LINK = { color: "var(--tq-link, #526978)", fontWeight: 600, textDecoration: "none" };
const REF = /\b(TQ-\d{3,})\b/g;
const goTask = (e, id) => { e.preventDefault(); openAppLink(`task=${id}`); };
// a ref the model wrote WITHOUT the link the data gave it is still a door into the task, unless the item links it already
const Refs = ({ text, linked }) => text.split(REF).map((part, i) => {
  const id = /^TQ-(\d+)$/.exec(part)?.[1];
  return id && !linked.has(Number(id))
    ? <a key={i} href={`#task=${Number(id)}`} onClick={(e) => goTask(e, Number(id))} style={LINK}>{part}</a>
    : <React.Fragment key={i}>{part}</React.Fragment>;
});
// FOLLOW UP ON A LINE ABOUT SOMETHING OWED BY SOMEBODY ELSE (the owner, 2026-11-26: "information without action is not worth much"): his press
// hands the thread to its task's agent as his own line and opens that task - closed or never made, the server's road brings it (follow-up).
// A press that failed says why beside the link, which stays to press again
function FollowUp({ mid, href }) {
  const [busy, setBusy] = useState(false), [said, setSaid] = useState(""), going = useRef(false);
  const go = async (e) => {
    e.preventDefault();
    if (going.current) return;             // a second press while the first is on its way starts nothing: his line reaches the agent once
    going.current = true; setBusy(true); setSaid("");
    try { openAppLink(`task=${(await api.post(`/api/messages/${mid}/follow-up`)).data.taskId}`); }
    catch (x) { setSaid(` It could not be started - ${String(x?.response?.data?.detail || x?.message || "the app did not answer").replace(/\.+$/, "")}.`); }
    going.current = false; setBusy(false);
  };
  return <><a href={href} onClick={go} aria-busy={busy} data-tq-follow-up={mid} style={LINK}>{busy ? "Opening…" : "Follow up →"}</a>
    {said && <span role="alert">{said}</span>}</>;
}
const Linked = ({ children }) => {
  const text = String(children || ""), linked = new Set([...text.matchAll(/#task=(\d+)/g)].map((m) => Number(m[1])));
  return text.split(URL).map((part, i) => {
    if (!/^https?:\/\//.test(part)) return <Refs key={i} text={part} linked={linked} />;
    const door = doorOf(part);
    if (door?.kind === "followup") return <FollowUp key={i} mid={door.mid} href={part} />;
    return <a key={i} href={part} target={door ? undefined : "_blank"} rel="noreferrer" style={LINK}
      onClick={(e) => { if (door) goTask(e, door.tid); }}>
      {door ? `open TQ-${String(door.tid).padStart(4, "0")} →` : part}
    </a>;
  });
};

const Sections = ({ sections }) => <Box sx={{ display: "grid", gap: 1.25 }}>
  {sections.map((section) => <Box component="section" key={section.title}
    sx={{ border: "1px solid var(--tq-border, #e1ddd5)", borderRadius: 2, bgcolor: "var(--tq-panel, #fff)", overflow: "hidden" }}>
    <Typography component="h3" sx={{ m: 0, px: 1.35, py: 0.85, bgcolor: "var(--tq-panel, #f5f2ec)",
      borderBottom: "1px solid var(--tq-border, #e6e0d7)", color: "var(--tq-text, #343832)", fontSize: 13, fontWeight: 600 }}>
      {section.title}
    </Typography>
    <Box component="ol" sx={{ m: 0, py: 1, pl: 4.25, pr: 1.4, color: "var(--tq-text, #393b37)",
      "& li": { pl: 0.35, mb: 0.7, fontSize: 12.5, lineHeight: 1.55, whiteSpace: "pre-wrap" },
      "& li:last-of-type": { mb: 0 }, "& li::marker": { color: "var(--tq-success, #718775)", fontWeight: 600 } }}>
      {section.items.map((item, i) => <li key={`${section.title}-${i}`}><Linked>{item}</Linked></li>)}
    </Box>
  </Box>)}
</Box>;

export default function DigestText({ text, sourceId = null, metrics }) {
  const digest = parseDigest(text);
  return <Box sx={{ textAlign: "left" }}>
    {digest.error && <Alert severity="error" variant="outlined" sx={{ mb: 1.25, alignItems: "flex-start",
      bgcolor: "var(--tq-panel, #fff8f5)", borderColor: "var(--tq-edge-red, #e6bcb2)", "& .MuiAlert-message": { width: "100%" } }}>
      <Typography sx={{ fontSize: 13, fontWeight: 600, mb: 0.35 }}>{digest.plain}</Typography>
      {digest.sections.length > 0 && <Typography sx={{ fontSize: 12.25, lineHeight: 1.5 }}>What it would have read is folded below, not yet summarised.</Typography>}
      {/* the AI's own words are the detail, never the headline */}
      <Box component="details" sx={{ mt: 0.4, "& summary": { cursor: "pointer", fontSize: 12, color: "var(--tq-muted, #817b72)" } }}>
        <summary>What the AI said</summary>
        <Typography sx={{ fontSize: 12, color: "var(--tq-muted, #817b72)", whiteSpace: "pre-wrap" }}>{digest.error}</Typography>
      </Box>
      <DigestWayOn sourceId={sourceId} noAi={/^No active AI connector/.test(digest.error)} />
    </Alert>}
    {digest.error && digest.meta && <Typography variant="caption" sx={{ display: "block", color: "var(--tq-muted, #817b72)", mb: 1 }}>
      {digest.meta}
    </Typography>}
    {!digest.error && <BriefDashboard morning groups={digest.sections} period={digest.meta} metrics={metrics}
      renderItem={(item) => <Linked>{item}</Linked>} />}
    {digest.error && digest.sections.length > 0 && <Box component="details" sx={{ mt: 0.75,
      "& summary": { cursor: "pointer", color: "var(--tq-secondary, #65766a)", fontSize: 12, fontWeight: 600, py: 0.5 },
      "&[open] summary": { mb: 0.75 } }}>
      <summary>Show unreviewed source data</summary>
      <Typography variant="caption" sx={{ display: "block", color: "var(--tq-muted, #817b72)", mb: 0.8 }}>
        The AI did not judge or summarize these items. They are grouped only to make the source readable.
      </Typography>
      <Sections sections={digest.sections} />
    </Box>}
  </Box>;
}

