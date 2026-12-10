"""ONE EMAIL CARD (the owner, 2026-11-08: "share code as much as possible with to/cc/bcc/attach etc"): the reply draft and the agent's email
are one card - To, CC, BCC, Subject, files and body, all editable - and what the owner left on it goes out with Send, through one road
(verdicts.decide -> _deliver_review). Invented people."""
import json
from unittest import mock

from taskuary import outbound, verdicts
from taskuary.store import MemoryStore


def test_the_agents_email_goes_with_the_cc_bcc_and_subject_the_card_has():
    s = MemoryStore(); tid = s.create_task({'Title': 'Q4 review room', 'Kind': 'general', 'Status': 'open'}, 'owner')
    rid = s.add_review({'TaskId': tid, 'Kind': 'slot', 'Status': 'pending', 'DraftText': 'Hi Paula - 3pm.',
                        'Deliver': json.dumps({'channel': 'email', 'to': ['paula@northwind.example'], 'cc': [], 'subject': 'Q4 review'})})
    seen = {}
    def sent(store, ch, to, subject, body, cc=None, bcc=None, **k):
        seen.update(to=to, subject=subject, cc=cc, bcc=bcc); return {'channel': 'email', 'to': to, 'cc': cc or []}
    with mock.patch.object(outbound, 'send_out', side_effect=sent):
        out = verdicts.decide(s, s.get_review(rid), 'approve', 'Hi Paula - 3pm.', cc=['gail@northwind.example'],
                              bcc=['ray@northwind.example'], subject='Q4 review moved to 3pm')
    assert out['ok'], out
    assert seen == {'to': ['paula@northwind.example'], 'subject': 'Q4 review moved to 3pm', 'cc': ['gail@northwind.example'],
                    'bcc': ['ray@northwind.example']}


def test_a_reply_goes_with_its_bcc_and_a_changed_subject():
    s = MemoryStore(); tid = s.create_task({'Title': 'answer Erin', 'Kind': 'general', 'Status': 'open'}, 'owner')
    mid = s.add_message({'TaskId': tid, 'ExternalId': 'graph:E1', 'Channel': 'email', 'SourceName': 'alex@northwind.example',
                         'FromEmail': 'erin@northwind.example', 'Subject': 'Friday', 'BodyText': 'Can you make Friday?', 'Status': 'routed'})
    rid = s.add_review({'TaskId': tid, 'MessageId': mid, 'Kind': 'draft_reply', 'Status': 'pending', 'DraftText': 'Yes, Friday works.'})
    seen = {}
    def sent(store, msg, body, to=None, cc=None, attachments=None, bcc=None, subject=None):
        seen.update(bcc=bcc, subject=subject); return {'channel': 'email', 'to': ['erin@northwind.example'], 'cc': []}
    with mock.patch.object(outbound, 'reply_to_message', side_effect=sent):
        out = verdicts.decide(s, s.get_review(rid), 'approve', 'Yes, Friday works.', bcc=['gail@northwind.example'], subject='Re: Friday - confirmed')
    assert out['ok'], out
    assert seen == {'bcc': ['gail@northwind.example'], 'subject': 'Re: Friday - confirmed'}


# ── TWO LETTERS TO ONE PERSON ARE TWO LETTERS (the owner, 2026-11-13, with invented people: the reply on the thread went to the sender
# with others copied, and a login went to her alone - two different emails he meant to send. 0.4.0.3 refused the second as "one letter
# per person" and folded it into the reply. What was wrong was a COPY written twice, never a second letter) ──────────────────────────────
def _answered(s):
    "A mail from Erin with two people copied, and the agent's reply to it waiting for Send: (task, the mail, the reply)."
    s.set_setting('owner_email', 'alex@northwind.example', 't')
    tid = s.create_task({'Title': 'Portal access for the auditors', 'Kind': 'general', 'Status': 'open'}, 'owner')
    mid = s.add_message({'TaskId': tid, 'ExternalId': 'graph:P1', 'Channel': 'email', 'SourceName': 'alex@northwind.example', 'FromName': 'Erin Blake',
                         'FromEmail': 'erin@vendor.example', 'Subject': 'Portal access', 'BodyText': 'Can you send the files and a login?', 'Status': 'routed'})
    rid = s.add_review({'TaskId': tid, 'MessageId': mid, 'Kind': 'draft_reply', 'Status': 'pending', 'DraftText': 'Hi Erin - the files are attached.',
                        'Deliver': json.dumps({'kind': 'reply', 'mode': 'reply_all', 'to': ['erin@vendor.example'], 'cc': ['gail@northwind.example', 'ray@northwind.example']})})
    return tid, mid, rid


def test_a_separate_email_to_the_person_a_reply_goes_to_stands_as_its_own_card():
    from taskuary import slots
    s = MemoryStore(); tid, mid, rid = _answered(s)
    out = slots.draft(s, tid, 'Hi Erin - your login: user erin, host files.northwind.example.', to='Erin Blake <erin@vendor.example>', subject='Your login', agent='assistant')
    assert out['ok'], out
    cards = [(r['Kind'], r['Status']) for r in s._rows("SELECT Kind, Status FROM review WHERE TaskId=? ORDER BY ReviewId", (tid,))]
    assert cards == [('draft_reply', 'pending'), (slots.KIND, 'pending')], cards                # both wait for their own Send
    assert s.get_review(rid)['DraftText'] == 'Hi Erin - the files are attached.'                # the reply is untouched


def test_a_new_email_to_someone_whose_earlier_one_went_is_a_new_letter_never_could_not_add():
    """Recorded on the real CLI, 2026-11-13: an email to Paula had gone; a second ask joined the task and the owner asked for another to her.
    Every try came back "could not add an email" - what was sent is not owed again - and the agent told him it "would not save, though I
    tried four ways". That rule is for what triage LISTS; an email its agent or the owner writes now is a new letter."""
    from taskuary import slots
    s = MemoryStore(); s.set_setting('owner_email', 'alex@northwind.example', 't')
    tid = s.create_task({'Title': 'Portal seats', 'Kind': 'general', 'Status': 'open'}, 'owner')
    first = slots.draft(s, tid, 'Paula - please add Erin to the portal.', to='paula@northwind.example', subject='Portal seat', agent='assistant')
    s.decide_review(first['review_id'], 'approved', None, 'owner'); slots.settled(s, s.get_review(first['review_id']), True, 'owner')
    assert not slots.open_(s, tid)
    again = slots.draft(s, tid, 'Paula - and Ray too, please.', to='paula@northwind.example', subject='One more seat', agent='assistant')
    assert again['ok'] and again['review_id'] != first['review_id'] and again['slot'] != first['slot'], again
    assert [i['out']['to'] for i in slots.open_(s, tid)] == ['paula@northwind.example']
    # ...while triage listing her again adds nothing: what was sent is not owed twice
    assert slots.add(s, tid, [{'to': 'paula@northwind.example', 'about': 'the seat', 'kind': 'email'}], 'triage') == []


def test_sending_one_letter_leaves_the_other_waiting_when_its_sent_copy_comes_back():
    """The owner, 2026-11-13: two letters waited on one task - the reply on the thread and a login to the sender alone. He pressed Send on
    one and both boxes closed. The sent copy came back from his Sent folder onto the thread, was heard as a new message, and set aside every
    draft older than it. A letter Taskuary sent on his press is no new input: the other card waits for its own Send."""
    from taskuary import conversation, slots
    s = MemoryStore(); tid, mid, rid = _answered(s)
    s._exec("UPDATE review SET CreatedAt=datetime('now','localtime','-5 minutes') WHERE ReviewId=?", (rid,))   # the reply was written first
    s._exec("UPDATE message SET CreatedAt=datetime('now','localtime','-9 minutes') WHERE MessageId=?", (mid,))  # ...to her mail, before that
    login = 'Hi Erin - your login: user erin, host files.northwind.example.'
    out = slots.draft(s, tid, login, to='erin@vendor.example', subject='Your login', agent='assistant'); assert out['ok'], out
    s.decide_review(out['review_id'], 'approved', login, 'owner'); slots.settled(s, s.get_review(out['review_id']), True, 'owner')
    from taskuary import ledger
    s._exec("UPDATE review SET DeliveryState='sent' WHERE ReviewId=?", (out['review_id'],))
    ledger.sent(s, out['review_id'])          # ...on the one record of what went, as the mailbox's confirmation writes it (finish_review_delivery)
    s.add_message({'TaskId': tid, 'ExternalId': 'graph:SENT1', 'Channel': 'email', 'SourceName': 'alex@northwind.example', 'FromName': 'Alex Doyle',
                   'FromEmail': 'alex@northwind.example', 'Direction': 'out', 'Subject': 'Your login', 'BodyText': login, 'Status': 'routed'})
    conversation.hear(s, tid, turn=True)
    assert s.get_review(rid)['Status'] == 'pending', s.get_review(rid)


# A CARD THE OWNER PRESSED IS HIS RECORD (the stress round, 2026-11-18): he rewrote the agent's email in the box and pressed Send, the mailbox
# refused it, and the agent - woken with the failure - set the email up again in the same words as before: rewritten in place, his own words
# were gone, under a card still reading "Not sent: 550 ...". His press stands greyed with what he pressed; the agent's is a new card
def test_an_email_set_up_again_after_his_send_failed_keeps_his_pressed_card():
    from taskuary import slots
    s = MemoryStore(); tid = s.create_task({'Title': 'Q4 review room', 'Kind': 'general', 'Status': 'in_progress', 'OriginBase': 'owner'}, 'owner')
    rid = slots.draft(s, tid, 'Hi Paula - 3pm.', to='paula@northwind.example', subject='Q4 review')['review_id']
    with mock.patch.object(outbound, 'send_out', side_effect=RuntimeError('550 mailbox unavailable')), \
         mock.patch.object(outbound, 'send_block', return_value=''), mock.patch('taskuary.learning.learn_from'):
        assert verdicts.decide(s, s.get_review(rid), 'approve', 'Hi Paula - 3pm, and bring the Friday figures.')['delivery'] == 'failed'
    # ...set up again IN ITS PLACE (`replaces`, the card-tool design 2026-11-27: a letter is new unless it says what it replaces)
    again = slots.draft(s, tid, 'Hi Paula - 3pm.', to='paula@northwind.example', subject='Q4 review', slot=slots.of_review(s.get_review(rid)), replaces=True)
    assert again['ok'] and again['review_id'] != rid
    old = s.get_review(rid)
    assert old['Status'] == 'closed_unsent' and 'bring the Friday figures' in old['DraftText']
    assert s.get_review(again['review_id'])['Reason'].startswith('agent wrote this email')


# WHAT HE NEEDS TO KNOW TO PRESS IS ON THE CARD (the owner, 2026-11-27: "only say things if it needs me in the card"): a turn that raises a card
# shows only the card, its words folded into its steps - and the agent's `why` for a letter was dropped at the door (an act's rode in its
# proposal), so nothing on the card said it. It is kept on the review the card draws: the newest call's, or none
def test_the_agents_why_for_an_email_or_a_reply_is_kept_on_its_card_and_a_rewrite_without_one_clears_it():
    from taskuary import agenttools
    s = MemoryStore(); tid = s.create_task({'Title': 'Q4 review room', 'Kind': 'general', 'Status': 'open'}, 'owner')
    rid = s.add_review({'TaskId': tid, 'Kind': 'slot', 'Status': 'pending', 'DraftText': ''})
    door = lambda *a, **k: {'ok': True, 'review_id': rid}
    agenttools.call(s, tid, 'propose', {'kind': 'email', 'to': 'paula@northwind.example', 'subject': 'Q4 review', 'text': 'Hi Paula - 3pm.',
                                        'why': 'Paula asked which room is free at 3pm.'}, {'draft': door})
    assert s.get_review(rid)['DraftWhy'] == 'Paula asked which room is free at 3pm.'
    agenttools.call(s, tid, 'propose', {'kind': 'email', 'to': 'paula@northwind.example', 'subject': 'Q4 review', 'text': 'Hi Paula - 4pm.'}, {'draft': door})
    assert not s.get_review(rid)['DraftWhy'], 'a rewrite never keeps the last reason'
    mid = s.add_message({'TaskId': tid, 'ExternalId': 'graph:E2', 'Channel': 'email', 'SourceName': 'alex@northwind.example',
                         'FromEmail': 'erin@northwind.example', 'Subject': 'Friday', 'BodyText': 'Can you make Friday?', 'Status': 'routed'})
    rep = s.add_review({'TaskId': tid, 'MessageId': mid, 'Kind': 'draft_reply', 'Status': 'pending', 'DraftText': ''})
    agenttools.call(s, tid, 'propose', {'kind': 'reply', 'text': 'Yes, Friday works.', 'why': 'Erin needs a yes by Thursday.'},
                    {'reply': lambda *a, **k: {'ok': True, 'review_id': rep}})
    assert s.get_review(rep)['DraftWhy'] == 'Erin needs a yes by Thursday.'


# ── THE CALL'S SHAPE IS THE CARD (the card-tool design, 2026-11-27, the owner's OK) ──────────────────────────────────────────────────────
def _own_ask(s, title='The agenda'):
    s.set_setting('owner_email', 'alex@northwind.example', 't')
    return s.create_task({'Title': title, 'Kind': 'general', 'Status': 'open', 'OriginBase': 'owner'}, 'owner')


# "Email Erin and Gail the agenda" is ONE email to both: `to` is a list, and the card's To holds every one of them
def test_an_email_to_two_people_is_one_email_with_both_on_its_to():
    from taskuary import agenttools, slots
    s = MemoryStore(); tid = _own_ask(s)
    door = lambda tid, text, to, subject, files=(), cc=(), mailbox='', guessed=(), slot='', replaces=False: slots.draft(
        s, tid, text, to, subject, slot, 'assistant', cc=cc, mailbox=mailbox, guessed=guessed, replaces=replaces)
    with mock.patch.object(outbound, 'from_box', return_value=None):
        out = json.loads(agenttools.call(s, tid, 'propose', {'kind': 'email', 'to': ['erin@northwind.example', 'Gail Moreno <gail@northwind.example>'],
                                                             'subject': 'Agenda', 'text': 'Hi both - the agenda is below.'}, {'draft': door}))
    assert out.get('review'), out
    env = json.loads(s.get_review(out['review'])['Deliver'])
    assert env['to'] == ['erin@northwind.example', 'gail@northwind.example'], env
    assert len(s._rows("SELECT 1 FROM review WHERE TaskId=?", (tid,))) == 1


# ...and a second email to the same person is a second card - a card is new unless it says what it `replaces` (it was rewritten in place
# unless the agent knew `slot: "new"`, and two letters to one person are the owner's to send)
def test_a_second_letter_to_one_person_is_its_own_card_unless_it_says_what_it_replaces():
    from taskuary import slots
    s = MemoryStore(); tid = _own_ask(s, 'Portal seats')
    with mock.patch.object(outbound, 'from_box', return_value=None):
        a = slots.draft(s, tid, 'Paula - please add Erin to the portal.', to='paula@northwind.example', subject='Portal seat', agent='assistant')
        b = slots.draft(s, tid, 'Paula - the invoice for October is attached.', to='paula@northwind.example', subject='Invoice', agent='assistant')
        assert a['ok'] and b['ok'] and a['review_id'] != b['review_id'], (a, b)
        assert [r['Status'] for r in s._rows("SELECT Status FROM review WHERE TaskId=? ORDER BY ReviewId", (tid,))] == ['pending', 'pending']
        same = slots.draft(s, tid, 'Paula - please add Erin to the portal.', to='paula@northwind.example', subject='Portal seat', agent='assistant')
        assert same['review_id'] == a['review_id'], 'the same letter again is the card already waiting'
        c = slots.draft(s, tid, 'Paula - please add Erin AND Ray to the portal.', to='paula@northwind.example', subject='Portal seat',
                        agent='assistant', slot=a['slot'], replaces=True)
    assert c['review_id'] == a['review_id'] and 'AND Ray' in s.get_review(a['review_id'])['DraftText'], 'replaces rewrites the card it names'
    assert len(s._rows("SELECT 1 FROM review WHERE TaskId=? AND Status='pending'", (tid,))) == 2
