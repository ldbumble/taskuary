"""Microsoft SQL Server connector - local-first via pyodbc. Structured config (no DSN
strings to hand-craft): {"server", "database", "auth": "windows"|"sql", "username",
"password", "driver", "query"}. Windows auth is the default because local SQL Server is
the primary use case; `driver` auto-picks the newest installed 'ODBC Driver NN for SQL
Server'. TrustServerCertificate=yes because Driver 18 mandates encryption and local
instances rarely have real certs. A raw "conn_str" overrides everything built.
"""


def drivers(use=False) -> list:
    """Installed SQL Server ODBC drivers, best (newest) first. A read ([] while pyodbc is not here - deps.state says why); `use` waits for it."""
    from . import deps
    from .db import pyodbc_
    if not use and not deps.installed('pyodbc'): return []
    ds = [d for d in pyodbc_().drivers() if 'SQL Server' in d]
    return sorted(ds, key=lambda d: ('ODBC Driver' in d, d), reverse=True)


def conn_str(cfg: dict) -> str:
    if cfg.get('conn_str'): return cfg['conn_str']
    drv = cfg.get('driver') or (drivers(use=True) or ['ODBC Driver 17 for SQL Server'])[0]
    parts = [f'DRIVER={{{drv}}}', f"SERVER={cfg.get('server') or 'localhost'}"]
    if cfg.get('database'): parts.append(f"DATABASE={cfg['database']}")
    if (cfg.get('auth') or 'windows') == 'windows': parts.append('Trusted_Connection=yes')
    else: parts += [f"UID={cfg.get('username', '')}", f"PWD={cfg.get('password', '')}"]
    parts.append('TrustServerCertificate=yes')
    return ';'.join(parts)


def _connect(cs: str, write: bool = False):
    from .db import odbc
    return odbc(cs, write)


def run_query(cfg: dict, limit: int = None) -> list:
    """Execute cfg['query'], return up to `limit` rows as dicts (cfg['max_rows'] wins).

    READ IS READ: whatever the batch changed is rolled back unless `_write` is set - and only /api/tools/run (a card the
    owner raised to write) or an approved proposal sets it. pyodbc commits on a clean `with` exit, so an
    'INSERT ...; SELECT 1' through a read-level card used to land (2026-10-05)."""
    from .reports import row_limit
    limit = limit or row_limit(cfg)[0]
    from .db import read_only, odbc_rows
    q = cfg['query'] if cfg.get('_write') else read_only(cfg['query'])      # rollback cannot take back a sent mail or a shell (db.read_only)
    cx = _connect(conn_str(cfg), bool(cfg.get('_write')))
    try:
        rows = odbc_rows(cx.cursor().execute(q), limit)       # a write's batch returns no rows - said as its count, then committed
        cx.commit() if cfg.get('_write') else cx.rollback()
        return rows
    finally: cx.close()


def test(cfg: dict) -> dict:
    """Connect and report server version + current db; errors come back as data - save pyodbc missing, which is raised so the card
    can offer its Install button (deps.missing)."""
    try:
        with _connect(conn_str(cfg)) as cx:
            ver, db = cx.cursor().execute('SELECT @@VERSION, DB_NAME()').fetchone()
        return {'ok': True, 'version': str(ver).split('\n')[0][:200], 'database': db}
    except ImportError: raise
    except Exception as e:
        return {'ok': False, 'error': str(e)[:500]}


def run_report(cfg: dict):
    """Report executor: (headline, summary) for the timeline. One row past the limit is
    fetched so the headline can admit when the result was cut (see reports.rows_out)."""
    from .reports import row_limit, rows_out
    lim, mine = row_limit(cfg)
    if cfg.get('dsn'):  # back-compat: sqlalchemy-style dsn from old configs - a server's, on the one road a connection string runs (db.py)
        from . import db
        if db.file_of(cfg['dsn']) is not None: raise RuntimeError('a SQL Server connection reads a server, never a database file on this computer')
        rows = db.run_query({**cfg, 'conn_str': cfg['dsn']}, lim + 1)
    else:
        rows = run_query(cfg, lim + 1)
    return rows_out(rows, lim, mine=mine)
