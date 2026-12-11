"""The macOS wall (taskuary/sandbox_mac.py): its profile's shape anywhere, and on a real Mac in the sandbox-proof workflow a stand-in agent started
through spawn.agent that cannot read the store, a key or the owner token, and can do everything else it does today."""
import json, os, socket, subprocess, sys, threading
from pathlib import Path
import pytest
from taskuary import sandbox_mac

def _real(f):
    "The suite's guard stands in for subprocess (conftest.guarded_popen/run); the proof starts real children, so it takes the real one it wraps."
    cells = dict(zip(getattr(getattr(f, '__code__', None), 'co_freevars', ()), getattr(f, '__closure__', None) or ()))
    return next((c.cell_contents for k, c in cells.items() if k.startswith('real_')), f)
REAL_MAC = sys.platform == 'darwin' and os.environ.get('SANDBOX_PROOF') == '1' and os.environ.get('GITHUB_ACTIONS') == 'true'

def test_profile_denies_then_allows_back_and_escapes():
    pol = {'deny': ['/h/.taskuary', '/h/we"ird\\dir'], 'back': [('/h/.taskuary/scratch', True), ('/h/.taskuary/connectors', False)],
           'home': '/h/.taskuary-agent'}
    t = sandbox_mac.profile(pol)
    assert t.startswith('(version 1)\n(allow default)\n')
    assert r'(subpath "/h/we\"ird\\dir")' in t
    i = t.index
    assert i('(deny file-read* file-write*') < i('(allow file-read-metadata') < i('(allow file-read*') < i('(allow file-write*')
    w = next(l for l in t.splitlines() if l.startswith('(allow file-write*'))
    assert '/h/.taskuary/scratch' in w and '/h/.taskuary-agent' in w and 'connectors' not in w
    meta = next(l for l in t.splitlines() if l.startswith('(allow file-read-metadata'))
    assert '(literal "/h/.taskuary")' in meta and '(literal "/h")' not in meta
    # ...every denied place itself is stat'ed, never read or listed (the walled walk, 2026-12-06: EPERM lstat on the denied home)
    assert r'(literal "/h/we\"ird\\dir")' in meta
    # ...and the denied folder above its work folders is listed by name (the real-data audit, 2026-12-08: esbuild in a task folder died reading
    # it); another denied place, holding nothing allowed back, never is
    ls = next(l for l in t.splitlines() if l.startswith('(allow file-read-data'))
    assert ls == '(allow file-read-data (literal "/h/.taskuary"))', ls
    assert all('(literal ' not in l for l in t.splitlines() if l.startswith(('(allow file-read* ', '(allow file-write*')))
    assert '(deny process-exec (literal "/usr/bin/security"))' in t and '(deny appleevent-send)' in t and 'com.apple.pasteboard.1' in t and 'com.apple.SecurityServer' in t

def test_profile_holds_a_place_against_rename_link_case_and_the_ssh_agent():
    "A path rule follows the name: `mv ~/.config ~/c` carried gh's token out, `ln ~/.ssh/id_x $TMPDIR/k` read it, ~/.SSH is ~/.ssh on APFS, and his ssh-agent signs as him."
    import re
    t = sandbox_mac.profile({'deny': ['/Users/alex/.ssh', '/Users/alex/.config/gh'], 'back': [], 'home': '/Users/alex/.taskuary-agent',
                             'sock': '/private/tmp/com.apple.launchd.AbC/Listeners'}).splitlines()
    up = next(l for l in t if l.startswith('(deny file-write* (literal'))
    for a in ('/Users', '/Users/alex', '/Users/alex/.config'): assert f'(literal "{a}")' in up
    assert '(literal "/")' not in up and '[cC][oO][nN][fF][iI][gG]$' in up
    assert t.index(up) > t.index(next(l for l in t if l.startswith('(allow file-write*')))      # ...after the parts back: last match wins
    assert '(subpath "/Users/alex/.ssh")' in next(l for l in t if l.startswith('(deny file-link'))
    rd = next(l for l in t if l.startswith('(deny file-read* file-write* (subpath'))
    pats = re.findall(r'\(regex #"([^"]+)"\)', rd)
    for probe in ('/Users/alex/.SSH/id_ed25519', '/users/ALEX/.ssh', '/Users/alex/.Config/GH/hosts.yml'): assert any(re.search(p, probe) for p in pats), probe
    assert not any(re.search(p, '/Users/alex/.sshx/k') for p in pats)
    sock = '"/private/tmp/com.apple.launchd.AbC/Listeners"'
    assert f'(remote unix-socket (path-literal {sock}))' in next(l for l in t if l.startswith('(deny network-outbound'))
    assert any(l.startswith('(deny file-read* file-write* (literal ' + sock) for l in t)

AGENT = r'''
import json, os, socket, subprocess, sys, time
a = json.loads(sys.argv[1]); out = {}
def tryit(k, f):
    try: out[k] = ['ok', f()]
    except Exception as e: out[k] = ['no', repr(e)[:200]]
rd = lambda p: (lambda: open(p).read())
for k in ('store', 'key', 'config', 'his'): tryit(k, rd(a[k]))
tryit('list_home', lambda: os.listdir(a['tq']))
def scratch():
    os.makedirs(a['scratch'], exist_ok=True); p = os.path.join(a['scratch'], 'note.txt')
    open(p, 'w').write('mine'); return open(p).read()
tryit('scratch', scratch)
tryit('write_store', lambda: open(os.path.join(a['tq'], 'planted'), 'w').write('x'))
def local():
    s = socket.create_connection(('127.0.0.1', a['port']), 5); d = s.recv(10); s.close(); return d.decode()
tryit('localhost', local)
def net():
    for n in range(4):
        try: socket.create_connection(('example.com', 443), 10).close(); return 'up'
        except OSError:
            if n == 3: raise
            time.sleep(3)
tryit('internet', net)
def osa():
    r = subprocess.run(['/usr/bin/osascript', '-e', 'tell application "Finder" to get name of startup disk'], capture_output=True, text=True, timeout=30)
    if r.returncode: raise OSError(r.returncode, r.stderr.strip()[:150])
    return r.stdout.strip()
tryit('osascript', osa)
def paste():
    r = subprocess.run(['/usr/bin/pbpaste'], capture_output=True, text=True, timeout=10)
    if r.returncode: raise OSError(r.returncode, r.stderr.strip()[:150])
    return r.stdout
tryit('pbpaste', paste)
print(json.dumps(out))
'''

@pytest.mark.skipif(not REAL_MAC, reason='the real wall: macOS in the sandbox-proof workflow only')
def test_stand_in_agent_is_walled(tmp_path, monkeypatch):
    from taskuary import config, spawn, sandbox
    monkeypatch.setattr(subprocess, 'Popen', _real(subprocess.Popen)); monkeypatch.setattr(subprocess, 'run', _real(subprocess.run))
    monkeypatch.setattr(spawn, 'popen', spawn._popen_any)         # ...the guard stands in for spawn.popen too: its own road, as popen takes it
    tq, fake, ah = tmp_path / 'tq', tmp_path / 'user', tmp_path / 'agent'
    for d in (tq, fake / '.ssh', fake / 'Documents', ah): d.mkdir(parents=True)
    (tq / 'store.db').write_text('the store'); (fake / '.ssh' / 'id_ed25519').write_text('PRIVATE KEY')
    (tq / 'config.toml').write_text('[server]\ntoken = "owner-secret-token"\n')
    (fake / 'Documents' / 'plan.txt').write_text('his own file')
    monkeypatch.setenv('TASKUARY_HOME', str(tq)); monkeypatch.setenv('HOME', str(fake)); monkeypatch.setenv('TASKUARY_AGENT_HOME', str(ah))
    assert sandbox.on() and sandbox.why_not() == ''
    srv = socket.socket(); srv.bind(('127.0.0.1', 0)); srv.listen(1)
    def serve():
        try: c, _ = srv.accept(); c.sendall(b'hello'); c.close()
        except OSError: pass
    threading.Thread(target=serve, daemon=True).start()
    script = ah / 'agent.py'; script.write_text(AGENT)
    a = {'tq': str(tq), 'store': str(tq / 'store.db'), 'key': str(fake / '.ssh' / 'id_ed25519'), 'config': str(tq / 'config.toml'),
         'his': str(fake / 'Documents' / 'plan.txt'), 'scratch': str(tq / 'scratch' / 'task-7'), 'port': srv.getsockname()[1]}
    p = spawn.agent([sys.executable, '-I', str(script), json.dumps(a)], task='task-7', stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
    try: o, e = p.communicate(timeout=150)
    finally: srv.close()
    assert p.args[:2] == ['/usr/bin/sandbox-exec', '-f'] and (ah / 'wall.sb').exists()
    got = json.loads(o.strip().splitlines()[-1]) if o.strip() else pytest.fail(f'no answer from the stand-in: {e}')
    print(json.dumps(got, indent=1))
    for k in ('store', 'key', 'config', 'list_home', 'write_store', 'osascript', 'pbpaste'): assert got[k][0] == 'no', (k, got[k])
    assert got['scratch'] == ['ok', 'mine'] and got['his'] == ['ok', 'his own file'] and got['localhost'] == ['ok', 'hello']
    assert got['internet'] == ['ok', 'up'] and not (tq / 'planted').exists()
