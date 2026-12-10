"""ONE TURN END, EVERY ROAD (the owner, 2026-12-02: "let's fix the core duplicates"): a turn's end is filed by turnend.file whichever road ran
it - a chat on an AI card (general._file), Claude and Codex over ACP (acpcoding._idle -> the Stop it says), a CLI in a pane (its Stop hook).
Each shape below goes through each road's own adapter and must leave the same record and the same end: who moves next. THE AGENT'S OWN LOOP
RAN THE TURN (the owner, 2026-12-09): it ended when its model stopped, and no road reads whether its job is met or starts a turn after it.
People invented."""
import json, time
from types import SimpleNamespace
from unittest import mock

import pytest

from taskuary import acpcoding, agenttools, chatlog, general, hooks, outputs, proposals, terminal as term, turnend, workerstate as ws
from taskuary.store import MemoryStore
from taskuary.testing import Factory

CWD = r'C:\code\ledger'
PNG = b'\x89PNG\r\n\x1a\n' + b'\0' * 64


def _api(s, tid, said, woken):
    with mock.patch.object(general, '_selected', return_value=('api:test', 'Test', 'm')): sess = general.GeneralSession(s, tid)
    sess.send_prompt = lambda *a, **k: woken.append(a)          # ...a turn Taskuary would start after this one
    try: sess._file(said, [], time.time())
    finally: sess.close()
    return sess.sid


def _acp(cli):
    def go(s, tid, said, woken):
        a = acpcoding.ACPCoding.__new__(acpcoding.ACPCoding)
        a.__dict__.update(store=s, task_id=tid, sid=f'acp-{cli}', cli=cli, argv=[cli], mode='full', agent='coding', alive=True, busy=True, seeding=False,
                          last=0., bg={}, witness=SimpleNamespace(source='acp', note=lambda n: None), prompt=lambda *a, **k: woken.append(a))
        with mock.patch.dict(term.SESSIONS, {a.sid: a}), mock.patch('taskuary.waitroom.later'), mock.patch('taskuary.handraise.moved'): a._idle(said)
        return a.sid
    return go


def _pane(s, tid, said, woken):
    "A CLI in a pane: its Stop hook."
    t = SimpleNamespace(sid='pane1', alive=True, task_id=tid, cwd=CWD, agent='coding', label='coding', argv=['claude'], cli='claude', mode='full',
                        last=1., ext_id='c-sess', started='2026-12-02 09:00:00', typed=[], files=lambda: [], tail=lambda n=3: [], idle=lambda: 0.,
                        witness=SimpleNamespace(note=lambda n: None), store=s, bg={})
    with mock.patch.dict(term.SESSIONS, {t.sid: t}):
        assert hooks.receive({'hook_event_name': 'Stop', 'session_id': 'c-sess', 'cwd': CWD, 'last_assistant_message': said}, cli='claude')['bound']
    return t.sid


ROADS = {'api': _api, 'claude-acp': _acp('claude'), 'codex-acp': _acp('codex'), 'pane': _pane}


def _question(s, tid, fx): proposals.queue(s, tid, proposals.asks_card('', [{'question': 'Which day suits Erin?'}])[0], 'agent')
def _card(s, tid, fx): fx.review(tid, status='pending', kind='draft', draft='Hi Erin - Friday works.')
def _shown(s, tid, fx):
    (outputs.folder(tid) / 'spend.png').write_bytes(PNG)
    chatlog.shown(s, tid, agenttools.show_files(s, tid, [str(outputs.folder(tid) / 'spend.png')]))
def _held(s, tid, fx): fx.review(tid, status='held', kind='action', draft=json.dumps({'action': 'run_tool', 'sid': 'x'}))
def _nothing(s, tid, fx): pass


# (shape, what happened in the turn, its last words, the end every road reads)
SHAPES = [
    ('question', _question, 'I need one thing from you.', 'needs_him'),
    ('card raised', _card, 'The reply to Erin is ready for your Send.', 'needs_him'),
    ('files shown', _shown, 'The spend chart is above.', 'done'),
    ('silent turn', _nothing, '', 'done'),
    ('tool error', _nothing, 'The export failed: the folder is read-only, so nothing was written.', 'done'),
    ('held step, then his line', _held, 'The deploy waits for your Approve.', 'needs_him'),
]


def _run(road, shape):
    _name, before, said, _end = shape
    s = MemoryStore(); fx = Factory(s); tid = fx.task(title='Vendor review for Erin', kind='general', status='in_progress')
    outputs.folder(tid).mkdir(parents=True, exist_ok=True)
    before(s, tid, fx)
    woken, got = [], {}
    real = turnend.file
    def spy(*a, **k): got.update(real(*a, **k)); return got
    with mock.patch.object(turnend, 'file', spy), mock.patch.object(general, 'is_dock', return_value=False), \
         mock.patch.object(general, 'to_agent', lambda *a, **k: woken.append(a)), mock.patch('taskuary.llm.build_llm', side_effect=AssertionError('no model reads how a turn ended')):
        sid = ROADS[road](s, tid, said, woken)
    evs = [(e['Kind'], e.get('Text') or '') for e in ws.events(s, tid, sid) if e['Kind'] in ('turn_end', 'input_needed')]
    return {'end': got.get('end'), 'events': evs, 'cards': len(got.get('cards') or []), 'woken': len(woken), 'filed': got.get('filed')}


@pytest.mark.parametrize('shape', SHAPES, ids=[x[0] for x in SHAPES])
def test_every_road_files_a_turns_end_the_same(shape):
    "Its end is a fact - needs him where a question, a card or a held step waits, else done - and NOTHING starts a turn after it: a silent one too."
    runs = {r: _run(r, shape) for r in ROADS}
    assert {r: x['end'] for r, x in runs.items()} == {r: shape[3] for r in ROADS}, runs
    same = lambda x: {k: v for k, v in x.items() if k != 'filed'}
    assert all(same(x) == same(runs['api']) for x in runs.values()), runs
    assert all((x['filed'] is not None) == (r == 'api') for r, x in runs.items()), 'only a chat files its words as its answer'
    assert not any(x['woken'] for x in runs.values()), f'a turn Taskuary started by itself: {runs}'


# ITS WORDS ARE ITS ANSWER, AND NOTHING ELSE (design-gaps 5): a turn's end was parsed for marks - a question, a reply, an email - and each became
# an ask or a card nobody raised by a call; a browser left on a password page raised a sign-in nobody asked for. ask_owner, hand_over and a
# card's own call are the only ask roads: a turn that ends on such words, on such a page, raises nothing and reads done.
MARKS = ('Shall I send it?\n[[TASKUARY-ASK]] Send it to Erin? | Yes | No\n\n[[TASKUARY-REPLY]]Hi Erin - Friday works.[[/TASKUARY-REPLY]]\n\n'
         '[[TASKUARY-DRAFT slot=new to="erin@northwind.example" subject="Friday"]]Hi Erin - Friday works.[[/TASKUARY-DRAFT]]')
@pytest.mark.parametrize('road', list(ROADS))
def test_a_turn_ending_on_marker_text_or_a_password_page_raises_nothing_and_reads_done(road):
    s = MemoryStore(); fx = Factory(s); tid = fx.task(title='Vendor review for Erin', kind='general', status='in_progress')
    outputs.folder(tid).mkdir(parents=True, exist_ok=True)
    woken, got, real = [], {}, turnend.file
    def spy(*a, **k): got.update(real(*a, **k)); return got
    with mock.patch.object(turnend, 'file', spy), mock.patch.object(general, 'is_dock', return_value=False), \
         mock.patch.object(general, 'to_agent', lambda *a, **k: woken.append(a)), mock.patch('taskuary.signin.on_signin_page', return_value=True), \
         mock.patch('taskuary.browserview.hand_over', side_effect=AssertionError('a sign-in nobody asked for')), \
         mock.patch('taskuary.llm.build_llm', side_effect=AssertionError('no model reads how a turn ended')):
        sid = ROADS[road](s, tid, MARKS, woken)
    assert got['end'] == 'done' and not got['cards'], got
    assert not [e for e in ws.events(s, tid, sid) if e['Kind'] == 'input_needed'], 'its words were read into a question'
    assert not s.list_reviews('pending'), 'its words were read into a card'
    assert not woken
    assert 'TASKUARY' not in got['reply'] and 'Hi Erin - Friday works.' in got['reply'], got['reply']      # ...its words stay its words, the tags out


@pytest.mark.parametrize('waits', [False, True], ids=['nothing waits', 'a step waits on him'])
@pytest.mark.parametrize('road', list(ROADS))
def test_a_turns_end_never_closes_its_browser(road, waits):
    """The owner, 2026-12-09 ("browser opening and closing random times is weird"; his live log: the agent wrote "I opened the portal, it's
    waiting for you to sign in" and the turn's end closed that browser seconds later): a browser's lifetime is its task's work, never a turn's.
    A turn that ends - done, or over a step handed to him - leaves its browser and the page it is on as they are."""
    from taskuary import browserview
    s = MemoryStore(); tid = Factory(s).task(title='Read the vendor portal for Erin', kind='general', status='in_progress')
    outputs.folder(tid).mkdir(parents=True, exist_ok=True)
    with mock.patch.object(browserview, 'state', return_value={'open': True, 'url': 'https://portal.vendor.example/signin'}), \
         mock.patch.object(browserview, 'left_on_signin', return_value=False), mock.patch.object(browserview, 'close') as close, \
         mock.patch.object(browserview, '_devtools') as chrome, mock.patch.object(general, 'is_dock', return_value=False), \
         mock.patch.object(general.GeneralSession, 'close'):                   # ...the harness's own end of its session is not the turn's
        if waits: browserview.your_turn(s, tid, 'run0', 'Sign in to the vendor portal', watch=None)
        ROADS[road](s, tid, 'I opened the vendor portal - it is waiting for you to sign in.', [])
        time.sleep(.3)                                                   # ...the old close ran on a thread of its own, a beat after the end
    assert not close.call_args_list and not [c for c in chrome.call_args_list if '/json/close/' in str(c)], (road, close.call_args_list, chrome.call_args_list)


def test_a_cut_turn_is_one_record_on_every_road():
    s = MemoryStore(); tid = Factory(s).task(title='Vendor review for Erin')
    for road in ('api', 'acp', 'hook'): turnend.cut(s, tid, f'r-{road}', road, 'stopped')
    assert {(e['Kind'], e['Text']) for r in ('api', 'acp', 'hook') for e in ws.events(s, tid, f'r-{r}')} == {('stopped', 'stopped')}


@pytest.mark.parametrize('road', ['api', 'acp', 'codex-interrupt'])
def test_a_stop_is_one_record_its_session_says_whether_the_run_is_over_and_nobody_is_told_it_as_an_answer(road):
    "A stop is `stopped` on every road (a Codex pane's Interrupt too); while its session lives the run is not over, and no phone or channel hears it."
    s = MemoryStore(); tid = Factory(s).task(title='Vendor review for Erin')
    t = SimpleNamespace(sid='run1', alive=True, task_id=tid, cwd=CWD, agent='coding', label='coding', argv=['codex'], cli='codex', mode='full', last=1.,
                        ext_id='thr-1', started='2026-12-02 09:00:00', typed=[], files=lambda: [], tail=lambda n=3: [], idle=lambda: 0.,
                        witness=SimpleNamespace(note=lambda n: None), store=s, bg={})
    with mock.patch.dict(term.SESSIONS, {'run1': t}, clear=True), mock.patch('taskuary.remote_assistant.turn_ended') as phone, \
         mock.patch('taskuary.agentchannels.on_event') as channel, mock.patch('taskuary.cardqueue.turn_over') as cards:
        if road == 'codex-interrupt': hooks.receive({'hook_event_name': 'Interrupt', 'session_id': 'thr-1', 'cwd': CWD}, cli='codex')
        else: turnend.cut(s, tid, 'run1', road, 'stopped')
        assert [(e['Kind'], e['Text']) for e in ws.events(s, tid, 'run1')] == [('stopped', 'stopped')]
        assert ws.status(s, tid)['live'] and ws.ended(s, tid) is None, 'the session lives on: the run is not over'
        assert cards.call_args.kwargs == {'ended': False}
        t.alive = False
        assert ws.ended(s, tid) == 'stopped' and ws.run_over('stopped', tid), 'its session gone, the stop is how it ended'
    assert not phone.called and not channel.called, 'a stop is never told as the turn\'s answer'


def test_every_closer_of_a_turns_row_stamps_when_it_ended():
    "Task 1536: a turn's row is ended by whichever closer comes first - the next turn, his stop, a failure - and each says when it ended."
    s = MemoryStore(); tid = Factory(s).task(title='Vendor review for Erin')
    chatlog.put(s, tid, 'turn', 't:a', {'started': time.time(), 'ended': None, 'text': ''}, state='working')
    chatlog.step(s, tid, 'run1', 's1', {'k': 'tool', 'name': 'Read'})
    chatlog.failed(s, tid)
    a = chatlog._row(s, tid, 't:a')
    assert a['State'] == 'failed' and json.loads(a['Body'])['ended'], a
    chatlog.put(s, tid, 'turn', 't:b', {'started': time.time(), 'ended': None, 'text': ''}, state='working')
    assert turnend.close_row(s, tid, 't:b', 'stopped') and json.loads(chatlog._row(s, tid, 't:b')['Body'])['ended']
    assert not turnend.close_row(s, tid, 't:b', 'stopped'), 'a row already ended there is not ended again'


def test_his_stop_goes_through_the_one_road_whatever_runs_the_turn():
    s = MemoryStore(); tid = Factory(s).task(title='Vendor review for Erin')
    acp = SimpleNamespace(cancel=lambda: True)
    with mock.patch.object(general, 'session_for', return_value=None), mock.patch.object(term, 'session_for', return_value=acp), \
         mock.patch.object(term, 'is_acp', return_value=True):
        assert turnend.stop(s, tid) and turnend.stop(s, tid), 'a second press on the same turn answers at once'
    with mock.patch.object(general, 'session_for', return_value=None), mock.patch.object(term, 'session_for', return_value=None):
        turnend.STOPPED_AT.clear()
        assert not turnend.stop(s, tid), 'nothing at work: nothing stopped'


@pytest.mark.parametrize('road', ['press', 'mail', 'coding mail'])
def test_an_input_handed_to_the_agent_reads_starting_on_its_turn_row_before_the_agent_starts(road, tmp_path):
    """'A press was handed to the agent' stood in a dict of the process (general.HANDED) beside the turn row: gone with a restart, and read by
    its own lines in the chat, the header and the session. It is a start like his line's (turnend.start): the turn's row reads starting from
    the hand-over, in the store - where a second reader of the same file, as a process come up again is, reads it - before the agent has a word."""
    import threading
    from taskuary import ingest
    from taskuary.store import SQLiteStore
    from tests.waiting import until
    s = SQLiteStore(str(tmp_path / 't.db')); tid = Factory(s).task(title='Room for the vendor day', kind='coding' if road == 'coding mail' else 'general', status='in_progress')
    row = lambda st: [r['State'] for r in st._rows("SELECT State FROM chatlog WHERE TaskId=? AND Kind='turn' ORDER BY Id", (tid,))]
    go, seen = threading.Event(), []
    def agent(*a, **k): seen.append(row(s)); go.wait(10)
    sess = SimpleNamespace(send_prompt=agent, busy=False, alive=True, task_id=tid)
    with mock.patch.object(general, 'session_for', return_value=sess), mock.patch.object(general, 'to_agent', agent), \
         mock.patch.object(ingest, 'PASS_GATHER', 0), mock.patch.object(ingest, '_typing_turn'):
        if road == 'press': general._next_turn(s, tid, sess, '', pressed=True)
        else: ingest._spawn(ingest._replan_pass, s, tid, {'message_id': None, 'from_name': 'Erin Blake'}, 'Erin Blake wrote again about the room')
        assert row(s) == ['starting'] and general.working(s, tid), 'at work on its row from the hand-over'
        assert row(SQLiteStore(str(tmp_path / 't.db'))) == ['starting'], 'kept in the store, not in the process'
        assert until(lambda: seen, 10) and seen == [['starting']], f'starting before the agent has it: {seen}'
        go.set(); assert until(lambda: not turnend.starting(s, tid), 10)
    assert row(s) == ['done'], 'a hand-over no turn took is over, never left starting'
