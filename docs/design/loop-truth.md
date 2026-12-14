# The agent is told the truth | items 7, 10 and 11, 2026-12-13

Branch `loop-truth`, off master `4d0955a`. Three items of [browser-agent-gaps.md](browser-agent-gaps.md) ("Settled after the Codex review"),
each with a test in the nearest test file that fails on master and passes here. No agent is told anything new as an instruction: what
changed is in tool answers (facts) and in state. `tests/contract` and its LOCK are untouched, and pass. No `website/src` change.

## Item 7: what Taskuary changed in the agent's input is said

**What was wrong.** `proposals.queue` normalizes a proposal before its card is raised. It drops fields the card does not draw
(`shown_only`), makes a video the MP4 its network takes (`linkedin.as_mp4`) and fills unnamed choices from Connections
(`connectorcatalog.with_defaults`). None of it reached the agent. `queue` returned `on_card` lines, but a held call's answer is rebuilt from
the records (`agenttools.came`, `events.stands`) and a call of many is answered by `bulkcard.answer` directly, so both dropped them.
`proposals.post_of` also dropped a post's unknown fields itself, silently, and took only the first of several `attach` files.

**The fix.**
- Each change is recorded where it happens, into `changed`, and stored in the card's one fact list: `card.fact(..., drawn=False)`. The line
  is kept in an audit row `card_fact`, with a hash of the revision it was said of. `drawn=False` means the heading is not changed, because
  the card already draws the result (the filled choice, the MP4).
- `card.facts(store, rid)` reads the list back. Both answer builders append it: `came` (single, held or not) and `bulkcard.answer`
  (each item's own result). Lines that were already drawn (`media_note`) now reach a held answer too.
- Only names and labels are said, never a value. A dropped field is named, never echoed. A filled default is named by the card's label and
  choice. A field that is not a choice is said as "its saved default".
- **A material omission refuses.** A recipient or a file the card has no place for (`to`, `cc`, `attachments` ... on a post) is refused
  with the fix (`proposals.MATERIAL`, raised by `shown_only`). A post given two `attach` files is refused in `post_of`, never sent with the
  first one alone.

**Tests** (fail on master, pass here):
- `test_post_with_picture.py::OnePress::test_a_video_in_another_format_is_made_the_mp4_its_network_takes_and_the_card_carries_that`:
  a converted video, named from and to.
- `test_agent_sends_are_proposals.py::ACardRunsWhatItShows::test_a_field_left_off_its_card_is_named_in_the_calls_answer_never_its_value`:
  a dropped undrawn field, with no value echoed.
- `test_agent_sends_are_proposals.py::ACardRunsWhatItShows::test_a_recipient_or_a_file_its_card_cannot_carry_is_refused_with_the_fix_never_dropped`
- `test_action_cards.py::OnePress::test_a_default_taskuary_filled_is_named_in_the_cards_answer`: a filled default. A named choice is no change.
- `test_bulk_card.py::test_a_bulk_cards_answer_names_what_taskuary_changed_of_each_item`: a bulk card, per item.
- `test_bulk_card.py::test_a_networks_entry_is_a_post_of_its_network_whatever_kind_it_names`: **changed.** A red-team test that expected
  the entry's `to` to be dropped silently now expects the set to be refused with the fix. The red-team concern (it never becomes an
  email) still holds.

**Deleted.** `post_of`'s own silent drop. Unknown fields ride on to `shown_only`, the one place that drops them, and it says so.

## Item 10: the page step he dismissed

**Traced** (`test_browser_done_is_a_press.py::DoneIsAPress::test_a_saved_sign_in_the_site_turns_away_holds_the_call_that_asked_and_his_dismiss_is_its_answer`).
The unheld raise is the saved sign-in road.
1. `hand_over` → `signin.needs` starts the fill on a thread and returns `auto` at once. The call answers "Taskuary is signing in" and is
   held at nothing.
2. If the site turns the fill away, `_auto` calls `ask()` on that thread. That records the request and raises the page-step review, with
   no `presswait.RAISED` in its context, so there is no waiter.
3. His Dismiss is `_no`, heard at the next turn. The agent, told it was signing in, presses Sign in itself. Only the submit gate stops it.

On master, the test's waiter assertion fails: `presswait.holding` is False while his card waits.

The `your_turn` branch and the `signin.needs` branch without a saved sign-in were both held already (the existing
`test_a_step_only_he_can_do_is_one_card_...`). A hand-off raised at a turn's end (`ended=True`) or by the background watch has no call to
hold. Its press wakes the agent once, as locked rule 3 says.

**The fixes.**
- `signin.needs` returns an event, `typed`, set when the fill ends. `browserview.hand_over` waits for it (`TYPED_FOR`, 60 s; not on a
  turn's end). A step the fill hands him is then this call's card, the call is held at it, and his Dismiss is its answer. A fill that went
  in answers `TYPED`, not "is signing in".
- A sign-in hand-off now keeps its tab and page on its card, as a your-turn did: `browsergate.on_tab` is the one writer for both
  (`signin._ask`, `watch_turn`).
- At dispatch, `browsergate.dismissed` reads the settled step of **the tab the command works**, by identity: the page-step card with this
  session and tab, newest first. An act there is refused, naming the card and its step, when all of these hold:
  - its newest step was dismissed by him;
  - the tab is still on that step's site;
  - he has written no line since.

  A step handed again on that tab, his line, or another site is a fresh attempt and is not blocked. Typing passes as before, since nothing
  leaves a page until a press.
- `agent_moved` compared against the session-wide `_BEGAN`. Movement is now kept per tab (`browserview._MOVED`, `browserview.moved`).
  `began(sid, moves)` marks the tab the command works. A look, or `tab new` (`browsergate.moves`), marks none. A hand-off with no tab
  recorded falls back to the session clock, as before.
- `_perform` settled `cardqueue.in_flight` (the oldest handed card) with a non-post result. It now settles only the card the act was held
  on: its `card`, written at its raise (`proposals.queue`), and only while that card is still in flight. `cardqueue.py` was not touched:
  `cardqueue.done` is called only when its own `in_flight` is that card.

**Tests** (each fails on master):
- the trace above;
- `test_an_act_on_the_tab_whose_step_he_dismissed_is_refused_naming_it_and_a_fresh_attempt_is_not` (another tab, another site, his line);
- `test_a_step_handed_again_on_the_tab_is_a_fresh_attempt`;
- `test_his_tab_redirecting_while_the_agent_works_another_tab_never_ends_his_step`: drives `watch` with tab A redirecting after a click on
  tab B;
- `test_a_late_result_of_one_held_act_never_settles_the_card_in_flight_after_it`.

**Deleted.**
- `watch_turn`'s own `pagestep.sync` + `pagestep.handed`, folded into `on_tab`.
- The session-clock read in `agent_moved`.
- The "oldest in flight" match in `_perform`.

## Item 11: a long call on the Claude CLI pane

**What was wrong.** The steps of a Claude pane come from its CLI's own log (`chatlog.logged` → `steps_of`). A call is keyed by the CLI's
own id, `call:<tool_use id>`. `agenttools.rpc` only logged a call that reached Taskuary over MCP, so nothing marked it at work from the
server's side.

**The fix.** `agenttools.at_work` writes the call's running step at the door, then its end: `completed`, or `failed` on an exception or an
interrupted call. It writes them under **the same row key the log writes for that id**, so the log's later read is the same row, never a
second one. It writes only where all three identities are known:
- **the task**: the door's own;
- **the session**: exactly one live session on the task, a `terminal.Term` running Claude, not ACP. A chat session's trace road and every
  ACP road draw their own `tool_call` updates (`chatlog.feed`), so they are never doubled;
- **the call**: Claude Code's `_meta["claudecode/toolUseId"]` on the request.

**Not verified:** that every Claude Code version sends `_meta["claudecode/toolUseId"]`. Where it is absent, nothing is written and the
pane behaves as on master.

A call that raises a card, a question or a hand-off writes no step, so the card stands alone. So does any call made while a card of the task
waits (locked rule 3). The running row carries its `at`, so `chatStream.js` says "label - 25s" past `WAIT_SAID` with no UI change. A deadline
answer (`late`) ends the row with that answer. The worker it left running is not cancelled, as before.

**Tests** (`test_agent_toolbox.py`):
- `test_a_call_from_the_claude_pane_is_a_running_step_while_it_runs_and_its_log_writes_the_same_row`: a paused call draws a running
  step; the log's read is the same row. Fails on master.
- `test_two_calls_of_one_name_at_once_are_two_steps_and_a_failure_ends_its_own`: concurrent calls stay distinct, and a failure ends its
  own row. Fails on master.
- `test_an_acp_call_and_a_call_with_no_id_of_its_own_write_nothing_here`: guard.
- `test_a_call_while_a_card_waits_and_a_card_call_draw_the_card_alone`: guard.

The two guard tests pin behaviour master already had (no row), so they pass there. The first two fail on master: no row is written.

**Deleted.** Nothing. This item adds the one missing producer, about 25 lines, and reuses `chatlog.step` / `one_step` rather than a new
in-flight table.

## Left open

- Item 10: a hand-off raised with no call at all (a turn's end, a background ask) still reaches the agent at its next turn. That is right
  by locked rule 3, and the gate's refusal now names the dismissed step if the agent acts on it anyway.
- Item 11: the live adapter of the original replay was not identified. If it was an ACP road, its first `tool_call` update not being
  drawn is a separate bug.
