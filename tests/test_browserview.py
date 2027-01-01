"""The agent's browser beside its terminal: agent-browser's state files say a browser is open,
the relay pipes its screencast to the page (and the owner's input back), Snapshot files the
frame on the task. A fake screencast server stands in for agent-browser - no Chrome in CI."""
import pytest
import asyncio, base64, json, os, socket, sys, threading, time, unittest
from pathlib import Path
from types import SimpleNamespace
from unittest import mock
from fastapi.testclient import TestClient
from taskuary import browserview as bv, server, terminal
from taskuary.store import MemoryStore
from tests.waiting import until

c = TestClient(server.app)
JPEG = base64.b64encode(b'\xff\xd8\xff\xe0 not really a jpeg \xff\xd9').decode()


def test_handoff_waits_for_controls_but_never_offers_an_endless_spinner():
    from taskuary import browsergate, signin
    client = mock.Mock()
    loading = {'waiting': True, 'status': 200}
    with mock.patch.object(signin, 'connect', return_value=client), mock.patch.object(browsergate, 'time') as clock:
        client.js.return_value = loading
        clock.monotonic.side_effect = [0, 1, 16]
        assert 'still loading' in browsergate.page_error('walk', his=True)
        assert client.js.call_count == 2
        client.js.side_effect = [loading, {'waiting': False, 'status': 200}]
        clock.monotonic.side_effect = [0, 1]
        assert browsergate.page_error('walk', his=True) == ''
        client.js.side_effect = [{'status': 431}]
        assert '431' in browsergate.page_error('walk', his=True)


def test_viewport_bursts_only_send_the_last_pending_shape_and_stop_on_close():
    sid = 'resize-test'
    proc = mock.Mock()
    with mock.patch.object(bv, '_cli', return_value={}), mock.patch.object(bv.spawn, 'popen', return_value=proc) as start, \
            mock.patch.object(bv.threading, 'Thread'):
        try:
            for height in (700, 800, 900):
                assert bv._resize(sid, 'ab', (1200, height))
            assert start.call_count == 1
            bv._resize_done(sid, bv._RESIZING[sid], proc)
            assert start.call_count == 2
            assert start.call_args.args[0][-2:] == ['1200', '900']
            bv._resize(sid, 'ab', (1200, 1000))
            bv._resize_done(sid, bv._RESIZING.pop(sid), proc)
            assert start.call_count == 2
        finally:
            bv._RESIZING.pop(sid, None)


def _free_port():
    with socket.socket() as s:
        s.bind(('127.0.0.1', 0)); return s.getsockname()[1]


class FakeScreencast:
    """agent-browser's stream socket, minus the browser: greets a client with a frame and a url,
    remembers everything the client sends, and notes the query string it was asked with."""
    def __init__(self, greet=None):
        self.port, self.got, self.paths, self.origins, self.greet = _free_port(), [], [], [], greet
        self.loop = asyncio.new_event_loop(); self.ready = threading.Event()
        threading.Thread(target=self._run, daemon=True).start(); self.ready.wait(5)
    def _run(self):
        import websockets
        async def handle(ws):
            self.paths.append(ws.request.path); self.origins.append(ws.request.headers.get('Origin'))
            await ws.send(json.dumps({'type': 'status', 'connected': True}))
            if self.greet is not None:
                for m in self.greet: await ws.send(json.dumps(m))
                async for m in ws: self.got.append(json.loads(m))
                return
            # data FIRST, type last: the order agent-browser 0.38.2 actually sends (2026-10-02)
            await ws.send(json.dumps({'data': JPEG, 'metadata': {'deviceWidth': 1280, 'deviceHeight': 720}, 'seq': 7, 'type': 'frame'}))
            await ws.send(json.dumps({'type': 'url', 'url': 'https://example.test/login'}))
            async for m in ws: self.got.append(json.loads(m))
        async def main():
            async with websockets.serve(handle, '127.0.0.1', self.port):
                self.ready.set(); await asyncio.Event().wait()
        asyncio.set_event_loop(self.loop)
        try: self.loop.run_until_complete(main())
        except Exception: pass
    def stop(self): self.loop.call_soon_threadsafe(self.loop.stop)


class StateTests(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(os.environ['TASKUARY_HOME']) / f'ab-{time.time_ns()}'; self.tmp.mkdir()
        self.env = mock.patch.dict(os.environ, {'AGENT_BROWSER_HOME': str(self.tmp)}); self.env.start()
        bv._CACHE.clear(); bv.LAST.clear()
    def tearDown(self): self.env.stop()

    def test_no_files_means_no_browser(self):
        self.assertEqual(bv.state('nobody'), {'open': False, 'url': '', 'port': 0})

    def test_a_stale_stream_file_is_not_an_open_browser(self):
        """The daemon idles out after an hour and leaves its files behind - `open` means the port answers."""
        (self.tmp / 'tq-s1.stream').write_text(str(_free_port()))
        (self.tmp / 'tq-s1.target').write_text(json.dumps({'url': 'https://x.test/'}))
        st = bv.state('s1')
        self.assertEqual((st['open'], st['url']), (False, 'https://x.test/'))

    def test_a_listening_port_is_an_open_browser_and_the_answer_is_cached(self):
        srv = socket.socket(); srv.bind(('127.0.0.1', 0)); srv.listen(1)
        try:
            (self.tmp / 'tq-s2.stream').write_text(str(srv.getsockname()[1]))
            self.assertTrue(bv.state('s2')['open'])
            srv.close()
            self.assertTrue(bv.state('s2')['open'])                # within the TTL: the listing poll does not re-probe
            self.assertFalse(bv.state('s2', fresh=True)['open'])   # the relay asks for the truth
        finally: srv.close()

    def test_a_cold_chrome_is_waited_for_rather_than_declared_absent(self):
        """A launch slower than the old ten seconds still counts as a launch.

        It came up seconds after start() had already returned False - and a False here is not a
        missing browser, it is an agent never handed the session name, driving a browser the owner's
        pane is not watching (2026-09-14)."""
        slept, opens = [], iter([False] * 60 + [True])
        with mock.patch.object(bv.shutil, 'which', return_value='agent-browser'), mock.patch.object(bv.spawn, 'popen'):
            with mock.patch.object(bv.time, 'sleep', slept.append), \
                 mock.patch.object(bv, 'state', side_effect=lambda sid, fresh=False: {'open': next(opens), 'url': '', 'port': 0}):
                self.assertTrue(bv.start('slow'))
        self.assertGreater(sum(slept), 10, 'it waited past the warm budget rather than giving up on it')

    def test_the_browser_stands_in_its_task_s_folder_never_where_the_server_was_started(self):
        """Walk 19: `agent-browser screenshot proton-signup.png` wrote into the folder Taskuary was started in (the repository root there) - the
        daemon resolves a relative path against its own working folder, and the server launched it from its own. It stands in the task's
        outputs folder; every command the server sends it does too."""
        from taskuary import outputs
        terminal.SESSIONS['w19'] = SimpleNamespace(task_id=7)
        try:
            got, opens = [], iter([False] + [True] * 60)
            with mock.patch.object(bv.shutil, 'which', return_value='agent-browser'), mock.patch.object(bv.spawn, 'popen', side_effect=lambda cmd, **kw: got.append(kw)),                  mock.patch.object(bv.time, 'sleep'), mock.patch.object(bv, 'state', side_effect=lambda sid, fresh=False: {'open': next(opens), 'url': '', 'port': 0}):
                self.assertTrue(bv.start('w19', 'https://mail.example'))
            self.assertEqual(Path(got[0]['cwd']), outputs.folder(7))
            self.assertNotEqual(Path(got[0]['cwd']).resolve(), Path.cwd().resolve())
            self.assertEqual(Path(bv._cli('w19')['cwd']), outputs.folder(7))
            self.assertEqual(Path(bv._cli('no-task')['cwd']), bv.downloads('no-task'), "a session no task names: scratch, never where the server stands")
        finally: terminal.SESSIONS.pop('w19', None)

    @pytest.mark.real_chrome
    def test_the_session_s_chrome_is_a_real_one_taskuary_starts_and_agent_browser_attaches_to(self):
        """Cloudflare looped on agent-browser's own headless launch, whose navigator.webdriver is TRUE (the owner, 2026-11-16): the
        session's Chrome is an ordinary headed one Taskuary starts on the session's own port and profile, with no automation flag and
        never headless, and every agent-browser command of the session attaches to it (AGENT_BROWSER_CDP) - no `--args`, no UA of ours."""
        import tempfile
        with tempfile.TemporaryDirectory() as d, mock.patch.dict(os.environ, {'AGENT_BROWSER_HOME': d}):
            (Path(d) / 'browsers' / 'chrome-152.0.7977.64').mkdir(parents=True); exe = Path(d) / 'browsers' / 'chrome-152.0.7977.64' / 'chrome.exe'
            exe.write_text('')
            # ...on a computer with no Chrome installed: the installed one comes first (chrome_exe), so it is out of the way for the whole launch
            no_chrome = mock.patch.object(bv, 'installed_chrome', return_value=''); no_chrome.start(); self.addCleanup(no_chrome.stop)
            self.assertEqual(bv.chrome_exe(), str(exe))
            e = bv._cli_env('rc1'); port = bv.cdp_port('rc1')
            self.assertEqual(e['AGENT_BROWSER_CDP'], str(port)); self.assertNotIn('AGENT_BROWSER_USER_AGENT', bv.env('rc1'))
            self.assertEqual(bv.cdp('rc1')['AGENT_BROWSER_CDP'], str(port), 'one port per session, whoever asks')
            started, up = [], iter([False, False, True])
            with mock.patch.object(bv, '_spawn_chrome', side_effect=lambda argv, hidden=True: started.append(argv) or 4242),                  mock.patch.object(bv, '_listening', side_effect=lambda p, timeout=.25: next(up, True)), mock.patch.object(bv.time, 'sleep'):
                self.assertEqual(bv.real_chrome('rc1'), 4242)
            argv = started[0]
            self.assertEqual(argv[0], str(exe)); self.assertIn(f'--remote-debugging-port={port}', argv)
            self.assertIn('--disable-blink-features=AutomationControlled', argv)
            self.assertFalse([a for a in argv if 'headless' in a or 'enable-automation' in a])
            self.assertTrue(any(a.startswith('--user-data-dir=') and a.endswith('tq-rc1') for a in argv))
            # ...AND WHAT IT DOWNLOADS LANDS WHERE ITS AGENT MAY READ IT: a click on a download link saved into the owner's own Downloads
            # (recorded with agent-browser 0.41.2 on a real Chrome: AGENT_BROWSER_DOWNLOAD_PATH is not applied to a browser it attaches to),
            # and reading it back was a read outside the task, held. Chrome takes the folder from its profile's preferences at launch
            prof = Path(next(a for a in argv if a.startswith('--user-data-dir=')).split('=', 1)[1])
            prefs = json.loads((prof / 'Default' / 'Preferences').read_text(encoding='utf-8'))
            self.assertEqual(Path(prefs['download']['default_directory']).resolve(), bv.downloads('rc1').resolve())     # ...the session's own, however spelled (/var is /private/var on macOS)
            self.assertFalse(prefs['download']['prompt_for_download'])
            self.assertTrue(bv.downloads().is_dir()); self.assertIn(str(bv.downloads()), bv.guide())
            from taskuary import readgate
            self.assertTrue(any(readgate._in(readgate._n(bv.downloads() / 'invoice.pdf'), r) for r in readgate.own(None, None)))

    @pytest.mark.real_chrome
    def test_a_helper_left_by_a_command_before_the_launch_is_no_open_browser_and_start_launches_the_chrome(self):
        """0.4.0.15: any agent-browser command of a session before Taskuary started its Chrome left a helper pointed at a port nobody
        listened on. Its stream answered, so the browser read "open", start() launched nothing, and every command timed out with no Chrome
        running. Open means the Chrome answers too; start closes that helper and launches the Chrome, and the page is opened after."""
        stream = socket.socket(); stream.bind(('127.0.0.1', 0)); stream.listen(64)
        try:
            (self.tmp / 'tq-early.stream').write_text(str(stream.getsockname()[1])); (self.tmp / 'tq-early.pid').write_text('5150')
            self.assertFalse(bv.state('early', fresh=True)['open'], 'a helper with no Chrome under it is no open browser')
            done, chrome = [], {'up': False}
            def run(argv, wait, **kw): done.append(('run', argv[-1])); return 0, ''
            def launched(sid): chrome['up'] = True; done.append(('chrome', sid)); return 4242
            with mock.patch.object(bv, 'program', return_value='ab'), mock.patch.object(bv.spawn, 'output', side_effect=run),                  mock.patch.object(bv, '_end_daemon', side_effect=lambda sid, pids=None: done.append(('end', pids))),                  mock.patch.object(bv, 'real_chrome', side_effect=launched), mock.patch.object(bv, 'chrome_up', side_effect=lambda sid: chrome['up']),                  mock.patch.object(bv.spawn, 'popen', side_effect=lambda cmd, **kw: done.append(('open', cmd[-1]))), mock.patch.object(bv, 'clock'):
                self.assertTrue(bv.start('early', 'https://portal.example'))
            self.assertEqual([d[0] for d in done], ['run', 'end', 'chrome', 'open'])      # the helper closed, then the Chrome, then the page
            self.assertEqual(done[1][1], [5150])
        finally: stream.close()

    def test_with_no_chrome_of_agent_browser_s_own_an_installed_one_is_run(self):
        """A computer whose agent-browser never fetched a Chrome (Taskuary's own runtime, a fresh install): the session's Chrome is the one
        installed on the computer - agent-browser's own launch fell back to it, and with none found here nothing would start at all."""
        import tempfile
        with tempfile.TemporaryDirectory() as d, mock.patch.dict(os.environ, {'AGENT_BROWSER_HOME': d, 'LOCALAPPDATA': d}):
            os.environ.pop('AGENT_BROWSER_EXECUTABLE_PATH', None)
            mine = Path(d) / 'Google' / 'Chrome' / 'Application' / 'chrome.exe'; mine.parent.mkdir(parents=True); mine.write_text('')
            with mock.patch.dict(os.environ, {'PROGRAMFILES': d + 'x', 'PROGRAMFILES(X86)': d + 'y'}), mock.patch.object(bv.shutil, 'which', return_value=None):
                self.assertEqual(bv.chrome_exe(), str(mine))

    @pytest.mark.real_chrome
    def test_a_chrome_that_cannot_start_on_its_own_desktop_starts_off_the_screen(self):
        if os.name != 'nt': self.skipTest('its own desktop is a Windows road')
        tried = []
        def spawn_chrome(argv, hidden=True):
            tried.append(hidden)
            if hidden: raise OSError('no desktop')
            return 77
        with mock.patch.object(bv, 'chrome_exe', return_value='chrome.exe'), mock.patch.object(bv, '_spawn_chrome', side_effect=spawn_chrome),              mock.patch.object(bv, '_listening', side_effect=lambda p, timeout=.25: bool(tried) and tried[-1] is False), mock.patch.object(bv.time, 'sleep'):
            self.assertEqual(bv.real_chrome('fallback'), 77)
        self.assertEqual(tried, [True, False])

    def test_the_session_name_rides_in_the_pty_environment(self):
        """Every pty gets AGENT_BROWSER_SESSION=tq-<sid>: whatever agent-browser command the agent
        runs lands in a session Taskuary can find - no cooperation from the agent needed."""
        self.assertEqual(bv.env('abc')['AGENT_BROWSER_SESSION'], 'tq-abc')
        self.assertEqual(terminal.clean_env({'AGENT_BROWSER_SESSION': 'tq-abc'})['AGENT_BROWSER_SESSION'], 'tq-abc')
        with mock.patch.dict(os.environ, {'AGENT_BROWSER_SESSION': 'inherited'}):
            self.assertEqual(terminal.clean_env(bv.env('x'))['AGENT_BROWSER_SESSION'], 'tq-x')   # ours wins over a parent's
        t = terminal.Term([sys.executable, '-c', "import os;print('SESS='+os.environ.get('AGENT_BROWSER_SESSION',''))"],
                          os.getcwd(), 'shell')
        try:
            until(lambda: 'SESS=' in t.scrollback(), 20)
            self.assertIn(f'SESS=tq-{t.sid}', t.scrollback())
        finally: t.close(); terminal.SESSIONS.pop(t.sid, None)

    def test_the_seed_names_the_browser_only_when_it_is_installed(self):
        with mock.patch('shutil.which', return_value=None): self.assertEqual(bv.hint(), '')
        with mock.patch('shutil.which', return_value='/usr/bin/agent-browser'):
            h = bv.hint()
            self.assertTrue(h)
            self.assertLess(len(h), 220)                           # the seed rides a capped tty line (test_terminal guards 1000)

    def test_close_is_a_no_op_without_the_tool_or_a_session(self):
        with mock.patch('shutil.which', return_value=None), mock.patch('subprocess.run') as run:
            bv.close('s9'); run.assert_not_called()
        with mock.patch('shutil.which', return_value='/x/agent-browser'), mock.patch.object(bv.spawn, 'output', return_value=(0, '')) as run:
            bv.close('s9'); run.assert_not_called()                # no .stream file: nothing to close
            (self.tmp / 'tq-s9.stream').write_text('1234')
            bv.close('s9')
            # ...its output to a file within CLOSE_WAIT: piped, a helper it left held close() past its timeout (45 s measured, for ever at IDLE_MS 0)
            self.assertEqual(run.call_args.args[:2], (['/x/agent-browser', '--session', 'tq-s9', 'close'], bv.CLOSE_WAIT))


class RelayTests(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(os.environ['TASKUARY_HOME']) / f'ab-{time.time_ns()}'; self.tmp.mkdir()
        self.env = mock.patch.dict(os.environ, {'AGENT_BROWSER_HOME': str(self.tmp)}); self.env.start()
        bv._CACHE.clear(); bv.LAST.clear()
        self.fake = FakeScreencast()
        (self.tmp / 'tq-r1.stream').write_text(str(self.fake.port))
        (self.tmp / 'tq-r1.target').write_text(json.dumps({'url': 'https://example.test/'}))
    def tearDown(self): self.fake.stop(); self.env.stop()

    def test_state_endpoint_reads_the_files(self):
        j = c.get('/api/terminals/r1/browser').json()
        self.assertEqual((j['open'], j['url'], j['port']), (True, 'https://example.test/', self.fake.port))
        self.assertEqual(c.get('/api/terminals/none/browser').json()['open'], False)

    def test_frames_flow_to_the_page_and_acks_flow_back(self):
        """Ack pacing is asked of agent-browser on the URL and the RENDERER's acks are forwarded -
        a proxy acking on receipt would leave frames queued upstream."""
        with c.websocket_connect('/api/terminals/r1/browser/ws') as ws:
            kinds = [ws.receive_json()['type'] for _ in range(3)]
            self.assertEqual(kinds, ['status', 'frame', 'url'])
            ws.send_json({'type': 'ack', 'seq': 7})
            ws.send_json({'type': 'input_keyboard', 'eventType': 'keyDown', 'key': 'a', 'text': 'a'})
            until(lambda: len(self.fake.got) >= 2, 5)
        self.assertEqual([m['type'] for m in self.fake.got], ['ack', 'input_keyboard'])
        self.assertIn('pacing=ack', self.fake.paths[0]); self.assertIn(f'maxFps={bv.MAX_FPS}', self.fake.paths[0])
        self.assertEqual(self.fake.origins[0], 'http://localhost')     # agent-browser admits localhost origins only
        # the newest frame and the page it showed are kept for Snapshot and the listing
        self.assertEqual((bv._frame(bv.LAST['r1']['frame']), bv.LAST['r1']['url']), (JPEG, 'https://example.test/login'))
        self.assertEqual(bv.state('r1', fresh=True)['url'], 'https://example.test/login')

    def test_the_tab_handed_to_him_is_the_view_while_the_agent_works_another(self):
        """The owner, 2026-11-23: a sign-in was handed to him on one site's tab, the agent opened LinkedIn in a new tab, and the view - the
        browser's active tab - showed LinkedIn under "Sign in to X". While his step waits on its tab, that tab is cast to the view and his
        keys go to it; the agent's own tab sends the view nothing."""
        cast, mine = [], base64.b64encode(b'his sign-in page').decode()
        async def fake_cast(ws, sid, tab, inbox):
            cast.append(tab)
            await ws.send_text(json.dumps({'type': 'frame', 'seq': 1, 'data': mine, 'metadata': {}}))
            while True: cast.append(json.loads(await inbox.get()))
        with mock.patch.object(bv, 'his_tab', return_value='H1'), mock.patch.object(bv, 'active_tab', return_value='A2'), \
             mock.patch.object(bv, 'front', return_value=True), mock.patch.object(bv, '_cast', fake_cast), mock.patch.object(bv, 'tab_url', return_value=''), \
             c.websocket_connect('/api/terminals/r1/browser/ws') as ws:
            frames, end = [], time.time() + 5
            while time.time() < end and not frames:
                m = ws.receive_json()
                if m['type'] == 'frame': frames.append(m['data'])
            ws.send_json({'type': 'input_keyboard', 'eventType': 'keyDown', 'key': 'a', 'text': 'a'})
            until(lambda: len(cast) >= 2, 5)
        self.assertEqual(frames, [mine], "the agent's own tab was drawn over his step")
        self.assertEqual(cast[:2], ['H1', {'type': 'input_keyboard', 'eventType': 'keyDown', 'key': 'a', 'text': 'a'}])
        until(lambda: self.fake.got, 5)
        self.assertEqual(self.fake.got, [{'type': 'ack', 'seq': 7}], "the agent's frame is acked and dropped; his keys never reach its tab")

    def test_the_tab_cast_to_him_says_where_its_page_went_on_every_navigation(self):
        """Walk 2, 2026-12-03: the pane's label stayed /code on the /device page - his tab's own cast sent frames only, never where the page
        went. Its top frame's navigations, and a route the page changes in place, are said to the view as the stream says them (`url`)."""
        from taskuary import signin
        sent, calls = [], []
        evs = [{'method': 'Page.frameNavigated', 'params': {'frame': {'id': 'H1', 'url': 'https://login.example/device'}}},
               {'method': 'Page.frameNavigated', 'params': {'frame': {'id': 'f2', 'parentId': 'H1', 'url': 'https://ads.example/x'}}},
               {'method': 'Page.navigatedWithinDocument', 'params': {'frameId': 'H1', 'url': 'https://login.example/device/confirm'}}]
        class Tab:
            async def send(self, raw): calls.append(json.loads(raw)['method'])
            def __aiter__(self): return self._it()
            async def _it(self):
                for e in evs: yield json.dumps(e)
            async def __aenter__(self): return self
            async def __aexit__(self, *a): return False
        class View:
            async def send_text(self, m): sent.append(json.loads(m))
        with mock.patch.object(bv, 'pages', return_value=[{'id': 'H1', 'webSocketDebuggerUrl': 'ws://127.0.0.1:1/devtools/page/H1'}]), \
             mock.patch('websockets.connect', lambda *a, **k: Tab()):
            asyncio.run(bv._cast(View(), 'r9', 'H1', asyncio.Queue()))
        self.assertIn('Page.enable', calls)
        self.assertEqual(sent, [{'type': 'url', 'url': 'https://login.example/device'}, {'type': 'url', 'url': 'https://login.example/device/confirm'}])
        self.assertEqual(bv.LAST['r9']['url'], 'https://login.example/device/confirm')

    def test_paste_never_follows_a_tab_switch_or_interrupts_sign_in(self):
        item = {'type': 'input_text', 'text': 'sample'}
        with mock.patch.object(bv, 'active_tab', return_value='A'), mock.patch.object(bv, 'devtools_url', return_value='local'), \
             mock.patch('taskuary.signin.Cdp') as connect, mock.patch.object(bv, 'shown_tab', return_value='B') as shown:
            self.assertFalse(bv._paste('sid', item))
            connect.return_value.call.assert_not_called()
            shown.return_value = 'A'
            with mock.patch.object(bv, 'FILLING', {'sid'}):
                self.assertFalse(bv._paste('sid', item))
            self.assertTrue(bv._paste('sid', item))
            connect.assert_called_with('local', 'A', exact=True)
            connect.return_value.call.assert_called_once_with('Input.insertText', {'text': 'sample'}, timeout=3)

    def test_his_tab_is_the_open_tab_a_step_waits_on_him_in(self):
        from taskuary import browsergate
        ts = [{'id': 'A2', 'url': 'https://www.linkedin.example/feed'}, {'id': 'H1', 'url': 'https://x.example/login'}]
        with mock.patch.object(terminal, 'get', return_value=SimpleNamespace(task_id=7)), mock.patch.object(bv, 'pages', return_value=ts):
            with mock.patch.object(browsergate, 'owner_tabs', return_value={'H1': 'x.example'}): self.assertEqual(bv.his_tab('r1'), 'H1')
            with mock.patch.object(browsergate, 'owner_tabs', return_value={'gone': 'x.example', '': 'a card naming no tab'}): self.assertEqual(bv.his_tab('r1'), '')
        # ...the strip marks the tab shown, by its address; and his input is DevTools' own call on that tab
        tabs = json.dumps({'type': 'tabs', 'tabs': [{'tabId': 't1', 'url': 'https://x.example/login', 'active': False},
                                                    {'tabId': 't2', 'url': 'https://www.linkedin.example/feed', 'active': True}]})
        self.assertEqual([t['active'] for t in json.loads(bv.shown_tabs(tabs, 'H1', ts))['tabs']], [True, False])
        self.assertEqual(bv.to_cdp({'type': 'input_mouse', 'eventType': 'mousePressed', 'x': 4, 'y': 5, 'button': 'left', 'clickCount': 1}),
                         ('Input.dispatchMouseEvent', {'x': 4, 'y': 5, 'button': 'left', 'clickCount': 1, 'type': 'mousePressed'}))
        self.assertIsNone(bv.to_cdp({'type': 'ack', 'seq': 3}))
        # ...and his paste as a paste: inserted once, the page's own input event (a user box that reads its keys took none of them typed)
        self.assertEqual(bv.to_cdp({'type': 'input_text', 'text': 'alex.doyle@northwind.example'}), ('Input.insertText', {'text': 'alex.doyle@northwind.example'}))

    def test_the_window_his_tab_opens_is_shown_to_him_until_it_closes(self):
        """The owner, 2026-12-31: "sign in with google did not work as well? the popup is not showing" - on a sign-in handed to him the view held to
        his tab while Google's window waited where he could not see it. A window his tab opens is his; one the agent's tab opened, or one that
        stood before the step was handed over, is not; and an opener Chrome did not say is asked for again."""
        from taskuary import browsergate, signin
        H, OLD, G, OTHER = ({'id': i, 'url': f'https://{i.lower()}.example/'} for i in ('H1', 'OLD', 'G1', 'A9'))
        rounds, asked = [[H, OLD], [G, H, OLD, OTHER], [G, H, OLD, OTHER], [H, OLD, OTHER]], []
        class Stop:
            n = 0
            def wait(self, _): self.n += 1; seen.append(bv.his_tab('pop')) if self.n > 1 else None; now[0] = min(self.n, 3); return self.n > 3
        class Chrome:
            def __init__(self, *a, **k): pass
            def call(self, *a, **k):
                asked.append(1)
                if len(asked) == 1: raise signin.SignInError('the browser did not answer')
                return {'targetInfos': [{'targetId': 'H1'}, {'targetId': 'OLD', 'openerId': 'H1'}, {'targetId': 'G1', 'openerId': 'H1'}, {'targetId': 'A9', 'openerId': 'A2'}]}
            def close(self): pass
        now, seen, moved = [0], [], []; self.addCleanup(bv._POPPED.clear)
        with mock.patch.object(terminal, 'get', return_value=SimpleNamespace(task_id=7)), mock.patch.object(bv, 'pages', side_effect=lambda sid: rounds[now[0]]), \
             mock.patch.object(browsergate, 'owner_tabs', return_value={'H1': 'x.example'}), mock.patch.object(bv, 'arrived', return_value=set()), \
             mock.patch.object(bv, 'refused'), mock.patch.object(bv, 'devtools_url', return_value='local'), mock.patch.object(signin, 'Cdp', Chrome), mock.patch.object(bv, 'active_tab', return_value='A2'):
            bv._follow('pop', Stop(), 0, lambda sid, t: moved.append(t))
            self.assertEqual(seen, ['H1', 'G1', 'H1'], 'not answered yet, then the window his tab opened, then his tab once it closed')
        self.assertEqual((moved, len(asked)), ([], 2), "the agent's own tab was moved, or Chrome was asked on every look")

    def test_a_press_on_a_tab_switches_the_browser_to_it_and_is_never_sent_to_the_page(self):
        """The owner, 2026-11-15: several sites in one task are tabs of its one browser, and the view lists them. A press on one reaches
        agent-browser as `tab <id>` - an argv list, its own id form only - and never the stream, which has no such message; while a sign-in
        is typed it does nothing. The agent is told, in the one place it is told how its browser works, to work each site in a tab."""
        with mock.patch.object(bv, 'switch_tab', return_value=True) as sw, c.websocket_connect('/api/terminals/r1/browser/ws') as ws:
            for _ in range(3): ws.receive_json()
            ws.send_json({'type': 'tab', 'tab': 't2'}); ws.send_json({'type': 'tab', 'tab': 't2 & del x'}); ws.send_json({'type': 'ack', 'seq': 7})
            until(lambda: self.fake.got, 5)
        self.assertEqual([x.args for x in sw.call_args_list], [('r1', 't2')])
        self.assertEqual(self.fake.got, [{'type': 'ack', 'seq': 7}])
        with mock.patch.object(bv, 'program', return_value='agent-browser'), mock.patch.object(bv.spawn, 'popen') as po:
            po.return_value.wait.return_value = 0
            self.assertTrue(bv.switch_tab('r1', 't3'))
            self.assertEqual(po.call_args.args[0], ['agent-browser', '--session', 'tq-r1', 'tab', 't3'])
            self.assertFalse(bv.switch_tab('r1', 't3; rm'))

    def test_a_page_the_agent_went_to_after_the_view_closed_is_the_page_named(self):
        """The view was shown for a sign-in and closed; the agent then went to ANOTHER site, with no relay to hear it. The address the view
        last heard outlived it: handed a human check there, the owner read "Your turn in the browser on <the first site>" over the second
        site's page, its address bar naming the first (the browser round, 2026-11-14). agent-browser's own word, written since, is the page."""
        with c.websocket_connect('/api/terminals/r1/browser/ws') as ws:
            for _ in range(3): ws.receive_json()
        self.assertEqual(bv.state('r1', fresh=True)['url'], 'https://example.test/login')      # the owner's own click moved it: the view's word stands
        t = self.tmp / 'tq-r1.target'
        t.write_text(json.dumps({'url': 'https://other.example/check'})); os.utime(t, (time.time() + 5, time.time() + 5))
        self.assertEqual(bv.state('r1', fresh=True)['url'], 'https://other.example/check')
        # ...the same page with its query cut off is no other page: the view's fuller word for it is kept (page_url)
        bv.remember('r1', json.dumps({'type': 'url', 'url': 'https://other.example/check?app=1'}))
        os.utime(t, (time.time() + 9, time.time() + 9))
        self.assertEqual(bv.state('r1', fresh=True)['url'], 'https://other.example/check?app=1')

    def test_the_view_opens_on_the_page_as_it_is_now_not_on_the_last_picture_it_showed(self):
        """agent-browser greets a new viewer with the frame it last sent anyone - a minute old, of the page before - and only then the page
        as it is. Handed a human check, the owner saw the account page of the site before under "Your turn ... on <this site>" for a beat
        (recorded, the browser round 2026-11-14). The old picture is dropped, and acked so the stream goes on; and the tabs it greets with
        say where the page is, query and all, before anything moves."""
        self.fake.stop()
        old, new = int((time.time() - 60) * 1000), int(time.time() * 1000)
        self.fake = FakeScreencast(greet=[
            {'type': 'status', 'connected': True, 'screencasting': False},
            {'type': 'tabs', 'tabs': [{'active': False, 'url': 'https://example.test/other'}, {'active': True, 'url': 'https://example.test/check?app=1'}]},
            {'data': 'T0xE', 'metadata': {'deviceWidth': 980, 'timestamp': old}, 'seq': 39, 'type': 'frame'},
            {'data': JPEG, 'metadata': {'deviceWidth': 980, 'timestamp': new}, 'seq': 40, 'type': 'frame'}])
        (self.tmp / 'tq-r1.stream').write_text(str(self.fake.port)); bv._CACHE.clear()
        with c.websocket_connect('/api/terminals/r1/browser/ws') as ws:
            got = [ws.receive_json() for _ in range(3)]
            until(lambda: self.fake.got, 5)
            got = got + [ws.receive_json()]
        self.assertEqual([(m['type'], m.get('seq')) for m in got], [('status', None), ('status', None), ('tabs', None), ('frame', 40)])
        self.assertEqual(self.fake.got[0], {'type': 'ack', 'seq': 39})
        self.assertEqual((bv._frame(bv.LAST['r1']['frame']), bv.state('r1', fresh=True)['url']), (JPEG, 'https://example.test/check?app=1'))
        # ...a still page someone else is already watching sends no newer picture: the one it greets with is the page, and is shown
        self.fake.stop(); self.fake = FakeScreencast(greet=[{'type': 'status', 'connected': True, 'screencasting': True},
                                                            {'data': JPEG, 'metadata': {'timestamp': old}, 'seq': 39, 'type': 'frame'}])
        (self.tmp / 'tq-r1.stream').write_text(str(self.fake.port)); bv._CACHE.clear()
        with c.websocket_connect('/api/terminals/r1/browser/ws') as ws:
            self.assertEqual([ws.receive_json().get('seq') for _ in range(3)][-1], 39)

    def test_a_frame_held_back_for_a_sign_in_is_acked_by_the_relay_so_the_view_comes_back(self):
        """While Taskuary types a sign-in no frame reaches the page - and under ack pacing a frame nobody acks is the last one sent: the
        view stood frozen on the sign-in form for good after the fill. The relay acks what it drops; the page's own ack still goes
        through mid-fill, and its keys and clicks do not."""
        bv.FILLING.add('r1'); self.addCleanup(bv.FILLING.discard, 'r1')
        with c.websocket_connect('/api/terminals/r1/browser/ws') as ws:
            self.assertEqual([ws.receive_json()['type'] for _ in range(2)], ['status', 'url'])     # the frame was held back
            ws.send_json({'type': 'ack', 'seq': 6})
            ws.send_json({'type': 'input_keyboard', 'eventType': 'keyDown', 'key': 'a', 'text': 'a'})
            ws.send_json({'type': 'ack', 'seq': 8})
            until(lambda: len(self.fake.got) >= 3, 5)
        self.assertEqual(self.fake.got, [{'type': 'ack', 'seq': 7}, {'type': 'ack', 'seq': 6}, {'type': 'ack', 'seq': 8}])

    def test_no_browser_refuses_the_socket_like_a_missing_terminal(self):
        from starlette.websockets import WebSocketDisconnect
        with self.assertRaises(WebSocketDisconnect) as cm:
            with c.websocket_connect('/api/terminals/nothing/browser/ws') as ws: ws.receive_json()
        self.assertEqual(cm.exception.code, 4404)

    def test_snapshot_files_the_frame_on_the_task(self):
        s = server.store
        tid = s.create_task({'Title': 'browser work', 'Kind': 'coding'}, 'o')
        s.add_message({'TaskId': tid, 'Channel': 'email', 'Subject': 'log in please', 'BodyText': 'x', 'Status': 'new'})
        self.assertEqual(c.post('/api/terminals/r1/browser/snapshot', json={'task_id': tid}).status_code, 422)   # no frame yet
        with c.websocket_connect('/api/terminals/r1/browser/ws') as ws:
            for _ in range(3): ws.receive_json()
        j = c.post('/api/terminals/r1/browser/snapshot', json={'task_id': tid}).json()
        self.assertEqual(j['page'], 'https://example.test/login'); self.assertTrue(j['name'].endswith('.jpg'))
        atts = c.get(f"/api/messages/{s.list_messages(tid)[0]['MessageId']}/attachments").json()['data']
        self.assertEqual([(a['name'], a['content_type'], a['is_image']) for a in atts], [(j['name'], 'image/jpeg', True)])
        r = c.get(j['url'])
        self.assertEqual((r.status_code, r.content), (200, base64.b64decode(JPEG)))
        self.assertIn('Browser snapshot of https://example.test/login', s.list_comments(tid)[-1]['Body'])
        # a session on no task, with no task named, is refused - not attached to a guess
        self.assertEqual(c.post('/api/terminals/r1/browser/snapshot', json={}).status_code, 422)

    def test_a_snapshot_names_a_page_the_relay_never_heard_a_url_for(self):
        """A pane opened on a page already loaded gets frames and no url message - the page still has a name."""
        s = server.store
        tid = s.create_task({'Title': 'portal', 'Kind': 'general'}, 'o')
        s.add_message({'TaskId': tid, 'Channel': 'email', 'Subject': 'x', 'BodyText': 'x', 'Status': 'new'})
        bv.remember('r1', json.dumps({'data': JPEG, 'type': 'frame'}))
        self.assertEqual(c.post('/api/terminals/r1/browser/snapshot', json={'task_id': tid}).json()['page'], 'https://example.test/')


class RememberTests(unittest.TestCase):
    """What Snapshot files. The kind was read off the message's HEAD, and agent-browser 0.38.2 puts `data`
    first - so no frame was ever kept and Snapshot answered "no frame yet" over a painting page (2026-10-02)."""
    def setUp(self): bv.LAST.clear()

    def test_a_frame_is_kept_whatever_order_its_keys_come_in(self):
        for i, m in enumerate([{'type': 'frame', 'seq': 1, 'data': 'QUFB'}, {'data': 'QkJC', 'seq': 2, 'type': 'frame'},
                               {'seq': 3, 'data': 'Q0ND', 'metadata': {'deviceWidth': 9}, 'type' : 'frame'}]):
            bv.remember('k', json.dumps(m, separators=(',', ':') if i else (', ', ': ')))
            self.assertEqual(bv._frame(bv.LAST['k']['frame']), m['data'])

    def test_the_page_is_kept_and_nothing_else_is(self):
        bv.remember('k', json.dumps({'url': 'https://a.example/', 'type': 'url'}))
        for m in [{'type': 'status', 'connected': False}, {'type': 'tabs', 'tabs': []},
                  {'type': 'console', 'text': '"type":"frame"'}, {'type': 'url', 'url': 'https://b.example/?q="type":"frame"'}]:
            bv.remember('k', json.dumps(m))
        self.assertEqual((bv.LAST['k']['frame'], bv.LAST['k']['url']), ('', 'https://b.example/?q="type":"frame"'))
        bv.remember('k', 'not json "type":"url"'); bv.remember('k', '{"type":"url"}')   # junk and an empty url change nothing
        self.assertEqual(bv.LAST['k']['url'], 'https://b.example/?q="type":"frame"')


class NavigateTests(unittest.TestCase):
    """The owner's own address bar. The agent is told to hand the keyboard over for a password or
    a 2FA code, and until this there was nowhere to hand it to: Take over forwards clicks, and
    about:blank has nothing to click."""
    def setUp(self):
        self.calls = []
        self.open = mock.patch.object(bv, 'state', side_effect=lambda sid, fresh=False: {'open': sid != 'dead', 'url': '', 'port': 1})
        self.which = mock.patch.object(bv.shutil, 'which', return_value='agent-browser')
        self.open.start(); self.which.start()
        def popen(argv, **kw):
            self.calls.append((argv, kw))
            return mock.Mock(wait=mock.Mock(return_value=0), kill=mock.Mock())
        self.popen = mock.patch.object(bv.spawn, 'popen', side_effect=popen); self.popen.start()
        # ...and the session's own Chrome, which a command first asks over its DevTools port whether a load is stuck (browserview.unstick):
        # none answers here - left real, it reached for a port on this machine, and macOS CI's guard refused it (2026-11-18)
        self.cdp = mock.patch.object(bv, '_devtools', return_value=None); self.cdp.start()
    def tearDown(self):
        for p in (self.open, self.which, self.popen, self.cdp): p.stop()

    def test_a_bare_host_is_https_and_the_argv_is_a_list(self):
        self.assertEqual(bv.navigate('s', ' adp.com/login '), 'https://adp.com/login')
        argv, _ = self.calls[0]
        self.assertEqual(argv[:4], ['agent-browser', '--session', 'tq-s', 'open'])
        self.assertEqual(argv[4], 'https://adp.com/login')

    @unittest.skipUnless(sys.platform == 'win32', "builds Windows paths - pathlib cannot make them elsewhere")
    def test_on_windows_the_npm_shim_is_skipped_so_an_ampersand_stays_in_the_address(self):
        """npm's agent-browser.cmd runs through cmd.exe, which cut https://portal.example/?app=1&return=... at the & and ran the rest
        as a command - the page sat on a white spinner. The shim only starts the .exe beside it, so the .exe is what runs."""
        d = Path(os.environ['TASKUARY_HOME']) / f'npm-{time.time_ns()}'
        native = d / 'node_modules' / 'agent-browser' / 'bin' / 'agent-browser-win32-x64.exe'
        native.parent.mkdir(parents=True); native.write_bytes(b''); (d / 'agent-browser.cmd').write_text('@ECHO off')
        url = 'https://portal.example/signin/?app=1&return=https://portal.example/home&target=%23/home'
        with mock.patch.object(bv.shutil, 'which', return_value=str(d / 'agent-browser.cmd')), mock.patch.object(bv.os, 'name', 'nt'), \
             mock.patch('platform.machine', return_value='AMD64'):
            self.assertEqual(bv.program(), str(native))
            bv.navigate('s', url)
        self.assertEqual(self.calls[0][0], [str(native), '--session', 'tq-s', 'open', url])
        # ...and elsewhere, or with no .exe beside the shim, it is what PATH says
        with mock.patch.object(bv.shutil, 'which', return_value='/usr/bin/agent-browser'): self.assertEqual(bv.program(), '/usr/bin/agent-browser')
        native.unlink()
        with mock.patch.object(bv.shutil, 'which', return_value=str(d / 'agent-browser.cmd')), mock.patch.object(bv.os, 'name', 'nt'):
            self.assertEqual(bv.program(), str(d / 'agent-browser.cmd'))

    def test_only_http_addresses_are_opened(self):
        """A pane that runs whatever is typed at it is a hole; http(s) is the whole job here."""
        for bad in ('file:///c:/secrets.txt', 'javascript:alert(1)', 'data:text/html,<b>x', 'chrome://net-internals'):
            with self.assertRaises(ValueError): bv.navigate('s', bad)
        self.assertEqual(self.calls, [])

    def test_nothing_typed_and_no_browser_are_both_refused(self):
        with self.assertRaises(ValueError): bv.navigate('s', '   ')
        with self.assertRaises(ValueError): bv.navigate('dead', 'example.com')
        self.assertEqual(self.calls, [])

    def test_the_output_never_goes_to_a_pipe(self):
        """THE REGRESSION THIS GUARDS. `open` leaves a daemon running and the daemon INHERITS the
        pipe, so a captured call waits for a process built to outlive it - and `timeout` does not
        save you: TimeoutExpired kills the CLI, then blocks again draining the same pipe. Measured
        on Windows: a piped open asked to give up after 45s returned after 156.9s, when the browser
        was closed by hand. A request thread would hang there, and the owner would never be told
        whether his page opened."""
        bv.navigate('s', 'example.com')
        _, kw = self.calls[0]
        self.assertNotIn(bv.subprocess.PIPE, (kw.get('stdout'), kw.get('stderr')))
        self.assertEqual(kw.get('stdin'), bv.subprocess.DEVNULL)

    def test_a_refusal_says_what_agent_browser_said(self):
        def popen(argv, **kw):
            kw['stdout'].write(b'noise\nError: net::ERR_NAME_NOT_RESOLVED\n')
            return mock.Mock(wait=mock.Mock(return_value=1), kill=mock.Mock())
        with mock.patch.object(bv.spawn, 'popen', side_effect=popen):
            with self.assertRaises(ValueError) as e: bv.navigate('s', 'nope.test')
        self.assertIn('ERR_NAME_NOT_RESOLVED', str(e.exception))

    def test_a_page_that_never_loads_kills_the_cli_and_says_so(self):
        killed = mock.Mock()
        def popen(argv, **kw):
            return mock.Mock(wait=mock.Mock(side_effect=bv.subprocess.TimeoutExpired(argv, 1)), poll=mock.Mock(return_value=None), kill=killed)
        with mock.patch.object(bv.spawn, 'popen', side_effect=popen):
            with self.assertRaises(ValueError) as e: bv.navigate('s', 'slow.test')
        self.assertTrue(killed.called)
        self.assertIn('watch the pane', str(e.exception))

    def test_the_endpoint_answers_with_the_address_it_opened(self):
        r = c.post('/api/terminals/s/browser/open', json={'url': 'adp.com'})
        self.assertEqual((r.status_code, r.json()), (200, {'url': 'https://adp.com'}))
        self.assertEqual(c.post('/api/terminals/s/browser/open', json={'url': 'file:///etc/passwd'}).status_code, 422)


if __name__ == '__main__': unittest.main()


class StuckLoadTests(unittest.TestCase):
    """A page whose server takes the connection and never answers: agent-browser's `open` gave up after ~30 s with the load still pending,
    and every command of the session after it - `get url`, `snapshot`, the next `open`, the sign-in's `get cdp-url` - hung behind it
    (measured on 0.41.2). The load is stopped over the session's own DevTools port before the next command, and after one of Taskuary's own."""

    def setUp(self):
        from taskuary import signin
        self.stopped, self.pages = [], [{'type': 'page', 'id': 'A', 'url': 'https://slow.example/report'},     # pending: history is elsewhere
                                         {'type': 'page', 'id': 'B', 'url': 'https://portal.example/runs#top'}]  # settled
        on = {'A': 'https://portal.example/', 'B': 'https://portal.example/runs'}
        test = self
        class Cdp:
            def __init__(self, ws, target): self.t = target
            def call(self, method, params=None, top=False, timeout=10.0):
                if method == 'Page.stopLoading': test.stopped.append(self.t)
                return {'currentIndex': 0, 'entries': [{'url': on[self.t]}]} if method == 'Page.getNavigationHistory' else {}
            def close(self): pass
        answers = lambda sid, path: {'webSocketDebuggerUrl': 'ws://127.0.0.1:9/devtools/browser/x'} if path == '/json/version' else self.pages
        for p in (mock.patch.object(signin, 'Cdp', Cdp), mock.patch.object(bv, '_devtools', side_effect=answers)):
            p.start(); self.addCleanup(p.stop)
        self.addCleanup(bv._BEGAN.pop, 'st', None)

    def test_a_load_left_pending_past_its_wait_is_stopped_before_the_next_command(self):
        bv._BEGAN['st'] = time.time() - bv.STUCK - 5
        self.assertTrue(bv.began('st'))
        self.assertEqual(self.stopped, ['A'])

    def test_a_load_still_inside_its_wait_is_left_alone(self):
        bv._BEGAN['st'] = time.time() - 3                   # a click that is navigating now, and a look right after it
        self.assertFalse(bv.began('st'))
        self.assertEqual(self.stopped, [])

    def test_an_open_of_taskuarys_own_that_failed_on_it_says_it_was_stopped_and_the_next_look_runs(self):
        from taskuary import browsergate
        def popen(argv, **kw):
            kw['stdout'].write(b'Failed to read: Resource temporarily unavailable (os error 11)\n')
            return mock.Mock(wait=mock.Mock(return_value=1), kill=mock.Mock())
        with mock.patch.object(bv, 'program', return_value='agent-browser'), mock.patch.object(bv.spawn, 'popen', side_effect=popen), \
             mock.patch.object(bv, 'STUCK', 0):
            rc, said = browsergate._run('st', ['open', 'https://slow.example/report'], 45, 'api')
        self.assertEqual(rc, 1); self.assertIn(bv.STOPPED, said); self.assertEqual(self.stopped, ['A'])

    def test_the_owners_address_bar_says_it_in_one_plain_line(self):
        def popen(argv, **kw):
            kw['stdout'].write(b'Failed to read: Resource temporarily unavailable (os error 11)\n')
            return mock.Mock(wait=mock.Mock(return_value=1), kill=mock.Mock())
        with mock.patch.object(bv, 'program', return_value='agent-browser'), mock.patch.object(bv.spawn, 'popen', side_effect=popen), \
             mock.patch.object(bv, 'state', return_value={'open': True}), mock.patch.object(bv, 'STUCK', 0):
            with self.assertRaises(ValueError) as e: bv.navigate('st', 'https://slow.example/report')
        self.assertTrue(str(e.exception).startswith('It had not finished loading')); self.assertIn('Taskuary stopped it', str(e.exception))

    def test_the_agents_next_browser_line_stops_it_first(self):
        from taskuary import browsergate, gate
        bv._BEGAN['st'] = time.time() - bv.STUCK - 5
        with mock.patch.object(bv, 'on_demand'), mock.patch.object(browsergate, 'check', return_value={}):
            gate.judge(MemoryStore(), 1, 'st', 'agent-browser get url')
        self.assertEqual(self.stopped, ['A'])

    def test_the_sign_in_reaches_chrome_on_its_own_port_not_through_agent_browser(self):
        from taskuary import signin
        with mock.patch.object(bv.spawn, 'popen') as asked:
            self.assertEqual(signin._cdp_url('st'), 'ws://127.0.0.1:9/devtools/browser/x')
        asked.assert_not_called()


class TheAddressIsTheTabsOwnTests(unittest.TestCase):
    """agent-browser rewrites its .target only at its next command: after an open that errored ("This site can't be reached") or never
    finished, the file still named the page before it - the PAGE an API agent read, the page an act was judged on, and the site a sign-in
    ask was pinned to and the owner shown."""

    def setUp(self):
        files = {'target': json.dumps({'targetId': 'T1', 'url': 'https://portal.example/runs'}), 'stream': '4242'}
        self.tabs = [{'type': 'page', 'id': 'T0', 'url': 'about:blank'}, {'type': 'page', 'id': 'T1', 'url': 'https://login.vendor.example/signin?next=%2F'}]
        for p in (mock.patch.object(bv, '_read', side_effect=lambda name, ext: files.get(ext, '')), mock.patch.object(bv, '_listening', return_value=True),
                  mock.patch.object(bv, '_devtools', side_effect=lambda sid, path: self.tabs)):
            p.start(); self.addCleanup(p.stop)
        self.addCleanup(bv._CACHE.pop, 't1', None)

    def test_the_tab_agent_browser_names_is_read_live_from_its_chrome(self):
        from taskuary import browsergate, signin
        self.assertEqual(bv.state('t1', fresh=True)['url'], 'https://login.vendor.example/signin?next=%2F')
        self.assertEqual(browsergate.address('t1'), 'https://login.vendor.example/signin?next=%2F')
        self.assertEqual(signin.site_of(bv.state('t1', fresh=True)['url']), 'vendor.example')

    def test_a_chrome_that_does_not_answer_leaves_the_file_as_before(self):
        self.tabs = None
        self.assertEqual(bv.state('t1', fresh=True)['url'], 'https://portal.example/runs')


# A WINDOW THE PAGE OPENS IS FOLLOWED (the owner, live 2026-11-19: "Continue with Google" on a site's sign-in did nothing he could see)


def test_google_s_own_refusal_page_is_told_to_its_agent_and_puts_no_step_to_him():
    """Google's refusal page raised a step for him by itself ("Sign in with its own email and password instead") - a hand-over nobody asked
    for. It is a fact of the agent's page: told to it once a session, and the agent decides what comes next."""
    told = []
    with mock.patch('taskuary.terminal.get', return_value=SimpleNamespace(task_id=7)), mock.patch.object(bv, 'your_turn') as step, \
         mock.patch('taskuary.browsergate._tell', side_effect=lambda st, tid, text, **k: told.append(text)):
        assert bv.refused('fw2', 'https://accounts.google.com/v3/signin/rejected?continue=x')
        assert not bv.refused('fw2', 'https://accounts.google.com/v3/signin/rejected')          # once a session
        assert not bv.refused('fw3', 'https://accounts.google.com/v3/signin/identifier')
    step.assert_not_called(); assert len(told) == 1 and 'email-and-password' in told[0]


# A HELD STEP'S BROWSER THAT IS GONE IS NOT DIALLED (the owner's live app, 2026-12-01: GET /assistant 10-22 s a poll). Every read of a task
# asked the browser of each held browser step whether its tab was still on its page; a browser an earlier run of the app had opened was gone,
# and a connect to a port nobody listens on is retried for ~2 s on Windows - five held steps, 10 s a read. The answer is the same: unread, lit.
def test_a_gone_browsers_tabs_are_read_without_dialling_it():
    port = _free_port()
    with mock.patch.dict(bv._PORTS, {'gone-1': port}):
        if os.name == 'nt': assert bv.listens(port) is False
        with socket.socket() as so:
            so.bind(('127.0.0.1', 0)); so.listen()
            assert bv.listens(so.getsockname()[1]) is (True if os.name == 'nt' else None)
        assert bv.pages('gone-1') == [] and bv.tab_url('gone-1') == ''
        with mock.patch.object(bv, 'listens', return_value=False), mock.patch('urllib.request.build_opener', side_effect=AssertionError('dialled')):
            assert bv.pages('gone-1') == [] and not bv._listening(port)
        from taskuary import browsergate
        assert browsergate.held_on('gone-1', {'url': 'https://vendor.example/form'}) is None        # ...unread: its card stays lit, as before


# A DOWNLOAD IS TOLD BY ITS PATH (the owner, 2026-11-19: "the browser must work like a regular user's; no dead ends")
def test_browser_and_guide_share_the_session_download_folder_without_watcher(tmp_path, monkeypatch):
    from taskuary import agenttools, config, webtools, workerstate
    monkeypatch.setattr(config, 'home', lambda: tmp_path)
    monkeypatch.setattr(workerstate, '_live', lambda tid: SimpleNamespace(sid='session-7'))
    monkeypatch.setattr(webtools, 'browse', lambda store, tid, args, sid: f'Page for {sid}')
    monkeypatch.setattr(bv, 'stands', lambda *args: '')
    folder = bv.downloads('session-7')
    folder.mkdir(parents=True)
    (folder / 'unfinished.xlsx.crdownload').touch()
    other = bv.downloads('session-8')
    other.mkdir()
    (other / 'private.xlsx').touch()
    assert str(folder) in agenttools._call(None, 7, 'guide', {'topic': 'browser'}, {})
    def read():
        return agenttools._call(None, 7, 'browser', {'act': 'read'}, {})
    assert str(folder) in read()
    (folder / 'June variance - Summary.xlsx').touch()
    result = read()
    assert 'Page for session-7' in result and 'June variance - Summary.xlsx' in result
    assert 'unfinished' not in result and 'private.xlsx' not in result


def test_a_finished_download_is_told_by_its_path(tmp_path):
    told = []
    with mock.patch.object(bv, 'downloads', return_value=tmp_path), mock.patch('taskuary.terminal.get', return_value=SimpleNamespace(task_id=7)), \
            mock.patch('taskuary.browsergate._tell', side_effect=lambda st, tid, text, **k: told.append(text)):
        had = bv.arrived('dl1', set())
        (tmp_path / 'statement.pdf.crdownload').write_text('x'); had = bv.arrived('dl1', had)
        assert told == []                                                                 # still coming
        (tmp_path / 'statement.pdf').write_text('x'); bv.arrived('dl1', had)
    assert len(told) == 1 and str(tmp_path / 'statement.pdf') in told[0] and 'outputs folder' in told[0]


# A BROWSER THAT HANGS OR WILL NOT START (a HIPAA AI walk on another user's computer, 2026-11-25: "Opening whois.com in the browser" spun for
# over a minute and the app froze) - measured on a throwaway home with a stand-in Chrome: five views onto a Chrome that took connections and
# never answered held every request of the app for 15 s; a Chrome that never answered, or closed as it started, took 102 s to be said
def test_a_view_opening_onto_a_hung_browser_never_holds_the_event_loop():
    asked, freed, let_go = threading.Event(), threading.Event(), []
    # a browser that does not answer until the loop itself frees it: read on the loop, nothing could, and its wait runs out unfreed
    def hung(sid, fresh=False): asked.set(); let_go.append(freed.wait(10)); return {'open': False, 'url': '', 'port': 0}
    class View:
        async def close(self, code=None): pass
    async def main():
        async def other_work():                     # the app's other sockets and requests, on the loop while the browser hangs
            while not asked.is_set(): await asyncio.sleep(.01)
            for _ in range(3): await asyncio.sleep(0)
            freed.set()
        await asyncio.gather(bv.relay(View(), 'hung'), other_work())
    with mock.patch.object(bv, 'state', side_effect=hung): asyncio.run(main())
    assert let_go == [True], 'every socket and request of the app waited on the browser'



@pytest.mark.real_chrome
def test_a_chrome_that_closes_as_it_starts_is_a_failure_at_once_said_by_its_exit_code():
    slept = []
    def spawned(argv, hidden=True): bv._KIDS[99] = lambda: 3; return 99
    with mock.patch.object(bv, 'chrome_exe', return_value='chrome.exe'), mock.patch.object(bv, '_spawn_chrome', side_effect=spawned), \
            mock.patch.object(bv, '_listening', return_value=False), mock.patch.object(bv, '_end_daemon') as ended, \
            mock.patch.object(bv, 'time', SimpleNamespace(monotonic=lambda: sum(slept), time=time.time, sleep=slept.append)):   # its clock moves only as it waits
        assert bv.real_chrome('gone') is None
    assert slept == []                                                          # read off its exit code before any wait for its port
    assert 'closed as soon as it started (exit code 3)' in bv.failed_why('gone') and not ended.called
    assert 99 not in bv._KIDS


class BrowserBarTests(unittest.TestCase):
    """The owner, 2026-12-01: "in browser view you can't hit the back button" - and "it can be regular browser inside it no?". The view's bar
    drives the session's real Chrome over its DevTools port: Back and Forward walk the shown tab's own history, Reload reloads it, a tab is
    closed or opened in that Chrome. No Chrome in CI: its DevTools answers stand in, as StuckLoadTests' do."""

    def setUp(self):
        from taskuary import signin
        self.calls, self.closed, self.switched = [], [], []
        self.pages = [{'type': 'page', 'id': 'A', 'url': 'https://vendor.example/invoices?page=2'},
                      {'type': 'page', 'id': 'B', 'url': 'https://news.example/today'}]
        hist = {'currentIndex': 1, 'entries': [{'id': 11, 'url': 'https://vendor.example/invoices'}, {'id': 12, 'url': 'https://vendor.example/invoices?page=2'},
                                               {'id': 13, 'url': 'https://vendor.example/invoices?page=3'}]}
        test = self
        class Cdp:
            def __init__(self, ws, target, exact=False): self.t = target
            def call(self, method, params=None, top=False, timeout=10.0):
                test.calls.append((self.t, method, params)); return hist if method == 'Page.getNavigationHistory' else {}
            def close(self): pass
        def answers(sid, path):
            if path == '/json/version': return {'webSocketDebuggerUrl': 'ws://127.0.0.1:9/devtools/browser/x'}
            if path.startswith('/json/close/'): self.closed.append(path.rsplit('/', 1)[1]); return {}
            return self.pages
        for p in (mock.patch.object(signin, 'Cdp', Cdp), mock.patch.object(bv, '_devtools', side_effect=answers),
                  mock.patch.object(bv, 'state', return_value={'open': True}), mock.patch.object(bv, 'his_tab', return_value=''),
                  mock.patch.object(bv, 'active_tab', return_value='A'), mock.patch.object(bv, '_new_tab', return_value='C'),
                  mock.patch.object(bv, 'switch_tab', side_effect=lambda sid, t: self.switched.append(t) or True)):
            p.start(); self.addCleanup(p.stop)

    def press(self, act, **kw): return c.post('/api/terminals/s/browser/nav', json={'act': act, **kw})

    def test_back_and_forward_walk_the_shown_tabs_own_history(self):
        r = self.press('back')
        self.assertEqual((r.status_code, r.json()), (200, {'done': True, 'url': 'https://vendor.example/invoices'}))
        self.assertIn(('A', 'Page.navigateToHistoryEntry', {'entryId': 11}), self.calls)
        self.assertEqual(self.press('forward').json()['url'], 'https://vendor.example/invoices?page=3')
        self.assertIn(('A', 'Page.navigateToHistoryEntry', {'entryId': 13}), self.calls)

    def test_reload_reloads_the_tab_shown_and_a_step_of_his_is_the_tab_shown(self):
        with mock.patch.object(bv, 'his_tab', return_value='B'): self.assertEqual(self.press('reload').status_code, 200)
        self.assertEqual(self.calls, [('B', 'Page.reload', None)])

    def test_a_tab_is_closed_and_opened_in_the_real_chrome(self):
        self.assertEqual(self.press('close', tab='t2', url='https://news.example/today').status_code, 200)
        self.assertEqual((self.closed, self.switched), (['B'], []), "another tab closed: the agent's own stays where it is")
        self.assertEqual(self.press('close').status_code, 200)
        self.assertEqual((self.closed[-1], self.switched), ('A', ['B']), "the agent's own tab closed: it works the one left")
        self.assertEqual(self.press('new').json(), {'done': True, 'tab': 'C'})
        self.assertEqual(self.switched[-1], 'C', 'the new tab is the one shown')

    def test_nothing_runs_while_a_sign_in_is_typed_and_an_unknown_press_is_refused(self):
        bv.FILLING.add('s'); self.addCleanup(bv.FILLING.discard, 's')
        self.assertEqual(self.press('back').status_code, 422)
        bv.FILLING.discard('s')
        self.assertEqual(self.press('print').status_code, 422)
        self.assertEqual(self.calls, [])


class ChatLinkTests(unittest.TestCase):
    """The owner, 2026-12-01: a web link in the chat opened a framed preview and "Open in browser" - "useless. if they do that it won't be
    sent back to taskuary". His press opens it in the task's own browser, a tab of its agent's Chrome; the app's own address never."""

    def setUp(self):
        self.s = MemoryStore()
        self.tid = self.s.create_task({'Title': 'Check the vendor invoice for Erin', 'Kind': 'general', 'Status': 'in_progress'}, 'owner')
        p = mock.patch.object(server, 'store', self.s); p.start(); self.addCleanup(p.stop)

    def test_a_link_opens_in_a_new_tab_of_the_running_agents_browser(self):
        from taskuary import workerstate
        with mock.patch.object(workerstate, '_live', return_value=SimpleNamespace(sid='run1')), mock.patch.object(bv, 'state', return_value={'open': True}), \
             mock.patch.dict(bv._OPENING), mock.patch.object(bv, '_new_tab', return_value='C') as opened, \
             mock.patch.object(bv, 'watch_windows') as watch, mock.patch.object(bv.spawn, 'output') as driver:
            r = c.post(f'/api/tasks/{self.tid}/browser/open', json={'url': 'https://vendor.example/invoice/7'})
            self.assertEqual(bv._opening_tab('run1'), 'C')
        self.assertEqual((r.status_code, r.json()), (200, {'ok': True, 'url': 'https://vendor.example/invoice/7', 'sid': 'run1'}))
        opened.assert_called_once_with('run1', 'https://vendor.example/invoice/7')
        watch.assert_called_once_with('run1')
        driver.assert_not_called()

    def test_a_link_is_shown_while_the_driver_catches_up_even_if_the_watcher_started_late(self):
        stop = mock.Mock()
        stop.wait.side_effect = [False, True]
        seen = []
        def switch(sid, tab):
            seen.append((tab, bv.shown_tab(sid)))
            return True
        with mock.patch.dict(bv._OPENING, {'run1': ('B', time.monotonic() + 20)}), \
             mock.patch.object(bv, 'pages', return_value=[{'id': 'A'}, {'id': 'B'}]), \
             mock.patch.object(bv, 'active_tab', return_value='A'), mock.patch.object(bv, 'his_tab', return_value='') as held, \
             mock.patch.object(bv, '_downloaded'), mock.patch.object(bv, 'arrived'), mock.patch.object(bv, 'refused'):
            held.return_value = 'H'
            self.assertEqual(bv.shown_tab('run1'), 'H')
            held.return_value = ''
            bv._follow('run1', stop, 0, switch)
            self.assertEqual(seen, [('B', 'B')])
            self.assertNotIn('run1', bv._OPENING)

    def test_no_tab_for_a_non_web_link_or_during_a_sign_in(self):
        from taskuary import workerstate
        with mock.patch.object(workerstate, '_live', return_value=SimpleNamespace(sid='run1')), \
             mock.patch.object(bv, 'state', return_value={'open': True}), mock.patch.object(bv, '_new_tab') as opened:
            self.assertFalse(bv.open_link(self.s, self.tid, 'file:///private')['ok'])
            with mock.patch.object(bv, 'FILLING', {'run1'}):
                self.assertFalse(bv.open_link(self.s, self.tid, 'https://vendor.example')['ok'])
            opened.assert_not_called()

    def test_with_no_browser_up_it_launches_on_the_link(self):
        from taskuary import workerstate
        with mock.patch.object(workerstate, '_live', return_value=SimpleNamespace(sid='run1')), mock.patch.object(bv, 'state', return_value={'open': False}), \
             mock.patch.object(bv, 'ask_open', return_value={'url': 'https://vendor.example/', 'launched': True}) as ask:
            r = c.post(f'/api/tasks/{self.tid}/browser/open', json={'url': 'https://vendor.example/'})
        self.assertEqual(r.json()['url'], 'https://vendor.example/'); ask.assert_called_once_with('run1', 'https://vendor.example/')

    def test_the_apps_own_address_is_never_opened_there(self):
        with mock.patch.object(bv, 'open_link') as opened:
            r = c.post(f'/api/tasks/{self.tid}/browser/open', json={'url': 'http://testserver/#task=1'})
        self.assertEqual(r.status_code, 422); opened.assert_not_called()


def test_a_step_handed_to_him_reaches_his_card_whole():
    """hand_over cut the agent's step at 300 characters and its site at 200, saying nothing: a step that named the boxes he fills lost its end
    on his card. What the agent wrote is what he reads."""
    what = 'Fill in the vendor form: ' + '; '.join(f'box {i} takes the figure from row {i} of the quarter sheet' for i in range(1, 9))
    got = []
    with mock.patch.object(bv, 'handing', return_value=None), mock.patch('taskuary.browsergate.page_error', return_value=''), \
         mock.patch('taskuary.browsergate.card_first', return_value=''), mock.patch.object(bv, 'signin_url', return_value=('', '')), \
         mock.patch.object(bv, 'your_turn', side_effect=lambda st, tid, sid, w, **k: got.append(w)):
        bv.hand_over(MemoryStore(), 7, what, '', 'run1', watch=None)
    assert len(what) > 300 and got == [what]


def test_a_hand_over_an_error_page_stopped_is_answered_with_one_step_that_gets_past_it():
    """2026-12-28 on: a sign-in page answered HTTP 431, and the agent was told to "go on with what does not hang on it" - the hand-over was the whole
    job. And a login saved for another address was answered with two steps, the real one buried in the reason."""
    from taskuary import agenttools, browsergate, signin
    said = lambda got: agenttools.answered(json.dumps(got))
    with mock.patch.object(bv, 'handing', return_value=None), mock.patch.object(bv, '_other_page', return_value=''), \
            mock.patch.object(bv, 'signin_url', return_value=('', '')), mock.patch.object(browsergate, 'read_card', return_value=''):
        with mock.patch.object(browsergate, 'page_error', return_value='TASKUARY: https://clock.example/auth answered with an error (HTTP 431).'):
            out = said(bv.hand_over(None, 1, 'Sign in', sid='run1'))
        assert 'HTTP 431' in out and 'then hand_over again' in out and 'does not hang on it' not in out, out
        with mock.patch.object(browsergate, 'page_error', return_value=''), \
                mock.patch.object(signin, 'needs', return_value={'origin': 'clock.example', 'choose': ['login.clock.example']}):
            out = said(bv.hand_over(None, 1, 'Sign in', sid='run1', sign_in=True))
        got = json.loads(out); assert got['next'].startswith('hand_over again') and 'hand_over again' not in got['not_done'], out
