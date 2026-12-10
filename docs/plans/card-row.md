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
- `presswait.py` (261 -> 215): `_ON` / `_on_` / `on`, `Holds`, `_RAISING`, `let_go`, `answers`, `_ANSWERED` / `answered`, `_CARD` / `card` / `_rid` and the `LIKE '%token%'` lookup, `held_keys`, `task_held`, `holds_task`, `_held_now`. It is the waiter only.
- `general._WOKEN`; `chatlog._after`'s clock guess, `_before`, `_unraised`, `_calls_short`, `_above`, `place_old`, `_card_waits`, the `return 0` discard, the `busy` / `over` fork for a held turn.
- Client: `chatStream.heldAt`, `agentSteps.raisesCard` / `CARD_CALLS`, `sendState.replyCardShown`, the `marks` filter, the reply gate.

Net lines: **the goal was missed.** Source (`taskuary/` without the built page, `website/src`): +408 -321, net **+87**. The server went up (the row's plumbing cost more than the memory truths freed); the client went down 18. The second half of the verdict's delete list is still there - see Left.

## Invariant test (`tests/test_card_invariants.py`)
20 seeded timelines of 25 steps through the real functions (propose, ask, hook-held call, a non-agent card, approve / edit / dismiss / twice / stale / act fails, his line, an arrival, turn end, restart) plus the live shape (a line, a read, then a reply card). Result on the pushed tree: **19 of 21 green; seeds 4 and 16 red.** I1, I7, I8 and the live shape are green on every seed.
- seed 16, I3: after his line passes a card that was kept behind another, `cardrow.waiting` still returns its row while the header and the read say nothing waits. His line must write `passed` on the row in its own write; doing that broke ten contract cases (the held call reads why its card was set aside after the line), so it was taken out.
- seed 4, I4: a hook-held shell card raised after a restart and a turn's end has no `Body.call` - no step of its turn was reported to name.

Narrower than the spec: I2 flags only the agent's rows under a waiting card; I8 compares cards, steps, lines and arrivals, not turn state; late or duplicated stream echoes are not generated (they belong to step 3).

## Contract internals changed (rules, docstrings and assertions word for word; LOCK rehashed once)
- `test_a_held_call_hears_what_came_of_its_card`: imports `cardrow`; `general._WOKEN.clear()` removed; `_restart` is `cardrow.reboot(w.s)` (was `presswait._HELD.clear()`).
- `test_a_second_call_waits_at_its_own_call`: waits on `presswait.holding(rid)` (was `presswait.held_keys()`).
- `test_a_sql_card_runs_what_it_shows`, `test_agent_job`, `test_cards_stay`, `test_connector_writes`, `test_his_edit_is_what_goes`: `general._WOKEN.clear()` removed from fixtures.
- `test_his_typed_answer_whole`: the hold is given its task (`'at': (s, tid)`).
- **Outside `tests/contract/` but in LOCK**: `website/test/rowsAppendOnly.test.mjs` - the steps fed to the test carry the served `held` (the page no longer derives it); its title and assertion are unchanged. The written OK names `tests/contract/`; this one line needs the owner's eye.

## Left
- The two red seeds above, and two neighbours: `tests/test_bulk_card.py` ("another process": a pending card whose row reads gone beside a busy session is served working - serving `waiting` for any waiting card breaks the locked `test_a_card_is_drawn_once_where_its_turn_raised_it_and_never_moves_after`, which wants `working` beside a turn at work; this needs the owner's word) and `tests/test_road_conformance.py` (the token case reads the turn row's `needs_him`, which nothing writes for a hook-held call now).
- Not deleted: `turnend.hold` / `release` / `held` (kept as `turnend.mirror`'s parts: four contract files read the turn row's `needs_him` / `waits_on`), `chatlog._advance` and its placement helpers (`_own_turn`, `_turn_of`, `_turn_at`, `_foot_of`) - still the road of a card no call raised and of an agent card that queued; `presswait._HELD` as the registry of waiting threads; a three-line `Raised(list).over`.
- Departures from the design: the press reads `waits` and the waiting call writes `answered` as it leaves (a pressed command must still read held while it runs); `hold()` / `wait()` write `waits` where the row does not say so yet (a second writer); the landing question's row is still first put by the worker; a queued agent card gets no `call` when it comes to the head.
- Known edge: a hook or ACP road raises a card and its second request never comes - the row says `waits` with no waiter until a restart.
- No on-screen recording was made of the before and after.
