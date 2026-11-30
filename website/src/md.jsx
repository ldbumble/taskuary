// Markdown, rendered. An agent-written report arrives as markdown - headings, a table of repos,
// bold star counts - and showing the SOURCE of that made a 106-line report unreadable. Report
// bodies only: an email that happens to contain an asterisk is not a document.
import React from "react";
import ReactMarkdown, { defaultUrlTransform } from "react-markdown";
import remarkGfm from "remark-gfm";
import { findAndReplace } from "mdast-util-find-and-replace";
import { Box, Button, Dialog, DialogContent, DialogTitle, IconButton } from "@mui/material";
import CloseIcon from "@mui/icons-material/Close";
import { BORDER, DIM, INK, PANEL, mono } from "./theme.jsx";

import { linkRefs, looksMd, refParts } from "./mdText.js";
import { appLink, linkRoad, openAppLink, ownPath, placeOnly } from "./appLinks.js";
import { codeLocalPaths, localFile, plainCitations } from "./taskOutputs.js";
import CopyCorner from "./CopyCorner.jsx";
import { attUrl, saveFile } from "./fileSave.js";
import { FileView, isPdf } from "./PublishedPages.jsx";
import { PictureDialog } from "./PictureView.jsx";
import ViewSpec from "./ViewSpec.jsx";
import { fencedView } from "./viewSpec.js";
import { useOverlay } from "./overlays.js";
import { useTableFit } from "./tableFit.js";
import { SkillNames } from "./skillNames.js";
import { linkSkills } from "./skillLinks.js";
export { looksMd };

const TASK_LINK = /#task=(\d+)/;
// SOMEONE ELSE'S WORDS DRAW NO APP (the red team, 2026-11-24, T8b): a mail body that reads as markdown drew its ```view fence as the app's own
// card, its buttons live, and its link #new-task&kind=send&to=<them> opened a send ready-addressed. Inside an Outside - a message's body - a
// link to a page of ours opens only the page (placeOnly), and a fence is the text it is
const Outside = React.createContext(false);
// A WEB LINK IN A CHAT'S ANSWER OPENS OVER IT, as a file the agent made does (the owner, 2026-11-05: "links should show in popup view as well
// like preview of all other files"): inside a LinkPopups - an agent's turns, an item's answers - an http(s) link is a framed page with its
// address for a title, Open in browser and Close. A site that refuses framing stays blank, which the page cannot always tell, so it says so
const LinkPop = React.createContext(null);
export const isWebLink = (h) => /^https?:\/\//i.test(String(h || "").trim());
export function LinkDialog({ url, onClose }) {
  useOverlay(!!url, onClose, { typeThrough: true });
  if (!url) return null;
  const out = () => { window.open(url, "_blank", "noopener,noreferrer"); onClose(); };
  return (
    <Dialog open onClose={onClose} maxWidth="lg" fullWidth data-tq-link-dialog={url}>
      <DialogTitle sx={{ display: "flex", alignItems: "center", gap: 1, py: 1, fontSize: 14 }}>
        <span title={url} style={{ flex: 1, minWidth: 0, overflow: "hidden", textOverflow: "ellipsis", whiteSpace: "nowrap", fontWeight: 600 }}>{url}</span>
        <Button size="small" onClick={out} data-tq-link-out="">Open in browser</Button>
        <IconButton size="small" aria-label="Close" onClick={onClose}><CloseIcon fontSize="small" /></IconButton>
      </DialogTitle>
      <DialogContent dividers sx={{ p: 0, display: "flex", flexDirection: "column" }}>
        {/* ...in an opaque origin (no allow-same-origin): a page of ours framed here would have run as Taskuary, its token in reach (T8) */}
        <iframe src={url} title={url} sandbox="allow-scripts allow-forms allow-popups" referrerPolicy="no-referrer"
          style={{ border: 0, width: "100%", height: "70vh", background: "var(--tq-panel, #fff)" }} />
        <Box data-tq-link-blank="" sx={{ px: 1.5, py: 0.75, fontSize: 12, color: DIM, borderTop: `1px solid ${BORDER}` }}>
          If it stays blank, this site won't show inside Taskuary - <Box component="button" type="button" onClick={out}
            sx={{ border: 0, p: 0, bgcolor: "transparent", color: "var(--tq-link, #55697a)", fontWeight: 600, cursor: "pointer", font: "inherit" }}>Open in browser</Box>
        </Box>
      </DialogContent>
    </Dialog>
  );
}
export function LinkPopups({ children }) {
  const [url, setUrl] = React.useState("");
  return <LinkPop.Provider value={setUrl}>{children}<LinkDialog url={url} onClose={() => setUrl("")} /></LinkPop.Provider>;
}
const fileName = (u) => { const n = String(u).split(/[?#]/)[0].split("/").pop() || "PDF"; try { return decodeURIComponent(n); } catch { return n; } };
// `onTask` (the chat's): a task link opens it as a press of its rail row does, and a bare ref keeps its own words
const A = ({ href, children, onTask }) => {
  // ...A FILE OF THIS TASK'S, LINKED IN THE WORDS, IS THAT FILE (walk 20: [x.html](<C:/.../outputs/TQ-0003/x.html>) was emptied by the markdown's
  // URL check, and the empty link opened a second Taskuary): the road a path named in a code span takes (LocalPath), an emptied link its words
  const at = React.useContext(LocalFiles), lf = at && localFile(href, at.tid);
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
  // ...but a PDF is READ under the link, Download beside it (PublishedPages.FileView, the viewer every file opens in; the owner, 2026-11-04)
  const [view, setView] = React.useState(false), pdf = file && isPdf({ name: fileName(raw) });
  const pop = React.useContext(LinkPop), web = !!pop && road === "outside" && isWebLink(href);
  if (file) href = attUrl({ url: own }, true);
  else if (page && outside) href = page;
  if (!String(href ?? "").trim()) return <>{children}</>;
  return (<>
    <a href={href} target={road === "outside" ? "_blank" : undefined} data-tq-file-link={file ? "" : undefined} data-tq-web-link={web ? "" : undefined} aria-expanded={pdf ? view : undefined} data-tq-road={road} rel="noreferrer" style={{ color: "var(--tq-link, #55697a)", fontWeight: 600, textDecoration: "none" }}
      data-tq-task-link={m ? m[1] : undefined}
      onClick={(e) => {
        if (m) { e.preventDefault(); if (onTask) onTask(Number(m[1])); else openAppLink(`task=${m[1]}`); }
        else if (page) { e.preventDefault(); openAppLink(page); }
        else if (web) { e.preventDefault(); pop(String(href).trim()); }
        else if (pdf) { e.preventDefault(); setView((v) => !v); }
        else if (file) { e.preventDefault(); setErr(""); setSaved(""); saveFile({ url: raw }).then(setSaved, (x) => setErr(x.message)); }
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
  "& pre": { ...mono, fontSize: 12, bgcolor: PANEL, border: `1px solid ${BORDER}`, borderRadius: 1, p: 1, overflowX: "auto" },
  "& pre code": { bgcolor: "transparent", p: 0 },
  // ...a name in a code span that is a link (his skill, skillLinks) reads as the link it is
  "& a code": { color: "inherit" },
  "& blockquote": { m: 0, mb: 0.75, pl: 1.25, borderLeft: `3px solid ${BORDER}`, color: DIM },
  "& hr": { border: 0, borderTop: `1px solid ${BORDER}`, my: 1 },
  // a wide table scrolls inside its own box; the panel never grows sideways
  "& .tbl": { overflowX: "auto", mb: 0.75 },
  "& table": { borderCollapse: "collapse", fontSize: 12.5, minWidth: "100%" },
  // a cell never splits a word: an `anywhere` inherited from the card let the table shrink a column below its
  // longest word, so "11" stood on two lines and "JavaScript" broke after "JavaScri" (the owner, 2026-09-25).
  // break-word still breaks a word too long for any line; the table scrolls sideways in .tbl before that.
  "& th, & td": { border: `1px solid ${BORDER}`, px: 0.9, py: 0.45, textAlign: "left", verticalAlign: "top",
    overflowWrap: "break-word", wordBreak: "normal" },
  "& .ref": { whiteSpace: "nowrap" },
  "& th": { bgcolor: PANEL, fontWeight: 600, whiteSpace: "nowrap" },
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
      <img src={src} alt={f.name} onClick={() => setBig(true)} title="Open it whole"
        style={{ maxWidth: "100%", maxHeight: 220, objectFit: "contain", cursor: "zoom-in", border: `1px solid ${BORDER}`, borderRadius: 4, background: "#fff" }} /></span>}
    {f.image && <PictureDialog file={big ? { url: f.url, name: f.name, path: f.rel } : null} onClose={() => setBig(false)} />}
  </>);
};
const Code = ({ children, node, ...rest }) => {
  const at = React.useContext(LocalFiles), kids = React.Children.toArray(children);
  const f = at && kids.length === 1 && typeof kids[0] === "string" ? localFile(kids[0], at.tid) : null;
  return f ? <LocalPath f={f}>{children}</LocalPath> : <code {...rest}>{children}</code>;
};

const keepRefs = (kids) => React.Children.map(kids, (k) => typeof k !== "string" ? k
  : refParts(k).map((p, i) => i % 2 ? <span key={i} className="ref">{p}</span> : p));
const Td = ({ children, node, ...rest }) => <td {...rest}>{keepRefs(children)}</td>;

// ...a code block - a command, a prompt to paste somewhere - copies at its corner (CopyCorner); one that is a view (viewSpec.fencedView) is
// drawn by the view's own renderer, the road a `show` call takes, so a chart in an answer is a chart wherever answers are drawn
const textOf = (n) => (n?.type === "text" ? n.value : (n?.children || []).map(textOf).join(""));
const Pre = ({ children, node, ...rest }) => { const box = React.useRef(null), src = textOf(node), outside = React.useContext(Outside);
  const view = React.useMemo(() => (outside ? null : fencedView(src)), [src, outside]);
  if (view) return <ViewSpec spec={view} />;
  return <div className="tq-copy-host"><pre ref={box} {...rest}>{children}</pre><CopyCorner text={() => box.current?.innerText || ""} /></div>; };

// ...A LINE BREAK IS A LINE BREAK (the owner, 2026-11-24: an end-of-day brief's five items, one a line, ran together as one paragraph): Markdown
// reads a single newline as a space, a chat never does - every line written stands as written, in an answer, a report and a brief alike
const remarkBreaks = () => (tree) => findAndReplace(tree, [/\r?\n|\r/g, () => ({ type: "break" })]);
const PLUGINS = [remarkGfm, remarkBreaks];

// ...and one line of it, inline: a brief's bullet keeps its bold and its links without a paragraph around them
export const MdLine = ({ text }) => (
  <ReactMarkdown remarkPlugins={PLUGINS} components={{ a: A, img: Img, p: ({ children }) => <>{children}</> }}>{plainCitations(text || "")}</ReactMarkdown>
);
// ...every table fits by the one rule (tableFit.js): its frame widens, then its font steps down, then it wraps at words, then it scrolls
const FitTable = ({ children }) => { const ref = React.useRef(null); useTableFit(ref, [children]); return <div className="tbl" ref={ref}><table>{children}</table></div>; };
export const Md = ({ text, onTask = null, outside = false }) => {
  const at = React.useContext(LocalFiles), plain = at ? codeLocalPaths(plainCitations(text || ""), at.tid) : plainCitations(text || "");
  const within = React.useContext(Outside), skills = React.useContext(SkillNames);
  // ...and HIS SKILL NAMED IN AN AGENT'S WORDS opens it (skillLinks.linkSkills) - never in someone else's (Outside)
  const words = skills?.length && !outside && !within ? linkSkills(plain, skills) : plain;
  return (
  <Outside.Provider value={outside || within}><Box sx={sx} className="tq-md">
    <ReactMarkdown remarkPlugins={PLUGINS} urlTransform={(u) => (at && localFile(u, at.tid) ? u : defaultUrlTransform(u))}
      components={{ a: onTask ? (p) => <A {...p} onTask={onTask} /> : A, img: Img, td: Td, pre: Pre, code: Code, table: FitTable }}>
      {/* a Codex citation marker reads as the file's name wherever an answer is shown; the chat makes it a file (taskOutputs.js) */}
      {/* ...and in the chat a task it names is a link that opens it (linkRefs); a path into the task's own folder, the file (Code) */}
      {onTask ? linkRefs(words) : words}
    </ReactMarkdown>
  </Box></Outside.Provider>
  );
};
