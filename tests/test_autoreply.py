"""Auto-replies are never triaged (the owner, 2026-09-25: "all auto replies should be ignored period, when it comes to
triage"). An out-of-office answering the owner's reply was triaged, filed onto the urgent task and then spoke for it."""
import email, unittest
from unittest import mock

from taskuary import assistant, autoreply, funnel, ingest
from test_funnel import ago, mail, store


def never(*a, **k): raise AssertionError('an auto-reply reached triage')


def arrive(s, subject, conv='c1', **extra):
    with mock.patch.object(ingest, '_spawn'):
        return ingest.ingest_message(s, {'external_id': f'x:{subject}:{conv}', 'channel': 'email', 'from_email': 'ray@vendor.example',
                                         'from_name': 'Ray Colton', 'conversation_id': conv, 'subject': subject,
                                         'body': 'I am out of the office until Monday.', 'sent_at': ago(0), **extra}, llm=never)


class NeverTriagedTests(unittest.TestCase):
    def test_graphs_headers_mark_it(self):
        """Graph hands the headers over as internetMessageHeaders (channels.MAIL_BODY_SELECT)."""
        from taskuary.channels import _header_marks
        marks = _header_marks({'internetMessageHeaders': [{'name': 'auto-submitted', 'value': 'auto-replied'},
                                                          {'name': 'X-Auto-Response-Suppress', 'value': 'All'}]})
        self.assertTrue(marks['auto_reply'])
        s = store()
        out = arrive(s, 'Automatic reply: August financials', **marks)
        self.assertEqual((out['status'], out['task_id']), (autoreply.STATUS, None))
        self.assertEqual(s.get_message(out['message_id'])['Status'], autoreply.STATUS)
        self.assertEqual(_header_marks({'internetMessageHeaders': [{'name': 'Received', 'value': 'from mx.example'}]}), {})

    def test_a_subject_alone_is_not_the_mark(self):
        """A colleague's "Out of office coverage for Friday - can you take my calls?" is a person asking: triaged.
        The subject prefix decided it before, and the ask was stored as an auto-reply nobody saw (2026-10-11)."""
        s, seen = store(), []
        def llm(system, user, **k): seen.append(user); return '{"intent": "task", "kind": "task", "why": "asks for cover", "title": "Cover calls Friday", "summary": "Ray asks.", "sender_class": "person"}'
        with mock.patch.object(ingest, '_spawn'):
            out = ingest.ingest_message(s, {'external_id': 'x:cover', 'channel': 'email', 'from_email': 'ray@vendor.example',
                                            'from_name': 'Ray Colton', 'conversation_id': 'c9', 'sent_at': ago(0),
                                            'subject': 'Out of office coverage for Friday - can you take my calls?',
                                            'body': 'I am out Friday. Can you cover my calls?'}, llm=llm)
        self.assertNotEqual(out['status'], autoreply.STATUS)
        self.assertTrue(seen, 'the model read it')
        self.assertFalse(autoreply.is_auto({'Subject': 'Automatic reply: Budget'}))

    def test_the_rfc_3834_header_where_the_connector_has_it(self):
        s = store()
        out = arrive(s, 'Re: August financials', auto_reply=True)       # imapmail sets it from the headers
        self.assertEqual(out['status'], autoreply.STATUS)
        raw = email.message_from_string('Auto-Submitted: auto-replied\nSubject: Re: hi\n\nbody')
        self.assertTrue(autoreply.from_headers(raw))
        self.assertFalse(autoreply.from_headers(email.message_from_string('Auto-Submitted: no\nSubject: hi\n\nbody')))
        self.assertTrue(autoreply.from_headers(email.message_from_string('Precedence: auto_reply\n\nx')))

    def test_a_bounce_goes_back_to_the_task_that_sent_the_mail_and_its_agent_hears_it(self):
        """Two bounces of a letter a task had sent sat on no task as automatic replies, and nobody on it knew (the owner, 2026-12-29)."""
        from taskuary.channels import _header_marks
        for mark in ({'name': 'Content-Type', 'value': 'multipart/report; report-type=delivery-status; boundary="x"'},
                     {'name': 'X-MS-Exchange-Message-Is-Ndr', 'value': ''}):
            marks = _header_marks({'internetMessageHeaders': [{'name': 'Auto-Submitted', 'value': 'auto-replied'}, mark]})
            for status in ('open', 'done'):
                s = store()
                t = s.create_task({'Title': 'Send the November financials', 'Kind': 'general', 'Status': status}, 'triage')
                mail(s, 'November financials', who='Alex Doyle', email='alex@northwind.example', hours=1, tid=t, conv='c1')
                with mock.patch.object(ingest, 'thread_moved', return_value=True) as heard:
                    out = arrive(s, 'Undeliverable: November financials', **marks)
                self.assertEqual((out['status'], out['task_id']), ('attached', t), (mark, status))
                self.assertEqual(s.get_message(out['message_id'])['Status'], 'routed'); heard.assert_called_once()
                self.assertNotIn(s.get_task(t)['Status'], ('done', 'dropped')); self.assertEqual(s.get_task(t)['Title'], 'Send the November financials')

    def test_a_bounce_of_a_mail_sent_from_an_fyi_is_on_that_fyi(self):
        s = store()
        mail(s, 'Office closed Friday', who='Erin Blake', email='erin@northwind.example', hours=2, conv='c5')
        s.add_message({'ExternalId': 'sent:9', 'ConversationId': 'c5', 'Channel': 'email', 'Subject': 'Re: Office closed Friday', 'FromName': 'You',
                       'BodyText': 'Thanks, noted.', 'Status': 'context', 'Direction': 'out', 'SentAt': ago(1)})
        out = arrive(s, 'Undeliverable: Office closed Friday', conv='c5', auto_reply=True, bounce=True)
        self.assertEqual((out['status'], out['task_id'], s.get_message(out['message_id'])['ConversationId']), ('filed', None, 'c5'))
        self.assertEqual(arrive(s, 'Undeliverable: Hello', conv='c77', auto_reply=True, bounce=True)['status'], autoreply.STATUS, 'of nothing sent here')

    def test_an_imap_bounce_names_the_mail_it_hands_back(self):
        from taskuary.imapmail import ancestry, protocol_marks
        raw = ('Auto-Submitted: auto-replied\nContent-Type: multipart/report; report-type=delivery-status; boundary="b"\n\n--b\nContent-Type: text/plain\n\n'
               'Mailbox full\n--b\nContent-Type: {}\n\nMessage-ID: <sent-1@northwind.example>\nSubject: Hi\n\nHello\n--b--\n')
        for kind in ('message/rfc822', 'text/rfc822-headers'):
            m = email.message_from_string(raw.format(kind))
            self.assertEqual(ancestry(m), ['<sent-1@northwind.example>'], kind); self.assertTrue(protocol_marks(m)['bounce'])
        self.assertNotIn('bounce', protocol_marks(email.message_from_string('Auto-Submitted: auto-replied\nSubject: Away\n\nhi')))

    def test_it_never_joins_the_task_it_answers(self):
        s = store()
        t = s.create_task({'Title': 'Send the August financials', 'Kind': 'task', 'Status': 'open', 'Priority': 'urgent'}, 'triage')
        mail(s, 'August financials', who='Paula Vance', email='paula@vendor.example', hours=1, tid=t, conv='c1')
        out = arrive(s, 'Automatic reply: August financials', conv='c1', auto_reply=True)
        self.assertIsNone(out['task_id'])
        self.assertEqual([m['Subject'] for m in s.list_messages(t)], ['August financials'])

    def test_the_advisor_still_knows_who_is_away(self):
        s = store()
        arrive(s, 'Automatic reply: Budget', auto_reply=True)
        self.assertIn('ray@vendor.example', assistant.ooo(s))


class NeverSpeaksForACardTests(unittest.TestCase):
    def test_one_already_filed_on_a_task_does_not_speak_for_it(self):
        """The auto-reply that was already on the owner's task before this shipped."""
        from taskuary import processing_unread
        s = store()
        t = s.create_task({'Title': 'Send the August financials', 'Kind': 'task', 'Status': 'open'}, 'triage')
        ask = mail(s, 'August financials', who='Paula Vance', email='paula@vendor.example', hours=2, tid=t, conv='c1')
        s.add_route(ask, t, 'route', 1.0, 'triage: task', [], 'triage')
        ooo = mail(s, 'Automatic reply: August financials', who='Ray Colton', email='ray@vendor.example', hours=0, tid=t, conv='c1',
                   status=autoreply.STATUS)
        s.reconcile_processing_membership(fixed_now=ago(0)); funnel.invalidate()
        with mock.patch('taskuary.terminal.live_sessions', return_value=[]):
            card = [i for i in processing_unread.build(s, live_state=[], include_read=True)['items'] if i.get('tid') == t]
        self.assertEqual([c.get('mid') for c in card], [ask])
        self.assertNotEqual(card[0].get('mid'), ooo)


if __name__ == '__main__': unittest.main()
