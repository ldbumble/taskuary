""""Map it out for me - what is the full prompt, by source?" had no answer short of reading the
code that assembles it. These cover the three things that answer it: the prompt map, the AWS
catalog behind the service/operation pickers, and the version the header reports.
"""
import json
import re
import unittest
from pathlib import Path

import taskuary
from fastapi.testclient import TestClient
from taskuary import promptmap, server
from taskuary.store import MemoryStore
from tests.memlines import note

c = TestClient(server.app)


def _loaded():
    s = MemoryStore()
    s.save_doc('soul', 'You work for **Test Owner**.\nSOULMARK', 'owner')
    s.upsert_agent('coding', 'coding', 'cli', '{}')         # the coding profile, found by its kind: CODING.md rides with it
    s.save_doc('coding', '# rules\n- CODINGMARK', 'owner')
    s.save_doc('style', '### Tone\n- STYLEMARK: two sentences, answer first, never a preamble.', 'owner')
    note(s, {'Scope': 'global', 'ScopeKey': None, 'Note': 'NOTEMARK defer to finance',
                  'Source': 'verdict', 'Active': 1, 'CreatedBy': 'owner'})
    tid = s.create_task({'Title': 'the importer crashed', 'Kind': 'coding', 'Source': 'email'}, 'test')
    s.add_message({'TaskId': tid, 'ExternalId': 'p1', 'Channel': 'email', 'Subject': 'importer crashed',
                   'FromName': 'Dana', 'FromEmail': 'dana@vendor.com', 'SourceName': 'me@ours.com',
                   'BodyText': 'traceback (most recent call last) - please fix the export',
                   'SentAt': '2026-08-25 09:00:00', 'Status': 'routed'})
    return s, tid


class PromptMapTests(unittest.TestCase):
    def test_both_prompts_are_shown_and_every_block_names_its_source(self):
        s, _tid = _loaded()
        out = promptmap.render(s)
        for heading in ('1. TRIAGE', '2. THE CODING AGENT'):
            self.assertIn(heading, out)
        # a block with no provenance is the thing this exists to replace
        blocks = out.count('┌─ ')
        self.assertEqual(blocks, out.count('│  source: '))
        self.assertGreater(blocks, 5)
        self.assertIn('characters', out)          # the size of each block, so bloat is visible

    def test_the_real_document_text_is_in_it_attributed_to_the_right_document(self):
        s, _tid = _loaded()
        out = promptmap.render(s)
        # CODING.md no longer rides the seed (2026-11-23); STYLE.md was the reply writer's, and a reply is its task's agent's now (2026-12-10)
        self.assertIn('SOULMARK', out, 'SOUL.md text never appears'); self.assertNotIn('REPLY WRITER', out)
        # the block header naming the doc must come BEFORE its text, or the map attributes wrongly
        self.assertLess(out.index('SOUL.md'), out.index('SOULMARK'))
        self.assertIn('NOTEMARK', out)                       # standing notes are shown too - a general one in the memory in use

    def test_an_empty_machine_says_so_instead_of_raising(self):
        self.assertTrue(promptmap.render(MemoryStore()).strip())


def _has_botocore():
    try:
        import botocore.session          # noqa: F401 - boto3 is an optional extra ([aws])
        return True
    except ImportError:
        return False


class SqlCardWordsTests(unittest.TestCase):
    def test_no_sql_card_tells_the_agent_it_only_reads_where_its_writes_run_at_his_press(self):
        """The owner's live task, 2026-12-08: asked to run a script that creates and backs up a database, the agent answered "I can't ...
        Taskuary's SQL connection only allows reads" - the SQL Server card's own words said "read-only queries", while a write on it is his
        card and his press commits it (databases.kind, server tool_run). A card says what it does."""
        from taskuary import connectorcatalog as cat, databases
        def opened_read_only(t):                      # ...a card whose own connection is opened read-only says so truly (DuckDB's)
            try: return 'read_only' in databases.url_for(t, {'path': 'x.db'})
            except Exception: return False
        said = {x['type']: x.get('desc', '') for x in cat.cards() if x['type'] in databases.SQL and not opened_read_only(x['type'])}
        self.assertIn('mssql', said)
        self.assertEqual({t: d for t, d in said.items() if re.search(r'read[- ]only|only reads|reads only', d, re.I)}, {})


@unittest.skipUnless(_has_botocore(), 'boto3/botocore is an optional extra - not installed here')
class AwsCatalogTests(unittest.TestCase):
    """The service and operation fields were free text with an example in the placeholder, so a
    wrong name was only discovered when a scheduled report failed."""
    def test_services_come_back_without_calling_aws(self):
        d = c.get('/api/aws/catalog').json()
        self.assertIn('s3', d['services'])
        self.assertIn('logs', d['services'])
        self.assertGreater(len(d['services']), 100)

    def test_operations_are_real_boto3_names_with_the_reads_marked(self):
        d = c.get('/api/aws/catalog', params={'service': 's3'}).json()
        self.assertIn('list_buckets', d['operations'])        # snake_case, as run_aws calls it
        self.assertIn('list_buckets', d['read'])
        self.assertIn('delete_bucket', d['operations'])       # offered, but not as a read
        self.assertNotIn('delete_bucket', d['read'])
        self.assertLess(d['operations'].index('list_buckets'),
                        d['operations'].index('delete_bucket'))   # reads sort first

    def test_the_services_this_account_actually_uses_are_flagged(self):
        """A 430-name alphabetical list is a haystack; what discovery found is the short list."""
        server.store.save_source({'Channel': 'aws', 'Address': 's3://some-bucket', 'Active': 1,
                                  'ConfigJson': '{"mode": "report", "region": "us-east-1"}'}, 'test')
        self.assertIn('s3', c.get('/api/aws/catalog').json()['seen'])

    def test_the_discovered_log_groups_and_buckets_come_back_to_be_picked(self):
        """"Don't you have to choose which log?" - yes, and typing "/aws/lambda/whatever" from
        memory is the same trap as typing an operation name: a log group that does not exist
        answers with an empty report rather than an error."""
        for addr in ('logs:///aws/lambda/ingest', 's3://reports-bucket'):
            server.store.save_source({'Channel': 'aws', 'Address': addr, 'Active': 1,
                                      'ConfigJson': '{"mode": "report", "region": "us-east-1"}'}, 'test')
        d = c.get('/api/aws/catalog').json()
        # each entry carries its REGION, because a log group's name means nothing without one -
        # see test_aws_region.py for what a bare name cost
        self.assertIn({'name': '/aws/lambda/ingest', 'region': 'us-east-1'}, d['log_groups'])
        self.assertIn({'name': 'reports-bucket', 'region': 'us-east-1'}, d['buckets'])

    def test_a_bad_service_name_answers_instead_of_exploding(self):
        d = c.get('/api/aws/catalog', params={'service': 'nonsense'}).json()
        self.assertEqual(d['operations'], [])
        self.assertIn('Unknown service', d.get('error', ''))


class VersionTests(unittest.TestCase):
    def test_the_reported_version_is_the_one_pyproject_declares(self):
        """It said 0.2.0 for the whole of 0.2.1 - a second hardcoded copy - and the header's own
        tooltip told the owner to restart, which reloaded the same stale string."""
        want = re.search(r'^version\s*=\s*"([^"]+)"',
                         (Path(__file__).parent.parent / 'pyproject.toml').read_text(encoding='utf-8'),
                         re.M).group(1)
        self.assertTrue(taskuary.__version__.startswith(want),
                        f'{taskuary.__version__} does not match pyproject {want}')
        self.assertEqual(c.get('/api/version').json()['version'], taskuary.__version__)

    def test_no_shipped_doc_advertises_an_older_version(self):
        """It said v0.2.0 through the whole of 0.2.1 - the same second-copy problem as
        __init__.py, in the first thing anybody reads about the project. The README alone was
        guarded, so docs/roadmap.md sat three releases behind at v0.3.2.9 while the README said
        0.3.3.2 (the owner, 2026-09-04: "pypi version is wrong"). Every doc that announces the
        number is checked - the Chinese README went the same way, sitting on v0.3.4.11 through
        three releases because the list here was written before it existed (2026-09-17).
        RELEASING.md and site/COPY.md are left out on purpose: their versions are worked examples,
        not a claim about what is current."""
        root = Path(__file__).parent.parent
        for name in ('README.md', 'README.zh-CN.md', 'docs/roadmap.md'):
            # every component, or 'v0.3.2.1' reads as a stale 'v0.3.2' plus a stray '.1'
            stale = {v for v in re.findall(r'v(\d+(?:\.\d+)+)', (root / name).read_text(encoding='utf-8'))
                     if v != taskuary.__version__}
            self.assertEqual(stale, set(), f'{name} still advertises {stale}; this is {taskuary.__version__}')

    def test_the_demo_does_not_advertise_an_older_version(self):
        """The THIRD hardcoded copy of the number, and the one nobody was watching: taskuary.com/demo
        has no server, so its header reads /api/version out of a recording (website/demo_fixtures.mjs
        freezes a live `--demo` instance into src/demoFixtures.json). The recording is only re-dumped
        when the fixtures change, so the public demo sat on v0.3.3.2 through four releases until the
        owner noticed (2026-09-07: "it still say old version"). Patch the three fields on a release -
        the rest of the recording is a real instance's output and must stay exactly as dumped."""
        fx = json.loads((Path(__file__).parent.parent / 'website' / 'src' / 'demoFixtures.json').read_text(encoding='utf-8'))
        said = {fx['/api/version']['version'], fx['/api/build']['version'], fx['/api/build']['disk_version']}
        self.assertEqual(said, {taskuary.__version__},
                         f'the demo recording advertises {said}; this is {taskuary.__version__}')


if __name__ == '__main__':
    unittest.main()
