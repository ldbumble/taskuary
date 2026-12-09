"""ONE ACTION OF HIS, ONE TRANSACTION (the owner, 2026-12-09: "why does typing a line take 245 database writes, it should be one no?" - "You are
doing 100's of writes and 46 trigger steps"). Each press is run through the real routes on the desk the statement counts use
(test_presses_count_statements: a filled home, a 60-line task, a letter, an act and a draft waiting) and the transactions the store's writer
opens are counted by the thread that opened them: his request's own thread opens exactly one - his line kept, heard, its turn begun and the
cards it moves past set aside, all at once - and what follows it (the agent's start, the chat's card worker, a model reading his letter) is
never in his press's wait. A press whose act leaves the computer (a Send, an act on a connection) is two: its claim on the record before the
act, so a restart under it knows (locked rule 2), and everything it came to after. A transaction that writes nothing is no transaction at all. Counted, never timed. Invented people only."""
import threading
from collections import Counter

import pytest

from taskuary import chatlog, general
from tests.processing.test_presses_count_statements import OWNER, c, desk  # noqa: F401 - the shared desk
from tests.processing.test_cold_rail_after_restart import home, restarted  # noqa: F401

pytestmark = pytest.mark.timeout(300)

HIS = ('AnyIO', 'MainThread')                # ...the request's own thread; any other is what runs behind his press


def _begun(s, press) -> Counter:
    "The writer's transactions `press` begins: 'his' (on the request's thread), or 'behind' it."
    seen = Counter()
    def trace(q):
        if q.lstrip()[:5].upper() != 'BEGIN': return
        seen['his' if threading.current_thread().name.startswith(HIS) else 'behind'] += 1
    s.cx.set_trace_callback(trace)
    try:
        press(); chatlog.settled(30)
    finally: s.cx.set_trace_callback(None)
    return seen


def _say(tid, text): c.post(f'/api/tasks/{tid}/assistant/messages', headers=OWNER, json={'text': text}).raise_for_status()


def test_his_line_is_one_transaction(desk):
    s, tid, rids, *_ = desk
    first = _begun(s, lambda: _say(tid, 'Send Erin the totals'))
    assert first['his'] == 1, f'his first line began {dict(first)} transactions'
    # ...it set aside every card it moved past in that one transaction, and its line and turn stand in the chat
    assert {s.get_review(r)['Status'] for r in rids.values()} == {'superseded'}
    kinds = [x['kind'] for x in c.get(f'/api/tasks/{tid}/conversation').json()['items']]
    assert 'line' in kinds and 'turn' in kinds, kinds
    assert _begun(s, lambda: _say(tid, 'And the sheet'))['his'] == 1


@pytest.mark.parametrize('verb,most', [('send', 2), ('approve', 2), ('dismiss', 1)])
def test_a_card_press_is_one_transaction_each_side_of_its_act(desk, verb, most):
    s, tid, rids, *_ = desk
    body = {'verb': 'reject'} if verb == 'dismiss' else {'verb': 'approve', **({'final_text': 'Hi Erin - the close is done. Alex'} if verb == 'send' else {})}
    n = _begun(s, lambda: c.post(f'/api/reviews/{rids[verb]}/decide', headers=OWNER, json=body).raise_for_status())
    assert s.get_review(rids[verb])['Status'] == ('rejected' if verb == 'dismiss' else 'approved'), 'the press did what it says'
    assert n['his'] == most, f'{verb} began {dict(n)} transactions'


def test_reply_on_an_fyi_is_one_transaction(desk):
    s, tid, rids, fyi, _ = desk
    n = _begun(s, lambda: c.post(f'/api/messages/{fyi}/reply', headers=OWNER, json={}).raise_for_status())
    assert s.get_message(fyi)['TaskId'], 'the task was made'
    assert n['his'] == 1, f'Reply began {dict(n)} transactions'


def test_all_read_is_one_transaction(desk):
    s, tid, rids, fyi, _ = desk
    n = _begun(s, lambda: c.post('/api/funnel/settle', headers=OWNER, json={'key': f'msg:{fyi}', 'verb': 'done', 'pressed': 'All read', 'fyi': 50}).raise_for_status())
    assert n['his'] == 1, f'All read began {dict(n)} transactions'


def test_a_failed_line_writes_nothing(desk, monkeypatch):
    "One transaction is all or nothing: a line whose turn could not begin leaves no line, no heard mail and no card set aside."
    s, tid, rids, *_ = desk
    from taskuary import turnend
    before = (s._one('SELECT COUNT(*) AS n FROM comment WHERE TaskId=?', (tid,))['n'], s._one('SELECT COUNT(*) AS n FROM heard WHERE TaskId=?', (tid,))['n'])
    def boom(*a, **k): raise RuntimeError('the turn could not begin')
    monkeypatch.setattr(turnend, 'start', boom)
    with pytest.raises(RuntimeError): general.take_line(s, tid, 'Send Erin the totals', wait=False)
    after = (s._one('SELECT COUNT(*) AS n FROM comment WHERE TaskId=?', (tid,))['n'], s._one('SELECT COUNT(*) AS n FROM heard WHERE TaskId=?', (tid,))['n'])
    assert after == before and {s.get_review(r)['Status'] for r in rids.values()} == {'pending'}
    assert not s.cx.in_transaction
