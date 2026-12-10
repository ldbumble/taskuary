# Gap fixes: six branches off card-row (2026-12-10)

Each branch is pushed, based on `card-row` at `ccc30883db` (gap-turns and gap-small sit two commits behind: rebase first).
Net = product code (`taskuary/` without the built `web/`, `website/src`). None is merged; none ran the full suite on its final head.

| branch | net | state |
|---|---|---|
| gap-small | +242 −232 | all items built |
| gap-mail | +162 −430 | road built; full suite unknown |
| gap-turns | +85 −586 | gap 5 mostly, gap 8 in part; one removal blocked |
| gap-bulk | +197 −101 | built; run still on an app thread |
| gap-speed | +272 −150 | 4 of 6; Send half; Next 202, not <90 |
| gap-page | +191 −105 | foundation only; gap NOT closed |

**gap-small** - Fixed: a hand-off's memory records -> `review.Hand` (survives a restart); a browser post's state -> one column `review.Post`, the JSON keys and both LIKE lookups deleted; Trust starts the agent or says who still holds it, one road; `gate.judged` reads a call once; a rule's kind is its key's line. Deleted: `general.earlier`, `scopes.DEFAULT_SCOPE`, `completionLine/Fact`, `timelinePhases`, `replyEnvelope`, `sendBlockLine`, the payload's `earlier`. Tests: contract+lock pass, website 2154 pass. Left: hand-off is two stored records and its once is on `Hand`, not `Held`; `browsergate.HANDS` (empty) and `presswait.holding`'s `at=None` stay - locked tests call them; `chatlog.missing` is live (conftest).

**gap-mail** - Fixed: one gate + one `general.to_agent`, one stored `dispatchq` row (told / queued / woke), drained at the turn's own end and at startup; triage only routes; the stranger hold stays. Deleted: `_PASSING`, the wait loop, the three gates, ~20 pass/carry-on functions, four session starts. Tests: 9 new, ~42 rewritten onto the road, 6 real regressions fixed; contract+lock passed before the last round. Full suite (before its last 3 commits): 31 failed, 1 error, 17991 passed, not compared with base. Re-run of the 9 suspects on head and base: ONE is this branch's - `test_reopened_conversation::test_a_conversation_said_afresh_says_each_new_mail_once` (a mail said twice or not at all: fix before merge); the stranger-hold test passes. Card invariants, 3 serial runs each: base fails 0-1 moving seed, the branch fails [7] [27] [32] every run and [9] twice - this branch's, NOT fixed (look at the `starting` mark in `follow_up`/`to_agent` and `blackboard.freed` -> `run_owed`, which write turn rows around a press). DO NOT MERGE until they pass. Left: the rest of that list; `ingest._start_general` and `_hand_to_agent` not folded.

**gap-turns** - Fixed: a turn's end reads nothing into the agent's words (marker road, `selfclose` parsers, the tool-less how-to gone); `retry_turn` gone (one road, `general.again`); sentjudge's check-back gone; wrapup's report model gone; tool rows keyed by the CLI's call id, memo after the row, replay == unbroken run. Tests: 2 new, 83 deleted with their roads; contract+lock pass. Left: one stored turn State and the "at work" functions; `chatlog.rest`; `handraise.tick`; the stored cursor; the second writer of the agent's words; tests "two open calls" and "header==chat"; dead reads in `TaskPage.jsx` (`retryTurn`, `setupWait`).

**gap-bulk** - Fixed: run state on the card row, each item's result on its review row (`review.Went`), form decided at the call (`review.Form`), a second press continues, a cut run files ONE event naming what went, press O(N), pushed progress (the 1 s poll gone), membership in `cardrow.members/mates`. Deleted: the settings blob, `bulkcard.BOOT`, `cardqueue.is_set/is_tab`. Tests: contract+card suites 1753 pass; cut-run and per-item tests red on the old code. Left: the run is an app thread; unticked rows live in the page; each sent letter rewrites the whole Checklist (~83 KB per item at 100 rows) - new finding.

**gap-speed** - Fixed: unchanged poll 28 -> 1 statement; Next/Back 7/6 commits -> 1 with the open in the answer; Dismiss moves no other chat's name; open waits behind no other task; `_pressed` reads its card row once; a file's turn is one `task_file` row. Deleted: `chatlog.written`, `_unput`, `_WANT`, the turn sidecars. Tests: `test_presses_fast.py` + contract, lock, count, store, chatlog: 1318 pass. Left: Next 202 (needs one task snapshot in `concierge.present_turn`); Send off-thread is server only (`behind`) - the page does not ask for it; `CHAT_KEPT` 15 s; full `tests/processing` not re-run. REVIEW: reads inside `one_write` are now memoised on the writer's thread - every press.

**gap-page** - Fixed: every chat answer carries an order `n`, each card row its `component` and `waits`; one client store (`chatStore.js`) replaced only by a newer answer; approve is 1 POST, 0 GETs. Deleted: `newerList`, `paintable`, `grown`, `byId`, `heldConversation`. Tests: website 2160 pass; lit-button test (one card kind, a pin). Left - the gap itself: `cardNodes`, `built`, the copied card-state rules, the second press in `ReviewDecision.jsx`, `withMine`, "It never finished". Invariant seeds 3 and 31 fail whole-file on this branch, unproven against the base; one contract test failed twice under load.

## Needs the owner's word
- The side-model reply draft is still there: its last caller is the stale-Send refresh pinned by locked `tests/contract/test_his_edit_is_what_goes_contract.py`. Removing it edits that file and LOCK.
- gap-mail changes what he sees: the "Passed X's new message to the agent" family of chat lines and the 3-second burst wait are gone; "Couldn't start: why" with Start lit replaces "type to carry on"; a queued start waits for Trust before handing over an untrusted sender's mail.
- gap-turns: a chat turn waiting on setup is held in memory (Try again after a restart); the "asks to move to another repo" ending is gone.

## On card-row itself
The locked count file was measured red on the base (approve 98-104 vs 86, send 197-202 vs 197). Also red on the base: `test_agent_lights::test_a_wake_starts_one_turn_per_answer` (a second wake in one turn starts again) and `test_latest_wins::test_a_letter_filed_while_his_line_still_waits_...`. Invariant seeds move run to run (16, then 40/50/58; 3 once): no branch could attribute seeds cleanly until that is steady.

## Merge order (trial-merged in this order onto `ccc30883db`)
1. `card-row` -> master first.
2. `gap-small` - clean.
3. `gap-mail` - clean, but held until its invariant seeds and the reopened-conversation test pass (gap-turns merges clean without it).
4. `gap-turns` - one conflict, `tests/test_quick_work.py`.
5. `gap-bulk` - code clean.
6. `gap-speed` - `taskuary/store.py` (review columns vs the read memo).
7. `gap-page` - `taskuary/server.py` (the `decide` route vs `behind`); last, as the least finished.

`taskuary/web/*` conflicts from step 5 on: never merge the bundle - take either side, then `npm run build` once at the end and restore the OFL files. Run the full suites after each step; steps 3 and 7 carry the most unknown red.
