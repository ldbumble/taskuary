# gap-core: what nobody owned (2026-12-10)

Base `origin/card-row` ccc30883d. Brief: plan-check's "Exact changes" 1, 2, 4-partial. Ten commits, four agents on disjoint files.

## Fixed
1. **Gap 4, one writer.** `store.add_review` is insert + `chatlog.raise_card` + poke in one `one_write`: pending at the foot (`_at_foot`), or kept as a `queued` row no read draws. The write that settles a card promotes the oldest kept one (`settle_rows` -> `_promote`); the worker only promotes as a fallback. New invariant **I9 no orphan** in `tests/test_card_invariants.py`, read before the worker is waited for, plus a worker-dead test.
   **F1**: `_soon_loop` catches, logs with the task id and re-queues at the back (3 tries, then an error line); the worker runs the unwrapped pass, so `_safe` no longer swallows a card write there.
2. **F2.** `card.on_row` / `card.waiting_row` / `taskstate.his_press` read `cardrow.waiting`; header, rail (`funnel.one_state`) and phone (`remote_assistant.run_state`) go through them. One stated exception: a reply owed with no words has no card and no row.
3. **F3.** `_job` and `catch_up` no longer wrap the pass in `one_write`; `_advance` takes one short transaction per card it settles.
4. **The third press road.** A press answers in its own response with `view`, `row` and `rev` (`server._card_now`). A decide sent with `Prefer: respond-async` answers once its stored claim reads `pressed` (`working: true` + the row); the result is the review/card row, pushed and served - nothing in memory. A cut act reuses `verdicts.cut_acts`.
5. **`decide_review` sites.** 15 of 17 go through `verdicts.settle` (decide, release the token waiter with why, row `answered`, wake nobody - one write). Left direct, both his own press: `proposals.via_browser`, `proposals.by_line`.
6. **The side model in the press.** A press on a reply the thread moved under calls no model: nothing is sent, it answers `stale` with `latest` (the stored message) and pins the card to the thread as now shown, so his next press sends his words.

## Deleted
`pressroad.py`, the 202 answer, `_late`, `GET /api/presses`, `live.PRESS`, `pressRoad.js` + test, `press.js` `unknown`, `approvalInterrupt.js` + test and its dialog; `taskstate.waits_press`, `store._waiting_on_owner` and its alias; the two whole-pass `one_write` wrappers; `_advance`'s inline first placement; duplicate settle loops in `concierge.close_task`, `reshape.merge_tasks`, `channels.close_upstream_ended`.

## Net lines (vs card-row)
Source (`taskuary/` without the built page, `website/src`): **+328 -499, net -171**. Tests: +323 -333.

## Timings (a worker pass stalled 2 s inside `cardqueue.state`)
| read during the stall | before | after |
|---|---|---|
| GET /conversation, another task | 2010 ms | 7-8 ms |
| GET /conversation, same task, polled with `rev` | - | 7 ms |
| POST /api/walk/next | 11 ms | 10 ms |
| GET /conversation, same task, FIRST read | ~2000 ms | ~2000 ms (`written`, cap 3 s - see Left) |
Press: the held-card test (press, `working`, second press, release, settle, reads) runs in 0.14 s. No live Send was timed.

## Tests (integrated tree)
`test_card_invariants.py` **63 of 63** (60 seeds, I3 and I9 on every one); `tests/contract` + lock + chatlog + one_status + verdicts_settle + approve_carries_on + taskstate + bulk_card 1390 passed; `test_core_simple_spec` + line_road + review_delivery_api + kept_under_a_card 122 passed; website 2149 of 2149 (before the last rebuild's source was final: no `src` change since). The full suite was not run here - CI's is the check.
**Red:** `tests/processing/test_presses_count_statements.py` send 204 (limit 197) and approve 107 (limit 86). Both were over on the base (197, 98); the row in the answer added about 8.

## Contract internals changed (LOCK rehashed once)
`test_his_edit_is_what_goes_contract.py::test_a_draft_refreshed_under_his_send_...`: name and rule words untouched; the assertion on `interrupt.yours/refreshed` now reads "what arrived is in `latest`, no draft in the answer", and the unedited branch asserts the draft unchanged. This follows from removing the redraft; it needs the owner's eye.

## Left
- Only the card decide answers early; Continue, walk Next/Back and start hold their request again (as before 2026-12-09). The page still draws from `view` and its re-read, not from `row`/`rev`; `onSent` does not fire for a send answered `working`.
- `_advance` still places a row that belongs to another card's unit (a held step, a later command of a shell turn, a close-out beside a reply), the head only `cardqueue.state` can decide, and the landing question. So I9 is per unit, and `written`/`_unput`/`_WANT` stay: a first open during that task's own slow pass can wait up to 3 s.
- Promotion is by raise order, not `cardqueue.state`'s; no seed disagreed. `cardrow.holding` can be true for a kept card a call waits behind.
- Review `Status` still answers "a card waits" in: `store.waiting_reviews` (the all-task lists), `card.waiting` via `cardqueue.state` (`card.front`, `agenttools.front`, `turnend.py:43`), `pagestep.front`.
- Raw `UPDATE review SET Status='superseded'` in `store.update_task` bypasses `decide_review`; untraced direct calls in `pagestep`, `bulkcard`, `responder`, `shellgate`, `browsergate`, `selfclose`, `wrapup`, `agenttools`. `verdicts._decide` (phone) keeps its own stale answer. `responder.draft_for_review` / `draft_for_message` have no product caller, about 30 tests call them.
- `store.add_message` (his answer outside the app) does not settle the row in its own write.
- No on-screen recording was made.
