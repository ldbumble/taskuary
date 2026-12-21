"""Nothing Taskuary starts may hold the one-file exe's unpack folder (%TEMP%\\_MEIxxxx), and what it owns is stopped
before it goes - or the bootloader shows "Failed to remove temporary directory" (after Update, 2026-10-22).

Frozen is faked: sys.frozen + sys._MEIPASS pointed at a temp folder, and the working directory moved INTO it, which
is the worst case - a child that inherits our cwd would then sit in the folder."""
import io, os, subprocess, sys, time
from pathlib import Path, PureWindowsPath
from unittest import mock

import pytest
from tests.waiting import until

from taskuary import spawn, unpack, update

REAL_POPEN = spawn.popen          # conftest swaps it for its process guard after import; these tests fake one level lower


class FakeProc:
    def __init__(self, *a, **kw):
        self.args, self.kw, self.pid, self.returncode = a, kw, 4242, None
        self.stdin, self.stdout, self.stderr = io.StringIO(), io.StringIO(''), io.StringIO('')
    def poll(self): return None
    def wait(self, timeout=None): return 0
    def kill(self): pass


@pytest.fixture
def frozen(tmp_path, monkeypatch):
    """A frozen exe whose unpack folder is <tmp>/_MEI1234 and whose cwd is inside it. Yields the folder;
    every Popen/run is captured in `frozen.calls` instead of run."""
    mei = tmp_path / '_MEI1234'; (mei / 'taskuary').mkdir(parents=True)
    monkeypatch.setattr(sys, 'frozen', True, raising=False)
    monkeypatch.setattr(sys, '_MEIPASS', str(mei), raising=False)
    monkeypatch.chdir(mei)
    monkeypatch.setenv('_PYI_APPLICATION_HOME_DIR', str(mei))
    monkeypatch.setenv('_PYI_ARCHIVE_FILE', r'C:\Apps\Taskuary.exe')
    monkeypatch.setenv('PATH', os.pathsep.join([str(mei), str(tmp_path / 'bin')]))
    calls = []
    def popen(*a, **kw): calls.append(kw); return FakeProc(*a, **kw)
    def run(*a, **kw): calls.append(kw); return subprocess.CompletedProcess(a[0] if a else kw.get('args'), 0, '', '')
    monkeypatch.setattr(subprocess, 'Popen', popen)
    monkeypatch.setattr(subprocess, 'run', run)
    monkeypatch.setattr(spawn, 'popen', REAL_POPEN)
    # the real DLL-directory switch is process-wide: count the calls instead of making them
    k = mock.Mock()
    monkeypatch.setattr(spawn, '_kernel32', lambda: k)
    monkeypatch.setattr(spawn, '_DLL', {'n': 0, 'added': False})
    class F: pass
    f = F(); f.mei, f.calls, f.k = mei, calls, k
    return f


def clear_of(f, kw):
    """The child starts outside the folder, inherits none of our handles, and carries nothing that ties it to the folder."""
    cwd = kw.get('cwd') or os.getcwd()
    assert not spawn.inside(cwd, str(f.mei)), f'child starts in the unpack folder: {cwd}'
    assert kw.get('close_fds') is True, 'child inherits our handles'
    env = kw.get('env')
    assert env is not None and not any(k.upper().startswith('_PYI_') for k in env), 'PyInstaller markers leak into the child'
    assert env.get('PYINSTALLER_RESET_ENVIRONMENT') == '1'
    path = next(v for k, v in env.items() if k.upper() == 'PATH')
    assert not any(spawn.inside(p, str(f.mei)) for p in path.split(os.pathsep) if p)


# ── the rule itself ────────────────────────────────────────────────────────────────────────
@pytest.mark.skipif(os.name != 'nt', reason='a Windows mount point')
def test_a_path_folder_windows_will_not_follow_starts_everything_anyway(frozen, tmp_path, monkeypatch):
    """A fresh install, 2026-12-21: the Codex app's bin folder on PATH was a junction Windows refuses to traverse
    (WinError 448, an untrusted mount point). Every child's PATH is looked at before it starts, realpath raised on that
    folder, and nothing started - the Codex install, Sign in to Claude, every agent. That folder is read as written."""
    import ntpath
    linked = str(tmp_path / 'Programs' / 'Vendor' / 'bin')
    monkeypatch.setenv('PATH', os.pathsep.join([str(frozen.mei), linked, str(tmp_path / 'bin')]))
    real = ntpath._getfinalpathname
    def final(p):
        if os.path.normcase(str(p)).startswith(os.path.normcase(linked)): raise OSError(None, 'untrusted mount point', str(p), 448)
        return real(p)
    monkeypatch.setattr(ntpath, '_getfinalpathname', final)
    assert os.path.realpath(linked) == os.path.abspath(linked)
    if sys.version_info >= (3, 12): assert Path(linked).resolve() == Path(linked).absolute()     # the shipped exe's Python
    with pytest.raises(OSError): os.path.realpath(linked, strict=True)
    real_stat = os.stat
    def stat(p, *a, **k):
        if os.path.normcase(str(p)).startswith(os.path.normcase(linked)): raise OSError(None, 'untrusted mount point', str(p), 448)
        return real_stat(p, *a, **k)
    monkeypatch.setattr(os, 'stat', stat)
    assert not Path(linked, 'vendor-cli.exe').exists() and not Path(linked).is_dir()          # ...not there, as every path it cannot reach
    spawn.run(['vendor-cli', '--version'])
    env = frozen.calls[-1]['env']
    assert linked in env['PATH'] and str(frozen.mei) not in env['PATH']


def test_an_ordinary_install_spawns_exactly_as_asked(monkeypatch):
    monkeypatch.setattr(sys, 'frozen', False, raising=False)
    kw = {'cwd': None, 'stdout': subprocess.PIPE}
    assert spawn.guard(**kw) == kw and spawn.env_for(None) is None and spawn.cwd_for('x') == 'x'


def test_a_cwd_outside_the_folder_is_kept_and_one_inside_becomes_the_home(frozen, tmp_path):
    from taskuary import config
    assert spawn.cwd_for(str(tmp_path)) == str(tmp_path)
    assert spawn.cwd_for(str(frozen.mei / 'taskuary')) == str(config.home())
    assert spawn.cwd_for(None) == str(config.home())                 # inherited cwd is inside: replaced too


# the DLL directory is the Windows loader's (SetDllDirectory): elsewhere the switch is never made
DLL_CLEARED = [mock.call(None)] if spawn.WINDOWS else []


def test_children_get_the_default_dll_search_path_and_it_is_put_back_once(frozen):
    with spawn.clean_dll_dir():
        with spawn.clean_dll_dir(): pass                              # another thread spawning at the same time
        assert frozen.k.SetDllDirectoryW.call_args_list == DLL_CLEARED
    assert frozen.k.SetDllDirectoryW.call_args_list == ([mock.call(None), mock.call(str(frozen.mei.resolve()))] if spawn.WINDOWS else [])


# ── every spawn site ───────────────────────────────────────────────────────────────────────
@pytest.mark.parametrize('call', [
    lambda: spawn.popen(['git', 'status']),
    lambda: spawn.run(['git', 'status'], capture_output=True),
    lambda: spawn.bare(['node', 'x.mjs'], creationflags=0),
    lambda: spawn.popen(['claude'], cwd=os.getcwd(), env={'PATH': os.environ['PATH'], '_PYI_ARCHIVE_FILE': 'x'}),
])
def test_spawn_helpers(frozen, call):
    call()
    clear_of(frozen, frozen.calls[-1])
    assert frozen.k.SetDllDirectoryW.call_args_list[:1] == DLL_CLEARED


def test_the_update_helper(frozen):
    update._launch_swap(Path(r'C:\Apps\taskuary-update.cmd'), Path(os.getcwd()))
    clear_of(frozen, frozen.calls[-1])


def test_the_whatsapp_bridge(frozen, tmp_path, monkeypatch):
    from taskuary import wabridge
    run = tmp_path / 'wa'; (run / 'node_modules' / '@whiskeysockets').mkdir(parents=True)
    monkeypatch.setattr(wabridge, 'node', lambda: 'node')
    monkeypatch.setattr(wabridge, 'stage', lambda carry=True: run)
    monkeypatch.setattr(wabridge, 'LOG', tmp_path / 'wa.log')
    monkeypatch.setattr(wabridge, 'token', lambda: 't')
    monkeypatch.setattr(wabridge.time, 'sleep', lambda s: None)
    monkeypatch.setattr(wabridge, 'pid_on_port', lambda p=None: 0)
    monkeypatch.setattr(wabridge, '_listening', lambda: True)
    assert wabridge.start(wait=True)['phase'] == 'running'
    clear_of(frozen, frozen.calls[-1])


def test_the_browser_view(frozen, monkeypatch):
    from taskuary import browserview
    monkeypatch.setattr(browserview.shutil, 'which', lambda n: r'C:\bin\agent-browser.exe')
    opened = iter([False, True])
    monkeypatch.setattr(browserview, 'state', lambda sid, fresh=False: {'open': next(opened, True)})
    monkeypatch.setattr(browserview.time, 'sleep', lambda s: None)
    assert browserview.start('s1')
    clear_of(frozen, frozen.calls[-1])
    assert browserview.set_viewport('s1', 800, 600)
    clear_of(frozen, frozen.calls[-1])


def test_an_acp_client_and_a_live_cli(frozen):
    from taskuary import acp, clipool
    acp.ACPClient('agent', ['--acp'], cwd=str(frozen.mei))
    clear_of(frozen, frozen.calls[-1])
    clipool.Live('k', ['claude'], None, None, ())
    clear_of(frozen, frozen.calls[-1])


@pytest.mark.skipif(os.name != 'nt', reason='ConPTY')
def test_an_agent_terminal(frozen, monkeypatch):
    import winpty
    from taskuary import terminal
    seen = {}
    monkeypatch.setattr(winpty.PtyProcess, 'spawn', classmethod(lambda cls, argv, **kw: seen.update(kw) or FakeProc()))
    terminal._WinPty(['claude'], None, 30, 100)
    clear_of(frozen, {**seen, 'close_fds': True})                     # ConPTY passes the pty and nothing else
    assert frozen.k.SetDllDirectoryW.call_args_list[:1] == DLL_CLEARED


# ── what Taskuary owns is stopped before it goes ───────────────────────────────────────────
def test_update_stops_owned_children_before_it_exits(monkeypatch):
    order = []
    class Now:                                                        # threads run at once, so the order is the code's
        def __init__(self, target=None, daemon=None, **kw): self.t = target
        def start(self): self.t()
        def join(self, timeout=None): pass
        def is_alive(self): return False
    monkeypatch.setattr(update.threading, 'Thread', Now)
    monkeypatch.setattr(update.time, 'sleep', lambda s: None)
    monkeypatch.setattr(unpack, 'stop_owned', lambda: order.append('stop'))
    monkeypatch.setattr(unpack, 'handoff', lambda: order.append('handoff'))
    monkeypatch.setattr(update.os, '_exit', lambda c: order.append(f'exit {c}'))
    update.exit_soon(0)
    assert order == ['stop', 'handoff', 'exit 0']


def test_stop_owned_closes_terminals_cli_runs_and_the_pool(monkeypatch):
    from taskuary import agents, clipool, terminal, wabridge
    seen = []
    monkeypatch.setattr(terminal, 'shutdown_sessions', lambda: seen.append('sessions'))
    monkeypatch.setattr(agents, 'shutdown_cli_children', lambda: seen.append('cli'))
    monkeypatch.setattr(clipool, 'close', lambda prefix: seen.append(f'pool:{prefix}'))
    monkeypatch.setattr(wabridge, 'stop_if_unpacked', lambda: seen.append('bridge'))
    unpack.stop_owned()
    assert seen == ['sessions', 'cli', 'pool:', 'bridge']


def test_a_closed_session_takes_its_browser_with_it(monkeypatch):
    from taskuary import browserview, terminal
    s = mock.Mock(mode='', store=None, task_id=None)
    monkeypatch.setattr(terminal, 'SESSIONS', {'sx': s})            # ...its own: a session another test left is not this one's
    closed = []
    monkeypatch.setattr(browserview, 'close', lambda sid, tid=None: closed.append(sid))
    terminal.shutdown_sessions()
    s.close.assert_called_once()
    assert closed == ['sx'] and 'sx' not in terminal.SESSIONS


def test_the_bridge_in_the_home_keeps_running_and_one_in_the_folder_is_stopped(frozen, monkeypatch):
    from taskuary import config, wabridge
    stopped = []
    monkeypatch.setattr(wabridge, 'stop', lambda hold=False: stopped.append(1))
    monkeypatch.setattr(wabridge, 'run_dir', lambda: config.home() / 'whatsapp')
    assert wabridge.stop_if_unpacked() is False and not stopped       # the next version adopts it
    monkeypatch.setattr(wabridge, 'run_dir', lambda: frozen.mei / 'taskuary' / 'whatsapp')
    assert wabridge.stop_if_unpacked() is True and stopped


# ── the safety net: nothing left over becomes a dialog ─────────────────────────────────────
def test_the_update_also_waits_for_the_bootloader_that_holds_the_exe():
    s = update.setup_script(PureWindowsPath(r'C:\h\S.exe'), PureWindowsPath(r'C:\Apps\Taskuary.exe'), 4242, [], also=[77], into=PureWindowsPath(r'C:\P\Taskuary'))
    assert 'PID eq 4242' in s and 'PID eq 77' in s and 'find " 77 "' in s
    assert s.index('PID eq 77') < s.index('/VERYSILENT') < s.index(r'del /F /Q "C:\Apps\Taskuary.exe"')


def test_the_sweeper_waits_for_us_and_names_the_folder_only_through_the_environment():
    s = unpack.sweep_script(4242)
    assert 'PID eq 4242' in s and s.index('PID eq 4242') < s.index('rmdir /s /q "%TQ_UNPACK%"')
    assert 'goto done' in s and 'del "%~f0"' in s and s.endswith('\r\n')


def test_handoff_starts_the_sweeper_then_ends_the_bootloader(frozen, monkeypatch):
    seen = []
    monkeypatch.setattr(unpack, 'bootloader', lambda: 77)
    monkeypatch.setattr(update, '_launch_swap', lambda script, cwd, env=None: seen.append(('sweeper', Path(script).is_file(), env['TQ_UNPACK'])))
    monkeypatch.setattr(unpack, '_terminate', lambda pid: seen.append(('end', pid)) or True)
    assert unpack.handoff() is True
    assert seen == [('sweeper', True, str(frozen.mei.resolve())), ('end', 77)]


def test_no_sweeper_means_the_bootloader_is_left_to_clean_up(frozen, monkeypatch):
    monkeypatch.setattr(unpack, 'bootloader', lambda: 77)
    monkeypatch.setattr(update, '_launch_swap', mock.Mock(side_effect=OSError('refused')))
    end = mock.Mock()
    monkeypatch.setattr(unpack, '_terminate', end)
    assert unpack.handoff() is False and not end.called


def test_handoff_does_nothing_off_the_exe(monkeypatch):
    monkeypatch.setattr(sys, 'frozen', False, raising=False)
    launch = mock.Mock(); monkeypatch.setattr(update, '_launch_swap', launch)
    assert unpack.handoff() is False and not launch.called and unpack.bootloader() == 0


def test_the_bootloader_is_our_parent_only_when_it_runs_the_same_exe(frozen, monkeypatch):
    monkeypatch.setattr(spawn, 'WINDOWS', True)
    monkeypatch.setattr(unpack.os, 'getppid', lambda: 77)
    monkeypatch.setattr(unpack, '_image', lambda pid: sys.executable)
    assert unpack.bootloader() == 77
    monkeypatch.setattr(unpack, '_image', lambda pid: r'C:\Windows\explorer.exe')
    assert unpack.bootloader() == 0


def test_old_unpack_folders_of_ours_are_swept_and_nothing_else(frozen, tmp_path):
    def mk(name, mark=True, age=3600):
        d = tmp_path / name; (d / 'taskuary').mkdir(parents=True)
        if mark: (d / 'taskuary' / 'lanes.json').write_text('{}')
        t = time.time() - age; os.utime(d, (t, t)); return d
    (frozen.mei / 'taskuary' / 'lanes.json').write_text('{}'); os.utime(frozen.mei, (0, 0))
    old, other, fresh, claimed = mk('_MEI1111'), mk('_MEI2222', mark=False), mk('_MEI3333', age=5), mk('_MEI5555.taskuary-sweep', mark=False)
    busy = mk('_MEI4444'); held = open(busy / 'taskuary' / 'lanes.json')
    try: gone = unpack.sweep_stale()
    finally: held.close()
    if not spawn.WINDOWS:                                                      # no in-use test off Windows: nothing is swept
        assert gone == [] and all(d.exists() for d in (old, other, fresh, claimed, busy, frozen.mei)); return
    assert sorted(gone) == ['_MEI1111', '_MEI5555.taskuary-sweep']
    assert not old.exists() and not claimed.exists() and not (tmp_path / '_MEI1111.taskuary-sweep').exists()
    assert other.exists() and fresh.exists() and frozen.mei.exists()          # another app's, one unpacking, ours
    if os.name == 'nt': assert busy.exists()                                   # in use: Windows refuses the rename


# ── what the app started ends with it, however it ends ─────────────────────────────────────
# The load test, 2026-11-24: a server killed outright - not quit - left the agent CLIs it started running on. A stand-in Taskuary starts its
# children down spawn's road and is killed the hard way (TerminateProcess / SIGKILL): no handler of ours runs, and what it started must end
# all the same - the grandchild too - while the one started outlive=True lives on.
HARNESS = Path(__file__).resolve().parent / 'fake_spawn_parent.py'

def _gone(pid, within=8.0):
    return bool(until(lambda: not spawn._stamp(pid), within, .1))

def _end(pid):
    if not spawn._stamp(pid): return
    if os.name == 'nt': spawn._end_tree(pid)
    else: os.kill(pid, 9)


def test_what_the_app_started_ends_when_the_app_is_killed(tmp_path):
    parent = subprocess.Popen([sys.executable, str(HARNESS)], stdout=subprocess.PIPE, text=True, env={**os.environ, 'TASKUARY_HOME': str(tmp_path)})
    kid = grand = out = 0
    try:
        kid, grand, out = map(int, parent.stdout.readline().split())
        assert spawn._stamp(kid) and spawn._stamp(grand) and spawn._stamp(out)
        parent.kill(); parent.wait(10)
        assert _gone(kid), 'the agent the app started outlived the app'
        assert _gone(grand), 'what the agent started outlived the app'
        assert spawn._stamp(out), 'a child started outlive=True was ended with the app'
    finally:
        if parent.poll() is None: parent.kill()
        for p in (kid, grand, out): p and _end(p)


# Walk 21: Stop on a task ended the agent's CLI and left the `grep` it had started running, to be killed by hand. A stand-in agent starts a
# command that runs on; each road's close - a kept CLI, an ACP adapter, a terminal's pty - ends the command with it.
@pytest.mark.parametrize('road', ['cli', 'acp', 'pty'])
def test_stop_ends_the_command_the_agent_started_too(road, tmp_path, monkeypatch):
    from taskuary import acp, clipool, terminal
    fn, argv = tmp_path / 'kid', [sys.executable, str(HARNESS)]
    monkeypatch.setenv('TQ_SPAWN_MODE', 'agent'); monkeypatch.setenv('TQ_SPAWN_PID', str(fn))
    s = (clipool.Live('k', argv, str(tmp_path), None, ()) if road == 'cli' else acp.ACPClient(argv[0], argv[1:], cwd=str(tmp_path)) if road == 'acp'
         else (terminal._WinPty if os.name == 'nt' else terminal._UnixPty)(argv, str(tmp_path), 30, 100))
    kid = 0
    try:
        kid = until(lambda: fn.exists() and fn.read_text().strip(), 20, .1)
        assert kid and spawn._stamp(int(kid)), 'the stand-in agent never started its command'
        s.kill() if road == 'pty' else s.close()
        assert _gone(int(kid)), f'the command the agent started outlived its {road} session'
    finally:
        if kid: _end(int(kid))


def test_the_next_start_ends_what_a_dead_run_left_and_keeps_a_live_ones(tmp_path, monkeypatch):
    env = {**os.environ, 'TQ_SPAWN_MODE': 'sleep'}
    left, kept = (subprocess.Popen([sys.executable, str(HARNESS)], env=env) for _ in range(2))
    try:
        dead = subprocess.Popen([sys.executable, str(HARNESS)], env=env); dead.kill(); dead.wait(10)
        monkeypatch.setenv('TASKUARY_HOME', str(tmp_path))
        stale = str(left.pid), [spawn._stamp(left.pid), dead.pid, 'a run that is gone']
        live = str(kept.pid), [spawn._stamp(kept.pid), os.getpid(), spawn._stamp(os.getpid())]
        reused = str(dead.pid), ['its pid, since handed on', 12345, 'x']
        spawn._write_list(dict([stale, live, reused]))
        assert spawn.close_left() == 1
        assert _gone(left.pid), 'a child the dead run left was not ended'
        assert kept.poll() is None, "a live run's child was ended"
        assert spawn._read_list() == dict([live])
    finally:
        for p in (left, kept):
            if p.poll() is None: p.kill()


# ── what a run leaves in %TEMP% goes ───────────────────────────────────────────────────────
# 2026-11-24: eleven thousand test homes, and a log file per browser session, in %TEMP% since early November.
def test_a_command_heard_through_a_file_leaves_no_file(monkeypatch):
    import tempfile
    monkeypatch.setenv('TQ_SPAWN_MODE', 'say')
    before = set(os.listdir(tempfile.gettempdir()))
    rc, said = spawn.output([sys.executable, str(HARNESS)], 30)
    assert (rc, said.strip()) == (3, 'the page is open')
    assert set(os.listdir(tempfile.gettempdir())) == before


def test_temp_folders_whose_maker_is_gone_are_swept_and_no_others(tmp_path):
    dead = subprocess.Popen([sys.executable, str(HARNESS)], env={**os.environ, 'TQ_SPAWN_MODE': 'say'}, stdout=subprocess.DEVNULL); dead.wait(30)
    def mk(name, maker=None, age=0):
        d = tmp_path / name; (d / 'tmp').mkdir(parents=True); (d / 'taskuary.db').write_text('x')
        if maker: (d / spawn.MARK).write_text(maker)
        t = time.time() - age; os.utime(d, (t, t)); return d
    killed = mk('tq_run_killed', f'{dead.pid} 1')
    ours = mk('tq_run_ours', f'{os.getpid()} {spawn._stamp(os.getpid())}')
    older, fresh = mk('tq_run_older_build', age=2 * 86400), mk('tq_run_older_build_now')
    other = mk('someone_elses', f'{dead.pid} 1', age=2 * 86400)
    assert spawn.sweep_temp('tq_run_', str(tmp_path)) == 2
    assert not killed.exists() and not older.exists()
    assert ours.exists() and fresh.exists() and other.exists()


def test_own_temp_goes_at_exit_and_what_a_held_file_keeps_is_marked_for_the_next(tmp_path, monkeypatch):
    import atexit
    at = []
    monkeypatch.setattr(atexit, 'register', lambda f, d: at.append((f, d)))
    d = Path(spawn.own_temp('tq_own_', str(tmp_path)))
    assert (d / spawn.MARK).read_text().startswith(f'{os.getpid()} ') and at == [(spawn.drop_temp, str(d))]
    (d / 'tmp').mkdir(); (d / 'tmp' / 'x').write_text('x')
    held = open(d / 'taskuary.db', 'w')
    try:
        spawn.drop_temp(str(d))
        assert not (d / 'tmp').exists()
        if os.name == 'nt': assert (d / spawn.MARK).exists(), 'what a held file kept is not marked for the next run'
    finally: held.close()
    spawn.drop_temp(str(d))
    assert not d.exists()


def test_a_taskuary_exe_started_from_the_packaged_app_or_its_installer_draws_no_splash(monkeypatch):
    """The owner, 2026-12-21: "when you install and unisntall it flickers the app blue screen". Every background `Taskuary.exe -m ...` - the
    wall's setup, the uninstall's steps, a hook, a held command's wrapper - had its bootloader put the app's splash up before any of our code
    ran. A child of the packaged app is told to draw none, and so is every Taskuary.exe the installer's wall step and the uninstall start."""
    import re
    from taskuary import spawn
    monkeypatch.setattr(spawn, 'meipass', lambda: r'C:\Users\alex\AppData\Local\Temp\_MEI1234')
    assert spawn.env_for({'PATH': r'C:\Windows'})['PYINSTALLER_SUPPRESS_SPLASH_SCREEN'] == '1'
    iss = (Path(__file__).resolve().parents[1] / 'installer' / 'taskuary.iss').read_text(encoding='utf-8')
    un = iss[iss.index('function InitializeUninstall'):]; un = un[:un.index('end;')]
    assert "SetEnvironmentVariable('PYINSTALLER_SUPPRESS_SPLASH_SCREEN', '1')" in un, 'the whole uninstall'
    wall = iss[iss.index("SetEnvironmentVariable('PYINSTALLER_SUPPRESS_SPLASH_SCREEN', '1');\n  if IsAdminInstallMode"):]
    assert re.search(r"-m taskuary\.sandboxsetup.*\n.*-m taskuary\.sandboxsetup.*\n\s*DropEnvironmentVariable\('PYINSTALLER_SUPPRESS_SPLASH_SCREEN', 0\);", wall), \
        'the wall step only - the app the install opens at its end keeps its splash'
