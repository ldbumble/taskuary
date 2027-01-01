"""HIS READS ANSWER AT ONCE ON A HOME HIS SIZE (2026-12-03: a dashboard sat ~3 s on "Reading its rows…" and Next took ~5 s to light again -
"We never had that before"). A plain route's dict was encoded by FastAPI ON THE EVENT LOOP (jsonable_encoder, ~10x json.dumps): a dashboard's
1.3 MB of rows, a task's read, the Assistant's history - every other request, a press among them, waited behind each. And a task's read named
each card's recipient by reading everyone he ever mailed again, once a card (calwrite.name_of): a task with a dozen cards took 0.3 s, read
every 3 s while it is open. Here: a home of his size - hundreds of tasks, eighteen thousand mails from fifteen hundred senders, nearly all read, a task with a
dozen cards, a dashboard of eight thousand stored rows. COUNTED, NEVER TIMED (the owner, 2026-12-11: "Test the code not the speed"): each warm
read's statements on every connection, and the address book never read again behind a read. Invented people only."""
import json, threading
from datetime import datetime, timedelta

import pytest
from fastapi import routing
from fastapi.testclient import TestClient

from taskuary import chatlog, dashboards, funnel, peoplesearch, server
from tests.processing.test_cold_rail_after_restart import _traced, _two_profiles, home, restarted  # noqa: F401 - the shared home

pytestmark = pytest.mark.timeout(300)

# TODAY'S WARM COUNT ON THIS HOME PLUS A MARGIN (2026-12-11: pile 13, concierge 4, problems 6, dashboard 3, the task 49, Next 250-258): a read
# per row, per mail or per card anywhere under one breaks it by hundreds or thousands
READ = {'pile': 18, 'concierge': 8, 'problems': 10, 'dashboard': 6, 'task': 65}
NEXT = 320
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
    assert chatlog.settled(30)          # ...the worker's rows for those cards are in, before their statements are counted
    for p in ('/api/funnel/pile?fyi=50', '/api/concierge', '/api/problems', f'/api/tasks/{tid}', f'/api/dashboards/{sid}'): c.get(p, headers=OWNER)
    yield s, tid, sid


def _count(s, monkeypatch, go) -> int:
    "The statements `go` runs, on every connection of the store."
    reads = _traced(s, monkeypatch)
    try: go()
    finally:
        for cx in (s.cx, s._rail_cx, *s._readers):
            if cx is not None: cx.set_trace_callback(None)
    return len(reads)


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


def test_his_reads_answer_inside_their_budget(his_size, monkeypatch):
    s, tid, sid = his_size
    known = []
    monkeypatch.setattr(peoplesearch, 'known', lambda *a, **k: known.append(1) or pytest.fail('a warm read read the address book again'))
    paths = {'pile': '/api/funnel/pile?fyi=50', 'concierge': '/api/concierge', 'problems': '/api/problems', 'dashboard': f'/api/dashboards/{sid}',
             'task': f'/api/tasks/{tid}'}
    ran = {k: max(_count(s, monkeypatch, lambda: c.get(p, headers=OWNER).raise_for_status()) for _ in range(3)) for k, p in paths.items()}
    over = {k: n for k, n in ran.items() if n >= READ[k]}
    assert not over, f'statements over the bound {READ}: {over}'
    assert not known, 'the task\'s dozen cards named their people off the address book it kept'


def test_a_dashboard_opens_from_its_stored_rows(his_size, monkeypatch):
    "Opening a dashboard draws the last run's rows as kept: nothing is read again from its sources."
    s, tid, sid = his_size
    monkeypatch.setattr(dashboards, 'collect', lambda *a, **k: pytest.fail('a dashboard opened read its sources again'))
    got = c.get(f'/api/dashboards/{sid}', headers=OWNER).json()
    assert sum(len(x['rows']) for x in got['data']['sources'].values()) >= 7_000


def test_next_and_all_read_answer_inside_their_budget(his_size, monkeypatch):
    """Next and All read answer once their own write is done - the rail behind them is read by the page afterwards (light): no Next builds
    the rail, and none runs more than its bound of statements."""
    s, tid, sid = his_size
    builds, real = [], funnel.build
    monkeypatch.setattr(funnel, 'build', lambda *a, **k: (builds.append(threading.current_thread().name), real(*a, **k))[1])
    first = c.post('/api/walk/start', headers=OWNER, json={'light': True, 'fyi': 50}).json()
    at, ran = (first.get('item') or {}).get('key'), []
    for _ in range(4):
        c.get('/api/funnel/pile?fyi=50', headers=OWNER)                          # ...the page reads the rail behind each move
        built, got = len(builds), {}
        ran.append(_count(s, monkeypatch, lambda: got.update(c.post('/api/walk/next', headers=OWNER, json={
            'light': True, 'fyi': 50, 'from_key': at, 'read': [at] if at else []}).json())))
        assert len(builds) == built, 'Next built the rail inside the press'
        at = (got.get('item') or {}).get('key')
        if not at: break
    assert ran and max(ran) < NEXT, f'Next ran {ran} statements'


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


def test_next_and_back_answer_the_move_alone_while_an_agent_writes(his_size, monkeypatch):
    """NEXT AND BACK ARE INSTANT (the owner, 2026-12-14: "next is still not instant why?" - "and back"; his log: Next 0.3-3.2 s while agents
    worked, never a lock waited on). Each press made the order key of every row on the rail again, twice, to find the rows above and below;
    read the whole open of the task it put up - its turns' files resolved on disk one by one - though the page held that read already; and
    wrote its line on that task with a wake-up that had the view just drawn read its chat again. Here an agent writes all the while, and each
    press is counted: keys made, files resolved, statements, and the chat wake-ups it caused. Invented people only."""
    from taskuary import outputs, railwalk, store as store_mod
    s, tid, sid = his_size
    c.get('/api/funnel/pile?fyi=50', headers=OWNER)
    line = railwalk.line(railwalk._known(s))
    # ...the tasks the walk comes to, each with what an agent wrote over three turns, every file written again each turn
    for row in [r for r in line if r.get('tid')][:8]:
        t, base = int(row['tid']), outputs.folder(int(row['tid']))
        base.mkdir(parents=True, exist_ok=True)
        for turn in range(3):
            cid = s.add_comment(t, 'agent', 'assistant_agent', f'turn {turn} done')
            for f in range(3): (base / f'notes{f}.md').write_text(f'turn {turn} of file {f}\n' * 20, encoding='utf-8')
            outputs.keep_turn(s, t, cid, 0)
    stop, agent = threading.Event(), {}
    def works():                                   # ...an agent at work on its own task: a step and a line every few milliseconds
        agent['me'] = threading.current_thread(); k = 0
        while not stop.wait(0.005):
            k += 1
            with s.one_write():
                s.add_worker_event({'TaskId': tid, 'Sid': 'letters', 'Kind': 'tool', 'Text': f'step {k}'})
                s.add_comment(tid, 'agent', 'agent', f'still on the letters, step {k}')
    keys, resolved, tails, real_key, real_resolve, real_poke = [], [], [], funnel.order_key, outputs.resolve, s._poke
    monkeypatch.setattr(funnel, 'order_key', lambda item: keys.append(1) or real_key(item))
    monkeypatch.setattr(outputs, 'resolve', lambda *a, **k: resolved.append(a) or real_resolve(*a, **k))
    monkeypatch.setattr(s, '_poke', lambda *kinds, **p: (tails.append(p.get('task_id')) if 'run-tail' in kinds else None, real_poke(*kinds, **p))[1])
    first = c.post('/api/walk/start', headers=OWNER, json={'light': True, 'fyi': 50}).json()
    at, ran = (first.get('item') or {}).get('key'), []
    th = threading.Thread(target=works, daemon=True); th.start()
    try:
        for how in ('next', 'next', 'back', 'next', 'back', 'back'):
            del keys[:], resolved[:], tails[:]
            reads, mine = [], lambda q: None if threading.current_thread() is agent.get('me') else reads.append(q)
            for cx in (s.cx, s._rail_cx, *s._readers):
                if cx is not None: cx.set_trace_callback(mine)
            got = c.post(f'/api/walk/{how}', headers=OWNER, json={'light': True, 'fyi': 50, 'from_key': at}).json()
            for cx in (s.cx, s._rail_cx, *s._readers):
                if cx is not None: cx.set_trace_callback(None)
            put = int(t) if str(t := (got.get('item') or {}).get('tid') or '').isdigit() else None
            ran.append((how, len(keys), len(resolved), put in tails, 'open' in got or got.get('unread') == put, len(reads)))
            at = (got.get('item') or {}).get('key') or at
    finally:
        stop.set(); th.join()
    rows = len(railwalk.line(railwalk._known(s)))
    # ...a key a row at most where the press's own read took rows off the line (its line sorted once), never the rail's keys again to look
    # above and below it; nothing on disk; no wake-up of the chat of the task it put up; its open kept or named, never built; and the statements in bound
    assert all(n <= rows + 20 for _, n, *_ in ran), f'order keys made per press over a line of {rows}: {ran}'
    assert not any(w for *_, w, _, _ in ran), f'a press woke the chat of the task it put up: {ran}'
    assert all(o for _, _, _, _, o, _ in ran), f'every press carried the task\'s open, or named it to be read: {ran}'
    assert all(n < NEXT for *_, n in ran), f'statements per press over {NEXT}: {ran}'
    assert [h for h, *_ in ran].count('back') == 3
