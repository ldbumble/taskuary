// WHAT A PRESS DID, ON WHAT WAS PRESSED (the owner, 2026-11-23, walk 11 F6: "Not for me" and "Send and close" left the screen at once with
// nothing saying what the press did): every press that moves the walk on - Mark done, Close with a note, Remind me with a day, Not for me,
// Watch it, Send and close - shows its result on its own button AS THE WALK MOVES, never before it: the word once stood for 900 ms and only
// then did the press ask (the owner, 2026-12-10: "hitting done should be instant as well, basically like hitting next.."). The words are one
// function's (pressWord), wherever the result is drawn; the button that draws it is one component (PressLabel). Never a chat line.
import React, { useSyncExternalStore } from "react";

const WORDS = { done: "Done", "close-note": "Done · note kept", nat: "Not for you - filed", watch: "Watching", send_close: "Sent · closed" };
// a draft's own verbs are `<rid>:send_close`: the last part says the act
export const pressWord = (verb, x = {}) => { const k = String(verb || "").split(":").pop();
  return k === "remind" ? (x.day ? `Back ${x.day}` : "Put off") : WORDS[k] || ""; };

// the press the row last ran ({id, of, at}: actionRow.press records it), so the result lands on THAT button - the same verb of the next item is not it
let last = null, now = null;
const subs = new Set(), sub = (f) => { subs.add(f); return () => subs.delete(f); }, set = (v) => { now = v; subs.forEach((f) => f()); };
export const pressedOn = (id, of = "", at = "") => { last = { id: String(id || ""), of: of || "", at: at || "" }; };
// ...the word on its button at the press, the move in the same beat. The result stays on the button while the walk moves (the item leaves
// under it - a label flicking back for the last frames would be a flicker), and is taken back when the press failed and the item stays (pressOver)
// ...only a row press of the same act: Mark done pressed on a draft card has no row button to wear it
export function pressSaid(verb, x = {}, on = last) {
  const word = pressWord(verb, x), same = on && on.id.split(":").pop() === String(verb).split(":").pop();
  if (word) set({ ...(same ? on : { id: String(verb), of: "", at: "" }), word });
}
export const pressOver = () => { if (now) set(null); };
// ...AND THE MOVE THAT CLOSED A TASK STAYS ITS RESULT while this page is open (the owner, 2026-11-24: "Done" stood a beat, then the closed task's row
// drew without it): by task, so the task opened again - unfolded, Back onto it - still says what closed it beside Reopen (taskMoves closedWith).
// closedBy(tid, verb) at the press ("" forgets it: Reopen, a close that failed); closedResult(tid, closed) as the row draws - once the task has
// been seen closed, seen open again (reopened by anyone) it is forgotten, so a later close by somebody else never wears his word
const closes = new Map();
export const closedBy = (tid, verb) => { if (verb) closes.set(Number(tid), { verb, seen: false }); else closes.delete(Number(tid)); };
export const closedResult = (tid, closed) => { const e = closes.get(Number(tid)); if (!e) return "";
  if (closed) { e.seen = true; return e.verb; } if (e.seen) closes.delete(Number(tid)); return ""; };
export const pressNow = () => now;
const current = () => now;
export const resultOf = (r, v) => (r && v && r.id === String(v.id) && r.of === (v.of || "") && r.at === (v.at || "") ? r.word : "");
// THE PRESS-RESULT COMPONENT: a row button's words - its result while one is up for it, else its own label
// ...`among`: the moves folded behind this button - a press made in its menu says its result here, the menu gone
export function PressLabel({ v, among = null, children }) {
  const r = useSyncExternalStore(sub, current, current), word = among ? among.map((x) => resultOf(r, x)).find(Boolean) : resultOf(r, v);
  return word ? React.createElement("span", { "data-tq-press-result": "", role: "status" }, word) : children ?? v?.label ?? null;
}
