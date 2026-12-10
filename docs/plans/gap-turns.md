# gap-turns: design gaps 5 and 8 (2026-12-10)
Branch `gap-turns` on `origin/card-row`. The owner (2026-12-10): "yes remove both and fix all the 7/8 items".

## Fixed (gap 5: Taskuary no longer speaks, asks or starts for a turn)
- **A turn's end reads nothing into its words** (`turnend.file`): no ask parsed from marker text, no sign-in raised off a browser left on a
  password page. `ask_owner`, `hand_over` and a card's own call are the only ask roads. A turn's words are its answer, tags out (`selfclose.for_screen`).
- **The marker road is gone**: `general.marker_lines` (the how-to told to tool-less sessions), `_file`'s prose->cards (reply, draft, withdraw,
  attach, show, tick, propose, done), every `selfclose` marker parser and `*_LINE`, `asks_in_words` (Codex's ASK seed line and its Stop hook
  read), `acp`'s `carried`, `codingchat._worded`'s marker read.
- **`retry_turn` is gone**: no clock starts a turn on Taskuary's own words. A chat turn that waits on his setup says so once; the press that
  mends it (Set up, Install, Try again) starts it by the one road (`general.again`); a coding start still waits in the start queue. `taskstate.retrying`, the rail's and header's retry
  branches, `retryTurn` in the payload, `RETRY_TURN`/`RETRY_ASK` deleted; old `Turn='retry'` queue rows are dropped at start.
- **No check-back the agent never set** (`sentjudge.keep_on`): a promise kept on a task sets its due day and a note, nothing wakes its agent.
- **The report is the agent's last words** (`wrapup.report_from_transcript`): no model writes it or judges the outcome; the two prompts and
  the model-judged "asks to move" ending (`moves`, `asks_to_move`, `move_question`) deleted.

## Fixed (gap 8, part)
- **A CLI log's tool rows are keyed by the CLI's own tool-call id** (`sessionrecord` carries it, `chatlog.steps_of` keys `call:<id>`); the
  memo is written only after the row is; a fresh process reads which rows the log already holds, so a replay equals the unbroken run.

## Tests
- `tests/test_turn_end_roads.py::test_a_turn_ending_on_marker_text_or_a_password_page_raises_nothing_and_reads_done` (every road).
- `tests/test_chatlog.py::test_a_cli_log_killed_mid_way_and_replayed_is_the_unbroken_run_and_a_call_is_keyed_by_its_own_id`.
- Tests that pinned the deleted roads were deleted with them (82 tests in 31 files); the wait-for-setup, peers and failure tests adapted.

## Left (not done here - honest list)
- **BLOCKED, needs the owner: the side-model reply draft stays.** `responder.draft_reply` / `draft_for_review` / `draft_for_message` have one
  product caller, the stale Send's refresh (`server.press_review`), and the locked
  `tests/contract/test_his_edit_is_what_goes_contract.py::test_a_draft_refreshed_under_his_send_...` pins that refresh ("I refreshed it",
  the new draft beside his). Removing it means changing that test and LOCK - his to OK. The removal itself is -330 lines, tried and reverted.
- `GeneralSession._file` keeps an unused `paths` argument and `queue_retry` a default `agent`: two locked contract tests call them so.
- **One `chatlog_task.State`** read by every surface, and deleting `chatlog.rest`'s close of a live turn and the ~ten "at work" functions.
- `handraise.tick`'s screen question -> request; `browserview.left_on_signin` (no product caller now, but `tests/contract/` calls it).
- Gap 8's stored cursor per session, the card finding its call by id (`_call_of` is still "the newest open one"), and the second writer of
  the agent's words (the filed answer and its text diff).
- Website (no src touched, no build): `TaskPage.jsx` still reads `queuedRow.retryTurn` / `setupWait` / `stopTries`, always falsy now.
## Net
`git diff --shortstat origin/card-row...HEAD`: 57 files, +217 -1621 (product: 22 files, +84 -585; the rest is tests of the deleted roads).
