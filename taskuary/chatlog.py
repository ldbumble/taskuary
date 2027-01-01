"""ONE LOG PER TASK (the owner's approved redesign A, 2026-11-19): what a task's chat draws is appended here once, as it happens, at the
place it gets then - his line when the agent heard it, a message that came in, his press, a turn, each step of a turn, the one action box,
a failure. The row's `Id` is its place for good: nothing renumbers it, re-sorts it, re-dates it or moves it. What can still change - a turn
at work that ends, a card he presses - is updated in place (`State`, `Body`, `Rev`), never moved. The reader is one indexed SELECT.

Every producer writes through `put`/`update`/`step`; the reader is `read`. The rule for when a running turn is split by his line lives in
`step`, at write time, decided once."""
import functools, hashlib, itertools, json, logging, os, re, sqlite3, threading, time, weakref
from . import turnend            # ...every closer of a turn's row ends it there (turnend.close_row: its state and when it ended)

logger = logging.getLogger(__name__)

KINDS = ('line', 'arrival', 'press', 'note', 'turn', 'step', 'card', 'fail', 'handover')
INPUTS = ('line', 'arrival', 'press')          # ...what a turn heard: one appended after a turn begun ends that turn's run of steps
HIS = ('line', 'press')          # ...and of them what moves the chat past a card that waits: only his own acts (proposals.bears, the one rule)
LIVE = turnend.LIVE
WAITS = 'waiting'                # a turn held at his card, as it is drawn (serve): its row stays at work in the log


class Frozen(ValueError):
    "A field that was written once and is the record of what he saw: when a thing came, when a turn began, a finished turn's words."


def _frozen(kind: str, state, old: dict, new: dict) -> list:
    keys = ['at'] if kind in INPUTS else []
    if kind == 'turn': keys += ['started'] + (['text'] if state == 'done' else [])
    return [k for k in keys if k in old and old[k] not in (None, '') and k in new and new[k] != old[k]]


def _ends(body: dict) -> None:
    """A TURN NEVER ENDS BEFORE IT STARTED (CI, 2026-12-04): its start is the clock's, its end often a stamp of whole seconds - an answer's
    filing time, a run's - and read as given the turn ended up to a second before it began. Such an end is its start."""
    try:
        if body.get('ended') and body.get('started') and float(body['ended']) < float(body['started']): body['ended'] = body['started']
    except (TypeError, ValueError): pass


def _strict() -> bool: return 'PYTEST_CURRENT_TEST' in os.environ


# EVERY USE OF THE WRITER'S CONNECTION IS UNDER THE STORE'S LOCK (walk 3, 2026-11-19, a py-spy dump of the freeze): a read
# store.cx bare on a request thread while another held the lock mid-statement - sqlite's connection mutex on one side, the GIL on the
# other, and every request stopped. The helpers take the (re-entrant) lock themselves, so no caller can forget it.
def _poke(store, tid: int) -> None:
    try: store._poke('task-changed', task_id=int(tid))
    except Exception: pass


def _row(store, tid: int, key: str):
    with store.lock: r = store.cx.execute('SELECT * FROM chatlog WHERE TaskId=? AND Key=?', (int(tid), key)).fetchone()
    return dict(r) if r else None


def _keys(store, tid: int, keys) -> set:
    "Which of `keys` the task's log holds, in one read."
    if not (keys := list(keys)): return set()
    with store.lock: return {r[0] for r in store.cx.execute(f"SELECT Key FROM chatlog WHERE TaskId=? AND Key IN ({','.join('?' * len(keys))})", (int(tid), *keys))}


def _parent(store, tid: int, parent):
    if parent is None or isinstance(parent, int): return parent
    r = _row(store, tid, str(parent))
    return r['Id'] if r else None


def _when(at) -> float:
    "A row's time as a number: given as one, or a stamp the store wrote; else now."
    if isinstance(at, (int, float)) and at: return float(at)
    if at:
        from .conversation import ep
        if (t := ep(at)): return t
    return time.time()


def put(store, tid: int, kind: str, key: str, body: dict, parent=None, state=None, src=None, at: float = None, new: bool = False) -> int:
    """Append once (the task's `key` names it for good); an existing key is update()d in place. Returns the row's Id - its place.
    `parent`: the turn row (its Id or key) a step, card or failure belongs to; `at`: when it happened, the time the screen shows. `new`: the
    caller found no row of `key` under the lock it holds - it is not looked for again (one there after all is updated, as below)."""
    if kind not in KINDS: raise ValueError(f'no chat item of kind {kind!r}')
    with store.lock:
        if not new and (old := _row(store, tid, key)):
            moved = _update(store, tid, old, state, body)
            store.cx.commit()
            n = old['Id']
        else:
            moved = True
            body = dict(body or {})
            if kind == 'turn': body = {**turnend.who_(store, tid, state in turnend.LIVE), **body}; _ends(body)      # ...a turn's row says who runs it, as it is written
            # ...A CARD'S PLACE IS WRITTEN ONCE, AS ITS ROW IS PUT (one transcript, pass 3): the step of its turn it came after (`after`, None
            # before them all), never worked out again at a read
            if kind in ('card', 'fail') and (p := _parent(store, tid, parent)) is not None and 'after' not in body: body['after'] = _last_step(store, p)
            try:
                cur = store.cx.execute('INSERT INTO chatlog (TaskId, Key, Kind, Parent, At, Src, Body, State) VALUES (?,?,?,?,?,?,?,?)',
                                       (int(tid), key, kind, _parent(store, tid, parent), _when(body.get('at') if at is None else at), src, json.dumps(body, default=str), state))
            except sqlite3.IntegrityError:
                # ...WRITTEN THIS SAME BEAT ON ANOTHER CONNECTION (CI, 2026-11-22, three times on macOS: a card press and a chat read on two threads
                # both found the card's row missing; the second insert failed, the rest of its advance was dropped and the card stood nowhere): the
                # key names it for good - it is updated in place, as an existing key is
                if not (old := _row(store, tid, key)): raise
                moved = _update(store, tid, old, state, body); store.cx.commit(); n = old['Id']
            else:
                n = cur.lastrowid
                if kind == 'card' and state == 'pending':
                    from . import gatewayhealth
                    gatewayhealth.safe(gatewayhealth.card, tid)
                # ...nor does a note written with nothing at work (src idle): it went on a turn a gone process left
                # 'starting', and the turn it went on in was the next note's newest turn - a note and a turn more on every read, for good
                if kind != 'turn' and parent is None and src != 'idle' and not _came_up(store, tid, kind, src): _goes_on(store, tid, n)
                store.cx.commit()
                if kind == 'card' and state == 'pending' or kind == 'step' and body.get('k') == 'said': _over(store, tid)
                if kind in INPUTS: settle_rows(store, tid, kind == 'line')      # ...his line that passes a card sets it aside, in the line's own write
    # ...and A ROW PUT AGAIN AS IT STANDS WAKES NOBODY (the frozen-copy walk, 2026-12-08): the chat at rest (rest) puts its note again on every read
    # of the task, and each wake-up had the page read the task and the rail again - and that read put it again, twice a second, for good
    if moved: _poke(store, tid)
    if moved and kind == 'card' and state == 'pending':
        from . import yolo
        yolo.soon(store, tid)            # ...pressed for him as it stands, unless it is his to press (yolo.py)
    return n


def _last_step(store, turn: int) -> str | None:
    "The newest step of turn row `turn` - what a card put now stands after, by the log's own order (never a clock). Under the store's lock."
    r = store.cx.execute("SELECT Key FROM chatlog WHERE Parent=? AND Kind='step' ORDER BY Id DESC LIMIT 1", (int(turn),)).fetchone()
    return r['Key'] if r else None


def _came_up(store, tid: int, kind: str, src) -> bool:
    """A CARD THAT WAITED BEHIND ANOTHER, COME UP AT THE FOOT, NEVER SPLITS THE TURN AT WORK (CI under load, 2026-12-04): the turn was cut there
    and went on under the card - where nothing of the agent's is drawn, so his line read with no turn at work under it. It stands at the foot,
    the turn whole above it; what that turn writes after it waits under it (waits_from)."""
    if kind != 'card' or not (rid := str(src or '').partition('review:')[2]).isdigit(): return False
    from .cardqueue import waited
    return waited(store, tid, int(rid))


def forget(store, tid: int, key: str) -> None:
    "Take row `key` off task `tid`'s log: what it recorded never happened (a press withdrawn as it was made)."
    with store.lock:
        store.cx.execute('DELETE FROM chatlog WHERE TaskId=? AND Key=?', (int(tid), key))
        turnend._moved_(store, tid, key, None, None); store.cx.commit()
    _poke(store, tid)


def _goes_on(store, tid: int, below: int) -> None:
    with store.lock: _goes_on_(store, tid, below)
def _goes_on_(store, tid: int, below: int) -> None:
    """WHAT IS APPENDED WHILE A TURN WORKS STANDS ABOVE THE REST OF IT (the turn at work is always the last thing): the part of the turn before
    it is over, and the turn goes on in a new row under it ({cont}) - its steps from then on go there. Under the store's lock."""
    t = store.cx.execute("SELECT * FROM chatlog WHERE TaskId=? AND Kind='turn' AND Parent IS NULL AND " + turnend.LIVE_SQL + " "
                         "ORDER BY Id DESC LIMIT 1", (int(tid),)).fetchone()
    if not t: return
    turnend.go_on_(store, tid, t, f"{t['Key'].split('+')[0]}+{below}", body={'ended': None, 'text': ''})


def _update(store, tid: int, old: dict, state, patch: dict) -> bool:
    with store.lock: return _update_(store, tid, old, state, patch)
def _update_(store, tid: int, old: dict, state, patch: dict) -> bool:
    body = json.loads(old['Body'] or '{}')
    # ...A CARD SETTLED IS WRITTEN ONCE (card.settle): nothing it holds moves after, by any road but its review's own write (advance: `rids`)
    if old.get('View') and (state not in (None, old['State']) or any(body.get(k) != v for k, v in (patch or {}).items())):
        msg = f"chatlog: {old['Key']} on task {tid} is a settled card - drawn as it settled, for good"
        if _strict(): raise Frozen(msg)
        logger.warning(msg); return False
    if (bad := _frozen(old['Kind'], old['State'], body, patch or {})):
        msg = f"chatlog: {old['Key']} on task {tid} keeps its {', '.join(bad)} - the record of what he saw"
        if _strict(): raise Frozen(msg)
        logger.warning(msg); patch = {k: v for k, v in patch.items() if k not in bad}
    new = {k: v for k, v in {**body, **(patch or {})}.items() if not (k in (patch or {}) and v is None)}     # ...a None in the patch takes that field off
    st = old['State'] if state is None else state
    if old['Kind'] == 'turn' and st == 'done' and not new.get('ended'): new['ended'] = time.time()      # ...every turn set done says when (turnend.close_row_)
    if old['Kind'] == 'turn': _ends(new)
    if new == body and st == old['State']: return False
    store.cx.execute('UPDATE chatlog SET Body=?, State=?, Rev=Rev+1 WHERE Id=?', (json.dumps(new, default=str), st, old['Id']))
    if old['Kind'] == 'turn' and st != old['State']: turnend._moved_(store, tid, old['Key'], old['State'], st)
    return True


def keep(store, tid: int, key: str, view: dict, row: dict | None = None) -> bool:
    """Card `key` is over: its view as it settled (card.final), the one copy its chat draws from then on - no step left on it, written once:
    what comes of it later is a new line at the chat's foot (went). `row`: its row as the caller just read it in this same write, not read
    again. -> whether it settled now."""
    j = json.dumps(view, default=str, sort_keys=True)
    with store.lock:
        if not (old := row or _row(store, tid, key)) or old.get('View'): return False
        # ...its body keeps what it is (its review, its kind, where it stood); how it settled - when, the words it stood with - is its View's
        b = {k: v for k, v in json.loads(old['Body'] or '{}').items() if k not in ('step', 'status', 'decided', 'was')}
        store.cx.execute('UPDATE chatlog SET View=?, Body=?, Rev=Rev+1 WHERE Id=?', (j, json.dumps(b, default=str), old['Id']))
        store.cx.executemany('INSERT OR REPLACE INTO kept (ReviewId, TaskId, Card) VALUES (?,?,?)', [(int(k), int(tid), old['Id']) for k in view])
        store.cx.commit()
    _poke(store, tid)
    return True


def went(store, tid: int, rid: int, said: str) -> None:
    """What came of review `rid` after its card settled (a post that went up once the chat had moved past it: cardqueue._settle) is a new line at
    the chat's foot, `said` - the settled card is never written again."""
    put(store, tid, 'note', f'n:went{int(rid)}', {'at': time.time(), 'text': said}, src=f'review:{int(rid)}')


def update(store, tid: int, key: str, state=None, **patch) -> bool:
    "Merge `patch` into the row's body and set its state, in place: its Id, At and Parent never change. False when there is no such row."
    with store.lock:
        if not (old := _row(store, tid, key)): return False
        changed = _update(store, tid, old, state, patch)
        store.cx.commit()
    if changed: _poke(store, tid)
    return True


def get(store, tid: int, key: str):
    "One row as the reader draws it, or None."
    with store.lock: r = _row(store, tid, key)
    return _item(r) if r else None


def open_turn(store, tid: int):
    "The newest turn with nothing he or the world did appended after it - the one a step goes into - or None."
    with store.lock:
        if not (t := _newest_turn(store, tid)): return None
        after = store.cx.execute(f"SELECT 1 FROM chatlog WHERE TaskId=? AND Id>? AND Parent IS NULL AND Kind IN ({','.join('?' * len(INPUTS))}) LIMIT 1",
                                 (int(tid), t['Id'], *INPUTS)).fetchone()
    return None if after else t


_ANSWERS, _ANSWERS_LOCK = {}, threading.Lock()
def answer(iid, words: str) -> None:
    "Taskuary's own answer to the tool call `iid` (gate._no), kept for its step's row (step) - the newest 500."
    with _ANSWERS_LOCK:
        _ANSWERS.pop(str(iid), None); _ANSWERS[str(iid)] = str(words)
        while len(_ANSWERS) > 500: _ANSWERS.pop(next(iter(_ANSWERS)))
def answer_of(iid) -> str | None: return _ANSWERS.get(str(iid))


def step(store, tid: int, sid: str, ref: str, step: dict, state=None, turns: bool = False) -> int:
    """One tool, thought or said item of the turn at work, merged in place by its `ref` (a tool call updated as it runs). If his line, a
    message or a press was appended after that turn began, the rest of the turn is a NEW turn row under it ({cont: the turn it goes on from})
    - so what the agent did after it heard him is below his line by construction. The files a step made ride on its own row.
    `turns`: the row is the turn's that last updated it (a plan) - updated after his line, it is drawn anew below it, the old one left as it stood."""
    key = f's:{sid}:{ref}'
    step = with_stat(step)
    if step.get('k') == 'tool' and {state, step.get('status')} & {'completed', 'failed'}:
        from . import outgoing
        outgoing.ended(tid, str(step.get('id') or ref), ref.partition('.')[2])
    # ...A CALL TASKUARY ANSWERED ITSELF (gate._no: his press did it, or its own refusal) reads that answer, never its CLI's bare "failed"
    if step.get('k') == 'tool' and step.get('status') == 'failed' and (w := answer_of(step.get('id') or ref) or answer_of(ref.partition('.')[2])):
        from .gate import press_state
        from .say import step_why
        st = press_state(w) or 'failed'
        step, state = {**step, 'output': w, 'out': None, 'status': st, 'why': step_why(w) if st == 'failed' else None}, st
    # ...A CALL HIS PRESS DID reads as his press went (gate.press_did): its CLI flags Taskuary's answer an error, never the act
    if step.get('k') == 'tool' and step.get('status') == 'failed':
        from .gate import press_state
        if (st := next((x for f in ('output', 'out', 'why') if (x := press_state(step.get(f)))), None)): step, state = {**step, 'status': st}, st
    # ...A VIEW IS THE CALL TASKUARY TOOK (shown), never the trace's echo of it: one road drew nothing (the stand-in, Codex inside its exec) and
    # one would draw it twice. Only an echo that failed stands, as the try it was
    if step.get('k') == 'tool' and SHOW.fullmatch(str(step.get('name') or '')) and sid != SHOWN and step.get('status') != 'failed': return 0
    with store.lock:
        old = _row(store, tid, key)
        if turns and old and (r := store.cx.execute('SELECT * FROM chatlog WHERE TaskId=? AND substr(Key, 1, ?)=? ORDER BY Id DESC LIMIT 1',
                                                    (int(tid), len(key) + 1, f'{key}@')).fetchone()): old = dict(r)
        if turns and old and store.cx.execute(f"SELECT 1 FROM chatlog WHERE TaskId=? AND Id>? AND Parent IS NULL AND Kind IN ({','.join('?' * len(INPUTS))}) LIMIT 1",
                                              (int(tid), old['Id'], *INPUTS)).fetchone():
            key, old, step = f"{key}@{old['Id']}", None, {k: v for k, v in step.items() if v is not None}
        if old:
            _update(store, tid, old, state, step); store.cx.commit(); n = old['Id']
        # ...THE CALL THAT RAISED A CARD READS ABOVE IT, HOWEVER LATE ITS ROAD REPORTS IT (the owner's live app, 2026-12-07, Codex over ACP: its
        # tool ran and raised the card before the adapter told of the call, which stood under the card - "shouldn't this be on top of card??"):
        # the card a call waits at that names no call yet takes this one, by key (cardrow.raised)
        elif (c := _uncalled(store, tid, step, state)):
            cur = store.cx.execute('INSERT INTO chatlog (TaskId, Key, Kind, Parent, At, Src, Body, State) VALUES (?,?,?,?,?,?,?,?)',
                                   (int(tid), key, 'step', c['Parent'], time.time(), f'{sid}:{ref}', json.dumps(step, default=str), state))
            _update_(store, tid, c, None, {'call': key, 'after': key}); store.cx.commit(); n = cur.lastrowid
            return _poke(store, tid) or n             # ...the card's place changed: the page reads it again
        # ...and what its road reports while a card waits is KEPT, in its order, drawn under the card once he settles it (waits_from; locked rules
        # 3 and 10) - dropped here, the agent's words were cut mid-sentence on his screen and never written again
        else:
            last = _newest_turn(store, tid)
            t = open_turn(store, tid)
            # ...WHAT THE CLI WRITES AFTER HIS STOP IS NOT DRAWN (decided 2026-11-20): the turn reads stopped, the agent's record keeps the rest -
            # no race between his Stop and its last words decides what he sees. Only his line or a message after the stop begins new work
            if t is None and last and last['State'] == 'stopped' and not store.cx.execute(
                    "SELECT 1 FROM chatlog WHERE TaskId=? AND Id>? AND Parent IS NULL AND Kind IN ('line','arrival') LIMIT 1", (int(tid), last['Id'])).fetchone():
                return last['Id']
            if t is None:
                k = f"{last['Key']}+{store.cx.execute('SELECT COUNT(*) FROM chatlog WHERE TaskId=? AND Kind=?', (int(tid), 'turn')).fetchone()[0]}" if last else f't:{sid}:0'
                # ...and the part above his line is over: the work goes on below it (the same turn's state, carried down, never two at work)
                t = {'Id': turnend.go_on_(store, tid, last, k, src=f'sid:{sid}', sid=sid)}
            turnend.working_(store, t)
            cur = store.cx.execute('INSERT INTO chatlog (TaskId, Key, Kind, Parent, At, Src, Body, State) VALUES (?,?,?,?,?,?,?,?)',
                                   (int(tid), key, 'step', t['Id'], time.time(), f'{sid}:{ref}', json.dumps(step, default=str), state))
            store.cx.commit(); n = cur.lastrowid
            if step.get('k') == 'said': _over(store, tid)
    return n            # ...a step is its road's news (run-tail), never a task-changed of its own


def _over(store, tid: int) -> None:
    "Something of the agent's was just drawn: a card above it whose press did not go is over (proposals.pass_tried)."
    from .proposals import pass_tried
    pass_tried(store, tid)


def _raises(step: dict) -> bool:
    "Is `step` a call whose answer is a card - an act, a question, a hand-over (agentSteps.raisesCard)?"
    from .agenttools import acts, aliased
    return step.get('k') == 'tool' and (acts(n := aliased(str(step.get('name') or ''), {})[0]) or n in ('ask_owner', 'hand_over'))


def _open_call(step: dict, state=None) -> bool:
    "Is `step` (its row's `state`) a tool call still open - no answer yet, neither done nor failed?"
    return step.get('k') == 'tool' and not {step.get('status'), step.get('state'), state} & {'completed', 'failed'} and not (step.get('output') or step.get('out'))


def _call_of(store, turn: int, token: bool = False) -> str | None:
    """The key of the call that raises a card in turn row `turn` now: its newest still-open call whose answer is a card (_raises; `token`: a
    CLI's own call the gate holds - any open call) with no card on it yet, by the log's order. None: its road has not told of it (_uncalled).
    Under the store's lock."""
    taken = {json.loads(r['Body'] or '{}').get('call') for r in store.cx.execute("SELECT Body FROM chatlog WHERE Parent=? AND Kind='card'", (int(turn),))}
    rs = [(r['Key'], json.loads(r['Body'] or '{}')) for r in store.cx.execute("SELECT Key, Body, State FROM chatlog WHERE Parent=? AND Kind='step' ORDER BY Id DESC", (int(turn),))
          if r['Key'] not in taken and _open_call(json.loads(r['Body'] or '{}'), r['State'])]
    return next((k for k, b in rs if _raises(b)), None) or (rs[0][0] if token and rs else None)


def _uncalled(store, tid: int, step: dict, state=None):
    """THE CARD A CALL FIRST REPORTED AFTER IT WAS RAISED: the card that waits in task `tid`'s chat whose row names no call yet (cardrow.waiting) -
    `step`, an open call that raises one, is it. None otherwise. Under the store's lock."""
    from . import cardrow
    if not _open_call(step, state) or not (c := cardrow.waiting(store, tid)) or c['Parent'] is None: return None
    b = json.loads(c['Body'] or '{}')
    return c if not b.get('call') and (_raises(step) or b.get('token')) else None


SHOW, SHOWN = re.compile(r'(mcp__taskuary__)?show'), 'shown'
def shown(store, tid: int, said: str, *, exchange_turn: int | None = None) -> bool:
    """WHAT `show` PUT IN HIS CHAT (agenttools; the whole-app walk, 2026-12-02: "on his screen now: a table of 3 rows" over no table): its checked
    answer as the step of the turn at work, after what that turn said before it, and its view kept on the task (session_artifacts.view). False
    where nothing was drawn - his Stop ended the turn - so the tool never says shown for what is not."""
    from . import live, session_artifacts
    from .viewspec import MARK
    flush(store, tid); logged(store, tid)
    from .events import _ns
    ref = f'{_ns()}'                    # ...never made twice: two shows in one tick of Windows' clock were one step
    with store.lock:
        # A reviewer can finish after Stop or a new turn. File the reply only under the turn that requested it.
        if exchange_turn:
            current = open_turn(store, tid)
            if not current or current['Id'] != exchange_turn or current['State'] not in LIVE: return False
        name = 'review_exchange' if exchange_turn else 'show'
        n = step(store, tid, SHOWN, ref, {'k': 'tool', 'name': name, 'text': '', 'output': said, 'status': 'completed'}, state='completed')
    if not get(store, tid, f's:{SHOWN}:{ref}'): return False
    if not exchange_turn and MARK in said:
        try: session_artifacts.view(store, tid, said.partition(MARK)[2])
        except (OSError, ValueError) as e: logger.warning(f'the view shown on task {tid} was not kept - {e}')
    if live._clients and (p := pushed(store, tid, n)): live.emit(live.RUN, task_id=int(tid), steps=[p])
    return True


def _drawn(r: dict) -> bool:
    """A row of another card (`held`: a row of a card of many, a step on the card he pressed) is drawn on that card; every other card where it
    was raised, whatever else waits (the owner, 2026-12-01: "show where it raised like everything else"). And a
    letter that never had words is no card he saw (walk 4, 2026-11-19: a greyed "Subject / Attach a file / Send" stood where a newer draft
    replaced an empty one): once it is not his to press it draws nowhere - but one HE pressed, with any verb there is, always stays (his Copy, 2026-12-28)."""
    if r['Kind'] != 'card': return True
    b = json.loads(r['Body'] or '{}')
    was = b.get('was') or r.get('View') and (json.loads(r['View']).get(str(b.get('review'))) or {}).get('was')      # ...a settled one's, its View's
    from .verdicts import VERB2STATUS
    kept = {'pending', 'sent', *VERB2STATUS.values()} - {'closed_unsent'}
    return not (b.get('what') in ('draft', 'draft_reply', 'slot') and not was and r['State'] not in kept)


def _item(r: dict) -> dict:
    b = json.loads(r['Body'] or '{}')
    # A poll and a push can carry different snapshots of the same growing message.
    if r['Kind'] == 'step' and b.get('k') == 'said': b['wordRev'] = r['Rev']
    if r['Kind'] == 'card':
        b['status'] = r['State']                       # ...where a card stands is its row's State, its one copy
        # ...a settled card is drawn as it settled (card.settle): its view as kept, never worked out again
        if r.get('View') and (v := json.loads(r['View']).get(str(b.get('review')))):
            from .card import shown
            b['view'], b['decided'] = shown(v), (v.get('row') or {}).get('DecidedAt')
            if v.get('was'): b['was'] = v['was']
    # ...a card carries what it said (`was`) only while that is what it shows (card.drawn): one he pressed is its pressed card
    if r['Kind'] == 'card' and b.get('was') and b.get('status') not in ('passed', 'withdrawn', 'pending', 'rejected'): b.pop('was')
    st = r['State']
    return {**b, 'id': r['Key'], 'kind': r['Kind'], **({'state': st} if st is not None else {}), 'at': b.get('at', r['At'])}


def rev(store, tid: int) -> int:
    with store.lock: r = store.cx.execute('SELECT Rev+Steps AS n FROM chatlog_task WHERE TaskId=?', (int(tid),)).fetchone()
    return r['n'] if r else 0


# THE ORDER OF EVERYTHING SERVED OF A TASK (design gap 2: the page kept ten copies of one task and picked among them by when each was ASKED,
# its own clock): `n` = [the log's Rev as the answer's own read found it, this process's count of answers - from the clock, so a restart counts
# on]. Every answer that says how a task's chat or one of its cards stands carries it (serve, a press's row); the page holds ONE copy a task
# and a lower `n` never replaces a higher one, whichever landed last (website chatStore.put)
_NTH = itertools.count(int(time.time() * 1000))
def nth(store, tid: int, at: int = None) -> list: return [rev(store, tid) if at is None else at, next(_NTH)]


def pressed_row(store, rv: dict, view: dict) -> dict:
    """WHAT A PRESS ANSWERS WITH: ITS CARD'S ROW AS THE CHAT NOW SERVES IT (its view, whether it still waits, where it stands) under the task's
    `n` - the page settles that one row in its one copy and asks nothing again (the press was guessed, then the task re-read four ways).
    Its place is its count alone ([None, count]): the press reads nothing for it - no answer counted before it knows the press."""
    waits = bool(view.get('waits'))
    return {'task': rv['TaskId'], 'review': rv['ReviewId'], 'view': view, 'waits': waits, 'status': 'pending' if waits else rv['Status'],
            'n': [None, next(_NTH)]}


# WHICH COMPONENT DRAWS A CARD ROW, NAMED ONCE WHERE THE ROW IS SERVED (the page worked it out again from the review's fields, in two places):
# a call's set, a post or act with its own card, a letter, a turn's held step, a proposal he answers, else the reply that waits
def component(c: dict) -> str:
    from . import cardqueue
    r = c.get('row') or {}
    if c.get('what') == 'batch' or c.get('batch') or r.get('Batch'): return 'bulk'
    if c.get('post'): return 'act'
    if r.get('Kind') == 'slot' or c.get('what') == 'slot': return 'letter'
    if r.get('Kind') == 'action': return 'held' if (cardqueue._p(r) or {}).get('action') == 'shell_act' else 'ask'
    return 'reply'


def stamp(store, tid: int, level: str = '') -> str | None:
    """THE NAME OF WHAT TASK `tid`'S CHAT DRAWS NOW, in one statement - None where there is no such task. Its log's and its inputs' Rev (every
    write to what serve reads moves it, from any process: store.CHAT_INPUTS), who is trusted (change_gen), the level asked, and what its live
    session is doing this moment (_moment). A page that holds this name holds the chat: its poll is answered "same" with nothing else read."""
    return _named(store, tid, 'Rev+Steps', level)


def stood(store, tid: int) -> str | None:
    """THE NAME OF WHAT TASK `tid`'S CHAT STANDS ON BESIDE ITS ROWS (the agent's state, the task's own read): its stamp but for the steps of
    the turn at work (store.CHAT_INPUTS: they move its Steps, not its Rev) - a streamed step names none of it again (his live app, 2026-12-15:
    a 1,300-row task's state and read were made again at every step its agent streamed, 2-3 s a read under load) - and with what those
    reads read of the task beside its chat (store.BESIDE_INPUTS: its Beside, which the chat's own name never reads)."""
    return _named(store, tid, 'Rev+Beside')


def _named(store, tid: int, rev: str, level: str = '') -> str | None:
    r = store._one(f"SELECT (SELECT 1 FROM task WHERE TaskId=?) AS t, (SELECT {rev} FROM chatlog_task WHERE TaskId=?) AS r, "
                   "(SELECT Gen FROM change_gen WHERE Tbl='trust') AS g", (int(tid), int(tid)))
    return f"{int(tid)}.{r['r'] or 0}.{r['g'] or 0}.{level or ''}.{_moment(int(tid))}" if r and r['t'] else None


def _moment(tid: int) -> str:
    "What no table holds and the chat draws: its session's state and trace, a routine at work - '' with none of it (a call held at a card is its card's row)."
    from . import codingchat, general, workflows
    s, lv = general._live_of(tid), codingchat._live(tid)
    if not (s or lv or workflows.at_work(tid)): return ''
    now = [getattr(s, 'busy', False), getattr(s, 'turn_at', 0), workflows.at_work(tid),
           general.cold(tid), _now(tid, {}), codingchat.live_of(lv)]
    return hashlib.sha1(json.dumps(now, default=str).encode()).hexdigest()[:8]


def catch_up(store, tid: int, ending: bool = None) -> None:
    """THE LOG CAUGHT UP WITH WHAT WAS WRITTEN (the one pass every write queues - advance_soon - and the first open runs): the turn at work's
    state and its CLI's log (reconcile), what came in while nothing worked (came_in - never while a finished turn's session still lets go,
    `ending`; unknown, while its session is busy), and the cards (advance)."""
    from . import general
    from .store import request_reads
    with request_reads():                   # ...one pass: each fact read once while it writes nothing (store._REQ), as an answer's
        reconcile(store, tid)
        if not (getattr(general._live_of(int(tid)), 'busy', False) if ending is None else ending): came_in(store, tid)
        (_pass if threading.current_thread() is _SOON_T[0] else advance)(store, tid)


def reconcile(store, tid: int) -> None:
    """The turn at work reads what is so (general.working - one fact): starting until its agent works, at work while it does. And a coding
    agent in a terminal - Claude Code, Codex, any CLI whose own log Taskuary reads (codingchat.sessions) - has the steps its log added since
    written in the one shape, as every other road writes them as they come (logged)."""
    from . import general
    # ...STARTING UNTIL ITS SESSION HAS IT (the walks, 2026-11-17): from his press the task is at work, but the turn reads "starting" until the
    # hand-over took and its session is busy with it - working from then on, `opening` (_now) until its prompt is out
    # ...and its hand-over written (a turn heard from the row's own time on): a session is busy from the moment it takes the floor, before it takes
    # what waits (send_prompt), and a hand-over held up there reads starting still
    # ...READ AND SET IN ONE STEP under the store's lock (CI, 2026-12-04): an answer filed between the read of "starting" and the write of
    # "working" ended the turn, and this write lit it again - the next answer then wrote over the one it had
    with store.lock:
        if getattr(general._live_of(int(tid)), 'busy', False) and (t := _live(store, tid)) and t['State'] == 'starting' and \
                store._one("SELECT 1 AS x FROM heard WHERE TaskId=? AND Kind='turn' AND At>=? LIMIT 1", (int(tid), t['At'])) and turnend.working_(store, t):
            store.cx.commit(); _poke(store, tid)
    logged(store, tid)


def logged(store, tid: int) -> None:
    try: _logged(store, tid)
    except Exception as e: logger.warning(f'chatlog: the CLI log of task {tid} was not read into the chat - {e}')


def _logged(store, tid: int) -> None:
    from . import codingchat
    if not codingchat._live(int(tid)): return
    for s in codingchat.owned(store, int(tid), codingchat.sessions(store, int(tid), local=False)):
        if s.get('source') == 'acp' or not s.get('live'): continue        # ...ACP writes its own, update by update (feed)
        steps_of(store, tid, str(s['sid']), s.get('steps') or [])


def steps_of(store, tid: int, sid: str, steps: list) -> None:
    """A CLI log's steps (sessionrecord: Claude's, Codex's, Copilot's, Gemini's): a tool call's row is keyed by the CLI's OWN id for that call,
    anything else by its place in the log - which only grows. What this process has written is noted only AFTER its row is (design-gaps 8: noted
    first, a write that failed was never tried again), and a process that begins anew reads which rows the log already holds, so a log cut
    mid-way and read again from its start writes the rows the unbroken read does - a call kept by its place before 2026-12-10 stays there."""
    f = _feeds(store).get((int(tid), f'log:{sid}'))
    if f is None:
        with store.lock: have = {r['Key'] for r in store.cx.execute("SELECT Key FROM chatlog WHERE TaskId=? AND Kind='step' AND Key LIKE ?", (int(tid), f's:{sid}:log:%'))}
        f = _feeds(store).setdefault((int(tid), f'log:{sid}'), {'wrote': {}, 'placed': have})
    for i, s in enumerate(steps):
        if s.get('k') in ('you', 'brief'): continue
        x, ref = one_step(s), f'log:{i}'
        if s.get('k') == 'tool' and s.get('id') and f's:{sid}:{ref}' not in f.get('placed', ()): ref = f"call:{s['id']}"
        if f['wrote'].get(ref) == (j := json.dumps(x, sort_keys=True, default=str)): continue
        step(store, tid, sid, ref, x, state=x.get('status'))
        f['wrote'][ref] = j


# ...BUILT ONCE PER NAME (stamp): a task opened again with nothing written since is the chat it was - its ~1,700 rows were read and their 13 MB
# parsed on every open (2026-12-04). Kept for the few tasks last read, a copy handed out each time (the serve marks what it hands)
_BUILT: dict = {}
BUILT_KEEP = 8


def read(store, tid: int, level: str = None, ending: bool = False, also=None, catch: bool = True, name: str = None, over: bool = False, newest: bool = False) -> dict:
    """`name`: the chat's name as the caller read it before this read (stamp) - the same name read before is the same chat, built then.
    `over`: nothing works - a turn the log still holds at work is drawn over (_serve). `newest`: its newest part (_part)."""
    import pickle
    from . import slowwhere
    k = (id(store), int(tid), level or '', bool(ending), bool(over), bool(newest))
    if name and not catch and (hit := _BUILT.get(k)) and hit[0] == name and hit[2]() is store:
        slowwhere.note('transcript as built', 'kept')
        with store.pinned_read(): side = also() if also else None
        return {**pickle.loads(hit[1]), **({'also': side} if also else {})}
    with slowwhere.part('chat built'): got = _read(store, tid, level, ending, also, catch, over, newest)
    if name and not catch:
        if len(_BUILT) >= BUILT_KEEP and k not in _BUILT: _BUILT.pop(next(iter(_BUILT)))
        _BUILT[k] = (name, pickle.dumps({x: y for x, y in got.items() if x != 'also'}, protocol=5), weakref.ref(store))
    return got


# ONE NEW STEP READS ONE ROW (the owner, 2026-12-28: "why are tasks being reread": every step of a 2,400-step chat read its 10 MB and built its
# 5,000 rows again, 1.5 s with every press behind it). What a row's name (_NAMED: any write of it moves its Rev) says has not moved is the row in
# hand, and a turn that is over is drawn once for the rows it holds. Kept for the few tasks last read
_NAMED = ('Id', 'Rev', 'Key', 'Kind', 'State', 'Parent', 'Held', 'At')
_HAND_LOCK = threading.Lock()
def _in_hand(store, tid: int) -> dict:
    "What the last read of task `tid` holds - nothing kept from a read inside a write not yet committed: it can still be taken back."
    new = {'rows': {}, 'items': {}, 'turns': {}}
    if store.cx.in_transaction and store.lock._is_owned(): return new
    with _HAND_LOCK:
        kept = store.__dict__.setdefault('_chat_rows', {})
        got = kept[tid] = kept.pop(tid, None) or new
        while len(kept) > 4: kept.pop(next(iter(kept)))
    return got
# A LONG CHAT OPENS ON ITS NEWEST PART (his task of 2,850 rows, 2027-01-01: its first open was 5.7 s, every step of every turn read, built and sent before a
# line was drawn): the steps of the newest turns, PART rows of them, are read with every row's name, place and card; an older turn stands in its
# place without its steps (`unread`: how many), and the page's next read of the chat brings them, said against the part it holds (server _chat_read)
PART, PART_ITEMS = 400, 8       # ...and the chat's last items whole, whatever they hold: what the page draws as it opens (lateRows.SOON), and room
def _part(names: list) -> set:
    "The Ids of the turns left `unread` among the rows named `names`: never one at work, nor one whose card waits, nor the newest."
    kids, left, n, items = {}, set(), 0, 0
    for r in names:
        if r['Parent'] is not None: kids.setdefault(r['Parent'], []).append(r)
    for r in reversed([r for r in names if r['Parent'] is None]):
        ks = kids.get(r['Id'], [])
        if n >= PART and items >= PART_ITEMS and r['Kind'] == 'turn' and r['State'] not in LIVE and any(k['Kind'] == 'step' for k in ks) \
                and not any(k['Kind'] == 'card' and k['State'] == 'pending' for k in ks): left.add(r['Id'])
        n, items = n + 1 + len(ks), items + 1
    return left - {max((r['Id'] for r in names if r['Parent'] is None and r['Kind'] == 'turn'), default=0)}
def _log_rows(store, tid: int, mine: dict, newest: bool = False) -> tuple:
    """(task `tid`'s log rows in order, each with its `name`: those `mine` holds as they still stand, the rest read; the turns left unread - _part,
    with `newest` alone: a step of one not in hand is its name, no body)."""
    # Older logs filed both the reopen reason and the status transition as presses.
    # Match the reason by audit ID so even two real reopens in one second stay distinct.
    where = ("FROM chatlog WHERE TaskId=? AND (Kind!='press' OR Key NOT IN "
             "(SELECT 'p:' || Id FROM audit WHERE EntityType='task' AND EntityId=? AND Action='reopen')) ")
    name, had, left, bare = lambda r: tuple(r[k] for k in _NAMED), mine['rows'], set(), {}
    if not had and not newest: new = {r['Id']: {**r, 'name': name(r)} for r in store._rows(f'SELECT * {where}ORDER BY Id', (tid, tid))}
    else:
        names = store._rows(f"SELECT {', '.join(_NAMED)} {where}ORDER BY Id", (tid, tid))
        now, left = {r['Id']: name(r) for r in names}, _part(names) if newest else left
        # ...and a card's always: one taken off and put back can stand under the number and name it had
        moved = [i for i, n in now.items() if i not in had or had[i]['name'] != n or n[3] == 'card']
        bare = {r['Id']: {**r, 'Body': None, 'name': now[r['Id']]} for r in names if r['Kind'] == 'step' and r['Parent'] in left}
        # ...in one read, however many (a list bound whole: no statement a slice of them)
        ids = json.dumps([i for i in moved if i not in bare])
        read_ = {r['Id']: {**r, 'name': name(r)} for r in store._rows('SELECT * FROM chatlog WHERE Id IN (SELECT value FROM json_each(?))', (ids,))}
        new = {i: read_.get(i) or had[i] for i in now if i in read_ or i in had and (i not in bare or had[i]['name'] == now[i])}
    mine['rows'], mine['items'] = new, {i: x for i, x in dict(mine['items']).items() if i in new}
    return [new.get(i) or bare[i] for i in now if i in new or i in bare] if left else list(new.values()), left


def _read(store, tid: int, level: str = None, ending: bool = False, also=None, catch: bool = True, over: bool = False, newest: bool = False) -> dict:
    """`level`: how much of each turn's work is shown (detailed) - the task's own, else its kind's setting.
    The task's chat in its one order: top-level rows by their place, each turn with its steps and its cards and failures, each card at
    the step it came after. `ending`: the turn's answer is filed and its session has not let
    go (serve) - what came in under it waits by the box till it has: written at the foot then, the next read had it at work over that mail.
    `catch`: the log is caught up with what was written first (catch_up) - a poll's read never is: the worker does it (advance_soon)."""
    import pickle
    if catch: catch_up(store, tid, ending)
    def item(r):
        if (hit := mine['items'].get(r['Id'])) and hit[0] == r['name']: return dict(hit[1])
        mine['items'][r['Id']] = (r['name'], x := _item(r)); return dict(x)
    # ...read on one reader snapshot, and built after it, never under the writer's lock (store.pinned_read): `also`, what else must be read
    # in the same view (serve: what waits by the box)
    with store.pinned_read():
        rows, left = _log_rows(store, int(tid), mine := _in_hand(store, int(tid)), newest)
        side = also() if also else None
    kids, kept, out, turns = {}, {}, [], {}
    w = waits_from(rows)[0]
    wb = next((json.loads(r['Body'] or '{}') for r in rows if r['Id'] == w), {})
    by, wp = wb.get('after'), next((r['Parent'] for r in rows if r['Id'] == w), None)    # ...the call it was raised by stands above it: never kept
    # ...and a call reported in the beat BEFORE the card's own row (two at once: the owner's live app, 2026-12-25) is drawn after that call, so
    # under the card: it is kept too
    foot = min(w, next((r['Id'] for r in rows if by and r['Key'] == by), w))
    for r in rows:
        if r['Parent'] is None: continue
        (kept if r['Id'] > (foot if r['Parent'] == wp else w) and r['Kind'] == 'step' and r['Key'] != by else kids).setdefault(r['Parent'], []).append(r)
    lvl = level_of(store, store.get_task(int(tid)) or {}, level)
    more = lambda n: f'/api/tasks/{int(tid)}/turns/{n}/outputs'
    cards = lambda ks: [_item(k) for k in ks if k['Kind'] in ('card', 'fail') and _drawn(k)]
    over_ = set()                                     # ...the turns drawn at their level already
    for r in rows:
        if r['Parent'] is not None or not _drawn(r): continue
        if r['Kind'] == 'turn' and r['Id'] > w: continue                   # ...a turn begun under a card that waits: kept (waits_from)
        ks = kids.get(r['Id'], []) if r['Kind'] == 'turn' else []
        still = r['Kind'] == 'turn' and r['State'] not in LIVE and r['Id'] != wp and r['Id'] not in left and (lvl, r['name'], *(k['name'] for k in ks))
        if still and (hit := mine['turns'].get(r['Id'])) and hit[0] == still:
            x = pickle.loads(hit[1]); x['cards'] = cards(ks); turns[x['id']] = r['Id']
            if x['steps'] or x['cards'] or x.get('fail'): over_.add(x['id']); out.append(x)
            continue
        x = _item(r)
        if r['Kind'] == 'turn':
            turns[x["id"]] = r["Id"]
            if r['Id'] in left: x['unread'] = sum(1 for k in ks if k['Kind'] == 'step')
            x['steps'] = [] if r['Id'] in left else [_held(item(k), wb) if r['Id'] == wp else item(k) for k in ks if k['Kind'] == 'step']
            # ...a turn with its failed line says the failure once: there, never again as an error step under it
            # ...nor as the CLI's own words of it (its quota notice, said and then failed on)
            if (f := str(x.get('fail') or '').strip().rstrip('.')):
                x['steps'] = [s for s in x['steps'] if s.get('k') != 'error' and not (s.get('k') == 'said' and str(s.get('text') or '').strip().rstrip('.') == f)]
            # ...THE AGENT'S WORDS ARE ITS ROWS, EACH WRITTEN ONCE (one transcript, pass 4): what streamed as it came, and of the filed answer only
            # what that did not say, written as its own step at the turn's foot when it was filed (said_rest) - never worked out again here. The
            # turn's `text` is its record (what the agent is told it said), never drawn: it is not served
            from .conversation import _said
            x['steps'] = _said(x['steps'])
            x.pop('text', None)
            x.pop('summary', None); x.pop('on_you_kept', None)     # ...what a turn kept from before 2026-12-09 said of its own end: never drawn
            # ...AND ITS CARDS WHERE IT RAISED THEM (the owner, 2026-12-01: "just cards should show where the agent needs the user"), at work and
            # after alike: each after the step it came after in the log (`after`, None before them all) - nothing moves when the turn ends or
            # goes on writing under it after his press
            # ...BY WHEN IT WAS RAISED TOO (the lead, 2026-12-01: a card's row put again later - read after a press, re-put by the worker - stood
            # after steps that came after it): a step it follows was in the log before its row AND before the second its review was raised
            # ...AND NOTHING HAPPENS WHILE IT WAITS (the owner, 2026-12-06: "NOTHING SHOULD BE WRITTEN ABOVE OR BELOW.. EVER EVER EVER."): nothing
            # is written under it (step), and what the turn does after his press comes under it
            # ...each where its row says it was raised (`after`, written once as it was put: put)
            x['cards'] = cards(ks)
            if r['State'] not in LIVE:
                x['ran'] = run_of(x, ks)
                # ...and one over with no answer to say when (a coding turn files none) ended at the last thing it did - never "still open"
                if not x.get('ended') and (last := max((float(k['At']) for k in ks if k['Kind'] == 'step' and k.get('At')), default=0.)): x['ended'] = last
            # ...a turn that ended having said, done and left nothing is no item (a part a line cut off before it did anything) - nor yet one whose
            # every word was written under a card that waits: it stands once he settles it (waits_from)
            if still:
                x = {**detailed(x, lvl, more(r['Id'])), 'cards': x['cards']}; over_.add(x['id'])
                mine['turns'][r['Id']] = (still, pickle.dumps({k: v for k, v in x.items() if k != 'cards'}, protocol=5))
            if r['State'] not in LIVE and not (x['steps'] or x['cards'] or x.get('fail') or x.get('unread')): continue
        out.append(x)
    moved_past(store, out, tid)
    # ...AND HIS PRESS THAT BEGAN A TURN IS THAT TURN'S INPUT (the owner, 2026-12-18: "anything that triggers agent should show on canvas ... on
    # the right side like input prompt" - Try again, Trust): the press a turn began right under - `woke`, drawn where every input stands. Never
    # one a turn at work went on under (`cont`), nor his Stop; a press on a card is said by its card and is no row here
    for a, b in zip(out, out[1:]):
        if a['kind'] == 'press' and b['kind'] == 'turn' and b.get('cont') is None and not (a.get('stop') or a.get('skill')): a['woke'] = True
    from . import senders
    from .origin import QUIET_LINE, quiet
    if any(x['kind'] == 'arrival' for x in out) and (q := quiet(store, tid)):
        seen = senders.unvouched(store.get_task(int(tid)) or {}, store.list_messages(int(tid)))
        for x in out:
            # ...with its way on (rule 4: no dead ends): his Trust on that line, the one Trust press, which hands its agent what was kept
            if x['kind'] == 'arrival' and x.get('mid') in q: x['kept'], x['trust'], x['seen'] = QUIET_LINE, f"Trust {x.get('who') or 'this sender'}", seen
    # ...`over`: A TURN THE LOG HOLDS AT WORK WHILE NOTHING WORKS IS DRAWN OVER, AT ITS LEVEL (CI, 2026-12-07: a long task's first open, read
    # before the worker wrote its last turn over (rest), sent that turn whole - every diff and output - as one at work, and said it done)
    if over: out = [{**x, 'state': 'done'} if x['kind'] == 'turn' and x.get('state') in LIVE else x for x in out
                    if not (x['kind'] == 'turn' and x.get('state') in LIVE and not (x.get('steps') or x.get('cards')))]
    return {'items': [x if x['id'] in over_ else detailed(x, lvl, more(turns[x['id']]) if x['kind'] == 'turn' else '') for x in out],
            'level': lvl, **({'also': side} if also else {})}


# NOTHING OF THE AGENT'S IS DRAWN AFTER A CARD THAT WAITS (locked rules 3 and 10: on a road whose calls do not block, the hold is Taskuary's; walk 5:
# Codex's closing words stood under the four-network card while its tabs waited): what it writes once a card of the task is drawn waiting - its
# words, its work, its answer, a turn begun - is KEPT in the log and drawn in its order once every waiting card is settled, under the card,
# where the chat then grows. Read here and pushed here (pushed), so every road and every page has it the same


def waits_from(rows: list) -> tuple:
    """(log Id, time) of the first card drawn waiting among the log `rows` that no line or press of his came after - (inf, inf) where none
    waits. Only his own acts move the chat past it (HIS; rule 10: only his own line may come after it), and what follows his line is drawn;
    a message that came in moves nothing (proposals.bears). One he pressed that did not go holds nothing (cardrow.tried): what its
    agent wrote of the failure was kept from him under it (the loop audit, 2026-12-27). A card lit again by a later step (`foot`) waits from that step, not from where it stands."""
    last = max((r['Id'] for r in rows if r['Parent'] is None and r['Kind'] in HIS and not (r['Kind'] == 'press' and '"stay"' in (r['Body'] or '')
                and json.loads(r['Body']).get('stay'))), default=0)        # ...a press that settles nothing (stay) leaves the card holding
    from .cardrow import tried
    c = next((r for r in rows if r['Kind'] == 'card' and r['State'] == 'pending' and r['Id'] > last and _drawn(r) and not tried(json.loads(r['Body'] or '{}'))), None)
    if not c: return float('inf'), float('inf')
    b = json.loads(c['Body'] or '{}')
    return max(c['Id'], b.get('foot') or 0) if b.get('step') else c['Id'], _when(c.get('At'))


def _held(step: dict, card: dict) -> dict:
    """A STEP OF THE TURN WHOSE CARD WAITS SAYS WHERE ITS CALL STANDS (`held`), read off the card's row (`card`, its body): `raised` the call that
    raised it (its `call`), `held` every other call still open - the page draws that, and works nothing out."""
    return {**step, 'held': 'raised' if step['id'] == card.get('call') else 'held'} if _open_call(step) else step


def run_of(turn: dict, kids: list) -> float:
    """HOW LONG A FINISHED TURN RAN, TO THE LAST THING IT DID - the one number its head says (the owner, 2026-11-23: "ran 1m 15s" over steps that
    went on for five minutes). Its answer ends it (`ended`), but its session can go on writing steps under it after (a second turn of the same
    session, the work it went on with): those are its run too. Seconds; 0 where it never said when it began."""
    if not turn.get('started'): return 0.
    till = max([_when(turn['ended']) if turn.get('ended') else 0., *(float(k['At']) for k in kids if k['Kind'] == 'step' and k.get('At'))])
    return round(max(0., till - _when(turn['started'])), 1) if till else 0.


DRAFTS = ('draft_reply', 'draft')
def moved_past(store, out: list, tid: int = None) -> None:
    """A CARD HE WROTE PAST IS GREY WHERE IT STANDS, from the read his line is drawn in (the owner, 2026-11-12; the recorded walk on the log,
    2026-11-19: the old draft stood pressable over his newer line until the turn that heard it set it aside) - by the ONE rule of what the chat
    moved past (proposals.written_past: never an email he wrote himself), its buttons greyed and no reason line (the owner, 2026-11-18)."""
    from . import proposals
    if tid is None: return
    past = proposals.written_past(store, int(tid))
    for x in out:
        for c in [x] if x['kind'] == 'card' else x.get('cards') or [] if x['kind'] == 'turn' else []:
            if c.get('status') == 'pending': c.update({'status': 'passed'} if c.get('review') in past else {'stands': True})   # ...one the rule keeps (his own email) still stands
            # ...and each card his next line would grey says so (proposals.bears), for the page to grey from his Enter (withMine): never a
            # questions card, which his line answers (a replay, 2026-12-09: his typed answer drew the card passed over, then answered)
            if c.get('status') == 'pending' and str(c.get('review')).isdigit() and proposals.bears(store, store.get_review(int(c['review'])) or {}, None):
                c['aside'] = proposals.WROTE_PAST


# ── the producers' doors: each writes the log as it happens ───────────────────────────────────────────────────────────────
def _safe(f):
    "A producer's write to the log never breaks the road it rides on: the old record is still what the agent and the page read."
    def go(*a, **k):
        try: return f(*a, **k)
        except Frozen: raise
        except Exception as e: logger.warning(f'chatlog: {f.__name__} was not written - {e}')
    go.__name__ = f.__name__
    return go


def _kids(store, t: dict) -> bool:
    with store.lock: return bool(store.cx.execute('SELECT 1 FROM chatlog WHERE Parent=? LIMIT 1', (t['Id'],)).fetchone())


@_safe
def heard(store, tid: int, new: list, at: float) -> None:
    """What one hand-over took (conversation.hear), in the order it took it: his lines, the messages, the presses - and the turn it began.
    Each is appended now, under everything already in the log - the place it is heard is its place for good. ALL OF IT IN ONE STEP under the
    store's lock (the owner, ~10x: the working line is under his line at once): no read ever sees his line without the turn it began."""
    with store.lock: _heard(store, tid, new, at)
def _heard(store, tid: int, new: list, at: float) -> None:
    from . import general
    from .conversation import _mail
    tid = int(tid)
    mails = {str(x['MessageId']): x for x in _mail(store, tid)} if any(k == 'mail' for k, _ in new) else {}
    # ...each heard as every input is (_chain): one the chat already holds - an arrival of its own, written as it came in (came_in), or on
    # another's chain - is in the chat there, never again (the thirty-message burst: ten written as they landed, then all ten once more as the
    # chain of the one the turn heard last)
    if mails:
        for k in mail_in(store, tid): mails.pop(k[2:], None)
        foot = (store._one('SELECT MAX(At) AS a FROM chatlog WHERE TaskId=? AND Parent IS NULL', (tid,)) or {}).get('a') or 0
        mails = {str(x['MessageId']): b for x, b in _chain(store, [mails[r] for k, r in new if k == 'mail' and r in mails
                                                                    and (mails[r].get('Channel') or '') != OWN], foot)}
    presses = {m['id'].split('-')[1]: m for m in general.press_lines(store, tid)} if any(k == 'press' for k, _ in new) else {}
    # ...A PRESS IS FILED WHERE HE MADE IT (pressed, at its moment), so one this log never held and older than what it already draws is history from
    # before it filed presses: heard, never drawn as news at the foot (the owner, 2026-12-03: his Trust on a task reopened by new mail drew "You
    # marked it done" from two weeks before under that mail)
    if presses:
        top = (store._one('SELECT MAX(At) AS a FROM chatlog WHERE TaskId=? AND Parent IS NULL', (tid,)) or {}).get('a') or 0
        have = _keys(store, tid, [f'p:{r}' for r in presses])
        presses = {r: m for r, m in presses.items() if f'p:{r}' in have or _when(m['createdAt']) >= top}
    # ...WHY A TURN BEGAN is kept on its row (data, drawn nowhere): the lines, messages and presses this hand-over took - none, a wake of its own
    why = {k: [r for kk, r in new if kk == k] for k in ('line', 'mail', 'press') if any(kk == k for kk, _ in new)}
    # ...the turn his lines were heard for at a press is the one that now begins (ahead, below): it takes them already heard
    # ...AND SO IS THE PART OF A TURN THAT WENT ON UNDER HIS LINE AND DID NOTHING THERE (_goes_on; the evals' frames, 2026-12-04: a turn held at
    # its card heard his line, its rest stood at work under it, then ended empty - no item - and the next turn came in its place under another
    # key: the working turn under his line went, and another came). Nothing new heard with it, the turn that begins is that one, drawn on
    b = json.loads(o['Body'] or '{}') if (o := open_turn(store, tid)) else {}
    # ...in one read (a burst of sixty mails took sixty, one row at a time)
    want = {{'line': r, 'mail': f'm:{r}', 'press': f'p:{r}'}.get(k, '') for k, r in new if k != 'turn'}
    fresh = bool(want - _keys(store, tid, want))
    ahead = o and o['State'] in LIVE and not _kids(store, o) and (b.get('ahead') or b.get('cont') and not b.get('text') and not fresh)
    # ...one turn at work, ever: a turn the agent never answered is over when the next begins - before what this hand-over took is appended
    if any(k == 'turn' for k, _ in new) and not ahead and (old := _live(store, tid)):
        turnend.close_row(store, tid, old['Key'], 'done')
        # ...and a start that waited behind it is the row under it from that close (turnend._moved_): the turn that begins takes that one over
        ahead = bool((o := open_turn(store, tid)) and o['State'] == 'starting' and json.loads(o['Body'] or '{}').get('ahead'))
    # ...what made the task stands above the first thing heard on it - a turn's start, or his line a turn is on its way for
    if any(k in ('turn', 'line') for k, _ in new): opener(store, tid, at, his=any(k == 'line' for k, _ in new)); handed(store, tid, at)
    for k, r in new:
        if k == 'line':
            # ...heard at his press, a beat before its row is filed (general.take_line): its place is taken now, its words come with the row (filed)
            c = store._one('SELECT * FROM comment WHERE TaskId=? AND LineId=? ORDER BY CommentId DESC LIMIT 1', (tid, r))
            # ...one sent again (Try again) stands at the time he first sent it
            put(store, tid, 'line', r, {**({} if _row(store, tid, r) else {'at': c['CreatedAt']}), 'err': '', **general.his_line(c)} if c else {'text': ''}, src=f"comment:{c['CommentId']}" if c else 'heard', at=at)
        elif k == 'mail' and (b := mails.get(r)): put(store, tid, 'arrival', f'm:{r}', b, src=f'message:{r}', at=at)
        elif k == 'press' and (m := presses.get(r)):
            put(store, tid, 'press' if m.get('press') else 'note', f'p:{r}', {'at': m['createdAt'], 'text': m['content'][0]['text'],
                **({'perm': m['perm']} if m.get('perm') else {}), **({'stay': True} if m.get('stay') else {})}, src=f'audit:{r}', at=at)
        # ...A ROW PUT UP FOR THE TURN BEFORE ITS AGENT WAS THERE (ahead: a wake's start, his line's) NAMES ITS AGENT AS THE TURN TAKES IT OVER
        # (turnend.who_), as a row begun here does: a fresh session woken by a check-back answered under a head that named nobody
        elif k == 'turn' and ahead and o and (who := turnend.who_(store, tid)): update(store, tid, o['Key'], **who)
        # ...a turn heard once more (a press and his line taken in the same beat - CI, 2026-11-22) is the turn already in the log: it began when
        # it was first heard, and that stays its start
        elif k == 'turn' and not ahead and not _row(store, tid, f't:{r}'):
            # ...and a turn whose hand-over is heard after his Stop was pressed on it is stopped from its first row (Windows CI: it stood
            # "working" under "You stopped the agent" for the beat its CLI took to let go) - unless his lines or the stop owe it
            # ...read and written in one hold of the lock (Windows CI, 2026-12-02: his Stop filed between the read and the write left it "working")
            with store.lock:
                gone = (h := _halted(store, tid)) == 'stopped_turn' and not _owed(store, tid, h)
                turnend.begin(store, tid, f't:{r}', {'started': at, 'ended': None, 'text': '', 'why': why}, state='stopped' if gone else 'starting', at=at)
            # ...a turn heard after its session let go (this worker a beat behind it) has no flip of that session left to bring the pass at
            # rest (GeneralSession._moved), and no read of the chat ends it any more (the owner, 2026-12-09): this write queues that pass
            if not gone and (ses := general._live_of(int(tid))) is not None and not getattr(ses, 'busy', False):
                advance_soon(store, tid, whole=REST)
    # ...HIS LINES HEARD AT A PRESS, THEIR TURN ON ITS WAY (general.stop_turn - the recorded stop, 2026-11-12: what waited is heard under the
    # stop, the turn that answers it at work from that moment): that turn stands under them from this read, never a beat of nothing under his line
    # ...AND EVERY LINE OF HIS HEARD HAS ITS TURN UNDER IT AT ONCE (the owner's rule: after his line, the turn at work is under it; audit parity b:
    # a card the agent raised in the gap before the turn's row landed loose): the turn at work above it goes on under it, from its own time
    # ...and never for a line whose own turn is in the log already (CI on a slow runner, 2026-11-22: his line was read after its turn had ended, and
    # an empty turn "starting" stood under the finished one - its key names the line it answers, t:<line>:<n>)
    lines = [r for k, r in new if k == 'line']
    answered = lines and all(store._one("SELECT 1 AS x FROM chatlog WHERE TaskId=? AND Kind='turn' AND Key LIKE ? LIMIT 1", (tid, f't:{r}:%')) for r in lines)
    if not any(k == 'turn' for k, _ in new) and lines and not answered: _ahead(store, tid, at, why, line=lines[-1])


def _ahead(store, tid: int, at: float, why: dict, line: str = '') -> None:
    """The turn on its way under what was just pressed - the turn that begins takes this row over (_heard `ahead`); none where one is open already.
    Under his line it is named as the turn that answers that line is (t:<line>:0) - the name his page drew it by the moment he sent it
    (chatStream.withMine): named by the clock, the page dropped its row for the server's and drew it again ~300 px away (a walk, 2026-12-13)"""
    if (open_turn(store, tid) or {}).get('State') in LIVE: return
    if (old := _live(store, tid)) and turnend.close_row(store, tid, old['Key'], 'done') and _live(store, tid): return     # ...begun as that one ended (turnend._moved_)
    from .events import _ns
    turnend.begin(store, tid, f't:{line}:0' if line else f't:{_ns()}', {'started': at, 'ended': None, 'text': '', 'ahead': True, 'why': why}, at=at)


def _live(store, tid: int):
    with store.lock:
        r = store.cx.execute("SELECT * FROM chatlog WHERE TaskId=? AND Kind='turn' AND Parent IS NULL AND " + turnend.LIVE_SQL + " "
                             "ORDER BY Id DESC LIMIT 1", (int(tid),)).fetchone()
    return dict(r) if r else None


@_safe
def woke(store, tid: int, said: str) -> None:
    """TASKUARY'S OWN WORDS THAT WAKE THE AGENT ARE AN INPUT OF THE TURN THEY BEGIN (the owner, 2026-12-18: "anything that triggers agent should
    show on canvas as a rule"): appended where they are handed over, before that turn's row, as a message that came in is - the words the turn
    is told (general.woke_rows), drawn by the row every arrival is. Nothing for a wake with no words of its own: his press and a mail stand
    in the chat already."""
    from . import general
    from .conversation import stamp
    from .events import _ns
    for b in general.woke_rows(said):
        now = time.time()
        put(store, tid, 'arrival', f'w:{_ns()}', {'who': b['head'], 'head': b['head'], 'channel': b['kind'], 'own': False, 'at': stamp(now), 'files': 0,
                                                 'words': b['words'][:3000]}, src='wake', at=now)


@_safe
def filed(store, tid: int, line_id: str, c: dict) -> None:
    "His line's row filed after it was heard: its words go into the place it took then."
    if (r := get(store, tid, line_id)) and r['kind'] == 'line' and not (r.get('text') or r.get('files')):
        from . import general
        update(store, tid, line_id, at=c['CreatedAt'], **general.his_line(c))


@_safe
def answered(store, tid: int, cid: int, actor: str, body: str, created: str) -> None:
    """An answer filed (an ASSISTANT_TYPE comment): the turn at work ends with its words - in place, never moved. Taskuary's own note in
    the agent's name (sessionrecord.NOTE_ACTOR) is a note; an answer nothing marked the start of is a turn of its own, where it is filed."""
    from . import general, sessionrecord
    from .conversation import clean
    tid = int(tid)
    words = clean(str(body or ''))
    if actor == sessionrecord.NOTE_ACTOR: return void(put(store, tid, 'note', f'n:c{cid}', {'at': created, 'text': words}, src=f'comment:{cid}'))
    flush(store, tid)
    text, fail = general.failed_line(words)
    t = _newest_turn(store, tid)
    # ...A FAILURE IS ONE PLAIN LINE IN HIS WORDS (say.owner): the provider's raw error stood twice, once as the turn's words and once as its line
    if fail and (raw := fail.strip()):
        from . import say
        text = '' if text.strip() == raw or (raw[:1] in '{[' and raw in text) else text
        fail = say.owner({'kind': 'turn_failed', 'raw': raw})
    done = {'text': text, 'ended': _when(created), 'answer': f'comment-{cid}', **({'fail': fail.strip()} if fail else {})}
    # ...the turn at work, or one his stop or a failure ended that has not said its last words yet - or one a read ended a beat before its
    # answer was filed (walk 35, every Claude task: its session idle between its last words and their comment, the read set the turn done and
    # the answer stood again as a turn of its own, every paragraph drawn twice): words its own steps already said, nothing heard since, are its
    # ...ITS WORDS WRITTEN BEFORE IT READS OVER (said_rest), in the same step as its row: read between the two, a finished turn stood empty
    if t and (t['State'] in LIVE or t['State'] in ('failed', 'stopped') and not json.loads(t['Body'] or '{}').get('answer') or _unfiled(store, t, text)):
        if t['State'] == 'stopped': done = {**done, 'text': ''}       # ...an answer filed after his stop is the record's, never the stopped turn's words
        with store.lock:
            said_rest(store, tid, t['Id'], done['text'], done['ended'])
            turnend.end(store, tid, t['Key'], 'failed' if fail or t['State'] == 'failed' else t['State'] if t['State'] == 'stopped' else 'done', **done)
    else:
        opener(store, tid)                  # ...a task's first answer with no hand-over before it still opens on what started it
        with store.lock:
            n = turnend.begin(store, tid, f'a:c{cid}', {'started': _when(created), **done}, state='failed' if fail else 'done', src=f'comment:{cid}')
            said_rest(store, tid, n, text, done['ended'])


def said_rest(store, tid: int, turn: int, text: str, at: float = None) -> None:
    """THE AGENT'S WORDS HAVE ONE WRITER (one transcript, pass 4; AGENT-MATRIX flaw 9): what streamed is turn row `turn`'s steps; of the words it
    ended with (`text`: an answer filed, a run's last words) only what they did not say is written - once, now, as its own step at the turn's foot
    (`said:<turn>`; a road that streams none: all of it). A read never works it out again. Written where a card waits too: kept there with the
    rest of the turn, under the card (waits_from)."""
    from .conversation import unsaid
    if not str(text or '').strip(): return
    with store.lock: said = [json.loads(r['Body'] or '{}') for r in store.cx.execute("SELECT Body FROM chatlog WHERE Parent=? AND Kind='step'", (int(turn),))]
    if (rest := unsaid(str(text), said)).strip(): put(store, tid, 'step', f'said:{int(turn)}', {'k': 'said', 'text': rest}, parent=int(turn), at=at)


def said_old(cx) -> None:
    """ONCE PER STORE: a finished turn filed before its words were written as its rows (pass 4) gets them, as said_rest writes them - at its foot.
    Under the opening store's own connection."""
    from .conversation import unsaid
    if cx.execute("SELECT 1 FROM setting WHERE Name='chatlog_said'").fetchone(): return
    for t in cx.execute("""SELECT Id, TaskId, Body, At FROM chatlog WHERE Kind='turn' AND Body LIKE '%"text"%'""").fetchall():
        if not (text := str(json.loads(t[2] or '{}').get('text') or '')).strip(): continue
        said = [json.loads(r[0] or '{}') for r in cx.execute("SELECT Body FROM chatlog WHERE Parent=? AND Kind='step'", (t[0],))]
        if not (rest := unsaid(text, said)).strip(): continue
        cx.execute('INSERT OR IGNORE INTO chatlog (TaskId, Key, Kind, Parent, At, Body) VALUES (?,?,?,?,?,?)',
                   (t[1], f'said:{t[0]}', 'step', t[0], t[3], json.dumps({'k': 'said', 'text': rest})))
    cx.execute("INSERT OR IGNORE INTO setting (Name, Value) VALUES ('chatlog_said', '1')")


def _unfiled(store, t, text: str) -> bool:
    "A turn that ended with no answer filed, nothing heard after it, whose own said steps hold words of this answer: one text, one turn."
    if t['State'] != 'done' or json.loads(t['Body'] or '{}').get('answer') or not str(text or '').strip(): return False
    from .conversation import unsaid
    with store.lock:
        if store.cx.execute(f"SELECT 1 FROM chatlog WHERE TaskId=? AND Parent IS NULL AND Id>? AND Kind IN ({','.join('?' * len(INPUTS))}) LIMIT 1",
                            (t['TaskId'], t['Id'], *INPUTS)).fetchone(): return False
        steps = [json.loads(r['Body'] or '{}') for r in store.cx.execute("SELECT Body FROM chatlog WHERE Parent=? AND Kind='step'", (t['Id'],))]
    # ...a turn its card began (_own_turn) said nothing yet: this answer is its words
    return bool(json.loads(t['Body'] or '{}').get('card')) or unsaid(str(text), steps) != str(text)


def void(_): return None


@_safe
def ran(store, tid: int) -> None:
    """A ROUTINE'S RUN OF STEPS IS ITS TASK'S TURN (flow.turn), written as it goes: each step under it in order, at work while the run has the
    task (workflows.at_work), its last word once it is over. One key for the run (`run:<task>:<run>`), so a task read mid-run goes on in place."""
    from . import flow, workflows
    from .conversation import stamp
    tid = int(tid)
    if not (ft := flow.turn(store, tid, workflows.at_work(tid))): return
    opener(store, tid)              # ...under what started it, its first run's chat opens on the routine as every task's opens on its item
    key, skip, at = ft['id'], 0, {}
    # ...AND WHAT IT DOES AFTER HIS PRESS IS A NEW TURN UNDER THE CARD (rule 10: what comes back comes at the bottom): a run that stopped on a
    # step for his yes ended its turn there, its words his record; going on, it is the next part (`<run>+<steps before>`), never that turn rewritten
    with store.lock:
        segs = [dict(r) for r in store.cx.execute("SELECT * FROM chatlog WHERE TaskId=? AND Kind='turn' AND (Key=? OR substr(Key, 1, ?)=?) ORDER BY Id",
                                                   (tid, key, len(key) + 1, f'{key}+'))]
    n, said = 0, json.loads(segs[-1]['Body'] or '{}').get('text') if segs else ''
    if segs:
        with store.lock: n = store.cx.execute(f"SELECT COUNT(*) FROM chatlog WHERE Kind='step' AND Key NOT LIKE 'said:%' AND Parent IN ({','.join('?' * len(segs))})",
                                              [s['Id'] for s in segs]).fetchone()[0]
    # ...only a run that WENT ON is a new part: words that came late to a turn that had none are that turn's own, never a turn under its agent's answer (2026-12-26)
    if segs and segs[-1]['State'] not in LIVE and (ft['state'] in LIVE or len(ft['steps']) > n or (said and ft['text'] and said != ft['text'])):
        skip = n
        key, at = f'{key}+{skip}', {'at': stamp(now := time.time()), 'started': now}
    elif segs: key, skip = segs[-1]['Key'], int(segs[-1]['Key'].rsplit('+', 1)[1]) if '+' in segs[-1]['Key'] else 0
    if skip and (old := _row(store, tid, key)): at = {'at': json.loads(old['Body'] or '{}').get('at'), 'started': json.loads(old['Body'] or '{}').get('started')}
    head = {'at': ft['at'], 'started': ft['started'], **at}
    turnend.begin(store, tid, key, {**head, 'road': 'run', 'ended': ft['ended'], 'text': ft['text']} if ft['state'] == 'done' else {**head, 'road': 'run'}, state=ft['state'], src=f'run:{tid}')
    for i, s in enumerate(ft['steps'][skip:], skip): put(store, tid, 'step', f'{key}:s{i}', s, parent=key)
    if ft['state'] == 'done' and (t := _row(store, tid, key)): said_rest(store, tid, t['Id'], ft['text'], ft['ended'])


@_safe
def at_work(store, tid: int, sid: str = '') -> None:
    "The turn the agent has the prompt of: starting until then, working from its first word on (its road's own `prompt`)."
    turnend.working(store, tid, sid)


ENDS = ('stopped_turn', 'close_from_assistant')      # ...his stop and his close end the turn they were pressed under, and never wait
@_safe
def pressed(store, tid: int, aid: int, action: str) -> None:
    """His press (an audit row of his whose words general.PRESSES says): appended where he made it, under a turn at work too - Taskuary's note
    of what HE did, on the left at its moment (the owner, 2026-12-01: "You signed in to ..." stood on the right by the box, as if he had typed
    it, under the turn at work - "this card is notification to user which should be on left side card"). Its agent hears it by its events as
    ever; a hearing later leaves it where it stands (put). His stop or close ends the turn at work, in place."""
    from . import general
    if action not in general.PRESSES: return
    m = next((m for m in general.press_lines(store, tid) if m['id'] == f'press-{aid}'), None)
    if not m: return
    # ...and so does Remind me with a day: it puts the agent to rest (remind.rest stops its turn), so no turn would ever hear it - kept for one,
    # the line stood by the box while the turn ran and was gone the moment it stopped
    stops = action == 'stopped_turn' or action == 'remind' and bool(_detail(store, aid).get('to'))
    with store.lock:            # ...the turn it ends and the press under it in one hold: no turn begins between them (heard reads _halted under it)
        live = store.cx.execute("SELECT * FROM chatlog WHERE TaskId=? AND Kind='turn' AND Parent IS NULL AND " + turnend.LIVE_SQL + " "
                                "ORDER BY Id DESC LIMIT 1", (int(tid),)).fetchone()
        if live and (stops or action in ENDS): turnend.close_row(store, tid, live['Key'], 'stopped' if stops else 'done')
        put(store, tid, 'press' if m.get('press') else 'note', f'p:{aid}', {'at': m['createdAt'], 'text': m['content'][0]['text'],
            **({'perm': m['perm']} if m.get('perm') else {}), **({'stay': True} if m.get('stay') else {}), **({'stop': True} if action == 'stopped_turn' else {})}, src=f'audit:{aid}')
def _detail(store, aid: int) -> dict:
    try: return json.loads((store._one('SELECT Detail FROM audit WHERE Id=?', (int(aid),)) or {}).get('Detail') or '{}') or {}
    except (TypeError, ValueError): return {}


def no_ai(store, task: dict) -> dict:
    """{off, switch} of a task whose newest turn failed, where the AI that ran it cannot take a call now (brainroute.off: its budget spent, out
    of reach, resting on its limit): `off` its name and why - a Try again could only fail again - and `switch` where another AI is ready here
    for this work, its way on (the owner, 2026-12-09: the AI picker at the task's head, whose pick goes on with the work). {} where it can."""
    from . import agents, brainroute, general
    pick, _ = brainroute.ran_pick(store, task['TaskId'])
    if not (why := brainroute.off(store, pick)): return {}
    ready = agents.coding_options(store) if str(task.get('Kind') or '').lower() in agents.CODING_KINDS else [{**o, 'value': o['pick']} for o in general.brain_options(store)]
    return {'off': f'{brainroute._said(store, pick)} {why}', 'switch': any(o['value'] != pick and o.get('ready', True) for o in ready)}


@_safe
def left(store, tid: int, cid: int, line: str) -> None:
    "What turn `cid` (its answer's comment) left behind as it stopped (general.left_behind): kept on its row, drawn once under its failed line."
    with store.lock:
        t = store.cx.execute("SELECT Key, Body FROM chatlog WHERE TaskId=? AND Kind='turn' AND Parent IS NULL ORDER BY Id DESC LIMIT 5", (int(tid),)).fetchall()
    if (k := next((r['Key'] for r in t if json.loads(r['Body'] or '{}').get('answer') == f'comment-{int(cid)}'), None)): update(store, tid, k, behind=line)


@_safe
def failed(store, tid: int) -> None:
    "A try that failed ends where it failed (conversation.failed_try): the turn at work is over, failed - its line is the answer filed after."
    with store.lock:
        live = store.cx.execute("SELECT Key FROM chatlog WHERE TaskId=? AND Kind='turn' AND Parent IS NULL AND " + turnend.LIVE_SQL + " "
                                "ORDER BY Id DESC LIMIT 1", (int(tid),)).fetchone()
    if live: turnend.close_row(store, tid, live['Key'], 'failed')


def his(body) -> dict:
    from . import general
    return general.his_line(body)


# ── STEPS: every road's record as the one step shape, written as it comes (stage 3) ──────────────────────────────────────────────────────
def one_step(s: dict) -> dict:
    """A step as every road writes it: what was done in plain words (`text` - its description where it gave one, else what it ran or read),
    the real command beside it (`detail`), the file it made or changed, its edit, status, output and error kept. One shape whatever the road."""
    from .sessionrecord import _args, _cut, _target
    k = s.get('k')
    # ...the agent's words as he reads them on every road (conversation.clean)
    if k == 'said' and s.get('text'):
        from .conversation import clean
        s = {**s, 'text': clean(s['text'])}
    if k != 'tool': return {x: s[x] for x in ('k', 'text', 'items', 'status', 'name', 'id', 'output') if s.get(x) not in (None, '')}
    a = s.get('args') if isinstance(s.get('args'), dict) else {}
    cmd = a.get('command') or a.get('cmd')
    cmd = ' '.join(map(str, cmd)) if isinstance(cmd, list) else str(cmd or '')
    desc = str(a.get('description') or '').strip()
    out = {'k': 'tool', 'name': str(s.get('name') or 'tool'), 'text': _cut(desc, 200) if desc else s.get('text') or _target(a) or cmd}
    if desc and cmd: out['detail'] = _cut(cmd, 4000)
    elif s.get('detail'): out['detail'] = s['detail']
    if (kept := _args(a)): out['args'] = kept
    for x in ('file', 'edit', 'status', 'output', 'out', 'id', 'parent', 'did', 'why', 'title', 'tool_kind', 'paths'):
        if s.get(x) not in (None, '', {}): out[x] = s[x]
    if s.get('id'): out['call'] = str(s['id'])          # ...the agent's own id for it, kept beside the row's key: a permission asked names it
    # ...AND THE BROWSER TOOL'S CALL IN THE GATE'S OWN WORDS (walk 28: every fill, upload and click read "Looked at the page (5 times)" on the page
    # and "Opened fill" here - two readings of one call): what it did, from its own act, on every surface (the page takes `did`)
    if 'did' not in out and str(out['name']).rsplit('__', 1)[-1] == 'browser' and a.get('act'):
        from .browsergate import tool_said
        out['did'] = tool_said(a)
    # ...AND HIS SKILL READ BY ANOTHER DOOR IS THE SKILL READ (skills.read_by): find_tools by its name, or its SKILL.md opened, is the `skills` row
    from . import skills
    if (slug := skills.read_by(out['name'], a)):
        out.update(name=f"{out['name'].rsplit('__', 1)[0]}__skills" if '__' in out['name'] else 'skills', args={'skill': slug})
    return out


import weakref as _weakref
# ...WHAT EACH ROAD HAS WRITTEN, PER STORE (CI, 2026-11-19: a poll read differently from the one before on a busy runner): keyed by task and
# session alone, one store's record of what it wrote stood for another's - a test's store at the same task id - and steps went unwritten
_FEEDS = _weakref.WeakKeyDictionary()
def _feeds(store) -> dict:
    try: return _FEEDS.setdefault(store, {})
    except TypeError: return {}
def _ms() -> str: return f'{time.time_ns() // 1_000_000}'


# ONE ROW PER THING THE AGENT DID, KEYED BY ITS OWN ID (the owner, 2026-11-23: adopt the open-source model - Zed, Toad, agent-shell): a tool call
# is the row s:<sid>:<toolCallId>, a message s:<sid>:m:<messageId>, the turn's plan s:<sid>:plan:<run>. Each update patches its own row and
# nothing else - never a re-reading of the whole turn written back by its place in it, where a step that came between shifted every row after
@_safe
def feed(store, tid: int, sid: str, road: str, event, keep: bool = False) -> None:
    """ONE EVENT OF A ROAD'S RECORD, as it comes. An ACP update ('acp') is the record; a trace event ('trace': stream-json, Codex's JSONL, the
    API agent's loop) is first said as the ACP updates it stands for (conversation.acp_of_trace). `keep`: the updates are the task's own
    record too (codingchat.record_general - a coding session keeps its own)."""
    if not store or not tid or event is None: return
    # ...his stop is his press's line in the chat, never an error step of the turn (the trace marks it: general.send_prompt)
    if isinstance(event, dict) and event.get('type') == 'error' and isinstance(event.get('detail'), dict) and event['detail'].get('stop'): return
    f = _feeds(store).setdefault((int(tid), sid), {'run': _ms(), 'n': 0, 'k': 0, 'ents': {}, 'ids': {}, 'last': None, 'dirty': set()})
    if road == 'trace':
        if not isinstance(event, dict): return
        if event.get('type') == 'prompt': f['run'], f['acp'] = _ms(), False          # ...a run begins: what it numbers is its own
        # ...A RUN OVER ACP IS ITS UPDATES (agents.run_acp hands them in): its trace's tool calls and words are their echo, never a second row
        if f.get('acp') and event.get('type') != 'error': return
        from .conversation import acp_of_trace
        f['n'] += 1
        ups = [_own_ids(f, u) for u in acp_of_trace(event, f['n'])]
    else:
        if not isinstance(event, dict): return
        f['acp'], ups = True, [event]
    for u in ups:
        if keep:
            from . import codingchat
            codingchat.record_general(tid, sid, u)
        _upsert(store, tid, sid, f, u)


def _own_ids(f: dict, u: dict) -> dict:
    "A trace road's ids made its run's own: `tool-0` and Codex's `item_0` begin again every run, and a message has none."
    if u.get('sessionUpdate') == 'tool_call':
        raw = str(u['toolCallId']); u['toolCallId'] = f['ids'][raw] = f"{f['run']}.{raw}"
        if (par := (u.get('_meta') or {}).get('parentToolUseId')): u['_meta'] = {**u['_meta'], 'parentToolUseId': f['ids'].get(par, par)}
    elif u.get('sessionUpdate') == 'tool_call_update': u['toolCallId'] = f['ids'].get(str(u['toolCallId']), f"{f['run']}.{u['toolCallId']}")
    elif u.get('messageId'): u['messageId'] = f"{f['run']}.{u['messageId']}"
    return u


CHUNK_S, OUT_KEEP, ENTS = 0.25, 20000, 600
_MSG = ('agent_message_chunk', 'agent_thought_chunk', 'user_message_chunk')
def _delta_only(u: dict) -> bool:
    return u.get('sessionUpdate') == 'tool_call_update' and set(u) <= {'sessionUpdate', 'toolCallId', '_meta', '_at', '_t'} and \
        set((u.get('_meta') or {})) <= {'terminal_output_delta'}


def _upsert(store, tid: int, sid: str, f: dict, u: dict) -> None:
    "One update into the one thing it is of - its row patched in place, or appended where it first came. Session state is no row."
    from .acp import _text_of
    from .acphelpers import parent_of
    kind, now, chunky = u.get('sessionUpdate'), time.time(), False
    if (u.get('_meta') or {}).get('reasoning'): return  # ...what it thinks is the working line's (acp.prompt `thinks`)
    if kind in _MSG and parent_of(u): return            # ...a helper's words are its report's, never a line of the lead's (acphelpers)
    if kind in ('tool_call', 'tool_call_update'):
        if not (ref := str(u.get('toolCallId') or '')): return
        e = f['ents'].setdefault(ref, {'ups': []})
        last = e['ups'][-1] if e['ups'] else None
        # ...a command's output as it streams is one growing tail on its call, never an update kept per delta (kept to its head)
        if (chunky := _delta_only(u)) and last is not None and _delta_only(last):
            d = last['_meta']['terminal_output_delta']
            d['data'] = (str(d.get('data') or '') + str(u['_meta']['terminal_output_delta'].get('data') or ''))[:OUT_KEEP]
        else: e['ups'].append({**u, '_meta': {**(u.get('_meta') or {})}} if chunky else u)
        # ...and an answer of ours its agent never read is known here, whatever road the call came by (agenttools.ended)
        if u.get('status') in ('completed', 'failed'):
            from .agenttools import ended
            meta = {k: v for x in e['ups'] for k, v in (x.get('_meta') or {}).items()}
            ended(store, tid, {'name': (meta.get('taskuary') or {}).get('tool'), **{k: v for x in e['ups'] for k, v in x.items() if v}, '_meta': meta}, u['status'] == 'completed')
    elif kind in _MSG:
        unnamed = not u.get('messageId')
        if unnamed and f['last'] != (kind, True): f['k'] += 1
        ref = f"{'n' if kind == 'agent_thought_chunk' else 'm'}:{u.get('messageId') or f'''{f['run']}.{f['k']}'''}"      # ...a note and the words after it can be one message's
        e = f['ents'].get(ref)
        if e is None: e = f['ents'][ref] = {'ups': [{**u, 'content': {'type': 'text', 'text': _text_of(u.get('content'))}}]}
        else: e['ups'][0]['content']['text'] += _text_of(u.get('content'))
        chunky, f['last'] = True, (kind, unnamed)
    # ...ONE PLAN, REPLACED WHOLE (the ACP spec: each plan update carries every entry): one row, its first place kept - by its planId where the
    # agent names one (the newer plan_update), else the run's; a plan the agent removed stays as it last stood, as Zed keeps a finished one
    elif kind in ('plan', 'plan_update'):
        ref = f"plan:{u.get('planId') or f['run']}"; e = f['ents'][ref] = {**f['ents'].get(ref, {}), 'ups': [{**u, 'sessionUpdate': 'plan'}]}
    elif kind == 'error': f['n'] += 1; ref = f"e:{f['run']}.{f['n']}"; e = f['ents'][ref] = {'ups': [u]}
    elif kind == 'compaction_update':
        ref = f"c:{u.get('compactionId')}"; e = f['ents'].setdefault(ref, {'ups': []}); e['ups'].append(u)
    else: return            # ...commands, mode, usage: the session's state (acp.ACPClient), never a line of the chat
    if kind not in _MSG: f['last'] = (kind, False)
    # ...words a token at a time are written a few times a second, and what is held is written once it settles (_settle)
    if chunky and e.get('j') is not None and now - e.get('at', 0) < CHUNK_S: f['dirty'].add(ref); return _settle(store, tid, sid, f)
    for r in [r for r in f['dirty'] if r != ref]: _put(store, tid, sid, f, r)
    _put(store, tid, sid, f, ref)
    while len(f['ents']) > ENTS: f['ents'].pop(next(iter(f['ents'])))


# ...ON A CLOCK, NEVER ON THE NEXT THING IT DOES (his live chat, 2026-11-25: "I", then 10-20 s of Thinking, then the rest): a message's first
# token was written, the rest of the sentence came a beat later and was held, and the model then reasoned or wrote a tool call's input -
# nothing else came to write it. What is held is written CHUNK_S after it was held, whatever comes next
def _settle(store, tid: int, sid: str, f: dict) -> None:
    if f.get('settle'): return
    def go():
        f['settle'] = None
        if not (getattr(store, '_closed', False) or getattr(store, '_closing', False)):
            for r in list(f['dirty']): _put(store, tid, sid, f, r)
    f['settle'] = t = threading.Timer(CHUNK_S, _safe(go)); t.daemon = True; t.start()


def _put(store, tid: int, sid: str, f: dict, ref: str) -> None:
    from .conversation import acp_steps, spoken
    with f.setdefault('lock', threading.RLock()):          # ...the clock's write and the stream's are one at a time (_settle)
        f['dirty'].discard(ref)
        if not (e := f['ents'].get(ref)) or not (got := acp_steps(e['ups'])): return
        if (s := spoken(got[0])).get('k') in ('you', 'brief', 'thought'): return       # ...his lines and Taskuary's briefs are the hand-over's, never a step
        x = one_step(s)
        e['at'] = time.time()
        # ...AND WHEN A CALL ENDED, as its row's own time says when it began: how long it took and what ran beside it are read off the two
        if x.get('status') in ('completed', 'failed'): x['end'] = e.setdefault('end', e['at'])
        else: e.pop('end', None)
        if e.get('j') == (j := json.dumps(x, sort_keys=True, default=str)): return
        # ...the row IS the step as it now reads: what it no longer says (an ask answered) is cleared, never left from the read before
        was, e['j'], e['keys'] = e.get('keys') or (), j, set(x)
        # ...a plan is the turn's that last updated it (the newest plan in the newest turn): one updated after his line never redraws above it
        n = step(store, tid, sid, ref, {**{k: None for k in was if k not in x}, **x}, state=x.get('status'), turns=x.get('k') == 'plan')
        if x.get('k') == 'error': _ends_failed(store, tid, n, str(x.get('text') or ''))
        from . import live
        if live._clients and (p := pushed(store, tid, n)): live.emit(live.RUN, task_id=int(tid), steps=[p])     # ...the open chat patches this row


def _ends_failed(store, tid: int, n: int, why: str) -> None:
    """AN ERROR ENDS THE TURN IT CAME IN, FAILED, ITS WORDS THE TURN'S FAILED LINE (an ACP coding turn that hit its plan's limit files no answer:
    it read "done", the notice twice - the CLI's words and the error step - with nothing to say it failed). An answer filed after it says it in
    its own words (answered); one already filed is not written over."""
    from .failures import cli_quota
    with store.lock:
        t = store.cx.execute('SELECT t.* FROM chatlog s JOIN chatlog t ON t.Id=s.Parent WHERE s.Id=?', (int(n),)).fetchone()
        if not t or (b := json.loads(t['Body'] or '{}')).get('answer') or b.get('fail') or t['State'] == 'stopped': return
        _update(store, tid, dict(t), 'failed', {'fail': cli_quota(why) or why.strip()}); store.cx.commit()
    _poke(store, tid)


@_safe
def flush(store, tid: int) -> None:
    "What the roads of task `tid` still hold back (a sentence's last tokens): written now - its answer is filed, or its turn ended."
    if not store or not tid: return
    for (t, sid), f in list(_feeds(store).items()):
        if t == int(tid):
            for r in list(f.get('dirty') or ()): _put(store, tid, sid, f, r)


LEVELS = ('summary', 'steps', 'everything')
SETTING = {'coding': 'chat_detail_coding', 'other': 'chat_detail_other'}
SHIPPED = {'coding': 'everything', 'other': 'summary'}
IN_SIGHT = ('said', 'show', 'view')       # ...what the agent put in front of him: never folded away (SHOWN is show's own sid)
def level_of(store, task: dict, own: str = None) -> str:
    "The task's own level, else its kind's default from Settings (chat_detail_coding / chat_detail_other), else what ships."
    side = 'coding' if (task or {}).get('Kind') == 'coding' else 'other'
    return own if own in LEVELS else (v if (v := store.get_setting(SETTING[side], '')) in LEVELS else SHIPPED[side])


# ...EVERY TOOL CALL IS ONE ROW (the owner, 2026-11-19: "better showing what tools are run on the canvas but not a billion details"): its outcome
# in a few words where known, its output only behind the row - capped. ITS WORDS ARE THE PAGE'S ALONE (website/src/agentSteps.js, from what the
# tool is and what it answered - the design judge, walk 2, 2026-12-07: "Read 2026-06-01", "Ran bakery", "Used owner_memory" were a second namer
# here, guessing a verb off the tool's name). Only what the server alone knows rides on the row: a gated act's own words (`did`, browsergate)
OUT_N = 1500


def outcome(s: dict) -> str:
    "Its outcome in a few words, where its record says one: failed, a test run's own count, the number of results."
    import re
    out = str(s.get('output') or s.get('out') or '')[-2000:]
    # ...read from the first of its words on (a scan for a number at every character of 2,000 was a fifth of a task open)
    at = min((i for w in (' passed', ' failed', ' error') if (i := out.find(w)) >= 0), default=-1)
    if at >= 0 and (m := re.findall(r'(\d+) (passed|failed|errors?)\b', out[max(0, at - 24):])): return ', '.join(f'{n} {w}' for n, w in m[-2:])
    if s.get('status') == 'failed': return 'failed'
    return ''


def _capped(out: str) -> dict:
    out = str(out or '')
    return {} if not out else {'output': out} if len(out) <= 2 * OUT_N else {'output': f"{out[:OUT_N]}\n…\n{out[-OUT_N:]}", 'size': len(out)}


def tool_rows(steps: list, more: str = '') -> list:
    """A turn's steps with each tool call as its one row (`outcome`, the output capped behind it) - one row per call, always: the same
    call again is the page's to fold (agentSteps' "(3 times)", keyed by its first call), never a row taken out of the list under its key.
    ...AND A PICTURE THE BROWSER TOOK, READ BACK, IS ITS LOOK AT THE PAGE (walk 28: "read page-052853.png" - the file name of a working
    screenshot as a step): a read of the file a browser call of this turn said it saved."""
    import os, re
    shots, out = set(), []
    for s in steps:
        if s.get('k') == 'tool' and str(s.get('name')).rsplit('__', 1)[-1] == 'browser':
            shots |= {os.path.basename(p.replace('\\', '/')) for p in re.findall(r'saved(?: to)? (\S+?\.png)', str(s.get('output') or s.get('out') or ''), re.I)}
        f = s.get('file') or (s.get('args') or {}).get('file_path') or (s.get('args') or {}).get('path') or ''
        if s.get('k') == 'tool' and not s.get('did') and f and os.path.basename(str(f).replace('\\', '/')) in shots:
            s = {**s, 'did': 'Looked at the picture of the page'}
        out.append(s if s.get('k') != 'tool' else tool_row(s, more))
    return out


# A FINISHED TURN'S TOOL OUTPUT IS NOT SENT WITH ITS CHAT (the owner, 2026-12-04: "loading of tasks still is not instant" - a 664-row task's
# open answer was 2.2 MB, each turn 100-270 KB of command output drawn shut behind its row): a row whose output is longer than SHORT carries
# its size (`cut`) - its turn says where it is fetched when he opens it (`more`: turn_outputs) - and what its shut row is drawn from: the number
# of results a JSON answer holds (`count`, agentSteps.countOf). A failed call and an own tool's refusal keep theirs: their row is worded from it;
# and what `show` handed him is drawn from its answer (viewSpec.filesOf, viewOf), never shut
SHORT = 400


def _count(out: str):
    "The number of results a JSON answer holds, where it is one (a list, or one under data/results/items/messages/hits) - else None."
    try: j = json.loads(out.replace(' ⏎ ', '\n'))
    except ValueError: return None
    j = j if isinstance(j, list) else next((j.get(k) for k in ('data', 'results', 'items', 'messages', 'hits') if isinstance(j, dict) and isinstance(j.get(k), list)), None)
    return len(j) if isinstance(j, list) else None


def _cut(s: dict, out: str, more: str) -> dict:
    """What a finished turn's row carries of its output: all of it (capped) where it is short, failed or a refusal - else only its facts. What
    `show` answered rides WHOLE: its view is drawn from the spec at its end (viewSpec.viewOf), and capped to its head and tail a plot of more than
    2 x OUT_N characters - a heatmap's 84 cells - lost its middle and stood as a folded step, never drawn (the bakery demo, 2026-12-05). The
    server's own caps (viewspec CAPS plot, chars) already bound it."""
    if s.get('name') == 'review_exchange' or SHOW.fullmatch(str(s.get('name') or '')): return {'output': out} if out else {}
    if not more or len(out) <= SHORT or s.get('status') == 'failed': return _capped(out)
    j = out.lstrip()[:1] in '[{' and len(out) <= 2 * OUT_N
    if j and out.lstrip()[:1] == '{':
        try:
            if json.loads(out).get('ok') is False: return _capped(out)
        except (ValueError, AttributeError): pass
    # ...and a helper's report by what it opens on, the line under its row (agentSteps.helperLine)
    return {'cut': len(out), **({'count': n} if j and (n := _count(out)) is not None else {}), **({'said': w} if s.get('name') in ('Agent', 'Task') and (w := _opens(out)) else {})}


def _opens(out: str) -> str:
    "A report's first line of words, its marks off, never a heading over them - as the page reads a whole one (agentSteps.firstSaid)."
    import re
    ls = [l for l in map(str.strip, out.splitlines()) if any(c.isalnum() for c in l) and not re.match(r'```|#|\|', l)]
    return re.sub(r'\*\*|__|`', '', re.sub(r'^([-*•]|\d+[.)])\s+', '', ls[0]))[:160] if ls else ''


# ...AND SO IS ITS EDIT'S DIFF (2026-12-04: a turn of an AI card's agent rode with 100-250 KB - each edit its whole file before and after, as ACP
# hands it, conversation.acp_of_trace): a long one carries what its shut row says - "Edited totals.py (+12 −3)" - and its diff comes with the
# outputs when he opens it (turn_edits). The counts are the page's own (diffView.lineOps): lines removed and added, past the common head and tail
EDIT_SHORT, DIFF_CAP = 2000, 4_000_000
_AT_WORK = ('kind', 'state', 'at')


def _lines(t) -> list:
    "A text's lines as the page splits them (diffView.linesOf)."
    ls = str(t or '').replace('\r\n', '\n').split('\n') if t else []
    return ls[:-1] if ls and ls[-1] == '' else ls


def _lcs(a: list, b: list) -> int:
    "The length of the longest common run of lines `a` and `b` (bit-parallel: a few big-number steps a line)."
    mask, at = (1 << len(b)) - 1, {}
    for j, x in enumerate(b): at[x] = at.get(x, 0) | (1 << j)
    v = mask
    for x in a: u = v & at.get(x, 0); v = ((v + u) | (v - u)) & mask
    return len(b) - bin(v).count('1')


def _changed(old, new) -> tuple:
    "(added, removed) lines from `old` to `new`, as the page's diff counts them (diffView.lineOps)."
    a, b = _lines(old), _lines(new)
    p = next((i for i, (x, y) in enumerate(zip(a, b)) if x != y), min(len(a), len(b)))
    s = next((i for i, (x, y) in enumerate(zip(reversed(a[p:]), reversed(b[p:]))) if x != y), min(len(a), len(b)) - p)
    A, B = a[p:len(a) - s], b[p:len(b) - s]
    same = 0 if len(A) * len(B) > DIFF_CAP else _lcs(A, B)
    return len(B) - same, len(A) - same


def edit_stat(e: dict) -> tuple:
    """(added, removed, all added) of an edit as its row draws it (chatStream.editRow over diffView.editHunks): its own hunks, a patch's lines,
    or its parts' before and after."""
    if isinstance(e.get('hunks'), list): ls = [l for h in e['hunks'] for l in (h or {}).get('lines') or []]
    elif e.get('patch') is not None:
        ls, on = [], False
        for l in str(e['patch']).replace('\r\n', '\n').split('\n'):
            if l.startswith('@@'): on = True
            elif on and l[:1] in (' ', '+', '-', '\\'): ls.append(l)
            elif not on and l[:1] in ('+', '-') and not l.startswith(('+++ ', '--- ')): on = True; ls.append(l)
    else:
        parts = [p for p in e.get('parts') or [] if isinstance(p, dict)]
        got = [_changed(p.get('old'), p.get('new')) for p in parts]
        plus, minus = sum(x[0] for x in got), sum(x[1] for x in got)
        return plus, minus, plus > 0 and minus == 0 and all(not _lines(p.get('old')) for p, x in zip(parts, got) if x[0])
    plus, minus = sum(1 for l in ls if l[:1] == '+'), sum(1 for l in ls if l[:1] == '-')
    return plus, minus, bool(ls) and plus == len(ls)


def _size(e: dict) -> int: return sum(len(str(v)) for p in e.get('parts') or [] if isinstance(p, dict) for v in p.values()) + len(str(e.get('patch') or '')) + \
    sum(len(str(l)) for h in e.get('hunks') or [] if isinstance(h, dict) for l in h.get('lines') or [])


def with_stat(step: dict) -> dict:
    "A step as it is written: a long edit with its counts (`stat`, edit_stat) worked out once, here - never on every read of the chat."
    e = step.get('edit')
    if not isinstance(e, dict) or e.get('stat') or _size(e) <= EDIT_SHORT: return step
    return {**step, 'edit': {**e, 'stat': list(edit_stat(e))}}


_STATS: dict = {}                      # ...a row written before its counts were: worked out once in this run, by its key and size


def _edit_cut(s: dict, more: str) -> dict:
    "What a finished turn's edit row carries of its diff: all of it where it is short - else its counts (`cut`: its size)."
    e = s.get('edit')
    if not more or not isinstance(e, dict) or (size := _size(e)) <= EDIT_SHORT: return {}
    if not (st := e.get('stat')):
        if len(_STATS) > 4096: _STATS.clear()
        st = _STATS.get(k) if (k := (s.get('id'), size)) in _STATS else _STATS.setdefault(k, edit_stat(e))
    plus, minus, wrote = st
    return {'edit': {'cut': size, 'plus': plus, 'minus': minus, **({'wrote': True} if wrote else {})}}


def _found(s: dict) -> str:
    "What a look for tools was for and the connections it came back with, off its own answer (agenttools' \"NAME (connector_id N\") - read before a finished turn's output is left out."
    q = ' '.join(str((s.get('args') or {}).get('query') or '').split())
    names = dict.fromkeys(re.findall(r'(?:^Done: |\bOn )([^\n.]{1,50}?) \(connector_id \d+', str(s.get('output') or s.get('out') or '')))
    on = [re.sub(r'\s*\(.*\)$', '', n) for n in names]
    return f"Looked for tools{f' for “{q[:59]}…”' if len(q) > 60 else f' for “{q}”' if q else ''} - found {', '.join(on[:4])}{f' and {len(on) - 4} more' if len(on) > 4 else ''}" if on else ''


def tool_row(s: dict, more: str = '') -> dict:
    """One tool call as its row. `more`: where a finished turn's outputs are fetched (turn_outputs) - its long output is left for that (_cut),
    and its long diff (_edit_cut)."""
    if str(s.get('name') or '').rsplit('__', 1)[-1] == 'find_tools' and not s.get('did') and (d := _found(s)): s = {**s, 'did': d}
    row = {**{k: v for k, v in s.items() if k not in ('output', 'out')}, **({'outcome': o} if (o := outcome(s)) else {}),
           **_cut(s, str(s.get('output') or s.get('out') or ''), more), **(e := _edit_cut(s, more))}
    return {**row, 'cut': row.get('cut') or e['edit']['cut']} if e else row


def turn_outputs(store, tid: int, n: int) -> dict:
    "{step id: its output, capped as a row carries it} for turn row `n` of task `tid` - what a finished turn's shut rows left out (_cut)."
    out = {}
    for k, b in _turn_tools(store, tid, n):
        if (o := _capped(b.get('output') or b.get('out')).get('output')): out[k] = o
    return out


def turn_edits(store, tid: int, n: int) -> dict:
    "{step id: its edit} for turn row `n` of task `tid` - the diffs a finished turn's edit rows left out (_edit_cut)."
    return {k: b['edit'] for k, b in _turn_tools(store, tid, n) if isinstance(b.get('edit'), dict) and _edit_cut(b, 'more')}


def _turn_tools(store, tid: int, n: int) -> list:
    with store.pinned_read():
        rows = store._rows("SELECT s.Key, s.Body FROM chatlog s JOIN chatlog t ON t.Id = s.Parent WHERE t.Id=? AND t.TaskId=? AND t.Kind='turn' AND s.Kind='step'",
                           (int(n), int(tid)))
    return [(r['Key'], b) for r in rows if (b := json.loads(r['Body'] or '{}')).get('k') == 'tool']


def pushed(store, tid: int, n: int) -> dict:
    """ONE ROW AS THE PAGE DRAWS IT, PUSHED AS IT IS WRITTEN (the owner, 2026-11-23: words stream into their row) - {turn, step}, the turn its
    row stands in and the step as a read serves it - so the open chat patches that one row in place, never waiting on its next read."""
    from .conversation import _said
    # ...READ AS EVERY PLAIN READ IS, OFF THE WRITER (the walk of 2026-12-10: each step an agent streamed took the writer's lock three times
    # here, and a task's open, every triage write and every press queued behind several agents' steps)
    if not (r := store._one('SELECT s.*, t.Key AS TurnKey FROM chatlog s JOIN chatlog t ON t.Id = s.Parent WHERE s.Id=?', (int(n),))): return {}
    rs = store._rows(f"SELECT * FROM chatlog WHERE TaskId=? AND (Kind='card' AND State='pending' OR Parent IS NULL AND Kind IN "
                     f"({','.join('?' * len(HIS))})) ORDER BY Id", (int(tid), *HIS))
    w = waits_from(rs)[0]          # ...written under a card that waits: kept, drawn once it is settled - but the call it was raised by (_read)
    wc = next((c for c in rs if c['Id'] == w), None); wb = json.loads(wc['Body'] or '{}') if wc else {}
    by = wc and wb.get('after') and wc['Parent'] == r['Parent'] and store._one('SELECT Id FROM chatlog WHERE TaskId=? AND Key=?', (int(tid), wb['after']))
    if r['Id'] > (min(w, by['Id']) if by else w) and r['Key'] != wb.get('after'): return {}
    x = _held(_item(dict(r)), wb) if wc and wc['Parent'] == r['Parent'] else _item(dict(r))
    if x.get('k') == 'tool': x = tool_row(x)
    else:
        if not (x := next(iter(_said([x])), None)): return {}
    return {'tid': int(tid), 'turn': r['TurnKey'], 'step': x}


def detailed(turn: dict, level: str, more: str = '') -> dict:
    """A turn as the level shows it - THE ONE PLACE the detail setting is applied, the same for every brain road. Each tool call is one row in
    plain words (tool_rows). `summary`: its words, what it showed and its cards, every other row behind one line that opens on them (`folded`
    counts them: "12 steps - ran tests, read 3 files"); `steps` and `everything`: every row. A turn at work shows at every level what it says
    and shows as it comes, its rows under the one climbing line - the level decides once it has ended."""
    if turn.get('kind') != 'turn': return turn
    # ...`more`: where its outputs are fetched once it is over (tool_row) - a turn at work carries them, its rows' newest output drawn as it comes
    steps = tool_rows(turn.get('steps') or [], more if turn.get('state') not in LIVE else '')
    # ...and a finished turn's rows without what only a row at work is drawn from: its log row's kind and state, and its clock (a working line's)
    # ...nor its file where its arguments name it (the page reads it off them: chatStream.editOf)
    # ...a call keeps when it began while its end is known: what ran beside what reads the same after the turn (agentSteps.beside)
    if turn.get('state') not in LIVE: steps = [{k: v for k, v in s.items() if (k not in _AT_WORK or k == 'at' and s.get('end')) and not (k == 'file' and v in (s.get('args') or {}).values())}
                                               for s in steps]
    if more and any(s.get('cut') for s in steps): turn = {**turn, 'more': more}
    if level in ('steps', 'everything') and turn.get('state') not in LIVE: return {**turn, 'steps': steps, 'level': level}
    # ...every row stays in its order (`steps`); how many the fold holds is counted (`folded`) - its one line is the page's, said from the rows
    return {**turn, 'steps': steps, 'folded': sum(1 for s in steps if s.get('k') not in IN_SIGHT),
            'level': 'summary' if turn.get('state') not in LIVE else 'live'}


# ── ARRIVALS (stage 4): what opened the task, and what came in while nothing worked ──────────────────────────────────────────────────────
EARLIER = 3600.
OWN = 'own'                     # ownwork.CHANNEL: the task's own row - his ask - never "came in"
def _inputs(store, tid: int) -> bool:
    with store.lock:
        return bool(store.cx.execute(f"SELECT 1 FROM chatlog WHERE TaskId=? AND Parent IS NULL AND Kind IN ('line','arrival') LIMIT 1", (int(tid),)).fetchone())


@_safe
def opener(store, tid: int, at: float = None, above: bool = False, his: bool = False) -> None:
    """THE FIRST TURN'S INPUT, where nothing he typed and nothing that came in opens the chat: his own ask (New - `a:`, his line) or what
    started it (a routine, a report, his promise - `s:`). Appended before the turn it began, once. `above`: what came in is about to be drawn
    first (came_in) - the item goes above it, unless a message of the task is that item itself (started_by `message`). `his`: a line he typed
    is about to open it - the item goes above it, and his line is his ask, said once."""
    from . import ownwork
    from .conversation import idea_card, run_card, started_by, stamp, _mail
    # ...NEVER UNDER A CARD THAT WAITS (the owner, 2026-12-06: "NOTHING SHOULD BE WRITTEN ABOVE OR BELOW.. EVER"): written that late, his ask
    # would read as his line moving the chat past the card (waits_from) and let the agent's words under it
    if _inputs(store, tid): return
    with store.lock:
        from . import cardrow
        if cardrow.waiting(store, tid): return
    t = store.get_task(int(tid)) or {}
    ms = _mail(store, int(tid))
    row = next((x for x in ms if (x.get('Channel') or '') == OWN), None)
    # ...the item that made it first, where one did - his words on it are his line under it, never the item's title in his place
    if (by := started_by(store, t)):
        if not (above and by.get('message')):
            put(store, tid, 'arrival', f's:{tid}', {'who': by['head'], 'head': by['head'], 'channel': by['channel'], 'own': False,
                                                   'at': t.get('CreatedAt'), 'files': 0, 'words': by['words'], **idea_card(store, t), **run_card(store, t)}, src='started', at=at)
    # ...else his own ask - where no message came in to open it (one that did is drawn as it is heard)
    elif not (above or his) and not any((x.get('Channel') or '') != OWN for x in ms) and (said := ownwork.ask(store, t, row)):
        when = row['T'] if row else _when(t.get('CreatedAt'))
        put(store, tid, 'line', f'a:{tid}', {'at': stamp(when), **said}, src='ask', at=at)


def _waits_from(store, tid: int):
    "When his oldest line still waiting for the agent was typed (epoch), or None - what comes in after it waits with it (came_in)."
    from . import general
    led = {r['Ref'] for r in store._rows("SELECT Ref FROM heard WHERE TaskId=? AND Kind='line'", (int(tid),))}
    ws = [w for w in general.waiting_lines(store, int(tid), shown=True) if (w.get('line') or '') not in led]      # ...one already heard is in the chat
    return min(_when(w['at']) for w in ws) if ws else None


# A THREAD THAT JOINS ARRIVES AS EVERY INPUT DOES (the owner, 2026-12-02: "it should be a pending message input on the right side on the bottom
# like every other input. Why is this different?"): each message one arrival where it is found or heard - and one older than the chat's foot (by
# more than a mail held up on its way takes, EARLIER) is never a row of its own, above it or below: it rides on the next message as its chain
# (`earlier`), as a mail's quoted chain rides on it - the newest of them carrying the rest where nothing newer came
CARRIES = "Body LIKE '%\"earlier\"%'"
def _carried(rows) -> set:
    "The keys of the messages the arrival rows `rows` carry as their chain - each in the chat there, never again on its own."
    return {f"m:{e.get('mid')}" for r in rows if r.get('Body') for e in json.loads(r['Body'] or '{}').get('earlier') or []}


def _mail_row(store, x: dict) -> dict:
    """A message as its arrival row holds it (general.mail_row) - and WITH ITS FILES (the closing walks, 2026-12-06: the mail he opened stood
    155 px, then 212 a beat later as a read of its files of its own landed, on every open and reload): the row draws whole at once."""
    from . import general, mailfiles
    b = general.mail_row(store, x)
    # ...each without what it does not hold (an empty field reads the same on the page; `mail` false says a chat's photo is no logo)
    bare = lambda a: {k: v for k, v in a.items() if k == 'mail' or v not in (None, False, '')}
    return {**b, 'atts': [bare(a) for a in mailfiles.of_message(store, x)]} if b.get('files') else b


def _chain(store, ms: list, foot: float) -> list:
    "The messages `ms` that came in together, as their arrivals: [(message, body)] - the older ones on the next one's `earlier`."
    from . import general
    from .conversation import stamp
    old = {x['MessageId'] for x in ms if foot and _when(x.get('SentAt') or x.get('CreatedAt')) < foot - EARLIER}
    on = next((x for x in ms if x['MessageId'] not in old), None) or next((x for x in reversed(ms) if x['MessageId'] in old), None)
    out = []
    for x in ms:
        if x['MessageId'] in old and x is not on: continue
        b = {**_mail_row(store, x), 'joined': stamp(x['T'])}
        if x is on and (e := [general.mail_row(store, y) for y in ms if y['MessageId'] in old and y is not on]): b['earlier'] = e
        out.append((x, b))
    return out


def _unjoin(store, tid: int, rows: list) -> None:
    """A "<name>'s thread joined" line a log still holds (the road the owner's 2026-12-02 ruling deleted) becomes the arrival it stood for, in its
    place: its newest message, the rest its chain - one whose messages have all left the task goes. EACH MESSAGE IS IN THE CHAT ONCE: one the
    log already holds on its own (a pass wrote it in before the line was turned - the row's new key was taken, and every read of the task
    failed on it) is not the row's to say again, and a row with none left goes."""
    from .conversation import _mail
    ms = {x['MessageId']: x for x in _mail(store, tid)}
    for r in rows:
        have = mail_in(store, tid)                             # ...read per row: the row before this one may have just become one of them
        got = [ms[m] for m in (json.loads(r['Body'] or '{}').get('thread') or {}).get('mids') or [] if m in ms and f'm:{m}' not in have]
        if not got: forget(store, tid, r['Key']); continue
        (x, b), = _chain(store, got, float('inf'))
        with store.lock:
            store.cx.execute('UPDATE chatlog SET Key=?, Body=?, Src=?, Rev=Rev+1 WHERE TaskId=? AND Key=?',
                             (f"m:{x['MessageId']}", json.dumps(b, default=str), f"message:{x['MessageId']}", int(tid), r['Key']))
            store.cx.commit()
        _poke(store, tid)


HANDED = 'added'                 # a peernote's Scope: work another task's agent handed to this one (peers._added) - an arrival, as a message is
def _handed(store, tid: int) -> list:
    "The notes handed to task `tid` the chat does not hold yet, as arrivals, oldest first: [(key, body, the note's row)] - by the box until written."
    from .store import task_ref
    head = lambda n: f"From the agent of {task_ref(n['FromTask'])}"
    return [(f"n:{n['PeerNoteId']}", {'who': head(n), 'head': head(n), 'channel': 'agent', 'own': False, 'at': n['CreatedAt'], 'files': 0, 'words': n['Body']}, n)
            for n in store._rows("SELECT * FROM peernote p WHERE ToTask=? AND Scope=? AND NOT EXISTS (SELECT 1 FROM chatlog WHERE TaskId=p.ToTask "
                                 "AND Key='n:'||p.PeerNoteId) ORDER BY PeerNoteId", (int(tid), HANDED))]
def handed(store, tid: int, at: float = None) -> None:
    "Each of them written at the foot - once (its key names it for good)."
    for k, b, n in _handed(store, tid): put(store, tid, 'arrival', k, b, src=f"peer:{n['FromTask']}", at=at)


TRIAGE_HOLD = 60.0               # seconds a message still in triage holds later ones by the box (came_in)
def _card_rows(store, tid: int) -> list:
    "The review rows of the cards of the one line that wait in task `tid`'s chat."
    from . import cardqueue, proposals
    return [r for r in store._rows("SELECT * FROM review WHERE TaskId=? AND Status='pending' ORDER BY ReviewId", (int(tid),)) if cardqueue.in_line(r) and not proposals.passed(r)]
def card_from(store, tid: int, foot: float = None):
    """Does a card stand waiting for his press in task `tid`'s chat - a card of the one line (cardqueue.in_line) the chat has not
    moved past (proposals.passed). Never worked out again from the thread: a message that came in since has not moved the chat past the card -
    it waits by the box until the card is settled. -> since when the oldest of them waits (epoch; `foot`, else now, for one with no row), or
    None: what came in BEFORE it is the thread it was raised on, written above it as ever (a task first opened with its card waiting)."""
    from . import cardqueue, proposals
    from .conversation import ep
    if (at := [ep(r.get('DraftAt') or r['CreatedAt']) or 0. for r in _card_rows(store, tid)]): return min(at)
    # ...EVERY KIND OF CARD THAT WAITS ON HIM, ONE RULE (walk 8, 2026-12-03: by the box at a reply card, chat bubbles under a hand-off's): its
    # agent's question, and a step on a page handed to him, are cards with no review row (taskstate.standing)
    from . import taskstate
    try: return (time.time() if foot is None else foot) if taskstate.standing(store, int(tid)).get('ask') else None
    except Exception: return None


def mail_in(store, tid: int) -> set:
    "The keys (m:<id>) of the messages task `tid`'s chat holds: each arrival's own, and the ones it carries as its chain."
    rows = store._rows(f"SELECT Key, CASE WHEN {CARRIES} THEN Body END AS Body FROM chatlog WHERE TaskId=? AND Kind='arrival'", (int(tid),))
    return {r['Key'] for r in rows} | _carried(rows)


@_safe
def came_in(store, tid: int) -> None:
    """WHAT CAME IN WHILE NOTHING WORKED is appended at the foot as it is found (a turn at work hears it at its end - `heard` - and until then
    it waits by the box), each message as every input is (_chain)."""
    from .conversation import _mail
    tid = int(tid)
    # ...read in one statement - one snapshot, never the writer's lock - and only a chain's body (the load run, 2026-11-24: a 2,000-line chat's
    # every arrival read and parsed under the lock on each poll - 66 s of it in 15 min); the foot rides on every row, and on one with no Key
    rows = store._rows(f"SELECT c.Key, CASE WHEN c.Key LIKE 'j:%' OR c.{CARRIES} THEN c.Body END AS Body, f.a, f.n FROM (SELECT MAX(At) AS a, (SELECT MAX(PeerNoteId) "
                       "FROM peernote WHERE ToTask=? AND Scope=?) AS n FROM chatlog WHERE TaskId=? AND Parent IS NULL) f "
                       "LEFT JOIN chatlog c ON c.TaskId=? AND c.Kind='arrival'", (tid, HANDED, tid, tid))
    foot, note, rows = rows[0]['a'] or 0, rows[0]['n'], [r for r in rows if r['Key'] is not None]
    if (js := [r for r in rows if r['Key'][:2] == 'j:']): _unjoin(store, tid, js); return came_in(store, tid)
    if _live(store, tid): return
    have = {r['Key'] for r in rows} | _carried(rows)
    # ...AND WHAT ANOTHER TASK'S AGENT HANDED OVER, BY THE SAME RULE (the walk of twenty, 2026-12-10: "From the agent of TQ-…" drawn under a reply
    # card that waited): never under a card that waits nor a line of his that does - kept, and drawn here once nothing waits, or as its turn is heard
    if note and f'n:{note}' not in have and card_from(store, tid, foot) is None and _waits_from(store, tid) is None: opener(store, tid, above=True); handed(store, tid)
    # ...AND WHAT A STRANGER WROTE TOO, the moment it is held (the Codex walk's judge, 2026-11-19: a failing CI build hidden 13 minutes behind
    # Trust, then drawn out of order): in its place, in time order - the hold's line and its Trust stand beside it; no agent hears it until then
    if not (new := [x for x in _mail(store, tid) if (x.get('Channel') or '') != OWN and f"m:{x['MessageId']}" not in have]): return
    # ...AND NEVER WHAT CAME AFTER A LINE OF HIS THAT STILL WAITS (the recorded flood, 2026-11-11 - "34, 31, 46"): from his oldest waiting line on,
    # what comes in waits by the box with it, and the hand-over that takes them writes each in the order it came
    if (first := _waits_from(store, tid)) is not None: new = [x for x in new if _when(x.get('CreatedAt') or x.get('SentAt')) < first]      # ...by when it CAME, never its Date
    # ...NOR AHEAD OF A MESSAGE THE STORE TOOK BEFORE IT THAT TRIAGE STILL HOLDS (walk 8, 2026-12-03: a mail and a Teams line of one second,
    # the Teams line drawn first twice - triage finished it first, and each was written as it landed): it waits by the box the moment that
    # takes, and both are written in the order they came. A row stuck in triage holds nothing back past TRIAGE_HOLD
    if new and (t := store._one("SELECT MessageId, CreatedAt FROM message WHERE Status='triaging' ORDER BY MessageId LIMIT 1")) \
            and time.time() - _when(t['CreatedAt']) < TRIAGE_HOLD:
        new = [x for x in new if x['MessageId'] < t['MessageId']]
    if not new: return
    # ...NOR UNDER A CARD THAT WAITS FOR HIS PRESS (locked rule 10: "only his own line may come after it"; walk 7b, 2026-12-03: two messages
    # drawn under a waiting hand-off card): it waits by the box, as under a turn at work, and stands in the chat once the card is settled
    # ...BY WHAT THE RECORDS HOLD, never a clock's second (a message of the card's own second came before it or after it): once the card's row
    # stands, whatever is found waits (the owner, 2026-12-06: "NOTHING SHOULD BE WRITTEN ABOVE OR BELOW.. EVER") - the thread it was raised on
    # was written above it as its row was put (_advance). Before that, only what the ledger took before the card (events.came_after). A card
    # with no row of its own (his question) is measured by when it was asked
    if (w := card_from(store, tid, foot)) is not None:      # ...asked only where something came in
        from . import events
        rids = [r['ReviewId'] for r in _card_rows(store, tid)]
        if store._one("SELECT 1 AS x FROM chatlog WHERE TaskId=? AND Kind='card' AND (State IN ('pending','offer') OR Key IN (%s)) LIMIT 1"
                      % (','.join('?' * len(rids)) or "''"), (tid, *(f'r:{x}' for x in rids))): return
        late = events.came_after(store, tid, rids)
        new = [x for x in new if x['MessageId'] not in late and (rids or _when(x.get('CreatedAt') or x.get('SentAt')) < w)]
    if not new: return
    # ...UNDER WHAT MADE THE TASK (opener - his promise, an idea, a run): drawn first, before the first thing that came in, as a turn's hand-over
    # draws it (the owner, 2026-12-01: a promise task's chat opened on the thread's newest line, nothing of the promise above it)
    opener(store, tid, above=True)
    # ...IN THE ORDER THEY CAME (walk 7b, 2026-12-03: a mail and a Teams line of one second, the Teams line drawn first - triage finished it
    # first): by when the store took each (conversation.came - its second, then its id), never by when triage put it here
    from .conversation import came
    # ...AND WHAT A HAND-OVER WROTE SINCE THE READ ABOVE IS ITS (a run of thirty, pass 2: the worker read at rest, the next turn's hand-over then
    # wrote 02-05 as one chain, and this wrote 03 again under it): checked again and written in one step under the lock heard writes under
    with store.lock:
        if _live(store, tid): return
        rows = [dict(r) for r in store.cx.execute(f"SELECT Key, CASE WHEN {CARRIES} THEN Body END AS Body FROM chatlog WHERE TaskId=? AND Kind='arrival'", (tid,))]
        have = {r['Key'] for r in rows} | _carried(rows)
        if (new := [x for x in new if f"m:{x['MessageId']}" not in have]):
            for x, b in _chain(store, sorted(new, key=came), foot): put(store, tid, 'arrival', f"m:{x['MessageId']}", b, src=f"message:{x['MessageId']}")


# ── THE CARDS (stage 5, D): advance is the only writer of card rows ───────────────────────────────────────────────────────────────────
_ADVANCING, _ADV_LOCK = {}, threading.Condition()        # (store, task) -> [its pass to go once more, the thread at it]
def _pass(store, tid: int) -> None:
    """One pass at a time per task (_advance): a read's and the worker's, side by side, wrote the same card from two snapshots - one settled it
    under the other. A caller that finds a pass at work never runs one beside it: it marks that pass to go once more, and waits for it - but
    never on the pass's own thread, nor holding the store's lock the pass needs."""
    k, me = (id(store), int(tid)), threading.get_ident()
    with _ADV_LOCK:
        if (at := _ADVANCING.get(k)):
            at[0] = True
            if at[1] != me and not getattr(store.lock, '_is_owned', bool)(): _ADV_LOCK.wait_for(lambda: _ADVANCING.get(k) is not at, timeout=10)
            return
        _ADVANCING[k] = at = [False, me]
    try:
        while _ADVANCING.get(k) is at:
            _advance(store, tid)
            with _ADV_LOCK:
                if at[0]: at[0] = False
                else: del _ADVANCING[k]; _ADV_LOCK.notify_all()
    finally:
        with _ADV_LOCK:
            if (gone := _ADVANCING.get(k) is at): del _ADVANCING[k]; _ADV_LOCK.notify_all()
        # ...a pass that failed still owes the one it was asked for (the judge, round 3: the write that asked it was never put): the worker runs it
        if gone and at[0]: advance_soon(store, tid)
advance = _safe(_pass); advance.__name__ = 'advance'      # ...a producer's door never raises; the worker runs the pass itself (_job) and keeps what failed
def _advance(store, tid: int) -> None:
    """The cards on task `tid` (cardqueue.state) into the log: each card that waits is put as a pending card at the chat's foot (_foot_turn)
    - its call is held at it (presswait), so nothing of its agent's is written under it while it waits; a card that stood is updated in place
    as it is pressed, withdrawn or moved past, never moved. Every card is of the one line (cardqueue.in_line): one waits on his screen.
    A card that is over (card.settle) is never read again: what comes of it later is a line of its own at the foot (went)."""
    from . import cardqueue
    from .card import SETTLED_RIDS, settle as settle_card
    from .conversation import unwritten
    from .processing_unread import OWNER_ACTORS
    from .wrapup import OWNER_SID
    tid = int(tid)
    if (id(store), tid) in _FILING: return               # ...one call filing a card of many rows: put once it is filed whole (filing)
    from . import pagestep
    # ...the task's reviews whose card is not over, read once for the line (_promote) and for every card below: nothing between writes a review
    by = {r['ReviewId']: r for r in store.card_reviews(f'rv.TaskId=? AND rv.ReviewId NOT IN ({SETTLED_RIDS}) ORDER BY rv.ReviewId', (tid, tid))}
    _promote(store, tid, reviews=by)
    q = cardqueue.state(store, tid)
    if q['queued']: cardqueue.keep_queued(store, q)
    with store.lock:        # ...every card's key, and each card that is not over whole, its body read once (`b`) - one read; an over card's words stay unread
        cards = [dict(r) for r in store.cx.execute("SELECT Id, TaskId, Key, Kind, Parent, At, Src, State, Rev, Held, Boot, CASE WHEN View IS NULL THEN Body END AS Body, "
                                                   "View IS NULL AS live FROM chatlog WHERE TaskId=? AND Kind='card'", (tid,))]
    keys = {r['Key'] for r in cards}
    rows = {r['Key']: {**{k: v for k, v in r.items() if k != 'live'}, 'View': None, 'b': json.loads(r['Body'] or '{}')} for r in cards if r['live']}
    # ...A CALL WITH ITEMS IS ONE CARD (bulkcard.py, locked rule 8): its first row's card, in its bulk form - `batch` and how many it holds
    # (the deleted reader drew it so; the log drew the first row as a card of its own)
    _card = lambda rv: _card_of(rv, by.values())
    # ...ONLY THE CARD HIS SCREEN SHOWS (cardqueue.state: every card queues - the owner, 2026-12-02): one queued behind the head is put once it
    # is the head, at the chat's foot
    first = {u['rids'][0]: u for u in q['units'] if u['rids'] != [cardqueue.LAND] and not set(u['rids']) & q['queued']}         # ...a card's row is its first review's
    # ...AND THE HELD STEP OF A CARD'S BROWSER ROAD IS THAT CARD'S NEXT PRESS, DRAWN ON IT (walk 22, 2026-11-25: Post via the browser on the X card,
    # the agent's final Post held, and nothing to press anywhere): the card waits again, carrying the step (`step`), until the step is pressed,
    # taken back or moved past. BUT NEVER ON A CARD A LINE OF HIS STANDS UNDER (walk 26, 2026-11-27: Post via the browser, then his line, then the
    # turn it began handed him a sign-in - lit on the card two turns up): there the step is a card of its own, the last thing of the turn that
    # handed it over. Decided as the step is first drawn, and kept
    steps, own = {}, set()
    for rid, u in first.items():
        if not (sp := cardqueue.step(u)): continue
        crow = rows.get(f"r:{rid}")
        if f"r:{sp['ReviewId']}" in keys or bool(crow) and (crow['b'].get('step') or {}).get('review') != sp['ReviewId'] \
                and not any(x['Status'] == 'pending' and not cardqueue._p(x).get('card') for x in u['rows']) and _line_under(store, tid, crow): own.add(sp['ReviewId'])
        else: steps[rid] = {'review': sp['ReviewId'], 'what': cardqueue.step_says(sp), 'card': cardqueue._p(sp).get('card'),
                            **({'press': 'done'} if cardqueue._p(sp).get('action') == pagestep.ACT else {}), **({'fill': True} if cardqueue._p(sp).get('fill') else {})}
    # ...A CARD SETTLED IS OVER (card.settle): drawn as it settled, never read again. The chat went on past a card once anything stands under it
    with store.lock:
        foot = store.cx.execute(f"SELECT MAX(Id) AS i FROM chatlog WHERE TaskId=? AND Parent IS NULL AND Kind IN ('turn',{','.join('?' * len(INPUTS))})",
                                (tid, *INPUTS)).fetchone()['i'] or 0
    def settle(k, r, rv, row=None):
        rids = {*(r.get('b', {}).get('rids') or ()), rv['ReviewId']}
        rs = [y for y in by.values() if y['ReviewId'] in rids or rv.get('Batch') and y.get('Batch') == rv['Batch']]
        settle_card(store, tid, k, rs, on=foot > (r.get('Parent') or r['Id']), past=q['past'], row=row)
    bare = _bare
    # ...every card that stood reads as its review does now: pressed, withdrawn, moved past - in its place
    for k, r in list(rows.items()):
        with store.one_write():       # ...a card pressed or moved past is written as it now stands, and settled, at once - one card, one short hold
            if k.count(':') > 1 or not (rv := by.get(r['b'].get('review'))): continue     # ...an earlier version (r:<rid>:v<n>) is settled as made
            # ...A REPLY BOX WITH NO WORDS IS NO CARD (conversation.unwritten): one an older build drew goes, and its card is put where its words are written
            if unwritten(rv):
                with store.lock: store.cx.execute('DELETE FROM chatlog WHERE Id=?', (r['Id'],)); store.cx.commit()
                rows.pop(k); continue
            st = _card(rv)['status']
            # ...A CARD OF MANY WAITS WHILE ANY OF ITS ROWS DOES (a set's tab or a list's row pressed by itself, 2026-11-26: its row read as its first
            # item did - dismissed - with the rest still his to press)
            if rv.get('Batch') and st != 'pending' and any(y.get('Batch') == rv['Batch'] and y['Status'] == 'pending' for y in by.values()): st = 'pending'
            # ...A CARD A LATER TURN REWROTE IN PLACE IS THE CARD OF THE TURN THAT WROTE IT (the owner's live app, 2026-11-25: "why is there text after
            # the card?"): what it said before stays where it stood, greyed - an earlier version is a row of its own, its words as he saw them (`was`) -
            # and the card is put again where the words were written. His own edit (wrapup.OWNER_SID) is not a turn's: it stays where he edited it.
            # (A bulk card's row has no words of its own - its rows' are each theirs: never "rewritten", and never greyed for it)
            b = r['b']
            if (st == 'pending' and b.get('what') != 'batch' and _card(rv).get('was') and _words(b) != _words(_card(rv)) and rv.get('DraftSid') != OWNER_SID
                    and (o := open_turn(store, tid)) and o['Id'] != r.get('Parent')):
                with store.lock:
                    # ...over as it stands: it holds no review, so its View holds none
                    store.cx.execute("UPDATE chatlog SET Key=?, State='passed', Body=?, View='{}', Rev=Rev+1 WHERE Id=?", (f"{k}:v{r['Id']}", json.dumps(bare(b), default=str), r['Id']))
                    store.cx.commit()
                rows.pop(k); keys.discard(k); continue
            # ...AND ONE WRITTEN IN THE TURN THAT RAISED IT READS ITS WORDS (walk 33, 2026-11-30: an email raised blank, written a beat later in the
            # same turn - its row kept the blank for good): a card that waits carries what its review says now, his own edit included
            if st == 'pending' and b.get('what') != 'batch' and (w := _card(rv).get('was')) and _words(b) != _words(_card(rv)): update(store, tid, k, was=w)
            if st == 'pending' and rv['ReviewId'] in q['past']: st = 'passed'
            if rv['ReviewId'] in steps: st = 'pending'                  # ...its step handed to him on a page is the card's next press
            # The worker read reviews before it read the chat rows. A decision in
            # between must not be undone by that older pending snapshot.
            if st == 'pending' and r['State'] != st and rv['ReviewId'] not in steps:
                if (store.get_review(rv['ReviewId']) or {}).get('Status') not in ('pending', 'held'): continue
            # ...and its words as its review now says them: the text a card kept while it waited is not the dismissed card's (a tracker comment
            # dismissed kept its waiting `was`, and the page swapped its own card for "Not sent" - macOS CI, whichever beat wrote it first)
            if st != r['State']: update(store, tid, k, state=st, **({'was': _card(rv).get('was')} if st == 'rejected' and b.get('what') != 'batch' else {}), **({'decided': rv['DecidedAt']} if rv.get('DecidedAt') else {}))
            if st != 'pending': settle(k, r, rv)
    # ...A CARD ITS RAISING WRITE COULD NOT PUT (raise_card: one that became the head by the line's own rules - a handed card holds nothing
    # behind it, a step left by a card taken back) is put here, as that write would
    for rid, u in first.items():
        if f"r:{rid}" not in keys and (rv := by.get(rid)):
            with store.lock:
                was = _unqueue(store, tid, rid)
                _at_foot(store, tid, rv, {**bare(_card(rv)), 'rids': u['rids']}, cardqueue.waited(store, tid, rid), steps.get(rid)); _requeued(store, tid, rid, was)
    _land_row(store, tid, next((u for u in q['units'] if u['rids'] == [cardqueue.LAND]), None), cardqueue.LAND in q['queued'])
    for rid in own:
        if f"r:{rid}" not in keys:
            with store.lock: _unqueue(store, tid, rid); put(store, tid, 'card', f"r:{rid}", {**bare(_card(by[rid])), 'rids': [rid]}, parent=_foot_turn(store, tid, live=False), state='pending', src=f"review:{rid}")
    # ...its step on the card it is the next press of only: pressed, that card is done; taken back or moved past, the card is as it was
    for k, r in rows.items():
        if k.count(':') == 1 and (want := steps.get(r['b'].get('review'))) != r['b'].get('step'):
            # ...and what stood under the card before the step came stays drawn (`foot`, waits_from; the owner, 2026-12-27: "Cards should never ever leave")
            with store.lock: update(store, tid, k, step=want, **({'foot': store.cx.execute('SELECT MAX(Id) FROM chatlog WHERE TaskId=?', (int(tid),)).fetchone()[0]} if want else {}))
    # ...AND ONE HE PRESSED BEFORE ITS ROW WAS WRITTEN STILL STANDS (nothing he did vanishes): raised and pressed - or pressed and failed -
    # within a beat, before the worker or any read put it, its row is written from the review as it is now, in the turn that raised it.
    # So does one his own mail moved past before the worker put it (q['past'], still pending): greyed where it stood, never gone
    for rid, rv in by.items():
        if f'r:{rid}' in keys or rv['Status'] == 'pending' and rid not in q['past'] or (rv.get('Batch') and rid != min(x for x, y in by.items() if y.get('Batch') == rv['Batch'])): continue
        if cardqueue.obsolete_read(store, tid, rv): continue      # ...a held read the gate lets through now was never his to answer, answered or not
        # ...a card's own step stood on that card (settled or not - a tab of it too, kept: walk 4, the sign-in step drawn again as a card of its own
        # under the card whose last tab settled), never as one of its own
        if (cd := cardqueue._p(rv).get('card')) and (cd in by or f'r:{cd}' in keys or store._one('SELECT 1 AS x FROM kept WHERE ReviewId=?', (int(cd),))): continue
        # ...ONE QUEUED THAT NEVER CAME TO HIS SCREEN IS NEVER DRAWN - set aside, taken back or replaced while it waited, it was never his to see,
        # and nothing is drawn above his newest line (the owner, 2026-12-02: "everything should queue"); its agent is told (cardqueue.cards)
        wt = cardqueue.waited(store, tid, rid)
        if wt and rv.get('DecidedBy') not in OWNER_ACTORS: continue
        c = _card(rv) if rv['Status'] != 'pending' else {**_card(rv), 'status': 'passed'}       # ...moved past, as a row that stood reads (above)
        # ...pressed, failed, set aside because he wrote past it, or replaced by its agent (card.drawn: greyed where it stood)
        if rv.get('DecidedBy') not in OWNER_ACTORS and c['status'] not in ('failed', 'passed'): continue
        with store.one_write():
            # ...its key held no card when this pass read them (`keys`), and its kept row, if any, goes here: the row is new, not looked for again
            _unqueue(store, tid, rid)
            put(store, tid, 'card', f'r:{rid}', bare(c), parent=None if wt else _foot_turn(store, tid, live=False), state=c['status'], src=f'review:{rid}', new=True)
            if (r := _row(store, tid, f'r:{rid}')): settle(f'r:{rid}', r, rv, r)      # ...the row just put, kept from this read (keep)


def _bare(c: dict) -> dict: return {k: v for k, v in c.items() if k != 'status'}      # ...where a card stands is its row's State, never a copy in its body
def _card_of(rv: dict, rvs) -> dict:
    "Review `rv`'s card as its row holds it (card.drawn) - A CALL WITH ITEMS IS ONE CARD (bulkcard.py, locked rule 8): its first row's, in its bulk form, `batch` and how many of `rvs` it holds."
    from .card import drawn
    if not (b := rv.get('Batch')) or (n := sum(1 for y in rvs if y.get('Batch') == b)) < 2: return drawn(rv)
    return {**{k: v for k, v in drawn(rv).items() if k != 'was'}, 'what': 'batch', 'batch': b, 'n': n}


def settle_rows(store, tid: int, line: bool = False) -> None:
    """WHAT SETTLES A CARD WRITES ITS ROW'S STATE IN THAT SAME WRITE (store._poke_review: his press, his no, a take-back; `line`: his line that
    moves the chat past it - set aside for good in the line's own write, proposals.pass_cards): the row reads as its reviews stand now, never a
    beat later by the worker - which still keeps its view (card.settle) and brings the next of the line to the foot (_advance)."""
    if line:
        from .proposals import pass_cards
        pass_cards(store, int(tid))
    from . import cardqueue, cardrow
    with store.lock:
        # ...read by the store's one read (store._rows): a press settles through here three or four times, and until its log is written the
        # cards that wait are the rows it read
        cs = store._rows("SELECT * FROM chatlog WHERE TaskId=? AND Kind='card' AND State='pending' AND View IS NULL AND Key LIKE 'r:%'", (int(tid),))
        if not cs: return _promote(store, tid)
        still = None        # ...a card read here that this write leaves waiting: the line behind it stays kept (_promote asks no second read)
        for c in cs:
            b = json.loads(c['Body'] or '{}')
            rs = store.card_reviews(f"rv.ReviewId IN ({','.join('?' * len(o))}) ORDER BY rv.ReviewId", o) if (o := [int(x) for x in b.get('rids') or [] if str(x).isdigit()]) else []
            if not rs or b.get('step') is not None or any(r['Status'] == 'pending' for r in rs):
                # ...one he pressed that did not go holds nothing from here on (cardrow.tried)
                if rs and not b.get('tried') and not any(map(cardqueue.holds, rs)) and _update(store, tid, dict(c), 'pending', {'tried': True}): store.cx.commit(); b['tried'] = True
                if not cardrow.tried(b): still = still or dict(c)
                continue
            # ...A CARD OF MANY ROWS SET ASIDE READS PASSED, never its first row's own end (seed 40: one row dismissed, the rest set aside, read rejected)
            st = 'passed' if any(_card_of(r, [r])['status'] == 'passed' for r in rs) else _card_of(rs[0], rs)['status']
            if st and st != 'pending' and _update(store, tid, dict(c), st, {}): store.cx.commit()
            else: still = still or dict(c)
        _promote(store, tid, still)


QUEUED = 'queued'        # a card kept behind the one on his screen: a row of this Kind, in no turn (Parent 0) - no read draws it, no foot is it
def raise_card(store, tid: int, rid, rids=None, held: bool = False, filed: bool = False) -> bool:
    """A CARD'S FIRST ROW IS WRITTEN BY THE WRITE THAT RAISES IT (docs/plans/card-core-verdict.md; design-gaps gap 4; the owner, 2026-12-10: "I
    need this built once and for all") - store.add_review, and the write that gives a reply its words: a pending card with no row cannot be, so
    the header never says "approve" over a chat that draws none, whatever the worker does. With nothing waiting it is pending: a `held` call's
    in the open turn, after the step of its call - by the log's order, never placed later by a clock - that call waiting at it from this write
    on (cardrow.raised: `Held`, `call`); any other (a mail's reply, a routine's step) at the chat's foot, its thread above it. While another
    waits it is kept, not drawn (QUEUED), and comes to the foot in the write that settles the one before it (_promote). `rids`: the rows of one
    call's card of many, filed whole (filing). A row of another card (its step, a command of its turn, a close-out of its reply) is drawn on
    that card (cardqueue._units; _advance). -> was it put on his screen."""
    from . import cardqueue, cardrow
    tid, rid, k = int(tid), int(rid), (id(store), int(tid))
    with _SOON_LOCK:
        # ...one call filing its card of many: put once filed whole - by that call's own filing (`filed`). A held call raising beside ANOTHER
        # thread's filing has no filing of its own to put it: written now (Codex's review, 2026-12-13: kept for a filing that never came)
        if k in _FILING and not filed and (not held or (me := (*k, threading.get_ident())) in _DEPTH):
            if held: _RAISED.setdefault(me, []).append(rid)
            return False
    with store.lock:
        if cardrow.row(store, tid, rid): return False
        by = {r['ReviewId']: r for r in store.card_reviews(f"rv.ReviewId IN ({','.join('?' * len(rs))})", rs)} if (rs := [int(x) for x in rids or [rid]]) else {}
        if not (rv := by.get(rid)) or rv['Status'] != 'pending' or not cardqueue.in_line(rv): return False
        body = {**_bare(_card_of(rv, by.values())), 'rids': rs}
        waits = (w := cardrow.due(store, tid)) or _land_waits(store, tid) or store.cx.execute('SELECT 1 FROM chatlog WHERE TaskId=? AND Kind=? LIMIT 1', (tid, QUEUED)).fetchone()
        # ...a row of another card is that card's to draw (_advance) - but the card a call raises with nothing waiting is its own, where it raised it
        if (waits or not held) and cardqueue.of_another(store, tid, rv): return False
        if waits:
            store.cx.execute('INSERT INTO chatlog (TaskId, Key, Kind, Parent, At, Src, Body, State) VALUES (?,?,?,0,?,?,?,?)',
                             (tid, f'r:{rid}', QUEUED, time.time(), f'review:{rid}', json.dumps(body, default=str), QUEUED))
            store.cx.commit()
            # ...and that it waited is kept as it happens (cardqueue.waited): set aside unshown, its agent is told so
            if not cardqueue.waited(store, tid, rid):
                store.audit('review', rid, cardqueue.QUEUED, 'taskuary', 'system', {'behind': int(w['Key'][2:]) if w and w['Key'][2:].isdigit() else None})
            return False
        if not held: return _at_foot(store, tid, rv, body, False)
        t, tb = turnend.opened_(store, tid)
        token = '"wait"' in str(rv.get('DraftText') or '')
        call = _call_of(store, t['Id'], token) if t else None
        # ...A CALL REPORTED IN THE ROW ITS TURN ENDED IN, the card raised in the row that turn goes on in (`cont`): the call's step goes on
        # with it - the card stands after its own call, in one row (no input stands between the two, so nothing changes places)
        if t and not call and (p := _row(store, tid, str(tb.get('cont') or ''))) and (call := _call_of(store, p['Id'], token)):
            store.cx.execute('UPDATE chatlog SET Parent=?, Rev=Rev+1 WHERE TaskId=? AND Key=?', (t['Id'], tid, call))
        put(store, tid, 'card', f'r:{rid}', {**body, 'call': call, 'after': call or (t and _last_step(store, t['Id'])), **({'token': True} if token else {})},
            parent=t and t['Id'], state='pending', src=f'review:{rid}')
        cardrow.raised(store, tid, rid, call)
    turnend.holds(store, tid)
    return True


def _land_waits(store, tid: int) -> bool:
    "Does the landing question wait on task `tid` (cardqueue._land) - asked, its row perhaps not put yet (_land_row)? A card raised after it never stands before it."
    from . import cardqueue
    return bool((l := cardqueue._land(store, tid)) and l['done'] is None)
def _at_foot(store, tid: int, rv: dict, body: dict, waited: bool, step=None) -> bool:
    """Card `rv`'s row, pending at the chat's foot (_foot_turn) - the thread it was raised on above it (cards-stay A8, 2026-12-06: what came in
    before a card is written as its row is put, never after), one that `waited` behind another never in a turn that closed above it. WHERE IT
    STANDS AND ITS ROW, ONE STEP under the store's lock (the routine run, CI 2026-12-04)."""
    came_in(store, tid)
    with store.lock:
        put(store, tid, 'card', f"r:{rv['ReviewId']}", {**body, 'step': step}, parent=_foot_turn(store, tid, live=waited) or (None if waited else _own_turn(store, tid, rv)),
            state='pending', src=f"review:{rv['ReviewId']}")
    return True


def _unqueue(store, tid: int, rid: int) -> dict | None:
    "The kept row of card `rid` taken off (it is drawn now, or never): -> it, with the call that waits at it (`Held`, `Boot`), or None. Under the store's lock."
    if (r := store.cx.execute('SELECT * FROM chatlog WHERE TaskId=? AND Key=? AND Kind=?', (int(tid), f'r:{int(rid)}', QUEUED)).fetchone()):
        store.cx.execute('DELETE FROM chatlog WHERE Id=?', (r['Id'],))
    return dict(r) if r else None
def _requeued(store, tid: int, rid: int, was) -> None:
    "...and the call that waited at it while it was kept waits at its row (cardrow)."
    if was and was.get('Held'): store.cx.execute('UPDATE chatlog SET Held=?, Boot=?, Rev=Rev+1 WHERE TaskId=? AND Key=?', (was['Held'], was['Boot'], int(tid), f'r:{int(rid)}'))


def _promote(store, tid: int, waits: dict | None = None, reviews: dict | None = None) -> None:
    """THE NEXT OF THE LINE COMES TO THE FOOT IN THE WRITE THAT SETTLED THE ONE BEFORE IT (locked rule 8: "appears at the bottom the moment the
    first is pressed or dismissed"; settle_rows), never a beat later by the worker - which runs this too. One kept that no longer waits (taken
    back, replaced, set aside by his line) was never on his screen and is never drawn (rule 10): its kept row goes. `waits`: a card row the
    caller read under this lock and left pending (settle_rows) - the card that waits, not read again; `reviews`: the task's reviews whose card is
    not over, as the caller read them ({id: row}, _advance) - the line's are taken from it where it holds them all."""
    from . import cardqueue, cardrow
    from .proposals import written_past
    tid = int(tid)
    with store.lock:
        if not (qs := [dict(r) for r in store.cx.execute('SELECT * FROM chatlog WHERE TaskId=? AND Kind=? ORDER BY Id', (tid, QUEUED))]): return
        # ...what the chat moved past is read once a kept card is otherwise live - a line of settled or taken-back rows never asks it
        past, waits = functools.cache(lambda: written_past(store, tid)), cardrow.due(store, tid, waits) or _land_waits(store, tid)
        if not waits:       # ...and a card on his screen with a row that waits again on it (the step held on the card he pressed) holds the line
            on = {r[0] for r in store.cx.execute("SELECT Key FROM chatlog WHERE TaskId=? AND Kind='card' AND Key LIKE 'r:%'", (tid,))}
            waits = next((u for u in cardqueue._units(store, tid, past()) if any(map(cardqueue.holds, cardqueue._waits(u))) and f"r:{u['rids'][0]}" in on), None)
        of = {r['Id']: [int(x) for x in json.loads(r['Body'] or '{}').get('rids') or [r['Key'][2:]]] for r in qs}
        # ...the line's reviews in one read, never one a kept card: nothing here writes a review
        al = sorted({x for rs in of.values() for x in rs})
        every = {x: reviews[x] for x in al} if reviews is not None and all(x in reviews for x in al) else \
            {x['ReviewId']: x for x in store.card_reviews(f"rv.ReviewId IN ({','.join('?' * len(al))})", al)} if al else {}
        for r in qs:
            rs = of[r['Id']]; by = {x: every[x] for x in rs if x in every}
            live = (rv := by.get(rs[0])) and rv['Status'] == 'pending' and cardqueue.in_line(rv) and rs[0] not in past()
            if live and waits: continue
            store.cx.execute('DELETE FROM chatlog WHERE Id=?', (r['Id'],))      # ...the kept row in hand, read under this lock (_unqueue reads it again)
            if live: waits = _at_foot(store, tid, rv, {**_bare(_card_of(rv, by.values())), 'rids': rs}, True); _requeued(store, tid, rs[0], r)
        store.cx.commit()


def _land_row(store, tid: int, u, queued: bool) -> None:
    """THE LANDING QUESTION IS A CARD ROW LIKE EVERY OTHER (one transcript, pass 2): put once, in the turn at work when it was raised, the moment it
    is on his screen (`u`, its unit of the line, not `queued` behind another); its state written in place as its record changes - landed,
    passed. Raised again after the chat moved past it, it is a new card at the foot: one raise, one row (its first stamp names it)."""
    from . import landing
    p = landing.record(store, tid).get('proposal') or {}
    if not (at := p.get('first') or p.get('at')): return
    key, st = f'land:{at}', 'pending' if landing.asked(store, tid) else 'passed' if p.get('passed') else 'approved'
    if (old := _row(store, tid, key)):
        if old['State'] == 'pending' and st != 'pending': update(store, tid, key, state=st)
        return
    if st == 'pending' and (queued or u is None): return
    from .conversation import ep
    with store.lock: put(store, tid, 'card', key, {'what': 'land', 'review': 'land', 'at': p.get('raised') or ep(at) + 1},
                         parent=(_turn_at(store, tid, at) or {}).get('Id'), state=st, src='landing')


def raise_land(store, tid: int) -> None:
    """The landing question's row in the write that changes its record (landing._save), as raise_card writes every other card's: between the
    record and the worker's pass the rail read "agent done" over the push it asked about. Kept behind a card that waits, as that pass keeps it."""
    from . import cardqueue, cardrow
    with store.lock:
        behind = cardrow.due(store, tid) or store.cx.execute('SELECT 1 FROM chatlog WHERE TaskId=? AND Kind=? LIMIT 1', (int(tid), QUEUED)).fetchone()
        _land_row(store, int(tid), cardqueue._land(store, tid), bool(behind))


# ONE CALL'S CARD IS DRAWN ONCE IT IS FILED WHOLE (agenttools._many): its rows are filed one by one and share a Batch only at the end - drawn
# between, each stood a beat as a card of its own and then folded into the first
_FILING: dict = {}
class filing:
    "While one call files the rows of its one card on task `tid`, no card of the task is put; at its end, it is."
    def __init__(self, store, tid): self.store, self.k = store, (id(store), int(tid))
    def __enter__(self):
        with _SOON_LOCK:
            _FILING[self.k] = _FILING.get(self.k, 0) + 1
            _DEPTH[me] = _DEPTH.get(me := (*self.k, threading.get_ident()), 0) + 1
    def __exit__(self, *a):
        # ...A CALL'S CARD IS WRITTEN AT THE END OF ITS OWN FILING (the blank-slate review, 2026-12-13): counted for the task alone, a press's own
        # filing on another thread kept the call's card unwritten, its waiter unmarked, while that press ran - he was heard twice
        with _SOON_LOCK:
            if (n := _FILING.pop(self.k) - 1): _FILING[self.k] = n
            if (d := _DEPTH.pop(me := (*self.k, threading.get_ident())) - 1): _DEPTH[me] = d
            raised = [] if d else list(_RAISED.get(me, []))
            whole = 0 if n else _FILED.pop(self.k, 0)
        # ...what its call raised is one card, its row written here, by that call, before it waits at it (raise_card): the rows of its first's Batch
        # - and it is still raising until they are (Codex's review, 2026-12-13: taken off first, a press between saw nothing raising, none waiting)
        try:
            if raised:
                with self.store.lock:
                    b = {r['ReviewId']: r.get('Batch') for r in self.store.card_reviews(f"rv.ReviewId IN ({','.join('?' * len(raised))})", raised)}
                raise_card(self.store, self.k[1], raised[0], one := [r for r in raised if r == raised[0] or b.get(raised[0]) and b.get(r) == b[raised[0]]], held=True, filed=True)
                for r in raised:
                    if r not in one: raise_card(self.store, self.k[1], r, held=True, filed=True)        # ...and what else it raised, kept behind it
        finally:
            if raised:
                with _SOON_LOCK: _RAISED.pop(me, None)
        if not n: advance_soon(self.store, self.k[1], whole=whole)
_RAISED: dict = {}        # (store id, task, thread) -> the reviews a call that waits at its card raised while it filed (raise_card)
_DEPTH: dict = {}         # (store id, task, thread) -> how deep that thread's own filings go: its raises are written as the last one ends
def raising(store, tid, rid=None) -> bool:
    """Is card `rid` (any, where none is named) still being raised by the call that waits at it - its review written, its row and its waiter not yet (filing) - on another
    thread? The call's own thread pressing what it raised (a routine's step he always approves) races nothing."""
    with _SOON_LOCK: return any(rid is None or int(rid) in v for k, v in _RAISED.items() if k[:2] == (id(store), int(tid)) and k[2] != threading.get_ident())
_FILED: dict = {}         # (store id, task) -> the pass (advance_soon's `whole`) asked for while it filed: queued once, at its end


def _foot_turn(store, tid: int, live: bool = True):
    """WHERE A CARD FIRST DRAWN NOW STANDS - BY THE LOG'S ORDER, NEVER A CLOCK: in the newest turn where that turn is the chat's foot (`live`:
    and still at work - a card that waited behind another comes at the foot, never into a turn that closed above it: the fold walk,
    2026-12-02), else None: on its own, under it all (nothing is drawn above his newest line). Under the store's lock."""
    foot = store.cx.execute("SELECT Id, Kind, State FROM chatlog WHERE TaskId=? AND Parent IS NULL ORDER BY Id DESC LIMIT 1", (int(tid),)).fetchone()
    # ...a task's first card, raised before anything of it is in the log, under what started it (opener) - as its first answer opens on it
    if not foot: opener(store, tid)
    return foot['Id'] if foot and foot['Kind'] == 'turn' and (not live or foot['State'] in LIVE) else None


def _own_turn(store, tid: int, rv: dict):
    """A CARD THE AGENT RAISED BEFORE ANYTHING MARKED ITS TURN BEGUN STANDS IN THE TURN IT BEGINS (CI, 2026-12-07: put by the worker before the
    answer was filed, the card stood alone and the answer became a turn of its own under it - kept while the card waited, then brought out by
    his press as a new row; put a beat later, the same card stood in that answer's turn): its turn is written here, the card in it, and the
    answer filed next ends it (answered), its words kept under the card while it waits (waits_from). Only where nothing of the agent's stands
    since what it heard - an input is the foot - and never for a card the triage, a chase or a routine's run raised (that run writes its own
    turn: flow.turn). Under the store's lock; -> the turn's Id."""
    if rv.get('Origin') or '"flow_run"' in str(rv.get('DraftText') or ''): return None
    foot = store.cx.execute("SELECT Kind FROM chatlog WHERE TaskId=? AND Parent IS NULL ORDER BY Id DESC LIMIT 1", (int(tid),)).fetchone()
    if not foot or foot['Kind'] not in INPUTS: return None
    from .conversation import ep
    return turnend.begin(store, tid, f"rt:{rv['ReviewId']}", {'started': ep(rv.get('CreatedAt')) or time.time(), 'ended': None, 'text': '', 'card': rv['ReviewId']},
                         state='done', src=f"review:{rv['ReviewId']}")


def _words(card: dict) -> str:
    "The words a card's row stood with (`was`, card.drawn) - '' for one raised empty."
    return str((card.get('was') or {}).get('text') or '')


def _line_under(store, tid: int, r: dict, since: float = 0.) -> bool:
    "Does a line of his stand under card row `r` - under the turn it is in? `since`: only one that came after then."
    with store.lock: return bool(store.cx.execute("SELECT 1 FROM chatlog WHERE TaskId=? AND Kind='line' AND Parent IS NULL AND Id>? AND At>? LIMIT 1",
                                                  (int(tid), r.get('Parent') or r['Id'], since)).fetchone())


def _turn_at(store, tid: int, created):
    "The turn at work when a thing was raised at `created` (a stamp): the newest turn begun by then, else None."
    from .conversation import ep
    with store.lock:
        r = store.cx.execute("SELECT * FROM chatlog WHERE TaskId=? AND Kind='turn' AND Parent IS NULL AND At<=? ORDER BY Id DESC LIMIT 1",
                             (int(tid), ep(created) + 1)).fetchone()
    return dict(r) if r else None


# ...OFF THE WRITER'S THREAD (walk 2, 2026-11-19: the server froze ~20 s after an Approve - every request stuck, CPU flat): a review's write
# put its card from inside the store's own poke, under whatever its caller held - the store's lock, a press's claim, the waiting room's -
# and advance reads the whole line of cards through other roads that take their own. Two of those in opposite orders on two threads is a
# deadlock. The write only says the line moved; one worker puts it, holding nothing else, and every read still advances first.
_SOON, _SOON_LOCK, _SOON_GO, _SOON_T = {}, threading.Lock(), threading.Event(), [None]
import weakref
REST = 2
def advance_soon(store, tid: int, whole: int = False) -> None:
    """The cards on task `tid` moved: put into the log by the one worker, never on the thread that wrote it. `whole`: the log caught up too
    (catch_up); REST: and its run is over, the chat at rest written (rest)."""
    if getattr(store, '_closed', False) or getattr(store, '_closing', False): return
    # ...A PRESS'S WRITES ARE ONE PASS, QUEUED AT ITS COMMIT (store.one_write): queued as each of its writes landed, the worker took the first
    # before the rest - one pass judging what was not yet committed, and a second reading again what the first had just put
    if (d := getattr(getattr(store, 'cx', None), '__dict__', {})).get('held') and store.lock._is_owned():
        d.setdefault('soon', {})[int(tid)] = max(int(whole), d.get('soon', {}).get(int(tid), 0)); return
    with _SOON_LOCK:          # ...and what one call files is one pass at its end (filing), never one the worker took before the rest landed
        if (k := (id(store), int(tid))) in _FILING: _FILED[k] = max(int(whole), _FILED.get(k, 0)); return
    try: ref = weakref.ref(store)
    except TypeError: return _job(store, tid, whole)          # ...a store that cannot be held weakly is advanced where it was written
    # ...queued once what the write is part of has landed (store.after_write): inside his one press the worker read it half-written, then
    # waited on its lock, then passed over it again
    go = lambda: _queue(ref, (id(store), int(tid)), whole)
    if (after := getattr(store, 'after_write', None)): return after(go)
    go()
def _queue(ref, k: tuple, whole: int) -> None:
    with _SOON_LOCK:
        tid = k[1]; _SOON[k] = (ref, int(tid), max(int(whole), int(_SOON[k][2]) if k in _SOON else 0))
        if not (_SOON_T[0] and _SOON_T[0].is_alive()):
            _SOON_T[0] = threading.Thread(target=_soon_loop, daemon=True, name='chatlog-cards'); _SOON_T[0].start()
    _SOON_GO.set()
# ...AND NEVER ON A STORE BEING CLOSED (the release run, 2026-11-19: the worker read a store a test's cleanup had torn down - an access violation):
# it holds a store only weakly and only for one job, never starts one on a closed store, and store.close() waits for the one at work (let_go)
_SOON_RUN = threading.Condition()
_SOON_ON = [None]                                 # id() of the store the worker is advancing right now
_SOON_LEFT = set()                                # (store id, task) of the jobs taken off _SOON and not yet done
TRIES, _TRIES = 3, {}                             # how many passes a job that fails gets; (store id, task) -> how many failed so far
def _take():
    "The oldest job. A task whose card one call is still filing is left queued: its end (filing) wakes this, and its pass is the press's one pass."
    with _SOON_LOCK, _SOON_RUN:
        if (k := next((k for k in _SOON if k not in _FILING), None)) is None: return None
        _SOON_LEFT.add(k); return k, _SOON.pop(k)
def _soon_loop() -> None:
    while True:
        _SOON_GO.wait(); _SOON_GO.clear()
        while (job := _take()):
            k, (ref, tid, whole) = job
            st = ref()
            try:
                if st is None: continue
                with _SOON_RUN:
                    if getattr(st, '_closed', False) or getattr(st, '_closing', False): continue
                    _SOON_ON[0] = id(st)
                try: _job(st, tid, whole); _TRIES.pop(k, None)
                # ...ONE ERROR NEVER KILLS IT, AND NEVER LOSES ITS JOB (plan-check F1: the job was taken off the queue before it ran, and a pass
                # that raised left a review with no card for good): logged, and queued again at the back - TRIES times, a beat apart, then dropped
                except Exception as e:
                    n = _TRIES[k] = _TRIES.get(k, 0) + 1
                    if n >= TRIES: _TRIES.pop(k); logger.error(f'chatlog: the cards of task {tid} were not written after {n} passes, given up - {e!r}'); _gave_up(st, tid, e)
                    else:
                        logger.exception(f'chatlog: a pass over the cards of task {tid} failed (try {n}), queued again')
                        time.sleep(.02 * n)
                        with _SOON_LOCK: _SOON[k] = (ref, tid, max(int(whole), int(_SOON[k][2]) if k in _SOON else 0))
                finally:
                    with _SOON_RUN: _SOON_ON[0] = None
            finally:
                with _SOON_RUN: _SOON_LEFT.discard(k); _SOON_RUN.notify_all()
            del st
def _gave_up(store, tid: int, e) -> None:
    """A PASS GIVEN UP IS SAID IN ITS CHAT (gap-review-3, rule 4: a log line only, his cards stood undrawn and nothing said why): Taskuary's own
    note, as its other failures are said (sessionrecord.NOTE_ACTOR), with what failed and what tries again - once, never a line per give-up."""
    from . import general, sessionrecord
    try: store.add_comment_once(int(tid), sessionrecord.NOTE_ACTOR, general.ASSISTANT_TYPE,
                                f"Taskuary could not put this task's cards in its chat ({str(e)[:200] or type(e).__name__}). Its next card or answer tries again.")
    except Exception: logger.exception(f'chatlog: task {tid}: the line saying its cards were not written was not written either')
def settled(timeout: float = 5.) -> bool:
    "Has the worker put everything it was told of? A reader that counts the store's writes waits for it first. Waits up to `timeout`."
    # ...a job taken off the queue and not yet begun is owed too (_SOON_LEFT): read only by the queue and the one at work, the worker stood
    # "settled" in the beat between the two, and a count that waited for it counted the job's own reads
    busy = lambda: _SOON or _SOON_LEFT or _SOON_ON[0] is not None
    end = time.time() + timeout
    while busy() and time.time() < end: time.sleep(0.01)
    return not busy()
def owed(store, tid: int, timeout: float = 3.) -> None:
    """A FIRST READ SERVES WHAT WAS WRITTEN, AND WAITS BEHIND NO OTHER TASK (design-gaps 3: it waited up to 3 s on the one worker every task's
    pass shares): the pass the writes before it queued for task `tid` and the worker has not reached is run here, as that one pass; one the
    worker is at is waited for. Never on the worker's own thread, never a pass a call is still filing."""
    k = (id(store), int(tid))
    if threading.current_thread() is _SOON_T[0]: return
    with _SOON_LOCK: job = None if k in _FILING else _SOON.pop(k, None)
    from . import slowwhere
    if job:
        slowwhere.note('pass', 'here')
        try:
            with slowwhere.part('its pass'): _job(store, int(tid), job[2])
        except BaseException:          # ...A PASS THAT RAISED IS STILL OWED (gap-review-2: popped, it was lost with its exception): back on the queue, for the next read or the worker
            with _SOON_LOCK: _SOON[k] = (job[0], job[1], max(int(job[2]), int(_SOON[k][2]) if k in _SOON else 0))
            raise
    with _SOON_RUN:
        if timeout and k in _SOON_LEFT:
            with slowwhere.part('waited for the worker'): came = _SOON_RUN.wait_for(lambda: k not in _SOON_LEFT, timeout)
            slowwhere.note('worker', 'came' if came else 'gave up')
def let_go(store, timeout: float = 10.) -> None:
    """Before `store` closes: what the worker was told of it is dropped, and a job at work on it is waited for - nothing reads it after."""
    with _SOON_LOCK:
        for k in [k for k in _SOON if k[0] == id(store)]: _SOON.pop(k, None)
    with _SOON_RUN:
        end = time.time() + timeout
        while _SOON_ON[0] == id(store) and time.time() < end: _SOON_RUN.wait(0.1)


def _newest_turn(store, tid: int):
    with store.lock:
        r = store.cx.execute("SELECT * FROM chatlog WHERE TaskId=? AND Kind='turn' AND Parent IS NULL ORDER BY Id DESC LIMIT 1", (int(tid),)).fetchone()
    return dict(r) if r else None


# ── THE READER (stage 8): the page's chat is the log's - and what stands beside it, read here ──────────────────────────────────────────────
def serve(store, tid: int, level: str = None, known: str = '', newest: bool = False) -> dict:
    """The chat of task `tid` (_serve), its mail read once (conversation.mail_once). `newest`: its newest part (_part), `unread` saying how many turns
    still stand without their steps - none on a short one, nor where the turn that asks him is one of them: its words say where the question stands."""
    from .conversation import mail_once
    with mail_once():
        got = _serve(store, tid, level, known, newest)
        left = {x['id'] for x in got['items'] if x.get('unread')}
        if left and (got.get('asking') or {}).get('turn') in left: return _serve(store, tid, level, known)
        return {**got, 'unread': len(left)} if left else got


def _at_work(store, tid: int, hold_, said: bool = False) -> tuple:
    """Is task `tid`'s agent at work, as its chat is read: (at_work, ending, w) - its turn's answer filed and its session not yet let go
    (`ending`), his oldest line waiting (`w`). One reading for the read (serve) and the writer
    that writes the chat at rest (rest)."""
    from . import general, taskstate, workflows
    # ...A TURN HELD AT HIS CARD IS STILL AT WORK IN THE LOG (below: drawn as waiting): read as over, it was filed done, and after his press
    # the turn went on with the chat at rest under it (walk 38: "agent working" on the header, nothing at work in the chat, for its last steps)
    # ...its turn at work whether or not a card waits on him (taskstate.at_work); the task's status says his move (taskstate.working)
    # ...by its card's row (cardrow: a call of this process waits at it), never by what its session reads as
    # ...`said`: by its session's own word, as the writer of the chat at rest asks (rest) - every reader asks the turn's row (general.rests)
    at_work = ((general.working(store, tid, True) if said else taskstate.at_work(store, tid)) or call_waits(store, tid)) if not hold_ else bool(getattr(general._live_of(tid), 'busy', False))
    # ...A TURN WHOSE ANSWER IS FILED IS OVER (recorded 2026-11-12: its session read busy a beat after the answer was filed, and the dots stood
    # under that answer): with nothing heard since and no line of his waiting, nothing works - a hand-over on its way writes its turn as it goes
    # ...IN ONE VIEW OF THE HAND-OVER (Windows CI, 2026-11-21): the turn and what waits are read under the lock take_kept holds while it hears his
    # lines and takes them off the box - read on either side of it, the finished turn above and no line waiting said nothing worked, a beat
    # before the turn that took them stood under them
    # ...AND THE TURN ENDING IS NOT YET A CHAT AT REST (`ending`): what came in while it worked stays by the box until its session lets go -
    # written at the foot then (came_in), the next read (its session still busy, the turn no longer the newest) read it at work again
    with store.lock: t, w = open_turn(store, tid), _waits_from(store, tid)
    if at_work and t and t['State'] not in LIVE and w is None: at_work, ending = False, True     # (a line of his not yet heard keeps it)
    else: ending = False
    if at_work and (h := _halted(store, tid)): at_work = _owed(store, tid, h)
    at_work = at_work or workflows.at_work(tid)           # ...a routine running its steps is at work with no agent at all (flow.turn)
    return at_work, ending, w


def call_waits(store, tid: int) -> bool:
    "Does a call of this process wait at the card that waits on him in task `tid` (cardrow.waiting, its `Held`)?"
    from . import cardrow
    return bool((c := cardrow.waiting(store, tid)) and c.get('Held') == cardrow.WAITS and c.get('Boot') == cardrow.BOOT[0])


_ENDING: dict = {}
class ending:
    "While a turn's end is filed on task `tid` (turnend.file) its chat is not at rest: rest waits for its words, and runs once they are filed."
    def __init__(self, store, tid): self.store, self.k = store, (id(store), int(tid))
    def __enter__(self):
        with _SOON_LOCK: _ENDING[self.k] = _ENDING.get(self.k, 0) + 1
    def __exit__(self, *a):
        with _SOON_LOCK:
            if (n := _ENDING.pop(self.k) - 1): _ENDING[self.k] = n
        if not n: advance_soon(self.store, self.k[1], whole=REST)


def _job(store, tid: int, whole: int) -> None:
    """One pass of the worker on task `tid` (advance_soon): what its words make it (origin.judge), its cards; with `whole` the log caught up;
    with REST the chat at rest written after. NO PASS HOLDS THE STORE'S LOCK (plan-check F3: one_write around the pass made every task's
    read wait its whole length - 8 s measured): it reads, then each card it settles is one short transaction (_advance)."""
    from . import origin
    # ...its thread moved - judged once a write's burst is through: a pass with another queued behind it (a press writes its card twice) leaves
    # the judging to that one
    with _SOON_LOCK: later = (id(store), int(tid)) in _SOON
    if not later: origin.judge(store, tid)
    catch_up(store, tid) if whole else _pass(store, tid)
    if whole == REST: rest(store, tid)


def rest(store, tid: int) -> None:
    """THE CHAT AT REST, WRITTEN BY THE WORKER (catch_up), never by a read of it (one transcript, pass 2): with nothing at work, the words a road
    still held back (a coding turn files no answer) are written and a turn the log holds at work - left by a process that is gone - is over in
    place. A run that ended is over: Taskuary says nothing of its job under it (the owner, 2026-12-09)."""
    from . import origin
    if _at_work(store, tid, origin.hold(store, int(tid)), True)[0]: return
    # ...NOR WHILE A TURN'S END IS BEING FILED (ending): its end is recorded a beat before its words are, and the turn at work, read over in that
    # beat, was closed with its card in it - the answer then stood as a turn of its own under the card (macOS CI). Put off: it runs once filed
    if (id(store), int(tid)) in _ENDING: return
    flush(store, tid)
    if (t := _live(store, tid)):
        with store.lock: n = store.cx.execute('SELECT COUNT(*) FROM chatlog WHERE Parent=?', (t['Id'],)).fetchone()[0]
        if n or json.loads(t['Body'] or '{}').get('text'): turnend.close_row(store, tid, t['Key'], 'done')
        # ...and one still starting with no start behind it - its turn never came, or its process went - is over too (turnend.unowned)
        else: turnend.unowned(store, tid)


def _serve(store, tid: int, level: str = None, known: str = '', newest: bool = False) -> dict:
    """What the page draws for task `tid`: the log's items, in its one order, each turn at its level, and beside them what waits by the box,
    what the agent asks, the line of cards and the hold. A task with nothing in the log yet shows what the log has; what waits is never also
    drawn (an input is in one place)."""
    from . import origin, taskstate, workflows
    tid = int(tid)
    # ...A READ WRITES NOTHING AND QUEUES NOTHING (the owner, 2026-12-09: "if anything changes it comes in on the agent canvas. no need to reload or
    # check the task"): what is owed to the log is queued by the write that owed it (advance_soon) and pushed when written. What is at work is
    # read first, as the read finds it
    hold_ = origin.hold(store, tid)
    at_work, ending, w = _at_work(store, tid, hold_)
    # ...SERVED AS WRITTEN: a read has the pass the writes before it queued for this task (owed), never waiting behind another task's - a
    # first read, and the poll a card's write woke (the real-data walk, 2026-12-08: it read "waiting for your input" from the review and no
    # card from the log)
    # ...and only a first read waits out a pass the worker is at: a poll is answered as written so far, and the pass's own push brings the rest
    owed(store, tid, 3. if not known else 0.)
    # ...and what the log holds is drawn as it is: a turn it holds at work while nothing works has either not begun yet (nothing of it drawn until
    # it has) or was left by a process that is gone - over (rest writes it so)
    # ...named BEFORE it is read: a write between the two leaves the page a name older than what it holds, and its next poll reads again
    name = stamp(store, tid, level or '')
    # ...and its place in the order of answers (nth): the log's Rev read with its rows, in their one view - never a Rev older than what it draws
    also = lambda: (_waits_from(store, tid), (store._one('SELECT Rev+Steps AS n FROM chatlog_task WHERE TaskId=?', (tid,)) or {'n': 0})['n'] or 0)
    got = read(store, tid, level, ending, also=also, catch=False, name=name, newest=newest); w, at = got.pop('also')      # ...one view of the hand-over
    # ...the same rule on what this read holds (its answer may be filed between the check above and the read): the newest thing a finished
    # turn with nothing heard under it and no line of his waiting - nothing works, no dots under a finished answer
    tail = next((x for x in reversed(got['items']) if x['kind'] in ('turn', 'line', 'arrival', 'press')), None)
    if at_work and tail and tail['kind'] == 'turn' and tail.get('state') not in LIVE and w is None and not workflows.at_work(tid):
        at_work, ending = False, True
    # ...and his stop that landed between the check above and the read is his stop in this read too (CI, 2026-12-01: "working" under it)
    if at_work and tail and tail['kind'] == 'press' and (h := _halted(store, tid)): at_work = _owed(store, tid, h) or workflows.at_work(tid)
    # ...and a turn it holds at work while nothing works is drawn over, as a turn over is drawn - its level's rows, never all it wrote (read `over`)
    if not at_work and any(x['kind'] == 'turn' and x.get('state') in LIVE for x in got['items']):
        got = read(store, tid, level, ending, also=also, catch=False, name=name, over=True, newest=newest); w, at = got.pop('also')
    out = got['items']
    # ...A TASK A STRANGER'S WORDS HOLD DRAWS NO CARD TO PRESS until he trusts them (the judge's browser round, 2026-11-19: the reply drafted on a
    # stranger's mail stood as the email card, Send lit, where the hold's line and its Trust belong): the hold is the one move, beside the list
    from . import origin
    if hold_ and origin.keeps_him(store, tid):           # ...a task a stranger STARTED; one who only joined never takes Send off the rest
        waits = lambda c: c.get('kind') == 'card' and (c.get('status') or c.get('state')) in ('pending', 'offer')
        out = [x if x['kind'] != 'turn' else {**x, 'cards': [c for c in x.get('cards') or [] if not waits(c)]} for x in out if not waits(x)]
    closed(store, tid, out)
    # ...A TURN HELD AT HIS CARD WAITS ON HIM, IT DOES NOT WORK (the hold probe, 2026-12-01; the 8-move replay, 2026-12-09): by the card's own row
    # (cardrow.waiting - the one state every surface reads), never worked out again from what this process holds - the turn stays one row,
    # drawn and said as waiting; its call's answer puts it back at work in place
    from . import cardrow
    # ...RULE 6 IN ITS ORDER (the owner, 2026-12-10: "yes if card waits it needs you"): a card waits -> needs-him, before a turn at work -
    # whether a call waits at it here, in a process that is gone, or none does (let go, a standing card beside a turn)
    # ...and one with nothing of it yet is not drawn (test_conversation_list, 2026-12-11: his own email stood waiting above his new line, and the turn his
    # line began was drawn waiting with nothing in it): a turn is drawn once it has begun, its words kept in the log until then (locked rule 10)
    if at_work and cardrow.due(store, tid):
        drawn = lambda x: x.get('text') or x.get('steps') or x.get('cards') or x.get('fail') or x.get('summary')
        out = [{**x, 'state': WAITS} if x['kind'] == 'turn' and x.get('state') in LIVE else x for x in out
               if not (x['kind'] == 'turn' and x.get('state') in LIVE and not drawn(x))]
        at_work = False
    if at_work and (lv := next((x for x in reversed(out) if x['kind'] == 'turn' and x.get('state') in LIVE), None)): lv.update(_now(tid, lv))
    # ...AND EACH CARD AS IT IS (card.view - the one view every surface draws): where it stands is the log's, what it is the card's - a settled
    # one's as it settled (card.settle: its row carries it, an earlier version's is its review's kept one), only one still open worked out now
    from . import bulkcard, cardqueue
    from .batch import about
    from .card import _kept, bare, kept_card, post, shown, view, view_of, view_set
    ks, tabs = _kept(store, tid), None
    cards = [c for x in out for c in ([x] if x['kind'] == 'card' else x.get('cards') or [] if x['kind'] == 'turn' else [])]
    # ...THE REVIEWS STILL OPEN, AND EVERY SET'S, READ ONCE FOR THE CHAT, never once a card: a task of many bulk cards read each one's rows apart
    rids_of = lambda c: [int(r) for r in c.get('rids') or [c['review']] if str(r).isdigit()] or [c['review']]
    among = lambda col, xs: store.card_reviews(f"rv.{col} IN (SELECT value FROM json_each(?)) ORDER BY rv.ReviewId", (json.dumps(sorted(xs)),)) if xs else []
    open_rows = {r['ReviewId']: r for r in among('ReviewId', {i for c in cards if isinstance(c.get('review'), int) for i in [*rids_of(c), c['review']] if i not in ks})}
    batch_of = lambda c: c.get('batch') or ((ks[c['review']].get('row') if c['review'] in ks else open_rows.get(c['review'])) or {}).get('Batch')
    sets = {}
    for r in among('Batch', {b for c in cards if isinstance(c.get('review'), int) and (b := batch_of(c))}): sets.setdefault(r['Batch'], []).append(r)
    for c in cards:
        # ...EACH ROW SAYS WHETHER IT WAITS ON HIM AND WHAT DRAWS IT (design gap 2): its row's State, the one copy - the page reads these two
        c['waits'] = c.get('status') == 'pending'
        if not isinstance(c.get('review'), int): c['component'] = c.get('what') or 'card'; continue
        if not c.get('view') and (v := shown(ks[c['review']]) if c['review'] in ks else view_of(store, c['review'])): c['view'] = v
        # ...A CARD DRAWS FROM ITS OWN ROW (one transcript, pass 1): its reviews as they stand - a settled one as its chat keeps it, a live one
        # read once here - each with its view, and a post's card; the page draws it from these alone, never from a second read of the task
        # ...and a card of many rows each of its rows' (card.view_set): the read that draws the card at the foot behind it says how each tab stands
        # (eval round 3: a tab his press settled stood waiting beside the card the queue drew next, its own row a read behind)
        rids = rids_of(c)
        # ...A SET OR A LIST (one call's rows, one Batch) is one card of all its rows, each with its tab's name (cardqueue.sets), never a post alone
        if (batch := batch_of(c)):
            every = sets.get(batch, []); rids = [r['ReviewId'] for r in every]
            if tabs is None: tabs = {t['rid']: t['name'] for ts in cardqueue.sets(store, tid).values() for t in ts}
            if (rs := [r for r in every if r['ReviewId'] not in ks]): c['views'] = {str(k): v for k, v in view_set(store, rs)['rows'].items()}
            # ...and a list's run as it stands (bulkcard.state: its row's state, its counts off the rows) - what its bar draws, with no read of its own
            if c.get('run'): c['run'] = {k: v for k, v in bulkcard.state(store, batch, every).items() if k != 'rows'}
        else: every = [open_rows[i] for i in rids if i in open_rows]
        # ...each said once: its own review (`row`), the others of a card of many beside it (`rows`), and a field with nothing in it (none, '', 0) not at all
        tab = lambda i: {'Tab': tabs[i]} if batch and i in tabs else {}
        open_ = [r for r in every if r['ReviewId'] not in ks]
        said = about(store, tid, open_)
        live = {r['ReviewId']: {**bare(r), **tab(r['ReviewId']), **({'About': said[r['ReviewId']]} if r['ReviewId'] in said else {}), 'view': view(store, r)} for r in open_}
        # Batch tabs render from review rows, without the standalone post payload.
        # Give each tab its own connection state so it can offer the browser route.
        if batch:
            for row in live.values():
                if (pc := post(store, row)) and pc.get('connect'):
                    row['Connect'] = pc['connect']
        rs = {**live, **{i: {**bare(ks[i]['row']), **tab(i), 'view': shown(ks[i])} for i in rids if i in ks and ks[i].get('row')}}
        # ...its own review's view is the card's (`view`), never said twice
        c['row'], c['rows'] = (r := rs.get(c['review'])) and {k: x for k, x in r.items() if k != 'view'}, [x for i, x in sorted(rs.items()) if i != c['review']]
        if not batch and (pc := kept_card(ks[c['review']]) if c['review'] in ks else c['row'] and post(store, c['row'])): c['post'] = pc
        # ...and what its row says already is not said again beside it: where it stands (`status`, never also `state`), when it was decided
        if c['row']: c.pop('decided', None); c.pop('state', None)
        c['component'] = component(c)
    body = {'items': out, 'level': got['level'], **beside(store, tid, out, at_work, hold_, ending)}
    # ...AND THE TASK'S STATUS AS THIS VERY READ FINDS IT, read after what it draws (the recorded re-walk, 2026-12-02: for 0.4 s after a card was
    # raised the chat drew it waiting while the rail and the header, read apart, still said "agent working"): a card this read draws is in it
    # - read only where the chat moved under a list the page holds (`known`): a first read rides with the task's own, which says it, and what
    # changes his status without a line of the chat is the rail's and the task read's to say - an unchanged poll asks nothing more
    if known and name != known:
        try: body['State'] = taskstate.status_of(store, tid)
        except Exception as e: logger.debug(f'task {tid}: its status was not read with its chat - {e}')
    return {'rev': name, 'n': nth(store, tid, at), **body}


def closed(store, tid: int, out: list) -> None:
    """HIS CLOSE IS ONE LINE WITH ITS NOTE (the recorded closed task, 2026-11-12: "You marked it done" and under it the page's own "Mark done
    4m ago"): the press that closed the task, while it is closed, is marked `closes` - the page then draws no line of its own - and says the
    note he closed it with."""
    if (store.get_task(tid) or {}).get('Status') != 'done': return
    a = store._one("SELECT Id FROM audit WHERE EntityType='task' AND EntityId=? AND Action='close_from_assistant' ORDER BY Id DESC LIMIT 1", (tid,))
    if not a or not (x := next((x for x in out if x['id'] == f"p:{a['Id']}"), None)): return
    x['closes'] = True
    if (note := next((c['note'] for c in reversed(store.closeouts(tid)) if c['what'] == 'closed'), '')): x['text'] = f"{x['text'].rstrip('.')} - {note.rstrip('.')}."


def missing(store, tid: int, got: dict, upto: int = None) -> list:
    """THE PERMANENT COMPARE (the owner's GO, 2026-11-19: "fix it once and for all"): what the store made for task `tid` against what the
    chat `got` shows - every answer filed has its turn, every line of his heard has its item, the card that waits on his press stands - each
    gap one sentence naming the road that made the thing. Read at rest only (a turn at work files its answer at its end). [] when whole.
    `upto`: the newest comment filed before `got` was read - one filed after it is no gap of that read."""
    from . import cardqueue, general, sessionrecord
    if got.get('working'): return []
    ids = {x['id'] for x in got.get('items') or []} | {p['id'] for p in got.get('pending') or []}
    answers = {x.get('answer') for x in got.get('items') or [] if x['kind'] == 'turn'} | {x['id'] for x in got.get('items') or [] if x['kind'] == 'note'}
    # ...an answer whose words were written under a card that waits is kept with them until he settles it (locked rule 10): it has its turn
    rows = store._rows('SELECT * FROM chatlog WHERE TaskId=? ORDER BY Id', (int(tid),))
    if (w := waits_from(rows)[0]) < float('inf'):
        answers |= {json.loads(r['Body'] or '{}').get('answer') for r in rows if r['Kind'] == 'turn' and
                    (r['Id'] > w or all(k['Id'] > w for k in rows if k['Parent'] == r['Id'] and k['Kind'] == 'step'))}
    cards = {c['review'] for x in got.get('items') or [] for c in ([x] if x['kind'] == 'card' else x.get('cards') or [])}
    out = []
    for c in store.list_comments(int(tid), internal=True):
        if upto is not None and c['CommentId'] > upto: continue
        if c.get('ActorType') == general.ASSISTANT_TYPE and f"comment-{c['CommentId']}" not in answers and f"n:c{c['CommentId']}" not in answers:
            out.append(f"i: answer comment-{c['CommentId']} filed by {c.get('Actor')!r} is in no turn")
        if c.get('ActorType') == general.USER_TYPE and c.get('Actor') != general.BRIEF_ACTOR and (k := c.get('LineId')) and k not in ids:
            out.append(f"i: his line {k} is drawn nowhere")
    q = cardqueue.state(store, int(tid))
    for rid in [u['rids'][0] for u in q['units'] if u['rids'] != [cardqueue.LAND] and not set(u['rids']) & q['queued']]:      # ...a card's row is its first review's
        rv = store.get_review(rid) or {}
        if rv.get('Status') == 'pending' and rid not in cards:
            out.append(f"i: the card that waits on him, review {rid} ({rv.get('Kind')} from {rv.get('Origin') or rv.get('DraftBy') or 'its road'}), is drawn nowhere")
    return out


def _halted(store, tid: int) -> str:
    """His stop or close (its audit action, ENDS) while it is the newest thing in the chat, '' else. A TURN HE STOPPED IS STOPPED FROM THE PRESS
    (the recorded stops, 2026-11-11 and 2026-11-17): its CLI takes a beat to let go, and all that time nothing works under "You stopped the
    agent" - only the turn his waiting lines begin; a close owes nothing."""
    with store.lock:
        for r in store.cx.execute('SELECT Kind, Key FROM chatlog WHERE TaskId=? AND Parent IS NULL ORDER BY Id DESC', (int(tid),)):
            if r['Kind'] in ('turn', 'line', 'arrival'): return ''
            if r['Kind'] in ('press', 'note') and r['Key'][2:].isdigit():
                a = store.cx.execute('SELECT Action FROM audit WHERE Id=?', (int(r['Key'][2:]),)).fetchone()
                if a and a['Action'] in ENDS: return a['Action']
    return ''


def _owed(store, tid: int, h: str) -> bool:
    "Under his stop or close (`h`, _halted) only the turn his waiting lines begin is at work."
    from . import general
    return any(not get(store, tid, w.get('line') or f"c:{w['id']}") for w in general.waiting_lines(store, tid))


def _now(tid: int, turn: dict) -> dict:
    """What the turn at work is doing this moment, off its session's own trace - never written to the log, it changes by the token:
    `opening` while its agent really is starting (recorded on the real CLI, 2026-11-16: a cold adapter took most of a minute under "Thinking...")
    - from its start where no CLI is up (general.cold), until its road hands it the prompt. The answer it is writing is its own row, streamed
    into it (feed) - never a second copy on this line."""
    from . import general
    from .conversation import clean, heading
    ses = general.session_for(tid)
    if ses is None or turn.get('state') == 'starting': return {'opening': True} if turn.get('state') == 'starting' and general.cold(tid) else {}
    trace = getattr(ses, 'trace', None) or []
    kinds = [e.get('type') for e in trace]
    # ...and NEVER PAST ITS CLI BEING UP (the owner, 2026-11-22: "Waiting for the agent to start" for 39 s; the benchmark on Claude: handed over
    # at 0.1 s, its first step at 22 s, "Waiting" the whole time - the road's prompt is written in the run's own trace, never this one, so
    # nothing here ended it): once its conversation is open the agent is at work - "Thinking..." until its first step
    opening = 'opening' in kinds and kinds[::-1].index('opening') < (kinds[::-1].index('prompt') if 'prompt' in kinds else len(kinds)) and general.cold(tid)
    e = trace[-1] if trace else {}
    # ...and `thinking`, the heading of what it is at while that is the newest thing (the owner, 2026-11-16: "Thinking..." for minutes); its
    # sentences are rows of the chat, never said twice (conversation.spoken)
    from .chatformat import plain_text
    thinking = plain_text(clean(e.get('detail'))) if heading(e.get('detail')) and e.get('type') in ('live', 'progress') and e.get('name') in ('thinking', 'reasoning') else ''
    return {**({'opening': True} if opening else {}), **({'thinking': thinking} if thinking else {})}


# WHAT A TURN SAID IN ITS OWN WORDS - THE ONE RULE FOR WHAT IS SAID AGAIN UNDER IT (decided 2026-11-20, walk 8: never duplicate): a recorded
# question's text is drawn only under a turn that said nothing of its own
def turn_words(t: dict) -> str:
    "A turn's words - its answer and the lines it said while it worked - as one flat line ('' when it said nothing)."
    return ' '.join(re.sub(r'[*_`]', '', ' '.join([str(t.get('text') or ''), *(s.get('text') or '' for s in t.get('steps') or [] if s.get('k') == 'said')])).split())


# THE AGENT'S QUESTIONS ARE A CARD IN THE TURN THAT ASKED THEM (the owner, 2026-11-27: "shouldn't all questions if possible be a card? Like survey
# question" - a routine's agent asked through its question tool and his chat drew a plain line). Each question it asked in its own words - a CLI's
# own - is read off its run's record (workerstate) and placed at the turn at work when it was asked: the
# page draws them as one questions card at that turn's foot, answered on it or by his line in the box, and still standing once answered, with
# what he said (locked rule 10: cards stay). -> {turn id: [{request_id, text, choices, open, answer}]}
def asked_in(store, tid: int, turns: list) -> dict:
    from . import workerstate as ws
    if not turns: return {}
    evs = ws.events(store, int(tid))
    # ...off the task's whole record, as the box and the rail read it (taskstate.open_question): a run that failed under his answer left the box
    # asking again and this card "Answered" - the newest run's own word held no question (Codex's fifth review)
    live = {r['RequestId'] for r in ws.task_requests(store, int(tid))}
    from .conversation import ep
    ids, seen, n, out, said, lines = {t['id'] for t in turns}, set(), {}, {}, {}, None
    for i, e in enumerate(evs):
        rid = e['RequestId']
        if e['Kind'] == 'answered': n[said.get(rid, rid)] = n.get(said.get(rid, rid), 0) + 1; continue
        # ...once each: a restart carries an open question onto the new run under its own id (server.resume_asking) - but ASKED AGAIN AFTER ITS
        # ANSWER IT IS A NEW QUESTION (the owner's routine, 2026-11-30: the next day's run asked the same words, its id the words' own; the card
        # stood at yesterday's turn, and today's turn read "asked you a question" with no card under it)
        # ...ONCE BY ITS WORDS, whatever id each road filed it under (the owner's live app, 2026-12-01: one card drew the same two asks twice)
        if not (ws.in_words(e) and e.get('Text') and e.get('Source') != ws.READ_OFF_PROSE): continue
        w = said.setdefault(rid, ws.words_of(e['Text']))
        if (w, n.get(w, 0)) in seen: continue
        seen.add((w, n.get(w, 0)))
        on = (_turn_at(store, tid, e['CreatedAt']) or {}).get('Key')
        try: choices = json.loads(e.get('ChoicesJson') or '[]') or []
        except ValueError: choices = []
        got = next((a for a in evs[i + 1:] if a['Kind'] == 'answered' and a['RequestId'] == rid), None)
        # ...AND A QUESTION HIS TYPED LINE OVERTOOK IS ANSWERED BY THAT LINE (locked rule 4; a replay, 2026-12-09: his line went to the run that
        # took the task after the one that asked, or to its pane, the asking run's record kept no answer - and the card drew "passed over")
        if not (open_ := rid in live and not got) and not (got and got.get('Source') != 'owner'):
            if not got and lines is None: lines = ws.his_lines(store, tid)
            said_ = (got.get('Text') or '') if got else next((w for at, w in lines if at >= ep(e['CreatedAt']) and w), '')
        else: said_ = ''
        out.setdefault(on if on in ids else turns[-1]['id'], []).append({'request_id': rid, 'text': e['Text'], 'choices': choices, 'open': open_, 'answer': said_,
                                                                            'target': ws.ask_id(e)})
    return out


def beside(store, tid: int, out: list, at_work: bool, hold_, ending: bool = False) -> dict:
    """What the page draws beside the chat's items, each from the fact that says it: what waits for the agent (`pending` - his lines not yet
    heard; a message while a turn works; what an untrusted sender wrote - never a press: that is in the chat where he made it), `now`/`later` (whether a waiting line goes in mid-turn),
    `asking` (in the turn that asked), `queue` (the line of cards), `hold`, `letters` (the turn whose letter waits), `idle`
    (why nothing started), and the CLI that runs. `ending`: a turn whose answer is filed while its session lets go -
    what came in under it still waits by the box (came_in writes it at the foot once nothing works)."""
    from . import cardqueue, codingchat, general, origin, outputs, taskstate
    from .conversation import LATER, START_BY_WRITING, came, ep, stamp, _mail
    from .general import WAITING_TYPE
    task = store.get_task(tid) or {'TaskId': tid}
    drawn = {x['id'] for x in out}
    led = {(r['Kind'], r['Ref']) for r in store._rows('SELECT Kind, Ref FROM heard WHERE TaskId=?', (tid,))}
    pend = []
    for c in store.list_comments(tid, internal=True):
        k = c.get('LineId') or f"c:{c['CommentId']}"
        # ...AND ONE A TURN HAS TAKEN BUT ITS HAND-OVER HAS NOT YET WRITTEN INTO THE CHAT (store.take_lines, then hear): still by the box -
        # every read sees his line in exactly one place, from the moment he sends it (nothing lost; the log, never the ledger, says drawn)
        taken = c.get('ActorType') == general.USER_TYPE and c.get('LineId') and c.get('Actor') != general.BRIEF_ACTOR
        if k in drawn or not (c.get('ActorType') == WAITING_TYPE and ('line', c.get('LineId') or '') not in led or taken): continue
        pend.append({'id': k, 'kind': 'line', 'at': c['CreatedAt'], **general.his_line(c), '_k': came(c)})
    # ...AND EVERY MESSAGE OF THE TASK THE CHAT DOES NOT HOLD IS BY THE BOX - no condition (walk 7b, 2026-12-03: "m:8 left the waiting room and
    # is nowhere" - by the box only while a turn worked, a line waited or it was held, so between two of those it was in neither place): a
    # message is in the chat or by the box, by construction
    drawn |= {f"m:{e.get('mid')}" for x in out if x.get('kind') == 'arrival' for e in x.get('earlier') or []}
    for x in _mail(store, tid):
        k = f"m:{x['MessageId']}"
        if (x.get('Channel') or '') == OWN or k in drawn: continue
        drawn.add(k)                 # ...once: a forward that rides in twice (its own row and a chain's) is one chip by the box
        pend.append({'id': k, 'kind': 'arrival', **_mail_row(store, x), 'joined': stamp(x['T']), '_k': came(x)})
    pend += [{'id': k, 'kind': 'arrival', **b, '_k': (int(ep(n['CreatedAt'])), float('inf'), 0, n['PeerNoteId'])} for k, b, n in _handed(store, tid)]
    pend.sort(key=lambda p: p.pop('_k'))
    live = general._live_of(tid)
    ask = taskstate.asking(store, task, general.session_for(tid) or (live if codingchat._live(tid) else None))
    flat = lambda v: ' '.join(re.sub(r'[*_`]', '', str(v or '')).split())
    turns = [x for x in out if x['kind'] == 'turn']
    last = turns[-1] if turns else None
    if last and last.get('state') == 'failed':
        from .failures import cli_quota
        if (notice := cli_quota(last.get('fail'))):
            last.update(fail=notice, quota=True)
            if not at_work: ask = None
        try: last.update({} if at_work else no_ai(store, task))
        except Exception as e: logger.debug(f'chatlog: whether task {tid} can go on on another AI was not read - {e}')
    if ask and last:
        said = turn_words
        # ...IN THE TURN THAT ASKED IT (the real walk, 2026-11-19: the sender wrote again mid-question, and the new turn at work drew the old
        # question word for word as its own): the turn whose words hold it, else the newest one
        q = flat(ask.get('text'))
        at = next((t for t in reversed(turns) if q and q in said(t)), None)
        # ...one no turn's words hold (a CLI's own question tool, a step handed over): the turn at work when it was asked
        raised = (_turn_at(store, tid, ask['at']) or {}).get('Key') if ask.get('at') else None
        on = at or next((t for t in turns if t['id'] == raised), None) or last
        # ...AND THE AGENT'S OWN WORDS ARE THE QUESTION (decided 2026-11-20, walk 8: asked in its prose and again in the marker, the turn asked
        # Marcus's times twice): the recorded ask sets the wait; its text is drawn only under a turn with no words of its own
        # ...a plain question only: a chooser's picks and a sign-in's or a hand-over's own line are drawn whatever the turn said
        mine = not ask.get('choices') and ask.get('ask', 'question') == 'question' and said(on)
        ask = {**ask, 'turn': on['id'], **({'said': True} if at or mine else {})}
    # ...the turn whose letter waits for his Send (the page hangs the letters' block there), never one at work
    letters = next((x['id'] for x in reversed(turns) if x.get('state') not in LIVE
                    and any(c.get('status') == 'pending' and c.get('what') in (*DRAFTS, 'slot') for c in x.get('cards') or [])), None)
    lv = codingchat._live(tid)
    now = bool(at_work and pend and lv is not None and getattr(lv, 'steerable', lambda: False)())
    later = LATER if at_work and any(p['kind'] == 'line' for p in pend) and not getattr(live, 'hears_mid_turn', lambda: True)() else ''
    dropped = [json.loads(r['Detail'] or '{}').get('line') for r in store._rows(
        "SELECT Detail FROM audit WHERE EntityType='task' AND EntityId=? AND Action='line_dropped'", (tid,))]
    idle = None
    if not at_work and not hold_ and not pend and task.get('Status') not in ('done', 'dropped') and out and all(x['kind'] == 'arrival' for x in out):
        from .ingest import NOT_STARTED
        why = next((c for c in reversed(store.list_comments(tid, internal=True)) if str(c.get('Body') or '').startswith(NOT_STARTED)), None)
        if why: idle = f"{why['Body']} {START_BY_WRITING}"
    # ...HIS FIRST LINE ON A REPORT HE SENT ON CARRIES ITS NAME: the report is the pill in his bubble
    if task.get('Source') == 'report' and not any(x['id'] == f's:{tid}' for x in out) and (first := next((x for x in out if x['kind'] == 'line'), None)):
        m = next(iter(store.list_messages(tid)), None) or {}
        if (name := str(m.get('SourceName') or m.get('Subject') or '').strip()): first['came'] = name
    # ...AND THE ONE FACT OF ITS BROWSER (browserview.pane: whether he has a part on its page, the page, and whether it is on his screen) - in the payload that carries the
    # ask, so a coding task's hand-over is shown him as a chat's is: read only from the chat's own state, which a coding task reads once
    # at its opening, its page never drew (the design loop, 2026-11-20)
    from . import browserview
    # ...WHAT HIS LINE IN THE BOX ANSWERS, by its asking's name: the question drawn here - its agent's, or its questions card - never a step on a page
    from . import proposals, workerstate
    drawn = {c.get('review') for x in out for c in ([x] if x['kind'] == 'card' else x.get('cards') or []) if c.get('status') == 'pending'}
    answers = ask.get('target') if ask and not workerstate.page_step(ask) else next((f"rv{r['ReviewId']}" for r in proposals.asks_waiting(store, tid) if r['ReviewId'] in drawn), None)
    pg = browserview.pane(store, tid, getattr(lv, 'sid', '') or getattr(live, 'sid', '') or '', ask)
    return {'pending': pend, 'needsOwner': pg['waits'], 'page': pg if pg['sid'] else None, 'now': now, 'later': later, 'dropped': [d for d in dropped if d], 'working': at_work,
            'started': general.turn_started(None, tid, out) if at_work else None, 'asking': ask, 'answers': answers, 'asked': asked_in(store, tid, turns), 'live': codingchat.live_of(lv),
            # ...each card that is a set under tabs (cardqueue.sets) - none on a task a stranger's words hold: no card waits there
            'letters': letters, 'idle': idle, 'queue': {'sets': {} if hold_ and origin.keeps_him(store, tid) else cardqueue.sets(store, tid)},
            # ...AND A HOLD IS NEVER SAID UNDER A TURN AT WORK (the owner's live task, 2026-12-08: "working" and its dots, and under them "You have
            # not trusted ... until you do" - a read begun before his Trust judged the hold, and found the turn his press started at work): the turn
            # is the foot of the chat while it works; a hold that still stands is said once it ends
            'hold': {**{k: hold_[k] for k in ('line', 'person', 'org', 'seen')}, **({'line': hold_.get('joined') or hold_['line']} if turns else {})}
                    if hold_ and not at_work else None,
            'ran': bool(turns)}
