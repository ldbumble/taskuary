"""The work rail's decision map, as the owner answered it (2026-09-25, R4/R5/R6/R14 and the meeting setting).

R4 "idea you dismissed or read of course should leave the rail" - and a draft decided on another page.
R5 "Auto-replies or withdrawn messages should be filtered out yes. Though maybe a setting?"
R6 "next should move it to passed and done should close it" - since 2026-10-30 nothing is passed: Next leaves a task in place.
R14 "now we have your task, where task with no message belongs"
"For meeting it ends after 5 minutes make that a setting."
"""
import unittest
from datetime import datetime, timedelta
from unittest import mock

from taskuary import funnel, processing_unread, turnend
from test_funnel import ago, mail, store


def settled():
    s = store()
    def settle():
        s.reconcile_processing_membership(fixed_now=ago(0)); funnel.invalidate()
    return s, settle


def rail(s, **kw):
    with mock.patch('taskuary.terminal.live_sessions', return_value=[]):
        return processing_unread.build(s, live_state=[], **kw)['items']


class DecidedLeavesTheRailTests(unittest.TestCase):
    def test_a_draft_decided_elsewhere_leaves_until_they_write_again(self):
        s, settle = settled()
        mid = mail(s, 'Lunch Thursday?', who='Gail Moreno', email='gail@northwind.example', hours=2)
        rid = s.add_review({'MessageId': mid, 'Kind': 'draft', 'Status': 'pending', 'DraftText': 'Yes, noon works.'})
        settle()
        self.assertTrue(any(i.get('rid') == rid for i in rail(s)))
        s.decide_review(rid, 'rejected', None, 'owner')
        settle()
        self.assertFalse([i for i in rail(s) if i.get('mid') == mid], 'decided on the Review page - off the rail')
        mail(s, 'Re: Lunch Thursday?', who='Gail Moreno', email='gail@northwind.example', hours=0, conv='Lunch Thursday?')
        settle()
        self.assertTrue(rail(s), 'she wrote again - back')


class NoiseTests(unittest.TestCase):
    def test_an_auto_reply_is_never_on_the_rail(self):
        """Its header made it `autoreply` at ingest: stored for the Advisor, never an arrival, whatever the setting.
        A subject reading "Automatic reply:" is no longer the mark (2026-10-11) - a person may write one."""
        s, settle = settled()
        mail(s, 'Automatic reply: Invoice 42', who='Ray Colton', email='ray@vendor.example', hours=1, status='autoreply')
        settle()
        self.assertEqual(rail(s), [])
        s.set_setting('rail_hide_noise', '0', 'owner'); funnel.invalidate()
        self.assertEqual(rail(s), [])

    def test_the_setting_is_in_the_schema(self):
        from taskuary import appfacts
        import json, os
        schema = json.load(open(os.path.join(os.path.dirname(appfacts.__file__), 'settings_schema.json'), encoding='utf-8'))
        keys = {k for g in (schema.values() if isinstance(schema, dict) else []) if isinstance(g, dict) for k in g}
        self.assertIn('rail_hide_noise', keys)
        self.assertIn('meeting_grace_minutes', keys)


class TaskWithNoMessageTests(unittest.TestCase):
    def test_it_is_your_task_and_carries_no_promoted_arrow(self):
        s, settle = settled()
        t = s.create_task({'Title': 'Renew the domain', 'Kind': 'task', 'Status': 'open'}, 'owner')
        settle()
        card = [i for i in rail(s) if i.get('tid') == t]
        self.assertEqual([(c['lane'], c['promoted']) for c in card], [('yours', False)])

    def test_a_task_waiting_on_them_says_so_on_the_rail(self):
        # the owner, 2026-09-25: the list said "waiting on them" and the rail "on you" - the rail had no lane for it
        s, settle = settled()
        t = s.create_task({'Title': 'Chase the signed contract', 'Kind': 'task', 'Status': 'waiting'}, 'owner')
        settle()
        self.assertEqual([c['lane'] for c in rail(s) if c.get('tid') == t], ['theirs'])


class MeetingGraceTests(unittest.TestCase):
    def test_how_long_a_started_meeting_stays_is_a_setting(self):
        s = store()
        start = (datetime.now() - timedelta(minutes=8)).strftime('%Y-%m-%dT%H:%M:%S')
        end = (datetime.now() + timedelta(minutes=30)).strftime('%Y-%m-%dT%H:%M:%S')
        agenda = [{'start': start, 'end': end, 'subject': 'Month-end review', 'who': ['Erin Blake']}]
        with mock.patch.object(funnel, '_agenda', return_value=agenda):
            self.assertEqual(funnel.from_calendar(s, datetime.now()), [], 'five minutes by default')
            s.set_setting('meeting_grace_minutes', '15', 'owner')
            self.assertEqual(len(funnel.from_calendar(s, datetime.now())), 1)


class NextOnAMeetingIsWalkedLikeATaskTests(unittest.TestCase):
    def test_next_on_a_coming_meeting_leaves_it_in_its_place(self):
        """The owner, 2026-09-28: "i should not have to dismiss invite a 100 times" - Next held a meeting `later` until it started.
        Decided 2026-10-30 (Q3, rule 6): a meeting is walked like a task, in its place - never skipped, never hidden until it starts;
        Next writes nothing on it and it leaves the rail by itself after its grace minutes."""
        from taskuary import concierge, railwalk
        s, settle = settled()
        st = datetime.now() + timedelta(minutes=10)
        agenda = [{'start': st.strftime('%Y-%m-%dT%H:%M:%S'), 'end': (st + timedelta(minutes=30)).strftime('%Y-%m-%dT%H:%M:%S'),
                   'subject': 'Month-end review', 'who': ['Erin Blake']}]
        mail(s, 'lunch on friday', who='Gail Moreno', email='gail@northwind.example', hours=1)
        settle(); s.activate_processing_reads(fixed_now=ago(0), live_state=[]); settle()
        with mock.patch.object(funnel, '_agenda', return_value=agenda), mock.patch('taskuary.terminal.live_sessions', return_value=[]):
            first = concierge.surface(s, llm=lambda *a, **k: 'never')
            self.assertEqual(first['item']['kind'], 'meeting')
            concierge.surface(s, llm=lambda *a, **k: 'never', from_key=first['item']['key'])
            self.assertEqual([i['actionable'] for i in rail(s) if i['kind'] == 'meeting'], [True], 'still on the rail, in its place')
            self.assertEqual(railwalk.start(s)['item']['kind'], 'meeting', 'and the next walk starts on it again')


class NextLeavesAStoppedAgentInTasksTests(unittest.TestCase):
    def test_next_leaves_a_stopped_agent_in_its_place_and_the_next_walk_starts_on_it(self):
        """R6 (2026-09-25: "next should move it to passed") replaced 2026-10-30: nothing is passed. Next on a task writes nothing, the
        row stays where it was under Tasks, and Walk starts at the top with it again (rules 4 and 6)."""
        from taskuary import concierge, railwalk
        s, settle = settled()
        s.upsert_agent('coding', 'coding', 'cli', '{}')
        t = s.create_task({'Title': 'Fix the export', 'Kind': 'coding', 'Status': 'open', 'Assignee': 'agent:coding'}, 'o')
        mid = mail(s, 'export', who='Omar Keller', email='omar@northwind.example', hours=3, tid=t)
        s.add_route(mid, t, 'route', 1.0, 'triage: coding', [], 'triage')
        s.add_transcript(t, 's1', 'I looked at the export.', agent='coding')         # its agent ran, and nothing is live behind it: it left
        settle(); s.activate_processing_reads(fixed_now=ago(0), live_state=[]); settle()
        with mock.patch('taskuary.terminal.live_sessions', return_value=[]):
            first = concierge.surface(s, llm=lambda *a, **k: 'never')
            self.assertEqual((first['item']['lane'], first['item']['tid']), ('yours', t))           # ...a session that ended is over: done, his to read
            railwalk.next(s, first['item']['key'])
            now = [(i['lane'], bool(i.get('surfaced')), i['actionable']) for i in rail(s) if i.get('tid') == t]
            self.assertEqual(now, [('yours', False, True)], 'in its place, no Passed band')
            self.assertEqual(railwalk.start(s)['item']['tid'], t)


class AStopAfterNextIsYoursTests(unittest.TestCase):
    def test_an_agent_that_stops_again_after_the_next_is_still_yours(self):
        """The owner, 2026-09-28: "If agent stopped working after a next it should shoot up to your task category". With nothing passed
        (2026-10-30) a stop before or after a Next is the same row, in Tasks, the owner's."""
        from taskuary import concierge, railwalk
        s, settle = settled()
        s.upsert_agent('coding', 'coding', 'cli', '{}')
        t = s.create_task({'Title': 'Fix the export', 'Kind': 'coding', 'Status': 'open', 'Assignee': 'agent:coding'}, 'o')
        mid = mail(s, 'export', who='Omar Keller', email='omar@northwind.example', hours=3, tid=t)
        s.add_route(mid, t, 'route', 1.0, 'triage: coding', [], 'triage')
        s.add_transcript(t, 's1', 'I looked at the export.', agent='coding')         # its agent ran, and nothing is live behind it: it left
        settle(); s.activate_processing_reads(fixed_now=ago(0), live_state=[]); settle()
        with mock.patch('taskuary.terminal.live_sessions', return_value=[]):
            first = concierge.surface(s, llm=lambda *a, **k: 'never')
            railwalk.next(s, first['item']['key'])
            later = (datetime.now() + timedelta(minutes=2)).isoformat(sep=' ', timespec='seconds')
            with mock.patch('taskuary.store._now', return_value=later):
                s.add_worker_event({'TaskId': t, 'Sid': 's1', 'Kind': 'turn_end', 'Text': 'Done - one question for you.'})
            funnel.invalidate()
            now = [(i['lane'], bool(i.get('surfaced')), i['actionable']) for i in rail(s) if i.get('tid') == t]
            self.assertEqual(now, [('yours', False, True)], 'in Your task')


class UrgentStaysInPlaceTests(unittest.TestCase):
    def test_next_on_an_urgent_task_leaves_it_in_its_place(self):
        """R3: urgent open work left the rail for three hours on Next. Since 2026-10-30 Next on any task writes nothing: it stays."""
        from taskuary import concierge, railwalk
        s, settle = settled()
        t = s.create_task({'Title': 'Send the August financials', 'Kind': 'task', 'Status': 'open', 'Priority': 'urgent'}, 'triage')
        mid = mail(s, 'August financials', who='Paula Vance', email='paula@vendor.example', hours=1, tid=t)
        s.add_route(mid, t, 'route', 1.0, 'triage: task', [], 'triage')
        settle(); s.activate_processing_reads(fixed_now=ago(0), live_state=[]); settle()
        with mock.patch('taskuary.terminal.live_sessions', return_value=[]):
            first = concierge.surface(s, llm=lambda *a, **k: 'never')
            self.assertEqual(first['item']['tid'], t)
            railwalk.next(s, first['item']['key'])
            now = [(bool(i.get('surfaced')), i['actionable']) for i in rail(s) if i.get('tid') == t]
        self.assertEqual(now, [(False, True)], 'on the rail, in its place')


class RemindMeTests(unittest.TestCase):
    def test_remind_me_puts_away_a_live_agent_until_its_day(self):
        """R7: a working agent forced its row unread, whatever the date said."""
        from taskuary import remind
        s, settle = settled()
        t = s.create_task({'Title': 'Draft the vendor letter', 'Kind': 'general', 'Status': 'in_progress'}, 'o')
        mail(s, 'vendor letter', who='Gail Moreno', email='gail@northwind.example', hours=2, tid=t)
        settle(); s.activate_processing_reads(fixed_now=ago(0), live_state=[]); settle()
        live = [{'taskId': t, 'agent': 'codex', 'label': 'codex', 'sid': 's1', 'mode': 'terminal', 'tail': []}]
        on = lambda: [i['unread'] for i in processing_unread.build(s, live_state=live, include_read=True)['items'] if i.get('tid') == t]
        with mock.patch('taskuary.terminal.live_sessions', return_value=live):
            self.assertEqual(on(), [True])
            remind.set_reminder(s, t, 'monday'); settle()
            self.assertEqual(on(), [False], 'away until Monday, agent or not')

    def test_on_its_day_it_says_why_it_is_back(self):
        """R13: remind.due cleared the date as it filed the note, so the reason was never shown."""
        from taskuary import remind
        s, settle = settled()
        t = s.create_task({'Title': 'Renew the domain', 'Kind': 'task', 'Status': 'open'}, 'owner')
        s.update_task(t, {'RemindAt': ago(hours=1)}, 'owner')
        self.assertEqual(remind.due(s), 1); settle()
        self.assertEqual([i['why'] for i in rail(s) if i.get('tid') == t], ['you asked to be reminded about this today'])


class ErrorDismissTests(unittest.TestCase):
    def test_a_failing_connection_is_not_a_row_to_walk_past(self):
        """R10 put Next's dismissal on the "stopped answering" row; the row is gone (2026-10-26) - the bell carries it."""
        s = store()
        c = s.get_connector_by_type('github')
        s.save_connector({'ConnectorId': c['ConnectorId'], 'Active': 1, 'Roles': 'trigger'}, 'test')
        s.touch_connector(c['ConnectorId'], 'northwind/ledger: 404 Not Found')
        s._exec("UPDATE connector SET LastErrorAt=datetime('now', 'localtime', '-1 hour') WHERE ConnectorId=?", (c['ConnectorId'],))
        self.assertFalse([i for i in rail(s) if i['key'] == f"conn:{c['ConnectorId']}"])


class NewChatTests(unittest.TestCase):
    def test_a_new_chat_keeps_read_as_read_and_forgets_the_walks_place(self):
        """R11 (a new walk cleared the shown mark on a waving agent) replaced 2026-10-30: no walk writes a shown mark, so a new chat has
        none to clear - read stays read, and the walk's place is forgotten (railwalk.reset): Walk starts at the top."""
        from taskuary import railwalk
        s = store()
        s.set_funnel_state('processing:pi_2', 'surfaced', 'assistant')
        s.set_setting(railwalk.KEY, '{"v": 1, "on": "processing:pi_1", "members": ["processing:pi_1"], "first": null, "last": null}', 't')
        funnel.reset_walk(s)
        self.assertEqual(s.funnel_states()['processing:pi_2']['Status'], 'surfaced', 'read stays read')
        self.assertIsNone(railwalk.state(s)['on'])

    def test_a_yes_still_owed_stays_in_your_task_through_next_and_a_new_chat(self):
        """2026-09-29: a new walk walked straight past the pull request still waiting on the owner. Next on it writes nothing now, and
        a new chat changes nothing about it: it is in Tasks, walkable, the whole time."""
        from taskuary import concierge, railwalk
        s, settle = settled()
        t = s.create_task({'Title': 'Merge the export fix', 'Kind': 'coding', 'Status': 'waiting', 'Assignee': 'agent:coding'}, 'o')
        mid = mail(s, 'export fix', who='Omar Keller', email='omar@northwind.example', hours=1, tid=t)
        s.add_review({'MessageId': mid, 'TaskId': t, 'Kind': 'draft', 'Status': 'pending', 'DraftText': 'Merged, thanks.'})
        settle(); s.activate_processing_reads(fixed_now=ago(0), live_state=[]); settle()
        with mock.patch('taskuary.terminal.live_sessions', return_value=[]):
            first = concierge.surface(s, llm=lambda *a, **k: 'never')
            self.assertEqual((first['item']['tid'], first['item']['lane']), (t, 'approve'))
            railwalk.next(s, first['item']['key'])
            self.assertEqual([(bool(i.get('surfaced')), i['actionable']) for i in rail(s) if i.get('tid') == t], [(False, True)])
            funnel.reset_walk(s)
            self.assertEqual([(bool(i.get('surfaced')), i['actionable']) for i in rail(s) if i.get('tid') == t], [(False, True)])


class AnOpenTaskIsAlwaysOnTheRailTests(unittest.TestCase):
    def test_every_open_task_is_on_the_rail_however_it_was_read(self):
        """The task list and the rail are one list of open work: read state picks the band (Your task or Passed), it never
        takes an open task off the rail. Only closing it or Remind me does."""
        from taskuary import concierge
        s, settle = settled()
        tids = []
        for n, who in enumerate(('Erin Blake', 'Gail Moreno', 'Paula Vance')):
            t = s.create_task({'Title': f'Ask {n}', 'Kind': 'task', 'Status': 'open'}, 'triage')
            mid = mail(s, f'ask {n}', who=who, email=f'{who.split()[0].lower()}@northwind.example', hours=1 + n, tid=t)
            s.add_route(mid, t, 'route', 1.0, 'triage: task', [], 'triage')
            tids.append(t)
        settle(); s.activate_processing_reads(fixed_now=ago(0), live_state=[]); settle()
        with mock.patch('taskuary.terminal.live_sessions', return_value=[]):
            on = lambda: {i.get('tid') for i in rail(s)} & set(tids)
            first = concierge.surface(s, llm=lambda *a, **k: 'never')
            concierge.surface(s, llm=lambda *a, **k: 'never', from_key=first['item']['key'])      # Next
            k = next(i['key'] for i in rail(s) if i.get('tid') == tids[1])
            funnel.settle(s, k, 'done', 'owner'); funnel.invalidate()                             # read, never closed
            for k in list(s.funnel_states()): s.clear_funnel_state(k)                              # every mark gone
            funnel.invalidate()
            self.assertEqual(on(), set(tids))
            s.update_task(tids[2], {'Status': 'done'}, 'owner'); settle()
            self.assertEqual(on(), set(tids[:2]), 'closing is what takes it off')

    def test_a_task_deleted_takes_the_idea_it_was_made_from_with_it(self):
        """2026-09-29: Not a task deleted a task an Advisor idea had become, and the idea - still open, triaged as a task -
        came back on the rail alone as "asked you", pointing at a task that no longer existed."""
        from taskuary import assistant
        s, settle = settled()
        mid = mail(s, 'Cloud notice: VM series retiring', who='Ray Colton', email='ray@vendor.example', hours=1)
        a = {'mid': mid, 'triage': {'intent': 'task'}}
        i = s.upsert_idea({'key': 'idea:vm-series', 'kind': 'idea', 'text': 'Check which VM series we run.', 'sig': 'x', 'action': a}, ago(0))
        tid = assistant._make_task(s, s.get_idea(i['IdeaId']), a, False, 'owner')['taskId']
        settle(); s.activate_processing_reads(fixed_now=ago(0), live_state=[]); settle()
        self.assertEqual([c.get('tid') for c in rail(s)], [tid])
        s.delete_task(tid); settle()
        self.assertEqual([c['lane'] for c in rail(s) if f"idea:{i['IdeaId']}" in c['member_ids']], [], 'the idea stayed behind as work')
        self.assertNotEqual(s.get_idea(i['IdeaId'])['Status'], 'open')


def test_a_grouped_write_says_the_stamp_it_went_with_and_one_still_open_says_none():
    "A wake-up held while its one transaction was open stayed unstamped in the request's own list after it was stamped, so the page read the rail twice."
    from taskuary import live
    from taskuary.store import MemoryStore
    s = MemoryStore()
    token = live.WROTE.set([])
    try:
        with s.one_write():
            s.create_task({'Title': 'Vendor review', 'Kind': 'general', 'Status': 'open'}, 'owner')
        assert isinstance(live.wrote(), int) and 0 < live.wrote() <= live.seq(), live.WROTE.get()
        live.WROTE.get().clear()
        s.cx.execute('BEGIN')
        try: s._poke('feed-changed')
        finally: s.cx.rollback()
        assert live.WROTE.get() == [None] and live.wrote() is None          # ...a read begun then would not have seen it
    finally: live.WROTE.reset(token)



if __name__ == '__main__': unittest.main()


class AdvisorTaskWearsTheAdvisorMarkTests(unittest.TestCase):
    def test_a_task_the_advisor_raised_is_the_advisors_row_not_your_own_note(self):
        """The owner, 2026-09-28: "advisor should be more prominent" - its task wore the grey person of a note you wrote."""
        s, settle = settled()
        adv = s.create_task({'Title': 'Check the gateway retirement', 'Kind': 'general', 'Status': 'open',
                             'Source': 'assistant', 'SourceRef': 'assistant:idea:7'}, 'assistant')
        mine = s.create_task({'Title': 'Call the landlord', 'Kind': 'general', 'Status': 'open'}, 'owner')
        mail(s, 'lunch on friday', who='Gail Moreno', email='gail@northwind.example', hours=1)
        settle(); s.activate_processing_reads(fixed_now=ago(0), live_state=[]); settle()
        by = {i.get('tid'): i.get('channel') for i in rail(s)}
        self.assertEqual((by.get(adv), by.get(mine)), ('assistant', 'own'))

    def test_a_report_run_that_joins_the_advisors_task_does_not_take_its_mark(self):
        """A later report run about the same failure joined an Advisor's task, and as the newest message it made the
        row a report (the owner, 2026-09-28: "why are these 2 advisor and report same logo on rail?")."""
        s, settle = settled()
        tid = s.create_task({'Title': 'Investigate the export failures', 'Kind': 'coding', 'Status': 'open',
                             'Source': 'assistant', 'SourceRef': 'assistant:idea:9'}, 'assistant')
        s.add_message({'TaskId': tid, 'ExternalId': 'assistant:9', 'ConversationId': 'report:140:idea:x', 'Channel': 'assistant',
                       'SourceName': 'Backend monitor', 'Subject': 'Advisor idea: investigate the export', 'FromName': 'Backend monitor',
                       'SentAt': ago(3), 'BodyText': '.', 'Status': 'routed'})
        s.add_message({'TaskId': tid, 'ExternalId': 'report:4:x', 'ConversationId': 'report:4', 'Channel': 'report',
                       'SourceName': 'Process Error Check', 'Subject': 'Process Error Check - errors found', 'FromName': 'Process Error Check',
                       'SentAt': ago(1), 'BodyText': '.', 'Status': 'filed'})
        mail(s, 'lunch on friday', who='Gail Moreno', email='gail@northwind.example', hours=1)
        settle(); s.activate_processing_reads(fixed_now=ago(0), live_state=[]); settle()
        self.assertEqual([i.get('channel') for i in rail(s) if i.get('tid') == tid], ['assistant'])

    def test_a_chat_ask_keeps_the_chat_mark_when_its_mail_copy_is_newer(self):
        """A chat message, then the platform's "you have a new message" mail about it filed on the same task: the envelope
        drew over a chat ask (the owner, 2026-09-29: "it should be teams logo no email")."""
        s, settle = settled()
        tid = s.create_task({'Title': 'Paula wants her expense status', 'Kind': 'general', 'Status': 'open', 'Source': 'teams'}, 'router')
        s.add_message({'TaskId': tid, 'ExternalId': 'teams:1', 'ConversationId': 'teams:19:chat-paula', 'Channel': 'teams',
                       'SourceName': 'alex@northwind.example', 'Subject': 'Teams chat with Paula Vance', 'FromName': 'Paula Vance',
                       'SentAt': ago(3), 'BodyText': 'What happened to my expense claim?', 'Status': 'routed'})
        s.add_message({'TaskId': tid, 'ExternalId': 'mail:1', 'ConversationId': 'mail-notice-1', 'Channel': 'email',
                       'SourceName': 'alex@northwind.example', 'Subject': 'Paula Vance sent a message', 'FromName': 'Paula Vance in Teams',
                       'SentAt': ago(2), 'BodyText': 'What happened to my expense claim?', 'Status': 'filed'})
        mail(s, 'lunch on friday', who='Gail Moreno', email='gail@northwind.example', hours=1)
        settle(); s.activate_processing_reads(fixed_now=ago(0), live_state=[]); settle()
        self.assertEqual([i.get('channel') for i in rail(s) if i.get('tid') == tid], ['teams'])


def test_a_row_opened_says_what_its_move_wrote_and_one_rail_read_after_that_write_holds_it():
    """The frozen-copy walk, 2026-12-08: every row opened read the rail twice - once for its write's wake-up, and once more for the answer,
    which brought no rail. The answer says the stamp of its own writes (live.wrote), and the page reads for it as for a wake-up (reloadFor): a
    read begun after that write holds it, and nothing is read again."""
    from fastapi.testclient import TestClient
    from taskuary import live, server
    from taskuary.store import MemoryStore
    s = MemoryStore()
    with mock.patch.object(server, 'store', s):
        c = TestClient(server.app)
        tids = [s.create_task({'Title': f'Vendor review {n}', 'Kind': 'general', 'Status': 'open'}, 'owner') for n in range(2)]
        for n, t in enumerate(tids):
            s.add_message({'TaskId': t, 'ExternalId': f'wr{n}', 'Channel': 'email', 'FromName': 'Erin Blake', 'FromEmail': 'erin@northwind.example',
                           'Subject': f'Vendor review {n}', 'BodyText': 'x', 'Status': 'routed'})
        c.get('/api/funnel/pile')
        was = live.seq()
        got = c.post('/api/walk/open', json={'key': f'task:{tids[1]}', 'light': True}).json()
        assert got['pile'] is None and isinstance(got['wrote'], int), {k: got.get(k) for k in ('pile', 'wrote')}
        assert was < got['wrote'] <= live.seq(), 'the stamp of the move\'s own write'
        assert c.get('/api/funnel/pile').json()['live_seq'] >= got['wrote'], 'a read begun after the write holds it'
        s.cx.execute('BEGIN')
        try:
            token = live.WROTE.set([]); s._poke('feed-changed', message_id=1)
            assert live.wrote() is None, 'a write that could not be stamped is never said covered'
        finally: live.WROTE.reset(token); s.cx.rollback()
        assert live.wrote() is None, 'outside a request nothing is said'


def test_a_restart_draws_the_rail_the_last_run_sent_at_once_walks_on_it_and_its_build_wakes_the_page(tmp_path):
    """The frozen-copy walk, 2026-12-08: the first rail of a run was built from nothing, 6-7 s behind the start's other work, and the page
    drew nothing for 11 s; kept, it still took 2.6 s to answer, worked out again behind the start's every other request, and drew Back and
    Next dead. The rail last sent is kept as it was sent: while the start's build runs, the page is answered with it as it is - stamped 0,
    so any wake-up reads again - with the walk on its rows, and that build, done, wakes the page."""
    import threading
    from fastapi.testclient import TestClient
    from taskuary import live, server
    from taskuary.store import SQLiteStore
    db = str(tmp_path / 'taskuary.db')
    with mock.patch('taskuary.terminal.live_sessions', return_value=[]):
        s = SQLiteStore(db)
        for n, who in enumerate(('Erin Blake', 'Gail Moreno')):
            tid = s.create_task({'Title': f'Vendor review {n}', 'Kind': 'general', 'Status': 'open'}, 'owner')
            s.add_message({'TaskId': tid, 'ExternalId': f'kept{n}', 'Channel': 'email', 'FromName': who, 'FromEmail': f'{n}@northwind.example',
                           'Subject': f'Vendor review {n}', 'BodyText': 'Can you look?', 'Status': 'routed'})
        s.reconcile_processing_membership(); funnel.invalidate()
        with mock.patch.object(server, 'store', s): sent = TestClient(server.app).get('/api/funnel/pile?fyi=50').json()
        funnel._write_kept()
        assert len(sent['items']) == 2 and (tmp_path / 'rail.json').exists()
        # ...the app starts again: a new store on the same database, nothing built in this run, and the start's build holding the rail
        s.close(); s = SQLiteStore(db); funnel.invalidate(); funnel._KNOWN.update(store=None, pile=None, full=None)
        answered = {}
        with mock.patch.object(server, 'store', s), mock.patch.object(live, 'emit') as woke,                 mock.patch.object(funnel, 'present', side_effect=AssertionError('the kept rail is worked out again')):
            funnel._LOCK.acquire()
            try:
                t = threading.Thread(target=lambda: answered.update(got=TestClient(server.app).get('/api/funnel/pile?fyi=50').json()), daemon=True)
                t.start(); t.join(20)
                assert 'got' in answered, "the page waited out the start's build"
            finally: funnel._LOCK.release()
            got = answered['got']
            assert [i['key'] for i in got['items']] == [i['key'] for i in sent['items']] and got['live_seq'] == 0
            assert got['walk'] and got['walk']['below'] == sent['walk']['below'], 'Next is lit on the kept rail, on the row it would bring'
            assert not woke.called
        with mock.patch.object(live, 'emit') as woke:
            funnel.pile(s)
            assert [c.args[0] for c in woke.call_args_list] == [live.FEED], 'the build behind the kept rail wakes the page, once'
        s.close()


def test_a_kept_rail_something_came_in_after_is_not_drawn_and_one_read_with_a_task_open_is_kept(tmp_path):
    """The owner, 2026-12-29: the page showed one task, then all of a night's mail at once. The rail kept was the evening's, nearly cleared: nothing
    read it overnight, and a read with a task open kept nothing. Behind what came in, the page says it is loading and draws the list whole."""
    from fastapi.testclient import TestClient
    from taskuary import server
    from taskuary.store import SQLiteStore
    with mock.patch('taskuary.terminal.live_sessions', return_value=[]):
        s = SQLiteStore(str(tmp_path / 'taskuary.db')); tid = s.create_task({'Title': 'Vendor review', 'Kind': 'general', 'Status': 'open'}, 'owner')
        mail = lambda n: s.add_message({'TaskId': tid, 'ExternalId': f'n{n}', 'Channel': 'email', 'FromName': 'Erin Blake', 'FromEmail': 'erin@northwind.example',
                                        'Subject': 'Vendor review', 'BodyText': 'Can you look?', 'Status': 'routed'})
        mail(0); s.reconcile_processing_membership(); funnel.invalidate(); funnel._KEPT.update(file=None, pile=None)
        with mock.patch.object(server, 'store', s): TestClient(server.app).get(f'/api/funnel/pile?fyi=50&current=task:{tid}')
        assert funnel._KEPT['pile'], 'a read with a task open keeps the rail too'
        funnel._write_kept(); funnel.invalidate(); funnel._KNOWN.update(store=None, pile=None, full=None)
        assert len(funnel.kept(s)['items']) == 1
        s._exec("UPDATE message SET CreatedAt='2099-01-01 08:00:00' WHERE MessageId=?", (mail(1),))
        assert funnel.kept(s) is None
        s.close()


def test_a_task_opened_from_search_and_typed_into_stays_and_next_never_takes_a_working_task_off():
    """The owner, live 2026-11-20: Next on a task took the task before it - its agent at work - off the rail. A closed task opened from
    search is opened as any task is; typed into, it is open and on the rail, and Next past it while its agent works leaves it there."""
    from fastapi.testclient import TestClient
    from taskuary import concierge, general, server
    from taskuary.store import MemoryStore
    s = MemoryStore()
    with mock.patch.object(server, 'store', s):
        c = TestClient(server.app)
        for n in range(3):
            t = s.create_task({'Title': f'Vendor review {n}', 'Kind': 'general', 'Status': 'open'}, 'owner')
            s.add_message({'TaskId': t, 'ExternalId': f'sr{n}', 'Channel': 'email', 'FromName': 'Erin Blake', 'FromEmail': 'erin@northwind.example',
                           'Subject': f'Vendor review {n}', 'BodyText': 'x', 'Status': 'routed'})
        concierge.close_task(s, 1, 'owner'); funnel.invalidate()
        c.post('/api/walk/open', json={'key': 'task:1'}); funnel.invalidate()
        general.reopen(s, 1, 'owner'); turnend.start(s, 1); funnel.invalidate()       # his line reopened it; its agent is at work
        try:
            rail = lambda: {i.get('tid'): i.get('lane') for i in c.get('/api/funnel/pile').json()['items']}
            assert rail().get(1) == 'working'
            on = next(i['key'] for i in c.get('/api/funnel/pile').json()['items'] if i.get('tid') == 1)
            went = c.post('/api/walk/next', json={'key': on}).json(); funnel.invalidate()
            # ...Next never READS it (its card came as a closed task's, an FYI): the page takes what a Next reads off the rail at the press
            assert on not in (went.get('read') or []), went.get('read')
            assert rail().get(1) == 'working', rail()                                       # ...moving on never takes live work off
        finally: turnend.unstart(s, 1)
