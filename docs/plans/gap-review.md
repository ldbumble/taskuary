# gap-review: the five gap branches, checked against their own claims

Read-only review, 2026-12-10. Each branch forks from card-row `b4d28ce`; card-row's head is now `7eb5b19`
(4 commits on: the old card roads deleted, the invariant alphabet grown to 60 seeds). One reviewer per branch
ran its new tests on the old tree and on the branch, the locked suites (tests/contract, test_contract_lock,
test_card_invariants) on the branch, and read the diff. No branch touches tests/contract, LOCK, agents.md or
CLAUDE.md; none adds words to what an agent is told, a meaning regex, or a real name.

**Baseline is not green.** Locked suites on `b4d28ce`: 2 failed / 1091 passed (his-words contract, flaky: passes
alone; invariant seed 16). On `7eb5b19`, under load: seeds 17, 40, 47, 50. Counts below are against that.

| branch | locked suites on branch | new tests red then green | verdict |
|---|---|---|---|
| gap-turns | **10 failed** (9 new, all in tests/contract) | 2 of 2, but 4 removals untested | **DO NOT MERGE** |
| gap-mail | **8 failed** (invariant seeds; 3, 4, 13, 14, 17 repeat) | 6 red-green, 3 already green on old | **DO NOT MERGE** as is |
| gap-bulk | 3 failed (16 baseline; 3, 4 pass alone) | 3 of 6 prove nothing | MERGE AFTER FIX |
| gap-small | 1 failed (baseline 16) | 5 red-green, 2 pins | MERGE AFTER FIX |
| gap-page | 1 failed (baseline 16) | all red-green (JS red by import only) | MERGE AFTER FIX |

## Findings, most severe first

1. **gap-turns breaks 9 locked contract tests.** `general.py:3114` `_file` lost `paths` (6 tests,
   test_the_agents_loop_runs_the_turn_contract.py:44); `general.py:236` `queue_retry` needs `agent`
   (test_sandbox_contract.py:53, which also pins the queued start the branch removes); `responder.draft_reply`
   is deleted (test_his_edit_is_what_goes_contract.py:405, 2 tests). Fix: keep both signatures; the two
   behaviours the contract pins need the owner's written OK or stay.
2. **gap-turns and gap-mail leave the tests of the roads they deleted, red.** gap-turns: 286 failed across 73
   files that still name deleted functions, 4 in its own tests/test_chatlog.py:1641,1675,1807. gap-mail: 50 failed
   across 24 files (tests/test_danger_holds_start.py:79, test_newest_line_reaches_general.py, others). Both docs
   say the tests went with the roads. Fix: delete or rewrite them in the same change.
3. **gap-mail: a restart after a mail reads "queued" with no card (invariant I3), and one press woke the agent
   twice (I8, rule 3, one run).** The owed-turn row (`general.py:1166`) is read as a queued start by
   `taskstate.py:464,511`. Fix: the header must not read a Turn row as queued; the press and the owed turn are one wake.
4. **gap-turns: Taskuary still starts a turn by itself, saying he pressed Try again (rule 3).** `agents.py:701`
   -> `harness.py:300` -> `general.py:230`; a background sign-in recheck reaches it with no press (the start
   confirmed by run, the recheck path by reading). `general.py:224` keeps the setup wait in memory only, so a
   restart loses it (rules 7, 13; reading). Fix: a truthful line per press, no start from the recheck, the wait stored.
5. **gap-bulk merges clean into the head and then fails all 60 invariant seeds** (run: 61 failed). The head's
   tests/test_card_invariants.py:60,65,261 call `bulkcard._save` / `bulkcard.BOOT`, which the branch deletes.
   Fix: point the alphabet's bulk steps at `cardrow.run_set` / `cardrow.reboot` + `bulkcard.cut`, rerun the seeds.
6. **gap-small conflicts with the head, in meaning too.** taskuary/turnend.py:314 and
   tests/test_road_conformance.py:332-353: the head deleted `turnend.held` and says a held turn reads `working`;
   the branch's test says `needs_him` (and fails 2 runs of 3 under load). Fix: rebase, take card-row's side in both.
7. **gap-page deleted three unrelated tests** (website/test/chatStream.test.mjs: `askedFirst`, `withMine`,
   `turnParts`, all still live) and the `paintable` test. Fix: restore them.
8. **gap-page: no re-read after a press while the socket is up, untested** (website/src/ReviewDecision.jsx:150;
   reading). A lost push leaves the header on "approve" and the next kept card undrawn (rules 8, 10). Fix: one
   cheap rev poll after a press, or a lost-push test.
9. **gap-bulk: the bar can read finished while a retry runs** (website/src/bulkCard.js:63; reading + node).
10. **gap-mail: owner-visible lines removed without asking** ("Passed ... to the agent" and two more), every
    coding carry-on test deleted with no successor (tests/test_carry_on.py:215 is an empty class), and a turn
    owed between the busy check and `_owe` may never drain (`general.py:1130`; reading).

## Second roads, special cases, dead code

- gap-page: `waits` decided twice (chatlog.py:2040 vs :2020 / `cardrow.waiting`); `component()` (:366) repeats the
  page's logic with a `shell_act` case; no reader yet. Dead: `applySince` import (GeneralWorkspace.jsx:33),
  `waiting` / `forget` (chatStore.js:90-91).
- gap-bulk: tabs re-inferred from `kind == 'post'` (agenttools.py:1395); `Went` duplicates the review's Status
  (bulkcard.py:76); `GET /api/reviews/batch/{key}` (server.py:5830) has no caller.
- gap-small: "read once" is twice (`shellgate.py:714,720` after `gate.py:344`); dead `plural`, `BriefLine`,
  `textOf` (GeneralWorkspace.jsx:59,64,83) and website/src/BriefLine.jsx; `scopes.default_scope` (scopes.py:298)
  ignores its argument.
- gap-mail: checkback.py:73 keeps its own full-house rule; dead `turnend` import (checkback.py:12), `wrapper_of`
  (ingest.py:16), eight WHY codes (ingest.py:2367), `origin.heard` (origin.py:471).
- gap-turns: dead `proposals.collect` / `strip` / `MARK`, `'draft.reply'` and `'summary.report'` (aiusage.py:28).

## Merge conflicts (`git merge --no-commit`, every pair, and each onto `7eb5b19`)

- Source: only gap-small vs the head (finding 6). Every other pair and every other branch onto the head: clean.
- Built bundle: gap-small, gap-bulk and gap-page each rebuilt `taskuary/web/` (index.html + ~63 hashed assets);
  any two of them conflict there. Rebuild once after the last merge, never resolve by hand.
- Clean is not safe: bulk + mail + turns + page onto the head merges clean and fails 72 (finding 5 and the rest).
  Shared files with no textual clash: server.py (4 branches), general.py, store.py, terminal.py, chatlog.py (3 each).

Order: gap-small (rebased), gap-page, gap-bulk after their fixes; gap-mail and gap-turns go back.
Not done: the per-branch reruns on the head for mail, turns and page timed out; no on-screen recording was watched.
