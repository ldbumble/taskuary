// What setup mode's rail shows (SetupSteps.jsx) and what its bottom row offers (FirstRun.jsx), from the first run's own state.
//
// THE SERVER SAYS THE STEPS (firstrun.rail): which are done, which can be opened yet, what a waiting one waits for, where setup opens
// and whether Finish is open. This page re-derived all of that from `step` - a second copy of the rule (2026-10-18). What stays here is
// the canvas's own: which of them the strip draws, and the one ON THE CANVAS marked - it marked the next step while he was back on the email.
const rowOf = (st, k) => st?.rail?.find((r) => r.key === k);
export const requiredDone = (st) => !!st?.ready;

// THREE STEPS, AND NOTHING ELSE IN THE STRIP (the owner, 2026-12-24, on the three-step start: the AI, one source, "Is this you?"): eight rows read as
// eight things to do when five of them were optional. The agent sandbox joins them only while it has to be set up here; the optional ones are on Setup
// complete (EXTRAS)
// ...and THE SANDBOX IS ONE OF THEM ONLY WHERE THERE IS A PRESS FOR IT (2026-12-31): one the installer set up, or one Taskuary is still looking at, is nothing
// to do. `kept`: it was his to do when setup opened, so done it stays, ticked - a step that went as it was finished redrew the strip on the last page
export const wallToDo = (st) => !!rowOf(st, "wall") && !doneOf(st, "wall") && (!("walled" in (st.wall || {})) || !!st.wall.press);
export const stepsOf = (st, shown = "", kept = false) => {
  const rows = (st?.rail || []).filter((r) => ORDER.includes(r.key) && (r.key !== "wall" || kept || shown === "wall" || wallToDo(st)));
  const at = shown || rows.find((r) => !r.done && r.open)?.key || "";
  return rows.map((r) => ({ ...r, label: NAMES[r.key] || r.label, current: r.key === at, disabled: !r.open }));
};
// what a step is called on the screen where the server's own name for it says nothing to a newcomer (sandboxsetup.STEP, which the rest of the app reads)
export const NAMES = { wall: "Keep your passwords safe" };

// ONE STEP ON THE CANVAS, BACK AND NEXT ALWAYS (the owner, 2026-10-15: "always have next/back button if possible and move to next
// step once one is complete"): setup's steps in order, then Setup complete (`done`), and off it what is optional - Developer mode, Connect GitHub and
// More connections, each a press there and Back returning to it.
// ...THE AGENT SANDBOX after his answers, where the server's rail draws it (a wall can be built here): no agent starts before it is up
export const ORDER = ["ai", "mail", "about", "wall"];
export const EXTRAS = ["dev", "github", "other"];
const inRail = (st, v) => !st?.rail || !!rowOf(st, v);
const due = (st, v) => inRail(st, v) && (v !== "wall" || !doneOf(st, "wall"));
export const nextOf = (v, st = null) => EXTRAS.includes(v) ? "done" : ORDER.slice(ORDER.indexOf(v) + 1).find((k) => (st ? due(st, k) : k !== "wall")) || "done";
// ...and BACK NEVER LANDS ON A LOCKED STEP (the 2026-10-19 UI walk): with the server's state it steps over what is not open yet
export const prevOf = (v, st = null) => {
  if (EXTRAS.includes(v) && requiredDone(st)) return "done";
  for (let i = (ORDER.includes(v) ? ORDER.indexOf(v) : ORDER.length) - 1; i > 0; i--) if (st ? due(st, ORDER[i]) && reachable(st, ORDER[i]) : ORDER[i] !== "wall") return ORDER[i];
  return ORDER[0];
};
// where a move to `v` lands: `v` when it is open, else the nearest open step before it - every road onto the canvas goes through it
export const landOn = (st, v) => (!st || (v === "done" ? requiredDone(st) : reachable(st, v)) ? v : prevOf(v, st));
export const frontierOf = (st) => (!st?.frontier ? "ai" : st.frontier === "other" ? "done" : st.frontier);
// REOPENED, it opens where the work is (the owner, 2026-10-16: the survey sat two Nexts past Your AI, unseen); with every step done,
// on Your AI - reopening is how the AI or the mailbox gets changed
export const openAt = (st, reopened = false) => {
  const f = frontierOf(st);
  return reopened && f === "done" ? "ai" : f;
};
export const doneOf = (st, v) => !!st && (rowOf(st, v)?.done ?? true);
// whether a step can be opened yet: the email after a working AI, his answers after the email; the AI and what is optional always
export const reachable = (st, v) => rowOf(st, v)?.open ?? true;
// [{id, disabled, why}] for the row: Back from any step but the first, and Next once the step is done - off Setup complete, where nothing has to be done, at
// once; on Setup complete Back alone, its way on being the page's own big button
export const navMoves = (st, view) => {
  if (!st || !view) return [];
  const back = view === ORDER[0] ? { id: "back", disabled: true, why: "This is the first step" } : { id: "back" };
  return view === "done" ? [back] : EXTRAS.includes(view) ? [back, { id: "next" }] : [back, { id: "next", disabled: !doneOf(st, view), why: rowOf(st, view)?.need || "" }];
};
// THE STEP'S CARD IS THE LIT MOVE (the owner, 2026-10-19: the Advisor lights the REAL control - the card itself - never a button of its
// own on the row): of the cards the shelf shows, one failing first (its fix is on it), then one already connected here, then - for the
// email only - the shelf's first. null once the step is done, or while a card is open or a pick is under way: that setup's own button
// is the move. THE AI IS THE PERSON'S CHOICE (the owner, 2026-10-20: "the advisor says claude is installed, set it up?? ... stop
// assuming that ... It should let them choose the AIs"): with nothing connected no AI card is lit - lighting the shelf's first was
// Taskuary picking a vendor for them.
export const cardOf = (st, view, cards, held = false) => {
  if (held || !["ai", "mail"].includes(view) || doneOf(st, view)) return null;
  const can = (cards || []).filter((c) => c.go);
  return can.find((c) => c.state === "failing") || can.find((c) => c.state === "on") || (view === "mail" ? can[0] : null) || null;
};
// the open setup's button to light: its filled one, else its outlined one - read off what is drawn, so the line names its own words
export const buttonOf = (buttons) => buttons.find((b) => b.filled) || buttons.find((b) => b.outlined) || null;
// SETUP OPENED AT A STEP, from anywhere (the owner, 2026-12-07: "Sandbox should be part of setup and nothing should work until setup no?"): a
// start that waits on the agent sandbox lights the move to that step. Setup opens on the canvas (TaskHubPage), or comes back from under what is
// over it (AssistantView), and FirstRun lands on the step asked - kept here until it has.
export const openSetup = (step = "") => { window.__tqSetupAsk = step; window.dispatchEvent(new CustomEvent("tq-open-setup", { detail: step })); };
export const takeSetupAsk = () => { const s = window.__tqSetupAsk || ""; window.__tqSetupAsk = ""; return s; };
