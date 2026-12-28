"""WAIT FOR A STATE, never for a guess of how long it takes: `until(cond)` returns cond's first truthy answer the moment it holds, and
cond's last answer when the budget runs out (so the assert after it shows what was seen). The budget is only how long a slow runner may
take - CI's macOS and Windows above all - so it costs nothing on a fast machine, and stays under CI's faulthandler_timeout=120.

    from tests.waiting import until
    assert until(lambda: s.get_task(tid)['Status'] == 'done')
"""
import os
import time

SLACK = 3 if os.environ.get('CI') else 1


def until(cond, secs: float = 10, step: float = 0.02):
    end = time.monotonic() + min(secs * SLACK, 90)
    while time.monotonic() < end:
        if (got := cond()): return got
        time.sleep(step)
    return cond()


def stays(cond, secs: float = 0.3, step: float = 0.02) -> bool:
    """For a NEGATIVE: cond holds throughout `secs` (nothing happened that should not). A bounded look, not a wait for a state - the one
    place a fixed window is the point."""
    end = time.monotonic() + secs
    while time.monotonic() < end:
        if not cond(): return False
        time.sleep(step)
    return bool(cond())


def next_second():
    "A stamp is a whole second: what comes after this is stamped in a later one. Waits for the clock's own tick, never a fixed 1.1 s."
    t = time.time(); until(lambda: time.time() >= int(t) + 1.05)


def no_leftovers():
    """At a test's end: the agents its presses woke on their own threads are done starting, and none stays in the app's table - one that came up in
    the next test held that test's task by its number, and what it recorded was refused (the full run, 2026-12-28)."""
    import re, threading
    from taskuary import terminal
    on = lambda: any(re.match(r'(follow-up|signin|told|keep)-(\d|sess)|.*_continue', x.name) for x in threading.enumerate())      # ...a sign-in's end, then the turn it wakes
    until(lambda: not on())
    terminal.SESSIONS.clear()
