"""MAKE IT A TASK ON AN FYI MOVES IT UNDER TASKS (the owner, 2026-12-22: "make sure the make a task actually moves it to the task rail"), through
the routes his press posts and the rail built after it - and his own Reply opens on every FYI. Invented Northwind people only."""
from unittest import mock

import pytest
from fastapi.testclient import TestClient

from taskuary import demo, funnel, server, verdicts
from taskuary.store import MemoryStore

c, OWNER = TestClient(server.app), {'X-Taskuary-Token': 'pytest-owner-token'}


@pytest.fixture
def s(monkeypatch):
    s = MemoryStore(); demo.seed(s); funnel.invalidate(); monkeypatch.setattr(server, 'store', s)
    return s

def _rail(s, mid): funnel.invalidate(); return [i for i in funnel.build(s, keep_surfaced=True)['items'] if i.get('mid') == mid]
def _make(key):
    p = c.post('/api/concierge/propose', headers=OWNER, json={'verb': 'mine', 'key': key, 'table': True, 'press': True}).json()
    out = c.post(f"/api/operations/{p['id']}/execute", headers=OWNER, json={'version': p['version']}).json()
    assert out['status'] == 'done', out
    return out['outcome']['taskId']
def _late(s, cls='person'):
    "A line that came in on a task already closed: an FYI of its own."
    tid = s.create_task({'Title': 'Send the August statement', 'Kind': 'general', 'Status': 'open'}, 'owner')
    s.update_task(tid, {'Status': 'done'}, 'owner')
    return tid, s.add_message({'TaskId': tid, 'Channel': 'email', 'ExternalId': 'late', 'Subject': 'Re: August statement', 'FromName': 'Erin Blake', 'FromEmail': 'erin@northwind.example',
                               'BodyText': 'Can you send September as well?', 'Status': 'filed', 'Direction': 'in', 'SenderClass': cls, 'SentAt': '2026-12-22 09:00:00'})


def test_every_kind_of_fyi_goes_under_tasks(s):
    funnel.invalidate(); fyis = [i for i in funnel.build(s, keep_surfaced=True)['items'] if i['kind'] == 'fyi' and i.get('mid') and not i.get('tid')]
    assert len({i['channel'] for i in fyis}) > 2
    for it in fyis:
        tid = _make(it['key']); row, = _rail(s, it['mid'])
        assert (row['tid'], row['lane'], s.get_task(tid)['Status'], s.get_task(tid)['Assignee']) == (tid, 'yours', 'open', 'owner'), row


def test_second_press_finishes_while_first_still_has_the_closed_link(s):
    old, mid = _late(s)
    first = server.operations.verdict_of_message
    completed = []

    def overlap(store, message):
        with mock.patch.object(server.operations, 'verdict_of_message', first):
            completed.append(server.mine_message(mid)['taskId'])
        return first(store, message)

    with mock.patch.object(server.operations, 'verdict_of_message', overlap):
        tid = server.mine_message(mid)['taskId']
    assert completed == [tid] and tid != old
    assert s.get_message(mid)['TaskId'] == tid
    assert [i['tid'] for i in _rail(s, mid)] == [tid]


def test_failed_fyi_link_leaves_no_stray_task_on_retry(s):
    old, mid = _late(s)
    before = {t['TaskId'] for t in s.list_tasks()}
    with mock.patch.object(s, 'arrive', side_effect=RuntimeError('link failed')), pytest.raises(RuntimeError, match='link failed'):
        server.mine_message(mid)
    assert s.get_message(mid)['TaskId'] == old
    assert {t['TaskId'] for t in s.list_tasks()} == before
    tid = c.post(f'/api/messages/{mid}/mine', headers=OWNER, json={}).json()['taskId']
    assert {t['TaskId'] for t in s.list_tasks()} - before == {tid}
    assert [i['tid'] for i in _rail(s, mid)] == [tid]


def test_closed_fyi_can_be_made_a_task_through_the_rail(s):
    old, mid = _late(s)
    row, = _rail(s, mid)
    assert row['kind'] == 'fyi'
    tid = _make(row['key'])
    assert tid != old and s.get_task(old)['Status'] == 'done'
    assert s.get_message(mid)['TaskId'] == tid
    assert [(i['tid'], i['lane']) for i in _rail(s, mid)] == [(tid, 'yours')]
    assert c.post(f'/api/messages/{mid}/mine', headers=OWNER, json={}).json()['taskId'] == tid


def test_one_kept_on_a_closed_task_becomes_a_task_of_its_own(s):
    old, mid = _late(s)
    tid = c.post(f'/api/messages/{mid}/mine', headers=OWNER, json={}).json()['taskId']
    assert tid != old and s.get_task(tid)['Status'] == 'open' and s.get_message(mid)['TaskId'] == tid
    assert s.get_task(old)['Status'] == 'done', 'the closed one stays closed'
    assert [i['lane'] for i in _rail(s, mid)] == ['yours']
    assert c.post(f'/api/messages/{mid}/mine', headers=OWNER, json={}).json()['taskId'] == tid, 'a second press makes no second task'


def test_his_box_opens_and_sends_on_a_machines_and_on_a_closed_tasks(s):
    old, mid = _late(s, 'automated'); url, own = f'/api/messages/{mid}/reply', {'write': True, 'own': True}
    box = c.post(url, headers=OWNER, json=own).json()
    assert box['to'] == ['erin@northwind.example'] and box['subject'] == 'Re: August statement' and 'may not be read' in box['note']
    with mock.patch.object(verdicts, 'decide', return_value={'ok': True}) as sent:
        out = c.post(url, headers=OWNER, json={**own, 'text': 'Attached.'}).json()
    assert out['ok'] and sent.call_args.args[3] == 'Attached.' and s.get_task(old)['Status'] == 'done'
    assert c.post(url, headers=OWNER, json={}).status_code == 422, 'the agent still writes nothing to a machine'
