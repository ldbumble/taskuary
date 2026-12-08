// What md.jsx decides from the text alone, kept out of the JSX so a node test can pin it.

// what an emoji-sectioned digest does NOT have: markdown headings, tables, bold, list markers - and the code
// fences, inline code and links a chat answer carries. A reply that was only an ascii diagram in a fence read as
// prose: every line its own paragraph, the spacing collapsed, the boxes in pieces (2026-10-06).
export const looksMd = (s) => /^#{1,6} |^\s*\|.*\|\s*$|\*\*[^*]+\*\*|^\s*[-*] |^\s*\d+\. |^\s*```|`[^`\n]+`|\[[^\]\n]+\]\([^)\s]+\)/m.test(String(s || ""));

// ...and a CHAT answer with a bare web address is markdown too, so remark-gfm makes the address a link (md.jsx's A, its own road): "give me the link
// to the Node.js download page" was answered "Here it is: https://nodejs.org/en/download" as plain words nobody could press (the stress run, 2026-11-03)
export const chatMd = (s) => looksMd(s) || /\bhttps?:\/\/[^\s<]+/.test(String(s || ""));

// a task's ref is one word: "TQ-0001" broke at its hyphen in a narrow table column, the ref on two lines
export const REF = /\b(TQ-\d+)\b/;
export const refParts = (s) => String(s).split(REF);              // odd indexes are the refs
// A TABLE CELL'S LINES: GFM has no newline in a cell, so a writer breaks one with <br> (the walk, 2026-12-07: a cell read "&lt;br&gt;" as words).
// Only that tag, only in a cell - structure, never raw HTML: the words between each break
export const cellLines = (s) => String(s).split(/<br\s*\/?>/i);
// A TASK NAMED IN AN ANSWER OPENS (the owner, 2026-10-28: "it should hit the task and it should open"): a bare "TQ-1173" in an answer's
// markdown becomes a link to it - never one already inside a link or its address, never a ref in code
const BARE_REF = /(`[^`\n]*`)|(?<![[\w/#=-])TQ-0*(\d+)\b(?!\]|\()/g;
export const linkRefs = (s) => String(s || "").replace(BARE_REF, (all, code, n) => (code ? all : `[${all}](#task=${n})`));
export const refNumber = (ref) => { const m = /^TQ-0*(\d+)$/.exec(String(ref || "")); return m ? Number(m[1]) : 0; };
