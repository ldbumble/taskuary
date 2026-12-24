import { label } from "./buttons.js";
// THE ENVELOPE ON A DRAFT: who it goes to, who is copied, what rides with it.
//
// Review has always read these out of the review's `Deliver` blob. The task page's Reply card now
// shows the same three facts above the same draft, and two readings of one JSON column is how the
// two surfaces start disagreeing about what a reply looks like - so they read it from here.
export const deliveryMeta = (review) => {
  try { return JSON.parse(review?.Deliver || "null") || {}; } catch { return {}; }
};
// Match outbound.new_mail and verdicts.send. A subject beginning with Re: says nothing about threading.
export function emailThread(review, original) {
  const m = deliveryMeta(review);
  const fresh = m.kind ? m.kind !== "reply" : !!(m.channel || (Array.isArray(m.to) ? m.to.length : m.to));
  if (fresh) return { label: "New email" };
  const mid = review.AnswersMid || review.MessageId;
  if (!mid) return { label: "Reply · Original unavailable" };
  const source = original?.MessageId === mid ? original : null;
  const mailbox = source?.SourceName || review.SourceName || "";
  if (m.moved || (review.From && mailbox.includes("@") && mailbox.toLowerCase() !== review.From.toLowerCase()))
    return { label: "New email · Sending from a different mailbox" };
  const sender = source?.FromName || review.FromName || source?.FromEmail || review.FromEmail;
  const mode = m.mode === "reply_all" ? "Reply all" : label("reply");
  const link = source?.SourceLink || review.OriginalLink || "";
  return { label: sender ? `${mode} · Original from ${sender}` : mode, sentAt: source?.SentAt || review.OriginalSentAt,
    subject: source?.Subject ?? review.Subject ?? "", href: /^https?:\/\//i.test(link) ? link : "" };
}
// THE ENVELOPE AS THIS CARD DREW IT, sent with its press (proposals.unlike_shown): who it goes to and who is copied, its subject, the mailbox
// it leaves from and each file on it - one changed on the server since is not what he read, and the press does not send under it
// ...and its From row where the read gave one (`From`, outbound.shown_from): a task moved to another profile since leaves from another mailbox
export const drawnEnvelope = (review) => { const m = deliveryMeta(review);
  return { to: m.to ?? null, cc: m.cc ?? null, bcc: m.bcc ?? null, subject: m.subject ?? null, mailbox: m.mailbox ?? null, ...(review?.From !== undefined ? { from: review.From } : {}),
    ...(review?.MessageId !== undefined || review?.AnswersMid !== undefined ? { answers: review.AnswersMid || review.MessageId || null } : {}),
    attachments: (Array.isArray(m.attachments) ? m.attachments : []).map((f) => ({ name: f?.name || "", sha256: f?.sha256 || "" })) }; };
// WHAT A PRESS OF THE CARD DOES, IN ITS OWN WORDS (the owner, 2026-11-16: "Accept and close" said "Sending…", then "Checking delivery…", then
// "Sent by email" over an invite he accepted): a calendar card's act - Accepting… / Accepted - and every other card's send (buttons.json states)
const CAL_VERB = { accept: "accept_invite", decline: "decline_invite", propose: "propose_time" };
export const pressVerb = (review) => { const m = deliveryMeta(review); return (m.kind === "calendar" && CAL_VERB[m.act]) || "approve"; };
export const pressWords = (review) => { const v = pressVerb(review); return { busy: label(v, "busy"), done: label(v, "done"), sentAs: v === "approve" ? "" : label(v, "done") }; };
// THE NAME RIDES WITH ITS ADDRESS: the envelope keeps bare addresses (what the send needs), so a redraft - which pins one - turned
// "Erin Blake <erin@…>" on the To line into the address alone. The sender's name is on the review: looked up by address.
const named = (a, review) => {
  const e = String(a || "").trim(), { FromName: n, FromEmail: em } = review || {};
  return n && em && !e.includes("<") && e.toLowerCase() === String(em).trim().toLowerCase() ? `${n} <${e}>` : e;
};
// Stored arrays already identify each recipient. Only legacy display strings need
// the comma-in-name heuristic. In the editor an unquoted separator always starts
// another entry, so an incomplete address reaches validation instead of disappearing.
export const addressLines = (to, typed = false) => {
  if (Array.isArray(to)) return to.map(a => String(a || "").trim()).filter(Boolean);
  const text = String(to || ""), lines = [];
  let start = 0, addressed = false;
  for (const match of text.matchAll(/"(?:\\.|[^"\\])*"|<[^<>]*>|@|[,;]/g)) {
    const token = match[0];
    if (token === "@" || token.startsWith("<")) addressed = true;
    else if (token === ";" || (token === "," && (typed || addressed))) {
      lines.push(text.slice(start, match.index).trim());
      start = match.index + 1;
      addressed = false;
    }
  }
  return [...lines, text.slice(start).trim()].filter(Boolean);
};
export const bareAddresses = (to) => addressLines(to, true)
  .map(line => (line.match(/^[^<>]*<([^<>]+)>$/)?.[1] || line).trim());
export const deliveryRecipients = (review) => {
  const lines = addressLines(deliveryMeta(review).to).map(a => named(a, review));
  if (lines.length) return lines;
  if (review?.FromName && review?.FromEmail) return [named(review.FromEmail, review)];
  return [review?.FromName || review?.FromEmail || review?.ConversationId || "this conversation"];
};
export const deliveryTo = (review) => deliveryRecipients(review).join(", ");
// AN EMAIL WITH NOBODY TO GO TO (the owner, 2026-11-09: "To: <a bank's name>" - "it needs to be email address"): an envelope whose To
// holds no address - empty, or a name an older draft carried - asks for one; a reply to an inbound message carries no To, and is not it
export const needsAddress = (review) => {
  const raw = deliveryMeta(review).to;
  return raw !== undefined && !(Array.isArray(raw) ? raw : [raw]).some((a) => String(a || "").includes("@"));
};
export const deliveryFiles = (review) => {
  const raw = deliveryMeta(review).attachments;
  return Array.isArray(raw) ? raw.filter((f) => f && f.name) : [];
};
export const deliveryCc = (review) => {
  const raw = deliveryMeta(review).cc;
  return Array.isArray(raw) ? raw.filter(Boolean) : [];
};
// ...BCC the same way, and the SUBJECT the email card shows (the owner, 2026-11-08: one email card): the envelope's, else "Re:" the mail answered
export const deliveryBcc = (review) => {
  const raw = deliveryMeta(review).bcc;
  return Array.isArray(raw) ? raw.filter(Boolean) : [];
};
export const deliverySubject = (review) => {
  const own = String(deliveryMeta(review).subject || "").trim(), theirs = String(review?.Subject || "").trim();
  return own || (theirs ? (/^re:/i.test(theirs) ? theirs : `Re: ${theirs}`) : "");
};
// A chat has members, not recipients: name the room so "TO Sarah" does not read as a DM when it
// is a channel everyone can see.
const ROOMS = ["whatsapp", "teams", "slack", "telegram", "discord", "imessage"];
// ...and with no room named, the app by its own name - "Erin Blake in teams" read as a typo (the scenario run, 2026-11-06)
const APP = { teams: "Teams", slack: "Slack", telegram: "Telegram", discord: "Discord", imessage: "iMessage" };
// ...and AN EMAIL OF ITS OWN BY ITS OWN ENVELOPE (the walks, 2026-11-18): set up on a chat's task it read "To Erin Blake", the chat's sender, and
// went to gail@ - the envelope's channel is the one the send takes
// ...THE CHANNEL A CARD'S PRESS SENDS ON, the one fact every surface reads it from (verdicts._send_snapshot): a reply goes back on the message it
// answers; anything else by its envelope's channel. An email set up on a chat's or a report's task read the task's channel, and was drawn as
// a chat's reply - "To" alone, read-only, no Cc row and no Bcc, under a button "copying 1" (the owner's live app, 2026-12-07)
export const deliveryChannel = (review) => { const m = deliveryMeta(review);
  return String((m.kind === "reply" ? review?.Channel || m.channel : m.channel || review?.Channel) || "").toLowerCase(); };
export const replyContext = (review) => {
  const channel = deliveryChannel(review);
  if (!ROOMS.includes(channel)) return deliveryTo(review);
  // ...by the person's name: a chat's address is a phone or chat id ("Ray Colton <15550000332@s.whatsapp.net>"), nothing a person reads;
  // and a one-to-one chat is named after them, so it is no room to name ("Ray Colton in Ray Colton", the stress run 2026-11-05)
  const who = review?.FromName || deliveryTo(review), room = review?.SourceName;
  if (room && room === review?.FromName) return who;
  return `${who} in ${room || (channel === "whatsapp" ? "the chat" : APP[channel])}`;
};
// WHO IT WENT TO, ALL OF THEM (the walk, 2026-11-17: a mail to Erin copying Gail read "To erin@" on its sent card while the agent said it went
// to both): what went names its Cc as well. The To box keeps replyContext alone - its save is the To, and a Cc in it would send as a To.
export const sentTo = (review) => { const cc = deliveryCc(review); return `${replyContext(review)}${cc.length ? `, copying ${cc.join(", ")}` : ""}`; };
// ...and THE SENT CARD OF A REVIEW, one reading wherever it is drawn (SentCard: in its turn, or the card itself once its Send went, 2026-11-17).
// `text`: the words that went where the review has not been read again yet
export const sentCardOf = (review, text = "") => ({ id: review.ReviewId, text: text || review.FinalText || review.DraftText, channel: deliveryChannel(review),
  done: pressWords(review).sentAs, to: sentTo(review), subject: deliverySubject(review), at: review.DecidedAt });
// THE VERSIONS OF A CARD'S WORDS ITS AGENT GAVE FOR HIM TO PICK FROM (agenttools.versions_of: `versions` [{label, text}] on a reply, an email or
// a post - walk 22, 2026-11-25; 2026-11-27): its own list, [] for words of one. And the pick the card draws for them - VISIBLE CHOICES, a
// button each by its label, as every card with choices draws them (Artifact `picks`; the owner, 2026-11-29): the one the box holds lit, none
// once he changed the words, and a pick puts that version in the box, exactly as its agent wrote it.
export const versionsOf = (review) => {
  try {
    const versions = JSON.parse(review?.Versions || "[]");
    if (!Array.isArray(versions)) return [];
    // The selection is recovered from the draft words. Only the first matching label can light up.
    const unique = new Map();
    versions.forEach((x, i) => {
      const text = String(x && typeof x === "object" ? x.text ?? "" : x);
      const key = text.trim();
      if (!unique.has(key)) unique.set(key, { label: String(x?.label || `Version ${i + 1}`), text });
    });
    return unique.size > 1 ? [...unique.values()] : [];
  } catch { return []; }
};
export const versionPick = (versions, text, editable, onPick, outcome = "used") => {
  if (versions.length < 2) return [];
  const same = (a, b) => String(a ?? "").trim() === String(b ?? "").trim(), at = versions.findIndex((v) => same(v.text, text));
  return [{ key: "version", type: "picks", label: `${versions.length} draft options`,
    hint: `Only the draft below will be ${outcome}.`, value: at, editable, onChange: (i) => onPick(versions[Number(i)].text),
    choices: versions.map((v, i) => ({ value: i, label: v.label })) }];
};
