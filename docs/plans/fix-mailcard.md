# fix-mailcard - his edit of a card is the card's, never a chat line

**Live shape (2026-12-10).** A waiting email card to ~10 people: To cut with `...` at the card's edge; ten zips put on it with
Attach another grew ten "You attached x.zip to the reply" lines UNDER the card that waited (locked rule 10).

**Source.** `verdicts._attach` wrote a task audit row `reply_file_attached`; `general.presses` reads every owner row in
`PRESSES` as a chat press (`press_lines`, `conversation` heard refs, `chatlog`). Detach / To / Cc / Subject / body edits
write only review-level rows, so attach was the one card edit that leaked into the chat.

**Fix (one road).** `general.presses` skips a row that carries `card` as it skips `review` ("a card's own act, or his edit
of it: said by its card"); the attach row carries `card: rid`. The agent still hears his file (`events.audited` is unchanged
- the 2026-11-18 walk where it rebuilt a sheet he attached stays fixed); the chat never draws it.

**To line.** `ui.ToRow` drew the recipients `noWrap`; now every address wraps onto rows under To, whole from the first frame
(no hover growth). The task page's read-only "Reply to" line had the same `noWrap` - same fix. Attachments keep the shared
`AttachRow` (`+N more` opens the whole list without growing the card).

**Tests (failed first).** `tests/test_reply_attachments.py::HisEditIsTheCardsOwn` (six attaches + a detach: no chat row);
`website/test/oneReviewCard.test.mjs` "an email to ten people..." (all ten on the To line, no nowrap/ellipsis).
`tests/test_action_record.py` now pins the file kept and heard by the agent, and no chat line.

**Left open.** `+N more` is a popover, not an in-place expansion; an in-place expand would grow the card (size rule),
so it was left as is - the owner may want to choose.
