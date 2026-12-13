# The task agent and its canvas | Design review, 2026-12-13

**The task agent is the assistant.** Open a task and the request, the work, the decisions and the result are all there. Taskuary's job is
to put the right material and tools in front of the agent, keep the owner's decisions exact, and show the truth. Every change is judged
by [AGENT-DESIGN.md](../AGENT-DESIGN.md) and the [locked interactions](../../CLAUDE.md#the-basic-interactions-locked).

Three passes are merged here: a first pass from a posting replay, a scratch walk and CI (`b03b6ef7e`); an independent review that walked
the current tasks on a frozen copy (`7e7dd4bc5`); and a blank-slate review that checked every claim in the code and traced the press race
with an instrumented run ([browser-agent-gaps-review.md](browser-agent-gaps-review.md)). **Verified** means checked
in the code or reproduced; anything else says what it is.

## The one design: name it when it happens

The agent loop is the harness's own (Codex, Claude, OpenCode, the API road): it runs the turn and calls tools. Taskuary is its tools and its
permission prompt. Between them every fact travels through exactly three doors: **the answer to a call**, **a word into the turn at work**,
or **the start of the next turn**. Every bug below is one fact that either went through two doors (his press heard twice), through none (a
check-back cleared before its start), or through the right door attached to the wrong thing (a reply closing another task's ask, a browser
result settling the oldest card, a turn's outcome read off some other comment).

They share one cause: **Taskuary works out later what a fact belongs to and who must hear it**, by looking around at that later moment - is a
waiter registered yet, is a turn at work, which card is oldest, who was the mail to, what was the last comment. Each look is a race or a guess.

**The design: every fact is written once, at the moment it happens, carrying two things - what it belongs to, and which door it goes
through - in the same write as the change itself. Nothing is matched or inferred afterwards.**

1. **What it belongs to is an id, never a match.** A press carries its review id and revision; a browser result carries the review id it
   was dispatched for; a reply carries the source message it answers; a check-back carries its commitment's key; a turn's outcome is that
   turn's own row; a risk line is that message's stored verdict. A rule that says "the person", "the oldest", "the latest" is deleted.
2. **Its door is decided in that same write, and claimed once.** A card a call holds at is written with `Held=waits` in the write that
   commits it, so his press knows at once: a call waits - its answer, and nothing else; none waits - the one wake. Mail, a check-back, a
   failed start: the turn at work if one is, else the next turn, queued under a stable key that a second delivery cannot claim. A
   consumer claims by key in one write (`... WHERE heard IS NULL`), so a fact is heard exactly once whatever the timing - no clock, no spin,
   no "was it already consumed".
3. **Every surface reads those rows, never a guess.** Header, rail, chat, phone and the agent's next turn all read the same card rows, turn
   row and call rows, so they cannot disagree.

No new store and no second event stream: each fact goes in the row that already holds it (`review`/`cardrow`, the turn's row, `owed`, the
task's check, the call's chat row). **Most fixes delete code** - `_FILING`/`_RAISED`, `_came_of`'s 3 s wait, `owed`'s match by person,
`cardqueue.done`'s oldest-card lookup, `turn_outcome`'s last-comment read, the three `made_line` call sites, the uncapped retry.

**How it stays perfect:** one invariant suite, not a test per bug. A scripted harness drives the real tools and routes with a scheduler that
can pause at every write boundary, and random interleavings - press before or after the waiter, twice, a restart in between, mail arriving
while a card waits, a start that fails, a late browser callback - are checked against three invariants: every fact is heard by the agent
exactly once, through one door; every outside act happens at most once and only from what he pressed; every surface reads the same state.
It extends `tests/test_card_invariants.py`'s seeded runs, and a seed that fails is kept as a fixed case.

| Decision | Its one writer and place | What breaks today |
|---|---|---|
| Is a call held at this card? | the card's chat row and `Held=waits`, **in the write that commits its review** (`store.add_review` already promises "a card and its chat row are one write") | written only when the call's `filing` exits, so a press in between finds no waiter (1) |
| How did the turn end? | the run's own stored result for its latest turn, general and coding alike | `taskstate.turn_outcome` reads only the Assistant's last comment; a failed coding turn reads "finished" (2) |
| Who is still waiting on him? | the request's row in `owed`, closed only by evidence tied to that request | a reply on task A closes the same person's ask on task B (3) |
| When is the next check-back, and did it go? | the task's schedule, from every open commitment; retired only once its turn is accepted | a nearer promise is never scheduled; a failed start loses the check (4) |
| What has this task made? | one line built where every turn's facts are built (`general.prompt_parts` / `events.take`) | told on 3 occasions only (6) |
| What did Taskuary change in the agent's input? | `proposals.queue`, into the card's one fact list, read into every card call's answer by `agenttools.shaped` | the conversions, filled defaults and dropped fields are not said (7) |
| Did the start fail, and is it still retrying? | the turn's `starting` row, failed through `chatlog.failed` on every road; the queue's attempt count | the queued-start road writes a separate comment; retries never stop (8) |
| Does this task need him? | the waiting card / question / hand-off rows | header said needs-you after a failed start with no card waiting (8) |
| Did the post go out? | the attempt's record on its card: posting, then posted only on what the site shows | a normal turn end reads Posted with no proof (9) |
| Did he decline this page step? | the hand-off's own `page_step` review (`Hand`: tab, site, boot, closed) and its settlement | an unheld raise lets the agent act on a step he dismissed (10) |
| Is a tool call still running? | the harness's own call row (`tool_call` / `tool_call_update`) | drawn on every ACP road; the Claude CLI pane's MCP calls write nothing at start (11) |
| How risky is a held arrival? | triage's stored verdict on that message (`danger`), read, never re-asked | the hold line says nothing of the risk (12) |

## Owner decisions (2026-12-13)

1. **A browser post is Posted only once it is seen on the site.** "Press Post should say Posting, then check if it went, then the status
   should be Posted." This changes locked rule 2's settlement ("its turn ending, its run not failed, settles it done") - the locked text,
   `tests/contract` and its LOCK change with it, under this OK.
2. **The Assistant stays as it is, and is not worked on.** Its own bug (the "Opened" receipt and the answer drawn by two roads,
   `AssistantView.jsx`, CI's `scene.covers`) is parked; nothing in the task loop may depend on it.

## Fix order

| # | What goes wrong | Status |
|---|---|---|
| 1 | His press is heard twice: the held call's answer, 3 s late, and a separate wake (every road; the coding road shows it as an extra turn) | **reproduced** 3/3, cause found |
| 2 | A failed coding turn reads "finished" while its chat offers Try again | **verified** |
| 3 | A reply to someone on one task silently clears their other request | **reproduced** |
| 4 | A promise's check-back is lost: a nearer day never scheduled, a failed start drops it | **verified** |
| 5 | A shell post's held call is not answered within 10 s of his no (CI, Windows) | observed, cause not proven |
| 6 | The agent is not told what its task made on an ordinary turn | **verified** |
| 7 | Taskuary changes the agent's input without saying so | **verified** (fixed for converted files only) |
| 8 | A failed start: a separate comment that appears then goes; retries forever, one line each; header says needs-you | **verified** / CI seed 31 |
| 9 | A browser post reads Posted with no proof | owner decision 1 |
| 10 | The agent acts on a page step he dismissed | observed; which raise was unheld not yet found |
| 11 | A long tool call on the Claude CLI pane shows nothing while it runs | **verified** (narrow) |
| 12 | A stranger hold says nothing of the risk | **verified**; being built on branch `hold-risk` |

### 1. His press is heard twice - reproduced, cause found

The agent's `propose` enters `card.raising`, which opens `chatlog.filing`. `store.add_review` commits the review `pending`, but
`chatlog.raise_card` sees filing and only queues the rid (`chatlog.py:1685-1686`): **no chat row, no `Held=waits`**. A press in that window
(the rail, the phone or a test press by review id) opens its own `filing`, and `verdicts._pressed` reads no waiting row (`verdicts.py:820`),
so `told()` wakes the agent (`verdicts.py:901`). The call's `filing` then exits with the shared counter still above zero
(`chatlog.py:1808-1809`), so its held raise is never written; the call finds the card settled, `_came_of` spins 3 s for an event the wake
already took, and answers. Every road hears the press twice; the coding road queues the wake as a next prompt, so its test sees it.

**Fix at the writer:** a card a call holds at gets its row and `Held=waits` in the write that commits its review; `filing` defers only the
*drawing* of a card of many, never the held fact. This deletes the cross-thread `_FILING` counter's power to swallow another thread's raise
and the `_RAISED` bookkeeping. `_came_of` reads the card's settled state it already has instead of waiting on a clock for an event (closes
part of 5). A press reaches only a card that is on his screen: with the row written at commit, a card with no row is not shown and its
press is refused as "not on his screen yet" (locked rule 2: a press executes exactly what was shown). Test: press before the waiter
subscribes, after it, after a restart, twice - one result for a live waiter, zero new turns; one continuation for an approved card whose
call is gone.

### 2. A failed turn reads finished - verified

`taskstate.turn_outcome` (taskstate.py:193) reads the last `ASSISTANT_TYPE` comment; a coding turn writes none, so `TaskState.base` falls
back to `agentdone` while the stored turn says `failed`. Read the run's own result for its latest turn, general and coding alike; an explicit
failure or stop beats inferred completion; the fallback stays only for old sessions with no recorded result. Task list, header and chat
read that one outcome. Test: failed and completed coding turns, a failed turn with a pending question, then a successful retry.

### 3. Owed closes the wrong request - reproduced

`owed.went`, `sent_to` and `_answered` close every earlier ask matching the recipient. Close an ask only with evidence tied to that request:
a reply linked to its source message or thread, the asked action done, or a linked response on another channel. Ambiguous stays open. A
draft, an approval, a failed send or a message only inside Taskuary closes nothing. His Mark done or close resolves the task's asks (and
teaches memory, as Not for me does). Owed is shown only on its task and read by its agent: never a home list, never the rail, no Not owed
button, no read-in of history, never opened by the app's own voices or automated senders.

### 4. Check-backs are lost - verified

`owed._keep` schedules a promise only when the task has no check yet, so "tomorrow" loses to an existing "in seven days"; `checkback.due`
clears the check (checkback.py:74) before it starts the agent (:77), so a failed start loses it. The clock reads the earliest of the agent's
own check and every open promise; a due check is retired only once its turn is accepted (a stable key - task, commitment, time - so a
failed start stays due and a replay after a crash runs once). A check firing does not keep the promise: only evidence closes it (3).

### 5. A held shell post answered late - cause not proven

`test_agent_sends_are_proposals.py::...waits_at_its_card_for_his_press` fails on Windows CI only: the call is not answered within 10 s of
his no, and no turn starts - a different symptom from 1. It passes locally in 0.06 s. Likeliest: the same `_came_of` 3 s spin, plus a
`presswait.moved` poke that fired before `presswait.hold` read its starting count. After 1 lands, run it on Windows with tracing before
changing anything else.

### 6. Tell the agent what its task made, every turn - verified

`general.made_line` is said only on his Try again, a start queued on setup and a cut or failed turn. Build it once where every turn's facts
are built (`general.prompt_parts` / `events.take`), on every road, and delete the three call sites.

### 7. Say what Taskuary changed - verified

The changes happen in `proposals.queue`: a WebM made MP4 (`linkedin.as_mp4`), fields the card does not draw dropped (`proposals.shown_only` -
its `_hidden` list is computed and thrown away), defaults filled from Connections (`connectorcatalog.with_defaults`). Collect them there into
the card's one fact list; `agenttools.shaped`, which every card call's answer passes through, reads them into its answer. That deletes
`came()`'s special drop of `on_card`. A recipient or attachment that cannot be represented stops the proposal with what to fix.

### 8. A failed or waiting start - verified

The chat road fails the `starting` row in place (`chatlog.failed`). The queued-start road (`general.py:277-281`, `blackboard.record_failure`)
adds a separate comment while the row reads `starting`, then `unstart` closes it and serve drops it: it appears, then goes. Fail the row
through `chatlog.failed` on that road too. A start waiting on setup retries with no cap (`general.queue_retry`: the count clamps at the last
10-minute wait) and adds a chat line each try: say it once, stop after the last wait in `RETRY_WAITS` and leave Try again lit. The header
reads needs-you only from a waiting card, question or hand-off row (CI seed 31).

### 9. Posting, then Posted - owner decision 1

| What is known | The card | What the agent may do |
|---|---|---|
| Nothing dispatched, draft intact | Post | continue from the approved words |
| Post pressed, page working | **Posting…** on the pressed button | nothing else on the card |
| New post seen on the site | **Posted**, with its link | record it once; any promise stays its own fact |
| Turn ended, nothing seen | **Not confirmed**, with Check | read the site or account history; no second write, no other road |
| The site refused, nothing went | the reason and Try again | retry only through his press |

Carry the review id and approved revision from his press to the result; after a sign-in or redirect re-read account, destination and
contents, and stop before submitting if they differ. A reload or late callback never submits again; a stopped run is never permission to
post again - the first recovery is a read.

### 10. The page step he dismissed - observed

The fact exists: a hand-off is a `page_step` review whose `Hand` keeps tab, site, boot and closed; his Dismiss settles it and, where the
`hand_over` call is held, is that call's answer. So the agent acted on a declined step only where the call was **not** held - no turn at
work, or a raise through `signin.needs` that `presswait.raised` does not mark. Find which raise was unheld (`signin.needs` vs
`browserview.hand_over`, `browserview.py:1125-1135`) and hold it like every card (locked rule 3). Where the gate then refuses an act on that
tab, its refusal names the dismissed hand-off (`browsergate.owner_tabs`). No second "holder" fact; nothing added to the agent's words.

### 11. A long call on the Claude CLI pane - verified, narrow

Every ACP road draws a step from its first `tool_call` update and says it past 5 s with its elapsed time (`chatStream.js:512`); a call past
its deadline already answers `not_done` with the way on (`agenttools.within`, `late()`). The one gap: a call reaching Taskuary over MCP from
the Claude CLI pane writes nothing at start (`agenttools.rpc` only logs). Feed one `tool_call` `in_progress` update at entry and one
`completed` at its answer through `chatlog.feed`, in `agenttools.reply()`, the wrapper every road's call ends in - no UI change. First check
which road the replay's 120 s web search ran on: on an ACP road it is a drawing bug, not this.

### 12. Say the risk at a hold - verified, being built

Triage stores `danger` for every arrival. The hold line always says what is known, from stored facts, no new model call: what triage flagged
and what it would have the agent do; or that triage checked it and found nothing; or that it was not checked - and the facts that size it
(a first-time sender, a pull request's changed files, a link, an attachment). One function, one line on the header, the rail and the phone.
The flag never grants permission; Trust stays his. Branch `hold-risk`.

## Already built (not gaps)

| First read | What the code does |
|---|---|
| A no on the Codex road ends the turn | `acp.pick` tries the reject kinds that let the turn go on first, by option kind, so OpenCode is covered too. |
| A long step is invisible on every road | drawn from its first update on ACP and trace roads, said past 5 s (only 11 remains). |
| A call past its deadline leaves the agent stuck | `within` + `late()` answer `not_done` with the way on. |
| Who holds the page is not a fact | it is the `page_step` review's `Hand` (only 10 remains). |
| Three post cards instead of one with tabs | locked rule 8: a browser post is always its own card. |
| The care scores | counted every unanswered message as a miss; most needed no reply. A miss is only someone still waiting: a direct question unanswered on every channel on an open task, or an undelivered promise. |

## How to prove it

The cheap roads come first: the stand-in suites plus a trace plugin found the press race that no paid replay did. A local two-tab site with
a fake sign-in, a redirect and a counted submit, driven through the real UI and gate by scripted harness events (reuse
`tests/test_browser_done_is_a_press.py`): approve an edited post, sign in, let the site take it and cut the app before the receipt; reopen
twice - the card keeps his edit and offers Check; reveal the post and replay the late callback - one submission, Posted once, no new prompt.
Then Dismiss before submission - zero submissions, zero follow-ups. Then a promise due tomorrow whose first start fails - after a restart it
runs once. Count site submissions, tool answers and new prompts separately. Then the live replay walk on a real model judges what scripts
cannot: whether the agent chose the right tools, asked only what it had to, and finished the job.
