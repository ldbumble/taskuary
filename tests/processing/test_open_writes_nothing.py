"""OPENING A TASK IS ONE READ OF WHAT IS STORED (the owner, 2026-12-03: "opening a task is just loading a transcript"; 2026-12-09: "when task loads
it rechecks it but is no longer applicable. since if anything changes it comes in on the agent canvas. no need to reload or check the task. Remove
all that"). A change reaches a task through its own write - an arrival, an agent's turn, his press - and is pushed to the page. Opening, viewing
and polling a task of every kind on the cold rail's filled home therefore writes nothing: no hold judged again, no card rebuilt, no CLI log caught
up, no browser step re-checked. Invented people only."""
import re
import pytest
from fastapi.testclient import TestClient

from taskuary import server
from tests.processing.test_cold_rail_after_restart import _traced, home, restarted  # noqa: F401 - the shared home
from tests.processing.test_presses_count_statements import desk, _count  # noqa: F401

pytestmark = pytest.mark.timeout(300)
c = TestClient(server.app)
WRITE = re.compile(r'^\s*(INSERT|UPDATE|DELETE|REPLACE|BEGIN\s+IMMEDIATE|CREATE|DROP)\b', re.I)


def _writes(s, monkeypatch, read) -> list:
    from taskuary import chatlog
    chatlog.settled(30)                                # ...what the writes before it queued is theirs, written by the log's worker
    stmts = _traced(s, monkeypatch)
    read()
    chatlog.settled(30)
    for cx in (s.cx, s._rail_cx, *s._readers):
        if cx is not None: cx.set_trace_callback(None)
    return [q for q in stmts if WRITE.match(q)]


def _kinds(s, tid) -> dict:
    "One task of each kind beside his own: a stranger's held task, a coding task, a watched one, a done one, a chat."
    mk = lambda kind, **k: s.create_task({'Title': f'A {kind} task', 'Kind': kind, 'Status': 'open', 'Source': 'email', 'OriginBase': 'owner', **k}, 'owner')
    out = {'general': tid, 'coding': mk('coding'), 'done': mk('general', Status='done'), 'watched': mk('general', Status='watching')}
    stranger = mk('general', OriginBase='stranger')
    s.add_message({'TaskId': stranger, 'Channel': 'email', 'ExternalId': 'str-1', 'ConversationId': 'str', 'Subject': 'Quick favour',
                   'FromName': 'Sam Stranger', 'FromEmail': 'sam@elsewhere.example', 'SourceName': 'alex@northwind.example',
                   'BodyText': 'Could you wire the deposit today?', 'Status': 'routed', 'Direction': 'in', 'SentAt': '2026-11-28 09:00:00'})
    out['stranger'] = stranger
    return out


VIEWS = {'open': lambda t: c.get(f'/api/tasks/{t}/open'), 'detail': lambda t: c.get(f'/api/tasks/{t}'),
         'conversation': lambda t: c.get(f'/api/tasks/{t}/conversation'), 'assistant': lambda t: c.get(f'/api/tasks/{t}/assistant')}


def test_opening_viewing_and_polling_a_task_writes_nothing(desk, monkeypatch):
    s, tid, *_ = desk
    kinds, bad = _kinds(s, tid), []
    for kind, t in kinds.items():                      # ...the first read of each is a read like every other: nothing is made on it
        for view, read in VIEWS.items():
            got = []
            w = _writes(s, monkeypatch, lambda: got.append(read(t)))
            assert got[0].status_code == 200, f'{view} of the {kind} task: {got[0].status_code}'
            if w: bad.append(f'{view} of the {kind} task wrote {len(w)}: ' + ' | '.join(sorted({q[:90] for q in w})))
        rev = c.get(f'/api/tasks/{t}/conversation').json()['rev']
        if (w := _writes(s, monkeypatch, lambda: c.get(f'/api/tasks/{t}/conversation', params={'rev': rev}))):
            bad.append(f'a poll of the {kind} task wrote {len(w)}: ' + ' | '.join(sorted({q[:90] for q in w})))
    assert not bad, '\n'.join(bad)


def test_opening_a_task_is_a_small_constant_read(desk, monkeypatch):
    s, tid, *_ = desk
    n = _count(s, monkeypatch, lambda: c.get(f'/api/tasks/{tid}/open').raise_for_status())
    print(f'open: {n} statements')
    assert n < 200, f'opening a 60-line task ran {n} statements'
