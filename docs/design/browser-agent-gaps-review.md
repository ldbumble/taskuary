# Review of browser-agent-gaps.md (2026-12-13)

This is an independent review of [browser-agent-gaps.md](browser-agent-gaps.md) on master `2803af20a`. Every claim below was checked in the
code. The one root cause claimed was reproduced locally with an instrumented run (pytest, `TASKUARY_HOME` in a temp dir, targeted tests only).
No code was changed.

Verdicts: **CONFIRMED**, **WRONG** or **PARTLY**, each with its evidence.

## 0. Where the owner's three tests fail, before reading the doc

I read presswait, cardrow, verdicts (`decide`, `_pressed`, `told`), agenttools (`in_line`, `_in_line`, `held`, `wait_for`, `_came_of`,
`within`), chatlog (`raise_card`, `filing`), shellgate (`perform`, `declined`), acpcoding, browsergate and browserview first. These are the
places I expected trouble:

| Test | Where it can fail |
|---|---|
| (a) It does what it says | **The "is a call held at this card" fact is not written when the card becomes pressable.** A review is committed `pending` inside the call's `chatlog.filing`, but its chat row and `Held=waits` are written only when `filing` exits. A press in between reads "no call waits" and wakes the agent a second time (§2: reproduced). |
| (a) | A tool past its deadline (`agenttools.within`, `agenttools.py:1093`) keeps running on a thread, and its answer is dropped. For a read, `late()` says "it changed nothing", but the read may still finish and cost money. That part is true. |
| (b) It shows what it is doing | A step is drawn from its first `tool_call` update on the ACP and trace roads (`conversation.py:427-447`, `:501`). On the Claude CLI pane, Claude's hook list (`hooks.py:48`) has no PreToolUse except three matchers (`hooks.py:298-305`), so a long tool call there has no row until PostToolUse. |
| (b) | A start that waits on setup is retried with no attempt cap (`general.py:198`, `:236` clamps the *wait*, not the count). Each try adds a comment (`terminal.py:2429-2430`), so the chat collects one line per retry. |
| (c) Hand-off seamless | A hand-off's Dismiss reaches the agent through the held `hand_over` call (`browserview.py:1134` marks the call as raised) only if that call was held. With no live turn (`agenttools.holder` returns None) it is `_no`, heard at the *next* turn (`browsergate.py:1798-1802`). |
| (c) | After his Dismiss the tab stops being his (`browsergate.owner_tabs`, `:1291-1298`, counts only open requests), so nothing marks "he declined this page". The submit gate still holds the dangerous acts. |

> **Master recheck (`c5d2d2399`).** The numbered sections below review an earlier draft. The original trace and verdicts are retained
> for comparison. The linked design now uses a different fix order. These marked notes distinguish later evidence.

## 1. "Already built (not gaps)": row by row

| Row | Verdict | Evidence |
|---|---|---|
| The agent is told what its task made, every turn | **WRONG** | `general.made_line` (`general.py:297-303`) has three callers only: his Try again (`general.py:228`, `server.py:3177`), a start queued on setup (`general.py:277`), and a cut or failed turn's `stopped` event (`general.py:334`). Its own docstring says "for a turn that goes on from one cut or failed". A first turn, an ordinary next turn, a press wake and an ACP coding turn (`acpcoding._begins` never calls it) are not told. It lists only the top level, alphabetically, capped at 20. The replay's "there was no mp4" was therefore **not** shown to be the model's choice: on an ordinary turn the agent was never given that fact. This row is an open gap (see §4). |
| A no on Codex does not end the turn | **CONFIRMED** | `acp.py:83` `ENDS_TURN = ('cancel', 'abort')`. `acp.py:92` tries the non-ending reject kinds first, and it works by option kind, so OpenCode is covered too. Every gate no goes through it (`gate.py:441,452,497,509,532`). "His words told at the next turn" is `agents.tell_rest` → `events.note` (`agents.py:1917-1923`), called in a `finally` (`agents.py:2079`, `acpcoding.py:435`). One caveat: a timeout or a set-aside card is a plain reject with no words (`gate.py:493-497`). That is right, since it was not his no. The Claude CLI road is hooks, not `pick`. |
| A press is heard late by the held call: "the design is the right one" | **WRONG as stated** | The read in `_pressed` (`verdicts.py:820-821`) is right. The fact it reads is not there when the card becomes pressable (§2). The fault is in when the row is written, not only in how it is read. "The CI failures are a bug in it" is true, and the bug is in the write side of this design. |
| A start that cannot happen is queued and retried; 73 retries was the walk's setup | **PARTLY** | The queue and retry are real (`general.py:198-296`). Full house, stranger and AI down each queue or say why (`blackboard.py:436,446-448,503`). But there is no attempt cap, and `setup_ready` (`general.py:262-267`) also makes a waiting start due at once on each matching setup event. So 73 tries is the app's behaviour whenever setup never comes, and a real user without a connector hits the same thing. Each retry adds a chat line (`terminal.py:2429-2430`; the chat road writes an error step per failed try, `general.py:3153-3157`). Per CLAUDE.md §4 this is not a dead end, but the owner sees the same line repeated: noise, not truth. |
| Three post cards instead of one with tabs | **CONFIRMED** | `agenttools.py:1184-1193` (`_networks` → items), `:1404-1406` (`alone` = `cardqueue.needs_agent`, `cardqueue.py:338-341`). A browser post is its own card, as locked rule 8 says. |

## 2. Held call vs. press on the coding road: the cause, found

**The doc's description is half wrong.** The two tests fail differently:

- `test_core_simple_spec.py::...a_write_blocks...[coding]` and `...no_answer_recaps...[coding]` fail on `no_turn_starts`: a second prompt
  reaches the stand-in. Every failure is on `windows-latest`. CI pushes run Windows only (`ci.yml:78`). Seen in jobs 151153115144,
  151099271139, 151048461593 and 151026357062.
- `test_agent_sends_are_proposals.py::...waits_at_its_card_for_his_press` fails on `assertFalse(th.is_alive())` (job 151099271246): **the
  call was not answered within 10 s of his no**. No turn was started. This is a different symptom, and the doc lumps it in with the first.

**The first one reproduces on Linux 3 runs out of 3.** With a pytest plugin wrapping `verdicts._pressed`, `chatlog.raise_card`,
`general.to_agent` and `verdicts.told`, a run printed this:

```
raise_card rid=1 held=True  filing=True rowexists=False ... -> False      # the call's raise, deferred by filing
press rid=1 verb=approve row.Held=None waiters=None holding=None          # his press: no chat row exists yet
general.to_agent(1, '', 'owner', heard=..., pressed=True, start=True) -> told   # from verdicts.told: the agent is woken
POST /api/mcp -> 200 (3080ms)                                              # the held call is ALSO answered, 3 s late
raise_card rid=1 held=False filing=True ...                                # the deferred held raise never happens
```

**The same race happens on the `acp` and `api` roads too.** A `-s` run shows the same `row.Held=None` → `to_agent(... start=True) -> told` on
both, and those tests pass. There, `to_agent` steers the extra "told" into the turn still at work, so no new prompt file appears. On the coding
road, `ACPCoding` queues it as a next turn, so the test sees it. **Every road hears his press twice. Only one road shows it.**

**The exact interleaving** (T1 is the agent's `propose`, T2 is his press through `POST /api/reviews/{rid}/decide`):

1. T1: `agenttools._card_call` enters `card.raising` (`agenttools.py:1260`), which enters `chatlog.filing(store, tid)` (`card.py:746`).
2. T1: `store.add_review` (`store.py:6304-6326`) commits the review as `pending`. `presswait.raised(rid)` is True, but `chatlog.raise_card`
   sees `_FILING` and only appends the rid to `_RAISED` (`chatlog.py:1685-1686`). **There is no chat row and no `Held=waits`.**
3. T1 is still inside `card.raising` (setting sources and next step, `card.py:747-758`). T2 sees a pending review and presses.
   - In the test, `Call.card()` polls `review` rows.
   - Live, the same happens on any surface that presses by review id rather than by a drawn row: the rail, the phone, the Assistant.
4. T2: `server.press_review` enters **its own** `filing(st, tid)` (`server.py:5811`). `_FILING[k]` becomes 2.
5. T2: `verdicts._pressed` reads `crow = cardrow.row(...)`, which is None (`verdicts.py:820`), so `held = False`.
6. T2: the press sends the email. `told()` sees no waiting row (`verdicts.py:891`) and finds the card owed, so it calls
   `general.to_agent(..., pressed=True, start=True)` (`verdicts.py:901`). This marks the card's event heard.
7. T1: `filing.__exit__` sees `n = 1`, because T2's filing is still open (`chatlog.py:1808-1809`). So `_RAISED` is **not** popped and the
   held `raise_card` never runs.
8. T2: its `filing` exits and pops `_RAISED`. `raise_card(held=True)` then finds the review approved, not pending, and writes nothing.
9. T1: `held()` → `wait_for` → `presswait.hold`: `settled()` is already true. `_came_of` (`agenttools.py:985`) spins 3 s waiting for
   the card's event, which step 6 already consumed, and then answers. That accounts for the 3080 ms.
10. The agent ends its turn. The coding session runs the queued "told" as a new prompt, and the test fails.

Windows makes it intermittent because the window is the time between steps 2 and 7. On a slow box the press sometimes lands after T1's
filing exits, and sometimes before. Locally, with a fast press, it lands inside the window every time.

**Where the fix belongs:** `chatlog.raise_card` / `chatlog.filing` (`chatlog.py:1685-1686`, `1801-1816`). A card a call holds at
(`held=True`) should get its row and `Held=waits` **in the write that commits its review**, because `store.add_review` already promises this
("A CARD AND ITS CHAT ROW ARE ONE WRITE"). Filing should defer only the *drawing* of a card of many, not the held fact. That also removes the
cross-thread `_FILING` counter, so another task-level `filing` (a press, a set-aside) can no longer swallow a call's deferred raise. A narrower
alternative: `verdicts._pressed` refuses, as "not on his screen yet", a press on a pending card that has no chat row. That would be one
check, and it keeps CLAUDE.md's "a press executes exactly what was shown". Either fix deletes the `_RAISED`/`_FILED` bookkeeping that
exists only for this deferral.

The doc's pointer ("`verdicts.decide`'s `held` read vs. the coding road's waiter registering its row") points at the right line and the
wrong side. The waiter is not late: the row is never written. The coding road is the only place it shows, not the cause.

**The second test (`...waits_at_its_card_for_his_press`)** goes through `/api/tools/run` with `holder` mocked and presses with
`verdicts.decide` directly (no `server` filing). It passes locally in 0.06 s. The CI log carries no stderr for it. Its cause is **not
proven**. The likeliest candidate is the same `_came_of` 3 s spin, plus a wake missed while `presswait.hold` sleeps in `_until_moved`
for a `moved` poke that fired before `was` was read. Run it on Windows with the trace plugin described above before changing anything.

> **Master recheck (`c5d2d2399`).** The coding failure reproduced with an extra prompt even when `_came_of` returned immediately.
> The three-second delay depends on who consumes the event first. The Linux trace shows one interleaving.
> A second wake attempt is distinct from a second external effect. The review-ID route permits an early press,
> but actual exposure on each client was not established. The shell test also failed in an earlier local
> Windows run and passed in the fresh trace. Its join assertion measures completion, not the wake count.

## 3. Open items 1-5 of the doc

### Item 1: "a step that runs long is invisible; nothing records that a call started": PARTLY, and the design is a duplicate

- **WRONG**, "nothing records start".
  - ACP `tool_call` updates are recorded as they arrive, status included (`acpcoding._record` → `codingchat.record_update`, `chatlog.feed`).
  - `conversation.acp_steps` makes the step on the first update (`conversation.py:427-447`).
  - The trace road emits `status: in_progress` (`conversation.py:501`).
  - The chat already draws "label - 25s" for a running step past `WAIT_SAID = 5` s, from the step's own `at` (`website/src/chatStream.js:512-539`).
- **WRONG**, "a call that outlives its deadline should answer in the one shape". It already does: `within` + `late()` (`agenttools.py:1093-1112`)
  answer `not_done` + `next` ("call it again asking for less ..."). That the agent never retried is the agent's choice, and it was told how.
- **CONFIRMED, narrowly.** A call reaching Taskuary over MCP from the Claude CLI pane writes nothing at start. `agenttools.rpc`
  (`agenttools.py:~2404`) only logs. Claude's hooks have no general PreToolUse (`hooks.py:48`, `:298-305`). That is the one road with no
  running row.
- **The design is not the simplest.** A new in-flight table would be a second road for a fact the ACP step already holds. The fix belongs
  in `agenttools.rpc` (or `reply()`, `agenttools.py:2449`, "the one wrapper every road's call ends in"). Feed one `tool_call`
  `in_progress` update at entry and one `completed` update at answer through `chatlog.feed`, as the trace road already does. The chat then
  draws it with no UI change. Before building anything, find out which road the replay's 120 s web search ran on. If it was an ACP road,
  the gap is that its first update was not drawn, and that is a bug, not a missing design.

> **Master recheck (`c5d2d2399`).** A running label needs an eligible step with a timestamp. `reply` has no session or call ID.
> Trace the missing start at the adapter boundary before adding a producer. An unconditional update there can
> duplicate an existing ACP step. A deadline limits waiting, not the lifetime of the worker.

### Item 2: "what Taskuary changed is told only in part": CONFIRMED; the one place exists

- WebM→MP4 happens at `proposals.py:871-874` (`linkedin.as_mp4`).
- Undrawn fields are dropped by `proposals.shown_only` (`:603-608`, applied at `:833`). Its `_hidden` list (`:595-598`) is computed and
  thrown away.
- Connector defaults are filled by `connectorcatalog.with_defaults` (`proposals.py:878-883`). Nothing reports them.
- `card.fact` (`card.py:706-712`) carries true lines on the card. But `agenttools.came()` drops `on_card`, so even those never reach a
  held call's answer.
- **The fix is not a new function.**
  - `proposals.queue` collects the changes (hidden keys, filled defaults, converted file) into the card's one fact list.
  - `agenttools.shaped` (`agenttools.py:1060`), which every card call's answer already passes through, reads it into `done`.
  - That is one road, and it deletes `came()`'s special drop of `on_card`.

> **Master recheck (`c5d2d2399`).** There is no explicit `on_card` deletion in `came`. It reconstructs the answer. `shaped`
> is a serializer, and the bulk branch of `held` may return directly. Cover both result builders.

### Item 3: "who holds the page is not a fact": WRONG premise, wrong fix

- The fact exists. A hand-off is a `page_step` review whose `Hand` JSON keeps tab, site, boot and `closed` (`pagestep.py:31-69`).
  `card_id` finds it after Dismiss.
- His Dismiss is `pagestep.declined` → `browsergate.not_pressed(his=True)` → `_no`: "The owner did not do the step ... they dismissed
  its card. It was NOT done" (`browsergate.py:1798-1802`).
- The `hand_over` call holds at that card (`browserview.py:1134`, `agenttools.held`). On a live turn, the Dismiss **is** that call's
  answer (`_came_of` reads the card's event).
- So "the agent was acting on a page it did not know he had declined" holds only where the call was not held: `holder()` returned None
  because no turn was at work, or the call was a `signin.needs` raise that is not marked by `presswait.raised`. The doc never says which.
  That is a locked-rule-3 bug, if real, not a missing fact.
- **A second stored "holder" fact would be a second road for what `page_step` + `presswait` already say.**
- Fix:
  - Find which raise was not held: `signin.needs` vs `browserview.hand_over`, `browserview.py:1125-1135`.
  - At most, let `browsergate.owner_tabs` (`:1291-1298`) name a tab whose hand-off he dismissed when the gate *refuses* there, so the
    refusal tells the truth.
  - Nothing is added to the agent's words.

> **Master recheck (`c5d2d2399`).** Both branches inside `browserview.hand_over` reach the same raised-card check if a step
> remains. A subsequent attempt alone cannot prove a missing waiter. Also test delayed commands, a refusal
> that the agent heard and retried, and a session timestamp affected by activity on another tab.

### Item 4: bugs

- **4a, held call vs. press**: cause found (§2). The fix belongs in `chatlog.raise_card`/`filing`, not in `verdicts.decide`.
- **4b, Assistant "Opened" drawn by two roads**: **PARTLY.**
  - The rule-checks failure is real: job 151153114908, `scene.covers` FAIL at 1400 px, "the demo offered no link to a task".
  - The two roads are real only when `movedOn()` is true. Then `landed` returns without drawing (`AssistantView.jsx:2162-2166`), but the
    local `receipt("Opened ...")` is still drawn (`:2464-2469`). The words arrive later via `mergeDurableTurns` (`:1645`), pushed at the
    end (`assistantTurns.js:74-75`).
  - When `movedOn()` is false, the order is right (`:2171`).
  - Not shown: that this one path is what failed `scene.covers`.
  - Fix: one road. The server's answer carries the receipt, and the page drops its local `receipt()` for opens (`AssistantView.jsx:2413-2416`).
- **4c, a failed start draws an empty turn**: **PARTLY.**
  - The chat road fills the `starting` row with its failure in one row (`chatlog.failed`, `chatlog.py:1058-1059`). No empty turn there.
  - The queued-start road (`general.py:277-281`, `blackboard.record_failure`, `blackboard.py:448`) adds a separate comment while the row
    reads `starting`, then `unstart` closes it (`turnend.py:188`), and serve drops it (`chatlog.py:548`). So it appears, then goes:
    a finding under §5.
  - Fix: that road fails the `starting` row through `chatlog.failed`, as the chat road does.

### Item 5: "we cannot prove the hand-off cheaply": CONFIRMED as a fact, wrong as a priority

The hand-off is not graded end to end. But §2 shows the stand-in roads already catch a real double-wake that every live surface pressing by
review id can hit. A cheap proof (the stand-in suites run on Linux, plus the trace plugin) found more than a paid replay would. A walk sign-in is
worth making, but it is not first.

## 4. Real gaps the doc misses

1. **The held fact is written after the card is pressable, on every road** (§2). The owner hears nothing wrong, but the agent hears every
   press twice: once as its call's answer, once as a steered or queued "told". The held call's answer is 3 s late and may lack the card's
   event. This breaks rule 3 ("what came of it is that call's answer, and nobody is woken").
2. **A task-level `filing` on one thread swallows another thread's deferred raise** (`chatlog.py:1808-1809`). Any press or set-aside that
   overlaps a call's raise can leave a held card with no `Held=waits` for good. `presswait.hold`'s `_marked` re-marks only while the review is
   still pending.
3. **The rail, the phone and the Assistant press by review id** (`list_reviews`, `store.py`) without the chat row existing. This is how a card
   "not on his screen yet" can be pressed live. CLAUDE.md's "a press executes exactly what was shown" has no guard for "shown" here.
4. **`made_line` is told on 3 occasions, not every turn** (§1). The agent's own outputs are not part of its context on an ordinary turn.
   Under pillar 1, "context as facts", this is a missing fact. The fix belongs in the one place a turn's facts are built
   (`events.take`/`general.prompt_parts`): the line, every turn, on every road. It replaces the three call sites.
5. **A setup wait has no cap and prints one chat line per retry** (§1). The fix belongs in `general.queue_retry` (`general.py:230-250`): say
   it once on the first try, and after the last wait in `RETRY_WAITS` stop and leave the press lit.
6. **`_came_of` spins on a clock** (`agenttools.py:985`, 3 s). It polls for an event that another road may already have consumed. It should
   read the card's state, which it already has from `settled()`, instead of waiting for an event that may never come again.

> **Master recheck (`c5d2d2399`).** The top-level design in the merged document goes further than this trace supports.
> The missing held fact is real. A retry policy, a file inventory and the interpretation of delivery evidence
> are separate concerns. The merged [proof section](browser-agent-gaps.md#how-to-prove-it) maps each CI symptom
> to a test. It includes the reproduced `stopped` variant of seed 31 and a separate cursor lost update.
> Treat the priority order below as historical. Navigation work is parked by the owner.

## 5. Verdict

**The doc needs changes.** One "Already built" row is wrong (`made_line`), one is a duplicate design called a gap (item 1), and one proposes a
new stored fact where one exists (item 3). Its one bug with a test (4a) is misdescribed: two different failures are lumped together, and the
pointer is at the wrong side of the race. The race is the most serious finding and is reproducible today.

### Corrected priority order

1. **Held fact written with the review** (§2, gaps 1-3). It is reproducible, hits every road, and breaks locked rule 3.
   Fix: `chatlog.raise_card`/`chatlog.filing` (`chatlog.py:1685`, `1801-1816`). Guard: `verdicts._pressed` (`verdicts.py:820`).
2. **The second CI failure** (`...waits_at_its_card_for_his_press`). Capture it on Windows with tracing, then fix in `presswait.hold` /
   `agenttools._came_of` (`agenttools.py:985`).
3. **The agent told what its task made, every turn** (gap 4). Fix: the turn's fact builder (`general.prompt_parts` / `events.take`), with
   the three `made_line` callers deleted.
4. **What a door changed, in the call's answer** (item 2). Fix: `proposals.queue` → `agenttools.shaped` (`agenttools.py:1060`).
5. **The Claude-pane tool step at start** (item 1, narrowed). Fix: `agenttools.rpc`/`reply()` feeding `chatlog.feed`. There is no new row.
6. **The Assistant "Opened" receipt, one road** (4b). Fix: `AssistantView.jsx:2413-2416` / `:2464-2469`.
7. **A failed queued start, one row** (4c). Fix: `general.py:277-281` → `chatlog.failed`.
8. **Setup retry said once and capped** (gap 5). Fix: `general.queue_retry` (`general.py:230-250`).
9. **A hand-off whose call was not held** (item 3, narrowed). Fix: find the unheld raise (`signin.needs` vs `browserview.hand_over`,
   `browserview.py:1125-1135`). At most, the gate's refusal on that tab names the dismissed hand-off (`browsergate.owner_tabs`, `:1291`).
10. **A walk sign-in for paid replays** (item 5). Fix: `tools/real_walk.py` setup. This comes last: the stand-in roads plus tracing found more.
