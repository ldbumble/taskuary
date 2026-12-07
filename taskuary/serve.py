"""A PRESSED COMMAND THAT KEEPS RUNNING STAYS UP FOR ITS TASK (another owner's Windows Codex agent, 2026-12-03: asked for a small web app, it
started its server inside Codex's sandbox - no network, nothing could connect - and ended its turn telling him to run `node server.js` in his
own PowerShell and open the localhost link, which did not work: a job handed back, and a dead end).

THE ONE RUNNER OF A STEP TAKEN ON HIS PRESS (shellgate.perform): the call as the agent's own tool would have run it (shellgate.replay), in its
folder, no input, its output kept in a file of the task's. How it ended is read off STRUCTURE, never words:
  - it exits             -> (exit code, what it printed), as every press always answered;
  - it LISTENS           -> a local address it printed (an http URL on this computer) that now takes a connection: it is a server, and it
                            is KEPT RUNNING - owned by its task, tied to this app (spawn.popen: it ends with the app, however the app ends),
                            ended by Stop on its card or when its task closes (stop_task). The press answers at once with its link;
  - neither, past `timeout` -> ended, and said so.
What a run is now - running, its output's tail, its link - is state(): the card reads it there, never from a copy.
"""
import os, re, socket, subprocess, tempfile, threading, time
from urllib.parse import urlsplit, urlunsplit
from loguru import logger

POLL, TAIL = 0.2, 4000
_LOCK = threading.Lock()
RUNS: dict = {}               # run id -> {'p', 'tid', 'log', 'url', 'command', 'cwd', 'stopped'}
# A LOCAL ADDRESS AS A SERVER PRINTS ONE - structure (a scheme, this computer's host, a port), never what the words around it mean
LOCAL_URL = re.compile(r'\bhttps?://(?:localhost|127\.0\.0\.1|0\.0\.0\.0|\[::1?\])(?::\d{1,5})?(?:/[^\s"\'<>)\]]*)?', re.I)
_ANY = {'0.0.0.0': 'localhost', '[::]': 'localhost', '[::1]': 'localhost', '127.0.0.1': '127.0.0.1', 'localhost': 'localhost'}


def link(url: str) -> str:
    "The address as his browser opens it: a server bound to every address (0.0.0.0, [::]) is reached on localhost."
    u = urlsplit(url)
    host = _ANY.get((u.hostname or '').lower() if ':' not in (u.hostname or '') else f'[{u.hostname}]', u.hostname or 'localhost')
    return urlunsplit((u.scheme, f'{host}:{u.port}' if u.port else host, u.path or '/', u.query, ''))


def answers(url: str, wait: float = 0.5) -> bool:
    "Does something listen at this address now - a TCP connection taken, nothing sent."
    u = urlsplit(url)
    try:
        with socket.create_connection(('127.0.0.1' if u.hostname in ('localhost', '0.0.0.0', '::', '::1') else u.hostname,
                                       u.port or (443 if u.scheme == 'https' else 80)), timeout=wait): return True
    except OSError: return False


def _read(path: str) -> str:
    from .shellgate import text
    try:
        with open(path, 'rb') as f: return text(f.read())
    except OSError: return ''


def listening(said: str) -> str:
    "The first local address in what it printed that takes a connection - '' while none does."
    for m in dict.fromkeys(LOCAL_URL.findall(said or '')):
        if answers(u := link(m)): return u
    return ''


def _start(argv: list, cwd: str, out, env: dict = None) -> subprocess.Popen:
    from . import spawn
    # ...its output unbuffered where the runtime buffers a file (Python): a server's "listening on" line is what tells it is up
    return spawn.popen(argv, cwd=cwd or None, stdout=out, stderr=subprocess.STDOUT, stdin=subprocess.DEVNULL,
                       env={**(os.environ if env is None else env), 'PYTHONUNBUFFERED': '1'})


def run(argv: list, cwd: str = '', tid=None, timeout: float = 300, command: str = '', env: dict = None) -> tuple:
    """(exit code, what it printed, run) - `run` {'run': id, 'url': link} for one kept running because it listens, else None.
    Past `timeout` with neither an end nor a listener it is ended and TimeoutExpired raised, as a run with a timeout always did."""
    from . import spawn
    fd, log = tempfile.mkstemp(prefix='taskuary-run-', suffix='.log')
    with os.fdopen(fd, 'wb') as out: p = _start(argv, cwd, out, env)
    end = time.monotonic() + timeout
    while True:
        rc = p.poll()
        said = _read(log)
        if rc is not None:
            try: os.remove(log)
            except OSError: pass
            return rc, said, None
        if (url := listening(said)):
            rid = f'{tid or 0}-{p.pid}'
            with _LOCK: RUNS[rid] = {'p': p, 'tid': tid, 'log': log, 'url': url, 'command': command, 'cwd': cwd, 'stopped': False}
            logger.info(f'serve: {command[:80] or argv[0]} listens at {url} for task {tid} (run {rid})')
            return 0, said, {'run': rid, 'url': url}
        if time.monotonic() > end:
            spawn.end(p)
            raise subprocess.TimeoutExpired(argv, timeout, said)
        time.sleep(POLL)


def state(rid: str) -> dict:
    "What a kept run is now: running, its link, the tail of what it printed, and its exit code once it ended."
    r = RUNS.get(str(rid))
    if not r: return {'run': str(rid), 'running': False, 'url': '', 'tail': '', 'gone': True}
    rc = r['p'].poll()
    return {'run': str(rid), 'running': rc is None, 'url': r['url'] if rc is None else '', 'tail': _read(r['log'])[-TAIL:],
            'exit': rc, 'stopped': r['stopped'], 'tid': r['tid']}


def stop(rid: str) -> bool:
    "Ends a kept run and all it started. False where there was none still running."
    from . import spawn
    with _LOCK: r = RUNS.get(str(rid))
    if not r or r['p'].poll() is not None: return False
    r['stopped'] = True
    spawn.end(r['p'])
    try: r['p'].wait(timeout=10)
    except subprocess.TimeoutExpired: r['p'].kill()
    return True


def stop_task(tid) -> int:
    "Ends every run its task kept - the task closed. How many were running."
    with _LOCK: ids = [k for k, r in RUNS.items() if str(r['tid']) == str(tid)]
    return sum(stop(k) for k in ids)


def of_task(tid) -> list:
    "The runs a task keeps that still run."
    with _LOCK: ids = [k for k, r in RUNS.items() if str(r['tid']) == str(tid)]
    return [s for k in ids if (s := state(k))['running']]


def stop_all() -> int:
    "Every kept run ended - the app quits (spawn's tie ends them too where it cannot get here)."
    with _LOCK: ids = list(RUNS)
    return sum(stop(k) for k in ids)


import atexit
atexit.register(stop_all)
