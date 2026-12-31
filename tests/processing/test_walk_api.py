"""THE WALK'S ROUTES (railwalk, 2026-10-30) - what the selection token and its reservation used to guarantee, kept by `from_key` and the
press id: a press acts on the row the page showed, a write landing mid-press never refuses it ("i hate the next list changed", the owner,
2026-10-26), a repeated press is one answer and one line, and the row the rail says is below (walk.below) is the row the press brings.
Replaces the PW-050/PW-118 reservation tests (processing_navigation.reserve, funnel_selection) with the machinery they guarded gone."""
from datetime import datetime
import json
import threading
import time

import pytest
from fastapi.testclient import TestClient

from taskuary import chatlog, concierge, funnel, general, railwalk, server, terminal
from taskuary.store import SQLiteStore


def task(db, n):
    tid = db.create_task({'Title': f'Synthetic walk {n}', 'Status': 'open'}, 'fixture')
    mid = db.add_message({'TaskId': tid, 'Channel': 'email', 'Status': 'filed', 'Subject': f'Synthetic source {n}', 'BodyText': f'Body {n}',
                          'ExternalId': f'walk-api:{n}', 'ConversationId': f'walk-api-thread:{n}', 'SentAt': datetime.now().isoformat(sep=' ')})
    rid = db.add_review({'TaskId': tid, 'MessageId': mid, 'Kind': 'reply', 'Status': 'pending', 'DraftText': f'Draft {n}'})
    return tid, rid


@pytest.fixture
def api(tmp_path, monkeypatch):
    db = SQLiteStore(str(tmp_path / 'walk.db'))
    monkeypatch.setattr(server, 'store', db)
    monkeypatch.setattr(terminal, 'live_sessions', lambda **kwargs: [])
    monkeypatch.setattr(funnel, 'announce', lambda store: [])
    monkeypatch.setattr(funnel, 'alerts', lambda *args: [])
    monkeypatch.setattr(concierge, 'INTRO_AI', False)
    funnel.invalidate()
    for n in (1, 2, 3): task(db, n)
    assert chatlog.settled(30)                                            # ...the worker's rows for them are in before a press is counted
    client = TestClient(server.app)
    before = set(threading.enumerate())
    try:
        yield db, client
    finally:
        client.close()
        deadline = time.monotonic() + 20                                  # every thread the routes started ends before the close
        while time.monotonic() < deadline:
            left = [t for t in threading.enumerate() if t not in before and t.daemon and t.is_alive()]
            if not left: break
            for t in left:
                try: t.join(timeout=max(0.1, deadline - time.monotonic()))
                except RuntimeError: time.sleep(.01)                      # the sleep is the point: a yield to a thread made but not yet started (join refuses it)
        funnel.invalidate()
        db.close()


def lines(db): return len(concierge.history(db, general.dock_task(db)[0]['TaskId']))


def post(client, path, **body):
    r = client.post(path, json=body)
    assert r.status_code == 200, r.text
    return r.json()


def test_the_rail_carries_the_walk_and_the_row_below_is_the_row_the_press_brings(api):
    db, client = api
    first = post(client, '/api/walk/start')
    walk = client.get('/api/funnel/pile', params={'force': True}).json()['walk']
    assert walk['on'] == first['item']['key'] and walk['behind'] is None
    from unittest import mock
    from taskuary import funnel
    with mock.patch.object(funnel, 'build', wraps=funnel.build) as built:
        done = post(client, '/api/walk/next', from_key=first['item']['key'])
    assert done['item']['key'] == walk['below'], 'the key the rail carried is the row Next brought'
    # ...and the walk's word rides in the answer itself, off the rows the move held: no press builds the rail to carry it (2026-12-10)
    assert done['walk']['behind']['key'] == first['item']['key'] and 'below' in done['walk'], 'the answer says where the walk stands, behind and below'
    # ...and an answer not asked `light` (the phone, an older page) still carries the rail as the move left it: the one last built, with the
    # rows the move held - and, where the move wrote under it, what it wrote, so a page that reads stamps reads the rail behind. A press on
    # the desk keeps no line of the Assistant's (railwalk._present, 2026-12-14), so the rail it carries may be the warm one, whole
    assert done['pile']['walk'] == done['walk'] and ('wrote' in done or funnel.warm(db)), 'the rail rides along with the walk as the move left it'
    assert built.call_count == 0, 'the press built the rail to carry it'


def test_a_write_landing_mid_press_never_refuses_it(api):
    db, client = api
    first = post(client, '/api/walk/start')
    below = client.get('/api/funnel/pile', params={'force': True}).json()['walk']['below']
    task(db, 4)                                                           # mail lands while the press is on its way
    db.save_review_draft(db.list_reviews('pending')[0]['ReviewId'], 'A draft rewritten under the press')
    done = post(client, '/api/walk/next', from_key=first['item']['key'])
    assert done['item']['key'] == below, 'the row below the one the page showed, whatever moved'


def test_a_repeated_press_is_one_answer_and_no_line(api):
    """...and a press on the desk keeps no line of the Assistant's at all (railwalk._present; the owner, 2026-12-14: "It's just a way to
    navigate"): the retry is the first press's answer, and neither wrote one."""
    db, client = api
    first = post(client, '/api/walk/start')
    n = lines(db)
    one = post(client, '/api/walk/next', from_key=first['item']['key'], press='walk-api-repeat')
    two = post(client, '/api/walk/next', from_key=first['item']['key'], press='walk-api-repeat')
    assert one['item']['key'] == two['item']['key'] and one['answer_hash'] == two['answer_hash']
    assert lines(db) == n, 'a press on the desk, or its retry, wrote a line'


def test_a_row_its_agent_closes_on_screen_goes_back_to_what_was_there_before_it(api):
    """2026-12-28: he was on the last task, its agent finished and closed it, and Back opened the task he had closed before. And a closed task
    opened by name goes back the same way: one rule, whatever is on screen (2026-12-31)."""
    db, client = api
    first = post(client, '/api/walk/start')
    second = post(client, '/api/walk/next', from_key=first['item']['key'])
    assert second['item']['tid']
    db.update_task(second['item']['tid'], {'Status': 'done'}, 'agent')
    walk = client.get('/api/funnel/pile', params={'force': True}).json()['walk']
    assert (walk['on'], walk['behind']['key']) == (second['item']['key'], first['item']['key'])
    assert post(client, '/api/walk/back', from_key=second['item']['key'])['item']['key'] == first['item']['key']
    closed = post(client, '/api/walk/open', key=f"task:{second['item']['tid']}")
    assert closed['item']['closed'] and closed['walk']['behind']['key'] == first['item']['key']


def test_back_takes_the_step_the_page_names_and_says_a_thing_that_is_gone(api):
    """The page draws Back's step at the press and names it (`key`), so presses faster than the answers are each their own step - and a step that
    can no longer be opened is said, as a click on it is."""
    db, client = api
    a = post(client, '/api/walk/start')['item']['key']
    b = post(client, '/api/walk/next', from_key=a)['item']['key']
    c = post(client, '/api/walk/next', from_key=b)['item']['key']
    assert post(client, '/api/walk/back', key=a)['item']['key'] == a, 'two presses in one: the first step, not the one between'
    assert client.get('/api/funnel/pile', params={'force': True}).json()['walk']['behind'] is None
    assert post(client, '/api/walk/back', key=b)['item']['key'] == b, 'an answer that lands out of its order still shows what its press drew'
    gone = post(client, '/api/walk/back', key='task:99999')
    assert gone['item'] is None and gone['say'] and gone['walk']['on'] == b and c not in (a, b)


def test_back_at_the_top_moves_nothing_and_back_writes_no_read(api):
    db, client = api
    first = post(client, '/api/walk/start')
    top = post(client, '/api/walk/back', from_key=first['item']['key'])
    assert top['item'] is None and top['top'] and top['walk']['on'] == first['item']['key']
    second = post(client, '/api/walk/next', from_key=first['item']['key'])
    states = db.funnel_states()
    back = post(client, '/api/walk/back', from_key=second['item']['key'])
    assert back['item']['key'] == first['item']['key'] and db.funnel_states() == states


def test_the_concierge_next_is_a_wrapper_of_the_walk(api):
    """/api/concierge/next delegates to railwalk during the migration (spec 4)."""
    db, client = api
    first = post(client, '/api/concierge/next', from_key=None)
    assert first['item'] and first['walk']['on'] == first['item']['key']


def cold(db, monkeypatch):
    "A rail nobody has built or holds (a relaunch, a write since) - and every build from here on, with whether the store's one transaction was open."
    funnel.invalidate(); railwalk._HAND.clear()
    built, real = [], funnel.build
    monkeypatch.setattr(funnel, 'build', lambda store, *a, **k: (built.append(bool(store.cx.__dict__.get('held') and store.lock._is_owned())), real(store, *a, **k))[1])
    return built


def test_next_with_no_row_on_screen_reads_a_cold_rail_before_its_transaction(api, monkeypatch):
    """gap-review-2, gap-speed 1: Next opened its one transaction, then built the rail inside it and read it empty - "Nothing's waiting."
    over a full rail. The rail is read first, and no build runs with the transaction open."""
    db, _ = api
    built = cold(db, monkeypatch)
    out = railwalk.next(db)
    assert out['item'] and out['walk']['on'] == out['item']['key'] and not out.get('ended'), 'a full rail read as empty'
    assert built and not any(built), 'the rail was built inside the move\'s transaction'
    built = cold(db, monkeypatch)                                         # ...and with a row on screen, cold again
    two = railwalk.next(db, out['item']['key'])
    assert two['item'] and two['item']['key'] != out['item']['key'] and built and not any(built)


def test_back_never_builds_the_rail_under_the_stores_lock(api, monkeypatch):
    "gap-review-2, gap-speed 2: Back built the rail inside its transaction - every other writer waited out the build behind the store's lock."
    db, _ = api
    first = railwalk.start(db)
    second = railwalk.next(db, first['item']['key'])
    built = cold(db, monkeypatch)
    back = railwalk.back(db, second['item']['key'])
    assert back['item'] and back['item']['key'] == first['item']['key']
    assert not any(built), 'the rail was built with the store\'s one transaction open'      # ...here Back answers off the rail known: it builds none at all


def test_leave_closes_and_brings_the_row_that_was_below(api):
    db, client = api
    first = post(client, '/api/walk/start')
    below = client.get('/api/funnel/pile', params={'force': True}).json()['walk']['below']
    out = post(client, '/api/walk/leave', key=first['item']['key'], how='done')
    assert out['item']['key'] == below
    assert db.get_task(first['item']['tid'])['Status'] == 'done'
    assert client.post('/api/walk/leave', json={'key': first['item']['key']}).status_code == 422
