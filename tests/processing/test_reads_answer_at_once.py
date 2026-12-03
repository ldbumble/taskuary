"""HIS READS ANSWER AT ONCE ON A HOME HIS SIZE (2026-12-03: a dashboard sat ~3 s on "Reading its rows…" and Next took ~5 s to light again -
"We never had that before"). A plain route's dict was encoded by FastAPI ON THE EVENT LOOP (jsonable_encoder, ~10x json.dumps): a dashboard's
1.3 MB of rows, a task's read, the Assistant's history - every other request, a press among them, waited behind each. And a task's read named
each card's recipient by reading everyone he ever mailed again, once a card (calwrite.name_of): a task with a dozen cards took 0.3 s, read
every 3 s while it is open. Here: a home of his size - hundreds of tasks, eighteen thousand mails from fifteen hundred senders, nearly all read, a task with a
dozen cards, a dashboard of eight thousand stored rows. Invented people only."""
import json, os, statistics, threading, time
from datetime import datetime, timedelta

import pytest
from fastapi import routing
from fastapi.testclient import TestClient

from taskuary import dashboards, funnel, server
from tests.processing.test_cold_rail_after_restart import _two_profiles, home, restarted  # noqa: F401 - the shared home

pytestmark = pytest.mark.timeout(300)

CI = bool(os.environ.get('CI'))
READ, PRESS = (0.6, 0.8) if CI else (0.15, 0.2)      # his budgets on a desk; a shared runner is several times slower
OWNER = {'X-Taskuary-Token': 'pytest-owner-token'}
c = TestClient(server.app)


@pytest.fixture
def his_size(restarted):
    s, tids = restarted
    _two_profiles(s)
    now = datetime.now()
    ago = lambda h: (now - timedelta(hours=h)).strftime('%Y-%m-%d %H:%M:%S')
    closed = [t['TaskId'] for t in s._rows("SELECT TaskId FROM task WHERE Status IN ('done','dropped')")]
    # ...the mail of a year: fifteen hundred senders, filed on tasks long closed - the address book a name is read from
    rows = [(closed[k % len(closed)], 'email', f'year-{k}', f'Year thread {k // 4}', f'Sender {k % 1500}', f's{k % 1500}@supplier.example',
             'an old line ' * 8, ago(24 * 30 + k % 8000), 'routed', 'in', f'year-{k // 4}', 'alex@northwind.example') for k in range(14_000)]
    with s.lock:
        s.cx.executemany('INSERT INTO message (TaskId, Channel, ExternalId, Subject, FromName, FromEmail, BodyText, SentAt, Status, Direction, '
                         'ConversationId, SourceName) VALUES (?,?,?,?,?,?,?,?,?,?,?,?)', rows)
        s.cx.commit()
    s.reconcile_processing_membership()
    # ...and read, as his is: a few dozen rows still on the rail, not the cold home's thousands of FYI
    for r in s._rows("SELECT MessageId FROM message WHERE TaskId IS NULL AND Status='filed' ORDER BY MessageId")[:-40]:
        s.set_funnel_state(f"msg:{r['MessageId']}", 'surfaced', 'owner', read=True)
    # ...a task he is on with a dozen cards, each a letter to somebody else, all but one settled
    tid = s.create_task({'Title': 'Supplier letters', 'Kind': 'general', 'Status': 'open', 'Source': 'email', 'OriginBase': 'owner'}, 'owner')
    mid = s.add_message({'TaskId': tid, 'Channel': 'email', 'ExternalId': 'letters-1', 'ConversationId': 'letters', 'Subject': 'Supplier letters',
                         'FromName': 'Erin Blake', 'FromEmail': 'erin@northwind.example', 'BodyText': 'write to them all', 'Status': 'routed',
                         'Direction': 'in', 'SentAt': ago(2)})
    for k in range(12):
        s.add_review({'TaskId': tid, 'MessageId': mid, 'Kind': 'slot', 'Status': 'pending' if k == 11 else 'sent', 'Reason': 'a letter',
                      'DraftText': f'Hello {k}', 'Deliver': json.dumps({'channel': 'email', 'to': [f's{k}@supplier.example'], 'subject': 'Prices'})})
    # ...and a dashboard whose last run kept eight thousand rows
    spec = dashboards.template('glance')['config']
    sid = s.save_source({'Channel': 'report', 'Address': spec['title'], 'Active': 1, 'ConfigJson': json.dumps(spec)}, 'owner')
    keys = [x.get('key') or f's{i}' for i, x in enumerate(spec['sources'], 1)]
    data = {'at': ago(1), 'sources': {k: {'label': k, 'failed': False, 'columns': ['task_id', 'day', 'channel', 'status', 'title'],
                                          'rows': [{'task_id': i, 'day': ago(i % 2000)[:10], 'channel': ('email', 'teams')[i % 2], 'status': 'open',
                                                    'title': f'Row {i} of {k}'} for i in range(8000 // len(keys))]} for k in keys}}
    s.save_dashboard_result(sid, json.dumps(data))
    for p in ('/api/funnel/pile?fyi=50', '/api/concierge', '/api/problems', f'/api/tasks/{tid}', f'/api/dashboards/{sid}'): c.get(p, headers=OWNER)
    yield s, tid, sid


def _took(go, n=5) -> float:
    "The middle of `n` warm reads, in seconds - one slow tick of a busy machine is not the read."
    out = []
    for _ in range(n):
        a = time.perf_counter(); go(); out.append(time.perf_counter() - a)
    return statistics.median(out)


def test_no_answer_is_encoded_on_the_event_loop(his_size):
    """What a plain route answers is made into bytes on its own worker thread (server._EncodedRoute): FastAPI's encoder over a dict runs on the
    one thread every request is let in by."""
    s, tid, sid = his_size
    loop = []
    real = routing.serialize_response
    async def watched(*a, **k):
        loop.append(threading.current_thread().name); return await real(*a, **k)
    from unittest import mock
    with mock.patch.object(routing, 'serialize_response', watched):
        for p in (f'/api/dashboards/{sid}', f'/api/tasks/{tid}', '/api/concierge', '/api/problems', '/api/funnel/pile?fyi=50'):
            assert c.get(p, headers=OWNER).status_code == 200, p
    assert not loop, f'{len(loop)} answers were encoded on the event loop'


def test_his_reads_answer_inside_their_budget(his_size):
    s, tid, sid = his_size
    took = {p: _took(lambda: c.get(p, headers=OWNER).raise_for_status())
            for p in ('/api/funnel/pile?fyi=50', '/api/concierge', '/api/problems', f'/api/dashboards/{sid}', f'/api/tasks/{tid}')}
    slow = {p: f'{t * 1000:.0f} ms' for p, t in took.items() if t > READ}
    assert not slow, f'over {READ * 1000:.0f} ms: {slow}'


def test_a_dashboard_opens_from_its_stored_rows(his_size, monkeypatch):
    "Opening a dashboard draws the last run's rows as kept: nothing is read again from its sources."
    s, tid, sid = his_size
    monkeypatch.setattr(dashboards, 'collect', lambda *a, **k: pytest.fail('a dashboard opened read its sources again'))
    got = c.get(f'/api/dashboards/{sid}', headers=OWNER).json()
    assert sum(len(x['rows']) for x in got['data']['sources'].values()) >= 7_000


def test_next_and_all_read_answer_inside_their_budget(his_size):
    """Next and All read answer once their own write is done - the rail behind them is read by the page afterwards (light)."""
    s, tid, sid = his_size
    first = c.post('/api/walk/start', headers=OWNER, json={'light': True, 'fyi': 50}).json()
    at, took = (first.get('item') or {}).get('key'), []
    for _ in range(4):
        c.get('/api/funnel/pile?fyi=50', headers=OWNER)                          # ...the page reads the rail behind each move
        a = time.perf_counter()
        out = c.post('/api/walk/next', headers=OWNER, json={'light': True, 'fyi': 50, 'from_key': at, 'read': [at] if at else []}).json()
        took.append(time.perf_counter() - a)
        at = (out.get('item') or {}).get('key')
        if not at: break
    assert took and statistics.median(took) < PRESS, f'Next took {[round(t * 1000) for t in took]} ms'


def test_next_answers_off_the_rail_it_knows_while_an_agent_writes(his_size, monkeypatch):
    """An agent at work writes every few seconds, so the rail's cache was empty at almost every press and Next built the whole rail before it
    answered (~2 s on his home). It answers off the rail it knows, as a close does; the page reads the rail behind it."""
    s, tid, sid = his_size
    first = c.post('/api/walk/start', headers=OWNER, json={'light': True, 'fyi': 50}).json()
    c.get('/api/funnel/pile?fyi=50', headers=OWNER)
    s.add_comment(tid, 'agent', 'agent', 'still working on the letters')       # ...the agent's line lands between his reads
    monkeypatch.setattr(funnel, 'build', lambda *a, **k: pytest.fail('Next built the rail inside the press'))
    at = (first.get('item') or {}).get('key')
    out = c.post('/api/walk/next', headers=OWNER, json={'light': True, 'fyi': 50, 'from_key': at, 'read': [at] if at else []})
    assert out.status_code == 200 and ((out.json().get('item') or {}).get('key') or out.json().get('ended'))
