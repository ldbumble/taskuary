# gap-mail: one road and one stored queue for a line that reaches an agent (design gap 7)

Base `origin/card-row`. Branch `gap-mail`.

## Fixed
- **One road.** `ingest.thread_moved` is the only way a line on a task goes to its agent: the gate (`_reach` -> `reach_why`: closed, his
  switches, a channel that waits, the stranger hold, a line that steers an AI), then ONE call to `general.to_agent(..., event=True)`.
- **Triage only routes.** No road asks for `intent == 'task'` any more: a follow-up read as an FYI or a question reaches a working agent as
  new work does. Triage still decides the one thing that is routing: a task no agent ever worked gets its first agent on new work (`first_agent`).
- **One stored queue.** `to_agent` answers `told` (a chat at rest: its next turn now; a turn at work that takes words: steered in), `queued`
  (a chat at work, or a full house: `dispatchq.Turn = general.TURN_OWED`, one row whatever else comes in) or `woke` (a stopped conversation
  carried on, a turn of Taskuary's and never his). `blackboard.drain` runs the row when the turn ends, when a slot frees and at startup, so
  a restart between the mail and the turn loses nothing; a row behind its own agent's turn is passed by while that turn works and needs no slot.
- **The turn is the events.** A chat's turn says what came in from the event rows past its cursor; nothing composes a second copy of the
  mail (`_pass_turn`, `carry_on_told`, the "N NEW LINES" burst). A burst is one turn because the cursor is one.
- `checkback.fire` and `ingest.folded_in` take the same road. A carried-on start that fails is the queue's to say (`blackboard.record_failure`).

## Deleted
`_PASSING`, `_PASS_LOCK`, `PASS_GATHER`, `PASS_WAIT`, `_TYPING`, `_typing_turn`, `_typed`; `carry_on_why`, `pass_in_why`, `wake_why`;
`_carry_on`, `_pass_in`, `_pass_general` (the wait loop on `busy`), `_pass_coding`, `_said_coding`, `_pass_turn`, `carry_on_turn`,
`carry_on_told`, `CARRY_ON_PROMPT`, `_continue_general`, `_continue_coding`, `_replan_pass`, `_replan_general`, `queue_turn`, `FIRST_AGENT`,
`_spawn`'s pass branch; ingest's session starts at the old lines 2817, 2921, 3016 and checkback's at 96.

## Tests
New, in `tests/test_carry_on.py` (`OneRoadTests`, `OneGateTests`): two mails in one poll during a turn, a restart, exactly one turn carrying
both; an FYI on a working task is owed on the row and told when the turn ends; a stranger's mail is held and owes nothing; a check-back takes
the road; every reading reaches the agent with one call; the switches; a full house queues one turn for a burst.
Removed: the tests that pinned the deleted roads by name (see the final report for the count per file).

## Left
- `ingest._start_general` still opens a fresh task's first session itself (old line 3701): it is the `started` road of `first_agent`, the
  workflows and the Assistant, and `to_agent(start=True)` starts through `server._start_new_task` - two first-start roads, not folded here.
- `_hand_to_agent` (answer_to_agent=auto typing an awaited answer into a terminal) still stands beside the road for a line no agent took.
- A coding agent is still told a mail in words (`replan_turn`) through the waiting room, a chat by its events: its cursor is not kept per turn.
- The lines "Passed X's message to the agent" / "wrote on the thread - the assistant looks again" are gone: the mail stands in the chat and
  its turn starts under it. That changes what he reads in the chat; say if a line should come back.
- `terminal.say_to_task(new=True)` has no caller left.
- STILL RED: 59 tests in about 25 other files fail here and not on the base (card invariants seeds among them, flaky on the base too) -
  most pin the deleted roads by name or by their chat lines; none was triaged one by one in the time. Not ready to merge as it stands.
