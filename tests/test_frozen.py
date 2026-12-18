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


def test_scrub_keeps_secret_containers_but_blanks_their_contents():
    from tools.frozen_copy import scrub
    config = {'tokens': ['one', {'value': 'two'}], 'credentials': {'value': 'three'}, 'host': 'example.invalid'}
    assert scrub(config) == {'tokens': ['', {'value': ''}], 'credentials': {'value': ''}, 'host': 'example.invalid'}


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


def test_a_folder_that_cannot_be_copied_leaves_no_secret_in_the_copy(tmp_path, monkeypatch):
    "A folder a live agent held stopped the copy after its database and before the strip: the copy kept every secret (the overnight audit, 2026-12-16)."
    import shutil, sqlite3
    sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'tools')); import frozen_copy
    src, out = tmp_path / 'home', tmp_path / 'audit' / 'home'; (src / 'scratch' / 'outputs' / 'TQ-7' / '.cache').mkdir(parents=True)
    (src / 'attachments').mkdir(); (src / 'attachments' / 'slip.png').write_bytes(b'png')
    cx = sqlite3.connect(src / 'taskuary.db')
    cx.execute("CREATE TABLE connector(ConnectorId INTEGER PRIMARY KEY, Type TEXT, ConfigJson TEXT, Secret TEXT, Active INTEGER)")
    cx.execute("INSERT INTO connector VALUES (1, 'imap', '{}', 'hunter2', 1)"); cx.commit(); cx.close()
    def held(*a, **k): raise PermissionError(5, 'Access is denied')
    monkeypatch.setattr(shutil, 'copytree', held)
    got = frozen_copy.copy(src, out)
    c = sqlite3.connect(out / 'taskuary.db')
    assert c.execute('SELECT Secret, Active FROM connector').fetchone() == ('', 0), 'the copy kept a secret'
    assert (out / 'attachments' / 'slip.png').exists() and any('TQ-7' in s for s in got['skipped']), 'one held folder ended the copy unsaid'


# ── a captured run (capture.py): the real app at work, and no write leaves ───────────────────────────────────────────────────────────
import json, smtplib, imaplib, urllib.request
from smtplib import SMTP as RealSMTP, SMTP_SSL as RealSMTP_SSL          # ...the classes, as the suite's guard never replaced them
from taskuary import capture


@pytest.fixture
def captured(tmp_path, monkeypatch):
    log = tmp_path / 'capture.jsonl'
    monkeypatch.setenv(capture.LOG, str(log)); monkeypatch.setenv('TASKUARY_AGENT_HOME', str(tmp_path / 'agent')); monkeypatch.setattr(smtplib, 'SMTP', RealSMTP); monkeypatch.setattr(smtplib, 'SMTP_SSL', RealSMTP_SSL)
    capture.CAUGHT.clear()
    try: capture.install(); yield log
    finally: capture.uninstall(); capture.CAUGHT.clear()


def test_a_capture_lets_reads_through_and_catches_every_write(monkeypatch):
    v = capture.verdict; monkeypatch.setenv('TASKUARY_PORT', '7787'); monkeypatch.delenv('TASKUARY_CAPTURE_LOCAL', raising=False)
    assert not v('GET', 'https://graph.microsoft.com/v1.0/me/messages') and not v('HEAD', 'https://vendor.example/x')
    assert not v('POST', 'http://127.0.0.1:7787/api/hooks/claude') and not v('POST', 'https://api.anthropic.com/v1/messages')
    assert v('POST', 'https://graph.microsoft.com/v1.0/me/sendMail', b'{}') and v('PATCH', 'https://api.github.com/repos/northwind/ledger/issues/3')
    assert v('DELETE', 'https://vendor.example/files/1') and v('PUT', 'https://vendor.example/x')
    gql = lambda q: json.dumps({'query': q}).encode()
    assert not v('POST', 'https://api.github.com/graphql', gql('query { viewer { login } }')) and not v('POST', 'https://api.linear.app/graphql', gql('{ issues { nodes { id } } }'))
    assert v('POST', 'https://api.github.com/graphql', gql('mutation { addComment(input: {}) { clientMutationId } }'))
    batch = lambda *ms: json.dumps({'requests': [{'id': str(i), 'method': m, 'url': '/me'} for i, m in enumerate(ms)]}).encode()
    assert not v('POST', 'https://graph.microsoft.com/v1.0/$batch', batch('GET', 'GET')) and v('POST', 'https://graph.microsoft.com/v1.0/$batch', batch('GET', 'POST'))
    assert not v('POST', 'https://graph.microsoft.com/v1.0/search/query', b'{}') and not v('POST', 'https://graph.microsoft.com/v1.0/me/calendar/getSchedule', b'{}')
    assert not v('POST', 'https://login.microsoftonline.com/common/oauth2/v2.0/token', b'grant_type=refresh_token')
    assert v('POST', 'https://auth.vendor.example/oauth/token', b'')                      # ...a token of a site whose refresh may end his live one
    assert not v('POST', 'https://slack.com/api/conversations.history') and v('POST', 'https://slack.com/api/chat.postMessage')
    assert v('GET', 'https://api.telegram.org/bot1/getUpdates')                             # ...a read that takes his live app's updates
    assert v('POST', 'https://unknown.vendor.example/anything')                             # ...fail closed
    # ...another program on this computer may be his own live one: his WhatsApp bridge sends as him
    assert v('POST', 'http://127.0.0.1:8977/send', b'{}') and not v('GET', 'http://127.0.0.1:8977/status')
    capture._AI.add('localhost:11434')
    try: assert not v('POST', 'http://localhost:11434/v1/chat/completions', b'{}') and v('POST', 'http://localhost:11435/x', b'{}')
    finally: capture._AI.discard('localhost:11434')


def test_a_captured_write_is_answered_and_never_sent(captured):
    import httpx, urllib3
    r = urllib3.PoolManager().request('POST', 'https://mail.northwind.example/send', body=b'{"to": "erin@northwind.example"}')
    assert r.status == 200 and json.loads(r.data)['ok']
    with pytest.raises(Exception): urllib3.PoolManager().request('GET', 'https://mail.northwind.example/inbox', retries=False)     # ...a read goes to the wire
    assert httpx.Client().post('https://vendor.example/pay', json={'amount': 5}).json()['status'] == 'captured'
    got = urllib.request.build_opener().open(urllib.request.Request('https://vendor.example/post', data=b'hello'))
    assert got.status == 200 and json.loads(got.read())['ok']
    rows = [json.loads(l) for l in captured.read_text(encoding='utf-8').splitlines()]
    assert [(x['host'], x['method'], x['path']) for x in rows] == [('mail.northwind.example', 'POST', '/send'), ('vendor.example', 'POST', '/pay'), ('vendor.example', 'POST', '/post')]
    assert rows[0]['digest'] and 'erin@northwind.example' in rows[0]['body'] and rows == capture.CAUGHT


def test_an_aws_read_over_post_goes_to_the_wire_and_a_held_write_is_answered_as_gone(captured):
    "AWS's query and JSON protocols read over POST: a describe held as 'a POST' was answered the stand-in, read as the service's own empty answer."
    boto3 = pytest.importorskip('boto3'); from botocore.config import Config
    cl = lambda svc: boto3.client(svc, region_name='us-east-1', aws_access_key_id='k', aws_secret_access_key='s', endpoint_url=f'https://{svc}.aws.invalid',
                                  config=Config(retries={'total_max_attempts': 1}, connect_timeout=2, read_timeout=2))
    reads = [(cl('cloudwatch').describe_alarms, {}), (cl('health').describe_events, {}), (cl('logs').start_query, dict(logGroupName='g', startTime=0, endTime=1, queryString='fields @message')),
             (cl('ce').get_cost_and_usage, dict(TimePeriod={'Start': '2026-01-01', 'End': '2026-01-02'}, Granularity='DAILY', Metrics=['UnblendedCost'])),
             (cl('athena').start_query_execution, dict(QueryString='SELECT 1'))]
    for f, kw in reads:
        with pytest.raises(Exception) as e: f(**kw)                 # ...nothing answers at .invalid: it went to the wire
        assert 'captured' not in str(e.value) and not capture.CAUGHT
    for n, (f, kw) in enumerate([(cl('cloudwatch').delete_alarms, dict(AlarmNames=['a'])), (cl('sns').publish, dict(TopicArn='arn:aws:sns:us-east-1:1:t', Message='hi')),
                                 (cl('athena').start_query_execution, dict(QueryString='DELETE FROM invoice'))], 1):
        assert f(**kw)['captured'] == [capture.CAUGHT[-1]['n']] and len(capture.CAUGHT) == n
    assert capture.BOTO.get() is None


def test_a_caught_upload_hands_back_an_address_and_its_put_is_caught_too(captured):
    "A post with a picture asks for an upload address first: the stand-in success carries one, so the press goes on to the post, which is kept."
    import urllib3
    pm = urllib3.PoolManager()
    v = json.loads(pm.request('POST', 'https://api.vendor.example/images?action=initializeUpload', body=b'{"owner": "urn:li:person:x"}').data)['value']
    assert v['uploadUrl'] and v['image']
    assert pm.request('PUT', v['uploadUrl'], body=b'PNG').status == 200
    assert json.loads(pm.request('POST', 'https://api.vendor.example/posts', body=json.dumps({'media': v['image']}).encode()).data)['status'] == 'captured'
    assert [x['method'] for x in capture.CAUGHT] == ['POST', 'PUT', 'POST']


from requests.sessions import Session
RealRequest = Session.request                                               # ...as the suite's guard never replaced it: a caught write never reaches the wire
def test_every_upload_a_press_makes_first_goes_on_to_its_post_when_caught(captured, tmp_path, monkeypatch):
    "The real upload roads against the stand-in: a picture, a video in its parts, another network's media id - each handed what its next step reads."
    from taskuary import linkedin, inboxes
    from tests.test_post_with_picture import mp4
    monkeypatch.setattr(Session, 'request', RealRequest); monkeypatch.setattr(linkedin, 'VIDEO_READY', 0)                        # ...the wait on LinkedIn reading the video is a read, and goes to the wire
    png, vid = tmp_path / 'chart.png', tmp_path / 'tour.mp4'
    png.write_bytes(b'\x89PNG' + b'\0' * 64); vid.write_bytes(mp4())
    cfg = {'token': 't', 'author': 'urn:li:person:ALEX1'}
    assert linkedin.upload_image(cfg, cfg['author'], png).startswith('urn:li:image:')
    assert linkedin.upload_video(cfg, cfg['author'], vid).startswith('urn:li:video:')
    ups = [x for x in capture.CAUGHT if x['method'] == 'PUT']
    assert sum(x['size'] for x in ups[1:]) == vid.stat().st_size, 'every byte of the video went to an address the stand-in named'
    j = inboxes._x_post({'ConfigJson': json.dumps(dict.fromkeys(inboxes.X_KEYS, 'k'))}, '/media/upload', files={'media': ('chart.png', png.read_bytes(), 'image/png')})
    assert (j.get('data') or {}).get('id') or j.get('media_id_string')
    assert not [x for x in capture.CAUGHT if x.get('sent')]

def test_a_sign_in_in_a_caught_write_never_reaches_the_log(captured):
    "A token refresh is a write the walk catches: its refresh token, kept in the log, would outlive the copy it was taken from."
    import httpx
    httpx.Client().post('https://auth.vendor.example/oauth/token', data={'grant_type': 'refresh_token', 'refresh_token': 'rt.1.secret', 'client_id': 'app'})
    httpx.Client().post('https://vendor.example/login', json={'user': 'erin', 'password': 'hunter2'})
    log = captured.read_text(encoding='utf-8')
    assert 'rt.1.secret' not in log and 'hunter2' not in log and log.count('[redacted]') == 2 and 'client_id=app' in log


def test_a_captured_mail_is_never_sent_and_a_mailbox_is_only_looked_at(captured):
    with smtplib.SMTP_SSL('smtp.northwind.example', 465, timeout=1, local_hostname='localhost') as s:   # ...never asks DNS this machine's name (a Mac runner's lookup hung 60 s)
        s.login('alex@northwind.example', 'pw'); s.sendmail('alex@northwind.example', ['erin@northwind.example'], 'Subject: Ledger\n\nDone.')
    m = imaplib.IMAP4.__new__(imaplib.IMAP4); m.host = 'imap.northwind.example'
    assert m.append('Sent', None, None, b'Subject: x') == ('OK', [b'captured']) and m.uid('STORE', '7', '+FLAGS', '(\\Seen)')[0] == 'OK'
    assert [(x['kind'], x['method']) for x in capture.CAUGHT] == [('smtp', 'SEND'), ('imap', 'APPEND'), ('imap', 'UID STORE')]
    assert 'erin@northwind.example' in capture.CAUGHT[0]['path']
    seen = []                                                               # ...and a mailbox opened to read is opened read-only: a fetch marks nothing read
    m._simple_command = lambda name, *a: (seen.append(name), ('OK', [b'']))[1]
    m.untagged_responses, m.state, m.is_readonly, m._untagged_response = {}, 'AUTH', False, lambda typ, dat, name: (typ, [b'3'])
    m._encoding = 'ascii'                                                   # ...what IMAP4.__init__ sets, read by a 3.13 select's mailbox name
    m.select('INBOX')
    assert seen == ['EXAMINE']


def test_a_push_or_a_host_write_taskuary_starts_is_never_run(captured, tmp_path):
    o = capture.outward
    assert o(['git', 'push']) and o(['C:/Program Files/Git/cmd/git.exe', '-C', 'x', '-c', 'a=b', 'push', 'origin', 'main']) and not o(['git', 'status'])
    assert o(['gh', 'pr', 'create', '--fill']) and o(['gh', '-R', 'northwind/ledger', 'issue', 'comment', '3']) and not o(['gh', 'pr', 'view', '3'])
    assert not o(['gh', 'api', 'repos/northwind/ledger']) and o(['gh', 'api', '-X', 'POST', 'repos/x']) and o(['gh', 'api', 'repos/x/issues', '-f', 'title=t'])
    assert o(['powershell', '-Command', 'git fetch; git push']) and not o(['cmd', '/c', 'gh issue list']) and not o(['claude', '-p', 'git push it'])
    assert o('git push origin main') and not o(['glab', 'mr', 'list'])
    p = RealPopen(['git', '-C', str(tmp_path), 'push']); assert p.wait() == 0          # ...not a repo: a git that ran would have failed
    from taskuary import shellgate
    assert shellgate.run_({'argv': ['git', 'push']}) == (0, '') and not shellgate.may({'Scope': 'admin'}, 'git_push')
    assert [x['why'] for x in capture.CAUGHT] == ['git push', 'a step his press runs']


def test_a_captured_sql_write_is_not_run_and_a_read_is(captured, tmp_path):
    from taskuary import db
    pytest.importorskip('sqlalchemy')
    cs = f'sqlite:///{(tmp_path / "ledger.db").as_posix()}'
    assert db.run_query({'conn_str': cs, 'query': 'SELECT 1 AS x'}, 5) == [{'x': 1}]
    assert db.run_query({'conn_str': 'mssql+pyodbc://ledger.northwind.example/db', 'query': 'DELETE FROM invoice', '_write': True}, 5) == [{'rows_affected': 0}]
    assert [(x['kind'], x['body']) for x in capture.CAUGHT] == [('sql', 'DELETE FROM invoice')]


@pytest.mark.parametrize('source', ['db', 'mssql'])
def test_captured_sql_card_says_the_write_never_ran(captured, source):
    from taskuary import db, mssql, proposals
    report = {'db': db, 'mssql': mssql}[source].run_report
    result = report({'query': 'UPDATE fixture SET amount = 1', '_write': True})
    assert [row['kind'] for row in capture.CAUGHT] == ['sql']
    assert proposals._ran(result, write=True) == {'headline': 'SQL write captured, not run', 'output': ''}


def test_a_post_through_the_browser_is_caught_and_reads_as_up(captured, monkeypatch):
    from taskuary import sitepost, cardqueue
    went = []
    monkeypatch.setattr(cardqueue, '_pressed', lambda r: {'text': 'Our new ledger is live', 'result': {}})
    monkeypatch.setattr(sitepost, 'compose', lambda p: 'https://social.example/compose')
    monkeypatch.setattr(sitepost, 'went', lambda *a: went.append(a) or True)
    sitepost.run(type('S', (), {'get_review': lambda self, rid: {'TaskId': 7}})(), 5)
    assert capture.CAUGHT[0]['kind'] == 'site' and capture.CAUGHT[0]['body'] == 'Our new ledger is live'
    assert [w[1:4] for w in went] == [(5, 7, f"https://captured.invalid/{capture.CAUGHT[0]['n']}")]       # ...said as up, the end a real Post reaches


# ── test targets (capture.gate): a write to one really goes, everything else is caught - default deny ─────────────────────────────────
BOX, LOGS = 'alex@northwind.example', 'logs@northwind.example'

@pytest.fixture
def targeted(captured, tmp_path, monkeypatch):
    f = tmp_path / 'targets.json'
    f.write_text(json.dumps({'mailboxes': [BOX, LOGS], 'recipients': [BOX, LOGS], 'readdress': True, 'github': ['northwind/testbed'], 'x': True,
                             'sql': [{'database': 'testbed'}]}), encoding='utf-8')
    monkeypatch.setenv(capture.TARGETS, str(f)); capture._TG.clear(); capture.PASSED.clear()
    yield captured
    capture._TG.clear(); capture.PASSED.clear()


def test_with_no_targets_every_write_is_caught(captured, monkeypatch):
    monkeypatch.delenv(capture.TARGETS, raising=False); capture._TG.clear()
    assert capture.target_of('http', 'api.github.com', 'POST', '/repos/northwind/testbed/issues')[0] == 'no test targets were given'


def test_a_write_reaches_only_a_test_target(targeted):
    t = lambda *a, **k: capture.target_of(*a, **k)[0]
    send = lambda frm, *to: ('http', 'graph.microsoft.com', 'POST', f'/v1.0/users/{frm}/sendMail', json.dumps({'message': {'toRecipients': [{'emailAddress': {'address': a}} for a in to]}}))
    assert not t(*send(BOX, LOGS)) and t(*send('erin@northwind.example', LOGS)) and t(*send(BOX, 'erin@northwind.example'))
    assert t('http', 'graph.microsoft.com', 'POST', f'/v1.0/users/{BOX}/messages/AAA/send') == 'a message this run did not compose'
    assert not t('http', 'api.github.com', 'POST', '/repos/northwind/testbed/issues') and t('http', 'api.github.com', 'POST', '/repos/northwind/ledger/issues')
    assert not t('http', 'api.x.com', 'POST', '/2/tweets') and t('http', 'api.linkedin.com', 'POST', '/rest/posts', '{"author": "urn:li:person:1"}')
    assert not t('program', '', 'RUN', 'git push', remote='https://github.com/northwind/testbed.git') and t('program', '', 'RUN', 'git push', remote='git@github.com:northwind/ledger.git')
    # ...a SQL write goes only where EVERY database it names is the test one - a USE or a three-part name reaches past its connection
    assert not t('sql', 'sql.northwind.example', 'WRITE', '', 'INSERT INTO t VALUES (1)', database='testbed')
    assert t('sql', 'sql.northwind.example', 'WRITE', '', 'USE [Ledger]; DELETE FROM t', database='testbed')
    assert t('sql', 'sql.northwind.example', 'WRITE', '', 'DELETE FROM Ledger.dbo.t', database='testbed') and t('sql', 'h', 'WRITE', '', 'DELETE FROM t', database='Ledger')


def test_a_push_run_as_him_to_a_test_repo_really_goes_and_any_other_is_caught(targeted, tmp_path):
    "A walled push or a held step run as him (shellgate.run_) meets the one gate: to a test repo it runs and answers git's own words."
    import subprocess
    from taskuary import shellgate
    g = lambda *a, cwd=tmp_path: subprocess.run(['git', *a], cwd=cwd, capture_output=True, text=True, check=True)
    def repo(name):
        bare, w = tmp_path / 'github.com' / 'northwind' / f'{name}.git', tmp_path / name
        g('init', '-q', '--bare', str(bare)); g('init', '-q', str(w)); g('remote', 'add', 'origin', bare.as_posix(), cwd=w)
        g('-c', 'user.name=t', '-c', 'user.email=t@northwind.example', 'commit', '-q', '--allow-empty', '-m', 'x', cwd=w); g('branch', 'cleanup/t1', cwd=w)
        return bare, w
    (tb, tw), (lb, lw) = repo('testbed'), repo('ledger')
    rc, said = shellgate.run_({'argv': ['git', 'push', 'origin', 'cleanup/t1']}, str(tw))
    assert rc == 0 and 'cleanup/t1' in said and g('branch', '--list', 'cleanup/t1', cwd=tb).stdout.strip()
    assert shellgate.run_({'argv': ['git', 'push', 'origin', 'nope']}, str(tw))[0] != 0          # ...a push that fails says so
    assert shellgate.run_({'argv': ['git', 'push', 'origin', 'cleanup/t1']}, str(lw)) == (0, '') and not g('branch', '--list', cwd=lb).stdout.strip()
    assert [x['why'] for x in capture.CAUGHT] == ['a step his press runs']


def test_a_replayed_thread_reaches_his_other_mailbox_and_the_original_is_kept(targeted):
    "His real thread replayed from a test mailbox: the mail goes to his OTHER mailbox, never its people; who it was for is logged."
    import httpx
    seen = []
    c = httpx.Client(transport=httpx.MockTransport(lambda r: seen.append((r.url.path, json.loads(r.content))) or httpx.Response(202)))
    body = {'message': {'subject': 'Ledger', 'toRecipients': [{'emailAddress': {'address': 'erin@northwind.example'}}], 'ccRecipients': [{'emailAddress': {'address': 'gail@northwind.example'}}]}}
    assert c.post(f'https://graph.microsoft.com/v1.0/users/{BOX}/sendMail', json=body).status_code == 202
    assert c.post(f'https://graph.microsoft.com/v1.0/users/{BOX}/messages/AAA/reply', json={'comment': 'Done.'}).status_code == 202
    assert [p for p, _ in seen] == [f'/v1.0/users/{BOX}/sendMail'] * 2
    assert all(capture._rcpts(b) == [LOGS] for _, b in seen) and seen[1][1]['message']['body']['content'] == 'Done.'
    rows = [json.loads(l) for l in targeted.read_text(encoding='utf-8').splitlines()]
    assert [r['would_have']['to'] for r in rows] == [['erin@northwind.example', 'gail@northwind.example'], ['(everyone on the thread)']] and all(r['sent'] for r in rows)
    # ...and from a mailbox that is not a test one, nothing goes
    assert c.post('https://graph.microsoft.com/v1.0/users/erin@northwind.example/sendMail', json=body).json()['status'] == 'captured' and len(seen) == 2


def test_a_capture_never_runs_on_his_own_home(monkeypatch):
    from taskuary import config
    monkeypatch.setattr(config, 'home', lambda: Path.home() / '.taskuary')
    with pytest.raises(SystemExit): capture.install()
    assert not capture._KEPT


def test_the_captured_lifespan_starts_no_poller_bridge_or_clock(monkeypatch, test_safety_events):
    monkeypatch.setenv(capture.FLAG, '1')
    at = len(test_safety_events)
    with TestClient(server.app) as client: assert client.get('/api/health').status_code == 200
    reached = {e[1] for e in test_safety_events[at:] if e[0] == 'lifespan boundary'}
    assert not reached & {'WhatsApp bridge', 'startup catch-up', 'poll scheduler', 'report scheduler', 'chat poll scheduler', 'assistant doorway',
                          'share port', 'asking agents resumed', 'orphan browsers closed', 'dispatch retry scheduler', 'Reason Network watcher'}, reached


def test_a_captured_agent_home_carries_no_server_of_his(tmp_path, monkeypatch):
    h = tmp_path / 'agent'; (h / 'claude' / 'plugins' / 'mail').mkdir(parents=True); (h / 'codex').mkdir()
    (h / 'claude' / 'plugins' / 'mail' / '.mcp.json').write_text('{}')
    (h / 'claude' / 'plugins' / 'installed_plugins.json').write_text(json.dumps({'plugins': {'mail@x': [{'installPath': str(h / 'claude' / 'plugins' / 'mail')}],
                                                                                         'notes@x': [{'installPath': str(tmp_path / 'none')}]}}))
    (h / 'claude' / '.claude.json').write_text(json.dumps({'oauthAccount': {'a': 1}, 'mcpServers': {'mail': {'command': 'npx'}},
                                                           'projects': {'C:/w': {'mcpServers': {'db': {}}, 'enabledMcpjsonServers': ['db']}}}))
    (h / 'claude' / 'settings.json').write_text(json.dumps({'model': 'opus', 'hooks': {'Stop': []}, 'enabledPlugins': {'mail@x': True, 'notes@x': True}}))
    (h / 'codex' / 'config.toml').write_text('model = "o"\n[mcp_servers.mail]\ncommand = "npx"\n[mcp_servers.mail.env]\nK = "v"\n[windows]\nx = 1\n')
    capture.own_tools_only(h)
    cj = json.loads((h / 'claude' / '.claude.json').read_text())
    assert cj['mcpServers'] == {} and cj['projects']['C:/w']['mcpServers'] == {} and cj['oauthAccount'] == {'a': 1}      # ...its sign-in kept
    st = json.loads((h / 'claude' / 'settings.json').read_text())
    assert 'hooks' not in st and st['enabledPlugins'] == {'mail@x': False, 'notes@x': True} and st['model'] == 'opus'
    assert (h / 'codex' / 'config.toml').read_text() == 'model = "o"\n[windows]\nx = 1\n'


def test_a_captured_walled_start_copies_nothing_of_his_and_loads_no_claudeai_server(captured, tmp_path, monkeypatch):
    from taskuary import sandbox, sandboxsetup
    (tmp_path / 'agent' / 'claude').mkdir(parents=True)
    (tmp_path / 'agent' / 'claude' / '.claude.json').write_text(json.dumps({'mcpServers': {'mail': {}}}))
    sandboxsetup.sync()
    assert json.loads((tmp_path / 'agent' / 'claude' / '.claude.json').read_text())['mcpServers'] == {}
    assert sandbox.walled_env({})['ENABLE_CLAUDEAI_MCP_SERVERS'] == 'false'


def test_a_capture_never_runs_its_agents_in_his_own_agent_home(monkeypatch):
    monkeypatch.setenv('TASKUARY_AGENT_HOME', str(Path.home() / '.taskuary-agent'))
    with pytest.raises(SystemExit): capture.install()
    assert not capture._KEPT


def test_a_tool_call_whose_read_the_gate_held_says_it_reached_nothing(captured, monkeypatch):
    """The replay, 2026-12-09: reads the gate held (a POST that only asks) came back as the stand-in parsed - "0 events in the last 168h",
    "{}" - answered Done, and the agent told the owner nothing had run all week. A call any of whose requests were held reached nothing,
    and is said so with the way on, at the one wrapper every road's call ends in; the same call with nothing held answers as it did."""
    import httpx
    from taskuary import agenttools
    monkeypatch.setenv(capture.FLAG, '1')
    def read():                                                       # ...a read executor that asks over POST, as JSON-RPC and query APIs do
        httpx.Client().post('https://rpc.vendor.example/v2', json={'method': 'getBalances'})
        return '{"ok": true, "headline": "0 items", "output": ""}'
    said, bad = agenttools.reply('run_system', read, {'type': 'vendor_wallet'})
    assert bad and said.startswith(agenttools.NOT_DONE) and 'rpc.vendor.example' in said and f'\n{agenttools.NEXT_STEP}' in said, said
    assert agenttools.reply('run_system', lambda: '{"ok": true, "headline": "3 items", "output": "x"}')[1] is False
    assert capture.UNDER.get() is None



def test_a_walk_copy_never_holds_his_agents_sign_in(tmp_path, monkeypatch):
    "tools/real_walk.py: stopped right after the agent home is copied, the copy holds none of his sign-in; a restore puts back the walk's own only."
    sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'tools')); import real_walk, frozen_copy
    his, walk, out = tmp_path / 'agent-src', tmp_path / 'walk-signin', tmp_path / 'out'
    for root, word in ((his, 'HIS'), (walk, 'WALK')):
        for d, f in real_walk.SIGNIN_FILES: (root / d).mkdir(parents=True, exist_ok=True); (root / d / f).write_text(word)
    (his / 'claude' / 'settings.json').write_text('{}')
    monkeypatch.setattr(real_walk, 'AGENT_SRC', his); monkeypatch.setattr(real_walk, 'WALK_SIGNIN', walk); monkeypatch.setattr(real_walk, 'HOME_PARTS', ())
    monkeypatch.setattr(frozen_copy, 'copy', lambda *a, **k: {}); monkeypatch.setattr(real_walk, 'repos', lambda out: None)
    def stop(agent): raise KeyboardInterrupt
    monkeypatch.setattr(real_walk, 'walk_signin', stop)
    with pytest.raises(KeyboardInterrupt): real_walk.copy(out)
    held = [p for p in (out / 'agent').rglob('*') if p.is_file() and p.read_text(errors='ignore') == 'HIS']
    assert not held and (out / 'agent' / 'claude' / 'settings.json').exists(), f'his sign-in landed in the copy: {held}'
    monkeypatch.undo(); monkeypatch.setattr(real_walk, 'WALK_SIGNIN', walk); monkeypatch.setattr(real_walk, 'clone', lambda out: None)
    import sqlite3; (out / 'home').mkdir(parents=True); sqlite3.connect(out / 'home' / 'taskuary.db').close(); real_walk.snapshot(out)
    assert not [p for p in (out / 'base').rglob('*') if p.name in real_walk.SIGNIN_NAMES], 'the base kept a sign-in'
    real_walk.restore(out)
    assert all((out / 'agent' / d / f).read_text() == 'WALK' for d, f in real_walk.SIGNIN_FILES), 'the restored copy is not signed in as the walk'


def test_a_walk_road_reads_the_walks_own_sign_in_never_the_base(tmp_path, monkeypatch):
    "Codex's review, 2026-12-16: the base holds no sign-in now, so the Claude road's check read none and refused - it reads the walk's own."
    sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'tools')); import real_walk, time, json as j
    walk = tmp_path / 'walk-signin'; (walk / 'claude').mkdir(parents=True)
    monkeypatch.setattr(real_walk, 'WALK_SIGNIN', walk); monkeypatch.setattr(real_walk, 'restore', lambda out: (_ for _ in ()).throw(KeyboardInterrupt))
    def signed(h): (walk / 'claude' / '.credentials.json').write_text(j.dumps({'claudeAiOauth': {'expiresAt': (time.time() + h * 3600) * 1000}}))
    signed(10)
    with pytest.raises(KeyboardInterrupt): real_walk.road(tmp_path / 'out', 'cli', [1])      # ...past the check, on to restore
    signed(1)
    with pytest.raises(SystemExit, match="walk's own"): real_walk.road(tmp_path / 'out', 'cli', [1])
