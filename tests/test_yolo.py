"""RUN WITHOUT ASKING, ONE TASK (the owner, 2026-12-20: "on the new tab where you start a task it should have yolo mode but yes sending things,
paying money need approval. so this is only for that task"): every card his task raises is pressed for him as it stands, by his press's own
road; what speaks for him or pays still waits, and a task he did not set asks as usual."""
import json, threading, time, unittest
from types import SimpleNamespace
from unittest import mock

from taskuary import cardrow, shellgate as sg, yolo
from taskuary.store import MemoryStore
from taskuary.testing import Factory, ran_by

HELD = r'C:\work\portal'


class Yolo(unittest.TestCase):
    def setUp(self):
        self.s = MemoryStore(); self.tid = Factory(self.s).task('Finish the portal release')
        self.ran = []
        def run(argv, **k): self.ran.append(argv[-1]); return SimpleNamespace(returncode=0, stdout=b'ok', stderr=b'')
        for p in (mock.patch.object(sg.subprocess, 'run', run), ran_by(run), mock.patch.object(sg.os.path, 'isdir', lambda p: p == HELD),
                  mock.patch.object(sg, 'git_bash', return_value='bash'), mock.patch.object(sg, '_tell', lambda *a, **k: None)):
            p.start(); self.addCleanup(p.stop)

    def settle(self):
        for _ in range(100):
            if not any(t.name.startswith('yolo-') for t in threading.enumerate()): return
            time.sleep(0.05)

    def hold(self, cmd):
        sg.check(self.s, self.tid, 'run1', cmd, 'Bash', HELD); self.settle()
        return self.s._rows("SELECT * FROM review WHERE TaskId=? AND Kind='action' ORDER BY ReviewId", (self.tid,))[-1]

    def test_a_task_that_asks_as_usual_keeps_its_card(self):
        rv = self.hold('git reset --hard HEAD~1')
        self.assertEqual(rv['Status'], 'pending'); self.assertEqual(self.ran, [])

    def test_on_his_yolo_task_a_card_is_pressed_for_him_and_runs_exactly_as_shown(self):
        yolo.turn(self.s, self.tid, True)
        rv = self.hold('git reset --hard HEAD~1')
        self.assertEqual(rv['Status'], 'approved'); self.assertEqual(self.ran, ['git reset --hard HEAD~1'])
        self.assertIsNone(cardrow.waiting(self.s, self.tid))

    def test_what_speaks_for_him_still_waits_for_his_press(self):
        yolo.turn(self.s, self.tid, True)
        rv = self.hold('gh pr comment 12 --repo northwind/ledger --body "ready"')
        self.assertIn('post', json.loads(rv['DraftText'])['kinds'])
        self.assertEqual(rv['Status'], 'pending'); self.assertEqual(self.ran, [])

    def test_turned_on_mid_task_it_presses_the_card_that_waits_now(self):
        rv = self.hold('git reset --hard HEAD~1')
        self.assertEqual(rv['Status'], 'pending')
        yolo.turn(self.s, self.tid, True); self.settle()
        self.assertEqual(self.s.get_review(rv['ReviewId'])['Status'], 'approved')

    def test_turned_off_it_asks_again(self):
        yolo.turn(self.s, self.tid, True); yolo.turn(self.s, self.tid, False)
        self.assertEqual(self.hold('git reset --hard HEAD~1')['Status'], 'pending')

    def test_a_connection_that_reaches_people_or_money_waits_and_a_database_write_goes(self):
        def card(t, **p): return {'Kind': 'action', 'Status': 'pending', 'TaskId': self.tid, 'DraftText': json.dumps({'action': 'run_tool', 'type': t, **p})}
        self.assertFalse(yolo.goes(self.s, card('slack_post', text='hi')))
        self.assertFalse(yolo.goes(self.s, card('linkedin_post', text='hi')))
        self.assertFalse(yolo.goes(self.s, card('robinhood_order')))
        self.assertFalse(yolo.goes(self.s, card('mcp', tool='send')))
        self.assertTrue(yolo.goes(self.s, card('mssql', query='UPDATE t SET a=1 WHERE id=2')))
        self.assertFalse(yolo.goes(self.s, {'Kind': 'action', 'Status': 'pending', 'DraftText': json.dumps({'action': 'questions'})}))
        self.assertFalse(yolo.goes(self.s, {'Kind': 'reply', 'Status': 'pending', 'DraftText': 'Dear Erin'}))


if __name__ == '__main__': unittest.main()
