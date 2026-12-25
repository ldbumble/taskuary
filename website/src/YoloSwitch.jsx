// RUN WITHOUT ASKING, ONE TASK (the owner, 2026-12-20: "on the new tab where you start a task it should have yolo mode but yes sending things,
// paying money need approval. so this is only for that task"): one pill, in New and on a task's head. On, every card the task raises is pressed
// for him as it stands (yolo.py); what sends to people or pays still waits for his press.
// ...and on a phone's task head (`slim`) it is one pill naming how the task runs now, both choices behind it: the two side by side took the whole
// line and pushed the title, the AI and the X off its edge (2026-12-25). Asking first is how every task runs, so that pill is as quiet as the head's
// others; the one that runs without asking is filled - the state worth seeing
import React, { useState } from "react";
import CheckIcon from "@mui/icons-material/Check";
import { Box, Button, Menu, MenuItem } from "@mui/material";
import { Toggle } from "./DebatePicker.jsx";
import { BORDER, FAINT, INK } from "./theme.jsx";

export const YOLO_TIP = "Run without asking: this task's approvals are pressed for you as they come up. Sending to people and paying still wait for your press.";
const ASKS_TIP = "Every approval waits for your press.";

export default function YoloSwitch({ on, onChange, busy = false, slim = false }) {
  const items = [
    { text: "Asks first", on: !on, press: () => on && onChange(false), title: ASKS_TIP },
    { text: "Runs without asking", on: !!on, press: () => !on && onChange(true), title: YOLO_TIP }];
  if (slim) return <CompactYoloSwitch on={on} items={items} busy={busy} />;
  return <span data-tq-yolo={on ? "on" : "off"} style={{ display: "inline-flex" }}><Toggle label="Approvals" busy={busy} testid="yolo" items={items} /></span>;
}

// Switching to the full controls unmounts the compact menu along with its anchor.
function CompactYoloSwitch({ on, items, busy }) {
  const [at, setAt] = useState(null);
  const now = items.find((i) => i.on);
  return <span data-tq-yolo={on ? "on" : "off"} style={{ display: "inline-flex", flexShrink: 0 }}>
    <Button type="button" disabled={busy} aria-haspopup="menu" aria-expanded={!!at} aria-label={`Approvals: ${now.text}`} title={now.title} onClick={(e) => setAt(e.currentTarget)}
      sx={{ ...(on ? { color: "var(--tq-panel, white)", bgcolor: INK, "&:hover": { bgcolor: INK } }
        : { color: INK, bgcolor: "transparent", boxShadow: `inset 0 0 0 1px ${BORDER}`, "&:hover": { bgcolor: "var(--tq-inset, #f4f1ec)" } }), textTransform: "none", fontSize: 11.5, fontWeight: 600, height: 24, minHeight: 24, minWidth: 0, py: 0, px: 1.1,
        borderRadius: 3, whiteSpace: "nowrap" }}>{on ? "Won't ask" : now.text}</Button>
    <Menu anchorEl={at} open={!!at} onClose={() => setAt(null)} slotProps={{ paper: { sx: { maxWidth: 300 } } }}>
      {items.map((i) => <MenuItem key={i.text} selected={i.on} onClick={() => { setAt(null); i.press(); }} sx={{ whiteSpace: "normal", alignItems: "flex-start", gap: 1 }}>
        <Box sx={{ flex: 1, minWidth: 0 }}><Box sx={{ fontWeight: 600 }}>{i.text}</Box><Box sx={{ color: FAINT, fontSize: 11.5, lineHeight: 1.45 }}>{i.title}</Box></Box>
        <CheckIcon sx={{ fontSize: 14, mt: 0.4, visibility: i.on ? "visible" : "hidden" }} /></MenuItem>)}
    </Menu></span>;
}
