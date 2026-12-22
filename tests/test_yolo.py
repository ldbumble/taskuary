"""RUN WITHOUT ASKING, ONE TASK (the owner, 2026-12-20: "on the new tab where you start a task it should have yolo mode but yes sending things,
paying money need approval. so this is only for that task"): every card his task raises is pressed for him as it stands, by his press's own
road; what speaks for him or pays still waits, and a task he did not set asks as usual."""
import json, shutil, threading, time, unittest
from pathlib import Path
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

    def test_failed_worker_start_allows_a_retry_on_the_waiting_card(self):
        rv = self.hold('git reset --hard HEAD~1')
        with mock.patch.object(threading.Thread, 'start', side_effect=RuntimeError('no worker')):
            with self.assertRaisesRegex(RuntimeError, 'no worker'):
                yolo.turn(self.s, self.tid, True)
        self.assertTrue(yolo.on(self.s, self.tid))
        self.assertIsNotNone(cardrow.waiting(self.s, self.tid))
        self.assertEqual(self.ran, [])
        yolo.turn(self.s, self.tid, False)
        with mock.patch.object(yolo, 'check', return_value={'yes': True, 'why': 'Requested'}):
            yolo.turn(self.s, self.tid, True)
            self.settle()
        self.assertEqual(self.s.get_review(rv['ReviewId'])['Status'], 'approved')
        self.assertEqual(self.ran, ['git reset --hard HEAD~1'])
        self.assertIsNone(cardrow.waiting(self.s, self.tid))

    def test_turned_off_it_asks_again(self):
        yolo.turn(self.s, self.tid, True); yolo.turn(self.s, self.tid, False)
        self.assertEqual(self.hold('git reset --hard HEAD~1')['Status'], 'pending')

    def test_turned_off_during_the_second_look_leaves_the_card_for_him(self):
        rv = self.hold('git reset --hard HEAD~1')
        def check(store, tid, rvs):
            yolo.turn(store, tid, False)
            return {'yes': True, 'why': 'Part of the task'}
        with mock.patch.object(yolo, 'check', side_effect=check) as judge:
            yolo.turn(self.s, self.tid, True)
            self.settle()
        judge.assert_called_once()
        self.assertFalse(yolo.on(self.s, self.tid))
        current = self.s.get_review(rv['ReviewId'])
        self.assertEqual((current['Status'], current['Auto'], self.ran), ('pending', None, []))
        self.assertIsNotNone(cardrow.waiting(self.s, self.tid))

    def test_a_connection_that_reaches_people_or_money_waits_and_a_database_write_goes(self):
        def card(t, **p): return {'Kind': 'action', 'Status': 'pending', 'TaskId': self.tid, 'DraftText': json.dumps({'action': 'run_tool', 'type': t, **p})}
        self.assertFalse(yolo.goes(self.s, card('slack_post', text='hi')))
        self.assertFalse(yolo.goes(self.s, card('linkedin_post', text='hi')))
        self.assertFalse(yolo.goes(self.s, card('robinhood_order')))
        self.assertFalse(yolo.goes(self.s, card('mcp', tool='send')))
        self.assertTrue(yolo.goes(self.s, card('mssql', query='UPDATE t SET a=1 WHERE id=2')))
        # ...a change to one of his skills is his own files, nobody reached: pressed for him (the owner, 2026-12-22: ten presses on one such task, four of them skills)
        self.assertTrue(yolo.goes(self.s, {'Kind': 'action', 'Status': 'pending', 'TaskId': self.tid, 'DraftText': json.dumps({'action': 'change_skill', 'adds_skill': {'slug': 'portal-release'}})}))
        self.assertFalse(yolo.goes(self.s, {'Kind': 'action', 'Status': 'pending', 'DraftText': json.dumps({'action': 'questions'})}))
        self.assertFalse(yolo.goes(self.s, {'Kind': 'reply', 'Status': 'pending', 'DraftText': 'Dear Erin'}))

    def judged(self, approve, why):
        return mock.patch('taskuary.llm.build_llm', return_value=object()), \
            mock.patch('taskuary.llm.ask_json', return_value=SimpleNamespace(data={'approve': approve, 'why': why}))

    def test_the_second_look_holds_what_he_would_not_approve_and_says_why_on_the_card(self):
        from taskuary import card
        yolo.turn(self.s, self.tid, True)
        a, b = self.judged(False, 'It throws away commits the task did not make.')
        with a, b: rv = self.hold('git reset --hard HEAD~1')
        self.assertEqual(rv['Status'], 'pending'); self.assertEqual(self.ran, [])
        self.assertEqual(card.view(self.s, rv)['auto'], 'Run without asking held it for you: It throws away commits the task did not make')
        with a, b: yolo.soon(self.s, self.tid); self.settle()                      # ...asked once: the held card stays his
        self.assertEqual(self.s.get_review(rv['ReviewId'])['Status'], 'pending')

    def test_what_it_would_approve_is_pressed_and_the_card_says_who_pressed_it(self):
        from taskuary import card
        yolo.turn(self.s, self.tid, True)
        a, b = self.judged(True, 'Resets the task branch it is working on.')
        with a, b: rv = self.hold('git reset --hard HEAD~1')
        self.assertEqual(rv['Status'], 'approved'); self.assertEqual(self.ran, ['git reset --hard HEAD~1'])
        self.assertEqual(card.view(self.s, rv)['auto'], 'Approved by Run without asking: Resets the task branch it is working on')

    def test_the_second_look_is_shown_the_tasks_own_folders(self):
        """The owner, 2026-12-22: Run without asking held three cards that deleted the checkout and folders the task's own agent had made.
        The decision model is told which folders are the task's own work, so cleaning up there reads as the job it is."""
        from taskuary import outputs
        yolo.turn(self.s, self.tid, True)
        a, b = self.judged(True, 'Cleans up its own scratch checkout.')
        with a, b as ask: self.hold(f'rm -rf {outputs.work_folder(self.tid)}/checkout')
        self.assertIn(str(outputs.work_folder(self.tid)), ask.call_args.args[2])

    def test_no_decision_model_is_the_codes_yes_said_as_not_checked(self):
        from taskuary import card
        yolo.turn(self.s, self.tid, True)
        with mock.patch('taskuary.llm.build_llm', return_value=None): rv = self.hold('git reset --hard HEAD~1')
        self.assertEqual(rv['Status'], 'approved')
        self.assertIn(yolo.NOT_CHECKED, card.view(self.s, rv)['auto'])

    def test_his_own_press_says_nothing_of_run_without_asking(self):
        from taskuary import card
        self.assertEqual(card.view(self.s, self.hold('git reset --hard HEAD~1'))['auto'], '')


class SameApproval(unittest.TestCase):
    """THE SAME APPROVAL IS ASKED ONCE (the owner, 2026-12-22: "it keeps asking the same approval? and this is with runs without asking on. this
    should go even for asks first"): his task ran one script as him; each run failed after his press, and each try again was a new card."""
    def setUp(self):
        import tempfile
        self.s = MemoryStore(); self.tid = Factory(self.s).task('Find out why the portal is slow')
        self.dir = Path(tempfile.mkdtemp()); self.addCleanup(shutil.rmtree, self.dir, True)
        self.write('look.py', 'import helper\nprint("look")'); self.write('helper.py', 'N = 1'); self.write('other.py', 'print("other")')
        self.line, self.ran, self.rc = 'python look.py', [], 1
        def run(argv, *a, **k): self.ran.append(argv[-1]); return SimpleNamespace(returncode=self.rc, stdout=b'timed out', stderr=b'')
        for p in (mock.patch.object(sg.subprocess, 'run', run), ran_by(run), mock.patch.object(sg, '_tell', lambda *a, **k: None),
                  mock.patch('taskuary.llm.build_llm', return_value=object()),
                  mock.patch('taskuary.llm.ask_json', return_value=SimpleNamespace(data={'approve': False, 'why': 'It reaches a live system.'}))):
            p.start(); self.addCleanup(p.stop)

    def write(self, f, t): (self.dir / f).write_text(t)
    def ask(self, line=None, cwd=None):
        sg.command_for(self.s, self.tid, line or self.line, str(cwd or self.dir)); Yolo.settle(self)
        return self.s._rows("SELECT * FROM review WHERE TaskId=? AND Kind='action' ORDER BY ReviewId", (self.tid,))[-1]
    def press(self, rv):
        from taskuary import verdicts
        try: verdicts.decide(self.s, rv, 'approve', None, None, 'owner')
        except Exception: pass                        # ...its run failed: the shape
        Yolo.settle(self)

    def test_a_retry_of_what_he_approved_runs_with_no_second_press_in_both_modes(self):
        from taskuary import card
        for yolo_on in (False, True):
            with self.subTest(yolo=yolo_on):
                self.tid = Factory(self.s).task('Find out why the portal is slow'); yolo.turn(self.s, self.tid, yolo_on); self.ran.clear()
                rv = self.ask(); self.assertEqual((rv['Status'], self.ran), ('pending', []), 'the first is his press')
                self.press(rv); self.assertEqual(len(self.ran), 1)
                rv = self.ask()
                self.assertNotEqual(rv['Status'], 'pending'); self.assertEqual(len(self.ran), 2, 'the retry ran')
                self.assertEqual(card.view(self.s, rv)['auto'], 'Your earlier yes to this same command on this task')
                self.assertIsNone(cardrow.waiting(self.s, self.tid))

    def test_a_changed_script_is_asked_again_and_says_so_unless_the_task_runs_without_asking(self):
        self.press(self.ask()); self.write('helper.py', 'N = 2')          # ...a file it imports, not the one the line names
        rv = self.ask(); self.assertEqual((rv['Status'], len(self.ran)), ('pending', 1))
        self.assertIn('changed since', json.loads(rv['DraftText'])['why'])
        yolo.turn(self.s, self.tid, True); Yolo.settle(self)
        self.assertNotEqual(self.s.get_review(rv['ReviewId'])['Status'], 'pending'); self.assertEqual(len(self.ran), 2)

    def test_his_yes_covers_that_command_only(self):
        self.press(self.ask())
        for line in ('python look.py --all', 'python other.py'): self.assertEqual(self.ask(line)['Status'], 'pending', line); self.s.cx.execute("UPDATE review SET Status='rejected' WHERE Status='pending'")
        self.tid = Factory(self.s).task('Another task'); self.assertEqual(self.ask()['Status'], 'pending', 'nor another task')
        self.assertEqual(len(self.ran), 1)

    def test_a_secret_is_asked_every_time(self):
        self.write('.env', 'X=1')
        for _ in range(2):
            rv = self.ask('python look.py; Get-Content .env'); self.assertEqual(rv['Status'], 'pending')
            self.assertFalse([k for k in json.loads(rv['DraftText'])['keys'] if k.startswith('as him')])
            self.press(rv)

    def test_a_strangers_task_and_a_dismissed_card_give_no_yes(self):
        rv = self.ask(); self.s.decide_review(rv['ReviewId'], 'rejected', None, 'owner', 'no')
        self.assertEqual(self.ask()['Status'], 'pending', 'his no is no yes')
        self.press(self.s._rows("SELECT * FROM review WHERE Status='pending'")[-1])
        with mock.patch('taskuary.gate.theirs', return_value=True):
            self.assertFalse(yolo.approved_before(self.s, {**rv, 'Status': 'pending'}))

    def test_the_second_look_reads_the_script_it_judges(self):
        from taskuary import llm
        yolo.turn(self.s, self.tid, True); self.ask()
        self.assertIn('print("look")', llm.ask_json.call_args.args[2])


if __name__ == '__main__': unittest.main()
