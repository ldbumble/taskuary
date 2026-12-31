"""THE COORDINATOR ON A PHONE (remote_assistant.coordinated): MetaChat's own turn and moves, in a conversation of that chat's own. The people are invented."""
import json
from unittest import mock

import pytest

from taskuary import concierge, metachat, metawalk, railwalk, remote_assistant as ra
import walkworld
from test_metachat import email, read, task, w   # noqa: F401
from test_metawalk import brings, notice, pressed, shown
from test_walk_table import world   # noqa: F401
CHAT = '15550100@s.whatsapp.net'; SEAT = f'whatsapp:{CHAT}'


@pytest.fixture
def phone(w, monkeypatch):
    s, c = w; sent = []
    con = {'ConnectorId': 1, 'Type': 'whatsapp', 'Active': 1}
    monkeypatch.setattr(ra, 'connector_for_chat', lambda *a, **k: con); monkeypatch.setattr(ra, 'doorway', lambda *a: con); monkeypatch.setattr(ra, 'chat_of', lambda *a: CHAT)
    def send(store, channel, chat, text, *a, **k): sent.append(text); ra._SAID.n = getattr(ra._SAID, 'n', 0) + 1
    monkeypatch.setattr(ra, 'send', send); monkeypatch.setattr(concierge, 'pick', lambda *a: 'cli:x'); monkeypatch.setattr(concierge, 'waits', lambda *a: None)
    def says(text, ai=None, **k):
        if ai: monkeypatch.setattr(concierge, 'brain', lambda *a, **kw: ai)
        n = len(sent); ra.respond(s, 'whatsapp', CHAT, text, con['ConnectorId'], **k); return '\n'.join(sent[n:])
    return s, c, sent, says
def seated(): return railwalk.seated(f'whatsapp:{CHAT}')
def of(user, title): return [r['row'] for r in shown(user) if r['title'] == title]


def test_the_phone_speaks_with_the_one_coordinator_by_its_file_and_draws_the_card_under_its_words(phone):
    s, c, sent, says = phone; a = task(s, 'Offsite agenda', Summary='Gail needs the room.'); email(s, c, a, 'gail@northwind.example', '09:00'); heard = []
    s.save_doc('agentsmeta', 'You speak like a captain.', 'owner')
    def ai(system, user, *x, **k): heard.append((system, user)); return brings(of(user, 'Offsite agenda'), 'Gail waits on the room. I would send it.')
    out = says('what do you need from me?', ai)
    assert len(heard) == 1 and 'You speak like a captain.' in heard[0][0] and 'phone' in heard[0][0], 'one model, one answer'
    assert out.index('Gail waits on the room. I would send it.') < out.index('1 ·') and s.get_task(a)['Status'] == 'open'
def test_what_is_said_on_the_phone_stays_there_and_what_was_done_to_a_task_is_done_everywhere(phone):
    s, c, sent, says = phone; a, b = task(s, 'Offsite agenda'), task(s, 'Venue'); r = email(s, c, a, 'gail@northwind.example', '09:00'); email(s, c, b, 'erin@northwind.example', '10:00')
    says('morning', lambda *x, **k: 'Morning. Two letters wait.'); assert not read(c)['talk'], 'the tab has a conversation of its own'
    s.decide_review(r, 'rejected', None, 'owner'); heard = []
    says('what is left?', lambda system, user, *x, **k: heard.append(user) or 'One.'); assert of(heard[0], 'Venue') and not [x for x in shown(heard[0]) if x['title'] == 'Offsite agenda' and 'waits_for_their_press' in x]
def test_words_for_an_agent_go_to_it_as_typed_from_the_phone_too(phone):
    s, c, sent, says = phone; a = task(s, 'Badges')
    out = says('tell the badges agent to order two extra', lambda *x, **k: 'CALL: ' + json.dumps({'kind': 'agent.tell', 'params': {'ref': metachat.task_ref(a), 'text': 'x'}}))
    assert 'Passed on to the agent on' in out and 'Badges' in out and [json.loads(r['Body'])['text'] for r in s._rows("SELECT Body FROM chatlog WHERE TaskId=? AND Kind='line'", (a,))] == ['tell the badges agent to order two extra']
def test_next_on_the_phone_is_the_coordinators_turn_and_closes_nothing(phone):
    s, c, sent, says = phone; a = task(s, 'Offsite agenda'); r = email(s, c, a, 'gail@northwind.example', '09:00'); notice(s, 'The lift is fixed', 'n1'); walkworld.reconcile(s)
    says('hi', lambda system, user, *x, **k: brings(of(user, 'Offsite agenda'), 'Gail waits.'))
    def ai(system, user, *x, **k): assert pressed(user); return brings(of(user, 'The lift is fixed'), 'Only to know: the lift works.')
    out = says('/next', ai); assert 'Only to know: the lift works.' in out and s.get_review(r)['Status'] == 'pending'
def test_one_channel_at_a_time_and_he_takes_it_back_with_a_press(phone):
    s, c, sent, says = phone; task(s, 'Offsite agenda'); assert c.get('/api/metachat').json()['elsewhere'] is None
    says('hi', lambda *x, **k: 'Hello.'); assert c.get('/api/metachat').json()['elsewhere']['label'] == 'WhatsApp'
    for path, body in (('turn', {'line_id': 'l1', 'text': 'hi'}), ('focus', {'do': 'begin'})):
        r = c.post(f'/api/metachat/{path}', json=body); assert r.status_code == 409 and 'WhatsApp' in r.json()['detail']
    ra.end_handoff(s); assert c.get('/api/metachat').json()['elsewhere'] is None and c.post('/api/metachat/focus', json={'do': 'begin'}).status_code == 200
def test_a_chat_he_left_long_ago_never_shuts_the_tab_and_his_next_word_there_takes_it_back(phone):
    """The owner, 2026-12-31: a hand-over pressed on 11-01 and never ended still read "You are talking on WhatsApp"."""
    s, c, sent, says = phone; at = lambda: c.get('/api/metachat').json()['elsewhere']
    says('hi', lambda *x, **k: 'Hello.'); assert at()['label'] == 'WhatsApp'
    s.set_setting(ra.SESSION_KEY, json.dumps({k: v - 60 * 60 * 24 * 60 for k, v in ra._sessions(s).items()}), 't')
    assert at() is None and c.post('/api/metachat/focus', json={'do': 'begin'}).status_code == 200
    says('hi again', lambda *x, **k: 'Hello.'); assert at()['label'] == 'WhatsApp'
def test_resumed_from_the_desk_it_goes_on_where_that_chat_stood_and_restarted_it_begins_anew(phone):
    s, c, sent, says = phone; a = task(s, 'Offsite agenda'); email(s, c, a, 'gail@northwind.example', '09:00'); asked = []
    def ai(system, user, *x, **k): asked.append(user); return brings(of(user, 'Offsite agenda'), 'Gail waits on this.')
    says('hi', ai); ra.start_handoff(s, 'whatsapp', mode='resume'); assert 'Gail waits on this.' in sent[-1] and len(asked) == 1, 'no model is asked to say it again'
    ra.start_handoff(s, 'whatsapp', mode='restart'); assert len(asked) == 2 and 'OWNER: hi' not in asked[1] and 'THEY: hi' not in asked[1]


# ── what the review of 2026-12-30 found ───────────────────────────────────────
def test_a_press_on_the_phone_is_told_how_it_works_by_the_same_file(phone):
    s, c, sent, says = phone; a = task(s, 'Offsite agenda'); email(s, c, a, 'gail@northwind.example', '09:00'); s.save_doc('agentsmeta', 'You speak like a captain.', 'owner'); heard = []
    says('hi', lambda system, *x, **k: heard.append(system) or 'Hello.'); says('/next', lambda system, *x, **k: heard.append(system) or 'More.')
    assert len(heard) == 2 and all('You speak like a captain.' in x for x in heard)
def test_a_tap_that_comes_while_it_thinks_is_the_answer_and_its_words_are_not_sent(phone):
    import threading
    s, c, sent, says = phone; task(s, 'Offsite agenda'); stop = threading.Event()
    assert says('what is left?', lambda *x, **k: stop.set() or 'An old answer.', cancel=stop) == ''
def test_resume_never_asks_again_what_was_settled_on_the_other_channel(phone):
    s, c, sent, says = phone; a = task(s, 'Offsite agenda'); r = email(s, c, a, 'gail@northwind.example', '09:00')
    says('hi', lambda system, user, *x, **k: brings(of(user, 'Offsite agenda'), 'Gail waits on this.')); s.decide_review(r, 'rejected', None, 'owner'); says('ok', lambda *x, **k: 'Nothing new since.')
    ra.start_handoff(s, 'whatsapp', mode='resume'); assert 'Gail waits on this.' not in sent[-1]
def test_an_ai_that_fails_is_said_and_never_an_all_clear(phone):
    s, c, sent, says = phone; a = task(s, 'Offsite agenda'); email(s, c, a, 'gail@northwind.example', '09:00')
    def down(*x, **k): raise RuntimeError('the model is down')
    out = says('what is left?', down); assert out.strip() and 'Nothing else needs you' not in out
def test_his_press_on_a_line_in_the_tab_waits_too_while_he_is_on_the_phone(phone):
    s, c, sent, says = phone; says('hi', lambda *x, **k: 'Hello.'); assert c.post('/api/metachat/line/l1', json={'again': True}).status_code == 409
def test_after_his_press_on_a_card_it_goes_on_talking(phone):
    s, c, sent, says = phone; a, b = task(s, 'Offsite agenda'), task(s, 'Venue'); r = email(s, c, a, 'gail@northwind.example', '09:00'); email(s, c, b, 'erin@northwind.example', '10:00')
    says('hi', lambda system, user, *x, **k: brings(of(user, 'Offsite agenda'), 'Gail waits.'))
    import pytest as _p
    with _p.MonkeyPatch.context() as m, railwalk.seated(f'whatsapp:{CHAT}'), concierge.delivering(concierge.PHONE):
        m.setattr(concierge, 'brain', lambda *a, **k: lambda system, user, *x, **kw: brings(of(user, 'Venue'), 'Next, Erin on the venue.'))
        out = ra.press_card(s, r, 'reject')
    assert 'Next, Erin on the venue.' in out
def _presses(s, r, ai):
    with pytest.MonkeyPatch.context() as m, railwalk.seated(f'whatsapp:{CHAT}'), concierge.delivering(concierge.PHONE):
        m.setattr(concierge, 'brain', lambda *a, **k: ai); return ra.press_card(s, r, 'reject')
def test_what_he_did_is_said_as_done_when_the_next_thing_fails(phone, monkeypatch):
    s, c, sent, says = phone; a = task(s, 'Offsite agenda'); r = email(s, c, a, 'gail@northwind.example', '09:00')
    says('hi', lambda system, user, *x, **k: brings(of(user, 'Offsite agenda'), 'Gail waits.')); monkeypatch.setattr(ra, '_next_said', mock.Mock(side_effect=RuntimeError('the store is busy')))
    out = _presses(s, r, lambda *x, **k: ''); assert s.get_review(r)['Status'] == 'rejected' and 'Not done' not in out and out.strip()
def test_a_card_opened_beside_it_moves_nothing_else_off_the_table(phone):
    from taskuary import metawalk
    s, c, sent, says = phone; a, b = task(s, 'Offsite agenda'), task(s, 'Venue'); email(s, c, a, 'gail@northwind.example', '09:00'); r = email(s, c, b, 'erin@northwind.example', '10:00')
    says('hi', lambda system, user, *x, **k: brings(of(user, 'Offsite agenda'), 'Gail waits.'))
    with railwalk.seated(f'whatsapp:{CHAT}'): at = metawalk.state(s)['focus']
    _presses(s, r, lambda *x, **k: 'More.')
    with railwalk.seated(f'whatsapp:{CHAT}'): assert at and metawalk.state(s)['focus'] == at


# ── the open findings of the review ───────────────────────────────────────────
def _acts(s, act, ai=None, item=None):
    "One of his picks, run as the chat's worker runs it."
    with pytest.MonkeyPatch.context() as m, railwalk.seated(SEAT), concierge.delivering(concierge.PHONE):
        m.setattr(concierge, 'brain', lambda *a, **k: ai or (lambda *a, **k: '')); return ra.run_act(s, act, item)
def _table(s):
    with railwalk.seated(SEAT): st = metawalk.state(s); return metawalk._row(s, st['focus'])
def _fails(monkeypatch): monkeypatch.setattr(metawalk, 'advance', mock.Mock(side_effect=RuntimeError('the store is busy')))
def _unread(s, *titles): return {r['title'] for r in railwalk._rows(s)} >= set(titles)
def _news(s, says, *titles):
    for i, t in enumerate(titles): notice(s, t, f'n{i}')
    walkworld.reconcile(s); out = says('what is new?', lambda system, user, *x, **k: brings([r['row'] for r in shown(user) if r['title'] in titles], 'Only to know.')); assert _table(s)['news']; return out


@pytest.mark.parametrize('road', ['settle', 'close', 'next'])
def test_what_a_pick_did_is_said_when_what_comes_after_it_fails(phone, monkeypatch, road):
    s, c, sent, says = phone; a, b = task(s, 'Order a scanner'), task(s, 'Book the van'); walkworld.reconcile(s)
    if road == 'next': _news(s, says, 'The lift is fixed', 'The office is closed'); act = {'t': 'next'}
    else: act = {'t': 'close', 'tid': a}
    if road == 'settle':
        with railwalk.seated(SEAT):
            old = [{'tid': t, 'title': 'x', 'key': f'task:{t}', 'mark': [], 'stands': metawalk._stands(s, t), 'heard': metawalk._heard(s, t), 'is': 'over', 'why': 'done'} for t in (a, b)]
            st = metawalk.state(s); st.update(on=True, focus=metawalk._add(s, {'sweep': old})); metawalk._save(s, st); act = {'t': 'meta_settle', 'id': st['focus'], 'word': {str(t): {'is': 'over'} for t in (a, b)}}
    _fails(monkeypatch); out = _acts(s, act)
    if road == 'next': assert not _unread(s, 'The lift is fixed'), 'they were read'
    else: assert s.get_task(a)['Status'] == 'done' and ('Done.' in out or 'closed' in out)
    assert 'Nothing moved' not in out and 'Not done' not in out and '1 · ' in out


def test_a_pick_about_one_thing_marks_nothing_else_read_and_next_comes_back_to_it(phone):
    s, c, sent, says = phone; a = task(s, 'Order a scanner'); _news(s, says, 'The lift is fixed', 'The office is closed'); was = _table(s)['id']
    out = _acts(s, {'t': 'close', 'tid': a}); assert s.get_task(a)['Status'] == 'done' and 'closed' in out and _unread(s, 'The lift is fixed', 'The office is closed') and _table(s)['id'] == was
    back = next(x for x in (ra._ACTS.rows or {}).values() if x['t'] == 'next'); out = _acts(s, back); assert 'The lift is fixed' in out and _unread(s, 'The lift is fixed', 'The office is closed')
    _acts(s, {'t': 'next'}); assert not _unread(s, 'The lift is fixed') and not _unread(s, 'The office is closed')


def test_a_receipt_about_one_notice_leaves_the_batch_open(phone):
    s, _, _, says = phone
    _news(s, says, 'The lift is fixed', 'The office is closed')
    batch = _table(s)
    with railwalk.seated(SEAT):
        out = ra._goes_on(s, 'The lift notice was put away.', key=batch['news'][0]['key'])
    assert 'The lift notice was put away.' in out
    assert _table(s)['id'] == batch['id']
    assert _unread(s, 'The office is closed')


def test_every_mail_a_line_stands_for_is_named_before_next_reads_it(phone):
    s, c, sent, says = phone; notice(s, 'Rota for May', 't1'); notice(s, 'Rota for May, corrected', 't1'); notice(s, 'The lift is fixed', 'n1'); walkworld.reconcile(s)
    folded = [r for r in railwalk._rows(s) if r.get('thread')]; assert len(folded) == 1 and len(folded[0]['thread_items']) == 1
    out = says('what is new?', lambda system, user, *x, **k: brings([r['row'] for r in shown(user) if r.get('section') == 'FYI'], 'Only to know.')); assert '· Rota for May' in out and '\n   Paula Vance: Rota for May' in out and 'The lift is fixed' in out


def test_an_answer_with_nothing_in_it_is_said_as_that_and_never_as_an_all_clear(phone, monkeypatch):
    s, c, sent, says = phone; monkeypatch.setattr(concierge, 'say', lambda *a, **k: {'say': ''})
    out = says('what is left?', lambda *x, **k: ''); assert 'Nothing else needs you' not in out and ra.EMPTY_ANSWER in out
def test_nothing_new_is_said_apart_from_nothing_left(phone, monkeypatch):
    s, c, sent, says = phone; t = task(s, 'Order a scanner'); walkworld.reconcile(s); none = lambda *x, **k: ''
    _acts(s, {'t': 'next'}, none); out = _acts(s, {'t': 'next'}, none); assert 'Nothing else needs you' not in out and 'still in your inbox' in out, out
    concierge.close_task(s, t, 'owner'); walkworld.reconcile(s); assert 'Nothing else needs you right now.' in _acts(s, {'t': 'next'}, none)


def _hears(s, text, mid, ai, monkeypatch, **kw):
    monkeypatch.setattr(concierge, 'brain', lambda *a, **k: ai); monkeypatch.setattr('taskuary.messengers.react', lambda *a, **k: None); ra._locked_respond(s, 'whatsapp', CHAT, text, 1, mid, **kw)
def _lines(s): return s._rows("SELECT * FROM operation WHERE TargetKind LIKE 'metachat.line%'")
def test_a_line_cut_by_a_restart_is_read_again_as_that_same_line_and_answered_once(phone, monkeypatch):
    s, c, sent, says = phone; died = []
    def cut(*x, **k): died.append((s.get_setting(ra.OWED_KEY), [dict(r) for r in _lines(s)])); return 'It never went out.'
    _hears(s, 'what is left?', 'm1', cut, monkeypatch); owed, (line,) = died[0]
    s._exec("UPDATE operation SET Status='running' WHERE OpId=?", (line['OpId'],)); s.set_setting(ra.OWED_KEY, owed, 't'); sent.clear()
    monkeypatch.setattr(metachat, '_BOOT', 'next'); monkeypatch.setattr(ra, 'STARTED', ra.STARTED + 60); ra._ANSWERED.clear(); heard = []
    monkeypatch.setattr(concierge, 'brain', lambda *a, **k: lambda *x, **kw: heard.append(1) or 'Only the badges.'); ra.flush_owed(s); _wait(lambda: not ra.ledger(s, ra.OWED_KEY))
    assert len(heard) == 1 and len(sent) == 1 and 'Only the badges.' in sent[0] and [r['OpId'] for r in _lines(s)] == [line['OpId']] and len([m for m in s._rows('SELECT Body FROM comment') if m['Body'] == 'what is left?']) == 1
def test_an_answer_written_before_the_restart_is_sent_as_it_was_and_no_model_is_asked(phone, monkeypatch):
    s, c, sent, says = phone; held = []
    real = ra.send; monkeypatch.setattr(ra, 'send', lambda st, ch, chat, text, *a, **k: held.append(s.get_setting(ra.OWED_KEY)) or real(st, ch, chat, text))
    _hears(s, 'what is left?', 'm1', lambda *x, **k: 'Only the badges.', monkeypatch); s.set_setting(ra.OWED_KEY, held[0], 't'); sent.clear()
    monkeypatch.setattr(metachat, '_BOOT', 'next'); monkeypatch.setattr(ra, 'STARTED', ra.STARTED + 60); ra._ANSWERED.clear(); monkeypatch.setattr(concierge, 'brain', mock.Mock(side_effect=AssertionError('it is answered')))
    ra.flush_owed(s); _wait(lambda: not ra.ledger(s, ra.OWED_KEY)); assert len(sent) == 1 and 'Only the badges.' in sent[0]
    # ...and the bridge handing that message over again, after one more restart, brings nothing
    ra._ANSWERED.clear(); monkeypatch.setattr(ra, 'enabled', lambda *a: True); monkeypatch.setattr(ra, '_locked_respond', mock.Mock(side_effect=AssertionError('answered already')))
    monkeypatch.setattr(ra.threading, 'Thread', mock.Mock(side_effect=AssertionError('answered already'))); assert ra.intercept(s, 'whatsapp', CHAT, 'what is left?', from_me=True, message_id='m1') and len(sent) == 1
def _wait(f):
    import time
    end = time.time() + 10
    while time.time() < end and not f(): time.sleep(.01)
    assert f()


def _resumed(s, sent, monkeypatch): monkeypatch.setattr(concierge, 'brain', lambda *a, **k: lambda *x, **kw: ''); ra.start_handoff(s, 'whatsapp', mode='resume'); return sent[-1]
def test_resume_shows_no_task_closed_elsewhere_and_no_news_read_there(phone, monkeypatch):
    s, c, sent, says = phone; t = task(s, 'Order a scanner'); walkworld.reconcile(s); says('start', lambda system, user, *x, **k: brings(of(user, 'Order a scanner'), 'The scanner is still to order.')); assert _table(s)['tid'] == t
    concierge.close_task(s, t, 'owner'); walkworld.reconcile(s); assert 'The scanner is still to order.' not in _resumed(s, sent, monkeypatch)
    _news(s, says, 'The lift is fixed', 'The office is closed', 'New badges'); railwalk.read_rows(s, rows := railwalk._rows(s), [r['key'] for r in rows if r['title'] == 'The lift is fixed'], False, 'owner'); walkworld.reconcile(s)
    out = _resumed(s, sent, monkeypatch); assert 'The office is closed' in out and 'New badges' in out and 'The lift is fixed' not in out
def test_resume_lists_only_the_old_tasks_nothing_was_done_on_since(phone, monkeypatch):
    s, c, sent, says = phone; ts = [task(s, x) for x in ('Order a scanner', 'Book the van', 'Renew the lease')]; walkworld.reconcile(s)
    with railwalk.seated(SEAT):
        old = [{'tid': t, 'title': s.get_task(t)['Title'], 'key': f'task:{t}', 'mark': [], 'stands': metawalk._stands(s, t), 'heard': metawalk._heard(s, t), 'is': 'over', 'why': 'done'} for t in ts]
        st = metawalk.state(s); st.update(on=True, focus=metawalk._add(s, {'sweep': old})); metawalk._save(s, st)
    concierge.close_task(s, ts[0], 'owner'); out = _resumed(s, sent, monkeypatch); assert 'Book the van' in out and 'Renew the lease' in out and 'Order a scanner' not in out


def test_what_is_no_answer_here_leaves_the_conversation_where_it_is(phone, monkeypatch):
    s, c, sent, says = phone; task(s, 'Offsite agenda'); no = mock.Mock(side_effect=AssertionError('nothing to read')); ra.keep_offered(s, 'whatsapp', CHAT, ['Next', 'Everything else'], {'Next': {'t': 'next'}})
    monkeypatch.setattr(ra, 'run_act', no); at = lambda: c.get('/api/metachat').json()['elsewhere']
    out = says('7', no); assert 'pick 1 to 2' in out and at() is None; out = says('1', no, images=['/tmp/a.png']); assert 'takes no file' in out and at() is None
    monkeypatch.setattr(ra, 'run_act', lambda *a, **k: 'Next up.'); says('1'); assert at()['label'] == 'WhatsApp'
    ra.keep_offered(s, 'whatsapp', CHAT, ['Next'], {'Next': {'t': 'next'}}); assert 'Fourteen days, then.' in says('14', lambda *x, **k: 'Fourteen days, then.'), 'where he talks, a number is a word like any other'


def test_a_summary_comes_whole(phone):
    from taskuary import chatformat
    s, c, sent, says = phone; long = 'The lift on the third floor is back in service after the part arrived, and the contractor asks that nobody uses the goods lift until Friday, when the second inspection is due at nine. Ends here.'
    row = lambda n: {'key': f'msg:{n}', 'title': f'Notice {n}', 'summary': long}
    with railwalk.seated(SEAT), concierge.delivering(concierge.PHONE): out = ra._brought(s, {'id': 'x', 'news': [row(1), row(2)]})
    assert len(long) > 140 and out.count(long) == 2; parts = chatformat.split('\n'.join(f'{n} {long}' for n in range(60)), chatformat.HARD); assert len(parts) > 1 and all(p.endswith('Ends here.') for p in parts)


def test_a_turn_in_one_conversation_waits_for_none_in_another(phone, monkeypatch):
    import threading
    s, c, sent, says = phone; task(s, 'Offsite agenda'); go, on, out = threading.Event(), threading.Event(), []
    def slow(*x, **k): on.set(); go.wait(20); return 'On the tab.'
    tab = threading.Thread(target=lambda: metachat.turn(s, 'l1', 'What is left?', llm=slow), daemon=True); tab.start(); assert on.wait(10)
    monkeypatch.setattr(concierge, 'brain', lambda *a, **k: lambda *x, **kw: 'On the phone.')
    chat = threading.Thread(target=lambda: out.append(says('what is left?')), daemon=True); chat.start(); chat.join(8); go.set(); tab.join(10); assert out and 'On the phone.' in out[0]
def test_what_is_old_is_counted_on_the_phone_and_goes_by_its_own_choice(phone):
    from taskuary import funnel
    s, c, sent, says = phone; notice(s, 'The lift is fixed', 'n1'); notice(s, 'Badges are in', 'n2'); walkworld.reconcile(s)
    out = says('clear what is older than a day', lambda *x, **k: 'CALL: ' + json.dumps({'kind': 'pipe.clear', 'params': {'select': {'older_than_hours': 24}}}))
    assert 'Clear 2' in out and 'The lift is fixed' in str(funnel.pile(s)), out
    first = out; ra.remember_offered(s, 'whatsapp', CHAT, out); out = says('1', lambda *x, **k: 'That is all.'); assert 'Cleared 2 items' in out and 'The lift is fixed' not in str(funnel.pile(s)), (first, out)
def test_a_number_he_spoke_is_words_and_presses_nothing(phone, monkeypatch):
    s, c, sent, says = phone; monkeypatch.setattr(ra, 'run_act', mock.Mock(side_effect=AssertionError('pressed')))
    ra.keep_offered(s, 'whatsapp', CHAT, ['Send it'], {'Send it': {'t': 'next'}}); assert 'One what?' in says('1', lambda *x, **k: 'One what?', heard=True)
def test_a_choice_that_is_no_good_stops_nothing_he_asked(phone, monkeypatch):
    import threading
    s, c, sent, says = phone; ra.keep_offered(s, 'whatsapp', CHAT, ['Next'], {'Next': {'t': 'next'}}); now = ra.standing_offer(s, 'whatsapp', CHAT); good = lambda *a: ra._good_pick(s, 'whatsapp', CHAT, *a)
    assert good('1', False, False, now) and good('Next', True, False, now)
    assert not good('7', False, False, now) and not good('1', False, False, {**now, 'id': 'gone'}) and not good('Send it', True, False, now) and not good('1', False, True, now)
    monkeypatch.setattr('taskuary.messengers.react', lambda *a, **k: None); monkeypatch.setattr(ra, 'respond', lambda *a, **k: None); key = (id(s), 'whatsapp', 1, CHAT)
    for text, stops in (('7', False), ('1', True)):
        ev = ra._turns[key] = threading.Event()
        ra._locked_respond(s, 'whatsapp', CHAT, text, 1, f'p{text}', offer=now); assert ev.is_set() is stops, text
def test_a_message_handed_over_again_before_the_owed_ones_are_paid_is_still_answered(phone, monkeypatch):
    s, c, sent, says = phone; died = []
    def cut(*x, **k): died.append(s.get_setting(ra.OWED_KEY)); return 'It never went out.'
    _hears(s, 'what is left?', 'm1', cut, monkeypatch); (line,) = _lines(s); s._exec("UPDATE operation SET Status='running' WHERE OpId=?", (line['OpId'],)); s.set_setting(ra.OWED_KEY, died[0], 't'); sent.clear()
    monkeypatch.setattr(metachat, '_BOOT', 'next'); monkeypatch.setattr(ra, 'STARTED', ra.STARTED + 60); ra._ANSWERED.clear(); monkeypatch.setattr(ra, 'enabled', lambda *a: True)
    monkeypatch.setattr(concierge, 'brain', lambda *a, **k: lambda *x, **kw: 'Only the badges.')
    assert ra.intercept(s, 'whatsapp', CHAT, 'what is left?', from_me=True, message_id='m1'); ra.flush_owed(s); _wait(lambda: not ra.ledger(s, ra.OWED_KEY)); assert len(sent) == 1 and 'Only the badges.' in sent[0]
def test_what_he_opens_from_a_menu_is_what_his_next_is_off(phone):
    s, c, sent, says = phone; a, b = task(s, 'Offsite agenda'), task(s, 'Order a scanner'); email(s, c, a, 'gail@northwind.example', '09:00'); walkworld.reconcile(s)
    says('hi', lambda system, user, *x, **k: brings(of(user, 'Offsite agenda'), 'Gail waits.'))
    with seated(), concierge.delivering(concierge.PHONE): assert 'Order a scanner' in ra.run_act(s, {'t': 'open', 'key': f'task:{b}'}, None)
    with seated(): f = metawalk._row(s, metawalk.state(s)['focus']); assert f['item']['tid'] == b
@pytest.mark.parametrize('state,said', [('unsure', 'It is not known whether'), ('stopped', 'stopped before it finished'), ('has', 'Passed on to')])
def test_words_nobody_is_known_to_have_are_never_said_as_passed_on(phone, state, said):
    s, *_ = phone; assert ra._line_went(s, {'state': state, 'tid': task(s, 'Badges'), 'title': 'Badges'}).startswith(('It', 'The', 'Passed')) and said in ra._line_went(s, {'state': state, 'tid': 1, 'title': 'Badges'})
def test_back_on_the_phone_is_what_he_was_shown_before_and_a_group_of_news_is_one_thing(phone):
    from taskuary import phone_walk
    s, c, sent, says = phone; a, b = task(s, 'Offsite agenda'), task(s, 'Venue'); email(s, c, a, 'gail@northwind.example', '09:00'); email(s, c, b, 'erin@northwind.example', '10:00'); notice(s, 'The lift is fixed', 'n1'); notice(s, 'Badges are in', 'n2'); walkworld.reconcile(s)
    says('hi', lambda system, user, *x, **k: brings(of(user, 'Offsite agenda'), 'Gail waits.')); says('/next', lambda system, user, *x, **k: brings(of(user, 'Venue'), 'Erin waits.'))
    at = lambda: metawalk._row(s, metawalk.state(s)['focus'])
    with seated(), concierge.delivering(concierge.PHONE):
        assert at()['d']['tid'] == b; phone_walk.navigate(s, 'back', None); assert at()['d']['tid'] == a
        news = [r for r in railwalk._rows(s) if metawalk._informs(s, r)]; assert ra._onto(s, railwalk.as_item(s, news)) and len(at()['news']) == 2
