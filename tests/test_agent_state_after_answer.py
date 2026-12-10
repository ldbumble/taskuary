"""WHAT AN AGENT IS, AFTER IT ANSWERS, IS ONE SERVER READING (the email walk, 2026-10-29).

Three surfaces disagreed about one regular agent: the header read "answered · waiting on you" eight seconds into a start, while the
run had not begun; a Board card sat under "agent waiting on you" with "ready to send" on it, its body "Alex" - the sign-off of the
reply it drafted, the last line of its tail. The session's own word decides: one opened for a turn that has not taken is not
waiting, a parked one over its drafted reply is that reply waiting (taskstate), and the card shows what the turn said, from its start.
"""
import unittest
from unittest import mock

from fastapi.testclient import TestClient

from taskuary import general, server, terminal, workerstate as ws, turnend
from taskuary.store import MemoryStore
from tests.general_turns import a_claude, researcher, turn

REPLY = 'Hi Paula,\n\nThe announcement reads well. Two fixes before Monday: the date, and the link.\n\nBest,\nAlex'


class OpeningIsNotAnsweredTests(unittest.TestCase):
    def test_a_session_opened_for_a_turn_not_yet_taken_is_not_waiting(self):
        s = MemoryStore(); a_claude(self); tid = researcher(s)
        with mock.patch.dict(terminal.SESSIONS, {}, clear=True):
            turnend.start(s, tid); self.addCleanup(turnend.unstart, s, tid)
            sess = general.start_session(s, tid, pick='cli:claude')
            self.assertFalse(sess.waiting())
            self.assertFalse(sess.info()['waiting'])


class TheBoardCardShowsTheAnswerTests(unittest.TestCase):
    def test_a_parked_chat_card_carries_its_turns_answer_from_the_start(self):
        s = MemoryStore(); a_claude(self); tid = researcher(s)
        seen = turn(s, tid, REPLY)
        sess = seen['session']
        self.assertTrue(sess.waiting())
        with mock.patch.object(server, 'store', s), mock.patch.dict(terminal.SESSIONS, {sess.sid: sess}, clear=True):
            rows = TestClient(server.app).get('/api/runs/live').json()['data']
        card = next(r for r in rows if r['TaskId'] == tid)
        self.assertTrue(card['said'].startswith('Hi Paula,'))
        self.assertEqual(card['said'], ws.status(s, tid)['said'])


class TheCliFinishesInItsTurnTests(unittest.TestCase):
    def test_background_work_is_off_for_a_headless_turn_and_nothing_wakes_it_after_its_answer(self):
        "A headless CLI is not woken by work it left in the background, so its turn runs with background work - and its own memory folder - off."
        from taskuary import clis
        s = MemoryStore(); a_claude(self)
        seen = turn(s, researcher(s), "I have the mail side. I'm waiting for the app walkthrough to finish, and then I'll write the brief.")
        self.assertEqual(seen['env'].get('CLAUDE_CODE_DISABLE_BACKGROUND_TASKS'), '1')
        self.assertEqual(seen['env'].get('CLAUDE_CODE_DISABLE_AUTO_MEMORY'), '1')
        self.assertEqual(clis.HEADLESS_ENV, {'CLAUDE_CODE_DISABLE_BACKGROUND_TASKS': '1', 'CLAUDE_CODE_DISABLE_AUTO_MEMORY': '1'})
        self.assertEqual(len(seen['prompts']), 1, 'one turn: no reading of its words starts another')


if __name__ == '__main__': unittest.main()
