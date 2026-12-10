"""Approval is interrupted when the context materially changed - and only then (PW-239 to PW-241).

A click on Approve sent whatever the draft said, or was refused with a line of text. Now a material
change - a new inbound message on the thread, a triage update that rewrote the task - stops the
click with an interruption the owner can act on: the new message and the triage change are shown,
the owner's own edited text is kept on the card, nothing is written in its place and the card
needs a fresh yes. An unrelated arrival - an FYI triage filed with nothing to do - does not stop
anything: invalidation follows the draft's pinned context revision and the material state of the
thread, never a polling timestamp. A reply the owner sent outside is the missing verdict: the draft
is superseded and the click says so.
"""
import unittest
from unittest import mock

from fastapi.testclient import TestClient

from taskuary import channels, operations, server, verdicts
from taskuary.store import MemoryStore


def thread(s):
    tid = s.create_task({'Title': 'August export', 'Kind': 'reply', 'Status': 'open', 'Source': 'email'}, 'router')
    first = s.add_message({'TaskId': tid, 'ExternalId': 'm1', 'ConversationId': 'AAQk-x', 'Channel': 'email', 'SourceName': 'me@northwind.example',
                           'Subject': 'August export', 'FromName': 'Dana', 'FromEmail': 'dana@vendor.example', 'SentAt': '2026-09-06 09:00:00',
                           'BodyText': 'Could you send the August export?', 'Status': 'routed'})
    rid = s.add_review({'TaskId': tid, 'MessageId': first, 'Kind': 'draft', 'Status': 'pending', 'DraftText': 'Here it is.', 'Reason': 'needs a reply'})
    s.pin_review_context(rid, first, operations.message_revision(s, tid))
    return tid, first, rid


def arrives(s, tid, status='routed', body='Actually - September too, please.', at='2026-09-06 10:30:00'):
    return s.add_message({'TaskId': tid, 'ExternalId': f'm-{at}', 'ConversationId': 'AAQk-x', 'Channel': 'email', 'SourceName': 'me@northwind.example',
                          'Subject': 'RE: August export', 'FromName': 'Dana', 'FromEmail': 'dana@vendor.example', 'SentAt': at, 'BodyText': body, 'Status': status})


SENT = {'channel': 'email', 'to': ['dana@vendor.example'], 'cc': []}


class InterruptTests(unittest.TestCase):
    def approve(self, s, rid, text):
        with mock.patch.object(server, 'store', s), mock.patch('taskuary.responder.draft_reply', return_value='Both months are attached.'), \
             mock.patch('taskuary.outbound.reply_to_message', return_value=SENT) as send:
            data = TestClient(server.app).post(f'/api/reviews/{rid}/decide', json={'verb': 'approve', 'final_text': text, 'note': None}).json()
        return data, send

    def test_a_material_new_message_stops_the_click_and_no_side_model_writes_in_its_place(self):
        """The plan check, 2026-12-10: the press on a reply the thread had moved under called a model to redraft it, its errors swallowed -
        a second voice inside his press. It answers what changed from the store alone, sends nothing and writes nothing: the draft, the
        message it answers and his own words stand, and what is written for what arrived is a new card."""
        s = MemoryStore(); tid, first, rid = thread(s)
        later = arrives(s, tid)
        with mock.patch('taskuary.responder.draft_for_review', side_effect=AssertionError('a side model drafted inside his press')), \
             mock.patch('taskuary.responder.draft_for_message', side_effect=AssertionError('a side model drafted inside his press')):
            data, send = self.approve(s, rid, 'Here it is - my edited version.')
        self.assertFalse(data['ok']); self.assertTrue(data['stale']); send.assert_not_called()
        self.assertIn('Nothing was sent', data['send_error']); self.assertIn('Your words are kept', data['send_error'])
        self.assertEqual(data['latest']['MessageId'], later); self.assertIn('September too', data['latest']['preview'])   # what changed, from the store
        self.assertNotIn('draft', data); self.assertNotIn('interrupt', data)
        rv = s.get_review(rid)
        self.assertEqual((rv['Status'], rv['MessageId'], rv['DraftText']), ('pending', first, 'Here it is.'), 'nothing was written over the card')
        data2, send2 = self.approve(s, rid, None)                    # ...and his next press, what arrived shown, sends his own words
        self.assertTrue(data2['ok'], data2); send2.assert_called_once(); self.assertEqual(s.get_review(rid)['FinalText'], 'Here it is - my edited version.')

    def test_on_a_task_an_agent_worked_nothing_is_rewritten_and_the_agent_is_never_told_he_pressed_redraft(self):
        """The owner, 2026-11-27: "side model should never work in agent canvas". On a task its agent worked, Send after a new message
        rewrote nothing of the agent's only when the agent had written it; a draft it had not written was handed to it as "The owner pressed
        Redraft" - a press he never made. Nothing is rewritten on such a task, and (the owner, 2026-12-03: what comes in while a card waits
        is by the box, he has seen it) his press sends what the card showed - his own words on it. The agent hears what arrived once."""
        from taskuary import general
        s = MemoryStore(); tid, first, rid = thread(s)
        s.add_comment(tid, 'assistant', general.ASSISTANT_TYPE, 'I found the August export.')
        arrives(s, tid)
        with mock.patch.object(general, 'to_agent', return_value='told') as told, \
             mock.patch('taskuary.responder.draft_for_review', side_effect=AssertionError('a side model rewrote the agent\'s card')):
            data, send = self.approve(s, rid, 'Here it is - my edited version.')
        self.assertTrue(data['ok'], data); send.assert_called_once()
        self.assertEqual(s.get_review(rid)['FinalText'], 'Here it is - my edited version.', 'his words are what went')
        self.assertFalse(s._rows("SELECT 1 FROM audit WHERE Action='redraft_asked'"))
        self.assertFalse([c for c in told.call_args_list if 'Redraft' in str(c)], 'the agent is never told of a press he did not make')

    def test_an_fyi_filed_with_nothing_to_do_does_not_interrupt(self):
        s = MemoryStore(); tid, first, rid = thread(s)
        arrives(s, tid, status='filed', body='FYI - the vendor newsletter.')
        data, send = self.approve(s, rid, 'Here it is.')
        self.assertTrue(data['ok'], data); send.assert_called_once(); self.assertNotIn('interrupt', data)     # ...the answer named when it fails (Windows CI, once)

    def test_a_change_while_approval_is_open_is_caught_by_the_pinned_revision_not_a_flag(self):
        s = MemoryStore(); tid, first, rid = thread(s)
        arrives(s, tid)                                                                   # Stale flag never set: nobody marked it
        self.assertEqual(s.get_review(rid)['Stale'], 0)
        with mock.patch('taskuary.outbound.reply_to_message', return_value=SENT) as send:
            out = verdicts.decide(s, s.get_review(rid), 'approve', 'Here it is.')
        self.assertEqual((out['ok'], out.get('stale')), (False, True)); send.assert_not_called()

    def test_the_previous_approval_is_never_applied_to_a_thread_that_moved_again(self):
        s = MemoryStore(); tid, first, rid = thread(s)
        arrives(s, tid)
        data, _ = self.approve(s, rid, 'Here it is.')
        self.assertTrue(data['stale'])
        arrives(s, tid, body='And October.', at='2026-09-06 10:45:00')                     # it moved again before the second look
        data2, send = self.approve(s, rid, 'Here it is.')
        self.assertTrue(data2['stale']); send.assert_not_called(); self.assertIn('And October', data2['latest']['preview'])
        data3, send3 = self.approve(s, rid, 'Here it is.')                                 # what he has now seen all of goes out, as shown
        self.assertTrue(data3['ok']); send3.assert_called_once()

    def test_the_reviewed_draft_goes_out_on_a_machine_whose_clock_moves_between_presses(self):
        """The same three presses where each stamp lands a second after the last (Windows CI, 2026-11-25): a press's audit Id was freed and
        taken by the next press, and its line was refused as the first one's record changed - the Send stood unsent."""
        import itertools
        from datetime import datetime, timedelta
        tick = itertools.count()
        with mock.patch('taskuary.store._now', lambda: str(datetime(2026, 9, 6, 12) + timedelta(seconds=next(tick)))):
            self.test_the_previous_approval_is_never_applied_to_a_thread_that_moved_again()

    def test_a_reply_the_owner_sent_outside_supersedes_the_draft_and_the_click_says_so(self):
        s = MemoryStore(); tid, first, rid = thread(s)
        channels.retire_draft_answered_elsewhere(s, tid, {'ConversationId': 'AAQk-x', 'SentAt': '2026-09-06 11:00:00', 'Channel': 'email', 'BodyText': 'Sent it from Outlook.'})
        self.assertEqual(s.get_review(rid)['Status'], 'superseded')
        data, send = self.approve(s, rid, 'Here it is.')
        # ...refused by the one road a card the chat moved past is, in the sentence its greyed card reads (proposals.passed_why)
        self.assertFalse(data['ok']); self.assertTrue(data.get('passed')); send.assert_not_called()
        self.assertTrue(data['send_error'].startswith('Not sent - '), data)

    def test_the_review_list_marks_stale_by_material_change_only(self):
        s = MemoryStore(); tid, first, rid = thread(s)
        arrives(s, tid, status='filed', body='FYI')
        with mock.patch.object(server, 'store', s):
            rows = TestClient(server.app).get('/api/reviews', params={'status': 'pending'}).json()['data']
        self.assertFalse(rows[0]['Stale'])
        later = arrives(s, tid)
        with mock.patch.object(server, 'store', s):
            rows = TestClient(server.app).get('/api/reviews', params={'status': 'pending'}).json()['data']
        self.assertTrue(rows[0]['Stale']); self.assertEqual(rows[0]['LatestMessageId'], later)


if __name__ == '__main__':
    unittest.main()
