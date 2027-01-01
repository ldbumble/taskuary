"""Updating a CLI that is already here, from the AI CLI agents page.

From the owner, 2026-09-11: codex 0.148.0 refused every run because the model pinned in its own
config needed a newer Codex - "we should have a button to update codex on the cli page". Installing
again is not updating: codex keeps itself under ~/.codex/packages/<version> behind a junction, and
an `npm -g` over that leaves a second copy with the old one still first on PATH. A CLI that ships
its own updater is the one that knows where it put itself.
"""
import unittest
from unittest import mock

from taskuary import cliinstall, clis, guard, server


class PlanTests(unittest.TestCase):
    def test_the_cli_s_own_updater_comes_before_the_package_manager(self):
        self.assertEqual([r['how'] for r in cliinstall.update_plan('codex', has_npm=True)], ['self', 'npm'])
        self.assertEqual([r['how'] for r in cliinstall.update_plan('claude', has_npm=True)], ['self', 'npm'])

    def test_a_road_that_needs_node_is_not_offered_without_node(self):
        self.assertEqual([r['how'] for r in cliinstall.update_plan('codex', has_npm=False)], ['self'])
        self.assertEqual(cliinstall.update_plan('gemini', has_npm=False), [])

    def test_nothing_is_updatable_that_taskuary_has_no_updater_for(self):
        self.assertEqual(cliinstall.update_plan('muse'), [])
        self.assertEqual(cliinstall.update_plan('rm -rf /'), [])


class RunTests(unittest.TestCase):
    def setUp(self):
        cliinstall.reset(); self.addCleanup(cliinstall.reset)
        ok = mock.patch.object(cliinstall, 'broken', return_value=''); ok.start(); self.addCleanup(ok.stop)

    def _update(self, name, rc=0, out='updated', found='/usr/local/bin/codex'):
        ran = []
        with mock.patch.object(cliinstall, '_run', side_effect=lambda cmd, **kw: (ran.append(cmd), (rc, out))[1]), \
                mock.patch.object(cliinstall, 'find', return_value=found), \
                mock.patch.object(cliinstall, 'npm', return_value='npm'):
            return cliinstall.update(name), ran

    def test_it_runs_the_updater_through_the_binary_it_actually_found(self):
        """A GUI app keeps the PATH it was launched with, so the name on its own may not resolve."""
        out, ran = self._update('codex')
        self.assertEqual(ran, [['/usr/local/bin/codex', 'update']])
        self.assertEqual(out['phase'], 'done'); self.assertEqual(out['verb'], 'update')
        self.assertEqual(out['detail'], 'updated')          # what the updater said, not our words
        self.assertEqual(self._update('codex', out='')[0]['detail'], 'codex is up to date')

    def test_a_failed_updater_falls_through_to_the_next_road(self):
        ran = []
        def run(cmd, **kw):
            ran.append(cmd)
            return (1, 'unknown command "update"') if len(ran) == 1 else (0, 'ok')
        with mock.patch.object(cliinstall, '_run', side_effect=run), \
                mock.patch.object(cliinstall, 'find', return_value='/usr/local/bin/codex'), \
                mock.patch.object(cliinstall, 'npm', return_value='npm'):
            out = cliinstall.update('codex')
        self.assertEqual([c[0] for c in ran], ['/usr/local/bin/codex', 'npm'])
        self.assertIn('@openai/codex@latest', ran[1])
        self.assertEqual(out['phase'], 'done')

    def test_an_update_that_leaves_a_cli_that_does_not_start_is_not_done(self):
        """The npm road is the repair for a launcher missing its binary - "up to date" over one still broken is a lie."""
        with mock.patch.object(cliinstall, 'broken', return_value='Error: Missing optional dependency @openai/codex-win32-x64'):
            out, ran = self._update('codex')
        self.assertEqual(len(ran), 2)                         # its own updater, then npm
        self.assertIn('--include=optional', ran[1])
        self.assertEqual(out['phase'], 'failed'); self.assertIn('Missing optional dependency', out['detail'])

    def test_every_road_failing_says_what_the_updater_said(self):
        out, _ = self._update('codex', rc=1, out='could not reach the release server')
        self.assertEqual(out['phase'], 'failed')
        self.assertIn('could not reach the release server', out['detail'])

    def test_a_cli_that_is_not_here_is_an_install_not_an_update(self):
        out, ran = self._update('codex', found='')
        self.assertEqual(ran, [])
        self.assertEqual(out['phase'], 'failed'); self.assertIn('not on this machine', out['detail'])


class SurfaceTests(unittest.TestCase):
    def test_the_row_says_whether_there_is_an_updater_for_it(self):
        row = next(r for r in clis.detect() if r['name'] == 'codex')
        self.assertIn('updatable', row)
        self.assertEqual(row['updatable'], bool(row['installed'] and cliinstall.update_plan('codex')))
        # a CLI that is not here is offered an Install, never an Update
        gone = next((r for r in clis.detect() if not r['installed']), None)
        if gone: self.assertFalse(gone['updatable'])

    def test_running_an_updater_is_the_owner_s_button_and_never_an_agent_s(self):
        """Same reasoning as /api/cli/install: an agent reads untrusted mail, and one that can
        run a vendor updater can be talked into running one."""
        self.assertTrue(guard.denied('POST', '/api/cli/update'))
        self.assertTrue(guard.denied('POST', '/api/cli/install'))       # and the old door stays shut

    def test_the_endpoint_refuses_a_cli_it_has_no_updater_for(self):
        from fastapi.testclient import TestClient
        c = TestClient(server.app)
        r = c.post('/api/cli/update', json={'name': 'rm -rf /'})
        self.assertEqual(r.status_code, 422)


class ConnectTests(unittest.TestCase):
    """Connect on a tool that is behind updates it first, and never waits on it or is stopped by it."""
    def setUp(self):
        cliinstall.reset(); self.addCleanup(cliinstall.reset)
        for p in (mock.patch.object(cliinstall, 'broken', return_value=''), mock.patch.object(cliinstall, 'npm', return_value='npm'),
                  mock.patch.object(cliinstall, 'find', lambda n: f'/opt/{n}')): p.start(); self.addCleanup(p.stop)

    def _connect(self, name, have, out, update=lambda cmd, **kw: (0, 'ok'), after=None):
        """bring_current with `have` installed and `out` published; `after` what it says it is once an updater ran. -> (state, the updaters run)"""
        ran = []
        def run(cmd, **kw):
            if cmd[1:] == ['--version']: return 0, f'WARNING: no helper for 9.9.9\n{name}-cli {after if ran and after else have} (abc1234)'
            ran.append((cmd, kw['timeout'])); return update(cmd, **kw)
        with mock.patch.object(cliinstall, '_run', side_effect=run), mock.patch.object(cliinstall, 'newest', return_value=out):
            return cliinstall.bring_current(name), ran

    def test_one_that_is_behind_is_updated_by_its_own_updater(self):
        out, ran = self._connect('codex', '0.148.0', '0.180.0', after='0.180.0')
        self.assertEqual([c for c, _ in ran], [['/opt/codex', 'update']])
        self.assertEqual((out['phase'], out['step'], out['detail']), ('done', '', 'OpenAI Codex CLI was updated from 0.148.0 to 0.180.0.'))

    def test_the_newest_one_is_left_alone(self):
        out, ran = self._connect('codex', '0.180.0', '0.180.0')
        self.assertEqual((ran, out['phase'], out['step'], out['detail']), ([], 'done', '', 'OpenAI Codex CLI 0.180.0 is the newest version.'))

    def test_a_newest_that_cannot_be_learned_is_said_and_nothing_runs(self):
        out, ran = self._connect('muse', '1.5.5', '')
        self.assertEqual((ran, out['phase'], out['step']), ([], 'done', 'kept'))
        self.assertEqual(out['detail'], 'The newest version of Meta Muse Code could not be learned, so 1.5.5 is used.')

    def test_an_updater_that_hangs_is_ended_at_the_limit_and_said(self):
        import subprocess
        now = [0.0]
        def hangs(cmd, timeout, **kw): now[0] += timeout; raise subprocess.TimeoutExpired(cmd, timeout)
        with mock.patch.object(cliinstall, 'time', mock.Mock(monotonic=lambda: now[0], time=lambda: 0)):
            out, ran = self._connect('codex', '0.148.0', '0.180.0', update=hangs)
        self.assertEqual([t for _, t in ran], [cliinstall.CONNECT_LIMIT], 'the limit is for all its roads, not each')
        self.assertEqual((out['phase'], out['detail']), ('failed', 'OpenAI Codex CLI could not be updated (its updater did not finish in 5 min and was stopped), so 0.148.0 is used.'))

    def test_a_failed_update_is_one_plain_line(self):
        out, _ = self._connect('devin', '3000.1.1', '3000.18.13', update=lambda cmd, **kw: (1, 'Checking\nError: the release server did not answer.\n  at fetch (x.js:1)'))
        self.assertEqual((out['phase'], out['detail']), ('failed', 'Devin CLI could not be updated (Error: the release server did not answer), so 3000.1.1 is used.'))

    def test_an_updater_that_says_yes_and_leaves_it_behind_is_not_called_updated(self):
        out, _ = self._connect('claude', '2.1.300', '2.1.358', after='2.1.340')
        self.assertEqual((out['phase'], out['step']), ('done', 'kept')); self.assertIn('left it at 2.1.340', out['detail'])

    def test_a_failed_update_that_breaks_the_cli_does_not_claim_the_old_version_still_works(self):
        with mock.patch.object(cliinstall, 'version', side_effect=['0.148.0', '']), \
                mock.patch.object(cliinstall, 'newest', return_value='0.180.0'), \
                mock.patch.object(cliinstall, '_run_update', return_value=('', '', 'update failed')), \
                mock.patch.object(cliinstall, 'working', return_value=('', 'missing binary')):
            out = cliinstall.bring_current('codex')
        self.assertEqual(out['phase'], 'failed')
        self.assertIn('no working copy was found', out['detail'])
        self.assertNotIn('0.148.0 is used', out['detail'])

    def test_whatever_goes_wrong_it_ends(self):
        with mock.patch.object(cliinstall, 'version', side_effect=ValueError('x')): out = cliinstall.bring_current('codex')
        self.assertEqual(out['phase'], 'failed')

    def test_the_newest_is_read_where_its_maker_publishes_it(self):
        said = {'https://x.ai/cli/stable': '1.0.122\n', 'https://static.devin.ai/cli/current/manifest.json': '{"version":"3000.18.13"}',
                'https://cursor.com/install': 'mktemp -d "/.tmp-2026.12.29-c9d2c23-XXXXXX"', 'https://registry.npmjs.org/@openai/codex/latest': {'version': '0.180.0'}}
        get = lambda url, timeout: mock.Mock(text=said[url], json=lambda: said[url])
        with mock.patch('requests.get', side_effect=get):
            self.assertEqual([cliinstall.newest(n) for n in ('grok', 'devin', 'cursor', 'codex', 'muse')], ['1.0.122', '3000.18.13', '2026.12.29', '0.180.0', ''])
        with mock.patch('requests.get', side_effect=OSError('offline')): self.assertEqual(cliinstall.newest('codex'), '')

    def test_the_endpoint_takes_connects_step_for_every_cli_and_a_plain_update_for_its_own(self):
        from fastapi.testclient import TestClient
        c = TestClient(server.app)
        with mock.patch.object(cliinstall.threading, 'Thread') as t:
            self.assertEqual(c.post('/api/cli/update', json={'name': 'muse'}).status_code, 422)
            self.assertEqual(c.post('/api/cli/update', json={'name': 'muse', 'connecting': True}).status_code, 200)
        self.assertEqual(t.call_args.kwargs['target'], cliinstall.bring_current)


class NpmTail(unittest.TestCase):
    def test_an_npm_update_says_one_line_never_npms_warnings(self):
        "A client's live app: Update Codex showed npm's own EPERM cleanup warnings - a running agent held the old codex.exe."
        noise = "npm warn cleanup [ 'C:\\\\...\\\\codex.exe', [Error: EPERM: operation not permitted, unlink] ] npm warn cleanup ]"
        with mock.patch.object(cliinstall, 'update_plan', return_value=[{'how': 'npm', 'pkg': '@openai/codex'}]), \
                mock.patch.object(cliinstall, 'npm_install', return_value=['npm', 'i', '-g', '@openai/codex']), \
                mock.patch.object(cliinstall, '_run', return_value=(0, noise)), \
                mock.patch.object(cliinstall, 'find', return_value='/usr/local/bin/codex'), \
                mock.patch.object(cliinstall, 'broken', return_value=''), \
                mock.patch.object(cliinstall, '_connector', return_value=''):
            out = cliinstall.update('codex')
        self.assertEqual((out['phase'], out['detail']), ('done', 'codex is up to date'))
