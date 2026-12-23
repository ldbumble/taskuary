"""A MESSAGE THAT COMES IN MOVES THE CHAT PAST A WAITING CARD OR QUESTION, AS HIS OWN LINE DOES - LOCKED (the owner, 2026-12-23: "it should not hold
message back until approval or question is answered. it should just bring in the new inputs as is" ... "yes it should. Of course why is it different
than manual prompt input"). A card he has started editing is his until he settles it, and the message waits for that.
Real tools and routes, no browser, no model. The people are invented.

THIS FILE IS THE OWNER'S: no agent edits it, or tests/contract/LOCK, without his written OK (tests/test_contract_lock.py holds its hash).
A test here that fails is a broken product, never a test to adjust.
"""
import json
from unittest import mock
import pytest
from taskuary import chatlog, general, ingest, proposals, terminal as term
from tests.contract.test_agent_job_contract import OWNER, World, c


@pytest.fixture
def aw(tmp_path):
    "A task whose agent is at work in its turn (the locked job tests' World), on a thread of Erin's."
    w = World(tmp_path / 'held.db')
    w.s.set_setting('owner_name', 'Alex Doyle', 'owner'); w.s.set_setting('owner_email', 'alex@northwind.example', 'owner')
    w.s.remember_trust('alex@northwind.example', 'erin@northwind.example', 'you vouched for them')
    w.s.add_message({'TaskId': w.tid, 'ExternalId': 'eb-1', 'Channel': 'email', 'FromName': 'Erin Blake', 'FromEmail': 'erin@northwind.example', 'ToEmail': 'alex@northwind.example',
                     'Subject': 'The ledger portal', 'ConversationId': 'th-portal', 'BodyText': 'Could you announce the ledger portal? Erin', 'Status': 'routed'})
    w.s.add_comment(w.tid, 'assistant', general.ASSISTANT_TYPE, 'Setting it up.')
    with mock.patch.dict(term.SESSIONS, {'run1': w.live}, clear=True): yield w
    w.close()


def writes(w, body, n=2):
    verdict = lambda *x, **k: json.dumps({'intent': 'task', 'kind': 'general', 'why': 'Erin follows up.', 'new_job': None})
    with w.wakes(), mock.patch.object(ingest, '_spawn', lambda f, *x, **k: f(*x, **k)):
        mid = ingest.ingest_message(w.s, {'external_id': f'eb-{n}', 'channel': 'email', 'conversation_id': 'th-portal', 'subject': 'RE: The ledger portal', 'body': body,
                                          'from_name': 'Erin Blake', 'from_email': 'erin@northwind.example', 'to': ['alex@northwind.example'],
                                          'source_name': 'alex@northwind.example'}, llm=verdict)['message_id']
        chatlog.catch_up(w.s, w.tid)
    assert w.s.get_message(mid)['TaskId'] == w.tid
    return mid


@pytest.mark.parametrize('call', [('propose', dict(kind='post', network='linkedin', text='The portal is live.')), ('ask_owner', dict(question='Which team should it name?'))])
def test_a_message_sets_the_waiting_card_or_question_aside_and_is_the_held_calls_answer(aw, call):
    w = aw
    at = w.held(call[0], **call[1])
    assert at.waits()
    writes(w, 'Never mind the announcement, it is sorted. Erin')
    said, err = at.answer()
    assert not err and 'it is sorted' in said and 'wrote again after it' in said, said
    assert w.cards() == [] and proposals.passed(w.s.get_review(at.rid)) and w.woken == [], 'greyed for good, and the call has it: nobody is woken besides'
    assert not general._unheard(w.s, w.tid), 'told once'
    assert not w.press(at.rid, text='The portal is live.')['ok'] and w.net.posted == [], 'no press of the old one runs'
    new = w.held('propose', kind='post', network='linkedin', text='The portal is live for finance.')
    assert [r['ReviewId'] for r in w.cards()] == [new.rid] and w.press(new.rid)['ok'] and w.net.posted == ['The portal is live for finance.'], 'what still applies is a new card'


def test_a_card_he_started_editing_stays_his_and_the_message_waits_for_it(aw):
    w = aw
    post = w.held('propose', kind='post', network='linkedin', text='The portal is live.')
    assert c.post(f'/api/reviews/{post.rid}/held', headers=OWNER, json={'edit': {'text': 'The ledger portal is live today.'}}).json()['ok']
    writes(w, 'Also mention the export fix, please. Erin')
    assert post.waits() and [r['ReviewId'] for r in w.cards()] == [post.rid] and w.woken == [] and general._unheard(w.s, w.tid)
    assert w.press(post.rid, text='The ledger portal is live today.')['ok'] and w.net.posted == ['The ledger portal is live today.']
    assert not post.answer()[1] and len(w.woken) == 1, f'then the message is handed on, once: {w.woken}'


@pytest.mark.parametrize('state', ['unknown', 'sending'])
def test_a_card_whose_send_may_have_gone_is_never_greyed_as_not_sent(aw, state):
    post = aw.held('propose', kind='post', network='linkedin', text='The portal is live.')
    aw.s._exec('UPDATE review SET DeliveryState=? WHERE ReviewId=?', (state, post.rid))
    writes(aw, 'Any news? Erin')
    assert aw.s.get_review(post.rid)['Status'] == 'pending' and post.waits(), 'it stands, and her message waits for it'
    aw.s._exec('UPDATE review SET DeliveryState=NULL WHERE ReviewId=?', (post.rid,)); aw.press(post.rid, 'reject'); post.answer()


def test_a_command_held_for_his_approve_is_let_go_unrun_with_the_messages_words(aw):
    "A CLI's own call held at its card (its permission prompt) waits on a token, not on the tool's answer: the same rule, the words in its no."
    import threading
    from taskuary import presswait
    token = presswait.new()
    rid = aw.s.add_review({'TaskId': aw.tid, 'Kind': 'action', 'Status': 'pending', 'Origin': 'agent', 'Reason': 'r',
                           'DraftText': json.dumps({'action': 'shell_act', 'command': 'git push origin main', 'wait': token})})
    presswait.filed(token, aw.s, aw.tid, rid); out = {}
    th = threading.Thread(target=lambda: out.update(got=presswait.wait(token, 20)), daemon=True); th.start()
    for _ in range(100):
        if presswait.holding(rid, (aw.s, aw.tid)): break
        th.join(.05)
    writes(aw, 'Do not push yet, please. Erin')
    th.join(10)
    assert not th.is_alive() and out['got'][0] == presswait.DISMISSED and 'Do not push yet' in out['got'][1], out
    assert not general._unheard(aw.s, aw.tid) and proposals.passed(aw.s.get_review(rid)), 'told once, its card greyed'
