// Throwaway: the Tasks list's chip in every state
import "../src/fonts.css"; import "../src/appTheme.css";
import React from "react"; import { createRoot } from "react-dom/client";
import { AppThemeProvider } from "../src/AppThemeProvider.jsx"; import { StateChip } from "../src/ui.jsx"; import { STATE_META, LANE_META, KIND_META, taskStateMeta } from "../src/funnelPile.js";
const keys = [...new Set([...Object.keys(STATE_META), ...Object.keys(LANE_META), ...Object.keys(KIND_META)])].filter((k) => taskStateMeta(k));
createRoot(document.getElementById("root")).render(<AppThemeProvider><div style={{ padding: 20, background: "var(--tq-panel,#fffdfb)", minHeight: "100vh", boxSizing: "border-box", display: "flex", flexWrap: "wrap", gap: 10, alignContent: "flex-start" }}>
  {keys.map((k) => { const m = taskStateMeta(k); return <StateChip key={k} task={{ State: { key: k, word: m.word, mark: m.mark } }} />; })}</div></AppThemeProvider>);
