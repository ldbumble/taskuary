"""The first task list after a restart: a cold rail build on a home of thousands of items.

A restart throws the rail's cache away, so the first pile projects every root again. That build ran ~17 queries per
root under the writer's lock - 71 s on the owner's home after a restart (2026-10-21), and opening a task, the agents
and the problems list queued behind it for up to 28 s. Here: a synthetic home of the same shape (tasks with threads,
reviews, comments, runs, transcripts, attachments, ideas, reads and deferrals, and a long tail of FYI mail), built once.
"""
import sqlite3, threading
from datetime import datetime, timedelta

import pytest
from fastapi.testclient import TestClient

from taskuary import funnel, server, terminal
from taskuary.funnel_presentation import forget_stamps
from taskuary.store import SQLiteStore

pytestmark = pytest.mark.timeout(300)   # a cold rail over a filled home runs ~30-55s

# COUNTED, NEVER TIMED (the owner, 2026-12-11: "Test the code not the speed"): per-root queries are the statements below and the cold
# rail's own count; a read that waited on a held build is caught by holding the build on an Event until the read has answered
STATEMENTS = 60_000               # ...the first pile's statements: 167k with every hold judged afresh, ~38k with the stored hold
TASKS, FYI = 600, 3000


def _seed(s):
    now = datetime.now()
    ago = lambda h: (now - timedelta(hours=h)).strftime('%Y-%m-%d %H:%M:%S')
    who = [(f'Person {i}', f'p{i}@vendor.example') for i in range(60)]
    tids = []
    for i in range(TASKS):
        status = ('open', 'done', 'in_progress', 'open', 'dropped', 'done')[i % 6]
        tid = s.create_task({'Title': f'Synthetic task {i}', 'Status': status, 'Kind': ('general', 'reply', 'task')[i % 3],
                             'Source': 'email'}, 'fixture')
        tids.append(tid)
        name, email = who[i % len(who)]
        for j in range(3):
            mid = s.add_message({'TaskId': tid, 'Status': 'routed', 'Channel': 'email', 'ExternalId': f'syn-{i}-{j}',
                                 'Subject': f'Synthetic task {i}', 'FromName': name, 'FromEmail': email,
                                 'BodyText': f'thread {i} line {j} ' * 20, 'SentAt': ago((i * 7 + j) % (24 * 30)),
                                 'ConversationId': f'syn-thread-{i}', 'Direction': 'in'})
            if j == 0: s.add_route(mid, tid, 'create', None, 'real work', [], 'triage')
        if i % 5 == 0: s.add_review({'TaskId': tid, 'MessageId': mid, 'Status': 'pending' if status == 'open' else 'sent',
                                     'Kind': 'draft', 'Reason': 'drafted', 'DraftText': 'a draft'})
        if i % 4 == 0: s.add_comment(tid, 'agent', 'agent', f'a note on {i}')
        if i % 9 == 0: s.add_attachment({'MessageId': mid, 'Name': f'sheet{i}.csv', 'ContentType': 'text/csv'})
        if i % 11 == 0:
            rid = s.start_run(tid, 'general', 'go', 'fixture')
            if status != 'in_progress': s.update_run(rid, {'Status': 'done'}, finished=True)
            s.add_transcript(tid, f'sid-{i}', 'a session', agent='general')
    fyi = []
    for k in range(FYI):
        name, email = who[k % len(who)]
        fyi.append(s.add_message({'Status': 'filed', 'Channel': ('email', 'teams', 'whatsapp', 'email')[k % 4], 'ExternalId': f'fyi-{k}',
                                  'Subject': f'FYI {k // 3}', 'FromName': name, 'FromEmail': email, 'BodyText': f'for your information {k} ' * 15,
                                  'SentAt': ago(k % (24 * 30)), 'ConversationId': f'fyi-thread-{k // 3}', 'Direction': 'in'}))
    for k in range(0, 60, 3):
        idea = s.upsert_idea({'key': f'followup:syn-{k}', 'kind': 'followup', 'text': f'Chase reply {k}', 'sig': f's{k}',
                              'action': {'mid': fyi[k]}}, ago(k))
        s.set_ideas_message([idea['IdeaId']], fyi[k])
    from taskuary.processing_startup import initialize
    initialize(s, live_state=[])
    # ...and what an owner's reads leave behind: receipts, a Later and a Done
    for k in range(0, 300, 7): s.set_funnel_state(f'msg:{fyi[k]}', 'surfaced', 'owner', read=True)
    for k in range(1, 300, 13): s.set_funnel_state(f'msg:{fyi[k]}', 'later', 'owner', until=ago(-48))
    for k in range(2, 300, 17): s.set_funnel_state(f'msg:{fyi[k]}', 'done', 'owner')
    s.reconcile_processing_membership()
    # ...and what the run before the restart judged and kept: each open task's hold (origin_hold), stored facts a restart does not lose
    from taskuary import origin
    for tid in tids: origin.hold(s, tid)
    return tids


@pytest.fixture(scope='module')
def home(tmp_path_factory):
    path = str(tmp_path_factory.mktemp('cold-rail') / 'home.db')
    s = SQLiteStore(path)
    s.set_setting('calendar_enabled', '0', 'fixture')
    tids = _seed(s)
    s.close()
    return path, tids


@pytest.fixture
def restarted(home, tmp_path, monkeypatch):
    """The home as a new process opens it: its own copy, nothing cached, no live worker."""
    path = str(tmp_path / 'restarted.db')
    with sqlite3.connect(home[0]) as src, sqlite3.connect(path) as dst: src.backup(dst)
    s = SQLiteStore(path)
    monkeypatch.setattr(server, 'store', s)
    monkeypatch.setattr(terminal, 'live_sessions', lambda **kw: [])
    # ...a home past Setup, its agent sandbox up - as every home a press is made on is (2026-12-07: with no wall a start waits on Setup's
    # step, and his line was counted queueing a start that a set-up home never queues)
    from taskuary import sandbox
    monkeypatch.setattr(sandbox, 'why_not', lambda: '')
    # ...the watcher starts with the process, and what it sees stands at once: what the test before saw, or a dwell of real seconds passing
    # mid-test, had it announce the home's working agents inside a counted read (260 statements for 35, macOS CI 2026-12-25)
    monkeypatch.setattr(funnel, '_STATE', {}); monkeypatch.setattr(funnel, '_SEEN', {}); monkeypatch.setattr(funnel, '_WATCHED', [False])
    monkeypatch.setattr(funnel, 'DWELL', 0)
    funnel.invalidate(); forget_stamps()
    yield s, home[1]
    funnel.invalidate(); forget_stamps()
    s.close()


def test_the_bulk_projection_is_the_per_root_one(restarted):
    """Prefetch is a faster road to the SAME projection: every root, every field, every order."""
    from taskuary.processing_projection import Prefetch, processing_projection
    s, _ = restarted
    with s._processing_read() as cur:
        rail = {}; s._rail_roots(cur, rail)
        roots = sorted(rail['roots'])
        pre = Prefetch(cur, {r: rail['lineage'][r] for r in roots})
        bulk = [processing_projection(cur, r, live_state=[], pre=pre) for r in roots]
        assert bulk == [processing_projection(cur, r, live_state=[]) for r in roots]
    views = [p['view'] for p in bulk]
    # the home exercises what a projection reads, so equal means something
    for part in ('reviews', 'comments', 'runs', 'transcripts', 'attachments', 'ideas', 'relations', 'legacy_states'):
        assert any(v[part] for v in views), part
    assert any(u.get('read') for v in views for u in v['processing_read']['units'])
    assert any(v['processing_read']['deferrals'] for v in views)


def test_a_cold_rail_build_makes_no_query_per_root(restarted, monkeypatch):
    s, _ = restarted
    counts, build = [], SQLiteStore._rail_build

    def counted(self, cur, *a, **kw):
        n = [0]
        cur.connection.set_trace_callback(lambda sql: n.__setitem__(0, n[0] + 1))
        try: return build(self, cur, *a, **kw)
        finally: cur.connection.set_trace_callback(None); counts.append((n[0], len(self._processing_display_cache) or 1))

    monkeypatch.setattr(SQLiteStore, '_rail_build', counted)
    snap = s.processing_inventory_snapshot(fixed_now=datetime.now().isoformat(), live_state=[], display_only=True, history_days=60)
    assert len(snap['items']) > 3000 and counts
    assert counts[0][0] < len(snap['items']) / 10, f'{counts[0][0]} statements for {len(snap["items"])} roots'


def test_the_first_pile_after_a_restart_is_built_in_bounded_work(restarted, monkeypatch):
    s, _ = restarted
    snap = s.processing_inventory_snapshot(fixed_now=datetime.now().isoformat(), live_state=[], display_only=True, history_days=60)
    assert len(snap['items']) > 3000
    s._processing_display_cache = {}
    # ...the pile's WORK is counted, not timed (2026-11-24): its clock failed on a loaded macOS runner at 11.7 s while the work had
    # fallen to a quarter - every task's Trust hold judged afresh was 167k statements, the stored hold (origin_hold) ~38k
    n, connect = [0], sqlite3.connect
    tick = lambda _sql: n.__setitem__(0, n[0] + 1)
    for cx in (s.cx, s._rail_cx, *s._readers):
        if cx is not None: cx.set_trace_callback(tick)
    def counted(*a, **k):
        cx = connect(*a, **k); cx.set_trace_callback(tick); return cx
    monkeypatch.setattr(sqlite3, 'connect', counted)
    pile = server._pile_payload(force=True, fyi=50)
    assert pile['items'] and n[0] < STATEMENTS, f'the first pile ran {n[0]} statements'


def test_opening_a_task_never_waits_for_a_cold_pile(restarted, monkeypatch):
    """A cold build still running (held here until the task has answered) leaves the task's own read free: a read that waited on it would
    answer only once the hold ran out and the build was done."""
    s, tids = restarted
    entered, release, built, build = threading.Event(), threading.Event(), threading.Event(), SQLiteStore._rail_build

    def slow(self, *a, **kw):
        entered.set(); release.wait(15)
        try: return build(self, *a, **kw)
        finally: built.set()

    monkeypatch.setattr(SQLiteStore, '_rail_build', slow)
    out = {}
    pile = threading.Thread(target=lambda: out.update(pile=server._pile_payload(force=True, fyi=50)))
    pile.start()
    try:
        assert entered.wait(15), 'the pile never began its build'
        c = TestClient(server.app)
        task = c.get(f'/api/tasks/{tids[0]}')
        waited = built.is_set()
        record = c.get(f'/api/tasks/{tids[0]}/record')
        # ...and the Assistant's own look-up of the task it was asked to open answers from the task's rows
        item = funnel.next_item(s, f'task:{tids[0]}', include_surfaced=True)
        looked = built.is_set()
        still = pile.is_alive()
    finally:
        release.set(); pile.join(60)
    assert task.status_code == 200 and task.json()['task']['TaskId'] == tids[0]
    assert record.status_code == 200
    assert still, 'the build finished before the task was opened: nothing was shown'
    assert not waited, 'opening a task waited on the rail'
    assert item and item['tid'] == tids[0] and not looked, 'the Assistant waited on the rail for the task'
    assert out['pile']['items']
    # ...and once it is built, the same look-up is the rail's own row again
    assert funnel.next_item(s, f'task:{tids[0]}', include_surfaced=True)['tid'] == tids[0]


def test_walk_me_through_tasks_never_waits_for_the_first_pile_after_a_restart(restarted, monkeypatch):
    """The owner's live app, 2026-12-14: his first Walk me through tasks after a restart took 11.7 s - it waited for the run's first rail build,
    slow beside the tasks the start warms. The page already draws the rail the last run kept (funnel.kept): the walk starts on those rows at
    once, and the build goes on behind it."""
    s, tids = restarted
    rows = server._pile_payload(force=True, fyi=50)['items']
    monkeypatch.setattr(funnel, 'kept', lambda store: {'items': rows, 'live_seq': 0, 'kept': True})
    funnel.invalidate()
    out = {}
    assert funnel._LOCK.acquire(timeout=15)             # ...the run's first build, still going: it holds the rail's lock
    try:
        t = threading.Thread(target=lambda: out.update(got=TestClient(server.app).post('/api/walk/start', json={}))); t.start(); t.join(20)
        still = t.is_alive()
    finally: funnel._LOCK.release()
    t.join(60); got = out['got']
    assert not still, 'the walk waited for the first build'
    assert got.status_code == 200, got.text
    assert (got.json().get('item') or {}).get('key') in {r.get('key') for r in rows}, got.json()


def _two_profiles(s):
    """What made the walk slow on 0.4.6.11 (the owner: "all read, next is slower now"): his own address set, two profiles, a mailbox each, and
    the mail read by them."""
    import json
    from taskuary import workstreams as W
    s.set_setting('owner_email', 'alex@northwind.example', 'fixture')
    W.save(s, [{'name': 'Northwind'}, {'name': 'Harbor Bakery'}])
    for slug, typ, box in (('northwind', 'outlook', 'alex@northwind.example'), ('harbor-bakery', 'gmail', 'shop@harbor.example')):
        cid = s.save_connector({'Type': typ, 'Name': box, 'Active': 1, 'ConfigJson': json.dumps({'address': box})}, 'fixture')
        s.save_source({'Name': box, 'Address': box, 'Channel': 'email', 'ConnectorId': cid, 'Active': 1}, 'fixture')
        W.tag_account(s, slug, connector_id=cid)
    s._exec("UPDATE message SET SourceName=CASE WHEN MessageId % 2 THEN 'alex@northwind.example' ELSE 'shop@harbor.example' END WHERE Channel='email'")


def _traced(s, monkeypatch, here: bool = False) -> list:
    """Every statement run from here on, on any of the store's connections. `here`: only those this thread runs - a read-ahead the test before
    left going reads the next test's store too (server.store), and was counted as this call's (macOS CI 2026-12-31: a chat's thread, read off
    the walk's line, counted as the letter reading its thread)."""
    reads, connect, me = [], sqlite3.connect, threading.get_ident()
    add = (lambda q: threading.get_ident() == me and reads.append(q)) if here else reads.append
    for cx in (s.cx, s._rail_cx, *s._readers):
        if cx is not None: cx.set_trace_callback(add)
    def counted(*a, **k):
        cx = connect(*a, **k); cx.set_trace_callback(add); return cx
    monkeypatch.setattr(sqlite3, 'connect', counted)
    return reads


def test_a_walk_move_rebuilds_the_rail_without_a_read_per_row(restarted, monkeypatch):
    """Every Next or All read rebuilds the rail behind the move, and on 0.4.6.11 the rebuild asked per row what is the same for every row: the
    owner's own addresses copied every connection card (ingest.own_addresses) - 2.2x the statements of 0.4.6.5."""
    import json, re
    s, _ = restarted
    _two_profiles(s)
    first = json.loads(server.walk_start(server.RailWalkBody(light=True, press='w0')).body)['item']['key']
    server._pile_payload(force=False, fyi=50)
    server.walk_next(server.RailWalkBody(light=True, from_key=first, press='w1', read=[first]))
    # ...a closed task's Trust hold, judged afresh when it is read, is counted by the first pile's own guard above: it stands still here
    from taskuary import origin
    monkeypatch.setattr(origin, '_now_judged', lambda store, tid: {})
    reads = _traced(s, monkeypatch)
    pile = server._pile_payload(force=False, fyi=50)            # ...the rail the page reads behind the move
    of = lambda pat: sum(bool(re.search(pat, q)) for q in reads)
    cards, rows = of(r"change_gen WHERE Tbl='connector'"), pile['counts']['unread']
    assert reads and rows > 1000 and any(i.get('kind') == 'review' for i in pile['items'])
    # ...a fact the same for every row is read a bounded number of times, never once a row (0.4.6.11: a read of the cards a row). A waiting
    # card's own channel checks (outbound.connect_fix, send_probe) read them a few times a card, as 0.4.6.5 did
    assert cards < rows / 5, f'the connection cards read {cards} times for {rows} rows'


def test_a_waiting_letter_asks_the_wall_without_reading_its_thread(restarted, monkeypatch):
    """The rail asks each waiting letter whether its task has a mailbox to leave from (outbound.no_from, read for its Connect), on every
    rebuild. A task that may use one cannot be refused, and that is one read; on 0.4.6.11 the whole road ran for it - the task's every message
    read for the mailbox its mail came in on, and the wall asked of every mailbox three times over."""
    import json, re
    from taskuary import outbound, workstreams as W
    s, tids = restarted
    _two_profiles(s)
    tid = next(t for t in tids if s.get_task(t)['Status'] == 'open')
    W.set_task(s, tid, 'northwind', 'fixture')
    rid = s.add_review({'TaskId': tid, 'Status': 'pending', 'Kind': 'draft', 'Reason': 'a new letter', 'DraftText': 'The figures, as promised.',
                        'Deliver': json.dumps({'channel': 'email', 'to': ['erin@vendor.example'], 'subject': 'Figures'})})
    rv = s.get_review(rid)
    reads = _traced(s, monkeypatch, here=True)
    assert outbound.no_from(s, rv) is None and outbound.leaves_from(s, rv) == 'alex@northwind.example'
    reads.clear()
    assert outbound.no_from(s, rv) is None
    assert not [q for q in reads if re.search(r'FROM message\b', q)], 'the letter read its thread to say it has a mailbox'


# ── A KEPT HOLD STANDS UNTIL WHAT IT WAS JUDGED ON MOVES (2026-11-27) ─────────────────────────────────────────────────────────────────────
# About one rail build in five ran ~45k statements where the rest ran ~7-20k: every open task's Trust hold was judged again, because change_gen
# 'trust' had moved since the last full build - and it moved on writes no trust rule reads (a mail's rank, a brief, a draft rewritten, an idea
# reworded, an agent started, every mail poll's checkpoint on its connector). Judging is unchanged; what moves the generation is now only
# what a rule reads, and the answer kept is the answer judged afresh - for a closed task too, which was judged afresh on every read.
def _settled(s):
    "The home as a running app leaves it: the rail built, and every kept hold judged until judging lifts nothing more."
    from taskuary import origin
    server._pile_payload(force=True, fyi=50)
    for _ in range(10):
        was = _gen(s)
        for t in s._rows('SELECT TaskId FROM task'): origin._now_judged(s, t['TaskId'])
        if _gen(s) == was: return
    raise AssertionError('judging never settled')


def _gen(s): return s._one("SELECT Gen FROM change_gen WHERE Tbl='trust'")['Gen']


def _unread_writes(s, tids):
    "One of each write no trust rule reads: (what, write)."
    import json
    t = next(t for t in tids if s.get_task(t)['Status'] == 'open')
    mid = s._one('SELECT MessageId FROM message WHERE TaskId IS NULL')['MessageId']
    rv = s._one("SELECT ReviewId FROM review WHERE Status='pending'")['ReviewId']
    idea = s._one('SELECT IdeaId FROM idea')['IdeaId']
    cid = s._one('SELECT MIN(ConnectorId) c FROM connector')['c']
    return [('a mail ranked', lambda: s._exec('UPDATE message SET RankValue=?, RankWhy=? WHERE MessageId=?', (0.9, 'first', mid))),
            ('a brief written', lambda: s.set_brief(mid, 'a brief')),
            ("triage's title and a meeting card", lambda: s._exec('UPDATE message SET TriageTitle=?, MeetJson=? WHERE MessageId=?', ('t', '{}', mid))),
            ('a draft rewritten', lambda: s._exec('UPDATE review SET DraftText=?, DraftAt=?, Stale=1 WHERE ReviewId=?', ('again', '2026-11-27', rv))),
            ('an idea reworded', lambda: s._exec('UPDATE idea SET Text=?, LastSaid=?, SaidCount=3 WHERE IdeaId=?', ('reworded', '2026-11-27', idea))),
            ('an agent started', lambda: s._exec("UPDATE task SET Status='in_progress' WHERE TaskId=?", (t,))),
            ("a mail poll's checkpoint", lambda: s.patch_connector_poll_state(cid, config_set={'last_uid': 42, 'account_signature': {'x': json.dumps({})}}))]


def _read_writes(s, tids):
    "One write to each thing a trust rule reads: (what, write)."
    import json
    t = next(t for t in tids if s.get_task(t)['Status'] == 'open')
    mid = s._one('SELECT MessageId FROM message WHERE TaskId IS NOT NULL')['MessageId']
    rv = s._one('SELECT ReviewId FROM review')['ReviewId']
    idea = s._one('SELECT IdeaId FROM idea')['IdeaId']
    cid = s._one('SELECT MIN(ConnectorId) c FROM connector')['c']
    return [('a new mail', lambda: s.add_message({'Status': 'filed', 'Channel': 'email', 'ExternalId': 'trust-new', 'FromName': 'Erin Blake',
                                                  'FromEmail': 'erin@vendor.example', 'BodyText': 'x', 'ConversationId': 'trust-new', 'Direction': 'in'})),
            ("a mail's status", lambda: s._exec("UPDATE message SET Status='context' WHERE MessageId=?", (mid,))),
            ("a mail's danger", lambda: s._exec("UPDATE message SET Danger='x', DangerAim='agent' WHERE MessageId=?", (mid,))),
            ('a reply sent', lambda: s._exec("UPDATE review SET Status='sent' WHERE ReviewId=?", (rv,))),
            ('what an idea cites', lambda: s._exec('UPDATE idea SET ActionJson=? WHERE IdeaId=?', (json.dumps({'mid': mid}), idea))),
            ('his Trust', lambda: s.remember_trust('alex@northwind.example', 'p1@vendor.example', 'you vouched for them')),
            ('what he vouched for', lambda: s._exec('UPDATE task SET TrustedThrough=? WHERE TaskId=?', (mid, t))),
            ('a source switched off', lambda: s._exec('UPDATE source SET Active=0 WHERE SourceId=(SELECT MIN(SourceId) FROM source)')),
            ("a connection's settings", lambda: s._exec("UPDATE connector SET ConfigJson=? WHERE ConnectorId=?", (json.dumps({'address': 'alex@northwind.example'}), cid))),
            ('a profile', lambda: s._exec("UPDATE connector SET Scope='work' WHERE ConnectorId=?", (cid,)))]


def test_only_a_write_a_trust_rule_reads_moves_who_is_trusted(restarted):
    s, tids = restarted
    _two_profiles(s)
    for what, write in _unread_writes(s, tids):
        was = _gen(s); write()
        assert _gen(s) == was, f'{what} moved who is trusted'
    for what, write in _read_writes(s, tids):
        was = _gen(s); write()
        assert _gen(s) > was, f'{what} left every kept hold standing'
    # ...and a message is read whole: every column of it but the five Taskuary writes for the rail counts, one added later too
    mid = s._one('SELECT MessageId FROM message WHERE TaskId IS NOT NULL')['MessageId']
    for col in [r[1] for r in s.cx.execute('PRAGMA table_info(message)')]:
        if col in ('MessageId', 'Brief', 'TriageTitle', 'MeetJson', 'RankValue', 'RankWhy'): continue
        was = _gen(s); s._exec(f"UPDATE message SET {col}=COALESCE({col}, '') || '' WHERE MessageId=?", (mid,))
        s._exec(f'UPDATE message SET {col}=? WHERE MessageId=?', ('9' if col in ('TaskId', 'RankValue') else 'moved', mid))
        assert _gen(s) > was, f"a message's {col} moved nobody's trust"


def test_every_kept_verdict_is_the_verdict_judged_afresh(restarted):
    """The stored road answers exactly what judging afresh answers - open and closed tasks alike, before and after every write no rule reads -
    and so does every surface that asks it (hold, withheld, quiet, keeps_him, of_task)."""
    from taskuary import origin
    s, tids = restarted
    _two_profiles(s)
    _settled(s)
    every = [r['TaskId'] for r in s._rows('SELECT TaskId FROM task')]
    def fresh(t):
        row = s.get_task(t)
        h = origin._hold(s, t, row)
        return {'hold': h, 'quiet': origin._quiet(s, t, row), 'own': origin.his_own(s, t) if h else None}
    def kept(t):
        j = origin._judged(s, t, closed=True)
        return {'hold': j['hold'], 'quiet': j['quiet'], 'own': j['own']}
    def surfaces(t):
        return (origin.hold(s, t), sorted(origin.withheld(s, t)), sorted(origin.quiet(s, t)), origin.keeps_him(s, t), origin.of_task(s, t))
    for round_, writes in (('settled', []), ('after writes no rule reads', _unread_writes(s, tids))):
        for _, write in writes: write()
        server._pile_payload(force=True, fyi=50)
        stored, shown = {t: kept(t) for t in every}, {t: surfaces(t) for t in every}
        assert any(v['hold'] for v in stored.values()) and any(s.get_task(t)['Status'] in ('done', 'dropped') and v['hold'] for t, v in stored.items())
        s._exec('DELETE FROM origin_hold')
        assert {t: fresh(t) for t in every} == stored, f'{round_}: a kept verdict is not what judging afresh says'
        assert {t: surfaces(t) for t in every} == shown, f'{round_}: a surface reads otherwise with nothing kept'


def test_a_closed_task_s_hold_is_judged_once(restarted, monkeypatch):
    """A closed task's chat asks what is withheld from its agent on every read: it was judged afresh each time (~150 statements). It is kept
    like an open task's, and judged again when its thread moves."""
    from taskuary import origin
    s, tids = restarted
    _two_profiles(s)
    _settled(s)
    t = next(t for t in tids if s.get_task(t)['Status'] == 'done' and origin.withheld(s, t))
    # ...nothing kept of it, in the store or in this process (origin._READ: a read that finds the stored one stale keeps its judgment here)
    s._exec('DELETE FROM origin_hold WHERE TaskId=?', (t,)); origin._READ.clear()
    reads = _traced(s, monkeypatch)
    first = origin.withheld(s, t); judged = len(reads); reads.clear()
    assert origin.withheld(s, t) == first and len(reads) <= 5, f'a closed task read its hold again in {len(reads)} statements'
    assert judged > 20 * len(reads), 'the first read judged nothing'
    s.add_message({'TaskId': t, 'Status': 'routed', 'Channel': 'email', 'ExternalId': 'closed-again', 'FromName': 'Erin Blake',
                   'FromEmail': 'erin@vendor.example', 'BodyText': 'one more', 'ConversationId': 'closed-again', 'Direction': 'in'})
    # ...judged by the write that moved it (chatlog._job's origin.judge) or, where that has not run yet, by this read - never left as it was
    from taskuary import chatlog
    assert chatlog.settled(30)
    assert len(origin.withheld(s, t)) == len(first) + 1, 'a new mail on the closed task was not judged'


# ...a full rail build (a connection's card written) after writes no rule reads: judged on 0.4.6.13 every open task's hold again
FULL_AFTER_UNREAD = 32_000      # 30,577-31,434 on 2026-12-03 with settled cards kept (card.settle): the rail reads reviews of its own


def test_a_full_rail_build_after_writes_no_rule_reads_judges_no_hold_again(restarted, monkeypatch):
    from taskuary import origin
    s, tids = restarted
    _two_profiles(s)
    _settled(s)
    judged, hold = [], origin._hold
    monkeypatch.setattr(origin, '_hold', lambda *a: judged.append(a[1]) or hold(*a))
    counts = []
    for what, write in _unread_writes(s, tids):
        write()
        s._exec("UPDATE connector SET LastErrorAt=? WHERE ConnectorId=(SELECT MIN(ConnectorId) FROM connector)", (what,))
        funnel.invalidate()
        reads = _traced(s, monkeypatch)
        server._pile_payload(force=True, fyi=50)
        counts.append((what, len(reads), len(judged)))
        for cx in (s.cx, s._rail_cx, *s._readers):
            if cx is not None: cx.set_trace_callback(None)
    assert not judged, f'holds judged again after {counts}'
    assert all(n < FULL_AFTER_UNREAD for _, n, _ in counts), counts
