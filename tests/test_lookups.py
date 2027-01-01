"""The assistant's look-ups over the whole store: body search, open work, one message, one sender, the docs."""
import json, unittest
from unittest import mock
from taskuary import concierge, ingest, lookups, toolcatalog
import tests.test_assistant_reactions as T
from tests.memlines import note as put_note


def world():
    s = T.store()
    with mock.patch.object(ingest, '_spawn'):
        T.arrive(s, subject='Can you fix the export?', body='The nightly export drops inter-company rows.', llm=T.brain('task', 'coding'))
        T.arrive(s, subject='Quarterly numbers', body='Attached are the figures; the freight line looks off.', who='Gail Moreno',
                 email='gail@northwind.example', hours=3, llm=T.brain('task', 'general'))
    return s

def read(s, kind, **p): return concierge.read_op(s, kind, p)
def trust(s, tid):
    from taskuary import origin, senders
    senders.vouch(s, s.list_messages(tid))


class LookupTests(unittest.TestCase):
    def test_every_new_read_is_offered_and_validated(self):
        b = toolcatalog.block() + toolcatalog.bucket_list('look')    # reachable: the index, then its bucket (2026-09-25)
        for k in lookups.READ:
            self.assertIn(k, b); self.assertTrue(toolcatalog.is_read(k))
        self.assertTrue(toolcatalog.valid('message.read', {}))
        self.assertEqual(toolcatalog.valid('tasks.list', {}), '')

    def test_timeline_search_reaches_the_body_and_prints_the_message_number(self):
        s = world()
        out = read(s, 'timeline.search', contains='freight')
        self.assertIn('Quarterly numbers', out); self.assertRegex(out, r'^m\d+ ')
        self.assertNotIn('export', out)
        self.assertIn('Nothing in the history', read(s, 'timeline.search', contains='zzzz'))

    def test_the_index_follows_edits_and_deletes(self):
        s = world()
        mid = s.message_search(['freight'])[0]
        s._exec('UPDATE message SET BodyText=? WHERE MessageId=?', ('now about pallets', mid))
        self.assertEqual(s.message_search(['freight']), [])
        self.assertEqual(s.message_search(['pallets']), [mid])
        s._exec('DELETE FROM message WHERE MessageId=?', (mid,))
        self.assertEqual(s.message_search(['pallets']), [])

    def test_message_read_opens_one_in_full(self):
        s = world()
        mid = s.message_search(['freight'])[0]
        out = read(s, 'message.read', mid=f'm{mid}')
        self.assertIn('gail@northwind.example', out); self.assertIn('freight line looks off', out)
        self.assertIn('There is no message', read(s, 'message.read', mid='m99999'))

    def test_tasks_list_shows_open_work_and_narrows_by_words(self):
        s = world()
        out = read(s, 'tasks.list')
        self.assertIn('TQ-0001', out); self.assertIn('TQ-0002', out)
        self.assertNotIn('TQ-0001', read(s, 'tasks.list', contains='quarterly'))
        s.update_task(1, {'Status': 'done'}, 't')
        self.assertNotIn('TQ-0001', read(s, 'tasks.list'))
        self.assertIn('TQ-0001', read(s, 'tasks.list', status='done'))

    def test_sender_read_gathers_one_person(self):
        s = world()
        from taskuary import memory
        memory.remember(s, 'She owns the freight budget.', about='gail@northwind.example')
        out = read(s, 'sender.read', who='gail')
        for want in ('Gail Moreno', '1 message', 'Quarterly numbers', 'TQ-0002', 'freight budget'):
            self.assertIn(want, out)
        self.assertIn('Nobody by', read(s, 'sender.read', who='nobody-at-all'))

    def test_docs_search_finds_the_help_pages_and_the_owners_docs(self):
        s = world()
        s.save_doc('COUNSEL.md', '# Counsel\n\n## Tone\n\nKeep replies to two sentences.\n', 't')
        # a passage bears on a question by MEANING (embeddings), never by shared words (2026-10-28)
        from tests import fake_embed
        with fake_embed.meaning({'tone': ['tone should replies', 'Keep replies to two sentences'], 'phone': ['whatsapp']}):
            self.assertIn('your doc COUNSEL.md > Tone', read(s, 'docs.search', query='what tone should replies take'))
            if lookups.SITE_DOCS.is_dir():
                self.assertIn('help/', read(s, 'docs.search', query='connect whatsapp phone'))
        with fake_embed.no_embedder():         # no embedder: a question is found only where it is written whole
            self.assertIn('No passage carries', read(s, 'docs.search', query='zzzqqq'))
            self.assertIn('your doc COUNSEL.md > Tone', read(s, 'docs.search', query='keep replies to two sentences'))
            self.assertIn('No passage carries', read(s, 'docs.search', query='what tone should replies take'))

    def test_the_admin_approval_answer_is_in_the_help(self):
        # the pop-up Assistant troubleshoots a stuck Outlook sign-in from the help page: the error the colleague saw is written there whole
        if not lookups.SITE_DOCS.is_dir(): self.skipTest('no help pages beside this install')
        from tests import fake_embed
        with fake_embed.no_embedder():
            out = read(world(), 'docs.search', query='AADSTS900971')
        self.assertIn('help/connections', out); self.assertIn('A Microsoft 365 admin should review', out); self.assertIn('approval link', out)


class CutTests(unittest.TestCase):
    def test_below_600_collapses_whitespace_and_newlines(self):
        text = "first line\nsecond   line\tthird line"

        self.assertEqual(
            lookups._cut(text, 599),
            "first line second line third line",
        )

    def test_at_600_keeps_own_lines(self):
        text = "first line\nsecond   line\tthird line"

        self.assertEqual(lookups._cut(text, 600), text)

    def test_above_600_keeps_own_lines(self):
        text = "first line\nsecond   line\tthird line"

        self.assertEqual(lookups._cut(text, 601), text)

    def test_exactly_n_characters_is_not_cut(self):
        text = "abcdefghij"

        self.assertEqual(lookups._cut(text, 10), text)

    def test_longer_text_ends_with_marker(self):
        text = "abcdefghijk"

        self.assertEqual(lookups._cut(text, 10), "abcdefghij […]")

    def test_none_gives_empty_string(self):
        self.assertEqual(lookups._cut(None, 100), "")


class AppAtWorkTests(unittest.TestCase):
    """What the agents are doing, what waits on a yes, the calendar, what happened, what failed."""

    def test_agents_now_names_the_task_and_what_the_session_is_asking(self):
        s = world()
        live = [{'taskId': 1, 'agent': 'coding', 'cli': 'claude', 'started': '2026-09-24 09:00', 'phase': 'parked',
                 'line': 'coding asked you: which branch?', 'request': {'text': 'which branch?'}}]
        with mock.patch('taskuary.terminal.live_sessions', return_value=live):
            out = read(s, 'agents.now')
            self.assertIn('TQ-0001', out); self.assertIn('which branch?', out); self.assertIn('claude', out)
        s.start_run(2, 'researcher', 'look into it', 't')
        with mock.patch('taskuary.terminal.live_sessions', return_value=[]):
            self.assertIn('TQ-0002', read(s, 'agents.now'))
            self.assertIn('running in the background', read(s, 'agents.now'))

    def test_approvals_list_shows_drafts_and_proposals(self):
        s = world()
        self.assertIn('Nothing is waiting', read(s, 'approvals.list'))
        trust(s, 1); trust(s, 2)            # ...a card on a task a stranger's words hold is none to press until Trust (origin.hold)
        s.add_review({'TaskId': 2, 'Kind': 'draft_reply', 'Status': 'pending', 'DraftText': 'Thanks, on it.'})
        s.add_review({'TaskId': 1, 'Kind': 'action', 'Status': 'pending', 'DraftText': '{"action": "open_pr"}', 'Reason': 'the fix is ready'})
        out = read(s, 'approvals.list')
        # ...each by what it holds, as its card draws it (card.lines): a draft that answers nobody's message has no Send - its Copy
        self.assertIn('a reply is drafted - Copy - it cannot be sent from here', out); self.assertIn('the fix is ready - Approve does it', out)

    def test_pipe_list_names_everything_on_the_rail_not_only_approvals(self):
        s = world()
        out = read(s, 'pipe.list')
        self.assertIn('Can you fix the export?', out); self.assertIn('Quarterly numbers', out)
        self.assertIn('Nothing is waiting', read(s, 'approvals.list'))     # the approvals read alone says nothing waits

    def test_calendar_read_reads_the_days_asked(self):
        s = world()
        ag = {'events': [{'start': '2026-09-25 10:00', 'end': '2026-09-25 10:30', 'subject': 'Budget review', 'all_day': False,
                          'where': 'Room 2', 'who': ['Erin Blake']}], 'errors': [], 'sources': ['outlook: alex@northwind.example'],
              'start': '2026-09-25T00:00', 'end': '2026-09-26T00:00', 'tz': 'UTC'}
        s.set_setting('calendar_enabled', '1', 't')
        with mock.patch('taskuary.calendar.agenda', return_value=ag) as agenda:
            out = read(s, 'calendar.read', since='tomorrow', until='tomorrow')
        self.assertIn('Budget review', out); self.assertIn('Erin Blake', out)
        self.assertEqual(agenda.call_args.kwargs['end'] - agenda.call_args.kwargs['start'], __import__('datetime').timedelta(days=1))
        s.set_setting('calendar_enabled', '0', 't')
        self.assertIn('switched off', read(s, 'calendar.read'))

    def test_the_owners_sent_mail_is_found_and_said_to_be_theirs(self):
        # read in from Sent as thread context (channels: Status context, Direction out) - no list shows it, so no search found it,
        # and "did I answer the invite?" came back "I could not find any sent messages" (2026-10-26)
        s = world()
        s.add_message({'ExternalId': 'sent:1', 'Channel': 'email', 'FromName': 'Alex Doyle', 'FromEmail': 'alex@northwind.example',
                       'Subject': 'Re: Invite: freight review', 'BodyText': 'Accepted - see you Thursday at two.', 'Status': 'context',
                       'Direction': 'out', 'SentAt': T.ago(2)})
        from tests import fake_embed           # a loose ask is found by meaning (embeddings), never by counting its words (2026-10-28)
        with fake_embed.meaning({'freight': ['freight']}):
            for p in ({'contains': 'Thursday'}, {'contains': 'freight review'}, {'contains': 'invite freight zzzz'}, {}):
                out = read(s, 'timeline.search', **p)
                self.assertIn('you (sent): Re: Invite: freight review', out, p)
        self.assertNotIn('Re: Invite', read(s, 'timeline.search', contains='Quarterly'))
        self.assertNotIn('Re: Invite', ''.join(str(r.get('Subject')) for r in s.feed(days=30)))   # the lists stay as they were

    def test_calendar_read_names_the_calendars_it_read_and_the_ones_it_cannot(self):
        # asked "what calendar did you check?" the answer could only be that the read did not say - and the Gmail card the owner
        # meant, read over IMAP, has no calendar on it at all (2026-10-26)
        s = world(); s.set_setting('calendar_enabled', '1', 't')
        gm = s.get_connector_by_type('gmail')
        s.save_connector({'ConnectorId': gm['ConnectorId'], 'Active': 1, 'ConfigJson': json.dumps({'address': 'alex@northwind.example'})}, 't')
        ag = {'events': [], 'errors': [], 'sources': ['outlook: alex@work.example'], 'start': '2026-10-27T00:00', 'end': '2026-10-28T00:00', 'tz': 'UTC'}
        with mock.patch('taskuary.calendar.agenda', return_value=ag):
            out = read(s, 'calendar.read', since='tomorrow', until='tomorrow')
        self.assertIn('read from outlook: alex@work.example', out)
        self.assertIn('NOT read', out); self.assertIn('gmail: alex@northwind.example', out)
        with mock.patch('taskuary.calendar.agenda', return_value={**ag, 'sources': []}):
            out = read(s, 'calendar.read')
        self.assertIn('No calendar is connected', out); self.assertIn('gmail: alex@northwind.example', out)
        s.save_connector({'ConnectorId': gm['ConnectorId'], 'ConfigJson': json.dumps({'address': 'alex@northwind.example', 'google_refresh_token': 'r'})}, 't')
        with mock.patch('taskuary.calendar.agenda', return_value=ag):
            self.assertNotIn('NOT read', read(s, 'calendar.read'))      # its calendar is read now: nothing left out

    def test_lookup_arguments_do_not_drop_the_assistant_turn(self):
        s = world()
        for kind, days in [('activity.list', 'week'), ('activity.list', 1e9), ('activity.list', -5),
                           ('errors.list', 'week'), ('errors.list', 1e9), ('errors.list', -5)]:
            self.assertIsInstance(read(s, kind, days=days), str)
        self.assertIsInstance(read(s, 'calendar.read', **{'from': '2026-02-30'}), str)

    def test_activity_list_keeps_the_owner_and_the_agents_apart(self):
        s = world()
        s.audit('task', 2, 'close_from_assistant', 'owner')
        s.audit('lore', 5, 'post', 'coding', actor_type='agent')
        out = read(s, 'activity.list')
        self.assertIn('you: 1 x task close from assistant', out); self.assertIn('agents: 1 x lore post', out)
        self.assertNotIn('lore post', read(s, 'activity.list', who='you'))

    def test_errors_list_gathers_every_failure_written_down(self):
        import pathlib, tempfile
        s = world()
        self.assertIn('Nothing is failing', read(s, 'errors.list'))
        rid = s.start_run(1, 'coding', 'fix it', 't')
        s.update_run(rid, {'Status': 'error', 'LastError': 'the checkout is dirty'}, finished=True)
        s.add_report_run(1, {'at': '2099-01-01 00:00:00', 'title': 'Nightly export check', 'failed': True, 'error': 'HTTP 500'})
        # a log of its own: the real one may be held open by the app's logger, and Windows will not let go of it
        with tempfile.TemporaryDirectory() as d:
            log = pathlib.Path(d) / 'taskuary.log'
            log.write_text('2026-09-24 09:00:00 ERROR   taskuary.outbox:193 the send was refused\n', encoding='utf-8')
            with mock.patch.object(lookups, 'log_path', return_value=log): out = read(s, 'errors.list')
        for want in ('AGENT RUNS THAT FAILED', 'the checkout is dirty', 'Nightly export check', 'HTTP 500', 'the send was refused'):
            self.assertIn(want, out)


def test_an_agent_reads_the_apps_log_between_two_times_and_never_a_password(tmp_path):
    """TQ-1761, 2027-01-01: an agent sent to find why Next was slow could not open the log, and asked the owner to cut it up for it."""
    (tmp_path / 'taskuary.2026-09-24_08-30-00_1.log').write_text('2026-09-24 08:39:10 DEBUG server:600 POST /api/walk/next -> 200 (6198ms)\n', encoding='utf-8')
    (tmp_path / 'taskuary.log').write_text('2026-09-24 08:41:00 ERROR outbox:1 refused, password: Hunter2Hunter2\n  the trace under it\n'
                                           '2026-09-24 09:30:00 DEBUG server:600 POST /api/walk/next -> 200 (54ms)\n', encoding='utf-8')
    with mock.patch.object(lookups, 'log_path', return_value=tmp_path / 'taskuary.log'):
        out = lookups.app_log('2026-09-24 08:39', '2026-09-24 08:42')
        assert '6198ms' in out and 'the trace under it' in out and '(54ms)' not in out and 'Hunter2' not in out
        assert lookups.app_log('2026-09-24 08:39', '2026-09-24 10:00', '/api/walk/next').count('ms)') == 2
        assert 'holds no such line' in lookups.app_log('2026-09-24 11:00', '2026-09-24 11:05')
        with mock.patch.object(lookups, 'LOG_SHOWN', 60): assert 'call again with since=2026-09-24 08:39:10' in lookups.app_log('2026-09-24 08:39', '2026-09-24 10:00')


class KeptAndFilteredTests(unittest.TestCase):
    """What is kept about the owner, and the rules that filter their mail."""

    def test_memory_list_shows_what_the_owner_said_and_what_was_learned_said_as_such(self):
        """One memory: what the owner said and the verdicts he confirmed are in use; what is still being learned is said apart."""
        from taskuary import memory
        s = world()
        memory.remember(s, 'Vendor statements are fyi.', 'vendor statements')
        memory.infer(s, 'Maybe spend reports are fyi too.', 'spend reports', ['rv1'])
        put_note(s, {'Scope': 'sender', 'ScopeKey': 'gail@northwind.example', 'Note': 'She owns the freight budget.', 'Source': 'manual', 'Active': 1})
        put_note(s, {'Scope': 'subject', 'ScopeKey': 'weekly spend report', 'Note': '"Weekly spend" - NOT A TASK: filed', 'Source': 'verdict', 'Active': 1})
        memory.migrate(s)
        out = read(s, 'memory.list')
        for want in ('YOUR MEMORY', 'freight budget', 'weekly spend report', 'Vendor statements are fyi', 'STILL BEING LEARNED', 'spend reports are fyi too'):
            self.assertIn(want, out)
        narrow = read(s, 'memory.list', about='freight')
        self.assertIn('freight budget', narrow); self.assertNotIn('weekly spend', narrow)

    def test_rules_list_shows_mutes_and_policies_by_what_they_do(self):
        from taskuary import funnel
        s = world()
        import json      # a mute an older version wrote - nothing writes one now (2026-10-27)
        s.set_setting(funnel.MUTES_KEY, json.dumps([{'sender': 'reports@vendor.example', 'words': ['statement'], 'why': 'finance handles these'}]), 'o')
        for pat in ('alerts@vendor.example', 'alerts@vendor.example'):
            s.save_policy({'Name': f'skip:{pat}', 'Kind': 'sender', 'Pattern': pat, 'Action': 'skip', 'Active': 1}, 't')
        s.save_policy({'Name': 'not-a-task', 'Kind': 'sender_domain', 'Pattern': 'news.example', 'Action': 'ignore', 'Active': 0}, 't')
        out = read(s, 'rules.list')
        for want in ('QUEUE MUTES (1)', 'finance handles these', 'skip (never shown at all): 1', 'alerts@vendor.example', '1 off'):
            self.assertIn(want, out)
        self.assertEqual(out.count('alerts@vendor.example'), 1, 'the same rule twice reads as one')
        self.assertNotIn('news.example', out, 'a rule that is off filters nothing')


if __name__ == '__main__': unittest.main()
