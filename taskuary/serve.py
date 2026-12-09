"""A PRESSED COMMAND RUNS AS LONG AS IT RUNS, AND HIS PRESS NEVER WAITS FOR IT (the owner, 2026-12-08: "it still can't run sql.. not acceptable..";
"we can't just fail.."): his walled agent's database backup and upload, run as him on his press, was run inside the press's own request, killed
at a fixed 300 s, and its card read "It failed: Command [...] timed out" - his job cut off halfway).

THE ONE RUNNER OF A STEP TAKEN ON HIS PRESS (shellgate.perform): the call as the agent's own tool would have run it (shellgate.replay), in its
folder, no input. It starts DETACHED - its own process, never tied to the app, so a restart or a quit leaves it running - under a small wrapper
that writes its output to a log in the task's files and its exit code beside its record (RUNS_DIR/<run>.exit) when it ends. No time limit:
Stop on its card (stop), or its task closing (stop_task), is the only way it ends early. How it went is read off STRUCTURE, never words:
  - it exits within a moment (GRACE) -> (exit code, what it printed), as every press always answered; nothing is kept;
  - it LISTENS                       -> a local address it printed that takes a connection: a server, kept running, his press answered
                                        with its link;
  - neither, after GRACE            -> kept running, his press answered at once; `watch` follows it - its link once it listens
                                        (shellgate.listens), and its end to shellgate.ran_out, which settles its card and tells its agent once.
What a run is now - running, since when, its output's tail, its link, how it ended - is state(), read off its record on disk: the card reads it
there, after a restart as before it (resume picks up the watching).
"""
import json, os, re, socket, subprocess, sys, threading, time, uuid
from datetime import datetime
from urllib.parse import urlsplit, urlunsplit
from loguru import logger

POLL, TAIL, GRACE, EVERY = 0.2, 4000, 5.0, 1.0
_LOCK = threading.Lock()
RUNS: dict = {}               # run id -> its wrapper's Popen, for the runs started by this process (the rest are read by pid off their record)
_WATCHED: set = set()
_GEN = [0]                    # ...each watcher follows for the generation it started in: reset() ends them all, nothing handed on
# A LOCAL ADDRESS AS A SERVER PRINTS ONE - structure (a scheme, this computer's host, a port), never what the words around it mean
LOCAL_URL = re.compile(r'\bhttps?://(?:localhost|127\.0\.0\.1|0\.0\.0\.0|\[::1?\])(?::\d{1,5})?(?:/[^\s"\'<>)\]]*)?', re.I)
_ANY = {'0.0.0.0': 'localhost', '[::]': 'localhost', '[::1]': 'localhost', '127.0.0.1': '127.0.0.1', 'localhost': 'localhost'}
# THE WRAPPER: the command, its output to the log, its exit code written once it ends - stdlib only, so it runs isolated (-I) or from the sealed
# app (python -m taskuary.serve), and it outlives the app that started it
WRAP = r'''
import os, subprocess, sys
log, ex, cmd = sys.argv[1], sys.argv[2], sys.argv[3:]
with open(log, 'ab', buffering=0) as f:
    try: rc = subprocess.call(cmd, stdin=subprocess.DEVNULL, stdout=f, stderr=subprocess.STDOUT, creationflags=0x08000000 if os.name == 'nt' else 0)
    except OSError as e: f.write(f'{e}\n'.encode()); rc = 127
with open(ex + '.part', 'w') as f: f.write(str(rc))
os.replace(ex + '.part', ex)
'''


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


# ── its record on disk: what the card, a restart and Stop read ──────────────────────────────────────────────────────────────────────────
def _dir():
    from . import config
    (d := config.home() / 'runs').mkdir(parents=True, exist_ok=True); return d
def _meta(rid) -> dict:
    try: return json.loads((_dir() / f'{_safe(rid)}.json').read_text(encoding='utf-8'))
    except (OSError, ValueError): return {}
def _save(m: dict):
    f = _dir() / f"{m['run']}.json"; t = f.with_suffix('.part')
    t.write_text(json.dumps(m), encoding='utf-8'); os.replace(t, f)
def _safe(rid) -> str: return re.sub(r'[^\w-]', '', str(rid))
def _all() -> list: return [m for f in sorted(_dir().glob('*.json')) if (m := _meta(f.stem))]
def _code(m: dict):
    "Its command's exit code, from the wrapper's file - None while it runs, or where it never wrote one (ended from outside)."
    try: return int((_dir() / f"{m['run']}.exit").read_text().strip())
    except (OSError, ValueError, KeyError): return None
def _alive(m: dict) -> bool:
    from . import spawn
    if (p := RUNS.get(m.get('run'))) is not None: return p.poll() is None
    return bool(m.get('stamp')) and spawn._stamp(int(m.get('pid') or 0)) == m['stamp']       # ...the same process, never a pid reused since


def _wrapped(log: str, ex: str, argv: list) -> list:
    if getattr(sys, 'frozen', False): return [sys.executable, '-m', 'taskuary.serve', log, ex, *argv]
    return [sys.executable, '-I', '-c', WRAP, log, ex, *argv]


def _start(argv: list, cwd: str, log: str, ex: str, env: dict = None) -> subprocess.Popen:
    from . import spawn
    # ...its output unbuffered where the runtime buffers a file (Python): a server's "listening on" line is what tells it is up
    kw = dict(cwd=cwd or None, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, outlive=True,
              env={**(os.environ if env is None else env), 'PYTHONUNBUFFERED': '1'})
    if spawn.closing(): raise OSError('Taskuary is closing - nothing new starts now')
    if os.name != 'nt': return spawn.bare(_wrapped(log, ex, argv), start_new_session=True, **kw)
    # ...no window, its own group, and out of any job the app is in (CREATE_BREAKAWAY_FROM_JOB) where that job lets it - else still its own
    try: return spawn.bare(_wrapped(log, ex, argv), creationflags=spawn.CREATE_NO_WINDOW | 0x00000200 | 0x01000000, **kw)
    except OSError: return spawn.bare(_wrapped(log, ex, argv), creationflags=spawn.CREATE_NO_WINDOW | 0x00000200, **kw)


def _drop(m: dict):
    for f in (m.get('log'), _dir() / f"{m['run']}.exit", _dir() / f"{m['run']}.json"):
        try: os.remove(f)
        except (OSError, TypeError): pass
    RUNS.pop(m['run'], None)


def run(argv: list, cwd: str = '', tid=None, command: str = '', env: dict = None) -> tuple:
    """(exit code, what it printed, run). `run` None for one that ended within GRACE; {'run', 'url'} for one that listens; {'run', 'running':
    True, 'log', 'since'} for one still at work - kept running, followed by `watch`. Never ended for running long."""
    from . import outputs
    rid = f'{int(tid or 0)}-{uuid.uuid4().hex[:10]}'
    (d := outputs.folder(int(tid)) if tid else _dir()).mkdir(parents=True, exist_ok=True)
    log, ex = str(d / f'run-{rid}.log'), str(_dir() / f'{rid}.exit')
    open(log, 'wb').close()
    from . import spawn
    p = _start(argv, cwd, log, ex, env)
    m = {'run': rid, 'tid': tid, 'pid': p.pid, 'stamp': spawn._stamp(p.pid), 'log': log, 'command': command or ' '.join(map(str, argv))[:300],
         'cwd': cwd, 'since': datetime.now().isoformat(timespec='seconds'), 'url': '', 'stopped': False}
    with _LOCK: RUNS[rid] = p
    _save(m)
    end = time.monotonic() + GRACE
    while True:
        said = _read(log)
        if p.poll() is not None:
            rc = _code(m); said = _read(log)
            _drop(m)
            return (p.returncode if rc is None else rc), said, None
        if (url := listening(said)):
            _save({**m, 'url': url})
            logger.info(f'serve: {command[:80] or argv[0]} listens at {url} for task {tid} (run {rid})')
            return 0, said, {'run': rid, 'url': url}
        if time.monotonic() > end:
            logger.info(f'serve: {command[:80] or argv[0]} runs on for task {tid} (run {rid}, pid {p.pid}, log {log})')
            return None, said, {'run': rid, 'url': '', 'running': True, 'log': log, 'since': m['since']}
        time.sleep(POLL)


def state(rid: str) -> dict:
    "What a kept run is now: running, since when, its link, the tail of what it printed, and its exit code once it ended."
    m = _meta(rid)
    if not m: return {'run': str(rid), 'running': False, 'url': '', 'tail': '', 'gone': True}
    rc = _code(m)
    running, tail = rc is None and _alive(m), _read(m.get('log') or '')
    if running and not m.get('url') and (url := listening(tail)): _save(m := {**m, 'url': url})
    return {'run': m['run'], 'running': running, 'url': m.get('url') if running else '', 'tail': tail[-TAIL:], 'exit': rc,
            'stopped': bool(m.get('stopped')), 'tid': m.get('tid'), 'since': m.get('since'), 'log': m.get('log')}


def stop(rid: str) -> bool:
    "Ends a kept run and all it started. False where there was none still running."
    from . import spawn
    if not (m := _meta(rid)) or not state(rid)['running']: return False
    _save({**m, 'stopped': True})
    spawn.end(RUNS.get(m['run']) or int(m['pid']))
    if (p := RUNS.get(m['run'])) is not None:
        try: p.wait(timeout=10)
        except subprocess.TimeoutExpired: p.kill()
    return True


def stop_task(tid) -> int:
    "Ends every run its task kept - the task closed. How many were running."
    return sum(stop(m['run']) for m in _all() if str(m.get('tid')) == str(tid))


def of_task(tid) -> list:
    "The runs a task keeps that still run."
    return [s for m in _all() if str(m.get('tid')) == str(tid) and (s := state(m['run']))['running']]


# ── following a kept run to its end: once, after a restart too ───────────────────────────────────────────────────────────────────────────
def watch(store, rid: str, job: dict = None):
    "Follow kept run `rid` until it ends, then hand its end to shellgate.ran_out once. `job`: what the press ran, kept on its record."
    if job is not None and (m := _meta(rid)): _save({**m, 'job': job})
    with _LOCK:
        if rid in _WATCHED: return
        _WATCHED.add(rid)
    threading.Thread(target=_follow, args=(store, rid, _GEN[0]), daemon=True, name=f'run-{rid}').start()


def then(rid: str, nxt: dict) -> bool:
    "What runs after kept run `rid` once it ends (shellgate.approve_steps), kept on its record - False where its end was already handed on."
    with _LOCK:
        if not (m := _meta(rid)) or m.get('done'): return False
        _save({**m, 'next': nxt}); return True


def _follow(store, rid: str, gen: int):
    try:
        while (st := state(rid))['running']:
            if gen != _GEN[0]: return
            # ...a server slower to come up than GRACE: its agent hears where it listens once it does, as one up at the press would
            if st['url'] and (m := _meta(rid)).get('job') and not m.get('heard'):
                _save({**m, 'heard': st['url']})
                from . import shellgate
                shellgate.listens(store, m, st['url'])
            time.sleep(EVERY)
        if gen == _GEN[0]: ended(store, rid)
    except Exception as e: logger.warning(f'serve: run {rid} - its end was not handed on - {e}')
    finally:
        with _LOCK: _WATCHED.discard(rid)


def ended(store, rid: str) -> bool:
    "Run `rid` is over: its card settled and its agent told, once - the record keeps that it was (`done`). False where it was already."
    with _LOCK:
        m = _meta(rid)
        if not m or m.get('done') or state(rid)['running']: return False
        _save({**m, 'done': True})
    RUNS.pop(rid, None)
    if m.get('job'):
        from . import shellgate
        shellgate.ran_out(store, m, state(rid))
    return True


def reset() -> int:
    """Every kept run of this home ended and its watching dropped, nothing handed on - the store its watchers report to is going (a test's end).
    How many were running."""
    _GEN[0] += 1
    left = [m for m in _all() if not m.get('done')]
    n = sum(stop(m['run']) for m in left)
    for m in left: _save({**m, 'done': True})
    with _LOCK: RUNS.clear(); _WATCHED.clear()
    return n


def resume(store) -> int:
    "On start: every kept run its press handed on and not yet ended is followed again - running still, or ended while the app was down."
    n = 0
    for m in _all():
        if m.get('job') and not m.get('done'): watch(store, m['run']); n += 1
    return n


if __name__ == '__main__': exec(WRAP)
