"""A HELD CALL WAITS AT THE CALL FOR HIS PRESS, LIKE CLAUDE CLI'S OWN PERMISSION PROMPT (the owner, 2026-11-30: "just make it ask what it's thinking
and not move on like the agent does when it needs your approval in claude cli").

The card is filed at once (shellgate.check) carrying a `wait` token; the road that made the call holds it here - the CLI's PreToolUse hook on
the permits' threads (server.cli_hook_browser), the ACP permission answered off the reader thread (acp.Later), the API agent inline - and his
press on the card releases it (shellgate.perform / declined): Approve, and the call itself runs in the agent's own process and its turn goes
on with the result; Dismiss, and that call is answered with his no. Nothing is drawn around the card and nothing is told after it: the call's
own answer is what the agent hears.

A waiter lost - a restart, a hook that gave up - leaves the card as it stands, deferred (locked rule 7): his press then runs the exact act
through perform, as before, and the agent is woken once with what came of it. The same call made again (a retried call after a restart) waits
on that standing card again (`new` with its token): its press is then that call's answer, never a replay beside it.
"""
import contextvars, threading, uuid
from contextlib import contextmanager

_W: dict = {}
_LOCK = threading.Lock()
APPROVED, DISMISSED = 'approved', 'dismissed'
RAN = 'ran'                       # his press ran the act itself (a walled agent's call has no sign-ins of his): the call hears what came of it


def new(token: str = None) -> str:
    """A token for one held call - put on its card, and waited on by the road that made the call. `token`: a standing card's own, waited on
    again by the same call made again - its press not yet given."""
    t = str(token or uuid.uuid4().hex)
    with _LOCK:
        if not (w := _W.get(t)) or not w['live']:                   # ...live from its filing: a press before wait() begins is kept
            _W[t] = {'ev': threading.Event(), 'answer': None, 'said': '', 'live': True, 'n': 0}
    return t


def live(token) -> bool:
    "Is a call waiting on this token right now?"
    with _LOCK: return bool(token) and bool((_W.get(str(token)) or {}).get('live'))


# ...THE CARD IT WAITS ON, READ AS IT STANDS (his live task, 2026-12-02: his line set the held card aside, nothing released the token, and the
# Codex turn sat blocked for good under "agent working"): a card the chat moved past answers its call no, with why - as hold() reads its cards
_CARD: dict = {}                 # token -> (store, task id) of the card that carries it (shellgate.check)
def card(token, store, tid) -> None:
    if token:
        with _LOCK: _CARD[str(token)] = (store, int(tid))
def _passed(token) -> str:
    "Why the card carrying `token` was set aside - '' while it stands, or when no card is known for it."
    if not (c := _CARD.get(str(token))): return ''
    from . import proposals
    store, tid = c
    try: r = store._one("SELECT * FROM review WHERE TaskId=? AND Kind='action' AND DraftText LIKE ? ORDER BY ReviewId DESC LIMIT 1", (tid, f'%{token}%'))
    except Exception: return ''
    return (proposals.passed_why(store, r) or 'the chat moved past its card') if proposals.passed(r) else ''


# WHAT A TURN IS HELD AT IS WRITTEN ON ITS ROW (turnend.hold: `needs_him`, `waits_on`), from the first call of its task that waits to the last
# (consolidation step 3, the owner, 2026-12-08: "no more things stored in different places"): one writer for every road that holds a call -
# a tool's (hold), a CLI's own through its token (wait: the hook, the ACP gate, the API loop). The waiters themselves are threads of this
# process; `_ON` is only which of them stand, so the row always names the oldest card still waited at.
_ON: dict = {}                   # (store id, task id) -> the cards calls of that task wait at now, oldest first
def _on_(at, key, n: int) -> None:
    "A call of the task `at` (store, tid) begins (n=1) or ends (n=-1) its wait at card `key`: its turn's row says what it is held at now."
    if not at or key is None: return
    from . import turnend
    store, tid = at
    with _LOCK:
        ks = _ON.setdefault((id(store), int(tid)), [])
        ks.append(key) if n > 0 else key in ks and ks.remove(key)
        head = ks[0] if ks else None
        if not ks: _ON.pop((id(store), int(tid)), None)
    try: turnend.release(store, tid) if head is None else turnend.hold(store, tid, head)
    except Exception as e:
        from loguru import logger; logger.warning(f'presswait: the hold of task {tid} was not written on its turn - {e}')
def _rid(token):
    "The review the card carrying `token` is, and where: ((store, tid), review id) - (None, None) for a token no card was filed with."
    if not (c := _CARD.get(str(token))): return None, None
    try: r = c[0]._one("SELECT ReviewId FROM review WHERE TaskId=? AND Kind='action' AND DraftText LIKE ? ORDER BY ReviewId DESC LIMIT 1", (c[1], f'%{token}%'))
    except Exception: r = None
    return c, (r or {}).get('ReviewId')


def wait(token: str, timeout: float = None, gone=None) -> tuple:
    """(answer, said): APPROVED or DISMISSED with his words, or (None, '') when the wait ended with no press (timeout, shutdown) - the card
    then stays, and his press runs the step later (perform). `gone()` true ends it the same way: the call's session or turn is over. Its
    card set aside (the chat moved past it) is DISMISSED with why - never his no, and never a wait nothing will end.
    TWO WAITERS ON ONE TOKEN (the hook and the ACP gate holding one call) both hear his press: the token stays live while either waits."""
    from .workerstate import STOP
    timeout = capped(timeout)
    with _LOCK:
        w = _W.get(str(token))
        if w is None or not w['live']: return None, ''
        w['n'] += 1
    at, rid = _rid(token)
    _on_(at, rid, 1)
    try:
        step, left = 1.0, timeout
        while not w['ev'].wait(step if left is None else min(step, max(left, 0))):
            if STOP.is_set() or (gone and gone()): return None, ''
            if (why := _passed(token)): return DISMISSED, why
            if left is not None:
                left -= step
                if left <= 0: return None, ''
        return w['answer'], w['said']
    finally:
        _on_(at, rid, -1)
        with _LOCK:
            if (n := w['n'] - 1) > 0: w['n'] = n
            else:
                w['n'], w['live'] = 0, False
                if _W.get(str(token)) is w: _W.pop(str(token), None); _CARD.pop(str(token), None)


_ANSWERED: set = set()           # tokens his press answered this run: their card is settled, never a later call's to wait on
def release(token, answer: str, said: str = '') -> bool:
    "His press on the card: True when a call was waiting on it and now has his answer - else the card is deferred and its press runs the act."
    with _LOCK:
        w = _W.get(str(token or ''))
        if not w or not w['live'] or w['ev'].is_set(): return False        # ...nobody waits now: the card is deferred
        w['answer'], w['said'] = answer, said
        w['ev'].set(); _ANSWERED.add(str(token))
    return True
def answered(token) -> bool:
    "Has his press already answered the call that waited on this token? (its card's row may not be marked yet)"
    with _LOCK: return bool(token) and str(token) in _ANSWERED


# A CARD THE AGENT RAISED HOLDS IT AT THE CALL TOO (the owner, 2026-12-01: "for action cards or approval cards it can hold up writing until
# that's clear then move on"): a call that put a card to him - an email, a post, an act, his step on a page, a questions card - waits here until
# every card it raised is settled, however: pressed and done or failed, dismissed, set aside because the chat moved past it, withdrawn. What
# came of it is read from the store (`settled`), so there is no second road that has to remember to let it go.
_HELD: dict = {}                 # review id (or a card with no review row: land(tid)) -> the calls that wait on it now: each its gone()
# ...READ AS IT IS NOW, NEVER AS THE WAIT LAST LOOKED (the stand-in eval, 2026-12-02: his line came in the half second between the turn's end and
# the wait's next look, was taken as the call's answer, and went to a call nobody read): a call whose turn has ended holds nothing
# ...WHAT ONE CALL RAISED, AS THE STORE FILED IT (store.add_review): a card some other road raised on the task while the call ran - a reply
# owed to a mail that came in - is not the call's to wait on
RAISED = contextvars.ContextVar('presswait_raised', default=None)
def raised(rid) -> bool:
    "Card `rid` raised by a call that holds at it (agenttools.held): kept for that call. -> was it."
    if (got := RAISED.get()) is not None and rid: got.append(rid if isinstance(rid, str) else int(rid)); return True
    return False
# ONE CALL OF A TURN AT ITS CARD, AND EVERY OTHER CALL OF THAT TURN DOES NOTHING (locked rule 3; a real run, 2026-12-09: one response made two
# calls at once - a command's card, and an issue saying the command had run - the second passed its look before the first card was filed, was
# kept behind it, and his no to the first drew it: an issue claiming branches that were never made). The look and the filing are one step
# (proposals.queue -> alone): a tool call files no card while a card another call of the turn at work raised still waits.
class Call(list):
    "What one tool call raised (RAISED) on task `at` (store, tid) - `gone()`: is the turn it was made in over."
    def __init__(self, at, gone=None): super().__init__(); self.at, self.gone = (id(at[0]), str(at[1])), gone
class Waits(Exception):
    "A tool call met card `rid`, which another call of its turn waits at: it does nothing, and is answered so (agenttools.call)."
    def __init__(self, rid): super().__init__(f'card rv{rid} waits for his press'); self.rid = rid
_CALLS: dict = {}                # (store id, task id) -> the calls of its turn at work, from each one's start to its answer (calling)
@contextmanager
def calling(at, turn=None):
    "One tool call on task `at` (store, tid), from its start to its answer: its Call - other calls' to wait behind where `turn` is at work."
    c = Call(at, (lambda: not getattr(turn, 'alive', False)) if turn else None)
    if turn:
        with _LOCK: _CALLS.setdefault(c.at, []).append(c)
    try: yield c
    finally:
        with _LOCK:
            if c in (cs := _CALLS.get(c.at, [])): cs[:] = [x for x in cs if x is not c]
            if not cs: _CALLS.pop(c.at, None)
def alone(store, tid) -> None:
    "Raise Waits where the tool call filing a card now (RAISED) meets a card another call of the turn at work raised, which still waits."
    if not isinstance(me := RAISED.get(), Call): return
    with _LOCK: cs = [c for c in _CALLS.get((id(store), str(tid)), ()) if c is not me]
    rids = [r for c in cs if _on(c.gone) for r in c if isinstance(r, int)]
    if rids and (r := store._one(f"SELECT ReviewId FROM review WHERE TaskId=? AND Status IN ('pending','held') AND ReviewId IN ({','.join('?' * len(rids))}) "
                                 "ORDER BY ReviewId LIMIT 1", (int(tid), *rids))): raise Waits(r['ReviewId'])
def land(tid) -> str:
    "The key the landing question of task `tid` is held at: a card with no review row (landing.record)."
    return f'land:{int(tid)}'
SETTLE_EVERY = 0.5
HOLD_MAX = None                  # seconds a card call is held at most - none: his press may come days later (the tests cap it, conftest)
def capped(timeout):
    "Every wait for his press, a held call's or a tool's: as asked, no longer than HOLD_MAX where one is set (the tests' safety net only)."
    return timeout if HOLD_MAX is None else HOLD_MAX if timeout is None else min(timeout, HOLD_MAX)


def holding(rid) -> bool:
    "Is a call waiting on card `rid` right now? Its press is then that call's answer - nobody is woken for it."
    with _LOCK: gs = list(_HELD.get(rid if isinstance(rid, str) and not rid.isdigit() else int(rid), ())) if rid else []
    return any(_on(g) for g in gs)
def _on(gone) -> bool:
    "Is the call whose gone() this is still waiting - its turn and session on?"
    try: return not (gone and gone())
    except Exception: return True
def _held_now() -> list:
    "The keys a call waits on now, its turn still on."
    with _LOCK: got = [(r, list(gs)) for r, gs in _HELD.items()]
    return [r for r, gs in got if any(_on(g) for g in gs)]


def held_keys() -> list:
    "Every card a call waits on now and every token a call waits through - what no table holds of a call held at a card (taskstate._moment)."
    with _LOCK: toks = [str(t) for t, w in _W.items() if w['n'] > 0]
    return sorted(map(str, _held_now())) + sorted(toks)


def hold(rids, settled, gone=None, timeout: float = None, at=None) -> bool:
    """Wait while the cards `rids` stand: True once `settled()` says every one of them is, False when the wait ended first (`gone()`: the
    call's session is over; `timeout`; shutdown) - the cards then stay, and his press wakes the agent once, as for any card no call waits on.
    `at` (store, task id): the task whose turn is held at them - its row says so while this waits (_on_)."""
    import time
    from .workerstate import STOP
    rids = [r if isinstance(r, str) else int(r) for r in rids]
    with _LOCK:
        for r in rids: _HELD.setdefault(r, []).append(gone)
    _on_(at, rids[0] if rids else None, 1)
    try:
        timeout = capped(timeout)
        end = None if timeout is None else time.time() + timeout
        while not settled():
            if end is not None and time.time() > end:
                from loguru import logger; logger.warning(f'presswait: the hold on cards {rids} ran out after {timeout:.0f}s')
                return False
            if STOP.is_set() or (gone and gone()): return False
            STOP.wait(SETTLE_EVERY)
        return True
    finally:
        _on_(at, rids[0] if rids else None, -1)
        with _LOCK:
            for r in rids:
                if (gs := _HELD.get(r)) and gone in gs: gs.remove(gone)
                if not _HELD.get(r): _HELD.pop(r, None)


def task_held(store, tid) -> dict | None:
    """The card of task `tid` a call of its agent waits on now (its review row), else None - the task is then his to move (general.needs_him).
    EVERY HELD CALL, WHATEVER ROAD HOLDS IT (the visual check, 2026-12-01: a shell line the hook held read "agent working", its clock counting,
    a "Running ... push --force" under the card that still waited): read off the turn's own row (turnend.held), which every hold writes (_on_)."""
    with _LOCK: toks = any(w['n'] > 0 for w in _W.values())
    if not (toks or _held_now()): return None                      # ...no call waits in this process, its turn still on: nothing is held
    from . import turnend
    if not isinstance(on := turnend.held(store, tid), int): return None
    return r if (r := store.get_review(on)) and r.get('TaskId') == int(tid) and r.get('Status') in ('pending', 'held') else None


def holds_task(store, tid) -> bool:
    "Is a call of task `tid`'s agent held at one of its cards, settled or not yet let go? What Taskuary tells it then is that call's answer."
    now = _held_now(); rids, lands = [r for r in now if not isinstance(r, str)], land(tid) in now
    return lands or bool(rids) and bool(store._one(f"SELECT 1 AS x FROM review WHERE TaskId=? AND ReviewId IN ({','.join('?' * len(rids))}) LIMIT 1", (int(tid), *rids)))
