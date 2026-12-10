# gap-done: Done, Next, Back and a row click answer at once (2026-12-10)

The owner: "next and back buttons on tasks still takes a good 5 seconds", "hitting done should be instant as well, basically like hitting
next..". His "Done instant like Next" overrules the page's 900 ms beat. Brief: `plan-check.md`, Symptom 1 and Exact changes 1-2.

## What changed
- **A. Done closes the row first.** `concierge.close_task` writes the close; the agent's stop (`terminal.close`, `behind=True`), a running
  write-up's wait and `serve.stop_task` run on a thread (`_stop_behind`). `railwalk._LOCK` is no longer held across them.
- **B. The page.** The 900 ms beat is deleted (`pressResult.js`); a press made while a walk move is out is queued and sent after it
  (`funnelPile.moveQueue`); Done paints the next row at the press on Next's own road; Back's task is read ahead beside Next's.
- **C. No press builds the rail.** Back, Next and the Done's "left" read the rail already known (`railwalk._known`); every answer carries
  `walk.above` and `walk.below` off the rows the move held, so the route's second look (`peek`) is gone; the rail rides an answer only
  while warm. `railwalk.line()` keeps the line of the rows last asked: one sort a press, not five.
- **D.** `tests/processing/test_moves_instant.py` (count tests' desk, 4 agent threads writing) and `website/test/movesInstant.test.mjs`.

## Timings, server side, ms (median / worst)
| press | before (plan-check, agents writing) | after (this branch, same desk, agents writing) |
|---|---|---|
| Next | 76 / 233 | 35 / 49 |
| Back | 217 / 576 | 38 / 40 |
| row click | - | 35 / 43 |
| Done, no live agent | 102 / 974 | 47 / 62 |
| Done, agent's stop 3 s + kept server 3 s | 6,085 (run here on the old code) | < 150 |
| a Next / Back / click right behind that Done | 3,038-3,179 | < 150 |
| rail builds inside a press | Back, and Next's peek | 0 |
Plus 900 ms on the page before Done asked: now 0.

## Not done, and found
- Not recorded in a browser, not run on Windows, no real CLI stop timed. The "0 awaited requests" page test is pure functions and source pins.
- A section heading's click (`railwalk.section`), the Walk button (`start`) and a click on a row a press changed (`open`, `_moved`) still build.
- A Back or Next onto a rail one arrival stale answers off it until the page's own read lands (as the page's Next already did).
- Fails on the base too, untouched here: `test_load_reads_once` (first screen 156 statements, bound 70), `test_presses_count_statements` send 203/197, approve 98/86.
- `origin/gap-speed` did not exist: based on `origin/card-row`.
