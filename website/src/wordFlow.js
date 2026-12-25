// HOW THE AGENT'S WORDS ARRIVE (the owner, 2026-12-24: an even flow, no raw marks, each word from grey to full in its place). The server pushes what
// was written about four times a second (live.py _DELAY), so drawn as it came it landed in clumps. What is decided from the text alone is here, for a
// node test to pin; Words.jsx draws it. The stored text and Copy are never touched: this is only what stands on the page while it is being written.

export const CATCH_UP = 280;      // ms: what is behind is drawn over this long, just past one push - however much came, so a long answer never trails
export const LAST = 120;          // ms past CATCH_UP with nothing new: the last word was whole, though no space followed it
export const REST = 2000;         // ms with nothing new: a mark still open is no longer half-written, and the words stand as they are - an agent that stops to think mid-table is not done with it
export const FADE = 420;          // ms from grey to full

// ...where the last whole word at or before `at` ends: a word is never seen half typed (a script written without spaces ends one at each character)
const BREAK = /[\s\u3000-\u30ff\u3400-\u9fff\uac00-\ud7af\uff00-\uffef]/;
const wordEnd = (text, at) => { let k = Math.min(at, text.length); while (k > 0 && !BREAK.test(text[k - 1])) k -= 1; return k; };
// ...how far to draw now: `from` where it stood as the newest words came, `since` ms ago - `last`: and nothing came since, so
// its last word is whole
export const flowTo = (text, from, since, last = false) => {
  const end = last ? text.length : Math.max(from, wordEnd(text, text.length)), at = from + (end - from) * Math.min(1, since / CATCH_UP);
  return at >= end ? end : Math.max(from, wordEnd(text, Math.ceil(at)));
};

// ...how long to leave between two draws, by what the last two took: the quicker of them, so one slow draw - a chat's first, before the browser has
// warmed to it - never turns the flow into a clump. An answer so long that every draw is slow is drawn as far as it goes each time: never behind
export const LEAST = 33;
export const paceOf = (costs) => { const gap = Math.max(LEAST, 6 * Math.min(...costs)); return { gap, whole: gap > CATCH_UP / 3 }; };

const FENCE = /^(?:\s|>|[-*+]\s|\d+[.)]\s)*(`{3,}|~{3,})/;      // ...in a list or a quote too, however deep
const RULE = /^\s*\|?\s*:?-+:?\s*(\|\s*:?-+:?\s*)*\|?\s*$/;
// ...a line of nothing but marks says nothing yet: "##", "-", "1.", "**", "``", a dash that would make the line over it a heading
const BARE = /^\s*(?:[-=*_#>`~+|:\s]+|\d+[.)]?)\s*$/;
const BLOCK = /^\s*(?:[-*+]|\d+[.)]|#{1,6}|>|\|)\s/;
const NAME_ROOM = 80, LINK_ROOM = 400;      // ...a "[" with this much after it and no "]" is a bracket it wrote, not a link - and once "](" came, its address has more

// ...the newest paragraph's own marks: what is open is closed, a mark with nothing after it is left out, a link waits until it is whole
const inline = (line) => {
  const open = [];
  let i = 0;
  while (i < line.length) {
    const c = line[i];
    if (c === "\\") { i += 2; continue; }
    if (c === "`") {
      const run = /^`+/.exec(line.slice(i))[0], end = line.indexOf(run, i + run.length);
      if (end < 0) return line.slice(i + run.length).trim() ? close(line, open, run) : close(line.slice(0, i), open);
      i = end + run.length; continue;
    }
    if (c === "[") {
      const got = /^\[[^\]]*\](?:\([^)\s]*(?:\s+"[^"]*")?\s*\)|(?=[^(]))/.exec(line.slice(i));
      if (!got && line.length - i < (/^\[[^\]]*\]\(/.test(line.slice(i)) ? LINK_ROOM : NAME_ROOM)) return close(line.slice(0, line[i - 1] === "!" ? i - 1 : i), open);
      i += 1; continue;
    }
    const mark = /^(\*{1,3}|_{1,3}|~~)/.exec(line.slice(i))?.[0];
    if (mark) {
      const before = line[i - 1] || " ", after = line[i + mark.length] || "";
      const at = open.lastIndexOf(mark);
      if (at >= 0 && !/\s/.test(before)) open.length = at;
      else if (!after) return close(line.slice(0, i), open);
      // ...one inside a word opens nothing (5*3, snake_case), nor a lone one before a dot or a dash (*.csv)
      else if (!/\s/.test(after) && !/\w/.test(before) && (mark !== "*" || /[\p{L}\p{N}"'\u201c\u2018([`$_]/u.test(after))) open.push(mark);
      i += mark.length; continue;
    }
    i += 1;
  }
  return close(line, open);
};
const close = (line, open, code = "") => {
  if (!open.length && !code) return line;
  const room = /\s*$/.exec(line)[0], words = line.slice(0, line.length - room.length);
  return words + code + [...open].reverse().join("");
};

// THE WORDS AS THEY READ WHILE HALF WRITTEN: no stray asterisk, no table before its columns are known. `text` whole reads as itself.
// `stood`: how much of it he has seen as it was written (Words.jsx, at rest) - never fewer words than those
export const settled = (text, stood = 0) => { const s = calm(text); return stood && s.length < stood ? text : s; };
const calm = (text) => {
  const lines = String(text).split("\n"), last = lines.length - 1;
  let fence = "";
  for (let i = 0; i < last; i += 1) { const m = FENCE.exec(lines[i])?.[1]; if (m) { if (!fence) fence = m; else if (m[0] === fence[0] && m.length >= fence.length) fence = ""; } }
  const line = lines[last], head = lines.slice(0, last);
  if (fence) return /^[\s>]*[`~]+\s*$/.test(line) ? head.join("\n") : text;
  if (FENCE.test(line)) return head.join("\n");
  // ...a table is drawn row by row, from the moment its second line says its columns
  let top = last;
  while (top > 0 && lines[top - 1].trim().startsWith("|")) top -= 1;
  if (top < last || line.trim().startsWith("|")) {
    const rows = line.trim().startsWith("|") || !line ? lines.slice(top, last) : null;
    if (rows) return rows.length >= 2 && RULE.test(rows[1]) ? head.join("\n") : lines.slice(0, top).join("\n");
  }
  if (BARE.test(line) && line.trim()) return head.join("\n");
  // ...a mark may open on one line of a paragraph and close on its next: read from where the paragraph, or its list item, begins
  let p = last;
  while (p > 0 && lines[p - 1].trim() && !BLOCK.test(lines[p])) p -= 1;
  return [...lines.slice(0, p), inline(lines.slice(p).join("\n"))].join("\n");
};

// ...which of the newest characters still stand in which grey: `marks` [[characters drawn, when]], oldest first -> [from, to, shade] newest last
export const SHADES = 5;
export const greys = (marks, now) => {
  const out = [];
  for (let i = 1; i < marks.length; i += 1) {
    const age = now - marks[i][1], shade = Math.floor((age / FADE) * SHADES);
    if (shade < SHADES && marks[i][0] > marks[i - 1][0]) out.push([marks[i - 1][0], marks[i][0], shade]);
  }
  return out;
};
