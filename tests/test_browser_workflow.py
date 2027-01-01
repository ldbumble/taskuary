"""A job done in the browser has to repeat in one.

The walk works: the owner asks for something behind a sign-in, the assistant opens a walk-through
with a browser beside it, the agent drives the page, stops at the credential form, the owner types
it in the pane and hands back. Then the walk is promoted to a daily job - and until now that job
went down the REPORT road, whose CLI is built read-only and with no shell (reports.run_agent), so
`agent-browser` was not there to call and the sign-in the owner had typed was not there to reuse.
The agent that tried said exactly that and refused to save a report it knew would fail (the owner,
2026-09-15: "why can't it save the workflow and browser state for tomorrow? that's the whole idea
of a workflow").

A browser job is now a workflow: dispatched to a real session, whose task carries `needs:browser`,
which is what opens the same named browser restored from the owner's own profile.
"""
import json, os, unittest
from unittest import mock

from taskuary import blackboard, browserview, general, ingest, reports, selfclose, terminal, triage, workflows
from taskuary.store import MemoryStore
from tests.waiting import until


def store():
    s = MemoryStore()
    s.upsert_agent('coding', 'coding', 'cli', '{}')
    s.set_setting('general_auto_enabled', '1', 't'); s.set_setting('coding_auto_enabled', '1', 't')
    return s


def connect_claude(test):
    """Claude Code connected as a brain - a CLI tool in config.toml's cli_connections, never a profile row."""
    from taskuary import agents, config
    real = config.load
    for p in (mock.patch.object(config, 'load', side_effect=lambda: {**real(), 'cli_connections': {'claude': {'cmd': 'claude'}}}),
              mock.patch.object(agents, 'connection_brains', getattr(agents.connection_brains, 'real', agents.connection_brains))):
        p.start(); test.addCleanup(p.stop)


def browser_job(s, **cfg):
    base = {'type': 'agent', 'title': 'Daily time card', 'agent': 'claude', 'browser': True, 'daily_at': '08:00',
            'prompt': 'Open the portal, read today\'s message in the secure area, and report it.'}
    base.update(cfg)
    return s.save_source({'Channel': 'report', 'Address': base['title'], 'Owner': 'o', 'Active': 1, 'ConfigJson': json.dumps(base)}, 'o')


def run_it(s, sid, trigger='schedule'):
    session = mock.Mock()
    with mock.patch.object(general, 'start_session', return_value=session), mock.patch.object(general, 'history', return_value=[]), \
         mock.patch.object(ingest, 'ingest_message'), mock.patch.object(triage, 'classify_intent'), \
         mock.patch.object(blackboard, 'live_count', return_value=0), mock.patch('taskuary.llm.make_cli_llm') as cli,          mock.patch.object(workflows, '_spawn', lambda fn: fn()):      # a workflow starts its agent on a thread; here, inline
        out = reports.run_report_source(s, s.get_source(sid), None, trigger=trigger)
    return out, session, cli


class BrowserJobRepeatsTests(unittest.TestCase):
    def test_a_browser_job_is_a_workflow_even_though_it_only_reads(self):
        s = store(); sid = browser_job(s)
        d = workflows.definition(s, s.get_source(sid))
        self.assertTrue(workflows.is_workflow(s.get_source(sid)))
        self.assertEqual((d['browser'], d['runs_on']), (True, 'general'))
        self.assertFalse(workflows.is_workflow({'type': 'agent', 'prompt': 'read a database'}))     # an ordinary report is still a report

    def test_its_run_asks_for_a_browser_and_is_told_no_rule_of_when_to_stop(self):
        s = store(); sid = browser_job(s)
        out, session, cli = run_it(s, sid)
        t = s.get_task(out['task_id'])
        self.assertTrue(browserview.wanted(t), f"the run task must ask for a browser - Tags={t['Tags']!r}")
        text = session.send_prompt.call_args[0][0]
        self.assertNotIn('BROWSER:', text)                   # ...worked as any task's agent works one (2026-12-24: told to stop at a sign-in, it did)
        cli.assert_not_called()                               # never the read-only report CLI, which has no shell

    def test_a_job_that_never_used_a_browser_asks_for_none(self):
        s = store(); sid = browser_job(s, browser=False, access='write')
        out, session, _ = run_it(s, sid)
        self.assertFalse(browserview.wanted(s.get_task(out['task_id'])))
        self.assertNotIn('BROWSER:', session.send_prompt.call_args[0][0])


class ABrowserJobNeedsHandsTests(unittest.TestCase):
    """A browser is driven from a shell, and only a CLI has one. The repeat run opened its browser,
    read its brief, and answered "opening the secure area cannot be done from here" - it had been
    handed to the quick API brain the chat prefers, which cannot run a command at all (2026-09-15)."""

    def _store_with_both(self):
        s = store(); connect_claude(self)
        row = s.get_connector_by_type('openai')
        s.save_connector({'ConnectorId': row['ConnectorId'], 'Active': 1, 'Secret': 'sk-test',
                          'Name': 'Work model', 'ConfigJson': '{"model":"gpt-test"}'}, 'owner')
        return s

    @mock.patch('taskuary.agents.runs_here', lambda p: bool((p or {}).get('cmd')))   # the CLI it connects counts as installed: CI has none on PATH
    def test_a_task_with_a_browser_defaults_to_a_cli_not_the_api_brain(self):
        s = self._store_with_both()
        plain = s.create_task({'Title': 'Compare the options', 'Kind': 'general', 'Status': 'open'}, 'o')
        withbrowser = s.create_task({'Title': 'Daily time card', 'Kind': 'general', 'Status': 'open',
                                     'Source': 'workflow', 'SourceRef': 'workflow:5', 'Tags': browserview.WANTS}, 'o')
        self.assertFalse(general.default_pick(s, s.get_task(plain)).startswith('cli:'))       # chat keeps the quick brain
        self.assertTrue(general.default_pick(s, s.get_task(withbrowser)).startswith('cli:'))  # a browser job gets hands


class TheWatchedBrowserOutlivesAPauseTests(unittest.TestCase):
    """agent-browser shuts its daemon down after an hour of inactivity by default. A walk left
    overnight on a half-finished ADP sign-in came back to a white pane: the browser had gone, and the
    next command got a fresh empty one (the owner, 2026-09-15: "it showed the browser, then turned
    white"). This browser belongs to the session and is closed by close(), not by a clock.

    AND THE CLOCK IS SET THE SAME WAY BY EVERY COMMAND. agent-browser fingerprints a command's
    launch options into <session>.config, and the idle timeout is part of the fingerprint (--restore
    and --args are not; measured 2026-09-18 with 0, 720h and raw ms alike). A launch flag that the
    agent's own flagless `agent-browser open`, the pane's viewport resize and the address bar do not
    carry is a mismatch, and on a mismatch agent-browser SHUTS THE DAEMON DOWN and starts a default
    one on about:blank - no restored profile, the idle hour back, and the pane either white (the new
    blank page) or black (still attached to the dying daemon). "It either appears but is plain white,
    or freezes and is just black" (the owner, 2026-09-18). So the timeout rides in the ENVIRONMENT
    every command shares, launch included, and never as a flag."""

    def setUp(self):
        self.seen = []
        def popen(cmd, **kw): self.seen.append((cmd, kw)); raise OSError('not really launching one')
        self.patches = [mock.patch('shutil.which', return_value='agent-browser'),
                        mock.patch.object(browserview, 'state', return_value={'open': True, 'url': '', 'port': 1}),
                        mock.patch('taskuary.spawn.popen', popen), mock.patch('taskuary.spawn.run', popen)]
        for p in self.patches: p.start()
    def tearDown(self):
        for p in self.patches: p.stop()

    def test_the_idle_timeout_is_in_the_environment_of_every_pty(self):
        self.assertEqual(browserview.env('abc123')['AGENT_BROWSER_IDLE_TIMEOUT_MS'], '0')

    def test_the_autosave_clock_is_off_everywhere(self):
        """With --restore, the 30-second autosave closed the browser once the tab had been to a second
        site (measured 2026-09-18, outside Taskuary too). The per-command save is what keeps a login;
        the clock rides as 0 in the same environment, launch and agent alike."""
        self.assertEqual(browserview.env('abc123')['AGENT_BROWSER_AUTOSAVE_INTERVAL_MS'], '0')
        with mock.patch.object(browserview, 'state', return_value={'open': False, 'url': '', 'port': 0}):
            browserview.start('abc123')
        cmd, kw = self.seen[0]
        self.assertEqual(kw['env']['AGENT_BROWSER_AUTOSAVE_INTERVAL_MS'], '0')
        self.assertEqual(cmd[cmd.index('--restore') + 1], browserview.RESTORE_KEY)   # the login still restores

    def test_the_launch_carries_no_idle_flag_and_the_same_environment(self):
        with mock.patch.object(browserview, 'state', return_value={'open': False, 'url': '', 'port': 0}):
            browserview.start('abc123')
        cmd, kw = self.seen[0]
        self.assertNotIn('--idle-timeout', cmd)                                      # a flag the agent's commands would not match
        self.assertEqual(cmd[cmd.index('--restore') + 1], browserview.RESTORE_KEY)   # and still the owner's profile
        self.assertEqual(kw['env']['AGENT_BROWSER_IDLE_TIMEOUT_MS'], '0')
        self.assertEqual(kw['env']['AGENT_BROWSER_SESSION'], 'tq-abc123')

    def test_every_door_the_server_opens_matches_the_launch(self):
        """set viewport (the pane's shape), open (the address bar) and close each run agent-browser
        from the server; a single one without the environment relaunches the daemon."""
        with mock.patch.object(browserview, 'state', return_value={'open': True}): browserview.set_viewport('abc123', 1200, 800)
        with self.assertRaises(ValueError): browserview.navigate('abc123', 'https://example.test')
        browserview.home().mkdir(parents=True, exist_ok=True); (browserview.home() / 'tq-abc123.stream').write_text('1')
        browserview.close('abc123')
        self.assertEqual(len(self.seen), 3)
        for cmd, kw in self.seen:
            self.assertEqual(kw['env']['AGENT_BROWSER_IDLE_TIMEOUT_MS'], '0', cmd)
            self.assertEqual(kw['env']['AGENT_BROWSER_SESSION'], 'tq-abc123', cmd)


class ARestartReopensTheTasksPageTests(unittest.TestCase):
    """The owner, 2026-10-08: "we have to handle this if we restart how it picks up". The agent's ask outlived Taskuary's
    restart and pointed at "the page beside us" - a fresh browser on about:blank. The task's page is kept and reopened."""
    def setUp(self):
        import tempfile
        from pathlib import Path
        self.dir = tempfile.TemporaryDirectory(); self.addCleanup(self.dir.cleanup)
        p = mock.patch.object(browserview, '_pages_file', return_value=Path(self.dir.name) / 'pages.json'); p.start(); self.addCleanup(p.stop)

    def test_the_newest_real_page_is_kept_per_task(self):
        browserview.keep_page(7, 'about:blank'); self.assertEqual(browserview.last_page(7), '')
        browserview.keep_page(7, 'https://portal.example/login'); browserview.keep_page(7, 'https://portal.example/bills')
        browserview.keep_page(8, 'https://other.example/')
        self.assertEqual((browserview.last_page(7), browserview.last_page(8), browserview.last_page(9)),
                         ('https://portal.example/bills', 'https://other.example/', ''))

    def test_the_page_is_kept_with_its_query_whatever_the_state_file_says(self):
        """agent-browser's .target keeps an address without its query; a portal's sign-in reopened from it after a restart sat on a white
        spinner for good (the browser-agent walk, 2026-11-04). The full address is asked of the browser, and never cut back later."""
        full = 'https://login.portal.example/signin/v1/?app=7&return=https://portal.example/home'
        browserview.LAST.pop('s9', None)
        with mock.patch('taskuary.browsergate._run', return_value=(0, f'✓ {full}')) as asked:
            self.assertEqual(browserview.page_url('s9'), full)
        self.assertEqual(asked.call_args.args[1], ['get', 'url'])
        browserview.keep_page(7, full); browserview.keep_page(7, 'https://login.portal.example/signin/v1/')
        self.assertEqual(browserview.last_page(7), full)
        browserview.keep_page(7, 'https://portal.example/home')                    # a page it MOVED to is still kept
        self.assertEqual(browserview.last_page(7), 'https://portal.example/home')

    def test_a_fresh_session_opens_its_browser_on_that_page(self):
        s = store()
        tid = s.create_task({'Title': 'Bills', 'Kind': 'general', 'Status': 'open', 'Tags': browserview.WANTS}, 'o')
        browserview.keep_page(tid, 'https://portal.example/login')
        # ...while the owner still has a part on it (general.page_needs_owner): the sign-in the agent asked for outlived the restart
        from taskuary import signin, workerstate
        workerstate.record(s, tid, 'run-before', 'input_needed', request_id=f'{signin.PREFIX}portal.example', text='Sign in to the portal')
        with mock.patch.object(browserview, 'start') as start, mock.patch.object(general.threading, 'Thread') as th:
            session = general.start_session(s, tid, actor='owner')
        self.addCleanup(terminal.SESSIONS.pop, session.sid, None)      # a session left registered holds its task id in later tests
        args = th.call_args.kwargs.get('args') or th.call_args[1].get('args')
        self.assertEqual(args[1], 'https://portal.example/login')


class ALeftOverBrowserIsClosedTests(unittest.TestCase):
    """agent-flow audit 2026-11-07: the server's process tree was killed, and the agent's Chrome and agent-browser's helper lived on -
    the daemon is detached, outside Taskuary's tree. Each browser Taskuary launches is listed in its own folder; the next start closes it."""
    def setUp(self):
        import tempfile
        from pathlib import Path
        self.dir = Path(tempfile.mkdtemp()); self.addCleanup(lambda: __import__('shutil').rmtree(self.dir, ignore_errors=True))
        for p in (mock.patch.object(browserview, '_listed_file', return_value=self.dir / 'listed.json'),
                  mock.patch.dict(os.environ, {'AGENT_BROWSER_HOME': str(self.dir)})):
            p.start(); self.addCleanup(p.stop)

    def test_a_started_browser_is_listed_and_a_closed_one_is_not(self):
        with mock.patch.object(browserview, 'program', return_value='agent-browser'), mock.patch.object(browserview.spawn, 'popen'), \
             mock.patch.object(browserview, 'state', return_value={'open': False}), mock.patch.object(browserview, 'LAUNCH_WAIT', 0):
            browserview.start('run-a', 'https://portal.example/')
        self.assertEqual(browserview._listed(), {'run-a': []})
        with mock.patch.object(browserview, 'program', return_value=''): browserview.close('run-a')
        self.assertEqual(browserview._listed(), {})

    def test_the_next_start_closes_what_the_last_run_left_and_only_that(self):
        browserview.listed('run-a', True); browserview.listed('run-b', True)
        (self.dir / 'tq-run-a.stream').write_text('9222')                  # run-b's browser is already gone: nothing to close
        with mock.patch.object(browserview, 'program', return_value='agent-browser'), mock.patch.object(browserview.spawn, 'output', return_value=(0, '')) as run:
            self.assertEqual(browserview.close_orphans(), 1)
        self.assertEqual([c.args[0] for c in run.call_args_list], [['agent-browser', '--session', 'tq-run-a', 'close']])
        self.assertEqual(browserview._listed(), {})

    def test_quitting_closes_every_listed_browser_whose_session_is_gone_too(self):
        """Walk 12: 25 agent Chromes ran on after the apps had quit - their sessions had idled out or ended, so the quit's close of each live
        session never reached them. The quit closes every browser this folder lists."""
        browserview.listed('run-a', True); (self.dir / 'tq-run-a.stream').write_text('9222')
        with mock.patch.dict(terminal.SESSIONS, {}, clear=True), mock.patch.object(browserview, 'program', return_value='agent-browser'), \
             mock.patch.object(browserview.spawn, 'output', return_value=(0, '')) as run:
            try: terminal.shutdown_sessions()
            finally: terminal.CLOSING.clear()
        self.assertEqual([c.args[0] for c in run.call_args_list], [['agent-browser', '--session', 'tq-run-a', 'close']])
        self.assertEqual(browserview._listed(), {})

    def test_a_browser_lives_as_long_as_its_tasks_work_and_closes_once_the_task_is_closed(self):
        """The owner, 2026-12-09: "browser opening and closing random times is weird." A browser is closed with its session - idled out, or its
        task closed - never while the task is open: the sweep leaves an open task's browser, and closes a done task's at once."""
        from types import SimpleNamespace
        from taskuary import general, terminal
        s = MemoryStore(); tid = s.create_task({'Title': 'Read the vendor portal', 'Kind': 'general', 'Status': 'in_progress'}, 'owner')
        sess = SimpleNamespace(sid='run-a', task_id=tid, store=s, busy=False, idle_out=lambda now=None: False)
        with mock.patch.dict(terminal.SESSIONS, {'run-a': sess}, clear=True), mock.patch.object(browserview, 'close') as close, \
             mock.patch.object(browserview, 'state', return_value={'open': True, 'url': 'https://portal.vendor.example/'}):
            general.idle_sweep(); self.assertEqual(close.call_count, 0, 'its task is open: the browser stays')
            s.update_task(tid, {'Status': 'done'}, 'owner')
            general.idle_sweep(); close.assert_called_once_with('run-a', tid)

    def test_a_turn_beginning_closes_no_tab_on_any_road(self):
        """A browser lives as long as its task's work: every turn's start closed each tab but the one it worked, so a page the agent had open
        for the next step, or one it had pointed him to, went under it. The tabs stand; the turn is told which are open (tabs_now)."""
        from taskuary import browsergate, general, llm as llm_mod
        s = MemoryStore(); tid = s.create_task({'Title': 'Compare the vendor portals', 'Kind': 'general', 'Status': 'open'}, 'owner')
        tabs = []
        def close(sid, path):
            if path == '/json/list': return [{**t, 'type': 'page'} for t in tabs]
            tabs[:] = [t for t in tabs if not path.endswith('/' + t['id'])]
        for road in ('cli:codex', 'gateway:7'):
            tabs[:] = [{'id': t, 'url': f'https://{t.lower()}.vendor.example/'} for t in ('T1', 'T2', 'T3', 'T4')]
            sess = general.GeneralSession(s, tid)
            sess.pick, sess.provider, sess.model, sess.browser_wanted = road, 'Codex (your CLI)', '', False     # ...its browser opened on demand
            with mock.patch.object(browserview, 'state', return_value={'open': True, 'url': '', 'port': 1}), \
                 mock.patch.object(browserview, '_devtools', close), mock.patch.object(browserview, 'active_tab', return_value='T4'), \
                 mock.patch.object(browsergate, 'owner_tabs', return_value={}), \
                 mock.patch.object(llm_mod, 'build_llm', return_value=None), mock.patch.object(browserview, 'start', return_value=True):
                with self.assertRaises(RuntimeError): sess.send_prompt('go on', echo=False)       # ...no brain: the turn stops once begun
            self.assertEqual([t['id'] for t in tabs], ['T1', 'T2', 'T3', 'T4'], f'{road}: no tab closed as the turn began')

    def test_the_helper_its_launch_started_ends_with_the_browser_and_only_that_one(self):
        """The browser audit, 2026-11-15: fourteen agent-browser helpers ran on with no Chrome under them a day after their browsers had
        gone - a Chrome that died, a killed Taskuary. The pid its launch recorded is ended on close and at the next start; a pid now running
        something else is left alone."""
        (self.dir / 'tq-run-a.pid').write_text('4242')
        with mock.patch.object(browserview, 'program', return_value='agent-browser'), mock.patch.object(browserview.spawn, 'popen'),              mock.patch.object(browserview, 'state', return_value={'open': True}), mock.patch.object(browserview, 'LAUNCH_POLL', .001),              mock.patch.object(browserview, 'LAUNCH_WAIT', 1):
            # ...the first look says it is not up yet, the next that it is
            with mock.patch.object(browserview, 'state', side_effect=[{'open': False}, {'open': True}]): self.assertTrue(browserview.start('run-a', 'https://portal.example/'))
        self.assertEqual(browserview._listed(), {'run-a': [4242]})
        # ...and the Chrome Taskuary started for it (real_chrome), listed beside its helper and ended with it
        browserview.listed('run-a', True, [7373]); self.assertEqual(browserview._listed(), {'run-a': [4242, 7373]})
        ours = {4242, 7373}
        ended = lambda run: [int(c.args[0][2]) for c in run.call_args_list if c.args[0][:1] == ['taskkill']] if os.name == 'nt' else None
        with mock.patch.object(browserview, '_is_helper', side_effect=lambda pid: pid in ours), mock.patch.object(browserview.os, 'kill') as kill,              mock.patch.object(browserview, 'program', return_value='agent-browser'), mock.patch.object(browserview.spawn, 'run') as run:
            browserview.close('run-a')                                     # its Chrome is gone (no stream file): the helper is ended all the same
            self.assertEqual(ended(run) if os.name == 'nt' else [c.args[0] for c in kill.call_args_list], [4242, 7373])
            kill.reset_mock(); run.reset_mock(); browserview.listed('run-b', True, [5151]); browserview.listed('run-c', True, [6161])
            ours = {5151}                                                  # run-c's pid now runs something else
            self.assertEqual(browserview.close_orphans(), 1)
            self.assertEqual(ended(run) if os.name == 'nt' else [c.args[0] for c in kill.call_args_list], [5151])
        self.assertEqual(browserview._listed(), {})


    def test_a_task_keeps_its_own_chrome_and_another_task_never_gets_it(self):
        """The owner, 2026-12-31: signed in to Google by hand, Taskuary restarted, and the task's next browser was signed out - a fresh profile with
        a copy of cookies the site had changed since. The profile itself is put away and is that task's next browser."""
        import sqlite3
        from types import SimpleNamespace as NS
        root = self.dir / 'browser-profiles'
        with mock.patch.object(browserview, '_profile', side_effect=lambda sid: root / f'tq-{sid}'), mock.patch.object(browserview, 'port_file', side_effect=lambda s: self.dir / f'{s}.port'), \
             mock.patch.dict(terminal.SESSIONS, {'run-a': NS(task_id=7), 'run-b': NS(task_id=8), 'run-c': NS(task_id=7)}, clear=True), mock.patch.object(browserview, '_live_cookies', return_value=[]):
            s = MemoryStore(); browserview.seed('run-a', s); f = root / 'tq-run-a' / 'Default' / 'Network' / 'Cookies'; f.parent.mkdir(parents=True)
            with __import__('contextlib').closing(sqlite3.connect(f)) as c: c.execute('CREATE TABLE cookies (host_key)'); c.execute("INSERT INTO cookies VALUES ('.portal.example')"); c.commit()
            far = 4e9; browserview._own_state('run-a').parent.mkdir(parents=True, exist_ok=True)
            browserview._own_state('run-a').write_text(json.dumps({'cookies': [{'name': 'passing', 'domain': 'portal.example', 'path': '/', 'expires': -1}, {'name': 'behind', 'domain': 'portal.example', 'path': '/', 'expires': far}]}))
            browserview.listed('run-a', True)
            with mock.patch.object(browserview, 'program', return_value=''): browserview.close_orphans()          # ...Taskuary died, and the next one clears up
            browserview.seed('run-b', s); self.assertFalse((root / 'tq-run-b' / 'Default').exists(), "another task's browser is its own")
            browserview.seed('run-c', s); self.assertTrue((root / 'tq-run-c' / 'Default' / 'Network' / 'Cookies').exists())
            self.assertEqual([c['name'] for c in json.loads(browserview._own_state('run-c').read_text())['cookies']], ['passing'], 'only what Chrome drops as it quits is given back: a copy never overwrites its own')
            browserview._forget_profile('run-c'); self.assertTrue((root / 'task-7').is_dir())
            browserview.forget_site('other.example'); self.assertTrue((root / 'task-7').is_dir())
            browserview.forget_site('portal.example'); self.assertFalse((root / 'task-7').exists(), 'a sign-in he removed leaves no Chrome signed in')

    def test_closed_sessions_do_not_accumulate_login_headers(self):
        import json, time
        sessions = self.dir / 'sessions'; sessions.mkdir()
        cookie = {'domain': 'portal.example', 'path': '/', 'value': 'x' * 1024}
        device = dict(cookie, name='device', expires=time.time() + 86400, session=False)
        for i in range(12):
            state = {'cookies': [device, dict(cookie, name=f'login{i}', session=True),
                                 dict(cookie, name='temporary', expires=-1),
                                 dict(cookie, name='expired', expires=time.time() - 60)],
                     'origins': [{'origin': 'https://portal.example'}]}
            browserview._own_state(f'old{i}').write_text(json.dumps(state)); os.utime(browserview._own_state(f'old{i}'), (1000 + i, 1000 + i))
        # ...the lasting cookies of every one, and the session sign-in of the newest alone - never the eleven older half-logins
        self.assertEqual(browserview.seed('new'), 3)
        got = json.loads(browserview._own_state('new').read_text())['cookies']
        self.assertEqual(sorted(c['name'] for c in got), ['device', 'login11', 'temporary'])
        own = browserview._own_state('old0')
        with mock.patch.object(browserview, 'chrome_up', return_value=True):
            browserview.seed('old0')
        self.assertEqual(len(json.loads(own.read_text())['cookies']), 4)
        with mock.patch.object(browserview, 'chrome_up', return_value=False):
            browserview.seed('old0')
        # ...and its own state, reopened, keeps its own sign-in; only what expired goes
        self.assertEqual(sorted(c['name'] for c in json.loads(own.read_text())['cookies']), ['device', 'login0', 'temporary'])

    def test_a_sign_in_kept_in_a_session_cookie_carries_to_the_next_chats_browser(self):
        # the owner, 2026-12-17: an agent signed in to a portal; a question in another chat was asked to sign in again
        import json
        (self.dir / 'sessions').mkdir(exist_ok=True)
        login = {'name': 'portal_auth', 'value': 'v', 'domain': 'portal.example', 'path': '/', 'session': True, 'expires': -1}
        browserview._own_state('first').write_text(json.dumps({'cookies': [login], 'origins': []}))
        self.assertEqual(browserview.seed('second'), 1)
        self.assertEqual(json.loads(browserview._own_state('second').read_text())['cookies'], [login])

    def test_a_new_browser_starts_signed_in_where_another_task_is_signed_in_now(self):
        """The browser audit, 2026-11-15: cookies were kept only when a browser closed, so a second task opened while the first task's
        browser was still up signed in again from the vault - on a site that asks a code, a new code each time. The new session is seeded,
        once, from the kept states and the live browsers, the live winning; one with its own state keeps it. Invented site."""
        import json
        sessions = self.dir / 'sessions'; sessions.mkdir()
        old = {'name': 'sess', 'value': 'old', 'domain': 'portal.example', 'path': '/'}
        (sessions / 'taskuary-tq-run-0.json').write_text(json.dumps({'cookies': [old, {'name': 'pref', 'value': 'dark', 'domain': 'news.example', 'path': '/'}]}))
        browserview.listed('run-a', True, [11])
        live = {'name': 'sess', 'value': 'live', 'domain': 'portal.example', 'path': '/', 'session': True}
        with mock.patch.object(browserview, 'state', side_effect=lambda sid, fresh=False: {'open': sid == 'run-a'}),              mock.patch.object(browserview, '_live_cookies', side_effect=lambda sid: [live] if sid == 'run-a' else []):
            self.assertEqual(browserview.seed('run-b'), 2)
            got = {c['name']: c['value'] for c in json.loads((sessions / 'taskuary-tq-run-b.json').read_text())['cookies']}
            self.assertEqual(got, {'sess': 'live', 'pref': 'dark'})
            self.assertEqual(browserview.seed('run-b'), 0)                 # once: a restarted session keeps its own

    def test_a_new_browser_starts_signed_in_with_its_own_profiles_sign_ins_alone(self):
        """Red team round 7: a Harbor task's first browser was seeded with every session's cookies - Northwind's payroll sign-in among
        them, and reading a site needs no card. A browser takes the sign-ins of its own profile and of none; the other profile's stay theirs."""
        import json
        from taskuary import workstreams as W
        s = MemoryStore(); W.save(s, [{'name': 'Northwind'}, {'name': 'Harbor Bakery'}])
        nw, hb, free = (s.create_task({'Title': n}, 'owner') for n in ('Close', 'Rota', 'Notes'))
        W.set_task(s, nw, 'northwind', 'owner'); W.set_task(s, hb, 'harbor-bakery', 'owner')
        sessions = self.dir / 'sessions'; sessions.mkdir()
        cookie = lambda n, d: {'name': n, 'value': 'x', 'domain': d, 'path': '/'}
        tasks = {'run-nw': nw, 'run-free': free, 'run-hb': hb, 'run-nw2': nw}
        with mock.patch.object(terminal, 'get', side_effect=lambda sid: mock.Mock(task_id=tasks.get(sid))), \
             mock.patch.object(browserview, 'state', return_value={'open': False}):
            for sid, c in (('run-nw', cookie('SESSION', 'payroll.northwind.example')), ('run-free', cookie('pref', 'news.example'))):
                browserview.seed(sid, s)
                (sessions / f'taskuary-tq-{sid}.json').write_text(json.dumps({'cookies': [c]}))          # ...as agent-browser keeps it at close
            self.assertEqual(browserview.seed('run-hb', s), 1)
            got = [c['domain'] for c in json.loads((sessions / 'taskuary-tq-run-hb.json').read_text())['cookies']]
            self.assertEqual(got, ['news.example'])
            self.assertEqual(browserview.seed('run-nw2', s), 2)                       # Northwind's own: still signed in, and the shared one

    def test_a_sign_in_is_kept_on_disk_while_the_browser_is_still_open(self):
        """The owner's live sign-in, 2026-11-15: the code typed, "remember this device" ticked, and the task's restore state still the one
        written at its launch ten minutes on - kept only when a browser closes, so a crash lost the remembered device and the next task asked a
        code again. keep() writes the live cookies of every tab over it now, the page storage agent-browser kept beside them left as it was;
        the same jar is not written twice, and an unreadable browser never empties the file. Invented site."""
        import json
        sessions = self.dir / 'sessions'; sessions.mkdir(); own = sessions / 'taskuary-tq-run-a.json'
        own.write_text(json.dumps({'cookies': [{'name': 'pre', 'value': '1', 'domain': 'portal.example', 'path': '/'}], 'origins': [{'origin': 'https://portal.example'}]}))
        jar = [{'name': 'sess', 'value': 's1', 'domain': 'portal.example', 'path': '/'}, {'name': 'trusted', 'value': 'd1', 'domain': 'portal.example', 'path': '/'},
               {'name': 'pref', 'value': 'dark', 'domain': 'news.example', 'path': '/'}]
        with mock.patch.object(browserview, '_live_cookies', return_value=jar):
            self.assertEqual(browserview.keep('run-a'), 3)
            d = json.loads(own.read_text())
            self.assertEqual({c['name'] for c in d['cookies']}, {'sess', 'trusted', 'pref'})
            self.assertEqual(d['origins'], [{'origin': 'https://portal.example'}])
            self.assertEqual(browserview.keep('run-a'), 0)                 # nothing new: not written again
        with mock.patch.object(browserview, '_live_cookies', return_value=[]): self.assertEqual(browserview.keep('run-a'), 0)
        self.assertEqual(len(json.loads(own.read_text())['cookies']), 3)

    def test_it_is_kept_when_the_sign_in_or_the_step_is_through_on_the_clock_and_at_close(self):
        """One road, three moments: the sign-in past (signin._continue) and a handed step closed (browsergate._close) keep it at once; a
        browser Taskuary launched keeps it on a clock while it is open; close keeps it before the browser goes."""
        from taskuary import browsergate, signin, workerstate
        kept = []
        with mock.patch.object(browserview, 'keep', side_effect=lambda sid: kept.append(sid) or 1):
            sess = mock.Mock(sid='run-a', spec=['sid'])
            with mock.patch.object(workerstate, '_live', return_value=sess), mock.patch('taskuary.terminal.stranger_now', return_value=False), \
                 mock.patch('taskuary.terminal.type_into'), mock.patch.object(workerstate, 'record'):
                signin._continue(mock.Mock(_rows=mock.Mock(return_value=[])), 7, 'signin:portal.example', 'portal.example', 'owner')    # ...no post waited on it
            from types import SimpleNamespace
            from taskuary.store import MemoryStore
            s = MemoryStore(); t = s.create_task({'Title': 'Portal statements', 'Kind': 'general', 'Status': 'open'}, 'owner')
            with mock.patch.dict('taskuary.terminal.SESSIONS', {'run-b': SimpleNamespace(sid='run-b', alive=True, task_id=t)}, clear=True), \
                 mock.patch.object(browserview, 'state', return_value={'open': True, 'url': 'https://portal.example/statements'}):
                rid = browserview.your_turn(s, t, 'run-b', 'tick the box', watch=None)
                self.assertTrue(browsergate._close(s, t, rid, 'done on the page'))
            until(lambda: len(kept) >= 2, 2)
            self.assertEqual(sorted(kept), ['run-a', 'run-b'])
            kept.clear(); opened = {'on': True}
            with mock.patch.object(browserview, 'KEEP_EVERY', .02), mock.patch.object(browserview, 'state', side_effect=lambda sid, fresh=False: {'open': opened['on']}):
                browserview.clock('run-c')
                self.assertGreaterEqual(len(until(lambda: len(kept) >= 2 and kept, 2) or kept), 2)
                opened['on'] = False
                self.assertTrue(until(lambda: 'run-c' not in browserview._CLOCKS, 5))    # a closed browser stops its clock
            kept.clear(); (self.dir / 'tq-run-d.stream').write_text('9')
            with mock.patch.object(browserview, 'program', return_value='agent-browser'), mock.patch.object(browserview.spawn, 'output', return_value=(0, '')):
                browserview.close('run-d')
            self.assertEqual(kept, ['run-d'])


if __name__ == '__main__':
    unittest.main()
