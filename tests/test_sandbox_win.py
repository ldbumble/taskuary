"""The Windows wall, on a real runner (docs/plans/agent-sandbox.md): a stand-in agent started through spawn.agent once he has set it up
cannot read the store, the wall's key, config.toml (his owner token) or a ~/.ssh key made after Set up; it can write its task folder and
his ordinary files, reach localhost and the internet, talk over its pipes - and Stop ends it and what it started.
These make a Windows user and change ACLs: they run only on a GitHub runner with SANDBOX_PROOF=1, never on a laptop."""
import json, os, socket, subprocess, sys, threading, time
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

def test_env_block_is_sorted_and_ends_twice():
    assert sw.env_block({'b': '1', 'A': '2'})[:].startswith('A=2\0b=1\0\0')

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
    if not sandbox.set_up():                                  # ...once: a second [sandbox] table is no TOML at all
        with open(home / 'config.toml', 'a', encoding='utf-8') as f: f.write('\n[sandbox]\nset_up = true\n')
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
