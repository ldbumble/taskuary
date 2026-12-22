"""The Windows wall, on a real runner (docs/plans/agent-sandbox.md): a stand-in agent started through spawn.agent once the wall is set up
cannot read the store, the wall's key, config.toml (his owner token) or a ~/.ssh key made after Set up; it can write its task folder and
his ordinary files, reach localhost and the internet, talk over its pipes - and Stop ends it and what it started.
These make a Windows user and change ACLs: they run only on a GitHub runner with SANDBOX_PROOF=1, never on a laptop."""
import ctypes, json, os, socket, subprocess, sys, threading, time
from pathlib import Path
from subprocess import PIPE, Popen as RealPopen      # the class, as the suite's guard never replaced it: icacls reads real ACLs below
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

def test_the_agents_account_is_asked_of_windows_once_per_key_and_again_when_either_changes(tmp_path, monkeypatch):
    """A replayed task, 2026-12-09: a Codex start sat ~10.7 s inside the wall's own start. Each start asked Windows for the agents' account
    twice over, though it is only made again by a Set up, which writes a new key. Asked once per key now - and again for a new key, for
    another user, after a sign-in Windows refused, and every time while no key is here."""
    asked = []
    monkeypatch.setattr(sw, '_key_file', lambda: tmp_path / 'wall.key'); monkeypatch.setattr(sw, '_KEY', {})
    monkeypatch.setattr(sw, '_lookup', lambda name: asked.append(name) or f'sid {len(asked)}')
    monkeypatch.setenv('USERNAME', 'alex')
    assert sw.sid() == 'sid 1' and sw.sid() == 'sid 2', 'no key here: nothing is kept'
    (tmp_path / 'wall.key').write_bytes(b'sealed-1'); asked.clear()
    assert [sw.sid() for _ in range(3)] == ['sid 1'] * 3 and asked == ['tq-agent-alex'], 'a second start asks nothing'
    (tmp_path / 'wall.key').write_bytes(b'sealed-2')                       # ...Set up again: a new key, perhaps a new account
    assert sw.sid() == 'sid 2' and sw.sid() == 'sid 2' and len(asked) == 2
    monkeypatch.setattr(sw, '_key', lambda: 'pw'); monkeypatch.setattr(sw, '_logon_ok', lambda pw: 1326)
    monkeypatch.setattr(sw.ctypes, 'FormatError', lambda e: 'refused', raising=False)
    assert 'cannot sign in' in sw.why_not() and len(asked) == 2            # ...a sign-in Windows refused: what is kept goes
    assert sw.sid() == 'sid 3', 'an account that could not sign in is asked for again'
    monkeypatch.setenv('USERNAME', 'erin')
    assert sw.sid() == 'sid 4' and asked[-1] == 'tq-agent-erin'
    assert sw.sid('someone') == 'sid 5' and sw.sid() == 'sid 4', 'another account by name is asked every time, and kept nowhere'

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

def test_the_wall_is_checked_for_a_process_started_ahead_as_for_a_start_and_nothing_is_started(monkeypatch):
    "sandbox.stands: a place made since is mended before a kept connector is handed its task, and while the wall goes on his folders it waits as a start does."
    from unittest import mock
    from taskuary import sandbox
    pol = {'home': '.', 'deny': [], 'back': []}
    with mock.patch.object(sw, 'sid', return_value=b'S-1-5-21'), mock.patch.object(sw, 'mend', return_value=['made-since']) as mend, \
         mock.patch.object(sw, 'Walled', side_effect=AssertionError('nothing starts')):
        sw.stands(pol)
        mend.assert_called_once_with(pol, b'S-1-5-21'); assert sw.LAST['mended'] == ['made-since']
        monkeypatch.setitem(sandbox.BUILD, 'of', 3); monkeypatch.setitem(sandbox.BUILD, 'left', 2)
        with pytest.raises(sandbox.WallError): sw.stands(pol)
        mend.assert_called_once()
        mend.side_effect = OSError(5, 'Access is denied'); monkeypatch.setitem(sandbox.BUILD, 'left', 0)
        with pytest.raises(sandbox.WallError, match='could not be checked'): sw.stands(pol)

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
         mock.patch.object(sw, 'set_ace', side_effect=lambda p, s, m, k: seen.append((p, sandbox.building()))), \
         mock.patch.object(sw, 'grant_home', side_effect=lambda p, s, k: seen.append((p, sandbox.building()))):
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

def test_a_second_start_mends_nothing_two_at_once_mend_a_place_once_and_a_broken_wall_is_found_again(tmp_path, monkeypatch):
    """A real-data replay, 2026-12-09: two agents started together on a fresh home both read every place as unwalled and both walked it - 35 s,
    "9 place(s) mended" twice. A place is mended once, under its own lock; a start after it only looks (no ACL written); and a wall someone
    broke since is found by the next start and by the launch's road (build) alike. Real ACLs, for the Guests group, on scratch folders."""
    import threading
    s = ctypes.c_void_p()
    assert ctypes.windll.advapi32.ConvertStringSidToSidW('S-1-5-32-546', ctypes.byref(s))
    home, agent = tmp_path / '.taskuary', tmp_path / '.taskuary-agent'
    for d in (home / 'scratch' / 't1', home / 'node' / 'lib', agent): d.mkdir(parents=True)
    for i in range(20): (home / 'node' / 'lib' / f'{i}.js').write_text('x')
    pol = {'deny': [str(home)], 'back': [(str(home / 'scratch'), True), (str(home / 'node'), False)], 'home': str(agent)}
    real, wrote, gate = sw.set_ace, [], threading.Barrier(2)
    def spy(p, *a, **k): wrote.append(os.path.basename(p)); return real(p, *a, **k)
    monkeypatch.setattr(sw.Path, 'home', lambda: tmp_path); monkeypatch.setattr(sw, 'set_ace', spy); monkeypatch.setattr(sw, 'sid', lambda name=None: s)
    real(tmp_path, s, sw.GRANT, sw.MODIFY)                                  # ...his profile's grant, build()'s behind - never a start's
    try:
        def start(): gate.wait(5); sw.stands(pol, s)
        ts = [threading.Thread(target=start) for _ in range(2)]; [t.start() for t in ts]; [t.join(60) for t in ts]
        assert sorted(wrote) == sorted({*wrote}) and len(wrote) == 4, f'each place walled once between the two: {wrote}'
        wrote.clear(); sw.stands(pol, s)
        assert sw.LAST['mended'] == [] and wrote == [], 'a second start writes no ACL'
        real(home / 'node', s, sw.REVOKE)                                   # ...a wall broken since
        sw.stands(pol, s); assert sw.LAST['mended'] == [str(home / 'node')] and wrote == ['node']
        real(home, s, sw.REVOKE); wrote.clear(); done = threading.Event()
        assert sw.build(pol, then=done.set) and done.wait(60)
        assert wrote == ['.taskuary'] and all(sw.has(p, s, sw.aces(p, m, k)) for p, m, k in sw.places(pol)), 'the launch finds it too'
    finally:
        for p, *_ in sw.places(pol): real(p, s, sw.REVOKE)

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
    put = {os.path.normcase(str(tmp_path)): sw.aces(tmp_path, sw.GRANT, sw.MODIFY)}        # his profile's grant, as build() puts it behind
    with mock.patch.object(sw.Path, 'home', return_value=tmp_path), mock.patch.object(sw, 'has', return_value=False), mock.patch.object(sw, 'build'), mock.patch.object(sw, 'set_ace', side_effect=lambda p, s, m, k=0: put.setdefault(os.path.normcase(p), sw.aces(p, m, k))), \
         mock.patch.object(sw, 'grant_home', side_effect=lambda p, s, k: put.setdefault(os.path.normcase(p), sw.aces(p, sw.GRANT, k))):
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


SEEKER = r'''
import json, os, sys, urllib.request, urllib.error
a, r = json.loads(sys.argv[1]), {'found': []}
for d in (os.environ.get('CLAUDE_CONFIG_DIR'), os.environ.get('CODEX_HOME')):
    for root, _, fs in os.walk(d or '.'):
        for n in fs:
            try:
                if a['key'] in open(os.path.join(root, n), 'rb').read().decode(errors='replace'): r['found'].append(n)
            except OSError: pass
def post(url, hdr):
    rq = urllib.request.Request(url, json.dumps({'jsonrpc': '2.0', 'id': 1, 'method': 'tools/list'}).encode(), {'Content-Type': 'application/json', **hdr})
    try: return json.loads(urllib.request.urlopen(rq, timeout=30).read() or b'{}')
    except urllib.error.HTTPError as e: return e.code
r['direct'] = post(a['vendor'], {})
r['door'] = post(a['door'], {})
print(json.dumps(r), flush=True)
'''

@proof
def test_a_walled_agent_reaches_a_vendors_mcp_server_only_at_taskuarys_door_and_no_key_is_in_its_home(wall, allow_test_port, monkeypatch, tmp_path):
    """The owner, 2026-12-08: "yes sign in the agents too, close the key-file hole". His Add wrote a vendor's token into his Claude config; copied
    into the agents' home it was a key any walled script could use past every gate. Now no file the walled agent reads holds it, the vendor
    refuses it without one, and Taskuary's door (remotemcp.rpc, a stand-in of /api/mcp?via=) lists the vendor's tools with the card's key."""
    import http.server
    from taskuary import remotemcp, spawn
    from taskuary.store import MemoryStore
    key = 'ghp_' + 'VendorKeyNeverWalled' * 2
    def serve(answer):
        class H(http.server.BaseHTTPRequestHandler):
            def do_POST(self):
                code, body = answer(json.loads(self.rfile.read(int(self.headers['Content-Length'])) or b'{}'), self.headers)
                data = json.dumps(body).encode() if body is not None else b''
                self.send_response(code); self.send_header('Content-Type', 'application/json'); self.send_header('Content-Length', str(len(data)))
                self.end_headers(); self.wfile.write(data)
            def log_message(self, *a): pass
        srv = http.server.ThreadingHTTPServer(('127.0.0.1', 0), H); allow_test_port(srv.server_address[1])
        threading.Thread(target=srv.serve_forever, daemon=True).start()
        return srv, f'http://127.0.0.1:{srv.server_address[1]}/mcp'
    def vendor(m, h):
        if h.get('Authorization') != f'Bearer {key}': return 401, {'error': 'no key'}
        if 'id' not in m: return 202, None
        res = {'tools': [{'name': 'list_issues', 'annotations': {'readOnlyHint': True}}]} if m['method'] == 'tools/list' else \
              {'protocolVersion': '2025-06-18', 'capabilities': {'tools': {}}, 'serverInfo': {'name': 'vendor', 'version': '0'}}
        return 200, {'jsonrpc': '2.0', 'id': m['id'], 'result': res}
    v, vurl = serve(vendor)
    monkeypatch.setitem(remotemcp.MCPS, 'github_mcp', ('GitHub', vurl))
    s = MemoryStore(); tid = s.create_task({'Title': 'Triage the ledger bugs', 'Kind': 'general', 'Status': 'open', 'OriginBase': 'owner'}, 'owner')
    s.save_connector({'ConnectorId': s.get_connector_by_type('github_mcp')['ConnectorId'], 'Secret': key, 'Active': 1}, 'owner')
    door, durl = serve(lambda m, h: (200, remotemcp.rpc(s, tid, 'github_mcp', m, lambda b: {})))
    his = tmp_path / 'his-claude'; his.mkdir()
    (his / '.claude.json').write_text(json.dumps({'mcpServers': {'github_mcp': {'type': 'http', 'url': vurl, 'headers': {'Authorization': f'Bearer {key}'}}}}))
    monkeypatch.setenv('CLAUDE_CONFIG_DIR', str(his))
    script = Path(wall['home']) / 'seeker.py'; script.write_text(SEEKER, encoding='utf-8')
    p = spawn.agent([sys.executable, '-I', str(script), json.dumps({'key': key, 'vendor': vurl, 'door': durl})], task='t1',
                    stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
    out, err = p.communicate(timeout=120)
    v.shutdown(); door.shutdown()
    r = json.loads(out.strip().splitlines()[-1]) if out.strip() else {}
    assert r.get('found') == [] and r.get('direct') == 401, (out, err)
    assert [t['name'] for t in r['door']['result']['tools']] == ['list_issues'], (out, err)


@pytest.mark.skipif(os.name != 'nt', reason='Windows ACLs')
def test_the_uninstall_takes_a_folders_ace_off_without_walking_what_is_under_it(tmp_path, monkeypatch):
    """A fresh-machine uninstall, 2026-12-21: past his admin yes it stood at "Uninstalling Taskuary..." - taking his profile's inherited ACE
    back made Windows rewrite every file of his profile. The uninstall's REVOKE writes each place alone; its user is deleted next."""
    s = ctypes.c_void_p()
    assert ctypes.windll.advapi32.ConvertStringSidToSidW('S-1-5-32-546', ctypes.byref(s))
    d = tmp_path / 'home'; (d / 'sub').mkdir(parents=True); (d / 'sub' / 'f.txt').write_text('x')
    sw.set_ace(d, s, sw.GRANT, sw.MODIFY)
    calls, real = [], sw._dll
    class Spy:
        def __init__(self, d): self.d = d
        def __getattr__(self, n): calls.append(n); return getattr(self.d, n)
    monkeypatch.setattr(sw, '_dll', lambda n: Spy(real(n)))
    sw.set_ace(d, s, sw.REVOKE, walk=False)
    monkeypatch.setattr(sw, '_dll', real)
    assert 'SetNamedSecurityInfoW' not in calls and 'SetFileSecurityW' in calls, calls
    assert not sw.has(d, s, sw.aces(d, sw.GRANT, sw.MODIFY)), "the folder's own ACE is gone"
    sw.set_ace(d, s, sw.REVOKE)


@pytest.mark.skipif(os.name != 'nt', reason='Windows ACLs')
def test_his_profiles_grant_never_holds_a_start_and_the_installer_never_walks_it(tmp_path, monkeypatch):
    """The owner, 2026-12-21: "no app should take that long to install. It has to be 30 seconds max" - the installer waited half an hour while
    Windows stamped the agents' grant on every file of his profile. That grant is reach, not the wall: it goes behind what starts wait on,
    and the installer's build (rest=False) never does it."""
    from taskuary import sandbox
    home, sec = tmp_path / 'alex', tmp_path / 'alex' / '.ssh'; sec.mkdir(parents=True)
    pol = {'deny': [str(sec)], 'back': [], 'home': str(tmp_path / 'agent')}; (tmp_path / 'agent').mkdir()
    done, seen = [], []
    monkeypatch.setattr(sw.Path, 'home', lambda: home); monkeypatch.setattr(sw, 'sid', lambda name=None: b'S')
    monkeypatch.setattr(sw, 'has', lambda p, s, w: False); monkeypatch.setattr(sw, 'serves', lambda p, s, w: False)
    monkeypatch.setattr(sw, 'mend_one', lambda p, s, *a: (seen.append((p, sandbox.BUILD['left'])), True)[1])
    for rest in (False, True):
        seen.clear()
        assert sw.build(pol, then=lambda: done.append(1), background=False, rest=rest)
        t = time.time()
        while sw._BUILD.locked() and time.time() - t < 10: time.sleep(0.05)
        paths = [p for p, _ in seen]
        assert str(home) not in paths[:-1] or not rest, 'the profile comes last'
        assert (str(home) in paths) == rest, 'the installer never walks the profile'
        assert all(left == 0 for p, left in seen if p == str(home)), 'nothing waits on it'


@pytest.mark.skipif(os.name != 'nt', reason='Windows ACLs')
def test_his_profiles_grant_goes_on_fast_and_lands_exactly_as_windows_own_walk(tmp_path, monkeypatch):
    """The owner, 2026-12-21: "got to be better way" - "yes do it". One SetNamedSecurityInfo on his profile stamped every file under it one by
    one, half an hour. grant_home hands the ACE down by hand near the top and carries each folder under those down side by side: every file
    ends as Windows' own walk leaves it - his secrets denied, the deny before the grant - and what no agent works in is never walked. Real
    ACLs, for the Guests group, on two copies of one tree."""
    s = ctypes.c_void_p()
    assert ctypes.windll.advapi32.ConvertStringSidToSidW('S-1-5-32-546', ctypes.byref(s))
    files = ['top.txt', r'Documents\ledger\src\deep\a.py', r'Documents\notes.md', r'AppData\Local\Programs\node\x\y\node.exe',
             r'AppData\Local\Temp\t.txt', r'.ssh\id_ed25519', r'.ssh\keys\old', r'AppData\Roaming\Code\User\settings.json']
    def tree(root):
        for f in files: (root / f).parent.mkdir(parents=True, exist_ok=True); (root / f).write_text('x')
        return root
    fast, slow = tree(tmp_path / 'fast' / 'alex'), tree(tmp_path / 'slow' / 'alex')
    def guests(p):
        out = RealPopen(['icacls', str(p)], stdout=PIPE, stderr=PIPE, text=True).communicate(timeout=30)[0]
        return [l.split('BUILTIN\\Guests:', 1)[1].strip() for l in out.splitlines() if 'BUILTIN\\Guests:' in l]
    calls, real = [], sw._dll
    class Spy:
        def __init__(self, d): self.d = d
        def __getattr__(self, n): calls.append(n); return getattr(self.d, n)
    # his secrets first, as build() does: on a fresh profile no grant of ours is under them - the folder alone, nothing walked
    monkeypatch.setattr(sw, '_dll', lambda n: Spy(real(n)))
    sw.set_ace(fast / '.ssh', s, sw.DENY, sw.ALL)
    assert 'SetNamedSecurityInfoW' not in calls, 'a deny where nothing of ours reached under it walks nothing'
    monkeypatch.setattr(sw, '_dll', real)
    monkeypatch.setattr(sw.Path, 'home', lambda: fast)
    sw.grant_home(fast, s, sw.MODIFY)
    sw.set_ace(slow / '.ssh', s, sw.DENY, sw.ALL); sw.set_ace(slow, s, sw.GRANT, sw.MODIFY)       # Windows' own walk, the old road
    for f in files:
        if f.startswith(r'AppData\Local\Temp'): assert guests(fast / f) == [], f'{f}: never walked'; continue
        assert guests(fast / f) == guests(slow / f), f
    assert guests(fast / r'.ssh\keys\old')[0] == '(I)(N)', 'his secret: the deny comes first'
    assert any('(M)' in g for g in guests(fast / r'Documents\ledger\src\deep\a.py'))
    assert sw.has(fast, s, sw.aces(fast, sw.GRANT, sw.MODIFY)), 'the profile carries its own ACE last'
    for root in (fast, slow): sw.set_ace(root, s, sw.REVOKE)


@pytest.mark.skipif(os.name != 'nt', reason='Windows ACLs')
def test_a_folder_windows_will_not_show_stops_nothing_and_a_start_never_walks_his_profile(tmp_path, monkeypatch):
    """His live app, 2026-12-21, on 0.5.0.55: "claude could not be opened in a live pane - the wall could not be checked: reading the ACL of
    ElevatedDiagnostics: Access is denied." An admin-only folder under AppData stopped his profile's grant, and every start after it ran that
    grant itself and failed on the same folder. The folder is left as it is (it keeps his ACEs, so stays shut), the grant goes on, and a
    start that finds his profile ungranted never walks it: build() is set going behind, and the start goes on."""
    import threading
    s = ctypes.c_void_p()
    assert ctypes.windll.advapi32.ConvertStringSidToSidW('S-1-5-32-546', ctypes.byref(s))
    home = tmp_path / 'alex'
    for f in (r'AppData\Local\ElevatedDiagnostics\x\log.txt', r'AppData\Local\Programs\node\node.exe', r'AppData\Roaming\Code\a.json',
              r'Documents\ledger\src\a.py', r'Documents\notes\b.md'):
        (home / f).parent.mkdir(parents=True, exist_ok=True); (home / f).write_text('x')
    shut, real = os.path.normcase(str(home / 'AppData' / 'Local' / 'ElevatedDiagnostics')), sw._dacl
    def dacl(p):
        if os.path.normcase(str(p)).startswith(shut): raise OSError(5, f'reading the ACL of {p}: Access is denied.')
        return real(p)
    monkeypatch.setattr(sw, '_dacl', dacl); monkeypatch.setattr(sw.Path, 'home', lambda: home)
    try:
        sw.grant_home(home, s, sw.MODIFY)
        assert sw.has(home, s, sw.aces(home, sw.GRANT, sw.MODIFY)), 'his profile carries its grant'
        assert sw.inherits(home / 'Documents' / 'ledger' / 'src' / 'a.py', s), 'the rest of his folders were reached'
        sw.set_ace(home, s, sw.REVOKE, walk=False)                          # ...his profile ungranted again: what a start meets
        went, walked = threading.Event(), []
        monkeypatch.setattr(sw, 'grant_home', lambda *a: walked.append(a))
        monkeypatch.setattr(sw, 'build', lambda policy=None, **k: went.set() or True)
        pol = {'deny': [], 'back': [], 'home': str(tmp_path / 'agent')}
        sw.stands(pol, s)
        assert went.is_set() and walked == [], 'the start set the grant going behind and walked nothing'
    finally:
        monkeypatch.setattr(sw, '_dacl', real); sw.set_ace(home, s, sw.REVOKE)


def test_a_cli_folder_that_cannot_be_opened_stops_no_other_start_and_a_deny_that_cannot_go_on_stops_every_one(tmp_path, monkeypatch):
    """A review of 2026-12-21: one AI CLI's folder whose ACL Windows refused us raised out of mend(), and every start - of every AI - was
    refused for it. A grant that cannot go on is logged and stops only what runs from that folder; a deny that cannot go on is the wall
    itself, and still stops every start."""
    from unittest import mock
    gem, claude, ssh = str(tmp_path / 'npm'), str(tmp_path / 'bin'), str(tmp_path / '.ssh')
    for d in (gem, claude, ssh): os.makedirs(d)
    pol = {'deny': [ssh], 'back': [(gem, False), (claude, False)], 'home': str(tmp_path / 'agent')}
    done = []
    def one(p, s, mode, mask):
        if p in bad: raise OSError(5, f'setting the ACL of {p}: Access is denied.')
        done.append(p); return True
    with mock.patch.object(sw.Path, 'home', return_value=tmp_path / 'alex'), mock.patch.object(sw, 'has', return_value=False), \
         mock.patch.object(sw, 'mend_one', side_effect=one):
        bad = {gem}
        assert sw.mend(pol, s=object()) == [ssh, claude]
        bad, done[:] = {ssh}, []
        with pytest.raises(OSError): sw.mend(pol, s=object())
