"""Email replies default to Reply all with an editable, persisted envelope, and carry the owner's signature once (PW-063 to PW-066).

A reply went to the sender alone, with a CC the owner could add at the last click, and the
signature was whatever the model chose to write. Now an email draft is pinned to a recipient
envelope when it is written - Reply all by default: the sender (or the Reply-To), the original To
and CC participants, the sending mailbox's own addresses excluded, deduplicated, never a BCC - the
owner can switch to Reply to or edit To/CC, approval sends exactly the envelope reviewed, and the
owner's email signature is applied once when a draft is written - visible before approval, never on a
hand edit, never at send time, never on chat, never twice.
"""
import json, unittest
from unittest import mock
from fastapi.testclient import TestClient

from taskuary import events, outbound, responder, server, verdicts
from taskuary.store import MemoryStore

STYLE = '## Reply style\n\n- Two sentences, answer first.\n- Sign off: "Best,\nAlex Doyle\nNorthwind Trading"\n'


def store():
    s = MemoryStore()
    s.set_setting('owner_email', 'alex@northwind.example', 't')
    s.save_doc('style', STYLE, 'owner')
    s.set_setting('email_signature', 'Best,\nAlex Doyle\nNorthwind Trading', 'owner')     # his signature's one home (r10)
    return s


def mail(s, tid=None, to=('alex@northwind.example', 'sam@vendor.example'), cc=('pat@vendor.example', 'Alex@Northwind.example'), meta=None, ext='m1'):
    return s.add_message({'TaskId': tid, 'ExternalId': ext, 'ConversationId': 'AAQk-x', 'Channel': 'email', 'SourceName': 'alex@northwind.example',
                          'Subject': 'August export', 'FromName': 'Dana', 'FromEmail': 'dana@vendor.example', 'SentAt': '2026-09-06 09:00:00',
                          'BodyText': 'Could you send the August export?', 'Status': 'routed',
                          'RecipientsJson': json.dumps({'to': list(to), 'cc': list(cc)}), 'MailMetaJson': json.dumps(meta) if meta else None})


class EnvelopeTests(unittest.TestCase):
    def test_reply_all_is_the_default_and_excludes_the_mailbox_deduplicates_and_never_bccs(self):
        s = store(); mid = mail(s)
        env = outbound.reply_envelope(s, s.get_message(mid))
        self.assertEqual(env['mode'], 'reply_all')
        self.assertEqual(env['to'], ['dana@vendor.example', 'sam@vendor.example'])
        self.assertEqual(env['cc'], ['pat@vendor.example'])
        self.assertNotIn('bcc', env)

    def test_reply_to_is_the_sender_or_the_reply_to_header(self):
        s = store(); mid = mail(s, meta={'reply_to': 'helpdesk@vendor.example'})
        env = outbound.reply_envelope(s, s.get_message(mid), mode='reply_to')
        self.assertEqual((env['to'], env['cc']), (['helpdesk@vendor.example'], []))
        env_all = outbound.reply_envelope(s, s.get_message(mid))
        self.assertEqual(env_all['to'][0], 'helpdesk@vendor.example'); self.assertNotIn('dana@vendor.example', env_all['to'])

    def test_a_chat_message_has_no_envelope(self):
        s = store()
        mid = s.add_message({'ExternalId': 't1', 'ConversationId': 'teams:x', 'Channel': 'teams', 'SourceName': 'Robin', 'Subject': 'chat',
                             'FromName': 'Robin', 'SentAt': '2026-09-06 09:00:00', 'BodyText': 'hi', 'Status': 'routed'})
        self.assertIsNone(outbound.reply_envelope(s, s.get_message(mid)))


class PinnedAndSentTests(unittest.TestCase):
    def thread(self):
        s = store()
        tid = s.create_task({'Title': 'August export', 'Kind': 'reply', 'Status': 'open', 'Priority': 'normal', 'Source': 'email'}, 'router')
        mid = mail(s, tid)
        rid = s.add_review({'TaskId': tid, 'MessageId': mid, 'Kind': 'draft', 'Status': 'pending', 'Reason': 'needs a reply'})
        return s, tid, mid, rid

    def test_the_draft_is_pinned_to_its_envelope_and_approval_sends_exactly_that(self):
        s, tid, mid, rid = self.thread()
        responder.draft_for_review(s, tid, rid, llm=lambda *a, **k: 'Here it is.')
        env = json.loads(s.get_review(rid)['Deliver'])
        self.assertEqual((env['kind'], env['mode'], env['to'], env['cc']), ('reply', 'reply_all', ['dana@vendor.example', 'sam@vendor.example'], ['pat@vendor.example']))
        sent = {}
        with mock.patch.object(outbound, 'reply_to_message', side_effect=lambda st, m, body, to=None, cc=None, attachments=None: sent.update(to=to, cc=cc, body=body) or {'channel': 'email', 'to': to, 'cc': cc}):
            out = verdicts.decide(s, s.get_review(rid), 'approve')
        self.assertTrue(out['ok']); self.assertEqual((sent['to'], sent['cc']), (env['to'], env['cc']))

    def test_the_owner_edits_the_envelope_and_approval_sends_the_edited_one(self):
        s, tid, mid, rid = self.thread()
        responder.draft_for_review(s, tid, rid, llm=lambda *a, **k: 'Here it is.')
        with mock.patch.object(server, 'store', s):
            c = TestClient(server.app)
            r = c.put(f'/api/reviews/{rid}/envelope', json={'mode': 'reply_to'}).json()
            self.assertEqual((r['to'], r['cc']), (['dana@vendor.example'], []))
            r2 = c.put(f'/api/reviews/{rid}/envelope', json={'to': ['dana@vendor.example', 'boss@vendor.example'], 'cc': ['me@elsewhere.example', 'me@elsewhere.example']}).json()
            self.assertEqual((r2['to'], r2['cc']), (['dana@vendor.example', 'boss@vendor.example'], ['me@elsewhere.example']))
        sent = {}
        with mock.patch.object(outbound, 'reply_to_message', side_effect=lambda st, m, body, to=None, cc=None, attachments=None: sent.update(to=to, cc=cc) or {'channel': 'email', 'to': to, 'cc': cc}):
            verdicts.decide(s, s.get_review(rid), 'approve')
        self.assertEqual((sent['to'], sent['cc']), (['dana@vendor.example', 'boss@vendor.example'], ['me@elsewhere.example']))

    def test_a_to_saved_back_with_its_name_keeps_the_address(self):
        # the To line wears "Dana Ruiz <dana@…>" (replyDelivery.deliveryTo); saved back as it stood it was kept as the address
        s, tid, mid, rid = self.thread()
        responder.draft_for_review(s, tid, rid, llm=lambda *a, **k: 'Here it is.')
        with mock.patch.object(server, 'store', s):
            r = TestClient(server.app).put(f'/api/reviews/{rid}/envelope', json={'to': ['Dana Ruiz <Dana@vendor.example>', 'boss@vendor.example']}).json()
        self.assertEqual(r['to'], ['dana@vendor.example', 'boss@vendor.example'])

    def test_the_approved_text_leaves_exactly_as_reviewed(self):
        s, tid, mid, rid = self.thread()
        responder.draft_for_review(s, tid, rid, llm=lambda *a, **k: 'Here it is.')
        sent = {}
        with mock.patch.object(outbound, 'reply_to_message', side_effect=lambda st, m, body, to=None, cc=None, attachments=None: sent.update(body=body) or {'channel': 'email', 'to': to, 'cc': cc}):
            verdicts.decide(s, s.get_review(rid), 'edit', 'Attached - the numbers are final.\n\nBest,\nAlex Doyle\nNorthwind Trading')
        self.assertEqual(sent['body'], 'Attached - the numbers are final.\n\nBest,\nAlex Doyle\nNorthwind Trading')


class PerConnectorEnvelopeTests(unittest.TestCase):
    """PW-066: the approved envelope has to survive the LAST hop too. Both senders are exercised down
    to the transport - the SMTP conversation and the Graph request body - because "to" and "cc" are
    two different shapes there, and a cc that only reaches the header is delivered to nobody."""
    def thread(self, ext):
        s = store()
        tid = s.create_task({'Title': 'August export', 'Kind': 'reply', 'Status': 'open', 'Priority': 'normal', 'Source': 'email'}, 'router')
        mid = mail(s, tid, ext=ext)
        rid = s.add_review({'TaskId': tid, 'MessageId': mid, 'Kind': 'draft', 'Status': 'pending', 'Reason': 'needs a reply'})
        responder.draft_for_review(s, tid, rid, llm=lambda *a, **k: 'Here it is.')
        return s, s.get_message(mid), json.loads(s.get_review(rid)['Deliver'])

    def test_the_imap_mailbox_puts_the_envelope_on_the_headers_and_in_the_smtp_conversation(self):
        s, msg, env = self.thread('imap:99')
        s.save_connector({'Type': 'imap', 'Name': 'Work mail', 'Active': 1, 'Secret': 'app-password',
                          'ConfigJson': json.dumps({'address': 'alex@northwind.example', 'imap_host': 'imap.northwind.example',
                                                    'smtp_host': 'smtp.northwind.example'})}, 'owner')
        seen = {}
        class FakeSMTP:
            def __init__(self, host, port, timeout=None): seen.update(host=host, port=port)
            def __enter__(self): return self
            def __exit__(self, *a): return False
            def starttls(self, context=None): pass
            def login(self, user, pw): seen.update(user=user)
            def sendmail(self, frm, rcpt, raw): seen.update(frm=frm, rcpt=list(rcpt), raw=raw)
            sock = None
        with mock.patch('smtplib.SMTP', FakeSMTP), mock.patch('taskuary.imapmail.verify_pin', lambda *a, **k: None):
            out = outbound.reply_to_message(s, msg, 'Here it is.', to=env['to'], cc=env['cc'])
        self.assertEqual((seen['host'], seen['user']), ('smtp.northwind.example', 'alex@northwind.example'))
        self.assertEqual(seen['rcpt'], env['to'] + env['cc'])                    # the envelope, not just the header
        self.assertIn('To: ' + ', '.join(env['to']), seen['raw'])
        self.assertIn('Cc: ' + ', '.join(env['cc']), seen['raw'])
        self.assertIn('In-Reply-To: AAQk-x', seen['raw'])
        self.assertEqual((out['to'], out['cc']), (env['to'], env['cc']))

    def test_a_recipient_the_smtp_server_refused_is_never_said_to_have_got_it(self):
        """The server took the mail for one of two people and refused the other (sendmail's answer): the receipt, the card's envelope and
        its agent read back whom it reached, and say whom it did not and why."""
        s, msg, env = self.thread('imap:99')
        s.save_connector({'Type': 'imap', 'Name': 'Work mail', 'Active': 1, 'Secret': 'app-password',
                          'ConfigJson': json.dumps({'address': 'alex@northwind.example', 'imap_host': 'imap.northwind.example',
                                                    'smtp_host': 'smtp.northwind.example'})}, 'owner')
        class FakeSMTP:
            def __init__(self, *a, **k): pass
            def __enter__(self): return self
            def __exit__(self, *a): return False
            def starttls(self, context=None): pass
            def login(self, user, pw): pass
            def sendmail(self, frm, rcpt, raw): return {'sam@vendor.example': (550, b'5.1.1 no such user')}
            sock = None
        rv = s.get_review(s._one('SELECT MAX(ReviewId) AS n FROM review')['n'])
        with mock.patch('smtplib.SMTP', FakeSMTP), mock.patch('taskuary.imapmail.verify_pin', lambda *a, **k: None):
            out = verdicts._deliver_review(s, rv, 'Here it is.', 'approve', 'owner')
        self.assertTrue(out['ok'])
        self.assertNotIn('sam@vendor.example', out['sent']['to'])
        self.assertEqual(outbound.review_envelope(s, s.get_review(rv['ReviewId']))['to'], ['dana@vendor.example'])
        said = events.fact(s, s.get_review(rv['ReviewId']))           # what its agent is told came of the press (agenttools.card_came)
        self.assertIn('refused sam@vendor.example (550 5.1.1 no such user) - it did not reach that address', said)
        self.assertNotIn('sam@vendor.example,', said)

    def test_the_graph_mailbox_puts_the_envelope_on_the_reply_request(self):
        s, msg, env = self.thread('graph:AAMk-99')
        sent = {}
        class R:
            status_code, text = 202, ''
        with mock.patch.object(outbound, '_graph_token', return_value='tok'),              mock.patch.object(outbound.requests, 'post', side_effect=lambda url, **kw: sent.update(url=url, body=json.loads(kw['data'])) or R()):
            out = outbound.reply_to_message(s, msg, 'Here it is.', to=env['to'], cc=env['cc'])
        self.assertIn('/messages/AAMk-99/reply', sent['url'])
        self.assertEqual([r['emailAddress']['address'] for r in sent['body']['message']['toRecipients']], env['to'])
        self.assertEqual([r['emailAddress']['address'] for r in sent['body']['message']['ccRecipients']], env['cc'])
        self.assertEqual((out['to'], out['cc']), (env['to'], env['cc']))

    def test_a_cc_is_refused_on_a_chat_rather_than_dropped(self):
        s = store()
        mid = s.add_message({'ExternalId': 't9', 'ConversationId': 'teams:19:x', 'Channel': 'teams', 'SourceName': 'Robin',
                             'Subject': 'chat', 'FromName': 'Robin', 'SentAt': '2026-09-06 09:00:00', 'BodyText': 'hi', 'Status': 'routed'})
        with self.assertRaises(RuntimeError) as e:
            outbound.reply_to_message(s, s.get_message(mid), 'ok', cc=['pat@vendor.example'])
        self.assertIn('no cc', str(e.exception))


class SignatureTests(unittest.TestCase):
    def thread(self, channel='email'):
        s = store()
        tid = s.create_task({'Title': 'August export', 'Kind': 'reply', 'Status': 'open', 'Priority': 'normal', 'Source': channel}, 'router')
        mid = mail(s, tid) if channel == 'email' else s.add_message({'TaskId': tid, 'ExternalId': 't1', 'ConversationId': 'teams:x', 'Channel': 'teams',
                                                                      'SourceName': 'Robin', 'Subject': 'chat', 'FromName': 'Robin', 'SentAt': '2026-09-06 09:00:00',
                                                                      'BodyText': 'hi', 'Status': 'routed'})
        rid = s.add_review({'TaskId': tid, 'MessageId': mid, 'Kind': 'draft', 'Status': 'pending', 'Reason': 'needs a reply'})
        return s, tid, mid, rid

    def test_the_signature_comes_from_the_setting_alone(self):
        s = store()
        self.assertEqual(responder.signature_for(s), 'Best,\nAlex Doyle\nNorthwind Trading')
        s.set_setting('email_signature', 'Regards,\nAlex', 'owner')
        self.assertEqual(responder.signature_for(s), 'Regards,\nAlex')
        s.set_setting('email_signature', '', 'owner'); s.set_setting('owner_name', 'Alex Doyle', 'owner')
        self.assertEqual(responder.signature_for(s), 'Alex Doyle', "STYLE.md's sign-off line is no second home")

    def test_a_draft_and_a_redraft_carry_it_once_and_a_hand_edit_stays_as_written(self):
        s, tid, mid, rid = self.thread()
        responder.draft_for_review(s, tid, rid, llm=lambda *a, **k: 'Here it is.')
        text = s.get_review(rid)['DraftText']
        self.assertTrue(text.endswith('Best,\nAlex Doyle\nNorthwind Trading')); self.assertEqual(text.count('Northwind Trading'), 1)
        responder.draft_for_review(s, tid, rid, llm=lambda *a, **k: 'Here it is again.\n\nBest,\nAlex Doyle\nNorthwind Trading')   # the model signed already
        self.assertEqual(s.get_review(rid)['DraftText'].count('Northwind Trading'), 1)
        # the box showed the block, so a hand edit is saved exactly as he left it - never signed again (2026-11-17)
        with mock.patch.object(server, 'store', s):
            r = TestClient(server.app).patch(f'/api/reviews/{rid}', json={'body': 'Attached.\n\nThanks,\nAlex'}).json()
        self.assertEqual(r['draft'], 'Attached.\n\nThanks,\nAlex')

    def test_chat_gets_no_signature(self):
        s, tid, mid, rid = self.thread('teams')
        responder.draft_for_review(s, tid, rid, llm=lambda *a, **k: 'on it')
        self.assertNotIn('Northwind Trading', s.get_review(rid)['DraftText'])


class OneAnswerToWhomTests(unittest.TestCase):
    """WHO A REPLY GOES TO has one answer (outbound.review_envelope): the card sends to the Reply-To, so the agent is told it went there and the
    "already answered" check reads the same address. They read the From address, and his own answer to the Reply-To left the draft standing."""
    def test_the_card_the_agent_and_the_answered_check_name_the_same_people(self):
        from taskuary import channels, continuity, rulebook
        s = store(); tid = s.create_task({'Title': 'August export', 'Kind': 'reply', 'Status': 'open'}, 'owner')
        mid = s.add_message({'TaskId': tid, 'ExternalId': 'e1', 'ConversationId': 'AAQk-e', 'Channel': 'email', 'SourceName': 'alex@northwind.example',
                             'Subject': 'August export', 'FromName': 'Erin Blake', 'FromEmail': 'erin@vendor.example', 'SentAt': '2026-11-18 09:00:00',
                             'BodyText': 'Could you send the August export?', 'Status': 'routed',
                             'RecipientsJson': json.dumps({'to': ['alex@northwind.example']}), 'MailMetaJson': json.dumps({'reply_to': ['billing@vendor.example']})})
        rid = s.add_review({'TaskId': tid, 'MessageId': mid, 'Kind': 'draft', 'Status': 'pending', 'DraftText': 'Attached.'})
        rv = s.get_review(rid)
        card = set(rulebook.recipients(s, rv))
        self.assertEqual(card, {'billing@vendor.example'})
        self.assertEqual(continuity.addressees(s, rv), card)
        self.assertEqual(continuity.sent_to(s, rv), 'billing@vendor.example')
        # his own answer, sent from Outlook to where she asked to be answered, answers the draft
        his = {'ConversationId': 'AAQk-e', 'SentAt': '2026-11-18 10:00:00', 'RecipientsJson': json.dumps({'to': ['billing@vendor.example']})}
        self.assertEqual([r['ReviewId'] for r in channels.answered_drafts(s, tid, his)], [rid])


if __name__ == '__main__':
    unittest.main()
