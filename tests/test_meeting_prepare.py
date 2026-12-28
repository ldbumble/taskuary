"""Prepare on a meeting card (the owner, 2026-10-25: "add prepare that creates agent to research about person and topic through your
mails"): the meeting's task, opened with what the saved mail already says about its people and subject, and a general agent
started on it. It writes to nobody, and pressed twice it is the same task."""
import unittest
from unittest import mock
from fastapi import BackgroundTasks
from fastapi.testclient import TestClient

from taskuary import concierge, server
from taskuary.store import MemoryStore

c = TestClient(server.app)
EVENT = {'subject': 'Ledger cut-over plan', 'start': '2026-10-27T10:00:00', 'end': '2026-10-27T10:30:00', 'where': 'Teams',
         'organizer': 'Erin Blake', 'who': ['Erin Blake', 'Gail Moreno'], 'about': 'Who moves which entities first'}


class PrepareTests(unittest.TestCase):
    def setUp(self):
        # its own mail and nobody else's: on the store every test file shares, what the brief found of Erin's mail turned on which files
        # had run before it - the saved mail of theirs crowded this one out of the reads (red in one part of CI, 2026-11-10)
        p = mock.patch.object(server, 'store', MemoryStore()); p.start(); self.addCleanup(p.stop)
        server.store.add_message({'ExternalId': 'graph:prep-erin-1', 'Channel': 'email', 'Subject': 'Ledger cut-over: entity order',
                                  'FromName': 'Erin Blake', 'FromEmail': 'erin@northwind.example', 'SentAt': '2026-10-20 09:00:00',
                                  'BodyText': 'Can we move the two smaller entities first and the main one after close?'})
        self.started = []
        def fake(tid, body, background):
            self.started.append((tid, body.kind))
            return {'dispatch': 'assistant', 'started': len(self.started) == 1, 'existing': len(self.started) > 1, 'taskId': tid}
        p = mock.patch.object(server, '_dispatch_task_to_its_agent', side_effect=fake); p.start(); self.addCleanup(p.stop)

    def _press(self, **extra):
        r = c.post('/api/calendar/prepare', json={**EVENT, **extra})
        self.assertEqual(r.status_code, 200, r.text)
        return r.json()

    def test_it_starts_a_general_agent_on_a_brief_of_the_people_and_the_subject(self):
        d = self._press()
        self.assertEqual(self.started, [(d['taskId'], 'general')])
        t = server.store.get_task(d['taskId'])
        self.assertEqual(t['Kind'], 'general')
        self.assertTrue(t['Summary'].startswith('Prepare me for this meeting.'))
        self.assertIn('Erin Blake, Gail Moreno', t['Summary'])                      # the invite's people
        self.assertIn('Ledger cut-over: entity order', t['Summary'])                # ...and what the saved mail already says
        self.assertIn('Write to nobody', t['Summary'])

    def test_pressed_twice_it_is_the_same_task(self):
        a, b = self._press(start='2026-10-28T10:00:00'), self._press(start='2026-10-28T10:00:00')
        self.assertEqual(a['taskId'], b['taskId'])
        self.assertEqual((b['started'], len(self.started)), (True, 2))              # nothing took the first start: this press starts it
        with mock.patch('taskuary.general.history', return_value=[{'Body': 'Two things are open with Erin.'}]):
            c_ = self._press(start='2026-10-28T10:00:00')                           # ...and once its agent has answered it only opens
        self.assertEqual((c_['taskId'], c_['existing'], len(self.started)), (a['taskId'], True, 2))

    def test_pressed_while_its_agent_works_it_opens_that_task_and_the_page_knows_it(self):
        # the owner, 2026-12-28: a second press was refused "already working on this task", over a page that said "Nobody is preparing for this"
        from datetime import datetime, timedelta
        from taskuary import funnel, terminal
        now = datetime.now().replace(microsecond=0); e = {**EVENT, 'start': (now + timedelta(minutes=5)).isoformat(), 'end': (now + timedelta(minutes=35)).isoformat()}
        row = lambda: funnel.from_calendar(server.store, now)[0]['event']['prep']
        with mock.patch.object(funnel, '_agenda', return_value=[e]):
            self.assertIsNone(row())
            tid = self._press(**e)['taskId']; self.assertEqual(row(), tid)
        with mock.patch.object(terminal, 'session_for', return_value=mock.Mock(alive=True)), mock.patch('taskuary.general.to_agent') as told:
            again = self._press(**e); self.assertEqual((again['taskId'], again['existing'], len(self.started)), (tid, True, 1))
            told.assert_not_called()
            self._press(**e, instruction='Mostly the open issues.'); self.assertEqual(told.call_args.args[1:3], (tid, 'Mostly the open issues.'))

    def test_the_press_answers_before_the_mail_is_searched_or_the_agent_started(self):
        # the owner, 2026-12-28: "should be insant not take so long" - the search of his saved mail and the agent's start were both inside the press
        from taskuary import mailsearch, turnend
        body = server.MeetingPrepBody(**{**EVENT, 'start': '2026-10-28T15:00:00'}); bg = BackgroundTasks()
        with mock.patch.object(mailsearch, 'meeting_reads', return_value=[]) as search:
            a = server.calendar_prepare(body, bg)
            search.assert_not_called(); self.assertEqual(self.started, [])
            self.assertTrue(turnend.starting(server.store, a['taskId']))                       # its page reads at work from the press
            b = server.calendar_prepare(body, bg)                                              # ...and a press meanwhile starts no second one
            self.assertEqual((b['taskId'], b['existing'], len(bg.tasks)), (a['taskId'], True, 1))
            bg.tasks[0].func(); search.assert_called_once(); self.assertEqual(len(self.started), 1)
        self.assertFalse(turnend.starting(server.store, a['taskId']))

    def test_the_owners_words_lead_the_research(self):
        d = self._press(start='2026-10-29T10:00:00', instruction='Mostly what Gail thinks of the order.')
        self.assertTrue(server.store.get_task(d['taskId'])['Summary'].startswith('Mostly what Gail thinks of the order.\n\nPrepare me'))

    def test_the_rows_press_runs_it_off_the_rail_item(self):
        item = {'key': 'meeting:2026-10-30T10:00:Ledger cut-over plan', 'kind': 'meeting',
                'event': {**EVENT, 'start': '2026-10-30T10:00:00', 'join': 'https://meet.northwind.example/x'}}
        with mock.patch('taskuary.funnel.next_item', return_value=item):
            bg = BackgroundTasks(); out = server._run_kind({'kind': 'calendar.prepare', 'target': 0, 'params': {'key': item['key']}}, bg)
        for b in bg.tasks: b.func(*b.args, **b.kwargs)
        self.assertEqual(self.started[-1], (out['taskId'], 'general'))
        self.assertIn('meet.northwind.example', server.store.get_task(out['taskId'])['Summary'])

    def test_the_rows_button_is_a_proposal_that_runs_at_its_press(self):
        item = {'key': 'meeting:2026-10-31T10:00:Ledger cut-over plan', 'kind': 'meeting', 'title': 'Ledger cut-over plan',
                'event': {**EVENT, 'start': '2026-10-31T10:00:00'}}
        with mock.patch('taskuary.funnel.next_item', return_value=item):
            prop = concierge.propose_direct(server.store, 'prepare', item['key'], table=True)
        self.assertTrue(prop.get('auto'), prop)
        self.assertEqual(server.store.get_operation(prop['id'])['Kind'], 'calendar.prepare')

    def test_a_press_runs_but_typed_words_only_light_it(self):
        self.assertIn('prepare', concierge.AUTO)
        self.assertIn('prepare', concierge.AGENT_STARTS)
        self.assertNotIn('prepare', concierge.AGENT_STARTS[:2])                  # the phone's hand-off box is for Send to agent alone


# SEND TO AGENT ON A MEETING (the owner, 2026-11-02: "buttons to send to agent so i can prep for it ... we have way when we hit send to agent to
# add prompt"): beside Prepare on the row, its box asks what to get ready, and the meeting rides along under the owner's words
MEETING = {'key': 'meeting:2026-11-03T10:00:Ledger cut-over plan', 'kind': 'meeting', 'lane': 'time', 'title': 'Ledger cut-over plan',
           'event': {**EVENT, 'start': '2026-11-03T10:00:00', 'end': '2026-11-03T10:30:00', 'join': 'https://meet.northwind.example/cutover'}}

class SendToAgentTests(unittest.TestCase):
    def setUp(self):
        # a general hand-off opens its chat session and sends the brief as the first turn (concierge.handoff_task) - no AI here, so a stand-in
        self.session = mock.patch('taskuary.general.start_session').start(); self.addCleanup(mock.patch.stopall)
        mock.patch('taskuary.funnel.next_item', return_value=MEETING).start()
        mock.patch('taskuary.capabilities.has_ai', return_value=True).start()      # ...the one start refuses with no AI to run on

    def test_the_row_offers_prepare_alone(self):
        # the owner, 2026-12-28: "you should hit prepare or send to agent one or the other don't need both"
        verbs = [b['verb'] for b in concierge.row_buttons(server.store, MEETING)]
        self.assertEqual([v for v in verbs if v in ('prepare', 'regular_agent')], ['prepare'])                       # Next is the walk bar's

    def test_the_boxs_words_lead_and_the_meeting_rides_under_them(self):
        prop = concierge.propose_direct(server.store, 'regular_agent', MEETING['key'], 'Pull the open issues with Gail and Paula.',
                                        table=True, exact=True, press=True)
        self.assertTrue(prop.get('auto'), prop)                                  # the box's Start was the press: no card to confirm
        out = concierge.run_proposal(server.store, prop)
        self.assertEqual(out.get('status'), 'done', out)
        t = server.store.get_task(out['outcome']['taskId'])
        self.assertTrue(t['Summary'].startswith('Pull the open issues with Gail and Paula.'), t['Summary'][:200])
        for said in ('Ledger cut-over plan', 'Erin Blake, Gail Moreno', 'Teams', 'meet.northwind.example/cutover', 'Who moves which entities first'):
            self.assertIn(said, t['Summary'])
        self.assertEqual(t['Kind'], 'general'); self.assertEqual(self.session.call_args.args[1], t['TaskId'])           # ...and an agent is on it

    def test_prepare_said_in_words_is_a_decision_and_presses_the_rows_prepare(self):
        # "prepare me for this meeting" was answered "Ok.": the model's CALL prepare was no decision (concierge.VERBS lacked it)
        self.assertEqual(concierge.parse_decision('CALL: {"kind": "prepare", "params": {}}')[1], {'verb': 'prepare', 'text': ''})
        started = []
        def fake(tid, body, background): started.append(tid); return {'dispatch': 'session', 'started': True, 'existing': False, 'taskId': tid}
        with mock.patch.object(server, '_dispatch_task_to_its_agent', side_effect=fake), mock.patch('taskuary.funnel.item_for_key', return_value=MEETING):
            out = concierge.say(server.store, 'prepare me for this meeting', key=MEETING['key'],
                                llm=lambda *a, **k: 'CALL: {"kind": "prepare", "params": {"text": "mostly what Gail thinks"}}')
        self.assertEqual(out.get('did'), 'calendar.prepare', out)
        self.assertEqual(len(started), 1)
        self.assertTrue(server.store.get_task(started[0])['Summary'].startswith('mostly what Gail thinks'))

    def test_an_empty_box_hands_over_the_meeting_alone(self):
        out = concierge.run_proposal(server.store, concierge.propose_direct(server.store, 'regular_agent', MEETING['key'], '', table=True, exact=True, press=True))
        self.assertIn('Ledger cut-over plan', server.store.get_task(out['outcome']['taskId'])['Summary'])


if __name__ == '__main__': unittest.main()
