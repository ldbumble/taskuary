# Two calls of one response: the second does nothing (locked rule 3)

Branch `fix-parallel-hold`, off `merge-1209`. 2026-12-10.

## The shape
One model response, two tool calls in flight: (a) `propose` a command's card, (b) a typed write (an issue saying the
command had run). (a)'s card waits; (b)'s card was kept behind it; his no to (a) drew (b); his yes filed a false issue.

## Why it happened
- The hold was a look, then a filing, as two steps. `agenttools.call` asked `on_him` on its way in
  (`taskuary/agenttools.py:723`); the card is filed much later, in `proposals.queue` (`taskuary/proposals.py:1013`).
  A call that looked before the first card was filed went on and filed its own - cardqueue kept it behind (rule 8's
  road), and `held` then waited at it as if it were a call of its own.
- A second call that arrives AFTER the first card is filed was already refused (probed: both `github_issue` and
  `run_system` answer "card rv1 waits for his press"). Only the order "look, the other files, then file" leaked.
- A `propose`-kind second call leaked in every order: `on_him` lets a card call through (`agenttools.py:773`), by design,
  so that a card behind another road's card still queues.
- Every Taskuary tool, on every road (MCP for his Claude and Codex CLIs, Codex/OpenCode over ACP, the API loop), comes
  through `agenttools.call`, so one fix serves them all.

## The fix (+103 / -29 in 5 files, 33 of the + a test)
- `taskuary/presswait.py:139-166` - `calling` (one tool call, from its start to its answer, registered while its turn
  is at work), `alone` (raises `Waits` where another call of that turn has a card that still waits).
- `taskuary/proposals.py:1009-1013` - the look and the filing are one step, under the store's lock: `alone`, then
  `add_review`. The loser files nothing: no card, no comment, no audit row.
- `taskuary/agenttools.py:723-752` - `call` runs inside `calling`; `Waits` is answered by `card_waits`, the one sentence
  `on_him`'s refusal already used. `taskuary/remotemcp.py:107` now calls it too (its copy of the sentence is gone).
- Rule 8 is kept: a card no call of a turn at work waits at (another road's, a turn that ended, a restart) is behind
  nobody's hold, and the next card queues behind it as before. One call's `items` / `networks` are one call, untouched.

## Tests
- New, fails on the old code and passes now: `tests/test_bulk_card.py:768`
  `test_two_calls_of_one_response_are_one_card_and_the_second_does_nothing_and_says_so` - the second call is past its
  look when the first card is filed; it is answered "waits for his press", files nothing; his no leaves nothing to
  press; the next call then raises its card as ever.
- `tests/contract` + `tests/test_contract_lock.py`: 1009 passed, 1 skipped. Nothing locked was edited.
- 3714 passed across every test file that touches the hold. 15 fail the same way on `merge-1209` itself, without this
  change (`tests/test_core_scenarios.py` x13, one each in `test_acp_coding.py`, `test_big_task_opens_fast.py`).

## One thing that now reads differently - say if it is wrong
On a road whose calls do not block (a code cell that answers "running"), a `propose` made while a card of the SAME turn
waits used to be kept behind it; it is now answered that the card waits and files nothing, as rule 3 says of "every
call of that turn". The locked test that passes through this (`tests/contract/test_agent_job_contract.py:463`) still
passes - it asserts what is on his screen - but its comment says "kept behind the one that waits". I did not read rule 3
and rule 8 as in conflict, so nothing was held back for a question.

## Not built (found, same shape, other door)
- The CLI's OWN tools - a shell line, an edit, an outside MCP tool - look at `gate.tool_call` (`taskuary/gate.py:324`)
  and file through `shellgate.check` (`taskuary/shellgate.py:738`), `gate._mcp` (`gate.py:281`) and
  `browsergate` (`browsergate.py:1149`). Same two steps, same window: one that needs his press, in flight as a card of
  that turn is filed, is still kept behind it. Those roads ignore `queue`'s answer and already hold a wait token by
  then, so closing it there is a change of its own; `presswait.alone` is the check they would call.
