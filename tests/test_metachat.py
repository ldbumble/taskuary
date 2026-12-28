"""METACHAT'S ONE READ (taskuary/metachat.py): every decision that waits on the owner across his tasks, in the order he is shown them, each named by an id
that stays its own - read with no model, writing nothing. Pinned through the routes the page uses. The people are invented."""
import json
from unittest import mock

import pytest
from fastapi.testclient import TestClient

from taskuary import funnel, general, llm, metachat, outbound, server, terminal
from taskuary.store import MemoryStore


@pytest.fixture
def w(monkeypatch):
    s = MemoryStore(); funnel.invalidate(); funnel.forget_states()
    for k in ('calendar_enabled', 'coding_auto_enabled', 'auto_draft_enabled'): s.set_setting(k, '0', 't')
    monkeypatch.setattr(server, 'store', s); monkeypatch.setattr(terminal, 'live_sessions', lambda *a, **k: []); monkeypatch.setattr(terminal, 'SESSIONS', {})
    return s, TestClient(server.app)


def task(s, title, **kw): return s.create_task({'Title': title, 'Kind': 'general', 'Status': 'open', 'OriginBase': 'owner', **kw}, 'owner')
def at(s, rid, when): s._exec('UPDATE review SET CreatedAt=? WHERE ReviewId=?', (f'2026-12-27 {when}:00', rid)); return rid
def mcp(c, tid, name, **args):
    r = c.post(f'/api/mcp?task={tid}', json={'jsonrpc': '2.0', 'id': 1, 'method': 'tools/call', 'params': {'name': name, 'arguments': args}}).json()['result']
    assert not r.get('isError'), r['content'][0]['text']
def newest(s, tid): return s._one('SELECT MAX(ReviewId) AS r FROM review WHERE TaskId=?', (tid,))['r']
def email(s, c, tid, to, when):
    mcp(c, tid, 'propose', kind='email', to=to, subject='Offsite', text='Hi - the agenda is below. Alex'); return at(s, newest(s, tid), when)
def question(s, c, tid, when): mcp(c, tid, 'ask_owner', question='Which plan should I renew?', choices=['Basic', 'Pro']); return at(s, newest(s, tid), when)
def read(c): return c.get('/api/metachat').json()


def test_approvals_come_first_then_questions_each_oldest_first(w):
    s, c = w
    plan, late, early = task(s, 'Renew the plan'), task(s, 'Offsite agenda'), task(s, 'Venue'); task(s, 'Nothing waits here')
    q = question(s, c, plan, '08:00'); b = email(s, c, late, 'gail@northwind.example', '10:00'); a = email(s, c, early, 'erin@northwind.example', '09:00')
    got = read(c)['decisions']
    assert [(d['tid'], d['kind'], d['rids']) for d in got] == [(early, 'approval', [a]), (late, 'approval', [b]), (plan, 'question', [q])]
    assert got[0]['title'] == 'Venue' and 'erin@northwind.example' in got[0]['what'] and got[0]['since'] < got[1]['since']


def test_a_decision_keeps_its_name_when_another_comes_in_front_of_it_and_leaves_with_his_press(w):
    s, c = w
    first, then = task(s, 'Offsite agenda'), task(s, 'Venue')
    email(s, c, first, 'gail@northwind.example', '10:00'); shown = read(c)['decisions'][0]
    email(s, c, then, 'erin@northwind.example', '09:00'); now = read(c)['decisions']
    assert now[0]['tid'] == then and now[1] == shown, 'the one advertised is still that one, by its id'
    with mock.patch.object(outbound, 'send_out', return_value={'channel': 'email', 'to': ['gail@northwind.example'], 'cc': []}) as sent:
        assert c.post(f"/api/reviews/{shown['rids'][0]}/decide", json={'verb': 'approve'}).json()['ok']
        c.post(f"/api/reviews/{shown['rids'][0]}/decide", json={'verb': 'approve'})       # ...the other view's press of the same card
    assert sent.call_count == 1, 'one card in two views goes once'
    assert [d['tid'] for d in read(c)['decisions']] == [then]


def test_a_task_shows_the_one_card_in_front_and_brings_the_next_when_it_is_settled(w):
    s, c = w
    tid = task(s, 'Offsite agenda'); a = email(s, c, tid, 'gail@northwind.example', '09:00'); b = email(s, c, tid, 'erin@northwind.example', '10:00')
    assert [d['rids'] for d in read(c)['decisions']] == [[a]]
    c.post(f'/api/reviews/{a}/decide', json={'verb': 'reject'})
    assert [d['rids'] for d in read(c)['decisions']] == [[b]]


def test_his_own_words_from_metachat_answer_that_tasks_question_and_no_other(w):
    s, c = w
    plan, who = task(s, 'Renew the plan'), task(s, 'Vendor summary')
    a, b = question(s, c, plan, '08:00'), question(s, c, who, '09:00')
    assert c.post(f'/api/tasks/{who}/assistant/messages', json={'text': 'Basic, for a year', 'line_id': 'm1'}).status_code == 200
    assert [d['rids'] for d in read(c)['decisions']] == [[a]] and s.get_review(b)['Status'] != 'pending' and s.get_review(a)['Status'] == 'pending'

def test_a_read_asks_no_model_starts_no_turn_and_writes_nothing(w):
    s, c = w
    tid = task(s, 'Offsite agenda'); email(s, c, tid, 'gail@northwind.example', '09:00'); read(c)
    was = s.cx.total_changes
    with mock.patch.object(general, 'to_agent', side_effect=AssertionError('a read started a turn')), mock.patch.object(llm, 'build_llm', side_effect=AssertionError('a read asked a model')):
        got = read(c)
    assert s.cx.total_changes == was
    assert c.get('/api/metachat', params={'rev': got['rev']}).json() == {'rev': got['rev'], 'same': True}
    question(s, c, task(s, 'Renew the plan'), '10:00')
    assert read(c)['rev'] != got['rev']


def test_an_agent_at_work_is_listed_with_its_status_and_a_task_with_none_is_not(w):
    s, c = w
    tid, idle = task(s, 'Offsite agenda'), task(s, 'Venue')
    with mock.patch.object(funnel, 'agent_states', return_value={tid: ('working', 'Codex'), idle: ('idle', 'Codex')}), mock.patch.object(general, 'turn_started', return_value=1000.), \
         mock.patch('taskuary.taskstate.statuses', return_value={tid: {'working': True, 'word': 'agent working', 'hint': ''}, idle: {'working': False, 'word': ''}}):
        got = metachat.snapshot(s)['agents']
    assert [(a['tid'], a['agent'], a['word'], a['since']) for a in got] == [(tid, 'Codex', 'agent working', 1000.)]


def test_counts_are_the_rails_own_rows():
    row = lambda band, **kw: {'order_band': band, **kw}
    assert metachat.counts([row(2), row(1), row(2, watching=True), row(3), row(4), row(4), row(4, kind='idea'), row(2, settling=True)]) == {'tasks': 2, 'reports': 1, 'fyis': 2}
