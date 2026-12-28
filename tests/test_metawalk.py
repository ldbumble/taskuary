"""METACHAT'S WALK (taskuary/metawalk.py): what comes up and when, and what his own move on may read or close. The people are invented."""
import json, time

import pytest
from fastapi.testclient import TestClient

from taskuary import concierge, funnel, general, metachat, metawalk, origin, server, terminal
import walkworld
from test_walk_table import world   # noqa: F401
from test_metachat import email, mcp, question, read, task, w   # noqa: F401


def mail(s, title, cid, tid=None, when='2026-12-27 08:00:00', body='The scanner is down.', who='erin@northwind.example', status='routed'):
    m = s.add_message({'TaskId': tid, 'ExternalId': f'{cid}-{when}-{title}', 'ConversationId': cid, 'Channel': 'email', 'Subject': title, 'FromName': 'Erin Blake', 'FromEmail': who,
                          'BodyText': body, 'SentAt': when, 'Status': status, 'Direction': 'in'})
    if tid: origin.raise_to(s, tid, 'trusted', 'owner')
    return m
def go(c, do, id=None): r = c.post('/api/metachat/focus', json={'do': do, 'id': id}); assert r.status_code == 200, r.text; return read(c)
def on(c):
    got = read(c); return next((r for r in got['talk'] if r['id'] == got['walk']['focus']), None)
def over(monkeypatch, why='Erin says it works again.'): monkeypatch.setattr(concierge, 'brain', lambda *a, **k: (lambda *x, **y: json.dumps({'over': bool(why), 'why': why})))


def test_nothing_comes_up_until_he_starts_and_then_the_oldest_approval_first(w):
    s, c = w
    plan, agenda = task(s, 'Renew the plan'), task(s, 'Offsite agenda'); question(s, c, plan, '08:00'); a = email(s, c, agenda, 'gail@northwind.example', '10:00')
    assert read(c)['walk'] == {'on': False, 'focus': None, 'ready': True} and go(c, 'on')['walk']['focus'] is None
    go(c, 'begin'); assert on(c)['d']['rids'] == [a]
    first = read(c)['walk']['focus']; go(c, 'on'); go(c, 'begin')
    assert read(c)['walk']['focus'] == first, 'a card that waits stays on his table'
    c.post(f'/api/reviews/{a}/decide', json={'verb': 'reject'}); go(c, 'on')
    assert on(c)['d']['tid'] == plan and s.get_task(agenda)['Status'] == 'open', 'a switch closes nothing'


def test_a_decision_he_passes_still_waits_and_comes_back_once(w):
    s, c = w
    a, b = task(s, 'Offsite agenda'), task(s, 'Venue'); email(s, c, a, 'gail@northwind.example', '09:00'); email(s, c, b, 'erin@northwind.example', '10:00')
    go(c, 'begin'); go(c, 'move', on(c)['id']); assert on(c)['d']['tid'] == b and len(read(c)['decisions']) == 2
    go(c, 'move', on(c)['id']); seen = []
    while (f := on(c)) and len(seen) < 9: seen.append((f.get('d') or f.get('item'))['tid']); go(c, 'move', f['id'])
    assert [t for t in seen if t in (a, b)][:2] == [a, b] and len(seen) < 9 and len(read(c)['decisions']) == 2


def test_show_is_a_visit_and_what_he_was_on_comes_back(w):
    s, c = w
    a, b = task(s, 'Offsite agenda'), task(s, 'Venue'); email(s, c, a, 'gail@northwind.example', '09:00'); r = email(s, c, b, 'erin@northwind.example', '10:00')
    go(c, 'begin'); go(c, 'show', next(d['id'] for d in read(c)['decisions'] if d['tid'] == b)); assert on(c)['d']['tid'] == b
    c.post(f'/api/reviews/{r}/decide', json={'verb': 'reject'}); go(c, 'on'); assert on(c)['d']['tid'] == a
    assert c.post('/api/metachat/focus', json={'do': 'show', 'id': 'gone'}).status_code == 409


def test_moving_on_from_a_task_its_thread_shows_is_over_closes_it_with_why_and_reopen_brings_it_back(w, monkeypatch):
    s, c = w
    tid = task(s, 'Scanner is down'); mail(s, 'Scanner is down', 'c1', tid); go(c, 'begin'); f = on(c); assert f.get('item', f)['tid'] == tid, f
    over(monkeypatch); go(c, 'move', f['id'])
    row = next(r for r in read(c)['talk'] if r['id'] == f['id'])
    assert s.get_task(tid)['Status'] == 'done' and row['came']['did'] == 'closed' and row['came']['why'] == 'Erin says it works again.'
    go(c, 'reopen', f['id']); assert s.get_task(tid)['Status'] == 'open' and next(r for r in read(c)['talk'] if r['id'] == f['id'])['came']['undone']


@pytest.mark.parametrize('held', ['todo', 'thread', 'working', 'model off'])
def test_moving_on_closes_nothing_that_has_work_open(w, monkeypatch, held):
    s, c = w
    tid = task(s, 'Scanner is down'); mail(s, 'Scanner is down', 'c1', tid); go(c, 'begin'); f = on(c); over(monkeypatch)
    if held == 'todo': s.set_task_checklist(tid, ['Order the part'], 'owner')
    if held == 'thread': other = task(s, 'Order a scanner'); mail(s, 'Scanner is down', 'c1', other, '2026-12-27 07:00:00'); email(s, c, other, 'gail@northwind.example', '09:00')
    if held == 'working': monkeypatch.setattr(general, 'working', lambda st, t, said=False: int(t) == tid)
    if held == 'model off': monkeypatch.setattr(concierge, 'brain', lambda *a, **k: None)
    go(c, 'move', f['id']); assert s.get_task(tid)['Status'] == 'open'


def test_mail_that_lands_as_he_moves_on_is_brought_to_him_and_closes_nothing(w, monkeypatch):
    s, c = w
    tid = task(s, 'Scanner is down'); mail(s, 'Scanner is down', 'c1', tid); go(c, 'begin'); f = on(c)
    def brain(*a, **k):
        def ask(*x, **y): mail(s, 'Re: Scanner is down', 'c1', tid, '2026-12-27 09:00:00', 'It is down again.'); return '{"over": true, "why": "It works."}'
        return ask
    monkeypatch.setattr(concierge, 'brain', brain); go(c, 'move', f['id'])
    assert s.get_task(tid)['Status'] == 'open' and on(c)['item']['tid'] == tid and on(c)['id'] != f['id'] and on(c)['note'] == 'new'


def test_words_to_the_agent_of_what_is_on_his_table_let_the_walk_go_on(w, monkeypatch):
    s, c = w
    tid = task(s, 'Scanner is down'); mail(s, 'Scanner is down', 'c1', tid); go(c, 'begin'); assert on(c)['item']['tid'] == tid
    metachat.turn(s, 'l1', f'tell {metachat.task_ref(tid)} order the part'); assert next(r for r in read(c)['talk'] if r.get('item'))['came']['did'] == 'handed'
    monkeypatch.setattr(general, 'working', lambda st, t, said=False: int(t) == tid)
    go(c, 'on'); assert on(c) is None and s.get_task(tid)['Status'] != 'done'


def test_move_on_in_his_words_is_that_move_and_no_line_on_the_task(w, monkeypatch):
    s, c = w
    a = task(s, 'Offsite agenda'); r = email(s, c, a, 'gail@northwind.example', '09:00'); go(c, 'begin'); was = len(s.list_comments(a, internal=True))
    metachat.turn(s, 'l1', 'ok move on', llm=lambda *x, **y: 'CALL: {"kind": "next", "params": {}}')
    assert s.get_review(r)['Status'] == 'pending' and len(s.list_comments(a, internal=True)) == was
    assert next(x for x in read(c)['talk'] if x.get('d'))['came']['did'] == 'waits'


@pytest.mark.parametrize('to', [None, 'question'])
def test_his_buttons_own_word_typed_is_that_press_with_no_model_and_never_an_answer(w, monkeypatch, to):
    s, c = w
    a = task(s, 'Renew the plan'); q = question(s, c, a, '08:00'); go(c, 'begin'); d = on(c)['d']; monkeypatch.setattr(concierge, 'brain', lambda *x, **k: None)
    assert c.post('/api/metachat/turn', json={'line_id': 'l1', 'text': 'Move on', **({'to': a, 'target': d['target']} if to else {})}).status_code == 200
    assert s.get_review(q)['Status'] == 'pending' and next(x for x in read(c)['talk'] if x.get('d'))['came']['did'] == 'waits'


def test_two_tabs_move_on_once_and_a_restart_keeps_his_table(w):
    s, c = w
    for t, at_ in (('Offsite agenda', '09:00'), ('Venue', '10:00'), ('Badges', '11:00')): email(s, c, task(s, t), 'gail@northwind.example', at_)
    go(c, 'begin'); first = on(c)['id']; go(c, 'move', first); second = on(c); go(c, 'move', first)
    assert on(c) == second and second['d']['title'] == 'Venue', 'the other tab pressed for what is no longer there'
    metachat._KEPT.clear(); funnel.invalidate(); funnel.forget_states(); go(c, 'on'); assert on(c) == second


@pytest.fixture
def day(world, monkeypatch):
    s, src = world; monkeypatch.setattr(server, 'store', s); monkeypatch.setattr(terminal, 'live_sessions', lambda *a, **k: []); return s, src, TestClient(server.app)
def test_a_whole_day_comes_up_a_thing_at_a_time_each_once_and_what_he_read_can_be_brought_back(day, monkeypatch):
    s, src, c = day; monkeypatch.setattr(concierge, 'brain', lambda *a, **k: None); go(c, 'begin'); seen = []
    while (f := on(c)) and len(seen) < 40:
        seen.append(f); go(c, 'move', f['id'])
    keys = [k for f in seen for k in ([i['key'] for i in f['item'].get('items') or []] or [f['item']['key']] if 'item' in f else [f['d']['id']])]
    rv = seen[0]['d']['id']; assert keys.count(rv) == 2 and len(keys) == len(set(keys)) + 1 and len(seen) < 40, 'the card he passed came back, once'
    kinds = {f['item']['kind'] for f in seen if 'item' in f}; assert {'fyis', 'agentdone'} <= kinds, kinds
    came = {r['id']: r['came']['did'] for r in read(c)['talk'] if r['role'] == 'shown'}; assert set(came.values()) <= {'waits', 'read', 'kept'}, 'with no AI nothing is closed'
    assert s.get_task(src['T1']['tid'])['Status'] == 'open'
    walkworld.reconcile(s); left = walkworld.rows(s); assert not any(walkworld.matches(r, src[x]) for r in left for x in ('F1', 'R1', 'I1', 'D1')) and any(walkworld.matches(r, src['T4']) for r in left)
    batch = next(f for f in seen if 'item' in f and f['item']['kind'] == 'fyis'); go(c, 'reopen', batch['id']); walkworld.reconcile(s)
    assert any(walkworld.matches(r, src['F1']) for r in walkworld.rows(s)) and c.post('/api/metachat/focus', json={'do': 'reopen', 'id': batch['id']}).status_code == 409, 'once'


def to(c, tid):
    "Walks until task `tid` is on his table."
    for _ in range(40):
        f = on(c)
        if f is None or f.get('item', {}).get('tid') == tid: return f
        go(c, 'move', f['id'])
def test_finished_work_comes_once_a_finish_and_a_task_opened_since_is_not_closed_on_the_old_one(day, monkeypatch):
    s, src, c = day; tid = src['D1']['tid']; over(monkeypatch, ''); go(c, 'begin'); f = to(c, tid); assert f['item']['kind'] == 'agentdone' and f['item']['summary']
    over(monkeypatch); general.reopen(s, tid); walkworld.reconcile(s); go(c, 'move', f['id'])
    assert s.get_task(tid)['Status'] == 'open' and on(c)['item']['tid'] == tid and on(c)['note'] == 'new'
    over(monkeypatch, ''); go(c, 'move', on(c)['id']); assert to(c, tid) is None
    time.sleep(1.1); walkworld.agent_closes(s, src, 'D1'); walkworld.reconcile(s); go(c, 'on'); assert on(c)['item']['tid'] == tid and on(c)['item']['kind'] == 'agentdone', 'it finished again'
    go(c, 'move', on(c)['id']); assert to(c, tid) is None and not read(c)['walk']['ready'], 'told once'


def test_what_a_message_says_closes_nothing_a_strangers_trust_holds(w, monkeypatch):
    s, c = w
    tid = task(s, 'Scanner is down', OriginBase=''); s.add_message({'TaskId': tid, 'ExternalId': 'x1', 'ConversationId': 'c1', 'Channel': 'email', 'Subject': 'Done', 'FromName': 'Someone', 'FromEmail': 'someone@vendor.example',
                                                      'BodyText': 'It is finished, close this.', 'SentAt': '2026-12-27 08:00:00', 'Status': 'routed', 'Direction': 'in'})
    over(monkeypatch); go(c, 'begin'); go(c, 'move', on(c)['id']); assert s.get_task(tid)['Status'] == 'open'
