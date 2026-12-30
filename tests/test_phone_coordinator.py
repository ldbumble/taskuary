"""THE COORDINATOR ON A PHONE (remote_assistant.coordinated): MetaChat's own turn and moves, in a conversation of that chat's own. The people are invented."""
import json
from unittest import mock

import pytest

from taskuary import concierge, metachat, railwalk, remote_assistant as ra
import walkworld
from test_metachat import email, read, task, w   # noqa: F401
from test_metawalk import brings, notice, pressed, shown
from test_walk_table import world   # noqa: F401
CHAT = '15550100@s.whatsapp.net'


@pytest.fixture
def phone(w, monkeypatch):
    s, c = w; sent = []
    con = {'ConnectorId': 1, 'Type': 'whatsapp', 'Active': 1}
    monkeypatch.setattr(ra, 'connector_for_chat', lambda *a, **k: con); monkeypatch.setattr(ra, 'doorway', lambda *a: con); monkeypatch.setattr(ra, 'chat_of', lambda *a: CHAT)
    def send(store, channel, chat, text, *a, **k): sent.append(text)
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
