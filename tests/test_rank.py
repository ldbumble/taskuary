"""Bulk processing (rank.py): a connector in rank mode puts its coding tasks into one value-ordered
queue; the floor value comes from what the funnel already knows; the drain takes the most valuable
waiting task; the owner can pin or push back. All faked - no pty, no model unless stubbed."""
import json, unittest
from unittest import mock

from taskuary import blackboard, ingest, rank, terminal
from taskuary.store import MemoryStore


class FakeLive:
    """A started session as the drain sees one: alive, on a task, in a checkout."""
    def __init__(self, tid): self.task_id, self.alive, self.cwd, self.agent, self.label, self.started = tid, True, 'x', 'coding', 'coding', ''
    def files(self): return []
    def info(self, tail=0): return {'sid': f's{self.task_id}', 'taskId': self.task_id, 'alive': True, 'idle': 0, 'files': []}


def fake_start(started):
    def go(store, tid, agent='coding', *a, **k):
        started.append(tid); terminal.SESSIONS[f's{tid}'] = FakeLive(tid); return {'sid': f's{tid}'}
    return go


def rank_mode(s, ctype='outlook'):
    c = s.get_connector_by_type(ctype)
    s.save_connector({'ConnectorId': c['ConnectorId'], 'Active': 1, 'ConfigJson': json.dumps({'bulk': 'rank'})}, 't')


def task_with_mail(s, title, to=None, cc=None, urgent=False, conv=None, others=()):
    tid = s.create_task({'Title': title, 'Kind': 'coding', 'Status': 'open', 'Priority': 'urgent' if urgent else 'normal', 'Source': 'email'}, 't')
    for i, who in enumerate(others):
        s.add_message({'ExternalId': f'{title}-prior{i}', 'ConversationId': conv, 'Channel': 'email', 'Subject': title,
                       'FromEmail': who, 'FromName': who.split('@')[0], 'SentAt': f'2026-08-27 0{i}:00:00', 'Status': 'filed'})
    s.add_message({'TaskId': tid, 'ExternalId': f'{title}-m', 'ConversationId': conv, 'Channel': 'email', 'Subject': title,
                   'FromEmail': 'asker@x.com', 'FromName': 'Asker', 'SentAt': '2026-08-27 09:00:00', 'Status': 'routed',
                   'RecipientsJson': json.dumps({'to': to or [], 'cc': cc or []}) if (to or cc) else None})
    return tid


class FloorTests(unittest.TestCase):
    def setUp(self):
        self.s = MemoryStore()
        self.s.save_source({'Channel': 'email', 'Address': 'me@corp.example', 'Owner': 'me', 'Active': 1}, 't')
        self.me = {'me@corp.example'}

    def _floor(self, tid): return rank.floor(self.s, self.s.get_task(tid), self.s.list_messages(tid)[0], self.me)

    def test_addressed_to_you_beats_cc_beats_a_crowd_with_a_colleague_replying(self):
        to = self._floor(task_with_mail(self.s, 'to me', to=['me@corp.example']))
        cc = self._floor(task_with_mail(self.s, 'cc me', to=['x@corp.example'], cc=['me@corp.example']))
        crowd = self._floor(task_with_mail(self.s, 'crowd', to=[f'p{i}@corp.example' for i in range(10)], cc=['me@corp.example'],
                                           conv='c1', others=('a@corp.example', 'b@corp.example')))
        self.assertGreater(to[0], cc[0]); self.assertGreater(cc[0], crowd[0])
        self.assertIn('to you', to[1]); self.assertIn('cc', cc[1])
        self.assertIn('colleague replied', crowd[1]); self.assertIn('11 people', crowd[1])

    def test_urgent_outranks_everything_ordinary(self):
        u = self._floor(task_with_mail(self.s, 'urgent one', cc=['me@corp.example'], urgent=True))
        plain = self._floor(task_with_mail(self.s, 'plain one', to=['me@corp.example']))
        self.assertGreater(u[0], plain[0]); self.assertIn('urgent', u[1])

    def test_github_author_association_counts(self):
        tid = self.s.create_task({'Title': 'pr', 'Kind': 'coding', 'Status': 'open', 'Source': 'github'}, 't')
        row = lambda a: {'Channel': 'github', 'BodyText': f'[pull request by kai - association: {a}]\nfixes'}
        team, stranger = rank.floor(self.s, self.s.get_task(tid), row('MEMBER')), rank.floor(self.s, self.s.get_task(tid), row('NONE'))
        self.assertGreater(team[0], stranger[0]); self.assertIn('team member', team[1]); self.assertIn('stranger', stranger[1])

    def test_waiting_ages_a_little_and_caps(self):
        self.assertAlmostEqual(rank.aged(0.5, '2026-08-01 09:00:00'), 0.6, places=3)     # weeks ago: capped at +0.1
        self.assertAlmostEqual(rank.aged(0.5, '2999-01-01 00:00:00'), 0.5, places=3)     # the future does not count
        self.assertEqual(rank.aged(0.5, 'garbage'), 0.5)


class QueueTests(unittest.TestCase):
    def test_the_queue_is_in_value_order_and_unranked_rows_sit_at_base(self):
        s = MemoryStore()
        a, b, c = (s.create_task({'Title': t, 'Kind': 'coding', 'Status': 'open'}, 't') for t in 'abc')
        s.enqueue_dispatch(a, None, 'coding', 'ranked', value=0.3, why='cc')
        s.enqueue_dispatch(b, None, 'coding', 'full house')                      # clear mode, no value
        s.enqueue_dispatch(c, None, 'coding', 'ranked', value=0.9, why='to you · urgent')
        self.assertEqual([q['TaskId'] for q in s.queued_dispatches()], [c, b, a])
        s.set_dispatch_value(a, rank.PIN, 'pinned by you')
        self.assertEqual(s.queued_dispatches()[0]['TaskId'], a)
        self.assertEqual(s.queued_dispatches()[0]['Floor'], 0.3)                  # the floor survives a pin

    def test_rank_mode_enqueues_and_the_drain_starts_the_most_valuable(self):
        s = MemoryStore(); rank_mode(s)
        s.save_source({'Channel': 'email', 'Address': 'me@corp.example', 'Owner': 'me', 'Active': 1}, 't')
        s.set_setting('auto_sessions', '1', 't')
        low = task_with_mail(s, 'low', cc=['me@corp.example'], to=['x@corp.example'])
        high = task_with_mail(s, 'high', to=['me@corp.example'], urgent=True)
        started = []
        with mock.patch.dict(terminal.SESSIONS, {}, clear=True), mock.patch.object(terminal, 'start_on_task', side_effect=fake_start(started)), \
             mock.patch.object(rank, 'rerank', return_value=0), mock.patch.object(blackboard, 'peers', return_value=[]):
            ingest._auto_code(s, low)                       # first in, slot free - it starts
            self.assertEqual(started, [low])
            ingest._auto_code(s, high)                      # slot taken by 'low': it waits, ranked
            self.assertEqual(started, [low])
            self.assertEqual([q['TaskId'] for q in s.queued_dispatches()], [high])
            self.assertIn('Ranked:', s.list_comments(high)[-1]['Body'])
            s.set_setting('auto_sessions', '2', 't'); blackboard.drain(s)
            self.assertEqual(started, [low, high])
            self.assertFalse(any('slot freed up' in c['Body'] for c in s.list_comments(low)))

    def test_the_drain_takes_the_highest_value_first_when_several_wait(self):
        s = MemoryStore(); s.set_setting('auto_sessions', '1', 't')
        a, b = (s.create_task({'Title': t, 'Kind': 'coding', 'Status': 'open'}, 't') for t in 'ab')
        s.enqueue_dispatch(a, None, 'coding', 'ranked', value=0.2, why='cc'); s.enqueue_dispatch(b, None, 'coding', 'ranked', value=0.8, why='to you')
        started = []
        with mock.patch.dict(terminal.SESSIONS, {}, clear=True), mock.patch.object(blackboard, 'peers', return_value=[]), \
             mock.patch.object(terminal, 'start_on_task', side_effect=fake_start(started)):
            blackboard.drain(s)
        self.assertEqual(started, [b])

    def test_the_models_order_is_the_rank_and_the_floor_only_breaks_a_fall(self):
        """It used to be half the floor and half the model, which let a handful of deterministic
        signals outvote the judgement. What deserves attention IS a judgement (the owner,
        2026-09-18: "rank has to be ai") - so the model's position is the value, and the floor is
        kept only as what answers when there is no brain to ask."""
        s = MemoryStore()
        a, b = (s.create_task({'Title': t, 'Kind': 'coding', 'Status': 'open'}, 't') for t in ('alpha', 'beta'))
        s.enqueue_dispatch(a, None, 'coding', 'ranked', value=0.9, why='to you'); s.enqueue_dispatch(b, None, 'coding', 'ranked', value=0.3, why='cc')
        llm = lambda sys_, usr_, **k: json.dumps({'order': [{'ref': f'TQ-{b:04d}', 'why': 'CFO is asking'}, {'ref': f'TQ-{a:04d}', 'why': 'routine'}]})
        with mock.patch('taskuary.llm.build_llm', return_value=llm):
            self.assertEqual(rank.rerank(s, force=True), 2)
        qa, qb = (next(q for q in s.queued_dispatches() if q['TaskId'] == t) for t in (a, b))
        # beta was put first by the model and outranks alpha, whose floor was three times higher
        self.assertAlmostEqual(qb['Value'], 1.0); self.assertAlmostEqual(qa['Value'], 0.0)
        self.assertEqual((qa['Floor'], qb['Floor']), (0.9, 0.3))     # kept: it is what answers with no AI
        self.assertIn('CFO is asking', qb['Why']); self.assertTrue(qb['Why'].startswith('cc'))

    def test_with_no_brain_the_floor_still_orders_the_dispatch_queue(self):
        s = MemoryStore()
        a, b = (s.create_task({'Title': t, 'Kind': 'coding', 'Status': 'open'}, 't') for t in ('alpha', 'beta'))
        s.enqueue_dispatch(a, None, 'coding', 'ranked', value=0.9, why='to you'); s.enqueue_dispatch(b, None, 'coding', 'ranked', value=0.3, why='cc')
        with mock.patch('taskuary.llm.build_llm', return_value=None):
            self.assertEqual(rank.rerank(s, force=True), 0)
        qa, qb = (next(q for q in s.queued_dispatches() if q['TaskId'] == t) for t in (a, b))
        self.assertAlmostEqual(qa['Value'], 0.9); self.assertAlmostEqual(qb['Value'], 0.3)


class ApiTests(unittest.TestCase):
    def test_funnel_pin_and_later(self):
        from fastapi.testclient import TestClient
        from taskuary import server
        s = MemoryStore(); rank_mode(s)
        a, b = (s.create_task({'Title': t, 'Kind': 'coding', 'Status': 'open'}, 't') for t in 'ab')
        s.enqueue_dispatch(a, None, 'coding', 'ranked', value=0.7, why='to you'); s.enqueue_dispatch(b, None, 'coding', 'ranked', value=0.4, why='cc')
        with mock.patch.object(server, 'store', s), mock.patch.dict(terminal.SESSIONS, {}, clear=True), \
             mock.patch.object(blackboard, 'drain_later'):
            c = TestClient(server.app)
            f = c.get('/api/funnel').json()
            self.assertEqual((f['mode'], f['width'], [q['tid'] for q in f['queued']]), ('rank', 4, [a, b]))
            self.assertEqual(f['queued'][0]['why'], 'to you')
            c.post(f'/api/funnel/{b}/pin')
            self.assertEqual([q['tid'] for q in c.get('/api/funnel').json()['queued']], [b, a])
            c.post(f'/api/funnel/{b}/later')
            self.assertEqual([q['tid'] for q in c.get('/api/funnel').json()['queued']], [a, b])
            self.assertEqual(c.post('/api/funnel/9999/pin').status_code, 404)
            self.assertEqual(next(t for t in c.get('/api/tasks').json()['data'] if t['TaskId'] == a)['Queued']['why'], 'to you')


if __name__ == '__main__': unittest.main()


def pending(s, subject, who='Asker', channel='email', body='', when='2026-08-27 09:00:00'):
    """An arrival as it sits BEFORE triage: Status='triaging', no task, no title but its own subject."""
    return s.add_message({'ExternalId': f'p-{subject}', 'ConversationId': f'c-{subject}', 'Channel': channel,
                          'Subject': subject, 'FromName': who, 'FromEmail': f'{who.lower()}@x.com',
                          'SentAt': when, 'BodyText': body, 'Status': 'triaging'})


def judging(store, judged):
    """A stand-in for triage that also CONSUMES the arrival - a real judgement takes the row out of
    the pending pool, and a mock that does not makes the queue look infinite."""
    def go(s, m, **k):
        judged.append(m['_mid'])
        s.place_message(m['_mid'], None, 'filed')
    return go


class RankBeforeTriageTests(unittest.TestCase):
    """300 pull requests must not cost 300 triage calls. In bulk mode the pool is RANKED first - by
    its own small call, not by triage's - and only the head is judged; the rest wait, already in
    order, and are judged as slots open (the owner, 2026-09-18: "the triage would process them up
    next when you read or close one of the first 4 ranked").

    Everything here is gated on the connector's bulk setting: clear mode must take none of it."""

    def setUp(self):
        self.s = MemoryStore()
        self.s.save_source({'Channel': 'email', 'Address': 'me@corp.example', 'Owner': 'me', 'Active': 1}, 't')

    def test_a_message_carries_the_rank_it_was_given(self):
        mid = pending(self.s, 'one')
        self.s.set_message_rank(mid, 0.82, 'team member \u00b7 pull request', 'rank')
        row = self.s.get_message(mid)
        self.assertEqual((row['RankValue'], row['RankWhy']), (0.82, 'team member \u00b7 pull request'))

    def test_the_untriaged_pool_can_come_back_in_rank_order(self):
        """Arrival order is what pending_triage has always used; a ranked pool answers by value, and
        anything never ranked sorts after what was, not above it."""
        a, b, c = pending(self.s, 'a'), pending(self.s, 'b'), pending(self.s, 'c')
        self.s.set_message_rank(a, 0.2, 'cc', 'rank')
        self.s.set_message_rank(b, 0.9, 'to you \u00b7 urgent', 'rank')
        self.assertEqual([r['MessageId'] for r in self.s.pending_triage(ranked=True)], [b, a, c])
        self.assertEqual([r['MessageId'] for r in self.s.pending_triage()], [a, b, c])

    def test_the_ranking_call_reads_the_raw_arrival_and_is_one_call_for_the_lot(self):
        """It runs BEFORE triage, so there is no task, no Title and no Summary to read - only what
        the arrival itself carries. And it is listwise: forty subjects in one call, never forty calls."""
        rank_mode(self.s)
        mids = [pending(self.s, f'subject {i}', who=f'Person{i}') for i in range(5)]
        seen = []
        def llm(system, user, **k):
            seen.append((system, user))
            order = [{'ref': f'm{m}', 'why': 'looks urgent'} for m in reversed(mids)]
            return json.dumps({'order': order})
        with mock.patch.object(rank, 'build_rank_llm', return_value=llm):
            n = rank.rank_pending(self.s, force=True)
        self.assertEqual(len(seen), 1, 'one listwise call, not one per item')
        self.assertEqual(n, 5)
        self.assertIn('subject 0', seen[0][1])
        self.assertNotIn('Summary', seen[0][1])
        ranked = [r['MessageId'] for r in self.s.pending_triage(ranked=True)]
        self.assertEqual(ranked, list(reversed(mids)), "the model's order is the order")

    def test_with_no_brain_the_floor_orders_it_rather_than_nothing(self):
        """A cold start, or an install with no AI configured, still gets a sane queue - the floor is
        the FALLBACK now, not half of every answer."""
        rank_mode(self.s)
        mids = [pending(self.s, f's{i}') for i in range(3)]
        with mock.patch.object(rank, 'build_rank_llm', return_value=None):
            rank.rank_pending(self.s, force=True)
        for m in mids: self.assertIsNotNone(self.s.get_message(m)['RankValue'])

    def test_clear_mode_judges_everything_exactly_as_before(self):
        judged = []
        for i in range(6): pending(self.s, f'c{i}')
        with mock.patch.object(ingest, 'ingest_message', side_effect=judging(self.s, judged)):
            ingest.drain(self.s)
        self.assertEqual(len(judged), 6, 'clear mode drains the lot, untouched')

    def test_bulk_mode_judges_only_the_head_and_leaves_the_rest_waiting(self):
        rank_mode(self.s)
        mids = [pending(self.s, f'b{i}') for i in range(10)]
        for i, m in enumerate(mids): self.s.set_message_rank(m, i / 10, 'floor', 'rank')
        judged = []
        with mock.patch.object(ingest, 'ingest_message', side_effect=judging(self.s, judged)):
            ingest.drain(self.s)
        self.assertEqual(len(judged), rank.head_size(self.s))
        self.assertEqual(judged, list(reversed(mids))[:rank.head_size(self.s)], 'the most valuable first')
        self.assertEqual(len(self.s.pending_triage()), 10 - rank.head_size(self.s), 'the rest wait, ranked')

    def test_side_by_side_lanes_still_start_the_head_in_value_order(self):
        """Parallel triage (one lane per conversation) started a ranked head 8, 7, 10, 9 - whichever thread woke first."""
        for lanes in ('1', '8'):
            self.setUp(); rank_mode(self.s); self.s.set_setting('triage_lanes', lanes, 't')
            mids = [pending(self.s, f'l{i}') for i in range(10)]
            for i, m in enumerate(mids): self.s.set_message_rank(m, i / 10, 'floor', 'rank')
            started, judged = [], []
            with mock.patch.object(ingest, 'ingest_message', side_effect=judging(self.s, judged)):
                ingest.drain(self.s, on_start=lambda r: started.append(r['MessageId']))
            self.assertEqual(started, list(reversed(mids))[:rank.head_size(self.s)], f'{lanes} lanes: the most valuable first')
            self.assertEqual(judged, started)

    def test_judged_arrivals_hold_the_head_until_the_owner_deals_with_one(self):
        """The owner, 2026-09-28: eight pull requests were brought in ranked, and all eight were triaged - four,
        then the rest as each sync re-queued the channel - where four were meant to wait. A judged arrival whose
        task still waits on the owner holds its place; reading one (Next, Done) lets exactly one more in."""
        rank_mode(self.s)
        mids = [pending(self.s, f'h{i}') for i in range(8)]
        for i, m in enumerate(mids): self.s.set_message_rank(m, i / 10, 'floor', 'rank')
        judged = []
        def into_a_task(s, m, **k):        # a real judgement opens a task the owner has not seen yet
            judged.append(m['_mid'])
            tid = s.create_task({'Title': f"task {m['_mid']}", 'Kind': 'coding', 'Status': 'open'}, 'triage')
            s.place_message(m['_mid'], tid, 'routed')
        with mock.patch.object(ingest, 'ingest_message', side_effect=into_a_task):
            ingest.drain(self.s)
            ingest.drain(self.s)                                  # the next sync: nothing is free
            self.assertEqual(len(judged), rank.head_size(self.s), 'the head, and not a row more')
            self.assertEqual(len(self.s.pending_triage()), 8 - rank.head_size(self.s))
            first = self.s.get_message(judged[0])['TaskId']
            self.s.cx.execute("INSERT INTO processing_read_receipt (EntityKind,LocalId,Fingerprint,Version,ReadAt,Origin) "
                              "VALUES ('task',?,'x','1',datetime('now','localtime'),'explicit_done')", (str(first),)); self.s.cx.commit()
            ingest.drain(self.s)
        self.assertEqual(len(judged), rank.head_size(self.s) + 1, 'one read opens one place')

    def test_a_read_from_before_the_task_does_not_free_its_place(self):
        """A pull request brought back in carried a receipt from when it was Next'd on its OLD task; that freed a place
        it never held and a fifth was judged (the owner, 2026-09-28). Only a read since the task counts."""
        rank_mode(self.s)
        m = pending(self.s, 'old-read')
        self.s.set_message_rank(m, 0.9, 'floor', 'rank')
        self.s.cx.execute("INSERT INTO processing_read_receipt (EntityKind,LocalId,Fingerprint,Version,ReadAt,Origin) "
                          "VALUES ('message',?,'old','1','2000-01-01 00:00:00','surfaced')", (str(m),)); self.s.cx.commit()
        tid = self.s.create_task({'Title': 'judged', 'Kind': 'coding', 'Status': 'open'}, 'triage')
        self.s.place_message(m, tid, 'routed')
        self.assertEqual(self.s.ranked_held('email'), 1, 'still waiting on the owner')

    def test_a_slot_with_no_brain_to_judge_in_stays_open(self):
        """top_up drained with no model and every arrival it let in read "triage failed" (the owner, 2026-09-28)."""
        rank_mode(self.s)
        m = pending(self.s, 'nobrain'); self.s.set_message_rank(m, 0.5, 'floor', 'rank')
        with mock.patch('taskuary.llm.build_llm', return_value=None):
            self.assertEqual(rank.top_up(self.s, 1), 0)
        self.assertEqual(self.s.get_message(m)['Status'], 'triaging', 'still waiting its turn, not failed')

    def test_a_slot_opening_judges_exactly_one_more(self):
        rank_mode(self.s)
        mids = [pending(self.s, f'd{i}') for i in range(10)]
        for i, m in enumerate(mids): self.s.set_message_rank(m, i / 10, 'floor', 'rank')
        judged = []
        with mock.patch('taskuary.llm.build_llm', return_value=lambda *a, **k: '{}'), \
             mock.patch.object(ingest, 'ingest_message', side_effect=judging(self.s, judged)):
            ingest.drain(self.s)
            before = len(judged)
            rank.top_up(self.s, 1)
        self.assertEqual(len(judged), before + 1)
        self.assertEqual(judged[-1], list(reversed(mids))[before])

    def test_settling_a_head_item_judges_the_next_one_and_later_counts(self):
        """`later` holds the ITEM, not the queue behind it - so it opens the slot like any other
        disposal (the owner, 2026-09-18: "later should open the slot")."""
        from taskuary import funnel
        rank_mode(self.s)
        mids = [pending(self.s, f'e{i}') for i in range(10)]
        for i, m in enumerate(mids): self.s.set_message_rank(m, i / 10, 'floor', 'rank')
        judged = []
        with mock.patch('taskuary.llm.build_llm', return_value=lambda *a, **k: '{}'), \
             mock.patch.object(ingest, 'ingest_message', side_effect=judging(self.s, judged)):
            ingest.drain(self.s)
            head = len(judged)
            for verb in ('done', 'later', 'skip'):
                rank._last['at'] = 0
                funnel.settle(self.s, f'task:{9000 + len(judged)}', verb, 'owner')
        self.assertEqual(len(judged), head + 3, 'done, later and skip each open one slot')

    def test_merely_showing_an_item_does_not_open_a_slot(self):
        """`surfaced` without read means it was put up, not dealt with - the head is still full."""
        from taskuary import funnel
        rank_mode(self.s)
        mids = [pending(self.s, f'f{i}') for i in range(10)]
        for i, m in enumerate(mids): self.s.set_message_rank(m, i / 10, 'floor', 'rank')
        judged = []
        with mock.patch.object(ingest, 'ingest_message', side_effect=judging(self.s, judged)):
            ingest.drain(self.s)
            head = len(judged)
            rank._last['at'] = 0
            funnel.settle(self.s, 'task:9999', 'surfaced', 'owner')
        self.assertEqual(len(judged), head)

    def test_how_many_still_wait_is_answerable_without_judging_any_of_them(self):
        """The rail's "296 up next" - a count and a list of subjects, costing no model call."""
        rank_mode(self.s)
        for i in range(12): pending(self.s, f'u{i}')
        waiting = rank.waiting(self.s)
        self.assertEqual(waiting['count'], 12)
        self.assertEqual(len(waiting['items']), 12)
        self.assertIn('u0', [i['subject'] for i in waiting['items']])


class TheMoreMarkerTests(unittest.TestCase):
    """The rail's "250 more" - the same pill fyi already wears, hung off the LAST ranked row rather
    than off a band, because that row is where reading stopped (the owner, 2026-09-18: "the more
    button should be on the last github item that is triaged").

    And the promise that matters most: an owner who processes one at a time never sees any of it."""

    def setUp(self):
        self.s = MemoryStore()
        self.s.save_source({'Channel': 'email', 'Address': 'me@corp.example', 'Owner': 'me', 'Active': 1}, 't')

    def _arrival(self, subject, channel='github', status='triaging'):
        return self.s.add_message({'ExternalId': f'a-{subject}', 'ConversationId': f'c-{subject}', 'Channel': channel,
                                   'Subject': subject, 'FromName': 'dev', 'FromEmail': 'dev@x.com',
                                   'SentAt': '2026-09-18 07:00:00', 'Status': status})

    def test_nothing_is_marked_when_no_connector_ranks(self):
        """A normal install must be untouched by every part of this - no marker, no count, no pill."""
        for i in range(6): self._arrival(f'pr {i}')
        self.assertEqual(rank.waiting(self.s)['count'], 0)
        self.assertEqual(rank.more_markers(self.s, [{'key': 'k1', 'channel': 'github'}]), [])

    def test_the_count_hangs_off_the_last_ranked_row(self):
        c = self.s.get_connector_by_type('github')
        self.s.save_connector({'ConnectorId': c['ConnectorId'], 'Active': 1, 'ConfigJson': json.dumps({'bulk': 'rank'})}, 't')
        for i in range(9): self._arrival(f'pr {i}')
        rows = [{'key': 'k1', 'channel': 'github'}, {'key': 'k2', 'channel': 'email'}, {'key': 'k3', 'channel': 'github'}]
        got = rank.more_markers(self.s, rows)
        self.assertEqual(len(got), 1)
        self.assertEqual(got[0]['key'], 'k3', 'the LAST ranked row, not the last row and not the first')
        self.assertEqual(got[0]['count'], 9)

    def test_a_ranked_arrival_waiting_its_turn_is_not_a_row_on_the_rail(self):
        """They are ranked, not triaged - so the rail does not draw them as "triaging..." (the owner, 2026-09-28: "they
        should be ranked and not triaged not just in ui but actually"); the pill counts them."""
        from taskuary import funnel
        c = self.s.get_connector_by_type('github')
        self.s.save_connector({'ConnectorId': c['ConnectorId'], 'Active': 1, 'ConfigJson': json.dumps({'bulk': 'rank'})}, 't')
        waiting = self._arrival('pr waiting')
        email = self._arrival('a mail', channel='email')
        items = funnel.from_feed(self.s, [{'MessageId': waiting, 'MsgStatus': 'triaging', 'Channel': 'github', 'Subject': 'pr waiting'},
                                          {'MessageId': email, 'MsgStatus': 'triaging', 'Channel': 'email', 'Subject': 'a mail'}])
        self.assertEqual([(i['mid'], bool(i.get('ranked_wait'))) for i in items], [(waiting, True), (email, False)])
        self.assertEqual(rank.waiting(self.s)['count'], 1)

    def test_the_pill_hangs_off_the_last_one_that_made_it(self):
        """The owner, 2026-09-28: the pill goes "on the fourth and final one that made it" - the lowest-ranked of the
        judged head, wherever its row sits - not off whichever row of the input came last on the rail."""
        c = self.s.get_connector_by_type('github')
        self.s.save_connector({'ConnectorId': c['ConnectorId'], 'Active': 1, 'ConfigJson': json.dumps({'bulk': 'rank'})}, 't')
        judged = {}
        for v in (0.9, 0.7, 0.5, 0.3):                       # the head of four, judged into open tasks
            m = self._arrival(f'head {v}', status='triaging'); self.s.set_message_rank(m, v, 'floor', 'rank')
            tid = self.s.create_task({'Title': f'task {v}', 'Kind': 'coding', 'Status': 'open'}, 'triage')
            self.s.place_message(m, tid, 'routed'); judged[v] = tid
        for i in range(3): self.s.set_message_rank(self._arrival(f'waits {i}'), 0.1, 'floor', 'rank')
        rows = [{'key': f'k{v}', 'channel': 'github', 'tid': judged[v]} for v in (0.3, 0.9, 0.5, 0.7)]   # rail order is not rank order
        got = rank.more_markers(self.s, rows)
        self.assertEqual([(m['key'], m['count']) for m in got], [('k0.3', 3)])

    def test_the_batch_is_numbered_in_the_order_it_was_let_in(self):
        """The owner, 2026-09-28: "we should write numbers on it like circle 1 rank". Each ranking call scales its own
        pool from 1.0, so a later arrival's value says nothing next to the head's - the batch's order is admission."""
        c = self.s.get_connector_by_type('outlook')
        self.s.save_connector({'ConnectorId': c['ConnectorId'], 'Active': 1, 'ConfigJson': json.dumps({'bulk': 'rank'})}, 't')
        tids = []
        for v in (0.9, 0.6, 1.0):                       # the third came in later, from a re-rank that rescaled it to 1.0
            m = self._arrival(f'in {v}', 'email'); self.s.set_message_rank(m, v, 'floor', 'rank')
            tids.append(self.s.create_task({'Title': f'task {v}', 'Kind': 'coding', 'Status': 'open'}, 'triage'))
            self.s.place_message(m, tids[-1], 'routed')
        rows = [{'key': f'k{t}', 'channel': 'email', 'tid': t} for t in reversed(tids)]
        self.assertEqual(rank.rank_numbers(self.s, rows), {f'k{tids[0]}': 1, f'k{tids[1]}': 2, f'k{tids[2]}': 3})
        self.assertEqual(rank.rank_numbers(MemoryStore(), rows), {}, 'nothing ranks, nothing is numbered')

    def test_a_batched_input_wears_no_numbers(self):
        """A repository's head comes in as ONE task (batch.py); its order is the batch's own, on the task page."""
        c = self.s.get_connector_by_type('github')
        self.s.save_connector({'ConnectorId': c['ConnectorId'], 'Active': 1, 'ConfigJson': json.dumps({'bulk': 'rank'})}, 't')
        m = self._arrival('a pr'); self.s.set_message_rank(m, 0.9, 'floor', 'rank')
        tid = self.s.create_task({'Title': 'pr', 'Kind': 'coding', 'Status': 'open'}, 'triage'); self.s.place_message(m, tid, 'routed')
        self.assertEqual(rank.rank_numbers(self.s, [{'key': 'k', 'channel': 'github', 'tid': tid}]), {})

    def test_a_task_notified_about_twice_holds_one_place_and_wears_one_number(self):
        """The owner, 2026-09-29: "i also only see number 2 why?" - one pull request's two notifications were ranked onto
        one task, held two places in the head, and the second number overwrote the first on its row."""
        c = self.s.get_connector_by_type('outlook')
        self.s.save_connector({'ConnectorId': c['ConnectorId'], 'Active': 1, 'ConfigJson': json.dumps({'bulk': 'rank'})}, 't')
        tid = self.s.create_task({'Title': 'Review the docs PR', 'Kind': 'coding', 'Status': 'waiting'}, 'triage')
        for v in (0.55, 0.33):
            m = self._arrival(f'notified {v}', 'email'); self.s.set_message_rank(m, v, 'floor', 'rank'); self.s.place_message(m, tid, 'routed')
        self.assertEqual(len(self.s.ranked_head('email')), 1)
        self.assertEqual(rank.rank_numbers(self.s, [{'key': 'k', 'channel': 'email', 'tid': tid}]), {'k': 1})

    def test_a_ranked_source_with_nothing_waiting_shows_no_pill(self):
        c = self.s.get_connector_by_type('github')
        self.s.save_connector({'ConnectorId': c['ConnectorId'], 'Active': 1, 'ConfigJson': json.dumps({'bulk': 'rank'})}, 't')
        self.assertEqual(rank.more_markers(self.s, [{'key': 'k1', 'channel': 'github'}]), [])

    def test_with_no_ranked_row_on_screen_there_is_nowhere_to_hang_it(self):
        c = self.s.get_connector_by_type('github')
        self.s.save_connector({'ConnectorId': c['ConnectorId'], 'Active': 1, 'ConfigJson': json.dumps({'bulk': 'rank'})}, 't')
        for i in range(4): self._arrival(f'pr {i}')
        self.assertEqual(rank.more_markers(self.s, [{'key': 'k1', 'channel': 'email'}]), [])


class EachInputChoosesItsOwnBatchTests(unittest.TestCase):
    """How many to read at once belongs to the CONNECTOR, beside the switch that turned ranking on -
    a repo firehose and a mailbox are not the same appetite (the owner, 2026-09-18: "per connector
    input you can choose how many you want in each batch no?")."""

    def setUp(self):
        self.s = MemoryStore()
        self.s.save_source({'Channel': 'email', 'Address': 'me@corp.example', 'Owner': 'me', 'Active': 1}, 't')

    def _rank(self, ctype, head=None):
        c = self.s.get_connector_by_type(ctype)
        cfg = {'bulk': 'rank'}
        if head is not None: cfg['bulk_head'] = head
        self.s.save_connector({'ConnectorId': c['ConnectorId'], 'Active': 1, 'ConfigJson': json.dumps(cfg)}, 't')

    def test_a_connector_that_says_nothing_takes_the_default(self):
        self._rank('github')
        self.assertEqual(rank.head_size(self.s, 'github'), rank.HEAD_JUDGED)

    def test_each_input_keeps_its_own_number(self):
        self._rank('github', 10)
        self._rank('outlook', 2)
        self.assertEqual(rank.head_size(self.s, 'github'), 10)
        self.assertEqual(rank.head_size(self.s, 'email'), 2)

    def test_a_nonsense_number_is_clamped_not_obeyed(self):
        self._rank('github', 900)
        self.assertEqual(rank.head_size(self.s, 'github'), rank.HEAD_RANGE[1])
        self._rank('github', 0)
        self.assertEqual(rank.head_size(self.s, 'github'), rank.HEAD_RANGE[0])

    def test_each_ranked_input_wears_its_own_pill(self):
        """Two inputs ranking means two queues and two counts - one pill under each one's last row."""
        self._rank('github', 2)
        self._rank('outlook', 2)
        for i in range(5):
            self.s.add_message({'ExternalId': f'g{i}', 'Channel': 'github', 'Subject': f'pr {i}',
                                'FromName': 'dev', 'SentAt': '2026-09-18 07:00:00', 'Status': 'triaging'})
        for i in range(3):
            self.s.add_message({'ExternalId': f'e{i}', 'Channel': 'email', 'Subject': f'mail {i}',
                                'FromName': 'Dana', 'SentAt': '2026-09-18 07:00:00', 'Status': 'triaging'})
        rows = [{'key': 'g1', 'channel': 'github'}, {'key': 'e1', 'channel': 'email'}, {'key': 'g2', 'channel': 'github'}]
        marks = rank.more_markers(self.s, rows)
        self.assertEqual({m['key']: m['count'] for m in marks}, {'g2': 5, 'e1': 3})

    def test_an_owner_who_ranks_nothing_gets_no_markers_at_all(self):
        self.assertEqual(rank.more_markers(self.s, [{'key': 'k', 'channel': 'github'}]), [])
