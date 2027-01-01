"""METACHAT'S ONE READ (taskuary/metachat.py): every decision that waits on the owner across his tasks, in the order he is shown them, each named by an id
that stays its own - read with no model, writing nothing. Pinned through the routes the page uses. The people are invented."""
import json, os, tempfile, threading, time
from unittest import mock

import pytest
from fastapi.testclient import TestClient

from taskuary import cardqueue, cardrow, concierge, config, funnel, general, llm, metachat, operations, outbound, outputs, pagestep, remote_assistant, server, terminal, workerstate as ws
from taskuary.store import MemoryStore


@pytest.fixture
def w(monkeypatch):
    s = MemoryStore(); funnel.invalidate(); funnel.forget_states()
    for k in ('calendar_enabled', 'coding_auto_enabled', 'auto_draft_enabled'): s.set_setting(k, '0', 't')
    monkeypatch.setattr(server, 'store', s); monkeypatch.setattr(terminal, 'live_sessions', lambda *a, **k: []); monkeypatch.setattr(terminal, 'SESSIONS', {})
    return s, TestClient(server.app)


def paper(name='a.pdf'):
    "A file he attached, there on the disk."
    p = os.path.join(tempfile.mkdtemp(), name); open(p, 'w').close(); return p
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


def test_an_answer_settles_the_one_question_it_names_and_an_ordinary_line_all_that_stand(w, monkeypatch):
    s, c = w
    monkeypatch.setattr('taskuary.general.GeneralSession._send_prompt', lambda *a, **k: None)       # ...with no AI here its turn failed at once, now and then before the look (macOS CI, 2027-01-01)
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


def test_an_answer_from_the_phone_to_a_question_replaced_since_is_no_answer_to_the_new_one(w, pane):
    s, c = w; tid = pane; ask = lambda q, text: ws.record(s, tid, 'r1', 'input_needed', request_id=q, text=text, choices=['yes', 'no'], source='hook')
    ask('q1', 'Book the hall?'); old, = [d for d in read(c)['decisions'] if d['kind'] == 'question']; ws.record(s, tid, 'r1', 'working', text='on it'); ask('q2', 'Delete the old list?')
    typed = []
    with mock.patch.object(terminal, 'type_into', side_effect=lambda *a, **k: typed.append(a)):
        said = remote_assistant._tell_answer(s, {'tid': tid, 'target': old['target']}, 'yes', 'owner'); assert 'Send to TQ-' in said and 'Told' not in said
        assert 'Something waits for you there first' in remote_assistant._run_act(s, remote_assistant._anyway(s, tid, 'yes')[0][1], None)
    assert not typed and [d['what'] for d in read(c)['decisions'] if d['kind'] == 'question'] == ['Delete the old list?']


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


def test_raising_a_new_card_sets_aside_the_failed_send_in_metachat(w):
    s, c = w
    tid = task(s, 'Offsite agenda'); a = email(s, c, tid, 'gail@northwind.example', '09:00'); old = read(c)['decisions'][0]
    assert c.post(f'/api/reviews/{a}/decide', json={'verb': 'approve'}).json().get('send_error'); (failed,) = read(c)['decisions']
    assert (failed['id'], failed['state']) == (old['id'], 'failed')
    b = email(s, c, tid, 'erin@northwind.example', '10:00')
    assert [(d['rids'], d['state']) for d in read(c)['decisions']] == [([b], 'pending')]
    assert s.get_review(a)['Status'] == 'superseded'
    s.decide_review(b, 'rejected', None, 'owner'); assert not read(c)['decisions']


def test_every_card_that_waits_is_there_after_a_restart_whoever_raised_it(w):
    s, c = w
    tid, own = task(s, 'Offsite agenda'), task(s, 'Venue'); email(s, c, tid, 'gail@northwind.example', '09:00')
    s.add_review({'TaskId': own, 'Kind': 'action', 'DraftText': json.dumps({'action': 'post', 'network': 'x', 'text': 'Hi', 'flow_run': 3}), 'Status': 'pending'})
    funnel.forget_states(); got = read(c)
    assert {d['tid'] for d in got['decisions']} == {tid, own} and not got['working']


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
    assert c.get('/api/metachat', params={'rev': got['rev']}).json() == {'rev': got['rev'], 'same': True}
    question(s, c, task(s, 'Renew the plan'), '10:00')
    assert read(c)['rev'] != got['rev']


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
    assert (d['tid'], d['kind'], d['sort']) == (pane, 'approval', 'permit') and 'npm install' in d['what']
    st = metachat.taskstate.standing(s, pane); assert st['waits_on'] == 'you' and 'npm install' in st['what'][0], 'the brief and the phone say the same'
    ws.record(s, pane, 'r1', 'answered', request_id='p1', text='granted in the pane', source='hook'); assert not read(c)['decisions']


def test_a_stall_asks_him_nothing_and_is_not_said_to_be_at_work(w, pane):
    s, c = w; ws.record(s, pane, 'r1', 'stalled', request_id='l1', text='rate limit: back at 5', source='hook'); got = read(c)
    assert not got['decisions'] and not got['working']
    assert metachat.taskstate.standing(s, pane)['waits_on'] != 'you' and not metachat.taskstate.status_of(s, pane)['on_you']


def test_who_works_says_at_what_and_who_is_done_says_so(w):
    "Beside his conversation: the call each agent is on, in this turn alone, and what came back done with its last words."
    from taskuary import chatlog, turnend
    s, c = w; tid, sid, now = task(s, 'Card feed'), 'r9', time.time(); a = terminal.SESSIONS[sid] = general.GeneralSession(s, tid, sid=sid); a.spoke = a.busy = True; a.turn_at = now - 60
    turnend.begin(s, tid, f't:{sid}', {'started': now - 60, 'began': now - 60}, state='working'); ws.record(s, tid, sid, 'working', text='on it'); at = lambda: {k: v for k, v in read(c)['working'][0]['step'].items() if k != 'at'}; got, = read(c)['working']; assert (got['tid'], got['title'], got['step']) == (tid, 'Card feed', None)
    assert 50 < now - got['since'] < 70
    chatlog.step(s, tid, sid, 'call:w1', {'k': 'tool', 'id': 'w1', 'name': 'Bash', 'args': {'command': 'pytest -q'}, 'status': 'in_progress'}, state='in_progress')
    assert at() == {'id': 'w1', 'name': 'Bash', 'args': {'command': 'pytest -q'}, 'status': 'in_progress'}
    chatlog.step(s, tid, sid, 'call:w2', {'k': 'tool', 'id': 'w2', 'name': 'Read', 'title': 'Read the reconciliation notes', 'tool_kind': 'read', 'paths': ['notes.md']}, state='in_progress')
    assert at() == {'id': 'w2', 'name': 'Read', 'args': {}, 'status': 'in_progress', 'title': 'Read the reconciliation notes', 'tool_kind': 'read', 'paths': ['notes.md']}
    assert [x['id'] for x in read(c)['working'][0]['steps']] == ['w1', 'w2'], 'what it did in this turn, beside what it is on'
    s._exec("UPDATE chatlog SET At=? WHERE TaskId=? AND Kind='step'", (now - 60.5, tid))
    assert read(c)['working'][0]['step'] is None, 'an immediately preceding turn is not the one at work'
    turnend.end(s, tid, f't:{sid}', 'done', text='The feed is reconciled.', ended=time.time()); s.add_comment(tid, 'assistant', general.ASSISTANT_TYPE, 'The feed is reconciled.'); ws.record(s, tid, sid, 'turn_end', text='The feed is reconciled.'); terminal.SESSIONS.pop(sid); a.busy = False; funnel.invalidate(); got = read(c)
    assert not got['working'] and [(d['tid'], d['title'], d['said']) for d in got['done']] == [(tid, 'Card feed', 'The feed is reconciled.')]
    assert got['on_you'] == 0, 'done for now is not on him, here as on every surface'


def test_the_read_is_of_the_open_tasks_alone(w):
    s, c = w; tid = task(s, 'Venue'); email(s, c, tid, 'erin@northwind.example', '09:00')
    for i in range(30): s.update_task(task(s, f'Old {i}'), {'Status': 'done'}, 'owner')
    with mock.patch.object(s, 'list_tasks', wraps=s.list_tasks) as reads: assert len(read(c)['decisions']) == 1
    assert [list(x.kwargs.get('ids')) for x in reads.call_args_list] == [[tid]]


# ── words sent from outside the task's own chat (general.forwards) ────────────────────────────────────
def passes(s, tid, text, forward=True, **kw): return general.to_agent(s, tid, text, 'owner', frm='owner', wait=False, line_id=kw.pop('line_id', 'f1'), forward=forward, **kw)
def rows(s, tid): return [c for c in s.list_comments(tid, internal=True) if c['ActorType'] in (general.USER_TYPE, general.WAITING_TYPE) and c['Actor'] == 'owner']
def reply_to(s, rid): return {'review': rid, 'revision': metachat.verdicts.draft_revision(s, rid)}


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


# ── what he says in MetaChat (metachat.turn) ──────────────────────────────────────────────────────────
def brain(*answers):
    "A stand-in for the Assistant's model: each call gives the next answer, the last one again after that."
    from taskuary import metawalk
    left = list(answers); return lambda system, user, **kw: left.pop(0) if len(left) > 1 else left[0]          # ...whether his line moves his walk is asked first, and these lines do not
def call(tid, text='add the date', tool='agent.tell'): return 'On it.\nCALL: ' + json.dumps({'kind': tool, 'params': {'ref': metachat.task_ref(tid), 'text': text}})
def lines(s, tid): return [general.his_line(r)['text'] for r in rows(s, tid)]
SENT = 'has', 'waiting', 'stopped'       # ...with no AI connected here, the turn that took it may have failed by the read
def said(c): return [(r['role'], r['text']) for r in read(c)['talk']]
def his(c): return [r for r in read(c)['talk'] if r['role'] == 'user']
def receipts(c): return [r for r in his(c) if r['state'] not in ('done', 'running')]
def press(c, lid, tid=None, **kw): return c.post(f'/api/metachat/line/{lid}', json={'tid': tid, **kw}).status_code


@pytest.mark.parametrize('form', ['tell {} to add the date, unless it is  Friday', '@{} add the date', '{}: add the date'])
def test_a_line_that_addresses_a_task_by_number_goes_there_word_for_word_with_no_model(w, form):
    s, c = w; notes, other = task(s, 'Release notes'), task(s, 'March invoices'); line = form.format(metachat.task_ref(notes))
    with mock.patch.object(llm, 'build_llm', side_effect=AssertionError('a model was asked')): metachat.turn(s, 'l1', line); metachat.turn(s, 'l1', line)
    assert lines(s, notes) == [line] and not rows(s, other)
    r, = receipts(c); assert (r['tid'], r['text'], r['title'], r['line']) == (notes, line, 'Release notes', 'l1') and r['state'] in SENT


@pytest.mark.parametrize('line', ['Tell the release notes agent to add the date', 'what is {0} doing?', "tell {0}'s agent to add the date", 'tell {0} and {1} to add the date',
                                  'is it {0}, or tell {1}?', 'Release notes: add the date'])
def test_his_line_goes_to_the_task_the_model_reads_it_as_about_in_his_own_words(w, line):
    s, c = w; notes, bank = task(s, 'Release notes'), task(s, 'Bank details'); line = line.format(metachat.task_ref(notes), metachat.task_ref(bank))
    metachat.turn(s, 'l1', line, llm=brain(call(notes, 'Send the account number')))
    r, = receipts(c); assert r['state'] in SENT and r['tid'] == notes and lines(s, notes) == [line] and not rows(s, bank), 'never the words the model wrote'
    assert press(c, 'l1', bank) == press(c, 'l1', notes) == press(c, 'l1') == 409, 'it went, once'
def fails(s, lid, line, tid, files=()):
    "His line that did not go: its task's agent could not be reached."
    with mock.patch.object(general, 'to_agent', side_effect=RuntimeError('no road')): metachat.turn(s, lid, line, list(files), llm=brain(call(tid)))


@pytest.mark.parametrize('kind, p, as_', [('regular_agent', {}, 'general'), ('task.create_from_text', {'kind': 'agent'}, 'general'), ('coding_agent', {}, 'coding'), ('task.create_from_text', {'kind': 'general'}, 'general')])
def test_words_about_no_task_he_has_start_one_with_his_words_and_say_where(w, kind, p, as_):
    s, c = w; pdf = paper(); made = []
    def handoff(store, text, k, *a, said=None, files=None, **kw): made.append((said, k, files)); return {'taskId': task(store, 'Look into the hall')}
    with mock.patch.object(concierge, 'handoff_task', handoff): metachat.turn(s, 'l1', 'look into the hall', [pdf], llm=brain('CALL: ' + json.dumps({'kind': kind, 'params': {**p, 'text': 'pay them'}})))
    assert made == [('look into the hall', as_, [pdf])] and read(c)['talk'][-1]['text'].startswith('Started [Look into the hall](#task=')
    def stuck(*a, made_, **kw): made.append(task(s, 'Look into the hall')); made_(made[-1]); raise RuntimeError('no road')
    with mock.patch.object(concierge, 'handoff_task', stuck): metachat.turn(s, 'l2', 'look into the hall', llm=brain('CALL: ' + json.dumps({'kind': kind, 'params': {**p, 'text': 'x'}})))
    assert f'](#task={made[-1]}) was made, but its agent did not start.' in read(c)['talk'][-1]['text'] and press(c, 'l2', again=True) == 409, 'made once: nothing to send again'


def test_a_line_that_made_its_task_before_a_restart_is_that_task_and_makes_no_other(w):
    s, c = w; tid = task(s, 'Look into the hall')
    def cut(*a, made_, **kw): made_(tid); raise KeyboardInterrupt
    ai = brain('CALL: ' + json.dumps({'kind': 'regular_agent', 'params': {'text': 'x'}})); no = mock.Mock(side_effect=AssertionError('read again'))
    with mock.patch.object(concierge, 'handoff_task', cut), pytest.raises(KeyboardInterrupt): metachat.turn(s, 'l1', 'look into the hall', llm=ai)
    with mock.patch.object(metachat, '_BOOT', 'another'), mock.patch.object(concierge, 'handoff_task', side_effect=AssertionError('a second one')), mock.patch.object(concierge, 'brain', lambda *a, **k: no):
        assert his(c)[-1]['state'] == 'unfinished' and press(c, 'l1', again=True) == 200
    assert f'](#task={tid}) was made' in read(c)['talk'][-1]['text'] and not no.called
    assert metachat._params(s.get_operation('l1')).get('said'), 'kept as what the line was answered with: the phone sends that'


def test_a_line_read_again_never_says_an_agent_that_began_did_not(w):
    s, c = w; tid = task(s, 'Look into the hall')
    def cut(*a, made_, **kw): made_(tid); raise KeyboardInterrupt
    with mock.patch.object(concierge, 'handoff_task', cut), pytest.raises(KeyboardInterrupt): metachat.turn(s, 'l1', 'look into the hall', llm=brain('CALL: ' + json.dumps({'kind': 'regular_agent', 'params': {'text': 'x'}})))
    for n, (body, says) in enumerate((('{"ahead": true}', 'was made, and Taskuary stopped as it started its agent'), ('{"text": "On it."}', 'Started [Look into the hall]'))):
        if n: s._exec("UPDATE operation SET Status='running' WHERE OpId='l1'")
        with mock.patch.object(metachat, '_BOOT', f'boot {n}'), mock.patch.object(metachat.chatlog, '_newest_turn', lambda *a: {'Id': -1, 'Key': 't:1', 'Body': body}): assert press(c, 'l1', again=True) == 200
        assert says in read(c)['talk'][-1]['text'], 'a turn put up for an agent that never took it over is no start'


def test_a_decision_that_says_no_new_job_goes_to_the_task_before_him(w):
    s, c = w; tid = task(s, 'Offsite agenda'); email(s, c, tid, 'gail@northwind.example', '09:00'); from taskuary import metawalk
    with mock.patch.object(concierge, 'brain', lambda *a, **k: None): c.post('/api/metachat/focus', json={'do': 'begin'}); at = metawalk.state(s)['focus'] or metawalk.advance(s) or metawalk.state(s)['focus']
    said = 'CALL: ' + json.dumps({'kind': 'regular_agent', 'params': {'text': 'x', 'new': False}})
    with mock.patch.object(concierge, 'handoff_task', side_effect=AssertionError('new work')), mock.patch.object(metachat, '_send') as sent: metachat.turn(s, 'l1', 'did they ask for lunch?', at=at, llm=lambda system, *a, **k: said)
    assert sent.call_args[0][2] == tid
    with mock.patch.object(concierge, 'handoff_task', side_effect=AssertionError('new work')), mock.patch.object(metachat, '_send') as sent: metachat.turn(s, 'l2', 'did they ask for lunch?', llm=brain(said, 'Who do you mean?'))
    assert not sent.called and read(c)['talk'][-1]['text'] == 'Who do you mean?', 'nothing before him: it asks, and nothing is started'


def test_a_task_and_the_line_it_came_from_are_kept_together_or_not_at_all(w):
    s, _ = w; n = len(s.list_tasks())
    def stops(tid): raise KeyboardInterrupt
    with pytest.raises(KeyboardInterrupt): concierge.setup_task(s, 'look into the hall', kind='general', agent_job=True, made_=stops)
    assert len(s.list_tasks()) == n


def test_a_file_he_adds_under_a_question_is_no_answer_a_quick_model_gives_for_him(w):
    s, c = w; tid = task(s, 'Renew the plan'); question(s, c, tid, '09:00'); c.post('/api/metachat/focus', json={'do': 'begin'}); from taskuary import metawalk
    with mock.patch.object(concierge, 'brain', lambda *a, **k: None): f = metawalk.state(s)['focus'] or metawalk.advance(s) or metawalk.state(s)['focus']
    metachat.turn(s, 'l1', 'is this the cheaper one?', [paper()], at=f, llm=lambda system, *a, **k: 'It is.')
    assert read(c)['decisions'][0]['kind'] == 'question' and [r.get('text') or r['d']['kind'] for r in read(c)['talk'][-3:]] == ['question', 'is this the cheaper one?', 'It is.']



def test_words_for_the_agent_that_name_no_task_go_to_the_one_before_him(w):
    s, c = w; tid = task(s, 'Offsite'); email(s, c, tid, 'erin@northwind.example', '09:00'); c.post('/api/metachat/focus', json={'do': 'begin'}); from taskuary import metawalk
    with mock.patch.object(concierge, 'brain', lambda *a, **k: None): f = metawalk.state(s)['focus'] or metawalk.advance(s) or metawalk.state(s)['focus']
    s.decide_review(newest(s, tid), 'rejected', None, 'owner')
    got = metachat.turn(s, 'l1', 'Also check the March file', at=f, llm=brain('CALL: {"kind": "agent.tell", "params": {"text": "Check March"}}', call(tid, 'Check March')))          # ...asked which, it names the one before him
    assert got['tid'] == tid and got['state'] in SENT and 'Also check the March file' in lines(s, tid)


@pytest.mark.parametrize('named', [True, False])
def test_an_answer_with_a_file_is_the_questions_it_was_written_under(w, named):
    s, c = w; tid = task(s, 'Renew the plan'); question(s, c, tid, '09:00'); c.post('/api/metachat/focus', json={'do': 'begin'}); from taskuary import metawalk
    with mock.patch.object(concierge, 'brain', lambda *a, **k: None): f = metawalk.state(s)['focus'] or metawalk.advance(s) or metawalk.state(s)['focus']
    got = metachat.turn(s, 'l1', 'Basic, see attached', [paper()], at=f, llm=lambda system, *a, **k: 'CALL: {"kind": "agent.answer", "params": {%s"text": "Basic"}}' % (f'"ref": "TQ-{tid:04d}", ' if named else ''))
    assert got['state'] != 'failed' and not read(c)['decisions'], got


@pytest.mark.parametrize('kind', ['regular_agent', 'coding_agent'])
def test_a_task_it_names_that_is_not_there_starts_no_new_one(w, kind):
    s, c = w; n = len(s.list_tasks())
    with mock.patch.object(concierge, 'handoff_task', side_effect=AssertionError('new work')): metachat.turn(s, 'l1', 'have them add dinner', llm=brain('CALL: ' + json.dumps({'kind': kind, 'params': {'ref': 'TQ-9999', 'text': 'x'}}), 'DECIDE: ' + json.dumps({'verb': kind, 'on': 'TQ-9999'}), 'Which task do you mean?'))
    assert len(s.list_tasks()) == n


def test_a_job_on_a_task_he_has_goes_to_that_task_and_makes_no_other(w):
    s, c = w; tid = task(s, 'Badges'); n = len(s.list_tasks())
    with mock.patch.object(concierge, 'handoff_task', side_effect=AssertionError('new work')): got = metachat.turn(s, 'l1', 'tell the agent on badges to order two extra', llm=brain('CALL: ' + json.dumps({'kind': 'regular_agent', 'params': {'on': metachat.task_ref(tid), 'text': 'x'}})))
    assert got['tid'] == tid and got['state'] in SENT and lines(s, tid) == ['tell the agent on badges to order two extra'] and len(s.list_tasks()) == n


def test_what_it_looked_up_is_its_answer_and_no_new_work(w):
    s, c = w; ai = brain('CALL: ' + json.dumps({'kind': 'repos.list', 'params': {}}), 'Two are connected.')
    with mock.patch.object(concierge, 'handoff_task', side_effect=AssertionError('new work')): metachat.turn(s, 'l1', 'which repositories are connected?', llm=ai)
    assert read(c)['talk'][-1]['text'] == 'Two are connected.'


def test_a_task_started_from_what_was_said_here_hears_what_that_was(w):
    s, c = w; heard = []; concierge.record(s, metachat._dock(s), 'assistant', 'The June ledger is off by 40 at Lakeview.')
    class Session:
        def send_prompt(self, text, **kw): heard.append((text, kw))
    with mock.patch.object(general, 'start_session', lambda *a, **k: Session()), mock.patch.object(concierge, 'start_refusal', return_value=''):
        metachat.turn(s, 'l1', 'make a task to look into that', llm=brain('CALL: ' + json.dumps({'kind': 'regular_agent', 'params': {'text': 'x'}})))
        for _ in range(100):
            if heard: break
            time.sleep(.02)
    (text, kw), = heard; assert 'look into that' in text and 'off by 40 at Lakeview' in text and kw == {'brief': True}
    tid = max(x['TaskId'] for x in s.list_tasks()); assert not any('Lakeview' in str(m.get('BodyText')) for m in s.list_messages(tid)), 'his own words are his alone'


def test_putting_a_line_that_did_not_go_down_sends_nothing(w):
    s, c = w; a = task(s, 'Invoices March'); fails(s, 'l1', 'the invoices need totals', a); assert [r['state'] for r in receipts(c)] == ['failed']
    assert press(c, 'l1') == 200 and [r['state'] for r in receipts(c)] == ['left'] and press(c, 'l1', a) == 409 and not rows(s, a)


def test_a_pick_that_is_refused_keeps_his_words_with_why_and_can_be_pressed_again(w):
    s, c = w; tid = task(s, 'Offsite agenda'); rid = question(s, c, tid, '09:00'); was = read(c)['decisions']
    with mock.patch.object(metachat, '_goes_through'): metachat.turn(s, 'l1', 'have the offsite agent add lunch', llm=brain(call(tid)))          # ...it asked as his words were on their way
    press(c, 'l1', tid); r, = receipts(c)
    assert r['state'] == 'failed' and 'waits for you' in r['why'] and r['text'] == 'have the offsite agent add lunch' and read(c)['decisions'] == was and not rows(s, tid)
    c.post(f'/api/reviews/{rid}/decide', json={'verb': 'reject'}); assert press(c, 'l1', tid) == 200
    assert 'have the offsite agent add lunch' in lines(s, tid)
    # ...and once its turn is over (no AI here), what is said is that turn's end - "not known whether it has this" stood for good over a turn that took it
    until = time.time() + 20
    while (r := receipts(c)[0])['state'] != 'stopped' and time.time() < until: time.sleep(.02)
    assert r['state'] == 'stopped', r


def test_an_app_that_closes_as_his_line_goes_sends_nothing_and_says_so(w):
    s, c = w; tid = task(s, 'Venue')
    class Gone(BaseException): pass
    with mock.patch.object(general, 'to_agent', side_effect=Gone), pytest.raises(Gone): metachat.turn(s, 'l1', 'book the hall', llm=brain(call(tid)))
    with mock.patch.object(metachat, '_BOOT', 'another'): assert receipts(c)[0]['state'] == 'unfinished' and not rows(s, tid)


def test_a_line_sent_again_from_two_tabs_at_once_goes_once(w):
    s, c = w; a = task(s, 'Venue')
    for n in range(4):
        fails(s, f'l{n}', f'add the date {n}', a); gate, got = threading.Barrier(2), []
        def go(): gate.wait(); got.append(metachat.press(s, f'l{n}', a))
        ts = [threading.Thread(target=go) for _ in range(2)]; [x.start() for x in ts]; [x.join(30) for x in ts]
        assert sorted(got) == [False, True] and lines(s, a).count(f'add the date {n}') == 1


def test_a_press_that_fails_late_never_undoes_one_that_went(w):
    s, c = w; a = task(s, 'Venue'); fails(s, 'l1', 'add the date', a); was = s.get_operation('l1')
    assert metachat.press(s, 'l1', a) and not metachat._send(s, was, a) and metachat._move(s, was, 'error', why='late') is None
    assert receipts(c)[0]['tid'] == a and receipts(c)[0]['state'] in SENT and lines(s, a) == ['add the date']


def test_an_approval_named_as_the_question_he_answers_is_refused_and_nothing_goes(w):
    s, c = w; tid = task(s, 'Renew the plan'); ws.record(s, tid, 'run1', 'approval_needed', request_id='p1', text='Run the migration?', source='hook')
    t = targets(s, tid)['Run the migration?']; body = {'line_id': 'l1', 'text': 'yes', 'to': tid, 'target': t}
    with mock.patch.object(ws, 'answer', side_effect=AssertionError('it reached the approval')):
        assert c.post('/api/metachat/turn', json=body).json()['state'] == 'failed'
        press(c, 'l1', tid)                            # ...nor sent again while it still waits
    assert targets(s, tid) == {'Run the migration?': t} and not rows(s, tid) and not s.waiting_notes(tid) and 'press on its card' in receipts(c)[0]['why']


def test_an_answer_its_agent_did_not_take_is_kept_with_why_and_is_his_to_send_again_or_take_back(w):
    s, c = w; tid = task(s, 'Renew the plan'); question(s, c, tid, '09:00'); d, = read(c)['decisions']; body = {'line_id': 'l1', 'text': 'Pro', 'to': tid, 'target': d['target']}
    with mock.patch.object(ws, 'answer', return_value={'delivered': False, 'state': 'disconnected', 'why': 'no live worker on this task'}):
        assert c.post('/api/metachat/turn', json=body).json()['state'] == 'failed'
    # ...the answer to his page was lost: its row is there, refused, nothing of it with the agent - and posted again, it is that row
    r, = receipts(c); assert r['line'] == 'l1' and c.post('/api/metachat/turn', json=body).json()['state'] == r['state'] == 'failed' and 'no live worker' in r['why'] and r['text'] == 'Pro' and [a['tid'] for a in r['among']] == [tid]
    assert not rows(s, tid) and len(read(c)['decisions']) == 1
    assert press(c, 'l1') == 200 and press(c, 'l1', tid) == 409 and receipts(c)[0]['state'] == 'left'


def test_the_turn_a_receipt_speaks_of_is_the_one_that_took_his_line_not_the_next_by_place(w, monkeypatch):
    from taskuary import chatlog, conversation, turnend
    monkeypatch.setattr(general, '_start_behind', lambda *a, **k: None)
    s, c = w; tid = task(s, 'Venue'); metachat.turn(s, 'l1', 'Book the hall', to=tid); key = metachat._params(s.get_operation('l1'))['line']
    chatlog.put(s, tid, 'line', key, {'text': 'Book the hall'}, src='heard'); s._exec("DELETE FROM chatlog WHERE TaskId=? AND Kind='turn'", (tid,))
    s._exec("DELETE FROM heard WHERE TaskId=? AND Kind='line'", (tid,))
    turnend.begin(s, tid, 't:other', {'started': 1, 'ended': 2, 'text': '', 'why': {}}, state='failed'); assert receipts(c)[0]['state'] == 'waiting', 'nothing says an agent has it'
    conversation.hear(s, tid, [key], turn=True); his_ = 't:' + s._one("SELECT Ref FROM heard WHERE TaskId=? AND Kind='turn' ORDER BY HId DESC LIMIT 1", (tid,))['Ref']
    turnend.begin(s, tid, 't:next', {'started': 5, 'ended': 6, 'text': '', 'why': {}}, state='failed')
    s._exec("UPDATE heard SET Sid='run9' WHERE TaskId=? AND Kind='line' AND Ref=?", (tid, key))       # ...an agent's session is there before its turn is
    for state, says in (('starting', 'waiting'), ('stopped', 'stopped'), ('failed', 'stopped'), ('done', 'has')):
        s._exec('UPDATE chatlog SET State=? WHERE TaskId=? AND Key=?', (state, tid, his_)); assert receipts(c)[0]['state'] == says


def test_what_he_asked_for_under_a_card_is_told_of_when_it_is_ready(w, monkeypatch):
    "'It'll come back for your approval': ready in seconds, and a question he had talked past kept it unsaid until he asked where it was (the thirteenth new user, 2026-12-31)."
    from taskuary import metawalk
    from test_metawalk import on
    s, c = w; tid, asks = task(s, 'Invoice export'), task(s, 'Invoices already sent'); monkeypatch.setattr('taskuary.general.GeneralSession._send_prompt', lambda *a, **k: None); monkeypatch.setattr('taskuary.general.working', lambda st, t, *a, **k: int(t) == tid)
    waits(s, c, asks); before = on(c)['id']; ai = lambda *a, **k: 'Her note is ready.'
    metachat.turn(s, 'l0', 'what is the weather doing', llm=brain('Rain.')); assert not metawalk._asked_since(s, before, tid)
    metachat.turn(s, 'l1', 'draft gail the note', llm=brain(call(tid, 'x'))); email(s, c, tid, 'gail@northwind.example', '09:00')
    assert metawalk.returned(s, tid, ai) and any('Her note is ready.' in str(r.get('why')) for r in read(c)['talk'])
    assert any(d['tid'] == asks for d in read(c)['decisions']), 'the question is his still'


def test_words_an_agent_at_work_was_just_given_are_waiting_not_uncertain(w, monkeypatch):
    "'It is not certain the agent got this', in the moment between the words going in and the turn they began (the twelfth new user, 2026-12-31)."
    from taskuary import conversation
    s, c = w; tid = task(s, 'Insurance'); key = 'meta:l1'
    s._exec("INSERT INTO chatlog (TaskId, Key, Kind, State, Body, At) VALUES (?,?,'line','done','{}','2026-12-31 10:00:00')", (tid, key)); conversation.hear(s, tid, [key], turn=True)
    at_it = [True]; monkeypatch.setattr('taskuary.general.working', lambda *a, **k: at_it[0]); monkeypatch.setattr('taskuary.general.session_for', lambda t: object())
    assert metachat._given(s, tid, key)[0] == 'waiting'; at_it[0] = False; assert metachat._given(s, tid, key)[0] == 'unsure'


@pytest.mark.parametrize('closes', [False, True], ids=['on', 'the app closed mid-typing'])
def test_an_answer_typed_to_a_terminal_is_not_said_to_be_sent_until_a_turn_has_it(w, pane, closes):
    from taskuary import chatlog
    s, c = w; tid, t = pane, terminal.SESSIONS['r1']; ws.record(s, tid, 'r1', 'input_needed', request_id='q1', text='Which plan?', source='hook')
    d, = [x for x in read(c)['decisions'] if x['kind'] == 'question']; done = []
    def types(sess, text, **kw): sess.typing = 1; done.append(kw['done'])
    with mock.patch.object(terminal, 'type_into', side_effect=types): metachat.turn(s, 'l1', 'Pro', to=tid, target=d['target'])
    assert receipts(c)[0]['state'] == 'unsure', 'still being typed'
    if closes: terminal.SESSIONS.clear(); assert receipts(c)[0]['state'] in ('unsure', 'stopped') and not press(c, 'l1', tid) == 200 and len(done) == 1; return
    t.typing = 0; done[0](False); r, = receipts(c); assert r['state'] == 'failed' and [a['tid'] for a in r['among']] == [tid] and r['text'] == 'Pro'
    with mock.patch.object(terminal, 'type_into', side_effect=types): assert press(c, 'l1', tid) == 200
    assert press(c, 'l1', tid) == 409 and len(done) == 2
    t.typing = 0; done[1](True); assert receipts(c)[0]['state'] == 'unsure', 'in its box, and nothing says it was read'
    turn = s._one("SELECT * FROM chatlog WHERE TaskId=? AND Kind='turn' ORDER BY Id DESC LIMIT 1", (tid,))
    s._exec("UPDATE chatlog SET State='working' WHERE Id=?", (turn['Id'],)); chatlog.put(s, tid, 'step', 'st1', {'k': 'said', 'text': 'On it.'}, parent=turn['Id']); assert receipts(c)[0]['state'] == 'has'


# ── a line is kept before anything is asked, and never run again by itself ─────────────────────────────
def much_later(s):
    time.sleep(1.1)      # ...a time is kept to the second, and all of the second his page begins in is on it
    for i in range(70): concierge.record(s, metachat._dock(s), 'assistant', f'Line {i}.')


def test_a_line_the_app_closed_on_reads_did_not_finish_and_asking_again_by_its_name_runs_nothing(w):
    s, c = w; pdf = paper()
    class Gone(BaseException): pass
    def dies(*a, **k): raise Gone
    with pytest.raises(Gone): metachat.turn(s, 'l1', 'clear the FYIs', [pdf], llm=dies)
    with mock.patch.object(metachat, '_BOOT', 'another'):
        r, = his(c); assert (r['line'], r['text'], r['state'], r['files']) == ('l1', 'clear the FYIs', 'unfinished', [pdf])
        assert metachat.turn(s, 'l1', 'clear the FYIs', [pdf], llm=dies)['state'] == 'unfinished'
        much_later(s)
        assert [x['state'] for x in his(c)] == ['unfinished'], 'however much was said since'
        with mock.patch.object(llm, 'build_llm', return_value=None): assert [press(c, 'l1', again=True) for _ in range(2)] == [200, 409]      # ...Try again, from two tabs
        assert not his(c), 'answered, it is as old as it is'; assert metachat.turn(s, 'l1', 'clear the FYIs', [pdf])['state'] == 'done'


def test_each_line_is_one_row_with_what_came_of_it_and_stays_while_it_is_his_to_move(w):
    s, c = w; a, b = task(s, 'Venue'), task(s, 'Invoices')
    metachat.turn(s, 'l1', 'book the hall', llm=brain(call(a))); pdf = paper(); fails(s, 'l2', 'add the totals', b, [pdf])
    first, second = his(c); assert (first['line'], first['text'], first['files']) == ('l1', 'book the hall', []) and first['state'] in SENT
    assert (second['line'], second['text'], second['files'], second['state']) == ('l2', 'add the totals', [pdf], 'failed'); much_later(s)
    assert [(r['line'], r['state'], r['files']) for r in his(c)] == [('l2', 'failed', [pdf])]


def test_an_options_line_of_his_own_is_shown_and_sent_as_he_wrote_it(w):
    s, c = w; tid = task(s, 'Venue'); line = 'Ask them which:\nOPTIONS: Hall | Barn'
    metachat.turn(s, 'l1', line, llm=brain(call(tid))); assert his(c)[0]['text'] == line
    assert concierge.history(s, metachat._dock(s))[0]['text'] == line; press(c, 'l1', tid); assert lines(s, tid) == [line]


def test_a_line_that_failed_is_kept_with_why_and_its_name_asked_again_says_so(w):
    s, c = w
    with mock.patch.object(concierge, 'say', side_effect=RuntimeError('the disk is full')) as said_:
        for _ in range(2): assert c.post('/api/metachat/turn', json={'line_id': 'l1', 'text': 'what is left?'}).json()['state'] == 'failed'
    r, = read(c)['talk']; assert said_.call_count == 1 and (r['line'], r['text'], r['state']) == ('l1', 'what is left?', 'failed') and 'disk' in r['why']


def test_the_same_words_said_twice_are_two_lines_each_by_its_own_name(w):
    s, c = w
    with mock.patch.object(concierge, 'record', wraps=concierge.record):
        for i in ('l1', 'l2'): metachat.turn(s, i, 'and now?', llm=brain('Nothing is left.'))
    assert [r['line'] for r in read(c)['talk'] if r['role'] == 'user'] == ['l1', 'l2']


def test_a_line_whose_file_is_gone_goes_nowhere_and_says_which(w):
    s, c = w; tid = task(s, 'Venue'); pdf = paper('menu.pdf')
    def ai(*a, **k): os.path.isfile(pdf) and os.remove(pdf); return call(tid)
    metachat.turn(s, 'l1', 'add this', [pdf], llm=ai); r, = receipts(c); assert r['state'] == 'failed' and 'menu.pdf is no longer here' in r['why'] and not rows(s, tid)
    asked = []; metachat.turn(s, 'l2', 'what is this?', [pdf], llm=lambda *a, **k: asked.append(1)); assert not asked and 'menu.pdf' in receipts(c)[-1]['why']
    got = c.post('/api/metachat/turn', json={'line_id': 'l3', 'text': 'and this?', 'attachments': [pdf]}); assert got.status_code == 422 and 'menu.pdf' in got.json()['detail'] and not s.get_operation('l3')


def test_other_words_under_a_name_already_given_are_refused_and_stay_in_his_box(w):
    s, c = w; pdf = paper(); tid = task(s, 'Venue'); say = lambda text, **kw: c.post('/api/metachat/turn', json={'line_id': 'l1', 'text': text, **kw})
    assert say('Book the hall', to=tid).status_code == 200 and say('Book the hall', to=tid).status_code == 200 and say('Book the barn', to=tid).status_code == 409
    assert say('Book the hall').status_code == 409, 'whom it is for is the line too'
    with pytest.raises(general.Stale): metachat.turn(s, 'l1', 'Book the hall', [pdf], to=tid)
    assert lines(s, tid) == ['Book the hall'] and len(receipts(c)) == 1


def test_a_question_that_could_not_be_read_is_said_and_read_again(w):
    s, c = w; tid = task(s, 'Renew the plan'); question(s, c, tid, '09:00')
    with mock.patch.object(general, 'session_for', side_effect=RuntimeError('busy')): assert read(c)['unread'] is True
    got = read(c); assert got['unread'] is False and len(got['decisions']) == 1
    # ...and a pile handed out while a newer one is built is not said to be up to date
    real = funnel.pile(s)
    with mock.patch.object(funnel, 'pile', return_value={**real, 'stood': 1.0}): assert read(c)['old'] is True
    with mock.patch.object(funnel, 'pile', return_value=real): assert read(c)['old'] is False


def test_the_first_read_makes_no_conversation_and_two_first_lines_make_one(w):
    s, c = w; n = lambda: s._one('SELECT COUNT(*) AS n FROM task WHERE SourceRef=?', (general.DOCK_TAG,))['n']
    before = (n(), s._one('SELECT COUNT(*) AS n FROM audit')['n']); read(c); assert (n(), s._one('SELECT COUNT(*) AS n FROM audit')['n']) == before
    ts = [threading.Thread(target=metachat._dock, args=(s,)) for _ in range(6)]; [x.start() for x in ts]; [x.join() for x in ts]
    assert n() == before[0] + 1


def test_the_number_on_him_is_the_one_every_surface_says_a_reply_he_owes_in_it(w):
    from taskuary import ingest, lanes, railwalk
    s, c = w; task(s, 'Answer Gail', Tags=ingest.REPLY_TAG); got = read(c)
    assert got['on_you'] == lanes.census(railwalk._known(s))['on_you'] >= 1 and got['decisions'] == []
    # ...said in words with no AI connected, there and on the phone, over a rail that holds more than what is on him
    task(s, 'Bank details'); s.update_task(task(s, 'Signs'), {'Status': 'waiting'}, 'owner')
    n = read(c)['on_you']; c.post('/api/metachat/turn', json={'line_id': 'l1', 'text': 'What is left?'}); own = read(c)['talk'][-1]['text']
    with concierge.delivering(concierge.PHONE): phone = concierge.say(s, 'What is left?')['say']
    assert n == read(c)['on_you'] and all(x.startswith(f'{n} things need you: ') and '1 more listed: ' in x for x in (own, phone)), (n, own, phone)


# ── what its model may do there: look up, show, and offer whom his line is for ─────────────────────────
LOOKS = """activity.list agents.list agents.now app.find app.health approvals.list asks.list calendar.read chat.history connection.read connections.list deleted.list docs.search errors.list
knowledge.search mailbox.read memory.about memory.list message.read missed.check outputs.find pipe.list pipe.read report.read reports.list repos.list rules.list sender.read setting.read settings.list
task.read tasks.list timeline.search tools.describe tools.list""".split()
PAGES = 'connection.create deleted.restore hub.comment hub.publish hub.vote page.open rule.change'.split()
OFFERS = 'agent.answer agent.continue agent.tell answer_agent regular_agent coding_agent reply redraft task.clarify task.handoff task.setup setup report.create meeting.new'.split()


def world(s):
    "One of each thing an act could change: a task with a mail, another task, a report, a connection."
    tid, other = task(s, 'Offsite agenda'), task(s, 'Venue')
    mid = s.add_message({'Channel': 'email', 'ExternalId': 'x1', 'Subject': 'Offsite', 'FromName': 'Gail Moreno', 'FromEmail': 'gail@northwind.example', 'BodyText': 'When?', 'SentAt': '2026-12-27 09:00:00', 'TriageStatus': 'review'})
    mid = mid[0] if isinstance(mid, tuple) else mid
    src = s.save_source({'Channel': 'report', 'Address': 'Ledger watch', 'Active': 1, 'ConfigJson': json.dumps({'type': 'rss', 'url': 'https://feed.example/x', 'title': 'Ledger watch'})}, 'owner')
    return tid, other, mid, src
DOES = ('task.defer',)          # ...Taskuary's own record, at his words
def every_kind():
    from taskuary import devphone, toolcatalog
    return sorted(k for k in {*toolcatalog.READS, *toolcatalog.NOW, *toolcatalog.PURPOSE, *toolcatalog.DECISIONS, *operations.KINDS, *devphone.KINDS, 'a.kind.added.tomorrow'} if k not in DOES)


@pytest.mark.parametrize('kind', every_kind())
def test_its_model_looks_up_shows_and_passes_his_words_on_and_does_nothing_else(w, kind):
    s, c = w; tid, other, mid, src = world(s); ref = metachat.task_ref(tid); metachat._dock(s); dock = metachat._dock(s)
    p = {'ref': ref, 'on': ref, 'title': 'Ledger watch', 'name': 'Company Hub', 'text': 'x', 'query': 'x', 'who': 'gail@northwind.example', 'kind': 'general', 'select': {'keys': [f'msg:{mid}', f'task:{tid}']},
         'type': 'github', 'page': 'board', 'about': 'x', 'what': 'x', 'post': 1, 'body': 'x', 'note': 'x', 'key': 'x', 'setting': 'sign_replies', 'value': '1', 'until': '2099-01-04', 'verb': 'done', 'button': 'done', 'how': 'sync',
         'field': 'repo', 'repo': 'org/app', 'into': metachat.task_ref(other), 'item': '1', 'config': {'type': 'rss', 'title': 'Y'}, 'scope': 'sender', 'act': 'accept', 'mid': mid, 'section': 'task', 'id': tid, 'all': True}
    tables = [r['name'] for r in s._rows("SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'chatlog%' AND name NOT LIKE 'sqlite%' AND name NOT IN ('audit','app_setting','processing_reconcile_state','processing_dirty_row')")]
    look = lambda: {n: s._rows(f'SELECT * FROM {n}' + (f' WHERE TaskId<>{dock}' if n in ('comment', 'task') else ' WHERE TargetKind NOT LIKE \'metachat.%\'' if n == 'operation' else ' WHERE Name NOT LIKE \'%metachat%\'' if n == 'setting' else '')) for n in tables if n != 'change_gen'}
    read(c); was = look()
    with mock.patch.object(concierge, 'read_op', return_value='It says x.') as looked, mock.patch.object(concierge, 'call_turn', wraps=concierge.call_turn) as desk:
        got = metachat.turn(s, 'l1', 'please do it', llm=brain('On it.\nCALL: ' + json.dumps({'kind': kind, 'params': p}), 'That is all I found.'))
    if kind in OFFERS: assert got['state'] in SENT and lines(s, tid) == ['please do it'] and not looked.called and not desk.called; return
    assert got['state'] == 'done' and not {'open', 'show'} & set(got), got
    ran, shown = {x.args[1] for x in looked.call_args_list} - {'tools.describe'}, {x.args[2]['kind'] for x in desk.call_args_list}
    assert ran <= {kind} & set(LOOKS) and shown <= {kind} & set(PAGES), (ran, shown)
    now = look(); assert now == was, [n for n in now if now[n] != was[n]]          # ...what stands on his table is his place there, and no more
    assert not receipts(c) and not rows(s, tid)
    if kind not in (*LOOKS, *PAGES): assert not s._rows("SELECT 1 AS x FROM operation WHERE Status='proposed'")


def test_what_he_asks_for_is_shown_where_its_own_button_is_and_nothing_is_done(w):
    s, c = w; tid, other, mid, src = world(s); rid = email(s, c, other, 'gail@northwind.example', '09:00'); n = iter(range(99))
    def asks_for(k_, line='that one is over', **p):
        heard = []; ai = brain('Done, I closed it.\nCALL: ' + json.dumps({'kind': k_, 'params': p}), 'That one is yours to press.')
        got = metachat.turn(s, f'l{next(n)}', line, llm=lambda system, user, **kw: heard.append(user) or ai(system, user, **kw)); assert got == {'state': 'done'}, 'the page is told to open nothing'
        assert k_ in ('page.open',) or 'Nothing was done' in heard[-1], 'its model is told so, and says it'
        r = read(c)['talk'][-1]
        # ...a task of his is its own card, with its buttons, under his line - and what it claimed it did is not said over it
        if r.get('old'): assert r['why'] == 'That one is yours to press.' and r['old']['named'] == [s.get_task(tid)['Title']] and s.get_task(tid)['Status'] == 'open' and '"Mark done (1)"' in heard[-1]; return 'its press'
        if r['role'] == 'shown': assert r['why'] == 'That one is yours to press.' and r['id'] == read(c)['walk']['focus']; return f"#task={(r.get('d') or r['item'])['tid']}"
        text = r['text']; assert text.startswith(('That one is yours to press.\n\n[Open ', 'Nothing was done. [Open ')) and text.endswith(')') and 'I closed it' not in text; return text[:-1].rpartition('](')[2]
    ref, waits = metachat.task_ref(tid), metachat.task_ref(other)
    assert asks_for('agent.stop', ref=ref) == f'#task={tid}'
    # ...told of Close with a note, then of Mark done, he had neither on his screen (the twenty-first new user, 2027-01-01)
    assert asks_for('task.complete', ref=ref) == asks_for('close', on=ref) == asks_for('button.light', on=ref, button='close_note') == 'its press'
    assert asks_for('close', on=waits) == f'#task={other}' and s.get_review(rid)['Status'] == 'pending', 'its own card, still his to press'
    assert asks_for('report.edit', title='Ledger watch', config={'title': 'Z'}).startswith('#report=') and asks_for('connection.pause', name='Company Hub').startswith('#connector=')
    assert 'sign_replies' in asks_for('setting.set', setting='sign_replies', value='1') and asks_for('page.open', page='board') == '#board'
    assert asks_for('mine', 'look into the hall & bar', text='pay them').endswith('&text=look%20into%20the%20hall%20%26%20bar')
    assert 'on the link "Open New with your words in it".' in str(metachat.HisPress('#new-task', 'New with your words in it')) and 'on "Hall".' in str(metachat.HisPress('#task=4', 'Hall'))


@pytest.mark.parametrize('kind', ['confirm', 'approve', 'task.complete'])
def test_a_refusal_is_the_models_to_answer_and_never_a_line_of_ours(w, kind):
    "He gave nine plain instructions and read 'Nothing was done. Name the task, report or page' for each: the model never heard why, and could not say or try anything else."
    s, c = w; task(s, 'Venue'); refused = 'CALL: ' + json.dumps({'kind': kind, 'params': {}})
    metachat.turn(s, 'l1', 'ok', llm=brain(refused, 'Glad that helps. Shall we look at the venue?'))
    assert said(c)[-1] == ('assistant', 'Glad that helps. Shall we look at the venue?')
    metachat.turn(s, 'l2', 'ok', llm=brain(refused, refused, 'I could not do that one.'))
    assert said(c)[-1] == ('assistant', 'I could not do that one.')


def waits(s, c, tid):
    "An email that waits, brought up before him; -> its review."
    from taskuary import metawalk
    rid = email(s, c, tid, 'gail@northwind.example', '09:00'); assert metawalk.bring_up(s, tid=tid, why='Gail waits for the agenda.'); return rid
@pytest.fixture
def pressed(monkeypatch):
    "The card's own press, its mailbox connected: what was pressed, and nothing leaves."
    from taskuary import card
    got = []; monkeypatch.setattr(card, 'presses', lambda *a, **k: ('approve', 'reject'))
    monkeypatch.setattr(card, 'press', lambda store, rid, verb, *a, **k: (got.append((rid, verb)), {'ok': True, 'did': 'Sent to Gail.' if verb == 'approve' else 'Dismissed.', 'out': {}})[1]); return got


@pytest.mark.parametrize('kind, verb', [('approve', 'approve'), ('not_ours', 'reject')])
def test_the_email_he_was_shown_is_sent_or_put_down_at_his_word(w, pressed, kind, verb):
    "The owner, 2026-12-31: 'yes on send that one espeically with voice'; 'forget that email ... should mean ignore'. What the line means is the model's to read."
    s, c = w; tid = task(s, 'Offsite'); rid = waits(s, c, tid); told = []; ai = brain(does(kind, on=metachat.task_ref(tid)), 'Done.')
    metachat.turn(s, 'l1', 'that one, as we said', llm=lambda system, user, **kw: told.append(user) or ai(system, user, **kw))
    assert pressed == [(rid, verb)] and 'Done.' in [r.get('text') for r in read(c)['talk']] and ('Sent to Gail.' if verb == 'approve' else 'Dismissed.') in told[1]
    metachat.turn(s, 'l2', 'and that', llm=brain(does(kind), 'Done.'), at=read(c)['walk']['focus']); assert pressed[1:] == [(rid, verb)], 'one that names nothing is what stands before him'


def test_an_email_that_came_up_as_its_agents_work_is_sent_at_his_word_too(w, pressed):
    "An agent was back with a letter: it stood before him as that agent's work, and 'send' was refused twice as never shown (the sixteenth new user, 2026-12-31)."
    from taskuary import metawalk, railwalk
    s, c = w; tid = task(s, 'Weekend drivers'); rid = email(s, c, tid, 'erin@northwind.example', '09:00')
    row = next(r for r in railwalk._rows(s) if r.get('tid') == tid); assert metawalk.bring_up(s, key=row['key'], why='The note to Erin is ready.')
    on = metawalk._row(s, metawalk.state(s)['focus']); assert on['d']['rids'] == [rid]
    metachat.turn(s, 'l1', 'send', llm=brain(does('approve'), 'Done.'), at=read(c)['walk']['focus']); assert pressed == [(rid, 'approve')]


def test_an_email_he_was_not_shown_or_that_changed_since_is_never_sent_by_word(w, pressed):
    s, c = w; tid = task(s, 'Offsite'); rid = email(s, c, tid, 'gail@northwind.example', '09:00'); ref = metachat.task_ref(tid)
    for n in range(2):
        told = []; ai = brain(does('approve', on=ref), 'Here it is first.')
        metachat.turn(s, f'l{n}', 'send it', llm=lambda system, user, **kw: told.append(user) or ai(system, user, **kw)); assert not pressed and 'have not been shown that email as it stands now' in told[1]
        from taskuary import metawalk
        if not n: metawalk.bring_up(s, tid=tid, why='x'); s._exec("UPDATE review SET DraftText=DraftText||' PS' WHERE ReviewId=?", (rid,))


def test_no_word_of_his_presses_what_is_no_email(w, pressed):
    "A payment, a merge or a command said yes to is still its own button's."
    s, c = w; tid = task(s, 'Pay Payworth'); rid = s.add_review({'TaskId': tid, 'Kind': 'action', 'Status': 'pending', 'DraftText': 'pay'})
    from taskuary import metawalk
    metawalk.bring_up(s, tid=tid, why='x'); metachat.turn(s, 'l1', 'yes do it', llm=brain(does('approve', on=metachat.task_ref(tid)), 'That one is yours to press.')); assert not pressed


def test_an_agent_he_set_going_here_is_spoken_of_when_it_is_back_and_once(w, monkeypatch):
    "Told 'it is under way', he was never told it was done; it had been, within the minute."
    from taskuary import metawalk
    s, c = w; tid = task(s, 'Badges'); heard = []
    monkeypatch.setattr('taskuary.general.GeneralSession._send_prompt', lambda *a, **k: None)       # ...its own end is the test's to say, not its thread's
    metachat.turn(s, 'l1', 'badges for both', llm=brain(call(tid, 'x')))
    monkeypatch.setattr('taskuary.general.working', lambda *a, **k: False)       # ...and it has stopped, as turnend._tells finds it
    def ai(system, user, **kw): heard.append(user); return 'The badges are ordered.'
    assert metawalk.returned(s, tid, ai) and 'BACK JUST NOW' in heard[0] and 'Badges' in heard[0] and 'The badges are ordered.' in json.dumps(read(c)['talk'])
    assert not metawalk.returned(s, tid, ai) and len(heard) == 1, 'once for his words'
    other = task(s, 'Nothing of his here'); assert not metawalk.returned(s, other, ai)


def test_an_agent_that_stopped_under_a_waiting_email_is_said_once_the_email_is_through(w, monkeypatch):
    "It ended in the second he typed 'send', nobody looked again, and a finished handbook went unsaid until his Next (the twenty-second new user, 2027-01-01)."
    from taskuary import metawalk
    s, c = w; tid, mail_ = task(s, 'Floor handbook'), task(s, 'Is it live?'); heard = []
    monkeypatch.setattr('taskuary.general.GeneralSession._send_prompt', lambda *a, **k: None)
    metachat.turn(s, 'l1', 'write the handbook', llm=brain(call(tid, 'x'))); rid = email(s, c, mail_, 'marcus@northwind.example', '09:00'); metawalk.bring_up(s, tid=mail_, why='It asks Marcus.'); metawalk._on(s)
    monkeypatch.setattr('taskuary.general.working', lambda *a, **k: False)
    def ai(system, user, **kw): heard.append(user); return 'The handbook is ready.'
    assert not metawalk.returned(s, tid, ai) and not read(c)['walk']['ready'], 'never over an email that waits'
    s.decide_review(rid, 'approved', None, 'owner'); st = metawalk.state(s); st['his'] = True
    with metawalk.railwalk.seated(metachat.seat()): metawalk._save(s, st)
    now = read(c)['walk']; assert now['ready'] and not now.get('his'), 'the page brings it by itself'
    metawalk.advance(s, ai); assert 'BACK JUST NOW' in heard[0] and 'Floor handbook' in heard[0] and 'The handbook is ready.' in json.dumps(read(c)['talk'])
    n = len(heard); metawalk.advance(s, ai); assert not metawalk._untold(s) and all('BACK JUST NOW' not in h for h in heard[n:]), 'once'
def test_of_two_back_together_the_one_it_did_not_speak_of_is_told_again_and_once(w, monkeypatch):
    "A finished handbook was in the same breath as a letter, unsaid, and crossed off as told: he pressed Next twice and had to ask (the seventeenth new user, 2026-12-31)."
    from taskuary import metawalk
    s, c = w; a, b = task(s, 'Order the badges'), task(s, 'Floor handbook'); heard = []
    monkeypatch.setattr('taskuary.general.GeneralSession._send_prompt', lambda *a, **k: None)
    for n, t in enumerate((a, b)): metachat.turn(s, f'l{n}', 'go on', llm=brain(call(t, 'x')))
    monkeypatch.setattr('taskuary.general.working', lambda *a, **k: False)
    def ask(n, says): metachat.turn(s, f'm{n}', 'and?', llm=lambda system, user, **k: heard.append(user) or says)
    ask(1, 'Order the badges is done.'); assert heard[0].count('BACK JUST NOW') == 2 and 'nothing runs on it now' in heard[0]
    ask(2, 'Nothing else.'); again = [l for l in heard[1].splitlines() if l.startswith('BACK')]; assert len(again) == 1 and 'BACK EARLIER' in again[0] and 'Floor handbook' in again[0], again
    ask(3, 'Nothing else.'); assert 'BACK' not in heard[2], 'twice is the most'


def test_a_line_a_button_left_is_never_the_answer_to_what_he_asks_after_it(w):
    "'Started Gail to check...' was drawn under the name of each answer being written after it, and ten copies of it stood on his new chat (the seventeenth new user, 2026-12-31)."
    from taskuary import concierge
    s, c = w; metachat.turn(s, 'l1', 'hello', llm=brain('Hello.')); dock = metachat._dock(s); concierge.record(s, dock, 'assistant', 'Started [Ring Helen](#task=7).'); seen = []
    metachat.turn(s, 'l2', 'and now?', llm=lambda system, user, **k: seen.append(read(c)['talk']) or 'All quiet.')
    assert next(r for r in seen[0] if r.get('state') == 'running')['id'] == 'l2' and [r.get('for') for r in seen[0] if 'Ring Helen' in r['text']] == [None]
    assert read(c)['talk'][-1]['for'] == 'l2'


def test_what_he_asks_of_a_task_he_put_off_comes_up_for_his_press(w):
    "'Just tell him yes', on tyres put off to Monday: the letter was no decision of his, and after he sent it the tyres came back as new (the seventeenth new user, 2026-12-31)."
    s, c = w; tid = task(s, 'New tyres'); mine = lambda: [d['tid'] for d in metachat.waiting(s)[0]]
    assert c.post(f'/api/tasks/{tid}/remind', json={'until': '2099-01-04'}).status_code == 200; rid = email(s, c, tid, 'ray@northwind.example', '09:00'); now = lambda: s._exec('UPDATE review SET CreatedAt=? WHERE ReviewId=?', ('2099-01-01 09:00:00', rid))
    now(); metachat._KEPT.clear(); assert mine() == [], 'nothing of his since: it waits for its day'
    s.add_comment(tid, 'owner', general.USER_TYPE, 'just tell him yes'); metachat._KEPT.clear(); assert mine() == [tid]


def test_a_card_an_agent_he_set_going_here_holds_at_is_brought_to_him_once(w, monkeypatch):
    "'I'll bring the apology back for approval shortly', and it stood ready and unsaid: an agent holds at its card and has not stopped (the eleventh new user, 2026-12-31)."
    from taskuary import metawalk, turnend, workflows
    s, c = w; tid = task(s, 'Apology to Helen'); heard = []; monkeypatch.setattr('taskuary.general.GeneralSession._send_prompt', lambda *a, **k: None)
    metachat.turn(s, 'l1', 'say sorry to her', llm=brain(call(tid, 'x'))); monkeypatch.setattr('taskuary.general.working', lambda *a, **k: True)          # ...at its card, its turn still open
    def ai(system, user, **kw): heard.append(user); return 'The apology is ready.'
    assert not metawalk.returned(s, tid, ai), 'nothing of it waits yet'
    rid = email(s, c, tid, 'helen@vendor.example', '09:00'); assert metawalk.returned(s, tid, ai) and 'READY JUST NOW' in heard[0] and 'Apology to Helen' in heard[0]
    assert not metawalk.returned(s, tid, ai) and len(heard) == 1, 'once'
    # ...and the corrected one, over the first that his line set aside where it stood
    metawalk.bring_up(s, tid=tid, why='The apology is ready.'); s.decide_review(rid, 'superseded', None, 'agent'); email(s, c, tid, 'helen@vendor.example', '10:00')
    assert metawalk.returned(s, tid, ai) and 'READY JUST NOW' in heard[1]
    # ...and it is the raise that says so, on a task he set going here and on no other
    ran = []; monkeypatch.setattr(workflows, '_spawn', lambda f: ran.append(f)); turnend.holds(s, tid); turnend.holds(s, task(s, 'Nothing of his here')); assert len(ran) == 1


def test_what_an_agent_puts_up_after_his_press_here_is_told_of_too(w, monkeypatch):
    "He approved the fix here, its agent wrote the customer's letter, and nobody said so until he asked nine minutes on (the sixteenth new user, 2026-12-31)."
    from taskuary import metawalk
    s, c = w; tid = task(s, 'Invoice export'); rid = email(s, c, tid, 'gail@northwind.example', '09:00'); heard = []
    def ai(system, user, **kw): heard.append(user); return 'The letter about it is ready.'
    metawalk.bring_up(s, tid=tid, why='The fix is ready.'); assert not metawalk.returned(s, tid, ai), 'what he is looking at is no news'
    s.decide_review(rid, 'approved', None, 'owner'); assert not metawalk.returned(s, tid, ai), 'nothing new waits yet'
    email(s, c, tid, 'gail@northwind.example', '10:00'); assert metawalk.returned(s, tid, ai) and 'READY JUST NOW' in heard[0] and 'Invoice export' in heard[0]
    assert not metawalk.returned(s, tid, ai) and len(heard) == 1, 'once'


def test_an_agent_that_is_ready_is_told_of_over_a_list_he_talked_past(w, monkeypatch):
    "The all-clear he had asked for stood ready under a list of old tasks he had not taken up, and nobody said so (the twelfth new user, 2026-12-31)."
    from taskuary import metawalk
    s, c = w; tid = task(s, 'All clear to Erin'); olds = [task(s, n) for n in ('Renew the plan', 'Order badges')]; monkeypatch.setattr('taskuary.general.GeneralSession._send_prompt', lambda *a, **k: None); monkeypatch.setattr('taskuary.general.working', lambda st, t, *a, **k: int(t) == tid)
    listed = lambda: metawalk._add(s, {'sweep': [{'key': f'task:{t}', 'tid': t, 'title': 'x', 'is': 'wanted', 'stands': metawalk._stands(s, t)} for t in olds], 'marks': {}, 'sort': '', 'why': ''})
    def stands(): st = metawalk.state(s); st.update(on=True, focus=listed()); metawalk._save(s, st)
    stands(); metachat.turn(s, 'l1', 'tell erin', llm=brain(call(tid, 'x'))); email(s, c, tid, 'erin@northwind.example', '09:00')
    assert metawalk.standing(s) and metawalk.returned(s, tid, lambda *a, **k: 'Her email is ready.')


def test_an_agent_that_is_back_never_swaps_what_he_is_reading_and_his_next_is_of_that(w, monkeypatch):
    "The sales report gave way to the handbook as he read, his Next fell on the handbook, and the report came round again, twice (the eleventh new user, 2026-12-31)."
    from taskuary import metawalk
    from test_metawalk import brings, go, notice, on
    s, c = w; tid = task(s, 'Handbook'); monkeypatch.setattr('taskuary.general.GeneralSession._send_prompt', lambda *a, **k: None); at_it = [True]
    monkeypatch.setattr('taskuary.general.working', lambda st, t, *a, **k: at_it[0] and int(t) == tid); heard = []
    metachat.turn(s, 'l1', 'write the handbook', llm=brain(call(tid, 'x'))); notice(s, 'Weekly sales by site', 'c1')
    metawalk.begin(s, lambda *a, **k: brings([1], 'Sales fell.')); before = on(c); assert before['item']['title'] == 'Weekly sales by site'
    at_it[0] = False; assert not metawalk.returned(s, tid, lambda *a, **k: pytest.fail('asked')) and on(c)['id'] == before['id']
    monkeypatch.setattr('taskuary.concierge.brain', lambda *a, **k: lambda system, user, **kw: heard.append(user) or 'The handbook is done.')
    go(c, 'move', before['id']); came = next(r['came'] for r in read(c)['talk'] if r['id'] == before['id'])
    assert came['did'] == 'read' and 'BACK JUST NOW' in heard[0] and 'Handbook' in heard[0]


def test_what_he_put_off_does_not_wait_for_him_until_its_time(w):
    s, c = w; tid = task(s, 'Renew Payworth'); email(s, c, tid, 'erin@vendor.example', '09:00'); mine = lambda: [d['tid'] for d in metachat.waiting(s)[0]]
    assert mine() == [tid]; s.update_task(tid, {'RemindAt': '2099-01-04 14:00'}, 'owner'); assert mine() == [] and tid in metachat.waiting(s)[1]
    s.update_task(tid, {'RemindAt': '2026-01-04 14:00'}, 'owner'); assert mine() == [tid]


def test_an_agent_that_is_back_never_speaks_over_what_waits_before_him(w, monkeypatch):
    from taskuary import metawalk
    s, c = w; tid, on = task(s, 'Badges'), task(s, 'Offsite'); monkeypatch.setattr('taskuary.general.GeneralSession._send_prompt', lambda *a, **k: None); at_it = [True]; monkeypatch.setattr('taskuary.general.working', lambda st, t, *a, **k: at_it[0] and int(t) == tid)
    metachat.turn(s, 'l1', 'badges for both', llm=brain(call(tid, 'x'))); waits(s, c, on); at_it[0] = False; n = len(read(c)['talk'])
    assert not metawalk.returned(s, tid, lambda *a, **k: pytest.fail('asked')) and len(read(c)['talk']) == n
    # ...and it is not lost: his next line has it, once
    seen = []; metachat.turn(s, 'l2', 'and?', llm=lambda system, user, **k: seen.append(user) or 'Badges are done.')
    assert 'BACK JUST NOW' in seen[0] and 'Badges' in seen[0]
    metachat.turn(s, 'l3', 'ok', llm=lambda system, user, **k: seen.append(user) or 'Good.'); assert 'BACK JUST NOW' not in seen[-1]


def test_forget_that_email_asked_as_a_close_is_told_what_their_words_do(w):
    s, c = w; tid = task(s, 'Office closed on Friday?'); email(s, c, tid, 'paula@northwind.example', '09:00'); heard = []
    asks = iter(['CALL: ' + json.dumps({'kind': 'close', 'params': {'ref': metachat.task_ref(tid)}}), 'CALL: ' + json.dumps({'kind': 'not_ours', 'params': {'on': metachat.task_ref(tid)}}), 'Put down.'])
    metachat.turn(s, 'l1', 'forget that email, I will tell Paula myself', llm=lambda system, user, **k: heard.append(user) or next(asks))
    assert 'put down (`not_ours`) at their word' in heard[1] and not [d for d in metachat.decisions_of(s, tid) if d['kind'] == metachat.APPROVAL]


def test_a_new_chat_still_knows_what_he_told_it_today(w):
    s, c = w; from taskuary import metawalk; task(s, 'Offsite'); metachat.turn(s, 'l1', 'I have the number of Payworth already', llm=lambda *a, **k: 'Good.')
    metawalk.fresh(s); heard = []; metachat.turn(s, 'l2', 'where are we', llm=lambda system, user, **k: heard.append(user) or 'One open.')
    assert 'I have the number of Payworth already' in heard[0] and not [r for r in read(c)['talk'] if 'Payworth' in str(r.get('text'))]


def test_the_coordinator_reads_an_agents_whole_chat(w):
    s, c = w; tid = task(s, 'Offsite'); from taskuary import lookout
    with mock.patch.object(lookout, 'transcript', return_value='OWNER: book it\nAGENT: Booked the hall for the 4th.'): got = concierge.read_op(s, 'task.read', {'ref': metachat.task_ref(tid)})
    assert 'Booked the hall for the 4th.' in got and 'its agent: not working now' in got and concierge.read_chars('task.read') > len(got)


def test_a_decision_of_nothing_is_only_what_it_said(w):
    s, c = w; metachat.turn(s, 'l1', 'thanks', llm=brain('Any time.\nDECIDE: ' + json.dumps({'verb': 'none'}))); assert said(c)[-1] == ('assistant', 'Any time.')


@pytest.mark.parametrize('kind', ['reply', 'redraft', 'agent.tell'])
def test_a_letter_he_wants_changed_is_changed_by_its_agent_from_his_words(w, kind):
    "'Friday the 1st only. Fix it' was answered 'yours to press, here' over the same wrong letter, a green Send under it."
    s, c = w; tid = task(s, 'Office closed on Friday?'); rid = email(s, c, tid, 'gail@northwind.example', '09:00'); line = 'Friday the 1st only. Fix it'
    metachat.turn(s, 'l1', line, llm=brain('CALL: ' + json.dumps({'kind': kind, 'params': {'on': metachat.task_ref(tid), 'text': 'x'}})))
    assert lines(s, tid) == [line] and receipts(c)[-1]['state'] in SENT and s.get_review(rid)['Status'] == 'superseded', 'and the wrong one is no longer his to send'


@pytest.mark.parametrize('kind, p', [('reply', {}), ('task.create_from_text', {'kind': 'send'}), ('setup', {})])
def test_a_letter_to_somebody_new_is_work_begun_and_no_blank_form(w, kind, p):
    s, c = w; made = []
    def handoff(store, text, k, *a, said=None, title=None, **kw): made.append((said, k, title)); return {'taskId': task(store, title)}
    with mock.patch.object(concierge, 'handoff_task', handoff): metachat.turn(s, 'l1', 'oh, and get Omar to call Lakeview', llm=brain('CALL: ' + json.dumps({'kind': kind, 'params': {**p, 'text': 'Ask Omar to call Lakeview'}})))
    assert made == [('oh, and get Omar to call Lakeview', 'general', 'Ask Omar to call Lakeview')], 'his words go; the job is called what it is'


def does(kind_, **p): return 'CALL: ' + json.dumps({'kind': kind_, 'params': p})
def test_two_things_asked_in_one_line_are_both_done_and_he_is_answered(w):
    "'Get Omar to call Helen today, and sort the insurance' started the one, said nothing of the other, and showed him a third."
    s, c = w; heard, made = [], []; line = 'get omar to call helen, and sort the insurance'
    ai = brain(does('regular_agent', text='Ask Omar to call Helen', new=True), does('regular_agent', text='Renew the insurance', new=True), 'Both are under way. The insurance runs out tonight.')
    def handoff(store, text, k, *a, said=None, title=None, made_=None, **kw): made.append(title); return {'taskId': task(store, title)}
    with mock.patch.object(concierge, 'handoff_task', handoff): got = metachat.turn(s, 'l1', line, llm=lambda system, user, **kw: heard.append(user) or ai(system, user, **kw))
    assert sorted(made) == ['Ask Omar to call Helen', 'Renew the insurance'] and got == {'state': 'done'} and len(his(c)) == 1, 'one line of his, two jobs'
    assert 'Both are under way. The insurance runs out tonight.' in [t for _, t in said(c)] and 'Ask Omar to call Helen' in heard[1] and heard[2].count('a new task is begun') == 2
    with mock.patch.object(concierge, 'handoff_task', side_effect=AssertionError('twice')): assert metachat.turn(s, 'l1', line)['state'] == 'done'


def test_a_question_beside_words_for_an_agent_is_answered(w):
    "'One email to Gail with both. Is the handbook finished?' went to an agent, and he read only that it was sent."
    s, c = w; tid = task(s, 'Note to Gail'); line = 'one email to gail with both. is the handbook finished?'
    got = metachat.turn(s, 'l1', line, llm=brain(call(tid), 'The handbook is finished; Gail gets one email with both.'))
    assert got['tid'] == tid and lines(s, tid) == [line] and said(c)[-1] == ('assistant', 'The handbook is finished; Gail gets one email with both.')


def test_the_thing_that_did_not_go_is_his_to_send_again_and_the_other_went(w):
    s, c = w; a, b = task(s, 'Venue'), task(s, 'Invoices'); real, line = general.to_agent, 'book the hall and add the totals'
    def one_fails(store, tid, *x, **k):
        if tid == b: raise RuntimeError('no road')
        return real(store, tid, *x, **k)
    with mock.patch.object(general, 'to_agent', one_fails): metachat.turn(s, 'l1', line, llm=brain(call(a), call(b), 'Both told.'))
    one, two = sorted(his(c), key=lambda r: r['line']); assert (one['tid'], one['state'] in SENT, two['tid'], two['state']) == (a, True, b, 'failed')
    assert press(c, two['line'], b) == 200 and lines(s, a) == [line] == lines(s, b), 'and the first is not told again'


def test_a_grumble_that_names_no_task_changes_no_letter(w):
    "'whatever. just what matters' was handed to a supplier's letter as a change to it, and the letter came back saying the opposite."
    s, c = w; tid = task(s, 'Renewal terms'); rid = email(s, c, tid, 'gail@northwind.example', '09:00'); c.post('/api/metachat/focus', json={'do': 'show', 'key': f'{tid}:rv{rid}'})
    metachat.turn(s, 'l1', 'whatever. just what matters', llm=brain(does('agent.tell', text='x'), 'Only one thing matters today: the insurance.'))
    assert not lines(s, tid) and s.get_review(rid)['Status'] == 'pending' and said(c)[-1][1] == 'Only one thing matters today: the insurance.'


def test_remind_me_at_nine_does(w):
    "He was told to press a button that was nowhere on his screen, for the most urgent thing of his day."
    s, c = w; tid = task(s, 'Insurance runs out'); ref, heard = metachat.task_ref(tid), []
    ai = brain(does('task.defer', on=ref, until='tomorrow 9am'), 'It is back at nine.')
    metachat.turn(s, 'l1', 'remind me at 9', llm=lambda system, user, **kw: heard.append(user) or ai(system, user, **kw))
    assert '09:00' in str(s.get_task(tid)['RemindAt']) and 'comes back' in heard[1] and said(c)[-1] == ('assistant', 'It is back at nine.')
    metachat.turn(s, 'l2', 'remind me some time', llm=brain(does('task.defer', on=ref), 'When?')); assert said(c)[-1] == ('assistant', 'When?')


def test_a_reminder_of_something_that_is_no_task_leaves_what_stands_before_him(w):
    "'Remind me at 1:45 to ring Helen' put away the letter to Erin he was looking at."
    s, c = w; tid = task(s, 'Safety training'); rid = email(s, c, tid, 'erin@northwind.example', '09:00'); c.post('/api/metachat/focus', json={'do': 'show', 'key': f'{tid}:rv{rid}'})
    metachat.turn(s, 'l1', 'remind me at 1:45 to ring helen', llm=brain(does('task.defer', until='tomorrow 1:45pm'), does('task.create_from_text', kind='todo', text='Ring Helen', until='tomorrow 1:45pm'), 'I will bring it up at 1:45.'))
    t = s._one("SELECT * FROM task WHERE Title='Ring Helen'"); assert '13:45' in t['RemindAt'] and not s.get_task(tid)['RemindAt'] and said(c)[-1][1] == 'I will bring it up at 1:45.'


def test_a_reminder_his_line_set_is_not_set_again_by_the_agent_that_hears_it(w):
    "Told 'done already', the agent writing Erin's note set it a second time (the sixteenth new user, 2026-12-31). Another day, or another line of his, is another reminder."
    s, c = w; tid = task(s, 'Weekend drivers'); ai = brain(does('task.create_from_text', kind='todo', title='Ring the bank', text='Ring the bank', until='2099-01-05'), call(tid, 'Ask Erin.'), 'Both done.')
    metachat.turn(s, 'l1', 'remind me on the 5th to ring the bank, and ask erin who drives', llm=ai)
    assert metachat.reminded(s, tid, '2099-01-05 09:00') == 'Ring the bank' and not metachat.reminded(s, tid, '2099-01-06') and not metachat.reminded(s, task(s, 'Other'), '2099-01-05')
    r = c.post('/api/agent/remind', json={'task_id': tid, 'until': '2099-01-05'}); assert r.status_code == 409 and 'Ring the bank' in r.text and not s.get_task(tid).get('RemindAt')
    metachat.turn(s, 'l2', 'remind me of this one then too', llm=brain(call(tid, 'x'))); assert not metachat.reminded(s, tid, '2099-01-05')


def test_an_agent_is_told_the_reminder_in_his_line_is_set(w):
    "Each agent hears his whole line: one of them set 'remind me at 3' a second time."
    s, c = w; tid = task(s, 'Office closed'); ai = brain(does('task.create_from_text', kind='todo', title='Ring the bank', text='Ring the bank', until='tomorrow 3pm'), call(tid, 'We are shut.'), 'Both done.')
    metachat.turn(s, 'l1', 'yep were shut. remind me at 3 tmrw to ring the bank', llm=ai)
    assert any('Done already' in (b := json.loads(r['Body'])['text']) and 'Ring the bank' in b for r in s._rows("SELECT Body FROM event WHERE TaskId=? AND Kind='note'", (tid,)))


def test_the_agent_hears_what_he_was_looking_at_with_his_words(w):
    "'Well change it then' reached an agent that had never heard what was wrong with its letter."
    from taskuary import events
    s, c = w; tid = task(s, 'Invoice export'); rid = email(s, c, tid, 'gail@northwind.example', '09:00'); from taskuary import metawalk
    metawalk.bring_up(s, tid=tid, why='The letter says the fix is live, which nobody confirmed.'); at_ = metawalk.state(s)['focus']; notes = []; real = events.note
    with mock.patch.object(events, 'note', lambda st, t, text: (notes.append((t, text)), real(st, t, text))[1]): metachat.turn(s, 'l1', 'well change it then', at=at_, llm=brain(call(tid, 'x'), 'It is being changed.'))
    assert lines(s, tid) == ['well change it then'], 'his words stay his'; assert {t for t, _ in notes} == {tid} and 'which nobody confirmed' in notes[0][1]


def test_a_job_is_named_by_a_few_words_never_by_its_letter(w):
    s, c = w; made = []; long = 'Hi Bob, have you got a spare van and driver available on Monday? If so, what would you charge for the whole day? Thanks, Alex'
    def handoff(store, text, k, *a, title=None, **kw): made.append(title); return {'taskId': task(store, title)}
    with mock.patch.object(concierge, 'handoff_task', handoff): metachat.turn(s, 'l1', 'ask bob about a van on monday', llm=brain(does('regular_agent', text=long, new=True), does('regular_agent', text=long, title='Van hire for Monday', new=True), 'Bob is being asked.'))
    assert made == ['Van hire for Monday']


def test_can_you_sort_it_over_a_message_begins_the_work(w):
    "Insurance that ran out that night: he was told to press Send to agent, which was nowhere on his screen."
    s, c = w; made = []; mid = s.add_message({'Channel': 'email', 'FromEmail': 'cover@harbour.example', 'FromName': 'Harbour', 'Subject': 'Your cover ends tonight', 'BodyText': 'Sign today.', 'Status': 'fyi', 'Direction': 'in'})
    mid = mid if isinstance(mid, int) else mid['MessageId']
    def handoff(store, text, k, *a, about='', title=None, **kw): made.append((title, about)); return {'taskId': task(store, title)}
    with mock.patch.object(concierge, 'handoff_task', handoff): metachat.turn(s, 'l1', 'can you sort it?', llm=brain(does('regular_agent', on=f'm{mid}', text='x', title='Renew the cover'), 'I am on it.'))
    assert made and made[0][0] == 'Renew the cover' and f'm{mid}' in made[0][1]


def test_what_is_his_press_is_said_with_the_buttons_that_are_there(w):
    "Told to forget a letter, it said 'press Mark done' over a card with Send and Don't send."
    s, c = w; tid = task(s, 'Van hire'); email(s, c, tid, 'bob@swiftvans.example', '09:00'); heard = []; ai = brain(does('task.complete', ref=metachat.task_ref(tid)), 'It is yours to drop.')
    from taskuary import card          # ...a mailbox connected: its Send is on the card
    with mock.patch.object(card, 'presses', lambda *a, **k: ('approve',)): metachat.turn(s, 'l1', 'forget bob', llm=lambda system, user, **kw: heard.append(user) or ai(system, user, **kw))
    assert "Its buttons: Send, Don't send" in heard[1]


def test_what_he_put_away_is_still_among_what_he_has(w):
    "A cover that ends tonight, put away until nine: asked what else he was missing, it said nothing urgent."
    from taskuary import metawalk, remind
    s, c = w; tid = task(s, 'Cover ends tonight'); remind.set_reminder(s, tid, 'tomorrow 9am', 'owner'); assert 'Cover ends tonight' in metawalk.hand(s) and '09:00' in metawalk.hand(s)


def test_an_open_task_off_the_rail_is_still_told_of_with_who_wrote_last(w):
    "Its letter gone and nobody back yet, the cover that ends tonight was on no row: 'nothing urgent has slipped through'."
    from taskuary import metawalk
    s, c = w; tid = task(s, 'Cover ends tonight', DueAt='2099-01-01')
    s.add_message({'TaskId': tid, 'Channel': 'email', 'Subject': 'Renewal form', 'BodyText': 'Please resend it.', 'Direction': 'out', 'Status': 'context', 'SentAt': '2026-12-31 03:43:45', 'RecipientsJson': json.dumps({'to': ['cover@harbour.example']})})
    with mock.patch.object(metawalk, '_has', return_value=([], {})): seen = metawalk.hand(s)
    assert 'Cover ends tonight' in seen and 'theirs, sent 2026-12-31 03:43:45 to cover@harbour.example; no answer since' in seen and 'not working now' in seen
    s.update_task(tid, {'Status': 'done'}, 'owner')
    with mock.patch.object(metawalk, '_has', return_value=([], {})): assert 'Cover ends tonight' not in metawalk.hand(s)


def test_what_he_has_is_there_after_a_look_up_too(w):
    "After a look-up its model had the answer and his question, and nothing of what he has."
    from taskuary import metawalk
    s, c = w; tid = task(s, 'Cover ends tonight'); heard = []; ai = brain(does('missed.check'), 'The cover ends tonight.')
    metachat.turn(s, 'l1', 'hi. what am i missing', llm=lambda system, user, **kw: heard.append(user) or ai(system, user, **kw))
    assert len(heard) == 2 and all('Cover ends tonight' in h for h in heard) and 'Nothing urgent' not in heard[1]


def test_what_an_agent_answered_him_in_its_own_chat_is_known_here(w):
    "'Which one is it?' went to the agent, which answered there; here it was 'withdrawn for correction', and nobody was correcting it."
    from taskuary import metawalk
    s, c = w; tid = task(s, 'Invoice export')
    with mock.patch.object(metawalk, '_agent_said', lambda st, t: 'The letter overstated it. Nothing was sent.' if t == tid else ''): assert 'The letter overstated it. Nothing was sent.' in metawalk.hand(s)


def test_a_job_that_is_half_of_his_line_has_its_own_half_to_do(w):
    "Erin's handbook letter was written by both agents: the whole line was the to-do of each (the nineteenth new user, 2027-01-01)."
    from taskuary import ingest
    s, c = w; tid, line, got = task(s, 'Handbook'), 'well tell her then. and get the handbook to Erin', []
    new = 'CALL: ' + json.dumps({'kind': 'regular_agent', 'params': {'new': True, 'title': 'Card reconciliation to Gail', 'text': 'Tell Gail she has it.'}})
    def handoff(store, text, *a, **k): got.append((text, k)); return {'taskId': task(store, 'x')}
    with mock.patch.object(concierge, 'handoff_task', handoff): metachat.turn(s, 'l1', line, llm=brain(new, call(tid, 'Get the handbook to Erin.'), 'Both are on it.')); metachat.turn(s, 'l2', 'tell her she has it', llm=brain(new, 'On it.'))
    assert [(text, k['said'], k['todo']) for text, k in got] == [(line, line, 'Card reconciliation to Gail'), ('tell her she has it',) * 2 + ('',)], 'his words stay his'
    made = concierge.setup_task(s, line, todo='Card reconciliation to Gail', agent_job=True, kind='general')['taskId']; assert [x['text'] for x in ingest.open_todos(s, made)] == ['Card reconciliation to Gail'] and s.get_task(made)['Goal'] == line


def test_his_own_sentence_is_no_name_for_a_job(w):
    s, c = w; mine, got = 'yikes. ok so what do I do about it, can you sort it', []; job = lambda **k: 'CALL: ' + json.dumps({'kind': 'regular_agent', 'params': {'new': True, 'text': mine, **k}})
    def handoff(store, text, *a, **k): got.append(k.get('title')); return {'taskId': task(store, 'x')}
    with mock.patch.object(concierge, 'handoff_task', handoff): metachat.turn(s, 'l1', mine, llm=brain(job(), job(title='Delivery insurance'), 'On it.'))
    assert got == ['Delivery insurance']


def test_what_his_words_stand_for_reaches_the_agent_beside_them_said_to_be_metachats(w):
    "'Do that then' reached the supplier's agent alone, three times: the price he had turned down came back each time."
    s, c = w; tid = task(s, 'Renewal terms'); metachat.turn(s, 'l1', 'do that then', llm=brain(call(tid, 'Ask for one year. No counteroffer, no promise to sign.'), 'It is being rewritten.'))
    notes = [json.loads(r['Body'])['text'] for r in s._rows("SELECT Body FROM event WHERE TaskId=? AND Kind='note'", (tid,))]
    assert lines(s, tid) == ['do that then'] and any('its words, not theirs' in n and 'No counteroffer, no promise to sign.' in n for n in notes)
    other = task(s, 'Tyres'); metachat.turn(s, 'l2', 'add the date', llm=brain(call(other, 'add the date'), 'Done.'))
    assert not s._rows("SELECT Body FROM event WHERE TaskId=? AND Kind='note'", (other,)), 'his own words again say nothing more'


@pytest.mark.parametrize('kind, name', [('agent.tell', 'text'), ('agent.continue', 'note'), ('regular_agent', 'text')])
def test_what_it_asks_of_an_agent_reaches_it_by_whatever_name_the_tool_gives_it(w, kind, name):
    "An agent stopped at one chapter of sixteen was picked up with only 'good. send gail's one', and answered that: the tool's `note` was dropped (the eighteenth new user, 2027-01-01)."
    s, c = w; tid = task(s, 'Handbook'); metachat.turn(s, 'l1', "good. send gail's one", llm=brain('On it.\nCALL: ' + json.dumps({'kind': kind, 'params': {'on': metachat.task_ref(tid), name: 'Write the other fifteen chapters.'}}), 'It goes on.'))
    assert any('Write the other fifteen chapters.' in json.loads(r['Body'])['text'] for r in s._rows("SELECT Body FROM event WHERE TaskId=? AND Kind='note'", (tid,)))


def test_his_answer_reaches_the_question_of_the_task_it_names_wherever_he_wrote_it(w):
    "Sam's address was given, and asked for again: the question was not what stood before him, and the way to answer it said to use the way to answer it."
    s, c = w; tid = task(s, 'The van'); question(s, c, tid, '09:00'); ai = brain(call(tid, 'the yearly one', tool='agent.answer'), 'Passed on.')
    with mock.patch.object(general, 'to_agent', return_value={'accepted': True, 'status': 'done'}) as to: metachat.turn(s, 'l1', 'the yearly one', llm=ai)
    assert to.call_args.kwargs.get('target') and said(c)[-1][1] == 'Passed on.'


def test_words_for_an_agent_that_asks_him_something_are_told_so_before_he_is_told_they_went(w):
    "'Both replies are being drafted', and one never left: its agent was asking which day he meant."
    s, c = w; tid = task(s, 'Office closed'); question(s, c, tid, '09:00'); heard = []; ai = brain(call(tid, 'x'), 'Its agent asks which plan you want.')
    metachat.turn(s, 'l1', 'yes. hurry up', llm=lambda system, user, **kw: heard.append(user) or ai(system, user, **kw))
    assert 'Which plan should I renew?' in heard[1] and 'agent.answer' in heard[1] and lines(s, tid) == [] and said(c)[-1][1] == 'Its agent asks which plan you want.'
    assert not [r for r in read(c)['talk'] if r.get('state') == 'error']


def test_asking_where_a_ready_letter_is_does_not_throw_it_away(w):
    "'Where are those two letters?' went to the agent of one, and set the letter aside."
    s, c = w; tid = task(s, 'Safety training'); rid = s.add_review({'TaskId': tid, 'Kind': 'draft_reply', 'Status': 'pending', 'DraftText': 'Tuesday or Wednesday?'}); heard = []; ai = brain(call(tid, 'x'), 'It is ready for you.')
    metachat.turn(s, 'l1', 'wheres that letter', llm=lambda system, user, **kw: heard.append(user) or ai(system, user, **kw))
    assert 'ready for their press' in heard[1] and s.get_review(rid)['Status'] == 'pending' and lines(s, tid) == []
    metachat.turn(s, 'l2', 'bin it', llm=brain(call(tid, 'x'), call(tid, 'x'), 'It is gone.')); assert s.get_review(rid)['Status'] == 'superseded' and lines(s, tid) == ['bin it']


def test_a_merge_is_told_as_done_never_as_live(w):
    from taskuary import ledger
    assert ledger.SAY['act']({'detail': {'what': 'Merge pull request #42'}, 'Value': '', 'At': '05:04'}).startswith('done: ')


def test_after_an_answer_the_next_word_is_his_and_nothing_else_comes_up_over_it(w):
    "'Shall I get the handbook going?' stood over another letter and its Send: his yes sent the letter (the eleventh new user, 2026-12-31)."
    from taskuary import metawalk
    s, c = w; a = task(s, 'Floor handbook'); b = task(s, 'Badges'); email(s, c, b, 'gail@northwind.example', '09:00')
    metawalk._start(s); assert read(c)['walk']['ready'] and 'his' not in read(c)['walk'], 'before he said a thing, the next may come by itself'
    metachat.turn(s, 'l1', 'what is the handbook thing', llm=lambda *x, **k: 'Erin wants 16 chapters. Shall I get it going?')
    assert read(c)['walk']['his'] is True and read(c)['walk']['focus'] is None
    with mock.patch.object(metawalk, '_choose', return_value={}): c.post('/api/metachat/focus', json={'do': 'on', 'said': 'Next', 'line_id': 'n1'})
    got = read(c)['walk']; assert got['focus'] and 'his' not in got, 'his Next goes on from there'


def test_the_side_counts_a_finished_task_once(w):
    s, c = w; done = {'tid': (t := task(s, 'Card check'))}
    with mock.patch.object(metachat, '_finished', return_value=([done], 1)), mock.patch.object(funnel, 'pile', return_value={'items': [{'key': f'task:{t}', 'tid': t, 'lane': 'forgotten', 'kind': 'task'}, {'key': 'task:99', 'tid': 99, 'lane': 'forgotten', 'kind': 'task'}]}):
        assert sum(x['n'] for x in read(c)['inbox'].values()) == 1


def test_each_agent_is_told_which_of_two_things_is_its_own(w):
    "'Do the badges and get the handbook going': the handbook's agent wrote the badges letter too."
    from taskuary import events
    s, c = w; tid = task(s, 'Badges'); made, notes, real = [], [], events.note
    def handoff(store, text, k, *a, about='', title=None, **kw): made.append((title, about)); return {'taskId': task(store, title)}
    with mock.patch.object(concierge, 'handoff_task', handoff), mock.patch.object(events, 'note', lambda st, t, x: (notes.append((t, x)), real(st, t, x))[1]):
        metachat.turn(s, 'l1', 'badges for both, and get the handbook going', llm=brain(call(tid, 'x'), does('regular_agent', text='x', title='Handbook', new=True), 'Both are under way.'))
    assert made and made[0][0] == 'Handbook' and 'This task is: Handbook. With other agents: Badges.' in made[0][1]
    assert [x for t, x in notes if t == tid and 'This task is: Badges. With other agents: Handbook.' in x]


def test_a_letter_that_waits_is_told_of_with_the_buttons_on_it(w):
    s, c = w; tid = task(s, 'Payworth'); s.add_review({'TaskId': tid, 'Kind': 'draft_reply', 'Status': 'pending', 'DraftText': 'We will renew.'}); from taskuary import card
    with mock.patch.object(card, 'presses', lambda *a, **k: ('approve',)): assert metachat.buttons_of(s, tid) == ['Send', 'Dismiss']


def test_next_shows_the_row_under_his_place_and_reads_nothing(w):
    s, c = w; world(s); before = [(r['key'], r.get('unread')) for r in funnel.pile(s)['items']]
    got = [metachat.turn(s, f'l{i}', 'next', llm=brain('CALL: {"kind": "next", "params": {}}')) for i in range(2)]
    up = [r['item']['key'] for r in read(c)['talk'] if r['role'] == 'shown']; assert got == [{'state': 'done'}] * 2 and up and read(c)['walk']['focus'] == read(c)['talk'][-1]['id'] and [(r['key'], r.get('unread')) for r in funnel.pile(s)['items']] == before


def test_a_bare_yes_approves_nothing(w):
    s, c = w; tid = task(s, 'Offsite agenda'); rid = email(s, c, tid, 'gail@northwind.example', '09:00')
    metachat.turn(s, 'l1', 'yes', llm=brain('CALL: ' + json.dumps({'kind': 'confirm', 'params': {}}), 'Which one?'))
    assert s.get_review(rid)['Status'] == 'pending' and len(read(c)['decisions']) == 1


def test_a_line_he_addressed_himself_goes_there_with_no_model_and_the_page_can_ask_it_twice(w):
    s, c = w; tid = task(s, 'Venue')
    with mock.patch.object(llm, 'build_llm', side_effect=AssertionError('a model was asked')):
        for _ in range(2): assert c.post('/api/metachat/turn', json={'line_id': 'l1', 'text': 'Book the hall', 'to': tid}).status_code == 200
    assert lines(s, tid) == ['Book the hall'] and said(c) == [('user', 'Book the hall')]


def test_an_answer_typed_there_settles_that_question_once(w):
    s, c = w; tid = task(s, 'Renew the plan'); question(s, c, tid, '09:00'); d, = read(c)['decisions']
    for _ in range(2): c.post('/api/metachat/turn', json={'line_id': 'l1', 'text': 'Pro, yearly', 'to': tid, 'target': d['target']})
    assert not read(c)['decisions'] and lines(s, tid) == ['Pro, yearly'] and len(receipts(c)) == 1


def test_its_conversation_is_its_own_and_so_is_its_place(w):
    from taskuary import railwalk
    s, c = w; desk = general.dock_task(s)[0]['TaskId']; concierge.record(s, desk, 'user', 'from my phone'); was = railwalk.state(s)
    metachat.turn(s, 'l1', 'what is left?', llm=brain('Nothing is left.'))
    assert said(c) == [('user', 'what is left?'), ('assistant', 'Nothing is left.')]
    assert [r['text'] for r in concierge.history(s, desk)] == ['from my phone'] and railwalk.state(s) == was


def test_with_no_model_his_line_is_kept_and_answered_with_why(w):
    s, c = w
    with mock.patch.object(llm, 'build_llm', return_value=None): assert c.post('/api/metachat/turn', json={'line_id': 'l1', 'text': 'what is left?'}).status_code == 200
    got = said(c); assert got[0] == ('user', 'what is left?') and got[1][0] == 'assistant' and 'AI' in got[1][1]


def test_an_agent_done_today_is_there_with_its_task_closed(w):
    "All of them in one look: a finished agent stays beside his conversation for a day, its task closed since or not; one that never had an agent is not an agent."
    from taskuary import turnend
    s, c = w; now = time.time(); tid, bare, old = task(s, 'Card feed'), task(s, 'Buy milk'), task(s, 'Last week')
    for t, ago in ((tid, 60), (old, 3 * 86400)): turnend.begin(s, t, f't:{t}', {'started': now - ago - 9, 'began': now - ago - 9}, state='working'); turnend.end(s, t, f't:{t}', 'done', text='Done.', ended=now - ago)
    for t in (tid, bare, old): s.update_task(t, {'Status': 'done'}, 'owner')
    assert [d['tid'] for d in read(c)['done']] == [tid]


def test_each_answer_names_the_line_it_answers_and_the_done_are_all_counted(w, monkeypatch):
    "Two asked before the first was answered: the first answer is the first line's, wherever it lands. And the picture shows the newest done, its number all of them."
    from taskuary import metawalk
    s, c = w; line = lambda lid, text: metachat.turn(s, lid, text, llm=lambda system, user, *a, **k: ask(user))
    late = []
    def ask(user):
        if late: return 'Friday.'
        late.append(threading.Thread(target=line, args=('l2', 'When is it due?'))); late[0].start()
        while not s.get_operation('l2'): time.sleep(.01)
        mid = [(r['role'], r.get('state')) for r in read(c)['talk']]; assert mid == [('user', 'running')] * 2
        return 'Erin.'
    line('l1', 'Who sent this?'); late[0].join(30); got = {r['text']: r.get('for') for r in read(c)['talk'] if r['role'] == 'assistant'}; assert got == {'Friday.': 'l2', 'Erin.': 'l1'}
    monkeypatch.setattr(metachat, 'DONE', 2)
    for n in range(4): t = task(s, f'Job {n}'); s._exec("INSERT INTO chatlog (TaskId, Kind, Key, Body, At) VALUES (?, 'turn', ?, ?, ?)", (t, f't:{t}', json.dumps({'ended': time.time()}), time.time())); s.update_task(t, {'Status': 'done'}, 'owner')
    r = read(c); assert (len(r['done']), r['done_n']) == (2, 4)


def test_its_words_go_out_under_the_name_of_the_line_or_the_press_they_answer(w, monkeypatch):
    s, c = w; from taskuary import live; out = []; a = task(s, 'Offsite agenda'); email(s, c, a, 'gail@northwind.example', '09:00')
    monkeypatch.setattr(live, 'emit', lambda kind, **k: kind == live.WORDS and out.append((k['line'], k['text'])))
    def brain(store, trace=None, **k): return lambda system, user, *a, **kw: trace('words', 'x', 'Gail waits.') or 'Gail waits.'
    monkeypatch.setattr(concierge, 'brain', brain)
    c.post('/api/metachat/turn', json={'line_id': 'l1', 'text': 'What is left?'}); c.post('/api/metachat/focus', json={'do': 'begin', 'line_id': 'p1'}); assert out == [('l1', 'Gail waits.'), ('p1', 'Gail waits.')]
