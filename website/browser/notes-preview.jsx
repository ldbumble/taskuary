// Throwaway: every note, switch and pick list
import "../src/fonts.css"; import "../src/appTheme.css"; import "../src/assistantView.css"; import "../src/viewSpec.css";
import React, { useState } from "react"; import { createRoot } from "react-dom/client"; import { Alert, Box, Button, FormControlLabel, Switch } from "@mui/material";
import { AppThemeProvider } from "../src/AppThemeProvider.jsx"; import { AccountProfile, SkillProfile, WorkstreamSelect } from "../src/Workstream.jsx";
import DebatePicker from "../src/DebatePicker.jsx"; import ProposalCard from "../src/ProposalCard.jsx"; import ConnectionTabs from "../src/ConnectionTabs.jsx";
import PickListN from "../src/PickList.jsx";
const S = ["error", "warning", "info", "success"], W = { error: "The server could not be reached.", warning: "These changes are not saved yet.", info: "Install Claude Code or Codex, then reopen this card.", success: "Saved. It runs every Monday at 8." };
const LONG = "The WhatsApp connection kept dropping, so Taskuary stopped retrying before WhatsApp could flood your phone with linked-device sync notices. Check the network, then click Restart bridge once.";
const H = ({ children }) => <div style={{ font: "600 12px 'IBM Plex Sans'", margin: "18px 0 8px", color: "var(--tq-muted)" }}>{children}</div>;
const Col = ({ children }) => <Box sx={{ display: "flex", flexDirection: "column", gap: 1 }}>{children}</Box>;
const choices = [{ pick: "cli:claude", model: "opus", label: "Claude Code · opus" }, { pick: "cli:codex", model: "gpt", label: "Codex · default model" }];
function Dual() { const [p, set] = useState({ first: choices[0], partner: choices[1] }); return <DebatePicker choices={choices} pair={p} change={set} primary={choices[0]} />; }
const conns = ["GitHub", "Work GitHub"].map((Name, i) => ({ ConnectorId: i + 1, Type: "github", Name, Active: true, HasSecret: true, State: { state: "connected", line: "Connected" } }));
const prop = { id: "p1", version: 1, status: "proposed", kind: "task.create_from_text", label: "Start the coding agent", clear: false, repo_choices: ["northwind/ledger", "northwind/portal"], params: { kind: "coding", text: "Fix the late badge on the board", title: "Fix the late badge" } };
const Sw = (p) => { const [on, set] = useState(!!p.on); return <Switch {...{ ...p, on: undefined }} checked={on} onChange={(e) => set(e.target.checked)} />; };
createRoot(document.getElementById("root")).render(<AppThemeProvider><Box sx={{ p: { xs: 1.75, sm: 3 }, background: "var(--tq-canvas,#f6f4f1)", color: "var(--tq-text,#222)", minHeight: "100vh", boxSizing: "border-box", fontSize: 12.5, display: "grid", gap: 3, gridTemplateColumns: { xs: "minmax(0,1fr)", sm: "1fr 1fr" } }}>
  <div data-part="notes"><H>One line</H><Col>{S.map((s) => <Alert key={s} severity={s}>{W[s]}</Alert>)}</Col>
    <H>With a press, with a close</H><Col>{S.map((s) => <Alert key={s} severity={s} action={<Button size="small" color="inherit">Try again</Button>}>{W[s]}</Alert>)}<Alert severity="error" onClose={() => {}}>{W.error}</Alert></Col>
    <H>Long, on a card</H><Box sx={{ p: 2, borderRadius: 2, background: "var(--tq-panel,#fffdfb)", border: "1px solid var(--tq-border)" }}><Col><Alert severity="warning">{LONG}</Alert><Alert severity="error" onClose={() => {}}>{LONG}</Alert><Alert severity="info" action={<Button size="small">Make a report</Button>}>{LONG}</Alert></Col></Box></div>
  <div data-part="controls"><H>Switches</H><Box sx={{ p: 2, borderRadius: 2, background: "var(--tq-panel,#fffdfb)", border: "1px solid var(--tq-border)" }}>
      <Box sx={{ display: "flex", gap: 3, alignItems: "center", flexWrap: "wrap" }} data-part="switches"><span>on <Sw on /></span><span>off <Sw /></span><span>on, not yours <Switch checked disabled /></span><span>off, not yours <Switch checked={false} disabled /></span></Box>
      <FormControlLabel sx={{ mt: 1.5, "& .MuiTypography-root": { fontSize: 12.5 } }} control={<Sw on data-first="" />} label="Send me a brief every morning" />
      <Box sx={{ display: "flex", gap: 1, mt: 1.5, alignItems: "flex-start" }}><Sw on sx={{ mt: -0.5 }} /><div><b>Read new mail</b><div style={{ color: "var(--tq-muted)" }}>Checked every five minutes.</div></div></Box>
      <div className="tq-view" style={{ "--d-s1": "#4f7f8f", "--d-ink": "inherit", marginTop: 12 }}><label className="tq-view-control row"><Sw on /><span>Only late ones (a view's own color)</span></label></div></Box>
    <H>Pick lists</H><Box sx={{ p: 2, borderRadius: 2, background: "var(--tq-panel,#fffdfb)", border: "1px solid var(--tq-border)", display: "flex", flexDirection: "column", gap: 1.5, alignItems: "flex-start" }} data-part="picks">
      <WorkstreamSelect taskId={1} value={{ slug: "day" }} /><SkillProfile skill={{ slug: "x", title: "Bills", profile: "" }} /><AccountProfile conn={{ ConnectorId: 4, Workstream: "" }} />
      <PickListN native name="n" value="over" onPick={() => {}} options={[{ value: "wanted", label: "Keep it open" }, { value: "over", label: "Mark done" }]} />
      <Dual /><ProposalCard p={prop} onConfirm={() => {}} onCancel={() => {}} /><Box sx={{ width: "100%" }}>
      <ConnectionTabs conn={conns[1]} connectors={conns} ways={null} onSelect={() => {}} sources={[1, 2].map((c) => ({ Address: "northwind/ledger", Channel: "github", Active: true, ConnectorId: c, GitHubRoute: { preferred: 0, selected: 0 } }))} onRoute={() => {}}><div /></ConnectionTabs></Box></Box></div>
</Box></AppThemeProvider>);
