// Markdown, rendered. An agent-written report arrives as markdown - headings, a table of repos,
// bold star counts - and showing the SOURCE of that made a 106-line report unreadable. Report
// bodies only: an email that happens to contain an asterisk is not a document.
import React from "react";
import ReactMarkdown, { defaultUrlTransform } from "react-markdown";
import remarkGfm from "remark-gfm";
import { findAndReplace } from "mdast-util-find-and-replace";
import { Box } from "@mui/material";
import api from "./api.js";
import { linkOpened, linkOpener, linkOpening } from "./browserSplit.js";
import { BORDER, DIM, INK, PANEL, mono } from "./theme.jsx";

import { BARE_REF, cellLines, looksMd, refParts } from "./mdText.js";
import { appLink, linkRoad, openAppLink, ownPath, placeOnly, taskNum } from "./appLinks.js";
import { LOCAL, localFile, plainCitations } from "./taskOutputs.js";
import { PATH_SCHEME, besideIt, bracketed, isPath, linkedPath, links, lookup, pathOf } from "./localPaths.js";
import { CopyBlock } from "./CopyCorner.jsx";
import { attUrl, saveFile } from "./fileSave.js";
import { FileView, isPdf } from "./PublishedPages.jsx";
import { PictureDialog } from "./PictureView.jsx";
import ViewSpec, { WordsTable } from "./ViewSpec.jsx";
import { fencedView } from "./viewSpec.js";
import { useTableFit } from "./tableFit.js";
import { SkillNames } from "./skillNames.js";
import { named, skillHref } from "./skillLinks.js";
export { looksMd };

const TASK_LINK = /#task=(\d+)/;
// SOMEONE ELSE'S WORDS DRAW NO APP (the red team, 2026-11-24, T8b): a mail body that reads as markdown drew its ```view fence as the app's own
// card, its buttons live, and its link #new-task&kind=send&to=<them> opened a send ready-addressed. Inside an Outside - a message's body - a
// link to a page of ours opens only the page (placeOnly), and a fence is the text it is
const Outside = React.createContext(false);
// A WEB LINK IN A TASK'S CHAT OPENS IN THE TASK'S OWN BROWSER (the owner, 2026-12-01): a framed preview with a press to his own browser, twice, was "useless.
// if they do that it won't be sent back to taskuary" - his own Chrome, which neither Taskuary nor the agent sees. Inside a TaskLinks the press
// opens the page in a tab of the Chrome the task's agent drives (browserview.open_link), shown beside the chat; the server never opens the app's
// own address there, and a link to a page of ours still opens only that page, here (placeOnly, T8)
const TaskBrowser = React.createContext(null);
export const isWebLink = (h) => /^https?:\/\//i.test(String(h || "").trim());
const openLink = linkOpener((tid, url) => api.post(`/api/tasks/${tid}/browser/open`, { url }, { timeout: 0 }));
const opener = (tid) => (url) => (linkOpening(tid, url), openLink(tid, url))
  .then(() => linkOpened(), (e) => { linkOpening(tid, null); throw new Error(e?.response?.data?.detail || "the page did not open in the task's browser"); });
export function TaskLinks({ tid, children }) {
  const open = React.useMemo(() => (taskNum(tid) ? opener(taskNum(tid)) : null), [tid]);   // no task, no task browser: the link opens as the web does
  return <TaskBrowser.Provider value={open}>{children}</TaskBrowser.Provider>;
}
const fileName = (u) => { const n = String(u).split(/[?#]/)[0].split("/").pop() || "PDF"; try { return decodeURIComponent(n); } catch { return n; } };
// `onTask` (the chat's, by OnTask): a task link opens it as a press of its rail row does, and a bare ref keeps its own words
// ...handed down, never wrapped into a new `a` each render: a component made per render is a new element type, so every link in the words was
// thrown away and drawn again at each redraw - one taken between his press and its release went nowhere (rule-checks truth.links_open)
const OnTask = React.createContext(null);
const A = ({ href, children }) => {
  const onTask = React.useContext(OnTask);
  // ...A FILE OF THIS TASK'S, LINKED IN THE WORDS, IS THAT FILE (walk 20: [x.html](<C:/.../outputs/TQ-0003/x.html>) was emptied by the markdown's
  // URL check, and the empty link opened a second Taskuary): the road a path named in a code span takes (LocalPath), an emptied link its words
  const at = React.useContext(LocalFiles), lf = at && localFile(href, at.tid), named = pathOf(href);
  if (named != null) return at ? <HomePath tid={at.tid} raw={named}>{children}</HomePath> : <>{children}</>;
  if (lf) href = lf.url;
  // ...BY ITS ROAD (appLinks.linkRoad, the owner 2026-11-02): the web alone opens a new tab - the system browser, from the desktop window -
  // and the app's own address, written out whole or as a path, stays in the window like its #links
  const road = linkRoad(href), own = ownPath(href) || "", hash = own.includes("#") ? own.slice(own.indexOf("#")) : href;
  // ...A TASK LINK READS ITS OWN WORDS (design round 4, 2026-11-19: "I used the time you proposed in open TQ-0007 →" - the agent named the task
  // by its title, and the page put the number in its place): the words the answer gave it, the ref only where the ref is all it gave
  const m = road === "task" ? TASK_LINK.exec(hash || "") : null;
  // ...and a page of the app itself (appLinks.js): opened on the canvas here, never a new browser tab
  const outside = React.useContext(Outside);
  const page = road === "page" ? (outside ? placeOnly : (x) => x)(appLink(hash) || String(hash).trim()) : null;
  // ...and a file an agent made, as the Assistant links it (lookups.outputs_find): the Result's own Download - one tap saves it
  const file = road === "file";
  // ...SAVED where it is (fileSave.saveFile), never a new tab: the desktop window handed that tab to the system browser, and a file
  // moved or deleted since the link was written opened a raw 404 there - now it is a line beside the link
  const [err, setErr] = React.useState(""), [saved, setSaved] = React.useState(""), raw = file ? own : href;
  // ...A WEB LINK SAYS IT IS OPENING AT ONCE (his live app, 2026-12-06: "i click and nothing happens" - the task's browser took 5-8 s to open
  // its tab, and the link stood as if dead): the line beside it, as a saved file's, gone when the page is up
  // ...but a PDF is READ under the link, Download beside it (PublishedPages.FileView, the viewer every file opens in; the owner, 2026-11-04)
  const [view, setView] = React.useState(false), pdf = file && isPdf({ name: fileName(raw) });
  const browse = React.useContext(TaskBrowser), web = !!browse && road === "outside" && isWebLink(href);
  if (file) href = attUrl({ url: own }, true);
  else if (page && outside) href = page;
  if (!String(href ?? "").trim()) return <>{children}</>;
  return (<>
    <a href={href} target={road === "outside" ? "_blank" : undefined} data-tq-file-link={file ? "" : undefined} data-tq-web-link={web ? "" : undefined} aria-expanded={pdf ? view : undefined} data-tq-road={road} rel="noreferrer" style={{ color: "var(--tq-link, #55697a)", fontWeight: 600, textDecoration: "none" }}
      data-tq-task-link={m ? m[1] : undefined}
      onClick={(e) => {
        if (m) { e.preventDefault(); if (onTask) onTask(Number(m[1])); else openAppLink(`task=${m[1]}`); }
        else if (page) { e.preventDefault(); openAppLink(page); }
        else if (web) { e.preventDefault(); setErr(""); setSaved("opening in the task's browser…"); browse(String(href).trim()).then(() => setSaved(""), (x) => { setSaved(""); setErr(x.message); }); }
        else if (pdf) { e.preventDefault(); setView((v) => !v); }
        else if (file) { e.preventDefault(); setErr(""); setSaved(""); // ...in a browser its own download took it, and said nothing beside a link that stays as it was: "nothing opened" (the eleventh new user, 2026-12-31)
          saveFile({ url: raw }).then((x) => setSaved(x || "in your browser's downloads"), (x) => setErr(x.message)); }
      }}>
      {children}
    </a>
    {err && <span data-tq-file-error="" style={{ color: DIM, fontWeight: 400 }}> — {err}</span>}
    {saved && <span data-tq-file-saved="" style={{ color: DIM, fontWeight: 400 }}> — {saved}</span>}
    {view && <span data-tq-file-link-view="" style={{ display: "block" }}>
      <FileView file={{ url: raw, name: fileName(raw), preview: "pdf" }} onClose={() => setView(false)} /></span>}
  </>);
};

const sx = {
  // a URL or a path longer than the column breaks where it must; it ran past the chat's edge and was cut (2026-10-06)
  textAlign: "left", color: INK, fontSize: 13.5, lineHeight: 1.55, overflowWrap: "break-word",
  "& h1, & h2, & h3, & h4": { fontWeight: 600, color: INK, lineHeight: 1.3, mt: 1.4, mb: 0.5 },
  "& h1": { fontSize: 17 }, "& h2": { fontSize: 15, pb: 0.35, borderBottom: `1px solid ${BORDER}` }, "& h3, & h4": { fontSize: 13.5 },
  "& p": { m: 0, mb: 0.75 }, "& ul, & ol": { m: 0, mb: 0.75, pl: 2.5 }, "& li": { mb: 0.25 },
  // ...a task list's boxes ARE its bullets: a dot stood before every tick box
  "& .contains-task-list": { pl: 0.5 }, "& .task-list-item": { listStyle: "none" },
  "& code": { ...mono, fontSize: 12, bgcolor: PANEL, px: 0.5, borderRadius: 0.5 },
  // ...code to copy stands in a box of its own, tinted off the card it is on as a command's is (Artifact's code box)
  "& pre": { ...mono, fontSize: 12, lineHeight: 1.5, bgcolor: "var(--tq-inset, #f6f4f1)", border: `1px solid ${BORDER}`, borderRadius: 1.5, my: 1, px: 1.5, py: 1, overflowX: "auto" },
  "& pre code": { bgcolor: "transparent", p: 0 },
  // ...a name in a code span that is a link (his skill, skillLinks) reads as the link it is
  "& a code": { color: "inherit" },
  "& blockquote": { m: 0, mb: 0.75, pl: 1.25, borderLeft: `3px solid ${BORDER}`, color: DIM },
  "& hr": { border: 0, borderTop: `1px solid ${BORDER}`, my: 1 },
  // a wide table scrolls inside its own box; the panel never grows sideways
  "& .tbl": { overflowX: "auto", mb: 0.75 },
  // ...the words' own table only: a view drawn in the words (Pre, MdTable) keeps the view's look
  "& .tbl table": { borderCollapse: "collapse", fontSize: 12.5, minWidth: "100%" },
  // a cell never splits a word: an `anywhere` inherited from the card let the table shrink a column below its
  // longest word, so "11" stood on two lines and "JavaScript" broke after "JavaScri" (the owner, 2026-09-25).
  // break-word still breaks a word too long for any line; the table scrolls sideways in .tbl before that.
  "& .tbl th, & .tbl td": { border: `1px solid ${BORDER}`, px: 0.9, py: 0.45, textAlign: "left", verticalAlign: "top",
    overflowWrap: "break-word", wordBreak: "normal" },
  "& .ref": { whiteSpace: "nowrap" },
  "& .tbl th": { bgcolor: PANEL, fontWeight: 600, whiteSpace: "nowrap" },
  "& > :first-of-type": { mt: 0 }, "& > :last-child": { mb: 0 },
};

// A picture in markdown is never fetched: the text came from a model or a stranger, and loading it is a
// request to whatever server they named (the page's CSP refuses it too). It stays a link the owner can choose to open.
const Img = ({ src, alt }) => <A href={src}>{`[image${alt ? `: ${alt}` : ""}]`}</A>;

// A LOCAL PATH IS THE FILE (the owner, 2026-11-09: "this should be link"): inside a LocalFiles - a task's chat, {tid} - a whole path into that
// task's outputs folder (taskOutputs.localFile), in a code span or bare, is a link that opens it, and a picture is drawn small under it - a
// press opens it whole. Any other path stays the words it was: the server serves that folder alone (outputs.resolve)
export const LocalFiles = React.createContext(null);
const LocalPath = ({ f, children }) => {
  const [big, setBig] = React.useState(false), src = attUrl({ url: f.url });
  return (<>
    {/* ...a picture opens over the chat; any other file as a link to a file does (A: saved, a PDF read under it) */}
    {f.image ? <a href={src} data-tq-file-link="" onClick={(e) => { e.preventDefault(); setBig(true); }} style={{ color: "var(--tq-link, #55697a)", fontWeight: 600, textDecoration: "none" }}>
      <code data-tq-local-path={f.rel}>{children}</code></a>
      : <A href={f.url}><code data-tq-local-path={f.rel}>{children}</code></A>}
    {f.image && <span data-tq-local-picture="" style={{ display: "block", margin: "4px 0 6px" }}>
      <img src={src} alt={f.name} loading="lazy" decoding="async" onClick={() => setBig(true)} title="Open it whole"
        style={{ maxWidth: "100%", maxHeight: 220, objectFit: "contain", cursor: "zoom-in", border: `1px solid ${BORDER}`, borderRadius: 4, background: "#fff" }} /></span>}
    {f.image && <PictureDialog file={big ? { url: f.url, name: f.name, path: f.rel } : null} onClose={() => setBig(false)} />}
  </>);
};
// ...AND A PATH ON HIS COMPUTER ANYWHERE ELSE (localPaths.js): a link once the server says it is there - its click shows it in Explorer, Finder or
// the file manager, the file selected, and says so on the link; until then, and where it is not there, the words it was
const HomePath = ({ tid, raw, children }) => {
  const [got, setGot] = React.useState(null), [said, setSaid] = React.useState("");
  React.useEffect(() => { let on = true; lookup(api.post, tid, raw).then((f) => on && setGot(f)); return () => { on = false; }; }, [tid, raw]);
  if (!got) return <>{children}</>;
  const open = (e) => { e.preventDefault(); setSaid("");
    api.post(`/api/tasks/${tid}/local-path`, { open: raw }).then((r) => setSaid(r.data?.opened ? (got.folder ? "opened in your file manager" : "shown in your file manager") : r.data?.note || ""),
      (x) => setSaid(x?.response?.data?.detail || "it did not open")); };
  return (<>
    <a href={`file://${got.path}`} onClick={open} title={got.path} data-tq-home-path={got.folder ? "folder" : "file"}
      style={{ color: "var(--tq-link, #55697a)", fontWeight: 600, textDecoration: "none" }}>{children}</a>
    {said && <span data-tq-home-path-said="" style={{ color: DIM, fontWeight: 400 }}> — {said}</span>}
  </>);
};
const Code = ({ children, node, ...rest }) => {
  const at = React.useContext(LocalFiles), kids = React.Children.toArray(children);
  const f = at && kids.length === 1 && typeof kids[0] === "string" ? localFile(kids[0], at.tid) : null;
  if (f) return <LocalPath f={f}>{children}</LocalPath>;
  const outside = React.useContext(Outside), raw = at && !outside && kids.length === 1 && typeof kids[0] === "string" && isPath(kids[0]) ? kids[0].trim() : null;
  return raw ? <HomePath tid={at.tid} raw={raw}><code {...rest}>{children}</code></HomePath> : <code {...rest}>{children}</code>;
};

// ...ONE CELL RENDERER, a head's and a row's: its refs kept whole, and a <br> written in it a line break (mdText.cellLines)
const keepRefs = (kids) => React.Children.map(kids, (k) => typeof k !== "string" ? k
  : cellLines(k).flatMap((l, j) => [...(j ? [<br key={`b${j}`} />] : []), ...refParts(l).map((p, i) => i % 2 ? <span key={`${j}.${i}`} className="ref">{p}</span> : p)]));
const cell = (T) => ({ children, node, ...rest }) => <T {...rest}>{keepRefs(children)}</T>;
const Td = cell("td"), Th = cell("th");

// ...a code block - a command, a prompt to paste somewhere - copies at its corner (CopyCorner); one that is a view (viewSpec.fencedView) is
// drawn by the view's own renderer, the road a `show` call takes, so a chart in an answer is a chart wherever answers are drawn
const textOf = (n) => (n?.type === "text" ? n.value : (n?.children || []).map(textOf).join(""));
const Pre = ({ children, node, ...rest }) => { const src = textOf(node), outside = React.useContext(Outside);
  const view = React.useMemo(() => (outside ? null : fencedView(src)), [src, outside]);
  if (view) return <ViewSpec spec={view} />;
  return <CopyBlock text={src.replace(/\n$/, "")}><pre {...rest}>{children}</pre></CopyBlock>; };

// ...A LINE BREAK IS A LINE BREAK (the owner, 2026-11-24: an end-of-day brief's five items, one a line, ran together as one paragraph): Markdown
// reads a single newline as a space, a chat never does - every line written stands as written, in an answer, a report and a brief alike
const remarkBreaks = () => (tree) => findAndReplace(tree, [/\r?\n|\r/g, () => ({ type: "break" })]);
const PLUGINS = [remarkGfm, remarkBreaks];

// ...and one line of it, inline: a brief's bullet keeps its bold and its links without a paragraph around them
const Bare = ({ children }) => <>{children}</>, LINE = { a: A, img: Img, p: Bare };
export const MdLine = ({ text }) => (
  <ReactMarkdown remarkPlugins={PLUGINS} components={LINE}>{plainCitations(text || "")}</ReactMarkdown>
);
// ...every table fits by the one rule (tableFit.js): its frame widens, then its font steps down, then it wraps at words, then it scrolls
// ...ONE TABLE FOR EVERY FILE: a markdown table and a sheet (PublishedPages) keep their columns and scroll in their card by the one rule (tableFit.js)
// ...its columns of numbers right-aligned in tabular figures, as a view's are (tableFit.markNums; docs/CARD-DESIGN.md rule 8: a workbook's amounts
// stood left under their head, 250.5 over 1002)
export const FitTable = ({ children }) => { const ref = React.useRef(null); useTableFit(ref, [children], true); return <div className="tbl" ref={ref}><table>{children}</table></div>; };
// ...IN A TASK'S CHAT, AN AGENT'S TABLE IS DRAWN AS A VIEW'S (ViewSpec.WordsTable): one table, whether it was written or shown
const MdTable = ({ children }) => { const at = React.useContext(LocalFiles), outside = React.useContext(Outside);
  return at && !outside ? <WordsTable>{children}</WordsTable> : <FitTable>{children}</FitTable>; };
// ...LINKS ARE ADDED, THE WORDS NEVER CHANGE (the owner, 2026-12-10: "You can add links ... but never change the agent output"): on the parsed
// words, never their source - a path, a file of the task, a skill of his and a task's ref named in the prose are made links (a file a code span),
// each holding its words exactly as written. A code block, a code span and a link are never read, so a path in a fence stays byte for byte
const span = (s, e, node) => [s, e, node];
const text = (value) => ({ type: "text", value });
const link = (url, value) => ({ type: "link", url, children: [text(value)] });
function finders({ tid, paths, skills, refs }) {
  const out = [];
  if (tid != null) out.push((v) => [...v.matchAll(LOCAL)].map((m) => { const p = m[0].replace(/[.,;:!?*_]+$/, "");
    return localFile(p, tid) ? span(m.index, m.index + p.length, { type: "inlineCode", value: p }) : null; }));
  if (paths) out.push((v) => links(v).map(([a, b, raw]) => span(a, b, link(`${PATH_SCHEME}${encodeURIComponent(raw)}`, raw))));
  const re = skills?.length ? named(skills) : null, slugs = new Set((skills || []).map((b) => b.slug));
  if (re) out.push((v) => [...v.matchAll(re)].map((m) => { const n = m[3] || m[5], a = m.index + (m[2] ? m[2].length : 0);
    return n && slugs.has(n) ? span(a, a + n.length, link(skillHref(n), n)) : null; }));
  if (refs) out.push((v) => [...v.matchAll(BARE_REF)].map((m) => span(m.index, m.index + m[0].length, link(`#task=${m[1]}`, m[0]))));
  return out;
}
const remarkLinked = (opts) => (tree) => {
  const find = finders(opts), slugs = new Set((opts.skills || []).map((b) => b.slug));
  const walk = (n) => {
    if (!n.children || n.type === "link" || n.type === "linkReference") return;
    n.children = n.children.flatMap((c) => {
      if (c.type === "inlineCode" && slugs.has(c.value)) return [{ type: "link", url: skillHref(c.value), children: [c] }];
      if (c.type !== "text") { walk(c); return [c]; }
      const got = [];
      for (const f of find) for (const x of f(c.value)) if (x && !got.some(([a, b]) => x[0] < b && x[1] > a)) got.push(x);
      if (!got.length) return [c];
      got.sort((a, b) => a[0] - b[0]);
      const parts = []; let at = 0;
      for (const [a, b, node] of got) { if (a > at) parts.push(text(c.value.slice(at, a))); parts.push(node); at = b; }
      if (at < c.value.length) parts.push(text(c.value.slice(at)));
      return parts;
    });
  };
  walk(tree);
};
const COMPONENTS = { a: A, img: Img, td: Td, th: Th, pre: Pre, code: Code, table: MdTable };
// ...`rest`: what the box says of itself (data-tq-words: the agent's own words in its turn, as the screen's rules read them)
export const Md = /* @__PURE__ */ React.memo(({ text: said, onTask = null, outside = false, boxRef = null, ...rest }) => {
  const at = React.useContext(LocalFiles), within = React.useContext(Outside), skills = React.useContext(SkillNames);
  // ...his skills, paths on his computer and a file of the task, in an agent's words - never in someone else's (Outside)
  const own = !outside && !within;
  const linked = [remarkLinked, { tid: at?.tid, paths: !!at && own, skills: own ? skills : null, refs: !!onTask }];
  return (
  <Outside.Provider value={outside || within}><OnTask.Provider value={onTask}><Box ref={boxRef} sx={sx} className="tq-md" {...rest}>
    <ReactMarkdown remarkPlugins={[...PLUGINS, linked]} urlTransform={(u) => (at && (localFile(u, at.tid) || pathOf(u) != null) ? u : at && own && linkedPath(u) ? `${PATH_SCHEME}${encodeURIComponent(linkedPath(u))}`
      : at && own && besideIt(u) ? `/outputs/TQ-${at.tid}/${besideIt(u).split("/").map(encodeURIComponent).join("/")}` : defaultUrlTransform(u))}
      components={COMPONENTS}>
      {/* a Codex citation marker reads as the file's name wherever an answer is shown (taskOutputs.js) */}
      {at && own ? bracketed(plainCitations(said || "")) : plainCitations(said || "")}
    </ReactMarkdown>
  </Box></OnTask.Provider></Outside.Provider>
  );
});
