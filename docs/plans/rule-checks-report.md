# Screen checks for the standing rules: what was built (2026-12-06)

The owner: "I need this perfect ... only general fixes, don't sprawl code." He kept finding regressions of things he had already
ruled on: a rail row selected at startup, artifacts off screen, his prompt spanning the full width, a broken report link, a task
taking 15 s to open, the working dots late or jumping, a settled card changing width.

This is one small suite that pins those rulings on the real page. Branch `rule-checks`, not merged.

## What it is

| file | lines | what it holds |
|---|---|---|
| `website/browser/rules.mjs` | 132 | the table: one row per rule, the in-page sampler, and the one function that judges "nothing moved" |
| `website/browser/rule-checks.mjs` | 153 | the runner: starts the demo world (`harness.mjs`), plays eight scenes at 1400 and 1000 px, hands each row what the page painted |
| `.github/workflows/ci.yml` | +25 | the `rule-checks` job (Linux, the runner's own headless Chrome), and `ci-required` waits for it |
| `website/browser/README.md` | +4 | says what the one suite is |

No new framework and no new dependency: the harness, puppeteer-core and the demo world were already there. The widths come from
`website/src/chatLayout.js` (`cardPx`, `bubblePx`), the same numbers the locked layout test holds, so the rule and the check cannot drift.

Run it: `cd website && node browser/rule-checks.mjs [rule id ...] [--out results.json]`. About 3 minutes here; exit 1 when a row fails.
A new ruling is a new row in `rules.mjs`. A row that fails is the product's to fix, never the row.

It asserts geometry and timing only. No row reads a word an agent wrote.

## The rows

The sampler reads the chat after every paint and keeps a frame each time something differs: the chat's left and right edge, every
item, card, view, table and bubble as left / top / width / height (top counted from the chat's first line, so a chat that only grows
at its foot never changes one), each card's state, the working indicator's place, and how many px run past the window.

| row | his rule | how it is measured |
|---|---|---|
| `startup` | Nothing is selected on the rail or the home at startup | The page's first load of a freshly started app: no rail row is the current one, no task page is open, the hash names no task, and the rail's one tab stop is its first row. |
| `sides` | His lines are right-side bubbles; what comes back stands on the left | Every chat on the rail: each of his bubbles ends at the chat's right edge and is at most 75% of the chat; each card and view starts at the chat's left edge. |
| `width` | Every card, artifact and table is the card's width (70% of the chat, at least 420 px, never wider than the chat); only a dashboard is wider | Every chat on the rail: each frame is `cardPx(chat)` wide (within the turn's own 8 px of gutter, never over); each table's box is no wider than a card. |
| `on-screen` | Nothing is off screen, at 1400 and at 1000 px | Every chat, both widths: nothing runs past the chat's edges, the chat does not scroll sideways, the page is no wider than the window. |
| `one-card` | Only one action card waits on screen | Every frame of every scene: never two cards in the waiting state in one chat. |
| `line-answered` | After his line the working indicator shows under it within 300 ms, and nothing draws above his newest line | His line typed into the longest chat, the server's answer held 1.2 s: time from Enter to the indicator standing under his bubble; nothing new, and never the indicator, above his line in any frame. |
| `press-answered` | After his press the card shows it is at work within 300 ms | Send pressed on a letter's card, the answer held 0.8 s: time from the pointer going down to the card leaving "waiting". |
| `still-line` | Nothing already drawn moves or resizes during and after his line's turn | The same scene: every box keeps its left, top and width; only the item at the chat's foot may grow taller; nothing goes away. |
| `still-press` | A card keeps its place and size from waiting to settled, and so does everything around it | The press scene, through waiting, going and sent, and the line that lands under it. |
| `still-turns` | Nothing already drawn moves or resizes while an agent's turns work, raise a card and end | The demo's live scene (a thread with six replies, a view redrawn each time, then an invite card), from its first turn to the card waiting. |
| `links` | A link in a chat or a report opens its target | The Assistant's link to a task and a chat's link to a report, each clicked: the task's chat, or the report, is on screen. |
| `opens-fast` | Opening a task draws its chat in under 1 s, with one read | A rail row clicked from the home: ms from the pointer going down to the chat's first paint, and how many times the page read `/api/tasks/<id>/open`. |
| `themes` | Light and dark both render | The same card in each: the page's theme, its background's brightness, the contrast of a card's words against the card (at least 3:1), no page error. |

## Proof: each row fails on a broken build

Three scratch commits, local only, never pushed (`scratch/break-a`, `-b`, `-c`), each breaking the product on purpose. Every row
failed on at least one, and all pass on `rule-checks`.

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
- **After a press, "the indicator" is the card's own state.** In the demo a Send wakes no agent (and by locked rule 3 often should
  not), so the row times the card leaving "waiting", not dots under it.
- **Links**: the demo has a link from the Assistant to a task and from a chat to a report. It has no link inside a report to a task,
  so that one shape is not covered.
- **The live scene shows no working indicator at this pace.** The recorded turns begin and draw their view within about half a
  second and the page paints no dots in between. No row covers a turn started by an arrival, so nothing failed; it is noted, not fixed.
- **`evals/shots.py`'s sampler was not reused.** It is a Python string for the eval camera, keeps no left edge or width for anything
  but cards, and samples at 50 ms. The suite's own sampler is 35 lines and reads after each paint; the working-indicator marks are the same ones.
- **The browser README said there are no browser tests** (removed 2026-11-21 because they pinned layouts). This suite is the one
  exception and the README now says so. It pins his rules as numbers from `chatLayout.js`, not a layout.
- **The job gates releases** (`ci-required` needs it). The two timed rows had wide margins here (indicator about 45 ms of 300, open
  about 180 ms of 1000); if a slow runner ever trips one, that is the first thing to look at.

## CI on the branch

`rule-checks`, `build-web` (the committed bundle matches its source) and `docker` are green on the branch; the job takes just under 4 minutes.

The run as a whole is not green, and the cause is on master, not here: `tests/processing/test_presses_count_statements.py::test_his_words_on_an_item_start_its_task_without_waiting_on_anything`
fails on master's own commits (625-642 statements against its bound of 520, on Windows, macOS and Linux alike). A bisect names
e88c30f ("Send to agent opens its chat on the start's own answer"): the start's answer now carries the chat, and that read is counted
in the press. Whether the bound moves or the read is trimmed is the owner's call under design rule 6, so this branch leaves both alone.
One Windows job also failed once on `tests/test_suggest.py::test_the_keystroke_list_stays_fast_with_a_system_named`, a timed test
(11 ms a keystroke against 10) that this branch does not touch.

The branch was merged up to master (558b9da) after the first run, the bundle rebuilt, and every row passes on the merge.
