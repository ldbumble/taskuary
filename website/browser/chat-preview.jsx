// Throwaway: one task's chat with every kind of line in it. ?v=A|B|C picks a look of the owner's box
import "../src/fonts.css"; import "../src/appTheme.css"; import "../src/generalWorkspace.css"; import "../src/assistantView.css"; import "../src/agentStepRows.css";
import React from "react"; import { createRoot } from "react-dom/client";
import { AppThemeProvider } from "../src/AppThemeProvider.jsx"; import { GeneralWorkspace } from "../src/GeneralWorkspace.jsx";
const q = new URLSearchParams(location.search), v = q.get("v") || "A", part = q.get("part") || "a", d = "2026-12-24 ";
const CSS = { A: "",
  B: `.tq-aui-chat .tq-aui-user:not([data-tq-auto-line]) .tq-aui-user-bubble, .tq-aui-chat .tq-aui-arrived-own { background: transparent; border: 1.5px solid var(--tq-edge-slate, #a9b7c2); }`,
  C: `.tq-aui-chat .tq-aui-user:not([data-tq-auto-line]) .tq-aui-user-bubble, .tq-aui-chat .tq-aui-arrived-own { border-color: var(--tq-border, #d5d0c7); box-shadow: 0 2px 8px #39352d0b; }
      .tq-aui-chat .tq-aui-arrived:not(.tq-aui-arrived-own), .tq-aui-chat [data-tq-auto-line] .tq-aui-user-bubble { background: transparent; border-color: var(--tq-border, #dfdbd3); }`,
  D: `.tq-aui-chat .tq-aui-user:not([data-tq-auto-line]) .tq-aui-user-bubble, .tq-aui-chat .tq-aui-arrived-own { background: transparent; border-color: var(--tq-secondary, #5f5a50); }` };
const from = (id, at, who, channel, words, x = {}) => ({ kind: "arrival", id, at: d + at, who, channel, own: false, files: 0, words, ...x });
const line = (id, at, text, x = {}) => ({ kind: "line", id, at: d + at, text, ...x });
const turn = (id, at, text) => ({ kind: "turn", id, started: Date.parse(`2026-12-24T${at}Z`) / 1000, at: d + at, state: "done", text: "", cards: [], speaker: "Claude Code / opus", steps: [{ id: id + "s", k: "said", text }] });
const A = [from("m:1", "09:20:00", "Paula Vance", "email", "Morning both. The February price is ready, and I can hold it until the 20th if you tell me by Friday.", { subject: "February price for the bakery order" }),
  line("l:1", "09:43:00", "What does Paula's price change for us?"),
  turn("t:1", "09:43:20", "It is 4% under January's, and it saves $310 on the usual order.\n\nPaula holds it until the 20th, so there is time to ask Gail about fridge space first."),
  from("m:2", "09:51:00", "Gail Moreno", "whatsapp", "Site 3 has room too"), from("m:3", "09:51:00", "Gail Moreno", "whatsapp", "But only until the 20th"),
  from("m:4", "09:55:00", "You", "whatsapp", "Thanks Gail, that helps.", { own: true }),
  line("l:2", "09:58:00", "Take the February price and tell Paula. Then add it to the calendar, with a reminder two days before the price changes, so nobody forgets to send the new order in time.", { files: ["Winter offers.xlsx"] })];
const B = [from("m:5", "10:02:00", "Ray Colton", "teams", "Can you send me the count for site 2?"), turn("t:2", "10:02:30", "I'll take the count from this morning's sheet."), from("w:1", "10:20:00", "Check-back", "checkback", "whether Paula confirmed the February price.", { head: "Check-back" }),
  line("l:3", "10:31:00", "Count the butter at each site and list what is short.", { auto: "Automated · Friday stock count" }), turn("t:3", "10:31:20", "Site 2 is short by 6 cases. The other two have enough for the week."),
  line("l:4", "10:40:00", "Order 6 cases."), line("l:5", "10:40:00", "From the usual place.")];
const pending = part === "b" ? [line("l:6", "10:41:00", "And ask Ray when the van is free", { mine: true })] : [];
const list = { items: part === "b" ? B : A, pending, State: {}, now: true };
document.head.append(Object.assign(document.createElement("style"), { textContent: `html,body,#root{height:100%}${CSS[v]}` }));
createRoot(document.getElementById("root")).render(<AppThemeProvider><div style={{ height: "100%", maxWidth: 860, margin: "0 auto" }}>
  <GeneralWorkspace chat task={{ TaskId: 7, Title: "February price", Status: "open" }} made={{ list, start: async () => {} }} /></div></AppThemeProvider>);
