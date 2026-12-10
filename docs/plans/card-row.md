# The card row: what was built on `card-row` (2026-12-10)

Base `origin/master` ea2f338. The agreed core of `card-core-verdict.md` and `fresh-design.md` steps 0-2b. Not built: the stream writer / cursor (fresh-design step 3).

## Built
- **One stored fact** (`taskuary/cardrow.py`): a card's chat row carries `Body.call` (the key of the step that raised it), `Held` = waits | answered | gone and `Boot` (the process whose thread waits). Columns added in `store.py`; opening a store marks every `waits` of an older process `gone`.
- **Raise** (`chatlog.raise_card`, from `store.add_review`): the row is written by the raising call, on its thread, with its call - chosen by row order, never a clock. A call its road reports late is linked by one UPDATE. Bulk and tabs: one row when the call has filed it whole. A card no call raised keeps queue-then-foot.
- **Press** (`verdicts._pressed`, inside `store.one_write`): reads `Held` off the row. waits: the waiter is released and nobody is woken; gone: it executes and wakes once (`gone -> answered` on the row replaces `general._WOKEN`).
- **One state**: needs-him = `cardrow.waiting(store, tid)`; a turn is served `waiting` from the row, not from a session's memory.
- **Served `held`**: each open call of a waiting card's turn is sent `held: raised | held`, on reads and live pushes.
- **A step arriving while a card waits is kept** (was `return 0`: discarded and remembered as written - the words cut mid-sentence), drawn under the card once it is settled.
- **Client**: `heldAt`, `raisesCard`, `replyCardShown`, the `marks` filter and the reply gate are gone. Cause of the dropped card found: `TaskPage.jsx` declares a local `isOpen` (the section's) that shadowed `cardView.isOpen`, so the reply gate was always no.

## Deleted
DELETED_LIST

Net lines: NET_COUNT

## Invariant test (`tests/test_card_invariants.py`)
20 seeded timelines of 25 steps through the real functions (propose, ask, hook-held call, a non-agent card, approve / edit / dismiss / twice / stale / act fails, his line, an arrival, turn end, restart) plus the live shape (a line, a read, then a reply card). INVARIANT_RESULTS

Narrower than the spec: I2 flags only the agent's rows under a waiting card; I8 compares cards, steps, lines and arrivals, not turn state; late or duplicated stream echoes are not generated (they belong to step 3).

## Contract internals changed (rules, docstrings and assertions word for word; LOCK rehashed once)
- `test_a_held_call_hears_what_came_of_its_card`: imports `cardrow`; `general._WOKEN.clear()` removed; `_restart` is `cardrow.reboot(w.s)` (was `presswait._HELD.clear()`).
- `test_a_second_call_waits_at_its_own_call`: waits on `presswait.holding(rid)` (was `presswait.held_keys()`).
- `test_a_sql_card_runs_what_it_shows`, `test_agent_job`, `test_cards_stay`, `test_connector_writes`, `test_his_edit_is_what_goes`: `general._WOKEN.clear()` removed from fixtures.
- `test_his_typed_answer_whole`: the hold is given its task (`'at': (s, tid)`).
- **Outside `tests/contract/` but in LOCK**: `website/test/rowsAppendOnly.test.mjs` - the steps fed to the test carry the served `held` (the page no longer derives it); its title and assertion are unchanged. The written OK names `tests/contract/`; this one line needs the owner's eye.

## Left
LEFT_LIST
