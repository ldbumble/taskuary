"""A HELD CALL WAITS AT THE CALL FOR HIS PRESS, LIKE CLAUDE CLI'S OWN PERMISSION PROMPT (the owner, 2026-11-30: "just make it ask what it's thinking
and not move on like the agent does when it needs your approval in claude cli").

The card is filed at once (shellgate.check) carrying a `wait` token; the road that made the call holds it here - the CLI's PreToolUse hook on
the permits' threads (server.cli_hook_browser), the ACP permission answered off the reader thread (acp.Later), the API agent inline - and his
press on the card releases it (shellgate.perform / declined): Approve, and the call itself runs in the agent's own process and its turn goes
on with the result; Dismiss, and that call is answered with his no. Nothing is drawn around the card and nothing is told after it: the call's
own answer is what the agent hears.

A waiter lost - a restart, a hook that gave up - leaves the card as it stands, deferred (locked rule 7): his press then runs the exact act
through perform, as before, and the agent is woken once with what came of it.
"""
import threading, uuid

_W: dict = {}
_LOCK = threading.Lock()
APPROVED, DISMISSED = 'approved', 'dismissed'


def new() -> str:
    "A token for one held call - put on its card, and waited on by the road that made the call."
    t = uuid.uuid4().hex
    with _LOCK: _W[t] = {'ev': threading.Event(), 'answer': None, 'said': '', 'live': True}     # ...live from its filing: a press before wait() begins is kept
    return t


def live(token) -> bool:
    "Is a call waiting on this token right now?"
    with _LOCK: return bool(token) and bool((_W.get(str(token)) or {}).get('live'))


def wait(token: str, timeout: float = None, gone=None) -> tuple:
    """(answer, said): APPROVED or DISMISSED with his words, or (None, '') when the wait ended with no press (timeout, shutdown) - the card
    then stays, and his press runs the step later (perform). `gone()` true ends it the same way: the call's session or turn is over."""
    from .workerstate import STOP
    with _LOCK:
        w = _W.get(str(token))
        if w is None or not w['live']: return None, ''
    try:
        step, left = 1.0, timeout
        while not w['ev'].wait(step if left is None else min(step, max(left, 0))):
            if STOP.is_set() or (gone and gone()): return None, ''
            if left is not None:
                left -= step
                if left <= 0: return None, ''
        return w['answer'], w['said']
    finally:
        with _LOCK:
            w['live'] = False
            if w['ev'].is_set(): _W.pop(str(token), None)


def release(token, answer: str, said: str = '') -> bool:
    "His press on the card: True when a call was waiting on it and now has his answer - else the card is deferred and its press runs the act."
    with _LOCK:
        w = _W.get(str(token or ''))
        if not w or not w['live'] or w['ev'].is_set(): return False        # ...nobody waits now: the card is deferred
        w['answer'], w['said'] = answer, said
        w['ev'].set()
    return True
