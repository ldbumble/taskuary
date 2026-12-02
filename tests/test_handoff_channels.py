"""Handing a task to a person is one send card, on any channel this install can send on (the owner, 2026-12-02: "Yes, a normal card").

It went out at the drawer's press by its own road - the senders called straight from the endpoint, the task set waiting before anyone knew
it went, a failure only a line on the page. Now his words go up as a card on the task (the letter road his share takes, slots.draft), his
press sends it through verdicts.decide like every card, and what came of it stays on the card. A Teams hand-off with nobody named still goes
back into the chat the task came from.
"""
import json, unittest
from unittest import mock

from fastapi.testclient import TestClient

from taskuary import server

c = TestClient(server.app)
CAN = mock.patch('taskuary.capabilities.can_send', return_value=True)


def _task(title='ship the export'):
    return c.post('/api/tasks', json={'Title': title, 'Kind': 'coding'}).json()['taskId']


def _press(rid, **send):
    "His Send on the card, the provider stood in: (the press's answer, the send_out stand-in)."
    with mock.patch('taskuary.outbound.send_out', **send) as out, mock.patch('taskuary.outbound.can_reply', return_value=True):
        return c.post(f'/api/reviews/{rid}/decide', json={'verb': 'approve'}).json(), out


class HandingItToAPerson(unittest.TestCase):
    def test_a_channel_this_install_cannot_send_on_is_refused_in_words(self):
        tid = _task()
        with mock.patch('taskuary.outbound.can_reply', return_value=False):
            r = c.post(f'/api/tasks/{tid}/handoff', json={'to': 'tess', 'channel': 'whatsapp', 'text': 'hi'})
        self.assertEqual(r.status_code, 422)
        self.assertIn('cannot send', r.json()['detail'])

    def test_his_hand_off_is_one_card_his_press_sends_and_it_went_on_the_card(self):
        tid = _task()
        with CAN, mock.patch('taskuary.outbound.send_out') as direct, mock.patch('taskuary.outbound.send_email') as mail:
            r = c.post(f'/api/tasks/{tid}/handoff', json={'to': '15551234@s.whatsapp.net', 'channel': 'whatsapp', 'text': 'have a look'})
        self.assertEqual(r.status_code, 200, r.text)
        direct.assert_not_called(); mail.assert_not_called()                      # nothing leaves before his press
        rid = r.json()['review']
        rv = server.store.get_review(rid)
        self.assertEqual((rv['TaskId'], rv['Status'], rv['DraftText']), (tid, 'pending', 'have a look'))
        self.assertEqual(server.store.get_task(tid)['Status'] != 'waiting', True)    # ...and the task is not said to wait on them yet
        out, send = _press(rid, return_value={'channel': 'whatsapp', 'to': ['15551234@s.whatsapp.net']})
        self.assertTrue(out.get('ok'), out)
        self.assertEqual(send.call_args.args[1:3], ('whatsapp', ['15551234@s.whatsapp.net']))
        self.assertEqual(server.store.get_review(rid)['DeliveryState'], 'sent')
        self.assertEqual(server.store.get_task(tid)['Status'], 'waiting')          # forward only: it waits on them, never closed

    def test_a_send_that_fails_stays_on_its_card_and_nothing_is_recorded_as_sent(self):
        tid = _task()
        was = c.get(f'/api/tasks/{tid}').json()['task']['Status']
        with CAN: rid = c.post(f'/api/tasks/{tid}/handoff', json={'to': '15551234@s.whatsapp.net', 'channel': 'whatsapp', 'text': 'yours'}).json()['review']
        out, _ = _press(rid, side_effect=RuntimeError('the bridge refused it'))
        self.assertFalse(out.get('ok'))
        rv = server.store.get_review(rid)
        self.assertEqual((rv['Status'], rv['DeliveryState']), ('pending', 'failed'))
        self.assertIn('refused', out.get('send_error') or ''); self.assertIn('refused', json.dumps(rv))
        self.assertEqual(c.get(f'/api/tasks/{tid}').json()['task']['Status'], was)

    def test_teams_with_no_address_still_goes_back_into_the_tasks_own_chat(self):
        tid = _task()
        server.store.add_message({'TaskId': tid, 'ExternalId': f'ho:{tid}', 'ConversationId': 'teams:19:abc', 'Channel': 'teams', 'SourceName': 'me',
                                  'Subject': 'chat', 'FromName': 'Jess', 'SentAt': '2026-09-01 10:00:00', 'BodyText': 'hi'})
        with CAN: r = c.post(f'/api/tasks/{tid}/handoff', json={'channel': 'teams', 'text': 'done'})
        self.assertEqual(r.status_code, 200, r.text)
        self.assertEqual(json.loads(server.store.get_review(r.json()['review'])['Deliver'])['to'], ['19:abc'])     # the chat id, not an address

    def test_send_to_agent_is_his_ask_to_the_tasks_agent_and_nothing_is_written_or_sent(self):
        """The owner, 2026-11-27: "side model should never work in agent canvas". Its Send to agent is his line to the task's agent - whom,
        by what, his note - and the agent raises the forward's card."""
        from taskuary import buttons, general, outbound
        tid = _task()
        told = []
        with mock.patch.object(general, 'to_agent', side_effect=lambda st, t, said, *a, **k: told.append((t, said, k.get('frm'))) or 'woke'), \
             mock.patch('taskuary.outbound.send_out') as send, mock.patch('taskuary.outbound.send_email') as mail:
            r = c.post(f'/api/tasks/{tid}/handoff', json={'to': 'tess@vendor.example', 'channel': 'whatsapp', 'text': 'yours from here', 'ask': True})
        self.assertEqual(r.json(), {'asked': True, 'taskId': tid})
        self.assertEqual(told, [(tid, f"{buttons.label('forward')}: tess@vendor.example by whatsapp - yours from here", 'owner')])
        send.assert_not_called(); mail.assert_not_called()
        self.assertFalse(hasattr(outbound, 'draft_handoff'), 'the writer is gone')
        # ...and a send with no words of his is refused, never written for him
        self.assertEqual(c.post(f'/api/tasks/{tid}/handoff', json={'to': 'tess@vendor.example', 'channel': 'whatsapp'}).status_code, 422)


if __name__ == '__main__':
    unittest.main()
