"""EVERY MOVE ANSWERS AT ONCE (the owner, 2026-12-10: "next and back buttons on tasks still takes a good 5 seconds", "hitting done should be
instant as well, basically like hitting next..", "everything has to feel snappy and instant"). Next, Back, Done and a row click through the
real routes on the count tests' desk (400+ tasks, thousands of mail, 2,400+ rail rows), with agents writing on threads the whole time: each
answers in under 150 ms at the median and 300 at worst, and none of them builds the rail - the page reads it behind the answer. Done on a
task whose agent takes 3 s to stop answers as fast, and so does the press made right after it: the row is closed first, the stop is behind
it, and the walk's lock is never held across it. Timed, for once: what he feels here is time, and no count stands in for a 3 s stop.
THE BOUND IS FOR A BOX DOING NOTHING ELSE: CI runs each part of the suite in one process (ci.yml, no xdist), and by hand this file is run
alone - `pytest tests/processing/test_moves_instant.py -p no:xdist`. Beside three other workers 4 of 5 went red with nothing slower in
the product (review 2, 2026-12-10); the bound stays 150 ms.
Invented people only."""
import statistics, threading, time
from types import SimpleNamespace

import pytest

from taskuary import chatlog, concierge, funnel, general, railwalk, serve, terminal, waitroom, writeup
from tests.processing.test_cold_rail_after_restart import _traced, home, restarted  # noqa: F401 - the shared home
from tests.processing.test_presses_count_statements import OWNER, _count, c, desk  # noqa: F401 - the count tests' desk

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


def _settled(timeout: float = 30) -> bool:
    "No stop a close left running behind it is at work any more."
    until = time.monotonic() + timeout
    while concierge._STOPPING and time.monotonic() < until: time.sleep(0.02)
    return not concierge._STOPPING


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
    assert _settled()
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
    assert _settled(15) and sorted(stopped) == ['agent', 'served'], 'and the agent and what the task kept running were stopped'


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
    assert _settled(15) and order == ['harvested', 'stopped'] and agent.sid not in terminal.SESSIONS


def test_a_stop_that_waited_on_a_write_up_never_ends_the_agent_of_a_task_opened_again(desk, monkeypatch):
    """Done during a write-up, his line opens the task again and a new turn starts, then the write-up ends: the stop that waited was for
    the session live at the press and for a closed task - the new agent lives, on its open task."""
    s, *_ = desk
    tid = _open_keys(s, 3)[1][1]
    closed, harvested = [], threading.Event()
    mk = lambda sid: SimpleNamespace(sid=sid, task_id=tid, alive=True, store=s, started=time.time(), on_purpose=False, close=lambda: closed.append(sid))
    old = mk('at-the-press'); monkeypatch.setitem(terminal.SESSIONS, old.sid, old)
    monkeypatch.setattr(writeup, 'running', lambda t: int(t) == tid and not harvested.is_set())
    monkeypatch.setattr(writeup, 'wait_for', lambda t, timeout=600: harvested.wait(10))
    assert concierge.close_task(s, tid, 'owner') and s.get_task(tid)['Status'] == 'done'
    general.reopen(s, tid)
    old.alive = False; new = mk('his-new-turn'); monkeypatch.setitem(terminal.SESSIONS, new.sid, new)
    harvested.set()
    assert _settled(15) and not closed and new.sid in terminal.SESSIONS, f'the new agent was closed on an open task: {closed}'
    # ...and closed again with that agent on it, a stop of the first session finds it gone and ends nobody else
    monkeypatch.setattr(writeup, 'running', lambda t: False)
    assert concierge.close_task(s, tid, 'owner') and _settled(15) and closed == ['his-new-turn']


def test_a_stop_that_raises_is_owed_and_tried_again_and_said_only_once_it_is_true(desk, monkeypatch):
    """The agent's process would not go at the close: nothing says "Stopped the agent", the stop is a row of the store, the clock's next
    look tries it again - and then it is said, once."""
    s, *_ = desk
    tid = _open_keys(s, 3)[1][1]
    tries = []
    def close():
        tries.append(1)
        if len(tries) == 1: raise OSError('its process would not go')
    agent = SimpleNamespace(sid='will-not-go', task_id=tid, alive=True, store=s, started=time.time(), on_purpose=False, close=close)
    monkeypatch.setitem(terminal.SESSIONS, agent.sid, agent); monkeypatch.setattr(terminal, 'UNCLOSED', {}, raising=False)
    said = lambda: [c for c in s.list_comments(tid) if 'Stopped the agent' in (c.get('Body') or '')]
    owed = lambda: [r['Sid'] for r in s._rows('SELECT Sid FROM owed_stop WHERE TaskId=?', (tid,))]
    assert concierge.close_task(s, tid, 'owner') and _settled(15) and tries == [1]
    assert not said(), 'nothing says the agent was stopped while it runs'
    assert owed() == [agent.sid] and agent.sid not in terminal.SESSIONS, 'the stop is owed, in the store; nothing finds the agent working'
    from taskuary import blackboard, handraise
    for mod, f in ((general, 'idle_sweep'), (handraise, 'tick'), (blackboard, 'freed')): monkeypatch.setattr(mod, f, lambda *a, **k: 0)   # the clock's other looks
    waitroom.tick(s)
    assert tries == [1, 1] and len(said()) == 1 and not owed(), 'the next look stopped it, and then it was said'
    waitroom.tick(s)
    assert tries == [1, 1] and len(said()) == 1, 'once'


def test_a_start_finishes_the_stop_a_quit_left_owed_and_ends_nothing_of_a_task_opened_again(desk, monkeypatch):
    """He quit between Done and the stop behind it: the stop is a row of the store, and the next start finishes it - what the closed task
    kept running is ended and it is said, once. A task open again by then keeps what runs for it; its row goes all the same."""
    s, *_ = desk
    (_, shut), (_, opened) = _open_keys(s, 4)[1:3]
    ended = []
    monkeypatch.setattr(serve, 'stop_task', lambda t: ended.append(int(t)) or 1)
    s.update_task(shut, {'Status': 'done'}, 'owner')
    for tid in (shut, opened): s._exec('INSERT OR REPLACE INTO owed_stop (TaskId, Sid, Actor) VALUES (?,?,?)', (tid, 'of-the-last-run', 'owner'))
    said = lambda tid: [c for c in s.list_comments(tid) if 'Stopped the agent' in (c.get('Body') or '')]
    assert concierge.stops_owed(s) == 2 and ended == [shut] and not s._rows('SELECT 1 FROM owed_stop')
    assert len(said(shut)) == 1, 'no session of the last run is left: it is said, now that it is true'
    assert concierge.stops_owed(s) == 0 and ended == [shut] and len(said(shut)) == 1, 'once'
    import inspect
    from taskuary import server
    assert 'stops_owed(store)' in inspect.getsource(getattr(server._lifespan, '__wrapped__', server._lifespan)), 'and the start calls it'


def test_a_search_pick_opens_as_a_row_click_does(desk, monkeypatch):
    """A SEARCH PICK IS A ROW CLICK (the owner, 2026-12-11: "when you search and load task from search it takes a long time still to load the task
    and for it to show up on the rail. Make the same fix as you did to the other ones"). A closed task picked in Search comes back onto the rail
    unread (funnel.bring_back) - and its open built the whole rail for it twice, to look for it and again after bringing it back, where a click
    on the same task by its link answers off the rail already known. Counted, never timed: one request each, the pick builds no rail, and
    past the bring-back's own write it runs no more statements than the click."""
    s, *_ = desk
    closed = [r['TaskId'] for r in s._rows("SELECT TaskId FROM task WHERE Status='done' ORDER BY TaskId LIMIT 2")]
    assert len(closed) == 2, 'the desk has closed tasks to search for'
    builds, real = [], funnel.build
    monkeypatch.setattr(funnel, 'build', lambda *a, **k: (k.get('keys') or builds.append(1), real(*a, **k))[1])   # ...the whole rail, not one key's
    walk = lambda key, **b: c.post('/api/walk/open', headers=OWNER, json={'key': key, 'light': True, **b}).raise_for_status().json()
    click = _count(s, monkeypatch, lambda: walk(f'task:{closed[1]}'))       # ...the same task, by its link: the road of a click on it
    walk(f'task:{closed[0]}')                                                  # ...and he moves on to another before he searches for it
    clicked, own, bring, trace, picked = len(builds), [], funnel.bring_back, [], []
    def brought(store, key):                                   # ...the statements of the bring-back's own look-up and write
        at = len(trace[0]); out = bring(store, key); own.append(len(trace[0]) - at); return out
    monkeypatch.setattr(funnel, 'bring_back', brought)
    trace.append(_traced(s, monkeypatch))                     # ...the count's own trace (_count), read as the pick runs
    picked.append(walk(f'task:{closed[1]}', back=True))
    chatlog.settled(30); n = len(trace[0])
    for cx in (s.cx, s._rail_cx, *s._readers):
        if cx is not None: cx.set_trace_callback(None)
    print(f'COUNTED click {click}, search pick {n} ({own} of them bringing it back), its builds of the whole rail {len(builds) - clicked}')
    assert picked[0]['item'] and int(picked[0]['item']['tid']) == closed[1], 'the pick opened the task it named'
    assert not clicked and not builds[clicked:], f'the pick built the rail {len(builds) - clicked} times'
    assert len(own) == 1 and n - own[0] <= click, f'the search pick ran {n} statements, {own} of them bringing it back; the click {click}'
    rows = funnel.pile(s)['items']                             # ...and the rail read behind it holds it, unread, until his read
    assert any(r.get('tid') == closed[1] and r.get('brought') for r in rows), 'the pick did not bring it back onto the rail'
