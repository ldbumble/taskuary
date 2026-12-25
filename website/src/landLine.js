// A LINE ON THE RIGHT LANDS WHERE IT STANDS (the owner, 2026-12-24: "it gets bigger, and then it gets smaller as it lands ... don't move it, don't jump it"):
// drawn in its own place a little larger, it settles to its size - and one that waited for the agent, grey over the box until it was heard, fills in as
// it does. HE HAS TO SEE IT (the owner, 2026-12-25: "it's still a little too quick, and like no one even would see it"): one slow float, larger and
// lifted off the page, that settles without a bounce. EVERY LINE ON THAT SIDE LANDS THE SAME WAY (the owner, 2026-12-24: "what about emails ... any right side landing thing"): a mail, a Teams
// line, a routine's, a check-back that came in while he has the task open. Only its paint is scaled (generalWorkspace.css data-tq-land), so nothing round it moves. ONCE A LINE: kept here by its id from his send, from
// its wait on this page or from its coming in, and taken as its row is first drawn - so a reload, or the task opened again, draws it as it stands
const lines = new Map();          // id -> "sent" | "waited"
const LONG = 60;                  // characters: a wide bubble grown as much as a short one would reach past the chat's edge
export const sent = (id) => { lines.set(String(id), "sent"); };
// ...`look`: what one open chat has seen, kept by that chat (GeneralWorkspace) - several stand side by side on the wall, and none tells another's rows.
// What waits by the box now (`ids`): a wait seen here and heard here lands here, any other is forgotten
export const waitedFor = (look, task, ids) => {
  const now = new Set(ids.map(String));
  if (look.waited === task) look.waits.forEach((id) => { if (!now.has(id)) lines.set(id, "waited"); });
  look.waited = task; look.waits = now;
};
// ...what stands on the right of the chat now (`ids`, oldest first): what is new since the last look, and stands under all he had, came in before his
// eyes. The first look is the chat as he opened it, and an older line drawn above what he has is no arrival
export const cameIn = (look, task, ids) => {
  const now = ids.map(String), had = look.has;
  if (look.came === task) now.slice(now.findLastIndex((id) => had.has(id)) + 1).forEach((id) => { if (!had.has(id) && !lines.has(id)) lines.set(id, "sent"); });
  look.came = task; look.has = new Set(now);
};
export const landing = (id, text = "") => { const how = lines.get(String(id)); return how ? `${how === "waited" ? "heard" : "sent"}${String(text).length > LONG ? " long" : ""}` : ""; };
// HOW FAR HIS OWN LINE FLOATS UP (the owner, 2026-12-25: "it should almost like float from what you text into"): it comes out from behind the box's top
// edge, a short way, and never across the page ("I don't want it to move on the canvas", 2026-12-24). Read off its row, which stands still while the
// bubble in it is painted on its way. A chat that does not scroll yet is kept from it: painted under its end, a line would bring in a scrollbar
const RISE = 64;                  // px
export const riseOf = (row, view, scrolls = true) => Math.round(Math.max(0, scrolls ? RISE : Math.min(RISE, view.bottom - row.bottom)));
export const riseFrom = (el) => { const row = el?.closest("[data-tq-item]"), view = el?.closest(".tq-aui-viewport");
  if (row && view) el.style.setProperty("--tq-land-rise", `${riseOf(row.getBoundingClientRect(), view.getBoundingClientRect(), view.scrollHeight > view.clientHeight + 1)}px`); };
export const landed = (id) => { lines.delete(String(id)); };
