import React, { useEffect, useState } from "react";
import { IconButton } from "@mui/material";
import CloseIcon from "@mui/icons-material/Close";
import { elapsedText } from "./agentWork.js";
import { dayLabel, fmtTime12 } from "./dates.js";

// A chat's time: its day where it is not today, and the time
export const when = (at) => {
  if (at instanceof Date) { const y = at.getFullYear(), p = (n) => String(n).padStart(2, "0");
    at = `${y}-${p(at.getMonth() + 1)}-${p(at.getDate())} ${p(at.getHours())}:${p(at.getMinutes())}:${p(at.getSeconds())}`; }
  const d = dayLabel(at); return [d && d !== "Today" ? d : "", fmtTime12(at)].filter(Boolean).join(" ");
};

// THE TURN'S HEAD, FROM THE PRESS: its time and how long it has run, counting - the same element before the agent's first word and after it
// ...its x taking no height of the line (an eval's frames, 2026-12-06: as a pressed card's turn went back to work its head grew 2 px, and the
// card under it moved down by that)
// ...and the ONE way to stop an agent mid-run, on the turn it stops (the owner, 2026-11-10: "we should have x button for agent to stop in middle
// of the work"): the chat's own stop road (onStop), nothing else
export const StopCtx = React.createContext(null);
// ...`start` null (a turn the list gave no start - the server always sends one; this is the defensive road): no time is claimed. The moment it
// was drawn read as the turn's start, and the count began again at 0s on every render, and again on every return to the task
// ...the start a turn of the list gives its clock (ms), or null - a row it went on in counts from the turn's own start (`began`: turnend.go_on_)
export const turnStart = (t) => ((t?.began || t?.started) ? (t.began || t.started) * 1000 : null);
// `at`: the time its head says, set once (GeneralWorkspace turnAt) - the count is from `start`, its clock
// ...and NEVER "working" (the owner, 2026-12-10: "this should not have thinking on bottom and on top? it's a freaking chat"): that the turn works
// is said once, by its working row at its foot (ConvTurn `dots`); its head says when it began and how long it has run, as it does once done
// ...and HIS STOP SAYS SO AT ONCE (the owner, 2026-12-14: "all buttons instant"): the x drew nothing until the turn ended a beat or a minute
// later, and invited a second press. Pressed, it reads Stopping… where it stood, until the turn it stops is over and its head goes
// ...and it stands on a turn HELD AT A CARD too (the owner's live task, 2026-12-31): that turn is on, and its head lost the x with the clock - a
// press that got stuck left him no way out but closing the task. Same place, same road
export const StopRun = () => {
  const stop = React.useContext(StopCtx), [stopping, setStopping] = useState(false);
  return !stop ? null : stopping ? <span data-tq-stopping="" style={{ marginLeft: 6, fontStyle: "italic" }}>· Stopping…</span>
    : <IconButton size="small" data-tq-stop-run="" aria-label="Stop the agent" title="Stops this turn - the chat stays, and what you type next carries on"
      onClick={() => { setStopping(true); stop(); }} sx={{ ml: 0.5, p: 0.25, my: "-6px", verticalAlign: "-3px" }}><CloseIcon sx={{ fontSize: 13 }} /></IconButton>;
};
// ...AND IN THE BOX, in Send's own place while the agent works and nothing is typed (the owner, 2027-01-01: "should we add on on the prompt box?"): the x on the
// turn's head scrolls away with it. Typed, it is Send again, so nothing in the box moves. A double press of Send never lands on it
export const StopBox = () => {
  const stop = React.useContext(StopCtx), [stopping, setStopping] = useState(false);
  return <button type="button" className="tq-aui-send" data-tq-stop-box="" aria-label={stopping ? "Stopping" : "Stop the agent"} disabled={!stop || stopping}
    title={stopping ? "Stopping…" : "Stop the agent - the chat stays, and what you type next carries on"} onClick={(e) => { if (e.detail > 1) return; setStopping(true); stop(); }}>
    <span aria-hidden style={{ width: 12, height: 12, borderRadius: 2, background: "currentColor" }} /></button>;
};
export const RunClock = ({ start, at = null }) => {
  const [now, setNow] = useState(() => Date.now());
  useEffect(() => { const t = setInterval(() => setNow(Date.now()), 1000); return () => clearInterval(t); }, []);
  return <span data-tq-ran="" data-tq-run-clock="">
    {start == null ? null : `${when(at || new Date(start))} · ${elapsedText(Math.max(0, now - start))}`}
    <StopRun /></span>;
};
