"""First run as three questions on the assistant canvas - what AI, what email, any other connection (the owner, 2026-10-14: "Think about a idiot user who knows nothing about
nothing and he should setup this app in 2 steps ... it should never drop the user"). Each card does its whole step and
every answer says what happened and the one thing to press next."""
import json, unittest
from unittest import mock

from fastapi.testclient import TestClient

from taskuary import agents, clis, firstrun, server
from taskuary.store import MemoryStore

ROW = {'name': 'codex', 'cmd': 'codex', 'args': ['exec'], 'label': 'OpenAI Codex CLI', 'installed': True, 'installable': True,
       'install': 'codex', 'setup': 'codex', 'why_not': ''}


def detect(**over): return mock.patch.object(clis, 'detect', return_value=[{**ROW, **over}])


class ChooseAiTests(unittest.TestCase):
    def setUp(self):
        self.s, self.cfg = MemoryStore(), {}
        # the CLI's own "am I signed in?" is asked only when a check fails; never the real one in a test
        self.p = [mock.patch('taskuary.config.save'), mock.patch('taskuary.cli_connections.sync'),
                  mock.patch.object(agents, 'cli_agent_options', return_value=[]),
                  mock.patch('taskuary.clisetup.signed_in', return_value=False),
                  mock.patch.object(firstrun, '_prove', return_value=''),        # ProvenOnMailTests proves the proof
                  mock.patch('taskuary.cliinstall.broken', return_value='')]     # ...and one that starts; never the real CLI asked
        for p in self.p: p.start()

    def tearDown(self):
        for p in reversed(self.p): p.stop()

    def test_not_installed_says_so_and_offers_install(self):
        with detect(installed=False):
            out = firstrun.choose_cli(self.s, self.cfg, 'codex')
        self.assertEqual((out['ok'], out['fix']), (False, 'install'))
        self.assertIn("Codex isn't on this computer yet", out['why']); self.assertIn('Press Install Codex', out['why'], 'the button by the label the setup screen draws')

    def test_installed_but_silent_asks_for_the_sign_in_never_a_dead_end(self):
        with detect(), mock.patch.object(agents, 'run_cli', side_effect=RuntimeError('not logged in')):
            out = firstrun.choose_cli(self.s, self.cfg, 'codex')
        self.assertEqual((out['ok'], out['fix']), (False, 'signin'))
        self.assertIn('Codex is installed. Next, sign in to it once.', out['why']); self.assertFalse(firstrun._fix(self.s)['wrong'], 'a first sign-in is the next step, never a fault'); self.assertIn('Press Sign in to Codex', out['why'], 'the button by the label the setup screen draws')
        self.assertNotIn('below', out['why'], 'the cards are above the line that names them')
        self.assertEqual(self.s.get_setting('triage_ai') or '', '', 'a brain that does not answer is never made the brain')

    def test_a_new_setup_stays_on_the_ai_step_until_that_ai_passed_its_test(self):
        '''A new machine, 2026-12-30: a set-up left half way weeks before still had its pick, and the next install opened past the AI step.'''
        self.s.set_setting(firstrun.DISMISSED, '0', 'system'); self.s.set_setting('triage_ai', 'cli:codex', 'owner')
        with detect(), mock.patch('taskuary.capabilities.ai_brain', return_value={'ready': True, 'pick': 'cli:codex', 'Name': 'Codex'}), \
                mock.patch('taskuary.capabilities.mail_cards', return_value=[{'x': 1}]), mock.patch('taskuary.setup._first_items', return_value=[{'x': 1}]):
            st = firstrun.state(self.s)
            self.assertEqual((st['step'], st['frontier'], st['ai_confirmed']), ('ai', 'ai', False))
            self.s.set_setting('first_run_verified_ai', 'cli:codex', 'owner')
            self.assertNotEqual(firstrun.state(self.s)['step'], 'ai')
            self.s.set_setting('first_run_verified_ai', '', 'owner'); self.s.set_setting(firstrun.DISMISSED, '1', 'owner')
            self.assertNotEqual(firstrun.state(self.s)['step'], 'ai', 'somebody already set up is never sent back')

    def test_a_mailbox_that_cannot_be_read_or_holds_nothing_does_not_pass_the_mail_step(self):
        '''The owner, 2026-12-30, on a new machine: "if it can not login into email then why did it get past the 2nd stage?"'''
        s, me = self.s, 'alex@northwind.example'
        s.set_setting(firstrun.DISMISSED, '0', 'system'); s.set_setting('triage_ai', 'cli:codex', 'owner'); s.set_setting('first_run_verified_ai', 'cli:codex', 'owner')
        cid = s.save_connector({'Type': 'outlook', 'Name': 'Outlook mail', 'Active': 1}, 't'); s.save_source({'Channel': 'email', 'Address': me, 'ConnectorId': cid, 'Active': 1}, 't')
        def at():
            with detect(), mock.patch('taskuary.capabilities.ai_brain', return_value={'ready': True, 'pick': 'cli:codex', 'Name': 'Codex'}), \
                    mock.patch('taskuary.capabilities.mail_cards', return_value=['Outlook mail']): return firstrun.state(s)
        firstrun.mailbox_seen(s, cid, me, {'error': 'Access is denied.'}); st = at()
        self.assertEqual((st['step'], st['frontier'], next(r['done'] for r in st['rail'] if r['key'] == 'mail')), ('email', 'mail', False)); self.assertIn('Access is denied', st['mail_error'])
        firstrun.mailbox_seen(s, cid, me, {'inbox': 0, 'sent': 0}); st = at()
        self.assertEqual(st['step'], 'email'); self.assertIn(me, st['mail_error']); self.assertIn('no email in it', st['mail_error'])
        firstrun.mailbox_seen(s, cid, me, {'inbox': 0, 'sent': 0}); self.assertEqual(at()['step'], 'reading', 'the same one signed in again is his answer')
        firstrun.mailbox_seen(s, cid, 'erin@northwind.example', {'inbox': 0, 'sent': 0}); self.assertEqual(at()['step'], 'email', 'another empty one is asked again')
        firstrun.mailbox_seen(s, cid, me, {'inbox': 812, 'sent': 96}); st = at(); self.assertEqual((st['step'], st['mail_error']), ('reading', ''))
        s.save_connector({'ConnectorId': cid, 'LastError': 'the sign-in expired'}, 't')
        if (s.get_connector(cid) or {}).get('LastError'): self.assertEqual(at()['step'], 'email')
        s.set_setting(firstrun.DISMISSED, '1', 'owner'); self.assertNotEqual(at()['step'], 'email', 'somebody already set up is never sent back')

    def test_a_failed_test_leaves_its_reason_in_the_log(self):
        from loguru import logger
        seen = []; h = logger.add(lambda m: seen.append(str(m)), level='INFO')
        try:
            with detect(), mock.patch.object(agents, 'run_cli', side_effect=RuntimeError('model gpt-9 is not on this plan')): firstrun.choose_cli(self.s, self.cfg, 'codex')
        finally: logger.remove(h)
        self.assertIn('model gpt-9 is not on this plan', ''.join(seen))

    def test_one_that_does_not_start_says_why_and_never_asks_for_a_sign_in(self):
        """A fresh install, 2026-12-21: Windows refused to start Claude ([WinError 448], an untrusted mount point), the card said "installed
        but needs you to sign in once", and its Sign in failed the same way. Asked to start, the CLI says why it cannot - that is the line."""
        why = 'claude.exe could not be started: [WinError 448] The path cannot be traversed because it contains an untrusted mount point'
        with detect(), mock.patch.object(agents, 'run_cli', side_effect=OSError(why)), mock.patch('taskuary.cliinstall.broken', return_value=why):
            out = firstrun.choose_cli(self.s, self.cfg, 'codex')
        self.assertEqual((out['ok'], out['fix']), (False, 'install'))
        self.assertNotIn('sign in', out['why'].lower()); self.assertIn("doesn't start", out['why']); self.assertIn('untrusted mount point', out['why'])
        self.assertNotIn('WinError', out['why'])

    def test_one_refused_in_the_agents_own_account_is_never_sent_to_sign_in(self):
        """A new machine, 2026-12-30: Codex started for its owner and was refused in the agents' account (EPERM on AppData), so the look at whether
        it starts passed, and the card said "installed but needs you to sign in once" over a sign-in that died the same way."""
        node = "node:fs:2801\n  const stats = binding.lstat(base, true);\nError: EPERM: operation not permitted, lstat 'C:\\Users\\alex\\AppData'"
        e = agents.NotStarted(agents.denied_msg('codex', '', node), agents._refused(node))
        with detect(), mock.patch.object(agents, 'run_cli', side_effect=e): out = firstrun.choose_cli(self.s, self.cfg, 'codex')
        self.assertEqual((out['ok'], out['fix']), (False, 'retry')); self.assertNotIn('sign in', out['why'].lower())
        self.assertIn('Windows stopped it as it started', out['why']); self.assertTrue(out['detail'].startswith('Error: EPERM'))

    def test_with_no_sandbox_yet_the_card_offers_the_sandbox_and_never_a_sign_in(self):
        """A clean machine whose sandbox was not set up (the installer's admin prompt declined, or no installer): the test was refused by the
        wall, the card read "installed but needs you to sign in once", and Sign in was refused the same way - nobody could get past it."""
        from taskuary import sandbox, spawn
        why = 'the wall agents run in is not set up on this computer yet'
        with detect(), mock.patch.object(spawn, 'agent_ready', side_effect=sandbox.WallError(why)), \
                mock.patch.object(agents, 'run_cli', side_effect=sandbox.WallError(why)) as ran:
            out = firstrun.choose_cli(self.s, self.cfg, 'codex')
        self.assertEqual((out['ok'], out['fix']), (False, 'wall')); ran.assert_not_called()
        self.assertNotIn('sign in', out['why'].lower()); self.assertIn(f'Press {firstrun.WALL_PRESS}', out['why'])
        self.assertEqual(firstrun.state(self.s)['fix']['fix'], 'wall', 'a reload keeps the button')
        # ...set up since, on its own step: the card asks for the check
        with mock.patch.object(firstrun, 'wall', return_value={'walled': True, 'line': 'agents are walled in', 'press': ''}):
            self.assertEqual(firstrun.state(self.s)['fix']['fix'], 'check', 'never tested yet: not "Signed in, not answering"')
        # ...and one that has only begun is not asked for a second time
        with mock.patch.object(firstrun, 'wall', return_value={'walled': False, 'line': 'x', 'press': '', 'building': True}):
            self.assertEqual(firstrun.state(self.s)['fix']['fix'], 'check')

    def test_a_plan_used_up_says_when_it_is_back_and_is_no_fault(self):
        from datetime import datetime, timedelta
        back = datetime.now() + timedelta(days=2)
        with detect(), mock.patch.object(agents, 'run_cli', side_effect=agents.RateLimited('codex has reached its usage limit', {'resetsAt': int(back.timestamp())})):
            out = firstrun.choose_cli(self.s, self.cfg, 'codex')
        self.assertEqual((out['ok'], out['fix']), (False, 'limit')); self.assertIn("allowance is used up", out['why']); self.assertIn(back.strftime('%A'), out['why'])
        with detect(), mock.patch.object(agents, 'run_cli', side_effect=agents.RateLimited('Usage limit reached')):
            self.assertNotIn('back at', firstrun.choose_cli(self.s, self.cfg, 'codex')['why'], 'no time said, none made up')

    def test_a_wall_that_refuses_the_test_itself_is_the_sandbox_too(self):
        from taskuary import sandbox
        with detect(), mock.patch.object(agents, 'run_cli', side_effect=sandbox.WallError('the wall could not be checked')):
            out = firstrun.choose_cli(self.s, self.cfg, 'codex')
        self.assertEqual((out['fix'], out['detail']), ('wall', 'the wall could not be checked'))

    def test_a_set_up_that_has_only_begun_is_waited_for_not_said_as_a_failure(self):
        """On a real Windows machine the check right after Set up met "the wall is still going on your folders (9 of 14 done)"."""
        from taskuary import sandbox
        with detect(), mock.patch.object(agents, 'run_cli', side_effect=[sandbox.WallError('still going on'), ('ok', None, None)]) as ran:
            out = firstrun.choose_cli(self.s, self.cfg, 'codex')
        self.assertTrue(out['ok'], out); self.assertEqual(ran.call_count, 2)

    def test_a_wall_still_going_on_his_folders_says_how_far_and_to_try_again(self):
        from taskuary import sandbox
        sandbox.BUILD.update(left=21, of=24)
        try:
            with detect(), mock.patch.object(sandbox, 'on', return_value=True), mock.patch.object(firstrun, 'WALL_WAIT', 0):
                out = firstrun.choose_cli(self.s, self.cfg, 'codex')
        finally: sandbox.BUILD.update(left=0, of=0)
        self.assertEqual(out['fix'], 'check'); self.assertIn('3 of 24 done', out['why']); self.assertNotIn('sign in', out['why'])

    def test_on_linux_no_cli_is_installed_or_signed_in_to_only_to_be_refused(self):
        from taskuary import sandbox, spawn
        with mock.patch.object(spawn, 'agent_ready', side_effect=sandbox.NoWall(sandbox.NO_WALL)):
            with detect(installed=False): row = next(a for a in firstrun.state(self.s)['ais'] if a['name'] == 'codex')
            with detect(): out = firstrun.choose_cli(self.s, self.cfg, 'codex')
        self.assertEqual((row['runs'], row['install']), (False, ''), 'no Install press for a CLI that could not run')
        self.assertEqual((out['ok'], out['fix']), (False, '')); self.assertIn("can't run on Linux yet", out['why']); self.assertIn('ChatGPT', out['why'])

    def test_failed_sign_in_uses_only_app_owned_text_in_the_response_and_saved_state(self):
        from types import SimpleNamespace
        from taskuary import terminal
        code = 'abc123'
        url = 'https://vendor.example/sign-in'
        output = f'The code {code} was rejected. See {url} for help.'
        pane = SimpleNamespace(setup='codex', tail_chars=lambda n: 'Paste code here >\n' + output,
                               signin=SimpleNamespace(ready=False, alive=lambda: False))
        with detect(), mock.patch.object(agents, 'run_cli', side_effect=RuntimeError(output)), \
                mock.patch('taskuary.clisetup.signed_in', return_value=False), \
                mock.patch.dict(terminal.SESSIONS, {'fixture': pane}, clear=True):
            out = firstrun.choose_cli(self.s, self.cfg, 'codex')
        self.assertEqual(out['fix'], 'signin')
        self.assertIn("sign-in didn't finish. Press Sign in to Codex", out['why'])
        fix = firstrun.state(self.s)['fix']
        self.assertEqual(fix['why'], out['why'])
        for value in (json.dumps(out), self.s.get_setting(firstrun.FIX), json.dumps(fix)):
            self.assertNotIn(code, value)
            self.assertNotIn(url, value)

    def test_signed_in_but_failing_never_sends_you_back_to_sign_in(self):
        """The sign-in said "Successfully logged in", the check failed for another reason, and the card asked to sign in again - a loop
        with no way out (the owner, 2026-10-15). The CLI says whether it is signed in; when it is, the real error is said and the moves
        are the ones that can fix it: update it, try again, or report it."""
        with detect(), mock.patch.object(agents, 'run_cli', side_effect=RuntimeError("error: unexpected argument '--flag' found")),              mock.patch('taskuary.clisetup.signed_in', return_value=True):
            out = firstrun.choose_cli(self.s, self.cfg, 'codex')
        self.assertEqual((out['ok'], out['fix']), (False, 'update'))
        self.assertIn('signed in', out['why']); self.assertNotIn('sign in once', out['why'])
        self.assertIn('press Update Codex, or Try again', out['why'], 'both buttons by the labels the setup screen draws')
        fix = firstrun.state(self.s)['fix']
        self.assertEqual((fix['fix'], fix['install']), ('update', 'codex')); self.assertIn("unexpected argument '--flag'", fix['detail'])

    def test_a_failed_pick_is_still_said_after_a_reload_and_cleared_when_it_works(self):
        """The NEXT line went back to "pick your AI" after a failed pick, and a reload lost the Sign in button too."""
        with detect(), mock.patch.object(agents, 'run_cli', side_effect=RuntimeError('not logged in')):
            firstrun.choose_cli(self.s, self.cfg, 'codex')
            st = firstrun.state(self.s)                           # what a reload reads
        self.assertEqual((st['fix']['name'], st['fix']['fix'], st['fix']['setup']), ('codex', 'signin', 'codex'))
        self.assertIn('sign in', st['next'])
        with detect(), mock.patch.object(agents, 'run_cli', return_value=('ok', None, None)):
            firstrun.choose_cli(self.s, self.cfg, 'codex')
            self.assertIsNone(firstrun.state(self.s)['fix'])

    def test_a_cli_that_failed_its_test_is_not_called_connected_until_it_passes(self):
        """The connection is saved before the test, so a CLI that failed read "Connected - pick it to make it your AI" once another
        card was picked (the UI audit, 2026-10-21)."""
        state = lambda: next(a for a in firstrun.state(self.s)['ais'] if a['name'] == 'codex')
        linked = mock.patch('taskuary.config.load', return_value={'cli_connections': {'codex': {'cmd': 'codex'}}})
        quiet = [mock.patch('taskuary.setup._ai', return_value={'ready': True, 'Name': 'x', 'pick': ''}),
                 mock.patch('taskuary.setup._inbound', return_value=[]), mock.patch('taskuary.setup._first_items', return_value=[])]
        for p in quiet: p.start()
        try:
            with detect(), mock.patch.object(agents, 'run_cli', side_effect=RuntimeError('not logged in')):
                firstrun.choose_cli(self.s, self.cfg, 'codex')
            self.s.set_setting(firstrun.FIX, '', 'owner')                 # another card was picked: the line moved on
            with detect(), linked: self.assertEqual((state()['connected'], state()['failed']), (False, True))
            with detect(), mock.patch.object(agents, 'run_cli', return_value=('ok', None, None)):
                firstrun.choose_cli(self.s, self.cfg, 'codex')
            with detect(), linked: self.assertEqual((state()['connected'], state()['failed']), (True, False))
        finally:
            for p in quiet: p.stop()

    def test_a_pick_that_works_closes_the_sign_in_task_it_left(self):
        """Sign in opens the CLI on a "Set up" task; it stayed under On you after the AI worked."""
        from taskuary import clisetup
        tid = self.s.create_task({'Title': 'Set up codex', 'Kind': clisetup.KIND, 'Status': 'in_progress', 'Tags': clisetup.tag('codex')}, 'owner')
        with detect(), mock.patch.object(agents, 'run_cli', return_value=('ok', None, None)):
            firstrun.choose_cli(self.s, self.cfg, 'codex')
        self.assertEqual(self.s.get_task(tid)['Status'], 'done')

    def test_normal_exit_with_a_sign_in_prompt_does_not_select_a_brain(self):
        with detect(), mock.patch.object(agents, 'run_cli', return_value=('Please sign in', None, None)):
            out = firstrun.choose_cli(self.s, self.cfg, 'codex')
        self.assertFalse(out['ok'])
        self.assertEqual(out['fix'], 'signin')

    def test_timeout_retry_then_email_and_profile(self):
        ready = {'ready': True, 'Name': 'Codex', 'pick': 'cli:codex'}
        with detect(), mock.patch('taskuary.setup._ai', return_value=ready), \
             mock.patch('taskuary.setup._inbound', return_value=[]) as inbound, \
             mock.patch('taskuary.setup._first_items', return_value=[]), \
             mock.patch.object(agents, 'run_cli', side_effect=[RuntimeError('timed out after 60s'), ('ok', None, None)]):
            self.s.set_setting('triage_ai', 'cli:codex', 'system')
            self.assertEqual(firstrun.state(self.s)['step'], 'ai')
            out = firstrun.choose_cli(self.s, self.cfg, 'codex')
            self.assertEqual(out['fix'], 'retry')
            self.assertEqual(firstrun.state(self.s)['step'], 'ai')

            def proof(store, pick):
                self.assertEqual(pick, 'cli:codex')
                self.assertEqual(store.setting_writer('triage_ai'), 'system')
                self.assertEqual(firstrun.state(store)['step'], 'ai')
                self.assertFalse(firstrun.choose_cli(store, self.cfg, 'codex')['ok'])
                return ''
            with mock.patch.object(firstrun, '_prove', side_effect=proof):
                self.assertTrue(firstrun.choose_cli(self.s, self.cfg, 'codex')['ok'])
            self.assertEqual(firstrun.state(self.s)['step'], 'email')
            inbound.return_value = ['Outlook']
            self.assertEqual(firstrun.state(self.s)['frontier'], 'about')

    def test_an_unsuccessful_proof_keeps_the_previous_ai(self):
        self.s.set_setting('triage_ai', 'connector:42', 'owner')
        with detect(), mock.patch.object(agents, 'run_cli', return_value=('ok', None, None)), \
             mock.patch.object(firstrun, '_prove', return_value='it took too long'):
            for _ in range(10):
                self.assertFalse(firstrun.choose_cli(self.s, self.cfg, 'codex')['ok'])
                self.assertEqual(self.s.get_setting('triage_ai'), 'connector:42')

    def test_a_working_cli_is_connected_and_becomes_the_brain_in_one_click(self):
        with detect(), mock.patch.object(agents, 'run_cli', return_value=('ok', None, None)) as ran:
            out = firstrun.choose_cli(self.s, self.cfg, 'codex')
        self.assertTrue(out['ok'], out)
        self.assertEqual(ran.call_args[0][0]['timeout'], firstrun.TEST_SECONDS, 'the test is bounded')
        self.assertIn('codex', self.cfg['cli_connections'])
        self.assertEqual(self.s.get_setting('triage_ai'), 'cli:codex')
        self.assertEqual(self.s.setting_writer('triage_ai'), 'owner', "the owner's own click, not an auto-pick")
        # ...and it is THE AI, not triage's alone: general tasks, the Assistant and coding sessions run on it too
        self.assertEqual([self.s.get_setting(k) for k in ('assistant_ai', 'concierge_ai', 'default_brain')], ['cli:codex', 'cli:codex', 'codex'])


class KeyAndMailTests(unittest.TestCase):
    def setUp(self):                         # an AI that answers, and a mailbox that opens, holds mail and can send
        p = mock.patch.object(firstrun, '_prove', return_value=''); p.start(); self.addCleanup(p.stop)
        for k, v in (('mail_counts', {'inbox': 12, 'sent': 3}), ('sends', '')):
            p = mock.patch(f'taskuary.imapmail.{k}', return_value=v); p.start(); self.addCleanup(p.stop)


    def test_a_key_that_works_is_the_brain_and_one_that_does_not_is_switched_back_off(self):
        s = MemoryStore()
        cid = s.get_connector_by_type('anthropic')['ConnectorId']
        with mock.patch('taskuary.channels.test_connector', return_value={'ok': False, 'detail': '401 invalid key'}):
            bad = firstrun.choose_key(s, 'anthropic', 'sk-ant-wrong-key-123', config={'model': 'x-core'})
        self.assertFalse(bad['ok']); self.assertIn('401 invalid key', bad['why'])
        self.assertFalse(s.get_connector(cid)['Active'])
        with mock.patch('taskuary.channels.test_connector', return_value={'ok': True, 'detail': 'ok'}):
            good = firstrun.choose_key(s, 'anthropic', 'sk-ant-right-key-456', config={'model': 'x-core'})
        self.assertTrue(good['ok']); self.assertEqual(s.get_setting('triage_ai'), f'connector:{cid}')
        self.assertEqual(s.get_setting('assistant_ai'), f'connector:{cid}', 'the key runs general work too')
        self.assertTrue(s.get_connector(cid)['Active'])

    def test_a_key_whose_provider_needs_a_model_asks_him_for_one_from_its_list_first(self):
        "The owner, 2026-12-02: \"never name models .. ask user to set it based on what they have available\" - nothing is tested before it."
        s = MemoryStore(); cid = s.get_connector_by_type('anthropic')['ConnectorId']
        with mock.patch('taskuary.llm._list_models', return_value=['x-core', 'x-deep']), mock.patch('taskuary.channels.test_connector') as tested:
            out = firstrun.choose_key(s, 'anthropic', 'sk-ant-right-key-456')
        self.assertEqual((out['ok'], out['models']), (False, ['x-core', 'x-deep'])); self.assertIn('Pick the model', out['why'])
        self.assertFalse(tested.called); self.assertFalse(s.get_connector(cid)['Active'])
        with mock.patch('taskuary.channels.test_connector', return_value={'ok': True}):
            self.assertTrue(firstrun.choose_key(s, 'anthropic', 'sk-ant-right-key-456', config={'model': 'x-deep'})['ok'])
        self.assertEqual(json.loads(s.get_connector(cid)['ConfigJson'])['model'], 'x-deep')
        # ...HIPAA AI needs none: its gateway's alias is its model
        from taskuary import llm
        self.assertFalse(llm.needs_model('hipaa_ai'))

    def test_gmail_is_switched_on_its_mailbox_read_and_the_owner_named_from_the_address(self):
        s = MemoryStore()
        cid = s.get_connector_by_type('gmail')['ConnectorId']
        def claims(store, c):
            store.save_source({'Channel': 'email', 'Address': 'alex.doyle@gmail.example', 'ConnectorId': c, 'Active': 0}, 't')
            return {'ok': True, 'detail': 'logged in'}
        with mock.patch('taskuary.channels.test_connector', side_effect=claims):
            out = firstrun.connect_mail(s, 'gmail', 'alex.doyle@gmail.example', 'abcd efgh ijkl mnop')
        self.assertTrue(out['ok'], out)
        c = s.get_connector(cid, with_secret=True)
        self.assertTrue(c['Active']); self.assertEqual(c['Secret'], 'abcdefghijklmnop', "Google shows the App Password in fours")
        self.assertTrue(next(x for x in s.list_sources(active_only=False) if x['Address'] == 'alex.doyle@gmail.example')['Active'])
        self.assertEqual((s.owner()['owner'], s.owner()['owner_email']), ('Alex Doyle', 'alex.doyle@gmail.example'))

    def test_a_wrong_gmail_password_says_app_password_and_leaves_the_card_off(self):
        s = MemoryStore()
        with mock.patch('taskuary.channels.test_connector', return_value={'ok': False, 'detail': 'AUTHENTICATIONFAILED'}):
            out = firstrun.connect_mail(s, 'gmail', 'alex@gmail.example', 'my-normal-password')
        self.assertFalse(out['ok']); self.assertIn('App Password, not your normal password', out['why'])
        self.assertFalse(s.get_connector_by_type('gmail')['Active'])
        self.assertIn('full email address', firstrun.connect_mail(s, 'gmail', 'alex', 'x')['why'])

    def test_a_failed_sign_in_is_the_advisors_line_with_what_to_do_and_a_good_one_clears_it(self):
        """The card said why, while the Advisor's line over the row still asked "What email do you have? Click it below" (a fresh-install
        walk, 2026-10-16): after a failure it says why and what next."""
        s = MemoryStore()
        with mock.patch('taskuary.channels.test_connector', return_value={'ok': False, 'detail': 'AUTHENTICATIONFAILED'}):
            firstrun.connect_mail(s, 'gmail', 'alex@gmail.example', 'my-normal-password')
        with mock.patch.object(firstrun, '_sorting', return_value=0), \
             mock.patch('taskuary.setup._ai', return_value={'ready': True, 'pick': ''}), mock.patch('taskuary.setup._inbound', return_value=[]), \
             mock.patch('taskuary.setup._first_items', return_value=[]), mock.patch('taskuary.clis.detect', return_value=[]):
            s.set_setting('triage_ai', 'cli:claude', 'owner')
            line = firstrun.state(s)['next']
            self.assertIn("Couldn't sign in to alex@gmail.example", line); self.assertIn('App Password', line)
            self.assertIn('press Connect again', line)
            self.assertIn("Couldn't sign in", firstrun.state(s)['mail_error'])          # the canvas builds its own line from this
            cid = s.get_connector_by_type('gmail')['ConnectorId']
            def claims(store, c):
                store.save_source({'Channel': 'email', 'Address': 'alex@gmail.example', 'ConnectorId': c, 'Active': 0}, 't')
                return {'ok': True, 'detail': 'logged in'}
            with mock.patch('taskuary.channels.test_connector', side_effect=claims):
                self.assertTrue(firstrun.connect_mail(s, 'gmail', 'alex@gmail.example', 'abcd efgh ijkl mnop')['ok'])
            self.assertNotIn("Couldn't sign in", firstrun.state(s)['next'])

    def test_a_failure_that_already_says_what_to_check_is_said_once(self):
        s = MemoryStore()
        said = "The server's address could not be found. Check the server name for typos, and that this computer is online."
        with mock.patch('taskuary.channels.test_connector', return_value={'ok': False, 'detail': said}):
            out = firstrun.connect_mail(s, 'imap', 'alex@northwind.example', 'pw', 'imap.northwind.invalid')
        self.assertNotIn('..', out['why']); self.assertEqual(out['why'].count('Check'), 1, out['why'])

    def test_an_address_in_the_mail_servers_box_is_said_as_that_and_a_guessed_server_is_named(self):
        """It was tried as a server and came back as a wrong password (2026-12-31)."""
        s = MemoryStore()
        with mock.patch('taskuary.channels.test_connector') as tried: out = firstrun.connect_mail(s, 'imap', 'alex@northwind.example', 'pw', 'alex@northwind.example')
        tried.assert_not_called(); self.assertFalse(out['ok']); self.assertNotIn('password', out['why']); self.assertIn('imap.northwind.example', out['why'])
        with mock.patch('taskuary.channels.test_connector', return_value={'ok': False, 'detail': 'no such server'}): out = firstrun.connect_mail(s, 'imap', 'alex@northwind.example', 'pw')
        self.assertIn('tried imap.northwind.example', out['why'])

    def test_a_mailbox_takes_both_servers_and_their_ports_and_the_outgoing_one_is_tried(self):
        """One "Mail server" box, nowhere for the outgoing server or a port, and a wrong one first heard of when a reply did not go (2026-12-31)."""
        s, conf = MemoryStore(), lambda: json.loads(s.get_connector_by_type('imap')['ConfigJson'])
        from taskuary import imapmail
        go = lambda *a, **k: firstrun.connect_mail(s, 'imap', 'alex@northwind.example', 'pw', *a, **k)
        with mock.patch('taskuary.channels.test_connector', return_value={'ok': True}), mock.patch.object(imapmail, 'sends', return_value='') as tried:
            self.assertTrue(go('mail.host.example', port='1993', out_host='out.host.example', out_port='465')['ok'])
            self.assertEqual([conf().get(k) for k in ('imap_host', 'imap_port', 'smtp_host', 'smtp_port')], ['mail.host.example', 1993, 'out.host.example', 465]); tried.assert_called_once()
            self.assertTrue(go('mail.host.example:993', out_host='out.host.example:587')['ok']); self.assertEqual((conf()['imap_port'], conf()['smtp_port']), (993, 587), 'as IT writes it')
            tried.reset_mock(); self.assertTrue(go()['ok']); tried.assert_called_once()
            self.assertEqual((conf()['imap_host'], [k for k in ('imap_port', 'smtp_host', 'smtp_port') if k in conf()]), ('imap.northwind.example', []), 'an emptied box is the usual one again')
            self.assertIn('"abc" is not a port', go('mail.host.example', port='abc')['why'])
            tried.return_value = 'out.host.example did not accept the address and password'; no = go('mail.host.example', out_host='out.host.example')
        self.assertFalse(no['ok']); self.assertIn('incoming mail works, but sending does not: out.host.example', no['why']); self.assertFalse(s.get_connector_by_type('imap')['Active'])

    def test_setup_goes_on_only_once_the_mailbox_opens_holds_mail_and_can_send(self):
        """2026-12-31: a sign-in that went through was all Connect asked; "Is this you?" then had nothing to read, and a reply could not go."""
        s = MemoryStore()
        from taskuary import imapmail
        go = lambda **k: firstrun.connect_mail(s, 'imap', 'alex@northwind.example', 'pw', 'mail.host.example', **k)
        on = lambda: bool(s.get_connector_by_type('imap')['Active'])
        with mock.patch('taskuary.channels.test_connector', return_value={'ok': True}), mock.patch.object(imapmail, 'mail_counts') as had, mock.patch.object(imapmail, 'sends', return_value='') as sends:
            had.return_value = {'error': 'its inbox did not open'}; no = go()
            self.assertFalse(no['ok']); self.assertIn('could not be read: its inbox did not open', no['why']); self.assertFalse(on())
            had.return_value = {'inbox': 0, 'sent': 0}; no = go()
            self.assertFalse(no['ok']); self.assertIn('there is no mail in it', no['why']); self.assertTrue(go()['ok'], 'the same empty one again is his answer')
            had.return_value = {'inbox': 1204, 'sent': 88}; sends.return_value = 'smtp.northwind.example, port 587, did not answer'
            no = go(); self.assertFalse(no['ok']); self.assertIn('sending does not: smtp.northwind.example', no['why']); self.assertFalse(on())
            yes = go(); self.assertTrue(yes['ok'], 'pressed again as it stands: he goes on reading'); self.assertIn('1,204 in the inbox, 88 sent', yes['why']); self.assertTrue(on())
            self.assertFalse(go(out_host='other.host.example')['ok'], 'another outgoing server is tried for itself')

    def test_any_ai_card_with_its_own_fields_can_be_the_brain(self):
        """More AI shows every Connections AI card; one with an endpoint (Azure) saves its fields with the key."""
        s = MemoryStore()
        cid = s.get_connector_by_type('azure_openai')['ConnectorId']
        with mock.patch('taskuary.channels.test_connector', return_value={'ok': True, 'detail': 'ok'}):
            out = firstrun.choose_key(s, 'azure_openai', 'azure-key-1234567890', cid=cid, config={'endpoint': 'https://northwind.example'})
        self.assertTrue(out['ok'], out); self.assertEqual(s.get_setting('triage_ai'), f'connector:{cid}')
        self.assertEqual(json.loads(s.get_connector(cid)['ConfigJson'])['endpoint'], 'https://northwind.example')

    def test_a_local_model_connects_without_a_key_and_a_given_key_is_still_checked_whole(self):
        """Ollama's key box says optional, and Connect stayed shut on it empty while the server refused anything under 12 characters."""
        s = MemoryStore()
        cid = s.get_connector_by_type('ollama')['ConnectorId']
        with mock.patch('taskuary.channels.test_connector', return_value={'ok': True, 'detail': 'ok'}):
            out = firstrun.choose_key(s, 'ollama', '', cid=cid, config={'model': 'llama3.2'})
            self.assertTrue(out['ok'], out); self.assertNotIn('key', out['why'])
            self.assertEqual(s.get_setting('triage_ai'), f'connector:{cid}')
            self.assertIn('whole key', firstrun.choose_key(s, 'ollama', 'short', cid=cid)['why'])
            self.assertIn('whole key', firstrun.choose_key(s, 'anthropic', '')['why'], 'a paid key is never optional')


class StateTests(unittest.TestCase):
    def test_step_one_is_a_choice_not_a_cli_that_happens_to_be_installed(self):
        s = MemoryStore()
        ready = {'ready': True, 'Name': 'Claude Code', 'pick': 'cli:claude', 'why': ''}
        with mock.patch('taskuary.setup._ai', return_value=ready), mock.patch('taskuary.setup._inbound', return_value=[]), \
             mock.patch('taskuary.setup._first_items', return_value=[]), detect(name='claude', cmd='claude', label='Claude Code'):
            self.assertEqual(firstrun.state(s)['step'], 'ai', 'installed is not chosen - it may never have signed in')
            s.set_setting('triage_ai', 'cli:claude', 'owner')
            st = firstrun.state(s)
        self.assertEqual(st['step'], 'email'); self.assertIn('Where does your work come in? Connect your email, chat or task system', st['next']); self.assertIn('Claude is ready', st['next'])

    def test_step_two_names_the_ai_not_the_profile_that_runs_it(self):
        """A fresh install's brain was the coding profile on claude: step 2 said "<profile> is ready" (a fresh-home run, 2026-10-15).
        The pick names the tool now; the coding profile beside it is instructions and never the AI's name."""
        s = MemoryStore(); s.set_setting('triage_ai', 'cli:claude', 'owner')
        s.upsert_agent('coding', 'coding', 'cli', json.dumps({'cmd': 'claude'}))
        ready = {'ready': True, 'Name': 'Claude Code', 'pick': 'cli:claude', 'why': ''}
        with mock.patch('taskuary.setup._ai', return_value=ready), mock.patch('taskuary.setup._inbound', return_value=[]),              mock.patch('taskuary.setup._first_items', return_value=[]), detect(name='claude', cmd='claude', label='Claude Code'),              mock.patch.object(agents, 'cli_agent_options', return_value=[{'value': 'claude', 'cli': 'claude'}]):
            st = firstrun.state(s)
        self.assertEqual(st['brain']['name'], 'Claude'); self.assertNotIn('coding', st['next'])

    def test_an_ai_connected_on_the_connections_page_says_so(self):
        """Every CLI read "Not set up - on this computer" while Connections had them all connected: only the one sorting the mail
        said Connected (the owner, 2026-10-16: "why does it say not setup when they are all setup??")."""
        s = MemoryStore()
        with mock.patch('taskuary.setup._ai', return_value={'ready': True, 'Name': 'x', 'pick': ''}), \
             mock.patch('taskuary.setup._inbound', return_value=[]), mock.patch('taskuary.setup._first_items', return_value=[]), detect(), \
             mock.patch('taskuary.config.load', return_value={'cli_connections': {'codex': {'cmd': 'codex'}}}):
            ais = firstrun.state(s)['ais']
        self.assertTrue(next(a for a in ais if a['name'] == 'codex')['connected'])

    def test_each_step_is_a_plain_question(self):
        s = MemoryStore()
        def at(ready, inbound, items):
            with mock.patch('taskuary.setup._ai', return_value={'ready': ready, 'Name': 'x', 'pick': ''}),                  mock.patch('taskuary.setup._inbound', return_value=inbound), mock.patch('taskuary.setup._first_items', return_value=items), detect():
                return firstrun.state(s)
        self.assertIn('What AI do you have?', at(False, [], [])['next'])
        # what is next, in the words the rail and the top bar's chip say - one source for all three
        self.assertEqual(at(False, [], [])['todo'], 'pick your AI')
        done = at(True, ['Work mail'], [{'MessageId': 1}])
        self.assertIn('optional', done['next']); self.assertNotIn('Walk me through my tasks', done['next'])   # a button setup does not offer is not named (Advisor audit, 2026-10-15)
        # the mail read and Is this you? unanswered: that is the step left, not "reading your mail" (2026-10-17)
        self.assertEqual(done['todo'], 'is this you?')
        s.set_setting('triage_ai', 'cli:codex', 'owner')
        self.assertEqual(at(True, [], [])['todo'], 'connect your main source')
        self.assertEqual(at(True, ['Work mail'], [])['todo'], 'is this you?')
        firstrun.save_about(s, {})
        self.assertEqual(at(True, ['Work mail'], [])['todo'], 'reading what came in')
        self.assertEqual(at(True, ['Work mail'], [{'MessageId': 1}])['todo'], '')

    def test_the_top_bar_chip_says_what_is_next_from_the_same_state(self):
        s = MemoryStore()
        def chip(inbound, items):
            with mock.patch.object(server, 'store', s), mock.patch('taskuary.setup._ai', return_value={'ready': True, 'Name': 'x', 'pick': ''}),                     mock.patch('taskuary.setup._inbound', return_value=inbound), mock.patch('taskuary.setup._first_items', return_value=items),                     mock.patch('taskuary.clis.detect', return_value=[]):
                return TestClient(server.app).get('/api/setup').json()
        s.set_setting('triage_ai', 'cli:codex', 'owner'); firstrun.save_about(s, {})
        out = chip([], [])
        self.assertEqual((out['step'], out['todo'], out['left']), ('email', 'connect your main source', 1))
        # Is this you? unanswered is a step left too: the chip read plain "Setup" over a survey never seen (2026-10-16)
        s.set_setting(firstrun.ABOUT_KEY, '', 't')
        out = chip(['Work mail'], [{'MessageId': 1}])
        self.assertEqual((out['left'], out['todo']), (1, 'is this you?'))
        firstrun.save_about(s, {})
        self.assertEqual(chip(['Work mail'], [{'MessageId': 1}])['left'], 0)

    def test_no_report_asks_an_ai_nobody_picked_yet(self):
        """The shipped Advisor report ran at the first start on the signed-out claude a blank brain falls to, and the bell
        turned red over the question asking which AI (a fresh-home run, 2026-10-15)."""
        from taskuary import assistant
        s = MemoryStore()
        with mock.patch('taskuary.llm.build_llm') as built, mock.patch('taskuary.setup._first_items', return_value=[]):
            out = assistant._run(s, None, '', None, None)
        built.assert_not_called(); self.assertFalse(out.get('failed'), out)
        self.assertTrue(firstrun.unchosen(s))
        s.set_setting('triage_ai', 'cli:codex', 'owner')
        self.assertFalse(firstrun.unchosen(s))

    def test_an_install_already_sorting_mail_is_done_and_never_sees_setup_again(self):
        s = MemoryStore()
        with mock.patch('taskuary.setup._ai', return_value={'ready': True, 'Name': 'x', 'pick': ''}), \
             mock.patch('taskuary.setup._inbound', return_value=['Work mail']), \
             mock.patch('taskuary.setup._first_items', return_value=[{'MessageId': 1}]), detect():
            self.assertEqual(firstrun.state(s)['step'], 'done')

    def test_the_endpoints_are_the_owners_and_a_working_choice_judges_what_waited(self):
        s = MemoryStore()
        with mock.patch.object(server, 'store', s), mock.patch.object(server, 'brain_arrived') as arrived, \
             mock.patch('taskuary.firstrun.choose_cli', return_value={'ok': True, 'why': 'works'}):
            out = TestClient(server.app).post('/api/setup/first-run/ai', json={'name': 'codex'}).json()
        self.assertTrue(out['ok']); self.assertIn('step', out); arrived.assert_called_once()
        from taskuary import guard
        self.assertTrue(any('first-run' in pat for _, pat, _ in guard.DENIED))

class SignInTests(unittest.TestCase):
    """The sign-in opened the CLI plain, so Codex led with its own "Update available" menu and the sign-in was somewhere after it
    (the owner, 2026-10-15). Where the CLI has a login command, Sign in runs that and nothing else."""
    def argv(self, name, login):
        from taskuary import clisetup, cliinstall
        with mock.patch.object(cliinstall, 'find', return_value=f'/bin/{name}'), mock.patch.object(cliinstall, 'working', return_value=(f'/bin/{name}', '')):
            return clisetup.command(name, login)

    def test_sign_in_runs_the_login_command(self):
        self.assertEqual(self.argv('codex', True), ['/bin/codex', 'login'])
        self.assertEqual(self.argv('claude', True), ['/bin/claude', 'auth', 'login'])

    def test_a_cli_with_no_login_command_and_the_plain_set_up_open_it_plain(self):
        self.assertEqual(self.argv('gemini', True), ['/bin/gemini'])
        self.assertEqual(self.argv('codex', False), ['/bin/codex'])



if __name__ == '__main__':
    unittest.main()


class NodeFirstTests(unittest.TestCase):
    """Gemini only installs through npm: on a Windows machine with no Node it showed "not installed" with nothing to press.
    Node comes first, through winget in PowerShell, and a Node that will not install says what to do."""
    def test_no_node_installs_node_with_winget_then_the_cli(self):
        from taskuary import cliinstall
        ran, have = [], {'npm': ''}
        def run(cmd, timeout=900):
            ran.append(cmd)
            if cmd == cliinstall.NODE_WINGET: have['npm'] = 'C:/node/npm.cmd'
            return 0, 'ok'
        with mock.patch.object(cliinstall, 'WINDOWS', True), mock.patch.object(cliinstall, 'can_get_node', return_value=True), \
             mock.patch.object(cliinstall, 'npm', side_effect=lambda: have['npm']), \
             mock.patch.object(cliinstall, 'find', side_effect=lambda n: 'C:/node/gemini.cmd' if len(ran) > 1 else ''), \
             mock.patch.object(cliinstall, 'broken', return_value=''), mock.patch.object(cliinstall, 'ensure_on_path'):
            self.assertTrue(cliinstall.plan('gemini'), 'no Node is no longer "nothing to press"')
            out = cliinstall.install('gemini', runner=run)
        self.assertEqual(ran[0], cliinstall.NODE_WINGET)
        self.assertEqual(ran[1][1:4], ['install', '-g', '--include=optional'])
        self.assertEqual(out['phase'], 'done')

    def test_a_node_that_will_not_install_says_where_to_get_it(self):
        from taskuary import cliinstall
        with mock.patch.object(cliinstall, 'WINDOWS', True), mock.patch.object(cliinstall, 'can_get_node', return_value=True), \
             mock.patch.object(cliinstall, 'npm', return_value=''), mock.patch.object(cliinstall, 'ensure_on_path'):
            out = cliinstall.install('gemini', runner=lambda cmd, timeout=900: (1, 'No package found'))
        self.assertEqual(out['phase'], 'failed')
        self.assertIn('Install it from nodejs.org, then press Install again', out['detail'])


class SignedInTests(unittest.TestCase):
    """Asked of the CLI itself (its exit code), never guessed from an error's words."""
    def run_status(self, name, code):
        from taskuary import clisetup, cliinstall
        done = mock.Mock(returncode=code)
        with mock.patch.object(cliinstall, 'find', return_value=f'/bin/{name}'), mock.patch.object(cliinstall, 'working', return_value=(f'/bin/{name}', '')), \
             mock.patch('subprocess.run', return_value=done) as ran:
            return clisetup.signed_in(name), ran

    def test_the_cli_answers_by_its_exit_code(self):
        ok, ran = self.run_status('codex', 0)
        self.assertIs(ok, True); self.assertEqual(ran.call_args[0][0], ['/bin/codex', 'login', 'status'])
        self.assertIs(self.run_status('claude', 1)[0], False)

    def test_a_cli_with_no_status_command_is_unknown(self):
        self.assertIsNone(self.run_status('gemini', 0)[0])


class ChatGptPlanTests(unittest.TestCase):
    """ChatGPT is a browser sign-in, not a CLI in a terminal (the owner, 2026-10-15: "for chatgpt regular why are you opening a
    terminal??? ... it's a regular oauth setup"). Signed in on its card, it is tested and made the AI everywhere in one call."""
    def setUp(self):
        p = mock.patch.object(firstrun, '_prove', return_value=''); p.start(); self.addCleanup(p.stop)
        self.s = MemoryStore()
        self.cid = self.s.get_connector_by_type('chatgpt')['ConnectorId']
        self.s.save_connector({'ConnectorId': self.cid, 'Secret': 'refresh-token', 'Active': 1}, 'test')

    def test_a_signed_in_plan_that_answers_becomes_the_ai_everywhere(self):
        with mock.patch('taskuary.channels.test_connector', return_value={'ok': True}):
            out = firstrun.choose_connector(self.s, self.cid)
        self.assertTrue(out['ok'])
        for k in firstrun.BRAINS: self.assertEqual(self.s.get_setting(k), f'connector:{self.cid}')
        self.assertIsNone(firstrun.state(self.s)['fix'])

    def test_one_that_does_not_answer_says_what_it_said_and_survives_a_reload(self):
        self.s.set_setting('triage_ai', f'connector:{self.cid}', 'owner')      # what the sign-in itself adopts (server.chatgpt_poll)
        with mock.patch('taskuary.channels.test_connector', return_value={'ok': False, 'detail': 'weekly cap reached'}):
            out = firstrun.choose_connector(self.s, self.cid)
        self.assertFalse(out['ok']); self.assertEqual(self.s.get_setting('triage_ai') or '', '')
        fix = firstrun.state(self.s)['fix']
        self.assertEqual((fix['key'], fix['fix'], fix['title']), (f'c{self.cid}', 'retry', 'ChatGPT'))
        self.assertIn('weekly cap reached', fix['detail']); self.assertIn('press Sign in again or Try again', fix['why']); self.assertNotIn("You're signed in", fix['why'])

    def test_codex_is_its_own_card_named_codex(self):
        self.assertEqual(firstrun.PLAIN['codex'][0], 'Codex')



class ProvenOnMailTests(unittest.TestCase):
    """A Vertex key passed its one-word Test, became the AI, and then sorted no mail - every email ⚠, setup spinning (the owner,
    2026-10-15: "if there is error timeout and say connect another one ... each cli tool or cloud tool or local tool should work by
    itself for assistant/triage/and agent"). An AI is the AI only once it has sorted one invented email the way triage will."""
    def setUp(self):
        self.s = MemoryStore(); self.cid = self.s.get_connector_by_type('chatgpt')['ConnectorId']
        self.s.save_connector({'ConnectorId': self.cid, 'Secret': 'refresh-token', 'Active': 1}, 'test')

    def pick(self, verdict=None, error=None, slow=0):
        import time
        def classify(msg, **kw):
            if slow: time.sleep(slow)                           # the sleep is the point: an AI slower than PROVE_SECONDS
            if error: raise RuntimeError(error)
            return verdict
        with mock.patch('taskuary.channels.test_connector', return_value={'ok': True}), mock.patch('taskuary.llm.build_llm', return_value=lambda *a, **k: ''), \
             mock.patch('taskuary.triage.classify_intent', side_effect=classify), mock.patch.object(firstrun, 'PROVE_SECONDS', 0.5):
            return firstrun.choose_connector(self.s, self.cid)

    def test_a_backup_cannot_pass_the_selected_providers_check(self):
        from taskuary import llm, brainroute
        pick = f'connector:{self.cid}'
        route = brainroute.choose(self.s, 'triage', want_pick=pick)._replace(chain=['cli:backup'], escalate='strong')
        with mock.patch.object(brainroute, 'choose', return_value=route), mock.patch.object(llm, '_build_llm', return_value=None) as build:
            llm.build_llm(self.s, job='triage', pick=pick, verify_pick=True)
            self.assertEqual(build.call_args.kwargs['backups'], [])
            with self.assertRaises(ValueError):
                llm.build_llm(self.s, job='triage', pick='cli:another', verify_pick=True)

    def test_one_that_sorts_the_test_email_is_the_ai_for_triage_the_assistant_and_agents(self):
        out = self.pick(verdict={'intent': 'task', 'kind': 'task', 'title': 'Approve the invoice'})
        self.assertTrue(out['ok'])
        for k in firstrun.BRAINS: self.assertEqual(self.s.get_setting(k), f'connector:{self.cid}')

    def test_one_that_answers_but_cannot_sort_mail_is_not_the_ai_and_says_pick_another(self):
        out = self.pick(verdict={'intent': None, 'degraded': True, 'parse_error': 'RuntimeError: vertex_ai sent back no answer'})
        self.assertFalse(out['ok']); self.assertIn('pick another AI', out['why'])
        for k in firstrun.BRAINS: self.assertEqual(self.s.get_setting(k) or '', '')
        self.assertIn('sent back no answer', firstrun.state(self.s)['fix']['detail'])

    def test_one_that_hangs_is_cut_off_and_says_so(self):
        out = self.pick(verdict={'intent': 'fyi'}, slow=2)
        self.assertFalse(out['ok']); self.assertIn('too long', firstrun.state(self.s)['fix']['detail'])
        self.assertEqual(self.s.get_setting('triage_ai') or '', '')


class NonCoderAuditTests(unittest.TestCase):
    """Setup read for an ops or finance person with no coding tool (the non-coder audit, 2026-10-17): it never closes on a day that
    cannot fill, every failure is said on the line as well as the card, and a failing AI is said in a sentence, not an exception."""
    def setUp(self):
        p = mock.patch.object(firstrun, '_prove', return_value=''); p.start(); self.addCleanup(p.stop)
        self.s = MemoryStore()

    def at(self, ready=True, inbound=('Work mail',), items=(), ai=None):
        return mock.patch('taskuary.setup._ai', return_value=ai or {'ready': ready, 'Name': 'x', 'pick': ''}), \
            mock.patch('taskuary.setup._inbound', return_value=list(inbound)), mock.patch('taskuary.setup._first_items', return_value=list(items)), \
            mock.patch('taskuary.clis.detect', return_value=[])

    def test_finish_is_refused_with_no_ai_or_no_mail_and_says_what_first(self):
        client = TestClient(server.app)
        a, b, c, d = self.at(ready=False, inbound=())
        with a, b, c, d, mock.patch.object(server, 'store', self.s):
            r = client.post('/api/setup/first-run/finish')
        self.assertEqual(r.status_code, 409); self.assertIn('Pick an AI', r.json()['detail'])
        self.assertNotEqual(self.s.get_setting(firstrun.DISMISSED), '1')
        self.s.set_setting('triage_ai', 'cli:codex', 'owner')
        a, b, c, d = self.at(inbound=())
        with a, b, c, d, mock.patch.object(server, 'store', self.s):
            self.assertIn('Connect your main source', client.post('/api/setup/first-run/finish').json()['detail'])
        a, b, c, d = self.at()
        with a, b, c, d, mock.patch.object(server, 'store', self.s), mock.patch.object(firstrun, 'first_digest'):
            self.assertEqual(client.post('/api/setup/first-run/finish').status_code, 200)
        self.assertEqual(self.s.get_setting(firstrun.DISMISSED), '1')

    def test_finishing_clears_a_failed_pick(self):
        self.s.set_setting(firstrun.FIX, json.dumps({'name': 'codex', 'why': 'x'}), 'owner')
        firstrun.finish(self.s)
        self.assertIsNone(firstrun._fix(self.s))

    def test_a_failed_key_is_the_lines_too_and_survives_a_reload(self):
        cid = self.s.get_connector_by_type('anthropic')['ConnectorId']
        with mock.patch('taskuary.channels.test_connector', return_value={'ok': False, 'detail': '401 invalid key'}):
            out = firstrun.choose_key(self.s, 'anthropic', 'sk-ant-wrong-key-123', config={'model': 'x-core'})
        fix = firstrun._fix(self.s)
        self.assertEqual((fix['key'], fix['why']), (f'c{cid}', out['why']))
        a, b, c, d = self.at(ready=False, inbound=())
        with a, b, c, d: self.assertEqual(firstrun.state(self.s)['next'], out['why'])
        with mock.patch('taskuary.channels.test_connector', return_value={'ok': True}):
            self.assertTrue(firstrun.choose_key(self.s, 'anthropic', 'sk-ant-right-key-456', config={'model': 'x-core'})['ok'])
        self.assertIsNone(firstrun._fix(self.s))

    def test_every_mail_answer_writes_the_line_even_one_that_never_reached_the_server(self):
        self.s.set_setting(firstrun.MAIL_ERR, "Couldn't sign in to old@northwind.example: turned away.", 'owner')
        out = firstrun.connect_mail(self.s, 'imap', 'alex', 'pw')
        self.assertEqual(self.s.get_setting(firstrun.MAIL_ERR), out['why'])
        self.assertIn('full email address', self.s.get_setting(firstrun.MAIL_ERR))

    def test_a_server_typed_with_its_port_is_split(self):
        with mock.patch('taskuary.channels.test_connector', return_value={'ok': False, 'detail': 'no'}):
            firstrun.connect_mail(self.s, 'imap', 'alex@northwind.example', 'pw', 'mail.northwind.example:143')
        conf = json.loads(self.s.get_connector_by_type('imap')['ConfigJson'])
        self.assertEqual((conf['imap_host'], conf['imap_port']), ('mail.northwind.example', 143))

    def test_chatgpt_is_named_once_and_its_card_knows_it_is_the_ai(self):
        cid = self.s.get_connector_by_type('chatgpt')['ConnectorId']
        self.s.set_setting('triage_ai', f'connector:{cid}', 'owner')
        a, b, c, d = self.at(ai={'ready': True, 'Name': 'ChatGPT (your plan)', 'pick': f'connector:{cid}'})
        with a, b, c, d: st = firstrun.state(self.s)
        self.assertEqual((st['brain']['name'], st['brain']['pick']), ('ChatGPT', f'connector:{cid}'))

    def test_a_cli_that_cannot_install_here_says_what_to_pick_instead(self):
        with detect(installed=False, installable=False, why_not='needs npm and WSL2'), mock.patch('taskuary.config.save'), \
             mock.patch('taskuary.cli_connections.sync'):
            out = firstrun.choose_cli(self.s, {}, 'codex')
        self.assertIn("can't be installed on this computer - pick ChatGPT or an API key instead", out['why'])
        self.assertNotIn('npm', out['why']); self.assertIn('npm', firstrun._fix(self.s)['detail'])

    def test_an_empty_mailbox_says_nothing_new_rather_than_reading_for_good(self):
        self.s.set_setting('triage_ai', 'cli:codex', 'owner'); firstrun.save_about(self.s, {})
        g = self.s.get_connector_by_type('gmail')
        self.s.save_connector({'ConnectorId': g['ConnectorId'], 'Active': 1}, 'owner')
        self.s._exec('UPDATE connector SET LastSyncAt=? WHERE ConnectorId=?', ('2026-10-17 09:00:00', g['ConnectorId']))
        a, b, c, d = self.at()
        with a, b, c, d: st = firstrun.state(self.s)
        self.assertTrue(st['empty']); self.assertIn('New messages are sorted as they arrive', st['next'])
        self.s.set_setting('ingest_status', json.dumps({'state': 'running'}), 'system')
        with a, b, c, d: self.assertFalse(firstrun.state(self.s)['empty'], 'still reading is not empty')

    def test_a_failing_ai_is_said_in_a_sentence_and_ages_out(self):
        self.assertEqual(firstrun.plain_ai_error("'claude' not found on PATH"), "it isn't installed on this computer any more")
        self.assertIn("can't read", firstrun.plain_ai_error('its answers could not be read as a verdict (not JSON)'))
        self.assertIn('sign in again', firstrun.plain_ai_error('HTTP 401 Unauthorized'))
        self.assertEqual(firstrun.plain_ai_error('weird'), 'it stopped answering')
        from datetime import datetime, timedelta
        self.s.set_setting('triage_last_error', "'claude' not found on PATH", 'system')
        self.s.set_setting('triage_last_error_at', datetime.now().isoformat(sep=' ', timespec='seconds'), 'system')
        self.assertIn('installed', firstrun._ai_error(self.s))
        old = datetime.now() - timedelta(hours=firstrun.AI_ERR_HOURS + 1)
        self.s.set_setting('triage_last_error_at', old.isoformat(sep=' ', timespec='seconds'), 'system')
        self.assertEqual(firstrun._ai_error(self.s), '')


class MainSourceTests(unittest.TestCase):
    """THE MAIN SOURCE IS ANY PLACE WORK COMES IN (the owner, 2026-10-21: "they have to connect their main source, normally it's
    email. Let's update that to any messaging/email/task system (e.g. monday.com) as an option"). Nothing mocked between the
    connector rows and the step: a card switched on with a source behind it, the same bar the email step had."""
    def setUp(self):
        self.s = MemoryStore(); self.s.set_setting('triage_ai', 'cli:codex', 'owner')
        for p in (mock.patch('taskuary.setup._ai', return_value={'ready': True, 'Name': 'x', 'pick': ''}), mock.patch('taskuary.clis.detect', return_value=[])):
            p.start(); self.addCleanup(p.stop)

    def on(self, typ, channel, address):
        c = self.s.get_connector_by_type(typ)
        self.s.save_connector({'ConnectorId': c['ConnectorId'], 'Active': 1}, 'owner')
        self.s.save_source({'Channel': channel, 'Address': address, 'ConnectorId': c['ConnectorId'], 'Active': 1}, 'owner')
        return c

    def passes(self, st):
        rail = {r['key']: r for r in st['rail']}
        self.assertEqual(st['step'], 'reading'); self.assertTrue(rail['mail']['done']); self.assertTrue(rail['about']['open'])
        self.assertEqual(st['todo'], 'is this you?'); self.assertTrue(st['sources'], 'Is this you? counts it as connected')

    def test_a_task_system_alone_passes(self):
        c = self.on('monday', 'monday', 'Alex Doyle')
        st = firstrun.state(self.s)
        self.passes(st)
        self.assertEqual([(x['type'], x['address']) for x in st['sources']], [('monday', c['Name'])])

    def test_setup_finishes_with_no_mailbox_when_a_task_system_is_the_main_source(self):
        client = TestClient(server.app)
        with mock.patch.object(server, 'store', self.s), mock.patch.object(firstrun, 'first_digest'):
            r = client.post('/api/setup/first-run/finish')
            self.assertEqual(r.status_code, 409); self.assertIn('Connect your main source', r.json()['detail'])
            self.on('monday', 'monday', 'Alex Doyle'); firstrun.save_about(self.s, {})
            self.assertEqual(firstrun.unfinished(self.s), '')
            self.assertEqual(client.post('/api/setup/first-run/finish').status_code, 200)
        self.assertEqual(self.s.get_setting(firstrun.DISMISSED), '1')
        self.assertTrue(next(r for r in firstrun.state(self.s)['rail'] if r['key'] == 'finish')['done'])

    def test_more_connections_counts_beyond_the_main_source_whichever_kind_it_is(self):
        self.on('monday', 'monday', 'Alex Doyle')
        st = firstrun.state(self.s)
        self.assertEqual(st['more_connected'], 0, 'monday.com is the main source, not one more')
        self.assertEqual(next(r for r in st['rail'] if r['key'] == 'other')['sub'], 'optional')
        self.on('slack', 'slack', '#ops')
        self.assertEqual(firstrun.more_connected(self.s), 1, 'a chat beside it is one more')
        # a mailbox, once there is one, is the main source: then both the tracker and the chat are more
        self.on('gmail', 'email', 'alex@northwind.example')
        self.assertEqual(firstrun.more_connected(self.s), 2)

    def test_a_chat_alone_passes(self):
        self.on('slack', 'slack', '#ops')
        st = firstrun.state(self.s)
        self.passes(st); self.assertEqual([x['type'] for x in st['sources']], ['slack'])

    def test_nothing_connected_does_not_pass(self):
        st = firstrun.state(self.s)
        self.assertEqual(st['step'], 'email'); self.assertEqual(st['sources'], []); self.assertEqual(st['todo'], 'connect your main source')
        self.assertFalse(next(r for r in st['rail'] if r['key'] == 'mail')['done'])
        # ...nor does a card with no source behind it: half-connected delivers nothing (setup._inbound)
        c = self.s.get_connector_by_type('monday'); self.s.save_connector({'ConnectorId': c['ConnectorId'], 'Active': 1}, 'owner')
        self.assertEqual(firstrun.state(self.s)['step'], 'email')

    def test_a_mailbox_still_passes(self):
        self.on('gmail', 'email', 'alex@northwind.example')
        st = firstrun.state(self.s)
        self.passes(st); self.assertEqual([(x['type'], x['address']) for x in st['sources']], [('gmail', 'alex@northwind.example')])

    def test_the_choices_are_the_catalogues_with_email_first(self):
        from taskuary import connectorcatalog
        from taskuary.channels import CH2SRC
        types = firstrun.source_types()
        self.assertEqual(types[:3], ('outlook', 'gmail', 'imap'), 'email first - the usual one')
        self.assertTrue({'teams', 'slack', 'whatsapp', 'discord', 'monday', 'jira', 'github', 'linear', 'asana'} <= set(types))
        self.assertEqual(set(types), set(connectorcatalog.source_types()))
        for t in types:
            card = connectorcatalog.by_type(t)
            self.assertFalse(card.get('planned'), t); self.assertIn(t, CH2SRC, f'{t} is offered as a source, so it must be polled')
        self.assertNotIn('anthropic', types); self.assertNotIn('mssql', types)
        self.assertEqual(firstrun.state(self.s)['source_types'], types)



class ConnectorNodeTests(unittest.TestCase):
    def test_an_npm_shim_with_no_node_installs_node_before_the_connector(self):
        """A client's live app, 2026-12-15: a portable CLI folder held npm.cmd and npx.cmd but no node.exe - the connector's Install saw npm and
        skipped Node, so the press changed nothing. Node itself is what is asked."""
        from taskuary import cliinstall, agents
        ran = []
        with mock.patch.object(cliinstall, 'WINDOWS', True), mock.patch.object(cliinstall, 'can_get_node', return_value=True), \
             mock.patch.object(cliinstall, 'npm', return_value='C:/CodexCLI/node/npm.cmd'), mock.patch.object(agents, 'node_exe', return_value=''), \
             mock.patch.object(cliinstall, 'ensure_on_path'), mock.patch('taskuary.acpadapter.install', return_value={'status': 'installed'}), mock.patch('taskuary.acpadapter.row', return_value={'pkg': 'x'}):
            out = cliinstall.connector('codex', runner=lambda cmd, timeout=900: (ran.append(cmd), (1, 'no winget'))[1])
        self.assertEqual(ran[:1], [cliinstall.NODE_WINGET], f'Node is installed first - {out}')


class FirstTaskTests(unittest.TestCase):
    """SETUP ENDS ON REAL WORK (firsttask.py, 2026-12-25): its last page shows the first task an agent worked on, read from what is on file - an agent's
    own work first, never one it did not touch, and never "about to start" over a start that was refused."""
    def setUp(self): self.s = MemoryStore(); self.s.set_setting('owner_email', 'alex@northwind.example', 'owner')

    def task(self, title, who='Erin Blake', **f):
        tid = self.s.create_task({'Title': title, 'Kind': 'general', 'Status': 'open', 'Assignee': 'agent:general', **f}, 'router')
        self.s.add_message({'TaskId': tid, 'ExternalId': title, 'Channel': 'email', 'FromName': who, 'FromEmail': f'{who.split()[0].lower()}@northwind.example',
                            'Subject': title, 'BodyText': f'Hi Alex,\n\nCan you look at {title}?', 'MailMetaJson': json.dumps({'auth': 'pass'}), 'Status': 'routed', 'SentAt': '2026-12-01 09:00:00'})
        return tid

    def turn(self, tid, said='Totalled it by site.'):
        from taskuary import chatlog, workerstate
        import time
        chatlog.put(self.s, tid, 'turn', 't:1', {'started': time.time() - 9}, state='working')
        for i, (k, body) in enumerate((('tool', {'name': 'Read', 'args': {'file_path': '/x/Timesheets.xlsx'}, 'id': 'c0', 'output': '9 rows', 'status': 'completed'}), ('said', {'text': said}))):
            chatlog.step(self.s, tid, 'run1', f'c{i}', {'k': k, **body}, state='completed')
        chatlog.put(self.s, tid, 'turn', 't:1', {'ended': time.time()}, state='done')
        workerstate.record(self.s, tid, 'run1', 'turn_end', text='done', source='api')

    def reply(self, tid, text='Hi Erin,\n\nIt came to 1,821 hours.\n\nAlex'):
        return self.s.add_review({'TaskId': tid, 'MessageId': self.s.last_inbound_on_task(tid)['MessageId'], 'Kind': 'draft_reply', 'Status': 'pending',
                                  'Channel': 'email', 'DraftText': text, 'Origin': 'agent'})

    def read(self, tid=None):
        from taskuary import firsttask
        return firsttask.read(self.s, tid)

    def test_a_reply_an_agent_wrote_is_shown_with_what_it_did_and_who_it_goes_to(self):
        tid = self.task('September overtime'); self.turn(tid); self.reply(tid)
        got = self.read()
        self.assertEqual((got['state'], got['tid'], got['ask']['who'], got['ask']['channel']), ('ready', tid, 'Erin Blake', 'email'))
        self.assertEqual([x['name'] for x in got['steps']], ['Read']); self.assertEqual(got['said'], 'Totalled it by site.')
        self.assertEqual((got['card']['kind'], got['card']['to']), ('reply', 'Erin Blake')); self.assertIn('1,821 hours', got['card']['text'])
        self.assertIn('September overtime', got['ask']['words'])

    def test_work_that_waits_for_his_press_comes_before_finished_work_and_the_one_on_the_page_stays(self):
        a = self.task('September overtime'); self.turn(a); self.reply(a)
        b = self.task('Site list'); self.turn(b, 'Five sites.')
        self.assertEqual((self.read()['tid'], self.read()['more']), (a, 1), 'ready first, though the finished one is newer')
        got = self.read(b)
        self.assertEqual((got['tid'], got['state'], got['said']), (b, 'done', 'Five sites.'), 'what he is reading is not swapped for another')

    def test_a_task_no_agent_touched_is_not_shown_as_its_work(self):
        self.task('Lunch on Friday', Kind='reply', Assignee='')
        got = self.read()
        self.assertEqual((got['state'], got['came'], got['waiting']), ('none', 1, 1))

    def test_a_refused_start_is_never_called_about_to_start_and_a_new_senders_is_his_to_let(self):
        from taskuary import ingest, senders
        tid = self.task('September overtime'); ingest.not_started(self.s, tid, 'The Sent Items could not be checked')
        self.assertEqual(self.read()['state'], 'none')
        ingest.not_started(self.s, tid, senders._said('Paula Vance is new here, so no agent starts by itself.', True))
        self.assertEqual((self.read()['state'], self.read()['tid']), ('held', tid))

    def test_nothing_new_and_a_computer_where_no_agent_runs_say_so(self):
        with mock.patch.object(firstrun, 'no_cli_here', return_value="agents don't run on Linux yet"): got = self.read()
        self.assertEqual((got['state'], got['came'], got['why']), ('none', 0, "agents don't run on Linux yet"))

    def test_reading_it_asks_no_ai_and_writes_nothing(self):
        tid = self.task('September overtime'); self.turn(tid); self.reply(tid); self.read()
        before = self.s._one('SELECT total_changes() n')['n']
        with mock.patch('taskuary.llm.chat', side_effect=AssertionError('an AI was asked'), create=True), mock.patch.object(server, 'store', self.s):
            got = TestClient(server.app).get(f'/api/setup/first-run/task?tid={tid}').json()
        self.assertEqual((got['state'], got['tid']), ('ready', tid)); self.assertEqual(self.s._one('SELECT total_changes() n')['n'], before)

    def test_only_the_first_time_ends_on_it(self):
        with detect():
            firstrun.set_dismissed(self.s, False, 'system'); self.assertTrue(firstrun.state(self.s)['first_time'])
            firstrun.set_dismissed(self.s, True, 'owner'); self.assertFalse(firstrun.state(self.s)['first_time'])
            firstrun.set_dismissed(self.s, False, 'owner'); self.assertFalse(firstrun.state(self.s)['first_time'], 'reopened from the top bar')
