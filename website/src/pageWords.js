// EACH PAGE'S OWN FILTER WORDS (searchWords.js), made of what the page holds: nothing is offered that would find nothing by its nature - a kind
// of thing the page has none of, a section this install does not draw. A section is offered once it is typed, never on an empty box: its card
// stands right below.
import { cardState, sectionName } from "./connectorCatalog.js";
import { word } from "./searchWords.js";

// Settings: how a knob stands, and the section it is in. An item is {m: its schema entry, value: as saved, changed}
const switched = (v) => (x) => x.m?.type === "switch" && (String(x.value) === "1") === v;
export const settingsWords = (groups) => [
  word("is", "changed", "Changed by you", { icon: "changed", first: true, test: (x) => !!x.changed }), word("is", "on", "Switched on", { icon: "closed", first: true, test: switched(true) }),
  word("is", "off", "Switched off", { icon: "open", first: true, test: switched(false) }),
  ...groups.map((g) => word("in", g, g, { test: (x) => x.m?.group === g }))];

// Connections: a card's state as the card says it, and its section
export const connectionWords = (groups) => { const cards = groups.flatMap((g) => g.cards), has = (s) => cards.some((c) => cardState(c) === s);
  return [["connected", "Connected", "on", "closed"], ["failing", "Needs attention", "failing", "attention"], ["not-set-up", "Not set up", "off", "open"], ["planned", "Planned", "planned", "day"]]
    .filter(([, , s]) => has(s)).map(([v, label, s, icon]) => word("is", v, label, { icon, first: true, test: (c) => cardState(c) === s }))
    .concat(groups.filter((g) => g.cards.length).map((g) => word("in", sectionName(g.title), sectionName(g.title), { test: (c) => c.crumb === g.title }))); };

// Reports: which of its shelves, whether it is on its clock, and a last run that failed - each only where it would leave something out. An item is
// {kind, on, failed}
const some = (items, t) => items.some(t) && !items.every(t);
export const reportWords = (items) => [["report", "Reports", "report"], ["dashboard", "Dashboards", "dashboard"], ["routine", "Routines", "routine"], ["skill", "Skills", "skill"]]
  .filter(([k]) => some(items, (x) => x.kind === k)).map(([k, label, icon]) => word("is", k, label, { icon, first: true, test: (x) => x.kind === k }))
  .concat([["on", "Switched on", "closed", (x) => x.on], ["off", "Switched off", "open", (x) => !x.on], ["failed", "Last run failed", "attention", (x) => x.failed]]
    .filter(([, , , t]) => some(items, t)).map(([v, label, icon, test]) => word("is", v, label, { icon, first: true, test })));

// the Hub: what sort of entry (its tags), and the system it is about - both the server's to answer
const cap = (s) => s.charAt(0).toUpperCase() + s.slice(1);
export const hubWords = (kinds, topics) => [...Object.entries(kinds).map(([k, v]) => word("is", k.replace(/_/g, "-"), cap(v.label), { first: true, kind: k })),
  ...topics.map((t) => word("in", t.Topic, t.Topic, { topic: t.Topic }))];

// the Activity log: who did it, to what, and when - the ones in the rows it holds
const day = (n) => { const d = new Date(); d.setDate(d.getDate() - n); return `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, "0")}-${String(d.getDate()).padStart(2, "0")}`; };
const uniq = (xs) => [...new Set(xs.filter(Boolean))];
export const logWords = (rows, who) => [
  word("when", "today", "Today", { icon: "day", first: true, test: (r) => String(r.CreatedAt) >= day(0) }), word("when", "yesterday", "Yesterday", { icon: "day", first: true, test: (r) => String(r.CreatedAt) >= day(1) && String(r.CreatedAt) < day(0) }),
  ...uniq(rows.map(who)).map((n) => word("by", n, `By ${n}`, { icon: "person", first: true, also: [n], test: (r) => who(r) === n })),
  ...uniq(rows.map((r) => r.EntityType)).map((t) => word("is", t.replace(/[_\s]+/g, "-"), cap(t.replace(/_/g, " ")), { test: (r) => r.EntityType === t }))];
