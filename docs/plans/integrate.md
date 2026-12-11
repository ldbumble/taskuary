# integrate: the gap branches on card-row, one merge each (2026-12-11)
Branch `integrate` (from `origin/card-row` `ccc30883d`). Each branch one `--no-ff` merge; each fix its own commit. `master` not pushed, nothing tagged.
## Merged and standing
| branch | merge | how |
|---|---|---|
| gap-small, gap-bulk, gap-page, gap-speed, gap-done, gap-core | (2026-12-10) | see git log; speed `ba1222f76` and done `f6a8628a5` heads were already in |
| gap-mail | revert-of-revert `b9f75fbb0`, merge `ba2b185fc` | old head reapplied vs rebased new head: resolved 3-way with old head `7f4eacee9` as base |
| gap-turns | `25639ea77` | merged directly: it had merged integrate `6c0a8d8` (holding the revert) and re-applied itself, so a revert-of-revert doubled it (13 conflicts). One conflict: dispatchq `Turn` + `WaitsOn` |
| gap-goal | `9e43e1083` | built on old gap-mail; `tests/test_carry_on.py` union. Review finding 7 (ACP goal once, no goal glued on the typed road, migration via `_goal`) was already on the branch (`493c6403c`, `370a19be8`, `9d1ceb27e`), each with a red-before test |
| parity-suite | `649c27b30`, NOT a merge | its `tools/realloop` only: the branch holds every gap-parity commit; a merge would mark them merged |
**Left out: gap-parity** - `origin/parity-sec2:docs/plans/parity-sec2.md` still ends **DO NOT MERGE** (git-as-him, global token config; last updated 01:16). Revert `60c1eadeb` stands.
## Fixes on integrate (each its own commit)
- Statement counts (bounds untouched): approve 91 -> 84 (<86), send ~163 (<197), next 209 -> 201 (<210): `497d0dfff`..`772750c56` (8). Not cut: `get_review` twice - `UPDATE ... RETURNING` drops the writer's change marks (`rowcount` 0); `store.set_aside_reviews` already uses RETURNING - may drop its marks: look.
- Merge collisions: `run_owed` read gap-turns' renamed `RETRY_TURN` (`7bf048979`, every owed turn NameError'd); `976fb8314` lost with the turns revert, restored (`9fce50dbe`); `proposals.strip` deleted by gap-turns while its merge kept the marker road calling it (`d8a1794b7`); tests pinning deleted roads/helpers re-pointed (`7d89143ef`, `d1044001b`, `2669caab5`, `184ba37f3`).
- gap-core review-3: dropped card pass said in its chat (`815ad7785`); a stale Send shows what arrived beside his kept words, reads `latest` (`efc839df0`); 'Still going' only while the row reads pressed (`6d35f8970`); `_of_another` onto `cardqueue.of_another` (`443ed1ee4`); responder's dead writers were already deleted by gap-turns (`1ac084ed1`) - `draft_reply` kept (contract patches it). Bundle `3a2ff36e9`.
- Rule 3, seed 58 "a press after a restart woke the agent 2 times": two roads (a line's retry, a press's wake) both opened a session in `start_session`'s look-then-register gap -> one claim per task (`6f590a657`, test forces the interleaving). Seed 58 20/20 alone after.
- Reds: a waiting standing card's empty new turn not drawn (`662161acd`); test fixes to owner-OK'd shapes `026e78dc7`, `91ef38392`, `22c667f06`, `14dff4c62`, `4e72c7429`. `98f78c452` (record every raise in `filing`) reverted: it reddened seed 44 (I4).
- Already fixed before this run: `chatlog._unjoin` (`5a10b75c3`), `test_walk_open_answers_at_once` (`2de7d2152`).
## Tests on the final head
- Website `npm test`: 2152/2152 (bundle rebuilt, OFL files kept).
- Python full `-n 8` run 1 (`4e72c7429`): 17,970 passed, 28 failed; rerun `-n 2`: 20 passed (load), 8 red. Run 2 (`4e72c7429`): 17,963 passed, 35 failed: the same 8 + 27 load (all but two green on a rerun).
- **Red, all also red before this run (5959dba9d):** `test_agent_sends_are_proposals` final-post (`_promote` by raise order, not `cardqueue.state`; a fix reddened seed 3), `test_realloop_presses` x2, `test_signin` x2 (a sign-in card written in its raise's write, the answer behind it hidden; flaky on master), and on master too: `test_ideas_triage`, `test_load_reads_once`.
- **Red often, not fixed:** `test_chatlog::test_the_chats_read_says_the_tasks_status_with_the_card_it_draws` (2 of 6 at 5959dba9d, 2 of 2 here): the gap-core merge's `if held: _RAISED` leaves a filed card's row to the worker, header 'his move' a beat before the card; recording every raise (`98f78c452`) reddened seed 44 - reverted.
- **Load-flaky** (green alone): seed 47 (1 of 2 alone), `test_core_simple_spec`[coding] x2, `test_agent_at_work_triage` x2, `test_rank`, `test_action_record`, `test_browser_done_is_a_press`, `test_agent_toolbox`, `test_shell_gate` (10, one run in two), `test_no_ai_no_start` x5, invariant seed 3 (2 of 5 alone - I4 held call with no waiting card; baseline), `test_core_simple_spec` three-people[api] (5/5 alone), rail rows (4/4 alone), `test_chat_ready` (was 1 in 5, fixed), `test_wabridge`, `test_moves_instant`, contract `test_cards_stay` page-step (once).
## Needs his word
`test_agent_lights` rewritten to press one card twice (`c16759c18`, green): the once-guard is `verdicts.told`'s TOLD audit, NOT the row - nothing reads `cardrow.answer`'s `answered`, so card-row.md's "`gone -> answered` replaces `_WOKEN`" is untrue: make the row the guard or fix the plan.
gap-turns' plan says the marker road is gone; merges left it live in `send_prompt` (kept working). A card's Codex that fails auth now clock-retries ("trying again at"). His line over his own waiting email shows nothing under it until the turn's first words.

NOT READY - gap-parity is out (parity-sec2: DO NOT MERGE); 7 reds that predate this run stand (3 of them red on master too), plus the chatlog status flake and seed 3's I4; several owner decisions above.
