"""A CAPTURED RUN: the real app, real agents, his real sign-ins - and nothing it would write leaves (TASKUARY_CAPTURE=1).

The frozen run (frozen.py) only looks; this one works. Agents start, read his mail, his databases and his sites, raise their cards, and the
walk presses them - but from this process every WRITE is caught where every road meets its library, written to a log (capture.jsonl in the
home, or TASKUARY_CAPTURE_LOG) and answered as if it went, so the flow goes on as a press would make it:
  - HTTP: urllib3 (requests, boto3), httpx and urllib. A read passes - GET/HEAD/OPTIONS, a GraphQL query, a Microsoft Graph $batch of GETs, a
    search, a free/busy - and so do this computer, the AI the agents run on, and a sign-in's token refresh. ANYTHING ELSE IS CAUGHT (fail closed).
  - AWS: a call is what its operation is (aws.is_read, the one rule its cards wait by) - its protocols read over POST, so the verb says nothing.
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
TOKENS = {'login.microsoftonline.com', 'oauth2.googleapis.com', 'www.googleapis.com', 'accounts.google.com', 'accounts.zoho.com'}   # ...whose refresh leaves the old token good
TAKES = {'api.telegram.org'}                     # ...whose every read takes an update from his live app (getUpdates acknowledges)
SEARCH = re.compile(r'/(search|_search|query|getSchedule|findMeetingTimes|freeBusy|calendar/getSchedule)$', re.I)
SLACK_READ = re.compile(r'^/api/(conversations\.(history|replies|list|info|members)|users\.(info|list|lookupByEmail|conversations|getPresence|profile\.get)'
                        r'|search\.\w+|auth\.test|team\.info|bots\.info|files\.(info|list)|emoji\.list|reactions\.(get|list)|pins\.list)$')
VIA = contextvars.ContextVar('capture_via', default='')     # the request of the page that led to it (server.token_gate)
BOTO = contextvars.ContextVar('capture_aws', default=None)  # the AWS call under way (_aws): {'read': aws.is_read of it, 'held': the rows caught under it}
UNDER = contextvars.ContextVar('capture_under', default=None)   # the rows caught under one agent's tool call (agenttools.reply): its answer says so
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

def record(kind: str, host: str, method: str, path: str, body=None, why: str = '', held: str = '', task=None) -> dict:
    "One caught write, into the log and this process's book. -> its row. `task`: the task it was for, where the request that led to it names none."
    t = _text(body)
    via = VIA.get()
    m = re.search(r'/api/(tasks|reviews)/(\d+)', via)
    row = {'n': next(_N), 'at': round(time.time(), 3), 'kind': kind, 'host': host, 'method': method, 'path': path, 'why': why,
           'digest': hashlib.sha256(t.encode()).hexdigest()[:16], 'body': redact(t)[:400], 'size': len(t), 'via': via,
           'task': int(m[2]) if m and m[1] == 'tasks' else int(task) if str(task or '').isdigit() else None, 'review': int(m[2]) if m and m[1] == 'reviews' else None,
           'thread': threading.current_thread().name, 'where': _where(), **({'held': held} if held else {})}
    if (c := BOTO.get()): c['held'].append(row)
    if (u := UNDER.get()) is not None: u.append(row)
    with _LOCK:
        CAUGHT.append(row)
        try:
            with open(log_path(), 'a', encoding='utf-8') as f: f.write(json.dumps(row, ensure_ascii=False) + '\n')
        except OSError: pass
    from loguru import logger; logger.warning(f'capture: {kind} {method} {host}{path} caught ({why}) - not sent')
    return row


# ── TEST TARGETS: the one gate every caught write passes (tools/realloop) ───────────────────────────────────────────────────────────
# A write whose every target is a test target the run was given (TASKUARY_TARGETS, a local JSON never committed) really goes; any other is
# caught and logged as above. DEFAULT DENY: no file, a target it cannot read, or a write that names none is caught. Read off the write's own
# fields (the mailbox in its path, the recipients it lists, the repository it pushes to) - never off its words.
TARGETS = 'TASKUARY_TARGETS'
ADDR = re.compile(r'[\w.+-]+@[\w-]+(?:\.[\w-]+)+')
_TG = {}

def targets() -> dict:
    p = os.environ.get(TARGETS) or ''
    if p not in _TG:
        try: _TG[p] = json.loads(Path(p).read_text(encoding='utf-8')) if p else {}
        except (OSError, ValueError): _TG[p] = {}
    return _TG[p]

def _low(xs) -> set: return {str(x).strip().lower() for x in xs or [] if str(x).strip()}
def _addr_ok(a, tg) -> bool:
    a = a.strip().lower(); ok = _low(tg.get('recipients'))
    return a in ok or '@' + a.split('@')[-1] in ok
def _repo(s) -> str:
    "owner/name of a GitHub/GitLab URL, ssh remote or API path - '' where it names none."
    m = re.search(r'(?:github\.com|gitlab\.com)[:/]+([\w.-]+/[\w.-]+?)(?:\.git)?(?:[/?#]|$)|/repos/([\w.-]+/[\w.-]+)|/projects/([\w.-]+(?:%2F|/)[\w.-]+)', str(s), re.I)
    return (next(g for g in m.groups() if g).replace('%2F', '/').replace('%2f', '/').lower()) if m else ''

def _rcpts(j) -> list:
    "Every address a Graph/JSON mail body sends to: the emailAddress of each *Recipients list, at any depth."
    got = []
    if isinstance(j, dict):
        for k, v in j.items():
            if k.lower().endswith('recipients') and isinstance(v, list): got += [((r or {}).get('emailAddress') or {}).get('address') or '' for r in v if isinstance(r, dict)]
            else: got += _rcpts(v)
    elif isinstance(j, list):
        for v in j: got += _rcpts(v)
    return got

def _raw_heads(t) -> dict:
    "From/To/Cc/Bcc of a Gmail raw (base64url RFC 822) send."
    import base64, email
    raw = ((_json(t) or {}).get('raw') or (((_json(t) or {}).get('message') or {}).get('raw'))) if isinstance(_json(t), dict) else ''
    if not raw: return {}
    try: m = email.message_from_bytes(base64.urlsafe_b64decode(raw + '=' * (-len(raw) % 4)))
    except Exception: return {}
    return {k: ADDR.findall(m.get(k) or '') for k in ('From', 'To', 'Cc', 'Bcc')}

X_HOSTS = {'api.x.com', 'api.twitter.com', 'upload.x.com', 'upload.twitter.com'}
DRAFTS = set()               # ...drafts this run composed in a test mailbox, readdressed: only their send goes

def sql_dbs(q) -> set:
    "The databases a SQL batch names past its connection's: USE targets, and the first part of every three- or four-part name."
    q = re.sub(r"'(?:[^']|'')*'|--[^\n]*|/\*.*?\*/", ' ', str(q or ''), flags=re.S)
    n = r'(?:\[[^\]]+\]|"[^"]+"|\w+)'
    got = set(re.findall(rf'\bUSE\s+({n})', q, re.I))
    got |= {m[0] for m in re.findall(rf'({n})\s*\.\s*({n})?\s*\.\s*({n})', q)}
    return {x.strip('[]"') for x in got}

def target_of(kind: str, host: str, method: str, path: str, body=None, **ctx) -> tuple:
    "(why it may NOT go, '' where it may; what it reaches) - this write measured against the test targets."
    tg, host, t = targets(), (host or '').lower(), _text(body)
    if not tg: return 'no test targets were given', ''
    boxes, repos = _low(tg.get('mailboxes')), _low(tg.get('github')) | _low(tg.get('gitlab'))
    def mail(frm, to):
        if not frm: return 'the mailbox it sends from is not named', ''
        if frm.lower() not in boxes: return f'from {frm}, not a test mailbox', frm
        bad = [a for a in to if not _addr_ok(a, tg)]
        return (f'to {", ".join(bad)}, not test recipients', frm) if bad else ('', f'{frm} -> {", ".join(to)}')
    if kind == 'smtp': return mail((ADDR.findall(path.split(' to ')[0]) or [''])[0], ADDR.findall(path.split(' to ', 1)[-1]))
    if kind == 'sql':
        # ...a statement reaches every database it names (USE x, x.schema.table, a linked server's four parts), not only its connection's
        dbs = {str(ctx.get('database') or '').lower()} | {n.lower() for n in sql_dbs(t)}
        ok = any(dbs == {str(x.get('database') or '').lower()} and (not x.get('host') or str(x['host']).lower() == host) for x in tg.get('sql') or [])
        return ('', f'{host}/{"/".join(sorted(dbs))}') if ok else (f'{host or "?"}/{"/".join(sorted(d or "?" for d in dbs))} is not only a test database', host)
    if kind == 'program':
        r = _repo(ctx.get('remote') or '')
        return ('', r) if r and r in repos else (f'{r or "an unnamed remote"} is not a test repository', r)
    if kind == 'site': return ('', host) if test_host(host) else (f'{host or "the site"} is not a fixture or a test account for a browser post', host)
    if kind != 'http': return f'an {kind} write is never let out', ''
    if host == 'graph.microsoft.com':
        m, box = re.search(r'/users/([^/]+)/', path), ''
        box = m[1] if m else ''
        if (d := re.search(r'/messages/([^/]+)(?:/(send|attachments.*))?$', path)) and method in ('POST', 'PATCH', 'DELETE') and not d[0].endswith('/messages/'):
            if d[1] not in DRAFTS: return 'a message this run did not compose', box
            if method == 'PATCH': return mail(box, _rcpts(_json(t)))
            return ('', f'{box} draft {d[1][:12]}') if box.lower() in boxes else (f'from {box}, not a test mailbox', box)
        if re.search(r'/(createReply|createReplyAll|replyAll)$', path): return 'a reply goes to whoever is on its thread', box
        if re.search(r'/reply$', path): return 'a reply goes to whoever is on its thread', box
        return mail(box, _rcpts(_json(t)))
    if host == 'gmail.googleapis.com':
        hd = _raw_heads(t)
        return mail((hd.get('From') or [''])[0], hd.get('To', []) + hd.get('Cc', []) + hd.get('Bcc', [])) if hd else ('a Gmail write that names no sender', '')
    if host in ('api.github.com', 'gitlab.com', 'uploads.github.com'):
        r = _repo(path)
        return ('', r) if r and r in repos else (f'{r or "no repository"} is not a test repository', r)
    if host in X_HOSTS: return ('', 'his X account') if tg.get('x') else ('X is not a test account', host)
    if host == 'slack.com':
        j = _json(t) or {}; ch = (j.get('channel') if isinstance(j, dict) else '') or (re.search(r'channel=([\w-]+)', t) or [None, ''])[1]
        return ('', ch) if ch and ch.lower() in _low(tg.get('slack')) else (f'channel {ch or "?"} is not a test channel', ch)
    if host == 'api.linkedin.com':
        a = str(((_json(t) or {}) if isinstance(_json(t), dict) else {}).get('author') or '').lower()
        return ('', a) if a and any(a == str(x.get('account') or '').lower() for x in tg.get('social') or []) else (f'{a or "no author"} is not a test account', a)
    ok = any(host == str(x.get('host') or '').lower() and path.startswith(x.get('path') or '/') for x in tg.get('http') or [])
    return ('', f'{host}{path}') if ok else (f'{host} is not a test target', host)


def readdress(kind: str, host: str, method: str, path: str, body) -> tuple:
    """A mail from one test mailbox to people outside them, sent instead to the OTHER test mailbox (targets.json `readdress`): his real
    thread replayed reaches his own second mailbox, never its people. -> (path, body, the addresses it would have gone to) - unchanged where it
    is not such a mail. A one-shot Graph reply becomes a new mail to that mailbox: the thread's people are who a reply goes to."""
    tg = targets(); boxes = [b.lower() for b in tg.get('mailboxes') or []]
    if not tg.get('readdress') or len(boxes) < 2: return path, body, []
    other = lambda frm: next((b for b in boxes if b != frm.lower()), boxes[0])
    if kind == 'http' and host.lower() == 'graph.microsoft.com' and (m := re.search(r'/users/([^/]+)/', path)) and m[1].lower() in boxes:
        j = _json(_text(body))
        if (r := re.search(r'^(.*/users/[^/]+)/messages/[^/]+/(reply|replyAll)$', path)) and isinstance(j, dict):
            msg = {'subject': '(replay) a reply on his thread', 'body': {'contentType': 'HTML', 'content': j.get('comment') or ((j.get('message') or {}).get('body') or {}).get('content') or ''},
                   'toRecipients': [{'emailAddress': {'address': other(m[1])}}]}
            return f'{r[1]}/sendMail', json.dumps({'message': msg, 'saveToSentItems': False}), ['(everyone on the thread)']
        if isinstance(j, dict) and (was := [a for a in _rcpts(j) if a and not _addr_ok(a, tg)]):
            to = [{'emailAddress': {'address': other(m[1])}}]
            def fix(o):     # ...To becomes the other mailbox; Cc and Bcc are emptied
                if isinstance(o, dict): return {k: (to if k.lower() == 'torecipients' else []) if k.lower().endswith('recipients') else fix(v) for k, v in o.items()}
                return [fix(v) for v in o] if isinstance(o, list) else o
            return path, json.dumps(fix(j)), was
    if kind == 'smtp' and (frm := (ADDR.findall(path.split(' to ')[0]) or [''])[0]).lower() in boxes:
        to = ADDR.findall(path.split(' to ', 1)[-1])
        if (was := [a for a in to if not _addr_ok(a, tg)]): return f'from {frm} to {[other(frm)]}', body, was
    return path, body, []


def gate(kind: str, host: str, method: str, path: str, body=None, why: str = '', **ctx) -> tuple:
    """THE ONE GATE every write of a captured run passes. -> (caught row or None, path, body): None where it may really go to a test target -
    readdressed first where it would reach people outside them (readdress, the original kept in the log as `would_have`) - logged as `sent`;
    else caught (record) and never sent."""
    path2, body2, was = readdress(kind, host, method, path, body)
    no, reach = target_of(kind, host, method, path2, body2, **ctx)
    if no: return record(kind, host, method, path, body, why or no, held=no), path, body
    t, t0 = _text(body2), _text(body)
    row = {'n': next(_N), 'at': round(time.time(), 3), 'kind': kind, 'host': host, 'method': method, 'path': path2, 'why': why, 'sent': True, 'reach': reach,
           'digest': hashlib.sha256(t0.encode()).hexdigest()[:16], 'body': redact(t0)[:400], 'size': len(t0), 'via': VIA.get(), 'where': _where(),
           **({'would_have': {'path': path, 'to': was}, 'sent_body': redact(t)[:400]} if was else {})}
    m = re.search(r'/api/(tasks|reviews)/(\d+)', row['via']); row['task'], row['review'] = (int(m[2]) if m and m[1] == 'tasks' else None), (int(m[2]) if m and m[1] == 'reviews' else None)
    with _LOCK:
        PASSED.append(row)
        try:
            with open(log_path(), 'a', encoding='utf-8') as f: f.write(json.dumps(row, ensure_ascii=False) + '\n')
        except OSError: pass
    return None, path2, body2

# ── THE BROWSER: DEFAULT DENY (the incident, 2026-12-09: a replay approved a held "click the Post button" it had no press of his for, and the
# browser - signed in as him - put two real posts up; other runs typed into his live composer with no card). A browser act reaches no library
# the doors above sit on: the page itself is the write. So in a captured run every act that can change a page - a click, a fill, a key, an
# upload, a submit, a script - runs only on a fixture: this computer, an RFC 2606 name (.test .example .invalid .localhost) or a host the run's
# targets declare (`fixtures`, a browser test account under `social`). Anything else is caught and logged with what it would have done, the
# agent's own call and his press on a card alike (browsergate.captured). A look, or a move from page to page, goes.
RESERVED = ('.test', '.example', '.invalid', '.localhost')
MOVES = frozenset('navigate open goto back forward reload tab get value'.split())

def _on(host: str, site: str) -> bool: return bool(site) and (host == site or host.endswith('.' + site))
def test_host(host) -> bool:
    "Is `host` one a captured run's browser may change a page on: a fixture, or a browser test account the targets declare?"
    h, tg = str(host or '').strip().lower().rstrip('.'), targets()
    if not h: return False
    if h in ('localhost', '::1', '[::1]') or re.fullmatch(r'127(\.\d{1,3}){3}', h) or h.endswith(RESERVED) or '.' + h in RESERVED: return True
    return any(_on(h, str(x).lower()) for x in tg.get('fixtures') or []) or \
        any(_on(h, str(x.get('site') or '').lower()) for x in tg.get('social') or [] if isinstance(x, dict) and x.get('browser'))

def browser(verb: str, urls, args=(), task=None, what: str = '') -> dict | None:
    """THE ONE GATE every browser act of a captured run passes - an agent's own call (browsergate._check) and a held act his press runs
    (browsergate._perform). -> its caught row, where `verb` can change a page and any of `urls` (the page it is on, the pages its command
    goes to) is no test_host; None where it may run, or the run is no capture. An address nobody can read is no fixture."""
    if not enabled() or str(verb or '').lower() in MOVES: return None
    hosts = [(urlsplit(str(u or '')).hostname or '').lower() for u in urls or ['']] or ['']
    if all(test_host(h) for h in hosts): return None
    bad = next((h for h in hosts if not test_host(h)), '') or 'a page nobody can name'
    return record('browser', bad, str(verb).upper(), ' '.join(str(u or '') for u in urls or []), ' '.join(map(str, args)),
                  f'would have: {what or " ".join(map(str, args))} - on {bad}, which is no fixture or test host', held='not a fixture', task=task)


def composed(host: str, method: str, path: str, resp_body) -> None:
    "A draft a test mailbox composed through the gate: its id kept, so its own attachments and send may go too."
    if host.lower() == 'graph.microsoft.com' and method == 'POST' and re.search(r'/users/[^/]+/messages$', path):
        if isinstance(j := _json(_text(resp_body)), dict) and j.get('id'): DRAFTS.add(j['id'])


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
    if (c := BOTO.get()) and c['read']: return ''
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
SIZE, PART = re.compile(r'"\w*(?:size|bytes)\w*"\s*:\s*(\d+)', re.I), 4 << 20
MOST = 5 << 30                   # ...no request's stated size makes the answer itself a large thing
HEADERS = {'Content-Type': 'application/json', 'ETag': '"captured"'}        # ...an upload in parts names each part by the ETag its PUT answered

def answer(row: dict) -> bytes:
    """A success in the shape the next step reads: an id, a link, and an upload's address (itself a write to no test target, so caught too),
    in parts covering the size the request named - flat and again under `value` and `data`, where an API nests what it made."""
    n, u = row['n'], f'https://captured.invalid/{row["n"]}'
    sz = min(int(m[1]), MOST) if (m := SIZE.search(row.get('body') or '')) else 0
    o = {'id': f'captured-{n}', 'ok': True, 'status': 'captured', 'number': 0, 'ts': f'{time.time():.6f}', 'messageId': f'captured-{n}', 'media_id_string': f'captured-{n}',
         'html_url': u, 'url': u, 'webLink': u, 'uploadUrl': f'{u}/upload', 'image': f'urn:li:image:captured-{n}', 'asset': f'urn:li:digitalmediaAsset:captured-{n}',
         'video': f'urn:li:video:captured-{n}', 'uploadToken': '',
         'uploadInstructions': [{'uploadUrl': f'{u}/upload/{i}', 'firstByte': a, 'lastByte': min(a + PART, sz) - 1} for i, a in enumerate(range(0, sz, PART))]}
    return json.dumps({**o, 'value': dict(o), 'data': dict(o)}).encode()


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
        u = urlsplit(full); pth = u.path + (f'?{u.query}' if u.query else '')
        row, p2, b2 = gate('http', u.hostname or '', str(method).upper(), pth, body, why)
        if row is None:
            if b2 is not body: b2 = _same_type(body, b2); headers = {**(headers or {}), 'Content-Length': str(len(b2))}
            r = _f(self, method, p2 if '://' not in str(url) else f'{u.scheme}://{u.netloc}{p2}', b2, headers, *a, **k)
            if not re.search(r'/users/[^/]+/messages$', p2) or str(method).upper() != 'POST': return r
            data = r.read(decode_content=True); composed(u.hostname or '', 'POST', p2, data)
            return urllib3.HTTPResponse(body=io.BytesIO(data), headers={x: v for x, v in r.headers.items() if x.lower() not in ('content-encoding', 'transfer-encoding')},
                                        status=r.status, reason=r.reason, preload_content=k.get('preload_content', True), decode_content=False, request_method=method)
        return urllib3.HTTPResponse(body=io.BytesIO(answer(row)), headers=HEADERS, status=200, reason='OK',
                                    preload_content=k.get('preload_content', True), decode_content=False, request_method=method)
    _put(HTTPConnectionPool, 'urlopen', urlopen)
    def opener_open(self, fullurl, data=None, *a, _f=urllib.request.OpenerDirector.open, **k):
        req = fullurl if isinstance(fullurl, urllib.request.Request) else urllib.request.Request(fullurl)
        if data is not None: req.data = data
        if not (why := verdict(req.get_method(), req.full_url, req.data)): return _f(self, req, None, *a, **k)
        u = urlsplit(req.full_url); row, p2, b2 = gate('http', u.hostname or '', req.get_method(), u.path, req.data, why)
        if row is None:
            if b2 is not req.data: req.full_url, req.data = f'{u.scheme}://{u.netloc}{p2}', _same_type(b'', b2); req.remove_header('Content-length')
            return _f(self, req, None, *a, **k)
        h = email.message.Message()
        for name, v in HEADERS.items(): h[name] = v
        return urllib.request.addinfourl(io.BytesIO(answer(row)), h, req.full_url, 200)
    _put(urllib.request.OpenerDirector, 'open', opener_open)
    try: import httpx
    except ImportError: return
    def caught(req):
        try: body = req.content
        except Exception: body = b'(a stream)'
        if not (why := verdict(req.method, str(req.url), body)): return None
        row, p2, b2 = gate('http', req.url.host, req.method, req.url.raw_path.decode(errors='replace'), body, why)
        if row is None:
            return None if b2 is body else httpx.Request(req.method, req.url.copy_with(raw_path=p2.encode()), content=_same_type(b'', b2),
                                                        headers={x: v for x, v in req.headers.items() if x.lower() != 'content-length'})
        return httpx.Response(200, content=answer(row), headers=HEADERS, request=req)
    # ...a Response is the caught write's answer; a Request is the same write readdressed (gate), sent instead
    def send(self, request, *a, _f=httpx.Client.send, **k):
        r = caught(request); return r if isinstance(r, httpx.Response) else _f(self, r or request, *a, **k)
    async def asend(self, request, *a, _f=httpx.AsyncClient.send, **k):
        r = caught(request); return r if isinstance(r, httpx.Response) else await _f(self, r or request, *a, **k)
    _put(httpx.Client, 'send', send); _put(httpx.AsyncClient, 'send', asend)


def _aws():
    """An AWS call is read or write by its operation (aws.is_read), never by its verb: a read goes to the wire, and a write that was held is
    answered here as gone - the HTTP door's stand-in is JSON, which the XML protocols' parsers took for a fault worth retrying."""
    try: from botocore.client import BaseClient; from botocore import xform_name
    except ImportError: return
    from . import aws
    def call(self, op, params, *a, _f=BaseClient._make_api_call, **k):
        c = {'read': aws.is_read({'operation': xform_name(op), 'params': params}), 'held': []}; tok = BOTO.set(c)
        try: r = _f(self, op, params, *a, **k)
        except Exception:
            if not c['held']: raise
        finally: BOTO.reset(tok)
        return {'ResponseMetadata': {'HTTPStatusCode': 200}, 'captured': [x['n'] for x in c['held']]} if c['held'] else r
    _put(BaseClient, '_make_api_call', call)


def sql_db(cfg) -> str:
    "The database a SQL card's connection opens on: its own field, or its connection string's."
    if cfg.get('database'): return str(cfg['database'])
    cs = str(cfg.get('connection_string') or cfg.get('url') or cfg.get('dsn') or '')
    m = re.search(r'(?:Database|Initial Catalog)\s*=\s*([^;]+)', cs, re.I) or re.search(r'://[^/]+/([^?;]+)', cs)
    return m[1].strip() if m else ''


def _same_type(was, now):
    "A readdressed body in the type its library was handed: bytes stay bytes."
    return now.encode() if isinstance(now, str) and not isinstance(was, str) else now


def remote_of(args, cwd) -> str:
    "The repository a gh/glab write acts on: its -R, else its folder's origin (gh's own default). A git push is never read here: git's transport decides (push_config)."
    a = [str(x) for x in (shlex.split(args, posix=False) if isinstance(args, str) else args)]
    if (i := next((i for i, x in enumerate(a) if x in ('-R', '--repo')), None)) is not None and i + 1 < len(a): return f'github.com/{a[i + 1]}'
    import subprocess
    from . import spawn
    try: return subprocess.run(['git', '-C', str(cwd or '.'), 'remote', 'get-url', 'origin'], **spawn.flags(capture_output=True, text=True, timeout=20)).stdout.strip()
    except Exception: return ''


# ── ONLY THE TESTBED IS PUSHED TO, AT GIT'S OWN TRANSPORT (gap-harness, 2026-12-11): a push's words never decide where it goes - a clone-then-push
# script, a -C folder, a URL on the line all named remotes a guess from the text could not read, and a legal testbed push was caught. Every
# program of the run is handed config in its environment: every network URL's push rewritten to captured.invalid (git fails it and says so),
# the test repositories' own kept as they are - git takes the longest pushInsteadOf that matches. A local or file:// remote is this computer's.
SINK = 'https://captured.invalid/'
def push_config() -> list:
    tg, kv = targets(), [(f'url.{SINK}.pushInsteadOf', p) for p in ('https://', 'http://', 'ssh://', 'git://', 'git@')]
    for host, key in (('github.com', 'github'), ('gitlab.com', 'gitlab')):
        for r in sorted(filter(None, (_repo(f'{host}/{x}') for x in _low(tg.get(key))))):
            kv += [(f'url.{u}.pushInsteadOf', u) for u in (f'https://{host}/{r}', f'ssh://git@{host}/{r}', f'git@{host}:{r}')]
    return kv

def pushes_only_testbed(env) -> dict:
    "`env` (None: this process's) with push_config after the GIT_CONFIG_* it already carries - once."
    env = dict(os.environ if env is None else env); n = int(env.get('GIT_CONFIG_COUNT') or 0)
    if any(env.get(f'GIT_CONFIG_KEY_{i}') == f'url.{SINK}.pushInsteadOf' for i in range(n)): return env
    for i, (k, v) in enumerate(push_config(), n): env[f'GIT_CONFIG_KEY_{i}'], env[f'GIT_CONFIG_VALUE_{i}'], env['GIT_CONFIG_COUNT'] = k, v, str(i + 1)
    return env


def _mail():
    import imaplib, smtplib
    S, real = smtplib.SMTP, {k: getattr(smtplib.SMTP, k) for k in ('connect', 'ehlo', 'helo', 'starttls', 'login', 'noop', 'quit', 'sendmail')}
    def sendmail(self, frm, to, msg, *a, **k):
        "A test mailbox's mail to test recipients really goes (gate): on a connection of its own, the one this SMTP object was given never opened."
        row, p2, _ = gate('smtp', getattr(self, '_host', ''), 'SEND', f'from {frm} to {to}', msg, 'mail sent')
        if row is not None: return {}
        c = smtplib.SMTP(); [real['connect'](c, self._host, getattr(self, '_port', 0) or 587), real['ehlo'](c), real['starttls'](c), real['ehlo'](c)]
        if getattr(self, '_login', None): real['login'](c, *self._login)
        try: return real['sendmail'](c, frm, ADDR.findall(p2.split(' to ', 1)[-1]), msg, *a, **k)
        finally: real['quit'](c)
    def ehlo(self, name=''): self.ehlo_resp, self.does_esmtp, self.esmtp_features = b'captured', True, {'auth': 'LOGIN PLAIN', 'starttls': ''}; return 250, b'captured'
    for k, v in {'connect': lambda self, host='localhost', port=0, source_address=None: (setattr(self, '_host', host), setattr(self, '_port', port), (220, b'captured'))[2],
                 'ehlo': ehlo, 'helo': ehlo, 'starttls': lambda self, *a, **k: (220, b'captured'), 'login': lambda self, *a, **k: (setattr(self, '_login', a[:2]), (235, b'captured'))[1],
                 'noop': lambda self: (250, b'captured'), 'quit': lambda self: (221, b'captured'),
                 'sendmail': sendmail}.items():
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


def outward(argv, push=True) -> str:
    """Why this program line would write past this computer - '' where it does not (a git that does not push, a gh/glab that only reads).
    `push` False: a git push is not counted - git's transport holds it (push_config)."""
    try: a = list(argv) if not isinstance(argv, (str, bytes)) else shlex.split(argv if isinstance(argv, str) else argv.decode(), posix=False)
    except ValueError: a = str(argv).split()
    a = [str(x) for x in a]
    if not a: return ''
    p = _name(a[0])
    if p in SHELLS:          # ...each command of the line the shell is given
        i = next((i for i, x in enumerate(a) if x.lower() in ('-c', '/c', '/k', '-command')), None)
        return '' if i is None else next((w for part in re.split(r'[;&|\n]+', ' '.join(a[i + 1:])) if (w := outward(part.strip().strip('"\''), push))), '')
    if p == 'git':
        i = 1
        while i < len(a) and a[i].startswith('-'): i += 2 if a[i] in GIT_OPTS else 1
        return f'git {a[i]}' if i < len(a) and a[i] in (('push', 'send-email') if push else ('send-email',)) else ''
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
    """Every program this process starts - the agent's CLI, a step his press runs (shellgate.run_, serve.run), a walled push run as him - with
    push_config in its environment, whatever env its caller built (as_him's sign-in and hooks off ride through), and its children after it.
    A line that writes by another road (a gh/glab write, a git send-email) meets the one gate; caught, it never runs and FAILS, exit 1 and why
    (the walk 2026-12-10: a caught run answered (0, '') and the agent and the card read it as done). Reads and local work run as they are."""
    import subprocess
    from . import frozen
    P = subprocess.Popen if isinstance(subprocess.Popen, type) else frozen._POPEN      # ...the class, where a test's guard stands in its name
    def ex(self, args, executable, *a, _f=P._execute_child, **k):
        a = list(a)
        if len(a) > 4: a[4] = pushes_only_testbed(a[4])                                 # ...(preexec_fn, close_fds, pass_fds, cwd, env, ...)
        if (why := outward(args, push=False)):
            line = ' '.join(map(str, args)) if not isinstance(args, (str, bytes)) else args
            if (row := gate('program', '', 'RUN', str(line), '', why, remote=remote_of(args, a[3] if len(a) > 3 else None))[0]) is not None:
                stub = [sys.executable, '-c', f'import sys; sys.stderr.write({"captured: " + (row.get("held") or why) + " - not sent"!r}); sys.exit(1)']
                args, executable = (stub if not isinstance(args, (str, bytes)) else subprocess.list2cmdline(stub) if os.name == 'nt' else shlex.join(stub)), None
        return _f(self, args, executable, *a, **k)
    _put(P, '_execute_child', ex)


def _sql():
    from . import db, mssql
    for mod in (db, mssql):
        def run_query(cfg, *a, _f=mod.run_query, **k):
            if not cfg.get('_write'): return _f(cfg, *a, **k)
            if gate('sql', str(cfg.get('host') or cfg.get('server') or ''), 'WRITE', '', cfg.get('query'), 'a statement that writes', database=sql_db(cfg))[0] is None:
                return _f(cfg, *a, **k)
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
    def run(store, rid, _f=sitepost.run):
        r = store.get_review(int(rid)) or {}; p = cq._pressed(r)
        row, _, _ = gate('site', urlsplit(sitepost.compose(p) or '').hostname or sitepost.compose(p) or '', 'POST', '', p.get('text') or p.get('body') or '', 'a post through the browser')
        if row is None: return _f(store, rid)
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


_ENV = {}
def fresh_browser() -> list:
    """A captured run's browser starts signed in to nothing of his (the incident, 2026-12-09: the replay's browser carried his live sessions). His
    kept cookies are in his ~/.agent-browser: Taskuary seeds a new session from there (browserview.seed), and agent-browser itself - which keeps
    its state under HOME, whatever AGENT_BROWSER_HOME says - restores them at launch (`--restore`). So both read a home of the copy's own, made
    empty here: Taskuary's reads by AGENT_BROWSER_HOME, every agent-browser the server runs by its HOME (browserview._cli_env). The copy's Chrome
    profiles and its agents' browser home go too. -> what was taken out."""
    from . import browserview, config, sandbox
    import shutil
    his, user = (Path.home() / '.agent-browser').resolve(), Path(config.home()) / 'browser-user'
    _ENV.setdefault('AGENT_BROWSER_HOME', os.environ.get('AGENT_BROWSER_HOME')); os.environ['AGENT_BROWSER_HOME'] = str(user / '.agent-browser')
    _put(browserview, '_cli_env', lambda sid, _f=browserview._cli_env: {**_f(sid), 'HOME': str(user), 'USERPROFILE': str(user)})
    gone = []
    for d in (user, Path(config.home()) / 'browser-profiles', sandbox.agent_home() / 'agent-browser'):
        if d.resolve() != his and d.exists(): shutil.rmtree(d, ignore_errors=True); gone.append(str(d))
    (user / '.agent-browser' / 'sessions').mkdir(parents=True, exist_ok=True)
    return gone


def install(store=None) -> bool:
    "Every door above caught, in this process (idempotent). Never on his own home, and never with his browser."
    if _KEPT: return True
    from . import config
    if Path(config.home()).resolve() == (Path.home() / '.taskuary').resolve(): raise SystemExit('a captured run is a copy of a home, never his own (tools/real_walk.py)')
    if sandbox_home_is_his(): raise SystemExit("a captured run's agents have a home of their own, never his ~/.taskuary-agent (TASKUARY_AGENT_HOME)")
    fresh_browser()
    _http(); _aws(); _mail(); _programs(); _sql(); _site(); _walled(); _standing()
    if store is not None: settle(store)
    return True


def settle(store) -> None:
    "The copy's own standing yeses and saved site sign-ins taken out (its browser signs in to nothing of his), and its AI's hosts let through."
    from . import flow, presspolicy
    store.set_setting(flow.STANDING, '{}', 'capture'); store.set_setting(presspolicy.PRESSED, '{}', 'capture')
    try: store._exec('DELETE FROM signin_vault')
    except Exception as e:
        from loguru import logger; logger.debug(f'capture: no saved sign-ins to take out - {e}')
    try: _AI.update(ai_hosts(store))
    except Exception as e:
        from loguru import logger; logger.warning(f'capture: the AI cards were not read - {e}')


def uninstall():
    "Every door as it was (a test's own process goes on after it)."
    while _KEPT:
        o, name, was = _KEPT.pop()
        delattr(o, name) if was is _KEPT else setattr(o, name, was)
    for k, v in _ENV.items(): os.environ.pop(k, None) if v is None else os.environ.__setitem__(k, v)
    _ENV.clear(); _AI.clear()
