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
_LOCK = threading.RLock()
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


def _read(path: str, last: int = 0) -> str:
    "What it printed - its `last` bytes only where given: a long job's log grows for hours, and its card reads its tail every beat."
    from .shellgate import text
    try:
        with open(path, 'rb') as f:
            if last and f.seek(0, os.SEEK_END) > last: f.seek(-last, os.SEEK_END)
            else: f.seek(0)
            return text(f.read())
    except OSError: return ''


def owned_listener(url, pid):
    """A printed address is ready only when this process tree owns the socket."""
    from . import spawn
    u = urlsplit(url)
    try:
        port = u.port or (443 if u.scheme == 'https' else 80)
        with socket.create_connection(('127.0.0.1', port), timeout=.5) as sock:
            owners = spawn.holders(port, sock.getsockname()[1]) or []
            if not owners: return False
            parents = spawn._parents()
            for owner in owners:
                seen = set()
                while owner and owner not in seen:
                    if owner == pid: return True
                    seen.add(owner)
                    owner = parents.get(owner)
    except (OSError, ValueError): pass
    return False


def listening(said: str, pid=None) -> str:
    "The first local address in what it printed that takes a connection - '' while none does."
    for m in dict.fromkeys(LOCAL_URL.findall(said or '')):
        try: u = link(m)
        except ValueError: continue
        if (owned_listener(u, pid) if pid else answers(u)): return u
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
    with _LOCK:
        t.write_text(json.dumps(m), encoding='utf-8')
        # ...Windows refuses a replace while a reader has the record open (its card's read, its watcher's beat): a moment later it goes
        for i in range(40):
            try: return os.replace(t, f)
            except PermissionError:
                if i == 39: raise
                time.sleep(0.05)
def _safe(rid) -> str: return re.sub(r'[^\w-]', '', str(rid))
_ALL: dict = {}
def _all() -> list:
    """Every run's record - read again only once the folder changed (a record written, a run dropped): every task's status asks it, so the
    folder is looked at once a page read (readonce), never once a task - the rail's states made it and asked its time 1,500 times."""
    from .readonce import kept
    return [dict(m) for m in kept(('serve.all',), _records)]
def _records() -> list:
    d = _dir()
    try: at = (str(d), d.stat().st_mtime_ns)
    except OSError: at = None
    if at is None or _ALL.get('at') != at:
        _ALL.update(at=at, all=[m for f in sorted(d.glob('*.json')) if (m := _meta(f.stem))])
    return _ALL['all']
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
    from . import commandrun
    attempt = commandrun.CURRENT.get()
    rid = (attempt or {}).get('run') or f'{int(tid or 0)}-{uuid.uuid4().hex[:10]}'
    (d := outputs.folder(int(tid)) if tid else _dir()).mkdir(parents=True, exist_ok=True)
    log, ex = str(d / f'run-{rid}.log'), str(_dir() / f'{rid}.exit')
    open(log, 'wb').close()
    from . import spawn
    import contextlib
    owner = commandrun.LAUNCH.get()
    store = owner[0] if owner else (attempt or {}).get('store')
    with store.lock if store else contextlib.nullcontext():
        if attempt and attempt['cancelled'](): raise RuntimeError('Not run - stopped')
        if store:
            from . import systemaccess
            systemaccess.recheck(store, tid, owner[1] if owner else attempt.get('approved') or {})
            if attempt:
                store._exec('UPDATE review SET AttemptId=?, ProcessKey=? WHERE ReviewId=?', (attempt['attempt'], rid, attempt['review']))
        p = _start(argv, cwd, log, ex, env)
    m = {'run': rid, 'tid': tid, 'pid': p.pid, 'stamp': spawn._stamp(p.pid), 'log': log, 'command': command or ' '.join(map(str, argv))[:300],
         'cwd': cwd, 'since': datetime.now().isoformat(timespec='seconds'), 'url': '', 'stopped': False}
    if attempt: m.update(review=attempt['review'], attempt=attempt['attempt'], managed=True)
    with _LOCK: RUNS[rid] = p
    _save(m)
    if attempt:
        return None, '', {'run': rid, 'running': True, 'log': log, 'since': m['since']}
    end = time.monotonic() + GRACE
    while True:
        said = _read(log)
        if p.poll() is not None:
            rc = _code(m); said = _read(log)
            with _LOCK:
                if _meta(rid).get('stopped'): break
                _drop(m)
            return (p.returncode if rc is None else rc), said, None
        if (url := listening(said, p.pid)):
            with _LOCK:
                fresh = _meta(rid)
                # Stop can finish during the probe. Let the watcher settle the press as stopped.
                if fresh.get('stopped'): break
                _save({**(fresh or m), 'url': url})
            logger.info(f'serve: {command[:80] or argv[0]} listens at {url} for task {tid} (run {rid})')
            return 0, said, {'run': rid, 'url': url}
        if time.monotonic() > end:
            logger.info(f'serve: {command[:80] or argv[0]} runs on for task {tid} (run {rid}, pid {p.pid}, log {log})')
            break
        time.sleep(POLL)
    return None, said, {'run': rid, 'url': '', 'running': True, 'log': log, 'since': m['since']}


def finite(m: dict) -> bool:
    "Is run `m` one command of a list, settled by the list's own run (commandrun) - never a server kept up, which is one by what it does: its own process listens (listening)?"
    return bool(m.get('managed')) and not m.get('url')


def state(rid: str) -> dict:
    """What a kept run is now: running, since when, its link, the tail of what it printed, its exit code once it ended - and, said once for
    the card, the pill and its agent alike, its `phase` (running | finished | failed | stopped | gone), `secs` it ran or has run, `ended` when."""
    m = _meta(rid)
    if not m: return {'run': str(rid), 'running': False, 'url': '', 'tail': '', 'gone': True, 'phase': 'gone', 'secs': None, 'ended': None}
    rc = _code(m)
    running, tail = rc is None and _alive(m), _read(m.get('log') or '', 4 * TAIL)
    if running and not m.get('url') and (url := listening(tail, m.get('pid'))):
        # The approval may have attached the next steps while the probe was running.
        with _LOCK:
            if fresh := _meta(rid):
                m = fresh
                if not m.get('url'): _save(m := {**m, 'url': url})
    end = None if running else _ended_at(m)
    try: secs = max(0, int(((end or datetime.now()) - datetime.fromisoformat(m['since'])).total_seconds()))
    except (KeyError, TypeError, ValueError): secs = None
    phase = 'running' if running else 'stopped' if m.get('stopped') else 'gone' if rc is None and not end else 'finished' if rc == 0 else 'failed'
    quiet = None
    if running and m.get('log'):
        try: quiet = max(0, int(datetime.now().timestamp() - os.path.getmtime(m['log'])))
        except OSError: pass
    return {'run': m['run'], 'running': running, 'quiet_secs': quiet, 'url': m.get('url') if running else '', 'tail': tail[-TAIL:], 'exit': rc,
            'stopped': bool(m.get('stopped')), 'tid': m.get('tid'), 'since': m.get('since'), 'log': m.get('log'), 'command': m.get('command') or '',
            'cwd': m.get('cwd') or '', 'phase': phase, 'secs': secs, 'ended': end and end.isoformat(timespec='seconds'), 'progress': progress(tail)}
def _ended_at(m: dict):
    "When it ended: its exit file's time - None where it wrote none (ended from outside)."
    try: return datetime.fromtimestamp((_dir() / f"{m['run']}.exit").stat().st_mtime)
    except (OSError, KeyError): return None


# ── HOW FAR IT IS, AS ITS OUTPUT COUNTS IT: a counter ("batch 3/5", "3 of 5") or a percent ("42%") in its last lines - a pattern of the
# output's structure, never what its words mean. The newest one wins; a "3/5" whose first number is past its second is no counter (a date)
# Neither pair in a three-part date like 12/12/2026 is a counter.
_COUNT = re.compile(r'(?:([A-Za-z][\w-]{0,30})\s+)?(?<!\d/)\b(\d{1,7})\s*(?:/|\bof\b)\s*(\d{1,7})\b(?!/\d)', re.I)
_PCT = re.compile(r'(?<![\d.])(\d{1,3}(?:\.\d+)?)\s?%')
def progress(tail: str) -> dict | None:
    "{'done', 'of', 'pct', 'text'} read off the newest counter or percent in `tail`'s last lines - None where it shows none."
    def percent(value):
        # The card treats 100 as an explicit report of completion.
        return 100 if value == 100 else min(99, round(value))

    for ln in reversed(str(tail or '').splitlines()[-40:]):
        got = [(x.start(), {'done': int(x[2]), 'of': int(x[3]), 'pct': percent(100 * int(x[2]) / int(x[3])), 'text': ' '.join(filter(None, (x[1], f'{x[2]}/{x[3]}')))})
               for x in _COUNT.finditer(ln) if 0 < int(x[3]) and int(x[2]) <= int(x[3])]
        got += [(x.start(), {'done': None, 'of': None, 'pct': percent(float(x[1])), 'text': f'{x[1]}%'}) for x in _PCT.finditer(ln) if float(x[1]) <= 100]
        if got: return max(got, key=lambda g: g[0])[1]
    return None


def took(secs) -> str:
    "A run's length as the card says it: '40 s', '12 min', '2 h 5 min'."
    if secs is None: return ''
    s = int(secs)
    return f'{s} s' if s < 60 else f'{s // 60} min' if s < 3600 else f"{s // 3600} h{f' {s % 3600 // 60} min' if s % 3600 >= 60 else ''}"
PHASES = {'running': 'Running', 'finished': 'Finished', 'failed': 'Failed', 'stopped': 'Stopped', 'gone': 'Not running now'}
def said(st: dict) -> str:
    "A run in one line - 'Running · batch 3/5 · 12 min', 'Finished · exit 0 · 47 min', 'Failed · exit 1 · 3 min': its card's, its task's pill and its agent's."
    ph = st.get('phase') or 'gone'
    return ' · '.join(x for x in (PHASES[ph], (st.get('progress') or {}).get('text', '') if ph == 'running' else '',
                                   f"exit {st['exit']}" if ph in ('finished', 'failed') and st.get('exit') is not None else '',
                                   took(st.get('secs')) if ph != 'gone' else '') if x)


def moment(tid) -> str:
    "Where the runs task `tid` raised stand now - what no table holds and its status reads (taskstate._moment)."
    return '|'.join(f"{m['run']}:{state(m['run'])['phase']}" for m in _all() if not m.get('url') and tid is not None and str(m.get('tid')) == str(tid) and not m.get('done'))


def running(tid) -> dict | None:
    """The command his press started for task `tid` that runs now, as state() says it - None where none does. A server kept for it (one that
    listens) is no job at work: the task is not "running a command" while its page is up."""
    for m in _all():
        if str(m.get('tid')) == str(tid) and not m.get('done') and not m.get('url') and (st := state(m['run']))['running'] and not st['url']: return st
    return None


def stop(rid: str) -> bool:
    "Ends a kept run and all it started. False where there was none still running."
    from . import spawn
    if not state(rid)['running']: return False
    # The probe can discover a link while an approval attaches the remaining steps.
    with _LOCK:
        if not (m := _meta(rid)) or m.get('done'): return False
        _save({**m, 'stopped': True})
    spawn.end(RUNS.get(m['run']) or int(m['pid']))
    if (p := RUNS.get(m['run'])) is not None:
        try: p.wait(timeout=10)
        except subprocess.TimeoutExpired: p.kill()
    return True


def stop_task(tid, *, still_closed=None) -> int:
    "Ends every run its task kept - the task closed. How many were running."
    ended, first_error = 0, None
    for m in _all():
        if str(m.get('tid')) != str(tid): continue
        # The previous stop can block long enough for the owner to reopen the task.
        if still_closed is not None and not still_closed(): break
        try:
            if stop(m['run']):
                # A termination request can return before the process exits. Keep the owed stop for the clock.
                if _alive(m): raise OSError('The command is still running after Stop')
                ended += 1
        except Exception as exc:
            # Let the other runs stop, then keep this task on the existing retry path.
            if first_error is None: first_error = exc
    if first_error is not None: raise first_error
    return ended


def of_task(tid) -> list:
    "The runs a task keeps that still run."
    return [s for m in _all() if str(m.get('tid')) == str(tid) and (s := state(m['run']))['running']]


# ── following a kept run to its end: once, after a restart too ───────────────────────────────────────────────────────────────────────────
def watch(store, rid: str, job: dict = None):
    "Follow kept run `rid` until it ends, then hand its end to shellgate.ran_out once. `job`: what the press ran, kept on its record."
    with _LOCK:
        if job is not None and (m := _meta(rid)): _save({**m, 'job': job})
        if rid in _WATCHED: return
        _WATCHED.add(rid)
    try:
        threading.Thread(target=_follow, args=(store, rid, _GEN[0]), daemon=True, name=f'run-{rid}').start()
    except Exception:
        # No worker reached _follow's finally. Leave the saved run available for recovery.
        with _LOCK: _WATCHED.discard(rid)
        raise


def runs_on(rid) -> bool:
    """Is kept run `rid` at work, its end not yet told - a call held at the card his press started it from waits for that end (agenttools.wait_for).
    A server is no job at work once it listens: its link is the answer."""
    return bool(rid) and bool(m := _meta(rid)) and not m.get('told') and not m.get('url')


OUT = 20000                   # ...what it printed, as its call hears it at its end: whole up to this many characters, then its last ones
def printed(m: dict) -> tuple:
    "(what run `m` printed - its last OUT characters -, how many characters before them were left out)."
    try: size = os.path.getsize(m.get('log') or '')
    except (OSError, TypeError): size = 0
    said = _read(m.get('log') or '', OUT)
    return said, max(0, size - len(said.encode('utf-8', 'replace')))


def then(rid: str, nxt: dict) -> bool:
    "What runs after kept run `rid` once it ends (shellgate.approve_steps), kept on its record - False where its end was already handed on."
    with _LOCK:
        if not (m := _meta(rid)) or m.get('done'): return False
        _save({**m, 'next': nxt}); return True


def _follow(store, rid: str, gen: int):
    try:
        # A fast exit can win the race with the approval receipt. Do not
        # deliver the result until that press has recorded its decision.
        review = ((_meta(rid).get('job') or {}).get('p') or {}).get('review')
        if review and store:
            from . import verdicts
            while verdicts.pressing(review) and (store.get_review(review) or {}).get('Status') == 'pending':
                if gen != _GEN[0]: return
                time.sleep(.05)
        while (st := state(rid))['running']:
            if gen != _GEN[0]: return
            # ...a server slower to come up than GRACE: its agent hears where it listens once it does, as one up at the press would
            if st['url']:
                with _LOCK:
                    m = _meta(rid)
                    announce = m.get('job') and not m.get('heard')
                    if announce: _save({**m, 'heard': st['url']})
                if announce:
                    from . import shellgate
                    # The announcement may already have reached the agent. Keep following the exit without sending it twice.
                    try: shellgate.listens(store, m, st['url'])
                    except Exception as exc: logger.warning(f'serve: run {rid} - link announcement failed - {exc}')
            time.sleep(EVERY)
        if gen == _GEN[0]: ended(store, rid)
    except Exception as e: logger.warning(f'serve: run {rid} - its end was not handed on - {e}')
    finally:
        with _LOCK: _WATCHED.discard(rid)


def ended(store, rid: str) -> bool:
    "Run `rid` is over: its card settled and its agent told, once - the record keeps that it was (`done`), then that it was told (`told`). False where it was already."
    with _LOCK:
        m = _meta(rid)
        if not m or m.get('done') or finite(m) or state(rid)['running']: return False
        _save({**m, 'done': True})
    RUNS.pop(rid, None)
    try:
        if m.get('job'):
            from . import shellgate
            shellgate.ran_out(store, m, state(rid))
    except Exception:
        _save({**_meta(rid), 'done': False})
        raise
    _save({**_meta(rid), 'told': True})
    # ...its cards are drawn again with how it ended, and its task's status moves off "running a command"
    if m.get('tid') and store is not None:
        from . import chatlog
        try: chatlog.advance_soon(store, int(m['tid'])); store._poke('task-changed', task_id=int(m['tid']))
        except Exception as e: logger.debug(f'serve: run {rid} - its card was not settled at its end - {e}')
    return True


def reset() -> int:
    """Every kept run of this home ended, its watching dropped and its record gone, nothing handed on - the store its watchers report to is going
    (a test's end). How many were running."""
    _GEN[0] += 1
    left = [m for m in _all() if not m.get('done')]
    n = sum(stop(m['run']) for m in left)
    # ...and every record goes with that store: a run's task id names a task of THAT store, and the next one's tasks take the same ids
    for m in _all():
        for f in (_dir() / f"{m['run']}.exit", _dir() / f"{m['run']}.json"):
            try: os.remove(f)
            except OSError: pass
    with _LOCK: RUNS.clear(); _WATCHED.clear()
    return n


def resume(store) -> int:
    """On start: every kept run its press handed on and not yet ended is followed again - running still, or ended while the app was down.
    One whose task is closed is ended instead, as its close would have (stop_task): a quit between Done and the stop behind it left a closed
    task's server up, followed again (review 2, 2026-12-10)."""
    n = 0
    first_error = None
    for m in _all():
        try:
            if finite(m) or m.get('told'): continue
            if m.get('done'): _save({**m, 'done': False})
            if m.get('tid') and (store.get_task(int(m['tid'])) or {}).get('Status') in ('done', 'dropped') and not m.get('stopped'):
                if not stop(m['run']): continue
            # Stop still owes its receipt and retirement of later steps, even when issued here.
            if m.get('job'): watch(store, m['run']); n += 1
        except Exception as exc:
            # Keep the startup warning, but give every other saved run its turn first.
            if first_error is None: first_error = exc
    if first_error is not None: raise first_error
    return n


if __name__ == '__main__': exec(WRAP)
