# Why the chat keeps breaking, and the one design that ends it

Read at origin/master 1efe03f1b. Paths are under `taskuary/` and `website/src/`.

## 1. Why it keeps breaking: it is structural

The chat has a table that claims to be the one log (`chatlog`), but **the thing that happens is never the thing that writes it**. A card is raised by writing a `review` row; the chat's card row is written later by a background reconciler that guesses where it belongs. `store.py:6210-6212` says so in its own words ("put by the log's own worker ... advance_soon"), and `chatlog.py:1518-1635` (`_advance`) is 120 lines of projection from `review` + `cardqueue.state` into the log, with a dozen branches that skip or re-place a card. The agent's steps come from a second, unsynchronised stream: the CLI's JSONL re-read by list position (`chatlog.py:434-446`) or ACP updates (`chatlog.py:945`). The header comes from a third reading: `taskstate.py:476-501` reads `review` and in-memory sessions, and `chatlog.py:1825-1850` (`_at_work`) mixes seven facts. So three truths race on every card.

"A card waits" is decided in at least six places that can disagree: `chatlog.py:283` (log joined to review), `chatlog.py:540` (log State only), `turnend.py:281` (turn row `needs_him`), `cardqueue.state`, `presswait` (memory), and the client's `heldAt` (`chatStream.js:53`). Each past symptom was patched with a read-time filter (kept rows, `over`, `moved_past`, `_unraised`, `_drawn`) or a client inference (`withCards` `chatStream.js:39`, `patchSteps` :251). The code even ships a drift detector, `chatlog.missing` (:2002), whose message is literally "the card that waits on him ... is drawn nowhere". `chatlog.py` has had **295 commits since 11-19**, `cardqueue.py` 123, `chatStream.js` 97. That is the circle.

**Today's example, traced.** `propose` -> `store.add_review`: the review is pending, so the header says "waiting for your input" (from `review`). The card row is owed to the worker, which did not put it; `chatlog.py:1920-1924` documents this exact shape from the 12-08 walk and papers over it with a wait. The turn is no longer "running", so the client draws the still-open propose step as "It never finished" (`chatStream.js:26`); it only spares a step when a pending card sits among that turn's steps. Not established without his DB: which `_advance` branch skipped the card, and the mid-word cut. For the cut, the suspects are the two delivery paths (push `chatlog.py:1261` and poll) gated by different "card waits" tests, plus memo-before-write (`chatlog.py:444`, `:1046`): a step dropped at `chatlog.py:274` (`return 0`) is remembered as written and never retried.

## 2. The one design: the transcript is the terminal

A CLI terminal is correct for free because one writer prints in order and blocks at the prompt. Do exactly that.

**Single source of truth:** the existing `chatlog` table, append-only, plus one column `chatlog_task.State`. No schema rewrite.
```
row  = {Id (place, for good), TaskId, Key UNIQUE, Kind, Body, State, Rev}
Kind = line | arrival | said | call | card | note | turn_end
card = Body{what, shown words, his edit, token, review, after_press, result}
       State waiting -> running -> sent|failed|dismissed|passed   (only State, edit, result ever change)
UNIQUE INDEX one_waiting ON chatlog(TaskId) WHERE Kind='card' AND State='waiting'   -- store.py:814 dropped this; put it back
```
**What writes it:** only the event's own source, synchronously, in the transaction of the event. Five functions remain:

1. `log.append(tid, kind, key, body)` / `log.patch(key, ...)`: the only writers. Each recomputes `State` in the same transaction from the foot: waiting card or question = needs-him; open turn = working; else done.
2. `log.raise_card(tid, sid, card)`, called inside the tool server's propose/ask handler, the PreToolUse hook and the ACP permission handler. It (a) drains that session's stream to now, (b) if a card already waits, blocks here at its own call (this is `agenttools.in_line`, kept), (c) appends the card at the foot and holds the call on its token. The card stands where it was raised because it is written when it is raised. No placement code.
3. `log.feed(tid, sid, event)`: one stream writer per session with a durable cursor (the event's own id or byte offset, never a list index). While the foot is a waiting card it does not advance: nothing can be written under a waiting card, by construction. The stream's echo of Taskuary's own tool calls is dropped; the tool server already wrote that row. `show` does this today (`chatlog.py:243`); make it the rule. A hook or ACP call that carries the CLI's tool-call id upserts the same `Key`. At turn end it closes every open call in the same write, so the client never infers "never finished".
4. `log.press(tid, key, rev, edit, yes)`: one transaction. It refuses unless State is waiting and Rev matches, sets running, runs the act exactly as shown, writes the result on the row, releases the token so the held call returns the answer, then appends the next queued non-agent card if any. No waiter (restart, agent gone): it still executes, then wakes the agent once. `log.line()` appends his line and in the same transaction sets a waiting card `passed` and answers its call "set aside".
5. `log.read(tid, since_rev)`: `SELECT ... ORDER BY Id`. No filter, no catch-up, no cache. The page, the header, the rail and the phone all read this plus `State`.

**Client:** `Chat({rows, state})` maps rows in Id order to `Line | Said | Call | Card (Artifact.jsx) | Note`. Push sends row upserts; a poll sends rows since rev. Detail level is a fold over `call` rows, presentation only. Nothing else decides anything.

**Restart:** rows are on disk; a waiting card is still waiting with its token. The stream writer resumes from its cursor. A turn with no live process gets `turn_end{stopped}` appended at startup. His press on a card with no waiter follows rule 3 (execute, wake once); the same call retried re-attaches by token (already in `presswait.new`).

**Delete:**
- `chatlog.py`: `advance/_advance/advance_soon/_soon_loop/_job/rest/written/_unput/settled`, `catch_up/reconcile/logged/steps_of`, `waits_from/_above` and the kept/`over` branches of `_read`, `moved_past`, `_unraised/_calls_short/_card_waits`, `_at_work/_halted/_owed/_moment`, `_BUILT`, `missing`, `_foot_of/_turn_of/_own_turn/_turn_at`.
- `cardqueue.py`: `state/keep_queued/fresh` projections (keep `in_line`).
- `turnend.py`: `raising/hold/release/unowned`.
- `taskstate.py`: `owes_him/at_work/working` for chat state.
- `conversation.py` placement remnants; tables `shown`, `kept`.
- Client: `chatStream.js` `withCards/heldAt/ended/patchSteps/grown/withMine/paintable/newerList/cardWaits/askTurn/askedFirst`; `cardNodes.js`; `chatRows.js`; `taskLifecycle.agentPhase/pageState`.

## 3. What could break, and the proof

Risks:
- A CLI that flushes its log late: a sentence said before the call lands under the settled card. It is never lost and never under a waiting one.
- Parallel tool calls: the second blocks in `raise_card`.
- Roads that cannot block (Codex exec echo): the cursor hold covers them.
- Cards no call raised (a mail reply, a routine step): they queue as pending reviews without a row and are appended by `press`/`raise_card`, never by a timer.
- Old tasks: one migration marks stale open turns ended.

**One invariant test, a state machine, not examples.** Generate random interleavings through the real functions on a scratch store. The alphabet is: stream events (chunked words; call start and end; late, duplicated and out-of-order echoes), propose / ask / hook-held call, a non-agent card, his press (approve, edit, dismiss, twice, stale rev, act fails), his line, an arrival, turn end, kill-and-restart. After **every** step assert:

- **I1 append-only:** the previous read's `(Id, Key)` list is a prefix of this one.
- **I2 one prompt:** at most one waiting card, and it is the last row.
- **I3 header = chat:** `State == needs-him` if and only if the last row is a waiting card or question present in `read()`. This is today's bug.
- **I4 hold = card:** every live held call has exactly one waiting card with its token; every waiting card is pressable.
- **I5 no orphan call:** a call is open only under an open turn or as the waiting card.
- **I6 words whole:** each `said` row equals the concatenation of the chunks fed.
- **I7 once, as shown:** each card executes at most once, with exactly the row's words and his edit.
- **I8 restart-equal:** kill at any step, reload, replay from the cursor: same rows as the uninterrupted run.

Client: `Chat` is a pure function of `(rows, state)`. One test renders every generated transcript and asserts DOM order equals Id order and exactly one lit button if and only if needs-him. `tests/contract/` must pass untouched; if one cannot, stop and ask him.

## 4. Size and order

Estimate, not measured: **about +700 lines** (writer and cursor 250, raise/press 150, client 150, test 150) and **about -4,000** (chatlog.py about -1,300 of 2,207; cardqueue -400; turnend -100; taskstate -150; conversation -500; client -900; tests of deleted reconcilers).

Each step is a small commit, and the invariant test gates each one:

0. Land the state-machine test against today's code, in `tests/` and not in contract. Expect I3, I4 and I5 red: that is the bug, pinned.
1. **The card row is written in the raise transaction and settled in the press transaction; delete the worker.** This alone fixes today's example (I3, I4).
2. `State` column written in the same transaction; the header, rail and phone read it; delete `_at_work` and the `taskstate` readers.
3. Stream writer with cursor, drain-before-raise, hold-while-waiting, close-calls-at-turn-end, drop own-tool echoes; delete the read-time filters (I2, I5, I6, I8).
4. Client draws rows; delete the derivations; record both walks before and after.
5. Delete the `cardqueue` projections, `conversation.py` remnants and the `shown`/`kept` tables; restore `one_waiting`.

Steps 1 and 2 are the weeks-old pain. Do not start 3 until they are live in his build on a copy of his home.
