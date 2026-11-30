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
        sx={{ ...fold, mt: 0, width: "100%", display: "grid", gridTemplateColumns: "minmax(0, 1fr) auto", columnGap: 1, color: DIM }}>
        <Box component="span" sx={{ color: INK, fontWeight: 600, fontSize: 12.5, overflow: "hidden", textOverflow: "ellipsis", whiteSpace: "nowrap" }}>
          {c.from || c.email || "Earlier message"}</Box>
        <Box component="span" sx={{ color: FAINT, fontSize: 11.5, whiteSpace: "nowrap" }}>{c.sent} {open ? "▾" : "▸"}</Box>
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

// the earlier mails in message `mid`, newest first - nothing drawn for a message with none
export function MailChain({ mid, links }) {
  const [chain, setChain] = useState(null);
  useEffect(() => {
    let live = true;
    if (typeof mid !== "number") return undefined;
    api.get(`/api/messages/${mid}`).then(({ data }) => live && setChain(data?.Chain || [])).catch(() => live && setChain([]));
    return () => { live = false; };
  }, [mid]);
  if (!chain?.length) return null;
  return (
    <Box data-tq-chain={chain.length} sx={{ mt: 0.8, minWidth: 0 }}>
      <Typography sx={{ color: DIM, fontSize: 12, fontWeight: 600, mb: 0.2 }}>Earlier in this email · {chain.length}</Typography>
      {chain.map((c, i) => <ChainMail key={i} c={c} links={links} />)}
    </Box>
  );
}
