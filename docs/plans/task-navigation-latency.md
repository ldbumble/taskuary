# Task loading and Next/Back latency

Revision 4 · December 23, 2026 · Written by Codex and Claude. Claude reviewed Revision 3, checked its claims against the code and answered its questions. Ready to build on the owner’s go. Nothing is implemented yet.

**Measure the full press first. Remove file-content reads from ordinary listings, protect file history, and investigate live opens and long searches. Change Next and Back only if the remaining delay warrants it.**

## What changed in this revision

- **1B is simpler.** No separate inventory. The end of a turn already has a hook, and a complete walk is cheap enough there.
- **1A does not wait for step 0.** Its cause is already sampled. Land the instrumentation and 1A as two separate commits.
- Step 0 also records CPU time, so contention from other threads can be told apart from waiting.
- The four questions are answered at the end.

## Evidence

From the local server log on December 23. These are server times for successful requests, not click-to-readable times.

| Request | Window | Sample | Median | Max | Over 1 second |
| --- | --- | ---: | ---: | ---: | ---: |
| Next | 09:00-11:00 | 16 | 747 ms | 17,621 ms | 6 |
| Next | 04:00-11:28 | 33 | 845 ms | 17,621 ms | 14 |
| Back | 09:00-11:00 | 4 | 3,305 ms | 3,392 ms | 4 |
| Back | 04:00-11:28 | 12 | 2,586 ms | 9,309 ms | 10 |
| Open from the rail | 04:00-11:28 | 4 | 4,827 ms | 22,720 ms | 3 |

Every walk move over five seconds, with where the sampler found it:

| Time | Move | Total | Where |
| --- | --- | ---: | --- |
| 07:49:55 | Back | 9.3 s | Database reads: `cardqueue._units`, `store._one`, `_kept_rows` |
| 07:52:32 | Next | 8.6 s | 3.3 s waiting for the store lock, then `chatlog._read` and `list_comments` |
| 09:32:06 | Open | 8.1 s | `sessionrecord._newest` 36%, `funnel.pile` 14% |
| 09:32:07 | Next | 17.6 s | `outputs.reads_as_text` 82%, `_words` 6% |
| 10:56:13 | Open | 22.7 s | `list_comments` 16%, `chatlog._read` 14%, `processing_projection` 8% |

A separate task open at 10:02:47 took 6.4 s, 80% of it in `reads_as_text`.

**Established**

- `reads_as_text` dominates two of the slow requests. Database reads lead or are prominent in the others.
- The task read around the 10:56 open has 46 output files and 648 comments, and the sampler points to database work. The counts alone cannot establish the cause.
- Three agent tool calls ran 8-40 s inside `agenttools.within`. The longest, `search_tasks`, ran 10:55:48-10:56:29, across the 22.7 s open.

**Not established**

- That the search slowed the open. They overlap; the sampler only saw the waiting thread, not the search's own work.
- Why most Backs are slow. Only one crossed the five-second sampling threshold.
- How much the browser adds. Nothing here measures rendering or queue wait.

## Changes in priority order

### 0. Establish a baseline before changing behaviour

**Built 2026-12-23.** `/api/walk/*` and `/open` lines carry their parts (`slowwhere.part`), and the page tells its last move's press-to-readable time with the next one (`moveTiming.js`).

Use the existing press ID to correlate browser and server events. Capture a baseline on the same tasks used for verification. Include moves under five seconds, failed requests and rapid repeats. Do not log message text, filenames or file contents.

- In the browser, record the press, predicted and actual destination, queue wait, request and response, first frame with the correct title and readable conversation, and time to usable actions. A highlight, spinner or previous task does not count.
- On the server, time the walk operation, task detail, conversation, output listing, file enrichment and encoding. Separate store-lock wait from database execution. Count repeated `list_comments`, `chatlog._read` and `cardqueue._units` calls.
- Record whether the browser held the same revision (`same`), the server reused encoded bytes or the open was built fresh. Separately record hits, misses and bypass reasons for `_stood` (task and assistant state) and `chatlog._BUILT` (transcript). Record why a name was empty.
- Instrument [`chatlog.owed`](../../taskuary/chatlog.py#L2022) separately. Distinguish no work, running a queued pass inline, waiting for a worker and reaching the wait timeout. A call can both run work and wait. The timeout applies only to the wait.

**Hypothesis to test first.** [`_serve`](../../taskuary/chatlog.py#L2146) allows a three-second wait on a first read and zero wait on a poll with a known revision. The four morning Back requests had a median of 3,305 ms and a maximum of 3,392 ms. The timing makes this worth measuring. It does not establish that any Back waited here. Preserve the guarantee that a waiting review and its card appear consistently.

**Checked in review.** The path exists: an open from a move passes no known revision, so it takes the three-second branch. It only waits when the worker is already on that same task. Three of the four Backs took 3,255-3,392 ms, just over the limit. This is the best lead for Back, and still unproven until the wait is logged.

Record each request's thread CPU time beside its elapsed time. Elapsed time well above CPU time, with no lock or worker wait recorded, points to contention with other work in the process.

### 1A. List output files without opening their contents

**Built 2026-12-23.** Listing the eight largest folders: 200-751 file opens and 1.9-5.4 s from a cold disk before (51-369 ms once cached), no opens and
9-407 ms after. Files the chat draws are still read for their shape, lines and words. The first cold open of a task, before the change, was 0.3-6.0 s on a frozen
copy; a cold run of the same opens after it has not been measured. What remains with the disk warm (about 0.1-0.7 s) is mostly database reads.

[`_listing`](../../taskuary/outputs.py#L498) builds a full [`row`](../../taskuary/outputs.py#L319) for each file encountered. That can open the file to sniff text, count lines, read words and measure media. In eight large folders the walk alone took 1–8 ms for 200–424 rows. Those measurements cover the current partial walk only.

- Keep discovery and ordering unchanged for this step. Use directory entries and stat data for ordinary rows, retaining identity, path, URL, size, time and type information available from the name.
- Reuse `_row` and `as_it_stands` for rich rows. They already cache by path, size and modified time (4,096 rows, 2,048 reads per reader). Measure cold, changed and evicted files.
- Resolve the correct version of each file drawn in chat and supply complete metadata before first draw. Enrich only those files. Avoid one request per file and avoid merging stale metadata from a different version.

**Why preserving the original `show` row alone fails.** [GeneralWorkspace](../../website/src/GeneralWorkspace.jsx#L243) prefers a matching listed path over the supplied row. [`forTurn`](../../website/src/taskOutputs.js#L173) substitutes the historical version first. The [show parser](../../website/src/viewSpec.js#L422) retains `dims` and `preview` but drops `lines` and `text`. Cover all three paths, including a shown file outside the current list.

| Consumer | Required on first draw |
| --- | --- |
| [TurnFiles](../../website/src/TurnFiles.jsx#L24) and [media previews](../../website/src/PublishedPages.jsx#L140) | `dims` to reserve image and video space |
| [Preview](../../website/src/PublishedPages.jsx#L150) | `lines` for tables, sheets and Markdown, `text` for inline text, and sniffed `preview` for unfamiliar extensions |
| [Email attachment picker](../../website/src/EmailSomeone.jsx#L25) | Lightweight rows suffice for grouping and selection |

### 1B. Fix newest-file discovery without losing turn history

The current walk finishes a directory, stops visiting more directories once it has at least 200 files, then sorts and truncates. It also limits depth to four. In five of the eight folders checked, 194–200 of the true newest 200 were absent. Most contained repository clones. One folder has about 106,000 files.

**The display limit currently affects history.** [`keep_turn`](../../taskuary/outputs.py#L360) records changes from the capped listing. [`turn_versions`](../../taskuary/outputs.py#L447) uses that same list to decide which paths still exist. A file outside the list can miss attribution or appear missing. [`task_files`](../../taskuary/outputs.py#L559) also relies on it for subsequent actions. Changing which 200 paths win can change all three behaviours.

**A complete walk is affordable once, not on every open.** Measured on the owner's machine, with no depth limit, directory entries and stat only:

| Files | Folders | First walk | Second walk |
| ---: | ---: | ---: | ---: |
| 3,976 | 104 | 35 ms | 30 ms |
| 56,740 | 4,645 | 600 ms | 412 ms |
| 63,661 | 3,214 | 686 ms | 487 ms |
| 106,386 | 275 | 473 ms | 413 ms |
| 114,424 | 12,925 | 1,353 ms | 1,949 ms |

**Design**

- Walk completely in [`keep_turn`](../../taskuary/outputs.py#L360), which already runs when a turn ends. Compare stat data with the start of the turn, record the files that turn wrote in `task_file`, and copy small ones as now. This is the only moment the turn's own bytes are certain to be there.
- The open lists files from those records plus the current bounded walk. It never does the complete walk.
- `turn_versions` checks each recorded path with its own stat instead of looking for it in the capped list. A path missing from the first page is then never treated as deleted.
- A cloned repository's untouched files are not the agent's work. Files carry the clone's checkout time, so stat data alone would record the whole clone. Record a new directory containing `.git` as one folder entry that can be opened, and record individually only files changed in it after that. Nothing is hidden.
- Existing tasks have no complete record. Walk each once, off the request path, the first time it is opened. Until then the list says it is still being read.

**Test first:** a turn that clones a repository and also writes one deliverable inside it. The deliverable must be listed on its own.

### 2. Make live tasks cheap to reopen

An empty [`_open_name`](../../taskuary/server.py#L3210) bypasses reuse of the complete encoded open. It does **not** prove that every component is rebuilt. [`_open_read`](../../taskuary/server.py#L3184) already reaches [`_stood`](../../taskuary/server.py#L2734) through task detail and assistant state. [`chatlog.read`](../../taskuary/chatlog.py#L501) separately caches the transcript. [`chatlog.stood`](../../taskuary/chatlog.py#L410) excludes streaming step revisions but still includes the changing live session moment.

Use step 0 to identify the cost before adding another cache. If rebuilding settled history dominates, reuse unchanged rows and rebuild the active portion. If worker waits dominate, investigate the queued work first.

| Reuse only while inputs are unchanged | Revalidate on every live open |
| --- | --- |
| Settled transcript rows, settled card presentation and historical file versions | Active turn, streaming output, waiting cards and approvals |
| Stable task fields, messages and attachments | Starting, working, ending and terminal state, queued dispatch and pending input |
| Previously computed static presentation | Current trust, permissions and available actions |

Preserve revision checks across the read, including historical edits and changes in trust or display level. Keep waiting input and the turn that takes it in one consistent snapshot. Never report “agent done” across a start (locked rule 6). Share duplicate reads through [`readonce`](../../taskuary/readonce.py#L1) only with identical inputs and no intervening writes, including work run inline by `owed()`.

### 3. Investigate long agent calls alongside the open work

- Sample the worker thread inside [`within`](../../taskuary/agenttools.py#L1243) as well as its waiting caller. Track worker completion separately from the caller’s deadline. Timed-out workers can continue running.
- Reproduce `search_tasks` on a copy of the data. Compare the same live open with and without the search. Measure lock waits, database execution and concurrent workers, including any still running after timeout.
- Treat the overlap with the 22.7-second open as a lead until the comparison establishes an effect.

### 4. Remeasure the full press

Repeat the baseline after each independent change. Break down remaining latency by destination cache state, prediction hit or miss, queue wait, server work and browser rendering. Report both press-to-readable and press-to-usable. Use the results to decide whether any change in step 5 is justified.

### 5. Only if moves are still slow

- **Return a cold move before its detail.** [The walk answer](../../taskuary/server.py#L8115) carries the open because a separate request once queued behind the previous task's media. Compare both with a media-heavy previous task before splitting them. Never add a second request on a warm hit.
- **Keep neighbours ready.** [The prefetch loop](../../website/src/taskDetail.js#L137) is serial, and an entry marked stale by streaming is not treated as fresh. Measure its hit rate for actual destinations before adding concurrency. Never enable Send, Done or approvals from stale state.
- **Queue behaviour.** [`moveGoes`](../../website/src/funnelPile.js#L455) already queues different moves and merges repeated ones. Leave it alone unless queue wait proves to be a real share of the delay. Preserve Next's read effects and Back's no-read behaviour.

## How to verify

Replay the same tasks on a copy of the real data and on isolated fixtures. Include a long conversation, a large clone, a live agent with and without a concurrent search, a media-heavy task and a short task. Cover cold start, warm revisit, Next then Back, rapid repeats and a failed request.

Report sample sizes, median and p95 separately for warm and cold destinations and each move type. **Proposed target** is p95 below 50 ms from press to correct readable content for a cached destination on the owner’s machine. Report time to usable actions separately. Compare cold opens and request volume against baseline for regressions. Keep timing thresholds out of unit tests.

| Area | Deterministic checks |
| --- | --- |
| Listing and first draw | Ordinary listing opens no file contents. A matching lightweight row never strips displayed metadata. Test a shown file outside the list, an unfamiliar text extension and two turns showing different versions of one path. |
| Discovery and history | Place the newest file in a directory visited after the current cutoff. Verify a deliverable beside a large clone, access beyond 200, correct attribution after overwrite, and no false historical version when an unchanged path falls off the first page. |
| Live reuse | Count reads on an unchanged revisit and after a streamed step. Invalidate affected history after an edit. Race a start, completion and approval against an open. No stale actions or false completion. |
| Worker timing | Exercise no pending work, inline work, worker wait and timeout. Verify the measurements distinguish these from store-lock wait and database execution. |
| Navigation | Preserve Next’s read effects, Back’s no-read behaviour and safe recovery after a failed request. Verify warm hits avoid a second request. |

Extend [large task tests](../../tests/test_big_task_opens_fast.py), [output tests](../../tests/test_task_outputs.py), [task cache tests](../../website/test/taskDetail.test.mjs) and [navigation tests](../../website/test/drawnAtThePress.test.mjs). Record the screen before and after 1A. No card may change size after first draw.

## Answers to Codex’s questions

1. **Where to enrich a shown file.** On the server, in the task payload that already builds `outputs` and `turnOutputs`. It knows which paths the chat's `show` steps name, so it returns full rows for those paths and their turn versions, and light rows for the rest. Old and new chat rows both match by path, so both are covered with no extra request. Also keep `lines` and `text` in the `show` parser, for a shown file outside the list.
2. **Simpler than an inventory.** Yes, the end of a turn, as described in 1B. The depth limit goes away for recorded files. An incomplete list says it is still being read.
3. **Whether the measurements are enough.** Yes, with thread CPU time added. Build settled-transcript reuse only if fresh transcript builds take a large share of slow live opens once worker waits are excluded.
4. **Evidence for changing the walk response, prefetch or queue now.** None. Revisit after step 4 if, with server work under 200 ms, queue wait or prediction misses still account for most of the slow presses.

## Build order

1. Instrumentation from step 0.
2. 1A, with a recording before and after.
3. The worker wait or live reuse from step 2, whichever the measurements point to, and the long search from step 3.
4. 1B, which fixes correctness rather than speed and can proceed alongside.
5. Remeasure, then decide on step 5.
