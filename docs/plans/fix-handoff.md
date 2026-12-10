# fix-handoff: work that lands on a task reaches its agent; a hand-off waits with a hold
Branch `fix-handoff` on `origin/walk-1210`, 2026-12-10. Three findings of the second walk, each a test that failed on the old code.
Nothing an agent is told grew; `tests/contract` and the locked rules are untouched. Package: 3 files, +23 / -24.
## 1. Reopened, nobody home
**Reproduced as a shape, not as his seven tasks** (the walked home was not here): two matrices through the real `ingest_message` (172
cells) carried a worked task's conversation on in every cell but one kind. The dead one: a task an agent HAD worked (a saved session, or a start in its record) whose current run has no conversation to carry on.
`carry_on_why` answered `no_carry`; `first_agent` stood down because "an agent has been on it" (`history or list_runs or
resumable_session`); so the task said "No agent started: no conversation to carry on" - once. `not_started` never repeats a reason,
so every later reopening of that task had no turn and no line: the walk's "reopened, then nothing" on tasks from the walk before.
**Fix, at the one start road.** `first_agent` stands down only for an agent on the task or on its way (`live_agent`, `started`): no
conversation to carry on means one is started, as a fresh task's is (queued in a full house, or said why). `reply_to_agent` sends the
assistant with no conversation down the same road (`_carry_on`). `not_started` says its reason again once the task has come back.
**Tests.** `test_carry_on.py::test_new_work_on_a_task_whose_agent_worked_before...` and `::test_why_no_agent_started_is_said_again...`.
**Triage reading "no new work" already leaves the task closed** (`land_on`'s `kept`, `repeat: same`, an fyi): 12 cells, none reopened.
**Still silent, his call:** new work with `answer_to_agent` off says nothing (a question there says why); a start already queued; a
mail under a card that waits (locked rule 3). **Dead, not deleted:** `live_agent`'s `'run'` (only tests start a run row).

## 2. A hand-off refused, then a duplicate
**Root.** `peers.send` refused `add_to_task` wherever the target's origin read `stranger` - his own task a stranger's mail joined
included - and the asking agent raised its own letter. **Fix.** No refusal. The note is kept on the task and drawn in its chat; on a
task that runs as a stranger's (`origin.stranger`, the one read) it is handed to nobody - `peers.take` answers '' there, for every
road that hands notes over - and the turn his Trust starts reads it; the call answers "its agent reads it once the owner trusts its
sender". Anywhere else it goes by the one road Taskuary's words take (`general.to_agent`): a closed task comes back, a stopped agent
carries on, none yet is started, and under a card that waits it is kept for the next turn.
**Test.** `test_peers.py::test_words_handed_to_a_task_held_for_a_stranger_wait_with_its_hold...`. **This reverses a line of 2026-12-09** ("no turn is started for another agent's note"): a hand-off that started nobody left the reply
it carried owed with nothing running, which is finding 1 again. Its test now asserts the start. Say so if the 12-09 line should stand.
**To check:** a hand-off starts an agent without asking his auto-start switch (`auto_start_ok`), as his own press would; the turn
runs as a turn of his (`follow_up`), so on his own task a stranger joined it runs, that stranger's line still withheld.

## 3. The refusal offered the way round
`wrapup.theirs` answered a reply to a mail on a closed task with "an email to them from this task is kind email with `to`". Deleted:
closed or live, the way on is `add_to_task` with that task, which now brings its agent back (2). `test_answers_mid.py` pins both.

## Tests
- Files touching carry-on, reopening and starts (with `tests/contract` and the lock): 2,527 passed; one error, green alone.
- Files touching peers, replies, email cards and `to_agent` (197, same extras): 6,719 passed, 6 failed - four pass alone, two are
  red on the base too (`test_origin_doors`, `test_agent_history_search`, both named in fix-owed.md).
- `tests/test_core_simple_spec.py`: see the commit that follows this one.
- Not run: the full suite, the website, the browser walks, a live CLI or model.
