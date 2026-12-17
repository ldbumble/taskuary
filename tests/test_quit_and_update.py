"""Close keeps Taskuary running, Quit stops it, and live work holds both the computer and an update (the owner, 2026-10-25).

- the desktop's X hides the window to the tray and the tray says the goodbye; only Quit stops (desktop.closing_handler, welcome.tray_goodbye)
- Quit on the browser's top line stops the server through POST /api/quit (workerstate.SERVER)
- the computer is held awake only while an agent or a workflow run is live (awake.Watch)
- Update now with work live waits for it, and says so (update.when_idle)
- the Assistant's Updates line says what is known about a newer release and that its button is lit, never pressed (update.status_line)
Invented people only.
"""
import threading, time, unittest
from unittest import mock

from taskuary import awake, desktop, update, welcome, workflows, workerstate
from taskuary.store import MemoryStore, task_ref
from tests.waiting import until


def working_store():
    from taskuary import terminal
    s = MemoryStore(); s.set_setting('owner_email', 'alex@northwind.example', 't')
    tid = s.create_task({'Title': 'Reconcile the Northwind ledger', 'Summary': 'x'}, 'owner')
    s.update_task(tid, {'Status': 'in_progress'}, 'agent:coding')
    # ...an agent at work: its session's own word says it is not waiting (taskstate.working reads it - the fold, 2026-12-02)
    return s, tid, mock.patch.dict(terminal.SESSIONS, {'s1': mock.Mock(task_id=tid, alive=True, busy=True, waiting=mock.Mock(return_value=False))}, clear=True)


class LiveWorkIsCountedOnce(unittest.TestCase):
    def test_agents_and_workflow_runs_in_words(self):
        self.assertEqual(awake.said(0, 0), '')
        self.assertEqual(awake.said(1, 0), '1 running agent')
        self.assertEqual(awake.said(2, 1), '2 running agents and 1 routine run')
        self.assertEqual(awake.said(0, 3), '3 routine runs')

    def test_a_workflow_run_whose_worker_is_live_counts_once_as_the_agent(self):
        s, tid, sessions = working_store()
        with sessions, mock.patch.object(workflows, '_STARTING', {tid, 999}):
            self.assertEqual(awake.live(s), (1, 1))
            self.assertEqual(awake.running(s), '1 running agent and 1 routine run')
        self.assertEqual(awake.live(MemoryStore()), (0, 0))


class TheComputerStaysAwakeOnlyWhileWorkRuns(unittest.TestCase):
    def test_the_hold_moves_only_when_live_work_comes_or_goes(self):
        calls = []; w = awake.Watch(calls.append)
        w.tick(False); self.assertEqual(calls, [])                                   # nothing live: nothing held, nothing called
        w.tick(True); w.tick(True)
        self.assertEqual(calls, [awake.ES_CONTINUOUS | awake.ES_SYSTEM_REQUIRED])     # held once, not once a poll
        w.tick(False); self.assertEqual(calls[-1], awake.ES_CONTINUOUS); self.assertFalse(w.held)
        w.tick(True); w.release(); self.assertEqual(calls[-1], awake.ES_CONTINUOUS)  # and let go when the app stops

    def test_the_watcher_thread_holds_while_live_and_lets_go_when_stopped(self):
        calls = []
        with mock.patch.object(awake, 'live', return_value=(1, 0)):
            t = awake.start(MemoryStore(), poll=0.01, setter=calls.append)
            until(lambda: calls, 2)
            awake.stop(); t.join(2)
        self.assertEqual(calls, [awake.ES_CONTINUOUS | awake.ES_SYSTEM_REQUIRED, awake.ES_CONTINUOUS])


class HisPressIsTheUpdate(unittest.TestCase):
    """The owner, 2026-12-17: an update on a client's machine read "waits for 2 running agents" for agents that only waited at his
    cards - those never finish by themselves. "Just stop them and let it update if someone clicks update": the swap stops them the
    way Quit does, and their tasks and cards stay."""
    def test_a_press_with_agents_live_and_waiting_at_cards_updates_at_once(self):
        from fastapi.testclient import TestClient
        from taskuary import server
        s, tid, _ = working_store()
        with mock.patch.object(server, 'store', s), mock.patch.object(update, 'ready', return_value={'newer': True, 'url': 'u'}), \
             mock.patch.dict('taskuary.terminal.SESSIONS', {f's{i}': mock.Mock(task_id=tid, alive=True, waiting=mock.Mock(return_value=False))
                                                             for i in (1, 2)}, clear=True), \
             mock.patch.object(update, 'apply', return_value={'restarting': True, 'how': 'setup'}) as apply, \
             mock.patch.object(update, 'exit_soon') as bye:
            r = TestClient(server.app).post('/api/update', json={})
        self.assertEqual(r.json(), {'restarting': True, 'how': 'setup'})
        apply.assert_called_once(); bye.assert_called_once()


class TheAssistantLightsUpdateNeverPressesIt(unittest.TestCase):
    def tearDown(self): update._cache.update({'at': 0.0, 'result': None})

    def test_the_line_beside_updates_says_what_is_known_and_that_nothing_installs_by_itself(self):
        update._cache.update({'at': time.time(), 'result': {'current': '0.3.9.34', 'latest': '0.3.9.35', 'newer': True}})
        said = update.status_line()
        self.assertIn('v0.3.9.35 is out (this is v0.3.9.34)', said); self.assertIn('Update to v0.3.9.35 button is lit', said)
        self.assertIn('Nothing installs unless the owner presses it', said)
        self.assertNotIn('lit', update.status_line(lit=False))                    # a phone has no button to light
        update._cache.update({'result': {'current': '0.3.9.35', 'latest': '0.3.9.35', 'newer': False}})
        self.assertIn('is the latest release', update.status_line())
        update._cache.update({'result': None})
        self.assertIn('shows on the page as it opens', update.status_line())     # never a fresh call to GitHub from a chat turn

    def test_app_find_for_an_update_carries_that_line(self):
        from taskuary import concierge, words
        update._cache.update({'at': time.time(), 'result': {'current': '0.3.9.34', 'latest': '0.3.9.35', 'newer': True}})
        out = concierge.read_op(MemoryStore(), 'app.find', {'query': 'is there an update'})
        self.assertIn(f"link it as [{words.name('updates')}]({words.href('updates')})", out)
        self.assertIn(f"{words.name('updates')} now: v0.3.9.35 is out", out)


class ClosingHidesToTheTray(unittest.TestCase):
    def test_the_tray_goodbye_says_it_is_still_running_and_where(self):
        s, tid, sessions = working_store()
        with sessions: said = welcome.tray_goodbye(s)
        self.assertIn("I'm still running in the tray", said); self.assertIn(f'the work on {task_ref(tid)} carries on', said)
        self.assertIn('Quit in its menu stops me', said); self.assertNotIn("can't watch", said)
        self.assertNotIn('carries on', welcome.tray_goodbye(MemoryStore()))

    def test_with_a_tray_the_x_hides_the_window_and_stops_nothing(self):
        s, tid, sessions = working_store()
        win, tray = mock.Mock(), mock.Mock()
        shell = {'tray': tray, 'quit': False, 'gone': False}
        with sessions, mock.patch.object(desktop.threading, 'Thread') as th:
            handler = desktop.closing_handler(win, lambda: s, secs=0, shell=shell)
            self.assertFalse(handler())                                          # held: the window stays alive, hidden
            th.call_args.kwargs['target']()
        win.hide.assert_called_once(); win.destroy.assert_not_called(); win.load_html.assert_not_called()
        self.assertIn("still running in the tray", tray.say.call_args.args[0])
        self.assertIsNotNone(welcome.last_here(s))                               # the owner left: the next look counts from here

    def test_quit_from_the_tray_goes_the_way_closing_always_went(self):
        s, tid, sessions = working_store()
        win, tray = mock.Mock(), mock.Mock(); win.get_current_url.return_value = 'http://127.0.0.1:7787/'
        shell = {'tray': tray, 'quit': True, 'gone': False}
        with sessions, mock.patch.object(desktop.threading, 'Thread') as th:
            handler = desktop.closing_handler(win, lambda: s, secs=0, shell=shell)
            keep, anyway = win.expose.call_args.args
            self.assertFalse(handler()); th.call_args.kwargs['target'](*th.call_args.kwargs.get('args', ()))
            self.assertIn('Keep working', win.load_html.call_args.args[0])          # work runs: it asks first
            keep(); self.assertFalse(shell['quit'])                                 # ...Keep working: the next X hides again
        win.hide.assert_not_called(); tray.say.assert_not_called()

    def test_a_server_already_stopped_lets_the_window_go(self):
        self.assertTrue(desktop.closing_handler(mock.Mock(), lambda: MemoryStore(), shell={'tray': mock.Mock(), 'gone': True})())

    def test_off_windows_there_is_no_tray_and_closing_quits(self):
        with mock.patch.object(desktop.sys, 'platform', 'linux'), mock.patch.object(desktop, '_NET', []):
            self.assertIsNone(desktop.tray(mock.Mock(), mock.Mock()))


class QuitInTheBrowser(unittest.TestCase):
    def setUp(self): self.was = workerstate.SERVER[0]
    def tearDown(self): workerstate.SERVER[0] = self.was

    def test_a_server_registers_itself_for_quit(self):
        srv = desktop.Server(desktop.server_config('taskuary.server:app', '127.0.0.1', 1))
        self.assertIs(workerstate.SERVER[0], srv)

    def test_quit_tells_the_server_to_exit_says_what_stopped_and_is_the_owners(self):
        from fastapi.testclient import TestClient
        from taskuary import guard, server
        c, srv = TestClient(server.app), mock.Mock(should_exit=False)
        workerstate.SERVER[0] = srv
        self.assertTrue(guard.denied('POST', '/api/quit')); self.assertFalse(guard.denied('GET', '/api/quit'))
        with mock.patch('taskuary.awake.live', return_value=(1, 0)):
            self.assertEqual(c.get('/api/quit').json(), {'agents': 1, 'workflows': 0, 'running': '1 running agent'})
        with mock.patch.object(server.threading, 'Timer', side_effect=lambda t, f: mock.Mock(start=f)):
            r = c.post('/api/quit', json={})
        self.assertEqual(r.status_code, 200); self.assertTrue(r.json()['quitting']); self.assertTrue(srv.should_exit)
        workerstate.SERVER[0] = None
        self.assertEqual(c.post('/api/quit', json={}).status_code, 409)


class QuitIsFinal(unittest.TestCase):
    """2026-12-04: after Quit - an update pressed earlier going in the shutdown - the app went on ~20 s: an agent's CLI was opened again and a
    background read ran, while the installer was about to replace the folder they ran from. Once quit is asked nothing new starts."""
    def test_quit_makes_it_final_and_a_new_server_starts_unclosed(self):
        from fastapi.testclient import TestClient
        from taskuary import server, spawn
        was = workerstate.SERVER[0]; workerstate.SERVER[0] = mock.Mock(should_exit=False)
        try:
            with mock.patch.object(server.threading, 'Timer', return_value=mock.Mock()):
                self.assertTrue(TestClient(server.app).post('/api/quit', json={}).json()['quitting'])
            self.assertTrue(spawn.closing(), 'final at the press, before the server is told to exit')
            desktop.Server(desktop.server_config('taskuary.server:app', '127.0.0.1', 1))
            self.assertFalse(spawn.closing())
        finally: workerstate.SERVER[0] = was

    def test_once_final_no_agent_opens_no_child_starts_and_the_bridge_waits_for_the_next_launch(self):
        from taskuary import clipool, spawn, wabridge
        spawn.CLOSING.set()
        with mock.patch.object(spawn.subprocess, 'Popen') as popen:
            opened = mock.Mock()
            with self.assertRaises(OSError): clipool.take('general:41', ('x',), opened)
            opened.assert_not_called()
            self.assertFalse(clipool.warm('general:41', ['claude']))
            self.assertFalse(clipool.warm_with('general:41', ('x',), opened))
            with self.assertRaises(OSError): clipool.run('general:41', ['claude'], 'hi', lambda e: None)
            popen.assert_not_called()
        with mock.patch.object(wabridge, '_LOCK') as lock:
            self.assertIn('closing', wabridge.start()['note']); lock.acquire.assert_not_called()

    def test_once_final_the_clocks_read_nothing(self):
        from taskuary import server, spawn
        class Out(Exception): pass
        spawn.CLOSING.set()
        for loop in ('poll_forever', 'quick_forever', 'doorway_forever', 'reports_forever'):
            with mock.patch.object(server, '_walk_settled'), mock.patch.object(server.time, 'sleep', side_effect=Out), \
                 mock.patch.object(server, '_poll_reports') as full, mock.patch.object(server, '_poll_on_quick_clock') as quick, \
                 mock.patch.object(server, 'report_pass') as reports, mock.patch.object(server, 'note_app_up') as up, \
                 mock.patch.object(server.store, 'list_connectors') as conns:
                with self.assertRaises(Out): getattr(server, loop)()
                for m in (full, quick, reports, up, conns): m.assert_not_called()

    def test_an_updates_exit_is_final_at_once_and_stops_every_child_the_bridge_too(self):
        from taskuary import spawn, unpack, wabridge
        gone = threading.Event()
        with mock.patch.object(unpack, 'stop_owned') as stop, mock.patch.object(unpack, 'handoff'), \
             mock.patch.object(update.os, '_exit', side_effect=lambda c: gone.set()):
            update.exit_soon(delay=0)
            self.assertTrue(spawn.closing(), 'final before the answer has even gone out')
            self.assertTrue(gone.wait(2))
        stop.assert_called_once_with(final=True)
        from taskuary import agents, clipool, terminal
        with mock.patch.object(terminal, 'shutdown_sessions'), mock.patch.object(agents, 'shutdown_cli_children'), \
             mock.patch.object(clipool, 'close'), mock.patch.object(wabridge, 'stop', return_value={}) as bridge, \
             mock.patch.object(wabridge, 'stop_if_unpacked', return_value=False) as unpacked:
            unpack.stop_owned(); bridge.assert_not_called(); unpacked.assert_called_once()
            unpack.stop_owned(final=True); bridge.assert_called_once_with()


if __name__ == '__main__': unittest.main()
