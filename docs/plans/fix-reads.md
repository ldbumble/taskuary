# fix-reads: nothing waits by asking, nothing is read that the screen did not ask for

Branch `fix-reads`, cut from `walk-1210`; the three design flaws `fix-rail` left. No cache or prefetch was added. Each fix has a test
that fails on the old code. NOT walked in real Chrome or recorded from here: the counts below are the tests' own, the next walk is the proof.

## 1. A held call is woken; it no longer looks (presswait, agenttools.in_line, store._poke)

A call held at its card, or behind one, asked twice a second whether the card was settled, and each ask read the task's whole card line:
twenty held calls made **390 looks a second** for as long as he took. Every road that settles a card already says so once, where it is
written - `store._poke('task-changed')`, the page's own wake: his press, his no, his line, a card set aside or taken back, the turn's end.
A hold now waits on that (`presswait.moved`), a press's run ending says it too (verdicts), and a token's press wakes its own waiter.
- `tests/test_every_card_kind.py::test_twenty_held_calls_read_nothing...`: 20 calls behind one card make 0 looks and 0 reads in a second;
  with the beat set to 45 s his press answers all 21 at once.
- **What still ticks:** each held call asks, every 0.5 s, only whether its own turn is still on - two attribute reads, no store. A session
  that dies says so nowhere a wait can listen, and the locked contract tests end a turn by flipping that flag.
- **The line's key was NOT narrowed to the card tables, on purpose.** Measured: the line reads `review`, `chatlog`, `setting`, `message`,
  `comment`, `heard`, `route`, `task`. His line moves it (a card greys) before any `review` write, so a key on `kept`/`review` alone serves
  the line from before it - the 3.3 s stale card of 12-06 again, and a woken call that read it would sleep for good. With nobody polling,
  the key's breadth costs nothing: the line is built when a page or a woken call reads it. The wake lets the kept line go itself.
- **Found by it:** his I'm done on a page step closed the card and only then said what the held call is answered with; the half-second
  beat had hidden it. Noted before the ask closes now (`browsergate._close`), as a sign-in's already was.

## 2. A rail read never waits behind the rail's build (funnel.pile `wait`, server, AssistantView)

`pile` held its lock across the whole build and every reader queued on it holding a thread. A read that only draws (`wait=False`: the
page's plain GET, the Assistant's day count) is answered at once with the rail last built, under that build's own stamps; the build's
end emits one FEED and the page reads the new one. The page sent every live-woken read as `force=1` (= wait); those are plain now.
- `tests/test_funnel.py`: six reads and five arrivals against a build held open all answer before it ends and build nothing; one build
  then serves the next three reads. Through the route: the plain read returns while the forced one waits for the build.
- **Left:** the phone's and the concierge's in-process readers still wait - most follow their own write in the same turn and need a
  per-caller look. A forced read (his own press) waits, as it must.

## 3. A task's open is one read (server.task_open, taskDetail.js, TaskPage, GeneralWorkspace, AssistantView)

| | before | after |
|---|---|---|
| press on a row the rail read ahead | `/walk/open`, `/api/tasks/N`, `/conversation`, `/assistant/seen`, `/api/terminals`, pile then concierge | `/walk/open`, then one pile read |
| cold press | `/open`, `/walk/open`, `/api/terminals` x2, pile then concierge | one `/open` and the press's `/walk/open`, then one pile read |
| pointer across rows | a real open a row, touching its CLI | `/open?ahead=1` for a row not held; no touch |
| rail read a write woke | pile `force=1`, then the Assistant's whole chat | the rail alone, not waiting |

The open's read carries the task's session (`term`), so the page no longer lists every session; the walk's move is the touch
(`seen`); the chat is read when the chat moves. Deleted: `readTerms`, `keepTerms`, the shared session list. `website/test/taskDetail.test.mjs`.
- **Left, each would change what he sees:** the rail's read-ahead of rows (`warmTasks`, his ask of 12-09); `/steps` for a goal task is a
  second read; an Assistant-chat change that says neither `chat-changed` nor `run-tail` shows at the next chained read.
- The rail-read row is pinned on the page's source: `AssistantView` does not mount under node.

## Run

`tests/contract`, `tests/processing` and every file that touches a held call, a page step, the rail's build or a task's open, 4 workers:
8,846 passed, 4 failed. Three of the four pass alone and three times over in their files (load, as on the base's parallel runs). The
fourth, `tests/test_agent_history_search.py::...a_strangers_line_filed_on_its_task_later`, is red on `walk-1210` itself. Website
`npm test`: 2,145 passed. `taskuary/web` rebuilt, the two OFL files as they were. No contract test and no bound was touched.
