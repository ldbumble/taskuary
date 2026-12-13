"""Explicit completion: save the agent's own result, then close its run (PW-230 to PW-234).

An agent that said it was finished had its result rebuilt by a second AI from terminal scrollback;
the terminal was closed before the report was written, so a failed save lost the session and still
read as finished. Now the final answer is captured directly - the run's own last message, matched to
the run - and persisted with the report BEFORE the run closes (no checklist box is ticked from its
prose - 2026-10-11); a save that fails neither closes the session nor claims finalisation. No agent
ends its own task: `taskuary --done` is gone (2026-12-12), its last words are its answer.
"""
import unittest
from types import SimpleNamespace
from unittest import mock

from taskuary import wrapup, selfclose, session_artifacts, terminal as term, workerstate as ws
from taskuary.store import MemoryStore


def live(tid, sid='run1'):
    return SimpleNamespace(sid=sid, alive=True, task_id=tid, cwd=r'C:\code\repo', agent='coding', label='coding', argv=['claude'],
                           started='2026-09-06 09:00:00', started_ts=1.0, n=5000, tail=lambda k=3: ['done'], files=lambda: [],
                           witness=SimpleNamespace(said='I fixed the cron user and re-ran it.', note=lambda n: None), store=None, last=1.0)


class Base(unittest.TestCase):
    def setUp(self):
        self.s = MemoryStore()
        self._sessions = dict(term.SESSIONS); term.SESSIONS.clear()
        self.tid = self.s.create_task({'Title': 'Fix the cron', 'Kind': 'coding', 'Status': 'in_progress'}, 'owner')
        self.s.set_task_checklist(self.tid, ['Find why the cron fails', 'Fix it', 'Re-run tonight'], 'triage')
        self.closed = []
        self.patches = [mock.patch.object(term, 'transcript_for', return_value=('the transcript\n- [x] Find why the cron fails\n- [x] Fix it', 'coding', 'run1')),
                        mock.patch.object(term, 'close', side_effect=lambda sid: self.closed.append(sid) or True),
                        mock.patch.object(wrapup, 'finish', return_value={'drafting': False}),
                        mock.patch('taskuary.handbook.enabled', return_value=False)]
        for p in self.patches: p.start(); self.addCleanup(p.stop)
    def tearDown(self): term.SESSIONS.clear(); term.SESSIONS.update(self._sessions)
    def artifacts(self): return [a for a in self.s.list_task_artifacts(self.tid) if a.get('Kind') == 'coding_session']
    def artifact_text(self):
        import pathlib
        return pathlib.Path(self.artifacts()[0]['Path']).read_text(encoding='utf-8')      # newest first


class SaveBeforeCloseTests(Base):
    def test_the_result_and_the_reported_checklist_are_saved_before_the_run_closes(self):
        term.SESSIONS['run1'] = live(self.tid)
        order = []
        with mock.patch.object(session_artifacts, 'coding', side_effect=lambda *a, **k: order.append('saved') or {'ArtifactId': 1, 'Path': 'x', 'Kind': 'coding_session'}), \
             mock.patch.object(term, 'close', side_effect=lambda sid: order.append('closed') or True):
            wrapup.wrap(self.s, self.tid, close=True, actor='agent', final_message='Fixed: the cron ran as the wrong user.')
        self.assertEqual(order, ['saved', 'closed'])
        # no box is ticked from a `- [x] ...` line in the prose (2026-10-11): nothing gives the agent an item id to report,
        # and a substring match ticked items it never named; closing the TASK ticks every box (done-ticks-every-box)
        items = {i['text']: i['done'] for i in self.s.task_checklist(self.tid)}
        self.assertEqual(items, {'Find why the cron fails': False, 'Fix it': False, 'Re-run tonight': False})
        self.assertFalse(hasattr(wrapup, 'tick_reported_checklist'))

    def test_a_wrap_reads_no_card_out_of_the_transcript(self):
        "A PROPOSE marker in a session's text raised a card at its wrap: a card is the agent's own call, never Taskuary reading its words (locked rule 3)."
        term.SESSIONS['run1'] = live(self.tid)
        text = 'the transcript\nTASKUARY-PROPOSE {"action": "close_issue"}'
        with mock.patch.object(term, 'transcript_for', return_value=(text, 'coding', 'run1')), mock.patch('taskuary.proposals.collect') as read:
            wrapup.wrap(self.s, self.tid, close=True, actor='agent', final_message='Fixed: the cron ran as the wrong user.')
        self.assertFalse(read.called); self.assertEqual(self.s.list_reviews('pending'), [])

    def test_the_final_answer_is_the_agents_own_and_matched_to_the_run(self):
        term.SESSIONS['run1'] = live(self.tid)
        ws.record(self.s, self.tid, 'run1', 'finished', text='Done: cleared the stuck job and re-ran it.', source='cli')
        wrapup.wrap(self.s, self.tid, close=True, actor='agent')
        self.assertIn('cleared the stuck job', self.artifact_text())                       # the --done sentence, not a reconstruction
        term.SESSIONS['run1'].alive = False                                              # the first run is over
        term.SESSIONS['run2'] = live(self.tid, 'run2')
        ws.record(self.s, self.tid, 'run2', 'finished', text='Second run: nothing left to do.', source='cli')
        with mock.patch.object(term, 'transcript_for', return_value=('the second transcript', 'coding', 'run2')):   # run1 is wrapped once only
            wrapup.wrap(self.s, self.tid, close=True, actor='agent')
        self.assertIn('Second run', self.artifact_text()); self.assertNotIn('cleared the stuck job', self.artifact_text())

    def test_a_save_that_fails_keeps_the_session_and_claims_nothing(self):
        term.SESSIONS['run1'] = live(self.tid)
        with mock.patch.object(session_artifacts, 'coding', side_effect=OSError('disk full')):
            with self.assertRaises(ValueError): wrapup.wrap(self.s, self.tid, close=True, actor='agent', final_message='x')
        self.assertEqual(self.closed, []); self.assertEqual(self.s.get_task(self.tid)['Status'], 'in_progress')
        self.assertFalse(any(str(c['Body']).startswith(wrapup.REPORTS) for c in self.s.list_comments(self.tid)))


class NoDoneTests(Base):
    """NO `--done` (the owner, 2026-12-12: "agents don't close tasks anymore ... not have that at all and agent should give summary what it
    did"): the turn ends when its agent stops, its last words its answer; nothing an agent runs ends, wraps or closes its task."""
    def test_taskuary_done_is_no_command(self):
        import contextlib, io
        from taskuary import cli
        err = io.StringIO()
        for argv in (['taskuary', '--done', 'cleared the stuck job'], ['taskuary', '--done'], ['taskuary', '--reply', 'x', '--no-reply']):
            with mock.patch('sys.argv', argv), mock.patch.dict('os.environ', {'TASKUARY_TASK': str(self.tid)}), \
                    mock.patch.object(cli, '_post', side_effect=AssertionError('nothing goes to the server')), contextlib.redirect_stderr(err), \
                    self.assertRaises(SystemExit) as no:
                cli.main()
            self.assertEqual(no.exception.code, 2, argv)
        self.assertIn('unrecognized arguments', err.getvalue())

    def test_a_turn_that_ended_is_its_answer_and_ends_nothing(self):
        "His task is as its turn left it: its last words its answer, nothing wrapped, the run not cut, the task open for his Mark done."
        term.SESSIONS['run1'] = live(self.tid)
        ws.record(self.s, self.tid, 'run1', 'working', source='hook')
        ws.record(self.s, self.tid, 'run1', 'turn_end', text='Fixed: the cron ran as the wrong user, and the re-run passed.', source='hook')
        self.assertEqual(ws.status(self.s, self.tid)['said'], 'Fixed: the cron ran as the wrong user, and the re-run passed.')
        self.assertEqual((self.closed, self.artifacts()), ([], []))
        self.assertEqual(self.s.get_task(self.tid)['Status'], 'in_progress')
        self.assertFalse(hasattr(selfclose, 'declare') or hasattr(selfclose, 'blocked'))


if __name__ == '__main__':
    unittest.main()
