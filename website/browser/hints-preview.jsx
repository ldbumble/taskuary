// Throwaway: hints, small notices and progress bars, before and after (`noticed` tells which)
import "../src/fonts.css"; import "../src/appTheme.css"; import "../src/assistantView.css";
import React from "react"; import { createRoot } from "react-dom/client"; import { Box, Button, IconButton, LinearProgress, SnackbarContent, Tooltip, Typography } from "@mui/material"; import CloseIcon from "@mui/icons-material/Close";
import { AppThemeProvider } from "../src/AppThemeProvider.jsx"; import * as theme from "../src/theme.jsx"; import StateGlyph from "../src/StateGlyph.jsx"; import { processBar } from "../src/BulkCard.jsx"; import { ClosingCover } from "../src/closeAgent.jsx"; import { DocMeter } from "../src/DocsView.jsx";
import { installTouchHints } from "../src/touchHint.js"; installTouchHints();
const N = theme.noticed, say = (k, w, i) => (N ? N(k, w, i) : w), link = N ? undefined : { color: "var(--tq-link, #55697a)", fontWeight: 600 };
const H = ({ children }) => <div style={{ font: "600 12px 'IBM Plex Sans'", margin: "18px 0 8px", color: "var(--tq-muted)" }}>{children}</div>;
const Card = (p) => <Box sx={{ p: 2, borderRadius: 2, background: "var(--tq-panel,#fffdfb)", border: "1px solid var(--tq-border)", display: "flex", flexDirection: "column", gap: 1.75, alignItems: "stretch" }} {...p} />;
const Row = (p) => <Box sx={{ display: "flex", gap: 1.5, alignItems: "center", flexWrap: "wrap" }} {...p} />;
const Note = (p) => <div><SnackbarContent {...p} /></div>;
const doc = (n) => "x".repeat(n);
createRoot(document.getElementById("root")).render(<AppThemeProvider><Box sx={{ p: { xs: 1.75, sm: 3 }, background: "var(--tq-canvas,#f6f4f1)", color: "var(--tq-text,#222)", minHeight: "100vh", boxSizing: "border-box", fontSize: 12.5, display: "grid", gap: 3, gridTemplateColumns: { xs: "minmax(0,1fr)", sm: "minmax(0,1fr) minmax(0,1fr)" }, alignItems: "start" }}>
  <div><H>Small notices</H><Card data-part="notices" sx={{ p: 2, borderRadius: 2, display: "flex", flexDirection: "column", gap: 1.5, alignItems: "flex-start", border: "1px solid var(--tq-border)" }}>
      <Note message={say("success", "Saved")} /><Note message={say("success", "Skill removed")} action={<Button size="small">Undo</Button>} />
      <Note message={say("error", "Not saved — The server could not write this just now. Try again in a moment.")} sx={N ? undefined : { borderLeft: "4px solid var(--tq-danger, #6b2733)" }} />
      <Note message={say("you", "TQ-0042 · needs your answer — Bus quote for the offsite", <StateGlyph mark="👋" size={16} />)} action={<Button size="small" sx={link}>Open</Button>} />
      <Note message={say("working", "Budget review at 3:30 PM - starts in 12 min", <StateGlyph mark="📅" size={16} />)} action={<><Button size="small" sx={link}>Prepare</Button><IconButton size="small" sx={{ color: N ? theme.FAINT : "inherit" }} aria-label="Dismiss"><CloseIcon {...(N ? { sx: { fontSize: 17 } } : { fontSize: "small" })} /></IconButton></>} /></Card>
    <H>Hints</H><Card data-part="hints"><Row><Button variant="outlined" id="plain" title="Sends it to the agent now">Send</Button><Tooltip title="Mark it done"><Button variant="outlined" id="tip">Tooltip</Button></Tooltip><button id="off" disabled title="Connect an inbox first">Not yet</button><button id="icon" title="Copy" style={{ width: 28, height: 28 }}>⧉</button></Row>
      <div id="row" title="Opens the whole task" style={{ padding: "10px 12px", border: "1px solid var(--tq-border)", borderRadius: 8, display: "flex" }}><span style={{ flex: 1 }}>A wide row with a button in it</span><Tooltip title="Remind me"><IconButton size="small" id="inner"><CloseIcon sx={{ fontSize: 17 }} /></IconButton></Tooltip></div>
      <span id="long" title={"The agent could not start: the folder C:\\Work\\Northwind\\ledger-portal is not a git repository, and the branch it was told to use does not exist there.\nOpen Settings to pick another folder."} style={{ alignSelf: "flex-start", borderBottom: "1px dotted" }}>A long one, over two lines</span></Card></div>
  <div><H>Progress bars</H><Card data-part="bars">
      <div data-bar="room">{processBar({ shown: false, value: 0, said: "0 of 3" })}</div><div data-bar="going">{processBar({ shown: true, value: 66, said: "2 of 3 sent" })}</div><div data-bar="unknown">{processBar({ shown: true, value: null, said: "Running the command" })}</div>
      <Box sx={{ display: "flex", alignItems: "center", gap: 0.9 }}><LinearProgress variant="determinate" value={50} sx={N ? { width: 68 } : { width: 68, height: 3, borderRadius: 2, bgcolor: theme.PANEL2, flexShrink: 0, "& .MuiLinearProgress-bar": { bgcolor: "#6f8a6e" } }} /><Typography noWrap sx={{ fontSize: 11, color: theme.FAINT }}>3 of 6 done</Typography></Box>
      <div><Typography sx={{ fontSize: 13.5, mb: 0.5 }}>Reading your mail, 120 of 300</Typography><LinearProgress variant="determinate" value={40} sx={N ? undefined : { height: 5, borderRadius: 99 }} /></div>
      <div><DocMeter text={doc(3000)} limit={{ chars: 8000 }} /><DocMeter text={doc(7400)} limit={{ chars: 8000 }} /><DocMeter text={doc(8600)} limit={{ chars: 8000 }} /></div>
      <Box sx={{ position: "relative", height: 130 }}><ClosingCover /></Box></Card></div>
</Box></AppThemeProvider>);
