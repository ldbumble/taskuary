"""Update in place (update.py). The data folder is never touched - an update is only a program
swap - and nothing here may ever run a half-downloaded file or fire on a version it could not
parse. The installer cannot be run here, so the pieces are tested one by one and the batch is read
like a program.
"""
import os, sys, tempfile, unittest
from pathlib import Path, PureWindowsPath
from unittest import mock

from taskuary import update


class Versions(unittest.TestCase):
    def test_newer_compares_dotted_ints_of_any_depth(self):
        self.assertTrue(update.newer('0.3.2.6', '0.3.2.5'))
        self.assertTrue(update.newer('0.4', '0.3.2.5'))          # shorter but larger
        self.assertTrue(update.newer('1.0.0', '0.99.99'))
        self.assertFalse(update.newer('0.3.2.5', '0.3.2.5'))
        self.assertFalse(update.newer('0.3.2.4', '0.3.2.5'))
        self.assertFalse(update.newer('0.3.2', '0.3.2.0'))         # padding, not lexical

    def test_a_string_it_cannot_read_is_never_newer(self):
        self.assertFalse(update.newer('', '0.3.2.5'))
        self.assertFalse(update.newer('latest', '0.3.2.5'))
        self.assertFalse(update.newer('0.3.2.6', ''))


class Checking(unittest.TestCase):
    def setUp(self): update._cache.update({'at': 0.0, 'result': None})

    def _resp(self, j, code=200):
        r = mock.Mock(status_code=code)
        r.json.return_value = j
        r.raise_for_status = mock.Mock(side_effect=None if code == 200 else RuntimeError('boom'))
        return r

    def test_reads_the_release_tag_and_the_installer_asset_whichever_road(self):
        """The one-file exe takes the installer too (the owner, 2026-11-02: the download is only the installer) - never Taskuary.exe."""
        j = {'tag_name': 'v9.9.9', 'html_url': 'https://github.com/x/releases/tag/v9.9.9',
             'assets': [{'name': 'taskuary-9.9.9.whl', 'browser_download_url': 'w'},
                        {'name': 'Taskuary.exe', 'browser_download_url': 'https://dl/Taskuary.exe'},
                        {'name': 'TaskuarySetup.exe', 'browser_download_url': 'https://dl/TaskuarySetup.exe'}]}
        for road in ('exe', 'setup'):
            update._cache.update({'at': 0.0, 'result': None})
            with mock.patch.object(update.requests, 'get', return_value=self._resp(j)), mock.patch.object(update, 'how', return_value=road):
                self.assertEqual(update.check(force=True)['url'], 'https://dl/TaskuarySetup.exe')
        with mock.patch.object(update.requests, 'get', return_value=self._resp(j)):
            out = update.check(force=True)
        self.assertEqual((out['latest'], out['newer']), ('9.9.9', True))
        self.assertEqual(out['current'], update.__version__)
        self.assertIn(out['how'], ('exe', 'pip', 'source'))
        self.assertIsNone(out['error'])

    def test_no_installer_asset_falls_back_to_the_fixed_latest_url(self):
        j = {'tag_name': 'v9.9.9', 'assets': []}
        with mock.patch.object(update.requests, 'get', return_value=self._resp(j)):
            self.assertEqual(update.check(force=True)['url'], update.SETUP_URL)
        self.assertTrue(update.SETUP_URL.endswith('/releases/latest/download/TaskuarySetup.exe'))

    def test_github_unreachable_is_an_answer_not_an_exception(self):
        with mock.patch.object(update.requests, 'get', side_effect=OSError('[Errno 11001] getaddrinfo failed')):
            out = update.check(force=True)
        self.assertFalse(out['newer']); self.assertIsNone(out['latest'])
        # said in words with a next step, never the exception's own text
        self.assertIn("Couldn't reach the release page", out['error']); self.assertNotIn('Errno', out['error'])

    def test_the_answer_is_cached_between_pill_polls(self):
        j = {'tag_name': 'v9.9.9', 'assets': []}
        with mock.patch.object(update.requests, 'get', return_value=self._resp(j)) as get:
            update.check(force=True); update.check(); update.check()
        self.assertEqual(get.call_count, 1)


# The one-file exe's road: the installer, pointed at this user's install. Windows path semantics even on Linux/macOS CI.
SETUP_EXE, ONE_FILE, HOME = (PureWindowsPath(r'C:\h\update\TaskuarySetup.exe'), PureWindowsPath(r'C:\Users\a\Downloads\Taskuary.exe'),
                             PureWindowsPath(r'C:\Users\a\AppData\Local\Programs\Taskuary'))
def migrate(args=(), also=()): return update.setup_script(SETUP_EXE, ONE_FILE, 4242, list(args), also=also, into=HOME)


class TheMacApp(unittest.TestCase):
    def test_its_update_is_the_disk_image_for_its_own_chip(self):
        with mock.patch.object(update, 'how', return_value='mac'), mock.patch.object(update.requests, 'get') as get, mock.patch.object(update.platform, 'machine', return_value='arm64'):
            get.return_value.json.return_value = {'tag_name': 'v99.0', 'assets': [{'name': n, 'browser_download_url': f'https://x.example/{n}'} for n in (update.SETUP, 'Taskuary-Mac-Intel.dmg', 'Taskuary-Mac-Apple.dmg')]}
            self.assertEqual(update.check(force=True)['url'], 'https://x.example/Taskuary-Mac-Apple.dmg')

    def test_the_old_app_moves_only_once_the_new_one_is_whole_beside_it_and_one_is_always_opened(self):
        s = update.mac_script('/h/a b.dmg', '/Applications/Taskuary.app', 42)
        self.assertIn("'/h/a b.dmg'", s, 'a path with a space is one word'); self.assertLess(s.index('ditto'), s.index('mv /Applications/Taskuary.app /Applications/Taskuary.app.old'))
        self.assertIn('mv /Applications/Taskuary.app.old /Applications/Taskuary.app', s, 'put back if the last step fails'); self.assertEqual(s.strip().splitlines()[-1], 'open /Applications/Taskuary.app')

    def test_a_page_in_place_of_the_disk_image_is_never_installed(self):
        import tempfile
        from pathlib import Path
        for body, ok in ((b'<html>' * 200, False), (b'x' * 1000 + b'koly' + b'\0' * 508, True)):
            with tempfile.TemporaryDirectory() as d, mock.patch.object(update.requests, 'get') as get:
                r = get.return_value.__enter__.return_value; r.headers = {}; r.iter_content.return_value = [body]; p = Path(d) / 'T.dmg'
                if ok: self.assertEqual(update._download('u', p), len(body))
                else:
                    with self.assertRaisesRegex(RuntimeError, 'not a Mac disk image'): update._download('u', p)


class TheMigrationScript(unittest.TestCase):
    def test_it_waits_installs_for_this_user_into_the_install_starts_it_and_removes_the_one_file_exe(self):
        s = migrate(['--port', '7787', '--debug'])
        self.assertIn('PID eq 4242', s)                                  # waits for THIS process to go
        self.assertIn(r'start "" /wait "C:\h\update\TaskuarySetup.exe" /VERYSILENT /SUPPRESSMSGBOXES /NORESTART', s)
        self.assertIn('/CURRENTUSER', s); self.assertNotIn('/ALLUSERS', s)
        self.assertIn(r'/DIR="C:\Users\a\AppData\Local\Programs\Taskuary"', s)
        ok = s.split('goto failed', 1)[1].split(':failed', 1)[0]
        self.assertIn(r'start "" /D "C:\Users\a\AppData\Local\Programs\Taskuary" "C:\Users\a\AppData\Local\Programs\Taskuary\Taskuary.exe" "--port" "7787" "--debug"', ok)
        self.assertLess(ok.find('start "" /D'), ok.find(r'del /F /Q "C:\Users\a\Downloads\Taskuary.exe"'))   # the new one runs before the old goes
        self.assertIn('del "%~f0"', s)                                   # leaves nothing behind
        self.assertIn('taskuary-update.log', s)                         # the other machine leaves a verdict
        self.assertTrue(s.endswith('\r\n'))                              # batch wants CRLF

    def test_a_failed_install_starts_the_old_program_and_removes_nothing(self):
        s = migrate()
        self.assertLess(s.find('/VERYSILENT'), s.find('if not "%code%"=="0" goto failed'))
        self.assertIn(r'if not exist "C:\Users\a\AppData\Local\Programs\Taskuary\Taskuary.exe" goto failed', s)
        failed = s.split(':failed', 1)[1].split(':stuck', 1)[0]
        self.assertIn(r'start "" /D "C:\Users\a\Downloads" "C:\Users\a\Downloads\Taskuary.exe"', failed)
        self.assertNotIn('del /F', failed)

    def test_an_installed_app_is_never_deleted_as_the_one_file_exe(self):
        s = update.setup_script(SETUP_EXE, HOME / 'Taskuary.exe', 1, [], into=HOME)
        self.assertNotIn('del /F', s)
        self.assertNotIn('del /F', update.setup_script(SETUP_EXE, HOME / 'Taskuary.exe', 1, []))

    def test_it_also_waits_for_the_bootloader_that_holds_the_exe(self):
        s = migrate(also=[77])
        self.assertTrue(s.index('PID eq 4242') < s.index('PID eq 77') < s.index('/VERYSILENT')); self.assertIn('find " 77 "', s)

    def test_the_install_folder_is_the_one_inno_setup_recorded_else_its_default(self):
        with mock.patch.dict(os.environ, {'LOCALAPPDATA': r'C:\Users\a\AppData\Local'}):
            if os.name != 'nt': self.assertEqual(update.install_dir().name, 'Taskuary'); return
            import winreg
            k = mock.MagicMock(); k.__enter__.return_value = k
            with mock.patch.object(winreg, 'OpenKey', return_value=k) as op, mock.patch.object(winreg, 'QueryValueEx', return_value=('D:\\Apps\\Taskuary\\', 1)):
                self.assertEqual(update.install_dir(), Path(r'D:\Apps\Taskuary'))
            self.assertIn(update.APP_ID + '_is1', op.call_args[0][1])
            with mock.patch.object(winreg, 'OpenKey', side_effect=FileNotFoundError):
                self.assertEqual(update.install_dir(), Path(r'C:\Users\a\AppData\Local\Programs\Taskuary'))

    def test_every_relaunch_is_a_fresh_program_not_the_old_ones_child(self):
        """The helper inherits the old exe's environment, and the new exe sits at the SAME path. Since
        PyInstaller 6.9 that makes its bootloader think it is the old process's own child: it skips
        unpacking and loads python312.dll from the old _MEI folder - which went when the old process
        exited. "Failed to load Python DLL ... _MEIxxxx\\python312.dll" on the first run after Update."""
        s = migrate()
        reset = s.find('set "PYINSTALLER_RESET_ENVIRONMENT=1"')
        self.assertGreater(reset, -1)
        self.assertLess(reset, s.find('start "'))                      # before ALL three relaunches

    def test_no_arguments_leaves_no_trailing_space(self):
        s = update.setup_script(Path('S.exe'), Path('T.exe'), 1, [])
        self.assertIn('start "" /D "." "T.exe"\r\n', s)

    @unittest.skipUnless(os.name == 'nt', 'Windows creation flags')
    def test_the_helper_breaks_out_of_a_parent_job_and_has_no_inherited_handles(self):
        with mock.patch.object(update.subprocess, 'Popen') as pop:
            update._launch_swap(Path(r'C:\Apps\taskuary-update.cmd'), Path(r'C:\Apps'))
        argv = pop.call_args.args[0]
        kw = pop.call_args.kwargs
        self.assertEqual(argv[1:4], ['/d', '/c', 'call'])
        self.assertEqual(argv[4], r'C:\Apps\taskuary-update.cmd')
        self.assertTrue(kw['creationflags'] & getattr(update.subprocess, 'CREATE_BREAKAWAY_FROM_JOB', 0x01000000))
        self.assertIs(kw['stdin'], update.subprocess.DEVNULL)
        self.assertIs(kw['stdout'], update.subprocess.DEVNULL)
        self.assertIs(kw['stderr'], update.subprocess.DEVNULL)

    @unittest.skipUnless(os.name == 'nt', 'Windows creation flags')
    def test_a_locked_down_job_falls_back_to_an_ordinary_detached_helper(self):
        denied = OSError('job does not allow breakaway'); denied.winerror = 5
        with mock.patch.object(update.subprocess, 'Popen', side_effect=[denied, mock.Mock()]) as pop:
            update._launch_swap(Path(r'C:\Apps\taskuary-update.cmd'), Path(r'C:\Apps'))
        self.assertEqual(pop.call_count, 2)
        first, second = (call.kwargs['creationflags'] for call in pop.call_args_list)
        self.assertTrue(first & 0x01000000)
        self.assertFalse(second & 0x01000000)


class Downloading(unittest.TestCase):
    def _stream(self, chunks, total=None):
        r = mock.MagicMock()
        r.__enter__.return_value = r
        r.raise_for_status = mock.Mock()
        r.headers = {'Content-Length': str(total if total is not None else sum(map(len, chunks)))}
        r.iter_content.return_value = iter(chunks)
        return r

    def test_a_real_exe_is_kept_and_its_size_reported(self):
        d = Path(tempfile.mkdtemp()) / 'new.exe'
        with mock.patch.object(update.requests, 'get', return_value=self._stream([b'MZ' + b'x' * 10])):
            self.assertEqual(update._download('u', d), 12)
        self.assertTrue(d.is_file())

    def test_a_short_download_is_deleted_not_swapped_in(self):
        d = Path(tempfile.mkdtemp()) / 'new.exe'
        with mock.patch.object(update.requests, 'get', return_value=self._stream([b'MZ' + b'x' * 5], total=100)):
            with self.assertRaises(RuntimeError) as e: update._download('u', d)
        self.assertIn('stopped short', str(e.exception)); self.assertFalse(d.exists())

    def test_an_html_error_page_is_not_a_program(self):
        d = Path(tempfile.mkdtemp()) / 'new.exe'
        with mock.patch.object(update.requests, 'get', return_value=self._stream([b'<html>not found</html>'])):
            with self.assertRaises(RuntimeError) as e: update._download('u', d)
        self.assertIn('not a Windows program', str(e.exception)); self.assertFalse(d.exists())


class Applying(unittest.TestCase):
    def setUp(self): update._cache.update({'at': 0.0, 'result': None})

    def test_a_source_checkout_is_told_to_pull_not_swapped(self):
        with mock.patch.object(update, 'how', return_value='source'):
            with self.assertRaises(RuntimeError) as e: update.apply()
        self.assertIn('git pull', str(e.exception))

    def test_nothing_newer_refuses(self):
        with mock.patch.object(update, 'how', return_value='exe'), \
             mock.patch.object(update, 'check', return_value={'newer': False, 'error': None}):
            with self.assertRaises(RuntimeError) as e: update.apply()
        self.assertIn('already on the latest', str(e.exception))

    def test_the_exe_road_downloads_the_installer_writes_the_script_and_detaches_it(self):
        d = Path(tempfile.mkdtemp()).resolve(); fake_exe = d / 'Taskuary.exe'; fake_exe.write_bytes(b'MZold')   # resolve: Windows short names
        with mock.patch.object(update, 'how', return_value='exe'), \
             mock.patch.object(update, 'check', return_value={'newer': True, 'error': None, 'url': 'https://dl/T.exe'}), \
             mock.patch.object(update.sys, 'executable', str(fake_exe)), \
             mock.patch.object(update.sys, 'argv', ['Taskuary.exe', '--port', '7787']), \
             mock.patch.object(update, 'install_dir', return_value=d / 'Programs' / 'Taskuary'), \
             mock.patch.object(update, '_download', return_value=1234) as dl, \
             mock.patch.object(update, '_launch_swap') as launch:
            out = update.apply()
        self.assertEqual(out, {'how': 'exe', 'downloaded': 1234, 'restarting': True})
        # NOT beside the old one any more: a fresh .exe appearing next to the program is what
        # Controlled Folder Access and antivirus stop, and for a downloaded single file that
        # folder is Downloads (update.staging)
        stage = update.staging()
        self.assertEqual(dl.call_args[0][:2], ('https://dl/T.exe', stage / 'TaskuarySetup.exe'))
        self.assertEqual(sorted(p.name for p in d.iterdir()), ['Taskuary.exe'])
        script = stage / 'taskuary-update.cmd'
        self.assertTrue(script.is_file())
        body = script.read_text(encoding='utf-8')
        self.assertIn(f'PID eq {os.getpid()}', body); self.assertIn('"--port" "7787"', body)
        self.assertIn(f'/CURRENTUSER /DIR="{d / "Programs" / "Taskuary"}"', body); self.assertIn(f'del /F /Q "{fake_exe}"', body)
        launch.assert_called_once_with(script, stage)

    def test_the_pip_road_upgrades_then_relaunches_the_same_command_line(self):
        ok = mock.Mock(returncode=0, stdout='Successfully installed taskuary-9.9.9', stderr='')
        with mock.patch.object(update, 'how', return_value='pip'), \
             mock.patch.object(update, 'check', return_value={'newer': True, 'error': None}), \
             mock.patch('taskuary.spawn.run', return_value=ok) as run, \
             mock.patch('taskuary.spawn.popen') as pop:
            out = update.apply()
        self.assertTrue(out['restarting'])
        self.assertEqual(run.call_args[0][0][:5], [sys.executable, '-m', 'pip', 'install', '-U'])
        self.assertEqual(pop.call_args[0][0], [sys.executable, *sys.argv])

    def test_a_failed_pip_says_why_and_does_not_relaunch(self):
        bad = mock.Mock(returncode=1, stdout='', stderr='ERROR: No matching distribution')
        with mock.patch.object(update, 'how', return_value='pip'), \
             mock.patch.object(update, 'check', return_value={'newer': True, 'error': None}), \
             mock.patch('taskuary.spawn.run', return_value=bad), \
             mock.patch('taskuary.spawn.popen') as pop:
            with self.assertRaises(RuntimeError) as e: update.apply()
        self.assertIn('No matching distribution', str(e.exception)); pop.assert_not_called()


class OverTheApi(unittest.TestCase):
    def test_check_is_readable_and_apply_is_the_owners(self):
        from fastapi.testclient import TestClient
        from taskuary import guard, server
        c = TestClient(server.app)
        with mock.patch.object(update, 'check', return_value={'current': '1', 'latest': '2', 'newer': True, 'how': 'pip', 'error': None, 'url': None, 'notes': None}):
            self.assertTrue(c.get('/api/update').json()['newer'])
        self.assertTrue(guard.denied('POST', '/api/update'))
        self.assertFalse(guard.denied('GET', '/api/update'))
        # a refusal is a 422 with the reason, and the process is NOT told to exit
        with mock.patch.object(update, 'ready', side_effect=RuntimeError('this is a source checkout - git pull')), \
             mock.patch.object(update, 'exit_soon') as bye:
            r = c.post('/api/update', json={})
        self.assertEqual(r.status_code, 422); self.assertIn('git pull', r.json()['detail']); bye.assert_not_called()
        # a real swap answers first, then exits - with nothing running, at once
        with mock.patch.object(update, 'ready', return_value={'newer': True, 'url': 'u'}), \
             mock.patch('taskuary.awake.running', return_value=''), \
             mock.patch.object(update, 'apply', return_value={'how': 'exe', 'downloaded': 5, 'restarting': True}), \
             mock.patch.object(update, 'exit_soon') as bye:
            r = c.post('/api/update', json={})
        self.assertTrue(r.json()['restarting']); bye.assert_called_once()


if __name__ == '__main__':
    unittest.main()


class TheHelperDoesNotStrandTheOwner(unittest.TestCase):
    """Alex, 2026-09-15, on a machine running the packaged build: pressed Update, the app never came
    back, and a console window sat there showing `find "10592"` - the wait loop, spinning on a PID
    that never went. Closing that window is what finally let the app reopen.

    Three defects, each wrong on its own:
      * the helper is asked for NO window and gets one anyway;
      * its one-second sleep cannot run at all where it runs;
      * and the wait is unbounded, so a process that never exits means no app, forever.
    """

    def test_the_wait_is_bounded_so_a_process_that_never_exits_still_gives_the_app_back(self):
        s = migrate()
        self.assertIn('goto stuck', s)                    # the loop has a way out that is not the PID
        self.assertIn(':stuck', s)
        # and giving up must still leave a running program - the old one, which is known good
        stuck = s.split(':stuck', 1)[1]
        self.assertIn(r'start "" /D "C:\Users\a\Downloads" "C:\Users\a\Downloads\Taskuary.exe"', stuck); self.assertNotIn('/VERYSILENT', stuck)

    def test_it_does_not_sleep_with_a_command_that_refuses_redirected_stdin(self):
        """_launch_swap passes stdin=DEVNULL, and `timeout` answers redirected stdin with
        "ERROR: Input redirection is not supported" - so the poll never slept, it spun."""
        s = migrate()
        self.assertNotIn('timeout /t', s)
        self.assertIn('ping -n', s)                       # works with no console and no stdin

    @unittest.skipUnless(os.name == 'nt', 'Windows creation flags')
    def test_the_helper_gets_no_console_of_its_own(self):
        """CREATE_NO_WINDOW is IGNORED when DETACHED_PROCESS is set: the child then has no console,
        cmd.exe allocates one for itself, and Windows 11 hands it to Windows Terminal - which is the
        window the owner saw. CREATE_NO_WINDOW alone is what actually hides it."""
        with mock.patch.object(update.subprocess, 'Popen') as pop:
            update._launch_swap(Path(r'C:\Apps\taskuary-update.cmd'), Path(r'C:\Apps'))
        flags = pop.call_args.kwargs['creationflags']
        self.assertTrue(flags & update.subprocess.CREATE_NO_WINDOW)
        self.assertFalse(flags & update.subprocess.DETACHED_PROCESS)

    def test_the_process_still_exits_when_the_audit_row_cannot_be_written(self):
        """The helper is already running by the time apply() returns - it was started inside
        _apply_exe. So ANYTHING that throws between that and the exit strands it: it waits on a PID
        that now never goes, and the owner is left with no app and a console. The audit row is one
        such thing; an 89MB SQLite under load answers 'database is locked' often enough."""
        from taskuary import server
        with mock.patch.object(update, 'ready', return_value={'newer': True, 'url': 'u'}), \
             mock.patch('taskuary.awake.running', return_value=''), \
             mock.patch.object(update, 'apply', return_value={'how': 'exe', 'restarting': True}), \
             mock.patch.object(server.store, 'audit', side_effect=RuntimeError('database is locked')), \
             mock.patch.object(update, 'exit_soon') as bye:
            server.update_apply()
        bye.assert_called_once()
