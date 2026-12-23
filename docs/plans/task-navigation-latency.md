# Task loading and Next/Back latency

Revision 2 · December 23, 2026 · Written by Codex, reviewed and revised by Claude, back to Codex for review. Nothing here is built yet.

**Stop opening output files to list them, make a task with a live agent cheap to open, and find out why one agent search ran for 40 seconds. Then measure again. Change the navigation protocol only if moves are still slow.**

## What changed in this revision

- File reads are one cause, not the main one everywhere. The slowest open of the day spent its time on database reads.
- Limiting the number of file rows will not fix the file cost. The folders checked already stop near 200 rows; opening each file is what costs.
- A task with a live agent has no kept read, so every open of it is a fresh build. The first version did not name this.
- The file list has a correctness bug: it does not show the newest files.
- The walk response and queue changes (old 3 and 5) move to the end, conditional on a new measurement.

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
- The task read around the 10:56 open has 46 output files and 648 comments, so file count does not explain it.
- Three agent tool calls ran 8-40 s inside `agenttools.within`. The longest, `search_tasks`, ran 10:55:48-10:56:29, across the 22.7 s open.

**Not established**

- That the search slowed the open. They overlap; the sampler only saw the waiting thread, not the search's own work.
- Why most Backs are slow. Only one crossed the five-second sampling threshold.
- How much the browser adds. Nothing here measures rendering or queue wait.

## Changes in priority order

### 1. List output files without opening them, newest first

[`_listing`](../../taskuary/outputs.py#L498) builds a full row for each file as it walks. [`row`](../../taskuary/outputs.py#L319) can open the file to sniff text, count lines, read words and measure media. In eight of the largest folders the walk alone took 1-8 ms, for 200-424 rows. The opens are the cost.

`_row` and `as_it_stands` already cache by path, size and modified time. Do not add another cache. The cost is the first read after a restart, a change or an eviction (4,096 rows, 2,048 reads per reader).

- Walk with `scandir` and `stat` only, choose the newest `MAX_FILES`, then build rows for those.
- Build the initial row from name, size and time alone. Fetch `dims`, `lines`, `text` and the sniffed `preview` for files that are drawn.
- **Fix the order.** The walk stops once it holds 200 files and then sorts those, so it returns the first files found, not the newest. In five of the eight folders, 194-200 of the true newest 200 were absent. Most of these folders contain repository clones. A deliverable beside a clone can be left out.
- Choosing the true newest means walking the whole tree. One folder has about 106,000 files, so bound the walk and decide how clones are treated. The owner's rule is that nothing an agent made is hidden by kind, so do not simply skip them silently.

**Risk:** `dims`, `lines` and `text` reserve a card's size before it loads. Deferring them for a file already drawn in the chat would make cards jump, which the owner has ruled out. Files handed over by `show` must keep them on first draw.

### 2. Make a task with a live agent cheap to open

[`_open_name`](../../taskuary/server.py#L3210) returns an empty name while anything on the task is in flight, so `_open_kept` keeps nothing and each open rebuilds task detail and the whole conversation. These are often the tasks the owner moves between.

- Confirm it first: log kept, `same`, or fresh for each move, with the reason a name was empty.
- Reuse the settled part of the transcript and read only the turn at work. `_stood` and `chatlog.stood` already separate the two for polls; extend that road rather than adding one.
- Count repeated `list_comments`, `chatlog._read` and `cardqueue._units` calls within one open, and share them through `readonce`.

**Risk:** the empty name exists because a read kept across a start once said "agent done" while it worked (locked rule 6). Live state, waiting cards and `working` must always be read fresh.

### 3. Find what the long agent calls are doing

- Sample the worker thread in `within`, not only the caller that waits on it. Today's log cannot say where the 40 s went.
- Reproduce `search_tasks` on a copy of the data, then time a task open with and without it running.
- `within` drops the answer at its deadline but leaves the thread running. Check whether timed-out reads pile up.

### 4. Measure the full click

Use the existing press ID to correlate browser and server. Record the click, the predicted destination, the first frame with the correct title and readable conversation, the server's answer and when actions are usable. A highlight, spinner or previous task does not count.

On the server, time the walk operation, task detail, conversation, output listing and encoding separately, including moves under five seconds. Record prediction misses and queue wait. Do not log message text, filenames or file contents.

The server timings needed for 1-3 can land with them. This step does not block those fixes.

### 5. Only if moves are still slow

- **Return a cold move before its detail.** [The walk answer](../../taskuary/server.py#L8115) carries the open because a separate request once queued behind the previous task's media. Compare both with a media-heavy previous task before splitting them. Never add a second request on a warm hit.
- **Keep neighbours ready.** [The prefetch loop](../../website/src/taskDetail.js#L137) is serial, and an entry marked stale by streaming is not treated as fresh. Measure its hit rate for actual destinations before adding concurrency. Never enable Send, Done or approvals from stale state.
- **Queue behaviour.** [`moveGoes`](../../website/src/funnelPile.js#L455) already queues different moves and merges repeated ones. Leave it alone unless queue wait proves to be a real share of the delay. Preserve Next's read effects and Back's no-read behaviour.

## How to verify

1. Replay the same tasks before and after each change on a copy of the real data, plus an isolated fixture: a long conversation, a folder with a repository clone, a live agent, a media-heavy task and a short task. Cover cold start, warm revisit, Next then Back, rapid repeats and a failed request.
2. Repeat the live-agent case with a long search running beside it.
3. Report median and p95 for warm and cold moves separately, with sample sizes. **Proposed target:** p95 below 50 ms for a cached destination on the owner's machine. Cold opens and request volume must not regress.
4. Add deterministic tests: no output file is opened to list a task; the newest file is listed beside a large clone; a live task's second open rereads only what changed; live state is never stale. Extend [large task tests](../../tests/test_big_task_opens_fast.py), [output tests](../../tests/test_task_outputs.py), [task cache tests](../../website/test/taskDetail.test.mjs) and [navigation tests](../../website/test/drawnAtThePress.test.mjs). Keep timing thresholds out of unit tests.
5. Record the screen before and after change 1. No card may change size after it is drawn.

## Questions for Codex

- Which surfaces read `dims`, `lines`, `text` or a sniffed `preview` from a listed file, rather than from one handed over by `show`?
- How should the list treat a repository clone so the walk stays bounded and an agent's own file is never lost?
- For a live task, which parts of the open can be reused safely, and which must be read every time?
- Do you see evidence against this order, especially moving the walk response and queue changes last?
