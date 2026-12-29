import React, { useEffect, useRef } from "react";
import { Box, CircularProgress, IconButton, Tooltip } from "@mui/material";
import AttachFileIcon from "@mui/icons-material/AttachFile";
import SendIcon from "@mui/icons-material/ArrowUpward";
import { BOX_ATTACH } from "./questionsCard.js";
import { MicButton } from "./ui.jsx";
import { AttachRow, IMAGE_ACCEPT, INLINE_CHIPS, fileChips, fileState, useSendWhenUp } from "./promptImages.jsx";
import { SuggestChips, useSuggest, useWordsOf } from "./SuggestChips.jsx";
import { GrowBox } from "./growBox.jsx";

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
    onFocusCapture={(e) => { sg.onCaret(e); rootProps.onFocusCapture?.(e); }}
    onKeyUpCapture={sg.onCaret} onClickCapture={sg.onCaret} onSelectCapture={sg.onCaret}
    onBlurCapture={(e) => { if (!e.currentTarget.contains(e.relatedTarget)) sg.hide(); rootProps.onBlurCapture?.(e); }}>
    <SuggestChips sg={sg} words={words} on={!!suggest} />
    <Tooltip title={attachBusy ? "Uploading…" : attachTitle}><span>
      <IconButton size="small" className="tq-aui-attach" data-tq-box-attach="" aria-label={attachTitle.replace(/ - .*/, "")} disabled={attachBusy} onClick={() => pick.current?.click()}
        sx={{ width: 30, height: 30, p: 0, color: "var(--tq-secondary, #6e685f)" }}><AttachFileIcon sx={{ fontSize: 18 }} /></IconButton></span></Tooltip>
    <input ref={pick} hidden type="file" multiple accept={accept} onChange={(e) => { onFiles([...(e.target.files || [])]); e.target.value = ""; }} />
    {/* ...what goes with the words, in one line inside the box, left of them: the item it came from first, then the files (AttachRow) */}
    {chips && <AttachRow className="tq-aui-attachments" fit sx={INLINE_CHIPS}>{chips}</AttachRow>}
    {input}
    <MicButton size={18} sx={{ color: "var(--tq-secondary, #6e685f)", p: 0.5 }} onText={onMic} />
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
