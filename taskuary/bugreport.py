"""Report a bug from where it happened: the facts, scrubbed, and a draft the person checks.

The tracker (`ldbumble/taskuary`) is PUBLIC, and this app reads one person's mail. So the facts are
gathered by code - where, the error, versions, the log around it, action names - never by a model
that might reach for a task title, and every string is scrubbed before the person sees the draft.
Nothing leaves from here: the popup shows the text and the person presses Submit on GitHub.
"""
import hashlib, html, json, os, platform, posixpath, re, sys
from datetime import datetime
from pathlib import Path
from urllib.parse import unquote

from . import config
from . import shipped

N_LOG, N_ACTIONS, N_CALLS = 30, 5, 10
_STAMP = re.compile(r'^(\d{4}-\d{2}-\d{2} \d{2}:\d{2}:\d{2}) ')        # logs.setup's file format
_ID = re.compile(r'^(?:\d+|[0-9a-fA-F]{32})$')
_FRAME = re.compile(r'^\s*(?:at\s|File\s|\S+@\S+:\d+)')               # Chrome, Python, Firefox


def _dockerenv(): return Path('/.dockerenv').exists()
def _source(): return (Path(__file__).resolve().parent.parent / 'pyproject.toml').exists()


def install_kind() -> str:
    from . import deps
    if deps.frozen(): return 'exe'
    if _dockerenv() or os.environ.get('TASKUARY_HOME') == '/data': return 'docker'
    return 'source' if _source() else 'pip'


def norm_route(route) -> str:
    """Ids out of a route, so two reports of the same bug on different tasks share a fingerprint."""
    path = str(route or '').split('?')[0]
    return '/'.join(':id' if _ID.match(p) else p for p in path.split('/'))


def _brain(store, slot) -> str:
    """A slot's brain as a CLI name or a connector type - never a Name, which can be an account."""
    from . import agents, aidefaults, llm
    # what the card's job RUNS (agents.resolve_brain, the pick every road reads) - it read the setting raw and guessed a blank its own way
    job = aidefaults.JOB_OF.get(slot['key'])
    st = llm.brain_status(store, agents.resolve_brain(store, job) if job else str(store.get_setting(slot['key']) or '').strip())
    if st.get('Type') != 'cli': return str(st.get('Type') or '')
    key = str(st.get('pick') or '')[4:]
    row = agents.agent_row(store, key) or {}
    try: prof = json.loads(row.get('Config') or '{}')
    except (TypeError, ValueError): prof = {}
    return f"{agents.cli_of(prof if isinstance(prof, dict) else {}, row.get('Name') or key) or 'unknown'} (cli)"


def _fact(f, default='?'):
    # one unreadable fact must not cost the person the whole report
    try: return f()
    except Exception: return default


def env(store) -> str:
    from . import __version__, aidefaults
    brains = list(dict.fromkeys(b for b in (_fact(lambda s=s: _brain(store, s), '') for s in aidefaults.SLOTS) if b))
    conns = _fact(lambda: sorted({c['Type'] for c in store.list_connectors() if c.get('Active') and c.get('Type')}), [])
    v = sys.version_info
    return (f"Taskuary {__version__} ({_fact(install_kind)}) · {platform.system()} {platform.release()} · Python {v.major}.{v.minor}"
            f" · brains: {', '.join(brains) or 'none'} · connectors: {', '.join(conns) or 'none'}")


def _calls(rows) -> list:
    "AI calls by the id their gateway gave each: what whoever runs it looks them up by. An id is the gateway's own random one and says nothing of him."
    return [x for x in ('AI calls (time, status, model, call id):',) if rows] + [f"{r['At']}  {r['Status']}  {r['Model'] or '?'}  {r['CallId']}" for r in rows]


def _when(at):
    """The client's ISO time as the log's own clock: loguru stamps local time, a browser sends UTC."""
    try:
        t = datetime.fromisoformat(str(at).strip().replace('Z', '+00:00'))
        return t.astimezone().replace(tzinfo=None) if t.tzinfo else t
    except (ValueError, OverflowError, OSError): return None


def log_near(at, n=N_LOG) -> str:
    """The `n` lines ending with the last record stamped at or just before `at` (a traceback rides with its
    record); the newest lines when there is no time. A missing log is '', never an error."""
    try: lines = (config.home() / 'taskuary.log').read_text(encoding='utf-8', errors='replace').splitlines()
    except OSError: return ''
    t, end = _when(at) if at else None, len(lines)
    if t:
        # the server logs a failure before its answer reaches the page, so what the error left is at or before `at`
        cut, stamped = t.strftime('%Y-%m-%d %H:%M:%S'), [i for i, l in enumerate(lines) if _STAMP.match(l)]
        before = [i for i in stamped if _STAMP.match(lines[i]).group(1) <= cut]
        if before: end = next((i for i in stamped if i > before[-1]), len(lines))
        elif stamped: end = min(len(lines), stamped[0] + n)
    return '\n'.join(lines[max(0, end - n):end])


def _etype(err) -> str:
    first = str(err or '').strip().split('\n')[0]
    m = re.match(r'([A-Za-z_][\w.]*)\s*:', first)
    return m.group(1) if m else first[:40]


def _frame(stack) -> str:
    return next((l.strip() for l in str(stack or '').splitlines() if _FRAME.match(l)), '')


def fingerprint(err, route, stack) -> str:
    return hashlib.sha1(f'{_etype(err)}|{norm_route(route)}|{_frame(stack)}'.encode()).hexdigest()[:10]


# WHAT THE OWNER ASKED FOR, when they asked (the Assistant's issue.draft, an Advisor "Report this?"): a bug, or a wish. A wish carries
# no error, stack, actions or log - "what I was trying to do / what would help" is the whole of it, and a log beside it is only more to leak
KINDS = ('bug', 'feature')
PREFIX = {'bug': '[bug] ', 'feature': '[feature] '}       # in the title too: GitHub drops `labels=` for anyone but a maintainer
N_SAID = 1000


def collect(store, client: dict) -> dict:
    """The report's facts, unscrubbed: `client` carries screen, route, error, stack, actions and at (ISO) - and, when the owner asked
    for it, kind (bug | feature), trying (what they were trying to do) and happened (what went wrong, or what would help)."""
    c = client or {}
    g = lambda k: str(c.get(k) or '').strip()
    kind = g('kind').lower() if g('kind').lower() in KINDS else ''
    wish = kind == 'feature'
    err, stack = ('', '') if wish else (g('error'), g('stack'))
    # a browser stack repeats the message as its first line; Python's does not
    body = '\n'.join(stack.splitlines()[1:] if stack.startswith(err.split('\n')[0]) and err else stack.splitlines())
    acts = c.get('actions') if isinstance(c.get('actions'), list) and not wish else []
    return {'where': ' '.join(x for x in (g('screen'), f"({g('route')})" if g('route') and not wish else '') if x),
            'error': '\n'.join(x for x in (err, '\n'.join(body.splitlines()[:40])) if x),
            'env': '\n'.join([env(store), *([] if wish else _calls(store.gateway_calls(until=str(_when(g('at')) or '')[:19] or None, limit=N_CALLS)))]), 'log': '' if wish else log_near(g('at')),
            'actions': [str(a)[:80] for a in acts[-N_ACTIONS:]],
            'trying': g('trying')[:N_SAID], 'happened': g('happened')[:N_SAID], 'kind': kind,
            'fingerprint': fingerprint(err or g('happened'), g('route'), stack)}


# ── scrub ────────────────────────────────────────────────────────────────────────────────────
REMOVED = '[removed]'
SAFE_MSG = 'could not prepare a safe report - copy the error yourself'
OWN_REPO = 'ldbumble/taskuary'


class Unsafe(Exception):
    """The scrub could not finish, so nothing is offered: a half-scrubbed report is worse than none."""


# a user name runs to the next separator, spaces and all ("C:\Users\Jordan Smith\AppData"); with none after it, to a space
_UNAME = r'(?:[^\\/\s"\'<>:|]+(?: [^\\/\s"\'<>:|]+)*(?=[\\/])|[^\\/\s"\'<>:|]+)'
_WIN_HOME = re.compile(r'(?i)\b[a-z]:[\\/]+users[\\/]+' + _UNAME)
_NIX_HOME = re.compile(r'(?<![\w~.])(?:/mnt/[a-z]|/[a-z])?/(?:home|Users)/' + _UNAME)      # Linux, macOS, Git Bash, WSL
# a path a quote opened is closed by the quote: "'C:\Users\Pat Lee'" - but only then, or a later quote eats the sentence
_QUOTED_HOME = re.compile(r'(?i)(?<=["\'])(?:[a-z]:[\\/]+users[\\/]+|(?:/mnt/[a-z]|/[a-z])?/(?:home|Users)/)[^\\/"\'<>:|\r\n]{1,64}(?=["\'])')
_EMAIL = re.compile(r'[\w.+%-]+@[\w-]+(?:\.[\w-]+)+')
_URL = re.compile(r'\b[a-z][a-z0-9+.-]*://[^\s<>"\'`)\[\]]+', re.I)      # `[` too: a `[removed]` ends a URL
_GH_HOST = r'(?:[\w-]+\.)*github(?:usercontent)?\.com'
# before the email rule: `git@github.com:org/repo` is a repo, and the email rule would leave `org/repo` behind
_GH = re.compile(r'(?<![\w.-])(' + _GH_HOST + r')[:/]+([\w.-]+/[\w.-]+[^\s<>"\'`)\[\]]*)', re.I)
_IP = re.compile(r'(?<![\w.])(\d{1,3})\.\d{1,3}\.\d{1,3}\.\d{1,3}(?![\w]|\.\d)')
_IP6 = re.compile(r'\[[0-9a-f:]*:[0-9a-f:]*\](?::\d+)?|(?<![\w:])(?:[0-9a-f]{0,4}:){2,7}[0-9a-f]{0,4}(?![\w:])', re.I)
_UNC = re.compile(r'(?<![\w\\~])\\\\[^\\\s]+\\[^\\\s]+')
_HOST = re.compile(r'(?<![\w@.-])(?:[a-z0-9](?:[a-z0-9-]*[a-z0-9])?\.)+([a-z][a-z0-9-]*)(?![\w-]|\.\w)', re.I)
# what makes a dotted word a machine by where it sits: a port, an @, a // or \\ before it, or a word that says so
_HOST_AFTER = re.compile(r':\d+')
_HOST_BEFORE = re.compile(r'(?:@|//|\\\\|(?i:\b(?:host|server|smtp|imap)\s*[=:]?\s*))$')
# ...and by its shape alone only when it ends like an address does: `t.render`, `cfg.store` and `Promise.all` are code
_TLDS = set('com net org io dev app ai co me info biz edu gov mil int uk de fr ch nl be at se no dk fi es it pt ie pl cz ru ua il in '
            'jp cn kr au nz ca us mx br ar za sg hk tw local lan internal corp home intranet example test invalid health cloud '
            'tech online site xyz email'.split())
# a dotted word ending like a file, or starting like a package, is code - `index-x.js:10`, `taskuary.server:12`
_CODE_SUFFIX = set('js py css json ts tsx jsx mjs cjs log md toml yml yaml txt html htm exe dll so cfg ini lock map server pyc pyd '
                   'pdf png jpg jpeg gif svg ico csv xlsx xls docx doc pptx zip gz tar whl sh ps1 bat cmd db sqlite xml env tmp bak '
                   'wasm woff woff2 ttf vue scss less sql jsonl ipynb mp4 webm wav mp3 sock pid conf'.split())
_CODE_HEAD = set('taskuary self this window document os sys json re e err error console math np pd asyncio uvicorn starlette '
                 'fastapi sqlalchemy requests urllib3 sqlite3 http urllib pathlib subprocess threading react node'.split())
_SAFE_HOSTS = {'localhost', 'github.com', 'taskuary.com', 'pypi.org'}
# never a private string, whatever the store says: the report would lose its own address
_SAFE_WORDS = {'taskuary', 'ldbumble', OWN_REPO, 'github', 'github.com', 'taskuary.com', 'localhost', 'the owner', REMOVED}
# a login this generic names no one, and taking it out would eat the word wherever it appears
_GENERIC_LOGINS = {'user', 'users', 'admin', 'administrator', 'root', 'owner', 'default', 'public', 'guest', 'runner', 'localhost', 'home'}
_ACCOUNT_KEY = re.compile(r'user|mail|account|login|address|tenant|host|server|owner|org|repo|domain|site|workspace|team|'
                          r'project|name|url|from|path|folder|dir|cwd|token|secret|password|key', re.I)
_SEP = re.compile(r'[_-]')
_ESC = re.compile(r'\\+u([0-9a-fA-F]{4})|\\+x([0-9a-fA-F]{2})')         # `\\u0020`: an escape inside an escaped string
_JOINERS = re.compile('[\u200c\u200d\u2060\ufeff]')


def _home_dirs() -> list: return [str(_fact(Path.home, ''))]


def _own_homes(text) -> str:
    """This machine's home folder in every spelling a log or a shell gives it, before the generic rule: the generic rule
    cannot know that "C:\\Users\\Jordan Smith said" ends at "Smith", and this one can."""
    forms = set()
    for h in (h for h in _home_dirs() if len(h) > 3):
        fwd = h.replace('\\', '/')
        forms |= {h, fwd, h.replace('\\', '\\\\')}
        if re.match(r'[A-Za-z]:/', fwd): forms |= {f'/{fwd[0].lower()}{fwd[2:]}', f'/mnt/{fwd[0].lower()}{fwd[2:]}'}
    for f in sorted(forms, key=len, reverse=True):
        text = re.sub(re.escape(f) + r'(?![^\\/\s"\'<>:|])', '~', text, flags=re.I)
    return text


def to_home(text) -> str:
    """A user folder becomes `~`: the rest of the path says where it broke, the folder says who."""
    return _NIX_HOME.sub('~', _WIN_HOME.sub('~', _QUOTED_HOME.sub('~', _own_homes(str(text or '')))))


def _safe_host(h) -> bool:
    h = h.lower().rstrip('.')
    return h in _SAFE_HOSTS or any(h.endswith('.' + s) for s in _SAFE_HOSTS)


def _own_repo_path(host, path) -> bool:
    """Is this GitHub path ldbumble/taskuary - after `..`, any case, `.git`, and the API's `/repos` prefix?"""
    p = posixpath.normpath('/' + path.lower().lstrip('/'))
    if host.lower().startswith('api.'): p = re.sub(r'^/repos(?=/)', '', p)
    return bool(re.match(rf'/{OWN_REPO}(?:\.git)?(?:/|$)', p))


def _keep_url(u) -> bool:
    m = re.match(r'[^:]+://([^/:?#]+)(?::\d+)?([^?#]*)', u)
    if not m: return False
    host, path = m.group(1).lower(), m.group(2)
    if host in ('localhost', '127.0.0.1', '[::1]') or host.startswith('127.'): return True
    if host in ('taskuary.com', 'www.taskuary.com') or host.endswith('.taskuary.com'): return True
    return bool(re.fullmatch(_GH_HOST, host)) and _own_repo_path(host, path)


def _url(m):
    """A kept URL loses its query: `?q=` is where a search for a person's name sits."""
    u = m.group(0)
    return re.sub(r'\?[^#]*', '', u) if _keep_url(u) else REMOVED


def _gh(m): return m.group(0) if _own_repo_path(m.group(1), m.group(2)) else REMOVED


def _ip6(m):
    t = m.group(0)
    bare = re.sub(r'^\[(.*)\](?::\d+)?$', r'\1', t)
    return REMOVED if ('::' in bare or bare.count(':') >= 3) and re.search(r'[0-9a-f]{3,4}', bare, re.I) and bare != '::1' else t


def _host(m):
    t, last = m.group(0), m.group(1)
    if _safe_host(t) or t.split('.')[0].lower() in _CODE_HEAD or last.lower() in _CODE_SUFFIX: return t
    # a CamelCase last label is a member or a class (`HTMLButtonElement.onClick`, `exc.OperationalError`); a host's is
    # one case throughout or capitalised, whatever the rest of it is (`Mail.Northwind.com`, `MAIL.NORTHWIND.COM`, `x.Com`)
    if any(c.isupper() for c in last[1:]) and any(c.islower() for c in last): return t
    s, e = m.span()
    before, after = m.string[max(0, s - 12):s], m.string[e:e + 8]
    if _HOST_AFTER.match(after) or _HOST_BEFORE.search(before): return REMOVED
    if after.startswith('('): return t
    return REMOVED if last.lower() in _TLDS else t


def _unescape(t) -> str:
    """The text as a person reads it: `%20`, `%2520`, `\\u0040`, `&#32;` and `+` between letters are how a name hides
    in a URL or a log - decoded until nothing changes, because one layer of decoding uncovers the next."""
    for _ in range(5):
        u = unquote(html.unescape(_ESC.sub(lambda m: c if (c := chr(int(m.group(1) or m.group(2), 16))).isprintable() else m.group(0), t)))
        if u == t: break
        t = u
    # a joiner hides inside a word and goes; a zero-width SPACE stands between two, so it reads as one
    t = _JOINERS.sub('', t).replace('\u200b', ' ').replace('\u00a0', ' ')
    return re.sub(r'(?<=[^\W\d_]{2})\+(?=[^\W\d_]{2})', ' ', t)


def _rules(t) -> str:
    """Everything matched by shape: repos, URLs, addresses, IPs, shares and hosts."""
    t = _URL.sub(_url, _GH.sub(_gh, t))
    t = _IP6.sub(_ip6, _IP.sub(_ip, _EMAIL.sub(REMOVED, t)))
    return _HOST.sub(_host, _UNC.sub(REMOVED, t))


def _ip(m): return m.group(0) if m.group(1) in ('0', '127') else REMOVED      # 0.x.y.z is a version number, not a peer


def _strings(o, key=''):
    """Every string inside a JSON value, with the key it sat under."""
    if isinstance(o, dict):
        for k, v in o.items(): yield from _strings(v, str(k))
    elif isinstance(o, list):
        for v in o: yield from _strings(v, key)
    elif isinstance(o, str): yield key, o


def _json(s):
    try: return json.loads(s) if isinstance(s, str) and s.strip() else (s or {})
    except ValueError: return {}


def _norm(s): return ' '.join(str(s or '').split())
def _head(s): return s[:48].rsplit(' ', 1)[0]           # logs quote a long title by its start


def _key(s): return _norm(_SEP.sub(' ', s.lower()))     # `_` and `-` are spaces: `Renew_the_Payworth_contract.pdf`


def _add(out: dict, s, lo=4, hi=300):
    s = _norm(s).strip(' .,;:!?-')
    if lo <= len(s) <= hi and re.search(r'[^\W\d_]', s) and s.lower() not in _SAFE_WORDS:
        out.setdefault(_key(s), s)
        if len(s) > 60 and len(h := _head(s)) >= 24: out.setdefault(_key(h), h)


def _add_name(out: dict, s):
    """A person by full name and by first name - "Hi Erin," names her as well as "Erin Blake" does."""
    _add(out, s)
    ws = _norm(s).split()
    if len(ws) > 1 and len(f := ws[0].strip(',.;:"\'')) >= 4 and f.isalpha(): _add(out, f)


def _add_text(out: dict, s):
    """A body is matched by its sentences and lines: no report quotes a whole mail, and a 20 KB needle is all cost."""
    s = str(s or '')
    if len(s) <= 200: _add(out, s)
    # the hot loop of the whole scrub (every sentence of every mail): str methods only, no regex per piece
    for p in s.replace('. ', '.\n').replace('! ', '!\n').replace('? ', '?\n').splitlines():
        p = p.strip(' \t.,;:!?-')
        if 12 <= len(p) <= 200:
            k = p.lower()
            if '_' in k or '-' in k or '  ' in k or '\t' in k: k = _key(k)
            if k not in out and k not in _SAFE_WORDS:
                out[k] = p
                if len(p) > 60 and len(h := _head(p)) >= 24: out.setdefault(h.lower(), h)


def _add_person(out: dict, s):
    m = re.match(r'\s*"?([^"<]*?)"?\s*<([^>]+)>', str(s or ''))
    if m: _add_name(out, m.group(1)); _add(out, m.group(2))
    else: _add_name(out, s)


def _catalogue() -> set:
    from . import connectorcatalog
    return {str(w).lower() for c in connectorcatalog.cards() for w in [c.get('type'), c.get('title'), *(c.get('match') or [])] if w}


def _machine() -> list:
    """This computer's own names: the login, the host, the home folder - in a path outside the Users folder, or a log line."""
    import getpass, socket
    fs = [lambda: Path.home().name, getpass.getuser, socket.gethostname, lambda: str(Path.home()), lambda: str(config.home())]
    return [str(v) for v in (_fact(f, '') for f in fs) if v]


def private_strings(store) -> list:
    """What this store knows that a report must not carry: mail, tasks, people, accounts, repos and checkouts, lower-cased."""
    from . import senders, terminal
    out = {}
    for r in store._rows('SELECT Title, Summary FROM task'): _add(out, r['Title']); _add_text(out, r['Summary'])
    for r in store._rows('SELECT Subject, FromName, FromEmail, RecipientsJson, substr(BodyText, 1, 20000) BodyText, '
                         'substr(OwnText, 1, 20000) OwnText FROM message'):
        _add(out, r['Subject']); _add_name(out, r['FromName']); _add(out, r['FromEmail'])
        _add_text(out, r['BodyText']); _add_text(out, r['OwnText'])
        for _, v in _strings(_json(r['RecipientsJson'])): _add_person(out, v)
    for p in store.people(limit=None): _add_name(out, p.get('Name')); _add(out, p.get('Email'))
    o = store.owner() or {}
    for k in ('owner', 'owner_first', 'owner_email'): _add(out, o.get(k))
    for a in senders.own_addresses(store): _add(out, a)
    for s in store.list_sources(active_only=False): _add(out, s.get('Address'))
    # a connector named after its own kind ("jira") is the catalogue talking, and the env line says the same word
    cat = _fact(_catalogue, set()) | {str(c.get('Type') or '').lower() for c in store.list_connectors()}
    for c in store.list_connectors():
        vals = [c.get('Name')] + [v for k, v in _strings(_json(c.get('ConfigJson'))) if _ACCOUNT_KEY.search(k)]
        for v in vals:
            if str(v or '').strip().lower() not in cat: _add(out, v); _add(out, to_home(v))
    for r in terminal.known_repos(store):
        if str(r).lower() != OWN_REPO: _add(out, r); _add(out, str(r).split('/')[0] if '/' in str(r) else '')       # ...and whose it is, said alone
    for a in store.list_agents(active_only=False):
        prof = _json(a.get('Config'))
        if not isinstance(prof, dict): continue
        cm = prof.get('cwd_map') if isinstance(prof.get('cwd_map'), dict) else {}
        for p in [*cm, *(str(v) for v in cm.values()), str(prof.get('cwd') or '')]:
            if str(p).lower() != OWN_REPO: _add(out, p); _add(out, to_home(p))
    for m in _machine():
        if m.lower() not in _GENERIC_LOGINS: _add(out, m)
    # a subject that holds an address meets the text after the address rule took it out: match it in that form too
    for k in [k for k in out if '@' in k or '://' in k]:
        if (r := _rules(k)).strip() != REMOVED: _add(out, r)
    return list(out)                      # lower-cased, as the match reads them; _clean orders the hits


def _present(cands, text) -> list:
    """The candidates the text holds. An interior word of a candidate is a whole word of the text too, so a set
    lookup rules most of ten thousand mails out before any substring search runs."""
    low = _key(text)
    words = set(low.split())
    # ...and a candidate with no letter or digit in it names nobody: blank or punctuation alone ("-", "·") made an EMPTY pattern, which
    # matched between every two non-word characters and filed a report with "[removed]" after each comma and dot (issue #270)
    return [c for c in cands if re.search(r'[^\W_]', c) and words.issuperset(c.split()[1:-1]) and c in low]


def _pattern(h) -> str:
    p = r'[\s_-]+'.join(map(re.escape, h.split()))
    return rf'(?<![^\W_]){p}(?![^\W_])' if len(h) < 12 else p     # a short one is a whole word: not `Mark` in `markdown`


def _clean(text, cands) -> str:
    from . import redact
    # URLs first while their queries are still encoded; then every shape rule once decoding is done, and only then
    # the store's strings - a host goes whole, not as `acmecorp.[removed].com`
    out = _URL.sub(_url, _GH.sub(_gh, to_home(redact.scrub(text))))
    out = _rules(to_home(_unescape(out)))
    # every hit's spans, merged: one alternation would let "X Y" win over an overlapping "Y Z" and leave "Z" behind
    spans = sorted(m.span() for h in _present(cands, out) for m in re.finditer(_pattern(h), out, re.I))
    merged = []
    for a, b in spans:
        if merged and a <= merged[-1][1]: merged[-1][1] = max(merged[-1][1], b)
        else: merged.append([a, b])
    for a, b in reversed(merged): out = out[:a] + REMOVED + out[b:]
    return out


def scrub(text: str, store, known: list = None) -> str:
    """`text` with credentials, mail, names, task text, repos, user folders, addresses and hosts taken out.
    `known` is `private_strings(store)`, for a caller scrubbing many strings against one lookup. Fails closed."""
    try: return _clean(text, private_strings(store) if known is None else known)
    except Exception as e: raise Unsafe(SAFE_MSG) from e


# ── draft ────────────────────────────────────────────────────────────────────────────────────
NO_ERROR = 'Something is wrong'
SYSTEM = shipped.prompt('bugreport')
WANT = {'type': 'object', 'properties': {'title': {'type': 'string'}, 'explanation': {'type': 'string'}},
        'required': ['title', 'explanation']}


FEATURE = shipped.prompt('bugreport-feature')
SAID = {'bug': ('What I was trying to do', 'What happened'), 'feature': ('What I was trying to do', 'What would help')}


def _said(f) -> list:
    a, b = SAID.get(f.get('kind'), ('', ''))
    return [f'{h}: {v}' for h, v in ((a, f.get('trying')), (b, f.get('happened'))) if h and v]


def _ask(store, brain, f) -> dict:
    """The model's title and explanation, or {} - a draft without them is still a report."""
    from . import llm as ai
    try:
        brain = brain or ai.build_llm(store, gear='light', job='summary')
        if not brain: return {}
        wish = f.get('kind') == 'feature'
        user = '\n'.join(_said(f) + [f"Where: {f['where'] or 'unknown'}"] + ([f"Environment: {f['env']}"] if wish else [
            f"Recent actions: {', '.join(f['actions']) or 'none'}", f"Error:\n{f['error'] or 'none reported'}", f"Environment: {f['env']}",
            f"Log lines:\n{f['log'][-3000:]}"]))
        d = ai.ask_json(brain, FEATURE if wish else SYSTEM, user, want=WANT, max_tokens=300).data
        return d if isinstance(d, dict) else {}
    except Exception: return {}


def _cut(s, n=80) -> str:
    """At most `n` characters, never ending inside a `[removed]` or `[redacted:..]` marker."""
    t = s[:n]
    i = t.rfind('[')
    return (t[:i] if i >= 0 and ']' not in t[i:] and len(s) > n else t).rstrip()


def draft(store, client: dict, llm=None) -> dict:
    """The report the popup shows: {title, explanation, where, error, env, log, actions, fingerprint}, every string
    scrubbed. The model is handed the scrubbed facts only, and its answer is scrubbed again. Raises Unsafe."""
    raw = collect(store, client)
    try: known = private_strings(store)
    except Exception as e: raise Unsafe(SAFE_MSG) from e
    S = lambda t: scrub(t, store, known)
    kind = raw['kind']
    f = {**{k: S(v) for k, v in raw.items() if k not in ('actions', 'kind')}, 'actions': [S(a) for a in raw['actions']], 'kind': kind}
    d = {} if client and client.get('local_only') is True else _ask(store, llm, f)
    first = next((l.strip() for l in f['error'].splitlines() if l.strip()), '') or _norm(f['happened'] or f['trying']) or NO_ERROR
    pre = PREFIX.get(kind, '')
    title = _cut(_norm(S(_norm(d.get('title')))).removeprefix(pre.strip()).strip(), 80 - len(pre)) or _cut(first, 80 - len(pre))
    # ...with no model, what the owner said is the explanation, in the two parts the request is written in
    return {**f, 'title': pre + title, 'explanation': S(str(d.get('explanation') or '').strip()) or '\n\n'.join(_said(f))}


# ── a task's agent script ─────────────────────────────────────────────────────────────────────────────────────
ARG_N, OUT_N = 1500, 3000
_REFUSED = re.compile(r'\s*(ERROR|Not done|\{\s*"(not_done|error)"|\{\s*"ok":\s*false)')
_CODE = ('command', 'cmd', 'script', 'code', 'query', 'sql')


# The copyable script can contain unfamiliar names even after scrubbing. Build the
# diagnostic input independently from fixed labels, never from the rendered script.
_TOOLS = {
    'shell': ('bash', 'shell', 'exec_command', 'powershell'),
    'browser': ('browser', 'web', 'hand_over', 'computer'),
    'file read': ('read', 'read_file', 'glob', 'grep'),
    'file change': ('edit', 'write', 'apply_patch', 'write_file'),
    'lookup': ('search_tasks', 'my_task', 'search_knowledge', 'find_tools', 'read_mailbox'),
    'connector': ('run_tool', 'run_system', 'read_system'),
    'proposal': ('propose', 'ask', 'request_review'),
}
_ERRORS = (
    ('timeout', r'timed? ?out|timeout|deadline exceeded'),
    ('rate limit', r'rate.limit|too many requests|\b429\b'),
    ('authentication', r'unauthorized|sign.in required|invalid token|\b401\b'),
    ('permission', r'permission denied|access denied|forbidden|\b403\b'),
    ('missing resource', r'not found|no such file|\b404\b'),
    ('invalid input', r'keyerror|typeerror|invalid argument|validation error'),
    ('connection', r'connection (?:refused|reset)|network error'),
    ('output limit', r'max.tokens|output limit|length limit'),
)


def _signals(items):
    def failure(raw):
        return next((label for label, pattern in _ERRORS if re.search(pattern, raw[:4000], re.I)), 'unspecified')

    for row in items:
        if row.get('kind') != 'turn': continue
        yield 'turn began'
        for s in row.get('steps') or []:
            if s.get('k') == 'said':
                yield 'agent message'
                continue
            if s.get('k') != 'tool': continue
            name = str(s.get('name') or s.get('tool_kind')).lower().removeprefix('mcp__taskuary__')
            tool = next((label for label, names in _TOOLS.items() if name in names), 'other tool')
            out = str(s.get('output') or s.get('out') or '')
            status = s.get('status')
            code = s.get('exit_code', s.get('exitCode'))
            if status in ('failed', 'error', 'refused') or _REFUSED.match(out) or (type(code) is int and code != 0):
                yield f'{tool} failed ({failure(out or str(s.get("why") or ""))})'
            else:
                yield tool + ' ' + (status if status in ('completed', 'running', 'cancelled', 'pending') else 'status unknown')
        for card in row.get('cards') or []:
            if card.get('status') in ('rejected', 'pending', 'approved', 'edited'):
                yield 'review ' + card['status']
        if row.get('fail') or row.get('state') == 'failed':
            yield f'turn failed ({failure(str(row.get("fail") or ""))})'
        elif row.get('state') == 'done':
            yield 'turn ended'


_DIAGNOSE = """Review the numbered events of an agent run. Identify the most actionable failure,
including a possible retry loop or recovery. A later completed call need not be the same operation.
An agent message or ended turn does not prove success. Pending review alone is normal.
Return JSON with event (integer identifying the strongest evidence, 0 if inconclusive),
hypothesis (one tentative sentence), and check (one concrete verification for a maintainer).
Use only supplied facts. Do not guess identities, inputs, intentions, or message contents."""
_DIAGNOSIS = {'type': 'object', 'properties': {'event': {'type': 'integer'}, 'hypothesis': {'type': 'string'},
                                              'check': {'type': 'string'}}, 'required': ['event', 'hypothesis', 'check']}


def diagnose(store, tid, brain=None):
    """Only called from the owner's explicit analysis request. No issue or attachment is submitted."""
    from . import chatlog, llm
    events = list(_signals(chatlog.read(store, tid, 'everything')['items']))
    if not events: return {'text': '', 'note': 'No agent activity to analyze on this task.'}
    # Keep the most recent failure in view even after a long successful recovery.
    failures = [i for i, event in enumerate(events) if ' failed ' in event]
    focus = failures[-1] if failures else len(events) - 1
    indices = sorted(set(range(max(0, len(events) - 80), len(events))) |
                     set(range(max(0, focus - 12), min(len(events), focus + 13))))
    trace = {i + 1: events[i] for i in indices}
    lines = [f'{i}. {v}' for i, v in trace.items()]
    note = 'AI analysis unavailable. Only recorded events are shown.'
    heading = ''
    try:
        brain = brain or llm.build_llm(store, gear='light', job='summary')
        if brain:
            d = llm.ask_json(brain, _DIAGNOSE, '\n'.join(lines), want=_DIAGNOSIS, max_tokens=320).data
            if isinstance(d, dict) and type(d.get('event')) is int:
                n = d['event']
                if n == 0:
                    note = 'AI could not identify a likely failure. Only recorded events are shown.'
                elif n in trace and all(isinstance(d.get(k), str) and d[k].strip() for k in ('hypothesis', 'check')):
                    focus = n - 1
                    heading = (f'AI hypothesis for event {n} (unverified) — {_norm(d["hypothesis"])[:350]}\n'
                               f'Suggested check — {_norm(d["check"])[:300]}\n\n')
                    note = ''
    except Exception:
        pass  # Provider errors may echo sensitive configuration. The local timeline still works.
    nearby = [f'- {i}. {v}' for i, v in trace.items() if abs(i - 1 - focus) <= 3]
    facts = f'Recorded events (excerpt from {len(events)} events)\n' + '\n'.join(nearby)
    return {'text': (scrub(heading, store) if heading else '') + facts, 'note': note}


def _short(s, n) -> str: s = str(s or ''); return s if len(s) <= n else f'{s[:n * 2 // 3]}\n… {len(s) - n:,} characters cut …\n{s[-(n // 3):]}'
def _size(n) -> str: return f'{n:,} characters'


def _shown(s: dict) -> dict:
    """A step's command and its copies with no key or password in them. Only what leaves here is scrubbed, never his own chat (the owner, 2026-12-28)."""
    from . import redact
    from .sessionrecord import _cut, _target
    a = s.get('args') or {}
    out, copies = {}, {}
    for k in ('command', 'cmd'):
        v = a.get(k)
        if isinstance(v, list):
            safe = redact.command_argv(v)
            if safe != v:
                raw = ' '.join(map(str, v))
                copies.update({raw: safe, _cut(raw, 4000): _cut(safe, 4000), _target({k: v}): _target({k: safe})})
        elif isinstance(v, str):
            safe = redact.command(v)
        else:
            continue
        out[k] = safe

    def hide(v, flattened=False):
        if not isinstance(v, str): return v
        if v in copies: return copies[v]
        safe = redact.command(v)
        # A legacy copy without its argv can have lost the end of a multiword value.
        return '[redacted:command]' if flattened and not out and safe != v and redact.MARK not in v else safe

    named = {k: hide(s[k], flattened=k != 'title') for k in ('title', 'text', 'detail') if s.get(k)}
    if out:
        out.update({k: hide(a[k]) for k in ('title', 'description') if a.get(k)})
        named['args'] = {**a, **out}
    return named


def _step(s: dict) -> list:
    """One step as (the script's own words, what somebody wrote) pairs. What a call brought back is left out unless it failed: a query's rows or
    a file's text hold people this store never heard of, and no scrub can know them - its size is said instead. So is a file's text it wrote."""
    if s.get('k') != 'tool': return [('AGENT: ' if s.get('k') == 'said' else f"{str(s.get('k') or '?').upper()}: ", s.get('text'))]
    s = {**s, **_shown(s)}
    out, args = str(s.get('output') or s.get('out') or ''), s.get('args') if isinstance(s.get('args'), dict) else {}
    held = '\n'.join(f"    {k}: {_short(v, ARG_N) if k in _CODE or len(str(v)) <= ARG_N // 3 else '[' + _size(len(str(v))) + ']'}" for k, v in args.items())
    code = s.get('exit_code', s.get('exitCode'))
    exit_info = f' · exit {code}' if type(code) is int else ''
    bad = s.get('status') in ('failed', 'error', 'refused') or _REFUSED.match(out) or (exit_info and code != 0)
    n = len(out) or s.get('cut') or 0
    return [('TOOL ', s.get('name') or s.get('tool_kind')), (' · ', s.get('status') or 'no status'),
            (f"{exit_info}\n", held or '    ' + _short(s.get('text') or s.get('title'), ARG_N)),
            *([('\n  why: ', _short(s['why'], ARG_N))] if s.get('why') else []), *([('\n  edited: ', s.get('file') or 'a file')] if s.get('edit') else []),
            *([('\n  answered: ', _short(out, OUT_N))] if bad and out else [(f'\n  answered: {_size(n)}, left out', '')] if n else [])]


def _row(x: dict) -> list:
    "One row of the chat, as such pairs - a message only by its size: its words are somebody's mail."
    k, at = x.get('kind'), str(_fact(lambda: datetime.fromtimestamp(float(x['at'])).isoformat(' ', 'seconds'), x.get('at') or ''))
    head = f'\n\n[{at}] '
    if k == 'arrival': return [(f"{head}{'THE OWNER' if x.get('own') else 'A MESSAGE'} · {_size(len(str(x.get('words') or '')))}", '')]
    if k == 'card': return [(f'{head}CARD ', x.get('what')), (' · ', x.get('status')), (' ', x.get('why'))]
    if k != 'turn': return [(f"{head}{'THE OWNER' if k == 'line' else str(k).upper()}: ", x.get('text') or x.get('why'))]
    out, steps, left = [(f"{head}TURN · {x.get('state') or ''}" + (f" · {x['ran']:.0f} s" if x.get('ran') else ''), '')], x.get('steps') or [], list(x.get('cards') or [])
    # ...each card at the step it was raised after, as the chat draws it (chatlog._read)
    if x.get('speaker'): out.append((' · ', x['speaker']))
    for number, s in enumerate(steps, 1):
        out += [(f'\n  {number}. ', ''), *_step(s)]
        for c in [c for c in left if s.get('id') and c.get('after') == s['id']]: left.remove(c); out += _row(c)
    return [*out, *(p for c in left for p in _row(c)), *([('\nFAILED: ', x['fail'])] if x.get('fail') else [])]


def script(store, tid: int) -> str:
    """Everything a task's agent did, in order - turns, words, tool calls, cards, presses, failures - for the owner to copy and send by hand.
    What anybody wrote is scrubbed as a report is (scrub), all of it in one pass; the script's own words around it are not (a task titled "Done"
    took the state off every finished turn). Refused whole where that fails: raises Unsafe."""
    from . import chatlog
    t = store.get_task(int(tid)) or {}
    parts = [(f"Agent script · {t.get('Kind') or 'task'} · {t.get('Status') or ''}\n", _fact(lambda: env(store)))]
    for x in chatlog.read(store, int(tid), 'everything')['items']: parts += _row(x)
    if len(parts) == 1: parts.append(('\n\nNo agent has worked on this task yet.', ''))
    if (calls := _calls(store.gateway_calls(int(tid)))): parts.append(('\n\n' + '\n'.join(calls), ''))
    cut = '\n\ue000\n'                                # ...no mail holds it and no rule spans it: each text goes back to its own place
    said = scrub(cut.join(str(w or '').replace('\ue000', '') for _, w in parts), store).split(cut)
    if len(said) != len(parts): raise Unsafe(SAFE_MSG)
    return ''.join(own + w for (own, _), w in zip(parts, said))
