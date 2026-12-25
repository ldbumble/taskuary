// Throwaway: the browser pane against a stand-in stream, and the heads and pickers whose gray changed.
import "../src/fonts.css"; import "../src/appTheme.css"; import "../src/generalWorkspace.css"; import "../src/assistantView.css"; import "../src/statusMark.css"; import "../src/diffView.css"; import "../src/agentStepRows.css";
import React, { useState } from "react";
import { createRoot } from "react-dom/client";
import { AppThemeProvider } from "../src/AppThemeProvider.jsx";
import BrowserPane from "../src/BrowserPane.jsx";
import { RemindPicker } from "../src/RemindMe.jsx";
const q = new URLSearchParams(location.search), empty = q.get("empty") === "1";
const pic = () => { const c = document.createElement("canvas"); c.width = 900; c.height = 440; const x = c.getContext("2d"); x.fillStyle = "#fff"; x.fillRect(0, 0, 900, 440); if (!empty) { x.fillStyle = "#23405c"; x.fillRect(0, 0, 900, 54); x.fillStyle = "#fff"; x.font = "600 20px sans-serif"; x.fillText("Tidewater Supply", 28, 34); x.fillStyle = "#222"; x.font = "600 26px sans-serif"; x.fillText("Order 2214", 28, 110); x.font = "16px sans-serif"; ["12 cases of paper cups", "Ships on Thursday", "Total $186.40"].forEach((t, i) => x.fillText(t, 28, 150 + i * 30)); } return c.toDataURL("image/jpeg", .9).split(",")[1]; };
const Real = window.WebSocket;
window.WebSocket = function (u, p) { if (!/browser/.test(String(u))) return new Real(u, p); const s = { readyState: 1, send() {}, close() {} }; setTimeout(() => { s.onopen?.(); const say = (m) => s.onmessage?.({ data: JSON.stringify(m) }); const url = empty ? "about:blank" : "https://orders.example.com/2214";
  say({ type: "tabs", tabs: [{ tabId: "t1", title: empty ? "" : "Order 2214", url, active: true }, { tabId: "t2", title: "Vendor list", url: "https://vendors.example.com/", active: false }] }); say({ type: "url", url }); say({ type: "frame", seq: 1, data: pic(), metadata: {} }); }, 60); return s; };
const Heads = () => <div className="tq-aui-chat tq-aui-agent-body" style={{ width: 620, padding: 24, display: "grid", gap: 14 }}>
  <div><div className="tq-aui-user-head">You · 9:14 AM</div><div>Please check the order with Tidewater.</div></div>
  <div><div className="tq-aui-arrived-head">Email from Priya Shah · 9:20 AM</div><div>The cups can ship on Thursday.</div></div>
  <div className="tq-fyi-line"><span style={{ flex: 1 }}>Invoice 2214 was paid</span><span className="at">Tue 4:10 PM</span></div>
  <div className="tq-item-msg-h" style={{ display: "flex" }}><b>Priya Shah</b><span className="at">Yesterday, 2:05 PM</span></div>
</div>;
function Stage() {
  const [at, setAt] = useState(null);
  if (q.get("heads")) return <><Heads /><button ref={(e) => e && !at && setAt(e)} style={{ marginLeft: 24, border: 0, background: "none", color: "transparent" }}>.</button>{at && <RemindPicker task={{ TaskId: "T1", Title: "Order 2214" }} anchor={at} onClose={() => {}} />}</>;
  return <div style={{ width: 900, height: 520, padding: 24, display: "flex" }}><BrowserPane sid="s1" taskId="T1" open onFold={() => {}} yourTurn={q.get("drive") === "1"} /></div>;
}
createRoot(document.getElementById("root")).render(<AppThemeProvider><Stage /></AppThemeProvider>);
