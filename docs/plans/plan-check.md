# Plan check: do the six gap branches fix what he feels? (2026-12-10)

Adversarial review of `design-gaps.md` against `origin/card-row` at `b4d28ce`. **Run** = executed here through the real routes and functions; **grep** = exact call-site count; **read** = code only. No product code changed. FIRST ANSWER - symptom 1's timings are still being measured and land in a second push.

## Verdict (first answer): change the plan
Three things, in order of weight:
1. **Gap 4 has no owner.** The six briefs are gaps 2, 3, 5+8, 6, 7, 9. Gap 4 (one writer of the card row, `cardrow.waiting` the only reader of "a card waits") is in nobody's brief, and it is the fact page, turns and speed all build on. (Gap 1 is already fixed on card-row: only `server.py:52` calls `cardrow.boot` - grep.)
2. **"Drafted a reply, nothing happens" is a server bug the plan does not name** (run, below). A perfect page would still show it.
3. **There is a third press road the plan never mentions** (`pressroad.py`), and the page has 17 press call sites, not 2.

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

## Symptom 1 - Next / Back / Done
Measuring now on a big desk (second push). Already known from the run above: F3 - any card-worker pass holds the global store lock, and a read waits its whole length. Statement counts alone would not give 5 s; a lock held across a slow pass does. The plan's gap 3 never mentions Done.

## Exact changes to the plan
1. Staff gap 4 now (seventh branch, or turns), land it first, and fix the payload first: `rows[].waits`, `state`, `rev`, row key = the CLI's tool-call id.
2. gap 4 += F1 (worker survives; no pending review without a row), F2 (one reader for header/rail/phone), the 17 direct `decide_review` sites.
3. gap-page += `pressroad`, the 17 press sites, the arbiters named above.
4. gap-speed += F3 (no lock across a worker pass), Done, rows in the press answer.
5. gap-turns / gap-mail += the unnamed callers and queues above; say which queues survive.
6. One merge order for `chatlog.py`, `verdicts.py`, `server.py`, `general.py`.
