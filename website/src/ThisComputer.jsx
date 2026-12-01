// THIS COMPUTER (the owner, 2026-12-01: "we should have card for local machine where you can turn off so it can't access correct but on by
// default no?"): one switch the one rulebook reads (presspolicy.THIS_COMPUTER), saved as it is flipped. On, agents read anything on this
// computer and work in their task's folders; off, a read or a write outside the task's folders is his card. Where sign-ins and keys are kept is
// never read either way, and deleting, sending, paying or shipping waits for his press either way.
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
  : "Off - agents stay in their task's own folders; anything outside them asks you first");

export default function ThisComputer({ onBack, onChanged }) {
  const [on, setOn] = useState(null), [err, setErr] = useState("");
  useEffect(() => { readThisComputer().then(setOn).catch(() => setOn(true)); }, []);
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
      Off, agents stay in their task's own folders: reading or writing anywhere else asks you first. Either way, where your sign-ins and keys
      are kept is never read, and deleting your files, sending, paying or shipping waits for your press.</Typography>
  </Box>;
}
