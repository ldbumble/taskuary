"""TaskuarySetup.exe (installer/taskuary.iss): the one-folder build it installs, and the update road that runs the next installer."""
import os, tempfile, unittest
from pathlib import Path, PureWindowsPath as P
from unittest import mock

from taskuary import spawn, unpack, update

ROOT = Path(__file__).resolve().parent.parent


class OneFolder(unittest.TestCase):
    def test_the_installed_build_is_told_from_the_one_file_exe(self):
        app = os.path.realpath(tempfile.mkdtemp())
        with mock.patch.object(spawn.sys, 'frozen', True, create=True), mock.patch.object(spawn.sys, 'executable', os.path.join(app, 'Taskuary.exe')):
            with mock.patch.object(spawn.sys, '_MEIPASS', os.path.join(app, '_internal'), create=True): self.assertTrue(spawn.onedir())
            with mock.patch.object(spawn.sys, '_MEIPASS', os.path.join(tempfile.gettempdir(), '_MEI1234'), create=True): self.assertFalse(spawn.onedir())
        self.assertFalse(spawn.onedir(), 'not frozen')

    def test_installed_it_never_ends_a_parent_taskuary_or_sweeps_temp(self):
        """In the folder build a Taskuary.exe parent is the main app that started a view - ending it as a 'bootloader' would close the app."""
        with mock.patch.object(spawn, 'meipass', return_value=r'C:\Apps\Taskuary\_internal'), mock.patch.object(spawn, 'onedir', return_value=True), \
             mock.patch.object(unpack, '_image') as img:
            self.assertEqual(unpack.bootloader(), 0); self.assertEqual(unpack.sweep_stale(), [])
        img.assert_not_called()

    def test_the_road_is_setup(self):
        with mock.patch.object(update.sys, 'frozen', True, create=True), mock.patch.object(spawn, 'onedir', return_value=True):
            self.assertEqual(update.how(), 'setup')
        with mock.patch.object(update.sys, 'frozen', True, create=True), mock.patch.object(spawn, 'onedir', return_value=False):
            self.assertEqual(update.how(), 'exe')


class TheSetupRoad(unittest.TestCase):
    def setUp(self): update._cache.update({'at': 0.0, 'result': None})

    def test_an_installed_app_takes_the_installer_asset_not_the_exe(self):
        j = {'tag_name': 'v9.9.9', 'assets': [{'name': 'Taskuary.exe', 'browser_download_url': 'https://dl/Taskuary.exe'},
                                              {'name': 'TaskuarySetup.exe', 'browser_download_url': 'https://dl/TaskuarySetup.exe'}]}
        r = mock.Mock(); r.json.return_value = j; r.raise_for_status = mock.Mock()
        with mock.patch.object(update.requests, 'get', return_value=r), mock.patch.object(update, 'how', return_value='setup'):
            self.assertEqual(update.check(force=True)['url'], 'https://dl/TaskuarySetup.exe')
        r.json.return_value = {'tag_name': 'v9.9.9', 'assets': []}
        with mock.patch.object(update.requests, 'get', return_value=r), mock.patch.object(update, 'how', return_value='setup'):
            self.assertEqual(update.check(force=True)['url'], update.SETUP_URL)

    def test_the_script_waits_installs_quietly_then_starts_the_app_itself(self):
        s = update.setup_script(P(r'C:\h\update\TaskuarySetup.exe'), P(r'C:\Users\a\AppData\Local\Programs\Taskuary\Taskuary.exe'), 4242, ['--port', '7787'])
        wait, run, start = s.find('PID eq 4242'), s.find('/VERYSILENT'), s.find('start "" /D')
        self.assertTrue(0 < wait < run < start, 'wait for us, then install, then start')
        self.assertIn(r'start "" /wait "C:\h\update\TaskuarySetup.exe"', s)
        self.assertIn('/CURRENTUSER', s); self.assertNotIn('/ALLUSERS', s)
        self.assertIn(r'"C:\Users\a\AppData\Local\Programs\Taskuary\Taskuary.exe" "--port" "7787"', s)
        self.assertIn('PYINSTALLER_RESET_ENVIRONMENT=1', s)
        self.assertIn('/ALLUSERS', update.setup_script(P(r'C:\x\S.exe'), P(r'C:\Program Files\Taskuary\Taskuary.exe'), 1, [], all_users=True))

    def test_what_still_runs_from_the_install_folder_is_ended_before_the_installer(self):
        """TQ-1397: a view of the app (a second Taskuary.exe) outlived our PID by seconds; the installer found it holding the files and
        aborted (code 5), so every Update reopened the old version. The helper now clears the install folder - and only that folder."""
        s = update.setup_script(P(r'C:\h\update\S.exe'), P(r'C:\Users\a\AppData\Local\Programs\Taskuary\Taskuary.exe'), 4242, [])
        free = next(l for l in s.splitlines() if 'Stop-Process' in l)
        self.assertTrue(s.find('PID eq 4242') < s.find(free) < s.find('/VERYSILENT'), 'our PID gone, then the folder freed, then install')
        self.assertIn(r"StartsWith('C:\Users\a\AppData\Local\Programs\Taskuary\'", free); self.assertIn('Wait-Process', free)
        self.assertNotIn('%', free.split('>>')[0], 'a % in the PowerShell would be eaten by cmd')
        # the one-file road: its exe sits in Downloads, which is never swept - the install it moves into is
        mv = update.setup_script(P(r'C:\h\S.exe'), P(r'C:\Users\a\Downloads\Taskuary.exe'), 1, [], into=P(r'C:\P\Taskuary'))
        free = next(l for l in mv.splitlines() if 'Stop-Process' in l)
        self.assertIn(r"'C:\P\Taskuary\'", free); self.assertNotIn('Downloads', free)

    def test_a_failed_install_is_said_on_the_card_while_the_old_version_runs(self):
        log = update.staging() / 'taskuary-update.log'
        log.write_text('update helper (installer) started\nERROR: the install did not finish (installer code 5) - x\n'
                       'FAILED: the installer stopped with code 5\n', encoding='utf-8')
        r = mock.Mock(); r.json.return_value = {'tag_name': 'v9.9.9', 'assets': []}; r.raise_for_status = mock.Mock()
        try:
            with mock.patch.object(update.requests, 'get', return_value=r), mock.patch.object(update, 'how', return_value='setup'):
                out = update.check(force=True)
                self.assertIn('stopped with code 5', out['failed']); self.assertTrue(out['newer'] and not out['error'], 'the button stays lit')
                r.json.return_value = {'tag_name': 'v0.0.1', 'assets': []}
                self.assertEqual(update.check(force=True)['failed'], '', 'on the new version an old failure is history')
            log.write_text('update helper (installer) started\nstarting the app\n', encoding='utf-8')
            self.assertEqual(update.last_failure(), '')
        finally: log.unlink(missing_ok=True)

    def test_program_files_is_an_all_users_install(self):
        with mock.patch.dict(os.environ, {'ProgramFiles': r'C:\Program Files', 'ProgramFiles(x86)': r'C:\Program Files (x86)'}):
            if os.name == 'nt':
                self.assertTrue(update.for_all_users(r'C:\Program Files\Taskuary\Taskuary.exe'))
            self.assertFalse(update.for_all_users(os.path.join(tempfile.gettempdir(), 'Programs', 'Taskuary', 'Taskuary.exe')))

    def test_apply_downloads_the_installer_to_the_data_folder_and_hands_over(self):
        d = Path(tempfile.mkdtemp()).resolve(); exe = d / 'Taskuary.exe'; exe.write_bytes(b'MZ')
        with mock.patch.object(update, 'how', return_value='setup'), \
             mock.patch.object(update, 'check', return_value={'newer': True, 'error': None, 'url': 'https://dl/S.exe'}), \
             mock.patch.object(update.sys, 'executable', str(exe)), mock.patch.object(update.sys, 'argv', ['Taskuary.exe']), \
             mock.patch.object(update, '_download', return_value=99) as dl, mock.patch.object(update, '_launch_swap') as launch:
            out = update.apply()
        self.assertEqual(out, {'how': 'setup', 'downloaded': 99, 'restarting': True})
        stage = update.staging()
        self.assertEqual(dl.call_args[0][:2], ('https://dl/S.exe', stage / 'TaskuarySetup.exe'))
        self.assertIn('/VERYSILENT', (stage / 'taskuary-update.cmd').read_text(encoding='utf-8'))
        launch.assert_called_once_with(stage / 'taskuary-update.cmd', stage)


class AnUpdateNeverLeavesABrokenApp(unittest.TestCase):
    """2026-12-04, twice on one machine: the installer ran while Taskuary still ran from the install folder (a start seconds after the
    update's quit), deleted _internal, could not lay the new one down, and the next start had no python312.dll."""
    APP = P(r'C:\Users\a\AppData\Local\Programs\Taskuary')

    def script(self, **kw): return update.setup_script(P(r'C:\h\update\S.exe'), self.APP / 'Taskuary.exe', 4242, [], **kw)

    def test_every_process_under_the_folder_is_gone_before_the_installer_and_nothing_starts_until_it_ends(self):
        s = self.script(); lines = s.splitlines()
        held = next(i for i, l in enumerate(lines) if l.startswith('>') and 'taskuary-installing' in l)
        wait, free = lines.index('tasklist /FI "PID eq 4242" 2>nul | find " 4242 " >nul'), next(i for i, l in enumerate(lines) if 'Stop-Process' in l)
        run = next(i for i, l in enumerate(lines) if '/VERYSILENT' in l)
        self.assertTrue(held < wait < free < run, 'no start from now on; our PID gone; then everything under the folder; then install')
        self.assertIn(r"StartsWith('C:\Users\a\AppData\Local\Programs\Taskuary\'", lines[free])
        self.assertIn('start "" /wait', lines[run], 'the helper waits for the installer to finish')
        starts = [i for i, l in enumerate(lines) if l.startswith('start "" /D')]
        self.assertTrue(starts and all(i > run for i in starts), 'nothing starts Taskuary before the installer is done')
        for i in starts: self.assertIn('taskuary-installing', lines[i - 1], 'the hold is let go just before the app starts')

    def test_after_the_installer_the_app_is_checked_and_a_broken_one_is_installed_once_more_then_the_download_named(self):
        s = self.script(); lines = s.splitlines()
        code = lines.index('set "code=%errorlevel%"')
        dll = next(i for i, l in enumerate(lines) if 'python3*.dll' in l and 'goto broken' in l)
        self.assertIn(str(self.APP / '_internal' / 'python3*.dll'), lines[dll])
        self.assertTrue(code < dll < lines.index('if not "%code%"=="0" goto failed') < next(i for i, l in enumerate(lines) if l.startswith('start "" /D')),
                        'a broken app is never started, even after a failed install')
        broken = s.split(':broken', 1)[1].split(':failed', 1)[0]
        self.assertIn('if %tries% lss 2 goto install', broken); self.assertIn('FAILED:', broken)
        self.assertIn(f'start "" "{update.SETUP_URL}"', broken, 'the way past it is the installer download, not a DLL box')
        self.assertNotIn('start "" /D', broken)
        self.assertLess(s.index(':install'), s.index('Stop-Process'), 'a second run frees the folder again first')

    def test_a_one_file_exe_moving_in_that_failed_still_runs_from_where_it_is(self):
        s = update.setup_script(P(r'C:\h\S.exe'), P(r'C:\Users\a\Downloads\Taskuary.exe'), 1, [], into=P(r'C:\P\Taskuary'))
        self.assertIn(r'if not exist "C:\P\Taskuary\_internal\python3*.dll" goto failed', s)
        self.assertNotIn('goto broken', s)

    def test_while_the_helper_holds_it_a_start_leaves_at_once_and_a_stale_hold_never_locks_the_app_out(self):
        m = update.marker()
        try:
            m.write_text('x', encoding='utf-8')
            self.assertIn('being updated', update.installing())
            old = m.stat().st_mtime - update.INSTALLING_S - 5; os.utime(m, (old, old))
            self.assertEqual(update.installing(), '')
        finally: m.unlink(missing_ok=True)
        self.assertEqual(update.installing(), '')
        from taskuary import desktop
        with mock.patch.object(update, 'installing', return_value='Taskuary is being updated'), mock.patch.object(desktop, 'splash'), \
             mock.patch.object(desktop, 'start_server') as start, mock.patch.object(desktop.sys, 'argv', ['Taskuary.exe']):
            self.assertEqual(desktop.main(), 0)
        start.assert_not_called()

    def test_apply_holds_starts_from_the_moment_the_helper_is_handed_the_update(self):
        d = Path(tempfile.mkdtemp()).resolve(); exe = d / 'Taskuary.exe'; exe.write_bytes(b'MZ')
        seen = []
        with mock.patch.object(update, 'how', return_value='setup'), mock.patch.object(update.sys, 'executable', str(exe)), \
             mock.patch.object(update, '_download', return_value=1), mock.patch.object(update, '_launch_swap', side_effect=lambda *a: seen.append(update.installing())):
            update.apply(info={'newer': True, 'url': 'https://dl/S.exe'})
        try: self.assertTrue(seen[0], 'held before the helper starts')
        finally: update.marker().unlink(missing_ok=True)
        with mock.patch.object(update, 'how', return_value='setup'), mock.patch.object(update.sys, 'executable', str(exe)), \
             mock.patch.object(update, '_download', return_value=1), mock.patch.object(update, '_launch_swap', side_effect=OSError('no')):
            with self.assertRaises(OSError): update.apply(info={'newer': True, 'url': 'https://dl/S.exe'})
        self.assertEqual(update.installing(), '', 'a helper that never started holds nothing')


class TheInstallIsAtomic(unittest.TestCase):
    s = (ROOT / 'installer' / 'taskuary.iss').read_text(encoding='utf-8')

    def section(self, name): return self.s.split(f'[{name}]', 1)[1].split('\n[', 1)[0]

    def test_the_working_bundle_is_never_deleted_before_the_new_one_is_laid(self):
        deletes = [l for l in self.section('InstallDelete').splitlines() if l.startswith('Type:')]
        self.assertTrue(deletes)
        for l in deletes: self.assertNotRegex(l, r'Name: "\{app\}\\_internal"', 'the running build is never deleted first')
        self.assertNotIn(r'"{app}\Taskuary.exe"', self.section('InstallDelete'))
        files = [l for l in self.section('Files').splitlines() if l.startswith('Source:')]
        self.assertEqual(len(files), 1); self.assertIn(r'DestDir: "{app}\_update"', files[0], 'laid beside the running build')

    def test_it_swaps_in_only_a_whole_build_and_undoes_the_swap_on_a_refusal(self):
        code = self.s.split('[Code]', 1)[1]
        self.assertIn(r"FindFirst(Dir + '\_internal\python3*.dll'", code); self.assertIn('taskuary-files.txt', code)
        swap = code.split('function SwapIn', 1)[1]
        check, aside, into = swap.index('BundleMissing(Staged)'), swap.index(r"RenameFile(App + '\_internal', App + '\_internal.old')"), \
            swap.index(r"RenameFile(Staged + '\_internal', App + '\_internal')")
        self.assertTrue(check < aside < into, 'checked whole, then the old set aside, then the new moved in')
        self.assertGreaterEqual(swap.count(r"RenameFile(App + '\_internal.old', App + '\_internal')"), 3, 'every refusal puts the old back')
        self.assertLess(into, swap.index(r"DelTree(App + '\_internal.old'"), 'the old goes only once the new is in')
        self.assertIn('ssPostInstall', code); self.assertIn('GetCustomSetupExitCode', code)
        self.assertIn('Result := 9', code, 'a swap that did not happen is a failed install to the update helper')

    def test_the_uninstaller_still_finds_the_swapped_build(self):
        u = self.section('UninstallDelete')
        self.assertIn(r'"{app}\_internal"', u); self.assertIn(r'"{app}\Taskuary.exe"', u)

    def test_every_build_lists_its_files_before_the_installer_is_built(self):
        for wf in ('publish.yml', 'ci.yml'):
            s = (ROOT / '.github' / 'workflows' / wf).read_text(encoding='utf-8')
            self.assertLess(s.index('pyinstaller taskuary.spec --distpath dist/onedir'), s.index('installer/bundle_files.py dist/onedir/Taskuary'), wf)
            self.assertLess(s.index('installer/bundle_files.py dist/onedir/Taskuary'), s.index('& $iscc'), wf)

    def test_the_files_list_names_every_file_and_refuses_a_build_without_its_python(self):
        import importlib.util
        spec = importlib.util.spec_from_file_location('bundle_files', ROOT / 'installer' / 'bundle_files.py')
        bf = importlib.util.module_from_spec(spec); spec.loader.exec_module(bf)
        d = Path(tempfile.mkdtemp()); (d / '_internal' / 'lib').mkdir(parents=True)
        (d / 'Taskuary.exe').write_bytes(b'MZ'); (d / '_internal' / 'lib' / 'a.pyd').write_bytes(b'x')
        with self.assertRaises(SystemExit): bf.write(d)
        (d / '_internal' / 'python312.dll').write_bytes(b'x')
        out = bf.write(d)
        self.assertEqual(out.read_text(encoding='utf-8').split(), ['Taskuary.exe', r'_internal\lib\a.pyd', r'_internal\python312.dll'])
        self.assertNotIn(bf.NAME, bf.write(d).read_text(encoding='utf-8'), 'the list never names itself')


class TheInstallerScript(unittest.TestCase):
    s = (ROOT / 'installer' / 'taskuary.iss').read_text(encoding='utf-8')

    def test_it_installs_for_this_user_unless_asked_and_never_touches_the_data(self):
        self.assertIn('PrivilegesRequired=lowest', self.s)
        self.assertIn('PrivilegesRequiredOverridesAllowed=commandline', self.s)   # the update passes /CURRENTUSER or /ALLUSERS; nobody is asked
        # ...his data only ever by the uninstaller, as its window says before anything is touched (2026-12-21: an uninstall that left ~\.taskuary said
        # it removed everything; the owner, 2026-12-30: "just make unisntall remove everything like a normal company"), never by a silent one unasked
        before, un = self.s.split('procedure CurUninstallStepChanged', 1)
        self.assertNotIn('.taskuary', before.split('[Setup]', 1)[1])
        self.assertIn('Data.Checked := True', before); self.assertIn('if ShowModal = mrCancel then Abort', before)
        self.assertIn("{param:DELETEDATA|0}", before); self.assertIn('/SILENT /NORESTART /ASKED=1', before)
        # ...and while its window stands: Inno closes it before usPostUninstall, and the data went with nothing on screen (0.5.1.59's clean-machine run)
        self.assertIn("if DataGone then begin", un); self.assertLess(un.index("Gone(Home + '\\.taskuary');"), un.index('ProgressBar.Style := npbstNormal'))
        self.assertNotIn('CurUninstallStep = usPostUninstall', un)
        self.assertLess(un.index('CloseTaskuary()'), un.index('taskuary.uninstall'), 'Taskuary is closed first')
        self.assertNotIn('yourself', un, 'nothing is left for him to do by hand')

    def test_its_app_id_is_the_one_the_update_finds_the_install_by(self):
        """A reinstall over the install, and a one-file exe moving into it (update.install_dir), both hang on this one id."""
        self.assertIn('AppId={' + update.APP_ID + '\n', self.s.replace('\r\n', '\n'))
        self.assertIn('[InstallDelete]', self.s)       # an update over an install drops the last bundle first

    def test_it_packs_the_folder_the_spec_builds(self):
        self.assertIn(r'..\dist\onedir\Taskuary\*', self.s)

    def test_it_sets_the_wall_up_with_the_apps_own_set_up_after_the_swap_as_him_on_an_update_too(self):
        """The owner, 2026-12-06: "will you add the admin press in the install of setupTaskuary.exe of course?" - one step, the in-app Set up
        press's own code (sandboxsetup.main), run by the build just swapped in, as him (its key sealed for his account; the one admin prompt is
        its own ShellExecuteEx runas). On the update he pressed too, which runs /VERYSILENT (the owner, 2026-12-07: "when you update it should show it
        while updating of course"): quiet hides the wizard's pages, never the wall. The install itself stays for this user."""
        from taskuary import desktop, sandboxsetup
        code = self.s.split('[Code]', 1)[1]
        self.assertIn('PrivilegesRequired=lowest', self.s)
        wall = code.split('procedure SetUpWall', 1)[1].split('\nend;', 1)[0]
        self.assertNotIn('exit;', wall, 'a quiet update sets it up too')
        self.assertRegex(wall, r"ExecAsOriginalUser\(App \+ '\\Taskuary\.exe', '-m taskuary\.sandboxsetup', App, SW_HIDE, ewWaitUntilTerminated, Code\)")
        # ...and on a per-user install, his own lines read as it goes, on the bar (2026-12-21: the bar sat full while the wall went on)
        self.assertRegex(wall, r"ExecAndLogOutput\(App \+ '\\Taskuary\.exe', '-m taskuary\.sandboxsetup', App, SW_HIDE, ewWaitUntilTerminated, Code, @WallSaid\)")
        said = code.split('procedure WallSaid', 1)[1].split('\nend;', 1)[0]
        self.assertIn("'step '", said); self.assertIn("'progress '", said); self.assertIn('ProgressGauge', said)
        self.assertNotIn('runascurrentuser', self.s)
        post = code.split('procedure CurStepChanged', 1)[1]
        self.assertLess(post.index('SwapIn('), post.index('SetUpWall('), 'run by the build just swapped in')
        self.assertIn('SetUpWall', post.split("SwapError = ''", 1)[1].split('else', 1)[0], 'only once the swap went')
        self.assertEqual(self.s.count('SetUpWall('), 2, 'one step')
        self.assertIn('taskuary.sandboxsetup', desktop.RUNS)
        self.assertIn("'taskuary.sandboxsetup'", (ROOT / 'taskuary.spec').read_text(encoding='utf-8'), 'the frozen build carries the module it runs')
        # ...the step is the press's code, and asks nothing where the wall is up; a declined prompt leaves the install whole (exit 0)
        with mock.patch.object(sandboxsetup.sandbox, 'platform', return_value='win'), mock.patch.object(sandboxsetup.sandbox, 'why_not', return_value=''), \
             mock.patch.object(sandboxsetup, 'set_up') as up:
            self.assertEqual(sandboxsetup.main(), 0); up.assert_not_called()
        with mock.patch.object(sandboxsetup.sandbox, 'platform', return_value='win'), mock.patch.object(sandboxsetup.sandbox, 'why_not', return_value='not set up'), \
             mock.patch.object(sandboxsetup, 'set_up', return_value={'error': 'the admin prompt was declined'}) as up:
            self.assertEqual(sandboxsetup.main(), 0); up.assert_called_once_with()


class TheDownloadIsTheInstaller(unittest.TestCase):
    """The owner, 2026-11-02: "Website download should only be the installer." Taskuary.exe is still attached for old builds' updates."""
    def test_every_download_link_is_the_installer(self):
        pages = ['README.md', 'README.zh-CN.md', 'site/index.html', 'website/tools/build-docs.mjs', 'website/src/AssistantView.jsx',
                 *(str(p.relative_to(ROOT)) for p in (ROOT / 'docs' / 'site').glob('*.md'))]
        for f in pages:
            s = (ROOT / f).read_text(encoding='utf-8')
            self.assertNotIn('releases/latest/download/Taskuary.exe', s, f)
        for f in ('README.md', 'site/index.html', 'docs/site/start-here.md', 'website/tools/build-docs.mjs'):
            self.assertIn('releases/latest/download/TaskuarySetup.exe', (ROOT / f).read_text(encoding='utf-8'), f)

    def test_the_release_still_carries_the_one_file_exe_old_builds_update_from(self):
        s = (ROOT / '.github' / 'workflows' / 'publish.yml').read_text(encoding='utf-8')
        self.assertIn('dist/Taskuary.exe', s); self.assertIn('dist/TaskuarySetup.exe', s)
        self.assertIn('Get-AuthenticodeSignature dist\\TaskuarySetup.exe', s)


if __name__ == '__main__': unittest.main()
