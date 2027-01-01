// ONE ARTIFACT FOR EVERYTHING A TURN SETS DOWN (the owner, 2026-11-24: "any chart/pdf etc should also be a white artifact; 2 ways to hit the
// same code: either artifact creation or review step"): a file the agent made, a view it drew, and anything it hands him for review - an
// email, a reply, a post, a GitHub comment, a held step, sent or waiting - stand in this one raised frame (appTheme.css .tq-turn-frame).
// `label` is what it is in plain words, over its content; `press` is the row under it - none for a thing made, the press named by what it does
// for a thing to review. What is inside (a picture, a preview, a view's blocks, editable words) is the content's own renderer.
import React, { useContext, useEffect, useLayoutEffect, useMemo, useRef, useState } from "react";
import { lineAt, lineShift, lineStep, moveOn, MOVE_AFTER, shownTab, withSettled } from "./cardLine.js";
import { VIEW_PLACED } from "./chatStream.js";
import { Box, Button, Checkbox, CircularProgress, Popover, Typography } from "@mui/material";
import { busyButton } from "./busyButton.js";
import OpenInNewIcon from "@mui/icons-material/OpenInNew";
import { KeptPresses, keptRow, tookOf } from "./PassedCard.jsx";
import { ASIDE_SAID, cardCopyText } from "./cardView.js";
import CopyCorner, { CopyBlock } from "./CopyCorner.jsx";
import { CcRow, DraftField, StubLabel, TINT, ToRow } from "./ui.jsx";
import { attUrl } from "./fileSave.js";
import { AHEAD, whenSeen } from "./visible.js";
import { FOCUS_RING, pressable } from "./pressable.js";
import { Md, MdLine } from "./md.jsx";
import { changeSaid, lengthSaid, sentenceChange, tints } from "./textDiff.js";
import { ACCENT, ALERT_INK, BORDER, DIM, FAINT, INK, label as LABEL } from "./theme.jsx";
import { safeHref } from "./shownPages.js";
import { fmtDateTime } from "./dates.js";
import { BOX_ATTACH } from "./questionsCard.js";
import { whySources } from "./reviewProposal.js";
import { openAppLink } from "./appLinks.js";
import { NO_ANSWER, STILL } from "./press.js";
import { CODE_WRAP, FOLDED, canPretty, folds } from "./codeBox.js";
import { CATALOGUE } from "./connectorCatalog.js";

export default function Artifact({ as = "div", label = null, press = null, fill = false, className = "", sx, frameRef = null, children, feedback, ...rest }) {
  const frame = (
    <Box ref={frameRef} component={as} className={`tq-turn-frame${fill ? " tq-turn-wide" : ""}${className ? ` ${className}` : ""}`} sx={sx} {...rest}>
      {label != null && <Box data-tq-artifact-label="" className="tq-card-title" sx={{ overflowWrap: "anywhere" }}>{label}</Box>}
      {children}
      {press}
    </Box>);
  // Keep the same wrapper across the press. The chat can lay out one item
  // while the alert grows below it without shrinking the review frame.
  return feedback === undefined ? frame : <div className="tq-review-group">
    {frame}
    {feedback && <Box className="tq-card-feedback">{feedback}</Box>}
  </div>;
}

// ANYTHING FOR HIS REVIEW IS THIS ONE CARD (the owner, 2026-11-24: "anything that needs review is ONE generic white raised artifact with editable
// text (label, text, files, one press button named by what it does) - never hard-coded per kind"). An email, a reply, a post, a GitHub comment,
// a Jira move, a held step, a bulk job: each kind only maps its DATA onto these props (ReviewDecision.jsx); the road the press takes is the
// server's. Its after-state - sent, posted, failed, dismissed - is drawn here, on the same card, in place of its press row.
// `fields`: [{key, type, label, value, editable, onChange, ...}] in the order they read; type `line` (a line of words: a subject, a title),
// `heading` (a bold title line), `text` (the words: a body, a post, a comment), `choice` (a pick, on the line under the label), `to` and `people`
// (an email's recipients), `read` (a fact it goes by: where it goes), `picture` (one picture, once - the one-item rule), `change` (new words for
// old: the new text whole, marked where it changes against `was`), `ask` (one of the agent's questions: a pick and a line to answer in), `facts` (what it will be once pressed, a row each: `rows` [{label, now, was?}]).
// `press`: [{id, label, tone: p | s | q | x, run, disabled, title, spin, hidden, attrs}] - p the press named by what it does, s the others, q a
// quiet one (Dismiss), x a no in red. `after`: {mark, label, line, link: {href, text}} - what the press did. `items`: a bulk card's rows.
// A CARD OPENED AS A ROW OF A BULK CARD HAS NO PRESS OF ITS OWN (the owner, 2026-11-29: "bulk cards one press of course"): its words stay his to
// edit and its tick box is his drop, but the bulk card's one press does it - so any kind drawn inside one (BulkCard.jsx) draws no press row
export const InBulk = React.createContext(false);
// THE AGENT'S NOTE ON A CARD (reviewProposal.cardWhy: what he needs to know to press) IS NEVER READ AS THE CARD'S OWN WORDS (the owner's live
// routine, 2026-11-29: "Expanded LinkedIn thought piece ... Background: <links>" stood over the post in the post's own type, and read as its
// first lines): the agent's aside - smaller, quieter, set off by a rule at its side - over the words that go
// Keep ordinary field values literal. Only the author marks code, using Markdown fences.
// Outside mode keeps even a view fence as copyable source on a review card.
const CardText = ({ text }) => typeof text === "string" && /^ {0,3}(?:`{3,}|~{3,})/m.test(text)
  ? <Md outside text={text} style={{ font: "inherit", color: "inherit", whiteSpace: "normal" }} /> : text;

export const CardWhy = ({ text, sx = {} }) => (!text ? null :
  <Typography component="div" data-tq-card-why="" sx={{ fontSize: 12, lineHeight: 1.45, color: DIM, fontStyle: "italic", borderLeft: "2px solid var(--tq-border-strong, #d6cfc4)", pl: 1, mb: 1, overflowWrap: "anywhere", ...sx }}><CardText text={text} /></Typography>);
// WHAT WAS FOUND ON THE ITEM A CARD ENDS, AND WHAT OTHERS WROTE ON IT (bulkCard.aboutOf): each one's words shown from their start, the whole a press away
const LONG_SAID = 280;
function Said({ who, text }) {
  const [all, setAll] = useState(false), long = text.length > LONG_SAID;
  return <Box data-tq-card-said="" sx={{ mt: 0.5, fontSize: 12.5, lineHeight: 1.45, color: DIM, overflowWrap: "anywhere" }}>
    <b style={{ color: INK, fontWeight: 600 }}>{who}</b>{" "}<span style={{ whiteSpace: "pre-wrap" }}>{long && !all ? `${text.slice(0, LONG_SAID).trimEnd()}…` : text}</span>
    {long && <Button size="small" aria-expanded={all} onClick={() => setAll((x) => !x)} sx={{ minWidth: 0, p: 0, ml: 0.75, fontSize: 12, verticalAlign: "baseline" }}>{all ? "Show less" : "Show all"}</Button>}
  </Box>;
}
export const CardAbout = ({ a, sx = {} }) => { if (!a) return null; const f = whySources(a.found), { words, sources } = whySources(a.note); return (
  <Box data-tq-card-about="" sx={{ mb: 1, ...sx }}>
    {a.found && <Typography data-tq-card-found="" sx={{ fontSize: 13, lineHeight: 1.5, color: INK, overflowWrap: "anywhere" }}>{f.words}</Typography>}
    <CardWhy text={words} sx={{ mt: a.found ? 0.5 : 0, mb: 0 }} /><CardSources sources={[...f.sources, ...sources]} />
    {a.said.length > 0 && <Typography component="div" sx={{ fontSize: 12, fontWeight: 600, color: DIM, mt: 0.75 }}>
      {a.said.length === 1 ? "1 comment on it" : `${a.said.length} comments on it`}{safeHref(a.link) && <> · <a href={safeHref(a.link)} target="_blank" rel="noreferrer noopener" style={{ color: "inherit" }}>Open it</a></>}</Typography>}
    {a.said.map((s, i) => <Said key={i} {...s} />)}
  </Box>); };
// ...its links, numbered as the note numbers them, at the card's foot over its presses (reviewProposal.whySources)
export const CardSources = ({ sources }) => (!sources?.length ? null :
  <Box data-tq-card-sources="" sx={{ mt: 1, pt: 0.75, borderTop: `1px solid ${BORDER}` }}>
    <Typography component="div" sx={{ fontSize: 12, fontWeight: 600, color: DIM, mb: 0.5 }}>Sources</Typography>
    {sources.map((s) => <Typography key={s.n} component="div" sx={{ fontSize: 12, lineHeight: 1.5, color: DIM, overflowWrap: "anywhere" }}>
      {s.n}. {safeHref(s.url) ? <a href={safeHref(s.url)} target="_blank" rel="noreferrer noopener">{s.title}</a> : s.title}</Typography>)}
  </Box>);
// `why`: the agent's note on the card - its words over the card, its links numbered as Sources at its foot (one road for every card)
// A CARD KEEPS ITS BOX FOR LIFE (the owner, 2026-12-03: "All cards never change size from when they're rendered ever regardless of what you
// press, move on etc."; 2026-12-06: "all flaws fix like this and then lock"). ONE SHELL, TWO RULES, every card of every kind:
//  1. its rows are the same in every state - waiting, going, pressed, failed, answered, dismissed, set aside, opened again: a state changes only
//     the words and marks inside them (the matrix, test/cardBox.test.mjs, draws each kind in each state and fails on any row that comes or goes);
//  2. so its height is its content's, the same before a press, after it and after a reload - never a height it remembers: a box held from its
//     first draw clipped what settled under it (walk, 2026-12-07: a sent email's "✓ Sent" row cut off) and came back another height on a reload
//     (403 -> 278 px). A failure is said in the row its presses stand in, one line beside the way on (locked rule 2), its whole reason a click
//     away (FailLine) - never a row of its own (the rule check, 2026-12-06: a draft that could not post grew 164 -> 264 px to say why).
// ...AND ITS WIDTH IS THE CHAT'S SHARE, NEVER A PX IT REMEMBERS (locked rule 14; the owner's live app, 2026-12-11: a card raised while the browser
// pane stood beside the chat kept that narrow px - ~40% of the chat once the pane folded): the frame's width is --tq-turn-item, a share of the
// chat column (appTheme.css .tq-turn-frame, cqw), so it follows the chat as the pane opens or folds. Only its height is its content's (above)
// ...EVERY KIND OF CARD THE SHELL DRAWS, each in the matrix (test/cardBox.test.mjs) in every state: one not on this list is marked, and fails it
export const CARD_KINDS = new Set(["email", "reply", "calendar", "questions", "action", "skill", "closeout", "bulk",
  ...CATALOGUE.flatMap((c) => (c.actions || []).filter((a) => a.tool).map((a) => a.kind))]);
// ...a press still at work, or not answered yet (press.js, the app's own words), is a state, never a failure: said in the secondary ink
const stillGoing = (t) => t === STILL || t === NO_ANSWER;
// ...THE WORD A PRESS THAT DID NOT GO READS, from the word it was named by: "Send" -> "Not sent", "Post to LinkedIn" -> "Not posted"
const NOT = { send: "sent", reply: "sent", post: "posted", pay: "paid", push: "pushed", merge: "merged", delete: "deleted", comment: "posted", save: "saved", enter: "entered",
  book: "booked", share: "shared", move: "moved", open: "opened", submit: "submitted", create: "created", close: "closed", run: "run", deploy: "deployed", accept: "sent", decline: "sent", update: "updated", publish: "published" };
const verbOf = (label) => NOT[String(label || "").trim().split(/[\s,]+/)[0].toLowerCase()] || "";
export const notWord = (label) => `Not ${verbOf(label) || "done"}`;
// ...and the word a press at work reads, from the word it is named by: "Send 3 emails" -> "Sending…", "Post to LinkedIn - all 6" -> "Posting…"
const ING = { sent: "Sending", posted: "Posting", paid: "Paying", deleted: "Deleting", pushed: "Pushing", merged: "Merging", saved: "Saving" };
export const workWord = (label) => `${ING[verbOf(label)] || "Working"}…`;
// ...and the word a press that went reads, where its card has no word of its own for it: "Send 3 emails" -> "Sent", else "Done"
const doneWord = (label) => ((v) => (v ? v[0].toUpperCase() + v.slice(1) : "Done"))(verbOf(label));
// ...the one press a card is named by: the filled one
const primaryOf = (press, lit = "") => press.find((v) => !v.hidden && v.id === lit) || press.find((v) => !v.hidden && v.tone === "p") || press.find((v) => !v.hidden);
// ...ITS PRESS ROW AS IT WAITED, BY CARD (the owner, 2026-12-04: a settled card keeps every option it had, greyed): a caller that draws no press
// once settled still shows the buttons it had
const PRESSES = new Map();
// ...ITS HEADER LABELS' COLUMN AS WIDE AS ITS LONGEST LABEL (docs/CARD-DESIGN.md rule 7; the design judge, 2026-12-12: a settings card's "Poll
// minutes" and "Email signature" stood their values at two edges): a width that holds the longest of them at the label's size - a little over
// the widest letters, so every value starts at one edge - and never under the 4em a To and a Subject take
const HEADED = new Set(["line", "read", "to", "people"]);
const headWidth = (fields) => `${Math.min(10, Math.max(4, 0.62 * Math.max(0, ...fields.filter((f) => HEADED.has(f.type)).map((f) => String(f.type === "to" ? "To" : f.label || "").length))))}em`;   // ...nor past 10em: a longer label pushes its own value only
// CARD DESIGN D, TICKET (docs/card-design-d; the owner, 2026-12-12: "I like D more ... build it"): every card is a ticket - a tinted stub on
// the left saying what it is and every fact it goes by (who it goes to, one person a line; what rides with it; where and as whom it posts),
// the content on the right (its title, its words), one action bar under both. After a press the stub turns green and is stamped with the
// result (SENT, POSTED), and the pressed button itself reads it, the same size, the time where the other button stood; a failed press turns
// the stub red (NOT SENT) and says its reason whole under the bar. A QUESTION IS C, BOLD ("C for questions is the best though.."): no stub, a
// chip, the question large, the agent's lean, a 56px row a choice (ticket.css)
const KIND_WORD = { email: "Email", reply: "Reply", calendar: "Invite", questions: "Question", closeout: "Close out", skill: "Skill", bulk: "Bulk", post: "Post",
  tracker: "Ticket", record: "Record", action: "Action" };
const TONE = { post: "post", questions: "ask" };
// ...the stamp is the result's word: "✓ Sent - not yet seen on the site" stamps SENT; a sentence too long for a stamp, its kind's plain word
const NO = new Set(["dismissed", "discard", "aside", "handed"]);
export const wordOf = (a) => String(a?.label || "").replace(/^[✓✗!]\s*/, "").split(/ - | · |; /)[0].trim();
const stampOf = (a, undone) => { if (!a) return null; if (a.working) return null;
  const tone = a.mark === "failed" ? "fail" : NO.has(a.mark) ? "no" : "ok", w = a.mark === "aside" ? "Set aside" : a.mark === "failed" ? undone : wordOf(a) || (tone === "no" ? "Dismissed" : "Done");
  // ...a stamp is a word or two: a longer result stamps its plain DONE / NOT DONE, so it stands beside the kind
  return { tone, word: w.length > 13 ? tone === "ok" ? "Done" : "Not done" : w }; };
// ...a kind past this many letters holds a second line for its stamp (ticket.css [data-long]): COMMENT stood "COMM..." beside COMMENTED in the narrowest stub
const LONG_KIND = 6;
const UNDONE = { post: "Not posted", email: "Not sent", reply: "Not sent", calendar: "Not sent", questions: "Not sent" };
// ...the facts a ticket's stub holds: who and where it goes, what rides with it, the picks that say how - and, where the card has words of its
// own to read, its short labelled lines; with no words, those lines are its content and stay on the right
const BODY = new Set(["text", "change", "picture", "view", "facts", "ask", "picks"]);
// ...his labelled lines are facts on the stub always (a bill's vendor, amount, account); a read line where the card has words of its own to read
const stubbed = (f, body) => f.stub ?? (["to", "people", "choice"].includes(f.type) || (f.label && f.key !== "subject" && (f.type === "line"
  || (body && f.type === "read" && String(f.value ?? "").length <= 140 && !String(f.value ?? "").includes("\n")))));
export function ReviewCard({ id = "", kind = "", state = "waiting", label: title = null, face = "", fields = [], files = null, before = null, press = [], why = "",
  lit = "", nowrap = false, tail = null, failedMark = "", after: given = null, aside = "", failed = "", under = null, items = null, barRef = null, onView = null, connect = null, settled = null,
  word = "", about = null, facts = null, poster = null, band = false, undone = "", at = "", children, ...rest }) {
  // ...SETTLED (pressed, dismissed, answered, set aside): the same card, its pressed button the result - never taken away.
  // `settled`: true, or the mark of the press it took where no `after` says it ("approved", "dismissed")
  // ...SET ASIDE (the chat moved past it, `state` passed) IS SETTLED TOO, AND SAYS WHY (the design judge, 2026-12-06: a draft his line set aside drew
  // a grey Send alone - no mark, no reason): its reason (`aside`: the view's) where its time would stand
  const passed = state === "passed" && !given ? { mark: "aside", label: aside || ASIDE_SAID } : null;
  const over = passed || (settled ?? !!given), bulk = useContext(InBulk);
  // ...AND ITS FIELDS THE SAME, NONE HIS TO CHANGE OR FOCUS (the owner, 2026-12-09: an Accepted invite drew its empty note box with a caret in
  // it, "some weird box"): greyed like its buttons, holding what went - whatever its caller said of them
  if (over) fields = fields.map((f) => ({ ...f, editable: false, over: true }));
  const keptPress = over ? PRESSES.get(String(id)) || keptRow(press) : [];
  // ...settled by a press with no `after` of its own (`settled`: its mark): its word the press's own - "Send 3 emails" went, so "✓ Sent" (card-design-2)
  let after = given || passed || (typeof settled === "string" ? { mark: settled, label: settled === "approved" ? `✓ ${doneWord(primaryOf(keptPress)?.label)}` : settled === "failed" ? notWord(primaryOf(keptPress)?.label) : "" } : null);
  const live = fields.some((f) => f.editable);
  // ...THE CONNECTION HIS PRESS'S ANSWER NAMED (verdicts: "press Connect LinkedIn on this card first") IS ON THE CARD AT ONCE (walk 42: the words
  // named a Connect drawn only once the task was opened again): its press first, the card's own after it - never twice
  const fix = connect?.href && !press.some((v) => v.attrs && "data-tq-act-connect" in v.attrs);
  press = fix ? [{ id: "connect", label: connect.label, tone: "p", run: () => openAppLink(connect.href), attrs: { "data-tq-act-connect": "" } },
    ...press.map((v) => (v.tone === "p" ? { ...v, tone: "s" } : v))] : press;
  // ...never a row caught mid-press: a working label ("Sending…", "Checking delivery…") is not a button it waited with - kept, a sent card
  // stood "Sending…" greyed beside its "✓ Sent" (the card gallery, 2026-12-11); nor a run's own row (a bulk card's "Stop the rest" while it goes)
  if (id !== "" && id != null && !over && state !== "going" && press.length && !press.some((v) => v.spin || /…$/.test(String(v.label ?? "")))) PRESSES.set(String(id), keptRow(press));
  // ...a row of a bulk card has its note on the row (CardAbout), never again in the card opened under it
  const note = useMemo(() => whySources(bulk ? "" : why), [why, bulk]);
  const anyLit = press.some((v) => v.id === lit && !v.hidden), working = press.some((v) => v.spin && !v.hidden);
  // ...ITS WORDS COPY FROM ITS CORNER, as an answer's and a code block's do (CopyCorner): read at the press, so his edit is what is copied
  const copy = cardCopyText(fields);
  const info = typeof failed !== "string" ? failed?.tone === "info" : stillGoing(failed), failText = typeof failed === "string" ? failed : failed?.text || "";
  // ...its word the press's own ("Not sent"), or what the card knows instead (`failedMark`: "Not confirmed" - it may have gone; card-design-2)
  const no = failedMark || undone || UNDONE[kind] || notWord(primaryOf(press, lit)?.label);
  // ...his no in the word of the press he took (card-design-2): "Don't send" reads "Not sent", on its button and its stamp; Dismiss "Dismissed"
  const dont = given?.mark === "dismissed" && /^Don.t (\S+)/.exec(String(keptPress.find((v) => v.id === tookOf(keptPress, "dismissed"))?.label || ""));
  // ...and any other no reads its one word, Dismissed - never "Not posted · dismissed" on one card and "Dismissed" on the next
  if (dont) after = { ...after, label: notWord(dont[1]) }; else if (given?.mark === "dismissed") after = { ...after, label: "Dismissed" };
  const shown = fields.filter((f) => !f.hide), body = shown.some((f) => BODY.has(f.type)) || !!children || !!items;
  const q = kind === "questions";
  const subject = q ? null : shown.find((f) => f.key === "subject" && f.type === "line");
  const stubF = q ? [] : shown.filter((f) => f !== subject && stubbed(f, body)), mainF = shown.filter((f) => f !== subject && !stubF.includes(f));
  const head = subject ? <Field f={{ ...subject, label: "" }} onView={onView} title /> : title;
  const kindWord = word || KIND_WORD[kind] || (kind ? kind[0].toUpperCase() + kind.slice(1) : "Card");
  const stamp = stampOf(after, no) || (failText && !info && !over ? { tone: "fail", word: no } : null);
  // ...THE BAR: its presses on the right, the primary last and filled; settled, the pressed button is the result, the time where the rest stood -
  // with the presses he did not take greyed where they stood (the owner, 2026-12-27) - one he moved past took none: an unseen copy holds its height
  const mark = after ? after.mark === "aside" ? { ...after, line: after.label } : markOf(after) : null;
  const took = after && tookOf(keptPress, after.working ? "approved" : after.mark || "approved");
  const bar = bulk ? null : after ? <Box data-tq-after="" {...(after.working ? { "data-tq-after-working": "" } : {})} className="tq-tk-bar">
      {keptPress.length > 0 && !took && <Box className="tq-tk-row" data-tq-kept-row="" aria-hidden="true"><KeptPresses shown asWaited press={keptPress} /></Box>}
      <Box className="tq-tk-row">
        {after.working ? after.accepted && <span className="tq-tk-when tq-tk-said" role="status" style={{ textAlign: "right" }}>✓ Approved</span> : <When a={mark} at={at} />}
        {took && <KeptPresses asWaited press={keptPress} took={took} />}
        <Result a={mark} />
      </Box></Box>
    : over ? <Box data-tq-moves="" data-tq-press-row="" data-tq-read-only="" className="tq-tk-bar"><Box className="tq-tk-row"><KeptPresses shown asWaited press={keptPress} /></Box></Box>
    : !press.length && !tail ? (q ? null : (state === "waiting" || failText) && <Box data-tq-mark-room="" className="tq-tk-bar" aria-hidden="true"><Box className="tq-tk-row" sx={{ visibility: "hidden" }}><span className="tq-tk-result">✓</span></Box></Box>)
    : <Box className="tq-tk-bar"><Box ref={barRef} data-tq-moves="" data-tq-press-row="" {...(live ? {} : { "data-tq-read-only": "" })} className="tq-tk-row" sx={nowrap ? { flexWrap: "nowrap" } : undefined}>
        {/* ...A PRESS THAT FAILED READS "Not sent" WHERE ITS RESULT WOULD STAND (docs/CARD-DESIGN-OWNER.md), the way past it - its presses - beside it,
            the reason whole under the bar */}
        {stamp?.tone === "fail" ? <><Result a={{ mark: "failed", label: no }} />{tail && <Box className="tq-tk-said">{tail}</Box>}</> : tail && <Box className="tq-tk-said">{tail}</Box>}
        {press.map((v) => <Press key={v.id} v={v} original={v.spin && PRESSES.get(String(id))?.find((p) => p.id === v.id)?.label}
          lit={lit} anyLit={anyLit} gone={working && !v.spin && !v.keep} plain={stamp?.tone === "fail" && !v.spin} />)}
      </Box></Box>;
  // ...WHAT FAILED, WHOLE, UNDER THE BAR (the owner, 2026-12-11: "the reason and the way past it right under it"): the presses over it are the way on
  const why2 = failText && !(after && !after.working && stillGoing(failText)) ? <Typography role={info ? "status" : "alert"} className="tq-tk-why" data-tone={info ? "info" : "fail"}
    {...(info ? { "data-tq-row-says": "" } : { "data-tq-review-failed": "" })}><MdLine text={failText} /></Typography> : null;
  const common = { "data-tq-review-card": id, "data-tq-review-kind": kind, ...(CARD_KINDS.has(kind) ? {} : { "data-tq-unlisted-kind": kind }), "data-tq-act-state": state };
  const one = q && shown.filter((f) => f.type === "ask").length === 1;
  if (q) return (
    <Artifact feedback={why2} className={`tq-qc${shown.filter((f) => f.type === "ask").length > 1 ? " tq-qc-many" : ""}${copy ? " tq-copy-host" : ""}`} {...common} {...rest}>
      <Box className="tq-qc-head" data-tq-card-head="" sx={{ pb: 2.5 }}>
        {/* ...its chip says where it stands - "Your call" while it waits, then what came of it: the card's one result mark */}
        <span className="tq-qc-chip" data-tq-qc-chip="" data-result={stamp?.tone || ""} {...(after && !after.working ? { role: "status", "data-tq-pressed": after.mark || "approved" } : {})}>
          {stamp ? stamp.tone === "ok" ? "✓ Answered" : after?.mark === "aside" ? after.label || stamp.word : stamp.word : "Your call"}</span>
        {title != null && <Typography data-tq-review-label="" component="div" className="tq-qc-title">{title}</Typography>}
        {!one && <CardWhy text={note.words} />}
      </Box>
      <Box data-tq-card-body="" style={{ display: "contents" }}>
        {before}
        {mainF.map((f) => <Field key={f.key} f={one && f.type === "ask" ? { ...f, lean: note.words } : f} onView={onView} />)}
        {children}
        <CardSources sources={note.sources} />
      </Box>
      {/* ...a question that waited with nothing to press (the box answers it) settles with its chip alone: a bar now would grow it */}
      {/* ...and one that waited with presses keeps them, greyed, where they stood: its chip is its one result mark */}
      {over && !keptPress.length ? null : over ? <Box className="tq-tk-bar">
        <Box className="tq-tk-row" data-tq-kept-row="" aria-hidden="true"><KeptPresses shown asWaited press={keptPress} /></Box>
        {/* ...its presses gone (card-design-2: no button stands after it), the bar holds when it was answered, as D's question stub said it */}
        <Box data-tq-moves="" data-tq-press-row="" data-tq-read-only="" className="tq-tk-row"><When a={after?.mark === "aside" ? { ...after, line: "" } : after} at={at} /></Box></Box> : bar}{under}
    </Artifact>);
  return (
    // ...ITS HEAD STICKS ON EVERY CARD (the owner, 2026-12-03): nothing in a card scrolls - the chat does, and the head sticks in it
    // ...A TICKET WITH NO FACT TO HOLD ON ITS STUB (a bulk card, a setting) TAKES THE BAND FORM: its kind over its content, never an empty column
    <Artifact feedback={why2} className={`tq-tk${band || bulk || (!stubF.length && !(facts || []).length && !files) ? " tq-tk-band" : ""}${copy ? " tq-copy-host" : ""}`} {...common} {...rest} style={{ ...rest.style, "--tq-head-w": headWidth(fields) }}>
      <Box className="tq-tk-cols">
        <Box className="tq-tk-stub" data-tq-stub="" data-tone={TONE[kind] || "mail"} data-result={stamp?.tone || ""}>
          {/* ...a long kind keeps a second line for its stamp from the first frame: the kind whole, the card one height */}
          <Box className="tq-tk-kind" {...(kindWord.length > LONG_KIND ? { "data-long": "" } : {})}><b data-tq-kind="" title={kindWord}>{kindWord}</b>{stamp && <span className="tq-tk-stamp" data-tq-stamp={stamp.tone} data-result={stamp.tone}>{stamp.word}</span>}</Box>
          {(facts || []).filter((x) => !x.last).map((x) => <Box key={x.label} className="tq-tk-fact" data-tq-fact-of={x.label}><StubLabel>{x.label}</StubLabel>
            {x.node || <span className="tq-tk-val">{x.value}</span>}</Box>)}
          {stubF.map((f) => <Field key={f.key} f={f} onView={onView} stub />)}
          {(facts || []).filter((x) => x.last).map((x) => <Box key={x.label} className="tq-tk-fact" data-tq-fact-of={x.label}><StubLabel>{x.label}</StubLabel>
            {x.node || <span className="tq-tk-val">{x.value}</span>}</Box>)}
          {files && <Box className="tq-tk-fact" data-tq-fact-of="Attached"><StubLabel>Attached</StubLabel>{files}</Box>}
        </Box>
        <Box className={`tq-tk-main${poster ? " tq-tk-post" : ""}`}>
          {(head != null || face) && !poster && <Box data-tq-card-head="" sx={{ display: "flex", alignItems: "center", gap: 1, pb: "8px", minWidth: 0, ...(copy ? { pr: 2.5 } : {}) }}>
            {face && <Box aria-hidden sx={{ width: 34, height: 34, flexShrink: 0, borderRadius: "50%", bgcolor: "var(--tk-post-face)", color: "var(--tk-kind)",
              display: "grid", placeItems: "center", fontWeight: 600, fontSize: 13 }}>{face}</Box>}
            <Box sx={{ minWidth: 0, flex: 1 }}>
              {head != null && <Typography data-tq-review-label="" component="div" className="tq-card-title tq-tk-title" sx={{ overflowWrap: "anywhere" }}>{head}</Typography>}
            </Box>
          </Box>}
          {poster && <CardWhy text={note.words} sx={{ mb: 1.5 }} />}
          {poster && <Box data-tq-card-head="" className="tq-tk-poster" sx={copy ? { pr: 2.5 } : undefined}><i aria-hidden="true">{poster.face}</i>
            <span><b data-tq-review-label="">{poster.name}</b><small data-tq-post-when="">{poster.line}</small></span></Box>}
          {!!copy && <CopyCorner text={() => cardCopyText(fields)} label="Copy its words" />}
          <Box data-tq-card-body="" style={{ display: "contents" }}>
            {!poster && <CardWhy text={note.words} />}
            {!bulk && <CardAbout a={about} />}
            {before}
            {mainF.map((f) => <Field key={f.key} f={f} onView={onView} />)}
            {items && <Items items={items} />}
            {children}
            <CardSources sources={note.sources} />
          </Box>
        </Box>
      </Box>
      {bar}
      {under && <Box className="tq-tk-under">{under}</Box>}
    </Artifact>
  );
}
// ...the bar once settled: where the other buttons stood, when it went and where (its link), or why it was set aside
// ...its time where it has one ("to Ray · Dec 12, 10:42 AM" says Dec 12, 10:42 AM: who it went to is on the stub), the whole line in its title
const timeIn = (line) => { const t = String(line || "").split(" · ").pop(); return /\d/.test(t) && /(AM|PM|:\d\d|\d{4}|ago|today|yesterday)/i.test(t) ? t : ""; };
// ...WHERE IT CAN BE SEEN, IN ONE FORM ON EVERY CARD (card-design-2; the judge, 2026-12-13: "See it on LinkedIn" on one card, a raw URL on the next):
// its words where the card gave words, else "See it on" its site - the address whole in its title, never drawn as the link's words
export const linkWords = (l) => { const t = String(l?.text || ""); if (t && !/^\S+\.\S+\/\S*$/.test(t.replace(/^https?:\/\//, ""))) return t;
  try { return `See it on ${new URL(l.href).hostname.replace(/^www\./, "")}`; } catch { return "See it"; } };
// `at`: when it was pressed, where its line names no time (an act, a proposal) - the time is what stands where the other buttons stood
export const When = ({ a, at = "" }) => { const t = timeIn(a?.line) || (a?.mark !== "aside" && at ? fmtDateTime(at) : ""), line = [t, a?.rest].filter(Boolean).join(" · ") || (a?.mark === "aside" || a?.mark === "handed" ? a?.line : "");
  return !(line || a?.link) ? <span className="tq-tk-when tq-tk-said" /> : <Typography role="status" data-tq-sent-line="" component="span" className="tq-tk-when tq-tk-said" title={a.line || undefined} sx={{ textAlign: "right" }}>
  {line}{a.link && <>{line ? " · " : ""}<a href={safeHref(a.link.href)} target="_blank" rel="noopener noreferrer" title={a.link.href}>{linkWords(a.link)}<OpenInNewIcon sx={{ fontSize: 12, ml: 0.25, verticalAlign: "-1px" }} /></a></>}</Typography>; };
// Only the small label ticks. Keep elapsed time out of the accessible name.
export function BusyLabel({ children }) {
  const [seconds, setSeconds] = useState(0);
  useEffect(() => {
    const start = Date.now();
    const clock = setInterval(() => setSeconds(Math.round((Date.now() - start) / 1000)), 1000);
    return () => clearInterval(clock);
  }, []);
  return <span className="tq-busy-label">{children}{seconds >= 2 &&
    <span aria-hidden="true" className="tq-busy-time"> · {seconds}s</span>}</span>;
}

// ...and the pressed button itself, now its result: the same box, its word ("✓ Sent"), shimmering while it goes
export const Result = ({ a }) => { const tone = a.working ? "working" : a.mark === "failed" ? "fail" : NO.has(a.mark) ? "no" : "ok";
  // ...a no is its plain word ("Dismissed", "Not sent"); a thing that went its tick and word ("✓ Sent")
  const words = a.mark === "aside" ? "Set aside" : String(a.label || (tone === "ok" ? "✓ Done" : tone === "fail" ? "Not done" : "Dismissed")).replace(/^✗\s*/, "");
  return <Box component="span" role={a.executing ? "progressbar" : "status"} {...busyButton(a.working, words)} className="tq-tk-result" data-result={tone} data-tq-pressed={a.working ? "working" : a.mark || "approved"} title={a.mark === "aside" ? a.label : words}>
    {a.working ? <BusyLabel>{words}</BusyLabel> : words}</Box>; };
// ...THE SAME TICKET FOR A CARD THAT DRAWS ITS OWN INSIDE (a held step, a pressed card kept in its turn, a landing, a file): its kind and stamp,
// its facts (label over value), its title and content, its bar - the classes ReviewCard draws with (ticket.css)
export const Ticket = ({ word, tone = "mail", stamp = null, facts = [], title = null, bar = null, why = null, band = false, className = "", children, ...rest }) => (
  <Artifact feedback={why} className={`tq-tk${band || !facts.filter(Boolean).length ? " tq-tk-band" : ""}${className ? ` ${className}` : ""}`} {...rest}>
    <Box className="tq-tk-cols">
      <Box className="tq-tk-stub" data-tq-stub="" data-tone={tone} data-result={stamp?.tone || ""}>
        <Box className="tq-tk-kind"><b data-tq-kind="">{word}</b>{stamp && <span className="tq-tk-stamp" data-tq-stamp={stamp.tone} data-result={stamp.tone}>{stamp.word}</span>}</Box>
        {facts.filter(Boolean).map((x) => <Box key={x.label} className="tq-tk-fact" data-tq-fact-of={x.label}><StubLabel>{x.label}</StubLabel>
          {x.node || <span className="tq-tk-val" title={x.title}>{x.value}</span>}</Box>)}
      </Box>
      <Box className="tq-tk-main">
        {title != null && <Box data-tq-card-head="" sx={{ pb: "8px", minWidth: 0 }}><Typography component="div" className="tq-card-title tq-tk-title" sx={{ overflowWrap: "anywhere" }}>{title}</Typography></Box>}
        <Box data-tq-card-body="" style={{ display: "contents" }}>{children}</Box>
      </Box>
    </Box>
    {bar}
  </Artifact>);
// ...a settled card's stamp, by the mark its press took ("approved", "dismissed", "failed", "aside") - its own word where it has one
export const stampFor = (mark, word = "") => !mark ? null : mark === "failed" ? { tone: "fail", word: word || "Not done" } : NO.has(mark) || mark === "moved"
  ? { tone: "no", word: mark === "aside" || mark === "moved" ? "Set aside" : mark === "handed" ? "Handed over" : "Dismissed" } : { tone: "ok", word: word || "Done" };

// Every tabbed batch shares one header. Panels stay mounted side by side
// so switching between them preserves edits.
const scrollerOf = (el) => { for (let p = el?.parentElement; p; p = p.parentElement) if (/auto|scroll/.test(getComputedStyle(p).overflowY)) return p; return null; };
const SLIDE = 280, GAP = 24;
const useLayout = typeof window === "undefined" ? useEffect : useLayoutEffect;
// ...a tab's card says its press settled the moment the press answers (cardLine.withSettled) - read by the line it stands in, never by a lone card
export const LineSettled = React.createContext(null);
export function CardLine({ tabs: rows, children }) {
  const panes = React.Children.toArray(children), [settled, setSettled] = useState({});
  const tabs = withSettled(rows, settled), settle = React.useCallback((k, o) => setSettled((s) => ({ ...s, [String(k)]: o || {} })), []);
  const [shown, setShown] = useState(() => shownTab(tabs));
  const at = lineAt(tabs, shown);
  // ...as tall as the tab shown (ticket.css), the row he used held where it was as another comes in (cardLine.lineShift)
  const strip = useRef(null), kept = useRef(null);
  const usedRow = (moved) => { const f = strip.current?.parentElement;
    return moved ? f?.querySelector("[data-tq-line-pane]:not([inert]) .tq-tk-bar") : strip.current; };
  const show = (key, moved = false) => {
    const v = scrollerOf(strip.current), r = v && usedRow(moved)?.getBoundingClientRect(), b = v?.getBoundingClientRect();
    // ...scrolled away from it, he is reading something else: the chat holds that
    kept.current = r && r.bottom > b.top && r.top < b.bottom ? { v, moved, top: r.top } : null;
    setShown(shownTab(tabs, key));
  };
  useLayout(() => {
    const root = strip.current;
    root?.parentElement?.querySelectorAll('[role="tabpanel"][aria-hidden="true"] video').forEach((video) => video.pause());
    const tab = root?.querySelector('[role="tab"][aria-selected="true"]');
    if (!tab) return;
    const rail = tab.parentElement, a = rail.getBoundingClientRect(), b = tab.getBoundingClientRect();
    if (b.left < a.left || b.right > a.right) rail.scrollLeft += b.left - a.left;
    if (rail.contains(document.activeElement)) tab.focus({ preventScroll: true });
    const k = kept.current, row = k && usedRow(k.moved); kept.current = null;
    if (!row) return;
    const by = lineShift({ before: k.top, after: row.getBoundingClientRect().top, card: root.parentElement.getBoundingClientRect().top, view: k.v.getBoundingClientRect().top });
    if (Math.abs(by) > 1) k.v.scrollTo({ top: k.v.scrollTop + by, behavior: "instant" });
    k.v.dispatchEvent(new Event(VIEW_PLACED));
  }, [at]);
  const go = (i) => { if (tabs[i] && i !== at) show(tabs[i].key); };
  // ...and once his press settles the tab shown, on to the next that waits (cardLine.moveOn) - his own look at another tab meanwhile wins
  const was = useRef(tabs), moving = useRef(null), marks = tabs.map((t) => `${t.key}:${t.done ? 1 : 0}`).join(",");
  useEffect(() => {
    const k = moveOn(was.current, tabs, tabs[at]?.key), from = tabs[at]?.key; was.current = tabs;
    if (k) { clearTimeout(moving.current); moving.current = setTimeout(() => { if (shownTab(tabs) !== from) return;
      show(k, true); }, MOVE_AFTER); }
  }, [marks]);   // eslint-disable-line react-hooks/exhaustive-deps
  useEffect(() => () => clearTimeout(moving.current), []);
  const keys = (e) => { const d = e.key === "ArrowRight" ? 1 : e.key === "ArrowLeft" ? -1 : 0; if (d) { e.preventDefault(); go(lineStep(tabs, at, d)); } };
  const ease = { transition: `transform ${SLIDE}ms cubic-bezier(.2,.7,.2,1)`, "@media (prefers-reduced-motion: reduce)": { transition: "none" } };
  return (
    // ...ONE TICKET A TAB (docs/card-design-d): the tab row over them, each tab's body the ticket it is, edge to edge in the one frame
    <Artifact data-tq-card-line={tabs.length} data-tq-line-at={tabs[at]?.key || ""} className="tq-tk-set">
      <Box ref={strip} data-tq-line-head="" role="tablist" aria-label="Review cards" onKeyDown={keys}>
        {tabs.map((t, i) => <Box key={t.key} component="button" type="button" role="tab" aria-selected={i === at}
          tabIndex={i === at ? 0 : -1} data-tq-line-tab={t.key}
          data-tq-tab-state={t.failed ? "failed" : t.no ? "not-done" : t.done ? "done" : "waiting"} onClick={() => go(i)}
          title={t.failed ? t.name + " - it failed" : t.no ? t.name + " - not done" : t.name}
          sx={FOCUS_RING}>
          {t.failed ? "! " : t.no ? "✗ " : t.done ? "✓ " : ""}{t.name === "X" ? "X (Twitter)" : t.name}</Box>)}
      </Box>
      {/* ...each item lies flat in the one frame: no edge, no padding of its own (appTheme.css: a card inside a card). ITS CLIP NEVER SCROLLS
          (walk 28 K3): `hidden` still scrolls for a focus or a scrollIntoView, and a short tab shown in a line with a taller one stood cut off at its
          top with a blank under it - `clip` is the same clip that nothing can scroll, the transform alone moving the panes */}
      <Box data-tq-line-clip="" sx={{ overflow: "clip", "& .tq-turn-frame.tq-turn-frame": { border: 0, borderRadius: 0, m: 0, p: 0, maxWidth: "100%" } }}>
        <Box sx={{ display: "flex", alignItems: "flex-start", gap: `${GAP}px`, transform: `translateX(calc(${-at} * (100% + ${GAP}px)))`, ...ease }}>
          {panes.map((p, i) => <Box key={tabs[i]?.key ?? i} role="tabpanel" data-tq-line-pane={tabs[i]?.key ?? i}
            {...(i === at ? {} : { inert: "", "aria-hidden": "true" })} sx={{ flex: "0 0 100%", minWidth: 0 }}><LineSettled.Provider value={settle}>{p}</LineSettled.Provider></Box>)}
        </Box>
      </Box>
    </Artifact>
  );
}

// ...one button of the press row: the lit one filled (the Advisor's pick, where it stands), else the press named by what it does - ON EVERY
// CARD, AT EVERY WIDTH (the card gallery, 2026-11-25: Comment and Approve stood outlined where the task's bar "carried the pick" - a bar that
// draws no card's press, and on a phone is not there); a folded one stays mounted, unseen, its width the one the fold measured
// `plain`: a press that failed - its pressed button reads "Not sent" in the primary's place, the presses beside it outlined, the way past it
function Press({ v, original, lit, anyLit, gone = false, plain = false }) {
  const filled = !plain && (v.id === lit || (!anyLit && v.tone === "p"));
  if (v.spin) return <Button size="small" disableElevation variant="contained" disabled data-tq-press={String(v.id).split(":").pop()} title={v.title || undefined}
    {...(v.attrs || {})} {...busyButton(true, v.label)}>
    <BusyLabel>{/…$/.test(v.label) ? v.label[0].toUpperCase() + v.label.slice(1) : "Working…"}</BusyLabel></Button>;
  // ...A NO IS QUIET (docs/CARD-DESIGN.md rule 4: red says a failure, never a choice): Dismiss and every no are one text button in the card's
  // secondary ink, darker under the pointer - the one filled press is what the eye finds first
  const quiet = plain || (!filled && (v.tone === "q" || v.tone === "x"));
  return <Button size="small" disableElevation variant={filled ? "contained" : quiet ? "text" : "outlined"} color={quiet ? "inherit" : "primary"}
    sx={quiet ? { color: DIM, "&:hover": { color: INK, bgcolor: "var(--tq-inset, #eef2f5)" } } : undefined}
    data-tq-press={String(v.id).split(":").pop()} disabled={!!v.disabled || gone} onClick={v.run} title={v.title || undefined} style={v.hidden ? { display: "none" } : gone ? { visibility: "hidden" } : undefined} {...(gone ? { "aria-hidden": "true", tabIndex: -1 } : {})}
    {...(v.attrs || {})}>{v.label}</Button>;
}

// ...what the press did, where its buttons stood: the press it took, drawn pressed, and where it went - one mark for every card (PressedButton)
// ...A MARK IS ITS WORD (docs/CARD-DESIGN.md rule 9): a result said as a sentence ("✓ Sent - not yet seen on the site; the agent is checking it
// went") is its word in the mark and the rest on the line beside it, in the secondary ink - a sentence in the green mark read as a banner, cut
// off at the card's edge (the design judge, 2026-12-12)
const markOf = (a) => { const l = String(a.label || ""), i = l.indexOf(" - ");
  return i > 0 && i <= 24 && !a.working ? { ...a, label: l.slice(0, i), rest: l.slice(i + 3), line: [l.slice(i + 3), a.line].filter(Boolean).join(" · ") } : a; };
// ...a line of words is his to change while it waits, where it stands - the same type, no box around it, so nothing moves when it turns
// editable (the owner, 2026-11-23: "all cards should be that way if there is text")
const INLINE = { font: "inherit", fontSize: "inherit", fontWeight: "inherit", lineHeight: "inherit", color: "inherit", border: 0, background: "transparent", padding: 0,
  outline: 0, borderRadius: "4px", minWidth: "4ch", "&:focus-visible": { outline: `2px solid ${ACCENT}`, outlineOffset: 1 } };
// ...AND A LINE OF HIS TO CHANGE WRAPS (the card gallery, 2026-11-25: at phone width a Reddit title and a subject showed only their start - an
// <input> cannot wrap): one row that grows with its words, still one line - Enter and a pasted line break are kept out of it
const OneLine = ({ f, sx, ...rest }) => (
  <Box component="textarea" rows={1} aria-label={f.label} value={String(f.value ?? "")} onChange={(e) => f.onChange(e.target.value.replace(/\s*\n\s*/g, " "))}
    onKeyDown={(e) => { if (e.key === "Enter") e.preventDefault(); }} sx={{ ...INLINE, display: "block", resize: "none", overflow: "hidden", fieldSizing: "content", ...sx }} {...rest} />);
const Row = ({ f, children }) => (
  <Box data-tq-field-row={f.key} sx={{ display: "flex", alignItems: "baseline", gap: 0.8, mb: 0.75, minWidth: 0, flexWrap: "wrap" }}>
    {f.label && <Typography className="tq-head-col" sx={{ ...LABEL, flexShrink: 0 }}>{f.label}</Typography>}{children}</Box>
);
// Dropping the select arrow moves the attachment beside it when a post locks.
const Choice = ({ f }) => f.editable || (f.keepSelect && f.choices?.some((c) => String(c.value) === String(f.value)))
  ? <Box component="select" disabled={!f.editable} data-tq-act-choice={f.key} aria-label={f.label} value={String(f.value)} onChange={(e) => f.onChange(e.target.value)}
      sx={{ ...INLINE, fontSize: 12, color: INK, cursor: f.editable ? "pointer" : "default", fieldSizing: "content" }}>
      {(f.choices || []).map((c) => <option key={String(c.value)} value={String(c.value)}>{c.label}</option>)}</Box>
  : <span data-tq-act-choice={f.key}>{(f.choices || []).find((c) => String(c.value) === String(f.value))?.label || String(f.value ?? "")}</span>;

// ...THE PRESS THAT OPENS A FOLDED FIELD WHOLE, AND FOLDS IT AGAIN (codeBox.FOLD) - one for every kind of field
export function FoldPress({ open, set, log = false, label }) {
  return <Box component="button" type="button" data-tq-fold-press="" aria-expanded={open}
    {...(log ? { "data-tq-run-log": "", "data-tq-opens-under": "" } : {})}
    {...(label ? { "data-tq-show-command": "" } : {})}
    onClick={(event) => { event.stopPropagation(); set(!open); }}
    sx={{ ...FOCUS_RING, display: "flex", alignItems: "center", gap: 0.75, width: "fit-content", minHeight: 26,
      mt: log ? 0 : 0.75, ml: -0.75, px: 0.75, py: 0, border: 0, borderRadius: 1, background: "transparent", fontFamily: "inherit",
      fontSize: 12, color: "var(--tq-link, #55697a)", cursor: "pointer", fontWeight: 600, "&:hover": { bgcolor: "var(--tq-inset, #f6f4f1)" } }}>
    <svg width="12" height="12" viewBox="0 0 12 12" aria-hidden="true" fill="none" stroke="currentColor" strokeWidth="1.6">
      <path d={open ? "M2 8l4-4 4 4" : "M2 4l4 4 4-4"} />
    </svg>
    {label || (log ? (open ? "Live tail" : "Whole log") : (open ? "Show less" : "Show all"))}
  </Box>;
}
// ...NEW WORDS FOR OLD (the owner, 2026-11-24: "to edit text it should show the edited text?"; 2026-12-11, of the word diff it was: "It's hard to show
// exactly what changed. You made it like a diff, but that's only for code..."): a routine's instructions, a report's question, a skill page - the
// new text whole in the one box he types in, each sentence it changes or adds quietly tinted (textDiff.sentenceChange); under it one plain line of
// what changed and how long it is, and "Show before": the old words whole, read only, their removed and rewritten sentences tinted the same -
// opened under the line, so nothing above it moves. A query or a script keeps its line diff: the same, in lines. `was`: the words before (null: none)
// ...a long one folds by the one rule (codeBox.FOLD), its tints on the lines shown, a click opening the box whole
const CODE_KEY = /(^|\.)(query|script)$/;
function Change({ f }) {
  const [before, setBefore] = useState(false), [whole, setWhole] = useState(false), code = !!f.code || CODE_KEY.test(String(f.key || ""));
  const c = useMemo(() => sentenceChange(f.was, f.value, code ? "line" : "sentence"), [f.was, f.value, code]), had = String(f.was ?? "").trim() !== "";
  const marks = f.was != null ? tints(c.now) : [], fold = folds(f.value) && !whole;
  return <Box data-tq-change={f.key} sx={{ mb: 0.75 }}>
    {f.label && <Typography data-tq-change-label="" sx={{ ...LABEL, mb: 0.375 }}>{f.label}</Typography>}
    {fold ? <Box data-tq-change-text="" data-tq-folded="" {...(f.editable ? { role: "textbox", tabIndex: 0, "aria-label": f.label, ...pressable(() => setWhole(true)) } : {})}
        sx={{ ...FOCUS_RING, ...FOLDED, ...(code ? CODE_WRAP : {}), fontSize: 13, lineHeight: 1.5, color: INK, whiteSpace: "pre-wrap", overflowWrap: "anywhere", cursor: f.editable ? "text" : "default",
          border: `1px solid ${BORDER}`, borderRadius: "4px", px: 1.75, py: 1.0625, "& mark": { color: "inherit", bgcolor: TINT, borderRadius: "2px" } }}>{tinted(String(f.value ?? ""), c.now)}</Box>
      : <DraftField value={f.value} onChange={(e) => f.onChange?.(e.target.value)} marks={marks} code={code} whole autoFocus={whole}
          inputProps={{ readOnly: !f.editable, "aria-label": f.label, "data-tq-change-box": f.key, style: { fontSize: 13, lineHeight: 1.5, ...(code ? CODE_WRAP : {}) } }} />}
    {folds(f.value) && <FoldPress open={whole} set={setWhole} />}
    {f.was != null && <Box data-tq-change-said="" sx={{ display: "flex", alignItems: "baseline", columnGap: 0.75, flexWrap: "wrap", mt: 0.5, fontSize: 11.5, color: FAINT }}>
      <span data-tq-change-count="">{changeSaid(c)}</span>
      <span aria-hidden="true">·</span>
      <Box component="span" data-tq-change-length="" sx={{ fontVariantNumeric: "tabular-nums" }}>{lengthSaid(f.was, f.value)}</Box>
      {had && <Typography component="span" {...pressable(() => setBefore((o) => !o))} data-tq-change-before="" aria-expanded={before} sx={{ ...FOCUS_RING, ml: "auto",
        fontSize: 11.5, color: "var(--tq-link, #55697a)", cursor: "pointer", fontWeight: 600, "&:hover": { textDecoration: "underline" } }}>
        {before ? "Hide before" : "Show before"}</Typography>}</Box>}
    {before && <Box data-tq-change-was="" role="region" aria-label={`${f.label || "The words"} before`} sx={{ mt: 0.5, px: 1.75, py: 1.0625, borderRadius: "4px",
      bgcolor: "var(--tq-inset, #f6f4f1)", fontSize: 13, lineHeight: 1.5, color: DIM, whiteSpace: "pre-wrap", overflowWrap: "anywhere", ...(code ? CODE_WRAP : {}),
      "& mark": { color: "inherit", bgcolor: TINT, borderRadius: "2px" } }}>{tinted(String(f.was), c.was)}</Box>}
  </Box>;
}
const tinted = (text, xs) => {
  const out = []; let at = 0;
  tints(xs).forEach(([a, b], i) => { out.push(text.slice(at, a), <mark key={i} data-tq-tint="">{text.slice(a, b)}</mark>); at = b; });
  return [...out, text.slice(at)];
};

// ...CHOICES ARE VISIBLE, A BUTTON EACH, ON EVERY CARD THAT HAS THEM (the owner, 2026-11-29: "show them as visible choices the same as any card
// where there are choices"): a question's choices and a card's versions alike - the one picked filled. ONE A ROW, NUMBERED (the owner,
// 2026-11-30: "you should layout options 1. 2. 3 in row after row instead of haphazardly"): full width, each starting at the same edge.
// `attr`: the data attribute each carries
// ...EACH CHOICE A ROW TO PRESS (docs/CARD-DESIGN.md rule 6): the card's ink on its surface, a hairline round it, 36px tall - under the pointer
// its edge the accent. Picked, the accent fills it. SETTLED, every row greyed where it stood and the one he took still read: the ink on the
// inset, its ✓ in the done green - greyed alike, nobody could tell what he had answered (the card gallery, 2026-12-11)
// ...EACH CHOICE A 56px ROW (C, Bold; docs/card-design-d): the card's ground under it, the one picked filled dark with its ✓, the others stepping
// back once it is settled - every row where it stood (the owner, 2026-12-04: "keep the options that were there just gray them out"). ticket.css .tq-pick
export const Picks = ({ label, choices, value, onPick, disabled = false, attr }) => (
  <Box component="ol" role="group" aria-label={label} data-tq-picks-rows="" sx={{ listStyle: "none", m: 0, p: 0, display: "flex", flexDirection: "column", gap: 1.25 }}>
    {choices.map((c) => { const on = c.on ?? value === c.value;
      return <Box component="li" key={String(c.value)} sx={{ m: 0 }}>
        <Button disableElevation disableRipple fullWidth variant="text" className="tq-pick" aria-pressed={on} disabled={disabled} {...{ [attr]: String(c.value) }}
          onClick={() => onPick(c.value)} sx={FOCUS_RING}>
          <Box component="span" sx={{ minWidth: 0, overflowWrap: "anywhere" }}>{c.label}</Box>
          {on && <Box component="span" data-tq-pick-took="" aria-label="picked">✓</Box>}</Button></Box>; })}
  </Box>);

// ...ONE OF THE AGENT'S QUESTIONS (questionsCard.js): the question, and a pick where it gave choices - pressed again it is let go. One with no
// choices is the question alone: his answer is his line in the chat's box (the owner, 2026-11-29). Once pressed, what he answered, where it
// stood; answered by his line, a ✓ beside the question - his words are that line, never drawn twice. NO BOX OF ITS OWN (the owner, 2026-12-14:
// "just remove it, it's confusing, we have box on bottom anyway"): his own words are his line in the chat's box
export const Ask = ({ f }) => {
  const choices = (f.choices || []).map((c) => ({ value: c, label: c, on: f.value === c }));
  return <Box data-tq-ask={f.key} sx={{ mb: 1.25 }}>
    <Typography component="div" data-tq-ask-question="" sx={{ fontSize: 13, fontWeight: 600, color: INK, lineHeight: 1.4, mb: 0.5, overflowWrap: "anywhere" }}>
      <CardText text={f.label} />
      {/* ...UNANSWERED, SAID ON ITS QUESTION'S LINE, never a row of its own (the card gallery's size check, 2026-12-12: while a pick was pressed the
          card read its answer back a beat later, and "No answer" stood as a row for that beat - the card grew 22 px and shrank again) - its room
          there, unseen, from the first draw: a question that filled its line wrapped as the note came, and grew the card (2026-12-27) */}
      {((none) => <Typography component="span" {...(none ? { "data-tq-ask-answer": "" } : { "aria-hidden": "true" })} sx={{ fontSize: 12, fontWeight: 400, color: FAINT, ml: 1, whiteSpace: "nowrap", ...(none ? {} : { visibility: "hidden" }) }}>No answer</Typography>)(!f.editable && !f.said && !f.value)}</Typography>
    {/* ...THE AGENT'S LEAN UNDER ITS ONE QUESTION (C, Bold): what it found, what it would pick - quieter than the question */}
    {f.lean && <Typography component="div" data-tq-card-why="" data-tq-ask-lean="" sx={{ mt: -0.75, mb: 2, overflowWrap: "anywhere" }}><CardText text={f.lean} /></Typography>}
    {/* ...SETTLED, EVERY CHOICE IT HAD, WHERE IT STOOD (the owner, 2026-12-04: "keep the options that were there just gray them out"): greyed,
        the one he picked marked; a question with no choices, his answer */}
    {!f.editable ? <>
      {choices.length > 0 && <Box data-tq-ask-kept="" aria-disabled="true"><Picks label={f.label} choices={choices} value={f.value} attr="data-tq-ask-choice" disabled onPick={() => {}} /></Box>}
      {!f.said && !choices.length && f.value && <Typography component="div" data-tq-ask-answer="" sx={{ fontSize: 13, lineHeight: 1.5, color: INK, whiteSpace: "pre-wrap", overflowWrap: "anywhere" }}>
        <CardText text={f.value} /></Typography>}
      {f.file && <AttachDoor on={false} />}</>
      : <>{choices.length > 0 && <Picks label={f.label} choices={choices} value={f.value} attr="data-tq-ask-choice"
          onPick={(c) => f.onChange(f.value === c ? "" : c)} />}
        {f.file && <AttachDoor on />}</>}
  </Box>;
};
// ...A QUESTION ANSWERED WITH A FILE (its `file`; a real-data replay, 2026-12-09: asked for a file with no choices, nothing on the card took one):
// the chat box's own paperclip a press away on the card - his file and his line are the answer - greyed in its place once it is settled
const AttachDoor = ({ on }) => <Typography {...(on ? pressable(() => window.dispatchEvent(new Event(BOX_ATTACH))) : { "aria-disabled": "true" })} data-tq-ask-attach=""
  sx={{ ...FOCUS_RING, display: "inline-block", fontSize: 11.5, fontWeight: 600, color: on ? "var(--tq-link, #55697a)" : FAINT, cursor: on ? "pointer" : "default",
    ...(on ? { "&:hover": { textDecoration: "underline" } } : {}) }}>Attach the file</Typography>;

// ...WHAT IT WILL BE ONCE PRESSED, FIELD BY FIELD (the owner, 2026-11-26: he approved a routine's new instructions over a goal that still said
// "for manual posting" and a browser still on - the card showed neither): each key field as the press leaves it, one that changes lit with
// what it was said quietly beside it, one that stays said plainly - so a stale one is there to see
const Facts = ({ f }) => { const [whole, setWhole] = useState(false), long = f.rows.some((x) => folds(x.now) || folds(x.was));
  return <Box data-tq-facts={f.key} sx={{ mb: 1 }}>
    {f.label && <Typography sx={{ ...LABEL, mb: 0.375 }}>{f.label}</Typography>}
    <Box component="dl" sx={{ m: 0, display: "grid", gridTemplateColumns: "max-content minmax(0, 1fr)", columnGap: 1.5, rowGap: 0.25, fontSize: 13, lineHeight: 1.5 }}>
      {f.rows.map((x) => <React.Fragment key={x.label}>
        <Box component="dt" sx={{ color: DIM }}>{x.label}</Box>
        <Box component="dd" data-tq-fact={x.label} {...(x.was != null ? { "data-tq-fact-changed": "" } : {})} sx={{ m: 0, color: INK, overflowWrap: "anywhere",
          whiteSpace: "pre-wrap", ...(long && !whole ? FOLDED : {}) }}>
          {x.now}{x.was != null && <Box component="span" data-tq-fact-was="" sx={{ color: FAINT }}>{` · was ${x.was}`}</Box>}</Box>
      </React.Fragment>)}
    </Box>
    {long && <FoldPress open={whole} set={setWhole} />}
  </Box>; };

// Reserve the feed portrait size before loading. The chat supplies the usable
// height, so a short pane can still show the whole frame and playback controls.
export const CARD_MEDIA = { display: "block", width: "100%", height: "auto", aspectRatio: "4 / 5",
  maxHeight: "var(--tq-post-height, 75dvh)", objectFit: "contain", mt: 1, mb: 0.5,
  borderRadius: "8px", bgcolor: "var(--tq-inset, #eef2f5)" };
function ReviewVideo({ f }) {
  const player = useRef(null), [size, setSize] = useState(null), [near, setNear] = useState(false), src = attUrl(f.file);
  // ...its first bytes are asked for once it is near the screen: every clip of a long chat was, as it opened
  useEffect(() => whenSeen(player.current, () => setNear(true), AHEAD), []);
  const expand = async () => {
    const v = player.current;
    try {
      if (v.requestFullscreen) await v.requestFullscreen();
      else if (v.webkitEnterFullscreen) v.webkitEnterFullscreen();
      else window.open(src, "_blank", "noopener");
    } catch { window.open(src, "_blank", "noopener"); }
  };
  return <Box sx={{ mt: 1, mb: .5 }}>
    <Box sx={{ display: "flex", alignItems: "center", justifyContent: "space-between", color: DIM, fontSize: 12, mb: .5 }}>
      <span>{size ? size.w + " × " + size.h + (size.h > size.w ? " · Portrait" : size.w > size.h ? " · Landscape" : " · Square") : "Video"}</span>
      <Button size="small" data-tq-video-expand="" disabled={f.over === true} onClick={expand} startIcon={<OpenInNewIcon />}>Full screen</Button>
    </Box>
    <Box component="video" ref={player} controls playsInline preload={near ? "metadata" : "none"} data-tq-act-video={f.value}
      src={src} aria-label={f.alt || f.file?.name || "The post's video"}
      onLoadedMetadata={({ currentTarget: v }) => setSize({ w: v.videoWidth, h: v.videoHeight })}
      sx={{ ...CARD_MEDIA, mt: 0, mb: 0, background: "var(--tq-media-bg, #000)", "&:fullscreen": { aspectRatio: "auto", maxHeight: "none", height: "100%", borderRadius: 0 } }} />
  </Box>;
}
function StubField({ f }) {
  const [open, setOpen] = useState(false);
  if (f.type === "to") return <ToRow stacked editors={f.editors} to={f.value} disabled={!f.editable} needs={!!f.needs} who={f.who || ""} onSave={f.onSave} trail={f.trail} />;
  if (f.type === "people") return <CcRow stacked editors={f.editors} cc={f.value} setCc={f.onChange} channel="email" label={f.label === "BCC" ? "Bcc" : f.label} autoOpen={!!f.autoOpen} onClose={f.onClose} disabled={!f.editable} />;
  const shut = f.type === "read" && folds(f.value) && !open;
  return <Box className="tq-tk-fact" data-tq-field-row={f.key}><StubLabel>{f.label}</StubLabel>
    {f.type === "choice" ? <Choice f={f} />
      : f.type === "line" && f.editable ? <OneLine f={f} data-tq-act-line={f.key} placeholder={f.placeholder || (f.optional ? "none" : f.label)}
        sx={{ ...FOCUS_RING, borderBottom: "1px dashed var(--tk-mail-edge)", color: "var(--tk-ink)", py: 0.25, "&:focus": { borderBottomColor: "var(--tq-link, #55697a)" } }} />
      : <Box component="span" className="tq-tk-val" {...(f.type === "line" ? { "data-tq-act-line-read": f.key } : { "data-tq-field": f.key })} {...(shut ? { "data-tq-folded": "" } : {})}
        sx={{ ...(f.over ? { color: DIM } : {}), ...(shut ? FOLDED : {}) }}>{String(f.value ?? "") || <Box component="span" sx={{ fontWeight: 400, color: FAINT }}>{f.placeholder || (f.optional ? "none" : "\u200b")}</Box>}</Box>}
    {f.note && <span className="tq-tk-note">{f.note}</span>}
    {f.type === "read" && folds(f.value) && <FoldPress open={open} set={setOpen} />}</Box>;
}
// WHAT RUNS IS WHAT THE CARD SHOWS (locked rules 2 and 11): a query, a script or a command stands as its own source - his to change in the box
// it always was, whole up to the one bound every card keeps (codeBox.FOLD). The formatted reading (prettyCode: its white space only) is a view he
// asks for, read-only, of the source as it stands with his edits - never the card's first face, and never what a press sends
export function CodePreview({ f, children }) {
  const [laid, setLaid] = useState(null), [pretty, setPretty] = useState(false), src = String(f.value ?? "");
  if (!canPretty(src, f.language)) return children;
  // ...THE FORMATTERS COME AT HIS PRESS (prettyCode.js, a chunk of its own: a third of a megabyte no task needs to open), and lay out the source
  // as it stands at that press; a press that finds nothing to lay out, or could not fetch them, says so on the button
  const mine = laid?.of === src ? laid : null, shown = pretty && !!mine?.as && mine.as !== src;
  const press = async () => {
    if (shown) return setPretty(false);
    try { const { prettyCode } = await import("./prettyCode.js"); setLaid({ of: src, as: prettyCode(src, f.language) }); setPretty(true); }
    catch { setLaid({ of: src, failed: true }); }
  };
  return <>{shown ? <CopyBlock text={mine.as}><Box component="pre" data-tq-act-text="" data-tq-code="" data-tq-code-pretty="" tabIndex={0} style={CODE_WRAP}
      sx={{ m: 0, px: 1.5, py: 1, bgcolor: "var(--tq-inset, #f6f4f1)", borderRadius: 1.5, fontSize: 13, lineHeight: 1.55, color: f.over ? DIM : INK, tabSize: 4 }}>{mine.as}</Box></CopyBlock> : children}
    <Button size="small" data-tq-opens-under="" data-tq-code-format="" aria-pressed={shown} disabled={f.over === true || mine?.as === src} onClick={press}
      sx={{ alignSelf: "flex-start", ml: "-5px" }}>
      {shown ? "Original" : mine?.failed ? "Formatter did not load - try again" : mine?.as === src ? "No other layout" : "Formatted"}</Button></>;
}

function Field({ f, onView, stub = false, title = false, plain = false }) {
  const [rawDraft, setRawDraft] = useState(null);          // ...the height it had as its signature was opened as text: held, so Send does not move from under his press
  const [open, setOpen] = useState(false);
  if (stub) return <StubField f={f} />;
  // ...a ticket's subject is its title: the display face, his to change in place (docs/card-design-d)
  // ...its first line on the card's top line, as a title that is not his to change (the owner, 2026-12-14): its rule's room under it only
  if (title) return f.editable ? <OneLine f={{ ...f, label: "Subject" }} data-tq-act-line={f.key} data-tq-subject="" placeholder={f.placeholder || "(no subject)"} sx={{ ...FOCUS_RING, width: "100%", pb: 0.25 }} />
    : <Box data-tq-act-line-read={f.key} sx={{ display: "block", pb: 0.25, borderBottom: "1px solid transparent", ...(f.over ? { color: DIM } : {}) }}>{String(f.value ?? "") || <Box component="span" sx={{ color: FAINT }}>{f.placeholder || "(no subject)"}</Box>}</Box>;
  if (f.type === "change") return <Change f={f} />;
  if (f.type === "ask") return <Ask f={f} />;
  if (f.type === "picks") return <Box data-tq-picks={f.key} sx={{ mb: 1 }}>
    {f.key === "version" && <Box sx={{ display: "flex", alignItems: "baseline", flexWrap: "wrap", columnGap: 1, mb: 0.75, fontSize: 12.5 }}>
      <strong>{f.label}</strong>
      <Box component="span" sx={{ color: DIM, visibility: f.over ? "hidden" : undefined }}>{f.hint}</Box>
    </Box>}
    <Picks label={f.label} choices={f.choices} value={f.value} onPick={f.onChange}
      disabled={!f.editable} attr="data-tq-pick-choice" />
  </Box>;
  if (f.type === "facts") return <Facts f={f} />;
  // ...A VIEW ON THE CARD, DRAWN BY THE ONE VIEW COMPONENT (an invite's who-can-make-which-times grid, ReviewDecision): its node, as given
  if (f.type === "view") return <Box data-tq-card-view={f.key} sx={{ mb: 1 }}>{f.node}</Box>;
  // ...its Cc and Bcc at the To line's end at any width (the design judge, 2026-12-12: at phone width they fell to an orphan line of their own)
  if (f.type === "to") return <Box data-tq-to-line="" sx={{ display: "flex", alignItems: "baseline", columnGap: 2, "& > div:first-of-type": { flex: "1 1 auto", minWidth: 0 } }}>
    <ToRow to={f.value} disabled={!f.editable} needs={!!f.needs} who={f.who || ""} onSave={f.onSave} />{f.trail}</Box>;
  if (f.type === "people") return <CcRow cc={f.value} setCc={f.onChange} channel="email" label={f.label} autoOpen={!!f.autoOpen} onClose={f.onClose} disabled={!f.editable} />;
  // ...a read row folds by the one rule too (codeBox.FOLD): a setup's long row stood whole
  const shut = folds(f.value) && !open;
  if (f.type === "read") return <><Row f={f}><Typography component="div" variant="body2" data-tq-field={f.key} {...(shut ? { "data-tq-folded": "" } : {})}
    sx={{ color: INK, fontWeight: 600, minWidth: 0, overflowWrap: "anywhere", whiteSpace: "pre-wrap", ...(shut ? FOLDED : {}) }}><CardText text={f.value} /></Typography>
    {f.note && <Typography variant="caption" sx={{ color: FAINT }}>{f.note}</Typography>}</Row>{folds(f.value) && <FoldPress open={open} set={setOpen} />}</>;
  // ...A POST'S VIDEO PLAYS WHERE ITS PICTURE WOULD STAND (the owner, 2026-11-26): the same field, a player in the same box
  if (f.type === "picture" && (f.file?.preview === "video" || /\.(mp4|m4v|webm|mov)$/i.test(String(f.value || "")))) return <ReviewVideo key={f.value} f={f} />;
  if (f.type === "picture") return <>
    <Box component="img" loading="lazy" decoding="async" data-tq-act-image={f.value} src={attUrl(f.file)} alt={f.alt || f.file?.name || ""} onClick={onView ? () => onView(f.file) : undefined}
      sx={{ ...CARD_MEDIA, cursor: onView ? "zoom-in" : "default" }} />
    {f.note && <Typography data-tq-act-image-manual="" sx={{ pt: 0.5, fontSize: 11.5, color: FAINT }}>{f.note}</Typography>}</>;
  if (f.type === "fold") return <FoldPress open={!!f.open} set={f.onToggle} label={f.label} />;
  if (f.type === "heading") return <Typography data-tq-act-heading={f.key} component="div" sx={{ fontSize: 14, fontWeight: 600, lineHeight: 1.5, color: INK, mb: 0.5, overflowWrap: "anywhere" }}>
    {f.editable ? <OneLine f={f} data-tq-act-line={f.key} placeholder={f.label} sx={{ width: "100%" }} /> : f.value}</Typography>;
  if (f.type === "line") return <Row f={f}>{f.editable
    ? <OneLine f={f} data-tq-act-line={f.key} {...(f.key === "subject" ? { "data-tq-subject": "" } : {})} placeholder={f.placeholder || (f.optional ? "none" : f.label)}
        sx={{ ...FOCUS_RING, flex: 1, minWidth: 0, borderBottom: "1px dashed var(--tq-border, #d9e0d6)", fontSize: 13, fontWeight: 600, color: INK, py: 0.25,
          "&:focus": { borderBottomColor: "var(--tq-border-strong, #6f8a6e)" } }} />
    // ...read once it went, in the same box it was typed in (its padding and its rule, unseen): a sent email's subject stood 6 px shorter
    // ...and once its card settled, in the secondary ink as every word that went is (docs/CARD-DESIGN.md rule 7)
    : <Box data-tq-act-line-read={f.key} sx={{ ...INLINE, flex: 1, minWidth: 0, borderBottom: "1px solid transparent", fontSize: 13, fontWeight: 600, color: f.over ? DIM : INK, py: 0.25,
        overflowWrap: "anywhere" }}>{String(f.value ?? "") || <Box component="span" sx={{ fontWeight: 400, color: FAINT }}>{f.placeholder || (f.optional ? "none" : "\u200b")}</Box>}</Box>}</Row>;   // ...an empty one keeps its line, saying it was empty: blank, the row lost its height at the press (the card gallery's size check)
  if (f.code && !plain && !f.hidden && !f.marks?.length) return <CodePreview f={f}><Field f={f} onView={onView} plain /></CodePreview>;
  // ...the words: his to change in the one box every card writes in (DraftField: it grows, it marks a blank, a spinner while the AI writes) -
  // read-only once it went. LONG (codeBox.FOLD; a settled draft's `clamp`: past three lines) it is folded to its first lines, the rest a press away
  const long = f.clamp ? String(f.value || "").split("\n").length > 3 || String(f.value || "").length > 260 : folds(f.value), fold = long && !open && !f.marks?.length && !f.hidden;
  const press = long && !f.marks?.length && !f.hidden && <FoldPress open={open} set={setOpen} />;
  // ...A COMMAND, A QUERY, A SCRIPT (f.code) read-only: drawn whole and wrapped (codeBox.js)
  if (f.code && !f.editable && !f.box) return <>
    <CopyBlock text={f.value}><Box component="pre" data-tq-act-text="" data-tq-code="" tabIndex={0} style={CODE_WRAP} {...(fold ? { "data-tq-folded": "" } : {})}
      sx={{ m: 0, p: 0.75, bgcolor: "var(--tq-inset, #f6f4f1)", borderRadius: 1, fontSize: 12, lineHeight: 1.5, color: INK, ...(fold ? FOLDED : {}) }}>{f.value}</Box></CopyBlock>{press}</>;
  // ...and words folded, his to change, are opened by a click on them as by the press: then the box he types in, whole
  if ((!f.editable && !f.box) || fold) return <>
    <Typography component="div" data-tq-act-text="" data-tq-sent-text="" {...(fold ? { "data-tq-folded": "" } : {})} {...(fold && f.editable ? { ...pressable(() => setOpen(true)) } : {})}
      sx={{ fontSize: 13, lineHeight: 1.5, color: f.dim ? DIM : INK, whiteSpace: "pre-wrap", overflowWrap: "anywhere", ...(fold ? FOLDED : {}),
        ...(fold && f.editable ? { cursor: "text", border: `1px solid ${BORDER}`, borderRadius: "4px", px: 1.75, py: 1.0625 } : {}) }}>{f.editable ? f.value : <CardText text={f.value} />}</Typography>{press}</>;
  // ...SETTLED, ITS WORDS STAY READ (docs/CARD-DESIGN.md rule 9: what went is shown - locked rule 11): the box greyed with its card, its words in the
  // secondary ink - MUI's disabled grey read under 2:1, and a sent email's body was a ghost of itself (the card gallery, 2026-12-11)
  return <Box ref={f.boxRef} data-tq-draft-box="" {...(f.hidden ? { "data-tq-hidden": "" } : {})} data-tq-act-text="" data-tq-field="draft" data-tq-label={f.label || "Reply draft"} sx={{ position: "relative", ...(rawDraft ? { minHeight: rawDraft } : {}), ...(f.hidden ? { display: "none" } : {}) }}>
    {f.spin && <CircularProgress size={14} data-tq-drafting-spin="" sx={{ position: "absolute", top: 12, right: 12, zIndex: 1, color: FAINT }} />}
    <DraftField value={f.preview && rawDraft === null ? f.preview.body : f.value} onBlur={() => setRawDraft(null)}
      onChange={(e) => (f.preview && rawDraft === null ? f.preview.onChange : f.onChange)?.(e.target.value)} marks={f.marks || []} placeholder={f.placeholder || ""} code={!!f.code} whole autoFocus={open} disabled={f.over === true}
      sx={{ "& .MuiInputBase-input.Mui-disabled": { color: DIM, WebkitTextFillColor: "currentColor" } }}
      inputProps={{ readOnly: !f.editable, "aria-label": f.label || "Reply draft", style: { fontSize: 13, lineHeight: 1.5, ...(f.code ? CODE_WRAP : {}) }, ...(f.code ? { "data-tq-code": "" } : {}) }} />
    {/* ...what stands under his words as it is sent (an email's signature): his typing leaves it be, so nothing moves under his hand, and a press on it opens it as text, his to change or take out */}
    {f.preview && rawDraft === null && <Box {...(f.editable ? { role: "button", tabIndex: 0, "aria-label": f.preview.label, onKeyDown: (e) => { if (["Enter", " "].includes(e.key) && e.target === e.currentTarget) { e.preventDefault(); e.currentTarget.click(); } },
      onClick: (e) => { if (e.target.closest("a")) return; const box = e.currentTarget.parentElement; setRawDraft(box.offsetHeight); setTimeout(() => { const input = box.querySelector("textarea[data-tq-draft]"); input?.focus(); input?.setSelectionRange(input.value.length, input.value.length); }); } } : {})}
      sx={{ cursor: f.editable ? "text" : "default" }}>{f.preview.footer}</Box>}
    {press}
    {/* ...`over` is two things: true, the card settled (the box greyed); words, a post past its network's count (said here, the box still his
        to shorten - disabled by those words, he could not type back under the limit). Only words are said here: a settled card marks every field `over: true`, and drawn, that `true` was an empty line 2 px tall - every
        email grew 2 px at its press (the card gallery's size check, 2026-12-12) */}
    {typeof f.over === "string" && !!f.over && <Typography sx={{ fontSize: 11.5, color: ALERT_INK, mt: 0.25 }}>{f.over}</Typography>}
  </Box>;
}

// ...A BULK JOB IS THE SAME CARD WITH ITS ROWS (taskuary/bulkcard.py): whom or what each goes to, its one line, what to check, its tick box, and
// the first few open in their own card to review - every row standing, never a scroller inside the chat's (viewSpec.css). THE FILES A TURN MADE ARE THE SAME ROWS (TurnFiles): its name a press that shows it in the one
// preview under them (`onPick`, `picked`), its kind and size the line, its Download the row's `tail`
const LEAD = 22;      // ...a small tick box with its padding
export const Items = ({ items }) => (
  <Box component="ul" data-tq-review-items="" sx={{ listStyle: "none", m: 0, p: 0 }}>
    {items.map((x, i) => <Box component="li" key={x.id} data-tq-bulk-row={x.id} {...(x.picked ? { "data-tq-picked": "" } : {})}
      sx={{ borderTop: i ? `1px solid ${BORDER}` : "none", py: 0.5, ...(x.onPick ? { px: 0.75, borderRadius: "4px", bgcolor: x.picked ? "var(--tq-inset, #eef2f5)" : "transparent" } : {}) }}>
      <Box sx={{ display: "flex", alignItems: "center", gap: 1, minWidth: 0 }}>
        {/* ...ITS TICK BOX AND THE MARK IT SETTLES WITH STAND IN ONE BOX (the design judge, 2026-12-07: at Send every row's words stepped 4 px right -
            the mark was drawn 26 px wide where the box had stood 22): the row's leading slot, the same size waiting, going and done */}
        {(x.onCheck || x.mark != null) && <Box component="span" data-tq-row-lead="" sx={{ width: LEAD, height: LEAD, flexShrink: 0, display: "grid", placeItems: "center",
          color: x.mark === "✓" ? "var(--tq-ok, #3d7a4f)" : FAINT }}>{x.onCheck
          ? <Checkbox size="small" checked={!!x.checked} disabled={!!x.locked} onChange={x.onCheck} sx={{ p: 0.25 }} inputProps={{ "aria-label": `Include ${x.target}` }} /> : x.mark}</Box>}
        <Typography title={typeof x.target === "string" ? x.target : undefined} {...(x.onPick ? { ...pressable(x.onPick), "aria-current": x.picked ? "true" : undefined, "data-tq-pick": x.id } : {})} sx={{ fontSize: 13, color: INK,
          flexShrink: 1, minWidth: "6em", maxWidth: 260, overflow: "hidden", textOverflow: "ellipsis", whiteSpace: "nowrap", textDecoration: x.struck ? "line-through" : "none",
          ...(x.onPick ? { ...FOCUS_RING, cursor: "pointer", fontWeight: x.picked ? 700 : 400, "&:hover": { textDecoration: "underline" } } : {}) }}>{x.target}</Typography>
        <Typography sx={{ fontSize: 13, color: DIM, flex: 1, minWidth: 0, overflow: "hidden", textOverflow: "ellipsis", whiteSpace: "nowrap" }}>{x.line}</Typography>
        {/* ...a flag stays whole on its line (the card gallery, 2026-12-11: at phone width "address guessed" stood one letter a line) - the row's
            line of words gives way first */}
        {(x.flags || []).map((f) => <Typography key={f} variant="caption" sx={{ color: "var(--tq-warning, #8a4b1c)", whiteSpace: "nowrap", flexShrink: 0 }}>{f}</Typography>)}
        {x.failed && <Typography variant="caption" title={x.failed} sx={{ color: "var(--tq-danger, #7a2f3c)", maxWidth: 260, overflow: "hidden", textOverflow: "ellipsis", whiteSpace: "nowrap" }}>{x.failed}</Typography>}
        {x.onOpen && <Button size="small" data-tq-opens-under="" aria-expanded={!!x.open} onClick={x.onOpen} sx={{ minWidth: 0 }}>{x.open ? "Hide" : "Open"}</Button>}
        {x.tail}
      </Box>
      <CardAbout a={x.about} sx={{ pl: 4, mb: 0.5 }} />
      {x.open && x.body && <Box sx={{ pl: 4, pb: 1 }}>{x.body}</Box>}
    </Box>)}
  </Box>
);
