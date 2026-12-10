# fix-starts: a mail that lands on a task starts its agent; one fact of trust

Branch `fix-starts` off `origin/walk-1210`, 2026-12-10. Two findings of the walk reproduced as failing tests and fixed at one source
each; two traced and found right at the source. Package net: 3 files, +32 / -69 = **-37**. Nothing added to what an agent is told.

## (a), (c) New work on an existing task started nobody and said nothing

**Root.** `ingest._carry_on` (`ingest.py:2526`, before) sent a mail that was new work down one of two first-start roads, by the
task's kind. A reply's task went to `agent_on_reply` (`:2678`), which returned False, silently, unless the verdict named an agent's
kind (`general` / `coding`). Every other row went to `first_agent` (`:2583`), which read `task` as the assistant's but still returned
None for a verdict with any other kind or none. So new work triage read as `task` with kind `task`, `reply` or nothing, on a task
whose reply he had sent: closed, it logged "reopened - new work on its thread" and "thread -> TQ-n and reopened", then nothing; open,
it joined and nothing. On an agent's row never worked it said "No agent started: no conversation to carry on" and stopped there.
A matrix of 3 rows x closed/open x 8 verdicts through the real `ingest_message` showed 12 silent cells and 6 said-and-stopped.

**Fix - one rule.** New work on a task no agent has worked starts one (`ingest.first_agent`): the kind is the verdict's where it
names an agent, else the task's own, else the assistant's; it starts as a fresh task's does (`auto_start_ok`; a full house queues
it in `_auto_general`), and a start that may not happen says why in one line (`not_started`). `agent_on_reply` is deleted, with its
branch in `_carry_on`; `reply_to_agent` calls the one road. A reply's task stays a reply owed (`REPLY_TAG`), read from stored facts:
its kind, or a reply still waiting on it. Gone with it: the `auto_code_held` audit row that road wrote (nothing read it) and the
`reply_to_agent` audit action (now `first_agent`).

**Tests.** `tests/test_carry_on.py::test_new_work_on_a_task_no_agent_worked_starts_one_whatever_kind_triage_named` (24 shapes; 14
failed on the old code) and `::test_new_work_that_may_not_start_an_agent_by_itself_says_why_in_one_line`.

**Not reproduced.** "No row on the rail" for the three open tasks: not traced here - the rail's read is `fix-rail`'s, and whether
a started agent brings the row back was not checked. A mail under a card that waits still wakes nobody (locked rule 3) and is heard when the card is settled.

## (b) A re-sent mail filed onto a closed task

Right at the source: `land_on` (`ingest.py:1783`) files it (`kept`), the task stays `done`, and `taskstate.state` reads `closed`
with nothing owed. If the rail drew it as open work, that is the rail's read of a filed line, in `fix-rail`'s area. No change.

## (d) "You trusted the sender", and read_message refused

**Root.** Two readings of what is kept from an agent. The page, the hold and every hand-over read the task's one stored judgement
(`origin.withheld`, `origin.py:451`). `agenttools.unvouched` (`agenttools.py:2337`) judged the named line again by itself
(`senders.since` + `origin.of_message`). They part on a line the hold never names: a report of Taskuary's own on the task reads
`stranger` to `of_message`, so it was handed to the agent in its turn and refused when it asked for it, with no Trust lit.
**Fix.** `unvouched` is `mailsearch.message_id(id) in origin.withheld(store, tid)`: +2 / -6, its four callers in `server.py` unchanged.
This is five lines inside `fix-cards`' file (`agenttools.py`), nowhere near the card tools; it will merge cleanly or trivially.
**Test.** `tests/test_trust_buttons.py::test_what_his_trust_opened_the_read_tool_reads__one_fact_of_what_is_kept_from_the_agent`.
**Agreed already, so not this bug:** after his Trust, a forwarded chain or a mail failing sender checks lights a new hold under the
old "You trusted the sender" line - the page and the read tool both hold it. **Left, for a decision:** a notice kept quiet
(`origin.quiet`) is refused with "The owner's Trust by that name on the task opens it", and no Trust is offered for a notice
(`senders.can_hold`). The sentence is pinned by `tests/contract`, so it was not touched.

## Tests run
- Related (carry-on, reply, auto-start, lifecycle, freshness, kept-under-a-card, core) + `tests/contract` + the lock: 1,358 passed.
- Trust, origin, toolbox, redact, cold rail + `tests/contract`: 1,495 passed, 1 failed - the test already red on the base
  (`test_origin_doors.py::test_a_second_stranger_s_trust_remembers_them_not_the_opener_he_took_back`, named in core-acp.md).
- `tests/test_core_simple_spec.py`: still running when this was written (slow here); its result is in the commit that follows this one.
- Not run: the full suite, the browser walks, any live CLI or model. The walked home itself was not available here, so each
  finding is its shape with invented people, not his six tasks.
