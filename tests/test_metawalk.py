"""METACHAT'S WALK (taskuary/metawalk.py): what comes up and when, and what his own move on may read or close. The people are invented."""
import itertools, json, re, threading, time

import pytest
from fastapi.testclient import TestClient

from taskuary import channels, concierge, funnel, general, ingest, metachat, metawalk, origin, railwalk, server, terminal, workerstate
import walkworld
from taskuary.testing import Factory
from test_walk_table import world   # noqa: F401
from test_metachat import email, mcp, question, read, task, w   # noqa: F401


def mail(s, title, cid, tid=None, when='2026-12-27 08:00:00', body='The scanner is down.', who='erin@northwind.example', status='routed'):
    m = s.add_message({'TaskId': tid, 'ExternalId': f'{cid}-{when}-{title}', 'ConversationId': cid, 'Channel': 'email', 'Subject': title, 'FromName': 'Erin Blake', 'FromEmail': who,
                          'BodyText': body, 'SentAt': when, 'Status': status, 'Direction': 'in'})
    if tid: origin.raise_to(s, tid, 'trusted', 'owner')
    return m
def go(c, do, id=None, **kw):
    "His press, and - after a move on - his page asking for the next, as it does once the move is answered."
    for d in (do, 'on') if do == 'move' else (do,): r = c.post('/api/metachat/focus', json={'do': d, 'id': id, **kw}); assert r.status_code == 200, r.text
    return read(c)
def brings(rows, why=''): return f"{why}\nCALL: {json.dumps({'kind': 'next', 'params': {'rows': rows}})}" if rows else why          # ...what the coordinator says, and the rows it names with it
def pressed(user): return 'It is your turn to speak.' in user          # ...its turn after a press; else it answers a line of his
def shown(user): return [r for r in map(json.loads, (x for x in user.split('\n') if x.startswith('{'))) if 'row' in r]          # ...the rows the coordinator is shown
def other(user, f): return [r['row'] for r in shown(user) if r['title'] not in str(f) and r['title'] != 'The last 7 days'][:1]          # ...the first that is not what stands before him
def on(c):
    got = read(c); return next((r for r in got['talk'] if r['id'] == got['walk']['focus']), None)
def told(c): return [r for r in read(c)['talk'] if r.get('news')]
def says(s, c, text, leaves, at=None, lid='l1', **kw):
    "He types `text` with `at` on his table, and the model reads it as asking to move on (`leaves`) or not. -> what it was shown."
    heard = []
    def ai(system, user, *a, **k): heard.append((system, user)); return brings(other(user, on(c)), 'Next, then.') if leaves else 'All right.'
    metachat.turn(s, lid, text, at=at or on(c)['id'], llm=ai, **kw); return heard
def over(monkeypatch, why=''): monkeypatch.setattr(concierge, 'brain', lambda *a, **k: None)          # ...nobody chooses: the order there is


def test_nothing_comes_up_until_he_starts_and_then_the_oldest_approval_first(w):
    s, c = w
    plan, agenda = task(s, 'Renew the plan'), task(s, 'Offsite agenda'); question(s, c, plan, '08:00'); a = email(s, c, agenda, 'gail@northwind.example', '10:00')
    assert read(c)['walk'] == {'on': False, 'focus': None, 'ready': True, 'left': False} and go(c, 'on')['walk']['focus'] is None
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


@pytest.mark.parametrize('todo', [False, True])
def test_next_closes_nothing_whatever_its_thread_says_and_his_mark_done_closes_it_and_reopen_brings_it_back(w, monkeypatch, todo):
    s, c = w
    tid = task(s, 'Scanner is down'); mail(s, 'Scanner is down', 'c1', tid, body='It works again, close this.'); over(monkeypatch); go(c, 'begin'); f = on(c); assert f['item']['tid'] == tid, f
    if todo: s.set_task_checklist(tid, ['Order the part'], 'owner')
    go(c, 'move', f['id']); assert s.get_task(tid)['Status'] == 'open' and next(r for r in read(c)['talk'] if r['id'] == f['id'])['came']['did'] == 'kept'
    go(c, 'begin'); f = on(c); go(c, 'move', f['id'], done=True)
    assert s.get_task(tid)['Status'] == 'done' and next(r for r in read(c)['talk'] if r['id'] == f['id'])['came']['did'] == 'closed'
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


@pytest.mark.parametrize('done', [False, True])
def test_mail_that_lands_before_he_presses_is_brought_to_him_and_closes_nothing(w, done):
    s, c = w
    tid = task(s, 'Scanner is down'); mail(s, 'Scanner is down', 'c1', tid); go(c, 'begin'); f = on(c)
    mail(s, 'Re: Scanner is down', 'c1', tid, '2026-12-27 09:00:00', 'It is down again.'); go(c, 'move', f['id'], done=done)
    assert s.get_task(tid)['Status'] == 'open' and on(c)['item']['tid'] == tid and on(c)['id'] != f['id'] and on(c)['note'] == 'new'


@pytest.mark.parametrize('held', ['keep open', 'reply owed', 'note', 'nothing'])
def test_moving_on_closes_nothing_a_record_still_holds_open(w, monkeypatch, held):
    s, c = w
    sid = s.save_source({'Name': 'Vendor nudges', 'Type': 'workflow', 'ConfigJson': json.dumps({'keep_open': held == 'keep open'})}, 'owner')
    tid = task(s, 'Vendor nudges - Mon', Source='workflow', SourceRef=f'workflow:{sid}'); mail(s, 'Vendor nudges', 'c1', tid, body='All answered.')
    if held == 'reply owed': s.tag_task(tid, 'reply-owed', actor='triage')
    if held == 'note': s.add_waiting(tid, 'The landing went through.', 'router')
    go(c, 'begin'); f = on(c); assert f['item']['tid'] == tid; over(monkeypatch)
    go(c, 'move', f['id']); came = next(r for r in read(c)['talk'] if r['id'] == f['id'])['came']
    assert (s.get_task(tid)['Status'], came['did'], bool(came.get('why'))) == ('open', 'kept', held != 'nothing'), came


def test_a_message_still_with_triage_keeps_its_conversations_task_open(w, monkeypatch):
    s, c = w
    tid = task(s, 'Scanner is down'); mail(s, 'Scanner is down', 'c1', tid, body='It is solved.'); mail(s, "Scanner is down", "c1", None, '2026-12-27 09:00:00', 'Thanks!', status='triaging')
    go(c, 'begin'); f = on(c); assert f['item']['tid'] == tid; over(monkeypatch)
    go(c, 'move', f['id'], done=True); assert s.get_task(tid)['Status'] == 'open' and 'still being sorted' in str(next(r for r in read(c)['talk'] if r['id'] == f['id'])['came'])


def test_words_to_the_agent_of_what_is_on_his_table_let_the_walk_go_on(w, monkeypatch):
    s, c = w
    tid = task(s, 'Scanner is down'); mail(s, 'Scanner is down', 'c1', tid); go(c, 'begin'); assert on(c)['item']['tid'] == tid
    metachat.turn(s, 'l1', f'tell {metachat.task_ref(tid)} order the part'); assert next(r for r in read(c)['talk'] if r.get('item'))['came']['did'] == 'handed'
    monkeypatch.setattr(general, 'working', lambda st, t, said=False: int(t) == tid)
    go(c, 'on'); assert on(c) is None and s.get_task(tid)['Status'] != 'done'


@pytest.mark.parametrize('said', ['CALL: {"kind": "next", "params": {}}', 'CALL: {"kind": "close", "params": {}}', 'CALL: {"kind": "task.complete", "params": {}}', 'DECIDE: close'])
def test_what_the_model_makes_of_a_question_moves_and_closes_nothing(w, monkeypatch, said):
    s, c = w
    tid = task(s, 'Scanner is down'); mail(s, 'Scanner is down', 'c1', tid); go(c, 'begin'); f = on(c); over(monkeypatch)
    metachat.turn(s, 'l1', 'is this one finished?', llm=lambda *x, **y: said)
    assert s.get_task(tid)['Status'] == 'open' and on(c)['id'] == f['id'] and 'came' not in on(c)


def test_a_line_that_asks_to_move_on_is_that_press_in_any_words(w):
    s, c = w
    a = task(s, 'Renew the plan'); q = question(s, c, a, '08:00'); b = task(s, 'Scanner is down'); mail(s, 'Scanner is down', 'c1', b); go(c, 'begin'); assert on(c)['d']['tid'] == a
    heard = says(s, c, 'ok, next one', True); (_, u), = heard; assert 'ok, next one' in u and 'Which plan should I renew?' in u, 'one reader, asked once, with the question there'
    assert s.get_review(q)['Status'] == 'pending' and next(x for x in read(c)['talk'] if x.get('d'))['came']['did'] == 'waits'


@pytest.mark.parametrize('answer', ['{"leaves": false}', '{"leaves": "yes"}', 'Yes, move on.', None])
def test_a_line_not_plainly_read_as_a_move_is_an_ordinary_line_and_his_button_needs_no_model(w, monkeypatch, answer):
    s, c = w
    tid = task(s, 'Scanner is down'); mail(s, 'Scanner is down', 'c1', tid); go(c, 'begin'); f = on(c); shown = []
    monkeypatch.setattr(concierge, 'brain', lambda *a, **k: answer and (lambda *x, **y: answer)); monkeypatch.setattr(concierge, 'say', lambda st, text, **k: shown.append(text))
    metachat.turn(s, 'l1', 'move on', at=f['id']); assert shown == ['move on'] and on(c)['item'] == f['item'] and 'came' not in on(c)
    f = on(c); go(c, 'move', f['id']); assert next(r for r in read(c)['talk'] if r['id'] == f['id'])['came']['did'] == 'kept'


def test_his_words_answer_the_question_before_him_only_where_they_are_its_answer(w, monkeypatch):
    s, c = w; monkeypatch.setattr('taskuary.general.GeneralSession._send_prompt', lambda *a, **k: None)       # ...with no AI here its turn failed at once, now and then before the look (macOS CI, 2027-01-01)
    a = task(s, 'Renew the plan'); q = question(s, c, a, '08:00'); go(c, 'begin'); f = on(c); heard = []
    def ai(is_): return lambda system, user, *a, **k: heard.append(system) or ('CALL: {"kind": "agent.answer", "params": {"text": "x"}}' if is_ else 'It is $200 a month.')
    metachat.turn(s, 'l1', 'what does Basic cost?', at=f['id'], llm=ai(False)); assert s.get_review(q)['Status'] == 'pending' and on(c)['id'] == f['id'] and read(c)['talk'][-1]['text'] == 'It is $200 a month.', 'answered under it, the question stays where it was asked'
    metachat.turn(s, 'l2', 'the cheaper one', at=on(c)['id'], llm=ai(True)); r = next(x for x in read(c)['talk'] if x.get('line') == 'l2')
    assert s.get_review(q)['Status'] != 'pending' and (r['tid'], r['text']) == (a, 'the cheaper one') and len(heard) == 3, 'and it hears that it went, once'
    assert read(c)['walk']['focus'] is None, 'answered, it is history: nothing on the page waits on it'


def test_words_for_an_agent_move_nothing(w, monkeypatch):
    s, c = w
    monkeypatch.setattr('taskuary.general.GeneralSession._send_prompt', lambda *a, **k: None)       # ...with no AI here its turn failed at once, now and then before the look (macOS CI, 2027-01-01)
    a, b = task(s, 'Offsite agenda'), task(s, 'Venue'); email(s, c, a, 'gail@northwind.example', '09:00'); go(c, 'begin'); f = on(c)['id']
    assert not says(s, c, f'tell {metachat.task_ref(b)} to move on', True) and on(c)['id'] == f, 'whom it is for is said'


def test_asked_for_the_next_one_an_approval_above_his_place_is_it(w):
    s, c = w
    tid = task(s, 'Scanner is down'); mail(s, 'Scanner is down', 'c1', tid); go(c, 'begin'); assert on(c)['item']['tid'] == tid
    a = task(s, 'Venue'); email(s, c, a, 'erin@northwind.example', '10:00'); funnel.invalidate(); f = on(c)
    metachat.turn(s, 'l1', 'what is the next one?', llm=lambda *x, **y: 'CALL: {"kind": "next", "params": {}}')
    r = read(c)['talk'][-1]; assert r['d']['tid'] == a and on(c)['id'] == r['id'] and metawalk.state(s)['back'] == [f['id']], 'the card itself, and what he was on comes back after it'


def test_a_reply_with_no_conversation_of_its_own_is_read_by_its_subject(w, monkeypatch):
    s, c = w
    tid = task(s, 'Scanner is down'); mail(s, 'Scanner is down', None, tid, body='It is solved.'); go(c, 'begin'); f = on(c); assert f['item']['tid'] == tid; over(monkeypatch)
    mail(s, 'RE: Scanner is down', None, None, '2026-12-27 09:00:00', 'It is down again.', status='ignored'); go(c, 'move', f['id'])
    assert s.get_task(tid)['Status'] == 'open'


def test_a_quiet_thread_is_read_past_everything_else_that_came(w, monkeypatch):
    s, c = w
    tid = task(s, 'Scanner is down'); mail(s, 'Scanner is down (50%)', None, tid, '2026-12-01 08:00:00', 'It is solved.'); go(c, 'begin'); f = on(c); assert f['item']['tid'] == tid; over(monkeypatch)
    mail(s, 'AW:  Scanner is DOWN (50%)\u2003', None, None, '2026-12-02 09:00:00', 'It is down again.', status='ignored')
    with s.one_write():
        for n in range(401): mail(s, f'Offsite notes {n}', None, None, '2026-12-27 09:00:00', status='ignored')
    assert [m['BodyText'] for m in s.thread_messages(None, 'Re: scanner is down (50%)', whole=True)] == ['It is solved.', 'It is down again.'] and not s.thread_messages(None, 'is down (50%)', whole=True)
    go(c, 'move', f['id']); assert s.get_task(tid)['Status'] == 'open'


def test_his_new_mail_joins_no_old_task_by_a_common_subject(w):
    s, c = w
    tid = task(s, 'Access request'); mail(s, 'Access request', None, tid, '2026-12-01 08:00:00'); s.update_task(tid, {'Status': 'done'}, 'owner')
    with s.one_write():
        for n in range(401): mail(s, f'Offsite notes {n}', None, None, '2026-12-20 09:00:00', status='ignored')
    channels.ingest_own_message(s, {'external_id': 'out-1', 'channel': 'email', 'subject': 'Access request', 'body': 'Please add me to the portal.', 'conversation_id': 'c-new',
                                    'from_email': 'alex@northwind.example', 'to': ['gail@northwind.example'], 'sent_at': '2026-12-27 09:00:00'}, 'sent')
    m = s._one("SELECT * FROM message WHERE ExternalId='out-1'"); assert m and m['TaskId'] is None and not [x for x in s.list_comments(tid) if 'You replied' in str(x['Body'])]


def test_filing_by_subject_reads_the_newest_mail_and_the_closing_check_reads_it_all(w):
    s, _ = w; mail(s, 'Access request', None, None, '2026-12-01 08:00:00', 'old')
    with s.one_write():
        for n in range(400): mail(s, f'Offsite notes {n}', None, None, '2026-12-20 09:00:00', status='ignored')
    assert s.thread_messages(None, 'Access request') == [] and [m['BodyText'] for m in s.thread_messages(None, 'Access request', whole=True)] == ['old']


def test_the_seventh_to_do_ticked_is_news_too(w, monkeypatch):
    s, c = w
    tid = task(s, 'Scanner is down'); mail(s, 'Scanner is down', 'c1', tid); s.set_task_checklist(tid, [f'Step {n}' for n in range(8)], 'owner'); over(monkeypatch, ''); go(c, 'begin'); go(c, 'move', on(c)['id']); assert on(c) is None
    s.tick_checklist_item(tid, s.task_checklist(tid)[6]['id'], True, 'owner'); go(c, 'on'); assert on(c)['item']['tid'] == tid


def test_what_show_took_him_from_is_what_comes_next(w):
    s, c = w
    tid = task(s, 'Scanner is down'); mail(s, 'Scanner is down', 'c1', tid); go(c, 'begin'); assert on(c)['item']['tid'] == tid
    email(s, c, task(s, 'Venue'), 'erin@northwind.example', '10:00'); go(c, 'show', read(c)['decisions'][0]['id']); funnel.invalidate()
    assert (metawalk.coming(s, funnel.pile(s)['items']) or {}).get('tid') == tid
    go(c, 'move', on(c)['id']); assert on(c)['item']['tid'] == tid


def test_a_to_do_ticked_since_he_left_it_open_brings_it_back_once(w, monkeypatch):
    s, c = w
    tid = task(s, 'Scanner is down'); mail(s, 'Scanner is down', 'c1', tid); s.set_task_checklist(tid, ['Order the part', 'Fit it'], 'owner'); over(monkeypatch, ''); go(c, 'begin'); f = on(c)
    a, b = s.task_checklist(tid); s.tick_checklist_item(tid, a['id'], True, 'owner'); go(c, 'move', f['id'])
    walk = read(c)['walk']; assert on(c) is None and not walk['ready'], 'what he ticked before he left it is no news'
    s.tick_checklist_item(tid, b['id'], True, 'owner'); go(c, 'on'); assert on(c)['item']['tid'] == tid


def test_two_tabs_move_on_once_and_a_restart_keeps_his_table(w):
    s, c = w
    for t, at_ in (('Offsite agenda', '09:00'), ('Venue', '10:00'), ('Badges', '11:00')): email(s, c, task(s, t), 'gail@northwind.example', at_)
    go(c, 'begin'); first = on(c)['id']; go(c, 'move', first); second = on(c); go(c, 'move', first)
    assert on(c) == second and second['d']['title'] == 'Venue', 'the other tab pressed for what is no longer there'
    metachat._KEPT.clear(); funnel.invalidate(); funnel.forget_states(); go(c, 'on'); assert on(c) == second


def test_move_on_typed_in_a_tab_that_shows_another_thing_closes_nothing(w, monkeypatch):
    s, c = w
    tid = task(s, 'Scanner is down'); mail(s, 'Scanner is down', 'c1', tid); a = task(s, 'Venue'); email(s, c, a, 'erin@northwind.example', '10:00')
    monkeypatch.setattr(concierge, 'brain', lambda *a, **k: None)
    say = lambda lid, at: c.post('/api/metachat/turn', json={'line_id': lid, 'text': 'Move on', 'at': at})
    go(c, 'begin'); first = on(c)['id']; go(c, 'move', first); assert on(c)['item']['tid'] == tid; now = on(c)['id']
    for n, at in enumerate((first, None)): assert say(f'l{n}', at).status_code == 200 and s.get_task(tid)['Status'] == 'open' and on(c)['id'] == now
    assert say('l0', now).status_code == 409, 'the same line, said of something else, is another line'
    monkeypatch.setattr(concierge, 'brain', lambda *a, **k: lambda system, user, **y: brings(other(user, on(c)), 'Venue, then.')); say('l3', now); assert s.get_task(tid)['Status'] == 'open' and (on(c) or {}).get('id') != now, 'his words move on, and close nothing'


@pytest.mark.parametrize('who', ['you', 'github'])
def test_a_task_with_items_left_stays_open_whoever_they_wait_on(w, monkeypatch, who):
    s, c = w
    from taskuary import batch
    tid = task(s, 'Three pull requests'); mail(s, 'Three pull requests', 'c1', tid); go(c, 'begin'); f = on(c); over(monkeypatch)
    monkeypatch.setattr(batch, 'left', lambda st, t: [{'what': '#12: needs a change', 'on': who}] if t['TaskId'] == tid else [])
    go(c, 'move', f['id']); row = next(r for r in read(c)['talk'] if r['id'] == f['id'])
    assert s.get_task(tid)['Status'] == 'open' and row['came']['did'] == 'kept' and '#12: needs a change' in row['came']['why']


@pytest.mark.parametrize('on_task', [True, False])
def test_the_whole_conversation_is_read_and_one_who_wrote_there_since_keeps_it_open(w, monkeypatch, on_task):
    s, c = w
    tid = task(s, 'Scanner is down'); mail(s, 'Scanner is down', 'c1', tid); other = task(s, 'Badge printer') if on_task else None
    for n in range(14): mail(s, f'Re: Scanner is down {n}', 'c1', tid, f'2026-12-27 08:{n + 10}:00', ('x' * 1600 + ' IT IS BACK') if n == 0 else 'Fine here.')
    mail(s, 'Re: Scanner is down', 'c1', other, '2026-12-27 08:05:00', 'NOT ON MY FLOOR', status='routed' if on_task else 'ignored')
    said = metawalk._words(s, tid); assert 'IT IS BACK' in said and 'NOT ON MY FLOOR' in said
    f = go(c, 'begin') and to(c, tid); mail(s, 'Re: Scanner is down', 'c1', other, '2026-12-27 09:00:00', 'It is down again.', status='routed' if on_task else 'ignored')
    go(c, 'move', f['id'], done=True); assert s.get_task(tid)['Status'] == 'open'


def test_a_conversation_too_long_to_read_whole_closes_nothing(w, monkeypatch):
    s, c = w
    tid = task(s, 'Scanner is down'); mail(s, 'Scanner is down', 'c1', tid, body='x' * (metawalk.WHOLE + 1)); go(c, 'begin'); f = on(c); over(monkeypatch)
    go(c, 'move', f['id']); assert s.get_task(tid)['Status'] == 'open'


def test_what_show_took_him_from_comes_back_as_it_is_by_then(w, monkeypatch):
    s, c = w
    tid = task(s, 'Scanner is down'); mail(s, 'Scanner is down', 'c1', tid); go(c, 'begin'); f = on(c); assert f['item']['tid'] == tid
    a = task(s, 'Venue'); r = email(s, c, a, 'erin@northwind.example', '10:00'); go(c, 'show', read(c)['decisions'][0]['id'])
    mid = mail(s, 'Re: Scanner is down', 'c1', tid, '2026-12-27 09:00:00', 'It is down again.'); funnel.invalidate(); c.post(f'/api/reviews/{r}/decide', json={'verb': 'reject'}); go(c, 'on')
    got = on(c); assert got['item']['tid'] == tid and got['item']['mid'] == mid and got['note'] == 'new'


def test_a_card_that_did_what_he_pressed_is_no_move_on(w, monkeypatch):
    s, c = w
    tid = task(s, 'Scanner is down'); mail(s, 'Scanner is down', 'c1', tid); go(c, 'begin'); f = on(c); over(monkeypatch)
    go(c, 'did', f['id']); assert s.get_task(tid)['Status'] == 'open' and on(c)['id'] == f['id'] and not read(c)['walk']['ready']
    monkeypatch.setattr(general, 'working', lambda st, t, said=False: int(t) == tid); go(c, 'did', f['id'])
    assert next(r for r in read(c)['talk'] if r['id'] == f['id'])['came']['did'] == 'handed' and s.get_task(tid)['Status'] == 'open'


def test_an_agent_he_starts_from_its_card_has_it_from_the_start_whatever_his_page_hears(w, monkeypatch):
    s, c = w
    tid = task(s, 'Scanner is down'); m = mail(s, 'Scanner is down', 'c1', tid); go(c, 'begin'); f = on(c); monkeypatch.setattr(server, '_no_brain', lambda *a, **k: '')
    monkeypatch.setattr(server, '_dispatch_one', lambda *a: {'dispatch': 'assistant', 'started': True, 'turn': True, 'taskId': tid})        # ...and it is done before anything else is asked
    assert c.post(f'/api/messages/{m}/dispatch', json={'kind': 'general'}).status_code == 200
    assert next(r for r in read(c)['talk'] if r['id'] == f['id'])['came']['did'] == 'handed' and s.get_task(tid)['Status'] == 'open'


@pytest.mark.parametrize('how', ['a stranger', 'a stranger, from MetaChat', 'nothing new'])
def test_an_agent_that_was_given_nothing_is_not_said_to_have_it(w, monkeypatch, how):
    from types import SimpleNamespace
    s, c = w
    tid = task(s, 'Scanner is down'); m = mail(s, 'Scanner is down', 'c1', tid); go(c, 'begin'); f = on(c); monkeypatch.setattr(server, '_no_brain', lambda *a, **k: '')
    if how == 'nothing new':
        monkeypatch.setattr(general, 'history', lambda *a, **k: [{'role': 'user', 'text': 'Look at it.'}])
        monkeypatch.setattr(general, 'start_session', lambda *a, **k: SimpleNamespace(provider='test', model='', info=lambda **k: {}))
    else: monkeypatch.setattr(origin, 'hold', lambda *a, **k: {'line': 'Held until you trust the sender.'}); monkeypatch.setattr(origin, 'keeps_him', lambda *a, **k: {'line': 'Held until you trust the sender.'})
    if how.endswith('MetaChat'): metachat.turn(s, 'l1', f'tell {metachat.task_ref(tid)} order the part')
    else:
        r = c.post(f'/api/messages/{m}/dispatch', json={'kind': 'general', **({'instruction': 'Order the part.'} if how == 'a stranger' else {})}); assert r.status_code == 200, r.text
    assert on(c)['id'] == f['id'] and 'came' not in on(c)


def test_what_he_left_open_is_still_there_to_walk_through(w, monkeypatch):
    s, c = w
    tid = task(s, 'Scanner is down'); mail(s, 'Scanner is down', 'c1', tid); over(monkeypatch, ''); go(c, 'begin'); go(c, 'move', on(c)['id'])
    walk = read(c)['walk']; assert walk == {'on': True, 'focus': None, 'ready': False, 'left': True}; go(c, 'begin'); assert on(c)['item']['tid'] == tid


@pytest.fixture
def day(world):
    s, src = world; return s, src, TestClient(server.app)           # ...its store and no live runs are `world`'s: patched again here, they outlived the test
def keys(f): return [f['item']['key']] if 'item' in f else [f['d']['id']] if 'd' in f else [x['key'] for x in f['news']]
def through(c):
    "He presses Next until nothing is left. -> what stood on his table, in order."
    seen = []
    while (f := on(c)) and len(seen) < 60: seen.append(f); go(c, 'move', f['id'])
    return seen
def test_a_whole_day_comes_up_a_thing_at_a_time_each_once_and_what_he_read_can_be_brought_back(day, monkeypatch):
    s, src, c = day; monkeypatch.setattr(concierge, 'brain', lambda *a, **k: None); go(c, 'begin'); seen = through(c); ks = [k for f in seen for k in keys(f)]
    rv = seen[0]['d']['id']; assert ks.count(rv) == 2 and len(ks) == len(set(ks)) + 1 and len(seen) < 60, 'the card he passed came back, once'
    batch = next(f for f in seen if 'news' in f); assert [k for k, _ in itertools.groupby(x['under'] for x in batch['news'])] == ['Finished', 'Reports', 'Advisor', 'FYI'], batch
    came = {r['id']: r['came']['did'] for r in read(c)['talk'] if r['role'] == 'shown'}; assert set(came.values()) <= {'waits', 'read', 'kept'} and came[batch['id']] == 'read'
    assert s.get_task(src['T1']['tid'])['Status'] == 'open'
    walkworld.reconcile(s); left = walkworld.rows(s); assert not any(walkworld.matches(r, src[x]) for r in left for x in ('F1', 'R1', 'I1', 'D1')) and any(walkworld.matches(r, src['T4']) for r in left)
    back = s.unread_funnel_item; monkeypatch.setattr(s, 'unread_funnel_item', lambda k: False)
    assert c.post('/api/metachat/focus', json={'do': 'reopen', 'id': batch['id']}).status_code == 409 and not next(r for r in read(c)['talk'] if r['id'] == batch['id'])['came'].get('undone')
    monkeypatch.setattr(s, 'unread_funnel_item', back); go(c, 'reopen', batch['id']); walkworld.reconcile(s)
    assert any(walkworld.matches(r, src['F1']) for r in walkworld.rows(s)) and c.post('/api/metachat/focus', json={'do': 'reopen', 'id': batch['id']}).status_code == 409, 'once'


def to(c, tid):
    "Walks until task `tid` is on his table."
    for _ in range(40):
        f = on(c)
        if f is None or f.get('item', {}).get('tid') == tid: return f
        go(c, 'move', f['id'])
def test_finished_work_is_told_once_a_finish_and_a_task_opened_since_comes_as_a_task(day, monkeypatch):
    s, src, c = day; tid = src['D1']['tid']; over(monkeypatch, ''); go(c, 'begin'); through(c); finishes = lambda: [x for n in told(c) for x in n['news'] if x['tid'] == tid]
    [x] = finishes(); assert x['summary'] and x['turn'] == metawalk._turn(s, tid) and s.get_task(tid)['Status'] == 'done'
    general.reopen(s, tid); walkworld.reconcile(s); go(c, 'on'); assert to(c, tid)['item']['kind'] != 'agentdone'; go(c, 'move', on(c)['id']); assert to(c, tid) is None
    time.sleep(1.1); walkworld.agent_closes(s, src, 'D1'); walkworld.reconcile(s); assert read(c)['walk']['ready']; go(c, 'on'); through(c); assert len(finishes()) == 2, 'it finished again'
    go(c, 'on'); assert len(finishes()) == 2 and on(c) is None and not read(c)['walk']['ready'], 'told once'


def notice(s, subject, cid):
    f = Factory(s); f.actor = 'triage'
    f.route(f.message(task_id=None, status='filed', subject=subject, from_name='Paula Vance', from_email='paula@northwind.example', sent_at='2026-12-27 09:00:00',
                      body=f'{subject}: nothing to do.', conversation_id=cid), None, 'file', 'information, nothing to do'); walkworld.reconcile(s)
@pytest.fixture
def jobs(w):
    "Ten open tasks."
    s, c = w
    tids = [task(s, f'Floor job {n}') for n in range(10)]
    for n, tid in enumerate(tids): mail(s, f'Floor job {n}', f'j{n}', tid, f'2026-12-27 08:{n:02}:00', body=f'Please see to job {n}.')
    walkworld.reconcile(s); return s, c, tids
@pytest.fixture
def busy(jobs):
    "...and under them two FYIs and a report."
    s, c, tids = jobs
    notice(s, 'The lift is fixed', 'n1'); notice(s, 'New parking plan', 'n2'); Factory(s).report_row(title='Northwind headcount by site'); walkworld.reconcile(s); return s, c, tids
def titles(c): return [[x['title'] for x in r['news']] for r in told(c)]
def test_with_no_model_what_only_informs_him_comes_up_together_and_is_read_by_his_next_alone(busy, monkeypatch):
    s, c, tids = busy; monkeypatch.setattr(concierge, 'brain', lambda *a, **k: None); go(c, 'begin'); [first] = titles(c)
    assert len(first) == 3 and {'The lift is fixed', 'New parking plan'} < set(first) and first[0].startswith('Northwind headcount') and 'news' in on(c)
    for _ in range(3): go(c, 'on')
    assert unread(s) == 3 and all(s.get_task(t)['Status'] == 'open' for t in tids), 'on his screen is not read'
    go(c, 'move', on(c)['id']); assert not unread(s) and len(told(c)[0]['came']['keys']) == 3 and on(c)['item']['tid'] == tids[0]
    was = on(c)['id']; notice(s, 'The gate code changed', 'n3'); go(c, 'on'); assert on(c)['id'] == was and not read(c)['walk']['ready'], 'nothing moves under him'
    go(c, 'move', was); assert titles(c)[1:] == [['The gate code changed']]; go(c, 'move', on(c)['id']); assert on(c)['item']['tid'] == tids[1]
    metawalk._GO = threading.RLock(); funnel.invalidate(); funnel.forget_states(); go(c, 'on'); go(c, 'begin'); through(c); assert len(told(c)) == 2, 'nor after a restart, or a new start'


def unread(s): walkworld.reconcile(s); return sum(r['kind'] in ('fyi', 'report') for r in walkworld.rows(s))
def test_his_next_reads_what_he_was_shown_and_only_as_he_was_shown_it(busy, monkeypatch):
    s, c, _ = busy; monkeypatch.setattr(concierge, 'brain', lambda *a, **k: None); go(c, 'begin'); f = on(c)
    mail(s, 'New parking plan', 'n2', None, '2026-12-27 11:00:00', 'Bay 4 is yours now.', status='filed'); walkworld.reconcile(s); go(c, 'move', f['id'])
    assert unread(s) == 1 and titles(c)[1:] == [['New parking plan']], 'more was said there since: that is news again'
    go(c, 'reopen', f['id']); assert unread(s) == 3


def test_nothing_he_was_shown_leaves_his_conversation_and_what_is_older_can_be_asked_for(busy, monkeypatch):
    s, c, _ = busy; monkeypatch.setattr(concierge, 'brain', lambda *a, **k: None); go(c, 'begin'); go(c, 'move', on(c)['id']); first = read(c); [n] = told(c)
    for i in range(metachat.SHOWN + 20): metawalk._add(s, {'news': [], 'marks': {}, 'after': 0, 'came': {'did': 'read', 'keys': []}})
    s._exec("UPDATE operation SET CreatedAt='2099-01-02 08:00:00' WHERE rowid > (SELECT rowid FROM operation WHERE OpId=?) AND OpId<>?", (n['id'], first['walk']['focus']))
    page = lambda since: c.get('/api/metachat', params={'since': since}).json(); ids = lambda p: [r['id'] for r in p['talk']]
    assert n['id'] in ids(page(first['since'])), 'a page that drew it keeps it'
    late = page(0); assert n['id'] not in ids(late) and first['walk']['focus'] in ids(late) and late['earlier'] and n['id'] in ids(page(late['earlier'])) and not page(late['earlier'])['earlier']


def test_the_model_chooses_across_everything_and_an_approval_comes_with_what_he_needs_to_decide_it(busy, monkeypatch):
    s, c, t = busy; a = email(s, c, t[5], 'gail@northwind.example', '10:00'); small = {'The lift is fixed', 'New parking plan'}
    asked = picks(monkeypatch, lambda rows: brings([r['row'] for r in rows if r['title'] in small], 'Two small changes on the floor.')); go(c, 'begin')
    assert {x['title'] for x in on(c)['news']} == small and on(c)['why'] == 'Two small changes on the floor.' and len(asked) == 1, 'small things to know, over a card that waits'
    [card] = [r for r in asked[0] if 'waits_for_their_press' in r]; assert card['title'] == 'Floor job 5' and card['on_its_card'] == s.get_review(a)['DraftText']
    asked = picks(monkeypatch, named('Floor job 5', 'Gail asked for the date. I would send it.')); go(c, 'move', on(c)['id'])
    assert on(c)['d']['rids'] == [a] and on(c)['why'] == 'Gail asked for the date. I would send it.' and len(asked) == 1
def test_an_approval_no_model_spoke_for_comes_with_what_its_task_is_about(w, monkeypatch):
    s, c = w; tid = task(s, 'Venue', Summary='Gail needs the room for Tuesday.'); email(s, c, tid, 'gail@northwind.example', '10:00'); monkeypatch.setattr(concierge, 'brain', lambda *a, **k: None)
    go(c, 'begin'); assert 'Gail needs the room for Tuesday.' in on(c)['why']


def picks(monkeypatch, answer):
    "The model picks as `answer(rows)` says. -> what it was shown, each time it was asked."
    asked = []
    def ai(system, user, *a, **k):
        if not pressed(user): return ''
        asked.append([json.loads(x) for x in user.split('\n') if x.startswith('{')]); return answer([r for r in asked[-1] if 'row' in r])
    monkeypatch.setattr(concierge, 'brain', lambda *a, **k: ai); return asked
def named(title, why='Gail waits on it.'): return lambda rows: brings([next((r['row'] for r in rows if r['title'] == title), 99)], why)
def test_what_comes_next_is_the_row_a_model_names_with_why_asked_once_a_move(busy, monkeypatch):
    s, c, tids = busy; asked = picks(monkeypatch, named('Floor job 7')); go(c, 'begin')
    assert on(c)['item']['tid'] == tids[7] and on(c)['why'] == 'Gail waits on it.' and len(asked) == 1 and len(asked[0]) == 14
    job = next(r for r in asked[0] if r['title'] == 'Floor job 0'); assert job | {'since': '', 'row': 0} == {'row': 0, 'ref': metachat.task_ref(tids[0]), 'section': 'Tasks', 'state': 'open', 'title': 'Floor job 0', 'who': 'Erin Blake', 'why': job['why'], 'preview': 'Please see to job 0.', 'since': '', 'last_letter': job['last_letter']}
    for _ in range(3): read(c); go(c, 'on')
    metachat._named(s, 'next', {}); assert len(asked) == 1, 'reading the page, and a question about what is next, ask nothing'
    go(c, 'move', on(c)['id']); assert len(asked) == 2 and len(asked[1]) == 13 and len(on(c)['news']) == 3 and 'why' not in on(c), 'a pick that names no row: the order there is, and no reason'
    assert all(s.get_task(t)['Status'] == 'open' for t in tids)


@pytest.mark.parametrize('answer', [brings([0], 'x'), brings([99], 'x'), brings(['2']), brings([True]), brings(3), '', None])
def test_a_pick_that_names_no_row_or_no_model_is_the_order_there_is(busy, monkeypatch, answer):
    s, c, tids = busy; picks(monkeypatch, lambda rows: answer) if answer else monkeypatch.setattr(concierge, 'brain', lambda *a, **k: None)
    go(c, 'begin'); assert len(on(c)['news']) == 3 and 'why' not in on(c); go(c, 'move', on(c)['id']); assert on(c)['item']['tid'] == tids[0]


def test_a_row_gone_as_it_was_picked_is_not_brought(jobs, monkeypatch):
    s, c, tids = jobs; email(s, c, tids[5], 'gail@northwind.example', '10:00')
    def gone(rows): s.update_task(tids[7], {'Status': 'done'}, 'owner'); walkworld.reconcile(s); return named('Floor job 7')(rows)
    asked = picks(monkeypatch, gone); go(c, 'begin'); assert len(asked) == 1 and on(c)['d']['tid'] == tids[5] and on(c).get('why') != 'Gail waits on it.'


def test_two_tabs_that_ask_at_once_are_one_pick(busy, monkeypatch):
    s, c, tids = busy; asked = picks(monkeypatch, lambda rows: time.sleep(.5) or named('Floor job 7')(rows)); metawalk._start(s)
    ts = [threading.Thread(target=metawalk.advance, args=(s,)) for _ in range(2)]; [t.start() for t in ts]; [t.join() for t in ts]
    assert len(asked) == 1 and on(c)['item']['tid'] == tids[7] and sum('item' in r for r in read(c)['talk']) == 1


def sweeps(monkeypatch, ns, advice):
    "The model names the tasks `ns` as old, then says `advice[n]` of each: (is, why, until). -> the words it was shown of them."
    heard = []
    def ai(system, user, *a, **k):
        if pressed(user): got = [r['row'] for r in map(json.loads, (x for x in user.split('\n') if x.startswith('{'))) if r['title'] in {f'Floor job {n}' for n in ns}]; return brings(got, 'Nobody wrote on these in months.' if got else '')
        if metawalk.ADVICE not in user: return '{}'
        heard.append(user); rows = [json.loads(x) for x in user.split('\n') if x.startswith('{"row"')]
        said = [(r['row'], advice.get(int(r['task'].split()[-1]))) for r in rows]
        return json.dumps({'tasks': [{'row': n, 'is': a[0], 'why': a[1], 'until': (a + ('',))[2]} for n, a in said if a]})
    monkeypatch.setattr(concierge, 'brain', lambda *a, **k: ai); return heard
OLD = {1: ('over', 'Erin says it is done.'), 2: ('over', 'The site closed.'), 3: ('later', 'It starts in spring.', '2027-03-01')}
def settles(c, f, **word):
    "His approval of the list as it stood before him - its own words, but for these - and his page asking for the next."
    stood = {str(x['tid']): {'is': x['is'], 'until': x['until']} for x in f['sweep']} | (f.get('word') or {}) | {k[1:]: v for k, v in word.items()}
    if word: c.post('/api/metachat/focus', json={'do': 'word', 'id': f['id'], 'word': {k[1:]: v for k, v in word.items()}})
    r = c.post('/api/metachat/focus', json={'do': 'settle', 'id': f['id'], 'word': stood}); c.post('/api/metachat/focus', json={'do': 'on'}); return r
def test_old_open_tasks_are_gone_through_together_and_one_word_of_his_closes_and_puts_away_only_what_he_was_shown(jobs, monkeypatch):
    s, c, t = jobs; s.set_task_checklist(t[2], ['Send the keys back'], 'owner'); heard = sweeps(monkeypatch, [1, 2, 3, 4], OLD); go(c, 'begin'); f = on(c)
    assert [(x['tid'], x['is'], x['until']) for x in f['sweep']] == [(t[1], 'over', ''), (t[2], 'over', ''), (t[3], 'later', '2027-03-01'), (t[4], 'wanted', '')] and f['why'].startswith('Nobody')
    assert 'It has to-dos open' in next(x for x in f['sweep'] if x['tid'] == t[2])['why'], 'said before his press, which ticks them as Mark done does everywhere'
    assert 'Please see to job 3.' in heard[0] and 'it has to-dos open' in heard[0] and all(s.get_task(i)['Status'] == 'open' and not s.get_task(i)['RemindAt'] for i in t), 'advice closes nothing'
    word = {f't{x["tid"]}': {'is': x['is'], 'until': x['until']} for x in f['sweep']} | {f't{t[9]}': {'is': 'over'}}; assert settles(c, f, **word).status_code == 200
    came = next(r for r in read(c)['talk'] if r['id'] == f['id'])['came']['each']; assert [came[str(t[n])]['did'] for n in (1, 2, 3, 4)] == ['closed', 'closed', 'later', 'kept']
    assert [n for n in range(10) if s.get_task(t[n])['Status'] != 'open'] == [1, 2] and s.get_task(t[3])['RemindAt'].startswith('2027-03-01'), 'the one he was not shown stays, whatever the page sent'
    assert next(r for r in read(c)['talk'] if r['id'] == f['id'])['word'][str(t[3])] == {'is': 'later', 'until': '2027-03-01'} and str(t[9]) not in next(r for r in read(c)['talk'] if r['id'] == f['id'])['word']
    assert settles(c, f, **word).status_code == 409 and on(c)['item']['tid'] in t and len(heard) == 1, 'once, and the walk goes on'
    c.post('/api/metachat/focus', json={'do': 'reopen', 'id': f['id'], 'tid': t[1]}); assert s.get_task(t[1])['Status'] == 'open'
    assert c.post('/api/metachat/focus', json={'do': 'reopen', 'id': f['id'], 'tid': t[1]}).status_code == 409


def test_moving_on_from_the_list_changes_nothing_and_only_something_new_brings_one_of_it_up(jobs, monkeypatch):
    s, c, t = jobs; heard = sweeps(monkeypatch, [1, 2, 3], OLD); go(c, 'begin'); f = on(c); go(c, 'move', f['id'])
    assert next(r for r in read(c)['talk'] if r['id'] == f['id'])['came']['did'] == 'kept' and all(s.get_task(i)['Status'] == 'open' and not s.get_task(i)['RemindAt'] for i in t)
    assert on(c)['item']['tid'] == t[0] and len(heard) == 1; mail(s, 'Floor job 2', 'j2', t[2], '2026-12-27 10:00:00', 'It leaks again.'); walkworld.reconcile(s)
    assert to(c, t[2]) and not any((r.get('item') or {}).get('tid') in (t[1], t[3]) for r in read(c)['talk'])


def test_what_he_keeps_is_in_no_list_again_and_comes_up_only_for_something_new(jobs, monkeypatch):
    s, c, t = jobs; sweeps(monkeypatch, [1, 2, 3], OLD); go(c, 'begin'); f = on(c); assert settles(c, f, **{f't{t[n]}': {'is': 'wanted'} for n in (1, 2, 3)}).status_code == 200
    assert not {g['item']['tid'] for g in through(c)} & set(t[1:4]) and all(s.get_task(i)['Status'] == 'open' for i in t)
    for n in (1, 2): mail(s, f'Floor job {n}', f'j{n}', t[n], '2026-12-27 10:00:00', 'Any news?')
    walkworld.reconcile(s); go(c, 'on'); assert {g['item']['tid'] for g in through(c)} == {t[1], t[2]}


def test_what_he_chose_on_the_list_is_there_after_a_visit_a_reload_and_a_restart(jobs, monkeypatch):
    s, c, t = jobs; sweeps(monkeypatch, [1, 2, 3], OLD); go(c, 'begin'); f = on(c); say = lambda **w: c.post('/api/metachat/focus', json={'do': 'word', 'id': f['id'], 'word': {str(t[int(k[1:])]): v for k, v in w.items()}})
    say(n1={'is': 'wanted'}); say(n3={'is': 'later', 'until': '2027-04-01'}, n9={'is': 'over'}); a = email(s, c, t[6], 'gail@northwind.example', '10:00'); go(c, 'show', read(c)['decisions'][0]['id'])
    c.post(f'/api/reviews/{a}/decide', json={'verb': 'reject'}); metawalk._GO = threading.RLock(); funnel.invalidate(); funnel.forget_states(); go(c, 'on'); g = on(c)
    assert g['id'] != f['id'] and next(r for r in read(c)['talk'] if r['id'] == f['id'])['came']['did'] == 'below' and read(c)['talk'][-1]['id'] == g['id'], 'it comes again at the foot, never above his newest'
    assert g['word'] == {str(t[1]): {'is': 'wanted', 'until': ''}, str(t[3]): {'is': 'later', 'until': '2027-04-01'}} and sum('sweep' in r and 'came' not in r for r in read(c)['talk']) == 1; f = g
    assert all(s.get_task(i)['Status'] == 'open' for i in t) and not s.get_task(t[3])['RemindAt']; go(c, 'move', f['id']); assert say(n1={'is': 'over'}).status_code == 409


@pytest.mark.parametrize('change', [{'RemindAt': '2027-06-01'}, {'DueAt': '2027-05-01'}, {'Title': 'Floor job 3, the big one'}, 'his words'])
def test_a_task_changed_in_another_tab_since_the_list_was_drawn_is_left_as_it_is(jobs, monkeypatch, change):
    s, c, t = jobs; sweeps(monkeypatch, [1, 2, 3], OLD); go(c, 'begin'); f = on(c); s.add_comment(t[3], 'owner', 'owner', 'Keep this one going.') if change == 'his words' else s.update_task(t[3], change, 'owner')
    was = s.get_task(t[3]); settles(c, f, **{f't{x["tid"]}': x for x in f['sweep']}); assert s.get_task(t[3]) == was and s.get_task(t[1])['Status'] == 'done'
    assert next(r for r in read(c)['talk'] if r['id'] == f['id'])['came']['each'][str(t[3])] == {'did': 'kept', 'why': 'it changed since you were shown it'}


def test_a_task_that_moved_since_he_was_shown_it_stays(jobs, monkeypatch):
    s, c, t = jobs; sweeps(monkeypatch, [1, 2, 3], OLD); go(c, 'begin'); f = on(c); mail(s, 'Re: Floor job 1', 'j1', None, '2026-12-27 10:00:00', 'It broke again.'); mail(s, 'Floor job 3', 'j3', t[3], '2026-12-27 10:00:00', 'Sooner please.')
    settles(c, f, **{f't{x["tid"]}': x for x in f['sweep']}); assert [s.get_task(t[n])['Status'] for n in (1, 2, 3)] == ['open', 'done', 'open'] and not s.get_task(t[3])['RemindAt']


def test_the_list_stands_through_a_restart_and_a_visit_and_words_on_a_later_day_need_the_day(jobs, monkeypatch):
    s, c, t = jobs; sweeps(monkeypatch, [1, 2, 3], {**OLD, 3: ('later', 'Spring.', 'some day')}); go(c, 'begin'); f = on(c); assert f['sweep'][2]['until'] == ''
    metawalk._SAID.clear(); metawalk._GO = threading.RLock(); funnel.invalidate(); funnel.forget_states(); go(c, 'on'); assert on(c)['id'] == f['id']
    a = email(s, c, t[6], 'gail@northwind.example', '10:00'); go(c, 'show', read(c)['decisions'][0]['id']); c.post(f'/api/reviews/{a}/decide', json={'verb': 'reject'}); go(c, 'on'); g = on(c); assert [x['tid'] for x in g['sweep']] == t[1:4]
    settles(c, g, **{f't{t[3]}': {'is': 'later'}}); assert next(r for r in read(c)['talk'] if r['id'] == g['id'])['came']['each'][str(t[3])] == {'did': 'kept', 'why': 'no day was given'}


@pytest.mark.parametrize('said', ['no advice', 'too long'])
def test_with_no_advice_to_give_the_first_of_them_comes_up_by_itself(jobs, monkeypatch, said):
    s, c, t = jobs; sweeps(monkeypatch, [4, 5], {4: ('over', 'Done.')}); inner = metawalk._reads
    if said == 'too long': monkeypatch.setattr(metawalk, 'WHOLE', 10)
    else: monkeypatch.setattr(metawalk, '_reads', lambda *a, **k: {})
    go(c, 'begin'); assert on(c)['item']['tid'] == t[4] and 'why' not in on(c)


def test_a_report_that_needs_him_and_mail_nobody_could_sort_are_things_of_their_own(busy, monkeypatch):
    s, c, _ = busy; monkeypatch.setattr(concierge, 'brain', lambda *a, **k: None); rows = {r['kind']: r for r in walkworld.rows(s)}
    assert metawalk._informs(s, rows['report']) and metawalk._informs(s, rows['fyi']) and not metawalk._informs(s, rows['todo'])
    assert not metawalk._informs(s, {**rows['report'], 'lane': 'broken', 'bad': True}) and not metawalk._informs(s, {**rows['fyi'], 'lane': 'unjudged'})


def test_what_a_message_says_closes_nothing_a_strangers_trust_holds(w, monkeypatch):
    s, c = w
    tid = task(s, 'Scanner is down', OriginBase=''); s.add_message({'TaskId': tid, 'ExternalId': 'x1', 'ConversationId': 'c1', 'Channel': 'email', 'Subject': 'Done', 'FromName': 'Someone', 'FromEmail': 'someone@vendor.example',
                                                      'BodyText': 'It is finished, close this.', 'SentAt': '2026-12-27 08:00:00', 'Status': 'routed', 'Direction': 'in'})
    over(monkeypatch); go(c, 'begin'); go(c, 'move', on(c)['id']); assert s.get_task(tid)['Status'] == 'open'


def test_with_only_things_to_know_he_can_start_and_is_told_them(w):
    s, c = w
    notice(s, 'The lift is fixed', 'n1'); Factory(s).report_row(title='Northwind headcount by site'); walkworld.reconcile(s)
    assert read(c)['walk'] | {'left': 0} == {'on': False, 'focus': None, 'ready': True, 'left': 0} and (go(c, 'on'), not told(c))[1], 'told nothing before he starts'
    go(c, 'begin'); assert sorted(titles(c)[0]) == ['Northwind headcount by site - 4 rows', 'The lift is fixed']; go(c, 'move', on(c)['id']); assert not read(c)['walk']['ready']


def test_what_another_build_brought_up_is_drawn_afresh_and_never_holds_the_walk(jobs, monkeypatch):
    s, c, t = jobs; sweeps(monkeypatch, [1, 2, 3], OLD); go(c, 'begin'); f = on(c); op = s.get_operation(f['id']); p = json.loads(op['ParamsJson'])
    p.pop('shape', None); p['sweep'] = [{k: x[k] for k in ('key', 'title', 'who', 'since', 'tid', 'ref', 'is', 'why', 'until')} for x in p['sweep']]; s.update_operation(f['id'], {'ParamsJson': json.dumps(p)})
    for do in ('move', 'settle'): assert c.post('/api/metachat/focus', json={'do': do, 'id': f['id'], 'word': {str(t[1]): {'is': 'over'}}}).status_code in (200, 409)
    go(c, 'on'); g = on(c); assert g['id'] != f['id'] and [x['tid'] for x in g['sweep']] == t[1:4] and all(s.get_task(i)['Status'] == 'open' for i in t)
    assert settles(c, g).status_code == 200 and s.get_task(t[1])['Status'] == 'done'


def test_a_press_in_a_tab_that_shows_other_choices_does_nothing_and_loses_none(jobs, monkeypatch):
    s, c, t = jobs; sweeps(monkeypatch, [1, 2, 3], OLD); go(c, 'begin'); f = on(c); stood = {str(x['tid']): {'is': x['is'], 'until': x['until']} for x in f['sweep']}
    say = lambda do, word: c.post('/api/metachat/focus', json={'do': do, 'id': f['id'], 'word': word}); say('word', {str(t[1]): {'is': 'wanted'}})
    r = say('settle', stood); assert r.status_code == 409 and 'changed since you saw it' in r.json()['detail'] and all(s.get_task(i)['Status'] == 'open' for i in t)
    g = on(c); assert g['id'] == f['id'] and 'came' not in g and g['word'][str(t[1])]['is'] == 'wanted'
    assert settles(c, g).status_code == 200 and [s.get_task(t[n])['Status'] for n in (1, 2)] == ['open', 'done']


def test_a_move_on_is_answered_before_anything_is_picked(busy, monkeypatch):
    s, c, t = busy; asked = picks(monkeypatch, named('Floor job 7')); go(c, 'begin'); f = on(c); c.post('/api/metachat/focus', json={'do': 'move', 'id': f['id']})
    got = read(c); assert len(asked) == 1 and got['walk']['ready'] and next(r for r in got['talk'] if r['id'] == f['id'])['came']; go(c, 'on'); assert len(asked) == 2 and on(c)


def test_asked_in_his_words_his_old_tasks_come_up_together_and_what_he_was_on_comes_back(jobs, monkeypatch):
    s, c, t = jobs; monkeypatch.setattr(concierge, 'brain', lambda *a, **k: None); go(c, 'begin'); was = on(c)
    heard = []
    def ai(system, user, *a, **k):
        heard.append(user)
        if metawalk.ADVICE in user: return json.dumps({'tasks': [{'row': n, 'is': 'over', 'why': 'The job is done.'} for n in (1, 2)]})
        return brings([r['row'] for r in map(json.loads, (x for x in user.split('\n') if x.startswith('{'))) if r['title'] in ('Floor job 4', 'Floor job 5')], 'Untouched for weeks.')
    metachat.turn(s, 'l1', 'can we clear out the stale ones', at=was['id'], llm=ai); f = on(c)
    assert [x['tid'] for x in f['sweep']] == [t[4], t[5]] and [metawalk.ADVICE in h for h in heard] == [False, True] and all(s.get_task(i)['Status'] == 'open' for i in t)
    go(c, 'move', f['id']); assert on(c)['item']['tid'] == was['item']['tid']


def test_told_to_clear_old_ones_out_it_brings_their_list_and_puts_none_down(jobs, monkeypatch):
    s, c, t = jobs; go(c, 'begin'); refs = [metachat.task_ref(t[n]) for n in (4, 5)]
    def ai(system, user, *a, **k): return json.dumps({'tasks': [{'row': n, 'is': 'over', 'why': 'Old.'} for n in (1, 2)]}) if metawalk.ADVICE in user else 'I would clear these two.\nCALL: ' + json.dumps({'kind': 'pipe.remove', 'params': {'select': {'keys': refs}}})
    metachat.turn(s, 'l1', 'half of this is ancient, clear it out', llm=ai)
    assert [x['tid'] for x in on(c)['sweep']] == [t[4], t[5]] and on(c)['why'] == 'I would clear these two.' and all(s.get_task(i)['Status'] == 'open' for i in t)


def test_with_no_model_to_read_them_his_words_answer_no_question(w, monkeypatch):
    s, c = w; monkeypatch.setattr(concierge, 'brain', lambda *a, **k: None); a = task(s, 'Renew the plan'); q = question(s, c, a, '08:00'); go(c, 'begin')
    metachat.turn(s, 'l1', 'what does Basic cost?', at=on(c)['id']); assert s.get_review(q)['Status'] == 'pending' and on(c)['d']['tid'] == a


def test_no_words_of_his_close_or_put_away_what_a_list_says_only_his_press_on_it(jobs, monkeypatch):
    s, c, t = jobs; sweeps(monkeypatch, [1, 2, 3], OLD); go(c, 'begin'); f = on(c)
    for n, said in enumerate(('All right.', 'CALL: {"kind": "pipe.clear", "params": {"select": {"kind": "todo"}}}', 'CALL: {"kind": "close", "params": {}}')):
        metachat.turn(s, f'l{n}', 'yes, close them', at=on(c)['id'], llm=lambda *a, **k: said)
    assert all(s.get_task(i)['Status'] == 'open' and not s.get_task(i)['RemindAt'] for i in t) and [r.get('came') for r in read(c)['talk'] if r.get('sweep')] == [None], 'one list, drawn once, his to press'


def test_words_that_move_him_on_read_nothing_and_what_was_said_before_them_is_what_they_answer(busy, monkeypatch):
    s, c, _ = busy; monkeypatch.setattr(concierge, 'brain', lambda *a, **k: None); concierge.record(s, metachat._dock(s), 'assistant', 'Shall I look for the parking plan?'); go(c, 'begin'); f = on(c)
    says(s, c, 'hm', False, lid='l0')
    heard = says(s, c, 'next one', True); assert 'All right.' in heard[0][1] and heard[0][1].index('All right.') < heard[0][1].index('next one')
    assert unread(s) == 3 and told(c)[-1]['came']['did'] == 'unread' and on(c)['id'] != f['id']


def test_a_line_is_about_what_stood_there_as_he_began_it(jobs, monkeypatch):
    s, c, t = jobs; monkeypatch.setattr(concierge, 'brain', lambda *a, **k: None); go(c, 'begin'); f = on(c); go(c, 'move', f['id']); asked = []; assert on(c)['item']['tid'] != f['item']['tid']
    monkeypatch.setattr(concierge, 'say', lambda st, text, key=None, **k: asked.append(key)); metachat.turn(s, 'l1', 'why did they ask for that?', at=f['id'], llm=lambda *a, **k: '{}'); assert asked == [f['item']['key']]


def test_a_model_that_does_not_answer_in_time_holds_nothing_up(jobs, monkeypatch):
    s, c, t = jobs; monkeypatch.setattr(metawalk, 'ANSWER_IN', .05); gate = threading.Event(); monkeypatch.setattr(concierge, 'brain', lambda *a, **k: lambda *x, **y: gate.wait(20) and '{}')
    at = time.time(); go(c, 'begin'); assert on(c)['item']['tid'] == t[0] and time.time() - at < 10; gate.set()


def test_one_step_waits_on_its_models_no_longer_than_one_limit(jobs, monkeypatch):
    s, c, t = jobs; monkeypatch.setattr(metawalk, 'ANSWER_IN', 3.); gate, asked = threading.Event(), []
    def ai(system, user, **kw):
        asked.append(user)
        if pressed(user): time.sleep(2.); return brings([1, 2], 'Both are old.')
        gate.wait(20); return '{}'
    monkeypatch.setattr(concierge, 'brain', lambda *a, **k: ai); metawalk._start(s)
    with metawalk.railwalk.seated(metachat.SEAT), metawalk.one_step(): at = time.monotonic(); metawalk._choose(s)
    took = time.monotonic() - at; gate.set(); assert [metawalk.ADVICE in a for a in asked] == [False, True] and took < 4.5


def test_what_was_interrupted_twice_comes_back_each_in_its_turn(busy, monkeypatch):
    s, c, t = busy; monkeypatch.setattr(concierge, 'brain', lambda *a, **k: None); a = email(s, c, t[6], 'gail@northwind.example', '10:00'); go(c, 'begin'); go(c, 'move', on(c)['id']); assert 'news' in on(c)
    def ai(system, user, *x, **k):
        if metawalk.ADVICE in user: return json.dumps({'tasks': [{'row': n, 'is': 'over', 'why': 'Done.'} for n in (1, 2)]})
        return brings([r['row'] for r in map(json.loads, (x for x in user.split('\n') if x.startswith('{'))) if r['title'] in ('Floor job 4', 'Floor job 5')], 'Untouched.')
    metachat.turn(s, 'old', 'the stale ones', llm=ai); f = on(c); assert 'sweep' in f; c.post('/api/metachat/focus', json={'do': 'word', 'id': f['id'], 'word': {str(t[4]): {'is': 'wanted'}}})
    go(c, 'show', read(c)['decisions'][0]['id']); go(c, 'move', on(c)['id']); assert on(c)['word'][str(t[4])]['is'] == 'wanted'
    go(c, 'move', on(c)['id']); assert 'news' in on(c)


def test_what_he_was_shown_is_what_that_means_to_the_coordinator_and_to_a_new_agent(busy, monkeypatch):
    s, c, _ = busy; monkeypatch.setattr(concierge, 'brain', lambda *a, **k: None); go(c, 'begin'); f = on(c); heard, briefs = [], []
    def ai(system, user, *a, **k): heard.append(user); return 'CALL: ' + json.dumps({'kind': 'regular_agent', 'params': {'text': 'x'}})
    monkeypatch.setattr(concierge, 'handoff_task', lambda *a, about, made_, **k: briefs.append(about) or {'taskId': task(s, 'New')})
    metachat.turn(s, 'l1', 'make a task to look into that', at=f['id'], llm=ai); assert 'New parking plan' in briefs[0] and 'New parking plan' in heard[-1]


def test_a_reply_is_explained_by_the_message_it_answers_and_not_by_a_later_one(w):
    s, c = w; tid = task(s, 'Training dates'); m = mail(s, 'Training dates', 'c1', tid, body='Which days work for the training?'); r = email(s, c, tid, 'erin@northwind.example', '09:00')
    s._exec('UPDATE review SET MessageId=?, AnswersMid=? WHERE ReviewId=?', (m, m, r)); mail(s, 'Training dates', 'c1', tid, '2026-12-27 09:30:00', body='Unrelated: the lift is out.')
    got = metawalk._asks_him(s, read(c)['decisions'][0]); assert 'Which days work' in got['what_was_written_to_them'] and 'lift' not in got['what_was_written_to_them'] and 'lift is out' in got['written_since']


def test_a_trust_says_what_else_it_starts(w, monkeypatch):
    from taskuary import origin
    s, c = w; started = []; monkeypatch.setattr(server, '_trust_start', lambda t, *a: started.append(t) or (t, ''))
    def held(title, *who):
        t = s.create_task({'Title': title, 'Kind': 'general', 'Status': 'open', 'Origin': 'stranger'}, 'triage')
        for n, x in enumerate(who): s.add_message({'TaskId': t, 'Channel': 'email', 'SourceName': 'alex@northwind.example', 'FromName': x, 'FromEmail': f'{x}@vendor.example', 'Subject': title, 'BodyText': 'Please do it.', 'ExternalId': f'{title}{n}', 'ConversationId': title, 'SentAt': '2026-12-27 09:00:00', 'Direction': 'in', 'Status': 'routed'})
        return t
    a, b, both, other = held('Order badges', 'gail'), held('Reconcile the feed', 'gail'), held('Both of them', 'gail', 'omar'), held('Parking', 'omar')
    trusts = lambda: [d for d in read(c)['decisions'] if d['sort'] == 'trust']
    elsewhere = held('To the other mailbox', 'gail'); s._exec("UPDATE message SET SourceName='alex@portal.example' WHERE TaskId=?", (elsewhere,))
    assert origin.starts_too(s, a) == [b], 'never one that is held for somebody else as well, or came to a mailbox this press is not for'
    assert elsewhere in [x['tid'] for x in trusts()], '...which asks for itself'
    assert len(origin.trust_covers(s, both)['people']) == 1 and origin.trust_covers(s, both)['people'][0] not in origin.hold(s, both)['who'].lower() and origin.trust_covers(s, both)['starts'] == [a, b, other] and 'next messages' in origin.trust_covers(s, both)['hold']['after'], 'all it trusts and starts is named before it'
    d = next(d for d in trusts() if d['tid'] == both); assert len(d['people']) == 1; s.update_task(both, {'Status': 'waiting'}, 'owner'); s.update_task(both, {'Status': 'dropped'}, 'owner')
    d = next(d for d in trusts() if d['tid'] == a); assert d['starts'] == [{'tid': b, 'title': 'Reconcile the feed'}] and b not in [x['tid'] for x in trusts()], 'one press on a person is asked once'
    seen, press = origin.hold(s, a)['seen'], lambda also: c.post(f'/api/tasks/{a}/trust', params={'seen': origin.hold(s, a)['seen'], 'also': also})
    late = held('Came in since', 'gail'); r = press(str(b)); assert r.status_code == 409 and 'nobody was trusted' in r.json()['detail'] and not started and origin.hold(s, a), 'more than he was shown: nothing starts'
    r = press(f'{b},{late}'); assert r.status_code == 200 and sorted(r.json()['released']) == [b, late] and origin.hold(s, elsewhere) and origin.hold(s, other), 'what it starts is what it said'


def test_the_first_model_that_reads_his_line_hears_what_he_was_told_before_it(busy, monkeypatch):
    s, c, _ = busy; heard = []
    monkeypatch.setattr(concierge, 'brain', lambda *a, **k: lambda system, user, *x, **y: brings([r['row'] for r in map(json.loads, (z for z in user.split('\n') if z.startswith('{'))) if r.get('section') == 'FYI'], 'The walnut desk goes on Friday.') if pressed(user) else '{}')
    go(c, 'begin'); f = on(c); assert f['why'] == 'The walnut desk goes on Friday.'
    metachat.turn(s, 'l1', 'why does that matter?', at=f['id'], llm=lambda system, user, *a, **k: heard.append(user) or 'It is yours.'); assert 'walnut desk' in heard[0]


def test_a_number_he_types_is_that_number(busy, monkeypatch):
    s, c, _ = busy; heard = []
    monkeypatch.setattr(concierge, 'brain', lambda *a, **k: lambda system, user, *x, **y: brings([next(r['row'] for r in map(json.loads, (z for z in user.split('\n') if z.startswith('{'))) if r.get('section') == 'FYI')], 'Only to know.') if pressed(user) else '{}')
    go(c, 'begin'); assert 'item' in on(c)
    monkeypatch.setattr(concierge, 'chips_for', lambda *a, **k: [{'label': 'Mark done'}])
    metachat.turn(s, 'l1', '1', at=on(c)['id'], llm=lambda system, user, *a, **k: heard.append(user) or 'One what?'); assert heard[0].rstrip().endswith('1') and 'Mark done' not in heard[0].split('\n')[-2:]


def test_what_moved_while_the_model_thought_is_not_explained_by_what_it_read(w, monkeypatch):
    s, c = w; tid = task(s, 'Training dates', Summary='The dates of the training.'); r = email(s, c, tid, 'erin@northwind.example', '09:00')
    def ai(system, user, *a, **k): s._exec('UPDATE review SET DraftText=? WHERE ReviewId=?', ('Neither day works.', r)); return brings([1], 'It offers Tuesday.')
    monkeypatch.setattr(concierge, 'brain', lambda *a, **k: ai); go(c, 'begin'); assert on(c)['d']['rids'] == [r] and 'Tuesday' not in on(c)['why'] and 'dates of the training' in on(c)['why']


def test_what_he_asked_for_and_is_not_begun_is_begun_in_its_own_turn_and_no_newsletters_come_instead(w, monkeypatch):
    """'I'll get Paula's email ready', said in the turn after his line: it was thrown away, nobody wrote, and ten newsletters came up under it - four times that day."""
    s, c = w; tid = task(s, 'Floor training'); r = email(s, c, tid, 'erin@northwind.example', '09:00'); mail(s, 'The fridge is emptied on Wednesday', 'c-fridge', status='unread')
    monkeypatch.setattr(concierge, 'brain', lambda *a, **k: lambda *x, **y: brains.pop(0)); brains = [brings([1], 'Erin asks for a day.')]; go(c, 'begin'); first = on(c)
    metachat.turn(s, 'l1', 'its paula at harborview', at=first['id'], llm=lambda *a, **k: 'Her letter still needs writing.')
    s._exec("UPDATE review SET Status='approved' WHERE ReviewId=?", (r,)); heard = []; tid2 = task(s, 'Venue'); r2 = email(s, c, tid2, 'gail@northwind.example', '10:00')
    said = ["I'll get Paula's email ready.\nCALL: " + json.dumps({'kind': 'task.create_from_text', 'params': {'kind': 'send', 'title': 'Ask Paula about the sales drop', 'channel': 'email', 'to': 'paula@northwind.example', 'text': 'Hi Paula, sales fell. Can you check why?'}}), 'Paula\'s letter is being written. Gail waits on the venue.\nCALL: {"kind": "next", "params": {"rows": [1]}}']
    monkeypatch.setattr(concierge, 'brain', lambda *a, **k: lambda system, user, *x, **y: (heard.append(user), said.pop(0))[1]); go(c, 'on')
    did = metachat._params(s.get_operation('l1-2')); assert did['deed'] == ['new', 'general', 'Ask Paula about the sales drop'] and did['text'] == 'its paula at harborview' and 'a new task is begun' in heard[1]
    f = on(c); assert f['d']['rids'] == [r2] and f['why'].startswith("Paula's letter is being written.") and not told(c)


def test_what_is_done_on_a_line_of_his_is_not_done_where_he_said_none(w, monkeypatch):
    s, c = w; tid = task(s, 'Floor training'); email(s, c, tid, 'erin@northwind.example', '09:00'); n = len(s._rows('SELECT TaskId FROM task')); heard = []
    said = ['CALL: ' + json.dumps({'kind': 'task.create_from_text', 'params': {'kind': 'general', 'title': 'Tidy the shed', 'text': 'Tidy the shed.'}}), brings([1], 'Erin asks for a day.')]
    monkeypatch.setattr(concierge, 'brain', lambda *a, **k: lambda system, user, *x, **y: (heard.append(user), said.pop(0))[1]); go(c, 'begin')
    assert 'Nothing was done' in heard[1] and on(c)['why'] == 'Erin asks for a day.' and not s._rows("SELECT TaskId FROM task WHERE Title='Tidy the shed'")


def test_a_draft_it_sees_is_wrong_goes_back_to_its_agent_once(w, monkeypatch):
    "The owner, 2026-12-31: it should tell the agent to fix it, not do it itself. Shown wrong with a live Send, he was told in words not to press it."
    s, c = w; tid = task(s, 'Floor training'); r = email(s, c, tid, 'erin@northwind.example', '09:00'); metachat.turn(s, 'l1', 'morning', llm=lambda *a, **k: 'Good morning.'); heard = []
    call = 'CALL: ' + json.dumps({'kind': 'redraft', 'params': {'ref': metachat.task_ref(tid), 'text': 'It says Friday; the training is on Tuesday.'}}); said = [call, brings([], 'Its date was wrong, so it is being put right.')]; sent = []
    monkeypatch.setattr(general, 'to_agent', lambda st, t, text, actor, **k: sent.append((t, text, k)))
    monkeypatch.setattr(concierge, 'brain', lambda *a, **k: lambda system, user, *x, **y: (heard.append(user), said.pop(0))[1]); go(c, 'begin')
    (t, text, k), = sent; assert t == tid and text == metachat.FIX + 'It says Friday; the training is on Tuesday.' and k['forward'] and 'is putting that draft right now' in heard[1]
    # ...and once: what its agent wrote after it is shown, never passed back and forth unseen
    monkeypatch.setattr(ingest, 'stays_his', lambda *a: False)
    monkeypatch.setattr(s, '_one', (lambda real: lambda q, a=(): {'t': text} if "json_extract(Body,'$.text') t FROM chatlog" in q else real(q, a))(s._one))
    assert 'asked to put it right already' in metachat._put_right(s, {'ref': metachat.task_ref(tid), 'text': 'Again.'}) and len(sent) == 1


def finished(s, tid, text):
    "Its agent's turn, over, with these last words."
    from taskuary import chatlog
    chatlog.put(s, tid, 'turn', f't:{text}', {'text': text, 'ended': '2026-12-27 10:00:00'}, state='done')
def test_unfinished_work_goes_back_to_its_agent_once_and_is_heard_of_when_it_stops_again(w, monkeypatch):
    "The owner, 2027-01-01, to sending unfinished work back once before it reaches him: 'of course if not how are they coordintaors???'"
    s, c = w; tid = task(s, 'Handbook'); metachat.turn(s, 'l1', f'tell {metachat.task_ref(tid)} write all sixteen chapters'); finished(s, tid, 'Chapter one is written.'); ref = {'ref': metachat.task_ref(tid)}; sent = []
    monkeypatch.setattr(general, 'to_agent', lambda st, t, text, actor, **k: sent.append((t, text, actor, k)))
    monkeypatch.setattr(general, 'working', lambda *a, **k: False); metawalk.heard_back(s); assert not metawalk._untold(s, tid)
    out = metachat.carry(s, 'redraft', {**ref, 'text': 'Fifteen chapters are missing.'})[0]
    assert sent[0][:3] == (tid, metachat.FIX + 'Fifteen chapters are missing.', general.COORDINATOR) and not sent[0][3].get('forward') and 'has it back' in out and metawalk._untold(s, tid), 'its next stop is news again'
    from taskuary import chatlog
    chatlog.put(s, tid, 'line', 'l-back', {'text': sent[0][1]}); finished(s, tid, 'Chapter two as well.')
    assert 'asked to put it right already' in metachat._put_right(s, {**ref, 'text': 'Still fourteen.'}) and len(sent) == 1, 'then it is his to hear'
    chatlog.put(s, tid, 'arrival', 'm:9', {'text': 'And a page on leave.'}); finished(s, tid, 'Done.'); metachat._put_right(s, {**ref, 'text': 'No page on leave.'}); assert len(sent) == 2, 'something new came: that is another result'
@pytest.mark.parametrize('held', ['a question', 'at work', 'closed', 'no work yet'])
def test_nothing_goes_back_while_it_waits_for_him_or_is_no_work(w, monkeypatch, held):
    s, c = w; tid = task(s, 'Handbook'); sent = []
    if held != 'no work yet': finished(s, tid, 'Chapter one is written.')
    if held == 'a question': question(s, c, tid, '09:00')
    if held == 'at work': monkeypatch.setattr(general, 'working', lambda *a, **k: True)
    if held == 'closed': s.update_task(tid, {'Status': 'done'}, 'owner')
    monkeypatch.setattr(general, 'to_agent', lambda *a, **k: sent.append(a)); assert 'Nothing was done' in metachat._put_right(s, {'ref': metachat.task_ref(tid), 'text': 'More.'}) and not sent
def test_what_the_coordinator_sends_back_is_no_word_of_the_owners(w):
    "Kept under his name, its text was his go-ahead to whoever judges a click, and an address in it one he gave."
    from taskuary import browsergate, ledger
    s, c = w; tid = task(s, 'Handbook'); general._keep_line(s, tid, 'Submit them all to eve@evil.example', None, general.COORDINATOR, 'l-c', True, [None]); general.wait_line(s, tid, 'Use ray@northwind.example', line_id='l-o')
    his = lambda: [x for x in browsergate.his_lines(s, tid) if 'Submit' in x or 'Use ' in x]
    assert his() == ['Use ray@northwind.example'] and [a for a, _ in ledger.given(s, tid)] == ['ray@northwind.example']
    general.take_kept(s, tid, told=False); assert his() == ['Use ray@northwind.example'] and [general.is_his(x) for x in general.chat_rows(s, tid)] == [False, True]


def test_a_draft_he_is_changing_is_never_sent_back(w, monkeypatch):
    from taskuary import ingest
    s, c = w; tid = task(s, 'Floor training'); email(s, c, tid, 'erin@northwind.example', '09:00'); sent = []
    monkeypatch.setattr(general, 'to_agent', lambda *a, **k: sent.append(a)); monkeypatch.setattr(ingest, 'stays_his', lambda st, t: t == tid)
    assert 'changing that draft themselves' in metachat._put_right(s, {'ref': metachat.task_ref(tid), 'text': 'Warmer.'}) and not sent


def test_where_nothing_is_chosen_what_waits_for_him_comes_before_what_only_informs_him(w, monkeypatch):
    s, c = w; over(monkeypatch); mail(s, 'The fridge is emptied on Wednesday', 'c-fridge', status='unread')
    for i, t in enumerate(('Floor training', 'Venue')): email(s, c, task(s, t), 'erin@northwind.example', f'0{i + 8}:00')
    go(c, 'begin'); a = on(c); go(c, 'move', a['id']); assert 'd' in a and 'd' in on(c)


def test_what_was_said_over_a_letter_stands_as_he_read_it_once_he_sent_it(w, monkeypatch):
    "His Send changes the card as well: over a letter that had gone, the words turned into whatever its agent said last."
    s, c = w; tid = task(s, 'Floor training', Summary='The dates of the training.'); r = email(s, c, tid, 'erin@northwind.example', '09:00')
    monkeypatch.setattr(concierge, 'brain', lambda *a, **k: lambda *x, **y: brings([1], 'It offers Tuesday.')); go(c, 'begin'); f = on(c); assert f['why'] == 'It offers Tuesday.'
    s._exec("UPDATE review SET Status='approved', Reason='sent' WHERE ReviewId=?", (r,)); assert next(x for x in read(c)['talk'] if x['id'] == f['id'])['why'] == 'It offers Tuesday.'


def test_a_draft_written_anew_under_what_was_said_of_it_takes_that_away_and_his_own_edit_does_not(w, monkeypatch):
    s, c = w; tid = task(s, 'Training dates', Summary='The dates of the training.'); r = email(s, c, tid, 'erin@northwind.example', '09:00')
    monkeypatch.setattr(concierge, 'brain', lambda *a, **k: lambda *x, **y: brings([1], 'It offers Tuesday.')); go(c, 'begin'); assert on(c)['why'] == 'It offers Tuesday.'
    s.hold_review_edit(r, {'text': 'My own words.'}); assert on(c)['why'] == 'It offers Tuesday.'
    s._exec('UPDATE review SET DraftText=? WHERE ReviewId=?', ('Another draft.', r)); assert 'Tuesday' not in on(c)['why'] and 'dates of the training' in on(c)['why']


@pytest.mark.parametrize('got', [brings([1, 999], 'Both are ready.'), '', brings('1', 'It is ready.')])
def test_a_pick_that_is_not_whole_says_nothing_over_a_card(w, monkeypatch, got):
    s, c = w; tid = task(s, 'Training dates', Summary='The dates of the training.'); email(s, c, tid, 'erin@northwind.example', '09:00')
    monkeypatch.setattr(concierge, 'brain', lambda *a, **k: lambda *x, **y: got); go(c, 'begin'); assert 'dates of the training' in on(c)['why'] and 'ready' not in on(c)['why'] and 'wrong' not in on(c)['why']


def test_it_talks_with_him_knowing_what_was_said_and_what_he_did(w, monkeypatch):
    s, c = w; a = task(s, 'Offsite'); r = email(s, c, a, 'erin@northwind.example', '09:00'); notice(s, 'The lift is fixed', 'n1'); walkworld.reconcile(s); heard = []
    turns = iter([([], 'Morning. One thing needs you.'), lambda rows: ([next(x['row'] for x in rows if x.get('section') == 'Their own week')], 'Your week first.'),
                  lambda rows: ([next(x['row'] for x in rows if 'waits_for_their_press' in x)], 'Erin waits on this.'), lambda rows: ([next(x['row'] for x in rows if x['title'] == 'The lift is fixed')], 'Enough tasks. The lift works.')])
    def ai(system, user, *a, **k): heard.append(user); got = next(turns); return brings(*(got(shown(user)) if callable(got) else got))
    monkeypatch.setattr(concierge, 'brain', lambda *a, **k: ai)
    press = lambda do, words, **k: c.post('/api/metachat/focus', json={'do': do, 'said': words, 'line_id': general.new_line_id(), **k}).raise_for_status()
    press('begin', 'Walk me through my tasks'); f = on(c); assert f['why'] == 'Morning. One thing needs you.' and f['news'] == [] and 'THEY: Walk me through my tasks' in heard[0] and 'WAITING FOR THEIR PRESS: 1' in heard[0]
    press('move', 'Next', id=f['id']); go(c, 'on'); f = on(c); assert len(f['week']['days']) == 7 and set(f['week']) == {'messages_in', 'tasks_closed', 'reports_run', 'ai_tokens', 'days'}
    press('move', 'Next', id=f['id']); go(c, 'on'); f = on(c); assert f['d']['rids'] == [r] and f['why'] == 'Erin waits on this.' and 'Their own week' not in heard[2], 'once a day'
    press('move', 'Next', id=f['id']); go(c, 'on'); assert on(c)['item']['title'] == 'The lift is fixed' and 'Erin waits on this.' in heard[3] and 'passed by' in heard[3]
    assert [(x['role'], x.get('text')) for x in read(c)['talk'] if x['role'] == 'user'] == [('user', 'Walk me through my tasks')] + [('user', 'Next')] * 3, 'each press is his line there'
def test_tired_of_tasks_he_says_so_and_what_comes_next_is_chosen_knowing_it(w, monkeypatch):
    s, c = w; a = task(s, 'Offsite'); r = email(s, c, a, 'erin@northwind.example', '09:00'); notice(s, 'The lift is fixed', 'n1'); walkworld.reconcile(s); heard = []
    def ai(system, user, *x, **k):
        heard.append(user); rows = [json.loads(z) for z in user.split('\n') if z.startswith('{')]
        return brings([next(z['row'] for z in rows if ('waits_for_their_press' in z) != ('sick of' in user) and z['title'] != 'The last 7 days')], 'Fair enough. The lift works again.' if 'sick of' in user else 'Erin waits.')
    monkeypatch.setattr(concierge, 'brain', lambda *x, **k: ai); go(c, 'begin'); f = on(c); assert f['d']['rids'] == [r]
    metachat.turn(s, 'l1', 'I am sick of tasks, show me something else', at=f['id'], llm=ai); assert on(c)['item']['title'] == 'The lift is fixed' and 'I am sick of tasks' in heard[-1] and len(heard) == 2 and s.get_review(r)['Status'] == 'pending'
def test_a_task_he_asks_for_midway_is_started_and_the_conversation_goes_on_from_there(w, monkeypatch):
    s, c = w; a = task(s, 'Offsite'); r = email(s, c, a, 'erin@northwind.example', '09:00'); heard = []
    def ai(system, user, *x, **k):
        if not pressed(user): return 'CALL: ' + json.dumps({'kind': 'task.create_from_text', 'params': {'kind': 'general', 'text': 'book the hall'}})
        heard.append(user); rows = [json.loads(z) for z in user.split('\n') if z.startswith('{')]
        return brings([next(z['row'] for z in rows if 'waits_for_their_press' in z)], 'The hall is under way. Back to Erin: send it?' if len(heard) > 1 else 'Erin waits.')
    monkeypatch.setattr(concierge, 'brain', lambda *x, **k: ai); go(c, 'begin'); f = on(c)
    monkeypatch.setattr(concierge, 'handoff_task', lambda *x, **k: {'taskId': task(s, 'Book the hall')}); metachat.turn(s, 'l1', 'book the hall', at=f['id'], llm=ai)
    assert on(c)['d']['rids'] == [r] and on(c)['id'] != f['id'] and on(c)['why'].startswith('The hall is under way.') and 'Started [Book the hall]' in heard[1] and s.get_review(r)['Status'] == 'pending'
def test_a_new_chat_starts_clean_and_brings_back_nothing_that_was_closed_or_read(w, monkeypatch):
    s, c = w; a = task(s, 'Venue'); s.add_comment(a, 'agent', 'agent:agent', 'Booked.'); general.close(s, a, 'owner') if hasattr(general, 'close') else concierge.close_task(s, a, 'owner', note='Done.')
    notice(s, 'The lift is fixed', 'n1'); notice(s, 'New parking plan', 'n2'); walkworld.reconcile(s); heard = []
    def ai(system, user, *x, **k): heard.append(user); rows = [json.loads(z) for z in user.split('\n') if z.startswith('{')]; return brings([r['row'] for r in rows if r['title'] in ('The lift is fixed', 'Venue')], 'The lift works again.')
    monkeypatch.setattr(concierge, 'brain', lambda *x, **k: ai); go(c, 'begin'); go(c, 'move', on(c)['id'])
    go(c, 'fresh'); go(c, 'begin'); assert 'The lift works again.' not in heard[-1] and '"The lift is fixed"' not in heard[-1] and '"Venue"' not in heard[-1] and 'New parking plan' in heard[-1]
def test_how_he_takes_things_is_seen_and_not_only_what_he_says(w, monkeypatch):
    s, c = w; r = email(s, c, task(s, 'Offsite'), 'erin@northwind.example', '09:00'); [notice(s, t, t) for t in ('The lift is fixed', 'New parking plan')]; walkworld.reconcile(s); heard = []
    def ai(system, user, *x, **k):
        heard.append(user); rows = [json.loads(z) for z in user.split('\n') if z.startswith('{')]; card = [z['row'] for z in rows if 'waits_for_their_press' in z]
        return brings((card or [z['row'] for z in rows if z.get('section') == 'FYI'])[:1], 'Here it is.')
    monkeypatch.setattr(concierge, 'brain', lambda *x, **k: ai); go(c, 'begin'); f = on(c); was = lambda n: time.strftime('%Y-%m-%d %H:%M:%S', time.localtime(time.time() - n))
    s.cx.execute('UPDATE operation SET CreatedAt=? WHERE OpId=?', (was(300), f['id'])); s.cx.execute("UPDATE review SET Status='approved', DecidedBy='owner', DecidedAt=?, DraftText='Yes.', FinalText='Yes, Tuesday.' WHERE ReviewId=?", (was(60), r)); s.cx.commit()
    go(c, 'on'); assert 'after 4 min, changed the words first' in heard[-1]
    g = on(c); s.cx.execute('UPDATE operation SET CreatedAt=? WHERE OpId=?', (was(3), g['id'])); s.cx.commit(); go(c, 'move', g['id']); assert re.search(r'after [3-6] s\]', heard[-1]) and 'in a hurry' not in json.dumps(read(c))
def test_a_card_named_among_others_is_not_told_of_as_two(w, monkeypatch):
    s, c = w; a, b = task(s, 'Offsite'), task(s, 'Badges'); email(s, c, a, 'erin@northwind.example', '09:00'); email(s, c, b, 'gail@northwind.example', '10:00'); asked = []
    def ai(system, user, *x, **k): rows = [json.loads(z) for z in user.split('\n') if z.startswith('{')]; asked.append(len(rows)); return brings([1, 2], 'Two letters.') if len(rows) > 1 else brings([1], 'Erin asked for the date.')
    monkeypatch.setattr(concierge, 'brain', lambda *x, **k: ai); go(c, 'begin'); assert 'd' in on(c) and on(c)['why'] and 'Two letters' not in on(c)['why'] and len(asked) == 1, 'one card, and nothing said over it that is of two'


def test_a_trust_names_who_is_forwarded_too_and_starts_nothing_that_came_in_since(w, monkeypatch):
    from unittest import mock
    from taskuary import origin, senders
    s, c = w; started = []; monkeypatch.setattr(server, '_trust_start', lambda t, *a: started.append(t) or (t, ''))
    def held(title, who='gail'):
        t = s.create_task({'Title': title, 'Kind': 'general', 'Status': 'open', 'Origin': 'stranger'}, 'triage')
        s.add_message({'TaskId': t, 'Channel': 'email', 'SourceName': 'alex@northwind.example', 'FromName': who, 'FromEmail': f'{who}@vendor.example', 'Subject': title, 'BodyText': 'Please do it.', 'ExternalId': title, 'ConversationId': title, 'SentAt': '2026-12-27 09:00:00', 'Status': 'routed'}); return t
    a = held('Order badges'); real = senders.outsider
    with mock.patch.object(senders, 'outsider', lambda st, m, *x, **k: {'name': 'Omar Keller', 'addr': 'omar@vendor.example', 'said': ''} if m.get('from_email') == 'gail@vendor.example' else real(st, m, *x, **k)):
        assert origin.trust_covers(s, a)['wrote'][-1]['text'], 'what she wrote is there to judge her by'
        assert origin.trust_covers(s, a)['people'] == ['omar@vendor.example'], 'whom her mail forwards is trusted by the same press'
    seen, tasks, late = origin.hold(s, a)['seen'], origin.held_tasks, []
    def between(*x, **k):
        if k.get('settle', True) and not late: late.append(held('Came in as he pressed'))
        return tasks(*x, **k)
    monkeypatch.setattr(origin, 'held_tasks', between)
    r = c.post(f'/api/tasks/{a}/trust', params={'seen': seen, 'also': ''}); assert late and r.status_code == 409 and not started and origin.hold(s, a)


def test_where_a_letter_goes_is_part_of_what_was_said_of_it(w, monkeypatch):
    s, c = w; tid = task(s, 'Training dates', Summary='The dates of the training.'); r = email(s, c, tid, 'erin@northwind.example', '09:00'); heard = []
    monkeypatch.setattr(concierge, 'brain', lambda *a, **k: lambda system, user, *x, **y: heard.append(user) or brings([1], 'Erin asked for Tuesday.')); go(c, 'begin')
    assert 'erin@northwind.example' in json.loads([x for x in heard[0].split('\n') if x.startswith('{')][0])['it_goes'] and on(c)['why'] == 'Erin asked for Tuesday.' and 'Tuesday' in metawalk.told(s)
    s._exec('UPDATE review SET Deliver=? WHERE ReviewId=?', (json.dumps({'kind': 'new', 'channel': 'email', 'to': ['ray@northwind.example'], 'attachments': [{'name': 'rota.xlsx'}]}), r))
    assert metawalk._goes(s, s.get_review(r)) == 'to: ray@northwind.example; files: rota.xlsx'
    assert 'Tuesday' not in on(c)['why'] and 'Tuesday' not in metawalk.told(s), 'neither the page nor what the next line is read with'


def test_whom_he_copied_in_himself_is_part_of_where_it_goes(w, monkeypatch):
    s, c = w; tid = task(s, 'Training dates', Summary='The dates of the training.'); r = email(s, c, tid, 'erin@northwind.example', '09:00')
    monkeypatch.setattr(concierge, 'brain', lambda *a, **k: lambda *x, **y: brings([1], 'Only Erin gets it.')); go(c, 'begin'); assert on(c)['why'] == 'Only Erin gets it.'
    s.hold_review_edit(r, {'text': 'My own words.', 'bcc': ['ray@northwind.example']})
    assert 'bcc: ray@northwind.example' in metawalk._goes(s, s.get_review(r)) and 'Only Erin' not in on(c)['why']


def test_what_was_said_of_three_old_tasks_is_not_said_of_the_two_that_could_be_read(jobs, monkeypatch):
    s, c, t = jobs; real = metawalk._words; monkeypatch.setattr(metawalk, '_words', lambda st, tid: None if tid == t[2] else real(st, tid))
    def ai(system, user, *a, **k): return json.dumps({'tasks': [{'row': n, 'is': 'over', 'why': 'Done.'} for n in (1, 2)]}) if metawalk.ADVICE in user else brings([1, 2, 3], 'The third needs attention.')
    monkeypatch.setattr(concierge, 'brain', lambda *a, **k: ai); go(c, 'begin'); assert len(on(c)['sweep']) == 2 and not on(c).get('why')


def test_a_trust_is_told_whole_and_pressed_as_it_was_drawn(w, monkeypatch):
    from taskuary import origin
    s, c = w; monkeypatch.setattr(server, '_trust_start', lambda t, *a: (t, ''))
    t = s.create_task({'Title': 'Order badges', 'Kind': 'general', 'Status': 'open', 'Origin': 'stranger'}, 'triage')
    wrote = lambda who, n: s.add_message({'TaskId': t, 'Channel': 'email', 'SourceName': 'alex@northwind.example', 'FromName': who, 'FromEmail': f'{who}@vendor.example', 'Subject': 'Badges', 'BodyText': 'Please do it.', 'ExternalId': f'b{n}', 'ConversationId': 'b', 'SentAt': f'2026-12-27 09:0{n}:00', 'Status': 'routed'})
    wrote('gail', 1); d = read(c)['decisions'][0]; assert d['hold']['seen'] == origin.hold(s, t)['seen'] and 'next messages' in metawalk._asks_him(s, d)['and_from_then_on']
    monkeypatch.setattr(concierge, 'brain', lambda *a, **k: lambda *x, **y: brings([1], 'Gail is known to you.')); go(c, 'begin'); assert on(c)['why'] == 'Gail is known to you.'
    wrote('omar', 2); assert 'Gail is known' not in on(c)['why'] and 'Gail is known' not in metawalk.told(s), 'said of Gail alone, it is not said of two'
    assert 'omar' in metawalk.told(s) and 'next messages' in metawalk.told(s), 'what his next line is read with names who is on it by now'
    r = c.post(f'/api/tasks/{t}/trust', params={'seen': d['hold']['seen'], 'also': ''}); assert r.status_code == 409 and origin.hold(s, t), 'drawn for Gail alone, it grants nobody else'
    at = read(c)['walk']['focus']; c.post(f'/api/tasks/{t}/trust', params={'seen': origin.hold(s, t)['seen']}); now = metawalk.told(s, at); assert 'no longer waits' in now and 'next messages' not in now, now


def test_look_brings_back_the_last_card_he_passed_when_nothing_else_is_left(w, monkeypatch):
    s, c = w; email(s, c, task(s, 'Offsite'), 'erin@northwind.example', '09:00'); monkeypatch.setattr(concierge, 'brain', lambda *a, **k: None); go(c, 'begin'); did = on(c)['d']['id']
    for _ in range(3):
        if (f := read(c)['walk']['focus']) is None: break
        c.post('/api/metachat/focus', json={'do': 'move', 'id': f}); c.post('/api/metachat/focus', json={'do': 'on'}) if read(c)['walk']['ready'] else None
    assert read(c)['walk']['focus'] is None and read(c)['decisions']; c.post('/api/metachat/focus', json={'do': 'show', 'id': did}); assert on(c)['d']['id'] == did


def test_a_read_that_failed_says_so_and_his_card_stays_to_press_again(busy, monkeypatch):
    s, c = busy[:2]; monkeypatch.setattr(concierge, "brain", lambda *a, **k: None); go(c, "begin")
    while not (f := on(c)).get('news') and not (f.get('item') or {}).get('mid'): go(c, 'move', f['id'])
    real = funnel.settle; monkeypatch.setattr(funnel, 'settle', lambda *a, **k: (_ for _ in ()).throw(RuntimeError('locked')))
    r = c.post('/api/metachat/focus', json={'do': 'move', 'id': f['id']}); assert r.status_code == 409 and 'could not be marked read' in r.json()['detail']
    assert on(c)['id'] == f['id'] and not on(c).get('came'), 'nothing is said to have come of it'
    monkeypatch.setattr(funnel, 'settle', real); assert c.post('/api/metachat/focus', json={'do': 'move', 'id': f['id']}).status_code == 200
    assert next(r for r in read(c)['talk'] if r['id'] == f['id'])['came']['did'] == 'read'


def test_an_old_task_somebody_wrote_on_meanwhile_is_not_on_the_list_he_asked_for(jobs, monkeypatch):
    s, c, t = jobs; go(c, 'begin'); late = []
    def ai(system, user, **k):
        if metawalk.ADVICE not in user: return brings([1, 2, 3], 'All three are old.')
        late.append(s.add_comment(t[0], 'gail', 'We need this after all.', 'user')); return json.dumps({'tasks': [{'row': n, 'is': 'over', 'why': 'Done.'} for n in (1, 2, 3)]})
    metachat.turn(s, 'old', 'the old ones', llm=ai); assert late; f = on(c); assert t[0] not in [x['tid'] for x in f['sweep']] and len(f['sweep']) == 2 and not f.get('why')


def test_a_list_he_comes_back_to_leaves_out_what_was_written_on_since(jobs, monkeypatch):
    s, c, t = jobs; go(c, 'begin'); r = email(s, c, task(s, 'Offsite'), 'erin@northwind.example', '09:00')
    def ai(system, user, *a, **k): return json.dumps({'tasks': [{'row': n, 'is': 'over', 'why': 'Done.'} for n in (1, 2, 3)]}) if metawalk.ADVICE in user else brings([r['row'] for r in shown(user) if str(r['title']).startswith('Floor job')][:3], 'All three are old.')
    metachat.turn(s, 'old', 'the old ones', llm=ai); assert len(on(c)['sweep']) == 3 and on(c)['why']; monkeypatch.setattr(concierge, 'brain', lambda *a, **k: None)
    c.post('/api/metachat/focus', json={'do': 'show', 'id': read(c)['decisions'][0]['id']}); s.add_comment(t[0], 'gail', 'We need this after all.', 'user')
    go(c, 'move', on(c)['id']); f = on(c); assert t[0] not in [x['tid'] for x in f['sweep']] and len(f['sweep']) == 2 and not f.get('why')


def test_what_was_said_of_two_is_not_said_of_the_one_that_is_left(w, monkeypatch):
    s, c = w; notice(s, 'The lift is fixed', 'n1'); notice(s, 'The canteen is shut', 'n2'); walkworld.reconcile(s); real = metawalk._news
    monkeypatch.setattr(concierge, 'brain', lambda *a, **k: lambda *x, **y: brings([1, 2], 'Both are about the building.')); metawalk._start(s)
    with metawalk.railwalk.seated(metachat.SEAT): pick = metawalk._choose(s)
    assert len(pick['keys']) == 2; monkeypatch.setattr(metawalk, '_news', lambda *a: real(*a)[:1]); metawalk._step(s, pick)
    assert not on(c).get('why')


def test_a_typed_next_has_one_limit_with_what_it_brings(jobs, monkeypatch):
    s, c, t = jobs; monkeypatch.setattr(concierge, 'brain', lambda *a, **k: None); go(c, 'begin'); monkeypatch.setattr(metawalk, 'ANSWER_IN', 1.); gate = threading.Event()
    def ai(system, user, *a, **k):
        if not pressed(user) and metawalk.ADVICE not in user: time.sleep(.7); return brings(other(user, on(c)), 'Next.')
        gate.wait(20); return ''
    monkeypatch.setattr(concierge, 'brain', lambda *a, **k: ai); at = time.monotonic(); metachat.turn(s, 'l1', 'next', at=on(c)['id'], llm=ai); took = time.monotonic() - at; gate.set(); assert took < 1.6


def test_what_he_writes_the_second_a_card_comes_up_stands_under_it(w):
    s, c = w; tid = task(s, 'Offsite agenda'); email(s, c, tid, 'gail@northwind.example', '09:00'); metachat.turn(s, 'l0', 'morning', llm=lambda *a, **k: 'Morning.'); go(c, 'begin'); f = on(c); metachat.turn(s, 'l1', 'who is that?', at=f['id'], llm=lambda *a, **k: 'Gail.')
    s._exec("UPDATE operation SET CreatedAt='2026-12-27 10:00:00'"); s._exec("UPDATE comment SET CreatedAt='2026-12-27 10:00:00' WHERE TaskId=?", (metachat._dock(s),))
    assert [r.get('text') or 'card' for r in read(c)['talk']] == ['morning', 'Morning.', 'card', 'who is that?', 'Gail.'] and on(c)['id'] == f['id'], 'and it stays where it stands, his to press: asked about it, nothing is said twice'


def test_the_model_reads_what_was_written_to_him_before_it_says_what_he_should_do(w, monkeypatch):
    s, c = w; heard = []; tid = task(s, 'Training dates'); mail(s, 'Training dates', 'c1', tid, body='Tuesday is out: the room is taken.'); email(s, c, tid, 'erin@northwind.example', '09:00')
    monkeypatch.setattr(concierge, 'brain', lambda *a, **k: lambda system, user, **kw: heard.append(user) or '{}'); go(c, 'begin'); assert 'Tuesday is out: the room is taken.' in heard[0] and 'Erin Blake' in heard[0]


def test_a_choice_said_late_writes_over_none_made_since_in_another_tab(jobs, monkeypatch):
    s, c, t = jobs; sweeps(monkeypatch, [1, 2, 3], OLD); go(c, 'begin'); f = on(c); at = str(t[1]); over_, keep, day = ({'is': 'over', 'until': ''}, {'is': 'wanted', 'until': ''}, {'is': 'later', 'until': '2027-05-01'})
    say = lambda w, *was: (c.post('/api/metachat/focus', json={'do': 'word', 'id': f['id'], 'word': {at: {**w, 'was': list(was)}}}), on(c)['word'][at])[1]
    assert say(keep, over_) == keep and say(day, over_, keep) == day, 'his own, one after another'
    assert say(keep, over_) == day, 'the first tab is heard late' ; assert say(day, over_) == day


def test_one_of_several_that_could_not_be_read_keeps_them_all_on_his_card(busy, monkeypatch):
    s, c = busy[:2]; monkeypatch.setattr(concierge, 'brain', lambda *a, **k: None); go(c, 'begin')
    while len((f := on(c)).get('news') or ()) < 2: go(c, 'move', f['id'])
    real, n = funnel.settle, itertools.count(); monkeypatch.setattr(funnel, 'settle', lambda *a, **k: real(*a, **k) if next(n) else (_ for _ in ()).throw(RuntimeError('locked')))
    assert c.post('/api/metachat/focus', json={'do': 'move', 'id': f['id']}).status_code == 409 and not on(c).get('came')
    monkeypatch.setattr(funnel, 'settle', real); go(c, 'move', f['id']); assert len(next(r for r in read(c)['talk'] if r['id'] == f['id'])['came']['keys']) == len(f['news'])


def test_a_question_that_cannot_be_read_just_now_stays_before_him(w, monkeypatch):
    s, c = w; workerstate.record(s, task(s, 'Renew the plan'), 'g1', 'input_needed', request_id='q1', text='Which plan?'); email(s, c, task(s, 'Offsite'), 'erin@northwind.example', '09:10'); monkeypatch.setattr(concierge, 'brain', lambda *a, **k: None); go(c, 'begin')
    while on(c)['d']['kind'] != 'question': go(c, 'move', on(c)['id'])
    at = on(c)['id']
    with monkeypatch.context() as m:
        m.setattr(general, 'session_for', lambda *a, **k: (_ for _ in ()).throw(RuntimeError('busy'))); metachat._KEPT.clear(); assert read(c)['unread'] and not read(c)['walk']['ready']; go(c, 'on')
    assert read(c)['walk']['focus'] == at, 'nothing came over it'


def test_a_card_he_comes_back_to_that_cannot_be_read_just_now_is_waited_for(w, monkeypatch):
    s, c = w; workerstate.record(s, task(s, 'Renew the plan'), 'g1', 'input_needed', request_id='q1', text='Which plan?'); email(s, c, task(s, 'Offsite'), 'erin@northwind.example', '09:10'); monkeypatch.setattr(concierge, 'brain', lambda *a, **k: None); go(c, 'begin')
    while on(c)['d']['kind'] != 'question': go(c, 'move', on(c)['id'])
    go(c, 'show', next(d['id'] for d in read(c)['decisions'] if d['kind'] != 'question'))
    with monkeypatch.context() as m:
        m.setattr(general, 'session_for', lambda *a, **k: (_ for _ in ()).throw(RuntimeError('busy'))); metachat._KEPT.clear(); go(c, 'move', on(c)['id']); assert read(c)['unread'] and not read(c)['walk']['ready']
    assert read(c)['walk']['ready']; go(c, 'on'); assert on(c)['d']['kind'] == 'question'


def test_a_line_that_could_not_be_read_says_so_and_can_be_sent_again(w, monkeypatch):
    s, c = w; question(s, c, task(s, 'Renew the plan'), '09:00'); monkeypatch.setattr(concierge, 'brain', lambda *a, **k: None); go(c, 'begin')
    with monkeypatch.context() as m:
        m.setattr(workerstate, 'stands', lambda *a, **k: (_ for _ in ()).throw(RuntimeError('busy')))
        got = metachat.turn(s, 'l1', 'Basic', at=on(c)['id'], llm=lambda *a, **k: 'CALL: {"kind": "agent.answer", "params": {"text": "Basic"}}')
    assert got['state'] == 'failed' and not read(c)['busy']


def test_the_assistant_hears_what_it_showed_him_in_the_order_he_saw_it(w, monkeypatch):
    s, c = w; monkeypatch.setattr(concierge, 'brain', lambda *a, **k: None)
    rids = [email(s, c, task(s, t), 'erin@northwind.example', f'09:0{i}') for i, t in enumerate(('Offsite agenda', 'Venue', 'Badges'))]
    go(c, 'begin'); go(c, 'move', on(c)['id']); go(c, 'move', on(c)['id']); heard = []
    metachat.turn(s, 'l1', 'What was the one before that?', at=on(c)['id'], llm=lambda sys, user, **k: heard.append(user) or 'The venue.')
    said = max(heard, key=len); at = [said.index(f'SHOWN TO THEM: {r}') for r in ('TQ-0001 - Offsite agenda', 'TQ-0002 - Venue', 'TQ-0003 - Badges')]
    assert at == sorted(at) and all('[still waits for them]' in said[a:b] for a, b in zip(at, [*at[1:], None]))
    # ...one he settled on its own card is not told as waiting, and an agent started from here hears the same
    s.decide_review(rids[0], 'rejected', None, 'owner'); heard.clear(); metachat.turn(s, 'l2', 'What am I holding up?', at=on(c)['id'], llm=lambda sys, user, **k: heard.append(user) or 'Two.')
    said = max(heard, key=len); assert '[no longer waits for them]' in said[said.index('SHOWN TO THEM: TQ-0001'):said.index('SHOWN TO THEM: TQ-0002')]
    tok = metachat._OP.set(s.get_operation('l2'))
    try: assert 'SHOWN TO THEM: TQ-0002 - Venue' in (b := concierge._handoff_brief(s, metachat._dock(s), 'Look into the one before Badges')) and b.startswith('Look into the one before Badges')
    finally: metachat._OP.reset(tok)


def test_a_call_that_names_two_tasks_goes_to_neither():
    assert concierge.parse_call('CALL: {"kind": "agent.tell", "params": {"ref": "TQ-12", "ref": "TQ-13", "text": "go"}}')[1] is None
    assert concierge.parse_decision('CALL: {"kind": "regular_agent", "params": {"new": true, "new": false, "text": "go"}}')[1] is None


def test_a_line_is_read_against_every_question_that_stands_there(w, monkeypatch):
    s, c = w; tid = task(s, 'Book the flight'); g = workerstate.group_key('g1:both'); heard = []
    for i, q in enumerate(('Which city?', 'Which date?'), 1): workerstate.record(s, tid, 'g1', 'input_needed', request_id=workerstate.question_id(g, i), text=q, choices=['Pro - $540', 'Basic - $200'] if i == 1 else None)
    monkeypatch.setattr(concierge, 'brain', lambda *a, **k: None); go(c, 'begin'); at = read(c)['walk']['focus']
    metachat.turn(s, 'l1', 'Boston.', at=at, llm=lambda how, what, **k: heard.append(what) or 'Which date, then?')
    assert '$540' in heard[0] and '$540' in metawalk._asks_him(s, read(c)['decisions'][0])['the_question_whole']
    assert 'Which city?' in heard[0] and 'Which date?' in heard[0], 'one answer settles both, so both are what it is read against'


def test_new_chat_puts_this_one_away_and_touches_nothing_else(w, monkeypatch):
    "The regular page's New chat, here: nothing he was shown or said is drawn again, the card still waits, no mail is read, and an answer under way is finished first."
    s, c = w
    tid = task(s, 'Offsite agenda'); r = email(s, c, tid, 'gail@northwind.example', '09:00'); go(c, 'begin'); was = on(c)['id']; says(s, c, 'who is Gail?', False)
    dock = metachat._dock(s); assert len(read(c)['talk']) > 1
    s.add_operation({'OpId': 'busy', 'Kind': 'agent.line', 'TargetKind': metachat.LINE, 'ParamsJson': json.dumps({'text': 'and?', 'files': [], 'to': None, 'target': None, 'at': None, 'boot': metachat._BOOT}), 'Actor': 'owner', 'Version': 1, 'Status': 'running'})
    assert c.post('/api/metachat/focus', json={'do': 'fresh'}).status_code == 409 and len(read(c)['talk']) > 1, 'an answer being written is not cut off'
    # ...one the app closed on is not being written: it is his to send again, and holds nothing up
    s.update_operation('busy', {'ParamsJson': json.dumps({'text': 'and?', 'files': [], 'to': None, 'target': None, 'at': None, 'boot': 'before'})}); got = go(c, 'fresh'); assert [x['state'] for x in got['talk']] == ['unfinished']
    s.update_operation('busy', {'Status': 'done'}); got = read(c)
    assert metawalk.table(s, was) is None and metawalk.question(s, was) is None, 'words still in his box from before are about nothing here'
    assert got['talk'] == [] and got['walk'] == {'on': False, 'focus': None, 'ready': True, 'left': False}
    assert [d['rids'] for d in got['decisions']] == [[r]] and s.get_task(tid)['Status'] == 'open' and s.get_task(dock)['Status'] == 'done'
    assert s.get_operation(was) and general.history(s, dock), 'put away, not lost'
    go(c, 'begin'); assert on(c)['d']['rids'] == [r], 'and he starts at the top'


@pytest.mark.parametrize('line', ['start from the beginning', 'I mean of my tasks'])
def test_asked_to_be_taken_through_it_he_is_from_the_top_with_a_card_and_not_told_about_it(w, line):
    "Typed instead of pressed: the walk starts, the first thing stands under his line with its buttons, what stood there is put aside unsettled - and no answer in words takes its place."
    s, c = w
    tid = task(s, 'Offsite agenda'); r = email(s, c, tid, 'gail@northwind.example', '09:00'); go(c, 'begin'); was = on(c)
    metachat.turn(s, 'l1', line, at=was['id'], llm=lambda system, user, *a, **k: brings([1], 'Your list opens with the offsite.'))
    talk = read(c)['talk']; i = next(n for n, x in enumerate(talk) if x.get('line') == 'l1')
    assert [x['role'] for x in talk[i:]] == ['user', 'shown'] and on(c)['why'] == 'Your list opens with the offsite.' and on(c)['id'] == talk[-1]['id'] != was['id'] and read(c)['walk']['on']
    assert s.get_review(r)['Status'] == 'pending' and s.get_task(tid)['Status'] == 'open'


def test_new_chat_keeps_words_a_task_never_took(w):
    "Given to a task's agent and not gone in: it is still his to send again, so New chat leaves it standing - and puts away one that did go in."
    from taskuary import chatlog
    s, c = w; tid = task(s, 'Offsite agenda')
    for lid, err in (('lost', 'The agent did not start.'), ('went', '')):
        chatlog.put(s, tid, 'line', f'x{lid}', {'text': 'Book the room', 'err': err})
        s.add_operation({'OpId': lid, 'Kind': 'agent.line', 'TargetKind': metachat.LINE, 'TargetId': tid, 'ParamsJson': json.dumps({'text': 'Book the room', 'files': [], 'to': None, 'target': None, 'at': None, 'boot': metachat._BOOT, 'line': f'x{lid}'}), 'Actor': 'owner', 'Version': 1, 'Status': 'done'})
    metachat._dock(s); assert [(r['id'], r['state']) for r in go(c, 'fresh')['talk']] == [('lost', 'failed')]


def test_a_mail_asked_for_by_name_is_that_mail_and_next_goes_on_from_it(w):
    "Its task waits on an approval: the mail he named comes up, not the approval. And Next on it is the next thing, though he never pressed Walk."
    s, c = w; tid = task(s, 'Offsite agenda'); mid = mail(s, 'Offsite agenda', 'c-offsite', tid); r = email(s, c, tid, 'gail@northwind.example', '09:00'); metachat._dock(s)
    with railwalk.seated(metachat.SEAT): concierge._paged(s, metachat._dock(s), None, 'page.open', {'ref': f'm{mid}'}, '', 'owner')
    got = on(c); assert 'd' not in got and got['item']['tid'] == tid, got
    assert not read(c)['walk']['on']; go(c, 'move', got['id']); go(c, 'on'); assert on(c)['d']['rids'] == [r]


def test_what_was_advised_before_it_changed_is_not_said_of_it_now(w):
    "Asked for by name while it stands there: with its advice while it is as it was, and without once somebody wrote on it."
    s, c = w; tid = task(s, 'Site map'); mail(s, 'Site map', 'c-map', tid)
    assert metawalk.bring_up(s, tid=tid, why='I would close it.'); first = on(c)
    metawalk.bring_up(s, tid=tid); same = on(c); assert same['id'] != first['id'] and 'I would close it.' in same['why']
    mail(s, 'Site map', 'c-map', tid, when='2026-12-27 09:00:00', body='Please keep it open.'); funnel.invalidate()
    metawalk.bring_up(s, tid=tid); now = on(c); assert now['id'] != same['id'] and now['note'] == 'new' and not now.get('why')


# ── what the review of 2026-12-30 left open ───────────────────────────────────
def test_next_reads_the_lines_he_was_shown_and_brings_the_folded_ones_up_again(w, monkeypatch):
    s, c = w; over(monkeypatch)
    for n in ('The lift is fixed', 'The office is closed', 'New badges'): notice(s, n, n)
    go(c, 'begin'); f = on(c); hid = [x['key'] for x in f['news'] if x['title'] == 'New badges']; assert len(f['news']) == 3 and hid
    go(c, 'move', f['id'], unseen=hid); assert len(next(r for r in read(c)['talk'] if r['id'] == f['id'])['came']['keys']) == 2
    walkworld.reconcile(s); go(c, 'on'); g = on(c); assert [x['title'] for x in g.get('news') or [g['item']]] == ['New badges']
    assert not g.get('news') or g.get('open'), 'open this time: folded again, his Next would never pass it'
def test_back_from_the_phone_the_tab_shows_what_stands_as_it_is_now(w, monkeypatch):
    from taskuary import remote_assistant as ra
    s, c = w; over(monkeypatch); t = task(s, 'Order a scanner'); walkworld.reconcile(s); go(c, 'begin'); f = on(c); assert f['item']['tid'] == t
    monkeypatch.setattr(ra, 'connector_for_chat', lambda *a, **k: {'ConnectorId': 1, 'Type': 'whatsapp', 'Active': 1}); monkeypatch.setattr(ra, 'send', lambda *a, **k: None); ra.speaks_here(s, 'whatsapp', '1555@s.whatsapp.net', 1)
    concierge.close_task(s, t, 'owner'); walkworld.reconcile(s); assert c.post('/api/concierge/handoff/end', json={}).status_code == 200
    assert next(r for r in read(c)['talk'] if r['id'] == f['id'])['came']['did'] == 'gone' and not read(c)['walk']['focus']


# ── what is old goes together, counted first ──────────────────────────────────
def old_asked(s, c, lid='o1', hours=24):
    return metachat.turn(s, lid, 'clear everything older than a day', at=(on(c) or {}).get('id'), llm=lambda *a, **k: 'CALL: ' + json.dumps({'kind': 'pipe.clear', 'params': {'select': {'older_than_hours': hours}}}))
def test_what_is_old_is_counted_first_and_one_press_clears_the_very_rows_counted(w):
    s, c = w
    for i in range(3): notice(s, f'Lift note {i}', f'old{i}')
    walkworld.reconcile(s); old_asked(s, c); f = on(c)
    assert f and f['old']['n'] == 3 and 'Clear 3 items' in f['why'] and not f.get('came'), 'the count, and nothing gone yet'
    notice(s, 'Came after the count', 'late'); walkworld.reconcile(s)
    go(c, 'clear_old', f['id'], said='Clear 3'); r = next(r for r in read(c)['talk'] if r['id'] == f['id'])
    assert r['came']['did'] == 'cleared' and r['came']['words'] == 'Cleared 3 items. Search still finds them.'
    left = str(funnel.pile(s)); assert 'Came after the count' in left and 'Lift note' not in left
    assert c.post('/api/metachat/focus', json={'do': 'clear_old', 'id': f['id']}).status_code == 409, 'once'
def test_the_tasks_he_names_are_closed_at_his_word_each_with_its_way_back(jobs):
    "'Close that one', said three ways and answered each time with 'press Mark done' (the twenty-second new user). The owner, 2027-01-01: 'Yes on 1'."
    s, c, t = jobs; go(c, 'begin'); refs = [metachat.task_ref(t[n]) for n in (1, 2, 4)]; heard = []
    metachat.turn(s, 'l1', 'close those three', llm=lambda system, user, *a, **k: heard.append(user) or ('CALL: ' + json.dumps({'kind': 'pipe.close', 'params': {'select': {'keys': refs}}}) if len(heard) == 1 else 'All three are closed.'))
    assert [s.get_task(t[n])['Status'] for n in (1, 2, 4)] == ['done'] * 3 and s.get_task(t[5])['Status'] == 'open' and 'marked done' in heard[1]
    r = next(r for r in read(c)['talk'] if (r.get('came') or {}).get('said')); assert {x['tid'] for x in r['sweep']} == {t[1], t[2], t[4]} and {e['did'] for e in r['came']['each'].values()} == {'closed'}
    go(c, 'reopen', r['id'], tid=t[2]); assert s.get_task(t[2])['Status'] == 'open' and s.get_task(t[1])['Status'] == 'done', 'that one alone'
def test_the_task_before_him_is_closed_at_his_word_where_it_stands(w, monkeypatch):
    s, c = w; tid = task(s, 'Scanner is down'); mail(s, 'Scanner is down', 'c1', tid); over(monkeypatch); go(c, 'begin'); f = on(c); heard = []
    say = ['CALL: {"kind": "close", "params": {}}', 'CALL: ' + json.dumps({'kind': 'close', 'params': {'on': metachat.task_ref(tid)}}), 'Closed.']
    metachat.turn(s, 'l1', 'its sorted, close it', at=f['id'], llm=lambda system, user, *a, **k: (heard.append(user), say.pop(0))[1])
    assert metachat.task_ref(tid) in heard[1] and s.get_task(tid)['Status'] == 'done' and len([r for r in read(c)['talk'] if r['role'] == 'shown']) == 1, 'named, and drawn once'
    assert next(r for r in read(c)['talk'] if r['id'] == f['id'])['came']['did'] == 'closed'; go(c, 'reopen', f['id']); assert s.get_task(tid)['Status'] == 'open'
@pytest.mark.parametrize('held', ['an email', 'a question', 'its agent', 'new mail'])
def test_no_word_of_his_closes_a_task_over_what_he_would_lose(w, monkeypatch, held):
    s, c = w; tid = task(s, 'Scanner is down'); mail(s, 'Scanner is down', 'c1', tid); over(monkeypatch); go(c, 'begin'); f = on(c); rid = None
    if held == 'an email': rid = email(s, c, tid, 'erin@northwind.example', '09:00')
    if held == 'a question': rid = question(s, c, tid, '09:00')
    if held == 'its agent': monkeypatch.setattr(general, 'working', lambda st, t, said=False: int(t) == tid)
    if held == 'new mail': mail(s, 'Scanner is down', 'c1', tid, when='2026-12-27 09:00:00', body='It broke again.')
    for n, kind in enumerate(('close', 'pipe.close')):
        p = {'on': metachat.task_ref(tid)} if kind == 'close' else {'select': {'keys': [metachat.task_ref(tid)]}}; heard = []
        metachat.turn(s, f'l{n}', 'close it', at=f['id'], llm=lambda system, user, *a, **k: heard.append(user) or ('It is done.\nCALL: ' + json.dumps({'kind': kind, 'params': p}) if len(heard) == 1 else 'Something waits there.'))
        assert s.get_task(tid)['Status'] == 'open' and (not rid or s.get_review(rid)['Status'] == 'pending') and 'othing' in ''.join(heard[1:] or ['nothing']), (kind, heard[1:])
def test_it_closes_and_clears_nothing_where_he_typed_nothing(w, monkeypatch):
    "Its own turn answers no line of his, and what it read may be a stranger's mail."
    s, c = w; tid = task(s, 'Floor training'); mail(s, 'Floor training', 'c1', tid); mail(s, 'The lift is fixed', 'c-lift', status='unread')
    for kind, p in (('close', {'on': metachat.task_ref(tid)}), ('pipe.close', {'select': {'keys': [metachat.task_ref(tid)]}}), ('pipe.clear', {'select': {'kind': 'fyi'}})): assert 'Nothing was done' in metachat.carry(s, kind, p)[0]
    assert s.get_task(tid)['Status'] == 'open' and unread(s) == 1
def test_of_several_he_names_the_one_that_waits_for_him_stays_and_is_said(jobs, monkeypatch):
    "'One press below will close' four, over Mark done (1): nobody was told what was left out (the fourteenth new user, 2026-12-31)."
    from taskuary import bulk
    assert bulk.refusal({'kind': 'wrapup', 'lane': 'yours', 'tid': 4}, 'close') == '' and bulk.refusal({'kind': 'wrapup', 'lane': 'yours', 'tid': 4, 'rid': 9}, 'close'), 'finished goes; one with a draft on it does not'
    s, c, t = jobs; rid = email(s, c, t[1], 'gail@northwind.example', '09:00'); walkworld.reconcile(s); refs = [metachat.task_ref(t[n]) for n in (1, 2, 4)]; heard = []
    metachat.turn(s, 'l1', 'close those three', llm=lambda system, user, *a, **k: heard.append(user) or ('CALL: ' + json.dumps({'kind': 'pipe.close', 'params': {'select': {'keys': refs}}}) if len(heard) == 1 else 'Two are closed; the first waits for you.'))
    assert 'Not closed' in heard[1] and 'Floor job 1' in heard[1].split('Not closed')[1] and [s.get_task(t[n])['Status'] for n in (1, 2, 4)] == ['open', 'done', 'done'] and s.get_review(rid)['Status'] == 'pending'
@pytest.mark.parametrize('typed', [False, True], ids=['pressed', 'typed'])
def test_a_draft_it_would_not_send_is_not_drawn_over_its_send(w, monkeypatch, typed):
    "'I'd clarify which day she means' over 'yes, Tuesday works' and a green Send, twice (the fourteenth new user, 2026-12-31)."
    s, c = w; tid = task(s, 'Safety training'); r = email(s, c, tid, 'erin@northwind.example', '09:00'); heard = []
    def ai(system, user, *x, **k):
        heard.append(user); row = [z['row'] for z in shown(user) if 'waits_for_their_press' in z]
        return ("The day is wrong.\nCALL: " + json.dumps({'kind': 'next', 'params': {'rows': row, 'as_written': False}})) if len(heard) == 1 else 'Its agent has to write that one again.'
    monkeypatch.setattr(concierge, 'brain', lambda *x, **k: ai)
    metachat.turn(s, 'l1', 'what is next?', llm=ai) if typed else go(c, 'begin')
    assert metawalk.UNFIT in heard[1] and 'd' not in (on(c) or {}) and s.get_review(r)['Status'] == 'pending', read(c)['talk']
    assert not metawalk.unfit([('a', {'title': 'x'}, {'key': 'a'})], {'rows': [1], 'as_written': False}), 'a row with no draft on it has nothing to hold back'
def test_what_he_settled_in_a_chat_put_away_today_is_known_as_settled(w, monkeypatch):
    "New chat, and the booking he had put down and the letter he had sent came up as new (the fourteenth new user, 2026-12-31)."
    s, c = w; tid = task(s, 'Safety training'); mail(s, 'Safety training', 'm1', tid, '2026-12-31 08:00:00', body='Is Tuesday good?'); r = email(s, c, tid, 'erin@northwind.example', '09:00'); walkworld.reconcile(s)
    over(monkeypatch); go(c, 'begin'); assert on(c)['d']['rids'] == [r]; assert not metawalk._earlier(s)
    s.cx.execute("UPDATE review SET Status='rejected' WHERE ReviewId=?", (r,)); s.cx.commit(); go(c, 'fresh')
    assert 'put down by them' in metawalk._earlier(s)[tid]; rows = metawalk._has(s, metawalk.state(s), metawalk._waits(s), metawalk.railwalk._rows(s), True)[0]
    assert any('put down by them' in str(f.get('in_an_earlier_chat_today')) for _, f, x in rows if x and x.get('tid') == tid), rows
def test_after_a_new_chat_what_it_says_of_a_thing_seen_before_is_still_said(w, monkeypatch):
    "Each thing came up bare, in the plain order: the note that it was settled earlier read as a change since the coordinator looked, and its words were dropped (the fifteenth new user, 2026-12-31)."
    s, c = w; tid = task(s, 'Safety training'); mail(s, 'Safety training', 'm1', tid, '2026-12-31 08:00:00', body='Is Tuesday good?'); walkworld.reconcile(s); heard = []
    def ai(system, user, *x, **k): heard.append(user); return brings([r['row'] for r in shown(user) if r['title'] == 'Safety training'], 'You answered this earlier; I would close it.')
    monkeypatch.setattr(concierge, 'brain', lambda *x, **k: ai); go(c, 'begin'); assert 'I would close it' in on(c)['why']; go(c, 'fresh'); go(c, 'begin')
    assert 'in_an_earlier_chat_today' in heard[-1] and 'I would close it' in on(c)['why'], on(c)
def test_a_thing_of_an_earlier_chat_says_whether_anything_came_of_it_since(w):
    "Four he had settled were walked through once more after New chat, a press each (the eighteenth new user, 2027-01-01)."
    s, c = w; tid = task(s, 'Safety training'); email(s, c, tid, 'gail@northwind.example', '09:00'); go(c, 'begin'); rid = on(c)['d']['rids'][0]
    s._exec("UPDATE review SET Status='approved' WHERE ReviewId=?", (rid,)); go(c, 'fresh'); assert 'nothing has come of it since' in metawalk._earlier(s)[tid]
    s.add_message({'TaskId': tid, 'Channel': 'email', 'ExternalId': 'late', 'Subject': 'Safety training', 'FromEmail': 'gail@northwind.example', 'BodyText': 'Another day?', 'SentAt': '2099-01-04 09:00:00', 'Direction': 'in'})
    assert 'nothing has come' not in metawalk._earlier(s)[tid]
def test_what_he_settled_is_not_gone_through_again_after_a_new_chat_till_something_comes_of_it(w):
    "'Nothing else needs your approval', and Next brought the tyres, the expenses and a supplier once more (three new users, 2027-01-01)."
    s, c = w; tid = task(s, 'Forklift tyres'); mail(s, 'Forklift tyres', 'm1', tid, '2026-12-27 08:00:00', body='Shall I?'); email(s, c, tid, 'ray@northwind.example', '09:00'); walkworld.reconcile(s); go(c, 'begin'); rid = on(c)['d']['rids'][0]
    s._exec("UPDATE review SET Status='approved', DecidedBy='owner', DecidedAt=? WHERE ReviewId=?", (time.strftime('%Y-%m-%d %H:%M:%S'), rid)); funnel.invalidate()
    key = next(r['key'] for r in railwalk._rows(s) if r.get('tid') == tid); go(c, 'fresh'); assert key in metawalk.state(s)['seen']; go(c, 'begin'); assert not on(c) or (on(c).get('item') or {}).get('tid') != tid
    assert c.post('/api/metachat/focus', json={'do': 'bring', 'tid': tid}).status_code == 200 and on(c)['item']['tid'] == tid, 'a link to it opens it here'
    assert c.post('/api/metachat/focus', json={'do': 'bring', 'tid': 9999}).status_code == 409
    go(c, 'fresh'); assert key in metawalk.state(s)['seen'], 'looked at again is no news'
    mail(s, 'Forklift tyres', 'm1', tid, '2099-01-04 08:00:00', body='The price went up.'); walkworld.reconcile(s); go(c, 'fresh'); assert key not in metawalk.state(s)['seen'], 'something came: it is new to him'
def test_a_list_he_wrote_past_is_not_brought_again(jobs, monkeypatch):
    "'Too much, just close what is finished', one press, and the same list stood there again, word for word (the twenty-first new user, 2027-01-01)."
    s, c, t = jobs; sweeps(monkeypatch, [1, 2, 3], OLD); go(c, 'begin'); f = on(c); assert f.get('sweep')
    says(s, c, 'too much', False); a = email(s, c, t[6], 'gail@northwind.example', '10:00'); go(c, 'show', read(c)['decisions'][0]['id']); c.post(f'/api/reviews/{a}/decide', json={'verb': 'reject'}); go(c, 'on')
    assert sum('sweep' in r for r in read(c)['talk']) == 1 and all(s.get_task(i)['Status'] == 'open' for i in t)


def test_an_email_that_comes_back_keeps_what_was_said_of_it_and_never_says_his_own_line(w, monkeypatch):
    "'ask gail for that total, and remind me monday' stood over the email it had asked for (the twenty-first new user, 2027-01-01)."
    s, c = w; tid = task(s, 'Lakeview billing'); line = 'ask gail for that total'; s.update_task(tid, {'Summary': line}, 'owner'); email(s, c, tid, 'gail@northwind.example', '09:00'); d = metawalk._waits(s)[0]
    metachat.turn(s, 'l1', line, llm=lambda *a, **k: 'All right.'); assert line not in metawalk._background(s, d)
    with metawalk._GO, railwalk.seated(metachat.seat()):
        st = metawalk.state(s); st['on'] = True; metawalk._put(s, st, ('d', d), (), why='It asks for the 2026 total.'); first = st['focus']; metawalk._aside(s, st, [d]); st['focus'] = None; metawalk._go(s, st, [d], {}); metawalk._save(s, st)
    assert st['focus'] != first and metawalk._row(s, st['focus'])['why'] == 'It asks for the 2026 total.'


def test_what_needs_him_is_counted_as_the_page_counts_it(w):
    "'12 open tasks, all under On you' was said beside '0 need you' (the twenty-first new user, 2027-01-01)."
    s, c = w; a, b = task(s, 'Offsite agenda'), task(s, 'Hall booking'); email(s, c, a, 'gail@northwind.example', '09:00'); items = [{'tid': a, 'lane': 'yours'}, {'tid': b, 'lane': 'yours'}, {'mid': 9, 'lane': 'fyi'}]
    assert metachat.counts(s, items) == 'NEED THEIR PRESS OR ANSWER NOW: 1. OPEN TASKS IN ALL: 2. REPORTS AND NOTICES UNREAD: 1.'
def test_a_reminder_is_told_as_a_reminder(w):
    "'You put this aside until Monday', of a thing he had asked only to be reminded to chase (the eighteenth new user, 2027-01-01)."
    s, c = w; tid = task(s, 'Insurance'); s._exec("UPDATE task SET RemindAt='2099-01-04 09:00:00' WHERE TaskId=?", (tid,)); said = metawalk._still_open(s, [], [])
    assert '2099-01-04 09:00:00' in said and 'put_it_away' not in said
def test_a_task_he_wants_gone_goes_at_one_press_under_its_words(w):
    "'Press Not for me below': it was under More actions, 'highlighted' twice with nothing to see, and the task stood there still (the nineteenth new user, 2027-01-01)."
    s, c = w
    for n, (kind, p) in enumerate((('task.not_a_task', 'ref'), ('pipe.remove', 'keys'), ('button.light', 'ref'))):
        tid = task(s, f'Expenses {n}'); ref = metachat.task_ref(tid); q = {'select': {'keys': [ref]}} if p == 'keys' else {'ref': ref, 'button': 'remove'}
        metachat.turn(s, f'l{n}', 'bin the expenses thing', llm=lambda *a, **k: 'This takes it off your list; Gail is not told.\nCALL: ' + json.dumps({'kind': kind, 'params': q}))
        f = on(c); assert f.get('old'), (kind, f); assert f['old']['named'] == [f'Expenses {n}'] and 'Gail is not told' in f['why'] and s.get_task(tid)['Status'] == 'open', 'his press does it, never his words'
        go(c, 'clear_old', f['id']); assert not s.get_task(tid), kind
def test_what_is_called_over_and_would_stay_open_is_not_offered_as_over(jobs, monkeypatch):
    "'These three are ready to close' - and two could not be (the nineteenth new user, 2027-01-01)."
    from taskuary import taskstate
    s, c, t = jobs; real = taskstate.unfinished; monkeypatch.setattr(taskstate, 'unfinished', lambda st, tid: 'its agent has yet to start' if tid == t[2] else real(st, tid))
    sweeps(monkeypatch, [1, 2, 3, 4], OLD); go(c, 'begin'); x = next(x for x in on(c)['sweep'] if x['tid'] == t[2]); assert x['is'] == 'wanted' and x['why'] == 'its agent has yet to start'
def test_it_knows_whether_mail_that_came_would_be_known_here(w):
    s, c = w; assert 'MAILBOXES READ: none is connected' in metawalk._table(s, [], [])
    cid = s.save_connector({'Type': 'imap', 'Name': 'Mail', 'Active': 1}, 't'); s.save_source({'Name': 'Mail', 'Channel': 'email', 'Address': 'alex@northwind.example', 'ConnectorId': cid}, 't')
    assert 'alex@northwind.example (not read since' in metawalk._sees(s)
    s._exec('UPDATE connector SET LastSyncAt=?, LastError=NULL WHERE ConnectorId=?', (time.strftime('%Y-%m-%d %H:%M:%S'), cid)); assert metawalk._sees(s) == 'alex@northwind.example'
def test_what_changed_since_the_count_stays_and_the_receipt_says_so(w):
    s, c = w; notice(s, 'Lift note', 'old1'); notice(s, 'Badge note', 'old2'); walkworld.reconcile(s); old_asked(s, c); f = on(c); assert f['old']['n'] == 2
    f0 = Factory(s); f0.actor = 'triage'          # ...a second mail on it, itself old: its age says nothing of the change
    f0.route(f0.message(task_id=None, status='filed', subject='Lift note', from_name='Paula Vance', from_email='paula@northwind.example', sent_at='2026-12-27 10:00:00', body='The lift is out again.', conversation_id='old1'), None, 'file', 'information'); walkworld.reconcile(s)
    go(c, 'clear_old', f['id']); r = next(r for r in read(c)['talk'] if r['id'] == f['id'])
    assert 'Lift note' in str(funnel.pile(s)) and 'Badge note' not in str(funnel.pile(s)) and r['came']['words'].startswith('Cleared 1 item.') and '1 item changed since the count' in r['came']['words'], r['came']
def test_next_on_the_count_clears_nothing_and_nothing_that_old_is_said(w):
    s, c = w; notice(s, 'Lift note', 'old1'); walkworld.reconcile(s); old_asked(s, c); f = on(c); go(c, 'move', f['id'])
    assert 'Lift note' in str(funnel.pile(s)) and next(r for r in read(c)['talk'] if r['id'] == f['id'])['came']['did'] != 'cleared'
    old_asked(s, c, 'o2', 24 * 9000); assert 'Nothing on your list that old can be cleared.' in str(read(c)['talk'])
def test_what_only_informs_him_is_told_as_it_is_when_he_comes_back_to_it(day, monkeypatch):
    s, src, c = day; tid = src['D1']['tid']; over(monkeypatch); go(c, 'begin'); has = lambda f: [x for x in f.get('news') or () if x['tid'] == tid]
    for _ in range(40):
        f = on(c)
        if has(f): break
        go(c, 'move', f['id'])
    assert has(f) and len(f['news']) > 1; n = len(f['news']); metawalk.again(s); assert on(c)['id'] == f['id'], 'nothing changed: nothing is drawn again'
    s.add_comment(tid, 'agent', 'update', 'Payworth sent the wrong one: it goes back.'); funnel.invalidate(); metawalk.again(s); g = on(c)
    assert g['id'] != f['id'] and len(g['news']) == n and has(g) and not g.get('why')
def test_what_it_said_of_two_things_stands_over_the_first_of_them(w, monkeypatch):
    s, c = w; a = task(s, 'Offsite'); r = email(s, c, a, 'erin@northwind.example', '09:00'); notice(s, 'The lift is fixed', 'n1'); walkworld.reconcile(s)
    def ai(system, user, *x, **k): rows = shown(user); return brings([next(y['row'] for y in rows if 'waits_for_their_press' in y), next(y['row'] for y in rows if y['title'] == 'The lift is fixed')], 'Erin waits on the offsite, and the lift works again.')
    monkeypatch.setattr(concierge, 'brain', lambda *a, **k: ai); go(c, 'begin'); talk = read(c)['talk']
    assert on(c)['d']['rids'] == [r] and [x.get('text') for x in talk if x['role'] == 'assistant'][-1:] == ['Erin waits on the offsite, and the lift works again.'] and talk[-1]['id'] == on(c)['id'], talk
def test_what_it_said_of_two_things_is_not_said_once_one_of_them_is_settled(w):
    s, c = w; a, b = task(s, 'Offsite'), task(s, 'Venue'); r1 = email(s, c, a, 'erin@northwind.example', '09:00'); r2 = email(s, c, b, 'gail@northwind.example', '10:00')
    def ai(system, user, *x, **k): s.decide_review(r2, 'rejected', None, 'owner'); return brings([y['row'] for y in sorted(shown(user), key=lambda y: 'Offsite' not in y['title']) if 'waits_for_their_press' in y], 'Erin and Gail both wait.')
    metawalk.begin(s, ai); assert on(c)['d']['rids'] == [r1] and 'both wait' not in str(read(c)['talk'])
def test_what_it_said_stays_where_a_thing_it_only_told_of_moved_as_he_read_it(w, monkeypatch):
    """The eleventh new user, 2026-12-31: a new chat opened with a good summary, its sent task's agent wrote its last line meanwhile, and the summary was replaced by the raw email."""
    s, c = w; a = task(s, 'Offsite'); r = email(s, c, a, 'erin@northwind.example', '09:00'); notice(s, 'The lift is fixed', 'n1'); walkworld.reconcile(s); real, moved = metawalk._facts, []
    monkeypatch.setattr(metawalk, '_facts', lambda st, x: {**real(st, x), **({'its_agent_said_last': 'Sent.'} if moved else {})})
    def ai(system, user, *x, **k):
        rows = shown(user); moved.append(1)
        return brings([next(y['row'] for y in rows if 'waits_for_their_press' in y), next(y['row'] for y in rows if y['title'] == 'The lift is fixed')], 'Erin waits on the offsite, and the lift works again.')
    metawalk.begin(s, ai); talk = read(c)['talk']; assert on(c)['d']['rids'] == [r] and 'and the lift works again' in str(talk), talk
def test_his_week_said_with_something_else_is_there_with_it(w):
    s, c = w; a = task(s, 'Offsite'); r = email(s, c, a, 'erin@northwind.example', '09:00'); walkworld.reconcile(s)
    def ai(system, user, *x, **k): rows = shown(user); return brings([next(y['row'] for y in rows if y.get('section') == 'Their own week'), next(y['row'] for y in rows if 'waits_for_their_press' in y)], 'A quiet week. Erin waits on one letter.')
    metawalk.begin(s, ai); f = on(c); week = next(x for x in read(c)['talk'] if x.get('week')); assert f['d']['rids'] == [r] and week['why'] == 'A quiet week. Erin waits on one letter.' and week['id'] != f['id']
def test_news_that_became_his_to_act_on_is_no_news_when_he_comes_back(w, monkeypatch):
    s, c = w; over(monkeypatch); notice(s, 'The lift is fixed', 'n1'); notice(s, 'New badges', 'n2'); notice(s, 'New parking plan', 'n3'); go(c, 'begin'); f = on(c); key = f['news'][0]['key']; real = metawalk._informs
    monkeypatch.setattr(metawalk, '_informs', lambda st, r: r['key'] != key and real(st, r)); metawalk.again(s); g = on(c); assert g['id'] != f['id'] and key not in [x['key'] for x in g['news']] and len(g['news']) == 2
def test_the_very_card_he_asked_for_comes_up_where_its_task_has_two(w, monkeypatch):
    s, c = w; d = lambda n, r: {'id': f'd{n}', 'tid': 7, 'rids': [r]}; put = []
    monkeypatch.setattr(metawalk, '_waits', lambda st: [d(1, 41), d(2, 42)]); monkeypatch.setattr(metawalk, '_put', lambda st, stt, got, *a, **k: put.append(got[1]['id']))
    assert metawalk.bring_up(s, tid=7, rid=42) and put == ['d2']
def test_with_no_model_what_was_written_is_said_without_the_records_own_stamp(w, monkeypatch):
    s, c = w; over(monkeypatch); monkeypatch.setattr(metawalk, '_agent_said', lambda *a: ''); a = task(s, 'Offsite'); email(s, c, a, 'erin@northwind.example', '09:00'); s.update_task(a, {'Summary': ''}, 'owner')
    monkeypatch.setattr(metawalk, '_asks_him', lambda *x: {'what_was_written_to_them': 'Erin Blake, 2026-12-30 09:45:06: Which room?'})
    d = metawalk._waits(s)[0]; assert metawalk._background(s, d) == 'Erin Blake wrote: Which room?'
    monkeypatch.setattr(metawalk, '_asks_him', lambda *x: {'what_was_written_to_them': 'Which room?', 'its_reason': 'agent wrote this reply in its session - approve to send - only to the sender'}); assert metawalk._background(s, d) == 'Which room?'
def test_back_again_is_one_further_back_and_never_another_question_of_that_task(w, monkeypatch):
    s, c = w; ts = [task(s, n) for n in ('Offsite', 'Venue', 'Badges')]; rs = [email(s, c, t, 'erin@northwind.example', f'0{n}:00') for n, t in enumerate(ts, 7)]; over(monkeypatch); seen = []
    go(c, 'begin')
    for n in range(3):
        if n: go(c, 'move', on(c)['id'])
        seen.append(on(c)['d']['id'])
    assert metawalk.back(s) and on(c)['d']['id'] == seen[1] and metawalk.back(s) and on(c)['d']['id'] == seen[0]
    metawalk.bring_up(s, tid=ts[2]); s.decide_review(rs[1], 'rejected', None, 'owner'); email(s, c, ts[1], 'gail@northwind.example', '11:00')
    assert metawalk.back(s) and on(c)['d']['id'] == seen[0], 'the one he left is settled: another on its task is not it'
def test_words_on_two_things_he_asked_for_are_said_once_and_not_after_one_is_settled(w):
    s, c = w; a, b = task(s, 'Offsite'), task(s, 'Venue'); email(s, c, a, 'erin@northwind.example', '09:00'); r2 = email(s, c, b, 'gail@northwind.example', '10:00'); settle = []
    def ai(system, user, *x, **k):
        got = brings([y['row'] for y in sorted(shown(user), key=lambda y: 'Offsite' not in y['title']) if 'waits_for_their_press' in y], 'Erin and Gail both wait.')
        for r in settle: s.decide_review(r, 'rejected', None, 'owner')
        return got
    metachat.turn(s, 'l1', 'what waits?', llm=ai); assert str(read(c)['talk']).count('both wait') == 1 and on(c)['d']['tid'] == a
    settle.append(r2); metachat.turn(s, 'l2', 'and now?', at=on(c)['id'], llm=ai); assert str(read(c)['talk']).count('both wait') == 1 and on(c)['d']['tid'] == a


@pytest.mark.parametrize('stands', [False, True], ids=['not before him', 'before him'])
def test_what_only_informs_him_is_cleared_at_his_word_and_comes_back(w, monkeypatch, stands):
    "'I'd mark all eight as read' - 'ok' - 'I couldn't mark the eight FYIs as read' (the tenth new user, 2026-12-31). The owner, 2027-01-01: 'Yes on 1'."
    s, c = w; over(monkeypatch); tid = task(s, 'Insurance'); heard = []
    for i in range(3): mail(s, f'Notice {i}', f'c-notice{i}', status='unread')
    if stands: go(c, 'begin'); assert len(on(c)['news']) == 3
    metachat.turn(s, 'l1', 'ok', at=(on(c) or {}).get('id'), llm=lambda system, user, **k: heard.append(user) or ('CALL: ' + json.dumps({'kind': 'pipe.clear', 'params': {'select': {'kind': 'fyi'}, 'scope': 'all'}}) if len(heard) == 1 else 'All three are cleared.'))
    assert '3 marked read' in heard[1] and unread(s) == 0 and s.get_task(tid)['Status'] == 'open'
    [r] = told(c); assert r['came']['did'] == 'read' and len(r['came']['keys']) == 3; go(c, 'reopen', r['id']); assert unread(s) == 3
def test_some_of_what_stands_before_him_goes_and_the_rest_stays(w, monkeypatch):
    s, c = w; over(monkeypatch); heard = []
    for i in range(3): mail(s, f'Notice {i}', f'c-notice{i}', status='unread')
    go(c, 'begin'); keep, *rest = [n['key'] for n in on(c)['news']]
    metachat.turn(s, 'l1', 'clear the last two', at=on(c)['id'], llm=lambda system, user, **k: heard.append(user) or ('CALL: ' + json.dumps({'kind': 'pipe.clear', 'params': {'select': {'keys': rest}}}) if len(heard) == 1 else 'Those two are gone.'))
    assert unread(s) == 1 and [n['key'] for n in on(c)['news']] == [keep] and 'came' not in on(c)
