# fix-reads: nothing waits by asking, nothing is read that the screen did not ask for

Branch `fix-reads`, cut from `walk-1210`: the three design flaws `fix-rail` left. No cache or prefetch added; each fix has a test that
fails on the old code. NOT walked in real Chrome or recorded from here - the counts are the tests' own, the next walk is the proof.

## 1. A held call is woken; it no longer looks (presswait, agenttools.in_line, store._poke)
A call held at or behind a card asked twice a second whether it was settled, each ask reading the task's whole card line: twenty held
calls made **390 looks a second**. Every road that settles a card already says so where it is written - `store._poke('task-changed')`,
the page's own wake: his press, his no, his line, a card set aside, the turn's end. A hold waits on that now (`presswait.moved`); a
press's run ending says it too, and a token's press wakes its own waiter.
- `tests/test_every_card_kind.py::test_twenty_held_calls_read_nothing...`: 20 calls behind one card make 0 looks and 0 reads in a second;
  with the beat at 45 s his press answers all 21 at once.
- **Still ticks:** every 0.5 s a held call asks only whether its own turn is on - two attribute reads, no store. A session that dies
  says so nowhere a wait can listen, and the locked contract tests end a turn by flipping that flag.
- **The line's key was NOT narrowed to the card tables, on purpose.** Measured, the line reads `review`, `chatlog`, `setting`, `message`,
  `comment`, `heard`, `route`, `task`; his line greys a card before any `review` write, so a key on `kept`/`review` alone serves the line
  from before it (the 3.3 s stale card of 12-06), and a woken call that read it would sleep for good. With nobody polling, the key's
  breadth costs nothing; the wake lets the kept line go itself.
- **Found by it:** his I'm done on a page step closed its card and only then said what the held call is answered with - the beat had
  hidden it. Noted before the ask closes now (`browsergate._close`), as a sign-in's already was.

## 2. A rail read never waits behind the rail's build (funnel.pile `wait`, server, AssistantView)
`pile` held its lock across a build and every reader queued on it holding a thread. A read that only draws (`wait=False`: the page's
plain GET, the Assistant's day count) is answered at once with the rail last built, under that build's stamps; the build's end emits one
FEED and the page reads the new one. The page sent every live-woken read as `force=1` (= wait); those are plain now.
- `tests/test_funnel.py`: six reads and five arrivals against a build held open all answer before it ends and build nothing; one build
  then serves the next three reads. Through the route, the plain read returns while the forced one waits.
- **Left:** the phone's and concierge's in-process readers still wait - most follow their own write and need a per-caller look.

## 3. A task's open is one read (server.task_open, taskDetail.js, TaskPage, GeneralWorkspace, AssistantView)
| | before | after |
|---|---|---|
| press on a row read ahead | `/walk/open`, `/api/tasks/N`, `/conversation`, `/assistant/seen`, `/api/terminals`, pile, concierge | `/walk/open`, one pile read |
| cold press | `/open`, `/walk/open`, `/api/terminals` x2, pile, concierge | `/open`, the press's `/walk/open`, one pile read |
| pointer across rows | a real open a row, touching its CLI | `/open?ahead=1` for a row not held; no touch |
| rail read a write woke | pile `force=1`, then the Assistant's whole chat | the rail alone, not waiting |

The open's read carries the task's session (`term`); the walk's move is the touch (`seen`); the chat is read when the chat moves.
Deleted: `readTerms`, `keepTerms`, the shared session list. `website/test/taskDetail.test.mjs` (the rail row is a pin on the page's source).
- **Left, each changes what he sees:** the rail's read-ahead (`warmTasks`, his ask of 12-09); `/steps` for a goal task is a second read;
  an Assistant-chat change that says neither `chat-changed` nor `run-tail` shows at the next chained read.

## Run
`tests/contract`, `tests/processing` and every file touching a held call, a page step, the rail's build or an open, 4 workers: 8,846
passed, 4 failed - three pass alone and three times over in their files (load); the fourth, `test_agent_history_search.py::...a_strangers_
line_filed_on_its_task_later`, is red on `walk-1210` itself. Website: 2,145 passed. `taskuary/web` rebuilt, OFL files as they were.
