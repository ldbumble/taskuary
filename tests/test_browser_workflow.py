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
import json, os, time, unittest
from unittest import mock

from taskuary import blackboard, browserview, concierge, general, ingest, reports, selfclose, terminal, triage, workflows
from taskuary.store import MemoryStore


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

    def test_its_run_asks_for_a_browser_and_is_told_the_sign_in_is_restored(self):
        s = store(); sid = browser_job(s)
        out, session, cli = run_it(s, sid)
        t = s.get_task(out['task_id'])
        self.assertTrue(browserview.wanted(t), f"the run task must ask for a browser - Tags={t['Tags']!r}")
        text = session.send_prompt.call_args[0][0]
        self.assertIn('BROWSER:', text)
        self.assertIn('restored', text)                       # yesterday's sign-in is the point
        self.assertIn('LOOK FIRST', text)                     # a scheduled run happens when nobody is there to ask
        self.assertIn('ask them to type it in the pane', text)
        cli.assert_not_called()                               # never the read-only report CLI, which has no shell

    def test_a_job_that_never_used_a_browser_asks_for_none(self):
        s = store(); sid = browser_job(s, browser=False, access='write')
        out, session, _ = run_it(s, sid)
        self.assertFalse(browserview.wanted(s.get_task(out['task_id'])))
        self.assertNotIn('BROWSER:', session.send_prompt.call_args[0][0])


class TheBrowserIsARoadTests(unittest.TestCase):
    """Asked for a job on a website, the sorter must not send the owner looking for a connector that
    cannot exist: the composer's answer was "connect a browser/web automation source", and there is
    no such card in Connections. Work on a website is the walk-through's, and the walk has a browser."""

    def test_the_setup_sorter_is_told_a_website_is_the_walk_throughs(self):
        p = concierge.SETUP_SORT_SYSTEM
        self.assertIn('WORK DONE ON A WEBSITE IS ALWAYS INVESTIGATE', p)
        self.assertIn('there is no browser connector', p)


class AskMarkerIsNotProseTests(unittest.TestCase):
    def test_the_marker_comes_out_of_what_the_owner_reads(self):
        said = ('The login page is open.\n\n'
                '[[TASKUARY-ASK]] Have you signed in successfully? | Signed in | Login failed')
        self.assertEqual(selfclose.without_ask(said), 'The login page is open.')
        self.assertEqual(selfclose.ask_markers(said)[1], [('Have you signed in successfully?', ['Signed in', 'Login failed'])])
        self.assertEqual(selfclose.without_ask('nothing to strip'), 'nothing to strip')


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


class HandingOverTheKeyboardTests(unittest.TestCase):
    """Told to let the owner type a credential, the agent asked for the User ID and then kept working
    the same tab - snapshot, get url, read, and `open` on the sign-in URL again, on top of a
    half-finished ADP sign-in. The SSO chain does not survive being re-entered: the tab ended on
    about:blank and it polled a blank page for hours (the owner, 2026-09-15: "it showed the browser,
    then turned white ... just spinning")."""

    def test_the_brief_tells_it_to_stop_and_not_touch_the_tab(self):
        b = browserview.guide()
        self.assertIn("A TAB HANDED OVER IS THE OWNER'S", b)                 # ...handed over mid-turn, never reloaded or polled under him
        self.assertIn('hand_over with its `site`', b)                         # a sign-in is asked for, never typed (signin.py)
        self.assertIn('a reload or a move there lands under his hands', b)
        self.assertIn("A password, a 2FA code or a card number is not an agent's to type", b)            # the rule it already had, still there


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

    def test_a_turn_closes_the_tabs_it_left_but_the_one_it_works_and_the_owners(self):
        """Walk 12: three sign-up providers' tabs stood open after the agent had moved on from each. When a turn ends its browser keeps the tab
        it works and any a step waits on the owner in; the rest close. Nothing closes where a held step names no tab."""
        from taskuary import browsergate
        tabs = [{'id': t, 'url': f'https://{t.lower()}.example/'} for t in ('T1', 'T2', 'T3', 'T4')]
        def tidy(owners):
            closed = []
            with mock.patch.object(browserview, 'state', return_value={'open': True}), mock.patch.object(browserview, 'pages', return_value=tabs), \
                 mock.patch.object(browserview, 'active_tab', return_value='T4'), mock.patch.object(browsergate, 'owner_tabs', return_value=owners), \
                 mock.patch.object(browserview, '_devtools', lambda sid, path: closed.append(path)):
                self.assertEqual(browserview.tidy(MemoryStore(), 1, 'run-a'), [p.rsplit('/', 1)[-1] for p in closed])
            return closed
        self.assertEqual(tidy({'T2': 'live.example'}), ['/json/close/T1', '/json/close/T3'])
        self.assertEqual(tidy({'': 'proton.example'}), [])

    def test_work_over_with_nothing_waiting_closes_every_tab_the_one_worked_too(self):
        """The recorded re-walk, 2026-12-02: the page a post went up on, and a portal's last page after his hand-off, stood open once the turn
        had ended - tidy keeps the tab worked. The work over and nothing of the task waiting, its browser closes whole; a card that still
        waits keeps it, only the stray tabs going."""
        from taskuary import browsergate, card, general
        s = MemoryStore(); tid = s.create_task({'Title': 'Post the opening hours', 'Kind': 'general', 'Status': 'open'}, 'owner')
        def end(waiting):
            with mock.patch.object(browserview, 'state', return_value={'open': True}), mock.patch.object(general, 'at_work', return_value=False), \
                 mock.patch.object(browsergate, 'owner_tabs', return_value={}), mock.patch.object(card, 'waiting', return_value=waiting), \
                 mock.patch.object(browserview, 'close') as close, mock.patch.object(browserview, 'put_away') as put:
                browserview.done_with(s, tid, 'run-a')
            return close.call_count, put.call_count
        self.assertEqual(end([]), (1, 0), 'nothing waits: every tab closes')
        self.assertEqual(end([{'state': 'pending'}]), (0, 1), 'a card waits: only the stray tabs go')

    def test_the_tabs_a_turn_left_close_as_the_next_begins_never_under_its_last_words_and_that_turn_is_told(self):
        """Walk 13: the turn ended "open the Trello sign-up tab in the browser pane" and that tab was closed a beat later, at the turn's end. A
        turn's end closes nothing; the next turn's start puts them away, and that turn is told which tabs stand and which were closed."""
        import threading
        from taskuary import browsergate, workerstate as ws
        s = MemoryStore(); tid = s.create_task({'Title': 'Trello board', 'Kind': 'general', 'Status': 'open'}, 'owner')
        with mock.patch.object(browserview, 'tidy') as tidy:
            ws.record(s, tid, 'run-a', 'turn_end', text='Open the Trello sign-up tab in the browser pane.')
            for t in threading.enumerate():
                if t.name.startswith('tidy-tabs'): t.join(2)
        tidy.assert_not_called()
        tabs = [{'id': 'T1', 'url': 'https://trello.example/signup'}, {'id': 'T2', 'url': 'https://mail.example/inbox'}]
        def close(sid, path): tabs[:] = [t for t in tabs if not path.endswith('/' + t['id'])]
        with mock.patch.object(browserview, 'state', return_value={'open': True}), mock.patch.object(browserview, 'pages', lambda sid: list(tabs)),              mock.patch.object(browserview, 'active_tab', return_value='T2'), mock.patch.object(browsergate, 'owner_tabs', return_value={}),              mock.patch.object(browserview, '_devtools', close):
            said = browserview.tabs_now('run-a', browserview.put_away(s, tid, 'run-a'))
        self.assertEqual(said, 'ITS TABS NOW: https://mail.example/inbox (the one you work). Closed since your last turn: https://trello.example/signup.')

    def test_every_road_puts_away_the_tabs_its_last_turn_left_as_the_next_begins_a_settled_steps_tab_with_them(self):
        """The owner, 2026-12-02: "how many tabs stay open on the browser? does it clean it out on each agent?" Only a Claude CLI's own hook put
        them away; a Codex chat with a browser opened on demand, or an API card's agent, kept every tab it ever opened. Every road's turn begins
        at general's turn start: three tabs left - one a step of his waited on, settled since - and the next turn begins with the one it works."""
        from taskuary import browsergate, general, llm as llm_mod
        s = MemoryStore(); tid = s.create_task({'Title': 'Compare the vendor portals', 'Kind': 'general', 'Status': 'open'}, 'owner')
        tabs = [{'id': t, 'url': f'https://{t.lower()}.vendor.example/'} for t in ('T1', 'T2', 'T3', 'T4')]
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
            self.assertEqual([t['id'] for t in tabs], ['T4'], f'{road}: the next turn begins with only the tab it works')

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


    def test_a_new_browser_starts_signed_in_where_another_task_is_signed_in_now(self):
        """The browser audit, 2026-11-15: cookies were kept only when a browser closed, so a second task opened while the first task's
        browser was still up signed in again from the vault - on a site that asks a code, a new code each time. The new session is seeded,
        once, from the kept states and the live browsers, the live winning; one with its own state keeps it. Invented site."""
        import json
        sessions = self.dir / 'sessions'; sessions.mkdir()
        old = {'name': 'sess', 'value': 'old', 'domain': 'portal.example', 'path': '/'}
        (sessions / 'taskuary-tq-run-0.json').write_text(json.dumps({'cookies': [old, {'name': 'pref', 'value': 'dark', 'domain': 'news.example', 'path': '/'}]}))
        browserview.listed('run-a', True, [11])
        live = {'name': 'sess', 'value': 'live', 'domain': 'portal.example', 'path': '/'}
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
            browsergate.HANDS['turn:x'] = {'tid': 7, 'sid': 'run-b', 'kind': 'turn', 'site': 'portal.example'}
            with mock.patch.object(workerstate, 'open_requests', return_value=[]), mock.patch.object(workerstate, 'events', return_value=[]):
                self.assertTrue(browsergate._close(mock.Mock(), 7, 'turn:x', 'done on the page'))
            for _ in range(100):
                if len(kept) >= 2: break
                time.sleep(.02)
            self.assertEqual(sorted(kept), ['run-a', 'run-b'])
            kept.clear(); opened = {'on': True}
            with mock.patch.object(browserview, 'KEEP_EVERY', .02), mock.patch.object(browserview, 'state', side_effect=lambda sid, fresh=False: {'open': opened['on']}):
                browserview.clock('run-c')
                for _ in range(100):
                    if len(kept) >= 2: break
                    time.sleep(.02)
                self.assertGreaterEqual(len(kept), 2)
                opened['on'] = False; time.sleep(.1); n = len(kept); time.sleep(.1)
                self.assertEqual(len(kept), n)                             # a closed browser stops its clock
            kept.clear(); (self.dir / 'tq-run-d.stream').write_text('9')
            with mock.patch.object(browserview, 'program', return_value='agent-browser'), mock.patch.object(browserview.spawn, 'output', return_value=(0, '')):
                browserview.close('run-d')
            self.assertEqual(kept, ['run-d'])


if __name__ == '__main__':
    unittest.main()
