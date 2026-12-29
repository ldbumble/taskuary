"""Template docs, doc-sync automation, and the cloud-AI llm layer - all offline."""
import unittest
from unittest import mock
from taskuary.store import MemoryStore
from taskuary import docsync, llm


class TemplateTests(unittest.TestCase):
    def test_docs_seeded_from_templates(self):
        s = MemoryStore()
        soul, counsel = s.get_doc('soul'), s.get_doc('counsel')
        # the OPEN-SOURCE docs read as a person, not token soup: John Smith is the example.
        # A real owner converts every mention at once - via retoken + the one setting.
        self.assertIn('John Smith', soul); self.assertIn('{{owner_first}}', counsel)
        self.assertEqual(s.owner()['owner'], 'the owner')       # the example is not an identity
        s.set_setting('owner_name', 'Dana Reyes', 'owner')
        s.set_setting('owner_email', 'dana@northwind.example', 'owner')
        from taskuary.store import retoken_doc
        for name in ('soul',):                                   # what _heal_owner_docs does at launch
            s.save_doc(name, retoken_doc(retoken_doc(s.get_doc(name), 'John Smith', 'john.smith@example.com'),
                                         'Dana Reyes', 'dana@northwind.example'), 'test')
        self.assertIn('Dana Reyes', s.doc('soul'))
        self.assertIn('dana@northwind.example', s.doc('soul'))
        self.assertIn('Dana', s.doc('counsel'))                 # {{owner_first}}, in prose
        self.assertNotIn('John', s.doc('soul'))
        self.assertNotIn('{{owner', s.doc('soul'))              # nothing unresolved reaches the AI
        self.assertIn(docsync.CONN_START, soul)
        self.assertTrue(s.get_doc('digest'))

    def test_untouched_template_docs_track_shipped_improvements(self):
        """A doc still marked UpdatedBy='template' was never edited by anyone - it keeps
        tracking the shipped template across releases; the first edit makes it the owner's."""
        import os, tempfile
        from taskuary.store import SQLiteStore
        p = os.path.join(tempfile.mkdtemp(), 't.db')
        s = SQLiteStore(p)
        s._exec("UPDATE doc SET Content='OLD SHIPPED TEXT' WHERE Name='triage'")   # an older release
        s.save_doc('soul', 'my own rules', 'owner')
        s.close()
        s2 = SQLiteStore(p)
        self.assertIn('# How to triage what arrives', s2.get_doc('triage'))  # refreshed
        self.assertEqual(s2.get_doc('soul'), 'my own rules')                       # theirs stays theirs
        s2.close()

    def test_owner_edits_never_overwritten(self):
        s = MemoryStore()
        s.save_doc('soul', 'my own rules', 'owner')
        s2_content = s.get_doc('soul')  # re-init on same db would use INSERT OR IGNORE
        self.assertEqual(s2_content, 'my own rules')

    def test_connectors_seeded(self):
        types = {c['Type'] for c in MemoryStore().list_connectors()}
        self.assertTrue({'outlook', 'teams', 'slack', 'github', 'anthropic', 'openai', 'azure_openai'} <= types)


class LightModelTests(unittest.TestCase):
    def test_the_cli_brain_downshifts_to_the_light_model(self):
        """One brain, two gears: triage/drafts/summaries run the agent's light_model; the main
        model stays reserved for coding sessions (agent_argv, untouched here)."""
        import json
        from unittest import mock
        from taskuary.store import MemoryStore
        s = MemoryStore()
        s.upsert_agent('coding', 'coding', 'cli',
                       json.dumps({'cmd': 'claude', 'model': 'opus', 'light_model': 'haiku'}))
        seen = {}
        def fake_run_cli(prof, prompt, trace, resume=None):
            seen.update(prof); return ('{"intent":"fyi","why":"x"}', None, None)
        with mock.patch('taskuary.agents.run_cli', fake_run_cli):
            out = llm.make_cli_llm(s, 'coding')('sys', 'user')
        self.assertEqual(seen['model'], 'haiku')                  # the cheap gear reads the mail
        self.assertIn('fyi', out)
        # codex has no smaller model on a ChatGPT plan - its light gear is reasoning effort
        s.upsert_agent('codex', 'coding', 'cli',
                       json.dumps({'cmd': 'codex', 'args': ['exec'], 'model': 'gpt-5.6-sol', 'light_model': 'effort:low'}))
        with mock.patch('taskuary.agents.run_cli', fake_run_cli):
            llm.make_cli_llm(s, 'codex')('sys', 'user')
        self.assertEqual(seen['model'], 'gpt-5.6-sol')            # the model is untouched...
        self.assertIn('model_reasoning_effort=low', ' '.join(seen['args']))   # ...the effort drops
        # and the coding session still gets the big one
        from taskuary.terminal import agent_argv
        with mock.patch('taskuary.agents._resolve_cmd', return_value=['claude']):
            self.assertIn('opus', agent_argv(json.loads(s.get_agent('coding')['Config'])))


class DocSyncTests(unittest.TestCase):
    def test_sync_connections_fills_marker_block(self):
        s = MemoryStore()
        gh = next(c for c in s.list_connectors() if c['Type'] == 'github')
        s.save_connector({'ConnectorId': gh['ConnectorId'], 'Active': 1}, 'o')
        s.save_source({'Channel': 'github', 'Address': 'you/repo', 'ConnectorId': gh['ConnectorId'], 'Active': 1}, 'o')
        s.save_source({'Channel': 'report', 'Address': 'Census', 'Active': 1,
                       'ConfigJson': '{"type": "mssql", "title": "Census", "every_minutes": 30}'}, 'o')
        docsync.sync_connections(s)
        soul = s.get_doc('soul')
        self.assertIn('GitHub: you/repo', soul)
        self.assertIn('Report "Census" (mssql, every 30 minutes)', soul)
        # prose outside the markers untouched
        self.assertIn('John Smith', soul)

    def test_every_pollable_connector_reaches_the_block_with_its_sources(self):
        """docsync used to keep its OWN copy of the poller's channel map, frozen at monday.
        A connector added after that lost its sources (trigger/tool/report ones showed a bare
        name) or vanished entirely (feed-only ones like Notion produced no line at all). The
        map is now imported from channels, so this can only rot if the poller itself does."""
        from taskuary.channels import CH2SRC
        self.assertIs(docsync.CH2SRC, CH2SRC)
        s = MemoryStore()
        for t, addr in (('clickup', 'Acme workspace'), ('todoist', 'me@x.com'),
                        ('notion', 'Eng wiki'), ('gitlab', 'gitlab.com'), ('sentry', 'acme')):
            c = s.get_connector_by_type(t)
            s.save_connector({'ConnectorId': c['ConnectorId'], 'Active': 1}, 'o')
            s.save_source({'Channel': t, 'Address': addr, 'ConnectorId': c['ConnectorId'], 'Active': 1}, 'o')
        docsync.sync_connections(s)
        soul = s.get_doc('soul')
        for name, addr in (('ClickUp', 'Acme workspace'), ('Todoist', 'me@x.com'),
                           ('Notion', 'Eng wiki'), ('GitLab', 'gitlab.com'), ('Sentry', 'acme')):
            self.assertIn(f'{name}: {addr}', soul)

    def test_update_repo_map_preserves_notes(self):
        s = MemoryStore()
        docsync.update_repo_map(s, [{'full_name': 'o/one', 'description': 'the app', 'archived': False}])
        s.save_doc('soul', s.get_doc('soul').replace('**o/one**: the app', '**o/one**: MY NOTE'), 'owner')
        docsync.update_repo_map(s, [{'full_name': 'o/one', 'description': 'the app', 'archived': False},
                                    {'full_name': 'o/two', 'description': None, 'archived': True}])
        soul = s.get_doc('soul')
        self.assertIn('MY NOTE', soul)                       # hand edit preserved
        self.assertEqual(soul.count('o/one'), 1)             # no duplicate line
        self.assertIn('**o/two**', soul); self.assertIn('archived - do not touch', soul)

    def test_the_tree_digest_keeps_the_small_folders_that_say_what_a_system_does(self):
        """A README is what somebody meant to build; the tree is what is there. ledger's 518-file
        website/ would bury the 50 sql/ scripts and 27 reports/ that actually name its coverage, so
        the sample strides across the whole sorted tree instead of taking the first N paths."""
        paths = ([f'website/static/page{i}.html' for i in range(518)]
                 + ['node_modules/left-pad/index.js', 'assets/logo.png', 'dist/bundle.min.js']
                 + ['sql/valley_bank_balances.sql', 'scripts/bai_import.py', 'app/routers/ap_invoice.py'])
        digest = docsync._tree_digest(paths)
        self.assertIn('website (518)', digest)
        for real in ('sql/valley_bank_balances.sql', 'scripts/bai_import.py', 'app/routers/ap_invoice.py'):
            self.assertIn(real, digest)                    # the small folders survived the sample
        for noise in ('node_modules', 'logo.png', 'bundle.min.js'):
            self.assertNotIn(noise, digest)                # vendored and generated files say nothing
        self.assertLess(len(digest), 2100)                 # ...and it still fits in a prompt

    def test_an_over_long_blurb_is_cut_at_a_sentence_not_mid_word(self):
        """portal's summary ran past the budget and the map line ended "...Payworth payroll s"."""
        long = ('This is a travel and expense platform for employee submissions and approvals. ' * 12
                + 'It also covers receipt OCR, mileage claims and Payworth payroll syncing.')
        self.assertGreater(len(long), docsync.BLURB_CHARS)
        fitted = docsync._fit(long, docsync.BLURB_CHARS)
        self.assertLessEqual(len(fitted), docsync.BLURB_CHARS)
        self.assertTrue(fitted.endswith('.'), fitted)
        # A full stop past a quarter of the budget wins - that was portal's shape, and cutting on the
        # word left it ending "...approval reminders, and".
        two = ('A travel and expense platform for employee submissions and payroll export. '
               + 'It covers receipts, mileage, lodging and approvals. ' * 10)
        self.assertTrue(docsync._fit(two, 300).endswith('.'))
        # ...but a lone full stop in the first few words does NOT justify throwing the rest away
        early = 'A platform. ' + 'It covers receipts, mileage, lodging, approvals, payroll export, ' * 20
        self.assertGreater(len(docsync._fit(early, 600)), 400)
        self.assertEqual(docsync._fit('Short and whole.', 400), 'Short and whole.')

    def test_the_blurb_is_written_from_the_tree_as_well_as_the_readme(self):
        from unittest import mock
        s = MemoryStore()
        seen = {}
        def llm(system, user, **k):
            seen['system'], seen['user'] = system, user
            return 'Syncs BAI bank files into the ledger. Covers cash balances, AP/AR and payroll feeds.'
        with mock.patch('taskuary.github.readme_text', return_value='# ledger\n\nAn integration platform.'), \
             mock.patch('taskuary.github.repo_tree', return_value=['scripts/bai_import.py', 'sql/cash_balance.sql']):
            docsync.update_repo_map(s, [{'full_name': 'o/fan', 'description': None, 'archived': False}],
                                    tok='t', llm=llm)
        self.assertIn('bai_import.py', seen['user'])       # the tree reached the model
        self.assertIn('An integration platform.', seen['user'])
        self.assertIn('- **o/fan**: Syncs BAI bank files into the ledger.', s.get_doc('soul'))

    def test_a_repo_merely_NAMED_elsewhere_in_soul_still_gets_its_description(self):
        """"Already in the doc" meant anywhere in the doc, so a repo the operator listed in prose -
        or that Taskuary's OWN project block named, written by this very function's last statement -
        could never be given the one line that says what it is. Every repo on the owner's install was
        suppressed that way: triage saw three bare names, could place none of them, and mail about the
        cash dashboard went to the assistant instead of ledger (TQ-0443)."""
        s = MemoryStore()
        s.save_doc('soul', '## Systems and repositories\n- `o/fan`\n\n## Project relationships\n'
                           '- **o/fan** \u2014 repositories: `o/fan`; people: someone\n', 'owner')
        docsync.update_repo_map(s, [{'full_name': 'o/fan', 'description': 'Syncs BAI files from banks.',
                                     'archived': False}])
        soul = s.get_doc('soul')
        self.assertIn('- **o/fan**: Syncs BAI files from banks.', soul)
        self.assertIn(docsync.REPO_MAP_HEADER, soul)
        from taskuary.terminal import repo_map
        self.assertEqual(repo_map(s).get('o/fan'), 'Syncs BAI files from banks.')

    def test_repo_map_summarizes_readme_and_heals_placeholders(self):
        from unittest import mock
        s = MemoryStore()
        # first discovery with no token: placeholder line
        docsync.update_repo_map(s, [{'full_name': 'o/app', 'description': None, 'archived': False}])
        self.assertIn('fill me in', s.get_doc('soul'))
        # re-discovery with a token + AI: README summarized, placeholder healed in place
        with mock.patch('taskuary.github.readme_text', return_value='# App\n\nPayroll importer for the ledger.'):
            docsync.update_repo_map(s, [{'full_name': 'o/app', 'description': None, 'archived': False}],
                                    tok='t', llm=lambda sys_, usr: 'Payroll importer for the ledger.')
        soul = s.get_doc('soul')
        self.assertNotIn('fill me in', soul)
        self.assertIn('**o/app**: Payroll importer for the ledger.', soul)
        self.assertEqual(soul.count('o/app'), 1)


class DigestReportTests(unittest.TestCase):
    def test_an_older_installs_digest_stays_deleted(self):
        """The digest is no longer seeded (the walk opens the day), but an install seeded before that
        has one with an editable prompt, and deleting it is a decision the next launch respects."""
        import json, os, tempfile
        from taskuary.store import SQLiteStore
        from tests.digest_fixture import add_digest
        p = os.path.join(tempfile.mkdtemp(), 'd.db')
        s = SQLiteStore(p)
        digest_of = lambda st: [x for x in st.list_sources(active_only=False)
                                if x['Channel'] == 'report' and json.loads(x['ConfigJson']).get('type') == 'digest']
        self.assertEqual(digest_of(s), [])        # a fresh install: none
        src = add_digest(s)
        cfg = json.loads(src['ConfigJson'])
        self.assertEqual((cfg['type'], cfg['title']), ('digest', 'Morning digest'))
        self.assertIn('TQ-ref', cfg['ai_prompt'])           # the editable ask, on the Reports tab
        s.delete_source(src['SourceId'])
        s.close()
        s2 = SQLiteStore(p)
        self.assertEqual(digest_of(s2), [])
        s2.close()

    def test_an_empty_block_says_so_instead_of_leaving_a_bare_header(self):
        """The reported bug: with no pending reviews at all, 'WAITING ON THE OWNER' was a
        header with nothing under it, so the verdict lines below read as if they belonged to
        it - and the brief announced a pending draft, under a real TQ-ref, for mail the owner
        had already filed as not-our-task."""
        from taskuary.digest import gather
        from taskuary.store import MemoryStore
        s = MemoryStore()
        from taskuary import learning
        from tests.memlines import teacher
        learning.teach(s, 'not_ours', 'msg1', 'Subject: Re: Resident Refund Request - Foote', 'sender', 'tonya@lillington.example',
                          llm=teacher('Mail like "Re: Resident Refund Request - Foote" is other people\'s work - file it'))
        data = gather(s, 3)
        pend = data.split('WAITING ON THE OWNER', 1)[1].split('\n')[1]
        self.assertEqual(pend.strip(), '(none)')
        self.assertNotIn('Resident Refund', data.split('WAITING ON THE OWNER', 1)[1].split('VERDICTS')[0])
        self.assertIn('NOT open work', data)                  # the verdicts block says what it is

    def test_a_pending_review_carries_its_task_title_not_just_a_subject(self):
        """A ref and a mail subject on the same line, with no title between them, let the two
        drift apart - a brief that renames a task is worse than one that skips it."""
        from taskuary.digest import gather
        from taskuary.store import MemoryStore
        s = MemoryStore()
        tid = s.create_task({'Title': 'Add docker support', 'Kind': 'coding'}, 'o')
        mid = s.add_message({'Channel': 'email', 'Subject': 'Re: Resident Refund Request',
                              'FromEmail': 'tonya@lillington.example', 'ExternalId': 'x1'})
        s.add_review({'TaskId': tid, 'MessageId': mid, 'Kind': 'draft_reply', 'DraftText': 'hi', 'Status': 'pending'})
        line = next(l for l in gather(s, 3).split('\n') if l.startswith(f'  TQ-{tid:04d}') and 'draft_reply' in l)
        self.assertIn('Add docker support', line)             # the ref arrives wearing its own title
        self.assertIn('Resident Refund', line)

    def test_digest_report_lands_on_the_timeline_and_keeps_the_doc(self):
        from taskuary.store import MemoryStore
        from taskuary.reports import run_report_source
        s = MemoryStore()
        from tests.digest_fixture import add_digest
        s.create_task({'Title': 'PTO import mapping'}, 'o')
        src = add_digest(s)
        out = run_report_source(s, src, llm=lambda sys_, usr, **kw: '- TQ-0001 is in flight.')
        row = s.get_message(out['message_id'])
        self.assertEqual(row['Channel'], 'report')
        self.assertIn('Morning digest', row['Subject'])
        self.assertIn('TQ-0001 is in flight', row['BodyText'])
        self.assertIn('TQ-0001 is in flight', s.get_doc('digest'))       # one run, two homes
        self.assertIn('morning brief', s.get_doc('digest'))
        # no AI connected: the raw activity files instead of nothing
        s2 = MemoryStore()
        out2 = run_report_source(s2, add_digest(s2), llm=None)
        self.assertIn('OPEN WORK', s2.get_message(out2['message_id'])['BodyText'])


    def test_a_scheduled_report_whose_data_did_not_change_is_not_summarised_again(self):
        """The owner, 2026-11-10: "the ai limits as much as possible to use ai". The run still lands on its schedule, saying why there is no
        new summary (run_report_source marks only a scheduled run; a digest's data carries its own clock, so it is summarised each day)."""
        from taskuary.store import MemoryStore
        from taskuary import reports
        s, asked, rows = MemoryStore(), mock.Mock(return_value='Two invoices are overdue.'), ['invoice,due' + chr(10) + '7,2026-11-01']
        cfg = {'type': 'rest', 'ai_prompt': 'Say what is overdue.'}
        with mock.patch.object(reports, 'executor_for', return_value=lambda c: ('1 row', rows[0])), mock.patch.object(reports, 'gate'),              mock.patch.object(reports, 'resolve_cfg', side_effect=lambda st, c: c), mock.patch.object(reports, 'report_llm', side_effect=lambda st, c, l: l):
            run = lambda: reports.render_report(s, cfg, asked, notes=[], mark='report_read_mark:7')[1]
            assert run().startswith('Two invoices') and run().startswith(reports.UNCHANGED) and asked.call_count == 1
            rows[0] += chr(10) + '8,2026-11-03'                                                                      # a new row
            assert run().startswith('Two invoices') and asked.call_count == 2
            assert reports.render_report(s, cfg, asked, notes=[])[1].startswith('Two invoices') and asked.call_count == 3     # Run now

    def test_a_rerun_whose_rows_changed_is_one_fresh_answer_never_the_old_one_under_a_row_diff(self):
        """His live app, 2026-11-25: an error check re-ran with one run in and one out, and landed as "Since 01:32, 2 entries
        changed; the summary below is the one from 01:32", the changed rows as prose, the old verdict, and a chart of the one
        row left - "separate items, very unclear". Changed rows are answered again; what the answer does not ask for is not drawn."""
        import json
        from taskuary.store import MemoryStore
        from taskuary import artifacts, reports
        js = lambda i, ok, name: json.dumps({'runId': i, 'process': name, 'runtime': 5.36, 'success': ok})
        s, rows = MemoryStore(), [js(41, 0, 'Ledger Export')]
        asked = mock.Mock(side_effect=['Ledger Export failed in run 41.', 'All clear: every run since 01:00 succeeded.'])
        cfg, mark = {'type': 'rest', 'ai_prompt': 'Check the process runs for errors.'}, 'report_read_mark:7'
        with mock.patch.object(reports, 'executor_for', return_value=lambda c: (f'{len(rows)} rows', chr(10).join(rows))), mock.patch.object(reports, 'gate'), \
             mock.patch.object(reports, 'resolve_cfg', side_effect=lambda st, c: c), mock.patch.object(reports, 'report_llm', side_effect=lambda st, c, l: l):
            run = lambda: reports.render_report(s, cfg, asked, notes=[], mark=mark)[1]
            assert run().startswith('Ledger Export failed') and asked.call_count == 1
            rows[:] = [js(42, 1, 'Vendor Sync')]                                           # one run in, one out
            got = run()
            said = got.split(reports.RAW_MARK)[0]
            assert asked.call_count == 2 and said == 'All clear: every run since 01:00 succeeded.'
            assert 'Since ' not in said and 'New:' not in said and 'No longer listed' not in said and 'Ledger Export' not in said
            mid = s.add_message({'Channel': 'report', 'Subject': 'Process check', 'BodyText': got, 'Status': 'feed'})
            artifacts.attach_report_output(s, mid, 'Process check', got)
            assert [a['Name'][-4:] for a in s.list_attachments(mid)] == ['xlsx']           # the rows, and no chart nobody asked for
            assert run().startswith(reports.UNCHANGED) and asked.call_count == 2           # the same rows again: still no call


class LocalAndOpenRouterTests(unittest.TestCase):
    class _R:
        status_code, text = 200, ''
        def json(self): return {'choices': [{'message': {'content': '{"intent":"fyi","why":"x"}'}}]}

    def test_ollama_speaks_openai_surface_without_a_key(self):
        s = MemoryStore()
        ol = next(c for c in s.list_connectors() if c['Type'] == 'ollama')
        s.save_connector({'ConnectorId': ol['ConnectorId'], 'Active': 1, 'ConfigJson': '{"model": "llama3.2"}'}, 'o')
        seen = {}
        def fake_post(url, headers=None, json=None, timeout=None):
            seen.update(url=url, headers=headers, body=json, timeout=timeout); return self._R()
        with mock.patch('taskuary.llm.requests.post', fake_post):
            out = llm.build_llm(s)('sys', 'user')                # picked with NO key saved
        self.assertIn('fyi', out)
        self.assertEqual(seen['url'], 'http://127.0.0.1:11434/v1/chat/completions')
        self.assertNotIn('Authorization', seen['headers'])
        self.assertEqual(seen['body']['model'], 'llama3.2')
        self.assertEqual(seen['timeout'][1], 180)                # room for a cold model load
        # base_url reaches any OpenAI-compatible local server - LM Studio, llama.cpp, vLLM
        s.save_connector({'ConnectorId': ol['ConnectorId'],
                          'ConfigJson': '{"model": "m", "base_url": "http://127.0.0.1:1234/"}'}, 'o')
        with mock.patch('taskuary.llm.requests.post', fake_post): llm.build_llm(s)('sys', 'u')
        self.assertEqual(seen['url'], 'http://127.0.0.1:1234/v1/chat/completions')
        # a model is required - only `ollama list` knows what is installed
        s.save_connector({'ConnectorId': ol['ConnectorId'], 'ConfigJson': '{}'}, 'o')
        with self.assertRaises(RuntimeError): llm.build_llm(s)

    def test_openrouter_is_one_key_over_the_openai_schema(self):
        s = MemoryStore()
        orc = next(c for c in s.list_connectors() if c['Type'] == 'openrouter')
        s.save_connector({'ConnectorId': orc['ConnectorId'], 'Active': 1, 'Secret': 'sk-or-x', 'ConfigJson': '{"model": "x-core"}'}, 'o')
        seen = {}
        def fake_post(url, headers=None, json=None, timeout=None):
            seen.update(url=url, headers=headers, body=json); return self._R()
        with mock.patch('taskuary.llm.requests.post', fake_post):
            llm.build_llm(s)('sys', 'user')
        self.assertEqual(seen['url'], 'https://openrouter.ai/api/v1/chat/completions')
        self.assertEqual(seen['headers']['Authorization'], 'Bearer sk-or-x')
        self.assertEqual(seen['body']['model'], 'x-core')
        # a catalog model rides through as-is, and `triage_ai` can name this brain explicitly
        s.save_connector({'ConnectorId': orc['ConnectorId'], 'ConfigJson': '{"model": "meta-llama/llama-3.3-70b-instruct"}'}, 'o')
        ol = next(c for c in s.list_connectors() if c['Type'] == 'ollama')
        s.save_connector({'ConnectorId': ol['ConnectorId'], 'Active': 1, 'ConfigJson': '{"model": "llama3.2"}'}, 'o')
        s.set_setting('triage_ai', 'connector:openrouter', 'o')
        with mock.patch('taskuary.llm.requests.post', fake_post): llm.build_llm(s)('sys', 'u')
        self.assertEqual(seen['url'], 'https://openrouter.ai/api/v1/chat/completions')
        self.assertEqual(seen['body']['model'], 'meta-llama/llama-3.3-70b-instruct')
        # no key = not a brain (unlike ollama, the router really needs one)
        self.assertRaises(RuntimeError, llm.make_llm, 'openrouter', {}, None)


class LearnTests(unittest.TestCase):
    def test_triage_md_overrides_the_shipped_prompt(self):
        """The classifier's instructions are a DOC now, not python: seeded from the template,
        owner-editable, comments stripped, and a blanked doc falls back to the shipped default."""
        s = MemoryStore()
        self.assertIn('# How to triage what arrives', s.get_doc('triage') or '')
        seen = {}
        def fake(sys_, usr, **kw): seen['sys'] = sys_; return '{"intent":"fyi","why":"x"}'
        s.save_doc('triage', '<!-- how to edit -->\nMY RULES: everything from finance is a task.', 'owner')
        from taskuary.ingest import ingest_message
        ingest_message(s, {'external_id': 'tri-1', 'channel': 'email', 'from_email': 'x@y.co',
                           'subject': 'hm', 'body': 'can you confirm?'}, llm=fake)
        self.assertIn('MY RULES', seen['sys'])
        self.assertNotIn('how to edit', seen['sys'])            # the editing note is for the owner
        self.assertNotIn('# How to triage what arrives', seen['sys'])   # the default stepped aside
        # a blanked doc means the shipped default, never an empty brain
        from taskuary.triage import classify_intent
        classify_intent({'subject': 's', 'body': 'b'}, llm=fake, system='<!-- only a comment -->')
        self.assertIn('# How to triage what arrives', seen['sys'])

    def test_triage_and_ingest_read_the_learned_profile(self):
        from taskuary.triage import classify_intent
        seen = {}
        def fake(sys_, usr, **kw): seen['sys'] = sys_; return '{"intent":"fyi","why":"x"}'
        classify_intent({'subject': 's', 'body': 'b'}, llm=fake, soul='THE SOUL',
                        learned='- Vendor invoices are FYI, never tasks.')
        self.assertIn('Vendor invoices are FYI', seen['sys'])
        self.assertLess(seen['sys'].index('THE SOUL'), seen['sys'].index('Vendor'))   # soul outranks, so it leads
        # and the live path wires the doc in: a promoted line reaches the triage system prompt
        s = MemoryStore()
        from taskuary import memory
        memory.remember(s, 'Vendor invoices are FYI, never tasks.', 'vendor invoices')
        memory.infer(s, 'Spend reports may be FYI too', 'spend reports', ['rv1'])      # ...learned, not confirmed: never read
        from taskuary.ingest import ingest_message
        seen.clear()
        ingest_message(s, {'external_id': 'lrn-1', 'channel': 'email', 'from_email': 'ap@vendor.example',
                           'subject': 'Invoice 42', 'body': 'Attached is the invoice, can you confirm?'}, llm=fake)
        self.assertIn('Vendor invoices are FYI', seen['sys'])
        self.assertNotIn('Spend reports may be FYI', seen['sys'])      # what waits on his word stays home


class GraphCredsTests(unittest.TestCase):
    def test_teams_borrows_outlook_creds(self):
        from taskuary.channels import graph_creds
        s = MemoryStore()
        o = next(c for c in s.list_connectors() if c['Type'] == 'outlook')
        s.save_connector({'ConnectorId': o['ConnectorId'], 'Secret': 'graph-secret',
                          'ConfigJson': '{"tenant_id": "t1", "client_id": "c1"}'}, 'o')
        t = s.get_connector_by_type('teams', with_secret=True)
        cfg, sec, borrowed = graph_creds(s, t)
        self.assertEqual((cfg['tenant_id'], cfg['client_id'], sec, borrowed), ('t1', 'c1', 'graph-secret', True))

    def test_teams_own_creds_win(self):
        from taskuary.channels import graph_creds
        s = MemoryStore()
        o = next(c for c in s.list_connectors() if c['Type'] == 'outlook')
        s.save_connector({'ConnectorId': o['ConnectorId'], 'Secret': 'osec', 'ConfigJson': '{"client_id": "oc"}'}, 'o')
        t = next(c for c in s.list_connectors() if c['Type'] == 'teams')
        s.save_connector({'ConnectorId': t['ConnectorId'], 'Secret': 'tsec', 'ConfigJson': '{"client_id": "tc", "tenant_id": "tt"}'}, 'o')
        cfg, sec, borrowed = graph_creds(s, s.get_connector_by_type('teams', with_secret=True))
        self.assertEqual((cfg['client_id'], sec, borrowed), ('tc', 'tsec', False))

    def test_outlook_never_borrows(self):
        from taskuary.channels import graph_creds
        s = MemoryStore()
        cfg, sec, borrowed = graph_creds(s, s.get_connector_by_type('outlook', with_secret=True))
        self.assertEqual((sec, borrowed), (None, False))


class OutboundMailTests(unittest.TestCase):
    def _sent(self, conv=None, i='sm1'):
        return {'id': i, 'subject': 'RE: Financial Request', 'conversationId': conv,
                'bodyPreview': 'March thru June attached.', 'sentDateTime': '2026-08-17T15:00:00Z'}

    def test_sent_mail_without_chain_is_kept_but_makes_no_work(self):
        """Nobody has a task for it yet - and it is still the record that you answered. It is
        kept as a context row: no task, no timeline row of its own, ready for the thread."""
        from taskuary.channels import ingest_outbound_mail
        s = MemoryStore()
        self.assertEqual(ingest_outbound_mail(s, 'me@x.com', self._sent(conv='c1')), 1)
        self.assertEqual(s.feed(), []); self.assertEqual(s.list_tasks(), [])
        self.assertEqual([m['Status'] for m in s.thread_messages('c1')], ['context'])

    def test_sent_mail_attaches_to_conversation_task(self):
        from taskuary.channels import ingest_outbound_mail
        from taskuary.ingest import ingest_message
        s = MemoryStore()
        out = ingest_message(s, {'external_id': 'in1', 'channel': 'email', 'subject': 'Financial Request',
                                 'body': 'please send March thru June', 'from_email': 'client@y.com',
                                 'conversation_id': 'c9', 'sent_at': '2026-08-17 14:00', 'from_name': 'Client'},
                             llm=lambda a, b: '{"intent": "task", "why": "t"}')
        ingest_outbound_mail(s, 'me@x.com', self._sent(conv='c9', i='sm2'))
        msgs = s.list_messages(out['task_id'])
        self.assertEqual(len(msgs), 2)                       # both sides on the thread
        self.assertEqual({m['FromName'] for m in msgs}, {'Client', 'You'})
        self.assertEqual(len(s.list_tasks()), 1)             # no new task from the reply
        # the reply is IN the chain, not a separate timeline row
        self.assertEqual(len(s.feed()), 1)
        self.assertTrue(any('You replied' in c['Body'] for c in s.list_comments(out['task_id'])))
        # dedup on the next poll
        self.assertEqual(ingest_outbound_mail(s, 'me@x.com', self._sent(conv='c9', i='sm2')), 0)

    def test_full_body_beats_the_255_char_preview(self):
        from taskuary.channels import _body
        long_html = '<html><body>' + ('the actual mail body. ' * 60) + '</body></html>'
        m = {'bodyPreview': 'the actual mail body. ' * 11, 'body': {'contentType': 'html', 'content': long_html}}
        self.assertGreater(len(_body(m)), 1000)                       # not truncated to the preview
        self.assertNotIn('<', _body(m))                               # html stripped
        self.assertEqual(_body({'bodyPreview': 'only a preview'}), 'only a preview')
        self.assertEqual(_body({}), '')

    def test_ai_failure_files_instead_of_task(self):
        from taskuary.ingest import ingest_message
        def boom(a, b): raise RuntimeError('azure 400: max_tokens')
        s = MemoryStore()
        out = ingest_message(s, {'external_id': 'e1', 'channel': 'email', 'subject': 'please fix the report',
                                 'body': 'please fix the report', 'from_email': 'a@b.com', 'sent_at': '2026-08-17 14:00'},
                             llm=boom)
        # PW-036/PW-040: a missing or failed brain is an explicit error with a retry, not a filed fyi
        self.assertEqual((out['status'], out['task_id']), ('error', None))
        self.assertIn('AI triage failed', s.feed()[0]['RouteReason'])


class LlmTests(unittest.TestCase):
    def test_build_llm_none_without_active_key(self):
        self.assertIsNone(llm.build_llm(MemoryStore()))

    def test_build_llm_picks_first_active_with_key(self):
        s = MemoryStore()
        oa = next(c for c in s.list_connectors() if c['Type'] == 'openai')
        s.save_connector({'ConnectorId': oa['ConnectorId'], 'Active': 1, 'Secret': 'sk-x',
                          'ConfigJson': '{"model": "gpt-4o-mini"}'}, 'o')
        fn = llm.build_llm(s)
        self.assertTrue(callable(fn))
        with mock.patch('taskuary.llm.requests.post') as post:
            post.return_value.status_code = 200
            post.return_value.json.return_value = {'choices': [{'message': {'content': '{"intent": "fyi"}'}}]}
            self.assertEqual(fn('sys', 'usr'), '{"intent": "fyi"}')

    def test_azure_tries_v1_then_legacy(self):
        fn = llm.make_llm('azure_openai', {'endpoint': 'https://r.openai.azure.com', 'deployment': 'gpt-5'}, 'k')
        calls = []
        def fake_post(url, headers=None, json=None, timeout=None):
            calls.append((url, [k for k in json if 'tokens' in k][0]))
            r = mock.Mock()
            if '/openai/v1/' in url: r.status_code, r.text = 404, 'not found'
            else: r.status_code = 200; r.json.return_value = {'choices': [{'message': {'content': 'ok'}}]}
            return r
        with mock.patch('taskuary.llm.requests.post', side_effect=fake_post):
            self.assertEqual(fn('s', 'u'), 'ok')
        self.assertIn('/openai/v1/chat/completions', calls[0][0])
        self.assertIn('/openai/deployments/gpt-5/', calls[1][0])
        self.assertIn('api-version=2024-12-01-preview', calls[1][0])
        self.assertEqual(calls[1][1], 'max_completion_tokens')

    def test_azure_token_param_fallback(self):
        fn = llm.make_llm('azure_openai', {'endpoint': 'https://r.openai.azure.com', 'deployment': 'd', 'api_version': '2024-06-01'}, 'k')
        def fake_post(url, headers=None, json=None, timeout=None):
            r = mock.Mock()
            if 'max_completion_tokens' in json:
                r.status_code, r.text = 400, "Unrecognized request argument supplied: max_completion_tokens"
            else:
                r.status_code = 200; r.json.return_value = {'choices': [{'message': {'content': 'ok'}}]}
            return r
        with mock.patch('taskuary.llm.requests.post', side_effect=fake_post):
            self.assertEqual(fn('s', 'u'), 'ok')

    def test_make_llm_validates(self):
        with self.assertRaises(RuntimeError): llm.make_llm('openai', {}, None)
        with self.assertRaises(RuntimeError): llm.make_llm('azure_openai', {}, 'k')


class TransientBrainTests(unittest.TestCase):
    """One Azure endpoint answered 500 from 01:55 to 04:25 on 2026-09-15 and again at 07:28, and
    every caller took the first answer as the verdict: triage filed five messages unjudged, and
    the Morning digest and Process Error Check went out carrying '(AI summary failed:
    azure_openai error 500)' where their summary belonged. A report runs on a clock and gets no
    second chance, so a blip must be ridden out here, where every cloud brain passes."""

    def setUp(self):
        self.slept = []
        p = mock.patch('taskuary.llm.sleep', self.slept.append); p.start(); self.addCleanup(p.stop)
        self.fn = llm.make_llm('azure_openai', {'endpoint': 'https://r.openai.azure.com', 'deployment': 'gpt-5.2-chat',
                                                'api_version': '2024-12-01-preview'}, 'k')

    def replies(self, *codes):
        """One fake answer per call: a status code, or an exception to raise. The last repeats."""
        self.calls = []
        def post(url, headers=None, json=None, timeout=None):
            code = codes[min(len(self.calls), len(codes) - 1)]
            self.calls.append(url)
            if isinstance(code, Exception): raise code
            r = mock.Mock(); r.status_code, r.text, r.headers = code, f'the endpoint said {code}', {}
            if code == 200: r.json.return_value = {'choices': [{'message': {'content': 'ok'}}]}
            return r
        return mock.patch('taskuary.llm.requests.post', side_effect=post)

    def test_a_blip_is_ridden_out_instead_of_reported_as_a_verdict(self):
        with self.replies(500, 500, 200): self.assertEqual(self.fn('s', 'u'), 'ok')
        self.assertEqual(len(self.calls), 3)
        self.assertEqual(self.slept, list(llm.RETRY_WAIT))

    def test_a_dead_endpoint_fails_bounded_and_says_it_tried(self):
        with self.replies(500), self.assertRaises(RuntimeError) as e: self.fn('s', 'u')
        self.assertIn('error 500', str(e.exception))
        self.assertIn(f'after {llm.RETRY_TRIES} tries', str(e.exception))
        self.assertEqual(len(self.calls), llm.RETRY_TRIES, 'bounded - the poll thread waits on this')

    def test_the_requests_own_fault_is_never_retried(self):
        """A 400/401/403 says the body or the key is wrong; sending it again buys nothing."""
        for code in (400, 401, 403):
            with self.replies(code), self.assertRaises(RuntimeError) as e: self.fn('s', 'u')
            self.assertEqual(len(self.calls), 1, f'{code} is not transient')
            self.assertNotIn('tries', str(e.exception))
        self.assertEqual(self.slept, [])

    def test_a_dropped_connection_is_the_same_kind_of_blip(self):
        import requests as rq
        with self.replies(rq.ConnectionError('connection reset'), 200): self.assertEqual(self.fn('s', 'u'), 'ok')
        self.assertEqual(len(self.calls), 2)

    def test_a_connection_that_never_comes_back_still_raises_its_own_error(self):
        import requests as rq
        with self.replies(rq.ConnectionError('connection reset')), self.assertRaises(rq.ConnectionError): self.fn('s', 'u')
        self.assertEqual(len(self.calls), llm.RETRY_TRIES)

    def test_a_slow_answer_is_waited_for_once_not_three_times(self):
        """A reasoning deployment took past 60s on a report's prompt: the read timed out, was sent twice more, and the report failed
        three minutes later on "Read timed out. (read timeout=60)" (2026-10-16). It gets longer to answer - and one try, since
        asking again only queues the same slow work."""
        import requests as rq
        seen = []
        def post(url, headers=None, json=None, timeout=None):
            seen.append(timeout); raise rq.ReadTimeout('read timed out')
        with mock.patch('taskuary.llm.requests.post', side_effect=post), self.assertRaises(rq.ReadTimeout): self.fn('s', 'u')
        self.assertEqual(seen, [(llm.CONNECT_TIMEOUT, llm.READ_TIMEOUT)])
        self.assertGreaterEqual(llm.READ_TIMEOUT, 180)

    def test_a_hung_triage_call_is_asked_again_and_a_gateway_or_local_model_is_not(self):
        """Eleven triage calls in one day sat out the whole 180 s and failed, where a good one answers in 8 (2026-12-29)."""
        import requests as rq
        from taskuary import ingest
        local = llm.make_llm('ollama', {'model': 'qwen3'}, '')
        for brain, want in ((self.fn, [ingest.TRIAGE_HUNG, llm.READ_TIMEOUT]), (local, [llm.READ_TIMEOUT]),
                            (llm.make_llm('hipaa_ai', {'base_url': 'https://ai.northwind.example', 'model': 'hipaa-ai'}, 'k'), [llm.READ_TIMEOUT])):
            seen = []
            def post(url, headers=None, json=None, timeout=None): seen.append(timeout[1]); raise rq.ReadTimeout('read timed out')
            with mock.patch('taskuary.llm.requests.post', side_effect=post), llm.asking_again(ingest.TRIAGE_HUNG), self.assertRaises(rq.ReadTimeout): brain('s', 'u')
            self.assertEqual(seen, want)
        with self.replies(rq.ReadTimeout('hung'), 200), llm.asking_again(ingest.TRIAGE_HUNG): self.assertEqual(self.fn('s', 'u'), 'ok')

    def test_gateway_does_not_resubmit_when_the_provider_may_already_be_billing(self):
        import requests
        brain = llm.make_llm('hipaa_ai', {'base_url': 'https://ai.northwind.example', 'model': 'hipaa-ai'}, 'k')
        for error in (requests.ReadTimeout(), requests.ConnectionError('lost response'), 504):
            with self.subTest(error=error), self.replies(error), self.assertRaises((requests.RequestException, RuntimeError)):
                brain('s', 'u')
            self.assertEqual(len(self.calls), 1)
        for failure in (requests.ConnectTimeout(), 429, 503):
            with self.subTest(failure=failure), self.replies(failure, 200):
                self.assertEqual(brain('s', 'u'), 'ok')
                self.assertEqual(len(self.calls), 2)

    def test_gateway_does_not_retry_a_spent_budget_even_when_status_is_retryable(self):
        brain = llm.make_llm('hipaa_ai', {'base_url': 'https://ai.northwind.example', 'model': 'hipaa-ai'}, 'k')
        r = mock.Mock(status_code=429, text='{"error":{"type":"budget_exceeded"}}', headers={})
        with mock.patch('taskuary.llm.requests.post', return_value=r) as post, self.assertRaises(llm.BudgetSpent):
            brain('s', 'u')
        self.assertEqual(post.call_count, 1)

    def test_gateway_format_retry_is_counted_as_another_attempt_of_one_request(self):
        brain = llm.make_llm('hipaa_ai', {'base_url': 'https://ai.northwind.example', 'model': 'hipaa-ai'}, 'k')
        first = mock.Mock(status_code=400, text='unrecognized max_completion_tokens', headers={})
        second = mock.Mock(status_code=200, text='', headers={})
        second.json.return_value = {'choices': [{'message': {'content': 'ok'}}]}
        with mock.patch('taskuary.llm.requests.post', side_effect=[first, second]) as post:
            self.assertEqual(brain('s', 'u'), 'ok')
        self.assertEqual([c.kwargs['headers']['User-Agent'] for c in post.call_args_list],
                         ['Taskuary/1 (other; primary)', 'Taskuary/1 (other; retry)'])

    def test_the_endpoint_says_when_to_come_back(self):
        """A 429 always carries Retry-After - honour it over our own spacing, but never sleep a
        poll thread for the length of an outage."""
        calls = []
        def post(url, headers=None, json=None, timeout=None):
            calls.append(url)
            r = mock.Mock(); r.status_code, r.text = 429, 'too many requests'
            r.headers = {'Retry-After': '3' if len(calls) == 1 else '9999'}
            if len(calls) > 2: r.status_code = 200; r.json.return_value = {'choices': [{'message': {'content': 'ok'}}]}
            return r
        with mock.patch('taskuary.llm.requests.post', side_effect=post): self.assertEqual(self.fn('s', 'u'), 'ok')
        self.assertEqual(self.slept, [3, llm.RETRY_WAIT_MAX])

    def test_the_url_and_token_param_walks_still_work(self):
        """The retry sits inside the compat grid - it must not swallow either fallback."""
        calls = []
        def post(url, headers=None, json=None, timeout=None):
            calls.append(url); r = mock.Mock(); r.headers = {}
            if 'max_completion_tokens' in json: r.status_code, r.text = 400, 'Unrecognized request argument supplied: max_completion_tokens'
            else: r.status_code = 200; r.json.return_value = {'choices': [{'message': {'content': 'ok'}}]}
            return r
        with mock.patch('taskuary.llm.requests.post', side_effect=post): self.assertEqual(self.fn('s', 'u'), 'ok')
        self.assertEqual(len(calls), 2); self.assertEqual(self.slept, [])


if __name__ == '__main__':
    unittest.main()
