# gap-replay: the design flaws a replay of a social-posts task found (5/10 on API and Codex)

Branch `gap-replay` from `integrate`. Each fix: its commit, a test red before.

1. **A no scoped too wide.** Assumed: his dismissal of a service's card is a ban on that service for the task. Wrong: it is his no
   to that card (rule 2); a line of his after it is his new word. Fix: `presspolicy.his_no(store, row)` - dismissed by him, no line of
   his since - the one reader; `browsergate.card_first` asks it (`presspolicy.answer` already reads the same rule off its turn; the
   bulk card's `HIS_NO` says "only if he asks"). Test `test_browser_gate::NothingAfterHisNo::test_his_line_after_his_no_is_his_new_word`
   (walk 42 kept beside it). `5254f06`.
2. **Tools did not say what a connection carries.** Assumed: the agent knows. No tool said; the connections fact claimed every
   picture network takes video. LinkedIn's connector DOES post video (MP4, Videos API); X/Bluesky refuse any. Fix: `video` on the
   catalogue's media field, `connectorcatalog.carries` the one fact - in each post tool's description (`systemtools.spec`), the
   connections fact (`docsync.act_cards`), and the site's answer (`browsergate._connected`, which said "picture or video" for X).
   Tests `test_systemtools::test_a_post_tool_says_what_its_connection_carries_...`,
   `test_browser_gate::test_a_connected_networks_site_says_what_its_connection_carries_from_the_catalogue`. `f304e76`, `0516771`.
   OPEN (asked first - changes what he sees): a video for X/Bluesky still raises a connected card whose press fails ("not a
   picture"); routing it to the browser road means `outbound.review_connect` drawing Connect on a connected network.
3. **Who he is.** Claude CLI and Claude-over-ACP carried SOUL/JOB in the system prompt every turn (resume included). Codex (CLI, ACP,
   an AI card's Codex harness) had it typed above the first user turn only - gone on a resumed-unchanged turn's compaction. Fix:
   Codex gets the system as `developer_instructions` on every launch (`llm.SYSTEM_CHANNEL`), and the ACP sig keys its config.
   Test `test_acp::...test_who_the_owner_is_rides_the_system_channel_of_every_turn_on_every_road`. `5e2aefd`.
   OPEN: OpenCode cards and Gemini/other ACP CLIs still type it once; not run on a real Codex binary; `workstreams.job_view`
   (a task under one workstream sees only that section of JOB.md) is a second suspect for "I run IT", unchecked against the task.
4. **Speed.** find_tools: nothing built per call; the first word search parsed every botocore service model (~460 files) inside
   the agent's call. Fix: `systemtools.warm()` at start. First find 1.7-2.6 s (0.2-0.4 s with the saved index) -> 0.05-0.09 s here;
   the 15 s live was not reproduced. Test `test_agent_toolbox::test_the_start_reads_every_modelled_operation_...`. `664befc`.
   funnel/pile: an open's `settle` threw away the whole rail cache and its writes were not patchable. Fix: written invalidate, row-only
   tables patched (`processing_rail.ROW_ONLY`, `store.rail_touched`). 262-277 ms -> 111-115 ms (1,200 tasks); NOT under 200 ms at the
   owner's scale (~0.5 s): the per-row present/peek each read and `PILE_EVERY` remain. Test
   `tests/processing/test_rail_incremental.py::test_a_row_opened_cards_again_only_that_row`. `d630789`.
   Card width: `.tq-turn-frame` had a cap, no width - it shrank to its content on a redraw. Fix: width = the card width (rule 14).
   Test `website/test/cardWidth.test.mjs` (a stylesheet test; not watched in a recording). Bundle rebuilt. `2d691ee`.
5. **The press round.** `general._WOKEN` deleted; the round now clears `_STARTING`, and presses cards his line set aside
   (`superseded` at once on integrate). `tests/test_realloop_presses.py` 2 red -> green. `92d9531`.

Untouched: how a saved post signature is added. Reds seen, also red on integrate: `test_card_invariants[3]`,
`test_load_reads_once::test_the_first_screen_reads_no_row_per_rail_row`, `test_chatlog::..._status_with_the_card_it_draws`;
seeds 36/47 failed once each under load and passed rerun.
