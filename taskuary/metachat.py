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


def _counts(rows) -> dict:
    "How many rows his inbox holds, a section at a time."
    from . import lanes
    n = collections.Counter(lanes.level_of(r) for r in rows)
    return {s['key']: {'word': s['word'], 'n': n[s['key']]} for s in lanes.SECTIONS if n[s['key']]}


def snapshot(store) -> dict:
    "What waits on him, his conversation here, and - for the one line over it - who is at work, how much is left in his inbox, and how much of it is his move (lanes.census, as every surface counts it)."
    from . import funnel, lanes
    from .readonce import once
    # ...the rail as every surface reads it: the last one built, kept from before a write, said one number here and another in the answer under it
    rail = funnel.pile(store, quiet=True, wait=False).get('items') or []
    with once():
        # ...the open tasks alone, however many he ever closed
        ids = [r['TaskId'] for r in store._rows("SELECT TaskId FROM task WHERE Status IN ('open','in_progress','waiting')")]
        tasks = {t['TaskId']: t for t in store.list_tasks(ids=ids)}
        status = taskstate.statuses(store, list(tasks.values()))
        waits = decisions(store, tasks, status); on = {d['tid'] for d in waits}
        return {'decisions': waits, 'working': [{'tid': i, 'ref': task_ref(i), 'title': tasks[i].get('Title') or ''} for i, st in sorted(status.items())
                                                if (st or {}).get('working') and i not in on and tasks[i].get('SourceRef') != general.DOCK_TAG],
                'inbox': _counts(rail), 'on_you': lanes.census(rail)['on_you'], 'talk': talk(store), 'busy': bool(_BUSY.get(store))}


# WHAT HE SAYS HERE. One turn, read by the Assistant his phone has (concierge.say) in a conversation and a place of its own (railwalk.seat): what is said
# to a phone is not drawn here, nor this there. It acts by the phone's road, and nothing but reads and shows runs on his words (concierge.asks_first):
# the rest is put to him with its button (`act`). Words for an agent are HIS LINE AS HE TYPED IT, to ONE task, by the road that task's own box takes
# (general.to_agent) - passed on, they open no closed task and settle nothing that waits there. Every line, and every one passed on, is a row of
# `operation` under the page's own name for it, written before anything is asked or sent: each goes once, and is never run again by itself
SEAT, LINE, PASSED = 'metachat', 'metachat.line', 'metachat.passed'
_BUSY, _TURN, _BOOT = weakref.WeakKeyDictionary(), threading.Lock(), general.new_line_id()
_AT = contextvars.ContextVar('metachat_line', default={})       # the line being read: its `id`, and whether he said it is for the Assistant alone (`ask`)


def _dock(store) -> int:
    from . import railwalk
    with railwalk.seated(SEAT): return general.dock_task(store)[0]['TaskId']
def _moved(store): store._poke('task-changed', task_id=_dock(store))
def _params(op) -> dict: return json.loads(op['ParamsJson'] or '{}')
def _keep(store, oid, target, tid, params, status='done'):
    "The row `oid` as it is now, under the last thing said when it was first written."
    if op := store.get_operation(oid): return store.update_operation(oid, {'TargetId': tid, 'ParamsJson': json.dumps({**_params(op), **params}), 'Status': status})
    after = (store._one('SELECT MAX(CommentId) AS m FROM comment WHERE TaskId=?', (_dock(store),)) or {}).get('m') or 0
    store.add_operation({'OpId': oid, 'Kind': 'agent.line', 'TargetKind': target, 'TargetId': tid, 'ParamsJson': json.dumps({**params, 'after': after}), 'Actor': 'owner', 'Version': 1, 'Status': status})


def turn(store, lid: str, text: str, files=(), to: int = None, target: str = None, llm=None, ask: bool = False) -> dict:
    """His line, under the page's name for it (`lid`): the same name again is answered with what came of it, and does nothing. `to`: the task he addressed it
    to, in the box or in its own words (addressed), read by no model - `target` the one question it answers. `ask`: for the Assistant, and no agent is told.
    -> {'state': done | running | unfinished | failed (`why`), 'open': the page brought up for him, 'show': the task of the item it did}."""
    from . import concierge, railwalk, say
    lid, text, files = str(lid or ''), str(text or '').strip(), list(files or ())
    if not re.fullmatch(r'[\w-]{1,60}', lid): raise ValueError('that line has no name')
    if not text and not files: raise ValueError('empty message')
    if op := store.get_operation(lid): return _became(op)
    if not ask and (to := to or addressed(text)): return tell(store, lid, int(to), text, files, target)
    with store.one_write():
        if op := store.get_operation(lid): return _became(op)
        _keep(store, lid, LINE, _dock(store), {'text': text, 'files': files, 'ask': ask, 'boot': _BOOT}, 'running')
    _BUSY[store] = _BUSY.get(store, 0) + 1
    at = _AT.set({'id': lid, 'ask': ask})
    try:
        with _TURN, railwalk.seated(SEAT), concierge.delivering(concierge.META):
            _moved(store)
            out = concierge.say(store, text or 'What is this?', llm=llm, images=files or None, line=lid)
        _keep(store, lid, LINE, _dock(store), {k: v for k, v in (('open', out.get('open')), ('show', (out.get('item') or {}).get('tid'))) if v})
    except Exception as e:
        logger.warning(f'metachat: a line was not answered - {e}')
        _keep(store, lid, LINE, _dock(store), {'why': say.plain(e) or 'It was not answered.'}, 'error')
    finally:
        _AT.reset(at); _BUSY[store] -= 1; _moved(store)
    return _became(store.get_operation(lid))


def _became(op) -> dict:
    "What came of a line of his, off its own row: one a closed app left at work is `unfinished` - his to send again, for what it did by then is not known."
    p = _params(op)
    state = {'error': 'failed', 'running': 'running' if p.get('boot') == _BOOT else 'unfinished'}.get(op['Status'], 'done')
    return {'state': state, **{k: p[k] for k in ('open', 'show', 'why') if p.get(k)}}


# WHO GETS HIS LINE. By itself it goes only where HE said: to the task he addressed, the one on the table he is answering, or his pick. A task the
# model chose is put to him - what it read may be a stranger's mail
def addressed(line: str) -> int | None:
    "The task a line is addressed to by its form - `tell TQ-12 ...`, `ask TQ-12 ...`, `@TQ-12 ...`, `TQ-12: ...` - naming no other: a number inside a sentence is none."
    m = re.match(r"\s*(?:(?:(?:tell|ask)\s+|@)TQ-?0*(\d+)\b(?!['’])|TQ-?0*(\d+)\s*:)", str(line or ''), re.I)
    to = m and int(m[1] or m[2])
    return to if to and {int(n) for n in TQ_REF.findall(line)} == {to} else None
def goes_to(line: str, tid: int, table: dict | None) -> bool:
    "Does his line go to task `tid` without being asked about - addressed to it, or, naming no task, said over it as the item on the table?"
    to = addressed(line)
    return to == int(tid) if to or TQ_REF.search(str(line or '')) else (table or {}).get('tid') == int(tid)


def passed(store, tid: int, words: str, files=()) -> dict:
    "The Assistant read his line as words for the agent on task `tid`: one press under it sends it there, or to another it could be for."
    from . import concierge
    at = _AT.get()
    if at.get('ask'): raise concierge.CallMiss('He asked you and no agent: nothing was sent.')
    if (store.get_task(tid) or {}).get('Status') in (None, 'done', 'dropped'): raise concierge.CallMiss(f'{task_ref(tid)} is closed: nothing was sent.')
    named = [int(n) for n in TQ_REF.findall(words)]
    last = store._rows(f"SELECT TaskId FROM task WHERE Status IN ('open','in_progress','waiting') AND TaskId<{INTERNAL_TASK_BASE} "
                       'ORDER BY (SELECT MAX(At) FROM chatlog c WHERE c.TaskId=task.TaskId) DESC, TaskId DESC LIMIT 200')
    is_open = [t['TaskId'] for t in last]
    _keep(store, f"{at.get('id') or general.new_line_id()}.1", PASSED, None,
          {'words': words, 'files': list(files), 'among': list(dict.fromkeys([int(tid), *(n for n in named if n in is_open), *is_open]))[:5]}, 'proposed')
    return {'say': '', 'options': [], 'chips': [], 'decision': None}


def tell(store, oid: str, tid: int, words: str, files=(), target: str = None, claim: int = None) -> dict:
    """His words to task `tid`'s agent, once, and the record that they went in the one write - `claim`: the version of his pick they go on. Refused before anything
    was kept, a line from his box stays there; else its row keeps the words and why. -> as `turn`."""
    from . import concierge, say, workerstate as ws
    p = {'words': words, 'files': list(files), 'line': general.new_line_id(), 'target': target, 'why': ''}
    try:
        with store.one_write():
            if claim is not None and not store.claim_operation(oid, claim): return {}
            if claim is None:
                if op := store.get_operation(oid): return _became(op)
                concierge.record(store, _dock(store), 'user', words, files=files, line=oid)
            _keep(store, oid, PASSED, tid, p)
            out = general.to_agent(store, tid, words, 'owner', frm='owner', files=files or None, line_id=p['line'], wait=False, **({'target': target} if target else {'forward': True}))
            if target and not ws.accepted(out): raise general.Stale(out.get('why') or 'It was not taken.')
    except Exception as e:
        if claim is None and not store.get_operation(oid): raise
        if not isinstance(e, general.Stale): logger.warning(f'metachat: a line for task {tid} was not sent - {e}')
        _keep(store, oid, PASSED, tid, {**p, 'why': say.plain(e) or 'It was not sent.', 'among': _params(store.get_operation(oid)).get('among') or [tid]}, 'error')
    _moved(store)
    return _became(store.get_operation(oid))


def pick(store, oid: str, tid: int = None) -> bool:
    "His pick of whom a line is for - again where it was refused - or none (`tid` None): once, False where it no longer waits for one."
    op = store.get_operation(oid); p = _params(op) if op else {}
    if not op or op['TargetKind'] != PASSED or op['Status'] not in ('proposed', 'error') or tid and int(tid) not in p['among']: return False
    if tid: return bool(tell(store, oid, int(tid), p['words'], p['files'], p.get('target') if op['TargetId'] == int(tid) else None, claim=op['Version']))
    if not store.claim_operation(oid, op['Version']): return False
    _keep(store, oid, PASSED, None, {}, 'cancelled'); _moved(store)
    return True


def _receipt(store, op) -> dict:
    """What became of words he passed on, from their task's own record of that line. `state`: pick (`among`) | waiting (kept, no turn has it yet) | has | trust |
    failed (`why`, `among`) | unsure (typed to a terminal that never said) | stopped (the turn that took them failed)."""
    p, tid = _params(op), op['TargetId']
    name = lambda i: {'tid': i, 'ref': task_ref(i), 'title': (store.get_task(i) or {}).get('Title') or ''}
    out = {'id': op['OpId'], 'line': op['OpId'].split('.')[0], 'words': p['words'], **(name(tid) if tid else {})}
    if op['Status'] in ('proposed', 'error'):
        return {**out, 'state': 'pick' if op['Status'] == 'proposed' else 'failed', 'among': [name(i) for i in p['among']], **({'why': p['why']} if p.get('why') else {})}
    if op['Status'] == 'running': return {**out, 'state': 'unsure', 'why': 'Taskuary closed before it was known to have gone.'}
    r = chatlog.get(store, tid, p['line']) or {}
    if r.get('err'): return {**out, 'state': 'unsure' if r.get('over') else 'failed', 'why': r['err']}
    if not r: return {**out, 'state': 'trust' if origin.keeps_him(store, tid) else 'waiting'}
    # ...the turn that took it is the one whose hand-over names it (chatlog._heard): none does where it was the answer to a call held at its card
    ran = store._one("SELECT State FROM chatlog WHERE TaskId=? AND Kind='turn' AND Parent IS NULL AND (instr(Body, ?) OR Key LIKE ?) ORDER BY Id DESC LIMIT 1",
                     (tid, json.dumps(p['line']), f"t:{p['line']}:%"))
    return {**out, 'state': {'failed': 'stopped', 'starting': 'waiting'}.get((ran or {}).get('State'), 'has')}


# WHAT THE ASSISTANT PUT TO HIM, drawn from the proposal's own row: its button runs it once, and the row itself says what came of it
_ACTS = set()
def act(store, oid: str, version: int, yes: bool = True) -> dict:
    from . import concierge, operations, railwalk
    op = store.get_operation(oid)
    if not op or not any(oid == (t.get('card') or {}).get('op') for t in concierge.history(store, _dock(store))): raise general.Stale('That is not waiting here.')
    with railwalk.seated(SEAT):
        if not yes: out = operations.cancel(store, oid, 'owner')
        else:
            _ACTS.add(oid)
            try: out = concierge.run_proposal(store, {**operations.get(store, oid), 'version': int(version)})
            finally: _ACTS.discard(oid)
    _moved(store)
    if out.get('status') == 'stale': raise general.Stale(out['error'])
    return {'status': out.get('status')}
def _act(store, c: dict) -> dict:
    "`state`: proposed | running | done (`said`) | error (`why`) | cancelled | unsure (the app closed as it ran)."
    from . import concierge, operations
    op = operations.get(store, c['card']['op']) or {'status': 'cancelled'}
    label, ref = concierge.describe_op(store, op) if op.get('kind') else ('', '')
    state = 'unsure' if op['status'] == 'running' and c['card']['op'] not in _ACTS else op['status']
    said = concierge._past(store, op, ref) or (op.get('outcome') or {}).get('said') if state == 'done' and isinstance(op.get('outcome') or {}, dict) else ''
    # ...what waits on his yes is said by its button: the words stay true once it is pressed
    return {'role': 'act', 'text': c['text'].replace(concierge.WAITS, '').strip(), 'op': c['card']['op'], 'version': op.get('version'), 'label': label, 'state': state, 'said': said or '', 'why': op.get('error') or ''}


SHOWN = 60
def talk(store) -> list:
    "His conversation here, oldest first: his lines - each by its own name, and what came of one not answered - the Assistant's words, what it put to him, and each receipt under the line it is for."
    from . import concierge, railwalk
    with railwalk.seated(SEAT): dock = general.dock_of(store)
    if not dock: return []
    said = [c for c in concierge.history(store, dock['TaskId'])[-SHOWN:] if c['text'].strip() or c.get('files')]
    ops = store._rows("SELECT * FROM operation WHERE TargetKind IN (?,?) AND Status<>'cancelled' ORDER BY rowid DESC LIMIT ?", (PASSED, LINE, SHOWN))
    lines = {op['OpId']: op for op in ops if op['TargetKind'] == LINE}
    his = lambda lid: {**{k: v for k, v in _became(lines[lid]).items() if k in ('state', 'why')}, 'ask': bool(_params(lines[lid]).get('ask'))} if lid in lines else {}
    rows = [((c['id'], 0, 0), {'id': f"c{c['id']}", 'role': c['role'], 'text': c['text'], 'at': c['at'], **({'files': c['files']} if c.get('files') else {}),
                               **({'line': c['line'], **his(c['line'])} if c.get('line') else {}), **(_act(store, c) if (c.get('card') or {}).get('kind') == 'proposal' else {})}) for c in said]
    first, kept = said[0]['id'] if said else 0, {c.get('line') for c in said}
    for n, op in enumerate(ops):
        p = _params(op)
        if p['after'] < first and said and p['after']: continue
        if op['TargetKind'] == PASSED: rows.append(((p['after'], 1, -n), {'role': 'receipt', 'at': op['CreatedAt'], **_receipt(store, op)}))
        # ...a line whose turn has not written it yet is drawn off its own row
        elif op['OpId'] not in kept: rows.append(((p['after'], 1, -n), {'id': op['OpId'], 'role': 'user', 'text': p['text'], 'files': p['files'], 'at': op['CreatedAt'], 'line': op['OpId'], **his(op['OpId'])}))
    return [r for _, r in sorted(rows, key=lambda x: x[0])]
