"""shutil.which, remembered - a request never looks at the disk to learn where a CLI is.

Every setup, first-run, agents and CLI request asked PATH where each AI CLI is: ~42 lookups across 49-85 directories
times 11 PATHEXT extensions, ~13,300 stats a request (perf report 2.7, 2026-10-19). Kept answers then checked every PATH
folder's listing once a second instead, and that was still the disk on the request: ~80 folders re-listed every second, a
task's open and the rail sampled there (the owner, 2026-12-08: "why the heck is it asking about tools every single second?
why can't it do that in background once in a while?").

So an answer is scanned once and kept. Once it is MAX_AGE old the next look still gets it at once, and it is scanned again
on a thread of its own behind that look. Taskuary's own installs, updates, connection changes and Test call `forget()`:
the next look scans at once, so what the owner just did through Taskuary is seen at once; a CLI he installs outside it is
seen within MAX_AGE. A found file is looked at again before it is answered - that file alone, and once for
every look inside CHECK: one page load asked where the same six CLIs are 83 times, three stats each, and every one of those gave
the request's turn away to whatever else was running (the real-data replay, 2026-12-09: 40% of a 7.8 s agents read). So one removed
is said gone within CHECK, never answered as there after it. The key carries the PATH string, PATHEXT and cwd, so a changed PATH
is a new question. While shutil.which is patched (a test's double) every call goes to the patch: a stand-in is never answered from memory.

What is worked out FROM a found CLI - whether a profile's command starts here, and through which shim - is kept the same way
(`kept`): the real-data replay's every page read sat in stat-ing each connected CLI and reading its .cmd shim again, per
profile, per request (2026-12-09: the agents read 3-8 s, a task's open and the rail behind the same looks)."""
import os, shutil, threading, time

_F = os.F_OK | os.X_OK
_ORIG = _scan = shutil.which      # _ORIG: is shutil.which still the real one?  _scan: what a miss runs (tests count it)
_hits, _due, _miss, _gen, _runner = {}, {}, threading.Lock(), [0], [False]   # _due: k -> (make, gen) for the one _drain
MAX_AGE = 45.0     # an answer older than this is scanned again behind the look that found it aged
CHECK = 2.0        # a found file is looked at once for every look this close together: a page load's looks, not one each


def forget() -> None:
    """Drop every remembered answer: Taskuary just installed, updated or reconnected a CLI, or the owner pressed Test."""
    with _miss: _hits.clear(); _gen[0] += 1


def _ok(fn, mode) -> bool: return os.path.exists(fn) and os.access(fn, mode) and not os.path.isdir(fn)


def _kept(k, mode):
    """The remembered answer for `k` that still stands, or None: a found file is checked once it was last seen CHECK ago."""
    if (hit := _hits.get(k)) is None or hit[1] is None: return hit
    if (now := time.monotonic()) - hit[2] < CHECK: return hit
    if not _ok(hit[1], mode): return None
    if _hits.get(k) is hit: _hits[k] = (*hit[:2], now)      # ...a scan that landed meanwhile keeps its own answer
    return hit


def which(cmd, mode=_F, path=None):
    """shutil.which(cmd, mode, path) - from memory once scanned; a miss scans once, however many ask."""
    kw = {**({'mode': mode} if mode != _F else {}), **({'path': path} if path is not None else {})}
    if shutil.which is not _ORIG: return shutil.which(cmd, **kw)                 # patched: the double decides
    if not isinstance(cmd, str) or os.path.dirname(cmd): return _scan(cmd, **kw)  # a path with a directory is one stat already
    p = path if path is not None else os.environ.get('PATH')
    if p is None: return _scan(cmd, **kw)                                         # confstr/defpath: rare, not worth a key
    k = (cmd, mode, p, os.environ.get('PATHEXT') or '', os.getcwd())
    if (hit := _kept(k, mode)) is not None:
        if time.monotonic() - hit[0] >= MAX_AGE: _again(k, lambda: _scan(cmd, **kw))
        return hit[1]
    with _miss:                          # single flight: the 4-6 requests of one page load scan once, not 4-6 times
        if (hit := _kept(k, mode)) is not None: return hit[1]
        r = _scan(cmd, **kw); _hits[k] = (now := time.monotonic(), r, now)
    return r


_WHICH = which      # is this module's which still the real one? (kept)


def kept(f, *a):
    """f(*a) - its answer or its OSError - from memory once made, like a which answer: forgotten with them, and made again behind
    the look that finds it aged. For a READ (is it installed?); what starts a CLI asks f itself, and sees the disk as it is."""
    if shutil.which is not _ORIG or which is not _WHICH: return f(*a)            # patched: the double decides
    k = (f, a, os.environ.get('PATH'), os.environ.get('PATHEXT') or '', os.getcwd())
    if (hit := _hits.get(k)) is None:
        gen, t = _gen[0], time.monotonic(); hit = (t, _made(f, a), t)
        with _miss:
            if _gen[0] == gen: _hits[k] = hit
    elif time.monotonic() - hit[0] >= MAX_AGE: _again(k, lambda: _made(f, a))
    if isinstance(hit[1], OSError): raise hit[1]
    return hit[1]


def _made(f, a):
    try: return f(*a)
    except OSError as e: return e


def _again(k, make) -> None:
    """Make `k`'s answer again behind the look, once however many ask - it serves the next look (a forget meanwhile wins). ONE THREAD MAKES
    EVERY AGED ANSWER, in turn: every kept answer ages together, and a thread started for each made the page read that found them aged wait
    on each start in turn - the real-data replay, 2026-12-09: 58% of a 7.6 s task read sat in starting them while the agent worked."""
    with _miss:
        if k in _due: return
        _due[k] = (make, _gen[0])
        if _runner[0]: return
        _runner[0] = True
    threading.Thread(target=_drain, name='which-again', daemon=True).start()


def _drain() -> None:
    while True:
        with _miss:
            if not _due: _runner[0] = False; return
            k, (make, gen) = next(iter(_due.items()))
        try:
            t, r = time.monotonic(), make()
            with _miss:
                if _gen[0] == gen: _hits[k] = (t, r, t)
        except Exception: pass
        finally:
            with _miss: _due.pop(k, None)
