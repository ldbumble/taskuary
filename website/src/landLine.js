// A LINE OF HIS LANDS WHERE IT STANDS (the owner, 2026-12-24: "it gets bigger, and then it gets smaller as it lands ... don't move it, don't jump it"):
// drawn in its own place a little larger, it settles to its size - and one that waited for the agent, grey over the box until it was heard, fills in as
// it does. Only its paint is scaled (generalWorkspace.css data-tq-land), so nothing round it moves. ONCE A LINE: kept here by its id from his send, or from
// its wait on this page, and taken as its row is first drawn - so a reload, or the task opened again, draws it as it stands
const lines = new Map();          // id -> "sent" | "waited"
const LONG = 60;                  // characters: a wide bubble grown as much as a short one would reach past the chat's edge
export const sent = (id) => { lines.set(String(id), "sent"); };
// ...what waits by the box on this page now (`ids`, of the one task in view): a wait seen here and heard here lands here, any other is forgotten
let waits = { task: null, ids: new Set() };
export const waitedFor = (task, ids) => {
  if (waits.task === task) waits.ids.forEach((id) => { if (!ids.includes(id)) lines.set(id, "waited"); });
  waits = { task, ids: new Set(ids.map(String)) };
};
export const landing = (id, text = "") => { const how = lines.get(String(id)); return how ? `${how === "waited" ? "heard" : "sent"}${String(text).length > LONG ? " long" : ""}` : ""; };
export const landed = (id) => { lines.delete(String(id)); };
