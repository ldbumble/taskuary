// Throwaway: every state's pill and every badge on a logo
import "../src/fonts.css"; import "../src/appTheme.css"; import "../src/assistantView.css";
import React from "react"; import { createRoot } from "react-dom/client";
import { AppThemeProvider } from "../src/AppThemeProvider.jsx"; import { StatusPill, StatusLogo } from "../src/StatusMark.jsx"; import { LANE_META, KIND_META, STATE_META } from "../src/funnelPile.js"; import { BADGE } from "../src/railStatus.js"; import { StateChip } from "../src/ui.jsx";
import EmailIcon from "@mui/icons-material/Email";
const all = [["lanes", LANE_META], ["states", STATE_META], ["kinds", KIND_META]], logo = <EmailIcon sx={{ fontSize: 16, color: "var(--tq-secondary,#5f5a50)" }} />;
createRoot(document.getElementById("root")).render(<AppThemeProvider><div style={{ padding: 20, background: "var(--tq-panel,#fffdfb)", color: "var(--tq-text,#222)", minHeight: "100vh", boxSizing: "border-box" }}>
  {all.map(([n, m]) => <div key={n} style={{ marginBottom: 18 }}><div style={{ font: "600 12px sans-serif", marginBottom: 8 }}>{n}</div><div style={{ display: "flex", flexWrap: "wrap", gap: 10 }}>
    {Object.entries(m).map(([k, x]) => <StatusPill key={k} status={{ key: k, mark: x.mark, word: x.word, role: x.role, hint: x.hint, spins: x.mark === "spinner" || k === "working" }} logo={logo} />)}</div></div>)}
  <div style={{ display: "flex", gap: 28, alignItems: "center" }}>{[["blocked", "👋", "wave"], ["approve", "🏁", null], ["working", "", "ring"], ["done", "", null]].map(([k, b, a]) => <StatusLogo key={k} status={{ key: k, badge: b, anim: a, spins: k === "working", word: k }}>{logo}</StatusLogo>)}</div>
</div></AppThemeProvider>);
