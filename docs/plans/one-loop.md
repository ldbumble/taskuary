# one-loop: the agent's own loop is the loop (2026-12-11)
Branch `one-loop` from `origin/integrate` `7a1ccc5`. The owner's go, 12-11: "Just fix the core design ... make the big change. use the agent loop as much
as possible." His 12-09 ruling on cards: "use whatever the existing harness uses and just add this to it. No extra machinery if it's not needed."
**Diagnosis** (adversary, audit-in-the-way, gap-replay): Taskuary runs a second agent system beside the agent's - turn state, permission roads, wakes,
transcript inference, shell-text parsing - and every live bug sat in the drift between the two. Lines below are on integrate `7a1ccc5`.
**Locked**: `tests/contract/*` + LOCK, `test_contract_lock`, `test_card_invariants`, `test_presses_count_statements` green at every push; never edited.
A contract test drives behaviour through real tools/routes, so internals it calls by name (`ACPCoding._idle`, `GeneralSession._file`,
`hooks.receive`, `general.OPENING`, `queue_retry`) keep their names; what they do inside may shrink.

## 1. One road: every brain through ACP
- Today: `agents.run_cli` (agents.py:2059-2324) tries ACP (`_acp_road` :1434, `acp_ok` set in `llm.make_cli_llm` :548-569), retries once, then
  `_fell_back` (:2033-2041, :2084-2087) silently runs the same tool-using turn on `claude -p`/`codex exec` - outside the permission request.
  Assistant fast lane (concierge.py:313,:2751) and look-mode chat keep a stream-json process (`_keeps`/`_run_live` :2408-2503, `clipool.Live` :76-177).
- Replace: a run with hands is ACP or fails said (`held_only` for every run with hands); the argv fallback for hands is DELETED (~40 + its tests).
- Stays, and why: no-tool one-shot judgements (triage, drafter, summaries, `sentjudge`, `skill_learn`) - nothing to permit, ACP adds a 3-5 s start;
  stranger `look` (its floor is the CLI's own read-only sandbox, no ACP mode carries it); the interactive PTY pane (a terminal, not a turn); muse
  (no adapter). API/HIPAA cards already run Codex/OpenCode over ACP (llm.py:897-918). Estimate: -40 now, -300 more when the fast lane moves (clipool).

## 2. The agent's loop is the loop
- Today, Taskuary starts or judges turns itself: `agents.goes_on` (:1853, re-prompts after "a no of ours"), `acpcoding._unanswered/_owed/STOPPED_ON`
  (:383-466, re-prompts after his Stop), `acpcoding._idle` (:502) files a fake Stop hook beside the prompt's own return, `turnend.stop/STOPPED_AT`
  (:68-97, a stop starts the next turn), `waitroom.tick` + `general.run_kept` (:346, a clock starts turns), `general.RETRY_WAITS` clock retries
  (:191-288), `line_pending/OWED` 120 s heuristic (:3562-3654), `chatlog.rest/_serve` overriding at_work from tail heuristics (:2058-2107).
- Replace: the prompt call is the turn - working while `client.prompt()` runs, its return (stopReason + last words) filed by `turnend.file`;
  a prompt goes only on a real event (his line, mail on the task, a check-back/job it set, his press where no call waits).
- DELETE: goes_on, _unanswered/_owed, the fake Stop, stop's start(), the waitroom clock start, RETRY clock (keep `setup_ready` - pinned by
  `test_a_start_before_setup_waits`), line_pending/OWED (~350). Stays: `verdicts.told`'s once-guard (pinned by `test_a_press_wakes_only_a_call_that_is_gone`).

## 3. The card is the harness's permission request
- Today one ask is decided by 5 roads: ACP `session/request_permission` (acp.py:179 -> `gate.answerer` :425), Claude PreToolUse (`hooks.browser` :801),
  Claude PermissionRequest (`hooks.safety` :679), a stranger's PermissionRequest (`hooks.permit` :928 - a questions card, twin of `gate._floor` :391's
  action card), and the MCP door (`agenttools.in_line` :795). `pp.decide` runs 3 times per call (gate :168, :77, shellgate :715).
- Replace: ACP's request is the card; propose is the MCP twin; hooks stay only for the PTY pane. DELETE the stranger questions-card twin (`hooks.permit`)
  -> one shape (`gate._floor`); decide once per call. Stays: `presswait` (the one held-token store), `in_line` (pinned: a second call waits).

## 4. Security = the OS wall + the permission request
- gap-git (merged): `git` is a launcher on the wall's PATH; network verbs go to the server one at a time with the real cwd, judged by target;
  DELETED `LONE`, `lone_git`, `walled`, `push_for`, `MOVES_FIRST/MOVED/_way`, `gate.DID`.
- Next: `_git_gone` (shellgate.py:378-391) holds reset --hard / clean -f / branch -D even in the task's own worktree -> the deletes' own-folder test
  (AGENT-DESIGN: "a delete inside the task's folders runs"). Stays: the never-list (presspolicy.py:58-78), FLOOR, `_seal`, `scopes.ACTIONS`,
  `sandbox.SECRET_PLACES`, `floor._CREDS/_CONF`, HIPAA = the provider (llm.py:33-71), no gate rule.

## 5. The transcript is the agent's own events
- Today: `wrapup.report_from_transcript` (:22) and `pause_note` (:62) have a model rewrite the screen into the report/outcome (locked rule 6: its
  last words are its answer); `sessionrecord` reads CLI logs from disk (:146-411) for non-ACP panes; `chatlog.said_rest/unsaid` diffs comments back in.
- DELETE now: the transcript-rewriting side model -> the agent's last words are the report (~60 + 3 prompts). Stays: disk readers while the PTY
  pane is a road (only source of its steps); `feed` road='acp', `raise_card` placement (pinned by the cards-stay and append-only contracts).

## 6. Tools say facts, before the choice
- Merged: del-told (how-to sentences, memory_block, silent 20k cut, no_emails), del-refuse (refusals -> cards with the fact, PROPOSAL REFUSED
  comment, side writers), del-no-index (index connected cards only). Conflict resolved: del-told's "keep `to` in its order"; `newest_of` deleted.
- Next: "his no stands" - `presspolicy.answer`'s dismissed refusal (:276-279) and `his_no` (a 2nd "since he wrote" road; adversary: WRONG) ->
  DELETE; his no is told once as his. `browsergate.card_act/refused_press` side model (:257-289) -> the connected-host fact on `browser open`.
- Not merged: gap-signature - its test conflicts with the signature-part design del-told/del-refuse carry; two designs of one card part need one ruling.

## Build order (each a commit with a red-before test; master never touched)
0. Merge gap-git, del-no-index, del-told, del-refuse. 1. (§1) argv fallback for hands deleted. 2. (§2) self-started turns deleted.
3. (§3) one stranger card shape; decide once. 4. (§4) own-worktree git deletes run. 5. (§5) wrapup side model deleted. 6. (§6) his-no refusal and
the browsergate side model deleted. Builders work in disjoint files (agents/llm/clipool | acpcoding/turnend/waitroom/general | shellgate/hooks/gate |
wrapup | browsergate/presspolicy), merged one by one, gates run after each.

## Result (2026-12-11, end of run)
Built: 34 commits by 12 builders in disjoint files, merged one by one; gates run before every push. Lines in `taskuary/`: vs integrate +924 / -1,623
(net **-699**); this run's own steps (vs the plan commit `73b8c48f2`) +399 / -957; tests vs integrate +1,182 / -2,090. Merged: gap-git (both heads),
del-no-index, del-told (both heads), del-refuse (first head; `to` order and `newest_of` resolved). NOT merged: gap-signature and gap-sign-pay (the
signature is two designs at once - a card part he can leave off vs a fact the agent is given - and paying as a card is his question in the audit);
del-refuse's new head (its wrapup and shellgate fixes repeat `40f763e26` and `85d0f74d8` here).
| § | built (commit) | deleted |
|---|---|---|
| 1 | a run with hands is ACP or "nothing ran" (`af8264040`): the rule is `acp_ok` in `llm.make_cli_llm`, `run_cli` never falls back | `_fell_back`, `_FELL_BACK`, `held_only`, the argv warm for hands |
| 2 | `ACPCoding._idle` files the prompt's return itself (`ba3318504`) | `agents.goes_on`/`NO_GOES_ON` (`f1c38a9ec`); `acpcoding._unanswered/_owed/STOPPED_ON` (`fbe7ad5e7`); the fake Stop hook |
| 3 | stranger ask = `gate._floor`'s one card (`6516838a4`); decided once (`9cfe6cff4`); Claude's PreToolUse takes `gate.decided`/`gate.waited`, ACP's own (`364fb4d86`) | the questions-card twin; repeat `pp.decide`/`pp.answer`; `hooks.safety`, `safety_hold`, `asked_in_code`, `acp.answers`, the safety route, `tests/data/cli_safety_asks.json` |
| 4 | gap-git's launcher; reset --hard/clean -f/branch -D run in the task's own checkout (`439d8de72`); a card keeps the whole command (`63e607763`); a failed filing frees its wait (`85d0f74d8`) | `LONE`, `walled`, `push_for`, `MOVES_FIRST` (gap-git) |
| 5 | the report and pause note are the agent's own last words (`40f763e26`) | `report_from_transcript`, `pause_note`'s model, the `elsewhere` outcome road, the ask-ahead pool, 3 prompts; funnel's "asks to move" (`4f670f636`); `conversation.take_back`/`chatlog.took_back`, `proposals.PAGE_LEFT`, `finish`'s dead `rep` |
| 6 | a raise after his no is a new card, his no told once (`6feca1fc4`); a connected site says so on `browser open` (`e23379148`); typing in a post box runs (`44cf7488a`); held browser cards stay lit (`9a81dd989`); tabs live with the task (`592d13ee5`); `show` judged by the read gate (`2e9830b47`); signin: his answer stands, no self-started code-page turn, no word list, no password advice, no inbox refusal (`0acb0738b`..`c37ecdb6b`) | `his_no`, `DISMISSED`, dismissal audit writes; `card_act`, `refused_press` + 2 prompts; `left_page`, `tidy`, `put_away`; `READY_CODE`, `SAID_DONE`, `_dead_inbox` |
**Remains, and why.** §1: no-tool one-shots, stranger look, the PTY pane and muse stay on argv; `clipool.Live`/`_run_live` serve the spare one-shots and
look chat too, so the Assistant fast lane alone deletes nothing. §2: `turnend.stop`'s start of HIS waiting lines (a real event), the waitroom clock
(lines after a restart, panes with no end event), `RETRY_WAITS` (pinned: `test_a_start_before_setup_waits`; notices a CLI signed in outside),
`line_pending` (the pane's only end reading), `verdicts.told` (pinned once-guard), `cardqueue.unfinished` (pinned by two agent_job tests).
§3: Claude's PreToolUse stays on ACP sessions - the only check for tools his own allow-list lets through (taking it off is his ruling).
§4: `moved` (cd -> '?') - Linux has no launcher. §5: `said_rest`/`unsaid` (pinned: `test_his_words_stand_once`; the API loop files words it never
streamed); `chatlog.missing` (conftest's flow check); `_unjoin` kept (deleting it may re-add old joined mail at the foot of chats not read since 12-02).
**Needs his word.** (1) His press on a held shell step while its agent works is refused "press it again" (`verdicts` ~1047, his 11-10 ruling:
"never races the agent in its own folder") - run or queue it? (2) A sign-up with his details is held though `private_fill` is RUN (his 11-24 ruling).
(3) gap-signature vs del-told's signature part. (4) Drop the PreToolUse gate on ACP sessions (needs an allow-list answer).
**Tests on the final head** (`cc0bae7b1` + this doc). Gates at every push: `tests/contract` + `test_contract_lock` green every run (1,071 passed, 1
skipped); `test_card_invariants` + `test_presses_count_statements` 82/82, a seed or the rail count red under -n 4 load at times, each green alone; no
bound raised, LOCK untouched. Full Python suite, -n 4: **17,962 passed, 18 failed**, 94 skipped. Green alone: `test_shell_gate` x10 and
`test_presspolicy` x1 (shared state across workers, as on integrate), `test_core_simple_spec`[coding], `test_promise_came_from`. Red alone, all red
on integrate before this run: `test_agent_sends_are_proposals` final-post, `test_agent_ticks` failed-act, `test_load_reads_once`, `test_ideas_triage`,
`test_chatlog` status-with-card. Two reds the merges made were fixed (`test_reply_watch` pinned the deleted Advisor filter; `test_presspolicy` ran git
throw-aways in temp). Website `npm test`: 2,152/2,152. Not run: browser walks/recordings, any live CLI or model.
## Finish (2026-12-11, head 353eb2c + this doc)
READY - every item below is built and green at the gates; what was not done is listed at the foot.
1 merge `9cfdde1`: origin/one-loop-2 merged --no-ff, clean, both sides' deletions kept. 2 `a30e767`: 439d8de reverted - reset --hard/clean -f/branch -D/
stash drop|clear/reflog expire/gc --prune wait for his press in every checkout, a worktree in the task's folder included; test_presspolicy's rows as on
integrate plus those shapes. 3 `6206d52`: on a HIPAA profile (suggest.hipaa) web_search is the task's HIPAA AI card's own search or one line
(HIPAA_NO_SEARCH, the way on: web_fetch); no search card, no results page. Safe side: a task on another card there searches nothing.
4 `83b0aac`: ACP's permission reply carries no words and an allow would run the act, so the reject goes as is and, where the adapter's reject
cancelled the turn (codex-acp), the same prompt() goes on with each no's words as that call's answer - one turn on record, his Stop never gone past,
NO_AGAIN=8; heard there, never told again. Decision: this answers the agent's own call, not a turn Taskuary starts (locked 3); revert 83b0aac if he
reads it otherwise. 5 `2739682`: no Node/npx -> agents.AdapterMissing (a NotReady) -> queue_retry, the row says why, "Install the connector" lit
(general.waits_fix); the connector's install wakes the queue. 6 `5aa437c`: the live-miss pin on the new road (assistant.followups/candidates).
7 `4c18dad`: one design - the press sends exactly the box (signatures.for_review/unsigned/is_email, the Signature field, signature.js deleted); his
signatures are facts (signatures.told); payment is a card (gap-sign-pay, in via one-loop-2). Visible: an empty reply box opens empty.
8 `32f48e3` + `353eb2c`: his press on a held step mid-turn is QUEUED (card working), run once when the turn's end is filed; the queued press is
sealed in its audit row and replayed after a restart (a forged row runs nothing). (2) private_fill and (4) PreToolUse on ACP: left as they were.
9 `06884e5`: tests/test_acp_inputs.py - picture/PDF/sheet/report x New/line/Send to agent/Continue x claude/codex: chat doors passed; every coding
door carried files only as words - fixed (acpcoding.blocked); 12 report cells n/a, each skip says why. `0a20baa`: 3 full-suite reds; `00b4833`: bundle.
**Tests.** Gates at every push: 1153 passed, 1 skipped; a card_invariants random seed ([3]/[12]) or a contract timing test red under -n 4 at
times, each green alone. No bound raised; tests/contract, LOCK, agents.md, CLAUDE.md untouched. Full suite -n 4 on 32f48e3: 17,947 passed,
29 failed, 105 skipped. Red alone after 0a20baa, all red on integrate 7a1ccc5 too: test_load_reads_once first-screen, test_agent_sends_are_proposals
final-post, test_chatlog status-with-card, test_ideas_triage same-failure, test_wabridge restart-port, test_agent_ticks failed-act (renamed since
integrate; red there per the Result above). The other 15 pass alone (test_shell_gate x10, test_presspolicy this-computer, finished_agent_one_state:
shared state under xdist, as on integrate). Website npm test 2143/2143.
**Not done.** No browser walk/recording, no live CLI/model; an adapter dying at launch after its check still reads HELD_ONLY (acpcoding._not_started).
## Final fixes
1. 83b0aac reverted: no re-prompt after a cancelled ACP turn (locked 3); the no is told at its next turn (agents.tell_rest). Additive instead: acp.pick takes Codex's `denied` over `abort` (acp.ENDS_TURN) - the call answered, the turn goes on; test_acp_road.
2. A press queued behind a turn (verdicts._QUEUED) runs once when its session ends with no filed end: Term._pump's end, ACP _gone/close -> terminal._ended -> verdicts.after_turn; test_held_steps_one_card (pane dies).
3. presspolicy: the shadowed duplicate 'pay' row deleted, the PRESS row of 12-11 kept. browserview.left_on_signin kept: tests/contract/test_agent_job_contract.py calls it (locked).
4. card_invariants[47] I8: a restart ended the session under a line kept behind a turn, and say_line's fresh session took it under a card that still waited. Now a kept line stays by the box while a card waits (general.say_line). [47]: 3/12 red under load before, 12/12 under load and 10/10 serial after.
Gates at each push: contract, LOCK, card_invariants, presses_count_statements green (a random seed or the rail count red under -n 4 load at times, green alone). No bound raised; tests/contract and LOCK untouched.
## Release prep (2026-12-11)
`57d6433` origin/bulk-dismiss merged --no-ff, clean; gates (contract, LOCK, bulk card) 1121 passed, npm 2144/2144; bundle rebuilt `f7753fc`.
1 test_load_reads_once first-screen - CODE `d0a6f05`: the dock's creation (since 21942db at /api/concierge) emptied the pile and its id setting dropped every kept card; a dirty-row write leaves the pile to _moved, the dock id is pile-blind. 156 -> under 70.
2 test_agent_sends_are_proposals final-post - CODE `a5b7b48`: _promote (64f4494) drew the next kept card over a step waiting on the card he pressed; that card now holds the line.
3 test_chatlog status-with-card - TEST ported `b041d65`: a card no call waits at is drawn by the filing's pass (advance_soon); writing it at raise reddened the invariants (98f78c4/5c2bcf5).
4 test_ideas_triage same-failure - TEST ported `79b0d98`: pinned the repeat veto 4f986d5 removed (owner 12-10); a repeat reaches its agent.
5 test_wabridge restart-port - TEST ported `b3d91bf`: since two-homes a bare node bridge is any home's; the test now gives this home's launch record.
6 test_agent_ticks failed-act - CODE `e58d9dd`: a merge had restored the untick 29acb8d deleted; re-applied.
xdist: full suite -n 4 on e58d9dd: 17,978 passed, 1 failed (acp_inputs codex-continue-sheet, a 40 s wait under load, green alone); shell_gate x10, presspolicy, finished_agent_one_state passed - no isolation change made, none reproduced.

## Owner's word (E5)
- `pay` is PRESS: a card he presses, never NEVER (the owner, 2026-12-11: "A card I press"). One row in presspolicy.py.
- A start that cannot happen now is QUEUED, not refused (CLAUDE.md no-dead-ends: "queued and retried, or says why in one line") - the safe side taken during the drive, kept.

## Open for the owner's word (fresh review, 2026-12-11)

An ACP answer to a permission request is an option id, no words. Where his press made Taskuary do the act itself (`gate._settled`), the
agent's call is answered with a reject; what came of it waits in `told` for its next turn. On Codex the agent goes on in the same turn
hearing "declined" while what he pressed ran (Claude's hook says the words at once). The way it can be said in the running turn is the
adapter's steering (`_heard` steering instead of keeping `told`), which the design gate removed this morning as a second road beside the
answer. Held until he says which he wants, and until it is proved on a real Codex: the core spec's stand-in counts steered words as a turn.
