"""The Windows wall, on a real runner (docs/plans/agent-sandbox.md): a stand-in agent started through spawn.agent once the wall is set up
cannot read the store, the wall's key, config.toml (his owner token) or a ~/.ssh key made after Set up; it can write its task folder and
his ordinary files, reach localhost and the internet, talk over its pipes - and Stop ends it and what it started.
These make a Windows user and change ACLs: they run only on a GitHub runner with SANDBOX_PROOF=1, never on a laptop."""
import ctypes, json, os, socket, subprocess, sys, threading, time
from pathlib import Path
import pytest

PROOF = os.name == 'nt' and os.environ.get('SANDBOX_PROOF') == '1' and os.environ.get('GITHUB_ACTIONS') == 'true'
if os.name == 'nt': from taskuary import sandbox_win as sw     # ...at collection: Walled subclasses the real Popen, before the suite's guard
pytestmark = pytest.mark.skipif(os.name != 'nt', reason='the Windows wall')
proof = pytest.mark.skipif(not PROOF, reason='makes a Windows user and changes ACLs: GitHub runner only (SANDBOX_PROOF=1)')

def test_user_name_fits_windows():
    os.environ['USERNAME'], old = 'Alex Doyle:northwind', os.environ.get('USERNAME')
    try: n = sw.user_name()
    finally: os.environ['USERNAME'] = old or ''
    assert n == 'tq-agent-Alex-Doyle-' and len(n) <= 20

def test_a_user_another_home_set_up_is_no_wall_here(tmp_path, monkeypatch):
    """The owner's live app, 2026-12-07: a walk's Set up (its own home) made the agents' Windows user; his home had no key. Every start read "the
    wall's key cannot be read by this account" and no step offered Set up. Where this home has no key, the wall is not set up here."""
    from unittest import mock
    monkeypatch.setattr(sw, '_key_file', lambda: tmp_path / 'wall.key')
    with mock.patch.object(sw, 'sid', return_value=b'S-1-5-21'):
        assert sw.why_not() == 'the wall agents run in is not set up on this computer yet'

def test_a_start_while_the_wall_goes_on_waits_and_says_it_starts_by_itself(monkeypatch):
    """The owner's machine, 2026-12-07: the wall went on his profile inside the admin prompt, 26 minutes at full priority, and the machine stood
    still. It goes on in the background now (build); a start meanwhile waits in the queue, told it starts by itself - never Set up again."""
    from unittest import mock
    from taskuary import sandbox, sandboxsetup
    monkeypatch.setitem(sandbox.BUILD, 'of', 3); monkeypatch.setitem(sandbox.BUILD, 'left', 2)
    with mock.patch.object(sw, 'sid', return_value=b'S-1-5-21'), mock.patch.object(sw, 'mend', side_effect=AssertionError('no wall is walked at a start')),          mock.patch.object(sandbox, 'platform', return_value='win'):
        with pytest.raises(sandbox.WallError) as e: sw.popen(['agent'], {'home': '.'})
        line = sandboxsetup.held(e.value)
    assert '1 of 3 done' in line and 'starts by itself' in line and 'Set up' not in line, line

def test_a_wall_in_an_older_stricter_shape_lets_starts_go_while_it_is_mended(monkeypatch):
    """The owner's live app, 2026-12-08: the deny on Taskuary's home changed shape (it may be listed now), and at his restart every agent was
    held "0 of 3 done" for the minutes the folder took - under a wall that already shut more. Starts wait only for a place not yet walled, and
    it goes first; the older shape is mended behind it."""
    import threading
    from unittest import mock
    from taskuary import sandbox
    pol, seen, done = {'deny': ['old', 'open'], 'back': [], 'home': 'agent'}, [], threading.Event()
    with mock.patch.object(sw, 'sid', return_value=b'S'), mock.patch.object(sw, 'has', return_value=False), \
         mock.patch.object(sw, 'serves', side_effect=lambda p, s, w: p in ('old', 'agent')), mock.patch.object(sw, '_dll'), \
         mock.patch.object(sw.os.path, 'lexists', return_value=True), mock.patch.object(sw.os.path, 'isdir', return_value=True), \
         mock.patch.object(sw, 'set_ace', side_effect=lambda p, s, m, k: seen.append((p, sandbox.building()))):
        assert sw.build(pol, then=done.set) and done.wait(10)
    assert [p for p, _ in seen if p != str(Path.home())][:2] == ['open', 'old'], seen
    assert dict(seen)['open'] and not dict(seen)['old'], 'starts wait for the open place only, never for the older shape'

def test_a_folder_s_own_ace_changes_without_walking_what_is_under_it(tmp_path, monkeypatch):
    """...and mending that shape writes the folder alone: what its children inherit is unchanged, so Windows walks nothing under it. Real ACLs,
    for the Guests group, on a scratch folder."""
    s = ctypes.c_void_p()
    assert ctypes.windll.advapi32.ConvertStringSidToSidW('S-1-5-32-546', ctypes.byref(s))
    d = tmp_path / 'home'; (d / 'sub').mkdir(parents=True); (d / 'sub' / 'f.txt').write_text('x')
    sw.set_ace(d, s, sw.DENY, sw.ALL)
    new = sw.aces(d, sw.DENY, sw.ALL & ~sw.LIST)
    assert not sw.has(d, s, new) and sw.serves(d, s, new)
    calls, real = [], sw._dll
    class Spy:
        def __init__(self, d): self.d = d
        def __getattr__(self, n): calls.append(n); return getattr(self.d, n)
    monkeypatch.setattr(sw, '_dll', lambda n: Spy(real(n)))
    sw.set_ace(d, s, sw.DENY, sw.ALL & ~sw.LIST)
    assert 'SetNamedSecurityInfoW' not in calls and 'SetFileSecurityW' in calls, calls
    monkeypatch.setattr(sw, '_dll', real)
    assert sw.has(d, s, new) and not sw.has(d, s, sw.aces(d, sw.DENY, sw.ALL)), 'the folder carries the new shape'
    sw.set_ace(d, s, sw.REVOKE)

def test_env_block_is_sorted_and_ends_twice():
    assert sw.env_block({'b': '1', 'A': '2'})[:].startswith('A=2\0b=1\0\0')

def test_a_part_allowed_back_resolves_through_its_denied_folder_and_its_siblings_stay_shut(tmp_path):
    """The walled walk, 2026-12-06: DENY ALL on Taskuary's home kept the agents' user from even a stat of it, and node stats every folder on the
    way to home/connectors/..., so Claude's connector died in every walled start ("EPERM lstat"). The ACEs mend() puts on, read the way Windows
    reads them (the object's own, deny before allow; then each ancestor's inherited, nearest first): through the denied folder to a part
    allowed back resolves, the folder itself is stat'ed and never listed, and what else is in it stays shut. No ACL is touched."""
    from unittest import mock
    STAT, LIST, READ_DATA = 0x80, 0x1, 0x1
    home, agent = tmp_path / '.taskuary', tmp_path / '.taskuary-agent'
    ssh = tmp_path / '.ssh'
    for d in (home / 'connectors' / 'claude', home / 'scratch', agent, ssh): d.mkdir(parents=True)
    (home / 'config.toml').write_text('owner token'); (ssh / 'id_ed25519').write_text('key')
    pol = {'deny': [str(home), str(ssh)],'back': [(str(home / 'connectors'), False), (str(home / 'scratch'), True)], 'home': str(agent)}
    put = {}
    with mock.patch.object(sw.Path, 'home', return_value=tmp_path), mock.patch.object(sw, 'has', return_value=False), mock.patch.object(sw, 'set_ace', side_effect=lambda p, s, m, k=0: put.setdefault(os.path.normcase(p), sw.aces(p, m, k))):
        sw.mend(pol, s=object())
    def allowed(path, bit) -> bool:
        p, chain = os.path.normcase(str(path)), []
        chain.append([(m, k) for m, k, i in put.get(p, []) if not i & sw.INHERIT_ONLY])
        for a in Path(p).parents: chain.append([(m, k) for m, k, i in put.get(os.path.normcase(str(a)), []) if i & sw.INHERIT])
        for level in chain:
            for want in (sw.DENY, sw.GRANT):
                if any(m == want and k & bit for m, k in level): return want == sw.GRANT
        return False
    # ...listed by name, as the folder above its work folders (the real-data audit, 2026-12-08: esbuild in a task folder died reading it)
    assert allowed(home, STAT) and allowed(home, LIST), 'the denied folder that holds work folders: stat it, list its names, pass through it'
    assert not allowed(ssh, LIST) and not allowed(ssh / 'id_ed25519', READ_DATA), 'a denied place holding nothing allowed back is never listed'
    for child in (home / 'connectors', home / 'connectors' / 'claude' / 'index.js', home / 'scratch' / 'note.md'):
        assert allowed(child, STAT) and allowed(child, READ_DATA), child
    for secret in (home / 'config.toml', home / 'taskuary.db', home / 'launch'): assert not allowed(secret, READ_DATA) and not allowed(secret, STAT), secret

AGENT = r'''
import json, os, socket, subprocess, sys, urllib.request
a, r = json.loads(sys.argv[1]), {}
def rd(p):
    try: return open(p, 'rb').read().decode()
    except OSError as e: return type(e).__name__
r['denied'] = {p: rd(p) for p in a['denied']}
try: os.listdir(a['home']); r['list_home'] = 'listed'
except OSError as e: r['list_home'] = type(e).__name__
os.makedirs(a['scratch'], exist_ok=True)
with open(os.path.join(a['scratch'], 'x.txt'), 'w') as f: f.write('scratch-ok')
r['scratch'] = rd(os.path.join(a['scratch'], 'x.txt'))
with open(a['mine'], 'a') as f: f.write('+agent')
r['mine'] = rd(a['mine'])
try: r['local'] = socket.create_connection(('127.0.0.1', a['port']), timeout=10).recv(5).decode()
except OSError as e: r['local'] = repr(e)
try: r['net'] = urllib.request.urlopen('https://example.com', timeout=30).status
except Exception as e: r['net'] = repr(e)
r['echo'] = sys.stdin.readline().strip()
kid = subprocess.Popen([sys.executable, '-I', '-c', 'import time; time.sleep(120)'])
r['kid'] = kid.pid
print(json.dumps(r), flush=True)
kid.wait()
'''

@pytest.fixture
def wall(tmp_path, monkeypatch, capsys):
    from taskuary import config, sandbox
    monkeypatch.setenv('TASKUARY_AGENT_HOME', str(tmp_path / 'agent'))
    home, me = config.home(), Path.home()
    (home / 'taskuary.db').write_text('store-secret', encoding='utf-8')
    (me / 'notes.txt').write_text('his', encoding='utf-8')
    pol = sandbox.policy()
    args = sw.prepare()
    assert args[args.index('--home') + 1] == str(home) and (home / 'wall.new').exists()
    t = time.monotonic()
    with capsys.disabled(): assert sw.main(args) == 0        # ...the elevated helper's own entry, in-process
    assert not (home / 'wall.new').exists()
    with capsys.disabled(): print(f'install {time.monotonic() - t:.2f}s (with its first sign-in)')
    # ...a secret made AFTER Set up: the next start walls it (mend)
    (me / '.ssh').mkdir(exist_ok=True); (me / '.ssh' / 'id_ed25519').write_text('ssh-secret', encoding='utf-8')
    yield pol
    with capsys.disabled(): print('uninstall:', sw.uninstall(pol))
    assert sw.sid() is None and not (Path(os.environ['TASKUARY_HOME']) / 'wall.key').exists()

@proof
def test_walled_agent_meets_the_wall(wall, allow_test_port, capsys):
    from taskuary import config, sandbox, spawn
    assert sandbox.on() and sandbox.why_not() == ''
    home, me = config.home(), Path.home()
    srv = socket.socket(); srv.bind(('127.0.0.1', 0)); srv.listen(1); port = allow_test_port(srv.getsockname()[1])
    threading.Thread(target=lambda: srv.accept()[0].sendall(b'hello'), daemon=True).start()
    script = Path(wall['home']) / 'agent.py'; script.write_text(AGENT, encoding='utf-8')
    a = {'denied': [str(home / 'taskuary.db'), str(home / 'wall.key'), str(home / 'config.toml'), str(me / '.ssh' / 'id_ed25519')],
         'home': str(home), 'scratch': str(home / 'scratch' / 't1'), 'mine': str(me / 'notes.txt'), 'port': port}
    t = time.monotonic()
    p = spawn.agent([sys.executable, '-I', str(script), json.dumps(a)], task='t1', stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                    stderr=subprocess.PIPE, text=True)
    with capsys.disabled(): print(f'start {time.monotonic() - t:.3f}s', sw.LAST)
    assert isinstance(p, sw.Walled)
    p.stdin.write('ping\n'); p.stdin.flush()
    line = p.stdout.readline()
    assert line, p.stderr.read()
    r = json.loads(line)
    assert all(v == 'PermissionError' for v in r['denied'].values()), r['denied']
    assert r['list_home'] == 'PermissionError'
    assert r['scratch'] == 'scratch-ok' and r['mine'] == 'his+agent'
    assert r['local'] == 'hello' and r['net'] == 200 and r['echo'] == 'ping'
    assert spawn.ours(p.pid) and spawn.ours(r['kid'])
    spawn.end(p)
    assert p.wait(timeout=15) is not None
    time.sleep(1)
    assert r['kid'] not in spawn._parents()

PANE = r"""
import os, sys
print('tty', sys.stdout.isatty(), os.get_terminal_size().columns)
try: open(sys.argv[1]).read(); print('read-the-store')
except OSError as e: print('walled', type(e).__name__)
print('heard', input())
print('cols', os.get_terminal_size().columns)
input()
"""

@proof
def test_a_walled_pane_is_a_pty_the_agents_user_makes(wall, capsys):
    "ConPTY cannot cross the start as another user: the relay makes the pty there - its output, his keys, its size, the wall, and Stop."
    from taskuary import config, spawn, terminal
    assert terminal._pty(False) is terminal._RelayPty
    script = Path(wall['home']) / 'pane.py'; script.write_text(PANE, encoding='utf-8')
    t = terminal._RelayPty([sys.executable, '-I', str(script), str(config.home() / 'taskuary.db')], wall['home'], 24, 80, env={'TASKUARY_TASK': 't1'})
    got = []
    def pump():
        while (s := t.read()): got.append(s)
    threading.Thread(target=pump, daemon=True).start()
    def wait(word, secs=25):
        end = time.monotonic() + secs
        while word not in ''.join(got) and time.monotonic() < end: time.sleep(0.1)
        assert word in ''.join(got), (word, ''.join(got)[-600:], t.alive())
    wait('walled PermissionError'); assert 'tty True 80' in ''.join(got) and 'read-the-store' not in ''.join(got)
    t.resize(30, 100); t.write('his-keys\r'); wait('heard his-keys'); wait('cols 100')
    assert isinstance(t.p, sw.Walled) and t.alive() and spawn.ours(t.p.pid)
    t.kill()
    assert t.p.wait(timeout=15) is not None and not t.alive()

@proof
def test_a_walled_gh_is_answered_by_taskuary_and_its_sign_in_never_enters_the_wall(wall, allow_test_port, monkeypatch):
    """The owner, 2026-12-08: "i need my github/sql stuff to just work". The walled shell's `gh` is the gate's launcher: it hands its line to
    Taskuary (here a stand-in of its door) and prints what came back - and the wall's environment holds no key of his card."""
    import http.server
    from taskuary import gate, spawn
    heard = []
    class Door(http.server.BaseHTTPRequestHandler):
        def do_POST(self):
            heard.append((self.path, json.loads(self.rfile.read(int(self.headers['Content-Length'])))))
            body = json.dumps({'rc': 0, 'out': 'stand-in ran it\n'}).encode()
            self.send_response(200); self.send_header('Content-Type', 'application/json'); self.send_header('Content-Length', str(len(body)))
            self.end_headers(); self.wfile.write(body)
        def log_message(self, *a): pass
    srv = http.server.HTTPServer(('127.0.0.1', 0), Door); port = allow_test_port(srv.server_address[1])
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    monkeypatch.setenv('GH_TOKEN', 'ghp_' + 'HisOwnKeyNeverWalled' * 2)
    exe = str(Path(gate.folder()) / 'gh.cmd')
    p = spawn.agent(['cmd', '/c', exe, 'pr', 'view', '25', '&', 'set', 'GH_TOKEN'], task='t1', stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True,
                    env={**os.environ, 'TASKUARY_URL': f'http://127.0.0.1:{port}', 'TASKUARY_TASK': '1'})
    out, err = p.communicate(timeout=120)
    srv.shutdown()
    assert 'stand-in ran it' in out, (out, err)
    assert heard and heard[0][0] == gate.HOST and heard[0][1]['argv'] == ['gh', 'pr', 'view', '25'], heard
    assert 'HisOwnKeyNeverWalled' not in out + err
