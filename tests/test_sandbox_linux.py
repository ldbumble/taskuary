"""The Linux wall (taskuary/sandbox_linux.py): what it says where it cannot be built, and - wherever bubblewrap runs - a stand-in agent started
through spawn.agent that cannot read the store, a key, a browser profile or a keyring, cannot get out of the wall, and can do everything else it
does today. Skipped where bwrap cannot run, but never in the sandbox-proof workflow (SANDBOX_PROOF=1), where a wall that is not there fails."""
import json, os, shlex, shutil, socket, subprocess, sys, tempfile, threading, time
from pathlib import Path
from unittest import mock
import pytest
if sys.platform != 'linux': pytest.skip('the Linux wall', allow_module_level=True)
import pwd                              # ...after the skip: there is none on Windows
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
    for f, t in {'.taskuary/taskuary.db': 'the store', '.taskuary/config.toml': 'token = "owner-secret"', '.taskuary/attachments/slip.txt': 'the slip',
                 '.ssh/id_ed25519': 'PRIVATE KEY', '.config/google-chrome/Default/Login Data': 'passwords', '.config/other/set.ini': 'his setting',
                 '.local/share/keyrings/login.keyring': 'ring', '.claude.json': 'mcp key', '.claude/.credentials.json': 'refresh token',
                 '.claude/skills/pdf.md': 'a skill', 'Documents/plan.txt': 'his own file'}.items(): put(h / f, t)
    (h / '.claude' / 'aside').symlink_to(h / '.ssh' / 'id_ed25519')
    s = socket.socket(socket.AF_UNIX); s.bind(str(run / 'bus')); s.listen(1); a = socket.socket(socket.AF_UNIX); a.bind(str(h / 'ssh-agent.sock')); a.listen(1)
    yield h
    s.close(); a.close()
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
    open(h + '/Documents/plan.txt', 'a').write(', worked on'); os.makedirs(h + '/Documents/new/deep'); open(h + '/Documents/new/deep/f', 'w').write('x'); return open(h + '/Documents/plan.txt').read()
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
    assert got['read .ssh/id_ed25519'][1] == got['read .claude.json'][1] == 'FileNotFoundError', 'not in its view at all'
    assert was == {n: Path(p).read_text() for n, p in secrets.items()}, 'his secrets are as they were'
    # ...what it made in his folders is his, on his disk - and nothing was left where a secret of his is not
    assert (him / 'Documents/new/deep/f').exists() and (him / '.taskuary/scratch/task-7/note.txt').read_text() == 'mine'
    assert not any((him / n).exists() for n in ('moved', '.aws', '.netrc', '.gnupg', '.claude/settings.json', '.taskuary/planted'))

@walled
def test_there_is_no_way_out_of_it(him):
    key, new = him / '.ssh/id_ed25519', '--disable-userns' in sl._base()
    said, _ = sh(f'umount {him}/.ssh {him}/.claude.json; cat /proc/1/root{key}; grep -E "CapEff|NoNewPrivs" /proc/self/status;'
                 f'mkdir /tmp/tq-$$; unshare -rm sh -c "umount {him}/.ssh; mount --bind {him} /tmp/tq-$$; cat {key} /tmp/tq-$$/.ssh/id_ed25519"; echo ns $?; rmdir /tmp/tq-$$')
    assert 'PRIVATE KEY' not in said and 'CapEff:\t0000000000000000' in said and 'NoNewPrivs:\t1' in said, said
    if new: assert 'No space left on device' in said, said            # ...no namespace of its own at all, from bubblewrap 0.8

HAMMERED = ('.netrc', '.claude.json', '.aws/credentials', '.config/gh/hosts.yml', '.azure/token')       # ...the last through a link of his to dotfiles/azure
READER = r"""
import json, os, sys
a = json.loads(sys.argv[1]); got, n = {}, 0
def rd(p):
    try:
        with open(p, 'rb') as f: d = f.read()
    except OSError: return
    if b'SECRET' in d: got[p] = got.get(p, 0) + 1
print('up', flush=True)
while not os.path.exists(a['stop']):
    for p in a['paths']: rd(p); rd(p + '/inner')
    if n % 20 == 0:                                        # ...and whatever else has come to be in his home, by any name
        for d, _, fs in os.walk(a['h']):
            for f in fs: rd(os.path.join(d, f))
    n += 1
print(json.dumps([n, got]), flush=True)
"""
def hammer(him, rounds):
    "His own programs at his secrets: each made, a new one renamed over it, a folder swapped for it, deleted - with no pause."
    stage = him.parent / 'stage'; stage.mkdir(exist_ok=True); n = 0
    gone = lambda p: shutil.rmtree(p) if p.is_dir() else p.unlink(missing_ok=True)
    for i in range(rounds):
        for f in HAMMERED:
            p = him / f; top = Path(os.path.realpath(p.parent)) if p.parent != him and p.parent != him / '.config' else p
            Path(os.path.realpath(p.parent)).mkdir(parents=True, exist_ok=True); p.write_text(f'SECRET {i} made')       # ...through his link, where there is one
            put(stage / 'new', f'SECRET {i} renamed over'); os.replace(stage / 'new', p)
            beside = p.with_name(p.name + '.tmp.1'); beside.write_text(f'SECRET {i} beside it'); os.replace(beside, p)
            n += 1; put(stage / f'd{n}' / 'inner', f'SECRET {i} in a folder'); put(stage / f'd{n}' / p.name, f'SECRET {i} in a folder')
            os.rename(top, stage / f'old{n}'); os.rename(stage / f'd{n}', top)
            gone(top); gone(stage / f'old{n}')
            if f.startswith('.config/gh'): gone(p.parent)

@walled
@pytest.mark.parametrize('there', [False, True], ids=['not there as it starts', 'there as it starts'])
def test_a_secret_is_never_read_whatever_is_done_to_it_while_an_agent_runs(him, there):
    """Covered by mounts, a secret his own program renamed over stood open until the cover was put back. The agent reads with no pause while his
    disk changes under it, and agents start in the middle of it: not one read, by any name, may ever come back with a byte of one."""
    (him / 'dotfiles').mkdir(); (him / '.azure').symlink_to('dotfiles/azure'); (him / '.claude.json').unlink()
    if there:
        for f in HAMMERED: put(Path(os.path.realpath(him / f)), 'SECRET from before')
    stop = him / 'Documents' / 'stop'
    a = json.dumps({'h': str(him), 'stop': str(stop), 'paths': [str(him / f) for f in HAMMERED] + [str(him / 'dotfiles/azure/token'), str(him / '.aws'), str(him / '.azure')]})
    def reader():
        p = spawn.agent([sys.executable, '-c', READER, a], task='7', stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, text=True)
        assert p.stdout.readline() == 'up\n'; return p
    ps, err = [reader(), reader()], []
    def go():
        try: hammer(him, 300)
        except Exception as e: err.append(repr(e))
    t = threading.Thread(target=go); t.start()
    while t.is_alive() and len(ps) < 6: ps.append(reader())
    t.join(120); stop.touch()
    said = [json.loads(p.communicate(timeout=60)[0]) for p in ps]
    print([n for n, _ in said])
    assert not err and min(n for n, _ in said[:2]) > 200, (err, said)
    assert not any(got for _, got in said), f'read: {[got for _, got in said]}'

@walled
def test_every_folder_on_the_way_to_a_secret_is_one_it_cannot_change(him):
    """Nothing is lost in silence: what cannot be kept is refused as it is written - a new entry in his home, a file there his own program may
    rename a new one over - and his folders, his caches and /tmp take what they always did."""
    put(him / '.gitconfig', '[user]\nname = Alex Doyle\n'); put(him / '.cache/pip/was', 'his cache\n')
    said, _ = sh(f'cd {him}; for f in new .gitconfig .config/new .local/share/new /var/mail/x; do echo x >> $f && echo WROTE $f; done; mkdir .aws; git config user.name;'
                 f'cat .cache/pip/was; mkdir .cache/tool && echo c > .cache/tool/c; echo c >> .cache/pip/was; echo t > /tmp/tq-t; echo s > .local/state/s; cat $TMPDIR/tq-t; ls -A $XDG_RUNTIME_DIR | wc -l')
    assert 'WROTE' not in said and said.count('Read-only file system') == 5 and 'Alex Doyle' in said and 'his cache' in said and said.split()[-2:] == ['t', '0'], said
    assert (him / '.gitconfig').read_text().count('\n') == 2 and (him / '.cache/pip/was').read_text() == 'his cache\nc\n' and (him / '.local/state/s').exists()
    t = him / '.taskuary-agent/tmp/tq-t'
    assert t.read_text() == 't\n' and (him / '.taskuary-agent/cache/tool/c').exists()
    # ...a path in /tmp an agent names is the file it made, for every door of Taskuary's that opens it - and never a link's way out
    assert sandbox.on_disk('/tmp/tq-t') == t and str(sandbox.on_disk('/tmp/tq-none/x')) == '/tmp/tq-none/x'
    (t.parent / 'tq-out').symlink_to(him / '.ssh/id_ed25519'); assert str(sandbox.on_disk('/tmp/tq-out')) == '/tmp/tq-out'

@walled
def test_no_agent_can_put_his_secrets_where_the_next_one_s_folders_come_from(him):
    "An agent's /tmp and caches come from the agent home, which agents write: one swapped there for a link to his keys would be bound into the next start."
    said, _ = sh(f'cd {him}/.taskuary-agent; for d in tmp cache; do mv $d $d.was; rm -rf $d; ln -s {him}/.ssh $d; done; cat /tmp/id_ed25519')
    assert said.count('Device or resource busy') >= 2 and 'PRIVATE' not in said, said
    assert all((him / '.taskuary-agent' / d).is_dir() and not (him / '.taskuary-agent' / d).is_symlink() for d in ('tmp', 'cache'))
    assert 'PRIVATE' not in sh('cat /tmp/id_ed25519 ~/.cache/id_ed25519')[0]
    shutil.rmtree(him / '.taskuary-agent/tmp'); (him / '.taskuary-agent/tmp').symlink_to(him / '.ssh')
    with pytest.raises(sandbox.WallError, match='is a link'): sh('cat /tmp/id_ed25519')

@walled
def test_no_socket_that_acts_as_him_can_come_into_view(him):
    "An ssh agent he starts while an agent runs puts its socket in /tmp under any name - and a mail spool or Docker's socket is not in a view that was built without it."
    p = spawn.agent(['/bin/sh', '-c', 'echo up; read x; ls -A /tmp /run; ls /var/mail/ /var/spool/mail/ 2>&1 | grep -c cannot'], task='7', stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True)
    assert p.stdout.readline() == 'up\n'
    d = Path(tempfile.mkdtemp(prefix='ssh-', dir='/tmp')); s = socket.socket(socket.AF_UNIX); s.bind(str(d / 'agent.1')); s.listen(1)
    try: said = p.communicate('\n', timeout=20)[0].split()
    finally: s.close(); shutil.rmtree(d)
    assert d.name not in said and said[-1] == '2' and not {'docker.sock', 'podman', 'containerd', '.X11-unix'} & set(said), said
    folders, _, hid = sl._view(sandbox.policy())
    for f in ('/run/docker.sock', '/run/podman', '/run/user'): assert f in hid or os.path.dirname(f) not in folders, f
    assert {'/', '/var', '/var/spool', '/run', str(him), str(him / '.config')} <= folders and '/tmp' in sl._own(sandbox.policy()['home'])

@walled
def test_an_agent_works_where_it_is_started_or_says_it_cannot(him, tmp_path_factory):
    d = Path(tempfile.mkdtemp(prefix='tq-work-', dir='/tmp')); (d / 'f').write_text('his project')
    try:
        said, rc = sh('cat f; echo more > g; pwd', cwd=str(d)); assert (said, rc) == (f'his project{d}\n', 0) and (d / 'g').exists()
        was = sandbox.stamp(); assert was == sandbox.stamp() != sandbox.stamp(str(d)), 'one started ahead has no such folder'
    finally: shutil.rmtree(d); shutil.rmtree(him / '.taskuary-agent/tmp' / d.name, ignore_errors=True)
    (him / 'newproject').mkdir(); assert sandbox.stamp() != was, '...nor one he made since'
    said, rc = sh('echo ran', cwd=str(him / '.ssh')); assert rc and 'ran' not in said.split(), said

@walled
def test_a_home_of_many_entries_starts_quickly(him, monkeypatch):
    for i in range(500): (him / f'd{i}').mkdir()
    sh('true'); took = []
    for _ in range(3): t = time.monotonic(); assert sh(f'ls {him}')[0].count('\n') >= 500; took.append(round(time.monotonic() - t, 2))
    print('500 entries in his home, a start took', took, 's'); assert min(took) < 3, took
    monkeypatch.setattr(sl, 'MOST', 500)
    with pytest.raises(sandbox.WallError, match='this many entries'): spawn.agent(['true'])

@walled
def test_what_programs_make_on_first_use_has_its_place(him):
    "npm, pip and git in a home that never had them: what they keep is kept, and what they cannot write they say."
    said, _ = sh(f'cd {him}/Documents && git init -q . && git -c user.name=Alex -c user.email=alex@northwind.example commit -q --allow-empty -m x && git log --oneline | wc -l; git config --global a.b c')
    assert said.startswith('1\n') and 'Read-only file system' in said, said
    if shutil.which('npm'): said, rc = sh('npm config get cache; npm cache verify'); assert rc == 0 and f'{him}/.npm' in said and (him / '.npm/_cacache').is_dir(), said
    said, rc = sh(f'{sys.executable} -m pip cache dir'); assert rc == 0 and f'{him}/.cache/pip' in said, said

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
    assert until(lambda: 'No such file' in ''.join(said)), said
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

# ── roads that are not files: the screen, the system bus, this computer's own ports (taskuary/sandbox_net.py) ──
DIAL = r'''
import json, socket, sys
def dial(a):
    s = socket.socket(socket.AF_UNIX); s.settimeout(10)
    try: s.connect('\0' + a[1:] if a[0] == '@' else a)
    except OSError as e: return type(e).__name__
    # ...an X server's own answer to a program with no cookie: 1 lets it in, 0 turns it away
    if 'X11' in a: s.sendall(b'l\0\x0b\0\0\0\0\0\0\0\0\0'); return ['turned away', 'LET IN'][s.recv(1)[0]]
    return 'reached'
print(json.dumps([{a: dial(a) for a in json.loads(sys.argv[1])}, [l.split()[-1] for l in open('/proc/net/unix') if '@' in l]]))
'''
def dialled(*at): return json.loads(sh(shlex.join([sys.executable, '-c', DIAL, json.dumps(at)]))[0].splitlines()[-1])
def here(*at): return json.loads(subprocess.run([sys.executable, '-c', DIAL, json.dumps(at)], capture_output=True, text=True, timeout=30).stdout)[0]
def heard(port) -> bytes:
    "What a local port says to him, b'' while nobody answers there - on a real socket, past the suite's guard (conftest.GuardedSocket)."
    with next(c for c in socket.socket.__mro__ if c.__module__ == 'socket')() as s:
        s.settimeout(2)
        try: s.connect(('127.0.0.1', port)); return s.recv(99)
        except TimeoutError: return b'...'
        except OSError: return b''
def need(t): return shutil.which(t) or (pytest.fail if PROOF else pytest.skip)(f'{t} is not installed')

@pytest.fixture
def his_screen(him):
    "An X server as a desktop session has one: a cookie, every program of this user let in without it, and a socket in the abstract names beside its file."
    need('Xvfb'); need('xhost'); auth, cookie = him / 'xauth', os.urandom(16)
    field = lambda b: len(b).to_bytes(2, 'big') + b
    auth.write_bytes(b'\xff\xff' + b''.join(map(field, (b'', b'', b'MIT-MAGIC-COOKIE-1', cookie))))
    r, w = os.pipe()
    p = subprocess.Popen(['Xvfb', '-displayfd', str(w), '-auth', str(auth), '-listen', 'local', '-noreset'], pass_fds=[w], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    os.close(w)
    with open(r) as f: n = f.readline().strip()                 # ...the whole line: a server whose reader left after the number ends on the rest
    try:
        subprocess.run(['xhost', f'+si:localuser:{pwd.getpwuid(os.getuid()).pw_name}'], env={**os.environ, 'DISPLAY': f':{n}', 'XAUTHORITY': str(auth)}, check=True, timeout=20, stdout=subprocess.DEVNULL)
        yield f'@/tmp/.X11-unix/X{n}'
    finally: p.terminate(); p.wait(10)

@walled
def test_his_screen_cannot_be_reached(his_screen):
    assert here(his_screen) == {his_screen: 'LET IN'}, 'any program of his is let in, with no cookie'
    assert dialled(his_screen)[0] == {his_screen: 'ConnectionRefusedError'}

@walled
def test_no_socket_of_his_without_a_folder_can_be_reached(him):
    "A name that is no file: an X server's, a session bus's, a desktop's. None is hidden one by one: the agent's network has none of them, whenever it is made. Nor a file right in a folder on the way to a secret."
    up = []
    def listen(n): s = socket.socket(socket.AF_UNIX); s.bind('\0' + n if n[:5] == '/tmp/' else n); s.listen(1); up.append(s); return ('@' if n[:5] == '/tmp/' else '') + n
    try:
        was = listen(f'/tmp/dbus-{os.getpid()}'); assert here(was) == {was: 'reached'}
        assert dialled(was, listen(f'/tmp/.ICE-unix/{os.getpid()}')) == [{a: 'ConnectionRefusedError' for a in (was, f'@/tmp/.ICE-unix/{os.getpid()}')}, []]
        mine = listen(str(him / 'a.sock')); assert here(mine) == {mine: 'reached'} and dialled(mine)[0] == {mine: 'FileNotFoundError'}
    finally: [s.close() for s in up]

@walled
def test_the_system_bus_cannot_be_reached(him):
    bus = '/run/dbus/system_bus_socket'
    if not os.path.exists(bus): (pytest.fail if PROOF else pytest.skip)('no system bus here')
    assert here(bus) == {bus: 'reached'}
    got = dialled(bus, '/var' + bus, '/run/systemd/private')[0]; assert set(got.values()) == {'FileNotFoundError'}, got        # ...systemd's own too: any user connects on 22.04

NET = r'''
import json, os, socket, subprocess, sys, time, urllib.error, urllib.request
a = json.loads(sys.argv[1]); out = {'net': os.readlink('/proc/self/ns/net')}
def tryit(k, f):
    try: out[k] = f()
    except urllib.error.HTTPError as e: out[k] = e.code
    except Exception as e: out[k] = repr(e)
def ask(path, tok='', post=None):
    q = urllib.request.Request(a['url'] + path, data=post, headers={'Content-Type': 'application/json', **({'X-Taskuary-Token': tok} if tok else {})})
    with urllib.request.build_opener(urllib.request.ProxyHandler({})).open(q, timeout=20) as r: return r.status
tryit('no token', lambda: ask('/api/tasks')); tryit('a wrong one', lambda: ask('/api/tasks', 'x' * 32)); tryit('its own', lambda: ask('/api/tasks', a['tok']))
tryit('a launch key', lambda: ask('/api/launch-key', post=b'{}')); tryit('a launch key with its own', lambda: ask('/api/launch-key', a['tok'], b'{}'))
def v6():
    if not a['v6']: return 'HI'
    s = socket.create_connection(('::1', a['v6']), 10); s.sendall(b'hi'); s.shutdown(1); return s.makefile().read()
tryit('v6', v6)
def big(): s = socket.create_connection(('127.0.0.1', a['big']), 10); return sum(map(len, iter(lambda: s.recv(65536), b'')))
tryit('big', big)
if a['out']: tryit('internet', lambda: urllib.request.urlopen('https://github.com', timeout=30).status)
s = socket.create_server(('127.0.0.1', 0)); print(json.dumps({**out, 'mine': s.getsockname()[1]}), flush=True)
s.settimeout(20); c = s.accept()[0]; c.sendall(b'from the agent'); c.close(); s.close()
p = a['late']                                              # ...a service of his that starts while it runs
for _ in range(100):
    try: print(socket.create_connection(('127.0.0.1', p), 5).recv(9).decode(), flush=True); break
    except OSError: time.sleep(0.1)
'''
@walled
def test_its_network_is_its_own_and_reaches_what_it_works_with(him, monkeypatch):
    """The internet, Taskuary's own address - which lets no one in without a token, and hands an agent no key to the owner's page - a service of his on
    this computer, up before it or started since; and he reaches what the agent serves, as his browser does a sign-in's way back."""
    from taskuary import guard
    port = (s := socket.create_server(('127.0.0.1', 0))).getsockname()[1]; s.close()
    (him / '.taskuary/config.toml').write_text(f'[server]\nport = {port}\nagent_token = "agents-{"x" * 20}"\n')
    (him / '.taskuary/taskuary.db').unlink(); cfg = config.load()['server']; log = open(him / 'server.log', 'w')
    srv = subprocess.Popen([sys.executable, '-m', 'taskuary.cli', '--no-browser', '--port', str(port)], stdout=log, stderr=log, stdin=subprocess.DEVNULL,
                           env={k: v for k, v in os.environ.items() if not k.startswith('TASKUARY_TEST')} | {'TASKUARY_HOME': str(him / '.taskuary')})
    big = socket.create_server(('127.0.0.1', 0))
    try: v6 = socket.create_server(('::1', 0), family=socket.AF_INET6)
    except OSError: v6 = None if not PROOF else pytest.fail('no IPv6 here')
    late = (s := socket.create_server(('127.0.0.1', 0))).getsockname()[1]; s.close()
    def echo(): c = v6.accept()[0]; d = b''.join(iter(lambda: c.recv(99), b'')); c.sendall(d.upper()); c.close()     # ...answers once the other side has said it is done
    def much(): c = big.accept()[0]; c.sendall(b'x' * 20_000_000); c.close()
    for f in (*([echo] if v6 else []), much): threading.Thread(target=f, daemon=True).start()
    p = None
    try:
        assert until(lambda: heard(port), 20), (him / 'server.log').read_text()
        a = {'url': f'http://127.0.0.1:{port}', 'tok': guard.task_proof(cfg, 7), 'v6': v6 and v6.getsockname()[1], 'big': big.getsockname()[1], 'late': late, 'out': PROOF}
        p = spawn.agent([sys.executable, '-c', NET, json.dumps(a)], task='7', env={**os.environ, 'TASKUARY_TASK': '7'}, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
        said = p.stdout.readline(); got = json.loads(said) if said[:1] == '{' else pytest.fail(said + p.stdout.read()); print(got)
        assert {k: got.pop(k) for k in ('no token', 'a wrong one', 'its own', 'v6', 'big')} == {'no token': 401, 'a wrong one': 401, 'its own': 200, 'v6': 'HI', 'big': 20_000_000}
        assert got.pop('a launch key') == got.pop('a launch key with its own') == 403, 'the owner token is never an agent\'s'
        assert got.pop('internet', 200) == 200 and got['net'] != os.readlink('/proc/self/ns/net'), got
        assert until(lambda: heard(got['mine'])) == b'from the agent'
        with socket.create_server(('127.0.0.1', late)) as s: s.settimeout(20); c = s.accept()[0]; c.sendall(b'late'); c.close()
        assert p.stdout.readline() == 'late\n'
    finally:
        for x in (srv, p):
            if x: x.kill(); x.wait(10)
        for s in (v6, big): s and s.close()

@walled
@pytest.mark.parametrize('how', ['Stop', 'its first process alone', 'its own end'])
def test_its_network_ends_with_it(him, how):
    p = spawn.agent(['/bin/sh', '-c', 'setsid sleep 302 & echo up; read x'], task='7', stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True)
    assert p.stdout.readline() == 'up\n'
    kids = until(lambda: len(k := spawn._posix_kids(p.pid)) >= 5 and k) or []
    assert 'slirp4netns' in [Path(f'/proc/{k}/comm').read_text().strip() for k in kids], kids
    if how == 'Stop': p.kill()
    elif how == 'its own end': p.stdin.close()
    else: os.kill(p.pid, 9)
    p.wait(10); assert until(lambda: not any(spawn._stamps(kids).values())), [Path(f'/proc/{k}/cmdline').read_bytes() for k, v in spawn._stamps(kids).items() if v]

def test_network_door_releases_slirp_readiness_pipe(monkeypatch, tmp_path):
    import select
    from taskuary import sandbox_net

    source = put(tmp_path / 'listeners')
    monkeypatch.setattr(sandbox_net, 'LISTS', (str(source),))
    monkeypatch.setattr(sandbox_net, 'enter', lambda *_: None)
    ready, writer = os.pipe()
    pid, ask, lists = sandbox_net.door(-1, -1, writer)
    os.close(writer)
    try:
        assert lists
        assert select.select([ready], [], [], 2)[0] == [ready]
        assert os.read(ready, 1) == b''
    finally:
        ask.close()
        for fd in (ready, *lists): os.close(fd)
        os.waitpid(pid, 0)


def test_linux_denies_default_and_configured_profile_locations(monkeypatch, tmp_path):
    home = tmp_path / 'home'
    monkeypatch.setenv('HOME', str(home))
    monkeypatch.setenv('XDG_CONFIG_HOME', str(tmp_path / 'config'))
    monkeypatch.setenv('XDG_DATA_HOME', str(tmp_path / 'data'))
    monkeypatch.setenv('CHROME_CONFIG_HOME', str(tmp_path / 'chrome'))
    monkeypatch.setenv('CHROME_USER_DATA_DIR', str(tmp_path / 'profile'))
    protected = {home / '.config/google-chrome-canary', home / '.local/share/keyrings', tmp_path / 'config/gh',
                 tmp_path / 'config/chromium', tmp_path / 'data/keyrings', tmp_path / 'chrome/google-chrome-for-testing',
                 tmp_path / 'profile'}
    assert protected <= set(map(Path, sandbox.denied()))
    monkeypatch.setenv('XDG_CONFIG_HOME', 'relative')
    assert not any(path.startswith('relative/') for path in sandbox.denied())


def test_what_to_do_is_said_where_it_cannot_be_built(monkeypatch, tmp_path):
    "His own system's fix, in one line: the package, the one profile Ubuntu 24.04 asks for - never a protection switched off."
    monkeypatch.setattr(sl, '_OK', []); says = {}
    monkeypatch.setattr(sl, '_says', lambda f: says.get(f, ''))
    monkeypatch.setattr(sl, 'tool', lambda n: '')
    for rel, line in (('ID=ubuntu\nID_LIKE=debian', 'sudo apt install bubblewrap slirp4netns'), ('ID=fedora', 'sudo dnf install bubblewrap slirp4netns'),
                      ('ID=manjaro\nID_LIKE=arch', 'sudo pacman -S bubblewrap slirp4netns'), ('ID="rocky"\nID_LIKE="rhel centos fedora"', 'sudo dnf install bubblewrap slirp4netns'),
                      ('ID=nixos', 'the packages `bubblewrap slirp4netns`')):
        says['/etc/os-release'] = rel; assert line in sl.why_not() and '\n' not in sl.why_not(), rel
    monkeypatch.setattr(sl, 'tool', lambda n: n if n == 'bwrap' else ''); assert sl.why_not().startswith('slirp4netns, which') and 'bubblewrap' not in sl.why_not()
    monkeypatch.setattr(sl, 'tool', lambda n: f'/usr/bin/{n}'); monkeypatch.setattr(sl, '_base', lambda: [])
    monkeypatch.setattr(sl, '_run', lambda *a, **k: mock.Mock(returncode=1, stderr='bwrap: setting up uid map: Permission denied\n'))
    assert sl.why_not() == 'bubblewrap could not build the sandbox agents run in: bwrap: setting up uid map: Permission denied'
    says['/proc/sys/user/max_user_namespaces'] = '0'; assert 'are switched off on this system' in sl.why_not()
    says['/proc/sys/kernel/apparmor_restrict_unprivileged_userns'] = '1'; assert sl.APPARMOR in sl.why_not()
    assert 'sysctl' not in sl.APPARMOR and 'unconfined' not in sl.APPARMOR
    why = 'the network of the sandbox could not be made: slirp4netns could not open /dev/net/tun'
    monkeypatch.setattr(sl, '_run', lambda *a, **k: mock.Mock(returncode=125, stderr=why + '\n'))
    assert sl.why_not() == why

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
