// AN FYI ROW SAYS ITS THING ONCE.
//
// The card drew the item's title and then its gist underneath. For mail those are a subject and a
// body and the two lines earn their place - but an assistant's idea has no subject: the funnel files
// the sentence as the title AND the body gist, so the card printed the same sentence twice, truncated
// at two different points, and the eye had nowhere to land (the owner, 2026-09-14: "they eyes don't
// focus on one thing").
import { pictureWords } from "./mailLinks.js";
import { LANE, WORD } from "./lanes.js";

export const norm = (s) => String(s || "").replace(/\s+/g, " ").trim().toLowerCase();

// Older Teams imports lost list markers. Only infer a list after an explicit
// introduction and several labelled updates, leaving the stored message alone.
export function teamsDisplay(text) {
  const parts = text.split(/\n{2,}/);
  if (parts.length !== 2 || !parts[0].trimEnd().endsWith(":")) return text;
  const lines = parts[1].trim().split("\n");
  if (lines.length < 3 || !lines.every((line, i) =>
    /^[\p{L}\d][\p{L}\d &/-]{0,36}:\s+\S/u.test(line) ||
    (i === lines.length - 1 && /^Also\b/i.test(line)))) return text;
  return parts[0] + "\n\n" + lines.map(line => "- " + line).join("\n");
}

// The second line, or nothing: a gist that merely restates the line above it is not a second fact.
// One can be cut shorter (140 vs 240), but different endings are different facts.
// ...and a mail that is only a picture says so, never "[image: ...]" (mailLinks.pictureWords)
export const gistFor = (item) => {
  const gist = pictureWords(item?.summary || item?.preview).trim();
  if (!gist) return "";
  const a = norm(gist), b = norm(item?.title);
  if (!b) return gist;
  // A mail body can repeat the subject before giving the update.
  if (a.length > b.length && b === norm(item.subject)) return gist;
  return a.startsWith(b) || b.startsWith(a) ? "" : gist;
};

// WHAT ITS PAGE SAYS IT WAS SORTED AS (walk 12, 2026-11-23): a mail the AI could not sort rides the FYI card, and its page read "FYI",
// "✓ Sorted: FYI" and "Nothing to decide" with its reason only on the rail. It names its lane and the reason the row carries (funnel's
// unjudged row); Sort it again is on it as on every unsorted row (RetryVerbs). `note`: null - the card's own "Nothing to decide" stands
export const sortedSays = (card) => card?.lane === "unjudged"
  ? { label: WORD.unjudged, foot: `⚠ ${WORD.unjudged}`, note: card.why || LANE.unjudged.hint }
  : { label: "FYI", foot: "✓ Sorted: FYI", note: null };

// AN OPENED FYI SAYS WHAT IT IS (the owner, 2026-12-11: "more clear what is this email and subject looks weird"): its title is the mail's own
// subject - never a task's title or the body's first line, which the text below already reads - and the task it stays on, if any, a small line
// apart. Who and when are the row's own line above it
export const fyiHead = (item) => ({
  title: String(item?.subject || item?.title || "").trim(),
  within: item?.kept_title ? `in: ${item.kept_title}` : "",
});
