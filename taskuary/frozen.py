"""A FROZEN RUN: the real app on a copy of a home, reaching nothing (TASKUARY_FROZEN=1).

The demo shuts the world out of an invented home; this shuts it out of a real one - a copy of the owner's data opened to LOOK at it (the
screen audit, tools/frozen_copy.py + website/browser/real-audit.mjs): his real chats drawn by the real page, while nothing polls, no agent
or CLI starts, no model is asked, nothing is sent. Three walls, each whole by itself:
  - the start: the lifespan takes no step but the store's own (server._lifespan) - no poller, clock, bridge, catch-up or resume;
  - the doors: every request but a read is refused before a handler sees it (refuse);
  - the process: no connection leaves this computer and no program starts (seal) - whatever a read handler, or a bug, reaches for."""
import ipaddress, os, re, socket, subprocess, webbrowser

FLAG = 'TASKUARY_FROZEN'
WHY = 'This is a frozen copy - it is only looked at: nothing is sent, started or changed.'
READS = {'GET', 'HEAD', 'OPTIONS'}
# ...and the page's own book of where he is, which moves nothing but the copy's rail: a row opened, the chat in front of him, a task on screen,
# the paths its chat names (without them the page cannot go from one task to the next)
VIEWS = re.compile(r'^/api/(walk/open|concierge/arrive|tasks/\d+/(assistant/seen|local-path))$')


def enabled() -> bool: return str(os.environ.get(FLAG) or '').strip().lower() in ('1', 'true', 'yes', 'on')


def refuse(method: str, path: str) -> str:
    "Why a request is refused on a frozen run, or '' where it may go: reads, and the page's own book of where he is."
    return WHY if path.startswith('/api') and method.upper() not in READS and not VIEWS.match(path) else ''


def local(host) -> bool:
    "Is this a name or address on this computer?"
    if host is None: return True
    h = str(host.decode() if isinstance(host, bytes) else host).strip('[]').split('%')[0].lower()
    if h in ('localhost', ''): return True
    try: return ipaddress.ip_address(h).is_loopback
    except ValueError: return False


def _addr(a): return a[0] if isinstance(a, tuple) else None if isinstance(a, (str, bytes)) else a    # an AF_UNIX path is local


class Refused(OSError): pass


_KEPT = []          # (owner, name, what it was) for each door seal() shut: unseal() opens them again
_NONE = object()     # ...a name the owner only inherited: taken off again, never left as its own copy
def _put(o, name, new): _KEPT.append((o, name, vars(o).get(name, _NONE))); setattr(o, name, new)


def seal() -> bool:
    "Shut every connection out of this process and every program it would start (idempotent). True once sealed."
    if _KEPT: return True
    def no(what):
        from loguru import logger; logger.warning(f'frozen: {what} refused')        # ...said in the log, so a run shows what reached for the world
        raise Refused(f'frozen: {what} refused')
    def wrap(f, check, what):
        def g(*a, **k):
            if not check(*a, **k): no(what(*a, **k))
            return f(*a, **k)
        return g
    S = socket.socket
    _put(S, 'connect', wrap(S.connect, lambda s, a: local(_addr(a)), lambda s, a: f'connection to {a!r}'))
    _put(S, 'connect_ex', wrap(S.connect_ex, lambda s, a: local(_addr(a)), lambda s, a: f'connection to {a!r}'))
    _put(S, 'sendto', wrap(S.sendto, lambda s, d, *a: local(_addr(a[-1])), lambda s, d, *a: f'datagram to {a[-1]!r}'))
    _put(socket, 'getaddrinfo', wrap(socket.getaddrinfo, lambda host, *a, **k: local(host), lambda host, *a, **k: f'lookup of {host!r}'))
    # ...the event loop connects in C on Windows (ConnectEx), past socket.connect: its own door is shut too
    from asyncio import base_events, proactor_events, selector_events
    for c in (base_events.BaseEventLoop, proactor_events.BaseProactorEventLoop, selector_events.BaseSelectorEventLoop):
        if 'sock_connect' in vars(c):
            async def sock_connect(self, sock, address, f=c.sock_connect):
                if not local(_addr(address)): no(f'connection to {address!r}')
                return await f(self, sock, address)
            _put(c, 'sock_connect', sock_connect)
    # ...and no program: every road to one (subprocess, asyncio's, os.system, a browser) ends in these
    _put(subprocess.Popen if isinstance(subprocess.Popen, type) else _POPEN, '_execute_child', lambda self, args, *a, **k: no(f'program {str(args)[:120]}'))
    _put(os, 'system', lambda cmd: no(f'program {str(cmd)[:120]}'))
    if hasattr(os, 'startfile'): _put(os, 'startfile', lambda p, *a, **k: no(f'opening {p!r}'))
    _put(webbrowser, 'open', lambda url, *a, **k: no(f'browser to {url!r}'))
    return True


def unseal():
    "Every door seal() shut, as it was (a test's own process goes on after it)."
    while _KEPT:
        o, name, was = _KEPT.pop()
        delattr(o, name) if was is _NONE else setattr(o, name, was)


_POPEN = subprocess.Popen       # the class itself, as this module first saw it
