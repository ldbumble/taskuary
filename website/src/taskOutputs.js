// The files an agent made for its task (taskuary/outputs.py: <home>/scratch/outputs/TQ-nnnn/), found where an answer names them.
// A Codex researcher's answer carried its own `:codex-file-citation{path="..."}` marker, printed raw, and asked to send the file it
// wrote a link to http://127.0.0.1:7787/outputs/TQ-0017/<file> - a route the server never had. Each of those - the marker, a link or
// a bare path into THIS task's folder - becomes a file the owner can preview and download, through /api/task-outputs. A path into
// anywhere else is left as plain text: never a link, never served.

import { deliveryFiles } from "./replyDelivery.js";

const CITE = /:{1,2}codex-file-citation\{([^}]*)\}/g;
const LINK = /\[([^\]\n]*)\]\(\s*<?([^)\s>]+)>?(?:\s+"[^"]*")?\s*\)/g;
const STOP = "[^\\s`'\"<>()\\[\\]]";
const BARE = new RegExp(`(?:https?://(?:127\\.0\\.0\\.1|localhost|\\[::1\\])(?::\\d+)?/outputs/TQ-\\d+/${STOP}+`
  + `|(?:file:/+)?(?:[A-Za-z]:)?${STOP}*?[\\\\/]scratch[\\\\/]outputs[\\\\/]TQ-\\d+[\\\\/]${STOP}+)`, "gi");
const ADDRESS = /^(?:https?:\/\/(?:127\.0\.0\.1|localhost|\[::1\])(?::\d+)?)?\/outputs\/TQ-0*(\d+)\/(.+)$/i;
const ON_DISK = /(?:^|\/)scratch\/outputs\/TQ-0*(\d+)\/(.+)$/i;

export const baseName = (p) => String(p || "").replace(/\\/g, "/").split("/").filter(Boolean).pop() || String(p || "");
// THE STATIC DEMO CARRIES ITS OWN BYTES (demo_fixtures.mjs): taskuary.com/demo has no server behind /api/task-outputs, so a picture or a PDF
// the recorded agent made rides in the recording as a data: address, put here by demoApi.js - its post's chart draws there too
export const STATIC_OUTPUTS = {};
export const outputUrl = (tid, rel) => STATIC_OUTPUTS[`${Number(tid)}/${rel}`]
  || `/api/task-outputs/${Number(tid)}/${String(rel).split("/").map(encodeURIComponent).join("/")}`;

// {tid, rel} for an address or a path into any task's outputs folder, or null. rel is a name inside the folder - no `..`, no drive
// ...and only an ADDRESS is decoded (a URL, or any markdown link's target: `link`), its query and fragment cut first. A path on disk
// is its name as written - "TQ-0012 % Collected v9.xlsx" or "Q3 #2.xlsx" is a real name, and decoding it, or cutting at its '#',
// named a file that is not there
const URLISH = /^(?:https?:|file:|\/outputs\/)/i;
export function parseOutput(raw, link = false) {
  let s = String(raw || "").trim();
  if (link || URLISH.test(s)) {
    s = s.replace(/^(https?:\/\/[^/]*)?(\/outputs\/[^?#]*)[?#].*$/i, "$1$2");
    try { s = decodeURIComponent(s); } catch { /* a stray % - read it as written */ }
  }
  s = s.replace(/\\/g, "/").replace(/^file:\/+/i, "");
  let m = ADDRESS.exec(s);
  const rel = m ? m[2] : (m = ON_DISK.exec(s)) && m[2];
  if (!m || !rel || rel.split("/").some((p) => !p || p === "." || p === ".." || p.includes(":"))) return null;
  return { tid: Number(m[1]), rel };
}
export const outputOf = (raw, tid) => { const o = parseOutput(raw); return o && tid != null && o.tid === Number(tid) ? o.rel : null; };

const PREVIEW = { xlsx: "sheet", xlsm: "sheet", csv: "table", pdf: "pdf", png: "picture", jpg: "picture", jpeg: "picture", gif: "picture",
  webp: "picture", md: "text", txt: "text", json: "text", log: "text", tsv: "text", svg: "page", html: "page", htm: "page", docx: "document", pptx: "document",
  mp4: "video", m4v: "video", webm: "video", mov: "video", mp3: "audio", wav: "audio", m4a: "audio", ogg: "audio" };
const TYPES = { csv: "text/csv", md: "text/markdown", txt: "text/plain", json: "application/json", log: "text/plain", tsv: "text/plain",
  pdf: "application/pdf", png: "image/png", jpg: "image/jpeg", jpeg: "image/jpeg", gif: "image/gif", webp: "image/webp",
  svg: "image/svg+xml", html: "text/html", htm: "text/html", mp4: "video/mp4", m4v: "video/mp4", webm: "video/webm", mov: "video/quicktime",
  mp3: "audio/mpeg", wav: "audio/wav", m4a: "audio/mp4", ogg: "audio/ogg" };
const ext = (name) => (/\.([a-z0-9]+)$/i.exec(name || "")?.[1] || "").toLowerCase();

// A LOCAL PATH IN AN AGENT'S WORDS IS THE FILE, where the app may serve it (the owner, 2026-11-09: three bare screenshot paths in a coding turn -
// "this should be link"): a whole path, Windows or POSIX, into THIS task's outputs folder is {rel, name, url, image} - a picture drawn small
// (md.jsx LocalPath), anything else a link through /api/task-outputs. Any other path - a CLI's temp scratchpad, another task's folder, a
// key file - is null and stays plain text: the agent's `show` tool copies a file from its own scratch onto the task instead
const IMAGE = new Set(["png", "jpg", "jpeg", "gif", "webp", "svg"]);
const WHOLE = /^(?:file:\/+)?(?:[A-Za-z]:[\\/]|\\\\|\/)\S/;
// ...WHICHEVER WAY ITS ADDRESS WAS WRITTEN: a markdown link carries `C:\...` as `C:%5C...` (walk 21: the link was plain words)
const unescaped = (s) => { try { return /%[0-9a-f]{2}/i.test(s) ? decodeURIComponent(s) : s; } catch { return s; } };
export const localFile = (raw, tid) => {
  const s = unescaped(String(raw || "").trim());
  if (!WHOLE.test(s) || /[\n\x60]/.test(s)) return null;
  const rel = outputOf(s, tid);
  return rel ? { rel, name: baseName(rel), url: outputUrl(tid, rel), image: IMAGE.has(ext(rel)) } : null;
};
// ...and one named bare in the words is put in a code span, for that span to be drawn as the file (outside code spans and a link's own
// address - `[x](<C:/...>)` is a link already, md.jsx's A)
const LOCAL = new RegExp(`(?:file:/+)?(?:[A-Za-z]:[\\\\/]|/)${STOP}*?[\\\\/]scratch[\\\\/]outputs[\\\\/]TQ-\\d+[\\\\/]${STOP}+`, "gi");
const LINKED = /(\]\(<[^>\n]*>\)|\]\([^)\s]*\))/;
export const codeLocalPaths = (text, tid) => outsideCode(String(text ?? ""), (bit) => bit.split(LINKED).map((x, i) => i % 2 ? x : x.replace(LOCAL, (all) => {
  const tail = /[.,;:!?*_]+$/.exec(all)?.[0] || "", path = all.slice(0, all.length - tail.length);
  return localFile(path, tid) ? `\x60${path}\x60${tail}` : all;
})).join(""));

// the row the page draws for a file an answer named: the server's own row when the task's listing has it (outputs.row), else one
// built from the name, marked `missing` once the listing is known and the file is not in it
export function outputRow(tid, rel, listed) {
  const known = (listed || []).find((r) => r.path === rel);
  if (known) return known;
  const name = baseName(rel), e = ext(name);
  return { id: `output:${rel}`, name, path: rel, kind: "output", content_type: TYPES[e] || "", preview: PREVIEW[e] || null,
    url: outputUrl(tid, rel), missing: Array.isArray(listed) };
}

// a citation marker, wherever it is shown, as the file's name - the raw marker is Codex's plumbing, not words for the owner
export const plainCitations = (text) => String(text ?? "").replace(CITE, (_, attrs) => {
  const p = /path\s*=\s*"([^"]*)"/.exec(attrs)?.[1];
  return p ? `\`${baseName(p)}\`` : "";
});

// {text, files}: the answer with every reference to THIS task's outputs taken out of the words (its name stays where it was
// said), and the names inside the folder, in order, once each - for the chips drawn under it
// run `f` on the words between code spans only: a path or a name already in backticks is left exactly as it is
const outsideCode = (s, f) => s.split(/(\x60[^\x60\n]*\x60)/).map((x, i) => (i % 2 ? x : f(x))).join("");

export function outputRefs(text, tid, listed) {
  const files = [], add = (rel) => { if (!files.includes(rel)) files.push(rel); };
  let out = String(text ?? "");
  // a name WITH SPACES ("Open tasks 2026-11-02.xlsx"), written as a bare path: BARE stops at the first space, so the page drew a file
  // called "Open" that was not there and left "tasks 2026-11-02.xlsx**" in the words (stress test 2026-11-02). The task's own listing
  // knows the whole name - those are found first, longest first, so a shorter name inside a longer one never takes its place
  const spaced = (listed || []).map((r) => r.path).filter((rel) => /\s/.test(rel || "")).sort((a, b) => b.length - a.length);
  for (const rel of spaced) {
    const name = rel.split("/").map((p) => p.replace(/[.*+?^${}()|[\]\\]/g, "\\$&")).join("[\\\\/]");
    const at = new RegExp(`(?:file:/+)?(?:[A-Za-z]:)?${STOP}*?[\\\\/]scratch[\\\\/]outputs[\\\\/]TQ-0*${Number(tid)}[\\\\/]${name}`, "gi");
    out = out.replace(at, (all) => { add(rel); return `${/^[*_]+/.exec(all)?.[0] || ""}\`${baseName(rel)}\``; });
  }
  out = out.replace(CITE, (_, attrs) => {
    const p = /path\s*=\s*"([^"]*)"/.exec(attrs)?.[1];
    const rel = p && outputOf(p, tid);
    if (rel) { add(rel); return ""; }
    return p ? `\`${p}\`` : "";
  });
  out = out.replace(LINK, (all, label, href) => {
    const at = parseOutput(href, true);
    if (!at) return all;
    if (at.tid === Number(tid)) add(at.rel);
    // ...and a link into another task's folder is no link at all: its words, nothing to click into a 404 or a neighbour's file
    return label.trim() || baseName(at.rel);
  });
  // ...and a path in bold or italics keeps its marks OUTSIDE it: "**C:\\...\\report.xlsx**" named a file "report.xlsx**" that was not there
  out = out.replace(BARE, (all, at0, whole) => {
    const lead = /^[*_]+/.exec(all)?.[0] || "", tail = /[.,;:!?*_]+$/.exec(all)?.[0] || "", path = all.slice(lead.length, all.length - tail.length);
    const at = parseOutput(path);
    if (!at) return all;
    // ...a path the agent put in backticks is its name in those backticks - wrapped again it read ```name``` (the product audit, 2026-11-08)
    const coded = whole[at0 - 1] === "\x60";
    if (at.tid === Number(tid)) { add(at.rel); return coded ? `${baseName(at.rel)}${tail}` : `${lead}\`${baseName(at.rel)}\`${tail}`; }
    return `${lead}\`${path}\`${tail}`;
  });
  // ...THE TASK'S FOLDER, named bare, is a code span too - the chat makes that one a link that opens it on this computer (the owner,
  // 2026-11-06: "clickable links in the agent to local desktop for where it saves items"); and a file of its own folder named bare in
  // the words ("- Private balance audit.xlsx") reads as that file, which the chat opens at a press. Only OUTSIDE code spans, and only
  // names the listing has, longest first
  const folder = new RegExp(`(?:[A-Za-z]:)?(?:[\\\\/]${STOP}*?)?[\\\\/]scratch[\\\\/]outputs[\\\\/]TQ-0*${Number(tid)}[\\\\/]?(?=$|[\\s.,;:!?)*_])`, "gim");
  const names = [...(listed || [])].sort((a, b) => baseName(b.path).length - baseName(a.path).length);
  out = outsideCode(out, (bit) => {
    bit = bit.replace(folder, (path) => `\x60${path}\x60`);
    for (const r of names) {
      const n = baseName(r.path).replace(/[.*+?^${}()|[\]\\]/g, "\\$&");
      bit = outsideCode(bit, (b2) => b2.replace(new RegExp(`(^|[^\\w./\\\\-])(${n})(?![\\w])`, "gm"), (all, lead, name) => { add(r.path); return `${lead}\x60${name}\x60`; }));
    }
    return bit;
  });
  // ...and a line that is nothing but one of its files is that file's card, drawn under the answer - never its name again on a line of its
  // own (the product audit, 2026-11-08: the picture's whole path stood alone over the post card)
  const own = new Set(files.map(baseName));
  out = out.replace(/^[ \t]*[*_]*\x60([^\x60\n]+)\x60[*_]*[ \t.]*$/gm, (line, n) => (own.has(n) ? "" : line));
  // a marker on a line of its own leaves no empty line behind
  return { text: out.replace(/\n[ \t]*\n(?:[ \t]*\n)+/g, "\n\n").trim(), files };
}

// ONE FILE, ONE CARD: a file the answer names AND showed ([[TASKUARY-SHOW]]) is the same file twice - its output row from the path in
// the words, and the copy the turn kept - and the owner saw two cards for one picture ("why are there 2 of them? looks broken").
// The named row stays (Preview, Download, its size) and opens as the shown one did; the copy is drawn only when the words never named it.
// ...and a file shown twice in one turn is drawn once, the last showing (the walk, 2026-11-18: one picture shown beside an X draft and again
// beside a Reddit draft stood twice over the cards)
export function shownOnce(cited, shown) {
  const names = new Set((cited || []).map(baseName)), all = shown || [], seen = new Set(all.map((p) => p.name));
  const last = (p, i) => all.findLastIndex((q) => q.name === p.name) === i;
  return { isShown: (rel) => seen.has(baseName(rel)), rest: all.filter((p, i) => !names.has(p.name) && last(p, i)) };
}

// A FILE IS IN THE TURN THAT MADE IT, OR NOT IN THE CHAT (the owner, 2026-11-13: nothing is pinned at the chat's foot): one the server named no
// turn of this list for (`by`) goes to the turn at work when it was written - begun by then, not ended more than a second before - as the
// work card goes to its turn (landing.landingTurn). One no turn was at work for keeps `by` null: no turn owns it, and it stays in the
// task's files (Email someone, the task's folder), never a row under the conversation
const secs = (s) => (typeof s === "number" ? s : +new Date(String(s || "").replace(" ", "T")) / 1000);
export const placeMade = (listed, turns) => {
  const ts = (turns || []).map((t) => ({ key: t.answer || t.id, from: t.started ?? secs(t.at), to: t.ended })), keys = new Set(ts.map((t) => t.key));
  const madeIn = (at) => { const s = secs(at); return Number.isFinite(s) ? ts.filter((t) => t.from <= s + 1 && (t.to == null || t.to + 1 >= s)).at(-1)?.key ?? null : null; };
  // ...and one handed over (`after`, outputs.hand) is in the turn its maker is, placed the same way
  const place = (r, k) => (keys.has(r[k]) ? {} : { [k]: madeIn(r.at || r.created_at) });
  return (listed || []).map((r) => ({ ...r, ...place(r, "by"), ...(r.handed ? place(r, "after") : {}) }));
};

// ONE OF EACH THING IT MADE (the owner, 2026-10-28: "it looks like it created a million attachments. Agents should not create lists of
// lists of attachments unless specifically asked"). The same rule as outputs.deliverables - keep the two alike: a FAMILY is one name with
// its version marks off (v2, _final, (1), a timestamp) and only its newest is listed, the rest `earlier` on it. Never dropped: reachable.
const VER = /(?:[ _.-]+(?:v|ver|version|rev)[ _.-]?\d+|[ _.-]+(?:final|draft|copy|old|new|latest|updated|edited|revised)|[ _.-]*\(\d+\)|[ _.-]+\d{8}(?:[ _T-]?\d{4,6})?|[ _.-]+\d{4}-\d\d-\d\d(?:[ _T-]?\d\d[-.]?\d\d(?:[-.]?\d\d)?)?)+$/i;
export function family(name) {
  const b = baseName(name).toLowerCase(), i = b.lastIndexOf("."), stem = i > 0 ? b.slice(0, i) : b, x = i > 0 ? b.slice(i) : "";
  return (stem.replace(VER, "").replace(/^[ _.-]+|[ _.-]+$/g, "") || stem).replace(/[ _.-]+/g, " ") + x;
}
// {made}, newest first - every file is in it: NOTHING AN AGENT MADE IS HIDDEN (the owner, 2026-11-15, of a query saved as a file and folded
// away as the agent's own scratch: "this has nothing to do with sql, anything an agent creates should not be hidden of course"). No list of
// extensions, folders or names says what he may see: a helper script stands in the list with the workbook it built
export const deliverables = (rows) => {
  const by = new Map(), made = [], at = (r) => String(r?.at || r?.created_at || "");
  for (const r of [...(rows || [])].sort((a, b) => at(b).localeCompare(at(a)))) {
    const k = family(r.name || r.path), kept = by.get(k);
    if (kept) kept.earlier.push(r);
    else { const n = { ...r, earlier: [] }; by.set(k, n); made.push(n); }
  }
  return { made };
};

// EACH TURN SHOWS THE FILE AS IT MADE IT (the owner, 2026-11-07: "same file with revisions"): turn 1 named the table a later turn rewrote in
// place, and drew the newest one under words about the old. `versions` (outputs.turn_versions) are earlier turns' own copies, `turn` the
// answer each belongs to: that turn reads its own, every other turn - the newest among them - the file as it is now
export const forTurn = (listed, versions, id) => {
  const mine = new Map((versions || []).filter((v) => v.turn === id).map((v) => [v.path, v]));
  if (!mine.size) return listed || [];
  const out = (listed || []).map((r) => mine.get(r.path) || r);
  return [...out, ...[...mine.values()].filter((v) => !out.includes(v))];
};

// WHAT A TURN HANDS OVER, IN THE TURN (the owner, 2026-11-05: "the post and images are as artifacts separate not inline???"): the files its words
// or its summary name - each thing once, the newest of a family, whatever its kind - less `skip` (what a card carries: `carried`). A FILE IT ONLY
// MADE IS NOT DRAWN (the owner's live task, 2026-11-25: "it should work through what it needs and action cards, not a bunch of artifacts"): a
// script's charts and a drafts file stood beside the cards that carried them - what it made is in the task's files; what it handed over with
// `show` (`after`, outputs.hand) is drawn here, several as one artifact. A FILE ANOTHER TURN MADE IS DRAWN THERE, never under every answer that
// names it (the walk, 2026-11-18): `by`
export const turnFiles = ({ listed = [], id, words = "", did = "", tid, skip = [] } = {}) => {
  const no = new Set([...(skip || [])].map(baseName)), by = new Map(), handed = new Set();
  // ...what it handed over (show) - drawn whatever card carries it after (round 29a: it vanished while its step said "Showed you"; locked rule 10)
  for (const r of (listed || []).filter((x) => x?.after != null && x.after === id)) { by.set(r.path, r); handed.add(r.path); }
  // ...named by its path, or by its name alone in a code span (`tools.md`) - in the listing's order
  const said = `${words || ""}\n${did || ""}`, refs = outputRefs(said, tid, listed).files;
  const named = new Set([...refs, ...(listed || []).filter((r) => r?.path && said.includes(`\`${baseName(r.path)}\``)).map((r) => r.path)]);
  for (const rel of [...(listed || []).map((r) => r?.path).filter((p) => named.has(p)), ...refs]) {
    const r = by.has(rel) ? null : outputRow(tid, rel, listed);
    if (r && (r.by == null || r.by === id)) by.set(rel, r);
  }
  // ...a named file's earlier versions this turn made ride on it, as its history
  const fams = new Set([...by.values()].map((r) => family(r.name || r.path)));
  for (const r of listed || []) if (r?.by === id && fams.has(family(r.name || r.path)) && !by.has(r.path)) by.set(r.path, r);
  return deliverables([...by.values()].filter((r) => (handed.has(r.path) || !no.has(baseName(r.path || r.name))) && !r.missing)).made;
};

// ...AND WHAT ONE CALL HANDED IS ONE ARTIFACT: a turn's files by the `show` call that handed each (`call`, outputs.call_of), in the order they
// stand; the ones its words only name are one group, as they were
export const fileGroups = (files) => {
  const by = new Map();
  for (const f of files || []) { const k = f.handed ? f.call ?? -1 : "named"; by.set(k, [...(by.get(k) || []), f]); }
  return [...by.values()];
};

// ONE THING, ONE PLACE (the owner, 2026-11-23: "images that are connected to text don't make it 2 artifacts but one"): a file an item the chat
// sets down carries - a post's picture, an email's attachments - is drawn in that item only, never again as a file or a shown page of a turn.
// The names the chat's cards own (`rows`: their review rows); turnFiles' `skip` and the shown pages read it. A file only words name stays a file
export const carried = (rows) => new Set((rows || []).flatMap((r) => [r?.post?.image, ...deliveryFiles(r).map((f) => f.path || f.name)])
  .filter(Boolean).map(baseName));

// A PICTURE OR A VIDEO AT ITS OWN SHAPE (the owner, 2026-11-18: "images should be able to render however the agent wants it"; 2026-11-23: an
// upright video stood in a 16:9 frame the chat's whole width): its pixels, read by the server off the file (outputs.pixels), reserve its room
// before it loads. `media`: as wide as it is, never wider than its card, never taller than MEDIA_H - its height follows its own ratio. `box`: the
// card around it hugs it, in the turn's reading column (--tq-turn-item, appTheme.css), and keeps room for its name and Download.
// null where they are not known: that one keeps the fixed room (publishedPages.css)
export const MEDIA_H = "min(60vh, 560px)";   // ...the window's height, and never a whole tall monitor's
export const mediaFit = (f) => {
  const [w, h] = Array.isArray(f?.dims) ? f.dims : [];
  if (!(w > 0 && h > 0)) return null;
  const own = `min(${w}px, calc(${MEDIA_H} * ${w} / ${h}))`;
  return { media: { width: `min(100%, ${own})`, height: "auto", aspectRatio: `${w} / ${h}` },
    box: { width: `min(100%, var(--tq-turn-item), max(260px, ${own}))` } };
};

// A TABLE OR A PAGE OF WORDS AT ITS OWN HEIGHT (round 36: a 4-row CSV stood in the turn's fixed 360px file body, 221px of it blank): its lines,
// counted by the server (outputs.lines), reserve its room before it loads - a table's rows, a page's lines - never more than the turn's file body
// (FILE_H), past which it scrolls inside, as a long one always did. null where they are not known: that one waits in the fixed body
export const FILE_H = "min(60vh, 360px)";
const PER_LINE = { table: 27.8, md: 17 }, EDGE = { table: 1, md: 21 };
export const linesFit = (f, how) => { const n = Number(f?.lines);
  return n > 0 && PER_LINE[how] ? `min(${FILE_H}, ${Math.ceil(n * PER_LINE[how] + EDGE[how])}px)` : null; };

// WHAT A FILE IS, IN ONE WORD, AND WHAT A TURN'S FILES ARE TOGETHER (the owner, 2026-11-24: "it put in 9 files as cards? it should combine them"):
// one word per kind, read off its name; the group's label a plain count - "9 workbooks" where all are one kind, "3 files" where they are not
const KIND = { sheet: "workbook", table: "table", pdf: "PDF", picture: "picture", text: "text file", page: "page", document: "document", video: "video", audio: "recording" };
export const fileKind = (f) => KIND[PREVIEW[ext(f?.name || f?.path)] || f?.preview] || "file";
export const filesLabel = (files) => {
  const fs = files || [], ks = new Set(fs.map(fileKind)), k = ks.size === 1 ? [...ks][0] : "file";
  return `${fs.length} ${fs.length === 1 ? k : `${k}s`}`;
};
export const sizeWords = (b) => !(b >= 0) ? "" : b < 1024 ? `${b} B` : b < 1048576 ? `${Math.round(b / 1024)} KB` : `${(b / 1048576).toFixed(1)} MB`;
