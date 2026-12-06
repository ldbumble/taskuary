"""NOTHING IS SELECTED AT STARTUP (the owner, 2026-12-05, in his words, after his app opened on the day's opener with a task row ringed under it:

    "nothing should be selected before i start anything and if something is, it should be the first one"
    "lock these no regression please"

A relaunch opens a new chat with nothing on the table: no row is the one on screen, the rail rings none, and his Walk starts at the top of the
rail - its first row. Pinned through the routes his screen reads and presses (/api/concierge, /api/concierge/next) across the relaunch's own
new chat (server._new_walk). No browser, no model. The people are invented. The page's half - its sides, widths and the rail's one tab stop -
is website/test/chatLayout.test.mjs, hashed with this file.

THIS FILE IS THE OWNER'S: no agent edits it, or tests/contract/LOCK, without his written OK (tests/test_contract_lock.py holds its hash).
A test here that fails is a broken product, never a test to adjust.
"""
from datetime import datetime, timedelta
from unittest import mock

from fastapi.testclient import TestClient

from taskuary import concierge, funnel, server, terminal
from taskuary.store import MemoryStore


def _world(monkeypatch):
    s = MemoryStore(); funnel.invalidate(); funnel.forget_states()
    for k in ('calendar_enabled', 'coding_auto_enabled', 'auto_draft_enabled'): s.set_setting(k, '0', 't')
    for obj, name, val in ((server, 'store', s), (terminal, 'live_sessions', lambda *a, **k: []), (concierge, 'brain', lambda *a, **k: None)):
        monkeypatch.setattr(obj, name, val)
    monkeypatch.setattr(terminal, 'SESSIONS', {})
    at = lambda h: (datetime.now() - timedelta(hours=h)).strftime('%Y-%m-%d %H:%M:%S')
    for n, (title, who) in enumerate((('Bus quote for the offsite', 'Ray Colton'), ('Vendor plans before Friday', 'Erin Blake'))):
        t = s.create_task({'Title': title, 'Kind': 'coding', 'Status': 'open'}, 'o')
        s.add_message({'TaskId': t, 'ExternalId': f'x:{n}', 'ConversationId': f'c:{n}', 'Channel': 'email', 'Subject': title, 'FromName': who,
                       'FromEmail': f"{who.split()[0].lower()}@vendor.example", 'SentAt': at(3 - n), 'BodyText': 'Could you look at this?', 'Status': 'routed'})
    return s, TestClient(server.app)


def test_a_relaunch_opens_with_nothing_on_the_table_and_the_walk_starts_at_the_first_row(monkeypatch):
    s, c = _world(monkeypatch)
    first = c.post('/api/concierge/next', json={}).json()['item']['key']
    on = c.post('/api/concierge/next', json={'from_key': first}).json()['item']['key']     # ...he walked on to the second row
    assert on != first
    with mock.patch('taskuary.general.retire_dock', return_value=1): server._new_walk()   # the app is started again
    assert c.get('/api/concierge').json()['current'] is None, 'a row stood selected before he started anything'
    assert c.post('/api/concierge/next', json={}).json()['item']['key'] == first, 'his first press brings the first row'
