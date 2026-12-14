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

## Server: before → after (ms; median / worst of 2 runs × 5 presses)

"Before" is `origin/walk-instant`, "after" is this branch. Both were measured on the same machine with the same harness.

| press | route | idle before | idle after | busy agent before | busy agent after | statements before → after |
|---|---|---|---|---|---|---|
| Trust | POST /api/tasks/{id}/trust | 355 / 533 | 59 / 74 | **945 / 1609** | **16 / 21** | 5,063 → 755 |
| Row click on the rail | POST /api/walk/open | 64 / 256 | 47 / 83 | **236 / 1637** | **106 / 246** | 889 → 495 |
| Remind me | POST /api/tasks/{id}/remind | 44 / 138 | 43 / 138 | **82 / 1657** | **49 / 106** | 502 → ~400-1,400 * |
| Next | POST /api/walk/next | 23 / 121 | 24 / 133 | 22 / 25 | 26-50 / 95-115 | 259 → 299 |
| Back | POST /api/walk/back | 19 / 27 | 23 / 29 | 22 / 26 | 24-26 / 27-42 | 157 → 177 |
| Mark done | POST /api/walk/leave | 35 / 43 | 37-47 / 50 | 62 / 114 | 42-62 / 64-221 | 369 → 375-428 |
| All read | POST /api/funnel/settle | 7 / 8 | 6 / 9 | 15 / 47 | 12-14 / 43 | 65 → 45-67 |
| Send (reply card) | POST /api/reviews/{id}/decide | 27 / 43 | 26-51 / 58 | 48 / 71 | 32-52 / 58 | 285 → 221-305 |
| Approve (act card) | POST /api/reviews/{id}/decide | 28 / 30 | 19-20 / 31 | 22 / 27 | 21-24 / 40 | 241 → 185 |
| Dismiss | POST /api/reviews/{id}/decide | 20 / 25 | 20-22 / 37 | 35 / 38 | 26-31 / 42 | 230 → 228 |
| His line in a task | POST /api/tasks/{id}/assistant/messages | 10 / 15 | 10 / 14 | 11 / 15 | 11 / 14 | 93 → 87 |
| Reply on an FYI | POST /api/messages/{id}/reply | 12 / 16 | 12 / 22 | 16 / 18 | 14 / 16 | 149 → 144 |
| Search | GET /api/search | 15 / 28 | 16 / 26 | 16 / 30 | 17 / 37 | 254 → 268 |
| Send to agent | POST /api/tasks/{id}/dispatch | 5 / 7 | 7 / 9 | 8 / 10 | 7 / 8 | 30 → 39 |
| Stop agent | POST /api/tasks/{id}/agent/stop | 5 / 6 | 5 / 6 | 8 / 9 | 6 / 7 | 16 → 15 |
| New task | POST /api/tasks | 5 / 5 | 5 / 8 | 6 / 6 | 6 / 7 | 37 → 38 |
| Settings toggle | PATCH /api/settings | 5 / 5 | 5 / 16 | 6 / 9 | 6 / 6 | 13 → 13 |
| Open a task | GET /api/tasks/{id} | 10 / 18 | 11 / 19 | 19 / 27 | 20-22 / 177-226 | 81 → 76-192 |
| Open its chat | GET /api/tasks/{id}/conversation | 6 / 9 | 7 / 10 | 9 / 12 | 9-10 / 12 | 43 → 61 |
| The rail (the page's read behind a press) | GET /api/funnel/pile | 50 / 447 | 45-65 / 450-580 | 49 / 298 | 160-215 / 880-1,790 ** | 732 → 1,571-3,246 |

More presses on the same stopwatch, this branch only (ms; idle median / worst, busy agent median / worst, statements):

| press | route | idle | busy agent | statements |
|---|---|---|---|---|
| Not ours chip | POST /api/concierge/propose + /api/operations/{id}/execute | 70 / 98 | 90 / 539 | 412 |
| Proposal Cancel | DELETE /api/operations/{id} | 8 / 10 | 83 / 221 | 101 |
| Priority | op task.update | 11 / 15 | 10 / 17 | 52 |
| Reopen | op task.reopen | 28 / 35 | 34 / 367 | 351 |
| Step tick | op task.check | 8 / 13 | 11 / 25 | 19 |
| Difficulty pick | POST /api/tasks/{id}/judged | 9 / 11 | 10 / 10 | 51 |
| Note to a waiting agent | POST /api/tasks/{id}/waitroom | 7 / 12 | 5 / 10 | 12 |
| Workstream pick | PUT /api/tasks/{id}/workstream | 6 / 11 | 8 / 12 | 147 |
| Rule switch | POST /api/policies | 5 / 8 | 9 / 10 | 8 |
| AI route switch | POST /api/ai/route_rules | 9 / 10 | 14 / 140 | 9 |

The chip's 70 ms is the one-row lookup every move on an item makes (`funnel.next_item`'s keyed build): it reads the shared rail's
snapshot, updating it first for every write since its mark, the agent's included. That is the same cost as a row click's and Remind me's.

Lock waits: under the busy agent, no press waited more than 1 ms on `store.lock` (one Send waited 21 ms once). None waited at all on the
rail's build lock, before or after. The writer lock was never what made a press slow. The time went on work the press did that belonged to
someone else:

- Trust judged every stranger's task in the home again.
- A lookup of one row waited for the membership worker to catch up with the agent's writes on another task. It waited `SETTLE_WAIT`
  (1.5 s) twice, which is the 1.6 s worst case above and the shape of the owner's 0.3-3.5 s.

\* Remind me's statements swing with how many of the agent's dirty rows the press's own read of the rail picks up (`store._rail_read`
updates the shared rail cache for every write since its mark). Its time no longer does.
\** Measured alone (`ONLY='rail read'`), the rail read under load is 59 / 151 now and 90 / 191 on the base. The full-run figure depends on
what the earlier presses left on the home (Trust starting a person's tasks, and so on). It is the page's read behind a press, at most once a
second while writes land (AssistantView `onLive` wait). It is listed under "still slow" below.

## Browser: release → first visible change / its result (ms; every request held 500 ms)

| press | view | before | after |
|---|---|---|---|
| Settings switch (on, then off) | Settings → Notifications | 537 / **1,105** | 6 / **1** |
| Section heading on the rail | rail | 64 / 34 † | 60-102 / 32-41 |
| Next | walk bar | - | 86 / 25 |
| Next again, pointer left on it | walk bar | - | 66 / 39 |
| Back | walk bar | - | 64 / 576 ‡ |
| A rail row | rail | - | 80 / 35 |
| Walk me through my tasks | day opener | 15 / **614** | 33 / **96-111** |
| The up arrow, Assistant's box | chat | - | 24 / 14 |

† In this world the heading's first row was already the item on the table, so both builds went straight back to it. The heading now
presses that row (the same road as a row click) instead of asking the server which row it is.
‡ Back draws the row above at the press (frames: the new task's header and chat are up at once). Its action bar stays greyed until the
task's own read lands, by the owner's ruling of 2026-11-09 ("greyed out until you can click it again", `actionRow.heldRow`), and the
location hash moves with that read.

Idle (no delay), `press-measure.mjs`: Walk me through 18 / 207, Next 146 / 90, Back 58 / 102, a rail row 100 / 47, Send on a reply card
62 / 6, the up arrow in a task 14 / 6. Every one was a single click.

## What was fixed, and how

1. **Trust judges only the tasks its person wrote on** (`origin.held_tasks`).
   - A trust is a person's. The press remembers whoever wrote on the task (`senders.vouch`), plus the outside author a forwarded mail
     carries, so only a task one of those addresses wrote on, or rides in forwarded, can be let go.
   - It used to judge every held task in the home: about 5,000 statements and up to 1.6 s.
   - An organisation, a tracker's source or an alert's source still reads every held task.
2. **A lookup never waits on another writer's census** (`processing_unread.build`).
   - A row opened, or the table's item read before Remind me, reads the rows it names as they stand, with membership as last reconciled.
   - Only a lookup that finds nothing waits for the worker.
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
4. **The stopwatch itself.**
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
- The locked contract tests (`tests/contract`) were not touched and pass.

## Still slow, and why

- **The rail read after an agent's step** costs about 150 ms of CPU on a 3,000-row home.
  - It is spread thin across presenting every row: `funnel_presentation.present` attaches and orders 3,111 rows, and `order_key` runs
    about 6 times per row per read.
  - It is behind the answer (the page reads it at most once a second while writes land). But it is CPU every other request shares through
    the GIL, so it is what still stretches a press's worst case under load (Next 95-115 ms worst).
  - Timed piece by piece after one agent line: `_patched` 60 ms (the keyed build still reads every item's snapshot, its stamped leads and
    its thread index to card one row), `present` 28, `alerts` 10, the rest under 5 each.
  - Placing only the remade rows by bisect halved the order keys per read (5,874 → 2,767) but saved no time, so it was not kept.
  - Keeping each item's lead lines by its view hash took `stamped_leads` from 5.8 to 3.2 ms, too little to keep. Under cProfile it had
    looked five times larger.
  - The fix is making the keyed build and the presentation incremental per moved row, as `_patched` already is for the cards. That is a
    larger change than this round.
- **A press's own read of the rail updates the shared cache for everyone's writes** (`store._rail_read`). A lookup during an agent's run
  re-projects the agent's task too, which is why Remind me's statements swing.
- **The held action bar after Next and Back** stays greyed until the new item's read lands (‡ above). This is by ruling. Making those
  buttons queue instead of grey would need the owner's OK.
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
| Difficulty / data class | TaskPage judge | POST /api/tasks/{id}/judged | the pick | no |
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
| Rule Save / delete | SettingsView | POST/DELETE /api/policies | "Saved" / Undo | no |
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
| Add / remove a source | ConnectorsView | POST/DELETE /api/sources | the row | no |
| Sign in / out (Microsoft, ChatGPT, Teams) | ConnectorsView | /ms/signin, /chatgpt/signin, … | busy | busy (leaves the machine) |
| **Reports, routines, dashboards** | | | | |
| Run now | ReportsView runNow | POST /api/reports/{sid}/rerun | "Running…" | yes |
| A report's clock switch | ReportsView switchOn | POST /api/sources | the switch | yes ✓ |
| A routine's clock switch | WorkflowEditor toggle | POST /api/sources | the switch and its "on / off" | yes ✓ |
| Builder Save, Test, Preview, Replay; routine Run, Save, Fix | ReportsView, WorkflowEditor | /api/sources, /api/reports/preview, /api/workflows/… | busy | busy |
| Remove (report, routine, dashboard) | ReportsView, WorkflowEditor, DashboardEditor | DELETE /api/sources/{sid} | Undo line | no |
| Dashboard tile ask / Save / Run; a view's answer pick | DashboardEditor, ViewSpec | /api/dashboards/tile, /rerun, /view-answer | busy / the pick | busy / no |
| **Hub, wall, board** | | | | |
| Hub vote / retire / restore | HubView | POST /api/hub/{id}/vote, /retire, /restore | the score | no |
| Hub comment / post; board post | HubView, AgentWall | /api/hub…, /api/board/notes | busy | busy |
| Wall close a session | WallView | DELETE /api/terminals/{sid} | it goes | no |
| **Local only** | many | none | close, minimise, expand, more / less, menus, copy, help, filters | local |
