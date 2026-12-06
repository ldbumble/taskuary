# Screen checks for the standing rules: what was built (2026-12-06)

The owner: "I need this perfect ... only general fixes, don't sprawl code." He kept finding regressions of things he had already
ruled on: a rail row selected at startup, artifacts off screen, his prompt spanning the full width, a broken report link, a task
taking 15 s to open, the working dots late or jumping, a settled card changing width.

This is one small suite that pins those rulings on the real page.

**Since 2026-12-06 it is one table with the walks' scorer** (the owner: his screen rules were judged in two places - here and in
`evals/score.py` - each with its own sampler, ids and numbers). What follows is as it stands now; the rows' first names are kept in the
"was" column and in the proof below.

## What it is

| file | what it holds |
|---|---|
| `evals/screenrules.py` | THE table: one row per screen rule (id, group, points, his words, one check), its numbers as named constants, and the one function that judges "nothing moved" (`Screen.still`). The walks' scorer (`evals/score.py`) and this suite both read it |
| `website/browser/probes/` | what the page is asked, as plain scripts both runners put into it as text: `sampler.js` (his screen after every paint that changed it, his hands' marks), `home.js`, `open.js`, `links.js`, `sticky.js`, `theme.js` |
| `website/browser/rule-checks.mjs` | the runner: starts the demo world (`harness.mjs`), plays nine scenes at 1400 and 1000 px, writes what the page recorded and runs `python -m evals rules <file>`. It judges nothing |
| `evals/shots.py` | the walk's camera: the same sampler and probes over DevTools, on every task of every road |
| `.github/workflows/ci.yml` | the `rule-checks` job (Linux, the runner's own headless Chrome), and `ci-required` waits for it |

No new framework and no new dependency. The widths are `website/src/chatLayout.js`'s (`CARD`, `BUBBLE`), held to the table's by a test.

Run it: `cd website && node browser/rule-checks.mjs [rule id ...] [--out results.json]`. About 4 minutes here; exit 1 when a row fails,
when a scene did not play, or when a row was judged at no width. A new ruling is a new row in `evals/screenrules.py`. A row that fails is
the product's to fix, never the row.

It asserts geometry and timing only. No row reads a word an agent wrote.

## The rows

The sampler reads the chat after every paint that changed it and keeps a frame each time something differs (`evals/README.md`, "His
screen, frame by frame"). Each of the thirteen rows this suite began with is a row of the table now - merged with the scorer's criterion
where one already judged the same thing - and is judged on every walk (n/a only where the situation never arose) and here on the demo world.

| was | the table's row | his rule | how the demo world shows it |
|---|---|---|---|
| `startup` | `truth.nothing_selected_at_start` | Nothing is selected on the rail or the home at startup | The page's first load of a freshly started app: no rail row is the current one, no task page is open, the hash names no task, and the rail's one tab stop is its first row. |
| `sides` | `truth.sides` | His lines are right-side bubbles; what comes back stands on the left | Every frame of every chat: each of his bubbles ends at the chat's right edge and is at most 75% of the chat; each card and view starts at the chat's left edge. |
| `width` | `cards.width` | Every card, artifact and table is the card's width (70% of the chat, at least 420 px, never wider than the chat); only a dashboard is wider | Each card and view where it first stands is the card's width (within the turn's own 8 px of gutter, never over); each table's box is no wider than a card. |
| `on-screen` | `truth.on_screen` | Nothing is off screen, at 1400 and at 1000 px | Every frame, both widths: nothing runs past the chat's edges, the chat does not scroll sideways, the page is no wider than the window. |
| `one-card` | `cards.one_waits_at_a_time` | Only one action card waits on screen | Every frame of every scene: never two cards in the waiting state in one chat. |
| `line-answered` | `truth.working_within_1s` + `truth.chat_only_grows` | After his line the working indicator shows under it within 300 ms, and nothing draws above his newest line | His line typed into the longest chat, the server's answer held 1.2 s: time from his Enter (marked in the page) to work drawn; nothing new, and never the indicator, above his line in any frame. |
| `press-answered` | `cards.result_on_its_card` | After his press the card shows it is at work within 300 ms | Send pressed on a letter's card, the answer held 0.8 s: time from the pointer going down (marked in the page) to the card leaving "waiting" - and its result stays on it. |
| `still-line`, `still-press`, `still-turns` | `truth.chat_only_grows` + `cards.keeps_its_size` | Nothing already drawn moves, resizes or goes away - during his line's turn, from a card waiting to settled, and while an agent's turns work, raise a card and end | The line scene, the press scene, and the demo's live scene (a thread with six replies, a view redrawn each time, then an invite card): every box keeps its left, top and width; only the item at the chat's foot may grow taller; nothing goes away. A card's own size is `cards.keeps_its_size`. |
| `links` | `truth.links_open` | A link in a chat or a report opens its target | The Assistant's link to a task and a chat's link to a report, each clicked where it stands: the task's chat, or the report, is on screen. |
| `opens-fast` | `truth.opens_under_1s` | Opening a task draws its chat in under 1 s, with one read | A rail row clicked from the home: ms to the chat's first item, and how many times the page read `/api/tasks/<id>/open` or `/conversation` (the browser's own resource entries). |
| `themes` | `truth.themes_render` | Light and dark both render | The same card in each: the page's theme, its background's brightness, the contrast of a card's words against the card (at least 3:1), nothing thrown by the page. |

Where a time is measured two ways there is one row with both bounds named in the table: 0.3 s from a press or an Enter the page itself
marked (this suite), 1 s from an act made outside the page on the runner's clock (the walk's scripted owner, over the API).

## Proof: each row fails on a broken build

Three scratch commits, local only, never pushed (`scratch/break-a`, `-b`, `-c`), each breaking the product on purpose. Every row
failed on at least one, and all pass on `rule-checks`.

That proof was made on the suite as first built (its own `rules.mjs`). The table keeps the property as tests: for each of the thirteen,
`tests/test_evals.py` (`THIRTEEN`) holds a painted screen with that one thing broken and the row that must then fail. The broken builds
themselves were not replayed against the one table.

| row | the break | what the row said |
|---|---|---|
| `startup` | the rail's first row drawn as the current one | "1 rail row(s) stand selected" |
| `sides` | his bubble given the chat's whole width; views pushed right | "his bubble ... 885x58 is not a right-side bubble"; "frame ... does not stand on the left" |
| `width` | the copy corner's margin put back on the whole turn (see the fix below) | "frame ... 596x359 is not the card's 620 px" |
| `on-screen` | views pushed 420 px right | at 1000 px: "67 px run past the window" |
| `one-card` | a passed card drawn in the waiting state | "#task=31: 2 cards wait at once" |
| `line-answered` | the working indicator hidden; then his lines ordered to the chat's foot | "the working indicator stood under his line never"; "item ... was drawn above his line" |
| `press-answered` | the card kept "waiting" while its send runs | "the card left "waiting" 1071 ms after the press" |
| `still-line` | the demo's line left unheard again (see the fix below) | "line ... went away" |
| `still-press` | a sent card given a 30 px left margin | "frame ... at 455,24 became 485,24 (going -> sent)" |
| `still-turns` | the turn-wide margin put back | "frame ... 459x410 became 459x391" |
| `links` | links to tasks and reports made unclickable | "#report=11 from task 32's chat opened #task=32"; "the demo offered no link to a task" |
| `opens-fast` | the open read slowed by 1.2 s; then read twice | "the chat was drawn after 1333 ms"; "the chat was read 2 times" |
| `themes` | a card's words darkened in dark | "dark: a card's words stand 1.4:1 on it" |

On `origin/master` as it stood (0211264) two rows fail: `width` and `still-line`. Those are the two findings below; the other eleven pass there.

## What the checks found in the product, and the fixes

Both are general and small, each with a test that fails on the old code.

1. **A card was two widths.** The copy corner's 28 px margin was put on the whole turn, and only once the turn had ended with words.
   So every card and view in an ended turn stood 20 px narrower than a card that waits (596 against 615 px at 1400), and a turn's
   words wrapped again as it finished. This is the "settled card changing width" shape. Fix: one CSS rule in
   `website/src/copyCorner.css` (+3 / -2) - the margin is the words' own, from their first word. Bundles rebuilt. Pinned by the `width` row.
2. **In the demo, his typed line left the chat.** A line typed into a demo task was kept but never heard, so when the answer came the
   line moved out of the chat and waited by the box, under its own answer. Fix: `server._demo_turn` hears it by the real road
   (`conversation.hear`, as `general.take_line` does), +5 lines. Test: `tests/test_demo.py::DemoChatTurnTests::test_his_line_stands_in_the_chat_above_its_answer`
   (+13). This is the demo's road only; the real road was already right.

Lines added in all: 285 for the suite, 25 for CI, 4 for the README, 8 of product code (2 removed), 13 of test.

## What the one table found on its first run (2026-12-06)

Every walk row is judged on the demo world now, and every frame is read - not only the last one of each chat. Twelve rows pass at both
widths (startup at 1400 only, the sticky head at 1000 only: the demo has no card taller than the chat at 1400). Three rows found something;
none was loosened, so the job is red until each is fixed in the product or ruled on:

1. **`truth.no_words_beside_a_waiting_card`, every run.** The demo's seeded "vendor spend" turn draws its words (257 characters) in the
   same turn as its waiting share card. A real agent's turn holds its words back while its card waits; this recorded one does not.
2. **`truth.on_screen`, some runs.** For 40-200 ms after any task opens, its chat is laid out about 370 px wider than its column, past
   the window's right edge, then snaps to its width (both widths, every task). Where the runner opens the task those frames are its own
   move and are left out; where the app opens it (the Assistant's answer to "open ...") they are his screen, and the row fails.
3. **`truth.no_flicker`, some runs.** After Send on a letter's card the rail row says "answered" 0.35-0.5 s before the task's header
   does; past 0.5 s the row fails.

The same table, read over a walk recorded before it (24 tasks on one road), failed `truth.chat_only_grows` on three tasks where the older
check had passed: one card drawn twice for a beat, two settled cards trading places after a press, and a routine's second run moving
what its first run had drawn by 19 px.

## Limits he should know about

- **A view shown again moves, and the row allows exactly that.** In the live scene the agent's one view is redrawn under the newest
  reply each time; it leaves its old place and everything under that place moves up. Locked rule 10 says nothing drawn moves; pillar 6
  says a view shown again is redrawn once. `still()` allows only this: what goes away must stand again whole in the same frame, and what
  stood under it moves by one and the same step. Anything else is a finding. If he rules that a redrawn view must stay where it first
  stood, the allowance is four lines to delete and the product change is in `chatlog.shown`.
- **A card's turn ending is not seen as its own frame.** The demo paints the invite card and its turn's end together, so the suite
  never watches a card stand in a working turn and then in an ended one. The `width` row covers the end state (a card in an ended turn
  is the same width as one that waits), which is what regressed. A real walk still watches the transition itself.
- **Startup is measured once per run**, at 1400. The demo's home is made afresh for a run and its start does not put the walk down
  the way a real relaunch does (`server._new_walk` is not on the demo's path), so a second start in the same run proves nothing. The
  relaunch itself stays pinned by `tests/contract/test_nothing_selected_at_startup_contract.py`.
- **The link to a task is clicked from another task's page.** The Assistant's answer to "open ..." opens that task itself, so a click
  on its link from there proved nothing; the runner moves to another task first, where the answer still stands.
- **After a press, "the indicator" is the card's own state.** In the demo a Send wakes no agent (and by locked rule 3 often should
  not), so the row times the card leaving "waiting", not dots under it.
- **Links**: the demo has a link from the Assistant to a task and from a chat to a report. It has no link inside a report to a task,
  so that one shape is not covered.
- **The live scene shows no working indicator at this pace.** The recorded turns begin and draw their view within about half a
  second and the page paints no dots in between. No row covers a turn started by an arrival, so nothing failed; it is noted, not fixed.
- **One sampler now.** `website/browser/probes/sampler.js` is what both the eval camera and this suite put into the page; the suite's own
  `rules.mjs` and the camera's Python string are gone.
- **The browser README said there are no browser tests** (removed 2026-11-21 because they pinned layouts). This suite is the one
  exception and the README now says so. It pins his rules as numbers from `chatLayout.js`, not a layout.
- **The job gates releases** (`ci-required` needs it). The two timed rows had wide margins here (indicator about 45 ms of 300, open
  about 180 ms of 1000); if a slow runner ever trips one, that is the first thing to look at.
