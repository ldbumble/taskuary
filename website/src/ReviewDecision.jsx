// ONE DECISION, WHEREVER IT IS SHOWN. What they wrote, what we would say back, and the verdict
// buttons - extracted from the review queue so the task page can hold the decision instead of
// sending you to another tab to make it (2026-09-22). A proposal (a skill, a setting, an
// action) renders through the same card: proposalPresentation() gives it its own title, its
// destination and its own labels, and nothing is sent to a sender.
import React, { useCallback, useEffect, useRef, useState, useSyncExternalStore } from "react";
import { cardEdit, seedEdit, holdEdit, onHeld, keepEdits, unsaved, onSaveChange, saveFailed, savedEdit, flushEdit, SAVE_ERROR } from "./heldEdits.js";
import { Alert, Box, Button, Typography, Menu, MenuItem } from "@mui/material";
import api from "./api";
import { savedSignature, signedDraft } from "./emailSignature.js";
import { lastSignature, readSignature } from "./signatureRead.js";
import { cardArtwork, SignatureTable } from "./AgentSignature.jsx";
import ReplyFiles from "./ReplyFiles.jsx";
import { holdInView } from "./inView.js";
import { filesPromised, filesShort } from "./replyFiles.js";
import { aboutOf } from "./bulkCard.js";
import { cardHead, codeBody, cardWhy, outcomeOf, proposalFrom, proposalPresentation, receiptOf, resultOf, reviewStatusLabel, reviewText } from "./reviewProposal.js";
import { actionFor, asLeft, boxWords, cardOf, changed, choiceOf, faceOf, fieldsOf, hasBox, headOf, isPoll, lengthOf, pollError, postHead, pressable as actPressable, pressOf, shownOf, textKey, valuesOf, wordsOf } from "./actionCard.js";
import { MovedPast } from "./PassedCard.jsx";
import { ASIDE_SAID, actState as stateOf, asLive, cardState, deliveryState as reviewDeliveryState, hearViews, isOpen, savedSendFailure, sendFix, triesAgain, viewOf, viewsHeard } from "./cardView.js";
import { FileDialog } from "./PublishedPages.jsx";
import { OFFER_HINT, OFFER_LABEL, useCloseoutState } from "./closeoutState.js";
import { PANEL2, BORDER, DIM, FAINT, INK } from "./theme.jsx";
import { ChannelIcon, timeAgo, cleanText, splitQuoted } from "./ui.jsx";
import { hasLogo } from "./logos.jsx";
import { emailThread, deliveryBcc, deliveryCc, deliveryChannel, deliveryFiles, deliveryMeta, deliveryRecipients, deliverySubject, drawnEnvelope, needsAddress, pressWords, replyContext, sentCardOf, sentTo, versionPick, versionsOf } from "./replyDelivery.js";
import { cardLook, endPress, hearMarks, markOf, pressMark, sentMark, sentSaid, sentTitle, WENT } from "./sentLine.js";
import { fmtDateTime } from "./dates.js";
import { acted, announce, useLit, useVerbs } from "./actionRow.js";
import { useFoldBar } from "./foldBar.js";
import { hint as btnHint, label as btn } from "./buttons.js";
import { boxText, editAfterRefile, heldWords } from "./replyDraft.js";
import { draftState, failureHead, failureWhy, replySendFailure } from "./sendState.js";
import { copyDraft, copyText, failLine, landed, landedSend, press, runs, whyNot } from "./press.js";
import { settle } from "./chatStore.js";
import { liveUp } from "./live.js";
import { openAppLink } from "./appLinks.js";
import { howToOpen } from "./bugReportOpen.js";
import { pageOpen, pageWhy, PAGE_SHOW } from "./browserSplit.js";
// CONNECT OPENS THE CONNECTION'S OWN PAGE, as from Settings (the owner, 2026-12-03: no form ever opens inside a card - its setup under the
// card took a 442 px post to 1088): he connects there and comes back to the same card, whose press then goes through the connection
const connectRun = (href) => () => openAppLink(href);
import { FOCUS_RING, pressable } from "./pressable.js";
import { draftCanSend, useCapabilities } from "./capabilities.js";
import { bookedOf, gridView } from "./availability.js";
import { blankSpans } from "./blanks.js";
import { outputRow } from "./taskOutputs.js";
import { InBulk, LineSettled, ReviewCard } from "./Artifact.jsx";
import { answeredAny, answerLine, answersFor, answersOf, askedAnswers, askedCard, askedOpen, askFields, byLine, heldPick, picker } from "./questionsCard.js";
const hint = btnHint;

// What they wrote, above what we would say back. The queue used to show only the draft: you
// approved an answer without the question in front of you, or opened the task to find it. Four
// lines of the inbound message, the rest one click away.
const Inbound = ({ r }) => {
  const [full, setFull] = useState(false);
  const { latest } = splitQuoted(cleanText(r.Preview || ""));
  const preview = useRef(null);
  const [long, setLong] = useState(false);
  useEffect(() => {
    const el = preview.current;
    if (!el) return;
    const measure = () => setLong(el.scrollHeight > 4 * parseFloat(getComputedStyle(el).lineHeight) + 1);
    measure();
    if (!window.ResizeObserver) return;
    const resize = new ResizeObserver(measure);
    resize.observe(el);
    return () => resize.disconnect();
  }, [latest]);
  if (!latest) return null;

  return (
    <Box sx={{ mb: 1, px: 1.25, py: 0.85, bgcolor: PANEL2, border: `1px solid ${BORDER}`, borderRadius: 1.5, borderLeft: "3px solid var(--tq-border-strong, #6f8a6e)" }}>
      <Typography variant="caption" sx={{ color: FAINT, display: "block", mb: 0.25 }}>
        {r.FromName || r.FromEmail || "they"} wrote{r.SentAt ? ` · ${timeAgo(r.SentAt)}` : ""}
      </Typography>
      <Typography ref={preview} variant="body2" sx={{ color: INK, whiteSpace: "pre-wrap", overflowWrap: "anywhere", lineHeight: 1.5,
        ...(full ? {} : { display: "-webkit-box", WebkitLineClamp: 4, WebkitBoxOrient: "vertical", overflow: "hidden" }) }}>
        {latest}
      </Typography>
      {long && (
        <Typography component="button" type="button" aria-expanded={full} variant="caption" onClick={() => setFull((f) => !f)}
          sx={{ ...FOCUS_RING, p: 0, minHeight: 24, border: 0, bgcolor: "transparent", color: "var(--tq-link, #55697a)", fontWeight: 600, cursor: "pointer", display: "block", mt: 0.35, "&:hover": { textDecoration: "underline" } }}>
          {full ? "Show less" : "Show full message"}
        </Typography>
      )}
    </Box>
  );
};

export const InvoiceLine = ({ meta }) => (
  <Box sx={{ display: "flex", gap: 2, flexWrap: "wrap", mb: 1, px: 1.25, py: 0.8,
    bgcolor: "var(--tq-inset, #eef1ec)", border: "1px solid var(--tq-border, #d9e0d6)", borderRadius: 1.5 }}>
    <Typography variant="caption" sx={{ color: INK, fontWeight: 600 }}>{meta.customer}</Typography>
    <Typography variant="caption" sx={{ color: INK }}>${Number(meta.amount || 0).toFixed(2)}</Typography>
    <Typography variant="caption" sx={{ color: DIM }}>last month: {meta.previous_amount == null ? "—" : `$${Number(meta.previous_amount).toFixed(2)}`}</Typography>
    {meta.invoice_number && <Typography variant="caption" sx={{ color: DIM }}>Zoho {meta.invoice_number}</Typography>}
  </Box>
);

// A CALENDAR ANSWER (calwrite.py) says what the calendar will be told - the act, the meeting, the time, and what it clashes with -
// where an email says who it goes to. The box under it is the note that rides along, and may be left empty.
// THE OWNER'S EDIT OUTLIVES THE CARD (the 2026-10-25 sweep): it lived in the card's own state, so a look at Reports or another row - anything
// that drew the task again - put the filed draft back and " Regards, Alex" was gone, with nothing said. Held per draft as filed: a new draft
// (Redraft, the server's own) starts from itself.
// ...and the CC the owner added with it (the overnight walk, 2026-10-27: Priya looped in, a look at another row, and the CC was back to
// "+ loop someone in" while the edited words stood - Send would have gone without her)
// ...and ONE DRAFT IN TWO PLACES reads the same in both (the agent's draft, 2026-11-02: Close out and the pop-up over the terminal): an edit in
// either is told to the other card on the same draft, so a Send from either sends what the owner last typed
// ...kept by the card's review, wherever it is drawn (heldEdits.js: one store for every card that takes his words)
const heldEdit = cardEdit;
const hold = (r, part) => holdEdit(r.ReviewId, part);
// ...and on the server as he types (heldEdits.js): what is in a box is his there too, never written over
keepEdits((id, edit) => api.post(`/api/reviews/${id}/held`, { edit }));

function DraftSaveWarning({ id }) {
  const failed = useSyncExternalStore(onSaveChange, () => saveFailed(id), () => false);
  const [retrying, setRetrying] = useState(false);
  if (!failed) return null;
  return <Alert severity="warning" data-tq-unsaved="" sx={{ mb: 1 }}
    action={<Button color="inherit" disabled={retrying} onClick={async () => {
      setRetrying(true);
      try { await flushEdit(id); } finally { setRetrying(false); }
    }}>{retrying ? "Saving…" : "Retry save"}</Button>}>
    Draft not saved. Keep this tab open to avoid losing your edits.
  </Alert>;
}

const CAL_ACT = { accept: btn("accept_invite"), decline: btn("decline_invite"), propose: "Propose", schedule: "Invite" };
// ...and ITS PRESS SAYS THE ACT (the owner, 2026-11-08: "fix it like email or all other actions"): the card the agent set up is pressed as
// what it does - Accept, Decline, Propose this time, Send invite - where an email's says Send
export const CAL_PRESS = { accept: btn("accept_invite"), decline: btn("decline_invite"), propose: "Propose this time", schedule: "Send invite" };
// ...and an invite's other answers beside it (POST /api/messages/{mid}/calendar - the row's own road): Accept and Decline tell the calendar at
// their press, in place of this answer; a new time is set up instead (with none named, the first free one) and waits for the lit press
const CAL_OTHER = { accept: btn("accept_invite"), decline: btn("decline_invite"), propose: btn("propose_time") };
// ...the ones that fold into the line's ▾ when it is tight (foldBar): Send never does
const CAL_RANKS = Object.fromEntries(Object.keys(CAL_OTHER).map((a) => [`cal:${a}`, 1]));
// WHAT A SHARE SHARES, OVER ITS PRESS (the owner, 2026-11-08: "the agent shows the dashboard inline in the chat"): the dashboard as Reports
// draws it, from its last run - lazy, so a card with none never loads the charts
const Dashboard = React.lazy(() => import("./dashboard/Dashboard.jsx"));
const ViewSpec = React.lazy(() => import("./ViewSpec.jsx"));
// ...AS LAST READ, ON ITS FIRST FRAME (recorded 2026-11-12: each time the task was opened its card stood at "Loading…" and then grew by the
// dashboard's ~370 px, the chat above it moving up by as much): the read still follows, and what it brings is the newest word
const DASHBOARDS = new Map();
export function SharedDashboard({ report, title }) {
  const [got, setGot] = useState(() => DASHBOARDS.get(report) || null);
  useEffect(() => { let live = true; setGot(DASHBOARDS.get(report) || null);
    api.get(`/api/dashboards/${report}`).then(({ data }) => { DASHBOARDS.set(report, data); if (live) setGot(data); }).catch(() => live && setGot((g) => g || {}));
    return () => { live = false; }; }, [report]);
  // ...ITS ROOM HELD FROM THE FIRST FRAME (decided 2026-11-12, the sweep's task 32 on a first open: "Loading…" 26 px, then the dashboard 420 px,
  // everything above it moving up): while it is read, and with its charts, it is a view's room (--v-body), scrolled inside; only "not run yet" is a line
  const room = !got || got.data ? { height: "var(--v-body)" } : { maxHeight: "var(--v-body)" };
  return <Box data-tq-shared-dashboard={report} sx={{ mb: 1, border: `1px solid ${BORDER}`, borderRadius: 1.5, overflow: "hidden", ...room, overflowY: "auto", boxSizing: "border-box" }}>
    <Typography variant="caption" sx={{ display: "block", px: 1.25, pt: 0.75, color: INK, fontWeight: 600 }}>{title || "Dashboard"}
      <Box component="a" href={`#report=${report}`} sx={{ ml: 1, color: "var(--tq-link, #55697a)", fontWeight: 400 }}>Open it</Box></Typography>
    {got?.data ? <React.Suspense fallback={null}><Dashboard spec={got.config} data={got.data} /></React.Suspense>
      : <Typography variant="caption" sx={{ display: "block", px: 1.25, pb: 0.75, color: FAINT }}>{got ? "It has not run yet." : "Loading…"}</Typography>}
  </Box>;
}

// `onOpenTask` is optional: on the task page you are already there.
// `closeout` is the task's pending close-out (merge the PR, close the issue): given beside its reply, the two are
// ONE decision on this card, and the close-out runs first (verdicts.decide's reply_text).
// ONE CARD, ITS ACT AND DISMISS (the owner, 2026-11-27: "reply card should have mark done, remind me those should be on the task"): Send (or
// the act's Approve) and Dismiss. Mark done and Remind me are the task's own moves (taskMoves), never drawn a second time on a card.
// `onSent`: a send or close-out that went through - the task page reads the task again.
// `toRow`: the decision's buttons are drawn by the action row above the chat line (layout B), not here - the same handlers, registered.
// A chat reply that has to carry a file is the same card by email instead (U17; wrapup.by_email) - wherever the card is drawn.
// `went`: on a card whose Send went, what the press did to the task beside it ({closing, kept}, TaskPage sentHere) - its sent card says it.
// ...an act a connector declares a card for (a post, a tracker comment) is drawn as that card (ActionCard.jsx), wherever its proposal shows -
// the same decide road, its own face
// `past`: the chat moved past it - the card as it stood while it waited, every button greyed, nothing registered on the row (MovedPast)
// A PRESS WHOSE ANSWER SETTLED ITS ROW READS NOTHING AGAIN (design gap 2: approve is one POST and no GET - it was guessed, then the task, the
// rail and the chat were each read again behind it): the page's one copy of the chat says what came of it (press.js `settled`), and whatever the
// press set moving - the agent's next turn, the rail's row - is pushed as it is written, and the chat is polled once by its name (chatStore
// settle -> useConversation), so a lost push never leaves the next card undrawn. With the socket down nothing is pushed: read as before
export const reads = (o) => !(o?.settled && liveUp());
// ...every card is drawn again when any read of the page brings a newer word on a card (cardView.noteRead): never by the read it came with alone
export const useNewestViews = () => useSyncExternalStore(hearViews, viewsHeard, viewsHeard);
// ...drawn again only when what it is handed changed, or a newer word on a card landed (memo: a chat of thirty cards drew every one at each draw of its page)
export default /* @__PURE__ */ React.memo(function ReviewDecision({ past = false, ...props }) {
  useNewestViews();
  const r = past ? asLive(props.review) : props.review, act = cardOf(r), aside = past ? viewOf(props.review).aside : "";
  return act ? <ActReview row={act} tid={r?.TaskId} onChanged={props.onChanged} past={past} aside={aside} />
    : <MovedPast on={past}><Decision {...props} review={r} past={past} aside={aside} toRow={!past && props.toRow} /></MovedPast>;
});
function useEmailSignature(enabled, mailbox) {
  const [settings, setSettings] = useState(lastSignature);
  useEffect(() => {
    if (!enabled) return undefined;
    let live = true; readSignature().then((data) => { if (live && data) setSettings(data); });
    return () => { live = false; };
  }, [enabled]);
  if (!enabled) return { signature: "" };
  // Never what a press waits for: Send is lit from the start and sends the box as it stands (rule 11)
  return { signature: savedSignature(settings, mailbox),
    supportsArt: !!settings?.animated_email };
}

function EmailThread({ info, subject }) {
  const date = fmtDateTime(info.sentAt);
  return <Box sx={{ fontSize: 12, lineHeight: 1.5, overflowWrap: "anywhere" }}>
    <Box component="strong">{info.label}</Box>
    {date && ` · ${date}`}
    {info.href && <> · <Box component="a" href={info.href} target="_blank" rel="noopener noreferrer"
      sx={{ color: "inherit", textUnderlineOffset: "2px", whiteSpace: "nowrap" }}>View original ↗</Box></>}
    {info.subject != null && info.subject !== subject && <Box>Original subject · {info.subject || "(no subject)"}</Box>}
  </Box>;
}
function Decision({ review: r, original, closeout, onChanged, onOpenTask, onSent = null, toRow = false, simulated = false, onDrop = null, why = "", went = null, past = false, aside = "" }) {
  const inBulk = React.useContext(InBulk);     // ...a row of a bulk card draws no foot of its own: its Attach stays with its files
  // ...a card moved past shows the words he left on it, as a live one does (heldEdits.cardEdit) - only its buttons are greyed
  const heldOf = heldEdit;
  const [text, setTextNow] = useState(() => heldOf(r)?.text ?? null);   // the owner's edit; null means "the draft as filed"
  const setText = (v) => { hold(r, { text: v ?? null }); setTextNow(v); };
  const [cc, setCcNow] = useState(() => heldOf(r)?.cc ?? null);         // null means "the CC the draft was filed with"
  const setCc = (v) => { hold(r, { cc: v ?? null }); setCcNow(v); };
  // ...and BCC and the subject, held the same way (the owner, 2026-11-08: one email card, every field editable, edits go out with Send)
  const [bcc, setBccNow] = useState(() => heldOf(r)?.bcc ?? null), [subj, setSubjNow] = useState(() => heldOf(r)?.subject ?? null);
  const setBcc = (v) => { hold(r, { bcc: v ?? null }); setBccNow(v); };
  const setSubj = (v) => { hold(r, { subject: v ?? null }); setSubjNow(v); };
  const [ccOpen, setCcOpen] = useState(false), [bccOpen, setBccOpen] = useState(false), [cmdOpen, setCmdOpen] = useState(false), [copied, setCopied] = useState(null);
  // ...a change's new words as he leaves them, box by box (proposals.as_left saves exactly these)
  const [words2, setWords2Now] = useState(() => heldOf(r)?.words ?? {});
  const setWords2 = (f) => { const n = f(words2); hold(r, { words: Object.keys(n).length ? n : null }); setWords2Now(n); };
  // ...and his answers to the agent's questions, by place (questionsCard.js), held as his other edits are
  const [answers, setAnswersNow] = useState(() => heldOf(r)?.answers ?? []);
  // ...his click on a choice is the press (questionsCard.pickSends): the one that answers the card sends it, once - the card's own decide
  const picks = useRef(null); picks.current ||= picker();
  const answer = (i, v) => { let send = false; const n = picks.current.pick(proposalFrom(r), answers, i, v, () => { send = true; });
    // ...held first, then sent: held under its own press it read as a draft that changed while it was saving, and the press was refused
    hold(r, { answers: answeredAny(n) ? n : null }); setAnswersNow(n); if (send) decide("approve", false, false, n); };
  const rNow = useRef(r); rNow.current = r;
  useEffect(() => { const f = (id) => { if (id !== rNow.current.ReviewId) return; const e = heldOf(rNow.current); setTextNow(e?.text ?? null); setCcNow(e?.cc ?? null);
    setBccNow(e?.bcc ?? null); setSubjNow(e?.subject ?? null); };
    return onHeld(f, r.ReviewId); }, [r.ReviewId]);
  // SENT STAYS SENT until the page's re-read takes the card away (the owner, 2026-10-26: "when you hit send on close out email it grey's
  // out and then turns blue again then closes"): busy still ends when the decide answers, as 2026-10-18 ruled, but the button after it
  // reads "Sent" and stays off - a blue Send again over a reply already gone invited a second press
  // ...and the send's press is the REVIEW'S (sentLine.markOf, 2026-11-17): this card drawn again mid-send, or after it went, reads where it stands
  // (the demo's own review is its own: its number may be a real one's)
  const rid = simulated ? `demo:${r.ReviewId}` : r.ReviewId, mark = useSyncExternalStore(hearMarks, () => (past ? null : markOf(rid)), () => (past ? null : markOf(rid))), look = cardLook(r, mark);
  const setMark = (m) => pressMark(rid, m);
  const [busyHere, setBusyHere] = useState(false);
  const setBusy = (b) => { setBusyHere(b); if (!b) endPress(rid); };
  const setSent = (s) => setMark(s ? { state: "sent" } : null);
  const sent = look === "sent", busyNow = !!busyHere || look === "going";
  const busy = busyNow || sent;
  // ...AND ONLY THE PRESSED BUTTON SAYS ITS WORD (the owner, 2026-12-14: "all buttons instant"): Dismiss pressed read "Sending…" on Send beside
  // it, as if the reply were going. `busyHere` is the verb pressed (true where a press names none: by email, release); the others only grey
  const saying = sent || (busyNow && busyHere !== "reject"), dismissing = busyHere === "reject";
  // ...AND THE PRESSED BUTTON SAYS WHAT IS HAPPENING (the owner, 2026-11-12: "the card button should say sending then close"): a spinner
  // beside "Sending…" while it goes, then "Sent" - in place, never a line above the card
  // (the row's verbs read the words; the card's own buttons draw them with the spinner - `sentOr` is the word, its look is `spinning`)
  // ...in the card's own words: an invite's Accept says Accepting… then Accepted (pressWords)
  const pw = pressWords(r);
  const sentOr = (w) => (sent ? pw.done : w);
  const [err, setErr] = useState("");
  const [sendErr, setSendErr] = useState("");       // approved, but the channel refused it
  // ...a pick's press that failed is pressed again by his next pick (questionsCard.pickSends)
  useEffect(() => { if (err || sendErr) picks.current.again(); }, [err, sendErr]);
  // ...and after a reload the review says so itself (savedSendFailure) - until he presses again: never closed away (locked rule 2)
  // A NEW DRAFT UNDER THE OPEN CARD IS SHOWN (editAfterRefile, 2026-11-04): the Assistant's rewrite landed and an emptied box stayed empty,
  // Send grey, under "✓ Rewritten" - the edit followed the card, not the draft it was made on. Another review in the same card starts from its own.
  const filed = reviewText(r), was = useRef({ rid: r.ReviewId, filed });
  useEffect(() => {
    const w = was.current; was.current = { rid: r.ReviewId, filed };
    if (w.rid !== r.ReviewId) { const e = heldOf(r); setTextNow(e?.text ?? null); setCcNow(e?.cc ?? null); return; }
    if (w.filed === filed) return;
    // ...BUT NEVER OVER WORDS HE TYPED (the owner, 2026-11-26): they stay in the box whatever is filed under them - the server writes no draft
    // over words it holds for him, so a new draft here is one he asked for himself (Redraft, a rewrite: his words taken back there), or one
    // filed in the moment before his keystrokes were saved, which keeps them
    const keep = unsaved(r.ReviewId) || !!String(heldWords(r.OwnerEdit)).trim();
    const now = editAfterRefile({ text, keep });
    if (now == null && text != null) hold(r, { text: null });
    setTextNow(now);
  }, [r.ReviewId, filed]);   // eslint-disable-line react-hooks/exhaustive-deps

  // ...a send that went is Sent whatever a read a beat behind still says of its delivery (2026-11-17: the frozen form came back over it)
  const delivery = reviewDeliveryState(r);
  const useAttempt = delivery.frozen && !delivery.awaitingAttempt;
  const filedDelivery = useAttempt ? { ...r, Deliver: JSON.stringify(delivery.envelope) } : r;
  const proposal = proposalPresentation(r);
  const changedWords = Object.fromEntries((proposal?.texts || []).filter((t) => words2[t.key] != null && words2[t.key] !== t.now).map((t) => [t.key, words2[t.key]]));
  const meta = deliveryMeta(r);
  const channel = deliveryChannel(r), isEmail = channel === "email";
  const { signature, supportsArt } = useEmailSignature(isEmail && !proposal && !past && !went && !simulated && !inBulk &&
    !delivery.frozen && r.Status === "pending" && !["calendar", "zoho_invoice"].includes(meta.kind),
    r.From || meta.mailbox || (meta.kind === "reply" ? r.SourceName : ""));
  // Only seed an untouched draft. The owner's edit (even removing the footer)
  // always wins. Approval submits the exact same value the card shows.
  // A pressed action freezes editing, but its DraftText is a JSON proposal.
  // Keep the same displayed field until its receipt arrives.
  const [approvedPreview, setApprovedPreview] = useState(null);
  const approved = approvedPreview?.rid === rid ? approvedPreview : null;
  const value = useAttempt && !proposal ? delivery.body
    : delivery.awaitingAttempt && approved ? approved.value
    : boxText({ text, draft: signedDraft(filed, signature) });
  const hasFooter = !!signature && value.endsWith("\n\n" + signature);
  const artwork = hasFooter && supportsArt && meta.format !== "html" ? cardArtwork(signature) : null;
  const message = artwork ? value.slice(0, -signature.length - 2) : value;
  const signatureArt = artwork && message.trim()
    ? { pet: artwork.pet, look: artwork.look, tone: artwork.tone, footer: signature } : null;
  // The sent marker can arrive before FinalText. Keep the approved preview
  // until the receipt supplies its own text, and never sign a receipt anew.
  const rememberPreview = () => setApprovedPreview(signatureArt ? { rid, value, message, artwork } : null);
  const ccNow = useAttempt ? deliveryCc(filedDelivery) : cc ?? deliveryCc(r);
  const bccNow = useAttempt ? deliveryBcc(filedDelivery) : bcc ?? deliveryBcc(r);
  // the subject the card shows: the owner's, else the envelope's (an agent's email), else "Re:" the mail it answers
  const subjFiled = deliverySubject(r), subjNow = useAttempt ? deliverySubject(filedDelivery) : subj ?? subjFiled;
  // ...whose To holds no address asks for one, and nothing sends until it has it (slots.address_for found nobody)
  const [recipientEditors, setRecipientEditors] = useState({});
  const editingRecipient = Object.values(recipientEditors).some(Boolean);
  const needsTo = isEmail && !proposal && !delivery.frozen && meta.kind !== "calendar" && needsAddress(r);
  const isCal = meta.kind === "calendar";             // an invite answered or a meeting booked: its note may be empty
  const newMeeting = isCal && meta.act === "schedule";
  const [switching, setSwitching] = useState("");
  // ...an invite's answer set up instead: drafted in its place (calwrite.draft replaces the pending one), the card read again
  const answerInstead = async (act) => {
    setSwitching(act); setErr("");
    try {
      const { data } = await api.post(`/api/messages/${r.MessageId}/calendar`, { act });
      if (!data?.ok) setErr(data?.say || "That answer could not be set up."); else onChanged?.();
    } catch (e) { setErr(e?.response?.data?.detail || "That answer could not be set up."); }
    finally { setSwitching(""); }
  };
  const co = closeout && !proposal ? proposalPresentation(closeout) : null;
  // the slots in a REPLY's box (blanks.js): a proposal's text is the agent's act, and a frozen one is past changing
  const blanks = proposal || isCal || delivery.frozen ? [] : blankSpans(value);
  // a reply to a GitHub PR/issue IS a comment on it, so the close-out carries it whatever the replies switch says
  const carried = !!co && String(r.Channel || "").toLowerCase() === "github";
  // can THIS draft leave: the channel's answer (capabilities.js, live as connections change) and the row's own - r.CanSend also
  // knows a draft with nobody to go to
  const caps = useCapabilities();
  const canSendIt = draftCanSend(caps, r);
  const sendable = canSendIt || carried;
  // one of the task's emails (slots.py) is not its close-out: sending it ticks that email and closes nothing
  const isSlot = r.Kind === "slot";
  const onTask = !proposal && !!r.TaskId && r.Kind !== "clarification" && !isSlot;
  // THE BUTTONS THAT ACT ON THE DRAFT ARE UNDER THE DRAFT (the owner, 2026-10-06): Send, ONE NAME wherever (buttons.json), and it only
  // sends: SENDING AND CLOSING ARE TWO STEPS (the owner, 2026-10-18) - the task's own Mark done is the close
  // ...a calendar card's press is its act, and a share's names who it is for (sharing.agent_share's `share`)
  const calWord = isCal ? CAL_PRESS[meta.act] : "", shareTo = String(meta.share?.to || "").split(/\s+/)[0];
  // ...and a letter from his other profile's mailbox moves its task there with the same press (workstreams.press_moves, the owner 2026-11-27)
  const copyCounts = isCal ? "" : [ccNow.length && `Cc ${ccNow.length}`, bccNow.length && `Bcc ${bccNow.length}`].filter(Boolean).join(" · ");
  const sendWord = calWord || (shareTo ? `Share with ${shareTo}` : r.Moves ? `Move to ${r.Moves.to} and send` : btn("approve")), stays = `the task stays open until you ${btn("close")}`;
  // A CHAT REPLY THAT PROMISES A FILE (U17): WhatsApp and the other chats carry words only, so a send went out with the promise and
  // without the file. The move becomes answering by email with the file; sending the words alone stays beside it.
  const chatFile = !proposal && !co && !isSlot && !r.Stale && !delivery.frozen && canSendIt
    && (channel || "email") !== "email" && (deliveryFiles(filedDelivery).length > 0 || filesPromised(r));
  // ...what its one word does: its press's own title, while it can be pressed. Never a line under the bar (the owner, 2026-12-14: "extra space on
  // bottom" - drawn there and hidden in every chat, it kept the card's under-room open, a blank band under Send)
  const thenSaid = simulated ? "This approves the fictional reply and completes the demo task. No email is sent."
    : co ? `${co.approveLabel} ${co.then}${sendable ? `, then sends your reply to ${replyContext(r)}` : ""} - and only that; ${stays}.`
    : chatFile ? `A ${channel} message cannot carry a file. Reply by email with the file, or send the words alone.`
    : isCal && !r.Stale ? `${sendWord} tells the calendar, with the note above if there is one - ${stays}.`
    : onTask && !r.Stale && canSendIt ? `${sendWord} sends this to ${replyContext(r)} - ${stays}.` : "";
  const thenLine = delivery.frozen ? "" : thenSaid;
  // ...and a press the server says runs (card.state_of `pressed`) is going wherever it was pressed - his phone, the eval's owner, this page
  // before a restart: drawn at the claim, never only once its act came back (eval round 2: 18 s of a lit card under a press that ran)
  const going = !sent && ((busyNow && mark?.pressed === "approve") || (!past && viewOf(r).state === "pressed"));
  const [coFail, setCoFail] = useState(null);       // the close-out itself refused: nothing was sent ({offers} = what fits instead)
  const [said, setSaid] = useState("");              // what Update branch / Re-run checks just did
  // THE CARD READS GITHUB FIRST (closeoutState.js): Close out is live only when this repo's rules let it merge now
  const coRid = closeout?.ReviewId || (proposal?.kind === "closeout" && isOpen(r) ? r.ReviewId : null);        // ...one he pressed is over: nothing of GitHub's to say under it
  const { gh, reload: reloadGh, act } = useCloseoutState(past ? null : coRid);
  const blocked = !!gh && !gh.ok;
  const off = busy;

  const decideBoth = async (verb) => {
    if (delivery.frozen || (verb !== "reject" && (editingRecipient || (artwork && !message.trim())))) return;
    if (verb !== "reject" && sendable) rememberPreview();
    announce(no(verb)); if (verb !== "reject") setMark({ state: "going", pressed: verb });
    setBusy(verb); setErr(""); setSendErr(""); setCoFail(null);
    try {
      const out = await press(api, closeout.ReviewId,
        { verb, reply_text: verb !== "reject" && sendable && value.trim() ? value : null, cc: sendable ? ccNow : null, ...(sendable ? envelopeEdits("approve") : {}) }), data = out.data;
      // still going: the card's own row says where it stands (press.js `working`); no answer in a minute says that
      if (out.kind === "working" || !data) {
        if (runs(out) && proposal && verb === "approve") setMark({ state: "going", pressed: verb, accepted: true });
        if (out.kind === "working") onChanged?.(); setErr(whyNot(out, "sent"));
        setBusy(false); return;
      }
      // refused before anything happened is not "approved, but it did not send"
      if (!data.ok && data.send_error) setCoFail({ text: data.send_error, offers: data.offers || [] });
      else if (data.send_error) setSendErr(replySendFailure(data));
      // ...the press is over when the server answers: the re-read after it is the page's, and "Sending…" waited on it too
      else if (data.ok && verb !== "reject" && onSent) { setSent(true); setBusy(false); await onSent({}); return; }
      reloadGh(); onChanged?.();
    } catch (e) { setErr(e?.response?.data?.detail || "That didn't go through - nothing was sent. Try the button again."); }      // what the page did after the answer (onSent), not the press
    finally { acted(no(verb)); }          // the Advisor reads the item again: what it advised has been done, or failed
    setBusy(false);
  };

  // Approving IS sending, so a send that failed has to say so HERE, the moment you click - it
  // used to return quietly and leave a "NOT SENT" line in the task history for you to find later.
  // ...the email card's BCC and a changed subject, on the send only
  // ...and a new meeting's title, the one field of its invite the card edits (calwrite.deliver reads the envelope's subject)
  const envelopeEdits = (verb) => verb !== "approve" || proposal || delivery.frozen ? {}
    : isEmail ? { bcc: bccNow, subject: subj != null && subj !== subjFiled ? subj : null, ...(signatureArt ? { signature_art: signatureArt } : {}) }
    : newMeeting ? { subject: subj != null && subj !== subjFiled ? subj : null } : {};
  // `always`: "Always approve this step" on a routine's write card - it runs now, and that step as saved runs unpressed after (flow.grant)
  const decide = async (verb, anyway = false, always = false, asked = answers) => {
    if ((editingRecipient && verb === "approve") || delivery.active || (delivery.frozen && verb !== "approve") || (verb === "approve" && artwork && !message.trim())) return;
    if (verb === "approve" && !delivery.frozen) rememberPreview();
    announce(no(verb));
    if (verb === "approve") setMark({ state: "going", pressed: "approve" });
    setBusy(verb); setErr(""); setSendErr("");
    try {
      const out = await press(api, r.ReviewId,
        { verb, final_text: (verb === "approve" || verb === "copy") && !delivery.frozen ? value : null, ...(r.Kind === "action" ? { shown: proposalFrom(r) } : delivery.frozen ? {} : { shown: drawnEnvelope(r) }),
          // only on the send: rejecting or "no reply needed" copies nobody on nothing
          cc: verb === "approve" && !proposal && !delivery.frozen ? ccNow : null, anyway, ...envelopeEdits(verb),
          ...(always && verb === "approve" ? { always: true } : {}),
          // ...a change card's boxes he changed, by their keys (workflows.edit_change): what he edited is what is saved
          ...(verb === "approve" && Object.keys(changedWords).length ? { fields: changedWords } : {}),
          // ...and his answers to the agent's questions, one a question (proposals.answers_of)
          ...(verb === "approve" && proposal?.asks ? { fields: { answers: answersFor(proposalFrom(r), asked) } } : {}) }), data = out.data;
      // STILL GOING - the server answered with the card's row, running - or no answer in a minute, which is not "nothing was sent" and is said as
      // what it is: the card reads its row again and draws Sending… or Check delivery from it (cardView.deliveryState); what comes of it is that row, pushed
      if (out.kind === "working" || !data) { if (out.kind === "working") onChanged?.(); setErr(whyNot(out, "sent")); setBusy(false); return; }
      // DECIDED ALREADY - answered in the chat itself (channels.retire_draft_answered_elsewhere), or by another window - is not a
      // delivery problem: it read "The reply was not sent ... correct the delivery problem" over a reply the owner had sent in Teams
      if (data.already) { onChanged?.(); setBusy(false); return; }
      // a close-out GitHub's state refused is "not now", with what fits instead - never "approved, but it did not send"
      if (data.refused) { setCoFail({ text: data.send_error || "", offers: data.offers || [] }); reloadGh(); }
      else if (data.send_error) setSendErr(replySendFailure(data));
      else if (!data.ok) setErr(whyNot(out, "sent"));
      // Send / Approve is not put down at the press: it waits for the send so an error shows HERE, then the task page reads the
      // task again - still open, its Mark done the move now (the owner, 2026-10-02; 2026-10-18: a send never closes it)
      // ...and a close without sending (a chat's Mark done, which copies the draft) is a close: the task page reads it the same way,
      // finds it done and walks on - it stood on the table as "task · done" with no line over it (the matrix's verify, 2026-10-20)
      // ...and busy ends when the decide answers, not when that re-read does: behind a slow server "Sending…" outlived the send
      // ...ONLY ON A RECEIPT THAT SAYS IT WENT (design round 5, I2): an answer without its sent state reads the card again in place
      else if (data.ok && (verb === "approve" ? landedSend(data) : verb === "close_unsent" && r.Kind !== "slot") && onSent) {
        // ...with what went and where (`said`): the chat keeps the sent card in place, marked (TaskPage SentHere)
        setSent(verb === "approve"); setBusy(false); await onSent({
          said: verb === "approve" ? { text: value, channel, to: sentTo(r), subject: deliverySubject(r), id: r.ReviewId, done: pw.sentAs } : null }); return;
      }
      // ...and a send with no page behind it - one of the task's emails - is Sent from its answer on too: its Send and Don't send lit again
      // until the re-read came (the walk, 2026-11-17)
      else if (data.ok && verb === "approve" && !proposal) setSent(true);
      // ...and an act's Approve that landed stays pressed until the re-read has it decided - never Approve lit again between (walk 9)
      else if (data.ok && verb === "approve") setMark({ state: "landed", pressed: "approve" });
      if (reads(out)) onChanged?.();
    } catch (e) { setErr(e?.response?.data?.detail || "That didn't go through - nothing was sent. Try the button again."); }      // what the page did after the answer (onSent), not the press
    finally { acted(no(verb)); }
    setBusy(false);
  };

  // A held draft is one the session's findings will rewrite. Sometimes the sender needs telling
  // something today anyway - a reply stuck behind an agent that never finished is worse.
  // THE SAME CARD, BY EMAIL (walk 6, H7: "Reply by email with the file" opened Email a summary, an empty To and a second voice - the agent's
  // words, its files and the person gone): its words and files stay, bound to that person's email on the task (wrapup.by_email)
  const byEmail = async () => {
    setBusy(true); setErr("");
    try { const { data } = await api.post(`/api/reviews/${r.ReviewId}/by-email`); if (!data?.ok) setErr(data?.why || "It could not go by email."); else onChanged?.(); }
    catch (e) { setErr(e?.response?.data?.detail || "It could not go by email."); }
    setBusy(false);
  };
  const release = async () => {
    if (delivery.frozen) return;
    setBusy(true);
    try { await api.post(`/api/reviews/${r.ReviewId}/release`); onChanged?.(); }
    catch (e) { setErr(e?.response?.data?.detail || "Could not release it"); }
    setBusy(false);
  };

  // THE DECISION'S VERBS, one list for the card's buttons and the action row: what presses, what it says, when it is off
  const no = (id) => `${r.ReviewId}:${id}`;
  // with the row carrying the item, the dark button is the Advisor's pick on the bar (actionRow.rowOf): the draft's own stay outlined
  // ...and the Advisor's pick of this card's own move is lit HERE, where the button stands (rowOf's `lit`) - never a second one on the bar
  const lit = useLit();
  // ...AND IN VIEW: after a refused send the line said "redraft it" over a Redraft a scroll below the card's edge, under the strip
  // (the Advisor group's verify, 2026-10-19) - a lit move the owner cannot see is no move. It is brought into view once, when it lights.
  const movesRef = useRef(null);
  // ...and UNCOVERED (the matrix's phone pass, 2026-10-20): at 390px "nearest" left it under the docked strip and row - inView.js
  // reads what stands over it and scrolls it clear, and holds it there while the dock's line and row fill in; marked
  // [data-tq-lit] so the conversation's pin (AssistantView keepTable) holds it clear too, instead of pulling the card's top back.
  useEffect(() => {
    if (past || !lit.startsWith(`${r.ReviewId}:`)) return undefined;
    const el = movesRef.current?.querySelector(".MuiButton-contained");
    el?.setAttribute("data-tq-lit", "");
    const stop = holdInView(el);
    return () => { stop(); el?.removeAttribute("data-tq-lit"); };
  }, [lit, r.ReviewId]);
  // ...and after Send, AN INVITE'S OTHER ANSWERS (the owner, 2026-11-15): the line folds as every bar of fixed buttons does (foldBar.useFoldBar)
  const calOthers = isCal && CAL_OTHER[meta.act] && r.MessageId && r.Status === "pending" && !delivery.frozen ? Object.entries(CAL_OTHER).filter(([a]) => a !== meta.act) : [];
  const bar = useFoldBar(CAL_RANKS, `${sendWord}|${busy}|${switching}|${calOthers.length}`), [sendAt, setSendAt] = useState(null);
  const setMoves = useCallback((el) => { movesRef.current = el; bar.ref(el); }, [bar.ref]);
  const rejectTitle = "Dismisses it - nothing runs and nothing is sent";
  // the alternative (Decline) sends WHAT IS IN THE BOX, edited or not - and with the box empty it just closes the pull request, sending nothing
  const altSends = sendable && !!value.trim();
  const altTitle = co?.alt ? `${co.alt.label} ${co.alt.then}${altSends ? ", then sends the text above exactly as you have it - edit it first if it reads as an accept" : ". The box is empty, so nothing is sent"}.` : "";
  // A SEND NOBODY CAN CONFIRM has its way past beside Check delivery, as in the chat (concierge.recover): Send anyway - the owner's
  // own word that a second copy is fine. For when it went, the task's own Mark done stands on the task
  const unconfirmed = delivery.state === "unknown" && !delivery.active;
  const sendAnyway = () => decide("approve", true);
  // ITS CHANNEL IS NOT CONNECTED (the owner, 2026-11-08): the card says so and its one move is Connect, which opens that connection's card -
  // the draft waits as it is, and Send is back once it is connected (server: outbound.connect_fix, `Connect` on the review) - and a mail card
  // that is connected but cannot send says why the same way, its fix as the move (`waits` is its own end of the line)
  // ...and an act on a connection not set up (outbound.review_connect, the owner 2026-11-25): its Connect where its Approve would be
  // ...and a form that needs his saved signature (handsign.asked): its Add your signature opens Settings there, and his save is its press
  const connect = (!proposal || ["run_tool", "add_signature"].includes(proposalFrom(r)?.action)) && !delivery.frozen ? r.Connect : null;
  const copyMove = {
    id: no("copy"), label: copied?.id === r.ReviewId && copied?.text === value ? `✓ ${btn("copy", "done") || "Copied"}` : btn("copy"), tone: "p", disabled: off || !value.trim(),
    title: channel === "teams" ? "Copy for manual sending in Teams and continue the task" : hint("copy"),
    attrs: { "data-tq-draft-copy": "" },
    run: async () => {
      setBusy("copy"); setErr(""); setCopied(null);
      try {
        await copyDraft(channel, value, decide);
        if (channel !== "teams") setCopied({ id: r.ReviewId, text: value });
      } catch { setErr("Couldn't copy to the clipboard. The draft is still here."); }
      finally { setBusy(false); }
    },
  };
  const moves = r.Status !== "pending" || look === "sent" ? [] : [
    ...(connect ? [
      { id: no("connect"), label: connect.label, tone: "p", disabled: off, run: connectRun(connect.href), title: connect.title || `${connect.says} - opens its connection`, attrs: { "data-tq-act-connect": "" } },
      ...(connect.waits && channel === "teams" && !proposal && !canSendIt ? [copyMove] : []),
    ] : delivery.frozen ? [
      { id: no("approve"), label: delivery.active ? proposal?.busyLabel || pw.busy : saying ? "Checking delivery…" : delivery.label, tone: "p", disabled: off || !delivery.canCheck,
        run: () => decide("approve"), title: delivery.line, why: delivery.active ? "waiting for the provider" : "" },
      ...(unconfirmed ? [{ id: no("anyway"), label: btn("approve", "unknown"), tone: "s", disabled: off, run: sendAnyway, title: btnHint("approve", "unknown") }] : []),
    ] : co && !r.Stale ? [
      { id: no("approve"), label: saying ? sentOr(co.busyLabel) : co.approveLabel, tone: "p",
        title: blocked ? gh.reason : thenLine, disabled: off || blocked || (sendable && !message.trim()), run: () => decideBoth("approve"),
        why: blocked ? gh.reason.split(" - ")[0] : sendable && !value.trim() ? "write the reply first" : "" },
      ...(co.alt ? [{ id: no("alt"), label: altSends ? `${co.alt.label} & send your text` : co.alt.label, tone: "s", title: altTitle, disabled: off || artwork && !message.trim(), run: () => decideBoth(co.alt.verb) }] : []),
    ] : proposal ? [
      // ...a questions card has no Send: his click on a choice is its press, the chat's box answers the rest
      ...(proposal.asks ? [] : [{ id: no("approve"), label: saying ? sentOr(proposal.busyLabel) : proposal.approveLabel, tone: "p", ...(proposal.asks ? { marks: false } : {}), disabled: off || (proposal.kind === "closeout" && blocked) || (!!proposal.asks && !answeredAny(answers)), run: () => decide("approve"),
        why: proposal.kind === "closeout" && blocked ? gh.reason.split(" - ")[0] : proposal.asks && !answeredAny(answers) ? "answer a question first" : "",
        title: proposal.asks ? "Sends your answers to the agent, which goes on from them" : proposal.kind === "closeout" && blocked ? gh.reason : proposal.kind === "skill" ? "Save this process in Reports → Skills; nothing is sent to the sender"
          : proposal.kind === "closeout" ? `${proposal.approveLabel} - the text above goes with it` : "Run the proposed action; nothing is sent to the sender" }]),
      // ...A ROUTINE'S OWN WRITE STEP can be approved for good (the owner, 2026-11-25): this step, as saved, runs unpressed on its later runs
      ...(proposalFrom(r)?.flow_run?.key ? [{ id: no("always"), label: "Always approve this step", tone: "s", disabled: off, run: () => decide("approve", false, true),
        title: "Run it now, and let this routine run this exact step without asking again - take it back under Settings → Agent permissions" }] : []),
    ] : !canSendIt ? [
      // A DRAFT THAT CANNOT LEAVE FROM HERE has no Send: why is its hover on the card's Dismiss row, and the task's own Mark done closes
      // ...and its Copy, as the server names its press (card.presses; walk 28: a Teams reply with only Dismiss, "draft to copy" over it)
      copyMove,
    ] : chatFile ? [
      { id: no("email-file"), label: "Reply by email with the file", tone: "p", disabled: off, run: byEmail,
        title: `A ${channel} message cannot carry a file - the same words and file go as an email to them instead, waiting here for your yes` },
      { id: no("approve"), label: saying ? sentOr(pw.busy) : `${sendWord} without the file`, tone: "s", disabled: off || !value.trim(), why: value.trim() ? "" : "write the reply first",
        run: () => decide("approve"), title: `Sends only the words to ${replyContext(r)} - no file goes with them` },
    ] : [
      { id: no("approve"), label: saying ? sentOr(simulated ? "Simulating…" : pw.busy) : simulated ? "Simulate approval" : `${sendWord}${copyCounts ? " · " + copyCounts : ""}`, tone: "p", disabled: off || (!message.trim() && !isCal), why: message.trim() || isCal ? "" : "write the reply first",
        run: () => decide("approve"), title: simulated ? "Complete this temporary demo; no email is sent" : isCal ? thenLine : `Sends this response to ${replyContext(r)}` },
    ]),
    ...(proposal?.alt ? [{ id: no("palt"), label: proposal.alt.label, tone: "s", disabled: off, run: () => decide(proposal.alt.verb), title: `${proposal.alt.label} - ${proposal.alt.then}` }] : []),
    // ...AND DISMISS, AS EVERY ACTION CARD HAS (the owner, 2026-11-27): his no, told to the agent as his; the task's Mark done and Remind me stay
    // the task's. A slot's own no is its Don't send, below
    ...(isSlot || delivery.frozen ? [] : [{ id: no("reject"), label: dismissing ? "Dismissing…" : proposal?.rejectLabel || "Dismiss", tone: "q", disabled: off, title: !proposal && !canSendIt && !connect
      ? `${rejectTitle}. It cannot be sent from here - ${r.SendBlock || "this channel cannot be replied to"}` : rejectTitle, run: () => (co ? decideBoth("reject") : decide("reject")) }]),
  ].map((v) => ({ ...v, group: "decide", disabled: v.disabled || (delivery.frozen && ![no("approve"), no("anyway")].includes(v.id)) }))
    .map((v) => (needsTo || editingRecipient) && [no("approve"), no("anyway"), no("alt")].includes(v.id)
      ? { ...v, disabled: true, why: editingRecipient ? "Finish editing recipients first" : "give the email address first" } : v);
  // ...AND ONCE IT SETTLED, THE SAME BUTTONS, GREYED (ReviewCard `settled`; the owner, 2026-12-04: "keep the options that were there just gray
  // them out"): named as they were while it waited - the row it drew then, where this page drew it (ReviewCard keeps it), else these
  const keptMoves = [
    ...(viewOf(r).mark === "copied" ? [{ id: no("copy"), label: btn("copy"), tone: "p" }] : proposal?.asks ? [] : [{ id: no("approve"), tone: "p", ...(proposal?.asks ? { marks: false } : {}),
      label: co ? co.approveLabel : proposal ? proposal.approveLabel : !canSendIt ? btn("copy") : simulated ? "Simulate approval" : sendWord }]),
    ...(proposalFrom(r)?.flow_run?.key ? [{ id: no("always"), label: "Always approve this step", tone: "s" }] : []),
    ...(proposal?.alt ? [{ id: no("palt"), label: proposal.alt.label, tone: "s" }] : []),
    ...(isSlot ? [{ id: no("drop"), label: "Don't send", tone: "q" }] : [{ id: no("reject"), label: proposal?.rejectLabel || "Dismiss", tone: "x" }]),
  ];
  // The draft's own buttons are drawn under it, never on the task's bar (2026-10-06) - but they are REGISTERED as `card` verbs, so
  // the row knows the card holds the move and the Advisor's Send finds this Send instead of drawing a second one (B4, 2026-10-17)
  useVerbs(`decision:${r.ReviewId}`, past ? [] : moves.map((v) => ({ ...v, card: true })), toRow);
  // A FAILED SEND'S FIX IS A BUTTON ON THE ROW, not directions in the error ("add one under Connections" with nothing to press,
  // 2026-10-17) - and an ordinary row verb, so the Advisor can pick it like any other
  const failure = sendErr || (!busy && savedSendFailure(r)) || null;
  const fix = sendFix(r, failure);
  useVerbs(`fix:${r.ReviewId}`, fix && !past ? [{ id: no("fix"), group: "decide", tone: "s", label: fix.label, title: "Opens where this is fixed",
    run: () => openAppLink(fix.href) }] : [], !!fix && toRow);
  // THE LINE'S ONE ▾: the open Send its pair gave up (`send`), then whichever other answers the width could not hold - each the press its button is
  const calTitle = (w, a) => (a === "propose" ? `Sets up "${w}" in place of this answer - nothing reaches the calendar until you press it` : btnHint(`${a}_invite`));
  const foldMore = () => {
    const rest = calOthers.filter(([a]) => !bar.shown(`cal:${a}`)).map(([a, w]) => ({ id: `cal:${a}`, label: switching === a ? "Setting up…" : w, title: calTitle(w, a),
      disabled: off || !!switching, run: () => { setSendAt(null); answerInstead(a); } }));
    return rest.length > 0 && <>
      <Button size="small" variant="outlined" disabled={rest.every((x) => x.disabled)} onClick={(e) => setSendAt(e.currentTarget)} title={rest.map((x) => x.label).join(", ")}
        aria-label={`More - ${rest.map((x) => x.label).join(", ")}`} aria-haspopup="menu" data-tq-send-more="" data-tq-bar-more="" sx={{ minWidth: 0, px: 1 }}>▾</Button>
      <Menu open={!!sendAt} anchorEl={sendAt} onClose={() => setSendAt(null)}>
        {rest.map((x) => <MenuItem key={x.id} dense disabled={x.disabled} title={x.title} data-tq-verb={x.id} sx={{ fontSize: 13 }} onClick={x.run}>{x.label}</MenuItem>)}
      </Menu></>;
  };
  // A REPLY HELD FOR ITS AGENT is the same card: what it waits on, its words, and Answer now anyway
  if (r.Status === "held") return (
    <ReviewCard id={r.ReviewId} kind="reply" state="held" label="Waiting on the agent working this task"
      before={<Typography variant="caption" sx={{ color: DIM, display: "block", mb: 0.75 }}>This reply was drafted from the message alone, before anyone had
        looked at the problem — so it would be promising what nobody has checked yet. When the session is wrapped up, it comes back here rewritten from
        what the agent actually found.</Typography>}
      fields={r.DraftText ? [{ key: "draft", type: "text", value: r.DraftText.slice(0, 300), dim: true }] : []}
      press={[{ id: no("release"), label: "Answer now anyway", tone: "s", disabled: off || delivery.frozen, run: release },
        ...(onOpenTask ? [{ id: no("open"), label: "Open the task", tone: "q", run: () => onOpenTask(r.TaskId) }] : [])]}
      under={err && <Alert severity="error" sx={{ mt: 1 }} onClose={() => setErr("")}>{err}</Alert>} />);

  // THE ONE CARD IN EVERY STATE (Artifact ReviewCard): waiting, going, sent, done, not sent - the same component where it stood, its words
  // read-only once it went and its press row turned to what the press did. Never a second card swapped in at the press (the owner, 2026-11-17:
  // "when you click buttons on card it flickers then presses"; 2026-11-24: one card, the after-state on it)
  const done = resultOf(r), wentNow = look === "sent" && !proposal && !co;
  // ...its words as saved once pressed (the receipt: proposals.receipt keeps his edit), else as proposed
  const changeTexts = (done && receiptOf(r)?.texts) || proposal?.texts || [];
  const versions = versionsOf(r);
  const vBox = proposal && versions.length && (changeTexts.find((t) => versions.some((v) => v.text.trim() === String(t.now ?? "").trim())) || changeTexts[changeTexts.length - 1]);
  const sentText = approved?.value ?? (WENT.includes(r.Status) ? "" : value);
  const sp = wentNow ? { ...sentCardOf(r, sentText), ...went } : null;
  if (sp && r.FinalText != null) sp.text = r.FinalText;
  // ...settled by his press wherever it came from, as the newest read of the page has it (viewOf), though this card's own row is a read behind
  const over = !wentNow && !done && !isOpen(r);
  const shut = wentNow || !!done || over;                 // its words stand as they went: nothing to edit
  // ...the words it stands with once settled: as they went (the receipt keeps his edit), else as they were drawn while it waited - never a JSON
  const kept = !shut ? "" : sp?.text ?? (proposal ? ((rc) => (rc?.action ? reviewText({ ...r, DraftText: JSON.stringify({ ...rc, result: undefined }) }) : value))(receiptOf(r)) : r.FinalText ?? value);
  const preview = !shut && artwork ? { artwork, message }
    : (shut || delivery.frozen) && approved && (shut ? kept : value) === approved.value ? approved : null;
  const after = sp ? { mark: "sent", label: sentMark(sp), line: `${sentSaid(sp)}${sp.at ? ` · ${fmtDateTime(sp.at)}` : ""}` }
    : viewOf(r).mark === "copied" ? { mark: "copied", label: "✓ Copied", rest: "Paste and send in Teams. Delivery unconfirmed." }
    : viewOf(r).execution ? outcomeOf(r)
    // ...a questions card his line in the chat answered: its one result mark, where every card has it - never a ✓ on each question
    : proposal && going && !done && !over && (mark?.accepted || viewOf(r).state === "pressed") ? { working: true, accepted: true, executing: true, label: viewOf(r).queued ? "Queued" : "Running…" }
    : done && byLine(receiptOf(r)) ? ANSWERED
    : done ? ((o) => ({ mark: o.mark, label: o.label, line: o.line, ...(o.url ? { link: { href: o.url, text: o.url.replace(/^https?:\/\//, "").slice(0, 80) } } : {}) }))(outcomeOf(r))
    // ...his no in the word of the press he took (Dismiss), never a second word for it
    : over && viewOf(r).mark === "aside" ? { mark: "aside", label: viewOf(r).aside || ASIDE_SAID }
    : over && viewOf(r).state === "failed" ? { mark: "failed", label: "✗ Failed" }
    : over ? { mark: r.Status === "rejected" ? "dismissed" : "discard", label: r.Status === "rejected" ? "✗ Dismissed" : `✗ ${upFirst(reviewStatusLabel(r.Status))}` } : null;
  // ...TO, THEN CC AND BCC AS A MAIL CLIENT DRAWS THEM (the owner, 2026-11-13: "make it look normal"): "Cc" and "Bcc" at the To line's end,
  // each opening its own row under it, labelled as To is - never a CC label beside its own "Add CC"
  const linkSx = { ...FOCUS_RING, fontSize: 12, color: "var(--tq-link, #55697a)", cursor: "pointer", fontWeight: 600, "&:hover": { textDecoration: "underline" } };
  const editing = !(busy || delivery.frozen || shut);
  // ...KEPT, GREYED, ONCE IT WENT (a settled card keeps every option it had): taken away, its To row stood 4 px shorter and the card moved
  // ...and once it cannot change, kept unseen where it stood (the owner, 2026-12-12: "don't have extra buttons after"): its line does not move
  const ccLink = (open, attr, name) => <Typography {...(editing ? pressable(open) : { "aria-hidden": "true" })} {...{ [attr]: "" }}
    sx={editing ? linkSx : { ...linkSx, visibility: "hidden" }}>{name}</Typography>;
  const ccLinks = isEmail && !proposal && !isCal && (!ccNow.length && !ccOpen || !bccNow.length && !bccOpen) &&
    <Box sx={{ display: "flex", gap: 1.25, ml: "auto", flexShrink: 0 }}>
      {!ccNow.length && !ccOpen && ccLink(() => setCcOpen(true), "data-tq-add-cc", "Cc")}
      {!bccNow.length && !bccOpen && ccLink(() => setBccOpen(true), "data-tq-add-bcc", "Bcc")}
    </Box>;
  // ITS FIELDS, AS ITS KIND'S DATA (the owner, 2026-11-24: "fields come from the kind's data"): the one card draws each
  const email = isEmail && !proposal && !isCal, post = proposal?.post, pic = post?.picture ? outputRow(r.TaskId, post.picture) : null;
  const thread = email ? emailThread(filedDelivery, original) : null;
  const newEmail = thread?.label === "New email";
  const fields = [
    ...(newMeeting && !delivery.frozen ? [{ key: "subject", type: "line", label: "Subject", value: subjNow, editable: !off && !shut, onChange: setSubj, placeholder: "(no subject)" }] : []),
    ...(isCal ? [{ key: "meeting", type: "read", label: CAL_ACT[meta.act] || "Answer", value: [meta.subject || "the meeting", meta.when].filter(Boolean).join(" · ") },
      { key: "who", type: "read", label: meta.act === "schedule" ? "Invites" : "Tells", value: meta.act === "schedule" ? (meta.to || []).join(", ") || "them" : (meta.to || [])[0] || "the organizer",
        note: [meta.act === "propose" && meta.was ? `instead of ${meta.was}` : "", meta.link ? `with a ${meta.link} link, made when it is sent` : ""].filter(Boolean).join(" · ") },
      ...(meta.clash ? [{ key: "clash", type: "read", label: "Clashes", value: `This ${meta.clash}.` }] : []),
      ...(newMeeting && gridView(meta.grid) ? [{ key: "times", type: "view", node: <React.Suspense fallback={null}><ViewSpec spec={gridView(meta.grid)} booked={bookedOf(meta)} /></React.Suspense> }] : [])]
    // ...WHICH MAILBOX IT LEAVES FROM, where he has two (outbound.shown_from; walk 25: the agent said "goes from" one, the card said none)
    : email ? [...(r.From ? [{ key: "from", type: "read", label: "From", value: r.From }] : []),
      ...(r.Moves ? [{ key: "moves", type: "read", label: "Moves", value: `this task from ${r.Moves.from} to ${r.Moves.to}, as it sends` }] : []),
      { key: "to", type: "to", editors: setRecipientEditors, value: deliveryRecipients(filedDelivery), editable: editing && !off, needs: needsTo, who: String(meta.needs || [].concat(meta.to || []).join(", ")),
        onSave: async (to) => { await api.put(`/api/reviews/${r.ReviewId}/envelope`, { to }); await onChanged?.(); }, trail: ccLinks },
      // ...its CC and BCC rows the same rows once it went, greyed (CcRow `disabled`)
      ...(ccOpen || ccNow.length ? [{ key: "cc", type: "people", editors: setRecipientEditors, label: "Cc", value: ccNow, editable: editing, onChange: setCc, autoOpen: ccOpen && !ccNow.length, onClose: () => setCcOpen(false) }] : []),
      ...(bccOpen || bccNow.length ? [{ key: "bcc", type: "people", editors: setRecipientEditors, label: "BCC", value: bccNow, editable: editing, onChange: setBcc, autoOpen: bccOpen && !bccNow.length, onClose: () => setBccOpen(false) }] : []),
      ...(!newEmail ? [{ key: "email-thread", type: "view", node: <EmailThread info={thread} subject={subjNow} /> }] : []),
      { key: "subject", type: "line", label: "Subject", value: subjNow, editable: editing && !off, onChange: setSubj, placeholder: "(no subject)" }]
    // ...and never a place its title already names (walk 19: "Click the "Sign in" button on 127.0.0.1" over "On 127.0.0.1")
    : proposal?.destination === "" || saysPlace(proposal?.lead || proposal?.title, proposal?.destination) ? []
    : [{ key: "to", type: "read", label: proposal?.destinationLabel || "To", value: proposal?.destination || replyContext(filedDelivery) }]),
    // ...A CHANGE TO SOMETHING STORED (reviewProposal.changeOf): what else it changes as facts, then its new words whole, each its own box, its
    // changed sentences tinted and its words before a press away (Artifact.Change)
    ...(proposal?.rows || []).map((x, i) => ({ key: `row-${i}`, type: "read", label: x.label, value: x.was ? `${x.was} → ${x.now}` : x.now, stub: false })),   // ...what it changes is content (docs/CARD-DESIGN.md)
    // ...THE AGENT'S QUESTIONS, each a pick and a line of his (questionsCard.js) - and, pressed, what he answered where it stood
    ...(proposal?.asks ? askFields(proposalFrom(r), done ? answersOf(receiptOf(r)) : answers, shut || off ? null : answer, !!done && byLine(receiptOf(r))) : []),
    ...(proposal?.after?.length ? [{ key: "after", type: "facts", label: "After your press", rows: proposal.after }] : []),
    // ...and the versions its agent gave of a proposal's words (a skill's SKILL.md), the same pick over the box they are of (versionPick)
    ...(vBox ? versionPick(versions, words2[vBox.key] ?? vBox.now, !(off || shut), (v) => setWords2((w) => ({ ...w, [vBox.key]: v }))) : []),
    ...changeTexts.map((t) => ({ key: t.key, type: "change", label: t.label, was: t.was, value: words2[t.key] ?? t.now, editable: !(off || shut),
      onChange: (v) => setWords2((w) => ({ ...w, [t.key]: v })) })),
    ...(co ? [{ key: "closes", type: "read", label: co.destinationLabel, value: co.destination, note: "· first, then the reply goes out" }] : []),
    // ...A HELD PRESS THAT SENDS A FORM IS THE POST AS IT WILL GO (walk 15 S12, reviewProposal.heldPost): its words and picture, read-only
    ...(post ? [...(post.title ? [{ key: "post-title", type: "heading", value: post.title }] : []), ...post.lines.map((l, i) => ({ key: `post-line-${i}`, type: "read", value: l })),
      ...(post.body ? [{ key: "post-body", type: "text", value: post.body }] : []),
      ...(pic ? [{ key: "post-picture", type: "picture", value: post.picture, file: pic }] : [])] : []),
    ...(proposal?.folded ? [{ key: "fold", type: "fold", label: `${cmdOpen ? "Hide" : "Show"} the ${proposal.foldWord || "command"}`, open: cmdOpen, onToggle: () => setCmdOpen((o) => !o) }] : []),
    // ...the words, the card's own box
    // ...AND THE VERSIONS ITS AGENT GAVE OF IT ARE A PICK ON THIS ONE CARD (versionsOf; walk 22, 2026-11-25: "Yes - Thursday" and "No - keep Friday"
    // stood as one card holding only the last): the one picked fills the box, his to change, and Send sends the box
    ...(!proposal ? versionPick(signature && (text == null || hasFooter) ? versions.map((v) => ({ ...v, text: signedDraft(v.text, signature) })) : versions,
      shut ? kept : value, !(off || delivery.frozen || shut), setText, "sent") : []),
    // ...and once it went, or did not, THE SAME BOX WITH THE SAME WORDS, only read (the owner, 2026-12-03: "same layout, same height"; 2026-12-04:
    // "Keep the cards the same. Never change them." - a query he approved stood as its title and ✓ Done, the query gone): every kind's, what went
    ...(proposal?.asks ? [] : ((box) => (shut ? [{ ...box, value: kept, editable: false, onChange: undefined, hidden: (proposal?.folded && !cmdOpen) || proposal?.bare, placeholder: "" }]
      : [{ ...box, editable: !(off || delivery.frozen || proposal?.readOnly), onChange: setText, hidden: (proposal?.folded && !cmdOpen) || proposal?.bare,
        placeholder: proposal?.kind === "closeout" ? proposal.placeholder : isCal ? "A note with your answer - or leave it empty" : r.DraftText ? "" : proposal ? "Proposal details unavailable" : "No draft yet — write the reply here" }]))(
      { key: "draft", type: "text", box: true, label: "Reply draft", value,
        preview: preview ? { body: preview.message, onChange: (v) => setText(v + "\n\n" + signature), label: "Edit the signature", footer: <Box data-tq-mail-signature="" sx={{ bgcolor: "#fff", py: 1, px: 1.25, borderRadius: 1.5 }}>
          <SignatureTable {...preview.artwork} />
        </Box> } : null,
        ...(proposal?.was != null ? { type: "change", label: "The skill will say", was: proposal.was } : {}), marks: blanks, code: codeBody(proposalFrom(r)), language: proposalFrom(r)?.language || proposalFrom(r)?.type })),
    // ...and A SYSTEM CALL'S OWN REQUEST, a click away, waiting and settled (reviewProposal.toolRequest): its fields stand above in words
    ...(proposal?.request ? [{ key: "request-fold", type: "fold", label: `${cmdOpen ? "Hide" : "Show"} the request`, open: cmdOpen, onToggle: () => setCmdOpen((o) => !o) },
      ...(cmdOpen ? [{ key: "request", type: "read", label: "Request", value: proposal.request }] : [])] : []),
  ];
  // ...its press row, the moves the action row registers (one list, `moves`): what the card itself draws of them, and an invite's other answers
  // WHAT A PRESS CAME TO, SAID IN THE CARD'S ROW (ReviewCard FailLine; locked rule 2, and the card keeps its size): one failure, said once - his
  // press's error, a send that did not go and its way past, the close-out refused or blocked - else what the checks or its delivery say now
  const coSays = coFail ? `Not now - nothing is merged or sent. ${coFail.text.replace(/ - nothing was merged or sent$/, "")}` : gh && blocked ? `Not now - nothing is merged or sent. ${gh.reason}` : "";
  const rowSays = err || (shut && viewOf(r).state === "failed" ? viewOf(r).error || "It failed - nothing of it was done." : "") || (failure ? [failure.unknown && failureHead(failure, !!proposal) && `**${failureHead(failure, !!proposal)}**`, ((w) => (w && !/[.!?]$/.test(String(w).trim()) ? `${String(w).trim()}.` : w))(failureWhy(failure)),
    failure.stale ? failure.arrived : failure.unknown ? (unconfirmed && email ? "Check delivery first. Send anyway could deliver this email twice." : "Check the original attempt before sending by any other route. A missing receipt will not cause Taskuary to send it again.")
      : proposal ? "" : fix ? `The draft stays on the task - ${fix.label}, then send it again.` : "The draft stays on the task. Correct the delivery problem, then send it again."].filter(Boolean).join(" ")
    : coSays || (said ? `${said}. Press ${btn("approve", "action")} again once the checks pass.` : "")
      || (gh?.note ? { text: gh.note, tone: "info" } : !going && delivery.line ? { text: delivery.line, tone: "info" } : ""));
  // ...and its way on, pressed where it is said: the fix a send failure names, what the close-out offers instead
  const offers = (coFail ? coFail.offers : gh && (blocked || gh.note) ? gh.offers : null) || [];
  const runOffer = async (o) => {
    if (o === "anyway") return closeout ? decideBoth("merge_anyway") : decide("merge_anyway");
    setBusy(true); setErr(""); setSaid(""); setCoFail(null);
    try { setSaid(await act(o)); } catch (e) { setErr(e?.response?.data?.detail || "GitHub refused it"); }
    setBusy(false);
  };
  const wayOn = shut ? [] : [...(fix && !past ? [{ id: no("fix"), label: fix.label, tone: "s", run: () => openAppLink(fix.href), title: "Opens where this is fixed" }] : []),
    ...offers.map((o) => ({ id: no(`offer:${o}`), label: OFFER_LABEL[o], tone: "s", disabled: off || delivery.frozen, title: OFFER_HINT[o], run: () => runOffer(o) }))];
  const presses = shut ? keptMoves : [...wayOn,...moves.map((v) => ({ ...v,
    spin: (busy || delivery.active) && /…$/.test(String(v.label)),
    original: v.id === no("approve") ? proposal?.approveLabel : undefined,
    tone: v.id === no("reject") ? "x" : v.tone })),
    ...calOthers.map(([a, w]) => ({ id: `cal:${a}`, label: switching === a ? "Setting up…" : w, tone: "s", disabled: off || !!switching, run: () => answerInstead(a), title: calTitle(w, a),
      hidden: !bar.shown(`cal:${a}`), attrs: { "data-tq-cal-instead": a, "data-tq-bar-item": `cal:${a}` } })),
    // ...and one email of several can be let go: it drops that slot and closes nothing (slots.settled)
    ...(isSlot && (onDrop || past) && !delivery.frozen ? [{ id: no("drop"), label: "Don't send", tone: "q", disabled: off, run: onDrop, title: "Drop this email - it is never sent, and the task stays open" }] : [])];
  return (
    <ReviewCard id={r.ReviewId} about={r.About ? aboutOf(r) : null} why={proposal ? proposal.kind === "closeout" ? proposal.why : "" : r.About ? "" : cardWhy(r)} kind={proposal ? proposal.kind : isCal ? "calendar" : email ? "email" : "reply"}
      word={newEmail ? thread.label : proposal ? ACT_WORD[proposalFrom(r)?.action] || (post ? "Post" : "") : ""} at={r.DecidedAt || ""} state={past ? "passed" : sp ? "sent" : done ? "done" : over ? "not-done" : going ? "going" : "waiting"}
      data-tq-card-frame="" data-tq-review={r.ReviewId} {...(done ? { "data-tq-act-result": "" } : {})} {...(sp ? { "data-tq-sent-here": sp.id || "" } : {})}
      // ...a question card is C's (docs/card-design-d): its chip says what it is - a title only where its agent named the card, no count line under it
      label={proposal?.kind === "questions" ? String(proposalFrom(r)?.title || "").trim() || null : proposal ? proposal.lead || proposal.title : cardHead(r, meta, email)} fields={fields} lit={lit} press={presses} after={after} settled={shut} aside={aside}
      barRef={setMoves}
      tail={!shut && <>{foldMore()}
        {/* WHY IT IS LIT, BESIDE IT (the owner, 2026-10-28): the Advisor's reason, said where its button is lit - in the secondary ink, as a note
            (in the link's colour it read as a link that went nowhere: the design judge, 2026-12-12) */}
        {why && String(lit || "").startsWith(`${r.ReviewId}:`) && <Typography component="span" data-tq-lit-why="" variant="body2"
          sx={{ alignSelf: "center", color: DIM, fontSize: 12, minWidth: 0, overflowWrap: "anywhere" }}>{why}</Typography>}
        {/* ...and its Attach at the foot's far end, beside the presses (ReplyFiles part="attach") */}
        {!proposal && !isCal && !inBulk && <ReplyFiles part="attach" reviewId={r.ReviewId} files={deliveryFiles(filedDelivery)} channel={channel} onChanged={onChanged} toRow={toRow}
          disabled={off || delivery.frozen || shut} over={shut || past} />}</>}
      before={<>
        {!shut && !past && <DraftSaveWarning id={r.ReviewId} />}
        {/* ...ITS LEAD STAYS ONCE IT SETTLED (the owner, 2026-12-04: a settled card is the same body greyed): taken away on the press, an answered
            question card stood 24 px shorter the next time the task was opened */}
        {proposal?.kind === "closeout" && proposal.context && !inBulk ? <Typography variant="caption" sx={{ ...LEAD_LINE, mb: 0.5 }}>{proposal.context}</Typography>
          : proposal?.kind === "questions" ? null : proposal?.lead ? <Typography data-tq-held-lead="" variant="caption" sx={{ ...LEAD_LINE, mb: 0.75 }}>
            {proposal.page ? <><PageLine fill={proposal.fill} tid={r.TaskId} still={past || r.Status !== "pending"} />
              {!!proposal.logins?.length && <LoginMatch logins={proposal.logins} request={proposal.request} tid={r.TaskId} still={past || r.Status !== "pending"} />}
              {proposal.accounts?.length > 1 && <AccountPick accounts={proposal.accounts} tid={r.TaskId} still={past || r.Status !== "pending"} />}</> : proposal.leadWhy}</Typography>
          : r.Reason && !failure && (r.DraftText || !/draft/i.test(r.Reason)) && <Typography data-tq-review-reason="" variant="caption" sx={{ ...LEAD_LINE, mb: 0.5 }}>{r.Reason}</Typography>}
        {/* ...a letter's why, as its agent gave it (agenttools._review): what he needs to know to press - an act's is its lead */}
        {meta.kind === "zoho_invoice" && <InvoiceLine meta={meta} />}
        {/* !!: the task detail carries the raw row, where Stale is the NUMBER 0 - and React draws a 0 */}
        {!shut && !!r.Stale && !delivery.frozen && <Alert severity="warning" sx={{ mb: 1 }}>
          New messages arrived after this draft - read them before you send it.
          {r.LatestPreview && <Box sx={{ mt: 0.5, fontSize: 11.5 }}>Latest: {r.LatestPreview}</Box>}</Alert>}
        {/* a draft the writer could not write, or one that came back empty, says so plainly (the owner, 2026-11-03) */}
        {!shut && !proposal && !err && ["needs", "failed", "empty", "kept"].includes(draftState(r).state) && !!draftState(r).line &&
          <Typography variant="body2" data-tq-draft-needs="" sx={{ color: DIM, mb: 1 }}>{draftState(r).line}</Typography>}
        {!proposal && <Inbound r={r} />}
        {meta.share?.report != null && <SharedDashboard report={meta.share.report} title={meta.share.title} />}</>}
      // ...its Attached fact only where something rides with it or is said of it (docs/card-design-d: a fact with no value is left out, waiting and sent alike)
      files={!proposal && !isCal && (inBulk || deliveryFiles(filedDelivery).length > 0 || filesPromised(r) || filesShort(filedDelivery, deliveryFiles(filedDelivery)).length > 0) && <ReplyFiles part={inBulk ? "" : "files"} reviewId={r.ReviewId} files={deliveryFiles(filedDelivery)} promised={filesPromised(r)} short={filesShort(filedDelivery, deliveryFiles(filedDelivery))}
        channel={channel} onChanged={onChanged} toRow={toRow} disabled={off || delivery.frozen || shut} over={shut || past} />}
      failed={rowSays} failedMark={failure?.unknown ? "Not confirmed" : ""}
      under={<>
        {/* ...and once it settled, its room kept where it stood, unseen (the owner, 2026-12-12: nothing said after the press but its result): taken away, a post card said no to shrank by it (448 -> 425 px,
            the card gallery's size check, 2026-12-12) */}
        {connect && <Typography data-tq-not-connected="" variant="body2" sx={{ color: DIM, mt: 0.75, ...(shut ? { visibility: "hidden" } : {}) }} {...(shut ? { "aria-hidden": "true" } : {})}>{connect.says} - {connect.waits || "the draft waits here until it is"}.</Typography>}
      </>}>
    </ReviewCard>
  );
}

// ...A CARD'S LEAD LINE UNDER ITS TITLE (what it is about, how it is answered) in the card's secondary ink at the label size - never green, which
// says a thing went (docs/CARD-DESIGN.md rule 4), and green on white read under 4.5:1
const LEAD_LINE = { color: DIM, fontSize: 12, lineHeight: 1.45, display: "block" };

// A PLACE THE CARD'S OWN TITLE ALREADY SAYS (its last words: "... on 127.0.0.1"), said once - by the title
export const saysPlace = (title, place) => { const t = String(title || "").trim().toLowerCase(), p = String(place || "").trim().toLowerCase();
  return !!p && (t.endsWith(` ${p}`) || t.endsWith(` ${p}.`)); };

const upFirst = (x) => (x ? String(x)[0].toUpperCase() + String(x).slice(1) : "");

// ...WHAT A PROPOSAL IS, IN ONE WORD, ON ITS TICKET'S STUB (docs/card-design-d): its act, as the card's kind says it
const ACT_WORD = { run_tool: "Step", add_signature: "Signature", page_step: "Your step", browser_act: "Browser", shell_act: "Command", desktop_act: "Desktop",
  comment_issue: "Comment", open_pr: "Pull request", break_out: "New task", save_routine: "Routine", repair_workflow: "Routine", change_setup: "Setup",
  change_skill: "Skill", settings: "Setting", close_item: "Close", merge_pr: "Merge" };
// A REPLY THAT WENT, AS A RECORD IN ITS TURN (TaskPage sentHere): the same card, its words as they went and the press it took
export function SentReview(p) {
  return <ReviewCard id={p.id || ""} kind="reply" state="sent" data-tq-sent-here={p.id || ""} label={sentTitle(p)}
    fields={[{ key: "draft", type: "text", value: p.text, clamp: true, dim: true }]}
    after={{ mark: "sent", label: sentMark(p), line: `${sentSaid(p)}${p.at ? ` · ${fmtDateTime(p.at)}` : ""}` }} />;
}

// WHAT THE AGENT ASKED IN WORDS, AS THE QUESTIONS CARD (questionsCard.js askedCard; taskuary/chatlog.py asked_in): the same card and fields as
// the questions it raises together, at the foot of the turn that asked - a pick where it gave choices, the question alone where it gave none.
// The box answers it (his line); where every question has choices its Send is that line too (`onAnswer`, the box's own road). Answered, each
// question is ticked - his words are his line in the chat, never drawn on the card a second time
// ...answered, by its picks or by his line: the one mark a questions card settles with, on either card
const ANSWERED = { mark: "approved", label: "✓ Answered" };
export function AskedCard({ qs, onAnswer = null }) {
  const [answers, setAnswers] = useState([]), [going, setGoing] = useState(false), [err, setErr] = useState("");
  const open = askedOpen(qs) && !!onAnswer, done = !open && (qs || []).some((q) => q.answer);
  // ...his click on a choice is the press (questionsCard.pickSends): the one that answers every question sends them as his line, once
  const send = async (a = answers) => {
    const said = answerLine(qs, a);
    if (going || !said) return;
    setGoing(true); setErr("");
    try { await onAnswer(said, qs.find((q) => q.open)?.target); } catch (e) { picks.current.again(); setErr(e?.response?.data?.detail || e?.message || "Your answer did not reach the agent."); } finally { setGoing(false); }
  };
  const picks = useRef(null); picks.current ||= picker();
  // ...asked again, or his answer did not get there: his click presses it again
  useEffect(() => { if (open) { picks.current.again(); setAnswers([]); } }, [open, qs?.[0]?.target]);
  const pick = (i, v) => { heldPick(qs[i]?.target, v); setAnswers(picks.current.pick(askedCard(qs), answers, i, v, send)); };
  // ...answered, its words are his line in the chat (its press is that line): the card marks the questions answered and does not repeat them
  const fields = askFields(askedCard(qs), open ? answers : askedAnswers(qs), open ? pick : null, done);
  // ...answered or passed, the same card: its choices greyed, his pick marked (ReviewCard `settled`)
  return <ReviewCard id={`ask:${qs?.[0]?.target || ""}`} kind="questions" state={open ? "waiting" : done ? "approved" : "passed"} fields={fields} failed={err} settled={!open} after={done ? ANSWERED : null}
    press={[]} />;
}

// WHERE THE PAGE OF HIS STEP IS (browserSplit.pageOpen; the owner's live app, 2026-11-29: "The page is open beside this card" over no page): the
// chat that draws the card says it - {gone, on, refresh} - and with no chat around it the card says what it always did
export const PageCtx = React.createContext(null);
// ...and where it is not on his screen, its one way there: the step's run and browser brought back on its page (pagestep.open_page), the view unfolded
export function OpenPage({ tid }) {
  const pg = React.useContext(PageCtx);
  const [err, setErr] = useState(""), [going, setGoing] = useState(false);
  const go = async (e) => {
    e?.preventDefault?.(); if (going) return; setErr(""); setGoing(true);
    try { await api.post(`/api/tasks/${tid}/page/open`, {}, { timeout: 0 }); window.dispatchEvent(new Event(PAGE_SHOW)); pg?.refresh?.(); }
    catch (x) { setErr(x?.response?.data?.detail || x?.message || "The page did not open - try again"); }
    setGoing(false);
  };
  return <><a href="#" onClick={go} data-tq-page-open="" aria-disabled={going || undefined}
    style={{ color: "var(--tq-link, #41525f)", textDecoration: "underline", textUnderlineOffset: 2, fontWeight: 600 }}>{going ? "Opening the page…" : "Open the page"}</a>
    {err && <span role="alert" style={{ color: "var(--tq-danger, #8a2f2f)" }}> ({err})</span>}</>;
}
// ...AND THE LINE HOLDS THE ROOM OF BOTH THINGS IT CAN SAY (the rule check, 2026-12-10, 1000 px: at his Hide "open beside this card" became the
// longer "not open on your screen", wrapped onto a row more, and the card grew 156 -> 174 px): the other one lies unseen in the same cell
// ...`still`: its card settled - the same words where they stood, greyed with it, nothing in them to press (taken away, a sign-in card dismissed
// went 149 -> 115 px: the card gallery's size check, 2026-12-12)
export function PageLine({ fill, tid, still = false }) {
  const open = pageOpen(React.useContext(PageCtx)), w = pageWhy(fill, open), o = pageWhy(fill, !open), end = fill ? " or fill it in securely, then press I'm done." : "";
  if (still) return <span data-tq-page-line="settled" style={{ display: "grid" }}><span style={{ gridArea: "1 / 1" }}>{w.head}{open ? "" : "Open the page"}{w.tail}{end}</span>
    <span aria-hidden="true" style={{ gridArea: "1 / 1", visibility: "hidden" }}>{o.head}{open ? "Open the page" : ""}{o.tail}{end}</span></span>;
  return <span data-tq-page-line={open ? "open" : "closed"} style={{ display: "grid" }}>
    <span style={{ gridArea: "1 / 1" }}>{w.head}{!open && <OpenPage tid={tid} />}{w.tail}{fill && <> <FillLink tid={tid} />, then press I'm done.</>}</span>
    <span aria-hidden="true" style={{ gridArea: "1 / 1", visibility: "hidden" }}>{o.head}{open ? "Open the page" : ""}{o.tail}{end}</span></span>;
}

// THE WAY TO THE FILL PAGE, ON THE SIGN-IN'S OWN CARD (pagestep `fill`; the card gallery, 2026-11-25: it was a chat line over the card, the step
// said twice): a one-time page where he types the sign-in, and Taskuary types it into the browser - the agent never sees it
export function FillLink({ tid }) {
  const [err, setErr] = useState("");
  const go = async (e) => {
    e?.preventDefault?.(); setErr("");
    try {
      const app = howToOpen(window) === "app";
      const { data } = await api.post(`/api/tasks/${tid}/signin/link${app ? "?open=1" : ""}`);
      if (!app) window.open(data.url, "_blank", "noopener");
    } catch (x) { setErr(x?.response?.data?.detail || x?.message || "The page did not open - try again"); }
  };
  return <>or <a href="#" onClick={go} data-tq-signin-link="" style={{ color: "var(--tq-link, #41525f)", textDecoration: "underline", textUnderlineOffset: 2 }}
    title="A one-time page to type the sign-in - Taskuary types it into the browser and the agent never sees it">fill it in securely</a>
    {err && <span role="alert" style={{ color: "var(--tq-danger, #8a2f2f)" }}> - {err}</span>}</>;
}

// A SAVED LOGIN FOR ANOTHER ADDRESS OF THE SAME SITE (pagestep `logins`): his press allows that exact address and types it (signin.allow_and_use).
// On the card from its first draw, and in the same room pressed, refused (its button says so, the reason on its hover) and settled
function LoginMatch({ logins, tid, request, still }) {
  const [going, setGoing] = useState(""), [err, setErr] = useState({});
  const go = async (m) => {
    setGoing(m.account || "one"); setErr({});
    try { await api.post(`/api/signins/matches/${tid}`, { account: m.account, saved: m.saved, source: m.source, destination: m.destination, request_id: request }); }
    catch (x) { setGoing(""); setErr({ [m.account]: x?.response?.data?.detail || "The saved login was not used" }); }
  };
  return <span data-tq-login-match="" style={{ display: "block" }}>{logins.map((m) => <Box key={m.account} component="span" sx={{ display: "block", my: 1, overflowWrap: "anywhere" }}>
    Saved for <strong>{m.source}</strong>{m.other ? ", a different site" : ""}. Allow <strong>{m.destination}</strong> to use this login{m.code ? " and authenticator codes" : ""}{m.extra ? " and saved fields" : ""} now and on future visits?
    <Button size="small" variant="outlined" disabled={still || !!going} onClick={() => go(m)} title={err[m.account] || ""} aria-live="polite" color={err[m.account] ? "error" : "primary"} sx={{ display: "block", mt: 0.75 }}>
      {going === (m.account || "one") && !still ? "Signing in…" : err[m.account] ? "Not signed in - try again" : `Allow and sign in${m.account ? ` as ${m.account}` : ""}`}</Button></Box>)}</span>;
}

// HIS PICK AMONG A SITE'S SAVED ACCOUNTS, ON THE SIGN-IN'S OWN CARD (pagestep `accounts`; the owner, 2026-12-17: every sign-in is kept, each
// account its own - where its agent named none, which one goes in is his): a press on a name and Taskuary types that account into the page
// (signin.use), the card settling as any sign-in's does. The same words in the same room pressed, working and settled: only its look changes
export function AccountPick({ accounts, tid, still = false }) {
  const [going, setGoing] = useState(""), [err, setErr] = useState("");
  const go = async (e, a) => {
    e?.preventDefault?.(); if (going) return;
    setGoing(a); setErr("");
    try { await api.post(`/api/tasks/${tid}/signin/use`, { account: a }); }
    catch (x) { setGoing(""); setErr(x?.response?.data?.detail || x?.message || "That sign-in was not typed - try again"); }
  };
  return <span data-tq-signin-accounts="" style={{ display: "block" }}>{accounts.map((a, i) => <React.Fragment key={a}>{i ? " · " : ""}
    {still ? <span>Sign in as {a}</span> : <a href="#" onClick={(e) => go(e, a)} data-tq-signin-as={a} aria-busy={going === a || undefined} aria-disabled={!!going || undefined}
      style={{ color: "var(--tq-link, #41525f)", textDecoration: "underline", textUnderlineOffset: 2, opacity: going && going !== a ? 0.5 : 1 }}
      title="Taskuary types this saved sign-in into the page - the agent never sees it">Sign in as {a}</a>}</React.Fragment>)}
    {going && !still && <span role="status"> - signing in…</span>}{err && <span role="alert" style={{ color: "var(--tq-danger, #8a2f2f)" }}> - {err}</span>}</span>;
}

// AN ACT A CONNECTOR DECLARES (the owner, 2026-11-05: "each connector should have settings what the action view looks like no?"): a post with its
// picture and who sees it, a tracker comment, a new GitHub issue - its fields read off the catalogue (actionCard.js), each line and its words his
// to change while it waits, its press named by the act ("Post to LinkedIn", "Create issue"). The press is the one decide road every proposal
// takes (/api/reviews/{id}/decide -> proposals.execute); a post on a network not connected goes up through the agent's browser at his press,
// its final Post held for him (the owner, 2026-11-22: "card first, sign-in at the press"). `past`: the chat moved past it, greyed (MovedPast)
// `step`: {review, what} - the step of that browser road held for him now (chatlog.advance): THIS card's next press, drawn here (walk 22,
// 2026-11-25: the final Post was held and nothing anywhere could be pressed)
// ...drawn again only when what it is handed changed, or a newer word on a card landed (useNewestViews)
export const ActReview = /* @__PURE__ */ React.memo(function ActReview({ row: was, tid, live = true, onChanged, past = false, step = null, aside = past ? viewOf(was).aside : "" }) {
  useNewestViews();
  const given = past ? asLive(was) : was, page = React.useContext(PageCtx);
  // ...A PRESS ANSWERED IS THE CARD'S STATE AT ONCE (the card round, 2026-11-18): the status the server answered with stands over a row that still
  // says pending, until that row says it too - one answered elsewhere (`already`) holds greyed instead, its words not this card's to say
  const [settled, setSettled] = useState(null), inLine = React.useContext(LineSettled);
  const answered = !!settled && given?.Status === "pending", row = answered && settled.mine ? { ...given, Status: settled.Status, view: settled.view } : given;
  const held = answered && !settled.mine ? "held" : "";
  const p = row?.post || {}, act = actionFor(p.type, p), st = stateOf(row, live), tk = textKey(act);
  // ...HIS WORDS AND PICKS ARE KEPT BY THE CARD'S REVIEW (heldEdits.js): drawn again elsewhere in the chat - set down under a later turn, a
  // tab come back to - the card reads them back, never the proposal's again; one moved past too (heldEdits.cardEdit)
  const kept = cardEdit(row);
  // Only edits belong in local state. A replacement under the same review ID
  // must refresh the untouched copy and fields along with its attachment.
  const [editedText, setTextNow] = useState(null), [editedVals, setValsNow] = useState(null), [copy, setCopy] = useState(null);
  const text = editedText ?? kept?.text ?? String(p[tk] || "");
  const copyState = copy?.id === row?.ReviewId && copy?.text === text ? copy.state : "";
  const vals = { ...valuesOf(act, p), ...(editedVals ?? kept?.vals) };
  const setText = (v) => { if (!past) holdEdit(row.ReviewId, { text: v }); setTextNow(v); };
  // ...his picks and lines are kept as the press sends them too (`fields`: only what he moved), so a press from another screen sends them
  const setVals = (f) => { const n = f(vals), m = changed(act, p, n); if (!past) holdEdit(row.ReviewId, { vals: n, fields: Object.keys(m).length ? m : null }); setValsNow(n); };
  // ...and one review drawn twice reads the same in both, as a reply's two cards do
  useEffect(() => (past ? undefined : onHeld((id) => { const e = seedEdit(id); if (e?.text != null) setTextNow(e.text); if (e?.vals) setValsNow(e.vals); }, row?.ReviewId)), [row?.ReviewId, past]);
  const [pressing, setBusy] = useState(""), [err, setErr] = useState(""), [viewing, setViewing] = useState(null), [fix, setFix] = useState(null);
  const done = answered && settled.mine && ["approved", "edited"].includes(settled.Status) ? settled : null;
  const busy = pressing || held;
  // ...held above the early return: a hook after it changed their order between renders (React warned on the gallery's run)
  const connectRef = useRef("");
  if (!act) return null;
  // ...gone by it, it reads what he pressed - his words, his picks - not the proposal's until the row comes back with them
  // ...AND ONE HIS PRESS FAILED ON READS WHAT HE PRESSED TOO (the owner, 2026-11-26: a post he had edited failed and its card went back to the
  // agent's words) - asLeft, until the row comes back with them (its FinalText, verdicts)
  const awaitingPost = !answered && st.done && given?.Status === "pending" && !past;
  const shown = (answered && settled.mine) || awaitingPost ? asLeft(act, p, text, vals) : p, edit = !!st.live && !done && !busy;
  const fs = fieldsOf(act, shown, !!st.live && !done), post = act.kind === "post", w = wordsOf(act, done || st.live ? vals : p);
  // ...EVERY POST CARRIES ITS PICTURE (the owner, 2026-11-20): one its network takes no upload for is shown all the same, to save and add by hand
  const img = fs.find((f) => f.type === "image" && f.value) || (p.image ? { key: "image", value: p.image, manual: true } : null);
  const pic = img ? outputRow(tid ?? row?.TaskId, img.value) : null;
  const box = fs.find((f) => f.key === tk), max = box?.max, n = lengthOf(box, text), over = max && n > max;
  // ...A POST WHOSE POST RAN AND WAS NEVER SEEN ON THE SITE (card.view `post` not_seen; the owner, 2026-12-13) is no settled card: its result
  // reads Not confirmed where it would stand, and its one press is Check - its agent reads the site, nothing is posted again
  const unseen = st.post === "not_seen" && !past;
  const go = done?.url || st.url, gone = (!!done || st.done) && !unseen;
  // ...a press that failed before this card was drawn is still said on it: the review keeps it (store.review_act_failed)
  const failed = err || (!busy && !gone && ["pending", "failed"].includes(viewOf(row).state) && viewOf(row).error) || "";
  const moved = changed(act, p, vals), edits = Object.keys(moved).length ? { fields: moved } : {};
  const decide = async (verb) => {
    setBusy(verb); setErr("");
    const o = await press(api, row.ReviewId, pressOf(verb, act, p, text, vals), 2);
    // A stored claim is the acknowledgement. Rendering it as an error grew the card, scrolled
    // the controls out of view and briefly brought back a second Post button.
    const line = whyNot(o, post ? "posted" : "sent"), status = o.data?.status;
    // ...the card's view as the server answered it (card.view) - never one worked out here - his failed press said in the words it failed with
    const v = o.data?.view;
    if (runs(o)) setSettled({ Status: "pending", mine: true, view: v });
    else if (status && status !== "pending") { setSettled({ Status: status, view: line ? { ...v, state: "failed", mark: "failed", error: line } : v, url: o.data.result?.url || "", mine: o.kind !== "already" });
      inLine?.(row.ReviewId, { failed: !!line }); }
    else setErr(line === SAVE_ERROR ? "" : line);
    setFix(o.data?.connect || null);
    if (o.kind !== "error" && reads(o)) onChanged?.();
    setBusy("");
  };
  const viaBrowser = async () => {
    setBusy("browser"); setErr("");
    try {
      await savedEdit(row.ReviewId, text);
      const { data } = await api.post(`/api/reviews/${row.ReviewId}/via-browser`, { final_text: text, shown: p, ...edits });
      if (data?.ok) setSettled({ Status: data.status || "approved", mine: true, browser: true, view: data.view });
      else setErr(data?.why || "It could not be handed over.");
      if (reads({ settled: settle(data?.row) })) onChanged?.(); }
    catch (e) { if (e.message !== SAVE_ERROR) setErr(e?.response?.data?.detail || e?.message || "It could not be handed over."); }
    setBusy("");
  };
  // ...the held step's own press: the one decide road, on the step's review - what it did is this card's next state, as the list says it
  const decideStep = async (verb) => {
    setBusy(`step:${verb}`); setErr("");
    const o = await press(api, step.review, { verb }, 2);
    setErr(landed(o) || o.kind === "already" ? "" : failLine(o, "done"));
    if (o.kind !== "error" && reads(o)) onChanged?.();
    setBusy("");
  };
  const set = (k) => (v) => setVals((x) => ({ ...x, [k]: v }));
  // ...ONE SHELL (Artifact ReviewCard): a line it declares his to change is a row in every state, its words in the one box - read-only once
  // it is not his to change - never a row while it waits and gone, or a box turned plain text, as it settles
  const poll = isPoll(p), invalidPoll = edit ? pollError(p, vals) : "";
  const has = (f) => f.value || (f.edit && (!poll || f.editable));
  // ITS FIELDS FROM ITS DECLARATION: its picks under the label, a heading line bold, its other lines, its words, its picture once
  const fields = [
    ...fs.filter((f) => f.type === "choice").map((f) => ({ ...f, value: edit || done || !gone ? vals[f.key] : f.value, editable: edit, keepSelect: post, onChange: set(f.key) })),
    // ...each line labelled, as its card declares it says it: money in its unit, a thing by its name with its id (shownOf)
    ...fs.filter((f) => ["line", "money"].includes(f.type) && has(f)).sort((a, b) => !!b.heading - !!a.heading)
      .map((f) => ({ ...f, type: f.heading ? "heading" : "line", value: f.editable ? vals[f.key] : shownOf(f, shown), editable: edit && f.editable, onChange: set(f.key) })),
    // ...the versions its agent gave of the words, a pick over the box as on a letter (versionPick): his press sends the box - the one he picked
    ...versionPick(versionsOf(row), text, edit && !gone, setText, post ? "posted" : "used"),
    ...(hasBox(act) ? [{ key: tk, type: "text", code: codeBody(p) || ["query", "script", "command"].includes(tk), language: p.language || p.type, label: fs.find((f) => f.key === tk)?.label || "Words", box: true, value: boxWords(gone, text, shown, tk),
      editable: edit && !gone, onChange: setText, dim: !gone && !st.live, over: over ? `${n} of ${max} characters` : "" }] : []),
    ...(pic ? [{ key: "image", type: "picture", value: img.value, file: pic, alt: p.alt || pic.name }] : []),
  ];
  const ok = !busy && actPressable(act, p, text, vals) && !over && !invalidPoll;
  const browserDisabled = !ok || !text.trim() || (poll && vals.publish === "draft");
  // ...his no, as every card draws it (tone x)
  const dismiss = { id: "dismiss", label: "Dismiss", tone: "x", disabled: !!busy, run: () => decide("reject"), attrs: { "data-tq-act-dismiss": "" } };
  // ...his one Try again on a card whose press failed where a second try could get past it: the press alone - the server holds his words
  const again = async () => { setBusy("approve"); setErr(""); const o = await press(api, row.ReviewId, { verb: "approve" }, 2);
    if (!landed(o) && o.kind !== "already") setErr(failLine(o, post ? "posted" : "sent")); setFix(o.data?.connect || null); if (o.kind !== "error") onChanged?.(); setBusy(""); };
  // ...and its connection's Connect first, where the connection refused it (walk 28: a token expired - Try again alone met the same no)
  const reconnect = row?.connect ? [{ id: "connect", label: row.connect.label, tone: "p", run: connectRun(row.connect.href), attrs: { "data-tq-act-connect": "" } }] : [];
  const check = async () => { setBusy("check"); setErr("");
    const o = await api.post(`/api/reviews/${row.ReviewId}/check`).then((r) => r.data, () => ({ ok: false, why: "The check did not reach Taskuary - try again." }));
    if (!o.ok) setErr(o.why || "Nothing was checked."); onChanged?.(); setBusy(""); };
  const pressRow = unseen ? [{ id: "check", label: busy === "check" ? "Checking…" : "Check", tone: "p", spin: busy === "check", disabled: !!busy, run: check,
    attrs: { "data-tq-act-check": "" } }]
    : triesAgain(row) && !past ? [...reconnect, { id: "approve", label: busy === "approve" ? w.busy : btn("try_again"), tone: reconnect.length ? "s" : "p",
    spin: busy === "approve" || busy === "browser", disabled: !!busy, run: post && row?.connect ? viaBrowser : again, title: hint("try_again"), attrs: { "data-tq-act-again": "" } }]
    : gone || !st.live ? [{ id: "approve", label: w.press, tone: "p" }, dismiss] : row?.connect ? [
    ...(post ? [{ id: "browser", label: busy === "browser" ? "Posting…" : btn("approve", "browser"), tone: "p", spin: busy === "browser", disabled: browserDisabled, run: viaBrowser,
      attrs: { "data-tq-act-browser": "" } }] : []),
    { id: "connect", label: row.connect.label, tone: post ? "s" : "p", run: connectRun(row.connect.href), attrs: { "data-tq-act-connect": "" } },
    { id: "copy", label: copyState === "done" ? `✓ ${btn("copy", "done") || "Copied"}` : copyState === "failed" ? "Copy failed — retry" : btn("copy"),
      tone: "s", disabled: !!busy || copy?.state === "writing" || !text.trim(), spin: copy?.state === "writing", title: hint("copy"), attrs: { "data-tq-act-copy": "" },
      run: async () => {
        const attempt = { id: row.ReviewId, text };
        setCopy({ ...attempt, state: "writing" });
        try { await copyText(text); setCopy({ ...attempt, state: "done" }); }
        catch { setCopy({ ...attempt, state: "failed" }); }
      } }, dismiss]
    : [{ id: "approve", label: busy === "approve" ? w.busy : w.press, original: w.press, tone: "p", spin: busy === "approve", disabled: !ok, run: () => decide("approve"),
      title: act.note || hint("approve", post ? "post" : "action"), attrs: { "data-tq-act-press": "" } }, dismiss];
  // ...HIS PRESS SETTLED THE CARD, AND A PAGE STEP OF PUTTING IT UP IS ITS NEXT STEP (locked rules 2, 5, 10; both engines' eval round: an X tab
  // posted through the browser went back from done to waiting when its sign-in came, lost 16 px and relit above his newest line): the step's
  // own press is drawn on the card in the box it stands in, the card stays settled - a settled card is never lit again
  const stepRow = step && gone && !past && ["posting", "handed"].includes(st.post) ? [
    { id: "approve", label: step.press === "done" ? "I'm done" : btn("approve", "action"), tone: "p", spin: busy === "step:approve", disabled: !!busy, run: () => decideStep("approve"), attrs: { "data-tq-act-step": step.review } },
    { ...dismiss, run: () => decideStep("reject") }] : null;
  // Approval ends on the server's acknowledgement. Execution can take minutes and has its own outcome.
  const handed = post && ["handing", "handed"].includes(st.post);
  const after = stepRow || unseen ? null
    : viewOf(row).execution ? outcomeOf(row)
    : handed ? { mark: "approved", label: "✓ Approved", rest: "Agent is posting…" }
    : post && ["posting", "unconfirmed"].includes(st.post) ? { working: true, accepted: true, label: "Posting…" }
    : gone ? { mark: "approved", label: `✓ ${done && !done.browser ? w.done : st.said}`,
      ...(go ? { link: { href: go, text: `See it on ${row?.network}` } } : {}) }
    : st.going ? { working: true, accepted: true, executing: true, label: w.busy || st.said }
    // Keep the same progress indicator and disabled neighbours from click through acknowledgement.
    // Only the server can add the Approved label.
    : post && st.live && ["approve", "browser"].includes(pressing)
      ? { working: true, label: pressing === "browser" ? "Posting…" : w.busy }
    : !st.live && !st.failed ? viewOf(row).mark === "aside" ? { mark: "aside", label: viewOf(row).aside || ASIDE_SAID } : { mark: "dismissed", label: `✗ ${st.said}` } : null;
  // ...the line as it stood while it waited, kept for the card's life: the settled row no longer says it is not connected
  const connectSaid = row?.connect ? `${row.connect.says}${post ? ` - Post via the browser is ${row.network || "the site"}'s own Post of exactly these words` : row.connect.waits ? ` - ${row.connect.waits}` : ""}` : "";
  if (connectSaid) connectRef.current = connectSaid;
  const keptConnect = connectSaid || connectRef.current;
  return (<MovedPast on={past}>
    <ReviewCard id={row?.ReviewId} about={row?.About ? aboutOf(row) : null} kind={act.kind} state={cardState({ past, gone, live: !!st.live, going: !!st.going || ["approve", "browser"].includes(pressing) })} data-tq-act={row?.ReviewId} data-tq-act-kind={act.kind}
      {...(stepRow ? { "data-tq-step-waits": step.review } : {})}
      label={post ? postHead(row) : headOf(act, shown) || act.title} word={post ? "Post" : String(act.title || "").replace(/\s*\(.*\)/, "").split(" ")[0]} undone={act.undone} at={done?.DecidedAt || row?.DecidedAt || ""}
      // ...A POST AS ITS NETWORK WILL SHOW IT (docs/card-design-d): on its stub where, as whom, what rides with it; on the right its face, its
      // name, when and who sees it, then the words and the picture
      facts={post ? [{ label: "On", node: <span className="tq-tk-val tq-tk-on">{hasLogo(act.card) ? <ChannelIcon channel={act.card} sx={{ fontSize: 18 }} />
        : <i className="tq-tk-face" aria-hidden="true">{String(row?.network || "?")[0]}</i>}{row?.network}</span> },
        { label: "As", value: row?.as || `Your ${row?.network || ""} account`.replace("  ", " ") }, ...(pic ? [{ label: "With", last: true, value: `1 ${pic.preview === "video" ? "video" : "image"} · ${pic.name}` }] : [])] : viewOf(row).auto ? [{ label: "Who", value: viewOf(row).auto }] : null}
      poster={post ? { face: faceOf(row), name: row?.as || `Your ${row?.network || ""} account`.replace("  ", " "),
        // ...once it went, when it went in place of when it would (D: "10:44 AM · Anyone")
        line: gone && (done?.DecidedAt || row?.DecidedAt) ? [fmtDateTime(done?.DecidedAt || row?.DecidedAt), ...fields.filter((f) => f.type === "choice" && f.key !== "publish").map((f) => choiceOf(f, f.value)?.label).filter(Boolean)].join(" · ")
          : [...fields.filter((f) => f.type === "choice")].sort((a, b) => (b.key === "publish") - (a.key === "publish")).map((f) => choiceOf(f, f.value)?.label).filter(Boolean).join(" · ") || "Now" } : null}
      fields={fields} press={stepRow || pressRow} connect={past || gone || unseen || row?.connect ? null : fix} after={after} aside={aside}
      failed={unseen ? err || st.said : invalidPoll || failed || (stepRow && err) || ""} failedMark={unseen ? "Not confirmed" : ""} onView={setViewing}
      before={stepRow ? <Typography data-tq-act-step-says="" sx={{ fontSize: 12.5, color: INK, mb: 0.75 }}>{step.press !== "done" ? `Waiting for your press - the next step of putting this up: ${step.what}`
          : <>{step.what}{pageOpen(page) ? " - on the page beside this card" : <> - its page is not open on your screen (<OpenPage tid={tid ?? row?.TaskId} />)</>}</>}
        {step.fill && <> - <FillLink tid={tid ?? row?.TaskId} /></>}</Typography>
        : (!past && !gone && st.live && <DraftSaveWarning id={row.ReviewId} />)} why={stepRow || row?.About ? "" : cardWhy(row)}
      // ...ITS NOT-CONNECTED LINE UNDER THE CARD IN EVERY STATE, faded once settled: in the press row while it waited, it went with the row at his
      // no and the card shrank by it (448 -> 425 px, the card gallery's size check, 2026-12-12)
      under={<>
        {keptConnect && <Typography data-tq-not-connected="" sx={{ fontSize: 12, color: FAINT, mt: 0.75, ...(st.live && !gone ? {} : { visibility: "hidden" }) }} {...(st.live && !gone ? {} : { "aria-hidden": "true" })}>{keptConnect}</Typography>}
        <FileDialog file={viewing} onClose={() => setViewing(null)} /></>} />
  </MovedPast>);
});
