"""A frozen copy (frozen.py): the real app on a copy of a home, looked at and nothing more - no poller, clock, agent or program starts, no
request but a read goes through, and no connection leaves the computer."""
import asyncio, os, socket, sys, threading, webbrowser
from subprocess import Popen as RealPopen          # the class, as the suite's guard never replaced it
import pytest
from pathlib import Path
from fastapi.testclient import TestClient
from taskuary import frozen, server

OWN = ('processing-membership', 'AnyIO', 'asyncio', '(run_blocking_portal)', '(_do_shutdown)')     # the store's own tick and the test client's


@pytest.fixture
def sealed():
    try: frozen.seal(); yield
    finally: frozen.unseal()


def test_the_switch_reads_the_environment(monkeypatch):
    monkeypatch.delenv(frozen.FLAG, raising=False); assert not frozen.enabled()
    for v in ('1', 'true', 'on'): monkeypatch.setenv(frozen.FLAG, v); assert frozen.enabled()
    monkeypatch.setenv(frozen.FLAG, '0'); assert not frozen.enabled()


def test_only_reads_go_through():
    assert not frozen.refuse('GET', '/api/tasks/7/conversation') and not frozen.refuse('HEAD', '/api/health')
    assert all(frozen.refuse(m, '/api/reviews/3/send') for m in ('POST', 'PUT', 'PATCH', 'DELETE'))
    assert not frozen.refuse('POST', '/assets/app.js')           # ...the page's own files are no door to the world
    assert not frozen.refuse('POST', '/api/walk/open') and not frozen.refuse('POST', '/api/tasks/7/assistant/seen')     # ...nor where he is
    assert frozen.refuse('POST', '/api/tasks/7/assistant/messages') and frozen.refuse('POST', '/api/walk/open/x')


def test_a_sealed_process_reaches_nothing_and_starts_nothing(sealed):
    with pytest.raises(OSError): socket.getaddrinfo('mail.northwind.example', 443)
    s = socket.socket()
    try:
        with pytest.raises(OSError, match='frozen'): s.connect(('203.0.113.7', 443))
    finally: s.close()
    async def connect():
        loop = asyncio.get_running_loop(); s = socket.socket(); s.setblocking(False)
        try: await loop.sock_connect(s, ('203.0.113.7', 443))
        finally: s.close()
    with pytest.raises(OSError, match='frozen'): asyncio.run(connect())
    with pytest.raises(OSError, match='frozen'): RealPopen([sys.executable, '-c', 'pass'])
    with pytest.raises(OSError, match='frozen'): os.system('echo hi')
    with pytest.raises(OSError, match='frozen'): webbrowser.open('https://vendor.example')
    assert frozen.local('127.0.0.1') and frozen.local('::1') and frozen.local('localhost') and not frozen.local('10.0.0.5')


def test_unseal_puts_every_door_back():
    was = (socket.socket.connect, socket.getaddrinfo, os.system, webbrowser.open, RealPopen._execute_child)
    frozen.seal(); frozen.unseal()
    assert (socket.socket.connect, socket.getaddrinfo, os.system, webbrowser.open, RealPopen._execute_child) == was
    assert 'connect' not in vars(socket.socket) or socket.socket.connect is was[0]


def test_the_frozen_lifespan_starts_no_poller_agent_or_program(monkeypatch, test_safety_events):
    monkeypatch.setenv(frozen.FLAG, '1')
    started, reached = [], []
    real_start = threading.Thread.start
    monkeypatch.setattr(threading.Thread, 'start', lambda self: (started.append(self.name), real_start(self))[1])
    for mod, name in ((server.spawn, 'close_left'), (server, 'resume_asking'), (server, 'catch_up_on_startup'), (server, '_start_new_walk'),
                      (server.backups, 'start'), (server.hub_term, 'recover_after_restart')):
        monkeypatch.setattr(mod, name, lambda *a, _n=name, **k: reached.append(_n))
    at = len(test_safety_events)
    try:
        with TestClient(server.app) as client:
            assert client.get('/api/health').status_code == 200
            r = client.post('/api/tasks', json={'Title': 'Ask Erin Blake about the ledger'})
            assert r.status_code == 403 and r.json().get('frozen')
    finally: frozen.unseal()
    assert not reached, f'the frozen start took steps that reach out or run: {reached}'
    assert not [e for e in test_safety_events[at:] if e[0] == 'lifespan boundary'], test_safety_events[at:]
    assert not [n for n in started if not any(o in n for o in OWN)], f'threads started on a frozen copy: {started}'


def test_a_frozen_copy_takes_every_secret_out_and_names_its_own_files(tmp_path):
    "tools/frozen_copy.py: the source read-only and left as it was; the copy's paths its own, its secrets gone - invented data throughout."
    import json, sqlite3
    sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'tools')); import frozen_copy
    src, out = tmp_path / 'home', tmp_path / 'audit' / 'home'; (src / 'attachments' / '7').mkdir(parents=True)
    (src / 'attachments' / '7' / 'slip.png').write_bytes(b'png')
    cx = sqlite3.connect(src / 'taskuary.db')
    cx.executescript("""CREATE TABLE connector(ConnectorId INTEGER PRIMARY KEY, Type TEXT, ConfigJson TEXT, Secret TEXT, Active INTEGER);
        CREATE TABLE agent(AgentId INTEGER PRIMARY KEY, Config TEXT); CREATE TABLE setting(Name TEXT, Value TEXT);
        CREATE TABLE signin_vault(Site TEXT, Secret TEXT); CREATE TABLE signin_token(TokenHash TEXT);
        CREATE TABLE attachment(AttachmentId INTEGER PRIMARY KEY, Path TEXT); CREATE TABLE chatlog(Id INTEGER PRIMARY KEY, Body TEXT);
        CREATE VIRTUAL TABLE note_fts USING fts5(text);""")
    cx.execute("INSERT INTO connector VALUES (1, 'imap', ?, 'hunter2', 1)", (json.dumps({'host': 'mail.northwind.example', 'password': 'p', 'oauth': {'refresh_token': 'r'}}),))
    cx.execute("INSERT INTO agent VALUES (1, ?)", (json.dumps({'cmd': 'claude', 'api_key': 'k'}),))
    cx.executemany("INSERT INTO setting VALUES (?, ?)", [('gateway_token', 't'), ('owner_name', 'Alex Doyle')])
    cx.execute("INSERT INTO signin_vault VALUES ('portal.northwind.example', 's')"); cx.execute("INSERT INTO signin_token VALUES ('h')")
    p = src / 'attachments' / '7' / 'slip.png'
    cx.execute("INSERT INTO attachment VALUES (1, ?)", (str(p),)); cx.execute("INSERT INTO chatlog VALUES (1, ?)", (json.dumps({'file': str(p)}),))
    cx.execute("INSERT INTO note_fts VALUES (?)", (str(p),)); cx.commit(); cx.close()
    before = (src / 'taskuary.db').read_bytes()
    got = frozen_copy.copy(src, out)
    assert (src / 'taskuary.db').read_bytes() == before and (out / 'attachments' / '7' / 'slip.png').exists()
    c = sqlite3.connect(out / 'taskuary.db')
    assert c.execute('SELECT Secret, Active FROM connector').fetchone() == ('', 0)
    cfg = json.loads(c.execute('SELECT ConfigJson FROM connector').fetchone()[0])
    assert cfg['password'] == '' and cfg['oauth']['refresh_token'] == '' and cfg['host'] == 'mail.northwind.example'
    assert json.loads(c.execute('SELECT Config FROM agent').fetchone()[0])['api_key'] == ''
    assert dict(c.execute('SELECT Name, Value FROM setting')) == {'gateway_token': '', 'owner_name': 'Alex Doyle'}
    assert not c.execute('SELECT * FROM signin_vault').fetchall() and not c.execute('SELECT * FROM signin_token').fetchall()
    assert c.execute('SELECT Path FROM attachment').fetchone()[0] == str(out.resolve() / 'attachments' / '7' / 'slip.png')
    assert json.loads(c.execute('SELECT Body FROM chatlog').fetchone()[0])['file'] == str(out.resolve() / 'attachments' / '7' / 'slip.png')
    with pytest.raises(SystemExit): frozen_copy.copy(src, src / 'inside')        # ...never a copy inside the home it copies
