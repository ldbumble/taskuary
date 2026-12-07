// What setup mode's rail shows (SetupSteps.jsx) and what its bottom row offers (FirstRun.jsx), from the first run's own state.
//
// THE SERVER SAYS THE STEPS (firstrun.rail): which are done, which can be opened yet, what a waiting one waits for, where setup opens
// and whether Finish is open. This page re-derived all of that from `step` - a second copy of the rule (2026-10-18). What stays here is
// the canvas's own: the rail marks the step ON THE CANVAS - it marked About your work while the owner was back on the email step - and
// a step gone back to always has Continue.
const rowOf = (st, k) => st?.rail?.find((r) => r.key === k);
export const requiredDone = (st) => !!st?.ready;

export const stepsOf = (st, shown = "") => {
  if (!st?.rail) return [];
  const next = st.rail.find((r) => !r.done && !r.optional && r.open)?.key || (st.ready ? "finish" : "");
  const at = shown || next;
  // on Setup complete the move is its big Go to my day, not a Finish setup in the row (SetupDone)
  return st.rail.map((r) => ({ ...r, current: r.key === at, disabled: !r.open,
    ...(r.key === "finish" && st.ready && shown === "finish" ? { sub: "ready - Go to my day" } : {}) }));
};

// ONE STEP ON THE CANVAS, BACK AND NEXT ALWAYS (the owner, 2026-10-15: "always have next/back button if possible and move to next
// step once one is complete"): the setup's steps in order, where to open, whether a step is done, and the row's moves for one.
// ...Developer mode and Connect GitHub between About your work and More connections, both optional - and GitHub only when the server's
// rail draws it (Developer mode on): a step the rail leaves out is never landed on (the owner, 2026-11-02)
// ...and THE AGENT SANDBOX after About your work, where the server's rail draws it (a wall can be built here): no agent starts before it is up
export const ORDER = ["ai", "mail", "about", "wall", "dev", "github", "other"];
const inRail = (st, v) => !st?.rail || v === "other" || !!rowOf(st, v);
export const nextOf = (v, st = null) => ORDER.slice(ORDER.indexOf(v) + 1).find((k) => inRail(st, k)) || ORDER[ORDER.length - 1];
// ...and BACK NEVER LANDS ON A LOCKED STEP (the 2026-10-19 UI walk): Back from More connections opened About your work while the
// email was not in, and the Advisor talked about answers never given. With the server's state it steps over what is not open yet.
export const prevOf = (v, st = null) => {
  for (let i = ORDER.indexOf(v) - 1; i > 0; i--) if (inRail(st, ORDER[i]) && reachable(st, ORDER[i])) return ORDER[i];
  return ORDER[0];
};
// THE STEP YOU CLICK IS THE STEP YOU GET (the design walk, 2026-11-20): the rail's Finish row opened More connections. It opens Setup complete
// (`done`), and only once the server opens it
export const viewOf = (key) => (key === "finish" ? "done" : key);
// where a move to `v` lands: `v` when it is open, else the nearest open step before it - every road onto the canvas goes through it
export const landOn = (st, v) => (!st || reachable(st, v) ? v : prevOf(v, st));
export const frontierOf = (st) => st?.frontier || "ai";
// REOPENED, it opens where the work is (the owner, 2026-10-16: the survey sat two Nexts past Your AI, unseen); with every step done,
// on Your AI - reopening is how the AI or the mailbox gets changed
export const openAt = (st, reopened = false) => { const f = frontierOf(st); return reopened && f === "other" ? "ai" : f; };
// done enough to move on from: More connections is optional, so it always is - and so is every optional row (Developer mode, GitHub)
export const doneOf = (st, v) => !!st && (v === "other" || !!rowOf(st, v)?.optional || (rowOf(st, v)?.done ?? true));
// whether a step can be opened yet: the email after a working AI, About your work after the email; the AI and the optional
// connections always
export const reachable = (st, v) => rowOf(st, v)?.open ?? true;
// [{id, disabled, why}] for the row: Back from any step but the first; Next while there is a next; on the last, Walk and Finish
export const navMoves = (st, view, reopened = false) => {
  if (!st || !view) return [];
  // BACK, NEXT, ALL READY - THE WALK'S NAV AND NOTHING ELSE (the owner, 2026-11-03: "it should just be back, all ready, next in corner like
  // in actual app"): Back greys on the first step, All ready takes Next's place on the last, and a reopened setup's "Back to my day" on
  // every step is gone - the sidebar and All ready are the ways out
  const back = view === ORDER[0] ? { id: "back", disabled: true, why: "This is the first step" } : { id: "back" };
  if (view !== "other") return [back, { id: "next", disabled: !doneOf(st, view), why: rowOf(st, view)?.need || "" }];
  // ...ALL READY WAITS FOR THE THREE, reopened or not (the design walk, 2026-11-20): reopened over no main source it was lit, and its line said
  // "Nothing more is needed" while the top bar said "connect your main source" - what is left is the server's `todo`, said on both
  const ready = requiredDone(st);
  return [back, { id: "finish", disabled: !ready, why: ready ? "" : `Still to do: ${st.todo || "AI, your main source and About your work"}` }];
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
