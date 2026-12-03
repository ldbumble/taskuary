// THE MAP OF SETTINGS, IN ONE PLACE. The rail draws these as sub-entries under their page, the
// page stamps the same id on the matching heading, and a search hit reads the same path back to
// you ("Configuration → Which AI does what"). ONE DOCUMENT, scrolled to - not a second row of tabs,
// which is what ran off the right edge once there were eleven of them (the owner, 2026-09-18),
// and not seven documents either: scrolling off the end of Configuration used to stop dead
// instead of carrying on into Routing policies (the owner, 2026-09-22). Configuration's sections
// are the schema's groups, so adding a group there adds a rail entry, an anchor and a search
// crumb at once.
export const ABOUT_SECTIONS = ["You", "Per channel", "What the agents are told"];
// "Is it working?" sits beside the chain it is read from (workingNumbers.js, 2026-10-22)
export const AUDIT_SECTIONS = ["Check the record", "Is it working?", "History"];
export const secId = (page, name) => `set-${page}-${String(name).toLowerCase().replace(/[^a-z0-9]+/g, "-")}`;
// A page's own heading. Every rail entry has one now, because every rail entry is a place you
// scroll to rather than a page that replaces the one before it.
export const pageId = (page) => `set-page-${page}`;

// How far under the sticky top bar a heading has to land to read as "at the top".
export const SCROLL_TOP = 74;
export const scrollToSection = (id, behavior = "smooth") => {
  const el = typeof document === "undefined" ? null : document.getElementById(id);
  if (!el) return false;
  window.scrollTo({ top: el.getBoundingClientRect().top + window.scrollY - SCROLL_TOP, behavior });
  return true;
};
// How far the heading still is from where it should sit, and whether the page has any room left
// to close that gap. A section near the bottom cannot reach the top bar, and that is landed too.
export const sectionOffset = (id) => {
  const el = typeof document === "undefined" ? null : document.getElementById(id);
  if (!el) return null;
  const off = el.getBoundingClientRect().top - SCROLL_TOP;
  const atEnd = window.innerHeight + window.scrollY >= document.documentElement.scrollHeight - 2;
  return { off, landed: Math.abs(off) < 4 || (atEnd && off > 0) };
};
// A SECTION THAT IS ONE PAGE OPENS FROM ITS CHIP (You and Phone & chats did; Mail rules, Updates and the Activity log each drew one card
// named like the chip, to press again - the walk, 2026-11-15). Every section but the ones that hold several: Configuration's groups, a
// shelf of documents, Memory's own list.
export const onePage = (section, shelves = {}) => !!section && !["config", "memory"].includes(section) && !shelves[section];

// THE ROWS OF ONE GROUP, AS DRAWN. The server lists knobs by name; a knob whose schema names another `under` it is drawn right after that one
// (its own knobs after it in turn), and one with `when` only while the knob it is under holds that value - so the suggestions switch, its
// engine and Intent-1's key and address stand together, the key only once Intent-1 is picked. `asked` (a link's knob) is drawn whatever.
export function knobRows(rows, meta, asked = null) {
  const by = new Map(rows.map((r) => [r.Name, r])), kids = new Map();
  const parent = (r) => { const u = meta(r.Name)?.under; return u && u !== r.Name && by.has(u) ? u : null; };
  for (const r of rows) { const u = parent(r); if (u) kids.set(u, [...(kids.get(u) || []), r]); }
  const out = [], seen = new Set();
  const put = (r) => {
    if (seen.has(r.Name)) return; seen.add(r.Name);
    const m = meta(r.Name) || {}, u = parent(r);
    if (u && m.when !== undefined && String(by.get(u).Value ?? "") !== String(m.when) && r.Name !== asked) return;
    out.push(r); for (const k of kids.get(r.Name) || []) put(k);
  };
  for (const r of rows) if (!parent(r)) put(r);
  return out;
}
