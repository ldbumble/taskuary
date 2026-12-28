"""METACHAT: one conversation over all his work (docs/design/r1-home.md, metachat-assistant.md) - what waits on him across every task, and what he says here.

What waits is each card that is his to move (card.his), read from the records: that read (snapshot) starts no turn, asks no model and marks nothing
read, so a decision is on his screen whether or not any AI answers."""
import collections, contextvars, json, re, threading, weakref
from datetime import datetime

from loguru import logger

from . import card, chatlog, general, origin, taskstate, verdicts
from .store import INTERNAL_TASK_BASE, TQ_REF, task_ref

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
    _KEPT[store] = now
    return sorted(out, key=lambda d: (d['state'] != 'pending', d['kind'] == QUESTION, d['since'] or float('inf'), d['id']))


def _counts(store) -> dict:
    "How many rows his inbox holds, a section at a time, off the rail this process already knows (railwalk._known)."
    from . import lanes, railwalk
    n = collections.Counter(lanes.level_of(r) for r in railwalk._known(store))
    return {s['key']: {'word': s['word'], 'n': n[s['key']]} for s in lanes.SECTIONS if n[s['key']]}


def snapshot(store) -> dict:
    "What waits on him, his conversation here, and - for the one line over it - who is at work and how much is left in his inbox."
    from .readonce import once
    with once():
        # ...the open tasks alone, however many he ever closed
        ids = [r['TaskId'] for r in store._rows("SELECT TaskId FROM task WHERE Status IN ('open','in_progress','waiting')")]
        tasks = {t['TaskId']: t for t in store.list_tasks(ids=ids)}
        status = taskstate.statuses(store, list(tasks.values()))
        waits = decisions(store, tasks, status); on = {d['tid'] for d in waits}
        return {'decisions': waits, 'working': [{'tid': i, 'ref': task_ref(i), 'title': tasks[i].get('Title') or ''} for i, st in sorted(status.items())
                                                if (st or {}).get('working') and i not in on and tasks[i].get('SourceRef') != general.DOCK_TAG],
                'inbox': _counts(store), 'talk': talk(store), 'busy': bool(_BUSY.get(store))}


# WHAT HE SAYS HERE. One turn, read by the Assistant his phone has (concierge.say) in a conversation and a place of its own (railwalk.seat): what is said
# to a phone is not drawn here, nor this there. Words for an agent are HIS LINE AS HE TYPED IT, to ONE task, by the road that task's own box takes
# (general.to_agent) - passed on, they open no closed task and settle nothing that waits there. The Assistant only says which task; code sends it only
# where his own line names that task too, for what it read may be a stranger's mail, and else asks him which. A line, and what was passed on, are rows
# of `operation` under the page's own name for them: each goes once, and what became of it is read from its task (_receipt), never kept here
SEAT, LINE, PASSED = 'metachat', 'metachat.line', 'metachat.passed'
_BUSY, _TURN = weakref.WeakKeyDictionary(), threading.Lock()


def _dock(store) -> int:
    from . import railwalk
    with railwalk.seated(SEAT): return general.dock_task(store)[0]['TaskId']
def _keep(store, oid, target, tid, params, status='done'):
    dock = _dock(store)
    after = (store._one('SELECT MAX(CommentId) AS m FROM comment WHERE TaskId=?', (dock,)) or {}).get('m') or 0
    store.add_operation({'OpId': oid, 'Kind': 'agent.line', 'TargetKind': target, 'TargetId': tid, 'ParamsJson': json.dumps({**params, 'after': after}), 'Actor': 'owner', 'Version': 1, 'Status': status})
def _params(op) -> dict: return json.loads(op['ParamsJson'] or '{}')


def turn(store, lid: str, text: str, files=(), to: int = None, target: str = None, llm=None) -> dict:
    """His line, under the page's name for it (`lid`): the same name again does nothing. `to`: the task he addressed the box to, read by no model -
    `target` the one question it answers. -> {'open': the page the Assistant brought up for him, 'show': the task of the item it did}, if any."""
    from . import concierge, railwalk
    lid, text, files = str(lid or ''), str(text or '').strip(), list(files or ())
    if not re.fullmatch(r'[\w-]{1,60}', lid): raise ValueError('that line has no name')
    if not text and not files: raise ValueError('empty message')
    if to: tell(store, lid, int(to), text, files, target); return {}
    with store.one_write():
        if store.get_operation(lid): return {}
        _keep(store, lid, LINE, _dock(store), {'text': text})
    _BUSY[store] = _BUSY.get(store, 0) + 1
    try:
        with _TURN, railwalk.seated(SEAT):
            store._poke('task-changed', task_id=_dock(store))
            _LINE.set(lid); out = concierge.say(store, text or 'What is this?', llm=llm, images=files or None)
    finally:
        _BUSY[store] -= 1; store._poke('task-changed', task_id=_dock(store))
    return {k: v for k, v in (('open', out.get('open')), ('show', (out.get('item') or {}).get('tid'))) if v}
_LINE = contextvars.ContextVar('metachat_line', default='')


def passed(store, tid: int, words: str, files=()) -> dict:
    "The Assistant read his line as words for the agent on task `tid`: sent where the line itself names that task, else his to say which."
    among = answers_to(store, words)
    oid = f"{_LINE.get() or general.new_line_id()}.1"
    if among == [int(tid)]: tell(store, oid, int(tid), words, files, said=True)
    else: _keep(store, oid, PASSED, None, {'words': words, 'files': list(files), 'among': list(dict.fromkeys([int(tid), *among]))[:5]}, 'proposed')
    return {'say': '', 'options': [], 'chips': [], 'decision': None}


def _words(s) -> set: return set(re.findall(r'\w+', str(s or '').lower()))
def answers_to(store, line: str) -> list:
    "The open tasks his line names: by ref, else those whose title - or the agent on them - shares the most words with it. A tie is no answer, and he is asked."
    from . import terminal
    ts = store._rows(f"SELECT TaskId, Title FROM task WHERE Status IN ('open','in_progress','waiting') AND TaskId<{INTERNAL_TASK_BASE} ORDER BY TaskId DESC")
    if refs := {int(n) for n in TQ_REF.findall(line)}: return [t['TaskId'] for t in ts if t['TaskId'] in refs]
    on = {o['taskId']: f"{o.get('agent') or ''} {o.get('label') or ''}" for o in terminal.live_sessions(details=False)}
    said = _words(line); hits = {t['TaskId']: len(said & _words(f"{t['Title']} {on.get(t['TaskId'], '')}")) for t in ts}
    top = max(hits.values(), default=0)
    return [i for i, n in hits.items() if n == top] if top else []


def tell(store, oid: str, tid: int, words: str, files=(), target: str = None, said: bool = False) -> None:
    "His words to task `tid`'s agent, once, and the record that they went in the one write; refused, the words stay in his box - or, `said` here already, that is kept with why."
    from . import concierge, say
    p = {'words': words, 'files': list(files), 'line': f'{oid}.t', 'target': target}
    try:
        with store.one_write():
            if store.get_operation(oid): return
            if not said: concierge.record(store, _dock(store), 'user', words, files=files)
            _keep(store, oid, PASSED, tid, p)
            general.to_agent(store, tid, words, 'owner', frm='owner', files=files or None, line_id=p['line'], wait=False, **({'target': target} if target else {'forward': True}))
    except Exception as e:
        if not said: raise
        if not isinstance(e, general.Stale): logger.warning(f'metachat: a line for task {tid} was not sent - {e}')
        _keep(store, oid, PASSED, tid, {**p, 'why': say.plain(e) or 'It was not sent.'}, 'failed')
    store._poke('task-changed', task_id=_dock(store))


def pick(store, oid: str, tid: int = None) -> bool:
    "His pick of whom a line is for, or none (`tid` None): once - False where it no longer waits for one."
    op = store.get_operation(oid)
    if not op or op['TargetKind'] != PASSED or op['Status'] != 'proposed' or tid and int(tid) not in _params(op)['among']: return False
    if not store.claim_operation(oid, op['Version']): return False
    if tid: tell(store, f'{oid}.p', int(tid), _params(op)['words'], _params(op)['files'], said=True)
    else: store._poke('task-changed', task_id=_dock(store))
    return True


def _receipt(store, op) -> dict:
    """What became of words he passed on, from their task's own record of that line. `state`: pick (`among`) | has | waiting (kept for its agent) | trust | failed (`why`) |
    unsure (typed to a terminal that never said) | stopped (the turn they began failed)."""
    p, tid = _params(op), op['TargetId']
    name = lambda i: {'tid': i, 'ref': task_ref(i), 'title': (store.get_task(i) or {}).get('Title') or ''}
    out = {'id': op['OpId'], 'words': p['words'], **(name(tid) if tid else {})}
    if op['Status'] == 'proposed': return {**out, 'state': 'pick', 'among': [name(i) for i in p['among']]}
    if op['Status'] == 'failed': return {**out, 'state': 'failed', 'why': p['why']}
    r = chatlog.get(store, tid, p['line']) or {}
    if r.get('err'): return {**out, 'state': 'unsure' if r.get('over') else 'failed', 'why': r['err']}
    if not r: return {**out, 'state': 'trust' if origin.keeps_him(store, tid) else 'waiting'}
    ran = store._one("SELECT State FROM chatlog WHERE TaskId=? AND Kind='turn' AND Parent IS NULL AND Id>(SELECT Id FROM chatlog WHERE TaskId=? AND Key=?) ORDER BY Id LIMIT 1", (tid, tid, p['line']))
    return {**out, 'state': 'stopped' if ran and ran['State'] == 'failed' else 'has'}


SHOWN = 60
def talk(store) -> list:
    "His conversation here, oldest first: his lines, the Assistant's words, and each receipt under the line it is for."
    from . import concierge
    dock = _dock(store); said = concierge.history(store, dock)[-SHOWN:]
    ops = store._rows("SELECT * FROM operation WHERE TargetKind=? AND Status<>'running' ORDER BY rowid DESC LIMIT ?", (PASSED, SHOWN))
    rows = [((c['id'], 0, 0), {'id': f"c{c['id']}", 'role': c['role'], 'text': c['text'], 'at': c['at'], **({'files': c['files']} if c.get('files') else {})}) for c in said if c['text'].strip() or c.get('files')]
    first = said[0]['id'] if said else 0
    rows += [((_params(op)['after'], 1, -n), {'role': 'receipt', 'at': op['CreatedAt'], **_receipt(store, op)}) for n, op in enumerate(ops) if _params(op)['after'] >= first]
    return [r for _, r in sorted(rows, key=lambda x: x[0])]
