"""SHARE A RESULT (the owner, 2026-10-23: "put on sharing reports/new dashboards or agent result so you can email it out, maybe on
same network you can share results directly via shared link or post report in google drive, sharepoint ... button on report on
bottom named share"). One Share, five ways out, each offered only where it can work (ways):

- EMAIL THE RESULT: a draft on the same review road every send takes - the task's Close out when the result is a task's, else a task
  of its own like ＋ New's - with the result as its text and, at send, as clean HTML beside it (email_html). Nothing leaves here; the
  page opens the draft for its Send. (Share's other email, "Email a summary", is his ask to the task's agent - server.task_email.)
- SHARED LINK: a frozen, escaped snapshot of the one result at /share/<token>, served by a SECOND server on its own port
  (share_app, `share_port`) that knows that one route and nothing else - the app and its /api stay on 127.0.0.1. It runs only
  while the owner has `share_links_lan` on. The token is shown once and only its hash is kept; a link expires (7 days by default)
  and is revoked from Settings.
- ONEDRIVE / GOOGLE DRIVE: the same HTML uploaded to a "Taskuary" folder, through a sign-in that the owner let save files ("Allow
  saving files" on the card - fileaccess.py). No default sign-in asks for that (NEED_MS / NEED_G say how to allow it).

A SHAREABLE RESULT is {kind, title, text, html?, data?} - a report's message, an agent's or a workflow's task (snapshot reads
those from the store, so the page cannot hand in words the store does not hold), or anything a page registers itself with
(a dashboard: website/src/Share.jsx useShare). Client HTML is never trusted: clean_html keeps a short list of tags and no
attributes, and the share page's CSP sandboxes it besides.

Every share is a row of the audit chain (EntityType 'share'): what, how, to whom or where, when."""
import hashlib, html as H, json, re, secrets, socket, threading, time
from datetime import datetime, timedelta
from html.parser import HTMLParser
from fastapi import FastAPI
from fastapi.responses import HTMLResponse
import requests
from loguru import logger

SETTING = 'share_links_lan'
DAYS = 7
MAX_TEXT, MAX_HTML, MAX_ROWS = 200_000, 500_000, 2000
GRAPH = 'https://graph.microsoft.com/v1.0'
FOLDER = 'Taskuary'
MS_FILES = ('files.readwrite', 'files.readwrite.all', 'sites.readwrite.all')
G_FILES = ('https://www.googleapis.com/auth/drive.file', 'https://www.googleapis.com/auth/drive')
NEED_MS = ('the Microsoft sign-in may not save files - turn on "Allow saving files" on the Outlook or Teams card, which signs in again '
           'asking for Files.ReadWrite (a tenant app needs Files.ReadWrite.All granted in Azure)')
NEED_G = 'the Google sign-in may not save files - turn on "Allow saving files" on the Gmail card, which signs in again asking for drive.file'
WAYS = ('email', 'link', 'onedrive', 'gdrive')
# the page a link opens: no script, nothing fetched, no frame, no form - the snapshot's own styles and nothing else
CSP = "default-src 'none'; style-src 'unsafe-inline'; img-src data:; base-uri 'none'; form-action 'none'; frame-ancestors 'none'; sandbox"
HEADERS = {'Cache-Control': 'no-store', 'Pragma': 'no-cache', 'X-Robots-Tag': 'noindex, nofollow, noarchive', 'Referrer-Policy': 'no-referrer',
           'X-Content-Type-Options': 'nosniff', 'X-Frame-Options': 'DENY', 'Content-Security-Policy': CSP}


def _now(): return datetime.now().strftime('%Y-%m-%d %H:%M:%S')
def _hash(tok: str) -> str: return hashlib.sha256(str(tok or '').encode('utf-8', 'surrogateescape')).hexdigest()


# ── the table: only the HASH of a token is kept, so a copy of the database opens no link ──────────────────────────────────
def _table(store):
    with store.lock:
        store.cx.execute('CREATE TABLE IF NOT EXISTS share_link (ShareId INTEGER PRIMARY KEY, TokenHash TEXT UNIQUE, Kind TEXT, Title TEXT, '
                         'Html TEXT, TaskId INTEGER, MessageId INTEGER, CreatedAt TEXT, ExpiresAt TEXT, RevokedAt TEXT, Views INTEGER DEFAULT 0, '
                         'LastViewAt TEXT)')
        store.cx.commit()


# ── rendering: everything escaped first, then a small markdown subset given its tags back ─────────────────────────────────
_INLINE = ((re.compile(r'`([^`]+)`'), r'<code>\1</code>'), (re.compile(r'\*\*(.+?)\*\*'), r'<b>\1</b>'),
           (re.compile(r'(?<![\w*])\*(?!\s)(.+?)(?<!\s)\*(?![\w*])'), r'<i>\1</i>'),
           (re.compile(r'\[([^\]]+)\]\((https?://[^\s)"<>]+)\)'), r'<a href="\2">\1</a>'))


def _inline(s: str) -> str:
    s = H.escape(s, quote=True)
    for rx, to in _INLINE: s = rx.sub(to, s)
    return s


def _cells(line: str) -> list: return [c.strip() for c in line.strip().strip('|').split('|')]


def md_html(text: str) -> str:
    """Markdown as the reports and agents write it - headings, lists, tables, code, bold - as HTML. Every character of the text
    is escaped before any tag is given back, so nothing in a result (a mail it quoted, a cell from a query) can become markup."""
    out, para, lines, i = [], [], str(text or '').replace('\r\n', '\n').split('\n'), 0
    flush = lambda: (out.append(f"<p>{'<br>'.join(_inline(p) for p in para)}</p>"), para.clear()) if para else None
    while i < len(lines):
        ln = lines[i]
        if ln.strip().startswith('```'):
            flush(); j = i + 1
            while j < len(lines) and not lines[j].strip().startswith('```'): j += 1
            out.append(f"<pre>{H.escape(chr(10).join(lines[i + 1:j]))}</pre>"); i = j + 1; continue
        if m := re.match(r'^(#{1,6})\s+(.*)$', ln):
            flush(); n = min(len(m.group(1)) + 1, 6); out.append(f'<h{n}>{_inline(m.group(2))}</h{n}>'); i += 1; continue
        if ln.strip().startswith('|') and i + 1 < len(lines) and re.match(r'^\s*\|?\s*:?-{2,}', lines[i + 1]):
            flush(); head, j, body = _cells(ln), i + 2, []
            while j < len(lines) and lines[j].strip().startswith('|'): body.append(_cells(lines[j])); j += 1
            out.append('<table><thead><tr>' + ''.join(f'<th>{_inline(c)}</th>' for c in head) + '</tr></thead><tbody>'
                       + ''.join('<tr>' + ''.join(f'<td>{_inline(c)}</td>' for c in r) + '</tr>' for r in body) + '</tbody></table>')
            i = j; continue
        if m := re.match(r'^\s*([-*•]|\d+[.)])\s+(.*)$', ln):
            flush(); tag, items = ('ol' if m.group(1)[0].isdigit() else 'ul'), []
            while i < len(lines) and (m := re.match(r'^\s*([-*•]|\d+[.)])\s+(.*)$', lines[i])): items.append(m.group(2)); i += 1
            out.append(f'<{tag}>' + ''.join(f'<li>{_inline(x)}</li>' for x in items) + f'</{tag}>'); continue
        if not ln.strip(): flush()
        else: para.append(ln)
        i += 1
    flush()
    return '\n'.join(out)


def rows_html(rows) -> str:
    """A list of records (a report's rows, a dashboard's data) as one table - the columns every row has, in first-seen order."""
    rows = [r for r in (rows or [])[:MAX_ROWS] if isinstance(r, dict)]
    if not rows: return ''
    cols = list(dict.fromkeys(k for r in rows for k in r))
    cell = lambda v: '' if v is None else f'{v:,}' if isinstance(v, (int, float)) and not isinstance(v, bool) else str(v)
    return ('<table><thead><tr>' + ''.join(f'<th>{H.escape(str(c).replace("_", " "))}</th>' for c in cols) + '</tr></thead><tbody>'
            + ''.join('<tr>' + ''.join(f'<td>{H.escape(cell(r.get(c)))}</td>' for c in cols) + '</tr>' for r in rows) + '</tbody></table>')


class _Clean(HTMLParser):
    KEEP = {'p', 'br', 'b', 'strong', 'i', 'em', 'u', 'code', 'pre', 'h1', 'h2', 'h3', 'h4', 'h5', 'h6', 'ul', 'ol', 'li', 'table', 'thead',
            'tbody', 'tr', 'th', 'td', 'div', 'span', 'section', 'blockquote', 'hr', 'small', 'sub', 'sup', 'caption'}
    DROP = {'script', 'style', 'iframe', 'object', 'embed', 'template', 'noscript', 'svg', 'math', 'head', 'title', 'form', 'select', 'textarea'}
    VOID = {'br', 'hr'}
    def __init__(self): super().__init__(convert_charrefs=True); self.out, self.skip = [], 0
    def handle_starttag(self, tag, attrs):
        if tag in self.DROP: self.skip += 1
        elif not self.skip and tag in self.KEEP:
            span = ''.join(f' {k}="{int(v)}"' for k, v in attrs if k in ('colspan', 'rowspan') and str(v or '').isdigit() and int(v) < 100)
            self.out.append(f'<{tag}{span}>')
    def handle_startendtag(self, tag, attrs):
        if not self.skip and tag in self.VOID: self.out.append(f'<{tag}>')
    def handle_endtag(self, tag):
        if tag in self.DROP: self.skip = max(0, self.skip - 1)
        elif not self.skip and tag in self.KEEP and tag not in self.VOID: self.out.append(f'</{tag}>')
    def handle_data(self, d):
        if not self.skip: self.out.append(H.escape(d, quote=True))


def clean_html(html: str) -> str:
    """HTML a page handed in (a dashboard's own render) with nothing left that runs, loads or links: a short list of tags, no
    attribute but colspan/rowspan, every text node escaped again. The share page's CSP would stop a script anyway; an email
    client and a Drive preview have no CSP, so this is what keeps them clean."""
    p = _Clean(); p.feed(str(html or '')[:MAX_HTML]); p.close()
    return ''.join(p.out)


CSS = ('body{font:15px/1.55 -apple-system,"Segoe UI",Roboto,Helvetica,Arial,sans-serif;color:#22262b;background:#faf8f5;margin:0}'
       'main{max-width:860px;margin:0 auto;padding:28px 20px 48px}h1{font-size:22px;margin:0 0 4px}.meta{color:#77736c;font-size:12.5px;'
       'margin-bottom:22px}table{border-collapse:collapse;margin:10px 0;font-size:13.5px;display:block;overflow-x:auto}th,td{border:1px solid '
       '#e3ded6;padding:5px 9px;text-align:left;vertical-align:top}th{background:#f1ede6}pre{background:#f1ede6;padding:10px;overflow-x:auto;'
       'white-space:pre-wrap}code{background:#f1ede6;padding:0 3px}a{color:#3e6a8a}')


def body_of(snap: dict) -> str:
    """The result's own content as HTML: its text, its rows, the page's cleaned HTML - whichever it has, in that order."""
    return '\n'.join(x for x in (md_html(snap.get('text') or ''), rows_html(snap.get('data')), clean_html(snap.get('html') or '')) if x)


def document(snap: dict, meta: str = None) -> str:
    """The whole page - one result, its title and when it was taken; no app around it, nothing it loads."""
    t = H.escape(str(snap.get('title') or 'Shared result'))
    meta = H.escape(meta if meta is not None else ' · '.join(x for x in (str(snap.get('kind') or '').capitalize(), f"taken {snap.get('at') or _now()}") if x))
    return (f'<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">'
            f'<meta name="robots" content="noindex,nofollow,noarchive"><meta name="referrer" content="no-referrer"><title>{t}</title>'
            f'<style>{CSS}</style></head><body><main><h1>{t}</h1><div class="meta">{meta}</div>{body_of(snap)}</main></body></html>')


def email_html(subject: str, text: str) -> str:
    """The HTML part of a shared result's email, rendered from the text AS SENT - the owner's edits to the draft are in both."""
    return document({'title': subject, 'text': text}, meta='Shared from Taskuary')


# ── what is shared: read from the store where the result lives there ──────────────────────────────────────────────────────
def _rows_of(text: str):
    try: v = json.loads(text)
    except (TypeError, ValueError): return None
    return v if isinstance(v, list) and v and all(isinstance(r, dict) for r in v) else None


def as_text(snap: dict) -> str:
    """The plain-text form - the email's editable draft and its fallback part: the text, else the rows as a markdown table."""
    if snap.get('text'): return snap['text']
    rows = [r for r in (snap.get('data') or [])[:MAX_ROWS] if isinstance(r, dict)]
    if rows:
        cols = list(dict.fromkeys(k for r in rows for k in r)); esc = lambda v: str('' if v is None else v).replace('|', '/').replace('\n', ' ')
        return '\n'.join(['| ' + ' | '.join(map(esc, cols)) + ' |', '|' + '---|' * len(cols)] + ['| ' + ' | '.join(esc(r.get(c)) for c in cols) + ' |' for r in rows])
    return re.sub(r'\n{3,}', '\n\n', re.sub(r'<[^>]+>', '\n', clean_html(snap.get('html') or ''))).strip()


def snapshot(store, req: dict) -> dict:
    """{kind, title, text, data, html, tid, mid, at} - FROZEN now. A report's message and a task's result are read here; only a
    result the store does not hold (a dashboard drawn on the page) brings its own words, and its HTML is cleaned like any."""
    from . import outbox, workflows
    req = req or {}
    kind, mid, tid = str(req.get('kind') or 'result')[:40], req.get('message'), req.get('task')
    title, text, data, html = str(req.get('title') or '').strip(), str(req.get('text') or ''), req.get('data'), str(req.get('html') or '')
    if mid:
        m = store.get_message(int(mid))
        if not m: raise LookupError('that result is not here any more')
        body = str(m.get('BodyText') or '')
        cut = body.find('\n--- raw data ---')
        text = body[:cut] if cut >= 0 else body
        title, tid = title or m.get('Subject') or m.get('TriageTitle') or 'Report', tid or m.get('TaskId')
        if rows := _rows_of(text.strip()): data, text = rows, ''           # a report that is only rows reads as its table
    elif tid:
        t = store.get_task(int(tid))
        if not t: raise LookupError('that task is not here any more')
        run = (workflows.of_task(store, t) or {})
        steps = '\n'.join('- ' + ' - '.join(str(x) for x in (s.get('label') or s.get('kind') or 'step', s.get('status'), s.get('head') or s.get('why')) if x)
                          for s in run.get('steps') or [] if isinstance(s, dict))
        text = outbox.work_of(store, int(tid)) or '\n\n'.join(x for x in (run.get('summary'), steps) if x) or str(t.get('Summary') or '')
        title = title or t.get('Title') or 'Result'
    text, html = text[:MAX_TEXT], html[:MAX_HTML]
    data = [r for r in data[:MAX_ROWS] if isinstance(r, dict)] if isinstance(data, list) else None
    if not (text.strip() or data or clean_html(html).strip()): raise ValueError('there is nothing in this result to share yet')
    return {'kind': kind, 'title': title[:200] or 'Result', 'text': text, 'data': data, 'html': html,
            'tid': int(tid) if tid else None, 'mid': int(mid) if mid else None, 'at': _now()[:16]}


# ── where it can go, each with the sentence why not ───────────────────────────────────────────────────────────────────────
LOOPBACK = ('127.0.0.1', 'localhost', '::1', '')


def lan_address() -> str:
    """This machine's address on its network: the interface a route out would leave by (a UDP connect sends nothing)."""
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
            s.connect(('10.255.255.255', 1)); ip = s.getsockname()[0]
            if not ip.startswith('127.'): return ip
    except Exception: pass          # no route out (offline): the machine's own name is the next best thing
    try: return socket.gethostname()
    except OSError: return ''


# ── THE SHARE-ONLY LISTENER (the owner, 2026-10-23): the app and its whole /api stay on 127.0.0.1; links are served by a second,
# separate server on its own port that knows ONE route - /share/<token> - and nothing else. It runs only while the owner's switch is
# on, binds every interface on that port, and stops when the switch goes off. Whatever else is asked of it is a 404.
SHARE_PORT = 7797
_L = {'srv': None, 'thread': None, 'port': None, 'error': '', 'store': None}
_LOCK = threading.Lock()
share_app = FastAPI(title='Taskuary shared result', docs_url=None, redoc_url=None, openapi_url=None)


@share_app.middleware('http')
async def _share_headers(request, call_next):
    resp = await call_next(request)
    for k, v in HEADERS.items(): resp.headers[k] = v          # every answer on this port, the 404s too: never cached, never framed
    return resp


@share_app.get('/share/{token}', response_class=HTMLResponse)
def _shared_page(token: str):
    """The one page this port serves: the snapshot behind a live token, else one plain 404 for every reason."""
    st = _L['store']
    got = page(st, token) if st is not None else None
    if got is None: return HTMLResponse('<!doctype html><title>Not available</title><p>This link is not available.</p>', 404)
    return HTMLResponse(got)


def share_port(store) -> int:
    try: n = int(str(store.get_setting('share_port', '') or SHARE_PORT).strip())
    except ValueError: n = SHARE_PORT
    return n if 1024 <= n <= 65535 else SHARE_PORT


def listening() -> int | None:
    """The port the share listener answers on now, or None."""
    srv, t = _L['srv'], _L['thread']
    return _L['port'] if srv is not None and t is not None and t.is_alive() and getattr(srv, 'started', False) else None


def _start(port: int) -> str:
    import uvicorn
    srv = uvicorn.Server(uvicorn.Config(share_app, host='0.0.0.0', port=port, log_level='warning', lifespan='off', access_log=False))
    def run():
        try: srv.run()
        except BaseException as e: _L['error'] = f'port {port} could not be opened ({str(e)[:100] or type(e).__name__})'   # SystemExit on a busy port
    t = threading.Thread(target=run, name='taskuary-share', daemon=True)
    _L.update(srv=srv, thread=t, port=port, error='')
    t.start()
    for _ in range(100):
        if getattr(srv, 'started', False) or not t.is_alive(): break
        time.sleep(0.05)
    if getattr(srv, 'started', False): logger.info(f'share links: listening on port {port} for this network'); return ''
    _L['error'] = _L['error'] or f'port {port} could not be opened - another program may hold it; choose another Share port in Settings'
    return _L['error']


def stop_listener():
    srv, t = _L['srv'], _L['thread']
    if srv is not None:
        srv.should_exit = True
        if t is not None: t.join(5)
    _L.update(srv=None, thread=None, port=None)


def sync_listener(store) -> str:
    """Make the listener match the switch: running on the configured port while links are on, gone while they are off.
    '' when it is as it should be, else why links cannot be reached. The demo never opens a port."""
    from . import demo
    with _LOCK:
        _L['store'] = store
        if store.get_setting(SETTING, '0') != '1' or demo.enabled():
            stop_listener(); _L['error'] = ''; return ''
        port = share_port(store)
        if listening() == port: return ''
        stop_listener()
        return _start(port)


def base_url(server: dict = None) -> str:
    """Where someone else on the network opens a link: this machine's address on it, and the share port - '' while none listens."""
    port = listening()
    host = lan_address() if port else ''
    return f"http://{f'[{host}]' if ':' in host else host}:{port}" if host else ''


def link_block(store, server: dict = None) -> str:
    if store.get_setting(SETTING, '0') != '1':
        return 'share links are off - turn on "Share links on your network" in Settings first'
    why = sync_listener(store)
    if why or not base_url(): return why or _L['error'] or 'the share port is not open yet'
    return ''


_CACHE: dict = {}


CHECKING = 'checking the account - a moment'


def _cached(key, f, ttl=300, fetch=True):
    "f()'s answer, kept `ttl` seconds - `fetch` False: what is kept, never f() (a page's read: refresh asks it on the kept lists' clock)."
    hit = _CACHE.get(key)
    if hit and (not fetch or time.time() - hit[0] < ttl): return hit[1]
    if not fetch: return CHECKING
    v = f(); _CACHE[key] = (time.time(), v); return v


def refresh(store) -> None:
    "Whether each account may save files, asked again where the last answer is stale - on the kept lists' clock (keptlists), never the menu's read."
    onedrive_block(store); gdrive_block(store)


def _ms_card(store):
    """The Microsoft card to save through: one whose sign-in may write files (Outlook or Teams - each card opts in on its own,
    fileaccess.py), else the first Outlook card, whose reason is then the one said."""
    cards = [c for k in ('outlook', 'teams') for c in store.connectors_by_type(k, with_secret=True) if c.get('Active')]
    files = lambda c: any(x in str(json.loads(c.get('ConfigJson') or '{}').get('granted_scope') or '').lower().split() for x in MS_FILES)
    return next((c for c in cards if files(c)), None) or next((c for c in cards if c['Type'] == 'outlook'), None)


def _ms_token(store, c):
    from .channels import graph_creds, graph_token
    cfg, sec, _ = graph_creds(store, c)
    return cfg, graph_token(cfg, sec)


def onedrive_block(store, fetch: bool = True) -> str:
    """'' when the Outlook card's sign-in can write files. A signed-in card says what Microsoft granted (granted_scope); a tenant
    app's token carries its roles. Neither is ever widened from here."""
    c = _ms_card(store)
    if not c: return 'no Microsoft account is connected - OneDrive goes through the Outlook or Teams card'
    cfg = json.loads(c.get('ConfigJson') or '{}')
    if cfg.get('auth') == 'user':
        return '' if any(s in str(cfg.get('granted_scope') or '').lower().split() for s in MS_FILES) else NEED_MS
    def check():
        from .calwrite import _claims
        try: _, tok = _ms_token(store, c)
        except Exception as e: return f'the Microsoft account could not be reached ({str(e)[:120]})'
        held = [str(x).lower() for x in (_claims(tok).get('roles') or [])] + str(_claims(tok).get('scp') or '').lower().split()
        return '' if any(h in MS_FILES for h in held) else NEED_MS
    return _cached(('ms', c['ConnectorId']), check, fetch=fetch)


def _g_card(store):
    return next((c for c in store.connectors_by_type('gmail', with_secret=True)
                 if c.get('Active') and json.loads(c.get('ConfigJson') or '{}').get('google_refresh_token')), None)


def gdrive_block(store, fetch: bool = True) -> str:
    c = _g_card(store)
    if not c: return 'no Google account is signed in - the Gmail card holds the Google sign-in'
    def check():
        from .googlecal import token as _google_token
        try: _, granted = _google_token(json.loads(c.get('ConfigJson') or '{}'))
        except Exception as e: return f'the Google account could not be reached ({str(e)[:120]})'
        return '' if any(s in granted.split() for s in G_FILES) else NEED_G
    return _cached(('g', c['ConnectorId']), check, fetch=fetch)


def ways(store, server: dict) -> dict:
    """{way: {ok, why}} - what the Share menu offers, greyed with its reason where it cannot work. A read: an account's answer as last asked."""
    from . import capabilities, demo
    def one(f):
        try: why = f()
        except Exception as e: why = f'could not tell ({str(e)[:120]})'
        return {'ok': not why, 'why': why}
    out = {'email': one(lambda: capabilities.send_refusal(store, 'email')), 'link': one(lambda: link_block(store, server)),
           'onedrive': one(lambda: onedrive_block(store, fetch=False)), 'gdrive': one(lambda: gdrive_block(store, fetch=False))}
    if demo.enabled():          # the demo's doors to the outside are shut - say so here rather than on the press
        out = {k: {'ok': False, 'why': 'the demo shares nothing'} for k in out}
    out['setting'] = store.get_setting(SETTING, '0') == '1'
    return out


# ── the four ways ─────────────────────────────────────────────────────────────────────────────────────────────────────────
def _audit(store, eid, how, actor, snap, **where):
    store.audit('share', int(eid or 0), how, actor, detail={'kind': snap['kind'], 'title': snap['title'], 'task': snap.get('tid'),
                                                            'message': snap.get('mid'), **where})


def email(store, snap: dict, to: list, actor: str = 'owner') -> dict:
    """A draft, never a send: on the result's own task when it is open (its Close out, like Send out results), else on a task of
    its own the way ＋ New starts one. The envelope says `format: html`, so the send renders the approved text as HTML too."""
    from . import capabilities, outbound, slots
    from .store import task_ref
    if no := capabilities.send_refusal(store, 'email'): raise ValueError(no)
    raw = [p.strip() for v in (to if isinstance(to, (list, tuple)) else [to]) for p in str(v or '').replace(';', ',').split(',') if p.strip()]
    bad = [a for a in raw if not outbound.addrs([a])]
    if bad: raise ValueError(f"not a valid email address: {', '.join(bad)}")
    who = outbound.addrs(raw)
    if not who: raise ValueError('pick who it goes to')
    text, subject, tid = as_text(snap), snap['title'], snap.get('tid')
    task = store.get_task(tid) if tid else None
    if task and task.get('Status') not in ('done', 'dropped'):
        out = slots.draft(store, tid, text, to=who[0], subject=subject, agent='owner', channel='email')
        if not out.get('ok'): raise ValueError(out.get('why') or 'the email could not be saved on the task')
        rid = out['review_id']
    else:
        tid = store.create_task({'Title': subject[:300], 'Summary': f'Share "{subject}" with {", ".join(who)}', 'Kind': 'reply', 'Status': 'open',
                                 'Priority': 'normal', 'Source': 'outbox'}, actor)
        from .outbox import ask_row          # his ask, not mail he sent (2026-11-17): the one row New's ask is filed as
        mid = ask_row(store, tid, 'email', who[:1], who[1:], subject, text)
        store.add_route(mid, tid, 'outbox', None, 'you shared a result from Taskuary - drafted for you to approve, then it sends', [], actor)
        rid = store.add_review({'TaskId': tid, 'MessageId': mid, 'Kind': 'draft_reply', 'Status': 'pending', 'DraftText': text,
                                'Deliver': json.dumps({'channel': 'email', 'to': who[:1], 'cc': [], 'subject': subject}),
                                'Reason': f'a result you are sharing with {", ".join(who)} - approve to send it'})
    rv = store.get_review(rid) or {}
    env = json.loads(rv.get('Deliver') or '{}') or {}
    env.update({'cc': [a for a in who[1:] if a.lower() != who[0].lower()], 'format': 'html', 'by': 'owner', 'shared': snap['kind']})
    store.set_review_deliver(rid, json.dumps(env))
    _audit(store, tid, 'email', actor, snap, to=who, review=rid)
    return {'ok': True, 'how': 'email', 'review_id': rid, 'task_id': tid, 'ref': task_ref(tid), 'to': who}


def link(store, snap: dict, server: dict, days: int = DAYS, actor: str = 'owner') -> dict:
    """A link for this one result. The token is returned ONCE - the table keeps its hash - and the page is frozen now."""
    if why := link_block(store, server): raise PermissionError(why)
    _table(store)
    days = max(1, min(int(days or DAYS), 90))
    tok = secrets.token_urlsafe(32)
    exp = (datetime.now() + timedelta(days=days)).strftime('%Y-%m-%d %H:%M:%S')
    sid = store._exec('INSERT INTO share_link (TokenHash,Kind,Title,Html,TaskId,MessageId,CreatedAt,ExpiresAt,Views) VALUES (?,?,?,?,?,?,?,?,0)',
                      (_hash(tok), snap['kind'], snap['title'], document(snap), snap.get('tid'), snap.get('mid'), _now(), exp))
    url = f'{base_url(server)}/share/{tok}'
    _audit(store, sid, 'link', actor, snap, expires=exp)
    return {'ok': True, 'how': 'link', 'id': sid, 'url': url, 'expires': exp}


def page(store, tok: str) -> str | None:
    """The snapshot behind a live token, or None - a token that is unknown, revoked or expired, or links switched off, are all
    the same nothing to whoever asks (no oracle for which)."""
    if store.get_setting(SETTING, '0') != '1' or not re.fullmatch(r'[A-Za-z0-9_-]{20,100}', str(tok or '')): return None
    _table(store)
    r = store._one('SELECT ShareId, Html, ExpiresAt, RevokedAt FROM share_link WHERE TokenHash=?', (_hash(tok),))
    if not r or r.get('RevokedAt') or str(r.get('ExpiresAt') or '') <= _now(): return None
    store._exec('UPDATE share_link SET Views=COALESCE(Views,0)+1, LastViewAt=? WHERE ShareId=?', (_now(), r['ShareId']))
    return r['Html']


def active(store) -> list:
    """The links still open, newest first - for Settings, where each is revoked. Never the token: it was shown once."""
    _table(store)
    return store._rows('SELECT ShareId id, Kind kind, Title title, TaskId task, MessageId message, CreatedAt created, ExpiresAt expires, '
                       'Views views, LastViewAt viewed FROM share_link WHERE RevokedAt IS NULL AND ExpiresAt > ? ORDER BY ShareId DESC', (_now(),))


def revoke(store, sid: int, actor: str = 'owner') -> bool:
    _table(store)
    r = store._one('SELECT ShareId, Title, Kind FROM share_link WHERE ShareId=? AND RevokedAt IS NULL', (int(sid),))
    if not r: return False
    store._exec('UPDATE share_link SET RevokedAt=? WHERE ShareId=?', (_now(), int(sid)))
    store.audit('share', int(sid), 'revoke', actor, detail={'title': r['Title'], 'kind': r['Kind']})
    return True


def _fname(snap) -> str:
    name = re.sub(r'[^\w .-]+', ' ', snap['title']).strip()[:80] or 'Result'
    return f"{name} {snap['at'][:10]}.html"


def onedrive(store, snap: dict, actor: str = 'owner') -> dict:
    """The page as a file in Taskuary/ on the owner's OneDrive (a tenant app: the mailbox's own drive). Returns its link."""
    url = onedrive_put(store, f'{FOLDER}/{_fname(snap)}', document(snap).encode('utf-8'), 'text/html; charset=utf-8')
    _audit(store, 0, 'onedrive', actor, snap, where=url)
    return {'ok': True, 'how': 'onedrive', 'url': url}


def onedrive_put(store, path: str, data: bytes, ctype: str = 'application/octet-stream') -> str:
    """One file onto the owner's OneDrive at `path` (folders made as needed, a name taken renamed), through the Microsoft card that may
    save files. Returns its link. Share's page and an agent's saved file (run_onedrive_save) both come through here."""
    if why := onedrive_block(store): raise PermissionError(why)
    c = _ms_card(store)
    cfg, tok = _ms_token(store, c)
    from urllib.parse import quote
    if cfg.get('auth') == 'user': root = f'{GRAPH}/me/drive'
    else:
        box = next((s['Address'] for s in store.list_sources() if s.get('Channel') == 'email' and s.get('Address')
                    and (not s.get('ConnectorId') or s['ConnectorId'] == c['ConnectorId'])), '')
        if not box: raise PermissionError('the Outlook card names no mailbox whose OneDrive to put it in')
        root = f'{GRAPH}/users/{quote(box)}/drive'
    r = requests.put(f'{root}/root:/{quote(path.strip("/"))}:/content', params={'@microsoft.graph.conflictBehavior': 'rename'},
                     headers={'Authorization': f'Bearer {tok}', 'Content-Type': ctype}, data=data, timeout=60)
    if r.status_code >= 300: raise RuntimeError(f'OneDrive refused the upload ({r.status_code}): {r.text[:200]}')
    return (r.json() or {}).get('webUrl') or ''


def file_bytes(cfg: dict) -> tuple:
    """(bytes, content type) of a file an agent saves: `text` as UTF-8, or `data` as base64 - never a path, so the server opens nothing
    it is handed. Capped at Graph's one-request upload (4 MB)."""
    import base64, binascii, mimetypes
    if cfg.get('data'):
        try: b = base64.b64decode(str(cfg['data']), validate=True)
        except (binascii.Error, ValueError): raise ValueError('data must be base64 - or send the words as text')
    elif cfg.get('text') is not None: b = str(cfg['text']).encode('utf-8')
    else: raise ValueError('nothing to save - send text, or data as base64')
    if len(b) > 4 * 1024 * 1024: raise ValueError('the file is over 4 MB - save it in parts, or say where it is and the owner moves it')
    return b, mimetypes.guess_type(str(cfg.get('path') or ''))[0] or ('text/plain; charset=utf-8' if cfg.get('text') is not None else 'application/octet-stream')


def run_onedrive_save(cfg):
    """{"path": "Taskuary/Q3 summary.md", "text": "..."} or {"path", "data": "<base64>"} - an agent saves a file to the owner's OneDrive.
    A file is not a message (the owner, 2026-10-25), so it runs at the card's write Authority with no press - and the answer is where it
    landed, which the agent says in its report. `store` arrives via resolve_cfg."""
    path = str(cfg.get('path') or '').strip().strip('/')
    if not path or path.endswith('/'): raise ValueError('name the file - e.g. Taskuary/Q3 summary.md')
    b, ctype = file_bytes(cfg)
    url = onedrive_put(cfg['store'], path, b, ctype)
    return f'saved {path.rsplit("/", 1)[-1]} to OneDrive', f'Saved to OneDrive: {path} - {url}'


def gdrive(store, snap: dict, actor: str = 'owner') -> dict:
    """The page as a file in a Taskuary folder on the owner's Google Drive. drive.file sees only what this app made, so the
    folder is found (or made) among those."""
    if why := gdrive_block(store): raise PermissionError(why)
    from .googlecal import token as _google_token
    tok, _ = _google_token(json.loads(_g_card(store).get('ConfigJson') or '{}'))
    hdr = {'Authorization': f'Bearer {tok}'}
    q = f"name='{FOLDER}' and mimeType='application/vnd.google-apps.folder' and trashed=false"
    r = requests.get('https://www.googleapis.com/drive/v3/files', headers=hdr, params={'q': q, 'fields': 'files(id)', 'pageSize': 1}, timeout=30)
    if r.status_code >= 300: raise RuntimeError(f'Google Drive refused ({r.status_code}): {r.text[:200]}')
    fid = ((r.json() or {}).get('files') or [{}])[0].get('id')
    if not fid:
        r = requests.post('https://www.googleapis.com/drive/v3/files', headers={**hdr, 'Content-Type': 'application/json'}, timeout=30,
                          params={'fields': 'id'}, data=json.dumps({'name': FOLDER, 'mimeType': 'application/vnd.google-apps.folder'}))
        if r.status_code >= 300: raise RuntimeError(f'Google Drive could not make the {FOLDER} folder ({r.status_code}): {r.text[:200]}')
        fid = (r.json() or {}).get('id')
    bound = 'taskuary' + secrets.token_hex(8)
    meta = json.dumps({'name': _fname(snap), 'parents': [fid], 'mimeType': 'text/html'})
    body = (f'--{bound}\r\nContent-Type: application/json; charset=UTF-8\r\n\r\n{meta}\r\n--{bound}\r\nContent-Type: text/html; charset=UTF-8\r\n\r\n'
            f'{document(snap)}\r\n--{bound}--').encode('utf-8')
    r = requests.post('https://www.googleapis.com/upload/drive/v3/files', params={'uploadType': 'multipart', 'fields': 'id,webViewLink'},
                      headers={**hdr, 'Content-Type': f'multipart/related; boundary={bound}'}, data=body, timeout=60)
    if r.status_code >= 300: raise RuntimeError(f'Google Drive refused the upload ({r.status_code}): {r.text[:200]}')
    url = (r.json() or {}).get('webViewLink') or ''
    _audit(store, 0, 'gdrive', actor, snap, where=url)
    return {'ok': True, 'how': 'gdrive', 'url': url}


# A TASK PLAYED BACK (the owner, 2026-12-25): the page draws the film (website/src/replayFilm.js) from kinds and numbers, never a word of the
# task, and hands it here to be the MP4 every network takes - by the one converter a post's video uses. It goes nowhere from here: he saves it
# or shares it himself. Kept under a name nobody can guess, for a day.
REPLAY_MAX, REPLAY_KEPT = 100_000_000, 86400
def replay_folder():
    from . import config
    return config.home() / 'scratch' / 'replays'


def replay_old(p, now: float = None) -> bool:
    "Past its day - and one another save has just cleared away is no fault."
    try: return (now or time.time()) - p.stat().st_mtime > REPLAY_KEPT
    except FileNotFoundError: return False


def replay_video(store, tid: int, film: bytes, actor: str = 'owner') -> dict:
    """{name, url} of the film as an MP4. ValueError where what came is no film; RuntimeError with the converter's own words."""
    from . import linkedin
    if film[:4] != b'DKIF': raise ValueError('that is not a replay')
    d = replay_folder(); d.mkdir(parents=True, exist_ok=True)
    for old in d.iterdir():
        if replay_old(old): old.unlink(missing_ok=True)
    raw = d / f'{secrets.token_urlsafe(18)}.ivf'; raw.write_bytes(film)
    try: out = linkedin.as_mp4(raw)
    finally: raw.unlink(missing_ok=True)
    _audit(store, tid, 'video', actor, {'kind': 'replay', 'title': 'Replay', 'tid': int(tid)})
    return {'name': REPLAY_NAME, 'url': f'/api/task-outputs/replays/{out.stem}'}


REPLAY_NAME = 'Taskuary replay.mp4'
def replay_file(key: str):
    "The MP4 behind a replay's address, or None: one of those kept, never a path made of what was asked."
    return next((p for p in replay_folder().glob('*.mp4') if secrets.compare_digest(p.stem.encode(), str(key).encode()) and not replay_old(p)), None)


def share(store, server: dict, req: dict, actor: str = 'owner') -> dict:
    """One press of one way. ValueError/LookupError/PermissionError say why it did not go; nothing half-happens."""
    how = str((req or {}).get('how') or '')
    if how not in WAYS: raise ValueError(f"share how? one of {', '.join(WAYS)}")
    snap = snapshot(store, req)
    if how == 'email': return email(store, snap, req.get('to') or [], actor)
    if how == 'link': return link(store, snap, server, req.get('days') or DAYS, actor)
    return (onedrive if how == 'onedrive' else gdrive)(store, snap, actor)


# ── THE AGENT SETS THE SHARE UP (the owner, 2026-11-08: a dashboard turn ended "Share the dashboard with Gail, or say if she would rather get
# it by mail" as prose): a reply on the person's own chat or an email on the agent's task - the cards every send takes - marked with what it
# shares (`share` on the envelope), so the chat draws the dashboard over its "Share with <name>". Nothing is sent before that press.
def _way(store, tid: int, to: str) -> str:
    "chat or email: how the person last wrote on this task - their newest message's channel - else how the task came in."
    who = str(to or '').strip().lower()
    msgs = [m for m in store.list_messages(int(tid)) if m.get('Direction') != 'out']
    m = next((m for m in reversed(msgs) if who and who.split()[0] in f"{m.get('FromName') or ''} {m.get('FromEmail') or ''}".lower()), msgs[-1] if msgs else {})
    return 'email' if str(m.get('Channel') or 'email').lower() == 'email' else 'chat'


def agent_share(store, tid: int, report, to: str, text: str, via: str = '', actor: str = 'agent') -> dict:
    """{ok, review, via, says} - or ValueError with what to fix. `report` the number of a report of the owner's (#report=N) - one they have,
    or a routine saved from this task."""
    from . import dashboards, slots, wrapup
    from .calwrite import people_of
    src = store.get_source(int(report)) if str(report or '').isdigit() else None
    if not src or src.get('Channel') != 'report':
        from .agenttools import refusal
        raise ValueError(refusal(f'there is no report {report}' if str(report or '').strip() else 'no report was named to share',
                                 "`report` is the N of its #report=N - search_tasks gives it on a report's hit"))
    title, text, to = dashboards.cfg_of(src).get('title') or src.get('Address') or 'Report', str(text or '').strip(), str(to or '').strip()
    if not text or not to: raise ValueError('say who it goes `to`, and in `text` what goes with it')
    via = via if via in ('chat', 'email') else _way(store, tid, to)
    if via == 'chat': out = wrapup.agent_reply(store, tid, text, actor, to=to)
    else:
        got, _ = people_of(store, [to])
        if not got: raise ValueError(f"no address for {to} in the owner's mail or directory - give the address, or ask the owner for it")
        out = slots.draft(store, tid, text, to=got[0], subject=title, agent=actor, channel='email')
    if not out.get('ok'): raise ValueError(out.get('why') or 'the share could not be set up')
    rid = out['review_id']
    env = json.loads((store.get_review(rid) or {}).get('Deliver') or '{}') or {}
    store.set_review_deliver(rid, json.dumps({**env, 'share': {'report': int(report), 'title': title, 'to': to}}))
    _audit(store, tid, f'agent-{via}', actor, {'kind': 'dashboard', 'title': title}, to=[to], review=rid)
    return {'ok': True, 'review': rid, 'via': via, 'says': f"Set up for the owner's press: {title} to {to} by {via}, with the dashboard drawn over "
                                                         f"its Share with {to.split()[0]}. Nothing is sent until they press it."}
