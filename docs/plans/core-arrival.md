# core-arrival: how arrivals land and start their agent

Branch `core-arrival` off `merge-1209`, 2026-12-10. Three findings from the real walk, each a failing test first, fixed at
one source. Nothing in core-acp's files was touched. `tests/contract` and the lock test are green after each fix.

## 1. Arrivals landed serially, one model call each

**Root.** `server.py:8272` `push` judged every arrival inside its own request (`channels.arrive(..., llm=_llm())`): the row
did not exist until the triage call answered. The mail poll never did this - it stores under `ingest.deferred()` and hands
the rows to the store's `DrainWorker` (`server.py:11717`, `:11736`), which judges 4 conversations side by side.
**Fix.** The push takes the poll's road: stored `triaging` and answered at once (`status: queued`, its `message_id`), then
`_drain_worker(store).submit(fresh=[channel], only_fresh=True)`. No new queue. A caller that needs the verdict in its
answer sends `"wait": true` and is judged in its request as before (the tests and walk scripts that read `task_id`).
**Net.** `server.py` +13 -1. **Test.** `tests/test_api.py::test_a_pushed_arrival_lands_before_triage_reads_it_and_never_holds_the_next`.

**Why one triage is ~17k tokens (measured, not changed - each cut is the owner's call).** Empty-store floor is ~38.8k
chars, ~9.7k tokens: the TRIAGE.md guide 31.1k chars (`triage.py:866`; its section 3 "same as existing work" alone
10.5k), SOUL 3.0k (`triage.py:890`), the strict answer schema 3.9k (`triage.py:393`). The rest grows with the home:
learned memory whole, cap 60k chars (`ingest.py:868`, `memory.py:39`); `open_items`, 40 lines of up to 340 chars, in the
uncached per-mail part (`ingest.py:844`, `context.py:358`); the exchange, cap 12k (`triage.py:450`).
- Guide, SOUL and memory go as cached blocks, but the marks go out only where the model's name reads as Claude and the
  key only to OpenAI (`llm.py:1479`, `:1537`): on a gateway alias the floor may be read whole per arrival. Check
  `cached_tokens` on the walk's aiusage rows first.
- A second whole triage call runs under one lock (`_OPENING`, `ingest.py:1303`) when another task opened while a verdict
  was made (`same_work`, `ingest.py:1666`) - most arrivals of a burst. It is the 2026-12-08 two-tasks fix; a smaller
  question would keep it at half the cost.
- 3-5 s is more likely the answer than the prompt: the schema requires `thread`, `why` and `priority_why` on every mail.

## 2. Dead end: a task whose agent never started

**Root.** Not triage and not the `ahead` row. The notice was read as work, and its start was queued for room:
`ingest._auto_general` (`ingest.py:3696`) found the house full, wrote `enqueue_dispatch` (which is what set
`agent:assistant`), and `turnend.unstart` closed the start row - the 23 ms `{'ahead': true}`. The house was full of agents
that were not working: `blackboard._working` (`blackboard.py:395`) counted a session by its process, and a turn held at
the card it raised is busy until his press. Four drafted replies filled the four desks, and since a held turn never ends,
no `freed()` ever drained the queue. `live_count`'s own docstring (the owner, 2026-11-08) says such an agent holds no slot.

**Fix.** `blackboard._working` reads the one fact every surface draws, `general.needs_him`: held at a card or a step of
his, it holds no desk. A CLI stopped at its own prompt still counts, as its tests pin. And `waitroom.tick` asks
`blackboard.freed(store)`: a start queued while agents really worked, which then all stopped at cards, had no event to
wake it. One stored read, nothing when the queue is empty.
**Net.** `blackboard.py` +8 -1, `waitroom.py` +4. **Tests.** `tests/test_quick_work.py::test_an_agent_held_at_its_card_holds_no_desk_and_the_next_arrival_starts`,
`tests/test_agent_load.py::test_a_start_queued_behind_agents_that_then_stop_at_their_cards_starts_on_the_clock`.
**Left, for a decision.** "Waiting its turn" is a router comment and a rail word, not a line in the task's chat
(`ingest.py:3698`). An FYI verdict is always filed (`ingest.py:1243`): a bare notice read as work is the guide's reading.

## 3. "Waiting for your input" with no card

**Root.** Two readings of "a stranger's words hold this task". The chat strips every waiting card while
`origin.keeps_him` holds (`chatlog.py:2014`); the state asked the `hold:new-sender` tag first (`taskstate.py:410`) and not
at all with a live session (`:378`). The tag is written only where a start was refused for a stranger
(`ingest.py:2620`), so a held task without it, with a drafted reply, read `approve` over a chat that drew nothing.

**Fix.** `taskstate._press`: a waiting card reads `held` where `origin.keeps_him` holds, else `approve` - the chat's own
fact, on both branches. The chip says "new sender" and Trust is the one move, as the chat already drew it.
**Net.** `taskstate.py` +10 -4. **Test.** `tests/test_chatlog.py::test_the_status_and_the_drawn_cards_agree_on_a_task_a_strangers_words_hold`.
**Not found.** How the walked task's agent started without the tag; whether a queued start passes the stranger gate again
was not traced. On the walked home: `origin.hold(store, tid)`, its `Tags`, its `chatlog` card rows beside its reviews.
