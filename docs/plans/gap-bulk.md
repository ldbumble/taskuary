# gap-bulk: a bulk run on its card's row (design-gaps 6, 2026-12-10)

Base `origin/card-row` b4d28ce. Branch `gap-bulk`.

## Fixed
- **The run is stored once.** Where it stands (running | cancelling | stopped | finished, the process and the run's id) is `Body.run` of its
  card's chat row (`cardrow.run` / `run_set`); what it did with each item is that item's review row (`review.Went`: ok | left | why not).
  Every count (`bulkcard.state`) is counted off those rows.
- **A second press carries on.** Counts are never reset: only the rows that still wait are done, a row an earlier press failed is tried again.
- **A restart tells the agent.** `terminal` startup calls `bulkcard.cut`: each run an older process left under way is written stopped
  (`cardrow.cut`, once) and ONE event is filed naming the items that went and those that did not, off each card's own record. What is left of
  a cut run writes nothing: a run's end is written only by the run whose id the row holds.
- **List or tabs is decided once, at the call** (`agenttools._many` writes `review.Form` with `Batch`; `cardrow.tabs` the one reader).
  THE RULE, a departure from "items vs networks": a post that names a network for each entry is tabs (`networks` becomes exactly that, and
  the locked `test_cards_stay_contract` raises tabs through `items` with a `network` each); anything else given as `items` is the list. A
  list of two kinds of act no longer stands as tabs. Rows filed before are given their form once, as the column is added.
- **The run's own writes are O(N).** Per item: one read of the run's state by key, one `UPDATE ... SET Went`, one push. The N-row JSON
  written per item is gone; "what the chat moved past" is asked once a press, not once a row.
- **The page is pushed, not polled.** Each item's wake-up carries the count (`task-changed` with `batch`); `BulkCard.jsx` draws the bar from
  it and from what its card row serves (`chatlog.serve`: `run`). The 1 s interval, its GET and its re-read of the task per tick are gone.
- **Membership**: `cardrow.members` (the store's read) and `cardrow.mates` (among rows in hand) answer "which rows are this card's" for
  `chatlog._advance` (settle, waits-while-any, first-row), `_card_of`, `filing`, `serve` and `card.tie`.

## Deleted
The `batch:<key>` setting (old ones at migration), `bulkcard.BOOT` / `KEY` / `_save` / `running`, `cardqueue.is_set` and `is_tab` with their
per-call `SELECT ... WHERE Batch=?`, six in-memory `Batch ==` filters, the GET route's `views`, the page's poll and `run.rows`.

Net lines: **the goal was missed** - see the final report for the measured figure (source is up: the cut event, the run's id guard, the
migration and the membership functions cost more than the blob freed).

## Tests (`tests/test_bulk_card.py`, `website/test/bulkCard.test.mjs`)
- 5 letters, the app going down in the third -> stopped, one event naming the 2 that went and the 3 that did not, the next press sends the
  3, "5 of 5", the answer names all 5. Red on card-row.
- What the run writes for one item is the same for 10 and 200 (statements and bytes). Red on card-row (the blob grew with the card).
- A list whose first row was dismissed keeps the rest lit through a restart. **Green on card-row too**: see Left.
- The bar follows pushes with 0 reads and 0 task re-reads; `newest` (served vs pushed).

## Left
- **Seed 40** (first row dismissed, restart, 99 rows set aside): not reproduced. On untouched card-row, 100 rows with the first dismissed
  (by the route, with a call waiting, with the turn ended) all stay lit after `cardrow.reboot` + `advance`; I found no record of the seed
  and no commit that names it. The test pins the shape only.
- **A second O(N^2) outside the run**: each sent letter rewrites the task's whole `Checklist` (one to-do a letter): 83 KB an item at 100.
- `cardqueue._turn` still keys a card by its `Batch` (a key, not a filter). `GET /api/reviews/batch/{key}` stays for three locked tests.
- The run is still carried by a thread of the app; its truth no longer lives there. Unticked rows still live only in the page (a column and
  a route of their own - not small). No on-screen recording was made.
