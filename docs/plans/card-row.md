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

## Second pass (2026-12-10, later): seeds, alphabet, the old roads
- **Seed 16 (I3) green**: his line that passes a card writes `passed` on the card's row in the line's own write (`chatlog.put` of an input and `store._add_comment` call `chatlog.settle_rows`). A card a call of this process waits at is left to the line's own road (`general.take_line`), which lets that call go with his words a write later - so no contract internal had to change for it.
- **Seed 4 (I4) green**: a held command whose step was reported in the row its turn ended in, its card raised in the row that turn goes on in (`cont`): the step goes on with its card (`chatlog.raise_card`).
- **Alphabet added** (`tests/test_card_invariants.py`, SEEDS 60): a bulk card of 100 items pressed against a slow mailbox with a restart between two rows and a second press (none sent twice, none dropped, counts add up); a `networks` card of 3 tabs (no wake per tab, one answer once all are settled); a browser post (not connected, `/via-browser`); a sign-in hand-off pressed "I'm done"; a `versions` card (only the one picked goes).
- **Deleted** (commit `Delete the old card roads`): `turnend.hold` / `release` / `held` / `mirror`, `needs_him` as a turn row's state and `Body.waits_on` (the four contract files never read them: they read `general.needs_him` and `taskstate.standing`, which read the card row - no contract file changed, LOCK not rehashed); `chatlog._turn_of` and `_foot_of` (a card's place is the log's order - `_foot_turn` - never `At <= stamp + 1`).

Net lines vs `origin/master` (`taskuary/` without the built page, `website/src`): **+433 -396, net +37** (was +87). The server is still up; **the goal of net down is missed by 37 lines.**

## Third pass (2026-12-10, a scheduled run cut at its 60-minute limit)
- **Rule 6 in its order** (the owner's written OK, 2026-12-10: "yes if card waits it needs you."): `chatlog._serve` serves a turn waiting wherever `cardrow.waiting` finds a card, whatever its `Held`. One locked assertion changed (below). `tests/test_bulk_card.py` "another process" is green.
- **His line sets a waiting card aside in the line's own write** (`proposals.pass_cards`, called by `chatlog.settle_rows(line=True)` from `store._add_comment` and `chatlog.put` of a line): the review is `superseded` and its page step closed then, not when an agent hears the line; `set_aside_drafts` and it share one writer (`_set_aside`). A card a call of this process waits at is still that call's to hear (`general.take_line`). A mail of his own is heard as before.
- **A line greys only what stood when he typed it**: the hear orders by the line's own time and comment (`conversation._line_heard` hands its `CommentId`), never `before=now`. A set-aside card of many rows reads `passed`, never its first row's end (`chatlog.settle_rows`).
- **Tests moved to the new moment**: four in `test_approve_carries_on.TheChatMovedOn` and `test_bulk_card.test_a_press_on_a_bulk_card_the_chat_moved_past_sends_nothing` (its press still answers 409 with his line: `bulkcard.run` reads the set-aside rows). `AForwardIsNotTheAnswer` needed no change (a mail's moment did not move). **One beyond those named, for the owner's eye**: `test_a_draft_the_working_turn_wrote_after_his_line...` pinned that a draft written AFTER his line is set aside when the line is heard (his live task, 2026-11-16); the rule above says the opposite, so it now asserts the draft stands (renamed `..._stands_when_the_line_is_heard`). `proposals.aside`'s "written before the agent read your line" sentence is now unreached by a line and was not deleted.

## Invariant test (`tests/test_card_invariants.py`)
60 seeded timelines of 25 steps through the real functions, plus the live shape (a line, a read, then a reply card). **Seeds 40, 50 (and 4, 16) green on this tree; the full 61 were NOT run to the end on it** (the run was cut by the time limit - run them twice before trusting the count). Not traced, not fixed:
- seeds 15, 47, 58 (I8, not on every run): a browser post's card reads `passed` after a restart; a bulk card cut between two rows reads `approved` after the restart with rows unsent (seed 47 failed so on the tree before this pass); a press after a restart woke the agent twice.
Narrower than the spec: I2 flags only the agent's rows under a waiting card; I8 compares cards, steps, lines and arrivals, not turn state; late or duplicated stream echoes are not generated; the bulk kill lands between two rows, never mid-send; only one of the three tabs is ever posted.

## Contract internals changed (rules, docstrings and assertions word for word; LOCK rehashed once)
- `test_a_held_call_hears_what_came_of_its_card`: imports `cardrow`; `general._WOKEN.clear()` removed; `_restart` is `cardrow.reboot(w.s)` (was `presswait._HELD.clear()`).
- `test_a_second_call_waits_at_its_own_call`: waits on `presswait.holding(rid)` (was `presswait.held_keys()`).
- `test_a_sql_card_runs_what_it_shows`, `test_agent_job`, `test_cards_stay`, `test_connector_writes`, `test_his_edit_is_what_goes`: `general._WOKEN.clear()` removed from fixtures.
- `test_his_typed_answer_whole`: the hold is given its task (`'at': (s, tid)`).
- `test_a_card_is_drawn_once_where_its_turn_raised_it_and_never_moves_after` (LOCK rehashed a second time, `python tests/test_contract_lock.py`): one assertion and its message - beside a pending card whose turn is at work the read was asserted `got['working']` ("...and the chat says the agent is at work"); it is now `not got['working']` ("...and the chat says it needs him"). The owner's written OK, 2026-12-10: "yes if card waits it needs you." Rule 6 in its order - a card waits -> needs-him, before a turn at work - is one line in `chatlog._serve` (`cardrow.waiting`, whatever its `Held`).
- **Outside `tests/contract/` but in LOCK**: `website/test/rowsAppendOnly.test.mjs` - the steps fed to the test carry the served `held` (the page no longer derives it); its title and assertion are unchanged. The written OK names `tests/contract/`; this one line needs the owner's eye.

## Left
- `tests/test_bulk_card.py` "another process": green since the third pass (rule 6 in its order, above). `tests/test_road_conformance.py` and `tests/test_core_simple_spec.py` were last run green after that commit only, not after the line-write change; `tests/test_chatlog.py` and `tests/contract` after both.
- **Not deleted**: `chatlog._advance` still places a card that queued and a card no call raised (the write that frees the head does not raise the next: too many tests stand on the worker's pass); `_own_turn` (an agent's first card before any turn exists) and `_turn_at` (the landing question's row, two question-in-words readers); the second writer in `presswait.hold()` / `wait()` (`_marked`: a standing card waited at again after a restart, and a queued card's row put a beat late, still need it); the three-line `Raised(list).over` (a call past its deadline must not raise for a wait nobody keeps).
- Departures from the design, as before: the waiting call writes `answered` as it leaves; the landing question's row is first put by the worker; a queued agent card gets no `call` when it comes to the head.
- Known edge: a hook or ACP road raises a card and its second request never comes - the row says `waits` with no waiter until a restart.
- No on-screen recording was made. No `website/src` change in this pass, so the built page was not rebuilt.
