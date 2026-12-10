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
Source and tests +377 -192 (the store is new): up, not down - this cut does not reach the review's -1,300.

## Tests
`tests/test_polled_reads.py` (answers ordered, waiting rows name their component, the press's row in order); `website/test/chatStore.test.mjs`
(six landing orders, approve is one POST and no GET, a read before the press never relights); four website test files moved onto the store.

## Second pass (same day)
- A press's row takes its place by the server's count of answers alone (`[None, count]`): the press reads nothing for it. Measured on the
  count file: approve 98 with and without the row; send 198 with, 197 without (one run each). Both bounds already fail on card-row.
- Recorded `browser/cards-stay.mjs` on the base and on this branch: no frame where the card moved on either. One visible difference in
  scenario A: the base drew the agent's words above the mail and the card apart from its turn (5 rows); this branch draws the mail, then
  the turn with its card (4 rows) - the server's order.
- Card invariants, whole file: the new base fails seeds 40 and 50; this branch fails 31, 40, 50. Seed 31 passes alone here and passed on
  the base's one whole-file run: not shown to be the base's, so treat it as possibly this branch's until someone bisects it.

## Left (not done here)
- `withMine` (his line drawn before the server answers, cards greyed by a one-second clock): a line's answer does not carry its rows yet -
  the full chat read would break the line's statement bound in the count test.
- `cardNodes`, `built` and the card-state rules copied in `cardView.js`: the page still works `component` out itself; the served
  `component` / `waits` are not yet what `TaskPage.drawCard` switches on. `cardView.noteRead` still orders views by when asked.
- The second press implementation (`ReviewDecision.decide` vs `ActionCard.decide`) and its local `setSent` / `setMark` after the answer.
- "It never finished." (`chatStream.ended`), `taskDetail`'s `fresh` / `painted` / `unmoved` freshness, the task read's own `rev`.
- No test that every served pending row renders exactly one lit button (needs the task page mounted with real card fixtures).
- "It never finished." was left on purpose: deleting the page's guess changes what he sees for a call that died, and the server does not
  say it yet - his call first.
