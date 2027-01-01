// WHAT AN AI CARD DOES, CHOSEN ON THE CARD (the owner, 2026-12-31: "at the end of you enable it, you also have like a place where you can link to... you have to be able to
// choose how the settings, if it affects something, right?"). A card switched on does nothing by itself: this row lists the jobs Settings hands out, who does each now, and one
// press gives this card the job. They are the same settings as that page's (aidefaults), written the same way - never a second place that keeps them.
import React, { useCallback, useEffect, useState } from "react";
import { Box, Button, CircularProgress, Typography } from "@mui/material";
import api from "./api";
import { BORDER, DIM, FAINT, INK } from "./theme.jsx";
import { DoneMark } from "./CardRows.jsx";
import { jobsFor } from "./cardJobs.js";
import { label as btn } from "./buttons.js";
import { place, placeName } from "./words.js";

const line = { display: "flex", alignItems: "center", gap: 1.5, minHeight: 52, py: 1, borderBottom: `1px solid ${BORDER}` };
// ...at the row itself where one row is meant (`job`; the owner, 2026-12-31: "for decision api providers ai have link to that setting.. same for regualr ai models")
export const MoreSettings = ({ to = "sorting", job = "", children }) => (
  <Typography sx={{ mt: 1.5, fontSize: 13, color: DIM }}>{children} <a data-tq-pick-it={job} href={`${place(to).href}${job ? `&key=${job}` : ""}`} style={{ color: "var(--tq-link, #41525f)", fontWeight: 600 }}>{placeName(to)}</a></Typography>
);

export function CardJobs({ conn, decides = false, reload }) {
  const [st, setSt] = useState(null), [err, setErr] = useState(""), [busy, setBusy] = useState("");
  const load = useCallback(async () => {
    try { setSt((await api.get("/api/ai/defaults")).data); setErr(""); } catch { setErr("Couldn't read which AI does what."); }
  }, []);
  useEffect(() => { load(); }, [load, conn.Active, conn.ConfigJson]);
  const give = async (slot) => {
    setBusy(slot); setErr("");
    try { await api.post("/api/ai/defaults", { slot, value: `connector:${conn.ConnectorId}` }); await load(); reload?.(); }
    catch (e) { setErr(e?.response?.data?.detail || "That didn't save. Try again."); }
    setBusy("");
  };
  if (!st) return err ? <Typography sx={{ fontSize: 13, color: DIM }}>{err} <Button size="small" onClick={load}>{btn("try_again")}</Button></Typography> : <CircularProgress size={16} />;
  const jobs = jobsFor(st, conn, decides);
  return (
    <Box data-tq-card-jobs="">
      {!conn.Active && <Typography sx={{ fontSize: 13, color: DIM, mb: 0.5 }}>Connect it first, then pick what it does.</Typography>}
      {jobs.map((j) => (
        <Box key={j.key} data-tq-job={j.key} data-mine={j.mine || undefined} sx={line}>
          <Box sx={{ flex: 1, minWidth: 0 }}>
            <Typography sx={{ color: INK, fontSize: 13.5, fontWeight: 600, lineHeight: "20px" }}>{j.label}</Typography>
            <Typography sx={{ color: FAINT, fontSize: 12.5, lineHeight: "18px" }} noWrap>{j.mine ? "This card does it" : j.now ? `${j.now} does it now` : "Nothing does it yet"}</Typography>
          </Box>
          {j.mine ? <DoneMark>On this</DoneMark>
            : <Button size="small" variant="outlined" disabled={!conn.Active || !!busy} aria-label={`Use ${conn.Name} for ${j.label}`} onClick={() => give(j.key)} sx={{ flexShrink: 0, minWidth: 74 }}>
              {busy === j.key ? <CircularProgress size={13} color="inherit" /> : "Use this"}</Button>}
        </Box>
      ))}
      {err && <Typography role="alert" sx={{ mt: 1, fontSize: 13, color: "var(--tq-danger, #8a3646)" }}>{err}</Typography>}
      <MoreSettings job={decides ? "judge_ai" : ""}>Its model and effort for each job are under</MoreSettings>
    </Box>
  );
}
