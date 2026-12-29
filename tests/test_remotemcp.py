"""A VENDOR'S OWN REMOTE MCP SERVER (remotemcp.py, the owner 2026-11-08): the catalogue's `mcp` rows, added to the agent CLIs here and signed
in to with one press - every command stood in for, nothing installed and nothing reached."""
import json, tempfile, unittest
from pathlib import Path
from unittest import mock
from urllib.parse import urlparse

from taskuary import connectorcatalog, remotemcp as rm, sendfilter, videotools as vt
from taskuary.store import MemoryStore

EXE = {'claude': r'C:\bin\claude.exe', 'codex': r'C:\bin\codex.exe', 'git': 'git', 'uv': r'C:\bin\uv.exe', 'ffmpeg': r'C:\bin\ffmpeg.exe'}


class Machine:
    "A computer as the card sees it: which programs are here, which servers each CLI has, and a skills folder of its own."
    def __init__(self, have=EXE, claude=(), codex=()):
        self.have, self.servers, self.ran = dict(have), {'claude': set(claude), 'codex': set(codex)}, []
        self.root = Path(tempfile.mkdtemp(prefix='tq-skills-'))
    def run(self, argv, cwd=None, timeout=0):
        self.ran.append((list(argv), cwd))
        if argv[1:3] == ['mcp', 'add']: self.servers['claude' if 'claude' in argv[0] else 'codex'].add(argv[-2] if 'claude' in argv[0] else argv[3])
        if argv[1] == 'clone': (Path(argv[-1])).mkdir(parents=True); (Path(argv[-1]) / 'SKILL.md').write_text('x')
        return 0, 'ok'
    def __enter__(self):
        self.ps = [mock.patch.object(rm, '_which', side_effect=lambda c: self.have.get(c, '')),
                   mock.patch.object(vt, 'skills_root', return_value=self.root),
                   mock.patch.object(sendfilter, 'claude_servers', side_effect=lambda: {n: {} for n in self.servers['claude']}),
                   mock.patch.object(sendfilter, 'codex_servers', side_effect=lambda: {n: {} for n in self.servers['codex']}),
                   mock.patch.object(rm, 'signed_in', side_effect=lambda c, n: (c, n) in self.signed),
                   mock.patch.object(rm, 'sign_in_held', return_value='')]           # ...Taskuary's own sign-in: test_oauth's McpServersSignIn
        self.signed = set()
        for p in self.ps: p.start()
        return self
    def __exit__(self, *a):
        for p in self.ps: p.stop()


class TheMcpRoad(unittest.TestCase):
    def test_each_cli_gets_its_own_spelling(self):
        self.assertEqual(rm.add_argv('claude', 'claude', 'invideo', 'https://mcp.invideo.io/mcp'),
                         ['claude', 'mcp', 'add', '--transport', 'http', '--scope', 'user', 'invideo', 'https://mcp.invideo.io/mcp'])
        self.assertEqual(rm.add_argv('codex', 'codex', 'invideo', 'https://mcp.invideo.io/mcp'),
                         ['codex', 'mcp', 'add', 'invideo', '--url', 'https://mcp.invideo.io/mcp'])

    def test_add_registers_where_missing_keeps_it_for_the_send_filter_and_turns_the_card_on(self):
        s = MemoryStore()
        with Machine(claude={'descript'}) as m:                          # already in Claude Code, not in Codex
            self.assertFalse(rm.state(s, 'descript')['ready'])            # ...so Add still has Codex to do
            out = rm.add(s, 'descript', runner=m.run)
        self.assertEqual([a[0] for a, _ in m.ran], [EXE['codex']])        # only the CLI that lacked it was touched
        self.assertEqual(m.ran[0][0][1:], ['mcp', 'add', 'descript', '--url', 'https://api.descript.com/v2/mcp'])
        self.assertTrue(out['ready'] and all(v['added'] for v in out['clis'].values()))
        self.assertIn('codex mcp login descript', ' '.join(out['sign_in']))
        self.assertEqual(json.loads(s.get_setting(sendfilter.OVERRIDES))['descript/*'], 'keep')
        self.assertTrue(s.get_connector_by_type('descript')['Active'])
        with Machine(claude={'descript'}, codex={'descript'}), self.assertRaisesRegex(RuntimeError, 'not connected to Taskuary'):
            rm.test(s, 'descript')

    def test_no_agent_cli_here_says_so_and_adds_nothing(self):
        s = MemoryStore()
        with Machine(have={}) as m:
            st = rm.add(s, 'invideo', runner=m.run)
            with self.assertRaises(RuntimeError): rm.test(s, 'invideo')
        self.assertEqual((m.ran, st['ready'], st['missing']), ([], False, ['Claude Code or Codex on this computer']))
        self.assertFalse(s.get_setting(sendfilter.OVERRIDES))
        self.assertFalse(s.get_connector_by_type('invideo')['Active'])

    def test_the_demo_shows_nobodys_machine_and_installs_nothing(self):
        with mock.patch('taskuary.demo.enabled', return_value=True), Machine(claude={'opusclip'}) as m:
            self.assertEqual((rm.state(MemoryStore(), 'opusclip')['clis'], rm.state(MemoryStore(), 'opusclip')['demo']), ({}, True))
            with self.assertRaises(RuntimeError): rm.add(MemoryStore(), 'opusclip', runner=m.run)
        self.assertEqual(m.ran, [])


class SignInOnePress(unittest.TestCase):
    "The card's Sign in: each CLI that has the server runs its own `mcp login` (the browser opens), and the card says Signed in once it is."
    class P:
        def __init__(self): self.rc = None
        def poll(self): return self.rc
        def kill(self): self.rc = -9

    def setUp(self): rm.LOGINS.clear()

    def test_dropbox_only_opens_missing_terminal_logins(self):
        s, started = MemoryStore(), []
        cid = s.get_connector_by_type('dropbox')['ConnectorId']
        with Machine(claude={'dropbox'}, codex={'dropbox'}) as machine, mock.patch('taskuary.oauth.start') as direct:
            machine.signed.add(('codex', 'dropbox'))
            result = rm.sign_in(s, 'dropbox', start=lambda args: started.append(args) or self.P(), cid=cid)
        direct.assert_not_called()
        self.assertEqual(started, [[EXE['claude'], 'mcp', 'login', 'dropbox']])
        self.assertTrue(result['terminal_only'])
        self.assertNotIn('held', result)
        self.assertFalse(connectorcatalog.is_connected(s.get_connector(cid)))

    def test_tool_reads_the_selected_account(self):
        s = MemoryStore()
        first = s.get_connector_by_type('github_mcp')['ConnectorId']
        s.save_connector({'ConnectorId': first, 'Secret': 'example'}, 'owner')
        with mock.patch.object(s, 'get_connector', return_value={'ConnectorId': 987, 'Type': 'github_mcp'}) as selected:
            self.assertFalse(rm.held_state(s, 'github_mcp', 987)['signed_in'])
            selected.assert_called_with(987, with_secret=True)

    def test_one_press_starts_each_clis_login_once_and_the_card_says_signed_in(self):
        s, started = MemoryStore(), []
        start = lambda argv: started.append(argv) or self.P()
        with Machine(claude={'descript'}, codex={'descript'}) as m:
            m.signed.add(('codex', 'descript'))                                  # Codex is signed in already
            out = rm.sign_in(s, 'descript', start=start)
            self.assertEqual(started, [[EXE['claude'], 'mcp', 'login', 'descript']])
            self.assertEqual((out['said'], out['clis']['claude']['signing_in']), (['Claude Code: sign-in opened in your browser'], True))
            self.assertEqual(rm.sign_in(s, 'descript', start=start)['said'], ['The sign-in is open in your browser'])    # never twice
            rm.LOGINS[('claude', 'descript')][0].rc = 0; m.signed.add(('claude', 'descript'))
            st = rm.state(s, 'descript')
            self.assertTrue(all(v['signed_in'] and not v['signing_in'] for v in st['clis'].values()))
            self.assertEqual((st['sign_in'], rm.sign_in(s, 'descript', start=start)['said']), ([], ['Already signed in']))
        self.assertEqual(len(started), 1)

    def test_nothing_added_nothing_signs_in_and_a_left_page_is_let_go(self):
        with Machine() as m:
            self.assertEqual(rm.sign_in(MemoryStore(), 'invideo', start=lambda a: 1 / 0)['said'], ['Add it first - there is nothing to sign in to yet'])
        p = rm.LOGINS[('claude', 'x')] = (self.P(), 0)
        self.assertFalse(rm.signing_in('claude', 'x')); self.assertEqual(p[0].rc, -9)

    def test_only_the_owner_presses_it_and_the_demo_signs_in_nothing(self):
        from taskuary import guard
        self.assertTrue(guard.denied('POST', '/api/connectors/7/tool/sign-in'))
        with mock.patch('taskuary.demo.enabled', return_value=True), self.assertRaises(RuntimeError): rm.sign_in(MemoryStore(), 'opusclip')

    def test_the_clis_own_record_says_who_is_signed_in(self):
        d = Path(tempfile.mkdtemp(prefix='tq-claude-'))
        (d / '.credentials.json').write_text(json.dumps({'mcpOAuth': {'descript|ab12': {'serverName': 'descript', 'accessToken': 't'},
                                                                      'invideo|cd34': {'serverName': 'invideo', 'accessToken': ''}}}))
        with mock.patch('taskuary.climodels.claude_home', return_value=d):
            self.assertEqual((rm.signed_in('claude', 'descript'), rm.signed_in('claude', 'invideo')), (True, False))
        with mock.patch('taskuary.climodels.claude_home', return_value=d / 'none'): self.assertIsNone(rm.signed_in('claude', 'descript'))
        listed = json.dumps([{'name': 'descript', 'auth_status': 'o_auth'}, {'name': 'invideo', 'auth_status': 'not_logged_in'}])
        with mock.patch('taskuary.spawn.run', return_value=mock.Mock(stdout=listed)) as run, mock.patch.object(rm, '_which', return_value='codex'):
            self.assertEqual((rm.signed_in('codex', 'descript'), rm.signed_in('codex', 'invideo')), (True, False))
        self.assertEqual(run.call_args[0][0], ['codex', 'mcp', 'list', '--json'])


class TheTableIsTheCatalogue(unittest.TestCase):
    "Every server is a working catalogue card with a title, an https URL and the vendor's own page it was read off, and each CLI is told it right."
    def test_openseo_uses_workspace_sign_in_for_both_agent_clis(self):
        from taskuary import oauth
        url = 'https://app.openseo.so/mcp'
        self.assertEqual(rm.MCPS['openseo'], ('OpenSEO', url))
        self.assertEqual(set(rm.clis_for('openseo')), {'claude', 'codex'})
        spec = oauth.spec('openseo')
        self.assertEqual(spec['discover'], url)
        self.assertTrue(spec['pkce'])
        self.assertEqual(spec['token_params']['resource'], url)

    def test_every_row_is_a_working_card_with_an_https_url(self):
        self.assertGreaterEqual(len(rm.MCPS), 40)
        for t, (title, url) in rm.MCPS.items():
            c = connectorcatalog.by_type(t)
            self.assertTrue(title.strip() and c and c['planned'] is False and c['title'] == title, t)
            self.assertEqual(urlparse(url).scheme, 'https', t); self.assertTrue(urlparse(url).netloc, t)
            self.assertEqual(urlparse(c['mcp']['docs']).scheme, 'https', t)
            self.assertNotIn('with Sign in', c['desc'], t)
            self.assertNotIn('Add puts', c['desc'], t)
            self.assertFalse(connectorcatalog.is_connected({'Type': t, 'Active': 1, 'LastSyncAt': 'yesterday'}), t)
            self.assertTrue(connectorcatalog.is_connected({'Type': t, 'Active': 1, 'HasSecret': True}), t)
            self.assertRegex(t, r'^[a-z][a-z0-9_]*$')                     # the type is the CLI's server name

    def test_one_card_per_system(self):
        """A vendor's MCP entry for a system that has a card of its own names that card (`system`), and the page draws the two as one
        (connectorCatalog.oneCardPerSystem): "Airtable" and "Airtable MCP" side by side read as two products (the owner, 2026-11-10)."""
        cards = connectorcatalog.cards()
        by_type = {c['type']: c for c in cards}
        by_title = {c['title'].lower(): c['type'] for c in cards if not c.get('mcp')}
        for c in cards:
            if not c.get('mcp'): self.assertNotIn('system', c, c['type']); continue
            # ...named for the system at the source, never for its road (the owner, 2026-11-10): the type is the CLI's server name
            self.assertFalse(c['title'].endswith(' MCP'), c['type'])
            base = c['type'][:-4] if c['type'].endswith('_mcp') else None
            if (same := base if base in by_type else by_title.get(c['title'].lower())): self.assertEqual(c.get('system'), same, c['type'])
            if c.get('system'): self.assertFalse(by_type[c['system']].get('mcp') or by_type[c['system']].get('planned'), c['type'])
        # ...and a system under two names is one card too (the owner, 2026-11-10: "yes merge basecampe with mcp")
        self.assertEqual((by_type['basecamp']['system'], by_type['atlassian']['system']), ('basecamp_todos', 'jira'))
        systems = [c['system'] for c in cards if c.get('system')]
        self.assertEqual(len(systems), len(set(systems)), 'one MCP entry per system')
        self.assertGreaterEqual(len(systems), 22)

    def test_no_entry_is_connected_without_a_connection_row(self):
        "The catalogue says what a card IS, never that it is on: connected is read off the owner's own row, and a seeded one is off."
        for c in connectorcatalog.cards():
            self.assertFalse({'Active', 'HasSecret', 'connected', 'state', 'LastSyncAt'} & set(c), c['type'])
        rows = [r for r in MemoryStore().list_connectors() if r['Type'] in rm.MCPS]
        self.assertTrue(rows and not any(connectorcatalog.is_connected(r) for r in rows))

    def test_every_row_is_seeded_and_rides_this_road(self):
        have = {c['Type'] for c in MemoryStore().list_connectors()}
        self.assertEqual(sorted(set(rm.MCPS) - have), [])
        self.assertTrue(all(rm.road(t) in (rm, vt) for t in rm.MCPS))
        self.assertIs(rm.road('vidova'), vt); self.assertIs(rm.road('notion_mcp'), rm); self.assertIsNone(rm.road('outlook'))

    def test_add_and_sign_in_argv_for_every_row(self):
        for t, (_, url) in rm.MCPS.items():
            if t in rm.HEADERS: continue                                  # TokenServers below
            s, started = MemoryStore(), []
            with Machine() as m:
                out = rm.road(t).add(s, t, runner=m.run)
                self.assertEqual([a for a, _ in m.ran[:2]], [[EXE['claude'], 'mcp', 'add', '--transport', 'http', '--scope', 'user', t, url],
                                                             [EXE['codex'], 'mcp', 'add', t, '--url', url]], t)
                self.assertEqual(json.loads(s.get_setting(sendfilter.OVERRIDES))[f'{t}/*'], 'keep')
                rm.LOGINS.clear()
                rm.sign_in(s, t, start=lambda argv: started.append(argv) or SignInOnePress.P())
            self.assertEqual(started, [[EXE['claude'], 'mcp', 'login', t], [EXE['codex'], 'mcp', 'login', t]], t)
            self.assertTrue(all(v['added'] for v in out['clis'].values()), t)
        rm.LOGINS.clear()

    def test_the_card_test_branch_and_the_page_reach_them(self):
        from taskuary import channels
        s = MemoryStore(); cid = s.get_connector_by_type('notion_mcp')['ConnectorId']
        with Machine(claude={'notion_mcp'}, codex={'notion_mcp'}):
            out = channels.test_connector(s, cid)
        self.assertFalse(out['ok'], out); self.assertIn('Connect', out['detail'])
        native = connectorcatalog.by_type('notion')
        self.assertFalse(native.get('mcp') or native['planned'])          # the Notion feed card stays as it was, beside its server



class TokenServers(unittest.TestCase):
    "GitHub, PagerDuty, Smartsheet, Wrike: the card's token rides the header the vendor names, into Claude Code only, and is never said back."
    def test_the_four_and_their_headers(self):
        self.assertEqual(sorted(rm.HEADERS), ['github_mcp', 'pagerduty_mcp', 'smartsheet_mcp', 'wrike_mcp'])
        self.assertEqual(rm.HEADERS['pagerduty_mcp'], 'Authorization: Token token={token}')

    def test_no_token_adds_nothing_then_the_token_rides_the_header(self):
        s = MemoryStore(); c = s.get_connector_by_type('github_mcp')
        with Machine() as m:
            st = rm.state(s, 'github_mcp')
            self.assertEqual((list(st['clis']), st['token'], st['missing']), (['claude'], True, ['your token on this card']))
            self.assertIn('token on the card', rm.add(s, 'github_mcp', runner=m.run)['said'][0]); self.assertEqual(m.ran, [])
            s.save_connector({'ConnectorId': c['ConnectorId'], 'Secret': 'ghp_secret123'}, 't')
            leak = lambda argv, cwd=None, timeout=0: (m.run(argv, cwd, timeout), (1, f'Added header {argv[-1]}'))[1]
            out = rm.add(s, 'github_mcp', runner=leak)
        self.assertEqual(m.ran[0][0], [EXE['claude'], 'mcp', 'add', '--transport', 'http', '--scope', 'user', 'github_mcp',
                                       'https://api.githubcopilot.com/mcp/', '--header', 'Authorization: Bearer ghp_secret123'])
        self.assertEqual(len(m.ran), 1)                                         # Codex is never handed it
        self.assertNotIn('ghp_secret123', json.dumps(out)); self.assertIn('…', out['said'][0])
        with Machine(claude={'github_mcp'}):
            self.assertTrue(rm.state(s, 'github_mcp')['clis']['claude']['signed_in'])
            with self.assertRaisesRegex(RuntimeError, 'token'): rm.sign_in(s, 'github_mcp')


class Vendor:
    "A vendor's MCP server as Taskuary's session opens it (mcp._session): what each session was opened with, and every call it got."
    TOOLS = [{'name': 'list_issues', 'description': 'List issues', 'annotations': {'readOnlyHint': True}, 'inputSchema': {'type': 'object'}},
             {'name': 'create_issue', 'description': 'Open an issue', 'inputSchema': {'type': 'object'}}]
    def __init__(self): self.opened, self.calls = [], []
    def __call__(self, cfg):
        self.opened.append(cfg); v = self
        class S:
            def list_tools(self): return Vendor.TOOLS
            def call_tool(self, name, args=None): v.calls.append((name, args)); return {'content': [{'type': 'text', 'text': f'{name} said ok'}]}
            def close(self): pass
        return S()


class AtOurDoor(unittest.TestCase):
    """THE KEY STAYS IN TASKUARY (the owner, 2026-12-08: "yes sign in the agents too, close the key-file hole"): a walled agent reaches a vendor's
    MCP server only at Taskuary's door (/api/mcp?via=), which opens it with the card's own sign-in - a read runs, a write is his card and runs
    at his press, another task's session is refused - and no config an agent reads holds the key."""
    def setUp(self):
        from fastapi.testclient import TestClient
        from taskuary import config, guard, server
        self.s, self.srv, self.guard, self.c = MemoryStore(), config.load()['server'], guard, TestClient(server.app)
        self.tid = self.s.create_task({'Title': 'Triage the ledger bugs', 'Kind': 'general', 'Status': 'open', 'OriginBase': 'owner'}, 'owner')
        cid = self.s.get_connector_by_type('github_mcp')['ConnectorId']
        self.s.save_connector({'ConnectorId': cid, 'Secret': 'ghp_secret123', 'Active': 1}, 'owner')
        self.v = Vendor()
        self.ps = [mock.patch.object(server, 'store', self.s), mock.patch('taskuary.mcp._session', self.v),
                   mock.patch('taskuary.sendfilter._brain', return_value=None)]
        for p in self.ps: p.start()
    def tearDown(self):
        for p in self.ps: p.stop()
    def hdr(self, tid): return {'X-Taskuary-Token': self.srv['agent_token'], self.guard.TASK_HDR: self.guard.task_proof(self.srv, tid)}
    def rpc(self, method, params=None, tid=None, n=[0]):
        n[0] += 1
        return self.c.post(f'/api/mcp?task={self.tid}&via=github_mcp', headers=self.hdr(tid or self.tid),
                           json={'jsonrpc': '2.0', 'id': n[0], 'method': method, **({'params': params} if params else {})})

    def test_a_read_runs_with_the_cards_key_and_a_write_is_his_card_that_runs_at_his_press(self):
        from taskuary import verdicts
        listed = self.rpc('tools/list').json()['result']['tools']
        self.assertEqual([t['name'] for t in listed], ['list_issues', 'create_issue'])
        self.assertEqual(self.v.opened[0]['headers'], {'Authorization': 'Bearer ghp_secret123'})          # ...Taskuary's own sign-in, here
        r = self.rpc('tools/call', {'name': 'list_issues', 'arguments': {'repo': 'northwind/ledger'}}).json()['result']
        self.assertEqual((r['isError'], r['content'][0]['text']), (False, 'list_issues said ok'))
        self.assertEqual(self.v.calls, [('list_issues', {'repo': 'northwind/ledger'})])
        r = self.rpc('tools/call', {'name': 'create_issue', 'arguments': {'repo': 'northwind/ledger', 'title': 'Totals drift'}}).json()['result']
        self.assertEqual(len(self.v.calls), 1, 'a write never runs before his press')
        rv = next(r for r in self.s._rows("SELECT * FROM review WHERE TaskId=? AND Status='pending'", (self.tid,)))
        p = json.loads(rv['DraftText'])
        self.assertEqual((p['action'], p['type'], p['tool'], p['tool_args']), ('run_tool', 'mcp', 'create_issue', {'repo': 'northwind/ledger', 'title': 'Totals drift'}))
        self.assertNotIn('ghp_secret123', json.dumps(p) + json.dumps(r))
        from taskuary import proposals
        self.assertEqual(proposals.tool_words(self.s, p), 'create issue on GitHub')           # ...his card names the tool, never "mcp"
        self.assertTrue(verdicts.decide(self.s, self.s.get_review(rv['ReviewId']), 'approve')['ok'])
        self.assertEqual(self.v.calls[-1], ('create_issue', {'repo': 'northwind/ledger', 'title': 'Totals drift'}))

    def test_two_accounts_of_one_service_are_two_servers_the_tasks_own_profiles_first(self):
        """Of two GitHub accounts an agent was given the first alone: the second, his other profile's, could be reached by none."""
        from taskuary import agenttools, gate, workstreams
        one = self.s.get_connector_by_type('github_mcp')['ConnectorId']
        two = self.s.save_connector({'Type': 'github_mcp', 'Name': 'GitHub (work)', 'Secret': 'ghp_work', 'Active': 1, 'Roles': 'tool', 'ConfigJson': '{}'}, 'owner')
        self.assertEqual(agenttools.relays(self.s, self.tid), ['github_mcp', f'github_mcp_{two}'])
        ask = lambda via: self.c.post(f'/api/mcp?task={self.tid}&via={via}', headers=self.hdr(self.tid), json={'jsonrpc': '2.0', 'id': 7, 'method': 'tools/list'}).json()
        for via, key in (('github_mcp', 'ghp_secret123'), (f'github_mcp_{two}', 'ghp_work')):
            ask(via); self.assertEqual(self.v.opened[-1]['headers'], {'Authorization': f'Bearer {key}'}, via)
            self.assertEqual(gate._mcp(self.s, 'claude', via, 'create_issue', self.tid, {})[0], gate.ALLOWED, 'judged at our door, never a second card')
        self.assertFalse(gate.at_our_door('github_mcp_mine') or gate.at_our_door('mail_2'), 'his own server is no vendor of ours')
        with mock.patch.object(workstreams, 'of_task', return_value='work'), mock.patch.object(workstreams, 'tagger', return_value=lambda a, c='': 'work' if a == two else 'home'):
            self.assertEqual({k: c['ConnectorId'] for k, c in rm.held(self.s, self.tid).items()}, {'github_mcp': two}, "another profile's is not the task's to use")
        self.assertNotEqual(one, two)

    def test_a_call_that_did_not_run_says_what_else_of_the_service_is_connected(self):
        """The API card said no with the vendor's own server connected beside it: its agent was sent to the website, or told him it could not."""
        from taskuary import reports, server
        api = self.s.save_connector({'Type': 'mercury', 'Name': 'Mercury', 'Secret': 'k', 'Active': 1, 'Roles': 'tool', 'ConfigJson': '{}'}, 'owner')
        call = {'type': 'mercury_read', 'connector_id': api, 'path': '/accounts', 'task_id': self.tid}
        def run():
            with mock.patch.dict(reports.REGISTRY, {'mercury_read': mock.Mock(side_effect=RuntimeError('Mercury answered 500'))}):
                return self.c.post('/api/tools/run', headers=self.hdr(self.tid), json=call).json()['error']
        self.assertNotIn('Also connected', run())
        beside = self.s.get_connector_by_type('mercury_mcp')['ConnectorId']
        self.s.save_connector({'ConnectorId': beside, 'Secret': 'tok', 'Active': 1}, 'owner')
        self.assertIn(f'Also connected: {beside} (', said := run()); self.assertIn('runs mcp', said)

    def test_another_tasks_session_is_refused_and_nothing_is_opened(self):
        other = self.s.create_task({'Title': 'Someone else', 'Kind': 'general', 'Status': 'open', 'OriginBase': 'owner'}, 'owner')
        self.assertEqual(self.rpc('tools/list', tid=other).status_code, 403)
        self.assertEqual(self.rpc('tools/call', {'name': 'list_issues', 'arguments': {}}, tid=other).status_code, 403)
        self.assertEqual((self.v.opened, self.v.calls), ([], []))
        # ...while its own session's is the vendor's server, opened with the key
        self.assertEqual([t['name'] for t in self.rpc('tools/list').json()['result']['tools']], ['list_issues', 'create_issue'])
        # ...and a stranger's session on its own task is refused it too: its token is bound to that task, its tools Taskuary's harmless ones
        st = self.s.create_task({'Title': 'Look at this', 'Kind': 'general', 'Status': 'open', 'OriginBase': 'stranger'}, 'triage')
        r = self.c.post(f'/api/mcp?task={st}&via=github_mcp', headers={'X-Taskuary-Token': self.guard.stranger_token(self.srv, st)},
                        json={'jsonrpc': '2.0', 'id': 9, 'method': 'tools/list'})
        self.assertEqual((r.status_code, len(self.v.opened)), (403, 1))

    def test_each_agents_config_names_our_door_and_holds_no_key(self):
        from taskuary import agenttools, gate, sendfilter
        f = Path(agenttools.claude_config(self.tid, agenttools.relays(self.s, self.tid)))
        servers = json.loads(f.read_text())['mcpServers']
        self.assertEqual(servers['github_mcp']['url'], f'{agenttools.url(self.tid)}&via=github_mcp')
        self.assertNotIn('ghp_secret123', f.read_text())
        x = ' '.join(agenttools.codex_args(self.tid, ['github_mcp']))
        self.assertIn(f'mcp_servers.github_mcp.url="{agenttools.url(self.tid)}&via=github_mcp"', x); self.assertNotIn('ghp_secret123', x)
        # ...and its calls are judged at our door alone: never a second card from the CLI's own gate, never left out by the send filter
        self.assertEqual(gate._mcp(self.s, 'claude', 'github_mcp', 'create_issue', self.tid, {})[0], gate.ALLOWED)
        with mock.patch.object(sendfilter, 'refresh'), mock.patch.object(sendfilter, 'verdicts', return_value=[
                {'server': 'github_mcp', 'blocked': True, 'tools': []}, {'server': 'mail', 'blocked': False, 'tools': [{'name': 'send', 'blocked': True}]}]):
            self.assertEqual(sendfilter.claude_denied(self.s), ['mcp__mail__send'])
        # ...a card off, or with no sign-in held, is no server of the agent's
        self.s.save_connector({'ConnectorId': self.s.get_connector_by_type('github_mcp')['ConnectorId'], 'Active': 0}, 'owner')
        self.assertEqual(agenttools.relays(self.s, self.tid), [])


if __name__ == '__main__':
    unittest.main()
