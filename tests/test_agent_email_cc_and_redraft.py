"""AN AGENT'S EMAIL KEEPS ITS CC, AND A WITHDRAWN EMAIL CAN BE WRITTEN AGAIN (the product audit, 2026-11-08). Told "send it to Paula, keep
Gail on cc", the agent ran --cc and said Gail was copied; the saved envelope had `cc: []`. Then "it starts at 3pm, not 2pm": it withdrew
the 2pm email and every new one to Paula was refused ("could not add an email"), so the owner was told to send it by hand. Invented people.
"""
import json
from unittest import mock

from taskuary import server, slots
from taskuary.store import MemoryStore
from test_own_ask_no_reply import own_task
from test_withdraw_any_unsent import call, waiting

PAULA, GAIL = 'paula@northwind.example', 'gail@northwind.example'


def deliver(s, rid): return json.loads(s.get_review(rid)['Deliver'])


def test_the_cc_the_agent_gives_is_on_the_envelope():
    s = MemoryStore(); tid = own_task(s, 'general')
    with mock.patch.object(server, 'store', s):
        out = json.loads(call(tid, 'propose_email', to=PAULA, subject='Q4 review', text='Hi Paula - 2pm.', cc=['Gail Moreno <GAIL@northwind.example>'])[0])
    assert out['ok'] and deliver(s, out['review_id'])['cc'] == [GAIL]


def test_the_bcc_the_agent_gives_goes_out_exactly_at_his_send():
    # the owner, 2026-11-29: "bcc them when they're outside the company" - the email card carried a BCC row, the agent's tool had no field
    # for it, so a mail to eight customers went with all eight in To
    from taskuary import outbound, verdicts
    s = MemoryStore(); tid = own_task(s, 'general')
    with mock.patch.object(server, 'store', s):
        out = json.loads(call(tid, 'propose', kind='email', to=PAULA, subject='Spring menu', text='Hi all - the spring menu.',
                              bcc=['Erin Blake <ERIN@vendor.example>', 'ray@vendor.example'])[0])
    assert out['ok'] and deliver(s, out['review_id'])['bcc'] == ['erin@vendor.example', 'ray@vendor.example']
    with mock.patch.object(outbound, 'send_out', return_value={'channel': 'email', 'to': [PAULA]}) as sent, \
         mock.patch.object(outbound, 'send_block', return_value=''), mock.patch('taskuary.learning.learn_from'):
        verdicts.decide(s, s.get_review(out['review_id']), 'approve')
    assert sent.call_args.args[2] == [PAULA] and sent.call_args.kwargs['bcc'] == ['erin@vendor.example', 'ray@vendor.example']
    assert slots.draft(s, tid, 'Hi', to=PAULA, subject='Q4', bcc=['Ray'])['ok'] is False


def test_an_email_to_several_says_each_of_them_sees_the_others_and_one_in_bcc_does_not():
    # walk 29, B: one letter to eight outside customers, all in To, `bcc` there and unused - its answer now says the plain fact of the envelope
    s = MemoryStore(); tid = own_task(s, 'general')
    # ...eight people at ONE outside company (walk 35, D3: several outside companies on one letter are a letter each now - test_agent_toolbox)
    to = [f'buyer{i}@shop.example' for i in range(8)]
    with mock.patch.object(server, 'store', s):
        many = json.loads(call(tid, 'propose', kind='email', to=to, subject='Spring menu', text='Hi all - the spring menu.')[0])
        hidden = json.loads(call(tid, 'propose', kind='email', to=PAULA, subject='Q4', text='Hi - Q4.', bcc=to)[0])
    assert "Each of its 8 recipients in To and Cc will see the others' addresses." in many['shown'] and many['done'].endswith(many['shown'])
    assert "see the others'" not in hidden['shown'], hidden


def test_a_cc_that_is_no_address_is_refused_out_loud():
    s = MemoryStore(); tid = own_task(s, 'general')
    out = slots.draft(s, tid, 'Hi Paula', to=PAULA, subject='Q4', cc=['Gail'])
    assert out['ok'] is False and 'Gail' in out['why'] and not waiting(s, tid)
    assert slots.draft(s, tid, 'Hi', to='19:abc@thread.v2', channel='teams', cc=[GAIL])['ok'] is False


def test_two_addresses_in_to_are_one_email_to_both_never_one_recipient_at_the_send():
    # "paula@...; gail@..." (Outlook's own way of writing a list) stood on the card as ONE recipient, and failed only when the owner pressed
    # Send - the provider refused the whole string. A mailto: link copied as the address went the same way. `to` is a list now (the card-tool
    # design, 2026-11-27): a line holding two addresses is each of them, on one email
    s = MemoryStore(); tid = own_task(s, 'general')
    for to in (f'{PAULA}; {GAIL}', f'{PAULA}, {GAIL}', [PAULA, GAIL]):
        out = slots.draft(s, tid, 'Hi both', to=to, subject='Q4')
        assert out['ok'] and deliver(s, out['review_id'])['to'] == [PAULA, GAIL], out
    out = slots.draft(s, tid, 'Hi Paula', to=f'mailto:{PAULA}', subject='Q4')
    assert out['ok'] and deliver(s, out['review_id'])['to'] == [PAULA]


def test_after_a_withdraw_the_corrected_email_to_the_same_person_is_written():
    s = MemoryStore(); tid = own_task(s, 'general')
    with mock.patch.object(server, 'store', s):
        old = json.loads(call(tid, 'propose_email', to=PAULA, subject='Q4 review', text='It starts at 2pm.')[0])
        assert json.loads(call(tid, 'withdraw_draft', why='the time changed', which=str(old['review_id']))[0])['ok']
        new = json.loads(call(tid, 'propose_email', to=PAULA, subject='Q4 review', text='It starts at 3pm.', cc=[GAIL])[0])
    assert new['ok'] and new['review_id'] != old['review_id']
    assert waiting(s, tid) == [('slot', new['review_id'])] and deliver(s, new['review_id'])['cc'] == [GAIL]


def test_an_email_to_the_same_person_that_replaces_its_own_draft_stands():
    # the slot to Paula is open, so the new text lands in its review - withdrawing `replaces` then took the new email back with it
    s = MemoryStore(); tid = own_task(s, 'general')
    with mock.patch.object(server, 'store', s):
        old = json.loads(call(tid, 'propose_email', to=PAULA, subject='Q4 review', text='It starts at 2pm.')[0])
        by_id = json.loads(call(tid, 'propose_email', to=PAULA, subject='Q4 review', text='It starts at 3pm.', replaces=str(old['review_id']))[0])
        by_who = json.loads(call(tid, 'propose_email', to=PAULA, subject='Q4 review', text='It starts at 4pm.', replaces=PAULA)[0])
    assert by_id['ok'] and by_who['ok'] and waiting(s, tid) == [('slot', old['review_id'])]
    assert 'not_replaced' not in by_id and 'starts at 4pm' in s.get_review(old['review_id'])['DraftText']


def test_the_agents_email_fills_the_slot_it_names_rather_than_adding_another():
    """The agent walk, 2026-11-10: triage had read "an email to Ray Colton" off the ask and the task showed it, to draft. The agent's tool
    took an address and no slot, so its email stood as a second card ("added by the agent") beside the empty one. The agent names the slot
    it fills - nobody's name is matched to an address here."""
    s = MemoryStore(); tid = own_task(s, 'general')
    sid = slots.add(s, tid, [{'to': 'Ray Colton', 'about': 'The badge list'}], 'owner')[0]['id']
    with mock.patch.object(server, 'store', s):
        out = json.loads(call(tid, 'propose_email', to='ray.colton@northwind.example', subject='The badge list', text='Hi Ray - the list.', todo=sid)[0])
    owed = slots.all_(s, tid)
    assert out['ok'] and [(i['id'], i.get('rid')) for i in owed] == [(sid, out['review_id'])]
    assert deliver(s, out['review_id'])['to'] == ['ray.colton@northwind.example'] and waiting(s, tid) == [('slot', out['review_id'])]
    # ...named by the card's `todo`, the to-do it does (the card-tool design, 2026-11-27: `slot` folded into it)
    from taskuary import agenttools
    assert 'slot' not in agenttools.TOOLS['propose'][2]['properties'] and not agenttools.TOOLS['propose'][2].get('required')


def test_an_email_the_agent_rewrites_after_the_owner_prompted_is_a_new_card_the_old_one_its_record():
    # the owner, 2026-11-10: "The second you write ptompt on email action it should go gray and then it should generate new email action box
    # under it with new email.." - an email card the agent wrote again after his line was rewritten into the waiting review, in place
    from taskuary import general, wrapup
    s = MemoryStore(); tid = own_task(s, 'general')
    old = slots.draft(s, tid, 'Hi Paula - the long version of the Q4 review.', to=PAULA, subject='Q4')['review_id']
    s._exec("UPDATE review SET CreatedAt='2026-11-10 08:01:00' WHERE ReviewId=?", (old,))
    s._exec('UPDATE comment SET CreatedAt=? WHERE CommentId=?', ('2026-11-10 09:00:00', s.add_comment(tid, 'owner', general.USER_TYPE, 'make it shorter')))
    new = slots.draft(s, tid, 'Hi Paula - short: Q4 is on track.', to=PAULA, subject='Q4')['review_id']
    assert new != old
    assert s.get_review(old)['Status'] == 'closed_unsent' and s.get_review(old)['DecideNote'] == wrapup.REPLACED
    assert 'long version' in s.get_review(old)['DraftText'], 'the old card keeps its words'
    again = slots.draft(s, tid, 'Hi Paula - short: Q4 is on track, numbers attached.', to=PAULA, slot=slots.of_review(s.get_review(new)), replaces=True)
    assert again['review_id'] == new, 'saved again in its turn IN ITS PLACE: rewritten'
