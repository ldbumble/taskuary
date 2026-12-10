# gap-review: the five gap branches, checked against their own claims

Read-only, 2026-12-10. Each branch forks from card-row `b4d28ce`; its head is now `7eb5b19` (old card roads
deleted, invariants grown to 60 seeds). Per branch: its new tests run on the old tree and the branch, the locked
suites (tests/contract, test_contract_lock, test_card_invariants) run on the branch, the diff read. No branch
touches tests/contract, LOCK, agents.md or CLAUDE.md, or adds words to an agent, a meaning regex or a real name.
**Baseline is not green:** `b4d28ce` 2 failed / 1091 passed (his-words contract, passes alone; seed 16);
`7eb5b19` under load: seeds 17, 40, 47, 50.

| branch | locked suites on branch | new tests red then green | verdict |
|---|---|---|---|
| gap-turns | **10 failed** (9 new, all in tests/contract) | 2 of 2, but 4 removals untested | **DO NOT MERGE** |
| gap-mail | **8 failed** (invariant seeds; 3, 4, 13, 14, 17 repeat) | 6 red-green, 3 already green on old | **DO NOT MERGE** as is |
| gap-bulk | 3 failed (16 baseline; 3, 4 pass alone) | 3 of 6 prove nothing | MERGE AFTER FIX |
| gap-small | 1 failed (baseline 16) | 5 red-green, 2 pins | MERGE AFTER FIX |
| gap-page | 1 failed (baseline 16) | all red-green (JS red by import only) | MERGE AFTER FIX |

## Findings, most severe first
1. **gap-turns breaks 9 locked contract tests.** `general.py:3114` `_file` lost `paths` (6 tests); `general.py:236`
   `queue_retry` needs `agent` (test_sandbox_contract.py:53, which also pins the queued start the branch removes);
   `responder.draft_reply` is gone (test_his_edit_is_what_goes_contract.py:405). Fix: keep both signatures; the
   two pinned behaviours stay unless the owner writes his OK.
2. **gap-turns and gap-mail leave the deleted roads' tests red**, though both docs say they went: gap-turns 286
   failed in 73 files (4 in its own tests/test_chatlog.py:1641,1675,1807); gap-mail 50 in 24 files
   (tests/test_danger_holds_start.py:79 and others). Fix: delete or rewrite them in the same change.
3. **gap-mail: after a mail and a restart the header reads "queued" with no card (invariant I3); one press woke
   the agent twice (I8, rule 3, one run).** The owed-turn row (`general.py:1166`) is read as a queued start at
   `taskstate.py:464,511`. Fix: a Turn row is not a queued start; the press and the owed turn are one wake.
4. **gap-turns: Taskuary still starts a turn by itself, telling the agent he pressed Try again (rule 3)**:
   `agents.py:701` -> `harness.py:300` -> `general.py:230` (run); a background sign-in recheck reaches it with no
   press, and `general.py:224` keeps the setup wait in memory only, lost on restart (rules 7, 13; reading).
5. **gap-bulk merges clean into the head, then fails all 60 invariant seeds** (run): the head's
   tests/test_card_invariants.py:60,65,261 call `bulkcard._save` / `BOOT`, which the branch deletes. Fix: point
   the alphabet's bulk steps at `cardrow.run_set` / `cardrow.reboot` + `bulkcard.cut`, rerun the seeds.
6. **gap-small conflicts with the head, in meaning too**: taskuary/turnend.py:314, tests/test_road_conformance.py:332-353.
   The head says a held turn reads `working`; the branch's test says `needs_him`. Fix: rebase, take card-row's side.
7. **gap-page deleted four unrelated tests** (website/test/chatStream.test.mjs: `askedFirst`, `withMine`,
   `turnParts`; `paintable`) and **skips the re-read after a press while the socket is up, untested**
   (website/src/ReviewDecision.jsx:150; reading): a lost push leaves the next kept card undrawn (rules 8, 10).
   Fix: restore the tests; one rev poll after a press, or a lost-push test.
8. **gap-mail: owner-visible lines removed without asking** ("Passed ... to the agent" and two more); every coding
   carry-on test deleted (tests/test_carry_on.py:215 is an empty class); a turn owed between the busy check and
   `_owe` may never drain (`general.py:1130`; reading). gap-bulk: the bar can read finished during a retry
   (website/src/bulkCard.js:63); 3 of its claimed fixes have no red-before test.

## Second roads, special cases, dead code
- gap-page: `waits` decided twice (chatlog.py:2040 vs :2020); `component()` (:366) carries a `shell_act` case.
  Dead: `applySince` (GeneralWorkspace.jsx:33), `waiting` / `forget` (chatStore.js:90-91).
- gap-bulk: tabs re-inferred from `kind == 'post'` (agenttools.py:1395); `Went` duplicates Status (bulkcard.py:76).
- gap-small: "read once" is twice (shellgate.py:714,720); dead `plural`, `BriefLine`, `textOf` (GeneralWorkspace.jsx:59,64,83).
- gap-mail: checkback.py:73 keeps its own full-house rule; dead `wrapper_of` (ingest.py:16), `origin.heard` (origin.py:471).
- gap-turns: dead `proposals.collect` / `strip` / `MARK`; `'draft.reply'`, `'summary.report'` (aiusage.py:28).

## Merge conflicts (`git merge --no-commit`, every pair, and each onto `7eb5b19`)
- Source: only gap-small vs the head (finding 6). Every other pair, and every other branch onto the head: clean.
- Built bundle: gap-small, gap-bulk, gap-page each rebuilt `taskuary/web/` (index.html + ~63 assets); any two conflict. Rebuild once, last.
- Clean is not safe: bulk + mail + turns + page onto the head merges clean and fails 72. Shared, no textual
  clash: server.py (4 branches), general.py, store.py, terminal.py, chatlog.py (3 each).
- Order: gap-small (rebased), gap-page, gap-bulk after their fixes; gap-mail and gap-turns go back. Not done:
  reruns of mail, turns and page alone on the head (timed out); no on-screen recording was watched.
