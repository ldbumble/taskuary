"""EVERY BUTTON SNAPPY WHILE AGENTS WORK (the owner, 2026-12-14: "i need next/back and all buttons instant.." - "i need this perfectly snappy.
test every button in the entire app." His log: Next and Back 0.3-3.5 s while agents were working, 0.1-0.5 s idle - presses waited on other work,
never on their own). Each class of press, on the cold rail's home (600 tasks, 3,000 FYI, sixty senders nobody trusted) - COUNTED, NEVER TIMED
(the owner, 2026-12-11: "Test the code not the speed"): what a press reads that it never needed (every held task, the whole rail), and what it
waits on that is another writer's. The stopwatch behind these is tests/processing/measure_press_latency.py; the table, docs/plans/button-latency.md.
Invented people only."""
import pytest
from fastapi.testclient import TestClient

from taskuary import origin, server
from tests.processing.test_cold_rail_after_restart import home, restarted  # noqa: F401 - the shared home

pytestmark = pytest.mark.timeout(300)
OWNER = {'X-Taskuary-Token': 'pytest-owner-token'}
c = TestClient(server.app)


def test_trust_judges_only_the_tasks_its_person_wrote_on(restarted, monkeypatch):
    """A TRUST IS A PERSON'S: the press remembers who wrote on its task (senders.vouch), so it can let go only a task one of them wrote on. It
    judged every held task in the home again - ~5,000 statements, a third of a second idle and over a second under an agent - to start the
    handful its person held. Here each of sixty strangers holds ten tasks: one press judges that person's, and starts every one of them."""
    s, tids = restarted
    held = [t for t in tids if s.get_task(t)['Status'] not in ('done', 'dropped') and origin.hold(s, t)]
    assert len(held) > 100, 'the home holds a stranger\'s words on most open tasks'
    pressed = held[0]
    sender = s.list_messages(pressed)[0]['FromEmail']
    theirs = sorted(t for t in held[1:] if any(m['FromEmail'] == sender for m in s.list_messages(t)))
    judged, starts, real = [], [], origin._hold
    monkeypatch.setattr(origin, '_hold', lambda st, tid, *a, **k: judged.append(tid) or real(st, tid, *a, **k))
    monkeypatch.setattr(server, '_trusted_starts', lambda tid, lifted=True: starts.append(tid) or 'started')
    r = c.post(f'/api/tasks/{pressed}/trust', headers=OWNER)
    assert r.status_code == 200 and r.json()['started'] == 'started', r.text
    assert sorted(r.json().get('released') or []) == theirs and sorted(starts) == sorted([pressed, *theirs]), 'every task of theirs started'
    assert set(judged) <= {pressed, *theirs}, f'the press judged {len(set(judged) - {pressed, *theirs})} tasks nobody on it wrote'
    assert all(origin.hold(s, t) for t in held if t not in (pressed, *theirs)), 'a task another stranger wrote stays held'


@pytest.mark.parametrize('press', ['open', 'remind'])
def test_a_press_that_looks_its_row_up_never_waits_on_another_writers_census(restarted, monkeypatch, press):
    """A row opened (walk/open) or a task put away from the table (Remind me) reads its one row by its key (funnel.next_item's keyed build). While
    an agent writes every few milliseconds the membership worker is never caught up, and the lookup waited for it - SETTLE_WAIT, twice: 3.2 s
    under load for a row already on his screen. The row is read as it stands; only a lookup that finds nothing it names waits."""
    import sys
    from taskuary import funnel, processing_all, railwalk
    s, tids = restarted
    funnel.pile(s)
    row = next(r for r in railwalk.line(railwalk._known(s)) if r.get('tid'))
    agent = next(t for t in tids if s.get_task(t)['Status'] == 'open' and t != int(row['tid']))
    s.add_comment(agent, 'agent', 'agent', 'still at the letters')          # ...an agent's line, its census not yet reconciled
    assert s.processing_reconcile_status()['pending'], 'the worker is behind the agent'
    waited, real = [], processing_all.wait_settled
    def wait(st, *a, **k):
        if 'processing_unread' in sys._getframe(1).f_code.co_filename: waited.append(1)
        return real(st, *a, **k)
    monkeypatch.setattr(processing_all, 'wait_settled', wait)
    if press == 'open': r = c.post('/api/walk/open', headers=OWNER, json={'key': row['key'], 'fyi': 50, 'light': True})
    else:
        monkeypatch.setattr(__import__('taskuary.concierge', fromlist=['on_table']), 'on_table',
                            lambda st, op: funnel.next_item(st, row['key'], include_surfaced=True) is not None)
        r = c.post(f"/api/tasks/{row['tid']}/remind", headers=OWNER, json={'until': '2027-01-04'})
    assert r.status_code == 200, r.text
    assert not waited, f'the press waited on the membership worker {len(waited)} times for a row it could read'
