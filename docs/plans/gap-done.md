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
