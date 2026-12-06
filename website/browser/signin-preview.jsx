// THE SIGN-IN CARD, ALONE ON A PAGE (browser/signin-rec.mjs): the setup step's own pieces - Sign in, then the real CliSignin on the pane it
// opened, its end checked - against the fixture's stand-in login. Not the app: a stage for watching one sign-in from press to signed in.
import "../src/fonts.css";
import "../src/appTheme.css";
import React, { useState } from "react";
import { createRoot } from "react-dom/client";
import { Box, Button, Typography } from "@mui/material";
import { AppThemeProvider } from "../src/AppThemeProvider.jsx";
import { CliSignin, useCliSetup } from "../src/cliSetup.jsx";

function Stage() {
  const { openSetup, opening, pane, setPane } = useCliSetup();
  const [done, setDone] = useState(false);
  return <Box sx={{ width: 760, p: 3, display: "flex", flexDirection: "column", gap: 1.5 }}>
    <Typography sx={{ fontWeight: 600, fontSize: 18 }}>Claude Code</Typography>
    {done ? <Typography data-tq-signed-in="">Signed in - checking it works…</Typography>
      : !pane?.sid ? <Box><Button variant="contained" disableElevation disabled={!!opening}
          onClick={() => openSetup({ setup: "claude", login: true })}>{opening ? "Opening…" : "Sign in to Claude Code"}</Button></Box>
      : <CliSignin pane={pane} onExit={() => { setPane(null); setDone(true); }} onCheck={() => {}} />}
  </Box>;
}
createRoot(document.getElementById("root")).render(<AppThemeProvider><Stage /></AppThemeProvider>);
