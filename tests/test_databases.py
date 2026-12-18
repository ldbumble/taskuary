"""Five named database cards over one executor.

What can actually go wrong here is the URL: a password with an @ in it, a Snowflake account that
is not a host, a BigQuery project that has no password at all. So that is what this pins - plus
the one property that matters more than any of it, which is that none of these cards can be
talked into a write.
"""
import unittest
from unittest import mock

from taskuary import databases, scopes
from taskuary.reports import REGISTRY, card_of


class EveryOneIsARead(unittest.TestCase):
    def test_all_five_are_reads_on_cards_that_ship_at_read(self):
        for e in databases.ENGINES:
            self.assertEqual(scopes.ACTIONS[e], 'read', e)
            self.assertEqual(scopes.default_scope(e), scopes.FULL, e)  # every connection starts at full; read is the owner's narrowing (2026-10-05)

    def test_all_five_are_registered_and_map_to_their_own_card(self):
        for e in databases.ENGINES:
            self.assertIn(e, REGISTRY)
            self.assertEqual(card_of(e), e)


class TheUrl(unittest.TestCase):
    def test_a_password_with_punctuation_survives(self):
        """An @ or a / in a password silently breaks a hand-built URL - quote it or lose the host."""
        url = databases.url_for('postgresql', {'host': 'db.internal', 'database': 'app',
                                               'user': 'ro', 'password': 'p@ss/w:rd'})
        self.assertIn('p%40ss%2Fw%3Ard', url)
        self.assertTrue(url.startswith('postgresql+psycopg2://ro:'))
        self.assertIn('@db.internal:5432/app', url)

    def test_the_default_port_is_the_engine_s_own(self):
        self.assertIn(':5432/', databases.url_for('postgresql', {'host': 'h', 'database': 'd'}))
        self.assertIn(':3306/', databases.url_for('mysql', {'host': 'h', 'database': 'd'}))
        self.assertIn(':8123/', databases.url_for('clickhouse', {'host': 'h', 'database': 'd'}))
        self.assertIn(':15432/', databases.url_for('postgresql', {'host': 'h', 'database': 'd', 'port': 15432}))
        self.assertIn(':15432/', databases.url_for('postgresql', {'host': 'h', 'database': 'd', 'port': '15432'}))

    def test_a_bad_port_says_which_engine_and_which_port(self):
        for bad in ('abc', '99999', -1, '0', '65536'):
            with self.subTest(port=bad), self.assertRaisesRegex(RuntimeError, rf"postgresql port {bad!r}"):
                databases.url_for('postgresql', {'host': 'h', 'database': 'd', 'port': bad})
        self.assertIn(':65535/', databases.url_for('mysql', {'host': 'h', 'database': 'd', 'port': 65535}))

    def test_snowflake_puts_the_account_where_a_host_would_go(self):
        url = databases.url_for('snowflake', {'account': 'xy12345.eu-west-1', 'user': 'u',
                                              'password': 'p', 'database': 'DB', 'schema': 'PUBLIC',
                                              'warehouse': 'WH', 'role': 'ANALYST'})
        self.assertTrue(url.startswith('snowflake://u:p@xy12345.eu-west-1/DB/PUBLIC?'))
        self.assertIn('warehouse=WH', url)
        self.assertIn('role=ANALYST', url)

    def test_bigquery_has_no_host_and_no_password(self):
        self.assertEqual(databases.url_for('bigquery', {'project': 'p', 'dataset': 'd'}), 'bigquery://p/d')
        self.assertEqual(databases.url_for('bigquery', {'project': 'p'}), 'bigquery://p')

    def test_a_full_connection_string_always_wins(self):
        """Somebody who already has one should not have to take it apart into fields."""
        for e in databases.ENGINES:
            self.assertEqual(databases.url_for(e, {'conn_str': 'postgresql://a:b@c/d', 'host': 'ignored'}),
                             'postgresql://a:b@c/d')

    def test_a_missing_piece_says_which_one(self):
        with self.assertRaises(RuntimeError) as e:
            databases.url_for('postgresql', {'database': 'app'})
        self.assertIn('host', str(e.exception))
        with self.assertRaises(RuntimeError) as e:
            databases.url_for('mysql', {'host': 'h'})
        self.assertIn('database', str(e.exception))
        with self.assertRaises(RuntimeError) as e:
            databases.url_for('snowflake', {'user': 'u'})
        self.assertIn('account', str(e.exception))


class TheDriver(unittest.TestCase):
    def test_a_missing_driver_names_the_package_to_install(self):
        run = databases.runner('postgresql')
        with mock.patch('taskuary.db.run_report', side_effect=ImportError('no module named psycopg2')):
            with self.assertRaises(RuntimeError) as e:
                run({'host': 'h', 'database': 'd', 'query': 'select 1'})
        self.assertIn('psycopg2-binary', str(e.exception))

    def test_a_driver_the_button_installs_is_the_cards_install_never_a_pip_command(self):
        # round 3, 2026-11-22: "run: pip install sqlalchemy psycopg2-binary" with no button, where every other card offers its install
        from taskuary import deps
        run = databases.runner('postgresql')
        with mock.patch('taskuary.db.run_report', side_effect=ModuleNotFoundError("No module named 'psycopg2'", name='psycopg2')):
            with self.assertRaises(deps.Missing) as e:
                run({'host': 'h', 'database': 'd', 'query': 'select 1'})
        self.assertEqual(e.exception.package, 'psycopg2'); self.assertNotIn('pip install', str(e.exception))

    def test_the_query_reaches_the_reader_with_the_built_url(self):
        run = databases.runner('mysql')
        with mock.patch('taskuary.db.run_report', return_value={'rows': []}) as rr:
            run({'host': 'h', 'database': 'd', 'user': 'u', 'password': 'p', 'query': 'select 1'})
        self.assertEqual(rr.call_args[0][0]['conn_str'], 'mysql+pymysql://u:p@h:3306/d')
        self.assertEqual(rr.call_args[0][0]['query'], 'select 1')



class TheThreeAddedOn2026_11_08(unittest.TestCase):
    "CockroachDB on the Postgres driver, Oracle by service name, DuckDB a file opened read-only - and each card's Test asks its own probe."
    def test_their_urls(self):
        self.assertEqual(databases.url_for('cockroachdb', {'host': 'h', 'database': 'app', 'user': 'ro', 'password': 'p'}),
                         'postgresql+psycopg2://ro:p@h:26257/app')
        self.assertEqual(databases.url_for('oracle', {'host': 'h', 'database': 'ORCLPDB1', 'user': 'ro', 'password': 'p'}),
                         'oracle+oracledb://ro:p@h:1521/?service_name=ORCLPDB1')
        self.assertEqual(databases.url_for('duckdb', {'path': 'C:/data/sales.duckdb'}), 'duckdb:///C:/data/sales.duckdb?access_mode=read_only')
        with self.assertRaisesRegex(RuntimeError, 'path'): databases.url_for('duckdb', {})

    def test_the_cards_test_runs_the_engines_probe(self):
        from taskuary import channels
        from taskuary.store import MemoryStore
        s = MemoryStore()
        for e, probe in (('oracle', 'SELECT 1 FROM DUAL'), ('cockroachdb', 'SELECT 1'), ('duckdb', 'SELECT 1')):
            c = s.get_connector_by_type(e)
            s.save_connector({'ConnectorId': c['ConnectorId'], 'ConfigJson': '{"host": "h", "database": "d", "path": "x.duckdb"}', 'Secret': 'pw'}, 't')
            with mock.patch('taskuary.db.run_report', return_value=('1 row', '[{"1": 1}]')) as rr:
                out = channels.test_connector(s, c['ConnectorId'])
            self.assertTrue(out['ok'], out); self.assertEqual(rr.call_args[0][0]['query'], probe, e)


if __name__ == '__main__':
    unittest.main()

def test_probe_and_duplicate_column_evidence():
    from taskuary import db
    assert db.column_names(['a', 'a', 'a_2']) == ['a', 'a_3', 'a_2']
    class Cursor:
        description = [('a',), ('a',), ('a_2',)]
        def fetchmany(self, n):
            return [(1, 2, 3)] if len(self.description) == 3 else [('original',)]
        def nextset(self):
            if len(self.description) == 1: return False
            self.description = [('result',)]
            return True
    rows = db.odbc_rows(Cursor(), 3)
    assert rows == [{'result_2': 1, 'a': 1, 'a_3': 2, 'a_2': 3}, {'result_2': 2, 'result': 'original'}]
    assert db.read_report(rows, 2, True).metadata == {'result_index': 'result_2', 'delivered': 2, 'completeness': 'complete'}
    assert db.read_report(rows, 1, True).metadata['completeness'] == 'truncated'
    assert db.read_report([], 2, True).metadata['delivered'] == 0


def test_final_answer_cuts_whole_rows(monkeypatch):
    from taskuary import agenttools
    monkeypatch.setattr(agenttools, 'CAP', 380)
    out = agenttools._database_answer({'query_result': {'elapsed_ms': 1, 'completeness': 'complete'},
        'rows': [{'a': 'x' * 100}, {'a': 'y' * 1000}]}, True)
    assert '"delivered": 1' in out and 'truncated' in out and 'yyyy' not in out

def test_connected_read_receipts_without_a_press():
    import json
    from unittest.mock import patch
    from taskuary import db, reports, server
    from test_systemtools import _connected, _mcp
    from test_bulk_card import world
    s, tid = world()
    with patch.object(server, 'store', s), patch.object(reports, 'resolve_cfg', side_effect=lambda st, cfg: dict(cfg)):
        for name in ['mssql', 'database']:
            cid = _connected(s, name)
            for records, completeness in [([], 'complete'), ([{'v': 1}], 'complete'), ([{'v': 1}, {'v': 2}], 'truncated'),
                                          ([{'v': 'x' * 30000}], 'truncated'), (None, 'unknown')]:
                result = db.read_report(records, 1, True) if records is not None else ('No proof', '')
                with patch.dict(reports.REGISTRY, {name: lambda _: result}):
                    said, err = _mcp(tid, name, {'connector_id': cid, 'query': 'SELECT 1'})
                assert not err, said
                body = json.loads(said[said.index('{'):said.rindex('}')+1])
                meta = body['query_result']
                assert meta['elapsed_ms'] >= 0 and meta['completeness'] == completeness
                assert meta['delivered'] == len(body['rows'])
                assert not s._one("SELECT 1 FROM review WHERE TaskId=?", (tid,))

def test_sqlalchemy_duplicate_columns_by_ordinal():
    import pytest
    pytest.importorskip('sqlalchemy')
    from taskuary import db
    rows = db._rows_sqlalchemy('sqlite:///:memory:', 'SELECT 1 AS a, 2 AS a, 3 AS a_2', 3)
    assert rows == [{'a': 1, 'a_3': 2, 'a_2': 3}]
