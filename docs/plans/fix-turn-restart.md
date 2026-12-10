# fix-turn-restart: a job ended unmet began a second turn that said it all again

Branch `fix-turn-restart` off `merge-1209`. The shape: an AI card over ACP (Codex), 2026-12-09. His one line asked for work
the agent could not reach. It wrote its closing words (three bullets), called `end_turn {nothing_left: false, on_you: [3]}`,
the turn's row closed, and ~3 s later - nothing new from him - a second turn began on a session opened again and asked him
the same three things through `ask_owner` (`found` + the question). The same facts stood three times.

## 1. What started the second turn, and why the session opened again

- **The wake: `taskuary/turnend.py:62-82` (`owes`), called at `turnend.py:55` as the turn is filed.** Since 2026-12-09 it woke
  the agent not only over what is owed (a card he wrote past, a mail nothing answered) but also where `nothing_left` is false
  and `agenttools.unlit` (`agenttools.py:1980`) reads nothing lit: it wrote an `owed:` wake note, `start()` put up the row
  (`turnend.py:203` -> `chatlog._ahead`, `chatlog.py:679`: the `'ahead': true` row seen), and `general.to_agent` ran the turn.
- **The same fact had already been told**, in that very `end_turn`'s answer (`agenttools.py:1816`). Two roads carried one fact:
  the call's answer, then a wake. The agent ended on the first; the second gave it nothing new to act on, so it restated.
- **The re-open: `taskuary/agents.py:1614-1615` (`_acp_sig`).** Part 6 of a kept ACP conversation's launch signature is
  `found_on(task)` - the tools `find_tools` named or a call by name listed (`agenttools.py:443`, `:2602`). The agent found a
  tool in turn 1, so the signature differed at the next turn and `clipool._stale` (`clipool.py:459-461`) closed and opened it:
  "its launch settings changed (part 6)". By design since 2026-11-30 - it happens on ANY next turn after a find, not only here.

## 2. The one end, and the fix (built)

By the rules: a wake needs something new (locked rule 3: the job wakes it - after a press, an answer, a failure); here nothing
came in. The locked contract already says what this end is (`tests/contract/test_nothing_owed_left_unsaid_contract.py:57-64`):
`end_turn` with its job unmet and steps on him is KEPT, and the task reads waiting on him with those steps - never "agent done".
And every answer says the way on, so `end_turn`'s own answer keeps `unlit`'s fact and next step, once.

- **`taskuary/turnend.py` (+7 -7): the wake over `unlit` is deleted from `owes`.** It wakes only over what is owed
  (`agenttools.owed`), as before 2026-12-09. One turn, no second row, no re-open in this shape; told once, in the call's answer.
- **`tests/test_turn_end_roads.py` (+23 -11):** `test_a_turn_that_ends_its_job_unmet_with_its_steps_on_him_ends_once_on_every_road`
  replaces the test that pinned the wake. Same order as the run - his line, its words, `end_turn`, the turn filed, a beat - on
  all four roads: told once in the answer, nobody woken, the end reads `done`, no turn at work or on its way, no wake note kept,
  the task waits on him with the three steps. Fails 4 of 4 on the old code, passes 4 of 4 on the new.
- **`tests/test_turn_summary.py` (+1 -2):** a mock that stood in for that wake is gone.

Run: `tests/test_turn_end_roads.py`, `test_turn_summary.py`, `test_wrap_open_question.py`, `test_taskstate.py`, `tests/contract`,
`test_contract_lock.py` - 1107 passed. One contract test, `test_his_words_contract.py::test_his_words_start_every_task_from_any_item`,
failed once in that run and 1 in 3 runs alone on untouched `merge-1209` too ("the AI chosen for this is not available"): a
flake of the base, not this change - not touched (locked).

What he sees now for this shape: the agent's words, then "For you to do" with its steps, the task waiting on him. One turn.

## 3. For his OK - not built

**A. Should this end be one question card instead of words?** Rule 1 says a thing only he can give is one question in the task.
Today the agent's natural call (`end_turn` with `on_you`) leaves the steps as words, and `end_turn` only tells it so after its
closing words are written. To make the end a card, `end_turn` would have to REFUSE such an end (as it does over a card never
answered, `agenttools.py:1815`), so the agent asks in the same turn. That changes the locked contract test above (it must be
"kept") and what he sees (a question instead of "For you to do"). Recommendation: yes, but only with B, or the words repeat.

**B. `found` that repeats the turn's own words.** `found` exists for an agent held at a card with nothing said
(`agenttools.py:1242-1245`). Where the same turn already wrote those words, `found` draws them a second time above the card.
The fix would be in what the card call is told or keeps (`card.raising`), not in the drawing - it needs his word on which of
the two stands. Still reachable today: told "nothing moves it on" in `end_turn`'s answer, an agent may ask in the same turn.

**C. The session opening again after every find (`agents.py:1615`).** Added because 8 of 17 Codex ACP sessions never listed a
found tool again. Since then a found tool runs through `find_tools` with `run` on a session that never listed it
(`agenttools.py:382-386`), and a tool called by name runs unfound. Taking `found_on` out of the signature would save one cold
start on the turn after any find. It changes speed, not what he sees, but needs a measured Codex walk first - not done here.
