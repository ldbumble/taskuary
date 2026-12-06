# Test cleanup report (branch `test-cleanup`, 2026-12-06)

The job: clean up the garbage tests outside the locked set - fixed sleeps, tests that assert source text or a phrase, duplicates.
No product code changed. Nothing in `tests/contract/`, `tests/test_contract_lock.py`,
`tests/processing/test_presses_count_statements.py` or `taskuary/templates/agents.md` was edited. Not merged.

## How it ran

The work was resumed after a usage limit, and **two sessions resumed it at the same time** on this one branch. Each swept the whole
suite with subagents on disjoint file groups (ten groups in one session, seven in the other) and both pushed here. They were merged,
never force-pushed: where both edited the same lines of a file, the version pushed first stands; where the edits did not meet, both
apply; a file only one sweep reached keeps that sweep's change. Every file the merges touched was run again afterwards (below).

## The numbers (against `master`)

| | master | this branch |
|---|---|---|
| fixed sleeps in `tests/` (outside the locked files and `tests/waiting.py`) | 409 | 122 |
| `def test_` | 13,855 | 13,707 |
| test files | 969 | 964 |
| lines in `tests/` | | 955 added, 2,814 removed, in 376 files |

- **Sleeps replaced by a wait for the state: about 290.** `tests/waiting.py` is the one helper: `until(cond)` returns the moment the
  state holds (289 calls), `stays(cond, secs)` is the honest bounded look for a negative (35 calls), `next_second()` waits for the
  clock's own next whole second where a stamp is a whole one. Hand-rolled `for _ in range(N): ... sleep` poll loops became `until`.
  Where there was something better than polling it was used: a thread joined, an Event the fake already had, a barrier two callers meet at.
- **Moved to a faked clock or a set time:** `tests/fake_clock.py` is now used by 7 files (3 on master); a report's runs tick a clock
  instead of sleeping a second each; two file-age tests set the mtime instead of waiting for it.
- **Left, 122, each with its reason on the line** (`# sleep is the point: ...`): 34 are in the fakes (`tests/fake_*.py` - a slow CLI
  or server is what they are), the rest are a debounce or timeout window, an act that must still be running at the second press, a
  model slower than its deadline, or a whole-second stamp that must differ (see "What is left").

## Tests deleted: 164, and why

By kind: **36 source scans** (a test that read `.py`/`.jsx` source, walked an AST or grepped the tree and asserted a string was or
was not there), **127 wording pins or duplicates** (the only assertion was a phrase of a prompt, a tool description, a guide, a
template or a label; or the test repeated another through the same road), **1 defined twice under one name** in the same file (the
second silently shadowed the first). The split between scans and the rest is by what the deleted body did; pins and duplicates are
not told apart in the list below. 17 tests were added where a scan or a pin became a behaviour assertion - a seeded card now answers
its own test instead of being found by a regex; a sender-trust rule is asserted through the store instead of read out of the source.

Five files went whole: `test_data_is_coding.py`, `test_how_it_works.py`, `test_local_files_are_agent_work.py`,
`test_no_shadowed_names.py`, `test_one_owner.py`.

Kept on purpose, even where written as a scan: irreversible-act guards (nothing sends, pays, deletes or pushes without the press),
privacy guards (nobody real in fixtures, demo or docs; no secret in a prompt or a log), tests over data files the app runs on
(catalogues, schemas), parsers of structure, and packaging checks (for example the guard that nothing starts a process around
`spawn`, which protects the exe's unpack folder).

### Group 0: `test_` (1 tests)

- `tests/test_no_shadowed_names.py` **(file deleted)**
  - `test_no_module_redefines_a_top_level_name` - source scan

### Group 1: `test_a - apireads` (8 tests)

- `tests/test_action_record.py`
  - `test_no_press_the_app_itself_writes_is_left_to_its_bare_name` - source scan
- `tests/test_agent_at_work_triage.py`
  - `test_it_says_a_different_ask_is_its_own_task_whatever_the_level` - wording pin or duplicate
  - `test_the_guide_says_a_continuation_is_the_agents_own_work` - wording pin or duplicate
- `tests/test_agent_desktop.py`
  - `test_the_hold_is_promised_only_where_there_is_one` - wording pin or duplicate
- `tests/test_agent_lights.py`
  - `test_the_agent_is_never_told_of_a_try_again_button_its_page_may_not_draw` - wording pin or duplicate
- `tests/test_agent_sentence.py`
  - `test_no_python_or_desktop_site_composes_the_sentence_itself` - wording pin or duplicate
- `tests/test_agent_toolbox.py`
  - `test_an_agent_is_told_to_offer_to_keep_code_it_wrote_as_a_routine` - wording pin or duplicate
- `tests/test_ai_usage.py`
  - `test_every_name_a_call_site_gives_is_on_the_one_list` - source scan

### Group 2: `test_apiwrites - browser_session` (16 tests)

- `tests/test_app_uptime.py`
  - `test_the_instruction_warns_against_calling_a_shut_app_a_dead_scheduler` - wording pin or duplicate
- `tests/test_assistant_blocks.py`
  - `test_the_page_and_the_server_name_the_same_blocks` - source scan
- `tests/test_assistant_hand_it_on.py`
  - `test_the_index_says_any_address_will_do` - wording pin or duplicate
- `tests/test_assistant_lines_kept.py`
  - `test_the_page_guide_says_acts_speak_for_themselves` - wording pin or duplicate
- `tests/test_assistant_meeting.py`
  - `test_the_index_names_meeting_new_where_new_work_is_and_its_description_is_one_the_model_would_pick` - wording pin or duplicate
- `tests/test_assistant_started_job.py`
  - `test_the_index_and_the_tool_say_an_agents_job_starts_at_once` - wording pin or duplicate
  - `test_a_press_on_a_live_agent_is_refused_in_plain_words` - wording pin or duplicate
- `tests/test_assistant_whole_app.py`
  - `test_the_description_names_every_destination` - wording pin or duplicate
- `tests/test_async_triage.py`
  - `test_only_arrive_writes_a_messages_task` - source scan
- `tests/test_brain_parity.py`
  - `test_the_browser_is_offered_where_there_is_one_and_said_where_there_is_not` - wording pin or duplicate
- `tests/test_brainroute.py`
  - `test_every_build_llm_in_the_app_names_its_job` - source scan
- `tests/test_browser_gate.py`
  - `test_the_brief_says_to_fill_it_and_leave_the_last_press_to_the_owner` - wording pin or duplicate
  - `test_the_judge_is_told_a_field_of_an_unsent_form_is_reversible` - wording pin or duplicate
- `tests/test_browser_on_demand.py`
  - `test_the_agent_is_told_of_it_in_one_sentence_where_it_is_told_its_browser` - wording pin or duplicate
  - `test_every_agent_is_told_one_road_whatever_its_ai` - wording pin or duplicate
- `tests/test_browser_session.py`
  - `test_what_the_agent_is_told_covers_driving_it_and_the_line_it_must_not_cross` - wording pin or duplicate

### Group 3: `test_browser_view - compose` (25 tests)

- `tests/processing/test_census_reads_only_what_it_needs.py`
  - `test_nothing_the_census_skips_is_referenced_by_it` - source scan
- `tests/processing/test_census_skips_what_cannot_move_it.py`
  - `test_every_column_the_census_reads_is_watched` - source scan
- `tests/test_browser_view_in_canvas.py`
  - `test_a_captcha_is_the_owners_and_is_handed_over_on_the_view` - wording pin or duplicate
- `tests/test_browser_workflow.py`
  - `test_the_setup_sorter_is_told_a_website_is_the_walk_throughs` - wording pin or duplicate
  - `test_the_brief_tells_it_to_stop_and_not_touch_the_tab` - wording pin or duplicate
- `tests/test_button_promises.py`
  - `test_approve_says_a_finish_card_merges_first` - wording pin or duplicate
  - `test_approve_does_not_claim_to_continue_a_session` - wording pin or duplicate
  - `test_the_end_session_sentence_is_the_handlers` - wording pin or duplicate
  - `test_from_now_on_promises_only_the_kind_of_mail_that_was_pressed` - wording pin or duplicate
- `tests/test_buttons.py`
  - `test_an_install_on_the_previous_stock_text_moves_to_the_new_one` - source scan
- `tests/test_call_road_checks.py`
  - `test_after_my_meetings_is_the_token_calendar_or_not` - wording pin or duplicate
  - `test_an_answer_with_no_agent_waits_for_the_next_one_and_never_starts_one` - wording pin or duplicate
- `tests/test_cards_never_relit.py`
  - `test_no_road_of_code_brings_a_card_back` - wording pin or duplicate
  - `test_the_agent_is_offered_no_tool_that_brings_a_card_back` - wording pin or duplicate
- `tests/test_chat_is_not_one_task.py`
  - `test_the_same_ask_continued_stays_on_its_task` - wording pin or duplicate
  - `test_an_answer_to_a_live_agent_is_never_split_off` - wording pin or duplicate
  - `test_with_no_brain_nothing_joins_but_the_facts` - wording pin or duplicate
- `tests/test_chat_shows.py`
  - `test_the_tool_says_it_takes_a_folder` - wording pin or duplicate
- `tests/test_cli_help.py`
  - `test_no_browser_says_what_it_does` - wording pin or duplicate
- `tests/test_cli_setup.py`
  - `test_it_names_the_button_this_app_now_has` - wording pin or duplicate
- `tests/test_combine_level.py`
  - `test_the_guide_keeps_a_chats_own_answer_in_that_chat` - wording pin or duplicate
  - `test_the_guide_and_the_schema_ask_for_it` - wording pin or duplicate
- `tests/test_compose_sources.py`
  - `test_the_source_briefing_is_not_the_report_briefing` - wording pin or duplicate
- `tests/test_compose_workflows.py`
  - `test_the_builder_knows_taskuary_is_where_results_land_and_builds_a_clear_request` - wording pin or duplicate
  - `test_an_unclear_request_is_still_asked_about` - wording pin or duplicate

### Group 4: `test_computer_use - files` (13 tests)

- `tests/test_danger_verdict.py`
  - `test_the_prompt_explains_it_and_rides_on_an_owner_document_that_never_asks` - wording pin or duplicate
- `tests/test_data_is_coding.py` **(file deleted)**
  - `test_a_data_change_in_the_owners_systems_is_coding` - wording pin or duplicate
  - `test_reading_and_checking_stay_off_the_coding_agent` - wording pin or duplicate
  - `test_an_ask_of_the_owner_as_themselves_is_theirs` - wording pin or duplicate
- `tests/test_demo.py`
  - `test_the_task_views_road_reaches_the_kind_check` - source scan
- `tests/test_desktop_stress_words.py`
  - `test_the_agent_is_told_its_reply_is_a_card_under_next_steps` - wording pin or duplicate
  - `test_the_assistant_reports_what_the_agent_needs_never_as_the_agent` - wording pin or duplicate
- `tests/test_developer_mode.py`
  - `test_on_the_guide_keeps_its_coding_option` - wording pin or duplicate
- `tests/test_digest_brief.py`
  - `test_errors_then_meetings_lead_and_the_old_stock_prompt_still_upgrades` - wording pin or duplicate
- `tests/test_ended_short_words.py`
  - `test_the_turn_end_judge_is_told_a_person_it_waits_on_is_not_unfinished_work` - wording pin or duplicate
- `tests/test_evening_brief.py`
  - `test_the_prompt_asks_for_the_mark_never_a_bracketed_label` - wording pin or duplicate
- `tests/test_every_card_is_reachable.py`
  - `test_every_seeded_card_has_a_branch` - wording pin or duplicate
- `tests/test_factory.py`
  - `test_chips_match_the_latest_route_review_and_run` - wording pin or duplicate

### Group 5: `test_files_promised - landing` (11 tests)

- `tests/test_floor_wave_b.py`
  - `test_every_refusal_says_the_way_on` - wording pin or duplicate
- `tests/test_fresh_evaluation.py`
  - `test_the_settled_machinery_is_gone` - wording pin or duplicate
- `tests/test_general_brain_is_chosen.py`
  - `test_no_launch_road_defaults_a_missing_cli_to_any_one_cli` - source scan
- `tests/test_genuine_signin_not_a_scam.py`
  - `test_the_guide_says_banners_are_no_evidence_and_a_verified_service_s_link_is_no_scam` - wording pin or duplicate
- `tests/test_goals_chat.py`
  - `test_a_fresh_goal_offers_its_first_step` - wording pin or duplicate
  - `test_a_goal_on_track_needs_nothing` - wording pin or duplicate
- `tests/test_hipaa_ai.py`
  - `test_the_wrong_address_message_names_the_address_not_the_code` - wording pin or duplicate
- `tests/test_how_it_works.py` **(file deleted)**
  - `test_how_it_works_describes_the_rail_by_arrival_and_no_timeline` - wording pin or duplicate
- `tests/test_inline_pictures.py`
  - `test_both_ingest_roads_ask_the_same_question` - wording pin or duplicate
- `tests/test_kinds.py`
  - `test_a_brain_is_a_tool_and_a_profile_is_instructions` - wording pin or duplicate
  - `test_no_module_types_the_kinds` - source scan

### Group 6: `test_lane - owner_line_is_kept` (18 tests)

- `tests/test_lane_vocabulary.py`
  - `test_a_lane_label_still_reads_as_the_row_does` - wording pin or duplicate
- `tests/test_lanes_registry.py`
  - `test_no_module_retypes_one` - source scan
- `tests/test_lifespan_loops_are_guarded.py`
  - `test_the_lifespan_starts_the_loops_we_think_it_does` - wording pin or duplicate
- `tests/test_local_files_are_agent_work.py` **(file deleted)**
  - `test_the_guide_says_local_file_work_is_the_general_agents` - wording pin or duplicate
  - `test_a_folder_named_in_an_ordinary_ask_is_no_danger` - wording pin or duplicate
- `tests/test_no_dead_end_gates.py`
  - `test_only_wall_writes_the_words_a_no_opens_on` - source scan
  - `test_every_deny_is_a_wall_his_card_or_a_value_one_of_them_made` - source scan
  - `test_every_refusal_the_acp_gate_returns_and_every_page_no_goes_through_wall` - source scan
- `tests/test_no_reply_is_the_writers_call.py`
  - `test_the_close_out_writer_is_told_it_may_say_so` - wording pin or duplicate
- `tests/test_one_owner.py` **(file deleted)**
  - `test_general_working_is_read_by_taskstate_only` - source scan
  - `test_a_tasks_status_is_carried_as_the_one_object` - source scan
  - `test_no_module_keeps_its_own_task_state_words` - source scan
  - `test_the_page_never_derives_a_task_state_of_its_own` - source scan
  - `test_the_raw_columns_of_a_cards_state_are_read_only_by_its_owners` - source scan
  - `test_a_card_set_aside_or_taken_back_is_told_apart_only_by_its_owners` - source scan
  - `test_whether_a_card_waits_on_him_is_asked_of_card_alone` - source scan
  - `test_no_component_reads_a_cards_raw_columns` - source scan
- `tests/test_origin_ideas.py`
  - `test_the_agent_is_told_a_fact_about_the_owner_s_history_not_a_sentence_to_say` - wording pin or duplicate

### Group 7: `test_owner_line_once - reason_network` (13 tests)

- `tests/test_poll_merge.py`
  - `test_nothing_outside_the_store_writes_a_cards_whole_config_from_its_own_read` - source scan
- `tests/test_profile_is_a_role.py`
  - `test_coding_ignores_a_profile_triage_named` - wording pin or duplicate
  - `test_general_with_no_profile_names_nobody` - wording pin or duplicate
  - `test_general_never_falls_through_to_coder` - wording pin or duplicate
  - `test_general_refuses_a_coding_role` - wording pin or duplicate
  - `test_an_unknown_profile_names_nobody` - wording pin or duplicate
  - `test_triage_is_shown_no_workers` - wording pin or duplicate
  - `test_an_operator_document_is_shown_none_either` - wording pin or duplicate
  - `test_regular_agent_takes_no_as` - wording pin or duplicate
- `tests/test_prompt_sources.py`
  - `test_the_page_and_the_server_name_the_same_cards` - source scan
- `tests/test_promptmap_and_catalog.py`
  - `test_it_says_which_prompt_the_message_is_the_user_turn_of` - wording pin or duplicate
- `tests/test_question_to_someone_else.py`
  - `test_the_guide_says_a_name_nudge_is_that_persons_and_an_answered_follow_up_is_not_the_owners` - wording pin or duplicate
- `tests/test_quick_work.py`
  - `test_there_is_no_second_agent_to_hand_on_to` - wording pin or duplicate

### Group 8: `test_recent_closures - sheets` (24 tests)

- `tests/processing/test_sender_trust_scope.py`
  - `test_a_thread_the_sender_cites_is_no_evidence_he_wrote_to_them` - duplicate (same name defined twice)
- `tests/test_recent_closures.py`
  - `test_the_shipped_instructions_name_it_themselves` - wording pin or duplicate
- `tests/test_reply_needs_agent.py`
  - `test_the_guide_sends_thinking_reviewing_and_opinions_to_the_general_agent` - wording pin or duplicate
  - `test_the_guide_keeps_banter_off_the_title` - wording pin or duplicate
- `tests/test_reply_voice.py`
  - `test_work_that_needs_doing_is_answered_in_the_first_person` - wording pin or duplicate
  - `test_a_finished_job_is_reported_as_the_writers_own_work` - wording pin or duplicate
- `tests/test_repo_left_to_the_agent.py`
  - `test_the_guide_asks_for_none_and_an_owners_edited_copy_loses_the_paragraph` - wording pin or duplicate
- `tests/test_report_order_and_research.py`
  - `test_the_brain_is_given_the_walk_through_road_and_the_test_for_it` - wording pin or duplicate
- `tests/test_report_prompt_isolation.py`
  - `test_a_line_about_one_mail_must_add_what_the_mail_does_not` - wording pin or duplicate
- `tests/test_report_routing.py`
  - `test_the_prompt_no_longer_asks_for_a_sentence` - wording pin or duplicate
- `tests/test_report_sources_honest.py`
  - `test_the_seeded_prompt_names_no_channel_and_an_unedited_old_one_is_healed` - wording pin or duplicate
- `tests/test_research.py`
  - `test_reading_the_web_is_a_read` - wording pin or duplicate
- `tests/test_research_is_agent_work.py`
  - `test_the_guide_says_research_is_general_and_only_the_booking_waits` - wording pin or duplicate
  - `test_an_ask_to_book_is_done_in_the_browser` - wording pin or duplicate
- `tests/test_row_presentation.py`
  - `test_for_later_says_back_in_once` - wording pin or duplicate
- `tests/test_scam_reads_as_danger.py`
  - `test_a_document_that_takes_only_the_shape_is_handed_the_same_bullet` - wording pin or duplicate
- `tests/test_seeded_reports.py`
  - `test_the_evening_checkup_promises_no_count_and_no_praise_the_data_does_not_bear_out` - wording pin or duplicate
- `tests/test_send_is_not_close.py`
  - `test_the_button_is_send_and_says_the_task_stays_open` - wording pin or duplicate
- `tests/test_settings_paths.py`
  - `test_every_settings_path_names_a_place_that_exists` - wording pin or duplicate
  - `test_pick_a_brain_points_where_the_brain_pickers_are` - wording pin or duplicate
- `tests/test_settings_schema.py`
  - `test_every_settings_link_the_app_writes_opens_a_section_that_exists` - source scan
- `tests/test_setup_skill.py`
  - `test_the_skill_ships_with_the_package_and_says_what_a_walkthrough_must_know` - wording pin or duplicate
- `tests/test_setup_walk.py`
  - `test_a_taskuary_configuration_walk_keeps_the_shipped_procedure` - wording pin or duplicate
  - `test_the_sort_reads_intent_and_carries_no_word_list` - wording pin or duplicate

### Group 9: `test_shell_gate - totp` (17 tests)

- `tests/test_show_view.py`
  - `test_the_tool_takes_it_and_its_guide_says_what_it_draws` - wording pin or duplicate
  - `test_the_line_every_road_lists_says_a_view_is_shown_again_under_its_id` - wording pin or duplicate
- `tests/test_signature_learn.py`
  - `test_the_writer_is_never_told_to_sign_saved_or_not` - wording pin or duplicate
- `tests/test_signup_from_a_message.py`
  - `test_the_offer_names_only_taskuarys_browser_and_asks_for_a_plain_reason` - wording pin or duplicate
- `tests/test_skills.py`
  - `test_the_drafter_is_not_there` - wording pin or duplicate
- `tests/test_soul_interview.py`
  - `test_it_does_not_assume_the_owner_writes_code` - wording pin or duplicate
  - `test_the_approval_gate_is_fixed_not_an_interview_choice` - wording pin or duplicate
  - `test_people_and_project_routing_are_two_different_kinds_of_memory` - wording pin or duplicate
- `tests/test_stand_ins_stay_out_of_code.py`
  - `test_no_stand_in_name_is_a_string_literal_or_a_flag_in_the_app` - source scan
- `tests/test_stay_open.py`
  - `test_the_quiet_screen_road_is_gone` - wording pin or duplicate
- `tests/test_store_app_cli.py`
  - `test_the_message_denies_the_two_wrong_conclusions_and_names_the_cause` - wording pin or duplicate
- `tests/test_stranger_live_fixes.py`
  - `test_both_ways_taskuary_starts_uvicorn_go_through_that_server` - source scan
- `tests/test_stream_agent_fixes.py`
  - `test_where_the_agent_reads_what_is_learned_it_is_told_how_a_rule_is_kept` - wording pin or duplicate
- `tests/test_terminal.py`
  - `test_the_seed_and_the_file_it_points_to_agree_on_taskuarys_api` - wording pin or duplicate
- `tests/test_the_split_holds.py`
  - `test_the_old_role_chain_is_gone` - wording pin or duplicate
- `tests/test_timewords.py`
  - `test_no_module_writes_its_own_ago` - source scan
  - `test_no_module_pluralises_a_count_by_hand` - source scan

### Group 10: `test_tracker - zz` (18 tests)

- `tests/test_triage_pr_rule.py`
  - `test_the_migration_says_what_the_template_says` - wording pin or duplicate
- `tests/test_triage_reads_not_guesses.py`
  - `test_the_heuristic_is_gone` - wording pin or duplicate
- `tests/test_unpack_folder.py`
  - `test_nothing_starts_a_process_around_spawn` - source scan
- `tests/test_vendor_invites_fyi.py`
  - `test_the_model_is_told_an_invitation_is_a_task_unless_it_is_spam` - wording pin or duplicate
  - `test_a_reminder_that_the_owners_own_event_starts_soon_is_not_an_invitation` - wording pin or duplicate
- `tests/test_walk_order_is_rail_order.py`
  - `test_next_from_a_working_agent_on_the_table_brings_the_next_row` - wording pin or duplicate
- `tests/test_whatsapp_images.py`
  - `test_the_bridge_downloads_images_as_well_as_audio` - source scan
  - `test_both_kinds_go_through_one_download` - source scan
- `tests/test_who_else_it_went_to.py`
  - `test_the_classifier_and_the_guide_carry_it` - wording pin or duplicate
- `tests/test_wording_slips.py`
  - `test_triage_is_told_to_call_the_owner_by_name_or_they` - wording pin or duplicate
- `tests/test_worker_brief.py`
  - `test_the_job_template_says_agents_on_the_owners_tasks_read_it` - source scan
  - `test_letters_are_signed_and_a_chat_answer_to_the_owner_never_is` - source scan
- `tests/test_worker_scenarios.py`
  - `test_response_end_without_completion_is_unknown` - wording pin or duplicate
  - `test_explicit_finish_is_finished_with_its_result` - wording pin or duplicate
  - `test_an_error_or_interruption_is_never_completion` - wording pin or duplicate
  - `test_the_owner_stopping_a_run_is_stopped_not_finished` - wording pin or duplicate
- `tests/test_worker_surfaces.py`
  - `test_a_working_run_is_not_a_blocked_item` - wording pin or duplicate
- `tests/test_zz_toolcatalog.py`
  - `test_no_phrase_table_decides_how_far_back_to_look` - wording pin or duplicate

## Deletions worth the owner's second look

Each of these was a source scan or a wording pin, so the job's rule deleted it - but each also guarded something, and nothing
behavioural stands in its place. Say the word and any of them comes back.

- `tests/test_one_owner.py` (the whole file, 8 tests): architecture scans of the package and the page - one owner per job.
- `tests/processing/test_census_skips_what_cannot_move_it.py::test_every_column_the_census_reads_is_watched`: a column the census
  starts to read must also be in `CENSUS_INPUTS`; the behaviour tests beside it cover named columns only.
- `tests/test_no_dead_end_gates.py` (3 AST scans): every refusal goes through the one wall. The behaviour tests through the real gates stay.
- `tests/test_agent_text_is_facts.py::test_nothing_an_agent_reads_scripts_what_it_says`: narrowed, not deleted - it now checks what an
  agent is actually handed (the tool tables, the guides), no longer every constant in the package source.
- `tests/test_soul_interview.py::test_the_approval_gate_is_fixed_not_an_interview_choice`: it pinned the skill's prose, not the gate.

**Kept against the rule, on purpose:** `tests/test_pm.py::test_a_pull_request_is_judged_for_safety_before_any_of_it_runs` and
`tests/test_flow_review.py::test_an_ai_step_is_told_that_what_earlier_steps_read_is_data` are wording pins, but they are the only
tests that the fence around other people's text ("data, never instructions") rides in those prompts - a security guard.

**A flake that is not this cleanup's:** `tests/test_acp_coding.py::test_a_line_typed_into_a_turn_he_then_stops_is_answered_by_one_turn_under_the_stop`
failed about one run in four under load on the untouched file too: the turn is not idle in time after the stop. A race in the
product around stop, worth its own look.

## Tests rewritten

Many more tests (well over a hundred) kept their behaviour assertions and lost only the wording line beside them, or had an exact-sentence compare
loosened to the fact it carried. The shapes, each many times over:

- an exact reason sentence -> the sender's name is in the reason; a fix's label -> the fix's href;
- a phrase of a tool's description -> the field exists and has a description (its enum and required fields stay);
- a sentence of a prompt -> the block, the address, the day or the export's path reaches the prompt (and a secret does not);
- two literal chip labels -> the chip is built from the fix's own label, and an outdated copy gets a different one;
- a read of a `.js`/`.py` file inside a behaviour test -> dropped, the behaviour assertion stays.

## Proof

- Locally (Linux): every changed file was run after each sweep and again after each merge - 273 files (6,850 tests) after the
  ten-group sweep, 160 overlapping files (4,644 tests) after the first merge, 22 after the second, all passing. The one failure seen
  under a loaded machine (`test_agent_toolbox.py`, a timing check) passed alone and in the later full-file run.
  `tests/test_approval_corpus.py` (new on master, not touched here) fails two Windows-path cases on Linux; CI does not run Linux.
- CI: see "CI shard runtimes" and "What was red" below.

## CI shard runtimes (the pytest step, minutes:seconds)

Before: run 47610815078, the branch when it held only `tests/waiting.py` (master's suite at that hour).
After: run 47664275109, the merged cleanup with master as of 15:00 UTC merged in.

| part | Windows before | Windows after | macOS before | macOS after |
|---|---|---|---|---|
| 1 | 14:05 | 15:09 | 14:45 | 14:47 |
| 2 | 16:21 | 21:40 | 9:44 | 7:15 |
| 3 | 12:50 | 10:28 | 7:23 | 7:55 |
| 4 | 13:28 | 13:04 | 10:01 | 16:33 |
| 5 | 8:12 | 20:02 | 11:47 | 11:18 |
| 6 | 15:59 | 16:47 | 16:51 | 11:16 |
| total | 80:55 | 97:10 | 70:31 | 69:04 |

**The suite did not get faster on CI, and the table cannot show what the cleanup saved.** Three things moved between the two runs:
the parts are dealt by file size, so 2,800 fewer lines dealt the heavy files differently (Windows part 5 drew
`processing/test_cold_rail_after_restart.py`, 289 s by itself, and part 2 drew `test_presses_count_statements.py` at 461 s beside
the 365 s query corpus); master grew by some forty commits in between; and three full runs shared the runners while this one ran.
The long tests are the heavy untouched ones, not waits. One cleaned test did wait out its budget
(`test_approve_carries_on.py::...test_a_send_whose_wake_never_started...`: it waits for a start that this road never tries - 5 s on
master, 15 s on CI under the helper's CI slack); its look is now 1 s. That is the risk of the shared helper worth knowing: a wait
for a state that never comes costs three times its budget on CI, and passes. What the cleanup removed is on the order of a minute or two of fixed sleeping across the whole suite - real, but below
the noise of a run. The honest gain is flake resistance (a wait that scales its budget on CI instead of a guess), not minutes.
`tools/test_shard.py`'s measured shares are now stale and are the lever for the part times.

### What was red, and whose it is

Every test the cleanup touched passed on Windows and macOS in run 47664275109. The run was not green; nothing red was the cleanup's:

- `tests/test_contract_lock.py` (Windows 2, macOS 3): master had edited the locked `test_presses_count_statements.py` without the
  LOCK; master reverted that itself an hour later, and the revert is merged here.
- `tests/processing/test_presses_count_statements.py::test_his_words_on_an_item_start_its_task_without_waiting_on_anything`
  (locked): with the revert it fails again as it does on master - the product runs 642 statements where the lock allows fewer.
  It was red in the "before" run too. The fix is in product code or the owner's lock; neither is this job's to touch.
- `tests/test_approval_corpus.py`, two Windows-path cases (macOS 2): new on master that morning, untouched here, fails off Windows.
- `tests/test_audit_scenarios.py::test_scenario[q-coding]` failed once on Windows in a later run (47666852290) and passed in the two
  runs before it and locally. `tests/audit_scenarios.py` changed only in which `until` it calls. Seen once; watch it.
- `tests/test_agent_toolbox.py::...test_every_bad_shape_is_answered_at_once...` is a timing check that also fails on master's own runs.

## What is left

**Seams the product does not have** - each is a sleep or a bounded look that stays until there is something to wait on. None was
added; the job allowed it, but none was small enough to slip in beside a test-only change.

- **One clock for stamps.** `store._now()` and SQLite's own `'now'` write whole-second stamps and cannot be driven together, so
  "the card, then his line, then the answer" is told apart only by a real 1.1 s: about 25 sleeps (`test_chatlog.py` 12,
  `test_bulk_card.py` 4, `test_core_scenarios.py`, `test_cut_turn_kept.py`, `test_browser_gate.py`, `test_quick_work.py`,
  `test_cards_never_relit.py`). This is the largest single saving left.
- `funnel.pile`: nothing says a reader is waiting behind a running build (`test_advice_never_blocks.py` and three more).
- `ingest._pass_general` / `_pass_coding`: a pass waiting on `general.OPENING`, or queued behind the running turn, is not readable
  (`test_burst_one_rethink.py`, `test_carry_on.py`, `test_quick_work.py`).
- `general.take_line(wait=False)` and `terminal.type_into`: the starter and typing threads have no handle (`test_waitroom.py`).
- `terminal.Term._pump`: nothing marks the end of the pump's tail after `ended` (`test_sign_out.py`); the terminal websocket's
  read-but-unwritten frames are not observable (`test_terminal.py`).
- `server._dispatch_task_to_its_agent`, `_poll_reports(wait=True)`, `_WALK_READY` readers, `cli_hook`'s one-worker pool,
  `msauth.access_token`, `operations.execute`: "a second caller is now waiting" has no signal, so the fake widens the window by sleeping.
- `clipool`: a spare process has no "started" state (`test_cli_failure.py`, 2 s). `wabridge.check_link`: the restart runs on an
  unnamed thread. `outputs.keep_turn` compares a file's mtime with the real clock. `launchkey`: "my starter has exited" is only a wait.
- `general.send_prompt` (a stopped turn) and a chat's start have no idle signal, so two negatives are bounded looks.

**Not done.**

- The wording sweep was grep-led in the larger groups (assertions over captured prompts, guides and descriptions, then read in
  context), not a line-by-line read of all ~210,000 lines; a pin no pattern matched may remain.
- Duplicates were compared within a file and within families of files (`worker_*`, `walk_*`, ...), not across the whole suite.
- Where the two sweeps disagreed on the same lines, one version was taken whole; a deletion only the other sweep made in such a file
  was not carried over.
- 134 calls of `until(...)` stand as bare statements, not inside an assert. Each is safe only if the state always comes; one
  that never does passes silently after its budget (three times it on CI). They were not timed one by one - a run with a
  helper that records every wait that ran out would list them.
- The sleeps in the locked files are untouched (`tests/contract/test_agent_job_contract.py` has 7).
- `tools/test_shard.py` weighs five files by a measured share of the Windows run; those shares were not re-measured.
