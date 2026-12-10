# gap-small: gap 9's small ones and the dead-code list (2026-12-10)

Base `origin/card-row` at `b4d28ce8e`. Net without the built page: 20 files, +166 -211. Three of five items done; (a) and (b) are NOT built.

## Fixed
- **(c) Trust starts the agent or says why, by one road.** `server._trust_start` is the one answer for the task pressed and for every
  other task the trust released: how it started, or one line of what the press changed and what still holds the task. A press that left
  someone untrusted on the task (they wrote between his press and its start) answered `started: ''` with no word; it now says who still
  holds it, in the hold's own words. The route's try/except, the released tasks' copy of it and `_trust_said` are folded into it.
  Test: `tests/test_trust_buttons.py::test_a_trust_that_leaves_another_stranger_on_the_task_says_who_still_holds_it`.
- **(d) The gate's sequence written once.** `gate.judged` is the one read of a call (debugging door, read wall, outside the sandbox, the
  shell's grammar); the ACP answer read every held call, then `gate.check` read it all again. Test: `tests/test_acp_road.py::
  test_a_held_call_is_read_by_the_gates_sequence_once`.
- **(d) A rule's kind is its key's line.** `scopes.CODE_HOST` rows are (words, Authority, kind); shellgate's `_SHIP`, `_GONE` and
  `_kind_of` (the kind matched back from display words) are gone. Test: `tests/test_shellgate_trusted.py::
  test_a_code_host_steps_kind_is_its_keys_line_never_the_words_he_is_shown`.
- **(e) Deleted, each after a grep:** `general.earlier`, `turnend.held`, `scopes.DEFAULT_SCOPE` (and `/api/scopes`' `defaults`),
  `'earlier': []` in the chat payload and the fold that read it (`GeneralWorkspace.jsx`), `completionLine`, `completionFact`,
  `closesItself`, `timelinePhases`, `replyEnvelope`, `sendBlockLine`, `FALLBACK_BLOCK`, and the tests that pinned only them.

## Not built
- **(a) The hand-off as one `page_step` card row.** Still four records (the worker request, the review, `browsergate.HANDS`, the watch).
  The symptom is pinned and holds on card-row: `tests/test_browser_done_is_a_press.py` `..._after_a_restart_wakes_a_live_agent_exactly_once`
  and `..._a_resting_agent_exactly_once` (these pass on the old code too - a pin, not a fix).
- **(b) The browser post's state as one column.** Not started. The state is `FinalText.result`'s keys (`browser`, `posting`, `told`,
  `acted`, `done`); its writers are `proposals.post_via_browser` / `hand_post`, `sitepost._note`, `cardqueue.went_up` / `_settle` /
  `done`; its direct readers `cardqueue.handed` / `posting` / `post_state` / `posted`, `card.py:328, 387`, `sitepost.sweep`'s LIKE.
  A column derived from the JSON would be a second copy, so nothing half-way was added.

## Left of (e), and why
- `chatlog.missing`: `tests/conftest.py:1080` runs it after every test (the suite-wide compare). Not dead.
- `presswait.holding`'s `at=None` branch: called by ~12 locked contract tests (`presswait.holding(rid)`); needs the owner's OK.
- `flowBreaks`, `forgetStatuses`: test-only, in files gap-page rewrites (`chatStream.js`, `basicFlow.test.mjs`); left to that branch.
- `cardrow.boot`: no longer a duplicate (the store's constructor stopped marking boots in `b4d28ce8e`). `browserview.HINT`: already gone.
  `bulkcard.BOOT`: gap-bulk's.
- The stranger floor (`gate._floor`) still reads the door and the wall in its own order (its floor check sits between them).

## Tests
- Touched modules: trust, stranger, phone, origin, acp road and coding, shell gate, presspolicy, approval corpus, browser gate, api, road
  conformance, run-another - pass. Website: 2154 pass, built, `taskuary/web` committed.
- `tests/contract` + lock + invariants: 1091 pass; `test_card_invariants` seed 16 fails (I3, header working over `cardrow.waiting=r:4`)
  - on `origin/card-row` unchanged too. Seed 15 failed once under `-n 4` and passes alone.
- `tests/test_chatservers.py::MattermostTests::test_the_window_is_milliseconds...` failed once; not checked against the base.
