// A SET RAISED IN ONE CALL IS ONE CARD WITH A TAB EACH (taskuary/cardqueue.py sets; the owner, 2026-11-26: the same post for X, Reddit and
// LinkedIn is one card with tabs - a routine change and a post are two cards, never tabs of one). `tabs`: [{key, name, done, no, front}], in
// the order they were raised.

// ...which tab it shows: THE ONE HE IS ON (the owner, 2026-11-26: "cards or anything generated on chat never go away"), until his press on it
// settles it (moveOn). `shown`: the key of the tab it shows - until it shows one, the card in front, else the first that waits, else the last
export const lineAt = (tabs, shown = null) => {
  const i = shown == null ? -1 : tabs.findIndex((t) => t.key === shown);
  if (i >= 0) return i;
  const f = tabs.findIndex((t) => t.front);
  if (f >= 0) return f;
  const w = tabs.findIndex((t) => !t.done);
  return w >= 0 ? w : Math.max(0, tabs.length - 1);
};
// ...kept by the card's own key for as long as the page is open: a card drawn anew (a reload of its turn) still shows the tab he was on
const SHOWN = new Map();
export const shownTab = (tabs, pick) => {
  const k = tabs[0]?.key;
  if (pick !== undefined) SHOWN.set(k, pick);
  else if (!SHOWN.has(k) || !tabs.some((t) => t.key === SHOWN.get(k))) SHOWN.set(k, tabs[lineAt(tabs)]?.key ?? null);
  return SHOWN.get(k);
};

// ...and the arrows beside "1 of 3" (the owner, 2026-11-26: "i should be able to click next if there are 3 in one card" - he pressed Dismiss on
// two cards to reach the third): the tab before or after the one shown, round the ends - the arrow keys' step too. The only way the card shown changes
export const lineStep = (tabs, at, d) => (tabs.length ? (at + d + tabs.length) % tabs.length : 0);

// ...AND ONCE HIS PRESS SETTLES THE TAB HE IS ON, THE CARD MOVES TO THE NEXT THAT WAITS (the owner's written OK, 2026-11-29: "How else would a bulk
// card work if it does not move to next tab?? ... if succeed it moves to next card"; his live app: he posted LinkedIn and saw nothing to press
// next): posted, failed or dismissed, the tab keeps its mark in the row and its result where it stands, one click away; the last one settled
// stays shown. `was`: the tabs as last drawn. -> the key to show now, or null to stay
export const moveOn = (was, tabs, shown) => {
  const before = (was || []).find((t) => t.key === shown), i = tabs.findIndex((t) => t.key === shown);
  if (!before || before.done || i < 0 || !tabs[i].done) return null;
  const next = [...tabs.slice(i + 1), ...tabs.slice(0, i)].find((t) => !t.done);
  return next ? next.key : null;
};
/* THE CARD IS AS TALL AS THE TAB IT SHOWS, AND WHAT HE USED STAYS WHERE IT IS (the owner, 2026-12-22: "i hate extra space"; "yes but test that is good
   in all cases"): it changes size only as another tab is shown - never by a press, a result or a redraw of the tab he is on. The view is then moved
   by however far the row he used went: the tab row for a tab he picks, the press row as his press moves the card on (`kept`: its top, before and
   after). Never so far that the card's top leaves the view - what is taller than the view is read from its start. -> how far to scroll */
export const lineShift = ({ before, after, card, view }) => Math.min(after - before, card - view);
// ...its Post then stands where the one he pressed stood: a second click meant for that one never posts this one (secondClick.js)
export const MOVE_AFTER = 900;     // ms his press's result shows on the tab he pressed before the next comes in
// ...COUNTED FROM HIS PRESS'S OWN ANSWER (walk 31, the owner's live shape: Post on LinkedIn, then ~4 s on the posted pane before X came in): the
// tabs are the chat's rows, which say a tab settled only once the chat is read again - the tab's card says it the moment its press answers
// (`settled`: key -> {failed}), and the card reads that over its rows until they say it too
export const withSettled = (tabs, settled) => (tabs || []).map((t) => (settled?.[t.key] && !t.done ? { ...t, done: true, ...(settled[t.key].failed ? { failed: true } : {}) } : t));
