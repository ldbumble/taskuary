// DISK USED (Settings -> Sync & startup, the owner, 2026-12-11: "We can't have just never ending size of the data.."): the one line the daily
// cleanup left (retention.storage_line) - how big Taskuary's folders are, what went last and when, the keep-days and the cap. Read-only.
import React, { useEffect, useState } from "react";
import { Box, Typography } from "@mui/material";
import api from "./api";
import { FAINT, INK, card } from "./theme.jsx";

export default function DiskUsed() {
  const [d, setD] = useState(null);
  useEffect(() => { api.get("/api/storage").then((r) => setD(r.data)).catch(() => setD(false)); }, []);
  if (!d?.line && !d?.backup_warning) return null;
  return (
    <Box data-tq-disk-used="" sx={{ ...card, p: 2, mb: 1.5, bgcolor: "var(--tq-panel, #fff)" }}>
      {d.backup_warning && <Typography role="alert" color="error" variant="body2">{d.backup_warning}</Typography>}
      <Typography variant="caption" sx={{ color: FAINT, fontWeight: 600, display: "block", mb: 0.5 }}>DISK USED</Typography>
      <Typography sx={{ fontSize: 12.5, color: d.survey?.over ? "var(--tq-danger, #a33b3b)" : INK }}>{d.line}</Typography>
    </Box>
  );
}
