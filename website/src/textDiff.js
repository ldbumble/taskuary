// WHAT CHANGED IN WORDS, SENTENCE BY SENTENCE (the owner, 2026-12-11, of a routine's change card drawn as a word diff: "It's hard to show exactly
// what changed. You made it like a diff, but that's only for code..."): prose is read in sentences - each of the new text kept, changed or added,
// each of the old kept, changed or removed - so the card shows the new words whole, a changed sentence tinted, and the old ones only behind
// "Show before". Plain code, no model, no React: it runs under node. Code and config (a query, a script) are read the same way in LINES - their
// line diff - `unit` "line".
// ...a sentence ends at . ! ? (and a closing quote or bracket) before a space, or at a line's end: a list's items are a sentence each
const ENDS = /[.!?]+["'”’)\]]*(?=\s)|\n/g;
const flat = (s) => String(s ?? "").replace(/\s+/g, " ").trim();
export function sentences(text, unit = "sentence") {
  const s = String(text ?? ""), out = [], ends = unit === "line" ? /\n/g : ENDS;
  let at = 0;
  const take = (b) => { const raw = s.slice(at, b), lead = raw.length - raw.trimStart().length, key = unit === "line" ? raw.trimEnd() : flat(raw);   // ...code's indent is part of it
    if (key) out.push({ start: at + lead, end: at + raw.trimEnd().length, key }); at = b; };
  // ...a list's number ("1." "b)") starts its sentence, never ends one
  for (const m of s.matchAll(ends)) if (m[0] === "\n" || !/^\s*(?:\p{N}{1,3}|\p{L})[.)]$/u.test(s.slice(at, m.index + m[0].length))) take(m.index + m[0].length);
  take(s.length);
  return out;
}
// ...two sentences are one changed, not one gone and one new, where half their words are shared
const bag = (k) => k.toLowerCase().match(/[\p{L}\p{N}']+/gu) || [];
const alike = (x, y) => { const a = bag(x), b = bag(y); if (!a.length || !b.length) return false;
  const had = new Set(a); return 2 * b.filter((w) => had.has(w)).length / (a.length + b.length) >= 0.5; };
const MAX = 4e6;
// {was: [{start, end, key, t: same | changed | removed}], now: [{..., t: same | changed | added}], changed, added, removed}
export function sentenceChange(was, now, unit = "sentence") {
  const A = sentences(was, unit), B = sentences(now, unit), n = A.length, m = B.length;
  const mark = (t) => (x) => { x.t = t; };
  // ...a change of spaces and line breaks alone is no change
  if (unit === "line" ? String(was ?? "").trimEnd() === String(now ?? "").trimEnd() : flat(was) === flat(now)) { A.forEach(mark("same")); B.forEach(mark("same")); return { was: A, now: B, unit, changed: 0, added: 0, removed: 0 }; }
  A.forEach(mark("removed")); B.forEach(mark("added"));
  const pairs = [];
  if (n * m <= MAX) {
    // ...the sentences the two share, in order (LCS), then each gap between them paired where a sentence was rewritten
    const L = Array.from({ length: n + 1 }, () => new Uint32Array(m + 1));
    for (let i = n - 1; i >= 0; i--) for (let j = m - 1; j >= 0; j--) L[i][j] = A[i].key === B[j].key ? L[i + 1][j + 1] + 1 : Math.max(L[i + 1][j], L[i][j + 1]);
    for (let i = 0, j = 0; i < n && j < m;) {
      if (A[i].key === B[j].key) { pairs.push([i++, j++]); } else if (L[i + 1][j] >= L[i][j + 1]) i++; else j++;
    }
  }
  pairs.forEach(([i, j]) => { A[i].t = B[j].t = "same"; });
  let i0 = 0, j0 = 0;
  for (const [ie, je] of [...pairs, [n, m]]) {
    let from = i0;
    for (let j = j0; j < je; j++) for (let i = from; i < ie; i++) if (alike(A[i].key, B[j].key)) { A[i].t = B[j].t = "changed"; from = i + 1; break; }
    i0 = ie + 1; j0 = je + 1;
  }
  const count = (xs, t) => xs.filter((x) => x.t === t).length;
  return { was: A, now: B, unit, changed: count(B, "changed"), added: count(B, "added"), removed: count(A, "removed") };
}
// ...said in one plain line: "2 sentences changed, 1 added, 3 removed", "No change"
export const changeSaid = ({ changed, added, removed, unit = "sentence" }) => {
  const parts = [[changed, "changed"], [added, "added"], [removed, "removed"]].filter(([k]) => k);
  if (!parts.length) return "No change";
  return parts.map(([k, w], i) => (i ? `${k} ${w}` : `${k} ${unit}${k === 1 ? "" : "s"} ${w}`)).join(", ");
};
// ...as spans of a text to tint (ui.DraftField `marks`, kind "tint"): every sentence that is not the same
export const tints = (xs) => xs.filter((x) => x.t !== "same").map((x) => [x.start, x.end, "tint"]);
// HOW LONG IT WAS AND WILL BE (the owner, 2026-11-26: a routine's instructions grew to ~3,000 characters behind a card that never said so):
// "2,950 characters · was 1,204", the one number where the length stays, "· new" where nothing stood before - counted as he types
const count = (s) => String(s ?? "").trim().length.toLocaleString("en-US");
export const lengthSaid = (was, now) => `${count(now)} character${count(now) === "1" ? "" : "s"}`
  + (!String(was ?? "").trim() ? " · new" : count(was) !== count(now) ? ` · was ${count(was)}` : "");
