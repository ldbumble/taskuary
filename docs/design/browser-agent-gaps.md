# The task agent and its canvas | Design review, 2026-12-13

**The task agent is the assistant.** Open a task and the request, the work, the decisions and the result are all there. Taskuary's job is
to put the right material and tools in front of the agent, keep the owner's decisions exact, and show the truth. Every change is judged
by [AGENT-DESIGN.md](../AGENT-DESIGN.md) and the [locked interactions](../../CLAUDE.md#the-basic-interactions-locked).

This is the merged review: a first pass from a posting replay, a scratch walk and CI (at `b03b6ef7e`), then an independent review that
walked the current tasks on a frozen copy and checked the code (at `7e7dd4bc5`). Every claim marked **verified** was checked in the code
or reproduced; everything else is marked as a hypothesis.

## The one design: one writer per decision

Every bug below is the same bug: a decision that changes what is true is either **never written**, or **written in one place and worked
out again somewhere else** at a different moment. The two readers then disagree (a flaky test, a header that contradicts its card), or
one reader guesses what nobody wrote (an agent saying something untrue).

The rule: **each decision has exactly one writer, in the place that already holds it, written when it happens; every surface (task list,
header, chat, phone) and every agent answer reads it from there.** No new store and no second event stream: the transcript's rows
already update in place (`chatlog._upsert` patches a call's row, `cardrow` holds a card's wait), and a second stream of start/end rows
would give every reader two places to reconcile - the disease, not the cure.

| Decision | Its one writer and place | Read by | What breaks today |
|---|---|---|---|
| How did the turn end? | the run's own stored result for that turn (general and coding alike) | task list, header, chat, the agent's next turn | `taskstate.turn_outcome` reads only the Assistant's last comment; a coding turn writes none, so a failed turn reads "finished" (1) |
| Does this task need him? | the waiting card / question / hand-off rows (`cardrow`, review) | header, rail, phone | header said needs-you after a failed start with no card waiting (seed 31) (5) |
| What did his press do, and who hears it? | the press's one transaction (`verdicts.decide`): the review, its revision and the waiting call, resolved together | the held call's answer; the wake path only when no call waits | a press answered its call and also started a turn (4) |
| Did the post go out? | the attempt's record on its card: pressed, posting, confirmed or unconfirmed (from what the site shows) | the card, the agent's answer, any retry | a normal turn end reads "Posted" with no proof; a stopped run reads as retryable (6) |
| Who holds the browser page? | the hand-off on its step card (`review.Hand`: request, tab, revision) and its outcome | the browser gate at dispatch, the tool's answer | the agent tried Sign in after he dismissed the hand-off (7) |
| Which card does a browser result belong to? | the review id and revision carried from dispatch to settlement | the card settled | settlement looks up the oldest handed card again; a late result could land on the wrong card (hypothesis) (7) |
| Is a tool call still running? | the harness's own call row (`tool_call` / `tool_call_update`), from its start | the chat's running step and its elapsed time | a 120 s web search showed nothing until it was dropped (8) |
| What did Taskuary change in the agent's input? | the code that prepares the card, returning the effective draft and its changes | the call's answer, the card | the WebM made MP4 was never told (fixed for files, 14ee8ff67) (9) |
| Who is still waiting on him? | the request's row in `owed`, closed only by evidence tied to that request | the task and its agent | a reply on task A closed the same person's ask on task B (2) |
| When is the next check-back, and was it delivered? | the task's schedule, recomputed from every open commitment; retired only once its turn was durably accepted | the reminder clock, the task | a nearer promise is never scheduled; a failed dispatch loses the check (3) |
| How risky is a held arrival? | triage's stored verdict on that message (`danger`), read, never re-asked | the hold line on header, rail and phone | the hold says nothing of the risk (10) |

## Owner decisions (2026-12-13)

1. **A browser post is Posted only once its going out is confirmed.** "Press Post should say Posting, then check if it went, then the
   status should be Posted." This changes locked rule 2's settlement ("a post handed to the agent for the site reads posted once its Post
   ran ... its turn ending, its run not failed, settles it done"): the press shows **Posting…**; the card reads **Posted** only once the
   new post is seen on the site (its link or id, or a new item at the destination matching the approved account, words and files); a
   turn that ends without that reads **Not confirmed** with **Check** on the card, never Posted. A stopped or failed run is never read as
   permission to post again: the first recovery is a read. The locked text, `tests/contract` and its LOCK change with this, under this OK.
2. **The Assistant (the navigation chat) may go.** It was meant to move around the app, the task agent does the work, and its own
   double drawing ("Opened" receipt and answer on two roads, `AssistantView.jsx`) still fails CI's `scene.covers`. Decide remove or keep
   before fixing that bug; nothing in the loop below may depend on it.

## Fix order

| # | What the owner sees | Status |
|---|---|---|
| 1 | A failed coding turn reads "finished" while its chat offers Try again | **verified** |
| 2 | A reply to someone on one task silently clears their other request | **verified** (reproduced) |
| 3 | A promise's check-back is lost: a nearer due day never scheduled, or a failed dispatch drops it | **verified** |
| 4 | A press answers the held call and also starts a second turn (CI, coding road and held post) | **reproduced** locally, cause open |
| 5 | After a failed start: an empty turn bubble, and a header that says needs-you with nothing waiting | observed (walk, CI seed 31) |
| 6 | A browser post reads Posted with no proof | owner decision 1 |
| 7 | The agent acts on a page step he dismissed; a browser result could settle the wrong card | observed / hypothesis |
| 8 | A long tool call looks idle | observed |
| 9 | Taskuary changes the agent's input without saying so (beyond files) | partly fixed |
| 10 | A stranger hold says nothing of the risk | verified (stored, not shown) |

### 1. A failed turn reads finished - verified

`taskstate.turn_outcome` (taskstate.py:193) reads the last `ASSISTANT_TYPE` comment; a coding turn writes none, so it returns None and
`TaskState.base` falls back to `agentdone`, while the stored turn says `failed`. Read the run's own result for its latest turn, general and
coding alike; prefer an explicit failure or stop over inferred completion; keep the fallback only for old sessions with no recorded
result. Task list, header and chat read that one outcome. Test: a failed coding turn, a completed one, a failed turn with a pending
question, then a successful retry - the failure stays in history and never overrides the newer success.

### 2. Owed closes the wrong request - verified

`owed.went`, `sent_to` and `_answered` close every earlier ask matching the recipient. Close an ask only with evidence tied to that
request: a reply linked to its source message or thread, the asked action completed, or a response on another channel linked to it.
Ambiguous stays open. A draft, an approval, a failed send or a message only inside Taskuary closes nothing. His Mark done or close of the
task resolves its asks (his no - it also teaches memory, as Not for me does). What is owed is shown only on its task and read by its
agent: never a home list, never the rail, no Not owed button, no read-in of history, never opened by the app's own voices or automated
senders.

### 3. Check-backs are lost - verified

`owed._keep` schedules a promise only when the task has no check yet, so "tomorrow" loses to an existing "in seven days"; `checkback.due`
clears the check (checkback.py:74) before it starts the agent (:77), so a start that fails loses it. The reminder clock reads the earliest
of the agent's own check and every open promise; a due check is retired only once its turn is durably accepted (a stable key: task,
commitment, time), so a failed start stays due and a replay after a crash runs once. A check firing does not mean the promise was kept:
only evidence closes it (2).

### 4. One press, one continuation - reproduced, cause open

`test_core_simple_spec.py` (coding: a write blocks at its card) and `test_agent_sends_are_proposals.py` (a shell post waits for his
press) fail locally: the call got its answer and the harness got another prompt; in the second the request thread was still alive ten
seconds after the press. `verdicts.decide` reads, once, whether a call waits at the card; the cause sits between that read, the waiter's
own row (`presswait`, `cardrow`) and the moment `agenttools.wait_for` becomes ready. Find it with a controlled pause: press before the
waiter subscribes, after it, after a restart, twice. Expect for a live waiter one result and zero new turns; for an approved card whose
call is gone, exactly one continuation.

### 5. A failed start - observed

An empty turn bubble is drawn before the failure line, and the header said needs-you while no card waited (CI seed 31; passes locally).
Both read from (1)'s one outcome and the card rows: one failure with its Try again, no empty bubble, no needs-you without a decision.

### 6. Posting, then Posted - owner decision 1

| What is known | The card | What the agent may do |
|---|---|---|
| Nothing dispatched, draft intact | Post, as before | continue from the approved words |
| Post pressed, page working | **Posting…** on the pressed button | nothing else on the card |
| New post seen on the site | **Posted**, with its link | record it once; any promise stays its own fact |
| Turn ended, nothing seen | **Not confirmed**, with Check | read the site or account history; no second write, no switch of road |
| The site refused, nothing went | the reason and Try again | retry only through his press |

Carry the review id and the approved revision from his press through the page to the result; after a sign-in or redirect, re-read the
account, destination and contents, and stop before submitting if they differ from what he approved. A reload or a late callback never
submits again.

### 7. The page step he dismissed - observed

`pagestep.hand`, `browserview.his_tab` and `browsergate.owner_tabs` already pin the handed tab; his no is recorded for the next turn, which
cannot stop a command already waiting in this one. Bind his decision to the request, tab and revision and check it again at dispatch: after
Dismiss the gate refuses that step and says so in the tool's answer; a fresh ask of his allows a fresh attempt. Hypotheses to test:
`browsergate.agent_moved` compares against a session-wide start, so a command on tab B while tab A redirects may be misattributed;
`cardqueue.done` looks up the oldest handed card again, so a late result from A could settle B.

### 8. A long call looks idle - observed

ACP already has `tool_call` and `tool_call_update`, and `chatlog._upsert` groups them on one row. Pause a fake search and find where its
start first goes missing (adapter event, stored row, served chat, drawn step); fix that boundary. A Taskuary tool with no early event
reports its start at dispatch. Show elapsed time from the observed start, surviving a refresh. A held call shows its card alone (rule 3).
A run that ends drops its spinner without implying success. `agenttools.within` stops waiting while the worker may still finish: a write
that may still land is checked for its receipt before any retry.

### 9. Say what Taskuary changed - partly fixed

The code that prepares a card returns the effective draft and a short list of what it changed (a file taken in or converted, a default
filled from Connections, a field the card does not draw dropped); the call's answer says it, from that one function. A recipient or
attachment that cannot be represented stops the proposal with what to fix.

### 10. Say the risk at a hold - verified

Triage stores `danger` for every arrival. The hold line always says what is known, from stored facts, no new model call: what triage
flagged and what it would have the agent do; or that triage checked it and found no attack; or that it was not checked. Beside it the
plain facts that size it: a first-time sender, what the input would let an agent touch (a pull request's changed files, a link, an
attachment). One line on the header, the rail and the phone. The flag never grants permission; Trust stays his.

## Already built (not gaps)

| First read | What the code does |
|---|---|
| The agent does not know its task's files | `general.py` names what the task already made, every turn. In the replay it searched elsewhere anyway. |
| A no on the Codex road ends the turn | `acp.pick` picks the reject that lets the turn go on, where Codex offers one. |
| Endless retries of a start that cannot happen | queued and retried by design; the 73 retries came from a broken walk setup. |
| Three post cards instead of one with tabs | locked rule 8: a browser post is always its own card. |
| The care scores | counted every unanswered message as a miss; most needed no reply. A miss is only someone still waiting: a direct question unanswered on every channel on an open task, or an undelivered promise. Re-measure on that count. |

## How to prove it

No paid model is needed for the mechanics: a local two-tab site with a fake sign-in, a redirect and a counted submit, driven through the
real UI and gate by scripted harness events (reuse `tests/test_browser_done_is_a_press.py`). One acceptance run: approve an edited post,
sign in, let the site take it and cut the app before the receipt returns; reopen twice - the card keeps his edit and offers Check;
reveal the post, replay the late callback - one submission, Posted once, no new prompt. Then Dismiss before submission - zero
submissions, zero follow-ups. Then a promise due tomorrow whose first dispatch fails - after a restart it runs once. Count site
submissions, tool answers and new prompts separately. A live walk on a real model then judges what the scripts cannot: whether the agent
chose the right tools, asked only what it had to, and finished the job.
