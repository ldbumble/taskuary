// CLEAR OLD ITEMS, AT THE FOOT OF THE RAIL'S FILTER (the owner, 2026-12-30: "remove anything older than x amoutn of days", then "maybe on filter
// button"). A filter only narrows what shows; this is what removes, so it stands apart, says what will go, and the press takes those very rows.
import React, { useEffect, useState } from "react";
import { Box, Button, Chip, Typography } from "@mui/material";
import api from "./api";
import { opError, runOperation } from "./taskOps.js";
import { BORDER, DIM, PANEL2 } from "./theme.jsx";
import { AGES, clearSays } from "./clearOld.js";

export default function ClearOld() {
  const [open, setOpen] = useState(false), [days, setDays] = useState(14), [old, setOld] = useState(null), [busy, setBusy] = useState(false), [said, setSaid] = useState("");
  useEffect(() => {
    if (!open) return undefined;
    let on = true; setOld(null);
    api.get(`/api/funnel/old?days=${days}`).then(({ data }) => on && setOld(data), (e) => on && setSaid(opError(e, "Could not count them - try again.")));
    return () => { on = false; };
  }, [open, days]);
  const n = old?.select.keys.length || 0;
  const clear = async () => {
    setBusy(true);
    try {
      const o = await runOperation(api, "pipe.close", 0, { select: old.select });
      setSaid(`✓ Cleared ${o.done}. Search still finds them.${o.stuck ? ` ${o.stuck} left alone: changed since the count, or could not go.` : ""}`); setOld(null);
    } catch (e) { setSaid(opError(e, "Nothing was cleared - try again.")); }
    setBusy(false);
  };
  return (
    <Box data-tq-clear-old="" sx={{ mt: 1, pt: 1, borderTop: `1px solid ${BORDER}` }}>
      {!open ? <Button size="small" onClick={() => setOpen(true)} sx={{ fontSize: 12, textTransform: "none", color: DIM }}>Clear old items…</Button> : <>
        <Typography sx={{ fontSize: 12, fontWeight: 600, mb: 0.75 }}>Clear everything older than</Typography>
        <Box sx={{ display: "flex", gap: 0.6, mb: 1 }}>
          {AGES.map(([d, l]) => <Chip key={d} size="small" label={l} disabled={busy} data-tq-age={d} aria-pressed={d === days} onClick={() => { setSaid(""); setDays(d); }}
            sx={{ height: 24, fontSize: 11, fontWeight: 600, bgcolor: d === days ? "var(--tq-inset, #e4e9ee)" : PANEL2, color: d === days ? "var(--tq-link, #41525f)" : DIM, border: `1px solid ${BORDER}` }} />)}
        </Box>
        <Typography role="status" sx={{ fontSize: 12, color: DIM, mb: 1, minHeight: 36 }}>{said || (old ? clearSays(old) : "Counting…")}</Typography>
        <Button size="small" variant="contained" disableElevation disabled={busy || !n} onClick={clear} sx={{ fontSize: 12, textTransform: "none" }}>
          {busy ? "Clearing…" : n ? `Clear ${n}` : "Clear"}</Button>
      </>}
    </Box>
  );
}
