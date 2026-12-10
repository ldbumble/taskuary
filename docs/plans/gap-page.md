# gap-page: design gap 2, the page's copies of one task (2026-12-10)

Branch `gap-page` on `origin/card-row`. A first cut, not the whole gap: the order and the one copy are in; the list of what still stands is below.

## Fixed
- **One order for everything served of a task.** Every answer of a task's chat carries `n` = [the log's Rev read in the same view as its rows,
  the process's count of answers] (`chatlog.nth`, `_serve`). No client clock picks between answers any more.
- **Each card row names what draws it and whether it waits**: `component` (bulk / act / letter / held / ask / reply / land) and `waits`
  (`chatlog.component`, `_serve`).
- **A press answers with its card's row** under the task's `n` (`chatlog.pressed_row`; `/decide`, `/via-browser`): one extra statement.
- **One client copy** (`website/src/chatStore.js`): `put` replaces it only by a higher `n`; `land` applies a poll's `same` / `since`; `settle`
  writes a press's answered row in place; `stream` puts a turn's pushed rows in by id. The chat hook, the open read, the read ahead and a
  start's answer all land there.
- **Approve is 1 POST and 0 GETs** while the socket is up: `press.js` settles the row from the answer (`settled`), and ReviewDecision's four
  press sites skip their re-read (`reads`). With the socket down they read as before. The result is on the card, from the server's view.

## Deleted
`newerList`, `paintable`, `patchSteps`, `grown`, `byId` (chatStream.js); `LISTS`, `RAW`, the asked/shown counters and `_at` stamps
(GeneralWorkspace.jsx); `heldConversation` and its `chatOf` (taskDetail.js); the two view guesses after a press in ActionCard.

## Net lines
See `git diff --shortstat origin/card-row...HEAD` in the report. Source is roughly level (the store is new); this cut does not reach the
review's -1,300.

## Tests
- `tests/test_polled_reads.py`: answers ordered, a write a higher Rev, every waiting row names its component, the press's row newer than
  the read before it and older than the read after.
- `website/test/chatStore.test.mjs`: answers fed in all six orders leave the highest standing; approve is one POST and no GET, its card
  settled, a read taken before the press never relights it; a failed press settles nothing.
- `oneChatReader`, `basicFlow`, `chatStream`, `taskDetail` tests moved onto the store (their rules unchanged).

## Left (not done here)
- `withMine` (his line drawn before the server answers, cards greyed by a one-second clock): a line's answer does not carry its rows yet -
  the full chat read would break the line's statement bound in the count test.
- `cardNodes`, `built` and the card-state rules copied in `cardView.js`: the page still works `component` out itself; the served
  `component` / `waits` are not yet what `TaskPage.drawCard` switches on. `cardView.noteRead` still orders views by when asked.
- The second press implementation (`ReviewDecision.decide` vs `ActionCard.decide`) and its local `setSent` / `setMark` after the answer.
- "It never finished." (`chatStream.ended`), `taskDetail`'s `fresh` / `painted` / `unmoved` freshness, the task read's own `rev`.
- No test that every served pending row renders exactly one lit button (needs the task page mounted with real card fixtures).
- No before/after recording: `website/browser/recorder.mjs` was not run.
