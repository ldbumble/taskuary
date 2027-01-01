"""Any database by connection string - one card, every engine. Two roads by shape:
a URL ('postgresql://user:pw@host/db', 'mysql+pymysql://...', 'snowflake://...') runs
through SQLAlchemy; anything else ('DRIVER={...};SERVER=...;') is a raw ODBC string via
pyodbc. A {password} placeholder in the string is filled from the card's write-only
secret, so the saved config never carries the password itself.
"""


def conn_str(cfg: dict) -> str:
    cs = (cfg.get('conn_str') or '').strip()
    if not cs:
        from . import words
        raise RuntimeError(f"no connection string set - {words.card('Any database (connection string)')}")
    return cs.replace('{password}', cfg.get('password') or '')


def is_url(cs: str) -> bool: return '://' in cs


# A READ IS ONE SELECT (M3, 2026-11-08). Rollback was the whole of "read": it does not undo MySQL DDL (an implicit commit), anything on
# ClickHouse (no transactions), a mail SQL Server sends (sp_send_dbmail), a shell (xp_cmdshell), a fetch from the DB host (OPENROWSET,
# a linked server) or a BACKUP. So a read-level query must be ONE statement that starts SELECT or WITH and names none of the verbs or
# server routines that act - checked on the SQL with its comments and quoted text taken out. The card's DB user is still the real ceiling.
# ...AND WHAT A DATABASE SAYS OF ITSELF IS A READ TOO (the permission audit, 2026-12-06: SHOW TABLES, DESCRIBE, EXPLAIN, a PRAGMA table_info and
# EXEC sp_help were refused, so listing a table's columns was a card): SHOW; DESCRIBE and EXPLAIN of a statement that is itself a read (EXPLAIN
# ANALYZE runs what it explains; SHOW CREATE only shows); SQLite's PRAGMAs that list or check, never one that sets; SQL Server's catalogue procedures, by their names.
import re
# ...never MySQL's executable comment (`/*! ... */` - round 4): MySQL runs what it holds, so it is read as the SQL it is
_QUOTED = re.compile(r"--[^\n]*|/\*(?!!).*?\*/|'(?:[^']|'')*'|\"(?:[^\"]|\"\")*\"|`[^`]*`|\[[^\]]*\]", re.S)
# the statements that act (reserved words, so no plain column carries them), and the routines that reach outside: called, with a '('
_ACTS = re.compile(r'\b(insert|update|delete|merge|drop|alter|create|truncate|exec|execute|grant|revoke|deny|into|backup|restore|dbcc|bulk)\b'
                   r'|\b(openrowset|opendatasource|openquery|openxml|dblink\w*|pg_read_\w+|pg_write_\w+|pg_ls_dir|lo_import|lo_export|pg_sleep|'
                   r'pg_terminate_backend|pg_cancel_backend|set_config|nextval|setval|load_file|sleep|benchmark|xp_\w+|sp_\w+|'
                   r'url|s3|s3cluster|remote|remotesecure|hdfs|file|mysql|postgresql|jdbc|odbc|azureblobstorage|gcs)\s*\(', re.I)

_LEADS = re.compile(r'show(\s+create)?\b|(select|with|describe|desc|explain)\b|pragma\s+(\w+\.)?(\w+_(info|xinfo|list|check)|compile_options)\b(?!\s*=)'
                    r'|exec(ute)?\s+(\w+\.){0,2}sp_(help\w*|columns|tables|pkeys|fkeys|statistics|databases|stored_procedures|sproc_columns|special_columns|'
                    r'table_privileges|column_privileges|server_info|datatype_info)\b(?!\s*\()'
                    r'|exec(ute)?\s+(\w+\.){0,2}xp_readerrorlog\b(?!\s*\()', re.I)    # ...and the server's own log, read (an agent tracing a failed night job)

# ...AND A BATCH OF READS IS A READ (the owner's live app, 2026-12-08: "the agent is still asking me every time it runs a sql query"): two SELECTs
# in one call, or a USE of a database before one, were "not provably a read", so each was a card for his press. Each statement is checked on
# its own, by the same rule; a USE, a SET of a session option or a variable, and a DECLARE only shape the session, and still name nothing that acts.
_SESSION = re.compile(r'use\s+[\w.$ ]+$|declare\s+@|set\s+(@\w+\s*=|(nocount|xact_abort|arithabort|ansi_\w+|quoted_identifier|concat_null_yields_null|'
                      r'datefirst|dateformat|language|lock_timeout|deadlock_priority|rowcount|textsize|statistics\s+\w+|transaction\s+isolation\s+level)\b)', re.I)
_ENDS = re.compile(r'^[ \t]*go[ \t]*$|^([ \t]*use[ \t]+[^\s;]+)[ \t]*$', re.I | re.M)      # ...a GO line, and a USE on its own line, end a statement

def statements(query: str) -> list:
    "The statements of a batch, its comments and quoted text blanked out (_QUOTED) - split where a ';', a GO line or a USE line ends one."
    q = _ENDS.sub(lambda m: (m[1] or '') + ';', _QUOTED.sub(lambda m: ' ' if m[0][:2] in ('--', '/*') else ' q_ ', str(query or '')))
    return [s.strip() for s in q.split(';') if s.strip()]

def read_only(query: str) -> str:
    "The query, when a read-level card may run it - every statement in it a read (or one that only shapes the session); raises ValueError naming why not."
    ss = statements(query)
    if not ss: raise ValueError('the query is empty')
    if all(_SESSION.match(s) for s in ss): raise ValueError('the query reads nothing - add the SELECT it is for')
    for s in ss:
        if not (lead := _SESSION.match(s) or _LEADS.match(s)):
            raise ValueError('a read-level card runs only SELECTs (or WITH ... SELECT), a look at the catalogue (SHOW, DESCRIBE, EXPLAIN), and the USE, '
                             'SET or DECLARE before them')
        if m := _ACTS.search(s, lead.end()): raise ValueError(f"a read-level card does not run {(m[1] or m[2]).upper()} - raise the card to write, or ask for a proposal")
    return query


FILE_ENGINES = ('sqlite', 'duckdb')                      # ...whose database is a file on this computer


def file_of(cs: str):
    "The local file a connection URL opens ('' for one held in memory), or None where it names a server."
    import sqlalchemy
    if not is_url(cs) or (u := sqlalchemy.engine.make_url(cs)).get_backend_name() not in FILE_ENGINES: return None
    return '' if (u.database or '') in ('', ':memory:') else u.database


READ_ONLY_TX = ('postgresql', 'mysql', 'mariadb')        # ...where SET TRANSACTION READ ONLY, before the first statement, holds the transaction


def _rows_sqlalchemy(cs, query, n, write=False):
    try: import sqlalchemy
    except ImportError:
        # name the package, not the extra: `taskuary[db]` silently no-ops when the install's
        # metadata predates the extra (see aws._boto3)
        raise RuntimeError('sqlalchemy is not installed - run: pip install sqlalchemy, plus the engine '
                           'driver (psycopg2-binary for postgres, pymysql for mysql, snowflake-sqlalchemy…)')
    # ...A READ IS THE DATABASE'S OWN WORD WHERE IT HAS ONE (round 4: a text check let `SELECT * FROM read_csv('C:/...')` read any file on this
    # computer through DuckDB): DuckDB opened with no reach outside its own file, and a read-only transaction on Postgres and MySQL
    name = sqlalchemy.engine.make_url(cs).get_backend_name()
    # ...and never the install's own files, whichever card names them (reports.ro_sqlite's rule): its database holds every card's secret
    from .reports import is_taskuary_private, NOT_A_SOURCE
    if (f := file_of(cs)) and is_taskuary_private(f.removeprefix('file:').split('?')[0]): raise RuntimeError(NOT_A_SOURCE)
    eng = sqlalchemy.create_engine(cs, pool_pre_ping=True, **({'connect_args': {'config': {'enable_external_access': False}}}
                                                              if name == 'duckdb' and not write else {}))
    try:
        # an explicit transaction: a 1.4 Connection has no commit()/rollback() of its own, so every query on an
        # install that still had 1.4 failed with "'Connection' object has no attribute 'rollback'" (2026-10-06)
        with eng.connect() as cx, cx.begin() as tx:
            if not write and eng.dialect.name in READ_ONLY_TX: cx.execute(sqlalchemy.text('SET TRANSACTION READ ONLY'))   # the server's own word too
            res = cx.execute(sqlalchemy.text(query))
            if res.returns_rows:
                cols = column_names(list(res.keys()))
                rows = [dict(zip(cols, r)) for r in res.fetchmany(n)]
            else: rows = _affected(res.rowcount, write)
            tx.commit() if write else tx.rollback()      # read is read (mssql.run_query)
            return rows
    finally:
        eng.dispose()


# A STATEMENT THAT RETURNS NO ROWS IS DONE, NOT FAILED (the owner, 2026-11-16: an approved INSERT ... SELECT on SQL Server said "No results.
# Previous SQL was not a query." - the fetch raised before the commit, so the approved change was rolled back and the card said it failed).
# The batch's first result set is read; one with none says how many rows it changed, and the write is committed.
# ...and a batch of several reads answers each: its rows marked with the result set they came from, from the second set on
class CapturedWrite(dict):
    """The rehearsal stub keeps its query shape but has no driver count."""


class AffectedRows(dict):
    """A driver receipt. A query can return a column with the same name."""


def _affected(count, write):
    if not write: return []  # A read can count assignments without returning a result set.
    # A driver can withhold the count even when the statement succeeded.
    return [AffectedRows(rows_affected=count if count is not None and count >= 0 else None)]


def column_names(labels):
    reserved, used, result = set(labels), set(), []
    for label in labels:
        name, suffix = label, 2
        if name in used:
            while f'{label}_{suffix}' in reserved or f'{label}_{suffix}' in used: suffix += 1
            name = f'{label}_{suffix}'
        used.add(name)
        result.append(name)
    return result


class ResultRows(list):
    index_field = None


class ReadReport(tuple):
    """Still unpacks as (headline, body) for scheduled reports."""


def read_report(rows, limit, mine, write=False):
    import json
    from .reports import rows_out
    pair = rows_out(rows, limit, mine=mine)
    if write: return pair
    result = ReadReport(pair)
    lines = pair[1].splitlines()
    count = min(limit, len(rows))
    if lines and lines[-1] != json.dumps(rows[len(lines)-1], default=str):
        lines.pop()
        result = ReadReport((pair[0], '\n'.join(lines)))
    result.metadata = {'delivered': len(lines), 'completeness': 'truncated' if len(lines) < count or len(rows) > limit else 'complete'}
    if field := getattr(rows, 'index_field', None): result.metadata['result_index'] = field
    return result


def odbc_rows(cur, n: int, *, write=False) -> list:
    "Rows of every result set, n in all. Only a write without result sets gets a change receipt."
    counts, sets, remaining, names = [], [], n, set()
    while True:
        if cur.description is not None:
            cols = column_names([c[0] for c in cur.description])
            names.update(cols)
            rows = cur.fetchmany(remaining) if remaining > 0 else []
            sets.append([dict(zip(cols, r)) for r in rows])
            remaining -= len(rows)
        else: counts.append(getattr(cur, 'rowcount', None))
        # Advance even at the limit so a later statement's error still reaches the caller.
        if not cur.nextset(): break
    # Separate statement or trigger counts do not establish a single batch total.
    if not sets: return _affected(counts[0] if len(counts) == 1 else None, write)
    if len(sets) == 1: return sets[0]
    field = column_names([*names, 'result'])[-1]
    result = ResultRows({field: i, **r} for i, rows in enumerate(sets, 1) for r in rows)
    result.index_field = field
    return result


def pyodbc_():
    """pyodbc, the one import every ODBC road makes (SQL Server's card and its reports and checks, an ODBC string on the database card). Its install
    under way is waited for, a failed one said with the card's Install (deps.need)."""
    from . import deps
    return deps.need('pyodbc', 'SQL Server')


# A PRESSED WRITE RUNS OUTSIDE A TRANSACTION (the owner's live task, 2026-12-08: a BACKUP he asked for): pyodbc opens one by default, and SQL Server
# refuses BACKUP, RESTORE and ALTER DATABASE inside one - so his press ran into an error after he had said yes. A read stays in one, rolled back
def odbc(cs: str, write: bool = False):
    cx = pyodbc_().connect(cs, timeout=10, autocommit=write)
    # SQL Server's own types pyodbc cannot read fail the whole query ("ODBC SQL type -155 is not yet supported"): datetimeoffset, and geography/hierarchyid as hex
    cx.add_output_converter(-155, _offset); cx.add_output_converter(-151, lambda b: b if b is None else '0x' + b.hex().upper())
    # ...and a sql_variant's whole numbers: pyodbc 5.3 hands each over by its C type, which it cannot read itself
    for t, signed in _INTS.items(): cx.add_output_converter(t, lambda b, s=signed: b if b is None else int.from_bytes(b, 'little', signed=s))
    return cx


_INTS = {-16: True, -15: True, -25: True, -28: False}       # SQL_C_SLONG, _SSHORT, _SBIGINT, _UTINYINT
_UNREAD = re.compile(r'ODBC SQL type (-?\d+) is not yet supported')
def odbc_run(cx, q: str, n: int, write: bool = False) -> list:
    """`q`'s rows on `cx`. A column of a type this pyodbc cannot read fails the whole query, so a READ is run again with that type's values named as
    unreadable and the rest as they are - never as raw bytes, which read as a wrong number. A write is never run twice."""
    done = set()
    while True:
        try: return odbc_rows(cx.cursor().execute(q), n, write=write)
        except Exception as e:
            if write or not (m := _UNREAD.search(str(e))) or m[1] in done: raise
            done.add(m[1]); cx.rollback()
            cx.add_output_converter(int(m[1]), lambda b, t=m[1]: b if b is None else f'(not readable here: ODBC type {t}, {len(b)} bytes)')


def _offset(b):
    "SQL_SS_TIMESTAMPOFFSET_STRUCT: six shorts, the fraction in nanoseconds, the zone's hours and minutes."
    import struct
    from datetime import datetime, timedelta, timezone
    if b is None: return None
    y, mo, d, h, mi, s, ns, zh, zm = struct.unpack('<6hI2h', b)
    return datetime(y, mo, d, h, mi, s, ns // 1000, timezone(timedelta(hours=zh, minutes=zm)))


def _rows_odbc(cs, query, n, write=False):
    cx = odbc(cs, write)
    try:
        rows = odbc_run(cx, query, n, write)
        cx.commit() if write else cx.rollback()          # read is read (mssql.run_query)
        return rows
    finally: cx.close()


def run_query(cfg: dict, limit: int) -> list:
    cs = conn_str(cfg)
    q = cfg['query'] if cfg.get('_write') else read_only(cfg['query'])
    return (_rows_sqlalchemy if is_url(cs) else _rows_odbc)(cs, q, limit, write=bool(cfg.get('_write')))


def test(cfg: dict) -> dict:
    """Connect and run a probe; never raises - errors come back as data. Engines with no
    bare SELECT 1 (Oracle wants FROM DUAL) can set 'test_query' on the card."""
    try:
        cs = conn_str(cfg)
        rows = (_rows_sqlalchemy if is_url(cs) else _rows_odbc)(cs, cfg.get('test_query') or 'SELECT 1', 1)
        eng = cs.split('://', 1)[0] if is_url(cs) else 'odbc'
        return {'ok': True, 'engine': eng, 'detail': f'connected ({eng}) · probe returned {len(rows)} row(s)'}
    except Exception as e:
        return {'ok': False, 'error': str(e)[:500]}


def run_report(cfg: dict):
    """Report executor: (headline, body). One row past the limit is fetched so the
    headline can admit when the result was cut (see reports.rows_out)."""
    from .reports import row_limit
    lim, mine = row_limit(cfg)
    return read_report(run_query(cfg, lim + 1), lim, mine, cfg.get('_write'))
