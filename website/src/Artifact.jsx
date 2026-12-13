// ONE ARTIFACT FOR EVERYTHING A TURN SETS DOWN (the owner, 2026-11-24: "any chart/pdf etc should also be a white artifact; 2 ways to hit the
// same code: either artifact creation or review step"): a file the agent made, a view it drew, and anything it hands him for review - an
// email, a reply, a post, a GitHub comment, a held step, sent or waiting - stand in this one raised frame (appTheme.css .tq-turn-frame).
// `label` is what it is in plain words, over its content; `press` is the row under it - none for a thing made, the press named by what it does
// for a thing to review. What is inside (a picture, a preview, a view's blocks, editable words) is the content's own renderer.
import React, { useContext, useEffect, useLayoutEffect, useMemo, useRef, useState } from "react";
import { lineAt, lineStep, moveOn, MOVE_AFTER, shownTab, withSettled } from "./cardLine.js";
import { Box, Button, Checkbox, CircularProgress, Popover, Typography } from "@mui/material";
import OpenInNewIcon from "@mui/icons-material/OpenInNew";
import { KeptPresses, MORE, PressedButton, keptRow, tookOf } from "./PassedCard.jsx";
import { ASIDE_SAID, cardCopyText } from "./cardView.js";
import CopyCorner from "./CopyCorner.jsx";
import { CcRow, DraftField, TINT, ToRow } from "./ui.jsx";
import { attUrl } from "./fileSave.js";
import { FOCUS_RING, pressable } from "./pressable.js";
import { MdLine } from "./md.jsx";
import { changeSaid, lengthSaid, sentenceChange, tints } from "./textDiff.js";
import { ACCENT, ALERT_INK, BORDER, DIM, FAINT, INK, label as LABEL } from "./theme.jsx";
import { safeHref } from "./shownPages.js";
import { BOX_ATTACH, isOther, otherWords, withWords } from "./questionsCard.js";
import { PromptBox } from "./AgentSummary.jsx";
import { whySources } from "./reviewProposal.js";
import { openAppLink } from "./appLinks.js";
import { CODE_WRAP, FOLDED, folds } from "./codeBox.js";
import { CATALOGUE } from "./connectorCatalog.js";

export default function Artifact({ as = "div", label = null, press = null, wide = false, className = "", sx, frameRef = null, children, ...rest }) {
  return (
    <Box ref={frameRef} component={as} className={`tq-turn-frame${wide ? " tq-turn-wide" : ""}${className ? ` ${className}` : ""}`} sx={sx} {...rest}>
      {label != null && <Box data-tq-artifact-label="" className="tq-card-title" sx={{ overflowWrap: "anywhere" }}>{label}</Box>}
      {children}
      {press}
    </Box>
  );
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
export const CardWhy = ({ text, sx = {} }) => (!text ? null :
  <Typography data-tq-card-why="" sx={{ fontSize: 12, lineHeight: 1.45, color: DIM, fontStyle: "italic", borderLeft: "2px solid var(--tq-border-strong, #d6cfc4)", pl: 1, mb: 1, overflowWrap: "anywhere", ...sx }}>{text}</Typography>);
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
// ...AND A CARD WITH NOTHING TO PRESS WHILE IT WAITS (a question asked in words: the box answers it) HOLDS THE ROW ITS RESULT WILL STAND IN:
// unseen, the height of the one mark it settles with - else "✓ Answered" grew it a row, or stood cut off under the box it kept
// ...a failure where it has no press of its own says itself in that room, at that height
const MarkRoom = ({ failed = "" }) => <Box data-tq-mark-room="" sx={{ ...ROW_SX, flexWrap: "wrap" }}>
  <Box aria-hidden="true" sx={{ visibility: "hidden", ...(failed ? { width: 0, overflow: "hidden" } : {}) }}><PressedButton pressed="approved" label="✓" /></Box><FailLine text={failed} /></Box>;
// A PRESS THAT FAILED SAYS WHY IN ITS CARD'S ROW (locked rule 2: "a failed execution stays on its card, with the way past it"; the owner,
// 2026-12-03: a card keeps its size through every failure - the rule check, 2026-12-06: a reason drawn as a row of its own grew a card 164 -> 264
// px): one line beside the presses that are the way on, ended "…" where it is longer than the room, and its whole reason a click away (Why)
// ...`text`: what failed, or {text, tone: "info"} - what stands for now (a close-out's checks, a delivery not yet confirmed), said in the same place
const stillGoing = (t) => /^Still going - what comes of it shows on its card\./.test(String(t || ""));
export function FailLine({ text: said, inline = false }) {
  // ...a press still at work when its answer was due (press.STILL, the app's own words) is a state, never a failure: said in the secondary ink
  const text = typeof said === "string" ? said : said?.text || "", info = said?.tone === "info" || stillGoing(text), ink = info ? DIM : ALERT_INK, el = useRef(null), [cut, setCut] = useState(false), [at, setAt] = useState(null);
  useLayout(() => { const e = el.current; if (!e || !info) return undefined;
    const fit = () => setCut(e.scrollWidth > e.clientWidth + 1), ro = typeof ResizeObserver === "undefined" ? null : new ResizeObserver(fit);
    fit(); ro?.observe(e); return () => ro?.disconnect(); }, [text, info]);
  if (!text) return null;
  // ...A FAILURE IS READ WHOLE, UNDER THE PRESS IT CAME OF (the owner, 2026-12-12: the reason cut off with "..." - docs/CARD-DESIGN-OWNER.md "the
  // reason and the way past it right under it"): a line of the row's own, wrapping, in the failure's ink - never cut, never a click away
  if (!info) return <Typography role="alert" component="span" data-tq-review-failed="" sx={{ ...(inline ? { display: "inline" } : { flex: "1 1 100%" }), minWidth: 0, fontSize: 12.5, lineHeight: 1.5, color: ink,
    overflowWrap: "anywhere", "& br": { display: "none" }, "& :is(b, strong)": { fontWeight: 600 } }}><MdLine text={String(text).replace(/\s*\n\s*/g, " ")} /></Typography>;
  return <>
    <Typography ref={el} role="status" component="span" data-tq-row-says="" sx={{ flex: "1 1 0", minWidth: 0, fontSize: 12.5, color: ink, overflow: "hidden",
      textOverflow: "ellipsis", whiteSpace: "nowrap", "& br": { display: "none" }, "& :is(b, strong)": { fontWeight: "inherit" } }}><MdLine text={String(text).replace(/\s*\n\s*/g, " ")} /></Typography>
    {cut && <Box component="button" type="button" data-tq-fail-more="" aria-haspopup="dialog" onClick={(e) => setAt(e.currentTarget)} sx={{ ...FOCUS_RING, font: "inherit", fontSize: 12,
      flexShrink: 0, p: 0, border: 0, bgcolor: "transparent", color: "var(--tq-link, #55697a)", cursor: "pointer", textDecoration: "underline" }}>Why</Box>}
    <Popover open={!!at} anchorEl={at} onClose={() => setAt(null)} anchorOrigin={{ vertical: "bottom", horizontal: "left" }}>
      <Typography data-tq-fail-whole="" sx={{ p: 1.25, maxWidth: 440, fontSize: 12.5, color: ink, overflowWrap: "anywhere" }}><MdLine text={text} /></Typography></Popover></>;
}
const isFailure = (said) => !!said && !(typeof said === "object" && said.tone === "info") && !stillGoing(typeof said === "string" ? said : said?.text);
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
export function ReviewCard({ id = "", kind = "", state = "waiting", label: title = null, face = "", fields = [], files = null, before = null, press = [], why = "",
  lit = "", nowrap = false, tail = null, failedMark = "", after: given = null, aside = "", failed = "", under = null, items = null, barRef = null, onView = null, connect = null, settled = null, children, ...rest }) {
  // ...SETTLED (pressed, dismissed, answered, set aside): the same row, every button greyed, the one he took marked - never taken away.
  // `settled`: true, or the mark of the press it took where no `after` says it ("approved", "dismissed")
  // ...SET ASIDE (the chat moved past it, `state` passed) IS SETTLED TOO, AND SAYS WHY (the design judge, 2026-12-06: a draft his line set aside drew
  // a grey Send alone - no mark, no reason): its options greyed as they stood, and its reason (`aside`: the view's) as its one mark
  const passed = state === "passed" && !given ? { mark: "aside", label: aside || ASIDE_SAID } : null;
  const over = passed || (settled ?? !!given), bulk = useContext(InBulk), after = given || passed;
  // ...AND ITS FIELDS THE SAME, NONE HIS TO CHANGE OR FOCUS (the owner, 2026-12-09: an Accepted invite drew its empty note box with a caret in
  // it, "some weird box"): greyed like its buttons, holding what went - whatever its caller said of them
  if (over) fields = fields.map((f) => ({ ...f, editable: false, over: true }));
  const keptPress = over ? PRESSES.get(String(id)) || keptRow(press) : [];
  const live = fields.some((f) => f.editable), choices = fields.filter((f) => f.type === "choice");
  // ...THE CONNECTION HIS PRESS'S ANSWER NAMED (verdicts: "press Connect LinkedIn on this card first") IS ON THE CARD AT ONCE (walk 42: the words
  // named a Connect drawn only once the task was opened again): its press first, the card's own after it - never twice
  const fix = connect?.href && !press.some((v) => v.attrs && "data-tq-act-connect" in v.attrs);
  press = fix ? [{ id: "connect", label: connect.label, tone: "p", run: () => openAppLink(connect.href), attrs: { "data-tq-act-connect": "" } },
    ...press.map((v) => (v.tone === "p" ? { ...v, tone: "s" } : v))] : press;
  // ...kept with the Connect its press row stood with (a no on an unconnected post dropped it, and the row one line shorter shrank the card)
  // ...never a row caught mid-press: a working label ("Sending…", "Checking delivery…") is not a button it waited with - kept, a sent card
  // stood "Sending…" greyed beside its "✓ Sent" (the card gallery, 2026-12-11); nor a run's own row (a bulk card's "Stop the rest" while it goes)
  if (id !== "" && id != null && !over && state !== "going" && press.length && !press.some((v) => v.spin || /…$/.test(String(v.label ?? "")))) PRESSES.set(String(id), keptRow(press));
  const note = useMemo(() => whySources(why), [why]);
  const anyLit = press.some((v) => v.id === lit && !v.hidden), working = press.some((v) => v.spin && !v.hidden);
  // ...ITS WORDS COPY FROM ITS CORNER, as an answer's and a code block's do (CopyCorner): read at the press, so his edit is what is copied
  const copy = cardCopyText(fields);
  return (
    // ...ITS HEAD STICKS ON EVERY CARD (the owner, 2026-12-03): nothing in a card scrolls - the chat does, and the head sticks in it
    <Artifact className={`tq-card-pad${copy ? " tq-copy-host" : ""}`} data-tq-review-card={id} data-tq-review-kind={kind} {...(CARD_KINDS.has(kind) ? {} : { "data-tq-unlisted-kind": kind })} data-tq-act-state={state}
      {...rest} style={{ ...rest.style, "--tq-head-w": headWidth(fields) }}>
      {(title != null || face || choices.length > 0) && <Box data-tq-card-head="" sx={{ display: "flex", alignItems: "center", gap: 1, pb: 1, minWidth: 0, ...(copy ? { pr: 2.5 } : {}) }}>
        {face && <Box aria-hidden sx={{ width: 34, height: 34, flexShrink: 0, borderRadius: "50%", bgcolor: "var(--tq-inset, #dfe6ec)", color: "var(--tq-link, #55697a)",
          display: "grid", placeItems: "center", fontWeight: 600, fontSize: 13 }}>{face}</Box>}
        <Box sx={{ minWidth: 0 }}>
          {title != null && <Typography data-tq-review-label="" component="div" className="tq-card-title" sx={{ overflowWrap: "anywhere" }}>{title}</Typography>}
          {choices.length > 0 && <Typography component="div" sx={{ fontSize: 12, color: FAINT }}>
            {choices.map((f, i) => <React.Fragment key={f.key}>{i ? " · " : ""}<Choice f={f} /></React.Fragment>)}</Typography>}
        </Box>
      </Box>}
      {!!copy && <CopyCorner text={() => cardCopyText(fields)} label="Copy its words" />}
      <Box data-tq-card-body="" style={{ display: "contents" }}>
      <CardWhy text={note.words} />
      {before}
      {fields.filter((f) => f.type !== "choice" && !f.hide).map((f) => <Field key={f.key} f={f} onView={onView} />)}
      {files}
      {items && <Items items={items} />}
      {children}
      <CardSources sources={note.sources} />
      {/* ...settled by a press with no `after` of its own (`settled`: its mark), its result is said by the same one mark, where every card says it */}
      {/* ...and what failed is said IN that row, one line beside the way on - never a row of its own (FailLine) */}
      {/* ...and a bulk card's row opened to review draws none: its row's own mark says what came of it, the card's one press the whole */}
      {bulk ? null : after || typeof settled === "string" ? <After a={after || { mark: settled, label: settled === "approved" ? `✓ ${doneWord(primaryOf(keptPress)?.label)}` : "" }} press={keptPress} failed={failed} />
        : over ? keptPress.length > 0 ? <Box data-tq-moves="" data-tq-press-row="" data-tq-read-only=""
        sx={{ ...ROW_SX, flexWrap: "wrap" }}><KeptPresses press={keptPress} shown /><FailLine text={failed} /></Box> : <MarkRoom failed={failed} />
        : !press.length && !tail ? (state === "waiting" || failed) && <MarkRoom failed={failed} />
        // ...A PRESS THAT FAILED (the owner's ruling, docs/CARD-DESIGN-OWNER.md): where its button stood, "Not sent"; under it the reason, whole;
        // under that the way past it - its presses as they waited, to press again or say no. One row of the card, so the card's rows stay its rows
        : isFailure(failed) ? <Box ref={barRef} data-tq-moves="" data-tq-press-row="" {...(live ? {} : { "data-tq-read-only": "" })} sx={{ ...ROW_SX, flexWrap: "wrap", rowGap: 1 }}>
        {/* ...its word the press's own ("Not sent"), or what the card knows instead ("Not confirmed": it may have gone); the reason no longer
            opens by saying it again */}
        <PressedButton pressed="failed" label={failedMark || notWord(primaryOf(press, lit)?.label)} /><Box sx={{ flex: "1 1 auto" }} />
        {/* ...its other presses (an Attach) step out with the rest: the way past it is said at the reason's end (the judge, 2026-12-13) */}
        <Box component="span" aria-hidden="true" inert="" sx={GONE_PRESS}>{tail}</Box>
        {/* ...the way past it at the end of the reason, as quiet presses in its run of words - his press again, a Connect, his no - never a row
            of buttons again under it (the judge, 2026-12-13) */}
        <Box data-tq-fail-way="" sx={{ flex: "1 1 100%", minWidth: 0, lineHeight: 1.5, "& > .MuiButton-root": { minHeight: 0, height: "auto", py: 0, px: 0.5, ml: 0.5, verticalAlign: "baseline",
          fontSize: 12.5, textDecoration: "underline", textUnderlineOffset: "2px" } }}>
          <FailLine text={failed} inline />
          {press.map((v) => <Press key={v.id} v={{ ...v, tone: "q" }} lit="" anyLit />)}</Box></Box>
        : <Box ref={barRef} data-tq-moves="" data-tq-press-row="" {...(live ? {} : { "data-tq-read-only": "" })}
        sx={{ ...ROW_SX, flexWrap: nowrap || failed ? "nowrap" : "wrap", ...(nowrap || failed ? { "& > button": { whiteSpace: "nowrap", flexShrink: 0 } } : {}) }}>
        {/* ...WHILE ONE PRESS WORKS IT IS THE ROW (the owner, 2026-12-12: "don't have extra buttons after"): it reads "Sending…" where it stood,
            and the presses he did not take step out of the row's flow, as they stand once it settled (KeptPresses) - nothing else changes */}
        {press.map((v) => <Press key={v.id} v={v} lit={lit} anyLit={anyLit} gone={working && !v.spin && !v.keep} />)}
        {failed ? <FailLine text={failed} /> : working ? <Box component="span" aria-hidden="true" inert="" sx={GONE_PRESS}>{tail}</Box> : tail}
      </Box>}
      {under}
      </Box>
    </Artifact>
  );
}

// A SET RAISED IN ONE CALL IS ONE CARD WITH A TAB EACH (BulkCard.jsx, taskuary/cardqueue.py sets; the owner, 2026-11-26: the same post for X, for
// Reddit and for LinkedIn): ONE frame - in its head the tab names, the one shown marked and a settled one ticked, and an arrow each side of the
// count; under them each item as the card it is (`children`, one per tab, in its order), lying flat in that frame, side by side, the shown one
// slid into view. One he said no to is crossed (`no`), one whose press failed marked "!" (`failed`), never ticked. A press on an item is that
// item's alone; once it settles, the card moves on to the next that waits (cardLine.moveOn), the settled one a click away saying what came of it;
// he moves with the arrows or a tab's name too. The height follows the item shown, so nothing under it jumps
const SLIDE = 280, GAP = 24;
const useLayout = typeof window === "undefined" ? useEffect : useLayoutEffect;
// ...a tab's card says its press settled the moment the press answers (cardLine.withSettled) - read by the line it stands in, never by a lone card
export const LineSettled = React.createContext(null);
export function CardLine({ tabs: rows, children }) {
  const panes = React.Children.toArray(children), [settled, setSettled] = useState({});
  const tabs = withSettled(rows, settled), settle = React.useCallback((k, o) => setSettled((s) => ({ ...s, [String(k)]: o || {} })), []);
  const [shown, setShown] = useState(() => shownTab(tabs));
  const at = lineAt(tabs, shown);
  // ...THE FRAME IS AS TALL AS ITS TALLEST TAB (the owner, 2026-12-03: "All cards never change size from when they're rendered ever regardless
  // of what you press, move on etc."): the panes lie side by side in one row, so the row is the tallest of them by layout - never the tab shown
  // (it crept 484 -> 507 px over fourteen frames at every press), never a height remembered (it clipped what settled, and differed on a reload)
  const go = (i) => { if (tabs[i]) setShown(shownTab(tabs, tabs[i].key)); };
  // ...and once his press settles the tab shown, on to the next that waits (cardLine.moveOn) - his own look at another tab meanwhile wins
  const was = useRef(tabs), moving = useRef(null), marks = tabs.map((t) => `${t.key}:${t.done ? 1 : 0}`).join(",");
  useEffect(() => {
    const k = moveOn(was.current, tabs, tabs[at]?.key), from = tabs[at]?.key; was.current = tabs;
    if (k) { clearTimeout(moving.current); moving.current = setTimeout(() => { if (shownTab(tabs) !== from) return;
      setShown(shownTab(tabs, k)); }, MOVE_AFTER); }
  }, [marks]);   // eslint-disable-line react-hooks/exhaustive-deps
  useEffect(() => () => clearTimeout(moving.current), []);
  const keys = (e) => { const d = e.key === "ArrowRight" ? 1 : e.key === "ArrowLeft" ? -1 : 0; if (d) { e.preventDefault(); go(lineStep(tabs, at, d)); } };
  // ...an arrow each side of the count: the card before, the card after - a look, never a press on the card shown
  const arrow = (d, name = d < 0 ? "Previous card" : "Next card") => <Box component="button" type="button" aria-label={name} title={name} data-tq-line-step={d} onClick={() => go(lineStep(tabs, at, d))}
    sx={{ ...FOCUS_RING, font: "inherit", fontSize: 16, lineHeight: 1, width: 24, height: 24, flexShrink: 0, display: "grid", placeItems: "center", p: 0, cursor: "pointer",
      bgcolor: "transparent", color: INK, border: `1px solid ${BORDER}`, borderRadius: "50%", "&:hover": { bgcolor: "var(--tq-inset, #eef2f5)" } }}>{d < 0 ? "‹" : "›"}</Box>;
  const ease = { transition: `transform ${SLIDE}ms cubic-bezier(.2,.7,.2,1)`, "@media (prefers-reduced-motion: reduce)": { transition: "none" } };
  return (
    <Artifact data-tq-card-line={tabs.length} data-tq-line-at={tabs[at]?.key || ""} className="tq-card-pad">
      <Box data-tq-line-head="" sx={{ display: "flex", alignItems: "center", gap: 0.5, pb: 0.75, mb: 1, minWidth: 0, borderBottom: `1px solid ${BORDER}` }}>
        <Box role="tablist" aria-label="Cards in line" onKeyDown={keys} sx={{ display: "flex", alignItems: "center", minWidth: 0, overflow: "hidden" }}>
          {tabs.map((t, i) => <React.Fragment key={t.key}>{i > 0 && <Box component="span" aria-hidden sx={{ color: FAINT, fontSize: 12, px: 0.25 }}>·</Box>}
            <Box component="button" type="button" role="tab" aria-selected={i === at} tabIndex={i === at ? 0 : -1} data-tq-line-tab={t.key}
              data-tq-tab-state={t.failed ? "failed" : t.no ? "not-done" : t.done ? "done" : "waiting"} onClick={() => go(i)}
              title={t.failed ? `${t.name} - it failed` : t.no ? `${t.name} - not done` : t.name}
              sx={{ ...FOCUS_RING, font: "inherit", fontSize: 12.5, lineHeight: 1.6, cursor: "pointer", bgcolor: "transparent", border: 0, px: 0.5, py: 0.125, minWidth: 0,
                maxWidth: 180, overflow: "hidden", textOverflow: "ellipsis", whiteSpace: "nowrap", borderBottom: "2px solid", borderRadius: 0,
                borderColor: i === at ? ACCENT : "transparent", fontWeight: i === at ? 700 : 500, color: i === at ? INK : t.done ? FAINT : DIM,
                transition: "color 160ms ease, border-color 160ms ease", "&:hover": { color: INK } }}>{t.failed ? `! ${t.name}` : t.no ? `✗ ${t.name}` : t.done ? `✓ ${t.name}` : t.name}</Box></React.Fragment>)}
        </Box>
        <Box sx={{ ml: "auto", pl: 1, flexShrink: 0, display: "flex", alignItems: "center", gap: 0.75 }}>{arrow(-1)}
          <Typography aria-live="polite" data-tq-card-queue="" component="span" sx={{ fontSize: 11.5, color: DIM, fontVariantNumeric: "tabular-nums" }}>{`${at + 1} of ${tabs.length}`}</Typography>
          {arrow(1)}</Box>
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

// ...THE PRESS ROW: under the card's body, a 12 px step down; its buttons 8 px apart
const ROW_SX = { display: "flex", alignItems: "center", columnGap: 1, mt: 1.5, minWidth: 0 };
// ...a press at work: the button's own shape in the neutral tint, its words in ink - never MUI's greyed disabled look
export const WORKING = { bgcolor: "var(--tq-tint-neutral, #efece6)", color: INK };
export const GONE_PRESS = { visibility: "hidden", position: "absolute", width: 1, height: 1, minWidth: 0, padding: 0, margin: 0, border: 0, overflow: "hidden", clipPath: "inset(50%)" };
// ...one button of the press row: the lit one filled (the Advisor's pick, where it stands), else the press named by what it does - ON EVERY
// CARD, AT EVERY WIDTH (the card gallery, 2026-11-25: Comment and Approve stood outlined where the task's bar "carried the pick" - a bar that
// draws no card's press, and on a phone is not there); a folded one stays mounted, unseen, its width the one the fold measured
function Press({ v, lit, anyLit, gone = false }) {
  const filled = v.id === lit || (!anyLit && v.tone === "p");
  // ...the press at work reads what it is doing in its own place and shape - not a greyed control: the card is going, not off
  if (v.spin) return <Button size="small" disableElevation variant="contained" disabled data-tq-press={String(v.id).split(":").pop()} title={v.title || undefined}
    sx={{ "&.Mui-disabled": WORKING }} startIcon={<CircularProgress size={11} data-tq-sending="" color="inherit" />} {...(v.attrs || {})}>{v.label}</Button>;
  // ...A NO IS QUIET (docs/CARD-DESIGN.md rule 4: red says a failure, never a choice): Dismiss and every no are one text button in the card's
  // secondary ink, darker under the pointer - the one filled press is what the eye finds first
  const quiet = !filled && (v.tone === "q" || v.tone === "x");
  // ...AND EVERY OTHER PRESS A TEXT PRESS IN INK (the judge, 2026-12-13: Connect and Copy outlined beside Post via the browser pulled the eye from
  // it): the filled one is the card's action; the others are named presses, a step quieter; the no the quietest
  return <Button size="small" disableElevation variant={filled ? "contained" : "text"} color={filled ? "primary" : "inherit"}
    sx={filled ? undefined : { color: quiet ? DIM : INK, "&:hover": { color: INK, bgcolor: "var(--tq-inset, #eef2f5)" } }}
    data-tq-press={String(v.id).split(":").pop()} disabled={!!v.disabled || gone} onClick={v.run} title={v.title || undefined} style={v.hidden ? { display: "none" } : gone ? GONE_PRESS : undefined}
    {...(v.attrs || {})}>{v.label}</Button>;
}

// ...what the press did, where its buttons stood: the press it took, drawn pressed, and where it went - one mark for every card (PressedButton)
// ...A MARK IS ITS WORD (docs/CARD-DESIGN.md rule 9): a result said as a sentence ("✓ Sent - not yet seen on the site; the agent is checking it
// went") is its word in the mark and the rest on the line beside it, in the secondary ink - a sentence in the green mark read as a banner, cut
// off at the card's edge (the design judge, 2026-12-12)
// ...and beside the mark only what the card does not already say (the owner, 2026-12-12: no label beside it, never two things saying the same
// result): the rest of its sentence ("not yet seen on the site; ..."), where a post can be seen, what a hand-off is doing - never again whom it
// went to or that it went
const markOf = (a) => { const l = String(a.label || ""), i = l.indexOf(" - "), own = a.mark === "handed" ? a.line : "";
  // ...a set-aside's reason split where it is drawn (PressedButton), its whole sentence kept in the mark's title
  return i > 0 && i <= 24 && !a.working && a.mark !== "aside" ? { ...a, label: l.slice(0, i), line: [l.slice(i + 3), own].filter(Boolean).join(" · ") } : { ...a, line: own }; };
// ...WHERE IT CAN BE SEEN, IN ONE FORM ON EVERY CARD (the judge, 2026-12-13: "See it on LinkedIn" on one card, a raw URL on the next): its words
// where the card gave words, else "See it on" its site - the address whole in its title, never drawn as the link's words
export const linkWords = (l) => { const t = String(l?.text || ""); if (t && !/^\S+\.\S+\/\S*$/.test(t.replace(/^https?:\/\//, ""))) return t;
  try { return `See it on ${new URL(l.href).hostname.replace(/^www\./, "")}`; } catch { return "See it"; } };
const After = ({ a: given, press = [], failed = "" }) => {
  // ...his no in the word of the press he took: "Don't send" reads "Not sent", Dismiss "Dismissed"
  const a = markOf(given), took = press.find((v) => v.id === tookOf(press, a.mark)), dont = /^Don.t (\S+)/.exec(String(took?.label || ""));
  const label = a.mark === "failed" && press.length ? notWord(primaryOf(press)?.label) : a.mark === "dismissed" && dont ? notWord(dont[1]) : a.label || "";
  return <Box data-tq-after="" {...(a.working ? { "data-tq-after-working": "" } : {})} sx={{ ...ROW_SX, flexWrap: "wrap", rowGap: 1 }}>
    <KeptPresses press={press} took={tookOf(press, a.working ? "approved" : a.mark || "approved")} />
    {a.working ? <Box component="span" role="status" sx={{ ...WORKING, display: "inline-flex", alignItems: "center", gap: 1, px: 1.25, py: 0.5, borderRadius: "8px", fontSize: 12.5, fontWeight: 600,
      lineHeight: `${12.5 * 1.75}px`, whiteSpace: "nowrap", flexShrink: 0 }}><CircularProgress size={11} color="inherit" />{a.label}</Box> : <PressedButton pressed={a.mark || "approved"} label={label} />}
    {!!(a.line || a.link) && <Typography role="status" data-tq-sent-line="" component="span" sx={MORE}>
      {a.line}{a.link && <>{a.line ? " · " : ""}<a href={safeHref(a.link.href)} target="_blank" rel="noopener noreferrer" title={a.link.href} style={{ color: "var(--tq-link, #55697a)" }}>
        {linkWords(a.link)}<OpenInNewIcon sx={{ fontSize: 12, ml: 0.25, verticalAlign: "-1px" }} /></a></>}</Typography>}
    {/* ...and once its result is said ("Posted ✓"), a press that was still going when its answer was due has come to that result: saying both,
        the card read "✓ Posted" beside "Still going…" (the design judge, 2026-12-12) */}
    <FailLine text={!a.working && stillGoing(failed) ? "" : failed} />
  </Box>;
};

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
const Choice = ({ f }) => f.editable
  ? <Box component="select" data-tq-act-choice={f.key} aria-label={f.label} value={String(f.value)} onChange={(e) => f.onChange(e.target.value)}
      sx={{ ...INLINE, fontSize: 12, color: INK, cursor: "pointer", fieldSizing: "content" }}>
      {(f.choices || []).map((c) => <option key={String(c.value)} value={String(c.value)}>{c.label}</option>)}</Box>
  : <span data-tq-act-choice={f.key}>{(f.choices || []).find((c) => String(c.value) === String(f.value))?.label || String(f.value ?? "")}</span>;

// ...THE PRESS THAT OPENS A FOLDED FIELD WHOLE, AND FOLDS IT AGAIN (codeBox.FOLD) - one for every kind of field
export const FoldPress = ({ open, set }) => <Typography {...pressable(() => set((o) => !o))} data-tq-fold-press="" aria-expanded={open} sx={{ ...FOCUS_RING, display: "inline-block",
  fontSize: 11.5, color: "var(--tq-link, #55697a)", cursor: "pointer", fontWeight: 600, "&:hover": { textDecoration: "underline" } }}>{open ? "Show less" : "Show all"}</Typography>;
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
const LINK = "var(--tq-link, #55697a)";
const PICK_ROW = { textTransform: "none", justifyContent: "flex-start", alignItems: "baseline", textAlign: "left", gap: 0.75, minHeight: 36, px: 1.5, py: 0.75,
  fontSize: 13, fontWeight: 500, lineHeight: 1.45, borderRadius: "8px", transition: "background-color 120ms ease, border-color 120ms ease",
  "& [data-tq-pick-n]": { opacity: 1, color: FAINT } };
const PICK_OPEN = { color: INK, borderColor: "var(--tq-border-strong, #cfc8bd)", bgcolor: "transparent",
  "&:hover": { borderColor: LINK, bgcolor: "var(--tq-inset, #f3f0eb)" } };
// ...the accent as the theme draws it (light and dark): the slate itself all but vanished on the dark card
// ...PICKED WHILE IT WAITS IS A CHOICE, NEVER A SECOND PRESS (rule 5: one filled button a card): the slate tint, the accent edge, its ✓ - a
// version picked stood filled beside the filled Send, two presses the eye could not tell apart (the card gallery, 2026-12-11)
const PICK_ON = { color: INK, borderColor: LINK, bgcolor: "var(--tq-tint-slate, #e4e9ee)", boxShadow: `inset 0 0 0 1px ${LINK}`,
  "&:hover": { bgcolor: "var(--tq-tint-slate, #e4e9ee)", borderColor: LINK }, "& [data-tq-pick-took]": { color: LINK, fontWeight: 600 } };
// ...the ones not taken a step further back than the muted ink (a disabled control's contrast is exempt, WCAG 1.4.3): at the muted ink alone they
// stood near the one taken, and the answer did not stand out (the card gallery, 2026-12-12)
const PICK_LEFT = { "&.Mui-disabled": { color: FAINT, borderColor: BORDER, bgcolor: "transparent", opacity: 0.6 } };
const PICK_TOOK = { "&.Mui-disabled": { color: INK, borderColor: "var(--tq-border-strong, #cfc8bd)", bgcolor: "var(--tq-tint-slate, #e4e9ee)" },
  "& [data-tq-pick-took]": { color: "var(--tq-ok, #3d7a4f)", fontWeight: 600 } };
export const Picks = ({ label, choices, value, onPick, disabled = false, attr }) => (
  <Box component="ol" role="group" aria-label={label} data-tq-picks-rows="" sx={{ listStyle: "none", m: 0, p: 0, mb: 0.5, display: "flex", flexDirection: "column", gap: 1 }}>
    {choices.map((c, i) => { const on = c.on ?? value === c.value;
      return <Box component="li" key={String(c.value)} sx={{ m: 0 }}>
        <Button size="small" disableElevation fullWidth variant="outlined" aria-pressed={on} disabled={disabled} {...{ [attr]: String(c.value) }}
          onClick={() => onPick(c.value)} sx={{ ...PICK_ROW, ...(disabled ? on ? PICK_TOOK : PICK_LEFT : on ? PICK_ON : PICK_OPEN) }}>
          <Box component="span" aria-hidden="true" data-tq-pick-n="" sx={{ minWidth: "1.6em", flexShrink: 0, fontVariantNumeric: "tabular-nums", opacity: 0.75 }}>{i + 1}.</Box>
          <Box component="span" sx={{ minWidth: 0, overflowWrap: "anywhere" }}>{c.label}</Box>
          {on && <Box component="span" data-tq-pick-took="" aria-label="picked" sx={{ ml: "auto", pl: 0.75, flexShrink: 0 }}>✓</Box>}</Button></Box>; })}
  </Box>);

// ...ONE OF THE AGENT'S QUESTIONS (questionsCard.js): the question, and a pick where it gave choices - pressed again it is let go. One with no
// choices is the question alone: his answer is his line in the chat's box (the owner, 2026-11-29). Once pressed, what he answered, where it
// stood; answered by his line, a ✓ beside the question - his words are that line, never drawn twice. ITS OWN-WORDS CHOICE (`other`; the owner,
// 2026-11-30: "If you write change something it should be input box to type in what"): picked, a box opens under it for what he means
export const Ask = ({ f }) => {
  const q = { other: f.other || "" }, own = isOther(q, f.value);
  const choices = [...(f.choices || []).map((c) => ({ value: c, label: c, on: f.value === c })), ...(q.other ? [{ value: OTHER_PICK, label: q.other, on: own }] : [])];
  // ...his own words ARE the card's answer (f.value), held by the card: the box reads and writes them in the one words shape (PromptBox.words)
  const at = useRef(f); at.current = f;
  const mine = useMemo(() => { const get = () => otherWords({ other: at.current.other || "" }, at.current.value);
    return { get, sub: () => () => {}, set: (w) => at.current.onChange(withWords({ other: at.current.other || "" }, typeof w === "function" ? w(get()) : w)) }; }, []);
  return <Box data-tq-ask={f.key} sx={{ mb: 1.25 }}>
    <Typography component="div" data-tq-ask-question="" sx={{ fontSize: 13, fontWeight: 600, color: INK, lineHeight: 1.4, mb: 0.5, overflowWrap: "anywhere" }}>
      {f.label}
      {/* ...UNANSWERED, SAID ON ITS QUESTION'S LINE, never a row of its own (the card gallery's size check, 2026-12-12: while a pick was pressed the
          card read its answer back a beat later, and "No answer" stood as a row for that beat - the card grew 22 px and shrank again) */}
      {!f.editable && !f.said && !f.value && choices.length > 0 && <Typography component="span" data-tq-ask-answer="" sx={{ fontSize: 12, fontWeight: 400, color: FAINT, ml: 1 }}>No answer</Typography>}</Typography>
    {/* ...SETTLED, EVERY CHOICE IT HAD, WHERE IT STOOD (the owner, 2026-12-04: "keep the options that were there just gray them out"): greyed,
        the one he picked marked; his own words under their choice; a question with no choices, his answer */}
    {!f.editable ? <>
      {choices.length > 0 && <Box data-tq-ask-kept="" aria-disabled="true"><Picks label={f.label} choices={choices} value={f.value} attr="data-tq-ask-choice" disabled onPick={() => {}} /></Box>}
      {!f.said && (own ? otherWords(q, f.value) : !choices.length && f.value) && <Typography data-tq-ask-answer="" sx={{ fontSize: 13, lineHeight: 1.5, color: INK, whiteSpace: "pre-wrap", overflowWrap: "anywhere" }}>
        {own ? otherWords(q, f.value) : f.value}</Typography>}
      {/* ...a question with no choices keeps the line its hint stood on: answered by his line, said so; passed by, said so - never a row gone */}
      {!choices.length && (f.said || !f.value) && <Typography data-tq-ask-box-hint="" sx={BOX_HINT}>{f.said ? "Your answer is your message below" : "No answer"}</Typography>}
      {f.file && <AttachDoor on={false} />}</>
      : <>{!choices.length && <Typography data-tq-ask-box-hint="" sx={BOX_HINT}>Type your answer in the message box below</Typography>}
        {choices.length > 0 && <>
        <Picks label={f.label} choices={choices} value={f.value} attr="data-tq-ask-choice"
          onPick={(c) => f.onChange(c === OTHER_PICK ? (own ? "" : q.other) : f.value === c ? "" : c)} />
        {/* ...IN THE ONE BOX (AgentSummary.PromptBox; the owner, 2026-12-01: "This box should match the prompt box with voice note and attachments
            allowed. It should be the same code"): paperclip, pictures and files, words, mic - the card's own press sends it, with his files */}
        {own && f.pics && <Box sx={{ mt: 0.25, mb: 0.5 }}><PromptBox words={mine} pics={f.pics} autoFocus
          placeholder="Write what you mean" label={`${q.other}: what you mean`} boxAttrs={{ "data-tq-ask-own": "" }} /></Box>}</>}
        {f.file && <AttachDoor on />}</>}
  </Box>;
};
const OTHER_PICK = "tq:own-words";
// ...WHERE A QUESTION WITH NO CHOICES IS ANSWERED, SAID UNDER IT (docs/CARD-DESIGN.md rule 6; the owner, 2026-12-11: "free box vs constrained choices"):
// a choice is a row to press, a question with none says the message box answers it - one quiet line, the same line once it is settled
const BOX_HINT = { fontSize: 12.5, lineHeight: 1.5, color: DIM };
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

// A CARD'S PICTURE OR VIDEO TAKES THE CARD'S WIDTH (the owner, 2026-12-12: "Images on post wide still don't take up the full width"): the card's
// whole content width, in a box of the shape a post's picture is shown in (1.91:1) from its first frame, so the card never grows as it loads;
// never taller than 420 px - a tall picture stands whole in that box, centred on the inset tint, never cropped or stretched
export const CARD_MEDIA = { display: "block", width: "100%", height: "auto", aspectRatio: "1.91 / 1", maxHeight: 420, objectFit: "contain", mt: 1, mb: 0.5,
  borderRadius: "8px", bgcolor: "var(--tq-inset, #eef2f5)" };
function Field({ f, onView }) {
  const [open, setOpen] = useState(false);
  if (f.type === "change") return <Change f={f} />;
  if (f.type === "ask") return <Ask f={f} />;
  if (f.type === "picks") return <Box data-tq-picks={f.key} sx={{ mb: 0.75 }}><Picks label={f.label} choices={f.choices} value={f.value} onPick={f.onChange}
    disabled={!f.editable} attr="data-tq-pick-choice" /></Box>;
  if (f.type === "facts") return <Facts f={f} />;
  // ...A VIEW ON THE CARD, DRAWN BY THE ONE VIEW COMPONENT (an invite's who-can-make-which-times grid, ReviewDecision): its node, as given
  if (f.type === "view") return <Box data-tq-card-view={f.key} sx={{ mb: 1 }}>{f.node}</Box>;
  // ...its Cc and Bcc at the To line's end at any width (the design judge, 2026-12-12: at phone width they fell to an orphan line of their own)
  if (f.type === "to") return <Box data-tq-to-line="" sx={{ display: "flex", alignItems: "baseline", columnGap: 2, "& > div:first-of-type": { flex: "1 1 auto", minWidth: 0 } }}>
    <ToRow to={f.value} disabled={!f.editable} needs={!!f.needs} who={f.who || ""} onSave={f.onSave} />{f.trail}</Box>;
  if (f.type === "people") return <CcRow cc={f.value} setCc={f.onChange} channel="email" label={f.label} autoOpen={!!f.autoOpen} onClose={f.onClose} disabled={!f.editable} />;
  // ...a read row folds by the one rule too (codeBox.FOLD): a setup's long row stood whole
  const shut = folds(f.value) && !open;
  if (f.type === "read") return <><Row f={f}><Typography variant="body2" data-tq-field={f.key} {...(shut ? { "data-tq-folded": "" } : {})}
    sx={{ color: INK, fontWeight: 600, minWidth: 0, overflowWrap: "anywhere", whiteSpace: "pre-wrap", ...(shut ? FOLDED : {}) }}>{f.value}</Typography>
    {f.note && <Typography variant="caption" sx={{ color: FAINT }}>{f.note}</Typography>}</Row>{folds(f.value) && <FoldPress open={open} set={setOpen} />}</>;
  // ...A POST'S VIDEO PLAYS WHERE ITS PICTURE WOULD STAND (the owner, 2026-11-26): the same field, a player in the same box
  if (f.type === "picture" && (f.file?.preview === "video" || /\.(mp4|m4v|webm|mov)$/i.test(String(f.value || "")))) return <Box component="video" controls preload="metadata"
    data-tq-act-video={f.value} src={attUrl(f.file)} aria-label={f.alt || f.file?.name || "The post's video"}
    sx={{ ...CARD_MEDIA, background: "var(--tq-media-bg, #000)" }} />;
  if (f.type === "picture") return <>
    <Box component="img" data-tq-act-image={f.value} src={attUrl(f.file)} alt={f.alt || f.file?.name || ""} onClick={onView ? () => onView(f.file) : undefined}
      sx={{ ...CARD_MEDIA, cursor: onView ? "zoom-in" : "default" }} />
    {f.note && <Typography data-tq-act-image-manual="" sx={{ pt: 0.5, fontSize: 11.5, color: FAINT }}>{f.note}</Typography>}</>;
  if (f.type === "fold") return <Typography {...pressable(f.onToggle)} data-tq-show-command="" aria-expanded={!!f.open} sx={{ ...FOCUS_RING, display: "inline-block", fontSize: 11.5,
    color: "var(--tq-link, #55697a)", cursor: "pointer", fontWeight: 600, mb: f.open ? 0.5 : 0, "&:hover": { textDecoration: "underline" } }}>{f.label}</Typography>;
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
  // ...the words: his to change in the one box every card writes in (DraftField: it grows, it marks a blank, a spinner while the AI writes) -
  // read-only once it went. LONG (codeBox.FOLD; a settled draft's `clamp`: past three lines) it is folded to its first lines, the rest a press away
  const long = f.clamp ? String(f.value || "").split("\n").length > 3 || String(f.value || "").length > 260 : folds(f.value), fold = long && !open && !f.marks?.length && !f.hidden;
  const press = long && <FoldPress open={open} set={setOpen} />;
  // ...A COMMAND, A QUERY, A SCRIPT (f.code) read-only: drawn whole and wrapped (codeBox.js)
  if (f.code && !f.editable && !f.box) return <>
    <Box component="pre" data-tq-act-text="" data-tq-code="" tabIndex={0} style={CODE_WRAP} {...(fold ? { "data-tq-folded": "" } : {})}
      sx={{ m: 0, p: 0.75, bgcolor: "var(--tq-inset, #f6f4f1)", borderRadius: 1, fontSize: 12, lineHeight: 1.5, color: INK, ...(fold ? FOLDED : {}) }}>{f.value}</Box>{press}</>;
  // ...and words folded, his to change, are opened by a click on them as by the press: then the box he types in, whole
  if ((!f.editable && !f.box) || fold) return <>
    <Typography data-tq-act-text="" data-tq-sent-text="" {...(fold ? { "data-tq-folded": "" } : {})} {...(fold && f.editable ? { ...pressable(() => setOpen(true)) } : {})}
      sx={{ fontSize: 13, lineHeight: 1.5, color: f.dim ? DIM : INK, whiteSpace: "pre-wrap", overflowWrap: "anywhere", ...(fold ? FOLDED : {}),
        ...(fold && f.editable ? { cursor: "text", border: `1px solid ${BORDER}`, borderRadius: "4px", px: 1.75, py: 1.0625 } : {}) }}>{f.value}</Typography>{press}</>;
  // ...SETTLED, ITS WORDS STAY READ (docs/CARD-DESIGN.md rule 9: what went is shown - locked rule 11): the box greyed with its card, its words in the
  // secondary ink - MUI's disabled grey read under 2:1, and a sent email's body was a ghost of itself (the card gallery, 2026-12-11)
  return <Box ref={f.boxRef} data-tq-draft-box="" {...(f.hidden ? { "data-tq-hidden": "" } : {})} data-tq-act-text="" data-tq-field="draft" data-tq-label={f.label || "Reply draft"} sx={{ position: "relative", ...(f.hidden ? { display: "none" } : {}) }}>
    {f.spin && <CircularProgress size={14} data-tq-drafting-spin="" sx={{ position: "absolute", top: 12, right: 12, zIndex: 1, color: FAINT }} />}
    <DraftField value={f.value} onChange={(e) => f.onChange?.(e.target.value)} marks={f.marks || []} placeholder={f.placeholder || ""} code={!!f.code} whole autoFocus={open} disabled={f.over === true}
      sx={{ "& .MuiInputBase-input.Mui-disabled": { color: DIM, WebkitTextFillColor: "currentColor" } }}
      inputProps={{ readOnly: !f.editable, "aria-label": f.label || "Reply draft", style: { fontSize: 13, lineHeight: 1.5, ...(f.code ? CODE_WRAP : {}) }, ...(f.code ? { "data-tq-code": "" } : {}) }} />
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
      {x.open && x.body && <Box sx={{ pl: 4, pb: 1 }}>{x.body}</Box>}
    </Box>)}
  </Box>
);
