// THIS COMPUTER (the owner, 2026-12-01: "we should have card for local machine where you can turn off so it can't access correct but on by
// default no?"): one switch the one rulebook reads (presspolicy.THIS_COMPUTER), saved as it is flipped. On, agents read anything on this
// computer and work in their task's folders; off, a read or a write outside the task's folders is his card. Where sign-ins and keys are kept is
// never read either way, and what the one rulebook holds (presspolicy.rows, /api/rulebook) waits for his press either way - drawn from it.
import React, { useEffect, useState } from "react";
import { Alert, Box, Switch, Typography } from "@mui/material";
import LaptopIcon from "@mui/icons-material/LaptopMac";
import { CardHead, CardRows, useRows } from "./CardRows.jsx";
import { Crumb } from "./ui.jsx";
import api from "./api";
import { plural } from "./timeWords.js";
import { DIM, INK } from "./theme.jsx";

export const THIS_COMPUTER = "agents_this_computer", OUTGOING = "agents_outgoing_guard"; // (outgoing.SETTING)
export const thisComputerOn = (v) => !["0", "false", "off", "no"].includes(String(v ?? "1").trim().toLowerCase());
export const readThisComputer = (name = THIS_COMPUTER, unset = "1") => api.get("/api/settings").then(({ data }) =>
  thisComputerOn((data?.data || []).find((r) => r.Name === name)?.Value ?? unset));
export const thisComputerDesc = (on) => (on ? "on · agents can read the files on this computer"
  : "off · agents ask before they leave their task's folders");

export default function ThisComputer({ onBack, onChanged }) {
  const [on, setOn] = useState(null), [guard, setGuard] = useState(null), [err, setErr] = useState(""), [rules, setRules] = useState([]);
  useEffect(() => { readThisComputer().then(setOn).catch(() => setOn(true)); }, []);
  useEffect(() => { readThisComputer(OUTGOING, "0").then(setGuard).catch(() => {}); }, []);
  useEffect(() => { api.get("/api/rulebook").then(({ data }) => setRules(data?.data || [])).catch(() => setRules([])); }, []);
  const said = (o) => rules.filter((r) => r.outcome === o);
  const flip = async (v, name = THIS_COMPUTER, set = setOn) => {
    set(v); setErr("");
    try { await api.patch("/api/settings", { name, value: v ? "1" : "0" }); if (name === THIS_COMPUTER) onChanged?.(v); }
    catch (e) { set(!v); setErr(e?.response?.data?.detail || "That was not saved - try again."); }
  };
  const at = useRows("");
  const list = (o) => <Box component="table" data-tq-rulebook={o} sx={{ borderCollapse: "collapse", fontSize: 13, lineHeight: 1.5, color: INK }}>
    <tbody>{said(o).map((r) => <tr key={r.kind}><Box component="td" sx={{ py: 0.375, px: 0 }}>{r.why.replace(/^./, (c) => c.toUpperCase())}</Box></tr>)}</tbody></Box>;
  const switched = (props, label) => <Switch inputProps={{ "aria-label": label }} {...props} />;
  return <Box sx={{ maxWidth: 760, mx: "auto" }} data-tq-this-computer="">
    <Crumb section="Connections" onBack={onBack} />
    {err && <Alert severity="error" onClose={() => setErr("")} sx={{ mb: 1.5 }}>{err}</Alert>}
    <CardRows at={at} head={<CardHead name="This computer" dot={on === false ? "var(--tq-muted, #cfc7b8)" : "var(--tq-success, #47654a)"}
      logo={<Box sx={{ width: 30, height: 30, borderRadius: 2, flexShrink: 0, display: "flex", alignItems: "center", justifyContent: "center", bgcolor: "var(--tq-inset, #e9e3d8)", color: DIM }}><LaptopIcon sx={{ fontSize: 17 }} /></Box>}
      state={on === null ? "Checking…" : on ? "On. Agents may read anything here and work in their task's folders" : "Off. Agents ask before they leave their task's folders"}
      desc="Either way, everything else an agent runs (a build, an install, a test, a script, a fetch) runs with no card, except what is listed here."
      action={switched({ "data-tq-this-computer-on": "", checked: on !== false, disabled: on === null, onChange: (e) => flip(e.target.checked) }, "Agents may read anything on this computer")} />}
      rows={[
        { id: "guard", label: "Guard what agents send out", value: guard === null ? "" : guard ? "On" : "Off", body: <Box sx={{ display: "flex", alignItems: "flex-start", gap: 1.5 }}>
          <Typography sx={{ flex: 1, color: DIM, fontSize: 13, lineHeight: 1.55 }}>
            On, a file going to a website you didn't name on the task asks you first, in case something an agent read tricked it. Reading any site is
            free. A program written to get around this can still send out. Turned on, it covers agents started from then on.</Typography>
          {switched({ "data-tq-outgoing-guard": "", checked: !!guard, disabled: guard === null, onChange: (e) => flip(e.target.checked, OUTGOING, setGuard) }, "Guard what agents send out")}</Box> },
        !!said("press").length && { id: "press", label: "Waits for your press", value: plural(said("press").length, "kind"), body: list("press") },
        !!said("never").length && { id: "never", label: "Never, even with your yes", value: plural(said("never").length, "kind"), body: list("never") },
      ]} />
  </Box>;
}
