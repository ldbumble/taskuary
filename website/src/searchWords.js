// THE FILTER WORDS OF EVERY SEARCH BOX (the owner, 2026-12-25, of GitHub's: "they have these like words ... if you search for today, it should
// say today or open or close or like email ... All searches"). A word is `key:value` typed among the others - is:open, from:erin, when:today -
// and nobody has to know that: the box suggests it by its plain name as it is typed, and a pick writes it (SearchField.jsx draws both).
// Plain words are never read as filters: "today" typed and left is a word to find. The server reads the same grammar (search.read).
const low = (s) => String(s ?? "").trim().toLowerCase();
const quoted = (v) => (/\s/.test(v) ? `"${v}"` : v);

// one filter word: `label` its plain name, `also` other ways to say it, `icon` its mark's name, `first` offered before anything is typed,
// `open` a key that takes any value (from:), `test` whether an item of the page passes (a page that filters its own list)
export const word = (key, value, label, more = {}) => ({ key, value, label, text: `${key}:${quoted(value)}`, ...more });

// the text cut at its spaces, quotes kept whole, each piece with where it stands and what it says
export function parts(text) {
  return [...String(text || "").matchAll(/(?:"[^"]*"?|[^\s"])+/g)].map((m) => {
    const kv = /^([a-z]+):(.*)$/i.exec(m[0]);
    return { t: m[0], at: m.index, end: m.index + m[0].length, key: kv ? kv[1].toLowerCase() : "", value: kv ? kv[2].replace(/"/g, "") : "" };
  });
}
// the word a piece is: one of the page's own, or any value of a key that takes any
export const wordOf = (p, words) => (!p.key || !low(p.value) ? null
  : words.find((w) => w.key === p.key && !w.open && low(w.value) === low(p.value))
  || (words.some((w) => w.key === p.key && w.open) ? word(p.key, p.value, p.value) : null));

// what was typed, read: the filters in it, and the plain words without them. A filter not finished yet ("is:", "is:op") is neither
export function readWords(text, words) {
  const keys = new Set(words.map((w) => w.key)), on = [], plain = [];
  for (const p of parts(text)) { const w = wordOf(p, words); if (w) on.push(w); else if (!keys.has(p.key)) plain.push(p.t); }
  return { on, plain: plain.join(" ") };
}
// does an item pass: any of the words of one key, and every key
export const passes = (on, item) => [...new Set(on.map((w) => w.key))].every((k) => on.some((w) => w.key === k && (!w.test || w.test(item))));

// WHAT THE BOX SUGGESTS where the caret stands: before anything is typed, the few it starts with; after `key:`, that key's values; in a plain
// word, the filters whose name starts with it. One already on, and one finished under the caret, is not offered again
export function suggest(text, caret, words, max = 6) {
  const all = parts(text), here = all.find((p) => p.at < caret && caret <= p.end), on = new Set(all.filter((p) => p !== here).map((p) => wordOf(p, words)?.text));
  if (!String(text || "").trim()) return words.filter((w) => w.first);
  if (!here) return [];
  const starts = (s, t) => low(s).split(/[\s@._-]+/).some((x) => x.startsWith(t)) || low(s).startsWith(t);
  const says = (w, t) => starts(w.label, t) || starts(w.value, t) || (w.also || []).some((a) => starts(a, t));
  const keyed = here.key && words.some((w) => w.key === here.key), t = low(keyed ? here.value : here.t);
  const found = words.filter((w) => !on.has(w.text) && (keyed ? w.key === here.key && !w.open && w.text !== here.t && (!t || says(w, t)) : !w.quiet && says(w, t)));
  return [...found.filter((w) => low(w.label).startsWith(t)), ...found.filter((w) => !low(w.label).startsWith(t))].slice(0, max);
}
// the text with a suggestion written in, and where the caret goes: in place of the word it was suggested for, a space after it - none after a
// key that still wants its value, whose values come up next
export function complete(text, caret, w) {
  const here = parts(text).find((p) => p.at < caret && caret <= p.end), at = here ? here.at : caret, rest = String(text || "").slice(here ? here.end : caret).replace(/^\s+/, "");
  const head = String(text || "").slice(0, at) + (w.open ? `${w.key}:` : `${w.text} `);
  return { text: head + rest, caret: head.length };
}
// ...and one added from beside the box (a group's "Show all"): at the end, once
export const added = (text, ...ws) => { const have = new Set(parts(text).map((p) => p.t)), more = ws.filter((w) => !have.has(w.text));
  return more.length ? `${[String(text || "").trim(), ...more.map((w) => w.text)].filter(Boolean).join(" ")} ` : text; };

// ── Search everything's own words ── what a task or a message is, how it stands, when, on which channel, from whom
const KIND = [word("is", "task", "Tasks", { icon: "task" }), word("is", "email", "Email", { icon: "email", first: true, also: ["mail"] }), word("is", "chat", "Chats", { icon: "chat", first: true, also: ["messages"] }),
  word("is", "report", "Reports", { icon: "report", first: true, also: ["dashboards", "routines"] }), word("is", "skill", "Skills", { icon: "skill", first: true }), word("is", "hub", "Hub", { icon: "hub", first: true, also: ["knowledge"] }),
  word("is", "connection", "Connections", { icon: "connector", first: true, also: ["connectors"] }), word("is", "setting", "Settings", { icon: "setting", first: true }), word("is", "page", "Pages", { icon: "page" }),
  word("is", "advisor", "Advisor", { icon: "advisor", also: ["ideas"] }), word("is", "person", "People", { icon: "person" }), word("is", "source", "Sources", { icon: "source" })];
const CODE = [word("is", "pr", "Pull requests", { icon: "pr", also: ["pr"] }), word("is", "issue", "Issues", { icon: "issue" })];
const STANDS = [word("is", "open", "Open", { icon: "open", first: true, also: ["in progress"] }), word("is", "closed", "Closed", { icon: "closed", first: true, also: ["done", "finished"] })];
const DAY = [word("when", "today", "Today", { icon: "day", first: true }), word("when", "yesterday", "Yesterday", { icon: "day" }), word("when", "week", "Past 7 days", { icon: "day", also: ["week"] }),
  word("when", "month", "Past 30 days", { icon: "day", also: ["month"] })];
// the same days as search.py DAYS, for a list a page holds itself (the demo's): does this day, "2026-12-25", fall in it
const daysAgo = (n) => { const d = new Date(); d.setDate(d.getDate() - n); return `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, "0")}-${String(d.getDate()).padStart(2, "0")}`; };
export const DAY_FILTERS = { today: (d) => d >= daysAgo(0), yesterday: (d) => d === daysAgo(1), week: (d) => d >= daysAgo(6), month: (d) => d >= daysAgo(29) };
const FROM = word("from", "", "From someone", { icon: "person", first: true, open: true, also: ["sender", "by"] });
export const KIND_WORDS = Object.fromEntries([...KIND, ...CODE].map((w) => [w.icon, w]));
// `here`: the kinds of the page he is on (searchHits.groupsHere), offered first
// `known`: what this install has to name (GET /api/search/words) - a channel nothing ever came in on is not offered, nor code to someone with none
export function everythingWords(known, labels = {}, here = []) {
  const chans = known?.channels || [], code = chans.some((c) => c === "github" || c === "gitlab") ? CODE : [];
  const own = new Set(["email", "report", "assistant", "own", "github", "gitlab"]);
  const near = here.map((k) => KIND_WORDS[k]).filter(Boolean).map((w) => ({ ...w, first: true })), rest = KIND.filter((w) => !here.includes(w.icon));
  return [...near, DAY[0], ...STANDS, ...rest, ...code, FROM, ...DAY.slice(1), ...chans.filter((c) => !own.has(c)).map((c) => word("in", c, labels[c] || c, { channel: c })),
    ...(known?.people || []).map((p) => word("from", p.name, p.name, { icon: "person", quiet: true, note: p.to, also: [p.to] }))];
}
