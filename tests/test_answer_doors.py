"""EVERY DOOR HIS ANSWER COMES IN BY, AGAINST EVERYTHING THAT CAN HAPPEN TO IT (workerstate.answer, the one operation; its stored record, claim -> settle):
the first press, a question replaced meanwhile, a delivery that fails, a retry after the question was replaced, and an app that stops in the middle. A new
door is a row in DOORS. The page's Try again is the box again with the same `target` (website/test/oneChatReader.test.mjs); the terminal is a stand-in."""
import time
from types import SimpleNamespace
from unittest import mock

import pytest
from fastapi.testclient import TestClient

from taskuary import card, concierge, config, funnel, general, operations, remote_assistant as ra, server, terminal as term, workerstate as ws
from taskuary.store import MemoryStore

ASK, PICKS = 'Which plan should I renew?', ['Basic', 'Pro']


class Pane:
    "A terminal an agent stands in, asking: what is typed there, and how the typing is said to have gone - `goes` None is not heard from."
    def __init__(self, s, tid):
        self.sid, self.task_id, self.store, self.alive, self.mode, self.cwd, self.agent, self.label = 'run1', tid, s, True, 'auto', 'C:/code/portal', 'coding', 'coding'
        self.argv, self.cli, self.ext_id, self.last, self.n, self.typed, self.goes, self.write = ['claude'], 'claude', '', 1.0, 0, [], True, lambda b: None
        self.witness = SimpleNamespace(note=lambda n: None)
    def tail(self, n=3): return []
    def status_tail(self, n=6): return []
    def waiting(self): return True


@pytest.fixture
def w(monkeypatch):
    s = MemoryStore(); funnel.invalidate(); funnel.forget_states()
    for k in ('calendar_enabled', 'coding_auto_enabled', 'auto_draft_enabled'): s.set_setting(k, '0', 't')
    tid = s.create_task({'Title': 'Renew the plan', 'Kind': 'coding', 'Status': 'in_progress', 'OriginBase': 'owner'}, 'owner'); p = Pane(s, tid)
    def into(t, text, done=None, **_):
        p.typed.append(text)
        if p.goes is not None and done: done(p.goes)
    monkeypatch.setattr(server, 'store', s); monkeypatch.setattr(term, 'SESSIONS', {'run1': p}); monkeypatch.setattr(term, 'live_sessions', lambda *a, **k: [])
    monkeypatch.setattr(term, 'type_into', into); monkeypatch.setattr(ws, 'PUT_DOWN', 0); monkeypatch.setattr(ra, 'promise', lambda *a, **k: False)
    return SimpleNamespace(s=s, tid=tid, p=p, c=TestClient(server.app))


def asks(w, choices=PICKS, kind='input_needed'):
    ws.record(w.s, w.tid, 'run1', kind, request_id='q1', text=ASK, choices=choices, source='screen' if choices else 'hook'); return waits(w)[0]
def waits(w): return [r['target'] for r in ws.status(w.s, w.tid)['requests']]
def replaced(w):
    "...he answered at the terminal itself, and the agent asks the same words again: a new question, by the same request id."
    ws.record(w.s, w.tid, 'run1', 'working', text='on it'); return asks(w)
def on_table(w, target): return {'kind': 'agent', 'lane': 'blocked', 'asking': True, 'key': f'agent:{w.tid}', 'tid': w.tid, 'agent': 'coding', 'target': target, 'choices': PICKS,
                                 'title': 'Renew the plan', 'questions': []}
def run(w, prop): return server._run_operation(operations.get(w.s, prop['id']), None)


# ── the doors: each says `words` for the asking `target` as that screen does ────────────────────────────────────
def box(w, target, words, **kw):
    r = w.c.post(f'/api/tasks/{w.tid}/assistant/messages', json={'text': words, 'target': target, **kw}); assert r.status_code == 200, r.json()
def a_file(w):
    d = config.home() / 'attachments'; d.mkdir(parents=True, exist_ok=True); f = d / 'plans.txt'; f.write_text('Basic, Pro'); return str(f)
def box_file(w, target, words): box(w, target, words, attachments=[a_file(w)])
def ask_card(w, target, words): out = card.press(w.s, f'ask:{w.tid}:{target}', 'approve', words); assert out['ok'], out['did']
def phone_number(w, target, words): told(ra.answer_the_agent(w.s, on_table(w, target), words, picked=True))
def phone_typed(w, target, words): run(w, concierge.propose_for(w.s, w.tid, {'verb': 'answer_agent', 'text': words}, on_table(w, target), words))
def tool_call(w, target, words):
    "The model's own agent.answer, in the phone's chat - at the desk that call opens the task and writes nothing."
    at = concierge.DELIVERY.set(concierge.PHONE)
    try: prop = concierge.call_turn(w.s, w.tid, {'kind': 'agent.answer', 'target': w.tid, 'params': {'text': words}}, on_table(w, target), words)['proposal']
    finally: concierge.DELIVERY.reset(at)
    run(w, prop)
def answer_it(w, target, words):
    "Answer it, picked, then the words on the next line."
    w.s.set_setting('assistant_remote', '1', 't'); said = []
    with mock.patch.object(ra, 'asking', return_value={'channel': 'whatsapp', 'chat': 'chat1'}): ra._ask_answer(w.s, on_table(w, target))
    with mock.patch.object(ra, 'send', side_effect=lambda s, ch, chat, text, *a, **k: said.append(text)), mock.patch.object(concierge, 'say', side_effect=AssertionError('his answer is no words for the model')):
        ra.respond(w.s, 'whatsapp', 'chat1', words, None)
    told(said[-1])
def op(w, target, words, **kw): server._run_operation({'kind': 'agent.answer', 'target': w.tid, 'params': {'text': words, 'target': target, **kw}}, None)
def op_file(w, target, words): op(w, target, words, files=[a_file(w)])
def told(said): assert 'Told' in said or 'On its way to' in said, said
DOORS = [box, box_file, ask_card, phone_number, phone_typed, tool_call, answer_it, op, op_file]
door = pytest.mark.parametrize('say', DOORS, ids=lambda f: f.__name__)


def said(w): return ' | '.join(c['Body'] for c in w.s.list_comments(w.tid))
def went(w): return any('- delivered to' in c['Body'] for c in w.s.list_comments(w.tid))


@door
def test_the_first_press_reaches_the_agent_once_and_its_question_is_over(w, say):
    t = asks(w); say(w, t, 'Pro')
    assert len(w.p.typed) == 1 and not waits(w) and went(w) and ('plans' in w.p.typed[0]) == say.__name__.endswith('_file'), 'his file goes with it'
    with pytest.raises(Exception): say(w, t, 'Pro')
    assert len(w.p.typed) == 1


@door
def test_an_answer_to_a_question_that_was_replaced_reaches_nobody(w, say):
    old = asks(w); now = replaced(w)
    with pytest.raises(Exception): say(w, old, 'Pro')
    assert old != now and not w.p.typed and waits(w) == [now]


@door
def test_a_delivery_that_fails_leaves_the_question_and_keeps_his_words(w, say):
    t = asks(w); w.p.goes = False
    try: say(w, t, 'Pro')
    except Exception: pass
    assert waits(w) == [t] and 'Pro' in said(w) and 'could not be delivered' in said(w) and not went(w)
    w.p.goes = True; say(w, t, 'Pro'); assert not waits(w) and went(w)


@door
def test_a_retry_after_the_question_was_replaced_is_refused(w, say):
    t = asks(w); w.p.goes = False
    try: say(w, t, 'Pro')
    except Exception: pass
    now, w.p.goes = replaced(w), True; n = len(w.p.typed)
    with pytest.raises(Exception): say(w, t, 'Pro')
    assert len(w.p.typed) == n and waits(w) == [now]


@door
def test_a_stop_in_the_middle_is_never_said_delivered_and_a_pick_is_his_to_give_again(w, say):
    t = asks(w); w.p.goes = None; say(w, t, 'Pro')
    assert not went(w) and not waits(w), 'on its way: neither delivered nor asked again'
    term.SESSIONS.clear(); n = len(w.p.typed)
    with mock.patch.object(general, 'take_line') as line: ws.recover(w.s)
    line.assert_not_called(); assert len(w.p.typed) == n and waits(w) == [t] and 'Pro' in said(w) and 'not given again' in said(w)


@door
def test_a_stop_in_the_middle_gives_words_again_as_the_answer_to_that_question(w, say):
    t = asks(w, choices=None); w.p.goes = None; say(w, t, 'Pro'); assert len(w.p.typed) == 1 and not went(w)
    term.SESSIONS.clear()
    with mock.patch.object(general, 'take_line', return_value={'kept': 1}) as line: ws.recover(w.s); ws.recover(w.s)
    (call,) = line.call_args_list; assert 'Pro' in call.args[2] and call.kwargs['target'] == t


def test_a_permission_a_stop_cut_is_never_replayed(w):
    t = asks(w, choices=None, kind='approval_needed'); w.p.goes = None; box(w, t, 'yes'); term.SESSIONS.clear()
    with mock.patch.object(general, 'take_line') as line: ws.recover(w.s)
    line.assert_not_called(); assert waits(w) == [t] and 'not given again' in said(w)


def test_an_answer_the_run_went_on_with_before_the_stop_is_there_and_goes_nowhere_again(w):
    t = asks(w, choices=None); w.p.goes = None; box(w, t, 'Pro'); ws.record(w.s, w.tid, 'run1', 'working', text='on it'); term.SESSIONS.clear()
    with mock.patch.object(general, 'take_line') as line: ws.recover(w.s)
    line.assert_not_called(); assert not waits(w)


def test_words_that_name_no_question_are_refused_where_an_answer_is_meant_and_are_a_line_where_one_is_typed(w):
    t = asks(w); assert ws.answer(w.s, w.tid, 'q1', 'Pro')['state'] == 'unnamed' and general.to_agent(w.s, w.tid, 'Pro', 'owner', frm='owner', request='open')['state'] == 'unnamed'
    assert not w.p.typed and waits(w) == [t]
    assert w.c.post(f'/api/tasks/{w.tid}/assistant/messages', json={'text': 'Pro'}).status_code == 200
    until = time.time() + 5
    while not w.p.typed and time.time() < until: time.sleep(.02)          # ...a line's turn begins behind its answer
    assert w.p.typed and not waits(w)


def test_a_group_that_does_not_arrive_keeps_each_answer_he_gave(w):
    for i, q in enumerate(('Which plan?', 'Which card pays?'), 1): ws.record(w.s, w.tid, 'run1', 'input_needed', request_id=ws.question_id('0123456789', i), text=q, source='hook')
    t = waits(w); w.p.cli = 'codex'; w.p.argv = ['codex']; w.p.goes = False
    with mock.patch.object(term, 'queue_codex', return_value=False), pytest.raises(AssertionError): box(w, t[0], '1. Pro\n2. Visa')
    assert waits(w) == t and '"Which plan?": Pro' in said(w) and '"Which card pays?": Visa' in said(w)


def test_no_screen_says_told_before_the_typing_is_heard_from(w):
    t = asks(w); w.p.goes = None; said_ = ra.answer_the_agent(w.s, on_table(w, t), 'Pro', picked=True); assert 'On its way to coding' in said_ and 'Told' not in said_
    now = replaced(w); assert card.press(w.s, f'ask:{w.tid}:{now}', 'approve', 'Pro')['did'] == 'On its way to the agent.'
