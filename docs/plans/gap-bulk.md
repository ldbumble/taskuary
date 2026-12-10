# gap-bulk: a bulk run on its card's row (design-gaps 6, 2026-12-10)
Base `origin/card-row` 7eb5b19 (rebased once). Branch `gap-bulk`.

## Fixed
- **The run is stored once.** Where it stands (running | cancelling | stopped | finished, its process and id) is `Body.run` of its card's
  chat row (`cardrow.run` / `run_set`); what it did with each item is that item's review row (`review.Went`: ok | left | why not). Every
  count (`bulkcard.state`) is counted off those rows.
- **A second press carries on.** Counts are never reset: only rows that still wait are done, a row an earlier press failed is tried again.
- **A restart tells the agent.** Startup (`terminal`) calls `bulkcard.cut`: each run an older process left under way is written stopped,
  once, and ONE event names the items that went and those that did not, off each card's record. What is left of a cut run writes nothing.
- **List or tabs is decided once, at the call** (`agenttools._many` writes `review.Form` with `Batch`; `cardrow.tabs` the one reader).
  A DEPARTURE from "items vs networks": a post that names a network for each entry is tabs (`networks` becomes exactly that, and the locked
  `test_cards_stay_contract` raises tabs through `items` with a `network` each); anything else is the list. Two kinds of act in one `items`
  no longer stand as tabs. Older rows are given their form once, as the column is added.
- **The run's own writes are O(N)**: per item one keyed read of the run, one `UPDATE ... SET Went`, one push; the N-row JSON per item is gone.
- **The page is pushed, not polled.** Each item's wake-up carries the count (`task-changed` + `batch`); `BulkCard.jsx` draws from it and from
  what its card row serves (`chatlog.serve`: `run`). The 1 s interval, its GET and the task re-read per tick are gone.
- **Membership**: `cardrow.members` (the store) and `cardrow.mates` (rows in hand) answer "which rows are this card's" for
  `chatlog._advance` (settle, waits-while-any, first-row), `_card_of`, `filing`, `serve` and `card.tie`.

## Deleted
The `batch:<key>` setting, `bulkcard.BOOT` / `KEY` / `_save` / `running`, `cardqueue.is_set` / `is_tab` and their per-call
`SELECT ... WHERE Batch=?`, six in-memory `Batch ==` filters, the GET route's `views`, the page's poll and `run.rows`.
Net lines: **the goal was missed** - source is up about a hundred lines (the cut event, the run's id guard, the migration and cardrow's
functions cost more than the blob freed).

## Tests (red on card-row)
- `tests/test_bulk_card.py`: 5 letters, the app down in the third -> stopped, one event naming the 2 that went and the 3 that did not, the
  next press sends the 3, "5 of 5", the answer names all 5; what the run writes for an item is the same for 10 and 200 (count and bytes).
- `website/test/bulkCard.test.mjs`: the bar follows pushes with 0 reads and 0 task re-reads; `newest`. `tests/test_card_invariants.py`
  (not locked): its bulk hooks follow the stored run.

## Left
- **Seed 40 is not fixed; it needs the owner's word.** Its cause (card-row.md): `line > bulk > dismiss > restart` - `conversation.hear`
  sets aside every card pending at the hear, so the list raised after his unheard line goes dark at the restart. Hearing by the line's own
  time fixes it but breaks the locked `test_his_line_over_a_step_handed_to_him_on_a_page...` and the owner-ruled Hillside case (2026-11-16:
  a draft written by a turn that never read his line IS set aside at the hear). Tried, reverted. A list with its first row dismissed and
  no unheard line stays lit through a restart on card-row already (checked at 100 rows).
- **A second O(N^2) outside the run**: each sent letter rewrites the task's whole `Checklist` (a to-do a letter): 83 KB an item at 100.
- `cardqueue._turn` still keys a card by its `Batch` (a key, not a filter). `GET /api/reviews/batch/{key}` stays for three locked tests.
- The run is still carried by a thread of the app; its truth no longer lives there. Unticked rows still live only in the page (a column
  and a route of their own - not small). No on-screen recording was made.
