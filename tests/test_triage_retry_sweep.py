"""A triage failure is retried when a brain comes back, not only when somebody clicks it.

Retry was a button on one opened row, so an outage stranded everything it touched: the endpoint
answered 500 for an hour, the brain came back, and it judged only what arrived AFTER it while the
messages it had failed on sat wearing no verdict until the owner noticed each one (the owner,
2026-09-15: "we should also retry the ones that triage failed if it becomes available on next
sync no?").

The sweep is deliberately cheap when the brain is still down: the FIRST failure ends it, so a dead
endpoint costs one call a cycle rather than one per stranded row.
"""
import json, unittest
from datetime import datetime, timedelta
from unittest import mock

from taskuary import ingest
from taskuary.store import MemoryStore

# RELATIVE, never a fixed date: the sweep only reaches back RETRY_HOURS, so a hardcoded stamp puts
# every one of these messages outside the window the day after it is written.
def ago(**kw): return (datetime.now() - timedelta(**kw)).strftime('%Y-%m-%d %H:%M:%S')

MSG = {'external_id': 'e1', 'channel': 'email', 'from_email': 'someone@partner.example', 'from_name': 'Someone',
       'conversation_id': 'conv-e1', 'subject': 'Refund for Hale', 'body': 'Please look at the attached history.',
       'sent_at': ago(minutes=5)}

FYI = lambda *a, **k: '{"intent": "fyi", "why": "an automated notice"}'


def boom(*a, **k): raise RuntimeError('azure_openai error 500')


class SweepTests(unittest.TestCase):
    def setUp(self): self.s = MemoryStore()

    def failed(self, n=1):
        out = []
        for i in range(n):
            r = ingest.ingest_message(self.s, {**MSG, 'external_id': f'e{i}', 'conversation_id': f'c{i}'}, llm=boom)
            self.assertEqual(r['status'], 'error')
            out.append(r['message_id'])
        return out

    def test_the_brain_coming_back_judges_what_it_failed_on(self):
        mids = self.failed(3)
        self.assertEqual(ingest.retry_failed_triage(self.s, FYI), 3)
        for mid in mids:
            self.assertEqual(self.s.get_message(mid)['Status'], 'filed')

    def test_a_still_dead_brain_costs_one_call_not_one_per_row(self):
        self.failed(5)
        calls = []
        def counted(*a, **k):
            calls.append(1); raise RuntimeError('azure_openai error 500')
        self.assertEqual(ingest.retry_failed_triage(self.s, counted), 0)
        self.assertEqual(len(calls), 1, 'the first failure ends the sweep')
        self.assertEqual(len(self.s.stranded_triage_failures()), 5, 'and they are all still there for next sync')

    def test_a_retry_click_winning_the_first_claim_is_not_a_successful_probe(self):
        first, *rest = self.failed(8)
        claim = self.s.claim_retriage
        def race(mid):
            if mid == first:
                self.assertTrue(claim(mid))  # Retry wins after the sweep selected its rows
            return claim(mid)
        offline = mock.Mock(side_effect=boom)
        with mock.patch.object(self.s, 'claim_retriage', side_effect=race):
            self.assertEqual(ingest.retry_failed_triage(self.s, offline), 0)
        self.assertEqual(offline.call_count, 1)
        self.assertEqual(self.s.get_message(first)['Status'], 'triaging')
        self.assertTrue(all(self.s.get_message(mid)['Status'] == 'error' for mid in rest))
        self.assertEqual(ingest.retry_failed_triage(self.s, FYI), len(rest))

    def test_a_first_imports_failures_go_in_one_sync_several_at_once(self):
        """A client's first import (2026-12-22): a busy gateway failed on a pile of it, the brain came back, and "I'm catching up" stood
        there - the sweep took 25 a sync, one at a time."""
        import threading, time
        self.failed(60); now, most, lock = [0], [0], threading.Lock()
        def slow(*a, **k):
            with lock: now[0] += 1; most[0] = max(most[0], now[0])
            time.sleep(.02)
            with lock: now[0] -= 1
            return FYI()
        self.assertEqual(ingest.retry_failed_triage(self.s, slow), 60)
        self.assertEqual(self.s.stranded_triage_failures(), [])
        self.assertGreater(most[0], 1); self.assertLessEqual(most[0], ingest.triage_lanes(self.s))

    def test_one_answer_nobody_could_read_does_not_hold_the_rows_behind_it(self):
        bad, *rest = self.failed(4); first = []
        def f(*a, **k): first.append(1); return 'not a verdict' if not self.s.get_message(rest[0])['Status'] == 'filed' and len(first) <= 2 else FYI()
        ingest.retry_failed_triage(self.s, f)
        self.assertEqual([self.s.get_message(m)['Status'] for m in rest], ['filed'] * 3)
        self.assertEqual(self.s.get_message(bad)['Status'], 'error', 'kept, with its retry')

    def test_a_brain_that_goes_down_again_mid_sweep_is_not_asked_for_every_row(self):
        self.failed(40); calls = []
        def f(*a, **k):
            calls.append(1)
            if len(calls) > 5: raise RuntimeError('error 500')
            return FYI()
        self.assertEqual(ingest.retry_failed_triage(self.s, f), 5)
        self.assertLess(len(calls), 16)

    def test_no_brain_at_all_sweeps_nothing(self):
        self.failed(2)
        self.assertEqual(ingest.retry_failed_triage(self.s, None), 0)

    def test_a_row_waiting_for_a_connector_is_swept_too(self):
        """An install with no AI files the row as `awaiting AI triage` - unjudged in exactly the
        same way, and connecting a brain is exactly the event that should judge it."""
        out = ingest.ingest_message(self.s, dict(MSG), llm=None)
        self.assertEqual(out['status'], 'error')
        self.assertEqual(ingest.retry_failed_triage(self.s, FYI), 1)
        self.assertEqual(self.s.get_message(out['message_id'])['Status'], 'filed')

    def test_a_row_that_keeps_failing_is_left_for_the_owners_button(self):
        """An outage is over in a cycle or two. A row still failing after RETRY_TRIES is failing
        for its own reasons, and retrying it every cycle forever would buy nothing."""
        mid = self.failed(1)[0]
        for _ in range(ingest.RETRY_TRIES + 2):
            ingest.retry_failed_triage(self.s, boom)
        tries = self.s.stranded_triage_failures()[0]['Tries']
        self.assertLessEqual(tries, ingest.RETRY_TRIES,
                             'it stops being retried instead of costing a call every cycle forever')
        self.assertEqual(self.s.get_message(mid)['Status'], 'error')

    def test_a_mail_that_fails_while_others_are_judged_is_not_paid_for_all_day(self):
        """2026-12-23: a mail the model always ran out of room on failed every sync, the next mail was judged, and that read as the brain coming
        back - its tries started over, a call (the dearest kind) every sync for a day."""
        asked = []
        def brain(sy, u, **k):
            if 'attached history' in json.loads(u)['body']: asked.append(1); raise RuntimeError('ran out of room')
            return FYI()
        bad = ingest.ingest_message(self.s, dict(MSG), llm=brain)['message_id']
        for i in range(12):                                # ...twelve syncs: one new mail judged, then the sweep
            ingest.ingest_message(self.s, {**MSG, 'external_id': f'n{i}', 'conversation_id': f'n{i}', 'from_email': f'p{i}@partner.example',
                                           'body': f'All fine with item {i}.'}, llm=brain)
            ingest.retry_failed_triage(self.s, brain)
        self.assertLessEqual(len(asked), ingest.RETRY_TRIES + 1)
        self.assertEqual(self.s.message_routes(bad)[-1]['Decision'], self.s.HELD, 'handed to the owner, with Retry')

    def test_a_judged_row_is_never_swept_back_into_triage(self):
        ok = ingest.ingest_message(self.s, {**MSG, 'external_id': 'ok', 'conversation_id': 'ok'}, llm=FYI)
        self.assertEqual(ok['status'], 'filed')
        self.assertEqual(self.s.stranded_triage_failures(), [])
        self.assertEqual(ingest.retry_failed_triage(self.s, boom), 0)
        self.assertEqual(self.s.get_message(ok['message_id'])['Status'], 'filed')

    def test_the_sweep_takes_the_oldest_first(self):
        mids = self.failed(3)
        self.assertEqual([r['MessageId'] for r in self.s.stranded_triage_failures()], mids)

    def test_a_sweep_and_a_click_cannot_both_triage_one_message(self):
        """claim_retriage is the same compare-and-set the button uses."""
        mid = self.failed(1)[0]
        self.assertTrue(self.s.claim_retriage(mid))            # the owner's click got there first
        self.assertEqual(ingest.retry_failed_triage(self.s, FYI), 0)


class AgeTests(unittest.TestCase):
    """The sweep reaches back only as far as triage's job does.

    The first version had no age bound, so the moment the brain came back it judged everything that
    had EVER failed: two WhatsApp lines and an email from two weeks earlier became live tasks with
    drafted replies, on a conversation that had moved on days before. Both drafts were written and
    only escaped being sent because the assistant spotted a later reply (the owner, 2026-09-15:
    "what is this? don't see them in the task list?").
    """
    def setUp(self): self.s = MemoryStore()

    def _failed(self, sent_at, ext='old'):
        out = ingest.ingest_message(self.s, {**MSG, 'external_id': ext, 'conversation_id': ext,
                                             'sent_at': sent_at}, llm=boom)
        self.assertEqual(out['status'], 'error')
        return out['message_id']

    def test_a_fortnight_old_failure_is_not_resurrected(self):
        mid = self._failed(ago(days=14))
        self.assertEqual(ingest.retry_failed_triage(self.s, FYI), 0)
        self.assertEqual(self.s.get_message(mid)['Status'], 'error', 'it keeps its Retry button')

    def test_this_outages_rows_are_swept(self):
        mid = self._failed(ago(hours=2))
        self.assertEqual(ingest.retry_failed_triage(self.s, FYI), 1)
        self.assertEqual(self.s.get_message(mid)['Status'], 'filed')

    def test_the_owners_own_retry_still_reaches_anything(self):
        """The button is a decision somebody made; only the automatic sweep is bounded."""
        mid = self._failed(ago(days=30))
        self.assertTrue(self.s.claim_retriage(mid), 'no age bound on the explicit path')

    def test_the_window_is_the_query_not_a_filter_after_it(self):
        old = self._failed(ago(days=9), 'a')
        new = self._failed(ago(hours=1), 'b')
        since = ago(hours=24)
        got = [r['MessageId'] for r in self.s.stranded_triage_failures(25, since=since)]
        self.assertEqual(got, [new])
        self.assertIn(old, [r['MessageId'] for r in self.s.stranded_triage_failures(25)])


if __name__ == '__main__':
    unittest.main()


class RetryAllTests(unittest.TestCase):
    """THE OWNER'S "RETRY ALL". A brain that failed on every call for a day - a decoding bug, not an outage - left a day of
    mail as "AI triage failed", past the sweep's day and past its tries, and only one row at a time could be retried by
    hand (the owner, 2026-10-06: "i refreshed the app but it did not retriage??"). Asking for all of them is a decision,
    so it reaches what the automatic sweep deliberately does not; it still stops at the first failure."""
    def setUp(self): self.s = MemoryStore()

    def _worn_out(self, ext, days):
        mid = ingest.ingest_message(self.s, {**MSG, 'external_id': ext, 'conversation_id': ext,
                                             'sent_at': ago(days=days)}, llm=boom)['message_id']
        for _ in range(ingest.RETRY_TRIES + 1):
            self.s.claim_retriage(mid)
            ingest.ingest_message(self.s, {**ingest._from_row(self.s.get_message(mid), self.s), '_mid': mid}, llm=boom)
        return mid

    def test_retry_all_reaches_old_rows_whose_tries_ran_out(self):
        a, b = self._worn_out('a', 2), self._worn_out('b', 3)
        self.assertEqual(ingest.retry_failed_triage(self.s, FYI), 0, 'the automatic sweep still leaves them')
        self.assertEqual(ingest.retry_failed_triage(self.s, FYI, limit=500, hours=0, tries=0), 2)
        self.assertEqual({self.s.get_message(a)['Status'], self.s.get_message(b)['Status']}, {'filed'})

    def test_retry_all_still_stops_at_the_first_failure(self):
        self._worn_out('a', 2); self._worn_out('b', 3)
        calls = []
        def counted(*a, **k): calls.append(1); raise RuntimeError('still down')
        self.assertEqual(ingest.retry_failed_triage(self.s, counted, limit=500, hours=0, tries=0), 0)
        self.assertEqual(len(calls), 1)

    def test_the_endpoint_starts_it_and_says_how_many(self):
        from fastapi.testclient import TestClient
        from taskuary import server
        prev, server.store = server.store, self.s
        try:
            self._worn_out('a', 2)
            with mock.patch('taskuary.server._llm', return_value=None):
                self.assertEqual(TestClient(server.app).post('/api/messages/retriage-failed').status_code, 422)
            with mock.patch('taskuary.server._llm', return_value=FYI), mock.patch('taskuary.server.threading.Thread') as th:
                out = TestClient(server.app).post('/api/messages/retriage-failed').json()
            self.assertEqual(out['count'], 1)
            th.return_value.start.assert_called_once()
        finally: server.store = prev


class RecoveryTests(unittest.TestCase):
    """A BRAIN THAT WAS BROKEN FOR EVERYONE IS NOT A ROW THAT FAILS FOR ITS OWN REASONS. The sweep tries the oldest row once a
    cycle and stops at the first failure, so a day of a brain failing every call (the ChatGPT-plan stream read as bytes)
    spent every row's tries one cycle at a time - and when the fix landed, the rows were already "left for the owner",
    inside the day (the owner, 2026-10-06: "those messages were within 24 hours"). Tries now count from the moment the
    brain last came back: what failed before it gets its tries again; a row that still fails after it stops as before."""
    def setUp(self): self.s = MemoryStore()

    def _exhausted(self, ext):
        mid = ingest.ingest_message(self.s, {**MSG, 'external_id': ext, 'conversation_id': ext, 'sent_at': ago(hours=3)}, llm=boom)['message_id']
        for _ in range(ingest.RETRY_TRIES + 1):
            ingest.retry_failed_triage(self.s, boom)
        self.assertEqual(ingest.retry_failed_triage(self.s, FYI), 0, 'its tries are spent while the brain is down')
        return mid

    def test_the_brain_coming_back_gives_the_outages_rows_their_tries_again(self):
        mid = self._exhausted('a')
        # new mail is judged: the brain answered, so it is back
        ingest.ingest_message(self.s, {**MSG, 'external_id': 'fresh', 'conversation_id': 'fresh', 'sent_at': ago(minutes=1)}, llm=FYI)
        self.assertEqual(ingest.retry_failed_triage(self.s, FYI), 1)
        self.assertEqual(self.s.get_message(mid)['Status'], 'filed')

    def test_a_row_still_failing_after_the_brain_came_back_stops_again(self):
        self._exhausted('a')
        ingest.ingest_message(self.s, {**MSG, 'external_id': 'fresh', 'conversation_id': 'fresh', 'sent_at': ago(minutes=1)}, llm=FYI)
        calls = []
        def picky(*a, **k):
            calls.append(1); raise RuntimeError('this one body cannot be read')
        for _ in range(ingest.RETRY_TRIES + 3):
            ingest.retry_failed_triage(self.s, picky)
        self.assertLessEqual(len(calls), ingest.RETRY_TRIES, 'it gets its tries again, not tries for ever')

    def test_a_brain_that_came_back_before_this_version_still_counts(self):
        """The machine that hit the bug recovered under 0.3.7.9 - the error was cleared before anything recorded WHEN - so the
        recovery mark never existed and the spent rows stayed spent (the owner, 2026-10-06: "hitting sync now ... is not
        retriaging old ones"). With no mark and a working brain, its last successful triage IS the mark, once."""
        mid = self._exhausted('a')
        self.s.set_setting('triage_last_error', '', 't')               # 0.3.7.9 cleared it - and stamped nothing
        ingest.ingest_message(self.s, {**MSG, 'external_id': 'fresh', 'conversation_id': 'fresh', 'sent_at': ago(minutes=1)}, llm=FYI)
        self.s.set_setting('triage_recovered_route', '', 't')
        self.assertEqual(ingest.retry_failed_triage(self.s, FYI), 1)
        self.assertEqual(self.s.get_message(mid)['Status'], 'filed')
