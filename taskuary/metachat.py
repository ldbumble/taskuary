"""METACHAT'S ONE READ: every agent at a glance and every decision that waits on the owner, across all tasks (docs/design/metachat-stage-1.md).

A view of what the rest of the app already decided, and it decides nothing itself: what an agent is doing is taskstate's word and
its chat's own rows, what waits is each card that is his to move (card.his). It starts no
turn, asks no model, writes nothing and marks nothing read - so a decision is on his screen whether or not any AI answers."""
import json, time, weakref
from datetime import datetime

from . import card, taskstate, turnend, verdicts
from .store import task_ref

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
    # ...what his Reply under it names (general.forwards): this review as it now reads. Trust, a landing and a step on a page take none
    reply = {'review': c['row']['ReviewId'], 'revision': verdicts.draft_revision(store, c['row'])} if c.get('row') and not ask and c['kind'] != card.ON_PAGE and c['state'] in ('pending', 'failed') else None
    return {'id': f'{tid}:{key}', 'tid': tid, 'ref': task_ref(tid), 'title': t.get('Title') or '', 'kind': QUESTION if ask else APPROVAL, 'sort': c['sort'], 'key': c['key'],
            'state': 'failed' if card.press_failed(c.get('row') or {}) else c['state'], 'what': c['what'], 'rids': rids, 'request': c.get('request'), 'target': target if ask else None, 'reply': reply,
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


# WHAT EACH AGENT DID IN THE LAST HOUR: its turns, a mark for each step where it happened, the step it is on - the chat's own rows, the steps read off the
# log's newest end in one query for every task. A busier hour than ROWS loses its oldest marks, never a turn that ended in it (idx_turn_ended)
HOUR, ROWS, MARK = 3600, 6000, 10          # ...steps closer than MARK seconds are one mark: nearer than a screen can part them
_ENDED = "CASE WHEN json_valid(Body) THEN CAST(json_extract(Body,'$.ended') AS REAL) END"
def hour(store, now: float) -> dict:
    "{tid: {'runs': [[from, to or None, state]], 'marks': [at], 'last': id of its newest step}} of every task an agent worked in the last hour."
    out, new = {}, '(SELECT MAX(Id) FROM chatlog) - ?'
    of = lambda r: out.setdefault(r['TaskId'], {'runs': [], 'marks': [], 'last': None})
    # ...each by its own index: asked for in one query and one order, SQLite read the whole log on a file it had no figures for
    turns = lambda where, v: store._rows(f"SELECT Id, TaskId, At, State, Body FROM chatlog WHERE Kind='turn' AND Parent IS NULL AND {where}", (v,))
    for r in sorted({r['Id']: r for r in [*turns(f'Id > {new}', ROWS), *turns(f'{_ENDED} >= ?', now - HOUR)]}.values(), key=lambda r: r['Id']):
        b, live = json.loads(r['Body'] or '{}'), r['State'] in turnend.LIVE
        began, ended = _epoch(b.get('began') or b.get('started') or r['At']), None if live else _epoch(b.get('ended')) or float(r['At'])
        if live or ended >= now - HOUR: of(r)['runs'].append([began, ended, r['State']])
    for r in store._rows(f"SELECT Id, TaskId, At FROM chatlog WHERE Id > {new} AND Kind='step' AND At >= ? AND json_extract(Body,'$.k')='tool' ORDER BY Id", (ROWS, now - HOUR)):
        x, at = of(r), int(r['At'] // MARK * MARK)
        x['last'] = r['Id']
        if at not in x['marks'][-1:]: x['marks'].append(at)
    return out


def agents(store, tasks: dict, status: dict, waits: list, now: float) -> list:
    """What his agents are at, a row a task: each that waits on him (`state` you), each at work, then each whose last turn ended within the hour (done, or
    stopped) - its one status, as every surface draws it, and what it did in that hour (hour). A card that waits brings its task's row, an agent on it or none."""
    from . import general, terminal
    did, out = hour(store, now), []
    on, live = {d['tid']: d for d in reversed(waits)}, {tid for tid, st in status.items() if (st or {}).get('working')}         # ...its first of them
    over = {tid: x['runs'][-1] for tid, x in did.items() if tid not in on and tid not in live and x['runs'] and x['runs'][-1][1]}
    # ...and one at a wall in its own terminal: its turn has not ended, and it is not at work
    for o in terminal.live_sessions(details=False):
        if o.get('state') == 'stalled' and (tid := o['taskId']) not in on and tid not in live: over[tid] = [None, _epoch(o['request']['at']), 'stopped']
    late = {tid: t for tid in over if tid not in tasks and (t := store.get_task(tid)) and t.get('SourceRef') != 'assistant:dock'}      # ...a task it closed
    tasks, status = {**tasks, **late}, {**status, **taskstate.statuses(store, list(late.values()))}
    ids = [did[tid]['last'] for tid in live if tid in did and did[tid]['last']]
    step = {r['TaskId']: r for r in store._rows(f"SELECT TaskId, At, Body, State FROM chatlog WHERE Id IN ({','.join('?' * len(ids))})", ids)} if ids else {}
    for tid in [*on, *(live - on.keys()), *over]:
        if tid not in tasks: continue
        st, x = status.get(tid) or {}, did.get(tid) or {'runs': [], 'marks': []}
        state = 'you' if tid in on else 'working' if tid in live else 'done' if over[tid][2] == 'done' else 'stopped'
        since = on[tid]['since'] if tid in on else _epoch(general.turn_started(store, tid)) if tid in live else over[tid][1]
        out.append({'tid': tid, 'ref': task_ref(tid), 'title': tasks[tid].get('Title') or '', 'state': state, 'word': st.get('word') or '', 'hint': st.get('hint') or '', 'since': since,
                    'runs': [r[:2] for r in x['runs']], 'marks': x['marks'], 'step': _step(step.get(tid), since) if state == 'working' else None})
    return sorted(out, key=lambda a: (rank := ('you', 'working').index(a['state']) if a['state'] in ('you', 'working') else 2, -a['since'] if rank == 2 else a['since'] or float('inf'), a['tid']))
def _step(r, since: float):
    "The call the agent is on, or made last this turn, as the chat's own rows name it - no key in it."
    from .swarmview import _shown
    if not r or r['At'] < since - 1: return None
    b = json.loads(r['Body'] or '{}')
    return {'id': str(b.get('call') or b.get('id') or ''), 'name': b.get('name') or 'tool', 'args': _shown(b.get('args') or {}), 'at': r['At'], 'status': b.get('status') or r['State'] or 'completed'}


def snapshot(store, rows=False) -> dict:
    "What waits on him and how many agents work; `rows`: each agent with its last hour too, read only while he has them open."
    from .readonce import once
    with once():
        # ...the open tasks alone, however many he ever closed: one closed in the hour is read by its own name (agents)
        ids = [r['TaskId'] for r in store._rows("SELECT TaskId FROM task WHERE Status IN ('open','in_progress','waiting')")]
        tasks = {t['TaskId']: t for t in store.list_tasks(ids=ids)}
        status = taskstate.statuses(store, list(tasks.values()))
        waits = decisions(store, tasks, status)
        on = {d['tid'] for d in waits}
        return {'working': sum(bool((st or {}).get('working')) and tid not in on for tid, st in status.items()), 'decisions': waits,
                **({'agents': agents(store, tasks, status, waits, time.time())} if rows else {})}
