"""The two owner-only routes behind "Report this bug": a scrubbed draft, and the one page they may open."""
import json, unittest
from unittest import mock

from fastapi.testclient import TestClient

from taskuary import bugreport, chatlog, guard, server
from taskuary.store import MemoryStore
from tests.waiting import until

c = TestClient(server.app)
AGENT = {'X-Taskuary-Token': server.cfg['server']['agent_token']}
STRANGER = {'X-Taskuary-Token': guard.stranger_token(server.cfg['server'], 7)}
GH = 'https://github.com/ldbumble/taskuary/issues/new'
CLIENT = {'screen': 'Today', 'route': '/tasks/12', 'error': 'Boom: no mail from ray@vendor.example', 'stack': '', 'actions': ['open'], 'at': ''}


def _post(path, body, h=None, **kw): return c.post(path, json=body, headers=h or {}, **kw)


class DraftTests(unittest.TestCase):
    def setUp(self):
        self.p = mock.patch.object(server, 'store', MemoryStore()); self.p.start(); self.addCleanup(self.p.stop)

    def test_the_draft_comes_back_scrubbed(self):
        with mock.patch.object(bugreport, '_ask', return_value={}):
            r = _post('/api/bug-report/draft', CLIENT)
        self.assertEqual(r.status_code, 200)
        self.assertNotIn('ray@vendor.example', json.dumps(r.json()))
        self.assertIn('[removed]', r.json()['error'])

    def test_any_failure_while_drafting_is_the_unsafe_sentence(self):
        with mock.patch.object(bugreport, 'collect', side_effect=RuntimeError('x')):
            r = _post('/api/bug-report/draft', CLIENT)
        self.assertEqual((r.status_code, r.json()['detail']), (422, bugreport.SAFE_MSG))

    def test_unsafe_is_422(self):
        with mock.patch.object(bugreport, 'draft', side_effect=bugreport.Unsafe(bugreport.SAFE_MSG)):
            r = _post('/api/bug-report/draft', CLIENT)
        self.assertEqual((r.status_code, r.json()['detail']), (422, bugreport.SAFE_MSG))

    def test_a_huge_body_is_refused(self):
        r = c.post('/api/bug-report/draft', content=json.dumps({'stack': 'x' * 250_000}), headers={'content-type': 'application/json'})
        self.assertEqual(r.status_code, 413)

    def test_oversize_never_reaches_the_scrub(self):
        big, hd = json.dumps({'stack': 'x' * 250_000}), {'content-type': 'application/json'}
        with mock.patch.object(bugreport, 'draft') as d:
            self.assertEqual(c.post('/api/bug-report/draft', content=big, headers=hd).status_code, 413)
            self.assertEqual(c.post('/api/bug-report/draft', content=iter([big[:150_000].encode(), big[150_000:].encode()]), headers=hd).status_code, 413)
        d.assert_not_called()

    def test_malformed_json_is_a_400_not_the_privacy_sentence(self):
        r = c.post('/api/bug-report/draft', content='{nope', headers={'content-type': 'application/json'})
        self.assertEqual(r.status_code, 400); self.assertNotEqual(r.json()['detail'], bugreport.SAFE_MSG)

    def test_a_draft_does_not_stall_the_server(self):
        import threading
        asking, answered, waited = threading.Event(), threading.Event(), []
        with mock.patch.object(bugreport, '_ask', side_effect=lambda *a: (asking.set(), waited.append(answered.wait(30)), {})[-1]):
            t = threading.Thread(target=_post, args=('/api/bug-report/draft', {**CLIENT, 'use_ai': True})); t.start(); self.assertTrue(asking.wait(10))
            h = c.get('/api/health'); drafting = t.is_alive() and not waited; answered.set(); t.join(30)
        self.assertEqual(h.status_code, 200)
        self.assertTrue(drafting, 'health answered while the draft was still asking')
        self.assertEqual(waited, [True], 'the draft was let go, never timed out behind health')

    def test_no_session_reaches_it(self):
        for h in (AGENT, STRANGER): self.assertEqual(_post('/api/bug-report/draft', CLIENT, h).status_code, 403)


class OpenUrlTests(unittest.TestCase):
    def test_the_new_issue_page_opens(self):
        with mock.patch('webbrowser.open') as o:
            r = _post('/api/open-url', {'url': GH + '?title=a%20b&body=x&labels=bug'})
            until(lambda: o.called)
        self.assertEqual((r.status_code, r.json()), (200, {'opened': True}))
        o.assert_called_once_with(GH + '?title=a%20b&body=x&labels=bug')

    def test_the_validated_form_is_what_opens(self):
        with mock.patch('webbrowser.open') as o:
            _post('/api/open-url', {'url': GH + '?a=1#f'}); until(lambda: o.called)
        o.assert_called_once_with(GH + '?a=1#f')

    def test_nothing_else_opens(self):
        bad = ['https://example.com/', 'javascript:alert(1)', GH + '@evil.example', GH + '/../../x', GH + 'x', 'http://github.com/ldbumble/taskuary/issues/new',
               'https://github.com.evil.example/ldbumble/taskuary/issues/new', 'https://user@github.com/ldbumble/taskuary/issues/new',
               'https://github.com/ldbumble/taskuary/issues/new/../../../x', 'https://github.com:444/ldbumble/taskuary/issues/new', '', 'file:///c:/x']
        for u in bad:
            with self.subTest(u=u), mock.patch('webbrowser.open') as o:
                self.assertEqual(_post('/api/open-url', {'url': u}).status_code, 400); o.assert_not_called()

    def test_no_session_reaches_it(self):
        with mock.patch('webbrowser.open') as o:
            for h in (AGENT, STRANGER): self.assertEqual(_post('/api/open-url', {'url': GH}, h).status_code, 403)
        o.assert_not_called()


class ScriptTests(unittest.TestCase):
    """A task's agent script, chosen in Report a problem (the owner, 2026-12-24: "choose task then copy script with private stuff taken out")."""
    def setUp(self):
        self.s = MemoryStore(); self.p = mock.patch.object(server, 'store', self.s); self.p.start(); self.addCleanup(self.p.stop)
        self.tid = self.s.create_task({'Title': 'Done', 'Kind': 'general', 'Status': 'open'}, 'owner')
        self.s.add_message({'TaskId': self.tid, 'Channel': 'email', 'Direction': 'in', 'FromName': 'Gail Moreno', 'FromEmail': 'gail@vendor.example', 'Subject': 'March invoice',
                            'BodyText': 'Please pay the late invoice by Friday.'})
        put = lambda *a, **k: chatlog.put(self.s, self.tid, *a, **k)
        put('line', 'l-1', {'text': 'Write to Gail Moreno at gail@vendor.example', 'at': 100.0})
        t = put('turn', 't:1', {'started': 101.0}, state='done')
        tool = lambda i, **b: put('step', f's:{i}', {'k': 'tool', 'id': f's:{i}', 'name': 'Bash', **b}, parent=t)
        tool(1, status='completed', args={'command': 'python rows.py --key password=hunter22'}, output='Omar Keller, born 1950\n' * 40)
        tool(2, status='failed', args={'command': 'python pay.py'}, output='Traceback: KeyError total')
        tool(3, status='completed', args={'file_path': 'a.txt', 'content': 'Omar Keller ' * 90}, output='ok')
        put('step', 's:4', {'k': 'said', 'text': 'Gail Moreno is owed one invoice.'}, parent=t)

    def get(self, h=None, tid=None): return c.get('/api/bug-report/script', params={'task': tid or self.tid}, headers=h or {})

    def test_local_preview_and_script_never_request_ai_or_open_github(self):
        with mock.patch('taskuary.llm.build_llm') as build, mock.patch('webbrowser.open') as opened:
            for extra in ({}, {'use_ai': False}, {'use_ai': 'false'}):
                self.assertEqual(_post('/api/bug-report/draft', {**CLIENT, **extra}).status_code, 200)
            self.assertEqual(self.get().status_code, 200)
            build.assert_not_called()
            opened.assert_not_called()

    def test_analysis_only_shares_fixed_events_and_scrubs_the_ai_answer(self):
        path = f'/api/bug-report/analyze?task={self.tid}'
        seen = []
        def brain(system, user, **kwargs):
            seen.append(user)
            return json.dumps({'event': 3, 'hypothesis': 'A missing field may affect Gail Moreno.',
                               'check': 'Check the schema with gail@vendor.example.'})
        with mock.patch('taskuary.llm.build_llm', return_value=brain):
            for h in (AGENT, STRANGER): self.assertEqual(_post(path, {}, h).status_code, 403)
            self.assertEqual(_post('/api/bug-report/analyze?task=9999', {}).status_code, 404)
            self.assertEqual(seen, [])
            res = _post(path, {}).json()
        self.assertEqual(len(seen), 1)
        self.assertIn('3. shell failed (invalid input)', seen[0])
        self.assertIn('AI hypothesis', res['text'])
        self.assertIn('Check the schema', res['text'])
        for value in ('hunter22', 'Gail', 'Omar', 'gail@', 'pay.py', 'KeyError', 'invoice', '1950'):
            self.assertNotIn(value, seen[0] + res['text'])

    def test_unavailable_or_invented_event_falls_back_to_observations(self):
        for brain in (mock.Mock(side_effect=RuntimeError('private')), lambda *a, **kw: 'invalid',
                      lambda *a, **kw: '{"event":9999,"hypothesis":"private","check":"private"}'):
            out = bugreport.diagnose(self.s, self.tid, brain)
            self.assertIn('shell failed', out['text'])
            self.assertTrue(out['note'])
            self.assertNotIn('private', str(out))

    def test_empty_task_and_untrusted_tool_name(self):
        task = self.s.create_task({'Title': 'Empty', 'Kind': 'task', 'Status': 'open'}, 'owner')
        brain = mock.Mock()
        self.assertFalse(bugreport.diagnose(self.s, task, brain)['text'])
        brain.assert_not_called()
        rows = [{'kind': 'turn', 'steps': [{'k': 'tool', 'name': 'Alice', 'status': 'private',
                                             'output': 'ERROR timeout for Alice'}]}]
        self.assertEqual(list(bugreport._signals(rows)), ['turn began', 'other tool failed (timeout)'])

    def test_it_says_what_the_agent_did_with_what_is_private_taken_out(self):
        x = self.get().json()['text']
        for want in ('python rows.py', 'python pay.py', 'Traceback: KeyError total', 'is owed one invoice', 'failed', 'Taskuary '): self.assertIn(want, x)
        for no in ('Gail', 'gail@vendor.example', 'hunter22', 'late invoice by Friday'): self.assertNotIn(no, x)

    def test_what_a_call_read_or_wrote_is_said_by_its_size_for_no_scrub_knows_who_is_in_it(self):
        x = self.get().json()['text']
        self.assertNotIn('Omar', x); self.assertIn('characters, left out', x)

    def test_the_scripts_own_words_are_never_scrubbed(self):
        self.assertIn('TURN · done', self.get().json()['text'])                # ...though a task here is titled "Done"

    def test_detailed_script_keeps_code_and_exit_status_and_scrubs_card_and_model_labels(self):
        rows = [{'kind': 'turn', 'speaker': 'Example AI / Gail Moreno', 'state': 'done',
                 'steps': [{'k': 'tool', 'name': 'Bash', 'args': {'command': 'python check.py'},
                            'exit_code': 2, 'output': 'missing file for gail@vendor.example'}],
                 'cards': [{'kind': 'card', 'what': 'Email Gail Moreno', 'status': 'pending'}]}]
        with mock.patch.object(chatlog, 'read', return_value={'items': rows}):
            text = self.get().json()['text']
        for word in ('Example AI', '1. TOOL Bash', 'exit 2', 'python check.py', 'missing file', 'CARD Email'):
            self.assertIn(word, text)
        for word in ('Gail', 'vendor.example'): self.assertNotIn(word, text)

    def test_a_task_no_agent_worked_says_so(self):
        self.assertIn('No agent has worked on this task yet', self.get(tid=self.s.create_task({'Title': 'Pay the invoice', 'Kind': 'task', 'Status': 'open'}, 'owner')).json()['text'])

    def test_whose_repository_it_is_goes_too(self):
        chatlog.put(self.s, self.tid, 'line', 'l-2', {'text': 'merge from northwind/feat-totals', 'at': 200.0})
        with mock.patch('taskuary.terminal.known_repos', return_value=['northwind/ledger']): x = self.get().json()['text']
        self.assertNotIn('northwind', x); self.assertIn('feat-totals', x)

    def test_the_ai_calls_are_named_by_their_gateways_id_in_the_script_and_in_the_report(self):
        i = '3f6b1c9e-8a44-4f0e-9d3b-2f1c7a5e9b10'
        self.s.add_gateway_call(i, 500, 'neon', 'connector:7', self.tid); self.s.add_gateway_call('another-tasks', 200, 'neon', 'connector:7', self.tid + 1)
        x = self.get().json()['text']
        self.assertIn(f'500  neon  {i}', x); self.assertNotIn('another-tasks', x)
        with mock.patch.object(bugreport, '_ask', return_value={}): self.assertIn(i, _post('/api/bug-report/draft', CLIENT).json()['env'])

    def test_a_scrub_that_fails_gives_nothing_and_no_session_reaches_it(self):
        with mock.patch.object(bugreport, 'private_strings', side_effect=RuntimeError('x')): r = self.get()
        self.assertEqual((r.status_code, r.json()['detail']), (422, bugreport.SAFE_MSG))
        for h in (AGENT, STRANGER): self.assertEqual(self.get(h).status_code, 403)
        self.assertEqual(self.get(tid=9999).status_code, 404)
