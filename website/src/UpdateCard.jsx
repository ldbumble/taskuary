// Settings → Updates: which build is running, which is the latest release, and one button that
// fetches it, swaps it in and comes back - with every connection and setting intact, because all
// of that lives in the data folder and never beside the program (update.py explains the roads).
import React, { useEffect, useState } from "react";
import { Alert, Box, Button, CircularProgress, Typography } from "@mui/material";
import SystemUpdateAltIcon from "@mui/icons-material/SystemUpdateAlt";
import { canUpdate, howLine } from "./appQuit.js";
import { useUpdate } from "./useUpdate.js";
import { BORDER, DIM, FAINT, INK, mono } from "./theme.jsx";

// `asked`: the Assistant brought this page up for its button ("update the app", "is there an update") - it is lit, outlined the way an
// asked knob row is, until the owner presses it. The Assistant never presses it (assistant-is-a-router, 2026-10-25)
export default function UpdateCard({ asked = false, at = 0 }) {
  const { info, busy, err, note, check, apply } = useUpdate();
  const [lit, setLit] = useState(asked);
  useEffect(() => { setLit(asked); }, [asked, at]);
  const how = info?.how || "exe";
  const canApply = canUpdate(info);
  // A FAILED CHECK IS NOT "UP TO DATE". With nothing to compare against, the button used to read as
  // a clean bill of health while the warning under it said the opposite.
  const unknown = !info?.latest && !!(err || info?.error);
  // no width of its own: every settings page is as wide as the shell's column (2026-09-18)
  return (
    <Box>
      <Typography variant="body2" sx={{ color: DIM, mb: 1.5, lineHeight: 1.6 }}>
        Everything you have set up — connections, tokens, the database, your documents and skills — lives in
        the data folder, never beside the program. An update only swaps the program, so all of it is exactly
        where you left it when the new build opens.
      </Typography>
      <Box sx={{ p: 1.75, border: `1px solid ${BORDER}`, borderRadius: 2, bgcolor: "var(--tq-panel, #fff)" }}>
        <Box sx={{ display: "flex", alignItems: "center", gap: 1.5, flexWrap: "wrap" }}>
          <SystemUpdateAltIcon sx={{ fontSize: 22, color: "var(--tq-link, #55697a)" }} />
          <Box sx={{ flex: 1, minWidth: 220 }}>
            <Typography sx={{ fontWeight: 600, color: INK, fontSize: 13.5 }}>
              Running <Box component="span" sx={{ ...mono }}>v{info?.current || "…"}</Box>
              {info?.latest && (
                <Box component="span" sx={{ color: info.newer ? "var(--tq-danger, #6b2733)" : "var(--tq-success, #47654a)", fontWeight: 600, ml: 1, fontSize: 12.5 }}>
                  {info.newer ? `· v${info.latest} is out` : "· this is the latest"}
                </Box>
              )}
            </Typography>
            {!!howLine(how) && <Typography variant="caption" sx={{ color: FAINT, display: "block", mt: 0.25 }}>{howLine(how)}</Typography>}
          </Box>
          <Button size="small" variant="outlined" disabled={!!busy} onClick={() => check(true)}
            startIcon={busy === "check" ? <CircularProgress size={12} /> : null}>Check now</Button>
          {/* data-tq-knob: the Assistant's "update taskuary" lights this one (#settings=updates&key=update, SettingsView's knob) */}
          {/* ...and a check that did not get through draws none: a greyed Couldn't check beside Check now said what the warning under
              it says (the setup sweep, 2026-10-28) */}
          {!(unknown && !busy) && <Button size="small" variant="contained" disableElevation disabled={!canApply || !!busy} onClick={() => { setLit(false); apply(); }} data-tq-knob="update"
            {...(lit && canApply && !busy ? { "data-tq-asked": "" } : {})}
            sx={lit && canApply && !busy ? { outline: "2px solid var(--tq-success, #6f8a6e)", outlineOffset: 3 } : undefined}
            startIcon={["apply", "restarting"].includes(busy) ? <CircularProgress size={12} sx={{ color: "#fff" }} /> : null}
            title={how === "source" ? "a source checkout updates with git pull" : info?.newer ? `install v${info.latest} and reopen - agents and routine runs stop, their tasks stay open`
              : "nothing newer to install"}>
            {busy === "restarting" ? "Reopening…" : busy === "apply" ? "Updating…" : info?.newer ? `Update to v${info.latest}`
              : info && !unknown ? "Up to date" : "Checking…"}
          </Button>}
        </Box>
        {info?.notes && info.newer && (
          <Typography variant="caption" sx={{ display: "block", mt: 1, color: FAINT }}>
            What changed:{" "}
            <Box component="a" href={info.notes} target="_blank" rel="noopener" sx={{ color: "var(--tq-link, #55697a)" }}>release notes</Box>
          </Typography>
        )}
        {/* the last Update reopened the old version (update.last_failure): said here, with the button still lit to try again */}
        {info?.failed && info.newer && !busy && <Alert severity="warning" sx={{ mt: 1.25, fontSize: 12.5 }}>{info.failed}</Alert>}
        {note && <Alert severity="info" sx={{ mt: 1.25, fontSize: 12.5 }}>{note}</Alert>}
        {(err || info?.error) && <Alert severity={err ? "error" : "warning"} sx={{ mt: 1.25, fontSize: 12.5 }}>{err || info.error}</Alert>}
      </Box>
      <Typography variant="caption" sx={{ color: FAINT, display: "block", mt: 1.25, lineHeight: 1.6 }}>
        Releases come from the project's GitHub page; the desktop build is the same file you would download there.
        Update stops agents and routine runs the way Quit does, then swaps the program. Their tasks stay open, and a card waiting for you is still there when it reopens.
      </Typography>
    </Box>
  );
}
