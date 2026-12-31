"""Desktop shell tests - the embedded server really boots and serves the UI + API."""
import builtins, threading, unittest, unittest.mock, urllib.request
from taskuary import config, desktop


def _get(url: str) -> str:
    """The owner token is mandatory now. A browser gets it from the page the server hands out
    (server._seed_token); a plain client sends the header, as the CLI and the hooks do."""
    req = urllib.request.Request(url, headers={'X-Taskuary-Token': config.load()['server'].get('token') or ''})
    return urllib.request.urlopen(req, timeout=10).read().decode()


class DesktopTests(unittest.TestCase):
    def test_free_port(self):
        a, b = desktop.free_port(), desktop.free_port()
        self.assertTrue(1024 < a < 65536 and 1024 < b < 65536)

    def test_embedded_server_serves_ui_and_api(self):
        # an explicit port: start_server now PREFERS the configured one (7787) and probes it,
        # and this suite forbids an unmocked socket - the port is not what these test
        server, url = desktop.start_server(port=desktop.free_port())
        try:
            self.assertTrue(server.started)
            html = _get(f'{url}/')
            self.assertIn('Taskuary', html)
            self.assertNotIn('localStorage.setItem("taskuary_token"', html)    # unkeyed, the page carries no token (R29)
            from taskuary import launchkey
            self.assertIn('localStorage.setItem("taskuary_token"', _get(launchkey.link(url)))   # ...a window we opened does
            api = _get(f'{url}/api/report-types')
            self.assertIn('mssql', api)
            conns = _get(f'{url}/api/connectors')
            self.assertIn('github', conns)
        finally:
            self.assertEqual(desktop.stop_server(server), 'clean')
            self.assertFalse(server.thread.is_alive())

    # Quitting used to flip should_exit and return; the daemon thread died with the process before the
    # lifespan's cleanup (sessions, CLI children, the drain) ran - an orphaned Claude/Codex was the result (PW-261).
    def test_stop_server_is_bounded_when_cleanup_hangs_and_says_so(self):
        release = threading.Event()
        class Hung: should_exit = False
        hung = Hung(); hung.thread = threading.Thread(target=release.wait, daemon=True); hung.thread.start()
        try:
            self.assertEqual(desktop.stop_server(hung, timeout=0.3), 'timeout')
            self.assertTrue(hung.thread.is_alive())                 # it gave up on a cleanup still running, and said so
            self.assertTrue(hung.should_exit)
        finally: release.set()

    def test_stop_server_reports_a_server_that_already_ended(self):
        class Gone: should_exit = True
        gone = Gone(); gone.thread = threading.Thread(target=lambda: None); gone.thread.start(); gone.thread.join()
        self.assertEqual(desktop.stop_server(gone), 'not_running')

    def test_the_browser_fallback_waits_until_the_server_is_told_to_exit(self):
        class Srv: should_exit = False
        srv = Srv()
        waiting = threading.Thread(target=desktop.wait_for_exit, args=(srv,), kwargs={'poll': 0.01}, daemon=True); waiting.start()
        waiting.join(0.2); self.assertTrue(waiting.is_alive())     # not told: it waits
        srv.should_exit = True
        waiting.join(10); self.assertFalse(waiting.is_alive())     # told: it ends



class StartingUpTests(unittest.TestCase):
    """The window used to open on whatever was there while the app was still booting - and for
    18 seconds on 2026-09-09 that was a connection error, because `from taskuary.server import
    app` alone is ~8s cold and the lifespan follows it. The owner should be told it is starting."""

    def test_serving_is_true_once_the_port_answers_at_all(self):
        # an explicit port: start_server now PREFERS the configured one (7787) and probes it,
        # and this suite forbids an unmocked socket - the port is not what these test
        server, url = desktop.start_server(port=desktop.free_port())
        try:
            # any HTTP reply means the server is up - even a 401. Only a dead socket is "not yet".
            self.assertTrue(desktop.serving(url, 10))
        finally:
            desktop.stop_server(server)

    def test_serving_gives_up_on_a_port_with_nothing_behind_it(self):
        dead = f'http://127.0.0.1:{desktop.free_port()}'
        clock = [0.]                                                # its own clock: each retry's sleep moves it, nothing else does
        class Clock:
            time = staticmethod(lambda: clock[0])
            sleep = staticmethod(lambda s: clock.__setitem__(0, clock[0] + s))
        with unittest.mock.patch.object(desktop, 'time', Clock):
            self.assertFalse(desktop.serving(dead, 0.6))
        self.assertEqual(clock[0], 0.75, 'the probe must respect its own deadline')     # three tries 0.25 s apart, none past 0.6

    def test_the_splash_says_what_is_happening(self):
        self.assertIn('starting up', desktop.SPLASH.lower())


class BrowserWaitsForThePortTests(unittest.TestCase):
    """`taskuary` (the CLI entry point, which is what a plain install runs) opened the browser on
    a fixed 1.2s timer while uvicorn was still importing the app - ~8s cold before the lifespan
    even starts. The owner got their BROWSER's "site can't be reached", which no splash of ours
    can replace: the only fix is not to open it until the port answers (2026-09-09)."""

    def test_the_browser_is_opened_only_after_the_probe_says_yes(self):
        from taskuary import cli
        order = []
        cli.open_when_ready('http://127.0.0.1:9',
                            open_it=lambda u: order.append(f'open {u}'),
                            wait=lambda u: order.append('probe') or True)
        self.assertEqual(order, ['probe', 'open http://127.0.0.1:9'])

    def test_the_opener_thread_imports_nothing_at_all(self):
        """The whole point of passing `serving` in. uvicorn imports taskuary.server on the main
        thread while this thread runs, and the first cut imported urllib here: the two took each
        other's import lock and the port never opened - the app hung, silently (2026-09-09)."""
        from taskuary import cli
        real, worker, imported, opened = builtins.__import__, {}, [], []
        def guarded(name, *a, **kw):
            if threading.get_ident() == worker.get('id'): imported.append(name)
            return real(name, *a, **kw)
        dead = f'http://127.0.0.1:{desktop.free_port()}'
        def body():
            worker['id'] = threading.get_ident()
            cli.open_when_ready(dead, lambda u: desktop.serving(u, 0.3), open_it=opened.append)
        builtins.__import__ = guarded
        try:
            t = threading.Thread(target=body); t.start(); t.join(10)
        finally: builtins.__import__ = real
        self.assertFalse(t.is_alive())
        self.assertEqual(opened, [dead])
        self.assertEqual(imported, [], 'an import on the opener thread is the deadlock')

    def test_a_server_that_never_answers_still_gets_the_browser_opened(self):
        """Degrade to the old behaviour rather than to nothing: the owner should see their
        browser's error, not a window that never appears."""
        from taskuary import cli
        opened = []
        cli.open_when_ready('http://127.0.0.1:9', open_it=opened.append, wait=lambda u: False)
        self.assertEqual(opened, ['http://127.0.0.1:9'])


if __name__ == '__main__':
    unittest.main()


def test_a_right_click_on_a_typo_reaches_the_web_views_own_menu_again():
    """TQ-1251: "catching the typos, but not allowing me to edit them". pywebview keeps the menu with the suggestions off outside
    debug; on Windows the ready handler now turns it on after pywebview's own settings, on a Mac WebKit's menu is no longer emptied."""
    import types
    from unittest import mock
    settings = types.SimpleNamespace(AreDefaultContextMenusEnabled=False)
    class EdgeChrome:
        def on_webview_ready(self, sender, args): settings.AreDefaultContextMenusEnabled = False      # what pywebview does
    ec = types.SimpleNamespace(EdgeChrome=EdgeChrome)
    with mock.patch.object(desktop.sys, 'platform', 'win32'), mock.patch.dict('sys.modules', {'webview.platforms.edgechromium': ec,
                                                                                             'webview.platforms': types.SimpleNamespace(edgechromium=ec)}):
        assert desktop.allow_text_menus() == 'windows' and desktop.allow_text_menus() == 'windows'
    EdgeChrome().on_webview_ready(types.SimpleNamespace(CoreWebView2=types.SimpleNamespace(Settings=settings)), None)
    assert settings.AreDefaultContextMenusEnabled is True
    class Host:
        def willOpenMenu_withEvent_(self, menu, event): menu.removeAllItems()
    cocoa = types.SimpleNamespace(BrowserView=types.SimpleNamespace(WebKitHost=Host))
    with mock.patch.object(desktop.sys, 'platform', 'darwin'), mock.patch.dict('sys.modules', {'webview.platforms.cocoa': cocoa,
                                                                                              'webview.platforms': types.SimpleNamespace(cocoa=cocoa)}):
        assert desktop.allow_text_menus() == 'mac'
    menu = mock.Mock(); Host().willOpenMenu_withEvent_(menu, None); menu.removeAllItems.assert_not_called()
    with mock.patch.object(desktop.sys, 'platform', 'linux'): assert desktop.allow_text_menus() == ''


def test_his_own_lines_in_a_chat_can_be_selected_and_copied_in_the_window():
    """"we can't copy text in the agent from prompts input" (2026-12-02): the window was made with pywebview's default text_select=False,
    whose page script puts `body {user-select: none}` on the app - his lines in a chat could not be selected at all. The window main() opens
    is made with selection on, as a browser tab has it."""
    import pytest
    from unittest import mock
    webview = pytest.importorskip('webview')
    made = {}
    def create_window(title, **kw): made.update(kw); raise SystemExit      # stop main() at the window: nothing boots, nothing opens
    with mock.patch.object(webview, 'create_window', create_window), mock.patch.object(desktop, 'splash'), \
         mock.patch.object(desktop, 'already_serving', return_value=None), mock.patch.object(desktop, 'held_elsewhere', return_value=None), \
         mock.patch.object(desktop, 'allow_downloads'), mock.patch('taskuary.logs.setup'), mock.patch('threading.Thread'), \
         mock.patch.object(desktop.sys, 'argv', ['taskuary']), pytest.raises(SystemExit):
        desktop.main()
    assert made.get('text_select') is True


def test_the_windows_own_page_hears_the_microphone_without_webview2s_pop_up():
    """"press the mic ... no words show up" (2026-11-09): pywebview left the ask to WebView2's pop-up, back at every private launch. The
    app's own page on this computer gets the microphone; another page, or another permission, still gets the pop-up."""
    import types
    from unittest import mock
    assert desktop.mic_allowed('Microphone', 'http://127.0.0.1:50066/') and desktop.mic_allowed('CoreWebView2PermissionKind.Microphone', 'http://localhost:8000/x')
    assert not desktop.mic_allowed('Camera', 'http://127.0.0.1:1/') and not desktop.mic_allowed('Microphone', 'https://vendor.example/')
    # ...and the clipboard: a right-click in a terminal pane pastes it, with no pop-up asking at every launch
    assert desktop.mic_allowed('CoreWebView2PermissionKind.ClipboardRead', 'http://127.0.0.1:50066/') and not desktop.mic_allowed('ClipboardRead', 'https://vendor.example/')
    class EdgeChrome:
        def on_webview_ready(self, sender, args): pass
    ec = types.SimpleNamespace(EdgeChrome=EdgeChrome)
    core = types.SimpleNamespace(CoreWebView2PermissionState=types.SimpleNamespace(Allow='allow'))
    with mock.patch.object(desktop.sys, 'platform', 'win32'), mock.patch.dict('sys.modules', {'webview.platforms.edgechromium': ec,
            'webview.platforms': types.SimpleNamespace(edgechromium=ec), 'Microsoft.Web.WebView2.Core': core}):
        assert desktop.allow_microphone() and desktop.allow_microphone()
        handlers = []
        class Ev:
            def __iadd__(self, f): handlers.append(f); return self
        EdgeChrome().on_webview_ready(types.SimpleNamespace(CoreWebView2=types.SimpleNamespace(PermissionRequested=Ev())), None)
    assert len(handlers) == 1, 'wrapped once, however often it is called'
    ours, theirs = (types.SimpleNamespace(PermissionKind='Microphone', Uri=u, State='default') for u in ('http://127.0.0.1:9/', 'https://vendor.example/'))
    handlers[0](None, ours); handlers[0](None, theirs)
    assert (ours.State, theirs.State) == ('allow', 'default')
    with mock.patch.object(desktop.sys, 'platform', 'linux'): assert desktop.allow_microphone() is False


def test_the_window_file_has_no_relative_import_since_the_exe_runs_it_as_main():
    """The exe is built from desktop.py and runs it as __main__: a `from . import` there raised "attempted relative import with no
    known parent package" the moment he pressed Download on a PDF (2026-11-25)."""
    import ast, pathlib
    tree = ast.parse(pathlib.Path(__file__).parents[1].joinpath('taskuary', 'desktop.py').read_text(encoding='utf-8'))
    assert [n.lineno for n in ast.walk(tree) if isinstance(n, ast.ImportFrom) and n.level] == []


def test_an_agents_launcher_run_by_the_app_runs_its_command_and_never_starts_the_app(capsys):
    """Another user's packaged app went silent a second after each agent-browser command (2026-11-25): the launchers on an agent's PATH run
    `<interpreter> -m taskuary.gate ...` and `-m taskuary.cli ...`, and in the packaged app the interpreter is Taskuary.exe, whose script is
    desktop.py - each command started the app (its log, its start-up) and found the running one and asked it to bring its window forward.
    Run as the exe runs it, the command runs and nothing of the app starts: no log set up, no probe of the running one, no /api/window."""
    import http.client, pathlib, runpy, sys
    from unittest import mock
    script = str(pathlib.Path(desktop.__file__).resolve())
    class Started(Exception): pass
    # ...counted on THIS thread alone: the patch is process-wide, and a thread an earlier test left running in the same worker opened
    # connections of its own while it stood (CI, 2026-11-29: (2, 4) where the launcher had asked nothing)
    import threading
    me, mine = threading.get_ident(), []
    def probe(*a, **k):
        if threading.get_ident() == me: mine.append(a); raise Started('the running app was asked')
        raise ConnectionRefusedError('no network in this test')

    def run(*argv):
        mine.clear()
        with mock.patch.object(sys, 'argv', [script, *argv]), mock.patch('taskuary.logs.setup', side_effect=Started('the app started')),                 mock.patch.object(http.client, 'HTTPConnection', side_effect=probe) as asked:
            try: runpy.run_path(script, run_name='__main__')
            except SystemExit as e: return e.code, len(mine)
        return None, len(mine)
    assert run('-m', 'taskuary.cli', '--version') == (0, 0)
    assert capsys.readouterr().out.startswith('taskuary ')
    assert run('-m', 'http.server') == (2, 0)            # ...and nothing but the launchers' own modules


def test_an_agents_launcher_draws_no_splash_over_his_screen():
    """The owner, 2026-11-27: an agent made a GIF by a script that took screenshots, and "the whole page flickered" - his recording shows the
    packaged app's "Starting up" splash flashing over the chat at each command. Every launcher on an agent's PATH runs Taskuary.exe, whose
    bootloader draws that splash before any of our code runs. A task's session tells the bootloader not to (PyInstaller 6:
    PYINSTALLER_SUPPRESS_SPLASH_SCREEN=1), so every launcher and anything else it starts inherits it; the double-clicked app keeps its splash."""
    import os
    from taskuary import terminal
    env = terminal.session_env('assistant', 7, sid='s1')
    assert env['PYINSTALLER_SUPPRESS_SPLASH_SCREEN'] == '1'
    assert os.environ.get('PYINSTALLER_SUPPRESS_SPLASH_SCREEN') is None, "the app's own environment - its own start - is left as it was"
    assert env['PATH'].split(os.pathsep)[0] and terminal.session_env('assistant', 7, sid='s1', stranger=True)['PYINSTALLER_SUPPRESS_SPLASH_SCREEN'] == '1'


def test_a_page_dropping_its_connection_logs_nothing_and_every_other_loop_error_still_shows():
    """The owner's live log (2026-12-01): Python 3.10's Windows proactor loop printed "Exception in callback
    _ProactorBasePipeTransport._call_connection_lost(None) ... ConnectionResetError: [WinError 10054]" each time a page closed a socket.
    Exactly that one is let go (server.quiet_resets); a reset anywhere else, and any other error, reaches the handler the loop had."""
    import asyncio
    from taskuary import server
    loop, seen = asyncio.new_event_loop(), []
    try:
        loop.set_exception_handler(lambda lp, ctx: seen.append(ctx))
        server.quiet_resets(loop)
        class Handle:
            def __init__(self, what): self.what = what
            def __repr__(self): return f'<Handle {self.what}>'
        drop = {'message': 'Exception in callback _ProactorBasePipeTransport._call_connection_lost(None)',
                'exception': ConnectionResetError(10054, 'An existing connection was forcibly closed by the remote host'),
                'handle': Handle('_ProactorBasePipeTransport._call_connection_lost(None)')}
        loop.call_exception_handler(drop)
        assert seen == []
        other = [{**drop, 'exception': ValueError('a real bug')},
                 {'message': 'Exception in callback poll()', 'exception': ConnectionResetError('reset'), 'handle': Handle('poll()')},
                 {'message': 'Task exception was never retrieved', 'exception': RuntimeError('lost')}]
        for ctx in other: loop.call_exception_handler(ctx)
        assert seen == other
    finally: loop.close()


def test_return_from_cli_login_restores_a_minimized_window_but_preserves_maximized():
    events = []
    class Window:
        def show(self): events.append('show')
        def restore(self): events.append('restore')
        def __setattr__(self, name, value): events.append((name, value))
    desktop.bring_forward(Window(), True)
    assert events == ['show', 'restore', ('on_top', True), ('on_top', False)]
    events.clear()
    desktop.bring_forward(Window(), False)
    assert events == ['show', ('on_top', True), ('on_top', False)]
    events.clear()
    class AlreadyVisible(Window):
        def show(self): raise RuntimeError('already visible')
    desktop.bring_forward(AlreadyVisible(), True)
    assert events == ['restore', ('on_top', True), ('on_top', False)]


def test_bringing_the_window_forward_never_touches_it_from_another_thread(monkeypatch):
    """A new machine, 2026-12-30: Codex signed in, its thread set a property of the window, and window, page, server and log all stood still for good."""
    import sys, types
    posted, touched = [], []
    class Form:
        def BeginInvoke(self, f): posted.append(f)
    class Window:
        native = Form()
        def show(self): pass
        def restore(self): pass
        def __setattr__(self, name, value): touched.append((name, value))
    monkeypatch.setattr(desktop.sys, 'platform', 'win32')
    monkeypatch.setitem(sys.modules, 'System', types.SimpleNamespace(Action=lambda f: f))
    desktop.bring_forward(Window(), False)
    assert touched == [] and len(posted) == 1
    posted[0]()
    assert touched == [('on_top', True), ('on_top', False)]
