"""ONE TURN END, EVERY ROAD (the owner, 2026-12-02: "let's fix the core duplicates"): a turn's end is filed by turnend.file whichever road ran
it - a chat on an AI card (general._file), Claude and Codex over ACP (acpcoding._idle -> the Stop it says), a CLI in a pane (its Stop hook).
Each shape below goes through each road's own adapter and must leave the same record and the same end: who moves next. People invented."""
import json, time
from types import SimpleNamespace
from unittest import mock

import pytest

from taskuary import acpcoding, agenttools, chatlog, general, hooks, outputs, proposals, selfclose, terminal as term, turnend, workerstate as ws
from taskuary.store import MemoryStore
from taskuary.testing import Factory

CWD = r'C:\code\ledger'
PNG = b'\x89PNG\r\n\x1a\n' + b'\0' * 64


def _api(s, tid, said, woken):
    with mock.patch.object(general, '_selected', return_value=('api:test', 'Test', 'm')): sess = general.GeneralSession(s, tid)
    sess.owned, sess.wake = True, lambda why, said='', back='': woken.append(said or why) or True
    try:
        with mock.patch.object(hooks, 'judge_ended'): sess._file(said, [], time.time())
    finally: sess.close()
    return sess.sid


def _acp(cli):
    def go(s, tid, said, woken):
        a = acpcoding.ACPCoding.__new__(acpcoding.ACPCoding)
        a.__dict__.update(store=s, task_id=tid, sid=f'acp-{cli}', cli=cli, argv=[cli], mode='full', agent='coding', alive=True, busy=True, seeding=False,
                          last=0., owned=True, woke=False, silent=False, bg={}, witness=SimpleNamespace(source='acp', note=lambda n: None),
                          wake=lambda why, said='': woken.append(said or why) or True)
        with mock.patch.dict(term.SESSIONS, {a.sid: a}), mock.patch('taskuary.waitroom.later'), mock.patch('taskuary.handraise.moved'): a._idle(said)
        return a.sid
    return go


def _pane(s, tid, said, woken):
    "A CLI in a pane: its Stop hook. It has no wake of its own - its turns are typed, never owned by a press (terminal.Term)."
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
    ('silent turn', _nothing, '', 'working'),
    ('tool error', _nothing, 'The export failed: the folder is read-only, so nothing was written.', 'done'),
    ('held step, then his line', _held, 'The deploy waits for your Approve.', 'needs_him'),
]


def _run(road, shape):
    _name, before, said, _end = shape
    s = MemoryStore(); fx = Factory(s); tid = fx.task(title='Vendor review for Erin', kind='general', status='in_progress')
    outputs.folder(tid).mkdir(parents=True, exist_ok=True)
    selfclose._MARKS.clear()
    before(s, tid, fx)
    if said: selfclose.keep_mark(tid, 'summary', selfclose.summary_mark({'about': 'Erin asked which day suits.', 'did': 'Read her calendar.'}))
    woken, got = [], {}
    real = turnend.file
    def spy(*a, **k): got.update(real(*a, **k)); return got
    with mock.patch.object(turnend, 'file', spy), mock.patch.object(general, 'is_dock', return_value=False):
        sid = ROADS[road](s, tid, said, woken)
    evs = [(e['Kind'], e.get('Text') or '') for e in ws.events(s, tid, sid) if e['Kind'] in ('turn_end', 'input_needed')]
    summ = [json.loads(c['Body']).get('did') for c in s.list_comments(tid, internal=True) if c.get('ActorType') == general.SUMMARY_TYPE]
    return {'end': got.get('end'), 'events': evs, 'summary': summ, 'cards': len(got.get('cards') or []), 'woken': len(woken), 'filed': got.get('filed')}


@pytest.mark.parametrize('shape', SHAPES, ids=[x[0] for x in SHAPES])
def test_every_road_files_a_turns_end_the_same(shape):
    runs = {r: _run(r, shape) for r in ROADS}
    # ...a pane's CLI has no wake (its turns are typed, never owned by his press): a silent one there is over, never woken
    want = {r: ('done' if r == 'pane' and shape[3] == 'working' else shape[3]) for r in ROADS}
    assert {r: x['end'] for r, x in runs.items()} == want, runs
    same = lambda x: {k: v for k, v in x.items() if k not in ('filed', 'end', 'woken')}
    assert all(same(x) == same(runs['api']) for x in runs.values()), runs
    assert all(x['summary'] == (['Read her calendar.'] if shape[2] else []) for x in runs.values()), 'end_turn is filed on every road'
    assert all((x['filed'] is not None) == (r == 'api') for r, x in runs.items()), 'only a chat files its words as its answer'
    assert all(x['woken'] == (1 if want[r] == 'working' else 0) for r, x in runs.items()), runs


@pytest.mark.parametrize('waits', [False, True], ids=['nothing waits', 'a step waits on him'])
@pytest.mark.parametrize('road', list(ROADS))
def test_a_turns_end_never_closes_its_browser(road, waits):
    """The owner, 2026-12-09 ("browser opening and closing random times is weird"; his live log: the agent wrote "I opened the portal, it's
    waiting for you to sign in" and the turn's end closed that browser seconds later): a browser's lifetime is its task's work, never a turn's.
    A turn that ends - done, or over a step handed to him - leaves its browser and the page it is on as they are."""
    from taskuary import browserview
    s = MemoryStore(); tid = Factory(s).task(title='Read the vendor portal for Erin', kind='general', status='in_progress')
    outputs.folder(tid).mkdir(parents=True, exist_ok=True); selfclose._MARKS.clear()
    with mock.patch.object(browserview, 'state', return_value={'open': True, 'url': 'https://portal.vendor.example/signin'}), \
         mock.patch.object(browserview, 'left_on_signin', return_value=False), mock.patch.object(browserview, 'close') as close, \
         mock.patch.object(browserview, '_devtools') as chrome, mock.patch.object(general, 'is_dock', return_value=False), mock.patch.object(hooks, 'judge_ended'), \
         mock.patch.object(general.GeneralSession, 'close'):                   # ...the harness's own end of its session is not the turn's
        if waits: browserview.your_turn(s, tid, 'run0', 'Sign in to the vendor portal', watch=None)
        ROADS[road](s, tid, 'I opened the vendor portal - it is waiting for you to sign in.', [])
        time.sleep(.3)                                                   # ...the old close ran on a thread of its own, a beat after the end
    assert not close.call_args_list and not [c for c in chrome.call_args_list if '/json/close/' in str(c)], (road, close.call_args_list, chrome.call_args_list)


@pytest.mark.parametrize('road', list(ROADS))
def test_a_turn_that_ends_over_a_card_he_wrote_past_wakes_its_agent_once_with_it_on_every_road(road):
    """Walk 2, 2026-12-07: his line "why did you say Friday?" set the reply aside; the agent answered him, its end_turn failed with the fact, and
    it stopped - nothing moved. Every road's turn end wakes it once with what it owes, as a press does; the same owed again wakes nobody."""
    s = MemoryStore(); fx = Factory(s); tid = fx.task(title='Vendor review for Erin', kind='general', status='in_progress')
    outputs.folder(tid).mkdir(parents=True, exist_ok=True); selfclose._MARKS.clear()
    rid = fx.review(tid, status='pending', kind='draft', draft='Hi Erin - Friday works.')
    s.add_comment(tid, 'owner', general.USER_TYPE, 'why did you say Friday?')
    proposals.set_aside_drafts(s, tid, before=time.time() + 1)
    told = []
    with mock.patch.object(general, 'to_agent', lambda st, t, said='', actor='owner', heard=None, **k: told.append(t) or 'woke'),          mock.patch.object(general, 'is_dock', return_value=False):
        for said in ('Friday was her own pick. The card closed when you wrote back.', 'The card closed when you wrote back.'):
            ROADS[road](s, tid, said, [])
    assert told == [tid], f'woken once on {road}, with what it owes (rv{rid})'


@pytest.mark.parametrize('road', list(ROADS))
def test_a_turn_that_ends_its_job_unmet_with_nothing_lit_is_never_done_on_every_road(road):
    """The replay of real tasks, 2026-12-09: end_turn said nothing_left false and left its steps on him only as words (a form only the sender
    had) - no card, no question, no check-back - and its turn ended "done": nothing lit and nothing running. Every road's end wakes it once
    with that fact; the same end again wakes nobody, and the task reads waiting on him."""
    s = MemoryStore(); fx = Factory(s); tid = fx.task(title='Vendor form for Erin', kind='general', status='in_progress')
    outputs.folder(tid).mkdir(parents=True, exist_ok=True); selfclose._MARKS.clear()
    told, ends, real = [], [], turnend.file
    def spy(*a, **k): ends.append((r := real(*a, **k))['end']); return r
    with mock.patch.object(general, 'to_agent', lambda st, t, said='', actor='owner', heard=None, **k: told.append(t) or 'woke'), \
         mock.patch.object(turnend, 'file', spy), mock.patch.object(general, 'is_dock', return_value=False):
        for _ in range(2):
            selfclose.keep_mark(tid, 'summary', selfclose.summary_mark({'did': 'Read her mail.', 'nothing_left': False,
                                                                        'on_you': ['the signed form - only Erin has it']}))
            ROADS[road](s, tid, 'The form is still with Erin.', [])
    assert ends[0] == 'working' and told == [tid], (road, ends, told)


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


def _codex_turn(said: str, after: str = '', retry: bool = False):
    """A Codex chat turn as codex-acp sends it: its words (if any), its end_turn call, then (`after`) a second message of its own two seconds
    later -> (the lines the page draws for the turn, the call's answer)."""
    from taskuary import conversation
    s = MemoryStore(); tid = Factory(s).task(title='Vendor review for Erin', kind='general', status='in_progress')
    conversation.hear(s, tid, turn=True)
    if said: chatlog.feed(s, tid, 'cx1', 'acp', {'sessionUpdate': 'agent_message_chunk', 'messageId': 'm1', 'content': {'type': 'text', 'text': said}})
    end = {'did': 'Your reply to Erin went out; the scope waits on her answer.', 'nothing_left': False, **({'retry': True} if retry else {})}
    chatlog.feed(s, tid, 'cx1', 'acp', {'sessionUpdate': 'tool_call', 'toolCallId': 'e1', 'kind': 'execute', 'title': 'mcp.taskuary.end_turn',
                                        'status': 'in_progress', 'rawInput': {'server': 'taskuary', 'tool': 'end_turn', 'arguments': end}})
    told = agenttools.call(s, tid, 'end_turn', end, {})
    chatlog.feed(s, tid, 'cx1', 'acp', {'sessionUpdate': 'tool_call_update', 'toolCallId': 'e1', 'status': 'completed'})
    if after:
        with mock.patch('time.time', lambda t0=time.time(): t0 + 2):
            chatlog.feed(s, tid, 'cx1', 'acp', {'sessionUpdate': 'agent_message_chunk', 'messageId': 'm2', 'content': {'type': 'text', 'text': after}})
    turnend.file(s, tid, 'cx1', 'acp', after or said, answer=True)       # ...acp.prompt hands over what it said after its last call
    # ...its own turn: its job unmet with nothing that moves it, its end wakes its agent once (turnend.owes) - that next turn is not this one
    t = [x for x in chatlog.read(s, tid, 'summary')['items'] if x['kind'] == 'turn'][0]
    _codex_turn.turn = t
    return [x['text'] for x in t['steps'] if x['k'] == 'said'] + ([t['tail']] if t.get('tail') else []), told


SAID, AGAIN = 'I see you sent the reply to Erin. The next step depends on her answer about the scope.', 'Erin has the reply; her answer on the scope is next.'
@pytest.mark.parametrize('said,after,drawn', [
    (SAID, AGAIN, [SAID, AGAIN]),               # ...the live shape on Codex: words, end_turn, its final message - both, in order
    (SAID, '', [SAID]),
    ('', AGAIN, [AGAIN]),                       # ...silent until its end_turn: its last words are its one line
    ('', '', ['Your reply to Erin went out; the scope waits on her answer.'])])     # ...silent: the summary, once
def test_what_the_agent_says_around_its_end_turn_is_drawn_and_its_summary_only_where_it_said_nothing(said, after, drawn):
    """Walk 4 (real Codex, 2026-12-03): on Codex the message after end_turn IS the answer, and the chat hid it - no closing line, even after a
    reload. The chat draws what the agent says, in order, wherever its end_turn came; where it said nothing, its summary, once."""
    lines, told = _codex_turn(said, after)
    assert lines == drawn, lines
    assert told.removeprefix(agenttools.DONE).startswith('Kept.'), told
    # ...and what this turn drew before it, from the transcript (agenttools.on_screen): its words by their first line, or nothing
    assert (said[:40] in told) if said else 'Nothing of this turn is on his screen' in told, told


def test_end_turn_called_before_its_words_with_every_field_it_offers_is_never_refused():
    """The real-AI walk, 2026-12-08: on both roads 4 of 10 runs called end_turn, then wrote their words - a turn's words come after its last call,
    and on the API road they are its end - with `answer_is_result` set, and were refused 2-3 times ("Nothing of this turn is on his screen"); one
    showed a words-only view to get past it. The call its schema invites, every field it lists given, succeeds before the words; and it says
    plainly that nothing closed (an agent told him "I've closed it" over "Kept.")."""
    s = MemoryStore(); tid = Factory(s).task(title='Vendor review for Erin', kind='general', status='in_progress')
    s.add_comment(tid, 'owner', general.USER_TYPE, 'Where does the renewal stand?'); chatlog.logged(s, tid)
    props = agenttools.TOOLS['end_turn'][2]['properties']
    end = {k: True if p.get('type') == 'boolean' else ['Pick a vendor'] if p.get('type') == 'array' and k == 'on_you' else [] if p.get('type') == 'array'
           else 'Erin has the renewal terms.' for k, p in props.items()}
    told = agenttools.call(s, tid, 'end_turn', end, {})
    assert 'Nothing of this turn is on his screen' in told and 'closes nothing' in told, told


def test_a_turn_that_asks_to_be_tried_again_ends_on_its_own_words_never_a_bare_try_again():
    """Walk 4's posting walk: one network refused the post; the agent ended its turn asking for a retry and then said what went and what did not.
    Its words were hidden, and the chat ended on a bare "Try again" under the card. They are its last line now, and Try again stands under them."""
    lines, _ = _codex_turn(SAID, AGAIN, retry=True)
    assert lines[-1] == AGAIN, lines
    assert (_codex_turn.turn.get('summary') or {}).get('retry'), 'its Try again stands under its words'


def test_a_turns_answer_and_its_summary_are_one_step_no_read_sees_one_without_the_other():
    """Windows CI, 2026-12-04: the chat read twice drew a finished turn with no summary, then with it - its answer and its summary were filed
    as two writes, the turn's files kept between them. A read begun the moment the answer lands waits for its summary. People invented."""
    import threading
    s = MemoryStore(); tid = Factory(s).task(title='Vendor review for Erin', kind='general', status='in_progress')
    outputs.folder(tid).mkdir(parents=True, exist_ok=True)
    selfclose._MARKS.clear()
    selfclose.keep_mark(tid, 'summary', selfclose.summary_mark({'about': 'Erin asked which day suits.', 'did': 'Read her calendar.'}))
    seen, readers, real = [], [], chatlog.answered
    def read():
        t = next((json.loads(r['Body'] or '{}') for r in s._rows("SELECT Body FROM chatlog WHERE TaskId=? AND Kind='turn'", (tid,))), {})
        seen.append((bool(t.get('answer')), bool(t.get('summary'))))
    def answered(*a, **k):
        real(*a, **k)
        readers.append(r := threading.Thread(target=read, daemon=True)); r.start(); r.join(.3)     # ...a read on another thread, as the page's
    with mock.patch.object(chatlog, 'answered', answered), mock.patch.object(general, 'is_dock', return_value=False):
        _api(s, tid, 'Friday suits Erin.', [])
    for r in readers: r.join(5)
    assert seen and all(x == (True, True) for x in seen), seen


def test_a_turn_that_ends_owing_goes_straight_on_to_the_wakes_turn_never_a_beat_at_rest():
    """CI (macOS, 2026-12-09): a turn ended over a message owed an answer; the chat at rest was read after its end and before the wake's start -
    the message last, nothing at work, while a wake was owed. The wake is filed with the end: the turn's row goes straight on to the next
    turn's, starting, before anything can read it at rest - forced here with a wake whose start has not run yet."""
    from taskuary import conversation
    s = MemoryStore(); tid = Factory(s).task(title='Room for the vendor day', kind='general', status='in_progress')
    conversation.hear(s, tid, turn=True)
    seen = []
    def to_agent(store, t, *a, **k):
        seen.append([(r['State'], chatlog._ENDING.get((id(s), tid))) for r in s._rows("SELECT State FROM chatlog WHERE TaskId=? AND Kind='turn' ORDER BY Id", (tid,))][-1])
        return 'told'
    with mock.patch.object(agenttools, 'owed', return_value=[{'fact': 'Erin asked whether the Harbour Room is free.'}]), mock.patch.object(general, 'to_agent', to_agent):
        assert turnend.file(s, tid, 'cx1', 'acp', 'Booked the Lakeside Room.', answer=True)['end'] == 'working'
    assert seen == [('starting', 1)], f'the wake begins its turn inside the end it was filed with: {seen}'
    assert [r['State'] for r in s._rows("SELECT State FROM chatlog WHERE TaskId=? AND Kind='turn' ORDER BY Id", (tid,))] == ['done', 'starting']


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


@pytest.mark.parametrize('road', list(ROADS))
def test_a_turn_that_ended_without_its_end_turn_never_reads_as_the_turn_befores(road):
    """The audit, 2026-12-10 (the owner: "It says things but doesn't do them"): a turn ended its job met, he asked for more, and the next turn
    stopped on "I'll now delete..." with no end_turn. Every reader of where the job stands read the turn BEFORE's nothing_left - on the coding
    roads all of them, on a chat the row's recommendation - so the task read "nothing is left to do", Mark done lit, over work nobody did."""
    from taskuary import card, rulebook
    s = MemoryStore(); tid = Factory(s).task(title='Clear the stale exports for Erin', kind='general', status='in_progress')
    outputs.folder(tid).mkdir(parents=True, exist_ok=True); selfclose._MARKS.clear()
    with mock.patch.object(general, 'is_dock', return_value=False):
        selfclose.keep_mark(tid, 'summary', selfclose.summary_mark({'did': 'Listed the stale exports.', 'nothing_left': True}))
        ROADS[road](s, tid, 'The three stale exports are listed.', [])
        assert card.met(s, tid) is True and rulebook.agent_word(s, tid) == 'nothing_left', 'its own end is read'
        for t in ('comment', 'worker_event'): s.cx.execute(f"UPDATE {t} SET CreatedAt='2026-12-01 09:00:00' WHERE TaskId=?", (tid,))
        ROADS[road](s, tid, "I'll now delete the three stale exports, then write to Erin.", [])
    assert card.met(s, tid) is None, 'a turn that did not say where its job stands said nothing of it'
    assert rulebook.agent_word(s, tid) == '', 'and nothing recommends closing on the turn before'


def test_an_end_that_said_its_job_unmet_wakes_its_agent_once_by_the_records_alone():
    """The same audit: end_turn said nothing_left false with nothing in front of him. The turn judge read that end and woke the agent ("still
    waiting on..."), and turnend.owes woke it again with the fact - two prompts for one end, two answers in his chat, and a model asked what
    the records already said. An end that says its job unmet is moved by the records, once (locked rule 3: an unmet job is one wake, never two)."""
    s = MemoryStore(); tid = Factory(s).task(title='Clear the stale exports for Erin', kind='general', status='in_progress')
    outputs.folder(tid).mkdir(parents=True, exist_ok=True); selfclose._MARKS.clear()
    with mock.patch.object(general, '_selected', return_value=('api:test', 'Test', 'm')): sess = general.GeneralSession(s, tid)
    woken, asked, real = [], [], hooks.judge_ended
    sess.owned, sess.wake = True, lambda why, said='', back='': woken.append('judge') or True
    selfclose.keep_mark(tid, 'summary', selfclose.summary_mark({'did': 'Deleted one of three.', 'nothing_left': False}))
    try:
        with mock.patch.object(hooks, 'judge_ended', lambda *a, **k: real(*a, **{**k, 'wait': True, 'brain': object()})), \
             mock.patch('taskuary.llm.ask_json', lambda *a, **k: asked.append(a) or SimpleNamespace(data={'unfinished': True, 'why': 'the other two exports'})), \
             mock.patch.object(general, 'is_dock', return_value=False), mock.patch.object(general, 'to_agent', lambda *a, **k: woken.append('records') or True):
            sess._file('I deleted one. Next I will delete the other two.', [], time.time())
    finally: sess.close()
    assert woken == ['records'] and not asked, (woken, len(asked))
