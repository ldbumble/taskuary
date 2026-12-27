// APPROVE THIS WRITE ON SETUP (the owner, 2026-11-25): a routine's or report's step that writes to a connected system says so where it is set
// up, with its own approval. Its press is the run card's "Always approve this step" (flow.grant, the same standing yes), so the scheduled runs
// write without a card; Take back is Settings' own Remove (/api/trusted/remove). It is the step AS SAVED that is approved: one changed here
// says so, and its saved change waits for a press again.
import React, { useEffect, useMemo, useState } from "react";
import { Box, Button, Typography } from "@mui/material";
import api from "./api";
import { ALERT_INK, BORDER, DIM, FAINT, INK, PANEL2 } from "./theme.jsx";

// the same step, by its content: key order and its name aside (flow.step_key leaves the label out too)
const stable = ({ label, ...step }) => JSON.stringify(step, (_, value) =>
  value && typeof value === "object" && !Array.isArray(value)
    ? Object.fromEntries(Object.keys(value).sort().map((key) => [key, value[key]])) : value);
export const sameStep = (a, b) => stable(a) === stable(b);

// {step id: {step, key, what, approved}} - the saved routine's or report's writes, read again whenever what is saved changes
export function useWrites(sid, saved) {
  const [result, setResult] = useState(null);
  // Keep requests local to the saved version, including reloads from a late press.
  const scope = useMemo(() => ({ sid, saved, latest: 0 }), [sid, saved]);
  const load = async () => {
    if (!scope.sid || !scope.active) return;
    const request = ++scope.latest;
    let writes;
    try {
      const { data } = await api.get(`/api/sources/${scope.sid}/writes`);
      writes = Object.fromEntries((data?.data || []).map((w) => [w.step, w]));
    } catch { writes = {}; }
    if (scope.active && request === scope.latest) setResult({ scope, writes });
  };
  useEffect(() => {
    scope.active = true;
    load();
    return () => { scope.active = false; };
  }, [scope]);   // eslint-disable-line react-hooks/exhaustive-deps
  return [result?.scope === scope ? result.writes : {}, load];
}

export default function ApproveWrite({ sid, w, changed = false, onChanged }) {
  const [busy, setBusy] = useState(false), [err, setErr] = useState("");
  if (!sid || !w) return null;
  const press = async (fn) => {
    setBusy(true); setErr("");
    try { await fn(); await onChanged?.(); }
    catch (e) { setErr(e?.response?.data?.detail || "That did not go through - try again."); }
    finally { setBusy(false); }
  };
  const approve = () => press(() => api.post(`/api/sources/${sid}/always`, { step: w.step, key: w.key }));
  const takeBack = () => press(() => api.post("/api/trusted/remove", { kind: "routine_write", key: { source_id: String(sid), key: w.key } }));
  const on = w.approved && !changed;
  if (w.review_each_run && !changed) return (
    <Typography variant="caption" sx={{ color: DIM }}>This step needs your approval on each run. It will {w.what}.</Typography>
  );
  return (
    <Box data-tq-approve-write={on ? "approved" : changed ? "changed" : "waits"} onClick={(e) => e.stopPropagation()}
      sx={{ border: `1px solid ${BORDER}`, borderRadius: 1.5, bgcolor: PANEL2, px: 1.25, py: 0.9, display: "flex", alignItems: "center", gap: 1, flexWrap: "wrap" }}>
      <Box sx={{ flex: 1, minWidth: 180 }}>
        <Typography sx={{ fontSize: 12.5, color: INK, fontWeight: 600 }}>{on ? `Approved: ${w.what}` : `This step will ${w.what}`}</Typography>
        <Typography variant="caption" sx={{ color: FAINT, display: "block" }}>
          {changed ? "Changed since it was saved - save it, and its write waits for your press until you approve it again."
            : w.type === "press" ? "Its runs click it, and the card says the routine allows it. Change the routine and it asks again."
            : on ? "Its scheduled runs write without asking. Change the step and it asks again."
            : "Each run waits for your press on this write - approve it here and the scheduled runs write without a card."}</Typography>
        {err && <Typography variant="caption" role="alert" sx={{ color: ALERT_INK, display: "block" }}>{err}</Typography>}
      </Box>
      {!changed && (on
        ? <Button size="small" variant="outlined" disabled={busy} onClick={takeBack} sx={{ color: DIM, borderColor: BORDER }}>{busy ? "Taking back…" : "Take back"}</Button>
        : <Button size="small" variant="outlined" disabled={busy} onClick={approve}>{busy ? "Approving…" : "Approve this write"}</Button>)}
    </Box>
  );
}
