# gap-small: gap 9's small ones and the dead-code list (2026-12-10)

Base `origin/card-row` at `7eb5b19ce`. Product code (taskuary, website/src): 18 files, +242 -232. Tests: +446 -262. All five items built.
## Fixed
- **(a) A hand-off is one stored record, its step card.** What it was, its tab, when it was handed and which process watches it are on
  the step card's own row (`review.Hand`; `pagestep.hand / handed / once`). `browsergate.HANDS`, its lock and `_DONE_AT` (a ten-second
  clock for "said once") are gone: after a restart his I'm done told the agent a step with no words, on whatever tab was shown, and the
  tab handed to him was no longer his. Test: `test_browser_done_is_a_press.py::...test_a_restart_keeps_what_the_hand_over_was_its_tab_and_its_once`
  (fails on the old code); the two `..._after_a_restart_wakes_..._exactly_once` pins stay.
- **(b) Where a browser post stands is one column, `review.Post`** (handing | posting | handed | unconfirmed | posted | done), the only
  store: written once per step (`decide_review`, `review_result`, `review_post`), read by `cardqueue` alone. The four JSON keys (`browser`,
  `posting`, `told`, `acted`) and both LIKE lookups (`sitepost.sweep`, `browsergate.holding`) are gone; old rows are read into the column
  once and the keys taken out. A late "told" no longer writes a stale result over one that said posted. Test: `test_one_card.py::
  test_where_a_browser_post_stands_is_its_one_column_and_a_late_told_moves_nothing_back` (the migration included).
- **(c) Trust starts the agent or says why, by one road** (`server._trust_start`): a press that left someone untrusted on the task said
  nothing. Test: `test_trust_buttons.py::test_a_trust_that_leaves_another_stranger_on_the_task_says_who_still_holds_it`.
- **(d) The gate's sequence written once** (`gate.judged`, both roads; `test_acp_road.py::test_a_held_call_is_read_by_the_gates_sequence_once`)
  and **a rule's kind is its key's line** in `scopes.CODE_HOST` (`_SHIP`, `_GONE`, `_kind_of` gone; `test_shellgate_trusted.py::
  test_a_code_host_steps_kind_is_its_keys_line_never_the_words_he_is_shown`). The stranger floor (`gate._floor`) keeps its own order.
- **(e) Deleted, each after a grep:** `general.earlier`, `scopes.DEFAULT_SCOPE` (and `/api/scopes`' `defaults`), `'earlier': []` in the
  chat payload and its fold, `completionLine`, `completionFact`, `closesItself`, `timelinePhases`, `replyEnvelope`, `sendBlockLine`,
  `FALLBACK_BLOCK`, with the tests that pinned only them. (`turnend.held` went on card-row itself.)
- A chip label quoted in `chatStream.js` and its test names an invented sender.

## Left, and why
- (a) The worker request stays the step's own open/closed record (`workerstate`, shared by every ask), so a hand-off is two stored
  records, not one; nothing of it is in memory. The row's `Held` is still the raising call's once: the step's own onces are on `Hand`.
- (a) `browsergate.HANDS` stays as an empty name: two locked contract files clear it in their setup. Removing it needs the owner's OK.
- (b) `result.done` stays in the JSON as the words of what came of it (the agent and the card say it); no state is read from it.
- (e) `chatlog.missing` (`tests/conftest.py` runs it after every test); `presswait.holding`'s `at=None` branch (~12 locked contract
  tests call it); `flowBreaks`, `forgetStatuses` (test-only, in files gap-page rewrites); `bulkcard.BOOT` (gap-bulk's).
- A hand-over's step card is drawn by the worker, a beat after its review: its facts are on the review row for that reason.

## Tests
- Touched modules pass: trust, stranger, phone, origin, acp road and coding, shell gate, presspolicy, approval corpus, browser gate,
  browser done, browser workflow, action cards, one card, every card kind, events, agent sends, approve carries on, api, road conformance.
- `tests/contract` + lock: pass, no contract file or LOCK edited. Website: 2154 pass; built, `taskuary/web` committed.
- `test_card_invariants` (62): seeds 40 and 50 fail on `origin/card-row` unchanged too (its plan lists both). Under `-n` seeds 3, 15, 43
  failed once each and pass alone. `test_bulk_card::test_a_card_a_call_waits_at_...` failed on the earlier base; not rechecked on the new.
