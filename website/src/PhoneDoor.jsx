// THE WALK ON HIS PHONE IS ONE BUTTON, however many chats he set up (the owner, 2026-12-30: "it should be resume with whatsapp/teams option no
// unless it's too many buttons"): one chat is named on it, and several are asked for under it. The one already walking is resumed.
import React, { useState } from "react";
import { Menu, MenuItem } from "@mui/material";
import { ChannelIcon } from "./ui.jsx";
import { anyOf } from "./phoneDoor.js";

const Icon = ({ d }) => <ChannelIcon channel={d.channel.replace(/_bot$/, "")} sx={{ fontSize: 14 }} />;
export default function PhoneDoor({ doors = [], handoff = null, disabled = false, onGo }) {
  const [at, setAt] = useState(null), many = doors.length > 1, on = (d) => handoff?.channel === d.channel && handoff.chat === d.chat, live = doors.some(on);
  if (!doors.length) return null;
  const go = (d) => { setAt(null); onGo(d, on(d) ? "resume" : "desktop"); };
  return <><button type="button" className="tq-chip tq-chip-chat" data-tq-phone-door="" disabled={disabled} aria-haspopup={many ? "menu" : undefined}
    onClick={(e) => (many ? setAt(e.currentTarget) : go(doors[0]))} title={live ? "Send the saved card to your phone again" : "Start in your private chat. The desktop stays available."}>
    <Icon d={doors.find(on) || doors[0]} />{live ? "Resume on " : "Walk me through them in "}{anyOf(doors.map((d) => d.label))}</button>
  {many && <Menu open={!!at} anchorEl={at} onClose={() => setAt(null)}>{doors.map((d) => <MenuItem key={d.channel} dense data-tq-phone-pick={d.channel} sx={{ fontSize: 12.5, gap: 0.75 }} onClick={() => go(d)}>
    <Icon d={d} />{on(d) ? `Resume on ${d.label}` : d.label}</MenuItem>)}</Menu>}</>;
}
