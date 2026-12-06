# One transcript

The owner, 2026-12-06: "DO the big fix on chats first ... Fix the transcript of course. Remember it should be just one transcript, append only
and never going backwards."

A task's chat is ONE stored transcript: `chatlog` rows, written once by the server at the step each thing happened, in `Id` order. The page
draws exactly those rows, in that order. It never places, re-derives, filters or reorders. A card's later state (pressed, settled, set aside)
is an update of its own row in place: never a move, never a second row, never a row taken out.

This is the one cause behind AGENT-MATRIX flaws 3 (one card from three reads), 4 ("working" is three facts), 9 (the agent's words have two
writers), 11 (the landing card placed twice), 13 (reads that write), the mail that grows 57 px, and the card gone 3.3 s after Send.

## What does not change

- The served shape the locked contract tests read (`tests/contract/`, under `LOCK`): `items` in order, a turn with its `steps` and `cards`,
  each card with `review`, `status` and `after`. Rows are flat in the store. The server groups a turn's own rows under it, and that grouping
  is the only shaping a read does.
- Locked rules 3, 6, 8, 10, 11 and 14 as written. Nothing of the agent's is drawn after a card that waits: such a row is written in its
  place, after the card, and served once the card is settled. That is a cut at the foot of the transcript, not a move.

## The row

`chatlog (Id, TaskId, Key, Kind, Parent, State, Body, View, At, Rev)`, as now. What changes is what a row must carry so that it draws alone:

| kind | written by (one writer) | carries |
|---|---|---|
| `line` (his words) | `general.wait_line` -> `conversation.hear` | his words, his files |
| `arrival` (a mail, a chat line) | `chatlog._chain` (came_in / heard) | `general.mail_row`, and its files in the shape the panel reads (`mailfiles.of_message`) - **done, pass 0** |
| `turn` | `conversation.hear` / `turnend.file` | its state; its answer once filed |
| `step` (words, a tool call, a view, files) | `chatlog.feed` / `chatlog.step` / `chatlog.shown` | the step whole; words stream into their own row |
| `card` | `chatlog._advance` (the one writer of a card's row) | the review row and its `view` whole (`card.view` while live, `card.final` once settled), and `after`: the step it was raised after, written once when the row is put |
| `card` `land` | `landing.record` at raise time, as a card row | as any card |
| `note`, `press`, `fail` | their producers, as now | as now |

## The passes

**Pass 0 - done on `design-fix`.** (a) `cardqueue.fresh` let go only on writes through `store._exec`; `chatlog.keep` writes through the
writer's own statements, so a settled card was in no read of the task for up to a second - and the page held that read until the task next
changed (3.3 s in the closing walk). `fresh` now also keys on the writer's own count of writes to a card's tables (`review`, `kept`), by any road. (b) The
request memo (`store.request_reads`) noted a write before it ran, so a read in that gap was kept under the count after it; the note now comes
after the statement, inside its transaction, which no memo reads across. (c) A mail's arrival row carries its files.

**Pass 1 - a card draws from its own row (flaws 3, the 3.3 s).** `/conversation` carries each card's row whole: the review fields and its
`view` (live: `card.views`; settled: the kept `View`, already on the row). `GeneralWorkspace.Conversation` draws a card from that record only.
DELETED: `cardNodes.js` as a feed into the chat (it stays only for a to-do with no turns, which has no transcript), `nodes`/`posts`/`reviews`
props into `Conversation`, `/assistant`'s `cards` (`card.posts`) as a chat source, `cardView.noteRead` reconciling two reads, and the
`one()` picker in `Conversation`. Tests: a press, a second press, a press whose act fails, a restart between card and press - each card
in every read with the state its row says, from the conversation read alone.

**Pass 2 - reads write nothing (flaws 13, 11).** `pagestep.sync` runs where a step is handed over or answered (`browserview.hand_over`,
`signin`, the answer's own write), never from `catch_up`; the landing card is a row written by `landing.record` when it is raised, so
`chatlog._land` (read-time placement) and the page's `landingTurn` go. `catch_up` keeps only reconciling the CLI's own log, which is the log
being written. Test: a read of a task with a handed-over step raises no review; the landing card stands where it was raised, on a reload too.

**Pass 3 - a card's place is written once.** `after`/`raised`/`stays`/`under` are computed at read time from steps and times
(`chatlog._read`, `chatStream.withCards`). Computed once, as the row is put, and stored on it; the read serves it. DELETED: the read-time
placement, `withCards`' re-placing, the `DELETE ... re-put at the foot` of a held card in `_advance` (a card queued behind another is not
written until it is the head, then once, at the foot). The store refuses a change of `Parent` or `Id` on a card row. Tests: the contract
shapes plus a reload mid-turn and the sender writing again under a waiting card.

**Pass 4 - the agent's words have one writer (flaw 9).** Streamed words are the rows; the filed answer writes only what was not streamed,
as its own step at the turn's foot, decided at filing time (`chatlog.answered`) - never re-derived at read (`conversation.unsaid` in
`_read` goes). Test: Codex's answer after `end_turn`, a compacted session, a resumed one.

**Pass 5 - "working" is one fact (flaw 4).** One function says what the task's foot is (needs him / at work / at rest); `/conversation`'s
`working`, the header and the rail row all serve it. DELETED: the third reading in `/assistant` (`general.line_state` as a working signal).
Test: the three agree in every state of a press timeline.

## The deletion list (nothing of the old road is left; no draw-time filter replaces it)

| pass | deleted |
|---|---|
| 1 | `Conversation`'s `nodes` / `posts` / `reviews` props and its `one()` picker (`GeneralWorkspace.jsx`); `cardNodes.js` as a source of the chat's cards (kept only for a to-do with no turns); `/assistant`'s `cards` (`card.posts`) as a source of the chat; `cardView.noteRead` (two reads reconciled by which was asked last); TaskPage's `turnCards` |
| 2 | `pagestep.sync` inside `chatlog.catch_up` / `_advance`; `chatlog._land` (read-time placement of the landing card); `landing.js` `landingTurn` and `GeneralWorkspace`'s `landIn` |
| 3 | read-time `after` / `raised` / `stays` / `under` in `chatlog._read`; `chatStream.withCards` re-placing; `_advance`'s `DELETE` of a held card row and its re-put at the foot; the `held` row state |
| 4 | `conversation.unsaid` / `tail` worked out at read time in `_read`; `_said` de-duplication of streamed vs filed words at read |
| 5 | `/assistant`'s `line_state` as a third reading of "working"; the page's own working fallbacks that read it |

## The lock

`tests/contract/test_transcript_append_only.py` (the owner's written OK, 2026-12-06: "yes lock it"): the real routes through a whole task
timeline - his line, a turn with words, steps and a card, a poll mid-turn, his press, a second press, the sender writing again, a restart, a
reload. After every step the transcript is read as the page reads it, and each read must begin with exactly the read before it - the same rows,
in the same order, with the same content - new rows only at its foot; the one change allowed to a row already drawn is the state of a card's
own row, where it stands. It fails on master before these passes and is added to `tests/contract/LOCK` in the commit that adds it.

Each pass: a test in the nearest existing test file that fails on the old code; targeted tests only; for what the page draws a recorded
before/after (`website/browser/recorder.mjs`, the rule-checks runner) showing the chat only grows at its foot; bundles rebuilt
(`npm run build`, `build:demo`); pushed to `design-fix`, never `master`.
