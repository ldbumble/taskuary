"""METACHAT'S ONE READ: every agent at a glance and every decision that waits on the owner, across all tasks (docs/design/metachat-stage-1.md).

A view of what the rest of the app already decided, and it decides nothing itself: what an agent is doing is taskstate's and funnel's word, what
waits is the card in front of each task (card.front - one a task, locked rule 8), the counts are the rail's own rows (lanes.level_of). It starts no
turn, asks no model, writes nothing and marks nothing read - so a decision is on his screen whether or not any AI answers."""
from datetime import datetime

from . import card, funnel, lanes, taskstate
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


def decisions(store, tasks: dict, status: dict) -> list:
    """What waits for his press, one card a task, approvals first and then questions, each oldest first and by its id where two are as old. `id` is
    the card's own name for life (card.waiting): Show opens that card, never whatever stands first by then."""
    owed = {r['TaskId'] for r in store._rows("SELECT DISTINCT TaskId FROM review WHERE Status IN ('pending','held') OR ActRetry=1")}
    out = []
    for tid, t in tasks.items():
        if not (tid in owed or (status.get(tid) or {}).get('on_you')): continue
        c = card.front(store, tid)
        if not c or c['state'] == 'handed': continue                   # ...his press gave it to the agent: the agent's now
        ask = c['kind'] == card.ANSWER or card.asked(c.get('row'))
        out.append({'id': c['id'], 'tid': tid, 'ref': task_ref(tid), 'title': t.get('Title') or '', 'kind': QUESTION if ask else APPROVAL, 'sort': c['sort'],
                    'what': c['what'], 'rids': [r for r in c['rids'] if isinstance(r, int)], 'request': c.get('request'), 'since': _raised(store, c, t)})
    return sorted(out, key=lambda d: (d['kind'] == QUESTION, d['since'] or float('inf'), d['id']))


def agents(store, tasks: dict, status: dict, waits: list) -> list:
    "Each agent at work, then each that waits on him: its task, the one status every surface draws, and since when."
    from . import general
    on, out = {d['tid']: d for d in waits}, []
    for tid, (state, agent) in funnel.agent_states(store).items():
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
