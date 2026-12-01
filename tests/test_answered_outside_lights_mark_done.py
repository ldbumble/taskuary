"""THE OWNER ANSWERED OUTSIDE TASKUARY (the owner, 2026-10-29): a Teams chat, the colleague wrote twice, the owner replied in Teams
themselves (channels.ingest_own_message: a `context` row, Direction out). The task opened on Came from with "Mark done is next" under an
Agent nobody started. The task's own recommended move decides it (rulebook.recommended - no model reads it, the owner 2026-11-09): Mark
done, with the reply that went as its reason. It names no section any
more - every task is Came from and its one chat, and the chat holds Mark done (the owner, 2026-11-06). Invented Northwind people only (CLAUDE.md)."""
import re
from datetime import datetime, timedelta
from unittest import mock
from taskuary import rulebook
from taskuary.channels import ingest_own_message
from taskuary.store import MemoryStore

CONV = 'teams:chat-erin'
at = lambda mins: (datetime.now() - timedelta(minutes=mins)).strftime('%Y-%m-%d %H:%M:%S')


def teams_task(s, answered=True, again=False):
    ids = [s.add_message({'ExternalId': f'tm-{i}', 'ConversationId': CONV, 'Channel': 'teams', 'SourceName': 'Teams', 'Subject': 'Chat with Erin Blake',
                          'FromName': 'Erin Blake', 'FromEmail': 'erin@northwind.example', 'SentAt': at(m), 'BodyText': b, 'Status': 'routed'})
           for i, (m, b) in enumerate(((50, 'Can you look at the vendor invoice?'), (40, 'It is the one from vendor.example.')))]
    tid = s.create_task({'Title': 'Look at the vendor invoice', 'Kind': 'reply', 'Status': 'open'}, 'router')
    for m in ids: s.attach_message(m, tid)
    if answered:
        ingest_own_message(s, {'external_id': 'tm-out', 'conversation_id': CONV, 'channel': 'teams', 'source_name': 'Teams',
                               'sent_at': at(20), 'body': 'Looked - it is fine, paying it today.'}, 'your line in this chat - kept for context')
    if again:
        s.attach_message(s.add_message({'ExternalId': 'tm-again', 'ConversationId': CONV, 'Channel': 'teams', 'SourceName': 'Teams',
                                        'FromName': 'Erin Blake', 'FromEmail': 'erin@northwind.example', 'SentAt': at(5),
                                        'BodyText': 'And the second one?', 'Status': 'routed'}), tid)
    return tid


def read(s, tid):
    def no_model(*a, **kw): raise AssertionError('no model reads a task')
    return rulebook.decide(s, f'task:{tid}')


def test_where_the_owner_answered_in_teams_nothing_is_lit_and_the_reply_is_said():
    s = MemoryStore(); tid = teams_task(s)
    d = read(s, tid)
    # ...nothing is filled over it: no agent said nothing is left (the owner, 2026-11-15: "the agent should suggest what to do")
    assert (d['verb'], d['state'], d['by'], d.get('section')) == (None, 'answered', 'agent', None), d
    r = rulebook.recommended_task(s, tid)
    assert r['verb'] is None and re.search(r'^Your reply went .*nothing since', r['why']), 'the reply that went is said'


def test_a_new_message_that_went_is_said_as_a_message_never_a_reply():
    """Walk 35: the task's one send was a NEW email to six customers, and the rail read "Your reply went". A reply is what answers a mail of the
    task - on a thread something came in on, or a card's answered mail (taskstate.went); anything else that went is his message."""
    from taskuary import funnel, taskstate
    s = MemoryStore(); tid = teams_task(s, answered=False)
    s.attach_message(s.add_message({'ExternalId': 'sent:9', 'ConversationId': 'mid-new', 'Channel': 'email', 'SourceName': 'alex@northwind.example',
                                    'Subject': 'Friday delivery change', 'FromName': 'You', 'SentAt': at(10), 'BodyText': 'Use the back door.',
                                    'Status': 'context', 'Direction': 'out'}), tid)
    assert taskstate.went(s, tid)['reply'] is False
    assert re.search(r'^Your message went .*nothing since', rulebook.recommended_task(s, tid)['why'])
    assert funnel.chat_done(s, s.get_task(tid))['why'].startswith('your message went out')
    s = MemoryStore(); tid = teams_task(s)
    assert taskstate.went(s, tid)['reply'] is True and funnel.chat_done(s, s.get_task(tid))['why'].startswith('your reply went out')


def test_nothing_answered_or_asked_again_is_not_over_and_names_no_section():
    s = MemoryStore(); tid = teams_task(s, answered=False)
    d = read(s, tid)
    assert d.get('section') is None and d['verb'] is None, d          # an ask no agent took: nothing filled (2026-11-15)
    s = MemoryStore(); tid = teams_task(s, again=True)
    d = read(s, tid)
    assert d.get('section') is None and d['state'] != 'answered', 'she wrote again after the answer: it is not over'


def test_the_facts_say_the_answer_and_name_no_section():
    """The answered state's facts are its line alone - no page section rides with them, lit move or not."""
    s = MemoryStore(); tid = teams_task(s)
    item = rulebook._item(s, 'task', tid, key=f'task:{tid}')
    r = rulebook.facts(s, item, rulebook.offered(s, item))
    assert r['state'] in ('answered', 'agent_done') and 'section' not in r and '{' not in r['line'] and 'verb' not in r
    assert not hasattr(rulebook, 'SEC')
    assert read(s, tid).get('section') is None


def test_the_api_hands_the_page_no_section(monkeypatch):
    from fastapi.testclient import TestClient
    from taskuary import server
    s = MemoryStore(); tid = teams_task(s)
    monkeypatch.setattr(server, 'store', s)
    got = TestClient(server.app).get('/api/advice', params={'key': f'task:{tid}'}).json()
    assert (got.get('verb'), got.get('section'), got.get('state')) == (None, None, 'answered'), got
    assert TestClient(server.app).get(f'/api/tasks/{tid}').json()['recommended']['verb'] is None, 'the task page reads it off its own payload'
