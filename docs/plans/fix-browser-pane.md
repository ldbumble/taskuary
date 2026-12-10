# The browser's view beside the chat (branch `fix-browser-pane`, base `merge-1209`, 2026-12-10)

**The shape.** A chat's agent opens a page; at 1400 x 900 the live view is drawn over the right half of the chat. Measured before the
fix on the real page (fixture world, a step handed to him): chat column 434-1355 px, view 849-1355, the card ending at 1075 - 226 px of
it, and the agent's words, under the view. At 1000 px: view from 663, card to 865.

**Why.** `browserSplit.chatShare(layout, quiet, share)` gave a chat (`quiet`) the whole slot and `SessionPane` laid the view over it
(`position: absolute`, its foot measured off the chat's box by an observer); a terminal shared the slot. That was put in on 2026-12-09
so a standing card would not narrow when the view opened (490e059). Two roads for one thing, and the chat's road hid what it covered.

**The fix, at that one source** (website/src: +26 / -23 lines)

| where | what |
|---|---|
| `browserSplit.js:225` | `chatShare(layout, share)`: the one place a slot is shared, a chat's and a terminal's alike. No `quiet`. |
| `TerminalView.jsx:823, 901, 914` | the view and the edge it folds to are flex columns of the slot; the overlay, its shadow, its z-index and the footer observer are deleted (+5 / -16) |
| `Artifact.jsx:87` | `useKeptWidth` reads the width a frame is **drawn** at (its own observer), not the one it was first laid at: a task opened with its view beside it laid its section 1355 px wide for a beat before its 939 px slot was read, so a card kept 420, was drawn 368, and grew to 420 at his Hide |
| `ReviewDecision.jsx:719` | a step's page line holds the room of both things it says ("open beside this card" / "not open on your screen"): at 1000 px the longer one wrapped a row more at his Hide and the card grew 156 -> 174 px |

After, same page: 1400 px - chat 434-845, view 845-1355, card 455-824; hidden - chat 434-1335, edge 1335-1355. 1000 px - chat 424-659,
view 659-955, card 445-638; hidden - chat 424-935. The chat's box (what he types) narrows and widens with the chat.

**The test (geometry, no wording)**

- `website/browser/probes/sampler.js:67` - a frame's `cover`: px of the chat's width under anything of the task's page that is not of
  the chat, read by where things stand (`elementFromPoint` at the chat's right edge, three heights), never by a name.
- `evals/screenrules.py:308` - `truth.on_screen` fails on a frame with a `cover` (one condition in the existing row, no new row).
- `website/browser/rule-checks.mjs:129` - scene `browser`, in CI's `rule-checks` job at 1400 and 1000 px: the view open beside a chat,
  his Hide, shown again; every row of the table judges it. The demo opens no browser, so this scene runs in the fixture's world.
- `website/test/paneBesideChat.test.mjs` (rewritten, was the overlay's test), `website/test/sampler.test.mjs`, `tests/test_evals.py:790, 832`.

Old source, new scene: `FAIL truth.on_screen - 47 px of the chat (452-1337) stood under what is laid over it` at both widths (488 px
once the sampler read the whole view), and `cards.keeps_its_size 420x102 -> 420x120` at 1000. New source: every row passes on the scene
at both widths. `npm test` 2151 pass; `tests/test_evals.py`, `tests/test_contract_lock.py` pass. Screenshots looked at, both widths,
open and hidden.

**One row read more exactly** (`evals/screenrules.py:229`, `truth.no_flicker`): a jump is the top of his view **and** its foot moving up.
At his Hide in a narrow chat the box under the chat goes back to one row, the view grows and stays at its end (as the locked
`chatReflow` test requires) - the old reading called that a 106 px jump. Same answers wherever the view's height does not change.

**For the owner to rule on**

1. **A card that stood before the view opened narrows while it is open, and comes back at Hide.** It cannot both keep its width and
   stay out from under the view: at 1400 px a 620 px card leaves the view 265 px, at 1000 px 75 px. The rule table holds a card's size
   through a column change (`still()`), so a scene with an older card would fail `cards.keeps_its_size`; this scene's card is raised
   beside the view, as on the real run, and keeps its box. A card first drawn beside the view keeps that narrower width after Hide.
2. **At 1000 px the chat beside the view is 235 px** (the rail takes 424). Nothing is covered and Hide gives it back, but it is tight.
   A wider share for the chat, or the view folded by default under some slot width, changes what he sees - not done here.
3. **`rule-checks` was already red on `merge-1209`** in this run, unchanged by this branch: the `press` scene does not play (no chat
   offers a Send), so `cards.result_on_its_card` is judged nowhere, and the demo's live scene scrolls up 73 px at 1000 px.
