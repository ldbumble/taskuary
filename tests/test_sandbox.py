"""The OS wall (sandbox.py, docs/plans/agent-sandbox.md): every agent start goes through it - one policy and one environment - and none runs
without it: before Set up it waits, where none can be built it is refused. Nothing here builds a real wall - a test that needs one runs only where SANDBOX_PROOF says so, on CI."""
import os, subprocess, sys, types, unittest
from pathlib import Path
from unittest import mock
import pytest

import taskuary
from taskuary import acp, agents, clipool, config, guard, sandbox, spawn
from taskuary.store import MemoryStore
if os.name == 'nt': from taskuary import sandbox_win      # ...at collection: its Walled subclasses the Popen the suite's guard replaces

PIPES = dict(stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, encoding='utf-8', errors='replace')
class Stop(Exception): pass


def walled():
    "sandbox.popen, recording its call and starting nothing - and spawn.popen / bare, which no agent start may reach around it."
    return mock.patch.object(sandbox, 'popen', side_effect=Stop), mock.patch.object(spawn, 'popen', side_effect=AssertionError('unwalled')), \
        mock.patch.object(spawn, 'bare', side_effect=AssertionError('unwalled'))


class EveryStartIsWalled(unittest.TestCase):
    """The owner, 2026-12-06: "i want everyone on sandbox and remove the option to work without it". Each of the five sites hands the wall what
    it handed spawn.popen/bare before - and nothing reaches spawn.popen or bare around it, set up or not."""

    def test_an_acp_connector(self):
        w, p, b = walled()
        with w as wall, p, b, self.assertRaises(Stop): acp.ACPClient('adapter', ['--acp'], cwd='/work', env={'A': '1'}, timeout=5, task=7)
        wall.assert_called_once_with(['adapter', '--acp'], task=7, **PIPES, cwd='/work', env={'A': '1'}, shell=False)

    def test_a_kept_conversation(self):
        w, p, b = walled()
        with w as wall, p, b, self.assertRaises(Stop): clipool.Live('k', ['cli', '-p'], '/work', {'TASKUARY_TASK': '7'}, ())
        wall.assert_called_once_with(['cli', '-p'], task='7', **PIPES, cwd='/work', env={'TASKUARY_TASK': '7'}, shell=False)

    def test_the_argv_road(self):
        prof, extra = {'cmd': 'opencode', 'args': ['run'], 'cwd': '/work'}, {'TASKUARY_TASK': '7'}
        w, p, b = walled()
        with w as wall, p, b, mock.patch.object(agents, '_resolve_cmd', return_value=['opencode']), mock.patch.object(agents, '_acp_road', return_value=False), \
             mock.patch.object(agents, '_git', return_value=''), self.assertRaises(Stop):
            agents.run_cli(prof, 'go', lambda *a, **k: None, extra_env=extra)
        (argv,), kw = wall.call_args
        self.assertEqual(argv[0], 'opencode')
        self.assertEqual(kw, {'task': '7', **PIPES, 'cwd': '/work', 'shell': False, 'env': agents.spawn_env(agents.with_cmd(prof, None), extra)})

    @unittest.skipIf(os.name == 'nt', 'the POSIX pane')
    def test_a_posix_pane(self):
        from taskuary import terminal
        w, p, b = walled()
        with w as wall, p, b, self.assertRaises(Stop): terminal._UnixPty(['cli'], '/tmp', 24, 80, env={'TASKUARY_TASK': '7'})
        (argv,), kw = wall.call_args
        slave = kw.pop('stdin')
        self.assertEqual((argv, kw), (['cli'], {'task': '7', 'cwd': '/tmp', 'stdout': slave, 'stderr': slave, 'close_fds': True, 'start_new_session': True,
                                               'env': terminal.clean_env({'TASKUARY_TASK': '7'}, False)}))

    def test_before_set_up_on_windows_the_start_waits_for_its_wall_never_runs_without_it(self):
        _, p, b = walled()
        with mock.patch.object(sandbox, 'platform', return_value='win'), mock.patch.object(sandbox, 'why_not', return_value='the wall agents run in is not set up on this computer yet'), \
             p, b, self.assertRaisesRegex(sandbox.WallError, 'not set up'):
            spawn.agent(['claude'], task=7)

    def test_where_no_wall_can_be_built_an_agent_start_is_refused_in_one_line(self):
        _, p, b = walled()
        with mock.patch.object(sandbox, 'platform', return_value=''), p, b, self.assertRaises(sandbox.NoWall) as e: spawn.agent(['claude'], task=7)
        self.assertNotIsInstance(e.exception, sandbox.WallError, 'refused, never queued: no wall is coming in a closed container')
        self.assertEqual(str(e.exception), sandbox.NO_WALL); self.assertNotIn('\n', sandbox.NO_WALL)

    def test_there_is_no_switch_that_turns_the_wall_off(self):
        self.assertFalse(hasattr(sandbox, 'set_up'))
        for plat, on in (('win', True), ('mac', True), ('linux', True), ('', False)):
            with mock.patch.object(sandbox, 'platform', return_value=plat), mock.patch.object(config, '_read', return_value={'sandbox': {'set_up': False}}):
                self.assertEqual(sandbox.on(), on)


class TheStartGoesThroughTheWall(unittest.TestCase):
    def test_the_wall_gets_the_task_and_the_walled_environment(self):
        got, home = {}, Path(config.home()).parent / 'agent-home-wired'
        fake = types.SimpleNamespace(why_not=lambda: '', popen=lambda argv, pol, task=None, **kw: got.update(argv=argv, pol=pol, task=task, **kw))
        # ...the package's attribute too: once the real sandbox_mac was imported, `from . import sandbox_mac` takes that first
        with mock.patch.dict(sys.modules, {'taskuary.sandbox_mac': fake}), mock.patch.object(taskuary, 'sandbox_mac', fake, create=True), \
             mock.patch.object(sandbox, 'platform', return_value='mac'), mock.patch.dict(os.environ, {'TASKUARY_AGENT_HOME': str(home)}):
            spawn.agent(['cli'], task=7, bare=True, cwd='/work', env={'TASKUARY_TASK': '7'})
            self.assertEqual(agents._ahead_cwd(), str(home))
        self.assertEqual((got['argv'], got['task'], got['cwd'], got['pol']['home']), (['cli'], 7, '/work', str(home)))
        self.assertNotIn('bare', got)
        self.assertEqual(got['env'][sandbox.WALLED_ENV], '1')
        self.assertTrue(all((home / d).is_dir() for d in ('claude', 'codex', 'agent-browser', 'tmp')))

    def test_a_wall_that_cannot_be_built_holds_the_start(self):
        with mock.patch.object(sandbox, 'platform', return_value='mac'), \
             mock.patch.object(sandbox, 'why_not', return_value='the wall is not set up on this Mac'), mock.patch.object(spawn, 'popen') as pop:
            with self.assertRaises(sandbox.WallError): spawn.agent(['cli'], task=7)
        pop.assert_not_called()

    def test_a_process_started_ahead_is_asked_what_a_start_is_before_it_is_handed_its_task(self):
        """A connector kept ready (agents._acp_spare) was walled as it started, and its task starts later: the wall is asked again then - can it
        be built now, his settings as they are today, and on Windows every place made since walled - and nothing is started for the asking."""
        seen = []
        win = types.SimpleNamespace(stands=lambda p: seen.append(('wall', p['home'])), sid=lambda: seen and b's2' or b's1', sid_str=lambda s: s.decode())
        with mock.patch.dict(sys.modules, {'taskuary.sandbox_win': win}), mock.patch.object(taskuary, 'sandbox_win', win, create=True), \
             mock.patch.object(sandbox, 'home_ready', side_effect=lambda: seen.append('settings') or []), mock.patch.object(spawn, 'popen') as pop, \
             mock.patch.object(sandbox, 'popen', side_effect=AssertionError('nothing starts')):
            for plat in ('win', 'mac'):
                with mock.patch.object(sandbox, 'platform', return_value=plat), mock.patch.object(sandbox, 'why_not', return_value=''):
                    before = sandbox.stamp(); sandbox.stands()
                    # ...and whose wall it runs behind is a fact of the process: an agents' user made again since is another's
                    self.assertEqual((before, sandbox.stamp()), ('s1', 's2') if plat == 'win' else ('mac', 'mac'))
            self.assertEqual(seen, ['settings', ('wall', str(sandbox.agent_home())), 'settings'])        # ...the ACLs are the Windows wall's alone
            with mock.patch.object(sandbox, 'platform', return_value='win'), mock.patch.object(sandbox, 'why_not', return_value='not set up yet'):
                with self.assertRaises(sandbox.WallError): sandbox.stands()
            with mock.patch.object(sandbox, 'platform', return_value=''), self.assertRaises(sandbox.NoWall): sandbox.stands()
            self.assertEqual(len(seen), 3)                                                                # ...held before anything is copied or walked
        pop.assert_not_called()


class ThePolicy(unittest.TestCase):
    def test_denied_is_the_home_and_every_credential_place(self):
        from taskuary.floor import _CREDS
        d = sandbox.denied()
        self.assertIn(str(config.home()), d)
        self.assertTrue(all(str(Path.home() / c) in d for c in _CREDS))

    def test_what_comes_back_is_inside_the_home_and_never_its_secrets(self):
        h = Path(config.home())
        self.assertTrue(all(Path(p).parent == h for p, _ in sandbox.back()))
        names = {Path(p).name for p, _ in sandbox.back()}
        self.assertFalse(names & {'config.toml', 'taskuary.db', 'launch', 'browser-profiles', 'browser', 'vault', 'signature'})

    def test_the_environment_carries_none_of_his_secrets_and_the_agents_own_token(self):
        home, agent = Path(config.home()).parent / 'agent-home-env', guard.task_proof(config.load()['server'], 7)
        his = {'GITHUB_TOKEN': 'ghp_his', guard.AGENT_ENV: 'owner-token-of-the-server', 'TASKUARY_GOOGLE_CLIENT_SECRET': 'shh',
               'CODEX_HOME': str(Path.home() / '.codex'), 'TASKUARY_AGENT_HOME': str(home)}
        with mock.patch.dict(os.environ, his):
            env = sandbox.walled_env(None)
            self.assertFalse({'GITHUB_TOKEN', guard.AGENT_ENV, 'TASKUARY_GOOGLE_CLIENT_SECRET'} & set(env))
            self.assertEqual(env['GEMINI_CLI_HOME'], str(home / 'gemini'), 'his ~/.gemini is denied: Gemini without its own could never start on a Mac')
            self.assertEqual(env['GROK_HOME'], str(home / 'grok'))
            self.assertEqual((env['CODEX_HOME'], env['CLAUDE_CONFIG_DIR'], env['TMP']), (str(home / 'codex'), str(home / 'claude'), str(home / 'tmp')))
            self.assertEqual(env['PATH'], os.environ['PATH'])
            self.assertEqual(env['GH_CONFIG_DIR'], str(home / 'gh'), "gh reads its own config, never his sign-in (the walled push test: 'Access is denied')")
            card = str(Path(config.home()) / 'harness' / 'card-3')
            mine = sandbox.walled_env({**os.environ, guard.AGENT_ENV: agent, 'TASKUARY_TASK': '7', 'CODEX_HOME': card, 'TASKUARY_CARD_KEY': 'relay'})
            self.assertEqual((mine[guard.AGENT_ENV], mine['TASKUARY_TASK'], mine['CODEX_HOME'], mine['TASKUARY_CARD_KEY']), (agent, '7', card, 'relay'))
            stranger = 's1.7.' + '0' * 32
            self.assertEqual(sandbox.walled_env({**os.environ, guard.AGENT_ENV: stranger})[guard.AGENT_ENV], stranger)
            self.assertNotIn(guard.AGENT_ENV, sandbox.walled_env({**os.environ, guard.AGENT_ENV: config.load()['server']['agent_token']}))   # the app's never


class InsideTheWallTheCommandReadsNothingOfTheHome(unittest.TestCase):
    "An agent's `taskuary` command, its gate and its hooks know the server from their environment alone (config._walled)."

    def test_the_server_is_its_environment(self):
        with mock.patch.dict(os.environ, {sandbox.WALLED_ENV: '1', 'TASKUARY_URL': 'http://127.0.0.1:9123', guard.AGENT_ENV: 'its-token'}), \
             mock.patch.object(config, '_put', side_effect=AssertionError('wrote the home')), \
             mock.patch.object(Path, 'read_text', side_effect=PermissionError('walled')):
            srv = config.load()['server']
        self.assertEqual((srv['host'], srv['port'], srv['token']), ('127.0.0.1', 9123, 'its-token'))

    def test_a_session_is_the_agents_by_the_token_it_was_handed(self):
        from taskuary import cli
        with mock.patch.dict(os.environ, {sandbox.WALLED_ENV: '1', 'TASKUARY_TASK': '7', guard.AGENT_ENV: 'p1.7.' + '0' * 32}), \
             mock.patch.object(Path, 'read_text', side_effect=PermissionError('walled')):
            self.assertEqual(cli.session(), (True, None))
            os.environ.pop(guard.AGENT_ENV)
            self.assertEqual(cli.session(), (True, 7))           # ...no token of its own: a stranger's, and refused as one (NO_TOKEN)


class APushInsideTheWall(unittest.TestCase):
    "A raw `git push` with none of his sign-ins is answered as that, with Taskuary's git tool as the way on - only where the wall is up."
    U = {'toolCallId': 'c1', 'status': 'failed', 'rawOutput': {'exit_code': 128, 'output':
         "fatal: could not read Username for 'https://git.example': terminal prompts disabled"}}

    def test_said_with_the_git_tool(self):
        with mock.patch.object(sandbox, 'on', return_value=True): fact = agents.sandbox_fact(self.U, 'Claude')
        self.assertIn("could not read Username for 'https://git.example'", fact); self.assertIn('kind git', fact)

    def test_where_no_wall_is_it_is_no_fact_of_ours(self):
        with mock.patch.object(sandbox, 'platform', return_value=''): self.assertEqual(agents.sandbox_fact(self.U), '')



class AWindowsPane(unittest.TestCase):
    "An agent's pane is the relay the agents' user runs - his own installer's pane never."

    @unittest.skipUnless(os.name == 'nt', 'the Windows pane')
    def test_only_an_agents_pane_is_relayed(self):
        from taskuary import ptyrelay, terminal
        with mock.patch.object(sandbox, 'on', return_value=True):
            self.assertEqual((terminal._pty(False), terminal._pty(True)), (terminal._RelayPty, terminal._WinPty))
            with mock.patch.object(spawn, 'agent', side_effect=Stop) as start, self.assertRaises(Stop):
                terminal._RelayPty(['cli', '--x'], 'C:/work', 24, 80, env={'TASKUARY_TASK': '7'})
        (argv,), kw = start.call_args
        self.assertEqual(argv, [sys.executable, '-m', 'taskuary.ptyrelay', '24', '80', 'cli', '--x'])
        self.assertEqual((kw['task'], kw['cwd'], kw['stdin'], kw['stdout']), ('7', 'C:/work', subprocess.PIPE, subprocess.PIPE))
        self.assertEqual(ptyrelay.line('r', 30, 100), b'["r", 30, 100]\n')


def test_a_key_pressed_after_the_cli_ended_is_no_traceback(monkeypatch):
    "A new machine, 2026-12-30: Codex's sign-in had crashed, and his next key drew Python's own EOFError under it."
    import io, types
    from taskuary import ptyrelay
    class Ended:
        exitstatus = 3
        def isalive(self): return True
        def read(self, n): import threading; threading.Event().wait(30)
        def write(self, s): raise EOFError('Pty is closed')
        def terminate(self, force=False): pass
    monkeypatch.setitem(sys.modules, 'winpty', types.SimpleNamespace(PtyProcess=types.SimpleNamespace(spawn=lambda *a, **k: Ended())))
    monkeypatch.setattr(sys, 'stdin', types.SimpleNamespace(buffer=io.BytesIO(ptyrelay.line('w', 'x')))); monkeypatch.setattr(sys, 'stdout', types.SimpleNamespace(buffer=io.BytesIO()))
    assert ptyrelay.main(['24', '80', 'codex']) == 3


@unittest.skipUnless(os.name == 'nt', 'the Windows wall')
def test_a_command_line_past_what_a_logon_start_takes_is_carried_and_run_whole(monkeypatch):
    """CreateProcessWithLogonW refuses a command line of 1024 characters or more (error 87): a Codex pane opened with its task as its prompt
    never started (the owner's live task, 2026-12-08). Such a line rides in the environment of a short start of ours, which runs it whole."""
    short, env = 'codex resume 0a1b', {'A': '1'}
    assert sandbox_win.carried(short, env) == (short, env)
    long = subprocess.list2cmdline(['codex', 'x' * 1100])
    cmd, carried = sandbox_win.carried(long, env)
    assert len(cmd) < sandbox_win.LOGON_MAX and cmd.endswith('-m taskuary.sandbox_win carry') and carried == {'A': '1', 'TASKUARY_CARRIED': long}
    monkeypatch.setenv('TASKUARY_CARRIED', long)
    with mock.patch.object(sandbox_win.subprocess, 'call', return_value=7) as run: assert sandbox_win.main(['carry']) == 7, 'its exit code'
    assert run.call_args.args == (long,), 'the line run as given, whole'
    assert 'TASKUARY_CARRIED' not in os.environ, 'and the line is not handed on to what it starts'


class ACLIsOwnSandboxInsideTheWall(unittest.TestCase):
    "On macOS a second Seatbelt cannot start under ours, nor on Linux a second bwrap: Codex runs with none of its own there - and only there."

    @pytest.mark.acp                 # ...the real adapters' table
    def test_only_a_wall_none_nests_in_turns_codex_own_sandbox_off(self):
        from taskuary import agenttools, clis
        launch = lambda: agents.acp_launch({'cmd': 'codex', 'acp_cmd': ['codex-acp']})['mode']
        with mock.patch.object(agents, '_resolve_cmd', return_value=['codex']):
            for on, plat, mode in ((False, 'mac', 'workspace-write'), (True, 'win', 'workspace-write'), (True, 'mac', 'agent-full-access'), (True, 'linux', 'agent-full-access')):
                with mock.patch.object(sandbox, 'on', return_value=on), mock.patch.object(sandbox, 'platform', return_value=plat):
                    self.assertEqual(launch(), mode)
                    self.assertEqual('sandbox_mode="danger-full-access"' in agenttools.codex_args(7), on and plat != 'win')
        self.assertEqual(clis.ADAPTERS['claude'].get('unnested'), None)      # ...Claude's own is off in its settings' copy (sandboxsetup)


if __name__ == '__main__': unittest.main()


PRIORITY = """import os, subprocess, sys
def mine():
    if os.name != 'nt': return os.getpriority(os.PRIO_PROCESS, 0)
    import ctypes; k = ctypes.WinDLL('kernel32'); k.GetCurrentProcess.restype = ctypes.c_void_p; k.GetPriorityClass.argtypes = [ctypes.c_void_p]
    return k.GetPriorityClass(k.GetCurrentProcess())
if sys.argv[1:] == ['child']: print(mine())
else: sys.stdin.readline(); print(mine(), flush=True); subprocess.run([sys.executable, __file__, 'child'])
"""
def test_what_an_agent_runs_is_below_the_app_and_so_is_all_it_starts(tmp_path):
    """2027-01-01: a page build a task's agent started ran at the app's own priority, and the owner's Next waited 6 s behind it. A real process
    and the child it starts both stand below normal; the app's own, and a child of its own, do not change."""
    (f := tmp_path / 'p.py').write_text(PRIORITY, encoding='utf8')
    def read(start):
        p = start([sys.executable, '-I', str(f)], stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True)
        return [int(x) for x in p.communicate('go\n', timeout=60)[0].split()]
    before = read(spawn.popen)
    wall = mock.Mock(popen=lambda argv, policy, task=None, **kw: spawn.popen(argv, **kw), LAST={})
    with mock.patch.multiple(sandbox, _wall=lambda: wall, must=lambda: None, policy=lambda: {}, home_ready=lambda: [], walled_env=lambda e: e): agents = read(spawn.agent)
    assert agents == ([0x4000] * 2 if os.name == 'nt' else [10] * 2), agents
    assert read(spawn.popen) == before, 'the app and what it starts itself are as they were'
