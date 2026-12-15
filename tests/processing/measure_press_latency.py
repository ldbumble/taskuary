"""EVERY PRESS, TIMED UNDER LOAD - A MEASURE, NEVER A TEST (the owner, 2026-12-14: "i need next/back and all buttons instant.." - his log:
Next and Back 0.3-3.5 s while agents worked, 0.1-0.5 s idle). The gate is counted (test_presses_under_a_busy_agent.py); this is the stopwatch
behind docs/plans/button-latency.md, run by hand:

    python -m pytest tests/processing/measure_press_latency.py -s -q -p no:cacheprovider

On the cold rail's home (600 tasks, 3,000 FYI, two profiles) each press runs through the real routes twice: the home quiet, then with an agent
at work (a step and a line every 5 ms, each its own transaction, as a live worker writes) and an open page reading what it is woken to. Per
press: wall ms (median / worst of its runs), ms waited on the store's lock, statements on every connection but the agent's. Invented people."""
import itertools, json, os, re, statistics, sys, threading, time
from unittest import mock

import pytest
from fastapi.testclient import TestClient

from taskuary import cardqueue, funnel, general, outbound, proposals, server, store as store_mod
from tests.processing.test_cold_rail_after_restart import _two_profiles, home, restarted  # noqa: F401 - the shared home

pytestmark = pytest.mark.timeout(1800)
# ...the rail read as the app reads it: the suite's own wrapper waits for the membership worker before every build (conftest
# every_rail_is_a_started_home), a wait the app never makes - under an agent it put 1.5 s on presses that wait for nothing
UNSTARTED_HOME = True
OWNER = {'X-Taskuary-Token': 'pytest-owner-token'}
c = TestClient(server.app)
RUNS = 5


def _task(s, title):
    tid = s.create_task({'Title': title, 'Kind': 'general', 'Status': 'open', 'Source': 'email', 'OriginBase': 'owner'}, 'owner')
    for j in range(30):
        s.add_message({'TaskId': tid, 'Channel': 'email', 'ExternalId': f'{title}-{j}', 'ConversationId': title, 'Subject': title,
                       'FromName': 'Erin Blake', 'FromEmail': 'erin@northwind.example', 'SourceName': 'alex@northwind.example',
                       'BodyText': f'line {j} on {title} ' * 10, 'Status': 'routed', 'Direction': 'in', 'SentAt': f'2026-11-2{j % 7} 09:00:00'})
    return tid


def _card(s, tid, kind):
    deliver = json.dumps({'channel': 'email', 'to': ['erin@northwind.example'], 'subject': 'October close'})
    return {'send': lambda: s.add_review({'TaskId': tid, 'Kind': 'slot', 'Status': 'pending', 'DraftText': 'Hi Erin - done. Alex',
                                          'Reason': 'assistant wrote this email', 'Deliver': deliver}),
            'approve': lambda: s.add_review({'TaskId': tid, 'Kind': 'action', 'Status': 'pending', 'Origin': 'agent', 'Reason': 'a split',
                                             'DraftText': json.dumps({'action': 'break_out', 'title': 'Split the close'})}),
            'dismiss': lambda: s.add_review({'TaskId': tid, 'Kind': 'draft', 'Status': 'pending', 'DraftText': 'A draft', 'Reason': 'drafted'})}[kind]()


@pytest.fixture
def desk(restarted, monkeypatch):
    s, tids = restarted
    _two_profiles(s)
    monkeypatch.setattr(funnel, 'PILE_EVERY', 3600); monkeypatch.setattr(cardqueue, 'FRESH', 3600.0)
    monkeypatch.setattr(outbound, 'send_out', lambda *a, **k: {'channel': 'email', 'to': k.get('to') or []})
    monkeypatch.setattr(outbound, 'send_block', lambda *a, **k: '')
    monkeypatch.setattr(proposals, '_run', lambda *a, **k: {'done': True})
    monkeypatch.setattr(general, 'say_line', lambda *a, **k: None)
    started = mock.MagicMock(); started.return_value.send_prompt.return_value = 'On it.'
    monkeypatch.setattr(general, 'start_session', started)
    # ...membership kept current as the app keeps it: its own worker, woken by a read that waits on it (processing_all.wait_settled)
    from taskuary import processing_all
    worker = processing_all.MembershipWorker(s); worker.start()
    s._rail_build_lock = _Metered(s._rail_build_lock)
    _traced_always(s, monkeypatch)
    server._pile_payload(force=True, fyi=50)
    yield s, tids
    worker.close()


class _Metered:
    "A lock that adds what this thread waited for it to `waits` - the rail's own build lock, which store.lock_wait_meter does not see."
    def __init__(self, lock): self.l, self.waits = lock, threading.local()
    def acquire(self, blocking=True, timeout=-1):
        if self.l.acquire(False): return True
        if not blocking: return False
        t0 = time.perf_counter(); got = self.l.acquire(True, timeout)
        self.waits.ms = getattr(self.waits, 'ms', 0.0) + (time.perf_counter() - t0) * 1000; return got
    def release(self): self.l.release()
    def locked(self): return self.l.locked()
    def __enter__(self): return self.acquire()
    def __exit__(self, *a): self.release()


class Load:
    """An agent at work on its own task, and his page open on another: the agent writes a step and a line every 5 ms, each its own transaction;
    the page reads the rail and the chat it shows whenever something was written, as the browser does on a wake-up."""
    def __init__(self, s, agent_tid, page_tid):
        self.s, self.tid, self.page, self.stop, self.me = s, agent_tid, page_tid, threading.Event(), set()
    def agent(self):
        self.me.add(threading.get_ident()); k = 0
        while not self.stop.wait(0.005):
            k += 1
            with self.s.one_write():
                self.s.add_worker_event({'TaskId': self.tid, 'Sid': 'busy', 'Kind': 'tool', 'Text': f'step {k}'})
                self.s.add_comment(self.tid, 'agent', 'agent', f'still at it, step {k}')
    def reader(self):
        self.me.add(threading.get_ident())
        while not self.stop.wait(0.15):
            c.get('/api/funnel/pile', params={'fyi': 50}); c.get(f'/api/tasks/{self.page}/conversation'); c.get(f'/api/tasks/{self.tid}/conversation')
    def __enter__(self):
        self.th = [threading.Thread(target=f, daemon=True) for f in (self.agent, self.reader)]
        for t in self.th: t.start()
        time.sleep(0.3); return self
    def __exit__(self, *a):
        self.stop.set()
        for t in self.th: t.join()


# EVERY STATEMENT, COUNTED BY ONE TRACE SET ONCE: a trace put on or taken off a connection another thread is mid-statement on waits for that
# connection's mutex holding the GIL, while that thread's trace waits for the GIL - the run hung (as test_presses_count_statements says of
# its own). So the trace goes on every connection as the home opens, and a flag says whose statements are counted
_TRACE = {'on': False, 'reads': [], 'skip': set()}
def _trace(q):
    if _TRACE['on'] and threading.get_ident() not in _TRACE['skip']: _TRACE['reads'].append(q)


def _traced_always(s, monkeypatch):
    import sqlite3
    for cx in (s.cx, s._rail_cx, *s._readers):
        if cx is not None: cx.set_trace_callback(_trace)
    connect = sqlite3.connect
    def counted(*a, **k):
        cx = connect(*a, **k); cx.set_trace_callback(_trace); return cx
    monkeypatch.setattr(sqlite3, 'connect', counted)


def _timed(s, load, press):
    _TRACE.update(on=True, reads=[], skip=set(load.me) if load else set())
    t0 = time.perf_counter()
    rail = s._rail_build_lock; rail.waits.ms = 0.0
    with store_mod.lock_wait_meter() as waited:
        r = press()
    took = time.perf_counter() - t0
    waited[0] += rail.waits.ms / 1000
    _TRACE['on'] = False
    if hasattr(r, 'status_code') and r.status_code >= 400: print('  !', r.status_code, r.text[:200])
    return took * 1000, waited[0] * 1000, len(_TRACE['reads'])


def _presses(s, tids):
    "Each press: a name, and a function making one fresh press (its own card or task where a press is used up)."
    own = _task(s, 'October close')
    walk = {'at': None}
    fyis = [r['MessageId'] for r in s._rows("SELECT MessageId FROM message WHERE TaskId IS NULL AND Status='filed' ORDER BY MessageId DESC LIMIT 120")]
    opened = [t for t in tids if s.get_task(t)['Status'] == 'open']
    def walk_move(how):
        def go():
            if walk['at'] is None: walk['at'] = (c.post('/api/walk/start', headers=OWNER, json={'light': True, 'fyi': 50}).json().get('item') or {}).get('key')
            r = c.post(f'/api/walk/{how}', headers=OWNER, json={'light': True, 'fyi': 50, 'from_key': walk['at']})
            walk['at'] = (r.json().get('item') or {}).get('key') or walk['at']; return r
        return go
    def decide(kind, verb, text=None):
        def go():
            rid = _card(s, own, kind)
            return c.post(f'/api/reviews/{rid}/decide', headers=OWNER, json={'verb': verb, **({'final_text': text} if text else {})})
        return go
    pop = lambda xs: xs.pop()
    flip = itertools.cycle([True, False])
    def op(kind, target, params):
        o = c.post('/api/operations', headers=OWNER, json={'kind': kind, 'target': target, 'params': params}).json()
        return c.post(f"/api/operations/{o['id']}/execute", headers=OWNER, json={'version': o['version']})
    op('task.checklist', own, {'items': ['Send Erin the totals']})
    mine = [_task(s, f'Ledger export {k}') for k in range(2 * RUNS + 2)]          # ...a step to tick, made as his Add a step makes it
    def chip(mid):
        p = c.post('/api/concierge/propose', headers=OWNER, json={'verb': 'not_ours', 'key': f'msg:{mid}', 'table': True, 'press': True}).json()
        return c.post(f"/api/operations/{p['id']}/execute", headers=OWNER, json={'version': p['version']}) if p.get('id') else type('R', (), {'status_code': 200})()
    rule = s.save_policy({'Name': 'Payworth receipts', 'Kind': 'keyword', 'Pattern': 'payworth receipt', 'Action': 'ignore', 'Reason': 'noise', 'Active': 1}, 'owner')
    return {
        'rail read (GET pile)': lambda: c.get('/api/funnel/pile', params={'fyi': 50}),
        'open task (GET task)': lambda: c.get(f'/api/tasks/{own}'),
        'open chat (GET conversation)': lambda: c.get(f'/api/tasks/{own}/conversation'),
        'Next': walk_move('next'),
        'Back': walk_move('back'),
        'row click (walk/open)': lambda: c.post('/api/walk/open', headers=OWNER, json={'key': f'msg:{fyis[3]}', 'fyi': 50, 'light': True}),
        'All read (funnel/settle)': lambda: c.post('/api/funnel/settle', headers=OWNER, json={'key': f'msg:{pop(fyis)}', 'verb': 'done', 'pressed': 'All read', 'fyi': 50}),
        'Mark done (walk/leave)': lambda: c.post('/api/walk/leave', headers=OWNER, json={'key': f'task:{opened.pop()}', 'how': 'done', 'fyi': 50, 'light': True}),
        'Send (slot card)': decide('send', 'approve', 'Hi Erin - done. Alex'),
        'Approve (action card)': decide('approve', 'approve'),
        'Dismiss (draft card)': decide('dismiss', 'reject'),
        'chat send (his line)': lambda: c.post(f'/api/tasks/{own}/assistant/messages', headers=OWNER, json={'text': 'And the sheet, please'}),
        'Reply on FYI': lambda: c.post(f'/api/messages/{pop(fyis)}/reply', headers=OWNER, json={}),
        'search': lambda: c.get('/api/search', params={'q': 'October close'}),
        'Trust': lambda: c.post(f'/api/tasks/{opened.pop()}/trust', headers=OWNER),
        # ...on a task of his own: a stranger's is refused before anything starts, which is no measure of the press
        'Send to agent (dispatch)': lambda: c.post(f'/api/tasks/{mine.pop()}/dispatch', headers=OWNER, json={}),
        'Stop agent': lambda: c.post(f'/api/tasks/{own}/agent/stop', headers=OWNER),
        'Remind me': lambda: c.post(f'/api/tasks/{opened.pop()}/remind', headers=OWNER, json={'until': '2027-01-04'}),
        'New task': lambda: c.post('/api/tasks', headers=OWNER, json={'Title': 'Call Gail about Trainly seats'}),
        'Settings toggle': lambda: c.patch('/api/settings', headers=OWNER, json={'name': 'calendar_enabled', 'value': '0'}),
        # ...and the rest of what he presses on a task and around it (docs/plans/button-latency.md's inventory)
        'Not ours chip (propose + execute)': lambda: chip(pop(fyis)),
        'Proposal Cancel': lambda: c.delete(f"/api/operations/{c.post('/api/operations', headers=OWNER, json={'kind': 'task.update', 'target': own, 'params': {'priority': 'urgent'}}).json()['id']}", headers=OWNER),
        'Priority (op task.update)': lambda: op('task.update', own, {'priority': ('urgent', 'regular')[len(fyis) % 2]}),
        'Reopen (op task.reopen)': lambda: (op('task.complete', opened[-1], {}), op('task.reopen', opened[-1], {}))[1],
        'Step tick (op task.check)': lambda: op('task.check', own, {'item': '1', 'done': next(flip)}),
        'Difficulty pick (judged)': lambda: c.post(f'/api/tasks/{own}/judged', headers=OWNER, json={'difficulty': 'hard'}),
        'Note to a waiting agent': lambda: c.post(f'/api/tasks/{own}/waitroom', headers=OWNER, json={'text': 'and copy Gail'}),
        'Workstream pick': lambda: c.put(f'/api/tasks/{own}/workstream', headers=OWNER, json={'workstream': ''}),
        'Rule switch (policies)': lambda: c.post('/api/policies', headers=OWNER, json={'PolicyId': rule, 'Active': bool(len(fyis) % 2)}),
        'AI route switch': lambda: c.post('/api/ai/route_rules', headers=OWNER, json={'mode': ('auto', 'fixed')[len(fyis) % 2]}),
    }


def test_measure_every_press(desk):
    s, tids = desk
    if os.environ.get('SWITCH'): sys.setswitchinterval(float(os.environ['SWITCH']))
    only = os.environ.get('ONLY')
    presses = _presses(s, tids)
    agent_tid, page_tid = [t for t in tids if s.get_task(t)['Status'] == 'open'][-2:]
    rows = {}
    for phase in ('idle', 'load'):
        ctx = Load(s, agent_tid, page_tid) if phase == 'load' else None
        if ctx: ctx.__enter__()
        try:
            for name, press in presses.items():
                if only and not re.search(only, name): continue
                runs = [_timed(s, ctx, press) for _ in range(RUNS)]
                rows.setdefault(name, {})[phase] = (statistics.median(r[0] for r in runs), max(r[0] for r in runs),
                                                    max(r[1] for r in runs), max(r[2] for r in runs))
        finally:
            if ctx: ctx.__exit__()
    print('\n| press | idle ms (median/worst) | load ms (median/worst) | lock wait ms, store + rail build (load, worst) | statements idle / load (worst) |')
    print('|---|---|---|---|---|')
    for name, r in rows.items():
        if 'load' not in r: continue
        i, l = r['idle'], r['load']
        print(f'| {name} | {i[0]:.0f} / {i[1]:.0f} | {l[0]:.0f} / {l[1]:.0f} | {l[2]:.0f} | {i[3]} / {l[3]} |')
