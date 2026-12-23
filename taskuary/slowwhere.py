"""WHERE A SLOW REQUEST'S TIME WENT, IN THE LIVE APP (the owner, 2026-12-08: his rail took 5 s a read for a day, and an hour went to guessing
why from a copy of his home, where it took 0.2 s). While a request runs past AFTER, the thread running its endpoint is sampled every EVERY;
its slow line then names the places in Taskuary's code it sat in, most first. Nothing is sampled while no request is slow.
...ON THE EVENT LOOP, NEVER A THREAD OF ITS OWN (CI, 2026-12-08: a sampler thread of its own, left running by one test, was counted by the
tests that count threads and spun on the one that stood a list in for time.sleep): each request's look is a timer on the loop its middleware
runs on, gone when the request ends."""
import asyncio, collections, contextlib, contextvars, inspect, os, sys, threading, time

EVERY, AFTER = 0.1, 1.0
_RUN = {}
_OURS = os.sep + 'taskuary' + os.sep


def begin(scope) -> int:
    "A request starts: watched from here, by a timer on the running loop (none outside one: nothing is sampled). -> its key for end()."
    k = id(scope)
    _RUN[k] = {'scope': scope, 'start': time.monotonic(), 'hits': collections.Counter(), 'n': 0}
    try: asyncio.get_running_loop().call_later(AFTER, _tick, k)
    except RuntimeError: pass
    return k


def end(k, top: int = 3) -> str:
    "The request ended: '' if nothing was learnt, else 'ran X; waited 6.0s for a thread; it sat in A (60%), B (25%)'."
    r = _RUN.pop(k, None) or {}
    said = [f'ran {r["what"]}' if r.get('what') else '', f'waited {r["queued"]:.1f}s for a thread' if r.get('queued', 0) >= QUEUED else '',
            'it sat in ' + ', '.join(f'{w} ({round(100 * c / r["n"])}%)' for w, c in r['hits'].most_common(top)) if r.get('n') else '']
    return '; '.join(x for x in said if x)
QUEUED = 0.5                 # seconds a request's work may wait for a thread before its slow line says so


@contextlib.contextmanager
def here(scope, what: str = ''):
    """The work of the request on `scope` runs on THIS thread while the block does: sampled here, and its slow line says what it ran and how
    long it waited for a thread (an async route handing its work to a pool - /api/mcp - has no endpoint frame on any thread to find)."""
    r = _RUN.get(id(scope))
    if r is not None: r.update(thread=threading.get_ident(), queued=time.monotonic() - r['start'], what=what)
    try: yield
    finally:
        if r is not None: r['thread'] = None       # ...the thread goes back to its pool: what it runs next is not this request's


# WHAT A MOVE'S TIME WENT ON, UNDER FIVE SECONDS TOO (docs/plans/task-navigation-latency.md, step 0): the sampler speaks only of a slow request, and
# most Backs took one to four seconds. Each named part of a walk move or a task's open adds its wall time, its thread's own work and how often it
# ran to the request's meter - it rides into the worker thread with the context, as the lock's does. A part inside another is in both
_PARTS = contextvars.ContextVar('taskuary_request_parts', default=None)

@contextlib.contextmanager
def parts():
    m = {}; tok = _PARTS.set(m)
    try: yield m
    finally: _PARTS.reset(tok)

@contextlib.contextmanager
def part(name: str):
    if (m := _PARTS.get()) is None: yield; return
    t, c = time.perf_counter(), time.thread_time()
    try: yield
    finally:
        e = m.setdefault(name, [0, 0., 0.])
        e[0] += 1; e[1] += time.perf_counter() - t; e[2] += time.thread_time() - c

def note(name: str, what):
    "A fact of this request beside its times: `kept` or `fresh`, which press. Ids and words of ours only - never a file's name or his words."
    if (m := _PARTS.get()) is not None: m[name] = what

def told(m: dict) -> str:
    "'press=p1, open=fresh, move 12ms (cpu 10), reads 340ms x120 (cpu 90)': the request's facts, then its parts, longest first."
    ts = sorted((k for k, v in m.items() if isinstance(v, list)), key=lambda k: -m[k][1])
    return ', '.join([f'{k}={v}' for k, v in m.items() if not isinstance(v, list)] + [
        f'{k} {m[k][1] * 1000:.0f}ms{f" x{m[k][0]}" if m[k][0] > 1 else ""} (cpu {m[k][2] * 1000:.0f})' for k in ts])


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


def sample(r: dict):
    "One look at request `r`: the thread running its endpoint, and where it is."
    # ...the route's own function, under what wraps it: every plain route is run by one wrapper (server._EncodedRoute), whose code is on
    # every request's thread - sampled by it, a slow line named whichever request came first, and three took the blame for one (2026-12-09)
    code = getattr(inspect.unwrap(r['scope'].get('endpoint')), '__code__', None)
    if code is None and 'thread' not in r: return
    frames = sys._current_frames()
    try:
        f = frames.get(r['thread']) if 'thread' in r else next((f for f in frames.values() if _runs(f, code)), None)
        if f is not None: r['hits'][where(f)] += 1; r['n'] += 1
    finally: del frames                              # ...no other thread's frame is held past this look


def _tick(k):
    if (r := _RUN.get(k)) is None: return             # ...the request ended: its timer stops
    try: sample(r)
    except Exception: pass
    asyncio.get_running_loop().call_later(EVERY, _tick, k)
