"""THE AGENT'S OWN LOOP RUNS THE TURN - LOCKED (the owner's ruling, 2026-12-09: "It says things but doesn't do them. It says duplicate things."
Asked whether a turn may end with the task reading 'stopped, did not say it finished', or whether Taskuary should judge or wake an
unfinished turn: "we should never ever have that ... that's bad design. That should never happen." - "yes remove all of it.").

Taskuary ran a turn from outside its agent: an end_turn ritual whose summary said whether the job was met, a model that read whether the
turn finished, and turns it started itself after one that was silent, short or "owing". All of it is gone. Pinned here, through the real
tools and the real filing of a turn's end on every road (no model, no browser):

  1  no tool named end_turn is listed or callable, on any listing - a saved session that calls it is answered there is no such tool
  2  a turn that ends in words with nothing waiting reads done, and nothing starts a turn after it - no prompt, no wake, no model call
  3  a turn that said nothing is filed as it is - no wake for its silence, no question raised in its name
  4  the task's state is a fact: on him exactly when a card or a question waits

The people and the company are invented.

THIS FILE IS THE OWNER'S: no agent edits it, or tests/contract/LOCK, without his written OK (tests/test_contract_lock.py holds its hash).
A test here that fails is a broken product, never a test to adjust.
"""
import json, time
from types import SimpleNamespace
from unittest import mock

import pytest

from taskuary import acpcoding, agenttools, general, hooks, outputs, proposals, selfclose, taskstate, terminal as term, turnend, workerstate as ws
from taskuary.store import MemoryStore

CWD = '/code/ledger'
GONE = ('end_turn',)
RITUAL = ('nothing_left', 'on_you', 'did', 'answer_is_result')


def _task(kind='general'):
    s = MemoryStore()
    tid = s.create_task({'Title': 'Vendor review for Erin', 'Kind': kind, 'Status': 'in_progress'}, 't')
    outputs.folder(tid).mkdir(parents=True, exist_ok=True)
    return s, tid


# ── each road's own end of a turn: an AI card's chat, Claude and Codex over ACP, a CLI in a pane. `started`: every turn Taskuary starts after it ──
def _api(s, tid, said, started):
    with mock.patch.object(general, '_selected', return_value=('api:test', 'Test', 'm')): sess = general.GeneralSession(s, tid)
    sess.send_prompt = lambda *a, **k: started.append(a)
    try: sess._file(said, [], time.time())
    finally: sess.close()
    return sess.sid
def _acp(cli):
    def go(s, tid, said, started):
        a = acpcoding.ACPCoding.__new__(acpcoding.ACPCoding)
        a.__dict__.update(store=s, task_id=tid, sid=f'acp-{cli}', cli=cli, argv=[cli], mode='full', agent='coding', alive=True, busy=True, seeding=False,
                          last=0., bg={}, witness=SimpleNamespace(source='acp', note=lambda n: None), prompt=lambda *x, **k: started.append(x))
        with mock.patch.dict(term.SESSIONS, {a.sid: a}), mock.patch('taskuary.waitroom.later'), mock.patch('taskuary.handraise.moved'): a._idle(said)
        return a.sid
    return go
def _pane(s, tid, said, started):
    t = SimpleNamespace(sid='pane1', alive=True, task_id=tid, cwd=CWD, agent='coding', label='coding', argv=['claude'], cli='claude', mode='full',
                        last=1., ext_id='c-sess', started='2026-12-09 09:00:00', typed=[], files=lambda: [], tail=lambda n=3: [], idle=lambda: 0.,
                        witness=SimpleNamespace(note=lambda n: None), store=s, bg={}, write=lambda x: started.append(x))
    with mock.patch.dict(term.SESSIONS, {t.sid: t}):
        assert hooks.receive({'hook_event_name': 'Stop', 'session_id': 'c-sess', 'cwd': CWD, 'last_assistant_message': said}, cli='claude')['bound']
    return t.sid
ROADS = {'api': _api, 'claude-acp': _acp('claude'), 'codex-acp': _acp('codex'), 'pane': _pane}


def _ends(road, s, tid, said) -> dict:
    "One turn of task `tid` ends on `road` with `said` -> {end, started: the turns Taskuary began after it, sid}; a model call fails the test."
    started, got, real = [], {}, turnend.file
    def spy(*a, **k): got.update(real(*a, **k)); return got
    with mock.patch.object(turnend, 'file', spy), mock.patch.object(general, 'is_dock', return_value=False), \
         mock.patch.object(general, 'to_agent', lambda *a, **k: started.append(a)), mock.patch.object(general, 'follow_up', lambda *a, **k: started.append(a)), \
         mock.patch('taskuary.llm.build_llm', side_effect=AssertionError('no model reads how a turn ended')):
        sid = ROADS[road](s, tid, said, started)
        time.sleep(.2)                                      # ...a wake ran on a thread of its own, a beat after the end
    return {'end': got.get('end'), 'started': started, 'sid': sid, 'reply': got.get('reply')}


# ── 1. NO end_turn ────────────────────────────────────────────────────────────────────────────────────────────────────────────────────
def test_no_tool_named_end_turn_is_listed_on_any_listing_nor_a_field_of_its_ritual_on_any_tool():
    s, tid = _task()
    assert not [n for n in GONE if n in agenttools.TOOLS], 'end_turn is no tool'
    owner, stranger = agenttools.listing((), tid, s), agenttools.listing([n for n in agenttools.TOOLS if n not in agenttools.STRANGER_TOOLS], tid, s)
    everything = agenttools.listing(('find_tools',), tid, s)                # ...a session with nothing to find with is listed all it has
    for listed in (owner, stranger, everything):
        assert not [t['name'] for t in listed if t['name'] in GONE], [t['name'] for t in listed]
    assert not {t['name']: f for t in everything if (f := sorted(set(t['inputSchema'].get('properties') or {}) & set(RITUAL)))}
    assert not [n for n in GONE if n in (*agenttools.CORE, *agenttools.STRANGER_TOOLS, *agenttools.ON_CARDS)]
    assert 'end_turn' not in selfclose.ONE_SENTENCE, 'no agent is told to end its turn with a tool'


def test_end_turn_called_all_the_same_is_answered_there_is_no_such_tool_and_files_nothing():
    s, tid = _task()
    before = len(s.list_comments(tid, internal=True))
    out = agenttools.rpc({'jsonrpc': '2.0', 'id': 1, 'method': 'tools/call', 'params': {'name': 'end_turn', 'arguments': {'did': 'Told Erin.', 'nothing_left': True}}},
                         lambda n, a: agenttools.call(s, tid, n, a, {}), tid=tid, store=s)['result']
    assert out['isError'] and 'no tool named' in out['content'][0]['text'], out
    with pytest.raises((KeyError, ValueError)): agenttools.call(s, tid, 'end_turn', {'did': 'Told Erin.', 'nothing_left': True}, {})
    assert len(s.list_comments(tid, internal=True)) == before and (s.get_task(tid) or {}).get('Status') == 'in_progress', 'nothing filed, nothing closed'


# ── 2. ITS LAST WORDS ARE ITS ANSWER; NOTHING STARTS A TURN AFTER IT ────────────────────────────────────────────────────────────────────────────
@pytest.mark.parametrize('said', ['The launch moved to Friday.', 'The totals check is still running; I am waiting for it to finish.',
                                  'I could not find the form - only Erin has it.'], ids=['an answer', 'says it still waits', 'says it could not'])
@pytest.mark.parametrize('road', list(ROADS))
def test_a_turn_that_ends_in_words_with_nothing_waiting_reads_done_and_nothing_starts_after_it(road, said):
    s, tid = _task('general' if road == 'api' else 'coding')
    got = _ends(road, s, tid, said)
    assert got['end'] == 'done' and got['started'] == [], got
    assert [e.get('Text') for e in ws.events(s, tid, got['sid']) if e['Kind'] == 'turn_end'] == [said], 'its last words, as it said them'
    answers = [c['Body'] for c in s.list_comments(tid, internal=True) if c.get('ActorType') == general.ASSISTANT_TYPE]
    assert answers == ([said] if road == 'api' else []), 'a chat files its words as the task\'s answer, once'
    assert not s._rows('SELECT 1 FROM review WHERE TaskId=?', (tid,)), 'no card is raised in its name'
    assert taskstate.standing(s, tid)['waits_on'] != 'you', 'nothing waits on him'


# ── 3. A SILENT TURN IS A TURN THAT ENDED ─────────────────────────────────────────────────────────────────────────────────────────────────
@pytest.mark.parametrize('road', list(ROADS))
def test_a_turn_that_said_nothing_is_filed_as_it_is(road):
    s, tid = _task('general' if road == 'api' else 'coding')
    s.add_comment(tid, 'owner', general.USER_TYPE, 'What day did the launch move to?')
    got = _ends(road, s, tid, '')
    assert got['end'] == 'done' and got['started'] == [] and got['reply'] == '', got
    assert not s._rows('SELECT 1 FROM review WHERE TaskId=?', (tid,)), 'no question is asked in its name'
    assert not [e for e in ws.events(s, tid, got['sid']) if e['Kind'] == 'input_needed']


# ── 4. THE STATE IS A FACT ────────────────────────────────────────────────────────────────────────────────────────────────────────────────
def _letter(s, tid): return s.add_review({'TaskId': tid, 'Kind': 'draft', 'Status': 'pending', 'Origin': 'agent', 'Reason': 'a reply', 'DraftText': 'Hi Erin - Friday works.'})
def _question(s, tid): return proposals.queue(s, tid, proposals.asks_card('', [{'question': 'Which day suits Erin?'}])[0], 'agent')


@pytest.mark.parametrize('waits', [_letter, _question], ids=['a card', 'a question'])
@pytest.mark.parametrize('road', list(ROADS))
def test_the_task_is_on_him_exactly_when_a_card_or_a_question_waits(road, waits):
    s, tid = _task('general' if road == 'api' else 'coding')
    assert taskstate.standing(s, tid)['waits_on'] != 'you'
    waits(s, tid)
    got = _ends(road, s, tid, 'It waits for you.')
    assert got['end'] == 'needs_him' and got['started'] == [], got
    assert taskstate.standing(s, tid)['waits_on'] == 'you'
    for r in s._rows("SELECT ReviewId FROM review WHERE TaskId=? AND Status='pending'", (tid,)): s.decide_review(r['ReviewId'], 'rejected', None, 'owner')
    assert taskstate.standing(s, tid)['waits_on'] != 'you', 'settled: nothing waits on him, whatever the turn said of its job'
    assert _ends(road, s, tid, 'Noted - nothing goes to Erin.')['end'] == 'done'
