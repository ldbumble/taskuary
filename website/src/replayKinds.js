// EVERYTHING A REPLAY CAN SAY ABOUT A STEP (replayFacts.js, replayFilm.js): its kind, by one of these names, with these words. A step the
// film draws is one of this list or it is `tool` - so no word of a task, a file, a person or a system has a way onto the screen.
export const ICONS = {
  mail: "M3.5 6.5h17v11h-17z M3.5 7l8.5 6.5L20.5 7",
  chat: "M4 5.5h16v10.5H11l-4.5 3.5V16H4z",
  you: "M12 11.5a3.6 3.6 0 1 0 0-7.2 3.6 3.6 0 0 0 0 7.2z M5 19.5c.6-3.6 3.4-5.5 7-5.5s6.4 1.9 7 5.5",
  clock: "M12 20a8 8 0 1 0 0-16 8 8 0 0 0 0 16z M12 7.5V12l3 2",
  file: "M6.5 3.5h7l4 4v13h-11z M13.5 3.5v4h4 M9 12.5h6 M9 16h6",
  search: "M10.5 17a6.5 6.5 0 1 0 0-13 6.5 6.5 0 0 0 0 13z M15.3 15.3 20 20",
  globe: "M12 20.5a8.5 8.5 0 1 0 0-17 8.5 8.5 0 0 0 0 17z M3.5 12h17 M12 3.5c5 5 5 12 0 17 M12 3.5c-5 5-5 12 0 17",
  data: "M4.5 6.5c0-3.7 15-3.7 15 0s-15 3.7-15 0z M4.5 6.5v11c0 3.7 15 3.7 15 0v-11 M4.5 12c0 3.7 15 3.7 15 0",
  pen: "M4.5 19.5l1-4.5L16 4.5l3.5 3.5L9 18.5z M13.5 7l3.5 3.5",
  run: "M5 7l5 5-5 5 M12.5 17.5H19",
  chart: "M4.5 19.5h15 M7.5 16v-4 M12 16V6 M16.5 16V9",
  list: "M4 7l1.5 1.5L8 5.5 M11.5 7H20 M4 13l1.5 1.5L8 11.5 M11.5 13H20 M11.5 19H20 M5 19h1.5",
  two: "M9 11a3 3 0 1 0 0-6 3 3 0 0 0 0 6z M3.5 18.5c.4-3 2.5-4.5 5.5-4.5s5.1 1.5 5.5 4.5 M15.5 5.300a3 3 0 0 1 0 5.5 M17.5 14.300c1.8.7 2.8 2.1 3 4.2",
  ask: "M4 4.5h16v12h-9l-4.5 3.5v-3.5H4z M10.2 8.8c.2-2.3 3.8-2 3.6.1-.2 1.2-1.8 1.3-1.8 2.3 M12 13.6v.05",
  send: "M20.5 3.5 10 14 M20.5 3.5 14 20.5 10 14 3.5 10z",
  tool: "M13 3 5 13.5h6L10.5 21 19 10.5h-6z",
  check: "M5 12.5l4.5 4.5L19 7.5",
};
const K = (did, icon, body, light, dark) => ({ did, icon, body, light, dark });
export const STEP = {
  // what started it
  mail: K("Read an email", "mail", "read", "#5b82a6", "#6f9dc4"), inmail: K("An email came in", "mail", "read", "#5b82a6", "#6f9dc4"), inchat: K("A message came in", "chat", "read", "#4f9391", "#4fa39f"),
  you: K("You asked", "you", "read", "#5b82a6", "#6f9dc4"), routine: K("A routine started", "clock", "read", "#b08a45", "#c9993f"),
  // what the agent did
  read: K("Read a file", "file", "read", "#6f7fb0", "#8493d0"), search: K("Searched", "search", "search", "#b08a45", "#c9993f"), web: K("Read a web page", "globe", "web", "#4f9391", "#4fa39f"),
  data: K("Looked up data", "data", "search", "#8a73ad", "#a288d2"), edit: K("Changed a file", "pen", "edit", "#5c8f68", "#62a877"), run: K("Ran a command", "run", "run", "#5f6d7a", "#7488a0"),
  make: K("Made something to show", "chart", "make", "#c0705a", "#d5806a"), plan: K("Worked out a plan", "list", "plan", "#8a73ad", "#a288d2"), helper: K("Brought in a helper", "two", "plan", "#6f7fb0", "#8493d0"),
  answer: K("Wrote the answer", "chat", "write", "#5c8f68", "#62a877"), wrote: K("Wrote a reply", "chat", "write", "#5c8f68", "#62a877"), ask: K("Asked you", "ask", "press", "#b85c6c", "#d0697c"), press: K("You said yes", "send", "press", "#4f9a62", "#58b276"), tool: K("Used a tool", "tool", "plan", "#7a7468", "#8f8878"),
};
