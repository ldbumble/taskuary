"""Claude's AskUserQuestion is his ONE questions card (the owner, 2026-12-01: "yes one question card ... there should never be 2 cards of the
same thing" - overruling 2026-10-21, when his own task let Claude draw its form in the terminal while a worker 'input_needed' row put the same
question on the rail as a second card).

The ask hook raises the card ask_owner raises (proposals 'questions') and the call waits at it as at every card: his answer, pressed on the card
or typed in his box, is the tool's answer, once - no form in the terminal, no worker question row, on his own task and a stranger's alike."""
import json, threading, time
from types import SimpleNamespace
from unittest import mock

import pytest

from taskuary import general, hooks, presswait, proposals, server, terminal as term, workerstate as ws
from taskuary.store import MemoryStore
from taskuary.testing import Factory

CWD = r'C:\code\repo'
Q, Q2 = 'Which branch should I base this on?', 'Keep the old export?'
QS = {'questions': [{'question': Q, 'options': [{'label': 'main'}, {'label': 'dev'}]}, {'question': Q2, 'options': [{'label': 'yes'}, {'label': 'no'}]}]}


def pane(tid, store, mode='full'):
    return SimpleNamespace(sid='run1', mode=mode, alive=True, task_id=tid, cwd=CWD, agent='coding', label='coding', argv=['claude'], last=1.0,
                           ext_id='sess-1', resumed_from='', store=store, witness=SimpleNamespace(note=lambda n: None), n=0, written=[],
                           write=lambda b: None, tail=lambda n=3: [], status_tail=lambda n=6: [], waiting=lambda: False)


def payload(ev='PreToolUse', **kw): return {'hook_event_name': ev, 'tool_name': 'AskUserQuestion', 'session_id': 'sess-1', 'cwd': CWD, 'tool_input': QS, **kw}


@pytest.fixture(params=['full', 'auto'], ids=['his own task', "a stranger's"])
def w(request):
    s = MemoryStore(); tid = Factory(s).task(title='Fix the export', kind='coding')
    t = pane(tid, s, request.param)
    with mock.patch.dict(term.SESSIONS, {'run1': t}, clear=True), mock.patch.object(server, 'store', s):
        yield SimpleNamespace(s=s, tid=tid, t=t)


def asking(w):
    "The hook as Claude's PreToolUse fires it, on its own thread: (thread, {'out': its decision}) once its card stands."
    got = {}
    th = threading.Thread(target=lambda: got.update(out=hooks.ask(payload())), daemon=True); th.start()
    for _ in range(250):
        if proposals.asks_waiting(w.s, w.tid) and presswait.task_held(w.s, w.tid): break
        time.sleep(0.02)
    return th, got


@pytest.mark.timeout(30)
def test_his_answer_on_the_one_questions_card_is_the_tools_answer(w):
    th, got = asking(w)
    [r] = proposals.asks_waiting(w.s, w.tid)
    assert [q['question'] for q in proposals.asks_of(json.loads(r['DraftText']))] == [Q, Q2], 'one card, both questions'
    assert th.is_alive(), 'the call waits at the card: no form drawn in the terminal meanwhile'
    assert not [e for e in ws.events(w.s, w.tid) if e['Kind'] == 'input_needed'], 'no second ask on the worker record'
    assert general.needs_him(w.s, w.tid)['review'] == r['ReviewId'], 'the task waits on him while the card does'
    from fastapi.testclient import TestClient
    shown = json.loads(r['DraftText'])
    out = TestClient(server.app).post(f"/api/reviews/{r['ReviewId']}/decide", headers={'X-Taskuary-Token': 'pytest-owner-token'},
                                      json={'verb': 'approve', 'shown': shown, 'fields': {'answers': ['dev', 'no']}}).json()
    assert out.get('ok'), out
    th.join(10)
    spec = got['out']['hookSpecificOutput']
    assert (spec['permissionDecision'], spec['updatedInput']['answers']) == ('allow', {Q: 'dev', Q2: 'no'})
    assert spec['updatedInput']['questions'] == QS['questions'], 'the rest of the tool input is untouched'
    assert not proposals.asks_waiting(w.s, w.tid) and general.needs_him(w.s, w.tid) is None


@pytest.mark.timeout(30)
def test_his_line_in_the_box_answers_it_once(w):
    th, got = asking(w)
    assert proposals.by_line(w.s, w.tid, '1 main, 2 yes')
    th.join(10)
    assert got['out']['hookSpecificOutput']['updatedInput']['answers'] == {Q: 'main', Q2: 'yes'}
    assert len(w.s._rows("SELECT * FROM review WHERE TaskId=? AND Kind='action'", (w.tid,))) == 1, 'one card, never two'


@pytest.mark.timeout(30)
def test_his_dismiss_is_his_no_never_a_form_in_the_terminal(w):
    th, got = asking(w)
    [r] = proposals.asks_waiting(w.s, w.tid)
    w.s.decide_review(r['ReviewId'], 'dismissed', None, 'owner')
    th.join(10)
    assert got['out']['hookSpecificOutput']['permissionDecision'] == 'deny'


def test_his_own_claude_beside_it_draws_its_own_form():
    assert hooks.ask({**payload(), 'session_id': 'his-own'}) == {}


def test_a_permission_request_for_the_question_is_no_second_card(w):
    hooks.receive(payload('PermissionRequest'), 'claude')
    assert ws.status(w.s, w.tid)['requests'] == [] and not proposals.asks_waiting(w.s, w.tid)
