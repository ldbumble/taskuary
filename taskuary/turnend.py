"""HOW A TURN ENDS, ON EVERY ROAD (the owner, 2026-12-02: "let's fix the core duplicates"). A chat (general._file), a coding session over ACP
(acpcoding._idle says its Stop) and a CLI in a pane (its Stop hook) each filed a turn's end its own way: the chat read its question and its
sign-in, a coding turn neither, a pane not its end_turn. They are adapters now: `file` its end, `cut` a stopped or failed turn, `stop` his x,
`close_row` the end of its row in the chat."""
import json, threading, time, weakref
from loguru import logger

STOP_AGAIN = 5             # with no turn clock, a second Stop this soon after the first is the same stop (stop)
STOPPED_AT: dict = {}      # task id -> when his Stop was heard on the turn at work (stop)
_STOP_LOCK = threading.Lock()


def file(store, tid: int, sid: str, road: str, reply: str, paths=(), trace=None, *, s=None, drafted: str = '', worded: bool = False,
         none_said: str = '', closing=None, answer: bool = False, judge: bool = False, failed: bool = False, t0: float = None, jobs=None, wire: str = '') -> dict:
    """File one turn's end on task `tid` - the same rows whatever `road` ('api', 'acp', 'hook') ran it. `s`: its session (else by `sid`);
    `drafted`: a letter this answer wrote; `worded`: it asks with the marker; `none_said`: its words where it said none; `closing`: its close
    marker's sentence; `answer`: its words are filed as the task's answer (a chat's - a coding road's are its record); `judge`: one that ended
    short is read by the turn judge; `failed`: said, never woken; `wire`: the wire it ran on where `road` names its kind of session (a chat's 'api' on ACP or a kept CLI: ran_on).
    -> {end: needs_him|done|working, filed, cards, reply, summ}."""
    from . import browserview, card, chatlog, general, hooks, selfclose, terminal, workerstate as ws
    s = s if s is not None else terminal.SESSIONS.get(sid)
    reply, summ = general.read_summary(store, tid, general.with_marks(tid, reply), drafted)        # its marks: end_turn's summary
    reply = general.could_not(s, reply or none_said) if s is not None else reply or none_said     # its silence's question, after a wake
    reply, asks = selfclose.asked_inline(reply) if worded else (reply, [])
    reply = selfclose.unmark(reply) or closing or ''
    # ...ITS END AND ITS WORDS ARE ONE FILING (chatlog.ending): the chat is not at rest between the two, so its turn is never closed without them
    with chatlog.ending(store, tid):
        try:
            general.summary_ends(store, tid, summ, asks)
            ws.record(store, tid, sid, 'turn_end', text=reply[:4000], source=road, asks=bool(asks))
            # ...each question one group, a button each for the choices it offered (walk 13): his press is his answer as his next line
            g = ws.group_key(f'{sid}:' + '|'.join(q for q, _ in asks)) if len(asks) > 1 else None
            for i, (q, c) in enumerate(asks, 1):
                ws.record(store, tid, sid, 'input_needed', request_id=ws.question_id(g, i) if g else ws.request_id_for(q), text=q, choices=c, source=road)
        except Exception as e: logger.debug(f'task {tid}: the turn end was not recorded - {e}')
        # ...AND ONE IT ONLY SAID IN WORDS (the owner, 2026-11-05): a page left asking for a password raises the ask - the vault's sign-in, else the page
        signing = False
        if not asks:
            try: signing = browserview.left_on_signin(store, tid, sid)
            except Exception as e: logger.debug(f'task {tid}: the browser could not be read for a sign-in - {e}')
        if signing:
            try: browserview.hand_over(store, tid, '', '', sid, sign_in=True, ended=True)
            except Exception as e: logger.warning(f'task {tid}: the sign-in it left was not raised - {e}')
        # ...A TURN THAT SAID NOTHING, OR ENDED SHORT, IS WOKEN ONCE (general.SILENT, WAKE) - never one that asks, hands him a step, or is the dock
        woke = False
        if (not failed and callable(getattr(s, 'wake', None)) and not asks and not signing and closing is None
                and not general.is_dock(store.get_task(tid)) and not browserview.handing(store, tid)):
            woke = general.woke_for_silence(s, reply, getattr(s, 'owned', False))
            if not woke and judge:
                general._act(store, tid, 'reading how the turn ended', hooks.judge_ended, store, tid, sid, reply[:4000], then=s.wake, summ=summ, jobs=jobs)
        rid = general.file_summary(store, tid, summ, reply if answer else None)      # ...its answer and its summary, one step
        # ...AND WHAT IT OWES WAKES IT IN THE SAME FILING (CI, 2026-12-09): woken after, the chat at rest was read between its end and the wake's
        # start - over an arrival owed an answer, nothing at work
        cards = [c['id'] for c in card.waiting(store, tid) if c['state'] == 'pending']
        woke = woke or not (failed or asks or signing or cards or closing is not None) and owes(store, tid, summ)
    if rid is not None: kept(store, tid, rid, trace or [], t0 or time.time())
    end_ = 'needs_him' if asks or signing or cards else 'working' if woke else 'done'
    ran_on(store, tid, sid, wire or road)
    return {'end': end_, 'filed': rid, 'cards': cards, 'reply': reply, 'summ': summ}


def owes(store, tid: int, summ) -> bool:
    """A TURN THAT ENDED OVER WHAT IT OWES IS WOKEN ONCE WITH IT (walk 2, 2026-12-07: his line set the reply aside, end_turn failed with the fact
    and the way on, and the agent stopped - the reply never went, and nothing moved): with nothing waiting on him, what agenttools.owed reads
    goes to its agent as a press's word does (events.note `wake`, general.to_agent) - each set of facts once, so a turn that ends over the same
    again wakes nobody, and the task reads waiting on him with it (taskstate._left). `summ`: its end_turn's, whose job met excuses a set-aside card."""
    import hashlib
    from . import agenttools, events, general
    # ...AND A JOB IT SAID IS UNMET WITH NOTHING THAT MOVES IT (the replay of real tasks, 2026-12-09: nothing_left false, its steps left on him
    # only as words - no card, question or check-back - and its turn read done, nothing lit and nothing running): agenttools.unlit's fact, the
    # same way - once for the steps it left him, so the same end again wakes nobody and the task reads waiting on him (taskstate._left)
    summ = summ if isinstance(summ, dict) else {}
    o = [x['fact'] for x in agenttools.owed(store, tid, met=summ.get('nothing_left') is True)]
    said = '\n'.join(o) or (summ.get('nothing_left') is False and agenttools.unlit(store, tid).strip())
    if general.is_dock(store.get_task(tid)) or not said: return False
    key = said + ('' if o else json.dumps(summ.get('on_you') or [], ensure_ascii=False))
    if events.add(store, tid, 'note', key=f"owed:{hashlib.sha1(key.encode('utf-8')).hexdigest()[:16]}", text=said, wake=True) is None: return False
    start(store, tid)               # ...its turn's row goes straight on to the wake's, starting: never a beat at rest between the two, on any road
    try: ok = bool(general.to_agent(store, tid, '', 'taskuary', pressed=True))
    except Exception as e: ok = logger.warning(f'task {tid}: what it owes did not wake its agent - {e}') or False
    if not ok: unstart(store, tid)
    return ok


def opening(steps: list) -> bool:
    """Did a turn of `steps` say its words only BEFORE its work - nothing after its first step (its own plumbing, conversation.machinery, is no
    step)? Then those words are its opening - "I'll check..." - and no answer. Words after work began are what it found, wherever its card
    and its end_turn come after them (words first, the card at the turn's end). False for a turn that did no work: its words are all of it."""
    from .conversation import machinery
    began = next((i for i, s in enumerate(steps) if s.get('k') == 'tool' and not machinery(s)), None)
    return began is not None and not any(_spoken(s) for s in steps[began + 1:])
def last_words(steps: list) -> str:
    """What a turn of `steps` said after its last call of work (its own plumbing - its end_turn, a tick - is none): its answer in its own
    words, wherever its end_turn came after them. '' where its work was the last thing it did: what it said between calls is no answer."""
    from .conversation import machinery
    last = max((i for i, s in enumerate(steps) if s.get('k') == 'tool' and not machinery(s)), default=-1)
    return '\n\n'.join(str(s['text']).strip() for s in steps[last + 1:] if _spoken(s))
def _spoken(s: dict) -> bool: return s.get('k') == 'said' and bool(str(s.get('text') or '').strip())
def kept(store, tid: int, rid: int, trace: list, t0: float) -> None:
    "The files the turn filed as answer `rid` wrote, kept as it left them; the tasks sharing them told; its steps kept under it."
    from . import outputs, sessionrecord, sharedfiles
    try: made = outputs.keep_turn(tid, rid, t0)
    except Exception as e: made = logger.debug(f'task {tid}: the files of this turn were not kept with it - {e}') or []
    try: sharedfiles.turn_ended(store, tid, trace, t0, made)
    except Exception as e: logger.warning(f'task {tid}: the tasks sharing its files were not told of its changes - {e}')
    try: sessionrecord.keep_turn(tid, rid, trace)
    except Exception as e: logger.debug(f'task {tid}: the turn steps were not kept - {e}')


def cut(store, tid: int, sid: str, road: str, said: str = '', failed: bool = False, wire: str = '') -> None:
    "A turn his Stop ended (or, `failed`, one that failed): one record on every road."
    from . import workerstate as ws
    try: ws.record(store, tid, sid, 'failed' if failed else 'stopped', text=str(said or '')[:4000], source=road)
    except Exception as e: logger.debug(f'task {tid}: the cut turn was not recorded - {e}')
    ran_on(store, tid, sid, wire or road)


def stop(store, tid: int) -> bool:
    "THE x ON A TURN AT WORK, whatever runs it (2026-11-11): the turn stops, the session stays, and his press is a line in the chat (press_lines)."
    from . import general, terminal
    # ...ONCE A TURN (walk 5, 2026-11-22: Stop pressed fast wrote "You stopped the agent" 10 times): by the turn's clock; with none, a few seconds
    with _STOP_LOCK:
        began, was = general.turn_started(store, tid), STOPPED_AT.get(tid, 0)
        if was and (was >= began if began else time.time() - was < STOP_AGAIN): return True
        STOPPED_AT[tid] = time.time()
    s = general.session_for(tid)
    # ...AND HEARD WHILE IT IS STILL STARTING (design round 5, I2): a turn in flight with no answer under way yet stops where it begins - his
    # press says it was made on a start (`starting`), its row reads stopped from that press (chatlog.pressed), and the turn reads both as it
    # begins (stopped_start)
    if (at_start := not (s.stop() if s else _cancel(terminal.session_for(tid)))) and not (general.starting(store, tid) or (s is not None and getattr(s, 'busy', False))):
        STOPPED_AT.pop(tid, None); return False
    store.audit('task', tid, 'stopped_turn', 'owner', detail={'starting': True} if at_start else None)
    # ...AND WHAT WAITED IS HANDED OVER IN THE SAME STEP (2026-11-12): his waiting lines are heard now, under the stop - the turn that answers
    # them takes them as it begins (send_prompt), already heard
    if isinstance(s, general.GeneralSession) and (rows := [r for r in store.list_comments(int(tid), internal=True) if r.get('ActorType') == general.WAITING_TYPE]):
        from . import conversation
        with store.lock: conversation.hear(store, tid, rows, standing=True); start(store, tid)       # ...one step: the turn under them is a start's from its first read
    return True
def stopped_start(store, tid: int) -> bool:
    """WAS HIS STOP PRESSED ON THE TURN NOW BEGINNING WHILE IT WAS STILL STARTING (stop)? Asked once, by the turn as it begins, of what is stored:
    its row reads stopped, under a Stop his press made on a start. ONLY THAT TURN'S (Windows CI, 2026-11-19: a stop left by a start that never
    reached its prompt cancelled a later turn begun by another line): his next line, and every turn after the one it stopped, begins a row of its own."""
    with store.lock:
        t = store.cx.execute("SELECT State FROM chatlog WHERE TaskId=? AND Kind='turn' AND Parent IS NULL ORDER BY Id DESC LIMIT 1", (int(tid),)).fetchone()
        if not t or t['State'] != 'stopped': return False
        a = store.cx.execute("SELECT Detail FROM audit WHERE EntityType='task' AND EntityId=? AND Action='stopped_turn' ORDER BY Id DESC LIMIT 1", (int(tid),)).fetchone()
    return bool(a and json.loads(a['Detail'] or '{}').get('starting'))
def _cancel(live) -> bool:
    "A coding turn stopped - ACP's session/cancel, a pane's Esc, the key its CLI stops on; the session stays."
    from . import terminal
    if live is None or not (terminal.is_acp(live) or getattr(live, 'alive', False)): return False
    if terminal.is_acp(live): return bool(live.cancel())
    live.write('\x1b'); return True


# ── THE TURN'S ROW: ITS ONE WRITER ────────────────────────────────────────────────────────────────────────────────────────────────────────────
# The chat's turn row is THE record of a turn - State starting|working|done|stopped|failed, its road, its session, when it began and ended - and
# every write of that State is one of the verbs below (the owner, 2026-12-08: "no more things stored in different places"). chatlog holds the
# row's place and draws it; nothing there, or anywhere else, sets a turn's State (tests/test_road_conformance.py pins it under every road).
# ...AND A TURN HELD AT HIS CARD SAYS SO ON ITS ROW (`needs_him`, `waits_on` the card): the hold is Taskuary's (presswait), on every road, and
# what it holds is read from the store by whoever asks - a turn still open, back at work in place the moment his press answers its call
# ...AND A START IN FLIGHT IS ITS TURN'S ROW READING `starting` (the owner, 2026-12-08: "no more things stored in different places"): his press, a
# mail handed over, a check-back, a queued start run - each stood in a flag of the process (general's OPENING, its lines in flight, his Stop on
# it), gone with a restart while the row it also wrote stayed `starting` for good. `start` writes the row and stands behind it; `unstart` says
# the start is through, and one that did not happen ends its row; a row nothing stands behind is over (unowned). One accepted while a turn
# works (his line behind it) waits behind that turn's row, and is the row begun under it the moment that turn ends (_moved_). What this
# process stands behind is kept beside the rows, by the verbs that write them and nowhere else - so the rail asks without a statement a task
_BEHIND = weakref.WeakKeyDictionary()      # store -> {task id: (key of the open turn row a start of this process stands behind, it waits behind that turn, the inputs handed over that hold it, a start of its own holds it)}
LIVE = ('starting', 'working', 'needs_him')         # a turn's row still open: what its agent writes goes into it
LIVE_SQL = "State IN ('starting','working','needs_him')"
ROADS = ('api', 'acp', 'live', 'cli', 'hook', 'run')       # the wire a turn ran on: an API loop, ACP, a kept CLI process, a one-shot CLI, a pane, a routine


def begin(store, tid: int, key: str, body: dict, *, state: str = 'starting', src: str = 'heard', at: float = None) -> int:
    "Turn `key` begins on task `tid` - or, `state` over already, is written as it ended (an answer nothing began, a routine's finished run). -> its row."
    from . import chatlog
    return chatlog.put(store, tid, 'turn', key, body, state=state, src=src, at=at)


def _moved_(store, tid: int, key: str, was: str, state) -> None:
    """Turn row `key`, `was` in one state, was written `state` (None: taken off the log) - said by every writer of a turn's State, under the
    store's lock: a start whose own row left `starting` is that turn's now, and one that waited behind a turn at work is, as that turn ends,
    the row begun under it - never behind one that ended before it began (his Stop on a start is that start's, every line of it); an input
    handed over on a turn that answered at once (start `handed`) is still on its way, and is."""
    d = _BEHIND.get(store) or {}
    if state == 'starting' or (e := d.get(int(tid))) is None or e[0] != key: return
    if state in LIVE: e[1] or d.pop(int(tid))
    elif state is None or not e[1] or was == 'starting' and not (e[2] and state == 'done'): d.pop(int(tid))
    else:
        from .events import _ns
        now = time.time(); d[int(tid)] = (k := f't:{_ns()}', False, *e[2:])
        store.cx.execute('INSERT INTO chatlog (TaskId, Key, Kind, At, Src, Body, State) VALUES (?,?,?,?,?,?,?)',
                         (int(tid), k, 'turn', now, 'heard', json.dumps({'started': now, 'ended': None, 'text': '', 'ahead': True, 'why': {}}), 'starting'))
def starting(store, tid: int, handed: bool = True) -> bool:
    """Is a start in flight on task `tid`: its turn's row reads starting, a start of this process behind it - or it waits behind the turn at work.
    Not `handed`: one a conversation coming up holds, whatever input is on its way to it besides."""
    return bool((e := (_BEHIND.get(store) or {}).get(int(tid))) and (handed or e[3]))
def start(store, tid: int, at: float = None, behind: bool = False, handed: bool = False) -> None:
    """A START IS IN FLIGHT ON TASK `tid` FROM HERE: its turn stands `starting` at the chat's foot (the owner, 2026-12-03: he pressed Trust and
    nothing said the agent was starting for about five seconds) - the row the start's hand-over takes over (chatlog._heard), begun here where
    none stands - and the start stands behind it until its turn has it or `unstart` ends it. Nothing begins over a turn at work: the start
    waits behind that turn, and is the row under it as it ends (_moved_) - as one the caller knows is `behind` a start still coming up does
    (his next line, typed before the first has its agent). `handed`: an input handed to its agent (a press told, a mail's pass, a saved sign-in
    typed) - the start stands until that hand-over is through (unstart `handed`), whatever start ends inside it."""
    from . import chatlog
    tid, was = int(tid), None
    try:
        with store.lock:
            chatlog._ahead(store, tid, at or time.time(), {})
            if not (t := chatlog._live(store, tid)): return
            # ...and its clock is his press, on the row it stands behind - kept through every row the turn goes on in (go_on_, began); a row
            # put up for it (ahead) began at the press already
            # ...and an input handed over on a turn already begun (its row its own, not one put up for a turn on its way) waits behind that turn
            tb = json.loads(t['Body'] or '{}')
            behind = behind or t['State'] != 'starting' or handed and not tb.get('ahead')
            if not (behind or tb.get('ahead')):
                store.cx.execute('UPDATE chatlog SET Body=?, Rev=Rev+1 WHERE Id=?', (json.dumps({**tb, 'began': at or time.time()}), t['Id'])); store.cx.commit()
            d = _BEHIND.setdefault(store, {}); was = d.get(tid)
            # ...a start already waiting behind this turn still waits behind it, however far the turn has got
            d[tid] = (t['Key'], behind or bool(was and was[0] == t['Key'] and was[1]), (was[2] if was else 0) + handed, not handed or bool(was and was[3]))
    except Exception as e: logger.warning(f'task {tid}: the start was not written to its chat - {e}')
    from . import cardqueue
    cardqueue.moved(store)
    if not was: _moved(tid)
def unstart(store, tid: int, handed: bool = False) -> None:
    """THE START `start` BEGAN IS THROUGH. Its turn has the row - at work, held, ended: the row says which - or the start did not happen (queued
    for room, refused, failed before its hand-over), and then its row is over: never left reading that something is on its way with nothing
    behind it. A turn in its first beat, or a line a live agent was just handed (general.working), keeps the row: that turn is starting."""
    from . import chatlog, general
    tid = int(tid)
    with store.lock:
        e = (d := _BEHIND.get(store) or {}).get(tid)
        if not e or handed > e[2]: return
        # ...an input still on its way to the agent holds it (start `handed`), and so does the conversation coming up it was handed to
        if not ((n := e[2] - handed) or handed and e[3]): d.pop(tid)
        else: d[tid] = (*e[:2], n, handed and e[3])
    from . import cardqueue
    cardqueue.moved(store)
    if tid in d: return
    _moved(tid)
    try:
        # ...one its turn may still take, or whose row is not written yet, stays: the pass at rest asks its session's own word once more
        # (chatlog.rest) and ends a start nothing took - queued by this start being through, never by a read of the chat (the owner, 2026-12-09)
        if e[1] or not ((row := chatlog._row(store, tid, e[0])) and row['State'] == 'starting') or general.working(store, tid, True):
            return chatlog.advance_soon(store, tid, whole=chatlog.REST)
        close_row(store, tid, e[0], 'done', was='starting')
    except Exception as x: logger.warning(f"task {tid}: the start that did not happen was not ended in its chat - {x}")
def unstart_any(tid: int) -> None:
    "unstart for a caller that holds no store (a session ending - acpcoding): on whichever store a start of task `tid` stands."
    for store in [s for s, d in list(_BEHIND.items()) if int(tid) in d]: unstart(store, tid)
def unowned(store, tid: int = None) -> int:
    """A ROW THAT READS `starting` WITH NO START BEHIND IT IS OVER (rule 4, no dead ends): left by a process that is gone, or by a start whose turn
    never came. Nothing is started because of it (the owner: no agent resumes by itself after a restart) - the task reads at rest, his line or
    Continue the way on. `tid`: that task's, once nothing works on it (chatlog.rest); none: every task's, as the app comes up. -> how many ended."""
    from . import chatlog
    with store.lock:
        rows = [dict(r) for r in store.cx.execute("SELECT * FROM chatlog WHERE Kind='turn' AND Parent IS NULL AND State='starting'" + ('' if tid is None else ' AND TaskId=?'),
                                                  () if tid is None else (int(tid),))]
        rows = [r for r in rows if ((_BEHIND.get(store) or {}).get(r['TaskId']) or ('',))[0] != r['Key'] and close_row_(store, r, 'done')]
        if rows: store.cx.commit()
    for t in {r['TaskId'] for r in rows}: chatlog._poke(store, t)
    return len(rows)
def _moved(tid: int) -> None:
    # ...THE MARK ITSELF IS NEWS (the owner, 2026-11-04: "the agent tab did not say 'agent starting' right away"): a start held for seconds
    # before a session exists wakes the task's views as a write does - the pile's cache with it
    from . import handraise
    handraise.moved(tid)


def go_on_(store, tid: int, last, key: str, *, src: str = None, sid: str = None, body: dict = None) -> int:
    """THE TURN GOES ON IN A NEW ROW under what was appended while it worked: its state carried down - never two at work - and the part above
    over. With no turn before it, or one that is over, the new row is at work. Under the store's lock; the caller commits. -> the new row's Id."""
    b = json.loads(last['Body'] or '{}') if last else {}
    live = bool(last) and last['State'] in LIVE
    new = {**({'cont': last['Key']} if last else {}), 'started': time.time(), **(body or {}),
           **{k: v for k, v in (('sid', sid or b.get('sid')), ('road', b.get('road')), ('waits_on', live and b.get('waits_on')),
                                ('began', live and (b.get('began') or b.get('started')))) if v}}
    behind = live and (e := (_BEHIND.get(store) or {}).get(int(tid))) and e[0] == last['Key'] and _BEHIND[store].pop(int(tid))
    if live: close_row_(store, last, 'done')
    if behind: _BEHIND[store][int(tid)] = (key, *behind[1:])          # ...a start in flight stands behind the row its turn goes on in
    return store.cx.execute('INSERT INTO chatlog (TaskId, Key, Kind, At, Src, Body, State) VALUES (?,?,?,?,?,?,?)',
                            (int(tid), key, 'turn', time.time(), src or last['Src'], json.dumps(new, default=str), last['State'] if live else 'working')).lastrowid


def working_(store, t: dict, sid: str = '', road: str = '') -> bool:
    "Turn row `t`, starting, is at work: its agent has the prompt - `sid` its session, `road` its wire. Under the store's lock; the caller commits."
    if t.get('State') != 'starting': return False
    b = {**json.loads(t.get('Body') or '{}'), **{k: v for k, v in (('sid', sid), ('road', road)) if v}}
    store.cx.execute("UPDATE chatlog SET State='working', Body=?, Rev=Rev+1 WHERE Id=? AND State='starting'", (json.dumps(b, default=str), t['Id']))
    if t.get('Key'): _moved_(store, t['TaskId'], t['Key'], 'starting', 'working')
    return True
def working(store, tid: int, sid: str = '', road: str = '') -> bool:
    "The turn the agent has the prompt of (chatlog.open_turn): starting until then, working from its first word on. -> did it change."
    from . import chatlog
    with store.lock:
        if not ((t := chatlog.open_turn(store, tid)) and working_(store, t, sid, road)): return False
        store.cx.commit()
    chatlog._poke(store, tid)
    return True


def _open_(store, tid: int, where: str = LIVE_SQL):
    r = store.cx.execute(f"SELECT * FROM chatlog WHERE TaskId=? AND Kind='turn' AND Parent IS NULL AND {where} ORDER BY Id DESC LIMIT 1", (int(tid),)).fetchone()
    return (dict(r), json.loads(r['Body'] or '{}')) if r else (None, {})
def at(store, tid: int):
    "Where the newest turn of task `tid` stands while it is open - starting, working or needs_him - None once it is over, or with none."
    with store.lock: return (_open_(store, tid)[0] or {}).get('State')
def opened_(store, tid: int):
    """THE TURN A HELD CALL IS IN, OPEN BEFORE ANYTHING OF IT IS LOGGED: the open turn of task `tid`, else one begun here - a call held with no
    turn of its own in the chat yet (a CLI he typed to in its pane, its log not read so far) has its turn from here, as its first step would
    begin it (chatlog.step) - never after his Stop, which nothing of the agent's follows. Under the store's lock. -> (row, body), (None, {})."""
    if (o := _open_(store, tid))[0]: return o
    last = store.cx.execute("SELECT * FROM chatlog WHERE TaskId=? AND Kind='turn' AND Parent IS NULL ORDER BY Id DESC LIMIT 1", (int(tid),)).fetchone()
    if last and last['State'] == 'stopped': return None, {}
    n = store.cx.execute("SELECT COUNT(*) FROM chatlog WHERE TaskId=? AND Kind='turn'", (int(tid),)).fetchone()[0]
    if not last:
        from . import chatlog
        chatlog.opener(store, tid)              # ...under what started the task, as its first answer or card opens on it
    go_on_(store, tid, last, f"{last['Key']}+{n}" if last else f't:held:{n}', src='held'); store.cx.commit()
    return _open_(store, tid)
def raising(store, tid: int) -> None:
    """A CARD THAT HOLDS ITS CALL IS BEING RAISED (store.add_review): its turn is opened first, so the card is logged in it - whichever of the
    chat's worker and the hold comes next (CI, 2026-12-09: the worker logged the card, the hold then opened the turn under it, and a turn
    under a waiting card is not drawn). What came in while nothing worked is written first, above it: once the turn is open it waits for a
    hand-over this turn never had, and the thread the card was raised on stood nowhere above it (cards-stay A8; the worker a beat late)."""
    from . import chatlog
    chatlog.came_in(store, tid)
    with store.lock:
        if opened_(store, tid)[0] is None: return
    chatlog._poke(store, tid)
def hold(store, tid: int, on) -> bool:
    "THE TURN AT WORK ON TASK `tid` IS HELD AT HIS CARD `on` (a review's id, the landing question, a held call's token): its row reads needs_him."
    from . import chatlog
    with store.lock:
        t, b = opened_(store, tid)
        if not t: return False
        if (t['State'], b.get('waits_on')) == ('needs_him', on): return False
        store.cx.execute("UPDATE chatlog SET State='needs_him', Body=?, Rev=Rev+1 WHERE Id=?", (json.dumps({**b, 'waits_on': on}, default=str), t['Id'])); store.cx.commit()
        _moved_(store, tid, t['Key'], t['State'], 'needs_him')
    chatlog._poke(store, tid)
    return True
def release(store, tid: int) -> bool:
    "His press, his no or the chat moving on answered the call the turn was held at: the same row is at work again - one that ended meanwhile stays ended."
    from . import chatlog
    with store.lock:
        t, b = _open_(store, tid, "State='needs_him'")
        if not t: return False
        b.pop('waits_on', None)
        store.cx.execute("UPDATE chatlog SET State='working', Body=?, Rev=Rev+1 WHERE Id=?", (json.dumps(b, default=str), t['Id'])); store.cx.commit()
    chatlog._poke(store, tid)
    return True
def began(store, tid: int):
    """WHEN THE TURN OPEN ON TASK `tid` BEGAN - his press that wrote its row (start), else its own start - through every row it went on in
    (go_on_ `began`): the turn's one clock, kept on its row, never a mark of the process that a restart loses or a later turn reads. None with none open."""
    with store.lock: b = _open_(store, tid)[1]
    return b.get('began') or b.get('started')
def held(store, tid: int):
    "What the turn at work on task `tid` is held at (hold's `on`), None where it is not held - read from its row."
    with store.lock: t, b = _open_(store, tid, "State='needs_him'")
    return b.get('waits_on') if t else None


def end(store, tid: int, key: str, state: str, **said) -> bool:
    "Turn `key` ends `state` with what it `said` (its words, its answer, when) - in place, its readers told."
    from . import chatlog
    return chatlog.update(store, tid, key, state=state, **said, waits_on=None)       # ...and held at nothing: it is over


def ran_on(store, tid: int, sid: str, road: str) -> None:
    "The road the newest turn of session `sid` ran on is kept on its row, once (file, cut): what every surface and rule reads of it."
    from . import chatlog
    if road not in ROADS: return
    with store.lock:
        r = store.cx.execute("SELECT * FROM chatlog WHERE TaskId=? AND Kind='turn' AND Parent IS NULL ORDER BY Id DESC LIMIT 1", (int(tid),)).fetchone()
        if not r or (b := json.loads(r['Body'] or '{}')).get('road') or b.get('sid') not in (None, '', sid): return
        store.cx.execute('UPDATE chatlog SET Body=? WHERE Id=?', (json.dumps({**b, 'road': road}, default=str), r['Id'])); store.cx.commit()


def close_row_(store, row, state: str) -> bool:
    """THE ONE WAY A TURN'S ROW ENDS (task 1536): its state, and `ended` - its last step's time, else now - stamped once, whichever closer ended
    it. Under the store's lock; the caller commits. -> did it change."""
    body = json.loads(row['Body'] or '{}')
    if row['State'] == state and body.get('ended'): return False
    body.pop('waits_on', None)
    if not body.get('ended'):
        last = store.cx.execute("SELECT MAX(At) AS a FROM chatlog WHERE Parent=? AND Kind='step'", (row['Id'],)).fetchone()['a']
        body['ended'] = float(last) if last else time.time()
    store.cx.execute('UPDATE chatlog SET State=?, Body=?, Rev=Rev+1 WHERE Id=?', (state, json.dumps(body, default=str), row['Id']))
    _moved_(store, row['TaskId'], row['Key'], row['State'], state)
    return True
def close_row(store, tid: int, key: str, state: str, was: str = None) -> bool:
    "Turn row `key` of task `tid` ended `state` (close_row_), its readers told - `was`: only where it still read that. -> did it change."
    from . import chatlog
    with store.lock:
        if not ((row := chatlog._row(store, tid, key)) and was in (None, row['State']) and close_row_(store, row, state)): return False
        store.cx.commit()
    chatlog._poke(store, tid)
    return True
