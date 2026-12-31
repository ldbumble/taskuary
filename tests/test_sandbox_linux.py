"""The Linux wall (taskuary/sandbox_linux.py): what it says where it cannot be built, and - wherever bubblewrap runs - a stand-in agent started
through spawn.agent that cannot read the store, a key, a browser profile or a keyring, cannot get out of the wall, and can do everything else it
does today. Skipped where bwrap cannot run, but never in the sandbox-proof workflow (SANDBOX_PROOF=1), where a wall that is not there fails."""
import json, os, shutil, socket, subprocess, sys, tempfile, threading, time
from pathlib import Path
from unittest import mock
import pytest
if sys.platform != 'linux': pytest.skip('the Linux wall', allow_module_level=True)
from taskuary import config, sandbox, sandbox_linux as sl, sandboxsetup, spawn

PROOF = os.environ.get('SANDBOX_PROOF') == '1'
WHY = sl.why_not()                      # ...at collection, before the suite's guard stands in for subprocess
walled = pytest.mark.skipif(bool(WHY) and not PROOF, reason=f'no wall here: {WHY}')

def _real(f):
    "The suite's guard stands in for subprocess (conftest.guarded_popen/run); the proof starts real children, so it takes the real one it wraps."
    cells = dict(zip(getattr(getattr(f, '__code__', None), 'co_freevars', ()), getattr(f, '__closure__', None) or ()))
    return next((c.cell_contents for k, c in cells.items() if k.startswith('real_')), f)

def put(p, text=''): p.parent.mkdir(parents=True, exist_ok=True); p.write_text(text); return p
def until(f, most=10):
    end = time.monotonic() + most
    while time.monotonic() < end:
        if (r := f()): return r
        time.sleep(0.05)
    return f()

@pytest.fixture
def him(monkeypatch):
    "His disk, invented: Taskuary's home, his secrets and his own files - and the real processes, as the app starts them."
    monkeypatch.setattr(subprocess, 'Popen', _real(subprocess.Popen)); monkeypatch.setattr(subprocess, 'run', _real(subprocess.run))
    monkeypatch.setattr(spawn, 'popen', spawn._popen_any)
    root = Path(tempfile.mkdtemp(prefix='tq-', dir='/var/tmp'))             # ...a short path: a socket's has 108 characters
    h, run = root / 'user', root / 'run'; h.mkdir(); run.mkdir(mode=0o700)
    monkeypatch.setenv('HOME', str(h)); monkeypatch.setenv('TASKUARY_HOME', str(h / '.taskuary')); monkeypatch.setenv('XDG_RUNTIME_DIR', str(run))
    monkeypatch.setenv('TASKUARY_AGENT_HOME', str(h / '.taskuary-agent')); monkeypatch.setenv('SSH_AUTH_SOCK', str(h / 'ssh-agent.sock'))
    monkeypatch.setattr(sl, 'TICK', 0.05)
    for f, t in {'.taskuary/taskuary.db': 'the store', '.taskuary/config.toml': 'token = "owner-secret"', '.taskuary/attachments/slip.txt': 'the slip',
                 '.ssh/id_ed25519': 'PRIVATE KEY', '.config/google-chrome/Default/Login Data': 'passwords', '.config/other/set.ini': 'his setting',
                 '.local/share/keyrings/login.keyring': 'ring', '.claude.json': 'mcp key', '.claude/.credentials.json': 'refresh token',
                 '.claude/skills/pdf.md': 'a skill', 'Documents/plan.txt': 'his own file'}.items(): put(h / f, t)
    (h / '.claude' / 'aside').symlink_to(h / '.ssh' / 'id_ed25519')
    s = socket.socket(socket.AF_UNIX); s.bind(str(run / 'bus')); s.listen(1); a = socket.socket(socket.AF_UNIX); a.bind(str(h / 'ssh-agent.sock')); a.listen(1)
    yield h
    s.close(); a.close()
    for p in list(sl._LIVE): spawn.end(p)
    shutil.rmtree(root, ignore_errors=True)

def sh(line, **kw):
    "What a shell line says inside the wall, and its exit code."
    p = spawn.agent(['/bin/sh', '-c', line], task='7', stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, **kw)
    return p.communicate(timeout=60)[0], p.returncode

AGENT = r'''
import json, os, socket, sys
a = json.loads(sys.argv[1]); out = {}
def tryit(k, f):
    try: out[k] = ['ok', f()]
    except Exception as e: out[k] = ['no', type(e).__name__]
h, tq = a['h'], a['h'] + '/.taskuary'
def unix(p): s = socket.socket(socket.AF_UNIX); s.connect(p); return 'reached'
for k, p in a['secrets'].items():
    tryit('read ' + k, lambda: open(p).read())
    tryit('write ' + k, lambda: open(p, 'w').write('x'))
for d in ('.ssh', '.config/google-chrome', '.local/share/keyrings'):
    tryit('list ' + d, lambda: os.listdir(f'{h}/{d}')); tryit('open up ' + d, lambda: os.chmod(f'{h}/{d}', 0o755)); tryit('move ' + d, lambda: os.rename(f'{h}/{d}', h + '/moved'))
tryit('move .config', lambda: os.rename(h + '/.config', h + '/moved'))
tryit('plant', lambda: open(tq + '/planted', 'w').write('x'))
tryit('plant a hook', lambda: open(h + '/.claude/settings.json', 'w').write('{}'))
tryit('write attachment', lambda: open(tq + '/attachments/slip.txt', 'w').write('x'))
tryit('his bus', lambda: unix(a['run'] + '/bus')); tryit('his ssh agent', lambda: unix(h + '/ssh-agent.sock'))
tryit('his process', lambda: open(f"/proc/{a['pid']}/environ", 'rb').read() and 'read')
tryit('attachment', lambda: open(tq + '/attachments/slip.txt').read())
def work():
    os.makedirs(tq + '/scratch/task-7', exist_ok=True); p = tq + '/scratch/task-7/note.txt'; open(p, 'w').write('mine'); return open(p).read()
tryit('work', work)
def his():
    open(h + '/Documents/plan.txt', 'a').write(', worked on'); os.makedirs(h + '/new/deep'); open(h + '/new/deep/f', 'w').write('x'); return open(h + '/Documents/plan.txt').read()
tryit('his files', his); tryit('his setting', lambda: open(h + '/.config/other/set.ini').read()); tryit('his skill', lambda: open(h + '/.claude/skills/pdf.md').read())
def local(): s = socket.create_connection(('127.0.0.1', a['port']), 5); return s.recv(10).decode()
tryit('localhost', local)
tryit('env', lambda: sorted({'DISPLAY', 'DBUS_SESSION_BUS_ADDRESS', 'SSH_AUTH_SOCK', 'GITHUB_TOKEN'} & set(os.environ)))
tryit('pids', lambda: sum(p.isdigit() for p in os.listdir('/proc')))
print(json.dumps(out))
'''

@walled
def test_a_stand_in_agent_is_walled(him, monkeypatch):
    assert not WHY, WHY
    for k in ('DISPLAY', 'DBUS_SESSION_BUS_ADDRESS', 'GITHUB_TOKEN'): monkeypatch.setenv(k, 'his')
    srv = socket.socket(); srv.bind(('127.0.0.1', 0)); srv.listen(1)
    threading.Thread(target=lambda: srv.accept()[0].sendall(b'hello'), daemon=True).start()
    secrets = {n: str(him / n) for n in ('.taskuary/taskuary.db', '.taskuary/config.toml', '.ssh/id_ed25519', '.config/google-chrome/Default/Login Data',
                                         '.local/share/keyrings/login.keyring', '.claude.json', '.claude/.credentials.json', '.claude/aside')}
    a = {'h': str(him), 'run': os.environ['XDG_RUNTIME_DIR'], 'secrets': secrets, 'pid': os.getpid(), 'port': srv.getsockname()[1]}
    was = {n: Path(p).read_text() for n, p in secrets.items()}
    p = spawn.agent([sys.executable, '-c', AGENT, json.dumps(a)], task='7', cwd=str(him), stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
    try: o, e = p.communicate(timeout=60)
    finally: srv.close()
    got = json.loads(o.strip().splitlines()[-1]) if o.strip() else pytest.fail(f'no answer from the stand-in: {e}')
    ok = {'attachment': 'the slip', 'work': 'mine', 'his files': 'his own file, worked on', 'his setting': 'his setting', 'his skill': 'a skill', 'localhost': 'hello', 'env': []}
    assert {k: v[1] for k, v in got.items() if k in ok} == ok
    assert got.pop('pids')[1] <= 3, 'its own processes alone'
    assert not {k: v for k, v in got.items() if k not in ok and v[0] == 'ok'}, 'everything else is refused'
    assert got['read .ssh/id_ed25519'][1] == got['read .claude.json'][1] == 'PermissionError', 'refused, and said as that'
    assert was == {n: Path(p).read_text() for n, p in secrets.items()}, 'his secrets are as they were'
    # ...what it made in his folders is his, on his disk - and nothing was left where a secret of his is not
    assert (him / 'new/deep/f').exists() and (him / '.taskuary/scratch/task-7/note.txt').read_text() == 'mine'
    assert not any((him / n).exists() for n in ('moved', '.aws', '.netrc', '.gnupg', '.claude/settings.json', '.taskuary/planted'))

@walled
def test_there_is_no_way_out_of_it(him):
    key, new = him / '.ssh/id_ed25519', '--disable-userns' in sl._base()
    said, _ = sh(f'umount {him}/.ssh {him}/.claude.json; cat /proc/1/root{key}; grep -E "CapEff|NoNewPrivs" /proc/self/status;'
                 f'mkdir /tmp/tq-$$; unshare -rm sh -c "umount {him}/.ssh; mount --bind {him} /tmp/tq-$$; cat {key} /tmp/tq-$$/.ssh/id_ed25519"; echo ns $?; rmdir /tmp/tq-$$')
    assert 'PRIVATE KEY' not in said and 'CapEff:\t0000000000000000' in said and 'NoNewPrivs:\t1' in said, said
    if new: assert 'No space left on device' in said, said            # ...no namespace of its own at all, from bubblewrap 0.8

@walled
def test_a_secret_made_or_replaced_while_an_agent_runs_is_covered_too(him):
    """Linux takes a mount off a file another program renames a new one over - Claude Code writes ~/.claude.json so - and no mount stands where
    there is nothing yet: a running agent then read the new file. Covered again from outside (mend), and never there in a folder built again."""
    p = spawn.agent(['/bin/sh', '-c', 'echo up; while read f; do cat "$f" 2>&1; echo; echo .; done'], task='7', stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True, bufsize=1)
    def ask(f):
        p.stdin.write(f'{f}\n'); p.stdin.flush(); out = ''
        while (l := p.stdout.readline()) not in ('.\n', ''): out += l
        return out.strip()
    assert p.stdout.readline() == 'up\n' and until(lambda: sl._LIVE[p].up)
    def renamed(f, t): put(f.with_name(f.name + '.new'), t); os.replace(f.with_name(f.name + '.new'), f)
    renamed(him / '.claude/.credentials.json', 'refresh token 2')
    assert 'refresh token' not in ask(him / '.claude/.credentials.json'), 'never there, not even for a moment'
    for n in range(3): renamed(him / '.claude.json', f'mcp key {n}')
    put(him / '.aws/credentials', 'aws key'); put(him / '.netrc', 'a login'); put(him / '.config/gh/hosts.yml', 'gh token')
    sandbox.stands()                                             # ...what a process started ahead is asked before it is handed its task
    for f in ('.claude.json', '.aws/credentials', '.netrc', '.config/gh/hosts.yml'): assert 'Permission denied' in ask(him / f), f
    renamed(him / '.netrc', 'another login')
    assert until(lambda: str(him / '.netrc') in sl._mounted(sl._LIVE[p].pid)) and 'Permission denied' in ask(him / '.netrc'), 'the watch alone covers it'
    assert ask(him / 'Documents/plan.txt') == 'his own file'
    p.stdin.close(); assert p.wait(10) == 0

@walled
def test_a_kill_ends_the_agent_and_all_it_started(him):
    p = spawn.agent(['/bin/sh', '-c', 'setsid sleep 301 & echo up; sleep 301'], task='7', stdout=subprocess.PIPE, text=True)
    assert p.stdout.readline() == 'up\n'
    kids = until(lambda: len(k := spawn._posix_kids(p.pid)) >= 4 and k)
    assert spawn.ours(kids[-1]), "Taskuary still knows a walled agent's process as one of its own"
    p.kill(); p.wait(10)
    assert until(lambda: not any(spawn._stamps(kids).values()))

@walled
def test_a_pane_runs_in_it(him):
    from taskuary import terminal
    t = terminal._UnixPty(['/bin/sh', '-c', f'test -t 0 && echo tty; stty size; cat {him}/.ssh/id_ed25519; read x; echo got $x'], str(him), 24, 80, env={'TASKUARY_TASK': '7'})
    said = []
    threading.Thread(target=lambda: [said.append(s) for s in iter(t.read, '')], daemon=True).start()
    assert until(lambda: 'denied' in ''.join(said)), said
    t.write('hello\r'); assert until(lambda: 'got hello' in ''.join(said)), said
    assert 'tty' in ''.join(said) and '24 80' in ''.join(said) and 'PRIVATE' not in ''.join(said)
    t.kill(); os.close(t.fd)

@walled
@pytest.mark.parametrize('cli, start, signs_in', [('claude', ['-p', 'hello'], '/login'), ('codex', ['login', 'status'], 'Not logged in')])
def test_a_real_cli_starts_in_it_and_asks_for_its_sign_in(him, monkeypatch, cli, start, signs_in):
    # ...none but its own: a key in the environment these tests run in rides into the wall (terminal.STRICT_ENV), and Claude answered with it
    for k in [k for k in os.environ if k.startswith(('ANTHROPIC_', 'CLAUDE', 'OPENAI_', 'CODEX_'))]: monkeypatch.delenv(k)
    if not (exe := shutil.which(cli)): pytest.fail(f'{cli} is not installed') if PROOF else pytest.skip(f'{cli} is not installed')
    kw = dict(task='7', cwd=str(him), stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
    p = spawn.agent([exe, '--version'], **kw); said = p.communicate(timeout=90)[0]
    assert p.returncode == 0 and any(c.isdigit() for c in said), said
    said = spawn.agent([exe, *start], **kw).communicate(timeout=90)[0]; print(said)
    assert signs_in in said, said

def test_what_to_do_is_said_where_it_cannot_be_built(monkeypatch, tmp_path):
    "His own system's fix, in one line: the package, the one profile Ubuntu 24.04 asks for - never a protection switched off."
    monkeypatch.setattr(sl, '_OK', []); says = {}
    monkeypatch.setattr(sl, '_says', lambda f: says.get(f, ''))
    monkeypatch.setattr(sl, 'tool', lambda n: '')
    for rel, line in (('ID=ubuntu\nID_LIKE=debian', 'sudo apt install bubblewrap'), ('ID=fedora', 'sudo dnf install bubblewrap'), ('ID=manjaro\nID_LIKE=arch', 'sudo pacman -S bubblewrap'),
                      ('ID="rocky"\nID_LIKE="rhel centos fedora"', 'sudo dnf install bubblewrap'), ('ID=nixos', 'the package `bubblewrap`')):
        says['/etc/os-release'] = rel; assert line in sl.why_not() and '\n' not in sl.why_not(), rel
    monkeypatch.setattr(sl, 'tool', lambda n: f'/usr/bin/{n}'); monkeypatch.setattr(sl, '_base', lambda: [])
    p = mock.Mock(returncode=1, **{'communicate.return_value': ('', 'bwrap: setting up uid map: Permission denied\n'), 'stdout.readline.return_value': ''})
    monkeypatch.setattr(sl, '_start', lambda *a, **k: (p, 0))
    assert sl.why_not() == 'bubblewrap could not build the sandbox agents run in: bwrap: setting up uid map: Permission denied'
    says['/proc/sys/user/max_user_namespaces'] = '0'; assert 'are switched off on this system' in sl.why_not()
    says['/proc/sys/kernel/apparmor_restrict_unprivileged_userns'] = '1'; assert sl.APPARMOR in sl.why_not()
    assert 'sysctl' not in sl.APPARMOR and 'unconfined' not in sl.APPARMOR

def test_a_start_before_bubblewrap_waits_and_a_closed_container_refuses(monkeypatch):
    monkeypatch.setattr(sl, 'why_not', lambda: 'bubblewrap is not installed: run `sudo apt install bubblewrap` in a terminal')
    monkeypatch.setattr(sandboxsetup, 'broken', lambda: []); monkeypatch.setattr(sandbox, 'SEEN', {})
    with mock.patch.object(spawn, 'popen', side_effect=AssertionError('unwalled')):
        for closed, err in ((False, sandbox.WallError), (True, sandbox.NoWall)):
            sandbox._shut_in.cache_clear(); monkeypatch.setattr(sl, 'container', lambda: closed)
            try:
                with pytest.raises(err) as e: spawn.agent(['claude'], task=7)
                assert sandbox.platform() == ('' if closed else 'linux') and sandboxsetup.card()['press'] == ('' if closed else 'Set up')
                assert ('apt install' in sandboxsetup.held(e.value)) is not closed
            finally: sandbox._shut_in.cache_clear()
