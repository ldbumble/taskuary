"""CONTINUE ON AN AGENT THAT CLOSED ITSELF MAY FINISH AGAIN (the email walk, 2026-10-29).

An agent answered, said it was done, and its task closed. The owner pressed Continue with new information; the agent
reconsidered, updated the reply and said it was done again - and the task sat "agent waiting on you" for minutes. The in-process
mark a self-close leaves (selfclose._DONE, there so two hooks for one turn do not both wrap) outlived its turn: the second
finish was refused "a self-close already ran". A new turn, or a new session, is a new run and clears it.
"""
import unittest
from unittest import mock

from taskuary import general, selfclose, terminal
from taskuary.store import MemoryStore
from tests.general_turns import a_claude, researcher, turn


class ANewTurnMayCloseAgainTests(unittest.TestCase):
    def setUp(self): selfclose._DONE.clear(); self.addCleanup(selfclose._DONE.clear)

    def test_a_general_agents_next_turn_clears_the_last_self_close(self):
        s = MemoryStore(); a_claude(self); tid = researcher(s)
        self.assertTrue(selfclose._mark(tid))                            # the first turn closed it
        self.assertEqual(selfclose.blocked(s, tid), 'a self-close already ran for this task')
        turn(s, tid, 'Updated: renew, and use the import offer as leverage.')
        self.assertNotIn(tid, selfclose._DONE)
        self.assertEqual(selfclose.blocked(s, tid), '')

    def test_a_new_coding_session_clears_it_too(self):
        s = MemoryStore()
        tid = s.create_task({'Title': 'Fix the portal export', 'Kind': 'coding', 'Status': 'open'}, 'owner')
        selfclose._mark(tid)
        with mock.patch.object(terminal, 'for_task', return_value=None), \
             mock.patch('taskuary.workflows.brain_of_task', side_effect=RuntimeError('stop here')):
            with self.assertRaises(RuntimeError): terminal.start_on_task(s, tid, 'coding', actor='router')
        self.assertNotIn(tid, selfclose._DONE)

    def test_a_live_session_keeps_its_mark(self):
        s = MemoryStore()
        tid = s.create_task({'Title': 'Fix the portal export', 'Kind': 'coding', 'Status': 'in_progress'}, 'owner')
        selfclose._mark(tid)
        with mock.patch.object(terminal, 'for_task', return_value={'sid': 'run1'}):
            terminal.start_on_task(s, tid, 'coding', actor='router')
        self.assertIn(tid, selfclose._DONE)                              # the same run's second hook still cannot wrap twice


class ItsDoneIsSaidAndNeverCutsItsTurnTests(unittest.TestCase):
    """THE OWNER'S LIVE APP (2026-12-11, "it never tells the user the end result?"), on a chat agent's road: its finishing call, made while its
    turn works, is its words to him - one `said` step of the chat, whole - and the session is left to end that turn itself: never closed
    under it, never "stopped and saved"; the task reads agent done."""
    def setUp(self): selfclose._DONE.clear(); self.addCleanup(selfclose._DONE.clear)

    def test_a_chat_agents_done_mid_turn_is_said_and_its_turn_ends_itself(self):
        import json
        from taskuary import taskstate, workerstate as ws
        s = MemoryStore(); a_claude(self); tid = researcher(s)
        summary = ('Gail Moreno renews on the 30th at the same price; the import offer is the only lever, and the brief is filed on the task.')
        got = {}
        def mid(sess): got.update(out=selfclose.declare(s, tid, summary, 'assistant', sid=sess.sid), alive=sess.alive, closing=getattr(sess, 'closing', False))
        seen = turn(s, tid, '', mid=mid)
        self.assertTrue(got['out'].get('ended'))
        self.assertTrue(got['alive'] and not got['closing'], 'the close cut the turn its own agent was still in')
        self.assertTrue(seen['session'].alive)
        steps = [json.loads(r['Body']) for r in s._rows("SELECT Body FROM chatlog WHERE TaskId=? AND Kind='step' ORDER BY Id", (tid,))]
        self.assertEqual([b['text'] for b in steps if b.get('k') == 'said'], [summary])
        self.assertEqual(taskstate.last_word(s, tid, seen['session'].sid), 'turn_end')
        self.assertNotIn(terminal.SAVED, str(s.get_task(tid).get('Tags') or ''))
        self.assertEqual(taskstate.task_state(s, tid=tid).key, 'agentdone')


if __name__ == '__main__': unittest.main()
