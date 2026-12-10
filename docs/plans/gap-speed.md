# gap-speed (design-gaps 3, and 9's file item) - what landed, what did not

Measured on the count tests' desk (tests/processing/test_presses_fast.py; every connection, counted, never timed).

## Fixed
- **An unchanged poll: 28 statements -> 1.** `server._chat_read` keeps the name it answered under the stamp it was read at.
- **Next / Back: 7 / 6 commits -> 1** (`railwalk._one`; the answer's reads after the commit), **the task's open in the walk's answer**
  (`open`, kept by the page with `keepOpen`). Next + the page's own open: 229 statements in two requests -> 202 in one.
- **Dismiss moves no other chat's name**: a review moving between states that never went (`store._no_went`) and `learn_pending` no
  longer bump `change_gen 'trust'`.
- **Open waits behind no other task.** `chatlog.written`, `_unput`, `_WANT` deleted; a read runs its own task's queued pass (`owed`).
- **A press reads its card row once** (`verdicts._pressed` -> `presswait.holding`, `cardrow.answer`, one guarded write).
  Approve: 104 on the base, over its locked bound of 86 -> under it; Send 202, over its 197 -> under it.
- **Send may answer at its claim** (`decide` body `behind`): the one press road on its own thread; refusals before the act are the
  answer as ever; at the claim (`store.outside`) the answer is `working`, the card reads pressed from its stored claim, the result is
  written and pushed as the press ends; a second press while it runs does nothing. A restart finds the stored claim (as before).
- **Which turn made a file is one `task_file` row** (`outputs.keep_turn`): by what the file says (a hash) against its last row, never
  its mtime. The `<turn>.json` sidecars (read into rows once), `_kept_copy`, `_turns_made` and the server's by-the-clock `at_turn`
  fallback for files are gone; a write to the rows moves the chat's name.
- **Reads inside one transaction are kept** (every press): the request memo, kept rows and kept settings answer on the writer's thread
  while their table's count stands; a rollback that undid writes is a new epoch; a read-only `WITH` is no write; a setting written
  inside it is patched into the kept settings after its commit (the base patched the first one in before it).

## Not done
- **Next < 90: not reached - 202** (bound in the test: 210). Nothing is read twice any more; what is left is ~45 for the item's read
  picture before our own words are mirrored onto it (`store.processing_own_words`), ~45 for the row's recommended move and hold, ~60 for
  the open. Under 90 needs those three to share one task snapshot - a change to concierge.present_turn, not a cache.
- **The page does not ask for `behind` yet**: its Send still waits for the whole answer. The press's answer shape (`working`, then the
  card by push) belongs with gap-page's rows; Send-and-close's walk move needs the result and was not reworked.
- **`CHAT_KEPT` (15 s) stays**: files a turn made now move the stamp, but an installed CLI and the browser pane have no stored fact.
- A first-seen file no turn ever recorded is still placed by `since` (its mtime against the turn's start); `outputs.his`/`sent` still
  compare a clock to say a file is as he attached it.

## Tests
New: test_presses_fast.py (8), test_store_hotpaths (3), test_task_outputs (1). See the final report for the suites run and their results.
