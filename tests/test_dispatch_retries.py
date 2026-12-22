"""Capacity counts every live session, and a start that fails is retried a bounded number of times (PW-084 to PW-089).

A queued start that failed was retried whenever some unrelated session ended, forever, with the
same error each time; a direct auto-start that failed wrote one line and was never tried again.
Now every live coding or general session counts toward the shared capacity - idle at a prompt or
stopped at an approval too - and a startup failure is a recorded attempt: at most two automatic
retries after the first try (three attempts), with bounded backoff, the attempt count, last error
and next-attempt time persisted so a restart cannot reset the budget. Configuration failures (an
unknown agent, a missing repository or worker, a permission problem) become "needs you" at once
instead of burning blind retries; a capacity wait is not an attempt. After exhaustion the task and
its error stay visible, automatic attempts stop, and the owner has Retry (a new bounded cycle) and
Cancel queued start (the pending dispatch goes, the task stays). Other queued tasks keep moving.
"""
import unittest
from datetime import datetime, timedelta
from types import SimpleNamespace
from unittest import mock
from fastapi.testclient import TestClient

from taskuary import blackboard as bb, general, ingest, server, terminal as term
from taskuary.store import MemoryStore
from taskuary.testing import Factory


def fake_session(tid, alive=True, phase='working', agent='coding'):
    return SimpleNamespace(alive=alive, task_id=tid, cwd=r'C:\code\repo', agent=agent, label=agent, started='2026-09-06 09:00:00',
                           files=lambda: [], info=lambda tail=0: {'sid': 'fake', 'taskId': tid}, phase=lambda: phase, waiting=lambda: phase == 'parked')


def past(): return (datetime.now() - timedelta(seconds=1)).strftime('%Y-%m-%d %H:%M:%S')


class Base(unittest.TestCase):
    def setUp(self):
        self.s = MemoryStore(); self.fx = Factory(self.s)
        self._sessions = dict(term.SESSIONS); term.SESSIONS.clear()
        p = mock.patch.object(bb.threading, 'Timer'); self.timer = p.start(); self.addCleanup(p.stop)   # retries are scheduled, not slept for
    def tearDown(self): term.SESSIONS.clear(); term.SESSIONS.update(self._sessions)
    def task(self, title='Fix the cron', kind='coding'): return self.fx.task(title=title, summary='reports cron is broken', kind=kind)
    def row(self, tid): return self.s.get_dispatch(tid)
    def comments(self, tid): return [c['Body'] for c in self.s.list_comments(tid)]
    def due(self, tid): self.s._exec('UPDATE dispatchq SET NextAt=? WHERE TaskId=?', (past(), tid))


class CapacityTests(Base):
    def test_only_a_working_session_holds_a_slot(self):
        # the owner, 2026-11-08: an agent waiting on you must not hold up another one starting - only WORKING sessions count
        t1, t2, t3, t4, t6 = self.task('a'), self.task('b'), self.task('c', 'general'), self.task('d'), self.task('f')
        term.SESSIONS['w'] = fake_session(t1, phase='working')
        term.SESSIONS['p'] = fake_session(t2, phase='parked')                      # waiting on the owner: no slot
        term.SESSIONS['g'] = fake_session(t3, agent='assistant')                    # a general session counts the same
        term.SESSIONS['x'] = fake_session(t4, alive=False)                          # ended: not counted
        term.SESSIONS['v'] = fake_session(t6, phase='working')
        self.assertEqual(bb.live_count(), 3)
        self.s.set_setting('auto_sessions', '3', 't')
        t5 = self.task('e'); self.s.enqueue_dispatch(t5, None, 'coding', 'slot')
        with mock.patch.object(term, 'start_on_task') as start: bb.drain(self.s)
        start.assert_not_called()
        self.assertEqual((self.row(t5)['Attempts'] or 0, self.row(t5).get('State') or 'waiting'), (0, 'waiting'))   # a capacity wait is not an attempt


class RetryTests(Base):
    def test_a_failed_start_is_failed_once_and_never_started_again_by_itself(self):
        """Locked rule 3: Taskuary starts nothing by itself. Whatever the cause - a spawn that failed, an agent that is not set up - the start
        is failed at once, said in one line, no try is put on a clock, and the queue goes on to the next task."""
        for err in (RuntimeError('pty spawn failed'), ValueError('unknown agent: codex')):
            self.timer.reset_mock()
            t1, t2 = self.task(str(err)[:10]), self.task('fine'); started = []
            self.s.enqueue_dispatch(t1, None, 'coding', 'slot'); self.s.enqueue_dispatch(t2, None, 'coding', 'slot')
            def first(s, tid, *a, **k):
                if tid == t1: raise err
                started.append(tid)
            with mock.patch.object(term, 'start_on_task', side_effect=first) as start:
                bb.drain(self.s)
                row = self.row(t1)
                self.assertEqual((row['Attempts'], row['State'], row['NextAt']), (1, 'failed', None)); self.assertIn(str(err), row['LastError'])
                self.assertEqual(len([c for c in self.comments(t1) if c.startswith("Couldn't start")]), 1, self.comments(t1))
                self.assertEqual(started, [t2]); self.assertIsNone(self.row(t2))
                self.due(t1); bb.drain(self.s); bb.drain(self.s)
                self.assertEqual([c.args[1] for c in start.call_args_list].count(t1), 1)        # ...and no pass tries it again
            self.assertEqual(self.s.get_task(t1)['Status'], 'open')
            self.assertFalse([c.args[0] for c in self.timer.call_args_list if c.args and c.args[0] > 1], 'no try waits on a clock')

    def test_a_bookkeeping_failure_after_the_session_started_is_not_a_failed_start_and_never_duplicates_it(self):
        tid = self.task(); self.s.enqueue_dispatch(tid, None, 'coding', 'slot')
        live = fake_session(tid)
        def start(store, task_id, *a, **k):
            term.SESSIONS['live'] = live
            raise RuntimeError('comment write failed after start')                 # the launch happened; what came after did not
        with mock.patch.object(term, 'start_on_task', side_effect=start) as launch: bb.drain(self.s)
        self.assertIsNone(self.row(tid))                                            # reconciled: the session exists, the row goes
        self.assertTrue(any(c.startswith('Started, but noting it afterwards failed') for c in self.comments(tid)))
        with mock.patch.object(term, 'start_on_task') as launch2: bb.drain(self.s)
        launch2.assert_not_called()

    def test_a_direct_auto_start_that_fails_is_failed_the_same_way(self):
        tid = self.task()
        with mock.patch.object(term, 'start_on_task', side_effect=RuntimeError('pty spawn failed')), \
             mock.patch.object(bb, 'target_cwd', return_value=None):
            ingest._auto_code(self.s, tid)
        self.assertEqual((self.row(tid)['Attempts'], self.row(tid)['State']), (1, 'failed'))
        gid = self.task('general one', 'general')
        with mock.patch.object(general, 'start_session', side_effect=RuntimeError('no CLI login')):
            ingest._auto_general(self.s, gid)
        self.assertEqual((self.row(gid)['Attempts'], self.row(gid)['State']), (1, 'failed'))
        self.assertTrue(any("Couldn't start: no CLI login" in c for c in self.comments(gid)))


class OwnerControlsTests(Base):
    def setUp(self):
        super().setUp()
        p = mock.patch.object(server, 'store', self.s); p.start(); self.addCleanup(p.stop)
        self.c = TestClient(server.app)

    def exhausted(self):
        tid = self.task(); self.s.enqueue_dispatch(tid, None, 'coding', 'slot')
        with mock.patch.object(term, 'start_on_task', side_effect=ValueError('unknown agent: x')): bb.drain(self.s)
        self.assertEqual(self.row(tid)['State'], 'failed'); return tid

    def test_a_queued_general_launch_that_fails_keeps_its_row_and_never_says_started(self):
        """PW-073/085/088: _start_general swallowed its failure, so the drain cleared the row and wrote
        "Started from the dispatch queue" over a launch that never happened - the retry budget was lost."""
        tid = self.task('Read the policy', kind='general'); self.s.enqueue_dispatch(tid, None, 'assistant', 'slot')
        with mock.patch.object(general, 'start_session', side_effect=RuntimeError('assistant down')): bb.drain(self.s)
        row = self.row(tid)
        self.assertIsNotNone(row, 'the queue row survives the failed launch')
        self.assertEqual((row['State'], row['Attempts']), ('failed', 1))
        self.assertFalse(any(c.startswith('Started') for c in self.comments(tid)))

    def test_a_queued_start_whose_first_turn_dies_mid_turn_promises_no_retry(self):
        """Walk 14, 2026-11-24 (invented people): a full house queued the owner's own note "renew the domain"; the drain opened its Codex agent,
        which died 1.3 s into its first turn. The turn said "the turn was not run again - type to carry on" with Try again, and the failed-start
        path wrote "trying again at 02:57 (try 1 of 3)" under it - nothing ran in 17 minutes. A turn cut part-way is never run again by itself:
        one line says so, the start is no longer owed, and no retry is armed."""
        from taskuary.acp import DiedMidTurn
        from taskuary.clipool import MID_TURN
        tid = self.task('Renew the domain before Dec 1', kind='general'); self.s.enqueue_dispatch(tid, None, 'assistant', 'slot')
        ses = mock.Mock(); ses.send_prompt.side_effect = DiedMidTurn(MID_TURN, 'sid-1')
        with mock.patch.object(ingest, 'first_ask', return_value='Remember to renew the domain before Dec 1.'), \
             mock.patch.object(general, 'start_session', return_value=ses): bb.drain(self.s)
        ses.send_prompt.assert_called_once()
        self.assertIsNone(self.row(tid), 'no start is owed: the turn ran')
        self.assertFalse(any('trying again' in c or 'try 1 of 3' in c or c.startswith('Started') for c in self.comments(tid)), self.comments(tid))
        self.timer.assert_not_called()
        bb.drain(self.s); ses.send_prompt.assert_called_once()                    # ...and the next pass runs nothing again

    def test_duplicate_retry_while_full_only_announces_one_cycle(self):
        tid = self.task()
        self.s.enqueue_dispatch(tid, None, 'coding', 'capacity')
        url = f'/api/tasks/{tid}/dispatch/retry'
        with mock.patch.object(ingest, 'has_room', return_value=False), \
             mock.patch.object(bb, 'drain', wraps=bb.drain) as drain, \
             mock.patch.object(term, 'start_on_task') as launch:
            for cycle in (1, 2):
                self.s.dispatch_failed(tid, 'worker unavailable', max_attempts=1)
                for _ in range(2):
                    self.assertEqual(self.c.post(url).json()['queued']['state'], 'waiting')
                self.assertEqual(self.row(tid)['State'], 'waiting')
                self.assertEqual(sum(c.startswith('Retrying the start') for c in self.comments(tid)), cycle)
                self.assertEqual(drain.call_count, cycle)
            launch.assert_not_called()

    def test_his_start_tries_again(self):
        tid = self.exhausted()
        with mock.patch.object(term, 'start_on_task', return_value={'sid': 's1'}) as start:
            r = self.c.post(f'/api/tasks/{tid}/dispatch/retry')
        self.assertEqual(r.status_code, 200); start.assert_called_once(); self.assertIsNone(self.row(tid))
        tid2 = self.exhausted()
        with mock.patch.object(term, 'start_on_task', side_effect=RuntimeError('still down')):
            self.c.post(f'/api/tasks/{tid2}/dispatch/retry')
        self.assertEqual((self.row(tid2)['Attempts'], self.row(tid2)['State']), (1, 'failed'))     # his press ran one try, counted afresh

    def test_cancel_removes_the_pending_start_and_keeps_the_task(self):
        tid = self.exhausted()
        r = self.c.delete(f'/api/tasks/{tid}/dispatch')
        self.assertEqual(r.status_code, 200); self.assertIsNone(self.row(tid))
        self.assertEqual(self.s.get_task(tid)['Status'], 'open')
        self.assertTrue(any('Cancelled the queued start' in c for c in self.comments(tid)))
        self.assertEqual(self.c.delete(f'/api/tasks/{tid}/dispatch').status_code, 404)

    def test_cancel_after_queue_snapshot_prevents_launch(self):
        tid = self.task()
        self.s.enqueue_dispatch(tid, None, 'coding', 'slot')
        def cancel_then_free(store):
            self.assertEqual(self.c.delete(f'/api/tasks/{tid}/dispatch').status_code, 200)
            return True
        with mock.patch.object(ingest, 'has_room', side_effect=cancel_then_free), mock.patch.object(term, 'start_on_task') as launch:
            bb.drain(self.s)
            launch.assert_not_called()
        self.assertIsNone(self.row(tid))
        self.assertFalse(any(c.startswith('Started -') for c in self.comments(tid)))

    def test_stale_start_cleanup_keeps_replacement_turn_on_waiting_task(self):
        tid = self.task(kind='general')
        self.s.enqueue_dispatch(tid, None, 'assistant', 'slot')
        def replace_then_free(store):
            self.assertEqual(self.c.delete(f'/api/tasks/{tid}/dispatch').status_code, 200)
            store.update_task(tid, {'Status': 'waiting'}, 'test')
            store.enqueue_dispatch(tid, None, 'assistant', 'slot', brief='New context', turn='replan')
            return True
        with mock.patch.object(ingest, 'has_room', side_effect=replace_then_free), mock.patch.object(general, 'run_owed') as run:
            bb.drain(self.s)
            run.assert_not_called()
        self.assertEqual(self.s.get_task(tid)['Status'], 'waiting')
        self.assertIsNotNone(self.row(tid))
        self.assertEqual(self.row(tid)['Brief'], 'New context')

    def test_cancel_during_failed_coding_start_stays_cancelled(self):
        tid = self.task()
        self.s.enqueue_dispatch(tid, None, 'coding', 'slot')
        url = f'/api/tasks/{tid}/dispatch'
        cancelled = []
        def cancel_then_fail(*args, **kwargs):
            cancelled.append(self.c.delete(url).status_code)
            raise RuntimeError('worker unavailable')
        with mock.patch.object(term, 'start_on_task', side_effect=cancel_then_fail) as launch:
            bb.drain(self.s)
            self.assertEqual(cancelled, [200])
            self.assertIsNone(self.row(tid))
            self.assertEqual(self.c.post(url + '/retry').status_code, 404)
            launch.assert_called_once()

    def test_cancel_during_failed_general_start_stays_cancelled(self):
        tid = self.task(kind='general')
        self.s.enqueue_dispatch(tid, None, 'assistant', 'slot')
        url = f'/api/tasks/{tid}/dispatch'
        cancelled = []
        def cancel_then_fail(*args, **kwargs):
            cancelled.append(self.c.delete(url).status_code)
            raise RuntimeError('worker unavailable')
        with mock.patch.object(general, 'start_session', side_effect=cancel_then_fail) as launch:
            bb.drain(self.s)
            self.assertEqual(cancelled, [200])
            self.assertIsNone(self.row(tid))
            self.assertEqual(self.c.post(url + '/retry').status_code, 404)
            launch.assert_called_once()

    def test_successful_start_keeps_turn_queued_during_first_prompt(self):
        tid = self.task(kind='general')
        self.s.enqueue_dispatch(tid, None, 'assistant', 'slot')
        session = mock.Mock()
        def replace(*args, **kwargs):
            self.assertEqual(self.c.delete(f'/api/tasks/{tid}/dispatch').status_code, 200)
            self.s.enqueue_dispatch(tid, None, 'assistant', 'slot', brief='New context', turn='replan')
        session.send_prompt.side_effect = replace
        with mock.patch.object(ingest, 'first_ask', return_value='First prompt'), mock.patch.object(general, 'start_session', return_value=session):
            bb.drain(self.s)
        session.send_prompt.assert_called_once()
        self.assertEqual(sum(c.startswith('Started -') for c in self.comments(tid)), 1)
        self.assertIsNotNone(self.row(tid))
        self.assertEqual(self.row(tid)['Brief'], 'New context')

    def test_cancel_and_requeue_during_capacity_check_preserves_new_agent(self):
        tid = self.task()
        self.s.enqueue_dispatch(tid, None, 'coding', 'slot')
        def replace_then_free(store):
            self.assertEqual(self.c.delete(f'/api/tasks/{tid}/dispatch').status_code, 200)
            store.enqueue_dispatch(tid, None, 'replacement', 'slot')
            return True
        with mock.patch.object(term, 'start_on_task') as launch:
            with mock.patch.object(ingest, 'has_room', side_effect=replace_then_free):
                bb.drain(self.s)
            launch.assert_not_called()
            self.assertEqual(self.row(tid)['Agent'], 'replacement')
            with mock.patch.object(ingest, 'has_room', return_value=True):
                bb.drain(self.s)
                bb.drain(self.s)
            launch.assert_called_once()
            self.assertEqual(launch.call_args.args[2], 'replacement')
        self.assertIsNone(self.row(tid))
        self.assertEqual(sum(c.startswith('Started -') for c in self.comments(tid)), 1)

    def test_the_task_list_shows_the_failure_state(self):
        tid = self.exhausted()
        rows = self.c.get('/api/tasks').json()['data']
        q = next(t for t in rows if t['TaskId'] == tid)['Queued']
        self.assertEqual((q['state'], q['attempts']), ('failed', 1)); self.assertIn('unknown agent', q['lastError'])


class WorkedStartTests(Base):
    """The owner's live app, 2026-11-23: a start of a task whose agent had worked it (the queue's retry, a full house's queued start, a
    restart) opened its old conversation, wrote "it carries on the conversation already open here", sent no turn - and the mail that had
    come in since sat unheard until the session idled out. Every start hands the agent what it was never given, or opens nothing."""
    def worked(self):
        tid = self.task('Offsite venue', 'general'); self.s.enqueue_dispatch(tid, None, 'assistant', 'slot'); return tid
    def drain(self, ses):
        with mock.patch.object(general, 'history', return_value=[{'role': 'assistant', 'content': 'Two venues look right.'}]), \
             mock.patch.object(general, 'start_session', return_value=ses) as start, mock.patch.object(ingest, '_spawn', lambda f, *a, **k: f(*a, **k)):
            bb.drain(self.s)
        return start

    def test_a_queued_start_of_a_worked_task_hands_its_agent_the_mail_it_never_heard(self):
        tid = self.worked(); ses = mock.Mock()
        mid = self.s.add_message({'TaskId': tid, 'ExternalId': 'w1', 'Channel': 'email', 'Subject': 'Re: Offsite venue', 'Status': 'routed',
                                  'FromName': 'Erin Blake', 'FromEmail': 'erin@northwind.example', 'BodyText': 'The Quay Hall can take 40 on March 12.'})
        from taskuary import events, senders
        from tests.waiting import until
        senders.vouch(self.s, [self.s.get_message(mid)])                 # ...a colleague he knows: a stranger's mail stays held, whatever starts
        with mock.patch.object(general, 'history', return_value=[{'role': 'assistant', 'content': 'Two venues look right.'}]), \
             mock.patch.object(general, 'start_session', return_value=ses), mock.patch.object(ingest, '_spawn', lambda f, *a, **k: f(*a, **k)):
            bb.drain(self.s)
            self.assertTrue(until(lambda: ses.send_prompt.called, 5))            # ...woken by the one road (general.to_agent), on a thread of its own
        ses.send_prompt.assert_called_once()
        # ...and the turn it wakes reads the mail from the task's events, past its cursor
        self.assertIn('Quay Hall', events.take(self.s, tid)[0]); self.assertIn(mid, [e.get('mid') for e in events.pending(self.s, tid)])
        self.assertIsNone(self.row(tid))
        self.assertFalse(any('carries on the conversation' in c for c in self.comments(tid)), self.comments(tid))

    def test_a_start_with_nothing_unheard_opens_no_session_and_says_nothing(self):
        tid = self.worked(); ses = mock.Mock(); n = len(self.comments(tid))
        start = self.drain(ses)
        start.assert_not_called(); ses.send_prompt.assert_not_called()
        self.assertIsNone(self.row(tid)); self.assertEqual(self.comments(tid)[n:], [])


class FreedSlotTests(Base):
    """The stress round, 2026-11-10: a turn queued behind a full house of assistants (ingest.queue_turn) waited for a CODING session to end,
    a quick call to finish or a retry timer - an assistant's turn ending or idling out freed its slot and started nothing - and after a restart
    only a start backing off from a failure was re-armed, so what waited for a slot waited for an unrelated event."""
    def test_an_assistant_turn_ending_runs_what_waited_for_its_slot(self):
        busy, waits = self.task('busy', 'general'), self.task('waits', 'general')
        self.s.enqueue_dispatch(waits, None, 'assistant', 'slot', brief='THE THREAD CHANGED', turn='replan')
        with mock.patch.object(general, '_selected', return_value=('api:test', 'Test', 'm')): sess = general.GeneralSession(self.s, busy)
        with mock.patch.object(general.llm_mod, 'build_llm', return_value=lambda system, user, **kw: 'Done.'), mock.patch.object(bb, 'drain_later') as dl:
            sess.send_prompt('look at it')
        dl.assert_called()

    def test_failed_start_waits_for_retry_across_restart_and_slot_release(self):
        tid = self.task('failed', 'general')
        self.s.enqueue_dispatch(tid, None, 'assistant', 'slot', turn=general.TURN_OWED)
        self.s.dispatch_failed(tid, 'could not start', permanent=True)
        with mock.patch.object(bb.threading, 'Thread') as worker:
            bb.schedule_due(self.s, startup=True)
            bb.freed(self.s, tid)
            worker.assert_not_called()
            self.timer.assert_not_called()
        self.assertEqual(self.row(tid)['State'], 'failed')
        self.s.dispatch_retry(tid)
        bb.schedule_due(self.s, startup=True)
        self.timer.assert_called_once()

    def test_slot_release_leaves_setup_waits_to_their_clock_or_repair(self):
        tid = self.task('setup', 'general')
        self.s.enqueue_dispatch(tid, None, 'assistant', 'setup', turn=general.SETUP_TURN)
        for deadline in ((datetime.now() + timedelta(minutes=5)).isoformat(sep=' '), general.NO_CLOCK):
            self.s._exec("UPDATE dispatchq SET State='retrying', NextAt=? WHERE TaskId=?", (deadline, tid))
            bb.freed(self.s, tid)
            self.timer.assert_not_called()
            self.assertEqual(self.row(tid)['NextAt'], deadline)
        self.due(tid)
        bb.freed(self.s, tid)
        self.timer.assert_called_once()

    def test_full_queue_keeps_the_next_clock_and_reaches_an_existing_assistant(self):
        blocked, chat = self.task('needs a slot', 'general'), self.task('chat', 'general')
        for tid in (blocked, chat):
            self.s.enqueue_dispatch(tid, None, 'assistant', 'setup', turn=general.SETUP_TURN)
            self.s._exec("UPDATE dispatchq SET State='retrying', NextAt=? WHERE TaskId=?",
                         ((datetime.now() + timedelta(minutes=5)).isoformat(sep=' '), tid))
        self.due(blocked)
        term.SESSIONS['chat'] = fake_session(chat, phase='parked', agent='assistant')
        term.SESSIONS['chat'].mode = 'assistant'
        with mock.patch.object(ingest, 'has_room', return_value=False), mock.patch.object(general, 'retry_turn') as retry:
            bb.drain(self.s)
            retry.assert_not_called()
            self.timer.assert_called_once()
            self.assertGreater(self.timer.call_args.args[0], 290)
            self.due(chat)
            retry.side_effect = lambda store, tid: store.clear_dispatch(tid)
            self.timer.call_args.args[1]()
            retry.assert_called_once_with(self.s, chat)
            self.timer.assert_called_once()
            self.assertEqual(self.row(blocked)['State'], 'retrying')
            self.assertIsNone(self.row(chat))

    def test_restart_arms_only_the_first_wake_then_preserves_the_later_retry(self):
        waiting, later = self.task('waiting'), self.task('later', 'general')
        self.s.enqueue_dispatch(waiting, None, 'coding', 'slot')
        self.s.enqueue_dispatch(later, None, 'assistant', 'setup', turn=general.SETUP_TURN)
        deadline = (datetime.now() + timedelta(minutes=5)).isoformat(sep=' ')
        self.s._exec("UPDATE dispatchq SET State='retrying', NextAt=? WHERE TaskId=?", (deadline, later))
        with mock.patch.object(ingest, 'has_room', return_value=False):
            bb.schedule_due(self.s, startup=True)
            self.assertEqual(self.timer.call_args_list[0].args[0], 5.0)
            self.timer.call_args_list[0].args[1]()
            self.assertEqual(len(self.timer.call_args_list), 2)
            self.assertGreater(self.timer.call_args.args[0], 290)
            self.assertEqual(self.row(later)['NextAt'], deadline)
            self.timer.reset_mock()
            self.due(later)
            bb.schedule_due(self.s, startup=True)
            self.timer.assert_called_once()
            self.assertEqual(self.timer.call_args.args[0], 0.5)

    def test_a_restart_runs_what_waited_for_a_slot(self):
        tid = self.task('waits', 'general'); self.s.enqueue_dispatch(tid, None, 'assistant', 'slot', brief='THE THREAD CHANGED', turn='replan')
        bb.schedule_due(self.s, startup=True)                                     # what the lifespan does on restart
        self.timer.assert_called_once()


if __name__ == '__main__':
    unittest.main()
