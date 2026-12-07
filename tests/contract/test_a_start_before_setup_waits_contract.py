"""NOTHING WORKS UNTIL SETUP (the owner, 2026-12-07: "Sandbox should be part of setup and nothing should work until setup no?"; and, 2026-12-06,
"all flaws fix like this and then lock"). The wall every agent runs in is a step of Setup - the Agent sandbox - wherever a wall can be built:
Setup is not done, and does not finish, until it is up; once it is, the step reads done. A start pressed before it is queued and answered as
queued, its line and the move to that step with it - never refused at the door (a coding Start answered 422 while its start sat in the queue).
Through the real routes (/api/setup/first-run, the first run's Finish, a task's Send to agent), the wall's own state stood in; invented people.

THIS FILE IS THE OWNER'S: no agent edits it, or tests/contract/LOCK, without his written OK (tests/test_contract_lock.py holds its hash).
A test here that fails is a broken product, never a test to adjust.
"""
from unittest import mock

import pytest
from fastapi.testclient import TestClient

from taskuary import agents, firstrun, sandbox, sandboxsetup, server, terminal

NOT_UP = 'the wall agents run in is not set up on this computer yet'
pytestmark = pytest.mark.wall           # ...the real road, never conftest's stand-in that starts agents unwalled
c = TestClient(server.app)


def _wall(up: bool, plat: str = 'win'):
    return (mock.patch.object(sandbox, 'platform', lambda: plat), mock.patch.object(sandbox, 'why_not', return_value='' if up else NOT_UP),
            mock.patch.object(sandboxsetup, 'broken', return_value=[]))


def _ready_but_the_wall(monkeypatch):
    "The AI picked, the main source in, About your work saved: all Setup asks but the wall."
    real = firstrun.state
    def state(store):
        st = real(store)
        return {**st, **firstrun.rail({**st, 'step': 'reading', 'about_done': True, 'dismissed': False})}
    monkeypatch.setattr(firstrun, 'state', state)
    monkeypatch.setattr(firstrun, 'dismissed', lambda store: False)


def test_setup_is_not_done_until_the_agent_sandbox_is_up(monkeypatch):
    _ready_but_the_wall(monkeypatch)
    p, w, b = _wall(up=False)
    with p, w, b:
        st = c.get('/api/setup/first-run').json()
        [row] = [r for r in st['rail'] if r['key'] == 'wall']
        assert row['label'] == 'Agent sandbox' and not row['done'] and not row['optional'] and row['open']
        assert not st['ready'] and st['frontier'] == 'wall', 'Setup waits on its Agent sandbox step'
        assert c.post('/api/setup/first-run/finish').status_code == 409, 'Setup does not finish before the wall is up'
    p, w, b = _wall(up=True)
    with p, w, b:
        st = c.get('/api/setup/first-run').json()
        assert [r['done'] for r in st['rail'] if r['key'] == 'wall'] == [True] and st['ready'], 'the wall up: the step reads done'
    # ...and where no wall can be built (Linux: every agent start is refused, sandbox.NoWall), there is no step to wait on
    p, w, b = _wall(up=False, plat='')
    with p, w, b:
        assert 'wall' not in [r['key'] for r in c.get('/api/setup/first-run').json()['rail']]


def test_a_start_before_setup_is_queued_and_answered_as_waiting_on_setup_never_refused():
    tid = c.post('/api/tasks', json={'Title': 'Fix the export Erin Blake reported', 'Kind': 'coding'}).json()['taskId']
    server.store.upsert_agent('coding', 'coding', 'cli', '{"cmd": "claude"}')
    was = server.store.get_setting(agents.DEV_MODE); server.store.set_setting(agents.DEV_MODE, '1', 'owner')     # ...a coding Start
    p, w, b = _wall(up=False)
    from tests.test_developer_mode import real_switch
    ps = real_switch()
    try:
        for x in (p, w, b, *ps): x.start()
        with mock.patch.object(terminal, 'open_session', side_effect=sandbox.WallError(NOT_UP)), mock.patch('taskuary.blackboard.drain_later'):
            r = c.post(f'/api/tasks/{tid}/dispatch', json={'agent': 'coding', 'instruction': 'fix the export'})
        assert r.status_code == 202, f'a start before setup is queued, never refused: {r.status_code} {r.text}'
        out = r.json()
        assert out['queued'] and out['waits'] == 'setup' and not out['started'] and "Agent sandbox" in out['line']
        q = server.store.get_dispatch(tid)
        assert q and q['State'] == 'retrying', 'its start is in the queue, and goes once the wall is up'
        assert tid in sandboxsetup.WAITING
        assert (c.get(f'/api/tasks/{tid}').json().get('queued') or {}).get('setup'), 'the task says it waits on Setup - its lit move'
    finally:
        for x in (p, w, b, *ps): x.stop()
        sandboxsetup.WAITING.discard(tid); server.store.clear_dispatch(tid); server.store.set_setting(agents.DEV_MODE, was or '0', 'owner')
