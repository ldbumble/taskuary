""""Remove the urgent tag" and "once I hand off, the task should close".

Two things the funnel asserted on its own. Priority was a keyword scan, and it matched bare
substrings - so 'down' hit "do not DOWNload attachments", the banner every piece of external
mail carries, and ordinary vendor mail arrived urgent. A priority that lands on every third
task ranks nothing.

And handing a task to a person sent the forward, wrote the note, and left the card open on
'needs you' - asking the owner to decide again about work they had just given away.
"""
import unittest

from taskuary.routing import draft_task_fields

BANNER = ('This email was sent from outside the organisation. ** Do not click links or download '
          'attachments unless you know the content is safe. **\n\nHello Alex,\n\n'
          'Our Docusign is still pending.\n\nThank you,\nAnna')


class PriorityIsNotGuessedTests(unittest.TestCase):
    def test_the_external_mail_banner_is_not_an_emergency(self):
        """The exact mail that came in urgent: 'download' contains 'down'."""
        self.assertEqual(draft_task_fields({'subject': 'RE: Summit Bank', 'body': BANNER})['priority'], 'regular')

    def test_the_word_urgent_in_the_body_is_not_a_priority(self):
        """Senders call their own mail urgent constantly; that is their judgement, not yours."""
        for body in ['This is urgent, please handle today.', 'Need this ASAP.',
                     'The site is down.', 'Please action immediately.']:
            self.assertEqual(draft_task_fields({'subject': 's', 'body': body})['priority'], 'regular', body)

    def test_a_rule_is_what_makes_a_task_urgent(self):
        f = draft_task_fields({'subject': 'RE: Summit Bank', 'body': BANNER}, urgent=True)
        self.assertEqual(f['priority'], 'urgent')

    def test_urgency_does_not_disturb_the_rest_of_the_draft(self):
        a = draft_task_fields({'subject': 'export is broken', 'body': 'the nightly deploy failed'})
        b = draft_task_fields({'subject': 'export is broken', 'body': 'the nightly deploy failed'}, urgent=True)
        self.assertEqual((a['title'], a['summary'], a['kind']), (b['title'], b['summary'], b['kind']))
        self.assertEqual(a['kind'], 'task')             # a kind nobody named is the owner's list (2026-09-23; was general, PW-067)


class EscalateIsTheUrgencyRuleTests(unittest.TestCase):
    """'escalate' sat in the policy precedence, read by nobody. It is the knob."""
    def _ingested(self, policies):
        from taskuary import ingest
        from taskuary.store import MemoryStore
        s = MemoryStore()
        for p in policies: s.save_policy(p, 'owner')
        out = ingest.ingest_message(s, {'external_id': 'e1', 'channel': 'email',
                                        'from_email': 'anna@valley.example', 'subject': 'Docusign',
                                        'body': 'Please add the facility column.'},
                                    llm=lambda sy, u, images=None: '{"intent": "task", "why": "a change was asked for"}')
        return s, out

    def test_no_rule_means_normal(self):
        s, out = self._ingested([])
        self.assertEqual(s.get_task(out['task_id'])['Priority'], 'regular')

    def test_an_escalate_rule_on_the_sender_marks_it_urgent(self):
        s, out = self._ingested([{'Name': 'the bank', 'Kind': 'sender', 'Pattern': 'anna@valley.example',
                                  'Action': 'escalate', 'Reason': 'they only write when it matters'}])
        self.assertEqual(s.get_task(out['task_id'])['Priority'], 'urgent')

    def test_a_rule_on_somebody_else_does_not(self):
        s, out = self._ingested([{'Name': 'someone else', 'Kind': 'sender', 'Pattern': 'other@x.example',
                                  'Action': 'escalate', 'Reason': 'r'}])
        self.assertEqual(s.get_task(out['task_id'])['Priority'], 'regular')


class HandoffForwardsOnlyTests(unittest.TestCase):
    """Through the real endpoint: the send is faked, everything after it is not."""
    def test_handing_it_to_a_person_forwards_and_leaves_it_open_waiting_on_them(self):
        from unittest import mock
        from fastapi.testclient import TestClient
        from taskuary import server
        s = server.store
        tid = s.create_task({'Title': 'Docusign from Valley', 'Kind': 'reply', 'Status': 'waiting'}, 'router')
        rid = s.add_review({'TaskId': tid, 'Kind': 'reply', 'DraftText': 'here is a draft', 'Status': 'pending'})
        self.assertIn(rid, [r['ReviewId'] for r in s.list_reviews('pending')])

        c = TestClient(server.app)
        with mock.patch('taskuary.capabilities.can_send', return_value=True), mock.patch('taskuary.outbound.can_reply', return_value=True):
            r = c.post(f'/api/tasks/{tid}/handoff', json={'to': '15551230000@s.whatsapp.net', 'channel': 'whatsapp',
                                                          'text': 'Can you get someone to sign the form?'})
            self.assertEqual(r.status_code, 200)
            with mock.patch('taskuary.outbound.send_out', return_value={'channel': 'whatsapp', 'to': ['15551230000@s.whatsapp.net']}):
                self.assertTrue(c.post(f"/api/reviews/{r.json()['review']}/decide", json={'verb': 'approve'}).json().get('ok'))

        t = s.get_task(tid)
        self.assertEqual(t['Status'], 'waiting')              # forward only (2026-10-18): Mark done is the owner's own step
        self.assertFalse(t['ClosedAt'])
        self.assertEqual(s.get_review(rid)['Status'], 'pending')          # nothing else is decided for them
        # the forward is on the record, as every send its card made
        self.assertTrue(any('15551230000@s.whatsapp.net' in (m['Body'] or '') and m['Body'].startswith('Sent') for m in s.list_comments(tid)))


if __name__ == '__main__':
    unittest.main()
