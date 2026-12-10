# Card core verdict: is the agent / card / approval interface broken at the core? (2026-12-10)

Read only, no product code. Base `origin/master` at `1efe03f`. Line numbers are that commit's. Read by hand: `presswait.py`, `turnend.py`,
`chatlog.py` (put / step / read / serve), `agenttools.py:707-790`, `general.py:1034-1075, 3483-3556`, `taskstate.py:476-501`,
`chatStream.js`, `GeneralWorkspace.jsx:425-470`, `TaskPage.jsx:2318-2347`, `cardNodes.js`. Not traced: the walled-shell push that read done
and never landed (no time; nothing below explains it), and which exact client gate dropped the card today (three candidates, row B1).

## 1. Where "this call waits on his press / was answered" lives

| # | fact | where | written by | read by |
|---|---|---|---|---|
| 1 | review `Status` pending / approved / ... | `review` table | `store.add_review`, the press | header + rail (`taskstate.owes_him` :476-481 via `card.waiting`), `chatlog._card_waits` :283, `agenttools.front` :762 |
| 2 | chat card row `State`, `Body.after`, `At` | `chatlog` Kind `card` | `chatlog.put` :75-91, the worker (`advance_soon`) | chat (`chatlog._read` :467, `waits_from` :540), the page |
| 3 | step row of the call, `State` in_progress | `chatlog` Kind `step` | `chatlog.step` :230, from the road's own trace | chat; the page's `heldAt` / `ended` |
| 4 | turn row `State` needs_him + `Body.waits_on` | `chatlog` Kind `turn` | `turnend.hold` / `release` :281-299, called only from `presswait._on_` :58-70 | `turnend.at` / `held`, `chatlog._serve` :1947, `general.rests` :3529 |
| 5 | `_W` token -> Event, answer, live, n | memory, `presswait.py:16` | `new` / `wait` / `release` | the hook, the ACP gate, the API loop |
| 6 | `_CARD` token -> (store, task) | memory, `:39` | `card()` | `_passed`, `_rid` (a `LIKE '%token%'` on `review.DraftText`, :48, :77) |
| 7 | `_ON` (store, task) -> cards waited at | memory, `:57` | `_on_` | `on()` -> `agenttools.turn` :787 |
| 8 | `_HELD` review id -> the calls' `gone()` | memory, `:157` | `hold` :217-245 | `holding` :193 -> the press (`verdicts.py:767, 811`, `shellgate.py:1311`, `proposals.py:260, 421`, `bulkcard.py:204`) |
| 9 | `_RAISING` + `Holds.over` | memory, `:167-182` | `raised`, `let_go` | `answers` :197 -> the press (`verdicts.py:741`, `bulkcard.py:99`) |
| 10 | `_ANSWERED` tokens | memory, `:138` | `release` | `answered` |
| 11 | `general._WOKEN`, `_STARTING` | memory, `general.py:1034, 1038` | `follow_up` :1049 | the press with no call waiting |
| 12 | `agenttools._LINES`, `_IN_LINE` | memory, `agenttools.py:776-777` | `in_line` | a second call's wait |
| 13 | session `busy`, `waiting` | memory, the live session | the road | `chatlog._at_work` :1833-1835, `general.waits` :3516 |
| 14 | "held" / "raised" / "It never finished." | the page, `chatStream.js:26, 52-58` | derived each draw: is a pending card among this turn's steps? | the step row's words |
| 15 | is this card drawn at all | four deciders: `chatlog._drawn` :337, `conversation.unwritten` :620, `TaskPage.jsx:2344-2346` (`isOpen`, `replyCardShown`, `inTurns`), `GeneralWorkspace.jsx:428` (`marks`) | each on its own read | the chat |

Surfaces: **header / rail** = 1 + (4 through 5, 8: `general.needs_him` :3483 -> `presswait.task_held` :247 needs a live waiter in memory
AND the turn row). **Chat** = 2, 3, 4, 13, then 14 and 15 on the page. **The held call** = 5, 8, 12. **The press** = 8, 9, 11.
**Restart** = memory gone; rows 1-2 stay, row 4 stays `needs_him` with nobody behind it, `funnel.py:1004` and `verdicts.told` :798 patch it.

## 2. Verdict

**The design is right; the state model under it is broken at the core.** The waiter itself (a thread on an Event) is sound and must stay.
What is broken: nothing stored says "call X is held at card Y". The call (row 3), its card (row 2), its review (row 1) and its turn (row 4)
are four rows joined only by clocks and by memory. Three proofs in code, not hypothesis:

- **The card is tied to its call by time.** `chatlog._after` :112-120 picks "the newest step logged before the review's stamp", and the
  stamp is a whole second (`_before` :1708: `step_at < ep(raised) + 1`). `_unraised` :308, `_calls_short` :299 and `_above` :549 exist only
  to repair that guess by counting cards against calls. Today's row (card `At` one second before its step) is this guess, visible.
- **The press asks memory, not the store, whether a call waits** (rows 8, 9). The five patches of the day each closed one moment in which
  `_HELD` / `_RAISING` / `Holds.over` / `_WOKEN` disagreed. A sixth moment exists by construction: any thread switch between two of them.
- **The page decides again.** A step is "held" only if the page finds a pending card in the same turn (row 14); a card is drawn only if
  the page's own rules agree with the server's (row 15). One no anywhere gives exactly the screen he saw.

Against my brief's hypothesis: the header was **right** today, and the stored rows were **consistent** (turn needs_him, waits_on, card
pending, review pending). The hold worked. The lie was in the drawing. So this is not "everything drifts": it is one missing link
(call <-> card) that every reader rebuilds for itself, plus the local bugs in section 4, which are what he saw.

## 3. The minimal correct design

**One stored fact per held call, on the chat's card row** (it exists for every card drawn, the landing question included, so core-strip's
"a column cannot cover a card with no review row" does not apply): `Body.call` = the key of the step that raised it, and `Held` =
`waits` | `answered` | `gone`, with the boot id of the process whose thread waits.

- **Writers (three, all plain code).** The raising call writes `call` + `Held=waits` in the transaction that files the card: it knows both
  (`presswait.RAISED` is already set in `agenttools._in_line` :728). The press writes `answered` in the transaction that settles the
  review. Startup writes `gone` on every `waits` row of an older boot.
- **Readers.** The press: "is my answer a call's?" = `Held == waits` and this boot, read off the card row it already loads to settle the
  card (core-strip's "one more statement on a press": fold it into that read; if the locked count test still moves, that is his OK to
  give, item 4 of core-strip). Header / rail: a pending card row, nothing else. Chat: the card stands after `call`, by key, no clock.
  The page: the server sends each open step as `held` / `raised` and each card as drawn or not; the page derives neither.
- **Order.** `after` = `call`. A card no call raised (mail's reply, a routine) keeps today's foot rule (`_foot_of`).
- **Restart.** `waits` of an old boot reads `gone`: the card stays lit (rule 7), his press executes and wakes the agent once (rule 3);
  "woken once" is `gone -> answered` on the row, which replaces `_WOKEN`.
- **`_HELD` / `_W` stay, as waiters only**: they hold the Event, never the truth. Nothing asks them a question a row can answer.

**Deletes:** `presswait.py` `_ON` / `_on_` / `on` (57-73), `Holds` / `_RAISING` / `raised` / `let_go` / `answers` (162-200), `_ANSWERED` /
`answered` (138-150), `held_keys`, `task_held`, `holds_task` (211-261), `_CARD` / `_rid` / `_passed`'s `LIKE` (39-50, 74-79);
`chatlog.py` `_after`'s clock, `_before`, `_unraised`, `_calls_short`, `_above`, `place_old`, the late-step branch in `step` (249-254);
`general.py` `_WOKEN` (1034, 1056-1073); `turnend.py` `hold` / `release` / `held` and `needs_him` as a turn state (281-309), once the
header reads the card row; `chatStream.js` `heldAt` (52-58) and the `never` branch for a card's call; `GeneralWorkspace.jsx:428` `marks`;
the reply gate in `TaskPage.jsx:2344`. `chatlog._serve` :1929-1949 loses the `busy` / `over` fork for a held turn.

**Locked tests whose internals move while their rule stays** (needs his written OK; `tests/contract/LOCK` rehashed once):

| test file | touches | change |
|---|---|---|
| `test_a_held_call_hears_what_came_of_its_card` | `presswait._HELD` (its `_restart`), `general._WOKEN.clear`, `agenttools.wait_for` | restart = a new boot id; the clear goes |
| `test_a_sql_card_runs_what_it_shows`, `test_connector_writes`, `test_his_edit_is_what_goes`, `test_cards_stay`, `test_agent_job` | `general._WOKEN.clear()` in fixtures | line removed (the fact is in the per-test store) |
| `test_agent_job`, `test_the_agents_loop_runs_the_turn`, `test_his_typed_answer_whole`, `test_cards_stay` | turn row `needs_him` / `waits_on` (21 reads) | read the card row's `Held` - or keep `waits_on` written by the same writer (phase 1) and change nothing |
| `test_a_second_call_waits_at_its_own_call` | `presswait.held_keys` | reads the rows |
| eight files | `presswait.holding(rid)` | name kept, answer from the row |

**Size and risk.** Source about +160 -380 (net about -220); tests about +120 -60, of which contract about 35 lines. Risk **high** for
rules 2, 3 and 7, medium for the page. Two phases keep it safe: (1) write the link and `Held`, make the press and the page read them,
keep the turn row's `waits_on` as a mirror from the same writer - no contract file changes except the `_WOKEN` clears; (2) delete the
mirror and the memory readers. Any red in `tests/contract` stops the phase.

## 4. The local bugs behind today's screen (fix these first, a day, whatever is decided on 3)

| # | bug | where |
|---|---|---|
| B1 | A card the server serves as pending is dropped by the page: `marks` keeps only cards `drawCard` returned a node for, and a reply needs `inTurns` (task not done), `isOpen` (its `view.state`), `replyCardShown` (`HasDraft` / `DraftText` on the served row). Which of the three said no today cannot be read from the stored rows; all three are second opinions | `GeneralWorkspace.jsx:428`, `TaskPage.jsx:2323, 2344-2346`, `sendState.js:68` |
| B2 | With the card gone, its call is no longer "held": the turn is served `waiting` (not live), the step is `in_progress`, so the page prints "It never finished." over a call that is waiting on him | `chatStream.js:26, 52-58, 68`; `chatlog.py:1947-1949` |
| B3 | The card's place is a whole-second clock guess, repaired by counting | `chatlog.py:112-120, 299-316, 1708-1712` |
| B4 | A held turn is drawn `waiting` only if `at_work`, which for a held turn is the session's in-memory `busy` (`general.rests` is false-at-work for `needs_him`); otherwise the read falls to `over=True` and draws the turn done | `chatlog.py:1833-1835, 1934-1935`, `general.py:3529-3533` |
| B5 | A new step reported while a card waits is discarded (`return 0`), not kept, though the comment at :536 says kept: words that reach the log after the card are lost - the likely "cut mid-sentence" (fable-review flagged the same line) | `chatlog.py:260-263` |
| B6 | The press decides "a call waits" from memory in five places | `verdicts.py:741, 811`, `shellgate.py:1311`, `proposals.py:260`, `bulkcard.py:99, 204` |

The shape for the stress round, before any fix: a turn after a pressed card says one line, reads, then raises a reply card; assert the
served list has the card after its call, the step `raised`, the turn `waiting`, and the page draws Send.

## 5. For the owner

Your design is right and the hold itself works: today the agent really was waiting at your reply card, and the header told the truth.
What is broken is underneath. Nothing stored says "this call is waiting at this card", so the press, the header, the chat and the page
each work it out again - from the clock, from memory, from their own rules - and today the page's rules said "no card" while everything
else said "card waiting", which then made the page print "It never finished" over a call that was only waiting for you. The fix is one
written fact on the card (which call raised it; waiting, answered or lost in a restart) that every surface reads and none recomputes, and
it deletes about 380 lines, the five patches among them. Two steps: about a day to fix the page so a waiting card can never be dropped or
called unfinished (no locked rule touched); then two to three days for the one fact, which needs your written OK to change the insides of
about ten locked tests - their rules stay word for word. Not explained by any of this: the push that read done and never landed; that
needs its own trace.
