"""The owner, 2026-09-25, on the agent lifecycle map: A11 a new question gets through a reminder; A12 an answer its question
no longer takes is his to send on, or not (Codex review 15); A13 a note to a stalled agent waits until the limit lifts."""
import json, unittest
from unittest import mock

from taskuary import funnel, processing_unread, remind, remote_assistant as ra, terminal, waitroom, workerstate as ws
from taskuary.store import MemoryStore
from test_funnel import ago


class QuestionGetsThroughAReminderTests(unittest.TestCase):
    def test_a_waiting_agent_is_on_the_rail_whatever_the_reminder_says(self):
        s = MemoryStore()
        t = s.create_task({'Title': 'Fix the export', 'Kind': 'coding', 'Status': 'in_progress'}, 'o')
        s.add_message({'TaskId': t, 'ExternalId': 'e1', 'Channel': 'email', 'Subject': 'Export', 'FromName': 'Erin Blake',
                       'FromEmail': 'erin@northwind.example', 'SentAt': ago(1), 'BodyText': 'Is it fixed?', 'Status': 'routed'})
        remind.set_reminder(s, t, '1 week')
        s.reconcile_processing_membership(fixed_now=ago(0)); funnel.invalidate()
        quiet = [{'taskId': t, 'agent': 'coding', 'sid': 's1', 'waiting': False, 'tail': []}]
        asking = [{'taskId': t, 'agent': 'coding', 'sid': 's1', 'waiting': True, 'state': 'asking', 'line': 'coding asked you: which branch?', 'tail': []}]
        rail = lambda live: [i['unread'] for i in processing_unread.build(s, live_state=live, include_read=True)['items'] if i.get('tid') == t]
        self.assertEqual(rail(quiet), [False], 'put away while it works quietly')
        self.assertEqual(rail(asking), [True], 'a new question gets through')


class StalledAgentHoldsNotesTests(unittest.TestCase):
    def test_a_stall_is_not_a_question(self):
        s = MemoryStore()
        t = s.create_task({'Title': 'Fix the export', 'Kind': 'coding', 'Status': 'in_progress'}, 'o')
        fake = mock.Mock(task_id=t, alive=True, sid='s1'); fake.waiting.return_value = True
        with mock.patch.dict(terminal.SESSIONS, {'s1': fake}, clear=True), \
             mock.patch.object(ws, 'asking_of', return_value={'kind': 'stalled', 'text': 'rate limit'}):
            self.assertEqual(waitroom.state(s, t)[0], 'working')
        with mock.patch.dict(terminal.SESSIONS, {'s1': fake}, clear=True), \
             mock.patch.object(ws, 'asking_of', return_value={'kind': 'input_needed', 'text': 'which branch?'}):
            self.assertEqual(waitroom.state(s, t)[0], 'asking')


class PhoneLateAnswerTests(unittest.TestCase):
    def setUp(self):
        self.s = s = MemoryStore(); self.t = t = s.create_task({'Title': 'Fix the export', 'Kind': 'coding', 'Status': 'in_progress'}, 'o')
        self.item = {'kind': 'agent', 'tid': t, 'agent': 'coding', 'asking': True, 'choices': ['main', 'release']}
        ws.record(s, t, 'run1', 'input_needed', request_id='q1', text='Which branch?', choices=self.item['choices'], source='hook'); self.item['target'] = ws.status(s, t)['requests'][0]['target']
    def late(self):
        "...answered from the message that showed it: what he is told, and what he may press under it"
        with mock.patch.object(waitroom, 'add', return_value={'queued': True}) as saved, mock.patch.object(ra, 'turn_text', side_effect=lambda out, *a, extra=(), **k: (out['say'], list(extra))):
            said, ways = ra.answer_the_agent(self.s, self.item, 'main', True)
        saved.assert_not_called(); return said, [a for _, a in ways if a['t'] == 'tell'], ways
    def lines(self): return [json.loads(r['Body'])['text'] for r in self.s._rows("SELECT Body FROM chatlog WHERE TaskId=? AND Kind='line'", (self.t,))]

    def test_a_late_answer_goes_nowhere_until_he_sends_it_on(self):
        ws.record(self.s, self.t, 'run1', 'working', text='on main'); said, (act,), ways = self.late()
        self.assertEqual((self.lines(), act['text'], act['tid']), ([], 'main', self.t)); self.assertIn(ra.tell_pick(self.s, self.t, 'main', None, '')[0], [w for w, _ in ways])
        ra._run_act(self.s, act, None); self.assertEqual(self.lines(), ['main'])

    def test_nor_open_a_closed_task(self):
        ws.record(self.s, self.t, 'run1', 'working', text='on main'); _, (act,), _ = self.late(); self.s.update_task(self.t, {'Status': 'done'}, 'o')
        self.assertEqual(self.late()[1], []); self.assertIn('closed', ra._run_act(self.s, act, None)); self.assertEqual((self.s.get_task(self.t)['Status'], self.lines()), ('done', []))


class CheckBackSetOnceTests(unittest.TestCase):
    def test_the_same_check_back_set_again_is_said_once_and_the_agent_is_told_it_stands(self):
        """A recorded walk, 2026-11-17 (invented people): the turn set its check-back, its summary set it again, and the wake after the owner's
        Send spent a turn setting the same one a third time - three lines on the task. The same one is already set: one line, and every turn's
        The turn that re-set it still reads as on the clock (hooks.checks_back)."""
        from taskuary import checkback, general, hooks
        s = MemoryStore()
        t = s.create_task({'Title': 'Bus quote', 'Kind': 'general', 'Status': 'open', 'OriginBase': 'owner'}, 'owner')
        lines = lambda: [c for c in s.list_comments(t, internal=True) if 'will check back' in str(c.get('Body') or '')]
        first = checkback.set_check(s, t, 'tomorrow 9am', 'Ray Colton sent the bus quote', 'assistant')
        s._exec("UPDATE audit SET CreatedAt='2026-11-01 09:00:00' WHERE Action='check_back'")
        ws.record(s, t, 'g1', 'working', text='', source='api')
        again = checkback.set_check(s, t, 'tomorrow 9am', '  Ray Colton sent   the bus quote', 'agent')
        self.assertEqual((again['at'], len(lines())), (first['at'], 1))
        self.assertTrue(again.get('already'))
        # ...a new time or a new note is a new one, said as before
        checkback.set_check(s, t, 'in 2 days', 'Ray Colton sent the bus quote', 'agent')
        self.assertEqual(len(lines()), 2)

if __name__ == '__main__': unittest.main()
