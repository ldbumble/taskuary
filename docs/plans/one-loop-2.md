# one-loop-2: design-gate's CHANGES built (2026-12-11)
Branch `one-loop-2` from `origin/one-loop` `73b8c48`, origin/one-loop merged in every ~30 min. The owner, 12-11: "keep our things as small as possible,
additive only (besides security) - otherwise we are running claude cli/codex with no controls." Each item: one commit, red-before test, old road gone.
Lines are code (taskuary/, website/src, tools) then tests, +added/-deleted.

| item | commit | code | tests | red-before test |
|---|---|---|---|---|
| A prose markers [[TASKUARY-*]] + rewrite of its reply | dd52a72 | +61/-515 | +70/-694 | test_turn_end_roads::test_a_turns_last_words_are_filed_as_written_and_never_read_as_its_acts (4 roads) |
| B left_on_signin at a turn's end | 78e8e33 | +6/-10 | +25/-11 | test_turn_end_roads::test_a_turn_that_ends_on_a_sign_in_page_hands_him_nothing (4 roads) |
| C second transcript (usage-limit HANDOVER tail) | b15a318 | +3/-6 | +25/-0 | test_acp_coding::test_quota_failure_leaves_one_notice_and_no_stale_request; test_session_continuity::...resumed...hears_only_what_is_new |
| D gate._heard 0.3 s steer | 228b7cd | +8/-18 | +10/-8 | test_acp_road::test_his_dismiss_is_the_held_calls_own_answer_never_a_cancel_nor_words_steered_beside_it |
| E '' wake after set-aside; empty owed turn | 3eefc8e | +10/-10 | +23/-3 | test_carry_on::OneRoadTests::test_no_turn_is_owed_without_a_real_event_and_every_owed_row_carries_its_input |
| F screen judge (screen_asking, _ASKING, chooser_in) | cbbda70 | +20/-120 | +34/-123 | test_worker_surfaces::AskedOnScreenTests (2) |
| G RESUME_PROMPT how-to | c81a339 | +2/-3 | +8/-0 | test_coding_session_continuity::test_resume_hands_over_where_work_stopped_as_a_fact_with_no_how_to |
| H wrap's side models (report, pause note, asked-ahead, asks_to_move) | 818b457 + one-loop 40f763e | +22/-197 | +46/-382 | test_zz_lastword::...asks_no_side_model_and_files_the_agents_own_words |
| I signatures as facts; payment is a card | gap-sign-pay (7946228, c04ce3a) + 4dfa56c | +338/-542 | +167/-214 | test_signature_layer; test_presspolicy::test_a_payment_is_his_card_every_time...; test_flow_review::test_always_approve_never_covers_a_payment; test_browser_gate::...amount_and_payee...pays_once |

**A** deleted MARKER/REPLY/DRAFT/ATTACH/WITHDRAW/SHOW/TICK/ASK/SUMMARY regexes and readers, `marker_lines`, `asks_in_words`, `asked_inline`,
`without_summary`, `for_screen`, `unmark`, agentMarkers.js; turnend.file files `reply` as written. propose/ask_owner/show are the roads.
**C** a resumable session already got only `turn_events` (what is new); the one replay (TURNS + "where the earlier agent got to") stays for a
conversation that cannot resume (no id, resume failed, API brain, backup provider), said in one comment at `whole = user`.
**D** an ACP permission answer only picks an option (acp.pick): the no rides on the held call's step and `told` -> `agents.tell_rest` (next turn).
**E** `_owe` writes no TURN_OWED row without words or events past the cursor; every remaining caller is a real event (mail, check-back, fold).
**F** the pane's ask is Claude's own Notification/PermissionRequest hook; codingchat reads the run's own request. `phase_of` keeps key hints only to
say "at rest", never to raise an ask. **H** "drafter": no job='draft' left; flow's dead draft-AI traces removed.
**I** one design: `signatures.told` gives his email and post signatures as facts in memory.of_task; the card is the whole text, editable; the press
sends it exactly (agent_signed, as_sent, with_signature, _SIGN_AS, signature.js strip/append deleted). `pay` PRESS + FLOOR; the guard's amount,
currency and payee on the browser/desktop card; `scopes.PAYS`; flow.standing/grant refuse a paying step.

**Stays, and why.** `browserview.left_on_signin` as a function only (tests/contract/test_agent_job_contract.py calls it; no app caller).
`proposals.MARK` and `<TASKUARY-HUB>`: the app's own envelopes. PAUSE_MARKER note seeding a PTY pane (no resumable id: its one replay).
`agents.tell_rest` (his no told once, next turn). triage, browsergate guard, sendfilter.judge, signin._pick_code, handbook/sentjudge/skill_learn
(input routing, security, additive input, memory - outside a task's loop). `peers.deliver` typing a peer's note into a pane: a real event.

**Gates** (tests/contract, test_contract_lock, test_card_invariants, test_presses_count_statements) green at each push; card_invariants random
timelines [3]/[17]/[31] flake under xdist only, pass alone. No bound raised, no locked file edited. Net against origin/one-loop: code
+441/-1212, tests +350/-1036. Full suite (-n 2, 07:00) head vs origin/one-loop: 31 vs 29 failed of ~16.9k; the 6 only on head were the payment
test's `remember` call (fixed 47e0bd4) and 5 that pass alone (load); test_chatlog status-with-card fails alone on one-loop too.

**Open, for the owner.** (i) own-worktree destructive git: not touched; one-loop's 439d8de leaves 4 reds in test_presspolicy (git rows, decided-once), 5 on one-loop. `strangerpr.review` is a no-tools side model writing into a stranger's
task. A browser payment's amount comes from the guard's reading; nothing enforces it is present. HIPAA/API agents with no tools now answer in
words only. taskuary/web/assets not rebuilt (no node_modules here); TaskPage heldWhy keeps a stale "not in this code" line.
