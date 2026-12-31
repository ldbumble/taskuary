// EVERY SETUP STEP'S HEAD: its question, and one line under it - one size, one left edge, on the column every step shares (--tq-setup-w, assistantView.css).
// `room`: the line's own rows (two or three on a narrow window) are there whatever it says, so what stands under it never moves when a card opens and the line changes
import React from "react";
import { Box, Typography } from "@mui/material";
import { DIM, INK } from "./theme.jsx";

export default function StepHead({ title, line = "", bad = false, room = false, children = null }) {
  return (
    <Box data-tq-setup-head="" sx={{ display: "flex", flexDirection: "column", gap: 0.75 }}>
      {title && <Typography component="h2" sx={{ fontSize: 22, lineHeight: 1.3, fontWeight: 600, letterSpacing: -0.3, color: INK, m: 0 }}>{title}</Typography>}
      {(line || room) && <Typography role="status" data-tq-setup-line="" sx={{ fontSize: 14, lineHeight: "21px", minHeight: room ? { xs: 63, sm: 42, md: 21 } : 0, color: bad ? "var(--tq-danger, #9b2c2c)" : DIM }}>{line}</Typography>}
      {children}
    </Box>
  );
}
