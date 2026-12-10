"""Check-backs: the general agent schedules its own follow-up on the same task (the owner, 2026-11-05, from the open-source assistants' cron:
a payment that should clear, a reply expected by a date, a form that takes a day).

The agent names WHEN and WHAT to verify - `taskuary --check-back` or the check_back tool. It rides on the task (CheckBackAt / CheckBackWhat), one at a time, and comes due on the reminders' own clock (remind.tick: on
start, every sync, the five-minute sweep) - no daemon of its own. When it is due the SAME task's agent is handed one short Taskuary line as
its next turn (general.BRIEF_ACTOR, as a passed-in mail is): queued behind a turn at work, an idled-out agent brought back as the same run.
Nothing else moves: the task stays where it is in Tasks, nothing is sent, nobody's phone is written to; a task marked done since comes back for it (reopen), one let go has none.
"""
from datetime import datetime
from .say import said as _said            # a failure written to the chat is said in his words (say.py)
from loguru import logger
from . import turnend

CLOSED = ('done', 'dropped')
WHAT_CHARS = 300
TURN = "TASKUARY: the check-back you set on this task is due - {what}."


def _stamp(at: datetime = None) -> str: return f"{at or datetime.now():%Y-%m-%d %H:%M:%S}"


def of_task(task) -> dict | None:
    "{'at', 'what'} of the check-back waiting on the task, or None."
    t = task or {}
    return {'at': t['CheckBackAt'], 'what': t.get('CheckBackWhat') or ''} if t.get('CheckBackAt') and t.get('Status') != 'dropped' else None


def set_check(store, tid: int, when, what, actor: str = 'agent') -> dict:
    """Schedule it - `when` read as Remind me reads a day ('tomorrow 9am', 'in 2 days', '2026-11-12', 'in 3 hours'). A new one replaces the
    one waiting. Raises ValueError, said to the agent, for a time it cannot read, one gone, no `what`, or a closed task."""
    from . import remind
    from .redact import secrets as scrub
    t = store.get_task(int(tid))
    if not t: raise ValueError('no such task')
    if t.get('Status') in CLOSED: raise ValueError('this task is closed - a check-back would wake nobody')
    w = ' '.join(str(what or '').split())[:WHAT_CHARS]
    if not w: raise ValueError('say what to verify - "the refund cleared on the card", "Erin Blake answered the invite"')
    if scrub(w) != w: raise ValueError('the note carries something secret - say what to check, not the login')
    at = remind.parse(when)
    if not at: raise ValueError('say when to check back - "tomorrow 9am", "in 2 days", "2026-11-12"')
    # THE SAME ONE SET AGAIN IS ALREADY SET (a recorded walk, 2026-11-17: three lines on the task for one wait). Nothing changes and nothing
    # is said; the audit row stays, and the agent is told it stands
    if (str(t.get('CheckBackAt') or ''), t.get('CheckBackWhat') or '') == (at, w):
        store.audit('task', int(tid), 'check_back', actor, detail={'at': at, 'what': w, 'same': True})
        return {'ok': True, 'at': at, 'when': remind.when(at), 'what': w, 'already': 'this check-back was already set - nothing changed; go on'}
    store.update_task(int(tid), {'CheckBackAt': at, 'CheckBackWhat': w}, actor)
    store.audit('task', int(tid), 'check_back', actor, detail={'at': at, 'what': w, 'replaced': t.get('CheckBackAt') or None})
    # ...said on the task, so the owner sees what will wake it and when - a line, no button (the owner rules the UI)
    store.add_comment(int(tid), actor, 'agent', f"The agent will check back {remind.when(at)}: {w}")
    return {'ok': True, 'at': at, 'when': remind.when(at), 'what': w}


def cancel(store, tid: int, actor: str = 'owner') -> dict:
    "The owner's × on the task's check-back chip: nothing wakes the agent then. Said once on the task; a task with none is left alone."
    t = store.get_task(int(tid))
    if not t: raise ValueError('no such task')
    if not t.get('CheckBackAt'): return {'ok': True, 'cancelled': False}
    store.update_task(int(tid), {'CheckBackAt': '', 'CheckBackWhat': ''}, actor)
    store.audit('task', int(tid), 'check_back_cancelled', actor, detail={'at': t['CheckBackAt'], 'what': t.get('CheckBackWhat') or ''})
    return {'ok': True, 'cancelled': True}


def due(store, now: datetime = None, spawn=None) -> int:
    """Each check-back come due, handed to its task's agent once - run with the reminders (remind.tick). With every agent slot full it waits for
    the next tick rather than being dropped. `spawn` runs the hand-off (a thread by default: the clock never waits on a model)."""
    from . import brainroute, general, ingest
    n = 0
    for t in store._rows("SELECT TaskId, Status, Kind, CheckBackWhat FROM task WHERE IFNULL(CheckBackAt,'')<>'' AND CheckBackAt<=?", (_stamp(now),)):
        tid = t['TaskId']
        if t.get('Status') == 'dropped':
            store.update_task(tid, {'CheckBackAt': '', 'CheckBackWhat': ''}, 'assistant'); continue
        if general.handles(t) and not general.session_for(tid) and not general.idled(tid, store) and not ingest.has_room(store): continue
        if brainroute.auto_held(store): continue           # past the day's ceiling for what nobody asked for: due again tomorrow
        # ...AND NEVER WHILE A CARD OF THE TASK WAITS FOR HIS PRESS (the owner, 2026-11-26: nothing of the agent's comes after a card until he has
        # approved or denied it): due again at the next tick, and spoken once nothing waits
        from . import cardqueue
        if not cardqueue.row_over(store, tid): continue
        store.update_task(tid, {'CheckBackAt': '', 'CheckBackWhat': ''}, 'assistant')        # cleared first: it speaks once
        # ...A TASK MARKED DONE SINCE COMES BACK FOR IT (the owner, 2026-11-20): through the one reopen, on the rail with the turn that checks
        if t.get('Status') == 'done': general.reopen(store, tid, 'router', 'check_back', {'what': t.get('CheckBackWhat') or ''})
        (spawn or ingest._spawn)(fire, store, tid, t.get('CheckBackWhat') or 'what you said you would verify')
        n += 1
    return n


def fire(store, tid: int, what: str):
    """The agent's next turn: the live session's (queued behind its turn - GeneralSession._take), else the task's conversation carried on - a
    coding agent's by the one road Taskuary's words to it take (general.to_agent), as a mail on its task goes."""
    from . import general
    turn = TURN.format(what=what)
    try:
        if not general.handles(store.get_task(int(tid)) or {}): return general.to_agent(store, tid, turn, 'router', event=True)
        ses = general.session_for(tid)
        if ses: return ses.send_prompt(turn, brief=True)
        turnend.start(store, tid)
        try: return general.start_session(store, tid, actor='router').send_prompt(turn, brief=True)
        finally: turnend.unstart(store, tid)
    except general.Stopped: pass
    except Exception as e:
        logger.warning(f'check-back on task {tid} not handed to its agent: {e}')
        store.add_comment(tid, 'router', 'agent', f"The check-back could not wake the agent: {_said(e)} - {general.CARRY_ON}.")
