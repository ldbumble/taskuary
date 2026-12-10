// THIS COMPUTER (the owner, 2026-12-01: "we should have card for local machine where you can turn off so it can't access correct but on by
// default no?"): one switch the one rulebook reads (presspolicy.THIS_COMPUTER), saved as it is flipped. On, agents read anything on this
// computer and work in their task's folders; off, a write outside the task's folders - and a command that may write there - is his card; a read never is (the owner,
// 2026-12-10; readgate.judge). Where sign-ins and keys are kept is
// never read either way, and what the one rulebook holds (presspolicy.rows, /api/rulebook) waits for his press either way - drawn from it.
import React, { useEffect, useState } from "react";
import { Alert, Box, Switch, Typography } from "@mui/material";
import { Crumb } from "./ui.jsx";
import api from "./api";
import { DIM, INK } from "./theme.jsx";

export const THIS_COMPUTER = "agents_this_computer";
export const thisComputerOn = (v) => !["0", "false", "off", "no"].includes(String(v ?? "1").trim().toLowerCase());
export const readThisComputer = () => api.get("/api/settings").then(({ data }) =>
  thisComputerOn((data?.data || []).find((r) => r.Name === THIS_COMPUTER)?.Value));
export const thisComputerDesc = (on) => (on ? "On - agents may read anything on this computer and work in their task's folders"
  : "Off - agents write only in their task's own folders; a command that writes or may write outside them asks you first");

export default function ThisComputer({ onBack, onChanged }) {
  const [on, setOn] = useState(null), [err, setErr] = useState(""), [rules, setRules] = useState([]);
  useEffect(() => { readThisComputer().then(setOn).catch(() => setOn(true)); }, []);
  useEffect(() => { api.get("/api/rulebook").then(({ data }) => setRules(data?.data || [])).catch(() => setRules([])); }, []);
  const said = (o) => rules.filter((r) => r.outcome === o);
  const flip = async (v) => {
    setOn(v); setErr("");
    try { await api.patch("/api/settings", { name: THIS_COMPUTER, value: v ? "1" : "0" }); onChanged?.(v); }
    catch (e) { setOn(!v); setErr(e?.response?.data?.detail || "That was not saved - try again."); }
  };
  return <Box sx={{ p: 3, maxWidth: 720 }} data-tq-this-computer="">
    <Crumb section="Connections" onBack={onBack} title="This computer" />
    {err && <Alert severity="error" onClose={() => setErr("")} sx={{ my: 1.5 }}>{err}</Alert>}
    <Box sx={{ display: "flex", alignItems: "center", gap: 1.5, my: 2 }}>
      <Typography sx={{ color: INK, fontWeight: 600, fontSize: 14, flex: 1 }}>Agents may read anything on this computer and work in their task's folders</Typography>
      <Switch data-tq-this-computer-on="" checked={on !== false} disabled={on === null} onChange={(e) => flip(e.target.checked)} />
    </Box>
    <Typography variant="body2" sx={{ color: DIM, lineHeight: 1.55 }}>
      Off, agents write only in their task's own folders: a command that writes or may write anywhere else asks you first, and one that only reads never does. Either way, everything else an agent runs -
      a build, an install, a test, a script, a fetch - runs with no card, except what is listed here.</Typography>
    {[["press", "Waits for your press"], ["never", "Never, even with your yes"]].map(([o, head]) => !!said(o).length &&
      <Box key={o} component="table" data-tq-rulebook={o} sx={{ mt: 2, borderCollapse: "collapse", fontSize: 13, color: INK }}>
        <thead><tr><Box component="th" sx={{ textAlign: "left", fontWeight: 600, color: DIM, pb: 0.5 }}>{head}</Box></tr></thead>
        <tbody>{said(o).map((r) => <tr key={r.kind}><Box component="td" sx={{ py: 0.25 }}>{r.why.replace(/^./, (c) => c.toUpperCase())}</Box></tr>)}</tbody>
      </Box>)}
  </Box>;
}
