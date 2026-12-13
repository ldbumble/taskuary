# Follow-through by id | items 3 and 4 of the design review, 2026-12-13

Two fixes from [browser-agent-gaps.md](browser-agent-gaps.md) ("Settled after the Codex review"): an owed ask is closed only by
evidence tied to its own request (rule 1, identity never a match), and every check-back is delivered, once (rule 3, durable delivery).
Only `taskuary/owed.py`, `taskuary/checkback.py` and their tests changed. Nothing was added to what any agent is told.

## The owner's rulings these follow

Owed means someone still waiting on him: a direct question to him, unanswered on every channel, on an open task, or a promise he made
that nothing delivered. It lives on its task, and the task's agent reads it. No read-in of history. Taskuary's own voices (Assistant,
Advisor, routines, reports) and automated senders never open an ask. His Mark done or close resolves the task's asks, as his no.

## Item 3: an ask closes on evidence for that request

**Before.** `owed.went` and `owed.sent_to` closed every earlier ask of each person a message went to. `_answered` did the same in reverse
for an ask read in late, and also went through the ledger's `sent` rows by person. A chat line with no addresses closed every ask on its
conversation. So a reply to Erin on task A closed her ask on task B, and one "thanks" closed two asks in a thread. `promised` merged any
promise from Sent into a card's promise to the same person and task within a day.

**Now.** One function decides what a message answers (`_answers`), and `went`, `sent_to` and the late read-in all call it:

- **Identity first.** `_source` finds the message being answered: the card's review (`channels.record_sent` meta `review`, which gives
  the review's `AnswersMid`/`MessageId`), a quote (`reply_to.ext`), or the In-Reply-To (the last of `refs`). When that message is an ask,
  only that ask closes.
- **The thread is only supporting evidence.** When a message names no ask, it closes the one open ask of each recipient on its own
  thread. An addressless chat line closes the one open ask on its chat. If there are two, the case is ambiguous and both stay open.
- **Things that close nothing:** a draft, an approval, a send whose receipt never came, a send that names no card (`sent_to` without
  `rv<id>`), and a line only inside Taskuary (`INSIDE`: own, report, assistant). These channels also never open an ask.
- **Owner resolution is separate from delivery.** His close is read from the close's own record (`outcomes` `task.closed` with his
  actor, after the ask) and recorded as `ClosedBy='owner'`. It never counts toward `closed_loop`, and the task's promises stay owed. An
  agent's own close resolves nothing. Reopening the task brings no resolved ask back.
- **A card's promise absorbs only its own Sent copy,** found through the copy's `review` meta. Any other letter to that person on the
  same day is a separate promise.

**Tests** (`tests/test_owed.py`). Each failed on `origin/master` and passes now:

- `test_a_reply_on_one_task_leaves_the_same_senders_ask_on_another_open`
- `test_two_asks_in_one_thread_close_one_by_one_by_what_each_reply_answers`
- `test_a_delayed_sent_copy_closes_only_the_ask_it_answers` (reverse arrival order, plus a copy whose In-Reply-To names its ask on another thread)
- `test_a_draft_a_failed_send_and_taskuarys_own_lines_close_nothing`
- `test_two_different_promises_to_one_person_on_one_day_are_two`
- `test_his_mark_done_resolves_the_tasks_asks_as_his_no_and_keeps_its_promises` (replaces `test_closing_the_task_closes_none_of_its_rows`)
- `test_nothing_of_the_past_is_read_in` (replaces `test_the_old_promise_lines_and_open_asks_are_read_in_once`)

`test_a_cards_send_answers_the_message_it_answers` pins the card road. Two older tests were updated, and each says why in the test:

- `test_pending_said_to_the_reporter...` now raises a real card, because `sent_to` closes through the card's review rather than the person.
- `test_the_card_read_again_from_sent...` now gives the copy its card's `review` meta, the same meta `record_sent` writes.

**Deleted:**

- the person match in `went`, `sent_to` and `_answered`
- `_answered`'s fallback through `ledger.rows(kind='sent')`
- `promised`'s person-and-day window
- `migrate`'s read-in of the open asks, promises and `learned_line` lines from the last 30 days, with `MIGRATED`, `_ADDR` and `re`

## Item 4: every check-back comes due, once

**Before.** `owed._keep` set a promise's day only when the task had no check yet, so a promise due tomorrow lost to an existing seven-day
check. `checkback.due` cleared `CheckBackAt` before spawning `fire`. A start that failed lost the check. A reschedule between the
`SELECT` and the clear was wiped.

**Now.** Each task has a schedule (table `checkback`) with one row per reason:

- `agent`: the agent's own check, one at a time, replaced by its next `check_back`
- `o<OwedId>`: each open promise's day (`owed._keep`)

The task's `CheckBackAt`/`CheckBackWhat` always hold the earliest row, which is what the chip and every reader of the task see. The
schedule is recomputed:

- **On delivery:** `owed._close` drops a promise's row when the promise is delivered or put down.
- **On cancel:** his × removes the check shown, and the next one is shown.
- **On reschedule:** the row for that reason is replaced.
- **On restart:** the table is durable.

A check-back written on a task that has no schedule (from before this change) is adopted as the agent's own.

`due` handles at most one occurrence per task per tick, the earliest:

- The trust gate (no promise check on a stranger's task, `owed._keep`), the daily budget gate (`brainroute.auto_held`) and the waiting-card gate (`cardqueue.row_over`) are unchanged.
- **Claim:** it takes the occurrence with a conditional `UPDATE ... WHERE TaskId, Reason, At, What, Claim IS <as read>`. A reschedule
  made in between wins.
- **Hand-off:** it goes by the same road as before (`fire` → `general.event_in` → `to_agent`).
- **Retire:** the row is deleted only when the road accepted the turn, and only if the row is still the one that was claimed. If the
  road answers `failed` or raises, the claim is released and the check is due again at the next tick.
- **After a crash:** a claim left by an earlier run of the app (`BOOT`) is read first. If the task's queued turn already carries its
  words, it is retired without a second hand-off. Otherwise it is handed over again.
- A check firing never closes a promise.

**Tests** (`tests/test_checkback.py`, new). The first four failed on `origin/master`. The waiting-card test passed there and stays as a
guard.

- `test_two_promises_out_of_order_come_due_earliest_first_each_with_its_reason`
- `test_a_hand_off_that_fails_stays_due_and_the_next_tick_hands_it_over_once` (raised, and answered `failed`)
- `test_a_reschedule_between_the_read_and_the_claim_survives` (before the claim, and during the hand-off)
- `test_a_replay_after_a_crash_runs_once` (stopped before the hand-off; stopped after the turn was queued)
- `test_a_waiting_card_keeps_it_due`
- `test_his_cancel_takes_the_one_shown_and_a_restart_keeps_the_rest` (also: Let it go, then reopened, fires nothing stale)

**Deleted:**

- the clear-before-dispatch in `due`
- `_keep`'s "only when none is set" (`not checkback.of_task(t)`)
- `set_check`'s comparison against the task's single field

## What these limits leave, and what is outside these files

- The replay guard reads the dispatch queue, so it covers a turn that was **queued**. A turn steered into a live session, or one that
  woke the agent, and then lost to a crash before retirement is handed over again (at least once). The receiver has no key to drop a
  duplicate. Closing that gap belongs in `general.to_agent`, which is outside these files.
- `sentjudge.kept_done` now does the same job as `owed._close` → `checkback.drop`. It does no harm, but it is dead weight for its owner
  to remove.
- The owner ruled out a home list, the rail, and a Not owed button. Those are still in `server.py` (`/api/owed`,
  `/api/owed/{id}/not-owed`), in `assistant.py` (`not_owed` on the Advisor's line) and in `owed.opening`, and they are for the owners of
  those files. `owed.migrate` now reads nothing; the call to it at server start can go.
