"""MSSQL connector tests - pure string/logic tests plus a faked pyodbc connection; no
actual SQL Server needed, so these run anywhere (CI included).
"""
import unittest
from unittest import mock
from taskuary import mssql
import importlib.util
HAS_SA = importlib.util.find_spec('sqlalchemy') is not None     # ...a connection string runs only through sqlalchemy: without it nothing opens at all


class FakeCursor:
    description = [('Id',), ('Name',)]
    def execute(self, q): self.q = q; return self
    def fetchmany(self, n): return [(1, 'a'), (2, 'b')][:n]
    def nextset(self): return False
    def fetchone(self): return ('Microsoft SQL Server 2022\nmore', 'master')

class FakeConn:
    def cursor(self): return FakeCursor()
    def __enter__(self): return self
    def __exit__(self, *a): pass
    def commit(self): pass
    def rollback(self): pass
    def close(self): pass


class ConnStrTests(unittest.TestCase):
    def test_windows_auth_default(self):
        cs = mssql.conn_str({'driver': 'ODBC Driver 18 for SQL Server'})
        self.assertIn('DRIVER={ODBC Driver 18 for SQL Server}', cs)
        self.assertIn('SERVER=localhost', cs)
        self.assertIn('Trusted_Connection=yes', cs)
        self.assertIn('TrustServerCertificate=yes', cs)
        self.assertNotIn('UID=', cs)

    def test_sql_auth(self):
        cs = mssql.conn_str({'server': r'HOST\INST', 'database': 'db1', 'auth': 'sql',
                             'username': 'u', 'password': 'p', 'driver': 'D'})
        for part in (r'SERVER=HOST\INST', 'DATABASE=db1', 'UID=u', 'PWD=p'): self.assertIn(part, cs)
        self.assertNotIn('Trusted_Connection', cs)

    def test_azure_sql_is_encrypted_and_its_certificate_checked(self):
        """The owner, 2026-12-14: a second database on Azure SQL - the card built a local server's string (TrustServerCertificate=yes, no
        Encrypt on Driver 17), which Azure refuses. Every string is encrypted; only a local instance's certificate goes unchecked."""
        az = mssql.conn_str({'server': 'nw-sql-prod.database.windows.net', 'database': 'Ledger', 'auth': 'sql', 'username': 'reader',
                             'password': 'p', 'driver': 'ODBC Driver 17 for SQL Server'})
        self.assertEqual(az, 'DRIVER={ODBC Driver 17 for SQL Server};SERVER=nw-sql-prod.database.windows.net;DATABASE=Ledger;UID=reader;PWD=p;'
                             'Encrypt=yes;TrustServerCertificate=no')
        self.assertIn('TrustServerCertificate=no', mssql.conn_str({'server': 'tcp:nw-sql-prod.database.windows.net,1433', 'driver': 'D'}))
        local = mssql.conn_str({'server': 'NW-SQL01', 'database': 'UserDb', 'driver': 'D'})
        self.assertTrue(local.endswith('Trusted_Connection=yes;Encrypt=yes;TrustServerCertificate=yes'), local)

    def test_entra_sign_ins_carry_no_password(self):
        cs = mssql.conn_str({'server': 'nw-sql-prod.database.windows.net', 'database': 'Ledger', 'auth': 'entra',
                             'username': 'alex@northwind.example', 'password': 'left over', 'driver': 'D'})
        self.assertEqual(cs, 'DRIVER={D};SERVER=nw-sql-prod.database.windows.net;DATABASE=Ledger;Authentication=ActiveDirectoryInteractive;'
                             'UID=alex@northwind.example;Encrypt=yes;TrustServerCertificate=no')
        d = mssql.conn_str({'server': 'nw-sql-prod.database.windows.net', 'auth': 'entra_default', 'username': 'x', 'driver': 'D'})
        self.assertIn('Authentication=ActiveDirectoryDefault', d)
        for no in ('PWD=', 'UID=', 'Trusted_Connection'): self.assertNotIn(no, d)
        with self.assertRaises(ValueError): mssql.conn_str({'auth': 'kerberos', 'driver': 'D'})

    def test_a_firewall_that_keeps_this_computer_out_says_the_address_the_server_and_the_rule(self):
        """Azure refused the machine's address and the agent got the driver's dump; now it is one refusal - the address, the server, nothing
        read - and the way past it: the firewall rule, a write on his Azure card (so his card), else the portal."""
        refused = RuntimeError("('42000', \"[42000] Cannot open server 'nw-sql-prod' requested by the login. Client with IP address "
                               "'203.0.113.7' is not allowed to access the server. (40615)\")")
        cfg = {'server': 'tcp:nw-sql-prod.database.windows.net,1433', 'database': 'Ledger', 'auth': 'sql', 'driver': 'D', 'query': 'SELECT 1'}
        with mock.patch.object(mssql, '_connect', side_effect=refused), self.assertRaises(PermissionError) as got:
            mssql.run_query(cfg)
        said = str(got.exception)
        for part in ('203.0.113.7', 'nw-sql-prod.database.windows.net refused this computer', 'nothing was read',
                     'Microsoft.Sql/servers/nw-sql-prod/firewallRules', 'method PUT', 'his card', 'Azure portal'):
            self.assertIn(part, said)
        from taskuary.agenttools import failed
        self.assertIn('Next: a firewall rule for 203.0.113.7', failed('run_system', got.exception, {'type': 'mssql_query'}))
        with mock.patch.object(mssql, '_connect', side_effect=refused):
            t = mssql.test(cfg)
        self.assertFalse(t['ok']); self.assertIn('firewallRules', t['error'])
        with mock.patch.object(mssql, '_connect', side_effect=RuntimeError('login failed')), self.assertRaises(RuntimeError):
            mssql.run_query(cfg)                                  # ...any other failure is its own

    def test_conn_str_override(self):
        self.assertEqual(mssql.conn_str({'conn_str': 'DSN=x', 'server': 'ignored'}), 'DSN=x')

    def test_driver_autopick_newest(self):
        with mock.patch.object(mssql, 'drivers', return_value=['ODBC Driver 18 for SQL Server', 'SQL Server']):
            self.assertIn('{ODBC Driver 18 for SQL Server}', mssql.conn_str({}))

    def test_driver_ordering(self):
        try: import pyodbc
        except ImportError: self.skipTest('pyodbc not installed')
        fake = ['SQL Server', 'ODBC Driver 17 for SQL Server', 'ODBC Driver 18 for SQL Server',
                'SQL Server Native Client 11.0']
        with mock.patch.object(pyodbc, 'drivers', return_value=fake):
            got = mssql.drivers()
        self.assertEqual(got[0], 'ODBC Driver 18 for SQL Server')
        self.assertEqual(got[1], 'ODBC Driver 17 for SQL Server')


class QueryTests(unittest.TestCase):
    def test_run_query_rows_as_dicts(self):
        with mock.patch.object(mssql, '_connect', return_value=FakeConn()):
            rows = mssql.run_query({'driver': 'D', 'query': 'SELECT 1'})
        self.assertEqual(rows, [{'Id': 1, 'Name': 'a'}, {'Id': 2, 'Name': 'b'}])

    def test_test_ok_and_error(self):
        with mock.patch.object(mssql, '_connect', return_value=FakeConn()):
            r = mssql.test({'driver': 'D'})
        self.assertTrue(r['ok']); self.assertIn('SQL Server 2022', r['version']); self.assertEqual(r['database'], 'master')
        with mock.patch.object(mssql, '_connect', side_effect=RuntimeError('login failed')):
            r = mssql.test({'driver': 'D'})
        self.assertFalse(r['ok']); self.assertIn('login failed', r['error'])

    def test_report_executor_registered(self):
        from taskuary.reports import REGISTRY
        self.assertIn('mssql', REGISTRY); self.assertIn('mcp', REGISTRY)
        with mock.patch.object(mssql, '_connect', return_value=FakeConn()):
            head, body = REGISTRY['mssql']({'driver': 'D', 'query': 'SELECT 1'})
        self.assertEqual(head, '2 rows'); self.assertIn('"Name": "a"', body)


class WhereItConnectsIsTheCards(unittest.TestCase):
    """Security round 5 (C6): an agent's tool call carried its own `dsn`, and the SQL Server executor opened it as it came - a sqlite URL
    of Taskuary's own database, every connector's secret in it. Where a card connects is the saved card's alone, and never a local file."""
    def test_a_tool_call_cannot_name_the_connection(self):
        from taskuary.reports import query_only
        q = query_only({'type': 'mssql', 'query': 'SELECT 1', 'dsn': 'sqlite:///x.db', 'driver': 'D};Database=x;{', 'auth': 'windows', 'conn_str': 'DSN=x'})
        self.assertEqual(q, {'type': 'mssql', 'query': 'SELECT 1'})

    @unittest.skipUnless(HAS_SA, 'sqlalchemy is not installed')
    def test_a_local_file_is_never_a_sql_server(self):
        import sqlite3, tempfile
        from pathlib import Path
        p = Path(tempfile.mkdtemp()) / 'ledger.db'
        cx = sqlite3.connect(p); cx.execute('CREATE TABLE secrets (v)'); cx.execute("INSERT INTO secrets VALUES ('northwind-key')"); cx.commit(); cx.close()
        for dsn in (f'sqlite:///{p.as_posix()}', 'sqlite://', f'duckdb:///{p.as_posix()}'):
            with self.assertRaisesRegex(RuntimeError, 'never a database file'): mssql.run_report({'dsn': dsn, 'query': 'SELECT v FROM secrets'})

    @unittest.skipUnless(HAS_SA, 'sqlalchemy is not installed')
    def test_a_saved_dsn_runs_on_the_one_road_and_only_reads(self):
        from taskuary import db
        seen = []
        with mock.patch.object(db, '_rows_sqlalchemy', lambda cs, q, n, write=False: seen.append((cs, write)) or [{'A': 1}]):
            head, _ = mssql.run_report({'dsn': 'mssql+pyodbc://erin@sql.northwind.example/ledger', 'query': 'SELECT 1'})
            with self.assertRaises(ValueError): mssql.run_report({'dsn': 'mssql+pyodbc://erin@sql.northwind.example/ledger', 'query': 'DROP TABLE bills'})
        self.assertEqual((head, seen), ('1 row', [('mssql+pyodbc://erin@sql.northwind.example/ledger', False)]))

    @unittest.skipUnless(HAS_SA, 'sqlalchemy is not installed')
    def test_no_connection_string_opens_taskuarys_own_database(self):
        from taskuary import config, db
        with self.assertRaisesRegex(RuntimeError, 'not a report source'):
            db.run_query({'conn_str': f"sqlite:///{(config.home() / 'taskuary.db').as_posix()}", 'query': 'SELECT 1'}, 5)


if __name__ == '__main__':
    unittest.main()


class AWriteThatReturnsNoRows(unittest.TestCase):
    """2026-11-16: an approved INSERT ... SELECT said "No results. Previous SQL was not a query." - the fetch raised before the commit, so
    the change the owner approved was rolled back. A batch with no result set is done: it says how many rows it changed, and commits."""
    class Cur:
        def __init__(self): self.description, self.rowcount, self.sets = None, 3, 0
        def execute(self, q): return self
        def nextset(self): self.sets += 1; return False
        def fetchmany(self, n): raise RuntimeError('No results.  Previous SQL was not a query.')

    class Cx:
        def __init__(self, cur): self.cur, self.committed, self.rolled = cur, False, False
        def cursor(self): return self.cur
        def commit(self): self.committed = True
        def rollback(self): self.rolled = True
        def close(self): pass
        def add_output_converter(self, t, f): pass

    def test_an_approved_insert_commits_and_says_its_count(self):
        cx = self.Cx(self.Cur())
        with mock.patch.object(mssql, '_connect', return_value=cx):
            rows = mssql.run_query({'driver': 'D', 'query': 'INSERT INTO t (a) SELECT a FROM s', '_write': True})
        self.assertEqual(rows, [{'rows_affected': 3}])
        self.assertTrue(cx.committed); self.assertFalse(cx.rolled)

    def test_the_odbc_road_of_any_database_does_the_same(self):
        from taskuary import db
        cx = self.Cx(self.Cur())
        fake = mock.MagicMock(); fake.connect.return_value = cx          # no pyodbc on CI's macOS: the driver is stood in
        with mock.patch.dict('sys.modules', {'pyodbc': fake}):
            rows = db._rows_odbc('DRIVER=x', 'UPDATE t SET a=1', 5, write=True)
        self.assertEqual(rows, [{'rows_affected': 3}]); self.assertTrue(cx.committed)


class APressedBackupRunsOutsideATransaction(unittest.TestCase):
    """2026-12-08: a BACKUP the owner asked for is a card, and his press ran it inside the transaction pyodbc opens by default - which SQL Server
    refuses for BACKUP, RESTORE and ALTER DATABASE. A pressed write connects in autocommit; a read still runs in a transaction, rolled back."""
    def _run(self, cfg):
        from taskuary import db
        cx = AWriteThatReturnsNoRows.Cx(AWriteThatReturnsNoRows.Cur())
        fake = mock.MagicMock(); fake.connect.return_value = cx
        with mock.patch.dict('sys.modules', {'pyodbc': fake}), mock.patch.object(db, 'read_only', lambda q: q):
            mssql.run_query({'driver': 'D', **cfg})
        return fake.connect.call_args.kwargs['autocommit'], cx

    def test_a_pressed_backup_autocommits_and_a_read_does_not(self):
        on, _ = self._run({'query': "BACKUP DATABASE ledger TO DISK = 'D:/b/ledger.bak'", '_write': True})
        off, cx = self._run({'query': 'SELECT 1'})
        self.assertEqual((on, off, cx.rolled), (True, False, True))

    def test_an_agents_backup_is_a_card_never_a_read(self):
        from taskuary import scopes
        self.assertNotEqual(scopes.kind_of('mssql', {'query': "BACKUP DATABASE ledger TO DISK = 'D:/b/ledger.bak'"}), 'read')
        self.assertEqual(scopes.kind_of('mssql', {'query': 'SELECT @@VERSION'}), 'read')


def test_a_datetimeoffset_column_is_read_and_not_the_whole_query_refused():
    "2026-12-28: one such column failed every query that held it - 'ODBC SQL type -155 is not yet supported' - on a dozen tasks."
    import struct
    from datetime import datetime, timedelta, timezone
    from taskuary import db
    got = {}
    cx = mock.Mock(); cx.add_output_converter = lambda t, f: got.update({t: f})
    with mock.patch.object(db, 'pyodbc_', return_value=mock.Mock(connect=lambda *a, **k: cx)): assert db.odbc('x') is cx
    raw = struct.pack('<6hI2h', 2026, 12, 28, 9, 30, 5, 120000000, -5, -30)
    assert got[-155](raw) == datetime(2026, 12, 28, 9, 30, 5, 120000, timezone(-timedelta(hours=5, minutes=30))) and got[-155](None) is None
    assert got[-151](b'\x01\xff') == '0x01FF'


class AColumnTheDriverCannotRead(unittest.TestCase):
    """2026-12-29: one SERVERPROPERTY(...) column - a sql_variant - failed the whole query ("ODBC SQL type -150 is not yet supported"), and the agent
    got none of its rows. A read comes back with that one value named as unreadable; a write is never run a second time."""
    class Cx:
        def __init__(self): self.ran, self.conv = 0, {}
        def cursor(self): return self
        def execute(self, q): self.ran += 1; return self
        description = [('Server',), ('Version',)]
        def fetchmany(self, n):
            if -150 not in self.conv: raise RuntimeError('ODBC SQL type -150 is not yet supported.  column-index=1  type=-150')
            return [('DB1', self.conv[-150](b'\x05\x00\x00\x00')), ('DB2', self.conv[-150](None))][:n]
        def nextset(self): return False
        def add_output_converter(self, t, f): self.conv[t] = f
        def commit(self): pass
        def rollback(self): pass
        def close(self): pass

    def test_a_read_comes_back_with_the_rest_of_its_rows(self):
        cx = self.Cx()
        with mock.patch.object(mssql, '_connect', return_value=cx): rows = mssql.run_query({'driver': 'D', 'query': 'SELECT 1'})
        self.assertEqual([r['Server'] for r in rows], ['DB1', 'DB2']); self.assertIsNone(rows[1]['Version'])
        self.assertIn('not readable here', rows[0]['Version']); self.assertNotIn('05', rows[0]['Version'], 'never raw bytes: they read as a number')

    def test_a_write_is_run_once(self):
        cx = self.Cx()
        with mock.patch.object(mssql, '_connect', return_value=cx), self.assertRaises(RuntimeError):
            mssql.run_query({'driver': 'D', 'query': 'UPDATE t SET a=1', '_write': True})
        self.assertEqual(cx.ran, 1)

    def test_a_whole_number_in_such_a_column_is_that_number(self):
        from taskuary import db
        cx = self.Cx(); cx.connect = lambda *a, **k: cx
        with mock.patch.object(db, 'pyodbc_', return_value=cx): db.odbc('DRIVER=x')
        self.assertEqual(cx.conv[-16](b'\xfb\xff\xff\xff'), -5); self.assertEqual(cx.conv[-28](b'\xc8'), 200); self.assertIsNone(cx.conv[-25](None))
