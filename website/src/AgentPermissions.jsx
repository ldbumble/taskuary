import React, { useCallback, useEffect, useState } from "react";
import { Box, Button, MenuItem, Select, Typography } from "@mui/material";
import api from "./api";
import { BORDER, DIM, INK } from "./theme.jsx";
import { ACCESS, accessOf, accessSave } from "./agentAccess.js";

// AGENT PERMISSIONS, IN ONE PLACE (the owner, 2026-10-05: "make place in settings for permissions"). Each connection already
// carries its Authority on its own card (ConnectorsView.AuthorityRow); this is the same field, every connection on one page,
// so "what may my agents change?" has one answer to read. The general agent's own reach is the knob above this table.

export default function AgentPermissions({ onLoaded }) {
  const [rows, setRows] = useState(null);
  const [jobs, setJobs] = useState(null), [jobError, setJobError] = useState(""), [changing, setChanging] = useState(false);
  const readJobs = useCallback(async () => {
    try {
      const { data } = await api.get("/api/sources");
      setJobs(data.data.filter(s => s.Channel === "report")); setJobError("");
    } catch { setJobs(null); setJobError("Scheduled work could not be checked. Refresh to try again."); }
  }, []);
  useEffect(() => {
    readJobs();
    window.addEventListener('routine-permissions-changed', readJobs);
    return () => window.removeEventListener('routine-permissions-changed', readJobs);
  }, [readJobs]);
  const pause = async (s) => {
    setChanging(true);
    try { await api.post("/api/sources", { SourceId: s.SourceId, Active: false }); window.dispatchEvent(new Event("routine-paused")); await readJobs(); }
    catch { setJobError("Could not confirm the pause. Refresh to check."); }
    finally { setChanging(false); }
  };
  const [busy, setBusy] = useState(0);
  const [err, setErr] = useState("");
  // a request that failed is not an empty answer (PhoneDoorways): "no connections" would be a lie about the owner's setup
  const load = useCallback(async () => {
    try { setRows((await api.get("/api/connectors")).data.data || []); setErr(""); onLoaded?.(true); }
    catch (e) { setRows(null); setErr(e?.response?.data?.detail || "could not read your connections just now"); onLoaded?.(false); }
  }, [onLoaded]);
  useEffect(() => { load(); }, [load]);
  const save = async (c, body) => {
    setBusy(c.ConnectorId); setErr("");
    try { await api.post("/api/connectors", { ConnectorId: c.ConnectorId, ...body }); await load(); }
    catch (e) { setErr(e?.response?.data?.detail || "could not save that"); }
    setBusy(0);
  };
  // ...never an AI card (the server's IsAI, llm.AI_TYPES): it is what agents think with, not a system they act in - "HIPAA AI - off for agents"
  // read as if agents could not use the AI (2026-11-15)
  const live = (rows || []).filter((c) => c.Active && !c.IsAI);
  return (
    <Box sx={{ mb: 2 }} data-tq-agent-permissions>
      <Typography component="h2" sx={{ fontSize: 18, fontWeight: 600, color: INK }}>What can act without me?</Typography>
      <Typography variant="body2" sx={{ color: DIM, my: 1 }}>Review active reports and routines here. Pause stops future scheduled runs. Work already in progress may continue. Saved permissions below can be removed separately.</Typography>
      {jobError && <Typography role="alert" color="error">{jobError}</Typography>}
      {jobs && !jobs.some(s => s.Active) && <Typography variant="body2">No active reports or routines.</Typography>}
      {jobs?.filter(s => s.Active).map(s => <Box key={s.SourceId} sx={{ display: "flex", gap: 1, alignItems: "center", py: 1, borderBottom: `1px solid ${BORDER}` }}>
        <Box sx={{ flex: 1, minWidth: 0, overflowWrap: "anywhere" }}>
          <Typography sx={{ color: INK, fontWeight: 600, fontSize: 13 }}>{s.Address}</Typography>
          <Typography variant="body2" sx={{ color: DIM }}>{[s.ScheduleWords, s.RouteWords].filter(Boolean).join(" · ")}</Typography>
          {s.LastPolledAt && <Typography variant="caption" sx={{ color: DIM }}>Last checked {s.LastPolledAt}</Typography>}
        </Box>
        <Button size="small" disabled={changing} onClick={() => pause(s)} aria-label={`Pause ${s.Address}`}>Pause</Button>
      </Box>)}
      <Button size="small" onClick={readJobs} disabled={changing}>Refresh scheduled work</Button>
      <Typography sx={{ fontWeight: 600, color: INK, mt: 2 }}>Connection authority</Typography>
      <Typography variant="body2" sx={{ color: DIM, mb: 1 }}>
        What agents may do in each connected system. Every connection starts at full authority; narrow the ones you want. Read only: they look, and any change becomes a proposal you approve on
        the task. A connection agents cannot use at all is off for them.
      </Typography>
      {live.map((c) => (
        <Box key={c.ConnectorId} data-tq-access-row={c.ConnectorId} sx={{ display: "flex", alignItems: "center", gap: 1.5, py: 1.1, borderBottom: `1px solid ${BORDER}`, flexWrap: "wrap" }}>
          <Box sx={{ flex: 1, minWidth: 180 }}>
            <Typography sx={{ color: INK, fontWeight: 600, fontSize: 13 }}>{c.Name || c.Type}</Typography>
          </Box>
          <Select size="small" value={accessOf(c)} disabled={busy === c.ConnectorId} onChange={(e) => save(c, accessSave(c, e.target.value))}
            inputProps={{ "aria-label": `What agents may do in ${c.Name || c.Type}` }} sx={{ minWidth: 170, fontSize: 12.5, bgcolor: "var(--tq-panel, #fff)" }}>
            {Object.entries(ACCESS).map(([k, label]) => <MenuItem key={k} value={k} sx={{ fontSize: 12.5 }}>{label}</MenuItem>)}
          </Select>
        </Box>
      ))}
      {rows && !live.length && <Typography variant="body2" sx={{ color: DIM }}>No connection is switched on yet — add one under Connections.</Typography>}
      {err && <Typography variant="body2" sx={{ color: "var(--tq-danger, #7a2f3c)", mt: 1 }}>{err}</Typography>}
    </Box>
  );
}
