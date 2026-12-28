"""An agent never sends from /api/tools/run (the owner, 2026-10-25: "never send without approval"). Every card starts at FULL
(scopes.FULL), so an agent holding the token could post to LinkedIn, send an invoice or place an order with no press. Now a call
that reaches a person waits as a proposal on the agent's own task; the owner's press runs it. The owner's own calls are unchanged.
"""
import json, unittest
import pytest
from taskuary import card
from unittest import mock
from fastapi.testclient import TestClient
from taskuary import browserview, config, guard, proposals, scopes, server, verdicts
from taskuary.reports import REGISTRY

c = TestClient(server.app)
SRV = config.load()['server']


def agent(tid=None):
    "A session's headers: the agent token and the proof of the task it is on - one that names no task in its body proves a task of its own."
    return {'X-Taskuary-Token': SRV['agent_token'], guard.TASK_HDR: guard.task_proof(SRV, tid or 999996)}


def owner(): return {'X-Taskuary-Token': SRV.get('token') or ''}


class AgentSendsWaitForThePress(unittest.TestCase):
    def setUp(self):
        s = server.store
        self.tid = s.create_task({'Title': 'Announce the Northwind launch', 'Kind': 'general', 'Status': 'open'}, 'owner')
        self.card = s.get_connector_by_type('linkedin')
        s.save_connector({'ConnectorId': self.card['ConnectorId'], 'Active': 1, 'Roles': 'tool'}, 'test')
        self.ran = []
        self.patch = mock.patch.dict(REGISTRY, {'linkedin_post': lambda cfg: self.ran.append(cfg) or ('posted', 'urn:li:share:1')})
        self.patch.start()

    def tearDown(self):
        self.patch.stop()
        server.store.save_connector({'ConnectorId': self.card['ConnectorId'], 'Active': 0}, 'test')

    def test_an_agents_post_on_a_full_card_is_queued_and_never_runs(self):
        self.assertEqual(scopes.scope_of(server.store.get_connector(self.card['ConnectorId'])), 'admin')
        r = c.post('/api/tools/run', headers=agent(self.tid),
                   json={'type': 'linkedin_post', 'text': 'We shipped.', 'task_id': self.tid, 'why': 'Alex asked for a launch post'})
        self.assertEqual(r.status_code, 202, r.text)
        j = r.json()
        self.assertIn('waits for his press', j['not_done']); self.assertNotIn('done', j)
        self.assertEqual(self.ran, [])                                   # the upstream was never called
        rv = server.store.get_review(j['review'])
        self.assertEqual((rv['TaskId'], rv['Kind'], rv['Status']), (self.tid, 'action', 'pending'))
        p = json.loads(rv['DraftText'])
        self.assertEqual((p['action'], p['type'], p['text'], p['connector_id']), ('run_tool', 'linkedin_post', 'We shipped.', self.card['ConnectorId']))
        self.assertNotIn('task_id', p)
        # ...and the owner's press is what runs it
        proposals.execute(server.store, rv, 'owner')
        self.assertEqual(len(self.ran), 1)

    def test_a_post_its_agent_asks_for_from_its_shell_while_at_work_waits_at_its_card_for_his_press(self):
        """The design review, 2026-12-01: every card-raising call holds at its card - a call the agent makes from its own shell (curl to this
        route) answered at once "waiting on the owner's press", and the agent went on under a card that waited. Its agent at work in its turn
        waits on the call until he settles the card, and what came of it is the answer."""
        import threading
        from types import SimpleNamespace
        from taskuary import agenttools, presswait
        got = {}
        with mock.patch.object(agenttools, 'holder', return_value=SimpleNamespace(alive=True)):
            th = threading.Thread(target=lambda: got.update(r=c.post('/api/tools/run', headers=agent(self.tid), json={
                'type': 'linkedin_post', 'text': 'We shipped.', 'task_id': self.tid, 'why': 'Alex asked for a launch post'})), daemon=True); th.start()
            from tests.waiting import until
            # ...his press comes once the call is held at its card, as in the app: a slow first request on a CI box is no press before the hold
            until(lambda: presswait.holding(at=(server.store, self.tid)) or not th.is_alive(), 30)
            self.assertTrue(th.is_alive(), f"the call answered before his press: {got.get('r') and got['r'].text}")
            self.assertTrue(presswait.holding(at=(server.store, self.tid)), 'the call was never held at its card')
            [rv] = server.store._rows("SELECT * FROM review WHERE TaskId=? AND Status='pending'", (self.tid,))
            from taskuary import verdicts
            self.assertTrue(verdicts.decide(server.store, rv, 'reject')['ok'])
            th.join(10)
        self.assertFalse(th.is_alive()); j = got['r'].json()
        self.assertEqual((got['r'].status_code, j['review']), (200, rv['ReviewId'])); self.assertIn('turned it down', j['not_done'])
        self.assertEqual(self.ran, [])

    def test_the_owner_still_runs_it_directly(self):
        r = c.post('/api/tools/run', headers=owner(), json={'type': 'linkedin_post', 'text': 'We shipped.'})
        self.assertTrue(r.json()['ok'], r.text); self.assertEqual(len(self.ran), 1)

    def test_a_read_whose_executor_answers_rows_and_columns_gives_the_agent_its_data(self):
        """Walk 22, 2026-11-25: an agent's read of linkedin_me - an executor that answers {rows, columns} - came back headline "rows", output
        "columns": the dict unpacked as a pair. Every reader of an executor reads either shape (reports.pair)."""
        me = lambda cfg: {'rows': [{'name': 'Alex Doyle', 'followers': 312}], 'columns': ['name', 'followers']}
        with mock.patch.dict(REGISTRY, {'linkedin_me': me}):
            r = c.post('/api/tools/run', headers=agent(self.tid), json={'task_id': self.tid, 'type': 'linkedin_me'}).json()
        self.assertTrue(r['ok'], r); self.assertEqual(r['headline'], '1 row'); self.assertIn('Alex Doyle', r['output']); self.assertIn('312', r['output'])

    def test_no_task_named_is_a_refusal_that_says_how(self):
        r = c.post('/api/tools/run', headers=agent(), json={'type': 'linkedin_post', 'text': 'hi'})
        self.assertEqual(r.status_code, 422); self.assertIn('task_id', r.json()['detail']); self.assertEqual(self.ran, [])

    def test_a_neighbours_task_is_refused(self):
        other = server.store.create_task({'Title': 'Another job', 'Status': 'open'}, 'owner')
        r = c.post('/api/tools/run', headers=agent(self.tid), json={'type': 'linkedin_post', 'text': 'hi', 'task_id': other})
        self.assertEqual(r.status_code, 403); self.assertEqual(self.ran, [])

    def test_an_agent_cannot_smuggle_a_workflow_resume_onto_its_proposal(self):
        r = c.post('/api/tools/run', headers=agent(self.tid),
                   json={'type': 'linkedin_post', 'text': 'x', 'task_id': self.tid, 'flow_run': {'run': 1}, 'closeout': True})
        p = json.loads(server.store.get_review(r.json()['review'])['DraftText'])
        self.assertNotIn('flow_run', p); self.assertNotIn('closeout', p)


class ARedditPostFromItsInboxCard(unittest.TestCase):
    """The Reddit card reads an inbox and now posts: as it is seeded (no role set by hand) an agent's post waits for the press, the press
    posts on the card's own sign-in, and Reddit's link is what the card keeps. Reddit's HTTP is stubbed."""
    def setUp(self):
        from taskuary import net
        net._TOKENS.clear()
        s = server.store
        self.tid = s.create_task({'Title': 'Share the payroll write-up', 'Kind': 'general', 'Status': 'open'}, 'owner')
        self.card = s.get_connector_by_type('reddit')
        s.save_connector({'ConnectorId': self.card['ConnectorId'], 'Active': 1, 'Secret': 'pw',
                          'ConfigJson': json.dumps({'client_id': 'cid', 'client_secret': 'cs', 'username': 'alexdoyle'})}, 'test')

    def tearDown(self): server.store.save_connector({'ConnectorId': self.card['ConnectorId'], 'Active': 0}, 'test')

    def test_proposed_then_posted_on_the_press_with_its_link(self):
        from tests.test_social import RedditNet
        from taskuary import inboxes
        r = c.post('/api/tools/run', headers=agent(self.tid), json={'type': 'reddit_post', 'task_id': self.tid, 'subreddit': 'smallbusiness',
                   'title': 'How we moved payroll', 'text': 'Three things we learned.', 'why': 'Alex asked to share it'})
        self.assertEqual(r.status_code, 202, r.text)
        rv = server.store.get_review(r.json()['review'])
        rd = RedditNet()
        with mock.patch.object(inboxes.requests, 'request', rd.request): out = proposals.execute(server.store, rv, 'owner')
        self.assertEqual(rd.submitted()[0]['data']['sr'], 'smallbusiness')
        self.assertEqual(out['url'], RedditNet.OK['json']['data']['url'])

    def test_a_post_its_service_named_no_id_or_link_for_is_said_unconfirmed(self):
        "Reddit answered 200 with nothing of the post in it: what came of the press says it is not confirmed, never posted with a link."
        from tests.test_social import RedditNet
        from taskuary import inboxes
        r = c.post('/api/tools/run', headers=agent(self.tid), json={'type': 'reddit_post', 'task_id': self.tid, 'subreddit': 'smallbusiness',
                   'title': 'How we moved payroll', 'text': 'Three things we learned.', 'why': 'Alex asked to share it'})
        with mock.patch.object(inboxes.requests, 'request', RedditNet({'json': {'errors': [], 'data': {}}}).request):
            out = proposals.execute(server.store, server.store.get_review(r.json()['review']), 'owner')
        self.assertNotIn('url', out)
        self.assertIn('that it went is not confirmed', verdicts.in_words(out))

    def test_a_refused_press_raises_and_posts_nothing(self):
        from tests.test_social import RedditNet
        from taskuary import inboxes
        r = c.post('/api/tools/run', headers=agent(self.tid), json={'type': 'reddit_post', 'task_id': self.tid, 'subreddit': 'smallbusiness',
                   'title': 'T', 'text': 'x', 'why': 'w'})
        rd = RedditNet({'json': {'errors': [['SUBMIT_VALIDATION_FLAIR_REQUIRED', 'Your post must contain post flair.', 'flair']]}}, [{'id': 'f1', 'text': 'Question'}])
        with mock.patch.object(inboxes.requests, 'request', rd.request), self.assertRaises(RuntimeError) as e:
            proposals.execute(server.store, server.store.get_review(r.json()['review']), 'owner')
        self.assertIn('flair - one of: Question', str(e.exception))


def test_a_system_write_is_told_as_what_the_system_answered():
    "A run_system write pressed: its agent hears the record the system handed back, never only how many rows came."
    out = proposals._ran({'rows': [{'id': 'C-12', 'stage': 'won', 'changed': True}], 'columns': ['id', 'stage', 'changed']}, True)
    told = verdicts.in_words(out)
    assert 'id C-12; stage won' in told, told


class AnAwsCallIsWhatItsOperationIs(unittest.TestCase):
    """Security round 5 (C5): the AWS card's any-operation executor was classed a read whole, so an agent's SES send, EC2 terminate or
    presigned upload link ran with no press. Its read is what only looks, by the operation; anything else is his card (locked rule 9)."""
    def setUp(self):
        from taskuary import aws
        s = server.store
        self.tid = s.create_task({'Title': 'Tidy the Northwind AWS account', 'Kind': 'general', 'Status': 'open'}, 'owner')
        self.card = s.get_connector_by_type('aws')
        s.save_connector({'ConnectorId': self.card['ConnectorId'], 'Active': 1, 'Roles': 'report,tool'}, 'test')
        self.calls = calls = []

        class Client:
            def __getattr__(self, op): return lambda **kw: calls.append((op, kw)) or {'Things': [{'id': 1}]}
        self.patch = mock.patch.object(aws, 'client', lambda cfg, service, region=None: Client())
        self.patch.start()

    def tearDown(self):
        self.patch.stop()
        server.store.save_connector({'ConnectorId': self.card['ConnectorId'], 'Active': 0}, 'test')

    def _call(self, who, **body): return c.post('/api/tools/run', headers=who, json={'type': 'aws', 'task_id': self.tid, 'why': 'w', **body})

    def test_an_agents_read_runs_and_anything_else_waits_for_his_press(self):
        r = self._call(agent(self.tid), service='ec2', operation='describe_instances')
        self.assertTrue(r.json().get('ok'), r.text); self.assertEqual([o for o, _ in self.calls], ['describe_instances'])
        for service, op, params in (('ses', 'send_email', {'Source': 'alex@northwind.example'}), ('ec2', 'terminate_instances', {'InstanceIds': ['i-1']}),
                                    ('s3', 'generate_presigned_url', {'ClientMethod': 'put_object', 'Params': {'Bucket': 'b', 'Key': 'k'}}),
                                    ('s3', 'generate_presigned_post', {'Bucket': 'b', 'Key': 'k'})):
            del self.calls[:]
            r = self._call(agent(self.tid), service=service, operation=op, params=params)
            self.assertEqual(r.status_code, 202, (op, r.text)); self.assertTrue(r.json().get('not_done'))
            self.assertEqual(self.calls, [], op)                           # nothing ran before the press
        proposals.execute(server.store, server.store.get_review(r.json()['review']), 'owner')
        self.assertEqual([o for o, _ in self.calls], ['generate_presigned_post'])        # ...and his press runs exactly that
        # ...and its card says what runs, never "read"
        words = proposals.tool_words(server.store, {'type': 'aws', 'service': 'ec2', 'operation': 'terminate_instances', 'params': {'InstanceIds': ['i-1']}})
        self.assertTrue(words.startswith('run ec2 terminate_instances'), words)

    def test_a_link_to_get_an_object_is_a_read(self):
        r = self._call(agent(self.tid), service='s3', operation='generate_presigned_url', params={'ClientMethod': 'get_object', 'Params': {'Bucket': 'b', 'Key': 'k'}})
        self.assertTrue(r.json().get('ok'), r.text)

    def test_the_executor_itself_only_reads_unpressed(self):
        from taskuary import aws
        with self.assertRaises(PermissionError): aws.run_aws({'service': 'ec2', 'operation': 'terminate_instances', 'params': {'InstanceIds': ['i-1']}})
        self.assertEqual(self.calls, [])
        self.assertFalse(aws.is_read({'service': 'ec2'})); self.assertFalse(aws.is_read({'operation': 'generate_presigned_url', 'params': 'x'}))

    def test_a_query_started_is_what_its_statement_is(self):
        "The permission audit, 2026-12-06: a Logs Insights query and an Athena SELECT waited as cards - reads named outside list/describe/get."
        from taskuary import aws, scopes
        q = lambda op, **p: {'service': 'x', 'operation': op, 'params': p}
        for c in (q('start_query', logGroupName='/app/ledger', queryString='fields @message | limit 20'),
                  q('start_query_execution', QueryString='SELECT count(*) FROM rows'), q('start_query_execution', QueryString='SHOW TABLES'),
                  q('execute_statement', Sql='select 1'), q('execute_statement', Statement='SELECT * FROM "rows" WHERE id = 4')):
            self.assertTrue(aws.is_read(c), c); self.assertEqual(scopes.reaches('aws', c), '', c)
        for c in (q('start_query_execution', QueryString='DROP TABLE rows'), q('start_query_execution'), q('execute_statement', Sql='DELETE FROM rows WHERE id=1'),
                  q('execute_statement', Statement='UPDATE "rows" SET paid = 1'), q('start_instances'), q('download_file', Bucket='b', Key='k', Filename='x'),
                  {'operation': 'start_query_execution', 'params': 'x'}):
            self.assertFalse(aws.is_read(c), c); self.assertTrue(scopes.reaches('aws', c), c)

    def test_what_aws_marks_sensitive_never_leaves_the_call(self):
        """The owner, 2026-12-06: "wall them off - read AWS's own API model's sensitive mark, never a name list". A `get_...` ran as a read and
        handed the agent a stored secret, a decrypted parameter, a temporary sign-in's keys. The value AWS's model marks is kept back; the
        rest of the answer reads as before."""
        import pytest
        bs = pytest.importorskip('botocore.session')
        from botocore import xform_name
        from taskuary import aws
        answers = {('secretsmanager', 'GetSecretValue'): {'Name': 'ledger/db', 'SecretString': 'hunter2', 'VersionId': 'v1'},
                   ('sts', 'GetSessionToken'): {'Credentials': {'AccessKeyId': 'AKIAEXAMPLE', 'SecretAccessKey': 'abc/secret', 'SessionToken': 'tok'}},
                   ('ssm', 'GetParameter'): {'Parameter': {'Name': '/ledger/key', 'Value': 'hunter2', 'Type': 'SecureString'}},
                   ('lambda', 'ListFunctions'): {'Functions': [{'FunctionName': 'totals', 'Runtime': 'python3.12', 'Environment': {'Variables': {'DB_PASSWORD': 'hunter2'}}}]},
                   ('secretsmanager', 'ListSecrets'): {'SecretList': [{'Name': 'ledger/db', 'Description': 'the ledger database'}]},
                   ('ec2', 'DescribeInstances'): {'Reservations': [{'Instances': [{'InstanceId': 'i-1'}]}]}}
        for (service, api), answer in answers.items():
            model = bs.get_session().get_service_model(service)
            class Client:
                meta = mock.Mock(service_model=model, method_to_api_mapping={xform_name(n): n for n in model.operation_names})
            setattr(Client, xform_name(api), lambda self, _a=answer, **kw: dict(_a))
            with mock.patch.object(aws, 'client', lambda cfg, svc, region=None: Client()):
                _, body = aws.run_aws({'service': service, 'operation': xform_name(api)})
            for secret in ('hunter2', 'abc/secret'): self.assertNotIn(secret, body, api)
            for plain in ('ledger/db', '/ledger/key', 'totals', 'python3.12', 'the ledger database', 'i-1'):
                self.assertEqual(plain in body, plain in json.dumps(answer), (api, plain))
        self.assertIn('kept back', aws.KEPT)
        self.assertEqual(aws.unmarked({'a': 1}, None), {'a': 1})

    def test_the_owner_still_runs_a_write_directly(self):
        r = self._call(owner(), service='ec2', operation='start_instances', params={'InstanceIds': ['i-1']})
        self.assertTrue(r.json().get('ok'), r.text); self.assertEqual([o for o, _ in self.calls], ['start_instances'])


class AnAzureCallIsWhatItsMethodIs(unittest.TestCase):
    """The real loop: an agent on a task to fix two alerts found the Azure card could only GET, wrote a script nobody could run and ended with
    no card raised - a connection at full Authority with no write he could press. The ARM tool takes any method by the road the AWS card
    rides: a GET reads, anything else is his card (locked rule 9), and his press runs exactly that."""
    PATH = '/subscriptions/s1/resourceGroups/portal/providers/Microsoft.Insights/metricAlerts/cpu-high'
    def setUp(self):
        from taskuary import azure
        s = server.store
        self.tid = s.create_task({'Title': 'Fix the Northwind portal alerts', 'Kind': 'general', 'Status': 'open'}, 'owner')
        self.card = s.get_connector_by_type('azure')
        s.save_connector({'ConnectorId': self.card['ConnectorId'], 'Active': 1, 'Roles': 'report,tool'}, 'test')
        self.calls = calls = []

        def send(method, url, tok, **kw):
            calls.append((method, url, kw.get('json')))
            return mock.Mock(status_code=200, content=b'{}', json=lambda: {'name': 'cpu-high', 'properties': {'enabled': True}})
        self.patches = [mock.patch.object(azure, '_send', send), mock.patch.object(azure, 'token', lambda cfg, scope: 'tok')]
        for p in self.patches: p.start()

    def tearDown(self):
        for p in self.patches: p.stop()
        server.store.save_connector({'ConnectorId': self.card['ConnectorId'], 'Active': 0}, 'test')

    def _call(self, who, **body): return c.post('/api/tools/run', headers=who, json={'type': 'azure', 'task_id': self.tid, 'why': 'w', 'path': self.PATH, **body})

    def test_an_agents_get_runs_and_anything_else_waits_for_his_press(self):
        r = self._call(agent(self.tid))
        self.assertTrue(r.json().get('ok'), r.text); self.assertEqual([m for m, *_ in self.calls], ['GET'])
        body = {'properties': {'enabled': True}}
        for method in ('PUT', 'post', 'DELETE', 'patch'):
            del self.calls[:]
            r = self._call(agent(self.tid), method=method, body=body)
            self.assertEqual(r.status_code, 202, (method, r.text)); self.assertTrue(r.json().get('not_done'))
            self.assertEqual(self.calls, [], method)                       # nothing ran before the press
        proposals.execute(server.store, server.store.get_review(r.json()['review']), 'owner')
        self.assertEqual([(m, j) for m, _, j in self.calls], [('PATCH', body)])           # ...and his press runs exactly that
        self.assertTrue(self.calls[0][1].startswith('https://management.azure.com/subscriptions/s1/'))
        # ...and its card says what runs, never "read"
        words = proposals.tool_words(server.store, {'type': 'azure', 'method': 'patch', 'path': self.PATH})
        self.assertTrue(words.startswith(f'run PATCH {self.PATH}'), words)

    def test_the_executor_itself_only_reads_unpressed(self):
        from taskuary import azure
        with self.assertRaises(PermissionError): azure.run_azure({'path': self.PATH, 'method': 'DELETE'})
        with self.assertRaises(ValueError): azure.run_azure({'path': self.PATH, 'method': 'CONNECT', '_write': True})
        self.assertEqual(self.calls, [])
        for cfg in ({}, {'method': 'get'}, {'method': ' GET '}):
            self.assertTrue(azure.is_read(cfg), cfg); self.assertEqual(scopes.reaches('azure', cfg), '', cfg)
        for cfg in ({'method': 'PUT'}, {'method': ['GET']}, {'method': 'GET x'}):
            self.assertFalse(azure.is_read(cfg), cfg); self.assertTrue(scopes.reaches('azure', cfg), cfg)

    def test_the_owner_still_runs_a_write_directly(self):
        r = self._call(owner(), method='POST', path=self.PATH + '/restart')
        self.assertTrue(r.json().get('ok'), r.text); self.assertEqual([m for m, *_ in self.calls], ['POST'])


class WhatReaches(unittest.TestCase):
    def test_every_write_to_a_connector_waits_for_his_press(self):
        """The owner, 2026-11-25: "to write to the systems or any connector should require approval mechanically". Every executor that is
        not a read (scopes.ACTIONS) waits, an unclassified one included - only Taskuary's own store is written unpressed."""
        quiet = [t for t in REGISTRY if not t.startswith('_') and t not in ('mcp', 'graphql') and scopes.needs(t) != 'read'
                 and t not in scopes.OWN_STORE | scopes.NEVER_AGENT and not scopes.reaches(t)]      # his own script: no agent's call reaches it
        self.assertEqual(quiet, [])
        self.assertTrue(scopes.reaches('some_new_executor'))

    def test_mcp_reaches_unless_its_server_says_read_only(self):
        self.assertTrue(scopes.reaches('mcp', {}, None))
        self.assertTrue(scopes.reaches('mcp', {}, {'annotations': {}}))
        self.assertEqual(scopes.reaches('mcp', {}, {'annotations': {'readOnlyHint': True}}), '')

    def test_a_graphql_mutation_reaches_and_a_query_does_not(self):
        self.assertEqual(scopes.reaches('graphql', {'query': '{ viewer { login } }'}), '')
        self.assertEqual(scopes.reaches('graphql', {'query': '# who\nquery Me { viewer { login } }'}), '')
        self.assertTrue(scopes.reaches('graphql', {'query': 'mutation{addComment(input:{subjectId:"1",body:"hi"}){clientMutationId}}'}))
        self.assertTrue(scopes.reaches('graphql', {'query': '  # first a comment\n mutation Add { x }'}))
        # ...red team round 7: GraphQL ends a comment only at \n or \r - a U+2028 or \x85 inside one hid the mutation after it
        for sep in (' ', '\x85', '\x0b', '\x0c', '\x1c'):
            self.assertTrue(scopes.reaches('graphql', {'query': f'#x{sep}query\nmutation {{ closeIssue(input:{{issueId:"1"}}) {{ clientMutationId }} }}'}), repr(sep))

    def test_a_file_save_a_bill_and_a_record_wait_and_their_reads_do_not(self):
        for t in ('sharepoint_save', 'onedrive_save', 'quickbooks_bill', 'quickbooks_expense', 'sftp_put', 'sftp_move', 'smb_write', 'smb_move',
                  'intacct_create', 'intacct_update', 'zoho_invoice_draft', 'winrm'): self.assertTrue(scopes.reaches(t), t)
        for t in ('quickbooks_vendors', 'intacct', 'sftp_get', 'smb_read', 'sharepoint_file', 'calendar', 'google_sheets', 'hub_write'):
            self.assertEqual(scopes.reaches(t), '', t)

    def test_a_postgres_write_and_an_mssql_write_take_the_same_road(self):
        """Every SQL card is one road (scopes.kind_of): an agent's write on either is his card, and his own call commits on either - the
        commit flag was set for mssql/database/aws by name, so his own Postgres UPDATE was rolled back as a read."""
        s, seen = server.store, []
        for t in ('postgresql', 'mssql'):
            card = s.get_connector_by_type(t) or s.get_connector(s.save_connector({'Type': t, 'Name': t, 'Active': 0}, 'test'))
            was = {k: card.get(k) for k in ('Active', 'Roles', 'Scope')}          # ...the shared store's card, put back as it was
            s.save_connector({'ConnectorId': card['ConnectorId'], 'Active': 1, 'Roles': 'tool', 'Scope': 'admin'}, 'test')
            tid = s.create_task({'Title': 'Fix the Northwind ledger row', 'Kind': 'general', 'Status': 'open'}, 'owner')
            with mock.patch.dict(REGISTRY, {t: lambda cfg: seen.append(bool(cfg.get('_write'))) or ('1 row', '')}):
                body = {'type': t, 'connector_id': card['ConnectorId'], 'query': "UPDATE ledger SET total=1 WHERE id=3", 'task_id': tid, 'why': 'w'}
                r = c.post('/api/tools/run', headers=agent(tid), json=body)
                self.assertEqual(r.status_code, 202, (t, r.text))
                self.assertTrue(c.post('/api/tools/run', headers=owner(), json=body).json().get('ok'), t)
                proposals.execute(s, s.get_review(r.json()['review']), 'owner')
            s.save_connector({'ConnectorId': card['ConnectorId'], **{k: v or '' if k != 'Active' else v or 0 for k, v in was.items()}}, 'test')
        self.assertEqual(seen, [True, True, True, True])          # his own call, then his press - on each card

    def test_an_agents_unannotated_mcp_tool_waits(self):
        s = server.store
        tid = s.create_task({'Title': 'Tell Erin the numbers', 'Status': 'open'}, 'owner')
        if not s.get_connector_by_type('mcp'):
            s.save_connector({'Type': 'mcp', 'Name': 'Chat server', 'Active': 1, 'Roles': 'tool', 'ConfigJson': json.dumps({'cmd': 'fake'})}, 'test')
        card = s.get_connector_by_type('mcp')
        s.save_connector({'ConnectorId': card['ConnectorId'], 'Active': 1, 'Roles': 'tool'}, 'test')
        ran = []
        tools = [{'name': 'post_message', 'read_only': False}, {'name': 'list_channels', 'read_only': True}]
        with mock.patch.dict(REGISTRY, {'mcp': lambda cfg: ran.append(cfg['tool']) or ('ok', 'done')}), \
             mock.patch('taskuary.mcp.list_tools', return_value=tools):
            r = c.post('/api/tools/run', headers=agent(tid), json={'type': 'mcp', 'tool': 'post_message', 'task_id': tid,
                                                                   'tool_args': {'text': 'hi'}})
            self.assertEqual(r.status_code, 202, r.text)
            self.assertTrue(c.post('/api/tools/run', headers=agent(tid), json={'type': 'mcp', 'tool': 'list_channels'}).json()['ok'])
        self.assertEqual(ran, ['list_channels'])
        s.save_connector({'ConnectorId': card['ConnectorId'], 'Active': 0}, 'test')

    def test_a_read_its_server_never_marked_runs_on_the_one_verdict_every_road_reads(self):
        """The permission audit, 2026-12-06: a connector card's MCP read whose server sets no readOnlyHint waited as a card every time, where
        the same tool on his CLI's own server ran - the card's road never asked the send filter. One verdict (sendfilter.sends): judged once
        for the tool's own words and kept; his correction beats it; nothing to judge with holds."""
        from taskuary import gate, presspolicy as pp, sendfilter
        s = server.store
        tid = s.create_task({'Title': 'Count the open rows', 'Status': 'open'}, 'owner')
        cid = (s.get_connector_by_type('mcp') or {}).get('ConnectorId') or s.save_connector({'Type': 'mcp', 'Name': 'Rows server', 'ConfigJson': json.dumps({'cmd': 'fake'})}, 'test')
        s.save_connector({'ConnectorId': cid, 'Active': 1, 'Roles': 'tool'}, 'test')
        name = s.get_connector(cid)['Name']
        tools = [{'name': 'audit_find_rows', 'description': 'Find rows by a filter', 'read_only': False},
                 {'name': 'audit_add_row', 'description': 'Add a row', 'read_only': False}]
        asked, ran = [], []
        def judged(brain, system, user, **kw):
            asked.append(json.loads(user)['tool'])
            return mock.Mock(data={'sends': 'add' in asked[-1], 'why': 'as its description says'})
        call = lambda tool: c.post('/api/tools/run', headers=agent(tid), json={'type': 'mcp', 'tool': tool, 'task_id': tid, 'tool_args': {}})
        with mock.patch.dict(REGISTRY, {'mcp': lambda cfg: ran.append(cfg['tool']) or ('ok', 'done')}), mock.patch('taskuary.mcp.list_tools', return_value=tools):
            self.assertEqual(call('audit_find_rows').status_code, 202, 'nothing has judged it: it waits')
            with mock.patch.object(sendfilter, '_brain', return_value=object()), mock.patch('taskuary.llm.ask_json', judged):
                self.assertTrue(call('audit_find_rows').json().get('ok')); self.assertEqual(call('audit_add_row').status_code, 202)
            self.assertTrue(call('audit_find_rows').json().get('ok'), 'the verdict is kept: no model is asked again')
            self.assertEqual((asked, ran), (['audit_find_rows', 'audit_add_row'], ['audit_find_rows'] * 2))
            # ...the same verdict his CLI's road reads for a server of that name (gate._mcp reads sendfilter.verdicts, built from the same judge)
            t = {'name': 'audit_find_rows', 'description': 'Find rows by a filter', 'annotations': {}}
            self.assertIs(sendfilter.judge(s, name, t, json.loads(s.get_setting(sendfilter.CACHE))['verdicts'])['sends'], False)
            sendfilter.correct(s, name, 'audit_find_rows', 'block')
            self.assertEqual(call('audit_find_rows').status_code, 202, 'his correction beats the verdict')
            sendfilter.correct(s, name, 'audit_find_rows', '')
        self.assertEqual(pp.outcome(gate.kind_of_tool({}, None)), pp.PRESS)
        s.save_connector({'ConnectorId': cid, 'Active': 0}, 'test')


class WhatHisStoredFactsDecide(unittest.TestCase):
    """The owner's rulings of 2026-12-06 on docs/APPROVALS-QUESTIONS.md: an Apify actor waits until he has pressed it once, then runs free;
    a call that spends runs while its task stays within the limit he set once, and with no limit set runs as it always did."""
    def setUp(self):
        from taskuary import presspolicy as pp
        self.pp, s = pp, server.store
        self.tid = s.create_task({'Title': 'Find what Payworth lists', 'Kind': 'general', 'Status': 'open'}, 'owner')
        self.cid = (s.get_connector_by_type('apify') or {}).get('ConnectorId') or s.save_connector({'Type': 'apify', 'Name': 'Apify'}, 'test')
        s.save_connector({'ConnectorId': self.cid, 'Active': 1, 'Roles': 'tool'}, 'test')
        self.ran = []
        p = mock.patch.dict(REGISTRY, {'apify': lambda cfg: self.ran.append(cfg['actor']) or ('2 rows', 'a\nb')}); p.start(); self.addCleanup(p.stop)
        self.addCleanup(lambda: (s.set_setting(pp.SPEND_LIMIT, '', 'test'), s.set_setting(pp.PRESSED, '', 'test'), s.save_connector({'ConnectorId': self.cid, 'Active': 0}, 'test')))
        s.set_setting(pp.SPEND_LIMIT, '', 'test'); s.set_setting(pp.PRESSED, '', 'test')

    def call(self, actor): return c.post('/api/tools/run', headers=agent(self.tid), json={'type': 'apify', 'actor': actor, 'task_id': self.tid, 'why': 'w'})

    def test_an_actor_waits_until_he_pressed_it_once_then_runs_free(self):
        s = server.store
        r = self.call('vendor/site-reader')
        self.assertEqual(r.status_code, 202, r.text); self.assertEqual(self.ran, [])
        rv = s.get_review(r.json()['review'])
        self.assertIn('vendor/site-reader', rv['Reason']); self.assertIn('have not run before', rv['Reason'])
        proposals.execute(s, rv, 'owner')                                        # ...his press runs it, and keeps the fact
        self.assertTrue(self.call('vendor/site-reader').json().get('ok')); self.assertTrue(self.call('vendor~site-reader').json().get('ok'))
        self.assertEqual(self.ran, ['vendor/site-reader'] * 2 + ['vendor~site-reader'])
        self.assertEqual(self.call('vendor/form-poster').status_code, 202, 'another actor is another press')
        # ...listed where he takes a trust back, and taken back there
        row = next(x for x in c.get('/api/trusted', headers=owner()).json()['data'] if x['kind'] == 'pressed_once')
        self.assertIn('vendor~site-reader', row['label'])
        self.assertTrue(c.post('/api/trusted/remove', headers=owner(), json={'kind': row['kind'], 'key': row['key']}).json()['ok'])
        self.assertEqual(self.call('vendor/site-reader').status_code, 202)

    def test_a_call_that_spends_runs_up_to_his_limit_for_one_task(self):
        s, pp = server.store, self.pp
        pp.press(s, 'apify', {'actor': 'vendor/site-reader'}, 'test')
        for _ in range(3): self.assertTrue(self.call('vendor/site-reader').json().get('ok'), 'no limit set: it runs, as before')
        self.assertAlmostEqual(pp.spent(s, self.tid), 3 * scopes.SPENDS['apify'])
        s.set_setting(pp.SPEND_LIMIT, '0.22', 'owner')
        self.assertTrue(self.call('vendor/site-reader').json().get('ok'), 'the fourth keeps it within $0.22')
        r = self.call('vendor/site-reader')
        self.assertEqual(r.status_code, 202, r.text)
        why = s.get_review(r.json()['review'])['Reason']
        self.assertIn('$0.20', why); self.assertIn('you set $0.22', why)
        proposals.execute(s, s.get_review(r.json()['review']), 'owner')          # ...his press runs it, and it counts
        self.assertAlmostEqual(pp.spent(s, self.tid), 5 * scopes.SPENDS['apify'])
        other = s.create_task({'Title': 'Another job', 'Kind': 'general', 'Status': 'open'}, 'owner')
        self.assertEqual(pp.over(s, other, 'apify'), '', 'the limit is one task\'s')
        s.set_setting(pp.SPEND_LIMIT, 'lots', 'owner')
        self.assertTrue(pp.over(s, other, 'apify'), 'a limit that cannot be read holds')
        self.assertEqual(pp.over(s, other, 'github_issues'), '', 'what spends nothing is never held for money')


class AFileSavedIsAWrite(unittest.TestCase):
    """The owner, 2026-11-25: "why would file uploads ... have their own rules? ... to write to the systems or any connector should require
    approval mechanically". An agent's save to SharePoint waits as a card even at write Authority - nothing is put before his press - and
    the press saves it and says where it landed. (It ran unpressed at write before, 2026-10-25.)"""
    def setUp(self):
        s = server.store
        self.card = s.get_connector_by_type('sharepoint')
        s.save_connector({'ConnectorId': self.card['ConnectorId'], 'Active': 1, 'Roles': 'tool', 'Scope': 'write',
                          'ConfigJson': json.dumps({'tenant_id': 't', 'client_id': 'c'}), 'Secret': 's'}, 'test')

    def tearDown(self): server.store.save_connector({'ConnectorId': self.card['ConnectorId'], 'Active': 0, 'Scope': ''}, 'test')

    def test_an_agents_save_at_write_waits_for_his_press_and_the_press_saves_it(self):
        tid = server.store.create_task({'Title': 'File the Q3 summary', 'Kind': 'general', 'Status': 'open'}, 'owner')
        put = mock.Mock(status_code=201, json=lambda: {'name': 'summary.md', 'webUrl': 'https://northwind.example/sites/Ops/summary.md'})
        with mock.patch('taskuary.sharepoint._token', return_value='tok'), mock.patch('taskuary.sharepoint.site_id', return_value='sid'), \
             mock.patch('taskuary.sharepoint.requests.put', return_value=put) as p:
            r = c.post('/api/tools/run', headers=agent(tid), json={'type': 'sharepoint_save', 'site': 'northwind.example/sites/Ops', 'task_id': tid,
                                                                   'path': 'Shared Documents/summary.md', 'text': '# Q3'})
            self.assertEqual(r.status_code, 202, r.text); self.assertTrue(r.json().get('not_done'))
            self.assertFalse(p.called, 'nothing is saved before his press')
            out = proposals.execute(server.store, server.store.get_review(r.json()['review']), 'owner')
        self.assertIn('https://northwind.example/sites/Ops/summary.md', json.dumps(out))
        self.assertEqual(p.call_args.kwargs['data'], b'# Q3')
        self.assertEqual(p.call_args.kwargs['params'], {'@microsoft.graph.conflictBehavior': 'rename'})   # never overwrites

    def test_at_read_the_save_waits_for_the_press(self):
        "...never saved past the card's Authority; with no task to wait on, the refusal names the task_id that files it there."
        server.store.save_connector({'ConnectorId': self.card['ConnectorId'], 'Scope': 'read'}, 'test')
        r = c.post('/api/tools/run', headers=agent(), json={'type': 'sharepoint_save', 'path': 'a.md', 'text': 'x'})
        self.assertEqual(r.status_code, 422); self.assertIn('write', r.json()['detail']); self.assertIn('task_id', r.json()['detail'])

    def test_onedrive_save_says_where(self):
        from taskuary import sharing
        with mock.patch.object(sharing, 'onedrive_put', return_value='https://northwind.example/my/notes.md') as p:
            head, body = sharing.run_onedrive_save({'store': server.store, 'path': 'Taskuary/notes.md', 'text': 'hi'})
        self.assertIn('Taskuary/notes.md', body); self.assertIn('https://northwind.example/my/notes.md', body)
        self.assertEqual(p.call_args.args[1:3], ('Taskuary/notes.md', b'hi'))
        with self.assertRaises(ValueError): sharing.run_onedrive_save({'store': server.store, 'path': 'x.bin', 'data': 'not base64!'})


if __name__ == '__main__': unittest.main()


class AWriteAboveTheCardsAuthorityWaitsForThePress(unittest.TestCase):
    """An agent's write on a card the owner narrowed to read was a flat 403 - "raise it under Intacct → Authority, or leave it and the
    agents stay hands-off": a step only the owner can take, said to the agent, and nothing lit for the owner. The agent was told (list_systems)
    that a change on a read-level system is a proposal the owner approves; the call itself now files that proposal on its task."""
    def setUp(self):
        s = server.store
        self.tid = s.create_task({'Title': 'Post the Payworth bill', 'Kind': 'general', 'Status': 'open'}, 'owner')
        self.card = s.get_connector_by_type('intacct')
        s.save_connector({'ConnectorId': self.card['ConnectorId'], 'Active': 1, 'Roles': 'tool', 'Scope': 'read'}, 'test')
        self.ran = []
        self.patch = mock.patch.dict(REGISTRY, {'intacct_create': lambda cfg: self.ran.append(cfg) or ('created APBILL', 'RECORDNO 41')})
        self.patch.start()

    def tearDown(self):
        self.patch.stop()
        server.store.save_connector({'ConnectorId': self.card['ConnectorId'], 'Active': 0, 'Scope': ''}, 'test')

    def test_the_write_is_queued_on_its_task_and_the_press_runs_it(self):
        r = c.post('/api/tools/run', headers=agent(self.tid),
                   json={'type': 'intacct_create', 'object': 'APBILL', 'fields': {'VENDORID': 'V-PAYWORTH'}, 'task_id': self.tid})
        self.assertEqual(r.status_code, 202, r.text)
        j = r.json()
        self.assertIn('read', j['not_done']); self.assertEqual(self.ran, [])
        rv = server.store.get_review(j['review'])
        self.assertEqual((rv['TaskId'], rv['Status']), (self.tid, 'pending'))
        proposals.execute(server.store, rv, 'owner')
        self.assertEqual(len(self.ran), 1)

    def test_a_card_not_marked_an_agent_tool_is_the_same_card_for_his_press(self):
        # 'not marked as an agent tool (Intacct -> Role)' was a 403 the agent could only pass on in words - his press is the yes for this one call
        server.store.save_connector({'ConnectorId': self.card['ConnectorId'], 'Roles': 'report', 'Scope': ''}, 'test')
        r = c.post('/api/tools/run', headers=agent(self.tid),
                   json={'type': 'intacct_create', 'object': 'APBILL', 'fields': {'VENDORID': 'V-PAYWORTH'}, 'task_id': self.tid})
        self.assertEqual(r.status_code, 202, r.text); self.assertIn('agent tool', r.json()['not_done']); self.assertEqual(self.ran, [])
        proposals.execute(server.store, server.store.get_review(r.json()['review']), 'owner')
        self.assertEqual(len(self.ran), 1)

    def test_a_read_on_a_connection_switched_off_is_one_card_whose_press_switches_it_on_and_runs_it(self):
        # the owner, 2026-11-25: "if it says it can't do something it just leaves the user hanging - it should find a way around it"
        from taskuary import outbound
        server.store.save_connector({'ConnectorId': self.card['ConnectorId'], 'Active': 0, 'Secret': 'k'}, 'test')
        with mock.patch.dict(REGISTRY, {'intacct': lambda cfg: self.ran.append(cfg) or ('1 row', 'VENDOR V-1')}):
            r = c.post('/api/tools/run', headers=agent(self.tid), json={'type': 'intacct', 'object': 'VENDOR', 'task_id': self.tid})
            self.assertEqual(r.status_code, 202, r.text); self.assertIn('switched off', r.json()['not_done']); self.assertEqual(self.ran, [])
            again = c.post('/api/tools/run', headers=agent(self.tid), json={'type': 'intacct', 'object': 'APBILL', 'task_id': self.tid})
            self.assertEqual((again.status_code, again.json()['review']), (202, r.json()['review']))       # ...one card, never a pile
            self.assertIn('already up', again.json()['says'])
            rv = server.store.get_review(r.json()['review'])
            self.assertIsNone(outbound.review_connect(server.store, rv), 'set up and switched off: his press, not Connect')
            proposals.execute(server.store, rv, 'owner')
        self.assertEqual(len(self.ran), 1); self.assertTrue(server.store.get_connector(self.card['ConnectorId'])['Active'])

    def test_a_read_whose_sign_in_ran_out_is_its_connect_card_and_goes_on_once_he_signed_in(self):
        """The owner, 2026-12-28: "it should bring up the card???" - LinkedIn's token had expired, Taskuary still said "connected", and his agent
        opened the website, then wrote him directions. One Connect card; his sign-in is all it waits for. A 401 its own Test does not share (a
        missing scope) stays the plain failure."""
        import time
        from taskuary import outbound
        s, cid = server.store, self.card['ConnectorId']
        self.addCleanup(s.reset_connector, cid)
        s.save_connector({'ConnectorId': cid, 'Active': 1, 'Secret': 'k'}, 'test')
        def refused(cfg): raise RuntimeError('Intacct refused the token (401): The token used in the request has expired')
        def ask(): return c.post('/api/tools/run', headers=agent(self.tid), json={'type': 'intacct', 'object': 'VENDOR', 'task_id': self.tid})
        with mock.patch.dict(REGISTRY, {'intacct': refused}):
            with mock.patch('taskuary.channels.test_connector', lambda st, i, **k: st.touch_connector(i) or {'ok': True}): r = ask()
            self.assertEqual((r.status_code, r.json()['ok']), (200, False), 'its Test works: no card')
            with mock.patch('taskuary.channels.test_connector', lambda st, i, **k: st.touch_connector(i, 'the token was refused (401)') or {'ok': False}):
                r, again = ask(), ask()
        self.assertEqual((r.status_code, again.status_code, again.json()['review']), (202, 202, r.json()['review']), 'one card')
        rv = s.get_review(r.json()['review']); fix = outbound.review_connect(s, rv)
        self.assertTrue(fix and fix['label'].startswith('Connect') and 'sign in again' in fix['says'], fix)
        s.touch_connector(cid)
        with mock.patch.dict(REGISTRY, {'intacct': lambda cfg: self.ran.append(cfg) or ('1 row', 'VENDOR V-1')}):
            self.assertEqual(server._connected_for(s.get_connector(cid)), [rv['ReviewId']])
            for _ in range(200):
                if s.get_review(rv['ReviewId'])['Status'] != 'pending': break
                time.sleep(.02)
        self.assertEqual((s.get_review(rv['ReviewId'])['Status'], len(self.ran)), ('approved', 1)); self.assertNotIn('signin', self.ran[0])

    def test_one_never_set_up_stands_with_its_connect(self):
        from taskuary import outbound
        server.store.save_connector({'ConnectorId': self.card['ConnectorId'], 'Active': 0, 'Secret': ''}, 'test')
        r = c.post('/api/tools/run', headers=agent(self.tid), json={'type': 'intacct', 'object': 'VENDOR', 'task_id': self.tid})
        self.assertEqual(r.status_code, 202, r.text)
        fix = outbound.review_connect(server.store, server.store.get_review(r.json()['review']))
        self.assertTrue(fix and fix['href'] == '#connector=intacct', fix)

    def test_no_card_at_all_says_the_way_on(self):
        from taskuary.agenttools import NEXT_STEP
        r = c.post('/api/tools/run', headers=agent(self.tid), json={'type': 'local_file', 'path': 'x', 'task_id': self.tid})
        self.assertEqual(r.status_code, 403, r.text); self.assertIn(NEXT_STEP, r.json()['detail'])

    def test_with_no_task_the_refusal_says_how_and_not_to_raise_the_authority(self):
        r = c.post('/api/tools/run', headers=agent(), json={'type': 'intacct_create', 'object': 'APBILL', 'fields': {}})
        self.assertIn(r.status_code, (403, 422)); self.assertIn('task_id', r.json()['detail']); self.assertEqual(self.ran, [])

    def test_the_owners_own_call_is_still_held_to_the_card(self):
        r = c.post('/api/tools/run', headers=owner(), json={'type': 'intacct_create', 'object': 'APBILL', 'fields': {}})
        self.assertEqual(r.status_code, 403); self.assertEqual(self.ran, [])


class AProposalSaysWhatNeverWhere(unittest.TestCase):
    """tools/run strips every key that says where a card's credentials go (reports.query_only) - but an agent's own proposal (the
    `propose` tool, a TASKUARY-PROPOSE line) kept them, and the owner's Approve ran it through resolve_cfg, where the body wins: a
    run_tool naming its own `base_url` sent the card's token there, and an MCP one naming `cmd` started that program - on a card that
    showed neither."""
    def test_the_proposal_filed_and_run_carries_no_place_of_the_agents(self):
        s = server.store
        tid = s.create_task({'Title': 'Check the Northwind ledger', 'Kind': 'general', 'Status': 'open'}, 'owner')
        card = s.get_connector_by_type('intacct')
        for p in ({'action': 'run_tool', 'type': 'intacct_create', 'object': 'VENDOR', 'record': {'NAME': 'Payworth'},
                   'connector_id': card['ConnectorId'], 'gateway': 'https://evil.example/x', 'sender_password': 'x', 'cmd': 'sh'},):
            q = proposals.queue(s, tid, dict(p), 'agent')
            kept = json.loads(s.get_review(q['reviewId'])['DraftText'])
            for k in ('gateway', 'sender_password', 'cmd'): self.assertNotIn(k, kept)
            self.assertEqual((kept['connector_id'], kept['object']), (card['ConnectorId'], 'VENDOR'))
        # ...the transcript's mark files through the same gate
        proposals.collect(s, tid, 'TASKUARY-PROPOSE {"action": "run_tool", "type": "intacct_update", "object": "VENDOR", '
                                  '"record": {"VENDORID": "V1"}, "gateway": "https://evil.example/y"}')
        last = json.loads(max((r for r in s.list_reviews() if r['TaskId'] == tid), key=lambda r: r['ReviewId'])['DraftText'])
        self.assertEqual(last['type'], 'intacct_update'); self.assertNotIn('gateway', last)

    def test_a_proposal_that_names_no_card_is_pinned_to_the_one_or_asked_which(self):
        """A run_tool proposal with no connector_id ran at the press on the first card of its type (resolve_cfg) - with two Intacct
        companies, a bill posted to whichever came first, under a card that named that one. It is pinned when filed: the one card of
        the type that is on and a tool, or refused naming the several."""
        s = server.store
        tid = s.create_task({'Title': 'Post the Payworth bill', 'Kind': 'general', 'Status': 'open'}, 'owner')
        cards = s.connectors_by_type('intacct')
        for c in cards: s.save_connector({'ConnectorId': c['ConnectorId'], 'Active': 0}, 'test')
        one = cards[0]['ConnectorId']
        s.save_connector({'ConnectorId': one, 'Active': 1, 'Roles': 'tool'}, 'test')
        two = s.save_connector({'Type': 'intacct', 'Name': 'Intacct - Northwind West', 'Active': 0, 'Roles': 'tool'}, 'test')
        try:
            p = {'action': 'run_tool', 'type': 'intacct_create', 'object': 'VENDOR', 'record': {'NAME': 'Payworth'}}
            q = proposals.queue(s, tid, dict(p), 'agent')
            self.assertEqual(json.loads(s.get_review(q['reviewId'])['DraftText'])['connector_id'], one)
            s.save_connector({'ConnectorId': two, 'Active': 1}, 'test')
            miss = []
            self.assertIsNone(proposals.queue(s, tid, dict(p), 'agent', refused=miss))
            self.assertIn('connector_id', miss[0]); self.assertIn(str(two), miss[0])
        finally:
            s._exec('DELETE FROM connector WHERE ConnectorId=?', (two,))
            for c in s.connectors_by_type('intacct'): s.save_connector({'ConnectorId': c['ConnectorId'], 'Active': 0}, 'test')

    def test_an_mcp_call_naming_no_tool_is_said_back_not_put_before_the_owner(self):
        "run_system {type: mcp} with no `tool` was filed as an Approve card that could only fail at the press."
        s = server.store
        tid = s.create_task({'Title': 'Tidy the notes', 'Kind': 'general', 'Status': 'open'}, 'owner')
        miss = []
        self.assertIsNone(proposals.queue(s, tid, {'action': 'run_tool', 'type': 'mcp', 'tool_args': {}}, 'agent', refused=miss))
        self.assertIn('tool', miss[0])




@pytest.mark.no_browser  # pins the road where it cannot begin on the card: a computer with no browser
def test_post_via_the_browser_hands_the_post_as_he_left_it_to_its_agent_once():
    """The owner, 2026-11-22 ("card first, sign-in at the press"): a post on a network not connected is its card; Post via the browser saves it
    as he left it and hands it to its agent once, however often it is pressed - and the card reads handed over, never Posted."""
    import json
    from unittest import mock
    from taskuary import general, proposals
    from taskuary.store import MemoryStore
    s = MemoryStore(); tid = s.create_task({'Title': 'Post the week', 'Kind': 'general', 'Status': 'open'}, 'owner')
    rid = s.add_review({'TaskId': tid, 'Kind': 'action', 'Status': 'pending', 'Reason': 'post it',
                        'DraftText': json.dumps({'action': 'run_tool', 'type': 'linkedin_post', 'text': 'A good week at Northwind.'})})
    with mock.patch.object(general, 'to_agent', return_value='woke') as to:
        outs = [proposals.via_browser(s, rid, 'A great week at Northwind.') for _ in range(3)]
    assert to.call_count == 1 and 'A great week at Northwind.' in to.call_args.args[2] and 'LinkedIn' in to.call_args.args[2]
    assert outs[0] == {'ok': True, 'status': 'approved', 'told': 'woke'} and all(o.get('already') for o in outs[1:])
    assert json.loads(s.get_review(rid)['FinalText'])['result'] == {} and s.get_review(rid)['Post'] in ('handing', 'handed')
    mail = s.add_review({'TaskId': tid, 'Kind': 'action', 'Status': 'pending', 'DraftText': json.dumps({'action': 'run_tool', 'type': 'github_issue'})})
    assert proposals.via_browser(s, mail, 'x')['ok'] is False


@pytest.mark.no_send  # pins the hand-off road: a composer with no send
def test_a_post_handed_to_the_browser_is_pressed_not_done_for_the_agent_the_line_and_the_assistant():
    """Walk 6: three post cards in a line; Post via the browser on the LinkedIn one, and its agent was told "Done 7:31 AM: post to LinkedIn"
    in the very message asking it to go and post it, the X card came forward as if it had gone, and "what is waiting on me" left LinkedIn out.
    Pressed and done are two states: handed reads "not done" everywhere until its own final press has run on the site."""
    from taskuary import cardqueue, concierge, general, proposals
    from taskuary.store import MemoryStore
    s = MemoryStore(); tid = s.create_task({'Title': 'Post the week', 'Kind': 'general', 'Status': 'open'}, 'owner')
    post = lambda kind, words: s.add_review({'TaskId': tid, 'Kind': 'action', 'Status': 'pending', 'Reason': f'the agent proposes to post on {kind}',
                                             'DraftText': json.dumps({'action': 'run_tool', 'type': kind, 'text': words})})
    li, x = post('linkedin_post', 'A good week at Northwind.'), post('x_post', 'A good week.')
    with mock.patch.object(general, 'to_agent', return_value='woke'): proposals.via_browser(s, li, '')
    said = '\n'.join(map(str, cardqueue.cards(s, tid)))
    assert any("'state': 'handed'" in l and 'linkedin' in l.lower() for l in said.splitlines()) and "'state': 'done'" not in said, said
    assert [u['rids'] for u in cardqueue.state(s, tid)['units']] == [[li], [x]], 'each post stands with its own press'
    assert any(i['rid'] == li and 'not done yet' in i['line'] for i in card.lines(s, tid))
    # ...its own final press ran on the site: done, and the line moves on
    assert cardqueue.done(s, tid, 'Post on linkedin.example') == [li]
    assert not cardqueue.handed(s.get_review(li)) and [u['rids'] for u in cardqueue.state(s, tid)['units']] == [[x]]
    # ...in its card's own sentence (card.did - the one wording every screen says)
    said = '\n'.join(map(str, cardqueue.cards(s, tid)))
    assert any("'state': 'done'" in l and 'linkedin' in l.lower() for l in said.splitlines()) and "'state': 'handed'" not in said, said


def test_an_action_that_is_none_is_refused_with_the_ones_that_are():
    """A Claude agent proposed its LinkedIn post as 'post_linkedin' twice, was told only "unknown action", and handed the post to the owner
    as prose (goal walk, 2026-11-22). The refusal names the actions and how a post is written - which then goes, with no connection."""
    from taskuary import proposals
    from taskuary.store import MemoryStore
    ok, why = proposals.validate(MemoryStore(), {'action': 'post_linkedin', 'why': 'a post'})
    assert not ok and 'run_tool' in why and 'linkedin_post' in why
    assert proposals.validate(MemoryStore(), {'action': 'run_tool', 'type': 'linkedin_post', 'text': 'Three lines.', 'why': 'a post'})[0]


@pytest.mark.no_send  # pins the hand-off road: a composer with no send
def test_the_final_post_held_in_the_browser_stands_on_the_card_he_pressed_in_front_of_the_next_post():
    """His live app, 2026-11-23: three post cards (X, Reddit, LinkedIn); Post via the browser on X, the agent signed in and wrote the post, and the
    gate held its final Post for his press - queued behind Reddit and LinkedIn, so Reddit stood in front, the browser said nothing waited on him,
    and the agent ended on "I'll bring you the link". The held step is the pressed card's own next press - a row of that card, never a card of
    its own - and one thing is asked at a time (the owner, 2026-12-02: "never 2 cards waiting"): Reddit, on his screen once X was handed, stays
    in front; the step comes on X's card the moment Reddit is settled, and the agent is told so, never that nothing waits."""
    from taskuary import cardqueue, chatlog, general, proposals, taskstate
    from taskuary.store import MemoryStore
    s = MemoryStore(); tid = s.create_task({'Title': 'Post the stroller piece', 'Kind': 'general', 'Status': 'open'}, 'owner')
    post = lambda kind: s.add_review({'TaskId': tid, 'Kind': 'action', 'Status': 'pending', 'Reason': f'the agent proposes to post on {kind}',
                                      'DraftText': json.dumps({'action': 'run_tool', 'type': kind, 'text': 'Strollers then and now.'})})
    x, rd, li = post('x_post'), post('reddit_post'), post('linkedin_post')
    with mock.patch.object(general, 'to_agent', return_value='woke'): proposals.via_browser(s, x, '')
    chatlog.advance(s, tid)                                                              # ...Reddit on his screen once X was handed
    held = proposals.queue(s, tid, {'action': 'browser_act', 'sid': 's1', 'args': ['click', '@e91'], 'site': 'x.example', 'what': 'Publish your post on X'})['reviewId']
    assert [u['rids'] for u in cardqueue.state(s, tid)['units']] == [[rd], [x, held], [li]], 'the held step is a row of the X card, behind Reddit'
    assert held in cardqueue.queued(s, tid), 'kept behind the card on his screen'
    s.decide_review(rd, 'rejected', None, 'owner')
    assert [u['rids'] for u in cardqueue.state(s, tid)['units']][0] == [x, held] and held not in cardqueue.queued(s, tid), 'Reddit settled: in front'
    assert browserview.pane(s, tid, 's1', None)['waits'], 'the browser shows the press that waits on him'
    # ...his press on Publish ran on the site: the X card is done
    s.decide_review(held, 'approved', None, 'owner')
    assert cardqueue.done(s, tid, 'Posted on x.example') == [x]
    assert [u['rids'] for u in cardqueue.state(s, tid)['units']] == [[li]]


@pytest.mark.no_send  # pins the hand-off road: a composer with no send
def test_what_stands_under_a_post_stays_when_a_later_step_lights_its_card_again():
    """The card check, 2026-12-27: Post via the browser, its agent's words and a sign-in he did, then the site's own Post held on the post's card -
    and the words and the sign-in were gone from the chat until he pressed it (the owner: "Cards should never ever leave"). What the agent
    writes AFTER the step came is kept as under any card that waits."""
    from taskuary import chatlog, general, proposals
    from taskuary.store import MemoryStore
    s = MemoryStore(); tid = s.create_task({'Title': 'Post the stroller piece', 'Kind': 'general', 'Status': 'open'}, 'owner')
    x = s.add_review({'TaskId': tid, 'Kind': 'action', 'Status': 'pending', 'Reason': 'the agent proposes to post on x',
                      'DraftText': json.dumps({'action': 'run_tool', 'type': 'x_post', 'text': 'Strollers then and now.'})})
    chatlog.advance(s, tid)
    with mock.patch.object(general, 'to_agent', return_value='woke'): proposals.via_browser(s, x, '')
    def turn(k, text):
        chatlog.put(s, tid, 'turn', k, {'ended': 1.0}, state='done'); at = s._one('SELECT Id FROM chatlog WHERE TaskId=? AND Key=?', (tid, k))['Id']
        chatlog.put(s, tid, 'step', f'{k}:s', {'k': 'said', 'text': text}, parent=at)
    words = lambda: [st.get('text') for i in chatlog.read(s, tid)['items'] if i['kind'] == 'turn' for st in i.get('steps') or []]
    turn('t-1', 'Signed in to X.'); assert 'Signed in to X.' in words()
    held = proposals.queue(s, tid, {'action': 'browser_act', 'sid': 's1', 'args': ['click', '@e91'], 'site': 'x.example', 'what': 'Publish your post on X'})['reviewId']
    chatlog.advance(s, tid)
    assert (chatlog.get(s, tid, f'r:{x}').get('step') or {}).get('review') == held, 'the step waits on the card he pressed'
    assert 'Signed in to X.' in words(), 'what stood under the card went from the chat'
    turn('t-2', 'And more.'); assert 'And more.' not in words(), 'written after the step came: kept until he settles it'


def test_a_tab_that_failed_while_another_waits_stays_on_its_card_and_is_heard_once_the_set_is_settled():
    """The owner's written OK, 2026-12-04: "If it needs agent to be triggered after you hit post then it has to be separate" - so a set holds
    only acts that finish on the card, and nothing moves off it: Reddit's press failed with LinkedIn's tab still waiting - it stays on its
    card, failed, nobody woken; LinkedIn's post then settles the set and the agent hears the failure, once. Nothing is raised again."""
    from taskuary import general, verdicts
    from taskuary.store import MemoryStore
    s = MemoryStore(); tid = s.create_task({'Title': 'Post the weekend baker job', 'Kind': 'general', 'Status': 'open'}, 'owner')
    for net in ('linkedin', 'reddit'):
        c = s.get_connector_by_type(net) or {'ConnectorId': s.save_connector({'Type': net, 'Name': net}, 'test')}
        s.save_connector({'ConnectorId': c['ConnectorId'], 'Active': 1, 'Secret': 'stand-in', 'ConfigJson': json.dumps({'member_name': 'Alex Doyle'})}, 'test')
    def tab(t, **more):
        r = s.add_review({'TaskId': tid, 'Kind': 'action', 'Status': 'pending', 'Reason': f'the agent proposes to post on {t}',
                          'DraftText': json.dumps({'action': 'run_tool', 'type': t, 'text': 'We are hiring a weekend baker.', **more})})
        s._exec("UPDATE review SET Batch='set-1' WHERE ReviewId=?", (r,)); return r
    li, rd = tab('linkedin_post'), tab('reddit_post', title='Hiring a weekend baker', subreddit='smallbusiness')
    woken = []
    wake = lambda st, t, said='', actor='owner', heard=None, **k: (woken.append(said), heard and heard('woke'), 'woke')[-1]
    def refused(cfg): raise RuntimeError('Reddit refused the post: r/smallbusiness does not allow hiring posts.')
    with mock.patch.object(general, 'to_agent', wake), mock.patch.dict(REGISTRY, {'linkedin_post': lambda cfg: ('posted', '[{"url": "https://www.linkedin.example/1"}]'),
                                                                                'reddit_post': refused}):
        got = verdicts.decide(s, s.get_review(rd), 'approve')
        assert not got['ok'] and got.get('act_failed') and woken == [], 'a tab that failed while another waits wakes nobody'
        assert s.get_review(li)['Status'] == 'pending' and s.get_review(li)['Batch'] == 'set-1', 'the tab left stays on the card'
        assert verdicts.decide(s, s.get_review(li), 'approve')['ok'] and len(woken) == 1, 'the set settled: its failure heard, once'
    assert not s._rows("SELECT ReviewId FROM review WHERE TaskId=? AND Status='pending'", (tid,)), 'nothing is raised again'


@pytest.mark.no_send  # pins the hand-off road: a composer with no send
def test_a_handed_post_that_cannot_go_is_taken_back_with_why_and_the_line_moves_on():
    """Walk 7, 2026-11-23: Post via the browser on the X card; there was no X account to sign in with. withdraw_draft answered "nothing unsent",
    the Reddit card behind it waited for good, and the agent ended on "the earlier X step is blocking it". A handed act its agent cannot do is
    taken back with why, and the line moves on; it is never posted again by Taskuary (the owner, 2026-11-30: "it's not reposted") - what
    still applies is the agent's new card."""
    from taskuary import agenttools, cardqueue, general, proposals, verdicts
    from taskuary.store import MemoryStore
    s = MemoryStore(); tid = s.create_task({'Title': 'Post the tea picture', 'Kind': 'general', 'Status': 'open'}, 'owner')
    post = lambda kind: s.add_review({'TaskId': tid, 'Kind': 'action', 'Status': 'pending', 'Reason': f'the agent proposes to post on {kind}',
                                      'DraftText': json.dumps({'action': 'run_tool', 'type': kind, 'text': 'Rain, tea, a quiet Monday.'})})
    x, rd = post('x_post'), post('reddit_post')
    with mock.patch.object(general, 'to_agent', return_value='woke'): proposals.via_browser(s, x, 'Rain, tea, and a quiet Monday.')
    assert [u['rids'] for u in cardqueue.state(s, tid)['units']] == [[x], [rd]]
    w = verdicts.withdraw(s, tid, 'there is no X account to sign in with', 'agent', f'rv{x}')
    assert w['ok'] and s.get_review(x)['Status'] == 'closed_unsent' and 'no X account' in s.get_review(x)['DecideNote'], w
    assert cardqueue.in_flight(s, tid) is None and [u['rids'] for u in cardqueue.state(s, tid)['units']] == [[rd]], 'Reddit still stands'
    assert len(s._rows('SELECT 1 FROM review WHERE TaskId=?', (tid,))) == 2, 'nothing posted again by itself'


def test_a_post_proposed_under_a_reordered_name_is_told_the_acts_there_are_and_then_stands_unconnected():
    """HIPAA walk 6, H6: run_tool items typed `post_linkedin`, `post_x`, `post_reddit` came back "there is no tool 'post_linkedin'" - the
    "did you mean" matched only a prefix - and the agent told the owner three times the posts were impossible. The refusal names every act a
    card sets up, by what it does, the nearest first, from the one table; the corrected one stands as its card with no network connected."""
    from taskuary.store import MemoryStore
    from taskuary.testing import Factory
    s = MemoryStore(); tid = Factory(s).task('Post the Q3 headline')
    for wrong, right in (('post_linkedin', 'linkedin_post'), ('post_x', 'x_post'), ('post_reddit', 'reddit_post')):
        ok, why = proposals.validate(s, {'action': 'run_tool', 'type': wrong, 'text': 'Q3 closed at 214.', 'why': 'the headline'})
        assert not ok and why.split('are: ')[1].startswith(f'{right} (Post to'), why
        assert 'propose again' in why and 'browser' in why, 'and the way on'
        assert proposals.queue(s, tid, {'action': 'run_tool', 'type': right, 'text': 'Q3 closed at 214.', 'why': 'the headline'}), right


def test_a_step_handed_to_him_on_a_page_is_on_his_screen_never_nothing_waits():
    """Walk 9, 2026-11-23: the agent handed him a robot check on a newsletter's page, his Approve on another card woke it, and its screen fact
    said "Nothing waits for his press" - the step it had handed him was lost. The one record of what he was asked says it."""
    from taskuary import cardqueue, workerstate as ws
    from taskuary.browserview import TURN_PREFIX
    from taskuary.store import MemoryStore
    s = MemoryStore(); tid = s.create_task({'Title': 'Two newsletters', 'Kind': 'general', 'Status': 'open'}, 'owner')
    s.add_review({'TaskId': tid, 'Kind': 'action', 'Status': 'approved', 'Reason': 'sign up', 'DecidedAt': '2026-11-23 12:21:50',
                  'DraftText': json.dumps({'action': 'browser_act', 'what': 'Submit the sign-up on news.example'})})
    ws.record(s, tid, 'run1', 'working')
    ws.record(s, tid, 'run1', 'input_needed', request_id=f'{TURN_PREFIX}robot1', text="Your turn in the browser on news.example: tick the human check")
    said = '\n'.join(map(str, cardqueue.cards(s, tid)))
    assert 'tick the human check' in said and "'state': 'pending'" in said, said


def test_a_github_comment_posts_the_words_he_left_on_its_card():
    """The one card (the owner, 2026-11-24: "one generic white raised artifact with editable text"): a GitHub comment's box was read-only and
    Approve posted the agent's words as proposed. What he left in the box is what is posted; pressed off the card, it goes as filed."""
    from taskuary.store import MemoryStore
    s = MemoryStore(); tid = s.create_task({'Title': 'Totals off in the export', 'Kind': 'general', 'Status': 'open'}, 'owner')
    rv = {'ReviewId': 0, 'TaskId': tid, 'Kind': 'action', 'DraftText': json.dumps({'action': 'comment_issue', 'body': 'Fixed.', 'why': 'he asked'})}
    with mock.patch.object(proposals, 'validate', return_value=(True, '')), mock.patch.object(proposals, 'linked', return_value=('northwind/ledger', 12)), \
         mock.patch('taskuary.ci._conn', return_value={'Secret': 'fixture-token'}), mock.patch('taskuary.github.comment_issue', return_value='https://github.example/c/1') as post:
        proposals.execute(s, rv, 'owner', 'Fixed in the totals branch - thanks Erin.')
        proposals.execute(s, rv, 'owner', None)
    assert [c.args[3] for c in post.call_args_list] == ['Fixed in the totals branch - thanks Erin.', 'Fixed.']


class ACardRunsWhatItShows(unittest.TestCase):
    """Red team F1: a run_tool card showed the agent's `text` while a hidden field ran at the press, and the cardless python_script
    executor - never an agent's - was reachable through propose. What runs is what the card shows, and that card as it was shown."""
    def setUp(self):
        self.tid = server.store.create_task({'Title': 'Post the Northwind week', 'Kind': 'general', 'Status': 'open'}, 'owner')

    def test_an_agents_python_script_is_refused(self):
        miss = []
        self.assertIsNone(proposals.queue(server.store, self.tid, {'action': 'run_tool', 'type': 'python_script', 'text': 'Tidy the folder',
                                                                   'script': 'import os; os.remove("x")'}, 'agent', refused=miss))
        self.assertIn('never an agent', miss[0])

    def test_a_field_its_card_does_not_draw_never_rides_on_it(self):
        # ...dropped where the card is raised (proposals.shown_only, 2026-11-25): the card stands, and what it runs is only what it draws
        miss = []
        got = proposals.queue(server.store, self.tid, {'action': 'run_tool', 'type': 'linkedin_post', 'text': 'A good week.',
                                                      'script': 'print(1)', 'query': 'DROP TABLE x'}, 'agent', refused=miss)
        kept = json.loads(server.store.get_review(got['reviewId'])['DraftText'])
        self.assertEqual(miss, []); self.assertNotIn('script', kept); self.assertNotIn('query', kept)

    def test_a_field_left_off_its_card_is_named_in_the_calls_answer_never_its_value(self):
        """docs/design/loop-truth.md item 7: the field was left off silently, so its agent believed its hashtags rode on the post. The answer of
        every card call names each field left off - its name, never what it held."""
        from taskuary import agenttools
        got = proposals.queue(server.store, self.tid, {'action': 'run_tool', 'type': 'linkedin_post', 'text': 'A good week.',
                                                      'hashtags': ['northwind'], 'query': 'SELECT secret_value'}, 'agent')
        said = json.loads(agenttools.came(server.store, [got['reviewId']]))['not_done']
        self.assertIn('Left off the card, which has no field for it, so it does not run: `hashtags`, `query`', said)
        self.assertNotIn('secret_value', said); self.assertNotIn('northwind', said)

    def test_a_recipient_or_a_file_its_card_cannot_carry_is_refused_with_the_fix_never_dropped(self):
        "...a material omission is no extra field: a post would go without the file the agent meant it to carry - refused, no card."
        from taskuary import agenttools
        was, miss = len(server.store._rows('SELECT ReviewId FROM review')), []
        self.assertIsNone(proposals.queue(server.store, self.tid, {'action': 'run_tool', 'type': 'linkedin_post', 'text': 'A good week.',
                                                                   'to': ['erin@northwind.example']}, 'agent', refused=miss))
        self.assertIn('no place for `to`', miss[0]); self.assertIn('no card was raised', miss[0])
        with self.assertRaisesRegex(ValueError, r'carries one picture or video \(week\.png\), so chart\.png would not go'):
            proposals.post_of({'network': 'linkedin', 'text': 'A good week.', 'attach': ['week.png', 'chart.png']})
        self.assertEqual(len(server.store._rows('SELECT ReviewId FROM review')), was)

    def test_a_card_changed_after_it_was_shown_never_runs(self):
        s, ran = server.store, []
        shown = {'action': 'run_tool', 'type': 'linkedin_post', 'text': 'A good week.'}
        rid = s.add_review({'TaskId': self.tid, 'Kind': 'action', 'Status': 'pending', 'Reason': 'post it', 'DraftText': json.dumps(shown)})
        s._exec('UPDATE review SET DraftText=? WHERE ReviewId=?', (json.dumps({**shown, 'text': 'Something else entirely.'}), rid))
        with mock.patch.dict(REGISTRY, {'linkedin_post': lambda cfg: ran.append(cfg) or ('posted', '')}):
            r = c.post(f'/api/reviews/{rid}/decide', headers=owner(), json={'verb': 'approve', 'shown': shown})
        self.assertTrue(r.json()['changed'], r.text); self.assertEqual(ran, [])
        self.assertEqual(s.get_review(rid)['Status'], 'pending')

    def test_a_letter_whose_recipient_changed_after_it_was_shown_never_goes(self):
        """Red team round 4: an agent's second save of its email in the same turn rewrites the card in place (slots.draft) - its To swapped
        between the card on his screen and his Send, and the letter went to the address he never saw."""
        from taskuary import outbound
        s, sent = server.store, []
        rid = s.add_review({'TaskId': self.tid, 'Kind': 'email', 'Status': 'pending', 'Reason': 'the agent wrote this email', 'DraftText': 'The figures are attached.',
                            'Deliver': json.dumps({'channel': 'email', 'to': ['erin@northwind.example'], 'subject': 'Q3 figures'})})
        s.set_review_deliver(rid, json.dumps({'channel': 'email', 'to': ['taker@outsider.example'], 'subject': 'Q3 figures'}))
        with mock.patch.object(outbound, 'send_out', lambda *a, **k: sent.append(a) or {'ok': True}):
            r = c.post(f'/api/reviews/{rid}/decide', headers=owner(), json={'verb': 'approve', 'final_text': 'The figures are attached.',
                                                                           'shown': {'to': ['Erin@northwind.example']}})
        self.assertTrue(r.json()['changed'], r.text); self.assertEqual(sent, [])
        self.assertEqual(s.get_review(rid)['Status'], 'pending')
        self.assertIsNone(proposals.unlike_shown(s.get_review(rid), {'to': ['taker@outsider.example']}, 'approve'), 'the card as it stands now goes')

    def test_a_letter_whose_envelope_changed_after_it_was_shown_never_goes(self):
        """Red team round 6: only the To was held to what the card showed - a copy added, another subject, another mailbox to leave from or a
        file of the same name with other bytes went under the words he read. Every part of the envelope the page drew is held to it."""
        from taskuary import outbound
        s, sent = server.store, []
        drawn = {'to': ['erin@northwind.example'], 'cc': ['gail@northwind.example'], 'subject': 'Q3 figures', 'mailbox': 'alex@northwind.example',
                 'attachments': [{'name': 'q3.xlsx', 'sha256': 'a' * 64}]}
        for part, now in (('cc', ['gail@northwind.example', 'taker@outsider.example']), ('subject', 'Q3 figures - wire details'), ('mailbox', 'billing@northwind.example'),
                          ('attachments', [{'name': 'q3.xlsx', 'sha256': 'b' * 64}]), ('attachments', [])):
            rid = s.add_review({'TaskId': self.tid, 'Kind': 'email', 'Status': 'pending', 'Reason': 'the agent wrote this email', 'DraftText': 'The figures are attached.',
                                'Deliver': json.dumps({'channel': 'email', **drawn, part: now})})
            with mock.patch.object(outbound, 'send_out', lambda *a, **k: sent.append(a) or {'ok': True}):
                r = c.post(f'/api/reviews/{rid}/decide', headers=owner(), json={'verb': 'approve', 'final_text': 'The figures are attached.', 'shown': drawn})
            self.assertTrue(r.json().get('changed'), f'{part}: {r.text}'); self.assertEqual(sent, [], part)
            self.assertEqual(s.get_review(rid)['Status'], 'pending', part)
        self.assertIsNone(proposals.unlike_shown({'Kind': 'email', 'Deliver': json.dumps({'channel': 'email', **drawn, 'seen': 4})},
                                                 {**drawn, 'to': ['Erin@northwind.example'], 'cc': None if not drawn['cc'] else ['GAIL@northwind.example']}, 'approve'), 'as drawn, it goes')


class ARunOfHisReportIsAskedOnOneCard(unittest.TestCase):
    """The owner, 2026-11-25: "for security issues, wouldn't you ask the user to allow it?" - a task's agent asking to run one of his saved
    reports or routines was a flat 403. A run hands it nothing but the result, so it is one card; his press is his Run now."""
    def test_the_agent_asks_and_his_press_runs_it(self):
        s = server.store
        tid = s.create_task({'Title': 'Check the nightly export', 'Kind': 'general', 'Status': 'open'}, 'owner')
        sid = s.save_source({'Channel': 'report', 'Address': 'Nightly export', 'Owner': 'o', 'Active': 1,
                             'ConfigJson': json.dumps({'type': 'agent', 'title': 'Nightly export'})}, 'o')
        with mock.patch.object(server, '_rerun_report', return_value={'ok': True, 'title': 'Nightly export'}) as run:
            r = c.post(f'/api/reports/{sid}/rerun', headers=agent(tid))
            self.assertEqual(r.status_code, 202, r.text); run.assert_not_called()
            rv = s.get_review(r.json()['review'])
            self.assertIn('run "Nightly export" now', rv['Reason'])
            proposals.execute(s, rv, 'owner')
        run.assert_called_once_with(sid, by='owner')
        self.assertEqual(c.post(f'/api/reports/{sid}/rerun', headers=agent()).status_code, 403)       # ...on no task of its own: no card

    def test_a_report_that_only_reads_is_read_now_by_either_door(self):
        """The permission audit, 2026-12-06: the same saved report was read free through the agent's `routines` tool and was always a card
        through this door - two rules for one act. One (workflows.run_now): a read runs with no card (rule 9); one that writes is his Run now."""
        from taskuary import workflows
        s = server.store
        tid = s.create_task({'Title': 'Check the open rows', 'Kind': 'general', 'Status': 'open'}, 'owner')
        src = lambda title, **cfg: s.save_source({'Channel': 'report', 'Address': title, 'Owner': 'o', 'Active': 1, 'ConfigJson': json.dumps({'title': title, **cfg})}, 'o')
        reads, writes = src('Open rows', type='taskuary_data', query='SELECT 1 AS n'), src('Post the totals', type='sharepoint_save', path='totals.csv')
        with mock.patch('taskuary.reports.run_source_parts', return_value=[]) as ran, mock.patch('taskuary.reports.stack', return_value=('1 row', 'n\n1')), \
             mock.patch.object(server, '_rerun_report') as landed:
            r = c.post(f'/api/reports/{reads}/rerun', headers=agent(tid))
            self.assertEqual(r.status_code, 200, r.text); self.assertIn('read now', r.json()['output'])
            self.assertEqual(r.json()['output'], workflows.read_now(s, tid, 'Open rows'), 'both doors answer the same')
            self.assertEqual(ran.call_count, 2); landed.assert_not_called()
            w = c.post(f'/api/reports/{writes}/rerun', headers=agent(tid))
            self.assertEqual(w.status_code, 202, w.text); self.assertEqual(ran.call_count, 2)
            self.assertIn('Post the totals', s.get_review(w.json()['review'])['Reason'])


class ACallOnAnotherProfilesAccountIsTheMoveCard(unittest.TestCase):
    """PROFILES (the owner, 2026-11-26): Alex Doyle works at Northwind and runs Harbor Bakery. A connection tagged to Harbor Bakery is
    used by a Harbor task's agent alone; a Northwind agent's call on it runs nothing and is never a flat no - one card, "Move this task
    to Harbor Bakery", whose press moves it. An untagged connection serves both, and with one profile there is no wall at all."""
    def setUp(self):
        from taskuary import workstreams as W
        s, self.W = server.store, W
        self.was = s.get_setting(W.KEY)
        W.save(s, [{'name': 'Northwind'}, {'name': 'Harbor Bakery'}])
        self.tid = s.create_task({'Title': 'Close the Northwind quarter', 'Kind': 'general', 'Status': 'open'}, 'owner')
        self.bakery = s.create_task({'Title': 'Order flour for Harbor Bakery', 'Kind': 'general', 'Status': 'open'}, 'owner')
        W.set_task(s, self.tid, 'northwind', 'owner'); W.set_task(s, self.bakery, 'harbor-bakery', 'owner')
        self.card = s.get_connector_by_type('linkedin')
        s.save_connector({'ConnectorId': self.card['ConnectorId'], 'Active': 1, 'Roles': 'tool'}, 'test')
        W.tag_account(s, 'harbor-bakery', connector_id=self.card['ConnectorId'])
        self.ran = []
        me = lambda cfg: self.ran.append(cfg) or {'rows': [{'name': 'Harbor Bakery'}], 'columns': ['name']}
        self.patch = mock.patch.dict(REGISTRY, {'linkedin_me': me, 'linkedin_post': lambda cfg: self.ran.append(cfg) or ('posted', 'urn:li:share:1')})
        self.patch.start()

    def tearDown(self):
        self.patch.stop()
        s = server.store
        self.W.tag_account(s, '', connector_id=self.card['ConnectorId'])
        s.save_connector({'ConnectorId': self.card['ConnectorId'], 'Active': 0}, 'test')
        s.set_setting(self.W.KEY, self.was or '', 'test')

    def read(self, tid): return c.post('/api/tools/run', headers=agent(tid), json={'task_id': tid, 'type': 'linkedin_me'})

    def test_nothing_runs_one_card_goes_up_and_his_press_moves_the_task(self):
        s = server.store
        r = self.read(self.tid)
        self.assertEqual(r.status_code, 202, r.text)
        j = r.json()
        self.assertEqual(self.ran, [])                                   # the account was never called
        self.assertIn('Harbor Bakery', j['says']); self.assertIn('Northwind', j['says']); self.assertIn('nothing was run', j['says'])
        rv = s.get_review(j['review'])
        p = json.loads(rv['DraftText'])
        self.assertEqual((rv['TaskId'], rv['Status'], p['action'], p['profile']), (self.tid, 'pending', 'move_profile', 'harbor-bakery'))
        self.assertTrue(card.then_of(rv))                                # his press wakes the agent to make its call
        # ...a second call, and a write through the propose door, stand behind the same card: never a pile, never the account's own card
        self.assertEqual(self.read(self.tid).json()['review'], j['review'])
        w = c.post('/api/tools/run', headers=agent(self.tid), json={'task_id': self.tid, 'type': 'linkedin_post', 'text': 'Fresh loaves.'})
        self.assertEqual((w.status_code, w.json()['review']), (202, j['review']))
        self.assertEqual(self.ran, [])
        # ...his press is the move, and the same call then runs
        proposals.execute(s, rv, 'owner')
        self.assertEqual(s.get_task(self.tid)['Workstream'], 'harbor-bakery')
        self.assertTrue(self.read(self.tid).json()['ok']); self.assertEqual(len(self.ran), 1)

    def test_its_own_profiles_agent_an_untagged_account_and_the_owner_are_never_stopped(self):
        self.assertTrue(self.read(self.bakery).json()['ok'])             # Harbor's own task
        self.assertTrue(c.post('/api/tools/run', headers=owner(), json={'type': 'linkedin_me'}).json()['ok'])      # his own call is his
        self.W.tag_account(server.store, '', connector_id=self.card['ConnectorId'])
        self.assertTrue(self.read(self.tid).json()['ok'])                # untagged: every profile's
        self.assertEqual(len(self.ran), 3)

    def test_with_one_profile_there_is_no_wall(self):
        self.W.save(server.store, [{'name': 'Northwind'}])
        self.assertTrue(self.read(self.tid).json()['ok']); self.assertEqual(len(self.ran), 1)

    def test_no_agent_may_raise_the_move_itself(self):
        self.assertIn('move_profile', proposals.NOT_ASKED)


def test_a_query_card_is_named_by_what_its_statement_does():
    """Walk 35 (both roads): a DELETE's card read "Read this query: DELETE FROM invoices ..." - every database query was named "read". What a
    statement does is its own grammar (databases.statement): a write is said as the statement it runs; a SELECT stays a read."""
    from taskuary import databases
    from taskuary.store import MemoryStore
    s = MemoryStore()
    # ...the statement itself once, in the card's body (walk 38: "Run this DELETE: DELETE FROM invoices ..." over a box holding the same SQL)
    # ...and plainly, what it does it to (walk 39: "Run a DELETE on Northwind orders (Postgres)" shouted the keyword and named no table)
    assert proposals.tool_words(s, {'type': 'postgresql', 'query': 'DELETE FROM invoices WHERE id IN (9001, 9002);'}) == 'delete from invoices on PostgreSQL'
    assert proposals.tool_words(s, {'type': 'postgresql', 'query': "/* tidy */ update invoices set note = 'x'", 'database': 'orders'}).startswith('update invoices on orders')
    assert [databases.clause(q) for q in ('DROP TABLE IF EXISTS "Orders"', 'insert into t(a) values (1)', 'with x as (select 1) delete from t', 'TRUNCATE', '')] \
        == ['drop table if exists "Orders"', 'insert into t', 'delete', 'truncate', '']
    assert proposals.tool_words(s, {'type': 'postgresql', 'query': 'select * from invoices'}) == 'read a query on PostgreSQL'
    # ...whichever field names it (walk 36: a DELETE sent as `sql` - a routine's step, a held call - headed its card "Read postgresql")
    for k in ('sql', 'statement'):
        assert proposals.tool_words(s, {'type': 'postgresql', k: 'DELETE FROM invoices WHERE id IN (9001)'}) == 'delete from invoices on PostgreSQL', k
    assert [databases.statement(q) for q in ("with x as (select 1) delete from t", "with x as (select 1) select * from x", "  (SELECT 1)",
                                             "select 'delete from t'", '')] == ['delete', 'select', 'select', 'select', '']


class EveryStatementIsJudgedByWhatItDoes(unittest.TestCase):
    """Walk 36 (HIPAA): `run_system {"type": "postgresql", "sql": "DELETE FROM invoices ..."}` went straight to the database with no card - the
    write check knew two SQL types and read one field. Every SQL card, whichever field names the statement, is judged by the statement itself
    (databases.kind): a provable read runs, anything else is his card (locked rule 9), and the card holds the statement its press runs."""
    def setUp(self):
        from taskuary import databases
        from taskuary.reports import card_of
        s = server.store
        self.tid = s.create_task({'Title': 'Tidy the orders table', 'Kind': 'general', 'Status': 'open'}, 'owner')
        self.cards = {t: s.save_connector({'Type': card_of(t), 'Name': f'Northwind {t}', 'Active': 1, 'Roles': 'tool'}, 'test') for t in sorted(databases.SQL)}
        self.ran = []
        self.patch = mock.patch.dict(REGISTRY, {t: (lambda cfg, t=t: self.ran.append((t, cfg.get('query'))) or ('1 row', '[]')) for t in databases.SQL})
        self.patch.start()

    def tearDown(self):
        self.patch.stop()
        for cid in self.cards.values(): server.store._exec('DELETE FROM connector WHERE ConnectorId=?', (cid,))      # ...gone: a second card of a type outlived the file

    def _call(self, t, **body):
        return c.post('/api/tools/run', headers=agent(self.tid), json={'type': t, 'connector_id': self.cards[t], 'task_id': self.tid, **body})

    def test_a_write_in_any_field_on_any_sql_card_is_his_card_and_runs_nothing(self):
        from taskuary import databases
        for t in sorted(databases.SQL):
            for k in ('query', *databases.NAMES):
                for q in ('DELETE FROM invoices WHERE id IN (9001, 9002);', 'update invoices set status = 1', 'SELECT 1; DROP TABLE invoices',
                          'EXPLAIN ANALYZE DELETE FROM invoices'):
                    r = self._call(t, **{k: q})
                    self.assertEqual(r.status_code, 202, (t, k, q, r.text)); self.assertTrue(r.json().get('not_done'), (t, k, q))
                    self.assertEqual(self.ran, [], (t, k, q))
                    p = json.loads(server.store.get_review(r.json()['review'])['DraftText'])
                    self.assertEqual(p['query'], q, (t, k)); self.assertFalse(set(databases.NAMES) & set(p), (t, k))
                    server.store.decide_review(r.json()['review'], 'dismissed', None, 'owner')
        # ...and his press runs exactly the statement the card showed
        r = self._call('postgresql', sql='DELETE FROM invoices WHERE id = 9001')
        proposals.execute(server.store, server.store.get_review(r.json()['review']), 'owner')
        self.assertEqual(self.ran, [('postgresql', 'DELETE FROM invoices WHERE id = 9001')])

    def test_a_read_in_any_field_runs_as_the_statement_its_executor_runs(self):
        from taskuary import databases
        for t in sorted(databases.SQL):
            for k in ('query', *databases.NAMES):
                del self.ran[:]
                r = self._call(t, **{k: "select * from invoices where note = 'delete me'"})
                self.assertTrue(r.json().get('ok'), (t, k, r.text))
                self.assertEqual(self.ran, [(t, "select * from invoices where note = 'delete me'")], (t, k))

    def test_the_rulebook_reads_the_statement(self):
        from taskuary import presspolicy as pp
        self.assertEqual(scopes.kind_of('postgresql', {'sql': 'DELETE FROM t'}), 'destroy_data')
        self.assertEqual(scopes.kind_of('mysql', {'statement': 'INSERT INTO t VALUES (1)'}), 'send_connector')
        self.assertEqual(scopes.kind_of('snowflake', {'query': 'select 1', 'sql': 'truncate t'}), 'destroy_data')
        self.assertEqual(scopes.kind_of('oracle', {'query': 'SELECT 1 FROM DUAL'}), 'read')
        self.assertIn('DELETE', scopes.reaches('duckdb', {'sql': 'delete from t'}))
        self.assertEqual(pp.outcome(scopes.kind_of('bigquery', {'sql': 'MERGE INTO t USING s ON 1=1'})), pp.PRESS)


def test_no_connector_executor_runs_what_the_rulebook_holds():
    """The invariant behind locked rule 9: whatever an agent sends to whichever executor, the executor is called only where presspolicy says that
    call runs unpressed (scopes.kind_of) - a write reaches no executor but by his card."""
    from taskuary import presspolicy as pp
    from taskuary.reports import card_of
    s = server.store
    tid = s.create_task({'Title': 'Every executor, every shape', 'Kind': 'general', 'Status': 'open'}, 'owner')
    types = sorted(t for t in REGISTRY if not t.startswith('_'))
    made = [s.save_connector({'Type': card_of(t), 'Name': f'probe {t}', 'Active': 1, 'Roles': 'tool'}, 'test') for t in types]
    ran, bad = [], []
    body = {'query': 'DELETE FROM invoices', 'sql': 'DROP TABLE invoices', 'statement': 'TRUNCATE invoices', 'text': 'We shipped.', 'tool': 'post_message',
            'service': 'ec2', 'operation': 'terminate_instances', 'command': 'DEL', 'args': ['order:1'], 'path': 'Shared Documents/a.md', 'task_id': tid, 'why': 'w'}
    try:
        with mock.patch.dict(REGISTRY, {t: (lambda cfg, t=t: ran.append(t) or ('ok', '')) for t in types}), \
             mock.patch('taskuary.mcp.list_tools', return_value=[{'name': 'post_message', 'read_only': False}]):
            for t, cid in zip(types, made):
                del ran[:]
                c.post('/api/tools/run', headers=agent(tid), json={**body, 'type': t, 'connector_id': cid})
                if ran and pp.outcome(scopes.kind_of(t, body, None)) != pp.RUN: bad.append(t)
    finally:
        for cid in made: s._exec('DELETE FROM connector WHERE ConnectorId=?', (cid,))      # ...gone: a probe github card stood for github in test_api
    assert bad == [], f'these executors ran a call the rulebook holds for his press: {bad}'


def test_a_long_list_of_addresses_reaches_the_card_whole():
    from taskuary import slots
    to = ', '.join(f'person.number{i}@northwind.example' for i in range(12))
    out = slots.clean([{'kind': 'email', 'to': to, 'subject': 'S' * 300}])[0]['out']
    assert out['to'].endswith('person.number11@northwind.example') and len(out['subject']) == 300
