# core-simple: the agent's own loop runs the turn

The owner's ruling, 2026-12-09: "It says things but doesn't do them. It says duplicate things. It says it can't do something but it can.
For approval to delete something it asks 20 times." - "we should never ever have that ... that's bad design." - "yes remove all of it."
Branch `core-simple`, on `origin/merge-1209`. The independent spec is [core-simple-spec.md](core-simple-spec.md).

## What was deleted

Taskuary ran the agent's turn from outside it. That second system is gone, on every road (an AI card over ACP, Claude and Codex CLI):

- **The end ritual**: the `end_turn` tool, the turn summary it wrote (`about / did / on_you / nothing_left / held / retry`), every
  reader of it (the page's three-part block, "you did:" history lines, Mark done from "nothing left", the rail's "job not met"), the
  task name, corrections and check-back that rode in it, `templates/prompts/hooks-ended.md`.
- **The judge and the self-wakes**: `hooks.judge_ended` and its prompt, `general.WAKE / SILENT / could_not / woke_for_silence`,
  `Session.wake` on both session kinds, `turnend.owes`, the "owed" notes, `agenttools.unlit / owed / aside / left_open / on_screen`.
- **Job-met reading**: `card.met / unmet / carries_on / then_of`, `then` / `after_press` / `NextStep` as a wake trigger,
  `general.approved / failed / hands_over`, `verdicts.pressed`; "stopped: ran and left without finishing" - a session that is gone is done.
- **Refusing and queueing an agent's own call**: `agenttools.on_him` ("card N waits for his press"), `cardqueue.behind_says`, the
  "Queued, not on his screen" answers.
- **Coaching in answers**: `KEPT`, `shown`, `says`, `your_cards`, `cards_stand_as`, `came_of_it`, "You are woken when...", the screen head's advice.

Net, against `origin/merge-1209`: **about 190 files, +3,000 / -6,600 (net -3,600)**. `taskuary/` -1,194 (agenttools -282, general -239,
hooks -93, selfclose -84, chatlog -77, card -68); `website/` -473; `tests/` -2,095 with the new pins counted in. Eleven files deleted
(the judge prompt, five contract files, four test files, one web test). `turnend.py`, `presswait.py`, `cardqueue.py` and `selfclose.py`
remain, smaller: they hold what lives - the turn's row, the hold at a card, the cards of other roads, the responder's "nothing to do".

## The rules as written into CLAUDE.md (every changed sentence)

- **Owner's rule 1**: "When the press comes its call is answered and it does it." (was: "it is woken and does it").
- **Owner's rule 2**: "The agent's own loop runs its turn: it works until its model stops, and its last words are its answer -
  Taskuary never ends, judges, summarises or restarts a turn." (was: "The agent decides how a turn ends.")
- **Locked rule 2 (Press)**: what cannot finish on the card "moves on at once: the call held at the card is answered with what is left
  and why ... woken once with it where that call is gone"; a post handed to the agent is settled at its turn's end "by Taskuary's record
  of that Post - ran: posted; never ran: failed on its card" (was: "its turn ending with its goal met settles it done").
- **Locked rule 3 (Wake)**, rewritten whole: a card is a permission prompt; its call holds until he settles it and what came of it is
  that call's answer. A second call that arrives while a card waits - a parallel call of the same response included - waits at its own
  call, then is decided on its own. Nothing is refused because a card waits and nothing is filed behind the agent's back. The agent is
  woken only by: his line; his press on a card whose call is gone - once, with what came of it; new mail; a check-back or background
  job it started. A card Taskuary raised has no call: its press wakes nobody. His Dismiss never wakes. A card with tabs answers its
  call once, when every tab is settled.
- **Locked rule 6 (The turn's end)**: "read from facts alone: a card or a question waits - needs him; its agent is running - working;
  else done. Nothing reads whether its job is 'met', and no state says a turn ended unsaid."
- **Locked rule 8 (Bulk)**: `items` "on every write tool: a connection's own tools, propose, a list of shell or git commands", "its one
  answer listing what came of each"; an agent's call that meets a waiting card "holds at the call ... never filed behind it"; cards
  other roads raise still queue, one on screen.
- **agents.md**: "End your turn with end_turn; otherwise do not bother them." is now "Otherwise do not bother them."

`tests/contract/LOCK` is regenerated. Contract tests removed, each for a rule the ruling ended: `test_end_turn_says_what_he_sees`,
`test_nothing_owed_left_unsaid`, `test_unmet_job_wakes_once`, `test_no_dead_end` (all end_turn / job-met),
`test_his_line_is_answered_before_a_card` (coaching in an answer); in `test_agent_job_contract` eight tests and in
`test_cards_stay_contract` two (job unmet, `then` wakes, three calls queued in line). The others were moved to the one answer shape.

## How it works now

- **One hold, every road**: `agenttools.deciding` / `wait_turn` / `at_once`, called by the tool door (`agenttools.call`: MCP, relayed
  MCP, the API card's harness), the ACP permission (`gate.answerer`) and the CLI hook (`hooks.browser`). No road has its own adapter.
- **One wake**: `general.wake_on_press`, from `verdicts._row_ended`, only once no card of the task waits.
- **One end**: `turnend.file(...) -> {end: needs_him | done, filed, cards, reply}` on every wire.
- **One answer**: `{done | not_done + next, review, batch, results[]}`; nothing beside them longer than 80 characters.
- **Bulk**: `items` on typed connector tools, `run_system`, `propose` (any kind, `command` included) -> `bulkcard`, one press.

## Tests

- New, locked: `tests/contract/test_the_agents_own_loop_contract.py` - 60 tests, each design point on the three adapters (the parallel
  shape, the dismissed push with an issue behind it, five deletes = one card, one press, one answer of five results).
- The independent spec `tests/test_core_simple_spec.py`: 87 of 87 on cli, acp, api, coding (one line of it changed: its own temp
  folder is named after the test and holds "end_turn"; the folder name is taken out before the prompt is read).
- Website: 2,143 of 2,143; the build passes.
- Full pytest (`python -m pytest -q -n 4`): **17,699 passed, 15 failed, 91 skipped, 27 xfailed**. All 15 failures fail the same way on
  `origin/merge-1209` untouched (13 in `test_core_scenarios.py`, one each in `test_big_task_opens_fast.py` and `test_origin_doors.py`);
  none is new. The base itself: 17,814 passed, 33 failed, 1 error - 19 of its failures pass here now.

## Found on the way (real bugs, fixed at the source)

- A card's row was filed a beat before its words: a fast press was refused as empty and its call never answered (`slots.draft`).
- A press was read as "no call waits" after it had settled the card: the call answered and a turn was woken beside it (`verdicts`, `bulkcard`).
- The card's fact said a mail "went to" a recipient the server had refused (`events`).
- A call that `replaces` the card in front waited behind that very card; a retried identical call raised a second card.

## Questions for the owner

1. **His words over 400 characters** on a held call's answer (a long line typed under a card, a long typed answer) are cut to fit the
   answer's shape. Exempt his words from the cap, or tell them whole at the next turn?
2. **The agent naming a task and learning from his corrections** rode in the turn summary and went with it. Bring either back by
   another road (a tool), or leave them gone?
3. **"Answer his line first, then the card"** (2026-12-07) was coaching in an answer and is no longer said or pinned. The agent is told
   his line as a fact (`never answered - he wrote instead: ...`). Enough?
4. **A Send on a letter the agent drafted, its call gone**, now wakes it once (rule 3). Before, a Send woke nobody. Confirm.
5. **A CLI in a pane** has no scriptable stand-in, so the spec does not drive that road; the hook road's contract tests do.
