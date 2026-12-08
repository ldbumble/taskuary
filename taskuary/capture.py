"""A CAPTURED RUN: the real app, real agents, his real sign-ins - and nothing it would write leaves (TASKUARY_CAPTURE=1).

The frozen run (frozen.py) only looks; this one works. Agents start, read his mail, his databases and his sites, raise their cards, and the
walk presses them - but from this process every WRITE is caught where every road meets its library, written to a log (capture.jsonl in the
home, or TASKUARY_CAPTURE_LOG) and answered as if it went, so the flow goes on as a press would make it:
  - HTTP: urllib3 (requests, boto3), httpx and urllib. A read passes - GET/HEAD/OPTIONS, a GraphQL query, a Microsoft Graph $batch of GETs, a
    search, a free/busy - and so do this computer, the AI the agents run on, and a sign-in's token refresh. ANYTHING ELSE IS CAUGHT (fail closed).
  - mail: SMTP's send and IMAP's every change (a mailbox is only ever opened read-only, so a fetch marks nothing read).
  - SQL: a statement that writes (a card's `_write`), never run. SFTP's writes and SSH commands.
  - programs Taskuary starts: `git push`, and every `gh`/`glab` call but a read; a held command his press would run; a post the browser would put up.
And the clocks that reach his accounts stay off - no mail or chat polling (it would mark his mail read and take his phone bridges' updates from
his live app), no bridge, no routine on its clock - and every standing yes is off (a trusted repo, a routine's "always approve", a press kept),
so every write is a card. The agents' own CLI processes are not this process: they run on an agent home of their own (TASKUARY_AGENT_HOME),
with Taskuary's tools alone - no MCP server, plugin server or claude.ai connector of his (own_tools_only) - and what they reach by themselves
is the walk's to watch in their own logs.
Never on his own home: a capture runs on a copy (tools/real_walk.py)."""
import contextvars, hashlib, io, itertools, json, os, re, shlex, sys, threading, time
from pathlib import Path
from urllib.parse import urlsplit

FLAG, LOG = 'TASKUARY_CAPTURE', 'TASKUARY_CAPTURE_LOG'
READS = {'GET', 'HEAD', 'OPTIONS'}
AI = {'api.anthropic.com', 'api.openai.com'}
TOKENS = {'login.microsoftonline.com', 'oauth2.googleapis.com', 'www.googleapis.com', 'accounts.google.com'}   # ...whose refresh leaves the old token good
TAKES = {'api.telegram.org'}                     # ...whose every read takes an update from his live app (getUpdates acknowledges)
SEARCH = re.compile(r'/(search|_search|query|getSchedule|findMeetingTimes|freeBusy|calendar/getSchedule)$', re.I)
SLACK_READ = re.compile(r'^/api/(conversations\.(history|replies|list|info|members)|users\.(info|list|lookupByEmail|conversations|getPresence|profile\.get)'
                        r'|search\.\w+|auth\.test|team\.info|bots\.info|files\.(info|list)|emoji\.list|reactions\.(get|list)|pins\.list)$')
VIA = contextvars.ContextVar('capture_via', default='')     # the request of the page that led to it (server.token_gate)
CAUGHT, PASSED = [], []                                     # this process's own book, beside the log
_N, _LOCK, _AI = itertools.count(1), threading.Lock(), set()


def enabled() -> bool: return str(os.environ.get(FLAG) or '').strip().lower() in ('1', 'true', 'yes', 'on')


def log_path() -> Path:
    from . import config
    return Path(os.environ.get(LOG) or config.home() / 'capture.jsonl')


def _text(b) -> str:
    if b is None: return ''
    if hasattr(b, 'read'): return '(a stream)'
    if isinstance(b, (bytes, bytearray)): b = bytes(b).decode('utf-8', errors='replace')
    return str(b)


def _where() -> str:
    "The Taskuary frames that made the call, innermost last: module:function:line."
    f, got = sys._getframe(2), []
    while f and len(got) < 4:
        n = f.f_globals.get('__name__', '')
        if n.startswith('taskuary.') and n != __name__: got.append(f"{n[9:]}:{f.f_code.co_name}:{f.f_lineno}")
        f = f.f_back
    return ' < '.join(got)


# ...a sign-in carried in a caught write (a token refresh, a password) is kept out of the log: the log outlives the copy it came from
SECRET = re.compile(r'((?:refresh|access|id)_token|client_secret|password|passwd|secret|api_?key|authorization|code_verifier|assertion)'
                    r"""(["']?\s*[:=]\s*["']?)([^"'&\s,}]+)""", re.I)
def redact(t: str) -> str: return SECRET.sub(lambda m: f'{m[1]}{m[2]}[redacted]', t)

def record(kind: str, host: str, method: str, path: str, body=None, why: str = '') -> dict:
    "One caught write, into the log and this process's book. -> its row."
    t = _text(body)
    via = VIA.get()
    m = re.search(r'/api/(tasks|reviews)/(\d+)', via)
    row = {'n': next(_N), 'at': round(time.time(), 3), 'kind': kind, 'host': host, 'method': method, 'path': path, 'why': why,
           'digest': hashlib.sha256(t.encode()).hexdigest()[:16], 'body': redact(t)[:400], 'size': len(t), 'via': via,
           'task': int(m[2]) if m and m[1] == 'tasks' else None, 'review': int(m[2]) if m and m[1] == 'reviews' else None,
           'thread': threading.current_thread().name, 'where': _where()}
    with _LOCK:
        CAUGHT.append(row)
        try:
            with open(log_path(), 'a', encoding='utf-8') as f: f.write(json.dumps(row, ensure_ascii=False) + '\n')
        except OSError: pass
    from loguru import logger; logger.warning(f'capture: {kind} {method} {host}{path} caught ({why}) - not sent')
    return row


# ── what passes ─────────────────────────────────────────────────────────────────────────────────────────────────────────────────────
def _json(t):
    try: return json.loads(t)
    except (TypeError, ValueError): return None


def _gql_read(q) -> bool:
    "A GraphQL document that only asks: its operations all queries (an unnamed `{ ... }` is one)."
    q = re.sub(r'#[^\n]*', '', str(q or '')).strip()
    ops = re.findall(r'(?:^|\})\s*(query|mutation|subscription|\{)', q)
    return bool(q) and all(o in ('query', '{') for o in ops) and bool(ops)


def own_ports() -> set:
    "The captured app's own port, and any other the run names (TASKUARY_CAPTURE_LOCAL): the programs on this computer that are the copy's own."
    return {int(p) for p in re.findall(r'\d+', f"{os.environ.get('TASKUARY_PORT') or ''} {os.environ.get('TASKUARY_CAPTURE_LOCAL') or ''}")}

def verdict(method: str, url: str, body=None) -> str:
    "'' where this request may go; else why it is caught."
    from .frozen import local
    u = urlsplit(url if '://' in str(url) else f'https://{url}')
    host, path, m = (u.hostname or '').lower(), u.path or '/', str(method or 'GET').upper()
    port = u.port or (443 if u.scheme == 'https' else 80)
    # ...a program on this computer may be his own live one (his app, his WhatsApp bridge): only the captured app itself, or a local AI, takes a write
    if local(host): return '' if m in READS or port in own_ports() or f'{host}:{port}' in _AI else 'a write to another program on this computer'
    if host in AI or host in _AI: return ''
    if host in TAKES: return 'a read here takes an update from his live app'
    if m in READS: return ''
    if host in TOKENS and path.endswith('/token'): return ''
    t = _text(body); j = _json(t)
    if path.endswith('/graphql'):
        qs = [x.get('query') for x in (j if isinstance(j, list) else [j]) if isinstance(x, dict)]
        return '' if qs and all(_gql_read(q) for q in qs) else 'a GraphQL mutation'
    if path.endswith('/$batch'):
        rs = (j or {}).get('requests') if isinstance(j, dict) else None
        return '' if rs and all(str(r.get('method') or 'GET').upper() in READS for r in rs) else 'a batch with a write in it'
    if host == 'slack.com' and SLACK_READ.match(path): return ''
    if SEARCH.search(path): return ''
    return f'a {m}'


# ── the answer a caught write gets ──────────────────────────────────────────────────────────────────────────────────────────────────
def answer(row: dict) -> bytes:
    n = row['n']
    return json.dumps({'id': f'captured-{n}', 'ok': True, 'status': 'captured', 'number': 0, 'ts': f'{time.time():.6f}', 'messageId': f'captured-{n}',
                       'html_url': f'https://captured.invalid/{n}', 'url': f'https://captured.invalid/{n}', 'webLink': f'https://captured.invalid/{n}'}).encode()


def ai_hosts(store) -> set:
    "The hosts of every AI card that is on: the agents' own model calls go through."
    from . import llm
    got = set()
    for c in store.list_connectors():
        if c.get('Type') not in llm.AI_TYPES or not c.get('Active'): continue
        cfg = _json(c.get('ConfigJson')) or {}
        if c['Type'] in llm.OPENAI_COMPATIBLE:
            try: cfg['_base'] = llm.compat_base(c['Type'], cfg)
            except Exception: pass
        for v in cfg.values():
            if isinstance(v, str) and '://' in v and (h := urlsplit(v).hostname):
                from .frozen import local
                got.add(f'{h.lower()}:{urlsplit(v).port or 80}' if local(h) else h.lower())     # ...a local AI by its port alone
    return got


# ── the doors ───────────────────────────────────────────────────────────────────────────────────────────────────────────────────────
_KEPT = []
def _put(o, name, new): _KEPT.append((o, name, vars(o).get(name, _KEPT))); setattr(o, name, new)


def _http():
    import urllib3, urllib.request, email.message
    from urllib3.connectionpool import HTTPConnectionPool
    def urlopen(self, method, url, body=None, headers=None, *a, _f=HTTPConnectionPool.urlopen, **k):
        full = url if '://' in str(url) else f'{self.scheme}://{self.host}{url}'
        if not (why := verdict(method, full, body)): return _f(self, method, url, body, headers, *a, **k)
        u = urlsplit(full); row = record('http', u.hostname or '', str(method).upper(), u.path + (f'?{u.query}' if u.query else ''), body, why)
        return urllib3.HTTPResponse(body=io.BytesIO(answer(row)), headers={'Content-Type': 'application/json'}, status=200, reason='OK',
                                    preload_content=k.get('preload_content', True), decode_content=False, request_method=method)
    _put(HTTPConnectionPool, 'urlopen', urlopen)
    def opener_open(self, fullurl, data=None, *a, _f=urllib.request.OpenerDirector.open, **k):
        req = fullurl if isinstance(fullurl, urllib.request.Request) else urllib.request.Request(fullurl)
        if data is not None: req.data = data
        if not (why := verdict(req.get_method(), req.full_url, req.data)): return _f(self, req, None, *a, **k)
        u = urlsplit(req.full_url); row = record('http', u.hostname or '', req.get_method(), u.path, req.data, why)
        h = email.message.Message(); h['Content-Type'] = 'application/json'
        return urllib.request.addinfourl(io.BytesIO(answer(row)), h, req.full_url, 200)
    _put(urllib.request.OpenerDirector, 'open', opener_open)
    try: import httpx
    except ImportError: return
    def caught(req):
        try: body = req.content
        except Exception: body = b'(a stream)'
        if not (why := verdict(req.method, str(req.url), body)): return None
        row = record('http', req.url.host, req.method, req.url.raw_path.decode(errors='replace'), body, why)
        return httpx.Response(200, content=answer(row), headers={'Content-Type': 'application/json'}, request=req)
    def send(self, request, *a, _f=httpx.Client.send, **k): return caught(request) or _f(self, request, *a, **k)
    async def asend(self, request, *a, _f=httpx.AsyncClient.send, **k): return caught(request) or await _f(self, request, *a, **k)
    _put(httpx.Client, 'send', send); _put(httpx.AsyncClient, 'send', asend)


def _mail():
    import imaplib, smtplib
    S = smtplib.SMTP
    def ehlo(self, name=''): self.ehlo_resp, self.does_esmtp, self.esmtp_features = b'captured', True, {'auth': 'LOGIN PLAIN', 'starttls': ''}; return 250, b'captured'
    for k, v in {'connect': lambda self, host='localhost', port=0, source_address=None: (setattr(self, '_host', host), (220, b'captured'))[1],
                 'ehlo': ehlo, 'helo': ehlo, 'starttls': lambda self, *a, **k: (220, b'captured'), 'login': lambda self, *a, **k: (235, b'captured'),
                 'noop': lambda self: (250, b'captured'), 'quit': lambda self: (221, b'captured'),
                 'sendmail': lambda self, frm, to, msg, *a, **k: (record('smtp', getattr(self, '_host', ''), 'SEND', f'from {frm} to {to}', msg, 'mail sent'), {})[1]}.items():
        _put(S, k, v)
    I = imaplib.IMAP4
    def select(self, mailbox='INBOX', readonly=False, _f=I.select): return _f(self, mailbox, True)      # ...EXAMINE: a fetch marks nothing read
    _put(I, 'select', select)
    def no(what):
        def g(self, *a, **k): record('imap', getattr(self, 'host', ''), what.upper(), ' '.join(map(str, a))[:200], a[-1] if what == 'append' and a else '', f'an IMAP {what}'); return 'OK', [b'captured']
        return g
    for w in ('append', 'store', 'copy', 'move', 'expunge', 'delete', 'create', 'rename', 'subscribe', 'unsubscribe', 'setacl', 'setquota'):
        if hasattr(I, w): _put(I, w, no(w))
    def uid(self, command, *a, _f=I.uid):
        if str(command).upper() in ('STORE', 'COPY', 'MOVE', 'EXPUNGE'): return no(f'uid {command}')(self, *a)
        return _f(self, command, *a)
    _put(I, 'uid', uid)


GIT_OPTS = {'-C', '-c', '--git-dir', '--work-tree', '--namespace', '--exec-path', '--super-prefix', '--config-env'}
HOST_READS = {'view', 'list', 'status', 'diff', 'checks', 'download', 'watch', 'ls', 'checkout'}
SHELLS = {'cmd', 'powershell', 'pwsh', 'bash', 'sh', 'zsh'}
def _name(t) -> str: return os.path.basename(str(t).strip('"\'').replace('\\', '/')).lower().removesuffix('.exe')


def outward(argv) -> str:
    "Why this program line would write past this computer - '' where it does not (a git that does not push, a gh/glab that only reads)."
    try: a = list(argv) if not isinstance(argv, (str, bytes)) else shlex.split(argv if isinstance(argv, str) else argv.decode(), posix=False)
    except ValueError: a = str(argv).split()
    a = [str(x) for x in a]
    if not a: return ''
    p = _name(a[0])
    if p in SHELLS:          # ...each command of the line the shell is given
        i = next((i for i, x in enumerate(a) if x.lower() in ('-c', '/c', '/k', '-command')), None)
        return '' if i is None else next((w for part in re.split(r'[;&|\n]+', ' '.join(a[i + 1:])) if (w := outward(part.strip().strip('"\'')))), '')
    if p == 'git':
        i = 1
        while i < len(a) and a[i].startswith('-'): i += 2 if a[i] in GIT_OPTS else 1
        return f'git {a[i]}' if i < len(a) and a[i] in ('push', 'send-email') else ''
    if p in ('gh', 'glab'):
        r, i = [], 1
        while i < len(a):
            if a[i] in ('-R', '--repo'): i += 2; continue
            r.append(a[i]); i += 1
        if not r or r[0] in ('--version', 'version', 'help', '--help', 'status', 'search', 'browse') or r[:2] == ['auth', 'status'] or r[:2] == ['auth', 'token']: return ''
        if r[0] == 'api':
            m = next((r[j + 1].upper() for j, x in enumerate(r) if x in ('-X', '--method') and j + 1 < len(r)), None) or \
                next((x.split('=', 1)[1].upper() for x in r if x.startswith('--method=')), None)
            fields = any(x in ('-f', '-F', '--field', '--raw-field', '--input') or x.startswith(('--field=', '--raw-field=', '--input=')) for x in r)
            return '' if (m or ('POST' if fields else 'GET')) in READS else f'{p} api {m or "POST"}'
        return '' if len(r) > 1 and r[1] in HOST_READS else f"{p} {' '.join(r[:2])}"
    return ''


def _programs():
    import subprocess
    from . import frozen, shellgate
    P = subprocess.Popen if isinstance(subprocess.Popen, type) else frozen._POPEN      # ...the class, where a test's guard stands in its name
    def ex(self, args, executable, *a, _f=P._execute_child, **k):
        if (why := outward(args)):
            record('program', '', 'RUN', ' '.join(map(str, args)) if not isinstance(args, str) else args, '', why)
            args, executable = [sys.executable, '-c', 'pass'], None
        return _f(self, args, executable, *a, **k)
    _put(P, '_execute_child', ex)
    # ...a step his press runs, as it was held (shellgate.perform's runner) or a walled push run as him (run_): never run, said as done
    def run_(p, cwd='', timeout=300, env=None):
        record('program', '', 'RUN', ' '.join(map(str, p.get('argv') or [])) or str(p.get('command') or ''), '', 'a step his press runs'); return 0, ''
    _put(shellgate, 'run_', run_)
    def perform(store, tid, p, run=None, _f=shellgate.perform): return _f(store, tid, p, run=lambda argv, cwd: run_({'argv': argv}, cwd))
    _put(shellgate, 'perform', perform)


def _sql():
    from . import db, mssql
    for mod in (db, mssql):
        def run_query(cfg, *a, _f=mod.run_query, **k):
            if not cfg.get('_write'): return _f(cfg, *a, **k)
            record('sql', str(cfg.get('host') or cfg.get('server') or ''), 'WRITE', '', cfg.get('query'), 'a statement that writes')
            return [{'rows_affected': 0}]
        _put(mod, 'run_query', run_query)
    try: import paramiko
    except ImportError: return
    def no(what):
        def g(self, *a, **k): record('sftp', '', what.upper(), ' '.join(map(str, a))[:200], '', f'an SFTP {what}')
        return g
    for w in ('put', 'putfo', 'remove', 'unlink', 'rename', 'posix_rename', 'mkdir', 'rmdir', 'chmod', 'chown', 'symlink', 'utime', 'truncate'):
        if hasattr(paramiko.SFTPClient, w): _put(paramiko.SFTPClient, w, no(w))
    def open_(self, filename, mode='r', *a, _f=paramiko.SFTPClient.open, **k):
        if any(c in mode for c in 'wa+x'): no('open to write')(self, filename); return io.BytesIO()
        return _f(self, filename, mode, *a, **k)
    _put(paramiko.SFTPClient, 'open', open_)
    def ex(self, command, *a, **k): no('command')(self, command); raise OSError('captured: an SSH command is not run in a captured walk')
    _put(paramiko.SSHClient, 'exec_command', ex)


def _site():
    "A post the browser would put up at his press: never opened on the site, said as up - the end sitepost's own Post reaches (sitepost.went)."
    from . import sitepost, cardqueue as cq
    def run(store, rid):
        r = store.get_review(int(rid)) or {}; p = cq._pressed(r)
        row = record('site', sitepost.compose(p) or '', 'POST', '', p.get('text') or p.get('body') or '', 'a post through the browser')
        tid = int(r['TaskId'])
        sitepost.went(store, int(rid), tid, f'https://captured.invalid/{row["n"]}', None, str((p.get('result') or {}).get('sid') or sitepost.session(tid)))
    _put(sitepost, 'run', run)


CLAUDEAI_OFF = {'ENABLE_CLAUDEAI_MCP_SERVERS': 'false'}         # ...his claude.ai connectors (mail, calendar) never load in a walled Claude


def own_tools_only(h: Path) -> list:
    """The agent home `h` with no MCP server of his left in it - Taskuary's own comes on each session's command line, never from these files:
    Claude's user and per-project mcpServers, an MCP-json yes in its settings, a plugin that brings a server, and Codex's [mcp_servers]. -> what went."""
    gone = []
    def rw(f: Path, edit):
        try: d = json.loads(f.read_text(encoding='utf-8'))
        except (OSError, ValueError): return
        if isinstance(d, dict) and edit(d): f.write_text(json.dumps(d, indent=2), encoding='utf-8'); gone.append(f.name)
    def cj(d):
        n = bool(d.get('mcpServers'))
        d['mcpServers'] = {}
        for p in (d.get('projects') or {}).values():
            if isinstance(p, dict) and (p.get('mcpServers') or p.get('enabledMcpjsonServers')): p['mcpServers'], p['enabledMcpjsonServers'], n = {}, [], True
        return n
    rw(h / 'claude' / '.claude.json', cj)
    def brings(name) -> bool:
        try: at = json.loads((h / 'claude' / 'plugins' / 'installed_plugins.json').read_text(encoding='utf-8'))['plugins'][name][0]['installPath']
        except (OSError, ValueError, KeyError, IndexError, TypeError): return True
        p = Path(at)
        return (p / '.mcp.json').exists() or any('mcpServers' in f.read_text(encoding='utf-8', errors='replace') for f in p.glob('.claude-plugin/plugin.json'))
    def st(d):
        n = [k for k in ('hooks', 'mcpServers', 'enabledMcpjsonServers', 'enableAllProjectMcpServers') if d.pop(k, None) is not None]
        off = [k for k, on in (d.get('enabledPlugins') or {}).items() if on and brings(k)]
        for k in off: d['enabledPlugins'][k] = False
        return bool(n or off)
    rw(h / 'claude' / 'settings.json', st)
    cx = h / 'codex' / 'config.toml'
    try: t = cx.read_text(encoding='utf-8')
    except OSError: t = ''
    out, skip = [], False
    for l in t.splitlines():
        if (m := re.match(r'^\s*\[\s*([^\]]+?)\s*\]', l)): skip = m[1].strip().strip('"\'').startswith('mcp_servers')
        if not skip: out.append(l)
    if t and len(out) != len(t.splitlines()): cx.write_text('\n'.join(out) + '\n', encoding='utf-8'); gone.append(cx.name)
    return gone


def _walled():
    "The walled agents run on Taskuary's tools alone: his servers are never copied in, and taken out of what is there at every start."
    from . import sandbox, sandboxsetup
    _put(sandboxsetup, 'sync', lambda: own_tools_only(sandbox.agent_home()))
    _put(sandbox, 'walled_env', lambda env=None, _f=sandbox.walled_env: {**_f(env), **CLAUDEAI_OFF})


def _standing():
    "Every standing yes off: a repo's trust lets nothing run on its own, so every write is a card."
    from . import shellgate
    _put(shellgate, 'may', lambda card, act: False)


def sandbox_home_is_his() -> bool:
    from . import sandbox
    return sandbox.agent_home().resolve() == (Path.home() / '.taskuary-agent').resolve()


def install(store=None) -> bool:
    "Every door above caught, in this process (idempotent). Never on his own home."
    if _KEPT: return True
    from . import config
    if Path(config.home()).resolve() == (Path.home() / '.taskuary').resolve(): raise SystemExit('a captured run is a copy of a home, never his own (tools/real_walk.py)')
    if sandbox_home_is_his(): raise SystemExit("a captured run's agents have a home of their own, never his ~/.taskuary-agent (TASKUARY_AGENT_HOME)")
    _http(); _mail(); _programs(); _sql(); _site(); _walled(); _standing()
    if store is not None: settle(store)
    return True


def settle(store) -> None:
    "The copy's own standing yeses taken out, and its AI's hosts let through (the agents run on it)."
    from . import flow, presspolicy
    store.set_setting(flow.STANDING, '{}', 'capture'); store.set_setting(presspolicy.PRESSED, '{}', 'capture')
    try: _AI.update(ai_hosts(store))
    except Exception as e:
        from loguru import logger; logger.warning(f'capture: the AI cards were not read - {e}')


def uninstall():
    "Every door as it was (a test's own process goes on after it)."
    while _KEPT:
        o, name, was = _KEPT.pop()
        delattr(o, name) if was is _KEPT else setattr(o, name, was)
    _AI.clear()
