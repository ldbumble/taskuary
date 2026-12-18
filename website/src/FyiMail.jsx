import React, { useState } from "react";
import api from "./api.js";
import { Attachments, mentionsPicture } from "./Attachments.jsx";
import { LinkedText, fmtDateTime } from "./ui.jsx";
import { MailChain } from "./MailText.jsx";
import { openIn, remotePicture, wordsOnly } from "./mailLinks.js";
import "./fyiMail.css";

function addresses(doc) {
  try {
    const r = JSON.parse(doc.RecipientsJson || "{}");
    const line = values => Array.isArray(values) ? values.filter(v => typeof v === "string").join(", ") : "";
    return [line(r.to), line(r.cc)];
  } catch { return []; }
}

function Sender({ doc }) {
  const name = doc.FromName || doc.FromEmail || "Unknown sender";
  const [to, cc] = addresses(doc);
  return <header className="fyi-envelope">
    <span className="fyi-avatar" aria-hidden="true">{name.trim().slice(0, 1).toUpperCase()}</span>
    <div>
      <div><span>From </span><strong>{name}</strong>{doc.FromEmail && name.toLowerCase() !== doc.FromEmail.toLowerCase() && <> &lt;{doc.FromEmail}&gt;</>}</div>
      {to && <div>To {to}</div>}
      {cc && <div>Cc {cc}</div>}
    </div>
    {doc.SentAt && <time>{fmtDateTime(doc.SentAt)}</time>}
  </header>;
}

function OtherMail({ row, render }) {
  const [open, setOpen] = useState(false);
  return <details onToggle={e => setOpen(e.currentTarget.open)}>
    <summary>{row.Direction === "out" ? "You" : row.FromName || row.FromEmail || "Unknown sender"}
      {row.SentAt && <time>{fmtDateTime(row.SentAt)}</time>}
      <span>{row.Subject}</span>
    </summary>
    {open && render(row.MessageId)}
  </details>;
}

export default function FyiMail({ doc, render }) {
  const [original, setOriginal] = useState(null);
  const [expanded, setExpanded] = useState(false);
  const [error, setError] = useState(false);
  const [busy, setBusy] = useState(false);
  const mail = original || doc;
  const raw = wordsOnly(mail.BodyText || "").trim();
  const read = wordsOnly(mail.ReadText || raw).trim() || raw;
  const lines = read.split("\n");
  const preview = lines.slice(0, 6).join("\n").slice(0, 520).trimEnd();
  const more = mail.MayHaveMore || raw !== read || preview !== read;
  const content = expanded ? raw : preview;
  const toggle = async () => {
    if (!mail.MayHaveMore) { setExpanded(!expanded); return; }
    setBusy(true); setError(false);
    try {
      const { data } = await api.get(`/api/messages/${doc.MessageId}/full-email`);
      if (data?.MessageId !== doc.MessageId || !data.BodyText) throw Error();
      setOriginal(data); setExpanded(true);
    } catch { setError(true); }
    finally { setBusy(false); }
  };
  return <article className="fyi-mail">
    <Sender doc={mail} />
    <div className="fyi-mail-body"><LinkedText text={content} links={mail.Links} />
      {!expanded && (mail.MayHaveMore || preview !== read) && "…"}
    </div>
    <div className="fyi-mail-actions">
      {(more || expanded) && <button type="button" disabled={busy} aria-expanded={expanded} onClick={toggle}>
        {busy ? "Loading email…" : error ? "Retry" : expanded ? "Show less" : "Read more"}
      </button>}
      {mail.SourceLink && <a href={mail.SourceLink} target="_blank" rel="noreferrer">{openIn(mail)} ↗</a>}
    </div>
    {error && <div role="status">Only the saved preview is available. Couldn’t load the full email from Outlook.</div>}
    <Attachments messageId={doc.MessageId} canFetch={mentionsPicture(mail.BodyText)} dense
      bare={!raw ? { remote: remotePicture(mail.BodyText) } : null} />
    {!!mail.Chain?.length && !(expanded && raw !== read) && <MailChain chain={mail.Chain} links={mail.Links} />}
    {!!doc.Thread?.length && <section className="fyi-mail-thread" aria-label="Other messages in this conversation">
      <strong>Also in this conversation · {doc.Thread.length}</strong>
      {doc.Thread.map(row => <OtherMail key={row.MessageId} row={row} render={render} />)}
    </section>}
  </article>;
}
