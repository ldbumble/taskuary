// Pages the agent published with Claude Code's Artifact tool (claude_artifacts.py), and files a chat chose to SHOW the owner
// (the show tool: a chart, a picture, a table or a small page, only when it makes the answer easier to understand).
// The link opens a published page on claude.ai; the preview draws the copy the task kept, in place - claude.ai refuses to be
// framed by another site, and the copy is the same file the agent published (the owner, 2026-10-02: "show it in the
// agent session on bottom as link or if you click in it as rendered in line"). In the chat each sits under the answer that
// made it, open (2026-10-09: the agent chose to show it); under a terminal they stay one row each until clicked.
import React, { useState } from "react";
import { Button, CircularProgress, Dialog, DialogContent, DialogTitle, IconButton } from "@mui/material";
import CloseIcon from "@mui/icons-material/Close";
import OpenInNewIcon from "@mui/icons-material/OpenInNew";
import api from "./api.js";
import { attUrl, fileError, useSave } from "./fileSave.js";
import { label as btn } from "./buttons.js";
import { copyText } from "./CopyCorner.jsx";
import { FitTable, Md } from "./md.jsx";
import { markNums } from "./tableFit.js";
import { useOverlay } from "./overlays.js";
import { csvRows, fitSvg, FOLD_LINES, folded, lineCount, outsideLink, SANDBOX, sheetsOf, shut, withSheets } from "./shownPages.js";
import { AHEAD, whenSeen } from "./visible.js";
import { deliverables, linesFit, MEDIA_H, mediaFit } from "./taskOutputs.js";
import "./publishedPages.css";
import Artifact from "./Artifact.jsx";
import ExportMenu from "./ExportMenu.jsx";
import { PictureDialog } from "./PictureView.jsx";

// sandboxed WITHOUT allow-same-origin: the page's scripts run (charts, tabs) but in an opaque origin -
// no Taskuary token, no cookies, no reach into this window (shownPages.SANDBOX) - and inside a frame that lets it navigate nowhere (shut)
export { SANDBOX };
// a published page is not a run of the session: AgentReport numbers only its own session results
export const isPublished = (a) => !!a?.external_url;
const type = (p) => p?.content_type || "";
export const isHtml = (p) => !/markdown|csv/.test(type(p)) && !isPicture(p) && !isMedia(p);
// a video or a sound PLAYS where it is opened, streamed from its address so it seeks (Gabi, 2026-11-08: an MP4 opened as its raw bytes)
export const isMedia = (p) => ["video", "audio"].includes(p?.preview) || /^(video|audio)\//.test(type(p));
const isVideo = (p) => p?.preview === "video" || /^video\//.test(type(p));
// drawn by <img> as itself; an SVG can carry script, so it goes through the sandboxed frame like a page
export const isPicture = (p) => p?.preview === "picture" || (/^image\//.test(type(p)) && !/svg/.test(type(p)));
// ...and a file the agent made for its task (taskOutputs.js, outputs.py): previewed by what it is, everything else Download only
const isOutput = (p) => p?.kind === "output";
// ...one that reads as plain text - a query, a script, a letter - in its task's folder, shown by its agent or on a mail (the server says so by its
// bytes: outputs.preview_of). A row that carries `preview` - an agent's file, a mail's attachment - is drawn by it, whoever made it
export const isText = (p) => (p?.preview === "text" && !/markdown/.test(type(p))) || /^text\/plain\b/.test(type(p));
// ...and it copies whole at a press, to paste where it is wanted (the owner, 2026-11-15: a query he asked for to review)
export const CopyFile = ({ f }) => {
  const [done, setDone] = useState(false);
  const press = () => api.get(f.url, { responseType: "text", transformResponse: (x) => x }).then((r) => copyText(r.data))
    .then(() => { setDone(true); setTimeout(() => setDone(false), 1500); }, () => {});
  return <Button size="small" data-tq-copy-file="" onClick={press}>{btn("copy", done ? "done" : undefined)}</Button>;
};
const OUTPUT_LABEL = { sheet: "spreadsheet", table: "table", pdf: "PDF", picture: "picture", text: "text", page: "page", document: "document",
  video: "video", audio: "sound" };
// ...an SVG previews through the page frame (isPicture) but it IS a picture, and the card says so: "page" read as a broken image
const isImage = (p) => /^image\//.test(type(p)) || /\.svg$/i.test(p?.name || "");
// ...and a PDF - one it made or one it showed - is read in place by the browser's own viewer (Preview), never only downloaded (2026-11-04)
export const isPdf = (p) => p?.preview === "pdf" || /^application\/pdf\b/i.test(type(p)) || /\.pdf$/i.test(p?.name || "");
const label = (p) => isImage(p) && (isOutput(p) || p.kind === "shown") ? "picture" : isPdf(p) ? "PDF"
  : isOutput(p) || p.preview ? (OUTPUT_LABEL[p.preview] || (/\.xlsm?$/i.test(p.name) ? "spreadsheet" : "file"))
  : (p.kind === "shown" ? (/csv/.test(type(p)) ? "table" : isText(p) ? "text" : "page") : "published page");

// ...THE ROOM ITS LINES HOLD (taskOutputs.linesFit), the same on its wait, on why it could not be read and on its body: one box from its first frame
const room = (fit, as = { "data-tq-fit": fit }) => (fit ? { "data-tq-natural": "", ...as, "data-tq-box": fit, style: { height: fit } } : {});

// Spreadsheet columns stay aligned at every width. Only narrative tables use FitTable's stacked layout.
export function Spreadsheet({ name, head, rows, fit }) {
  const ref = React.useRef(null);
  React.useLayoutEffect(() => { if (ref.current) markNums(ref.current); }, [head, rows]);
  return (
    <div className="tq-published-table tq-sheet-grid" {...room(fit)} role="region" aria-label={name} tabIndex={0}>
      <table ref={ref} aria-label={name}>
        <thead><tr>{head.map((h, i) => <th key={i} scope="col">{h}</th>)}</tr></thead>
        <tbody>{rows.map((r, i) => <tr key={i}>{r.map((c, j) => <td key={j}>{c}</td>)}</tr>)}</tbody>
      </table>
    </div>
  );
}

// a workbook's sheet as the server read it (outputs.sheet): capped rows and columns, a tab per sheet
// ...IN ITS ROWS' ROOM (a recorded walk, 2026-12-07: a 4-row sheet stood in the turn's fixed file body, the rest of it blank; on another road the
// box grew as it loaded): `fit`, counted by the server as a table's is - its tabs stay, the sheet under them scrolls (publishedPages.css)
function SheetPreview({ page, fit }) {
  const [sheet, setSheet] = useState(""), [got, setGot] = useState(null), [err, setErr] = useState("");
  React.useEffect(() => {
    let live = true;
    setErr("");
    api.get(page.url, { params: { preview: true, ...(sheet ? { sheet } : {}) } })
      .then((r) => live && setGot(r.data))
      .catch(async (e) => { const why = await fileError(e, "This workbook could not be previewed - Download it to open it."); if (live) setErr(why); });
    return () => { live = false; };
  }, [page.url, sheet]);
  if (err || !got) return <div className="tq-published-note" {...room(fit, { "data-tq-fit-wait": "table" })}>{err || <CircularProgress size={12} />}</div>;
  const [head, ...rows] = got.rows || [];
  const cut = [got.more_rows && `${got.max_rows} rows`, got.more_cols && `${got.max_cols} columns`].filter(Boolean).join(" and ");
  return (
    <div data-tq-sheet-preview="" {...room(fit, {})}>
      {got.sheets?.length > 1 && (
        <div className="tq-published-tabs" role="tablist">
          {got.sheets.map((n) => <button key={n} type="button" role="tab" aria-selected={n === got.sheet}
            className={n === got.sheet ? "on" : ""} onClick={() => setSheet(n)}>{n}</button>)}
        </div>
      )}
      {head ? (
        <Spreadsheet name={got.sheet || page.name} head={head} rows={rows} />
      ) : <div className="tq-published-note">This sheet is empty.</div>}
      {cut && <div className="tq-published-note">The first {cut} are shown - Download it for the whole sheet.</div>}
    </div>
  );
}

// a Word document as the server read it (outputs.document): its paragraphs, headings and tables in order - the words, not the layout
function DocPreview({ page }) {
  const [got, setGot] = useState(null), [err, setErr] = useState("");
  React.useEffect(() => {
    let live = true;
    setErr("");
    api.get(page.url, { params: { preview: true } }).then((r) => live && setGot(r.data))
      .catch(async (e) => { const why = await fileError(e, "This document could not be previewed - Download it to open it."); if (live) setErr(why); });
    return () => { live = false; };
  }, [page.url]);
  if (err) return <div className="tq-published-note">{err}</div>;
  if (!got) return <div className="tq-published-note"><CircularProgress size={12} /></div>;
  if (!got.blocks?.length) return <div className="tq-published-note">This document is empty.</div>;
  return (
    <div className="tq-published-md" data-tq-doc-preview="">
      {got.blocks.map((b, i) => b.rows ? (
        <div key={i} className="tq-published-table"><FitTable><tbody>
          {b.rows.map((r, j) => <tr key={j}>{r.map((c, k) => <td key={k}>{c}</td>)}</tr>)}
        </tbody></FitTable></div>
      ) : b.heading ? <h3 key={i}>{b.text}</h3> : <p key={i}>{b.text}</p>)}
      {got.more && <div className="tq-published-note">The first {got.max_blocks} parts are shown - Download it for the whole document.</div>}
    </div>
  );
}

// the browser's own player, fed from the file's address (attUrl: the token rides in its query, as a picture's does); a codec it cannot
// play (an HEVC .mov) says so and points at Download, never a blank box. A video at its own shape (mediaFit): an upright one is upright, never
// a 16:9 frame the card's width with the clip letterboxed in it; one whose shape is not known takes its own as it reads it
function MediaPlayer({ page }) {
  const [err, setErr] = useState(false), V = isVideo(page) ? "video" : "audio";
  // ...ITS BOX FROM THE FIRST FRAME (the owner, 2026-12-03: nothing drawn changes size): its own shape where its row says it, else the player's
  // full height with the clip fitted in - never the size its first frames say once they load; one that cannot play says so in that same box
  const box = V === "video" ? { display: "block", background: "#000", ...(mediaFit(page)?.media || { width: "100%", height: MEDIA_H, objectFit: "contain" }) } : { display: "block", width: "100%" };
  return (
    <div className="tq-published-media" data-tq-media={V} data-tq-box={V === "video" ? box.aspectRatio || box.height : "player"}>
      {err ? <div className="tq-published-note" data-tq-media-error="" style={V === "video" ? { ...box, background: "none", boxSizing: "border-box" } : undefined}>
        This {V === "video" ? "video" : "sound"} can't play here - Download it to open it in your player.</div>
        : <V controls preload="none" src={attUrl(page)} onError={() => setErr(true)} title={page.name} style={box} />}
    </div>
  );
}

export function Preview({ page }) {
  const sheet = page.preview === "sheet", pdf = isPdf(page), doc = page.preview === "document";
  const picture = isPicture(page) || pdf, text = isText(page);
  // ...a short text file's words come with its row (outputs.words): drawn whole at once, at the size it keeps - nothing to wait for
  const own = text && typeof page.text === "string" ? page.text : null;
  const [body, setBody] = useState(own), [err, setErr] = useState(""), [big, setBig] = useState(false);
  // ...and a file of a kind with no preview (a zip, a .pptx) says so: read as text it drew its raw bytes over the chat
  const media = isMedia(page), none = isOutput(page) && !page.preview && !media;
  // ...a table or a page of words is as tall as it is (linesFit): its lines' room held while it loads, its own height once it has
  // ...AND IT IS FETCHED ONCE IT IS NEAR THE SCREEN (visible.whenSeen), never as its chat opens: every file of a long task was asked for at once. Its
  // wait is the box it keeps (below), so nothing round it moves
  const box = React.useRef(null), still = own != null || media || none, [near, setNear] = useState(still);
  React.useEffect(() => (near || still ? undefined : whenSeen(box.current, () => setNear(true), AHEAD)), [near, still]);
  const table = page.preview === "table" || /csv/.test(type(page)), fits = table || sheet ? "table" : /markdown/.test(type(page)) ? "md" : "", fit = fits && linesFit(page, fits);
  React.useEffect(() => {
    if (!(near || still) || sheet || doc || media || none) return undefined;
    if (own != null) { setBody(own); return undefined; }
    let live = true, url = "";
    api.get(page.url, picture ? { responseType: "blob" } : { responseType: "text", transformResponse: (x) => x })
      .then((r) => {
        if (!live) return;
        if (picture) { url = URL.createObjectURL(pdf ? new Blob([r.data], { type: "application/pdf" }) : r.data); return setBody(url); }
        const html = String(r.data ?? ""), hrefs = !text && isHtml(page) ? sheetsOf(html) : [];
        if (!hrefs.length) return setBody(html);
        // ...its stylesheets, read from its own folder beside it (sheetsOf): one that cannot be read leaves its link, as the page had it
        const at = (h) => { const u = new URL(h, new URL(page.url, window.location.href)); return u.pathname + u.search; };
        return Promise.all(hrefs.map((h) => api.get(at(h), { responseType: "text", transformResponse: (x) => x }).then((s) => [h, String(s.data ?? "")], () => [h, null])))
          .then((got) => { if (live) setBody(withSheets(html, Object.fromEntries(got))); });
      })
      // ...and why, in the server's words: a file moved or deleted says so, never only "could not be read"
      .catch(async (e) => {
        const why = await fileError(e, page.external_url ? "The saved copy could not be read - open it on claude.ai." : "The saved copy could not be read.");
        if (live) setErr(why);
      });
    return () => { live = false; if (url) URL.revokeObjectURL(url); };
  }, [page.url, page.version, picture, pdf, sheet, doc, media, none, own, near || still]);
  if (sheet && near) return <SheetPreview page={page} fit={fit} />;
  if (doc && near) return <DocPreview page={page} />;
  if (none) return <div className="tq-published-note" data-tq-no-preview="">There is no preview for this kind of file here - Download it to open it.</div>;
  if (media) return <MediaPlayer key={page.url} page={page} />;
  // ...ITS WAIT, ITS BODY AND WHY IT COULD NOT BE READ STAND IN ONE BOX (the owner, 2026-12-03: nothing drawn changes size): a text file's folded
  // lines (TextWait), a table's or a page's counted lines (linesFit), else the turn's fixed file body - never the wait's own height, then its own
  if (text && (err || body == null)) return <TextWait at={box} said={err} />;
  if (err || body == null) return <div ref={box} className="tq-published-note" {...room(fit, { "data-tq-fit-wait": fits })}>
    {err || <CircularProgress size={12} />}</div>;
  // ...THE PAGE ITSELF, fitted to the frame's width - never the viewer's page list beside it (the owner, 2026-11-23: "show the full pdf not with
  // the side bar"); its toolbar stays for zoom, print and download
  if (pdf) return <iframe className="tq-published-frame" title={page.name} src={`${body}#navpanes=0&view=FitH`} />;
  // ...and a press on it opens it larger, to zoom (PictureView)
  if (picture) return <div className="tq-published-picture"><img src={body} alt={page.name} onClick={() => setBig(true)} data-tq-zoomable=""
    style={{ cursor: "zoom-in", ...mediaFit(page)?.media }} /><PictureDialog file={big ? page : null} onClose={() => setBig(false)} /></div>;
  // ...A TEXT FILE FOLDS AS A VIEW DOES (walk 28, S1: a whole styles.css printed into the chat): its first lines, the rest one press away
  if (text) return <TextView body={body} held={own == null} />;
  if (table) {
    const [head, ...rows] = csvRows(body);
    return (
      <Spreadsheet name={page.name} head={head || []} rows={rows.slice(0, 500)} fit={fit} />
    );
  }
  return isHtml(page)
    ? <PageFrame title={page.name} html={shut(isImage(page) ? fitSvg(body) : body)} />
    : <div className="tq-published-md" {...room(fit)}><Md text={body} /></div>;
}

// ...ITS BOX IS ITS LINES (the owner's screenshot, round 35: a 247-line diff folded to 12 stood in the turn's fixed-height file body, a blank
// band between its last line and "Show all"): the lines and the press are one block at their own height - folded, the lines shown; open, all
// of them up to the column's scroll height
// ...AND ITS WAIT IS THAT BLOCK FOLDED (a file long enough to be fetched, not sent with its row, is long enough to fold): its lines' room and
// its press's, the spinner - or why it could not be read - on its first line
const TextWait = ({ said = "", at = null }) => <div ref={at} className="tq-published-textview" data-tq-natural="" data-tq-text-wait="" aria-busy={!said}>
  <pre className="tq-published-text">{said || <CircularProgress size={12} />}{"\n ".repeat(FOLD_LINES - 1)}</pre>
  <Button size="small" data-tq-text-fold="" disabled tabIndex={-1} aria-hidden="true" style={{ visibility: "hidden" }}>Show all</Button></div>;
// ...A DIFF READS AS ONE (docs/CARD-DESIGN.md rule 8): a unified diff's shape - its "--- a/" and "+++ b/" heads, or git's - read off its structure,
// each added line tinted, each taken out tinted, each hunk's head quiet; the same lines at the same height, only their colour
const isDiff = (t) => /^(diff --git |--- \S.*\n\+\+\+ \S)/.test(String(t || ""));
const diffLines = (t) => String(t).split("\n").map((l, i, all) => <React.Fragment key={i}>
  <span className={/^\+(?!\+\+ )/.test(l) ? "add" : /^-(?!-- )/.test(l) ? "del" : /^@@/.test(l) ? "hunk" : undefined}>{l}</span>{i < all.length - 1 ? "\n" : ""}</React.Fragment>);
// ...`held`: its words were read after its frame was drawn - it stands in the room its wait held (TextWait), however few its lines
export function TextView({ body, held = false }) {
  const [all, setAll] = useState(false), preview = body.slice(0, 200000), limited = preview !== body;
  const first = folded(preview), cut = first !== preview, shown = all ? preview : first;
  return <div className="tq-published-textview" data-tq-natural="" data-tq-text-view={all || !cut ? "open" : "folded"}>
    <pre className="tq-published-text" style={held ? { minHeight: FOLD_LINES * 18 } : undefined}>{isDiff(body) ? diffLines(shown) : shown}{shown.length < body.length && "\n…"}</pre>
    {cut ? <Button size="small" data-tq-text-fold="" aria-expanded={all} onClick={() => setAll((x) => !x)}>
      {all ? "Show less" : limited ? "Show more" : `Show all ${lineCount(body)} lines`}</Button>
      : held && !limited && <Button size="small" data-tq-text-fold="" disabled tabIndex={-1} aria-hidden="true" style={{ visibility: "hidden" }}>Show all</Button>}
    {limited && <div className="tq-published-note">Preview truncated. Download the file to read the rest.</div>}</div>;
}

// ...its links open in the owner's browser as any outside link does: the page asks (shownPages.outsideLink), the app opens it
function PageFrame({ title, html }) {
  const ref = React.useRef(null);
  React.useEffect(() => {
    const on = (e) => { const u = outsideLink(e, ref.current?.contentWindow); if (u) window.open(u, "_blank", "noopener,noreferrer"); };
    window.addEventListener("message", on);
    return () => window.removeEventListener("message", on);
  }, []);
  return <iframe ref={ref} className="tq-published-frame" title={title} sandbox={SANDBOX} srcDoc={html} />;
}

// A FILE OPENED WHERE IT IS NAMED (the owner, 2026-11-05: "i need to be able to click on this and a pop up will show the file ... without having
// to hit download then look at it and then come back"): its name in the agent's words opens it over the chat - the card's own Preview, and
// Download beside it for when it is wanted after all. Esc or the cross closes it, back where the owner was reading. A picture opens in the one
// viewer that zooms (PictureView), stepping through `files` - the card's other pictures
const asPicture = (f) => isPicture(f) || !!f?.is_image;
export const FileDialog = ({ file, files = null, onClose }) => asPicture(file)
  ? <PictureDialog file={file} files={files?.filter(asPicture)} onClose={onClose} /> : <FileBox file={file} onClose={onClose} />;
function FileBox({ file, onClose }) {
  const [err, save, saved] = useSave();
  useOverlay(!!file, onClose, { typeThrough: true });
  if (!file) return null;
  return (
    <Dialog open onClose={onClose} maxWidth="lg" fullWidth data-tq-file-dialog={file.path || file.name}>
      <DialogTitle sx={{ display: "flex", alignItems: "center", gap: 1, py: 1 }}>
        <b style={{ flex: 1, minWidth: 0, overflow: "hidden", textOverflow: "ellipsis", whiteSpace: "nowrap" }}>{file.name}</b>
        {!file.missing && <ExportMenu file={file} save={save} data-tq-download="" />}
        <IconButton size="small" aria-label="Close" onClick={onClose}><CloseIcon fontSize="small" /></IconButton>
      </DialogTitle>
      <DialogContent dividers sx={{ p: 0, minHeight: 240 }}>
        {err && <div className="tq-published-note" data-tq-file-error="">{err}</div>}
        {saved && <div className="tq-published-note" data-tq-file-saved="">{saved}</div>}
        {file.missing ? <div className="tq-published-note">It is not in this task's files any more.</div> : <Preview page={file} />}
      </DialogContent>
    </Dialog>
  );
}

// A FILE READ IN PLACE, under the chip or the link that named it (the owner, 2026-11-04 a PDF; 2026-11-16 every attachment: "it should be the
// same code both in the agent and on the email"): its name and kind, the one Preview an agent's file opens in, Copy for text, Download and Hide
export function FileView({ file: f, onClose }) {
  const [err, save, saved] = useSave();
  return (
    <div className="tq-published tq-file-view" data-tq-file-view={f.name || ""}>
      <Artifact className="tq-published-page" data-tq-pdf={isPdf(f) ? "" : undefined}>
        <div className="tq-published-row">
          <span className="tq-published-name tq-published-file"><b>{f.name}</b><span>{label(f)}{f.size ? ` · ${sizeOf(f.size)}` : ""}</span></span>
          {isText(f) && <CopyFile f={f} />}
          <ExportMenu file={f} save={save} data-tq-download="" />
          {onClose && <Button size="small" onClick={onClose} title="Put it away">Hide</Button>}
        </div>
        {err && <div className="tq-published-note" data-tq-file-error="">{err}</div>}
        {saved && <div className="tq-published-note" data-tq-file-saved="">{saved}</div>}
        <Preview page={f} />
      </Artifact>
    </div>
  );
}

// a file the agent made: its name and kind, Preview where it has one, and Download - or, gone from the folder, says so
const sizeOf = (n) => n < 1024 ? `${n} B` : n < 1048576 ? `${Math.round(n / 1024)} KB` : `${(n / 1048576).toFixed(1)} MB`;
function OutputFile({ file: p, open, onToggle, verb = "" }) {
  const can = !!p.preview && !p.missing, [err, save, saved] = useSave();
  return (
    <Artifact className="tq-published-page" data-tq-output={p.path} data-tq-pdf={isPdf(p) ? "" : undefined} style={mediaFit(p)?.box}>
      <div className="tq-published-row">
        {/* ...its name opens it too, as a page's does: a PDF clicked by its name was read nowhere */}
        <button type="button" className={`tq-published-name${can ? "" : " tq-published-file"}`} disabled={!can} onClick={onToggle}
          title={can ? (open ? "Hide it" : "Show it here") : undefined}>
          <b>{p.name}</b>
          <span>{p.missing ? "not in this task's files any more" : `${label(p)}${p.size ? ` · ${sizeOf(p.size)}` : ""}`}</span>
        </button>
        {can && <Button size="small" variant={open ? "contained" : "outlined"} disableElevation onClick={onToggle}
          title={open ? "Hide the preview" : "Show it here"} data-tq-open={verb ? "" : undefined}>{open ? (verb ? "Hide" : "Hide preview") : verb || "Preview"}</Button>}
        {!p.missing && isText(p) && <CopyFile f={p} />}
        {!p.missing && <ExportMenu file={p} save={save} data-tq-download="" />}
      </div>
      {p.note && !p.missing && <div className="tq-published-note">{p.note}</div>}
      {err && <div className="tq-published-note" data-tq-file-error="">{err}</div>}
      {saved && <div className="tq-published-note" data-tq-file-saved="">{saved}</div>}
      {open && can && <Preview page={p} />}
    </Artifact>
  );
}

// a quiet line that unfolds what it counts: the earlier versions of one file, the rest of a long list
function Fold({ label, tag, children }) {
  const [open, setOpen] = useState(false);
  return (
    <div className="tq-published-fold" data-tq-fold={tag}>
      <button type="button" className="tq-published-more" aria-expanded={open} onClick={() => setOpen(!open)}>{open ? "▾" : "▸"} {label}</button>
      {open && <div className="tq-published-folded">{children}</div>}
    </div>
  );
}

// `verb`: the press that shows each one is a button named for it ("Open", the Result's What it made) rather than the name's own " · show here"
// `deliver`: an agent's files, each thing it made ONCE (taskOutputs.deliverables) - its newest version with "N earlier versions" under it,
// and past FOLD the rest behind "Show N more" - every file it made is in the list, whatever its kind
export const FOLD = 5;
const many = (n, one) => `${n} ${one}${n === 1 ? "" : "s"}`;
export default function PublishedPages({ pages, open: openAll = false, verb = "", deliver = false }) {
  const [shut, setShut] = useState(() => new Set()), [opened, setOpened] = useState(() => new Set());
  if (!pages?.length) return null;
  const isOpen = (p) => (openAll ? !shut.has(p.id) : opened.has(p.id));
  const toggle = (p) => {
    const flip = (s) => { const n = new Set(s); n.has(p.id) ? n.delete(p.id) : n.add(p.id); return n; };
    openAll ? setShut(flip) : setOpened(flip);
  };
  if (deliver) {
    const { made } = deliverables(pages);
    const one = (p) => <PublishedPages key={p.id} pages={[p]} open={openAll} verb={verb} />;
    const item = (p) => <React.Fragment key={p.id}>{one(p)}
      {!!p.earlier?.length && <Fold tag="earlier" label={many(p.earlier.length, "earlier version")}>{p.earlier.map(one)}</Fold>}</React.Fragment>;
    return (
      <div className="tq-published" data-tq-made-list="">
        {made.slice(0, FOLD).map(item)}
        {made.length > FOLD && <Fold tag="more" label={`Show ${made.length - FOLD} more`}>{made.slice(FOLD).map(item)}</Fold>}
      </div>
    );
  }
  return (
    <div className="tq-published">
      {pages.map((p) => isOutput(p) ? <OutputFile key={p.id} file={p} open={isOpen(p)} onToggle={() => toggle(p)} verb={verb} />
        : <PageRow key={p.id} p={p} open={isOpen(p)} onToggle={() => toggle(p)} verb={verb} />)}
    </div>
  );
}

// a page the agent published or showed: its name, its Open where a copy was kept, Download, and its claude.ai link
function PageRow({ p, open, onToggle, verb }) {
  const [err, save, saved] = useSave();
  return (
    <Artifact className="tq-published-page" data-tq-pdf={isPdf(p) ? "" : undefined} style={mediaFit(p)?.box}>
      <div className="tq-published-row">
        <button type="button" className="tq-published-name" disabled={!p.url} onClick={onToggle}
          title={p.url ? (open ? "Hide it" : "Show it here") : "No copy was kept - open it on claude.ai"}>
          <b>{p.name}</b><span>{label(p)}{p.url && !verb ? (open ? " · hide" : " · show here") : ""}</span>
        </button>
        {p.url && verb && <Button size="small" variant={open ? "contained" : "outlined"} disableElevation data-tq-open=""
          onClick={onToggle} title={open ? "Hide it" : "Show it here"}>{open ? "Hide" : verb}</Button>}
        {p.url && isText(p) && <CopyFile f={p} />}
        {p.url && <ExportMenu file={p} save={save} data-tq-download="" />}
        {p.external_url && (
          <Button size="small" variant="outlined" href={p.external_url} target="_blank" rel="noopener noreferrer"
            endIcon={<OpenInNewIcon sx={{ fontSize: 13 }} />}>Open on claude.ai</Button>
        )}
      </div>
      {err && <div className="tq-published-note" data-tq-file-error="">{err}</div>}
      {saved && <div className="tq-published-note" data-tq-file-saved="">{saved}</div>}
      {open && p.url && <Preview page={p} />}
    </Artifact>
  );
}
