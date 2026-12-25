// A CARD YOU PRESSED STAYS IN ITS TURN (the owner, 2026-11-09: "leave the approval card in the agent turn as well with approved"): the press it
// took drawn pressed, what came of it beside it - as the held steps' card does (HeldSteps, PressedButton).
// ...AND A CARD YOU MOVED PAST IS THE SAME CARD, ITS BUTTONS GREYED (the owner, 2026-11-18: "don't need reason. just keep it with buttons but
// the buttons grayed out once you moved on"): every card draws it by one prop, `past` (MovedPast) - its own layout and words, nothing to press,
// no line saying why
import React from "react";
import { Box, Button, Typography } from "@mui/material";
import { outcomeOf, proposalPresentation, heldLead, proposalFrom, receiptOf } from "./reviewProposal.js";
import { Ask, linkWords, Result, stampFor, Ticket, wordOf } from "./Artifact.jsx";
import { answersOf, askFields, byLine } from "./questionsCard.js";
import { ALERT_INK, ALERT_TINT, DIM, INK } from "./theme.jsx";
import { safeHref } from "./shownPages.js";

// ...greyed, every control in it off at once - a disabled fieldset turns off each button, box and field under it, and `inert` the links drawn
// as text too: no press, no focus, no Tab stop. Once: a card inside one (a bulk card's rows) is greyed by it, never twice as faint
const Within = React.createContext(false);
// ...GREYED WHERE IT STANDS, THE SAME CARD (the owner, 2026-12-03: a card never changes size, whatever came of it): the frame is there from the
// card's first draw, plain, and greying only turns it off - put around the card as it greyed, the card under it was taken down and built again
const PLAIN = { border: 0, margin: 0, padding: 0, minWidth: 0 }, GREY = { ...PLAIN, opacity: 0.6, filter: "grayscale(1)", pointerEvents: "none" };
export const MovedPast = ({ on, children }) => { const inside = React.useContext(Within); return inside ? children
  : <Within.Provider value={!!on}><fieldset {...(on ? { disabled: true, inert: "", "data-tq-moved-past": "", "aria-disabled": "true" } : {})} style={on ? GREY : PLAIN}>{children}</fieldset></Within.Provider>; };

// ...AS TALL AS THE BUTTONS IT STANDS BESIDE AND TAKES THE PLACE OF (the design judge, 2026-12-07: a tab's row grew 30 -> 31 px as its press
// settled, and its frame with it): a small button's own line (theme.jsx MuiButton: 12.5 px at 1.75), whatever the mark's own type size
const PRESS_LINE = `${12.5 * 1.75}px`;
// the press a card took, drawn pressed: "approved" | "dismissed" (| "failed", the held steps') - or any other with its own `label` (a reply's
// "✓ Sent", a landing's "✓ Pushed"). A MARK, NEVER A BUTTON (the owner, 2026-11-11: "a card that cannot be pressed shows no button" - the card
// round, 2026-11-12, found a greyed <button> on every settled card: nothing to press, yet a stop for the Tab key and "button, dimmed" to a
// screen reader): the same look, said as the card's status. ONE mark for every card that was pressed
// ...one HANDED to its agent is not done yet: never green, never ticked, until the post is up (the owner, 2026-12-09)
// ...A MARK IS ITS WORD (docs/CARD-DESIGN.md rule 9; the design judge, 2026-12-12: "✓ Sent - not yet seen on the site; the agent is checking it
// went" filled the green mark, cut at its edge, a sentence where every other card has a word): the word in the mark, what follows its " - "
// beside it in the secondary ink, whole in its title. A set-aside's reason stays its mark whole (its words are the mark: cardBox)
// ...THE PRESSED BUTTON IS THE RESULT (docs/CARD-DESIGN-OWNER.md; the owner, 2026-12-12: "check the ui/ux after each press is the same and don't
// have extra buttons after"): its word first, then its tick - "Sent ✓", "Posted ✓" - drawn as the button it stands in for, same height, same corner;
// a no is its plain word ("Dismissed"), a failure "Not sent". What follows a " - " is said beside it in the secondary ink, read whole (it wraps),
// the whole sentence in its title. A set-aside's reason too: its word in the mark, its why beside it
export const markWord = (label = "") => { const l = String(label).trim(), m = /^([✓✗])\s*(.+)$/.exec(l);
  return !m ? l : m[1] === "✓" ? `${m[2]} ✓` : m[2]; };
export const PressedButton = ({ pressed, label = "" }) => { const i = String(label).indexOf(" - ");
  if (i > 0 && i <= 24) return <><Mark pressed={pressed} label={label.slice(0, i)} title={label} />
    <Box component="span" data-tq-mark-more="" title={label} sx={MORE}>{label.slice(i + 3)}</Box></>;
  return <Mark pressed={pressed} label={label} />; };
// ...what is said beside a mark: the room left on its line, wrapping whole - never cut with an ellipsis (the owner, 2026-12-12: a reason read whole)
export const MORE = { flex: "0 1 auto", minWidth: 0, fontSize: 12.5, lineHeight: 1.45, color: DIM, overflowWrap: "anywhere" };
const Mark = ({ pressed, label = "", title = label }) => { const no = ["dismissed", "discard", "aside"].includes(pressed), bad = pressed === "failed", open = pressed === "handed"; return (
  <Box component="span" role="status" data-tq-pressed={pressed} title={title || undefined} sx={{ display: "inline-flex", alignItems: "center", flexShrink: 0, maxWidth: "100%", minWidth: 0, overflow: "hidden", textOverflow: "ellipsis",
    px: 1.25, py: 0.5, borderRadius: "8px", fontSize: 12.5, fontWeight: 600, lineHeight: PRESS_LINE, whiteSpace: "nowrap", ...(bad ? { color: ALERT_INK, bgcolor: ALERT_TINT } : no || open ? { color: open ? INK : DIM, bgcolor: "var(--tq-tint-neutral, #efece6)" } : { bgcolor: "var(--tq-tint-sage, #dfe8dd)", color: "var(--tq-success, #47654a)" }) }}>
    {markWord(label) || (bad ? "Not done" : no ? "Dismissed" : "Done ✓")}</Box>); };

// ...A NO OR A SET-ASIDE IS A MARK, NEVER A BUTTON (the design judge, 2026-12-11: "Not sent - you wrote…" stood in an outlined box, read as one to
// press): the neutral tint in the secondary ink, the shape the done mark has in green
// A SETTLED CARD KEEPS EVERY BUTTON IT HAD, GREYED (the owner, 2026-12-04: "You should keep the options that were there just gray them out..
// Keep the cards the same. Never change them."): its press row as it stood, nothing to press - the one he took marked ✓ - and what came of it
// beside them (PressedButton). Not a stop for Tab or a screen reader: the mark beside them says it. ONE row for every card that was pressed
const DROPS = ["reject", "dismiss", "drop", "discard"];
const last = (id) => String(id ?? "").split(":").pop();
export const tookOf = (press, mark) => {
  // ...a press that is not the card's act (a questions card's Send: his picks were its press) is never the one marked - its result mark says it
  const rows = (press || []).filter((v) => v && !v.hidden && v.marks !== false);
  if (mark === "copied") return rows.find((v) => last(v.id) === "copy")?.id ?? null;
  if (["dismissed", "discard"].includes(mark)) return rows.find((v) => DROPS.includes(last(v.id)))?.id ?? null;
  if (!mark || mark === "moved" || mark === "aside") return null;
  return (rows.find((v) => v.tone === "p" && !DROPS.includes(last(v.id))) || rows.find((v) => !DROPS.includes(last(v.id))))?.id ?? null;
};
// ...the row a press list keeps once its card settled: its words and looks, never what it ran
export const keptRow = (press) => (press || []).filter(Boolean).map(({ id, label, tone, hidden, attrs, marks }) => ({ id, label, tone, hidden, attrs, ...(marks === false ? { marks } : {}) }));
// ...THE PRESS HE TOOK IS NEVER A SECOND MARK (the owner, 2026-12-04, over "✓ Send answers" greyed green beside "✓ Answered": "think through all
// cards that green sent is not shown in 2 places")... AND NO BUTTON STANDS AFTER IT (the owner, 2026-12-12: "don't have extra buttons after"):
// the row it waited with is kept for what it was - each button named, the one he took marked data-tq-kept-took - but drawn as nothing, no width
// and no ink, after the one mark that takes the pressed button's place (PressedButton). The row stays a button's height, so the card its size
// ...out of the row's flow altogether: no width, no gap of its own, never a line of its own when the row wraps
const GONE = { visibility: "hidden", position: "absolute", width: 1, height: 1, minWidth: 0, padding: 0, margin: 0, border: 0, overflow: "hidden", clipPath: "inset(50%)" };
// ...`shown`: a card settled with no result of its own to say keeps its row greyed where it stood
// ...AND THE PRESSES HE DID NOT TAKE HOLD THEIR ROOM IN THE ROW, UNSEEN, after what is said beside the result (card-design-2: a phone's narrow card
// wrapped its four presses onto two lines and shrank to one at the press): the row wraps as it waited; only the one he took gives its place.
// `asWaited`: each drawn as it stood while it waited - its one press filled - so an unseen copy of the row is the row's very size (a ticket's bar)
const HELD = { visibility: "hidden", order: 99 };
export const KeptPresses = ({ press, took = null, shown = false, asWaited = false }) => !press?.length ? null : (
  <Box component="span" data-tq-kept-presses="" aria-hidden="true" inert="" sx={{ display: "contents" }}>
    {press.map((v) => <Button key={v.id} size="small" disableElevation disabled tabIndex={-1} data-tq-kept-press={last(v.id)} {...(v.id === took ? { "data-tq-kept-took": "" } : {})}
      variant={!asWaited || v.tone === "q" || v.tone === "x" ? "text" : v.tone === "p" ? "contained" : "outlined"} style={v.hidden ? { display: "none" } : shown ? undefined : v.id === took ? GONE : HELD}>{String(v.label ?? "").replace(/^✓\s*/, "")}</Button>)}
  </Box>);

export default function PassedCard({ reviews }) {
  const rs = [...(reviews || [])].sort((a, b) => a.ReviewId - b.ReviewId), r = rs[0] || {};
  // ...A SETTLED CARD SAYS WHAT IT WAS, never that it waits (the card round, 2026-11-12: "The agent's browser waits for your yes" over
  // "✓ Approved", and over "Set aside when you moved on"): its lead - what it does, in words - where it has one, and its result once, not the
  // lead a second time
  const p = proposalPresentation(r), title = p?.lead || p?.title || heldLead(proposalFrom(r) || {}).lead;
  // ...and what its press did, in the act's own word and one line (reviewProposal.outcomeOf - the one every pressed card reads)
  const o = outcomeOf(r);
  // ...A TICKET (docs/card-design-d): its title, what he answered; its stub stamped with what came of it, its pressed button the result
  return (
    <Ticket data-tq-passed={r.ReviewId || ""} data-tq-act-state={o.mark} word={p?.kind === "questions" ? "Question" : p?.kind === "closeout" ? "Close out" : "Action"}
      stamp={stampFor(o.mark, wordOf({ label: byLine(receiptOf(r)) ? "Answered" : o.label }))} title={rs.length > 1 ? `${title} - ${rs.length} steps` : title}
      bar={<Box className="tq-tk-bar"><Box className="tq-tk-row">
        <Typography role="status" data-tq-passed-line="" className="tq-tk-when tq-tk-said" sx={{ textAlign: "right" }} title={o.line || undefined}>{o.line}
          {o.url && <>{o.line ? " · " : ""}<a href={safeHref(o.url)} target="_blank" rel="noreferrer" title={o.url}>{linkWords({ href: o.url, text: o.url })}</a></>}</Typography>
        {/* ...a questions card his line answered: the same one mark, never a ✓ on each question */}
        <Result a={{ mark: o.mark, label: byLine(receiptOf(r)) ? "✓ Answered" : o.label }} /></Box></Box>}>
      {/* ...the agent's questions stay with what he answered (the owner, 2026-11-26: cards stay, a pressed one showing its result where it stands) */}
      {o.mark === "approved" && askFields(proposalFrom(r), answersOf(receiptOf(r)), null, byLine(receiptOf(r))).map((f) => <Ask key={f.key} f={f} />)}
    </Ticket>
  );
}
