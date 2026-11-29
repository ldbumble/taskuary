"""The three execution-core additions: proof of work (evidence, incl. what is MISSING),
the CI loop (draft PR + red build handed back to the agent), and typed proposals (an agent
asks, deterministic code validates, you approve). HTTP and pty faked.
"""
import json, unittest
from unittest import mock

from taskuary import ci, github, proof, proposals, terminal, verdicts
from taskuary.store import MemoryStore

DIFF = '''diff --git a/taskuary/pto.py b/taskuary/pto.py
--- a/taskuary/pto.py
+++ b/taskuary/pto.py
@@ -1,3 +1,4 @@
-old line
+new line
+another
diff --git a/tests/test_pto.py b/tests/test_pto.py
--- a/tests/test_pto.py
+++ b/tests/test_pto.py
@@ -0,0 +1 @@
+def test_it(): pass
'''


class ProofTests(unittest.TestCase):
    def test_files_and_diffstat(self):
        f = proof.files_from(DIFF)
        self.assertEqual([x['path'] for x in f], ['taskuary/pto.py', 'tests/test_pto.py'])
        self.assertEqual((f[0]['added'], f[0]['removed']), (2, 1))

    def test_tests_from_transcript(self):
        self.assertEqual(proof.tests_from('...\n322 passed in 100.54s\n')['passed'], 322)
        r = proof.tests_from('12 passed, 3 failed in 4.10s')
        self.assertEqual((r['passed'], r['failed'], r['runner']), (12, 3, 'pytest'))
        # pytest's REAL order puts failures first - a passed-first pattern read every red run as green
        r = proof.tests_from('=== 1 failed, 12 passed, 2 skipped in 3.20s ===')
        self.assertEqual((r['passed'], r['failed']), (12, 1))
        self.assertEqual(proof.tests_from('3 failed, 2 passed, 1 error in 1.0s')['failed'], 4)
        self.assertEqual(proof.tests_from('Tests:  2 failed, 9 passed')['failed'], 2)
        # the LAST run is the truth: a fixed suite must not report the earlier failure
        self.assertEqual(proof.tests_from('5 passed, 2 failed in 1s\n...\n7 passed in 2s')['failed'], 0)

    def test_more_runners_report_their_own_numbers(self):
        """Every runner's own summary line, with the numbers it actually prints."""
        r = proof.tests_from('test result: ok. 42 passed; 0 failed; 1 ignored')
        self.assertEqual((r['runner'], r['passed'], r['failed']), ('cargo', 42, 0))
        r = proof.tests_from('test result: FAILED. 39 passed; 3 failed; 0 ignored')
        self.assertEqual((r['passed'], r['failed']), (39, 3))
        # surefire counts the TOTAL, and its errors are failures
        r = proof.tests_from('Tests run: 42, Failures: 2, Errors: 1, Skipped: 0')
        self.assertEqual((r['runner'], r['passed'], r['failed']), ('maven', 39, 3))
        r = proof.tests_from('42 examples, 0 failures')
        self.assertEqual((r['runner'], r['passed'], r['failed']), ('rspec', 42, 0))
        r = proof.tests_from('1 example, 1 failure')
        self.assertEqual((r['passed'], r['failed']), (0, 1))
        r = proof.tests_from('OK (42 tests, 108 assertions)')
        self.assertEqual((r['runner'], r['passed'], r['failed']), ('phpunit', 42, 0))
        r = proof.tests_from('FAILURES!\nTests: 42, Assertions: 108, Failures: 3.')
        self.assertEqual((r['runner'], r['passed'], r['failed']), ('phpunit', 39, 3))
        # ERRORS! matched nothing before, so an errored suite read as no run at all
        r = proof.tests_from('ERRORS!\nTests: 42, Assertions: 108, Errors: 1.')
        self.assertEqual((r['runner'], r['passed'], r['failed']), ('phpunit', 41, 1))
        r = proof.tests_from('FAILURES!\nTests: 42, Assertions: 108, Errors: 1, Failures: 2.')
        self.assertEqual((r['passed'], r['failed']), (39, 3))
        # skips are neither passes nor failures
        r = proof.tests_from('OK, but incomplete, skipped, or risky tests!\nTests: 42, Assertions: 108, Skipped: 2.')
        self.assertEqual((r['runner'], r['passed'], r['failed']), ('phpunit', 40, 0))
        r = proof.tests_from('FAILURES!\nTests: 42, Assertions: 108, Failures: 3, Skipped: 4.')
        self.assertEqual((r['passed'], r['failed']), (35, 3))
        r = proof.tests_from('Ran 42 tests in 1.234s\n\nOK')
        self.assertEqual((r['runner'], r['passed'], r['failed']), ('unittest', 42, 0))
        r = proof.tests_from('Ran 42 tests in 1.234s\n\nFAILED (failures=3)')
        self.assertEqual((r['passed'], r['failed']), (39, 3))
        # failures and errors both count, and skips are neither
        r = proof.tests_from('Ran 5 tests in 0.1s\n\nFAILED (failures=1, errors=1, skipped=1)')
        self.assertEqual((r['passed'], r['failed']), (2, 2))
        # the OK line can carry a tail of its own
        r = proof.tests_from('Ran 10 tests in 1.2s\n\nOK (skipped=2)')
        self.assertEqual((r['passed'], r['failed']), (8, 0))


    def test_the_review_cases_that_used_to_read_wrong(self):
        """Three shapes a real run prints that the first pass got wrong.

        Each of these was a number a card would have shown somebody, which is
        the whole point of the gaps line: a figure that is confidently wrong
        costs more than an admitted gap.
        """
        # cargo prints doc-tests LAST, and it is 0/0 on most crates, so
        # last-match-wins turned a green suite into 0 passed.
        cargo = (
            "   Compiling mycrate v0.1.0\n"
            "    Finished test [unoptimized] target(s)\n"
            "     Running unittests src/lib.rs\n"
            "test result: ok. 42 passed; 0 failed; 1 ignored\n"
            "   Doc-tests mycrate\n"
            "running 1 test\n"
            "test src/lib.rs - add (line 3) ... ok\n"
            "test result: ok. 1 passed; 0 failed; 0 ignored\n"
        )
        r = proof.tests_from(cargo)
        self.assertEqual((r["runner"], r["passed"], r["failed"]), ("cargo", 43, 0))

        # A red cargo run keeps both numbers across the binaries.
        red = (
            "    Finished test [unoptimized] target(s)\n"
            "test result: FAILED. 39 passed; 3 failed; 0 ignored\n"
            "   Doc-tests mycrate\n"
            "test result: ok. 0 passed; 0 failed; 0 ignored\n"
        )
        r = proof.tests_from(red)
        self.assertEqual((r["passed"], r["failed"]), (39, 3))

        # rspec's pattern was unanchored, so prose about a suite read as a run.
        self.assertFalse(
            proof.tests_from(
                "we have 3 examples, 0 failures were seen in prod"
            )["ran"],
            "prose mentioning examples and failures is not a test result",
        )
        # and the real summary, which starts at column 0, still is one.
        r = proof.tests_from("Finished in 0.1s\n42 examples, 0 failures")
        self.assertEqual((r["runner"], r["passed"], r["failed"]), ("rspec", 42, 0))

    def test_a_new_runner_named_without_numbers_is_not_a_result(self):
        """The rule that keeps the gaps line trustworthy, held for the new runners."""
        for said in ('I will run cargo test next',
                     'running mvn test now',
                     'rspec is the suite here',
                     'phpunit will be run',
                     'Ran 42 tests in 1.234s'):      # no verdict yet: still going
            self.assertFalse(proof.tests_from(said)['ran'], said)

    def test_the_last_run_wins_for_the_new_runners_too(self):
        red = 'test result: FAILED. 39 passed; 3 failed'
        green = 'test result: ok. 42 passed; 0 failed'
        self.assertEqual(proof.tests_from(red + '\n...\n' + green)['failed'], 0)

    def test_two_cargo_runs_with_only_scaffolding_between_them_are_not_summed(self):
        """A Makefile running cargo twice, echoing nothing between.

        `Compiling` and `Finished` are start-of-invocation markers: they never
        appear between the binaries of one `cargo test`, so treating them as
        "same invocation" could only ever merge two separate runs - and that
        breaks the rule the rest of this file holds, that a suite which is now
        green does not report the earlier failure.
        """
        said = ('test result: FAILED. 7 passed; 3 failed\n'
                '   Compiling mycrate v0.1.0\n'
                '    Finished test [unoptimized] target(s)\n'
                'test result: ok. 10 passed; 0 failed\n')
        r = proof.tests_from(said)
        self.assertEqual((r['passed'], r['failed']), (10, 0))

    def test_a_cargo_run_the_walk_cannot_account_for_says_nothing(self):
        """The one place a wrong number would wear the green tone.

        If the walk breaks somewhere it does not understand, what survives is
        cargo's doc-tests line - normally 0 passed, 0 failed. Reported, that
        renders as an OK pill reading "0 tests passed" over a suite whose real
        result was never read, which is strictly worse than the gap this module
        exists to close. So it admits the hole instead.
        """
        said = ('test result: ok. 12 passed; 0 failed\n'
                'make: *** [test] Error 2\n'
                '   Doc-tests mycrate\n'
                'test result: ok. 0 passed; 0 failed\n')
        self.assertFalse(proof.tests_from(said)['ran'])

    def test_a_rustc_warning_does_not_break_the_walk(self):
        """A diagnostic before the doc-tests block is still one invocation."""
        said = ('     Running unittests src/lib.rs\n'
                'test result: ok. 2 passed; 0 failed\n'
                'warning: unused variable: `x`\n'
                ' --> src/lib.rs:5:9\n'
                '  |\n'
                '5 |     let x = 1;\n'
                '  |         ^\n'
                '   Doc-tests mycrate\n'
                'test result: ok. 0 passed; 0 failed\n')
        r = proof.tests_from(said)
        self.assertEqual((r['passed'], r['failed']), (2, 0))

    def test_the_cargo_receipt_agrees_with_the_numbers_beside_it(self):
        """`line` is printed under the pill so the figure can be checked.

        For a summed invocation the last binary's own result is the doc-tests
        0/0, so showing it would read "0 passed; 0 failed" underneath "43 tests
        passed" - a receipt that contradicts what it backs.
        """
        said = ('test result: ok. 42 passed; 0 failed\n'
                '   Doc-tests mycrate\n'
                'test result: ok. 1 passed; 0 failed\n')
        r = proof.tests_from(said)
        self.assertEqual(r['passed'], 43)
        self.assertNotIn('0 passed', r['line'])
        self.assertIn('43 passed', r['line'])

    def test_a_red_cargo_run_keeps_every_binary_around_its_failure_report(self):
        """Cargo's panic report sits between binary summaries in --no-fail-fast."""
        said = (
            '     Running unittests src/lib.rs\n'
            'test result: ok. 3 passed; 0 failed; 0 ignored\n'
            '     Running tests/it.rs\n'
            'running 2 tests\n'
            'test it_a ... FAILED\n'
            'test it_b ... ok\n'
            '\n'
            'failures:\n'
            '\n'
            '---- it_a stdout ----\n'
            "thread 'it_a' panicked at tests/it.rs:5:5:\n"
            'assertion `left == right` failed\n'
            '  left: 1\n'
            ' right: 2\n'
            'note: run with `RUST_BACKTRACE=1` environment variable to display a backtrace\n'
            '\n'
            'failures:\n'
            '    it_a\n'
            '\n'
            'test result: FAILED. 1 passed; 1 failed; 0 ignored\n'
            '   Doc-tests mycrate\n'
            'running 1 test\n'
            'test src/lib.rs - add (line 3) ... ok\n'
            'test result: ok. 1 passed; 0 failed; 0 ignored\n'
        )
        r = proof.tests_from(said)
        self.assertEqual((r['passed'], r['failed']), (5, 1))
        self.assertEqual(r['line'], '3 cargo test binaries: 5 passed; 1 failed')

    def test_phpunit_keeps_last_run_wins_across_all_four_endings(self):
        """One runner, one pattern - which is what makes the rule hold.

        tests_from returns on the first PATTERN that matches anywhere in the
        text, so while phpunit's endings sat in three separate entries the
        green one was reached first and a fixed-then-broken suite reported
        green. That is worse than the false gap this PR removes.
        """
        broke = ('OK (42 tests, 108 assertions)\n'
                 '$ phpunit\n'
                 'FAILURES!\n'
                 'Tests: 42, Assertions: 108, Failures: 3.\n')
        r = proof.tests_from(broke)
        self.assertEqual((r['runner'], r['passed'], r['failed']), ('phpunit', 39, 3))

        risky_then_red = ('OK, but incomplete, skipped, or risky tests!\n'
                          'Tests: 42, Assertions: 108.\n'
                          '$ phpunit\n'
                          'ERRORS!\n'
                          'Tests: 42, Assertions: 108, Errors: 1.\n')
        r = proof.tests_from(risky_then_red)
        self.assertEqual((r['passed'], r['failed']), (41, 1))

        fixed = ('FAILURES!\n'
                 'Tests: 42, Assertions: 108, Failures: 3.\n'
                 '$ phpunit\n'
                 'OK (42 tests, 108 assertions)\n')
        self.assertEqual(proof.tests_from(fixed)['failed'], 0)

    def test_an_expected_failure_is_not_a_failure(self):
        """unittest prints xfails on runs it calls OK.

        `OK (expected failures=2)` came out 8 passed and 2 failed, so the pill
        went red over a suite whose own last word was OK. An xfail is the one
        thing a suite marks as expected; counting it teaches people to stop
        reading the pill.
        """
        r = proof.tests_from('Ran 10 tests in 1.0s\n\nOK (expected failures=2)')
        self.assertEqual((r['passed'], r['failed']), (10, 0))
        r = proof.tests_from('Ran 10 tests in 1.0s\n\nFAILED (failures=1, expected failures=2)')
        self.assertEqual((r['passed'], r['failed']), (9, 1))

    def test_a_failed_verdict_with_no_counts_is_one_failure_not_all_of_them(self):
        """`FAILED (unexpected successes=1)` carries no failures= or errors=."""
        r = proof.tests_from('Ran 10 tests in 1.0s\n\nFAILED (unexpected successes=1)')
        self.assertEqual((r['passed'], r['failed']), (9, 1))

    def test_skips_are_not_passes_for_surefire_or_rspec(self):
        """The convention the rest of the module already holds."""
        r = proof.tests_from('Tests run: 42, Failures: 0, Errors: 0, Skipped: 5')
        self.assertEqual((r['runner'], r['passed'], r['failed']), ('maven', 37, 0))
        r = proof.tests_from('5 examples, 0 failures, 2 pending')
        self.assertEqual((r['runner'], r['passed'], r['failed']), ('rspec', 3, 0))

    def test_merely_mentioning_pytest_is_not_a_result(self):
        self.assertFalse(proof.tests_from('I will now run pytest on the suite')['ran'])
        self.assertFalse(proof.tests_from('')['ran'])

    def test_gather_states_the_gaps(self):
        s = MemoryStore()
        tid = s.create_task({'Title': 'PTO rounding', 'Kind': 'coding', 'Status': 'waiting'}, 't')
        rid = s.start_run(tid, 'coding', 'fix it', 'owner')
        s.update_run(rid, {'Status': 'done', 'DiffText': DIFF}, finished=True)
        with mock.patch.object(terminal, 'transcript_for', return_value=('12 passed in 3s', 'claude', 'sid')):
            p = proof.gather(s, tid)
        self.assertEqual(p['diffstat']['files'], 2)
        self.assertTrue(p['tests']['ran'])
        self.assertIn('not landed anywhere yet - no pull request and nothing pushed', p['gaps'])

    def test_gather_is_honest_when_empty(self):
        s = MemoryStore()
        tid = s.create_task({'Title': 'nothing', 'Kind': 'coding', 'Status': 'open'}, 't')
        with mock.patch.object(terminal, 'transcript_for', return_value=('', None, None)):
            p = proof.gather(s, tid)
        self.assertEqual(p['diffstat']['files'], 0)
        self.assertTrue(any('no file changes' in g for g in p['gaps']))
        self.assertTrue(any('no test run' in g for g in p['gaps']))


class ChecksTests(unittest.TestCase):
    def _resp(self, j, code=200):
        class R:
            status_code = code
            def json(self_inner): return j
            def raise_for_status(self_inner): pass
        return R()

    def test_failure_names_what_failed(self):
        runs = {'check_runs': [{'name': 'ci / test (3.10)', 'status': 'completed', 'conclusion': 'failure',
                                'html_url': 'u', 'output': {'summary': '2 tests failed'}},
                               {'name': 'ci / build', 'status': 'completed', 'conclusion': 'success'}]}
        with mock.patch('requests.get', side_effect=[self._resp(runs), self._resp({'statuses': []})]):
            ck = github.checks('t', 'o/r', 'sha')
        self.assertEqual(ck['state'], 'failure')
        self.assertEqual([f['name'] for f in ck['failed']], ['ci / test (3.10)'])

    def test_pending_and_none(self):
        with mock.patch('requests.get', side_effect=[self._resp({'check_runs': [{'name': 'x', 'status': 'in_progress'}]}),
                                                     self._resp({'statuses': []})]):
            self.assertEqual(github.checks('t', 'o/r', 's')['state'], 'pending')
        with mock.patch('requests.get', side_effect=[self._resp({'check_runs': []}), self._resp({'statuses': []})]):
            self.assertEqual(github.checks('t', 'o/r', 's')['state'], 'none')


def armed(s, ci_watch='feedback'):
    cid = s.get_connector_by_type('github')['ConnectorId']
    s.save_connector({'ConnectorId': cid, 'Secret': 'ghp_x', 'Active': 1}, 't')
    s.set_setting('ci_watch', ci_watch, 't')
    s.set_setting('agent_push_enabled', '1', 't')
    return s


class CiLoopTests(unittest.TestCase):
    def _task_with_pr(self, s):
        tid = s.create_task({'Title': 'importer', 'Kind': 'coding', 'Status': 'waiting'}, 't')
        ci._save_pr(s, tid, {'repo': 'o/r', 'number': 7, 'url': 'https://gh/pr/7', 'state': 'open'})
        return tid

    def test_red_build_reaches_the_agent_once(self):
        s = armed(MemoryStore()); tid = self._task_with_pr(s)
        fresh = {'number': 7, 'url': 'u', 'head': 'fix', 'sha': 'abc1234def', 'state': 'open'}
        ck = {'state': 'failure', 'total': 2, 'pending': 0,
              'failed': [{'name': 'ci / test', 'url': 'u', 'summary': '2 failed'}]}
        with mock.patch.object(github, 'pr', return_value=fresh), mock.patch.object(github, 'checks', return_value=ck), \
             mock.patch.object(terminal, 'say_to_task', return_value=True) as say:
            out = ci.check_task(s, tid)
            self.assertEqual((out['state'], out['fed'], out['handed']), ('failure', True, True))
            self.assertIn('ci / test', say.call_args[0][2]['BodyText'])
            again = ci.check_task(s, tid)      # same commit, same failures: told once
        self.assertFalse(again['fed'])

    def test_no_live_session_puts_it_back_on_the_owner(self):
        s = armed(MemoryStore()); tid = self._task_with_pr(s)
        with mock.patch.object(github, 'pr', return_value={'number': 7, 'url': 'u', 'head': 'f', 'sha': 'z', 'state': 'open'}), \
             mock.patch.object(github, 'checks', return_value={'state': 'failure', 'total': 1, 'pending': 0,
                                                              'failed': [{'name': 'lint', 'url': '', 'summary': ''}]}), \
             mock.patch.object(terminal, 'say_to_task', return_value=False):
            ci.check_task(s, tid)
        self.assertEqual(s.get_task(tid)['Status'], 'open')

    def test_a_session_held_for_a_stranger_puts_it_back_on_the_owner_too(self):
        "say_to_task refused (terminal.stranger_now): nothing went in, so it is the owner's, as with no session at all."
        from taskuary import origin
        s = armed(MemoryStore()); tid = self._task_with_pr(s)
        with mock.patch.object(github, 'pr', return_value={'number': 7, 'url': 'u', 'head': 'f', 'sha': 'z', 'state': 'open'}),              mock.patch.object(github, 'checks', return_value={'state': 'failure', 'total': 1, 'pending': 0,
                                                              'failed': [{'name': 'lint', 'url': '', 'summary': ''}]}),              mock.patch.object(terminal, 'say_to_task', side_effect=origin.Refusal(terminal.STRANGER_NOW)):
            self.assertFalse(ci.check_task(s, tid)['handed'])
        self.assertEqual(s.get_task(tid)['Status'], 'open')

    def test_green_says_nothing(self):
        s = armed(MemoryStore()); tid = self._task_with_pr(s)
        with mock.patch.object(github, 'pr', return_value={'number': 7, 'url': 'u', 'head': 'f', 'sha': 'z', 'state': 'open'}), \
             mock.patch.object(github, 'checks', return_value={'state': 'success', 'total': 3, 'pending': 0, 'failed': []}), \
             mock.patch.object(terminal, 'say_to_task') as say:
            out = ci.check_task(s, tid)
        self.assertEqual(out['state'], 'success'); say.assert_not_called()

    def test_poll_is_off_by_default(self):
        s = MemoryStore()
        self.assertEqual(s.get_settings()['ci_watch'], 'off')
        self.assertEqual(ci.poll(s), 0)

    def test_his_press_opens_the_pr_whatever_the_agents_switch_says(self):
        # the owner, 2026-11-25: a PR card refused because 'Agents may push / deploy' was off left him nothing to press. The switch says
        # whether an agent goes without asking; his press is the asking answered
        s = MemoryStore()
        cid = s.get_connector_by_type('github')['ConnectorId']
        s.save_connector({'ConnectorId': cid, 'Secret': 'x', 'Active': 1}, 't')
        tid = s.create_task({'Title': 't', 'Kind': 'coding', 'Status': 'open'}, 't')
        with self.assertRaises(RuntimeError) as e: ci.open_for_task(s, tid)
        self.assertNotIn('pushing is off', str(e.exception))                 # ...it goes on to read the branch, never refused by the switch


class FakeSession:
    def __init__(self, cwd='C:/repo'): self.cwd, self.alive, self.task_id, self.n = cwd, True, 1, 0


def git_says(**answers):
    """Fake taskuary.agents._git and _git_rc: keyed on the first arg of the git command. A push
    answer that says 'rejected' comes back with git's non-zero exit, as the real one does."""
    import contextlib
    def _g(cwd, *args, **kw): return answers.get(args[0], '')
    def _rc(cwd, *args, **kw): out = answers.get(args[0], ''); return (1 if 'rejected' in out else 0), out
    stack = contextlib.ExitStack()
    stack.enter_context(mock.patch('taskuary.agents._git', _g)); stack.enter_context(mock.patch('taskuary.agents._git_rc', _rc))
    return stack


class DirectPushTests(unittest.TestCase):
    """git_flow=direct: the commits already in the checkout go straight onto the default
    branch. Deliberately narrow, and every refusal is one the owner can act on."""
    def _armed(self):
        s = armed(MemoryStore())
        cid = s.get_connector_by_type('github')['ConnectorId']
        s.save_connector({'ConnectorId': cid, 'ConfigJson': json.dumps({'default_repo': 'o/r', 'default_base': 'main'})}, 't')
        s.set_setting('git_flow', 'direct', 't')
        tid = s.create_task({'Title': 'fix the importer', 'Kind': 'coding', 'Status': 'waiting'}, 't')
        return s, tid

    def test_pushes_and_records_where_it_went(self):
        s, tid = self._armed()
        with mock.patch.object(terminal, 'session_for', return_value=FakeSession()), \
             mock.patch.object(terminal, 'guess_repo', return_value=('o/r', '')), \
             git_says(**{'status': '', 'rev-list': '2', 'rev-parse': 'abc1234def567', 'push': 'Everything up-to-date', 'fetch': ''}):
            out = ci.push_direct(s, tid)
        self.assertEqual((out['branch'], out['commits'], out['sha'][:7]), ('main', 2, 'abc1234'))
        at = ci.landing_of(s, tid)
        self.assertEqual((at['kind'], at['branch']), ('push', 'main'))
        self.assertTrue(any('straight to main' in c['Body'] for c in s.list_comments(tid)))

    def test_dirty_checkout_is_refused_not_committed(self):
        s, tid = self._armed()
        with mock.patch.object(terminal, 'session_for', return_value=FakeSession()), \
             mock.patch.object(terminal, 'guess_repo', return_value=('o/r', '')), \
             git_says(**{'status': ' M taskuary/x.py', 'rev-list': '1'}):
            with self.assertRaises(RuntimeError) as e: ci.push_direct(s, tid)
        self.assertIn('uncommitted changes', str(e.exception))

    def test_nothing_ahead_is_nothing_to_do(self):
        s, tid = self._armed()
        with mock.patch.object(terminal, 'session_for', return_value=FakeSession()), \
             mock.patch.object(terminal, 'guess_repo', return_value=('o/r', '')), \
             git_says(**{'status': '', 'rev-list': '0', 'fetch': ''}):
            with self.assertRaises(RuntimeError) as e: ci.push_direct(s, tid)
        self.assertIn('nothing to push', str(e.exception))

    def test_a_silent_non_zero_exit_is_a_refusal_too(self):
        """git writes push output to stderr and _git() returned '' for any failure - so a rejected
        push used to be filed as 'Pushed' (audit 2026-09-02)."""
        s, tid = self._armed()
        with mock.patch.object(terminal, 'session_for', return_value=FakeSession()), \
             mock.patch.object(terminal, 'guess_repo', return_value=('o/r', '')), \
             git_says(**{'status': '', 'rev-list': '1', 'rev-parse': 'z', 'fetch': ''}), \
             mock.patch('taskuary.agents._git_rc', lambda cwd, *a, **k: (128, '')):
            with self.assertRaises(RuntimeError) as e: ci.push_direct(s, tid)
        self.assertIn('git refused the push', str(e.exception))
        self.assertIsNone(ci.landing_of(s, tid))

    def test_rejected_push_is_never_forced(self):
        s, tid = self._armed()
        with mock.patch.object(terminal, 'session_for', return_value=FakeSession()), \
             mock.patch.object(terminal, 'guess_repo', return_value=('o/r', '')), \
             git_says(**{'status': '', 'rev-list': '1', 'rev-parse': 'z', 'fetch': '',
                         'push': '! [rejected] main -> main (fetch first)'}):
            with self.assertRaises(RuntimeError) as e: ci.push_direct(s, tid)
        self.assertIn('never force-pushes', str(e.exception))

    def test_his_push_goes_with_the_agents_switch_off(self):
        s, tid = self._armed()
        s.set_setting('agent_push_enabled', '0', 't')
        try: ci.push_direct(s, tid)
        except RuntimeError as e: self.assertNotIn('pushing is off', str(e))

    def test_land_follows_the_setting(self):
        s, tid = self._armed()
        with mock.patch.object(ci, 'push_direct', return_value={'sha': 'x'}) as direct, \
             mock.patch.object(ci, 'open_for_task') as pr:
            ci.land(s, tid)
        direct.assert_called_once(); pr.assert_not_called()
        s.set_setting('git_flow', 'pr', 't')
        with mock.patch.object(ci, 'push_direct') as direct2, \
             mock.patch.object(ci, 'open_for_task', return_value={'number': 1}) as pr2:
            ci.land(s, tid)
        pr2.assert_called_once(); direct2.assert_not_called()

    def test_ci_feedback_on_a_direct_push_says_it_is_already_on_the_branch(self):
        s, tid = self._armed()
        ci._save_push(s, tid, {'repo': 'o/r', 'branch': 'main', 'sha': 'abc1234def', 'state': 'pushed'})
        ck = {'state': 'failure', 'total': 1, 'pending': 0,
              'failed': [{'name': 'ci / test', 'url': 'u', 'summary': '1 failed'}]}
        with mock.patch.object(github, 'checks', return_value=ck), \
             mock.patch.object(terminal, 'say_to_task', return_value=True) as say:
            out = ci.check_task(s, tid)
        self.assertEqual((out['state'], out['kind']), ('failure', 'push'))
        told = say.call_args[0][2]['BodyText']
        self.assertIn('ALREADY on the branch', told)
        self.assertNotIn('do not merge', told)          # there is no PR to hold anything back


class ProposalTests(unittest.TestCase):
    def test_parse_and_validate(self):
        text = ('working…\nTASKUARY-PROPOSE {"action": "open_pr", "why": "tests pass"}\n'
                'TASKUARY-PROPOSE {"action": "nonsense"}\nTASKUARY-PROPOSE not json\n')
        ps = proposals.parse(text)
        self.assertEqual([p['action'] for p in ps], ['open_pr'])
        s = MemoryStore()
        self.assertTrue(proposals.validate(s, ps[0])[0])           # ...a card for his press with the agents' push switch off (its default)

    def test_a_refusal_names_the_switch_and_says_it_is_his_choice(self):
        # a walk, 2026-11-18: "open_pr is not permitted - the owner has that switch off" named no switch, and the agent told the owner to "turn
        # on pull requests under Policies" - a page of mail rules with no such switch. The refusal names the switch, as his choice
        s = MemoryStore(); s.set_setting('playbooks_enabled', '0', 'owner')
        p = {'action': 'save_skill', 'slug': 'refunds', 'text': '# Refunds\nwhen: a customer asks for a refund\nsteps: check the order, then refund it'}
        ok, why = proposals.validate(s, p)
        self.assertFalse(ok); self.assertIn('"Use skills" is off', why)
        self.assertIn("the owner's choice", why); self.assertIn('nothing waits on it', why); self.assertNotIn('turns it on', why)
        s.set_setting('playbooks_enabled', '1', 'owner')
        self.assertTrue(proposals.validate(s, p)[0])

    def test_a_switch_no_card_may_turn_says_to_ask_for_the_act(self):
        # "agent_push_enabled is not a switch a proposal may touch" was the whole answer: refused, and nothing to ask with instead
        for c in ({'name': 'agent_push_enabled', 'value': True}, {'connector': 'github', 'name': 'agents_push', 'value': True}):
            with self.subTest(c):
                ok, why = proposals.validate(MemoryStore(), {'action': 'settings', 'changes': [c]})
                self.assertFalse(ok); self.assertIn('propose the act itself', why)

    def test_a_github_comment_card_stands_with_the_cards_switches_off(self):
        # the owner, 2026-11-25: a card refused by a switch left the agent saying in words it could not. 'Reply to issue/PR authors' is off as it
        # ships - his press on the comment card is the say-so
        s = MemoryStore()
        s.save_connector({'Type': 'github', 'Name': 'GitHub', 'Active': 1, 'ConfigJson': json.dumps({'reply_comments': False})}, 'owner')
        self.assertTrue(proposals.validate(s, {'action': 'comment_issue', 'body': 'fixed'})[0])
        self.assertTrue(proposals.validate(s, {'action': 'close_issue'})[0])

    def test_collect_queues_a_review_and_records_refusals(self):
        s = MemoryStore(); s.set_setting('agent_push_enabled', '1', 't')
        tid = s.create_task({'Title': 't', 'Kind': 'coding', 'Status': 'open'}, 't')
        with mock.patch.object(ci, 'pr_why', return_value=''):
            made = proposals.collect(s, tid, 'TASKUARY-PROPOSE {"action": "open_pr", "why": "ready"}\n'
                                             'TASKUARY-PROPOSE {"action": "comment_issue", "body": "hi"}')
        self.assertEqual([m['action'] for m in made], ['open_pr'])   # replies switch is off
        rv = s.get_review(made[0]['reviewId'])
        self.assertEqual((rv['Kind'], rv['Status']), ('action', 'pending'))
        self.assertIn('DRAFT pull request', rv['Reason'])
        self.assertTrue(any('PROPOSAL REFUSED' in c['Body'] for c in s.list_comments(tid)))

    def test_a_pull_request_card_says_what_it_opens_and_opens_what_it_said(self):
        """The card gallery, 2026-11-25: a PR card showed the agent's body alone - no title, repository or branch - and the press then opened it
        under the task's own title and summary, the agent's words dropped. Its card carries what the press reads (ci.pr_plan), and the press
        opens it with the words the card showed."""
        from taskuary import github, terminal
        s = armed(MemoryStore()); tid = s.create_task({'Title': 'Fix the ledger rounding', 'Kind': 'coding', 'Status': 'open', 'Tags': 'repo:northwind/ledger'}, 't')
        ses = mock.Mock(cwd='C:/work/ledger')
        from taskuary import landing
        with mock.patch.object(terminal, 'session_for', return_value=ses), mock.patch.object(ci, 'branch_for', return_value='fix-rounding'), \
             mock.patch.object(ci, 'base_of', return_value='master'), mock.patch.object(ci, 'pr_why', return_value=''), \
             mock.patch.object(landing, '_push_as_agent', return_value=(0, '', '')):
            rid = proposals.collect(s, tid, 'TASKUARY-PROPOSE {"action": "open_pr", "title": "Keep cents in totals", "body": "Rounds to two places."}')[0]['reviewId']
            pr = json.loads(s.get_review(rid)['DraftText'])['pr']
            self.assertEqual((pr['repo'], pr['branch'], pr['base']), ('northwind/ledger', 'fix-rounding', 'master'))
            self.assertEqual(pr['title'], 'Keep cents in totals')   # ...no task handle in what leaves the computer
            with mock.patch.object(ci, '_conn', return_value={'Secret': 'tok'}), \
                 mock.patch.object(github, 'open_pr', return_value={'number': 9, 'url': 'u'}) as op:
                verdicts.decide(s, s.get_review(rid), 'approve')
        (_tok, repo, head, base, title, body), _ = op.call_args
        self.assertEqual((repo, head, base, title), ('northwind/ledger', 'fix-rounding', 'master', pr['title']))
        self.assertIn('Rounds to two places.', body)

    def test_approving_runs_it_and_rejecting_does_not(self):
        s = armed(MemoryStore()); tid = s.create_task({'Title': 't', 'Kind': 'coding', 'Status': 'open'}, 't')
        with mock.patch.object(ci, 'pr_why', return_value=''): rid = proposals.collect(s, tid, 'TASKUARY-PROPOSE {"action": "open_pr"}')[0]['reviewId']
        with mock.patch.object(ci, 'open_for_task', return_value={'number': 9, 'url': 'u'}) as op:
            out = verdicts.decide(s, s.get_review(rid), 'approve')
        op.assert_called_once()
        self.assertEqual((out['status'], out['result']['pr']), ('approved', 9))
        with mock.patch.object(ci, 'pr_why', return_value=''): rid2 = proposals.collect(s, tid, 'TASKUARY-PROPOSE {"action": "open_pr"}')[0]['reviewId']
        with mock.patch.object(ci, 'open_for_task') as op2:
            verdicts.decide(s, s.get_review(rid2), 'reject')
        op2.assert_not_called()
        self.assertEqual(s.get_review(rid2)['Status'], 'rejected')

    def test_his_approve_opens_the_pr_though_the_agents_switch_went_off(self):
        s = armed(MemoryStore()); tid = s.create_task({'Title': 't', 'Kind': 'coding', 'Status': 'open'}, 't')
        with mock.patch.object(ci, 'pr_why', return_value=''): rid = proposals.collect(s, tid, 'TASKUARY-PROPOSE {"action": "open_pr"}')[0]['reviewId']
        s.set_setting('agent_push_enabled', '0', 't')                # ...the agents may not go alone; his press is not theirs
        with mock.patch.object(ci, 'open_for_task', return_value={'number': 7, 'url': 'https://github.com/northwind/ledger/pull/7'}) as op:
            verdicts.decide(s, s.get_review(rid), 'approve')
        op.assert_called_once()


if __name__ == '__main__':
    unittest.main()
