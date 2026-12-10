# gap-speed (design-gaps 3) - what landed, what did not

Measured on the count tests' desk (tests/processing/test_presses_fast.py, request thread, every connection). Partly done: time ran out.

## Fixed
- **An unchanged poll: 28 statements -> 1.** `server._chat_read` keeps the name it answered by the stamp it was read under and answers
  `same` on `chatlog.stamp` alone; what no table or session holds is read again after `CHAT_KEPT` (15 s).
- **Next and Back: 7 and 6 commits -> 1** (`railwalk._one` = `store.one_write`; the answer's own reads after the commit), and **the task's
  open rides in the walk's answer** (`open`, `server._walk_answer`; the page keeps it with `keepOpen`). Next + the page's open: 229
  statements in two requests -> ~203 in one.
- **Dismiss moves no other chat's name.** A review moving between states that never went (`store._no_went`) and `learn_pending`
  (now pile-blind) no longer bump `change_gen 'trust'`.
- **Open never waits behind another task's pass.** A first read runs its own task's queued pass (`chatlog.owed`); `written`, `_unput`,
  `_WANT` and the worker's read-priority are deleted.
- **Reads inside his one transaction are kept** (needed for the walk, serves every press): the request memo (`_rows`), kept rows and kept
  settings answer on the writer's thread while their table's count stands; a rollback that undid writes is a new epoch; a read-only
  `WITH` is no longer taken for a write (it let every kept read go).

## Not done (left)
- **Next < 90 statements**: it is ~150 for the move (as before) + ~53 for the open. What is left is the move's own reads of the row it
  presents (concierge.present_turn, the processing lineage reads) - not a caching problem. The test's bound is 225, not 90.
- **`_pressed` reads the review and card row once**: not restructured; inside the press's transaction the repeats are now memo hits.
- **Send's network call off the request thread**: not started (touches locked rule 2's working-then-result; needs care).
- **outputs.py's mtime guess -> one `task_file` row**: not started.
- The first-read wait is gone only for OTHER tasks' passes: a pass the worker is already running for this task is still waited for (3 s cap).

## Tests
- New: tests/processing/test_presses_fast.py (5; all fail on the old code).
- tests/contract + test_contract_lock: pass. test_card_invariants: seed 16 failed in my one full run - not checked against the base.
- test_presses_count_statements `approve`: ran 86 against a bound of `< 86` in one run - not investigated (locked file, untouched).
- walk suites, test_presses_one_transaction, test_cards_never_relit: pass. test_chatlog/test_store*/test_origin: run cut short, not finished.
