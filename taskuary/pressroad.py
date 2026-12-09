"""ONE ROAD FOR EVERY PRESS (the owner's log, 2026-12-09: a Send held its request 4.3 s at the median and 301 s at worst, Continue 71 s,
a walk's Next up to 4.5 s - and his screen waited on the request). A page that can hear the result by push says so on its press
(`Prefer: respond-async`, RFC 7240). Its act then runs here, on a worker; the request answers with the act's own answer where that is
ready within GRACE, else at once with the press's id (202) - and what came of it is told once, as it ends, down the push socket
(live.tell) and kept for GET /api/presses/<id>. The same press made again while it runs is that press: nothing runs twice.

The act is the route's own handler, unchanged: what it claims, refuses and records is what it always did. Nothing here is stored - a
card's "working" is its own claim (verdicts.under_way), and a press a restart cut is one this process no longer knows (`lost`)."""
import asyncio, contextvars, threading, time, uuid
from concurrent.futures import ThreadPoolExecutor

GRACE = 0.05                 # seconds a press waits for its own answer before it is answered "working"
KEEP, KEEP_FOR = 50, 600     # how many late answers are kept for a page that missed the push, and for how long (seconds)
ASKED = contextvars.ContextVar('taskuary_press', default=None)     # the request of a press whose page hears results by push (server.token_gate)
_pool = ThreadPoolExecutor(max_workers=16, thread_name_prefix='press')
_lock = threading.Lock()
_flying, _late = {}, {}      # key -> Press, while its act runs; id -> Press, once it was answered "working"


class Press:
    def __init__(self, key):
        self.id, self.key, self.done, self.late, self.out, self.error, self.at = uuid.uuid4().hex, key, False, False, None, None, time.time()


def asks(headers) -> bool: return 'respond-async' in str(headers.get('prefer') or '').lower()


def _owed(p):
    "Under _lock: `p` was answered working, so its end is told and kept."
    p.late = True
    _late[p.id] = p
    for i in [i for i, q in _late.items() if q.done and time.time() - q.at > KEEP_FOR] + list(_late)[:-KEEP]: _late.pop(i, None)


def _run(p, call, ended, woke):
    try: p.out = call()
    except BaseException as e: p.error = e
    with _lock:
        p.done, p.at = True, time.time()
        _flying.pop(p.key, None)
        late = p.late
    woke()
    if late: ended(p)


async def take(key, call, ended, grace=None):
    """Run `call` for the press `key`: (Press, True) once it has ended - its `out`, or its `error` to raise - else (Press, False): it is
    still running, and `ended(press)` is called on its worker as it ends."""
    with _lock:
        p = _flying.get(key)
        if p: _owed(p); return p, False
        p = _flying[key] = Press(key)
    loop, over = asyncio.get_running_loop(), asyncio.Event()
    def woke():
        try: loop.call_soon_threadsafe(over.set)
        except RuntimeError: pass          # the request's loop is gone: nobody waits on it
    _pool.submit(contextvars.copy_context().run, _run, p, call, ended, woke)
    try: await asyncio.wait_for(over.wait(), GRACE if grace is None else grace)
    except asyncio.TimeoutError: pass
    with _lock:
        if not p.done: _owed(p)
        return p, p.done and not p.late


def get(pid): return _late.get(pid)
