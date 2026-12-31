"""EVERY MOVE ANSWERS AT ONCE (the owner, 2026-12-10: "next and back buttons on tasks still takes a good 5 seconds", "hitting done should be
instant as well, basically like hitting next..", "everything has to feel snappy and instant"). Next, Back, Done and a row click through the
real routes on the count tests' desk (400+ tasks, thousands of mail, 2,400+ rail rows), with agents writing on threads the whole time: each
answers, and none of them builds the rail - the page reads it behind the answer. Done on a task whose agent will not let go answers
while that stop is still held, and so does the press made right after it: the row is closed first, the stop is behind it, and the walk's
lock is never held across it. No clock (the owner, 2026-12-11: "Test the code not the speed"): a stop held on an Event the test lets go
proves the press never waited on it, the same on any box.
Invented people only."""
import threading, time
from types import SimpleNamespace

import pytest

from taskuary import chatlog, concierge, funnel, general, railwalk, serve, terminal, waitroom, writeup
from tests.processing.test_cold_rail_after_restart import _traced, home, restarted  # noqa: F401 - the shared home
from tests.processing.test_presses_count_statements import OWNER, _count, c, desk  # noqa: F401 - the count tests' desk

pytestmark = pytest.mark.timeout(300)
REPS = 12
_START = general.start_session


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
    r = c.post(f'/api/walk/{path}', headers=OWNER, json={'light': True, **body}); r.raise_for_status()
    return r.json()


def _settled(timeout: float = 30) -> bool:
    "No stop a close left running behind it is at work any more."
    until = time.monotonic() + timeout
    while concierge._STOPPING and time.monotonic() < until: time.sleep(0.02)
    return not concierge._STOPPING


def test_next_back_a_click_and_done_answer_at_once_and_build_no_rail(desk, monkeypatch):
    s, *_ = desk
    keys = _open_keys(s, REPS * 2 + 2)
    _press('open', key=keys[0][0])
    with _Desk(s, monkeypatch) as d:
        at = keys[0][0]
        for _ in range(REPS):
            was, out = at, _press('next', from_key=at); at = out['item']['key']
            assert out['walk']['below'] and out['walk']['behind']['key'] == was, 'the answer says the row below and what is behind: no second look at the rail'
        for _ in range(REPS):
            out = _press('back', from_key=at); at = out['item']['key']
        for k, _ in keys[:REPS]:
            out = _press('open', key=k)
            assert out['item']['key'] == k
        for k, tid in keys[REPS:REPS * 2]:
            out = _press('leave', key=k, how='done')
            assert out['item'] and out['item']['key'] != k and k in out['read'], 'Done closed the row and answered the next one, in one step'
            assert s.get_task(tid)['Status'] == 'done'
        inside = [n for n in d.builds if not n.startswith('agent-')]
    assert _settled()
    assert not inside, f'{len(inside)} builds of the rail inside a press: {sorted(set(inside))}'


@pytest.mark.parametrize('after', ['next', 'back', 'open'])
def test_done_on_a_task_whose_agent_will_not_stop_answers_at_once_and_so_does_the_next_press(desk, monkeypatch, after):
    """The live shape: Mark done on a task with an agent at work - its process takes seconds to let go, a server his press kept is ended
    too. The close's row is written and the next row answered first; a Next, a Back or a row click pressed right behind it never waits.
    The stop is held on `let_go` until both presses have answered: a press that waited on it would only come back once the hold timed out,
    with the stop already done."""
    s, *_ = desk
    keys = _open_keys(s, 6)
    key, tid = keys[2]
    stopped, let_go = [], threading.Event()
    slow = lambda what: (let_go.wait(60), stopped.append(what))
    agent = SimpleNamespace(sid='slow-stop', task_id=tid, alive=True, store=s, started=time.time(), on_purpose=False, close=lambda: slow('agent'))
    monkeypatch.setitem(terminal.SESSIONS, agent.sid, agent)
    monkeypatch.setattr(serve, 'stop_task', lambda t, *, still_closed: slow('served') and 0 if still_closed() else 0)
    _press('open', key=keys[0][0])          # ...what Back goes back to
    _press('open', key=key)
    out = _press('leave', key=key, how='done')
    assert out['item'] and out['item']['key'] != key, 'Done answered the next row'
    assert s.get_task(tid)['Status'] == 'done' and agent.sid not in terminal.SESSIONS, 'the row is closed and nothing finds the agent working'
    assert not stopped and not let_go.is_set(), 'Done answered with the stop still held: it runs behind the press'
    nxt = _press(after, **({'key': keys[4][0]} if after == 'open' else {'from_key': out['item']['key']}))
    assert nxt['item'] and not stopped, f'{after} behind Done answered with the stop still held: the walk\'s lock is not across it'
    let_go.set()
    assert _settled(15) and sorted(stopped) == ['agent', 'served'], 'and the agent and what the task kept running were stopped'


def test_done_under_a_turn_his_press_began_answers_at_once_and_no_agent_starts_on_the_closed_task(desk, monkeypatch):
    """The live shape (2026-12-15): his press on a card woke the agent (follow_up), a mail came in while that turn worked - a turn owed for it -
    and he pressed Mark done in the walk. The close cut the turn; its end ran the turn owed, and a new agent took a whole turn on the task he
    had just closed. Here the agent's turn lets go only on `let_go`, set after the press has answered: the press never waited on it, and
    once it ends nothing more opens or is asked on the closed task."""
    from taskuary import clipool, server
    s, *_ = desk
    key, tid = _open_keys(s, 6)[2]
    monkeypatch.setattr(server, '_trusted_starts', lambda *a, **k: 'started')
    c.post(f'/api/tasks/{tid}/trust', headers=OWNER).raise_for_status()      # ...his own task: nothing held
    s.update_task(tid, {'Kind': 'general', 'Status': 'in_progress'}, 'owner')
    asked, opened, let_go = [], [], threading.Event()
    def brain(*a, cancel=None, **k):
        def ask(system, user, **kw):
            asked.append(user)
            if len(asked) == 1: cancel.wait(30); let_go.wait(30); raise clipool.Cancelled('cancelled')
            return 'Compared the two quotes.'
        return ask
    monkeypatch.setattr(general, 'start_session', lambda *a, **k: (opened.append(1), _START(*a, **k))[1])     # ...the real one: the desk stands one in
    monkeypatch.setattr(general, '_selected', lambda *a, **k: ('cli:claude', 'Claude', ''))
    monkeypatch.setattr(general.llm_mod, 'build_llm', brain)
    monkeypatch.setattr(terminal, 'SESSIONS', {})
    _press('open', key=key)
    assert general.follow_up(s, tid, cut=True)
    until = time.monotonic() + 20
    while not asked and time.monotonic() < until: time.sleep(0.02)
    assert asked, 'the turn his press began is at work'
    assert general.to_agent(s, tid, 'Erin Blake wrote again about the quotes.', 'router', event=True) == 'queued', 'a turn is owed for her mail'
    out = _press('leave', key=key, how='done')
    assert out['item'] and out['item']['key'] != key and s.get_task(tid)['Status'] == 'done', 'Done closed it and answered the next row'
    assert not let_go.is_set() and len(asked) == 1, 'it answered with the cut turn still ending: the press never waited on it'
    let_go.set()
    busy = lambda: any(t.name in (f'follow-up-{tid}', f'owed-{tid}') for t in threading.enumerate())    # ...the cut turn's end, and what it set going
    until = time.monotonic() + 20
    while busy() and time.monotonic() < until: time.sleep(0.02)
    assert _settled(15) and len(opened) == 1 and len(asked) == 1, f'an agent was started on the closed task: {len(opened)} opens, {len(asked)} turns'
    assert not s.get_dispatch(tid), 'and nothing is owed to it'


def test_a_close_behind_a_write_up_closes_the_row_first_and_stops_the_agent_after_it(desk, monkeypatch):
    "A write-up still running for the task is never cut short by its close: the row closes at once, the agent stops once it is harvested."
    s, *_ = desk
    tid = _open_keys(s, 3)[1][1]
    order, harvested = [], threading.Event()
    agent = SimpleNamespace(sid='written-up', task_id=tid, alive=True, store=s, started=time.time(), on_purpose=False, close=lambda: order.append('stopped'))
    monkeypatch.setitem(terminal.SESSIONS, agent.sid, agent)
    monkeypatch.setattr(writeup, 'running', lambda t: int(t) == tid and not harvested.is_set())
    monkeypatch.setattr(writeup, 'wait_for', lambda t, timeout=600: (harvested.wait(10), order.append('harvested'))[0])
    assert concierge.close_task(s, tid, 'owner') and s.get_task(tid)['Status'] == 'done'
    assert agent.sid in terminal.SESSIONS and not order, 'the close answered with the write-up still held; its session is kept while it reads it'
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


def test_done_retains_the_stop_when_writeup_times_out(monkeypatch):
    from taskuary.store import MemoryStore
    s = MemoryStore()
    tid = s.create_task({'Title': 'Pilot plan', 'Kind': 'general', 'Status': 'open'}, 'owner')
    stopped = []
    agent = SimpleNamespace(sid='still-writing', task_id=tid, alive=True, store=s, started=time.time(),
                            on_purpose=False, close=lambda: stopped.append(tid))
    monkeypatch.setitem(terminal.SESSIONS, agent.sid, agent)
    monkeypatch.setattr(writeup, 'running', lambda t: int(t) == tid)
    monkeypatch.setattr(writeup, 'wait_for', lambda t: False)
    previews = []
    monkeypatch.setattr(serve, '_all', lambda: [] if previews else [{'tid': tid, 'run': 'preview'}])
    monkeypatch.setattr(serve, 'stop', lambda rid: previews.append(rid) or True)
    monkeypatch.setattr(serve, '_alive', lambda m: False)
    assert concierge.close_task(s, tid)
    assert _settled(15) and s.get_task(tid)['Status'] == 'done' and not stopped
    assert previews == ['preview'], 'the timed-out worker should stop the preview before the clock runs'
    assert not concierge.close_task(s, tid)
    assert concierge.stops_owed(s) == 0 and agent.sid in terminal.SESSIONS
    assert previews == ['preview'] and not stopped
    monkeypatch.setattr(writeup, 'running', lambda t: False)
    assert concierge.stops_owed(s) == 1 and concierge.stops_owed(s) == 0
    assert stopped == [tid] and agent.sid not in terminal.SESSIONS
    assert previews == ['preview']


def test_done_keeps_a_failed_stop_worker_retryable(desk, monkeypatch):
    s, *_ = desk
    key, tid = _open_keys(s, 4)[1]
    stopped = []
    monkeypatch.setattr(serve, 'of_task', lambda t: ['synthetic'] if t == tid else [])
    monkeypatch.setattr(serve, 'stop_task', lambda t, *, still_closed: stopped.append(t) or 1 if still_closed() else 0)
    start = threading.Thread.start
    def fail_close(worker):
        if worker.name == f'close-behind-{tid}': raise RuntimeError('synthetic thread failure')
        return start(worker)
    monkeypatch.setattr(threading.Thread, 'start', fail_close)
    _press('open', key=key)
    out = _press('leave', key=key, how='done')
    assert out['item']['key'] != key and s.get_task(tid)['Status'] == 'done'
    assert not concierge.close_task(s, tid) and not stopped
    assert _press('next', from_key=out['item']['key'])['item']
    assert s._one('SELECT Sid FROM owed_stop WHERE TaskId=?', (tid,))
    assert concierge.stops_owed(s) == 1 and stopped == [tid]
    assert concierge.stops_owed(s) == 0 and stopped == [tid]


@pytest.mark.parametrize('failed_start', [False, True])
def test_a_stop_that_raises_is_owed_and_tried_again_and_said_only_once_it_is_true(desk, monkeypatch, failed_start):
    """The agent's process would not go at the close: nothing says "Stopped the agent", the stop is a row of the store, the clock's next
    look tries it again - and then it is said, once."""
    s, *_ = desk
    tid = _open_keys(s, 3)[1][1]
    tries = []
    def close():
        tries.append(1)
        if not failed_start and len(tries) == 1: raise OSError('its process would not go')
    agent = SimpleNamespace(sid='will-not-go', task_id=tid, alive=True, store=s, started=time.time(), on_purpose=False, close=close)
    monkeypatch.setitem(terminal.SESSIONS, agent.sid, agent); monkeypatch.setattr(terminal, 'UNCLOSED', {}, raising=False)
    said = lambda: [c for c in s.list_comments(tid) if 'Stopped the agent' in (c.get('Body') or '')]
    owed = lambda: [r['Sid'] for r in s._rows('SELECT Sid FROM owed_stop WHERE TaskId=?', (tid,))]
    if failed_start:
        start = threading.Thread.start
        def fail_launch(worker):
            if worker.name == f'close-{agent.sid}': raise RuntimeError('synthetic thread failure')
            return start(worker)
        monkeypatch.setattr(threading.Thread, 'start', fail_launch)
    before = [] if failed_start else [1]
    assert concierge.close_task(s, tid, 'owner') and _settled(15) and tries == before
    assert agent.sid not in terminal.LEAVING and terminal.UNCLOSED[agent.sid] is agent
    assert not said(), 'nothing says the agent was stopped while it runs'
    assert owed() == [agent.sid] and agent.sid not in terminal.SESSIONS, 'the stop is owed, in the store; nothing finds the agent working'
    from taskuary import blackboard, handraise
    for mod, f in ((general, 'idle_sweep'), (handraise, 'tick'), (blackboard, 'freed')): monkeypatch.setattr(mod, f, lambda *a, **k: 0)   # the clock's other looks
    waitroom.tick(s)
    assert tries == before + [1] and len(said()) == 1 and not owed(), 'the next look stopped it, and then it was said'
    waitroom.tick(s)
    assert tries == before + [1] and len(said()) == 1, 'once'


@pytest.mark.parametrize('route', ['transaction', 'patch', 'direct'])
def test_failed_stop_insert_allows_retry_after_rollback(monkeypatch, route):
    import sqlite3
    from taskuary.store import MemoryStore
    s = MemoryStore()
    tid = s.create_task({'Title': 'Pilot plan', 'Kind': 'general', 'Status': 'open'}, 'owner')
    stopped = []
    monkeypatch.setattr(terminal, 'session_for', lambda *a: None)
    monkeypatch.setattr(serve, 'of_task', lambda t: ['synthetic'])
    monkeypatch.setattr(serve, 'stop_task', lambda t, *, still_closed: stopped.append(t) or 1 if still_closed() else 0)
    monkeypatch.setattr(concierge, '_STOPPING', set())
    start = threading.Thread.start
    monkeypatch.setattr(threading.Thread, 'start', lambda w: w.run() if w.name == f'close-behind-{tid}' else start(w))
    s._exec("CREATE TEMP TRIGGER fail_insert BEFORE INSERT ON owed_stop BEGIN SELECT RAISE(ABORT, 'synthetic failure'); END")
    if route == 'direct':
        def close():
            assert concierge.close_task(s, tid)
    elif route == 'patch':
        from taskuary import server
        monkeypatch.setattr(server, 'store', s)
        def close():
            server.update_task(tid, server.TaskBody(Status='done'))
    else:
        def close():
            with s.one_write():
                assert concierge.close_task(s, tid)
    with pytest.raises(sqlite3.IntegrityError, match='synthetic failure'):
        close()
    assert s.get_task(tid)['Status'] == 'open' and not stopped
    s._exec('DROP TRIGGER fail_insert')
    close()
    assert s.get_task(tid)['Status'] == 'done' and stopped == [tid]
    assert not concierge.close_task(s, tid) and concierge.stops_owed(s) == 0 and stopped == [tid]


def test_reopen_during_writeup_check_keeps_the_attached_session(monkeypatch):
    from taskuary import writeup
    from taskuary.store import MemoryStore
    s = MemoryStore()
    tid = s.create_task({'Title': 'Pilot plan', 'Kind': 'general', 'Status': 'done'}, 'owner')
    sid = 'attached-session'
    s._exec('INSERT INTO owed_stop (TaskId, Sid, Actor) VALUES (?,?,?)', (tid, sid, 'owner'))
    monkeypatch.setattr(terminal, 'SESSIONS', {sid: object()})
    monkeypatch.setattr(terminal, 'close', terminal.SESSIONS.pop)
    monkeypatch.setattr(serve, '_all', lambda: [])
    def finished(t):
        general.reopen(s, t)
        return False
    monkeypatch.setattr(writeup, 'running', finished)
    assert concierge.stops_owed(s) == 1
    assert s.get_task(tid)['Status'] == 'open' and sid in terminal.SESSIONS
    assert concierge.stops_owed(s) == 0
    assert not any('Stopped the agent' in c['Body'] for c in s.list_comments(tid))


def test_reopen_during_session_retry_protects_the_new_run(monkeypatch):
    from taskuary.store import MemoryStore
    s = MemoryStore()
    tid = s.create_task({'Title': 'Pilot plan', 'Kind': 'general', 'Status': 'done'}, 'owner')
    sid = 'old-session'
    s._exec('INSERT INTO owed_stop (TaskId, Sid, Actor) VALUES (?,?,?)', (tid, sid, 'owner'))
    runs, stopped = [], []
    monkeypatch.setattr(terminal, 'UNCLOSED', {sid: object()})
    def close(old):
        terminal.UNCLOSED.pop(old)
        general.reopen(s, tid)
        runs.append({'tid': tid, 'run': 'new'})
    monkeypatch.setattr(terminal, 'close', close)
    monkeypatch.setattr(serve, '_all', lambda: runs)
    monkeypatch.setattr(serve, 'stop', lambda rid: stopped.append(rid) or True)
    assert concierge.stops_owed(s) == 1
    assert s.get_task(tid)['Status'] == 'open' and runs
    assert concierge.stops_owed(s) == 0
    assert stopped == []


@pytest.mark.parametrize('sid', ['', 'previous-session'])
def test_reopen_during_run_lookup_protects_the_new_run(monkeypatch, sid):
    from taskuary.store import MemoryStore
    s = MemoryStore()
    tid = s.create_task({'Title': 'Pilot plan', 'Kind': 'general', 'Status': 'done'}, 'owner')
    s._exec('INSERT INTO owed_stop (TaskId, Sid, Actor) VALUES (?,?,?)', (tid, sid, 'owner'))
    stopped = []
    def snapshot():
        general.reopen(s, tid)
        return [{'tid': tid, 'run': 'replacement'}]
    monkeypatch.setattr(serve, '_all', snapshot)
    monkeypatch.setattr(serve, 'stop', lambda rid: stopped.append(rid) or False)
    assert concierge.stops_owed(s) == 1
    assert s.get_task(tid)['Status'] == 'open'
    assert concierge.stops_owed(s) == 0
    assert stopped == []


def test_reopen_during_first_stop_spares_remaining_runs(monkeypatch):
    from taskuary.store import MemoryStore
    s = MemoryStore()
    tid = s.create_task({'Title': 'Pilot plan', 'Kind': 'general', 'Status': 'done'}, 'owner')
    s._exec('INSERT INTO owed_stop (TaskId, Sid, Actor) VALUES (?,?,?)', (tid, None, 'owner'))
    stopped = []
    def stop(rid):
        stopped.append(rid)
        if rid == 'first': general.reopen(s, tid)
        return True
    monkeypatch.setattr(serve, '_all', lambda: [{'tid': tid, 'run': rid} for rid in ('first', 'second')])
    monkeypatch.setattr(serve, 'stop', stop)
    monkeypatch.setattr(serve, '_alive', lambda m: False)
    assert concierge.stops_owed(s) == 1 and concierge.stops_owed(s) == 0
    assert s.get_task(tid)['Status'] == 'open'
    assert stopped == ['first']


@pytest.mark.parametrize('mine,leaving', [(False, False), (True, False), (False, True), (True, True)])
def test_failed_session_retry_does_not_block_kept_run_stop(monkeypatch, mine, leaving):
    from taskuary.store import MemoryStore
    s = MemoryStore()
    tid = s.create_task({'Title': 'Pilot plan', 'Kind': 'general', 'Status': 'done'}, 'owner')
    sid = 'detached'
    s._exec('INSERT INTO owed_stop (TaskId, Sid, Actor) VALUES (?,?,?)', (tid, sid, 'owner'))
    tries, stopped = [], []
    def close():
        tries.append(sid)
        if not mine and not leaving and len(tries) == 1: raise OSError('busy')
    session = SimpleNamespace(close=close)
    monkeypatch.setattr(terminal, 'LEAVING', {sid: threading.Event()} if leaving else {})
    monkeypatch.setattr(terminal, 'UNCLOSED', {} if leaving else {sid: session})
    monkeypatch.setattr(serve, '_all', lambda: [] if stopped else [{'tid': tid, 'run': 'preview'}])
    monkeypatch.setattr(serve, 'stop', lambda rid: stopped.append(rid) or True)
    monkeypatch.setattr(serve, '_alive', lambda m: False)
    said = lambda: [c for c in s.list_comments(tid) if 'Stopped the agent' in c['Body']]
    assert not concierge.stop_owed(s, tid, mine=mine) and s._one('SELECT 1 FROM owed_stop') and not said()
    assert stopped == ['preview']
    if leaving:
        assert not tries and sid in terminal.LEAVING
        terminal.LEAVING.pop(sid)
        terminal.UNCLOSED[sid] = session
    assert sid in terminal.UNCLOSED
    assert concierge.stops_owed(s) == 1 and concierge.stops_owed(s) == 0
    assert tries == ([sid] if mine or leaving else [sid, sid]) and stopped == ['preview'] and len(said()) == 1


def test_failed_run_stop_does_not_block_other_runs_of_the_closed_task(monkeypatch):
    from taskuary.store import MemoryStore
    s = MemoryStore()
    tid = s.create_task({'Title': 'Pilot plan', 'Kind': 'general', 'Status': 'done'}, 'owner')
    s._exec('INSERT INTO owed_stop (TaskId, Sid, Actor) VALUES (?,?,?)', (tid, 'previous-session', 'owner'))
    runs = [{'tid': tid, 'run': 'first'}, {'tid': tid + 1, 'run': 'other'}, {'tid': tid, 'run': 'second'}]
    monkeypatch.setattr(serve, '_all', lambda: runs)
    active = {'first', 'second', 'other'}
    def stop(rid):
        if rid == 'first' and 'second' in active: raise OSError('busy')
        if rid not in active: return False
        active.remove(rid)
        return True
    monkeypatch.setattr(serve, 'stop', stop)
    assert concierge.stops_owed(s) == 0 and s._one('SELECT 1 FROM owed_stop')
    assert active == {'first', 'other'}
    assert concierge.stops_owed(s) == 1 and active == {'other'}
    assert concierge.stops_owed(s) == 0
    assert len([c for c in s.list_comments(tid) if 'Stopped the agent' in c['Body']]) == 1


def test_owed_stop_kept_while_recovered_run_is_still_alive(monkeypatch, tmp_path):
    from taskuary import spawn
    from taskuary.store import MemoryStore
    s = MemoryStore()
    tid = s.create_task({'Title': 'Pilot plan', 'Kind': 'general', 'Status': 'done'}, 'owner')
    s._exec('INSERT INTO owed_stop (TaskId, Sid, Actor) VALUES (?,?,?)', (tid, 'previous-session', 'owner'))
    attempts = []
    monkeypatch.setattr(serve, '_dir', lambda: tmp_path)
    monkeypatch.setattr(serve, 'RUNS', {})
    monkeypatch.setattr(spawn, '_stamp', lambda pid: 42 if len(attempts) < 2 else None)
    monkeypatch.setattr(spawn, 'end', attempts.append)
    serve._save(dict(run='sample', tid=tid, pid=123, stamp=42, url='synthetic'))
    def notes():
        return [c for c in s.list_comments(tid) if 'Stopped the agent' in c['Body']]
    assert concierge.stops_owed(s) == 0 and s._one('SELECT 1 FROM owed_stop')
    assert serve.state('sample')['phase'] == 'running' and not notes()
    assert concierge.stops_owed(s) == 1 and serve.state('sample')['phase'] == 'stopped'
    assert concierge.stops_owed(s) == 0 and attempts == [123, 123] and len(notes()) == 1


def test_retry_after_failed_stop_delete_records_one_comment(monkeypatch):
    from taskuary.store import MemoryStore
    s = MemoryStore()
    tid = s.create_task({'Title': 'Pilot plan', 'Kind': 'general', 'Status': 'done'}, 'owner')
    monkeypatch.setattr(serve, 'stop_task', lambda t, *, still_closed: 0)
    s._exec('INSERT INTO owed_stop (TaskId, Sid, Actor) VALUES (?,?,?)', (tid, 'previous-session', 'owner'))
    s._exec("CREATE TEMP TRIGGER fail_delete BEFORE DELETE ON owed_stop BEGIN SELECT RAISE(ABORT, 'synthetic failure'); END")
    def notes():
        return [c for c in s.list_comments(tid) if 'Stopped the agent' in c['Body']]
    assert concierge.stops_owed(s) == 0 and s._one('SELECT 1 FROM owed_stop')
    assert not notes()
    s._exec('DROP TRIGGER fail_delete')
    assert concierge.stops_owed(s) == 1 and len(notes()) == 1
    assert concierge.stops_owed(s) == 0 and len(notes()) == 1


def test_a_start_finishes_the_stop_a_quit_left_owed_and_ends_nothing_of_a_task_opened_again(desk, monkeypatch):
    """He quit between Done and the stop behind it: the stop is a row of the store, and the next start finishes it - what the closed task
    kept running is ended and it is said, once. A task open again by then keeps what runs for it; its row goes all the same."""
    s, *_ = desk
    (_, shut), (_, opened) = _open_keys(s, 4)[1:3]
    ended = []
    monkeypatch.setattr(serve, 'stop_task', lambda t, *, still_closed: ended.append(int(t)) or 1 if still_closed() else 0)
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
    # ...the same task, by its link: the road of a click on it - on a rail a write to that task has just moved, as the bring-back's does.
    # The click used to keep a line of the Assistant's, ~140 statements the pick was measured under; a press on the desk keeps none now
    # (railwalk._present, 2026-12-14), so the two are counted over the same rail: what differs is the bring-back's own look-up and write
    s._exec('UPDATE task SET UpdatedAt=? WHERE TaskId=?', ('2026-12-11 09:00:00', closed[1])); s.audit('task', closed[1], 'noted', 'owner', 'human', {})
    click = _count(s, monkeypatch, lambda: walk(f'task:{closed[1]}'))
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
    assert any(r.get('tid') == closed[1] and not r.get('closed') for r in rows), 'the pick did not bring it back onto the rail'
