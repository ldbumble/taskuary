"""The rail re-projects only the roots a write touched (processing_rail), and what it shows never differs
from a cold build. Every dirty table, written through the store AND through a second connection (another
process), must move the right card and leave every other projection the same object."""
import json, sqlite3
from datetime import datetime, timedelta

import pytest

from taskuary import funnel, taskstate, terminal, processing_rail
from taskuary.store import SQLiteStore

NOW = datetime(2026, 9, 17, 12, 0, 0)


@pytest.fixture
def db(tmp_path, monkeypatch):
    s = SQLiteStore(str(tmp_path / 'rail.db'))
    s.set_setting('calendar_enabled', '0', 'test')
    monkeypatch.setattr(terminal, 'live_sessions', lambda tail=0: [])
    s.reconcile_processing_membership()
    s.activate_processing_reads(fixed_now=NOW.isoformat(), live_state=[])
    funnel.invalidate()
    yield s
    funnel.invalidate()
    s.close()


def mail(s, n, *, tid=None, sent=None):
    return s.add_message({'ExternalId': f'rail:{n}', 'ConversationId': f'rail-thread:{n}', 'TaskId': tid,
                          'Channel': 'email', 'SourceName': 'fixture@example.test', 'FromName': f'Person {n}',
                          'FromEmail': f'p{n}@example.test', 'Subject': f'Rail {n}', 'BodyText': f'Body {n}',
                          'Status': 'filed', 'SentAt': sent or (NOW - timedelta(minutes=n)).strftime('%Y-%m-%d %H:%M:%S')})


def read(s, *, days=14, now=NOW):
    from taskuary import chatlog; chatlog.settled()     # ...the chat log's card worker writes on its own time (a task's judged origin): done before the rail is read
    s.reconcile_processing_membership()
    return s.processing_inventory_snapshot(fixed_now=now.isoformat(), live_state=[], display_only=True, history_days=days)


def cold(s, *, days=14, now=NOW):
    s._processing_display_cache = {}
    return read(s, days=days, now=now)


def by_member(snapshot, member):
    return next(i for i in snapshot['items'] if member in i['member_ids'])


def projections(snapshot):
    """item_id -> the projection object behind the reader copy (messages list identity stands in for it)"""
    return {i['item_id']: id(i['view']['messages']) for i in snapshot['items']}


def same_except(before, after, *changed):
    b, a = projections(before), projections(after)
    kept = set(b) & set(a) - set(changed)
    assert all(b[k] == a[k] for k in kept), 'an untouched root was re-projected'
    assert all(b[k] != a[k] for k in changed if k in b), 'the touched root was NOT re-projected'


def equal_to_cold(s, snapshot, **kw):
    fresh = cold(s, **kw)
    strip = lambda snap: [{k: v for k, v in i.items() if k != 'item'} for i in snap['items']]
    assert strip(snapshot) == strip(fresh) and snapshot['coverage'] == fresh['coverage']


def other(s):
    """A second connection: what a write from the sync process or the membership worker looks like."""
    cx = sqlite3.connect(s.cx.execute('PRAGMA database_list').fetchone()[2], timeout=5.0)
    cx.row_factory = sqlite3.Row
    return cx


def test_a_receipt_re_projects_one_root_and_the_rest_are_the_same_objects(db):
    mids = [mail(db, n) for n in range(1, 6)]
    first = read(db)
    target = by_member(first, f'message:{mids[2]}')
    funnel.settle(db, 'processing:' + target['item_id'], 'surfaced', read=True)
    second = read(db)
    same_except(first, second, target['item_id'])
    from taskuary.processing_reads import state
    assert state(by_member(second, f'message:{mids[2]}'), NOW)['unread'] is False
    equal_to_cold(db, second)


@pytest.mark.parametrize('write', [
    pytest.param(lambda s, mid, tid, pid: s._exec('UPDATE message SET Subject=? WHERE MessageId=?', ('Rail 3 (edited)', mid)), id='message'),
    pytest.param(lambda s, mid, tid, pid: s.update_task(tid, {'Status': 'in_progress'}, 'fixture'), id='task'),
    pytest.param(lambda s, mid, tid, pid: s.add_review({'TaskId': tid, 'MessageId': mid, 'Kind': 'reply', 'Status': 'pending', 'DraftText': 'D'}), id='review'),
    pytest.param(lambda s, mid, tid, pid: s.add_comment(tid, 'coding', 'agent', 'Finished.'), id='comment'),
    pytest.param(lambda s, mid, tid, pid: s.add_transcript(tid, 'sid-1', 'worked', agent='coding'), id='transcript'),
    pytest.param(lambda s, mid, tid, pid: s.set_funnel_state(f'processing:{pid}', 'surfaced'), id='funnel_state'),
    pytest.param(lambda s, mid, tid, pid: s.tag_task(tid, terminal.INTERRUPTED, True, 'shutdown'), id='task-tag'),
])
def test_each_kind_of_write_moves_its_card_and_only_its_card(db, write):
    mids = [mail(db, n) for n in range(1, 6)]
    tid = db.create_task({'Title': 'Rail task', 'Assignee': 'agent:coding', 'Kind': 'coding'}, 'fixture')
    db._exec('UPDATE message SET TaskId=? WHERE MessageId=?', (tid, mids[2]))
    first = read(db)
    target = by_member(first, f'message:{mids[2]}')
    write(db, mids[2], tid, target['item_id'])
    second = read(db)
    same_except(first, second, target['item_id'])
    equal_to_cold(db, second)


def test_a_write_from_another_process_is_seen_the_same_way(db):
    mids = [mail(db, n) for n in range(1, 6)]
    first = read(db)
    target = by_member(first, f'message:{mids[1]}')
    cx = other(db)
    cx.execute('UPDATE message SET Subject=? WHERE MessageId=?', ('Rail 2 (from the sync)', mids[1])); cx.commit(); cx.close()
    second = read(db)
    same_except(first, second, target['item_id'])
    assert by_member(second, f'message:{mids[1]}')['view']['messages'][0]['Subject'] == 'Rail 2 (from the sync)'
    equal_to_cold(db, second)


def test_nothing_written_means_nothing_re_projected_and_a_reconcile_pass_writes_nothing(db):
    [mail(db, n) for n in range(1, 4)]
    first = read(db)
    db.reconcile_processing_membership()          # a no-op pass: the census has nothing to file
    second = db.processing_inventory_snapshot(fixed_now=NOW.isoformat(), live_state=[], display_only=True, history_days=14)
    same_except(first, second)
    assert first['snapshot_revision'] == second['snapshot_revision']


def test_a_root_leaves_the_window_and_a_new_one_enters(db):
    old = mail(db, 1, sent='2020-01-01 09:00:00')
    db._exec('UPDATE message SET CreatedAt=? WHERE MessageId=?', ('2020-01-01 09:00:00', old))
    first = read(db)
    assert all(f'message:{old}' not in i['member_ids'] for i in first['items'])
    new = mail(db, 2)
    db._exec('UPDATE message SET CreatedAt=? WHERE MessageId=?', (NOW.strftime('%Y-%m-%d %H:%M:%S'), new))
    second = read(db)
    assert by_member(second, f'message:{new}')
    same_except(first, second)
    equal_to_cold(db, second)
    # ...and the window itself moving (a later day) rebuilds against the new cutoff
    later = read(db, now=NOW + timedelta(days=15))
    assert later['items'] == []


def test_a_trimmed_dirty_log_rebuilds_in_full_and_matches_a_cold_build(db):
    mids = [mail(db, n) for n in range(1, 4)]
    first = read(db)
    db._exec('UPDATE message SET Subject=? WHERE MessageId=?', ('Rail 1 (edited)', mids[0]))
    # the rows between the rail's mark and now vanish (what an ancient rail sees after a trim)
    db._exec('DELETE FROM processing_dirty_row WHERE Id > (SELECT MAX(Id) FROM processing_dirty_row) - 1')
    db._exec("INSERT INTO processing_dirty_row(Id, Kind, LocalId) VALUES ((SELECT MAX(Id) FROM processing_dirty_row) + 5, 'message', '999')")
    second = read(db)
    assert by_member(second, f'message:{mids[0]}')['view']['messages'][0]['Subject'] == 'Rail 1 (edited)'
    equal_to_cold(db, second)


def test_a_cache_hit_does_not_take_the_writer_lock(db):
    import threading
    mail(db, 1)
    read(db)
    done = threading.Event()
    with db.lock:
        threading.Thread(target=lambda: (db.processing_inventory_snapshot(
            fixed_now=NOW.isoformat(), live_state=[], display_only=True, history_days=14), done.set())).start()
        assert done.wait(0.5), 'a read with nothing new waited on the lock'


def test_a_setting_every_projection_reads_rebuilds_everything(db):
    [mail(db, n) for n in range(1, 4)]
    first = read(db)
    db.set_setting('funnel_hours', '48', 'fixture')
    second = read(db)
    b, a = projections(first), projections(second)
    assert all(b[k] != a[k] for k in b)


def test_dirty_rows_say_which_row_and_an_update_names_its_key_once(db):
    mid = mail(db, 1)
    db._exec('DELETE FROM processing_dirty_row')
    db._exec('UPDATE message SET Subject=? WHERE MessageId=?', ('once', mid))
    assert [tuple(r) for r in db.cx.execute('SELECT Kind, LocalId FROM processing_dirty_row')] == [('message', str(mid))]
    assert processing_rail.dirty_since(db.cx.cursor(), 0)[1] == [('message', str(mid))]


# ---- the pile cache stays warm through writes nothing on it reads (2026-10-12) -------------------------
def pile(s): return funnel.pile(s, observed=[], quiet=True)
def at(**kw): return (datetime.now() + timedelta(**kw)).isoformat(sep=' ', timespec='seconds')
def stamp(s, cid, col, value): s._exec(f'UPDATE connector SET {col}=? WHERE ConnectorId=?', (value, cid))


def test_a_healthy_connector_check_in_leaves_the_pile_warm(db):
    mail(db, 1)
    cid, first = db.get_connector_by_type('github')['ConnectorId'], pile(db)
    stamp(db, cid, 'LastSyncAt', '2026-01-01 00:00:00')                  # an old stamp, so the check-in below does write
    top = db.rail_top()
    db.touch_connector(cid)
    assert db.get_connector(cid)['LastSyncAt'] != '2026-01-01 00:00:00'
    assert db.rail_top() == top and pile(db) is first


def test_a_connector_that_starts_failing_still_moves_the_pile(db):
    mail(db, 1)
    cid, first = db.get_connector_by_type('github')['ConnectorId'], pile(db)
    db.touch_connector(cid, 'HTTP 404')
    assert pile(db) is not first
    second = pile(db)
    db.touch_connector(cid)                                              # ...and so does it coming back
    assert pile(db) is not second


@pytest.mark.parametrize('column, value', [('Active', 1), ('ConfigJson', '{"bulk": "rank"}'), ('Type', 'gitlab'), ('LastErrorAt', '2026-01-01')])
def test_a_column_the_pile_reads_still_leaves_a_dirty_row(db, column, value):
    cid, top = db.get_connector_by_type('github')['ConnectorId'], db.rail_top()
    stamp(db, cid, column, value)
    assert db.rail_top() > top


def test_a_failing_connectors_stamp_still_leaves_a_dirty_row(db):
    # a failing connector still leaves its dirty row (the rail's old 'stopped answering' row read it)
    cid = db.get_connector_by_type('github')['ConnectorId']
    stamp(db, cid, 'LastError', 'HTTP 404'); top = db.rail_top()
    stamp(db, cid, 'LastSyncAt', '2026-01-01 00:00:00')
    assert db.rail_top() > top


def test_the_trigger_names_every_connector_column_but_the_stamp(db):
    cols = {r[1] for r in db.cx.execute('PRAGMA table_info(connector)')}
    assert set(processing_rail.CONNECTOR_COLUMNS) == cols - {'LastSyncAt'}


def test_an_install_made_before_the_when_gets_it(tmp_path):
    """An install from before the row marks were one trigger a table (its rail trigger with no WHEN, the generation triggers beside it) has
    them taken off and today's put on as it opens; a second open leaves every trigger as it is."""
    path = str(tmp_path / 'old.db')
    s = SQLiteStore(path)
    s.cx.execute("CREATE TRIGGER rail_dirty_connector_update AFTER UPDATE ON connector BEGIN "
                 "INSERT INTO processing_dirty_row(Kind, LocalId) VALUES ('connector', NEW.ConnectorId); END")
    s.cx.execute("CREATE TRIGGER trust_gen_review_update AFTER UPDATE ON review BEGIN UPDATE change_gen SET Gen=Gen+1 WHERE Tbl='trust'; END")
    s.cx.commit(); s.close()
    s = SQLiteStore(path)
    triggers = lambda: {r[0]: r[1] for r in s.cx.execute("SELECT name, sql FROM sqlite_master WHERE type='trigger'")}
    before = triggers()
    assert not {'rail_dirty_connector_update', 'trust_gen_review_update'} & set(before)
    assert ' WHEN ' in before['row_marks_connector_update']
    s.close(); s = SQLiteStore(path)                                   # a second open leaves every trigger as it is
    assert triggers() == before
    s.close()


def test_a_check_in_that_changes_nothing_writes_nothing_for_a_while(db):
    cid = db.get_connector_by_type('github')['ConnectorId']
    get = lambda col: db.get_connector(cid)[col]
    stamp(db, cid, 'LastSyncAt', held := at(seconds=-10))
    db.touch_connector(cid); assert get('LastSyncAt') == held             # fresh: skipped
    stamp(db, cid, 'LastSyncAt', at(minutes=-5))
    db.touch_connector(cid); assert get('LastSyncAt') >= at(seconds=-5)   # stale: stamped
    stamp(db, cid, 'LastSyncAt', at(days=1))
    db.touch_connector(cid); assert get('LastSyncAt') < at(minutes=1)     # a stamp from the future does not hold it off
    db.touch_connector(cid, 'HTTP 500')
    stamp(db, cid, 'LastErrorAt', held := at(seconds=-10))
    db.touch_connector(cid, 'HTTP 500'); assert get('LastErrorAt') == held                            # the same error: skipped
    db.touch_connector(cid, 'HTTP 502'); assert (get('LastError'), get('LastErrorAt') > held) == ('HTTP 502', True)
    db.touch_connector(cid); assert get('LastError') is None                                          # recovery: always written


def test_the_assistants_bookkeeping_leaves_the_pile_warm(db):
    mail(db, 1)
    first = pile(db)
    for k in ('assistant_current:7', 'concierge_cli_sid:7', 'assistant_last_undo'): db.set_setting(k, 'x', 'assistant')
    assert pile(db) is first


@pytest.mark.parametrize('name', ['funnel_mutes', 'walk_started_at', 'meeting_grace_minutes'])
def test_a_setting_the_pile_reads_or_might_still_empties_it(db, name):
    mail(db, 1)
    first = pile(db)
    db.set_setting(name, '[]' if name == 'funnel_mutes' else '1', 'owner')
    assert pile(db) is not first


def test_threads_reading_the_rail_at_once_each_get_an_answer(db):
    # sqlite3 shares one cached statement per SQL text on a connection: two threads asking "anything new?" at once
    # reset each other's, and one got no row back - a 500 on the walk's table chip (2026-10-21)
    import threading
    for n in range(3): mail(db, n)
    def rail(): return db.processing_inventory_snapshot(fixed_now=NOW.isoformat(), live_state=[], display_only=True)
    rail()
    errs, go = [], threading.Event()
    def top():
        for _ in range(300): assert db.rail_top() is not None
    def show():
        for _ in range(60): assert rail()['items'] is not None
    def run(f):
        go.wait()
        try: f()
        except Exception as e: errs.append(e)
    def write():
        for n in range(3, 40): mail(db, n)
    ts = [threading.Thread(target=run, args=(f,)) for f in [top, show]*4 + [write]]
    for t in ts: t.start()
    go.set()
    for t in ts: t.join()
    assert not errs, errs[:3]


def test_a_change_to_one_task_re_presents_only_that_task_and_equals_a_full_rebuild(db, monkeypatch):
    """Every write anywhere re-read every task's state for the rail - a 2,000-line chat's alone ~1 s - and a busy home's rail took 35 s at
    p95 (the load run, 2026-11-24). A comment on one task re-presents that one; the rail is the one a build from nothing makes."""
    from taskuary import chatlog, taskstate
    tids = [db.create_task({'Title': f'Rail task {n}', 'Kind': 'reply', 'Status': 'open'}, 'fixture') for n in range(6)]
    for n, tid in enumerate(tids): mail(db, n, tid=tid)
    db.reconcile_processing_membership()
    asked, real = [], taskstate.status
    monkeypatch.setattr(taskstate, 'status', lambda s, t, *a, **k: asked.append(t['TaskId']) or real(s, t, *a, **k))
    shown = lambda p: [(i['key'], i['lane'], i.get('status')) for i in p['items']]
    funnel.pile(db, force=True)
    assert set(asked) == set(tids)
    assert chatlog.settled(30)                       # ...the worker's own write to each task (its origin) is in before it is read
    funnel.pile(db)                                  # ...the first read of each task's state keeps who started it (origin.of_task): a write
    asked.clear()
    db.add_comment(tids[2], 'coding', 'agent', 'Working on it.')
    got = funnel.pile(db)
    assert asked == [tids[2]], 'only the task written to is presented again'
    taskstate._KEPT.clear(); funnel.invalidate()
    assert shown(got) == shown(funnel.pile(db, force=True))



def _watch_states(db, monkeypatch):
    from taskuary import taskstate
    asked, real = [], taskstate.status
    monkeypatch.setattr(taskstate, 'status', lambda s, t, *a, **k: asked.append(t['TaskId']) or real(s, t, *a, **k))
    return asked


def _shown(p): return [(i['key'], i['lane'], i.get('status')) for i in p['items']]


def _same_as_cold(db, got):
    taskstate._KEPT.clear(); funnel.invalidate()
    assert _shown(got) == _shown(funnel.pile(db, force=True))


def test_a_queued_start_re_presents_its_task_in_the_next_rail_read(db, monkeypatch):
    """A queued start (dispatchq) left no change-log row, so the rail kept the task's old state: "Waiting its turn", a start that failed,
    Start now, showed up to PILE_EVERY late. The queue row is the task's, like every other row the rail reads."""
    tids = [db.create_task({'Title': f'Queue task {n}', 'Kind': 'general', 'Status': 'open', 'Assignee': 'agent:assistant'}, 'fixture')
            for n in range(3)]
    for n, tid in enumerate(tids): mail(db, n, tid=tid)
    db.reconcile_processing_membership()
    asked = _watch_states(db, monkeypatch)
    for write in (lambda t: db.enqueue_dispatch(t, None, 'assistant', 'every slot is busy'), lambda t: db.dispatch_failed(t, 'no CLI', permanent=True),
                  db.dispatch_retry, db.clear_dispatch):
        funnel.pile(db, force=True); funnel.pile(db); asked.clear()
        write(tids[1])
        got = funnel.pile(db)
        assert asked == [tids[1]], 'the queued task is presented again, and only it'
        _same_as_cold(db, got)


def test_a_turn_s_row_re_presents_its_task_and_what_it_holds_leaves_no_mark(db, monkeypatch):
    """A task's state is read off its turn's row (turnend, its one writer), and the row left no change-log row: a turn that began, was held
    at his card or ended kept the task's old state on the rail until some other write. Each change of its State is the task's own row, like
    every other the rail reads - and a step under it, written every few seconds while it works, is none."""
    from taskuary import chatlog, turnend
    tids = [db.create_task({'Title': f'Turn task {n}', 'Kind': 'general', 'Status': 'open', 'Assignee': 'agent:assistant'}, 'fixture') for n in range(3)]
    for n, tid in enumerate(tids): mail(db, n, tid=tid)
    db.reconcile_processing_membership()
    asked = _watch_states(db, monkeypatch)
    for write in (lambda t: turnend.begin(db, t, 't:1', {'started': 1.0, 'text': ''}), lambda t: turnend.working(db, t, 'sid'),
                  lambda t: turnend.close_row(db, t, 't:1', 'done')):
        chatlog.settled(); funnel.pile(db, force=True); funnel.pile(db); asked.clear()
        assert write(tids[1])
        got = funnel.pile(db)
        assert asked == [tids[1]], 'the task whose turn moved is presented again, and only it'
        _same_as_cold(db, got)
    turnend.begin(db, tids[1], 't:2', {'started': 2.0, 'text': ''}); chatlog.settled()
    marks = lambda: db.cx.execute("SELECT COUNT(*) FROM processing_dirty_row WHERE Tbl='chatlog'").fetchone()[0]
    was = marks()
    chatlog.step(db, tids[1], 'sid', 'a', {'k': 'said', 'text': 'Reading the thread'})             # ...its first step: the turn is at work
    chatlog.step(db, tids[1], 'sid', 'b', {'k': 'tool', 'name': 'search_messages', 'status': 'completed'})
    chatlog.step(db, tids[1], 'sid', 'b', {'k': 'tool', 'name': 'search_messages', 'status': 'completed', 'out': '2 found'})
    assert marks() == was + 1, 'starting -> working once; no step of it, and no change to a step, is a mark'


@pytest.mark.parametrize('scope', ['person', 'org'])
def test_a_trust_press_re_presents_every_task_it_lifts_in_the_next_rail_read(db, monkeypatch, scope):
    """The rail re-presents only the tasks a write named (railtail, 2026-11-24), and a trust is a person's or an organisation's (sender_trust,
    the trusted_orgs setting), never a task's row. The press is server._vouch's: the pressed task raised, the others its sender held judged
    again - each lifted task's own row moves, so none of them keeps its held state on the rail."""
    from taskuary import origin, senders
    from taskuary.ingest import HOLD_TAG
    db.set_setting('owner_email', 'alex@northwind.example', 'test')
    tids = [db.create_task({'Title': f'Held task {n}', 'Kind': 'general', 'Status': 'open', 'Assignee': 'agent:assistant'}, 'fixture')
            for n in range(3)]
    for n, tid in enumerate(tids):
        db.add_message({'ExternalId': f'held:{n}', 'ConversationId': f'held-thread:{n}', 'TaskId': tid, 'Channel': 'email',
                        'SourceName': 'alex@northwind.example', 'FromName': 'Gail Moreno', 'FromEmail': 'gail@vendor.example',
                        'Subject': f'Held {n}', 'BodyText': 'Please run the export.', 'Status': 'routed',
                        'SentAt': (NOW - timedelta(minutes=n)).strftime('%Y-%m-%d %H:%M:%S')})
        db.tag_task(tid, HOLD_TAG)
    db.reconcile_processing_membership()
    asked = _watch_states(db, monkeypatch)
    funnel.pile(db, force=True); funnel.pile(db)
    assert all(origin.hold(db, t) for t in tids), 'the sender holds every task'
    funnel.pile(db); asked.clear()
    was = origin.held_tasks(db, but=tids[0])
    if scope == 'org': senders.trust_org(db, tids[0], 'owner')
    else: origin.raise_to(db, tids[0], 'trusted', 'owner')
    assert sorted(origin.released(db, was)) == tids[1:]
    # ...and each lifted task's hold taken off by the start the press makes of it (server._trusted_starts): a read of the hold writes nothing
    for t in tids[1:]: db.tag_task(t, HOLD_TAG, on=False, actor='owner')
    got = funnel.pile(db)
    assert sorted(set(asked)) == tids, 'every task the press lifted is presented again'
    _same_as_cold(db, got)


# A WRITE RE-CARDS ONLY THE ROWS IT TOUCHED (perf, 2026-12-02): an agent at work writes a comment, a transcript or a run every few seconds, and each
# one counted the census and walked the window again and made every Advisor line's and report's card again. Those writes move their task's card
# alone (processing_rail.CARD_ONLY); every other write still drops what it can have moved.
def _world(db):
    """Alex's rail: Erin's and Gail's tasks with mail, a pending reply, a report run, an Advisor line about Gail's task and a stranger's fyi."""
    db.set_setting('owner_email', 'alex@northwind.example', 'test')
    tids = [db.create_task({'Title': t, 'Kind': 'general', 'Status': 'open', 'OriginBase': 'owner'}, 'fixture')
            for t in ('Payworth renewal with Erin', 'Trainly seats with Gail', 'Spendly export')]
    mids = [db.add_message({'ExternalId': f'w:{n}', 'ConversationId': f'w-thread:{n}', 'TaskId': tid, 'Channel': 'email', 'Status': 'routed',
                            'SourceName': 'alex@northwind.example', 'FromName': who.split('@')[0].title(), 'FromEmail': who, 'Subject': f'Thread {n}',
                            'BodyText': 'Can you look at this?', 'SentAt': (NOW - timedelta(minutes=n)).strftime('%Y-%m-%d %H:%M:%S')})
            for n, (tid, who) in enumerate(zip(tids, ('erin@northwind.example', 'gail@northwind.example', 'ray@northwind.example')))]
    db.add_review({'TaskId': tids[0], 'MessageId': mids[0], 'Kind': 'reply', 'Status': 'pending', 'DraftText': 'Hi Erin - done. Alex'})
    db.add_message({'ExternalId': 'w:report', 'ConversationId': 'w-report', 'Channel': 'report', 'Status': 'feed', 'SourceName': 'Nightly job check',
                    'FromName': 'Nightly job check', 'Subject': 'Nightly job check', 'BodyText': '3 rows', 'SentAt': NOW.strftime('%Y-%m-%d %H:%M:%S')})
    stamp = NOW.strftime('%Y-%m-%d %H:%M:%S')
    db.upsert_idea({'key': 'lookout:seats', 'kind': 'money', 'text': 'Trainly seats renew at a higher price', 'sig': 'lookout:seats',
                    'action': {'type': 'lookout', 'family': 'money', 'window': 'seats', 'whole': True, 'tid': tids[1]}}, stamp)
    db.upsert_idea({'key': 'lookout:spend', 'kind': 'money', 'text': 'Spendly charges twice for one seat', 'sig': 'lookout:spend',
                    'action': {'type': 'lookout', 'family': 'money', 'window': 'spend', 'whole': True}}, stamp)
    mail(db, 9)
    db.reconcile_processing_membership()
    return tids


def _cards(db):
    from taskuary import processing_unread, chatlog
    chatlog.settled()                                   # ...the chat log's card worker writes on its own time (a task's judged origin)
    db.reconcile_processing_membership()
    return json.loads(json.dumps(processing_unread.build(db, now=NOW, live_state=[], include_read=True)['items'], sort_keys=True, default=str))


def _cold_cards(db):
    from taskuary import processing_unread
    from taskuary import processing_all
    processing_all._ROWS.clear(); processing_all._OPENINGS = {}
    processing_unread._CARDS.clear(); funnel.invalidate(); db._processing_display_cache = {}
    return _cards(db)


def test_the_rail_built_write_by_write_is_the_rail_built_whole(db):
    tids = _world(db)
    first = _cards(db)
    assert {c['kind'] for c in first} >= {'idea', 'report', 'review'}, 'the world is missing a kind of row, so this proves less'
    idea = db._one("SELECT IdeaId FROM idea WHERE Key='lookout:spend'")['IdeaId']
    for write in (lambda: db.add_comment(tids[0], 'coding', 'agent', 'Drafted the reply.'),
                  lambda: db.add_transcript(tids[1], 'sid-1', 'looked at the seats', agent='general'),
                  lambda: db.start_run(tids[2], 'general', 'export it', 'owner'),
                  lambda: db.add_comment(tids[1], 'general', 'agent', 'Asked Gail for the count.'),
                  lambda: db.update_task(tids[1], {'Status': 'waiting'}, 'fixture'),
                  lambda: db.set_idea_status(idea, 'snoozed', 'owner', '2026-09-20 09:00:00'),
                  lambda: db.add_comment(tids[2], 'general', 'agent', 'Export running.'),
                  lambda: mail(db, 10, tid=tids[2]),
                  lambda: db.set_idea_status(idea, 'open', 'owner'),
                  lambda: db.add_transcript(tids[0], 'sid-2', 'sent nothing yet', agent='general')):
        write()
        assert _cards(db) == _cold_cards(db)


def test_a_comment_on_one_task_re_cards_one_row_and_counts_no_census(db, monkeypatch):
    from taskuary import processing_unread
    from taskuary.store import SQLiteStore
    tids = _world(db)
    _cards(db)
    made, census, card_for, coverage = [], [], processing_unread.card_for, SQLiteStore._rail_coverage
    monkeypatch.setattr(processing_unread, 'card_for', lambda *a, **k: made.append(a[1]['item_id']) or card_for(*a, **k))
    monkeypatch.setattr(SQLiteStore, '_rail_coverage', lambda *a, **k: census.append(1) or coverage(*a, **k))
    db.add_comment(tids[0], 'coding', 'agent', 'Drafted the reply.')
    got = _cards(db)
    assert len(made) == 1, f'a comment on one task made {len(made)} cards again'
    assert not census, 'a comment counted the census again'
    assert got == _cold_cards(db)


# A SYNC'S WRITES ARE READ IN A FEW STATEMENTS, BY INDEX (the frozen-copy walk, 2026-12-08): the roots a write touched were two reads per written
# row, each member read a scan of the table (its index is only the live rows), three times a rebuild - a sync of a few dozen mails made every
# rail read after it seconds. Counted in statements and in SQLite's own steps, never timed.
def test_the_roots_a_sync_touched_are_read_in_a_few_indexed_statements(db):
    mids = [mail(db, n) for n in range(80)]
    db.reconcile_processing_membership()
    rows = [('message', str(m)) for m in mids]
    want = {r[0] for m in mids for r in db.cx.execute("SELECT ItemId FROM processing_member WHERE EntityKind='message' AND LocalId=?", (str(m),))}
    said, steps = [], []
    db.cx.set_trace_callback(said.append); db.cx.set_progress_handler(lambda: steps.append(1), 100)
    try: roots, structural = processing_rail.touched(db.cx.cursor(), rows, lambda i: i)
    finally: db.cx.set_trace_callback(None); db.cx.set_progress_handler(None, 0)
    assert roots == want and len(want) == 80 and not structural
    assert len(said) <= 2, f'80 written rows read in {len(said)} statements - a read per row'
    assert len(steps) < 120, f'80 written rows read in ~{len(steps) * 100} SQLite steps - a scan per row'


# A READ AFTER ONE WRITE ASKS ABOUT WHAT THAT WRITE NAMED (a replay of real tasks, 2026-12-09): an agent at work moves its task's status and a
# sync files a mail every few seconds, and each such write made the next read of the rail walk every message for the window and count every
# source row for the census - the pile 5-17 s, eight times in one run. The window and the census are kept by root and by row, and a write
# re-asks only its own. Counted in SQLite's own steps, never timed: the same write on a home ten times the size costs the same read.
def _steps_of_a_read_after(db, write):
    from taskuary import chatlog
    assert chatlog.settled(30); read(db)
    write()
    # ...a mail's task judged by the chat log's worker (origin.judge) as the write's own pass: its write is the write's, never the read's
    assert chatlog.settled(30); db.reconcile_processing_membership()
    steps = []
    for cx in db._readers: cx.set_progress_handler(lambda: steps.append(1), 100)
    try: got = db.processing_inventory_snapshot(fixed_now=NOW.isoformat(), live_state=[], display_only=True, history_days=14)
    finally:
        for cx in db._readers: cx.set_progress_handler(None, 0)
    equal_to_cold(db, got)
    return len(steps)


@pytest.mark.parametrize('write', [
    pytest.param(lambda s, tid: s.update_task(tid, {'Status': 'in_progress'}, 'fixture'), id='a task moves on'),
    pytest.param(lambda s, tid: mail(s, 9001, tid=tid), id='a mail arrives'),
    pytest.param(lambda s, tid: s.update_task(tid, {'Status': 'done'}, 'fixture'), id='a task is done'),
])
def test_a_read_after_one_write_costs_the_same_on_a_home_ten_times_the_size(db, write):
    def home(first, n):
        for i in range(first, first + n): mail(db, i)
        tid = db.create_task({'Title': f'Rail task {first}', 'Assignee': 'agent:coding', 'Kind': 'coding'}, 'fixture')
        mail(db, first + n, tid=tid)
        return tid
    small = _steps_of_a_read_after(db, lambda tid=home(0, 30): write(db, tid))
    big = _steps_of_a_read_after(db, lambda tid=home(1000, 300): write(db, tid))
    assert big <= small * 2 + 20, f'one write was read in ~{small * 100} SQLite steps on a small home and ~{big * 100} on one ten times its size'


def test_an_item_folded_into_one_outside_the_window_is_the_rail_built_whole(db):
    old, new = mail(db, 1, sent='2020-01-01 09:00:00'), mail(db, 2)
    db._exec('UPDATE message SET CreatedAt=? WHERE MessageId=?', ('2020-01-01 09:00:00', old))
    first = read(db)
    item = lambda m: db._one("SELECT ItemId FROM processing_member WHERE EntityKind='message' AND LocalId=? AND RetiredAt IS NULL", (str(m),))['ItemId']
    was, into = item(new), item(old)
    assert into not in projections(first) and was in projections(first)
    cx = other(db)                                     # ...the membership worker's own connection
    cx.execute('UPDATE processing_item SET RedirectItemId=? WHERE ItemId=?', (into, was)); cx.commit(); cx.close()
    got = db.processing_inventory_snapshot(fixed_now=NOW.isoformat(), live_state=[], display_only=True, history_days=14)
    assert was not in projections(got)
    equal_to_cold(db, got)


@pytest.mark.parametrize('write', [
    pytest.param(lambda s, tid: s.add_transcript(tid, 'sid-1', 'a step', agent='coding'), id='transcript'),
    pytest.param(lambda s, tid: s.add_comment(tid, 'coding', 'agent', 'Found it.'), id='comment'),
])
def test_an_agent_s_step_cards_again_only_the_rows_that_read_its_task(db, write, monkeypatch):
    """The replay on his data, 2026-12-09: every line, comment and run an agent wrote rebuilt all ~380 rows of the rail - 0.6-1.2 s a read on
    a quiet copy, 5-27 s under load - for the one row that moved. The pile after such a write is the last one with that task's rows made
    again, and it reads exactly as a whole build does."""
    from taskuary import processing_unread
    [mail(db, n) for n in range(1, 7)]
    tids = [db.create_task({'Title': f'Rail task {n}', 'Assignee': 'agent:coding', 'Kind': 'coding'}, 'fixture') for n in range(3)]
    for t, n in zip(tids, (2, 3, 4)): db._exec('UPDATE message SET TaskId=? WHERE ExternalId=?', (t, f'rail:{n}'))
    # ...the home as the chat log's worker leaves it: each task judged (origin.judge) as the pass its mail's routing queues - the bare UPDATE
    # above queued none, and the step's own pass judged its task first, a write the rail reads
    from taskuary import chatlog, origin
    for t in tids: origin.judge(db, t)
    assert chatlog.settled(30); db.reconcile_processing_membership()
    funnel.pile(db, force=True)
    before = {id(i) for i in funnel.known(db)['items']}
    labelled, attach = [], funnel._attach
    monkeypatch.setattr(funnel, '_attach', lambda i: labelled.append(id(i)) or attach(i))
    carded, real = [], processing_unread._card
    monkeypatch.setattr(processing_unread, '_card', lambda store, kept, item, *a: carded.append(item['item_id']) or real(store, kept, item, *a))
    write(db, tids[1])
    assert chatlog.settled(30); db.reconcile_processing_membership()
    patched = funnel.pile(db)
    assert not before.intersection(labelled)
    assert len(set(carded)) == 1, f'{len(set(carded))} rows carded again for one task\'s step'
    shown = lambda p: [(i['key'], i['lane'], i['title'], i['unread'], i.get('tid'), i.get('shows')) for i in p['items']]
    funnel.invalidate(); whole = funnel.pile(db, force=True)
    assert shown(patched) == shown(whole) and patched['counts'] == whole['counts']


def test_a_forced_read_of_a_rail_nothing_moved_under_builds_nothing(db, monkeypatch):
    """The replay on his data, 2026-12-09 [root d4dda2f6]: the page's force=1 polls rebuilt the whole rail each time, 3 s apiece while
    nothing had changed. Fresh is what the dirty rows and the workers say; a write still makes the next forced read build."""
    [mail(db, n) for n in range(1, 4)]
    funnel.invalidate(); funnel.pile(db, force=True)
    built, real = [], funnel.build
    monkeypatch.setattr(funnel, 'build', lambda *a, **k: built.append(k.get('keys')) or real(*a, **k))
    for _ in range(3): funnel.pile(db, force=True)
    assert built == [], f'{len(built)} builds for forced reads of an unmoved rail'
    mail(db, 9); funnel.pile(db, force=True)
    assert built, 'a write did not move a forced read'



def test_card_and_dependencies_share_one_eligibility_check_per_row(db, monkeypatch):
    from taskuary import processing_unread as unread
    for n in range(5): mail(db, n)
    db.reconcile_processing_membership()
    original, calls = unread._keepable, []
    def counted(item, live):
        calls.append(item['item_id'])
        return original(item, live)
    monkeypatch.setattr(unread, '_keepable', counted)
    rail = unread.build(db, now=NOW, live_state=[])
    assert len(calls) == len(set(calls)) == 5
    assert {row['key'] for row in rail['items']} <= unread.reads_of(db).keys()


@pytest.mark.parametrize('size', [0, 1, 4, 17])
def test_incremental_order_matches_full_sort_after_replacement_removal_and_arrival(size):
    rows = [{'key': f'task:{n}', 'tid': n, 'lane': 'yours', 'arrived_at': f'2026-09-{n%9+1:02} 10:00:00'} for n in range(1, 41)]
    full = funnel._order(rows)
    before = list(full)
    updates = {r['key']: dict(r, lane='fyi', arrived_at='2026-09-01 10:00:00') for r in rows[:size]}
    if size: updates['task:41'] = dict(rows[0], key='task:41', tid=41)
    gone = {'task:35', 'task:36'}
    expected = funnel._order([r for r in full if r['key'] not in gone | updates.keys()] + list(updates.values()))
    assert funnel._replace_sorted(full, gone, updates) == expected
    assert full == before


# WHAT ONE WRITE MAKES AGAIN (his live app, 2026-12-31: /pile 4 s, and every cheap read beside it waiting for the interpreter it held): each new
# mail made every row, cut every body's opening, parsed the written ids once an item and followed every item to its root. Counted, never timed.
def test_a_new_mail_makes_its_own_row_again_and_no_other(db, monkeypatch):
    from taskuary import processing_all, processing_unread
    _world(db); [mail(db, n) for n in range(20, 50)]
    _cards(db)
    made, cut, row, lines = [], [], processing_all.message_row, processing_all._lead_lines
    monkeypatch.setattr(processing_all, 'message_row', lambda m, *a, **k: made.append(m['MessageId']) or row(m, *a, **k))
    monkeypatch.setattr(processing_all, '_lead_lines', lambda head: cut.append(head) or lines(head))
    mid = mail(db, 90)
    got = _cards(db)
    assert set(made) == {mid}, f'one mail made {len(set(made))} rows again'
    assert len(cut) <= 1, f'one mail had {len(cut)} openings read again'
    monkeypatch.undo()
    assert got == _cold_cards(db)


def test_a_new_mail_finds_no_other_items_root_again_and_parses_what_was_written_once(db, monkeypatch):
    from taskuary import store as store_mod
    def cost(n):
        for i in range(n, n + 40): mail(db, i)
        read(db)
        followed, parsed, follow, loads = [], [], processing_rail.follow, json.loads
        with monkeypatch.context() as m:
            m.setattr(processing_rail, 'follow', lambda *a: followed.append(1) or follow(*a))
            m.setattr(store_mod.json, 'loads', lambda *a, **k: parsed.append(1) or loads(*a, **k))
            mail(db, n + 45); read(db)
        return len(followed), len(parsed)
    small, big = cost(100), cost(200)
    assert big[0] <= small[0] and big[1] <= small[1], f'forty more items on the rail cost a new mail more: {small} -> {big} (roots followed, parses)'
    assert read(db)['items'] == cold(db)['items']


def test_an_item_folded_into_another_is_followed_again(db):
    a, b = mail(db, 1), mail(db, 2)
    read(db)
    ids = [r['ItemId'] for m in (a, b) for r in db._rows("SELECT ItemId FROM processing_member WHERE EntityKind='message' AND LocalId=?", (str(m),))]
    db.merge_processing_items(ids[0], ids[1])
    got = read(db)
    assert got['items'] == cold(db)['items'] and by_member(got, f'message:{a}')['item_id'] == ids[1]


def test_filtered_lookups_respect_the_compact_query_cache_limit(db, monkeypatch):
    from taskuary import processing_all
    mail(db, 1)
    snap = read(db)
    monkeypatch.setattr(processing_all, '_ROWS', {})
    for n in range(processing_all.ROWS_ASKED + 2):
        query = processing_all.normalize_query(source=f'Inbox {n}')
        processing_all.compact_inventory(snap, query, keep=lambda item: True)
    assert len(processing_all._ROWS) == processing_all.ROWS_ASKED


def test_a_row_kept_is_made_again_when_only_the_clock_moved_it(db):
    """Nothing written: a mail ages out of the window, a Later comes due. A row kept past either is a row that is not so."""
    from taskuary import processing_all, processing_unread
    old, new = mail(db, 1), mail(db, 2)
    db._exec('UPDATE message SET CreatedAt=? WHERE MessageId=?', ((NOW - timedelta(days=13, hours=20)).strftime('%Y-%m-%d %H:%M:%S'), old))
    db._exec('UPDATE message SET CreatedAt=? WHERE MessageId=?', (NOW.strftime('%Y-%m-%d %H:%M:%S'), new))
    snap = read(db)
    ask = lambda at: {r['open_target']['id'] for r in processing_all.compact_inventory({**snap, 'as_of': at.isoformat()}, processing_all.normalize_query())[0]}
    assert ask(NOW) == {old, new}
    assert ask(NOW + timedelta(hours=8)) == {new}, 'a mail stayed on the rail past its window'
    db.set_funnel_state(f'msg:{new}', 'later', until=(NOW + timedelta(hours=1)).isoformat())
    late = lambda at: [r['row']['Deferred'] for r in processing_all.compact_inventory(
        {**read(db), 'as_of': at.isoformat()}, processing_all.normalize_query(), include_excluded=True)[0] if r['open_target']['id'] == new]
    assert (late(NOW), late(NOW + timedelta(hours=2))) == ([True], [False]), 'a Later that came due was still put away'
