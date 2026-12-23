// BEHIND AT THE START: a small box that offers the update once (appQuit.askOf), its press the one Settings -> Updates has
import React, { useEffect, useState } from "react";
import { Alert, Box, Button, CircularProgress, Dialog, DialogActions, DialogContent, DialogTitle, Typography } from "@mui/material";
import api from "./api";
import { askOf } from "./appQuit.js";
import { label } from "./buttons.js";
import { useUpdate } from "./useUpdate.js";
import { DIM } from "./theme.jsx";

const KEY = "taskuary_update_later";
const later = () => { try { return localStorage.getItem(KEY) || ""; } catch { return ""; } };

export default function UpdatePopup() {
  const { info, busy, err, note, apply } = useUpdate(), [started, setStarted] = useState(""), [away, setAway] = useState(later);
  useEffect(() => { api.get("/api/version").then(({ data }) => setStarted(data?.started || "")).catch(() => {}); }, []);
  const ask = askOf(info, started), going = busy === "apply" || busy === "restarting";
  const close = () => { if (going) return; try { localStorage.setItem(KEY, ask); } catch { /* private window: away till the reload */ } setAway(ask); };
  if (!ask) return null;
  return (
    <Dialog open={going || away !== ask} onClose={close} maxWidth="xs" fullWidth data-tq-update-ask="">
      <DialogTitle sx={{ fontSize: 17, fontWeight: 600, pb: 0.5 }}>A new version of Taskuary is out</DialogTitle>
      <DialogContent>
        <Typography sx={{ fontSize: 13.5, color: DIM, lineHeight: 1.6 }}>
          You have v{info.current}. The latest is v{info.latest}. Taskuary closes and reopens by itself, and your settings and tasks stay as they are.
          Agents that are working stop, and their tasks stay open.
        </Typography>
        {!!info.notes && <Box component="a" href={info.notes} target="_blank" rel="noopener" sx={{ display: "inline-block", mt: 1, fontSize: 12.5, color: "var(--tq-link, #55697a)" }}>What changed</Box>}
        {!!info.failed && !going && !err && <Alert severity="warning" sx={{ mt: 1.25, fontSize: 12.5 }}>{info.failed}</Alert>}
        {!!note && !err && <Alert severity="info" sx={{ mt: 1.25, fontSize: 12.5 }}>{note}</Alert>}
        {!!err && <Alert severity="error" sx={{ mt: 1.25, fontSize: 12.5 }}>{err}</Alert>}
      </DialogContent>
      <DialogActions sx={{ px: 3, pb: 2 }}>
        <Button size="small" onClick={close} disabled={going} data-tq-press="later">Later</Button>
        <Button size="small" variant="contained" disableElevation onClick={apply} disabled={going} data-tq-press="update"
          startIcon={going ? <CircularProgress size={12} sx={{ color: "#fff" }} /> : null}>
          {busy === "restarting" ? "Reopening…" : busy === "apply" ? "Updating…" : err ? label("try_again") : "Update now"}</Button>
      </DialogActions>
    </Dialog>
  );
}
