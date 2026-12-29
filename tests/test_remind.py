"""Remind me (the owner, 2026-09-25): an open task put away until a day is Upcoming and off the work rail
until that morning, then back saying why - one road for the task page's picker and the Assistant's tool."""
import json, unittest
from datetime import datetime, timedelta
from unittest import mock

from fastapi.testclient import TestClient

from taskuary import concierge, funnel, processing_unread, remind, server
from taskuary.store import MemoryStore, task_ref


def ago(hours=0): return (datetime.now() - timedelta(hours=hours)).strftime('%Y-%m-%d %H:%M:%S')


def store():
    s = MemoryStore()
    for k in ('calendar_enabled', 'coding_auto_enabled'): s.set_setting(k, '0', 't')
    funnel.invalidate(); funnel.forget_states(); funnel._CACHE.update(cands_at=0.0, cands=[])
    return s


def asked(s):
    t = s.create_task({'Title': 'Renew the vendor contract', 'Kind': 'task', 'Status': 'open', 'Assignee': 'owner'}, 'o')
    s.add_message({'TaskId': t, 'ExternalId': 'x:renew', 'Channel': 'email', 'SourceName': 'inbox', 'Subject': 'Contract renewal',
                   'FromName': 'Erin Blake', 'FromEmail': 'erin@northwind.example', 'SentAt': ago(3),
                   'BodyText': 'Can you renew it before it lapses?', 'Status': 'routed'})
    return t


class ParseTests(unittest.TestCase):
    NOW = datetime(2026, 9, 25, 9, 30)

    def test_a_day_is_read_the_ways_people_say_it_and_lands_at_seven(self):
        for said, day in (('2026-10-09', '2026-10-09'), ('2 weeks', '2026-10-09'), ('in 3 days', '2026-09-28'),
                          ('tomorrow', '2026-09-26'), ('a month', '2026-10-25'), ('monday', '2026-09-28'), ('friday', '2026-10-02')):
            self.assertEqual(remind.parse(said, self.NOW), f'{day} 07:00:00', said)

    def test_a_time_on_the_end_keeps_its_hour(self):
        # "remind me tomorrow at 9am" reached the parser as "tomorrow 9am" and was refused whole (2026-10-06)
        for said, at in (('tomorrow 9am', '2026-09-26 09:00:00'), ('tomorrow at 9:30', '2026-09-26 09:30:00'),
                         ('monday 2pm', '2026-09-28 14:00:00'), ('friday at 4 pm', '2026-10-02 16:00:00'),
                         ('tomorrow morning', '2026-09-26 07:00:00'), ('2026-10-09 15:00', '2026-10-09 15:00:00')):
            self.assertEqual(remind.parse(said, self.NOW), at, said)
        for bad in ('tomorrow 25pm', 'tomorrow 13pm', 'tomorrow 9:75'):
            with self.assertRaisesRegex(ValueError, 'is not a day I can read'): remind.parse(bad, self.NOW)

    def test_a_day_named_by_its_month_is_read_and_a_wrong_weekday_is_said_back(self):
        """Walk 14, 2026-11-24: the agent promised "On Thursday, I'll check" with a check-back of "Thursday 26 November" - no day this read, so
        nothing was set. A date written with its month's name is a day; with no year it is the next one; a weekday that is not that date's
        is refused with which day it is."""
        now = datetime(2026, 11, 24, 3, 0)
        for said, at in (('Thursday 26 November', '2026-11-26 07:00:00'), ('thursday, 26 november at 9am', '2026-11-26 09:00:00'),
                         ('Nov 26', '2026-11-26 07:00:00'), ('November 26, 2026', '2026-11-26 07:00:00'), ('the 3rd of December', '2026-12-03 07:00:00'),
                         ('Fri, Dec 4', '2026-12-04 07:00:00'), ('3 January', '2027-01-03 07:00:00'), ('next friday', '2026-11-27 07:00:00'),
                         ('on Friday 9 a.m.', '2026-11-27 09:00:00'), ('26 nov 9:30', '2026-11-26 09:30:00')):
            self.assertEqual(remind.parse(said, now), at, said)
        with self.assertRaisesRegex(ValueError, 'is a Thursday, not a Friday'): remind.parse('Friday 26 November', now)
        with self.assertRaisesRegex(ValueError, 'November has no day 31'): remind.parse('31 November', now)
        with self.assertRaisesRegex(ValueError, 'is not a day I can read'): remind.parse('junk 5', now)

    def test_an_iso_time_with_its_offset_is_that_moment_never_the_offset_as_the_hour(self):
        """Walk 18 (L4a): the agent set its check-back for "2026-11-27T08:00:00-05:00" and the chip read "Fri 5 AM" - the offset's "-05:00"
        was read as the time. An ISO time is that moment, in local time; one with seconds and no offset is local as written."""
        from datetime import timezone
        now = datetime(2026, 11, 24, 9, 0)
        at = datetime(2026, 11, 27, 13, 0, tzinfo=timezone.utc).astimezone().replace(tzinfo=None)
        for said in ('2026-11-27T13:00:00Z', '2026-11-27T13:00:00+00:00', '2026-11-27T08:00:00-05:00'):
            self.assertEqual(remind.parse(said, now), f'{at:%Y-%m-%d %H:%M:%S}', said)
        self.assertEqual(remind.parse('2026-11-27 08:00:00', now), '2026-11-27 08:00:00')
        with self.assertRaisesRegex(ValueError, 'already gone'): remind.parse('2026-11-20T08:00:00-05:00', now)

    def test_none_clears_and_nonsense_or_the_past_is_refused(self):
        self.assertIsNone(remind.parse('none', self.NOW)); self.assertIsNone(remind.parse('', self.NOW))
        for bad in ('whenever', '2026-09-25', '2026-01-01', '2026-02-30'):
            with self.assertRaises(ValueError): remind.parse(bad, self.NOW)
        for bad in ('whenever', '2026-02-30', '2026-13-45'):
            with self.assertRaisesRegex(ValueError, 'is not a day I can read'): remind.parse(bad, self.NOW)


class RailTests(unittest.TestCase):
    def rail(self, s, t, now):
        return [i for i in processing_unread.build(s, now=now, live_state=[])['items'] if i.get('tid') == t]

    def test_put_away_it_leaves_the_rail_and_comes_back_that_morning_saying_why(self):
        s = store(); t = asked(s)
        settle = lambda: (s.reconcile_processing_membership(fixed_now=ago(0)), funnel.invalidate())
        settle(); s.activate_processing_reads(fixed_now=ago(0), live_state=[]); settle()
        self.assertTrue(any(i['actionable'] for i in self.rail(s, t, datetime.now())))
        out = remind.set_reminder(s, t, '2 weeks')
        self.assertTrue(remind.waiting(s.get_task(t))); settle()
        self.assertFalse(any(i['actionable'] for i in self.rail(s, t, datetime.now())), 'still on the rail while put away')
        day = datetime.strptime(out['remindAt'], '%Y-%m-%d %H:%M:%S') + timedelta(hours=1)
        # two weeks on, the mail is past the rail's look-back: the morning's note is what brings it back
        self.assertEqual(remind.due(s, day), 1)
        self.assertEqual(s.list_comments(t)[-1]['Body'], remind.DUE_NOTE)
        self.assertFalse(s.get_task(t).get('RemindAt'), 'a reminder speaks once')
        settle()
        self.assertTrue([i for i in self.rail(s, t, datetime.now()) if i['actionable']], 'not back on its day')
        self.assertEqual(remind.due(s, day), 0)

    def test_none_brings_it_back_now_and_nothing_carries_an_undo(self):
        s = store(); t = asked(s)
        self.assertNotIn('undo', remind.set_reminder(s, t, 'tomorrow'))     # no Take it back (the owner, 2026-10-19)
        remind.set_reminder(s, t, 'none')
        self.assertFalse(remind.waiting(s.get_task(t)))

    def test_a_done_task_cannot_be_put_away(self):
        s = store(); t = asked(s); s.update_task(t, {'Status': 'done'}, 'o')
        with self.assertRaises(ValueError): remind.set_reminder(s, t, 'tomorrow')


class ToolTests(unittest.TestCase):
    def test_the_assistant_brings_a_named_task_up_with_remind_me_lit_and_the_receipt_says_where_it_went(self):
        s = store(); t = asked(s)
        call = {'kind': 'task.defer', 'params': {'until': '2 weeks', 'ref': task_ref(t)}}
        llm = lambda *a, **k: 'Putting it away.\nCALL: ' + json.dumps(call)
        with mock.patch.object(server, 'store', s):
            # the desk: the task up, its Remind me lit - nothing put away on the words (the owner, 2026-10-19)
            out = concierge.say(s, 'bring TQ back in 2 weeks', llm=llm)
            self.assertEqual((out['light']['verb'], out['light']['tid']), ('defer', t)); self.assertFalse(remind.waiting(s.get_task(t)))
            # the phone: a yes or no, and the yes puts it away
            with concierge.delivering(concierge.PHONE): p = concierge.say(s, 'bring TQ back in 2 weeks', llm=llm)['proposal']
            self.assertEqual((p['kind'], p['target']), ('task.defer', t))
            done = concierge.run_proposal(s, p)
        self.assertTrue(remind.waiting(s.get_task(t)))
        self.assertIn('under For later on your rail', concierge.receipt(s, done))

    def test_the_said_day_rides_the_lit_remind_me_and_the_picker_road_takes_it(self):
        """"remind me Monday" lit Remind me and its picker had no Monday, while the phone kept the day (the owner, 2026-10-27): the light
        carries the day - its date and its words - and the picker's road reads that date back as the same day."""
        s = store(); t = asked(s)
        call = {'kind': 'task.defer', 'params': {'until': 'monday', 'ref': task_ref(t)}}
        llm = lambda *a, **k: 'Putting it away.\nCALL: ' + json.dumps(call)
        with mock.patch.object(server, 'store', s):
            light = concierge.say(s, 'remind me Monday', llm=llm)['light']
            at = remind.parse('monday')
            self.assertEqual((light['verb'], light['day']), ('defer', {'until': at[:16], 'day': remind.when(at)}))
            self.assertTrue(light['day']['day'].startswith('Mon '), light['day'])
            self.assertFalse(remind.waiting(s.get_task(t)), 'lit, never put away on the words')
            self.assertEqual(TestClient(server.app).post(f'/api/tasks/{t}/remind', json={'until': light['day']['until']}).status_code, 200)
        self.assertEqual(str(s.get_task(t)['RemindAt'])[:16], at[:16])
        # a time said with the day keeps it; no day, an unreadable one, or "none" adds no button
        self.assertEqual(concierge.said_day('friday 2pm')['until'][11:], '14:00')
        for none in ('', 'none', 'someday', None): self.assertEqual(concierge.said_day(none), {}, none)

    def test_the_task_page_road_is_the_same_one(self):
        s = store(); t = asked(s)
        with mock.patch.object(server, 'store', s):
            r = TestClient(server.app).post(f'/api/tasks/{t}/remind', json={'until': '1 week'})
            self.assertEqual(r.status_code, 200, r.text)
            self.assertTrue(remind.waiting(s.get_task(t)))
            self.assertEqual(TestClient(server.app).post(f'/api/tasks/{t}/remind', json={'until': 'someday'}).status_code, 422)


class LiveAgentTests(unittest.TestCase):
    """REMIND ME WORKS LIKE SEND (the owner, 2026-11-10: "remind me should be like send. it will show on the card what happened. but yes it
    should show reminded for now and closing for now"): it was refused while an agent's session was open. Now, whatever the agent is doing,
    the day is set, the task is off the rail, the chat has its one line saying so, and the agent is put to rest - a running turn stopped
    as the x stops it, then the session idled out quietly."""
    def press(self, sess, door='task'):
        from types import SimpleNamespace
        from taskuary import general
        s = store(); t = asked(s)
        sync = lambda target=None, **k: SimpleNamespace(start=target)
        with mock.patch.object(general, 'session_for', return_value=sess), mock.patch('threading.Thread', sync), \
             mock.patch('taskuary.terminal.session_for', return_value=None):
            if door == 'task':
                with mock.patch.object(server, 'store', s): r = TestClient(server.app).post(f'/api/tasks/{t}/remind', json={'until': '1 week'})
                self.assertEqual(r.status_code, 200, r.text)
            else:
                with mock.patch.object(server, 'store', s): server._run_operation({'kind': 'task.defer', 'target': t, 'params': {'until': '2 weeks'}}, None)
        self.assertTrue(remind.waiting(s.get_task(t)), 'put away: off the rail until the day')
        lines = [what for _, _, what, *_ in general.presses(s, t)]
        self.assertEqual(len(lines), 1, lines); self.assertIn('put away until then', lines[0])
        return s, t

    def session(self, busy):
        sess = mock.Mock(busy=busy)
        def stop(): sess.busy = False
        sess.stop.side_effect = stop
        return sess

    def test_with_the_agent_at_rest_it_is_set_and_the_session_idles_out(self):
        sess = self.session(False); self.press(sess)
        sess.stop.assert_not_called(); sess.idle_out.assert_called_once()

    def test_with_a_turn_running_the_turn_is_stopped_then_the_session_idles_out(self):
        sess = self.session(True); self.press(sess, door='operation')
        sess.stop.assert_called_once(); sess.idle_out.assert_called_once()

    def test_with_no_agent_it_is_simply_set(self):
        self.press(None)

    def test_a_start_still_on_its_way_is_put_to_rest_once_its_turn_is_up(self):
        """The audit, 2026-11-10: pressed in the seconds an agent took to come up, the press found no session, and the turn it had been
        started for ran on. A start in flight (turnend.starting) is waited for, and its turn stopped."""
        from taskuary import general
        sess, up = self.session(True), iter([None] * 3)
        from types import SimpleNamespace
        with mock.patch.object(remind.turnend, 'starting', lambda s, tid: tid == 1), mock.patch.object(general, 'session_for', side_effect=lambda tid: next(up, sess)), \
             mock.patch('threading.Thread', lambda target=None, **k: SimpleNamespace(start=target)), mock.patch('taskuary.terminal.session_for', return_value=None):
            remind.rest(store(), 1)
        sess.stop.assert_called_once(); sess.idle_out.assert_called_once()


class WhatOutranksTheDayTests(unittest.TestCase):
    """Remind me holds a QUIET task (B2, the owner, 2026-10-11): it sat under For later past its own due day, and past
    the sender writing again, until the remind day - the walk said "at the top of your list" while the row stayed put away."""
    def rail(self, s, t):
        with mock.patch('taskuary.terminal.live_sessions', return_value=[]):
            return [i for i in processing_unread.build(s, live_state=[])['items'] if i.get('tid') == t]

    def setUp(self):
        from taskuary.ingest import ingest_message
        self.ingest, self.s = ingest_message, store()
        self.t = self.mail('m1', 'Budget', 'Can you send the budget next month?', 'task', hours=5)['task_id']
        self.settle(); self.s.activate_processing_reads(fixed_now=ago(0), live_state=[]); self.settle()
        remind.set_reminder(self.s, self.t, '2 weeks'); self.settle()
        self.assertTrue(all(i['deferred'] and not i['actionable'] for i in self.rail(self.s, self.t)), 'not put away to begin with')

    def settle(self): self.s.reconcile_processing_membership(fixed_now=ago(0)); funnel.invalidate()

    def mail(self, xid, subject, body, intent, hours=0):
        brain = lambda *a, **k: json.dumps({'intent': intent, 'kind': 'task', 'why': 'invented for the test', 'title': subject})
        return self.ingest(self.s, {'external_id': xid, 'channel': 'email', 'from_email': 'erin@northwind.example', 'from_name': 'Erin Blake',
                                    'conversation_id': 'conv-b2', 'subject': subject, 'body': body, 'sent_at': ago(hours)}, llm=brain)

    def back(self):
        self.settle(); rows = self.rail(self.s, self.t)
        return bool(rows) and all(not i['deferred'] and i['actionable'] and i['unread'] for i in rows)

    def test_its_due_day_coming_near_brings_it_back(self):
        remind.set_due(self.s, self.t, (datetime.now() + timedelta(days=1)).strftime('%Y-%m-%d'))
        self.assertEqual(remind.deadlines(self.s), 1)
        self.assertFalse(self.s.get_task(self.t).get('RemindAt'), 'the due day left the reminder standing')
        self.assertTrue(self.back(), 'due tomorrow and still under For later')

    def test_the_sender_writing_again_brings_it_back(self):
        self.assertEqual(self.mail('m2', 'RE: Budget', 'Change of plan - the board needs it tomorrow.', 'task')['status'], 'attached')
        self.assertFalse(self.s.get_task(self.t).get('RemindAt'), 'a new ask left the reminder standing')
        self.assertTrue(self.back(), 'the sender wrote again and it stayed under For later')

    def test_a_thanks_on_the_thread_leaves_it_away(self):
        self.assertEqual(self.mail('m2', 'RE: Budget', 'Thanks!', 'fyi')['status'], 'filed')
        self.assertTrue(remind.waiting(self.s.get_task(self.t)), 'an fyi lifted the reminder')


class AfterTheDueDayTests(unittest.TestCase):
    def test_a_reminder_past_the_due_day_is_set_and_says_so(self):
        s = store(); t = asked(s)
        remind.set_due(s, t, (datetime.now() + timedelta(days=3)).strftime('%Y-%m-%d'))
        out = remind.set_reminder(s, t, '2 weeks')
        self.assertTrue(remind.waiting(s.get_task(t)), 'warn, never refuse')
        self.assertIn('due', out.get('warn') or '')
        self.assertFalse(remind.set_reminder(s, t, 'tomorrow').get('warn'), 'warned for a day before it is due')


def test_a_time_said_with_its_zone_is_read_there():
    "An agent's check-back, 2026-12: 'December 24, 2026 at 3:31 AM Eastern' was no day this could read."
    from zoneinfo import ZoneInfo
    now = datetime(2026, 12, 20, 12, 0)
    here = lambda z, *a: f"{datetime(*a, tzinfo=ZoneInfo(z)).astimezone().replace(tzinfo=None):%Y-%m-%d %H:%M:%S}"
    for said, z, a in (('December 24, 2026 at 3:31 AM Eastern', 'America/New_York', (2026, 12, 24, 3, 31)), ('Dec 24 at 3:31 am (ET)', 'America/New_York', (2026, 12, 24, 3, 31)),
                       ('2026-12-24 15:30 PST', 'America/Los_Angeles', (2026, 12, 24, 15, 30)), ('Dec 24 9am UTC', 'UTC', (2026, 12, 24, 9, 0)),
                       ('Dec 24 9 am Central time', 'America/Chicago', (2026, 12, 24, 9, 0))):
        assert remind.parse(said, now) == here(z, *a), said
    assert remind.parse('Dec 24 9am', now) == '2026-12-24 09:00:00'

