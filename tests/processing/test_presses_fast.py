"""THE COMMON PRESSES, COUNTED (docs/plans/design-gaps.md gap 3; the owner, 2026-11-27: "we can't have things slow down. it needs to feel
snappy"): Next and Back on the rail, the poll that moved nothing, an open while the chat's worker is stalled, and a Dismiss beside another open
chat - each through the real routes on the desk the other counts use (test_presses_count_statements), counted in statements and in the writer's
commits on the request's own thread, never timed. Invented people only."""
import threading, time

import pytest

from taskuary import chatlog, server
from tests.processing.test_presses_count_statements import OWNER, c, desk  # noqa: F401 - the shared desk
from tests.processing.test_cold_rail_after_restart import _traced, home, restarted  # noqa: F401

pytestmark = pytest.mark.timeout(300)

BOUND = {'next': 210, 'back': 210}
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
    task the move put on the table rides in the answer where it is kept (`open`), else is named (`unread`): asked beside the move, it queued in the
    browser behind the media of the task left (the owner, 2026-12-14: "Takes 10 seconds after clicking next")."""
    s, tid, *_ = desk
    at = _walk('start')
    for _ in range(3): at = _walk('next', from_key=at['item']['key'])       # ...mid-rail, on tasks: a row above and a row below
    got = {}
    n, commits, seen = _cost(s, monkeypatch, lambda: got.update(_walk(verb, from_key=at['item']['key'])))
    assert got['item'] and got['item']['key'] != at['item']['key'], 'the walk moved'
    assert commits <= 1, f'{verb} committed {commits} times'
    # ...the move alone: 229 as two requests (148 + the page's own open, 81) and 7 commits before; ~203 with the open riding in it; the open
    # is the page's own again, beside it (2026-12-14). What is left is the move's own reads of the row it presents (docs/plans/gap-speed.md)
    assert n < BOUND[verb], f'{verb} ran {n} statements'
    if (t := got['item'].get('tid')):
        # ...its open rides where it is kept; one nobody has read is named, never built inside the press (2027-01-01: 5.7 s of a 6.2 s Next)
        assert got.get('unread') == int(t) or got['open']['task']['task']['TaskId'] == int(t), 'the answer carries the open, or names it to be read'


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


def test_a_pass_that_raised_on_a_read_is_still_owed(desk, monkeypatch):
    "gap-review-2: `owed` popped the task's queued pass and ran it on the reader's thread - one that raised was lost. It is kept, and the next read runs it."
    s, tid, *_ = desk
    gate, inside, real, real_job, ran, k = threading.Event(), threading.Event(), chatlog._advance, chatlog._job, [], (id(s), tid)
    def stalled(store, t, *a, **kw):
        if t == -1: inside.set(); gate.wait(20); return None
        return real(store, t, *a, **kw)
    def job(store, t, whole):
        ran.append(t)
        if len(ran) == 1: raise RuntimeError('the pass failed once')
        return real_job(store, t, whole)
    chatlog.settled(30)
    monkeypatch.setattr(chatlog, '_advance', stalled)
    chatlog.advance_soon(s, -1)                                           # ...the one worker held on another task: this task's pass stays queued
    assert inside.wait(5), 'the worker took the stalled pass'
    try:
        monkeypatch.setattr(chatlog, '_job', job)
        chatlog.advance_soon(s, tid)
        assert k in chatlog._SOON
        with pytest.raises(RuntimeError): chatlog.owed(s, tid)
        assert k in chatlog._SOON, 'the pass that raised was lost'
        chatlog.owed(s, tid)
        assert ran == [tid, tid] and k not in chatlog._SOON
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


def test_a_send_answers_before_the_far_side_does_and_its_result_lands_on_the_card(desk, monkeypatch):
    """A slow provider: his Send (`Prefer: respond-async`, the page's own press) answers once its claim is on the record - working, the card pressed - the far side's answer lands on
    the card when it comes, and a second press while it runs sends nothing more (locked rule 2: exactly what was shown, once)."""
    from taskuary import card, outbound
    s, tid, rids, *_ = desk
    go, sent = threading.Event(), []
    def slow(*a, **k): sent.append(k.get('to')); assert go.wait(20); return {'channel': 'email', 'to': k.get('to') or []}
    monkeypatch.setattr(outbound, 'send_out', slow)
    body, ASYNC = {'verb': 'approve', 'final_text': 'Hi Erin - the close is done. Alex'}, {**OWNER, 'Prefer': 'respond-async'}
    try:
        got = c.post(f'/api/reviews/{rids["send"]}/decide', headers=ASYNC, json=body); got.raise_for_status(); got = got.json()
        assert got.get('working') and len(sent) == 1 and not go.is_set(), f'the press waited on the far side: {got}'
        assert got['view']['state'] == 'pressed' and s.get_review(rids['send'])['Status'] == 'pending', 'working on its card while it runs'
        again = c.post(f'/api/reviews/{rids["send"]}/decide', headers=ASYNC, json=body).json()
        assert (again.get('working') or again.get('delivery') == 'sending') and len(sent) == 1, f'a second press while it runs sent again: {again}'
    finally: go.set()
    for _ in range(400):
        if s.get_review(rids['send'])['Status'] != 'pending' : break
        time.sleep(0.025)
    chatlog.settled(30)
    rv = s.get_review(rids['send'])
    assert rv['Status'] == 'approved' and rv['DeliveryState'] == 'sent' and len(sent) == 1, (rv['Status'], rv['DeliveryState'], sent)
    assert card.view(s, rv)['state'] not in ('pending', 'pressed'), 'its result is on its card'
    c.post(f'/api/reviews/{rids["send"]}/decide', headers=ASYNC, json=body)
    assert len(sent) == 1, 'a press after it went sent again'


def test_a_press_that_never_leaves_the_computer_is_answered_whole(desk):
    "Asking for an answer at the claim changes nothing of a press with no far side: his Dismiss is answered whole, at once."
    s, tid, rids, *_ = desk
    got = c.post(f'/api/reviews/{rids["dismiss"]}/decide', headers={**OWNER, 'Prefer': 'respond-async'}, json={'verb': 'reject'}).json()
    assert got.get('ok') and not got.get('working') and s.get_review(rids['dismiss'])['Status'] == 'rejected', got


def test_a_press_reads_its_card_row_once(desk, monkeypatch):
    "The card's own row (cardrow.row) is read once by his press - by who waits at it - and passed down to the write that answers it."
    from taskuary import cardrow
    s, tid, rids, *_ = desk
    chatlog.settled(30)
    asked, real = [], cardrow.row
    monkeypatch.setattr(cardrow, 'row', lambda st, t, r: asked.append(threading.current_thread().name) or real(st, t, r))
    c.post(f'/api/reviews/{rids["approve"]}/decide', headers=OWNER, json={'verb': 'approve'}).raise_for_status()
    mine = [t for t in asked if t.startswith(HIS)]
    assert len(mine) == 1, f'the press read its card row {len(mine)} times'
