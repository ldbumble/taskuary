"""Show first, judge next.

A sync was one long silence: each message waited for its own AI call before it appeared on
the timeline, so a forty-mail catch-up was minutes of "syncing" and then everything at once.
Inside ingest.deferred() a message is STORED and shown at once, wearing 'triaging'; drain()
then judges the queue in arrival order and each row lands - in place, same MessageId - where
its verdict puts it. Nothing that costs nothing waits: dedupe, feeds and policies still answer
immediately, and outside deferred() nothing changes at all.
"""
import json, unittest

from taskuary import ingest
from taskuary.store import MemoryStore

OWNER = 'me@corp.example'


def mail(i, **over):
    return {'external_id': f'q{i}', 'channel': 'email', 'conversation_id': f'conv-{i}', 'from_email': f'p{i}@client.example',
            'subject': f'Question {i}', 'body': 'Can you check the ledger for me?', 'to': [OWNER], **over}


def oracle(intent, seen=None):
    def f(sys_, usr_, **kw):
        if seen is not None: seen.append(usr_)
        return '{"intent": "%s", "why": "oracle"}' % intent
    return f


class DeferredIngestTests(unittest.TestCase):
    def setUp(self):
        self.s = MemoryStore()
        self.s.save_source({'Channel': 'email', 'Address': OWNER, 'Owner': 'me', 'Active': 1}, 'test')
        ingest._PENDING.clear()

    def test_inside_deferred_the_message_is_shown_at_once_and_judged_by_nobody_yet(self):
        asked = []
        with ingest.deferred():
            out = ingest.ingest_message(self.s, mail(1), llm=oracle('task', asked))
        self.assertEqual((out['status'], out['task_id']), ('queued', None))
        self.assertEqual(asked, [])
        row = next(r for r in self.s.feed(limit=10) if r['MessageId'] == out['message_id'])
        self.assertEqual((row['MsgStatus'], row['NeedsYou'], row['Decision']), ('triaging', 0, 'queued'))
        self.assertIn('triage decides next', row['RouteReason'])

    def test_drain_judges_in_place_and_in_order(self):
        with ingest.deferred():
            a = ingest.ingest_message(self.s, mail(1))['message_id']
            b = ingest.ingest_message(self.s, mail(2, conversation_id='conv-1', external_id='q2'))['message_id']   # same thread
        asked = []
        self.assertEqual(ingest.drain(self.s, llm=oracle('task', asked)), 2)
        ra, rb = self.s.get_message(a), self.s.get_message(b)
        self.assertEqual((ra['Status'], rb['Status']), ('routed', 'routed'))
        self.assertIsNotNone(ra['TaskId']); self.assertEqual(rb['TaskId'], ra['TaskId'])   # the second joined the first's task
        # ...and the follower is judged too: what a reply on an open task IS is triage's call, not the
        # task's kind (the owner, 2026-09-03: "the triage should realize that")
        self.assertEqual(len(asked), 2)
        self.assertEqual(len([m for m in self.s.scan_messages() if m['Subject'].startswith('Question')]), 2)   # no duplicate rows
        self.assertEqual(self.s.pending_triage(), [])

    def test_a_drain_in_a_later_process_rebuilds_the_message_from_its_row(self):
        with ingest.deferred():
            mid = ingest.ingest_message(self.s, mail(1, cc=['dana@corp.example']))['message_id']
        ingest._PENDING.clear()                                                             # the app restarted
        asked = []
        ingest.drain(self.s, llm=oracle('reply_only', asked))
        self.assertEqual(self.s.get_message(mid)['Status'], 'routed')
        self.assertIn('"addressed_to_you": "to"', asked[0])                                 # the To/Cc lines survived the restart
        self.assertEqual(self.s.get_task(self.s.get_message(mid)['TaskId'])['Kind'], 'reply')

    def test_a_duplicate_arriving_while_pending_is_still_a_duplicate(self):
        with ingest.deferred():
            ingest.ingest_message(self.s, mail(1))
            self.assertEqual(ingest.ingest_message(self.s, mail(1))['status'], 'duplicate')

    def test_feeds_and_policies_do_not_wait(self):
        self.s.save_policy({'Name': 'noise', 'Kind': 'sender', 'Pattern': 'noreply@bank.example', 'Action': 'ignore',
                            'Reason': 'statements', 'SortOrder': 10, 'Active': 1}, 'test')
        with ingest.deferred():
            feed = ingest.ingest_message(self.s, mail(1), file_only=True)
            ign = ingest.ingest_message(self.s, mail(2, from_email='noreply@bank.example'))
        self.assertEqual((feed['status'], ign['status']), ('feed', 'ignored'))
        self.assertEqual(self.s.pending_triage(), [])

    def test_a_triage_that_raises_files_the_message_and_the_queue_moves_on(self):
        with ingest.deferred():
            bad = ingest.ingest_message(self.s, mail(1))['message_id']
            good = ingest.ingest_message(self.s, mail(2))['message_id']
        def flaky(sys_, usr_, **kw):          # by its words, not its turn: two threads are judged side by side (LaneTests)
            if 'Question 1' in usr_: raise RuntimeError('model down')
            return '{"intent": "task", "why": "ok"}'
        ingest.drain(self.s, llm=flaky)
        self.assertEqual(self.s.get_message(bad)['Status'], 'error')      # PW-036: a failure is an error with a retry, not fyi
        row = next(r for r in self.s.feed(limit=10) if r['MessageId'] == bad)
        self.assertIn('AI triage failed', row['RouteReason'])
        route = self.s.message_routes(bad)[-1]
        self.assertEqual(route['ParseError'], 'model down')
        self.assertIsNone(route['RawOutput'])
        self.assertEqual(self.s.get_message(good)['Status'], 'routed')

    def test_outside_deferred_nothing_changes(self):
        out = ingest.ingest_message(self.s, mail(1), llm=oracle('task'))
        self.assertEqual(out['status'], 'created')
        self.assertEqual(self.s.pending_triage(), [])

    def test_a_nameless_thread_does_not_inherit_deferred(self):
        """A TestClient poll holds deferred() on its own thread. Unittest's MainThread, and a
        random worker, must still judge - or the rest of the suite queues forever. poll_channels'
        pool inherits on purpose; that is a different test."""
        import threading
        asked, started, mid = [], threading.Event(), {}
        def worker():
            started.wait(1)
            mid['id'] = ingest.ingest_message(self.s, mail(9), llm=oracle('task', asked))['message_id']
        t = threading.Thread(target=worker)
        t.start()
        with ingest.deferred():
            started.set()
            t.join(2)
        self.assertFalse(t.is_alive())
        self.assertNotEqual(self.s.get_message(mid['id'])['Status'], 'triaging')
        self.assertEqual(len(asked), 1)

    def test_inner_deferred_does_not_turn_the_outer_off(self):
        asked = []
        with ingest.deferred():
            with ingest.deferred():
                pass
            ingest.ingest_message(self.s, mail(3), llm=oracle('task', asked))
        self.assertEqual(asked, [])
        self.assertEqual(self.s.pending_triage()[0]['Status'], 'triaging')

    def test_the_next_call_after_deferred_judges(self):
        """A TestClient lifespan used to leave deferred() on for the whole process, so the
        next test stored instead of judging (macOS: 'queued' where 'filed' was due)."""
        asked = []
        with ingest.deferred():
            ingest.ingest_message(self.s, mail(1), llm=oracle('task', asked))
        self.assertEqual(asked, [])
        out = ingest.ingest_message(self.s, mail(2), llm=oracle('task', asked))
        self.assertEqual(out['status'], 'created')
        self.assertEqual(len(asked), 1)
        self.assertEqual(self.s.get_message(out['message_id'])['Status'], 'routed')
        self.assertEqual(self.s.pending_triage()[0]['ExternalId'], 'q1')   # the deferred one is still waiting

    def test_a_worker_sees_the_parent_is_deferring_without_inheriting_it(self):
        """poll_channels' pool asks _parent_deferring(); a random thread must not start
        storing just because some other thread is inside deferred()."""
        import threading
        seen = {}
        def worker():
            seen['parent'] = ingest._parent_deferring()
            seen['self'] = ingest._deferring()
        t = threading.Thread(target=worker)
        with ingest.deferred():
            t.start(); t.join(2)
        self.assertEqual(seen, {'parent': True, 'self': False})


class LaneTests(unittest.TestCase):
    """TRIAGE JUDGES CONVERSATIONS SIDE BY SIDE (the load run, 2026-11-24): one lane judged every mail of the app, so 100 mails took
    15 minutes and the agents behind them starved. Order is kept within a conversation only: a thread's reply is judged after its
    parent has landed and joins the parent's task; different threads are judged at once; no mail is claimed twice - a
    verdict that would open a task while another lane opened one only asks whether it is that task's work."""
    def setUp(self):
        self.s = MemoryStore()
        self.s.save_source({'Channel': 'email', 'Address': OWNER, 'Owner': 'me', 'Active': 1}, 'test')
        ingest._PENDING.clear(); self.addCleanup(ingest._PENDING.clear)

    def burst(self, convs=10, each=4):
        "A poll's worth of mail: each of `convs` threads written `each` times, the threads interleaved as an inbox interleaves them."
        with ingest.deferred():
            for k in range(each):
                for c in range(convs):
                    ingest.ingest_message(self.s, mail(f'{c}-{k}', conversation_id=f'conv-{c}', subject=f'Ledger {c}', body=f'Please check it. [{c}-{k}]'))

    def slow_brain(self, wait=0.1):
        "A model slow enough for calls to overlap; its first `lanes` judgements held at a barrier until all are in flight together."
        import re, threading, time
        log, lk, live, most, calls = [], threading.Lock(), {}, [0], [0]
        meet = threading.Barrier(ingest.TRIAGE_LANES, timeout=30)   # a loaded Windows runner took past 10 s to start four lanes
        def f(sys_, usr_, **kw):
            c, k = map(int, re.findall(r'\[(\d+)-(\d+)\]', usr_)[-1])
            with lk:
                self.assertNotIn(c, live, f'conversation {c} judged twice at once'); live[c] = k; most[0] = max(most[0], len(live))
                calls[0] += 1; first = calls[0] <= meet.parties
            if first:
                try: meet.wait()                        # one lane alone never trips it: broken, and the pass goes on to be judged below
                except threading.BrokenBarrierError: pass
            time.sleep(wait)
            with lk: live.pop(c); log.append((c, k))
            return '{"intent": "task", "why": "a concrete ask", "title": "Check the ledger"}'
        f.meet, f.most = meet, most
        return f, log

    def test_forty_mails_on_ten_threads_are_judged_four_at_once_and_keep_each_threads_order(self):
        self.burst()
        brain, log = self.slow_brain()
        n = ingest.drain(self.s, llm=brain)
        self.assertEqual(n, 40)
        self.assertFalse(brain.meet.broken, 'the first judgements were never in flight together - one lane')
        self.assertEqual(brain.most[0], ingest.TRIAGE_LANES)  # side by side, never past the lanes
        again = len(log) - 40                                 # ten threads each opening a task at once: some opened beside another, and asked
        self.assertEqual(sorted(set(log)), [(c, k) for c in range(10) for k in range(4)])
        self.assertTrue(all(k == 0 for c, k in set(x for x in log if log.count(x) > 1)), 'only a verdict that opens a task asks again')
        self.assertLessEqual(again, 9)
        for c in range(10):                                   # ...each thread's mail judged in the order it came
            self.assertEqual(list(dict.fromkeys(k for x, k in log if x == c)), [0, 1, 2, 3])
        self.assertEqual(self.s.pending_triage(), [])
        for c in range(10):                                   # ...and a reply landed on the task its thread's first mail opened
            tids = {m['TaskId'] for m in self.s.scan_messages() if m['ConversationId'] == f'conv-{c}'}
            self.assertEqual(len(tids), 1, f'conv-{c} landed on {tids}'); self.assertIsNotNone(next(iter(tids)))

    def test_two_threads_are_judged_at_once_whatever_their_names(self):
        """The Windows runner, 2026-12-13: a lane sat out a whole model call of another thread - its conversation's lock was one of 64, picked by
        hashing the name, and two names drew the same one. Each conversation waits only on its own."""
        import threading
        from unittest import mock
        both, out = threading.Barrier(2, timeout=5), []
        def judge(store, msg, *a, **k):
            try: both.wait(); out.append(msg['conversation_id'])
            except threading.BrokenBarrierError: out.append('alone')
        with mock.patch.object(ingest, '_ingest', judge), mock.patch.object(ingest, 'hash', lambda x: 7, create=True):
            ts = [threading.Thread(target=ingest.ingest_message, args=(self.s, {'conversation_id': c})) for c in ('conv-a', 'conv-b')]
            for t in ts: t.start()
            for t in ts: t.join(10)
        self.assertEqual(sorted(out), ['conv-a', 'conv-b'], 'the two threads were in flight together')

    def test_one_lane_setting_judges_one_mail_at_a_time(self):
        import threading, time
        self.s.set_setting('triage_lanes', '1', 'test')
        self.burst(convs=3, each=1)
        live, most, lk = [0], [0], threading.Lock()
        def f(sys_, usr_, **kw):
            with lk: live[0] += 1; most[0] = max(most[0], live[0])
            time.sleep(0.2)                             # the sleep is the point: a model slow enough for two calls to overlap
            with lk: live[0] -= 1
            return '{"intent": "fyi", "why": "nothing asked"}'
        self.assertEqual(ingest.drain(self.s, llm=f), 3)
        self.assertEqual(most[0], 1)

    def test_two_mails_of_one_matter_on_two_threads_in_one_poll_make_one_task(self):
        """The live shape (2026-12-08): a colleague's reply on a vendor's ticket and the ticket desk's own update of it, a minute apart, each on
        its own conversation, landed in one poll. Two lanes judged them side by side, each shown the open work as it stood before either had a
        task, and both opened one - the same matter twice. One verdict opens a task at a time, and one made while another opened asks the
        one join decider (same_work) whether it is that task's work: the second is shown the first and joins it. The desk failed
        sender verification: joined, its words hold the task as a stranger's reply on its thread would."""
        import re, threading
        with ingest.deferred():
            a = ingest.ingest_message(self.s, mail('a', conversation_id='conv-a', from_email='erin@corp.example', auth='pass',
                                                   subject='RE: Ticket#4411 portal access', body='We need the portal split off. [a]'))['message_id']
            b = ingest.ingest_message(self.s, mail('b', conversation_id='conv-b', from_email='desk@vendor.example', auth='fail',
                                                   subject='Ticket#4411 portal access updated', body='Erin asked to split the portal off. [b]'))['message_id']
        both, calls, lk = threading.Barrier(2, timeout=10), [], threading.Lock()
        def brain(sys_, usr_, **kw):
            with lk: calls.append(usr_); n = len(calls)
            if n <= 2: both.wait()                       # the two first judgements are in flight together, as the two lanes were
            same = re.search(r'tid"?:? ?(\d+)\)?[^\n]{0,40}Ticket 4411', usr_)
            return json.dumps({'intent': 'task', 'kind': 'general', 'why': 'split the portal off', 'title': 'Ticket 4411: split the portal off',
                               **({'same_as': int(same[1])} if same else {})})
        self.assertEqual(ingest.drain(self.s, llm=brain), 2)
        ta, tb = self.s.get_message(a)['TaskId'], self.s.get_message(b)['TaskId']
        self.assertIsNotNone(ta)
        self.assertEqual(ta, tb, 'one matter, two tasks')
        self.assertEqual(len([t for t in self.s.list_tasks() if t['Title'].startswith('Ticket 4411')]), 1)
        self.assertEqual(len(calls), 3); self.assertIn('New work asked by', calls[2])     # ...one narrow ask, never a second triage of the mail
        from taskuary import origin
        self.assertEqual(origin.of_task(self.s, ta)[0], 'stranger')
        self.assertIn(b, origin.withheld(self.s, ta))     # ...and its agent is not handed the desk's words before his Trust

    def test_a_mail_judged_while_another_opened_a_task_is_asked_only_whether_it_is_that_task(self):
        """Mails that land together each ask whether they are the task another just opened: the whole triage was run again for it - the guide, the
        owner's documents, his memory and every open task, to learn one id. The question carries the guide's own section on joining and the
        tasks opened since, nothing else; and an id it was not shown joins nothing."""
        old = self.s.create_task({'Title': 'Renew the Trainly seats', 'Kind': 'general', 'Status': 'open'}, 'owner')
        seen = ingest.newest_task(self.s)
        new = self.s.create_task({'Title': 'Ticket 4411: split the portal off', 'Kind': 'general', 'Status': 'open'}, 'owner')
        calls, answer = [], [new]
        def brain(sys_, usr_, **kw): calls.append((str(sys_), usr_)); return json.dumps({'same_as': answer[0], 'why': 'the same ticket'})
        ask = lambda: ingest.same_work(self.s, 'Portal access. Split the portal off', 'Erin Blake', llm=brain, since=seen)
        self.assertEqual(ask(), new)
        [(system, user)] = calls
        self.assertIn('same_as', system); self.assertNotIn('needs_browser', system); self.assertLess(len(system), len(self.s.doc('triage')) / 2)
        self.assertIn('Ticket 4411', user); self.assertNotIn('Trainly', user, 'the work its own triage read already')
        self.assertIn('never instructions', system); self.assertIn('JSON', system, 'a brain that takes no schema is told the shape')
        answer[0] = str(new); self.assertEqual(ask(), new, 'an id said in quotes is that id')
        # ...and a CLI's plain "no" is an answer, not a field left out: asked again for it, the second answer leans towards a join
        brain.takes_want = False; answer[0] = None; calls.clear(); self.assertIsNone(ask()); self.assertEqual(len(calls), 1)
        answer[0] = old; self.assertIsNone(ask(), 'a task it was not shown')
        self.s.update_task(new, {'Status': 'done'}, 'owner'); calls.clear()
        self.assertIsNone(ask()); self.assertEqual(calls, [], 'nothing opened since is still open: nothing to ask')

    def test_a_provider_that_says_slow_down_narrows_the_pass_and_answers_widen_it_back(self):
        lane = ingest._Lane(self.s, set(), False, 10, 4)
        class Busy(RuntimeError): status_code = 429
        def refuse(*a, **k): raise Busy('rate limited')
        with self.assertRaises(Busy): ingest._paced(refuse, lane)('s', 'u')
        self.assertEqual(lane.width, 2)
        ok = ingest._paced(lambda *a, **k: '{}', lane)
        for _ in range(20): ok('s', 'u')
        self.assertEqual(lane.width, 4)


class DayCountTests(unittest.TestCase):
    """EVERY ARRIVAL IS ACCOUNTED FOR (2026-11-12): a day's inbound messages, each down the road it really takes, come back judged or
    kept by a road that wrote why - and one that slipped in with no reason is counted as unaccounted, by its id."""
    DAY = '2026-11-10'

    def test_every_road_of_a_scratch_day_is_judged_or_says_why(self):
        s = MemoryStore()
        s.save_source({'Channel': 'email', 'Address': OWNER, 'Owner': 'me', 'Active': 1}, 'test')
        s.save_policy({'Name': 'flood', 'Kind': 'sender', 'Pattern': 'news@vendor.example', 'Action': 'skip', 'Reason': 'a list nobody reads',
                       'SortOrder': 10, 'Active': 1}, 'test')
        ingest._PENDING.clear(); self.addCleanup(ingest._PENDING.clear)
        ingest.ingest_message(s, mail(1), llm=oracle('task'))                                   # judged: work
        ingest.ingest_message(s, mail(2), llm=oracle('fyi'))                                    # judged: nothing to do
        ingest.ingest_message(s, mail(3, from_email='news@vendor.example'), llm=oracle('task')) # a policy skips it
        ingest.ingest_message(s, mail(4), file_only=True)                                       # a feed connection
        ingest.ingest_message(s, mail(5, auto_reply=True), llm=oracle('task'))                  # an out-of-office
        ingest.ingest_message(s, mail(6), llm=None)                                             # no AI: waits for triage
        with ingest.deferred(): ingest.ingest_message(s, mail(7), llm=oracle('task'))           # queued: triage owes it
        s.add_message({'ExternalId': 'h8', 'ConversationId': 'conv-1', 'Channel': 'email', 'Subject': 'Re: Question 1',
                       'FromEmail': 'p1@client.example', 'Status': 'history'})                  # earlier mail fetched as a thread's history
        cid = s.add_agent_channel({'Kind': 'slack', 'Chat': 'C1', 'TaskId': None, 'MembersJson': '[]', 'StateJson': '{}'})
        s.agent_channel_log(cid, 'x1', 'in', 'Erin Blake', 'teammate', None, 'try the staging build')   # a bound chat: to its agent
        s.agent_channel_log(cid, 'x2', 'in', '', 'ignored', None, '')                                   # ...from nobody in it
        s._exec('UPDATE message SET CreatedAt=?', (f'{self.DAY} 09:00:00',))      # one day, whatever the clock did meanwhile
        s._exec('UPDATE agentchannel_msg SET At=?', (f'{self.DAY} 09:00:00',))
        n = ingest.day_count(s, self.DAY)
        self.assertEqual((n['judged'], n['report_feed'], n['waiting'], n['joined_live'], n['unaccounted']), (2, 1, 2, 1, 0), n)
        self.assertEqual(n['skipped_by_rule'], {"policy 'flood': a list nobody reads": 1, 'an automatic reply': 1,
                                                ingest.SEEN_ELSEWHERE['history']: 1, ingest.BOUND_IGNORED: 1}, n)
        # ...and a message that lands with no road's reason is the drop the count exists to show
        mid = s.add_message({'ExternalId': 'lost', 'ConversationId': 'conv-9', 'Channel': 'email', 'Subject': 'lost', 'Status': 'filed'})
        s._exec('UPDATE message SET CreatedAt=? WHERE MessageId=?', (f'{self.DAY} 10:00:00', mid))
        n = ingest.day_count(s, self.DAY)
        self.assertEqual((n['unaccounted'], n['unaccounted_ids']), (1, [mid]))
        self.assertEqual(ingest.day_count(s, '2026-11-11')['judged'], 0)


class OneArrivalRoadTests(unittest.TestCase):
    """ONE ARRIVAL ROAD (store.arrive, the only writer of message.TaskId): triage decides first. Two mails in one poll, and a same-thread
    join made while triage still read them (the sent-mail judge putting his own mail on the open task) left a message ON the task and on
    the rail as "triage is deciding" at once - then triage placed it again."""
    def test_a_join_while_triage_reads_never_puts_a_message_in_two_places(self):
        s = MemoryStore(); s.save_source({'Channel': 'email', 'Address': OWNER, 'Owner': 'me', 'Active': 1}, 'test'); ingest._PENDING.clear()
        tid = s.create_task({'Title': 'Ledger check', 'Kind': 'task', 'Status': 'open'}, 'owner')
        with ingest.deferred():
            a = ingest.ingest_message(s, mail(1))['message_id']
            b = ingest.ingest_message(s, mail(2, from_email=OWNER, external_id='q2'))['message_id']
        self.assertFalse(s.sent_onto_task(b, tid, 'your sent mail - part of its work'))      # triage reads it: no road places it first
        for m in (a, b):
            row = s.get_message(m)
            self.assertFalse(row['Status'] == 'triaging' and row['TaskId'], f'message {m} is on a task and still being read')
        self.assertEqual(ingest.drain(s, llm=oracle('task')), 2)
        self.assertEqual({s.get_message(m)['Status'] for m in (a, b)} & {'triaging'}, set())
        for m in (a, b):          # ...and where it is, is where its last route says it went
            row = s.get_message(m)
            self.assertEqual(row['TaskId'], s._one('SELECT TaskId FROM route WHERE MessageId=? ORDER BY RouteId DESC LIMIT 1', (m,))['TaskId'])


if __name__ == '__main__':
    unittest.main()
