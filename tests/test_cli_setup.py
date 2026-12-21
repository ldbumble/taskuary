"""Setting a coding CLI up in a pane Taskuary hosts: what it may start, who may press it, and
what the session is allowed to keep.

Nothing here starts a real CLI. `Term` is faked in every test that reaches one - a suite that
spawns claude is a suite that runs an onboarding on whoever's machine it runs on.
"""
import unittest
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
            for cmd in ('/usr/bin/claude', '/usr/bin/codex'):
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
