// Throwaway: what says "at work", side by side.
import "../src/fonts.css"; import "../src/appTheme.css"; import "../src/generalWorkspace.css"; import "../src/assistantView.css"; import "../src/agentStepRows.css";
import React from "react"; import { createRoot } from "react-dom/client";
import { AppThemeProvider } from "../src/AppThemeProvider.jsx"; import { ActionChip, WorkLine } from "../src/ui.jsx";
const work = { tool: { name: "Edit", label: "Edit orders.py", at: Date.now() / 1000 }, now: "Edit orders.py", files: [], flags: [], last: "" };
const Row = ({ n, children }) => <div data-row={n} style={{ display: "flex", alignItems: "center", gap: 10, height: 34 }}>{children}</div>;
createRoot(document.getElementById("root")).render(<AppThemeProvider><div style={{ width: 360, padding: 20 }}>
  <Row n="step"><span className="tq-aui-tool-running" style={{ display: "inline-flex" }}><span className="tq-aui-tool-dot" data-p="step" /></span>Reading the order</Row>
  <Row n="line"><WorkLine work={work} who="Claude" /></Row>
  <Row n="chip"><ActionChip action="triaging" /></Row>
</div></AppThemeProvider>);
