"""Setting a coding CLI up in a pane Taskuary hosts: what it may start, who may press it, and
what the session is allowed to keep.

Nothing here starts a real CLI. `Term` is faked in every test that reaches one - a suite that
spawns claude is a suite that runs an onboarding on whoever's machine it runs on.
"""
import threading
import pytest
import unittest
from types import SimpleNamespace
from unittest import mock

from fastapi.testclient import TestClient

from taskuary import aisetup, clisetup, guard, server

c = TestClient(server.app)


class TableTests(unittest.TestCase):
    """This runs a program on the owner's machine. An open field would be 'run anything here'."""

    def test_the_menu_is_closed(self):
        for bad in ('rm -rf /', 'some-cli-nobody-vetted', '', 'aider'):
            with self.assertRaises(ValueError): clisetup.argv(bad)

    def test_every_name_is_the_recipe_not_the_binary(self):
        """`cursor-agent` is the binary; `cursor` is the recipe, and what the UI holds."""
        from taskuary import cliinstall
        self.assertIn('cursor', clisetup.SETUP)
        self.assertNotIn('cursor-agent', clisetup.SETUP)
        for name in clisetup.SETUP: self.assertIn(name, cliinstall.RECIPES, name)

    def test_it_starts_the_cli_and_nothing_else(self):
        """The CLI's own onboarding asks for the settings and the sign-in. Adding to that command
        line - or typing into the box - is us guessing at a conversation it has properly."""
        for name in clisetup.SETUP:
            with mock.patch('taskuary.cliinstall.find', return_value='/x/thing'), mock.patch('taskuary.cliinstall.broken', return_value=''):
                self.assertEqual(clisetup.argv(name), ['/x/thing'], name)

    def test_a_set_up_ends_the_way_a_setup_task_ends(self):
        """No report, no proposals, no reply draft - wrapup.wrap routes Kind='setup' to this."""
        self.assertEqual(clisetup.KIND, aisetup.KIND)
        self.assertIs(clisetup.finish, aisetup.finish)


class ArgvTests(unittest.TestCase):
    """The seam: a CLI installed a minute ago has no profile, and this server's PATH predates it."""

    def test_the_binary_is_found_never_assumed(self):
        with mock.patch('taskuary.cliinstall.find', return_value=r'C:\x\codex.exe'), mock.patch('taskuary.cliinstall.broken', return_value=''):
            self.assertEqual(clisetup.argv('codex'), [r'C:\x\codex.exe'])

    def test_a_cli_that_does_not_start_is_refused_with_its_reason_and_the_repair(self):
        """npm left codex's launcher without its platform binary: opening it drew a stack trace in
        the pane and filed one more set-up task per press (TQ-0726)."""
        why = 'Error: Missing optional dependency @openai/codex-win32-x64'
        with mock.patch('taskuary.cliinstall.find', return_value=r'C:\npm\codex.cmd'), \
                mock.patch('taskuary.cliinstall.local', return_value=''), \
                mock.patch('taskuary.cliinstall.broken', return_value=why):
            with self.assertRaises(ValueError) as e: clisetup.argv('codex')
        self.assertIn(why, str(e.exception)); self.assertIn('Update', str(e.exception))

    def test_a_cli_that_is_not_here_yet_says_so_instead_of_starting_nothing(self):
        with mock.patch('taskuary.cliinstall.find', return_value=''):
            with self.assertRaises(ValueError) as e: clisetup.argv('claude')
        self.assertIn('install', str(e.exception).lower())


class FakeTerm:
    """A pane that never spawns anything. Records anything it was asked to type."""

    def __init__(self, argv, cwd, label, task_id=None, agent=None, rows=32, cols=110, store=None, env=None):
        self.argv, self.cwd, self.label, self.task_id, self.agent, self.env = argv, cwd, label, task_id, agent, env
        self.sid, self.alive, self.keep_transcript, self.seeded = 'fake123', True, True, None

    def seed(self, text): self.seeded = text
    def tap(self, fn): pass
    def info(self, tail=0, details=True): return {'sid': self.sid, 'alive': True, 'label': self.label}


class EndpointTests(unittest.TestCase):
    def setUp(self):
        from taskuary import terminal as term
        self.term = mock.patch('taskuary.terminal.Term', FakeTerm); self.term.start()
        self.find = mock.patch('taskuary.cliinstall.find', return_value='/x/claude'); self.find.start()
        self.ok = mock.patch('taskuary.cliinstall.broken', return_value=''); self.ok.start()
        self.addCleanup(self.term.stop); self.addCleanup(self.find.stop); self.addCleanup(self.ok.stop)
        self.addCleanup(lambda: term.SESSIONS.pop('fake123', None))

    def test_it_opens_a_pane_on_its_card_and_no_task(self):
        """The owner, 2026-12-07: "this is useless task anyway - remove this that setup becomes task"."""
        before = len(server.store.list_tasks(active_only=False))
        r = c.post('/api/cli/setup', json={'name': 'claude'})
        self.assertEqual(r.status_code, 200, r.text)
        self.assertIsNone(r.json()['taskId'])
        self.assertEqual(len(server.store.list_tasks(active_only=False)), before)

    def test_the_pane_keeps_no_transcript_and_nothing_is_typed_for_the_owner(self):
        from taskuary import terminal as term
        c.post('/api/cli/setup', json={'name': 'claude'})
        t = term.SESSIONS['fake123']
        self.assertFalse(t.keep_transcript)                   # an account and a token go in here
        self.assertIsNone(t.seeded)                           # the CLI runs its own onboarding
        self.assertIsNone(t.agent)                            # off the blackboard, off the roster
        self.assertEqual(t.argv, ['/x/claude'])

    def test_his_sign_in_waits_for_the_wall_going_on_his_folders_then_opens(self):
        """A fresh install, 2026-12-21: Sign in to Claude, pressed while the wall still went on his folders, was refused "claude could not be
        opened in a live pane - the wall is still going on your folders (0 of 24 done)". It waits for the wall, then opens."""
        import threading
        from taskuary import sandbox
        out = []
        sandbox.BUILD.update(left=24, of=24)
        try:
            go = threading.Thread(target=lambda: out.append(c.post('/api/cli/setup', json={'name': 'claude', 'login': True})), daemon=True); go.start()
            go.join(1.0); self.assertFalse(out, 'it waits while the wall goes on')
            sandbox.BUILD.update(left=0); go.join(10)
        finally: sandbox.BUILD.update(left=0, of=0)
        self.assertEqual(out[0].status_code, 200, out[0].text); self.assertEqual(out[0].json()['sid'], 'fake123')

    def test_a_second_press_reattaches_instead_of_starting_a_second_one(self):
        from taskuary import terminal as term
        first = c.post('/api/cli/setup', json={'name': 'claude'}).json()
        again = c.post('/api/cli/setup', json={'name': 'claude'}).json()
        self.assertTrue(again['existing']); self.assertEqual(again['sid'], first['sid'])
        term.SESSIONS['fake123'].alive = False                # ...and once it ended, a press opens a new pane
        self.assertFalse(c.post('/api/cli/setup', json={'name': 'claude'}).json()['existing'])

    def test_an_unknown_cli_is_refused(self):
        self.assertEqual(c.post('/api/cli/setup', json={'name': 'rm -rf /'}).status_code, 422)

    def test_a_cli_that_is_not_installed_is_refused(self):
        with mock.patch('taskuary.cliinstall.find', return_value=''):
            self.assertEqual(c.post('/api/cli/setup', json={'name': 'claude'}).status_code, 422)


class GuardTests(unittest.TestCase):
    def test_an_agent_may_not_start_one(self):
        """An agent reads untrusted mail. Running a CLI's setup on this machine is the owner's."""
        self.assertTrue(guard.denied('POST', '/api/cli/setup'), 'POST /api/cli/setup must be on guard.DENIED')

    def test_the_page_is_told_which_clis_can_be_set_up(self):
        """A button is never drawn over a road that does not exist - `installable`'s own rule."""
        rows = c.get('/api/cli/detect').json()['data']
        self.assertTrue(rows)
        for row in rows:
            self.assertIn('setup', row)
            if row['setup']: self.assertIn(row['setup'], clisetup.SETUP)


class SignedOutMessageTests(unittest.TestCase):
    """The sentence a failing run shows. It used to send the owner to a terminal."""

    def test_a_profile_is_mapped_to_its_cli_not_read_as_one(self):
        """Every install ships a profile called `coding agent`; _LOGIN_HOW.get('coding') always missed."""
        from taskuary import agents, sandbox
        with mock.patch.object(sandbox, 'on', return_value=False):
            self.assertIn('/login', agents.signed_out_msg('coding', 'x', r'C:\n\claude.cmd'))
            self.assertIn('codex login', agents.signed_out_msg('coding', 'x', '/usr/bin/codex'))

    def test_behind_the_wall_only_the_pane_signs_the_agents_in(self):
        """A terminal's `claude` /login lands in HIS ~/.claude; the walled agents read their own home - he signed in there again and again and
        every agent stayed signed out. Behind the wall the sentence names only the pane, which signs in where the agents read."""
        from taskuary import agents, sandbox
        with mock.patch.object(sandbox, 'on', return_value=True):
            for cmd in ('/usr/bin/claude', '/usr/bin/codex', '/usr/bin/grok'):
                m = agents.signed_out_msg('coding', 'OAuth session expired', cmd)
                self.assertIn('Set it up', m); self.assertNotIn('terminal', m)
        with mock.patch.object(sandbox, 'on', return_value=False):
            self.assertIn('/login', agents.signed_out_msg('coding', 'x', '/usr/bin/claude'))     # no wall: his own sign-in is theirs

    def test_every_setup_cli_has_a_terminal_sentence_too(self):
        """The pane is the road; a terminal is still a road, and the only one when the app is not
        the thing in front of you."""
        from taskuary import agents
        for name in clisetup.SETUP: self.assertIn(name, agents._LOGIN_HOW, name)

    def test_an_unknown_cli_still_gets_a_usable_sentence(self):
        from taskuary import agents
        self.assertIn('aider', agents.signed_out_msg('aider', 'x', '/usr/bin/aider'))


class SigninFlowTests(unittest.TestCase):
    """THE SIGN-IN ON ITS CARD (the owner, 2026-12-06: "It should open it and if it needs code then the UI should show that"): a real pty
    running a stand-in login that breaks its link over rows and then waits for a code - the server reads the whole link off the raw output,
    opens it in his browser once, types his code into the prompt, and the session ends signed in."""

    def start(self, *args):
        import os, sys
        from taskuary import terminal as term
        fake = os.path.join(os.path.dirname(__file__), 'fake_login_cli.py')
        with mock.patch.object(clisetup, 'command', return_value=[sys.executable, fake, *args]), \
                mock.patch.object(clisetup, 'agent_env', return_value={}), mock.patch('taskuary.acpadapter.start', return_value=False):
            sid = c.post('/api/cli/setup', json={'name': 'claude', 'login': True}).json()['sid']
        self.addCleanup(term.close, sid)
        return sid

    def state(self, sid, until, secs=15):
        import time
        end = time.time() + secs
        while time.time() < end:
            st = c.get(f'/api/cli/setup/{sid}/signin').json()
            if until(st): return st
            time.sleep(0.2)
        self.fail(f'never got there: {st}')

    def test_login_exit_brings_back_the_desktop_without_any_websocket(self):
        from taskuary import workerstate
        shown = threading.Event()
        with mock.patch.object(workerstate, 'SHOW', [shown.set]), mock.patch('webbrowser.open', return_value=True):
            sid = self.start()
            self.state(sid, lambda s: s['asks'] and s['url'])
            self.assertFalse(shown.is_set())
            self.assertEqual(c.post(f'/api/cli/setup/{sid}/code', json={'code':'test-only'}).status_code, 200)
            self.assertTrue(shown.wait(12))
            # ...the window comes forward as the sign-in is done, a moment before its program has gone
            from tests.waiting import until
            self.assertTrue(until(lambda: not c.get(f'/api/cli/setup/{sid}/progress').json()['alive']))

    def test_failed_browser_launch_can_be_retried_without_a_second_login(self):
        from taskuary import workerstate
        from tests.waiting import until
        shown = mock.Mock()
        with mock.patch.object(workerstate, 'SHOW', [shown]), mock.patch('webbrowser.open', side_effect=[False, True]) as launch:
            sid = self.start('--device')
            path = f'/api/cli/setup/{sid}'
            def progress(): return c.get(path + '/progress').json()
            assert until(lambda: progress()['failed'])
            assert progress() == dict(alive=True, ready=False, link=True, failed=True)
            assert c.post(path + '/reopen').status_code == 200
            assert until(lambda: launch.call_count == 2 and not progress()['failed'])
            assert c.delete(f'/api/terminals/{sid}').status_code == 200
            assert c.get(path + '/progress').status_code == 404
            shown.assert_not_called()
            assert guard.denied('POST', path + '/reopen')

    def test_the_link_is_read_whole_opened_once_and_the_code_goes_into_the_prompt(self):
        import fake_login_cli as fake
        with mock.patch('webbrowser.open') as opened:
            sid = self.start()
            st = self.state(sid, lambda s: s['asks'] and s['url'])
            self.assertEqual(st['url'], fake.URL)                 # whole, though the CLI broke it over 30-column rows
            self.assertTrue(st['opened']); self.assertEqual(st['code'], '')
            opened.assert_called_once_with(fake.URL)              # once, and never the docs link above it
            r = c.post(f'/api/cli/setup/{sid}/code', json={'code': 'abc123#def456'})
            self.assertEqual(r.status_code, 200, r.text)
            st = self.state(sid, lambda s: not s['alive'])
        self.assertIn('Login successful (13 characters)', st['last'])
        self.assertEqual(opened.call_count, 1)

    def test_a_relay_without_a_url_still_checks_the_login(self):
        from types import SimpleNamespace
        session = clisetup.Signin(SimpleNamespace(setup='codex'))
        def probe():
            session.ready = True
        with mock.patch.object(session, '_current', return_value=True), \
             mock.patch.object(session, 'alive', return_value=True), \
             mock.patch('taskuary.spawn.closing', return_value=False), \
             mock.patch('taskuary.workerstate.SHOW', [None]), \
             mock.patch('taskuary.clisetup.time', monotonic=mock.Mock(side_effect=[0, 11, 901])), \
             mock.patch('taskuary.clisetup.threading.Thread') as thread:
            thread.return_value.start.side_effect = probe
            session._watch()
        thread.assert_called_once_with(target=session._probe, daemon=True)
        self.assertTrue(session.ready)

    def test_a_refused_code_sets_a_flag_after_sign_in_ends(self):
        with mock.patch('webbrowser.open'):
            sid = self.start('--refuse')
            self.state(sid, lambda s: s['asks'] and s['url'])
            self.assertIs(clisetup.refused('claude'), False, 'nothing refused while it still asks')
            c.post(f'/api/cli/setup/{sid}/code', json={'code': 'wrong-code#abc'})
            self.state(sid, lambda s: not s['alive'])
        self.assertIs(clisetup.refused('claude'), True)

    def test_sign_in_result_returns_only_a_flag_and_recognizes_completion(self):
        for output, refused in (("The short code abc123 was rejected.", True),
                                ("Login successful. You can close this window now.", False), ('', False)):
            pane = SimpleNamespace(setup='claude', tail_chars=lambda n: 'Paste code here if prompted >\r\n' + output,
                                   signin=SimpleNamespace(ready=False, alive=lambda: False))
            with mock.patch.dict('taskuary.terminal.SESSIONS', {'x': pane}, clear=True):
                self.assertIs(clisetup.refused('claude'), refused)

    def test_a_code_it_shows_him_is_read_off_its_output_and_no_code_box_is_offered(self):
        with mock.patch('webbrowser.open') as opened:
            sid = self.start('--device')
            st = self.state(sid, lambda s: s['code'] and s['url'])
        self.assertEqual((st['code'], st['url'], st['asks']), ('WDJB-MJHT', 'https://vendor.example/login/device', False))
        opened.assert_called_once_with('https://vendor.example/login/device')

    def test_the_link_is_whole_at_any_width_and_a_link_still_arriving_is_not_one(self):
        import fake_login_cli as fake
        rows = [fake.URL[i:i + 15] for i in range(0, len(fake.URL), 15)]
        self.assertEqual(clisetup.links('\r\n'.join(['Sign in:', *rows, '', 'Paste code >'])), [fake.URL])
        self.assertEqual(clisetup.links(f'\x1b]8;;{fake.URL}\x1b\\Sign in\x1b]8;;\x1b\\\r\n'), [fake.URL])    # a hyperlink's own target
        self.assertEqual(clisetup.links('Sign in: ' + fake.URL[:50]), [])
        full = [fake.URL[i:i + 15] for i in range(0, 150, 15)]          # every row full: more of it may be on its way
        self.assertEqual(clisetup.links('\r\n'.join(full) + '\r\n'), [])
        self.assertEqual(clisetup.links('\r\n'.join(full) + '\r\n\r\nPaste code >'), [fake.URL[:150]])

    def test_an_agent_may_not_type_a_code_and_a_pane_that_is_no_set_up_has_no_sign_in(self):
        self.assertTrue(guard.denied('POST', '/api/cli/setup/abc/code'))
        self.assertEqual(c.get('/api/cli/setup/nope/signin').status_code, 404)


def test_its_box_is_offered_whenever_it_asks_for_a_code_and_a_links_characters_are_never_a_code():
    """The owner's live app, 2026-12-07: Claude's sign-in printed its link and "Paste code here if prompted", and no box came - he pasted into
    the terminal, where nothing happened. A link's own characters read as a code it showed him (a piece shaped like WDJB-MJHT inside it), and a
    link not yet read held the box back. The box stands whenever it asks; a code is never read out of a link."""
    from types import SimpleNamespace
    from taskuary import clisetup
    out = ("Browser didn't open? Use the url below to sign in\r\n"
           "https://auth.vendor.example/oauth/authorize?code=true&state=ab-QWER-TYUI9&x=1\r\n\r\nPaste code here if prompted > ")
    t = SimpleNamespace(sid='s1', cols=200, rows=12, alive=True, tail_chars=lambda n: out, pty=SimpleNamespace(alive=lambda: True))
    st = clisetup.Signin(t).state()
    assert (st['code'], st['asks']) == ('', True)


def test_early_output_before_tap_and_duplicate_presses(monkeypatch):
    from taskuary import terminal, acpadapter
    from tests.waiting import until
    from concurrent.futures import ThreadPoolExecutor
    class Fast(FakeTerm):
        writes = 1
        def tail_chars(self, n): return 'https://vendor.example/oauth/login?state=fixture\r\n'
    launch = mock.Mock(return_value=True)
    monkeypatch.setattr(clisetup, 'command', lambda *a: ['fake'])
    monkeypatch.setattr(clisetup, 'agent_env', lambda: {})
    monkeypatch.setattr(acpadapter, 'start', lambda name: False)
    monkeypatch.setattr(terminal, 'Term', Fast)
    monkeypatch.setattr(terminal, 'SESSIONS', {})
    monkeypatch.setattr(clisetup.webbrowser, 'open', launch)
    with ThreadPoolExecutor(4) as pool:
        results = list(pool.map(lambda _: clisetup.start(mock.Mock(), 'codex', login=True), range(4)))
    assert sum(not r['existing'] for r in results) == 1
    assert until(lambda: launch.called)
    launch.assert_called_once_with('https://vendor.example/oauth/login?state=fixture')
    terminal.SESSIONS.clear()


def test_status_probe_only_accepts_a_positive_cli_answer_for_the_current_session(monkeypatch):
    from taskuary import terminal
    t = FakeTerm([], '', 'test')
    t.setup = 'claude'
    signin = clisetup.Signin(t)
    monkeypatch.setattr(terminal, 'SESSIONS', {t.sid: t})
    for answer in (False, None, True):
        monkeypatch.setattr(clisetup, 'signed_in', lambda name: answer)
        signin._probe()
        assert signin.progress()['ready'] is (answer is True)
    terminal.SESSIONS.clear()
    signin.ready = False
    signin._probe()
    assert not signin.ready


def test_one_signed_in_before_its_sign_in_is_not_read_as_done_until_it_has_been_signed_out(monkeypatch):
    """Change account, or a sign-out that failed: the old sign-in's status ended the new one, and the old account stayed."""
    from taskuary import terminal
    t = FakeTerm([], '', 'test')
    t.setup = 'codex'
    signin = clisetup.Signin(t)
    monkeypatch.setattr(terminal, 'SESSIONS', {t.sid: t})
    for answer, ready in ((True, False), (True, False), (False, False), (True, True)):
        monkeypatch.setattr(clisetup, 'signed_in', lambda name: answer)
        signin._probe()
        assert signin.ready is ready
    terminal.SESSIONS.clear()


def test_a_sign_out_he_is_refused_is_run_as_the_agents_user(monkeypatch):
    "A sign-in made on the card of a CLI that shares his terminal's is the agents' user's file on Windows."
    from taskuary import spawn
    ran = []
    monkeypatch.setattr(clisetup, 'own_sign_in', lambda n: False)
    monkeypatch.setattr(clisetup, 'argv', lambda n: [n])
    monkeypatch.setattr(clisetup, 'agent_env', dict)
    monkeypatch.setattr(spawn, 'output', lambda a, t, **k: ran.append(('him', *a)) or (1, 'denied'))
    monkeypatch.setattr(spawn, 'agent', lambda a, **k: ran.append(('agents', *a)) or mock.Mock(wait=lambda t: 0))
    assert clisetup.sign_out('devin') and ran == [('him', 'devin', 'auth', 'logout'), ('agents', 'devin', 'auth', 'logout')]
    assert not clisetup.sign_out('gemini') and clisetup.signs_out('gemini') == '' and len(ran) == 2
    monkeypatch.setattr(clisetup, 'own_sign_in', lambda n: True)
    assert clisetup.signs_out('claude') == 'agents'


def test_wrapped_sign_in_url_matrix():
    import fake_login_cli as fake
    for width in (10, 15, 20, 24, 32, 48, 72, 80, 100, 120, 160, 400):
        for newline in ('\r\n', '\n'):
            for link in (fake.URL, fake.URL + '&extra=' + 'x' * 420):
                parts = [link[i:i+width] for i in range(0, len(link), width)]
                assert clisetup.links(newline.join([*parts, '', 'Paste code >'])) == [link]


def test_loopback_browser_callback_without_a_terminal_socket(monkeypatch, allow_test_port):
    from http.client import HTTPConnection
    from pathlib import Path
    import sys
    from taskuary import acpadapter, terminal, workerstate
    from tests.waiting import until
    shown = threading.Event()
    monkeypatch.setattr(workerstate, 'SHOW', [shown.set])
    monkeypatch.setattr(clisetup, 'command', lambda *_: [sys.executable, str(Path(__file__).with_name('fake_login_cli.py')), '--callback'])
    monkeypatch.setattr(clisetup, 'agent_env', lambda: {})
    monkeypatch.setattr(clisetup, 'signed_in', lambda name: False)
    monkeypatch.setattr(acpadapter, 'start', lambda name: False)
    opened = mock.Mock(return_value=True)
    monkeypatch.setattr(clisetup.webbrowser, 'open', opened)
    sid = c.post('/api/cli/setup', json={'name':'codex', 'login':True}).json()['sid']
    try:
        assert until(lambda: opened.call_args)
        url = opened.call_args.args[0]
        assert url.startswith('https://vendor.example/oauth/authorize?port=')
        conn = HTTPConnection('127.0.0.1', allow_test_port(int(url.split('=')[-1])), timeout=5)
        try:
            conn.request('GET', '/callback')
            assert conn.getresponse().status == 204
        finally:
            conn.close()
        assert shown.wait(10)
        assert c.get(f'/api/cli/setup/{sid}/progress').json()['alive'] is False
        opened.assert_called_once()
    finally:
        terminal.close(sid)


def test_busy_prompt_does_not_postpone_browser_launch_forever(monkeypatch):
    from taskuary import terminal
    t = FakeTerm([], '', 'test')
    t.setup = 'gemini'
    t.tail_chars = lambda n: 'https://vendor.example/oauth/login?state=fixture\r\nWaiting...'
    signin = clisetup.Signin(t)
    monkeypatch.setattr(terminal, 'SESSIONS', {t.sid: t})
    opened = threading.Event()
    def launched(url):
        if url == 'https://vendor.example/oauth/login?state=fixture': opened.set()
    monkeypatch.setattr(signin, '_launch', launched)
    try:
        for _ in range(40):
            signin.saw('spinner')
            if opened.wait(.1): break
        assert opened.is_set()
    finally:
        terminal.SESSIONS.clear()


@pytest.mark.parametrize('name', sorted(clisetup.SETUP))
def test_every_cli_login_with_a_persistent_windows_terminal(name, monkeypatch, tmp_path):
    from pathlib import Path
    import sys
    from taskuary import agents, acpadapter, terminal, workerstate, cliinstall
    from tests.waiting import until
    fake = str(Path(__file__).with_name('fake_login_cli.py'))
    shown = threading.Event()
    opened = mock.Mock(return_value=True)
    check = mock.Mock(return_value=('OK', None, None))
    monkeypatch.setattr(workerstate, 'SHOW', [shown.set])
    monkeypatch.setattr(clisetup.webbrowser, 'open', opened)
    monkeypatch.setattr(clisetup, 'agent_env', lambda: {})
    monkeypatch.setattr(agents, '_ahead_cwd', lambda: str(tmp_path))
    monkeypatch.setattr(agents, 'run_cli', check)
    monkeypatch.setattr(clisetup, 'signed_in', lambda _: None)
    monkeypatch.setattr(cliinstall, 'find', lambda _: sys.executable)
    monkeypatch.setattr(cliinstall, 'broken', lambda *_: '')
    monkeypatch.setattr(acpadapter, 'start', lambda _: False)
    # Exercise the real recipe selection, then substitute only the vendor executable.
    real = clisetup.command
    def command(requested, login):
        assert requested == name and login
        assert real(requested, login) == [sys.executable, *clisetup.LOGIN.get(name, [])]
        return [sys.executable, fake, '--stay']
    monkeypatch.setattr(clisetup, 'command', command)
    response = c.post('/api/cli/setup', json={'name':name, 'login':True})
    assert response.status_code == 200
    sid = response.json()['sid']
    path = f'/api/cli/setup/{sid}'
    try:
        assert until(lambda: opened.called)
        assert not shown.is_set()
        assert not c.get(path + '/progress').json()['ready']
        assert c.post(path + '/code', json={'code':'synthetic'}).status_code == 200
        assert shown.wait(10)
        progress = c.get(path + '/progress').json()
        assert progress['alive'] and progress['ready']
        check.assert_not_called()
        for _ in range(2):
            assert c.post(path + '/verify').json() == {'ok':True}
        check.assert_called_once()
        profile, prompt, _ = check.call_args.args
        assert prompt == 'Reply with exactly: ok'
        assert not set(profile['args']).intersection({'--force','--auto','--allow-all-tools','--yolo','dangerous','--dangerously-skip-permissions'})
        assert not Path(profile['cwd']).exists()
        assert guard.denied('POST', path + '/verify')
    finally:
        terminal.close(sid)


def test_cli_verification_never_trusts_a_success_line_or_echoes_failure_details(monkeypatch, tmp_path):
    from taskuary import agents, terminal
    t = FakeTerm(['gemini'], '', 'test')
    t.setup = 'gemini'
    t.tail_chars = lambda n: 'Authentication successful'
    t.signin = clisetup.Signin(t)
    monkeypatch.setattr(terminal, 'SESSIONS', {t.sid:t})
    monkeypatch.setattr(agents, '_ahead_cwd', lambda: str(tmp_path))
    run = mock.Mock(side_effect=[('Login successful', None, None), RuntimeError('private-token'), ('ok', None, None)])
    monkeypatch.setattr(agents, 'run_cli', run)
    t.signin.read()
    assert t.signin.ready
    for expected in (False, False, True):
        assert c.post(f'/api/cli/setup/{t.sid}/verify').json() == {'ok':expected}


def test_a_cli_that_answers_in_its_own_way_is_signed_in_and_one_that_only_asks_for_a_sign_in_is_not():
    for said, works in (('ok', True), ('OK!', True), ('Ok.\n\nTokens used: 12', True), ('Please sign in', False), ('> Reply with exactly: ok\nPlease sign in', False), ('Invalid token', False), ('', False), (None, False)):
        with mock.patch('taskuary.agents.run_cli', return_value=(said, None, None)): assert clisetup.answers({}) is works, said
