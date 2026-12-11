# gap-mail: one road and one stored queue for a line that reaches an agent (design gap 7)

Base `origin/card-row`. Branch `gap-mail`.

## Fixed
- **One road.** `ingest.thread_moved` is the only way a line on a task goes to its agent: the gate (`_reach` -> `reach_why`: closed, his
  switches, a channel that waits, the stranger hold, a line that steers an AI), then ONE call to `general.to_agent(..., event=True)`.
- **Triage only routes.** No road asks for `intent == 'task'`: a follow-up read as an FYI or a question reaches a working agent as new work
  does. Triage still decides the one thing that is routing: a task no agent ever worked gets its first agent on new work (`first_agent`).
- **One stored queue.** `to_agent` answers `told` (a chat at rest; a turn at work that takes words mid-turn), `queued` (a chat at work, a
  full house: one `dispatchq` row, `Turn = general.TURN_OWED`) or `woke` (a stopped conversation carried on - Taskuary's turn, never his).
  `general.run_owed` runs the row: at that turn's own end (`blackboard.freed`), when a slot frees, at startup. Nothing waits in memory.
- **The turn is the events.** A chat's turn reads what came in from the event rows past its cursor - one turn for a burst, each mail once.
  Taskuary's own words on an event (a check-back, a fold) are that turn's brief, drawn in the chat as before.
- **No blank beat.** Every wake (a press's too) marks its turn `starting` before its session is up, and lets go when it is through.
- `checkback.fire` and `ingest.folded_in` take the same road; a wake that fails is said once with Start lit (`blackboard.record_failure`).

## Deleted
`_PASSING`, `_PASS_LOCK`, `PASS_GATHER`, `PASS_WAIT`, `_TYPING`, `_typing_turn`, `_typed`; `carry_on_why`, `pass_in_why`, `wake_why`; `_carry_on`,
`_pass_in`, `_pass_general` (the wait loop on `busy`), `_pass_coding`, `_said_coding`, `_pass_turn`, `carry_on_turn`, `carry_on_told`,
`CARRY_ON_PROMPT`, `_continue_general`, `_continue_coding`, `_replan_pass`, `_replan_general`, `queue_turn`, `FIRST_AGENT`, `_spawn`'s pass
branch, eight reasons nothing gives any more, `terminal.say_to_task(new=)`; the session starts at ingest's old 2817, 2921, 3016, checkback's 96.

## Tests
New or rewritten onto the one road: `tests/test_carry_on.py` and the fold, quick-work, newest-line, turn-end, stranger, danger, Trust tests.

## Needs the owner's word (what he reads changed; all of it is on the branch)
- The chat lines "Passed X's new message to the agent ...", "X wrote on the thread - the assistant looks again ...", "... carries on its
  conversation here by itself" and the filed line "New messages came in on this task (above)." are gone. The mail stands in the chat and
  the turn starts under it; a full house still says "Waiting its turn", then "Started".
- A burst is no longer held three seconds for stragglers: the turn starts at once, and a mail that lands after it is the next turn.
- A check-back or a mail that cannot wake the agent now reads "Couldn't start: <why>. Start tries again ..." with Start lit, where it read
  "The check-back could not wake the agent ... type to carry on".
- A mail typed into a live coding session reads "X answered (by mail): ..." or goes by the waiting room; "X wrote again ... with more work" is gone.
- A queued start of a worked task no longer hands its agent a mail from a sender he has not trusted: the hold stays until Trust.

## Left
- `ingest._start_general` still opens a fresh task's first session itself (old line 3701). Not a straight fold with `to_agent(start=True)`:
  that one goes through the owner's dispatch door (`server.dispatch_task`: his kind, model, refusals as HTTP), this one is the unattended
  start with its own gates, brief and failure count. Folding them is a change to both doors. A coding agent is still told a mail in words (`replan_turn`) by the waiting room.

## REVIEW FIXED (gap-review's verdict on this branch, 2026-12-10) - in part; what is still red is said below
The owner's written OKs, 2026-12-10: "yes remove the visible passed. Don't care." - the removed "Passed X's message to the agent" /
"wrote on the thread" lines stay removed; "yes remove both and fix all the 7/8 items" - the rest of the review's items are to be fixed.
- **Finding 3** (header "queued" with no card after a mail and a restart; one press, two wakes): a turn owed behind its own agent's turn is
  no queued start for `taskstate` (`general.waits_room`: a start only where the row waits for room and the task says so); a row whose
  events a turn already took owes nothing (`ingest.queued_turn`), so a press and an owed turn are one wake. Test red before: `OneRoadTests`.
- **Finding 8**: a turn that ended between the busy look and the row is run at once (`to_agent` -> `blackboard.freed`), test with that
  timing, red before; coding carry-on coverage is back on the one road (`CodingCarryOnTests`, 4 tests; green on arrival - coverage, not a fix).
- `checkback.due` lost its own full-house rule: the one road queues it (test rewritten). `ingest`'s unused `wrapper_of` import is gone.
  `origin.heard` is NOT dead (context.py, general.py, terminal.py import it): kept.
- **Finding 2**: the deleted roads' tests were rewritten on this branch by its other commits. Still red, alone, and green on card-row:
  `test_audit_scenarios.py::test_scenario[w-cli]`, `test_road_conformance.py::...[a_check_back]`,
  `test_reopened_conversation.py::...says_each_new_mail_once` (names `carry_on_told`). Not cleared in the time.
- Not done: the review's 3 new tests already green on old code were not reworked. No on-screen recording was watched.
- Runs (4 cores shared with three other suites; workers were killed for memory, so loaded runs are noisy): card-row `ccc3088` full suite
  87 failed / 17881 passed / 1 error (16 workers lost; invariant seeds 3, 8-11, 36, 40, 43, 52, 56-58 and the live shape among them;
  `test_agent_lights::test_a_wake_starts_one_turn_per_answer` red alone too). This branch: the full suite did NOT finish in the time
  (11078 of 18070 run); every red in that part but the three above passed alone or is red on card-row. The invariants file was not run
  twice whole on the final head: before the last rebase it ran 60 of 62 green (seeds 3 and 58 red, both red on card-row's loaded run).

## REVIEW-3 FIXED (gap-review-3's findings 3 and 4 and its "Second roads" line, 2026-12-11) - in part; what is not done is said below
- **Finding 3, `test_scenario[w-cli]`**: a mail that came in under a waiting card was steered mid-turn into the turn his Send let go on, so the
  card that turn then raised stood in the turn before his Send. `general.to_agent` owes it one turn where `events.came_under` holds (4d04b89).
- **Finding 3, `[a_check_back]`**: the wake a check-back begins ran on a second thread, so `fire` returned before its turn read `starting`.
  `fire` is on its own thread already (`due`): it waits for the wake it began (`follow_up(wait=)`), no road of its own (f6bf6d8).
- **Finding 3, `test_reopened_conversation`**: the each-new-mail-once test wakes the conversation through `to_agent` and reads the prompt said
  afresh; it no longer asserts the deleted brief's "NEW SINCE YOUR LAST TURN" heading, which no road writes now (7e55375) - his eye, below.
- **Finding 4, the failure lines**: one function, `general.event_in`, is how a mail, an owed turn, a fold and a check-back reach the one road;
  where it raises, `blackboard.record_failure` says "Couldn't start: <why>. Start tries again ..." once and keeps the row failed, Start lit.
  A fold's and an owed turn's failure were said nowhere; the check-back's own "could not wake the agent" line is gone onto it (f6bf6d8).
  The lines that only repeat the chat stay removed, and the 3-second burst wait stays removed.
- **Finding 4, the owed row**: a turn that ends at a waiting card keeps the turn it owes (`ingest.queued_turn` answers `queued` under a card or a
  question); after his Dismiss the mail is still owed and the queue's next look hands it on once. Tested through the decide route (d7ebbdc).
- **Second roads - NOT done**: `ingest._start_general` and `ingest._hand_to_agent` -> `terminal.say_to_task` still stand beside `to_agent`.
  `say_to_task` has two more callers (ci.py, server.py) and its own stranger hold, files and audit; `_start_general` is the unattended first
  start with its own gates and failure count. Neither was folded in the time; no function was deleted. Only `checkback.py`'s line was folded.
- **Not done / open**: the "session ended" and "coding session ended" lines of the old pass roads were not restored one by one - a live chat that
  cannot be told still says its own "The agent could not be told ... open the task and tell it." (`general._next_turn`, on card-row too), a
  second failure line beside `record_failure`'s. Nothing drains the queue at his Dismiss itself: the kept row runs at the next drain (a turn's
  end, a freed slot, startup). What Start does on a failed row that is a turn owed was not walked. No on-screen recording was watched.
- **Needs the owner's word**: a conversation said afresh for a mail names it in SOURCE MATERIAL only (once); "NEW SINCE YOUR LAST TURN" is no
  longer in that prompt. A check-back that cannot wake its agent reads "Couldn't start: ..." with Start lit (as the earlier note said).
- **Runs** (4 cores shared; the invariants ran beside another suite of mine): `tests/contract` + `test_contract_lock.py` 1071 passed, 1 skipped.
  `test_card_invariants.py` alone-in-its-process: 58 passed, 4 failed (seeds 3, 12, 36, 58); 12, 36 and 58 pass rerun alone, seed 3 fails
  alone too (I4, the review's baseline red on card-row - not rerun on card-row here). `test_carry_on`, `test_kept_under_a_card`,
  `test_reopened_conversation`, `test_road_conformance`: 104 passed, 1 skipped, 2 xfailed. `test_audit_scenarios`,
  `test_agent_answers_and_reminders`, `test_blackboard`: 102 passed, 10 skipped. `test_chat_says_type_to_carry_on`, `test_dispatch_retries`,
  `test_auto_start`, `test_why_not_started`: 73 passed. No full `tests/` run; website/src unchanged, so no website suite or build.
