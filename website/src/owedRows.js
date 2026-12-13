// WHAT IS OWED, ON THE OPENING PAGE (the owner, 2026-12-12: "Morning line is the opening page on the canvas, no new task for this"): the people
// waiting on him and the promises due, as the server says each one (owed.line) - each row opens its task, and his "Not owed" puts it down.
// Pure, so node --test reads it.
export const heading = (rows) => (rows?.length ? `Owed · ${rows.length}` : "");
// the people first, then the promises; within each, the oldest first - who has waited longest leads
export const ordered = (rows) => [...(rows || [])].sort((a, b) => (a.kind === b.kind ? String(a.since).localeCompare(String(b.since)) : a.kind === "asked" ? -1 : 1));
// a row that opens nothing (no task, no message) is still shown: it is owed all the same, and Not owed is its way off the page
export const opens = (r) => !!r?.key;
// what is pressed off the page goes at once, before the server's answer: the row is never drawn again unless the read brings it back
export const without = (rows, id) => (rows || []).filter((r) => r.id !== id);
