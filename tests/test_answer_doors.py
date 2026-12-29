"""EVERY DOOR HIS ANSWER COMES IN BY, AGAINST EVERYTHING THAT CAN HAPPEN TO IT (workerstate.answer, the one operation; its stored record, claim):
the first press, a question replaced meanwhile, a delivery that fails, is not heard from or raises, a retry after the question was replaced, and a stop, an end or
a restart in the middle of the typing. Each door SHOWS him the question first (`show`) and answers with what that screen holds - the page's read, the message the phone sent -
never with a name the test hands it. A new door is a row in DOORS. The page's own box, rendered, is website/test/oneChatReader.test.mjs: both read
tests/fixtures/box_answer.json, the body it posts."""
import json, threading, time
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

import pytest
from fastapi.testclient import TestClient

from taskuary import card, concierge, config, funnel, general, messengers, railwalk, remote_assistant as ra, server, terminal as term, workerstate as ws
from taskuary.store import MemoryStore

ASK, PICKS = 'Which plan should I renew?', ['Basic', 'Pro']
BODY = json.loads((Path(__file__).parent / 'fixtures' / 'box_answer.json').read_text(encoding='utf8'))


class Pane:
    "A terminal an agent stands in, asking: what is typed there, and how the typing is said to have gone - `goes` None is not heard from, an exception is raised."
    def __init__(self, s, tid):
        self.sid, self.task_id, self.store, self.alive, self.mode, self.cwd, self.agent, self.label = 'run1', tid, s, True, 'auto', 'C:/code/portal', 'coding', 'coding'
        self.argv, self.cli, self.ext_id, self.last, self.n, self.typed, self.goes, self.write = ['claude'], 'claude', '', 1.0, 0, [], True, lambda b: None
        self.started, self.started_ts = '2026-12-01 09:00:00', 1.0
        self.witness = SimpleNamespace(note=lambda n: None)
    def tail(self, n=3): return []
    def status_tail(self, n=6): return []
    def waiting(self): return True
    def row(self): return {'taskId': self.task_id, 'sid': self.sid, 'agent': 'coding', 'label': 'coding', 'mode': 'auto', 'alive': True, 'waiting': True, 'started': self.started,
                           'request': ws.asking_of(self.store, self)}


@pytest.fixture
def w(monkeypatch):
    s = MemoryStore(); funnel.invalidate(); funnel.forget_states()
    for k in ('calendar_enabled', 'coding_auto_enabled', 'auto_draft_enabled'): s.set_setting(k, '0', 't')
    tid = s.create_task({'Title': 'Renew the plan', 'Kind': 'coding', 'Status': 'in_progress', 'OriginBase': 'owner'}, 'owner'); p = Pane(s, tid)
    def into(t, text, done=None, **_):
        p.typed.append(text)
        if isinstance(p.goes, Exception): raise p.goes
        if p.goes is not None and done: done(p.goes)
    monkeypatch.setattr(server, 'store', s); monkeypatch.setattr(term, 'SESSIONS', {'run1': p}); monkeypatch.setattr(term, 'live_sessions', lambda *a, **k: [p.row()] if p.sid in term.SESSIONS else [])
    monkeypatch.setattr(term, 'type_into', into); monkeypatch.setattr(ws, 'PUT_DOWN', 0); monkeypatch.setattr(ra, 'promise', lambda *a, **k: False)
    return SimpleNamespace(s=s, tid=tid, p=p, c=TestClient(server.app))


def asks(w, choices=PICKS, kind='input_needed'):
    ws.record(w.s, w.tid, 'run1', kind, request_id='q1', text=ASK, choices=choices, source='screen' if choices else 'hook'); return waits(w)[0]
def waits(w): return [r['target'] for r in ws.status(w.s, w.tid)['requests']]
def replaced(w, choices=PICKS):
    "...he answered at the terminal itself, and the agent asks the same words again: a new question, by the same request id."
    ws.record(w.s, w.tid, 'run1', 'working', text='on it'); return asks(w, choices)
def said(w): return ' | '.join(c['Body'] for c in w.s.list_comments(w.tid))
def went(w): return any('- delivered to' in c['Body'] for c in w.s.list_comments(w.tid))


# ── the doors: (what he is shown, his words given there) ────────────────────────────────────────────────────────
def page(w): return w.c.get(f'/api/tasks/{w.tid}/conversation').json()['answers']
def a_file(w):
    d = config.home() / 'attachments'; d.mkdir(parents=True, exist_ok=True); f = d / 'plans.txt'; f.write_text('Basic, Pro'); return str(f)
def box(w, seen, words, files=()):
    r = w.c.post(f'/api/tasks/{w.tid}/assistant/messages', json={**BODY, 'text': words, 'target': seen, 'attachments': list(files), 'line_id': f'l{time.monotonic_ns()}'}); assert r.status_code == 200, r.json()
def box_file(w, seen, words): box(w, seen, words, [a_file(w)])
def ask_card(w, seen, words): out = card.press(w.s, f'ask:{w.tid}:{seen}', 'approve', words); assert out['ok'], out['did']
def op(w, seen, words, **kw): server._run_operation({'kind': 'agent.answer', 'target': w.tid, 'params': {'text': words, 'target': seen, **kw}}, None)
def op_file(w, seen, words): op(w, seen, words, files=[a_file(w)])

SENT = []
def phone(w):
    "His phone: Walk me through my tasks, and it sends the card with the question on it."
    w.s.set_setting('phone_assistant', '1', 't'); ra.owner_spoke(w.s, 'whatsapp', 'chat1'); SENT.clear(); funnel.invalidate(); funnel.forget_states()
    with out_there(), concierge.delivering(concierge.PHONE), railwalk.seated('whatsapp:chat1'): ra.send(w.s, 'whatsapp', 'chat1', ra.run_act(w.s, {'t': 'walk'}, None), None)
    assert ASK in SENT[-1], SENT[-1]
    return SENT[-1]
def out_there(): return mock.patch.object(messengers, 'wa_send', side_effect=lambda s, chat, text, *a, **k: SENT.append(text) or {'ok': True})
def reply(w, words, model=None):
    n, asked = len(SENT), []
    def brain(system, user, **kw):
        assert model, 'his answer is no words for the model'
        asked.append(user); return f'CALL: {json.dumps(model)}' if len(asked) == 1 else 'It is not known.'
    with out_there(), mock.patch.object(concierge, '_brain_for', return_value=brain): ra.respond(w.s, 'whatsapp', 'chat1', words, None)
    said_ = ' '.join(SENT[n:])
    if not any(x in said_ for x in ('Told', 'On its way to', 'Done')): raise ValueError(said_)
    return said_
def number(w, words):
    offered = json.loads(w.s.get_setting(f'{ra.OFFERED_KEY}:whatsapp:chat1') or '[]'); assert words in offered, offered; return str(offered.index(words) + 1)
def phone_number(w, seen, words): reply(w, number(w, words))
def phone_typed(w, seen, words): reply(w, words, {'kind': 'answer_agent', 'params': {'text': words}})
def tool_call(w, seen, words): reply(w, words, {'kind': 'agent.answer', 'params': {'ref': f'TQ-{w.tid:04d}', 'text': words}})
def tapped(w):
    "...a card with Answer it under it (a turn that promotes it; today's walk draws none), tapped: his next line is the answer to what that card showed."
    phone(w)
    with out_there(), concierge.delivering(concierge.PHONE), railwalk.seated('whatsapp:chat1'):
        ra.send(w.s, 'whatsapp', 'chat1', ra.turn_text({'say': '', 'item': concierge.restore_current(w.s), 'chips': [{'verb': 'answer_agent', 'label': 'Answer it'}]}, store=w.s), None)
    return SENT[-1]
def answer_it(w, seen, words):
    with out_there(): ra.respond(w.s, 'whatsapp', 'chat1', number(w, 'Answer it'), None)
    assert 'What should I tell' in SENT[-1], SENT[-1]
    reply(w, words)
DOORS = [(page, box), (page, box_file), (page, ask_card), (page, op), (page, op_file), (phone, phone_number), (phone, phone_typed), (phone, tool_call), (tapped, answer_it)]
PICKED = [d for d in DOORS if d[1] not in (box_file, op_file, answer_it)]          # ...a pick carries no file, and is given by its number
WORDED = [d for d in DOORS if d[1] is not phone_number]
def doors(ds): return pytest.mark.parametrize('show,say', ds, ids=lambda f: f.__name__)
def cases():
    return [pytest.param(show, say, PICKS, id=f'{say.__name__}-pick') for show, say in PICKED] + [pytest.param(show, say, None, id=f'{say.__name__}-words') for show, say in WORDED]
every = pytest.mark.parametrize('show,say,choices', cases())
def tried(f, *a):
    try: f(*a)
    except Exception: pass


@every
def test_the_first_press_reaches_the_agent_once_and_its_question_is_over(w, show, say, choices):
    asks(w, choices); seen = show(w); say(w, seen, 'Pro')
    assert len(w.p.typed) == 1 and not waits(w) and went(w) and ('plans' in w.p.typed[0]) == say.__name__.endswith('_file'), 'his file goes with it'


@every
def test_an_answer_to_the_question_he_saw_never_goes_to_the_one_asked_since(w, show, say, choices):
    old = asks(w, choices); seen = show(w); now = replaced(w, choices)
    with pytest.raises(Exception): say(w, seen, 'Pro')
    assert old != now and not w.p.typed and waits(w) == [now]


@every
@pytest.mark.parametrize('goes', [False, RuntimeError('the terminal is gone')], ids=['lost', 'raised'])
def test_a_delivery_that_fails_leaves_the_question_and_keeps_his_words(w, show, say, choices, goes):
    t = asks(w, choices); w.p.goes = goes; tried(say, w, show(w), 'Pro')
    assert waits(w) == [t] and 'Pro' in said(w) and 'could not be delivered' in said(w) and not went(w)
    w.p.goes = True; say(w, show(w), 'Pro'); assert not waits(w) and went(w)


@every
def test_an_answer_no_word_comes_back_of_is_given_once_and_leaves_nothing_waiting(w, show, say, choices):
    "The app gone in the middle of the typing: nothing gives it again, and nothing is left half said."
    from taskuary import waitroom
    asks(w, choices); w.p.goes = None; say(w, show(w), 'Pro'); term.SESSIONS.clear(); server.resume_asking(); waitroom.tick(w.s)
    assert len(w.p.typed) == 1 and not waits(w) and not w.s.waiting_notes(w.tid) and not [e for e in w.s.worker_events(w.tid) if e['State']]


def lines(w): return [x for x in w.c.get(f'/api/tasks/{w.tid}/conversation').json()['items'] if x['kind'] == 'line' and 'yearly' in x['text']]


def test_his_answer_typed_to_a_terminal_is_his_line_from_the_press_and_never_twice(w, monkeypatch):
    """The owner's rule: his every line is one right-side bubble. Drawn on its card alone, the card grew by a line and he had no bubble."""
    t = asks(w, None)
    say = lambda **k: w.c.post(f'/api/tasks/{w.tid}/assistant/messages', json={**BODY, 'text': 'Basic, the yearly one', 'target': t, 'attachments': [], 'line_id': 'mine1', **k})
    heard = []; into = term.type_into; monkeypatch.setattr(term, 'type_into', lambda p, text, done=None, **_: (w.p.typed.append(text), heard.append(done)))
    r = say(); assert r.json()['kept'] and [(x['id'], x['text'], x.get('err') or '') for x in lines(w)] == [('mine1', 'Basic, the yearly one', '')]
    assert not general.waiting_lines(w.s, w.tid) and w.p.typed == ['Basic, the yearly one'], 'nothing hands it over again'
    # ...it did not get there: said under it, with its way on; sent again it is the same line
    heard[0](False); x, = lines(w); assert 'Not delivered' in x['err'] and not x['over'] and x['target'] == t and waits(w) == [t]
    turns = lambda: [x['state'] for x in w.c.get(f'/api/tasks/{w.tid}/conversation').json()['items'] if x['kind'] == 'turn']
    assert not general.working(w.s, w.tid) and not {'starting', 'working'} & set(turns()), 'nothing is on its way for an answer that did not get there'
    monkeypatch.setattr(term, 'type_into', into); assert say().status_code == 200
    x, = lines(w); assert not x['err'] and not waits(w) and len(w.p.typed) == 2


def test_a_pick_takes_no_file_and_says_so_before_anything_is_typed(w):
    t = asks(w)
    with pytest.raises(AssertionError, match='takes no files'): box_file(w, page(w), 'Pro')
    assert not w.p.typed and waits(w) == [t]


def test_a_long_answer_is_kept_whole_with_the_name_of_its_file(w):
    t = asks(w, None); long = 'the first line ' + 'x' * 5000 + ' and the last word'; w.p.goes = False
    tried(box_file, w, page(w), long)
    assert waits(w) == [t] and long in said(w) and 'plans' in said(w)
    row = next(e for e in w.s.worker_events(w.tid) if e['Text'] and 'the last word' in e['Text']); assert long in row['Text'] and 'plans' in row['Text']


def test_words_that_name_no_question_are_refused_where_an_answer_is_meant_and_are_a_line_where_one_is_typed(w):
    t = asks(w); assert ws.answer(w.s, w.tid, 'q1', 'Pro')['state'] == 'unnamed' and general.to_agent(w.s, w.tid, 'Pro', 'owner', frm='owner', request='open')['state'] == 'unnamed'
    assert not w.p.typed and waits(w) == [t]
    assert w.c.post(f'/api/tasks/{w.tid}/assistant/messages', json={'text': 'Pro'}).status_code == 200
    until = time.time() + 5
    while not w.p.typed and time.time() < until: time.sleep(.02)          # ...a line's turn begins behind its answer
    assert w.p.typed and not waits(w)


def group(w, choices=None):
    for i, q in enumerate(('Which plan?', 'Which card pays?'), 1): ws.record(w.s, w.tid, 'run1', 'input_needed', request_id=ws.question_id('0123456789', i), text=q, choices=choices, source='hook')
    return waits(w)


def test_a_group_that_does_not_arrive_keeps_each_answer_he_gave(w):
    t = group(w); w.p.cli = 'codex'; w.p.argv = ['codex']; w.p.goes = False
    with mock.patch.object(term, 'queue_codex', return_value=False): tried(box, w, page(w), '1. Pro\n2. Visa')
    assert waits(w) == t and '"Which plan?": Pro' in said(w) and '"Which card pays?": Visa' in said(w)


def test_a_queue_that_never_said_whether_it_took_it_is_not_typed_again(w):
    import subprocess
    t = group(w); w.p.cli = 'codex'; w.p.argv = ['codex']; w.p.ext_id = 'abc'
    with mock.patch('taskuary.agents._resolve_cmd', return_value=['codex']), mock.patch('taskuary.spawn.run', side_effect=subprocess.TimeoutExpired('codex', 1)): tried(box, w, page(w), '1. Pro\n2. Visa')
    assert not w.p.typed and waits(w) == t and 'Codex did not say whether it took it' in said(w) and 'Visa' in said(w)


def test_a_terminal_asked_two_things_gets_the_second_answer_only_once_the_first_is_there(w, monkeypatch):
    t, heard = group(w), []
    monkeypatch.setattr(term, 'type_into', lambda p, text, done=None, **_: (w.p.typed.append(text), heard.append(done)))
    box(w, page(w), '1. Pro\n2. Visa'); assert w.p.typed == ['Pro']
    heard[0](True); assert w.p.typed == ['Pro', 'Visa']
    heard[1](False); assert waits(w) == [t[1]] and 'Visa' in said(w)


def test_a_first_answer_that_does_not_arrive_stops_the_ones_behind_it(w):
    t = group(w); w.p.goes = False; tried(box, w, page(w), '1. Pro\n2. Visa')
    assert w.p.typed == ['Pro'] and waits(w) == t and 'Not given either' in said(w) and 'Visa' in said(w)


# ── the chat's road: his answer is his kept line, and the line's own handover is its receipt ──────────────────────
@pytest.fixture
def chat(w, monkeypatch):
    "A chat's agent at rest, its question asked in words: his answer starts its next turn."
    w.s.update_task(w.tid, {'Status': 'dropped'}, 'owner'); w.tid = w.s.create_task({'Title': 'Plan the offsite', 'Kind': 'general', 'Status': 'in_progress', 'OriginBase': 'owner'}, 'owner'); w.p.sid = 'gone'; term.SESSIONS.clear()
    w.s.save_session(w.tid, 'cli:claude', None, 'conv1', 'k'); ws.record(w.s, w.tid, 'run1', 'input_needed', request_id='q1', text=ASK, source='api'); return w
CHAT = [(page, box), (page, box_file), (page, ask_card), (page, op), (phone, phone_typed), (phone, tool_call), (tapped, answer_it)]
@doors(CHAT)
def test_his_answer_is_on_its_way_until_a_turn_takes_it_and_there_once_it_has(chat, show, say):
    began = []
    with mock.patch.object(general, 'say_line', side_effect=lambda s, tid, *a, **k: began.append(k['waiting'])):
        t = waits(chat)[0]; say(chat, show(chat), 'Pro'); until = time.time() + 5
        while not began and time.time() < until: time.sleep(.02)
    row = next(e for e in chat.s.worker_events(chat.tid) if 'Pro' in (e['Text'] or '')); assert row['State'] and not waits(chat), 'kept: its question is not asked again, nor said answered'
    if show is not page: assert 'Told' not in SENT[-1]
    general.take_kept(chat.s, chat.tid, set(began)); assert not next(e for e in chat.s.worker_events(chat.tid) if e['Id'] == row['Id'])['State']
    assert not ws.stands(chat.s, chat.tid, t)
@doors(CHAT)
def test_a_turn_that_could_not_start_under_his_answer_gives_the_question_back(chat, show, say):
    "No AI is connected - his real session, which takes his line and only then finds it has none to run on."
    from taskuary import events
    chat.s.add_comment(chat.tid, 'assistant', general.ASSISTANT_TYPE, 'I compared the plans.')
    t = waits(chat)[0]; seen = show(chat); chat.s.save_session(chat.tid, 'cli:claude', None, 'conv1', 'k')
    with mock.patch.object(general.llm_mod, 'build_llm', return_value=None):
        tried(say, chat, seen, 'Pro'); until = time.time() + 8
        while not chat.s.last_worker_event(chat.tid, kinds=('failed',)) and time.time() < until: time.sleep(.02)
    assert page(chat) == t, 'his to answer again, on his screen'
    got = chat.c.get(f'/api/tasks/{chat.tid}/conversation').json(); assert [q['open'] for a in got['asked'].values() for q in a] == [True], 'and on its card'
    assert not [e for e in events.pending(chat.s, chat.tid) if e['kind'] == 'said'], 'his failed words are not told beside the answer he gives next'
def test_a_line_he_takes_back_gives_its_question_back(w, monkeypatch):
    "A coding agent at rest with no room to start it: his answer waits by the box, and the trash can there is his."
    from taskuary import waitroom
    term.SESSIONS.clear(); monkeypatch.setattr(waitroom, 'deliver', lambda *a, **k: {'delivered': 0, 'state': 'full'}); t = asks(w, None)
    general.to_agent(w.s, w.tid, 'Pro', 'owner', frm='owner', target=t, line_id='l-back', wait=True)
    assert not waits(w); assert general.drop_line(w.s, w.tid, 'l-back')['ok'] and waits(w) == [t]


# ── a line under a question whose agent is gone ──────────────────────────────────────
def plain(w, words):
    "The page's box: its body names a question only where the page shows one."
    seen = page(w); r = w.c.post(f'/api/tasks/{w.tid}/assistant/messages', json={**{k: v for k, v in BODY.items() if k != 'target'}, 'text': words, 'attachments': [], 'line_id': f'l{time.monotonic_ns()}',
                                                                                  **({'target': seen} if seen else {})}); assert r.status_code == 200, r.json()
def tell_op(w, words): server._run_operation({'kind': 'agent.tell', 'target': w.tid, 'params': {'text': words}}, None)
@pytest.mark.parametrize('how', ['stopped', 'restarted'])
@pytest.mark.parametrize('say', [plain, tell_op], ids=lambda f: f.__name__)
def test_a_question_whose_agent_is_gone_holds_no_line_of_his(w, say, how, monkeypatch, tmp_path):
    """Codex's sixth review: a coding agent ended on its question, the box named none, and his line - every line after it - waited behind that question
    for good with nothing saying why. On the page's own body, over a store closed and opened again as a restart does."""
    from taskuary import turnend
    from taskuary.store import SQLiteStore
    s = SQLiteStore(tmp_path / 'r.db'); s.set_setting('calendar_enabled', '0', 't'); monkeypatch.setattr(server, 'store', s)
    w.s, w.tid = s, s.create_task({'Title': 'Renew the plan', 'Kind': 'coding', 'Status': 'in_progress', 'OriginBase': 'owner'}, 'owner'); w.p.task_id, w.p.store = w.tid, s
    ws.record(s, w.tid, 'run1', 'input_needed', request_id=ws.question_id('0123456789', 1), text=ASK, source='hook'); assert waits(w)
    if how == 'stopped': ws.record(s, w.tid, 'run1', 'stopped')
    term.SESSIONS.clear()
    if how == 'restarted':
        s = w.s = SQLiteStore(tmp_path / 'r.db'); monkeypatch.setattr(server, 'store', s); term.recover_after_restart(s); turnend.unowned(s)
    told = []
    def start(st, tid, *a, instruction='', **k): told.append(instruction); w.p.sid, w.p.store = 'run2', st; term.SESSIONS['run2'] = w.p; return {'sid': 'run2'}
    monkeypatch.setattr(term, 'start_on_task', start)
    say(w, 'Basic, and tell Gail'); until = time.time() + 6
    while not told and time.time() < until: time.sleep(.02)
    assert len(told) == 1 and 'Basic, and tell Gail' in told[0], 'his line opens the agent again'
    while (general.waiting_lines(w.s, w.tid) or w.s.waiting_notes(w.tid)) and time.time() < until: time.sleep(.02)
    assert not general.waiting_lines(w.s, w.tid) and not w.s.waiting_notes(w.tid), 'and nothing of his is left waiting'


# ── a line or a note typed at a terminal: given once, whatever becomes of the typing ──────────────────────────────────
@pytest.fixture
def typing(w, monkeypatch):
    "What is typed at the terminal, its outcome not said until the test says it."
    heard = []; monkeypatch.setattr(term, 'type_into', lambda p, text, done=None, **_: (w.p.typed.append(text), heard.append(done))); return heard
def note(w, words='Use the staging copy.'): return w.c.post(f'/api/tasks/{w.tid}/waitroom', json={'text': words}).json()
def settled(w):
    "Nothing gives his words again, and nothing of his is left between waiting and given."
    from taskuary import waitroom
    n = len(w.p.typed); waitroom.deliver(w.s, w.tid); waitroom.tick(w.s)
    return len(w.p.typed) == n and not w.s.waiting_notes(w.tid) and not general.waiting_lines(w.s, w.tid) and not [e for e in w.s.worker_events(w.tid) if e['State']]


@pytest.mark.parametrize('asked', [False, True], ids=['parked', 'asking'])
@pytest.mark.parametrize('ends', ['turn_end', 'disconnected'], ids=['stop', 'closed'])
@pytest.mark.parametrize('goes', [True, False, None], ids=['heard', 'lost', 'never-said'])
def test_a_note_cut_as_it_is_typed_is_given_once(w, typing, asked, ends, goes):
    "Codex's eighth review: his Stop put the note back in the queue while the typing went on to press Enter, and it was given twice."
    if asked: asks(w, None)
    out = note(w); assert out['delivered'] == 1 and len(w.p.typed) == 1
    ws.record(w.s, w.tid, 'run1', ends, text='it ended')
    if goes is not None: typing[0](goes)
    assert settled(w) and len(w.p.typed) == 1
    if goes is False: assert 'Use the staging copy.' in said(w) and ('Not delivered' in said(w) or 'could not be delivered' in said(w)) and bool(waits(w)) == asked


def test_a_note_for_two_questions_whose_second_half_fails_is_not_given_again(w, typing):
    t = group(w); note(w, '1. Pro\n2. Visa'); typing[0](True); assert w.p.typed == ['Pro', 'Visa']
    typing[1](False); assert settled(w) and w.p.typed == ['Pro', 'Visa'] and waits(w) == [t[1]] and 'Visa' in said(w)


def test_a_line_that_never_went_in_says_so_and_goes_again_only_at_his_press(w, typing):
    send = lambda: w.c.post(f'/api/tasks/{w.tid}/assistant/messages', json={**{k: v for k, v in BODY.items() if k != 'target'}, 'text': 'Use the yearly copy.', 'attachments': [], 'line_id': 'mine2'})
    def typed(n):
        until = time.time() + 6
        while len(typing) < n and time.time() < until: time.sleep(.02)
        assert len(typing) == n
    send(); typed(1); typing[0](False); x, = lines(w); assert 'Not delivered' in x['err'] and not x.get('over') and settled(w)
    w.s._exec("UPDATE chatlog SET Body=json_set(Body,'$.at','2026-01-01 09:00:00') WHERE TaskId=? AND Key='mine2'", (w.tid,))         # ...he presses a while later
    send(); typed(2); typing[1](True); x, = lines(w); assert not x['err'] and settled(w)


def test_a_note_codex_never_confirmed_is_said_and_never_typed_as_well(w, monkeypatch):
    def unsure(*a): raise TimeoutError('Codex did not say whether it took it')
    monkeypatch.setattr(term, 'queue_codex', unsure); got = note(w)
    assert (got['delivered'], got['state']) == (0, 'failed') and not w.p.typed and settled(w) and 'Use the staging copy.' in said(w)


def test_a_line_codex_never_confirmed_is_not_called_undelivered_nor_offered_again(w, monkeypatch):
    def unsure(*a): raise TimeoutError('Codex did not say whether it took it')
    monkeypatch.setattr(term, 'queue_codex', unsure)
    w.c.post(f'/api/tasks/{w.tid}/assistant/messages', json={**{k: v for k, v in BODY.items() if k != 'target'}, 'text': 'Use the yearly copy.', 'attachments': [], 'line_id': 'mine3'})
    until = time.time() + 6
    while time.time() < until and not lines(w)[0]['err']: time.sleep(.02)
    x, = lines(w); assert x['err'] == 'Could not confirm. Check the terminal.' and x.get('over') and not w.p.typed and settled(w)


# ── the phone ────────────────────────────────────────────────────────────────────────────────────────────────────
def test_a_pick_with_a_file_is_refused_on_the_phone_and_the_card_stands(w):
    t = asks(w); phone(w); n = number(w, 'Pro'); was = len(SENT)
    with out_there(): ra.respond(w.s, 'whatsapp', 'chat1', n, None, images=[a_file(w)])
    assert 'takes no files' in ' '.join(SENT[was:]) and not w.p.typed and waits(w) == t if isinstance(t, list) else waits(w) == [t]
    assert not w.p.typed; reply(w, number(w, 'Pro')); assert len(w.p.typed) == 1 and not waits(w)


def test_a_card_that_never_arrived_leaves_the_one_he_has(w):
    asks(w); phone(w); keys = [f'{k}:whatsapp:chat1' for k in (ra.OFFERED_KEY, ra.ACTS_KEY, ra.SHOWN_KEY)]; was = [w.s.get_setting(k) for k in keys]
    with mock.patch.object(messengers, 'wa_send', side_effect=RuntimeError('offline')), mock.patch.object(ra.time, 'sleep'), concierge.delivering(concierge.PHONE), railwalk.seated('whatsapp:chat1'):
        with pytest.raises(RuntimeError): ra.send(w.s, 'whatsapp', 'chat1', 'Another\n\nReply with one of:\n1 \u00b7 Archive it\n2 \u00b7 Next', None)
    assert [w.s.get_setting(k) for k in keys] == was
    with out_there(): ra.flush_owed(w.s)
    assert json.loads(w.s.get_setting(keys[0]))[:2] == ['Archive it', 'Next']


# ── several answers in one line ──────────────────────────────────────────────────────────────────────────────────
@pytest.mark.parametrize('line,got', [('1. Pro, the yearly one\n2. Visa', ['Pro, the yearly one', 'Visa']), ('1. Pro\nbut only for Erin\n2. Visa, then Amex', ['Pro\nbut only for Erin', 'Visa, then Amex']),
                                      ('1 main, 2 raise the cap', ['main', 'raise the cap']), ('2. Visa, then Amex\n1. Pro', ['Pro', 'Visa, then Amex']), ('2 raise the cap, 1 main', ['main', 'raise the cap'])])
def test_an_answer_keeps_its_commas_and_its_lines(line, got):
    assert list(ws.split_answers(line, [{'request_id': 'a'}, {'request_id': 'b'}]).values()) == got


@pytest.mark.parametrize('cmd', ['/next', '/back', '/menu', '/refresh', '/cancel'])
def test_a_command_after_answer_it_is_still_a_command_and_never_the_agents_answer(w, cmd):
    t = asks(w, None); tapped(w)
    with out_there(): ra.respond(w.s, 'whatsapp', 'chat1', number(w, 'Answer it'), None)
    n = len(SENT)
    with out_there(), mock.patch.object(concierge, '_brain_for', side_effect=AssertionError('a command is no words for the model')): ra.respond(w.s, 'whatsapp', 'chat1', cmd, None)
    assert not w.p.typed and waits(w) == [t] and len(SENT) > n and not w.s.get_setting(f'{ra.ANSWER_KEY}:whatsapp:chat1')


def test_answer_it_waits_for_his_words_only_once_it_reached_his_phone(w):
    asks(w, None); tapped(w); pick = number(w, 'Answer it')
    with mock.patch.object(messengers, 'wa_send', side_effect=RuntimeError('the link is down')), mock.patch.object(ra, 'RETRY_PAUSES', ()): tried(ra.respond, w.s, 'whatsapp', 'chat1', pick, None)
    assert not w.s.get_setting(f'{ra.ANSWER_KEY}:whatsapp:chat1')
    # ...it goes again once the link takes it, and then his next line is the answer
    with out_there(): ra.flush_owed(w.s)
    assert 'What should I tell' in SENT[-1]; reply(w, 'Pro'); assert len(w.p.typed) == 1 and not waits(w)


@pytest.fixture
def held(w, monkeypatch):
    "The message asking for his words, held on its way out: `got` is set as it leaves, and it arrives once `go` is."
    h = SimpleNamespace(got=threading.Event(), go=threading.Event())
    def wa(s, chat, text, *a, **k):
        if 'What should I tell' in text and not h.got.is_set(): h.got.set(); assert h.go.wait(20)
        SENT.append(text); return {'ok': True}
    monkeypatch.setattr(messengers, 'wa_send', wa); monkeypatch.setattr(messengers, 'react', lambda *a, **k: None); return h
def aside(f, *a): t = threading.Thread(target=f, args=a, daemon=True); t.start(); return t


def test_a_line_he_wrote_before_he_was_asked_for_his_words_is_not_the_answer(w, held):
    t = asks(w, None); tapped(w); pick, heard = number(w, 'Answer it'), []
    def brain(system, user, **kw): heard.append(user); return 'Noted.'
    with mock.patch.object(concierge, '_brain_for', return_value=brain):
        one = aside(ra._locked_respond, w.s, 'whatsapp', 'chat1', pick, None); assert held.got.wait(20)
        two = aside(ra._locked_respond, w.s, 'whatsapp', 'chat1', 'What is on my calendar?', None); time.sleep(.3)
        held.go.set(); one.join(30); two.join(30)
    assert not w.p.typed and waits(w) == [t] and heard and not w.s.get_setting(f'{ra.ANSWER_KEY}:whatsapp:chat1')


@pytest.mark.parametrize('cmd', ['/stop', '/next'])
def test_a_message_that_lands_after_he_moved_on_asks_for_no_answer(w, held, cmd):
    t = asks(w, None); tapped(w); pick = number(w, 'Answer it')
    with mock.patch.object(messengers, 'wa_send', side_effect=RuntimeError('the link is down')), mock.patch.object(ra, 'RETRY_PAUSES', ()): tried(ra.respond, w.s, 'whatsapp', 'chat1', pick, None)
    late = aside(ra.flush_owed, w.s); assert held.got.wait(20)
    ra.respond(w.s, 'whatsapp', 'chat1', cmd, None); held.go.set(); late.join(30)
    assert not w.s.get_setting(f'{ra.ANSWER_KEY}:whatsapp:chat1') and not w.p.typed and waits(w) == [t]


def test_words_passed_on_from_metachat_wait_past_a_terminals_question(w):
    general.wait_line(w.s, w.tid, 'add the date', None, 'f1', ''); asks(w, choices=None)
    from taskuary import waitroom
    waitroom.deliver(w.s, w.tid); assert not w.p.typed and waits(w), 'they were typed as its answer'
    ws.record(w.s, w.tid, 'run1', 'answered', request_id='q1', text='Basic'); waitroom.deliver(w.s, w.tid)
    assert any('add the date' in t for t in w.p.typed)
