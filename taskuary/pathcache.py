"""shutil.which, remembered - a request never looks at the disk to learn where a CLI is.

Every setup, first-run, agents and CLI request asked PATH where each AI CLI is: ~42 lookups across 49-85 directories
times 11 PATHEXT extensions, ~13,300 stats a request (perf report 2.7, 2026-10-19). Kept answers then checked every PATH
folder's listing once a second instead, and that was still the disk on the request: ~80 folders re-listed every second, a
task's open and the rail sampled there (the owner, 2026-12-08: "why the heck is it asking about tools every single second?
why can't it do that in background once in a while?").

So an answer is scanned once and kept. Once it is MAX_AGE old the next look still gets it at once, and it is scanned again
on a thread of its own behind that look. Taskuary's own installs, updates, connection changes and Test call `forget()`:
the next look scans at once, so what the owner just did through Taskuary is seen at once; a CLI he installs outside it is
seen within MAX_AGE. The key carries the PATH string, PATHEXT and cwd, so a changed PATH is a new question. While
shutil.which is patched (a test's double) every call goes to the patch: a stand-in is never answered from memory."""
import os, shutil, threading, time

_F = os.F_OK | os.X_OK
_ORIG = _scan = shutil.which      # _ORIG: is shutil.which still the real one?  _scan: what a miss runs (tests count it)
_hits, _due, _miss, _gen = {}, set(), threading.Lock(), [0]
MAX_AGE = 45.0     # an answer older than this is scanned again behind the look that found it aged


def forget() -> None:
    """Drop every remembered answer: Taskuary just installed, updated or reconnected a CLI, or the owner pressed Test."""
    with _miss: _hits.clear(); _gen[0] += 1


def _ok(fn, mode) -> bool: return os.path.exists(fn) and os.access(fn, mode) and not os.path.isdir(fn)


def which(cmd, mode=_F, path=None):
    """shutil.which(cmd, mode, path) - from memory once scanned; a miss scans once, however many ask."""
    kw = {**({'mode': mode} if mode != _F else {}), **({'path': path} if path is not None else {})}
    if shutil.which is not _ORIG: return shutil.which(cmd, **kw)                 # patched: the double decides
    if not isinstance(cmd, str) or os.path.dirname(cmd): return _scan(cmd, **kw)  # a path with a directory is one stat already
    p = path if path is not None else os.environ.get('PATH')
    if p is None: return _scan(cmd, **kw)                                         # confstr/defpath: rare, not worth a key
    k = (cmd, mode, p, os.environ.get('PATHEXT') or '', os.getcwd())
    # ...a found file is checked on reuse - one stat of that file, never its folders: a CLI removed is never answered as there
    if (hit := _hits.get(k)) is not None and (hit[1] is None or _ok(hit[1], mode)):
        if time.monotonic() - hit[0] >= MAX_AGE: _again(k, cmd, kw)
        return hit[1]
    with _miss:                          # single flight: the 4-6 requests of one page load scan once, not 4-6 times
        if (hit := _hits.get(k)) is not None and (hit[1] is None or _ok(hit[1], mode)): return hit[1]
        r = _scan(cmd, **kw); _hits[k] = (time.monotonic(), r)
    return r


def _again(k, cmd, kw) -> None:
    """Scan `cmd` again on a thread of its own, once however many ask - its new answer serves the next look (a forget meanwhile wins)."""
    with _miss:
        if k in _due: return
        _due.add(k); gen = _gen[0]
    def run():
        try:
            t, r = time.monotonic(), _scan(cmd, **kw)
            with _miss:
                if _gen[0] == gen: _hits[k] = (t, r)
        finally: _due.discard(k)
    threading.Thread(target=run, name='which-again', daemon=True).start()
