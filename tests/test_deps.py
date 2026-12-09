"""The Install button's half: what may be installed, into which Python, and who may ask."""
import sys, unittest
from unittest import mock

from fastapi.testclient import TestClient

from taskuary import deps, guard, server
from taskuary.store import MemoryStore

c = TestClient(server.app)


class DepsTests(unittest.TestCase):
    def test_the_list_is_closed(self):
        """pip runs arbitrary setup code, so the field is not a field - it is a menu."""
        with self.assertRaisesRegex(ValueError, 'not one of the packages'):
            deps.install('requests; rm -rf /')
        with self.assertRaisesRegex(ValueError, 'not one of the packages'):
            deps.install('some-package-nobody-vetted')
        self.assertEqual(c.post('/api/deps/install', json={'package': 'evil'}).status_code, 422)

    def test_it_installs_into_the_python_that_is_running(self):
        """The whole point: not 'a' Python, THE one whose site-packages this process imports from."""
        seen = {}
        ok = mock.Mock(returncode=0, stdout='Successfully installed boto3', stderr='')
        with mock.patch.object(deps.spawn, 'run', side_effect=lambda cmd, **kw: (seen.update(cmd=cmd), ok)[1]):
            out = deps.install('boto3')
        self.assertEqual(seen['cmd'][:4], [sys.executable, '-m', 'pip', 'install'])
        self.assertIn('boto3>=1.28', seen['cmd'])
        self.assertEqual((out['ok'], out['name'], out['python']), (True, 'boto3', sys.executable))

    def test_a_pip_failure_is_reported_not_swallowed(self):
        bad = mock.Mock(returncode=1, stdout='', stderr='ERROR: no matching distribution')
        with mock.patch.object(deps.spawn, 'run', return_value=bad):
            with self.assertRaisesRegex(RuntimeError, 'no matching distribution'):
                deps.install('boto3')

    def test_the_packaged_exe_installs_beside_the_owners_data(self):
        """It used to answer "this is the packaged Taskuary.exe" and stop, which left the AWS card
        permanently dead on the one install most people download (owner, 2026-09-02). sys.executable
        IS Taskuary.exe there, so `-m pip` would start a second copy of the app: pip runs in this
        process instead, into ~/.taskuary/packages, which is on sys.path from startup."""
        seen, real = {}, deps.installed
        # ...the exe carries its pip; the interpreter running the suite may not (a uv venv has none), and this test is of the exe
        with mock.patch.object(deps.sys, 'frozen', True, create=True), mock.patch.object(deps, 'installed', lambda p: p == 'pip' or real(p)):
            self.assertEqual(deps.can_install(), (True, ''))
            with mock.patch.object(deps, '_pip_here',
                                   side_effect=lambda req: (seen.update(req=req), (0, 'Successfully installed boto3'))[1]):
                out = deps.install('boto3')
        self.assertEqual(seen['req'], 'boto3>=1.28')
        self.assertEqual(out['where'], str(deps.packages_dir()))
        self.assertIn(str(deps.packages_dir()), sys.path)

    def test_a_build_with_no_pip_inside_says_which_install_can(self):
        no_pip = mock.patch.object(deps, 'installed', lambda pkg: False)
        with mock.patch.object(deps.sys, 'frozen', True, create=True), no_pip:
            can, why = deps.can_install()
            self.assertFalse(can); self.assertIn('Taskuary.exe', why)
            with self.assertRaisesRegex(RuntimeError, 'Taskuary.exe'): deps.install('boto3')

    def test_what_the_exe_ships_is_one_list_the_build_reads(self):
        """deps.BUNDLE (the one list taskuary.spec reads) naming a package the app does not know is a build that ships dead cards."""
        self.assertTrue(set(deps.BUNDLE) <= set(deps.OPTIONAL))

    def test_the_owner_may_install_and_an_agent_may_not(self):
        self.assertTrue(guard.denied('POST', '/api/deps/install'))
        self.assertFalse(guard.denied('GET', '/api/deps'))       # reading the list is harmless

    def test_the_name_the_owner_sees_is_the_pip_name(self):
        self.assertEqual(deps.pip_name('winpty'), 'pywinpty')
        self.assertEqual(deps.pip_name('faster_whisper'), 'faster-whisper')
        self.assertEqual(deps.pip_name('boto3'), 'boto3')

    def test_a_missing_package_reaches_the_card_as_a_button_not_a_command(self):
        """channels.test_connector turns deps.Missing into the structured half the card renders."""
        from taskuary import aws, channels
        cid = server.store.get_connector_by_type('aws')['ConnectorId']
        # aws.test used to flatten every exception to a string, which is what lost the package
        with mock.patch.object(aws, 'client', side_effect=deps.Missing('boto3', 'boto3 is not installed')):
            out = channels.test_connector(server.store, cid)
        self.assertFalse(out['ok'])
        self.assertEqual(out['install']['package'], 'boto3')
        self.assertEqual(out['install']['name'], 'boto3')
        self.assertTrue(out['install']['can'])

    def test_sql_servers_test_without_pyodbc_offers_the_button_too(self):
        """The same hole by another card: mssql.test flattened the ImportError to "No module named 'pyodbc'", a line with no button,
        while pyodbc is on the closed list the button installs. A missing optional package is said as one, whichever card hit it."""
        from taskuary import channels, mssql
        cid = server.store.get_connector_by_type('mssql')['ConnectorId']
        with mock.patch.object(mssql, 'conn_str', lambda cfg: 'DRIVER={x}'), mock.patch.object(mssql, '_connect', side_effect=ModuleNotFoundError("No module named 'pyodbc'", name='pyodbc')):
            out = channels.test_connector(server.store, cid)
        self.assertFalse(out['ok'])
        self.assertEqual(out['install']['package'], 'pyodbc')
        self.assertNotIn('No module named', out['detail'])

    def test_aws_raises_the_kind_the_card_can_act_on(self):
        from taskuary import aws
        with mock.patch.dict(sys.modules, {'boto3': None}), mock.patch.object(deps, 'can_install', lambda: (False, 'no pip here')):
            with self.assertRaises(deps.Missing) as cm: aws._boto3()
        self.assertEqual(cm.exception.package, 'boto3')
        self.assertIn('AWS card', str(cm.exception))

    def test_a_card_used_while_its_package_installs_waits_for_it_and_works(self):
        """His live app, 2026-12-08: pyodbc was missing, the press installed it in the background and said "the next run has it" - and his
        SQL check failed meanwhile. A use waits for the install under way (one, however many wait) and goes on with the package; a read
        meanwhile says it is installing, and never installs."""
        import threading, time, types
        from taskuary import db, mssql
        here, fake, gate = [], types.ModuleType('pyodbc'), threading.Event()
        fake.drivers = lambda: ['ODBC Driver 18 for SQL Server']
        def pip(cmd, **kw):
            gate.wait(5); time.sleep(0.2); sys.modules['pyodbc'] = fake; here.append(cmd)
            return mock.Mock(returncode=0, stdout='Successfully installed pyodbc', stderr='')
        with mock.patch.dict(sys.modules, {'pyodbc': None}), mock.patch.dict(deps._FETCHING, clear=True), mock.patch.dict(deps.FAILED, clear=True),              mock.patch.object(deps, 'installed', lambda p: sys.modules.get(p) is not None), mock.patch.object(deps.spawn, 'run', side_effect=pip), mock.patch.object(deps, '_pip', lambda req: ['pip', 'install', req]):
            s = MemoryStore(); s.save_connector({'Type': 'mssql', 'Name': 'Ledger DB', 'Active': 1, 'ConfigJson': '{}'}, 'owner')
            deps.ensure(s)                                              # ...the clock, at start or his Connect
            self.assertEqual((mssql.drivers(), deps.state('pyodbc')['state']), ([], 'installing'))      # ...a read: what is so, nothing started
            got = []
            uses = [threading.Thread(target=lambda: got.append(db.pyodbc_())) for _ in range(2)]
            for t in uses: t.start()
            gate.set()
            for t in uses: t.join(10)
            self.assertEqual(got, [fake, fake]); self.assertEqual(len(here), 1)
            self.assertEqual((mssql.drivers(), deps.state('pyodbc')['state']), (['ODBC Driver 18 for SQL Server'], 'ready'))

    def test_a_package_that_could_not_be_installed_says_why_and_the_way_on(self):
        from taskuary import db
        bad = mock.Mock(returncode=1, stdout='', stderr='No matching distribution found for pyodbc>=4')
        with mock.patch.dict(sys.modules, {'pyodbc': None}), mock.patch.dict(deps._FETCHING, clear=True), mock.patch.dict(deps.FAILED, clear=True),              mock.patch.object(deps, 'installed', lambda p: False), mock.patch.object(deps.spawn, 'run', return_value=bad):
            with self.assertRaises(deps.Missing) as cm: db.pyodbc_()
            self.assertIn('No matching distribution', str(cm.exception)); self.assertIn('install it from the SQL Server card', str(cm.exception))
            self.assertEqual((deps.missing(cm.exception).package, deps.state('pyodbc')['state']), ('pyodbc', 'failed'))

if __name__ == '__main__':
    unittest.main()
