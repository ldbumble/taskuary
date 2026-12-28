import React from "react";
import { Box, Button, Typography } from "@mui/material";
import { connectName, connectionWish, openBugReport } from "./bugReportOpen.js";
import { hint as btnHint, label as btnLabel } from "./buttons.js";
import { DIM } from "./theme.jsx";

// A SEARCH THAT MATCHES NO CARD, planned ones included (the owner, 2026-11-01): one button asks for one through the one report popup -
// the wish concierge.no_card files, drafted through the scrub, filed only by the owner's Submit on GitHub
const RequestConnection = ({ q, onDone }) => (
  <Button size="small" variant="outlined" data-tq-request-connection="" title={btnHint("report_bug", "connect")} onClick={() => { onDone?.(); openBugReport(connectionWish(q)); }}>
    {connectName(q) ? btnLabel("report_bug", "connect").replace("this connection", connectName(q)) : btnLabel("report_bug", "connect")}
  </Button>);

// ...AND NO CARD IS NOT NO WAY (the first-run walk, 2026-11-15: an office manager searched her billing system, read "Nothing matches", and was
// offered only a request on GitHub): an agent works in a system with no card through that system's own website, signed in with a sign-in she
// saves - the road that works today is said first, beside the request for a card
export const NO_CARD_LINE = (q) => `There is no card for ${connectName(q) || "it"} yet. An agent can still work in it through its own website: save its sign-in here, and Taskuary types it for the agent.`;
// `center`: under a page's own centered "Nothing matches" (ui.jsx Empty) it stands in the same middle
export const NoCard = ({ q, onSignins, onDone, center = false }) => (
  <Box data-tq-no-card="" sx={center ? { maxWidth: 620, mx: "auto", textAlign: "center" } : undefined}>
    <Typography variant="body2" sx={{ color: DIM, maxWidth: 620, mb: center ? 1.5 : 1 }}>{NO_CARD_LINE(q)}</Typography>
    <Box sx={{ display: "flex", gap: 1, flexWrap: "wrap", justifyContent: center ? "center" : undefined }}>
      <Button size="small" variant="contained" disableElevation data-tq-no-card-signin="" onClick={onSignins}>Add a sign-in</Button>
      <RequestConnection q={q} onDone={onDone} />
    </Box>
  </Box>);
