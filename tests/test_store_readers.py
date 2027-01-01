"""READERS OFF THE WRITER'S LOCK (2026-10-28): the console showed 6-8 requests at a time waiting 1-3 s on store.lock behind the
membership census - a setting, the connector list, the owner's name, a pile's ~500 small reads. What this pins:
  - a plain read runs on a reader connection: it sees every committed write, never another thread's open transaction, and
    never waits for the writer; the thread holding the writer reads its own transaction; writers still go one at a time
  - the census reads and plans off the writer and applies its writes in short turns, each only when nothing it read has
    moved since - its answer the same as a census under one lock, write for write, and a press waits one turn at most
  - the worker runs at most one census per CENSUS_EVERY while mail lands, and a new message still settles within it
  - a slow wait is logged once a minute per call site, with the rest counted
  - a pile built on a big store does not wait for a held writer
"""
import itertools, sqlite3, threading, time
from datetime import datetime, timedelta
from unittest import mock

import pytest
from loguru import logger

from taskuary import funnel, processing_all, processing_membership as pm, store as store_mod, terminal
from taskuary.store import SQLiteStore
from tests.waiting import until


@pytest.fixture
def s(tmp_path):
    st = SQLiteStore(str(tmp_path / 'readers.db'))
    yield st
    st.close()


def hold(st, most=5.0):
    "Another thread on the writer's lock, inside an open write transaction, until released."
    held, release = threading.Event(), threading.Event()
    def run():
        with st.lock:
            st.cx.execute('BEGIN IMMEDIATE'); st.cx.execute("INSERT INTO setting(Name, Value) VALUES ('uncommitted', 'x')")
            held.set(); release.wait(most); st.cx.rollback()
    t = threading.Thread(target=run, daemon=True); t.start(); held.wait(2)
    return release, t


def held_elsewhere(st):
    "Another thread still sits on the writer's lock - so whatever just answered did not wait it out (counted, never timed)."
    if not st.lock.acquire(blocking=False): return True
    st.lock.release(); return False


def mail(st, n, tid=None, status='new'):
    return st.add_message({'ExternalId': f'r:{n}', 'ConversationId': f'thread:{n}', 'TaskId': tid, 'Channel': 'email',
                           'FromName': 'Erin Blake', 'FromEmail': 'erin@northwind.example', 'Subject': f'Subject {n}',
                           'BodyText': 'x', 'Status': status, 'SentAt': '2026-10-28 08:00:00'})


class Logs:
    def __enter__(self): self.lines = []; self.id = logger.add(lambda m: self.lines.append(m.record['message']), level='DEBUG'); return self
    def __exit__(self, *a): logger.remove(self.id)
    def having(self, x): return [l for l in self.lines if x in l]


# ── readers see committed state, and only that ──────────────────────────────────────────────────────────

def test_a_read_waits_for_no_writer_and_sees_only_what_is_committed(s):
    s.set_setting('k', 'committed', 't')
    release, t = hold(s)
    try:
        v, open_one = s.get_setting('k'), s.get_setting('uncommitted'); still = held_elsewhere(s)
    finally: release.set(); t.join()
    assert (v, open_one) == ('committed', None), 'another thread\'s open transaction is not visible'
    assert still, 'it read on a reader connection, the writer still held - not behind it'


def test_a_committed_write_is_read_back_at_once_from_any_thread(s):
    got = []
    for i in range(20):
        s.set_setting('n', str(i), 't')
        th = threading.Thread(target=lambda: got.append(s.get_setting('n'))); th.start(); th.join()
    assert got == [str(i) for i in range(20)]


def test_a_write_from_another_connection_is_seen(s, tmp_path):
    peer = sqlite3.connect(str(tmp_path / 'readers.db')); peer.execute("INSERT INTO setting(Name, Value) VALUES ('peer', 'p')"); peer.commit()
    try: assert s.get_setting('peer') == 'p'
    finally: peer.close()


def test_the_lock_holder_reads_its_own_open_transaction(s):
    with s.lock:
        s.cx.execute('BEGIN IMMEDIATE'); s.cx.execute("INSERT INTO setting(Name, Value) VALUES ('mine', 'm')")
        assert s.get_setting('mine') == 'm'
        s.cx.rollback()
    assert s.get_setting('mine') is None


def test_a_transaction_left_open_on_the_writer_is_read_through_it(s):
    "A failed write that left BEGIN open with nobody holding the lock: the reads go where the old code read (see _undone)."
    s.cx.execute("INSERT INTO setting(Name, Value) VALUES ('leak', 'l')")        # sqlite3 opens a transaction and leaves it
    assert s.cx.in_transaction and not s._off_writer()
    assert s.get_setting('leak') == 'l'
    s.cx.rollback()
    assert s._off_writer()


def test_writers_still_go_one_at_a_time(s):
    s._exec("INSERT INTO setting(Name, Value) VALUES ('count', '0')")
    def bump():
        for _ in range(50):
            with s.lock:
                n = int(s._one("SELECT Value FROM setting WHERE Name='count'")['Value'])
                s.cx.execute("UPDATE setting SET Value=? WHERE Name='count'", (str(n + 1),)); s.cx.commit()
    ts = [threading.Thread(target=bump) for _ in range(6)]
    for t in ts: t.start()
    for t in ts: t.join()
    assert s.get_setting('count') == '300'


def test_a_processing_read_is_one_snapshot_off_the_writer(s, tmp_path):
    s.set_setting('k', 'before', 't')
    release, t = hold(s)
    try:
        with s._processing_read() as cur:
            first = cur.execute("SELECT Value FROM setting WHERE Name='k'").fetchone()[0]
            peer = sqlite3.connect(str(tmp_path / 'readers.db'), timeout=0.1)
            # the writer is held, so the peer cannot write either: the snapshot is what matters, and that it did not wait
            peer.close()
            again = cur.execute("SELECT Value FROM setting WHERE Name='k'").fetchone()[0]
    finally: release.set(); t.join()
    assert first == again == 'before'


def test_many_threads_reading_at_once_each_get_their_own_answer(s):
    for i in range(30): s.set_setting(f'k{i}', str(i), 't')
    bad = []
    def read(i):
        for _ in range(40):
            if s.get_setting(f'k{i}') != str(i): bad.append(i)
    ts = [threading.Thread(target=read, args=(i,)) for i in range(30)]
    for t in ts: t.start()
    for t in ts: t.join()
    assert bad == []
    assert len(s._readers) <= store_mod.READERS_KEPT


# ── the census off the writer: the same answer, write for write ──────────────────────────────────────────

def _graph(st):
    return {t: [tuple(r) for r in st.cx.execute(f'SELECT * FROM {t} ORDER BY 1')]
            for t in ('processing_item', 'processing_member', 'processing_alias', 'processing_relation')} | \
           {'state': [tuple(r) for r in st.cx.execute('SELECT DirtyGeneration, AttemptedGeneration, ReconciledGeneration, '
                                                     # ...the census's own count moves once a turn of its writes (store._Writer._flush), so a census
                                                     # in turns counts higher than one under one lock: what is the same is that it is current
                                                     'MembershipGeneration=CensusGeneration, ConflictsJson, DiagnosticsJson FROM processing_reconcile_state')]}


def _story(st, *, chunk=store_mod.CENSUS_CHUNK, tries=store_mod.CENSUS_TRIES):
    "The same writes, a reconcile after each - its writes in turns of `chunk`, or (tries=0) all of it under one lock."
    n, k = itertools.count(), itertools.count()
    st._processing_item_id = lambda: f'pi_{next(n):05d}'
    with mock.patch.object(store_mod, 'CENSUS_CHUNK', chunk), mock.patch.object(store_mod, 'CENSUS_TRIES', tries): return _told(st, k)


def _told(st, k):
    # ...each reconcile once the chat log's worker has judged what the writes before it queued (origin.judge writes a task's origin a beat
    # later): landing mid-story, it moved a generation in one store and not the other
    from taskuary import chatlog
    rec = lambda: chatlog.settled(30) and st.reconcile_processing_membership(fixed_now=f'2026-10-28 08:00:{next(k):02d}')
    out = []
    tasks = [st.create_task({'Title': f'Task {i}', 'Kind': 'reply', 'Status': 'open'}, 'fixture') for i in range(5)]
    mids = [mail(st, i, tid=tasks[i % 5] if i % 3 else None) for i in range(30)]
    out.append(rec())
    st._exec("UPDATE message SET Status='fyi' WHERE MessageId=?", (mids[0],)); out.append(rec())         # moves nothing
    st._exec('UPDATE message SET TaskId=? WHERE MessageId=?', (tasks[1], mids[3])); out.append(rec())      # moves a member
    st._exec("INSERT INTO idea(Text, ActionJson, MessageId) VALUES ('an idea', ?, ?)", (f'{{"tid": {tasks[2]}}}', mids[4])); out.append(rec())
    st._exec("UPDATE task SET Status='done' WHERE TaskId=?", (tasks[0],)); out.append(rec())               # not read: skipped
    st._exec('DELETE FROM task WHERE TaskId=?', (tasks[4],)); out.append(rec())
    st._exec("UPDATE message SET Status='skipped', TaskId=NULL WHERE MessageId=?", (mids[5],)); out.append(rec())
    return [{k: v for k, v in r.items() if k != 'last_attempt_at'} for r in out], _graph(st)


def test_the_census_in_turns_gives_the_census_under_one_lock(tmp_path):
    a, b, c = (SQLiteStore(str(tmp_path / f'{x}.db')) for x in 'abc')
    try: assert _story(a, chunk=2) == _story(b) == _story(c, tries=0)
    finally: a.close(); b.close(); c.close()


def test_a_press_waits_for_one_turn_of_the_census_not_the_whole_pass(s):
    """THE OWNER'S LOG (2026-11-23): "held 4.2s by processing-membership at processing_all.py:598 reconcile", presses and the
    list waiting up to 10 s - the census was one BEGIN IMMEDIATE over its whole pass. A small write that lands while a big
    census applies its writes waits for one turn of them, and the lock is free between."""
    s.cx.executemany("INSERT INTO message(ExternalId, ConversationId, Channel, Subject, BodyText, Status, SentAt) "
                     "VALUES (?, ?, 'email', 'S', 'x', 'new', '2026-10-28 08:00:00')", [(f'r:{i}', f't:{i}') for i in range(3000)])
    s.cx.commit()
    turns, wait, real = [], [], s._census_turn
    def turn(run): r = real(run); turns.append(time.perf_counter()); return r      # each census turn, stamped as it lets the writer go
    def press():
        end = time.perf_counter() + 30
        while not s.cx.in_transaction and time.perf_counter() < end: pass      # the census has the writer
        t0 = time.perf_counter(); s.set_setting('pressed', 'yes', 't'); wait.append((t0, time.perf_counter()))
    with mock.patch.object(s, '_census_turn', turn):
        ts = [threading.Thread(target=s.reconcile_processing_membership), threading.Thread(target=press)]
        for t in ts: t.start()
        for t in ts: t.join(60)
    (t0, done), = wait
    # ...counted in turns, not seconds (Windows CI, 0.4.2.8: a ratio of tiny times failed on a slow runner): the press goes in after the turn
    # it found holding the writer - one more at most, the lock not being fair - while the rest of the pass is still to come
    n = sum(t0 < x < done for x in turns)
    assert len(turns) > 3 and n <= 2 and done < turns[-1], f"the press waited {n} of the census's {len(turns)} turns"
    assert s.get_setting('pressed') == 'yes' and not s.processing_reconcile_status()['pending']
    assert s.cx.execute('SELECT COUNT(*) FROM processing_member WHERE RetiredAt IS NULL').fetchone()[0] == 3000


def test_a_census_that_moves_nothing_reads_nothing_under_the_lock(s):
    tid = s.create_task({'Title': 'T', 'Kind': 'reply', 'Status': 'open'}, 'fixture'); mid = mail(s, 1, tid=tid)
    from taskuary import chatlog
    assert chatlog.settled()             # ...the worker has judged the new task: its write landing mid-census is one that moves something
    s.reconcile_processing_membership()
    s._exec("UPDATE message SET Status='fyi' WHERE MessageId=?", (mid,))
    under, real = [], pm.census_inputs
    def spy(cur, *a): under.append(s.lock._is_owned()); return real(cur, *a)
    with mock.patch.object(pm, 'census_inputs', spy):
        r = s.reconcile_processing_membership()
    assert r['status'] == 'complete' and not s.processing_reconcile_status()['pending']
    assert under == [False], 'read once, on a reader'


def test_a_write_landing_mid_census_is_counted_under_the_lock(s):
    """The inputs were read; then a message moved task before the census took the lock. MembershipGeneration moved, so the
    census under the lock reads again - and puts the message where it now is."""
    a, b = (s.create_task({'Title': t, 'Kind': 'reply', 'Status': 'open'}, 'fixture') for t in 'AB')
    mid = mail(s, 1, tid=a); s.reconcile_processing_membership()
    real, raced_once = s._census_plan, []
    def raced(cur, stamp, *a):
        plan = real(cur, stamp, *a)
        if not raced_once: raced_once.append(1); s._exec('UPDATE message SET TaskId=? WHERE MessageId=?', (b, mid))
        return plan
    s._exec("UPDATE message SET Status='fyi' WHERE MessageId=?", (mid,))
    with mock.patch.object(s, '_census_plan', raced): s.reconcile_processing_membership()
    item = lambda kind, local: s.cx.execute('SELECT ItemId FROM processing_member WHERE EntityKind=? AND LocalId=? AND RetiredAt IS NULL',
                                            (kind, str(local))).fetchone()[0]
    assert item('message', mid) == item('task', b) != item('task', a)
    assert not s.processing_reconcile_status()['pending']


# ── the worker: one census per CENSUS_EVERY while mail lands ─────────────────────────────────────────────

class Clock:
    "processing_all's `time`, its monotonic a hand the test moves: the worker's pace read off the test's steps, never the machine's."
    def __init__(self): self.now = 1000.0
    def monotonic(self): return self.now
    def __getattr__(self, name): return getattr(time, name)


def test_a_burst_of_mail_is_one_census_and_the_last_one_still_settles(s):
    s.reconcile_processing_membership()
    calls, real = [], s.reconcile_processing_membership
    s.reconcile_processing_membership = lambda **k: calls.append(s.processing_census_due()) or real(**k)
    w, clock = processing_all.MembershipWorker(s, interval=0.02, census_every=0.6), Clock()
    with mock.patch.object(processing_all, 'time', clock):
        # ...its ticks driven by hand: a mail every 50 ms for 1.2 s, one tick after each
        for i in range(24):
            last = mail(s, 10 + i * 50); w.reconcile(); clock.now += 0.05
        end, ticks = clock.now, 0
        while s.processing_reconcile_status()['pending'] and ticks < 1000:       # then a tick per interval until it settles
            w.reconcile(); clock.now += w.interval; ticks += 1
        settled = clock.now - end
    censuses = [c for c in calls if c is not None]
    assert not s.processing_reconcile_status()['pending']
    assert 1 <= len(censuses) <= 2, f'{len(censuses)} censuses for 24 mails in 1.2 s at one per 0.6 s'
    assert settled <= 0.6 + w.interval, 'the last mail reached the rail within one census interval'
    assert s.cx.execute("SELECT 1 FROM processing_member WHERE EntityKind='message' AND LocalId=? AND RetiredAt IS NULL",
                        (str(last),)).fetchone()


def test_a_write_no_census_reads_settles_on_the_next_tick(s):
    s.set_setting('processing_membership_rules', processing_all.MEMBERSHIP_RULES, 'system')      # the worker's own first write
    tid = s.create_task({'Title': 'T', 'Kind': 'reply', 'Status': 'open'}, 'fixture'); s.reconcile_processing_membership()
    w = processing_all.MembershipWorker(s, interval=0.02, census_every=30)
    w.census_at = time.monotonic()                                   # a census just ran: the next would wait 30 s
    w.start()
    try:
        s._exec("UPDATE task SET Status='in_progress' WHERE TaskId=?", (tid,))
        assert until(lambda: not s.processing_reconcile_status()['pending'], 2), 'not held back: there was no census to coalesce'
    finally: w.close()


def test_a_reader_waiting_on_the_worker_wakes_it(s):
    # asleep between ticks, the worker cost every rail build after a write about half its interval
    s.set_setting('processing_membership_rules', processing_all.MEMBERSHIP_RULES, 'system')
    tid = s.create_task({'Title': 'T', 'Kind': 'reply', 'Status': 'open'}, 'fixture'); s.reconcile_processing_membership()
    w = processing_all.MembershipWorker(s, interval=3600.0, census_every=0)
    ticked, tick = threading.Event(), w.reconcile
    w.reconcile = lambda: (tick(), ticked.set())
    w.start(); assert ticked.wait(10)                                # its first tick done: the next is an hour off, so only a wake brings it
    try:
        s._exec("UPDATE task SET Status='in_progress' WHERE TaskId=?", (tid,))
        assert processing_all.wait_settled(s, wait=30.0), 'the reader woke it - asleep it would not tick within the wait'
        assert not s.processing_reconcile_status()['pending']
    finally: w.close()


# ── a run that starts carries on from the last one's census ───────────────────────────────────────────────

def test_a_starts_first_census_reads_what_was_written_since_the_last_runs(tmp_path):
    """The first start after a night closed (2026-12-31): its first census was always the whole one, planned beside the first rail, raced three
    times by the start's own writes and then run under the writer's lock - every writer up to 10 s behind it."""
    path = str(tmp_path / 'night.db')
    a = SQLiteStore(path)
    for i in range(30): mail(a, i)
    a.reconcile_processing_membership(); a.close()
    b = SQLiteStore(path)
    try:
        mid, read_, real = mail(b, 99), [], pm.census_inputs
        def spy(cur, scope=None): read_.append((scope, b.lock._is_owned())); return real(cur, scope)
        with mock.patch.object(pm, 'census_inputs', spy): r = b.reconcile_processing_membership()
        assert r['status'] == 'complete' and r['created_members'] == 1
        assert [under for _, under in read_] == [False] and ('message', str(mid)) in read_[0][0] and len(read_[0][0]) < 10, 'the start read the whole home again'
    finally: b.close()


def test_what_the_cut_censuses_missed_is_found_beside_them_and_written(s):
    for i in range(5): mail(s, i)
    s.reconcile_processing_membership()
    turns, real = [], s._census_turn
    with mock.patch.object(s, '_census_turn', lambda run: turns.append(1) or real(run)):
        assert s.processing_membership_whole() and not turns, 'a look that finds nothing never asks for the writer'
        mail(s, 50); assert s.processing_membership_whole() and not turns, "a mail not yet counted is the next census's, no miss"
    s.reconcile_processing_membership()
    # ...a member lost with nothing saying so: no cut census can see it
    s._exec("DELETE FROM processing_member WHERE EntityKind='message' AND LocalId='1'"); s._exec('DELETE FROM processing_dirty_row')
    s._exec("UPDATE processing_reconcile_state SET CensusMark=(SELECT COALESCE(MAX(Id), 0) FROM processing_dirty_row)")
    assert not s.processing_membership_whole()
    s.reconcile_processing_membership()
    assert s._one("SELECT COUNT(*) n FROM processing_member WHERE EntityKind='message' AND LocalId='1' AND RetiredAt IS NULL")['n'] == 1
    assert s.processing_membership_whole()


def test_whole_census_detects_different_writes_with_the_same_count(s, monkeypatch):
    mail(s, 1); s.reconcile_processing_membership()
    mail(s, 2)
    assert s.processing_membership_whole()
    plan_since = pm.plan_since

    def changed_plan(*args, **kwargs):
        ops, result = plan_since(*args, **kwargs)
        sql, params = ops[-1]
        return [*ops[:-1], (sql, (*params[:-1], 'different-item'))], result

    with monkeypatch.context() as patch:
        patch.setattr(pm, 'plan_since', changed_plan)
        assert not s.processing_membership_whole()
    assert s._one('SELECT CensusMark FROM processing_reconcile_state WHERE Singleton=1')['CensusMark'] is None
    assert s.reconcile_processing_membership()['created_members'] == 1


def test_worker_close_joins_a_whole_check_started_during_shutdown(s):
    worker = processing_all.MembershipWorker(s)
    whole = mock.Mock()
    worker.thread = mock.Mock()
    worker.thread.join.side_effect = lambda: setattr(worker, 'whole', whole)
    worker.close()
    whole.join.assert_called_once_with()


def test_the_worker_looks_at_the_whole_off_its_own_thread(s):
    w, on = processing_all.MembershipWorker(s, interval=3600.0), []
    s.processing_membership_whole = lambda: on.append(threading.current_thread().name)
    mail(s, 1); w.reconcile(); w.look_whole()
    assert w.whole is None, 'not due yet'
    w.whole_at = -processing_all.WHOLE_EVERY; w.look_whole(); w.whole.join(10)
    assert on == ['processing-whole']
    w.whole_at = -processing_all.WHOLE_EVERY; w.look_whole(); w.whole.join(10)
    assert len(on) == 1, 'with no census since, there is nothing to look at'


# ── the log: once a minute per call site ─────────────────────────────────────────────────────────────────

def test_a_slow_wait_is_logged_once_a_minute_per_site_with_the_rest_counted():
    from taskuary.store import MemoryStore
    st = MemoryStore()
    def waits(n):
        for _ in range(n):
            release, t = hold(st); threading.Timer(0.08, release.set).start(); st.get_setting('x'); t.join()
    with mock.patch.object(store_mod, 'LOCK_SLOW_WAIT', 0.0), mock.patch.dict(store_mod._LOGGED, clear=True), Logs() as log:
        waits(3)
        assert len(log.having('waited')) == 1, log.lines
        with mock.patch.object(store_mod, 'LOCK_LOG_EVERY', 0.0): waits(1)
    lines = log.having('waited')
    assert len(lines) == 2 and '+2 more' in lines[1], lines
    assert 'test_store_readers.py' in lines[0] and 'contextlib' not in lines[0], 'the caller is named, not a with-block'


def test_a_wait_under_two_seconds_is_not_news():
    assert store_mod.LOCK_SLOW_WAIT == 2.0 and store_mod.LOCK_LOG_EVERY == 60.0


# ── the pile on a big store, beside a held writer ────────────────────────────────────────────────────────

@pytest.fixture
def big(tmp_path, monkeypatch):
    st = SQLiteStore(str(tmp_path / 'big.db'))
    st.set_setting('calendar_enabled', '0', 'test')
    monkeypatch.setattr(terminal, 'live_sessions', lambda tail=0: [])
    now = datetime.now()
    with st.lock:
        cur = st.cx.cursor(); cur.execute('BEGIN')
        for i in range(150):
            cur.execute("INSERT INTO task(Title, Kind, Status, Source, CreatedAt, UpdatedAt) VALUES (?, 'reply', 'open', 'email', ?, ?)",
                        (f'Task {i}', now.strftime('%Y-%m-%d %H:%M:%S'), now.strftime('%Y-%m-%d %H:%M:%S')))
        for i in range(1500):
            at = (now - timedelta(minutes=7 * i)).strftime('%Y-%m-%d %H:%M:%S')
            cur.execute("INSERT INTO message(ExternalId, ConversationId, TaskId, Channel, FromName, FromEmail, Subject, BodyText, Status, SentAt, CreatedAt) "
                        "VALUES (?, ?, ?, 'email', 'Gail Moreno', 'gail@northwind.example', ?, 'body', ?, ?, ?)",
                        (f'b:{i}', f'thread:{i % 500}', (i % 150) + 1 if i % 4 == 0 else None, f'Subject {i}',
                         'routed' if i % 4 == 0 else 'filed', at, at))
        for i in range(800): cur.execute("INSERT INTO funnel_state(Key, Status, At) VALUES (?, 'surfaced', ?)", (f'msg:{i}', now.isoformat()))
        st.cx.commit()
    st.reconcile_processing_membership()
    st.activate_processing_reads(fixed_now=now.isoformat(), live_state=[])
    funnel.invalidate()
    yield st
    funnel.invalidate(); st.close()


def test_the_funnel_states_are_read_again_only_after_a_write(s, tmp_path):
    big = s
    for i in range(3): big._exec("INSERT INTO funnel_state(Key, Status) VALUES (?, 'surfaced')", (f'msg:{i}',))
    first = big.funnel_states()
    assert big.funnel_states() == first and big._states_cache[1] is not first, 'a copy each time: callers may keep and edit it'
    first['msg:0']['Status'] = 'edited by a caller'
    assert big.funnel_states()['msg:0']['Status'] == 'surfaced'
    big._exec("UPDATE funnel_state SET Status='done' WHERE Key='msg:1'")
    assert big.funnel_states()['msg:1']['Status'] == 'done'
    peer = sqlite3.connect(str(tmp_path / 'readers.db')); peer.execute("DELETE FROM funnel_state WHERE Key='msg:2'"); peer.commit(); peer.close()
    assert 'msg:2' not in big.funnel_states(), 'another process\'s write moves it too'


def test_a_write_elsewhere_never_reads_the_funnel_states_again_and_one_to_them_reads_only_its_keys(s, tmp_path):
    """His live log, 2026-12-08: with an agent at work every write anywhere moved the mark, and each request read all ~7,000 rows again - a task's
    open 6 s, the rail 18 s, the samples in this read. Only funnel_state's own writes are read again, and only their keys."""
    for i in range(5): s._exec("INSERT INTO funnel_state(Key, Status) VALUES (?, 'surfaced')", (f'msg:{i}',))
    s.funnel_states()
    import contextlib
    seen, real = [], s._snapshot_read
    @contextlib.contextmanager
    def traced():
        with real() as cur:
            cur.connection.set_trace_callback(seen.append)
            try: yield cur
            finally: cur.connection.set_trace_callback(None)
    read = lambda: [q for q in seen if 'FROM funnel_state' in q]
    with mock.patch.object(s, '_snapshot_read', traced):
        s.add_comment(s.create_task({'Title': 'Pay the Payworth invoice', 'Kind': 'reply'}, 'owner'), 'owner', 'human', 'a write elsewhere')
        assert s.funnel_states()['msg:0']['Status'] == 'surfaced' and read() == []
        s._exec("UPDATE funnel_state SET Status='done' WHERE Key='msg:3'"); s._exec("DELETE FROM funnel_state WHERE Key='msg:4'"); seen.clear()
        got = s.funnel_states()
        assert got['msg:3']['Status'] == 'done' and 'msg:4' not in got and len(got) == 4
        assert len(read()) == 1 and 'WHERE Key IN' in read()[0]


def test_the_cards_are_read_again_only_after_a_card_is_written(s, tmp_path):
    """The owner's restart, 2026-11-16: one page read asked list_connectors a dozen times, ~340 cards each time, and every request of the first
    minute queued behind the reads. The cards are kept until one is written - here, through any write road, or by another process."""
    s.KEPT_LOOK = 0
    first = s.list_connectors(); n, kept = len(first), s._kept['connector']
    assert s.list_connectors() == first and s._kept['connector'] is kept, 'read again with nothing written: the kept rows'
    first[0]['Name'] = 'a caller edited its copy'
    assert s.list_connectors()[0]['Name'] != 'a caller edited its copy'
    import sqlite3 as sq
    cid = s.save_connector({'Type': 'imap', 'Name': 'Northwind mail', 'Active': 1}, 'owner')
    assert len(s.list_connectors()) == n + 1
    s.touch_connector(cid, error='refused')
    assert next(c for c in s.list_connectors() if c['ConnectorId'] == cid)['LastError'] == 'refused'
    peer = sq.connect(str(tmp_path / 'readers.db')); peer.execute("UPDATE connector SET Name='Payworth inbox' WHERE ConnectorId=?", (cid,)); peer.commit(); peer.close()
    assert next(c for c in s.list_connectors() if c['ConnectorId'] == cid)['Name'] == 'Payworth inbox', "another process's write moves it too"


def test_the_kept_cards_and_sources_are_a_look_and_every_write_road_moves_them(s):
    """The owner's task reopen, 2026-12-09: with nothing written, every list_connectors still took a reader connection and asked the database
    for the cards' count - a dozen times a read, 33-60% of an 11 s task open. Kept rows are answered from memory, and what moves them is
    the writer's own count of its statements - so a road that writes past _exec (poll metadata, a check-in) moves them as well."""
    cid = s.save_connector({'Type': 'imap', 'Name': 'Northwind mail', 'Active': 1}, 'owner')
    sid = s.save_source({'Channel': 'email', 'Address': 'alex@northwind.example', 'ConfigJson': '{}', 'Active': 1}, 'owner')
    s.list_connectors(); s.list_sources(); s.get_settings()
    real, opened = s._snapshot_read, []
    s._snapshot_read = lambda: opened.append(1) or real()
    for _ in range(12): s.list_connectors(); s.connectors_by_type('imap'); s.list_sources()
    assert opened == [], f'{len(opened)} reads of the database with nothing written'
    s.touch_connector(cid)                                              # a check-in sets the writer's busy_timeout: no table's rows
    s.get_settings(); s.list_sources(); s.list_connectors(); s.list_connectors()
    assert len(opened) == 1, f'a check-in re-reads the cards, once, and nothing else: {len(opened)} reads'
    assert s.patch_source_poll_state(sid, config_set={'cursor': 'c2'})
    assert '"c2"' in next(o for o in s.list_sources() if o['SourceId'] == sid)['ConfigJson']
    with s.lock:                                                        # a write counted and not yet committed is never kept as read
        s.cx.execute("UPDATE connector SET Name='Payworth inbox' WHERE ConnectorId=?", (cid,))
        seen = []
        t = threading.Thread(target=lambda: seen.append(s.connectors_by_type('imap')[0]['Name'])); t.start(); t.join()
        s.cx.commit()
    assert seen == ['Northwind mail'] and s.connectors_by_type('imap')[0]['Name'] == 'Payworth inbox'


def test_a_build_reads_each_setting_once_and_its_own_write_fresh(s):
    """The owner's restart, 2026-11-16: the rail's ~1,300 cards each read the owner's address again, ~1,000 queries a build, rebuilt after
    every write of the start's sync. While a build holds the settings each name is read once; its own write is read back as written,
    and another thread reads what is stored."""
    s.set_setting('owner_email', 'alex@northwind.example', 'owner')
    with s.held_settings():
        assert all(s.get_setting('owner_email') == 'alex@northwind.example' for _ in range(50))
        with s.held_settings(): assert s.get_setting('owner_email') == 'alex@northwind.example'
        s.set_setting('owner_email', 'erin@northwind.example', 'owner')
        assert s.get_setting('owner_email') == 'erin@northwind.example'
        seen = []
        t = threading.Thread(target=lambda: seen.append(s.get_setting('missing', 'x'))); t.start(); t.join()
        assert seen == ['x'] and s.get_setting('missing') is None


def test_the_settings_are_read_again_only_after_a_setting_is_written(s, tmp_path):
    """The owner's restart, 2026-12-08: a task open and the rail read the whole settings table - 1,500 rows, 400 KB - again and again, 45-71%
    of 6-8 s requests. The settings are kept until one is written - a write of its own or another process's reads them again, set_setting changes
    its own entry in what is kept - and a read in between is a look at their write count; another process's, at most once a KEPT_LOOK (here every read)."""
    import sqlite3 as sq
    s.KEPT_LOOK = 0
    s.set_setting('owner_email', 'alex@northwind.example', 'owner'); s.set_setting('team_domains', 'northwind.example', 'owner')
    scans, real = [], s._snapshot_read
    def traced():
        cm = real()
        class C:
            def __enter__(self_):
                cur = cm.__enter__()
                class Cur:
                    def execute(self__, q, p=()): scans.append(q) if 'FROM setting' in q else None; return cur.execute(q, p)
                return Cur()
            def __exit__(self_, *a): return cm.__exit__(*a)
        return C()
    s._snapshot_read = traced
    first = s.get_settings()
    assert [s.get_setting('owner_email') for _ in range(20)] == ['alex@northwind.example'] * 20 and s.get_settings() == first
    assert len(scans) == 1, f'{len(scans)} reads of the settings table with nothing written'
    first['owner_email'] = 'a caller edited its copy'
    assert s.get_setting('owner_email') == 'alex@northwind.example'
    s.set_setting('owner_email', 'erin@northwind.example', 'owner')
    # ...one setting written is that one entry changed, never the table read again (the walk of 2026-12-10: a sync's progress line, written
    # at every phase, had every reader read all of it again); a write by any other road reads it again, as ever
    assert s.get_setting('owner_email') == 'erin@northwind.example' and len(scans) == 1
    s._exec("UPDATE setting SET Value='ray@northwind.example' WHERE Name='owner_email'")
    assert s.get_setting('owner_email') == 'ray@northwind.example' and len(scans) == 2
    peer = sq.connect(str(tmp_path / 'readers.db')); peer.execute("UPDATE setting SET Value='gail@northwind.example' WHERE Name='owner_email'"); peer.commit(); peer.close()
    assert s.get_setting('owner_email') == 'gail@northwind.example', "another process's write moves it too"
    peer = sq.connect(str(tmp_path / 'readers.db')); peer.execute("DELETE FROM setting WHERE Name='team_domains'"); peer.commit(); peer.close()
    assert s.get_setting('team_domains', 'none') == 'none' and 'team_domains' not in s.get_settings()


# ── a read receipt's picture is read off the writer (the load run, 2026-11-24) ───────────────────────────
# Opening a row of a 2,000-line chat projected the whole item under the writer's lock (0.4 s idle, up to 8 s under load), and so did
# every line the Assistant mirrored onto it: 101 s and 76 s of lock in one run, every press and triage write queued behind it.

from taskuary import processing_projection as projection


def chat(st, n):
    tid = st.create_task({'Title': 'Site ops', 'Kind': 'reply', 'Status': 'open'}, 'fixture')
    for i in range(n): mail(st, f'chat{i}', tid=tid, status='routed')
    st.reconcile_processing_membership(); st.activate_processing_reads(fixed_now='2026-10-28T09:00:00', live_state=[])
    return tid


def written(st):
    q = lambda sql: sorted(tuple(r) for r in st.cx.execute(sql))
    return (q('SELECT EntityKind, LocalId, Fingerprint, Origin FROM processing_read_receipt'), q('SELECT Key, Status, Note FROM funnel_state'),
            q('SELECT Key, ContextRevision, Summary FROM processing_display_summary'), q('SELECT Key FROM processing_read_defer'))


def watched_projection(st, under, gate=None, started=None, release=None, inside=None):
    """processing_projection, noting whether the writer's lock was held - and, once `gate` is set, held until `release` (a long chat on a
    busy home), counted in `inside` while it is."""
    real = projection.processing_projection
    def slow(cur, iid, **k):
        under.append(st.lock._is_owned())
        if gate is None or gate.is_set():
            if started: started.set()
            if release:
                inside.append(1); release.wait(30); inside.pop()       # a picture still being read, while a write arrives
        return real(cur, iid, **k)
    return mock.patch.object(projection, 'processing_projection', slow)


@pytest.mark.parametrize('press', ['open', 'mirror', 'done'])
def test_a_write_waits_for_no_read_receipts_picture(s, press):
    """Another thread's write lands at once while a receipt's picture is read: it was read under the lock (a row opened, a line mirrored
    onto the task, Done), and the write waited it out."""
    tid = chat(s, 20); s.set_funnel_state(f'task:{tid}', 'surfaced', 'owner', read=True)       # read, so the mirror keeps it read
    under, gate, started, release, inside = [], threading.Event(), threading.Event(), threading.Event(), []
    def go():
        if press == 'open': gate.set(); s.set_funnel_state(f'task:{tid}', 'surfaced', 'owner', note='sig', read=True)
        elif press == 'done': gate.set(); s.set_funnel_state(f'task:{tid}', 'done', 'owner')
        else:
            with s.processing_own_words(tid, 'Taskuary'): s.add_comment(tid, 'Taskuary', 'assistant', 'Opened it.'); gate.set()
    with watched_projection(s, under, gate, started, release, inside):
        t = threading.Thread(target=go); t.start(); assert started.wait(10)
        try: s.set_setting('typed', 'a line', 'owner'); reading = bool(inside)
        finally: release.set(); t.join(30)
    assert under and not any(under), 'the picture was read off the writer'
    assert reading, 'the write landed while the picture was still being read - it waited for no picture'


def test_what_lands_on_the_item_after_its_picture_was_read_is_read_again_under_the_lock(s):
    tid = chat(s, 3); real, late = s._ahead, []
    def raced(find):
        got = real(find); late.append(mail(s, 'late', tid=tid, status='routed')); s.reconcile_processing_membership(); return got
    with mock.patch.object(s, '_ahead', raced): s.set_funnel_state(f'task:{tid}', 'surfaced', 'owner', read=True)
    assert ('message', str(late[0])) in {r[:2] for r in written(s)[0]}, 'the line that landed in between is in the receipt'


def test_a_picture_read_ahead_writes_what_one_read_under_the_lock_wrote(tmp_path):
    """Open, a mirrored line, Done - with writes elsewhere landing between each picture and its lock: the same rows as the old road
    (every picture read under the lock), and no picture read under the lock where nothing it reads moved."""
    def walk(st, ahead):
        tid = chat(st, 12); other = st.create_task({'Title': 'Another', 'Kind': 'reply', 'Status': 'open'}, 'fixture')
        real, n = st._ahead, itertools.count()
        def raced(find):
            got = real(find) if ahead else None
            st.add_comment(other, 'agent', 'agent', 'elsewhere'); mail(st, f'x{next(n)}', tid=other); return got
        under = []
        with mock.patch.object(st, '_ahead', raced), watched_projection(st, under):
            st.set_funnel_state(f'task:{tid}', 'surfaced', 'owner', note='sig', read=True)
            with st.processing_own_words(tid, 'Taskuary'): st.add_comment(tid, 'Taskuary', 'assistant', 'Opened it.')
            st.set_funnel_state(f'task:{tid}', 'done', 'owner')
        return written(st), under
    a, b = SQLiteStore(str(tmp_path / 'ahead.db')), SQLiteStore(str(tmp_path / 'under.db'))
    try:
        (got, under_a), (want, under_b) = walk(a, True), walk(b, False)
        assert got == want and got[0] and got[2]
        assert not any(under_a) and any(under_b)
    finally: a.close(); b.close()


def test_a_look_at_a_2000_line_chat_writes_one_read_row(s):
    """Every look moved every line's receipt: an open of a 2,000-line chat rewrote 1,500 rows and logged each as a change, so the rail's
    change log was trimmed and its next build was full (the load run, 2026-11-24). A look again moves one; the item reads read, and newer."""
    from taskuary import processing_reads
    tid = chat(s, 2000); key = f'task:{tid}'
    def read():
        with s._processing_read() as cur:
            return processing_reads.state(projection.processing_projection(cur, s._processing_read_target(cur, key)[0]), datetime.now())
    s.set_funnel_state(key, 'surfaced', 'owner', read=True)             # the first look: one receipt per line, once
    first, was = read(), s.rail_top()
    time.sleep(1.1)                                                     # the sleep is the point: receipts are stamped to the second
    s.set_funnel_state(key, 'surfaced', 'owner', read=True)
    rows = [r[0] for r in s.cx.execute('SELECT Kind FROM processing_dirty_row WHERE Id>?', (was,))]
    assert sum(k in ('message', 'task') for k in rows) == 1, rows
    again = read()
    assert not again['unread'] and again['read_at'] > first['read_at']


def test_a_tasks_feed_reads_no_idea_and_an_assistant_post_reads_only_its_own(s):
    """His live log, 2026-12-08: every task's open read every Advisor idea in the store to find the ideas of its Assistant posts, which a
    task's mail has none of. Only the ideas of the posts in the read are read."""
    tid = s.create_task({'Title': 'Pay the Payworth invoice', 'Kind': 'reply'}, 'owner')
    seen, real = [], s._rows
    with mock.patch.object(s, '_rows', lambda q, *a, **k: (seen.append(q), real(q, *a, **k))[1]):
        s.feed(task_id=tid, days=3650)
    assert not [q for q in seen if 'FROM idea' in q], seen
