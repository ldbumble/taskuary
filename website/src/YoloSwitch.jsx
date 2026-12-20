// RUN WITHOUT ASKING, ONE TASK (the owner, 2026-12-20: "on the new tab where you start a task it should have yolo mode but yes sending things,
// paying money need approval. so this is only for that task"): one pill, in New and on a task's head. On, every card the task raises is pressed
// for him as it stands (yolo.py); what sends to people or pays still waits for his press.
import React from "react";
import { Button, Tooltip } from "@mui/material";
import BoltOutlinedIcon from "@mui/icons-material/BoltOutlined";
import { BORDER, INK } from "./theme.jsx";

export const YOLO_TIP = "Run without asking: this task's approvals are pressed for you as they come up. Sending to people and paying still wait for your press.";

export default function YoloSwitch({ on, onChange, busy = false }) {
  return <Tooltip title={on ? `${YOLO_TIP} Press to have it ask first again.` : YOLO_TIP}><span style={{ display: "inline-flex" }}>
    <Button size="small" variant="outlined" data-tq-yolo={on ? "on" : "off"} aria-pressed={!!on} disabled={busy} onClick={() => onChange(!on)}
      startIcon={<BoltOutlinedIcon sx={{ fontSize: 14 }} />}
      sx={{ fontSize: 11.5, fontWeight: 600, height: 26, minHeight: 26, py: 0, px: 1.25, borderRadius: 13, textTransform: "none", whiteSpace: "nowrap",
        color: on ? "var(--tq-panel, white)" : INK, bgcolor: on ? INK : "var(--tq-panel, #f4f1ec)", borderColor: on ? INK : BORDER, "& .MuiButton-startIcon": { mr: 0.5 },
        "&:hover": { bgcolor: on ? INK : "var(--tq-panel, #f4f1ec)", borderColor: on ? INK : "var(--tq-border, #d8cfbe)" } }}>
      {on ? "Runs without asking" : "Asks first"}
    </Button></span></Tooltip>;
}
