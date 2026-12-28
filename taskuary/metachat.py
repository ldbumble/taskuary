"""METACHAT'S ONE READ: every agent at a glance and every decision that waits on the owner, across all tasks (docs/design/metachat-stage-1.md).

A view of what the rest of the app already decided, and it decides nothing itself: what an agent is doing is taskstate's and funnel's word, what
waits is the first of each task's cards that are his to move (card.his - one a task, locked rule 8), the counts are the rail's own rows (lanes.level_of). It starts no
turn, asks no model, writes nothing and marks nothing read - so a decision is on his screen whether or not any AI answers."""
import weakref
from datetime import datetime

from . import card, cardqueue, funnel, lanes, taskstate, verdicts, workerstate
from .kinds import SHOWN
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


def _decision(store, t: dict) -> dict | None:
    """What waits for him on task `t`, None for nothing. `id` is that card's own name for life (card's `key`): Show opens that card, never whatever
    stands first by then. `target` is the one question an answer is for (workerstate.target_of); `own`: its agent raised it."""
    tid = t['TaskId']
    if not (cs := card.his(store, tid)): return None
    c = next((c for c in cs if c['front']), cs[0])
    ask, rids, key, target = c['kind'] == card.ANSWER or card.asked(c.get('row')), [r for r in c['rids'] if isinstance(r, int)], c['key'], None
    if ask and rids: target = f'rv{rids[0]}'
    # ...a request's id is its question's words: asked again after its answer it is another decision
    elif c.get('request'): target = workerstate.target_of(workerstate.events(store, tid), c['request']); key = f"{key}#{target.rsplit('#', 1)[1]}"
    return {'id': f'{tid}:{key}', 'tid': tid, 'ref': task_ref(tid), 'title': t.get('Title') or '', 'kind': QUESTION if ask else APPROVAL, 'sort': c['sort'], 'key': c['key'],
            'state': c['state'], 'what': c['what'], 'rids': rids, 'request': c.get('request'), 'target': target if ask else None,
            'coding': t.get('Kind') == 'coding', 'own': bool(c.get('request') or c['kind'] == card.LAND or c.get('row') and cardqueue.own(c['row'])), 'since': _raised(store, c, t)}


# ...READ AGAIN ONLY WHERE ITS TASK MOVED: what waits on a task is read from what its chat is, so it is kept under that chat's own write mark
# (store.CHAT_INPUTS: chatlog_task.Rev, one read for every task) and the status it stands beside, which moves with its live session and with a
# trust given elsewhere. A press under way is held in no table, and a stranger's hold rests on other tasks: each read every time
_KEPT = weakref.WeakKeyDictionary()      # store -> {tid: (its mark, its decision)}
def decisions(store, tasks: dict, status: dict) -> list:
    "What waits for his press, one card a task, approvals first and then questions, each oldest first and by its id where two are as old."
    was, now, out = _KEPT.get(store) or {}, {}, []
    revs = {r['TaskId']: r['Rev'] for r in store._rows('SELECT TaskId, Rev FROM chatlog_task')}
    loose = lambda d: bool(d) and (d['sort'] == 'trust' or any(verdicts.under_way(r) for r in d['rids']))
    for tid, t in tasks.items():
        mark = revs.get(tid), {k: v for k, v in (status.get(tid) or {}).items() if k != 'rev'}
        got = was[tid][1] if tid in was and was[tid][0] == mark and not loose(was[tid][1]) else _decision(store, t)
        now[tid] = (mark, got)
        if got: out.append(got)
    _KEPT[store] = now
    return sorted(out, key=lambda d: (d['kind'] == QUESTION, d['since'] or float('inf'), d['id']))


def agents(store, tasks: dict, status: dict, waits: list) -> list:
    """Each agent at work, then each that waits on him: its task, the one status every surface draws, and since when. One that ended - a restart, idled
    out - while its own card waits is there by that card's record; a card no agent raised brings none."""
    from . import general
    on, out = {d['tid']: d for d in waits}, []
    for tid, (state, agent) in ({d['tid']: ('idle', SHOWN) for d in waits if d['own']} | funnel.agent_states(store)).items():
        if tid not in tasks: continue
        st = status.get(tid) or {}
        if not (st.get('working') or tid in on): continue
        out.append({'tid': tid, 'ref': task_ref(tid), 'title': tasks[tid].get('Title') or '', 'agent': agent, 'working': bool(st.get('working')), 'word': st.get('word') or '',
                    'hint': st.get('hint') or '', 'since': on[tid]['since'] if tid in on else _epoch(general.turn_started(store, tid))})
    return sorted(out, key=lambda a: (not a['working'], a['since'] or float('inf'), a['tid']))


def counts(items) -> dict:
    "Tasks, reports and FYIs left on the rail, by the section each row is drawn in."
    n = {'task': 0, 'reports': 0, 'fyi': 0}
    for i in items or ():
        if (lv := lanes.level_of(i)) in n and not i.get('settling'): n[lv] += 1
    return {'tasks': n['task'], 'reports': n['reports'], 'fyis': n['fyi']}


def snapshot(store) -> dict:
    from .readonce import once
    with once():
        tasks = {t['TaskId']: t for t in store.list_tasks() if t['Status'] not in ('done', 'dropped') and t.get('SourceRef') != 'assistant:dock'}
        status = taskstate.statuses(store, list(tasks.values()))
        waits = decisions(store, tasks, status)
        return {'counts': counts(funnel.pile(store, quiet=True, wait=False)['items']), 'agents': agents(store, tasks, status, waits), 'decisions': waits}
