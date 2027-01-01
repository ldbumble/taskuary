// THE NOTE, NOT ITS SIGNATURE (the owner, 2026-11-30: a CFO's one-line note read "Adding @Alex (mailto:...) Paula Vance Chief Financial
// Officer Phone: Email: 555-... NOTICE: This confidential message..." on What came in). Structure only, never a word list: a "-- " line
// (RFC 3676), else a name block - a few short lines over a phone or address line of its own - and everything under it. Folded, never
// gone: the screen keeps it one press away. Pure, so node --test reads it.
const CONTACT = /^\s*([a-z][a-z.-]{0,11}[:.]?\s*)?(\+?[\d(][\d\s().x\-–—]{6,}\d|[^@\s]+@[^@\s]+\.[a-z]{2,})\s*$/i;   // triage._CONTACT less a link
const LABEL = /^\s*[a-z][a-z .]{0,15}:\s*$/i;      // "Phone:" over its number
const DELIM = /^-- ?$/;
const SHORT = 48, FLOOR = 1, UP = 6;     // FLOOR: a note keeps a word of its own - "Adding Alex" is a whole note

// "@Alex (mailto:alex@...)": the address the mail's HTML put behind the words (channels._keep_link) - the words are its link (message.Links)
export const noMailto = (s) => String(s || "").replace(/[^\S\n]*(?:\(mailto:[^)\s]+\)|<mailto:[^>\s]+>)/gi, "");

const before = (ls, i) => ls.slice(0, i).join("\n").trim().length;
// {note, tail}: what they wrote, and the signature block under it with whatever follows it ("" when there is none)
export function noteOf(text) {
  const t = String(text || "").trim(), ls = t.split("\n");
  let at = ls.findIndex((l, i) => DELIM.test(l) && before(ls, i) >= FLOOR);
  if (at < 0) {
    const c = ls.findIndex((l, i) => CONTACT.test(l) && before(ls, i) >= FLOOR);
    let named = false;
    for (at = c; c > 0 && at > c - UP && at > 0; at--) {
      const l = ls[at - 1].trim();
      if (!l || l.length > SHORT || before(ls, at - 1) < FLOOR || !(LABEL.test(l) || CONTACT.test(l) || !/[.!?,;:]$/.test(l))) break;
      named ||= !LABEL.test(l) && !CONTACT.test(l);
    }
    if (!named) at = -1;     // a number or an address alone under a sentence is part of it ("send it to:\nerin@...")
  }
  return at < 0 ? { note: t, tail: "" } : { note: ls.slice(0, at).join("\n").trim(), tail: ls.slice(at).join("\n").trim() };
}
// ...a message's one line: its note, the mailto noise out
export const noteLine = (s) => noteOf(noMailto(s)).note;
