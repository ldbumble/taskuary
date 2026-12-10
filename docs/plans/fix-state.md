# fix-state: what a walk's agent was told wrong, fixed at the tool (pillar 3)

Branch `fix-state` off `walk-1210`, 2026-12-10. The walk: twenty arrivals at once, his line "go through this morning with me, and
tell me what still needs me"; 53 steps, and wrong things said. Each flaw is a tool that did not answer the truth from records.
No sentence was added to what agents are told; two tool descriptions now say what their tool does.

| # | what he saw | cause | fix (one source) | test |
|---|---|---|---|---|
| 1 | a sent reply told as "waiting for approval"; a task with a waiting card left out | `search_tasks` answered a task by its raw open/done and, as what it settled, its agent's last words (`search.outcomes`) | `taskstate.now`: the status every surface draws (`status_of`), each waiting card with its words and the last that went (`cardqueue.cards`), when (`went`). Carried by every task `search_tasks` and `past_work` find; an ending is dated and said beside it; no `query` answers his open tasks | `test_agent_toolbox.py::…as_it_stands_now…` |
| 2 | "No message matches" over a saved subject | the index found it, the feed read after it dropped mail on no list (history, his sent copy, skipped); `subject` was one phrase to the letter | `mailsearch._found` reads the index's hits whatever their status; a subject matches by its words | `test_agent_history_search.py::…saved_subject…` |
| 3 | two mailbox mails shown by first words only | `read_mailbox` had no id and no read of one mail | each listed mail has a short id; `read_message` reads it whole from the mailbox, bounded, `start` going on | `…::test_a_mail_the_mailbox_lists_is_read_whole_by_its_id` |
| 4 | `find_tools` 6.6 s | each word query described AWS operations by parsing their services' whole models, again in every process | `aws._service`: what a service's operations do and take, kept on disk per botocore by the road the index took (`aws._kept`) | `test_systemtools.py::…kept_for_its_botocore…` |

## Not done, and why

- **The snapshot road is not deleted.** `search.outcomes` is also the brief's "what earlier tasks settled" (`general.earlier_tasks`)
  and `taskuary --search`; it carries what a task found (an id, a route), which no state read has. It now says the task's state
  beside its dated words. Deleting it changes the brief: his call.
- **Item 4 is the cause I could measure, not a reproduction of 6.6 s.** Here a find with AWS connected spent half its time in model
  parses (0.25 s for EC2; 0.015 s from what is kept). A small store, a held writer and a fresh process were each fast. If his
  machine still shows seconds, the next suspect is the scan of every operation name per query (`systemtools.search`, ~40 ms here).
- **A mailbox id lives while the app runs** (`mailboxread.LISTED`): after a restart `read_message` says so and names `read_mailbox`.
  Graph's own ids are too long for forty on a page.
- `search_tasks`' schema no longer requires `query`: a change to what an agent may call, none to what he sees.

## Red on the base too (not from this branch)

- `test_agent_history_search.py::TheUnvouchedTests::test_a_full_session_never_reads_a_strangers_line_filed_on_its_task_later` (200 != 403)
- `test_systemtools.py::test_a_modelled_operations_write_to_many_is_one_card_each_item_its_models_own_call` (KeyError `on_the_card`, with boto3)

## Ran

Each new test fails on `walk-1210` and passes here. Green: `test_agent_toolbox`, `test_agent_history_search` (but the one above),
`test_systemtools` (but the one above), `test_search*`, `test_taskstate`, `test_agent_round2`, `test_workstreams`, `test_context`,
`test_lookout`, `test_slim_prompt`, `test_road_conformance`, `tests/contract`, `test_contract_lock`, `test_core_simple_spec`.
