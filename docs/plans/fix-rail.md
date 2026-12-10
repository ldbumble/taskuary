# fix-rail: a rail click that draws, and reads nothing else slows

Branch `fix-rail`, cut from `walk-1210`. Found by reading the code against the walk's numbers; each fix has a test that fails on the
old code. NOT re-walked in real Chrome under load from here - the next walk is the proof. No cache or prefetch was added.

## What was shared, and is not any more

1. **The event loop, by every agent call** (`server.mcp_rpc`, `token_gate`, `_scrubbed`). Each `/api/mcp` call read its task, its
   card's road and its task's whole card line ON the loop before its work went to a thread; the agent middleware read the dock's
   setting there for every request; every answer an agent read was parsed, scrubbed and re-written there. While that runs no
   answer of any route goes out - and nothing is logged, because the time is nobody's endpoint (a request under 5 s logs nothing).
   Now all of it runs on the tools' threads. `tests/test_hook_off_loop.py` (counted: no store read, no scrub, on the loop).
2. **The page's thread pool, by an agent's waiting write** (`_EncodedRoute`). An agent's POST from its shell (`/api/tools/run`, the
   `/api/agent/*` doors) ran on anyio's shared 40 and can wait at its card for days. It is parked on the permits' threads, where
   held MCP calls already were. Same test file.
3. **Every kept setting, by the sync's progress line** (`store.set_setting`). `ingest_status` is a setting written at each phase of
   each arrival; every write let the whole kept table go, so the next `get_setting` anywhere read all ~1,500 rows again. One
   setting written now changes one kept entry. `tests/test_store_hotpaths.py`.
4. **The writer's lock, by each streamed step** (`chatlog.pushed`). A step pushed to the open chat took the lock three times to
   read rows any reader connection has; opens, triage writes and presses queued behind several agents' steps. It reads as every
   plain read does. `tests/test_chatlog.py`.

## The rail click (website/src/taskDetail.js, GeneralWorkspace.jsx)

The click itself draws the row's line at once; what did not arrive for 20 s was its chat. The read store judged a read by windows
counted from when it was ASKED: an open slower than 4 s (`OPEN_FRESH`) was thrown away as it landed and `/conversation` read again
behind it, and a read still out 5 s after a write (`PAINT`) was neither waited for nor drawn. Each write to a task with a read on
its way also let the pointer, the press and the rail start the same open again beside it. Now: windows count from when the read
landed; the chat draws what the open brought, then decides whether to read again; one read of a task is out at a time.
`website/test/taskDetail.test.mjs`.

## Left, with where it lives

- **find_tools waiting behind a card** (14.5 s): `agenttools.in_line` holds every call of a turn, reads too, while a card of its
  task waits. That is locked rule 3 and `tests/contract/test_a_second_call_waits_at_its_own_call_contract.py` ("a read, a command,
  a card of its own - waits at its own call"). Changing it needs the owner's written OK; it is fix-cards' file. It no longer costs
  the page anything (1, 2).
- **The card line is rebuilt on every write to anything** (`cardqueue.fresh` keys on `store._writes`, every table): each held call
  polls it twice a second, and a task's open builds it too. Keying on `read_gen(CARD_TABLES)` alone, or waking a hold by its press
  instead of polling, is fix-cards' (cardqueue, presswait).
- **`funnel.pile` holds one module lock across a full rebuild**, and arrivals force a rebuild per read; every rail, concierge and
  phone read waits on it holding a thread. Not touched: it needs its own counted test.
- **A cold open is still 5-8 requests**, not one: `/open`, POST `/walk/open`, `/api/tasks/N` and `/api/terminals` (TaskPage, after
  a write), `/funnel/pile?force=1` then `/api/concierge` chained on every rail read (AssistantView `loadPile`), `/assistant/seen`.
  Hover also fires a real (non-ahead) open per row crossed. Folding these changes what the page asks and when: asked first.
- **Nothing is logged under 5 s** (`SLOW_REQUEST`), nor a lock wait under 2 s: why the walk saw "no server cause". Left as is.

## Run

`tests/contract`, `tests/processing`, the agent, tool, guard, press and hook suites; `npm test` in `website` (2,143 pass).
