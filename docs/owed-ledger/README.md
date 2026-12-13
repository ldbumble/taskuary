# What is owed, on the opening page (website/browser/owed-rec.mjs, demo world, 1440x1000)

## before (origin/master)
owed rows on the opening page: 0
rail rows selected at start: 0
page errors: none

## after (owed-ledger)
owed rows on the opening page: 5
  - Tom Alvarez asked Sat 12 Dec ("Invoice 88213 - past due"), not answered Not owed
  - Ruth Bennett asked Sat 12 Dec ("did the overnight import finish? the dashboard still says ye…"), not answered Not owed
  - Priya Shah asked Sun 13 Dec ("New starter on Monday - laptop + accounts"), not answered Not owed
  - Marcus Reed asked Sun 13 Dec ("Month-end close is short by 4,180"), not answered Not owed
  - Promised Tom Alvarez to get back with a payment date on Fri 11 Dec, due Sun 13 Dec, not delivered yet Not owed
rail rows selected at start: 0
Not owed on the last row: 5 -> 4 rows; the card's top 356.375 -> 356.375
a row pressed opens its task (after-row-opens-its-task.png)
page errors: none

Watched: the owed card lands in the same frame as the day (read as the page mounts - an earlier cut drew it ~100 ms after and moved the walk buttons). The one shift left is the What's open card filling in after Counting..., on master too.
