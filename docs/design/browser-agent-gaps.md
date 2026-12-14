# The task agent and its canvas | Design review, 2026-12-13

**The task agent is the assistant.** Open a task and the request, the work, the decisions and the result are all there. Taskuary's job is
to put the right material and tools in front of the agent, keep the owner's decisions exact, and show the truth. Every change is judged
by [AGENT-DESIGN.md](../AGENT-DESIGN.md) and the [locked interactions](../../CLAUDE.md#the-basic-interactions-locked).

Three passes are merged here: a first pass from a posting replay, a scratch walk and CI (`b03b6ef7e`); an independent review that walked
the current tasks on a frozen copy (`7e7dd4bc5`); and a blank-slate review that checked every claim in the code and traced the press race
with an instrumented run ([browser-agent-gaps-review.md](browser-agent-gaps-review.md)). **Verified** means checked
in the code or reproduced; anything else says what it is.

## The one design: name it when it happens

**Settled after the Codex review (2026-12-13).** "Write it earlier" was too narrow: items 2, 8 and 9 already have the fact and read it
wrong. The design is three rules, and every item in the fix order breaks at least one:

1. **Identity, never a match.** A fact carries the id of what it belongs to (review and revision, source message, attempt, run, commitment).
   Nothing is attached by "the person", "the oldest", "the latest". Where no id exists (a reply from another channel), the evidence is kept
   and an ambiguous match stays open. (1, 3, 9's attribution, 10, 12)
2. **A reader never infers from absence or a default.** A state is read from the fact that says it: no comment is not "finished"
   (`turn_outcome`), a turn end is not "posted" (`went_up`'s default `seen=True`), a failed or stopped start is not "needs you" (`lanes.json`
   leaves `on_you` true by default - locked rule 6 decides: needs-him only while a card, question or sign-in waits), no flag is not
   "checked" (`danger`). (2, 8, 9, 12)
3. **Delivery is a durable obligation, claimed when eligible, acknowledged after hand-off.** It keeps a stable key; the deliverer claims
   it under the lock and rechecks who may receive it now (a held call, the turn at work, the next turn); it is retired only once handed
   over, and the receiver drops a key it has already had. One local transaction cannot make an outside act happen exactly once: after an
   unknown outcome, the first step is a read. (1, 4, 5, the event-cursor race and the coding-road window below)

**Review against master `c5d2d2399`. Keep the identity rule. Narrow the delivery rule.** The cloud review
traced a real gap between publishing a review and recording its waiting call. That explains item 1. It does
not explain all twelve. For example, the failed coding turn already records failure (2), the header assigns
a failed start to the owner even in a single read (8), and the posting code can overwrite uncertainty with
success (9). Recording each of those facts earlier would leave the wrong result intact.

**Record what is known with the object that owns it.** Before a decision becomes actionable, persist the
review identity, approved or editable revision as applicable, and any waiting call or group. A result should
identify the attempt that produced it. When identity is unavailable, as with a reply imported from another
channel, keep the evidence and its uncertainty. Resolve later only when the match is justified. A current file
list, the earliest outstanding due date and the latest turn of a particular run are legitimate derived views.

**Decide delivery when eligible.** A tool result, steering a live turn and starting a turn are three ways
to reach the harness. Some facts only update a view. Some must wait for Trust or a card to clear. Some end
with no wake at all. A question ends its turn and the answer starts another. A live action call owns its result.
A restart can remove that waiter. Persist the obligation and recheck the eligible recipient under the claim
when delivering. Keep the logical event ID through retries and record acceptance separately from the attempt.

**One claim cannot guarantee one delivery.** A crash after a claim and before hand-off can lose the work.
A crash after hand-off and before acknowledgement can replay it. Use a stable key and deduplication at the
receiver where possible. If an external write may have run, reconcile before any retry. A local database
transaction cannot make a remote site accept a post exactly once. Compare surfaces at the same revision and
require them to converge after updates. Independent reads across a commit can legitimately differ.

**Additional reproduced bug in the shared delivery path.** `events.add` deduplicates a supplied key, but
`events.commit` reads `_cursor` before taking the write lock and replaces the whole `event_cursor` row.
In a MemoryStore test I wrote two notes, paused two threads just after both read the same cursor, then
committed one different ID per thread. Both returned successfully. Only one ID remained in `Told` and the
other note was pending again. Serialize the full read, merge and write for the task. Test two sparse commits,
a sparse commit racing an `Upto` advance and a withheld message. The cursor must never regress or forget a
delivered ID. This proves a lost update at the helper, not that it caused the press failure.

**A second delivery window to exercise.** In `acpcoding.py`, `_begins` commits the event cursor while
assembling the text (line 467), before `self.client.prompt` (line 413 in its caller). Interrupt the process
between those calls and verify the same input is recoverable exactly once from a durable hand-off. The
ordering is verified. Whether another retained copy recovers every event is unproven.

**Scope of the changes.** Extend the existing records where possible. Do not remove filing, event rendering
or retry handling until their other duties are accounted for. The table identifies the responsible code.
The tests under [How to prove it](#how-to-prove-it) need separate checks for routing, timing, evidence and display.

| Decision | Where to enforce it | What breaks today |
|---|---|---|
| Is a call held at this card? | the card's chat row and `Held=waits`, **in the write that commits its review** (`store.add_review` already promises "a card and its chat row are one write") | written only when the call's `filing` exits, so a press in between finds no waiter (1) |
| Did the held shell call resume promptly? | `presswait.hold`, settlement notification and return to the caller | a timed-out join alone cannot locate the delay (5) |
| How did the turn end? | the run's own stored result for its latest turn, general and coding alike | `taskstate.turn_outcome` reads only the Assistant's last comment; a failed coding turn reads "finished" (2) |
| Who is still waiting on him? | the request's row in `owed`, closed only by evidence tied to that request | a reply on task A closes the same person's ask on task B (3) |
| When is the next check-back, and did it go? | the task's schedule, from every open commitment; retired only once its turn is accepted | a nearer promise can be skipped, clearing before dispatch can lose a check (4) |
| What has this task made? | bounded inventory at actual prompt construction, including coding | automatic inventory on recovery paths only (6) |
| What did Taskuary change in the agent's input? | `proposals.queue`, into the card's one fact list, rendered in single and bulk results before serialization | a file name can survive without an explanation of the changes (7) |
| Did the start fail, and is it still retrying? | the matching start attempt and dispatch record | a queued failure can add a comment, setup retries have no attempt cap (8) |
| Does this task need him? | the waiting card / question / hand-off rows | header said needs-you after a failed start with no card waiting (8) |
| Did the post go out? | the attempt's record on its card: posting, then posted only on what the site shows | a normal turn end reads Posted with no proof (9) |
| Did he decline this page step? | the hand-off's own `page_step` review (`Hand`: tab, site, boot, closed) and its settlement | a later attempt was reported, cause unknown (10) |
| Is a tool call still running? | the harness's own call row (`tool_call` / `tool_call_update`) | ACP supports progress, no general start in MCP dispatch (11) |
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
| 1 | A fast press can both answer the call and trigger an extra wake | **reproduced** on coding, delay varies |
| 2 | A failed coding turn reads "finished" while its chat offers Try again | **verified** |
| 3 | A reply to someone on one task silently clears their other request | **reproduced** |
| 4 | A promise's check-back is lost: a nearer day skipped, a dispatch failure can drop it | **verified** |
| 5 | A shell post request can remain alive 10 s after rejection (Windows) | observed, cause not proven |
| 6 | Ordinary turns lack the automatic recovery inventory | verified, files available via tools |
| 7 | Taskuary changes the agent's input without saying so | **verified** (file naming is partial) |
| 8 | Failed start classification, queued-start rendering and repeated setup retries | header reproduced, transient UI unproven |
| 9 | A browser post can read Posted without site confirmation | reproduced, owner decision 1 |
| 10 | A browser action was attempted after dismissal | reported, cause open |
| 11 | Claude CLI pane lacks a general MCP start signal | missing producer verified, rendering needs a walk |
| 12 | A stranger hold says nothing of the risk | **built** on `hold-risk` ([hold-risk.md](hold-risk.md)) |

### 1. His press is heard twice - reproduced, cause found

**Confirmed for a fast press by review ID.** `card.raising` enters `chatlog.filing`. Inside
`store.add_review` the held raise sees `_FILING` and queues the ID in `_RAISED`. The review can commit before
the card row exists. `server.press_review` can enter a second filing. `verdicts._pressed` reads no waiter and
can call `told` even though `agenttools.held` can return the same decision to the original call. Filing is
shared per store and task. Only the final exit flushes deferred raises, and an already decided review no longer
passes the pending check. This establishes the route and test race. It does not establish which live surface
displayed the review in that window or that two external sends occurred.

**Independent Windows trace.** The coding write test failed at `no_turn_starts`. A held raise was deferred,
`_came_of` returned the card event within the same clock tick and `to_agent` also returned `told`. The cloud
trace saw a three-second wait when the event was already consumed. The delay is conditional. Count in-turn
steering too, since a second prompt alone misses it. The trace does not prove every adapter duplicates every press.

**Fix.** Publish the completed review and its call ownership together, or keep it unpressable until both are ready.
`chatlog.raise_card` also has a queued branch. A queued row, a pending review and a visible pressable card are
different. Preserve batch membership, tab identity, the current position in line and the approved revision.
`proposals.unlike_shown` checks supplied content but permits missing `shown` (including typed phone decisions).
Revalidate at the write boundary on each press route. A row existing alone cannot prove which revision was shown.

Keep `cardrow.Boot` and gone-waiter handling. Replace the timed poll only once the answer can include the
owner's line, page result and related notes that `_came_of` collects. Do not consume unrelated mail. Preserve
`agenttools.delivered`'s distinction between preparing an answer and returning it to a caller that is still there.

### 2. A failed turn reads finished - verified

`taskstate.turn_outcome` (taskstate.py:193) reads the last `ASSISTANT_TYPE` comment; the coding turn in the walk had none, so `TaskState.base` falls
back to `agentdone` while the stored turn says `failed`. Read the run's own result for its latest turn, general and coding alike; an explicit
failure or stop beats inferred completion; the fallback stays only for old sessions with no recorded result. Task list, header and chat
read that one outcome. At `TaskState.base` the finished branch falls back to
`agentdone` when `turn_outcome` returns nothing. Prefer the explicit outcome for the matching run,
preserve a newer live turn or waiting decision and keep the fallback for legacy data. Test failed and completed coding turns, a pending question over a failure and a successful retry.

### 3. Owed closes the wrong request - reproduced

**Verified scope error.** `owed.went` and `sent_to` can close all earlier asks for the recipient.
`_answered` is the reverse-time case. It finds an earlier send when importing a late arrival and `asked`
closes that single row. The same broad match can therefore make the same mistake in either arrival order.
An addressless chat can match by conversation. Neither a person nor a thread identifies which of two asks
was satisfied. Test two asks in the same thread, two tasks for one sender and a delayed Sent copy.

Use source message or action references and explicit cross-channel links where available. A matching thread is
supporting evidence. Leave ambiguous obligations open. Explicitly separate owner resolution, delivery of a
reply and keeping a later promise. A draft, approval or message internal to Taskuary is insufficient.

**Proposed policy.** Keep follow-up on the task. Closing a task resolves its asks, separately from delivery.
This changes the behavior asserted by `tests/test_owed.py` for closure and historical import. Do not delete
a promised check merely because an ask closed. Filter internal and automated sources when opening an ask.
A further gap in `owed.promised` is that a card for the same person and task within a day can absorb a different
promise from Sent. Prefer a delivery reference and test two different promises to the same person on one day.

### 4. Check-backs are lost - verified

`owed._keep` only sets a check if none exists. Two open promises due in seven days and tomorrow, added in
that order, left the later date scheduled in a MemoryStore probe. This is a scheduling error even with perfect
IDs. Derive the next eligible check from the agent's own check and all open promises. Preserve later reasons
when an earlier check fires or is cancelled. Keep the existing trust, budget and waiting-card gates.

`checkback.due` clears the task fields before spawning `fire`. Injecting a dispatch exception there left no
check and zero dispatches on the next tick. This proves a failure window before acceptance. A start already
accepted by a durable queue can still be recoverable. Claim each scheduled occurrence conditionally by task,
reason ID and due time. A concurrent reschedule between the initial SELECT and the unconditional clear must
survive. Make acceptance durable before retiring the occurrence. A check firing alone never fulfills a promise.

### 5. A held shell post answered late - cause not proven

The assertion at `tests/test_agent_sends_are_proposals.py:76` checks the request thread after a ten-second
join. It confirms the hold before rejection. It does not count prompts or localize the delay. This also failed
locally on Windows in the earlier review. A fresh instrumented run passed. The waiter woke, re-entered
`_until_moved`, woke again and returned. The original CI failure remains unexplained.

The cloud review's proposed early poke alone is insufficient. `presswait.hold` snapshots the counter **before**
testing `settled()`. An earlier committed change should be visible to that test. A later movement changes
the counter. Trace the last false predicate, commit visibility, `_RUNNING` release, notification, wait exit,
`_came_of` and HTTP return separately. Exercise overlapping `store.one_poke` batches, since `_poke_held` is
shared by the store. A three-second poll by itself cannot account for a ten-second join.

### 6. Tell the agent what its task made, every turn - partial

**Partial.** The recovery inventory has four direct call sites across three situations. See `general.py`
lines 228, 277 and 334 and `server.py` line 3177. It lists at most 20 top-level files. The ordinary prompt
lacks that automatic inventory, but `my_task` already exposes `outputs.task_files` and `outputs.brief` can
supply the folder. The replay does not prove which files the model knew about.

Build a bounded, scoped view of current outputs when constructing a real prompt, including coding
(`acpcoding._begins`). Test first turn, ordinary continuation, restart and a file created between turns.
Do not unconditionally inject the list into `events.take`. `general.py:2778` checks its text to decide whether
there is work to start. A persistent file list could turn an empty check into a spurious turn.

### 7. Say what Taskuary changed - verified in part

`proposals.queue` applies `shown_only`, video conversion and `connectorcatalog.with_defaults` on the relevant
paths. `_hidden` is also used for field validation. The final filename can already reach the answer. It does
not explain what changed. Record safe before/after differences at normalization, linked to the card revision.
Refuse material omissions such as a missing recipient or attachment. Never echo secrets or hidden raw values.

**Correction to the cloud review.** `card.fact` returns `on_card`, but there is no explicit `on_card` drop
in `agenttools.came` to delete. It rebuilds the result from reviews and `events.stands`. `shaped` serializes
values without store access. `held` can return `bulkcard.answer` directly. Render changes from the effective
revision in single and per-item results. Preserve the distinction between preparing a file and sending it.

### 8. A failed or waiting start - three separate issues

**Header classification reproduced without concurrency.** With an empty MemoryStore task, enqueue a dispatch
and mark it failed. `taskstate.status` returns `start_failed`, `on_you=True`, and `cardrow.waiting` is empty.
`_status` maps a failed queued start to `start_failed`. `lanes.key_on_you` defaults to true unless explicitly
excluded. Both `start_failed` and `stopped` lack that exclusion in `lanes.json`. The current Windows seed 31
run failed I3 with **stopped** after restart, approve and agent text. The reported CI key was **start_failed**.
Same disagreement, different states. Decide whether retry availability counts as owner attention. Under rule 6
keep retry visible separately from a waiting decision. Test both keys with and without a real decision.

**Rendering.** `general.retry_turn` can call `blackboard.record_failure` and then `turnend.unstart`.
The ordinary failure branch adds a comment. Held, provider-down and interrupted runs take different exits.
The code establishes distinct writes. Verify the transient empty bubble by pausing between them and reading
the UI. Only fail an existing starting row for its own attempt. Cover failure before any turn row exists too.

**Policy.** `queue_retry` clamps the stored count and delay to the last `RETRY_WAITS` slot without ending
retries. `setup_ready` can expedite a retry. Some callers add a comment. The queue function returns text,
so one new visible line per attempt is not universal. Coalesce repeat notices and distinguish setup recovery
from a failed execution that may already have acted. A retry cap is a policy proposal. Keep the setup-ready
signal and an explicit recovery action even if timed retries stop.

### 9. Posting, then Posted - owner decision 1

| What is known | The card | What the agent may do |
|---|---|---|
| Nothing dispatched, draft intact | Post | continue from the approved words |
| Post pressed, page working | **Posting…** on the pressed button | nothing else on the card |
| New post seen on the site | **Posted**, with its link | record it once; any promise stays its own fact |
| Turn ended, nothing seen | **Not confirmed**, with Check | read the site or account history; no second write, no other road |
| The site refused, nothing went | the reason and Try again | retry only through his press |

**Current code conflicts with the new decision.** In a synthetic approved post with `_told` true,
`went_up(seen=False)` left `UNCONFIRMED`. `cardqueue.unfinished` then called `went_up` with its default
`seen=True` on normal turn end. On a stopped run the same input instead produced `superseded` with
`ActRetry=1`. Neither branch had new site evidence. Keep both outcomes unconfirmed until checked.
Require a matching new item or provider evidence on the intended account. An emptied composer, an unrelated
old post or an absent link alone decides nothing. Test the restart path as well as both turn endings.

**Separate attribution risk.** For non-post actions `browsergate.perform` and `cardqueue.done` each look up
the current in-flight card. Delay A's callback until B is current and assert B cannot inherit A's result.
This is a proposed race test, not an observed misdelivery.

Carry the review id and approved revision from his press to the result; after a sign-in or redirect re-read account, destination and
contents, and stop before submitting if they differ. A reload or late callback never submits again; a stopped run is never permission to
post again - the first recovery is a read.

### 10. The page step he dismissed - observed

**The retry was reported. Its cause is open.** `pagestep.hand` retains tab, site, boot and closure data.
`browserview.hand_over` calls either `signin.needs` or `your_turn`, then runs the same `pagestep.sync` and
`presswait.raised` logic if a hand-off exists. A saved sign-in can return early with no card. The branch name
cannot establish that a particular call was unheld. Trace the actual request, review, waiter and returned
answer. A model can try again even after hearing a refusal. A background hand-off has no call to hold.

`browsergate.not_pressed` records a dismissal through `_no`. `owner_tabs` protects current waits and cannot
by itself identify a closed refusal. Check the settled request and tab at dispatch, including commands queued
before dismissal. Refuse stale work without blocking a fresh authorized attempt. Test tab A redirecting while
tab B moves. `agent_moved` uses session-wide `browserview._BEGAN`, which cannot identify which tab moved.
The watcher also requires a stable page change. This is a hypothesis to test.

### 11. A long call on the Claude CLI pane - partial

ACP and trace support early tool updates. `chatStream.js` has a five-second threshold for eligible running
steps with a timestamp. It does not guarantee every adapter emits a timely start or every call is drawn.
The Claude hook matchers are selective and MCP `agenttools.rpc` logs dispatch without itself writing a start.
Identify the replay adapter and pause a call before its answer. Check the first event, stored step, served
step and rendered label. A missing adapter event and a hidden existing step need different fixes.

`reply(name, go, args)` lacks task, session and call identity. Adding unconditional events there risks
duplicates on ACP and trace paths. Supply a missing start only where identity is known and correlate terminal
updates, including failures, timeouts and interrupted runs. `chatlog.feed` already suppresses trace echoes
for ACP. Test two concurrent calls of the same name and a held card. A timeout does not cancel the worker.

### 12. Say the risk at a hold - partial

`origin.HELD_LINE` and `JOINED_LINE` name the trust boundary without describing the risk. The rail can
also receive separate danger fields (`funnel.py:321`). Check what each surface actually renders.
`triage.danger_of` returns nothing for missing or unusable values. The parser writes `danger` and
`danger_aim` only for a recognized finding. `ingest._stored_verdict` discards degraded verdicts. The absence
of a flag cannot prove a completed check. Preserve assessment status and the original kind if the UI needs
them. Use an unknown state for older records. Name only supported scope facts such as an actual attachment
or a known file count. Share the summary across surfaces, leave Trust independent and avoid another model
call. This review covers master only. The reported `hold-risk` branch was unavailable in this checkout.

## Already built (not gaps)

| First read | What the code does |
|---|---|
| A no on the Codex road ends the turn | `acp.pick` orders by kind first. Within each kind it prefers IDs other than `cancel` and `abort`. The adapter controls the choices. |
| A long step is invisible on every road | ACP and trace can supply running steps. A timed label depends on the update, timestamp and selected step (11). |
| A call past its deadline leaves the agent stuck | `within` + `late()` answer `not_done` with the way on. |
| Who holds the page is not a fact | The request and `Hand` store the hand-off. A closed request needs outcome and tab checks (10). |
| Three post cards instead of one with tabs | locked rule 8: a browser post is always its own card. |
| The care scores | counted every unanswered message as a miss; most needed no reply. A miss is only someone still waiting: a direct question unanswered on every channel on an open task, or an undelivered promise. |

## How to prove it

**Would the suite catch the press race and CI failures? Only in part.** The existing seeded suite checks useful
state and ordering properties. It does not control the thread schedule. The proposed scheduler would expose
the press race only if it can pause inside a single action and observe all three delivery paths. One random
seed fixes the choice of actions, not which thread runs first. Keep focused regression tests alongside it.

| Failure | What the existing tests see | What to add |
|---|---|---|
| Coding write, second call and answer recap | The core spec can see an extra prompt. `Machine.call` waits up to 0.5 s for `cardrow.holding` before the next move, often skipping the vulnerable interval. I9 can see a missing row if it persists. I7 counts duplicate external effects, which need not occur. | Pause the producer after review commit and before filing exits. Press by ID on another thread. Force both exit orders. A premature press must either be rejected with no effect or reach the live call alone. Count results, accepted steering and queued prompts by decision ID. |
| Held shell request after rejection | A wait can eventually return once and still miss the ten-second deadline. `Machine.press` uses timed waits without asserting their return value. | Recreate the actual HTTP route with a confirmed waiter. Assert bounded completion and the refusal content. Pause before subscription, after the first false settlement read and around the final notification. A quiescent scheduler with an eligible waiter still asleep is a failure. |
| Seed 31 header disagreement | I3 already compares `on_you`, a served waiting card and `cardrow.waiting`. It caught `stopped` here. It reads them sequentially and cannot by itself explain a mismatch. | Freeze writers or compare one revision. Test `stopped` and `start_failed` directly. Test a pending question over a failed turn, then a successful retry. Distinguish Trust and other decisions that may lack an ordinary review row. |
| Failed-start bubble and long-call visibility | The machine supplies its own step and samples after moves. It can miss transient frames or a producer that never emits a start. | Pause before the real adapter answers and between failure writes. Assert the rendered UI before, during and after reload. |
| `scene.covers` missing navigation link | No card invariant observes the navigation DOM. The cloud review found two possible render paths, without proving the CI cause. | Keep the existing browser scene test separate and parked under owner decision 2. |
| Browser post, due check and event cursor | Stable final rows can conceal a duplicated submit, lost notification, incorrect success or missing check. | Count effects at a fake site, inject a dispatch failure and interleave two cursor commits. Require both accepted IDs to stay consumed and unrelated arrivals to stay pending. |

**Use conditional invariants.** A live held action has one logical result and no independent steer or prompt
for the same decision. A real eligible orphan continuation runs once after the final waiting card clears.
Dismiss never creates a new turn. An unanswered question has no held call. A withheld message stays pending.
A settled review reused in a later context is history, not a second delivery. An approved attempt may have
zero effects after a refusal. Require eventual progress as well as absence of duplicates. An implementation
that never dispatches anything trivially satisfies an at-most-once check.

**Browser proof.** On a local two-tab site, approve an edited post, sign in and interrupt the process after
acceptance but before recording a receipt. Reopen twice and check without submitting. Reveal the matching
post and replay the callback after a different review becomes current. Expect one submission, the link on
the right card and no change to the other review. Repeat with dismissal before submission, a redirect on
one tab while the other moves, and a site refusal. Test a check due while a card waits, then restart between
durable acceptance and acknowledgement. A live walk still needs to assess tool choice and usefulness.

**Targeted Windows rerun at `c5d2d2399`.** The traced coding write failed on the extra prompt. The traced
shell rejection passed. Seed 31 failed I3 with `stopped`. The coding second-call and recap tests passed in this
run. A passing sample does not clear an intermittent failure. The CI job numbers and Linux trace in the
companion review are historical evidence. This rerun did not execute the full suite or a live browser post.
