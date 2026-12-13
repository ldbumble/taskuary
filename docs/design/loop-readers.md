# Readers never infer | loop-readers, 2026-12-13

Design rule 2 of [browser-agent-gaps.md](browser-agent-gaps.md#the-one-design-name-it-when-it-happens): **a reader never infers a state from
absence or a default.** Four items on branch `loop-readers`. Each has a test that fails on `origin/master` (`4d0955a`) and passes here.
Targeted suites ran with `TASKUARY_HOME` in a temp dir before each push: `tests/contract`, `tests/test_contract_lock.py`, every test file the
item touches, all 60 card-invariant seeds and the website's `npm test`.

## (2) How a turn ended comes from its own row

`taskstate.turn_outcome` read only the last `ASSISTANT_TYPE` comment. A coding turn files none, so a failed coding turn fell back to "agent
finished" while its chat row said `failed`, with Try again under it.

- **Fix.** It now reads the newest *ended* turn row on every road: `done` gives `agentdone`, `failed` or `stopped` gives `stopped`.
  - A live row says nothing yet.
  - An empty `done` row left by a start that never happened (`turnend.unstart`) is not a turn.
  - The last-answer reading stays only for tasks whose turns predate the row.
- **Header and rail.** `_held` and `TaskState.key` now treat `stopped` like `agentdone`. A question or card that waits over a stopped turn still
  reads blocked and needs him.
- **Test.** `tests/test_taskstate.py::StateTests::test_how_its_newest_turn_ended_is_read_off_that_turn_never_off_a_missing_answer` covers:
  - failed, stopped and completed coding turns;
  - a successful retry after a failure, and a failure after a finish;
  - an empty start row after a failure;
  - a failed chat turn over an earlier answer;
  - a pending question over a failure, on a chat task and on a coding task.

  On master it fails at its first assertion: `('agentdone', 'agentdone') != ('stopped', 'stopped')`.
- **Deleted.** Nothing. The comment reading is kept for legacy data, as the brief asked.

## (8a) A stopped run or a failed start is not "needs you"

`lanes.json` left `on_you` true by default for `stopped` and `start_failed`. Locked rule 6 says needs-him only while a card, a question or a
sign-in waits.

- **Fix.** Both keys are now `"on_you": false`. A waiting card or question over a stopped run still reads blocked, through (2)'s `_held`.
  Try again and Start stay lit.
- **Website.** `website/test/lanesRegistry.test.mjs` pinned `stopped` as waiting on him. It now pins `yours` for that check, and `stopped` as
  waiting on nobody. The UI was rebuilt.
- **Test.** `tests/test_taskstate.py::StateTests::test_a_stopped_run_or_a_failed_start_needs_him_only_while_a_card_of_his_waits` checks both
  keys, with no card and then with a real waiting card. On master: `('stopped', True, None) != ('stopped', False, None)`.
- **Seed 31.** `test_card_invariants.py` seed 31 (I3) passes, and so do all 60 seeds.
- **Deleted.** Nothing.

## (8b) The queued start: its own row, said once, a clock that stops

**The row.** `general.retry_turn`, `follow_up` → `blackboard.record_failure` → `turnend.unstart` wrote the failure as a separate comment
while the turn row read `starting`. Unstart then closed the row empty and the chat dropped it: a bubble that came and went.

- `record_failure` now fails the attempt's own `starting` row and files its line on that row, the way the chat road does (`chatlog.failed`,
  then the line as the answer).
- "Own row" means `turnend.own_row`: the row this start stands behind, never a turn it waits behind.
- A start that failed before any row of its own draws no turn. It is said once, by the queue's line.

**The clock.** `general.queue_retry` clamped its count at the last `RETRY_WAITS` slot and retried every ten minutes forever. It said "trying
again at ..." on every try, as a chat line and, on the coding road, as a comment.

- It now says that once. Later tries return `''`, so the chat road draws no new line (`drawn=False`) and `terminal.start_on_task` adds no
  comment.
- After the last wait, the row keeps `State='retrying'`, as the locked sandbox contract pins, with `NextAt=NO_CLOCK`. The drain never reaches
  it and `blackboard.schedule_due` arms nothing for it.
- Try again stays lit. `setup_ready` still makes the row due at once.

**Tests** (`tests/test_failed_agent_is_a_failure.py`):
- `test_a_queued_start_that_fails_fails_its_own_row_where_it_stands`. On master the served read holds no turn: `not enough values to unpack`.
- `test_a_start_waiting_on_setup_is_said_once_and_its_clock_stops_after_the_last_wait`. On master every try returns a new "trying again at"
  line.

`tests/test_road_conformance.py`'s `failed_as_it_started` shape pinned the old row (`done`, the dropped bubble). It now expects `failed`.

**Deleted.** The repeated notice on both roads.

## (9) Posting, then Posted only once the site shows it

This was done under the owner's written OK (2026-12-13). Locked rule 2's sentence in `CLAUDE.md` changed, along with the one contract test
that pinned the old settlement (`tests/contract/test_agent_job_contract.py::test_his_one_press_on_a_post_card_is_his_yes_for_the_sites_post_of_exactly_his_words`).
`tests/contract/LOCK` was regenerated with `python tests/test_contract_lock.py`; exactly two hashes moved, that file and the locked section.

**What was wrong.**
- `cardqueue.unfinished` called `went_up` with its default `seen=True` on a normal turn end, so a post read Posted with no proof.
- A stopped run superseded the post with `ActRetry=1`: a Try again that could post it twice.
- A card whose Post had already run still covered a second Post of the same words (`browsergate._card_out`).
- A restart after the Post was pressed handed it back as a post to put up (`sitepost.sweep`).

**What happens now.**
- **A new post state, `not_seen`.** Its Post ran, the turn that had it ended, and the site never showed it. Either turn ending (stopped or
  not) leaves the post `not_seen`. Nothing settles it posted and nothing retries it.
- **Check.** `POST /api/reviews/{id}/check`, through `cardqueue.check`, moves the post back to `unconfirmed` and tells its agent the press as a
  fact (`CHECK_PRESS`). It covers no second Post. A second Check does nothing.
- **Posted only on evidence.** `browsergate.confirmed` runs after each browser call with no trouble. It reads the page with `sitepost.shown`
  and looks for a post on that card's site carrying exactly the approved words, with its own permalink.
  - It never takes the page's own address as the link, a page whose box still holds the words, or a sign-in page.
  - `went_up` keeps the link, the review id and `approved`, a print of the approved words, title and picture.
- **Restart.** `sitepost.sweep` keeps a post whose Post was pressed (`sent`) as `unconfirmed`. A post a restart caught `unconfirmed` becomes
  `not_seen`.
- **On the card.**
  - The pressed button reads **Posting…** while the post is `posting` or `unconfirmed`.
  - It reads **Posted** once seen.
  - It reads **Not confirmed** where the result stands, with one press, **Check**, on `not_seen`.
  - `card.lines` says "is posting - not yet seen on the site", never "is posted - the agent is checking it went".

**Tests.**

| Test | What it covers | On master |
|---|---|---|
| The contract test above | Turn end → not confirmed with no Try again; a stopped run → still not confirmed; Check told once, then a second Post of the same words is denied, then a second Check does nothing; the site shows it → posted with link, review id and revision | Fails at `'the X post is posted - …'` |
| `tests/test_browser_gate.py::test_a_post_whose_post_ran_is_never_posted_by_its_turns_end_and_never_posted_again_by_a_stopped_run` | Replaces the old "done when its agent's turn ends" test; both turn endings | — |
| `tests/test_action_cards.py::…::test_a_restart_after_its_post_was_pressed_is_never_leave_to_post_it_again` | The restart path | Fails: the post is handed back as one to put up |
| `website/test/ticketCard.test.mjs` "a post through the browser reads Posting… …" | Posting…, Not confirmed with Check, never Posted | Fails |

I also checked that the second-Post denial fails with the `_card_out` guard removed.

**Deleted.**
- The turn-end `went_up(..., seen=True)` call.
- The superseded-with-`ActRetry` road for a post whose Post ran.
- "posted - the agent is checking it went".

## Not done, and why

- **No recorded walk.** The `recorder.mjs` before/after recording of the card's Posting… → Not confirmed frames was not made in this run;
  only the render and contract tests cover it.
- **The account is not checked separately.** The approved account is matched only through the card's site, read from the page's host.
  A page shows no stable account id to compare against.
- **Two flaky tests.** `test_core_simple_spec[coding]` (press race, item 1) and one `test_cards_stay_contract` test failed once under an
  8-way parallel run. Both pass alone, here and on master. They belong to the delivery road, not this branch.
