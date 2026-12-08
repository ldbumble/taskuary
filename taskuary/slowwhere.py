"""WHERE A SLOW REQUEST'S TIME WENT, IN THE LIVE APP (the owner, 2026-12-08: his rail took 5 s a read for a day, and an hour went to guessing
why from a copy of his home, where it took 0.2 s). While a request runs past AFTER, the thread running its endpoint is sampled every EVERY;
its slow line then names the places in Taskuary's code it sat in, most first. Nothing is sampled while no request is slow."""
import collections, os, sys, threading, time

EVERY, AFTER = 0.1, 1.0
_RUN, _LOCK, _THREAD = {}, threading.Lock(), []
_OURS = os.sep + 'taskuary' + os.sep


def begin(scope) -> int:
    "A request starts: watched from here. -> its key for end()."
    k = id(scope)
    _RUN[k] = {'scope': scope, 'start': time.monotonic(), 'hits': collections.Counter(), 'n': 0}
    with _LOCK:
        if not _THREAD: _THREAD.append(threading.Thread(target=_loop, daemon=True, name='slow-where')); _THREAD[0].start()
    return k


def end(k, top: int = 3) -> str:
    "The request ended: '' if it was never sampled, else 'it sat in A (60%), B (25%)'."
    r = _RUN.pop(k, None)
    if not r or not r['n']: return ''
    return 'it sat in ' + ', '.join(f'{w} ({round(100 * c / r["n"])}%)' for w, c in r['hits'].most_common(top))


def where(frame, depth: int = 3) -> str:
    "The innermost `depth` frames of Taskuary's own code on a stack, innermost first: 'funnel.py:1413 pile < server.py:7330 _pile_payload'."
    out = []
    while frame is not None and len(out) < depth:
        f = frame.f_code.co_filename
        if _OURS in f and not f.endswith('slowwhere.py'): out.append(f'{os.path.basename(f)}:{frame.f_lineno} {frame.f_code.co_name}')
        frame = frame.f_back
    return ' < '.join(out) or 'outside Taskuary'


def _runs(frame, code) -> bool:
    while frame is not None:
        if frame.f_code is code: return True
        frame = frame.f_back
    return False


def sample():
    "One look at every request past AFTER: the thread running its endpoint, and where it is."
    now = time.monotonic()
    old = [r for r in list(_RUN.values()) if now - r['start'] >= AFTER]
    if not old: return
    frames = sys._current_frames()
    for r in old:
        code = getattr(r['scope'].get('endpoint'), '__code__', None)
        f = next((f for f in frames.values() if code is not None and _runs(f, code)), None)
        if f is not None: r['hits'][where(f)] += 1; r['n'] += 1


def _loop():
    # ...ONLY WHILE A REQUEST RUNS, and on its own clock (CI, 2026-12-08: a test stood a list in for time.sleep, and this loop, left running
    # forever by an earlier test, spun on it until the test timed out): it ends when no request is watched, and begin() starts it again
    tick = threading.Event()
    while True:
        tick.wait(EVERY)
        try: sample()
        except Exception: pass
        with _LOCK:
            if not _RUN: _THREAD.clear(); return
