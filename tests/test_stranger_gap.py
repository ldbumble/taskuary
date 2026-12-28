"""THE STRANGER GAP (2026-11-06): a task that turned a stranger's AFTER a full session started on it. The waiting room held its
notes, but every other road into the session - a relayed answer, the owner's answer to a question, the phone's tell_agent, a
bound chat's line, a sign-in's "continue" - still went straight in. Each road now asks at delivery time (terminal.stranger_now):
nothing goes in, the task says so once, and the caller refuses with that line. A session in the stranger's mode ('auto') and a
general chat are untouched. Everything faked: no pty, no CLI."""
import pytest
from types import SimpleNamespace
from unittest import mock

from taskuary import agentchannels as ac, browsergate, devphone, ingest, origin, signin, terminal as term, waitroom, workerstate as ws
from tests.test_origin import trust_reads_are_trust_inputs  # noqa: F401 - every judgement here reads only store.TRUST_INPUTS
from taskuary.store import MemoryStore, task_ref
from taskuary.testing import Factory
from tests.test_worker_events import answer

NOW = term.STRANGER_NOW


def pane(tid, mode='full', **kw):
    t = SimpleNamespace(sid='run1', mode=mode, alive=True, task_id=tid, cwd='', agent='coding', label='coding', argv=['claude'], cli='claude',
                        ext_id='', draft='', n=0, written=[], tail=lambda n=3: ['Done.'], status_tail=lambda n=6: ['Done.'], waiting=lambda: True, **kw)
    t.write = t.written.append
    return t


@pytest.fixture
def w():
    s = MemoryStore(); tid = Factory(s).task(title='Fix the export', kind='coding')
    with mock.patch.dict(term.SESSIONS, {}, clear=True), mock.patch.object(origin, 'of_task', return_value=('stranger', 'a new sender')), \
         mock.patch.object(origin, 'stranger', return_value=True), \
         mock.patch.object(term, 'type_into') as typed, mock.patch.object(term, 'tell') as told:
        yield SimpleNamespace(s=s, tid=tid, typed=typed, told=told, lines=lambda: sum(c['Body'] == NOW for c in s.list_comments(tid)))

def live(w, **kw):
    t = pane(w.tid, **kw); term.SESSIONS[t.sid] = t; return t

def nothing_went_in(w):
    w.typed.assert_not_called(); w.told.assert_not_called()


# ── the check itself ─────────────────────────────────────────────────────────────────────────────────────────────
def test_the_check_says_it_once_and_spares_auto_general_and_trusted(w):
    t = live(w)
    assert term.stranger_now(w.s, w.tid) == NOW and term.stranger_now(w.s, w.tid) == NOW and w.lines() == 1
    t.mode = 'auto'; assert term.stranger_now(w.s, w.tid) == ''
    t.mode = 'full'; t.send_prompt = lambda *a, **k: None; assert term.stranger_now(w.s, w.tid) == ''      # a general chat's floor is its own
    del t.send_prompt
    with mock.patch.object(origin, 'stranger', return_value=False): assert term.stranger_now(w.s, w.tid) == ''
    with mock.patch.object(origin, 'stranger', side_effect=RuntimeError('db')): assert term.stranger_now(w.s, w.tid) == NOW   # unknown is closed


# ── each road ────────────────────────────────────────────────────────────────────────────────────────────────────
MSG = {'FromName': 'Erin Blake', 'Channel': 'email', 'BodyText': 'Use the March numbers.'}

def test_a_relayed_answer_is_refused(w):
    live(w)
    with pytest.raises(origin.Refusal, match='not someone you trust'): term.say_to_task(w.s, w.tid, MSG)
    nothing_went_in(w); assert w.lines() == 1 and w.s.waiting_notes(w.tid) == []

def test_a_relayed_answer_reaches_a_session_in_the_strangers_mode(w):
    live(w, mode='auto')
    with mock.patch.object(waitroom, 'state', return_value=('parked', None)): assert term.say_to_task(w.s, w.tid, MSG)
    w.told.assert_called_once()

def test_an_acp_session_is_refused_the_same(w):
    t = live(w); t.say = mock.Mock()
    with mock.patch.object(term, 'is_acp', return_value=True), pytest.raises(origin.Refusal): term.say_to_task(w.s, w.tid, MSG)
    t.say.assert_not_called()

def test_new_work_joined_by_triage_is_held_not_called_a_dead_session(w):
    live(w); w.s.add_transcript(w.tid, 'run1', 'it worked here')
    msg = {'from_name': 'Erin Blake', 'from_email': 'erin@northwind.example', 'channel': 'email', 'body': 'Use the March numbers.'}
    # ...by the one road a line on a task takes (ingest.thread_moved), past its gate: the session's own floor still holds it (the waiting room)
    with mock.patch.object(ingest, 'reach_why', return_value=''): ingest.thread_moved(w.s, w.tid, msg, None, {'intent': 'task'}, 'router')
    assert w.s.waiting_notes(w.tid) == [] or term.stranger_now(w.s, w.tid) == NOW
    bodies = [c['Body'] for c in w.s.list_comments(w.tid)]
    assert not any('session ended' in b for b in bodies) and w.lines() == 1
    nothing_went_in(w)

def test_answer_to_agent_auto_holds_quietly(w):
    live(w)
    ingest._hand_to_agent(w.s, {'answer_to_agent': 'auto'}, w.tid, MSG, 'router')
    nothing_went_in(w)

def test_the_owners_answer_to_a_question_is_refused(w):
    t = live(w)
    ws.record(w.s, w.tid, 'run1', 'input_needed', request_id='q1', text='Which branch?', source='screen')
    out = answer(w.s, w.tid, 'q1', 'main')
    assert (out['delivered'], out['state'], out['why']) == (False, 'held_stranger', NOW)
    for i, q in enumerate(('Which branch?', 'Which color?'), 1): ws.record(w.s, w.tid, 'run1', 'input_needed', request_id=ws.question_id('0123456789', i), text=q, source='hook')
    assert answer(w.s, w.tid, ws.question_id('0123456789', 1), '1. main\n2. red')['state'] == 'held_stranger'
    nothing_went_in(w); assert t.written == [] and w.lines() == 1

def test_the_assistants_and_the_phones_answer_open_is_refused(w):
    live(w)
    with mock.patch.object(ws, 'asking_of', return_value={'request_id': 'q1', 'kind': 'input_needed'}), \
         mock.patch.object(ws, 'question_group', return_value=[{'request_id': 'q1'}]):
        assert ws.answer_open(w.s, w.tid, 'main')['state'] == 'held_stranger'
    nothing_went_in(w)

def test_the_phones_tell_agent_is_refused_and_says_why(w):
    live(w)
    out = devphone.tell(w.s, {'task': task_ref(w.tid), 'text': 'push it'})
    assert out.startswith('Nothing was sent') and NOW in out
    assert w.s.waiting_notes(w.tid) == [] and not any(c['Body'] == 'push it' for c in w.s.list_comments(w.tid))
    nothing_went_in(w)

def test_a_bound_chats_line_is_refused_and_says_why(w):
    live(w)
    said = []
    with mock.patch.object(ac, 'in_repo', return_value=(True, '')), mock.patch.object(ac, 'say', side_effect=lambda s, b, text, tid=None: said.append(text)):
        ac._tell(w.s, {'ChannelId': 1, 'Kind': 'telegram', 'TaskId': None}, w.tid, 'ship it', None)
    assert said and NOW in said[0] and w.s.waiting_notes(w.tid) == []
    nothing_went_in(w)

def test_the_waiting_room_still_holds_its_notes(w):
    live(w)
    out = waitroom.add(w.s, w.tid, 'also handle the null case', 'owner')
    assert out['state'] == 'held_stranger' and len(w.s.waiting_notes(w.tid)) == 1
    nothing_went_in(w)

def test_a_gates_word_and_a_sign_ins_continue_are_not_typed(w):
    live(w)
    browsergate._tell(w.s, w.tid, 'The owner approved it.')
    assert signin._continue(w.s, w.tid, 'signin:toll.example', 'toll.example', 'owner') is False
    nothing_went_in(w); assert w.lines() == 1


# ── the stranger's file (2026-11-17) ─────────────────────────────────────────────────────────────────────────────
def test_a_strangers_file_holds_a_long_report_once_whole_and_points_at_no_tool_its_session_lacks(monkeypatch):
    """A stranger's 6,000-character report: its summary was the report's own opening (no model read it), so the file held it twice, then cut
    the middle at 4,000 and said "read_message reads it whole" - a tool a stranger's session (STRANGER_TOOLS) cannot call."""
    monkeypatch.setattr(origin, 'withheld', lambda store, tid: set())        # ...the file a stranger's task RUNS on: a held one runs nothing
    from taskuary import general
    from taskuary.agenttools import STRANGER_TOOLS
    s = MemoryStore(); body = 'Weekly uptime report for the portal. ' + 'All checks green on every node today. ' * 150 + 'Reply STOP to unsubscribe.'
    t = s.create_task({'Title': 'Weekly uptime report', 'Summary': body[:1000], 'Kind': 'general', 'Source': 'email'}, 'router')
    s.add_message({'TaskId': t, 'Channel': 'email', 'FromEmail': 'noreply@vendor.example', 'FromName': 'Monitor', 'Subject': 'uptime',
                   'BodyText': body, 'Status': 'routed'})
    with mock.patch.object(origin, 'of_task', return_value=('stranger', 'a new sender')): general._prompt(s, t)
    f = open(origin.stranger_file_path(t), encoding='utf-8').read()
    assert 'read_message' not in STRANGER_TOOLS and 'read_message' not in f
    assert f.count('Weekly uptime report for the portal.') == 1 and body in f and 'left out' not in f and 'Weekly uptime report' in f
