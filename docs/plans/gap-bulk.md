# gap-bulk: a bulk run on its card's row (design-gaps 6, 2026-12-10)

Base `origin/card-row` b4d28ce. Branch `gap-bulk`.

## Fixed
- **The run is stored once.** Where it stands (running | cancelling | stopped | finished, the process and the run's id) is `Body.run` of its
  card's chat row (`cardrow.run` / `run_set`); what it did with each item is that item's review row (`review.Went`: ok | left | why not).
  Every count (`bulkcard.state`) is counted off those rows, so nothing is kept twice.
- **A second press carries on.** Counts are never reset: only the rows that still wait are done, a row an earlier press failed is tried again.
- **A restart tells the agent.** `terminal` startup calls `bulkcard.cut`: each run an older process left under way is written stopped
  (`cardrow.cut`, once) and ONE event is filed on its task naming the items that went and those that did not, off each card's own record.
  What is left of a cut run (or of one a newer press took over) writes nothing: its end is written only by the run whose id the row holds.
- **List or tabs is decided once, at the call** (`agenttools._many` writes `review.Form` with `Batch`): a post naming a network for each entry
  (`networks`) is tabs, anything else given as `items` is the list. `cardrow.tabs` is the one reader; a list of two kinds of act no longer
  stands as tabs. Rows filed before are given their form once, as the column is added.
- **The press is O(N).** Per item: one read of the run's state by key, one `UPDATE ... SET Went`, one push. The N-row JSON read twice and
  written once per item is gone, and "what the chat moved past" is asked once a press, not once a row (also in `proposals._written_past`).
- **The page is pushed, not polled.** Each item's wake-up carries the count (`task-changed` with `batch`); `BulkCard.jsx` draws the bar
  from it and from what its card row serves (`chatlog.serve`: `run`). The 1 s interval, its GET and its re-read of the task per tick are gone.

## Deleted
The `batch:<key>` setting (and old ones, at migration), `bulkcard.BOOT` / `KEY` / `_save` / `running`, `cardqueue.is_set` and its three
per-call `SELECT ... WHERE Batch=?`, the page's poll (`read`, `marks`, `changedRef`, `setInterval`), `run.rows` on the page.

Net lines: **the goal was missed.** Source (`taskuary/*.py`, `website/src`): +174 -83, net **+91** (the cut event, the run's id guard and
the migration cost more than the blob freed); with tests and this note +322 -144.

## Tests
- `tests/test_bulk_card.py`: 5 letters, the app going down in the third -> stopped, one event naming the 2 that went and the 3 that did
  not, the next press sends the 3, "5 of 5" and the answer names all 5; statements per item equal for 10 and 200; a list whose first row was
  dismissed keeps the rest lit through a restart; three older tests now write the run where the run does (`mark`).
- `website/test/bulkCard.test.mjs`: the bar follows pushes with 0 reads and 0 task re-reads; `newest` (served vs pushed).

## Left
- **Seed 40** (first row dismissed, restart, 99 rows set aside): the direct shape passes on this branch; I did not reproduce the red seed
  on the old tree in the time, so the test pins the shape without a proven red-before.
- **Membership in one place**: `cardrow.members` / `tabs` are the readers for the store-side questions, but `chatlog._advance`, `_card_of`,
  `settle`, `serve` and `cardqueue._turn` still filter rows by `Batch` in memory (five places). Folding them needs card-row's `_advance`
  shrink (gap 4) to land first.
- The statement test would also pass on the old tree (its O(N^2) was bytes of JSON, not statements); it is a guard, not a red-before.
- `GET /api/reviews/batch/{key}` stays: three contract files read it. The page no longer calls it.
- The run is still carried by a thread of the app (something must do the sends); its truth no longer lives there.
- Unticked rows still live only in the page. No on-screen recording was made.
