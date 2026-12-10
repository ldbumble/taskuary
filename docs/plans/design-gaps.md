# Design gaps after card-row (2026-12-10)

Fresh review of `origin/card-row` at `fa8fb4ff7` (newer than master); line numbers are that commit's. Read only, no product code changed. Paths are under `taskuary/` and `website/src/`. **Measured** = run here (statement traces through the real routes on the count tests' desk fixture; the Boot experiment on a scratch store). Everything else was read in code; what was not checked says so. Ranked by how much he feels it. card-row did what it said for the link (call <-> card, by key, no clock; `_WOKEN`, `_ON`, `heldAt` are gone). What is below is what still stands.

### 1. Any second process that opens the database ends every live wait (new on card-row)
- **Fact decided twice:** "which process waits" is `Boot`, and `SQLiteStore.__init__` marks every `waits` of another boot `gone`, unconditionally (`store.py:1535`). Every `taskuary` command that opens the store is another boot: `cli.py:142, 650, 731, 742`, `testing.py:393`. Measured: process A writes `waits`, process B opens the file, A reads `gone`, `cardrow.holding` False. The waiter never re-marks (`presswait.py:146`).
- **He sees** (read, not run end to end): an agent truly waiting at his card, his press read as "no call waits" (`verdicts.py:743`), so the agent is woken while its call is also answered - told twice; the turn drawn working over a waiting card (`chatlog.py:1881, 1986`).
- **Fix:** only the server's startup marks old boots (`server.py:50` calls `cardrow.boot`); the store's constructor never does. +6 -3.
- **Test:** a call held on the server's store; a second `SQLiteStore` on the same file under another boot id; `cardrow.holding` stays true and one press tells the agent once.

### 2. The page keeps about ten caches of one task and guesses every press
- **Roads:** three routes each with its own rev (`taskDetail.js:40`, `TaskPage.jsx:771`, `GeneralWorkspace.jsx:341`), arbitrated by when-asked (`chatStream.js:452, 457, 263`, `cardView.js:82`, `chatRows.js:19`, `taskLifecycle.js:26`). A press is guessed (`ReviewDecision.jsx:321, 352`), then re-read four ways (`TaskPage.jsx:2323`, plus the push's re-reads). `withMine` invents a turn and greys cards by a clock of one second (`chatStream.js:469-477`). Card state rules are copied from `card.py` (`cardView.js:10-43`, `cardNodes.js:18-28`); a served pending card can still draw nothing (`GeneralWorkspace.jsx:568, 592`). "It never finished." is still a page guess (`chatStream.js:23-26`). Two press implementations (`ReviewDecision.jsx:318, 787`).
- **He sees:** a card lit then greyed, standing twice for a beat, header and chat disagreeing, a waiting state with no button.
- **Fix:** the server serves one `{rows, state, rev}` per task; the row names its component and whether it waits; one client store replaced only by a higher rev; every press and line answers with its rows. Delete the arbiters, `withMine`, `patchSteps`, `grown`, `cardNodes`, `built`, the second press. About +260 -1,300.
- **Test:** reads fed out of order draw the highest rev; every served pending row renders one lit button; approve is 1 POST and 0 GETs.

### 3. The common presses are slow, and most have no count (measured, request thread)
- **Counts:** Next 144-146 statements and 7 commits (369 when the rail is rebuilt), then the page's `/open` adds 81; Back 127 / 6; Send 133 with the network send on the request thread (`verdicts.py:506`); Approve 64; Dismiss 38; a line 53-64; **a poll that changed nothing 28** (`server.py:3073` builds the whole payload before comparing names; the test file records it was 2 on 12-03). Open can wait up to 3 s on one global worker thread (`chatlog.py:1960, 1827, 1800`). A press re-reads the review 5-6 times and its card row 5 (`cardrow.py:45, 58-61`). Every Dismiss bumps the global `trust` generation, so every open chat's next poll is a full serve (`store.py:237`, `chatlog.py:353`).
- **Fix:** `railwalk` in one `one_write`, the open carried in the walk's answer; the poll returns on `chatlog.stamp` alone; `_pressed` reads review and card row once; delete `written`/`_unput`. About +65 -140.
- **Tests (none exist for Next/Back, Dismiss, the poll, `/open`):** Next is 1 commit and under 90 statements; an unchanged poll is at most 3; open returns with the worker stalled; a dismiss moves no other chat's name.

### 4. The card row still has two writers, and "a card waits" three stored sources
- **Fact:** `chatlog.raise_card` (:1644) writes an agent's card; the worker `_advance` (:1500-1615) still writes, re-keys and deletes card rows, places its own by a whole-second clock (`_turn_at` :1756), and settles a pressed card after the response (measured: `View` and `kept` written on the worker thread). `add_review` is not one write: review insert, card row and `Held` are separate commits (`store.py:6242-6248`). Readers split across review `Status` (`card.py:197, 616`, `store.py:6477`, `taskstate.py:403`), chat `State` (`cardrow.py:85`) and memory (`presswait.py:87-101`, `general.py:3486`, the `_W` token in `shellgate.py:766, 1186-1281`). "Woken once" is still an audit read (`verdicts.py:812-828`); `cardrow.answer`'s return is thrown away (`verdicts.py:764`) and a held card's `answered` is written by the leaving thread, outside the press's write (`presswait.py:82-84`).
- **He sees:** a card landing a beat late or in the wrong turn; a pill saying "ready to send" over a greyed card; after a crash between press and wake, an agent never told.
- **Fix:** every `add_review` writes its row (pending or queued) inside `one_write`; the press writes `answered` and settles the row in its own write and wakes only if it read `gone`; `_advance` shrinks to "promote the next queued"; `cardrow.waiting`/`holding` are the only readers. Delete `waits_press`, `_waiting_on_owner`, `written_past`, `call_waits`, the `:1986` fork, `told`'s audit read, `turnend.hold/release/mirror/held`. About +130 -520; the mirror needs his OK for the lock.
- **Test:** the invariant test asserts all readers agree after every step; no card row is written off the raising or pressing thread; press, kill, reboot gives exactly one wake.

### 5. Taskuary still ends, starts and speaks for turns
- **Fact:** the worker closes a live turn `done` from a guess of the session's `busy` (`chatlog.rest` :1915-1929, `_at_work` :1855); about ten functions answer "at work" (`general.py:3471-3552`, `taskstate.py:483, 491`, `chatlog.py:1855, 2071-2087`). A turn's end parses the agent's words for marks and raises asks, and raises a sign-in nobody asked for (`turnend.py:23-41`, `handraise.py:24-46`). Sessions without tools are told how in up to six paragraphs and their prose is regex-parsed into cards (`general.py:1828-1841, 3209-3282`, `selfclose.py:317-470`). `retry_turn` starts a turn on Taskuary's own words (`general.py:262-273`). Side models: the report and its outcome (`wrapup.py:22-48`), a reply draft (`server.py:5784`, `responder.py:592, 686`), a check-back the agent never set (`sentjudge.py:102-103`).
- **He sees:** a turn read done while it works, a question appearing after the answer with no card row, a draft no agent wrote.
- **Fix:** one `chatlog_task.State`, written by turn begin/end and card raise/press, read by all; `ask_owner` and `hand_over` are the only ask roads; the report is the agent's last words. Delete the marker road, `rest`'s close, `handraise.py`, the turn-end sign-in. About +80 -1,300. Removing the reply draft and the retry changes what he sees: ask first.
- **Test:** a turn ending on marker text or a password page raises nothing and reads done; the invariant I3 (header equals chat) on every step.

### 6. A bulk run is a thread and a settings blob
- **Fact:** the run is a daemon thread (`bulkcard.py:137`), its progress one JSON setting rewritten per item (:48-50, 121), "cut by a restart" a third boot id (:19, 35). Nothing at startup tells the agent of a cut run; a second press resets the counts (:95). No double send: per-item claims are stored (`verdicts.py:236-248`). List or tabs is guessed at read from the rows' types (`cardqueue.py:306-308`) after `networks` is rewritten to `items` (`agenttools.py:1194`), so mixed `items` become tabs. Membership of a card is decided in about eight places (`chatlog.py:1543, 1587, 1661, 2002`, `cardrow.py:25`, `cardqueue.py:172-208`). The press is O(N squared) (`bulkcard.py:99, 104, 120`), the page polls each second and re-reads the task each tick (`BulkCard.jsx:27-33`); unticked rows live only in the page (:23).
- **He sees:** "80 of 200, stopped", an agent that hears nothing of the 80, then "120 items".
- **Fix:** the run's state and `form` on the card row, each item's result its own review row, progress a count pushed per item; startup marks a cut run and files one event. Delete the blob, `bulkcard.BOOT`, `is_set`. About +60 -200.
- **Test:** 5 items, reboot after 2: stopped, one event naming 2, the next run's answer names all 5; statements per item equal for 10 and 200.

### 7. A new mail reaches the agent by six roads and five queues
- **Fact:** `general.to_agent` is called the one road (`general.py:1081`), yet `ingest.py:2817, 2921, 3016, 3701` and `checkback.py:96` start sessions themselves; three gates re-decide (`ingest.py:2414, 2438, 2962`) and all need triage's `intent == 'task'` (:2425, 2443), so a follow-up read as FYI never reaches a working agent. A line waiting for a busy session is a memory list and a thread asleep on `busy` (:2829-2847).
- **He sees:** "Passed to the agent - its next turn" written, a restart, and nothing runs.
- **Fix:** an arrival is one event row and one call to `to_agent`, which picks told, queued or started from the stored dispatch row. Delete `_PASSING`, the wait loop, the three gates' intent test. About +80 -500.
- **Test:** two mails in one poll during a turn, restart before it ends: one turn starts, carrying both.

### 8. The stream is keyed by list place and a memory memo; words have two writers
- **Fact:** a CLI log's steps are `log:{i}`, memoised in process memory before the write, the error swallowed (`chatlog.py:399-423`); a card finds its call as "the newest open one" (:278-295); the agent's words are written by the stream and again by the filed answer, merged by text diff (:677-752). This is fresh-design step 3, not built.
- **Fix:** one feed per session with a stored cursor, rows keyed by the CLI's own tool-call id (`sessionrecord.py:218`). About +160 -380. **Test:** kill mid-log and replay equals the unbroken run; two open calls, the older raises.

### 9. Smaller, same shape
- A hand-off is four records, two in memory (`browsergate.py:1664, 1813`; `pagestep.py:39-77`): after a restart "I'm done" can wake twice. One `page_step` card row, `Held` is the once. +80 -200.
- A browser post's state is JSON in `review.FinalText`, found by `LIKE` (`cardqueue.py:55-83`, `sitepost.py:144`). One column. +40 -90.
- The stranger hold is a tag and a judged row with a memo (`ingest.py:2614`, `origin.py:349-441`); Trust's start is six branches in the route (`server.py:2579-2613`), and with origin still `stranger` it starts nothing and says nothing (:2480-2484; whether the page shows why was not checked).
- Which turn made a file is an mtime guess (`outputs.py:358-360, 459`). One `task_file` row. +90 -220.
- The gate's sequence is written twice (`gate.py:72-79, 325-345`); a rule's kind is matched from display words (`shellgate.py:53-56`).

## Fix next
**Gap 1**, before card-row is merged: six lines, and until it lands the row that every surface now trusts can be falsified by any `taskuary` command an agent runs. Then gap 3's poll and Next (small, measured, felt on every press), then gap 4.

## Dead or duplicate, deletable outright
- No product callers (grep): `general.earlier` (`general.py:1426`); `chatlog.missing` (:2041, tests only); `turnend.held` (:314, one test); `cardrow.boot` (:73, same UPDATE as `store.py:1535`); `browserview.HINT` (:1830); `bulkcard.BOOT` (:19, a third boot id); `presswait.holding`'s `at=None` branch (:93-95, tests only).
- Client, no users in `website/src`: `flowBreaks` (`chatStream.js:491`), `completionLine`, `completionFact`, `timelinePhases` (`taskLifecycle.js:80, 88, 219`), `replyEnvelope`, `sendBlockLine` (`sendState.js:16, 42`), `forgetStatuses` (`railStatus.js:82`).
- `'earlier': []` in the chat payload (`server.py:2998`); `scopes.DEFAULT_SCOPE` (an empty table, `scopes.py:178, 296`).
- `docs/plans/card-row.md` still has `DELETED_LIST`, `NET_COUNT`, `INVARIANT_RESULTS`, `LEFT_LIST` unfilled.
- Not covered: `signin.py`'s six memory tables, the sandbox files, memory's readers, the count of background timers.
