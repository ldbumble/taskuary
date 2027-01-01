// THE ONE BUTTON THAT STARTS AND ENDS TALKING TO METACHAT (livevoice.js), in its box beside the mic, and the line over the box that says how the talk stands or why it ended
import React, { useCallback, useEffect, useRef, useState } from "react";
import { CircularProgress, IconButton, Tooltip, Typography } from "@mui/material";
import RecordVoiceOverIcon from "@mui/icons-material/RecordVoiceOver";
import StopCircleIcon from "@mui/icons-material/StopCircle";
import { hint, label } from "./buttons.js";
import { converse } from "./livevoice.js";
import { ACCENT, ALERT_INK, DIM } from "./theme.jsx";

const DEMO = import.meta.env?.VITE_DEMO === "1";          // ...a page with no server behind it has nobody to talk with
const SAYS = { opening: "Connecting…", listening: "Listening", hearing: "Listening", working: "Working on it", speaking: "Speaking" };

// `here`: his page is on the screen and the conversation is on it - a microphone never stays open behind another page
export function useTalk(here) {
  const [state, setState] = useState(""), [err, setErr] = useState(null), stop = useRef(null);
  const end = useCallback(() => stop.current?.(), []);
  const press = useCallback(() => { if (stop.current) return end(); setErr(null);
    try { stop.current = converse({ onState: setState, onEnd: (why) => { stop.current = null; setState(""); setErr(why); } }); } catch { setState(""); setErr({ line: "This browser cannot play or hear sound here. Open Taskuary in a current browser." }); } }, [end]);
  useEffect(() => { if (!here) end(); return end; }, [here, end]);
  return { on: !!state, state, err, press };
}
export const TalkButton = ({ talk, off }) => !DEMO && <Tooltip title={hint("talk", talk.on ? "on" : undefined)}><span>
  <IconButton size="small" aria-label={label("talk", talk.on ? "on" : undefined)} aria-pressed={talk.on} data-tq-talk={talk.state || "off"} disabled={off} onClick={talk.press} sx={{ color: talk.on ? ACCENT : DIM }}>
    {talk.state === "opening" ? <CircularProgress size={18} color="inherit" /> : talk.on ? <StopCircleIcon sx={{ fontSize: 20 }} /> : <RecordVoiceOverIcon sx={{ fontSize: 19 }} />}</IconButton></span></Tooltip>;
export const TalkLine = ({ talk }) => (talk.on ? <Typography role="status" data-tq-talk-line="" sx={{ fontSize: 12.5, color: DIM }}>{SAYS[talk.state]}</Typography>
  : talk.err ? <Typography role="alert" data-tq-talk-err="" sx={{ fontSize: 12.5, color: ALERT_INK }}>{talk.err.line}{" "}{talk.err.fix && <a href={talk.err.fix.href} style={{ color: "var(--tq-link, #41525f)", whiteSpace: "nowrap" }}>{talk.err.fix.label}</a>}</Typography> : null);
