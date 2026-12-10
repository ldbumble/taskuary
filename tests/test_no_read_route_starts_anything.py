"""A CLICK READS ONLY WHAT IS STORED (the owner, 2026-12-08, seeing his log: "why the heck is a chat over one agent opening other agents, and
settings table? ... Fix this forever please"). His restart's rail spawned Devin to list its models (20 s), a task open listed an AI card's
models over the network (6 s), the Assistant's chat refreshed a ChatGPT sign-in to do the same, and every one of them read the whole settings
table again and again. What only a process or the network can tell is kept behind the click (keptlists); a read reads it.

So EVERY GET route the server has - enumerated from the app, never hand-picked - is walked on a seeded home that looks like his: AI cards
switched on with keys, their CLIs installed, a mailbox and its calendar. Each request, and every thread it starts, must:
  - start no process,
  - make no network call,
  - start or warm no agent: no session, no kept CLI, no adapter started ahead, no harness look,
  - read the settings table at most once.
A route whose whole job is to reach out at his press (a sign-in's callback, a relay, an update) is named in REACHES with why - nothing else is."""
import sys, json, re, socket, sqlite3, subprocess, threading

import pytest

from taskuary import server
from taskuary.store import SQLiteStore

# ...routes whose job IS to reach out, at his press - never one a page load or a row's click makes
REACHES = {
    '/api/quit': 'stops the app',
    '/api/meetings/slots': "his Find times: the attendees' free and busy, asked of their calendars - nothing can keep them for anyone he names",
    '/api/update': 'his Update press: installs the new version',
    '/api/tasks/{tid}/diff': "his Changes drawer, asked only as he opens it: the checkout's diff as git says it now",
    '/relay/card-{cid}/{path:path}': "an AI card's relay: forwards an agent's call to its provider",
    '/api/ms/callback': "Microsoft's sign-in landing", '/api/google/files/callback': "Google's sign-in landing",
    '/api/google/calendar/callback': "Google's sign-in landing", '/api/quickbooks/callback': "Intuit's sign-in landing",
    '/api/zoho/callback': "Zoho's sign-in landing", '/api/linkedin/callback': "LinkedIn's sign-in landing", '/api/oauth/callback': 'a sign-in landing',
}
SETTINGS_SCAN = re.compile(r'\bFROM\s+setting\b(?!\s+WHERE)', re.I)


def _seed(s):
    tid = s.create_task({'Title': 'Send the census report', 'Status': 'open', 'Kind': 'general', 'Source': 'email'}, 'fixture')
    mid = s.add_message({'TaskId': tid, 'Status': 'routed', 'Channel': 'email', 'ExternalId': 'm-1', 'Subject': 'Census report',
                         'FromName': 'Erin Blake', 'FromEmail': 'erin@northwind.example', 'SourceName': 'alex@northwind.example',
                         'BodyText': 'Could you send the census report by Friday?', 'SentAt': '2026-12-08 09:00:00', 'Direction': 'in'})
    s.add_route(mid, tid, 'create', None, 'new', [], 'triage', verdict={'intent': 'task', 'summary': 'the census report'})
    s.set_setting('owner_email', 'alex@northwind.example', 'owner'); s.set_setting('calendar_enabled', '1', 'owner')
    ai = {}
    for t, conf in (('hipaa_ai', {'base_url': 'https://gateway.example/v1', 'model': 'gem-pro', 'light_model': 'gem-flash'}),
                    ('chatgpt', {}), ('openai', {'model': 'gpt-x'}), ('outlook', {'tenant_id': 'northwind.example', 'client_id': 'app-1'})):
        c = s.get_connector_by_type(t)
        if c:
            s.save_connector({'ConnectorId': c['ConnectorId'], 'Secret': 'k-' + 'x' * 30, 'Active': 1, 'ConfigJson': json.dumps(conf)}, 'owner')
            ai[t] = c['ConnectorId']
    sid = s.save_source({'Channel': 'email', 'Address': 'alex@northwind.example', 'ConnectorId': ai.get('outlook'), 'Active': 1}, 'owner')
    s.set_setting('triage_ai', f"connector:{ai['hipaa_ai']}", 'owner'); s.set_setting('default_brain', f"connector:{ai['hipaa_ai']}", 'owner')
    return {'task_id': tid, 'tid': tid, 'mid': mid, 'cid': ai['hipaa_ai'], 'connector_id': ai['hipaa_ai'], 'sid': sid, 'item_id': f'msg:{mid}',
            'n': 1, 'run': 1, 'rid': 1, 'run_id': 1, 'aid': 1, 'bid': 1, 'lid': 1, 'oid': 'x', 'key': 'x', 'kind': 'email', 'slug': 'x',
            'site': 'example.com', 'token': 'x', 'rel': 'x.txt', 'path': 'x', 'name': 'x'}


@pytest.fixture
def home(tmp_path, monkeypatch):
    from taskuary import harness, pathcache, terminal
    from taskuary.processing_startup import initialize
    s = SQLiteStore(str(tmp_path / 'home.db'))
    ids = _seed(s)
    initialize(s, live_state=[])                  # ...as the app's start leaves it
    monkeypatch.setattr(server, 'store', s)
    # ...and a coding agent at work in a git checkout, as his Board polls it (the owner's live log, 2026-12-08: /api/runs/live 8 s, in git status)
    from taskuary import acpcoding, spawn
    repo = tmp_path / 'ledger'; repo.mkdir(); (repo / 'a.txt').write_text('one', encoding='utf-8')
    for cmd in (['init', '-q'], ['add', '.'], ['-c', 'user.name=Alex Doyle', '-c', 'user.email=alex@northwind.example', 'commit', '-qm', 'one']):
        spawn.run([*spawn.git(str(repo)), *cmd], capture_output=True, timeout=30)
    (repo / 'a.txt').write_text('two', encoding='utf-8')
    run = acpcoding.ACPCoding(s, {}, ['claude-agent-acp'], [], str(repo), 'Fix the ledger', ids['task_id'], 'claude', 'claude')
    monkeypatch.setitem(terminal.SESSIONS, run.sid, run)
    # ...as on his computer: every AI CLI installed, the AI cards' harnesses on
    monkeypatch.setattr(pathcache, 'which', lambda cmd, *a, **k: str(tmp_path / f'{cmd}.exe'))
    # ...and as on CI's Mac, 2026-12-08: no card's package here yet - GET /api/mssql/drivers ran `pip install pyodbc` inside the request
    from taskuary import deps
    monkeypatch.setattr(deps, '_FETCHING', {}); monkeypatch.setattr(deps, 'installed', lambda p: False)
    monkeypatch.setitem(sys.modules, 'pyodbc', None)
    # ...and Codex set up with an MCP server of his, as on CI's Mac, 2026-12-10: GET /api/sendfilter parsed its config.toml on every read
    codex = tmp_path / 'codex'; codex.mkdir(); (codex / 'config.toml').write_text('[mcp_servers.ledger]\ncommand = "ledger-mcp"\n', encoding='utf-8')
    monkeypatch.setenv('CODEX_HOME', str(codex))
    yield s, ids
    s.close()


@pytest.fixture
def watched(home, monkeypatch):
    """What a request does beyond reading the store, counted - on its own thread and on every thread it starts."""
    import httpx, requests, urllib.request
    from taskuary import agents, clipool, concierge, general, harness, spawn
    s, _ = home
    got = {'process': [], 'network': [], 'agent': [], 'settings': []}
    def deny(kind, what, err=OSError):
        def f(*a, **k):
            import os, traceback          # ...said with where it came from: Taskuary's own frames, innermost first
            at = ' < '.join(f'{os.path.basename(x.filename)}:{x.lineno} {x.name}' for x in reversed(traceback.extract_stack()[:-1])
                            if f'taskuary{os.sep}' in x.filename and 'tests' not in x.filename)
            got[kind].append(f'{what(*a, **k)[-60:]} at {at[:300]}'); raise err(f'refused: {kind}')
        return f
    monkeypatch.setattr(subprocess, 'Popen', deny('process', lambda *a, **k: str(a[0] if a else k.get('args'))[:120]))
    monkeypatch.setattr(spawn, '_started', deny('process', lambda f, *a, **k: str(a[0] if a else k.get('args'))[:160]))
    monkeypatch.setattr(requests.sessions.Session, 'request', deny('network', lambda self, m, url, *a, **k: f'{m} {url}', requests.ConnectionError))
    monkeypatch.setattr(httpx.Client, 'send', deny('network', lambda self, r, *a, **k: str(r.url), httpx.ConnectError))
    monkeypatch.setattr(urllib.request, 'urlopen', deny('network', lambda url, *a, **k: str(getattr(url, 'full_url', url))))
    monkeypatch.setattr(socket, 'getaddrinfo', deny('network', lambda host, *a, **k: f'lookup {host}', socket.gaierror))
    for mod, name in ((clipool, 'warm'), (clipool, 'warm_with'), (agents, '_acp_ready'), (concierge, 'warm'), (harness, 'look_soon'),
                      (general, 'start_session')):
        monkeypatch.setattr(mod, name, lambda *a, _n=f'{mod.__name__}.{name}', **k: got['agent'].append(_n))
    # ...every statement on every connection the store reads with: a whole read of the settings table is counted
    trace = lambda q: SETTINGS_SCAN.search(q) and got['settings'].append(q[:80])
    real_connect = sqlite3.connect
    def connect(*a, **k):
        cx = real_connect(*a, **k); cx.set_trace_callback(trace); return cx
    monkeypatch.setattr(sqlite3, 'connect', connect)
    with s._readers_lock:
        for cx in s._readers: cx.close()
        s._readers.clear()
    for cx in (s.cx, s._rail_cx):
        if cx is not None: cx.set_trace_callback(trace)
    started, real_start = [], threading.Thread.start
    monkeypatch.setattr(threading.Thread, 'start', lambda self: started.append(self) or real_start(self))
    yield got, started
    for cx in (s.cx, s._rail_cx):
        if cx is not None: cx.set_trace_callback(None)


def _reads():
    for r in server.app.routes:
        if 'GET' in (getattr(r, 'methods', None) or ()) and r.path not in REACHES: yield r.path


def test_every_read_route_starts_nothing_and_reads_the_settings_at_most_once(home, watched):
    from fastapi.testclient import TestClient
    _, ids = home
    got, started = watched
    bad = []
    c = TestClient(server.app, base_url='http://127.0.0.1', headers={'X-Taskuary-Token': server.cfg['server'].get('token') or ''})
    for path in _reads():
        url = re.sub(r'{(\w+)(?::\w+)?}', lambda m: str(ids[m.group(1)]), path)
        for k in got: got[k].clear()
        started.clear()
        try: c.get(url, follow_redirects=False)
        except Exception as e: got.setdefault('raised', []).append(repr(e)[:120])
        for t in list(started): t.join(5)
        said = {k: v[:3] for k, v in got.items() if (v if k != 'settings' else len(v) > 1)}
        if said: bad.append(f'GET {path}: {said}')
    assert not bad, f'{len(bad)} read route(s) did more than read what is stored:\n' + '\n'.join(bad)


@pytest.mark.timeout(300)       # ...every GET route, three times
def test_every_read_route_read_again_with_nothing_written_recomputes_nothing(home, watched, monkeypatch):
    """A READ SERVES STORED STATE THAT WRITES KEEP CURRENT (the owner: "slow loading are normally bad design"; the replay on his data,
    2026-12-09: the rail rebuilt whole on every forced poll, 3 s apiece, a task's open scanned 3000 bodies per line, the cards were read per
    card every 5 s). So every GET route, read a second time with nothing written between, builds no rail, parses no config, walks no folder
    and reads the card list at most once - what it serves was kept by the first read or by the write that made it."""
    import os
    from fastapi.testclient import TestClient
    from taskuary import config, funnel, processing_unread
    from tests.waiting import until
    tomllib = config.tomllib
    s, ids = home
    did = {'rail': [], 'config': [], 'walk': [], 'cards': []}
    build, loads, walk = processing_unread.build, tomllib.loads, os.walk
    monkeypatch.setattr(processing_unread, 'build', lambda *a, **k: (k.get('keys') is None and did['rail'].append(1)) or build(*a, **k))
    monkeypatch.setattr(tomllib, 'loads', lambda *a, **k: did['config'].append(1) or loads(*a, **k))
    monkeypatch.setattr(os, 'walk', lambda *a, **k: did['walk'].append(str(a[0] if a else '')[-40:]) or walk(*a, **k))
    # ...a read of the card list or of one card by its id (a type's row with its secret is one indexed row), on any connection the store reads
    # with (watched's trace asks SETTINGS_SCAN of each)
    scan, cards_sql = SETTINGS_SCAN, re.compile(r'\bFROM\s+connector\s+(ORDER\b|WHERE\s+ConnectorId\b)', re.I)
    class Seen:
        def search(self, q): (cards_sql.search(q) and did['cards'].append(q[:60])); return scan.search(q)
    monkeypatch.setitem(globals(), 'SETTINGS_SCAN', Seen())
    monkeypatch.setattr(funnel, 'PILE_EVERY', 3600)     # ...what the clock moves (a row's age) is not a write: the walk takes longer than it
    c = TestClient(server.app, base_url='http://127.0.0.1', headers={'X-Taskuary-Token': server.cfg['server'].get('token') or ''})
    _, started = watched
    bad, url = [], lambda path: re.sub(r'{(\w+)(?::\w+)?}', lambda m: str(ids[m.group(1)]), path)
    # ...once over every route first, as a page's start does: what a first read of the home sets up (the Assistant's chat) is a write
    for path in _reads():
        started.clear()
        try: c.get(url(path), follow_redirects=False)
        except Exception: pass
        for t in list(started): t.join(5)
    assert did['rail'] and did['cards'], 'the counts see nothing: a first read builds the rail and reads the cards'
    for path in _reads():
        for _ in range(2):
            for v in did.values(): v.clear()
            started.clear()
            try: c.get(url(path), follow_redirects=False)
            except Exception: pass
            for t in list(started): t.join(5)
            until(lambda: not funnel.building(), 60)        # ...a rail the read left building behind it is that read's
        said = {k: v[:3] for k, v in did.items() if (len(v) > 1 if k == 'cards' else v)}
        if said: bad.append(f'GET {path}: {said}')
    assert not bad, f'{len(bad)} read route(s) recomputed on a second read with nothing written:' + chr(10) + chr(10).join(bad)

