# Plan check: do the six gap branches fix what he feels? (2026-12-10)

Adversarial review of `design-gaps.md` against `origin/card-row` at `b4d28ce`. **Run** = executed here through the real routes and functions; **grep** = exact call-site count; **read** = code only. No product code changed.

## Verdict: change the plan
1. **Done and Back are slow for reasons gap-speed does not touch.** Statements are ~3 ms of a 60 ms Next (run). The seconds are the agent's stop done inside the press under the walk's lock, the rail rebuilt inside presses, and a fixed 900 ms wait on the page. Done is not in the plan at all.
2. **Gap 4 has no owner.** The six briefs are gaps 2, 3, 5+8, 6, 7, 9. Gap 4 (one writer of the card row, `cardrow.waiting` the only reader) is the fact page, turns and speed build on. (Gap 1 is already fixed: only `server.py:52` calls `cardrow.boot` - grep.)
3. **"Drafted a reply, nothing happens" is a server bug the plan does not name** (run): a perfect page would still show it.
4. **A third press road the plan never mentions** (`pressroad.py`), and 17 press call sites on the page, not 2.

## Symptom 2 - Approve/Send: plan fixes it PARTLY
gap-page's claims about the page all check out (read). What it misses:
- **F1, run: a card no call raised lives only as a review row until the worker writes its chat row, and the worker dies on one error.** `chatlog._soon_loop` (`chatlog.py:1811-1826`) is try/finally with no except; the job is already popped (`_take` :1809). With `_advance` made to raise once and one reply review added: 3 reads over 3 s gave review `pending`, header `on_you: True, state: 'approve'`, served cards `[]`, `cardrow.waiting` False. Nothing re-queues it. Producers' card writes are also wrapped by `_safe` (`chatlog.py:559-566`): an exception is a log line and no card.
- **F2, run: header and chat read different sources.** Header = `card.waiting` off review rows (`taskstate.py:138`); chat = chat rows. Same run: header says approve, chat has no card. This is card-row's red seed 16, still red.
- **F3, run: the card worker holds the store's one lock for its whole pass** (`chatlog.py:1924`, `catch_up` :378). A pass stalled 8 s made a write on another thread wait 8.0 s and `GET /conversation` after a press take 8006 ms ("store.lock wait 8.0s, ran 0.0s", at `chatlog.py:353 stamp`). The lock is global: a pass on any task blocks every task's read.
- **The press answer carries no rows** (`server.py:5733-5738`: ok/status/sent/delivery/view), so every press must re-read, behind F3.
- **A press can redraft instead of sending**: a side model inside the press (`server.py:5786-5789`), answering `ok: False, stale`, errors swallowed (:5790). gap-turns' "remove reply drafts" does not name this call.
- **`pressroad.py` (65 lines) + `pressRoad.js` + `press.js`** (`server.py:450-476, 717-721, 12168`): a press not answered in 0.05 s returns 202 `working`; its result lives in a memory map `_late` and arrives by push or a poll; a timeout is `unknown` and "the card reads the review again". Gap 2's test "approve is 1 POST and 0 GETs" cannot hold while it stands.
- **"It never finished."** is one page guess (`chatStream.js:26`), gone only if a step's end state is stored and served.
- **Words cut:** fixed slices nobody owns - `general.py:2608-2610` ([:1600], [:6000]), `turnend.py:28, 63` ([:4000]), `chatlog.py:1076` ([-2000:]); the filed answer is skipped whole if any step has `took` (`chatlog.py:724-733`; gap 8 replaces the diff).
- **The page still decides, after gap-page as briefed** (read/grep): `noteRead`/`NEWEST`/`viewOf` (`cardView.js:53-87`; plan cites :82 only); `paintable`/`HELD_FOR` 15 s/`newerList`/`LISTS` (`chatStream.js:452-457`, `GeneralWorkspace.jsx:326, 337`); 17 press call sites in 10 files (`ReviewDecision.jsx:295-839` x8, `HeldSteps.jsx:34`, `BulkCard.jsx:41, 46`, `gameItem.jsx:142, 160, 281`, `assistantCards.jsx:1364` raw POST, `AssistantView.jsx:2823`, `closeoutState.js:29`); `handraiseState.js:25-78` (waiting vs working from `idle >= 45`); `funnelPile.js:72, 269-278`; `Artifact.jsx:131, 177, 268`; `replyRounds.js:8-9`; `isPastCard`/`standing`/`wasCard` (`GeneralWorkspace.jsx:556-571`).

**Add to the plan:** (a) the worker loop catches and re-queues, and a pending in-line review with no chat row is placed by the read's own road - or better, gap 4: `add_review` writes the row in its own write and `_advance` only promotes; (b) the worker never holds `store.lock` across a pass; (c) header, rail and phone read the row fact (`taskstate` becomes a reader of it); (d) the press result is a row in the press's answer: delete `pressroad._late`, the 202 poll, `press.js` `unknown`; (e) one press function for all 17 sites; (f) page delete list += the names above.

## Symptom 3 - the roads, counted (grep on card-row -> after the six branches as briefed)
| fact | stored sources / writers today | readers today | after the plan as staffed |
|---|---|---|---|
| a card waits | 6 (review `Status` 10 UPDATEs in `store.py`; chat `State`/`View` 8 sites; `Held` 4; turn `needs_him`; `kept`; memory `_HELD`, `_W`, `open_requests`) | ~14 functions, 100+ sites | 6-7: unchanged, plus turns' new `State` |
| the turn is at work | ~8 (session `.busy` 101 sites/29 files; turn row; `worker_fields`/`IDLE_WAITING`; `heard`+120 s; `_STARTING`; bulk blob; dispatchq) | ~12 functions | ~6 deciders outside turns' file list |
| what the agent said | 4 writer roads + 11 `add_comment(ASSISTANT)` sites | - | 2-3 |
| new mail for this task | 22 `start_session` sites, 7 queues | - | ~15 start sites, 4 queues |
| this press is done | 8 stored + 3 press roads | 3 page deciders | 6 + 2 |

**Missed by the plan (files it never names):**
- `decide_review` called directly, outside `verdicts._pressed`, at 17 sites: `calwrite.py:508`, `channels.py:1127, 1907, 1920`, `ci.py:347`, `concierge.py:4193, 4197`, `proposals.py:231, 423, 1043, 1093`, `reshape.py:220, 223`, `slots.py:151, 357`, `terminal.py:3030`, `workflows.py:758`. Not traced whether each answers a held call or wakes once.
- At work, deciding real behaviour: `blackboard.py:386-400` (capacity: whether a start queues), `workflows.py:179, 683-687`, `funnel.py:1046-1053, 1711` (rail), `events.py:260` (what the agent is told), `asks.py:88`, `continuity.py:43`, `acpcoding.py:147, 645`, `road.py:49`.
- Mail: `ingest._PENDING` (`ingest.py:79`, memory, lost on restart - the same shape gap 7 fixes for `_PASSING`), the waiting room (`waitroom.py:265`, `general.py:1156`), the dispatch drain (`blackboard.py:498-508`), 17 unnamed `start_session` sites, arrivals that are not mail (`agentchannels.py:378-381`, `remote_assistant.py:1264-1274`, `batch.py:567`, `waiton.py:154`).
- Callers of what gap 5 deletes: `retry_turn` 32 sites in 9 files, `handraise` 7, `sentjudge` 6, `selfclose` 3, `wrapup.wrap` 3.
- 22 `taskstate.standing/said/status` sites on other surfaces: one function, so fixed only if `taskstate` reads the new state.

**Branch collisions:** `chatlog.py` (speed, turns, bulk), `verdicts.py` (speed, bulk, unowned gap 4), `server.py` (all), `general.py` (turns, mail, small), `ingest.py` (mail, small). page's `state` needs turns' State and gap 4's "row waits"; speed's "open carried in the walk" needs page's rows shape; turns' re-key from `log:{i}` to the tool-call id changes the key page and bulk store on.

## Symptom 1 - Next / Back / Done: plan fixes Next PARTLY, Back NO, Done NO
Run on the count tests' desk (601 tasks, 301 open, 4,860 messages, 2,753 rail rows), real routes, 20 reps, 8 threads writing as agents; Linux, no browser, not Windows. Median / max ms:
| press | quiet | agents writing | + slow disk (1 ms realpath, 10 ms fsync) | statements / commits |
|---|---|---|---|---|
| Next | 65 / 105 | 76 / 233 | 81 / 426 | 144 / 5 |
| Back | 76 / 86 | 217 / 576 | 216 / 675 | 126 / 4 |
| Done, no live agent | 84 / 97 | 102 / 974 | 124 / 976 | 316-397 / 15-18 |
| `/open` | 14 / 18 | 16 / 30 | 27 / 40 | 86 / 0 |
| rail read after a move | 190 / 720 | 227 / 790 | 231 / 864 | 108-420 |
- **Not the cause (run):** statement count, commits, fsync, realpath (8-21 disk calls a press, ~10 ms), `store.lock` against agent writes (writes 2-3 ms, open 12-30 ms throughout).
- **A. Done stops the agent inside the press, under the walk's one lock.** `railwalk.leave` runs whole under `_LOCK` (`railwalk.py:607`) -> `concierge.close_task`: `writeup.wait_for` (`concierge.py:4180`, up to 600 s) then `terminal.close(s.sid)` inline (:4207; `terminal.py:3001` says a stop is 2-7 s and has `behind=True`, unused here). With the stop simulated at 3.0 s: Done 3,274 ms; a Next, a Back, a row click and the rail read pressed behind it 3,038-3,179 ms each. `/open` of another task 118 ms: it is `railwalk._LOCK`, not the store.
- **B. Done waits 900 ms on the page before it asks** (`pressResult.js:8`, `TaskPage.jsx:1184`), and a press made while a move is out is refused (`funnelPile.js:441`). A + B = 4-8 s: the symptom. The beat is his own earlier rule; "Done instant like Next" overrules it and needs his yes.
- **C. Back rebuilds the rail inside the press** whenever anything was written since (`railwalk.py:468` `_rows` -> `funnel.pile`): 178 ms, max 726 after one agent write; 1.22 of 1.48 s profiled is the build. Next's answer can hit it too (`server.py:7719` peek with no rows): 2,383 ms behind a 2 s build. The code's own comments put a real home's build at 2 s (`server.py:7743`) to 20-60 s (`railwalk.py:96`).
- **D. A quiet Next is Python, not SQL:** `railwalk.line()` sorts all rail rows 5 times a press (19,283 `order_key` calls); 85 reads are ~3 ms.
- **E. Open behind the worker is real** (401-1,004 ms with passes made 0.2-0.5 s, cap 3 s at `chatlog.py:1835`) but 1 ms a pass on this desk; a real CLI log's pass, and F3's lock hold with it, was not measured.

## Exact changes to the plan
1. gap-speed += **Done**: the row is closed and the next row answered first; the agent's stop (`behind=True`), `writeup.wait_for` and `serve.stop_task` run behind it; `railwalk._LOCK` is never held across them. Ask him about the 900 ms beat.
2. gap-speed += **no press builds the rail**: Back and every answer's peek read the rows the move holds; `line()` once a press. Test that fails today: a press during a slow stop or a rail build answers without waiting (builds = 0 inside a press).
3. gap-speed += F3 (no `store.lock` across a worker pass) and rows in the press answer.
4. Staff gap 4 now (a seventh branch, or turns), land it first, and fix the payload first: `rows[].waits`, `state`, `rev`, row key = the CLI's tool-call id. gap 4 += F1, F2, the 17 direct `decide_review` sites.
5. gap-page += `pressroad`, the 17 press sites, the arbiters named above.
6. gap-turns / gap-mail += the unnamed callers and queues above; say which queues survive.
7. One merge order for `chatlog.py`, `verdicts.py`, `server.py`, `general.py`.

**Not done:** no browser recording, no Windows, no real CLI stop or CLI-log pass timed; the gap branches were not on the remote yet, so this judges their briefs, not their code.
