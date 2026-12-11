VERDICT: MERGE AFTER
# one-loop recheck (2026-12-11), cold, on the delta `46a3091a2..origin/one-loop` (`792aaa0`, 20 commits)
Read: CLAUDE.md (locked 1-14), docs/plans/one-loop.md, one-loop-final.md on origin/one-loop-final (MERGE AFTER, list E).
## List E
1. Revert 83b0aac - **done** (45b4602). gate.py `_no`/`_heard` are byte-for-byte the pre-83b0aac code; `Refused`, `owed`, `NO_AGAIN`
   gone, no caller left. acp.py:78 `ENDS_TURN` picks Codex's `denied` over `abort`: additive, the adapter's own option. test_acp_road.
2. Queued press dead end - **done** (7bd704a). terminal.py:424 (pty end), acpcoding.py:613/:625 (close, _gone) -> terminal._ended ->
   verdicts.after_turn; `_QUEUED.pop` makes a second exit a no-op. test_held_steps_one_card (pane dies).
3. Duplicate `pay` row - **done**; `left_on_signin` stays (locked contract test calls it) - accepted as asked.
4. I8 flake - **done** (fbae181, general.py:3752); card_invariants green in the gate run below.
5. Owner's word on `pay` NEVER -> PRESS and queue-not-refuse - **still open** (nothing in the repo records it).
## Findings
1. **server.py:3657 - medium, new in 7cf4a7a (rule 4 "a pick with no line only switches unless work is owed", rule 10).**
   Shape: a chat's turn at work (or holding a card); he picks the SAME AI in Continue's picker, no note. `_take_ai` now stops nothing,
   yet returns `at_work or bool(s.busy)` = True, so continue_work takes the bare-Continue road: `store.add_comment(BRIEF_ACTOR, RESUME_PROMPT)`
   is written into the chat at once - under a card that waits, if one does - and `say_line(..., brief=True)` queues a second,
   Taskuary-briefed turn behind the running one. Before 7cf4a7a `busy` meant "stopped, so owed"; now nothing was stopped, nothing is owed.
   Fix: `return None, at_work` (drop `or bool(s.busy)`); a test beside test_picking_the_ai_already_on_the_chat_... with `busy=True`, no
   note: answers `switched`, no brief row, `say_line` not called.
2. **terminal.py:424 - low (7bd704a).** `_ended` runs before Term._pump's sign-out relaunch ("the same CLI opens again in this pane"),
   so a queued push (held for the folder's integrity, the 11-10 ruling) can run while the same CLI reopens in that folder. Fix: call
   `_ended` only on the branch where the pane does not relaunch.
3. **general.py:3752 - low (fbae181).** No test of its own (rule 6); pinned only by card_invariants[47]. Add the shape to
   test_card_invariants' neighbours: session ends under a kept line while a card waits -> no fresh session, line kept, the press takes it.
4. **processing_unread.py:786 - low (FYI merge a5ff4e3).** A filed message with no subject (a chat channel) is titled with the body's first
   line, which the opened FYI then shows again - the "looks weird" shape the change was for. Fix: no subject -> the title is `who`'s
   channel line (or none), never the body's opening.
5. **server.py:4407 - nit.** `_source_app` does a connector lookup per message on every `_readable` (each message of every thread read);
   cache by (Channel, SourceName) per call if a long thread shows in a profile.
## Asked checks
- **2958e70 (calendar) - sound.** calendar.py:333 `around` keeps counsel's window on the keptlists clock (keptlists.py:26, per-job try);
  counsel._calendar and context._meetings read `fetch=False`; disabled calendar reads []; conftest resets `_AROUND`. Nothing added to what
  an agent is told. Note: until the clock's first pass after launch the dossier says no meetings (silent, not `pending`) - acceptable.
- **7cf4a7a (same AI keeps its session) - right idea, one bug (finding 1).** Coding tasks excluded; model compared; no `ai_switched` filed.
- **FYI merge (a94e9f2, 792aaa0) - clean** (no conflict outside the rebuilt bundle). Subject as title, `kept_title` as "in:", "Open in <app>".
- Rest: e58d9dd restores 29acb8d (the tick is the agent's, `failed_this_turn` a fact in its answer - no words added); a5b7b48 (_promote
  holds the line for a step waiting on the pressed card) and d0a6f05 (dock id pile-blind) each turn a red test green; ported tests
  b041d65/79b0d98/b3d91bf follow owner rulings; py3.10 CI and tomli. No control added, no security loosened, tests/contract and LOCK untouched.
## Gates (pytest -n 4, on 792aaa0)
contract + LOCK + card_invariants + presses_count_statements: **1153 passed, 1 skipped**, 0 failed (244 s).
Focused: test_agent_ticks, test_context, test_continue_session, test_held_steps_one_card, test_carry_on, test_read_text, test_acp_road:
251 passed, 6 skipped.
**Merge after** finding 1 (one line and its test) and E5 (the owner's word). Findings 2-5 may follow on master.
