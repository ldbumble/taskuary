"""How a batch's session ENDS - the shape of a real incident, with invented people.

The owner opened a session on a one-item batch, asked the agent to merge, and the agent ran `taskuary --item 1 --settled` as a
tool call. Settling the last item wrapped the session from inside that call: the CLI timed out waiting on the wrap, retried,
and the retry wrapped it a second time. The session died mid-turn, two AGENT REPORTs were filed (the second a raw screen dump),
the LAST MESSAGE was the turn BEFORE the merge ("I recommend merging ... waiting on you"), and the task page said nothing
had started "on what came in since" when nothing had come in. Invented repositories only; no model, no pty."""
import unittest
from datetime import datetime, timedelta
from types import SimpleNamespace
from unittest import mock

from taskuary import batch, funnel, selfclose, terminal as term, witness, wrapup, workerstate as ws
from taskuary.store import MemoryStore


def pr(s, repo, n):
    return s.add_message({'ExternalId': f'gh:{repo}#{n}@r1', 'ConversationId': f'gh:{repo}#{n}', 'Channel': 'github',
                          'SourceName': repo, 'Subject': f'{repo}#{n} change {n}', 'FromName': 'erin-blake',
                          'FromEmail': 'erin@northwind.example', 'SentAt': '2026-10-12 07:00:00', 'BodyText': f'fixes {n}',
                          'SourceLink': f'https://github.com/{repo}/pull/{n}', 'Status': 'triaging'})


def ago(minutes=0): return (datetime.now() - timedelta(minutes=minutes)).strftime('%Y-%m-%d %H:%M:%S')


class SessionTest(unittest.TestCase):
    """A batch of two with a live session in it (a fake pty in terminal.SESSIONS, so workerstate sees it as the live run)."""
    def setUp(self):
        self.s = MemoryStore()
        self.tid = batch.create(self.s, 'github', 'northwind/ledger', [self.s.get_message(pr(self.s, 'northwind/ledger', n)) for n in (1, 2)])
        self.sess = SimpleNamespace(sid='s1', task_id=self.tid, alive=True, started=0, started_ts=0, n=5000, agent='coding', witness=None)
        term.SESSIONS['s1'] = self.sess
        self.wraps, self.later, self.ticks = [], [], []
        def wrap(store, tid, **k):
            self.wraps.append(k); store.update_task(tid, {'Status': 'done'}, k.get('actor') or 'x'); self.sess.alive = False
            return {'wrap': 'done'}
        self.p = [mock.patch.object(batch, '_next'), mock.patch.object(wrapup, 'wrap', side_effect=wrap),
                  mock.patch.object(batch, '_later', side_effect=self.later.append),   # the grace after a turn: run by flush()
                  mock.patch.object(batch, '_tick', side_effect=self.ticks.append)]    # the pending close's poll: run by tick()
        for p in self.p: p.start()
        batch.forget(self.tid)

    def tearDown(self):
        for p in self.p: p.stop()
        term.SESSIONS.pop('s1', None); batch.forget(self.tid); selfclose.forget(self.tid)

    def settled(self): return [c for c in self.s.list_comments(self.tid) if c['Body'].startswith('Every item of this batch is settled.')]

    def flush(self):
        while self.later: self.later.pop(0)()

    def tick(self, n=1):
        for _ in range(n):
            if self.ticks: self.ticks.pop(0)()


class MidTurnTests(SessionTest):
    def test_settling_the_last_item_mid_turn_leaves_the_session_and_the_task_open(self):
        ws.record(self.s, self.tid, 's1', 'working', source='hook')              # the agent's turn: its settle is a tool call in it
        batch.report(self.s, self.tid, 1, 'Merged on the owner\'s say-so.', settled=True)
        batch.report(self.s, self.tid, 2, 'Nothing to do.', settled=True)
        batch.report(self.s, self.tid, 2, 'Nothing to do.', settled=True)        # ...and the CLI's retry of the same call
        self.assertEqual(self.wraps, [], 'nothing is wrapped while the agent is still working')
        self.assertTrue(self.sess.alive)
        self.assertNotIn(self.s.get_task(self.tid)['Status'], ('done', 'dropped'))
        self.assertEqual(len(self.settled()), 1, 'the fact is said once, not once per retry')

    def test_when_the_turn_then_ends_the_batch_closes(self):
        ws.record(self.s, self.tid, 's1', 'working', source='hook')
        for n in (1, 2): batch.report(self.s, self.tid, n, 'Done.', settled=True)
        self.assertEqual(self.wraps, [])
        ws.record(self.s, self.tid, 's1', 'turn_end', text='Both reviewed and settled.', source='hook')
        self.flush()
        self.assertEqual(len(self.wraps), 1)
        self.assertTrue(self.wraps[0]['close'])
        self.assertEqual(self.s.get_task(self.tid)['Status'], 'done')

    def test_a_turn_that_ends_with_work_still_running_waits_for_the_next(self):
        ws.record(self.s, self.tid, 's1', 'working', source='hook')
        for n in (1, 2): batch.report(self.s, self.tid, n, 'Done.', settled=True)
        ws.record(self.s, self.tid, 's1', 'turn_end', text='Waiting on the build.', source='hook')
        ws.record(self.s, self.tid, 's1', 'working', source='hook')              # a new turn began before the close got there
        self.flush()
        self.assertEqual(self.wraps, [], 'a turn in flight is never cut off')
        ws.record(self.s, self.tid, 's1', 'turn_end', text='Build passed.', source='hook')
        self.flush()
        self.assertEqual(len(self.wraps), 1)

    def test_an_idle_session_closes_at_the_settle_as_before(self):
        ws.record(self.s, self.tid, 's1', 'working', source='hook')
        ws.record(self.s, self.tid, 's1', 'turn_end', text='Waiting on you.', source='hook')
        for n in (1, 2): batch.act(self.s, self.tid, n, 'settle')                # the owner's own presses, between turns
        self.assertEqual(len(self.wraps), 1)
        self.assertEqual(self.s.get_task(self.tid)['Status'], 'done')

    def test_done_on_a_fully_settled_batch_closes_it(self):
        ws.record(self.s, self.tid, 's1', 'working', source='hook')
        for n in (1, 2): batch.report(self.s, self.tid, n, 'Done.', settled=True)
        out = selfclose.declare(self.s, self.tid, 'Both items reviewed and settled.', agent='coding')
        self.assertTrue(out['ended'], out)
        self.assertEqual(len(self.wraps), 1)
        ws.record(self.s, self.tid, 's1', 'turn_end', text='Done.', source='hook')
        self.flush()
        self.assertEqual(len(self.wraps), 1, 'the pending close does not run a second time')

    def test_done_with_an_item_still_open_is_refused(self):
        ws.record(self.s, self.tid, 's1', 'working', source='hook')
        batch.report(self.s, self.tid, 1, 'Done.', settled=True)
        out = selfclose.declare(self.s, self.tid, 'All done.', agent='coding')
        self.assertFalse(out['closed'])
        self.assertIn('2', out['why'])
        self.assertEqual(self.wraps, [])

    def test_the_seed_lets_the_agent_end_it_once_every_item_is_settled(self):
        with mock.patch.object(batch, '_diff', return_value=('diff --git a/x b/x', 'abc123')):
            seed = batch.seed(self.s, self.tid, 'northwind/ledger')
        self.assertNotIn('Do NOT run --done', seed)
        self.assertIn('taskuary --done', seed)


class PendingCloseTests(SessionTest):
    """A close that waits on the turn is a tag on the task (batch.TAG), not only a note in memory: a restart keeps it, and a
    session that ends on its own while it waits is wrapped - a report from its transcript - before the batch closes."""
    def settle_mid_turn(self):
        ws.record(self.s, self.tid, 's1', 'working', source='hook')
        for n in (1, 2): batch.report(self.s, self.tid, n, 'Done.', settled=True)

    def restart(self):
        "What a restart leaves: no session, no memory - the transcript the session filed, and the task's own row."
        self.s.add_transcript(self.tid, 's1', '$ gh pr view 2\nNothing to do.', agent='coding')
        term.SESSIONS.pop('s1', None); batch.forget(self.tid)
        term.recover_after_restart(self.s)
        return batch.recover(self.s)

    def test_a_deferred_close_is_written_on_the_task_and_cleared_when_it_closes(self):
        self.settle_mid_turn()
        self.assertTrue(self.s.task_has_tag(self.tid, batch.TAG))
        ws.record(self.s, self.tid, 's1', 'turn_end', text='Both settled.', source='hook'); self.flush()
        self.assertFalse(self.s.task_has_tag(self.tid, batch.TAG))

    def test_a_pending_close_survives_a_restart_and_closes_with_a_report(self):
        self.settle_mid_turn()
        self.assertEqual(self.restart(), 1)
        self.assertEqual(len(self.wraps), 1, 'closed through the wrap - its record from the saved transcript - not a bare flip')
        self.assertTrue(self.wraps[0]['close'])
        self.assertEqual(self.s.get_task(self.tid)['Status'], 'done')
        self.assertFalse(self.s.task_has_tag(self.tid, batch.TAG))
        self.assertFalse(self.s.task_has_tag(self.tid, term.INTERRUPTED), 'its work was done, not interrupted')

    def test_the_startup_call_starts_a_thread_only_when_a_close_waits(self):
        with mock.patch.object(batch.threading, 'Thread') as th:
            batch.recover_later(self.s)
            self.assertEqual(th.call_count, 0, 'an ordinary launch starts nothing')
            self.settle_mid_turn()
            self.assertEqual(batch.waiting(self.s), [self.tid])
            batch.recover_later(self.s)
            self.assertEqual(th.call_count, 1)

    def test_a_restart_with_an_item_reopened_since_keeps_the_batch_open(self):
        self.settle_mid_turn()
        batch.arrived(self.s, self.tid, self.s.batch_items(self.tid)[0]['ConversationId'], 'gail-moreno')
        self.assertEqual(self.restart(), 0)
        self.assertEqual(self.wraps, [])
        self.assertNotIn(self.s.get_task(self.tid)['Status'], ('done', 'dropped'))
        self.assertFalse(self.s.task_has_tag(self.tid, batch.TAG), 'a close no longer due is not kept')

    def test_a_waiting_session_that_dies_is_wrapped_before_the_batch_closes(self):
        self.settle_mid_turn()
        self.sess.alive = False                                                  # the CLI crashed mid-turn
        ws.record(self.s, self.tid, 's1', 'disconnected', text='the session ended', source='terminal')
        self.flush()
        self.assertEqual(len(self.wraps), 1, 'the report is filed from the transcript, never a bare close')
        self.assertEqual(self.s.get_task(self.tid)['Status'], 'done')

    def test_a_session_that_dies_without_a_word_is_found_by_the_poll(self):
        self.settle_mid_turn()
        self.sess.alive = False                                                  # no event at all: the pty simply went
        self.tick(3)
        self.assertEqual(len(self.wraps), 1)
        self.tick(3)
        self.assertEqual(len(self.wraps), 1, 'once')


class Pane(SimpleNamespace):
    "A CLI that sends no hook events: all the app has is its pane - what it shows and how long since it printed."
    def tail(self, n=4): return self.lines[-n:]
    def idle(self): return self.quiet


class HooklessTests(SessionTest):
    """mid_turn for a CLI with no hook transport reads the pane (terminal.stable_phase_of): busy while it prints or its
    prompt is not back, idle once it has sat quiet at its prompt - and the pending close is re-checked by a poll, since no
    turn_end will ever come."""
    WORKING, PROMPT = ['Reviewing pull request 2', '⠋ Working… (esc to interrupt)'], ['Both settled.', '› ']

    def setUp(self):
        super().setUp()
        self.sess = Pane(sid='s1', task_id=self.tid, alive=True, started=0, started_ts=0, n=5000, agent='coding', witness=None,
                         lines=list(self.WORKING), quiet=0.2)
        term.SESSIONS['s1'] = self.sess
        p = mock.patch.object(term, 'PHASE_DWELL', 0); p.start(); self.p.append(p)

    def test_a_printing_pane_is_mid_turn(self):
        self.assertTrue(batch.mid_turn(self.s, self.tid))

    def test_a_quiet_pane_whose_prompt_has_not_come_back_is_mid_turn(self):
        self.sess.quiet = 30                                                     # a long tool call: silent, still in its turn
        for _ in range(3): self.assertTrue(batch.mid_turn(self.s, self.tid))

    def test_a_pane_quiet_at_its_prompt_is_not(self):
        self.sess.lines, self.sess.quiet = list(self.PROMPT), 10
        batch.mid_turn(self.s, self.tid)                                         # the latch: the prompt has to hold
        self.assertFalse(batch.mid_turn(self.s, self.tid))

    def test_a_pane_at_its_prompt_that_just_printed_is_mid_turn(self):
        self.sess.lines, self.sess.quiet, self.sess._phase_stable = list(self.PROMPT), 0.5, 'parked'
        self.assertTrue(batch.mid_turn(self.s, self.tid))

    def test_settling_the_last_item_mid_turn_waits_and_the_poll_closes_it_once_the_pane_is_idle(self):
        for n in (1, 2): batch.report(self.s, self.tid, n, 'Done.', settled=True)
        self.assertEqual(self.wraps, [], 'no hook said the turn was over - the pane says it is not')
        self.tick(3)
        self.assertEqual(self.wraps, [], 'still printing')
        self.sess.lines, self.sess.quiet = list(self.PROMPT), 10
        self.tick(5)
        self.assertEqual(len(self.wraps), 1)
        self.assertEqual(self.s.get_task(self.tid)['Status'], 'done')

    def test_a_pane_already_idle_at_its_prompt_closes_at_the_settle(self):
        self.sess.lines, self.sess.quiet, self.sess._phase_stable = list(self.PROMPT), 10, 'parked'
        for n in (1, 2): batch.act(self.s, self.tid, n, 'settle')
        self.assertEqual(len(self.wraps), 1)

    def test_events_the_screen_wrote_are_not_a_hook_transport(self):
        ws.record(self.s, self.tid, 's1', 'answered', request_id='r1', text='answered in the pane', source='screen')
        self.sess.lines, self.sess.quiet = list(self.PROMPT), 10
        batch.mid_turn(self.s, self.tid)
        self.assertFalse(batch.mid_turn(self.s, self.tid))


class WrapOnceTests(unittest.TestCase):
    """One session, one ending: the same sid wrapped again files nothing more."""
    def setUp(self):
        self.s = MemoryStore()
        self.tid = self.s.create_task({'Title': 'Fix the export', 'Kind': 'coding', 'Status': 'in_progress'}, 'o')
        wrapup.forget(self.tid)
        self.p = [mock.patch.object(term, 'transcript_for', return_value=('$ gh pr view 7\nmerged', 'coding', 'sid-w')),
                  mock.patch.object(term, 'close'), mock.patch.object(term, 'session_for', return_value=None),
                  mock.patch('taskuary.handbook.enabled', return_value=False)]
        for p in self.p: p.start()

    def tearDown(self):
        for p in self.p: p.stop()
        wrapup.forget(self.tid)

    def reports(self): return [c for c in self.s.list_comments(self.tid) if wrapup.is_report(c['Body'])]
    def closes(self): return [c for c in self.s.list_comments(self.tid) if c['Body'].startswith('Closed the session')]

    def test_a_second_wrap_of_the_same_session_files_nothing(self):
        wrapup.wrap(self.s, self.tid, close=True, actor='coding', no_reply=True)
        self.s.update_task(self.tid, {'Status': 'in_progress'}, 'o')           # whatever the status did meanwhile
        out = wrapup.wrap(self.s, self.tid, close=True, actor='coding', no_reply=True)
        self.assertEqual(out.get('wrap'), 'already')
        self.assertEqual((len(self.reports()), len(self.closes())), (1, 1))

    def test_a_wrap_that_lands_while_the_first_is_still_writing_files_nothing(self):
        inner = []
        def slow(asked):                                                            # the second settle arrives mid-report
            if not inner: inner.append(wrapup.wrap(self.s, self.tid, close=True, actor='coding', no_reply=True))
            return ''
        with mock.patch.object(wrapup, 'left_open', side_effect=slow):
            wrapup.wrap(self.s, self.tid, close=True, actor='coding', no_reply=True)
        self.assertEqual(inner[0].get('wrap'), 'already')
        self.assertEqual((len(self.reports()), len(self.closes())), (1, 1))

    def test_the_session_already_wrapped_before_a_restart_is_not_wrapped_again(self):
        self.s.audit('terminal', self.tid, 'wrap', 'coding', detail={'sid': 'sid-w', 'close': True})
        out = wrapup.wrap(self.s, self.tid, close=True, actor='coding', no_reply=True)
        self.assertEqual(out.get('wrap'), 'already')
        self.assertEqual(self.reports(), [])

    def test_the_owner_closing_a_saved_session_still_closes_the_task(self):
        wrapup.wrap(self.s, self.tid, close=False, actor='owner')               # Stop and save
        self.assertEqual(self.s.get_task(self.tid)['Status'], 'open')
        wrapup.wrap(self.s, self.tid, close=True, actor='owner', no_reply=True) # ...then Done
        self.assertEqual(self.s.get_task(self.tid)['Status'], 'done')
        self.assertEqual(len(self.reports()), 1)


class ScreenFallbackTests(unittest.TestCase):
    """THE REPORT IS THE AGENT'S OWN LAST WORDS (locked rule 6): no model rewrites the screen into a report, an outcome or a handover note."""
    SCREEN = '● Bash(cd /c/work; gh pr view 7 --json state)\n  ⎿  MERGED\n✢ Swooping… (32s · ↓ 1.1k tokens)'

    def setUp(self):
        self.s = MemoryStore(); self.tid = self.s.create_task({'Title': 'Fix the export', 'Kind': 'coding', 'Status': 'in_progress'}, 'o')
        wrapup.forget(self.tid); self.addCleanup(wrapup.forget, self.tid)
        w = witness.Witness(); w.note({'k': 'done', 'text': 'Merged pull request 7 - the export reads the new view.'})
        self.live = SimpleNamespace(sid='sid-l', alive=True, witness=w)
        for p in (mock.patch.object(term, 'transcript_for', return_value=(self.SCREEN, 'coding', 'sid-l')), mock.patch.object(term, 'close'),
                  mock.patch.object(term, 'session_for', return_value=self.live), mock.patch('taskuary.handbook.enabled', return_value=False),
                  mock.patch('taskuary.llm.build_llm', side_effect=AssertionError('a model was asked to retell the session'))):
            p.start(); self.addCleanup(p.stop)

    def test_a_wrapped_sessions_report_is_its_own_last_words_and_no_model_is_asked(self):
        out = wrapup.wrap(self.s, self.tid, close=True, actor='owner', no_reply=True)
        rep = next(c['Body'] for c in self.s.list_comments(self.tid) if wrapup.is_report(c['Body']))
        self.assertEqual(wrapup.report_body(rep), 'Merged pull request 7 - the export reads the new view.')
        self.assertEqual(out['report'], 'Merged pull request 7 - the export reads the new view.')
        self.assertNotIn('Bash(', rep)                                          # ...never the raw screen

    def test_a_session_that_said_nothing_says_so_never_the_screen(self):
        self.live.witness = witness.Witness()
        wrapup.wrap(self.s, self.tid, close=True, actor='owner', no_reply=True)
        rep = wrapup.report_body(next(c['Body'] for c in self.s.list_comments(self.tid) if wrapup.is_report(c['Body'])))
        self.assertEqual(rep, wrapup.NOTHING_SAID)

    def test_a_paused_sessions_note_is_its_own_last_words_and_no_model_is_asked(self):
        self.assertEqual(wrapup.pause_note(self.s, self.tid, self.SCREEN), 'Merged pull request 7 - the export reads the new view.')
        self.live.witness = witness.Witness()                                   # ...and with none, the last of its screen, verbatim
        self.assertEqual(wrapup.pause_note(self.s, self.tid, self.SCREEN), self.SCREEN)


class LastMessageTests(unittest.TestCase):
    """The witness keeps the last finished turn's words; a turn begun after it makes them old news."""
    def test_a_new_turn_makes_the_last_message_stale(self):
        w = witness.Witness()
        w.note({'k': 'done', 'text': 'I recommend merging it - waiting on you.'})
        self.assertEqual(w.said_now(), 'I recommend merging it - waiting on you.')
        self.assertFalse(w.cut_off())
        w.note({'k': 'turn'})                                                   # the owner: "merge it please"
        self.assertEqual(w.said_now(), '')
        self.assertTrue(w.cut_off())
        w.note({'k': 'say', 'text': 'Merging now.'})                            # codex says things mid-turn
        self.assertEqual(w.said_now(), 'Merging now.')
        w.note({'k': 'done', 'text': 'Merged.'})
        self.assertFalse(w.cut_off())

    def test_a_session_closed_mid_turn_says_so_instead_of_the_older_message(self):
        s = MemoryStore(); tid = s.create_task({'Title': 'Fix the export', 'Kind': 'coding', 'Status': 'in_progress'}, 'o')
        wrapup.forget(tid)
        w = witness.Witness()
        w.note({'k': 'done', 'text': 'I recommend merging it - waiting on you.'}); w.note({'k': 'turn'})
        live = SimpleNamespace(sid='sid-m', alive=True, witness=w)
        with mock.patch.object(term, 'transcript_for', return_value=('$ gh pr merge 7', 'coding', 'sid-m')), \
             mock.patch.object(term, 'close'), mock.patch.object(term, 'session_for', return_value=live), \
             mock.patch('taskuary.handbook.enabled', return_value=False):
            wrapup.wrap(s, tid, close=True, actor='owner', no_reply=True)
        rep = next(c['Body'] for c in s.list_comments(tid) if wrapup.is_report(c['Body']))
        self.assertNotIn('I recommend merging', rep)
        self.assertIn('still working', rep)
        wrapup.forget(tid)

    def test_a_session_that_died_mid_turn_says_it_was_cut_off(self):
        s = MemoryStore(); tid = s.create_task({'Title': 'Fix the export', 'Kind': 'coding', 'Status': 'in_progress'}, 'o')
        wrapup.forget(tid)
        w = witness.Witness()
        w.note({'k': 'done', 'text': 'I recommend merging it - waiting on you.'}); w.note({'k': 'turn'})
        dead = SimpleNamespace(sid='sid-d', alive=False, witness=w)            # it exited on its own; its object is still here
        with mock.patch.object(term, 'transcript_for', return_value=('$ gh pr merge 7', 'coding', 'sid-d')), \
             mock.patch.object(term, 'close'), mock.patch.object(term, 'session_for', return_value=dead), \
             mock.patch('taskuary.handbook.enabled', return_value=False):
            wrapup.wrap(s, tid, close=True, actor='router', no_reply=True)
        rep = next(c['Body'] for c in s.list_comments(tid) if wrapup.is_report(c['Body']))
        self.assertNotIn('I recommend merging', rep)
        self.assertIn('still working', rep)
        wrapup.forget(tid)


class ClosedSessionStateTests(unittest.TestCase):
    def finished_run(self, s, t):
        ws.record(s, t, 's1', 'working', source='hook')
        ws.record(s, t, 's1', 'turn_end', text='Merged it.', source='hook')
        s.add_transcript(t, 's1', 'screen text', agent='coding')
        s.add_comment(t, 'coding', 'agent', f'{wrapup.REPORT}\nSummary: merged.')

    def test_a_finished_session_with_nothing_new_does_not_say_something_came_in(self):
        s = MemoryStore(); t = s.create_task({'Title': 'Review the pull request', 'Kind': 'coding', 'Status': 'open', 'Assignee': 'agent:coding'}, 'o')
        self.finished_run(s, t)
        why = funnel.not_started_why(s, t)
        self.assertIn('finished its work', why)
        self.assertNotIn('came in since', why)

    def test_a_task_whose_session_finished_is_not_under_agents_working(self):
        from tests.test_funnel import store, mail
        s = store()
        t = s.create_task({'Title': 'Review the pull request', 'Kind': 'coding', 'Status': 'in_progress'}, 'o')
        mail(s, 'Review the pull request', hours=1, tid=t)
        self.finished_run(s, t)
        with mock.patch('taskuary.terminal.live_sessions', return_value=[]):
            items = [i for i in funnel.build(s)['items'] if i.get('tid') == t]
        self.assertTrue(items)
        self.assertNotIn('working', [i['lane'] for i in items])


if __name__ == '__main__':
    unittest.main()
