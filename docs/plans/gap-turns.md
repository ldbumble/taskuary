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
- Tests that pinned the deleted roads were deleted with them (83 tests in 32 files); the wait-for-setup, peers and failure tests adapted.

## Left (not done here - honest list)
- `GeneralSession._file` keeps an unused `paths` argument and `queue_retry` a default `agent`: two locked contract tests call them so.
- **One `chatlog_task.State`** read by every surface, and deleting `chatlog.rest`'s close of a live turn and the ~ten "at work" functions.
- `handraise.tick`'s screen question -> request; `browserview.left_on_signin` (no product caller now, but `tests/contract/` calls it).
- Gap 8's stored cursor per session, the card finding its call by id (`_call_of` is still "the newest open one"), and the second writer of
  the agent's words (the filed answer and its text diff).
- Website (no src touched, no build): `TaskPage.jsx` still reads `queuedRow.retryTurn` / `setupWait` / `stopTries`, always falsy now.
## REVIEW FIXED (2026-12-10, on `origin/card-row` ccc3088 merged in)
REVIEW FIXED - the review's DO NOT MERGE on this branch (docs/plans/gap-review.md on `gap-review`), finding by finding. The owner's written
OKs, 2026-12-10: "yes remove both and fix all the 7/8 items" (retry_turn and the side-model reply drafts go, the stale Send's refresh
included; a contract test that pins only those may change its internals, never a rule's words) and "yes remove the visible passed. Don't care."
- **Finding 4 - no turn Taskuary starts by itself; the setup wait is stored.** A sign-in found again by the background recheck
  (`agents.recheck`, `agents.answered`) reached `harness.ready_again` -> `general.again` and told the agent he had pressed Try again: that call is
  gone from `agents.record_cli_test`. The wait lived in `harness.WAITING` / `harness.WHY` and, for a chat turn, `sandboxsetup.WAITING` - memory,
  lost on a restart: now one stored record, `general.setup_waits` (setting `setup_waits`: task -> what it waits on, its line; read once a process,
  written through), let go as a turn begins. What starts a waiting turn is his press alone, once (`general.mended`): Test on the CLI's card,
  Install / Update landing, Set up (`sandboxsetup.build(pressed=True)`); a wall found up at launch starts nothing. Locked rule 4 holds by the one
  line the failed turn says + Try again under it + the press that mends it; a coding start still waits in the stored start queue (`queue_retry`).
  Tests (red before, green after): `tests/test_brainroute.py::test_a_sign_in_found_again_behind_a_read_starts_no_turn_and_his_test_starts_the_one_that_waited_once`,
  `tests/test_sandboxsetup.py::test_a_start_that_waits_for_the_wall_is_queued_says_why_in_one_line_and_starts_at_his_set_up` (the restart in the middle:
  memory cleared, the wait read back from the store), `tests/test_peers.py` (the stuck sender still hears once, off the stored wait).
- **The side-model reply writers are gone** (was "BLOCKED" here): `responder.draft_reply` / `draft_for_review` / `draft_for_message` and all only
  they used (-440 lines), `promptmap`'s reply-writer section and `--prompts`' help. `server.press_review` under a thread that moved: nothing
  sent, what arrived shown (`interrupt.latest`, triage's note, his words kept in his box), the card pinned to the thread he has now seen so his
  next press sends exactly what it shows; no `draft` / `refreshed` in the answer. A rewrite is the task's agent's own new card (rule 11; Redraft
  is his ask to that agent). A review with no task is pinned to its conversation's newest message, as the old refresh pinned it.
- **Finding 1 - the contract suite is green.** `_file`'s `paths` and `queue_retry`'s default `agent` were already back on this branch (their two
  contract tests untouched). ONE contract test changed, under the OK above: `tests/contract/test_his_edit_is_what_goes_contract.py` -
  `test_a_draft_refreshed_under_his_send_is_said_only_where_one_was_written_and_never_over_his_words` (it patched `responder.draft_reply` and
  pinned "I refreshed it" + the redraft written over the card) is now
  `test_the_thread_moved_under_his_send_nothing_goes_nothing_is_written_over_the_card_and_his_next_press_sends_what_it_shows`: stale, nothing
  sent, the draft untouched, what arrived in the answer, his words kept, his next press sends what the card shows. No rule's words changed
  (CLAUDE.md, agents.md untouched). `tests/contract/LOCK` rehashed with `python tests/test_contract_lock.py`: that one line differs.
- **Finding 2 - the tests of the deleted roads.** Deleted with their road: the writer's own tests (its prompt, voice, NO REPLY, NEEDS, WHY,
  FILES PROMISED, pictures, by-recipient lines, pinning what it read: `test_reply_voice`, `test_no_reply_is_the_writers_call`,
  `test_drafter_knows_the_task`, `test_feedback_ask_is_answered`, `test_files_promised` whole; single tests in ~30 more files), the two
  "a turn ended on a login form raises the sign-in" tests, the mark-refusal "heard" tests (`proposals.unheard` had no reader). Kept and moved to
  the surviving road: ~45 tests that only stubbed or guarded the writer (the stub is out, what they guard stays); the envelope and stale-gate
  tests file the draft as the store does (`tests/test_reply_envelope.py::drafted`); the interrupt tests assert the new stale answer; the
  greyed-card test asks by its card (`proposals.asks_card`), not a marker; the write-up tests hold the job where it files the session; the prompt
  map tests show two prompts; a CLI log's tool row carries its call id.
- **Dead code.** `proposals.strip`, `proposals.unheard`, the `unheard` mark and `queue`'s flag, `BLOCK`; aiusage `'draft.reply'` / `'summary.report'`.
  NOT removed, and not dead: `proposals.collect` / `MARK` - a coding session's wrap (`wrapup.wrap`) still reads the mark, behind the owner's own
  switch "Agents may propose actions" (`proposals_enabled`); removing a switch he sees is his to OK. Asked, not done.
- **The review's "4 removals untested"**: retry_turn (no clock, no dispatch row: `test_sandboxsetup`, above), the check-back nobody set
  (`tests/test_goals_promises.py::test_a_task_no_agent_works_gets_the_day_and_a_note`), the report as last words
  (`tests/test_batch_session_end.py`), the marker road and the unasked sign-in (`tests/test_turn_end_roads.py`), the refresh (the contract test).
- **Left, honest:** `server.press_review` and `verdicts.decide` each answer a stale Send (two roads, one fact); `outbox.draft_message` (a new
  email's writer) and `store.set_review_draft_needs` / `DraftNeeds` still stand; `harness.ready_again` after an install Taskuary began itself
  (`harness.where`) still starts what waited - a queued start retried (rule 4), but told as his press; the website still reads `interrupt.refreshed`
  (always empty now; no src touched, no build). No on-screen recording was made.
- **What was run, and what was not (the 90-minute limit cut it; the machine ran three suites at once and killed workers for memory):**
  - `tests/contract` + `tests/test_contract_lock.py`: **1071 passed, 1 skipped, 0 failed** (on the tree before the last merge of `origin/gap-turns`,
    which touched no contract file).
  - `tests/test_card_invariants.py`, whole file: first run **2 failed, 60 passed** - seeds 3 and 17. Seed 3 fails alone on `origin/card-row` too;
    seed 17 is one the review lists as card-row's own under load, NOT rerun alone here. The second run was started and had not ended.
  - The full suite (`pytest -n 8`, 18004 collected) was started on this tree and had NOT finished at the limit; workers died for memory
    under it ("node down"), so its reds are not a clean list. Read as it stood: 86 ids red in its log. Of those, the ones this branch
    caused were fixed after they ran and rerun green alone (the interrupt, chat-freshness, prompt-map, sign-in, show-line, write-up,
    session-record and greyed-card tests named above); about 30 others were rerun alone and passed (load); the rest were NOT all rechecked - a last
    rerun of every red alone was started and did not finish.
  - NOT DONE: a clean full run to the end, the second invariants run, and so the bar "zero new reds vs card-row" is NOT proven.
- **card-row's own reds** (`origin/card-row` ccc3088, full suite under the same load: 87 failed, 1 error, 17881 passed, 87 skipped, 26 xfailed).
  Confirmed red alone on a clean card-row checkout here: `test_agent_lights::test_a_wake_starts_one_turn_per_answer`,
  `test_ideas_triage::...only_a_change_wakes_the_agent`, `test_realloop_presses` (2), `test_browser_done_is_a_press::...his_im_done`,
  `test_chat_ready::...done_until_typed_to_again`, `test_latest_wins::test_a_letter_filed_while_his_line_still_waits...`,
  `test_conversation_list::test_a_reply_card_he_writes_past_greys_in_its_place...`, `test_card_invariants[3]`, and the locked
  `processing/test_presses_count_statements` (approve 98 of 86, send 201-207 of 197; the same counts on this branch) with
  `processing/test_load_reads_once`. Its invariant seeds red in that full run: 3, 8, 9, 10, 11, 36, 40, 43, 52, 56, 57, 58 and the live-shape test.
- **Also on this branch, not this session's work:** commit f139674 (another session, pushed meanwhile) - it deleted the last marker test, edited
  `tests/test_every_card_kind.py`, `tests/test_road_conformance.py`, a comment in `taskuary/clis.py` and one line of this doc; merged here, with
  the greyed-card test kept (rewritten to ask by its card) where it had deleted it. Its three test files were not rerun after the merge.
## Net
`git diff --shortstat origin/card-row...HEAD`: 57 files, +217 -1621 (product: 22 files, +84 -585; the rest is tests of the deleted roads).
## REVIEW-3 FIXED (2026-12-10, `origin/integrate` 6c0a8d8 merged in)
- **Finding 2 - one road for a start that cannot happen now.** `general.queue_retry` keeps a start he asked for that waits on his setup (the
  wall, an AI card's harness, a CLI's sign-in) as ONE stored row in the start queue, a chat's turn (`Turn` `SETUP_TURN`) and a coding start
  alike, with what it waits on (`dispatchq.WaitsOn`). `general.setup_ready` makes the rows it fits due and drains: `sandboxsetup.ready_again`
  (his Set up, or the wall found up at a launch - the `pressed` flag is gone) and `harness.ready_again` (an install or update landing, his Test,
  a sign-in found again) both call it. The chat's start (`general.retry_turn`) is told the fact `SETUP_FACT`, never "he pressed Try again"; a
  full house keeps the row; a start refused at the retry is the queue's failed start (`blackboard.record_failure`: one line, Start lit).
  Deleted: `general.setup_waits` / `setup_wait` / `mended` / `wait_for_setup`, the stored `setup_waits` setting's writer, the press-only chat
  road, the Test route's own call. `again` is his Try again alone. Tests (red before, green after):
  `tests/test_sandboxsetup.py::test_a_chat_start_that_waits_for_the_wall_is_one_stored_queued_start_retried_when_the_wall_is_up_and_never_dropped`,
  `tests/test_brainroute.py::test_a_sign_in_found_again_makes_the_start_queued_on_it_due_and_no_agent_is_told_he_pressed`, `tests/test_peers.py`.
- **`wrapup.wrap` reads no marker from a transcript** (`tests/test_explicit_completion.py::...test_a_wrap_reads_no_card_out_of_the_transcript`).
  `proposals.collect` has no product caller now and stays: four test files file their cards through it. Not deleted.
- **The page's dead `retryTurn` / `stopTries` / `setupWait` reads are deleted**; a chat's queued start draws as `QueuedStart`. The server's
  `retryTurn` key, which integrate had re-added, went in the merge. No new page test (deleted code); the bundle is rebuilt.
- **Restored tests**: `tests/test_chatlog.py` (a card under his newest line; a turn's end before its words - both without the marker ask) and
  `tests/test_mailbox_identity.py::test_a_card_signature_wins_and_a_blank_one_keeps_the_global` (`signature_for`). All pass, no code change.
- **The merge.** `tests/contract`, `LOCK`, CLAUDE.md, `agents.md`: integrate's, verbatim (the rename is dropped; the stale Send answers
  `out['latest']`, `server.press_review`'s hunk is integrate's). general / harness / peers / sandboxsetup / blackboard: this branch's one road;
  integrate's re-added `RETRY_TURN`, `RETRY_ASK`, `retry_ask`, `harness.WAITING` folded into it, `taskstate.retrying` and `funnel` read
  `SETUP_TURN`. `tests/test_approval_interrupt.py`: integrate's, its patches of the deleted writers out; `tests/test_chat_freshness.py`: this
  branch's, reading `data['latest']`; test_chatlog, test_peers, test_sandboxsetup: this branch's. `taskuary/pressroad.py` is gone as on integrate.
- **Two things the locked contract made the code keep, for the owner's eye:** `sandboxsetup.WAITING` (a memory set the locked tests read; the
  stored row is what is retried) and `responder.draft_reply = None` (the locked stale-Send test still patches that name; no writer stands there).
- **NOT DONE:** `outbox.draft_message` (a routine's email step, `flow._draft`) still has a side model write the email. Handing it to the run
  task's agent makes it that agent's card, so a routine's "Always approve this step" email would stop going unpressed (locked rule 9): his word
  is needed, and it was not started. A chat start retried on the clock while its setup is still missing fails again and says its own line
  each try, as a coding start's retry does silently - not changed.
- **Ran, after the merge:** `tests/contract` + `tests/test_contract_lock.py`: first run 3 failed of 1072 (the two things above), fixed, those
  files and the lock rerun green (93 passed) - the whole contract suite was NOT rerun after that fix. Touched and conflicted files
  (test_sandboxsetup, test_brainroute, test_peers, test_approval_interrupt, test_chat_freshness, test_one_status, test_explicit_completion,
  test_mailbox_identity, test_pressroad, test_funnel): green; `tests/test_chatlog.py` green before the merge, NOT rerun after it.
  `website`: `npm test` 2151 pass, 0 fail; `npm run build` done, bundle committed.
- **NOT RUN:** `tests/test_card_invariants.py` (no seed, on any tree of this session), the full suite, any on-screen recording.
