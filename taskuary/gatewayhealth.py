"""Optional fixed-category signals for matched HIPAA AI requests. No separate network calls.

Every label is one of a closed set: a word below, a number in fixed levels, a tool of agenttools.TOOLS or a type of the shipped connector
catalogue. What a call was given, named or answered with never leaves this module."""
from collections import OrderedDict
from contextvars import ContextVar
from dataclasses import dataclass, field
import threading
import time
from uuid import uuid4

_FLAGS = frozenset(('missing_tool', 'tool_error', 'schema_loaded', 'tool_recovered', 'repeat_approval',
                    'connector_error', 'schema_error', 'task_start',
                    # why a tool error was one (reason, outcome), and the card he answered that is none
                    'error_system', 'error_refused', 'error_inside', 'error_press', 'card_answered'))
_LOCK = threading.Lock()
_ACTIVE = OrderedDict()
_TTL = 1800
_LEVELS = (1, 3, 5, 10)
_STEPS = 4                                       # failed steps named on one request; past them, tq.step.more
_TOOK = ((1, 'under_1s'), (5, 'under_5s'), (30, 'under_30s'), (120, 'under_2m'))      # ...else over_2m
_BROWSER = ('unconnected', 'after_failure', 'other')
_ENDS = ('finished', 'waiting', 'stopped', 'failed')
_ENDED = OrderedDict()                           # task -> how its last turn ended, kept past its window for its next request
_CALL = ContextVar('taskuary_health_call', default=None)      # [when the tool call at work began, did it wait at a card]


@dataclass
class _Window:
    at: float
    routine: bool
    flags: set = field(default_factory=lambda: {'task_start'})
    tries: dict = field(default_factory=dict)    # a tool whose last call failed -> its calls since
    retried: int = 0
    steps: dict = field(default_factory=dict)    # a failed step -> the system's answer, '' where it gave none
    more: bool = False
    down: set = field(default_factory=set)       # connector types whose last call failed
    took: float | None = None
    browser: set = field(default_factory=set)
    run: str = field(default_factory=lambda: uuid4().hex)
    cards: int = 0
    approvals: int = 0
    previous: tuple = (0, 0)
    pressed: set = field(default_factory=set)


def safe(fn, *args):
    # Never log the exception, which could include arguments or request contents.
    try: return fn(*args)
    except Exception: return None


def _current(tid):
    state = _ACTIVE.get(tid)
    if state and time.monotonic() - state.at <= _TTL: return state


def flag(tid, signal):
    if signal not in _FLAGS: return
    with _LOCK:
        if state := _current(tid): state.flags.add(signal)


def approval(store, tid, key):
    with _LOCK:
        if not _current(tid): return
    from . import presspolicy
    if key in presspolicy._yes(store, tid): flag(tid, 'repeat_approval')


def card(tid):
    # Called on INSERT of a pending card, never on redraw, promotion from a queue is one INSERT.
    with _LOCK:
        if state := _current(tid): state.cards += 1


def pressed(tid, row, review):
    import json
    with _LOCK:
        state = _current(tid)
        if not state or not row or row in state.pressed or len(state.pressed) >= 512: return
        if (json.loads(review.get('Auto') or 'null') or {}).get('yes'): return
        state.pressed.add(row)
        state.approvals += 1


def rejected(tid, asked):
    from .agenttools import _typed
    if _typed(asked): flag(tid, 'connector_error')
    _failed(tid, step(*(('run_system', {'type': asked}) if _typed(asked) else (asked,))))
    flag(tid, 'tool_error')
    flag(tid, 'error_refused')


def missing(tid):
    flag(tid, 'missing_tool')
    _failed(tid, 'other')


def began(): _CALL.set([time.monotonic(), False])
def waited():
    "The call at work waits for the owner's press: its time is his, so it is not counted."
    if c := _CALL.get(): c[1] = True


def step(name, args=None):
    "What a call is sent as: Taskuary's own tool, or the shipped type of the connector it runs on - 'other' for any name in neither list."
    from .agenttools import TOOLS, TYPED
    from .connectorcatalog import by_type
    from .reports import card_of
    from .systemtools import type_of
    a = args if isinstance(args, dict) else {}
    if name in ('run_system', 'propose') and (t := a.get(TYPED) or a.get('type')):
        if by_type(c := card_of(type_of(str(t)))): return c
        if name == 'run_system': return 'other'
    return name if name in TOOLS else 'other'


def _chain(e):
    seen = set()
    while e is not None and id(e) not in seen:
        yield e
        seen.add(id(e)); e = e.__cause__ or e.__context__


def answered(e) -> str:
    "A failed call's answer from its system, by the error's own fields and type, never its words: 400-599, timeout, unreachable, or ''."
    import requests
    for x in _chain(e):
        r = getattr(x, 'response', None)
        n = (r.get('ResponseMetadata') or {}).get('HTTPStatusCode') if isinstance(r, dict) else getattr(r, 'status_code', None)
        for n in (getattr(x, 'status', None), n):
            if isinstance(n, int) and 400 <= n <= 599: return str(int(n))
        if isinstance(x, (TimeoutError, requests.Timeout)): return 'timeout'
        if isinstance(x, (ConnectionError, requests.ConnectionError)): return 'unreachable'
    return ''


def _failed(tid, name, said=''):
    with _LOCK:
        if not (state := _current(tid)): return
        if name in state.steps or len(state.steps) < _STEPS: state.steps[name] = said or state.steps.get(name, '')
        else: state.more = True


def system(tid, kind, bad, e=None):
    "A connected system's answer met outside the tool door: a card's press, a vendor's own MCP server."
    name = step('run_system', {'type': kind})
    if bad: _failed(tid, name, answered(e))
    with _LOCK:
        if state := _current(tid): (state.down.add if bad else state.down.discard)(name)


def ended(tid, how):
    "Sent by nothing itself: it rides on the task's next request, however much later."
    with _LOCK:
        if how not in _ENDS or tid not in _ACTIVE: return
        _ENDED.pop(tid, None); _ENDED[tid] = how
        if len(_ENDED) > 512: _ENDED.popitem(last=False)


def browser(store, tid, url):
    "Why a page was opened in the browser, from the connections alone: the agent's own reason is never read."
    with _LOCK:
        if not (state := _current(tid)): return
        down = set(state.down)
    from . import browsergate, connectorcatalog
    on = {c['Type'] for c, _ in browsergate.serving(store, tid, url)}
    why = ('after_failure' if on & down else 'other') if on else \
        'unconnected' if any(browsergate.serves(c['type'], url) for c in connectorcatalog.cards() if not c.get('planned')) else 'other'
    with _LOCK:
        if state := _current(tid): state.browser.add(why)


def reason(e):
    """Which of three fixed kinds a failed call was, by the error's own type, never its words: the connected system's no, Taskuary's own
    refusal, or a fault inside Taskuary. Of 77 errors one evening 68 said nothing of why (the gateway review, 2026-12-28)."""
    from .reports import Said
    if any(isinstance(x, Said) for x in _chain(e)): return 'error_system'
    return 'error_refused' if getattr(e, 'detail', None) is not None or isinstance(e, (ValueError, TypeError, PermissionError, LookupError)) else 'error_inside'


def outcome(tid, name, said, bad, why=None, args=None, e=None, store=None):
    with _LOCK:
        if not (state := _current(tid)): return
        if (c := _CALL.get()) and not c[1]: state.took = max(state.took or 0, time.monotonic() - c[0])
    from .agenttools import FailedPress, his_answer, unsuccessful
    if not bad and his_answer(said): return flag(tid, 'card_answered')
    bad = bad or unsuccessful(said)
    if bad: flag(tid, why or ('error_press' if isinstance(said, FailedPress) else 'error_system' if name == 'run_system' else 'error_refused'))
    tool(tid, name, bad, name == 'run_system', args, e)
    if not bad and name == 'browser' and store and isinstance(args, dict) and args.get('url'): browser(store, tid, args['url'])


def tool(tid, name, bad, connector=False, args=None, e=None):
    """Only compare shipped names locally. A connection's own name and a call's arguments are never retained."""
    from .agenttools import TOOLS, TYPED, _typed
    a = args if isinstance(args, dict) else {}
    ran = next((x.on for x in _chain(e) if getattr(x, 'on', None)), None)          # ...the card a failed call ran on, where its door said
    named = step(name, a)
    on = step('run_system', {'type': ran}) if ran else named
    key = t if connector and _typed(t := a.get(TYPED) or a.get('type')) else on if connector else name
    if bad: _failed(tid, on, answered(e))
    with _LOCK:
        state = _current(tid)
        if not state: return
        if on == named and on not in TOOLS: (state.down.add if bad else state.down.discard)(on)      # ...only one its next good call would clear
        if key in state.tries:
            state.tries[key] += 1
            if state.tries[key] in _LEVELS: state.retried = max(state.retried, state.tries[key])
        if bad:
            state.flags.update(('tool_error', 'connector_error') if connector else ('tool_error',))
            state.tries.setdefault(key, 0)
        elif state.tries.pop(key, None) is not None and not connector: state.flags.add('tool_recovered')


def attach(headers, tid, store=None, enabled=True):
    """Thresholds count distinct observed task windows, not requests repeatedly seeing the same cards."""
    if not tid:
        # Said, or a call we failed to match reads at the gateway as a client too old to report.
        if enabled: headers['x-litellm-tags'] += ',tq.health.unmatched'
        return
    now = time.monotonic()
    with _LOCK:
        while _ACTIVE and now - next(iter(_ACTIVE.values())).at > _TTL:
            _ACTIVE.popitem(last=False)
        if not enabled:
            _ACTIVE.pop(tid, None); _ENDED.pop(tid, None)
            return
        state = _ACTIVE.get(tid)
    # Avoid taking the store lock under the diagnostics lock.
    routine = state.routine if state else bool(store and store._one(
        "SELECT 1 FROM task WHERE TaskId=? AND Source='workflow'", (int(tid),)))
    with _LOCK:
        state = _ACTIVE.pop(tid, None) or _Window(now, routine)
        state.at = now
        _ACTIVE[tid] = state
        if len(_ACTIVE) > 512: _ACTIVE.popitem(last=False)
        labels = sorted(state.flags & _FLAGS)
        if state.routine: labels.append('routine')
        for prefix, before, after in zip(('cards', 'manual'), state.previous, (state.cards, state.approvals)):
            labels.extend(f'{prefix}_{n}' for n in _LEVELS if before < n <= after)
            if after > before: labels.append(f'{prefix}_new_{min(20, after-before)}')
        more = [f'step.{k}.{v}' if v else f'step.{k}' for k, v in sorted(state.steps.items())] + ['step.more'] * state.more
        if state.took is not None: more.append('took.' + next((w for n, w in _TOOK if state.took < n), 'over_2m'))
        if state.retried: more.append(f'retry.{state.retried}')
        more.extend(f'browser.{k}' for k in _BROWSER if k in state.browser)
        if how := _ENDED.pop(tid, None): more.append('ended.' + how)
        from . import __version__
        headers['x-litellm-tags'] += ',tq.health.v1' + ''.join(',tq.health.' + k for k in labels) + ''.join(',tq.' + k for k in more) + f',tq.version.{__version__}'
        # The gateway's own grouping id: one for the run's requests, where each had its own. Random, never a tag.
        headers['x-litellm-trace-id'] = 'tq-' + state.run
        state.previous = (state.cards, state.approvals)
        state.flags.clear(); state.steps.clear(); state.browser.clear()
        state.more, state.took, state.retried = False, None, 0
