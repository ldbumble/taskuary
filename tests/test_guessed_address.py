"""A GUESSED ADDRESS IS SAID ON THE CARD (the owner, 2026-11-09). With no address on record one agent held its emails back and another put
a firstname@ guess on the draft: the guess is allowed, the card says it is guessed, and the owner's Send is the check. Invented people."""
import json
from unittest import mock

from taskuary import general, server, slots
from taskuary.projects import PUBLIC_MAIL
from taskuary.store import MemoryStore
from test_own_ask_no_reply import own_task
from test_withdraw_any_unsent import call

ERIN = 'erin@northwind.example'


def test_the_card_says_which_address_is_guessed_until_the_owner_types_one():
    s = MemoryStore(); tid = own_task(s, 'general')
    with mock.patch.object(server, 'store', s):
        out = json.loads(call(tid, 'propose_email', to=ERIN, subject='Q4 review', text='Hi Erin', guessed=[ERIN])[0])
    rv = s.get_review(out['review'])
    assert 'guessed, check before Send: ' + ERIN in rv['Reason'] and json.loads(rv['Deliver'])['guessed'] == [ERIN]
    slots.readdress(s, rv, ['erin.blake@northwind.example'])
    assert 'guessed' not in s.get_review(out['review'])['Reason']


def test_correcting_to_keeps_the_warning_for_an_unchanged_guessed_bcc():
    s = MemoryStore(); tid = own_task(s, 'general')
    blind = 'copy@northwind.example'
    rid = slots.draft(s, tid, 'Hi Erin', to=ERIN, subject='Q4', bcc=[blind], guessed=[ERIN, blind])['review_id']
    for _ in range(2):
        slots.readdress(s, s.get_review(rid), ['corrected@northwind.example'])
        rv = s.get_review(rid)
        envelope = json.loads(rv['Deliver'])
        assert envelope['bcc'] == [blind] and envelope['guessed'] == [blind]
        assert rv['Reason'].endswith(slots.GUESSED + blind)


def test_a_rewrite_with_the_address_known_clears_the_mark():
    s = MemoryStore(); tid = own_task(s, 'general')
    s.add_message({'ExternalId': 'in-erin', 'ConversationId': 'c-erin', 'Channel': 'email', 'SourceName': 'alex@northwind.example', 'FromName': 'Erin Blake',
                   'FromEmail': ERIN, 'Subject': 'Q4', 'BodyText': 'Hi', 'SentAt': '2026-08-26 11:58:17', 'Status': 'filed'})
    rid = slots.draft(s, tid, 'Hi Erin', to=ERIN, subject='Q4', guessed=[ERIN])['review_id']
    assert slots.draft(s, tid, 'Hi Erin, again', to=ERIN, subject='Q4', slot=slots.of_review(s.get_review(rid)), replaces=True)['review_id'] == rid
    assert 'guessed' not in s.get_review(rid)['Reason'] and 'wrote this email' in s.get_review(rid)['Reason']


# ...AND AN ADDRESS IN NONE OF HIS RECORDS IS MARKED, WHATEVER THE AGENT CALLED IT (walk 34): refused for want of an address, the agent put a
# made-up sales@ address at a company his mail never saw on the card, unmarked - one Send would have mailed it. The refusal names the way to an
# address; the card marks the address a guess and the agent is told it is in none of his mail or contacts
def test_an_address_found_nowhere_is_marked_on_the_card_and_said_to_the_agent():
    s = MemoryStore(); tid = own_task(s, 'general')
    no = slots.draft(s, tid, 'Hi, could you quote 40 sacks?', subject='Flour order')
    assert no['ok'] is False and 'person' in no['why'] and 'ask_owner' in no['why']
    out = slots.draft(s, tid, 'Hi, could you quote 40 sacks?', to='sales@millstone.example', subject='Flour order')
    rv = s.get_review(out['review_id'])
    assert out['ok'] and 'guessed, check before Send: sales@millstone.example' in rv['Reason']
    assert "not in the owner's mail or contacts" in out['not_on_record'] and 'sales@millstone.example' in out['not_on_record']
    s.add_message({'ExternalId': 'in-v', 'ConversationId': 'c-v', 'Channel': 'email', 'SourceName': 'alex@northwind.example', 'FromName': 'Vendor desk',
                   'FromEmail': 'desk@vendor.example', 'Subject': 'Prices', 'BodyText': 'Hi', 'SentAt': '2026-08-26 11:58:17', 'Status': 'filed'})
    known = slots.draft(s, tid, 'Hi, could you quote 40 sacks?', to='desk@vendor.example', subject='Flour order, again')
    assert known['ok'] and 'not_on_record' not in known and 'guessed' not in s.get_review(known['review_id'])['Reason']


# A GUESS WHERE HIS MAIL KNOWS THE COMPANY (the owner, 2026-11-17: an email to a made-up address at a bank went out and bounced while the bank's
# contact had written three months before) is raised as a marked guess, and its card says who his mail knows there - a fact for his press
def test_a_guessed_address_at_a_company_his_mail_knows_says_who_is_there_on_its_card():
    s = MemoryStore(); tid = own_task(s, 'general')
    s.add_message({'ExternalId': 'in-bank', 'ConversationId': 'c-bank', 'Channel': 'email', 'SourceName': 'alex@northwind.example',
                   'FromName': 'Garlanian, Anna', 'FromEmail': 'AGarlanian@bank.example', 'Subject': 'Your account', 'BodyText': 'Hi',
                   'SentAt': '2026-08-26 11:58:17', 'Status': 'filed'})
    out = slots.draft(s, tid, 'Hi Anna', to='acarlini@bank.example', subject='Allowlist', guessed=['acarlini@bank.example'])
    why = s.get_review(out['review_id'])['Reason']
    assert out['ok'] and 'guessed, check before Send: acarlini@bank.example' in why, out
    assert why.lower().endswith('garlanian, anna <agarlanian@bank.example> writes from bank.example') and out['on_card'], why


# ...but a free mailbox is nobody's company: a guess at a person's address on a public mail service was refused with whoever else in his mail
# uses that service - strangers to the person it is for - so the agent was steered to draft to one of them
def test_a_guess_at_a_public_mail_service_is_not_refused_by_who_else_uses_it():
    FREE = sorted(PUBLIC_MAIL)[0]       # one of them, unnamed here
    s = MemoryStore(); tid = own_task(s, 'general')
    s.add_message({'ExternalId': 'in-free', 'ConversationId': 'c-free', 'Channel': 'email', 'SourceName': 'alex@northwind.example',
                   'FromName': 'Marcus Reed', 'FromEmail': f'marcus.reed@{FREE}', 'Subject': 'Hello', 'BodyText': 'Hi',
                   'SentAt': '2026-08-26 11:58:17', 'Status': 'filed'})
    out = slots.draft(s, tid, 'Hi Omar', to=f'omar.keller@{FREE}', subject='Saturday', guessed=[f'omar.keller@{FREE}'])
    assert out['ok'], out
    assert f'guessed, check before Send: omar.keller@{FREE}' in s.get_review(out['review_id'])['Reason']


# ...and an address his mail knows is no guess, whatever the agent called it: marked guessed, anna@ was refused for the OTHER person his mail
# knows at that company, and left out of the list - the agent was steered off the right address. It is drafted, and the card says no guess
def test_a_guess_his_mail_already_knows_is_drafted_unmarked():
    s = MemoryStore(); tid = own_task(s, 'general')
    for i, (n, a) in enumerate((('Anna Lee', 'anna@bank.example'), ('Bob Ray', 'bob@bank.example'))):
        s.add_message({'ExternalId': f'in-{i}', 'ConversationId': f'c-{i}', 'Channel': 'email', 'SourceName': 'alex@northwind.example',
                       'FromName': n, 'FromEmail': a, 'Subject': 'Your account', 'BodyText': 'Hi', 'SentAt': '2026-08-26 11:58:17', 'Status': 'filed'})
    out = slots.draft(s, tid, 'Hi Anna', to='Anna@bank.example', subject='Allowlist', guessed=['Anna@bank.example'])
    assert out['ok'], out
    rv = s.get_review(out['review_id'])
    assert 'guessed' not in rv['Reason'] and 'guessed' not in json.loads(rv['Deliver'])


# ...and the owner is never "who his mail knows" there: a guess at a colleague on his own domain, where the only mail from it was his own
# forward to himself, was refused with himself as the one to draft to
def test_the_owner_is_not_offered_as_who_his_mail_knows_at_his_own_company():
    from taskuary import store as store_mod
    s = MemoryStore(); tid = own_task(s, 'general'); store_mod.set_owner(s, 'Alex Doyle', 'alex@northwind.example', 'owner')
    s.add_message({'ExternalId': 'fw-1', 'ConversationId': 'c-fw', 'Channel': 'email', 'SourceName': 'alex@northwind.example', 'FromName': 'Alex Doyle',
                   'FromEmail': 'alex@northwind.example', 'Subject': 'Fwd: invoice', 'BodyText': 'fyi', 'SentAt': '2026-08-26 11:58:17', 'Status': 'filed'})
    out = slots.draft(s, tid, 'Hi Omar', to='omar@northwind.example', subject='Invoice', guessed=['omar@northwind.example'])
    assert out['ok'], out
    assert 'guessed, check before Send: omar@northwind.example' in s.get_review(out['review_id'])['Reason']


# ...AND NEVER A GO-BETWEEN (a walk, 2026-11-18): a guessed accounts-payable mailbox at his own company was refused with the colleagues his mail
# knows there, and the agent sent the payment note to the one who had shared a vendor sheet, "as the route". Its own card stands, the guess
# marked and who his mail knows there said beside it: the press, or his edit of the To, is his
def test_a_guess_at_his_own_company_is_its_own_card_never_routed_through_whoever_is_known():
    s = MemoryStore(); tid = own_task(s, 'general')
    s.add_message({'ExternalId': 'in-p', 'ConversationId': 'c-p', 'Channel': 'email', 'SourceName': 'alex@northwind.example',
                   'FromName': 'Paula Vance', 'FromEmail': 'paula@northwind.example', 'Subject': 'Vendor spend', 'BodyText': 'Sheet attached',
                   'SentAt': '2026-11-18 09:00:00', 'Status': 'filed'})
    out = slots.draft(s, tid, 'Please pay it', to='ap@northwind.example', subject='Invoice', guessed=['ap@northwind.example'])
    rv = s.get_review(out['review_id'])
    assert out['ok'] and json.loads(rv['Deliver'])['to'] == ['ap@northwind.example'], out
    assert rv['Reason'].endswith('Paula Vance <paula@northwind.example> writes from northwind.example')
