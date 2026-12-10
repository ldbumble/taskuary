# fix-owed: a reply owed is a fact, a ref finds its task, a held line reads held

Branch `fix-owed` on `origin/walk-1210`, 2026-12-10. Three findings, each a test that failed on the old code. Nothing an agent is told
grew; `tests/contract` and the locked rules are untouched. Package: 7 files, +60 / -45 (**+15**: the search's ref read and a test helper).

## 1. "A reply is owed" was a card with no words
**Root.** `ingest.owe_reply` filed a `draft` review with no text. It stood beside the agent's card unless `_agent_reply` found and filled
it, and its guard `not store.pending_review(tid)` missed an agent's `email` card and a reply to a hidden line, so it was filed after.
**Fix.** `owe_reply` is deleted. A reply owed is the task's own mark (`ingest.REPLY_TAG`, already what every start is told by), set where
triage decided it (arrival, a fresh question on a task, his reclassify). Read by the state (`taskstate.owed`: the mark on a task still
his, `yours` -> "reply owed"), the row's Send to agent (`rulebook`) and Trust's start. `reply_to_agent` takes the message, not a review;
`rulebook.reply_unwritten` is deleted.
**Test.** `test_one_card.py::test_a_reply_owed_is_a_fact_of_the_task...`: owed-then-card, card-then-arrival, an email card, a hidden line.
**Not done: "delete every reader".** The readers of a draft with no words (`conversation.unwritten` and its five callers,
`funnel.owed_no_draft`, the row line in `taskstate._status`) still serve his own "write it myself" box (`server.open_reply` files the same
row) and rows an older build left pending. Deleting them changes what he presses, so it is asked first.
**Changed for him, to check.** (a) A reply owed on a task queued to start reads "waiting to start", and one a new sender started reads
"new sender"; both read "reply owed" before. (b) A task with a reply owed whose stopped agent is carried on is now told the existing
reply-job line too (the mark is set at arrival). (c) The rail has the task's own row, no `review:<id>` row. (d) Old placeholders stay.

## 2. search_tasks could not find a task by its ref
**Root.** `search._tasks` used a typed ref only to rank what the words had already found, and `everything` dropped the asking task's own
row: `TQ-0002,`, `what is TQ-0002 about`, `#2` and a task's own ref answered "Nothing has every word", then his mail.
**Fix.** `search.named(q)`, the refs a query names (TQ-n anywhere, or a number that is all of it): each is fetched and put first, the
asking task kept where asked for by ref; the page's search box gets it too. **Test.** `test_agent_toolbox.py::test_search_tasks_finds_a_task_by_its_ref...`.

## 3. "agent done" over "You have not trusted ... yet"
**Root.** What waits on him (`card.waiting`) listed a Trust only where a stranger started the task (`origin.keeps_him`); the chat draws the
line by `origin.hold`. A stranger's line that joined his own task after its agent ran reached no state reader.
**Fix.** `card.waiting` reads `origin.hold`: the Trust waits once no card of his does (it takes no Send off one, the ruling of 2026-11-19),
so `standing` and `_held` read held, Trust in front. **Test.** `test_stranger_live_fixes.py::test_trust_on_a_closed_task_a_stranger_reopened...`.
**Left, his call.** A task still his with no agent's turn (`yours`) and a joined hold reads "on you", not "new sender": widening it
flipped every test world with an unvouched sender on his task (the phone's walk read "new sender" three times).

## Tests
- Full suite, 3 workers: 17,768 passed, 24 failed. Rerun alone 19 pass (state shared across workers, as core-acp.md found); four are red
  on the base here too (`test_origin_doors`, `test_stages`, `test_agent_history_search`, `test_deps`); one was mine, fixed (`test_verdict_paths`).
- `tests/contract` + the lock: green. `tests/test_core_simple_spec.py`: 87 / 87. Not run: the website, the browser walks, a live CLI or model.
- 31 tests changed: fixtures that fetched the placeholder to write into file the card themselves (`testing.reply_card`); those that
  asserted the placeholder assert the mark; four that mocked `keeps_him` or used an unvouched sender vouch for her.
