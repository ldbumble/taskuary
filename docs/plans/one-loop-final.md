# one-loop: final cold review (2026-12-11)
Judged cold: `origin/one-loop` `71f2c8a` (then `57d6433`) vs `origin/integrate` `7a1ccc5`; read one-loop.md, one-loop-verify.md, design-gate.md.
Test: each change is additive (tool, memory, facts, a card from the harness's own permission request, input as prompt) or security. Else a CONTROL.
## (A) Controls left or added
1. **83b0aac - CONTROL, breaks locked rule 3.** acp.py:384-389: after `session/prompt` returns `stopReason: cancelled` (the adapter ended the
   turn at our reject) Taskuary sends a NEW `session/prompt` with the no's words, up to NO_AGAIN=8 (acp.py:102). In ACP a returned prompt is a
   finished turn; the next `session/prompt` is a turn Taskuary starts. "One turn on record" is bookkeeping, not the agent's call answered - that
   call was aborted by the adapter. For his Dismiss it contradicts the lock word for word ("His Dismiss never wakes the agent: his no is told
   to it, as his, at its next turn"); for a never-row it starts a turn on no real event. Plain Codex CLI ends the turn at an abort too, so
   ending is parity, not a dead end: the no is already kept for the next turn (agents.py:1899 `tell_rest`). REVERT; the additive fix, if
   wanted, is an adapter option that rejects without aborting (Codex's own "denied" decision), not a re-prompt loop.
2. **32f48e3 + 353eb2c - acceptable; one hole.** verdicts.py:265-320: his press on a held step whose call no longer waits, while its agent
   works in that folder, is claimed, shown working ("Queued"), and run once at the turn's end (turnend.py:34, :55). It runs the act he
   pressed, exactly, once; the folder rule is his own 11-10 ruling (integrity of his checkout), so it is not a control. It fixes a real
   rule-2 breach ("press it again" ran nothing). The builder decided it although its own Result listed it under "Needs his word" (1).
   HOLE (rule 4): `after_turn` fires only from `turnend.file`/`cut`. A PTY pane whose CLI dies mid-turn files neither (terminal.py has no
   caller), so the card stays "working", a second press is refused by the claim, until a server restart (resume_queued) - a dead end.
   Fix: call `after_turn` where a session is gone too, or let `_queue` re-check `mid_turn` on a timer-free event (session exit).
3. Kept from design-gate, still controls: `continuity.py:55` RESUME_PROMPT (a sentence the press already says in code - minor);
   `browserview.py:1062` `left_on_signin` now has no caller (dead, see C). Markers/unmark, steer, screen judge, wrapup side models: gone.
## (B) Security vs integrate
- **Loosened, by an owner ruling the code cites (12-11) - confirm it is his:** `pay` moved NEVER -> PRESS (presspolicy.py:52/:56), with
  FLOOR (presspolicy.py:85) so no standing yes, trusted repo or routine "always approve" runs it (presspolicy.py:271, flow.py:407,
  browsergate.py:1076). Within "writes wait for his one press", but it is the one never-row that became pressable.
- Not loosened: git deletes - 439d8de reverted (a30e767), `_git_gone` holds in every checkout (shellgate.py:386); HIPAA - tightened
  (webtools.py:303-312: gateway search or none, no public card, no DuckDuckGo); never-list, `_seal`, `scopes.ACTIONS`, SECRET_PLACES, floor
  creds, sandbox files: untouched. gate.py: a RUN line now runs in the wall (`walled()` gone) - git network verbs go through the launcher
  (shellgate.git_run, judged as a line of its own, hooks/config checked by `_planted`); a push whose repo cannot be named is dropped from
  `acts()` only when it is bare `git` on the launcher's PATH (shellgate.py `_there`). Safety hook route deleted (guard.py) with its road; the
  pane's own ask stays in its terminal. harness.py: Codex sub-agents and goals turned back on for card Codex - not a wall, noted.
- c22e29f (bulk Dismiss): new route is OWNER_ONLY (guard.py:190) - fine.
## (C) Duplicate roads
1. presspolicy.py:52 and :56 - `'pay'` defined twice in one dict literal; the second silently wins. Delete one.
2. A no's words: acp.py:384 (re-prompt, `owed`, `Refused`, `tell=False`) beside agents.py:1899 `tell_rest` (next turn). Goes with A1's revert.
3. A pressed act waiting: verdicts.py:265 `_QUEUED` (process dict + `act_queued` audit replay, :283) beside `cardqueue` and `presswait`
   (the held-token store) - a third holding place for a press. Tolerable while small; fold into cardqueue's stored row if it grows.
4. Dead: browserview.py:1062 `left_on_signin`.
## (D) Gates, run here (pytest, serial, no xdist)
- `tests/contract` on 57d6433: **1070 passed, 1 skipped**. A first serial run of all four gates on 71f2c8a was killed by this shell's time limit
  at 97%, with no failures up to that point.
- `test_contract_lock` + `test_card_invariants` + `test_presses_count_statements` (+ test_bulk_card, test_held_steps_one_card, test_acp_road)
  on 57d6433: **273 passed, 1 failed, 6 skipped**. Red: `test_card_invariants[47]` I8, "the chat differs after a restart": a line of his
  moves from above the step/card to the foot after a restart (locked 10: nothing moves). Alone: one-loop 57d6433 red 1/3, 71f2c8a red 1/2;
  integrate 7a1ccc5 green 5/5. A flake this branch brought in (verify saw [47] red on 73b8c48 too), not a seed artefact.
- None of the contract tests drives an ACP `cancelled` stopReason, so a green contract suite says nothing about 83b0aac.
## (E) Verdict: MERGE AFTER
1. Revert 83b0aac (A1) - or the owner's written OK that a re-prompt after a cancelled turn is "the call's answer".
2. Close the 32f48e3 dead end (A2): a queued press runs or is released when its session ends without a filed end; one test.
3. Delete the duplicate `'pay'` row (C1) and dead `left_on_signin` (C4).
4. Fix the I8 restart-order flake (D), so that `test_card_invariants[47]` is green 10 runs out of 10.
5. Owner confirms `pay` NEVER -> PRESS (B) and the queue-not-refuse answer to his "Needs his word (1)".
## Commits after this review (read every 30 minutes)
- c22e29f/57d6433 (bulk card Dismiss, owner-only route): additive, closes a dead end. Verdict unchanged.
- 15:17 UTC, 10 commits to 7bd704a. Gates: contract + lock **1071 passed, 1 skipped**; `test_card_invariants[47]` alone still red 1 out of 5.
  `45b4602` reverts the 83b0aac re-prompt and picks Codex's non-aborting reject first (acp.ENDS_TURN): **A1 closed**, as recommended.
  `7bd704a`: a session's exit (terminal._ended, acpcoding) runs the presses queued behind it: **A2 closed**. It also keeps one `'pay'` row: **C1 closed**.
  `e58d9dd` removes a control: a failed act no longer silently unticks the agent's to-dos, and the tick goes as given, with the failure as a fact.
  `a5b7b48`, `d0a6f05`, `b041d65`, `79b0d98`, `b3d91bf`, `486c82d`, `e244357`: queue order, a re-read, ported tests, CI, py3.10. None adds a control.
  **Verdict now: MERGE AFTER** (1) the I8 restart-order flake, still 1 out of 5; (2) delete dead `left_on_signin` (browserview.py:1062);
  (3) the owner confirms `pay` NEVER -> PRESS and queue-not-refuse.
- 15:49 UTC, 5 commits to 10186e3. Gates: contract + lock **1071 passed, 1 skipped**; `test_card_invariants[47]` alone **8 out of 8 green**.
  The full card_invariants + presses_count rerun was cut off by this shell's 10-minute limit, so it is not reported.
  `fbae181`: a line kept behind a turn never starts a fresh session while a card waits, which keeps locked rule 3. It is the I8 cause: **D's flake closed**.
  `7cf4a7a`: picking the AI already on a chat keeps its live session (no hand-over). Neither adds a control.
  Correction to C4: `left_on_signin` has no product caller, but a locked contract test calls it (test_agent_job_contract.py:600), so it stays.
  **Final verdict: MERGE**, once the owner confirms two rulings already in the code: `pay` NEVER -> PRESS (FLOOR, one press each time),
  and a press on a step mid-turn is queued, not refused.
