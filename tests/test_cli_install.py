"""The Install button for the coding CLIs: what it may run, where the binary lands, how it
reaches PATH, and who may press it.

Nothing here installs anything. The runner is faked in every test - a suite that shells out to
a vendor's installer is a suite that changes the machine it runs on.
"""
import os, sys, unittest
import pytest
from subprocess import PIPE, Popen as RealPopen          # the class, as the suite's guard never replaced it: one real PowerShell below
from pathlib import Path
from unittest import mock

from fastapi.testclient import TestClient

from taskuary import cliinstall, clis, guard, server

c = TestClient(server.app)


class PlanTests(unittest.TestCase):
    """`plan` is pure: given a machine, which recipes could run on it, best first."""

    def test_the_menu_is_closed(self):
        """This runs an installer. An open field would be 'run anything on this machine'."""
        self.assertEqual(cliinstall.plan('rm -rf /'), [])
        self.assertEqual(cliinstall.plan('some-cli-nobody-vetted'), [])

    def test_claude_leads_with_the_vendor_script_not_npm(self):
        """The whole point of the button is the machine with no Node on it."""
        for system in ('Windows', 'Darwin', 'Linux'):
            first = cliinstall.plan('claude', has_npm=False, system=system)[0]
            self.assertEqual(first['how'], 'script', system)

    def test_a_machine_without_npm_is_offered_only_what_can_run_there(self):
        """gemini is npm and nothing else, so it must not claim it can install without npm."""
        self.assertEqual(cliinstall.plan('gemini', has_npm=False), [])
        self.assertEqual([r['how'] for r in cliinstall.plan('gemini', has_npm=True)], ['npm'])

    def test_codex_falls_back_to_the_release_binary_when_there_is_no_npm(self):
        self.assertEqual([r['how'] for r in cliinstall.plan('codex', has_npm=True)], ['npm', 'binary'])
        self.assertEqual([r['how'] for r in cliinstall.plan('codex', has_npm=False)], ['binary'])

    def test_cursor_says_no_on_windows_rather_than_pretending(self):
        """Its installer is a bash script and there is no Windows one. A button that cannot work
        must not be drawn - `installable` is what the UI reads."""
        self.assertEqual(cliinstall.plan('cursor', has_npm=True, system='Windows'), [])
        self.assertTrue(cliinstall.plan('cursor', has_npm=False, system='Darwin'))


class InstallerLaunchTests(unittest.TestCase):
    def test_launch_denial_names_the_executable_and_does_not_claim_install_ran(self):
        with mock.patch.object(cliinstall, 'WINDOWS', True), \
                mock.patch.object(cliinstall.spawn, 'output', side_effect=PermissionError('Access is denied')):
            with self.assertRaisesRegex(RuntimeError, 'denied starting blocked-installer.*Protection history'):
                cliinstall._run(['blocked-installer'])


class PathTests(unittest.TestCase):
    """A perfect PATH write reaches no process that is already running - including this one."""

    def setUp(self):
        self.env = mock.patch.dict(os.environ, {'PATH': os.environ.get('PATH', '')})
        self.env.start(); self.addCleanup(self.env.stop)

    def test_the_running_process_sees_it_immediately(self):
        """Without this the agent runner cannot spawn what was just installed until a restart."""
        import tempfile
        d = Path(tempfile.mkdtemp())
        cliinstall.ensure_on_path(d, persist=False)
        self.assertIn(str(d), os.environ['PATH'].split(os.pathsep))

    def test_it_does_not_add_the_same_directory_twice(self):
        import tempfile
        d = Path(tempfile.mkdtemp())
        cliinstall.ensure_on_path(d, persist=False)
        before = os.environ['PATH']
        cliinstall.ensure_on_path(d, persist=False)
        self.assertEqual(os.environ['PATH'], before)

    def test_a_test_never_writes_the_durable_path(self):
        """A suite that installed a fake CLI into a temp folder left that folder on the real user PATH, for good."""
        import tempfile
        with mock.patch.object(cliinstall, 'persist_windows') as win, mock.patch.object(cliinstall, 'persist_posix') as posix:
            cliinstall.ensure_on_path(Path(tempfile.mkdtemp()))
        self.assertFalse(win.called or posix.called)

    def test_a_shell_opened_tomorrow_gets_it_too(self):
        """The rc file is the only PATH a new terminal reads, and appending twice is a bug that
        only shows up as a rc file with forty identical lines in it."""
        import tempfile
        home, d = Path(tempfile.mkdtemp()), Path(tempfile.mkdtemp())
        (home / '.bashrc').write_text('# existing\n', encoding='utf-8')
        cliinstall.persist_posix(d, home)
        cliinstall.persist_posix(d, home)
        rc = (home / '.bashrc').read_text(encoding='utf-8')
        self.assertEqual(rc.count(str(d)), 1)
        self.assertIn('# existing', rc)
        self.assertIn('export PATH=', rc)


class InstallTests(unittest.TestCase):
    def setUp(self):
        cliinstall.reset()
        self.env = mock.patch.dict(os.environ, {'PATH': os.environ.get('PATH', '')})
        self.env.start(); self.addCleanup(self.env.stop)
        # Fake installs must not persist their temporary directories in the user's
        # Windows registry or shell profile; patching os.environ alone cannot undo it.
        for name in ('persist_windows', 'persist_posix'):
            persist = mock.patch.object(cliinstall, name)
            persist.start(); self.addCleanup(persist.stop)
        # every fake binary here "starts"; BrokenInstallTests is where one does not
        ok = mock.patch.object(cliinstall, 'broken', return_value=''); ok.start(); self.addCleanup(ok.stop)

    def test_it_runs_the_first_recipe_and_reports_where_the_binary_landed(self):
        import tempfile
        d = Path(tempfile.mkdtemp())
        exe = d / ('claude.exe' if os.name == 'nt' else 'claude')
        exe.write_text('#!/bin/sh\n', encoding='utf-8')
        ran = []
        with mock.patch.object(cliinstall, '_run', side_effect=lambda cmd, **kw: (ran.append(cmd), (0, 'ok'))[1]), \
                mock.patch.object(cliinstall, 'find', side_effect=lambda name: str(exe) if name == 'claude' else ''):
            out = cliinstall.install('claude')
        self.assertEqual(len(ran), 1)
        self.assertEqual(out['path'], str(exe))
        self.assertEqual(out['phase'], 'done')

    def test_a_failing_recipe_falls_through_to_the_next(self):
        """npm is there but the registry is unreachable: the binary download is still a way in."""
        calls = []

        def run(cmd, **kw):
            calls.append(cmd)
            return (1, 'npm ERR! network') if len(calls) == 1 else (0, 'ok')
        with mock.patch.object(cliinstall, '_run', side_effect=run), \
                mock.patch.object(cliinstall, '_binary', return_value='/tmp/codex'), \
                mock.patch.object(cliinstall, 'find', return_value='/tmp/codex'):
            out = cliinstall.install('codex', has_npm=True)
        self.assertEqual(out['phase'], 'done')
        self.assertEqual(out['path'], '/tmp/codex')

    def test_a_vendor_script_that_fails_only_at_its_sign_in_installed_the_cli(self):
        """The every-card proof on a clean Mac, 2026-12-21: devin's script wrote devin, then started its own sign-in with nobody at a keyboard -
        "Error: Login canceled", exit 1 - and the card said NOT INSTALLED over a CLI that starts. A binary that starts is the install done."""
        seen = {'ran': False}
        def run(cmd, **kw): seen['ran'] = True; return (1, 'Downloading devin 100.0%\nError: Login canceled')
        with mock.patch.object(cliinstall, '_run', side_effect=run), \
                mock.patch.object(cliinstall, 'find', side_effect=lambda name: '/Users/alex/.local/bin/devin' if seen['ran'] else ''):
            out = cliinstall.install('devin')
        self.assertEqual((out['phase'], out['path']), ('done', '/Users/alex/.local/bin/devin'))

    def test_an_install_that_leaves_nothing_runnable_is_a_failure_not_a_success(self):
        """rc 0 and no binary is the failure that made "installed" mean nothing: the wizard would
        go straight on to Test and hand the owner a CLI error instead of an install error."""
        with mock.patch.object(cliinstall, '_run', return_value=(0, 'all good')), \
                mock.patch.object(cliinstall, 'find', return_value=''):
            out = cliinstall.install('gemini', has_npm=True)
        self.assertEqual(out['phase'], 'failed')
        self.assertIn('could not', out['detail'].lower())

    def test_every_windows_script_runs_on_windows_powershells_own_modules(self):
        """Taskuary started from PowerShell 7: Claude's installer failed at Get-FileHash, which 5.1 looks for in the folders it was handed."""
        scripts = [r['cmd'][-1] for rs in cliinstall.RECIPES.values() for r in rs if r.get('os') == 'nt']
        self.assertGreater(len(scripts), 3)
        for s in scripts: self.assertTrue(s.startswith(cliinstall.OWN_MODULES), s[:80])

    def test_npm_with_a_folder_of_its_own_is_an_install_not_a_failure(self):
        """`npm config set prefix ~/.npm-global` puts the CLI in a folder no PATH names: npm said "added 2 packages in 7s" and the page read
        "could not install claude: added 2 packages in 7s". npm is asked where it puts them, and that folder goes on PATH."""
        import tempfile
        from pathlib import Path
        with tempfile.TemporaryDirectory() as d:
            at = Path(d) if cliinstall.WINDOWS else Path(d) / 'bin'
            at.mkdir(exist_ok=True); cli = at / ('gemini.cmd' if cliinstall.WINDOWS else 'gemini'); cli.write_text('x')
            run = lambda cmd, **kw: (0, f'{d}\nnpm notice New minor version of npm available!' if 'prefix' in cmd else 'added 2 packages in 7s')
            with mock.patch.object(cliinstall, '_run', side_effect=run), mock.patch.object(cliinstall, 'find', return_value=''), \
                    mock.patch.object(cliinstall, 'npm', return_value='npm'), mock.patch.object(cliinstall, 'broken', return_value=''), \
                    mock.patch.object(cliinstall, 'ensure_on_path') as path, mock.patch.object(cliinstall, '_connector', return_value=''), \
                    mock.patch('taskuary.hooks.install_user'):
                out = cliinstall.install('gemini', has_npm=True)
        self.assertEqual((out['phase'], out['path']), ('done', str(cli))); path.assert_called_once_with(at)

    def test_a_long_failure_is_said_from_the_start_of_a_line(self):
        said = '\n'.join(['npm error code EACCES'] + [f'npm error line {i} of what npm printed about the folder' for i in range(30)])
        with mock.patch.object(cliinstall, '_run', return_value=(1, said)), mock.patch.object(cliinstall, 'npm', return_value='npm'):
            out = cliinstall.install('gemini', has_npm=True)
        self.assertTrue(out['detail'].startswith('could not install gemini: npm error line'), out['detail'])

    def test_nothing_installable_here_says_so_without_running_anything(self):
        with mock.patch.object(cliinstall, '_run', side_effect=AssertionError('must not run')):
            out = cliinstall.install('cursor', has_npm=True, system='Windows')
        self.assertEqual(out['phase'], 'failed')

    def test_the_phase_is_readable_while_it_runs(self):
        """A minute-long npm install cannot sit on an HTTP request, so the UI polls this."""
        seen = []
        with mock.patch.object(cliinstall, '_run', side_effect=lambda cmd, **kw: (seen.append(cliinstall.state()['phase']), (0, ''))[1]), \
                mock.patch.object(cliinstall, 'find', return_value='/tmp/claude'):
            cliinstall.install('claude')
        self.assertEqual(seen, ['installing'])
        self.assertEqual(cliinstall.state()['phase'], 'done')


MISSING = ('Error: Missing optional dependency @openai/codex-win32-x64. Reinstall Codex: npm install -g @openai/codex@latest\n'
           '    at findCodexExecutable (file:///C:/x/node_modules/@openai/codex/bin/codex.js:107:9)')


class BrokenInstallTests(unittest.TestCase):
    """npm installs codex as a JavaScript launcher plus its binary as an OPTIONAL dependency, and
    drops that dependency without an error. What is left resolves on PATH and throws the moment it
    runs - and it first ran in the set-up pane, right after we said "installed" (TQ-0726)."""

    def setUp(self):
        cliinstall.reset(); self.addCleanup(cliinstall.reset)
        self.env = mock.patch.dict(os.environ, {'PATH': os.environ.get('PATH', '')})
        self.env.start(); self.addCleanup(self.env.stop)
        for name in ('persist_windows', 'persist_posix'):
            persist = mock.patch.object(cliinstall, name)
            persist.start(); self.addCleanup(persist.stop)

    def test_npm_asks_for_the_optional_dependencies_by_name(self):
        """A config that omits optionals is one way codex arrives without its binary."""
        with mock.patch.object(cliinstall, 'npm', return_value='npm'):
            self.assertEqual(cliinstall.npm_install('@openai/codex'), ['npm', 'install', '-g', '--include=optional', '@openai/codex'])

    def test_the_probe_reads_the_vendors_sentence_not_the_stack(self):
        done = mock.Mock(returncode=1, stdout='', stderr='file:///C:/x/codex.js:107\n  throw new Error(\n' + MISSING)
        with mock.patch('taskuary.spawn.output', return_value=(done.returncode, done.stderr)) as run:
            why = cliinstall.broken('codex', r'C:\x\codex.cmd')
        self.assertEqual(run.call_args[0][0], [r'C:\x\codex.cmd', '--version'])
        self.assertIn('Missing optional dependency @openai/codex-win32-x64', why)
        with mock.patch('taskuary.spawn.output', return_value=(0, 'codex-cli 0.150.0')):
            self.assertEqual(cliinstall.broken('codex', r'C:\x\codex.cmd'), '')

    def test_each_install_probes_the_actual_executable_with_a_deadline(self):
        for name in cliinstall.RECIPES:
            with mock.patch('taskuary.spawn.output', return_value=(0, 'version')) as run:
                self.assertEqual(cliinstall.broken(name, '/x/tool'), '')
                run.assert_called_once_with(['/x/tool', '--version'], timeout=60, end_tree=True)

    def test_headless_installer_timeout_ends_its_own_tree_without_draining_a_pipe(self):
        import subprocess
        process = mock.Mock()
        process.wait.side_effect = subprocess.TimeoutExpired('installer', 7)
        with mock.patch.object(cliinstall.spawn, 'popen', return_value=process) as start, \
                mock.patch.object(cliinstall.spawn, 'end') as end:
            with self.assertRaises(subprocess.TimeoutExpired):
                cliinstall._run(['installer'], timeout=7)
        end.assert_called_once_with(process)
        assert start.call_args.kwargs['stdout'] != subprocess.PIPE
        process.communicate.assert_not_called()

    def test_an_npm_install_that_does_not_start_falls_through_to_the_release_binary(self):
        with mock.patch.object(cliinstall, '_run', return_value=(0, 'added 2 packages')), \
                mock.patch.object(cliinstall, 'find', return_value=r'C:\npm\codex.cmd'), \
                mock.patch.object(cliinstall, '_binary', return_value=r'C:\home\bin\codex.exe') as binary, \
                mock.patch.object(cliinstall, 'broken', side_effect=lambda n, p: MISSING if p.endswith('.cmd') else ''):
            out = cliinstall.install('codex', has_npm=True)
        binary.assert_called_once()
        self.assertEqual(out['phase'], 'done')
        self.assertEqual(out['path'], r'C:\home\bin\codex.exe')   # the archive's own file, not PATH's broken launcher

    def test_the_archive_s_own_cli_is_taken_whatever_ships_beside_it(self):
        "Codex 0.180's archive opens with codex-exec-server.exe: it was saved as codex.exe, answered --version, and no sign-in could ever start."
        import io, tempfile, zipfile
        from pathlib import Path
        def get(*names):
            b = io.BytesIO()
            with zipfile.ZipFile(b, 'w') as z:
                for n in names: z.writestr(n, n)
            d = Path(tempfile.mkdtemp())
            with mock.patch('urllib.request.urlopen', return_value=io.BytesIO(b.getvalue())), mock.patch.object(cliinstall, 'WINDOWS', True), \
                    mock.patch.object(cliinstall, '_triple', return_value='x86_64-pc-windows-msvc'), mock.patch.object(cliinstall, 'bin_dir', return_value=d), \
                    mock.patch.object(cliinstall, 'ensure_on_path'):
                return d, Path(cliinstall._binary('codex', {'stem': 'codex', 'repo': 'openai/codex'})).read_text()
        d, got = get('bin/codex-exec-server.exe', 'codex-command-runner.exe', 'codex-resources/voice.dll', 'codex-x86_64-pc-windows-msvc.exe')
        self.assertEqual(got, 'codex-x86_64-pc-windows-msvc.exe')
        self.assertTrue((d / 'codex-command-runner.exe').is_file() and (d / 'codex-resources' / 'voice.dll').is_file(), 'its helpers stand beside it')
        self.assertEqual(get('anything.exe')[1], 'anything.exe')          # ...an archive of one program is that program
        with self.assertRaisesRegex(RuntimeError, 'holds no codex.exe'): get('codex-exec-server.exe', 'codex-command-runner.exe')

    def test_nothing_that_starts_is_a_failure_that_says_why(self):
        with mock.patch.object(cliinstall, '_run', return_value=(0, 'added 2 packages')), \
                mock.patch.object(cliinstall, 'find', return_value=r'C:\npm\codex.cmd'), \
                mock.patch.object(cliinstall, '_binary', side_effect=OSError('no network')), \
                mock.patch.object(cliinstall, 'broken', return_value='Error: Missing optional dependency @openai/codex-win32-x64'):
            out = cliinstall.install('codex', has_npm=True)
        self.assertEqual(out['phase'], 'failed')
        self.assertNotIn('is installed', out['detail'])

    def test_working_prefers_paths_copy_and_falls_back_to_ours(self):
        with mock.patch.object(cliinstall, 'find', return_value=r'C:\npm\codex.cmd'), \
                mock.patch.object(cliinstall, 'local', return_value=r'C:\home\bin\codex.exe'), \
                mock.patch.object(cliinstall, 'broken', side_effect=lambda n, p: MISSING if p.endswith('.cmd') else ''):
            self.assertEqual(cliinstall.working('codex'), (r'C:\home\bin\codex.exe', ''))
        with mock.patch.object(cliinstall, 'find', return_value=r'C:\npm\codex.cmd'), \
                mock.patch.object(cliinstall, 'local', return_value=''), \
                mock.patch.object(cliinstall, 'broken', return_value='boom'):
            self.assertEqual(cliinstall.working('codex'), ('', 'boom'))


class RecipeForTests(unittest.TestCase):
    """A profile is named for its JOB. Every install ships one called `coding`, so the name to
    install has to be read off the command it runs - install('coding') is a 422, and `coding` is
    the first row every install has."""

    def test_a_profiles_command_names_the_recipe_not_the_profile(self):
        self.assertEqual(cliinstall.recipe_for('claude'), 'claude')
        self.assertEqual(cliinstall.recipe_for('/usr/local/bin/claude'), 'claude')
        # both separators on either OS: a Windows profile path is read on the CI box too
        self.assertEqual(cliinstall.recipe_for(r'C:\Users\u\.local\bin\claude.exe'), 'claude')

    def test_the_binary_is_not_always_the_recipes_name(self):
        """cursor installs `cursor-agent`, so a profile pointing at that is still cursor."""
        self.assertEqual(cliinstall.recipe_for('cursor-agent'), 'cursor')
        self.assertEqual(cliinstall.recipe_for('cursor-agent.cmd'), 'cursor')

    def test_something_nobody_vetted_maps_to_nothing(self):
        for cmd in ('', 'coding', 'aider', 'my-own-wrapper', 'rm'):
            self.assertEqual(cliinstall.recipe_for(cmd), '', cmd)


class ApiTests(unittest.TestCase):
    def test_installing_software_is_the_owners_button(self):
        """An agent reads untrusted mail. An agent that can install software is an agent that can
        be talked into installing anything."""
        self.assertTrue(guard.denied('POST', '/api/cli/install'))

    def test_an_unknown_cli_is_refused_by_the_endpoint(self):
        self.assertEqual(c.post('/api/cli/install', json={'name': 'evil'}).status_code, 422)

    def test_the_state_endpoint_answers_before_anything_has_been_installed(self):
        cliinstall.reset()
        self.assertEqual(c.get('/api/cli/install/state').json()['phase'], 'idle')

    def test_a_profile_name_is_not_a_thing_that_can_be_installed(self):
        """A profile's name is never a recipe; what a button posts has to be `claude`."""
        self.addCleanup(cliinstall.reset)
        self.assertEqual(c.post('/api/cli/install', json={'name': 'coding'}).status_code, 422)

    def test_a_second_install_of_something_else_is_refused_while_one_runs(self):
        """The phase is global, so letting the second press through would have it poll the first
        install's state and report that success as its own."""
        self.addCleanup(cliinstall.reset)
        cliinstall._set('installing', 'claude', 'installing claude')
        r = c.post('/api/cli/install', json={'name': 'gemini'})
        self.assertEqual(r.status_code, 409)
        self.assertIn('claude', r.json()['detail'])
        self.assertEqual(cliinstall.state()['name'], 'claude')


class DetectTests(unittest.TestCase):
    def test_a_machine_with_no_cli_still_gets_a_row_to_press(self):
        """detect() used to drop everything it could not find, so the one owner who most needs the
        button - the one with nothing installed - saw an empty list and a dead end."""
        with mock.patch.object(clis.shutil, 'which', return_value=None):
            rows = clis.detect(None)
        by = {r['name']: r for r in rows}
        self.assertIn('claude', by)
        self.assertFalse(by['claude']['installed'])
        self.assertTrue(by['claude']['installable'])
        self.assertEqual(by['claude']['install'], 'claude')

    def test_a_profile_running_a_cli_marks_that_tool_configured_and_is_no_row_of_its_own(self):
        """A profile is instructions on a brain, never a CLI: `coding` running claude makes the claude row `configured` -
        and only the tool itself is listed, wearing the recipe it installs."""
        class Store:
            def list_agents(self): return [{'Name': 'coding', 'Config': '{"cmd": "claude"}'}]
        with mock.patch.object(clis.shutil, 'which', return_value=None):
            by = {r['name']: r for r in clis.detect(Store())}
        self.assertNotIn('coding', by)
        self.assertTrue(by['claude']['configured']); self.assertFalse(by['codex']['configured'])
        self.assertEqual(by['claude']['install'], 'claude')
        self.assertIn(by['claude']['install'], cliinstall.RECIPES)

    def test_a_profile_pointing_at_something_unknown_adds_no_row_and_configures_nothing(self):
        class Store:
            def list_agents(self): return [{'Name': 'mine', 'Config': '{"cmd": "my-own-wrapper"}'}]
        with mock.patch.object(clis.shutil, 'which', return_value=None):
            rows = clis.detect(Store())
        self.assertNotIn('mine', {r['name'] for r in rows})
        self.assertFalse(any(r['configured'] for r in rows))

    def test_what_is_installed_is_still_reported_as_installed(self):
        # `path=` because detection asks twice now: this process's PATH, then the live one a CLI
        # installed after Taskuary started resolves on (clis.which). Answering None to the second
        # call keeps this double saying exactly what it always said - only claude is here.
        found = lambda cmd, path=None: '/usr/bin/claude' if (cmd == 'claude' and path is None) else None
        with mock.patch.object(clis.shutil, 'which', side_effect=found):
            by = {r['name']: r for r in clis.detect(None)}
        self.assertTrue(by['claude']['installed'])
        self.assertEqual(by['claude']['path'], '/usr/bin/claude')


if __name__ == '__main__':
    unittest.main()


@pytest.mark.skipif(os.name != 'nt', reason='PowerShell installers are the Windows road')
def test_a_vendor_script_served_as_bytes_is_run_as_its_text(tmp_path):
    """Qwen's installer on a clean runner, 2026-12-21: its host serves the .ps1 as octet-stream, Invoke-WebRequest handed back bytes, and the
    parse read them as numbers - "Unexpected token '101'" - so a PC without Node had no way to install it. Bytes are read as their UTF-8 text."""
    import http.server, threading
    from taskuary import cliinstall
    body = '\ufeffWrite-Output "installed-ok"\n'.encode('utf-8')
    class H(http.server.BaseHTTPRequestHandler):
        def do_GET(self):
            self.send_response(200); self.send_header('Content-Type', 'application/octet-stream'); self.send_header('Content-Length', str(len(body)))
            self.end_headers(); self.wfile.write(body)
        def log_message(self, *a): pass
    srv = http.server.HTTPServer(('127.0.0.1', 0), H); threading.Thread(target=srv.serve_forever, daemon=True).start()
    try:
        cmd = cliinstall.powershell_installer(f'http://127.0.0.1:{srv.server_port}/install.ps1')
        p = RealPopen(['powershell', '-NoProfile', '-ExecutionPolicy', 'Bypass', '-Command', cmd], stdout=PIPE, stderr=PIPE, text=True)
        out, err = p.communicate(timeout=60)
    finally: srv.shutdown()
    assert p.returncode == 0, err
    assert out.strip() == 'installed-ok'
