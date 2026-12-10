# fix-load: the first screen is asked once (branch `fix-load`, cut from `walk-1210`, 2026-12-10)

**Found** by loading the demo world (22 task rows, agents at work) in Chromium through the real server and logging every request and socket
frame, then counting statements on the filled home (`tests/processing`). The server's side of a load is small: the 17 reads of the first
screen run **53 statements** together. The load was slow because the PAGE asked each of them twice and read rows ahead beside them.

| at load (same page, same home) | before | after |
|---|---|---|
| requests in the first 8 s | 59 | 49 |
| ...that are not a row read ahead | 37 | 27 |
| asked twice: rail, chat, bell, capabilities, runs, meeting alert, sync status | 7 (chat x4, rail x2-3) | 0 |
| rows read ahead beside the first screen's reads (350 ms each there, 20 alone) | 2, then all 22 let go and read again | 0; each once, after |

## The design causes, and what changed
1. **The socket's hello sent every read round again** (`live.js`, `live.py`, `main.jsx`). The socket was opened by the first listener to
   mount, after its own read, and its hello carried no stamp - so each listener took it as "everything moved": rail, chat, bell,
   capabilities, runs, since, and every row held ahead was let go. Now the socket is up before the page reads, the hello says the newest
   write as it came up, and once the reads on their way are back a hello no later than the oldest of them wakes nobody
   (`liveSeq.oldestRead`: every answer's `X-Taskuary-Seq`, and the stamp of the rail `index.html` asks first). A socket that comes BACK
   wakes all, as before. No cache: the stamps were already on every answer.
2. **The chat was read twice at mount** (`AssistantView`): `loadState`, and again behind the rail's read, waiting for the rail first.
3. **Rows were read ahead in the first screen's own beat** (`taskDetail.pump`, `wrote.rested`): the read-ahead starts once nothing the
   screen asked for is on its way. Next's row goes by the same road, first (`warmTasks([nextTid, ...])`); its own effect is deleted.

## Tests (each fails on the old source)
- `website/test/live.test.mjs`: the first hello, covered / an older read / the rail not back / unstamped / a socket back; held in `main.jsx`.
- `website/test/taskDetail.test.mjs`: nothing read ahead while a read is out; the first row as the last lands.
- `tests/test_live.py`: the hello is stamped. `tests/processing/test_load_reads_once.py`: the first screen's 17 reads, under 70 statements
  (a pin for what is right today - it passes on the old code).
- Run: website `node --test` 2,153 pass; `tests/contract` + lock + live 1,081; the 22 Python files that pin the page or its bundle 556.

## Left - each changes what he sees or presses, so asked first
- **The read-ahead itself** (his ask of 12-09) is still one `/open?ahead=1` per rail row, and a write that names no task lets all of them
  go: on a home with arrivals every few seconds it never rests. One read for the rows, or none, changes what a first click draws.
- **17 requests for one screen.** `/api/setup` and `/api/setup/first-run` are one state; `/api/demo`, `/api/build`, `/api/whoami`,
  `/api/agents`, `/api/capabilities` are facts of the install that could ride one answer. `/api/runs/live` and `/api/calendar/upcoming`
  feed only toasts. Folding them is a new route and a new shape for six components.
- **Server** (read, not changed): `/api/concierge` warms the Assistant's CLI on a GET; `/api/problems` writes on a read; `/open` waits up
  to 3 s on the chat's worker (`chatlog.written`) - fix-foot's and fix-state's files.
- NOT walked on a real home under load: drawn-in-ms on the demo is ~0.5 s before and after (the bundle), so the proof is the next walk.
