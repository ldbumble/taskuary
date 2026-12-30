"""The three execution-core additions: proof of work (evidence, incl. what is MISSING),
the CI loop (draft PR + red build handed back to the agent), and typed proposals (an agent
asks, deterministic code validates, you approve). HTTP and pty faked.
"""
import json, threading, time, unittest
from unittest import mock

import pytest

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


def armed(s):
    cid = s.get_connector_by_type('github')['ConnectorId']
    s.save_connector({'ConnectorId': cid, 'Secret': 'ghp_x', 'Active': 1}, 't')
    s.set_setting('agent_push_enabled', '1', 't')
    return s


class CiLoopTests(unittest.TestCase):
    def _task_with_pr(self, s):
        tid = s.create_task({'Title': 'importer', 'Kind': 'coding', 'Status': 'waiting'}, 't')
        ci._save_pr(s, tid, {'repo': 'o/r', 'number': 7, 'url': 'https://gh/pr/7', 'state': 'open'})
        return tid

    def check(self, s, tid, how='told', **ck):
        "One read of its checks -> (what check_task said, what the agent was handed)."
        from taskuary import general
        from datetime import datetime, timezone
        ck = {'state': 'failure', 'total': 2, 'pending': 0, 'at': datetime.now(timezone.utc).isoformat(), 'failed': [{'name': 'ci / test', 'url': 'u', 'summary': '2 failed'}], **ck}
        with mock.patch.object(github, 'pr', return_value={'number': 7, 'url': 'u', 'head': 'fix', 'sha': 'abc1234def', 'state': 'open'}), \
             mock.patch.object(github, 'checks', return_value=ck), mock.patch.object(general, 'event_in', return_value=how) as say:
            return ci.check_task(s, tid), say.call_args[0][2] if say.called else None

    def test_red_build_reaches_the_agent_once(self):
        s = armed(MemoryStore()); tid = self._task_with_pr(s)
        out, said = self.check(s, tid)
        self.assertEqual((out['state'], out['told']), ('failure', True)); self.assertIn('ci / test: 2 failed', said)
        self.assertIsNone(self.check(s, tid)[1], 'same commit, same failures: told once')

    def test_a_verdict_stays_owed_until_it_is_handed_over(self):
        # the loop review, 2026-12-28: struck off before its hand-over, a verdict the app closed on was in no event and never read again
        from taskuary import checkback
        s = armed(MemoryStore()); tid = self._task_with_pr(s); owed = lambda: ci.record(s, tid)['checks']['o/r#7'].get('owed')
        with mock.patch.object(ci.logger, 'warning'), mock.patch.object(ci, '_keep', self._until_closed()), self.assertRaises(KeyboardInterrupt): self._closed_on(s, tid)
        self.assertEqual(owed(), checkback.BOOT); self.assertIsNone(self.check(s, tid)[1], 'this run is handing it over: no second read tells it again')
        with mock.patch.object(checkback, 'BOOT', 'the next run'): self.assertIn('ci / test', self.check(s, tid)[1])
        ci._keep(s, tid, {**(r := ci.record(s, tid)), 'checks': {k: {**v, 'owed': True} for k, v in r['checks'].items()}})
        self.assertIn('ci / test', self.check(s, tid)[1]); self.assertIsNone(owed())

    def test_a_verdict_whose_hand_over_broke_is_told_at_the_next_look(self):
        # ...claimed by this run of the app, it was read by nobody until a restart
        from taskuary import general
        s = armed(MemoryStore()); tid = self._task_with_pr(s)
        with mock.patch.object(general, 'nobody', side_effect=RuntimeError('database is locked')), self.assertRaises(RuntimeError): self.check(s, tid, how='')
        self.assertIn('ci / test', self.check(s, tid)[1]); self.assertIsNone(self.check(s, tid)[1], 'and once')

    def _closed_on(self, s, tid):
        from taskuary import general
        with mock.patch.object(general, 'nobody', side_effect=KeyboardInterrupt): self.check(s, tid, how='')

    def _until_closed(self):
        "The record as the closing app left it: its claim written, and nothing after."
        kept, real = [], ci._keep
        return lambda *a: kept or (kept.append(1), real(*a))

    def test_checks_the_days_ceiling_holds_are_said_on_the_task_once_and_told_later(self):
        from taskuary import brainroute
        s = armed(MemoryStore()); tid = self._task_with_pr(s); said = lambda: [c['Body'] for c in s.list_comments(tid) if 'ci / test' in c['Body']]
        with mock.patch.object(brainroute, 'auto_held', return_value='today is over its limit'):
            for _ in range(2): self.assertIsNone(self.check(s, tid)[1])
        self.assertEqual(len(said()), 1); self.assertIn('today is over its limit', said()[0]); self.assertEqual(s.get_task(tid)['Status'], 'open')
        self.assertIn('ci / test', self.check(s, tid)[1], 'and its agent hears it once it may')

    def test_checks_are_told_under_a_card_that_failed_and_kept_under_one_he_has_not_pressed(self):
        # the loop audit, 2026-12-27: a failed card's Try again kept what GitHub said from the agent
        for failed, told in ((False, False), (True, True)):
            with self.subTest(failed=failed):
                s = armed(MemoryStore()); tid = self._task_with_pr(s)
                rid = s.add_review({'TaskId': tid, 'Kind': 'action', 'Status': 'pending', 'DraftText': json.dumps({'action': 'run_tool'})})
                if failed: s.review_act_failed(rid, 'the site refused it', 'owner')
                self.assertEqual(bool(self.check(s, tid)[0]['told']), told); self.assertEqual(s.get_review(rid)['Status'], 'pending')

    def test_no_agent_to_tell_puts_it_back_on_the_owner(self):
        s = armed(MemoryStore()); tid = self._task_with_pr(s)
        self.assertFalse(self.check(s, tid, how='')[0]['told'])
        self.assertEqual(s.get_task(tid)['Status'], 'open')
        self.assertTrue([c for c in s.list_comments(tid) if 'ci / test' in c['Body']], 'said on the task')

    def test_a_hand_over_that_failed_leaves_the_verdict_for_its_next_turn(self):
        from taskuary import events
        s = armed(MemoryStore()); tid = self._task_with_pr(s)
        self.check(s, tid, how='failed')
        self.assertTrue([e for e in events.pending(s, tid) if 'ci / test' in str(e)], 'marked told, and in no turn and no event')

    def test_checks_that_ended_before_the_turn_did_are_told_unless_the_agent_looked(self):
        # the loop audit, 2026-12-27: checks that failed ten seconds before its turn's end were told to nobody, on this read or any other
        from datetime import datetime, timedelta, timezone
        at = (datetime.now(timezone.utc) - timedelta(seconds=10)).isoformat()
        for looked, told in ((None, True), ('gh pr checks 9 -R o/r', True), ('gh pr merge 7', True), ('gh pr checks 7 -R o/r', False), ('gh run view 123 --log-failed', False)):
            with self.subTest(looked):
                s = armed(MemoryStore()); tid = self._task_with_pr(s)
                s._exec("INSERT INTO chatlog (TaskId, Kind, Key, State, At, Body) VALUES (?, 'turn', 't:1', 'done', ?, ?)", (tid, time.time() - 60, json.dumps({'ended': time.time()})))
                if looked: s.audit('task', tid, 'host_cli_ran', 'taskuary', 'system', {'command': looked, 'rc': 0})
                self.assertEqual(bool(self.check(s, tid, at=at)[1]), told)

    def test_checks_it_waits_for_are_its_own_to_watch_while_it_works_and_told_once_it_rests_unless_it_saw_them(self):
        """The owner, 2026-12-29: "let the agent itself monitor it no?" - its turn was polling GitHub, and Taskuary said the same into it. A look at another
        pull request, or one begun before these ended, is no look at the result: it is told, or the task stands with nobody the wiser."""
        from taskuary import general
        from datetime import datetime, timedelta, timezone
        end = time.time() - 20; at = datetime.fromtimestamp(end, timezone.utc).isoformat()
        for looked, began, told in ((None, 0, True), ('gh pr checks 7 -R o/r', end + 5, False), ('gh pr checks 7 -R o/r', end - 1, True), ('gh pr checks 7 --repo o/r --watch', end - 60, False),
                                    ('gh pr checks 7 -R o/other', end + 5, True), ('gh pr checks 9 -R o/r', end + 5, True), ('gh run view 123', end + 5, True), ('gh pr merge 7', end + 5, True)):
            with self.subTest(looked=looked, began=began - end):
                s = armed(MemoryStore()); tid = self._task_with_pr(s)
                self.check(s, tid, state='pending', pending=2, failed=[])
                with mock.patch.object(general, 'working', return_value=True): self.assertIsNone(self.check(s, tid, at=at)[1], 'said into a turn at work')
                if looked: s.audit('task', tid, 'host_cli_ran', 'taskuary', 'system', {'command': looked, 'rc': 0, 'began': began})
                self.assertEqual(bool(self.check(s, tid, at=at)[1]), told)
                self.assertIsNone(self.check(s, tid, at=at)[1], 'once')

    def test_a_failure_from_long_ago_is_no_news_the_first_time_it_is_read(self):
        s = armed(MemoryStore()); tid = self._task_with_pr(s)
        self.assertIsNone(self.check(s, tid, at='2026-01-02T03:04:05Z')[1])

    def test_a_pull_request_its_agent_opened_from_its_own_shell_is_watched_too(self):
        s = armed(MemoryStore()); tid = s.create_task({'Title': 'importer', 'Kind': 'coding'}, 't')
        s.audit('task', tid, 'pr_opened', 'agent', 'agent', {'repo': 'o/r', 'number': 7})
        self.assertIn('o/r #7', self.check(s, tid)[1])

    def test_checks_held_behind_a_card_say_when_they_ended(self):
        "His chat, 2026-12-28: checks that ended at 6:25 waited behind a merge card and read, at 7:19, as if they had just come."
        from datetime import datetime, timedelta, timezone
        s = armed(MemoryStore()); tid = self._task_with_pr(s); at = datetime.now(timezone.utc) - timedelta(minutes=54)
        said = self.check(s, tid, at=at.isoformat())[1]
        self.assertIn(f"GitHub's checks ended {at.astimezone():%b %d, %I:%M %p}".replace(' 0', ' '), said); self.assertNotIn('are in', said)

    def test_green_is_told_where_it_was_waited_for(self):
        s = armed(MemoryStore()); tid = self._task_with_pr(s)
        self.assertIsNone(self.check(s, tid, state='pending', pending=2, failed=[])[1])
        self.assertIn('none of the 2 failed', self.check(s, tid, state='success', failed=[])[1])

    def test_checks_that_cannot_be_read_are_said_on_the_task_once_and_wake_nobody(self):
        "Each read failed and only the log knew: a task waiting for its checks stood waiting for good. Said when it is no longer known to be running."
        s = armed(MemoryStore()); tid = self._task_with_pr(s); said = lambda: [c['Body'] for c in s.list_comments(tid) if 'could not be read' in c['Body']]
        self.check(s, tid, state='pending', pending=2, failed=[])
        for n in range(ci.UNREAD + 2):
            self.assertIsNone(self.check(s, tid, unread='401 Unauthorized')[1], 'a read that failed is no event of his work')
            self.assertEqual(len(said()), int(n + 1 >= ci.UNREAD))
        self.assertIn('o/r#7', said()[0]); self.assertIn('401', said()[0]); self.assertEqual(s.get_task(tid)['Status'], 'open')
        self.assertIn('none of the 2 failed', self.check(s, tid, state='success', failed=[])[1], 'and told once GitHub answers')

    def test_checks_unread_while_its_agent_worked_are_said_once_when_it_stops(self):
        from taskuary import general
        s = armed(MemoryStore()); tid = self._task_with_pr(s); said = lambda: [c for c in s.list_comments(tid) if 'could not be read' in c['Body']]
        with mock.patch.object(general, 'working', return_value=True):
            for _ in range(ci.UNREAD + 1): self.check(s, tid, unread='503')
        self.assertFalse(said())
        for _ in range(3): self.check(s, tid, unread='503')
        self.assertEqual(len(said()), 1)

    def test_a_task_he_closed_while_github_was_read_stays_closed(self):
        s = armed(MemoryStore())
        for ck, reads in (({'unread': '503'}, ci.UNREAD), ({}, 1)):
            with self.subTest(ck):
                tid = self._task_with_pr(s); lines = len(s.list_comments(tid)); real = ci.watched
                for _ in range(reads - 1): self.check(s, tid, **ck)
                def closes(store, t): w = real(store, t); s.update_task(t, {'Status': 'done'}, 'owner'); return w
                with mock.patch.object(ci, 'watched', side_effect=closes): self.check(s, tid, how='', **ck)
                self.assertEqual((s.get_task(tid)['Status'], len(s.list_comments(tid))), ('done', lines))

    def test_two_reads_at_once_say_it_once_and_one_he_closes_at_that_moment_stays_closed(self):
        from taskuary import general
        for closes in (False, True):
            with self.subTest(closes=closes):
                s = armed(MemoryStore()); tid = self._task_with_pr(s); gate = threading.Barrier(2)
                for _ in range(ci.UNREAD - 1): self.check(s, tid, unread='503')
                def both(store, t):                       # ...the sync's read and his own look, each past GitHub before either wrote
                    gate.wait(20)
                    if closes: s.update_task(t, {'Status': 'done'}, 'owner')
                    return False
                with mock.patch.object(general, 'working', side_effect=both), mock.patch.object(github, 'checks', return_value={'unread': '503'}), \
                     mock.patch.object(github, 'pr', return_value={'sha': 'abc1234def', 'state': 'open'}):
                    ts = [threading.Thread(target=ci.check_task, args=(s, tid)) for _ in range(2)]; [t.start() for t in ts]; [t.join(30) for t in ts]
                said = [c for c in s.list_comments(tid) if 'could not be read' in c['Body']]
                self.assertEqual((len(said), s.get_task(tid)['Status']), (0, 'done') if closes else (1, 'open'))

    def test_checks_already_told_that_cannot_be_read_again_are_no_news(self):
        s = armed(MemoryStore()); tid = self._task_with_pr(s); self.check(s, tid)
        for _ in range(ci.UNREAD + 1): self.check(s, tid, unread='503')
        self.assertFalse([c for c in s.list_comments(tid) if 'could not be read' in c['Body']]); self.assertEqual(s.get_task(tid)['Status'], 'waiting')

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
    """A push straight onto the default branch is the agent's own `git push` (the owner, 2026-12-01: "one way always"): the land door asked
    for it says so, and CI still follows a push that went."""
    def _armed(self):
        s = armed(MemoryStore())
        cid = s.get_connector_by_type('github')['ConnectorId']
        s.save_connector({'ConnectorId': cid, 'ConfigJson': json.dumps({'default_repo': 'o/r', 'default_base': 'main'})}, 't')
        tid = s.create_task({'Title': 'fix the importer', 'Kind': 'coding', 'Status': 'waiting'}, 't')
        return s, tid

    @pytest.mark.timeout(60)
    def test_the_land_door_asked_to_push_straight_says_it_is_the_agents_own_git_push(self):
        from fastapi import HTTPException
        from taskuary import landing, server
        self.assertNotIn('push_direct', proposals.ACTIONS)
        self.assertFalse(hasattr(ci, 'push_direct'))
        s, tid = self._armed()
        with mock.patch.object(server, 'store', s), self.assertRaises(HTTPException) as e: server.task_land(tid, flow='direct')
        self.assertEqual(e.exception.status_code, 422); self.assertEqual(e.exception.detail, landing.PUSHED_BY_SHELL)

    def test_ci_feedback_on_a_direct_push_says_it_is_already_on_the_branch(self):
        s, tid = self._armed()
        ci._save_push(s, tid, {'repo': 'o/r', 'branch': 'main', 'sha': 'abc1234def', 'state': 'pushed'})
        from datetime import datetime, timezone
        ck = {'state': 'failure', 'total': 1, 'pending': 0, 'at': datetime.now(timezone.utc).isoformat(),
              'failed': [{'name': 'ci / test', 'url': 'u', 'summary': '1 failed'}]}
        from taskuary import general
        with mock.patch.object(github, 'checks', return_value=ck), mock.patch.object(general, 'event_in', return_value='told') as say: out = ci.check_task(s, tid)
        self.assertEqual((out['state'], out['told']), ('failure', True))
        told = say.call_args[0][2]
        self.assertIn('ci / test', told)                # the check that failed is what the agent is told


class ProposalTests(unittest.TestCase):
    def test_parse_and_validate(self):
        text = ('working…\nTASKUARY-PROPOSE {"action": "open_pr", "why": "tests pass"}\n'
                'TASKUARY-PROPOSE {"action": "nonsense"}\nTASKUARY-PROPOSE not json\n')
        ps = proposals.parse(text)
        self.assertEqual([p['action'] for p in ps], ['open_pr'])
        s = MemoryStore()
        self.assertTrue(proposals.validate(s, ps[0])[0])           # ...a card for his press with the agents' push switch off (its default)

    def test_a_switch_no_card_may_turn_says_to_ask_for_the_act(self):
        # "agent_push_enabled is not a switch a proposal may touch" was the whole answer: refused, and nothing to ask with instead
        for c in ({'name': 'agent_push_enabled', 'value': True}, {'connector': 'github', 'name': 'agents_push', 'value': True}):
            with self.subTest(c):
                ok, why = proposals.validate(MemoryStore(), {'action': 'settings', 'changes': [c]})
                self.assertFalse(ok); self.assertTrue(why)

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
        # ...the refusal is the caller's answer and an audit row - never a comment written on his task (audit-in-the-way, deletion 4)
        self.assertEqual(s.list_comments(tid), [])
        self.assertTrue(s._rows("SELECT 1 FROM audit WHERE Action='proposal_refused'"))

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
