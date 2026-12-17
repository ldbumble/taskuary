// Canvas tabs in display order. Only the first is also the rail entry point.
// NO ABOUT YOU HERE: it is the avatar in the top bar's corner (the owner, 2026-11-06: "about you should not be in menu on sidebar"),
// ProfileButton.jsx - its page is still the canvas's "about" area
export const SIDE_NAV = [
  { key: "new", label: "New", hint: "Start a task, a report or a routine" },
  { key: "reports", label: "Reports", go: "Reports", hint: "The reports you run, and a new one" },
  { key: "connections", label: "Connections", go: "Connections", hint: "What Taskuary reads and writes - mail, chat, code, finance" },
  { key: "hub", label: "Hub", go: "Hub", hint: "What the company knows, searched" },
  { key: "settings", label: "Settings", go: "Settings", hint: "How Taskuary works for you" },
];
