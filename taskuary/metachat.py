"""METACHAT: one conversation over all his work (docs/design/r1-home.md, metachat-assistant.md) - what waits on him across every task, and what he says here.

What waits is each card that is his to move (card.his), read from the records: that read (snapshot) starts no turn, asks no model and marks nothing
read, so a decision is on his screen whether or not any AI answers."""
import collections, contextvars, json, os, re, threading, time, weakref
from datetime import datetime
from urllib.parse import quote

from loguru import logger

from . import buttons, card, chatlog, checkback, events, general, origin, shipped, taskstate, turnend, verdicts
from .store import TQ_REF, task_ref

APPROVAL, QUESTION = 'approval', 'question'


def _epoch(v) -> float:
    "A stored time - a stamp, or epoch seconds - as seconds; 0 where none was kept."
    if isinstance(v, (int, float)): return float(v)
    try: return datetime.fromisoformat(str(v or '').replace('Z', '+00:00')).timestamp()
    except ValueError: return 0.


def _raised(store, c: dict, t: dict) -> float:
    "When card `c` of task `t` began to wait: its own time - a landing's is its proposal's, a stranger's Trust its task's."
    from . import landing
    if c['kind'] == card.LAND: return _epoch((landing.record(store, c['task']).get('proposal') or {}).get('at'))
    return _epoch(c.get('at') or (t.get('CreatedAt') if c['kind'] == card.TRUST else None))


def _decisions(store, t: dict) -> list:
    """What waits for him on task `t`: the card to press, and each he pressed that did not go (`state` failed). `id` is that card's own name for life (card's `key`): Show opens that card, never whatever
    stands first by then. `target` is the one question an answer is for (workerstate.ask_id)."""
    tid = t['TaskId']
    return [_decision(store, t, c) for c in card.his(store, tid)]
def _decision(store, t: dict, c: dict) -> dict:
    tid = t['TaskId']
    ask, rids, key, target = c['kind'] == card.ANSWER or card.asked(c.get('row')), [r for r in c['rids'] if isinstance(r, int)], c['key'], c.get('target')
    if ask and rids: target = f'rv{rids[0]}'
    return {'id': f'{tid}:{key}', 'tid': tid, 'ref': task_ref(tid), 'title': t.get('Title') or '', 'kind': QUESTION if ask else APPROVAL, 'sort': c['sort'], 'key': c['key'],
            'state': 'failed' if card.press_failed(c.get('row') or {}) else c['state'], 'what': c['what'], 'rids': rids, 'request': c.get('request'), 'target': target if ask else None,
            'coding': t.get('Kind') == 'coding', 'since': _raised(store, c, t)}


# ...READ AGAIN ONLY WHERE ITS TASK MOVED: what waits on a task is read from what its chat is, so it is kept under that chat's own write mark
# (store.CHAT_INPUTS: chatlog_task.Rev, one read for every task) and the status it stands beside, which moves with its live session and with a
# trust given elsewhere. A press under way is held in no table, and a stranger's hold rests on other tasks: each read every time
_KEPT = weakref.WeakKeyDictionary()      # store -> {tid: (its mark, its decisions)}
def decisions(store, tasks: dict, status: dict) -> list:
    "What waits for his press: what he has not pressed yet first, approvals before questions, each oldest first and by its id where two are as old."
    was, now, out = _KEPT.get(store) or {}, {}, []
    revs = {r['TaskId']: r['Rev'] for r in store._rows(f"SELECT TaskId, Rev FROM chatlog_task WHERE TaskId IN ({','.join(map(str, tasks))})")}
    loose = lambda ds: any(d['sort'] == 'trust' or any(verdicts.under_way(r) for r in d['rids']) for d in ds)
    for tid, t in tasks.items():
        mark = revs.get(tid), {k: v for k, v in (status.get(tid) or {}).items() if k != 'rev'}
        got = was[tid][1] if tid in was and was[tid][0] == mark and not loose(was[tid][1]) else _decisions(store, t)
        now[tid] = (mark, got)
        out += got
    _KEPT[store] = {tid: kept for tid, kept in now.items() if tid not in (card.UNREAD.get() or ())}
    return _by_person(store, sorted(out, key=lambda d: (d['state'] != 'pending', d['kind'] == QUESTION, d['since'] or float('inf'), d['id'])))
def _by_person(store, ds) -> list:
    "A Trust is one press on a person: it is asked once, with the other tasks it `starts` on it, and none of those asks again beside it."
    from . import origin
    out, with_ = [], set()
    for d in ds:
        if d['sort'] == 'trust':
            if d['tid'] in with_: continue
            does = origin.trust_covers(store, d['tid']); d = {**d, **does, 'starts': [{'tid': t, 'title': (store.get_task(t) or {}).get('Title') or task_ref(t)} for t in does['starts']]}
            with_ |= {x['tid'] for x in d['starts']}
        out.append(d)
    return out


def _counts(rows) -> dict:
    "How many rows his inbox holds, a section at a time."
    from . import lanes
    n = collections.Counter(lanes.level_of(r) for r in rows)
    return {s['key']: {'word': s['word'], 'n': n[s['key']]} for s in lanes.SECTIONS if n[s['key']]}


def _asked_for(store, d) -> bool:
    "Was the card `d` raised after words of his to its agent, and those after he had put its task off?"
    off = store._one("SELECT MAX(CreatedAt) AS at FROM audit WHERE EntityType='task' AND EntityId=? AND Action='remind'", (d['tid'],))['at'] or ''
    line = store._one('SELECT MAX(CreatedAt) AS at FROM comment WHERE TaskId=? AND ActorType=? AND Actor<>?', (d['tid'], general.USER_TYPE, 'taskuary'))['at'] or ''
    return bool(off) and off <= line and _epoch(line) <= (d['since'] or 0)
def waiting(store) -> tuple:
    "(what waits on him, his open tasks, where each stands) - the open tasks alone, however many he ever closed."
    ids = [r['TaskId'] for r in store._rows("SELECT TaskId FROM task WHERE Status IN ('open','in_progress','waiting')")]
    tasks = {t['TaskId']: t for t in store.list_tasks(ids=ids)}
    status = taskstate.statuses(store, list(tasks.values()))
    # ...what he put away waits for its time, not for him: held until two, it stood under "Need you" and opened his next chat (the eleventh new user, 2026-12-31)
    # - but for a question its agent asks, which gets through a reminder as on the rail (processing_unread), and for what he had it do since: "just tell him yes", on a task put off
    # to Monday, came up as its agent's work and not as its letter, and came back as new right after he had sent it (the seventeenth new user, 2026-12-31)
    from . import remind
    now = datetime.now(); away = {i for i, t in tasks.items() if t.get('RemindAt') and remind.waiting(t, now)}
    return [d for d in decisions(store, tasks, status) if d['tid'] not in away or d['kind'] == QUESTION or _asked_for(store, d)], tasks, status


# WHAT EACH AGENT IS AT, beside his conversation: the call it is on, as its own chat's rows have it, or its last words once it is done - read off the newest end of
# that one task's log, so a long chat costs what a short one does
TRAIL = 9        # ...as many as the picture beside the chat has room for
def _at_work(store, tid: int, t: dict) -> dict:
    "An agent at work: its task, since when, the call it is on or made last in this turn (None before its first), and the few before it, oldest first."
    from .swarmview import _shown
    since = _epoch(general.turn_started(store, tid))
    def one(r):
        b = json.loads(r['Body'] or '{}')
        return {'id': str(b.get('call') or b.get('id') or r['Id']), 'at': r['At'], 'name': b.get('name') or 'tool', 'args': _shown(b.get('args') or {}), 'status': b.get('status') or r['State'] or 'completed',
                **{k: b[k] for k in ('title', 'tool_kind', 'paths', 'did') if b.get(k)}}
    rows = store._rows("SELECT Id, At, Body, State FROM chatlog WHERE TaskId=? AND Kind='step' AND json_extract(Body,'$.k')='tool' ORDER BY Id DESC LIMIT ?", (tid, TRAIL)) if since else []
    steps = [one(r) for r in reversed(rows) if r['At'] >= since]; step = steps[-1] if steps else None
    return {'tid': tid, 'ref': task_ref(tid), 'title': t.get('Title') or '', 'since': since, 'moved': step['at'] if step else since, 'step': step, 'steps': steps}
def at_work(store) -> list:
    "Every agent at work now, the longest first."
    _, tasks, status = waiting(store)
    return sorted((_at_work(store, i, tasks[i]) for i, st in status.items() if (st or {}).get('working') and tasks[i].get('SourceRef') != general.DOCK_TAG), key=lambda a: (a['since'], a['tid']))
DONE, DAY = 40, 86400
def _finished(store, tasks, status, on) -> tuple:
    "What his agents finished in the last day, the newest first, its task closed since or not: its task, since when, and what its agent said last. -> (the newest DONE of them, how many in all)"
    day = f'{datetime.fromtimestamp(time.time() - DAY):%Y-%m-%d %H:%M:%S}', general.DOCK_TAG
    ids = [r['TaskId'] for r in store._rows("SELECT TaskId FROM task t WHERE Status='done' AND ClosedAt>=? AND COALESCE(SourceRef,'')<>? AND EXISTS (SELECT 1 FROM chatlog c WHERE c.TaskId=t.TaskId AND c.Kind='turn') ORDER BY ClosedAt DESC", day)]
    more, ids = ids[DONE:], ids[:DONE]
    shut = store.list_tasks(ids=ids) if ids else []
    tasks = tasks | {t['TaskId']: t for t in shut}
    def one(tid):
        r = chatlog._newest_turn(store, tid) or {}; b = json.loads(r.get('Body') or '{}')
        return {'tid': tid, 'ref': task_ref(tid), 'title': tasks[tid].get('Title') or '', 'since': _epoch(b.get('ended')) or r.get('At') or 0, 'said': str(b.get('text') or '')[:400], 'turn': r.get('Key')}
    over = [i for i, st in status.items() if (st or {}).get('key') in ('agentdone', 'chat_done') and i not in on and not checkback.of_task(tasks[i])] + [t['TaskId'] for t in shut]          # ...one that looks again by itself is not done
    rows = [one(i) for i in over if tasks[i].get('SourceRef') != general.DOCK_TAG]
    rows = sorted((r for r in rows if r['since'] > time.time() - DAY), key=lambda r: -r['since']); return rows[:DONE], len(rows) + len(more)


def snapshot(store, since: float = 0) -> dict:
    "What waits on him, his conversation here, and - beside it - who is at work and at what, what came back done, and how much of his inbox is his move (lanes.census, each row in its task's own state, as every surface counts it: an agent done for now counted as on him)."
    from . import funnel, lanes, metawalk
    from .readonce import once
    # ...the rail as every surface reads it: the last one built, kept from before a write, said one number here and another in the answer under it
    pile = funnel.pile(store, quiet=True, wait=False); rail = pile.get('items') or []
    card.UNREAD.set(set())
    with once():
        (waits, tasks, status), (said, start, earlier) = waiting(store), talk(store, since); on = {d['tid'] for d in waits}; done, n = _finished(store, tasks, status, on)
        return {'decisions': waits, 'working': sorted((_at_work(store, i, tasks[i]) for i, st in status.items()
                                                       if (st or {}).get('working') and i not in on and tasks[i].get('SourceRef') != general.DOCK_TAG), key=lambda a: (a['since'], a['tid'])),
                'done': done, 'done_n': n,
                'inbox': _counts([r for r in rail if r.get('tid') not in {d['tid'] for d in done}]),          # ...what is done is counted as done beside it, once
                 'on_you': lanes.census(funnel.one_state(store, pile)['items'])['on_you'], 'talk': said, 'since': start, 'earlier': earlier, 'walk': metawalk.seen(store, waits, rail), 'busy': any(r.get('state') == 'running' for r in said),
                'unread': bool(card.UNREAD.get()), 'old': bool(pile.get('stood'))}


# WHAT HE SAYS HERE. EVERY ENTER IS ONE ROW of `operation`, under the name the page gave it then, written before anything is asked or sent - and all that comes
# of it is that row's state, each written only while the row is as its writer read it (_move): `running` (read by the Assistant his desk has, concierge.say, in a
# conversation and a place of its own: railwalk.seat), `proposed` (whom it is for is his to pick), `done` (answered; or, with a `line`, given to a task's agent),
# `error` (not answered, or not sent), `cancelled` (he let it go: `left`). Nothing runs it again but his press. Words for an agent are HIS LINE AS HE TYPED IT, to ONE
# task, by the road that task's own box takes (general.to_agent) - passed on, they open no closed task and settle nothing that waits there
META_DOC, META_CHARS = 'agentsmeta', 4000
def guidance(store) -> str:
    "How the coordinator works: AGENTSMETA.md as the owner keeps it, comments out, cut at META_CHARS - the shipped text when it is empty."
    plain = lambda t: re.sub(r'<!--.*?-->', '', t or '', flags=re.S).strip()
    return plain(store.doc(META_DOC))[:META_CHARS] or plain(shipped.text(META_DOC))
SEAT, LINE = 'metachat', 'metachat.line'
# ONE COORDINATOR, WHEREVER HE TALKS TO IT (the owner, 2026-12-30: "whatsapp and teams are the meta chat equivleant ... The resumstion across different channels should not
# sync"): the tab's conversation, or one phone chat's own - its lines, what was brought up there and its place, under that chat's name. What was done to a task is the task's
def seat() -> str:
    from . import railwalk
    return railwalk.seat() or SEAT
def saying():
    "The trace of one turn of the coordinator's: its words go to his page as they are written (live.WORDS), by the name of the line or the press they answer - and one day to his ear."
    from . import live
    line = (_OP.get() or {}).get('OpId') or PRESS.get(); here_, began, first = seat() == SEAT, time.monotonic(), []
    def trace(kind, name='', detail=None):
        if kind == 'tool' and here_: live.emit(live.WORDS, look=name, line=line)          # ...what it looks at meanwhile, for his ear (livevoice)
        if kind != 'words' or not detail: return
        if not first: first.append(1); logger.info(f'metachat: its first words came after {time.monotonic() - began:.1f}s')
        if here_: live.emit(live.WORDS, text=str(detail), line=line)
    return trace
_READY = threading.Lock()
def ready(store):
    "His page is open: the coordinator's process is started ahead, so his first word is not what waits for it. Nothing is asked of a model."
    from . import clipool, concierge, railwalk
    def go():
        if not _READY.acquire(blocking=False): return
        try:
            with railwalk.seated(SEAT):
                if not (dock := general.dock_of(store)) or clipool.wire(f"{concierge.LIVE_KEY}:{dock['TaskId']}"): return
                if (ai := concierge._brain_for(store, dock['TaskId'], None)) and callable(getattr(ai, 'warm', None)): ai.warm(concierge.turn_system(store, ai, dock['TaskId']))
        except Exception as e: logger.debug(f'metachat: not started ahead - {e}')
        finally: _READY.release()
    threading.Thread(target=go, daemon=True, name='metachat-ready').start()
def of_seat(name: str) -> str: return name if (s := seat()) == SEAT else f'{name}:{s}'
def here() -> bool:
    "Is this turn the coordinator's: in its tab, or a line of his to it from a phone."
    from . import railwalk
    return railwalk.seat() == SEAT or bool(_OP.get()) or _SPEAKS.get()
_BOOT, _LOCKS, _GUARD = general.new_line_id(), {}, threading.Lock()
def one_at_a_time(what: str = 'turn'):
    "The lock of `what` in THIS conversation: the tab's and each chat's are apart, and none waits for another's model."
    with _GUARD: return _LOCKS.setdefault(of_seat(what), threading.Lock())
_SPEAKS = contextvars.ContextVar('metachat_speaks', default=False)       # ...or its own turn at a press of his (metawalk._speaks), on a phone as on the tab
_OP = contextvars.ContextVar('metachat_line', default=None)       # the row being read
PRESS = contextvars.ContextVar('metachat_press', default=None)       # ...or the name his page gave the press this turn is at
_FOR = contextvars.ContextVar('metachat_for', default=None)       # ...and what its model has his words do, in order: [a task's id], [it, its question] or ['new', kind, title] each


def _dock(store) -> int:
    from . import railwalk
    with railwalk.seated(seat()): return general.dock_task(store)[0]['TaskId']
def _params(op) -> dict: return json.loads(op['ParamsJson'] or '{}')
def _move(store, op, status: str, tid: int = None, **p) -> dict | None:
    "The row `op`, moved on - None where another press or the turn's own end moved it first."
    if not store.move_operation(op['OpId'], op['Version'], {'Status': status, 'TargetId': tid, 'ParamsJson': json.dumps({**_params(op), **p})}): return None
    store._poke('task-changed', task_id=_dock(store)); return store.get_operation(op['OpId'])


def turn(store, lid: str, text: str, files=(), to: int = None, target: str = None, llm=None, at: str = None, cancel=None) -> dict:
    """His line, under the page's name for it (`lid`): the same line under it again is answered with what came of it, and does nothing. `to`: the task whose
    card he pressed an answer on, `target` the one question it answers. `at`: what stood on his table as he said it. -> its state (_became)."""
    from . import concierge
    lid, said = str(lid or ''), {'text': str(text or '').strip(), 'files': list(files or ()), 'to': to, 'target': target, 'at': at}
    if not re.fullmatch(r'[\w-]{1,60}', lid): raise ValueError('that line has no name')
    if not said['text'] and not said['files']: raise ValueError('empty message')
    with store.one_write():
        if op := store.get_operation(lid):
            if any(_params(op).get(k) != v for k, v in said.items()): raise general.Stale('Another line went by that name already. This one was not sent.')
            return _became(store, op)
        store.add_operation({'OpId': lid, 'Kind': 'agent.line', 'TargetKind': of_seat(LINE), 'ParamsJson': json.dumps({**said, 'boot': _BOOT}), 'Actor': 'owner', 'Version': 1, 'Status': 'running'})
        concierge.record(store, _dock(store), 'user', said['text'], files=said['files'], line=lid)
    return _go(store, store.get_operation(lid), llm, cancel)


def heard(store, lid: str, text: str, files=(), at: str = None, cancel=None) -> dict:
    "A line of his from a phone, by its message's own name: one a process that ended had not finished is read again as that same line, and one that was answered is that answer."
    if not (op := store.get_operation(lid)): return turn(store, lid, text, files, at=at, cancel=cancel)
    if _became(store, op)['state'] == 'unfinished': press(store, lid, again=True)
    return _became(store, store.get_operation(lid))


def _go(store, op, llm=None, cancel=None) -> dict:
    from . import metawalk
    p = _params(op); to = p['to'] or addressed(p['text'])
    if to and not p.get('made') and not p.get('deed'): _send(store, op, int(to))          # ...whom it is for is said: that is never a move on
    else:
        # ...one limit for all his line asks of models; a file is the Assistant's to look at, whose words are read without it here
        with metawalk.one_step(): _read(store, op, llm, cancel)
    return _became(store, store.get_operation(op['OpId']))


def _read(store, op, llm, cancel=None):
    """The coordinator's turn on it - the one reader of his line (the owner, 2026-12-30: "one coordinator"): it answers, passes his words on, starts work, or names what comes up next (metawalk.named).
    An offer it made (offer) moved the row on already, and stands."""
    from . import concierge, metawalk, railwalk, say
    p, at, whom, met, brief, kept, has = _params(op), _OP.set(op), _FOR.set(deeds := []), _MET.set(set()), _BRIEF.set({}), concierge.KEPT.set(said := []), metawalk.HAND.set(hand := [])
    try:
        if p.get('deed') and not p.get('made'): _do(store, op, p['deed'], said); return
        if p.get('made'): _start(store, op, ''); _move(store, op, 'done', said=[c for c in said if c]); return          # ...it is that task already, whatever a model would read in it now
        _whole(p)
        with one_at_a_time(), railwalk.seated(seat()): concierge.say(store, p['text'] or 'What is this?', key=metawalk.table(store, p['at']), llm=llm, images=p['files'] or None, line=op['OpId'], trace=saying(), cancel=cancel)
        if cancel is not None and cancel.is_set(): _move(store, op, 'cancelled'); return          # ...he tapped a choice meanwhile: that is his answer, and nothing comes up over it
        op = store.get_operation(op['OpId'])          # ...with what its turn wrote on the line (reminds)
        # ...once its turn is over, with none of that turn's locks held
        if len(hand) > 2 and not metawalk.bring(store, hand, llm) and hand[3]: concierge.record(store, _dock(store), 'assistant', hand[3])
        quiet = not [c for c in said if c] and len(hand) < 3
        # ...each on a row of its own beside his line's: one that fails is his to send again by itself, and none is done twice
        for i, d in enumerate(deeds[1:], 2): _beside(store, op, i, d, said, _beside_his_words(store, deeds, d))
        if deeds: _do(store, op, deeds[0], said, _beside_his_words(store, deeds, deeds[0]))
        else: _move(store, op, 'done', said=[c for c in said if c])
        if any(c for c in said): metawalk.answered(store)
        if quiet and any(d[0] == 'new' for d in deeds): metawalk.go_on(store, p['at'], llm)          # ...it said nothing of it: the conversation goes on all the same
    except Exception as e:
        logger.warning(f'metachat: a line was not answered - {e}')
        _move(store, op, 'error', why=say.plain(e) or 'It was not answered.', said=[c for c in said if c])
    finally: _OP.reset(at); _FOR.reset(whom); _MET.reset(met); _BRIEF.reset(brief); metawalk.HAND.reset(has); concierge.KEPT.reset(kept)


def _beside_his_words(store, deeds: list, d: list) -> str:
    """What rides beside his words to one agent, said to be MetaChat's and not his. 'Do that then' reached the agent alone, three times: what it stood for - no counteroffer, no promise -
    had been asked for in full and was dropped, and the letter he had turned down came back each time."""
    b = (_BRIEF.get() or {}).get(json.dumps(d), ''); same = ' '.join(b.split()) == ' '.join(_params(_OP.get() or {'ParamsJson': '{}'}).get('text', '').split())
    return '\n\n'.join(filter(None, (_others(store, deeds, d), b and not same and f"What they ask of you, as MetaChat understood it from their conversation (its words, not theirs):\n{b}")))
def _others(store, deeds: list, d: list) -> str:
    "What else his line asked for and who has it: each agent hears the whole line, and the handbook's wrote the badges letter as well."
    name = lambda x: (x[2] if x[0] == 'new' else (store.get_task(x[0]) or {}).get('Title')) or 'another job'
    rest = [name(x) for x in deeds if x is not d]
    # ...and what is done already: an agent that read "remind me at 3" in his line set the reminder a second time
    did = [x for x in (_BRIEF.get() or {}).get('did', ())]
    return ' '.join(filter(None, (rest and f'Their line asked for {len(deeds)} things. This task is: {name(d)}. With other agents: {"; ".join(rest)}.', did and f'Done already, of what their line asked: {"; ".join(did)}.')))
def _do(store, op, d: list, said: list, others: str = ''):
    "One thing his line does, on the row `op`: work begun, or his words to a task's agent - or to the question it asked."
    if d[0] == 'new': _start(store, op, *d[1:], others=others); _move(store, store.get_operation(op['OpId']), 'done', said=[c for c in said if c]); return
    op = _move(store, op, 'running', said=[c for c in said if c], **({'answers': d} if len(d) > 1 else {}))
    if op: _send(store, op, d[0], others)
def _beside(store, op, n: int, d: list, said: list, others: str = ''):
    "What his line does besides: a row of its own by the line's name, shown only where it did not go."
    from . import say
    name = f"{op['OpId'][:56]}-{n}"
    if store.get_operation(name): return
    store.add_operation({'OpId': name, 'Kind': 'agent.line', 'TargetKind': of_seat(LINE), 'ParamsJson': json.dumps({**_params(op), 'said': [], 'boot': _BOOT, 'deed': d, 'of': op['OpId']}), 'Actor': 'owner', 'Version': 1, 'Status': 'running'})
    try: _do(store, store.get_operation(name), d, said, others)
    except Exception as e:
        logger.warning(f'metachat: one of the things a line asked for was not done - {e}')
        _move(store, store.get_operation(name), 'error', why=say.plain(e) or 'It was not done.')


def _start(store, op, kind: str, title: str = '', mid: int = None, others: str = ''):
    """His words as a task of their own, its agent started - New's one road, with what was said here before them as its brief: "look into that" names nothing by itself.
    Said here with the way to it. One made whose agent did not start is that task still, and is not made again."""
    from . import concierge, metawalk, say
    p, why = _params(op), ''
    made = lambda tid: store.update_operation(op['OpId'], {'ParamsJson': json.dumps({**_params(store.get_operation(op['OpId'])), 'made': tid})})          # ...on his line as it is made: read again after a restart, it is that task
    try:
        # ...stopped somewhere between making it and saying so: its own chat says whether its agent began, and where it does not, nobody claims either
        if tid := p.get('made'): why = '' if general.working(store, tid) or (t := chatlog._newest_turn(store, tid)) and (chatlog._kids(store, t) or json.loads(t['Body'] or '{}').get('text')) else 'cut'          # ...a turn put up for it and never taken over is no agent's
        else: tid = concierge.handoff_task(store, p['text'], kind, 'owner', said=p['text'], files=p['files'] or None, dock_tid=_dock(store), about='\n'.join(filter(None, (metawalk.told(store, p['at']) if p['at'] else '', f'The message it is about: m{mid}' if mid else '', others))), made_=made, todo=title if others.startswith('Their line asked for') else '',
                                        # ...called what its model calls the job: his sentence around it is no title. The words that go are his
                                        # ...and where it calls it nothing, by the mail it is about: "Blimey. i thought i signed that" was a task's name for the rest of the night (the fifteenth new user, 2026-12-31)
                                        **({'title': concierge._handoff_title(store, _dock(store), title)} if (title := title.strip() or str((store.get_message(mid) or {}).get('Subject') or '').strip() if mid else title.strip()) else {}))['taskId']
    except Exception as e:
        if not (tid := _params(store.get_operation(op['OpId'])).get('made')): raise
        why = f"{say.plain(e) or 'It did not start.'} Send it to its agent there."
    name = re.sub(r'[][]', '', (store.get_task(tid) or {}).get('Title') or task_ref(tid))
    concierge.record(store, _dock(store), 'assistant', f'[{name}](#task={tid}) was made, and Taskuary stopped as it started its agent. Open it to see whether it began.' if why == 'cut' else f'[{name}](#task={tid}) was made, but its agent did not start. {why}' if why else f'Started [{name}](#task={tid}).')


def _whole(p: dict):
    "A line goes with every file it is shown with, or not at all."
    from . import concierge
    if gone := [f for f in p['files'] if not os.path.isfile(f)]: raise general.Stale(f'{concierge._named(gone)} is no longer here, so nothing was sent.')


def _on_card(store, tid: int) -> dict | None:
    """The card that waits on `tid`, as words for its agent meet it: they set it aside and the agent writes it again, as a line typed in that task's own box does (rule 3).
    Refused for the very card they were about, "Friday only, fix it" left the wrong letter over its Send. None at a question, whose answer names it, and at a press that is no card of an agent's."""
    c = next(iter(card.his(store, tid)), None); r = c and c.get('row')
    if not r or c['kind'] not in (card.SEND, card.APPROVE) or card.asked(r) or not isinstance(r.get('ReviewId'), int): return None
    return {'review': r['ReviewId'], 'revision': verdicts.draft_revision(store, r['ReviewId'])}
def _send(store, op, tid: int, others: str = '') -> bool:
    "His words to task `tid`'s agent, and the row that says so, in one write. False where another press had it first."
    from . import metawalk, say, workerstate as ws
    # ...his answer is that question's while it waits; refused, his press on it again passes the words on
    p, line = _params(op), general.new_line_id(); (to, q) = p.get('answers') or (p['to'], p['target']); target = q if tid == to and (op['Status'] == 'running' or q and ws.stands(store, tid, q)) else None
    try:
        _whole(p)
        with store.one_write():
            # ...an answer is to a question: words that name an approval would pick on it, and only its own card's press does that
            if target and ws.stands(store, tid, target) and not ws.asks_words(store, tid, target): raise general.Stale('That waits for your press on its card, so nothing was sent.')
            if not _move(store, op, 'done', tid, line=line, why=''): return False
            # ...what he was looking at rides beside his words: "well change it then" reached an agent that had never heard what to change
            if not target and p.get('at') and (metawalk._row(store, p['at']) or {}) and _of(store, p['at']) == int(tid) and (seen := metawalk.told(store, p['at'])): events.note(store, int(tid), f'As the owner wrote this, the Assistant had just shown them this and said of it:\n{seen}')
            if others and not target: events.note(store, int(tid), others)
            out = general.to_agent(store, tid, p['text'], 'owner', frm='owner', files=p['files'] or None, line_id=line, wait=False, **({'target': target} if target else {'forward': _on_card(store, tid) or True}))
            if target and not ws.accepted(out): raise general.Stale(out.get('why') or 'It was not taken.')
            if not out.get('held'): metawalk.handed(store, tid)
    except Exception as e:
        if not isinstance(e, general.Stale): logger.warning(f'metachat: a line for task {tid} was not sent - {e}')
        _move(store, op, 'error', tid, why=say.plain(e) or 'It was not sent.', among=p.get('among') or [tid])
    return True


def _of(store, at: str) -> int | None:
    "The task that what stood before him is about."
    from . import metawalk
    f = metawalk._row(store, at) or {}; return (f.get('d') or f.get('item') or {}).get('tid')
def press(store, lid: str, tid: int = None, again: bool = False) -> bool:
    "His press on a line that is his to move: to task `tid` of those it offers, read `again`, or let go. False where it is no longer his."
    op = store.get_operation(lid)
    if not op or op['TargetKind'] != of_seat(LINE): return False
    was = _became(store, op); among = [a['tid'] for a in was.get('among') or ()]
    if was['state'] not in ('pick', 'failed', 'unfinished') or tid and int(tid) not in among or again and among: return False
    if tid: return _send(store, op, int(tid))
    if not (op := _move(store, op, 'running' if again else 'cancelled', boot=_BOOT)): return False
    if again: _go(store, op)
    return True


# WHO GETS HIS LINE: the task he addressed, or the one the Assistant reads it as being about, or a new one (the owner, 2026-12-29: "if we say anything agent will
# figure out which task we are talking about of if a new one is requried"). What goes is HIS WORDS AS TYPED, never the model's: what it read may be a stranger's mail
def addressed(line: str) -> int | None:
    "The task a line is addressed to by its form - `tell TQ-12 ...`, `ask TQ-12 ...`, `@TQ-12 ...`, `TQ-12: ...` - naming no other: a number inside a sentence is none."
    m = re.match(r"\s*(?:(?:(?:tell|ask)\s+|@)TQ-?0*(\d+)\b(?!['’])|TQ-?0*(\d+)\s*:)", str(line or ''), re.I)
    to = m and int(m[1] or m[2])
    return to if to and {int(n) for n in TQ_REF.findall(line)} == {to} else None


# WHAT ITS MODEL MAY DO. A kind that is not here, a decision's verb as well, is his to press where its own button is: that thing is shown instead (gate)
READ, SHOW, OFFER = 'read', 'show', 'offer'
MAY = {**dict.fromkeys(('activity.list', 'agents.list', 'agents.now', 'app.find', 'app.health', 'approvals.list', 'asks.list', 'calendar.read', 'chat.history', 'connection.read',
                        'connections.list', 'deleted.list', 'docs.search', 'errors.list', 'knowledge.search', 'mailbox.read', 'memory.about', 'memory.list', 'message.read',
                        'missed.check', 'outputs.find', 'pipe.list', 'pipe.read', 'report.read', 'reports.list', 'repos.list', 'rules.list', 'sender.read', 'setting.read',
                        'settings.list', 'task.read', 'tasks.list', 'timeline.search', 'tools.describe', 'tools.list'), READ),
       # ...each opens the page its button is on, as at the desk (concierge.call_turn)
       **dict.fromkeys(('connection.create', 'deleted.restore', 'hub.comment', 'hub.publish', 'hub.vote', 'page.open', 'rule.change'), SHOW),
       # ...and a letter to write or to change is its task's agent's: his words go there, and the card it raises is his to press
       **dict.fromkeys(('agent.tell', 'agent.answer', 'agent.continue', 'answer_agent', 'reply', 'redraft', 'task.clarify', 'task.handoff'), OFFER)}
def reads(kind: str) -> bool: return MAY.get(kind) == READ
# ...new work is an agent's, started here with his words; a note of his own is New's, with them in it
STARTS = ('regular_agent', 'coding_agent', 'task.setup', 'setup', 'report.create', 'meeting.new')
WRITES = ('reply', 'redraft', 'task.clarify', 'task.handoff')
NEW = {'task.create_from_text': '', 'mine': 'task'}


class Done(str): "What its model's ask came to, told back to it: it goes on from there, to the next thing he asked for or to its words to him."
def _is_for(store, *whom, brief: str = '') -> Done:
    "His words do this once its turn is over (_do). Asked for twice, it is one."
    on = _FOR.get(); again = next((d for d in on if d[:1] == list(whom[:1]) and (whom[0] != 'new' or d[2:] == list(whom[2:]))), None)
    # ...asked of the same agent once more in other words, those ride along too
    if again:
        if (b := _BRIEF.get()) is not None and (brief := brief.strip()[:4000]) and brief not in (was := b.get(k := json.dumps(again), '')): b[k] = f'{was}\n{brief}'.strip()
        return Done('')
    if whom[0] != 'new' and len(whom) == 1: _goes_through(store, int(whom[0]))
    on.append(list(whom))
    if (b := _BRIEF.get()) is not None and brief.strip(): b[json.dumps(list(whom))] = brief.strip()[:4000]
    if whom[0] == 'new' and len(whom[2]) > 60: on.pop(); from .concierge import CallMiss; raise CallMiss('`title` is missing: a few words naming the job. Nothing was done')
    if whom[0] == 'new': return Done(f'a new task is begun with their words, an agent of its own on it' + (f': "{whom[2][:120]}"' if whom[2] else ''))
    return Done(f"""their words, as they typed them, go to {'the question asked by ' if len(whom) > 1 else ''}the agent of {task_ref(whom[0])} "{(store.get_task(whom[0]) or {}).get('Title') or ''}"; what waits there for their press is set aside for what it writes next""")
def _goes_through(store, tid: int):
    """What his words to that agent would meet there, said before he is told they went: a question refuses them - "both are being drafted", and one never left - and a letter
    ready to send is set aside, by a line that only asked where it was. Said once a line: asked for again, they go."""
    from . import metawalk
    from .concierge import CallMiss
    op, ref, met = _OP.get(), task_ref(tid), _MET.get()
    if not _on_card(store, tid) and (w := general.on_him(store, tid)):
        q = next((str(r.get('Reason') or '') for c in w if card.asked(r := c.get('row') or {})), '')
        raise CallMiss(f'{ref} waits on them first' + (f', its agent asking: "{q[:500]}"' if q else '') + '. Words for its agent do not go past that: agent.answer gives it their answer, "forget it" too, and `next` with its row brings it up. Nothing was done')
    if op and _on_card(store, tid) and metawalk.before(store, _params(op)['at']) != tid and tid not in met:
        met.add(tid)
        raise CallMiss(f'{ref} has a card ready for their press, which is not what stood before them. Passed to its agent, their words set it aside and it is written again. `next` with its row shows it; the same CALL again passes the words on. Nothing was done')
_BRIEF = contextvars.ContextVar('metachat_brief', default=None)       # ...and what its model asked of each, by the deed
_MET = contextvars.ContextVar('metachat_met', default=frozenset())       # the tasks whose ready card this turn's model was told of
def _put_off(store, tid, until) -> Done:
    "Put away until the time they said: Taskuary's own record, nothing sent, and back with the same words."
    from . import concierge, operations, remind
    if not tid: raise concierge.CallMiss('it names no task of theirs. What they are to be reminded of and is no task yet is task.create_from_text, `kind` todo, `until` its time. Nothing was done')
    if not str(until or '').strip(): raise concierge.CallMiss('`until` is missing: the day, with the time they said. Nothing was done')
    try: out = remind.set_reminder(store, int(tid), until, 'owner')
    except ValueError as e: raise concierge.CallMiss(f'{e}. Nothing was done')
    operations.record_direct(store, 'task.defer', int(tid), {'until': until}, 'owner', out)
    if out.get('remindAt') and (op := _OP.get()): store.update_operation(op['OpId'], {'ParamsJson': json.dumps({**(was := _params(store.get_operation(op['OpId']))), 'reminds': [*was.get('reminds', []), [int(tid), out['remindAt']]]})})
    if (b := _BRIEF.get()) is not None: b.setdefault('did', []).append(f'the reminder "{(store.get_task(tid) or {}).get("Title") or task_ref(tid)}" is set for {out.get("remindAt") or until}')
    return Done(f"{task_ref(tid)} is put away and comes back {out.get('remindAt') or 'now'}")


def reminded(store, tid: int, until) -> str:
    """The reminder the line that reached task `tid`'s agent set itself, where the agent asks for one that same day - '' for none. Each agent hears the whole line, and
    one told "done already" set it a second time all the same (the sixteenth new user, 2026-12-31)."""
    from . import remind
    try: day = str(remind.parse(until) or '')[:10]
    except ValueError: return ''
    last = store._one("SELECT ParamsJson FROM operation WHERE Kind='agent.line' AND (TargetId=? OR json_extract(ParamsJson,'$.made')=?) ORDER BY rowid DESC LIMIT 1", (int(tid), int(tid)))
    of = (_params(last) if last else {}); whole = store.get_operation(of.get('of') or '') if of.get('of') else None
    hit = next((t for t, at in (_params(whole) if whole else of).get('reminds', []) if day and at[:10] == day and t != int(tid)), None)
    return str((store.get_task(hit) or {}).get('Title') or '') if hit else ''
def _reminds(store, p: dict) -> Done:
    "A thing of his own to be reminded of, that is no task yet: on his list and put away until its time - nothing leaves, so his ask is all it takes."
    from . import concierge, remind
    text = str(p.get('title') or p.get('text') or '').strip()
    if not text: raise concierge.CallMiss('`text` is missing: what they are to be reminded of. Nothing was done')
    if not remind.parse(p['until']): raise concierge.CallMiss(f"{p['until']!r} is no day or time Taskuary reads. Nothing was done")
    return _put_off(store, concierge.handoff_task(store, text, 'task', 'owner', title=text, said=text, dock_tid=_dock(store))['taskId'], p['until'])
def counts(store, items: list) -> str:
    """What is in his inbox by what it asks of him, as the page beside his conversation counts it: told "12 on you" of twelve open tasks, it said so beside "0 need you"
    (the twenty-first new user, 2027-01-01)."""
    from . import metawalk
    need = {d['tid'] for d in metawalk._waits(store)}; tasks = {i['tid'] for i in items if i.get('tid')} | need
    return f'NEED THEIR PRESS OR ANSWER NOW: {len(need)}. OPEN TASKS IN ALL: {len(tasks)}. REPORTS AND NOTICES UNREAD: {sum(not i.get("tid") for i in items)}.'
def buttons_of(store, tid: int) -> list:
    "The buttons on what waits there, by the words on them: named from memory, he was told to press one that was not on his screen."
    from . import remote_assistant as ra
    try:
        names = [n for n, _ in ra.card_picks(store, {'tid': tid, 'kind': 'task'}) if n != ra.EDIT]
        # ...his desk's letter has its Dismiss, which the phone's picks leave out: told to bin one, it named a Mark done that was not there
        return names + [ra.DISMISS] * ((ra.front_card(store, {'tid': tid}) or {}).get('Kind') in ('draft', 'draft_reply', 'reply'))
    except Exception as e: logger.debug(f'metachat: the buttons of task {tid} were not read - {e}'); return []
def _aloud(store, tid: int) -> str: return f". Its buttons: {', '.join(names)}" if (names := buttons_of(store, tid)) else ''


def _at_their_word(store, tid: int) -> str:
    "...and of those, what their words do: 'forget that email' asked for the task to be closed, and he was told to press Dismiss (the tenth new user, 2026-12-31)."
    d = next((d for d in decisions_of(store, tid) if d['kind'] == APPROVAL and len(d['rids']) == 1), None)
    return ". The email that waits there is sent (`approve`) or put down (`not_ours`) at their word, by your CALL" if d and next(iter(card.his(store, tid)))['kind'] == card.SEND else ''
CLOSES = ('task.complete', 'close', 'close_note')
PRESSES = {'approve': 'approve', 'not_ours': 'reject'}          # ...the decisions that are his own press on an email, said: "send that one", "forget that email"
def _by_word(store, kind: str, on: dict | None, before: int | None):
    """HIS WORDS PRESS THE EMAIL HE WAS SHOWN (the owner, 2026-12-31: "yes on send that one espeically with voice", and "forget that email ... should mean ignore"). What he means
    is the coordinator's to read; the press is the card's own (card.press). Held in code, as mail it read may be a stranger's: only on a line he typed, only an email, and a Send
    only as this conversation drew it to him - changed since, it is shown again. None where no email waits: what else a decision does is its own button's."""
    from . import concierge, metawalk
    op, tid = _OP.get(), int((on or {}).get('tid') or 0) or (before if not on else 0)
    d = next((d for d in decisions_of(store, tid) if d['kind'] == APPROVAL and len(d['rids']) == 1), None) if op and _params(op)['text'] and tid else None
    if not d or next(iter(card.his(store, tid)))['kind'] != card.SEND: return None
    rid = d['rids'][0]; rv = store.get_review(rid) or {}
    if kind == 'approve':
        if 'approve' not in card.presses(store, rv): return None
        if not metawalk.drew(store, d): raise concierge.CallMiss(f'{d["ref"]}: they have not been shown that email as it stands now, so it was not sent. `next` with its row shows it')
    got = card.press(store, rid, PRESSES[kind])
    if not got['ok']: raise concierge.CallMiss(f'{d["ref"]}: {got["did"]}')
    store.audit('review', rid, 'by_word', 'owner', detail={'line': _params(op)['text'][:500], 'press': kind})
    what = got['did'] or ('Sent.' if kind == 'approve' else 'Dismissed.')
    if (b := _BRIEF.get()) is not None: b.setdefault('did', []).append(f'the email on "{d["title"]}": {what}')
    return Done(f'{d["ref"]} "{d["title"]}": {what}')
def _settles(store, kind: str, p: dict, on: dict | None, before: int | None) -> Done | None:
    """HIS WORDS CLOSE A TASK HE NAMES AND CLEAR WHAT ONLY INFORMS HIM (the owner, 2027-01-01: "Yes on 1"). Which it is, is the coordinator's to read; held in code as a Send is: only on a
    line he typed, and never over what waits for him. None where that is his own button's still: what is old by the count, and a set with something of his in it."""
    from . import concierge, metawalk
    op, sel = _OP.get(), p.get('select') if isinstance(p.get('select'), dict) else {}
    if not op or not _params(op)['text'] or sel.get('older_than_hours'): return None
    if kind in ('pipe.clear', 'pipe.close') and (ns := metawalk.rows_of(sel.get('keys')) or not sel.get('keys') and kind == 'pipe.clear' and metawalk.rows_in(store, sel)):
        rs = [metawalk.HAND.get()[0][n - 1][2] for n in ns]
        if all(r and metawalk._informs(store, r) for r in rs):
            if not (read := metawalk.read_by_word(store, [r['key'] for r in rs])): raise concierge.CallMiss('none of those could be marked read. Nothing was done')
            return _did(store, None, f"{len(read)} marked read, and they can be brought back: {'; '.join(read)[:600]}")
    if kind == 'pipe.close': tids = [int(m[1]) for k in sel.get('keys') or () if (m := re.fullmatch(r'(?:TQ-|task:)0*(\d+)', str(k)))]; tids = tids if len(tids) == len(sel.get('keys') or ()) else []
    elif kind in CLOSES or kind == 'button.light' and p.get('button') in CLOSES:
        if not on and not _handle(p) and before: raise concierge.CallMiss(f'which task is not said. What stood before them is {task_ref(before)} "{(store.get_task(before) or {}).get("Title") or ""}": `on` names it where that is the one they want closed. Nothing was done')
        tids = [int(on['tid'])] if on and on.get('tid') else []
    else: return None
    if not tids or len(tids) == 1 and decisions_of(store, tids[0]): return None          # ...a card of it waits: that comes up, its own buttons on it
    gone, stay = metawalk.close_by_word(store, tids)
    if not gone: raise concierge.CallMiss(f"{'; '.join(stay)}. Nothing was done")
    return _did(store, tids, f"marked done: {'; '.join(gone)}. Reopen stands beside each" + (f". Not closed: {'; '.join(stay)}" if stay else ''))
def _did(store, tids, what: str) -> Done:
    "...on record as his, by the line that said it, and told to whoever else hears that line."
    for tid in tids or (): store.audit('task', tid, 'by_word', 'owner', detail={'line': _params(_OP.get())['text'][:500]})
    if (b := _BRIEF.get()) is not None: b.setdefault('did', []).append(what)
    return Done(what)
def decisions_of(store, tid: int) -> list: return _decisions(store, t) if (t := store.get_task(int(tid))) else []


def gate(store, kind: str, p: dict, said: str = '') -> dict | None:
    """The one door of what its model asks for, a tool or a decision: None where the desk's own road shows it, else what he is answered with. What is his press, or names
    nothing, goes back to the model as a miss (concierge.CallMiss): it is the one who talks with him, and says what is so or asks for the right thing."""
    from . import concierge, metawalk
    if MAY.get(kind) == SHOW: return None
    if kind == 'next' and metawalk.unfit((metawalk.HAND.get() or [()])[0], p) and ('next', 'told') not in _MET.get(): _MET.get().add(('next', 'told')); raise concierge.CallMiss(metawalk.UNFIT)
    # ...one thing comes up at a time: "press All read, next to clear the eight" was said over another card, whose row it had named (the sixteenth new user, 2026-12-31)
    if kind == 'next' and (rows := (_BRIEF.get() or {}).get('clears')) and buttons.label('next', 'batch') in said: p = {**p, 'rows': rows}
    if kind == 'next' and p.get('rows') and metawalk.named(p['rows'], said): return {'say': said, 'options': [], 'chips': [], 'decision': None}
    # ...a task he wants gone comes up with the press that does it: told of a button under More actions, he was sent to one he could not see, twice (the nineteenth new user, 2027-01-01)
    if kind in ('task.not_a_task', 'pipe.remove') or kind == 'button.light' and p.get('button') in ('remove', 'not_ours'):
        keys = (p.get('select') or {}).get('keys') if isinstance(p.get('select'), dict) else [_handle(p)]
        if isinstance(keys, list) and len(keys) == 1 and all(re.fullmatch(r'TQ-\d+', str(k)) for k in keys) and metawalk.offer_old(store, 'remove', {'keys': keys}, said or HIS_PRESS): return {'say': '', 'options': [], 'chips': [], 'decision': None}
    if got := _settles(store, kind, p, _named(store, kind, p) if kind in CLOSES or kind == 'button.light' else None, metawalk.before(store, _params(_OP.get())['at'])): return got
    # ...several he wants gone are the list he goes through together, each his to press: what clears a set puts nothing down here by itself
    if kind in ('pipe.remove', 'pipe.clear') and (rows := metawalk.rows_of((p.get('select') or {}).get('keys') if isinstance(p.get('select'), dict) else None) or not (p.get('select') or {}).get('older_than_hours') and metawalk.rows_in(store, p.get('select'))):
        # ...and it hears that nothing went yet, once a line: told nothing, it said "Clearing all nine FYIs now" over a list that waited for a press, three times,
        # and what else he had asked for in that line was never begun (the eleventh new user, 2026-12-31)
        if not (kind, 'told') in _MET.get():
            _MET.get().add((kind, 'told')); _BRIEF.get()['clears'] = rows
            raise concierge.CallMiss(f'nothing is cleared yet: {"it goes" if len(rows) == 1 else f"these {len(rows)} go"} at the owner\'s own press, on **{buttons.label("next", "batch")}**, the button drawn under your words where you bring them up - '
                                     f'{json.dumps({"kind": "next", "params": {"rows": rows}})}')
        if metawalk.named(rows, said): return {'say': said, 'options': [], 'chips': [], 'decision': None}
    # ...what is old goes together, counted first: the count comes up with its one press
    # ...and so do several he names: told one press a task, four finished ones were to be closed one by one (the twelfth new user, 2026-12-31)
    if kind in ('pipe.close', 'pipe.clear') and isinstance(sel := p.get('select'), dict) and (sel.get('older_than_hours') and not sel.get('keys') or kind == 'pipe.close'):
        # ...brought up with no word of its own, three titles and a button answered two things he had asked for (the eighteenth new user, 2027-01-01). Said once: asked for again, it comes up
        if not sel.get('older_than_hours') and not (said or '').strip() and 'bare' not in (met := _MET.get() if _MET.get() is not None else set()):
            met.add('bare'); raise concierge.CallMiss('your words to them are missing: they would see the titles and a button, and no answer to what they asked. Nothing came up')
        if metawalk.offer_old(store, kind.split('.')[1], sel, said): return {'say': '', 'options': [], 'chips': [], 'decision': None}
        if not sel.get('older_than_hours'): raise concierge.CallMiss('none of those can be closed by a press: an agent is at work on each, a card of it waits for them, or it is not on their list. Nothing was done')
        return _says(store, 'Nothing on your list that old can be cleared.')
    on, op = _named(store, kind, p), _OP.get()
    # ...an answer that names no task is to the question he wrote under: its tool says so
    if kind in ('agent.answer', 'answer_agent') and not on and not _handle(p) and (q := metawalk.question(store, _params(op)['at'])): return _is_for(store, q['tid'], q['target'])
    before = metawalk.before(store, _params(op)['at'])
    if kind in PRESSES and (on or not _handle(p)) and (got := _by_word(store, kind, on, before)): return got
    if kind == 'task.defer': return _put_off(store, (on or {}).get('tid'), p.get('until'))
    if kind == 'task.create_from_text' and str(p.get('kind') or '') in ('task', 'todo') and p.get('until'): return _reminds(store, p)
    # ...a line that names no task is not taken for one about whatever stood there: "whatever, just what matters" went to a supplier's letter as a change to it
    if kind in ('agent.tell', *WRITES) and not on and not _handle(p) and before and not p.get('new'):
        raise concierge.CallMiss(f'which task is not said. What stood before them is {task_ref(before)} "{(store.get_task(before) or {}).get("Title") or ""}": `on` names it where their words are for its agent. Nothing was done')
    # ...a job on a task he has is that task's agent's: his words go there, as they do when it is told
    if (MAY.get(kind) == OFFER or kind in STARTS and not p.get('new')) and on and on.get('tid') and (store.get_task(on['tid']) or {}).get('Status') not in ('done', 'dropped'):
        # ...the answer to the question he wrote under is that question's, a file with it too: given to the task as words beside it, it was refused for the very question it answers
        # ...or, where he wrote it with something else before him, the question that waits on the task it names
        q = kind in ('agent.answer', 'answer_agent') and next((q for q in (metawalk.question(store, _params(op)['at']), metawalk.asks(store, int(on['tid']))) if q and q['tid'] == int(on['tid'])), None)
        return _is_for(store, int(on['tid']), *([q['target']] if q else []), brief='' if q else _asked(p))
    if kind in ('regular_agent', 'coding_agent') and p.get('verb') and not p.get('new') and not on and not _handle(p):          # ...a decision that says no new job is the hand-off of what stands before him, as at his desk
        if before and (store.get_task(before) or {}).get('Status') not in ('done', 'dropped', None): return _is_for(store, before, brief=_asked(p))
        if p.get('new') is False: return _shown(store, kind, p, on, _params(op)['text'])          # ...it said this is no new job and nothing stands before him: none is made of his question
    # ...a task it named and that is not there is no new work; a letter to somebody no task is about is
    if (kind in STARTS or kind in WRITES and not (on or {}).get('tid') or kind == 'task.create_from_text' and str(p.get('kind') or 'general') not in ('task', 'todo')) and (not on or kind in WRITES) and (on or not _handle(p)) and _params(op)['text']:
        return _is_for(store, 'new', 'coding' if kind == 'coding_agent' or p.get('kind') == 'coding' else 'general', _titled(p), brief=_asked(p))
    # ...work on a message no task has yet is work begun: shown the message instead, he was told to press Send to agent where there was none
    if kind in STARTS and on and on.get('mid') and not on.get('tid'): return _is_for(store, 'new', 'coding' if kind == 'coding_agent' else 'general', _titled(p), int(on['mid']), brief=_asked(p))
    return _shown(store, kind, p, on, _params(op)['text'])


FIX = 'MetaChat asked for this to be put right before you see it: '
def _put_right(store, p: dict) -> str:
    """A draft it sees is wrong, or work that is not finished or not shown to be true, goes back to the agent whose it is, before he is told of it (the owner, 2026-12-31: "it should
    tell agent fix it not do it itself"; 2027-01-01: "of course if not how are they coordintaors???"). What is unfinished is the coordinator's to judge; held in code: once until something
    new comes to the task - two that disagree never pass one thing back and forth unseen - never over a card or a question that waits for him, and never a draft he is changing.
    By the road his own words take, under its own name (general.COORDINATOR)."""
    from . import ingest, metawalk
    on = _named(store, 'redraft', p); tid = int((on or {}).get('tid') or 0); say_ = str(p.get('text') or '').strip()
    draft = tid and _on_card(store, tid)
    if not tid or not draft and ((store.get_task(tid) or {}).get('Status') not in ('open', 'in_progress', 'waiting') or not (chatlog._newest_turn(store, tid) or {}).get('Body')): return 'nothing an agent made waits there. Nothing was done'
    if not draft and general.on_him(store, tid): return 'its agent waits for them there, so nothing goes back before they answer. Nothing was done'
    if not draft and general.working(store, tid): return 'its agent is at work on it now. Nothing was done'
    if not say_: return 'it needs `text`: what is wrong. Nothing was done'
    if ingest.stays_his(store, tid): return 'they are changing that draft themselves, so it stays as it is. Nothing was done'
    last = store._one("SELECT json_extract(Body,'$.text') t FROM chatlog WHERE TaskId=? AND Kind IN ('line','arrival') ORDER BY Id DESC LIMIT 1", (tid,))
    if str((last or {}).get('t') or '').startswith(FIX): return 'its agent was asked to put it right already and this is what it wrote. Nothing was done; what is still wrong is theirs to hear'
    try: general.to_agent(store, tid, FIX + say_[:2000], general.COORDINATOR, frm='owner', wait=False, built=True, **({'forward': draft} if draft else {}))
    except Exception as e: logger.warning(f'metachat: work on task {tid} was not sent back - {e}'); return 'it did not reach its agent. Nothing was done'
    if not draft: metawalk.sent_back(store, tid); return f'{task_ref(tid)}: its agent has it back and is on it now. You hear of it when it stops'
    return f'{task_ref(tid)}: its agent is putting that draft right now. The one that waited is set aside, and the new one waits for them once it is written'


def carry(store, kind: str, p: dict) -> tuple:
    """New work he asked for and its answer left unbegun, asked for by the coordinator in a turn of its own: heard at the same door, and his line's to do (done_beside).
    ...and a draft it sees is wrong (_put_right). Only those: his words are never passed to an agent with no line of his that says so. -> what is told back to it, and what is to be done. Thrown away, "I'll get Paula's email ready" had newsletters come up under it and nobody writing. Called on a context of its own."""
    from . import concierge
    if kind == 'redraft': return _put_right(store, p), None
    op = store._one("SELECT * FROM operation WHERE TargetKind=? AND Kind='agent.line' AND Status='done' AND json_extract(ParamsJson,'$.deed') IS NULL ORDER BY CreatedAt DESC, rowid DESC LIMIT 1", (of_seat(LINE),))
    if not op or kind not in (*STARTS, 'task.create_from_text'): return f'{kind} is done on a line of theirs, and this turn answers none. Nothing was done', None
    _OP.set(op); _FOR.set(deeds := [])
    if _MET.get() == frozenset(): _MET.set(set())
    try: out = gate(store, kind, p)
    except (concierge.CallMiss, HisPress) as e: return str(e), None
    return (str(out), (op, deeds[0], str(p.get('text') or '')[:2000])) if deeds and deeds[0][0] == 'new' else (f'{kind} is done on a line of theirs, and this turn answers none. Nothing was done', None)
def done_beside(store, op, d: list, brief: str = ''):
    n = 2
    while store.get_operation(f"{op['OpId'][:56]}-{n}"): n += 1
    _beside(store, op, n, d, [], f'The job, as MetaChat put it to them after that line: {brief}' if brief else '')


def _titled(p: dict) -> str:
    "What the job is called. His own sentence is no name for it: \"Yikes. ok so what do I do about it, can you sort it\" was the trucks without cover for the rest of the night (the nineteenth new user, 2027-01-01)."
    from .concierge import CallMiss
    if t := str(p.get('title') or '').strip(): return t
    plain = lambda s: ' '.join(str(s or '').lower().split()); text = str(p.get('text') or '').strip()
    if text and plain(text) == plain(_params(_OP.get()).get('text')) and len(text.split()) > 6: raise CallMiss('`title` is missing: a few words naming the job. Nothing was done')
    return text
def _asked(p: dict) -> str:
    """What its model asked of the agent, by whichever name that tool gives it: `agent.continue` calls it `note`, and read as `text` alone it was dropped - an agent stopped at one chapter
    of sixteen heard only "good. send gail's one", and answered that (the eighteenth new user, 2027-01-01)."""
    return str(next((p[k] for k in ('text', 'note', 'instructions') if p.get(k)), ''))
def _handle(p: dict) -> str:
    on = next((str(p[k]) for k in ('on', 'ref', 'target', 'id', 'mid') if p.get(k)), '')
    return task_ref(int(on)) if on.isdigit() else on
def before_him(store) -> str:
    "...what stood before him as he wrote the line this turn answers."
    from . import metawalk
    op = _OP.get(); s = metawalk.told(store, _params(op)['at']) if op and _params(op).get('at') else ''
    return f'WHAT YOU SHOWED THEM JUST BEFORE THIS LINE (their "it" and "that"):\n{s}' if s else ''
def _named(store, kind: str, p: dict) -> dict | None:
    "The item it names by its handle - or, for the next one, what his walk would bring up, which stays where it is and is read by nobody."
    from . import concierge, funnel, lanes, metawalk
    if kind == 'next':
        rail = funnel.pile(store, quiet=True, wait=False).get('items') or []
        if not p.get('section'): return metawalk.coming(store, rail)
        key = next((r['key'] for r in rail if lanes.level_of(r) == concierge.rail_section(p['section'])), None)
    else:
        key = concierge._resolve_named(store, _handle(p), None)
    return (funnel.next_item(store, key) or funnel.item_for_key(store, key)) if key and key != '?' else None


class HisPress(Exception):
    "What its model asked for is his own press: `to`, the thing its button is on, comes up under what the model says of it (pressed_by_him)."
    # ...a page is a link, by the words on it: told "New with your words in it", it sent him to a Make it a task that was not there (the twenty-first new user, 2027-01-01)
    def __init__(self, *to): self.to = to; super().__init__(f'that is the owner\'s own press, on {"" if re.match("#(task|msg)=", to[0]) else "the link "}"{"" if re.match("#(task|msg)=", to[0]) else "Open "}{to[1]}". Nothing was done; it comes up under your words{to[2] if len(to) > 2 else ""}'); self.to = to[:2]
HIS_PRESS = 'Nothing was done: it is yours to press, here.'          # ...said only where its model said nothing
def pressed_by_him(store, to: tuple, said: str) -> dict:
    "What only his press does, brought up under what the coordinator says of it."
    return linked(store, *to, f'{said}\n\n' if said else 'Nothing was done. ', said or HIS_PRESS)
def linked(store, href: str, name: str, note: str = 'Nothing was done. ', why: str = HIS_PRESS) -> dict:
    """What its model brings up, brought up: a task or a message of his inbox is its own card under his line, its buttons with it, over what is said of it (`why`) - and what is
    not there is a link he presses. Nothing is read or changed by itself."""
    from . import metawalk
    if (m := re.fullmatch(r'#(task|msg)=(\d+)', href)) and metawalk.bring_up(store, **{{'task': 'tid', 'msg': 'mid'}[m[1]]: int(m[2])}, why=why): return {'say': '', 'options': [], 'chips': [], 'decision': None}
    return _says(store, f"{note}[Open {re.sub(r'[][]', '', name)}]({href})")
def _says(store, said: str) -> dict:
    from . import concierge
    concierge.record(store, _dock(store), 'assistant', said)
    return {'say': said, 'options': [], 'chips': [], 'decision': None}


def _shown(store, kind: str, p: dict, on: dict | None, typed: str) -> dict:
    "The thing an act is about, where the act's own button is: its task, message, report, setting or page."
    from . import appfacts, concierge, operations, settings_schema, words as places
    about, to = (operations.KINDS.get(kind) or ('',))[0], None
    if on and on.get('tid'): to = f"#task={int(on['tid'])}", on.get('title') or task_ref(on['tid'])
    elif on and on.get('mid'): to = f"#msg={int(on['mid'])}", on.get('title') or 'the message'
    elif rep := appfacts.find_report(store, str(p.get('title') or ''), (on or {}).get('source_id') or p.get('source_id')) if about == 'source' or on and on.get('source_id') else None:
        to = concierge.report_page(store, rep['source_id'], kind, rep['title'])[0], rep['title']
    elif kind in NEW:
        tab = NEW[kind] or str(p.get('kind') or '').lower(); tab = concierge.NEW_TAB.get(tab, (tab if tab == 'meeting' else '',))[0]
        to = f"#new-task{f'&kind={tab}' if tab else ''}&text={quote(typed, safe='')}", 'New with your words in it'
    elif about == 'setting':
        rows, label = appfacts.settings(store), str(p.get('label') or '').strip().lower()
        r = next((x for x in rows if x['key'] == str(p.get('setting') or p.get('key') or '')), None) or next((x for x in rows if label and label in x['label'].lower()), None)
        to = settings_schema.href(r['key'], r.get('group') or '') if r else places.href('settings'), f"Settings{' at ' + r['label'] if r else ''}"
    elif about == 'connector':
        c = appfacts.find_connection(store, str(p.get('name') or ''), p.get('connector_id')); to = f"#connector={c['type'] if c else ''}", c['name'] if c else 'Connections'
    elif about in ('memory', 'person') or kind == 'remember': to = places.href('memory'), 'Memory'
    elif kind == 'agents.stop': to = '#board', 'the Board'
    if kind == 'next': return linked(store, *to, '', '') if to else _says(store, 'Nothing else is waiting.')
    if to and on and on.get('tid'): to = *to, _aloud(store, int(on['tid'])) + _at_their_word(store, int(on['tid']))
    raise HisPress(*to) if to else concierge.CallMiss('it names nothing that is here. Nothing was done')


def _became(store, op) -> dict:
    """What came of a line of his, off its own row. `state`: running | unfinished (Taskuary closed on it: his to send again, for what it did by then is not known) |
    failed (`why`; with `among`, it was not sent) | pick (`among`) | done - or, given to task `tid`'s agent, what that task's own record says (_given)."""
    p, tid, st = _params(op), op['TargetId'], op['Status']
    if st == 'running': return {'state': 'running' if p['boot'] == _BOOT else 'unfinished'}
    if st == 'cancelled' or st == 'done' and not p.get('line'): return {'state': 'left' if st == 'cancelled' and p.get('among') else 'done'}
    name = lambda i: {'tid': i, 'ref': task_ref(i), 'title': (store.get_task(i) or {}).get('Title') or ''}
    state, why = ('pick', '') if st == 'proposed' else ('failed', p['why']) if st == 'error' else _given(store, tid, p['line'])
    return {'state': state, **({'why': why} if why else {}), **(name(tid) if tid else {}), **({'among': [name(i) for i in p.get('among') or [tid] if i]} if state in ('pick', 'failed') and (tid or p.get('among')) else {})}


def _given(store, tid: int, line: str) -> tuple:
    """Where words given to a task stand: `has` only once the turn that took them is on its record - waiting | trust (kept for it) | unsure (given, and nothing says it
    was taken) | stopped (that turn did not finish) | failed (typed, and never went in). -> (state, why)"""
    if not (r := store._one("SELECT Id, Body FROM chatlog WHERE TaskId=? AND Key=? AND Kind='line'", (tid, line))): return 'trust' if origin.keeps_him(store, tid) else 'waiting', ''
    b, given = json.loads(r['Body'] or '{}'), store._one("SELECT Grp, Sid FROM heard WHERE TaskId=? AND Kind='line' AND Ref=?", (tid, line))
    if b.get('err'): return 'unsure' if b.get('over') else 'failed', b['err']
    if not given: return 'waiting', ''
    # ...the turn begun for it, the one its hand-over began, or the rest of the one it went into (turnend.go_on_) - whose own agent took it (`Sid`), or has gone on since
    t = store._one("SELECT * FROM chatlog c WHERE TaskId=? AND Kind='turn' AND Parent IS NULL AND (Key LIKE ? OR Key LIKE ? OR Key IN (SELECT 't:' || Ref FROM heard WHERE TaskId=? AND Kind='turn' AND Grp=?)) "
                   'ORDER BY Id DESC LIMIT 1', (tid, f't:{line}:%', f"%+{r['Id']}", tid, given['Grp']))
    # ...the rest of a turn that did nothing under his line is over as the turn that takes it begins (chatlog._heard): the next thing in the chat, nothing between
    if t and t['State'] == 'done' and (e := json.loads(t['Body'] or '{}')).get('cont') and not e.get('text') and not chatlog._kids(store, t):
        n = store._one('SELECT * FROM chatlog WHERE TaskId=? AND Parent IS NULL AND Id>? ORDER BY Id LIMIT 1', (tid, t['Id']))
        if n and n['Kind'] == 'turn': t = n
    if t and t['State'] in ('failed', 'stopped'): return 'stopped', ''
    if t and t['State'] != 'starting' and (given['Sid'] or chatlog._kids(store, t) or not json.loads(t['Body'] or '{}').get('cont')): return 'has', ''
    # ...between the words going in and the turn they begin there is a moment with neither on record: "it is not certain" was said over a reply that had them (the twelfth new user, 2026-12-31)
    return 'waiting' if turnend.starting(store, tid) or general.session_for(tid) and general.working(store, tid) else 'unsure', ''


def _row(store, op) -> dict:
    return {'id': op['OpId'], 'line': op['OpId'], 'role': 'user', 'at': op['CreatedAt'], **{k: v for k, v in _params(op).items() if k in ('text', 'files')}, **_became(store, op)}


NOT_IN = "EXISTS (SELECT 1 FROM chatlog c WHERE c.TaskId=TargetId AND c.Key=json_extract(ParamsJson,'$.line') AND json_extract(c.Body,'$.err')<>'')"          # ...given to a task, and not taken there: still his to move
SHOWN = 60
def talk(store, since: float = 0) -> tuple:
    """His conversation here, oldest first: his lines, each its own row with what came of it, the Assistant's words, and what was brought up to him - from `since`,
    where the page that asks began, so nothing it drew goes; else its newest SHOWN. A line still his to move stays, however long ago he said it.
    -> (its rows, where they begin, where to begin for as many again before those - 0 at its very start)"""
    from . import concierge, metawalk, railwalk
    with railwalk.seated(seat()): dock = general.dock_of(store)
    if not dock: return [], 0, 0
    brought, on = store._rows('SELECT * FROM operation WHERE TargetKind=? ORDER BY rowid', (of_seat(metawalk.SHOWN),)), metawalk.state(store)['focus']
    said = [c for c in concierge.history(store, dock['TaskId']) if c['text'].strip() or c.get('files')]
    ats = sorted([_epoch(c['at']) for c in said] + [_epoch(op['CreatedAt']) for op in brought]); start = since or (ats[-SHOWN] if len(ats) > SHOWN else ats[0] if ats else 0); before = [a for a in ats if a < start]
    said, shown = [c for c in said if _epoch(c['at']) >= start], [(metawalk.shown(store, op), _params(op).get('after') or 0) for op in brought if _epoch(op['CreatedAt']) >= start or op['OpId'] == on]
    names = [c['line'] for c in said if c.get('line')]
    ops = {op['OpId']: op for op in store._rows(f"""SELECT * FROM operation WHERE TargetKind=? AND (Status IN ('proposed','error') OR Status='running' AND (json_extract(ParamsJson,'$.deed') IS NULL OR json_extract(ParamsJson,'$.boot')<>'{_BOOT}') OR OpId IN ({','.join('?' * len(names))})
        OR {NOT_IN})""", (of_seat(LINE), *names))}
    # ...whose answer each is: kept with the line it was said for as that line is over, and until then the one being read
    whose, read = {cid: op['OpId'] for op in ops.values() for cid in _params(op).get('said') or []}, next((c for c in said if (ops.get(c.get('line')) or {}).get('Status') == 'running'), {'id': float('inf')})
    out = [_row(store, ops.pop(c['line'])) if c.get('line') in ops else {**({'for': f} if c['role'] == 'assistant' and (f := whose.get(c['id']) or c['id'] > read['id'] and read['line']) else {}), 'id': c.get('line') or f"c{c['id']}", 'role': c['role'], 'text': c['text'], 'at': c['at']} for c in said]
    # ...of one second, as they came: what was brought up keeps the last thing said before it (`after`)
    all_ = [(r, c['id'], 0) for r, c in zip(out, said)] + [(r, after, 1) for r, after in shown] + [(_row(store, op), float('inf'), 0) for op in ops.values()]
    rows = [r for r, *_ in sorted(all_, key=lambda x: (_epoch(x[0]['at']), *x[1:]))]
    return rows, start, before[-SHOWN:][0] if before else 0
