// A MAIL AS IT READS (the owner, 2026-11-30: "Show the whole email" showed the note alone - the chain it forwarded was nowhere, and the note
// wore its sender's signature and legal notice): the note's words with its signature block folded under it (mailNote.noteOf), and the earlier
// mails quoted under it as the mails they are, newest first, each opening in place (the server's triage.chain) - fetched only when opened.
import React, { useEffect, useState } from "react";
import { Box, Typography } from "@mui/material";
import api from "./api";
import { LinkedText } from "./ui.jsx";
import { noMailto, noteOf, noteLine } from "./mailNote.js";
import { BORDER, DIM, FAINT, INK } from "./theme.jsx";

const fold = { appearance: "none", font: "inherit", bgcolor: "transparent", border: 0, p: 0, cursor: "pointer", textAlign: "left",
  color: FAINT, fontSize: 12, display: "block", mt: 0.4, "&:hover": { color: INK } };

// the note, and its signature block a press away - never gone
export function NoteText({ text, links }) {
  const [open, setOpen] = useState(false);
  const { note, tail } = noteOf(noMailto(text));
  return <>
    <LinkedText text={note || tail} links={links} />
    {note && tail && <Box component="button" type="button" data-tq-note-tail="" aria-expanded={open} title={open ? "Fold the signature" : "The signature under it"}
      onClick={(e) => { e.stopPropagation(); setOpen((v) => !v); }} sx={fold}>{open ? "▾" : "· · ·"}</Box>}
    {note && tail && open && <Box component="span" data-tq-note-tail-text="" sx={{ display: "block", color: FAINT, fontSize: "0.9em", mt: 0.3 }}>
      <LinkedText text={tail} links={links} /></Box>}
  </>;
}

function ChainMail({ c, links }) {
  const [open, setOpen] = useState(false);
  return (
    <Box data-tq-chain-mail="" sx={{ borderTop: `1px solid ${BORDER}`, py: 0.6, minWidth: 0 }}>
      <Box component="button" type="button" aria-expanded={open} onClick={(e) => { e.stopPropagation(); setOpen((v) => !v); }}
        sx={{ ...fold, mt: 0, width: "100%", display: "grid", gridTemplateColumns: "minmax(0, max-content) minmax(0, 1fr) auto", columnGap: 1, color: DIM }}>
        <Box component="span" sx={{ color: INK, fontWeight: 600, fontSize: 12.5, overflow: "hidden", textOverflow: "ellipsis", whiteSpace: "nowrap" }}>
          {c.from || c.email || "Earlier message"}</Box>
        {/* ...in a narrow column the day gives way, never the sender */}
        <Box component="span" sx={{ color: FAINT, fontSize: 11.5, whiteSpace: "nowrap", overflow: "hidden", textOverflow: "ellipsis", textAlign: "right" }}>
          {c.sent}</Box>
        <Box component="span" sx={{ color: FAINT, fontSize: 11.5 }}>{open ? "▾" : "▸"}</Box>
        {!open && <Box component="span" sx={{ gridColumn: "1 / -1", fontSize: 12.5, overflow: "hidden", textOverflow: "ellipsis", whiteSpace: "nowrap" }}>
          {noteLine(c.text).replace(/\s+/g, " ") || c.subject}</Box>}
      </Box>
      {open && <Box sx={{ mt: 0.4, minWidth: 0 }}>
        {(c.to || c.subject) && <Typography sx={{ color: FAINT, fontSize: 11.5, overflowWrap: "anywhere" }}>{[c.to && `to ${noMailto(c.to).replace(/\s*<[^>]*>/g, "")}`, c.subject].filter(Boolean).join(" · ")}</Typography>}
        <Typography component="div" sx={{ color: INK, fontSize: 13, lineHeight: 1.5, whiteSpace: "pre-wrap", overflowWrap: "anywhere", mt: 0.3 }}>
          <NoteText text={c.text} links={links} /></Typography>
      </Box>}
    </Box>
  );
}

// the earlier mails in message `mid`, newest first - nothing drawn for a message with none; `chain` where the caller holds the message already
export function MailChain({ mid, chain: had = null, links }) {
  const [got, setChain] = useState(null), chain = had || got;
  useEffect(() => {
    let live = true;
    if (had || typeof mid !== "number") return undefined;
    api.get(`/api/messages/${mid}`).then(({ data }) => live && setChain(data?.Chain || [])).catch(() => live && setChain([]));
    return () => { live = false; };
  }, [mid, had]);
  if (!chain?.length) return null;
  return (
    <Box data-tq-chain={chain.length} sx={{ mt: 0.8, minWidth: 0 }}>
      <Typography sx={{ color: DIM, fontSize: 12, fontWeight: 600, mb: 0.2 }}>Earlier in this email · {chain.length}</Typography>
      {chain.map((c, i) => <ChainMail key={i} c={c} links={links} />)}
    </Box>
  );
}

// THE WHOLE EMAIL, wherever it opens (the owner, 2026-12-02: a reply on an older chain opened from its row as one long text - the quoted
// "From: / Sent: / To: / Subject:" blocks plain among the words): the note over the mails it was written on, each its own row under its
// sender. `doc` is /api/messages/<id>, its Chain the server's split (triage.chain); `note`, what they wrote this time. A mail with nothing
// split off has no chain to draw, and its words as they came stand (`wholeOf` null)
export const wholeOf = (doc) => (doc?.Chain?.length ? doc.Chain : null);
export const WholeMail = ({ doc, note }) => (
  <Box data-tq-whole-mail="" sx={{ whiteSpace: "pre-wrap", overflowWrap: "anywhere", minWidth: 0 }}>
    <NoteText text={note} links={doc.Links} />
    <Box sx={{ whiteSpace: "normal" }}><MailChain chain={wholeOf(doc)} links={doc.Links} /></Box>
  </Box>
);
