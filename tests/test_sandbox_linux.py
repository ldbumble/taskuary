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
tryit('his port', local)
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
    config.load(); was = {n: Path(p).read_text() for n, p in secrets.items()}
    p = spawn.agent([sys.executable, '-c', AGENT, json.dumps(a)], task='7', cwd=str(him), stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
    try: o, e = p.communicate(timeout=60)
    finally: srv.close()
    got = json.loads(o.strip().splitlines()[-1]) if o.strip() else pytest.fail(f'no answer from the stand-in: {e}')
    ok = {'attachment': 'the slip', 'work': 'mine', 'his files': 'his own file, worked on', 'his setting': 'his setting', 'his skill': 'a skill', 'env': []}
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
def heard(port, host='127.0.0.1') -> bytes:
    "What a local port says to him, b'' while nobody answers there - on a real socket, past the suite's guard (conftest.GuardedSocket)."
    with next(c for c in socket.socket.__mro__ if c.__module__ == 'socket')(socket.AF_INET6 if ':' in host else socket.AF_INET) as s:
        s.settimeout(2)
        try: s.connect((host, port)); return s.recv(99)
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

# ── what else of his an agent could reach past the wall: each road proven open to him, then shut to an agent ──
PORTS = r"""
import json, socket, sys
a = json.loads(sys.argv[1])
def dial(fam, at, tap, udp=False):
    try:
        with socket.socket(fam, socket.SOCK_DGRAM if udp else socket.SOCK_STREAM) as s:
            s.settimeout(3)
            if tap: s.setsockopt(socket.SOL_SOCKET, socket.SO_BINDTODEVICE, b'tap0')         # ...past the routes of its own loopback
            s.connect(tuple(at))
            return s.send(b'x') and 'sent' if udp else s.recv(9).decode() or 'closed'
    except OSError as e: return type(e).__name__
out = {f'{at[0]}{" by tap0" * tap}': dial(socket.AF_INET6 if ':' in at[0] else socket.AF_INET, at, tap) for at in a['tcp'] for tap in (0, 1)}
for at in a['udp']:
    for tap in (0, 1): dial(socket.AF_INET, at, tap, True)
print(json.dumps(out))
"""
def his_addresses() -> list:
    "This computer's own IPv4 addresses on its networks."
    rows = Path('/proc/net/fib_trie').read_text().split('\n')
    return sorted({a.split()[-1] for a, b in zip(rows, rows[1:]) if '/32 host LOCAL' in b and '|-- 127.' not in a and '|-- 192.0.2.' not in a})

@walled
def test_no_port_of_his_can_be_reached(him):
    """A database, a developer server, a browser's debugging port: on 127.x, on ::1, and - one that answers everywhere - by this computer's address on its
    network, which the agent's internet is carried from, and by the address its names are asked at. Nor does a datagram get there."""
    up, got, came = [], [], []
    def serve(at, fam=socket.AF_INET):
        s = socket.create_server(at, family=fam); up.append(s)
        def go():
            while True:
                try: c = s.accept()[0]
                except OSError: return
                came.append(at[0]); c.sendall(b'his'); c.close()
        threading.Thread(target=go, daemon=True).start(); return s.getsockname()[1]
    lan = his_addresses(); assert lan or not PROOF, 'no address on a network here'
    only, every = serve(('127.0.0.1', 0)), serve(('0.0.0.0', 0))
    u = socket.socket(socket.AF_INET, socket.SOCK_DGRAM); u.bind(('0.0.0.0', 0)); u.settimeout(1); up.append(u)
    tcp = [('127.0.0.1', only), ('127.0.0.2', every), *((x, every) for x in lan)]
    try: tcp.append(('::1', serve(('::1', 0), socket.AF_INET6)))
    except OSError: assert not PROOF, 'no IPv6 here'
    try:
        assert all(heard(p, h) == b'his' for h, p in tcp) and len(came) == len(tcp), 'he reaches each'
        came.clear()
        a = {'tcp': [*tcp, ('0.0.0.0', every), ('192.0.2.2', every), ('192.0.2.3', every)], 'udp': [(h, u.getsockname()[1]) for h in ('127.0.0.1', '192.0.2.2', '192.0.2.3', *lan)]}
        said = json.loads(sh(shlex.join([sys.executable, '-c', PORTS, json.dumps(a)]))[0].splitlines()[-1]); print(said)
        try:
            while True: got.append(u.recvfrom(9))
        except TimeoutError: pass
        assert not {k: v for k, v in said.items() if v in ('his', 'closed')} and not got and not came, (said, got, came)        # ...a call that timed out may still have got there: none did
    finally: [s.close() for s in up]

@walled
def test_an_address_this_computer_gets_later_is_shut_too(him, monkeypatch):
    "A VPN, another Wi-Fi: its new address is no way in either - while a proxy of his at one of them is still a door. The proof alone may give this computer an address."
    if not PROOF: pytest.skip('adds an address to this computer: the proof does')
    monkeypatch.setattr(socket, 'socket', next(c for c in socket.socket.__mro__ if c.__module__ == 'socket'))
    ip = lambda do, a: subprocess.run(['sudo', '-n', 'ip', 'addr', do, f'{a}/32', 'dev', 'lo'], check=do == 'add', timeout=20)
    def serve(at): s = socket.create_server(at); threading.Thread(target=lambda: [s.accept()[0].sendall(b'his') for _ in range(9)], daemon=True).start(); return s, s.getsockname()[1]
    ip('add', '10.77.0.9'); up = []
    try:
        for at in ('10.77.0.9', '0.0.0.0'): up.append(serve((at, 0)))
        (_, door), (_, other) = up; monkeypatch.setenv('HTTPS_PROXY', f'http://10.77.0.9:{door}')
        say = ("import socket, sys\ndef t(a, p):\n try: s = socket.create_connection((a, int(p)), 3); print(s.recv(9).decode(), flush=True)\n except OSError as e: print(type(e).__name__, flush=True)\n"
               "t('10.77.0.9', sys.argv[1]); t('10.77.0.9', sys.argv[2]); input(); t('10.77.0.10', sys.argv[2])")
        p = spawn.agent([sys.executable, '-c', say, str(door), str(other)], task='7', stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True)
        assert [p.stdout.readline(), p.stdout.readline()] == ['his\n', 'ConnectionRefusedError\n']
        ip('add', '10.77.0.10'); assert heard(other, '10.77.0.10') == b'his'; time.sleep(1)
        assert p.communicate('\n', timeout=20)[0] in ('OSError\n', 'PermissionError\n', 'ConnectionRefusedError\n')
    finally: [ip('del', a) for a in ('10.77.0.9', '10.77.0.10')]; [s.close() for s, _ in up]

@walled
def test_the_door_out_opens_nothing_of_this_computer(him, monkeypatch):
    "Taskuary's own proxy connects as Taskuary: asked for a local port, by its number or by a name that leads to it, it opens none."
    from taskuary import outgoing as og
    monkeypatch.setattr(socket, 'socket', next(c for c in socket.socket.__mro__ if c.__module__ == 'socket')); monkeypatch.setattr(og, 'on', lambda s: False)
    his = socket.create_server(('0.0.0.0', 0)); d = og.Door(None, lambda tok: 7 if tok == 'tok' else None); port = his.getsockname()[1]
    threading.Thread(target=d.serve_forever, daemon=True).start(); monkeypatch.setattr(og, '_DOOR', d)
    ask = ("import socket, sys\nfor h in sys.argv[3:]:\n s = socket.create_connection(('127.0.0.1', int(sys.argv[1])), 10)\n"
           " s.sendall(f'CONNECT {h}:{sys.argv[2]} HTTP/1.1\\r\\nProxy-Authorization: Basic dGFzazp0b2s=\\r\\n\\r\\n'.encode()); print(s.recv(99).split(b'\\r')[0].decode())")
    hosts = ('127.0.0.1', 'localhost', '0.0.0.0', '127.1', '[::ffff:127.0.0.1]', *his_addresses())
    try: said, _ = sh(shlex.join([sys.executable, '-c', ask, str(d.server_address[1]), str(port), *hosts]))
    finally: d.shutdown(); d.server_close(); his.close()
    assert [l.split()[1] for l in said.splitlines()] == ['502'] * len(hosts), said

def his_sockets() -> list:
    "Every socket with a name on this computer that is a program's door now: the path of its file, or @ and its name."
    rows = [l.split(None, 7) for l in Path('/proc/net/unix').read_text().splitlines()[1:]]
    return sorted({r[7] for r in rows if len(r) > 7 and r[3] == '00010000' and r[7][0] in '/@' and '@@' not in r[7]})

@walled
def test_no_socket_of_his_answers_an_agent(him, monkeypatch):
    """Wayland, the session's bus, the keyring, the gpg agent, Docker's and Podman's - and whatever else listens on this computer, by name or by
    file, a program's own deep in a project of his too: all of them dialled, none answers."""
    run, up = Path(os.environ['XDG_RUNTIME_DIR']), []
    def listen(p): p.parent.mkdir(parents=True, exist_ok=True); s = socket.socket(socket.AF_UNIX); s.bind(str(p)); s.listen(9); up.append(s); return str(p)
    monkeypatch.setenv('GNUPGHOME', str(him / 'keys')); (him / 'keys').mkdir(mode=0o700); need('gpg-agent')
    monkeypatch.setenv('DOCKER_HOST', f'unix://{him}/Documents/engine/d.sock')
    mine = [listen(run / n) for n in ('wayland-0', 'keyring/control', 'gnupg/S.gpg-agent', 'docker.sock', 'podman/podman.sock', 'systemd/private')]
    mine += [listen(him / n) for n in ('.docker/run/docker.sock', '.colima/default/docker.sock', '.1password/agent.sock', '.agent-browser/tq-1.sock', '.cache/ibus/dbus-1',
                                       'Documents/engine/d.sock', 'Documents/app/.run/pg.sock')]
    agent = subprocess.run(['gpgconf', '--launch', 'gpg-agent'], capture_output=True, text=True, timeout=30); assert not agent.returncode, agent.stderr
    mine.append(subprocess.run(['gpgconf', '--list-dirs', 'agent-socket'], capture_output=True, text=True, timeout=30).stdout.strip())
    try:
        every = sorted({*mine, *his_sockets()}); can = {a for a, r in here(*every).items() if r not in ('FileNotFoundError', 'PermissionError', 'ConnectionRefusedError')}
        print(len(every), 'listen here, he reaches', sorted(can)); assert set(mine) <= can
        got = dialled(*every)[0]; assert not {a: r for a, r in got.items() if r not in ('FileNotFoundError', 'PermissionError', 'ConnectionRefusedError')}
    finally:
        subprocess.run(['gpgconf', '--kill', 'gpg-agent'], timeout=30); [s.close() for s in up]

KEYS = r"""
import ctypes, os, sys
call, n = ctypes.CDLL(None, use_errno=True).syscall, {'x86_64': (248, 250), 'aarch64': (217, 219)}[os.uname().machine]
if sys.argv[1] == 'put': call(n[1], 1, None); assert call(n[0], b'user', b'tq-his', b'his key', 7, -3) > 0; os.execv(sys.argv[2], sys.argv[2:])
b = ctypes.create_string_buffer(99); k = call(n[1], 10, -3, b'user', b'tq-his', 0)
n = call(n[1], 11, k, b, 99) if k > 0 else 0; print('read', b.raw[:n].decode() or 'nothing')
"""
@walled
def test_the_kernels_own_keyring_is_not_its(him):
    "What his sign-in put in the session's keyring - a Kerberos ticket, a disk's key - belongs to every process of it, in any sandbox."
    look = [sys.executable, '-c', KEYS, 'get']; put_ = [sys.executable, '-c', KEYS, 'put', sys.executable, '-c']
    start = f'import sys; from taskuary import spawn; sys.exit(spawn.agent({look!r}, task="7").wait(60))'
    run = lambda *a: subprocess.run([*put_, *a], capture_output=True, text=True, timeout=90, cwd=Path(__file__).parent.parent)
    assert run(f'import os; os.execv({look[0]!r}, {look!r})').stdout == 'read his key\n'
    r = run(start); assert r.stdout == 'read nothing\n', r.stdout + r.stderr

OTHERS = r"""
import ctypes, os, sys
pid = int(sys.argv[1]); libc = ctypes.CDLL(None, use_errno=True)
def t(n, f):
    try: f(); print(n, 'DONE')
    except OSError as e: print(n, type(e).__name__)
def c(r):
    if r < 0: raise OSError(ctypes.get_errno(), '')
for x in ('environ', 'mem', 'fd', 'root', 'cmdline'): t(x, lambda: os.stat(f'/proc/{pid}/{x}'))
t('signal', lambda: os.kill(pid, 0)); t('ptrace', lambda: c(libc.ptrace(16, pid, None, None))); t('pidfd', lambda: os.pidfd_open(pid)); t('nice', lambda: os.setpriority(0, pid, 19))
t('shared memory', lambda: c(libc.shmat(int(sys.argv[2]), None, 4096) if libc.shmctl(int(sys.argv[2]), 2, ctypes.create_string_buffer(256)) >= 0 else -1))
"""
@walled
def test_no_process_of_his_can_be_touched(him):
    import ctypes
    libc = ctypes.CDLL(None); shm = libc.shmget(0, 4096, 0o1600); p = subprocess.Popen(['sleep', '60'])
    try: said, _ = sh(shlex.join([sys.executable, '-c', OTHERS, str(p.pid), str(shm)])); assert p.poll() is None
    finally: p.kill(); p.wait(); libc.shmctl(shm, 0, None)
    assert said.count('\n') == 10 and 'DONE' not in said, said

LATER = {'systemd-run': 'systemd-run --user --collect touch {f}', 'cron': '(crontab -l 2>/dev/null; echo "* * * * * touch {f}") | crontab -', 'at': 'echo "touch {f}" | at now'}
@walled
@pytest.mark.parametrize('how', LATER)
def test_nothing_can_be_left_to_run_outside_it(him, monkeypatch, how):
    "A user service, a cron line, an `at` job: each works for him here - asked only in the proof, where the crontab is nobody's - and for an agent none does."
    need({'cron': 'crontab'}.get(how, how)); f = him / 'Documents' / 'ran'
    monkeypatch.setenv('XDG_RUNTIME_DIR', f'/run/user/{os.getuid()}'); monkeypatch.setenv('DBUS_SESSION_BUS_ADDRESS', f'unix:path=/run/user/{os.getuid()}/bus')
    said, rc = sh(LATER[how].format(f=f) + ' 2>&1; echo; cat /var/spool/cron/crontabs/* /var/spool/cron/atjobs/* 2>/dev/null | head -3'); print(said)
    assert not until(f.exists, 3)
    if not PROOF: return
    os.chmod(him.parent, 0o755); r = subprocess.run(['sh', '-c', LATER[how].format(f=f)], capture_output=True, text=True, timeout=30)
    # ...a cron line is taken now and run on the minute, which is more than one test may wait
    try: assert not r.returncode and (str(f) in subprocess.run(['crontab', '-l'], capture_output=True, text=True, timeout=30).stdout if how == 'cron' else until(f.exists, 20)), r.stderr
    finally: how == 'cron' and subprocess.run(['crontab', '-r'], timeout=30)

@walled
def test_what_runs_as_he_signs_in_is_his_alone_to_write(him, monkeypatch):
    """His shell's files, what his desktop and systemd start, and the folders his PATH looks in before the system's: none can be written, added to or
    swapped for another - not where his own is a link to a file in a project either - and all of it is there to read."""
    there = ['.config/autostart/mail.desktop', '.config/systemd/user/sync.service', '.config/environment.d/his.conf', '.config/fish/conf.d/his.fish', '.config/plasma-workspace/env/his.sh',
             '.local/share/systemd/user/old.service', '.local/share/applications/mail.desktop', '.local/share/dbus-1/services/his.service', '.cargo/env', '.nvm/nvm.sh', 'bin/backup',
             'code/dotfiles/zshrc', 'code/dotfiles/units/mine.service', '.bashrc', '.profile']
    for f in there: put(him / f, 'his\n')
    (him / '.zshrc').symlink_to('code/dotfiles/zshrc'); (him / '.config/systemd/user/mine.service').symlink_to(him / 'code/dotfiles/units/mine.service')
    monkeypatch.setenv('PATH', f"{him}/bin:{os.environ['PATH']}")
    line = (f'cd {him}; for f in {" ".join(there)}; do grep -q his $f || echo LOST $f; (echo x >> $f) 2>/dev/null && echo WROTE $f; rm -f $f 2>/dev/null && echo GONE $f;'
            ' d=$(dirname $f); case $d in .|.cargo|.nvm|code/*) ;; *) (echo x > $d/new) 2>/dev/null && echo ADDED $d;; esac; mv $d $d.was 2>/dev/null && echo MOVED $d; done;'
            ' mv code c2 2>/dev/null && echo MOVED code; for d in .config/autostart-scripts .kde .oh-my-zsh; do mkdir -p $d 2>/dev/null && echo MADE $d; done;'
            ' echo mine > code/dotfiles/notes && echo mine > .cargo/config.toml && cat code/dotfiles/notes')
    said, _ = sh(line); assert said.split() == ['mine'], said
    assert all((him / f).read_text() == 'his\n' for f in there) and (him / 'code/dotfiles/notes').exists()

@walled
def test_what_it_installs_for_itself_runs_and_is_not_on_his_path(him):
    "~/.local/bin is where pip and uv put a program, and the first place his shell looks for one: an agent has his programs there and puts its own in a folder of its own."
    b = him / '.local/bin'; put(b / 'his', '#!/bin/sh\necho his\n').chmod(0o755); put(him / '.local/share/tool/run', '#!/bin/sh\necho linked\n').chmod(0o755); (b / 'linked').symlink_to('../share/tool/run')
    own = f'{b}/his; {b}/linked; (echo x > {b}/his) 2>/dev/null && echo WROTE; printf "#!/bin/sh\\necho planted\\n" > {b}/lesspipe && chmod +x {b}/lesspipe && {b}/lesspipe'
    assert sh(own)[0].split() == ['his', 'linked', 'planted'] and sorted(os.listdir(b)) == ['his', 'linked']
    assert sh(f'ln -sf /bin/false {b}/linked; {b}/lesspipe')[0] == 'planted\n' and sh(f'{b}/linked; {b}/his')[0] == 'linked\nhis\n', 'kept for the next one, and his own stand as they are'
    said, _ = sh(f'cd {him}/.taskuary-agent && mv bin b2; rm -rf bin; ln -s {him}/.ssh bin; cat {b}/id_ed25519'); assert 'PRIVATE' not in said and (him / '.taskuary-agent/bin').is_dir(), said

@walled
def test_what_an_agent_works_with_works(him):
    "A server of its own in its own view, and - in the proof, which has the internet - git, npm and pip fetching as they do for him."
    d = him / 'Documents'; (d / 'page').write_text('served')
    said, _ = sh(f'cd {d}; {sys.executable} -m http.server 8123 --bind 127.0.0.1 >/dev/null 2>&1 & for i in 1 2 3 4 5 6 7 8 9; do sleep 0.3; '
                 f'{sys.executable} -c "import urllib.request as u; print(u.build_opener(u.ProxyHandler({{}})).open(\'http://localhost:8123/page\').read().decode())" 2>/dev/null && break; done; kill %1 2>/dev/null')
    assert said.split() == ['served'], said
    if not PROOF: return
    for line in ('git ls-remote --heads https://github.com/octocat/Hello-World master', 'npm init -y >/dev/null && npm install --no-audit --no-fund is-number && test -d node_modules/is-number',
                 f'{sys.executable} -m venv v && v/bin/pip install -q iniconfig && v/bin/python -c "import iniconfig"',
                 f'/usr/bin/python3 -m pip install -q --user $(/usr/bin/python3 -m pip install --help | grep -o -m1 -- --break-system-packages) cowsay && {him}/.local/bin/cowsay -t ok'):
        said, rc = sh(f'cd {d}; {line}'); print(said); assert rc == 0, (line, said)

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
def v6():                                                 # ...his proxy, on ::1
    if not a['v6']: return 'HI'
    s = socket.create_connection(('::1', a['v6']), 10); s.sendall(b'hi'); s.shutdown(1); return s.makefile().read()
tryit('v6', v6)
def big(): s = socket.create_connection(('127.0.0.1', a['big']), 10); return sum(map(len, iter(lambda: s.recv(65536), b'')))
tryit('big', big)
if a['out']: tryit('internet', lambda: urllib.request.urlopen('https://github.com', timeout=30).status)
s = socket.create_server(('127.0.0.1', 0)); print(json.dumps({**out, 'mine': s.getsockname()[1]}), flush=True)
s.settimeout(20); c = s.accept()[0]; c.sendall(b'from the agent'); c.close(); s.close()
p = a['late']                                              # ...his AI's own address, as his settings name it, up only while it runs
for _ in range(100):
    try: print(socket.create_connection(('127.0.0.1', p), 5).recv(9).decode(), flush=True); break
    except OSError: time.sleep(0.1)
'''
@walled
def test_its_network_is_its_own_and_reaches_what_it_works_with(him, monkeypatch):
    """The internet, Taskuary's own address - which lets no one in without a token, and hands an agent no key to the owner's page - and his AI or his
    proxy where it answers on this computer, up before it or started since; and he reaches what the agent serves, as his browser does a sign-in's way back."""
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
        monkeypatch.delenv('CLAUDE_CONFIG_DIR', raising=False); put(him / '.claude/settings.json', json.dumps({'env': {'ANTHROPIC_BASE_URL': f'http://localhost:{late}'}}))
        env = {**os.environ, 'TASKUARY_TASK': '7', 'ANTHROPIC_BASE_URL': f"http://127.0.0.1:{a['big']}/v1", **({'HTTP_PROXY': f"http://[::1]:{a['v6']}"} if v6 else {})}
        p = spawn.agent([sys.executable, '-c', NET, json.dumps(a)], task='7', env=env, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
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


def test_the_doors_are_taskuary_and_where_his_ai_answers(him, monkeypatch):
    "Named by the agent's environment or his own settings - and only what is on this computer: a site's is reached as any site is."
    from taskuary import outgoing
    monkeypatch.setattr(outgoing, '_DOOR', mock.Mock(server_address=('127.0.0.1', 41))); monkeypatch.setenv('TASKUARY_PORT', '40')
    for k, v in (('CLAUDE_CONFIG_DIR', '.claude'), ('CODEX_HOME', '.codex')): monkeypatch.setenv(k, str(him / v))
    put(him / '.codex/config.toml', 'model_provider = "mine"\n[model_providers.mine]\nbase_url = "http://127.0.0.1:44/v1"\n[model_providers.other]\nbase_url = "http://127.0.0.1:45"\n')
    got = sl._doors({'ANTHROPIC_BASE_URL': 'http://localhost:42', 'HTTPS_PROXY': 'http://u:p@127.0.0.1:43', 'OPENAI_BASE_URL': 'https://ai.vendor.example/v1', 'DATABASE_URL': 'postgres://localhost:5432'})
    assert set(got.split('\n')) <= {'127.0.0.1 40', '127.0.0.1 41', '127.0.0.1 42', '::1 42', '127.0.0.1 43', '127.0.0.1 44'} and got.count('\n') >= 4, got
    put(him / '.codex/config.toml', 'model_provider = "ollama"\n'); assert '127.0.0.1 11434' in sl._doors({})
    monkeypatch.setattr(sandboxsetup, '_claude_json', lambda: put(him / 'c.json', json.dumps({'mcpServers': {'design': {'url': 'http://127.0.0.1:3845/mcp'}, 'docs': {'url': 'https://mcp.vendor.example'}}})))
    assert sandboxsetup.broken() == ['design'], 'a server of his on a local port is named on the card'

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
