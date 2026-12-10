"""THE COMMON PRESSES, COUNTED (docs/plans/design-gaps.md gap 3; the owner, 2026-11-27: "we can't have things slow down. it needs to feel
snappy"): Next and Back on the rail, the poll that moved nothing, an open while the chat's worker is stalled, and a Dismiss beside another open
chat - each through the real routes on the desk the other counts use (test_presses_count_statements), counted in statements and in the writer's
commits on the request's own thread, never timed. Invented people only."""
import threading

import pytest

from taskuary import chatlog, server
from tests.processing.test_presses_count_statements import OWNER, c, desk  # noqa: F401 - the shared desk
from tests.processing.test_cold_rail_after_restart import _traced, home, restarted  # noqa: F401

pytestmark = pytest.mark.timeout(300)

BOUND = {'next': 225, 'back': 225}
HIS = ('AnyIO', 'MainThread')                # ...the request's own thread; any other is what runs behind his press


def _cost(s, monkeypatch, press) -> tuple:
    "(statements on every connection, the writer's commits) `press` ran on the request's own thread."
    mine = lambda: threading.current_thread().name.startswith(HIS)
    seen, reads = [], _traced(s, monkeypatch)
    def trace(q):
        if mine(): seen.append(q)
    for cx in (s.cx, s._rail_cx, *s._readers):
        if cx is not None: cx.set_trace_callback(trace)
    try:
        press(); chatlog.settled(30)
    finally:
        for cx in (s.cx, s._rail_cx, *s._readers):
            if cx is not None: cx.set_trace_callback(None)
    return len(seen), sum(q.lstrip()[:6].upper() == 'COMMIT' for q in seen), seen


def _walk(verb, **body): r = c.post(f'/api/walk/{verb}', headers=OWNER, json={'fyi': 50, 'light': True, **body}); r.raise_for_status(); return r.json()


@pytest.mark.parametrize('verb', ['next', 'back'])
def test_a_walk_move_is_one_commit_and_carries_its_open(desk, monkeypatch, verb):
    """Next and Back: the read of the row left, its badge, the line in the chat and the walk's place land in ONE commit (store.one_write), and the
    task the move put on the table rides in the answer (`open`: task_open's payload) - the page asks for nothing after it."""
    s, tid, *_ = desk
    at = _walk('start')
    for _ in range(3): at = _walk('next', from_key=at['item']['key'])       # ...mid-rail, on tasks: a row above and a row below
    got = {}
    n, commits, seen = _cost(s, monkeypatch, lambda: got.update(_walk(verb, from_key=at['item']['key'])))
    assert got['item'] and got['item']['key'] != at['item']['key'], 'the walk moved'
    assert commits <= 1, f'{verb} committed {commits} times'
    # ...the move AND the open it carries: 229 as two requests (148 + the page's own open, 81) and 7 commits before; ~203 in one. The 90 the
    # review asked for is not reached yet - what is left is the move's own reads of the row it presents (docs/plans/gap-speed.md)
    assert n < BOUND[verb], f'{verb} ran {n} statements'
    if (t := got['item'].get('tid')):
        assert got['open']['task']['task']['TaskId'] == int(t) and isinstance(got['open']['conversation']['items'], list), 'the open rode in the answer'


def test_a_poll_that_moved_nothing_reads_its_name_alone(desk, monkeypatch):
    s, tid, *_ = desk
    rev = c.get(f'/api/tasks/{tid}/conversation').json()['rev']
    got = {}
    n, _, seen = _cost(s, monkeypatch, lambda: got.update(c.get(f'/api/tasks/{tid}/conversation', params={'rev': rev}).json()))
    assert got.get('same'), got.keys()
    assert n <= 3, f'an unchanged poll ran {n} statements: {seen}'


def test_open_answers_with_the_chat_worker_stalled(desk, monkeypatch):
    "The chat's one worker thread held up on another task: opening this one reads what is written and waits on nothing."
    s, tid, *_ = desk
    gate, inside = threading.Event(), threading.Event()
    real = chatlog._advance
    def stalled(store, t, *a, **k):
        if t == -1: inside.set(); gate.wait(20); return None
        return real(store, t, *a, **k)
    monkeypatch.setattr(chatlog, '_advance', stalled)
    chatlog.advance_soon(s, -1)
    assert inside.wait(5), 'the worker took the stalled pass'
    try:
        s.add_comment(tid, 'agent', 'agent', 'A note written while the worker is busy elsewhere.')     # ...a write the log has not caught up with
        out = {}
        th = threading.Thread(target=lambda: out.update(server.task_open(tid)), daemon=True); th.start(); th.join(1.5)
        assert not th.is_alive() and out.get('conversation'), 'open waited on the worker'
    finally: gate.set()


def test_a_dismiss_moves_no_other_chats_name(desk):
    "His no on one task's card: every other open chat's name stands, so its next poll is `same` and no full serve."
    s, tid, rids, _, tids = desk
    other = next(t for t in tids if s.get_task(t)['Status'] == 'open')
    rev = c.get(f'/api/tasks/{other}/conversation').json()['rev']
    c.post(f'/api/reviews/{rids["dismiss"]}/decide', headers=OWNER, json={'verb': 'reject'}).raise_for_status()
    chatlog.settled(30)
    assert s.get_review(rids['dismiss'])['Status'] == 'rejected'
    assert c.get(f'/api/tasks/{other}/conversation', params={'rev': rev}).json().get('same'), 'a dismiss on one task moved another chat'

