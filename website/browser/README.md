# Browser harness

There are no browser tests: the owner removed them (2026-11-21) - they pinned layouts and broke on every redesign while catching
nothing the screen did not show. A screen change is checked by looking at it.

The one exception is `rule-checks.mjs` (the owner, 2026-12-06: "I need this perfect ... only general fixes, don't sprawl code"): his standing
screen rules, one row each in `rules.mjs`, checked on the demo world in CI's `rule-checks` job - geometry and timing, never a layout or a word.
`node browser/rule-checks.mjs [rule id ...] [--out results.json]`; a new ruling is a new row, and a row that fails is the product's to fix.

What is here drives the real app for a walk or a recording:

- `real-run.mjs` starts an isolated app (its own `TASKUARY_HOME`, a Vite server, Chrome) and prints `READY <url> <home>`;
  `user.mjs` and `real-lib.mjs` press and read it like the owner does.
- `recorder.mjs` records a scenario's screen to watch before and after a fix.
- `harness.mjs` is the server and browser fixture they share.
- `press-keep.mjs` holds the demo world up and `press-measure.mjs <label>` presses the buttons of a day once each as a hand does (`press-lib.mjs`:
  the pointer travels, rests, goes down, comes up - never `element.click()`), records each, and says which took one click, where the click
  went, how far the button moved while the pointer was down, and the milliseconds from the release to the first change on screen.

Use Node 22 (`npm exec --yes --package=node@22 -- node real-run.mjs`).
- `goal-walk.mjs <goals/shape.json>` plays a shape (New, a press 100 times, Search, a mail arriving, waiting on the agent) on the running app
  and says after every step what the owner would mind: `watch.mjs` reads the screen every 100 ms for a flicker, a jump, a blank beat, junk
  words or a thing drawn twice; the outbox says whether a press sent more than once; the rail whether a row stands twice. Each step leaves its
  screenshot and the walk `goal-<shape>.md`. `goals/` holds the shapes every pass replays - a finding becomes a shape there.
- `putdown-rail.mjs <out> [routine|plain|card] [--walk] [--closed] [--last] [--slow] [--older]` presses Mark done on a routine's task, a plain
  task and a task whose card waits, and logs every frame's rail from the press: the row must leave in one step, never move first.
- `allread-end.mjs <out>` walks the demo world to its last FYI batch and presses All read, next: what the table holds each frame, and the
  answer's time.
