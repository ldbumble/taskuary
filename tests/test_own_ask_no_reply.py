"""THE OWNER'S OWN ASK HAS NOBODY TO REPLY TO (the owner, 2026-11-06: "What is this? doesn't make any sense").

An agent on a task the owner made themselves tried to save a reply, and told the owner Taskuary refused it "because nobody else is on
this task". At the root: the first prompt - coding and general - says plainly there is nobody to reply to, the reply tools are not
offered, and a reply saved anyway comes back as a fact to act on, never a refusal to narrate. Invented people.
"""
import json
from unittest import mock

from fastapi.testclient import TestClient

from taskuary import agenttools, general, server, terminal, wrapup
from taskuary.store import MemoryStore
from test_agent_toolbox import hdr

c = TestClient(server.app)


def own_task(s, kind='coding'):
    tid = s.create_task({'Title': 'Tidy the ledger exports', 'Kind': kind, 'Status': 'in_progress', 'OriginBase': 'owner'}, 'owner')
    s.add_message({'TaskId': tid, 'ExternalId': 'own-1', 'Channel': 'own', 'Subject': 'Tidy the ledger exports', 'FromName': 'You',
                   'BodyText': 'tidy the exports in northwind/ledger', 'Status': 'routed'})
    return tid


def mailed_task(s, kind='coding'):
    tid = s.create_task({'Title': 'Fix the August export', 'Kind': kind, 'Status': 'in_progress'}, 'owner')
    s.add_message({'TaskId': tid, 'ExternalId': 'x-1', 'ConversationId': 'c-1', 'Channel': 'email', 'FromName': 'Erin Blake',
                   'FromEmail': 'erin@northwind.example', 'Subject': 'August export', 'BodyText': 'Could you fix the August export?',
                   'SentAt': '2026-11-06 09:00:00', 'Status': 'routed'})
    return tid


def test_who_is_behind_the_task():
    s = MemoryStore()
    assert wrapup.no_correspondent(s, own_task(s)) and not wrapup.no_correspondent(s, mailed_task(s))


def test_the_coding_seed_says_there_is_nobody_to_reply_to():
    s = MemoryStore(); own, mailed = own_task(s), mailed_task(s)
    seed = terminal.seed_text(s, own, 'tidy the exports')
    assert wrapup.OWN_ASK in seed                                               # a fact about the task, never an order about a tool
    assert wrapup.OWN_ASK not in terminal.seed_text(s, mailed, 'fix it')


def test_the_general_prompt_says_so():
    s = MemoryStore(); own, mailed = own_task(s, 'general'), mailed_task(s, 'general')
    sys_own, sys_mailed = general._prompt(s, own)[0], general._prompt(s, mailed)[0]
    assert wrapup.OWN_ASK in sys_own and wrapup.OWN_ASK not in sys_mailed


def test_a_reply_saved_anyway_reads_back_as_a_fact_never_a_refusal():
    s = MemoryStore(); tid = own_task(s)
    with mock.patch.object(wrapup, 'REFRESH', None): out = wrapup.agent_reply(s, tid, 'Exports tidied; three files renamed.', 'coding')
    assert out['ok'] and out['saved'] == 'result' and out['says'].startswith(wrapup.OWN_ASK)
    assert 'refused' not in out['says'] and 'say nothing' not in out['says'] and s.list_reviews('pending') == []   # a fact, never how to behave


def test_a_letter_to_someone_named_with_nobody_to_answer_is_an_email_card():
    """Walk 34: "draft the email to Grainco" on an Advisor idea's task - Taskuary's own words, no thread, the stranger road - had only the
    reply as its letter; the email was kept as a hidden result under "agent done". Now the email is offered where nobody can be replied to,
    and a reply naming who it goes to is a new email card for his Send. Invented people."""
    from taskuary import selfclose
    s = MemoryStore()
    tid = s.create_task({'Title': 'Ask the miller to match on rye', 'Kind': 'general', 'Status': 'in_progress', 'Source': 'assistant'}, 'assistant')
    s.add_message({'TaskId': tid, 'Channel': 'assistant', 'FromName': 'Taskuary', 'BodyText': 'Rye costs more from one of two millers.', 'Status': 'routed'})
    with mock.patch('taskuary.origin.of_task', return_value=('stranger', 'written by Taskuary')):
        marks = general.marker_lines(s, tid, False, True)
    assert selfclose.DRAFT_LINE in marks and selfclose.REPLY_LINE not in marks
    with mock.patch.object(wrapup, 'REFRESH', None):
        out = wrapup.agent_reply(s, tid, 'Hi, could you match on 12 bags of rye a week?', 'assistant', to='Millstone Mills')
    assert out['ok'] and out.get('saved') != 'result', out
    rv = s.get_review(out['review_id'])
    assert rv['Status'] == 'pending' and rv['DraftText'].startswith('Hi, could you match')
    d = json.loads(rv['Deliver'])
    assert d['to'] == [] and d['needs'] == 'Millstone Mills'                     # ...no address on record: the To waits for him, never invented
    from taskuary import chatlog, taskstate
    chatlog.settled()
    assert taskstate.his_press(s, tid), 'the task reads "agent done" while its email waits'


def notice_task(s, kind='coding'):
    "A task made from a code host's failure notice: the class triage stored on it says a machine sent it."
    tid = s.create_task({'Title': 'CI failed on main', 'Kind': kind, 'Status': 'in_progress'}, 'owner')
    s.add_message({'TaskId': tid, 'ExternalId': 'n-1', 'ConversationId': 'c-9', 'Channel': 'email', 'FromName': 'Code host',
                   'FromEmail': 'notifications@codehost.example', 'Subject': 'Run failed: CI - main', 'SenderClass': 'automated',
                   'BodyText': 'The run failed on main in northwind/ledger.', 'SentAt': '2026-11-10 07:00:00', 'Status': 'routed'})
    return tid


def test_an_automated_notice_has_nobody_to_reply_to_on_every_road():
    """The owner, 2026-11-10: "it's replying to a no reply email ... github emails are not supposed to be respodned to". The agent is told
    so, the reply tools are not offered, a reply raised anyway says so on its card, and a person who writes on the
    thread is still the one answered."""
    s = MemoryStore(); tid, gen = notice_task(s), notice_task(s, 'general')
    assert wrapup.no_correspondent(s, tid) and wrapup.nobody_line(s, tid) == wrapup.NOTICE
    with mock.patch('taskuary.origin.of_task', return_value=('trusted', 'the code host the owner set up')):     # its notices are the owner's own
        assert wrapup.NOTICE in terminal.seed_text(s, tid, 'fix the build')
        assert wrapup.NOTICE in general._prompt(s, gen)[0]
    # ...and a reply the agent writes there anyway is its card, the fact on it: the press is his
    with mock.patch.object(wrapup, 'REFRESH', None): out = wrapup.agent_reply(s, tid, 'Fixed the import test; CI is green.', 'coding')
    fact = 'notifications@codehost.example is an automated sender - nobody may read a reply'
    assert out['ok'] and out['on_card'] == [fact] and s.get_review(out['review_id'])['Reason'].endswith(fact), out
    s.decide_review(out['review_id'], 'rejected', None, 'owner')
    names = lambda t: {x['name'] for x in c.post(f'/api/mcp?task={t}', headers=hdr(t),
                                                json={'jsonrpc': '2.0', 'id': 1, 'method': 'tools/list'}).json()['result']['tools']}
    with mock.patch.object(server, 'store', s): assert 'reply_not_needed' not in names(tid)
    # ...and once a person writes on the same thread, they are the one a reply answers
    pid = s.add_message({'TaskId': tid, 'ExternalId': 'n-2', 'ConversationId': 'c-9', 'Channel': 'email', 'FromName': 'Gail Moreno',
                         'FromEmail': 'gail@northwind.example', 'Subject': 'Re: Run failed', 'BodyText': 'Is main fixed?',
                         'SentAt': '2026-11-10 07:30:00', 'Status': 'routed'})
    s.add_message({'TaskId': tid, 'ExternalId': 'n-3', 'ConversationId': 'c-9', 'Channel': 'email', 'FromName': 'Code host',
                   'FromEmail': 'notifications@codehost.example', 'Subject': 'Run failed again', 'SenderClass': 'automated',
                   'BodyText': 'The run failed again.', 'SentAt': '2026-11-10 08:00:00', 'Status': 'routed'})
    assert wrapup.reply_target(s, tid) == pid and not wrapup.no_correspondent(s, tid)


def test_the_reply_tools_are_not_offered_on_the_owners_own_ask():
    s = MemoryStore(); own, mailed = own_task(s), mailed_task(s)
    # ...what a task's agent can reach: the core, and what the one door (find_tools) finds by its name - then listed for the task
    def names(tid):
        for n in ('withdraw_draft', 'reply_not_needed'):
            c.post(f'/api/mcp?task={tid}', headers=hdr(tid), json={'jsonrpc': '2.0', 'id': 0, 'method': 'tools/call',
                                                                  'params': {'name': 'find_tools', 'arguments': {'query': n}}})
        return {t['name'] for t in c.post(f'/api/mcp?task={tid}', headers=hdr(tid),
                                          json={'jsonrpc': '2.0', 'id': 1, 'method': 'tools/list'}).json()['result']['tools']}
    with mock.patch.object(server, 'store', s):
        assert 'reply_not_needed' not in names(own) | names(mailed) and 'withdraw_draft' in names(own) & names(mailed)     # one take-back tool on both
        r = c.post(f'/api/mcp?task={own}', headers=hdr(own), json={'jsonrpc': '2.0', 'id': 2, 'method': 'tools/call',
                                                                   'params': {'name': 'propose', 'arguments': {'kind': 'reply', 'text': 'hi'}}}).json()['result']
        assert r['isError'] and 'nobody is behind this task' in r['content'][0]['text']
        # ...AND A REPLY TO A MAIL IT NAMES IS THAT MAIL'S REPLY, ON ITS THREAD (the HIPAA walk, 2026-12-06: his own ask "tell Gail yes, Friday
        # at 10" - the reply to Gail's mail went as a fresh "Re:" email with no thread, and her mail stood "to go"): the mail joins the task
        mid = s.add_message({'ExternalId': 'g-1', 'ConversationId': 'c-g', 'Channel': 'email', 'FromName': 'Gail Moreno', 'FromEmail': 'gail@northwind.example',
                             'Subject': 'Menu tasting next week', 'BodyText': 'Could we hold the tasting on Friday at 10?', 'SentAt': '2026-12-05 09:00:00', 'Status': 'routed'})
        r = c.post(f'/api/mcp?task={own}', headers=hdr(own), json={'jsonrpc': '2.0', 'id': 3, 'method': 'tools/call', 'params': {'name': 'propose', 'arguments': {
            'kind': 'reply', 'answers': mid, 'to': ['gail@northwind.example'], 'only': True, 'text': 'Hi Gail, yes - Friday at 10 works.'}}}).json()['result']
        assert not r.get('isError'), r['content'][0]['text']
        rv = s.list_reviews('pending')
        assert [(x['TaskId'], x['Kind'], x['MessageId']) for x in rv] == [(own, 'draft_reply', mid)] and 'gail@northwind.example' in json.dumps(s.review_envelope(rv[0]['ReviewId']))
        assert s.get_message(mid)['TaskId'] == own
