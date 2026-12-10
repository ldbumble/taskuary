"""EVERY MOVE ANSWERS AT ONCE (the owner, 2026-12-10: "next and back buttons on tasks still takes a good 5 seconds", "hitting done should be
instant as well, basically like hitting next..", "everything has to feel snappy and instant"). Next, Back, Done and a row click through the
real routes on the count tests' desk (400+ tasks, thousands of mail, 2,400+ rail rows), with agents writing on threads the whole time: each
answers in under 150 ms at the median and 300 at worst, and none of them builds the rail - the page reads it behind the answer. Done on a
task whose agent takes 3 s to stop answers as fast, and so does the press made right after it: the row is closed first, the stop is behind
it, and the walk's lock is never held across it. Timed, for once: what he feels here is time, and no count stands in for a 3 s stop.
Invented people only."""
import statistics, threading, time
from types import SimpleNamespace

import pytest

from taskuary import concierge, funnel, railwalk, serve, terminal, writeup
from tests.processing.test_cold_rail_after_restart import home, restarted  # noqa: F401 - the shared home
from tests.processing.test_presses_count_statements import OWNER, c, desk  # noqa: F401 - the count tests' desk

pytestmark = pytest.mark.timeout(300)
MEDIAN, WORST, REPS = 0.150, 0.300, 12


def _open_keys(s, n):
    "Task rows from the middle of the rail's Tasks: rows with one above and one below."
    rows = [r for r in railwalk.line(railwalk._known(s)) if r.get('kind') == 'todo' and r.get('tid')]
    assert len(rows) > n + 10, 'the desk has a rail of tasks to walk'
    return [(r['key'], int(r['tid'])) for r in rows[5:5 + n]]


class _Desk:
    """The desk with agents at work: `writers` threads each saying a line on a task of their own every few ms (what an agent at work
    writes - the write that emptied the rail's cache before every press), and every build of the rail counted by the thread that ran it."""
    def __init__(self, s, monkeypatch, writers=4):
        self.s, self.stop, self.builds = s, threading.Event(), []
        real = funnel.build
        monkeypatch.setattr(funnel, 'build', lambda *a, **k: (self.builds.append(threading.current_thread().name), real(*a, **k))[1])
        tids = [r['TaskId'] for r in s._rows("SELECT TaskId FROM task WHERE Status NOT IN ('done', 'dropped') ORDER BY TaskId LIMIT ?", (writers,))]
        self.threads = [threading.Thread(target=self._write, args=(t,), daemon=True, name=f'agent-{t}') for t in tids]

    def _write(self, tid):
        n = 0
        while not self.stop.wait(0.02):
            n += 1; self.s.add_comment(tid, 'claude', 'agent', f'Step {n}: read the ledger export and checked the totals.')

    def __enter__(self):
        for t in self.threads: t.start()
        time.sleep(0.1)
        return self

    def __exit__(self, *a):
        self.stop.set()
        for t in self.threads: t.join(10)


def _press(path, **body):
    t = time.perf_counter()
    r = c.post(f'/api/walk/{path}', headers=OWNER, json={'light': True, **body}); r.raise_for_status()
    return time.perf_counter() - t, r.json()


def _fast(name, took):
    med, worst = statistics.median(took), max(took)
    print(f'TIMED {name}: median {med * 1000:.0f} ms, worst {worst * 1000:.0f} ms')
    assert med < MEDIAN and worst < WORST, f'{name}: median {med * 1000:.0f} ms, worst {worst * 1000:.0f} ms over {len(took)} presses'


def test_next_back_a_click_and_done_answer_at_once_and_build_no_rail(desk, monkeypatch):
    s, *_ = desk
    keys = _open_keys(s, REPS * 2 + 2)
    _press('open', key=keys[0][0])
    with _Desk(s, monkeypatch) as d:
        took = {'next': [], 'back': [], 'open': [], 'done': []}
        at = keys[0][0]
        for _ in range(REPS):
            t, out = _press('next', from_key=at); took['next'].append(t); at = out['item']['key']
            assert out['walk']['below'] and out['walk']['above'], 'the answer says the row below and the row above: no second look at the rail'
        for _ in range(REPS):
            t, out = _press('back', from_key=at); took['back'].append(t); at = out['item']['key']
        for k, _ in keys[:REPS]:
            t, out = _press('open', key=k); took['open'].append(t)
            assert out['item']['key'] == k
        for k, tid in keys[REPS:REPS * 2]:
            t, out = _press('leave', key=k, how='done'); took['done'].append(t)
            assert out['item'] and out['item']['key'] != k and k in out['read'], 'Done closed the row and answered the next one, in one step'
            assert s.get_task(tid)['Status'] == 'done'
        inside = [n for n in d.builds if not n.startswith('agent-')]
    assert concierge.stops_settled()
    slow = []
    for name, ts in took.items():
        try: _fast(name, ts)
        except AssertionError as e: slow.append(str(e))
    assert not inside, f'{len(inside)} builds of the rail inside a press: {sorted(set(inside))}'
    assert not slow, slow


@pytest.mark.parametrize('after', ['next', 'back', 'open'])
def test_done_on_a_task_whose_agent_takes_3_s_to_stop_answers_at_once_and_so_does_the_next_press(desk, monkeypatch, after):
    """The live shape: Mark done on a task with an agent at work - its process takes seconds to let go, a server his press kept is ended
    too. The close's row is written and the next row answered first; a Next, a Back or a row click pressed right behind it never waits."""
    s, *_ = desk
    keys = _open_keys(s, 6)
    key, tid = keys[2]
    stopped = []
    slow = lambda what: (time.sleep(3), stopped.append(what))
    agent = SimpleNamespace(sid='slow-stop', task_id=tid, alive=True, store=s, started=time.time(), on_purpose=False, close=lambda: slow('agent'))
    monkeypatch.setitem(terminal.SESSIONS, agent.sid, agent)
    monkeypatch.setattr(serve, 'stop_task', lambda t: slow('served') and 0)
    _press('open', key=key)
    t, out = _press('leave', key=key, how='done')
    assert out['item'] and out['item']['key'] != key, 'Done answered the next row'
    assert t < MEDIAN, f'Done waited {t * 1000:.0f} ms on the stop of its agent'
    assert s.get_task(tid)['Status'] == 'done' and agent.sid not in terminal.SESSIONS, 'the row is closed and nothing finds the agent working'
    assert not stopped, 'the stop is still on its way: it ran behind the press'
    t2, nxt = _press(after, **({'key': keys[4][0]} if after == 'open' else {'from_key': out['item']['key']}))
    assert nxt['item'] and t2 < MEDIAN, f'{after} behind Done waited {t2 * 1000:.0f} ms'
    assert concierge.stops_settled(15) and sorted(stopped) == ['agent', 'served'], 'and the agent and what the task kept running were stopped'


def test_a_close_behind_a_write_up_closes_the_row_first_and_stops_the_agent_after_it(desk, monkeypatch):
    "A write-up still running for the task is never cut short by its close: the row closes at once, the agent stops once it is harvested."
    s, *_ = desk
    tid = _open_keys(s, 3)[1][1]
    order, harvested = [], threading.Event()
    agent = SimpleNamespace(sid='written-up', task_id=tid, alive=True, store=s, started=time.time(), on_purpose=False, close=lambda: order.append('stopped'))
    monkeypatch.setitem(terminal.SESSIONS, agent.sid, agent)
    monkeypatch.setattr(writeup, 'running', lambda t: int(t) == tid and not harvested.is_set())
    monkeypatch.setattr(writeup, 'wait_for', lambda t, timeout=600: (harvested.wait(10), order.append('harvested'))[0])
    t = time.perf_counter()
    assert concierge.close_task(s, tid, 'owner')
    assert time.perf_counter() - t < MEDIAN and s.get_task(tid)['Status'] == 'done'
    assert agent.sid in terminal.SESSIONS and not order, 'its session is kept while the write-up reads it'
    harvested.set()
    assert concierge.stops_settled(15) and order == ['harvested', 'stopped'] and agent.sid not in terminal.SESSIONS


@pytest.mark.parametrize('agent_after', ['a new one', 'the same one'])
def test_a_stop_that_waited_behind_a_write_up_never_stops_the_agent_of_a_task_he_reopened(desk, monkeypatch, agent_after):
    """Done during a write-up, then he reopens the task and a turn starts, then the write-up ends: the stop that waited was for the session
    of that close, on a closed task - the agent at work on the open one is not its to end, and neither is what the open task keeps running."""
    s, *_ = desk
    tid = _open_keys(s, 3)[1][1]
    was, stopped, harvested = s.get_task(tid)['Status'], [], threading.Event()
    mk = lambda sid: SimpleNamespace(sid=sid, task_id=tid, alive=True, store=s, started=time.time(), on_purpose=False, close=lambda: stopped.append(sid))
    old = mk('closed-with'); monkeypatch.setitem(terminal.SESSIONS, old.sid, old)
    monkeypatch.setattr(writeup, 'running', lambda t: int(t) == tid and not harvested.is_set())
    monkeypatch.setattr(writeup, 'wait_for', lambda t, timeout=600: harvested.wait(10))
    monkeypatch.setattr(serve, 'stop_task', lambda t: stopped.append('served') and 0)
    assert concierge.close_task(s, tid, 'owner') and s.get_task(tid)['Status'] == 'done'
    s.update_task(tid, {'Status': was}, 'owner')                    # he reopens it...
    now = old
    if agent_after == 'a new one':                                  # ...and a turn starts: the old session ended, a new one is at work
        old.alive = False; terminal.SESSIONS.pop(old.sid, None)
        now = mk('reopened-with'); monkeypatch.setitem(terminal.SESSIONS, now.sid, now)
    harvested.set()
    assert concierge.stops_settled(15)
    assert not stopped and terminal.SESSIONS.get(now.sid) is now and now.alive, f'the stop of a close he took back ended {stopped} on an open task'


def test_a_stop_that_failed_is_owed_and_tried_again_and_the_task_says_stopped_only_once_it_is(desk, monkeypatch):
    """The agent's process did not let go at the close (its close raised): nothing says "Stopped the agent" of a process still running,
    the stop stays owed (terminal.OWED), the next sweep of the sessions tries it again, and the task says it once - when it is true."""
    s, *_ = desk
    tid = _open_keys(s, 3)[1][1]
    tries = []
    def close():
        tries.append(1)
        if len(tries) == 1: raise OSError('the process would not end')
    agent = SimpleNamespace(sid='will-not-end', task_id=tid, alive=True, store=s, started=time.time(), on_purpose=False, close=close)
    monkeypatch.setitem(terminal.SESSIONS, agent.sid, agent); monkeypatch.setattr(terminal, 'OWED', {}, raising=False)
    said = lambda: [r['Body'] for r in s._rows('SELECT Body FROM comment WHERE TaskId=?', (tid,)) if r['Body'].startswith('Stopped the agent')]
    assert concierge.close_task(s, tid, 'owner') and s.get_task(tid)['Status'] == 'done' and agent.sid not in terminal.SESSIONS
    assert concierge.stops_settled(15) and _until(lambda: tries), 'the stop was tried behind the close'
    assert _until(lambda: getattr(terminal.OWED.get(agent.sid), 'failed', False)) and not said(), 'a stop that failed is owed, and nothing says it stopped'
    terminal.reap()
    assert _until(lambda: not terminal.OWED and said()) and len(tries) == 2 and len(said()) == 1, 'the next sweep ended it, and only then is it said - once'
    terminal.reap(); terminal.end_owed(every=True)
    assert len(tries) == 2 and len(said()) == 1, 'a stop that is done is tried and said no more'


def test_a_quit_while_a_stop_is_owed_ends_it_before_the_app_goes(desk, monkeypatch):
    "A close whose stop failed, then Quit: the orderly shutdown ends what is still owed - its process is not left running behind the app."
    s, *_ = desk
    tid = _open_keys(s, 3)[1][1]
    tries = []
    def close():
        tries.append(1)
        if len(tries) == 1: raise OSError('the process would not end')
    agent = SimpleNamespace(sid='owed-at-quit', task_id=tid, alive=True, store=s, started=time.time(), on_purpose=False, close=close)
    monkeypatch.setattr(terminal, 'SESSIONS', {agent.sid: agent}); monkeypatch.setattr(terminal, 'OWED', {}, raising=False)
    assert concierge.close_task(s, tid, 'owner') and _until(lambda: getattr(terminal.OWED.get(agent.sid), 'failed', False))
    try: terminal.shutdown_sessions()
    finally: terminal.CLOSING.clear()
    assert len(tries) == 2 and not terminal.OWED


def _until(ok, secs=5):
    end = time.time() + secs
    while not ok() and time.time() < end: time.sleep(0.02)
    return ok()
