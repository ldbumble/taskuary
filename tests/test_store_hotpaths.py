"""The store's hot paths: pragmas, indexes, feed/task queries, routing snapshots.

These are correctness tests for the cheap performance work - WAL, indexes, JOIN
rewrites - against a real on-disk SQLite file (MemoryStore hides exactly those costs).
"""
import os, tempfile, unittest
from taskuary.store import MemoryStore, SQLiteStore
from taskuary.testing import Factory


def _file_store():
    path = os.path.join(tempfile.mkdtemp(), 't.db')
    return SQLiteStore(path), path


class WalTests(unittest.TestCase):
    def test_file_db_opens_in_wal(self):
        """Readers should not block on a poll's write. WAL is how sqlite does that;
        DELETE journal (the default) makes a Timeline hitch every sync."""
        s, path = _file_store()
        mode = s._one('PRAGMA journal_mode')['journal_mode']
        self.assertEqual(mode.lower(), 'wal')
        # the sidecar exists once anything has been written (schema already did)
        self.assertTrue(os.path.exists(path + '-wal') or mode.lower() == 'wal')
        s.close()

    def test_memory_store_still_opens(self):
        """Tests and demos stay on :memory:, which cannot WAL. Opening one must not
        raise, and must not pretend to be a file."""
        s = MemoryStore()
        mode = s._one('PRAGMA journal_mode')['journal_mode'].lower()
        self.assertIn(mode, ('memory', 'delete', 'off'))


class BusyTimeoutTests(unittest.TestCase):
    def test_connections_wait_instead_of_failing_locked(self):
        s, _ = _file_store()
        ms = s._one('PRAGMA busy_timeout')['timeout']
        self.assertGreaterEqual(int(ms), 5000)
        s.close()

    def test_memory_store_waits_too(self):
        """Tests share one process with the fixture store; a zero timeout made
        'database is locked' a flake rather than a wait."""
        s = MemoryStore()
        self.assertGreaterEqual(int(s._one('PRAGMA busy_timeout')['timeout']), 5000)


def _index_names(s):
    return {r['name'] for r in s._rows("SELECT name FROM sqlite_master WHERE type='index'")}


def _plan(s, sql, params=()):
    return ' '.join(r['detail'] for r in s._rows('EXPLAIN QUERY PLAN ' + sql, params)).lower()


class ExternalIdIndexTests(unittest.TestCase):
    def test_index_exists_on_a_fresh_and_a_reopened_db(self):
        s, path = _file_store()
        self.assertIn('idx_message_external', _index_names(s))
        s.close()
        s2 = SQLiteStore(path)
        self.assertIn('idx_message_external', _index_names(s2))
        s2.close()

    def test_dedupe_lookup_uses_the_index(self):
        """ingest_message's first line is message_exists(external_id). Without an
        index that is a full scan of every mail ever stored."""
        s, _ = _file_store()
        s.add_message({'ExternalId': 'ext-1', 'Channel': 'email', 'Status': 'filed'})
        plan = _plan(s, 'SELECT 1 x FROM message WHERE ExternalId=?', ('ext-1',))
        self.assertIn('idx_message_external', plan)
        self.assertTrue(s.message_exists('ext-1'))
        self.assertFalse(s.message_exists('no-such'))
        s.close()

    def test_heals_a_db_that_was_created_before_the_index(self):
        s, path = _file_store()
        s._exec('DROP INDEX idx_message_external')
        self.assertNotIn('idx_message_external', _index_names(s))
        s.close()
        s2 = SQLiteStore(path)
        self.assertIn('idx_message_external', _index_names(s2))
        s2.close()


class ThreadIndexTests(unittest.TestCase):
    def test_thread_lookup_uses_the_conversation_index(self):
        s, _ = _file_store()
        s.add_message({'ExternalId': 't1', 'ConversationId': 'c-1', 'Channel': 'email',
                       'SentAt': '2026-08-20 10:00:00', 'Status': 'filed'})
        plan = _plan(s, 'SELECT * FROM message WHERE ConversationId=? ORDER BY SentAt DESC LIMIT 40', ('c-1',))
        self.assertIn('idx_message_conversation', plan)
        self.assertEqual(len(s.thread_messages('c-1')), 1)
        s.close()

    def test_pending_triage_and_task_messages_use_indexes(self):
        s, _ = _file_store()
        tid = s.create_task({'Title': 'x'}, 't')
        s.add_message({'ExternalId': 'p1', 'TaskId': tid, 'Channel': 'email', 'Status': 'triaging'})
        self.assertIn('idx_message_state', _plan(s, "SELECT * FROM message WHERE Status='triaging'"))
        self.assertIn('idx_message_task', _plan(s, 'SELECT * FROM message WHERE TaskId=?', (tid,)))
        self.assertEqual(len(s.pending_triage()), 1)
        self.assertEqual(len(s.list_messages(tid)), 1)
        s.close()


class TimelineIndexTests(unittest.TestCase):
    def test_feed_order_and_window_use_time_indexes(self):
        s, _ = _file_store()
        s.add_message({'ExternalId': 'f1', 'Channel': 'email', 'FromEmail': 'a@b.com',
                       'SentAt': '2026-08-20 10:00:00', 'Status': 'filed'})
        self.assertIn('idx_message_sent', _plan(s, 'SELECT * FROM message ORDER BY SentAt DESC, MessageId DESC LIMIT 100'))
        self.assertIn('idx_message_created', _plan(s, "SELECT * FROM message WHERE CreatedAt >= datetime('now', 'localtime', '-14 days')"))
        s.close()

    def test_known_sender_uses_the_from_index(self):
        s, _ = _file_store()
        s.add_message({'ExternalId': 's1', 'Channel': 'email', 'ConversationId': 'c1', 'FromEmail': 'pat@corp.example', 'Status': 'filed'})
        plan = _plan(s, 'SELECT 1 x FROM message WHERE FromEmail=? LIMIT 1', ('pat@corp.example',))
        self.assertIn('idx_message_from', plan)
        self.assertFalse(s.known_sender('pat@corp.example'))        # wrote once, nobody answered: not known (audit 2026-09-02)
        s.add_message({'ExternalId': 's2', 'Channel': 'email', 'ConversationId': 'c1', 'FromEmail': 'me@corp.example', 'Status': 'context'})
        self.assertTrue(s.known_sender('pat@corp.example'))         # the owner's words on their thread
        self.assertFalse(s.known_sender('nobody@corp.example'))
        s.close()


def _traced(setup, work):
    """Every statement `work(store)` runs on a file store `setup(store)` filled, on every connection it opens (the rail reads on pooled
    readers of its own) - never the store's own upkeep on opening, nor the setup's."""
    import sqlite3
    from unittest import mock
    seen, on, connect = [], [], sqlite3.connect
    def traced(*a, **k):
        cx = connect(*a, **k); cx.set_trace_callback(lambda q: on and seen.append(q)); return cx
    with mock.patch('sqlite3.connect', traced):
        s, _ = _file_store()
        setup(s); on.append(1); work(s)
    return s, seen

def _message_scans(s, seen):
    """The statements among `seen` that read the message table row by row - a mail row carries its whole body, so a scan of it reads the
    mailbox (his live app, 2026-12-02: 300 MB a scan) - as (statement, plan)."""
    import re
    out = []
    for q in dict.fromkeys(seen):
        if not q.lstrip().upper().startswith('SELECT'): continue
        names = {m[1] or 'message' for m in re.finditer(r'\b(?:FROM|JOIN)\s+message\b(?:\s+(?:AS\s+)?(?!WHERE|JOIN|LEFT|ON|ORDER|GROUP|LIMIT)(\w+))?', q, re.I)}
        plan = [r['detail'] for r in s._rows('EXPLAIN QUERY PLAN ' + q)]
        if any(d.startswith(f'SCAN {n}') and 'COVERING INDEX' not in d for d in plan for n in names): out.append((q, plan))
    return out


class PeopleReadTests(unittest.TestCase):
    def test_everyone_who_wrote_is_read_from_the_index_alone(self):
        """The prompt box names people from everyone who wrote (suggest._people -> peoplesearch.index -> store.people), read again after
        each new message - his own line is one. Grouped on the address's index it fetched every mail's whole row: seconds a keystroke."""
        def fill(s):
            for i, (e, n, st) in enumerate([('erin@northwind.example', 'Erin Blake', 'filed'), ('Erin@northwind.example', 'Erin Blake', 'new'),
                                            ('gail@vendor.example', 'Gail Moreno', 'filed'), ('ray@vendor.example', 'Ray Colton', 'context')]):
                s.add_message({'ExternalId': f'p{i}', 'Channel': 'email', 'FromEmail': e, 'FromName': n, 'SentAt': f'2026-08-2{i} 10:00:00', 'Status': st})
        got = []
        s, seen = _traced(fill, lambda s: got.extend(s.people(None)))
        self.assertEqual([(r['Email'].lower(), r['Name'], r['N']) for r in got],
                         [('gail@vendor.example', 'Gail Moreno', 1), ('erin@northwind.example', 'Erin Blake', 2)])
        self.assertTrue(any('FROM message' in q for q in seen))
        self.assertEqual(_message_scans(s, seen), [])
        s.close()


class KnownPlacesReadTests(unittest.TestCase):
    def test_every_chat_he_can_send_to_is_read_from_the_index_alone(self):
        """GET /api/send-targets, 2.4 s an ask (2026-12-31): the whole mailbox, every body with it, was read for each chat's name and date."""
        def fill(s):
            for i, (ch, conv, who, way) in enumerate([('teams', 'teams:19:a', 'Erin Blake', 'in'), ('teams', 'teams:19:a', 'Alex Doyle', 'out'),
                                                      ('whatsapp', 'whatsapp:7', 'Ray Colton', 'in'), ('email', 'thread-1', 'Gail Moreno', 'in')]):
                s.add_message({'ExternalId': f'c{i}', 'Channel': ch, 'ConversationId': conv, 'FromName': who, 'Direction': way, 'SentAt': f'2026-08-2{i} 10:00:00'})
        got = []
        s, seen = _traced(fill, lambda s: got.extend(s.chats(None)))
        self.assertEqual([(r['Cid'], r['Name'], r['N']) for r in got], [('whatsapp:7', 'Ray Colton', 1), ('teams:19:a', 'Erin Blake', 2)])
        self.assertEqual(_message_scans(s, seen), [])
        s.close()

    def test_the_bell_finds_the_turns_that_failed_by_index(self):
        """GET /api/problems, 838 a day at 0.6 s (2026-12-31): each look read every row of every chat for the few turns that failed."""
        from taskuary import chatlog, problems
        def fill(s):
            for n, state in enumerate(('failed', 'done')):
                tid = s.create_task({'Title': f'task {n}', 'Kind': 'general', 'Status': 'open'}, 'test')
                chatlog.put(s, tid, 'turn', f't:{n}', {'fail': 'the ledger did not answer'}, state=state)
        got = []
        s, seen = _traced(fill, lambda s: got.extend(problems.collect(s, all_of_them=True)))
        self.assertIn('The AI failed on 1 task', [p['title'] for p in got])
        asked = [q for q in seen if 'FROM chatlog' in q]
        self.assertTrue(asked)
        self.assertEqual([p for q in asked for p in _plan(s, q).split(' scan ')[1:]] + [q for q in asked if _plan(s, q).startswith('scan')], [])
        s.close()


class MailboxScanTests(unittest.TestCase):
    """A read that runs on every poll never reads the mailbox whole: the rail's rebuild after any write, and a task's read with a quoted
    sender in its chain. Asserted over every statement they ran, so a new one that scans is caught too."""

    def test_the_rails_rebuild_reads_no_message_row_by_row(self):
        def setup(s):
            f = Factory(s)
            for n in range(3):
                tid = s.create_task({'Title': f'task {n}', 'Kind': 'task', 'Status': 'open'}, 'test')
                f.message(task=tid, subject=f'subject {n}', body=f'body {n}')
            f.message(status='skipped', subject='a notice')
            s.reconcile_processing_membership()
        s, seen = _traced(setup, lambda s: s.processing_inventory_snapshot(fixed_now='2026-09-14 12:00:00', display_only=True, live_state=[]))
        self.assertTrue(any('processing_member' in q for q in seen), 'the rail was not built')
        self.assertEqual(_message_scans(s, seen), [])
        s.close()

    def test_a_quoted_sender_is_looked_up_by_name_through_an_index(self):
        from taskuary import senders
        def work(s):
            self.assertEqual(senders._by_name(s, 'Blake, Erin'), 'erin@vendor.example')
            self.assertEqual(senders._by_name(s, 'Gail Moreno'), '')
        s, seen = _traced(lambda s: Factory(s).message(from_name='Erin Blake', from_email='erin@vendor.example', subject='hello'), work)
        self.assertTrue(any('FromName' in q for q in seen), 'the name was not looked up')
        self.assertEqual(_message_scans(s, seen), [])
        s.close()


class RelatedIndexTests(unittest.TestCase):
    """feed() and list_tasks() look up the latest route/review/run per row. Without
    these indexes each Timeline load is N times a table scan."""

    def test_indexes_exist(self):
        s, _ = _file_store()
        names = _index_names(s)
        for ix in ('idx_route_message', 'idx_review_message', 'idx_review_task',
                   'idx_run_task', 'idx_attachment_message', 'idx_comment_task',
                   'idx_audit_entity', 'idx_dispatchq_task', 'idx_waitroom_task'):
            self.assertIn(ix, names, ix)
        s.close()

    def test_latest_route_and_review_lookups_use_them(self):
        s, _ = _file_store()
        mid = s.add_message({'ExternalId': 'r1', 'Channel': 'email', 'Status': 'filed'})
        s.add_route(mid, None, 'file', None, 'fyi', [], 'triage')
        tid = s.create_task({'Title': 't'}, 't')
        s.add_review({'TaskId': tid, 'MessageId': mid, 'Kind': 'draft', 'Status': 'pending'})
        s.start_run(tid, 'coding', 'go', 't')
        s.add_attachment({'MessageId': mid, 'Name': 'a.png', 'ContentType': 'image/png'})
        self.assertIn('idx_route_message', _plan(s, 'SELECT * FROM route WHERE MessageId=?', (mid,)))
        self.assertIn('idx_review_message', _plan(s, 'SELECT * FROM review WHERE MessageId=?', (mid,)))
        self.assertIn('idx_run_task', _plan(s, "SELECT * FROM run WHERE TaskId=? AND Status='running'", (tid,)))
        self.assertIn('idx_attachment_message', _plan(s, 'SELECT * FROM attachment WHERE MessageId=?', (mid,)))
        row = s.feed(limit=5)[0]
        self.assertEqual(row['Decision'], 'file')
        self.assertEqual(row['ReviewStatus'], 'pending')
        self.assertEqual(row['Attachments'], 1)
        s.close()


    def test_a_rows_operations_and_discussion_are_found_by_index_never_a_scan(self):
        """His profile, 2026-12-09: every walk press read the row's operations (rulebook.recommended -> operations_for) and its discussion
        (concierge._mirror) by scanning both tables whole - and every press adds to them. Each is an index lookup."""
        s, _ = _file_store()
        q = "SELECT * FROM operation WHERE (TargetKind='task' AND TargetId=?) OR (TargetKind='message' AND TargetId IN (?,?)) ORDER BY CreatedAt, rowid"
        self.assertNotIn('scan operation', _plan(s, q, (4, 7, 9)))
        for col in ('TaskId', 'MessageId'):
            self.assertNotIn('scan discussion', _plan(s, f'SELECT * FROM discussion WHERE {col}=? ORDER BY Id', (4,)), col)
        s.close()


class SnapshotJoinTests(unittest.TestCase):
    def test_one_row_per_open_task_including_ones_with_no_mail(self):
        s = MemoryStore()
        empty = s.create_task({'Title': 'typed in by hand'}, 't')
        mailed = s.create_task({'Title': 'from mail'}, 't')
        s.create_task({'Title': 'finished', 'Status': 'done'}, 't')
        s.add_message({'TaskId': mailed, 'Channel': 'email', 'Subject': 'PTO file',
                       'FromEmail': 'gw@corp.example', 'ConversationId': 'c-pto',
                       'BodyText': 'Do you have the July file?', 'Status': 'routed'})
        by = {x['task_id']: x for x in s.snapshots()}
        self.assertEqual(set(by), {empty, mailed})
        self.assertEqual(by[empty]['text'], 'typed in by hand')
        self.assertEqual(by[empty]['subjects'], [])
        self.assertEqual(by[mailed]['subjects'], ['PTO file'])
        self.assertEqual(by[mailed]['senders'], ['gw@corp.example'])
        self.assertEqual(by[mailed]['conversation_ids'], ['c-pto'])
        self.assertIn('Do you have the July file?', by[mailed]['text'])
        self.assertTrue(by[mailed]['text'].startswith('from mail'))

    def test_a_follow_up_still_attaches_to_the_open_task(self):
        """The JOIN must not drop conversation_ids or routing would open a second task."""
        from taskuary.ingest import ingest_message
        llm = lambda sys, usr: '{"intent": "task", "why": "t"}'
        s = MemoryStore()
        a = ingest_message(s, {'external_id': 'm1', 'channel': 'api', 'subject': 's',
                               'body': 'please add the new user to the system',
                               'from_email': 'a@b.com', 'conversation_id': 'c1'}, llm=llm)
        b = ingest_message(s, {'external_id': 'm2', 'channel': 'api', 'subject': 's',
                               'body': 'and one more thing', 'from_email': 'a@b.com',
                               'conversation_id': 'c1'}, llm=llm)
        self.assertEqual((b['status'], b['task_id']), ('attached', a['task_id']))


class SnapshotFreezeTests(unittest.TestCase):
    FYI = {'channel': 'api', 'subject': 'notice', 'body': 'this is an automated summary, no action needed'}

    def test_filed_mail_reuses_the_frozen_snapshot(self):
        """A catch-up of newsletters does not change the open-task picture, so rebuild once."""
        from taskuary.ingest import ingest_message
        s = MemoryStore()
        n = {'n': 0}
        real = s._load_snapshots
        s._load_snapshots = lambda: n.__setitem__('n', n['n'] + 1) or real()
        with s.freeze_snapshots():
            ingest_message(s, {**self.FYI, 'external_id': 'f1'})
            ingest_message(s, {**self.FYI, 'external_id': 'f2'})
        # at most one rebuild for the whole catch-up; mail routes by conversation identity now (PW-016),
        # so ordinary intake may not need the open-task picture at all
        self.assertLessEqual(n['n'], 1)

    def test_opening_a_task_drops_the_cache_so_the_next_on_the_thread_attaches(self):
        from taskuary.ingest import ingest_message, drain, deferred
        llm = lambda sys, usr: '{"intent": "task", "why": "t"}'
        s = MemoryStore()
        with deferred():
            ingest_message(s, {'external_id': 'd1', 'channel': 'api', 'subject': 's',
                               'body': 'please add the new user to the system',
                               'from_email': 'a@b.com', 'conversation_id': 'c-drain'}, llm=llm)
            ingest_message(s, {'external_id': 'd2', 'channel': 'api', 'subject': 's',
                               'body': 'and one more thing', 'from_email': 'a@b.com',
                               'conversation_id': 'c-drain'}, llm=llm)
        self.assertEqual(len(s.pending_triage()), 2)
        drain(s, llm=llm)
        tasks = s.list_tasks()
        self.assertEqual(len(tasks), 1)
        self.assertEqual(len(s.list_messages(tasks[0]['TaskId'])), 2)

    def test_a_picture_read_while_another_lane_opened_a_task_is_not_kept(self):
        """Triage's lanes write beside each other (ingest.drain): a picture read before one opened a task and cached after it hid that
        task from its thread's next line."""
        s = MemoryStore()
        real = s._load_snapshots
        def slow():
            got = real(); s.create_task({'Title': 'Opened by another lane', 'Status': 'open'}, 'router'); return got
        with s.freeze_snapshots():
            s._load_snapshots = slow; s.snapshots(); s._load_snapshots = real
            self.assertEqual([t['title'] for t in s.snapshots()], ['Opened by another lane'])


class ReadsOffWriterTests(unittest.TestCase):
    def test_the_task_list_never_waits_for_the_writer(self):
        """Triage reads the open goals off the task list on every mail; its WITH query went under the writer's lock, 80-200 ms a mail
        while every press and request queued behind it (the load run, 2026-11-24)."""
        import threading
        s, _ = _file_store()
        s.create_task({'Title': 'Renew the Trainly seats', 'Status': 'open'}, 'router')
        held, out = threading.Event(), {}
        def writer():
            with s.lock: held.set(); done.wait(10)
        done = threading.Event(); t = threading.Thread(target=writer); t.start(); held.wait(5)
        try:
            r = threading.Thread(target=lambda: out.setdefault('rows', s.list_tasks(active_only=True))); r.start(); r.join(3)
            self.assertEqual([x['Title'] for x in out.get('rows') or []], ['Renew the Trainly seats'], 'the read waited for the writer')
        finally: done.set(); t.join(5)


class FeedJoinTests(unittest.TestCase):
    """The Timeline used eight correlated subqueries per row. Same chips, one pass."""

    def _fixture(self):
        fx = Factory()
        d = fx.timeline()
        return fx.s, {'open': d.open, 'done': d.done_mid, 'busy': d.busy_mid, 'fyi': d.fyi_mid}

    def test_chips_match_the_latest_route_review_and_run(self):
        s, ids = self._fixture()
        by = {r['MessageId']: r for r in s.feed(limit=20)}
        self.assertEqual(by[ids['open']]['Decision'], 'create')
        self.assertEqual(by[ids['open']]['ReviewStatus'], 'pending')
        self.assertEqual(by[ids['open']]['NeedsYou'], 1)
        self.assertEqual(by[ids['open']]['Attachments'], 1)
        self.assertEqual(by[ids['open']]['ChainSize'], 2)
        self.assertEqual(by[ids['done']]['NeedsYou'], 0)
        self.assertEqual(by[ids['done']]['ReviewStatus'], 'approved')
        self.assertEqual(by[ids['busy']]['NeedsYou'], 0)   # an agent is running it
        self.assertEqual(by[ids['fyi']]['Decision'], 'file')
        self.assertEqual(by[ids['fyi']]['NeedsYou'], 0)
        self.assertEqual(by[ids['fyi']]['ChainSize'], 0)
        pending = s.feed(pending_only=True)
        pending_ids = {r['MessageId'] for r in pending}
        self.assertIn(ids['open'], pending_ids)
        self.assertNotIn(ids['done'], pending_ids)
        self.assertNotIn(ids['busy'], pending_ids)
        self.assertNotIn(ids['fyi'], pending_ids)
        self.assertEqual(len(pending_ids), 2)   # the follow-up on the open task is on you too

    def test_tag_stays_put_until_a_chip_would_change(self):
        s, ids = self._fixture()
        a = s.feed_tag()
        self.assertEqual(a, s.feed_tag())
        s.add_message({'Channel': 'email', 'Subject': 'new', 'Status': 'filed', 'BodyText': 'x',
                       'ExternalId': 'brand-new'})
        self.assertNotEqual(a, s.feed_tag())

    def test_rejecting_a_review_changes_the_tag(self):
        """Reject updates the same review row, so MAX(ReviewId) stayed put and the
        Timeline 304'd the pending chip. FeedView.decide() reloads right after."""
        fx = Factory()
        p = fx.pending_draft()
        a = fx.s.feed_tag()
        fx.s.decide_review(p.rid, 'rejected', '', 't')
        self.assertEqual(fx.s.get_review(p.rid)['Status'], 'rejected')
        self.assertNotEqual(a, fx.s.feed_tag())

    def test_holding_a_review_changes_the_tag(self):
        """hold_reviews commits without _exec; the counter has to bump there too."""
        fx = Factory()
        p = fx.pending_draft()
        a = fx.s.feed_tag()
        self.assertEqual(fx.s.hold_reviews(p.tid), 1)
        self.assertNotEqual(a, fx.s.feed_tag())
        b = fx.s.feed_tag()
        fx.s.unhold_review(p.rid)
        self.assertNotEqual(b, fx.s.feed_tag())

    def test_a_second_connection_commit_changes_the_tag(self):
        """Our _writes is per connection; data_version is how a Timeline read sees
        a poll process that opened the same file."""
        s, path = _file_store()
        other = SQLiteStore(path)
        a = s.feed_tag()
        Factory(other).message(status='filed', subject='from-elsewhere', external_id='elsewhere')
        self.assertNotEqual(a, s.feed_tag())
        other.close()
        s.close()


class ListTasksJoinTests(unittest.TestCase):
    def test_linked_system_and_message_identity_land_on_the_searchable_row(self):
        s = MemoryStore()
        tid = s.create_task({'Title': 'Fix validation', 'Summary': 'Contributor updated the branch',
                             'Source': 'github', 'SourceRef': 'https://github.com/org/app/pull/31'}, 't')
        s.add_message({'TaskId': tid, 'ExternalId': 'gh:org/app#31', 'Channel': 'github',
                       'SourceName': 'org/app', 'Subject': 'org/app#31 Fix validation',
                       'FromName': 'octocat', 'FromEmail': 'octocat@users.noreply.github.com',
                       'SourceLink': 'https://github.com/org/app/pull/31', 'Status': 'routed'})
        # The identity a task picks up from its messages is FINDABLE - which used to mean these
        # were shipped as columns for the browser to grep, and now means the search reaches them.
        self.assertEqual(s.list_tasks()[0]['SearchSources'], 'org/app')   # the label, still a column
        for word in ('github', 'org/app', 'org/app#31', 'octocat',
                     'octocat@users.noreply.github.com', 'gh:org/app#31', '/pull/31'):
            self.assertEqual([t['TaskId'] for t in s.list_tasks(q=word)], [tid], f'{word} finds it')
        # every word must match, not any of them
        self.assertEqual([t['TaskId'] for t in s.list_tasks(q='octocat validation')], [tid])
        self.assertEqual(s.list_tasks(q='octocat nonsense'), [])
        # the alphabet past ASCII: PR #49 lowered the pattern in Python and the column in SQL
        other = s.create_task({'Title': 'MULLER invoice'.replace('U', 'Ü', 1)}, 't')
        for spelling in ('müller', 'MÜLLER', 'Müller'):
            self.assertEqual([t['TaskId'] for t in s.list_tasks(q=spelling)], [other], spelling)

    def test_the_search_blobs_are_only_built_when_somebody_is_searching(self):
        """Those six GROUP_CONCAT(DISTINCT) columns aggregated the WHOLE message table on every
        call - temp B-trees and an automatic index over the result. On a real store (270 tasks,
        5,275 messages) that was 34ms of a 35ms query, and every caller paid it so that the Tasks
        tab could filter them in the browser. Search runs in SQL now, so they are built for nobody.
        SearchSources stays: Board and Tasks both draw "Report - <source>" from it.
        """
        s = MemoryStore()
        tid = s.create_task({'Title': 'Fix validation', 'Source': 'github'}, 't')
        s.add_message({'TaskId': tid, 'ExternalId': 'gh:org/app#31', 'Channel': 'github',
                       'SourceName': 'org/app', 'Subject': 'org/app#31 Fix validation',
                       'FromName': 'octocat', 'Status': 'routed'})
        row = s.list_tasks()[0]
        self.assertEqual(row['SearchSources'], 'org/app')        # the label still has its source
        for gone in ('SearchSubjects', 'SearchPeople', 'SearchEmails', 'SearchChannels',
                     'SearchExternalIds', 'SearchLinks'):
            self.assertNotIn(gone, row, f'{gone} is built for nobody now - search runs in SQL')
        # ...and what they were for still works, from the same words, without shipping them
        self.assertEqual([t['TaskId'] for t in s.list_tasks(q='org/app#31')], [tid])
        self.assertEqual([t['TaskId'] for t in s.list_tasks(q='octocat')], [tid])
        self.assertEqual(s.list_tasks(q='nothing matches this'), [])

    def test_latest_review_run_and_handover_land_on_the_row(self):
        fx = Factory()
        p = fx.handover()
        row = fx.s.list_tasks()[0]
        self.assertEqual(row['ReviewStatus'], 'pending')
        self.assertEqual(row['ReviewKind'], 'draft')
        self.assertEqual(row['RunStatus'], 'running')
        self.assertEqual(row['RunAgent'], 'codex')
        self.assertIn('HANDOVER NOTE', row['HandoverNote'])
        self.assertEqual(fx.s.list_tasks('in_progress')[0]['TaskId'], p.tid)
        self.assertEqual(fx.s.list_tasks('open'), [])

    def test_active_only_drops_old_done_and_anything_dropped(self):
        fx = Factory()
        live = fx.open_task()
        today = fx.approved_done()
        old = fx.old_done()
        fx.dropped()
        ids = {t['TaskId'] for t in fx.s.list_tasks(active_only=True)}
        self.assertEqual(ids, {live.tid, today.tid})
        self.assertIn(old.tid, {t['TaskId'] for t in fx.s.list_tasks()})


class InventoryCacheIsolationTests(unittest.TestCase):
    """The display cache hands back a structure the caller is free to write to.

    processing_inventory_snapshot overlays live worker telemetry onto every item on the way out
    (store.apply_workers), and stamps `as_of` and a fresh `snapshot_revision`. Without isolation
    the cache would keep the previous poll's agent state for ever. The copy is therefore
    load-bearing - but it copies EVERYTHING, 84k nodes on the owner's store, when the write set is
    a handful of keys. These tests pin the contract so the copy can be narrowed to the writes.
    """

    NOW = '2026-09-14 12:00:00'

    def _seeded(self):
        s = MemoryStore()
        f = Factory(s)
        for n in range(4):
            tid = s.create_task({'Title': f'task {n}', 'Kind': 'task', 'Status': 'open'}, 'test')
            f.message(task=tid, subject=f'subject {n}', body=f'body {n}')
        s.reconcile_processing_membership()
        return s

    def _snap(self, s):
        return s.processing_inventory_snapshot(fixed_now=self.NOW, display_only=True, live_state=[])

    def test_a_caller_may_write_into_what_it_is_given(self):
        s = self._seeded()
        first = self._snap(s)
        self.assertTrue(first.get('items'), 'nothing to test against')
        first['items'][0]['view']['worker_attention'] = ['MUTATED BY A CALLER']
        first['items'][0]['poisoned'] = True
        first['poisoned'] = True
        second = self._snap(s)
        self.assertNotIn('poisoned', second, 'the top level leaked into the cache')
        self.assertNotIn('poisoned', second['items'][0], 'an item leaked into the cache')
        self.assertNotEqual(second['items'][0]['view'].get('worker_attention'),
                            ['MUTATED BY A CALLER'], "a caller's write reached the next reader")

    def test_two_readers_never_share_the_objects_they_may_write_to(self):
        """The overlay writes item['view_revision'] and two keys on each view, so those three
        must be per-reader. Everything under them is read-only and may be shared."""
        s = self._seeded()
        a, b = self._snap(s), self._snap(s)
        self.assertIsNot(a, b)
        self.assertIsNot(a['items'], b['items'])
        for x, y in zip(a['items'], b['items']):
            self.assertIsNot(x, y, 'items are written to')
            self.assertIsNot(x['view'], y['view'], 'views are written to')

    def test_the_content_it_hands_back_is_the_same_either_way(self):
        s = self._seeded()
        a, b = self._snap(s), self._snap(s)
        drop = lambda d: {k: v for k, v in d.items() if k not in ('as_of', 'snapshot_revision')}
        self.assertEqual(drop(a), drop(b), 'two reads of an unchanged store must agree')

    def test_a_write_to_the_store_is_still_seen(self):
        """The cache key counts writes; a new task must not be served from a stale entry."""
        s = self._seeded()
        before = len(self._snap(s)['items'])
        tid = s.create_task({'Title': 'brand new', 'Kind': 'task', 'Status': 'open'}, 'test')
        Factory(s).message(task=tid, subject='brand new', body='brand new')
        s.reconcile_processing_membership()
        self.assertGreater(len(self._snap(s)['items']), before)


class OneReadPerRequestTests(unittest.TestCase):
    """THE OWNER, 2026-12-06: "reading the same thing a billion times? we fixed this already" - his words on an item read the task 19 times,
    its mail 19 and its comments 20 in one press. Inside one answer (store.request_reads) a read asked again is the rows it read, until
    something is written to a table it reads - a trigger's tables counted with its statement - and never kept inside an open transaction."""
    def setUp(self):
        from taskuary.store import request_reads
        self.s, _ = _file_store(); self.req = request_reads
        self.tid = self.s.create_task({'Title': 'Erin: October close', 'Kind': 'general', 'Status': 'open'}, 'owner')
        self.seen = []; self.s.cx.set_trace_callback(self.seen.append)
        for cx in self.s._readers: cx.set_trace_callback(self.seen.append)
        if self.s._rail_cx is not None: self.s._rail_cx.set_trace_callback(self.seen.append)
        import sqlite3; self._connect = sqlite3.connect
    def tearDown(self): self.s.close()
    def reads(self, table): return len([q for q in self.seen if q.lstrip().upper().startswith('SELECT') and f'FROM {table} ' in q + ' '])

    def test_a_fact_asked_twice_in_one_answer_is_read_once(self):
        with self.req():
            for _ in range(5): self.s.get_task(self.tid)
        self.assertEqual(self.reads('task'), 1)

    def test_a_write_to_another_table_keeps_it_and_one_to_its_own_reads_it_again(self):
        with self.req():
            self.assertEqual(self.s.get_task(self.tid)['Title'], 'Erin: October close')
            self.s.set_setting('owner_email', 'alex@northwind.example', 'owner')       # ...another table: the task's read stands
            self.s.get_task(self.tid)
            self.assertEqual(self.reads('task'), 1)
            self.s.update_task(self.tid, {'Title': 'Gail: October close'}, 'owner')
            self.assertEqual(self.s.get_task(self.tid)['Title'], 'Gail: October close', 'a write to its table is seen at once')

    # INSIDE HIS ONE TRANSACTION (store.one_write) a read asked again is kept too (design-gaps 3: unkept there, a walk's move read its task 28
    # times): its own write to the table is seen at once, and what was read of a write later undone is never kept
    def test_inside_one_write_a_read_is_kept_and_its_own_write_is_seen(self):
        with self.req(), self.s.one_write():
            self.s.set_setting('owner_email', 'alex@northwind.example', 'owner')       # ...the transaction is open
            for _ in range(5): self.assertEqual(self.s.get_task(self.tid)['Title'], 'Erin: October close')
            self.assertEqual(self.reads('task'), 1, 'a read asked again inside his one transaction was read again')
            self.s.update_task(self.tid, {'Title': 'Gail: October close'}, 'owner')
            self.assertEqual(self.s.get_task(self.tid)['Title'], 'Gail: October close', 'its own write to the table is seen at once')
            self.assertEqual(self.s.get_setting('owner_email'), 'alex@northwind.example', 'a setting it wrote is seen at once')
        self.assertEqual(self.s.get_task(self.tid)['Title'], 'Gail: October close')

    def test_a_rollback_leaves_no_kept_read_of_what_it_undid(self):
        with self.req():
            with self.assertRaises(RuntimeError), self.s.one_write():
                self.s.update_task(self.tid, {'Title': 'Gail: October close'}, 'owner')
                self.assertEqual(self.s.get_task(self.tid)['Title'], 'Gail: October close')    # ...read, and kept, inside it
                self.s.list_connectors(); self.s.get_setting('owner_name')
                raise RuntimeError('the press failed')
            self.assertEqual(self.s.get_task(self.tid)['Title'], 'Erin: October close', 'a read of what was rolled back was kept')
            # ...a road's own step undone inside it (its BEGIN is a savepoint there) likewise, and what stood before it stands
            with self.s.one_write():
                self.s.cx.execute('BEGIN'); self.s.cx.execute("UPDATE task SET Title='Paula: October close' WHERE TaskId=?", (self.tid,))
                self.assertEqual(self.s.get_task(self.tid)['Title'], 'Paula: October close')
                self.s.cx.rollback()
                self.assertEqual(self.s.get_task(self.tid)['Title'], 'Erin: October close', 'a read of a step undone was kept')
        # ...and no other thread is ever handed rows a transaction had not committed (the kept tables: _kept_rows)
        import threading
        seen = []
        with self.s.one_write():
            self.s._exec("UPDATE setting SET Value='Marcus Reed' WHERE Name='owner_name'"); self.s.get_setting('owner_name'); self.s.get_settings()
            t = threading.Thread(target=lambda: seen.append(self.s._kept.get('setting'))); t.start(); t.join()
            self.assertFalse(seen[0] and seen[0][1].get('owner_name') == 'Marcus Reed', 'rows not yet committed were kept for every reader')

    def test_a_setting_written_inside_one_write_is_kept_once_it_lands_and_never_when_undone(self):
        whole = lambda: len([q for q in self.seen if q.startswith('SELECT Name, Value FROM setting')])
        self.s.set_setting('owner_name', 'Alex Doyle', 'owner'); self.s.get_setting('owner_name'); n = whole()
        with self.s.one_write():
            self.s.set_setting('rail_walk', '{"on": "task:1"}', 'system'); self.s.set_setting('owner_name', 'Alex D.', 'owner')
            self.assertEqual(self.s.get_setting('owner_name'), 'Alex D.', 'its own write is seen inside it')
        self.assertEqual((self.s.get_setting('rail_walk'), self.s.get_setting('owner_name')), ('{"on": "task:1"}', 'Alex D.'))
        self.assertEqual(whole(), n, 'a setting written inside his one transaction read every setting again')
        with self.assertRaises(RuntimeError), self.s.one_write():
            self.s.set_setting('owner_name', 'Marcus Reed', 'owner'); raise RuntimeError('the press failed')
        self.assertEqual(self.s.get_setting('owner_name'), 'Alex D.', 'a setting whose write was undone was kept')

    def test_one_setting_written_is_not_the_whole_table_read_again(self):
        """The walk of 2026-12-10: a sync's progress line is a setting written at every phase, and each write let go of every kept setting -
        the next reader of any setting read the whole table again (1,500 rows on his home), a /api/settings among them at a second."""
        whole = lambda: len([q for q in self.seen if q.startswith('SELECT Name, Value FROM setting')])
        self.s.set_setting('owner_name', 'Alex Doyle', 'owner')
        self.assertEqual(self.s.get_setting('owner_name'), 'Alex Doyle'); n = whole()
        for i in range(5):
            self.s.set_setting('ingest_status', f'{{"state": "running", "phase": "{i}"}}', 'system')
            self.assertEqual(self.s.get_setting('owner_name'), 'Alex Doyle')
            self.assertEqual(self.s.get_setting('ingest_status'), f'{{"state": "running", "phase": "{i}"}}', 'the write itself is seen at once')
        self.assertEqual(whole(), n, 'a write of one setting read every setting again')
        self.s.set_setting('feed_days', 7, 'owner')                                   # ...not text as he wrote it: read back as the column keeps it
        self.assertEqual(self.s.get_setting('feed_days'), '7')
        self.s._exec("UPDATE setting SET Value='Alex D.' WHERE Name='owner_name'")    # ...and any other road's write is seen, as ever
        self.assertEqual(self.s.get_setting('owner_name'), 'Alex D.')

    def test_a_table_a_trigger_writes_is_read_again(self):
        from taskuary.store import PROCESSING_DIRTY_TABLES
        self.assertIn('task', PROCESSING_DIRTY_TABLES)
        q = 'SELECT COALESCE(MAX(Id),0) AS n FROM processing_dirty_row'
        with self.req():
            before = self.s._one(q)['n']
            self.s.update_task(self.tid, {'Title': 'Ray: schema sign-off'}, 'owner')      # ...its trigger writes processing_dirty_row
            self.assertGreater(self.s._one(q)['n'], before)

    def test_nothing_is_kept_outside_an_answer_or_inside_a_transaction(self):
        self.s.get_task(self.tid); self.s.get_task(self.tid)
        self.assertEqual(self.reads('task'), 2)
        with self.req(), self.s.lock:
            self.s.cx.execute('BEGIN IMMEDIATE')
            self.s.get_task(self.tid); self.s.cx.rollback()
            self.s.get_task(self.tid)
        self.assertEqual(self.reads('task'), 4, 'a read inside a transaction may yet be rolled back - never kept')

    def test_each_caller_gets_its_own_rows(self):
        with self.req():
            self.s.get_task(self.tid)['Title'] = 'changed by a caller'
            self.assertEqual(self.s.get_task(self.tid)['Title'], 'Erin: October close')


    def test_a_look_while_a_write_is_landing_keeps_no_row_from_before_it(self):
        """sqlite reads out of its transaction as the commit begins, the rows still the old ones to every reader: a look in that beat kept them
        under the new count, and what the write had settled read unsettled (a call held at a pressed card slept on, macOS CI 2026-12-25)."""
        import sys, threading
        # ...the two threads change places often, so a look falls inside each commit: at the usual 5 ms a macOS runner took over a minute
        self.addCleanup(sys.setswitchinterval, sys.getswitchinterval()); sys.setswitchinterval(1e-5)
        tid = Factory(self.s).task('Rota'); q = 'SELECT Title FROM task WHERE TaskId=?'
        go, landed, seen, n = threading.Barrier(2), threading.Event(), [], 100
        def look():
            for i in range(n):
                with self.req():
                    go.wait(10)
                    while not landed.is_set(): self.s._one(q, (tid,))
                    seen.append(self.s._one(q, (tid,))['Title'])
                go.wait(10)
        th = threading.Thread(target=look, daemon=True); th.start()
        for i in range(n):
            landed.clear(); go.wait(10); self.s._exec('UPDATE task SET Title=? WHERE TaskId=?', (f'Rota {i}', tid)); landed.set(); go.wait(10)
        th.join(10)
        self.assertEqual([x for i, x in enumerate(seen) if x != f'Rota {i}'], []); self.assertEqual(len(seen), n)


class ArrivalSearchTests(unittest.TestCase):
    """Triage puts a search per word of an arrival to the owner's own search (context.found_tasks). Each was a read of every task and
    every message of its own, and loaded every hit whole - seconds of a pushed mail's request on a full store. They are one read now."""

    def _setup(self, s):
        self.ids = [s.create_task({'Title': t}, 't') for t in ('Ledger export for the auditors', 'Payworth renewal', 'Lunch on Friday')]
        for i, (tid, subj) in enumerate(zip(self.ids, ('Re: the ledger export', 'Renewal quote', 'Friday'))):
            s.add_message({'TaskId': tid, 'ExternalId': f'x{i}', 'Channel': 'email', 'Subject': subj, 'FromName': 'Erin Blake',
                           'FromEmail': 'erin@northwind.example', 'BodyText': 'words ' * 2000, 'Status': 'routed'})

    def test_every_word_of_an_arrival_is_searched_in_one_read_that_opens_no_mail(self):
        from taskuary import context
        msg, got = {'subject': 'Auditors ledger export', 'body': 'Could the auditors have the ledger export before the renewal?'}, []
        s, seen = _traced(self._setup, lambda s: got.extend(context.found_tasks(s, msg)))
        self.assertTrue(got and f'(tid {self.ids[0]})' in got[0] and all(f'(tid {self.ids[2]})' not in l for l in got), got)
        reads = [q for q in seen if q.lstrip().upper().startswith('SELECT') and 'tq_fold' in q]
        self.assertEqual(len(reads), 1, 'one search for all its words')
        self.assertEqual(_message_scans(s, seen), [], 'answered from the index: no mail row is read')
        self.assertIn('idx_message_search', _plan(s, reads[0]))
        s.close()

    def test_searches_asked_together_find_what_each_finds_alone(self):
        s = MemoryStore(); self._setup(s)
        qs = ['ledger', 'LEDGER export', 'renewal', 'erin', 'friday auditors', 'nothing-here', f'TQ-{self.ids[1]}', '100%', '']
        alone = [{t['TaskId'] for t in s.list_tasks(q=q)} if q else set() for q in qs]
        self.assertEqual(s.search_ids(qs), alone)
        self.assertEqual(alone[:6] + alone[7:], [{self.ids[0]}, {self.ids[0]}, {self.ids[1]}, set(self.ids), set(), set(), set(), set()])
        self.assertIn(self.ids[1], alone[6])



class ChatWitnessTests(unittest.TestCase):
    """talked_with is asked for every chat sender of a task each time the rail is polled. It found a person by an expression over every line
    of the channel - most of a 5-27 s poll on a full store (the real-data replay, 2026-12-09) - so it goes through that person's key alone."""
    def _setup(self, s):
        line = lambda who, **kw: s.add_message({'Channel': 'whatsapp', 'ConversationId': 'grp', 'SourceName': 'team', 'FromName': who,
                                                'FromEmail': '', 'BodyText': 'y', 'Status': 'routed', **kw})
        for i in range(30): line(f'Person {i}')
        line('Ray Colton', MailMetaJson='{"alias": "+15550100"}'); line('Alex Doyle', Status='context', Direction='out')

    def test_a_person_is_found_by_their_key_not_a_walk_of_the_channel(self):
        got = []
        s, seen = _traced(self._setup, lambda s: got.extend([s.talked_with('whatsapp', 'ray colton'), s.talked_with('whatsapp', '+15550100'),
                                                             s.talked_with('whatsapp', 'person 3'), s.talked_with('whatsapp', 'nobody')]))
        self.assertEqual(got, ['answered', 'answered', None, None])
        reads = [q for q in dict.fromkeys(seen) if 'FROM message m' in q]
        self.assertTrue(reads)
        for q in reads:
            outer = [d for d in (r['detail'] for r in s._rows('EXPLAIN QUERY PLAN ' + q)) if d.split()[:2] in (['SCAN', 'm'], ['SEARCH', 'm'])]
            self.assertTrue(outer and all('<expr>' in d or 'rowid' in d.lower() for d in outer), outer)
        s.close()


def test_a_trace_taken_off_while_another_thread_is_mid_statement_waits_for_it():
    """Windows CI, 2026-12-09: a count took its trace off the writer while a line's start thread was inside a statement - sqlite waited
    for that statement holding the GIL, the statement's trace waited for the GIL, and both stood for good. Run apart: the old code hangs."""
    import subprocess, sys, textwrap, tempfile
    from pathlib import Path
    code = textwrap.dedent('''
        import sys, threading, time
        sys.path.insert(0, %r)
        from taskuary.store import MemoryStore
        s = MemoryStore(); s.cx.execute('CREATE TABLE t (x)'); s.cx.commit()
        inside = threading.Event()
        def slow(q): inside.set(); time.sleep(0.3)
        def work():
            with s.lock: s.cx.set_trace_callback(slow); s.cx.execute('INSERT INTO t VALUES (1)'); s.cx.commit()
        w = threading.Thread(target=work, daemon=True); w.start()
        inside.wait(5); s.cx.set_trace_callback(None); w.join(5); print('done', not w.is_alive())''') % str(Path(__file__).resolve().parents[1])
    fn = Path(tempfile.mkdtemp()) / 'trace.py'; fn.write_text(code, encoding='utf-8')
    try: out = subprocess.run([sys.executable, '-I', str(fn)], capture_output=True, text=True, timeout=30, env=os.environ).stdout
    except subprocess.TimeoutExpired: out = 'hung'
    assert 'done True' in out, out
