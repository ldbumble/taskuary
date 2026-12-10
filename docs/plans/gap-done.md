# gap-done: Done, Next, Back and a row click answer at once (2026-12-10)

The owner: "next and back buttons on tasks still takes a good 5 seconds", "hitting done should be instant as well, basically like hitting
next..". His "Done instant like Next" overrules the page's 900 ms beat. Brief: `plan-check.md`, Symptom 1, Exact changes 1-2. On `gap-speed`.
- **A. Done closes the row first.** `concierge.close_task` writes the close; the agent's stop (`terminal.close`, `behind=True`), a running
  write-up's wait and `serve.stop_task` run on a thread (`_stop_behind`). `railwalk._LOCK` is no longer held across them.
- **B. The page.** The 900 ms beat is deleted (`pressResult.js`); a press made while a walk move is out is queued and sent after it
  (`funnelPile.moveQueue`); Done paints the next row at the press on Next's own road; Back's task is read ahead beside Next's.
- **C. No press builds the rail.** Back, Next and Done read the rail already known (`railwalk._known`); every answer carries `walk.above`
  and `walk.below` off the rows the move held, so the route's second look (`peek`) is gone; the rail rides an answer only while warm.
  `railwalk.line()` keeps the line of the rows last asked: one sort a press, not five.
- **D.** `tests/processing/test_moves_instant.py` (count tests' desk, 4 agent threads writing), `website/test/movesInstant.test.mjs`.
## Server side, ms (median / worst), agents writing
| press | before (plan-check) | after (with gap-speed's open riding in the answer) |
|---|---|---|
| Next | 76 / 233 | 51 / 61 |
| Back | 217 / 576 | 55 / 80 |
| row click | - | 49 / 64 |
| Done, no live agent | 102 / 974 | 63 / 87 |
| Done, agent's stop 3 s + kept server 3 s | 6,085 (run on the old code) | < 150 |
| a Next / Back / click right behind that Done | 3,038-3,179 | < 150 |
| rail builds inside a press | Back, and Next's peek | 0 |
Plus 900 ms on the page before Done asked: now 0.
## Not done, and found
- No browser recording, no Windows, no real CLI stop timed. The page's "0 awaited requests" test is pure functions and source pins.
- A heading's click (`section`), the Walk button (`start`) and a click on a row a press changed (`open`, `_moved`) still build the rail.
- Back or Next on a rail one arrival stale answers off it until the page's own read lands (as the page's Next already did).
- Red on the base, untouched: `test_walk_api::test_the_concierge_routes_are_wrappers_of_the_walk` (on gap-speed); `test_load_reads_once`
  first screen and `test_presses_count_statements` send, approve (on card-row; not re-run on gap-speed).
## REVIEW-2 FIXED (2026-12-10; `gap-review-2.md`, gap-done 1-4)
1. **A stale stop no longer ends a new agent**: `concierge._stop_behind` holds the session live at the press; after a write-up's wait it ends
   that one only, and only while the task still reads closed (`test_moves_instant::test_a_stop_that_waited_on_a_write_up_...`).
2. **A stop is owed until it is true**: table `owed_stop` (task, that session, who pressed); `concierge.stop_owed` is the one road that
   finishes it - the close's thread, the clock (`waitroom.tick`), the start - and the only writer of "Stopped the agent", once the session is
   gone. `terminal.close` keeps a session whose close raised (`UNCLOSED`) for the next try and the app's shutdown (`..::test_a_stop_that_raises_...`).
3. **Quit inside the window**: `stops_settled` deleted (no product caller); the start calls `concierge.stops_owed`; `serve.resume` ends a kept
   run whose task is closed (`..::test_a_start_finishes_...`, `test_held_steps_one_card::test_a_restart_follows_a_kept_run_only_while_...`).
4. **150 ms kept**: alone, `-p no:xdist`, 5 runs in a row green - median / worst ms: Next 39-54 / 52-77, Back 41-55 / 49-75, click 37-54 / 44-70,
   Done 50-62 / 64-75 - on a box NOT quiet (two other suites, load 1.6-5.2 on 4 cores). CI runs it without xdist; the file's head says so.
- Not done: the start's call is pinned by reading `server._lifespan`, not by a start; an agent's process that outlived a crashed app is not
  looked for; no recording. "Stopped the agent" now lands 2-7 s behind Done. `test_closing_the_task_ends_the_server_its_press_kept` waits for
  the stop behind the press (it read the server gone the instant the close returned).
