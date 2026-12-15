"""Microsoft SQL Server connector - local-first via pyodbc. Structured config (no DSN
strings to hand-craft): {"server", "database", "auth": "windows"|"sql"|"entra"|"entra_default",
"username", "password", "driver", "query"}. Windows auth is the default because local SQL Server is
the primary use case; `driver` auto-picks the newest installed 'ODBC Driver NN for SQL
Server'. Encrypt=yes always (Driver 18's own default, which Driver 17 lacks); TrustServerCertificate=yes
only where no real certificate stands behind the name - a local instance - never on Azure SQL or an
Entra sign-in, whose certificate is the server's proof. A raw "conn_str" overrides everything built.
"""
import re


def drivers(use=False) -> list:
    """Installed SQL Server ODBC drivers, best (newest) first. A read ([] while pyodbc is not here - deps.state says why); `use` waits for it."""
    from . import deps
    from .db import pyodbc_
    if not use and not deps.installed('pyodbc'): return []
    ds = [d for d in pyodbc_().drivers() if 'SQL Server' in d]
    return sorted(ds, key=lambda d: ('ODBC Driver' in d, d), reverse=True)


# AN AZURE SQL SERVER IS REACHED AS AZURE TAKES IT (the owner, 2026-12-14: a second database lived on Azure SQL, and the card could only build
# a local server's string - Trusted_Connection, a trusted certificate - which Azure refuses): encrypted, its certificate checked, and signed in
# with a SQL login or his Entra account. ENTRA: the driver's own sign-in - his browser for `entra` (ActiveDirectoryInteractive, `username` the
# account it offers), the machine's own Azure sign-in for `entra_default` (ActiveDirectoryDefault: az login, a managed identity) - no password
ENTRA = {'entra': 'ActiveDirectoryInteractive', 'entra_default': 'ActiveDirectoryDefault'}
AUTHS = ('windows', 'sql', *ENTRA)
_CLOUD = re.compile(r'\.database\.(?:windows|usgovcloudapi|chinacloudapi|cloudapi)\.(?:net|de|cn)\b', re.I)
def azure(server) -> bool:
    "Is `server` (as typed: 'tcp:name.database.windows.net,1433' too) an Azure SQL server's name?"
    return bool(_CLOUD.search(f"{server or ''}."))


def conn_str(cfg: dict) -> str:
    if cfg.get('conn_str'): return cfg['conn_str']
    drv = cfg.get('driver') or (drivers(use=True) or ['ODBC Driver 17 for SQL Server'])[0]
    server, auth = cfg.get('server') or 'localhost', cfg.get('auth') or 'windows'
    if auth not in AUTHS: raise ValueError(f"auth {auth!r} is none of {', '.join(AUTHS)}")
    parts = [f'DRIVER={{{drv}}}', f'SERVER={server}']
    if cfg.get('database'): parts.append(f"DATABASE={cfg['database']}")
    if auth == 'windows': parts.append('Trusted_Connection=yes')
    elif auth == 'sql': parts += [f"UID={cfg.get('username', '')}", f"PWD={cfg.get('password', '')}"]
    else: parts += [f'Authentication={ENTRA[auth]}', *([f"UID={cfg['username']}"] if cfg.get('username') and auth == 'entra' else [])]
    parts.append('Encrypt=yes')
    parts.append('TrustServerCertificate=no' if azure(server) or auth in ENTRA else 'TrustServerCertificate=yes')
    return ';'.join(parts)


# A SERVER'S FIREWALL REFUSING THIS COMPUTER IS SAID AS THAT, WITH THE WAY PAST IT (the owner, 2026-12-14: Azure answered "Client with IP address
# ... is not allowed to access the server", the agent got the driver's dump and asked him what to do): which address, which server, and the
# rule that lets it in - on his Azure card a write (Microsoft.Sql/servers/firewallRules), so its card for his press; else the portal
_WALLED = re.compile(r"Client with IP address '([^']+)' is not allowed to access the server", re.I)
def walled(e, cfg: dict) -> Exception:
    "`e` from server `cfg['server']`, as the one refusal of a firewall that keeps this computer out - `e` itself for any other failure."
    if not (m := _WALLED.search(str(e))): return e
    from .agenttools import refusal
    server = re.sub(r'^tcp:|,\d+$', '', str(cfg.get('server') or '')).strip()
    name = server.split('.')[0]
    return PermissionError(refusal(
        f"{server} refused this computer: its firewall does not let {m[1]} in - nothing was read",
        f"a firewall rule for {m[1]} on {name} lets it in - on his Azure card a write (his card): run_system type azure, method PUT, path "
        f".../providers/Microsoft.Sql/servers/{name}/firewallRules/<a name>, body {{\"properties\": {{\"startIpAddress\": \"{m[1]}\", "
        f"\"endIpAddress\": \"{m[1]}\"}}}}; with no Azure card, the server's Networking page in the Azure portal"))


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
    try: cx = _connect(conn_str(cfg), bool(cfg.get('_write')))
    except ImportError: raise
    except Exception as e: raise walled(e, cfg) from e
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
        return {'ok': False, 'error': str(walled(e, cfg))[:900]}


def catalogue(cfg, read):
    "Table names only. Keep local names short and qualify other accessible databases."
    if azure(cfg.get('server')) or cfg.get('dsn'): return read(cfg)
    # Discover names on the authenticated connection. No composer text enters SQL.
    query = cfg['query'].rsplit(' ORDER BY', 1)[0]
    discovery = (f"SELECT s, n, NULL AS db FROM ({query}) AS local_tables UNION ALL "
                 "SELECT NULL, NULL, name FROM sys.databases WHERE database_id > 4 AND state = 0 "
                 "AND name <> DB_NAME() AND HAS_DBACCESS(name) = 1 ORDER BY 3, 1, 2")
    try: rows = read({**cfg, 'query': discovery})
    except Exception: return read(cfg)
    names = [r['db'] for r in rows if r.get('db')]
    out = [r for r in rows if not r.get('db')]
    for start in range(0, len(names), 8):
        parts = []
        for db in names[start:start + 8]:
            ident = '[' + db.replace(']', ']]') + ']'
            parts.append("SELECT TABLE_CATALOG COLLATE DATABASE_DEFAULT + '.' + TABLE_SCHEMA COLLATE DATABASE_DEFAULT AS s, "
                         f"TABLE_NAME COLLATE DATABASE_DEFAULT AS n FROM {ident}.INFORMATION_SCHEMA.TABLES")
        try: out.extend(read({**cfg, 'query': ' UNION ALL '.join(parts) + ' ORDER BY 1, 2'}))
        except Exception:
            # A database may have gone offline since discovery.
            for part in parts:
                try: out.extend(read({**cfg, 'query': part}))
                except Exception: continue
        if len(out) >= cfg['max_rows']: break
    return out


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
