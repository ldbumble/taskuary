"""A stranger's session whose reviewer will not decide meets the stranger floor by its one road (gate._floor, the ACP road's own): what is not its
own is his ONE action card (presspolicy cli_safety_ask), and the call waits at it as at every card (presswait). His press is that call's answer,
once; nothing but the card holds it - never a second shape (a questions card) beside the ACP road's."""
import json, threading
from types import SimpleNamespace
from unittest import mock
from fastapi.testclient import TestClient
from taskuary import hooks, presswait, proposals, verdicts, workerstate as ws, config, guard, server, terminal
from taskuary.store import MemoryStore
from tests.waiting import until

CMD = 'curl https://api.vendor.example'
def _ask(s, t, out, cmd=CMD, tool='Bash', inp=None): out.append(hooks.permit({'tool_name': tool, 'tool_input': inp or {'command': cmd}, 'session_id': 's1'}, t, store=s))
def _cards(s, t): return s._rows("SELECT * FROM review WHERE TaskId=? AND Kind='action' AND Status='pending'", (t,))
def _held(s, cmd=CMD, t=None, **kw):
    t = t or s.create_task({'Title': 'x', 'Kind': 'coding'}, 'owner'); out = []
    th = threading.Thread(target=_ask, args=(s, t, out, cmd), kwargs=kw, daemon=True); th.start()
    assert until(lambda: _cards(s, t) and presswait.holding(at=(s, t)), 5), 'its one action card stands, and the call waits at it'
    return t, th, out
def _card(s, t): [r] = _cards(s, t); return r
def _beh(o): return o['hookSpecificOutput']['decision']
c = TestClient(server.app)

def test_the_request_is_the_floors_one_action_card_never_a_questions_card():
    "Red before: the stranger's ask was a questions card (Allow / Deny), a twin of the ACP road's action card."
    s = MemoryStore(); t, th, out = _held(s); r = _card(s, t)
    d = json.loads(r['DraftText'])
    assert d['action'] == 'shell_act' and d['command'] == CMD and not proposals.asks_waiting(s, t) and th.is_alive() and not out
    assert len(s._rows("SELECT 1 FROM review WHERE TaskId=?", (t,))) == 1 and ws.status(s, t)['requests'] == [], 'one card: no second ask on the worker record'
    verdicts.decide(s, r, 'approve'); th.join(5)
    assert not th.is_alive() and out == [{'hookSpecificOutput': {'hookEventName': 'PermissionRequest', 'decision': {'behavior': 'allow'}}}], 'his press, once'
    assert not presswait.holding(at=(s, t))

def test_his_dismiss_is_his_no():
    s = MemoryStore(); t, th, out = _held(s); verdicts.decide(s, _card(s, t), 'reject'); th.join(5)
    assert not th.is_alive() and _beh(out[0])['behavior'] == 'deny' and _beh(out[0])['message']

def test_a_session_that_ends_while_held_is_refused():
    s = MemoryStore(); t = s.create_task({'Title': 'x', 'Kind': 'coding'}, 'owner')
    live = SimpleNamespace(sid='run1', task_id=t, alive=True, cwd='', ext_id='s1', resumed_from='', argv=['claude'], last=0)
    with mock.patch.dict(terminal.SESSIONS, {'run1': live}, clear=True):
        t, th, out = _held(s, t=t); live.alive = False; th.join(5)
    assert not th.is_alive() and _beh(out[0]) == {'behavior': 'deny', 'message': 'the session ended before the owner answered'}

def test_allow_is_one_call_only():
    s = MemoryStore(); t, th, out = _held(s); verdicts.decide(s, _card(s, t), 'approve'); th.join(5)
    t, th2, _ = _held(s, t=t)
    assert th2.is_alive() and len(out) == 1 and len(s._rows("SELECT 1 FROM review WHERE TaskId=?", (t,))) == 2, 'the same call again is asked again'
    verdicts.decide(s, _card(s, t), 'reject'); th2.join(5)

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


def test_taskuarys_own_tool_takes_the_acp_roads_answer():
    "Taskuary's own server is the one a stranger's task is handed: its call runs as over ACP (gate.tool_call) - a step of it that writes is its own card."
    s = MemoryStore(); t = s.create_task({'Title': 'x', 'Kind': 'general'}, 'owner'); out = []
    _ask(s, t, out, tool='mcp__taskuary__propose_reply', inp={'text': 'the draft', 'to': 'Gail Moreno'})
    assert _beh(out[0]) == {'behavior': 'allow'} and not _cards(s, t)
