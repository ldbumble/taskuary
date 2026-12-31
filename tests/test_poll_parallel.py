"""Independent connector HTTP waits overlap; SQLite writes stay on one thread.

Outlook vs Slack vs GitHub do not share a conversation, so their network waits can
run at the same time. WAL still wants a single writer, and drain of the same
conversation stays sequential - that is a later pass, not this one.
"""
import threading, unittest
from unittest import mock

from taskuary import channels
from taskuary.store import MemoryStore


def arm(s, typ, address=None):
    cid = s.get_connector_by_type(typ)['ConnectorId']
    s.save_connector({'ConnectorId': cid, 'Secret': 'tok', 'Active': 1}, 't')
    ch = channels.CH2SRC[typ]
    addr = address or ('me@x.example' if ch == 'email' else 'C1')
    s.touch_source(s.save_source({'Channel': ch, 'Address': addr, 'Owner': 'me', 'Active': 1,
                                  'ConnectorId': cid}, 't'))      # read before: what comes is new work, not a first read's history
    return cid


class ParallelPollTests(unittest.TestCase):
    def test_http_waits_overlap(self):
        s = MemoryStore()
        arm(s, 'outlook')
        arm(s, 'slack')
        mail_on, slack_on, met = threading.Event(), threading.Event(), {}
        def mail(*a, **k): mail_on.set(); met['outlook'] = slack_on.wait(10); return []      # each read stays open until the other has begun
        def slack(*a, **k): slack_on.set(); met['slack'] = mail_on.wait(10); return {}
        with mock.patch.object(channels, '_mail_msgs', side_effect=mail), \
             mock.patch.object(channels, '_slack', side_effect=slack), \
             mock.patch.object(channels, 'graph_token', return_value='t'):
            channels.poll_channels(s)
        self.assertEqual(met, {'outlook': True, 'slack': True}, 'each must start before the other finishes')

    def test_writes_hop_onto_one_thread(self):
        s = MemoryStore()
        arm(s, 'outlook')
        arm(s, 'slack')
        ids = []
        real = type(s)._exec
        def wrapped(st, q, p=()):
            ids.append(threading.current_thread().ident)
            return real(st, q, p)
        # ...the pool's writes: filing runs after the workers close, on the poll's own thread (its mark-read start, on by default since 74dff4ba1)
        from taskuary import filing
        with mock.patch.object(type(s), '_exec', wrapped), \
             mock.patch.object(filing, 'file_handled', lambda store: None), \
             mock.patch.object(channels, '_mail_msgs', return_value=[]), \
             mock.patch.object(channels, '_slack', return_value={}), \
             mock.patch.object(channels, 'graph_token', return_value='t'):
            channels.poll_channels(s)
        self.assertTrue(ids)
        self.assertEqual(len(set(ids)), 1, f'writes used threads {set(ids)}')

    def test_one_connector_does_not_need_the_pool(self):
        s = MemoryStore()
        arm(s, 'telegram')
        from taskuary import messengers
        with mock.patch.object(messengers, 'poll_telegram', return_value=0) as poll:
            channels.poll_channels(s)
        poll.assert_called_once()

    def test_poll_does_not_drain(self):
        """Drain of the same conversation stays sequential, on the poll thread, after
        the workers close. poll_channels itself must not judge."""
        s = MemoryStore()
        arm(s, 'outlook')
        arm(s, 'slack')
        with mock.patch.object(channels, '_mail_msgs', return_value=[]), \
             mock.patch.object(channels, '_slack', return_value={}), \
             mock.patch.object(channels, 'graph_token', return_value='t'), \
             mock.patch('taskuary.ingest.drain') as drain:
            channels.poll_channels(s)
        drain.assert_not_called()

    def test_poll_workers_store_while_the_parent_defers(self):
        """Two connectors, parent holds deferred(): workers must queue, not triage."""
        from taskuary import ingest
        s = MemoryStore()
        arm(s, 'outlook')
        arm(s, 'slack')
        mail = {'id': 'm1', 'subject': 'hi', 'isRead': True, 'hasAttachments': False,
                'from': {'emailAddress': {'name': 'A', 'address': 'a@b.c'}},
                'body': {'content': 'please look', 'contentType': 'text'},
                'conversationId': 'c1', 'receivedDateTime': '2026-08-20T19:03:00Z',
                'webLink': 'https://outlook/1', 'toRecipients': [], 'ccRecipients': []}
        def mails(*a, **k):
            if k.get('folder') == 'sentitems': return []
            return [mail]
        asked = []
        def llm(*a, **k):
            asked.append(1)
            return '{"intent": "fyi", "why": "t"}'
        with mock.patch.object(channels, '_mail_msgs', side_effect=mails), \
             mock.patch.object(channels, '_slack', return_value={'messages': [{'ts': '1.0', 'text': 'hi', 'user': 'U'}]}), \
             mock.patch.object(channels, 'graph_token', return_value='t'), \
             mock.patch('taskuary.llm.build_llm', return_value=llm):
            with ingest.deferred():
                channels.poll_channels(s)
        self.assertTrue(s.pending_triage(), 'poll workers must store, not judge')
        self.assertEqual(asked, [])
        ingest.drain(s, llm=llm)
        self.assertTrue(asked)
        self.assertEqual(s.pending_triage(), [])

    def test_workers_judge_when_the_parent_is_not_deferring(self):
        """Without a parent deferred(), the pool must not wrap itself in one - that would
        queue every catch-up that is not a TestClient poll."""
        from taskuary import ingest
        s = MemoryStore()
        arm(s, 'outlook')
        arm(s, 'slack')
        mail = {'id': 'm2', 'subject': 'hi', 'isRead': True, 'hasAttachments': False,
                'from': {'emailAddress': {'name': 'A', 'address': 'a@b.c'}},
                'body': {'content': 'please look', 'contentType': 'text'},
                'conversationId': 'c2', 'receivedDateTime': '2026-08-20T19:03:00Z',
                'webLink': 'https://outlook/2', 'toRecipients': [], 'ccRecipients': []}
        def mails(*a, **k):
            if k.get('folder') == 'sentitems': return []
            return [mail]
        asked = []
        def llm(*a, **k):
            asked.append(1)
            return '{"intent": "fyi", "why": "t"}'
        with mock.patch.object(channels, '_mail_msgs', side_effect=mails), \
             mock.patch.object(channels, '_slack', return_value={'messages': [{'ts': '1.0', 'text': 'hi', 'user': 'U'}]}), \
             mock.patch.object(channels, 'graph_token', return_value='t'), \
             mock.patch('taskuary.llm.build_llm', return_value=llm):
            channels.poll_channels(s)
        self.assertTrue(asked, 'workers must judge when nobody is deferring')
        self.assertEqual(s.pending_triage(), [])


class WriterProxyTests(unittest.TestCase):
    def test_a_store_read_through_a_poll_writer_hands_back_its_connection_not_a_hop(self):
        """The owner's live app, 2026-12-08: a re-plan read the chat through a poll worker's writer, whose store.cx came back as a hop -
        "'function' object has no attribute 'execute'" - and the chat's card writer died with it. Only the store's own methods hop."""
        import os, sqlite3, tempfile
        from taskuary.store import SQLiteStore
        d = tempfile.mkdtemp(); s = SQLiteStore(os.path.join(d, 't.db'))
        w = channels._Writer(s)
        try:
            self.assertIsInstance(w.cx, sqlite3.Connection, 'the connection, as the store holds it')
            self.assertEqual(w.cx.execute('SELECT 1').fetchone()[0], 1)
            self.assertEqual(w.list_tasks(), [], "the store's methods still hop onto its one thread")
        finally: w.close(); s.close()

    def test_a_hop_never_waits_on_its_writer_where_that_cannot_end(self):
        """The owner's live app, 2026-12-09, hung on a restart's catch-up: an agent's session kept the poll's writer as its store, took the
        store's lock through it (`with store.lock`, its hand-over) and hopped a read; the writer's thread was at a worker's insert, waiting on
        that lock - neither moved again. A hop under the lock, a hop from the writer's own thread, and one after the poll closed it run here."""
        import os, tempfile
        from taskuary.store import SQLiteStore
        d = tempfile.mkdtemp(); s = SQLiteStore(os.path.join(d, 't.db'))
        w, got = channels._Writer(s), {}
        def held():
            with w.lock: w.set_setting('k', 'held', 't'); got['held'] = w.get_setting('k')
        def nested(): got['nested'] = w.do(lambda: w.set_setting('k', 'nested', 't') or w.get_setting('k'))
        def ingested(): w.set_setting('k', 'worker', 't'); got['worker'] = 1
        try:
            for f in (held, nested):
                t = threading.Thread(target=f, daemon=True); t.start(); t.join(10)
                self.assertFalse(t.is_alive(), f'{f.__name__}: a hop that waits on its own writer never ends')
            with w.lock:                     # ...a worker's write already at the writer while the lock is held: it waits, and then lands
                t = threading.Thread(target=ingested, daemon=True); t.start(); t.join(0.3)
                w.set_setting('k', 'under', 't')
            t.join(10); self.assertEqual(got.get('worker'), 1)
            w.close()
            t = threading.Thread(target=lambda: got.update(closed=w.get_setting('k')), daemon=True); t.start(); t.join(10)
            self.assertFalse(t.is_alive(), 'a hop kept past its poll waits on a queue nobody reads')
            self.assertEqual((got['held'], got['nested'], got['closed']), ('held', 'nested', 'worker'))
        finally: w.close(); s.close()


if __name__ == '__main__':
    unittest.main()
