"""OPENING A TASK IS ONE READ OF WHAT IS STORED (the owner, 2026-12-03: "opening a task is just loading a transcript"; 2026-12-09: "when task loads
it rechecks it but is no longer applicable. since if anything changes it comes in on the agent canvas. no need to reload or check the task. Remove
all that"). A change reaches a task through its own write - an arrival, an agent's turn, his press - and is pushed to the page. Opening, viewing
and polling a task of every kind on the cold rail's filled home therefore writes nothing: no hold judged again, no card rebuilt, no CLI log caught
up, no browser step re-checked. Invented people only."""
import json, re, time
import pytest
from fastapi.testclient import TestClient

from taskuary import server
from tests.processing.test_cold_rail_after_restart import _traced, home, restarted  # noqa: F401 - the shared home
from tests.processing.test_presses_count_statements import desk, _count  # noqa: F401

pytestmark = pytest.mark.timeout(300)
c = TestClient(server.app)
WRITE = re.compile(r'^\s*(INSERT|UPDATE|DELETE|REPLACE|BEGIN\s+IMMEDIATE|CREATE|DROP)\b', re.I)


def _writes(s, monkeypatch, read) -> list:
    from taskuary import chatlog
    chatlog.settled(30)                                # ...what the writes before it queued is theirs, written by the log's worker
    stmts = _traced(s, monkeypatch)
    read()
    chatlog.settled(30)
    for cx in (s.cx, s._rail_cx, *s._readers):
        if cx is not None: cx.set_trace_callback(None)
    return [q for q in stmts if WRITE.match(q)]


def _kinds(s, tid) -> dict:
    "One task of each kind beside his own: a stranger's held task, a coding task, a watched one, a done one, a chat."
    mk = lambda kind, **k: s.create_task({'Title': f'A {kind} task', 'Kind': kind, 'Status': 'open', 'Source': 'email', 'OriginBase': 'owner', **k}, 'owner')
    out = {'general': tid, 'coding': mk('coding'), 'done': mk('general', Status='done'), 'watched': mk('general', Status='watching')}
    stranger = mk('general', OriginBase='stranger')
    s.add_message({'TaskId': stranger, 'Channel': 'email', 'ExternalId': 'str-1', 'ConversationId': 'str', 'Subject': 'Quick favour',
                   'FromName': 'Sam Stranger', 'FromEmail': 'sam@elsewhere.example', 'SourceName': 'alex@northwind.example',
                   'BodyText': 'Could you wire the deposit today?', 'Status': 'routed', 'Direction': 'in', 'SentAt': '2026-11-28 09:00:00'})
    out['stranger'] = stranger
    return out


VIEWS = {'open': lambda t: c.get(f'/api/tasks/{t}/open'), 'detail': lambda t: c.get(f'/api/tasks/{t}'),
         'conversation': lambda t: c.get(f'/api/tasks/{t}/conversation'), 'assistant': lambda t: c.get(f'/api/tasks/{t}/assistant')}


def test_opening_viewing_and_polling_a_task_writes_nothing(desk, monkeypatch):
    s, tid, *_ = desk
    kinds, bad = _kinds(s, tid), []
    for kind, t in kinds.items():                      # ...the first read of each is a read like every other: nothing is made on it
        for view, read in VIEWS.items():
            got = []
            w = _writes(s, monkeypatch, lambda: got.append(read(t)))
            assert got[0].status_code == 200, f'{view} of the {kind} task: {got[0].status_code}'
            if w: bad.append(f'{view} of the {kind} task wrote {len(w)}: ' + ' | '.join(sorted({q[:90] for q in w})))
        rev = c.get(f'/api/tasks/{t}/conversation').json()['rev']
        if (w := _writes(s, monkeypatch, lambda: c.get(f'/api/tasks/{t}/conversation', params={'rev': rev}))):
            bad.append(f'a poll of the {kind} task wrote {len(w)}: ' + ' | '.join(sorted({q[:90] for q in w})))
    assert not bad, '\n'.join(bad)


def test_opening_a_task_is_a_small_constant_read(desk, monkeypatch):
    s, tid, *_ = desk
    n = _count(s, monkeypatch, lambda: c.get(f'/api/tasks/{tid}/open').raise_for_status())
    print(f'open: {n} statements')
    assert n < 200, f'opening a 60-line task ran {n} statements'


class _Ses:
    "A session of the terminal hub's, as its list reads one: live, or ended and still listed."
    subs = ()
    def __init__(self, sid, tid, alive): self.sid, self.task_id, self.alive, self.started, self.ended = sid, tid, alive, time.time(), 0 if alive else time.time()
    def info(self, tail=0, details=True): return {'sid': self.sid, 'taskId': self.task_id, 'alive': self.alive, 'mode': 'pty'}


def test_the_open_brings_the_tasks_session_so_its_page_asks_for_no_list(desk, monkeypatch):
    """A COLD OPEN WAS 5-8 REQUESTS (the walk of 2026-12-10): beside the open the page asked the list of EVERY session, to find the one of the task
    it had just read - the live one, else one that ended and still holds what Done and Pause need. It is a fact of the task: its read says it."""
    from taskuary import terminal
    s, tid, *_ = desk
    other = s.create_task({'Title': 'Another task', 'Kind': 'coding', 'Status': 'open'}, 'owner')
    monkeypatch.setattr(terminal, 'SESSIONS', {'o1': _Ses('o1', other, True)})
    assert c.get(f'/api/tasks/{tid}/open').json()['task']['term'] is None, 'no session: said, never left unknown'
    terminal.SESSIONS['e1'] = _Ses('e1', tid, False)
    assert c.get(f'/api/tasks/{tid}/open').json()['task']['term']['sid'] == 'e1', 'the one that ended, still listed'
    terminal.SESSIONS['l1'] = _Ses('l1', tid, True)
    got = c.get(f'/api/tasks/{tid}/open').json()['task']
    assert got['term']['sid'] == 'l1' and got['session']['sid'] == 'l1', 'the live one first, as the list picked it'
    assert c.get(f'/api/tasks/{tid}').json()['term']['sid'] == 'l1', "the same fact on the task's own read"


def test_a_walk_move_onto_a_task_is_the_touch_that_keeps_its_agent_open(desk, monkeypatch):
    """...AND THE TOUCH RIDES THE PRESS: a rail row read ahead is opened by the walk's move alone, so the move itself says the task is on screen
    (assistant_seen) and answers that it did - the page posted it as a request of its own beside every open."""
    s, tid, *_ = desk
    seen = []
    monkeypatch.setattr(server, 'assistant_seen', lambda t: seen.append(t) or {'warm': False})
    out = json.loads(server._walk_answer({'item': {'tid': tid, 'key': f'task:{tid}'}}, server.RailWalkBody(light=True), along=False).body)
    assert seen == [tid] and out['seen'] == tid
    out = json.loads(server._walk_answer({'item': {'key': 'msg:9'}}, server.RailWalkBody(light=True), along=False).body)
    assert seen == [tid] and 'seen' not in out, 'a row that is no task touches nothing'
    seen.clear(); c.get(f'/api/tasks/{tid}/open', params={'ahead': 1}); assert seen == [], 'a read ahead touches nothing'
    c.get(f'/api/tasks/{tid}/open'); assert seen == [tid], 'the open itself does'


def test_next_onto_a_task_asks_the_disk_nothing_per_card_or_line(desk, monkeypatch):
    """His live app, 2026-12-10 ("next and back buttons on tasks still takes a good 5 seconds"): opening a task resolved, through the disk, every
    folder each held read on it named - once for each place that asked (its reviews, the line of cards, the chat's pass) - and every one of its
    messages' folders; on Windows, 30% of an 11.6 s open. Open reads what was written: what the gate resolved as it held the read is never
    resolved again, and what is the same for every card is resolved once. Counted, never timed: 60 lines and 30 held reads, no resolve a card."""
    import os
    from taskuary import cardqueue
    s, tid, *_ = desk
    for k in range(30):
        p = {'action': 'shell_act', 'sid': 's1', 'turn': k, 'command': '', 'shell': 'Bash', 'cwd': '', 'what': f'Read the notes in proj{k}',
             'why': 'outside this task', 'where': '', 'reads': [f'/srv/northwind/proj{k}', f'/srv/northwind/proj{k}/docs']}
        s.add_review({'TaskId': tid, 'Kind': 'action', 'Status': 'dismissed' if k < 29 else 'pending', 'Origin': 'agent', 'Reason': 'held read',
                      'DraftText': json.dumps(p), **({'DecidedAt': '2026-12-09 09:00:00', 'DecidedBy': 'owner'} if k < 29 else {})})
    monkeypatch.setattr(cardqueue, 'FRESH', 0.0)          # ...every read of the line made afresh, as a write beside it leaves it
    from taskuary import chatlog
    chatlog.settled(30)                                   # ...the pass the cards' own writes queued is theirs, not the open's
    real, asked = os.path.realpath, []
    monkeypatch.setattr(os.path, 'realpath', lambda p, *a, **k: asked.append(p) or real(p, *a, **k))
    q = _traced(s, monkeypatch)
    c.get(f'/api/tasks/{tid}/open').raise_for_status(); chatlog.settled(30)
    for cx in (s.cx, s._rail_cx, *s._readers):
        if cx is not None: cx.set_trace_callback(None)
    assert len(asked) < 40, f'opening a task of 60 lines and 30 held reads resolved {len(asked)} paths'
    same, k = max((q.count(x), x) for x in set(q))
    assert same < 10, f'opening it ran one statement {same} times - a read a card: {k[:120]}'
