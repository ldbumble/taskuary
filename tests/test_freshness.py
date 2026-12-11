"""Mandatory freshness: a draft knows what it read, a send rechecks it, and email is refreshed like chat (PW-048, PW-049, PW-054, PW-055).

A draft used to be labelled with the newest message queried AFTER the model finished - a line
that landed during generation was called "seen"; the source-refresh gate before an answer, a
draft or a send skipped email altogether; the reply writer read the last six messages cut at
4,000 characters each. Now the draft is pinned to the exact inbound message and message-set
revision it was written against, before the model runs, and is marked stale when the thread moves
during generation; a verdict rechecks that revision wherever it lands (the Review button or the
phone road) and refuses a stale draft instead of sending yesterday's wording; the refresh gate
covers email through its connector; and the writer reads the assembled, budgeted conversation.
"""
import json, unittest
from datetime import datetime, timedelta
from unittest import mock

from taskuary import operations, server, verdicts
from taskuary.store import MemoryStore


def stamp(seconds=0): return (datetime.now() + timedelta(seconds=seconds)).strftime('%Y-%m-%d %H:%M:%S')


def thread(channel='email', source='me@northwind.example'):
    s = MemoryStore()
    tid = s.create_task({'Title': 'August export', 'Kind': 'reply', 'Status': 'open', 'Priority': 'normal', 'Source': channel}, 'router')
    first = s.add_message({'TaskId': tid, 'ExternalId': 'm:first', 'ConversationId': 'AAQk-exp', 'Channel': channel, 'SourceName': source,
                           'Subject': 'August export', 'FromName': 'Dana', 'FromEmail': 'dana@vendor.example', 'SentAt': stamp(-60),
                           'BodyText': 'Could you send me the August export? The earlier note mentioned the marmoset figure.', 'Status': 'routed'})
    rid = s.add_review({'TaskId': tid, 'MessageId': first, 'Kind': 'draft', 'Status': 'pending', 'Reason': 'needs a reply'})
    return s, tid, first, rid


def later(s, tid, text='Never mind - Priya sent it.', channel='email', source='me@northwind.example'):
    return s.add_message({'TaskId': tid, 'ExternalId': f'm:{text[:8]}', 'ConversationId': 'AAQk-exp', 'Channel': channel, 'SourceName': source,
                          'Subject': 'August export', 'FromName': 'Dana', 'FromEmail': 'dana@vendor.example', 'SentAt': stamp(), 'BodyText': text, 'Status': 'routed'})


class SendRechecksTests(unittest.TestCase):
    def test_a_stale_draft_is_refused_wherever_the_verdict_lands(self):
        s, tid, first, rid = thread()
        s.update_review_draft(rid, 'Here it is.', None); s.pin_review_context(rid, first, operations.message_revision(s, tid))
        later(s, tid)                                                            # the thread moved after the draft
        with mock.patch('taskuary.outbound.reply_to_message') as send:
            out = verdicts.decide(s, s.get_review(rid), 'approve')               # the phone road: no HTTP gate in front of it
        self.assertEqual((out['ok'], out.get('stale'), send.called), (False, True, False))
        self.assertEqual(s.get_review(rid)['Status'], 'pending')
        self.assertIn('redraft', out['send_error'].lower())


    def test_a_marked_stale_draft_is_refused_even_before_a_recheck(self):
        s, tid, first, rid = thread()
        s.update_review_draft(rid, 'old words', None); s.pin_review_context(rid, first, operations.message_revision(s, tid)); s.mark_review_stale(rid)
        with mock.patch('taskuary.outbound.reply_to_message') as send:
            out = verdicts.decide(s, s.get_review(rid), 'approve')
        self.assertEqual((out['ok'], out.get('stale'), send.called), (False, True, False))

    def test_the_review_button_reports_the_stale_verdict_the_same_way(self):
        from fastapi.testclient import TestClient
        s, tid, first, rid = thread()
        s.update_review_draft(rid, 'Here it is.', None); s.pin_review_context(rid, first, operations.message_revision(s, tid))
        s.mark_review_stale(rid)
        with mock.patch.object(server, 'store', s), mock.patch('taskuary.outbound.reply_to_message') as send:
            data = TestClient(server.app).post(f'/api/reviews/{rid}/decide', json={'verb': 'approve', 'final_text': 'Here it is.'}).json()
        self.assertEqual((data['ok'], data['stale'], send.called), (False, True, False))


class EmailRefreshTests(unittest.TestCase):
    def test_the_refresh_gate_reads_the_mailbox_through_its_connector_before_acting(self):
        s, tid, first, _rid = thread()
        o = s.get_connector_by_type('outlook')
        s.save_connector({'ConnectorId': o['ConnectorId'], 'Active': 1, 'ConfigJson': json.dumps({'tenant_id': 'T', 'client_id': 'C'}), 'Secret': 'S'}, 't')
        s.save_source({'Channel': 'email', 'Address': 'me@northwind.example', 'ConnectorId': o['ConnectorId'], 'Active': 1, 'ConfigJson': '{}'}, 't')
        with mock.patch.object(server, 'store', s), \
             mock.patch.object(server, '_poll_reports', side_effect=lambda *a, **k: (later(s, tid) and 1)) as poll:
            got = server._refresh_chat_context(task_id=tid, message_id=first)
        self.assertTrue(got['polled']); self.assertTrue(got['newer']); self.assertEqual(got['channel'], 'email')
        self.assertEqual(poll.call_args.kwargs['only'], ['outlook']); self.assertTrue(poll.call_args.kwargs['wait'])

    def test_a_mailbox_with_no_active_connector_is_left_alone_and_said_so(self):
        s, tid, first, _rid = thread()
        with mock.patch.object(server, 'store', s), mock.patch.object(server, '_poll_reports') as poll:
            got = server._refresh_chat_context(task_id=tid, message_id=first)
        poll.assert_not_called(); self.assertFalse(got['polled']); self.assertFalse(got['newer'])


if __name__ == '__main__':
    unittest.main()


def test_a_draft_written_after_a_second_persons_mail_is_not_behind_the_thread():
    """The card audit, 2026-11-22 (C1): the rail called a draft stale whenever the newest mail on the task was not the card's - Gail's mail
    that came BEFORE the draft of Erin's reply marked it so, and the Advisor was told "do not recommend approving it" over a card with Send
    lit. A draft is behind only where an input nobody heard came after it (store.off_table); otherwise it stands, on every surface."""
    from taskuary import concierge, funnel
    from taskuary.testing import mailbox
    s = mailbox(MemoryStore()); tid = s.create_task({'Title': 'Rota questions', 'Kind': 'reply', 'Status': 'open'}, 'router')
    add = lambda ext, who, at: s.add_message({'TaskId': tid, 'ExternalId': ext, 'ConversationId': ext, 'Channel': 'email', 'FromName': who,
                                              'FromEmail': f"{who.split()[0].lower()}@northwind.example", 'Subject': 'Rota', 'BodyText': 'Can you check the rota?',
                                              'Status': 'routed', 'SentAt': at})
    erin = add('e1', 'Erin Blake', stamp(-600)); gail = add('g1', 'Gail Moreno', stamp(-300))
    rid = s.add_review({'TaskId': tid, 'MessageId': erin, 'Kind': 'draft_reply', 'Status': 'pending', 'Channel': 'email', 'DraftText': 'Hi Erin - checked.'})
    rows = [r for r in s.feed(limit=50, days=3650, ids=[erin, gail]) if r.get('ReviewId') == rid]
    item = next(i for i in funnel.from_feed(s, rows) if i.get('rid') == rid)
    assert not item.get('stale')
    assert 'stale' not in concierge.facts(s, item)
