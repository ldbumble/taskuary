"""NOTHING CLOSES A TASK AUTOMATICALLY WHILE ANYTHING ON IT IS STILL WORKING (the owner, 2026-11-01: "if agent screen is still open and
you hit send message it should not close the tasks ... If anything still working never close the task automatically"). The shape: a coding
task's agent sat at its prompt waiting on the owner, the owner pressed Send on the drafted reply in Close out, and the row left the rail
with the agent still drawn on the canvas. Every automatic close asks one check (workerstate.live_work); the owner's own Mark done and Send and close do not.
Invented Northwind people only."""
import unittest
from types import SimpleNamespace
from unittest import mock

from taskuary import channels, concierge, proposals, selfclose, terminal as term, workerstate as ws
from taskuary.store import MemoryStore
from tests.test_explicit_completion import Base, live


class LiveWork(unittest.TestCase):
    def setUp(self):
        self.s = MemoryStore(); self.tid = self.s.create_task({'Title': 'Fix the ledger export for Erin', 'Kind': 'coding', 'Status': 'open'}, 'owner')
        self._sessions = dict(term.SESSIONS); term.SESSIONS.clear()
    def tearDown(self): term.SESSIONS.clear(); term.SESSIONS.update(self._sessions)

    def test_nothing_live_is_nothing(self): self.assertEqual(ws.live_work(self.s, self.tid), [])

    def test_an_agent_waiting_on_the_owner_is_live(self):
        term.SESSIONS['run1'] = SimpleNamespace(sid='run1', task_id=self.tid, alive=True)
        ws.record(self.s, self.tid, 'run1', 'input_needed', text='Which export format should Erin get?', source='hook')
        self.assertEqual(ws.live_work(self.s, self.tid), [ws.LIVE_SESSION])
        self.assertEqual(ws.live_work(self.s, self.tid, but='run1'), [], 'the asking session is never counted against itself')

    def test_a_routine_and_a_queued_start_are_live(self):
        from taskuary import workflows
        with mock.patch.object(workflows, '_STARTING', {self.tid}):
            self.s.enqueue_dispatch(self.tid, None, 'claude', 'every slot is busy')
            got = ws.live_work(self.s, self.tid)
            self.assertIn('its routine is still running', got); self.assertIn('an agent is queued to start on it', got)
            self.assertNotIn('its routine is still running', ws.live_work(self.s, self.tid, skip=('routine',)))

    def test_send_and_close_is_the_owners_own_close_and_asks_it_no_more_than_mark_done_does(self):
        "Send and close is his press (2026-11-11), not an automatic close: a live agent is saved and stopped under it, as Mark done's is."
        term.SESSIONS['run1'] = SimpleNamespace(sid='run1', task_id=self.tid, alive=True, started=1)
        with mock.patch('taskuary.writeup.start') as job:
            out = concierge.close_after_send(self.s, self.tid)
        self.assertTrue(out['closed']); self.assertEqual(out['kept_open'], []); self.assertTrue(job.called)

    def test_mark_done_on_a_live_agent_stops_it_and_closes_with_no_write_up(self):
        "The owner, 2026-11-27: Mark done just stops the agent and closes the task - no app write-up runs behind the press; the chat is the record."
        term.SESSIONS['run1'] = SimpleNamespace(sid='run1', task_id=self.tid, alive=True, started=1)
        from taskuary import wrapup
        with mock.patch.object(wrapup, 'wrap', side_effect=AssertionError('a write-up ran at the close')), \
             mock.patch.object(term, 'close') as stop:
            self.assertTrue(concierge.close_task(self.s, self.tid, 'owner'))
        stop.assert_called_once_with('run1', behind=True, then=mock.ANY)    # ...behind the close: the row first (concierge._stop_behind)
        self.assertEqual(self.s.get_task(self.tid)['Status'], 'done')

    def test_send_with_nothing_live_still_closes(self):
        self.assertTrue(concierge.close_after_send(self.s, self.tid)['closed'])
        self.assertEqual(self.s.get_task(self.tid)['Status'], 'done')

    def test_the_old_skill_mark_taken_off_closes_nothing_under_a_live_agent(self):
        self.s.update_task(self.tid, {'Status': 'waiting', 'Tags': proposals.HELD}, 'owner')
        term.SESSIONS['run1'] = SimpleNamespace(sid='run1', task_id=self.tid, alive=True)
        with mock.patch('taskuary.card.holds_close', return_value=False):
            proposals.retire_skill_cards(self.s)
        t = self.s.get_task(self.tid)
        self.assertNotEqual(t['Status'], 'done'); self.assertNotIn(proposals.HELD, str(t.get('Tags') or ''))

    def test_an_item_ended_upstream_does_not_close_under_a_live_agent(self):
        term.SESSIONS['run1'] = SimpleNamespace(sid='run1', task_id=self.tid, alive=True)
        said = 'The pull request this task came from was merged on GitHub (northwind/ledger#12), so there is nothing left to do here.'
        self.assertIs(channels.close_upstream_ended(self.s, self.tid, said), False)
        self.assertNotEqual(self.s.get_task(self.tid)['Status'], 'done')
        self.assertIn(said, [c['Body'] for c in self.s.list_comments(self.tid)], 'the cause is still said, once')


class SelfCloseUnderAnotherSession(Base):
    def test_done_while_another_session_on_the_task_is_live_does_not_close(self):
        term.SESSIONS['run1'] = live(self.tid); term.SESSIONS['run2'] = live(self.tid, 'run2')
        out = selfclose.declare(self.s, self.tid, 'fixed the cron', 'agent', sid='run2')
        self.assertFalse(out.get('closed')); self.assertIn(ws.OTHER_SESSION, out['why'])
        self.assertEqual(self.closed, []); self.assertNotEqual(self.s.get_task(self.tid)['Status'], 'done')
        self.assertIn('The agent says it is finished: fixed the cron', ' '.join(c['Body'] for c in self.s.list_comments(self.tid)))

    def test_done_from_the_only_live_session_still_ends_its_run(self):
        term.SESSIONS['run1'] = live(self.tid)
        self.assertTrue(selfclose.declare(self.s, self.tid, 'fixed the cron', 'agent', sid='run1').get('ended'))

    def test_done_while_a_routine_runs_on_the_task_does_not_close(self):
        from taskuary import workflows
        term.SESSIONS['run1'] = live(self.tid)
        with mock.patch.object(workflows, '_STARTING', {self.tid}):
            out = selfclose.declare(self.s, self.tid, 'fixed the cron', 'agent', sid='run1')
        self.assertFalse(out.get('closed')); self.assertIn('routine', out['why'])


if __name__ == '__main__': unittest.main()
