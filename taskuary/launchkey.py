"""One-time launch keys: the page carries the owner token only to a window Taskuary opened itself (R29).

The page used to seed the owner token for ANY caller. Host and Origin keep other web sites out, but not another process
on this machine: a restricted session's shell or its agent browser could fetch / and become the owner. So the token is
seeded only for `/?k=<key>`, a key minted here - by the desktop and the CLI in-process, or by the owner-only
POST /api/launch-key - used once, within TTL seconds. A tab already holding the token in localStorage needs none.

Stdlib only, imported before uvicorn starts: cli.open_when_ready's thread must import nothing (its docstring says why)."""
import html, http.client, json, os, pathlib, re, secrets, threading, time, urllib.parse

TTL = 120
_KEYS, _LOCK = {}, threading.Lock()

def mint() -> str:
    k = secrets.token_urlsafe(24)
    with _LOCK:
        now = time.monotonic()
        for o in [o for o, exp in _KEYS.items() if exp <= now]: _KEYS.pop(o)
        _KEYS[k] = now + TTL
    return k

def redeem(k) -> bool:
    "True once for a key minted here and not yet expired; the key is spent either way."
    with _LOCK: exp = _KEYS.pop(str(k or ''), None)
    return bool(exp and exp > time.monotonic())

# An agent's session, by what Taskuary put in its environment (terminal.session_env): any ONE marker is enough, because a
# session that unsets its token keeps the rest (cli.session decides whose session it is).
# guard.stranger_token's and guard.task_proof's shapes, matched here without guard: this module imports nothing of ours.
MARKERS = ('TASKUARY_TASK', 'TASKUARY_SID', 'TASKUARY_AGENT')
STRANGER_TOKEN, TASK_TOKEN = re.compile(r's1\.(\d{1,12})\.[0-9a-f]{32}'), re.compile(r'p1\.(\d{1,12})\.[0-9a-f]{32}')
SESSION_TOKEN = re.compile(r'[ps]1\.(\d{1,12})\.[0-9a-f]{32}')

def in_session() -> bool:
    return any(os.environ.get(k) for k in MARKERS) or bool(SESSION_TOKEN.fullmatch(os.environ.get('TASKUARY_TOKEN') or ''))

def link(url: str) -> str: return f"{url.rstrip('/')}/?k={mint()}"

def via_file(url: str, folder) -> pathlib.Path:
    """An owner-only file, a page that goes on to `url` - for a keyed `url` handed to a browser process. Its command line
    is in any local process's reach (the process list), so it carries the path of this file instead, and the file sits in
    `folder` (Taskuary's home, which the floor keeps a stranger's session out of), owner-only. Files older than TTL go
    first: by then their key is spent or expired, and the CLI that wrote one has usually exited."""
    d = pathlib.Path(folder); d.mkdir(parents=True, exist_ok=True)
    for o in d.glob('*.html'):
        try:
            if o.stat().st_mtime < time.time() - TTL: o.unlink()
        except OSError: pass
    f = d / f'{secrets.token_hex(8)}.html'
    fd = os.open(f, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    with os.fdopen(fd, 'w', encoding='utf-8') as w:
        w.write(f'<!doctype html><meta charset="utf-8"><meta http-equiv="refresh" content="0;url={html.escape(url)}">'
                f'<title>Taskuary</title><script>location.replace({json.dumps(url)})</script>')
    return f

# A CHALLENGE IN PLACE OF A TOKEN ON DISK (the owner, 2026-11-25: the owner token lives in the server's memory alone): another process of the
# owner's - Taskuary started again, `taskuary --link` - is handed a launch key by the running server once it reads back a one-time word the
# server wrote into its home's launch folder (owner-only, and kept from a stranger's session by the floor) - within TTL, used once
_WORDS: dict = {}

def challenge(folder) -> str:
    "A one-time word written to an owner-only file in `folder`: the file's name, which the caller reads it back by."
    d = pathlib.Path(folder); d.mkdir(parents=True, exist_ok=True)
    name, word = f'{secrets.token_hex(8)}.word', secrets.token_urlsafe(24)
    fd = os.open(d / name, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    with os.fdopen(fd, 'w', encoding='utf-8') as w: w.write(word)
    with _LOCK: _WORDS[name] = (word, time.monotonic() + TTL, d / name)
    return name

def proved(name, word) -> bool:
    "True once for the word `challenge` wrote under `name`, read back within TTL; the word and its file are spent either way."
    with _LOCK: got = _WORDS.pop(str(name or ''), None)
    if not got: return False
    try: got[2].unlink()
    except OSError: pass
    return got[1] > time.monotonic() and secrets.compare_digest(got[0].encode(), str(word or '').encode())

def remote_link(url: str, folder) -> str:
    """A keyed address from ANOTHER process's server (the instance already running) - asked for a challenge, the word read back from the
    running server's `folder` (its home) - or the plain one if it gives none. Never asked for from inside an agent's session (in_session):
    the key opens the page that carries the owner token, and the server refuses a process it started all the same (server.launch_key)."""
    if in_session(): return url
    u = urllib.parse.urlsplit(url)
    def ask(body: dict) -> dict:
        conn = http.client.HTTPConnection(u.hostname, u.port or 80, timeout=5)
        try:
            raw = json.dumps(body).encode()
            conn.request('POST', '/api/launch-key', body=raw, headers={'Content-Type': 'application/json', 'Content-Length': str(len(raw))})
            r = conn.getresponse()
            return json.loads(r.read() or b'{}') if r.status == 200 else {}
        finally: conn.close()
    try:
        got = ask({})
        name = str(got.get('challenge') or '')
        if name and re.fullmatch(r'[0-9a-f]{16}\.word', name):
            got = ask({'challenge': name, 'word': (pathlib.Path(folder) / 'launch' / name).read_text(encoding='utf-8')})
        k = str(got.get('key') or '')
    except (OSError, ValueError, http.client.HTTPException): k = ''
    return f"{url.rstrip('/')}/?k={urllib.parse.quote(k)}" if k else url
