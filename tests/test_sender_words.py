"""The sender's own words lead every prompt, and the chain they wrote on top of follows them.

Ray wrote one sentence on top of a forwarded chain. The cleaner reads the TAIL of a body - the
signature, the legal footer - so the whole 8,400-character chain went to the model as the message,
the ask was the first line of it, and the context budget cut the wrong end (TQ-0665). Now one door
(`triage.sender_body`) composes what a model is shown of one message: their words first, the chain
quoted underneath, and the cut taken out of the chain. Where the mailbox itself says where the ask
ends - Graph's `uniqueBody`, stored as OwnText - that is believed over any guess made from text.
"""
import json, unittest
from unittest import mock

from taskuary import channels, ingest, triage
from taskuary.store import MemoryStore

ASK = 'Alex,\n\nCan you send me the link on the 2027 budgets?\n\nThanks,\n\nRay Colton\nVP Marketing\n'
CHAIN = ('From: Barnes, Michael L. <m@northwind.example>\nSent: Thursday, September 17, 2026 2:07 PM\n'
         'To: Colton, Ray <b@northwind.example>\nSubject: Fw: 2027 Budgets\n\n'
         'The attached workbook replaces the one I sent Tuesday - the depreciation tab was wrong.\n')
MAIL = ASK + '\n' + CHAIN


class SenderBodyTests(unittest.TestCase):
    def test_their_words_lead_and_the_chain_follows_them_marked(self):
        body, cut = triage.sender_body(MAIL)
        self.assertTrue(body.startswith('Alex,'))
        self.assertIn('link on the 2027 budgets', body.split(triage.CHAIN_HEAD)[0])
        self.assertIn('depreciation tab was wrong', body)          # nothing is thrown away
        self.assertNotIn('Sent: Thursday', body)                   # the quoted header block is wrapper
        self.assertFalse(cut)

    def test_the_budget_cuts_the_chain_and_never_the_ask(self):
        body, cut = triage.sender_body(ASK + '\n' + CHAIN + ' '.join(f'w{k}' for k in range(4000)), budget=900)
        self.assertIn('link on the 2027 budgets', body)
        self.assertTrue(cut)
        self.assertLessEqual(len(body), 900)

    def test_their_own_long_message_keeps_its_last_lines(self):
        # a long status mail whose ask is its closing line: the cut came off the end, so triage read the lead-up and never the ask
        notes = chr(10).join(f'Site {k}: receivables tied out, nothing open.' for k in range(400))
        long = f'Alex - the month-end notes, site by site.{chr(10)}{notes}{chr(10) * 2}So: can you approve the Payworth accrual by Friday?'
        body, cut = triage.sender_body(long, budget=1500)
        self.assertTrue(body.startswith('Alex - the month-end notes'))
        self.assertIn('can you approve the Payworth accrual by Friday?', body)
        self.assertIn(f'[... {len(long) - 1500} characters of this same message are left out here ...]', body)
        self.assertTrue(cut); self.assertLessEqual(len(body), 1500)

    def test_a_message_with_no_chain_is_its_own_words_whole(self):
        plain = 'The payroll export failed again overnight - same KeyError as last week.'
        self.assertEqual(triage.sender_body(plain), (plain, False))

    def test_the_mailbox_saying_where_the_ask_ends_beats_guessing_at_it(self):
        """A forward whose chain opens on nothing this module recognises: no '>' run, no 'On ...
        wrote:', no From:/Sent: pair. Graph's uniqueBody knows anyway."""
        quiet = 'Please approve this today.\n\n===== 2027 Budgets =====\n' + 'ledger line\n' * 200
        blind, _ = triage.sender_body(quiet)
        self.assertIn('ledger line', blind)                         # unaided, the chain rides along
        told, _ = triage.sender_body(quiet, own='Please approve this today.')
        self.assertTrue(told.startswith('Please approve this today.'))
        self.assertIn(triage.CHAIN_HEAD, told)

    def test_a_uniquebody_that_is_the_whole_conversation_is_ignored(self):
        """Graph hands back the entire thread here often enough to be a known bug
        (microsoftgraph/msgraph-sdk-php#1576), so it is believed only where it is SHORTER."""
        body, _ = triage.sender_body(MAIL, own=MAIL + 'and more')
        self.assertNotIn('Sent: Thursday', body)
        self.assertEqual(body.split(triage.CHAIN_HEAD)[0].strip(), triage.own_words(MAIL).strip())

    def test_a_chain_the_thread_already_holds_is_not_sent_twice(self):
        known = triage.known_lines((CHAIN,))
        body, _ = triage.sender_body(MAIL, known=known)
        self.assertNotIn('depreciation tab', body)
        self.assertIn('link on the 2027 budgets', body)

    def test_split_own_hands_back_both_halves(self):
        own, chain = triage.split_own(MAIL)
        self.assertEqual(own, triage.own_words(MAIL))
        self.assertIn('depreciation tab was wrong', chain)

    def test_a_forward_reads_as_the_mails_it_carries_newest_first(self):
        # a one-line note, its signature and notice, on top of four earlier mails in three quote styles: "Show the whole email" showed the
        # note alone, and the chain was nowhere on the task (2026-11-30)
        note = ('Adding @Alex Doyle (mailto:alex@northwind.example)\n\nPaula Vance\nChief Financial Officer\nEmail: paula@northwind.example\n'
                '555-010-2233\n\nNOTICE: the usual confidentiality paragraph.\n\n')
        mails = ('From: Ray Colton <ray@vendor.example>\nSent: Friday, November 27, 2026 4:12 PM\nTo: Gail Moreno <gail@northwind.example>\n'
                 'Subject: RE: SFTP host change\n\nGail - the new host is live. Can you switch the payroll drop before the 4th?\n\n'
                 'From: Gail Moreno <gail@northwind.example>\nSent: Thursday, November 26, 2026 9:30 AM\nTo: Ray Colton\nSubject: RE: SFTP host change\n\n'
                 'Ray, what are the new key fingerprints?\n\n-----Original Message-----\nFrom: Ray Colton [mailto:ray@vendor.example]\n'
                 'Sent: Wednesday, November 25, 2026 2:05 PM\nSubject: SFTP host change\n\nHi Gail, payroll uploads move to a new host on Dec 4.\n\n'
                 'On Tue, Nov 24, 2026 at 8:00 AM Erin Blake <erin@northwind.example> wrote:\n> Ray, please send the cut-over plan.\n> Thanks, Erin\n')
        got = triage.chain(note + mails)
        self.assertEqual([(c['from'], c['email']) for c in got], [('Ray Colton', 'ray@vendor.example'), ('Gail Moreno', 'gail@northwind.example'),
                                                                 ('Ray Colton', 'ray@vendor.example'), ('Erin Blake', 'erin@northwind.example')])
        self.assertEqual([c['text'] for c in got][1:], ['Ray, what are the new key fingerprints?', 'Hi Gail, payroll uploads move to a new host on Dec 4.',
                                                         'Ray, please send the cut-over plan.\nThanks, Erin'])
        self.assertEqual((got[0]['sent'], got[0]['subject'], got[3]['sent']), ('Friday, November 27, 2026 4:12 PM', 'RE: SFTP host change', 'Tue, Nov 24, 2026 at 8:00 AM'))
        self.assertEqual(triage.chain('Thanks, sending it today.\n\nErin'), [])
        from taskuary.triage import own_words
        self.assertNotIn('Gail', own_words(note + mails))        # the note's own words stay the note's


class GraphFieldTests(unittest.TestCase):
    def test_the_bodies_call_asks_for_uniquebody_and_the_listing_does_not(self):
        self.assertIn('uniqueBody', channels.MAIL_BODY_SELECT.split(','))
        self.assertNotIn('uniqueBody', channels.MAIL_LIST_SELECT.split(','))
        self.assertIn('uniqueBody', channels.MAIL_FULL_SELECT.split(','))

    def test_a_shorter_uniquebody_is_kept_and_a_missing_one_costs_nothing(self):
        m = {'body': {'content': '<p>Please approve.</p><blockquote>' + 'old news ' * 400 + '</blockquote>'},
             'uniqueBody': {'content': '<p>Please approve.</p>'}}
        self.assertEqual(channels._own(m), 'Please approve.')
        self.assertEqual(channels._own({'body': {'content': '<p>Please approve.</p>'}}), '')
        self.assertEqual(channels._own({'body': {'content': '<p>hi</p>'}, 'uniqueBody': {'content': '<p>hi</p>'}}), '')


class StoredAndReadTests(unittest.TestCase):
    def test_the_mailbox_answer_is_stored_beside_the_whole_body_and_read_back(self):
        s = MemoryStore()
        ingest.ingest_message(s, {'external_id': 'graph:1', 'channel': 'email', 'source_name': 'me@x.com',
                                  'subject': 'RE: 2027 Budgets', 'from_email': 'b@northwind.example', 'from_name': 'Ray Colton',
                                  'conversation_id': 'c1', 'sent_at': '2026-09-21 09:00:00',
                                  'body': MAIL, 'own_text': ASK})
        row = next(m for m in s.scan_messages() if m['Subject'] == 'RE: 2027 Budgets')
        stored = s.get_message(row['MessageId'])
        self.assertEqual(stored['BodyText'], MAIL, 'the panel still shows the real mail')
        self.assertEqual(stored['OwnText'], ASK)

    def test_the_exchange_leads_with_what_each_person_typed(self):
        s = MemoryStore()
        s.add_message({'ExternalId': 'g1', 'Channel': 'email', 'ConversationId': 'c9', 'Subject': '2027 Budgets',
                       'FromEmail': 'b@northwind.example', 'FromName': 'Ray Colton', 'SentAt': '2026-09-21 09:00:00',
                       'BodyText': MAIL, 'OwnText': ASK})
        line = ingest.exchange_lines(s, {'conversation_id': 'c9', 'subject': '2027 Budgets', 'sent_at': None})[0]
        self.assertLess(line.index('link on the 2027 budgets'), line.index('depreciation tab'))

    def test_the_judge_reads_the_ask_first(self):
        seen = {}
        def llm(sys_, usr_, **k):
            seen['usr'] = json.loads(usr_)
            return '{"intent": "task", "kind": "task", "why": "x", "title": "t", "summary": "s"}'
        triage.classify_intent({'from_email': 'b@northwind.example', 'subject': 'RE: 2027 Budgets',
                                'body': MAIL, 'own_text': ASK}, llm=llm)
        body = seen['usr']['body']
        self.assertTrue(body.startswith('Alex,'))
        self.assertLess(body.index('2027 budgets'), body.index(triage.CHAIN_HEAD))

    def test_the_exchange_says_what_it_carried_and_the_chain_is_not_paid_for_twice(self):
        """The words the exchange already shows the model are left out of the quoted chain under the
        message being judged - but only the ones it really shows: a message the budget dropped is
        nowhere else in the prompt, so its quoted copy has to stay."""
        s = MemoryStore()
        old = 'The depreciation tab in the October workbook is wrong and needs redoing before close.'
        for i, (who, text) in enumerate([('m@northwind.example', old), ('b@northwind.example', 'Any word on this?')]):
            s.add_message({'ExternalId': f'g{i}', 'Channel': 'email', 'ConversationId': 'c4', 'Subject': '2027 Budgets',
                           'FromEmail': who, 'SentAt': f'2026-09-2{i} 09:00:00', 'BodyText': text})
        carried = set()
        ingest.exchange_lines(s, {'conversation_id': 'c4', 'subject': '2027 Budgets', 'sent_at': None}, seen=carried)
        self.assertIn('Any word on this?', carried)
        quoting = 'Sending it today.\n\nFrom: Barnes <m@northwind.example>\nSent: Monday\n\n' + old
        self.assertNotIn('depreciation tab', triage.sender_body(quoting, known=carried)[0])
        self.assertIn('depreciation tab', triage.sender_body(quoting)[0])

        tight = set()
        ingest.exchange_lines(s, {'conversation_id': 'c4', 'subject': '2027 Budgets', 'sent_at': None},
                              budget=30, seen=tight)
        self.assertNotIn(triage._norm_line(old), tight, 'a message the budget dropped is not "already said"')

    def test_the_hand_made_task_carries_the_ask_not_the_chain(self):
        from taskuary import ingest
        out = ingest.own_ask({'Subject': 'RE: 2027 Budgets', 'BodyText': MAIL, 'OwnText': ASK})
        self.assertIn('link on the 2027 budgets', out)
        self.assertNotIn('depreciation tab', out)


if __name__ == '__main__':
    unittest.main()
