# gap-page: design gap 2, the page's copies of one task (2026-12-10)

Branch `gap-page` on `origin/card-row`. The order and the one copy are in; the card-state deletions are not. Net lines are up, not down.

## Fixed
- **One order for everything served of a task**: every answer of a task's chat carries `n` = [the log's Rev read with its rows, the
  process's count of answers] (`chatlog.nth`, `_serve`). No client clock picks between answers.
- **Each card row names what draws it and whether it waits**: `component`, `waits` (`chatlog.component`). Served and tested; the page
  does not switch on them yet (see Left).
- **A press answers with its card's row** (`chatlog.pressed_row`; `/decide`, `/via-browser`), placed by the count alone: no statement added.
- **One client copy** (`website/src/chatStore.js`): `put` replaces it only by a higher `n`; `land` applies a poll's answer; `settle` writes a
  press's row in place; `stream` puts a turn's pushed rows in by id; `painted` is the first-paint rule.
- **Approve is 1 POST and 0 GETs** while the socket is up (`press.js` `settled`, ReviewDecision `reads`); with it down, read as before.

## Deleted
`newerList`, `paintable`, `grown`, `byId` (chatStream.js; `patchSteps` moved into the store as `stream`); `LISTS`, `RAW`, the asked/shown
counters and `_at` stamps (GeneralWorkspace.jsx); `heldConversation` and its `chatOf` (taskDetail.js); two view guesses after a press.

## Tests
- `tests/test_polled_reads.py`: answers ordered, waiting rows name their component, the press's row in order.
- `website/test/chatStore.test.mjs`: six landing orders leave the highest standing; approve is one POST and no GET; a read counted before
  the press never relights the card; the first-paint rule.
- `website/test/oneChatReader.test.mjs`: a chat served by the real routes with a post waiting (`fixtures/servedPendingCard.json`) draws
  exactly one waiting card with one lit press.
- Recorded `browser/cards-stay.mjs` on the base and here: no frame where a card moved on either. One difference: the base drew the agent's
  words above the mail and the card apart from its turn; here the mail, then the turn with its card - the server's order.

## Left
- **`cardNodes`, `built`, the copied card-state rules, `noteRead`'s order-by-asked**: not started. `cardNodes` also builds the task page's own
  list of cards (a to-do with no turns), and its draw-nothing cases are rules the server does not serve yet; it needs those served first,
  then a walk of every card kind on screen.
- **One press implementation**: `ReviewDecision.decide` and `ActionCard.decide` are still two, with `setSent` / `setMark` after the answer.
  It is the send road of every letter (rule 11); not changed without watching it.
- **"It never finished."**: the server must say it first; deleting the guess changes what he sees for a call that died.
- **`withMine`**: sits on ground card-row changed today (his line sets a waiting card aside in its own write); a line's answer carries no rows.
- `taskDetail`'s `fresh` / `painted` / `unmoved`; the task read's own `rev`.
