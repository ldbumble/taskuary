// EACH TURN ENDS IN THREE PARTS (the closeout-in-chat spec, 2026-11-04): what this is about, what the agent did, and the next steps - the
// drafts waiting on Send, the steps only the owner can take ("On you: …"), or "Nothing left to do here". Where the chat is the task's home the
// drafts are their cards, inside Next steps (`next`, TaskPage's chat cards, so each draft is drawn once); elsewhere a
// line each. An On you step's mark says whose it is, never a press.
import { fate } from "./cardView.js";
import React, { useEffect, useRef } from "react";
import { Box, CircularProgress, IconButton, Tooltip, Typography } from "@mui/material";
import AttachFileIcon from "@mui/icons-material/AttachFile";
import SendIcon from "@mui/icons-material/ArrowUpward";
import { hasReply, nextSteps, oneLine } from "./agentSummary.js";
import { isCardReview } from "./actionCard.js";
import { BOX_ATTACH } from "./questionsCard.js";
import { Md } from "./md.jsx";
import { MicButton } from "./ui.jsx";
import { senderName } from "./personName.js";
import { AttachRow, IMAGE_ACCEPT, INLINE_CHIPS, fileChips, fileState, useSendWhenUp } from "./promptImages.jsx";
import { DIM, FAINT, INK } from "./theme.jsx";
import { SuggestChips, useSuggest, useWordsOf } from "./SuggestChips.jsx";
import { GrowBox } from "./growBox.jsx";

// ...a chatbot's answer, split into sections to read (the owner, 2026-11-05): a short bold heading over each, no rules, no boxes but the email's
const HEAD = { display: "block", color: INK, fontSize: 13.5, fontWeight: 700, mt: 1.5, mb: 0.25 };
const Head = ({ children, first }) => <Typography component="span" sx={{ ...HEAD, ...(first ? { mt: 0 } : {}) }}>{children}</Typography>;
const LINE = { fontSize: 13.5, lineHeight: 1.55, color: INK, overflowWrap: "anywhere" };
const who = (r) => senderName(r);

const PARA = { ...LINE, mt: 1 };
// A REGULAR CHAT (the owner, 2026-11-05: "it's just a chat with it summarizing in different paragraphs (short text as possible) this is the chat,
// this is what i did about it and this is what i suggest" - "hate all the boxes ... no lines"): plain paragraphs, no rules, no boxes, no
// "On you:" line - a step only the owner can take is its button, or not drawn (the owner, 2026-11-22)
// NEXT STEPS HOLD THE REPLY (the owner, 2026-11-05: "next steps should be above or combined with suggested reply as that's the next steps.
// meaning review the file then send it"): one head, what is on the owner first, then the draft with its Send
const DraftHead = () => <Head>Next steps</Head>;

// `lead`: what this turn SET UP for the owner's press, drawn as itself (a post, ActionCard) - it leads Next steps, the action section (the owner,
// 2026-11-05: "Next steps is the action section"). `made`: the files the turn made, inline under What I did (TurnFiles). `kept`: the drafts this
// turn wrote, as it wrote them (draft_snapshot)
// `answered`: the turn has words of its own - they ARE the turn (the owner, 2026-11-08: "never show anything twice in a turn"), so the summary's
// prose (About, What I did, On you) stays out and only what is drawn as a card is here: the files, the post, the drafts and their Send
export default function AgentSummary({ summary, reviews = [], checklist = [], acts = [], cards = true, next = null, folded = false, lastAnswered = false,
  kept = null, lead = null, made = null, turnId = null, answered = false }) {
  if (!summary) return null;
  const did = String(summary.did || "").trim(), about = String(summary.about || "").trim();
  // ...a turn that is history keeps the draft it left, read-only: what was drafted and to whom, no Send (the owner, 2026-11-05)
  // ...read from the draft itself (its id is all the turn keeps), with where it went since: sent, set aside, or still waiting
  // ...a turn filed before it kept its draft's id: the NEWEST answered turn keeps the draft still waiting (the owner, 2026-11-05: "keep the draft on
  // the original message")
  const ids = summary.drafted ? summary.drafted.map((x) => x?.review)
    : lastAnswered ? (reviews || []).filter((r) => r?.Status === "pending" && r.Kind !== "action" && r.Kind !== "slot").map((r) => r.ReviewId) : [];
  // ...in the words THIS turn left (general.shown_history's `drafts_then`, the owner, 2026-11-05: "keep the original draft in that turn"): the
  // agent rewrites one draft in place, and the review's own text is the newest turn's. A turn filed before that kept nothing reads the review
  const drafted = ids.map((id) => {
    const r = (reviews || []).find((x) => x.ReviewId === id), k = (kept || []).filter((x) => x?.review === id).at(-1);
    return k ? { ...(r || {}), ReviewId: id, DraftText: k.text, FromName: k.to || r?.FromName, FromEmail: r?.FromEmail } : r;
  }).filter((r) => r && String(r.DraftText || "").trim());
  const Drafted = () => drafted.map((r) => <Box key={r.ReviewId} data-tq-drafted-then="" sx={{ mt: 1, px: 1.5, py: 1, borderLeft: "3px solid var(--tq-border, #dcd6ca)", color: DIM, fontSize: 13, lineHeight: 1.5 }}>
    <Typography component="span" sx={{ display: "block", fontSize: 11.5, fontWeight: 700, color: FAINT, mb: 0.25 }}>
      {["Drafted", who(r) && `to ${who(r)}`, fate(r)].filter(Boolean).join(" · ")}</Typography>
    <Box sx={{ whiteSpace: "pre-wrap", overflowWrap: "anywhere", maxHeight: 220, overflow: "auto" }}>{r.DraftText}</Box></Box>);
  if (answered) return made || lead || next || (folded && drafted.length) ? (
    <Box data-tq-summary="cards" className="tq-aui-summary">{made}{(lead || next) && <DraftHead />}{lead}
      {next ? <Box sx={{ mt: 0.75 }}>{next}</Box> : null}{folded && <Drafted />}</Box>) : null;
  // ...a nothing-new turn is its one line, folded or not: no heads, no Next steps, and the draft stays on the turn that wrote it (oneLine)
  if (oneLine(summary)) return <>{<Box data-tq-summary="line" className="tq-aui-summary" sx={LINE}><Md text={did} /></Box>}{made}{lead}</>;
  if (folded) return did || drafted.length ? (<>
    {did && <Box component="details" data-tq-summary="folded" className="tq-aui-summary" sx={{ mt: 0.75 }}>
      {/* ...one line: what it did, cut where the line ends - the whole of it a press away */}
      <Box component="summary" title={did} sx={{ ...HEAD, mt: 0, cursor: "pointer", whiteSpace: "nowrap", overflow: "hidden", textOverflow: "ellipsis", "&:hover": { color: INK } }}>
        What I did<Box component="span" sx={{ fontWeight: 400, color: DIM, ml: 0.75 }}>{did.split("\n")[0]}</Box></Box>
      <Box sx={{ ...LINE, color: DIM }}><Md text={did} /></Box>
    </Box>}
    {made}{lead}
    <Drafted /></>) : made || lead ? <>{made}{lead}</> : null;
  const { drafts, held: heldAll, nothing } = nextSteps({ summary, reviews, checklist, acts, cards });
  const held = heldAll.filter((r) => !isCardReview(r));        // an act with its card (a post) leads Next steps - never "a step waits, below"
  return (
    <Box data-tq-summary="open" className="tq-aui-summary">
      {!!about && <><Head first>What this is about</Head><Typography data-tq-summary-about="" sx={LINE}>{about}</Typography></>}
      {!!did && <><Head first={!about}>What I did</Head><Box data-tq-summary-did="" sx={LINE}><Md text={did} /></Box></>}
      {made}
      {lead || (next && hasReply(reviews)) || (drafts.length && !next) || held.length || (nothing && !lead) ? <DraftHead /> : null}
      {lead}
      {/* ...what is left on him is its button or nothing (the owner, 2026-11-22): no "For you to do" line */}
      {!!held.length && <Typography data-tq-summary-held={held.length} sx={LINE}>
        {held.length === 1 ? "One step waits for your Approve, below." : `${held.length} steps wait for your Approve, below.`}</Typography>}
      {!next && drafts.map((r) => <Typography key={r.ReviewId} data-tq-summary-draft={r.ReviewId} sx={LINE}>
        {who(r) ? `A reply to ${who(r)} is drafted and waits for your Send.` : "A reply is drafted and waits for your Send."}</Typography>)}
      {next ? <Box sx={{ mt: 0.75 }}>{next}</Box> : null}
      {nothing && !lead && <Typography data-tq-nothing-left="" sx={{ ...LINE, color: DIM }}>Nothing left to do here.</Typography>}
    </Box>
  );
}

// ONE BOX, ONE COMPONENT (the owner, 2026-11-06: "you moved the attached thing to the same line but you removed mic and attach icons???" - the
// coding chat's box was a form of its own with a bare textarea). Every prompt box is this: left to right the paperclip, the chips (what it came
// from, the files), the words, the mic, the box's own buttons (`extra`: a Terminal toggle, a stop), Send. The paperclip and the mic are not
// props to leave out. `root`: the form element (assistant-ui's Composer root in the general chat), `input` and `send` the box's own; `onFiles`
// takes what the paperclip picked, `accept` narrows it, `onMic` the words dictated
// `words`: the box's words (SuggestChips.useWords) - a store its holder reads at the press: his key redraws his words and the list
// beside them (SuggestChips), never this box, its holder or the chat around it
// `suggest`: { where, taskId, picks } - a list under his caret of things he can pick (SuggestChips) - Tab or a click puts one in as a token,
// Esc hides it. Picking only edits his words; Enter sends the box, its tokens in `picks.list` for the door that sends it (usePicks; a door
// without it is offered words alone)
// `door`: this is the chat's box - a question answered with a file opens its paperclip from the question's card (questionsCard.BOX_ATTACH)
export function OneBox({ root = "form", rootProps = {}, onFiles, accept, attachBusy = false, attachTitle = "Attach a file - or paste or drop one here",
  chips = null, input, onMic, extra = null, send, words = null, suggest = null, door = false }) {
  const Root = root, pick = useRef(null), sg = useSuggest(words, { ...suggest, on: !!suggest });
  useEffect(() => { if (!door) return undefined; const f = () => pick.current?.click(); window.addEventListener(BOX_ATTACH, f); return () => window.removeEventListener(BOX_ATTACH, f); }, [door]);
  return <Root className="tq-aui-composer" data-tq-one-box="" {...rootProps} onKeyDownCapture={(e) => { if (!sg.onKeyDownCapture(e)) rootProps.onKeyDownCapture?.(e); }}
    onKeyUpCapture={sg.onCaret} onClickCapture={sg.onCaret} onSelectCapture={sg.onCaret}
    onBlurCapture={(e) => { if (!e.currentTarget.contains(e.relatedTarget)) sg.hide(); rootProps.onBlurCapture?.(e); }}>
    <SuggestChips sg={sg} words={words} on={!!suggest} />
    <Tooltip title={attachBusy ? "Uploading…" : attachTitle}><span>
      <IconButton size="small" className="tq-aui-attach" data-tq-box-attach="" aria-label={attachTitle.replace(/ - .*/, "")} disabled={attachBusy} onClick={() => pick.current?.click()}
        sx={{ width: 30, height: 30, p: 0, color: "var(--tq-secondary, #6e685f)" }}><AttachFileIcon sx={{ fontSize: 18 }} /></IconButton></span></Tooltip>
    <input ref={pick} hidden type="file" multiple accept={accept} onChange={(e) => { onFiles([...(e.target.files || [])]); e.target.value = ""; }} />
    {/* ...what goes with the words, in one line inside the box, left of them: the item it came from first, then the files (AttachRow) */}
    {chips && <AttachRow className="tq-aui-attachments" sx={INLINE_CHIPS}>{chips}</AttachRow>}
    {input}
    <MicButton size={18} sx={{ color: "var(--tq-warning, #6b5f45)", p: 0.5 }} onText={onMic} />
    {extra}
    {send}
  </Root>;
}
export const micInto = (put) => (t) => put((w) => (w.trim() ? `${w.trimEnd()} ${t}` : t));   // dictated words after the typed ones
// ...HIS WORDS AND THE SEND THEY LIGHT are the two parts of the box that follow his key (useWordsOf) - the box around them is drawn once
const Words = React.forwardRef(function Words({ words, ...p }, ref) {
  return <GrowBox ref={ref} {...p} value={useWordsOf(words)} onChange={(e) => words.set(e.target.value)} />;
});
const Lit = ({ words, off, children }) => children(useWordsOf(words, off));

// ...a task's chat before its first agent, an item's Agent tab, the coding chat: words in a textarea, files through usePromptImages
// (`chips`: what it goes with; `cannot`: why a file cannot go; `extra`: the box's own buttons; `emptyOk`: Send with nothing typed - the item alone
// is the job; `onSend` null: a box whose press is the form's own (RunForm's Start), so Enter adds nothing and no Send is drawn)
// `where`/`taskId`: what the box's suggestions are for (OneBox.suggest) - every box that sends has them; `picks` (usePicks) where its door
// carries the things he picks to the agent. `words` (useWords): his words, read by its holder at the press; `needWords`: files alone light no Send
export function PromptBox({ words, pics, busy = false, onSend = null, placeholder, label = "", title, chips = null, inputRef = null, cannot = null,
  boxAttrs = {}, sendAttrs = {}, extra = null, sendOff = false, needWords = false, emptyOk = false, autoFocus = false, where = "box", taskId = null, picks = null }) {
  const empty = (t) => (needWords && !t.trim()) || (!emptyOk && !(t.trim() || pics.imgs.length || pics.busy)), any = !!(chips || pics.imgs.length || pics.busy || pics.err);
  const { go, waiting } = useSendWhenUp(pics, () => onSend?.()), spin = busy || waiting;
  return <OneBox rootProps={{ "data-tq-prompt-box": "", onSubmit: (e) => { e.preventDefault(); go(); }, ...pics.drop, style: { flexShrink: 0, minWidth: 0 } }}
    onFiles={pics.add} accept={pics.files ? undefined : IMAGE_ACCEPT} attachBusy={pics.busy} attachTitle={`Attach ${pics.files ? "a file" : "an image"} - or paste or drop one here`}
    chips={any ? <>{chips}{fileChips(pics, cannot)}{fileState(pics)}</> : null}
    input={<Words words={words} className="tq-aui-input" ref={inputRef} {...boxAttrs} rows={1} disabled={busy} autoFocus={autoFocus}
      onKeyDown={(e) => { if (e.key === "Enter" && !e.shiftKey && !e.nativeEvent?.isComposing) { e.preventDefault(); go(); } }}
      placeholder={placeholder} aria-label={label} />}
    onMic={micInto(words.set)} extra={extra} words={words} suggest={onSend && !busy ? { where, taskId, picks } : null}
    send={onSend && <Lit words={words} off={empty}>{(no) => <button type="submit" className="tq-aui-send" {...sendAttrs} aria-label={label} title={title} disabled={spin || no || sendOff}>
      {spin ? <CircularProgress size={14} sx={{ color: "#fff" }} /> : <SendIcon fontSize="small" />}</button>}</Lit>} />;
}
