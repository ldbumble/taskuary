# core-acp: the agent's own loop runs the turn; a write is a permission prompt

Branch `core-acp` on `origin/merge-1209`, 2026-12-10, under the owner's ruling of 2026-12-09 ("yes remove all of it ... we run everything on
ACP"; "use whatever the existing harness uses ... No extra machinery if it's not needed"). Built by eight agents on disjoint slices, each merged by
fast-forward; `origin/core-simple-spec` (the black-box spec) and `origin/core-review` (the reviewer's additions and rulings) are folded in.

## What was deleted

- **The end_turn ritual**: the tool, its spec and handler, the summary marks and `assistant_summary` rows, every reader of `nothing_left` /
  `on_you` / `did` / `retry` / `held`, "you did:" history lines (a turn's answer comment now), "For you to do", `store.set_on_you`.
- **Turns Taskuary started by itself**: `hooks.judge_ended` and its prompt, `woke_for_silence` / `could_not` / `WAKE` / `SILENT`,
  `GeneralSession.wake`, `ACPCoding.wake`, `turnend.owes`, `agenttools.owed` / `unlit` / `aside`, `checkback.late`, peers' and shared files' starts.
- **The wake ladder**: `card.carries_on` / `met` / `unmet`, `verdicts._row_ended`, `general.approved` / `failed` / `hands_over` / `cut_turn`,
  `cardqueue.unheard` / `unheard_failures`, `events.wake_owed`. One rule left: `verdicts.told`.
- **"Card waits: not done" and filed-for-later**: `agenttools.on_him`, the gate's and the vendor-MCP door's refusals, `cardqueue.behind_says`.
- **Coaching and recaps**: `cardqueue.screen` ("WHAT THE OWNER'S SCREEN SHOWS"), `your_cards`, `left_open`, `on_screen`, `KEPT`, `ANSWER_FIRST`,
  `taskstate.job` ("WHERE THIS TASK STANDS"), `browsergate.stands`, the `found` field, "you are woken when..." everywhere.
- **Files**: `templates/prompts/hooks-ended.md`; tests `test_turn_summary`, `test_general_turn_ends_short`, `test_ended_short_words`; contract
  `test_end_turn_says_what_he_sees`, `test_no_dead_end`, `test_nothing_owed_left_unsaid`, `test_unmet_job_wakes_once`; `website/src/agentSummary.js`
  and two of its tests.
- **Net lines** (built bundle left out): 211 files, +3,634 / -5,457 = **-1,823**. Package: +979 / -2,059. Website: +83 / -579. Tests: +2,493 / -2,740.
  The target was thousands net; 5,457 lines went, and about 1,300 came back as the seven new test files below. No module was deleted whole:
  `turnend`, `presswait`, `cardqueue` and `selfclose` each still carry the cards and the one wait.

## What replaced it (no new queue, scheduler, state machine or wake path)

1. **The turn**: ends when the model stops; its last words are its answer. State from facts: a card / question / sign-in waits -> on him; a
   turn at work -> working; else done (`lanes.json`: `agentdone`, `chat_done` no longer read "on you").
2. **The wait** (`agenttools.in_line`, one function for the MCP door, `gate.answerer`'s `acp.Later`, Claude's hook, the vendor-MCP door): a call
   that arrives while a card waits waits at its own call, then is decided on its own; card-raising calls hold one lock per task from check to
   settle. A call behind a card he dismissed, that was set aside or whose press failed is answered not done and files nothing.
3. **Bulk**: every listed write tool takes `items`; one call = one Batch = one press = one answer with `results` per item (`bulkcard.answer`).
4. **Answers**: a card call answers exactly `done` / `not_done` / `next` + `review` + `results`, 400 characters a fact; a raise is never `done`.
5. **Wakes**: his line; new mail; its own check_back; his press on a card no call waits on, once (`verdicts.told`). `to_agent` starts nothing of
   Taskuary's own while a card waits.
- From the review: tools are no longer withheld by task kind (audit-cant-but-can); a tool that is there is never said "not listed yet"; search
  no longer ranks reads over writes; a gate that breaks says why; "agent done over a question card" reproduced and fixed at two causes
  (a question from a run that is gone; a card with empty `what`).

## The rules as rewritten (every changed sentence)

- **CLAUDE.md rule 2**: "its agent is woken then with what is left and why" -> "the call that waits at its card is answered with what is left
  and why - where no call waits, its agent is woken then, once". "its turn ending with its goal met settles it done" -> "its turn ending, its
  run not failed, settles it done; a run that failed or was stopped fails it on its card".
- **Rule 3, rewritten whole.** Gone: "every call of that turn is answered that the card waits for his press, and does nothing"; "What wakes the
  agent is its job, never the card"; the wake "where its last turn said its job is not met (its end_turn's `nothing_left`...)" or "where the
  card carries its `then`"; "a wake starts only when every card ... is settled, and an unmet job with a `then` is one wake". Now: a call behind
  a card waits at its own call; "The agent's own loop runs its turn ... Taskuary never judges whether a turn finished and never starts one by
  itself"; "What wakes the agent is a real event only: his line, new mail on its task, a check-back or a background job it set itself, and
  his press on a card no call waits on ... once, with what came of it, went or failed. A card no call of an agent raised wakes nobody.";
  `after_press` / `then` "is kept on the card and decides no wake".
- **Rule 6**: adds "read from facts: a card, a question or a sign-in waits; a turn is at work; else done. The turn ends when its agent stops,
  its last words its answer."
- **Rule 8**: `items` is "one act to many people or many things - every tool that writes takes them", "its call answered once with each item's
  result"; "every card queues, from whatever road raised it" -> "an agent's call waits at its own call until the card before it is settled
  (rule 3), a card no call raised (a mail's reply, a routine's step) queues".
- **agents.md**: "End your turn with end_turn; otherwise do not bother them." -> "Otherwise do not bother them."
- **Contract tests**: four ritual files deleted; `test_agent_job_contract` (section 3 WAKE, the restart test, the "calls do not block" test),
  `test_cards_stay_contract`, `test_his_line_is_answered_before_a_card`, `test_his_line_rides_on_the_held_answer`,
  `test_a_held_call_hears_what_came_of_its_card`, `test_a_tool_says_what_happened`, `test_tool_answers_tell_the_truth`,
  `test_a_reply_goes_on_its_thread`, `test_a_cards_note_is_drawn_with_it` rewritten to the rules above. New: `test_the_agents_loop_runs_the_turn`,
  `test_a_second_call_waits_at_its_own_call` (incl. 20 calls held at once), `test_a_press_wakes_only_a_call_that_is_gone`,
  `test_five_deletes_are_one_card_one_press` (MCP door, propose, find_tools `run`, ACP, Claude's hook). `LOCK` regenerated.
- docs/AGENT-DESIGN.md pillars 1, 3, 4, 5 and the flow follow.

## Dropped because it needed machinery

- Merging N separate shell calls of one response into one card (also the reviewer's ruling 8): one command line with many targets is one card;
  five separate `rm` calls are five cards, one after another.
- Re-attaching an identical `propose` to its own standing card after a restart (the shell road does; `propose`'s same-words check runs only
  after filing): it can raise a twin after his approve.
- Reopening a kept ACP conversation only where the harness did not relist after `find_tools`: it still reopens once per find.
- The 'ahead' placeholder turn row stays: it draws a real start, and removing it needs new code.
- `/api/agent/propose`'s own JSON (`ok`, `queued`, `says`) is unchanged for `cli.py`; the tool road reshapes it.

## Lost with the summary (each was fed only by end_turn)

The agent naming a task titled by his whole sentence; chat corrections feeding learning (`byrecipient.note_instruction` has no writer now); a
"waiting on them" wait ending when the agent read their answer; Mark done lit by `nothing_left`; a PR left open said at the turn's end.

## Questions for the owner

1. **A second call behind a card you dismissed is answered "not done" and raises nothing** (Claude Code cancels the siblings of a rejected
   call; this is what stops the issue that claimed branches a dismissed push never made). The brief said "decided on its own". Keep?
2. **A press that went, on a card whose call is gone, wakes the agent once - even for a plain Send.** That is design point 5 as written; it
   undoes your 11-22 / 11-25 "only wake where there are next steps" for that one case. Intended?
3. A post handed to the browser whose Post ran but was not seen on the site settles done when the agent's turn ends normally. Or stay "not yet seen"?
4. A wait gone late now lights nothing and wakes nobody. Should the row light Chase again?
5. Your line typed while a card's call waits is that call's not-done answer and the same turn carries on. Right, or its own turn?

## Tests

- `tests/test_core_simple_spec.py`: 87 / 87 serially on all four roads (two of its lines changed: its folder's name read as a word of the
  brief; a check-back's hour).
- Targeted set after the last merge (spec, tests/contract, audit and core scenarios, cards, bulk, toolbox, ACP coding): 2,160 passed, 0 failed.
- Website: 2,142 passed, 0 failed; bundle rebuilt.
- Full suite on the final tip, 4 workers: 17,846 passed, 15 failed, 91 skipped. Fourteen of the 15 pass when their files are run alone
  (`test_shell_gate` 10, `test_presspolicy` 1, `test_processing_membership` 2, `test_completion_freshness` 1: they share state across
  workers, and failed the same way on the base's parallel run); the one left is the base-red test below. The base's own run: 111 failed.
- Known red, also red on `origin/merge-1209`: `tests/test_origin_doors.py::test_a_second_stranger_s_trust_remembers_them_not_the_opener_he_took_back`.
- Not run here: the browser walks and recordings (`website/browser/`), and no live CLI or model: OpenCode's `experimental.mcp_timeout` key is unverified.
