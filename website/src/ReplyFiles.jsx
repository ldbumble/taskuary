// WHAT RIDES WITH THE REPLY.
//
// A draft read "Attached are the PTO accrual files for the 8/31 payroll" and the card showed
// nothing, because nothing in Taskuary could attach a file at all - approving it would have sent an
// external recipient a mail promising two workbooks and carrying none (the owner, 2026-09-14: "we
// need UI to show the attachment here... otherwise it looks like it sends without attachment").
//
// So the card says what is going: every file by name and size, one click to take one off, one to add
// one - and when its writer said the words promise an attachment that is not there (filesPromised), a line saying so. It never
// blocks the send; the owner can always mean "attached in my last mail".
import React, { useRef, useState } from "react";
import { label, hint } from "./buttons.js";
import { Box, Button, CircularProgress, Typography } from "@mui/material";
import AttachFileIcon from "@mui/icons-material/AttachFile";
import api from "./api.js";
import { ALERT_INK, DIM, FAINT, INK } from "./theme.jsx";
import { sizeText } from "./replyFiles.js";
import { useVerbs } from "./actionRow.js";
import { FileDialog } from "./PublishedPages.jsx";
import { AttachChip, AttachRow } from "./promptImages.jsx";
// a file on the reply as the viewer reads it: its preview by its kind, read back from the reply itself (server review_attachment_read)
const EXT_PREVIEW = { csv: "text", txt: "text", md: "text", json: "text", xlsx: "sheet", xls: "sheet", docx: "document", pptx: "document", pdf: "pdf", png: "picture",
  jpg: "picture", jpeg: "picture", gif: "picture", webp: "picture" };
const asViewed = (rid, f) => { const e = String(f.name).split(".").pop().toLowerCase(), u = `/api/reviews/${rid}/attachment?name=${encodeURIComponent(f.name)}`;
  return { id: `reply:${rid}:${f.name}`, name: f.name, path: f.name, kind: "output", preview: EXT_PREVIEW[e] || null, url: u,
    content_type: e === "csv" ? "text/csv" : e === "pdf" ? "application/pdf" : "", size: f.size }; };

// `over`: the card went or was put down - its files stay to open, and nothing on it adds or takes one (a greyed "Attach another" stood on every sent email)
// `part`: "files" - the files that go, in the card's body (no press of its own beyond each file's remove); "attach" - the press that adds one, in
// the card's foot beside Send, as a mail client sets it (the owner, 2026-12-12: a sent card "grew a 'No files attached' line" - and the room an
// Attach kept unseen under the words read as a blank band): settled, the foot shows its result alone, and the body never held an Attach to leave
export default function ReplyFiles({ reviewId, files = [], promised = false, short = [], channel = "email", onChanged, toRow = false, disabled = false, over = false, part = "" }) {
  const pick = useRef(null);
  const [busy, setBusy] = useState("");
  const [err, setErr] = useState(""), [viewing, setViewing] = useState(null);
  const mail = String(channel || "email").toLowerCase() === "email";

  const add = async (chosen) => {
    if (disabled) return;
    const list = [...(chosen || [])];
    if (!list.length) return;
    setErr(""); setBusy("adding");
    // ...each file on its own: one refused says which, by name, and the rest still go on (the owner, 2026-11-04: "can't attach more things")
    const no = [];
    try {
      for (const file of list) {
        try {
          await api.post(`/api/reviews/${reviewId}/attachment`, file,
            { params: { name: file.name }, headers: { "Content-Type": file.type || "application/octet-stream" } });
        } catch (e) { no.push(`Not attached: ${file.name} — ${e?.response?.data?.detail || "it could not be attached"}.`); }
      }
      if (no.length < list.length) onChanged?.();
      setErr(no.join(" "));
    } finally { setBusy(""); if (pick.current) pick.current.value = ""; }
  };
  const drop = async (name) => {
    if (disabled) return;
    setErr(""); setBusy(name);
    try {
      await api.delete(`/api/reviews/${reviewId}/attachment`, { params: { name } });
      onChanged?.();
    } catch (e) { setErr(e?.response?.data?.detail || "Could not remove that file"); }
    finally { setBusy(""); }
  };

  const missing = !files.length && promised;
  // in the row above the chat line the button is one of its More verbs: the same hidden file input opens
  useVerbs(`attach:${reviewId}`, [{ id: "attach", group: "more", tone: "s", label: label("attach", files.length ? "more" : null), disabled: disabled || busy === "adding",
    run: () => pick.current?.click(), title: hint("attach") }], toRow && mail && part !== "files");
  if (part === "attach") return !mail || over ? null : <>
    <Box component="button" type="button" data-tq-attach-press="" onClick={() => pick.current?.click()} disabled={disabled || busy === "adding"}
      aria-label={busy === "adding" ? "Attaching…" : label("attach", files.length ? "more" : null)} title={busy === "adding" ? "Attaching…" : label("attach", files.length ? "more" : null)}
      sx={{ ml: "auto", flexShrink: 0, width: 32, height: 32, display: "grid", placeItems: "center", p: 0, border: 0, borderRadius: "8px", bgcolor: "transparent", color: DIM, cursor: "pointer",
        "&:hover": { bgcolor: "var(--tq-inset, #eef2f5)", color: INK }, "&:disabled": { cursor: "default", opacity: 0.5 }, "&:focus-visible": { outline: "2px solid var(--tq-link, #55697a)", outlineOffset: 2 } }}>
      {busy === "adding" ? <CircularProgress size={14} color="inherit" /> : <AttachFileIcon sx={{ fontSize: 18 }} />}</Box>
    <input ref={pick} hidden type="file" multiple disabled={disabled} onChange={(e) => add(e.target.files)} />
    {err && <Typography variant="caption" role="alert" sx={{ flexBasis: "100%", color: ALERT_INK }}>{err}</Typography>}</>;
  if (part === "files") return (
    <Box data-tq-reply-files="" sx={files.length || (!mail && promised) || (missing && mail) || (mail && short.length) || err ? { mb: 0.75 } : {}}>
      <FileDialog file={viewing} onClose={() => setViewing(null)} />
      {/* ...on a ticket's stub its Attached fact says None where nothing rides with it, waiting and sent alike (docs/card-design-d) */}
      {mail && !files.length && <Typography data-tq-no-files="" component="span" className="tq-tk-note">None</Typography>}
      {files.length > 0 && <AttachRow data-tq-attach-row="" sx={{ pb: 0 }}>{files.map((f) => (
        <AttachChip key={f.name} name={f.name} note={sizeText(f.size)} title={`Open ${f.name}`} onClick={() => setViewing(asViewed(reviewId, f))}
          onRemove={disabled || over || busy === f.name ? null : () => drop(f.name)} data-tq-reply-file={f.name} />))}</AttachRow>}
      {!mail && (promised || files.length) ? <Typography variant="caption" sx={{ color: ALERT_INK }}>
        {`This reply mentions a file, but files can't be sent on ${channel} from here - reply by email to send it.`}</Typography> : null}
      {missing && mail && <Typography variant="caption" sx={{ display: "block", mt: 0.5, color: ALERT_INK }}>
        This draft mentions an attachment and nothing is attached — it will send with the words only.</Typography>}
      {mail && short.map((line) => <Typography key={line} variant="caption" data-tq-not-attached sx={{ display: "block", mt: 0.5, color: ALERT_INK }}>{line}</Typography>)}
      {err && <Typography variant="caption" sx={{ display: "block", mt: 0.5, color: ALERT_INK }}>{err}</Typography>}
    </Box>);
  return (
    <Box data-tq-reply-files="" sx={{ mb: 0.75 }}>
      <FileDialog file={viewing} onClose={() => setViewing(null)} />
      {/* ...ON A PHONE the press to add one drops under the files, and two files share the card's width (the card gallery, 2026-11-25: in a card
          180px wide the second attachment was cut away whole - an email read as carrying one file) */}
      {/* ...and its row stands as tall as its Attach while one went (a sent email has none): the card never shrinks at Send. ITS ATTACH IS ON THE
          CARD AS ITS SEND IS, whether or not the action row draws it too (`toRow`): hidden there while it waited, the row stood 0 px and grew 28 at
          Send (the rule check, 2026-12-07: a reply 164 -> 192 px) */}
      <Box sx={{ display: "flex", flexWrap: "wrap", alignItems: "center", gap: 0.75, minWidth: 0, ...(mail ? { minHeight: 28 } : {}) }}>
        {/* ...the one attachment chip, in the one row: a few, then "+N more" (promptImages AttachRow, the owner 2026-11-06) */}
        {files.length > 0 && <AttachRow sx={{ flex: "0 1 auto", pb: 0 }}>{files.map((f) => (
          <AttachChip key={f.name} name={f.name} note={sizeText(f.size)} title={`Open ${f.name}`} onClick={() => setViewing(asViewed(reviewId, f))}
            onRemove={disabled || busy === f.name ? null : () => drop(f.name)} data-tq-reply-file={f.name} />
        ))}</AttachRow>}
        {/* ...ONCE IT WENT ITS ATTACH KEEPS ITS ROOM, UNSEEN (the owner, 2026-12-12: reply-sent "grew a 'No files attached' line"; "don't have extra
            buttons after"): no line put in its place, no press left standing - and the card its size */}
        {mail ? (
          <Button size="small" onClick={() => pick.current?.click()} disabled={disabled || over || busy === "adding"} {...(over ? { "aria-hidden": "true", tabIndex: -1, style: files.length ? { visibility: "hidden" } : { color: "var(--tk-muted)", fontSize: 12 } } : {})}
            {...(over && !files.length ? { "data-tq-no-files": "" } : {})}
            startIcon={busy === "adding" ? <CircularProgress size={11} /> : <AttachFileIcon sx={{ fontSize: 14, ...(over && !files.length ? { visibility: "hidden", width: 0 } : {}) }} />}
            sx={{ color: DIM, textTransform: "none", fontSize: 11.5 }}>
            {over ? files.length ? "\u00a0" : "None" : busy === "adding" ? "Attaching…" : label("attach", files.length ? "more" : null)}
          </Button>
        ) : (promised || files.length) ? (
          // ...a draft that PROMISES one says so in the alert colour: sent here, the words would arrive without it (U17). A chat draft that
          // promises none says nothing - "a Teams message cannot carry a file" under every chat draft was a line, not a button (2026-10-22)
          <Typography variant="caption" sx={{ color: ALERT_INK }}>
            {`This reply mentions a file, but files can't be sent on ${channel} from here - reply by email to send it.`}
          </Typography>
        ) : null}
        <input ref={pick} hidden type="file" multiple disabled={disabled} onChange={(e) => add(e.target.files)} />
      </Box>
      {missing && mail && (
        <Typography variant="caption" sx={{ display: "block", mt: 0.5, color: ALERT_INK }}>
          This draft mentions an attachment and nothing is attached — it will send with the words only.
        </Typography>
      )}
      {mail && short.map((line) => <Typography key={line} variant="caption" data-tq-not-attached sx={{ display: "block", mt: 0.5, color: ALERT_INK }}>{line}</Typography>)}
      {err && <Typography variant="caption" sx={{ display: "block", mt: 0.5, color: ALERT_INK }}>{err}</Typography>}
    </Box>
  );
}
