"""A read-level database card runs SELECTs: rollback cannot take back a sent mail, a shell, MySQL DDL or anything on ClickHouse (M3)."""
import pytest
from unittest import mock
from taskuary import db, mssql

@pytest.mark.parametrize('q', ["SELECT name, url, file FROM pages WHERE note = 'drop table; exec x'", 'with t as (select 1 a) select * from t',
                               'select replace(title, \'a\', \'b\') from t -- update later', 'SELECT last_update FROM t;'])
def test_a_plain_select_reads(q): assert db.read_only(q) == q

@pytest.mark.parametrize('q', ['DROP TABLE t', 'select 1; delete from t', "EXEC msdb..sp_send_dbmail @recipients='x@vendor.example'",
                               'with x as (select 1) delete from t', 'select * into t2 from t', "select * from openrowset('SQLNCLI', 'x', 'y')",
                               "SELECT * FROM url('https://x.example/?d=1', CSV)", "select pg_read_file('/etc/passwd')", 'select 1 into outfile "/tmp/x"',
                               'update t set a=1', '', 'select 1 /* ; */ ; delete from t', 'use ledger; select 1; drop table t',
                               'use ledger', 'set identity_insert t on; select 1', 'declare @t table (a int); insert @t values (1); select * from @t',
                               "select 1\ngo\nexec xp_cmdshell 'dir'", 'set @x = 1; exec sp_configure'])
def test_anything_that_acts_is_refused(q):
    with pytest.raises(ValueError): db.read_only(q)

@pytest.mark.parametrize('q', ['select 1 /* ; */ ; select 2',
                               "USE [Ledger];\nWITH v AS (SELECT * FROM (VALUES (35, CAST('2025-12-03' AS date))) x(site, d)) SELECT site FROM v",
                               'USE Ledger\nSELECT TOP 5 * FROM dbo.Invoices', "SELECT a FROM dbo.Staff WHERE Id='17'; SELECT TOP 20 login FROM dbo.Users",
                               'SET NOCOUNT ON; SET TRANSACTION ISOLATION LEVEL READ UNCOMMITTED; SELECT 1',
                               "DECLARE @since date = '2025-12-01'; SELECT * FROM t WHERE d >= @since", 'select 1\nGO\nselect 2'])
def test_a_batch_of_reads_reads(q):
    """The owner's live app, 2026-12-08: "the agent is still asking me every time it runs a sql query" - two SELECTs in one call, or a USE of
    the database before one, were not "one SELECT", so each was a card for his press. Every statement a read, or one that only shapes the
    session, is a read; anything that acts in any of them is still refused (above)."""
    assert db.read_only(q) == q

@pytest.mark.parametrize('count, headline', [(-1, 'Row count unavailable'), (0, '0 rows changed'), (3, '3 rows changed')])
def test_write_receipt_distinguishes_unknown_from_zero(count, headline):
    import json
    from taskuary.reports import rows_out
    cursor = mock.Mock(description=None, rowcount=count)
    cursor.nextset.return_value = False
    title, body = rows_out(db.odbc_rows(cursor, 10, write=True), 10)
    assert title == headline
    assert json.loads(body) == {'rows_affected': None if count < 0 else count}

def test_read_column_named_rows_affected_is_not_a_write_receipt():
    import json
    cx = mock.Mock()
    cursor = cx.cursor.return_value.execute.return_value
    cursor.description = [('rows_affected',)]
    cursor.fetchmany.return_value = [(7,)]
    cursor.nextset.return_value = False
    with mock.patch.object(mssql, 'conn_str', return_value='fixture'), mock.patch.object(mssql, '_connect', return_value=cx):
        title, body = mssql.run_report({'query': 'SELECT 7 AS rows_affected'})
    cx.rollback.assert_called_once_with()
    cx.commit.assert_not_called()
    assert title == '1 row'
    assert json.loads(body) == {'rows_affected': 7}

def test_read_without_a_result_set_does_not_claim_changes():
    cx = mock.Mock()
    cursor = cx.cursor.return_value.execute.return_value
    cursor.description, cursor.rowcount = None, 1
    cursor.nextset.return_value = False
    with mock.patch.object(mssql, 'conn_str', return_value='fixture'), mock.patch.object(mssql, '_connect', return_value=cx):
        result = mssql.run_report({'query': 'DECLARE @x int; SELECT @x = 7'})
    cx.rollback.assert_called_once_with()
    cx.commit.assert_not_called()
    assert result == ('0 rows', '')

def test_write_receipt_does_not_report_the_last_count_as_the_batch_total():
    import json
    cx = mock.Mock()
    cursor = cx.cursor.return_value.execute.return_value
    cursor.description, cursor.rowcount = None, 3
    def nextset():
        if cursor.rowcount == 0: return False
        cursor.rowcount = 0
        return True
    cursor.nextset.side_effect = nextset
    with mock.patch.object(mssql, 'conn_str', return_value='fixture'), mock.patch.object(mssql, '_connect', return_value=cx):
        title, body = mssql.run_report({'query': 'UPDATE t SET a=1; UPDATE t SET a=2 WHERE 1=0', '_write': True})
    cx.commit.assert_called_once_with()
    assert title == 'Row count unavailable'
    assert json.loads(body) == {'rows_affected': None}

def test_every_result_set_of_a_batch_answers():
    class Cur:
        def __init__(self): self.sets = [(None, 3, []), ([('a',)], -1, [(1,), (2,)]), ([('b',)], -1, [(9,)])]; self._go()
        def _go(self): self.description, self.rowcount, self.rows = self.sets.pop(0)
        def fetchmany(self, n): return self.rows[:n]
        def nextset(self): return bool(self.sets) and (self._go() or True)
    assert db.odbc_rows(Cur(), 10) == [{'result': 1, 'a': 1}, {'result': 1, 'a': 2}, {'result': 2, 'b': 9}]

def test_batch_shares_fetch_limit_and_still_checks_later_results():
    class Cur:
        description = [('a',)]
        index = 0
        def __init__(self): self.requests = []
        def fetchmany(self, n):
            self.requests.append(n)
            return [(self.index,)] * min(n, 2)
        def nextset(self):
            self.index += 1
            return self.index < 4
    cur = Cur()
    assert db.odbc_rows(cur, 3) == [{'result': 1, 'a': 0}, {'result': 1, 'a': 0}, {'result': 2, 'a': 1}]
    assert cur.requests == [3, 1]
    assert cur.index == 4

def test_both_roads_check_before_connecting_and_a_write_card_is_untouched():
    with mock.patch.object(mssql, '_connect') as c, pytest.raises(ValueError): mssql.run_query({'query': 'DROP TABLE t'})
    c.assert_not_called()
    with mock.patch.object(db, '_rows_odbc', return_value=[]) as r:
        with pytest.raises(ValueError): db.run_query({'conn_str': 'DRIVER=x', 'query': 'DROP TABLE t'}, 5)
        db.run_query({'conn_str': 'DRIVER=x', 'query': 'DROP TABLE t', '_write': True}, 5); r.assert_called_once()


def test_mysqls_executable_comment_is_read_as_the_sql_it_runs():
    "Round 4: `/*! ... */` was taken out as a comment, and MySQL runs what it holds."
    for q in ('SELECT 1 /*!50000 ; DROP TABLE t */', 'SELECT 1 /*! INTO OUTFILE "/tmp/x" */'):
        with pytest.raises(ValueError): db.read_only(q)
    assert db.read_only('SELECT /*+ MAX_EXECUTION_TIME(1000) */ 1 /* a note */') .startswith('SELECT')


def test_a_read_is_the_databases_own_word_duckdb_reaches_no_file_and_mysql_reads_in_a_read_only_transaction():
    """Round 4: `SELECT * FROM read_csv('C:/...')` read any file on this computer through a DuckDB card - a text check cannot know every table
    function. DuckDB is opened with no reach outside its own file; MySQL, like Postgres, runs the read in a read-only transaction."""
    sqlalchemy = pytest.importorskip('sqlalchemy')
    made, ran = [], []
    class Cx:
        def __enter__(self): return self
        def __exit__(self, *a): return False
        def begin(self): return self
        def commit(self): pass
        def rollback(self): pass
        def execute(self, q):
            ran.append(str(q)); return mock.Mock(returns_rows=True, fetchmany=lambda n: [])
    def engine(cs, **kw):
        made.append(kw); e = mock.Mock(); e.connect.return_value = Cx(); e.dialect.name = sqlalchemy.engine.make_url(cs).get_backend_name(); return e
    with mock.patch('sqlalchemy.create_engine', engine):
        db._rows_sqlalchemy('duckdb:///C:/data/books.duckdb?access_mode=read_only', 'SELECT 1', 5)
        db._rows_sqlalchemy('duckdb:///C:/data/books.duckdb', 'SELECT 1', 5, write=True)
        db._rows_sqlalchemy('mysql+pymysql://reader@db.northwind.example/books', 'SELECT 1', 5)
    assert made[0]['connect_args']['config']['enable_external_access'] is False and 'connect_args' not in made[1]
    assert ran[-2:] == ['SET TRANSACTION READ ONLY', 'SELECT 1']


# WHAT A DATABASE SAYS OF ITSELF IS A READ (the permission audit, 2026-12-06: listing a table's columns was refused as "not a SELECT", so an
# agent's look at the catalogue was a card): its grammar's own catalogue statements run; one that sets, or explains-and-runs a write, does not
@pytest.mark.parametrize('q', ['SHOW TABLES', 'show create table invoices', 'SHOW GRANTS', 'DESCRIBE invoices', 'desc invoices',
                               'EXPLAIN SELECT * FROM invoices WHERE id = 4', 'EXPLAIN ANALYZE select 1', 'PRAGMA table_info(invoices)',
                               "pragma main.index_list('invoices')", "EXEC sp_help 'dbo.invoices'", "exec sys.sp_columns @table_name = N'invoices'",
                               "EXECUTE sp_helptext 'dbo.totals'",
                               "EXEC master.dbo.xp_readerrorlog 0, 1, NULL, NULL, N'2026-12-11 01:59', N'2026-12-11 02:28', N'asc'"])
def test_a_look_at_the_catalogue_reads(q):
    from taskuary import databases, scopes
    assert db.read_only(q) == q and databases.kind({'query': q}) == 'read' and not scopes.reaches('postgresql', {'query': q})

@pytest.mark.parametrize('q', ['EXPLAIN ANALYZE DELETE FROM invoices', 'DESCRIBE ANALYZE update t set a=1', 'PRAGMA journal_mode=DELETE', 'PRAGMA user_version = 4',
                               'PRAGMA writable_schema(1)', 'PRAGMA journal_mode(wal)', "EXEC sp_configure 'xp_cmdshell', 1", 'EXEC sp_help; drop table t',
                               "exec sp_executesql N'drop table t'", 'EXEC sp_help @x = (select 1 into t2)', 'show tables; drop table t', "EXEC xp_readerrorlog 0; EXEC xp_cmdshell 'dir'", 'EXEC xp_cmdshell 0',
                               'SHOW TABLES ->> DELETE FROM t'])
def test_a_catalogue_statement_that_sets_or_runs_a_write_is_refused(q):
    with pytest.raises(ValueError): db.read_only(q)
