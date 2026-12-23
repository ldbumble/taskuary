"""THE FREEZES OF 2026-10-23: three times in a day every request waited 20-150 s and they all finished in the same second.

The Advisor's rule-promotion evidence asked the message table one full scan per sender, hundreds of them back to back on the
writer's lock, so every request's every statement queued behind it. What this pins:
  - the evidence is read in a fixed number of queries, however many senders there are (promote.py)
  - a background job's reads inside store.reads_off_writer never wait on the writer's lock
  - a wait on store.lock over a second is logged with the holder's call site, and a slow request says how long it waited vs ran
  - a request stuck behind the store never stops the loop: /api/health still answers, async routes included
"""
import asyncio, json, os, tempfile, threading, time, unittest
from unittest import mock
from loguru import logger
from taskuary import promote, server, store as store_mod
from taskuary.store import MemoryStore, SQLiteStore
from taskuary.testing import Factory
from tests.memlines import note as put_note


class Logs:
    "loguru lines while the block runs."
    def __enter__(self): self.lines = []; self.id = logger.add(lambda m: self.lines.append(m.record['message']), level='DEBUG'); return self
    def __exit__(self, *a): logger.remove(self.id)
    def having(self, s): return [l for l in self.lines if s in l]


def slow_holder(s, held, release, most=3.0):
    "A background job sitting on the writer's lock - the name is what the log must point at."
    with s.lock: held.set(); release.wait(most)


def hold(s, most=3.0):
    held, release = threading.Event(), threading.Event()
    threading.Thread(target=slow_holder, args=(s, held, release, most), daemon=True).start(); held.wait(2)
    return release


def held_elsewhere(s):
    "Another thread still sits on the writer's lock - so whatever just answered did not wait it out (counted, never timed)."
    if not s.lock.acquire(blocking=False): return True
    s.lock.release(); return False


class MoveTimes(unittest.TestCase):
    """docs/plans/task-navigation-latency.md, step 0: most slow Backs took 1-4 s, under what the slow line speaks of, and nothing said why."""
    def test_a_move_says_its_parts_however_quick_and_the_page_s_last_one(self):
        from fastapi.testclient import TestClient
        s = MemoryStore(); s.create_task({'Title': 'Renew the Payworth terms', 'Kind': 'general'}, 'owner')
        with mock.patch.object(server, 'store', s), Logs() as said:
            c = TestClient(server.app)
            r = c.post('/api/walk/open', json={'key': 'task:1', 'press': 'p1abc', 'light': True, 'was': {'press': 'p0', 'how': 'next', 'queued': 3, 'landed': 1, 'answered': 40, 'drawn': 55}})
            self.assertEqual(r.status_code, 200, r.text)
            self.assertEqual(c.post('/api/walk/next', json={'was': {'press': 'Payworth terms'}}).status_code, 422, 'only an id, never words')
        line = said.having('/api/walk/open')[0]
        for w in ('press=p1abc', 'tid=1', 'open=fresh', 'move ', 'opening ', 'reads ', 'transcript ', 'lock wait'): self.assertIn(w, line)
        self.assertNotIn('Payworth', line)
        self.assertIn('press=p0, how=next, queued=3', said.having('a move on the page')[0])


class LockEvidence(unittest.TestCase):
    def test_a_long_wait_names_the_waiter_and_the_holder(self):
        s = MemoryStore()
        with mock.patch.object(store_mod, 'LOCK_SLOW_WAIT', 0.0), Logs() as log:      # any wait at all: the line, never a race with the clock
            release = hold(s); threading.Timer(0.2, release.set).start()
            s.get_setting('anything')
        line, = log.having('store.lock:')[:1] or [None]
        self.assertIsNotNone(line, log.lines)
        self.assertIn('waited', line); self.assertIn('slow_holder', line, 'the holder is named by its call site')
        self.assertIn('test_store_stalls.py', line); self.assertIn('hand-off', line)

    def test_a_long_hold_is_logged_when_it_ends(self):
        s = MemoryStore()
        with mock.patch.object(store_mod, 'LOCK_SLOW_HOLD', 0.05), Logs() as log:
            with s.lock: time.sleep(0.1)                       # the sleep is the point: a hold longer than LOCK_SLOW_HOLD
        self.assertTrue(any('held' in l and 'test_a_long_hold_is_logged_when_it_ends' in l for l in log.having('store.lock:')), log.lines)

    def test_a_free_lock_logs_nothing_and_stays_reentrant(self):
        s = MemoryStore()
        with Logs() as log:
            with s.lock:
                with s.lock: s.set_setting('k', 'v', 't')
            self.assertTrue(s.lock.acquire(blocking=False)); s.lock.release()
        self.assertEqual(log.having('store.lock:'), [])
        self.assertEqual(s.get_setting('k'), 'v')

    def test_the_meter_counts_only_this_requests_wait(self):
        s = MemoryStore()
        release = hold(s); threading.Timer(0.3, release.set).start()
        with store_mod.lock_wait_meter() as m: s.get_setting('x')
        self.assertGreater(m[0], 0, 'the wait behind the holder is counted')
        with store_mod.lock_wait_meter() as m2: s.get_setting('x')
        self.assertEqual(m2[0], 0.0, 'a free lock is no wait')


class ReadsOffTheWriter(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.mkdtemp(); self.s = SQLiteStore(os.path.join(self.dir, 'db.sqlite'))
        self.s.set_setting('owner_email', 'alex@northwind.example', 'test')

    def tearDown(self): self.s.close()

    def test_a_select_inside_does_not_wait_for_a_held_writer(self):
        release = hold(self.s)
        try:
            with self.s.reads_off_writer(): v = self.s.get_setting('owner_email')
            still = held_elsewhere(self.s)
        finally: release.set()
        self.assertEqual(v, 'alex@northwind.example'); self.assertTrue(still, 'it read on a reader connection, the writer still held')

    def test_outside_it_reads_no_longer_queue_on_the_writer(self):
        "Every plain read is off the writer now (2026-10-28) - a setting read behind a census was the console's whole flood."
        release = hold(self.s)
        try: v = self.s.get_setting('owner_email'); still = held_elsewhere(self.s)
        finally: release.set()
        self.assertEqual(v, 'alex@northwind.example'); self.assertTrue(still, 'answered while the writer was still held')

    def test_a_memory_store_still_reads_under_the_lock(self):
        s = MemoryStore(); s.set_setting('owner_email', 'alex@northwind.example', 'test'); release = hold(s, most=30); got = []
        th = threading.Thread(target=lambda: got.append(s.get_setting('owner_email'))); th.start()
        try: th.join(0.2); self.assertTrue(th.is_alive(), 'one connection: nowhere else to read'); self.assertEqual(got, [])
        finally: release.set(); th.join(10)
        self.assertEqual(got, ['alex@northwind.example'], 'and it reads once the writer lets go')

    def test_writes_and_reads_in_a_writer_transaction_stay_on_the_writer(self):
        with self.s.reads_off_writer():
            self.s.set_setting('k', 'one', 't')
            self.assertEqual(self.s.get_setting('k'), 'one', 'a committed write is read back')
            with self.s.lock:
                self.s.cx.execute('BEGIN IMMEDIATE')
                self.s.cx.execute("UPDATE setting SET Value='two' WHERE Name='k'")
                self.assertEqual(self.s._one("SELECT Value FROM setting WHERE Name='k'")['Value'], 'two', 'its own uncommitted write')
                self.s.cx.rollback()
        self.assertEqual(self.s.get_setting('k'), 'one')

    def test_the_advisor_run_reads_off_the_writer(self):
        from taskuary import assistant
        seen = []
        def spy(*a, **k): seen.append(getattr(store_mod._OFF_WRITER, 'on', False)); return {'ran': True, 'said': 0}
        with mock.patch.object(assistant, '_run', spy), mock.patch.object(assistant, 'retry_stuck_ideas', lambda *a: None):
            assistant.run(self.s, None, force=True, instruction='x', watch_source_ids=[], watch_sources=[])
        self.assertEqual(seen, [True])
        self.assertFalse(getattr(store_mod._OFF_WRITER, 'on', False), 'and only for the run')


class PromotionReadsOnce(unittest.TestCase):
    def test_the_evidence_is_a_fixed_number_of_queries_however_many_senders(self):
        def count(n):
            s = MemoryStore(); s.set_setting('calendar_enabled', '0', 'test')
            for i in range(n):
                em = f'news{i}@vendor{i}.example'
                mid = s.add_message({'ConversationId': f'email:{em}', 'Channel': 'email', 'Subject': 'Issue', 'FromEmail': em,
                                     'BodyText': 'news', 'Status': 'filed', 'SenderClass': 'automated'})
                s.add_route(mid, None, 'ignore', None, 'not ours', [], 'owner')
            calls = []
            real = s._rows
            with mock.patch.object(s, '_rows', lambda q, p=(): calls.append(q) or real(q, p)): ev = promote.evidence(s)
            self.assertEqual(len(ev), n); self.assertTrue(all(r['down'] for r in ev.values()))
            return len(calls)
        self.assertEqual(count(3), count(40), 'one scan per question, not one per sender')

    def test_a_mail_made_work_is_taken_up_on_its_own_thread(self):
        """The owner's own moves, read off the route log (the notes table is gone, 2026-10-27): a put-down and a mail made work."""
        s, em = MemoryStore(), 'digest@vendor.example'
        old, new = (s.add_message({'ConversationId': cid, 'Channel': 'email', 'Subject': 'Weekly digest', 'FromEmail': em.upper(),
                                   'BodyText': 'x', 'Status': 'filed'}) for cid in ('email:old', 'email:new'))
        s.add_route(old, None, 'ignore', None, 'not ours', [], 'owner')
        s.add_route(new, None, 'create', None, 'made a task', [], 'owner')
        ev = promote.evidence(s)[em]
        self.assertEqual((ev['down'], ev['up']), ({'email:old'}, {'email:new'}))


class TheLoopStaysFree(unittest.TestCase):
    """A route stuck behind the store waits in the thread pool; the loop - and /api/health with it - keeps answering."""
    def setUp(self):
        import httpx
        self.s = MemoryStore(); self.tid = Factory(self.s).task(title='Renew the vendor contract')
        hdr = {'X-Taskuary-Token': server.cfg['server'].get('token') or ''}
        t = httpx.ASGITransport(app=server.app)
        self.send = lambda m, path, **kw: t.handle_async_request(httpx.Request(m, 'http://testserver' + path, headers={**hdr, **kw.pop('headers', {})}, **kw))

    def beside(self, method, path, free=None, **kw):
        """(the stuck request, still in flight when /api/health answered?, health's status). Held 30 s at most: on the loop, the stuck one
        would hold the health check until the hold ran out, and be done by then - in_flight is the proof, never a clock. `free` is let go
        with the store, for a stand-in that blocks on its own."""
        release = hold(self.s, most=30)
        async def main():
            stuck = asyncio.create_task(self.send(method, path, **kw))
            await asyncio.sleep(0.3)            # a beat for the stuck one to reach the lock - on the loop it would hold it from its first step
            h = await self.send('GET', '/api/health')
            in_flight = not stuck.done(); release.set(); free and free.set()
            r = await asyncio.wait_for(stuck, 10); await r.aread()
            return r, in_flight, h.status_code
        with mock.patch.object(server, 'store', self.s): return asyncio.run(main())

    def test_a_task_read_behind_the_lock(self):
        r, in_flight, health = self.beside('GET', f'/api/tasks/{self.tid}')
        self.assertTrue(in_flight); self.assertEqual((r.status_code, health), (200, 200))

    def test_an_image_paste_behind_the_lock(self):
        r, in_flight, health = self.beside('POST', f'/api/tasks/{self.tid}/waitroom/image', content=b'\x89PNG....',
                                           headers={'content-type': 'image/png'})
        self.assertTrue(in_flight, 'it waited on the store - off the loop'); self.assertEqual((r.status_code, health), (200, 200))

    def test_a_transcription_never_holds_the_loop(self):
        from taskuary import voice
        talking, done = threading.Event(), threading.Event()
        def slow(store, data, mime, name, mic=False, **kw): talking.set(); done.wait(30); return {'text': 'call Erin back'}   # a service still talking
        with mock.patch.object(voice, 'transcribe', slow):
            r, in_flight, health = self.beside('POST', '/api/voice/transcribe', free=done, content=b'audio', headers={'content-type': 'audio/webm'})
        self.assertTrue(in_flight, 'the loop answered while the service was still talking'); self.assertEqual(health, 200)
        self.assertEqual(json.loads(r.content), {'text': 'call Erin back'})

    def test_a_slow_request_says_what_it_waited_on(self):
        with mock.patch.object(server, 'SLOW_REQUEST', 0.1), Logs() as log:
            r, *_ = self.beside('GET', f'/api/tasks/{self.tid}')
        line = next((l for l in log.having(f'GET /api/tasks/{self.tid} -> 200')), '')
        self.assertIn('store.lock wait', line); self.assertIn('ran', line)
        waited = float(line.split('store.lock wait ')[1].split('s')[0])
        self.assertGreater(waited, 0.1, 'the wait rode into the thread pool with the request')

    def test_a_slow_request_names_where_in_our_code_it_sat(self):
        """The owner's live app, 2026-12-08: the rail took 5 s a read for a day and nothing said where. A slow request's line names the
        places in Taskuary's code its thread sat in, sampled while it ran."""
        from fastapi.testclient import TestClient
        from taskuary import slowwhere
        def slow(*a, **k): time.sleep(0.8); return {}         # the sleep is the point: a handler busy in its own work
        made = []
        real = threading.Thread.start
        def start(t): made.append(t.name); return real(t)
        with mock.patch.object(server, 'store', self.s), mock.patch.object(server, 'SLOW_REQUEST', 0.1), \
             mock.patch.object(slowwhere, 'AFTER', 0.05), mock.patch.object(server, '_task_detail', slow), \
             mock.patch.object(threading.Thread, 'start', start), Logs() as log:
            TestClient(server.app).get(f'/api/tasks/{self.tid}')
        # ...and it looks from the loop the request ran on, never a thread of its own (CI, 2026-12-08: a sampler thread left running was
        # counted by the tests that count threads, and spun on one that stood a list in for time.sleep)
        mine = [n for n in made if 'slow' in n]
        line = next((l for l in log.having(f'GET /api/tasks/{self.tid} -> ')), '')
        # ...the handler's own place in the chain, wherever the stand-in it called is counted (on CI the test file sits under the repo too)
        self.assertRegex(line, r'it sat in (.* < )?server\.py:\d+ task_detail\b.*\(\d+%\)')
        self.assertFalse(slowwhere._RUN, 'a request ended is no longer watched')
        self.assertEqual(mine, [], 'no thread of its own')

    def test_an_agents_tool_call_never_queues_behind_the_pages_reads(self):
        """Real loop r004: an agent's tool calls answered in 6-15 s while the page's polls held the shared threads, one long
        enough that the CLI's transport gave up - and the slow line named no tool and no place. Every shared thread held by a read here, the
        call answers at once, and a slow one says which tool it ran and where it sat."""
        import anyio
        from taskuary import agenttools, slowwhere
        busy, free = threading.Event(), threading.Event()
        def stuck(*a, **k): busy.set(); free.wait(30); return {}         # a page read holding its thread - until let go, never by a clock
        def tool(*a, **k): time.sleep(0.4); return 'Renew the vendor contract'   # the sleep is the point: the tool's own work
        rpc = {'jsonrpc': '2.0', 'id': 1, 'method': 'tools/call', 'params': {'name': 'my_task', 'arguments': {}}}
        async def main():
            lim = anyio.to_thread.current_default_thread_limiter(); was, lim.total_tokens = lim.total_tokens, 1
            try:
                read = asyncio.create_task(self.send('GET', f'/api/tasks/{self.tid}'))
                await asyncio.to_thread(busy.wait, 5)
                r = await asyncio.wait_for(self.send('POST', f'/api/mcp?task={self.tid}', json=rpc), 30)
                held = not read.done()
                free.set(); await asyncio.wait_for(read, 10); await r.aread()
                return r, held
            finally: free.set(); lim.total_tokens = was
        with mock.patch.object(server, 'store', self.s), mock.patch.object(server, '_task_detail', stuck), \
             mock.patch.object(agenttools, 'call', tool), mock.patch.object(server, 'SLOW_REQUEST', 0.1), \
             mock.patch.object(slowwhere, 'AFTER', 0.05), Logs() as log:
            r, held = asyncio.run(main())
        self.assertEqual(r.status_code, 200); self.assertIn('Renew the vendor contract', r.content.decode())
        self.assertTrue(held, 'it answered while the read still held the shared thread')
        line = next((l for l in log.having('POST /api/mcp -> 200')), '')
        self.assertIn('ran my_task', line); self.assertRegex(line, r'it sat in (.* < )?server\.py:\d+ _run < ')

    def test_a_slow_request_is_sampled_on_its_own_thread_never_another_requests(self):
        """Every plain route is run by one wrapper, so its code is on every request's thread: looked for by it, a slow request was sampled
        on whichever request's thread came first, and its line named work that was never its own (three slow lines, one cause)."""
        import collections
        from taskuary import slowwhere
        routes = {r.path: r.endpoint for r in server.app.routes if getattr(r, 'methods', None) and 'GET' in r.methods}
        busy, free = threading.Event(), threading.Event()
        def slow(*a, **k): busy.set(); free.wait(5); return {}
        look = lambda path: {'scope': {'endpoint': routes[path]}, 'hits': collections.Counter(), 'n': 0}
        mine, other = look('/api/tasks/{task_id}'), look('/api/problems')
        with mock.patch.object(server, 'store', self.s), mock.patch.object(server, '_task_detail', slow):
            th = threading.Thread(target=lambda: routes['/api/tasks/{task_id}'](self.tid)); th.start()
            try:
                self.assertTrue(busy.wait(5))
                slowwhere.sample(mine); slowwhere.sample(other)
            finally: free.set(); th.join()
        self.assertEqual((mine['n'], other['n']), (1, 0))


if __name__ == '__main__': unittest.main()
