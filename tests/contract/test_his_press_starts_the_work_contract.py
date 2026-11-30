"""HIS PRESS STARTS THE WORK (the owner, 2026-11-30, in his words, after a watched task a stranger's mail made stood still under both his presses:

    "I told you to fix this 10000 times.. can you lock this???"

Trust on a task held for a stranger starts its agent on what was held. On a task that is only watched there is nothing held to start: Trust says
in the chat what it changed and the way on, never silence. Send to agent - his words in the box it opens - on a watched task makes it his task
(out of Watching) and starts its agent with his words, whether he typed them before his Trust or after. Pinned through the routes his screens post
(Trust: the task page's operation task.trust, and the chat's and phone's /api/tasks/<id>/trust; the box: /api/tasks/<id>/assistant/messages), read
off the task, the chat's own list
(/api/tasks/<id>/conversation) and the prompt the agent was handed (its model's own input). No browser; the model is a stand-in that keeps what
it was asked. The people are invented.

THIS FILE IS THE OWNER'S: no agent edits it, or tests/contract/LOCK, without his written OK (tests/test_contract_lock.py holds its hash).
A test here that fails is a broken product, never a test to adjust.
"""
import time
from unittest import mock

from fastapi.testclient import TestClient

from taskuary import browserview, capabilities, funnel, general, llm, origin, server, terminal, watch
from taskuary.store import MemoryStore

c = TestClient(server.app)
OWNER = {'X-Taskuary-Token': 'pytest-owner-token'}
def _mail(who) -> str: return f'Adding Alex to the SFTP thread so he sees the key rotation on Friday. {who[0].split()[0]}'


class Brain:
    "The agent's model, stood in: every input kept."
    def __init__(self): self.asked = []
    def __call__(self, system, user, **kw): self.asked.append(user); return 'On it.'


def _world(monkeypatch):
    s, brain = MemoryStore(), Brain(); funnel.invalidate()
    s.set_setting('general_auto_enabled', '1', 't')
    monkeypatch.setattr(general, 'provider_options', lambda store: [{'pick': 'connector:1', 'label': 'Northwind AI', 'model': '', 'type': 'openai'}])
    monkeypatch.setattr(general, 'default_pick', lambda store, task=None, level=True: 'connector:1')
    monkeypatch.setattr(llm, 'build_llm', lambda *a, **k: brain)
    monkeypatch.setattr(capabilities, 'has_ai', lambda *a, **k: True)
    monkeypatch.setattr(browserview, 'installed', lambda: False)
    monkeypatch.setattr(browserview, 'can_set_up', lambda: False)
    # ...the start Taskuary makes after his press opens the real session on the stand-in model (the suite blocks a router start it was not given)
    real = general.start_session
    monkeypatch.setattr(general, 'start_session', lambda store, tid, connector_id=None, model=None, actor='owner', pick=None:
                        real(store, tid, connector_id, model, 'owner', pick))
    return s, brain


def _held(s, watched: bool, who=('Omar Keller', 'omar@vendor.example')) -> int:
    """A stranger's mail made the task: held for his Trust. `watched`: triage read it as someone else's to handle (Watching, a plain to-do).
    `who`: its sender - a trust is a person's, so each held task here has its own."""
    t = s.create_task({'Title': f'{who[0]} added Alex to the Payworth SFTP thread', 'Kind': 'task' if watched else 'general',
                       'Source': 'email', 'Status': 'open'}, 'router')
    s.add_message({'TaskId': t, 'Channel': 'email', 'SourceName': 'alex@northwind.example', 'FromEmail': who[1],
                   'FromName': who[0], 'Subject': 'Payworth SFTP', 'BodyText': _mail(who), 'Status': 'routed'})
    if watched: watch.watch(s, t, 'triage')
    assert origin.hold(s, t), 'the task is not held for the stranger'
    return t


def _asked(brain, *words, wait=15) -> str:
    "The agent's input that carries every one of `words` - '' when none came in time."
    end = time.time() + wait
    while time.time() < end:
        if (got := next((a for a in brain.asked if all(w in a for w in words)), '')): return got
        time.sleep(0.05)
    return ''


def _run(monkeypatch, body):
    s, brain = _world(monkeypatch)
    try:
        with mock.patch.dict(terminal.SESSIONS, {}, clear=True), mock.patch.object(server, 'store', s), \
                mock.patch.object(terminal, 'live_sessions', return_value=[]):
            body(s, brain)
    finally: general.OPENING.clear()


def _trust(t, page=False):
    "His Trust: `page` - the task page's press (an operation), else the chat's and the phone's (the route)."
    if not page:
        r = c.post(f'/api/tasks/{t}/trust', headers=OWNER)
        assert r.status_code == 200, r.text
        return r.json()
    op = c.post('/api/operations', headers=OWNER, json={'kind': 'task.trust', 'target': t, 'params': {}}).json()
    r = c.post(f"/api/operations/{op['id']}/execute", headers=OWNER, json={'version': op['version']})
    assert r.status_code == 200 and r.json()['status'] == 'done', r.text
    return r.json()['outcome']


def _say(t, words):
    r = c.post(f'/api/tasks/{t}/assistant/messages', headers=OWNER, json={'text': words})
    assert r.status_code == 200, r.text


def _chat(t) -> list: return c.get(f'/api/tasks/{t}/conversation', headers=OWNER).json()['items']


def test_trust_on_a_held_task_starts_its_agent_on_what_was_held(monkeypatch):
    def body(s, brain):
        for page, who in ((False, ('Omar Keller', 'omar@vendor.example')), (True, ('Sam Ortiz', 'sam@vendor.example'))):
            t = _held(s, watched=False, who=who)
            assert _trust(t, page)['started'] in ('started', 'handed'), f'his Trust started nothing (page: {page})'
            assert _asked(brain, _mail(who)), f'the agent was never handed the mail his Trust released (page: {page})'
    _run(monkeypatch, body)


def test_trust_on_a_watched_task_makes_it_his_and_starts_its_agent(monkeypatch):
    # the owner, 2026-11-30: "yes trust should start the agent" - on a watched task too: out of Watching, its agent at work on what was held
    def body(s, brain):
        for page, who in ((False, ('Omar Keller', 'omar@vendor.example')), (True, ('Sam Ortiz', 'sam@vendor.example'))):
            t = _held(s, watched=True, who=who)
            got = _trust(t, page)
            assert origin.hold(s, t) is None, f'his Trust did not lift the hold (page: {page})'
            assert not watch.watching(s.get_task(t)), f'his Trust left the task under Watching (page: {page})'
            assert got['started'] in ('started', 'handed'), f'his Trust started nothing on the watched task (page: {page})'
            assert _asked(brain, _mail(who)), f'the agent was never handed the mail his Trust released (page: {page})'
    _run(monkeypatch, body)


def test_send_to_agent_on_a_watched_task_makes_it_his_and_starts_its_agent(monkeypatch):
    def body(s, brain):
        # ...his words after his Trust
        t = _held(s, watched=True); _trust(t)
        words = 'his words: find out when the key rotation happens and add it to my calendar'
        _say(t, words)
        assert not watch.watching(s.get_task(t)), 'his Send to agent left the task under Watching'
        assert s.get_task(t)['Status'] not in ('done', 'dropped')
        assert _asked(brain, words), 'his words started no agent on the watched task'
        # ...and his words before his Trust: the task is his at once, its agent starts with them at the Trust
        t = _held(s, watched=True, who=('Sam Ortiz', 'sam@vendor.example'))
        words = 'his words before trust: tell me what this SFTP change means for us'
        _say(t, words)
        assert not watch.watching(s.get_task(t)), 'his Send to agent on a held watched task left it under Watching'
        assert _trust(t)['started'] in ('started', 'handed'), 'his Trust started nothing for the words he had sent'
        assert _asked(brain, words), 'the words he sent before his Trust never reached the agent'
    _run(monkeypatch, body)
