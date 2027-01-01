// CLEAR OLD ITEMS, AT THE FOOT OF THE RAIL'S FILTER (the owner, 2026-12-30: "remove anything older than x amoutn of days", then "maybe on filter
// button"). A filter only narrows what shows; this is what removes, so it stands apart, says what will go, and the press takes those very rows.
import React, { useEffect, useState } from "react";
import { Box, Button, MenuItem, TextField, Typography } from "@mui/material";
import api from "./api";
import { opError, runOperation } from "./taskOps.js";
import { BORDER, DIM } from "./theme.jsx";
import { UNITS, clearSays, hoursOf } from "./clearOld.js";

export default function ClearOld() {
  const [open, setOpen] = useState(false), [count, setCount] = useState("1"), [unit, setUnit] = useState("days"), [old, setOld] = useState(null), [busy, setBusy] = useState(false), [said, setSaid] = useState("");
  const hours = hoursOf(count, unit);
  useEffect(() => {
    setOld(null);
    if (!open || !hours) return undefined;
    let on = true;
    const id = setTimeout(() => api.get(`/api/funnel/old?hours=${hours}`).then(({ data }) => on && setOld(data), (e) => on && setSaid(opError(e, "Could not count them - try again."))), 250);   // "12" is one count, not a 1 and then a 12
    return () => { on = false; clearTimeout(id); };
  }, [open, hours]);
  const n = old?.select.keys.length || 0;
  const clear = async () => {
    setBusy(true);
    try {
      const o = await runOperation(api, "pipe.close", 0, { select: old.select });
      setSaid(o.said); setOld(null);
    } catch (e) { setSaid(opError(e, "Nothing was cleared - try again.")); }
    setBusy(false);
  };
  return (
    <Box data-tq-clear-old="" sx={{ mt: 1, pt: 1, borderTop: `1px solid ${BORDER}` }}>
      {!open ? <Button size="small" onClick={() => setOpen(true)} sx={{ fontSize: 12, textTransform: "none", color: DIM }}>Clear old items…</Button> : <>
        <Typography sx={{ fontSize: 12, fontWeight: 600, mb: 0.75 }}>Clear everything older than</Typography>
        <Box sx={{ display: "flex", gap: 0.75, mb: 1 }}>
          <TextField size="small" value={count} disabled={busy} onChange={(e) => { setSaid(""); setCount(e.target.value); }}
            inputProps={{ "aria-label": "How many", inputMode: "numeric", "data-tq-age": "", style: { fontSize: 12.5, padding: "5px 8px", width: 40 } }} />
          <TextField select size="small" value={unit} disabled={busy} onChange={(e) => { setSaid(""); setUnit(e.target.value); }}
            SelectProps={{ inputProps: { "aria-label": "Hours, days or weeks" } }} sx={{ minWidth: 92, "& .MuiSelect-select": { fontSize: 12.5, py: "5px" } }}>
            {UNITS.map(([u]) => <MenuItem key={u} value={u} sx={{ fontSize: 12.5 }}>{String(count).trim() === "1" ? u.slice(0, -1) : u}</MenuItem>)}</TextField>
        </Box>
        <Typography role="status" sx={{ fontSize: 12, color: DIM, mb: 1, minHeight: 36 }}>{said || (!hours ? "Type a number." : old ? clearSays(old) : "Counting…")}</Typography>
        <Button size="small" variant="contained" disableElevation disabled={busy || !n} onClick={clear} sx={{ fontSize: 12, textTransform: "none" }}>
          {busy ? "Clearing…" : n ? `Clear ${n}` : "Clear"}</Button>
      </>}
    </Box>
  );
}
