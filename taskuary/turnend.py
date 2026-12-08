"""HOW A TURN ENDS, ON EVERY ROAD (the owner, 2026-12-02: "let's fix the core duplicates"). A chat (general._file), a coding session over ACP
(acpcoding._idle says its Stop) and a CLI in a pane (its Stop hook) each filed a turn's end its own way: the chat read its question and its
sign-in, a coding turn neither, a pane not its end_turn. They are adapters now: `file` its end, `cut` a stopped or failed turn, `stop` his x,
`close_row` the end of its row in the chat."""
import json, threading, time
from loguru import logger

STOP_AGAIN = 5             # with no turn clock, a second Stop this soon after the first is the same stop (stop)
STOPPED_AT: dict = {}      # task id -> when his Stop was heard on the turn at work (stop)
_STOP_LOCK = threading.Lock()


def file(store, tid: int, sid: str, road: str, reply: str, paths=(), trace=None, *, s=None, drafted: str = '', worded: bool = False,
         none_said: str = '', closing=None, answer: bool = False, judge: bool = False, failed: bool = False, t0: float = None, jobs=None) -> dict:
    """File one turn's end on task `tid` - the same rows whatever `road` ('api', 'acp', 'hook') ran it. `s`: its session (else by `sid`);
    `drafted`: a letter this answer wrote; `worded`: it asks with the marker; `none_said`: its words where it said none; `closing`: its close
    marker's sentence; `answer`: its words are filed as the task's answer (a chat's - a coding road's are its record); `judge`: one that ended
    short is read by the turn judge; `failed`: said, never woken. -> {end: needs_him|done|working, filed, cards, reply, summ}."""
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
    if rid is not None: kept(store, tid, rid, trace or [], t0 or time.time())
    cards = [c['id'] for c in card.waiting(store, tid) if c['state'] == 'pending']
    woke = woke or not (failed or asks or signing or cards or closing is not None) and owes(store, tid, summ)
    end = 'needs_him' if asks or signing or cards else 'working' if woke else 'done'
    # ...AND ITS BROWSER CLOSES AS IT ENDS, on every road (the walk, 2026-12-02: a finished turn's tabs - a posted page, a portal's last page -
    # stood open until the next turn began, if one ever did) - where a card or a step still waits only its stray tabs go (browserview.done_with)
    if end == 'done': threading.Thread(target=browserview.done_with, args=(store, tid, sid), daemon=True, name=f'tidy-end-{tid}').start()
    elif cards and sid: browserview.LEFT[int(tid)] = sid             # ...under a card: it closes once his press ends the row (browserview.row_over)
    return {'end': end, 'filed': rid, 'cards': cards, 'reply': reply, 'summ': summ}


def owes(store, tid: int, summ) -> bool:
    """A TURN THAT ENDED OVER WHAT IT OWES IS WOKEN ONCE WITH IT (walk 2, 2026-12-07: his line set the reply aside, end_turn failed with the fact
    and the way on, and the agent stopped - the reply never went, and nothing moved): with nothing waiting on him, what agenttools.owed reads
    goes to its agent as a press's word does (events.note `wake`, general.to_agent) - each set of facts once, so a turn that ends over the same
    again wakes nobody, and the task reads waiting on him with it (taskstate._left). `summ`: its end_turn's, whose job met excuses a set-aside card."""
    import hashlib
    from . import agenttools, events, general
    if general.is_dock(store.get_task(tid)) or not (o := agenttools.owed(store, tid, met=isinstance(summ, dict) and summ.get('nothing_left') is True)): return False
    said = '\n'.join(x['fact'] for x in o)
    if events.add(store, tid, 'note', key=f"owed:{hashlib.sha1(said.encode('utf-8')).hexdigest()[:16]}", text=said, wake=True) is None: return False
    try: return bool(general.to_agent(store, tid, '', 'taskuary', pressed=True))
    except Exception as e: return logger.warning(f'task {tid}: what it owes did not wake its agent - {e}') or False


def opening(steps: list) -> bool:
    """Did a turn of `steps` say its words only BEFORE its work - nothing after its first step (its own plumbing, conversation.machinery, is no
    step)? Then those words are its opening - "I'll check..." - and no answer. Words after work began are what it found, wherever its card
    and its end_turn come after them (words first, the card at the turn's end). False for a turn that did no work: its words are all of it."""
    from .conversation import machinery
    began = next((i for i, s in enumerate(steps) if s.get('k') == 'tool' and not machinery(s)), None)
    return began is not None and not any(_spoken(s) for s in steps[began + 1:])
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


def cut(store, tid: int, sid: str, road: str, said: str = '', failed: bool = False) -> None:
    "A turn his Stop ended (or, `failed`, one that failed): one record on every road."
    from . import workerstate as ws
    try: ws.record(store, tid, sid, 'failed' if failed else 'stopped', text=str(said or '')[:4000], source=road)
    except Exception as e: logger.debug(f'task {tid}: the cut turn was not recorded - {e}')


def stop(store, tid: int) -> bool:
    "THE x ON A TURN AT WORK, whatever runs it (2026-11-11): the turn stops, the session stays, and his press is a line in the chat (press_lines)."
    from . import general, terminal
    # ...ONCE A TURN (walk 5, 2026-11-22: Stop pressed fast wrote "You stopped the agent" 10 times): by the turn's clock; with none, a few seconds
    with _STOP_LOCK:
        began, was = general.turn_started(tid), STOPPED_AT.get(tid, 0)
        if was and (was >= began if began else time.time() - was < STOP_AGAIN): return True
        STOPPED_AT[tid] = time.time()
    s = general.session_for(tid)
    # ...AND HEARD WHILE IT IS STILL STARTING (design round 5, I2): a turn in flight with no answer under way yet stops where it begins (send_prompt)
    if not (s.stop() if s else _cancel(terminal.session_for(tid))):
        if not (general.starting(tid) or general._IN_FLIGHT.get(tid) or (s is not None and getattr(s, 'busy', False))):
            STOPPED_AT.pop(tid, None); return False
        general.STOP_ASKED[tid] = time.time()
    store.audit('task', tid, 'stopped_turn', 'owner')
    # ...AND WHAT WAITED IS HANDED OVER IN THE SAME STEP (2026-11-12): his waiting lines are heard now, under the stop - the turn that answers
    # them takes them as it begins (send_prompt), already heard
    if isinstance(s, general.GeneralSession) and (rows := [r for r in store.list_comments(int(tid), internal=True) if r.get('ActorType') == general.WAITING_TYPE]):
        from . import conversation
        general.PRESSED[tid] = time.time(); general.OPENING.add(tid)
        conversation.hear(store, tid, rows, standing=True)
    return True
def _cancel(live) -> bool:
    "A coding turn stopped - ACP's session/cancel, a pane's Esc, the key its CLI stops on; the session stays."
    from . import terminal
    if live is None or not (terminal.is_acp(live) or getattr(live, 'alive', False)): return False
    if terminal.is_acp(live): return bool(live.cancel())
    live.write('\x1b'); return True


def close_row_(store, row, state: str) -> bool:
    """THE ONE WAY A TURN'S ROW ENDS (task 1536): its state, and `ended` - its last step's time, else now - stamped once, whichever closer ended
    it. Under the store's lock; the caller commits. -> did it change."""
    body = json.loads(row['Body'] or '{}')
    if row['State'] == state and body.get('ended'): return False
    if not body.get('ended'):
        last = store.cx.execute("SELECT MAX(At) AS a FROM chatlog WHERE Parent=? AND Kind='step'", (row['Id'],)).fetchone()['a']
        body['ended'] = float(last) if last else time.time()
    store.cx.execute('UPDATE chatlog SET State=?, Body=?, Rev=Rev+1 WHERE Id=?', (state, json.dumps(body, default=str), row['Id']))
    return True
def close_row(store, tid: int, key: str, state: str) -> bool:
    "Turn row `key` of task `tid` ended `state` (close_row_), its readers told. -> did it change."
    from . import chatlog
    with store.lock:
        if not ((row := chatlog._row(store, tid, key)) and close_row_(store, row, state)): return False
        store.cx.commit()
    chatlog._poke(store, tid)
    return True
