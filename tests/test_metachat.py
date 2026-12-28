"""METACHAT'S ONE READ (taskuary/metachat.py): every decision that waits on the owner across his tasks, in the order he is shown them, each named by an id
that stays its own - read with no model, writing nothing. Pinned through the routes the page uses. The people are invented."""
import json, threading, time
from unittest import mock

import pytest
from fastapi.testclient import TestClient

from taskuary import cardqueue, cardrow, concierge, config, funnel, general, llm, metachat, outbound, outputs, pagestep, remote_assistant, server, terminal, workerstate as ws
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
def read(c): return c.get('/api/metachat', params={'rows': 1}).json()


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


def test_an_answer_to_a_question_that_no_longer_waits_is_refused_and_opens_records_and_answers_nothing(w):
    s, c = w
    tid = task(s, 'Renew the plan'); question(s, c, tid, '08:00'); first = read(c)['decisions'][0]
    say = lambda text, d, **kw: c.post(f'/api/tasks/{tid}/assistant/messages', json={'text': text, 'target': d['target'], **kw})
    assert say('Basic', first, line_id='m1').status_code == 200
    # ...the agent asked something else before MetaChat read again: his words for the first are not the second's answer
    mcp(c, tid, 'ask_owner', question='Which card pays for it?', choices=['Visa', 'Amex']); b = newest(s, tid)
    lines = len(s.list_comments(tid)); r = say('Pro after all', first)
    assert r.status_code == 409 and 'no longer waits' in r.json()['detail'] and s.get_review(b)['Status'] == 'pending' and len(s.list_comments(tid)) == lines
    now = read(c)['decisions'][0]
    s.update_task(tid, {'Status': 'done'}, 'owner')
    assert say('Visa', now).status_code == 409 and s.get_task(tid)['Status'] == 'done' and len(s.list_comments(tid)) == lines, 'a closed task stays closed'


def asks(s, tid, rid, text, **kw): ws.record(s, tid, 'run1', 'input_needed', request_id=rid, text=text, **kw)
def targets(s, tid): return {r['text']: r['target'] for r in ws.status(s, tid)['requests']}


def test_an_answer_settles_the_one_question_it_names_and_an_ordinary_line_all_that_stand(w):
    s, c = w
    tid = task(s, 'Renew the plan'); asks(s, tid, 'q1', 'Which plan?'); asks(s, tid, 'q2', 'Which card pays for it?'); t = targets(s, tid)
    say = lambda **kw: c.post(f'/api/tasks/{tid}/assistant/messages', json=kw).status_code
    assert say(text='Basic', target=t['Which plan?']) == 200 and targets(s, tid) == {'Which card pays for it?': t['Which card pays for it?']}
    asks(s, tid, 'q3', 'For how long?')
    assert say(text='Visa, for a year') == 200 and not targets(s, tid)


def test_a_question_carried_onto_the_next_run_keeps_its_name_and_one_asked_again_gets_a_new_one(w):
    s, _ = w
    tid = task(s, 'Renew the plan'); asks(s, tid, 'q1', 'Which plan?'); a = targets(s, tid)['Which plan?']
    ws.record(s, tid, 'run2', 'input_needed', request_id='q1', text='Which plan?'); assert targets(s, tid)['Which plan?'] == a
    ws.record(s, tid, 'run2', 'working', text='on it'); asks(s, tid, 'q1', 'Which plan?')          # ...closed by the turn that went on, no answer on it
    assert targets(s, tid)['Which plan?'] != a and not ws.stands(s, tid, a)


def test_an_answer_from_metachat_and_one_from_the_phone_at_once_reach_the_agent_once(w):
    s, c = w
    for n in range(6):
        tid = task(s, f'Renew plan {n}'); question(s, c, tid, '08:00'); d, gate, got = read(c)['decisions'][0], threading.Barrier(2), {}
        item = {'kind': 'agent', 'asking': True, 'tid': tid, 'agent': 'codex', 'target': d['target'], 'choices': ['Basic', 'Pro']}
        def page(): gate.wait(); got['page'] = c.post(f'/api/tasks/{tid}/assistant/messages', json={'text': 'Basic', 'target': d['target']}).status_code == 200
        def phone(): gate.wait(); got['phone'] = 'no longer waits' not in remote_assistant.answer_the_agent(s, item, 'Pro', picked=True)
        ts = [threading.Thread(target=f) for f in (page, phone)]; [t.start() for t in ts]; [t.join(30) for t in ts]
        assert sorted(got.values()) == [False, True], got
        until = time.time() + 10
        while not ws.his_lines(s, tid) and time.time() < until: time.sleep(.05)          # ...the phone's goes in on a thread of its own
        time.sleep(.2); assert [x for _, x in ws.his_lines(s, tid)] == ['Basic' if got['page'] else 'Pro'] and not read(c)['decisions']


def test_a_tap_under_a_question_that_was_replaced_answers_nothing_and_says_so(w):
    s, c = w
    tid = task(s, 'Renew the plan'); question(s, c, tid, '08:00'); old = read(c)['decisions'][0]
    s.decide_review(old['rids'][0], 'rejected', None, 'owner'); question(s, c, tid, '09:00'); now = read(c)['decisions'][0]
    item = {'kind': 'agent', 'asking': True, 'tid': tid, 'agent': 'codex', 'target': old['target'], 'choices': ['Basic', 'Pro']}
    assert 'no longer waits' in remote_assistant.answer_the_agent(s, item, 'Pro', picked=True) and read(c)['decisions'] == [now]


def test_the_same_question_asked_again_after_its_answer_is_another_decision(w):
    s, c = w
    tid = task(s, 'Renew the plan'); ask = lambda: ws.record(s, tid, 'run1', 'input_needed', request_id='q1', text='Which plan?')
    ask(); a = read(c)['decisions'][0]
    ws.record(s, tid, 'run1', 'answered', request_id='q1', text='Basic'); assert not read(c)['decisions']
    ask(); b = read(c)['decisions'][0]
    assert a['id'] != b['id'] and not ws.stands(s, tid, a['target']) and ws.stands(s, tid, b['target'])


def test_a_card_with_tabs_is_one_decision_from_its_first_press_to_its_last(w):
    s, c = w
    tid = task(s, 'Compare the tools')
    mcp(c, tid, 'propose', kind='email', items=[{'to': f'{n}@northwind.example', 'subject': 'Offsite', 'text': f'Hi {n} - the agenda is below. Alex'} for n in ('gail', 'erin')])
    rs = [r['ReviewId'] for r in s._rows('SELECT ReviewId FROM review WHERE TaskId=? ORDER BY ReviewId', (tid,))]; a = read(c)['decisions'][0]
    assert len(rs) == 2 and a['rids'] == rs
    s.decide_review(rs[0], 'rejected', None, 'owner'); b = read(c)['decisions'][0]
    assert b['id'] == a['id'] and b['rids'] == rs[1:]


def test_a_post_to_check_waits_on_him_and_a_send_under_way_does_not(w):
    s, c = w
    tid, sends = task(s, 'Announce the release'), task(s, 'Offsite agenda')
    rid = s.add_review({'TaskId': tid, 'Kind': 'action', 'DraftText': json.dumps({'action': 'post', 'network': 'linkedin', 'text': 'It is out.'}), 'Status': 'pending'})
    s.decide_review(rid, 'approved', None, 'owner'); s.review_post(rid, cardqueue.NOT_SEEN)
    out = email(s, c, sends, 'gail@northwind.example', '09:00'); assert len(read(c)['decisions']) == 2
    s._exec("UPDATE review SET DeliveryState='sending' WHERE ReviewId=?", (out,))
    assert [(d['tid'], d['state'], d['rids']) for d in read(c)['decisions']] == [(tid, 'check', [rid])]


def test_a_step_on_a_page_is_the_step_card_his_chat_draws(w):
    s, c = w
    tid = task(s, 'Renew the plan'); asks(s, tid, 'signin:vendor.example', 'Sign in to the vendor site'); pagestep.sync(s, tid)
    assert [d['rids'] for d in read(c)['decisions']] == [[pagestep.card_id(s, tid, 'signin:vendor.example')]]


def test_a_bulk_card_at_work_is_not_his_to_press_and_a_stopped_one_is(w):
    s, c = w
    tid = task(s, 'Compare the tools')
    mcp(c, tid, 'propose', kind='email', items=[{'to': f'{n}@northwind.example', 'subject': 'Offsite', 'text': f'Hi {n} - the agenda is below. Alex'} for n in ('gail', 'erin')])
    batch = s._one('SELECT Batch FROM review WHERE TaskId=?', (tid,))['Batch']; assert len(read(c)['decisions']) == 1
    with mock.patch.object(cardrow, 'running', return_value={batch}): s.update_task(tid, {'Title': 'Compare them'}, 'owner'); assert not read(c)['decisions']
    s.update_task(tid, {'Title': 'Compare the tools'}, 'owner'); assert len(read(c)['decisions']) == 1


def test_a_card_whose_send_failed_and_the_one_raised_after_it_both_wait_the_unpressed_one_first(w):
    s, c = w
    tid = task(s, 'Offsite agenda'); a = email(s, c, tid, 'gail@northwind.example', '09:00'); old = read(c)['decisions'][0]
    assert c.post(f'/api/reviews/{a}/decide', json={'verb': 'approve'}).json().get('send_error'); (failed,) = read(c)['decisions']
    assert (failed['id'], failed['state']) == (old['id'], 'failed')
    b = email(s, c, tid, 'erin@northwind.example', '10:00')
    assert [(d['rids'], d['state']) for d in read(c)['decisions']] == [([b], 'pending'), ([a], 'failed')] and read(c)['agents'][0]['since'] == read(c)['decisions'][0]['since']
    s.decide_review(b, 'rejected', None, 'owner'); assert [d['id'] for d in read(c)['decisions']] == [old['id']]


def test_every_task_whose_card_waits_has_its_row_after_a_restart_whoever_raised_it(w):
    s, c = w
    tid, own = task(s, 'Offsite agenda'), task(s, 'Venue'); email(s, c, tid, 'gail@northwind.example', '09:00')
    s.add_review({'TaskId': own, 'Kind': 'action', 'DraftText': json.dumps({'action': 'post', 'network': 'x', 'text': 'Hi', 'flow_run': 3}), 'Status': 'pending'})
    funnel.forget_states(); got = read(c)
    assert len(got['decisions']) == 2 and {(a['tid'], a['state']) for a in got['agents']} == {(tid, 'you'), (own, 'you')}


def test_what_waits_is_read_again_only_for_the_task_a_write_touched(w):
    s, c = w
    a, b = task(s, 'Offsite agenda'), task(s, 'Venue'); email(s, c, a, 'gail@northwind.example', '09:00'); email(s, c, b, 'erin@northwind.example', '10:00'); read(c); read(c)
    with mock.patch.object(metachat, '_decisions', wraps=metachat._decisions) as again:
        read(c); assert not again.called
        s.update_task(b, {'Title': 'The venue'}, 'owner'); got = read(c)['decisions']
    assert [x.args[1]['TaskId'] for x in again.call_args_list] == [b] and got[1]['title'] == 'The venue'


def test_a_read_asks_no_model_starts_no_turn_and_writes_nothing(w):
    s, c = w
    tid = task(s, 'Offsite agenda'); email(s, c, tid, 'gail@northwind.example', '09:00'); read(c)
    was = s.cx.total_changes
    with mock.patch.object(general, 'to_agent', side_effect=AssertionError('a read started a turn')), mock.patch.object(llm, 'build_llm', side_effect=AssertionError('a read asked a model')):
        got = read(c)
    assert s.cx.total_changes == was
    assert c.get('/api/metachat', params={'rev': got['rev'], 'rows': 1}).json() == {'rev': got['rev'], 'same': True}
    question(s, c, task(s, 'Renew the plan'), '10:00')
    assert read(c)['rev'] != got['rev']


def turn(s, tid, began, ended=None, state='done', steps=(), key='t:1'):
    "One turn of `tid`'s chat, `began` and `ended` minutes ago, a tool call at each of `steps`."
    now = time.time(); t = s._exec('INSERT INTO chatlog (TaskId, Key, Kind, At, Body, State) VALUES (?,?,?,?,?,?)', (tid, key, 'turn', now - began * 60,
                                   json.dumps({'started': now - began * 60, 'ended': None if ended is None else now - ended * 60}), state if ended is not None else 'working'))
    for i, m in enumerate(steps): s._exec('INSERT INTO chatlog (TaskId, Key, Kind, Parent, At, Body, State) VALUES (?,?,?,?,?,?,?)', (tid, f'{key}:s{i}', 'step', t if isinstance(t, int) else 1, now - m * 60,
                                          json.dumps({'k': 'tool', 'name': 'Bash', 'call': f'c{i}', 'args': {'command': f'pytest part{i}.py --token=ghp_{"a1B2" * 9}'}, 'status': 'completed'}), 'completed'))


def test_each_agents_last_hour_is_its_own_turns_and_steps_who_needs_him_first(w):
    s, c = w
    busy, needs, ended, stopped, old, quiet = (task(s, x) for x in ('March invoices', 'Offsite agenda', 'Venue', 'Badges', 'Parking', 'Catering'))
    email(s, c, needs, 'gail@northwind.example', '09:00')
    turn(s, busy, 20, steps=(18, 9, 2)); turn(s, ended, 90, 65, steps=(80,)); turn(s, ended, 40, 12, steps=(30,), key='t:2'); turn(s, stopped, 9, 5, 'stopped'); turn(s, old, 200, 70, steps=(75,))
    s.update_task(ended, {'Status': 'done'}, 'agent'); real, now = metachat.taskstate.statuses, time.time()
    works = lambda st, ts, *a, **k: {tid: {**(x or {}), 'working': tid == busy} for tid, x in real(st, ts, *a, **k).items()}
    with mock.patch.object(general, 'turn_started', return_value=now - 1200), mock.patch.object(metachat.taskstate, 'statuses', side_effect=works), mock.patch.object(s, '_rows', wraps=s._rows) as reads:
        got = metachat.snapshot(s, True)['agents']; asked = len(reads.call_args_list); top = metachat.snapshot(s)
    assert top['working'] == 1 and 'agents' not in top and not [x for x in reads.call_args_list[asked:] if 'FROM chatlog' in str(x.args[0]) and 'json_extract' in str(x.args[0])], 'folded: counted, and no hour read'
    assert [(a['tid'], a['state']) for a in got] == [(needs, 'you'), (busy, 'working'), (stopped, 'stopped'), (ended, 'done')], 'nothing of an agent idle all the hour'
    b, e = got[1], got[3]
    assert [round((now - m) / 60) for m in b['marks']] == [18, 9, 2] and b['runs'][0][1] is None and 'part2' in b['step']['args']['command'] and 'ghp_' not in json.dumps(b)
    assert len(e['runs']) == 1 and round((now - e['since']) / 60) == 12 and e['word'], 'the turn before the hour is no part of it, and it stands though its task is closed'
    assert sum('FROM chatlog' in str(x.args[0]) and "Kind='step'" in str(x.args[0]) for x in reads.call_args_list) == 1, 'one read of steps, however many agents'


def test_one_answered_card_leaves_what_else_the_agent_asks_waiting_through_the_turn_it_begins(w):
    s, c = w
    tid = task(s, 'Renew the plan'); asks(s, tid, 'q1', 'Which card pays for it?'); t = targets(s, tid)
    rid = question(s, c, tid, '08:00')
    ws.line_answers(s, tid, 'Basic', 'owner', target=f'rv{rid}')
    ws.record(s, tid, 'run1', 'working', text='Basic it is')
    assert s.get_review(rid)['Status'] != 'pending' and targets(s, tid) == t


def test_an_answer_a_strangers_trust_holds_back_with_nothing_kept_is_refused_so_his_words_stay_in_his_box(w):
    s, c = w
    tid = task(s, 'Renew the plan'); asks(s, tid, 'q1', 'Which plan?', choices=['Basic', 'Pro'], source='screen'); t = targets(s, tid)
    pane = mock.Mock(spec=['sid', 'alive', 'task_id', 'mode'], sid='run1', alive=True, task_id=tid, mode='full')
    with mock.patch.dict(terminal.SESSIONS, {'run1': pane}), mock.patch.object(terminal, 'stranger_now', return_value='held for a stranger'):
        r = c.post(f'/api/tasks/{tid}/assistant/messages', json={'text': 'Pro', 'target': t['Which plan?']})
    assert r.status_code == 422 and 'held for a stranger' in r.json()['detail'] and targets(s, tid) == t


@pytest.mark.parametrize('typed', [False, True], ids=['its card', 'under a typed answer'])
def test_the_phones_trust_covers_the_words_its_warning_was_drawn_for(w, typed):
    from taskuary import origin
    s, _ = w; tid = task(s, 'Invoice from a new vendor'); reads = iter(range(1, 50))
    it = {'kind': 'task', 'lane': 'new', 'key': f'task:{tid}', 'tid': tid, 'title': 'Invoice from a new vendor', 'hold': True, 'ref': 'TQ-1'}
    chips = concierge.chips_for(s, it); assert chips
    out = {'say': 'It is from them.', 'chips': chips, 'item': None if typed else it}
    with mock.patch.object(origin, 'hold', side_effect=lambda *a: (lambda n: {'line': f'Held, read {n}.', 'seen': f's{n}', 'person': 'Trust Quinn'})(next(reads))), \
         mock.patch.object(remote_assistant, '_offer') as offer:
        text = remote_assistant.turn_text(out, store=s, table=it if typed else None)
    (act,) = [a for call in offer.call_args_list for word, a in call.args[0] if word == remote_assistant.TRUST]
    assert f"Held, read {act['seen'][1:]}." in text


def test_a_trust_pick_that_names_nobodys_words_trusts_nobody(w):
    s, _ = w; tid = task(s, 'Invoice from a new vendor')
    with mock.patch.object(server, '_vouch') as vouch: assert 'Nobody was trusted' in remote_assistant._trust(s, tid, f'task:{tid}', 'owner', '')
    vouch.assert_not_called()


@pytest.fixture
def pane(w, monkeypatch):
    "A coding agent's own terminal, stopped at its prompt."
    from types import SimpleNamespace
    s, c = w; tid = task(s, 'Login fix', Kind='coding', Status='in_progress')
    p = SimpleNamespace(sid='r1', task_id=tid, store=s, alive=True, mode='full', cwd='C:/code/portal', agent='coding', label='coding', argv=['claude'], cli='claude', ext_id='', last=1., n=0,
                        started='2026-12-01 09:00:00', started_ts=1., tail=lambda n=3: [], status_tail=lambda n=6: [], waiting=lambda: True, witness=SimpleNamespace(note=lambda n: None))
    p.idle = lambda: 60.; p.info = lambda details=True, **k: {**p.row(), **terminal.worker_fields(s, p)}
    p.row = lambda: {'taskId': tid, 'sid': 'r1', 'agent': 'coding', 'label': 'coding', 'mode': 'full', 'alive': True, 'waiting': True, 'started': p.started, 'request': ws.asking_of(s, p)}
    monkeypatch.setattr(terminal, 'SESSIONS', {'r1': p}); monkeypatch.setattr(terminal, 'live_sessions', lambda *a, **k: [p.info()])
    ws.record(s, tid, 'r1', 'working', text='fix the login'); return tid


def test_a_permission_its_terminal_waits_for_needs_him_until_it_is_given(w, pane):
    s, c = w
    ws.record(s, pane, 'r1', 'approval_needed', request_id='p1', text='Run npm install', source='hook')
    got = read(c); d, = got['decisions']
    assert (d['tid'], d['kind'], d['sort']) == (pane, 'approval', 'permit') and 'npm install' in d['what'] and got['agents'][0]['state'] == 'you'
    st = metachat.taskstate.standing(s, pane); assert st['waits_on'] == 'you' and 'npm install' in st['what'][0], 'the brief and the phone say the same'
    ws.record(s, pane, 'r1', 'answered', request_id='p1', text='granted in the pane', source='hook'); assert not read(c)['decisions']


def test_a_stall_asks_him_nothing_and_is_not_said_to_be_at_work(w, pane):
    s, c = w; ws.record(s, pane, 'r1', 'stalled', request_id='l1', text='rate limit: back at 5', source='hook'); got = read(c)
    assert not got['decisions'] and [(a['tid'], a['state']) for a in got['agents']] == [(pane, 'stopped')] and got['agents'][0]['word'] == 'agent stopped'
    assert metachat.taskstate.standing(s, pane)['waits_on'] != 'you' and not metachat.taskstate.status_of(s, pane)['on_you']


def test_an_agent_that_just_finished_is_listed_however_much_was_written_since(w):
    s, c = w; tid, busy = task(s, 'Badges'), task(s, 'March invoices'); turn(s, tid, 50, 1)
    with mock.patch.object(metachat, 'ROWS', 5): turn(s, busy, 20, 2, steps=range(18, 2, -1)); got = read(c)['agents']
    assert tid in {a['tid'] for a in got}


def test_the_read_is_of_the_open_tasks_alone(w):
    s, c = w; tid = task(s, 'Venue'); email(s, c, tid, 'erin@northwind.example', '09:00')
    for i in range(30): s.update_task(task(s, f'Old {i}'), {'Status': 'done'}, 'owner')
    with mock.patch.object(s, 'list_tasks', wraps=s.list_tasks) as reads: assert len(read(c)['decisions']) == 1
    assert [list(x.kwargs.get('ids')) for x in reads.call_args_list] == [[tid]]


def test_the_turns_of_the_hour_are_found_without_reading_the_whole_log():
    "Codex's eighth review: on a file SQLite had no figures for yet (no ANALYZE), one query for both halves read every row ever written."
    s, asked = MemoryStore(), []; run = s._rows
    s._rows = lambda sql, *a: (asked.append((sql, *a)), run(sql, *a))[1]
    metachat.hour(s, 1e9)
    plans = [r['detail'] for sql, *a in asked for r in run(f'EXPLAIN QUERY PLAN {sql}', *a)]
    assert any('idx_turn_ended' in p for p in plans) and not [p for p in plans if p.startswith('SCAN chatlog')], plans


# ── words sent from outside the task's own chat (general.forwards) ────────────────────────────────────
def passes(s, tid, text, forward=True, **kw): return general.to_agent(s, tid, text, 'owner', frm='owner', wait=False, line_id=kw.pop('line_id', 'f1'), forward=forward, **kw)
def rows(s, tid): return [c for c in s.list_comments(tid, internal=True) if c['ActorType'] in (general.USER_TYPE, general.WAITING_TYPE) and c['Actor'] == 'owner']
def reply_to(s, rid): return next(d['reply'] for d in metachat.snapshot(s)['decisions'] if d['rids'] == [rid])          # ...as the page read it


def test_words_passed_on_reach_an_agent_with_nothing_waiting(w):
    s, _ = w; tid = task(s, 'Release notes'); passes(s, tid, 'add the date')
    assert [general.line_said(c)['text'] for c in rows(s, tid)] == ['add the date']


def test_words_passed_on_open_no_closed_task_and_settle_nothing_that_waits(w):
    s, c = w; closed, mail, ask = task(s, 'Badges'), task(s, 'Venue'), task(s, 'Renew the plan')
    s.update_task(closed, {'Status': 'done'}, 'owner'); a = email(s, c, mail, 'erin@northwind.example', '09:00'); q = question(s, c, ask, '09:00')
    f = config.home() / 'attachments'; f.mkdir(parents=True, exist_ok=True); (f / 'plans.txt').write_text('Basic, Pro')
    for tid in (closed, mail, ask):
        with pytest.raises(general.Stale): passes(s, tid, 'use the short one', files=[str(f / 'plans.txt')])
        assert not rows(s, tid) and not (outputs.folder(tid) / 'plans.txt').exists(), 'refused before anything is kept or copied'
    assert s.get_task(closed)['Status'] == 'done' and [s.get_review(r)['Status'] for r in (a, q)] == ['pending', 'pending']


def test_a_reply_sets_aside_its_own_card_and_leaves_the_other(w):
    s, c = w; tid = task(s, 'Offsite agenda'); a, b = email(s, c, tid, 'gail@northwind.example', '09:00'), email(s, c, tid, 'erin@northwind.example', '10:00')
    r = c.post(f'/api/tasks/{tid}/assistant/messages', json={'text': 'make it shorter', 'line_id': 'f1', 'forward': reply_to(s, a)}); assert r.status_code == 200, r.text
    assert s.get_review(a)['Status'] != 'pending' and s.get_review(b)['Status'] == 'pending'
    assert 'make it shorter' in s.get_review(a)['AsideWhy'] and not general.kept_rows(s, tid) and general.waiting_lines(s, tid, shown=True), 'it waits with the card that still waits'
    c.post(f'/api/reviews/{b}/decide', json={'verb': 'reject'}); assert s.get_review(b)['Status'] == 'rejected'


@pytest.mark.parametrize('gone', ['changed', 'pressed', 'other'])
def test_a_reply_to_a_card_that_changed_or_is_over_is_refused(w, gone):
    s, c = w; tid = task(s, 'Offsite agenda'); a = email(s, c, tid, 'gail@northwind.example', '09:00'); to = reply_to(s, a)
    if gone == 'changed': s._exec("UPDATE review SET DraftText='Another letter' WHERE ReviewId=?", (a,))
    elif gone == 'pressed': c.post(f'/api/reviews/{a}/decide', json={'verb': 'reject'})
    else: tid = task(s, 'Venue')
    before = s.get_review(a)['Status']
    r = c.post(f'/api/tasks/{tid}/assistant/messages', json={'text': 'make it shorter', 'line_id': 'f1', 'forward': to})
    assert r.status_code == 409 and not rows(s, tid) and s.get_review(a)['Status'] == before


def test_words_kept_while_the_agent_worked_do_not_answer_what_it_asks_after(w):
    s, c = w; tid = task(s, 'Renew the plan')
    wid = general.wait_line(s, tid, 'add the date', None, 'f1', ''); q = question(s, c, tid, '09:00')
    assert s.get_review(q)['Status'] == 'pending' and not general.kept_rows(s, tid) and [x['id'] for x in general.waiting_lines(s, tid, shown=True)] == [wid]
    own = general.wait_line(s, tid, 'Basic', None, 'm1'); assert [r['CommentId'] for r in general.kept_rows(s, tid)] == [own], 'his real answer passes it'
    c.post(f'/api/reviews/{q}/decide', json={'verb': 'reject'}); assert [r['CommentId'] for r in general.kept_rows(s, tid)] == [wid, own]


def test_words_passed_on_are_kept_behind_a_strangers_trust(w):
    s, _ = w; tid = task(s, 'Badges')
    with mock.patch('taskuary.origin.keeps_him', return_value={'line': 'You have not trusted Ray yet'}): out = passes(s, tid, 'add the date')
    assert out['held'] and [r['Forward'] for r in rows(s, tid)] == ['']


def test_a_question_and_a_strangers_trust_take_no_reply_of_their_own(w):
    s, c = w; tid = task(s, 'Renew the plan'); question(s, c, tid, '08:00'); assert [d['reply'] for d in read(c)['decisions']] == [None]
