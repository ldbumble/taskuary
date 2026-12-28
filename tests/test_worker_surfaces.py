"""Every surface reads the worker's own word before it reads the screen (PW-228, PW-137, PW-142 in part).

The funnel, the hand-raise and the task list decided "the agent is waiting on you" from a bare
prompt on screen. When a run has reported through explicit events, that word decides: an open
input or approval request is a hand raised - with the exact question and its choices - and a run
whose events say it is working raises no hand however quiet its screen; a finished run's result is
a result, not blocked work; the same event is never announced twice. A run that never reported
(a third-party CLI without hooks) keeps the screen heuristic as its fallback.
"""
import unittest
from types import SimpleNamespace
from unittest import mock

from taskuary import funnel, handraise, terminal, workerstate as ws
from taskuary.store import MemoryStore
from tests.test_worker_events import answer, typing


class FakeTerm:
    def __init__(self, tid, sid='run1', waiting=False, tail=()):
        self.task_id, self.alive, self.agent, self.label, self.sid = tid, True, 'codex', 'codex', sid
        self.started, self._waiting, self._tail = '2026-09-06 12:00:00', waiting, list(tail)
        self.cwd, self.files = r'C:\code\repo', (lambda: [])
    def waiting(self): return self._waiting
    def tail(self, n=3): return self._tail[-n:]
    def idle(self): return 90.0


class BlendTests(unittest.TestCase):
    def setUp(self):
        self.s = MemoryStore(); funnel.invalidate(); handraise.reset()
        self.tid = self.s.create_task({'Title': 'Fix notifications', 'Kind': 'coding', 'Status': 'in_progress'}, 't')

    def test_a_run_that_reported_decides_and_a_silent_run_falls_back_to_the_screen(self):
        reported = FakeTerm(self.tid, 'run1', waiting=True, tail=['> '])                 # parked on screen...
        with mock.patch.dict(terminal.SESSIONS, {'run1': reported}, clear=True):
            ws.record(self.s, self.tid, 'run1', 'working')                              # ...but it said it is working
            self.assertIs(ws.waiting_of(self.s, reported), False)
            ws.record(self.s, self.tid, 'run1', 'input_needed', request_id='q1', text='Which repository should I use?', choices=['a', 'b'])
            self.assertIs(ws.waiting_of(self.s, reported), True)
            self.assertEqual(ws.asking_of(self.s, reported)['text'], 'Which repository should I use?')
        silent = FakeTerm(self.tid, 'run9', waiting=True)
        with mock.patch.dict(terminal.SESSIONS, {'run9': silent}, clear=True):
            self.assertIsNone(ws.waiting_of(self.s, silent))                            # nothing reported: the screen decides
            self.assertIsNone(ws.asking_of(self.s, silent))


class AskedOnScreenTests(unittest.TestCase):
    """A run that says `working` and stands on its CLI's own chooser (TQ-0621). The design gate, 2026-12-11: the screen was judged - a
    chooser's chrome read as "the agent is asking" and raised an Input-needed request with options scraped off the pane. The harness's own
    ask is Claude's PermissionRequest / Notification hook: only that raises a request; the screen raises none."""
    CHOOSER = ['| How should the fillable-form half be scoped for the first build?',
               '> 1. Fillable for the one that is ready (Recommended)', '  2. Upload-only for now, no form engine',
               'Enter to select · Tab/Arrow keys to navigate · Esc to cancel']

    def setUp(self):
        self.s = MemoryStore(); handraise.reset()
        self.tid = self.s.create_task({'Title': 'Erin confirmed PDF links', 'Kind': 'coding', 'Status': 'in_progress'}, 't')

    def _term(self, tail):
        t = FakeTerm(self.tid, 'run1', waiting=False, tail=tail); t.store, t.mode = self.s, 'full'
        terminal.stable_phase_of(t, now=0); terminal.stable_phase_of(t, now=terminal.PHASE_DWELL + 1)   # past the dwell
        return t

    def test_a_question_on_screen_raises_nothing_and_only_claudes_own_hook_raises_the_request(self):
        from taskuary import hooks
        t = self._term(self.CHOOSER)
        with mock.patch.dict(terminal.SESSIONS, {'run1': t}, clear=True), \
             mock.patch.object(terminal, 'screen', lambda sid, n=32: {'lines': list(self.CHOOSER)}):
            ws.record(self.s, self.tid, 'run1', 'working', source='hook')
            self.assertEqual(handraise.tick(self.s), 0, 'a screen that looks like a question raises no hand')
            self.assertEqual(ws.status(self.s, self.tid)['requests'], [], 'and no Input-needed request')
            self.assertIs(terminal.worker_fields(self.s, t)['waiting'], False, 'the run still says it is working')
            hooks._events(t, {'hook_event_name': 'PermissionRequest', 'session_id': 'run1', 'tool_name': 'Bash',
                              'tool_input': {'command': 'rm -rf build'}})
            reqs = ws.status(self.s, self.tid)['requests']
            self.assertEqual([(r['kind'], r['source']) for r in reqs], [('approval_needed', 'hook')], reqs)
            self.assertEqual(handraise.tick(self.s), 1, 'the hook is the hand')
            self.assertEqual(handraise.tick(self.s), 0, 'not announced twice')

    def test_an_approval_the_hook_raised_is_answered_by_its_options_number_on_the_pane(self):
        typed = []
        t = self._term(self.CHOOSER)
        with mock.patch.dict(terminal.SESSIONS, {'run1': t}, clear=True), \
             mock.patch.object(terminal, 'screen', lambda sid, n=32: {'lines': list(self.CHOOSER)}), \
             mock.patch.object(terminal, 'type_into', side_effect=typing(lambda t, text: typed.append(text))):
            ws.record(self.s, self.tid, 'run1', 'approval_needed', request_id='p1', text='Bash: rm -rf build', source='hook')
            out = answer(self.s, self.tid, 'p1', 'Upload-only for now, no form engine')
        self.assertTrue(out['delivered'])
        self.assertEqual(typed, ['2'], 'the pane is a chooser: it takes the option, not its words')

    def test_an_api_conversation_has_no_screen_to_be_asked_on(self):
        t = self._term(self.CHOOSER); t.blocks_on_owner = False
        with mock.patch.dict(terminal.SESSIONS, {'run1': t}, clear=True):
            ws.record(self.s, self.tid, 'run1', 'working', source='hook')
            self.assertIs(terminal.worker_fields(self.s, t)['waiting'], False)


class HandRaiseTests(unittest.TestCase):
    def setUp(self):
        self.s = MemoryStore(); handraise.reset()
        self.tid = self.s.create_task({'Title': 'Fix notifications', 'Kind': 'coding', 'Status': 'in_progress'}, 't')

    def test_a_working_run_raises_no_hand_however_quiet_and_a_question_raises_one(self):
        term = FakeTerm(self.tid, 'run1', waiting=True, tail=['> '])
        with mock.patch.dict(terminal.SESSIONS, {'run1': term}, clear=True):
            ws.record(self.s, self.tid, 'run1', 'working')
            self.assertEqual(handraise.tick(self.s), 0)                                 # the screen says parked; the run says working
            ws.record(self.s, self.tid, 'run1', 'input_needed', request_id='q1', text='Which repository should I use?')
            self.assertEqual(handraise.tick(self.s), 1)
            self.assertEqual(handraise.tick(self.s), 0)                                 # not announced twice
            ws.record(self.s, self.tid, 'run1', 'answered', request_id='q1', text='the exports repo')
            self.assertEqual(handraise.tick(self.s), 0)

    def test_a_pty_that_ended_its_turn_raises_a_hand_and_an_api_conversation_does_not(self):
        pty = FakeTerm(self.tid, 'run1', waiting=True, tail=['bypass permissions on (shift+tab to cycle)'])
        api = FakeTerm(self.tid, 'run1', waiting=True); api.blocks_on_owner = False      # no prompt to park at
        for t, expected in ((pty, 1), (api, 0)):
            s = MemoryStore(); handraise.reset()
            tid = s.create_task({'Title': 'Fix notifications', 'Kind': 'coding', 'Status': 'in_progress'}, 't')
            t.task_id = tid
            with mock.patch.dict(terminal.SESSIONS, {'run1': t}, clear=True):
                ws.record(s, tid, 'run1', 'working')
                self.assertEqual(handraise.tick(s), 0)
                ws.record(s, tid, 'run1', 'turn_end', text='Done with the T12 half.')
                self.assertEqual(handraise.tick(s), expected)

    def test_an_approval_request_raises_a_hand(self):
        term = FakeTerm(self.tid, 'run1', waiting=False)
        with mock.patch.dict(terminal.SESSIONS, {'run1': term}, clear=True):
            ws.record(self.s, self.tid, 'run1', 'approval_needed', request_id='p1', text='Run alembic upgrade head?')
            self.assertEqual(handraise.tick(self.s), 1)


class FunnelTests(unittest.TestCase):
    def setUp(self):
        self.s = MemoryStore(); funnel.invalidate()
        self.tid = self.s.create_task({'Title': 'Fix notifications', 'Kind': 'coding', 'Status': 'in_progress'}, 't')

    def test_the_agent_item_carries_the_request_and_its_kind(self):
        live = [{'taskId': self.tid, 'sid': 'run1', 'agent': 'codex', 'started': '2026-09-06 12:00:00', 'waiting': True,
                 'request': {'request_id': 'q1', 'kind': 'input_needed', 'text': 'Which repository should I use?', 'choices': ['a', 'b']}, 'tail': ['> ']}]
        items = funnel.from_agents(self.s, live_state=live)
        self.assertEqual(len(items), 1); it = items[0]
        self.assertTrue(it['asking']); self.assertEqual(it['request_id'], 'q1'); self.assertEqual(it['choices'], ['a', 'b'])
        self.assertEqual(it['tail'], ['Which repository should I use?'])
        self.assertNotIn('Which repository', it['why'], 'nothing is asked on the rail: the row says it waits, the card in the task asks')
        live[0]['request'] = {'request_id': 'p1', 'kind': 'approval_needed', 'text': 'Run alembic upgrade head?', 'choices': []}
        it = funnel.from_agents(self.s, live_state=live)[0]
        self.assertIn('approval', it['why'].lower()); self.assertEqual(it['request_kind'], 'approval_needed')


class InfoTests(unittest.TestCase):
    def test_a_sessions_info_reports_the_open_request(self):
        s = MemoryStore()
        tid = s.create_task({'Title': 'Fix notifications', 'Kind': 'coding', 'Status': 'in_progress'}, 't')
        term = FakeTerm(tid, 'run1', waiting=True, tail=['> ']); term.store = s
        with mock.patch.dict(terminal.SESSIONS, {'run1': term}, clear=True):
            ws.record(s, tid, 'run1', 'input_needed', request_id='q1', text='Which repository should I use?')
            info = terminal.worker_fields(s, term)
        self.assertEqual((info['waiting'], info['request']['request_id']), (True, 'q1'))
        with mock.patch.dict(terminal.SESSIONS, {'run1': term}, clear=True):
            ws.record(s, tid, 'run1', 'answered', request_id='q1', text='exports')
            info = terminal.worker_fields(s, term)
        self.assertEqual((info['waiting'], info['request']), (False, None))


if __name__ == '__main__':
    unittest.main()
