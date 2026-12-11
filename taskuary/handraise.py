"""Server-side hand raises for live coding sessions.

The browser watches sessions too, for its toast and sound. This watcher runs with no browser open: it counts each
working-to-waiting cycle once. A question is the run's own request (its hooks) - never read off its screen. It PUSHES nothing - the notify pings it used to send are gone (the owner, 2026-10-02:
the phone chat speaks only when spoken to; an agent's question reaches you on the walk).
"""
from loguru import logger


_state = {}


def _identity(sid, term) -> str:
    return f'{sid}:{getattr(term, "started", "") or id(term)}'


def tick(store) -> int:
    """Note the sessions that just went from working to waiting. Returns how many hands went up."""
    from . import terminal
    global _state
    current, events = {}, []
    for sid, term in list(terminal.SESSIONS.items()):
        if not getattr(term, 'alive', False) or not getattr(term, 'task_id', None): continue
        ident = _identity(sid, term)
        fields = terminal.worker_fields(store, term)
        current[ident] = (bool(fields['waiting']), fields.get('state'))
        was = _state.get(ident)
        if fields['waiting'] and not (was and was[0]): events.append(term)
        # A TRANSITION ONLY THE SCREEN SAW is still a transition: a pane that went quiet, or drew a chooser, wrote no event, so
        # nothing woke the views - the Board and the task page said "working" until their next poll (G7, 2026-10-20)
        if was is not None and was != current[ident]: moved(term.task_id)
    _state = current
    return len(events)


def moved(tid) -> None:
    """Wake every view on this task: the pile's cache goes and task-changed goes out, as a recorded event does (workerstate.record)."""
    try:
        from . import funnel, live
        funnel.invalidate(); live.emit('task-changed', task_id=tid)
    except Exception as e: logger.debug(f'task {tid}: the change was not announced - {e}')


def reset():
    """Discard process-local transition history (used by tests and deliberate restarts)."""
    global _state
    _state = {}
