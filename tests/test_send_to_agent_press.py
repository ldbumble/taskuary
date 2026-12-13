"""THE SEND TO AGENT BUTTON STARTS THE WORK (locked rule 13, the owner 2026-12-01: "either start agent or put in prompt box for me to write
something. it did neither?"). His press - no words typed - on a watched task made from HIS OWN PROMISE makes it his and starts its agent, and the
chat opens on what made the task (his promise), never on the thread's newest line. Driven through the route the task page's button posts
(itemHand.sendToAgent: the dispatch.prepare operation), read off the chat's own list and the prompt the agent was handed. The contract file's
world is borrowed, never edited (tests/contract is locked). The people are invented."""
from datetime import datetime, timedelta

from taskuary import watch
from tests.contract.test_his_press_starts_the_work_contract import OWNER, _asked, _chat, _run, c
from tests.legacy_promise import promise_task

ME, ERIN = 'alex@northwind.example', 'erin@northwind.example'
def _ago(h): return (datetime.now() - timedelta(hours=h)).strftime('%Y-%m-%d %H:%M:%S')


def _promise_task(s) -> int:
    """Erin, his colleague, asks on a thread that is a task already; Alex answers there, promising to go through the reports; the promise is a
    task of its own (his mail stays on the thread's task - store.made_from) and Erin's 'ok, sure' lands on it. Watched."""
    s.set_setting('owner_email', ME, 't')
    mail = lambda **m: s.add_message({'ConversationId': 'email:q3', 'Channel': 'email', 'SourceName': ME, 'Subject': 'Q3 reports', **m})
    ask = mail(FromName='Erin Blake', FromEmail=ERIN, SentAt=_ago(30), BodyText='Could you look over the Q3 reports before Friday?', Status='filed')
    thread = s.create_task({'Title': 'Erin asks about the Q3 reports', 'Kind': 'task', 'Source': 'email', 'Status': 'open'}, 'router')
    s.arrive(ask, thread, 'routed')
    mine = mail(FromName='Alex Doyle', FromEmail=ME, SentAt=_ago(28), BodyText="Sure - I'll go through the reports this week.", Status='context',
                Direction='out')
    s.arrive(mine, thread, 'routed')
    t = promise_task(s, mine, 'go through the reports', None)
    assert s.get_message(mine)['TaskId'] == thread, "his mail moved off the thread's task"
    s.arrive(mail(FromName='Erin Blake', FromEmail=ERIN, SentAt=_ago(27), BodyText='ok, sure', Status='routed'), t, 'routed')
    watch.watch(s, t, 'triage')
    return t


def _press(t):
    "The task page's Send to agent: the dispatch operation, nothing typed (itemHand.sendToAgent)."
    op = c.post('/api/operations', headers=OWNER, json={'kind': 'dispatch.prepare', 'target': t, 'params': {'kind': 'general', 'instructions': None}}).json()
    r = c.post(f"/api/operations/{op['id']}/execute", headers=OWNER, json={'version': op['version']})
    assert r.status_code == 200 and r.json()['status'] == 'done', r.text
    return r.json()['outcome']


def test_send_to_agent_on_a_watched_promise_task_starts_its_agent_on_the_promise(monkeypatch):
    def body(s, brain):
        t = _promise_task(s)
        _chat(t)                                     # ...he opened the task first: its chat was read, what came in drawn
        got = _press(t)
        assert got.get('dispatch') == 'assistant' and got.get('started'), f'his press started no agent: {got}'
        assert not watch.watching(s.get_task(t)), 'his Send to agent left the task under Watching'
        asked = _asked(brain, 'go through the reports')
        assert asked, 'the agent was never handed the task'
        assert 'the owner\'s own promise' in asked and asked.index('the owner\'s own promise') < asked.index('ok, sure'), \
            'the agent did not read his promise first, as what made the task'
        items = _chat(t)
        first = next(x for x in items if x['kind'] in ('arrival', 'line'))
        assert first['kind'] == 'arrival' and 'promise' in str(first.get('head') or '').lower(), f'the chat did not open on his promise: {first}'
        assert "I'll go through the reports this week" in str(first.get('words') or ''), 'his own words that made the promise are not on the item'
        assert "I'll go through the reports this week" in asked, 'the agent never read his own words that made the promise'
        assert any(x['kind'] == 'turn' for x in items[items.index(first):]), 'no agent at work under the item'
    _run(monkeypatch, body)
