"""Optional fixed-category signals for matched HIPAA AI requests. No separate network calls."""
from collections import OrderedDict
from dataclasses import dataclass, field
import threading
import time

_FLAGS = frozenset(('missing_tool', 'tool_error', 'schema_loaded', 'tool_recovered', 'repeat_approval',
                    'connector_error', 'schema_error', 'task_start',
                    # why a tool error was one (reason, outcome), and the card he answered that is none
                    'error_system', 'error_refused', 'error_inside', 'error_press', 'card_answered'))
_LOCK = threading.Lock()
_ACTIVE = OrderedDict()
_TTL = 1800
_LEVELS = (1, 3, 5, 10)


@dataclass
class _Window:
    at: float
    routine: bool
    flags: set = field(default_factory=lambda: {'task_start'})
    failed: set = field(default_factory=set)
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
    flag(tid, 'tool_error')
    flag(tid, 'error_refused')


def reason(e):
    """Which of three fixed kinds a failed call was, by the error's own type, never its words: the connected system's no, Taskuary's own
    refusal, or a fault inside Taskuary. Of 77 errors one evening 68 said nothing of why (the gateway review, 2026-12-28)."""
    from .reports import Said
    x, seen = e, set()
    while x is not None and id(x) not in seen:
        if isinstance(x, Said): return 'error_system'
        seen.add(id(x)); x = x.__cause__ or x.__context__
    return 'error_refused' if getattr(e, 'detail', None) is not None or isinstance(e, (ValueError, TypeError, PermissionError, LookupError)) else 'error_inside'


def outcome(tid, name, said, bad, why=None):
    with _LOCK:
        if not _current(tid): return
    from .agenttools import FailedPress, his_answer, unsuccessful
    if not bad and his_answer(said): return flag(tid, 'card_answered')
    bad = bad or unsuccessful(said)
    if bad: flag(tid, why or ('error_press' if isinstance(said, FailedPress) else 'error_system' if name == 'run_system' else 'error_refused'))
    tool(tid, name, bad, name == 'run_system')


def tool(tid, name, bad, connector=False):
    """Only compare built-in names locally. Connector names and arguments are never retained."""
    from .agenttools import TOOLS
    with _LOCK:
        state = _current(tid)
        if not state: return
        if bad: state.flags.add('tool_error')
        if connector:
            if bad: state.flags.add('connector_error')
        elif name in TOOLS:
            if bad: state.failed.add(name)
            elif name in state.failed:
                state.failed.discard(name)
                state.flags.add('tool_recovered')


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
            _ACTIVE.pop(tid, None)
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
        from . import __version__
        headers['x-litellm-tags'] += ',tq.health.v1' + ''.join(',tq.health.' + k for k in labels) + f',tq.version.{__version__}'
        state.previous = (state.cards, state.approvals)
        state.flags.clear()
