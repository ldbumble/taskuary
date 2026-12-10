# The simple core: an independent black-box spec

`tests/test_core_simple_spec.py`, written on `origin/merge-1209` **without reading `core-simple`**. It pins the owner-approved design
(2026-12-09: "yes remove all of it ... we run everything on ACP so both API endpoints that use codex/open code and cli tools should
work the same"; "fix it until any complex task will just work... for all ai's") from the outside, so the rebuild can be held to it
whatever its insides become.

## What it drives, and what it reads

- **Roads**: every test is parametrized over `audit_scenarios.BACKENDS` - `cli` (a CLI's own turn), `acp` (a general agent over ACP),
  `api` (an AI card's GeneralSession), `coding` (a coding session over ACP). A road added to that list is covered with no edit here.
  Each road's agent is the stand-in of its own protocol the audit corpus already uses. No model, no browser.
- **The agent's side**: `POST /api/mcp?task=N` (`tools/list`, `tools/call`), each card call on a thread of its own, as a CLI makes it.
- **His side**: `POST /api/reviews/N/decide`, `POST /api/reviews/batch/KEY/run`, `POST /api/tasks/N/assistant/messages`,
  `POST /api/tasks/N/assistant/cancel`, and mail through the real ingest.
- **What is read**: the `review` rows of the task (`Status`, `Batch`, `CreatedAt`, `DecidedAt`), `GET /api/tasks/N` → `State`
  (`working`, `on_you`), `GET /api/tasks/N/conversation`, the prompt each turn was handed, and what left the machine.

It names no function of the core. The seams it does lean on, so the rebuild knows them:

| seam | why | if the rebuild moves it |
|---|---|---|
| `tests/audit_scenarios.world` / `Run` | the one place a road is stood up for a test | keep that harness working, as its own corpus needs |
| `presswait.HOLD_MAX`, `SETTLE_EVERY` | the audit world caps a card's hold at 0.05 s; the spec lifts the cap | read with `hasattr`: gone is fine, as long as a call then holds by default |
| `checkback.due(store, now=)` | the clock's tick, moved three days on | the one internal call; rename it in the test's last lines |

## The answer shape the spec holds a tool to (design 4)

Asserted by shape, never by a word list (`shaped`):

- an answer to a card call is **one JSON object**;
- `done`, `not_done`, `next` are strings of at most 400 characters each; one of `done` / `not_done` (or `results`) is there;
  `not_done` always comes with `next`;
- **anything beside those three is data**: no string longer than 80 characters anywhere in it. An id, a date, a name fit; a sentence
  to the agent, a recap of his screen, or "you are woken when..." do not. That is where coaching rode (`shown`, `your_cards`,
  `after_press`, `came_of_it`, `attachments_note`), and the rule names none of them;
- `results`, where the call took `items`: a list, one object per item **in the order given**, each the same shape.

Two names are the spec's own choice, because a black box has to read something: **`results`** for the per-item list, and the card's id
under **`review`** or `review_id` (either is read). If `core-simple` chose other names, change them in `shaped` / `card_of` - nothing
else hangs on them.

## Each test, and the design point it pins

Every test runs on all four roads unless noted.

### 1. The agent's own loop runs the turn

| test | pins |
|---|---|
| `test_no_road_lists_end_turn_or_a_field_of_its_ritual` | `tools/list` holds no `end_turn`; no tool's schema takes `nothing_left` or `on_you`; neither the turn's prompt nor a CLI's system text says `end_turn` |
| `test_end_turn_called_all_the_same_is_no_tool` | a saved session's `end_turn` call is an error - no such tool - and files nothing |
| `test_a_turn_that_ends_in_words_reads_done_and_starts_nothing` | its last words are its answer, drawn once; `State` is neither working nor on him; no turn follows; no card was raised |
| `test_the_state_is_read_from_facts_at_every_step` | turn at work → working; card waits → on him; press answers the call → working again; last words → done |
| `test_a_question_that_waits_is_on_him_and_his_answer_is_the_calls` | `ask_owner` blocks at its card, the task reads on him, his pick is that call's `done` |

### 2. A write is a permission prompt

| test | pins |
|---|---|
| `test_a_write_blocks_at_its_card_and_his_press_is_its_answer` | nothing leaves before the press; the press sends exactly what was shown, once (a second press sends nothing); the call's answer is `done` from the record with its card's id; nobody is woken |
| `test_his_no_is_the_calls_answer_as_his` | Dismiss answers the call `not_done` + `next`; nothing left; no turn started to say it again; the task reads done after the turn's words |
| `test_a_second_call_waits_at_its_call_and_nothing_is_filed_for_later` | two parallel calls: while A's card waits B has **no row of any status** and has not returned; after A's press B is decided - its own card, its own press, its own answer; two sends for two presses |
| `test_a_dismissed_first_card_never_shows_the_second_by_itself` | the live shape (a push card dismissed, the card filed behind it lit and approved): nothing is filed behind A; his no answers A; B is decided only then - either no card at all (answered in the one shape), or a card created after his no that B's call blocks at; nothing ran |
| `test_a_call_whose_turn_he_stopped_while_it_waited_behind_a_card_raises_nothing_later` | B waits behind A, he presses Stop: B's call is let go, files nothing, and settling A later brings no card of B's |

### 3. Every write takes `items`

| test | pins |
|---|---|
| `test_five_branches_deleted_is_one_card_one_press_one_answer_of_five_results` | `propose` `kind: command` with five `git push origin --delete` items on a real remote: one card (one row, or rows sharing one `Batch`), nothing deleted before the press, one press deletes all five, one answer with five `results` each naming its branch |
| `test_an_item_that_fails_is_said_in_its_own_result_and_the_rest_still_go` | a branch that was never pushed: its result alone is `not_done` + `next`; the other four are `done` and gone from the remote |
| `test_every_tool_that_raises_a_card_takes_items` | by `tools/list`: every tool annotated as a write that reaches outside Taskuary takes `items`, an array |
| `test_one_act_to_three_people_is_one_card_and_one_answer_of_three_results` | the same rule on a letter: three items, one card, one press, three sends, three results in order |

### 4. Tool answers

| test | pins |
|---|---|
| `test_a_refused_call_answers_not_done_why_and_the_way_on_and_nothing_else` | a card that cannot be built (an email to nobody) is an error in the one shape, and no row is filed |
| `test_no_answer_recaps_his_screen_or_says_when_the_agent_wakes` | a pressed card that named a step after its press, and a list card: both answers hold the shape; the step after is the turn's own - no wake |

Every answer read anywhere in the file goes through `shaped`, so points 2 and 3 pin point 4 as well.

### 5. What wakes the agent

| test | pins |
|---|---|
| `test_his_line_wakes_it` | his line starts one turn, handed his words; nothing after it |
| `test_new_mail_on_the_task_wakes_it_and_words_alone_end_the_turn` (not `coding`) | a mail starts its turn; a turn that answers in words alone is over - no "owes" turn; the next mail starts the next |
| `test_a_silent_turn_is_over_too` | a turn that says nothing starts nothing (no SILENT nudge) |
| `test_a_turn_that_says_it_is_waiting_on_work_of_its_own_is_not_restarted` | no model reads how the turn ended: "still waiting" in its words starts nothing (no WAKE nudge) |
| `test_his_press_on_a_card_whose_call_is_gone_wakes_it_once_with_what_came_of_it` | a restart between card and press: nothing wakes it while the card waits; his press runs what was shown and starts exactly one turn that is told what went |
| `test_a_check_back_it_set_itself_wakes_it` | `check_back` answers in the one shape; nothing before it is due; due, it starts one turn with what the agent asked to be told |

Not pinned: a background job the agent started itself waking it (design 5's last clause). No road's stand-in runs one, and there is no
public surface to start one from a test without naming the core.

Not covered: **a CLI in a pane**. The `cli` road here is a CLI's own headless turn; the pane's stand-in TUI takes no script (the audit
corpus leaves it out for the same reason), so a turn in a pane cannot be driven from a test yet. If the rebuild keeps a pane road, it
needs a scriptable stand-in added to `audit_scenarios.BACKENDS`, and every test here then runs on it.

## Where the spec had to read the design one way

Flagged so the owner or the builder can overrule a reading, not the test:

1. **"Done" means not on him.** On the base a turn that ends in words reads `agentdone` / `chat_done` with `on_you: true` ("the next
   move is yours"). The design says card or question waits → on him, turn at work → working, **else done**; the spec asserts
   `on_you` false there.
2. **"Decided afresh"** is read as: B's card, if any, is created after A settled, and only while B's call still waits at it. The spec
   accepts either outcome for B after A's dismissal (a fresh card, or no card and a `not_done`), since which one is the gate's to
   decide. What it refuses is a row for B before A settled, or a card of B's with no call behind it.
3. **A press on a card whose call is gone wakes once, always.** The base wakes only where the job reads unmet or the card carries a
   step; the design lists the press itself as the event.
4. **The branch delete is `propose` `kind: command` with `items`** - the one public tool that runs a command at his press today.
5. **A stopped turn's waiting call is gone.** Pressing Stop while B waits behind A is the black-box stand-in for "its call is gone".

## Where it stands on `origin/merge-1209`

Expected red, no `xfail`. Run on the base (87 cells = 22 tests x 4 roads, one test on 3): **73 fail, 14 pass**.

| test | on the base | why |
|---|---|---|
| both `end_turn` tests | fail, 4 roads | `end_turn` is listed and answers "Kept." |
| `..._reads_done_and_starts_nothing`, `..._state_is_read_from_facts...`, `test_his_line_wakes_it` | fail, 4 roads | a turn that ended in words reads on him (`on_you: true`) |
| `test_a_question_that_waits...`, `test_a_write_blocks...`, `test_his_no...`, `test_one_act_to_three_people...`, `test_no_answer_recaps...` | fail, 4 roads | the call blocks and is answered, but with prose beside the three fields (`came_of_it`, `shown`, `your_cards`, `after_press`, `not_on_record`) |
| `test_a_second_call_waits...`, `test_a_dismissed_first_card...`, `test_a_call_whose_turn_he_stopped...` | fail, 4 roads | the second call's card is filed at once behind the first (two rows, both `pending`) |
| both branch tests | fail, 4 roads | five items of `kind: command` are five cards, no `Batch` |
| `test_a_refused_call...` | fail, 4 roads | the refusal carries a `why` that coaches ("`person` or search_messages finds... ask_owner, in one question") |
| `test_a_silent_turn_is_over_too` | fail, 4 roads | Taskuary starts a turn of its own after a silent one |
| `test_his_press_on_a_card_whose_call_is_gone...` | fail, 4 roads | the press runs, and no turn starts |
| `test_a_check_back_it_set_itself_wakes_it` | fails on `coding`, passes on 3 | a coding task's check-back, come due, starts no turn |
| `test_every_tool_that_raises_a_card_takes_items` | passes, 4 roads | `propose` is the one listed write, and takes `items` already - a guard for tools the rebuild adds |
| `test_new_mail_on_the_task_wakes_it...` | passes, 3 roads | a guard |
| `test_a_turn_that_says_it_is_waiting...` | passes, 4 roads | the judge is a model, and no model runs here: a guard that nothing else reads the words |

The cells that fail on an early assertion never reach their later ones on the base (the parallel-call tests stop at the second row),
so those later lines are unrun until the rebuild gets that far. One full run takes about eleven minutes on one core:

    python -m pytest tests/test_core_simple_spec.py -q --tb=line
