"""A regular (API) worker says what it needs and when its turn ended, as events - not prose a judge reads (PW-225).

Its turn used to leave one `working` event and nothing after it, so a parked assistant read as working for ever and a
question it asked in prose was a question nobody saw. Now every reply ends the turn with `turn_end`, and a reply that
ends with the ask marker is an Input-needed request with the exact question and choices - the same request the
owner's answer is bound to (workerstate.answer)."""
import unittest
from unittest import mock

from taskuary import general, selfclose, terminal, turnend, workerstate as ws
from taskuary.store import MemoryStore
from taskuary.testing import Factory


class ApiWorkerSignals(unittest.TestCase):
    def setUp(self):
        self.s = MemoryStore(); self.fx = Factory(self.s); self.tid = self.fx.task(title='Compare vendors', kind='general')

    def turn(self, answer, text='compare them'):
        with mock.patch.object(general, '_selected', return_value=('api:test', 'Test', 'm')):
            sess = general.GeneralSession(self.s, self.tid)
        brain = lambda system, user, **kw: answer
        with mock.patch.object(general.llm_mod, 'build_llm', return_value=brain):
            return sess, sess.send_prompt(text)

    def test_a_session_at_rest_does_not_wait_on_him_while_an_input_is_handed_to_it(self):
        """Recorded on the real CLI, 2026-11-15: the agent's turn ended handing a saved sign-in to Taskuary, and for the ~3 s it was typed the
        task was at work by the server's word (turnend.start) while the session it sent the page said `waiting` - the header read "agent
        waiting on you" over a chat that said it was working. The session's own word is the task's: an input on its way is no wait on him."""
        sess, _ = self.turn('Signing in now.')
        self.assertTrue(sess.info(details=False)['waiting'])
        turnend.start(self.s, self.tid, handed=True)
        try:
            self.assertFalse(sess.info(details=False)['waiting'], 'an input on its way to the agent: at work, as general.working says')
            self.assertTrue(general.working(self.s, self.tid))
        finally: turnend.unstart(self.s, self.tid, handed=True)
        self.assertTrue(sess.info(details=False)['waiting'])







    def test_a_short_answer_that_says_done_closes_its_task(self):
        """A 188-character W-9 reply with [[TASKUARY-DONE]] was refused as "barely printed anything" - a terminal's gate - and
        the refusal was dropped, so the task sat in progress under an answer saying it was finished (walk 2026-10-21)."""
        self.fx.message(task_id=self.tid, subject='W-9 please')
        with mock.patch.object(general, '_selected', return_value=('api:test', 'Test', 'm')):
            sess = general.GeneralSession(self.s, self.tid)
        self.assertIs(selfclose.blocked(self.s, self.tid, sess), '')
        sess.n = 10
        self.assertEqual(selfclose.blocked(self.s, self.tid, sess), '', 'what it printed, or how long it lived, is no gate on its own done')

    def test_a_plain_reply_ends_the_turn_and_is_no_hand_raise(self):
        sess, _ = self.turn('Acme is cheaper; Globex ships faster.')
        st = ws.status(self.s, self.tid)
        self.assertEqual(st['requests'], []); self.assertNotEqual(st['state'], 'input_needed')
        self.assertEqual([e['Kind'] for e in ws.events(self.s, self.tid, sess.sid)], ['working', 'turn_end'])
        self.assertIsNone(ws.waiting_of(self.s, sess), 'a turn that ended says nothing about the owner')
        # ...and an API conversation parks at no prompt, so the silence resolves to no hand raise (PW-226)
        self.assertIs(terminal.worker_fields(self.s, sess)['waiting'], False)



    def test_a_turn_that_died_is_not_a_turn_still_working(self):
        """A turn whose brain raised left `working` as the last word anybody had. The task wore
        "Agent is working" for thirteen hours over a CLI that had exited in two seconds, and the
        chat showed the question with no answer and no reason (TQ-0496, 2026-09-11)."""
        with mock.patch.object(general, '_selected', return_value=('cli:codex', 'Codex', '')):
            sess = general.GeneralSession(self.s, self.tid)
        def boom(system, user, **kw): raise RuntimeError('codex exit 1: that model needs a newer Codex')
        with mock.patch.object(general.llm_mod, 'build_llm', return_value=boom), \
                self.assertRaises(RuntimeError):
            sess.send_prompt('clock me in at nine')
        evs = ws.events(self.s, self.tid, sess.sid)
        self.assertEqual([e['Kind'] for e in evs], ['working', 'failed'])
        self.assertEqual(ws.status(self.s, self.tid)['state'], 'failed')
        self.assertIn('newer Codex', evs[-1]['Text'])       # the reason travels with the event
