"""Named database cards: Postgres, MySQL, ClickHouse, Snowflake, BigQuery.

WHY THESE EXIST WHEN "Any database (connection string)" ALREADY WORKS. That card asks you to know
the SQLAlchemy URL shape and which driver to install, which is fine if you already do and a dead
end if you do not - and "is Postgres supported?" is a question the Connections page should answer
by having a card called Postgres on it. So these are the same executor with the dialect filled in,
the default port known, and the driver named in the error you actually get.

ONE EXECUTOR, FIVE TYPES. Each card either takes the pieces (host, database, user, and the
password from its write-only secret) and this builds the URL, or takes a full `conn_str` and this
gets out of the way. Everything downstream - the query, the row cap, the ODBC fallback - is
db.run_report, unchanged.

THEY ARE ALL READS. scopes puts every one at `read` and none of them ships a write verb: a report
or an agent runs SELECTs. Changing data in a production database is not something this card can
be talked into, whatever the query says, because the engine's own user is the ceiling - so point
these at a read-only account and the ladder holds even if everything above it fails.
"""
import re
from urllib.parse import quote_plus

from .config import port_number

# dialect, default port, the pip package whose absence you will otherwise learn about cryptically
ENGINES = {
    'postgresql': ('postgresql+psycopg2', 5432, 'psycopg2-binary'),
    'mysql': ('mysql+pymysql', 3306, 'pymysql'),
    'clickhouse': ('clickhouse+http', 8123, 'clickhouse-sqlalchemy'),
    'snowflake': ('snowflake', None, 'snowflake-sqlalchemy'),
    'bigquery': ('bigquery', None, 'sqlalchemy-bigquery'),
    # (the owner, 2026-11-08: "all the ones that say coming soon just add them now") - CockroachDB speaks the Postgres wire, so the
    # Postgres driver reads it; Oracle by service name (python-oracledb, thin: no Oracle client); DuckDB a file, opened read-only
    'cockroachdb': ('postgresql+psycopg2', 26257, 'psycopg2-binary'),
    'oracle': ('oracle+oracledb', 1521, 'oracledb'),
    'duckdb': ('duckdb', None, 'duckdb-engine'),
}
PROBE = {'oracle': 'SELECT 1 FROM DUAL'}           # the card's Test: Oracle has no FROM-less SELECT

# WHAT A DATABASE HOLDS, BY ITS OWN CATALOGUE (the owner, 2026-12-04: "meaning it should say query then table x.."): one read-only listing of
# its tables and views, as rows {s: schema, n: name}, run by the card's own executor like any query (suggest.objects, by databases.lists). The SQL standard's
# INFORMATION_SCHEMA where the engine has it; the engines without it say theirs. BigQuery lists per dataset only: none here.
_STANDARD = ("SELECT TABLE_SCHEMA AS s, TABLE_NAME AS n FROM INFORMATION_SCHEMA.TABLES WHERE TABLE_SCHEMA NOT IN "
             "('INFORMATION_SCHEMA', 'information_schema', 'pg_catalog', 'sys', 'crdb_internal', 'pg_extension') ORDER BY 1, 2")
CATALOGUE = {'mysql': "SELECT TABLE_SCHEMA AS s, TABLE_NAME AS n FROM INFORMATION_SCHEMA.TABLES WHERE TABLE_SCHEMA = DATABASE() ORDER BY 2",
             'oracle': 'SELECT USER AS s, TABLE_NAME AS n FROM USER_TABLES ORDER BY 2',
             'sqlite': "SELECT '' AS s, name AS n FROM sqlite_master WHERE type IN ('table', 'view') AND name NOT LIKE 'sqlite_%' ORDER BY 2",
             'clickhouse': 'SELECT database AS s, name AS n FROM system.tables WHERE database = currentDatabase() ORDER BY 2',
             'bigquery': ''}
def catalogue(engine: str) -> str:
    "The read-only query that lists `engine`'s tables as {s, n} rows - '' where it has none to run without more said."
    return CATALOGUE.get(engine, _STANDARD) if engine in SQL else ''


def lists(engine: str) -> dict:
    "Its tables as the connector's listing (connectorcatalog.lists): its catalogue query on its own executor - {} where it has none."
    return {'word': 'table', 'tool': engine, 'with': {'query': q}, 'name': ['s', 'n']} if (q := catalogue(engine)) else {}


# WHAT A SQL STATEMENT DOES IS ITS GRAMMAR (walk 35: a DELETE's card read "Read this query: DELETE FROM ..."): its own leading keyword, past
# comments and brackets - a WITH's by the statement its CTEs lead into. Structure, never meaning.
READS = frozenset({'select', 'show', 'describe', 'desc', 'explain', 'values', 'table', 'pragma'})
_LEADS = re.compile(r'^(?:\s+|--[^\n]*(?:\n|$)|/\*.*?\*/|\()*([A-Za-z]+)', re.S)
_WRITES = re.compile(r'\b(insert|update|delete|merge)\b', re.I)
def statement(query) -> str:
    "The statement's kind, lower-case ('select', 'delete', 'update', 'drop' ...) - '' where the text has no leading keyword."
    q = re.sub(r"'(?:[^']|'')*'", "''", str(query or ''))
    if not (m := _LEADS.match(q)): return ''
    k = m.group(1).lower()
    return (w.group(1).lower() if (w := _WRITES.search(q, m.end())) else 'select') if k == 'with' else k
# ...AND WHAT IT DOES IT TO, in the statement's own leading clause (walk 39: a card headed "Run a DELETE on <the database>" named no table, and
# shouted the keyword): "delete from invoices", "drop table if exists orders" - its keywords lower-case, the name as written
_CLAUSE = re.compile(r'([A-Za-z]+(?:\s+(?:from|into|table|only|if|not|exists|index|view|database|schema|unique|temporary|temp|or|replace|materialized)\b)*)'
                     r'\s+([\w."`\[\]]+)', re.I)
def clause(query) -> str:
    "A statement as its leading clause says it ('delete from invoices') - its kind alone where a WITH leads it or it names nothing."
    q = re.sub(r"'(?:[^']|'')*'", "''", str(query or ''))
    m = _LEADS.match(q)
    c = _CLAUSE.match(q, m.start(1)) if m and m.group(1).lower() != 'with' else None
    return f"{' '.join(c.group(1).lower().split())} {c.group(2)}" if c else statement(q)


# EVERY EXECUTOR THAT RUNS CODE ITS CALL CARRIES, by the one field it reads, and THE ONE READER OF THAT CODE whichever field named it: that field, `sql`,
# `statement` or the card's own words, `text`. Its card's head, the rulebook, the route and the press read only this (a DELETE as `text` was headed "Read").
SQL = frozenset({*ENGINES, 'mssql', 'database', 'sqlite'})
RUNS = {**dict.fromkeys(SQL, 'query'), 'graphql': 'query', 'winrm': 'script'}
NAMES = ('sql', 'statement', 'text')
_DESTROYS = re.compile(r'\b(delete|drop|truncate)\b', re.I)
def _key(cfg) -> str: return RUNS.get((cfg or {}).get('type'), 'query')
def stated(cfg) -> list: return list(dict.fromkeys(str(cfg[k]) for k in (_key(cfg), *NAMES) if str((cfg or {}).get(k) or '').strip()))
def code(cfg) -> str: return '; '.join(stated(cfg))          # ...in words: every piece it names


def with_statement(cfg: dict, must: bool = False) -> dict:
    "The call with its code under the one field its executor runs. Two that differ are not one statement, nor is none for a card (`must`): ValueError, with the fix."
    k, qs = _key(cfg), stated(cfg)
    if len(qs) > 1 or must and not qs:
        raise ValueError(f"{(cfg or {}).get('type') or 'this'} runs the one piece of code its call carries, and this call carries "
                         f"{'none' if not qs else 'different ones under ' + ', '.join(f'`{x}`' for x in (k, *NAMES) if str(cfg.get(x) or '').strip())}"
                         f" - give it once, as `{k}`{'' if not qs else '; a note to him about it is `why`'}")
    return {**{x: v for x, v in (cfg or {}).items() if x not in (k, *NAMES)}, **({k: qs[0]} if qs else {})}


def kind(cfg: dict) -> str:
    """A SQL call as one kind of the owner's rulebook (presspolicy): 'read' only where every statement it names is provably one SELECT (db.read_only,
    its grammar); 'destroy_data' where one deletes, drops or truncates; else a write through his connection. Not provably a read is a write.
    No statement at all runs nothing - its executor says so."""
    from .db import _QUOTED, read_only
    bad = []
    for q in stated(cfg):
        try: read_only(q)
        except ValueError: bad.append(q)
    if not bad: return 'read'
    return 'destroy_data' if any(_DESTROYS.search(_QUOTED.sub(' ', q)) for q in bad) else 'send_connector'


def url_for(engine: str, cfg: dict) -> str:
    """The SQLAlchemy URL for one card. `conn_str` always wins - somebody who has one should not
    have to take it apart into fields to use it."""
    if (cfg.get('conn_str') or '').strip():
        return cfg['conn_str'].strip()
    dialect, port, _pkg = ENGINES[engine]
    user, pw = cfg.get('user') or '', cfg.get('password') or ''
    db = (cfg.get('database') or '').strip()
    host = (cfg.get('host') or '').strip()

    if engine == 'bigquery':
        # no host, no password: the project is the authority and credentials come from the
        # environment (GOOGLE_APPLICATION_CREDENTIALS or the gcloud login), like every other
        # Google client. A dataset is optional and scopes unqualified table names.
        project = (cfg.get('project') or db).strip()
        if not project: raise RuntimeError('BigQuery needs a project')
        return f"bigquery://{project}" + (f"/{cfg['dataset'].strip()}" if cfg.get('dataset') else '')

    if engine == 'duckdb':
        path = (cfg.get('path') or db).strip()
        if not path: raise RuntimeError('DuckDB needs the path of its database file')
        return f"duckdb:///{path}?access_mode=read_only"

    if engine == 'snowflake':
        # snowflake://user:pw@account/database/schema?warehouse=&role= - the account identifier
        # goes where a host would, and warehouse is usually required for a query to run at all.
        account = (cfg.get('account') or host).strip()
        if not (account and user): raise RuntimeError('Snowflake needs an account identifier and a user')
        tail = f"/{db}" + (f"/{cfg['schema'].strip()}" if cfg.get('schema') else '') if db else ''
        opts = [f'{k}={quote_plus(str(cfg[k]))}' for k in ('warehouse', 'role') if cfg.get(k)]
        return (f"snowflake://{quote_plus(user)}:{quote_plus(pw)}@{account}{tail}"
                + (f"?{'&'.join(opts)}" if opts else ''))

    if not host: raise RuntimeError(f'{engine} needs a host')
    if not db: raise RuntimeError(f'{engine} needs a database name')
    at = f"{quote_plus(user)}:{quote_plus(pw)}@" if user else ''
    raw = cfg.get('port') or port
    try: where = f"{host}:{port_number(raw)}"
    except ValueError: raise RuntimeError(f'{engine} port {raw!r} is not a number from 1 to 65535') from None
    return f'{dialect}://{at}{where}/' + (f'?service_name={quote_plus(db)}' if engine == 'oracle' else db)


def runner(engine: str):
    """One executor per card, all the same code with the dialect bound."""
    def run(cfg):
        from . import db, deps
        try:
            try: return db.run_report({**cfg, 'conn_str': url_for(engine, cfg)})
            except ImportError as e:
                if not (m := deps.missing(e, engine)): raise
                deps.need(m.package, engine)                    # ...its install under way waited for, or one started - then the run again
                return db.run_report({**cfg, 'conn_str': url_for(engine, cfg)})
        except ImportError as e:
            # ...A MISSING DRIVER IS THE CARD'S INSTALL BUTTON (deps.missing - round 3, 2026-11-22: it said "run: pip install ..." with no button,
            # where every other card offers the install): a driver the button cannot install is said in plain words
            from . import deps
            if (m := deps.missing(e, engine)): raise m from e
            raise RuntimeError(f"{engine}'s driver ({ENGINES[engine][2]}) is not installed on this computer") from e
    run.__doc__ = (f'{{"query"}} - run a SQL query against {engine} through SQLAlchemy: a read runs at once, '
                   'a statement that changes anything is a card that runs at his press. '
                   f'Give the card host/database/user (password is its secret), or a full conn_str.')
    return run
