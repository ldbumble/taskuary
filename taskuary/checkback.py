"""Check-backs: the general agent schedules its own follow-up on the same task (the owner, 2026-11-05, from the open-source assistants' cron:
a payment that should clear, a reply expected by a date, a form that takes a day).

The agent names WHEN and WHAT to verify - `taskuary --check-back` or the check_back tool. It rides on the task (CheckBackAt / CheckBackWhat), one at a time, and comes due on the reminders' own clock (remind.tick: on
start, every sync, the five-minute sweep) - no daemon of its own. When it is due the SAME task's agent is handed one short Taskuary line as
its next turn (general.BRIEF_ACTOR, as a passed-in mail is): queued behind a turn at work, an idled-out agent brought back as the same run.
Nothing else moves: the task stays where it is in Tasks, nothing is sent, nobody's phone is written to; one let go has none.

ON A TASK MARKED DONE THE CHECK RUNS OUT OF SIGHT (the owner, 2026-12-29: five closed tasks were back on his list at 10:00, and yet "mark done should
not close a check back automatically if there is something important"): the task is off his list while its agent looks (quiet), and at the turn's end
it is closed again (settled) - shown once to read where the check found something, not at all where nothing is new - unless something waits on him.
A restart is no reason to see it either ("not just because we restarted it"): a check it cut is closed again and due again (recover).

EVERY ONE COMES DUE, ONCE (design review 2026-12-13, item 4 - rule 3, durable delivery): a task's checks are its schedule, one row per reason -
the agent's own ('agent', one at a time) and each open promise's day ('o<OwedId>', owed._keep, gone once it is delivered). The task's
CheckBackAt / CheckBackWhat are the earliest of them, what its chip says. A due one is claimed by task, reason and time - a reschedule in
between wins - and retired only once the agent's road took its turn; a hand-off that failed is due again at the next tick, and a claim a stopped
app left is read first (its turn already queued) before it is handed over again. A check firing never keeps a promise: only evidence does.
"""
import json, os, time
from datetime import datetime
from loguru import logger

TURN = "TASKUARY: the check-back you set on this task is due - {what}."


AGENT = 'agent'                                     # the reason of the check its agent set itself; a promise's is 'o<OwedId>'
BOOT = f'{os.getpid()}.{time.time_ns()}'            # this run of the app: a claim of another run is one a stop left, its outcome unknown


def _stamp(at: datetime = None) -> str: return f"{at or datetime.now():%Y-%m-%d %H:%M:%S}"


def _table(store):
    if getattr(store, '_checkback_ok', None) is not store.cx:
        with store.lock:
            store.cx.execute('CREATE TABLE IF NOT EXISTS checkback (TaskId INTEGER, Reason TEXT, At TEXT, What TEXT, Claim TEXT, PRIMARY KEY (TaskId, Reason))')
            store.cx.commit()
        store._checkback_ok = store.cx
    # ...a check-back written on a task with no schedule (one set before it was kept) is its agent's own
    store._exec("INSERT OR IGNORE INTO checkback (TaskId, Reason, At, What) SELECT TaskId, ?, CheckBackAt, IFNULL(CheckBackWhat, '') FROM task t "
                "WHERE IFNULL(CheckBackAt, '')<>'' AND NOT EXISTS (SELECT 1 FROM checkback c WHERE c.TaskId=t.TaskId)", (AGENT,))


def _n(store, q: str, p: tuple) -> int:
    "A write, and how many rows it changed - 0 is a claim lost or a retire overtaken."
    with store.lock:
        n = store.cx.execute(q, p).rowcount; store.cx.commit()
    return n


def _sync(store, tid: int, actor: str = 'assistant') -> None:
    "The task's CheckBackAt / CheckBackWhat: the earliest of its schedule, or none."
    first, t = store._one('SELECT At, What FROM checkback WHERE TaskId=? ORDER BY At, Reason LIMIT 1', (int(tid),)) or {}, store.get_task(int(tid)) or {}
    if t and (str(t.get('CheckBackAt') or ''), t.get('CheckBackWhat') or '') != (first.get('At') or '', first.get('What') or ''):
        store.update_task(int(tid), {'CheckBackAt': first.get('At') or '', 'CheckBackWhat': first.get('What') or ''}, actor)


def drop(store, tid: int, reason: str) -> None:
    "One reason's check off the task's schedule (a promise delivered or put down: owed._close); the next one is what the task says."
    _table(store)
    if _n(store, 'DELETE FROM checkback WHERE TaskId=? AND Reason=?', (int(tid), reason)): _sync(store, tid)


def of_task(task) -> dict | None:
    "{'at', 'what'} of the check-back waiting on the task, or None."
    t = task or {}
    return {'at': t['CheckBackAt'], 'what': t.get('CheckBackWhat') or ''} if t.get('CheckBackAt') and t.get('Status') != 'dropped' else None


def set_check(store, tid: int, when, what, actor: str = 'agent', reason: str = AGENT) -> dict:
    """Schedule it - `when` read as Remind me reads a day ('tomorrow 9am', 'in 2 days', '2026-11-12', 'in 3 hours'). A new one replaces the
    one of its `reason` (the agent's own, or a promise's day); the others stand. Raises ValueError, said to the agent, for a time it cannot
    read, one gone, no `what`, or a task let go - one done takes it, and comes back for it (due)."""
    from . import remind
    from .redact import secrets as scrub
    t = store.get_task(int(tid))
    if not t: raise ValueError('no such task')
    if t.get('Status') == 'dropped': raise ValueError('this task was let go - a check-back would wake nobody')
    w = ' '.join(str(what or '').split())
    if not w: raise ValueError('say what to verify - "the refund cleared on the card", "Erin Blake answered the invite"')
    if scrub(w) != w: raise ValueError('the note carries something secret - say what to check, not the login')
    at = remind.parse(when)
    if not at: raise ValueError('say when to check back - "tomorrow 9am", "in 2 days", "2026-11-12"')
    # THE SAME ONE SET AGAIN IS ALREADY SET (a recorded walk, 2026-11-17: three lines on the task for one wait). Nothing changes and nothing
    # is said; the audit row stays, and the agent is told it stands
    _table(store)
    was = store._one('SELECT At, What FROM checkback WHERE TaskId=? AND Reason=?', (int(tid), reason)) or {}
    if (was.get('At'), was.get('What')) == (at, w):
        store.audit('task', int(tid), 'check_back', actor, detail={'at': at, 'what': w, 'same': True})
        return {'ok': True, 'at': at, 'when': remind.when(at), 'what': w, 'already': 'this check-back was already set - nothing changed; go on'}
    store._exec('INSERT OR REPLACE INTO checkback (TaskId, Reason, At, What, Claim) VALUES (?,?,?,?,NULL)', (int(tid), reason, at, w))
    _sync(store, tid, actor)
    store.audit('task', int(tid), 'check_back', actor, detail={'at': at, 'what': w, 'replaced': was.get('At')})
    # ...said on the task, so the owner sees what will wake it and when - a line, no button (the owner rules the UI)
    store.add_comment(int(tid), actor, 'agent', f"The agent will check back {remind.when(at)}: {w}")
    return {'ok': True, 'at': at, 'when': remind.when(at), 'what': w}


def cancel(store, tid: int, actor: str = 'owner') -> dict:
    """The owner's × on the task's check-back chip: the one it shows wakes nobody then, and the next of the schedule is what it says. Said once
    on the task; a task with none is left alone."""
    t = store.get_task(int(tid))
    if not t: raise ValueError('no such task')
    _table(store)
    if not t.get('CheckBackAt'): return {'ok': True, 'cancelled': False}
    store._exec('DELETE FROM checkback WHERE TaskId=? AND Reason=(SELECT Reason FROM checkback WHERE TaskId=? ORDER BY At, Reason LIMIT 1)', (int(tid), int(tid)))
    _sync(store, tid, actor)
    store.audit('task', int(tid), 'check_back_cancelled', actor, detail={'at': t['CheckBackAt'], 'what': t.get('CheckBackWhat') or ''})
    return {'ok': True, 'cancelled': True}


def held(store, task) -> str:
    "Why the check-back due on `task` has not come: the day's ceiling for what starts by itself (brainroute.auto_held) - what its chip says; '' where nothing holds it so."
    from . import brainroute
    at = (of_task(task) or {}).get('at')
    return brainroute.auto_held(store) if at and at <= _stamp() else ''


def may_speak(store, tid) -> bool:
    """May an event Taskuary itself brings - a check-back come due, GitHub's checks in - reach the task's agent now? Not past the day's ceiling for what
    nobody asked for, and never while a card of his or its agent's question to him waits (locked rules 3 and 4): it would be read as his answer."""
    from . import brainroute, cardqueue, taskstate
    return not brainroute.auto_held(store) and cardqueue.row_over(store, tid) and not taskstate.standing(store, tid).get('ask')


def due(store, now: datetime = None, spawn=None) -> int:
    """Each check-back come due, handed to its task's agent once - run with the reminders (remind.tick), the earliest of a task's at a tick.
    With every agent slot full its turn is queued by the road every start takes (general.to_agent), never by a rule of its own here. `spawn`
    runs the hand-off (a thread by default: the clock never waits on a model)."""
    from . import general, ingest
    _table(store)
    n, seen = 0, set()
    for c in store._rows('SELECT c.*, t.Status, t.CheckBackAt Shown FROM checkback c LEFT JOIN task t ON t.TaskId=c.TaskId WHERE c.At<=? '
                         'ORDER BY c.At, c.Reason', (_stamp(now),)):
        tid = c['TaskId']
        if tid in seen: continue
        seen.add(tid)
        if str(c['Claim'] or '').startswith(BOOT + ' '): continue      # ...its hand-off is under way in this run
        # ...a task let go has none - nor one whose check was taken off it outside the schedule (Let it go, then opened again)
        if c.get('Status') in (None, 'dropped') or not c.get('Shown'):
            store._exec('DELETE FROM checkback WHERE TaskId=?', (tid,)); _sync(store, tid); continue
        # ...AND NEVER WHILE A CARD OF THE TASK WAITS FOR HIS PRESS (the owner, 2026-11-26: nothing of the agent's comes after a card until he has
        # approved or denied it): due again at the next tick, and spoken once nothing waits
        if not may_speak(store, tid): continue
        # ...CLAIMED AS IT WAS READ: a reschedule since (its time, its words) is the check now, and this one is not taken
        key, what = (tid, c['Reason'], c['At'], f'{BOOT} {_stamp()}'), c.get('What') or 'what you said you would verify'
        if not _n(store, 'UPDATE checkback SET Claim=? WHERE TaskId=? AND Reason=? AND At=? AND What=? AND Claim IS ?',
                           (key[3], tid, c['Reason'], c['At'], c['What'], c['Claim'])): continue
        # ...one a stopped app left claimed is read first: its turn already queued is taken, never handed over twice
        if c['Claim'] and TURN.format(what=what) in str((store.get_dispatch(tid) or {}).get('Brief') or ''): _retire(store, key); continue
        # ...a task marked done since is opened for the turn that checks, out of his sight (quiet)
        if c['Status'] == 'done':
            mark(store, tid, {'at': _stamp(), 'what': what, 'key': key, 'n': (marks(store).get(tid) or {}).get('n', 0) + 1})
            general.reopen(store, tid, 'router', 'check_back', {'what': c.get('What') or ''})
        try: (spawn or ingest._spawn)(_hand, store, tid, what, key)
        except Exception as e: _release(store, key, e); continue
        n += 1
    return n


QUIET = 'checkback_quiet'        # task -> its check under way on a task he had closed: kept in the store, so a restart in the middle knows it was closed


def marks(store) -> dict:
    if getattr(store, '_quiet_of', None) is not store.cx:
        store._quiet = {int(k): v for k, v in json.loads(store.get_setting(QUIET) or '{}').items()}
        store._quiet_of = store.cx
    return store._quiet


def mark(store, tid: int, q: dict = None) -> None:
    "Keep the task's quiet check, or let it go (no `q`)."
    m = marks(store)
    if q is None and tid not in m: return
    store._quiet = {k: v for k, v in m.items() if k != tid} | ({tid: q} if q else {})
    store.set_setting(QUIET, json.dumps(store._quiet), 'assistant')


def recover(store) -> int:
    """As the app comes up: a quiet check the stop cut short leaves its task closed as he left it, and is due again - once. Cut a second time, or
    with something on him, the task stays open in sight: the check is not lost."""
    from . import concierge, taskstate, terminal, workflows
    n = 0
    for tid, q in list(marks(store).items()):
        if q.get('cut'): continue
        t = store.get_task(tid) or {}
        if t.get('Status') in (None, 'done', 'dropped') or q['n'] > 1 or taskstate.owes_him(store, tid) or workflows.his_words(store, tid, q['at']):
            mark(store, tid); continue
        _table(store)
        _, reason, at, _ = q['key']
        # ...one set since for the same reason stands: the agent had looked, and named its next
        store._exec('INSERT OR IGNORE INTO checkback (TaskId, Reason, At, What) VALUES (?,?,?,?)', (tid, reason, at, q['what']))
        store.tag_task(tid, terminal.INTERRUPTED, False)
        concierge.close_task(store, tid, 'router', save=False); _sync(store, tid)
        mark(store, tid, {**q, 'cut': True}); n += 1
    return n


def quiet(store, tid) -> bool:
    "Is a check of a task he closed under way, with nothing on him - so his list leaves it out? A check that stopped anywhere is in sight again."
    from . import taskstate, workflows
    if not (q := marks(store).get(tid)) or q.get('cut'): return False
    if taskstate.owes_him(store, tid) or workflows.his_words(store, tid, q['at']): return False
    if q.get('ended') or taskstate.at_work(store, tid) or store.get_dispatch(tid): return True
    return bool(store._one('SELECT 1 FROM checkback WHERE TaskId=? AND Reason=? AND At=? AND Claim=?', tuple(q['key'])))      # ...still being handed over


FOUND, NOTHING = 'Its check-back found: ', 'Its check-back found nothing new'
def news(store, what: str, said: str, known: str = '') -> str:
    "What the check found that he would want to know, in one sentence - '' for nothing new, which what the task already said as he closed it (`known`) is. With no model to ask, its agent's own words."
    from . import shipped
    from .llm import ask_json, build_llm
    from .terminal import fence
    if not (b := build_llm(store, job='judge')): return said
    v = ask_json(b, shipped.prompt('check-back-result'), f'THE CHECK: {fence(what)}\nWHAT THE TASK SAID WHEN THEY CLOSED IT: {fence(known)}\nWHAT THE AGENT SAID: {fence(said[:6000])}',
                 want={'type': 'object', 'properties': {'news': {'type': 'boolean'}, 'found': {'type': 'string'}}, 'required': ['news', 'found']}, need=('news',)).data
    if not isinstance(v, dict) or not isinstance(v.get('news'), bool): return said
    return str(v.get('found') or said) if v['news'] else ''


def settled(store, tid: int, said: str, failed: bool = False) -> None:
    """The turn of a quiet check ended: the task he had closed is closed again. It stays open where the turn failed, where a card, a question or more
    work of its agent stands, or where he wrote on it meanwhile. Items left unticked do not hold it: he closed the task over them."""
    from . import concierge, funnel, taskstate, workflows
    if not (q := marks(store).get(tid)) or q.get('cut'): return
    q['ended'] = True
    try:
        if failed: return
        for _ in range(20):                                  # ...the turn that ended may still be letting go of its session
            if not taskstate.at_work(store, tid): break
            time.sleep(0.5)
        def free():
            st = taskstate.standing(store, tid)
            return not (st['closed'] or taskstate.at_work(store, tid) or store.get_dispatch(tid) or st['waits_on'] in ('you', 'agent') and not st['left']
                        or workflows.his_words(store, tid, q['at'])
                        # ...a card he pressed on the way brought it back to him: it is his to close
                        or store._one("SELECT 1 FROM review WHERE TaskId=? AND DecidedBy IN ('owner','you') AND replace(DecidedAt,'T',' ')>=?", (tid, q['at'])))
        if not free(): return
        # ...his own merge, written on the task as it closed, came back as what its check found (his live task, 2026-12-29)
        known = '\n'.join(str(c.get('Body') or '')[:600] for c in (store.list_comments(tid) or []) if str(c.get('CreatedAt') or '').replace('T', ' ') < q['at'])[-4000:]
        found = ' '.join(str(news(store, q['what'], said, known) or '').split())[:600]
        with store.one_write():
            if not free(): return
            store.add_comment(tid, 'router', 'agent', f'{FOUND}{found}' if found else f'{NOTHING}.')
            concierge.close_task(store, tid, 'router', save=False, read=not found)
    except Exception as e: logger.warning(f'task {tid}: its check-back was not settled, the task stays open - {e}')
    finally: mark(store, tid); funnel.invalidate()


def _retire(store, key) -> None:
    "Its turn taken: off the schedule, unless it was set again meanwhile - and the next one is what the task says."
    store._exec('DELETE FROM checkback WHERE TaskId=? AND Reason=? AND At=? AND Claim=?', key); _sync(store, key[0])
def _release(store, key, e) -> None:
    mark(store, key[0])
    logger.warning(f'task {key[0]}: the check-back was not handed to its agent, due again at the next tick - {e}')
    store._exec('UPDATE checkback SET Claim=NULL WHERE TaskId=? AND Reason=? AND At=? AND Claim=?', key)


def _hand(store, tid: int, what: str, key) -> None:
    "One due check handed over (fire): retired once the agent's road took it, else due again at the next tick."
    # ...still this claim as its thread starts: one he cancelled, or the agent set anew, since it was claimed wakes nobody
    if not store._one('SELECT 1 FROM checkback WHERE TaskId=? AND Reason=? AND At=? AND Claim=?', key): return
    try: how = fire(store, tid, what)
    except Exception as e: return _release(store, key, e)
    if how == 'failed': return _release(store, key, 'its start failed')
    if not how: mark(store, tid)              # ...no agent could take it: said on the task, in sight
    _retire(store, key)
    store.audit('task', tid, 'check_back_handed', 'assistant', detail={'reason': key[1], 'at': key[2], 'how': how})


def fire(store, tid: int, what: str):
    """The agent's next turn, by the one road Taskuary's words to it take (general.to_agent), as a mail on its task goes: told, queued behind
    the turn at work, or its conversation carried on."""
    from . import general
    how = general.event_in(store, tid, TURN.format(what=what), wait=True, start=True)        # ...on its own thread (due): through once its turn is handed over
    if not how: general.nobody(store, tid, f'The check-back came due and no agent could take it: {what}', 'router', 'its check-back is due')
    return how
