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
New or rewritten onto the one road: `tests/test_carry_on.py` (`OneRoadTests`, `OneGateTests`, `WhatTheOldRoadsPinnedTests`), the fold, quick-work,
newest-line, turn-end, stranger, danger and Trust tests. tests/contract and the lock untouched. See the final report for what is still red.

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
  start with its own gates, brief and failure count. Folding them is a change to both doors.
- `_hand_to_agent` (answer_to_agent=auto typing an awaited answer into a terminal) still stands beside the road for a line no agent took.
- A coding agent is told a mail in words (`replan_turn`) by the waiting room, a chat by its events: a coding task keeps no cursor per turn.
