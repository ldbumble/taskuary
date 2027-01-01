// A PATH ON HIS COMPUTER, NAMED IN AN AGENT'S WORDS, IS A LINK TO IT (an agent wrote "Saved and verified both scripts in Downloads\x" as plain
// text, and the owner wanted to click it). The chat finds the paths in the words - a drive path, a Mac/Linux one, ~ and a folder of his home
// written as Downloads\x, bare, quoted or in backticks - and asks the server which are there (POST /api/tasks/<tid>/local-path, localpaths.py).
// Only one that is there is a link; its click shows it in Explorer, Finder or the file manager. Any other stays the words it was.

// where a path may start: a drive, a share root left out (another machine's), /, ~, or one of the folders every home has
const HOMES = "Desktop|Documents|Downloads|Pictures|Music|Videos|Movies|OneDrive|Dropbox";
const HEAD = `(?:[A-Za-z]:[\\\\/]|~[\\\\/]|/(?=[^\\s/])|(?:${HOMES})[\\\\/])`;
const BODY = "[^\\s\"'`<>|*?\\[\\]()\\u201c\\u201d]";
const SPACED = "[^\"`<>|*?\\[\\]\\n\\u201c\\u201d]";
// a whole path: what a code span or a pair of quotes holds, spaces and all
const WHOLE = new RegExp(`^${HEAD}${SPACED}*$`);
const TAIL = /[.,;:!?]+$/;
// bare, after a space or the line's start (never inside a web address: "https://x/y" is the web's), and quoted, where it may hold spaces
const BARE = new RegExp(`(^|[\\s(])(${HEAD}${BODY}*)`, "g");
const QUOTED = new RegExp(`(["\\u201c'])(${HEAD}${SPACED}*?)(["\\u201d'])`, "g");

// is `s` (a code span's words) a path as a whole
export const isPath = (s) => { const t = String(s ?? "").trim(); return t.length > 2 && WHOLE.test(t) && !/^\/\//.test(t); };
const trimmed = (s) => { const t = TAIL.exec(s)?.[0] || ""; return [s.slice(0, s.length - t.length), t]; };

// every path the words name, in order, once each - outside code spans and links (those are already what they are)
export function pathsIn(text) {
  const out = [];
  outsideCode(String(text ?? ""), (bit) => { for (const [, , raw] of links(bit)) out.push(raw); return bit; });
  return [...new Set(out)];
}
// ...each with where it stands: [start, end, raw] - quoted first (its spaces belong to it), then bare ones not inside a quoted one (md.jsx links them)
export function links(bit) {
  const got = [];
  for (const m of bit.matchAll(QUOTED)) { const [p] = trimmed(m[2]); if (isPath(p)) got.push([m.index + 1, m.index + 1 + p.length, p]); }
  for (const m of bit.matchAll(BARE)) {
    const at = m.index + m[1].length, [p] = trimmed(m[2]);
    if (p.length > 2 && !got.some(([a, b]) => at >= a && at < b)) got.push([at, at + p.length, p]);
  }
  return got.sort((a, b) => a[0] - b[0]);
}
// ...AND A LINK THE AGENT WROTE TO ONE ("[Open the PDF](C:/Users/alex/Downloads/form.pdf)") IS ITS LINK: the markdown's own address check knows only the
// web, so it was emptied and drew as plain words. "/reports" stays the app's own address: a bare / is a path only where a home or temp folder starts it
const ON_DISK = new RegExp(`^(?:[A-Za-z]:[\\\\/]|~[\\\\/]|/(?:Users|home|tmp|private|var)/|(?:${HOMES})[\\\\/])`);
export const linkedPath = (href) => {
  let s = String(href ?? "").trim();
  try { s = decodeURIComponent(s); } catch { /* a stray % - read it as written */ }
  const file = /^file:\/+/i.test(s);
  if (file) s = s.replace(/^file:\/+/i, "").replace(/^(?![A-Za-z]:)/, "/");
  // ...with the line it means ("app.py:12", "app.py#L12") the file is still the file
  s = s.replace(/(\.[A-Za-z0-9]+)(?::\d+(?:[:-]\d+)?|#L\d+(?:-L?\d+)?)$/, "$1");
  return s.length > 3 && !/[\r\n]/.test(s) && (file || ON_DISK.test(s)) ? s : null;
};
// ...and an address with a space, a bracket or a backslash in it is no link to markdown ("[form](C:\\Users\\alex\\the form (1).pdf)" stood in the chat as
// typed): it is put in the <> markdown asks for, its words untouched, and nothing inside code is read
const LINKED = /(\[[^\]\n]*\]\()[ \t]*((?:file:\/+|[A-Za-z]:[\\/]|~[\\/]|\/|\.{0,2}[\\/]?[\w-])(?:[^()<>\n]|\([^()<>\n]*\))*?)[ \t]*\)/g;
export const bracketed = (text) => String(text ?? "").split(/(```[\s\S]*?(?:```|$)|`[^`\n]*`)/).map((x, i) => (i % 2 ? x
  : x.replace(LINKED, (all, head, to) => (/[ \\()]/.test(to) && !/["']$/.test(to) && (linkedPath(to) || besideIt(to)) ? `${head}<${to.replace(/\\/g, "/")}>)` : all)))).join("");
// a file named with no folder of its own ("report.pdf", "./charts/may.png"): the task's own, where its agent saves what it makes
export const besideIt = (href) => {
  let s = String(href ?? "").trim();
  try { s = decodeURIComponent(s); } catch { /* as written */ }
  s = s.replace(/\\/g, "/").replace(/^\.\//, "");
  return /^[\w(][^:#?<>|*\n]*\.[A-Za-z0-9]{1,5}$/.test(s) && !/(?:^|\/)\.\.?(?:\/|$)/.test(s) && !linkedPath(s) ? s : null;
};
export const PATH_SCHEME = "tq-path:";
export const pathOf = (href) => { const h = String(href ?? ""); if (!h.startsWith(PATH_SCHEME)) return null;
  try { return decodeURIComponent(h.slice(PATH_SCHEME.length)); } catch { return null; } };

const outsideCode = (s, f) => s.split(/(\x60[^\x60\n]*\x60)/).map((x, i) => (i % 2 ? x : f(x))).join("");

// THE SERVER'S WORD ON EACH, asked once per task and path: the paths a chat draws in one beat go in one request
const KNOWN = new Map(), WAIT = new Map();
export function lookup(post, tid, raw) {
  const k = `${tid}\n${raw}`;
  if (KNOWN.has(k)) return KNOWN.get(k);
  let w = WAIT.get(tid);
  if (!w) {
    w = { paths: new Set(), done: null };
    w.done = new Promise((res) => setTimeout(res, 30)).then(() => {
      WAIT.delete(tid);
      const paths = [...w.paths];
      return post(`/api/tasks/${tid}/local-path`, { paths }).then((r) => r?.data?.found || {}, () => ({}))
        .then((found) => { for (const p of paths) KNOWN.set(`${tid}\n${p}`, Promise.resolve(found[p] || null)); return found; });
    });
    WAIT.set(tid, w);
  }
  w.paths.add(raw);
  const got = w.done.then((found) => found[raw] || null);
  KNOWN.set(k, got);
  return got;
}
export const forget = () => { KNOWN.clear(); WAIT.clear(); };
