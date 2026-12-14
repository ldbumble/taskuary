# Every button snappy

The owner, 2026-12-14: "i need next/back and all buttons instant.." - "i need this perfectly snappy. test every button in the entire app."
His live log showed Next and Back at 0.3-3.5 s while agents were working, and 0.1-0.5 s idle. The presses were waiting on other work, not
on their own.

Branch `every-button-snappy`, built on `walk-instant`, which already makes Next and Back answer the move alone.

## How it was measured

- **Server, per route.** `tests/processing/measure_press_latency.py`, run by hand:
  `python -m pytest tests/processing/measure_press_latency.py -s -q -p no:cacheprovider`.
  - The home is the cold rail's: 600 tasks, 3,000 FYI, sixty senders nobody trusted, two profiles. The app's own membership worker runs.
  - Every press goes through the real routes, five times idle and then five times under load.
  - Load is an agent writing a worker step and a line every 5 ms, each its own transaction, plus an open page reading the rail and two
    chats every 150 ms.
  - Per press it records wall time (median and worst), the time spent waiting on `store.lock` and on the rail's own build lock, and the
    statements run on every connection except the agent's.
  - It reads the rail as the app does: the suite's conftest wrapper waits for the membership worker before every build, which the app never
    does, so this module opts out of it.
- **Browser, click to the first visible change.** This uses `website/browser/press-keep.mjs`, which holds up a demo-world instance.
  - `press-measure.mjs` covers Next, Back, a rail row, Send and the chat boxes.
  - `button-latency.mjs` (new) covers the presses that drew nothing until the server answered.
  - Each press goes as a hand makes it: travel, a 140 ms rest, a 90 ms hold. The recorder keeps the frames.
  - `SLOW=500` holds every request back 500 ms. A press that waits on the server then shows that wait, and a press drawn at once does not.
- **Gate.** The gate is counted, never timed: `tests/processing/test_presses_under_a_busy_agent.py`.

## Server: before → after (ms; median range over 2 runs / worst of 2 runs × 5 presses)

"Before" is `origin/walk-instant`, "after" is this branch. Both were measured on the same machine with the same harness, one after the other.
Statements are the idle run's: under load the page's own reads run on the server's worker threads beside the press and are counted with it.
The presses are made back to back, so each pays for the background work the one before it set off (the chat log's worker, the rail the
wake-up asks for), as rapid presses do. Priority, for example, is 32 ms alone.

| press | route | idle before | idle after | busy agent before | busy agent after | statements (idle) before → after |
|---|---|---|---|---|---|---|
| rail read (GET pile) | GET /api/funnel/pile | 167-176 / 685 | 61-197 / 632 | 659-686 / 1840 | 293-697 / 1830 | 2,768 → 2,723 |
| open task (GET task) | GET /api/tasks/{id} | 10-13 / 22 | 12-14 / 24 | 22-62 / 226 | 21-26 / 36 | 44 → 43 |
| open chat (GET conversation) | GET /api/tasks/{id}/conversation | 7 / 11 | 7-8 / 12 | 10-11 / 13 | 10-24 / 269 | 42 → 42 |
| Next | POST /api/walk/next | 22-29 / 62 | 24-28 / 59 | 26-38 / 73 | 26-32 / 93 | 299 → 299 |
| Back | POST /api/walk/back | 22-27 / 30 | 23-26 / 35 | 22-28 / 35 | 23-39 / 114 | 153 → 158 |
| **row click (walk/open)** | POST /api/walk/open | 48-88 / 109 | 72 / 262 | 107-219 / 1699 | 65-138 / 150 | 371 → 355 |
| All read (funnel/settle) | POST /api/funnel/settle | 6-7 / 8 | 8 / 10 | 8-15 / 20 | 7-19 / 65 | 36 → 36 |
| **Mark done (walk/leave)** | POST /api/walk/leave | 37-38 / 45 | 44-48 / 62 | 53-127 / 446 | 36-82 / 153 | 366 → 381 |
| Send (slot card) | POST /api/reviews/{id}/decide | 31-44 / 56 | 39-48 / 62 | 43-50 / 114 | 36-43 / 55 | 326 → 254 |
| Approve (action card) | POST /api/reviews/{id}/decide | 19-29 / 31 | 21-33 / 41 | 28-31 / 55 | 26 / 60 | 168 → 231 |
| Dismiss (draft card) | POST /api/reviews/{id}/decide | 21-23 / 29 | 24-29 / 46 | 29-30 / 44 | 21-29 / 48 | 215 → 209 |
| chat send (his line) | POST /api/tasks/{id}/assistant/messages | 10 / 15 | 12-13 / 17 | 12-14 / 20 | 11-15 / 29 | 93 → 96 |
| Reply on FYI | POST /api/messages/{id}/reply | 12-14 / 18 | 13-21 / 31 | 12-17 / 45 | 14-26 / 30 | 145 → 141 |
| search | GET /api/search | 16 / 29 | 16 / 61 | 17-135 / 598 | 16-17 / 149 | 290 → 385 |
| **Trust** | POST /api/tasks/{id}/trust | 360-388 / 585 | 70-73 / 89 | 388-1183 / 1628 | 70-74 / 211 | 4,996 → 919 |
| Send to agent (dispatch) | POST /api/tasks/{id}/dispatch | 7-9 / 16 | 8-9 / 12 | 20-84 / 96 | 8-20 / 25 | 56 → 52 |
| Stop agent | POST /api/tasks/{id}/agent/stop | 5-6 / 6 | 5-6 / 7 | 11-12 / 26 | 7-10 / 11 | 14 → 14 |
| **Remind me** | POST /api/tasks/{id}/remind | 53-74 / 156 | 63-64 / 152 | 155-206 / 1997 | 60-203 / 662 | 208 → 205 |
| New task | POST /api/tasks | 5-6 / 11 | 5-6 / 11 | 6-10 / 19 | 8-10 / 12 | 37 → 37 |
| Settings toggle | PATCH /api/settings | 5 / 7 | 6 / 7 | 6-9 / 10 | 6-9 / 12 | 13 → 13 |
| **Not ours chip (propose + execute)** | POST /api/concierge/propose + execute | 53-67 / 94 | 65-78 / 317 | 364-1489 / 3580 | 106-146 / 336 | 407 → 286 |
| Proposal Cancel | DELETE /api/operations/{id} | 8-10 / 11 | 8 / 9 | 13-16 / 18 | 18-19 / 25 | 6 → 12 |
| **Priority (op task.update)** | op task.update | 64-78 / 253 | 60-63 / 203 | 306-450 / 2354 | 159-205 / 432 | 313 → 317 |
| **Reopen (op task.reopen)** | op task.complete, then op task.reopen | 132-150 / 166 | 133-145 / 235 | 844-919 / 3546 | 316-399 / 604 | 445 → 609 |
| **Step tick (op task.check)** | op task.check | 62-82 / 92 | 55-79 / 82 | 243-470 / 1329 | 116-171 / 607 | 328 → 319 |
| Difficulty pick (judged) | POST /api/tasks/{id}/judged | 7-9 / 13 | 7-9 / 12 | 18-19 / 26 | 8-15 / 16 | 67 → 67 |
| Note to a waiting agent | POST /api/tasks/{id}/waitroom | 5-6 / 9 | 5-6 / 10 | 12-13 / 172 | 6-12 / 160 | 17 → 18 |
| Workstream pick | PUT /api/tasks/{id}/workstream | 6 / 7 | 6-7 / 7 | 15-25 / 251 | 6-14 / 15 | 145 → 162 |
| Rule switch (policies) | POST /api/policies | 5 / 6 | 4-6 / 8 | 10-14 / 43 | 5-10 / 10 | 9 → 9 |
| AI route switch | POST /api/ai/route_rules | 10 / 12 | 9-11 / 12 | 19-21 / 47 | 10-17 / 22 | 13 → 12 |

After the last fix (`concierge.on_table` reads the table's row off the rail the walk knows), the presses down the operations road, run on
their own (`ONLY=...`), two runs (idle median / worst, busy agent median / worst, statements idle):

| press | idle | busy agent | statements |
|---|---|---|---|
| Remind me | 6 / 9 | 14-15 / 18 | 42 |
| Priority | 10-11 / 16 | 16-34 / 195 | 27-54 |
| Reopen (complete, then reopen) | 24-25 / 28 | 29-30 / 142 | 227 |
| Step tick | 11-12 / 185 | 13-15 / 23 | 37-62 |
| Mark done | 34-42 / 60 | 61-74 / 81 | 323 |
| Not ours chip (after the chip's own fix) | 24-32 / 124 | 110-119 / 211 | (first press builds) |
| Row click | 58-83 / 168 | 140-189 / 217 | (first press on a fresh home: it builds) |

Lock waits: under the busy agent, no press waited more than 5 ms on `store.lock`, before or after, and none waited at all on the rail's
build lock. The writer lock was never what made a press slow. The time went on work the press did that belonged to
someone else:

- Trust judged every stranger's task in the home again.
- A lookup of one row waited for the membership worker to catch up with the agent's writes on another task. It waited `SETTLE_WAIT`
  (1.5 s) twice. That is the 1.7-2.0 s worst cases above (row click, Remind me) and the shape of the owner's 0.3-3.5 s.

Under load, a lookup's statements swing with how many of the agent's dirty rows its read of the rail picks up (`store._rail_read` updates
the shared rail cache for every write since its mark). Its time no longer does.

The rail read: measured alone (`ONLY='rail read'`), it is 59 / 151 under load now and 90 / 191 on the base. The full-run figure depends on
what the earlier presses left on the home (Trust starting a person's tasks, and so on). It is the page's read behind a press, at most once a
second while writes land (AssistantView `onLive` wait). It is listed under "still slow" below.

## Browser: release → first visible change / its result (ms)

Taken on the vite dev build, which is slower than the shipped one, so these are upper bounds. With every request held 500 ms
(`SLOW=500`), a press that waits on the server shows that wait, and one drawn at once does not.

| press | view | before, held 500 ms | after, held 500 ms | after, idle |
|---|---|---|---|---|
| Settings switch (on, then off) | Settings → Notifications | 537 / **1,105** | 5-6 / **1-3** | - |
| Walk me through my tasks | day opener | 15 / **614** | 30-87 / **46-110** | 32-74 / 64-136 |
| Back | walk bar | 64 / **576** ‡ | 72 / **51** | 66-91 / 95-125 |
| Next | walk bar | 86 / 25 | 112 / 38 | 82-102 / 69-72 |
| Next again, pointer left on it | walk bar | 66 / 39 | 77 / 37 | 64-71 / 35-54 |
| A rail row | rail | 80 / 35 | 93 / 38 | 106 / 89 |
| Section heading on the rail | rail | 64 / 34 † | 61 / 42 | - |
| The up arrow, a task's agent | task chat | - | - | 9 / 5 |
| The up arrow, Assistant's box | chat | 24 / 14 | 26 / 17 | 29-31 / 17-25 |

Every press was one click.

† In this world the heading's first row was already the item on the table, so both builds went straight back to it. The heading now
presses that row (the same road as a row click) instead of asking the server which row it is.
‡ Back drew the row above at its press already. Its location and its action bar followed the task's own read. The bar stays greyed until
that read lands, by the owner's ruling of 2026-11-09 ("greyed out until you can click it again", `actionRow.heldRow`).

**The frame of the press.** Every button already answers in the very frame it is pressed, before any script runs:
`website/src/appTheme.css:11` darkens every non-MUI button while it is `:active`, with no transition, and MUI's buttons ripple at
mousedown. The numbers above are the press's *result* (a DOM change), which follows by a render.

**Why the result still takes 60-110 ms on Next, Back and a row.** A CPU profile of a Next click (Chrome DevTools protocol, dev
build) shows the time is React rendering the new item and the rail under it: `renderWithHooks`, the rail's row list in AssistantView, MUI
styles. No request is awaited. The shipped build drops the dev checks (`jsxDEV`, prop validation), which are about a third of it. Getting the result
up sooner means rendering less per press (the rail's rows, under "Still slow"). Alternatively the new item's render could move into a
transition (React `startTransition`). Either changes how the whole table draws, so it is left for the owner to OK.

The end-to-end burst (`website/browser/load-burst.mjs`, real server, mail arriving and being triaged, lines typed, presses, one Chrome
clicking): Next and Back drew their first change at a median of ~95 ms and settled at ~256 ms, and a rail row's first change came at 9 ms.
This is indicative only. Its stand-in agents are written for Windows (`claude.cmd`) and never ran here, and the full test suite was
running on the same four cores.

## What was fixed, and how

1. **Trust judges only the tasks its person wrote on** (`origin.held_tasks`).
   - A trust is a person's. The press remembers whoever wrote on the task (`senders.vouch`), plus the outside author a forwarded mail
     carries, so only a task one of those addresses wrote on, or rides in forwarded, can be let go.
   - It used to judge every held task in the home: about 5,000 statements and up to 1.6 s.
   - People are matched by the key the vouch keeps them by (`senders.chat_key`: their address or chat id, else their name), and a
     forward's outside author by an address its body names. The owner's own lines are left out, as the vouch leaves them.
   - An organisation, a tracker's source or an alert's source, or a task with nobody to tell by, still reads every held task.
2. **A lookup never waits on another writer's census** (`processing_unread.build`).
   - A row opened, or the table's item read before Remind me, reads the rows it names as they stand, with membership as last reconciled.
   - Only a lookup that finds nothing, and only while the census is behind, waits for the worker.
   - The rail's own patch road (`funnel._patched`, `rail=True`) still reads after the census, as before, so its cache holds the census's
     writes.
3. **The pressed button draws at once, and only the pressed one says its word** (web):
   - Dismiss on a reply card turned the Send beside it into "Sending…". It now reads Dismissing…, and Send only greys.
   - Settings switches, a rule's switch, and a report's or routine's clock flip at the press. The re-read is still what is stored, so a
     refused change flips back.
   - Who does it and Priority draw the pick at once.
   - The run clock's × reads "Stopping…".
   - A proposal's Cancel folds at once. Its DELETE's answer changes nothing drawn.
   - A section heading is its first row's press, drawn at once.
   - Walk me through my tasks draws its first row at the press (`funnelPile.pressOnto`, how `start`). With no walk on, `walk.below` is the
     top of the line, the row `railwalk.start` puts up.
   - The AI route switches, a goal's step tick and a check-back's × draw at the press. A refused change goes back, with why.
   - Every Remove (`Removed.removeNow`, the one road every page removes by) puts its line up at the press, "Removing <it>…", with its
     Undo once the server answers. A refusal takes the line down and is said where the press was.
   - The Assistant's model pick is named on the composer at the press, and his correction of how hard a task is, or its data, on its mark.
4. **A press down the operations road reads the table's row off the rail the walk knows** (`concierge.on_table`).
   - Every priority, step tick, chip and Reopen first asks whether its act is about the item on the Assistant's table.
   - While an agent wrote, it looked that row up again (a keyed build over the whole snapshot) only to read which task the row is.
   - It now reads the known row through `railwalk.known_item`, the road the chat's read of the table already takes. That never builds,
     and it reads afresh a row whose own task moved since by more than a card.
   - Only a row off that rail is looked up.
   - A chip (`concierge.propose_direct`) reads the row it was pressed under by the same road: Not ours went from 55-64 ms to 24-32 ms
     idle.
   - The result: Remind me went from 53-74 ms to 6 ms idle and Priority from 64-78 ms to 10 ms, with the busy-agent worst cases cut from
     2.0-3.5 s to under 0.2 s.
5. **A row of the walk's last line keeps its order key** (`railwalk.line`).
   - A close answers off the line it had, less the row it closed. That is a new list of the same rows, and every row's key was made
     again for it: 5,508 keys a close on a 2,753-row line.
   - The last line holds its rows, so a row met again keeps its key. Only a row the line never had is keyed.
   - Next went from 32-41 ms to 16-19 ms idle, Back from 27-33 to 14-17, and Mark done from 41-43 to 30-33. Under a busy agent, Next's
     median went from about 125 ms to 19-58.
6. **The stopwatch itself.**
   - It traces statements with one callback set once. Toggling a trace on a connection another thread was mid-statement on deadlocked
     (the connection mutex against the GIL).
   - It meters the rail build lock beside `store.lock`.

## Tests

`tests/processing/test_presses_under_a_busy_agent.py`:

- `test_trust_judges_only_the_tasks_its_person_wrote_on`: sixty strangers, one press. It fails on the old code with 290 tasks judged that
  nobody on the task wrote.
- `test_a_press_that_looks_its_row_up_never_waits_on_another_writers_census[open|remind]`: an agent's line not yet reconciled, then the
  press. The `open` case fails on the old code (it waited twice).
- `test_no_press_builds_the_rail_or_waits_on_the_census_while_an_agent_writes`, parametrized over Next, Back, open, Mark done, All read,
  Send, Approve, Dismiss, his line, Reply, Remind me, Stop, New and a setting. Each press is made while an agent writes every 5 ms. None
  builds the whole rail inside the press, and none waits on the membership worker.
  - It is a guard going forward. It passes on the old code too, because a row already on the warm rail is never looked up. The dedicated
    test above is the one that pins the regression.
- `website/test/movesInstant.test.mjs`: the walk's start draws its first row from the walk the page holds. Fails on the old code.
- `website/test/onlyThePressedSaysItsWord.test.mjs`: a reply card's send-side words never key on a Dismiss. Fails on the old card.
- `test_a_press_down_the_operations_road_reads_the_tables_row_off_the_rail_it_knows`: a walk row up, an agent writing, a priority
  pressed. Fails on the old code (the row was looked up again).
- `test_trust_on_a_chat_sender_known_by_name_alone_starts_their_other_held_task`: a sender by name beside one with an address. Fails on
  the first, address-only version of fix 1.
- `test_a_chip_on_a_row_the_rail_knows_never_looks_it_up_while_an_agent_writes`: Not ours on a known row while an agent writes. Fails on
  the old code (the row was looked up again).
- `test_a_close_makes_no_order_key_for_the_rows_it_kept`: a close after a Next makes under 50 order keys. Fails on the old code (5,508).
- `website/test/drawnAtThePress.test.mjs`: each of the ten handlers fixed to draw at once sets what it draws before its first `await`, the
  run clock's × says Stopping…, and a section heading presses its first row. All twelve fail on walk-instant's sources.
- The locked contract tests (`tests/contract`) were not touched and pass.
- In parallel runs (`-n 4`) a handful of tests flake, the same on the base code: `test_processing_membership` (census, dirty triggers),
  `test_rail_incremental` (re-presents only that task, a queued start), `test_presses_count_statements::test_loading_the_rail…` and
  `test_assistant_walk::test_the_words_come_before_the_answer_is_whole`. All pass alone. One more,
  `test_processing_unread::test_a_lookup_past_the_window…`, failed in two of six parallel runs on this branch and was not seen on the base.
  The cause was fix 2: a lookup that found nothing read the snapshot a second time even where the census had nothing pending, and a write
  between the two reads re-projected rows the test counts. It now reads again only where the census was behind (ed75ed7).

## Still slow, and why

- **The rail read after an agent's step** costs about 150 ms of CPU on a 3,000-row home.
  - It is spread thin across presenting every row: `funnel_presentation.present` attaches and orders 3,111 rows, and `order_key` runs
    about 6 times per row per read.
  - It is behind the answer (the page reads it at most once a second while writes land). But it is CPU every other request shares through
    the GIL, so it is what still stretches a press's worst case under load (Next about 100 ms worst).
  - Timed piece by piece after one agent line: `_patched` 60 ms (the keyed build still reads every item's snapshot, its stamped leads and
    its thread index to card one row), `present` 28, `alerts` 10, the rest under 5 each.
  - Placing only the remade rows by bisect halved the order keys per read (5,874 → 2,767) but saved no time, so it was not kept.
  - Keeping each item's lead lines by its view hash took `stamped_leads` from 5.8 to 3.2 ms, too little to keep. Under cProfile it had
    looked five times larger.
  - The fix is making the keyed build and the presentation incremental per moved row, as `_patched` already is for the cards. That is a
    larger change than this round.
- **The rail redraws every row on every press** (`AssistantView`'s band map draws each row inline). In the profile of a Next on the demo's
  ~30 rows, that map was 10-14 ms of dev-build render time. On a 350-row rail it would be most of the result's frames. Drawing each row as
  a memoized component, redrawn only when its own facts change, is the next step for the browser. It touches every row on the main
  screen, so it wants a recorded walk before and after (`website/browser/recorder.mjs`) and was not rushed into this round.
- **A press's own read of the rail updates the shared cache for everyone's writes** (`store._rail_read`). A lookup during an agent's run
  re-projects the agent's task too, which is why Remind me's statements swing.
- **The held action bar after Next and Back** stays greyed until the new item's read lands (‡ above). This is by ruling. Making those
  buttons queue instead of grey would need the owner's OK.
- **A chip on a row off the known rail** (an FYI past the rail's first rows, a closed task) still looks its row up (`funnel.next_item`),
  50-70 ms. On a row the rail knows it no longer does (fix 4).
- **Presses whose result is the server's** still draw only their busy word until the answer comes, by design: chat chips (Not ours,
  Chase), Proposal Confirm, Connections Test, Connect and Add another, New task's agent start, and a reported card's Mark done (two round
  trips: `task.complete`, then the walk's settle). A card's press must say what came of it from the record, never a guess.

## Inventory: every press in the app

Columns:

- **route**: what the press calls.
- **draws at once**: what the press should show in the same frame. "busy word" means the pressed button turns to its word ("Sending…"),
  then shows its result.
- **now**: yes if drawn at once, busy if only the button changes, no if nothing changes until the answer. Marked ✓ where this branch
  changed it.

All paths are under `website/src/`. `op X` is the operations pair: `POST /api/operations`, then `POST /api/operations/{id}/execute`.

| button | view (handler) | route | draws at once | now |
|---|---|---|---|---|
| **Rail** | | | | |
| A rail row | AssistantView railPress → pull | POST /api/walk/open | its card on the table, filled in place | yes |
| Section heading, Day card, "+N more" | AssistantView walkSection | that row's /api/walk/open (else /open {level}) | the section's first row | yes ✓ |
| "N more fyi" | AssistantView moreFyi | GET /api/funnel/pile | the batch opened | yes |
| Search pick | SearchEverything pick → pressRow | POST /api/walk/open | the hit as a row (madeRow) | yes |
| Search typing, filters | SearchEverything | GET /api/search, /api/people/search | results | read |
| Sync now | FeedView | POST /api/ingest/poll | "syncing" | busy |
| **Walk** | | | | |
| Walk me through my tasks | AssistantView start | POST /api/walk/start | the first row (walk.below) | yes ✓ |
| Next | actionRow → surface | POST /api/walk/next | the row below (walk.below) | yes |
| Back | goBack | POST /api/walk/back | the row above (walk.above) | yes |
| Mark done / Close with a note | TaskPage finish | POST /api/walk/leave | "Done", card folds, next row | yes |
| Remind me | RemindMe | /api/walk/leave {remind} or POST /api/tasks/{id}/remind | "Back <day>", card leaves | yes |
| Watch it / Not for you / Remove | TaskPage | /api/walk/leave | the card folds | yes |
| All read, next (FYI) | assistantCards → done | /api/walk/leave {settle} | the batch folds | yes |
| Reopen task | TaskPage | op task.reopen | "Reopening…" | busy |
| **Chat** | | | | |
| Send (Enter / ↑) in the Assistant | AssistantView send | POST /api/concierge/stream | his line, box cleared, dots | yes |
| Send in a task | GeneralWorkspace sendLine | POST /api/tasks/{id}/assistant/messages | his line, box cleared | yes |
| Attach, paste, drop | promptImages add | POST /api/prompt-image, /api/prompt-file | the chip, faded while it uploads | yes |
| Stop the answer (Assistant) | AssistantView | POST /api/concierge/stop | the answer stops | yes |
| Stop the agent (run clock ×) | RunClock → stopRun | POST /api/tasks/{id}/agent/cancel or /assistant/cancel | "Stopping…" | yes ✓ |
| Take a waiting line back | GeneralWorkspace dropLine | POST /api/tasks/{id}/waiting/{lid}/drop | the line goes | yes |
| Send now / Try again (turn) | GeneralWorkspace | /waiting/now, /again | spinner | busy |
| New chat / Continue / Past chats | AssistantView | /api/assistant/dock/new, /continue, GET /chats | cleared / panel | yes |
| Open an old chat, chat model pick | AssistantView openOld, chatAi | GET /api/concierge/chats/{tid}, POST /chat-ai | the chat / the pick | no |
| AI / model picker on a task | GeneralWorkspace updateProvider | POST /api/tasks/{id}/assistant/session | the pick | yes |
| **Chips and Advisor** | | | | |
| Not ours, Chase, Put on my list… | AssistantView runChip → proposeDirect | /api/concierge/propose + execute | busy word | busy |
| Proposal Confirm | ProposalCard → runProposal | POST /api/operations/{id}/execute | busy word, then the receipt | busy |
| Proposal Cancel / Not now | cancelProposal | DELETE /api/operations/{id} | the card folds | yes ✓ |
| Calendar Accept, Decline, Propose | calendarAnswer | POST /api/messages/{mid}/calendar | busy word | busy |
| Reply / Redraft chip | askReply | POST /api/messages/{mid}/reply | "Asking…" | busy |
| Retry, revise, close-out chips; Retriage | AssistantView | execute, /closeout, /retriage | busy word | busy |
| **Reply and draft card** | | | | |
| Send / Approve | ReviewDecision decide | POST /api/reviews/{rid}/decide | "Sending…", then Sent | yes |
| Dismiss | ReviewDecision decide("reject") | same | "Dismissing…"; Send only greys | yes ✓ |
| Always approve this step / Send anyway / Check delivery | ReviewDecision | /decide | its busy word | yes |
| Edit the words; pick a version | ReviewDecision holdEdit, versionPick | POST /api/reviews/{rid}/held (debounced) | his words | yes |
| Edit To / CC | ReviewDecision envelope | PUT /api/reviews/{rid}/envelope | the address | no |
| Reply by email with the file; release a held draft | byEmail, release | /by-email, /release | busy word | busy |
| Attach / remove a file on a reply | ReplyFiles | POST/DELETE /api/reviews/{rid}/attachment | the file | busy |
| **Act card** | | | | |
| Post / Create / Approve | ActReview decide | POST /api/reviews/{rid}/decide | busy word + spinner | yes |
| Dismiss / Try again / Check / Post via browser | ActReview | /decide, /check, /via-browser | its busy word | busy |
| I'm done (a step) / Open the page / Fill it in securely | ActReview, OpenPage, FillLink | /decide, /page/open, /signin/link | busy word | busy |
| **Question cards** | | | | |
| A choice, Send answers | GeneralWorkspace answerAsk, AskedCard | POST /api/tasks/{id}/worker/answer or /assistant/messages | his answer as his line | busy (worker) / yes (chat) |
| **Message, idea and connection cards** | | | | |
| Send to agent on a card | assistantCards startAgent | /api/messages/{mid}/dispatch or op dispatch.prepare | "Handing it over…" | busy |
| Mark done on a reported card | assistantCards useClose | op task.complete + settle | "Closing…" | busy (two round trips) |
| Idea: make it a rule / add it | assistantCards | /api/assistant/ideas/{id}/{verb} | busy word | busy |
| Connection card: Check again / Restart | assistantCards | /api/connectors/{cid}/test, /wa/bridge/restart | "Restarting…" | busy / yes |
| **Bulk, held, queued, other task cards** | | | | |
| Bulk Run / Dismiss / Stop | BulkCard | /api/reviews/batch/{key}/run, /dismiss, /cancel | progress | busy / no |
| Held step press / held run Stop | HeldSteps | /decide, /runs/{run}/stop | busy | busy / no |
| Queued start Retry / Cancel | QueuedStart | /dispatch/retry, DELETE /dispatch | busy | busy |
| Landing keep / discard / revert | LandingCard | /landing, /landing/revert | busy | busy |
| Check-back × | CheckBackChip | DELETE /api/tasks/{id}/check-back | it goes (back with why on a refusal) | yes ✓ |
| Slot Don't send | SlotList | PATCH /checklist/{item} | it goes | no |
| Hand off, Email someone, New meeting, Share, Repo, Workstream, Undo | their cards | /handoff, /emails, /api/meetings, /api/shares, PUT /repo, /workstream, /restore | busy word | busy |
| **Task page** | | | | |
| Trust (person / organisation) | TaskPage trustPress | POST /api/tasks/{id}/trust | a starting turn | yes |
| Send to agent | sendToAgentPress | op dispatch.prepare | spinner + starting turn | yes |
| Run coding agent / Switch AI | TaskPage | /pause + op dispatch.prepare, /continue-work | spinner | busy |
| Who does it / Priority | TaskPage change | op task.set_kind / task.update | the pick | yes ✓ |
| Difficulty / data class | TaskPage judge | POST /api/tasks/{id}/judged | the pick on its mark | yes ✓ |
| Goal step tick | TaskPage tick | op task.check | the tick | yes ✓ |
| Goal step add, start, due date | TaskPage | op task.checklist, /steps/{id}/start, op task.update | the step / the day | no |
| To-do tick / add | TaskPage | op task.check / checklist | the tick / the row | yes |
| To-do note; note to a waiting agent; withdraw | TaskPage, ui | PATCH /checklist/{id}, POST/DELETE /waitroom | the note | no |
| Row calendar Accept / Decline | TaskPage calAnswer | POST /api/messages/{mid}/calendar | busy word | no |
| **New** | | | | |
| New "chat" Send | NewSheet submit | POST /api/start | his words as a sent line | yes (partly) |
| New agent / coding agent / Send / Goal / Note | NewSheet submit | POST /api/tasks (+ /dispatch), /api/outbox, /api/notes | spinner | busy |
| Tasks tab Create | TasksView | POST /api/tasks | spinner | busy |
| **Settings** | | | | |
| On/off switches, selects, chips, slider, text knobs | SettingsView saveSetting | PATCH /api/settings | the switch where he put it | yes ✓ |
| Rule switch | SettingsView togglePolicy | POST /api/policies | the switch | yes ✓ |
| Rule Save | SettingsView | POST /api/policies | "Saved" | no |
| Rule delete | SettingsView → removeNow | DELETE /api/policies/{id} | "Removing <it>…", then its Undo | yes ✓ |
| AI route switches, a rule's remove | RouteRules save | POST /api/ai/route_rules | the switch | yes ✓ |
| AI daily limit | RouteRules | PATCH /api/settings | the number | no |
| Phone chat pick / listens / walk here | SettingsView | /api/assistant/doorways(/listens), /api/concierge/handoff | busy | busy / no |
| This computer switch; morning digest; skill on/off | ThisComputer, MorningDigest, SkillShelf | PATCH /api/settings, POST /api/sources, PUT /skills/{slug}/enabled | the switch | yes |
| Trusted senders remove; routine write approve; saved sign-ins; memory mark | Settings panels | their routes | busy | busy |
| **Connections** | | | | |
| Card on/off; source switch; option switches | ConnectorsView / ConnectorDraft | POST /api/connectors, /api/sources | the switch (staged) | yes |
| Test connection | ConnectorsView runTest | POST /api/connectors/{cid}/test | "Testing…" | busy (leaves the machine) |
| Connect (mail / AI key) | ConnectorsView connect | /api/setup/first-run/key, /mail | spinner | busy (leaves the machine) |
| Add another → Add | ConnectorsView add | POST /api/connectors | "Adding…", new card after the reload | busy |
| Add a source | ConnectorsView | POST /api/sources | the row | no |
| Remove a source | ConnectorsView → removeNow | DELETE /api/sources/{id} | "Removing <it>…", then its Undo | yes ✓ |
| Sign in / out (Microsoft, ChatGPT, Teams) | ConnectorsView | /ms/signin, /chatgpt/signin, … | busy | busy (leaves the machine) |
| **Reports, routines, dashboards** | | | | |
| Run now | ReportsView runNow | POST /api/reports/{sid}/rerun | "Running…" | yes |
| A report's clock switch | ReportsView switchOn | POST /api/sources | the switch | yes ✓ |
| A routine's clock switch | WorkflowEditor toggle | POST /api/sources | the switch and its "on / off" | yes ✓ |
| Builder Save, Test, Preview, Replay; routine Run, Save, Fix | ReportsView, WorkflowEditor | /api/sources, /api/reports/preview, /api/workflows/… | busy | busy |
| Remove (report, routine, dashboard), a sign-in, Disconnect, Sign out | removeNow (every page's one road) | DELETE /api/sources/{sid} and the rest | "Removing <it>…", then its Undo | yes ✓ |
| Dashboard tile ask / Save / Run; a view's answer pick | DashboardEditor, ViewSpec | /api/dashboards/tile, /rerun, /view-answer | busy / the pick | busy / no |
| **Hub, wall, board** | | | | |
| Hub vote / retire / restore | HubView | POST /api/hub/{id}/vote, /retire, /restore | the score | no |
| Hub comment / post; board post | HubView, AgentWall | /api/hub…, /api/board/notes | busy | busy |
| Wall close a session | WallView | DELETE /api/terminals/{sid} | it goes | no |
| **Local only** | many | none | close, minimise, expand, more / less, menus, copy, help, filters | local |
