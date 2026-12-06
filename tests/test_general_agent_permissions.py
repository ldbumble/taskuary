"""A general agent can do what the CLI agent can, unless the owner narrows it (the owner, 2026-10-05: "they should be
like any agent that can do things ... permissions should be the same as cli agent by default unless edited").

It was born read-only by inheritance - the mail classifier's lockdown, loosened once to a research grant - so it was
told to use the owner's connections (/api/tools/run) while holding no tool that could POST to them. The connection's
own Authority is the dial for what an agent may change there; SQL at 'read' now really is read.
"""
import json
import unittest
from unittest import mock

from fastapi.testclient import TestClient

from taskuary import config, general, reports, server, terminal
from taskuary.store import MemoryStore


def task(store): return store.create_task({'Title': 'Fix his access', 'Kind': 'general', 'Status': 'open'}, 'owner')


def a_claude(test):
    """Claude Code connected as a brain - a CLI tool in config.toml's cli_connections, never a profile row."""
    from taskuary import agents
    real, conns = config.load, {'claude': {'cmd': 'claude', 'args': ['-p', '--dangerously-skip-permissions']}}
    for p in (mock.patch.object(config, 'load', side_effect=lambda: {**real(), 'cli_connections': conns}),
              mock.patch.object(agents, 'connection_brains', getattr(agents.connection_brains, 'real', agents.connection_brains))):
        p.start(); test.addCleanup(p.stop)


def turn(store, tid, reply='ok', hands=None):
    if hands: store.set_setting('general_agent_hands', hands, 'test')
    seen = {}
    def run_cli(profile, prompt, trace, resume=None, **kwargs):
        args = list(profile.get('args') or [])
        flag = next((f for f in ('--append-system-prompt-file', '--system-prompt-file') if f in args), None)
        system = open(args[args.index(flag) + 1], encoding='utf-8').read() if flag else ''
        seen.update(profile=profile, prompt=f'{system}\n\n{prompt}', env={**(profile.get('env') or {}), **(kwargs.get('extra_env') or {})})
        return reply, None, None
    with mock.patch.dict(terminal.SESSIONS, {}, clear=True), mock.patch('taskuary.agents.run_cli', side_effect=run_cli):
        s = general.start_session(store, tid, pick='cli:claude')
        s.send_prompt('Grant him the Financial role', pick='cli:claude')
    return seen


class TheDefaultIsTheCliAgentsOwnHandsTests(unittest.TestCase):
    def test_by_default_a_general_agent_keeps_the_cli_profiles_permissions(self):
        store = MemoryStore(); a_claude(self)
        args = turn(store, task(store))['profile']['args']
        self.assertIn('--dangerously-skip-permissions', args)
        self.assertNotIn('--allowedTools', args)

    def test_it_works_in_a_folder_of_its_own_and_knows_who_it_is(self):
        store = MemoryStore(); a_claude(self)
        seen = turn(store, task(store))
        self.assertTrue(seen['profile'].get('cwd'))
        self.assertEqual(seen['env'].get('TASKUARY_TOKEN'), config.load()['server'].get('agent_token'))
        self.assertTrue(seen['env'].get('TASKUARY_URL'))

    def test_it_is_told_which_systems_it_may_use_and_how(self):
        store = MemoryStore(); a_claude(self)
        store.save_connector({'Type': 'mssql', 'Name': 'SQL Server', 'Active': 1, 'Roles': 'report,tool', 'Scope': 'read', 'Secret': 'stand-in'}, 'test')   # ...signed in
        tid = task(store); prompt = turn(store, tid)['prompt']
        # ...FOUND ON DEMAND (walk 9, 2026-11-23: the Company Hub's tools rode every task): a session with Taskuary's tools asks list_systems,
        # and is told there how - by Taskuary's own run_system, never a curl the shell gate holds (2026-11-12)
        self.assertNotIn('SQL Server', prompt)
        from taskuary import agenttools
        listed = agenttools.call(store, tid, 'list_systems', {}, {})
        self.assertIn('SQL Server', listed); self.assertIn('Call one with run_system', listed)
        self.assertIn('authority read', listed)          # so a write is proposed rather than attempted

    def test_look_only_takes_the_hands_away(self):
        store = MemoryStore(); a_claude(self)
        args = turn(store, task(store), hands='look')['profile']['args']
        self.assertNotIn('--dangerously-skip-permissions', args)


class AChatCanProposeTests(unittest.TestCase):
    def test_a_proposal_in_the_chats_reply_is_queued_for_the_owner(self):
        store = MemoryStore(); a_claude(self); tid = task(store)
        turn(store, tid, reply='I need your yes for the grant.\nTASKUARY-PROPOSE {"action": "run_tool", "type": "mssql", '
                                '"query": "INSERT INTO dbo.UserRoles VALUES (1, 2)"}')
        waiting = store._rows("SELECT * FROM review WHERE TaskId=? AND Kind='action' AND Status='pending'", (tid,))
        self.assertEqual(len(waiting), 1)


class FakeCursor:
    def __init__(self, cx): self.cx, self.description = cx, [('n',)]
    def execute(self, q): self.cx.ran.append(q); return self
    def fetchmany(self, n): return [(1,)]


class FakeCx:
    def __init__(self): self.ran, self.committed, self.rolled = [], 0, 0
    def cursor(self): return FakeCursor(self)
    def commit(self): self.committed += 1
    def rollback(self): self.rolled += 1
    def __enter__(self): return self
    def close(self): pass
    def __exit__(self, *a):
        if not a[0]: self.commit()                    # pyodbc commits on a clean exit - which was the hole


class SqlReadIsReadTests(unittest.TestCase):
    def run_tool(self, store, body, scope=None):
        cid = store.save_connector({'Type': 'mssql', 'Name': 'SQL Server', 'Active': 1, 'Roles': 'report,tool',
                                    'ConfigJson': json.dumps({'server': 'db.example', 'database': 'UserDb', 'driver': 'ODBC Driver 18 for SQL Server'}),
                                    **({'Scope': scope} if scope else {})}, 'test')
        cx = FakeCx()
        with mock.patch.object(server, 'store', store), mock.patch('taskuary.mssql._connect', return_value=cx):
            out = TestClient(server.app).post('/api/tools/run', json={'type': 'mssql', 'connector_id': cid, **body}).json()
        return out, cx

    def test_at_read_a_batch_that_writes_is_refused(self):
        # M3: rollback cannot take back a sent mail or DDL, so a read-level card runs ONE SELECT and never sends the batch
        out, cx = self.run_tool(MemoryStore(), {'query': 'INSERT INTO t VALUES (1); SELECT 1 AS n'}, scope='read')
        self.assertFalse(out['ok'], out); self.assertIn('one statement', json.dumps(out))
        self.assertEqual(cx.committed, 0, 'a read-level connection committed a write')

    def test_at_read_a_select_runs_and_is_rolled_back(self):
        out, cx = self.run_tool(MemoryStore(), {'query': 'SELECT 1 AS n'}, scope='read')
        self.assertTrue(out['ok'], out); self.assertGreaterEqual(cx.rolled, 1); self.assertEqual(cx.committed, 0)

    def test_the_caller_cannot_ask_for_a_commit(self):
        out, cx = self.run_tool(MemoryStore(), {'query': 'INSERT INTO t VALUES (1); SELECT 1 AS n', '_write': True, 'write': True}, scope='read')
        self.assertEqual(cx.committed, 0)

    def test_at_write_the_owner_raised_it_commits(self):
        out, cx = self.run_tool(MemoryStore(), {'query': 'INSERT INTO t VALUES (1); SELECT 1 AS n'}, scope='write')
        self.assertTrue(out['ok'], out); self.assertEqual(cx.committed, 1)

    def test_the_card_that_was_checked_is_the_card_that_runs(self):
        s = MemoryStore()
        card = lambda host, scope: s.save_connector({'Type': 'mssql', 'Name': host, 'Active': 1, 'Roles': 'report,tool', 'Scope': scope,
                                                     'ConfigJson': json.dumps({'server': host, 'database': 'UserDb',
                                                                               'driver': 'ODBC Driver 18 for SQL Server'})}, 'test')
        for o in s.connectors_by_type('mssql'): s.save_connector({'ConnectorId': o['ConnectorId'], 'Active': 0}, 'test')
        card('admin.northwind.example', 'admin'); ro = card('readonly.northwind.example', 'read')
        seen, cx = [], FakeCx()
        def connect(cs, *a, **k): seen.append(next(h for h in ('admin.', 'readonly.') if h in cs)); return cx
        with mock.patch.object(server, 'store', s), mock.patch('taskuary.mssql._connect', connect):
            out = TestClient(server.app).post('/api/tools/run', json={'type': 'mssql', 'connector_id': ro,
                                                                      'query': 'SELECT 1 AS n'}).json()
        self.assertTrue(out['ok'], out)
        self.assertEqual(seen, ['readonly.'])
        self.assertEqual(cx.committed, 0)

    def test_a_report_never_writes(self):
        cx = FakeCx()
        with mock.patch('taskuary.mssql._connect', return_value=cx):
            reports.run_mssql({'server': 'db.example', 'database': 'UserDb', 'driver': 'ODBC Driver 18 for SQL Server', 'query': 'SELECT 1 AS n'})
        self.assertEqual(cx.committed, 0)

    @unittest.skipUnless(__import__('importlib.util').util.find_spec('sqlalchemy'), 'sqlalchemy is the db extra, not installed here')
    def test_a_url_card_reads_and_rolls_back_on_a_real_engine(self):
        # a real SQLAlchemy engine, not a fake: the read road called Connection.rollback(), which 1.4 does not have
        import os, sqlite3, tempfile
        from taskuary import db
        d = tempfile.mkdtemp(); fn = os.path.join(d, 'ap.db')
        with sqlite3.connect(fn) as c: c.executescript('create table t(n int); insert into t values (1);')
        url = 'sqlite:///' + fn.replace(os.sep, '/')
        self.assertEqual(db.run_query({'conn_str': url, 'query': 'SELECT n FROM t'}, 5), [{'n': 1}])
        self.assertTrue(db.test({'conn_str': url})['ok'])
        db._rows_sqlalchemy(url, 'DELETE FROM t RETURNING n', 5)
        self.assertEqual(db.run_query({'conn_str': url, 'query': 'SELECT count(*) AS c FROM t'}, 5), [{'c': 1}], 'a read committed a write')
        db._rows_sqlalchemy(url, 'DELETE FROM t RETURNING n', 5, write=True)
        self.assertEqual(db.run_query({'conn_str': url, 'query': 'SELECT count(*) AS c FROM t'}, 5), [{'c': 0}])


class TheBriefNamesRealToolsTests(unittest.TestCase):
    def test_each_system_lists_the_tool_types_it_runs_not_its_card_type(self):
        """A general agent searched the Company Hub with type "handbook" - the card - and got "unknown tool type: handbook":
        the brief named the card, and the tools on it are handbook_search, handbook_write... (2026-10-05)."""
        from taskuary import docsync, reports
        store = MemoryStore()
        brief = docsync.agent_systems(store)
        hub = next(l for l in brief.splitlines() if l.startswith('- ') and 'handbook' in l)
        self.assertIn('handbook_search', hub)
        for t in [w.strip(' ,)') for w in hub.split('tools:')[1].split(',')]:
            self.assertIn(t.split()[0], reports.REGISTRY, t)

    def test_a_session_with_taskuary_s_tools_is_told_to_call_a_system_with_them_never_with_curl(self):
        """The recorded walk, 2026-11-12: a session with run_system read "Call one: curl ..." too, ran the curl, and the shell gate held it as
        data sent to a web address - an Approve card for a read of the owner's own database."""
        from taskuary import docsync
        store = MemoryStore()
        tooled, shell = docsync.agent_systems(store, True), docsync.agent_systems(store, False)
        self.assertIn('Call one with run_system', tooled); self.assertNotIn('curl', tooled)
        self.assertIn('Call one: curl', shell); self.assertNotIn('run_system {', shell)
