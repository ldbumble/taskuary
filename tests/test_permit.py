"""A stranger's session whose reviewer will not decide asks HIM: one question on his ONE questions card - ask_owner's (proposals 'questions')
- Allow or Deny, and the call waits at it as at every card (agenttools.asked). His answer, pressed on the card or typed in his box, is that
call's answer, once; nothing but the card holds it."""
import json, threading
from types import SimpleNamespace
from unittest import mock
from fastapi.testclient import TestClient
from taskuary import hooks, presswait, proposals, workerstate as ws, config, guard, server, terminal
from taskuary.store import MemoryStore
from tests.waiting import until

CMD = 'curl https://api.vendor.example'
def _ask(s, t, out, cmd=CMD, tool='Bash', inp=None): out.append(hooks.permit({'tool_name': tool, 'tool_input': inp or {'command': cmd}, 'session_id': 's1'}, t, store=s))
def _held(s, cmd=CMD, t=None, **kw):
    t = t or s.create_task({'Title': 'x', 'Kind': 'coding'}, 'owner'); out = []
    th = threading.Thread(target=_ask, args=(s, t, out, cmd), kwargs=kw, daemon=True); th.start()
    assert until(lambda: proposals.asks_waiting(s, t) and presswait.holding(at=(s, t)), 5), 'its question stands as a card, and the call waits at it'
    return t, th, out
def _card(s, t): [r] = proposals.asks_waiting(s, t); return r
def _q(r): [q] = proposals.asks_of(json.loads(r['DraftText'])); return q
def _beh(o): return o['hookSpecificOutput']['decision']
c = TestClient(server.app)
def _press(s, r, pick):
    with mock.patch.object(server, 'store', s):
        out = c.post(f"/api/reviews/{r['ReviewId']}/decide", headers={'X-Taskuary-Token': 'pytest-owner-token'},
                     json={'verb': 'approve', 'shown': json.loads(r['DraftText']), 'fields': {'answers': [pick]}}).json()
    assert out.get('ok'), out

def test_the_request_is_his_one_questions_card_and_the_call_waits_for_his_answer():
    s = MemoryStore(); t, th, out = _held(s); r = _card(s, t)
    assert CMD in _q(r)['question'] and _q(r)['choices'] == ['Allow', 'Deny'] and th.is_alive() and not out
    assert len(s._rows("SELECT 1 FROM review WHERE TaskId=?", (t,))) == 1 and ws.status(s, t)['requests'] == [], 'one card: no second ask on the worker record'
    _press(s, r, 'Allow'); th.join(5)
    assert not th.is_alive() and out == [{'hookSpecificOutput': {'hookEventName': 'PermissionRequest', 'decision': {'behavior': 'allow'}}}], 'his answer, once'
    assert not proposals.asks_waiting(s, t) and not presswait.holding(at=(s, t))

def test_his_line_in_the_box_answers_it_too():
    s = MemoryStore(); t, th, out = _held(s)
    assert proposals.by_line(s, t, 'Allow'); th.join(5)
    assert not th.is_alive() and _beh(out[0])['behavior'] == 'allow'

def test_deny_is_a_refusal_in_plain_words():
    s = MemoryStore(); t, th, out = _held(s); _press(s, _card(s, t), 'Deny'); th.join(5)
    assert not th.is_alive() and _beh(out[0]) == {'behavior': 'deny', 'message': 'the owner did not allow it'}

def test_words_that_name_neither_button_are_his_no_in_his_words():
    "'Allow nothing' typed under Allow / Deny never allows: his line is the call's answer (locked rule 4), told as his."
    s = MemoryStore(); t, th, out = _held(s)
    assert proposals.by_line(s, t, 'Allow nothing'); th.join(5)
    assert not th.is_alive() and _beh(out[0]) == {'behavior': 'deny', 'message': 'the owner did not allow it: "Allow nothing"'}

def test_his_dismiss_is_his_no():
    s = MemoryStore(); t, th, out = _held(s); s.decide_review(_card(s, t)['ReviewId'], 'dismissed', None, 'owner'); th.join(5)
    assert not th.is_alive() and _beh(out[0]) == {'behavior': 'deny', 'message': 'the owner did not allow it'}

def test_a_session_that_ends_while_held_is_refused_and_a_late_answer_allows_nothing():
    s = MemoryStore(); t = s.create_task({'Title': 'x', 'Kind': 'coding'}, 'owner')
    live = SimpleNamespace(sid='run1', task_id=t, alive=True, cwd='', ext_id='s1', resumed_from='', argv=['claude'], last=0)
    with mock.patch.dict(terminal.SESSIONS, {'run1': live}, clear=True):
        t, th, out = _held(s, t=t); live.alive = False; th.join(5)
    assert not th.is_alive() and _beh(out[0]) == {'behavior': 'deny', 'message': 'the session ended before the owner answered'}
    assert not proposals.asks_waiting(s, t) and proposals.by_line(s, t, 'Allow') == [], 'its card is taken back: nothing is left to answer'

def test_allow_is_one_call_only():
    s = MemoryStore(); t, th, out = _held(s); _press(s, _card(s, t), 'Allow'); th.join(5)
    t, th2, _ = _held(s, t=t)
    assert th2.is_alive() and len(out) == 1 and len(s._rows("SELECT 1 FROM review WHERE TaskId=?", (t,))) == 2, 'the same call again is asked again'
    _press(s, _card(s, t), 'Deny'); th2.join(5)

def test_the_shown_command_is_scrubbed_and_capped():
    tok = 'ghp_' + 'a1B2c3D4' * 4
    s = MemoryStore(); t, th, out = _held(s, f'curl -H "Authorization: {tok}" ' + 'a' * 2000); q = _q(_card(s, t))['question']
    _press(s, _card(s, t), 'Deny'); th.join(5)
    assert tok not in q and len(q) <= proposals.QUESTION_MAX

class Pane:
    def __init__(s, st, t, mode): s.store, s.task_id, s.sid, s.mode = st, t, 'p1', mode
def _generic(mode):
    s = MemoryStore(); t = s.create_task({'Title': 'x', 'Kind': 'coding'}, 'owner')
    hooks._events(Pane(s, t, mode), {'hook_event_name': 'PermissionRequest', 'tool_name': 'Bash', 'tool_input': {'command': 'ls'}})
    return [e for e in ws.status(s, t)['requests'] if e['kind'] == 'approval_needed']

def test_the_generic_hook_leaves_a_stranger_s_approval_to_the_permit_door():
    assert _generic('auto') == []
    assert len(_generic('full')) == 1                     # the owner's own session is untouched

def _hdr(tid):
    srv = config.load()['server']; return {'X-Taskuary-Token': srv['agent_token'], guard.TASK_HDR: guard.task_proof(srv, tid)}

def test_the_door_refuses_a_neighbour_s_task_and_a_missing_proof():
    b = {'tool_name': 'Bash', 'tool_input': {'command': 'ls'}}
    assert c.post('/api/hooks/claude/permit?task=7', json=b, headers=_hdr(8)).status_code == 403
    assert c.post('/api/hooks/claude/permit?task=7', json=b, headers={'X-Taskuary-Token': config.load()['server']['agent_token']}).status_code == 403

def test_the_door_returns_the_decision(monkeypatch):
    monkeypatch.setattr(hooks, 'permit', lambda p, tid, wait=None, store=None: {'hookSpecificOutput': {'decision': {'behavior': 'allow'}, 'tid': tid}})
    r = c.post('/api/hooks/claude/permit?task=7', json={'tool_name': 'Bash'}, headers=_hdr(7))
    assert r.status_code == 200 and r.json()['hookSpecificOutput']['decision'] == {'behavior': 'allow'} and r.json()['hookSpecificOutput']['tid'] == 7


def test_a_draft_call_is_named_on_the_card_never_shown():
    "A login the thread asked for goes in the draft, not on view (sessionrecord.hide_draft) - a stranger session's card included."
    from taskuary import sessionrecord
    secret, s = 'Pl4ceholder-Secret-9', MemoryStore(); t = s.create_task({'Title': 'x', 'Kind': 'general'}, 'owner')
    t, th, out = _held(s, t=t, tool='mcp__taskuary__propose_reply', inp={'text': f'the password is {secret}', 'to': 'Gail Moreno'})
    q = _q(_card(s, t))['question']; _press(s, _card(s, t), 'Deny'); th.join(5)
    assert secret not in q and q.endswith(f'mcp__taskuary__propose_reply: {sessionrecord.DRAFT_SHOWN}')
