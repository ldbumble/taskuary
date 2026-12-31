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
import contextlib, contextvars, threading, time, uuid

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
            _W[t] = {'ev': threading.Event(), 'answer': None, 'said': '', 'live': True, 'n': 0, 'at': None}
    return t


def drop(token) -> None:
    "A token whose card never stood (shellgate.check: the filing was refused): nobody will wait on it or press it - let go."
    with _LOCK: _W.pop(str(token or ''), None)


def live(token) -> bool:
    "Is a call waiting on this token right now?"
    with _LOCK: return bool(token) and bool((_W.get(str(token)) or {}).get('live'))


# ...THE CARD IT WAITS ON, READ AS IT STANDS (his live task, 2026-12-02: his line set the held card aside, nothing released the token, and the
# Codex turn sat blocked for good under "agent working"): a card the chat moved past answers its call no, with why - as hold() reads its cards
def filed(token, store, tid, rid) -> None:
    "The card (review `rid` of task `tid`) the call waiting on `token` was filed as (shellgate.check): where its wait reads and writes its row."
    with _LOCK:
        if token and rid and (w := _W.get(str(token))): w['at'] = (store, int(tid), int(rid))
def card_of(token) -> int | None:
    "The card the call waiting on `token` was filed as - None once nobody waits on it."
    with _LOCK: return (((_W.get(str(token or '')) or {}).get('at')) or (None, None, None))[2]
def _passed(at) -> str:
    "Why the card a token's call waits at (`at`: store, task, review) was set aside - '' while it stands, or when no card is known for it."
    if not at: return ''
    from . import proposals
    try: r = at[0].get_review(at[2])
    except Exception: return ''
    return (proposals.passed_why(at[0], r) or 'the chat moved past its card') if r and proposals.passed(r) else ''


# WHETHER A CALL WAITS AT A CARD IS WRITTEN ON THE CARD'S ROW (cardrow: Held = waits | answered | gone), by the raise, the press and startup.
# The waiters themselves are threads of this process: `_HELD` is only where each stands and how it knows its turn is over (its gone()), so
# the thread that leaves writes what became of its wait - heard (answered) or over with no press (gone) - and nothing asks memory a question.
_HELD: dict = {}                 # the row key of a card -> the waiters at it now: (store, task id, its gone())
_N = [0]                         # how many calls wait now, at a card or behind one (moved: is anyone there to look again)
def _on(gone) -> bool:
    "Is the call whose gone() this is still waiting - its turn and session on?"
    try: return not (gone and gone())
    except Exception: return True
def _mine(store, tid, k) -> list:
    with _LOCK: return [g for s, t, g in _HELD.get(k, ()) if s is store and t == int(tid)]
def _marked(store, tid, rid) -> bool:
    "Card `rid`'s row says a call waits at it - as the raise wrote it, or written now: a standing card waited at again, one put a beat after its filing."
    from . import cardrow
    return cardrow.held(store, tid, rid) in (cardrow.WAITS, cardrow.ANSWERED) or cardrow.raised(store, tid, rid)
@contextlib.contextmanager
def _waiter(at, rids, gone):
    "One call's wait at the cards `rids` of task `at` (store, tid): counted, and as it leaves each row says what became of it - `heard[0]`: answered, else gone."
    from . import cardrow
    ks, heard = [cardrow.key(r) for r in rids] if at else [], [False]          # ...where each waiter stands: its card's own key
    with _LOCK:
        _N[0] += 1
        for k in ks: _HELD.setdefault(k, []).append((at[0], int(at[1]), gone))
    try:
        # ...A PRESS OF HIS THAT WAITED FOR THIS TURN RUNS NOW (the owner's live task, 2026-12-31: "Saysing it's still mergeing"): the turn stands at
        # a card, so it works in no folder - and that card is drawn only once the pressed one is over, so each waited for the other for good.
        # Whichever wait it stands in: a card its call raised (hold), or a line held for his press (wait)
        if at:
            from . import verdicts
            verdicts.after_turn(*at)
        yield heard
    finally:
        with _LOCK:
            _N[0] -= 1
            for k in ks:
                if (me := (at[0], int(at[1]), gone)) in (ws := _HELD.get(k, [])): ws.remove(me)
                if not ws: _HELD.pop(k, None)
        for k, r in zip(ks, rids):
            if _mine(*at, k): continue                              # ...another waiter of the same call stands there still (the hook and the ACP gate)
            try: (cardrow.answer if heard[0] else cardrow.gone)(*at, r)
            except Exception as e:
                from loguru import logger; logger.warning(f'presswait: the end of the wait at {k} was not written on its card - {e}')
def holding(rid=None, at=None, row=...) -> bool:
    """Does a call wait right now at card `rid` of task `at` (store, tid) - at any card of it, where none is named? Its press is then that
    call's answer, and nobody is woken for it. READ OFF THE ROW (cardrow.holding) - and a row whose waiters' turns have all ended is written
    gone here, not at their next look (the stand-in eval, 2026-12-02: his line came in the half second between, and went to a call nobody
    read). `at` None: wherever this process's waiters at `rid` stand (the tests' reach)."""
    from . import cardrow, chatlog
    if at is None:
        with _LOCK: ats = {(id(s), t): (s, t) for s, t, _g in _HELD.get(cardrow.key(rid), ())} if rid else {}
        return any(holding(rid, a) for a in ats.values())
    store, tid = at[0], int(at[1])
    # ...and a card its call is still raising is one it waits at: its row a beat behind its review, his line typed in that beat was steered in
    # beside the answer that said it (the hand-over race, 2026-12-29)
    if rid is None and chatlog.raising(store, tid): return True
    for r in [rid] if rid else [r['Key'] for r in store._rows("SELECT Key FROM chatlog WHERE TaskId=? AND Kind='card' AND Held=? AND Boot=?", (tid, cardrow.WAITS, cardrow.BOOT[0]))]:
        if not cardrow.holding(store, tid, r, row): continue
        if (gs := _mine(store, tid, cardrow.key(r))) and not any(_on(g) for g in gs): cardrow.gone(store, tid, r); continue
        return True
    return False


def left(store, tid, rid) -> bool:
    """Did the call that waited at card `rid` as his press began end while the act ran - its row gone, not answered? What came of the press is then
    nobody's answer, and its agent is woken with it as for any press no call waits on (the loop review, 2026-12-27: a post went out, its session
    ended in those seconds, and nobody was told)."""
    from . import cardrow
    return not holding(rid, (store, tid)) and cardrow.held(store, tid, rid) == cardrow.GONE


# A HELD CALL IS WOKEN BY WHAT SETTLES ITS CARD, NEVER LOOKS FOR IT (the owner, 2026-12-10: "no duplicate code or dumb design looping, calling
# things not needed"; a call can wait at its card for hours, twenty at once, and each read its task's whole card line twice a second): his
# press, his no, his line, a card set aside or taken back and its turn's end each say the task changed where they are written (store._poke
# 'task-changed', the page's own wake-up) - that is `moved`. A slower fallback checks for changes from other processes. Between checks
# each beat (SETTLE_EVERY) it asks only whether its own turn is still on, which is its session's to know and written nowhere.
_MOVE, _MOVES = threading.Condition(), {}                 # (store id, task id) -> how often it moved; '*': no task named
def moved(store=None, tid=None, landed: bool = True) -> None:
    """Task `tid` of `store` changed: every call held on it looks again - every held call, where no task is named. `landed` False: said from
    inside a transaction, so the look it wakes may not see the write yet - it is said once more a beat later, where a call waits at all."""
    k = (id(store), int(tid)) if store is not None and str(tid or '').isdigit() else '*'
    with _MOVE:
        _MOVES[k] = _MOVES.get(k, 0) + 1; _MOVE.notify_all()
        again = not landed and _N[0] > 0
    if again: t = threading.Timer(SETTLE_EVERY, moved, (store, tid)); t.daemon = True; t.start()
def _mark(at) -> tuple:
    "Where the task a call is held on stands (`at`: store, task id - None: a call no task is known for, woken by any): what `moved` changes."
    return (_MOVES.get((id(at[0]), int(at[1])), 0), _MOVES.get('*', 0)) if at else sum(_MOVES.values())
def _until_moved(at, was, gone=None, end=None, also=None) -> bool:
    "Wait until the task `at` has moved past mark `was`, or `also()` says so: True - False once the wait is over (its turn gone, shutdown, `end` past)."
    from .workerstate import STOP
    on = lambda: _mark(at) != was or bool(also and also())
    # Another process can settle a review in the same SQLite file without notifying
    # this process's condition. Recheck the actual row periodically, never assume approval.
    recheck = time.monotonic() + RECHECK_SECONDS
    while True:
        with _MOVE:
            if on() or _MOVE.wait(SETTLE_EVERY) and on(): return True
        if STOP.is_set() or (gone and gone()) or (end is not None and time.time() > end): return False
        if at and time.monotonic() >= recheck: return True


def approved_row(store, tid, rid, token):
    """A fast caller can wake before decide_review commits. Never dispatch on release alone."""
    import json
    end = time.time() + 15
    while True:
        was = _mark((store, tid))
        row = store.get_review(rid) or {}
        if row.get('TaskId') != tid: return None
        if row.get('Status') not in ('pending', 'held'):
            receipt = json.loads(row.get('FinalText') or '{}')
            return row if (row.get('Status') == 'approved' and receipt.get('wait') == token
                           and receipt.get('result', {}).get('execution') == 'released') else None
        if time.time() >= end or not _until_moved((store, tid), was, end=end): return None


def _leave(token, w):
    """Called under _LOCK, including when a timeout races release."""
    w['n'] -= 1
    if not w['n']:
        w['live'] = False
        if _W.get(str(token)) is w: _W.pop(str(token), None)


def wait(token: str, timeout: float = None, gone=None, *, approval=None) -> tuple:
    """(answer, said): APPROVED or DISMISSED with his words, or (None, '') when the wait ended with no press (timeout, shutdown) - the card
    then stays, and his press runs the step later (perform). `gone()` true ends it the same way: the call's session or turn is over. Its
    card set aside (the chat moved past it) is DISMISSED with why - never his no, and never a wait nothing will end.
    TWO WAITERS ON ONE TOKEN (the hook and the ACP gate holding one call) both hear his press: the token stays live while either waits."""
    timeout = capped(timeout)
    with _LOCK:
        w = _W.get(str(token))
        if w is None or not w['live']: return None, ''
        w['n'] += 1
    from . import gatewayhealth
    gatewayhealth.safe(gatewayhealth.waited)
    c = w.get('at'); at = c and c[:2]
    try:
        with _waiter(at, [c[2]] if c else [], gone) as heard:
            end, marked = None if timeout is None else time.time() + timeout, not c
            while not w['ev'].is_set():
                was, marked = _mark(at), marked or _marked(*c)
                why = _passed(c)
                if why or not _until_moved(at, was, gone, end, w['ev'].is_set):
                    # Retire the last waiter under the same lock that accepts a press.
                    # If the press won, consume its answer even when the session just ended.
                    with _LOCK:
                        if w['ev'].is_set(): break
                        _leave(token, w)
                        w = None
                    if why:
                        from .agenttools import with_news
                        heard[0] = True; return DISMISSED, with_news(*at, why)
                    return None, ''
            heard[0] = True
            if approval is not None and w.get('review'):
                approval.append(w['review'])
            return w['answer'], w['said']
    finally:
        if w is not None:
            with _LOCK: _leave(token, w)


def release(token, answer: str, said: str = '', *, review=None) -> bool:
    "His press on the card: True when a call was waiting on it and now has his answer - else the card is deferred and its press runs the act."
    w = _W.get(str(token or '')) or {}
    if (at := w.get('at')) and (gs := _mine(*at[:2], f'r:{at[2]}')) and not any(map(_on, gs)): return False      # ...its caller left since its last look
    with _LOCK:
        w = _W.get(str(token or ''))
        if not w or not w['live'] or w['ev'].is_set(): return False        # ...nobody waits now: the card is deferred
        w['answer'], w['said'], w['review'] = answer, said, review
        w['ev'].set()
    with _MOVE: _MOVE.notify_all()                                  # ...the call waiting on it looks up now (_until_moved's `also`)
    return True


# A CARD THE AGENT RAISED HOLDS IT AT THE CALL TOO (the owner, 2026-12-01: "for action cards or approval cards it can hold up writing until
# that's clear then move on"): a call that put a card to him - an email, a post, an act, his step on a page, a questions card - waits here until
# every card it raised is settled, however: pressed and done or failed, dismissed, set aside because the chat moved past it, withdrawn. What
# came of it is read from the store (`settled`), so there is no second road that has to remember to let it go.
# ...WHAT ONE CALL RAISED, AS THE STORE FILED IT (store.add_review): a card some other road raised on the task while the call ran - a reply
# owed to a mail that came in - is not the call's to wait on. Its row reads waits from that filing (cardrow.raised), so a press that lands
# before the call's own hold begins is still that call's answer; a call over without having waited leaves it gone (agenttools._in_line)
RAISED = contextvars.ContextVar('presswait_raised', default=None)
class Raised(list):
    "The cards one call raised; `over` once it returned - a thread it left behind (a call past its deadline) raises for nobody's wait."
    over, waits = False, True          # `waits`: the call has a turn at work to wait in - else its cards are ones no call waits at, from their filing
def raised(rid) -> bool:
    "Card `rid` raised inside a call (RAISED): kept for that call, which waits at it. -> does a call wait at it - None: no call raised it."
    if (got := RAISED.get()) is None or not rid or getattr(got, 'over', False): return None
    got.append(rid if isinstance(rid, str) else int(rid))
    return getattr(got, 'waits', True)
def land(store, tid) -> str:
    "The key the landing question of task `tid` is held at - its card's own row key (chatlog._land_row): a card with no review row."
    from . import landing
    p = landing.record(store, tid).get('proposal') or {}
    return f"land:{p.get('first') or p.get('at') or ''}"
SETTLE_EVERY = 0.5               # seconds between a held call's looks at whether its own turn is still on - all it does while it waits
RECHECK_SECONDS = 30
HOLD_MAX = None                  # seconds a card call is held at most - none: his press may come days later (the tests cap it, conftest)
def capped(timeout):
    "Every wait for his press, a held call's or a tool's: as asked, no longer than HOLD_MAX where one is set (the tests' safety net only)."
    return timeout if HOLD_MAX is None else HOLD_MAX if timeout is None else min(timeout, HOLD_MAX)


def hold(rids, settled, gone=None, timeout: float = None, at=None) -> bool:
    """Wait while the cards `rids` of task `at` (store, task id) stand: True once `settled()` says every one of them is, False when the wait
    ended first (`gone()`: the call's session is over; `timeout`; shutdown) - the cards then stay, and his press wakes the agent once, as for
    any card no call waits on. `rids` empty: a call behind another's card (agenttools.in_line), which waits at none of its own."""
    from . import gatewayhealth
    from .workerstate import STOP
    rids = [r if isinstance(r, str) else int(r) for r in rids]
    with _waiter(at, rids, gone) as heard:
        timeout = capped(timeout)
        end, todo = None if timeout is None else time.time() + timeout, list(rids) if at else []
        while True:
            was = _mark(at)                                        # ...read before the look: a move during it is never missed
            todo = [r for r in todo if not _marked(*at, r)]
            if settled(): heard[0] = True; return True
            if end is not None and time.time() > end:
                from loguru import logger; logger.warning(f'presswait: the hold on cards {rids} ran out after {timeout:.0f}s')
                return False
            if STOP.is_set() or (gone and gone()): return False
            gatewayhealth.safe(gatewayhealth.waited)
            _until_moved(at, was, gone, end if not todo else min(end or 1e18, time.time() + SETTLE_EVERY / 10))
