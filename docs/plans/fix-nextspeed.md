# fix-nextspeed: Next/Back took seconds on a big home (2026-12-10)

His log: `/open` 11.6 s, `/api/funnel/pile` 13.3 s, open p90 1.8 s, with agents at work. The page already draws the next row at the press
(rule 7, `AssistantView.surface`), so Next/Back waited on the server: the task's read and the rail read behind it, both in one process.

| cause | fix |
|---|---|
| `cardqueue.obsolete_read` -> `readgate.opened` resolved (`realpath`) every folder each held read named, for every card, from every surface (task read, the line, the chat's pass, every task's state on the rail), and every message's folder of its task; the same-for-every-task roots (open places, never-places, checkouts) again for each task | a held read's folders are compared as the gate resolved them when it held the step; each message's folder spelled under its parent, resolved once; checkouts/never-places once a page read, open places once for the places they are; the verdict once per card per read; the rail's task states one read (`taskstate.statuses` under `readonce`) |
| `aiusage.pace` made a week of route rows (20k) into dicts every 20 s, beside every read, to say one row's fact | `store.brain_fell`: each task's newest run row that fell back, in one statement; the usual answerer read only for such a row (`brain_usual`) |
| `serve._all` (every task's status) made the runs folder and asked its time once a task | once a page read |
| `turnend.held` read under the writer's lock, once a task on the rail while any call waited | read off the writer (`store._one`) |
| `chatlog.written`: an open waited (up to 3 s) behind every other task's pass the agents had queued | the worker takes the task a read waits on first (`chatlog._take`) |

No website change: Next already draws the row below at the press (`railwalk.peek`). Not changed: the rail after a write is already patched, not rebuilt (`funnel._patched`, ~0.25 s on 1,500 tasks); a cold build still projects every root.
Pinned: `tests/processing/test_open_writes_nothing.py::test_next_onto_a_task_asks_the_disk_nothing_per_card_or_line` (60 lines, 30 held
reads: 336 resolves before, 19 now, no statement once a card); `test_ai_usage.py::test_pace_reads_no_week_of_rows`.

Timing (scratch script, generated home: 1,500 tasks, 3,000 FYI, 300 tasks with held reads, 20k route rows; 40 opens in turn while a
thread writes as an agent and re-reads the rail; `realpath` slowed to stand in for Windows):

| realpath | open p50 / p90 / max | pile p50 / max |
|---|---|---|
| 0.3 ms, before | 35 / 366 / 671 ms | 636 / 888 ms |
| 0.3 ms, after | 15 / 133 / 489 ms | 342 / 484 ms |
| 2 ms, before | 132 / 171 / 662 ms (one pile ran: the opens beat it) | 15,617 ms |
| 2 ms, after | 43 / 216 / 524 ms | 330 / 493 ms |

Cold rail build: 14,420 resolves -> 1,390.
`tests/processing/test_load_reads_once.py::test_the_first_screen_reads_no_row_per_rail_row` fails on master as on this branch (156/155 < 70).
